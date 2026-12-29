"""Gemeinsame Hilfen der Desktop-Oberfläche: Ablageorte und Speicherdialoge für PDF und CSV,
Fehlermeldungen, responsive Schriftgrößen, Tabellen-Hilfsklassen und Spaltenkonstanten
der Ergebnistabelle, deutsche Qt-Texte, Absturzprotokoll, Fehlerfenster bei unbehandelten
Fehlern und die kopierbare Diagnose (ohne Benutzerpfad). Seit dem Erscheinungsbild „Beagle“
(Marco 01.11.2026) auch die Symbole (symbol, symbol_setzen, symbol_png), der KopfBalken und
kurzer_hinweis; dafür liest es die Farben aus desktop_darstellung (das selbst nichts aus
desktop_gemeinsam importiert).

Aus app.py ausgelagert (Codex-Architekturprüfung 27.09.2026); rein interne Umstellung,
Aussehen und Verhalten sind unverändert. Die Abhängigkeiten laufen nur in eine Richtung:
app -> desktop_dialoge -> desktop_gemeinsam -> desktop_darstellung, app ->
desktop_darstellung (jeweils -> db/pdf_export); keines dieser Module importiert app.
"""

from __future__ import annotations

import atexit
import contextlib
import datetime
import errno
import html
import inspect
import os
import sqlite3
import sys
import threading
from pathlib import Path

from PySide6.QtCore import QByteArray, QEvent, QLibraryInfo, QLocale, QObject, QRectF, QSettings, QSize, Qt, QTranslator, QUrl
from PySide6.QtGui import (
    QDesktopServices,
    QFont,
    QFontMetrics,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPixmap,
    QTextLayout,
    QTextOption,
)
# QtSvg ausdrücklich importieren, damit PyInstaller das Modul samt Bibliothek mitnimmt
# (Symbole, siehe symbol() unten; der Selbsttest prüft es in der gebauten Fassung).
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QSizePolicy,
    QSpinBox,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import checkliste
from db import (
    ALLE_DISZIPLINEN,
    SCHRITTGRENZE_TEXT,
    get_veranstaltung,
    lies_datum,
    pruefung_sortierschluessel,
    set_veranstaltung,
    speichere_ausdrucke,
    zeitplan_bezeichnung,
    zeitplan_gruppen_status,
    zeitplan_schaeden,
    zeitplan_start_hinweis,
    zeitplan_ueberschneidungen,
)
import desktop_darstellung
import pdf_export
from desktop_ungespeichert import ERSTELLEN, ergebnisse_klaeren


def _aktualisiere_veranstaltung_feld(conn, **overrides) -> None:
    """Aktualisiert einzelne Veranstaltungs-Felder, ohne die übrigen (z.B. von einem
    anderen Tab gepflegten) Felder zu überschreiben - set_veranstaltung ersetzt sonst bei
    jedem Aufruf den kompletten Datensatz, da es keine partiellen Updates kennt.

    Desktop-Prüfung 14.10.2026 (Teil 2 Nr. 11): die Felder kommen aus der Signatur von
    set_veranstaltung statt aus einer Liste von Hand - eine neue Spalte ginge sonst bei
    jeder Änderung von Zeitplan-Start oder Mindestabstand still verloren. `commit` ist kein Feld: Als None
    übergeben blieb die Änderung ungespeichert (24.12.2026)."""
    aktuell = get_veranstaltung(conn) or {}
    felder = [name for name in inspect.signature(set_veranstaltung).parameters if name not in ("conn", "commit")]
    werte = {name: aktuell.get(name) for name in felder}
    werte["verein"] = werte["verein"] or ""
    werte["datum"] = werte["datum"] or ""
    werte.update(overrides)
    set_veranstaltung(conn, **werte)


class _Ablageort:
    """Gemeinsamer, veränderlicher Ablageort für alle Export-Buttons EINES Termins
    (Teilnehmer, Rangliste, Zeitplan, Ausdrucke …)
    - ein einzelnes, von allen diesen Tabs geteiltes Objekt statt
    je ein eigener String pro Tab. Wählt der Nutzer beim Speichern bewusst einen anderen
    Ordner, gilt dieser dadurch sofort auch als neuer Standard-Speicherort im jeweils
    ANDEREN Tab, statt dass beide unabhängig voneinander ihren eigenen (dann ggf.
    unterschiedlichen) Ablageort verfolgen."""

    def __init__(self, pfad: str):
        self.pfad = pfad


_DATEINAME_TEIL_MAX = 120  # Zeichen je Namensbestandteil in einem Dateinamen


def _dateiname_teil(text: str, ersatz: str = "Teilnehmer") -> str:
    """Nutzertext als Teil eines Dateinamens (Desktop-Prüfung 14.10.2026, Teil 1 Nr. 5): ohne
    Zeichen, die Windows im Dateinamen nicht erlaubt bzw. als Ordnertrenner liest - sonst
    machte „Meier/Schulz“ den Vorschlag zu Ordner plus Datei."""
    import re

    # Vor dem Ausdruck gekürzt: auf sehr langen Werten mit viel Leerraum wäre er quadratisch langsam.
    return re.sub(r'\s*[\\/:*?"<>|\x00-\x1f]+\s*', "-", (text or "")[:_DATEINAME_TEIL_MAX]).strip(" .-") or ersatz


def _export_dateiname(conn, praefix: str) -> str:
    veranstaltung = get_veranstaltung(conn)
    # Das Datum stammt aus der Termin-Datei: als Teil eines Dateinamens bereinigen (kein Pfad),
    # Sicherheitskorrektur I-3.
    roh = (veranstaltung or {}).get("datum")
    datum = _dateiname_teil(str(roh), ersatz="") if roh else ""
    return f"{praefix}_{datum}.pdf" if datum else f"{praefix}.pdf"


# UX-Test 02.10.2026, U7 (Rubrik ux_test_2026_10): PDFs landeten zwischen den
# Termin-Dateien, nach dem Speichern gab es nur eine kleine Statuszeile ("Wo ist das jetzt
# hin?"), und Importe starteten nicht dort, wo heruntergeladene Dateien liegen.
def _ausdrucke_ordner(termin_pfad: str) -> str:
    """Standard-Ablageort für PDFs und Exporte (z. B. die CSV-Teilnehmerliste) eines Termins:
    Unterordner "Ausdrucke/<Termin>" neben der Termin-Datei (Marcos Entscheidung 03.10.2026).
    Wird erst beim Speichern angelegt."""
    ordner, dateiname = os.path.split(os.path.abspath(termin_pfad))
    return os.path.join(ordner, "Ausdrucke", os.path.splitext(dateiname)[0])


def _pfad_anzeige(pfad: str) -> str:
    """Pfad in Windows-Schreibweise (Qt-Dialoge liefern "/" als Trenner)."""
    return os.path.normpath(pfad)


def _ausfuehren(dialog) -> int:
    """Zeigt einen Dialog bzw. eine Meldung modal und gibt ihn danach zum Löschen frei.
    Desktop-Prüfung 14.10.2026 (Teil 2 Nr. 9, Teil 6 Nr. 8, Teil 7, Teil 8): Dialoge mit
    Elternfenster blieben sonst bis zum Programmende als Kinder liegen - samt Inhalt (z. B.
    eingegebener Passwörter). Gelöscht wird erst beim Rücklauf in die Ereignisschleife, der
    Aufrufer kann also danach noch Werte auslesen."""
    ergebnis = dialog.exec()
    loeschen = getattr(dialog, "deleteLater", None)  # Testattrappen haben keins
    if loeschen is not None:
        loeschen()
    return ergebnis


def _ja_nein(parent, titel: str, text: str, *, vorgabe_ja: bool = False) -> bool:
    """Ja/Nein-Rückfrage mit ausdrücklich gewählter Vorgabe; True bei „Ja“. Vorgabe „Nein“
    für alles, was Daten ändert oder verwirft (Abschluss-QS 15.10.2026, A19c). Ruft
    QMessageBox.question positionell auf - Klartext und Freigabe übernimmt
    meldungsfenster_als_klartext, und Tests können die Vorgabe als fünftes Argument lesen."""
    vorgabe = QMessageBox.Yes if vorgabe_ja else QMessageBox.No
    return QMessageBox.question(parent, titel, text, QMessageBox.Yes | QMessageBox.No, vorgabe) == QMessageBox.Yes


def fehlende_formularangaben(verband: str | None, meldestelle: str | None) -> list[str]:
    """Leere Angaben, die auf dem Anmeldeformular fehlen würden („Verband“, „Meldestelle“) -
    eine Regel für die Rückfrage beim Termin-Anlegen und die Warnung beim Erzeugen des
    Formulars (UX-Test 2026-11, T7; Abschluss-QS B11)."""
    return [name for name, wert in (("Verband", verband), ("Meldestelle", meldestelle))
            if not (wert or "").strip()]


def fehlende_formularangaben_satz(fehlend: list[str]) -> str:
    """„Verband ist leer und fehlt dann auf dem Anmeldeformular“ (ohne Satzende)."""
    eins = len(fehlend) == 1
    return (f"{' und '.join(fehlend)} {'ist' if eins else 'sind'} leer und "
            f"{'fehlt' if eins else 'fehlen'} dann auf dem Anmeldeformular")


@contextlib.contextmanager
def _wartecursor():
    """Wartecursor für längere Arbeiten (z. B. Exporte, Sicherung und Wiederherstellen,
    Ansichtswechsel), sicher wieder zurückgesetzt (Teil 6 Nr. 7)."""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def _zeilen_umbrechen(text: str, schrift: QFont, breite: int, hoechstens: int) -> tuple[list[str], bool]:
    """Bricht `text` auf höchstens so viele Zeilen um, die letzte endet notfalls mit „…“. Lange Pfade ohne
    Leerzeichen brechen mitten im Wort. Liefert die Zeilen und ob etwas fehlt."""
    text = text.replace("\n", "\u2028")
    roh = text.encode("utf-16-le")  # Qt zählt in UTF-16, Python in Zeichen
    anordnung = QTextLayout(text, schrift)
    regel = QTextOption()
    regel.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
    anordnung.setTextOption(regel)
    grenzen = []
    anordnung.beginLayout()
    while len(grenzen) < hoechstens:
        zeile = anordnung.createLine()
        if not zeile.isValid():
            break
        zeile.setLineWidth(max(breite, 1))
        grenzen.append((zeile.textStart(), zeile.textStart() + zeile.textLength()))
    anordnung.endLayout()

    def stueck(von: int, bis: int | None) -> str:
        return roh[2 * von:None if bis is None else 2 * bis].decode("utf-16-le", "replace").strip("\u2028 ")

    zeilen = [stueck(a, b) for a, b in grenzen]
    gekuerzt = bool(grenzen) and bool(stueck(grenzen[-1][1], None))
    if gekuerzt:
        rest = stueck(grenzen[-1][0], None).replace("\u2028", " ")
        zeilen[-1] = QFontMetrics(schrift).elidedText(rest, Qt.ElideRight, breite)
    return zeilen, gekuerzt


def _klartext_tooltip(text: str) -> str:
    """Sicherheitsprüfung 03.10.2026, S-1: Tooltips deutet Qt automatisch als HTML, sobald
    der Text danach aussieht. Enthält er Namen aus Importen, wird er deshalb maskiert und
    ausdrücklich als Rich Text ausgezeichnet - so erscheint er immer wörtlich. Gilt für jeden
    Tooltip mit Werten aus Dateien oder Importen (D-8, A-1)."""
    return "<qt>" + html.escape(text).replace("\n", "<br>") + "</qt>"


def _url_oeffnen(parent, url: QUrl, anzeige: str) -> bool:
    """Öffnet `url` mit dem Standardprogramm. Desktop-Prüfung 14.10.2026 (Teil 9 Nr. 10):
    QDesktopServices.openUrl meldet einen Fehlschlag nur über den Rückgabewert (z. B. Linux
    ohne xdg-open, keine Anwendung für .pdf/.csv) - dann jetzt eine Meldung mit `anzeige`
    (Pfad bzw. Adresse) zum Öffnen von Hand, statt dass einfach nichts passiert."""
    if QDesktopServices.openUrl(url):
        return True
    QMessageBox.warning(
        parent, "Öffnen nicht möglich",
        f"Es ließ sich kein Programm zum Öffnen starten. Bitte von Hand öffnen:\n\n{anzeige}",
    )
    return False


def _ordner_zeigen(pfad: str, parent=None) -> None:
    """Öffnet den Explorer mit markierter Datei (Windows) bzw. den Ordner."""
    if sys.platform == "win32" and os.path.isfile(pfad):
        import subprocess

        try:
            # Desktop-Prüfung 14.10.2026 (Teil 6 Nr. 9): Pfad selbst in Anführungszeichen - die
            # Listenform quotet nur bei Leerzeichen, und der Explorer trennt sonst am Komma.
            subprocess.Popen(f'explorer /select,"{_pfad_anzeige(pfad)}"')
            return
        except OSError:
            pass  # Rückfall: den Ordner über Qt öffnen
    ordner = os.path.dirname(pfad) if os.path.isfile(pfad) else pfad
    _url_oeffnen(parent, QUrl.fromLocalFile(ordner), _pfad_anzeige(ordner))


def _datei_gespeichert_melden(
    parent, pfad: str, titel: str, datei_oeffnen_text: str | None = "PDF öffnen", hinweis: str | None = None,
) -> None:
    """Meldung nach dem Speichern mit den nächsten Schritten [PDF öffnen] [Ordner zeigen]
    [OK] - statt nur einer leicht übersehenen Statuszeile."""
    box = QMessageBox(parent)
    box.setTextFormat(Qt.PlainText)  # S-1: Pfade/Namen nie als HTML deuten
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(titel)
    box.setText(f"Gespeichert unter:\n{_pfad_anzeige(pfad)}")
    if hinweis:
        box.setInformativeText(hinweis)
    oeffnen_btn = box.addButton(datei_oeffnen_text, QMessageBox.ActionRole) if datei_oeffnen_text else None
    ordner_btn = box.addButton("Ordner zeigen", QMessageBox.ActionRole)
    box.setDefaultButton(box.addButton(QMessageBox.Ok))
    _ausfuehren(box)
    if oeffnen_btn is not None and box.clickedButton() is oeffnen_btn:
        _url_oeffnen(parent, QUrl.fromLocalFile(pfad), _pfad_anzeige(pfad))
    elif box.clickedButton() is ordner_btn:
        _ordner_zeigen(pfad, parent)


# Startordner der Import-Dialoge: zuerst "Downloads" (dort landen per E-Mail empfangene
# Anmeldungen/Listen), danach der zuletzt für einen Import benutzte Ordner.
_letzter_import_ordner: str | None = None


def _import_startordner() -> str:
    if _letzter_import_ordner and os.path.isdir(_letzter_import_ordner):
        return _letzter_import_ordner
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    return downloads if os.path.isdir(downloads) else os.path.expanduser("~")


def _import_ordner_merken(pfad: str) -> None:
    global _letzter_import_ordner
    if pfad:
        _letzter_import_ordner = os.path.dirname(pfad)


_OHNE_NACHFRAGE_SCHLUESSEL = "export/ohne_nachfrage"


def _ohne_nachfrage_lesen() -> bool:
    """Einstellung „Dateien ohne Nachfrage im Ablageort speichern“ (Marco 10.11.2026)."""
    wert = QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP).value(
        _OHNE_NACHFRAGE_SCHLUESSEL, True)  # Standard an (Marco 12.11.2026)
    return wert in (True, "true", "True", 1, "1")


def _ohne_nachfrage_speichern(an: bool) -> None:
    QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP).setValue(
        _OHNE_NACHFRAGE_SCHLUESSEL, bool(an))


_SICHERUNG_VOR_LOESCHEN_SCHLUESSEL = "teilnehmer/sicherung_vor_loeschen"


def _sicherung_vor_loeschen_lesen() -> bool:
    """Schalter „Vor dem Löschen eine Sicherung anlegen“ (Marco 12.11.2026), Standard an."""
    wert = QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP).value(
        _SICHERUNG_VOR_LOESCHEN_SCHLUESSEL, True)
    return wert in (True, "true", "True", 1, "1")


def _sicherung_vor_loeschen_speichern(an: bool) -> None:
    QSettings(desktop_darstellung._SETTINGS_ORG, desktop_darstellung._SETTINGS_APP).setValue(
        _SICHERUNG_VOR_LOESCHEN_SCHLUESSEL, bool(an))


def _freier_dateipfad(pfad: str) -> str:
    """Hängt „ (2)“, „ (3)“ … an den Dateinamen, solange die Datei schon existiert - ohne
    Nachfrage wird nie eine vorhandene Datei überschrieben."""
    wurzel, endung = os.path.splitext(pfad)
    kandidat, nummer = pfad, 2
    while os.path.exists(kandidat):
        kandidat = f"{wurzel} ({nummer}){endung}"
        nummer += 1
    return kandidat


def _speicherort_waehlen(parent, ablageort: _Ablageort, titel: str, vorschlag_dateiname: str,
                         dateifilter: str = "PDF-Datei (*.pdf)") -> str | None:
    if _ohne_nachfrage_lesen():
        # Marco 10.11.2026: am Prüfungstag viele Ausdrucke hintereinander - ohne Speichern-Dialog
        # direkt in den Ablageort, eine vorhandene Datei bleibt erhalten (Nummer im Namen).
        try:
            os.makedirs(ablageort.pfad, exist_ok=True)
        except OSError:
            pass
        # Nur der Dateiname zählt: ohne Nachfrage darf der Ort nie außerhalb des Ablageorts liegen
        # (Sicherheitskorrektur I-3).
        dateiname = os.path.basename(vorschlag_dateiname.replace("\\", "/")) or "Datei"
        return _freier_dateipfad(os.path.join(ablageort.pfad, dateiname))
    try:
        # Der Ausdrucke-Ordner (siehe _ausdrucke_ordner) entsteht erst hier - sonst würde
        # der Dialog bei einem fehlenden Ordner an einer anderen Stelle starten.
        os.makedirs(ablageort.pfad, exist_ok=True)
    except OSError:
        pass
    vorschlag_pfad = os.path.join(ablageort.pfad, vorschlag_dateiname)
    pfad, _ = QFileDialog.getSaveFileName(parent, titel, vorschlag_pfad, dateifilter)
    if not pfad:
        return None
    return pfad


def _export_fehler_anzeigen(parent, exc: Exception, datei_art: str = "PDF") -> None:
    """Desktop-Prüfung 14.10.2026 (Teil 9 Nr. 5): Nur ein Dateifehler liegt am Zielpfad bzw.
    an einer geöffneten Datei; jeder andere Fehler ist ein Programmfehler und kommt ins
    Absturzprotokoll (siehe _fehlertext). `datei_art`: „PDF“ oder „CSV“."""
    if isinstance(exc, OSError):
        text = f"Die {datei_art}-Datei konnte nicht gespeichert werden.\n\n{_klartext_fehler(exc)}"
    else:
        text = f"Die {datei_art}-Datei konnte nicht erstellt werden.\n\n{_fehlertext(exc)}"
    QMessageBox.critical(parent, f"{datei_art}-Datei konnte nicht erstellt werden", text)


def _heute() -> datetime.date:
    """Heutiger Tag - eigene Funktion, damit Tests und Bilder einen festen Tag einsetzen können."""
    return datetime.date.today()


@contextlib.contextmanager
def _kurz_warten(conn):
    """Darin wartet die Verbindung auf eine fremde Sperre unter einer Sekunde statt mehrerer (unter Windows trotz
    der 200 ms unten rund 0,7 s), danach wieder wie vorher. Für Nebensachen, bei denen das Fenster nicht
    einfrieren darf."""
    wartezeit = conn.execute("PRAGMA busy_timeout").fetchone()[0]
    conn.execute(f"PRAGMA busy_timeout = {min(wartezeit, 200)}")
    try:
        yield
    finally:
        conn.execute(f"PRAGMA busy_timeout = {int(wartezeit)}")


def _vermerk_versuchen(conn, vermerken) -> None:
    """Führt `vermerken()` für die Checkliste aus, einschließlich aller Lesezugriffe: Die Datei ist da schon
    geschrieben, ein Fehler (z. B. Termin gerade gesperrt) geht deshalb nur ins Absturzprotokoll. Auf eine fremde
    Sperre wird nur kurz gewartet, sonst käme die Meldung „gespeichert“ erst nach Sekunden."""
    try:
        with _kurz_warten(conn):
            vermerken()
    except Exception as exc:  # noqa: BLE001 - ein fehlender Hinweis darf den Export nicht stören
        fehler_protokollieren(exc)


def _erstellt_merken(conn, kennung: str, stand: str | None = None) -> None:
    """Vermerkt „heute erstellt“ für die Checkliste; bei „sicherung“ mit dem gesicherten Stand (db.termin_stand)."""
    def vermerken() -> None:
        veranstaltung = get_veranstaltung(conn)
        ausdrucke = {**checkliste.ausdrucke_lesen(veranstaltung), kennung: _heute()}
        neuer_stand = stand if kennung == "sicherung" else checkliste.sicherung_stand(veranstaltung)
        speichere_ausdrucke(conn, checkliste.ausdrucke_als_text(ausdrucke, neuer_stand))

    _vermerk_versuchen(conn, vermerken)


def _ausdruck_vermerken(conn, vorschlag: str) -> None:
    """Nach jedem gespeicherten Export (Marco 23.12.2026): Gehört die Datei zu einem Punkt der Checkliste, merkt
    sich die Termin-Datei den Tag. Erkannt am vorgeschlagenen Dateinamen (checkliste.AUSDRUCK_DATEINAMEN); die
    Ansichten müssen dafür nichts tun, solange sie ihn mit _export_dateiname bilden."""
    if conn is None:
        return

    def vermerken() -> None:
        if vorschlag.startswith(checkliste.QUITTUNG_DATEINAME):
            _erstellt_merken(conn, "abrechnung")
            return
        als_pdf = os.path.splitext(vorschlag)[0] + ".pdf"
        for kennung, praefix in checkliste.AUSDRUCK_DATEINAMEN.items():
            if als_pdf == _export_dateiname(conn, praefix):
                _erstellt_merken(conn, kennung)

    _vermerk_versuchen(conn, vermerken)


def _datei_exportieren(parent, ablageort: "_Ablageort", status_label: QLabel, titel: str,
                       vorschlag: str, export_fn, status_text, *, dateifilter: str = "PDF-Datei (*.pdf)",
                       datei_art: str = "PDF", datei_oeffnen_text: str = "PDF öffnen",
                       hinweis: str | None = None, meldung_titel: str | None = None) -> None:
    """Gemeinsamer Ablauf aller Exporte (Desktop-Prüfung 14.10.2026, Teil 6 Nr. 11; CSV seit
    15.10.2026, H3): Speicherort wählen, export_fn(pfad) aufrufen, Fehler melden, Status setzen
    und die Meldung „gespeichert“ zeigen. `status_text` ist ein fester Text oder eine Funktion
    Ergebnis -> Text (z. B. „N Bewertungsbögen gespeichert“); er ist auch Titel der Meldung,
    außer `meldung_titel` ist angegeben."""
    pfad = _speicherort_waehlen(parent, ablageort, titel, vorschlag, dateifilter)
    if not pfad:
        return
    try:
        with _wartecursor():
            ergebnis = export_fn(pfad)
    except Exception as exc:  # noqa: BLE001 - Unterscheidung in _export_fehler_anzeigen
        _export_fehler_anzeigen(parent, exc, datei_art)
        return
    # Merkt sich den gewählten Ordner (siehe _Ablageort oben), damit der nächste Speichern-Dialog in jeder
    # Ansicht dort beginnt - erst jetzt: Ein Ordner, in dem das Speichern scheitert, wird nicht Ablageort.
    ablageort.pfad = os.path.dirname(pfad)
    _ausdruck_vermerken(getattr(parent, "conn", None), vorschlag)
    text = status_text(ergebnis) if callable(status_text) else status_text
    status_label.setText(f"{text}: {_pfad_anzeige(pfad)}")
    _datei_gespeichert_melden(parent, pfad, meldung_titel or text, datei_oeffnen_text=datei_oeffnen_text,
                              hinweis=hinweis)


def _pdf_exportieren(parent, ablageort: "_Ablageort", status_label: QLabel, titel: str,
                     vorschlag: str, export_fn, status_text, hinweis: str | None = None) -> None:
    """PDF-Export über den gemeinsamen Ablauf _datei_exportieren."""
    _datei_exportieren(parent, ablageort, status_label, titel, vorschlag, export_fn, status_text, hinweis=hinweis)


def _bewertungsbogen_fuer_teilnehmer(parent, conn, ablageort: "_Ablageort", status_label: QLabel,
                                     teilnehmer_id: int) -> None:
    """Bewertungsbogen (PDF) für genau einen Teilnehmer - gemeinsam für die Ansichten Teilnehmer,
    Ergebnisse eintragen und Rangliste (Marco 10.11.2026). Beim Dreikampf wahlweise zwei Seiten
    oder drei Blätter (je Disziplin)."""
    from db import get_teilnehmer

    if not ergebnisse_klaeren(parent, ERSTELLEN, teilnehmer_id):
        return
    t = get_teilnehmer(conn, teilnehmer_id)
    if t is None:  # in einem zweiten Programmfenster gelöscht
        status_label.setText("Kein Bewertungsbogen: Der Teilnehmer wurde inzwischen gelöscht.")
        return
    start_teil = str(t["startnummer"]) if t["startnummer"] is not None else "ohne-Nr"
    vorschlag = f"Bewertungsbogen_{start_teil}_{_dateiname_teil(t['nachname'])}.pdf"
    je_disziplin = False
    if t["art"] == "DK":
        frage = QMessageBox(parent)
        frage.setIcon(QMessageBox.Question)
        frage.setWindowTitle("Bewertungsbogen Dreikampf")
        frage.setText("Wie soll der Bewertungsbogen aussehen?")
        zwei_btn = frage.addButton("Zwei Seiten", QMessageBox.AcceptRole)
        drei_btn = frage.addButton("Drei Blätter (je Disziplin)", QMessageBox.AcceptRole)
        abbrechen_btn = frage.addButton("Abbrechen", QMessageBox.RejectRole)
        frage.setDefaultButton(zwei_btn)
        frage.setEscapeButton(abbrechen_btn)
        frage.exec()
        if frage.clickedButton() is drei_btn:
            je_disziplin = True
            vorschlag = vorschlag.replace(".pdf", "_je-Disziplin.pdf")
        elif frage.clickedButton() is not zwei_btn:
            return
    _pdf_exportieren(parent, ablageort, status_label, "Bewertungsbogen speichern", vorschlag,
                     lambda pfad: pdf_export.erstelle_bewertungsbogen_pdf(
                         conn, teilnehmer_id, pfad, je_disziplin=je_disziplin),
                     "Bewertungsbogen gespeichert")


def _name_passt(suchtext: str, *felder) -> bool:
    """Suchfeld „Name/Hund“ (Marco 10.11.2026): jedes durch Leerzeichen getrennte Wort muss
    in einem der Felder vorkommen (ohne Beachtung von Groß-/Kleinschreibung)."""
    woerter = suchtext.casefold().split()
    if not woerter:
        return True
    text = " ".join(str(f) for f in felder if f).casefold()
    return all(w in text for w in woerter)


def _kontextmenue_bauen(tabelle, eintraege, allgemein, auf_zeile: bool, zellen_eintraege=()):
    """Baut das Rechtsklick-Menü (siehe _kontextmenue_aus_knoepfen). Auf leerer Fläche unter den
    Zeilen (`auf_zeile` False) bleiben nur die Knöpfe in `allgemein` bedienbar, alle anderen
    sind grau - sie würden sonst auf eine zuvor markierte, nicht angeklickte Zeile wirken.
    `zellen_eintraege` (Text, Funktion) stehen zuoberst, durch eine Linie getrennt."""
    from PySide6.QtWidgets import QMenu

    menue = QMenu(tabelle)
    for text, funktion in zellen_eintraege:
        menue.addAction(text).triggered.connect(lambda _=False, f=funktion: f())
    if zellen_eintraege:
        menue.addSeparator()
    for knopf in eintraege:
        if knopf is None:
            menue.addSeparator()
            continue
        aktion = menue.addAction(text_ohne_kuerzel(knopf.text()))
        aktion.setEnabled(knopf.isEnabled() and (auf_zeile or knopf in allgemein))
        aktion.triggered.connect(lambda _=False, k=knopf: k.click())
    return menue


def _kontextmenue_aus_knoepfen(tabelle, eintraege, allgemein=(), zusatz=None) -> None:
    """Rechtsklick-Menü für eine Tabelle: `eintraege` sind Knöpfe des Reiters; das Menü zeigt
    ihre aktuelle Beschriftung, gesperrte Knöpfe grau, und löst bei Auswahl den Klick aus
    (Marco 10.11.2026, UI-Abgleich: alles ging nur über die Knöpfe unter der Tabelle).
    Ein Eintrag `None` ergibt eine Trennlinie. Das Menü erscheint auch auf der leeren Fläche
    unter den Zeilen; dort gelten nur die Knöpfe in `allgemein` (die nicht an eine Zeile
    gebunden sind, z. B. „Alle Ergebnisse speichern“).
    `zusatz(index)` (optional) liefert Einträge (Text, Funktion) für die angeklickte Zelle, die
    über den Knöpfen stehen (B20: „Notiz zu … “ in der Ergebniserfassung)."""
    def anzeigen(position) -> None:
        index = tabelle.indexAt(position)
        if index.isValid() and not tabelle.selectionModel().isRowSelected(index.row(), index.parent()):
            tabelle.selectRow(index.row())  # wie im Explorer: Rechtsklick markiert die Zeile
        zellen_eintraege = zusatz(index) if zusatz is not None and index.isValid() else ()
        menue = _kontextmenue_bauen(tabelle, eintraege, allgemein, index.isValid(), zellen_eintraege)
        menue.exec(tabelle.viewport().mapToGlobal(position))

    tabelle.setContextMenuPolicy(Qt.CustomContextMenu)
    tabelle.customContextMenuRequested.connect(anzeigen)


def text_ohne_kuerzel(text: str) -> str:
    """Text für eine Beschriftung (Haken, Knopf, Gruppentitel), in der ein „&“ in Qt ein Tastenkürzel einleitet:
    „&“ wird verdoppelt, damit eigene Texte (Richtername, Checklistenpunkt) unverändert erscheinen
    (Durchsicht 28.11.2026)."""
    return text.replace("&", "&&")


def laufwerksart(pfad: str) -> str | None:
    """„USB-Stick (Wechseldatenträger)“ oder „Netzlaufwerk“, wenn `pfad` unter Windows auf einem
    solchen liegt, sonst None (feste Platte, andere Systeme, unbekannt) - Marco 10.11.2026."""
    if os.name != "nt" or not pfad:
        return None
    try:
        import ctypes

        absolut = os.path.abspath(pfad)
        if absolut.startswith(("\\\\?\\", "\\\\.\\")):
            absolut = absolut[4:]  # Langpfad-/Geräte-Präfix: weiter mit dem eigentlichen Laufwerk
            if absolut.upper().startswith("UNC\\"):
                return "Netzlaufwerk"
        elif absolut.startswith("\\\\"):
            return "Netzlaufwerk"  # \\Server\Freigabe
        laufwerk = os.path.splitdrive(absolut)[0]
        if not laufwerk:
            return None
        art = ctypes.windll.kernel32.GetDriveTypeW(laufwerk + "\\")
    except (OSError, AttributeError, ValueError):
        return None
    return {2: "USB-Stick (Wechseldatenträger)", 4: "Netzlaufwerk"}.get(art)


def _ablageort_ordner_oeffnen(parent, ablageort: "_Ablageort") -> None:
    """„Ablageort öffnen“: zeigt den Ordner der PDFs im Dateimanager - gemeinsam für alle
    Ansichten mit diesem Knopf (Marco 10.11.2026, UI-Abgleich: vorher nur in zwei Ansichten)."""
    if os.path.basename(os.path.dirname(ablageort.pfad)) == "Ausdrucke":
        try:
            os.makedirs(ablageort.pfad, exist_ok=True)
        except OSError:
            pass  # Meldung "existiert nicht" folgt direkt darunter
    if not os.path.isdir(ablageort.pfad):
        QMessageBox.warning(
            parent, "Ordner nicht gefunden",
            f"Der Ablageort „{_pfad_anzeige(ablageort.pfad)}“ existiert nicht (mehr).",
        )
        return
    _url_oeffnen(parent, QUrl.fromLocalFile(ablageort.pfad), _pfad_anzeige(ablageort.pfad))


def _anmeldeformular_pdf_speichern(parent, conn, ablageort: "_Ablageort", status_label: QLabel) -> None:
    """Leeres, ausfüllbares Anmeldeformular als PDF speichern - gemeinsam für die Ansichten
    „Ausdrucke“ und „Meldungen einlesen“ (Marco 10.11.2026, UI-Abgleich)."""
    from db import angebotene_pruefungen

    # Ohne angebotene Prüfungen gäbe es nichts anzukreuzen (erstelle_anmeldeformular_pdf
    # wirft dann ValueError) - Hinweis deshalb schon VOR dem Speichern-Dialog statt
    # danach als irreführende "Export fehlgeschlagen (Zielpfad ...)"-Meldung.
    veranstaltung = get_veranstaltung(conn)
    if not angebotene_pruefungen(veranstaltung):
        QMessageBox.information(
            parent, "Keine Prüfungen ausgewählt",
            "Bitte zuerst in den Veranstaltungsdaten („Termindaten“ → "
            "„Veranstaltungsdaten bearbeiten…“) die angebotenen Prüfungen auswählen.",
        )
        return
    # UX-Test 2026-11, T7 (Marco 04.11.2026): Fehlen Verband oder Meldestelle, noch einmal
    # warnen - beim Anlegen des Termins wird die Rückfrage leicht weggeklickt.
    fehlend = fehlende_formularangaben(veranstaltung.get("verband"), veranstaltung.get("meldestelle"))
    if fehlend and not _ja_nein(
        parent, "Angaben fehlen auf dem Formular",
        fehlende_formularangaben_satz(fehlend) + "."
        + (" Die Teilnehmer wissen so nicht, wohin sie die Meldung schicken sollen."
           if "Meldestelle" in fehlend else "")
        + "\n\nNachtragen kannst du das in den „Termindaten“ über „Veranstaltungsdaten "
        "bearbeiten…“.\n\nTrotzdem jetzt erstellen?",
    ):
        return
    _pdf_exportieren(
        parent, ablageort, status_label, "Anmeldeformular speichern",
        _export_dateiname(conn, "Anmeldeformular"),
        lambda pfad: pdf_export.erstelle_anmeldeformular_pdf(conn, pfad),
        "Anmeldeformular gespeichert",
    )


def _zeitplan_pdf_exportieren(parent, conn, ablageort: "_Ablageort", status_label: QLabel) -> None:
    """Gemeinsame Umsetzung für den Zeitplan-PDF-Export - vorher wortgleich in
    ZeitplanTab._pdf_exportieren und ExportTab._zeitplan_exportieren dupliziert."""
    # UX-Test 02.10.2026, U2: nicht unbemerkt einen Plan mit doppelt eingeplanten Teams
    # verschicken.
    if zeitplan_schaeden(conn)[0]:
        QMessageBox.warning(
            parent, "Zeitplan nicht lesbar",
            "Der Zeitplan dieses Termins ist beschädigt, deshalb entsteht kein PDF. Was nicht lesbar ist und was "
            "hilft, steht in der Ansicht „Zeitplan“.")
        return
    doppelt = [zeitplan_bezeichnung(g["art"], g["stufe"], g["disziplin"])
               for g in zeitplan_gruppen_status(conn) if len(g["bloecke"]) > 1]
    if doppelt and not _ja_nein(  # UX-Test 12/2026
        parent, "Prüfungen doppelt eingeplant",
        f"Doppelt eingeplant: {', '.join(doppelt)}. Im PDF hätte dort jedes Team mehr als eine Startzeit.\n\n"
        "Trotzdem als PDF speichern?",
    ):
        return
    konflikte = zeitplan_ueberschneidungen(conn)
    if konflikte:
        if not _ja_nein(
            parent, "Überschneidungen im Zeitplan",
            f"Im Zeitplan gibt es {len(konflikte)} Überschneidung(en): Teams bzw. Hundeführer stehen gleichzeitig "
            "bzw. ohne Mindestabstand an zwei Stellen (im „Zeitplan“ rot markiert).\n\n"
            "Trotzdem als PDF speichern?",
        ):
            return
    _pdf_exportieren(parent, ablageort, status_label, "Zeitplan speichern", _export_dateiname(conn, "Zeitplan"),
                     lambda pfad: pdf_export.erstelle_zeitplan_pdf(conn, pfad), "Zeitplan gespeichert",
                     hinweis=zeitplan_start_hinweis(get_veranstaltung(conn)) or None)


def _responsive_schriftgroesse(breite: int, schmal: int = 480, breit: int = 900, pt_schmal: float = 8.0, pt_breit: float = 10.0) -> float:
    """Berechnet eine Schriftgröße (pt) zwischen pt_schmal und pt_breit, linear nach
    der Fensterbreite interpoliert - damit Beschriftungen (Spaltenköpfe, Filter- und
    Hinweistexte) bei kleineren Fenstern nicht abgeschnitten werden, sondern lesbar
    kleiner dargestellt werden, statt der Anwendung eine Mindestbreite vorzuschreiben.
    Mal dem Faktor der gewählten Schriftgröße (UX-Test 03.11.2026, X2)."""
    faktor = desktop_darstellung.schrift_faktor()
    if breite <= schmal:
        return pt_schmal * faktor
    if breite >= breit:
        return pt_breit * faktor
    anteil = (breite - schmal) / (breit - schmal)
    return (pt_schmal + anteil * (pt_breit - pt_schmal)) * faktor


def _ergebnis_spaltenbreiten_verteilen(
    natuerliche_breiten: list[int],
    minimum_breiten: list[int],
    verfuegbare_breite: int,
    harte_minima: list[int] | None = None,
) -> list[int]:
    """Passt Spaltenbreiten proportional an verfuegbare_breite an, ohne minimum_breiten zu
    unterschreiten - für die Ergebniserfassung (Nutzerwunsch 22.09.: Tabelle soll bei
    maximiertem Fenster ohne horizontales Scrollen auf den Bildschirm passen). Reicht der
    Platz bereits, bleiben die natürlichen Breiten unverändert (der Rest geht an die
    gestreckte Status-Spalte, siehe setStretchLastSection in ErgebnisTab). Reicht selbst das
    Zusammenstauchen auf die Minima nicht aus (Fenster schmaler als die Summe aller Minima)
    UND ist kein harte_minima übergeben, werden die Minima zurückgegeben - ein Scrollbalken
    ist dann der akzeptierte Fallback, kein Fehler. Reine Funktion ohne Qt-Abhängigkeit,
    daher direkt testbar.

    Mehrstufig statt ein einziger globaler Faktor (QS-Fund 22.09.): Spalten, deren Minimum
    bereits ihrer natürlichen Breite entspricht (z.B. Start-Nr./Name/Hund/Art-LK - reiner
    Text, der nicht schrumpfen soll), schrumpfen NIE, unabhängig vom globalen Faktor. Würde
    deren volle natürliche Breite dennoch in die Faktor-Berechnung einfließen, bekämen die
    tatsächlich schrumpfbaren Spalten (Punkte/Checkbox-Spalten) zu wenig abgezogen und die
    Summe würde verfuegbare_breite trotzdem überschreiten. Stattdessen iterativ: Spalten, die
    ihr Minimum erreichen (oder es sowieso schon sind), werden mit exakt ihrem Minimum aus
    der Verteilung herausgenommen, der verbleibende Faktor wird nur noch aus den übrigen
    (noch nicht fixierten) Spalten neu berechnet - bis sich nichts mehr ändert.

    Rundungs-Korrektur (CI-Regression 22.09., gefunden über test_ergebnis_tabelle_passt_bei_
    typischer_maximierter_breite_ohne_scrollbalken): das obige round() je Spalte kann die
    Summe der Zielbreiten trotzdem noch über verfuegbare_breite hinausschieben, wenn keine
    der offenen Spalten dabei ihr Minimum erreicht (z.B. natuerlich=[3]*10, minima=[0]*10,
    verfuegbare_breite=27 -> jede Spalte rundet 2.7 auf 3, Summe 30 > 27). Deshalb danach
    eine Korrektur-Passe: liegt die Summe noch über verfuegbare_breite, wird Spalten mit
    noch vorhandenem Spielraum (ziel > minimum) reihum je 1px abgezogen (größter Spielraum
    zuerst), bis die Summe passt oder keine Spalte mehr Spielraum hat.

    harte_minima-Fallback (CI-Regression 22.09., Fortsetzung: trat auf CI/Linux mit anderen
    Schriftmetriken als lokal unter Windows selbst nach obiger Rundungs-Korrektur weiter
    auf): reicht selbst das Zusammenstauchen auf minimum_breiten knapp nicht - z.B. weil
    andere Fonts die headertext-basierten Minima ein paar Pixel breiter messen als lokal -,
    UND ist harte_minima übergeben (je Spalte ein inhaltsbasiertes, i.d.R. niedrigeres
    Minimum ohne Kopfzeilen-Padding-Reserve), wird eine zweite Korrektur-Passe mit
    harte_minima statt minimum_breiten als Untergrenze versucht. Der Nutzerwunsch "kein
    Scrollbalken bei maximiertem Fenster" wiegt damit schwerer als ein paar Pixel
    Kopfzeilen-Luft - erst wenn auch harte_minima nicht ausreicht, bleibt der
    Scrollbalken-Fallback. Ohne harte_minima (Standard, `None`) ist das Verhalten exakt wie
    vorher."""
    ziel = list(natuerliche_breiten)
    gesamt = sum(ziel)
    if gesamt <= 0 or gesamt <= verfuegbare_breite:
        return ziel

    offen = list(range(len(ziel)))
    while offen:
        fixiert_summe = sum(minimum_breiten[i] for i in range(len(ziel)) if i not in offen)
        rest_budget = max(verfuegbare_breite - fixiert_summe, 0)
        rest_gesamt = sum(natuerliche_breiten[i] for i in offen)
        if rest_gesamt <= 0:
            break
        faktor = rest_budget / rest_gesamt

        neu_fixiert = []
        for i in offen:
            kandidat = round(natuerliche_breiten[i] * faktor)
            if kandidat <= minimum_breiten[i]:
                ziel[i] = minimum_breiten[i]
                neu_fixiert.append(i)
            else:
                ziel[i] = kandidat
        if not neu_fixiert:
            break
        offen = [i for i in offen if i not in neu_fixiert]

    def _reihum_abziehen(untergrenzen: list[int], ueberschuss: int) -> int:
        spielraum = [i for i in range(len(ziel)) if ziel[i] > untergrenzen[i]]
        spielraum.sort(key=lambda i: ziel[i] - untergrenzen[i], reverse=True)
        pos = 0
        while ueberschuss > 0 and spielraum:
            i = spielraum[pos % len(spielraum)]
            if ziel[i] > untergrenzen[i]:
                ziel[i] -= 1
                ueberschuss -= 1
                pos += 1
            else:
                spielraum.remove(i)
        return ueberschuss

    ueberschuss = sum(ziel) - verfuegbare_breite
    if ueberschuss > 0:
        ueberschuss = _reihum_abziehen(minimum_breiten, ueberschuss)
    if ueberschuss > 0 and harte_minima is not None:
        _reihum_abziehen(harte_minima, ueberschuss)

    return ziel


def _fehler_anzeigen(parent, exc: Exception) -> None:
    """Zeigt einen Datenbankfehler (z.B. verletzte Fachregel) als Dialog statt die App abstürzen zu lassen."""
    QMessageBox.critical(
        parent,
        "Eingabe konnte nicht gespeichert werden",
        f"Die Daten verletzen eine Fachregel und wurden nicht gespeichert:\n\n{exc}",
    )


# Desktop-Prüfung 14.10.2026 (Teil 9 Nr. 6): typische SQLite-Fehlertexte und ihre Erklärung
# in Klartext.
_SQLITE_KLARTEXT = (
    (("readonly",), "Die Termin-Datei ist schreibgeschützt (z. B. schreibgeschützter USB-Stick "
                    "oder Dateieigenschaften „Schreibgeschützt“)."),
    (("locked", "busy"), "Die Termin-Datei ist gerade von einem anderen Programm gesperrt (z. B. "
                         "Synchronisierung, Virenscanner oder ein zweites Programmfenster). Bitte "
                         "kurz warten und es erneut versuchen."),
    (("disk is full",), "Der Datenträger ist voll."),
    (("disk i/o error",), "Die Termin-Datei ist nicht erreichbar (z. B. USB-Stick abgezogen oder "
                          "Netzlaufwerk getrennt)."),
    (("unable to open",), "Die Termin-Datei lässt sich nicht öffnen bzw. anlegen (z. B. Ordner "
                          "fehlt, USB-Stick abgezogen oder Netzlaufwerk getrennt)."),
    # Offene Punkte O2 (Marco 18.10.2026): Abbruch durch db.lesen_begrenzen ("interrupted",
    # sonst setzt niemand eine Schrittgrenze) bzw. Befund von quick_check ("malformed").
    (("interrupted",), SCHRITTGRENZE_TEXT),
    (("malformed",), "Die Termin-Datei ist beschädigt."),
    (("not a database",), "Die Datei ist beschädigt oder keine Termin-Datei."),
)


def _datei_klartext(exc: OSError) -> str | None:
    """Erklärung zu den erwartbaren Dateifehlern (Teil 9 Nr. 6, Teil 5 Nr. 4)."""
    if exc.errno == errno.ENOSPC:
        return "Der Datenträger ist voll."
    if isinstance(exc, PermissionError):
        return ("Die Datei ist schreibgeschützt oder gerade in einem anderen Programm geöffnet "
                "(z. B. Excel oder eine PDF-Anzeige). Bitte die Datei dort schließen und es "
                "erneut versuchen.")
    if isinstance(exc, FileNotFoundError):
        return ("Die Datei bzw. der Ordner wurde nicht gefunden (z. B. USB-Stick abgezogen, "
                "Netzlaufwerk getrennt oder Datei verschoben).")
    return None


def _technischer_text(exc: BaseException) -> str:
    """Technischer Fehlertext für die Klammer „(Technisch: …)“. str(OSError) zeigt den Pfad
    als repr() - unter Windows mit doppelten Backslashes (Teil 5 Nr. 4); deshalb Fehlertext
    und Pfad einzeln."""
    if isinstance(exc, OSError) and exc.strerror:
        if isinstance(exc.filename, (str, bytes, os.PathLike)):
            return f"{exc.strerror}: {_pfad_anzeige(os.fsdecode(exc.filename))}"
        return exc.strerror
    return str(exc) or type(exc).__name__


def _klartext_fehler(exc: BaseException) -> str:
    """Verständliche Beschreibung eines erwartbaren Datei- oder Datenbankfehlers; der
    technische Text steht in Klammern dahinter. Unbekannte Fehler bleiben beim technischen
    Text."""
    technisch = _technischer_text(exc)
    erklaerung = None
    if isinstance(exc, sqlite3.Error):
        klein = technisch.lower()
        erklaerung = next((e for stichworte, e in _SQLITE_KLARTEXT
                           if any(wort in klein for wort in stichworte)), None)
    elif isinstance(exc, OSError):
        erklaerung = _datei_klartext(exc)
    if erklaerung:
        return f"{erklaerung}\n\n(Technisch: {technisch})"
    return technisch


def _fehlertext(exc: BaseException) -> str:
    """Text für die Meldung eines breiten Fängers (`except Exception`). Desktop-Prüfung
    14.10.2026 (Teil 9 Nr. 5, Teil 10 Nr. 6): Datei- und Datenbankfehler sind erwartbar und
    erscheinen in Klartext; alles andere ist ein Programmfehler - der kommt samt Traceback
    ins Absturzprotokoll und erscheint mit seinem Typ (bei KeyError stünde sonst nur der
    Schlüssel da)."""
    if isinstance(exc, (OSError, sqlite3.Error)):
        return _klartext_fehler(exc)
    fehler_protokollieren(exc)
    return (f"Programmfehler ({type(exc).__name__}: {exc}). Bitte unter „Einstellungen“ → "
            "„Version, Lizenzen und Diagnose…“ → „Diagnose kopieren“ melden.")


def _db_fehler_anzeigen(parent, exc: Exception,
                        einleitung: str = "Die Änderung konnte nicht gespeichert werden.") -> None:
    """Zeigt einen unerwarteten Datenbankfehler (z.B. gesperrte Datei, voller Datenträger) als
    Dialog statt die App abstürzen zu lassen - für Aktionen ohne eigene Fachregel-Prüfung
    (Richter/Zeitplan verwalten u.ä.) und für Schreibfehler beim Speichern."""
    QMessageBox.critical(
        parent,
        "Datenbankfehler",
        f"{einleitung}\n\n{_klartext_fehler(exc)}",
    )


# Auswahlwert für "diesem Gegenstand ist (noch) keine Disziplin zugeordnet" - bewusst kein
# Eintrag aus ALLE_DISZIPLINEN, damit er sich eindeutig von einer echten Zuordnung
# unterscheidet. Wird als NULL in der Datenbank abgelegt (siehe db.NeuerTeilnehmer).
_GEGENSTAND_ZUORDNUNG_FREI = "frei"

# Codeprüfung 22.09., G4: Auswahlwert für "Geschlecht nicht angegeben". Bisher kannte die
# Combo nur "Hündin"/"Rüde" - ein neuer Teilnehmer startete damit still auf "Hündin", und
# ein Teilnehmer mit geschlecht NULL (z. B. aus dem CSV-/Web-Import) wurde beim bloßen
# Öffnen und Speichern im Bearbeiten-Dialog unbemerkt zur "Hündin". Wird als NULL in der
# Datenbank abgelegt (das Schema erlaubt NULL, siehe db.SCHEMA).
_GESCHLECHT_UNBEKANNT = "–"


def _zuordnung_oder_none(combo: QComboBox) -> str | None:
    text = combo.currentText()
    return None if text == _GEGENSTAND_ZUORDNUNG_FREI else text


def _gegenstand_zeile(feld: QLineEdit, zuordnung: QComboBox) -> QWidget:
    """Kombiniert ein Gegenstand-Textfeld mit seiner Disziplin-Zuordnung (frei/Trümmerfeld/
    Flächensuche/Behältnisstrecke) zu einer gemeinsamen Formularzeile."""
    zeile = QHBoxLayout()
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.addWidget(feld, 2)
    zeile.addWidget(QLabel("gesucht in:"))
    zeile.addWidget(zuordnung, 1)
    widget = QWidget()
    widget.setLayout(zeile)
    return widget


def _startnummer_zeile(feld: QSpinBox, unbekannt: QCheckBox) -> QWidget:
    """Kombiniert das Startnummer-Feld mit dem Häkchen 'Startnummer steht noch nicht
    fest' zu einer gemeinsamen Formularzeile (Nutzerwunsch 20.09.: Startnummer soll bei
    der Ersterfassung kein Pflichtfeld mehr sein müssen)."""
    zeile = QHBoxLayout()
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.addWidget(feld, 1)
    zeile.addWidget(unbekannt, 2)
    widget = QWidget()
    widget.setLayout(zeile)
    return widget


class _NumerischSortierbaresItem(QTableWidgetItem):
    """QTableWidgetItem für die Start-Nr.-Spalte der Teilnehmerliste: sortiert nach einem
    echten Zahlenwert (2 vor 10) statt nach dem angezeigten Text ("10" vor "2").

    Der naheliegendere Ansatz - `item.setData(Qt.DisplayRole, zahl)` und sich auf Qts
    eingebauten Vergleich (QTableWidgetItem.operator<, liest Qt.DisplayRole) zu verlassen
    - sortiert in einem echten CI-Lauf (PySide6/Qt6) NICHT numerisch, sondern weiterhin
    rein alphabetisch (per CI-Fund am 20.09. entdeckt, siehe Fortschritt.md; lokal ohne
    installiertes PySide6 nicht überprüfbar gewesen). Stattdessen hier `__lt__` direkt
    überschrieben - das ist der Vergleich, den `QTableWidget.sortItems()`/`sortByColumn()`
    tatsächlich aufruft, unabhängig von Datenrollen-Feinheiten."""

    def __init__(self, text: str, sortierwert: int) -> None:
        super().__init__(text)
        self._sortierwert = sortierwert

    def __lt__(self, other) -> bool:  # noqa: D105 - siehe Klassen-Docstring
        if isinstance(other, _NumerischSortierbaresItem):
            return self._sortierwert < other._sortierwert
        return super().__lt__(other)


class _PruefungSortierbaresItem(QTableWidgetItem):
    """Zelle mit einer Prüfungsbezeichnung, die beim Spaltenklick in der Reihenfolge des
    Anmeldeformulars sortiert statt alphabetisch (Nachtest 2, N5) - wie
    _NumerischSortierbaresItem über `__lt__`."""

    def __lt__(self, other) -> bool:  # noqa: D105
        if isinstance(other, _PruefungSortierbaresItem):
            return pruefung_sortierschluessel(self.text()) < pruefung_sortierschluessel(other.text())
        return super().__lt__(other)


# Zeilenfarben der Ergebniserfassung (ungespeichert: Absperrband-Gelb bzw. im dunklen Design
# ein dunkles Ocker) kommen aus dem aktiven Design, siehe _farbe().


# Spaltenreihenfolge in der Ergebniserfassung: je Disziplin ein Such-/Anzeigeleistungs-Paar,
# alle drei nebeneinander in einer Zeile - bei DK sind alle drei aktiv, bei ED nur die
# jeweils zutreffende (die anderen beiden Spalten bleiben leer/gesperrt).
_ERGEBNIS_SPALTEN_JE_DISZIPLIN = {
    disziplin: (4 + 2 * i, 4 + 2 * i + 1) for i, disziplin in enumerate(ALLE_DISZIPLINEN)
}
# Nutzerwunsch (21.09.): zwei zusätzliche Spalten für die unabhängigen Status
# "Disqualifiziert"/"Abbruch", vor der bestehenden Status-Spalte (die den
# gespeichert/nicht-gespeichert-Hinweis dieser Zeile zeigt, siehe _aktualisiere_zeilenstatus).
_DQ_SPALTE = 4 + 2 * len(ALLE_DISZIPLINEN)
_ABBRUCH_SPALTE = _DQ_SPALTE + 1
_STATUS_SPALTE = _ABBRUCH_SPALTE + 1


# UX-Test 02.10.2026, Punkt U6 (Rubrik ux_test_2026_10): Standardknöpfe wie Yes/No/Cancel
# erschienen englisch, weil keine Qt-Übersetzung geladen war. Zweistufig gelöst:
# 1. die deutsche Qt-Übersetzung (qtbase_de.qm) laden, falls sie mitgeliefert ist (pip-
#    PySide6 und damit der PyInstaller-Build bringen sie üblicherweise mit; das lokale
#    Anaconda-PySide6 dagegen nicht);
# 2. unabhängig davon ein kleiner eingebauter Übersetzer für die Standardknöpfe und das
#    Kontextmenü der Eingabefelder - greift auch dann, wenn die .qm-Datei fehlt.
_DEUTSCHE_QT_TEXTE = {
    "QPlatformTheme": {
        "OK": "OK", "Save": "Speichern", "Save All": "Alle speichern", "Open": "Öffnen",
        "&Yes": "&Ja", "Yes to &All": "Ja, &alle", "&No": "&Nein", "N&o to All": "N&ein, keine",
        "Abort": "Abbrechen", "Retry": "Wiederholen", "Ignore": "Ignorieren",
        "Close": "Schließen", "Cancel": "Abbrechen", "Discard": "Verwerfen",
        "Don't Save": "Nicht speichern", "Help": "Hilfe", "Apply": "Anwenden",
        "Reset": "Zurücksetzen", "Restore Defaults": "Standardwerte",
    },
    "QMessageBox": {
        "Show Details...": "Details einblenden …", "Hide Details...": "Details ausblenden …",
    },
}
_KONTEXTMENUE_TEXTE = {
    "&Undo": "&Rückgängig", "&Redo": "Wieder&herstellen", "Cu&t": "&Ausschneiden",
    "&Copy": "&Kopieren", "&Paste": "Einf&ügen", "Delete": "Löschen",
    "Select All": "Alles auswählen",
}
_DEUTSCHE_QT_TEXTE["QLineEdit"] = _KONTEXTMENUE_TEXTE
_DEUTSCHE_QT_TEXTE["QWidgetTextControl"] = _KONTEXTMENUE_TEXTE


class _DeutscheStandardtexte(QTranslator):
    """Übersetzt nur die Texte aus _DEUTSCHE_QT_TEXTE. Für alles andere wird None
    zurückgegeben - Qt fragt dann den nächsten Übersetzer bzw. nimmt den Originaltext
    (ein leerer String würde dagegen als "Übersetzung" gelten und Texte verschwinden lassen)."""

    def translate(self, context, source_text, disambiguation=None, n=-1):  # noqa: D102
        return _DEUTSCHE_QT_TEXTE.get(context, {}).get(source_text)


# Referenzen festhalten: QApplication übernimmt installierte Übersetzer nicht in Besitz,
# ohne Referenz würde Python sie wieder einsammeln.
_installierte_uebersetzer: list[QTranslator] = []


def _qt_uebersetzungs_ordner() -> list[str]:
    """Mögliche Orte von qtbase_de.qm: Qt-Standardpfad, PySide6-Paket, PyInstaller-Bundle."""
    import PySide6

    ordner = [QLibraryInfo.path(QLibraryInfo.TranslationsPath),
              os.path.join(os.path.dirname(PySide6.__file__), "translations")]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        ordner.append(os.path.join(bundle, "PySide6", "translations"))
    return ordner


def bundle_pfad(*teile: str) -> str:
    """Pfad zu einer mitgelieferten Datei - im PyInstaller-Bundle unter sys._MEIPASS (dort per
    build.spec, datas, mitgeliefert), sonst neben diesem Modul im Quellcode-Ordner.
    Gemeinsame Grundlage für Programmsymbol und Lizenztexte (Marco 01.11.2026, OFFEN B14)."""
    basis = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(basis, *teile)


def programmsymbol_pfad() -> str:
    """Pfad zu symbol/programmsymbol.png (Marco 07.10.2026, Beagle-Symbol), siehe bundle_pfad."""
    return bundle_pfad("symbol", "programmsymbol.png")


def programmsymbol() -> QIcon:
    """Das Programmsymbol als QIcon; leer, falls die Datei fehlt (dann zeigt das System sein
    Standardsymbol - der Selbsttest der gebauten Fassung prüft, dass sie dabei ist)."""
    return QIcon(programmsymbol_pfad())


# --- Symbole und Kopfbalken (Marco 01.11.2026, Erscheinungsbild „Beagle“) -----------------
# Echte Symbole statt Emojis: Tabler Icons (MIT, siehe symbole/README.md) als SVG, beim
# Zeichnen in der gewünschten Farbe ("currentColor" wird ersetzt). Emojis sahen je nach
# Windows-Version anders aus und wirkten verspielt.

#: Alle Symbole, die die Oberfläche verwendet - der Selbsttest der gebauten Fassung und die
#: GUI-Tests prüfen, dass jedes davon im Bundle liegt und ein Bild ergibt.
SYMBOL_NAMEN = (
    "alert-triangle", "check", "chevron-down", "chevron-left", "chevron-right",
    "device-floppy", "folder-open", "help-circle", "info-circle", "plus", "school", "x",
    # Seitenleiste (desktop_seitenleiste.ANSICHTEN)
    "menue-abrechnung", "menue-ausdrucke", "menue-behaeltnisse", "menue-checkliste", "menue-einstellungen",
    "menue-ergebnisse", "menue-handy", "menue-hilfe", "menue-meldungen", "menue-rangliste", "menue-sicherung",
    "menue-teilnehmer", "menue-termin-oeffnen", "menue-termindaten", "menue-ueberblick", "menue-zeitplan",
)

# (Name, Farbe, Größe) -> QIcon; je Programmlauf nur einmal aus der SVG-Datei gezeichnet.
_symbol_zwischenspeicher: dict[tuple[str, str, int], QIcon] = {}
# In diesem Programmlauf schon geschriebene PNG-Dateien (symbol_png).
_symbol_png_geschrieben: set[str] = set()
# Dynamische Eigenschaften an Knöpfen/Labels mit Symbol - symbole_auffrischen() färbt sie
# nach einem Designwechsel neu ein.
_SYMBOL_EIGENSCHAFT = "shsSymbol"
_SYMBOL_FARBE_EIGENSCHAFT = "shsSymbolFarbe"
_SYMBOL_GROESSE_EIGENSCHAFT = "shsSymbolGroesse"


def symbol_pfad(name: str) -> str:
    """Pfad zu symbole/<name>.svg, siehe bundle_pfad."""
    return bundle_pfad("symbole", f"{name}.svg")


def _symbol_bild(name: str, farbe: str, pixel: int) -> QImage | None:
    """Zeichnet das Symbol als Bild mit pixel x pixel Punkten; None, wenn die Datei fehlt
    oder kein gültiges SVG ist."""
    try:
        with open(symbol_pfad(name), encoding="utf-8") as datei:
            text = datei.read()
    except (OSError, UnicodeDecodeError):
        return None
    renderer = QSvgRenderer(QByteArray(text.replace("currentColor", farbe).encode("utf-8")))
    if not renderer.isValid():
        return None
    bild = QImage(pixel, pixel, QImage.Format_ARGB32_Premultiplied)
    bild.fill(Qt.transparent)
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.Antialiasing)
    renderer.render(maler)
    maler.end()
    return bild


def _symbol_farbe(farbe: str | None) -> str:
    """Farbe als #RRGGBB: None = Knopfschrift des aktiven Designs, ein Schlüssel aus
    desktop_darstellung._DESIGNS (z. B. "KOPF_TEXT", "ok") oder schon ein Hexwert."""
    if not farbe:
        farbe = "TEXT_BUTTON"
    if farbe.startswith("#"):
        return farbe.upper()
    return desktop_darstellung._farbe(farbe).name().upper()


def symbol(name: str, farbe: str | None = None, groesse: int = 16) -> QIcon:
    """Tabler-Symbol als QIcon in der Farbe `farbe` (siehe _symbol_farbe), mit Bildern für
    100, 150 und 200 % Bildschirmskalierung. Fehlt die Datei, kommt ein leeres Icon statt
    eines Fehlers - der Knopf zeigt dann nur seinen Text."""
    farbe = _symbol_farbe(farbe)
    schluessel = (name, farbe, groesse)
    icon = _symbol_zwischenspeicher.get(schluessel)
    if icon is None:
        icon = QIcon()
        for faktor in (1, 1.5, 2):
            bild = _symbol_bild(name, farbe, round(groesse * faktor))
            if bild is not None:
                icon.addPixmap(QPixmap.fromImage(bild))
        _symbol_zwischenspeicher[schluessel] = icon
    return icon


def symbol_png(name: str, farbe: str | None = None, groesse: int = 14) -> str | None:
    """Pfad zu einer PNG-Datei des Symbols für HTML-Labels (<img src=…>), in doppelter
    Auflösung im benutzereigenen Programmordner neben dem Häkchen des Stylesheets
    (desktop_darstellung._haken_pfad), je Programmlauf einmal neu geschrieben. None, wenn
    das Symbol fehlt oder die Datei nicht geschrieben werden kann - der Aufrufer zeigt dann
    nur den Text."""
    farbe = _symbol_farbe(farbe)
    ordner = os.path.dirname(desktop_darstellung._haken_pfad())
    pfad = f"{ordner}/symbole/{name}_{farbe.lstrip('#')}_{groesse}.png"
    if pfad in _symbol_png_geschrieben:
        return pfad
    bild = _symbol_bild(name, farbe, groesse * 2)
    if bild is None or not desktop_darstellung._bild_speichern(bild, pfad):
        return None
    _symbol_png_geschrieben.add(pfad)
    return pfad


def symbol_html(name: str, farbe: str | None = None, groesse: int = 14) -> str:
    """<img>-Tag für ein Symbol in einem Rich-Text-Label; leer, wenn es kein Bild gibt."""
    pfad = symbol_png(name, farbe, groesse)
    if pfad is None:
        return ""
    return (f'<img src="{html.escape(pfad, quote=True)}" width="{groesse}" height="{groesse}" '
            'style="vertical-align: middle;"> ')


def _symbol_anwenden(widget: QWidget) -> None:
    name = widget.property(_SYMBOL_EIGENSCHAFT)
    groesse = int(widget.property(_SYMBOL_GROESSE_EIGENSCHAFT) or 16)
    icon = symbol(name, widget.property(_SYMBOL_FARBE_EIGENSCHAFT), groesse)
    if isinstance(widget, QLabel):
        widget.setPixmap(icon.pixmap(QSize(groesse, groesse), widget.devicePixelRatioF()))
    else:
        widget.setIcon(icon)


def symbol_setzen(widget: QWidget, name: str, farbe: str | None = "TEXT_BUTTON", groesse: int = 16) -> None:
    """Gibt einem Knopf (setIcon) oder Label (setPixmap) ein Symbol und merkt es sich am
    Widget, damit symbole_auffrischen() es nach einem Designwechsel neu einfärbt. `farbe`
    wie bei _symbol_farbe - ein Design-Schlüssel folgt dem Design, ein Hexwert bleibt."""
    widget.setProperty(_SYMBOL_EIGENSCHAFT, name)
    widget.setProperty(_SYMBOL_FARBE_EIGENSCHAFT, farbe or "TEXT_BUTTON")
    widget.setProperty(_SYMBOL_GROESSE_EIGENSCHAFT, groesse)
    _symbol_anwenden(widget)


def symbole_auffrischen(wurzel: QWidget) -> None:
    """Färbt alle per symbol_setzen gesetzten Symbole unter `wurzel` (einschließlich) in
    den Farben des aktiven Designs neu ein."""
    for widget in (wurzel, *wurzel.findChildren(QWidget)):
        if widget.property(_SYMBOL_EIGENSCHAFT):
            _symbol_anwenden(widget)


def beagle_rund(groesse: int) -> QPixmap:
    """Das Programmsymbol (Beagle) kreisrund zugeschnitten, groesse x groesse Punkte, in
    doppelter Auflösung; leer, falls die Datei fehlt."""
    quelle = QPixmap(programmsymbol_pfad())
    if quelle.isNull():
        return QPixmap()
    pixel = groesse * 2
    quelle = quelle.scaled(pixel, pixel, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    bild = QPixmap(pixel, pixel)
    bild.fill(Qt.transparent)
    maler = QPainter(bild)
    maler.setRenderHint(QPainter.Antialiasing)
    pfad = QPainterPath()
    pfad.addEllipse(QRectF(0, 0, pixel, pixel))
    maler.setClipPath(pfad)
    maler.drawPixmap((pixel - quelle.width()) // 2, (pixel - quelle.height()) // 2, quelle)
    maler.end()
    bild.setDevicePixelRatio(2)
    return bild


_WOCHENTAGE = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")


def kopf_unterzeile(datum: str | None, ort: str | None, anzahl: int | None, demo: bool = False) -> str:
    """„Sa 14.11.2026 · Musterstadt · 8 Teilnehmer“ für Seitenleiste und Überblick, in der Demo mit
    „DEMO“ davor. Fehlende Angaben fallen weg; ein nicht lesbares Datum erscheint so, wie es gespeichert ist."""
    teile = []
    if demo:
        teile.append("DEMO")
    try:
        tag = lies_datum(datum)
    except ValueError:
        tag = None
        if datum:
            teile.append(str(datum))
    if tag is not None:
        teile.append(f"{_WOCHENTAGE[tag.weekday()]} {tag.day:02d}.{tag.month:02d}.{tag.year}")
    if ort:
        teile.append(str(ort))
    if anzahl is not None:
        teile.append(f"{anzahl} Teilnehmer")
    return "  ·  ".join(teile)


class KopfBalken(QWidget):
    """Dunkler Balken oben im Startdialog (Marco 01.11.2026, Erscheinungsbild „Beagle“; das
    Hauptfenster hat seit 23.12.2026 stattdessen die Seitenleiste): links der Beagle rund,
    daneben Titel (fett) und Unterzeile, rechts die Knöpfe. Farben über #kopfBalken im Stylesheet
    (desktop_darstellung, KOPF/KOPF_TEXT …); die Symbole der Knöpfe färbt
    symbole_auffrischen() nach einem Designwechsel neu ein."""

    def __init__(self, titel: str = "", unterzeile: str = "", bildgroesse: int = 40, parent=None):
        super().__init__(parent)
        self.setObjectName("kopfBalken")
        # Ohne das zeichnet ein schlichtes QWidget den Stylesheet-Hintergrund nicht.
        self.setAttribute(Qt.WA_StyledBackground, True)
        zeile = QHBoxLayout(self)
        zeile.setContentsMargins(14, 8, 14, 8)
        zeile.setSpacing(10)
        self.bild_label = QLabel()
        self.bild_label.setPixmap(beagle_rund(bildgroesse))
        self.bild_label.setFixedSize(bildgroesse, bildgroesse)
        zeile.addWidget(self.bild_label)
        self.titel_label = QLabel(titel)
        self.titel_label.setObjectName("kopfTitel")
        self.titel_label.setTextFormat(Qt.PlainText)
        self.unterzeile_label = QLabel(unterzeile)
        self.unterzeile_label.setObjectName("kopfUnterzeile")
        self.unterzeile_label.setTextFormat(Qt.PlainText)
        texte = QVBoxLayout()
        texte.setSpacing(0)
        texte.addWidget(self.titel_label)
        texte.addWidget(self.unterzeile_label)
        zeile.addLayout(texte)
        zeile.addStretch()

    def knopf_hinzufuegen(self, knopf: QAbstractButton, symbol_name: str | None = None) -> None:
        """Knopf rechts anfügen, optional mit Symbol in der Kopf-Schriftfarbe."""
        if symbol_name:
            symbol_setzen(knopf, symbol_name, "KOPF_TEXT")
        self.layout().addWidget(knopf)


class UmbruchReihe(QWidget):
    """Zeile von Knöpfen (oder Feldern), die bei wenig Platz in die nächste Zeile umbricht, statt die Ansicht
    breiter als das Fenster zu machen (Marco 23.12.2026: Grundschrift 11 pt neben der Seitenleiste).
    Bewusst kein eigenes QLayout: Python-Layouts sind beim Löschen ihrer Einträge heikel."""

    def __init__(self, *widgets: QWidget, abstand: int = 6):
        super().__init__()
        self._abstand = abstand
        self._eintraege = list(widgets)
        for widget in widgets:
            widget.setParent(self)
        regel = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Minimum)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)

    def hinzufuegen(self, widget: QWidget) -> None:
        """Hängt einen Eintrag hinten an."""
        widget.setParent(self)
        self._eintraege.append(widget)
        widget.show()

    def _anordnen(self, breite: int, setzen: bool) -> int:
        """Verteilt die sichtbaren Einträge auf Zeilen; liefert die Höhe."""
        x = y = zeilenhoehe = 0
        for widget in self._eintraege:
            if widget.isHidden():
                continue
            groesse = widget.sizeHint()
            if x and x + groesse.width() > breite:
                x, y, zeilenhoehe = 0, y + zeilenhoehe + self._abstand, 0
            if setzen:
                widget.setGeometry(x, y, min(groesse.width(), max(breite, 1)), groesse.height())
            x += groesse.width() + self._abstand
            zeilenhoehe = max(zeilenhoehe, groesse.height())
        return y + zeilenhoehe

    def _neu_anordnen(self) -> None:
        # Feste Mindesthöhe statt nur heightForWidth: ein umgebendes Layout fragt sonst zu selten nach.
        self.setMinimumHeight(self._anordnen(self.width(), True))
        self.updateGeometry()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, breite: int) -> int:  # noqa: N802
        return self._anordnen(breite, False)

    def sizeHint(self) -> QSize:  # noqa: N802
        sichtbar = [w.sizeHint() for w in self._eintraege if not w.isHidden()]
        breite = sum(g.width() for g in sichtbar) + self._abstand * max(len(sichtbar) - 1, 0)
        return QSize(breite, max((g.height() for g in sichtbar), default=0))

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        sichtbar = [w.sizeHint() for w in self._eintraege if not w.isHidden()]
        return QSize(max((g.width() for g in sichtbar), default=0), max((g.height() for g in sichtbar), default=0))

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._neu_anordnen()

    def showEvent(self, event) -> None:  # type: ignore[override]
        # Solange die Reihe verdeckt ist, schickt Qt kein LayoutRequest; sonst lägen Knöpfe nach dem Zurückkehren übereinander.
        super().showEvent(event)
        self._neu_anordnen()

    def event(self, ereignis) -> bool:  # type: ignore[override]
        # LayoutRequest: ein Eintrag wurde ein- oder ausgeblendet oder hat eine andere Größe.
        if ereignis.type() == QEvent.LayoutRequest:
            self._neu_anordnen()
        return super().event(ereignis)


def mit_beschriftung(text: str, *felder: QWidget) -> QWidget:
    """Beschriftung und Feld(er) als eine Einheit, die in einer UmbruchReihe zusammenbleibt."""
    paar = QWidget()
    zeile = QHBoxLayout(paar)
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.addWidget(QLabel(text))
    for feld in felder:
        zeile.addWidget(feld)
    return paar


class _HinweisLabel(QLabel):
    """Text von kurzer_hinweis(): eine Zeile, solange der Platz reicht, sonst mit Umbruch. Ein schlichtes
    umbrechendes QLabel macht Qt neben einem Dehnraum unnötig schmal."""

    def __init__(self, text: str):
        super().__init__(text)
        self.setWordWrap(True)
        regel = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        regel.setHeightForWidth(True)
        self.setSizePolicy(regel)

    def sizeHint(self) -> QSize:  # noqa: N802
        masse = self.fontMetrics()
        return QSize(masse.horizontalAdvance(self.text()) + 4, masse.height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(1, self.fontMetrics().height())

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._hoehe_anpassen()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._hoehe_anpassen()

    def _hoehe_anpassen(self) -> None:
        # Erst auf 0: heightForWidth zählt die Mindesthöhe mit, die Zeile würde sonst nie wieder niedriger.
        self.setMinimumHeight(0)
        self.setMinimumHeight(self.heightForWidth(self.width()))


def kurzer_hinweis(kurz: str, lang: str) -> QWidget:
    """Erklärtext als eine kurze, gedämpfte Zeile mit Hilfe-Symbol; der volle Text steht im
    Tooltip von beidem (Marco 01.11.2026: die langen Absätze wirkten erschlagend). Das
    Label heißt "kurzHinweis" (Stylesheet), das Symbol "kurzHinweisSymbol"."""
    huelle = QWidget()
    zeile = QHBoxLayout(huelle)
    zeile.setContentsMargins(0, 0, 0, 0)
    zeile.setSpacing(6)
    # Als Rich Text, weil Qt nur den umbricht - ein langer reiner Text stünde in einer
    # einzigen, bildschirmbreiten Zeile. Maskiert (S-1), der Text kann Pfade enthalten.
    tooltip = f"<p>{html.escape(lang, quote=False)}</p>"
    # Direkt gefolgt vom Symbol; bei wenig Platz bricht der Text um, statt dem Fenster eine
    # Mindestbreite aufzuzwingen (bis zum Umbau mit der Seitenleiste wurde er abgeschnitten).
    text = _HinweisLabel(kurz)
    text.setObjectName("kurzHinweis")
    text.setTextFormat(Qt.PlainText)
    text.setToolTip(tooltip)
    hilfe = QLabel()
    hilfe.setObjectName("kurzHinweisSymbol")
    symbol_setzen(hilfe, "help-circle", "TEXT_GEDAEMPFT")
    hilfe.setToolTip(tooltip)
    hilfe.setCursor(Qt.WhatsThisCursor)
    zeile.addWidget(text)
    zeile.addWidget(hilfe, 0, Qt.AlignVCenter)
    zeile.addStretch()
    return huelle


def meldungsfenster_als_klartext() -> None:
    """Sicherheitsprüfung 03.10.2026, S-1: Qt zeigt Meldungstexte automatisch als
    formatierten Text (HTML) an, sobald sie danach aussehen. Viele Meldungen enthalten Namen
    aus Importen bzw. fremden Termin-Dateien - ein präparierter Name könnte so Markup oder
    ein Bild (auch über einen Netzwerkpfad) einschleusen. Alle Standard-Meldungsfenster
    (question/information/warning/critical) zeigen ihren Text deshalb als reinen Text.
    Wird einmal beim Programmstart aufgerufen; mehrfaches Aufrufen schadet nicht."""
    if getattr(QMessageBox, "_shs_klartext", False):
        return

    def _fabrik(icon, standard_knoepfe):
        def meldung(parent, titel, text, buttons=standard_knoepfe,
                    defaultButton=QMessageBox.StandardButton.NoButton):
            box = QMessageBox(icon, titel, text, buttons, parent)
            box.setTextFormat(Qt.PlainText)
            if defaultButton != QMessageBox.StandardButton.NoButton:
                box.setDefaultButton(defaultButton)
            return QMessageBox.StandardButton(_ausfuehren(box))
        return staticmethod(meldung)

    ok = QMessageBox.StandardButton.Ok
    QMessageBox.question = _fabrik(QMessageBox.Icon.Question, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    QMessageBox.information = _fabrik(QMessageBox.Icon.Information, ok)
    QMessageBox.warning = _fabrik(QMessageBox.Icon.Warning, ok)
    QMessageBox.critical = _fabrik(QMessageBox.Icon.Critical, ok)
    QMessageBox._shs_klartext = True


def deutsche_qt_texte_laden(app) -> bool:
    """Installiert die deutschen Qt-Texte in `app`. Liefert True, wenn zusätzlich die
    vollständige Qt-Übersetzung (qtbase_de.qm) gefunden wurde."""
    datei_gefunden = False
    for ordner in _qt_uebersetzungs_ordner():
        uebersetzer = QTranslator(app)
        if uebersetzer.load(QLocale(QLocale.German, QLocale.Germany), "qtbase", "_", ordner):
            app.installTranslator(uebersetzer)
            _installierte_uebersetzer.append(uebersetzer)
            datei_gefunden = True
            break
    # Zuletzt installierte Übersetzer werden zuerst gefragt - der eingebaute hat damit für
    # die Standardknöpfe Vorrang und sorgt für einheitliche Texte, egal ob die .qm da ist.
    standard = _DeutscheStandardtexte(app)
    app.installTranslator(standard)
    _installierte_uebersetzer.append(standard)
    return datei_gefunden


# UX-Test 02.10.2026, Punkt P1 (Rubrik ux_test_2026_10): Bei mehreren Test-Personas beendete
# sich das Programm direkt nach einer Dateiauswahl ohne jede Meldung; im installierten
# Programm (PyInstaller, ohne Konsole) gingen solche Fehler bisher spurlos verloren. Deshalb
# schreibt das Programm jetzt ein Absturzprotokoll: unbehandelte Python-Fehler über
# sys.excepthook, harte Abstürze (z. B. Speicherfehler in Qt) über faulthandler. Bei jedem
# Start eine kurze Startzeile, damit sich ein späterer Absturz zeitlich zuordnen lässt.
ABSTURZPROTOKOLL_DATEINAME = "absturzprotokoll.txt"
# Desktop-Prüfung 14.10.2026 (Teil 9 Nr. 4): Ist das Protokoll beim Start größer, wird es zur
# ".alt"-Datei (statt geleert zu werden) - die Ursache bleibt so für "Diagnose kopieren"
# erhalten. Im laufenden Programm schreibt ein Lauf höchstens _PROTOKOLL_LAUF_MAX_ZEICHEN
# (Qt-Meldungen eigens höchstens _PROTOKOLL_QT_MAX_ZEICHEN, damit sie keinen späteren
# Fehler verdrängen), und ein wiederkehrender gleicher Eintrag (Fehler in paintEvent/Timer,
# Qt-Warnung) wird nur gezählt.
ABSTURZPROTOKOLL_ALT_DATEINAME = "absturzprotokoll.alt.txt"
_ABSTURZPROTOKOLL_MAX_BYTES = 1_000_000
_PROTOKOLL_LAUF_MAX_ZEICHEN = 1_000_000
_PROTOKOLL_QT_MAX_ZEICHEN = 200_000
_PROTOKOLL_MAX_EINTRAGSARTEN = 1000
# faulthandler schreibt im Absturzfall direkt in diese (offen gehaltene) Datei.
_absturzprotokoll_datei = None
# Pfad der Datei für "Diagnose kopieren" und "Protokoll-Ordner öffnen" (None: nicht eingerichtet).
_absturzprotokoll_pfad = None


def absturzprotokoll_einrichten(version: str, ordner=None):
    """Richtet das Absturzprotokoll ein und liefert den Pfad der Datei (oder None, wenn sie
    nicht geschrieben werden kann - das Programm startet dann trotzdem normal). `ordner`
    ist standardmäßig der Programmordner im Benutzerprofil (neben "Termine")."""
    global _absturzprotokoll_datei, _absturzprotokoll_pfad
    import datetime
    import faulthandler
    import traceback
    from pathlib import Path

    from db import termine_ordner

    try:
        pfad = Path(ordner if ordner is not None else termine_ordner().parent) / ABSTURZPROTOKOLL_DATEINAME
        if pfad.exists() and pfad.stat().st_size > _ABSTURZPROTOKOLL_MAX_BYTES:
            try:
                os.replace(pfad, pfad.with_name(ABSTURZPROTOKOLL_ALT_DATEINAME))
            except OSError:
                # Lässt sich nicht umbenennen (unter Windows z. B., weil ein zweites
                # Programmfenster die Datei offen hält): weiter anhängen statt die Einträge
                # des anderen Fensters zu löschen.
                pass
        datei = open(pfad, "a", encoding="utf-8")
        datei.write(f"--- Start {datetime.datetime.now():%Y-%m-%d %H:%M:%S}, Version {version} ---\n")
        datei.flush()
    except OSError:
        return None

    _absturzprotokoll_datei = datei
    _absturzprotokoll_pfad = pfad
    faulthandler.enable(file=datei, all_threads=True)
    atexit.register(_wiederholungen_schreiben, datei)

    bisheriger_hook = sys.excepthook

    def _protokollieren(typ, wert, tb):
        _protokoll_eintrag("Unbehandelter Fehler", "".join(traceback.format_exception(typ, wert, tb)))
        try:
            bisheriger_hook(typ, wert, tb)
        except Exception:  # noqa: BLE001 - ohne Konsole (sys.stderr None) darf das nicht stören
            pass

    sys.excepthook = _protokollieren
    return pfad


# Zustand des Protokolls im laufenden Programm (gehört zu der Datei in "datei"; wechselt
# sie, beginnt die Zählung neu): geschriebene Zeichen (getrennt für Qt-Meldungen) und je
# Eintrag die Zahl der ausgelassenen Wiederholungen. Die Sperre ist wiederbetretbar, und
# "aktiv" verwirft einen Eintrag, der im selben Thread während des Schreibens entsteht
# (z. B. eine Qt-Warnung aus einem Destruktor, den die Speicherbereinigung gerade auslöst) -
# sonst blockierte sich der Thread selbst.
_protokoll_sperre = threading.RLock()
_protokoll_zustand: dict = {"datei": None, "zeichen": {}, "eintraege": {}, "aktiv": False}


def _protokoll_eintrag(kopf: str, inhalt: str, *, qt_meldung: bool = False) -> None:
    """Schreibt einen Eintrag ins Absturzprotokoll (sofern eingerichtet). Ein bereits
    geschriebener gleicher Eintrag wird nur gezählt (siehe _wiederholungen_schreiben), und
    ist das Höchstmaß je Lauf erreicht, entfällt der Rest (Teil 9 Nr. 4)."""
    import datetime

    datei = _absturzprotokoll_datei
    if datei is None:
        return
    with _protokoll_sperre:
        zustand = _protokoll_zustand
        if zustand["aktiv"]:
            return
        zustand["aktiv"] = True
        try:
            if zustand["datei"] is not datei:
                zustand.update(datei=datei, zeichen={}, eintraege={})
            eintraege = zustand["eintraege"]
            if inhalt in eintraege:
                eintraege[inhalt] += 1
                return
            if len(eintraege) < _PROTOKOLL_MAX_EINTRAGSARTEN:
                eintraege[inhalt] = 0
            grenze = _PROTOKOLL_QT_MAX_ZEICHEN if qt_meldung else _PROTOKOLL_LAUF_MAX_ZEICHEN
            bisher = zustand["zeichen"].get(qt_meldung, 0)
            if bisher >= grenze:
                return
            text = f"{kopf} {datetime.datetime.now():%Y-%m-%d %H:%M:%S}:\n{inhalt}"
            if not text.endswith("\n"):
                text += "\n"
            if bisher + len(text) > grenze:
                art = "Qt-Meldungen" if qt_meldung else "Einträge"
                text = f"--- Protokoll für diesen Programmlauf voll, weitere {art} entfallen ---\n"
                zustand["zeichen"][qt_meldung] = grenze
            else:
                zustand["zeichen"][qt_meldung] = bisher + len(text)
            try:
                datei.write(text)
                datei.flush()
            except (OSError, ValueError):
                pass
        finally:
            zustand["aktiv"] = False


def _wiederholungen_schreiben(datei) -> None:
    """Beim Programmende: wie oft sich welche Einträge wiederholt haben."""
    with _protokoll_sperre:
        zustand = _protokoll_zustand
        if zustand["datei"] is not datei:
            return
        wiederholt = [(n, inhalt) for inhalt, n in zustand["eintraege"].items() if n]
        zustand["eintraege"] = {}
    if not wiederholt:
        return
    zeilen = ["Wiederholte Einträge in diesem Programmlauf:"]
    for anzahl, inhalt in sorted(wiederholt, reverse=True)[:20]:
        letzte = (inhalt.strip().splitlines() or [""])[-1]
        zeilen.append(f"  {anzahl}× wiederholt: {letzte}")
    try:
        datei.write("\n".join(zeilen) + "\n")
        datei.flush()
    except (OSError, ValueError):
        pass


def fehler_protokollieren(exc: BaseException) -> None:
    """Schreibt einen abgefangenen Fehler samt Traceback ins Absturzprotokoll (sofern
    eingerichtet) - für Stellen, die einen Fehler selbst melden, damit er trotzdem in
    „Diagnose kopieren“ auftaucht."""
    import traceback

    _protokoll_eintrag("Abgefangener Fehler",
                       "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))


def meldung_protokollieren(kopf: str, text: str) -> None:
    """Schreibt eine Meldung ins Absturzprotokoll statt in ein Fenster - z. B. beim
    Sitzungsende ohne erlaubte Interaktion (OFFEN.md B5, 19.10.2026)."""
    _protokoll_eintrag(kopf, text)


def qt_meldungen_protokollieren():
    """Desktop-Prüfung 14.10.2026 (Teil 9 Nr. 8): Qt-Warnungen und -Fehler (z. B. „Could not
    parse application stylesheet“) gehen im installierten Programm ohne Konsole sonst
    verloren - jetzt landen sie im Absturzprotokoll (Wiederholungen nur gezählt) und, falls
    vorhanden, weiter auf der Konsole."""
    from PySide6.QtCore import QtMsgType, qInstallMessageHandler

    protokollieren = (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg)

    def _qt_meldung(art, _kontext, text) -> None:
        if art in protokollieren:
            _protokoll_eintrag("Qt-Meldung", text, qt_meldung=True)
        if sys.stderr is not None:
            try:
                print(text, file=sys.stderr)
            except (OSError, ValueError):
                pass

    return qInstallMessageHandler(_qt_meldung)


def absturzprotokoll_pfad():
    """Pfad des Absturzprotokolls dieses Programmlaufs, oder None, wenn es nicht
    eingerichtet werden konnte."""
    return _absturzprotokoll_pfad


# Rückmeldung Marco 13.10.2026 ("lohnt sich ein Fehler-Dump?"): statt eines Dumps mit der
# Termin-Datenbank (Personendaten) gibt es einen kopierbaren Diagnose-Text - Version, System
# und das Ende des Absturzprotokolls, ohne Benutzerpfad. Nichts wird automatisch verschickt.
_DIAGNOSE_PROTOKOLL_ZEILEN = 40
_BENUTZER_PLATZHALTER = "<Benutzer>"
# Ab dieser Länge wird der Benutzername auch im Freitext ersetzt, kürzere nur in Pfaden.
_NAME_FREITEXT_AB = 6


def _kurzpfad(pfad: str) -> str | None:
    """Windows-8.3-Kurzform eines Pfads (z. B. C:\\Users\\MAXMUS~1), sonst None."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        puffer = ctypes.create_unicode_buffer(1024)
        if ctypes.windll.kernel32.GetShortPathNameW(pfad, puffer, len(puffer)):
            return puffer.value
    except (OSError, AttributeError, ValueError):
        pass
    return None


def _ohne_benutzerpfad(text: str) -> str:
    """Ersetzt den Benutzerordner durch "~" und den Benutzernamen durch "<Benutzer>" - in
    allen üblichen Schreibweisen: mit "\\", "/" oder (aus repr() in Fehlertexten) "\\\\",
    in beliebiger Groß-/Kleinschreibung und als Windows-Kurzpfad. Kurze Namen (3-5 Zeichen,
    z. B. "max") nur als Ordnername in Pfaden, damit gleichlautender Text wie "max(" lesbar
    bleibt (OFFEN.md B1, 19.10.2026)."""
    import re
    from pathlib import Path

    try:
        heim = str(Path.home())
    except (OSError, RuntimeError):
        return text
    if len(heim) <= 3:  # "/", "C:\" - kein eigener Benutzerordner erkennbar
        return text
    formen = {heim}
    kurz = _kurzpfad(heim)
    if kurz:
        formen.add(kurz)
    for form in list(formen):
        formen |= {form.replace("\\", "/"), form.replace("\\", "\\\\"), form.replace("/", "\\\\")}
    # Längste Form zuerst; nur ganze Ordnernamen (danach Trenner, Anführungszeichen o. Ä.).
    for form in sorted(formen, key=len, reverse=True):
        text = re.sub(re.escape(form) + r"(?![\w.~-])", "~", text, flags=re.IGNORECASE)
    namen = {Path(heim).name, os.environ.get("USERNAME", ""), os.environ.get("USER", "")}
    if kurz:
        namen.add(Path(kurz).name)
    for name in sorted((n for n in namen if len(n) >= 3), key=len, reverse=True):
        if len(name) >= _NAME_FREITEXT_AB:
            muster = r"(?<![\w~])" + re.escape(name) + r"(?![\w~])"
        else:  # nur nach einem Pfadtrenner; danach kein Buchstabe/keine Ziffer (lieber zu viel:
            # auch "max." am Satzende, "max.bak", "max~1", "min/max")
            muster = r"(?<=[\\/])" + re.escape(name) + r"(?!\w)"
        text = re.sub(muster, _BENUTZER_PLATZHALTER, text, flags=re.IGNORECASE)
    return text


def diagnose_text(version: str, fehler: str | None = None) -> str:
    """Kopierbarer Text für eine Fehlermeldung: Version, System, ggf. der aktuelle Fehler
    und die letzten Zeilen des Absturzprotokolls. Löst selbst keine Exception aus - fehlt
    eine Angabe, steht dort "(unbekannt)"."""
    def _angabe(abfrage) -> str:
        try:
            return str(abfrage())
        except Exception:  # noqa: BLE001 - die Diagnose soll im Fehlerfall immer entstehen
            return "(unbekannt)"

    def _system() -> str:
        import platform

        return platform.platform()

    def _versionen() -> str:
        import platform

        import sqlite3

        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion

        return (f"Python {platform.python_version()}, PySide6 {pyside_version}, Qt {qVersion()}, "
                f"SQLite {sqlite3.sqlite_version}")

    zeilen = [
        "SHS-Prüfungsprogramm – Diagnose",
        f"Version: {version}",
        f"System: {_angabe(_system)}",
        _angabe(_versionen),
        f"Installiertes Programm: {'ja' if getattr(sys, 'frozen', False) else 'nein'}",
    ]
    pfad = _absturzprotokoll_pfad
    zeilen.append(f"Absturzprotokoll: {pfad if pfad is not None else '(nicht eingerichtet)'}")
    ende = None
    if pfad is not None:
        try:
            with open(pfad, encoding="utf-8", errors="replace") as datei:
                ende = datei.read().splitlines()[-_DIAGNOSE_PROTOKOLL_ZEILEN:]
        except (OSError, ValueError):
            ende = ["(nicht lesbar)"]
        else:
            # Ist die aktuelle Datei noch kurz (etwa nach der Rotation, Teil 9 Nr. 4), mit dem
            # Ende der alten Datei auffüllen.
            if len(ende) < _DIAGNOSE_PROTOKOLL_ZEILEN:
                try:
                    with open(Path(pfad).with_name(ABSTURZPROTOKOLL_ALT_DATEINAME),
                              encoding="utf-8", errors="replace") as alt:
                        ende = (alt.read().splitlines() + ende)[-_DIAGNOSE_PROTOKOLL_ZEILEN:]
                except (OSError, ValueError):
                    pass
    # Der aktuelle Fehler steht meist schon am Ende des Protokolls (der Protokoll-Hook
    # schreibt vorher) - nur gesondert aufführen, wenn er dort fehlt bzw. abgeschnitten ist.
    if fehler and (ende is None or fehler.rstrip() not in "\n".join(ende)):
        zeilen += ["", "Aktueller Fehler:", fehler.rstrip()]
    if ende is not None:
        zeilen += ["", f"Absturzprotokoll (letzte {_DIAGNOSE_PROTOKOLL_ZEILEN} Zeilen):", *ende]
    return _ohne_benutzerpfad("\n".join(zeilen)) + "\n"


def fehlerfenster_zeigen(version: str, fehler: str, parent=None, programm_endet: bool = False) -> None:
    """Meldung zu einem unerwarteten Fehler mit [Fehlerbericht kopieren]
    [Protokoll-Ordner öffnen] [OK]; der Traceback steht unter "Details". Ohne `parent`
    erscheint sie über dem aktiven Programmfenster."""
    from PySide6.QtWidgets import QApplication

    box = QMessageBox(parent if parent is not None else QApplication.activeWindow())
    box.setTextFormat(Qt.PlainText)  # S-1: Fehlertexte können Namen enthalten
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle("Unerwarteter Fehler")
    # programm_endet: Fehler in main(), nach dem das Programm sich ohnehin beendet - dann nicht
    # zum Weiterarbeiten auffordern (Desktop-Prüfung 14.10.2026, Teil 9 Nr. 7).
    weiter = (
        "Das Programm wird beendet. Bitte erneut starten."
        if programm_endet else
        "Falls etwas nicht wie erwartet aussieht, den Termin neu öffnen bzw. das Programm neu starten."
    )
    box.setText(
        "Es ist ein unerwarteter Fehler aufgetreten. Bereits gespeicherte Daten bleiben "
        f"erhalten. {weiter}\n\n"
        "Für eine Fehlermeldung „Fehlerbericht kopieren“ und den Text einfügen – vorher kurz "
        "prüfen, ob Teilnehmerdaten darin stehen."
    )
    box.setDetailedText(_ohne_benutzerpfad(fehler))
    kopieren_btn = box.addButton("Fehlerbericht kopieren", QMessageBox.ActionRole)
    # Kopieren soll das Fenster nicht schließen: die interne Schließ-Verbindung lösen.
    kopieren_btn.clicked.disconnect()

    def _kopieren() -> None:
        QApplication.clipboard().setText(diagnose_text(version, fehler))
        kopieren_btn.setText("Fehlerbericht kopiert")

    kopieren_btn.clicked.connect(_kopieren)
    ordner_btn = None
    if _absturzprotokoll_pfad is not None:
        ordner_btn = box.addButton("Protokoll-Ordner öffnen", QMessageBox.ActionRole)
    box.setDefaultButton(box.addButton(QMessageBox.Ok))
    _ausfuehren(box)
    if ordner_btn is not None and box.clickedButton() is ordner_btn:
        _ordner_zeigen(str(_absturzprotokoll_pfad), parent)


_fehlerfenster_offen = False
# Bereits gezeigte Fehlerbilder (Typ + ganzer Aufrufweg) - ein ständig wiederkehrender Fehler
# (z. B. in einem Timer oder beim Zeichnen) öffnet so nicht nach jedem OK sofort das nächste
# Fenster; derselbe Fehler über einen anderen Aufrufweg zeigt dagegen ein eigenes (OFFEN.md B2).
_gezeigte_fehler: set = set()


def _fehlerbild(typ, tb) -> tuple:
    import traceback

    stellen = traceback.extract_tb(tb) if tb is not None else []
    return (typ.__qualname__, tuple((s.filename, s.lineno) for s in stellen))


def fehlerfenster_einrichten(version: str) -> None:
    """Zeigt bei unbehandelten Fehlern (bisher nur still im Absturzprotokoll) zusätzlich ein
    Fenster. Nach dem Absturzprotokoll und nach dem Anlegen der QApplication aufrufen: der
    bisherige Hook protokolliert weiterhin zuerst. Jedes Fehlerbild erscheint nur einmal je
    Sitzung, nie zwei Fenster gleichzeitig; Fehler beim Anzeigen gehen nur ins Protokoll."""
    import traceback

    from PySide6.QtWidgets import QApplication

    bisheriger_hook = sys.excepthook

    def _melden(typ, wert, tb):
        global _fehlerfenster_offen
        try:
            bisheriger_hook(typ, wert, tb)
        except Exception:  # noqa: BLE001 - z. B. Standard-Hook ohne Konsole; Fenster trotzdem
            pass
        if (_fehlerfenster_offen or issubclass(typ, (KeyboardInterrupt, SystemExit))
                or threading.current_thread() is not threading.main_thread()
                or QApplication.instance() is None):
            return
        bild = _fehlerbild(typ, tb)
        if bild in _gezeigte_fehler:
            return
        _gezeigte_fehler.add(bild)
        _fehlerfenster_offen = True
        try:
            fehlerfenster_zeigen(version, "".join(traceback.format_exception(typ, wert, tb)))
        except Exception:  # noqa: BLE001 - das Protokoll bleibt der Rückfallweg
            pass
        finally:
            _fehlerfenster_offen = False

    sys.excepthook = _melden


def tab_verlaesst_tabelle(*tabellen) -> None:
    """Tab und Umschalt+Tab führen aus der Tabelle heraus, statt von Zelle zu Zelle zu springen (sonst kommt man
    mit der Tastatur nicht zu den Knöpfen darunter); die Pfeiltasten bewegen die Markierung. Damit erreicht auch
    Strg+Tab den Ansichtswechsel. Nicht für die Punkteeingabe (_ErgebnisTabelle), dort springt Tab zur
    nächsten Zelle."""
    for tabelle in tabellen:
        tabelle.setTabKeyNavigation(False)


class LetzteSpalteFuellt(QObject):
    """Die letzte Spalte füllt den Restplatz der Tabelle, wird aber nie schmaler als ihre Kopfzeile: Mit
    `setStretchLastSection` allein quetscht Qt sie bei wenig Platz zusammen. Fehlt der Platz, rollt die Tabelle
    quer. Nach `resizeColumnsToContents` `anpassen()` aufrufen; Größenänderungen bemerkt das Objekt selbst."""

    def __init__(self, tabelle):
        super().__init__(tabelle)
        self._tabelle = tabelle
        tabelle.viewport().installEventFilter(self)

    def anpassen(self) -> None:
        kopf = self._tabelle.horizontalHeader()
        letzte = kopf.logicalIndex(kopf.count() - 1)
        noetig = kopf.sectionSizeHint(letzte)
        rest = self._tabelle.viewport().width() - (kopf.length() - kopf.sectionSize(letzte))
        kopf.setStretchLastSection(rest >= noetig)
        kopf.resizeSection(letzte, max(rest, noetig))

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Resize:
            self.anpassen()
        return super().eventFilter(obj, event)


def zugaengliche_namen_setzen(objekt, namen: dict[str, str]) -> None:
    """Setzt den Namen, den ein Bildschirmleser für Bedienelemente vorliest (Barrierefreiheit,
    11.11.2026). Elemente ohne eigenen Text - Suchfelder, Filter, Zahlenfelder, Tabellen - haben
    sonst keinen Namen, wenn ihre Beschriftung ein getrenntes Textfeld daneben ist.
    `namen` ordnet Attributnamen des Objekts den Namen zu."""
    for attribut, name in namen.items():
        getattr(objekt, attribut).setAccessibleName(name)
