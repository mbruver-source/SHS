"""
Desktop-Oberfläche (PySide6) des SHS-Prüfungsprogramms: Hauptfenster und Programmstart (`main`).
Das Startfenster steht in desktop_start.py. Seitenleiste und Ansichtswechsel liegen in desktop_seitenleiste.py, die
Ansichten, Dialoge und Hilfen in den übrigen Modulen desktop_*.py; Überblick siehe Architektur.md.

Deckt einen ersten End-to-End-Ablauf ab:
  1. Termin anlegen oder öffnen (eine .sqlite-Datei pro Veranstaltung)
  2. Teilnehmer erfassen, bearbeiten, löschen (mit Rückfrage). Startnummern werden
     gesammelt aus den Bereichen je Prüfung vergeben ("Fehlende Startnummern
     vergeben…", UX-Test U1) oder einzeln in der Maske; beim Speichern wird gegen
     bereits vergebene Startnummern geprüft (auch als Datenbank-Constraint
     abgesichert) - eine doppelte Vergabe ist so ausgeschlossen.
  3. Ergebnisse je Disziplin eintragen (Zellen ohne Vorbelegung - eine leere
     Zelle gilt als "noch nicht eingetragen", damit sie nicht versehentlich als
     0-Punkte-Bewertung gespeichert wird), filterbar nach Art/Leistungsklasse(/
     Disziplin) und nach Startnummer
  4. Auswertung (Wertnote + Rangliste) ansehen, ebenfalls filterbar nach
     Art/Leistungsklasse(/Disziplin) und nach Startnummer

Verletzt eine Eingabe eine Fachregel aus der Datenbank (z. B. Punktzahl
außerhalb des gültigen Bereichs oder eine doppelt vergebene Startnummer),
erscheint ein Fehlerdialog statt eines Absturzes.

Die Berechnungslogik selbst steckt vollständig in shs_core.py/db.py und ist
dort unabhängig von der Oberfläche getestet - dieses Fenster ruft sie nur auf.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import traceback
import weakref

from PySide6.QtCore import (
    QEvent,
    QFile,  # noqa: F401 - Tests ersetzen app.QFile.moveToTrash
    QObject,
    QSettings,
    Qt,
    QTimer,
    Slot,
)
from PySide6.QtGui import (
    QCloseEvent,
    QDesktopServices,  # noqa: F401 - Tests ersetzen app.QDesktopServices.openUrl
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,  # noqa: F401 - Tests ersetzen app.QFileDialog.get…
    QMainWindow,
    QMessageBox,
    QWidget,
)
from shiboken6 import isValid

from db import (
    datum_anzeige,
    entfernte_fremdobjekte,
    get_veranstaltung,
    list_teilnehmer,
    neue_po_gilt_fuer_veranstaltung,
    pruefungsdatum_unlesbar,
    termin_oeffnen,
    TerminNichtOeffenbar,
    TerminUngewoehnlichGross,
    termine_ordner,
)
from db_sicherung import auto_sicherung_erstellen
import desktop_sicherungsvermerk
import pdf_export  # noqa: F401 - Tests ersetzen app.pdf_export.*
from desktop_darstellung import (
    _SETTINGS_APP,
    _SETTINGS_ORG,
    _darstellung_anwenden,
)
from desktop_gemeinsam import (
    _fehlertext,
    _klartext_fehler,
    fehler_protokollieren,
    fehlerfenster_zeigen,
    qt_meldungen_protokollieren,
    _Ablageort,
    absturzprotokoll_einrichten,
    fehlerfenster_einrichten,
    laufwerksart,
    meldungsfenster_als_klartext,
    programmsymbol,
    _ausdrucke_ordner,
    _ja_nein,
    deutsche_qt_texte_laden,
    _ausfuehren,
    _pfad_anzeige,
    kopf_unterzeile,
)
from desktop_bausteine import enter_loest_knopf_aus
from desktop_dialoge import HilfeDialog
from desktop_hilfe import HilfeAnsicht
from desktop_beagle import BeagleKlickZaehler
from desktop_demo import DemoTour, demo_ohne_termin_ausfuehren, demo_reste_aufraeumen
from desktop_auswertung import ExportTab
from desktop_bedarf import TeilnehmerUebersichtTab
from desktop_rangliste import AuswertungTab
from desktop_abrechnung import AbrechnungTab
from desktop_zeitplan import ZeitplanTab
from desktop_checkliste import ChecklisteAnsicht
from desktop_einstellungen import EinstellungenAnsicht
from desktop_richter_handy import RichterHandyAnsicht
from desktop_seitenleiste import ANSICHTEN, START_ANSICHT, AnsichtenRahmen
from desktop_start import StartDialog
from desktop_termindaten import TermindatenAnsicht
from desktop_ueberblick import UeberblickAnsicht, kopf_zaehlung, po_kurz
from desktop_ungespeichert import Vorgang
from desktop_verwaltung import DatensicherungTab
import desktop_container
import desktop_web
from desktop_programm import VERSION, laufkennung_setzen, sitzungsende_einrichten, zweitstart_pruefen
from desktop_teilnehmer import TeilnehmerTab
from desktop_formular import FormularImportTab
from desktop_ergebnis import ErgebnisTab

#: Kleinste Fenstergröße auf ausreichend großen Bildschirmen, siehe HauptFenster._mindestgroesse_setzen.
_MINDESTBREITE, _MINDESTHOEHE, _TITELZEILE = 640, 440, 32

#: Unter Windows folgt auf die Zusage gleich das Ende, einen Abbruch meldet SitzungsendeFilter. Unter Linux/X11
#: meldet ihn niemand: Dort gilt die Freigabe nur, bis wieder etwas eingegeben wird.
_FREIGABE_BLEIBT = sys.platform == "win32"


class _EingabeNachFreigabe(QObject):
    """Nur ohne _FREIGABE_BLEIBT: Der erste Tastendruck oder Mausklick nach der Zusage nimmt die Freigabe des
    Fensters (Elternteil) zurück, das Schließen prüft dann wieder normal."""

    def eventFilter(self, _objekt, ereignis):  # noqa: N802
        if ereignis.type() in (QEvent.KeyPress, QEvent.MouseButtonPress):
            self.parent()._beenden_freigegeben = False
            QApplication.instance().removeEventFilter(self)
        return False


def _fenstertitel(conn, pfad: str | None, demo: bool) -> str:
    """Titel aus Verein und Datum, ohne Verein der Dateiname (Teil 8 Nr. 3)."""
    praefix = "DEMO – " if demo else ""
    veranstaltung = get_veranstaltung(conn) or {}
    name = str(veranstaltung.get("verein") or os.path.basename(pfad or "") or "Termin")
    datum = datum_anzeige(str(veranstaltung["datum"])) if veranstaltung.get("datum") else ""
    return f"{praefix}SHS Prüfungsprogramm – {name}" + (f" ({datum})" if datum else "")


def _termin_oeffnen_mit_meldung(parent, pfad: str):
    """Öffnet einen Termin über db.termin_oeffnen; lässt er sich nicht öffnen (keine
    Termin-Datei, beschädigt, schreibgeschützt, unbekannte Werte), erscheint eine
    verständliche Meldung und das Ergebnis ist None - der bisherige Termin bzw. der
    Startdialog bleibt (Desktop-Prüfung 14.10.2026, Teil 7 Nr. 4). Bei einer ungewöhnlich
    großen Datei wird vorher nachgefragt (offene Punkte O2, Marco 18.10.2026)."""
    try:
        try:
            return termin_oeffnen(pfad)
        except TerminUngewoehnlichGross as exc:
            antwort = QMessageBox.question(
                parent, "Ungewöhnlich große Termin-Datei",
                f"„{os.path.basename(pfad)}“: {exc}\n\nTrotzdem öffnen?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if antwort != QMessageBox.Yes:
                return None
            return termin_oeffnen(pfad, groesse_bestaetigt=True)
    except TerminNichtOeffenbar as exc:
        meldung = str(exc)
    except (sqlite3.Error, OSError) as exc:
        fehler_protokollieren(exc)
        meldung = _klartext_fehler(exc)
    QMessageBox.warning(parent, "Termin lässt sich nicht öffnen", f"„{os.path.basename(pfad)}“:\n\n{meldung}")
    return None


def _fremdobjekte_melden(parent) -> None:
    """Sicherheitsprüfung 03.10.2026, H-1: Hinweis, wenn init_db() aus der gerade geöffneten
    Termin-Datei fremde Datenbank-Regeln (Trigger/Views) entfernt hat."""
    entfernt = entfernte_fremdobjekte()
    if entfernt:
        QMessageBox.warning(
            parent, "Termin-Datei bereinigt",
            "Die Termin-Datei enthielt unerwartete Datenbank-Regeln, die das Programm selbst nie "
            "anlegt. Sie wurden zur Sicherheit entfernt:\n\n" + "\n".join(entfernt[:10])
            + ("\n…" if len(entfernt) > 10 else "")
            + "\n\nDie Teilnehmer und Ergebnisse selbst sind unverändert. Stammt die Datei "
            "nicht von dir, prüfe die Ergebnisse bitte kurz.",
        )


class _ReiterAnzeigeWaechter(QObject):
    """Lasttest 16.12.2026 (L3, Vorschlag 1): Eine beim Darstellungswechsel als veraltet gemerkte Ansicht
    (`_veraltete_reiter`) wird neu geladen, sobald sie sichtbar wird - auch wenn das ohne das Signal
    `gewechselt` geschieht. Zurückgestellt bis zur Ereignisschleife: Kommt der Wechsel über
    `_ansicht_gewechselt`, hat der sie dann schon geladen und den Merker gelöscht. Das Fenster nur als
    schwache Referenz: sonst hielte Fenster -> Wächter -> Fenster geschlossene Hauptfenster am Leben."""

    def __init__(self, fenster: "HauptFenster"):
        super().__init__(fenster)
        self._fenster = weakref.ref(fenster)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        fenster = self._fenster()
        if fenster is not None and event.type() == QEvent.Show and obj in fenster._veraltete_reiter:
            QTimer.singleShot(0, fenster, lambda reiter=obj: _veralteten_reiter_nachladen(self._fenster, reiter))
        return False


def _veralteten_reiter_nachladen(fenster_ref, reiter) -> None:
    """Rückruf des Wächters ohne starke Referenz auf das Fenster in der Lambda-Funktion."""
    fenster = fenster_ref()
    if fenster is not None:
        fenster._veralteten_reiter_nachladen(reiter)


#: B9d: so viele gelöschte Meldungen nennt die Rückfrage beim Beenden einzeln, der Rest als Zahl.
_BEENDEN_LOESCHUNGEN_MAX = 10


def beenden_nach_loeschen_text(geloescht: list[dict], bis: str = "Bis zum Beenden",
                               frage: str = "Programm trotzdem beenden?") -> str:
    """UX-Test 2026-12, B9d (Marco 16.12.2026): Text der Rückfrage beim Beenden nach einem Löschen - nennt die
    gelöschten Meldungen (Start-Nr., Name, Hund) und verweist auf „Rückgängig“ unter Teilnehmer. Ohne Liste
    (nicht bekannt) der allgemeine Satz. `bis` und `frage` für den Terminwechsel (Marco 24.12.2026)."""
    def zeile(t: dict) -> str:
        nummer = f"Start-Nr. {t['startnummer']}" if t.get("startnummer") is not None else "ohne Start-Nr."
        name = f"{(t.get('vorname') or '').strip()} {(t.get('nachname') or '').strip()}".strip() or "ohne Namen"
        hund = (t.get("rufname_hund") or "").strip()
        return f"• {nummer}: {name}" + (f" mit {hund}" if hund else "")

    if geloescht:
        zeilen = [zeile(t) for t in geloescht[:_BEENDEN_LOESCHUNGEN_MAX]]
        if len(geloescht) > _BEENDEN_LOESCHUNGEN_MAX:
            zeilen.append(f"… und {len(geloescht) - _BEENDEN_LOESCHUNGEN_MAX} weitere")
        einleitung = ("Du hast zuletzt diese Meldung gelöscht:" if len(geloescht) == 1
                      else "Du hast zuletzt diese Meldungen gelöscht:") + "\n" + "\n".join(zeilen)
    else:
        einleitung = "Du hast Teilnehmer gelöscht."
    return (f"{einleitung}\n\n{bis} holst du sie unter „Teilnehmer“ mit „Löschen rückgängig“ (Strg+Z) "
            f"zurück, danach geht das nicht mehr. Das gilt nur für das letzte Löschen und nur, bis du "
            f"Startnummern vergibst, tauschst oder zurücksetzt.\n\n{frage}")


def _spaete_ansicht(schluessel: str) -> property:
    """Attribut für eine Ansicht, die erst beim ersten Zeigen oder Zugriff entsteht (_termin_setzen)."""
    return property(lambda self: self.rahmen.ansicht(schluessel))


class HauptFenster(QMainWindow):
    """Hauptfenster eines Termins: links die Seitenleiste, rechts die gewählte Ansicht (`rahmen`,
    desktop_seitenleiste). Einstellungen und Hilfe bleiben beim Terminwechsel bestehen, alle übrigen
    Ansichten setzt `_termin_setzen` neu ein.

    Überblick, Teilnehmer und Ergebnisse entstehen sofort (Zahlen, Ungespeichertes, Rückfragen beim Beenden),
    die folgenden erst bei Bedarf: Das Öffnen eines Termins und jeder Designwechsel dauerten sonst deutlich
    länger. Wer sie nur auffrischen will, fragt vorher `rahmen.ist_gebaut`, der Zugriff baut sie."""

    checkliste_ansicht = _spaete_ansicht("checkliste")
    termindaten_ansicht = _spaete_ansicht("termindaten")
    formular_import_tab = _spaete_ansicht("meldungen")
    teilnehmer_uebersicht_tab = _spaete_ansicht("bedarf")
    zeitplan_tab = _spaete_ansicht("zeitplan")
    web_ansicht = _spaete_ansicht("web")
    auswertung_tab = _spaete_ansicht("rangliste")
    export_tab = _spaete_ansicht("ausdrucke")
    abrechnung_tab = _spaete_ansicht("abrechnung")
    datensicherung_tab = _spaete_ansicht("sicherung")

    def __init__(self, conn, pfad: str, demo: bool = False):
        super().__init__()
        self.resize(1100, 680)
        self._bildschirm = None  # der, nach dem sich die Mindestgröße richtet
        self._bildschirmwechsel_verbunden = False
        self._mindestgroesse_setzen()
        # Laufende Demoprüfung (desktop_demo.DemoTour) oder None.
        self._demo_tour = None
        self.auto_sicherung_aktiv = False
        # H-4: True, sobald _sitzungsende_pruefen das Beenden durch Windows/Setup erlaubt
        # hat - das folgende closeEvent prüft dann nicht erneut. Ein abgebrochenes Abmelden
        # setzt es über SitzungsendeFilter zurück.
        self._beenden_freigegeben = False
        # Eingaben bei der Zusage (ErgebnisTab.eingaben_stand): Was da noch offen war, ist ausdrücklich verworfen.
        self._stand_bei_freigabe = None
        self._eingabe_nach_freigabe = _EingabeNachFreigabe(self)
        # L3 (Lasttest 16.12.2026): beim Darstellungswechsel nicht neu geladene, verborgene Ansichten.
        self._veraltete_reiter: set = set()
        self._reiter_waechter = _ReiterAnzeigeWaechter(self)
        # L3, Vorschlag 2: True, solange das Fenster selbst die Ansicht Teilnehmer neu lädt und die
        # Zahlen danach aus deren Liste füllt (kein zweites Einlesen über das Signal).
        self._kopf_aus_reiter = False

        self.rahmen = AnsichtenRahmen()
        self.rahmen.rueckfrage_setzen(self._darf_wechseln)
        self.rahmen.nach_aufbau_setzen(self._ansicht_verbinden)
        self.rahmen.gewechselt.connect(self._ansicht_gewechselt)
        self.rahmen.anderer_termin_gewuenscht.connect(self._termin_wechseln)
        seitenleiste = self.rahmen.seitenleiste
        # Während der Demo holt der Knopf das Erklärfenster zurück (Teil 10 Nr. 9).
        seitenleiste.demo_knopf.clicked.connect(self._demo_starten)
        self._beagle_zaehler = BeagleKlickZaehler(self, seitenleiste.bild_label)  # siehe desktop_beagle
        self.setCentralWidget(self.rahmen)

        self.einstellungen_ansicht = EinstellungenAnsicht()
        self.einstellungen_ansicht.ohne_nachfrage_geaendert.connect(self._ohne_nachfrage_angleichen)
        self.hilfe_ansicht = HilfeAnsicht()
        self.demo_btn = self.hilfe_ansicht.demo_btn
        self.demo_btn.clicked.connect(self._demo_starten)
        self._kuerzel_einrichten()

        self._termin_setzen(conn, pfad, demo=demo)
        self.rahmen.ansichten_setzen({"einstellungen": self.einstellungen_ansicht, "hilfe": self.hilfe_ansicht})
        self.rahmen.fokus_aus_menue_nehmen()
        enter_loest_knopf_aus(self)

    def _kuerzel_einrichten(self) -> None:
        """Tastenkürzel (Marco 10.11.2026, UI-Abgleich: es gab nur Entf, Strg+S und F1):
        F1 öffnet die Hilfe zur aktuellen Ansicht, Strg+F springt ins Suchfeld der Ansicht, Strg+N
        legt einen Teilnehmer an, Strg+1 bis Strg+9 öffnen die Ansichten laut ANSICHTEN."""
        QShortcut(QKeySequence.HelpContents, self, activated=self._hilfe_zur_ansicht)
        QShortcut(QKeySequence.Find, self, activated=self._suche_fokussieren)
        QShortcut(QKeySequence("Ctrl+N"), self, activated=self._neuer_teilnehmer_per_kuerzel)
        for ansicht in ANSICHTEN:
            if ansicht.kuerzel:
                kuerzel = QShortcut(QKeySequence(ansicht.kuerzel), self)
                kuerzel.setProperty("schluessel", ansicht.schluessel)
                # Kein Lambda mit self: das hielte das Hauptfenster über einen Verweis am Leben
                # (Tests schließen es dann erst beim Aufräumen, mit noch ersetzten Funktionen).
                kuerzel.activated.connect(self._ansicht_kuerzel_ausgeloest)

    def _suche_fokussieren(self) -> None:
        ansicht = self.rahmen.aktuelle_ansicht()
        feld = getattr(ansicht, "filter_name", None)
        if ansicht is self.ergebnis_tab:
            ansicht.suche_ansteuern()
        elif feld is not None:
            feld.setFocus()
            feld.selectAll()

    def _neuer_teilnehmer_per_kuerzel(self) -> None:
        if self._demo_tour is not None:
            return
        if self.rahmen.oeffnen("teilnehmer"):
            self.teilnehmer_tab.hinzufuegen_btn.click()

    def _ansicht_kuerzel_ausgeloest(self) -> None:
        if self.sender() is not None:
            self.rahmen.oeffnen(self.sender().property("schluessel"))

    def _an_bildschirm_anpassen(self) -> None:
        """Marco 05.11.2026 (nach 1.0.56): War das Fenster bei großer Schrift breiter als der
        Bildschirm geworden, blieb es das nach dem Zurückschalten - erst Minimieren/Maximieren
        half. Passt das Fenster wieder in den freien Bereich, falls es größer ist (mit Rahmen) -
        sofern seine Mindestgröße überhaupt hineinpasst, sonst wäre es ein Sprung ohne Wirkung."""
        bildschirm = self.screen() or QApplication.primaryScreen()
        if bildschirm is None:
            return
        frei = bildschirm.availableGeometry()
        rahmen = self.frameGeometry()
        if frei.contains(rahmen):
            return
        rand_breite, rand_hoehe = rahmen.width() - self.width(), rahmen.height() - self.height()
        mindest = self.minimumSizeHint()
        if mindest.width() + rand_breite > frei.width() or mindest.height() + rand_hoehe > frei.height():
            return
        if self.isMaximized():
            # Ein maximiertes Fenster übernimmt die Bildschirmgröße erst nach erneutem Maximieren.
            self.showNormal()
            self.showMaximized()
            return
        self.resize(min(self.width(), frei.width() - rand_breite), min(self.height(), frei.height() - rand_hoehe))
        rahmen = self.frameGeometry()
        self.move(min(max(rahmen.x(), frei.x()), frei.right() - rahmen.width() + 1),
                  min(max(rahmen.y(), frei.y()), frei.bottom() - rahmen.height() + 1))

    def vor_darstellungswechsel(self) -> None:
        """Haken von desktop_einstellungen.darstellung_neu_anwenden, bevor Qt jedes Widget neu gestaltet: Die
        verborgene Rangliste verwirft ihre Tabellen, das nächste Anzeigen baut sie neu."""
        if self.rahmen.ist_gebaut("rangliste"):
            self.auswertung_tab.vor_darstellungswechsel()

    def darstellung_geaendert(self) -> None:
        """Haken von desktop_einstellungen.darstellung_neu_anwenden, nachdem Design oder Schriftgröße
        gewechselt haben (für jedes offene Hauptfenster, auch ein zweites der Demo, Abschluss-QS A11)."""
        self._farben_auffrischen()
        # Die Ergebnistabelle rechnet Schrift und Spalten sonst nur bei Größenänderungen neu.
        self.ergebnis_tab._spaltenbreiten_anpassen()
        if self.rahmen.ist_gebaut("rangliste"):
            self.auswertung_tab.nach_darstellungswechsel()
        # Nach dem Neu-Layout wieder auf den Bildschirm einpassen - Schrift und Design ändern
        # Mindestbreiten (nach 1.0.56).
        QTimer.singleShot(0, self, self._an_bildschirm_anpassen)

    def _farben_auffrischen(self) -> None:
        """Färbt Tabelleninhalte nach einem Darstellungswechsel neu. Teilnehmer,
        Auswertung und Zeitplan laden dafür neu (keine ungespeicherten Eingaben dort);
        die Ergebniserfassung färbt nur um, damit ungespeicherte Punkte erhalten bleiben.

        Lasttest 16.12.2026 (L3, Vorschlag 1, Marco 16.12.2026): Nur die sichtbare dieser drei Ansichten lädt
        sofort neu, die verborgenen erst beim Anzeigen (bei 1000 Meldungen rund 40 % des Wechsels).
        `_ansicht_gewechselt` lädt die angezeigte ohnehin; für ein Anzeigen ohne das Signal sorgt
        `_ReiterAnzeigeWaechter`."""
        aktuell = self.rahmen.aktuelle_ansicht()
        for schluessel in ("teilnehmer", "rangliste", "zeitplan"):
            if not self.rahmen.ist_gebaut(schluessel):
                continue  # entsteht später gleich in den neuen Farben
            tab = self.rahmen.ansicht(schluessel)
            if tab is aktuell:
                self._reiter_neu_laden(tab)
            else:
                self._veraltete_reiter.add(tab)
        self.ergebnis_tab.farben_auffrischen()

    def _reiter_neu_laden(self, tab) -> None:
        """Lädt eine Ansicht neu und löscht ihren Merker „veraltet“. Bei Teilnehmer kommen die Zahlen
        neben dem Titel danach aus der gerade geladenen Liste (L3, Vorschlag 2). Der Merker
        fällt erst nach erfolgreichem Laden weg (scheitert es, lädt das nächste Anzeigen erneut)."""
        if tab is not self.teilnehmer_tab:
            tab.aktualisieren()
            self._veraltete_reiter.discard(tab)
            return
        self._kopf_aus_reiter = True
        try:
            tab.aktualisieren()
        finally:
            self._kopf_aus_reiter = False
        self._veraltete_reiter.discard(tab)
        self._kopf_aktualisieren(teilnehmer=self._teilnehmende_aus_reiter())

    def _veralteten_reiter_nachladen(self, tab) -> None:
        """Rückruf von _ReiterAnzeigeWaechter: lädt nach, falls die Ansicht noch als veraltet gilt und
        noch zu diesem Fenster gehört (nach einem Terminwechsel ist sie ersetzt)."""
        if tab in self._veraltete_reiter and self.rahmen.schluessel_von(tab) and tab.isVisible():
            self._reiter_neu_laden(tab)

    def _teilnehmende_aus_reiter(self) -> list[dict] | None:
        """Die Meldungen ohne „keine Teilnahme“ aus der Liste, die die Ansicht Teilnehmer zuletzt geladen
        hat (`list_teilnehmer` in Datenbank-Reihenfolge) - wie `list_teilnehmer(nur_teilnehmende=True)`.
        None, wenn die Ansicht keine solche Liste anbietet."""
        liste = getattr(self.teilnehmer_tab, "_teilnehmer_je_zeile", None)
        if liste is None:
            return None
        return [t for t in liste if not t.get("keine_teilnahme")]

    def _teilnehmer_geaendert(self) -> None:
        """Signal `teilnehmer_geaendert` (die Ansicht Teilnehmer lädt gerade neu, z. B. nach Anlegen
        oder Löschen). Lädt das Fenster sie selbst, füllt es die Zahlen danach (L3)."""
        if not self._kopf_aus_reiter:
            self._kopf_aktualisieren()

    def _hilfe_zur_ansicht(self) -> None:
        """F1: die Hilfe in einem eigenen Fenster beim Abschnitt der aktuellen Ansicht (T8)."""
        _ausfuehren(HilfeDialog(self, abschnitt=self.rahmen.aktueller_schluessel(),
                                neue_po=neue_po_gilt_fuer_veranstaltung(self.conn),
                                datum_unlesbar=pruefungsdatum_unlesbar(self.conn)))

    def _zur_checkliste(self) -> None:
        """Vom Überblick: öffnet die Checkliste und klappt die Kategorie mit dem nächsten offenen Punkt auf."""
        if self.rahmen.oeffnen("checkliste"):
            self.checkliste_ansicht.zur_checkliste()

    def _zum_ziel(self, schluessel: str, auswahl: str) -> None:
        """Vom Überblick in eine Ansicht. Kann sie filtern (öffentliche Methode `filter_setzen(auswahl)`, Auswahlen
        siehe UeberblickAnsicht.ziel_gewuenscht), zeigt sie gleich die betroffenen Zeilen."""
        if self.rahmen.oeffnen(schluessel) and auswahl:
            filtern = getattr(self.rahmen.ansicht(schluessel), "filter_setzen", None)
            if filtern is not None:
                filtern(auswahl)

    def _ueberblick_auffrischen(self) -> None:
        if self.isActiveWindow() and self.rahmen.aktueller_schluessel() == "ueberblick":
            self.ueberblick_ansicht.auffrischen_falls_veraltet()

    def _ergebnisse_aus_ueberblick_speichern(self) -> None:
        """„Jetzt speichern“ im Überblick. Lässt sich etwas nicht speichern (z. B. nur Suche eingetragen), geht es
        zur Eingabe, wo die Zeile markiert ist."""
        self.ergebnis_tab.aus_anderer_ansicht_speichern()
        if self.ergebnis_tab.hat_ungespeicherte_aenderungen():
            self.rahmen.oeffnen("ergebnisse")
        else:
            self.ueberblick_ansicht.aktualisieren()

    def _demo_starten(self) -> None:
        """Startet die Demoprüfung (desktop_demo.DemoTour) im Temp-Ordner; der geöffnete
        Termin wird am Ende wiederhergestellt."""
        if self._demo_tour is not None:
            # Während der Demo holt der Knopf das Erklärfenster zurück (Teil 10 Nr. 9).
            self._demo_tour.panel_zeigen()
            return
        # Keine Rückfrage beim Start (Desktop-Prüfung 14.10.2026, Teil 10 Nr. 8): verworfen
        # wird erst beim Umschalten auf den Demo-Termin in Schritt 2, und dort fragt die Demo
        # nach (desktop_demo, Verifikation 04.10.2026, Befund 5).
        try:
            DemoTour(fenster=self).starten()
        except Exception as exc:  # noqa: BLE001 - z. B. Temp-Ordner voll/nicht beschreibbar
            # Desktop-Prüfung 14.10.2026, Teil 10 Nr. 5: verständliche Meldung statt des
            # allgemeinen Fehlerfensters; starten() hat schon aufgeräumt.
            QMessageBox.warning(self, "Demoprüfung nicht möglich",
                                f"Die Demoprüfung konnte nicht gestartet werden.\n\n{_fehlertext(exc)}")

    def _demo_sperren(self, aktiv: bool) -> None:
        """Während der Demo kein Terminwechsel und kein zweiter Demo-Start; der Demo-Knopf (Hilfe)
        und der Knopf oben in der Seitenleiste holen stattdessen das Erklärfenster zurück, falls es
        verdeckt oder verschoben ist (Desktop-Prüfung 14.10.2026, Teil 10 Nr. 9)."""
        if aktiv:
            self.rahmen.sperren("anderer_termin", "Während der Demoprüfung gesperrt.")
        else:
            self.rahmen.freigeben("anderer_termin")
        self.rahmen.seitenleiste.demo_zeigen(aktiv)
        if not hasattr(self, "_demo_tooltip"):
            self._demo_tooltip = self.demo_btn.toolTip()
        self.demo_btn.setText("Erklärfenster zeigen" if aktiv else "Demoprüfung")
        self.demo_btn.setToolTip(
            "Holt das Erklärfenster der laufenden Demoprüfung wieder nach vorn." if aktiv else self._demo_tooltip
        )

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._bildschirmwechsel_verbunden:  # das Fenster des Betriebssystems gibt es erst jetzt
            self._bildschirmwechsel_verbunden = True
            self.windowHandle().screenChanged.connect(self._mindestgroesse_setzen)
        self._mindestgroesse_setzen()

    @Slot()
    def _mindestgroesse_setzen(self) -> None:
        """So klein, dass die Ansicht neben der Seitenleiste noch zu bedienen ist, aber nie mehr als die Hälfte des
        freien Bildschirms (Andocken; 1366x768 mit 150 % sind nur 911x512)."""
        bildschirm = self.screen() or QApplication.primaryScreen()
        if bildschirm is None:
            return
        if bildschirm is not self._bildschirm:
            if self._bildschirm is not None:
                try:
                    self._bildschirm.availableGeometryChanged.disconnect(self._mindestgroesse_setzen)
                except (RuntimeError, TypeError):
                    pass  # der alte Bildschirm ist schon abgesteckt
            self._bildschirm = bildschirm
            bildschirm.availableGeometryChanged.connect(self._mindestgroesse_setzen)  # Auflösung, Skalierung
        frei = bildschirm.availableGeometry()
        self.setMinimumSize(min(_MINDESTBREITE, frei.width() // 2),
                            min(_MINDESTHOEHE, frei.height() // 2 - _TITELZEILE))

    def changeEvent(self, event) -> None:  # noqa: N802
        # R6 (Verifikation A3b/A5b, Befund 1): Unter Windows kommt beim Maximieren das
        # resizeEvent, bevor isMaximized() umspringt - die Ergebnistabelle rechnete dann mit
        # dem alten Zustand. Nach dem Zustandswechsel deshalb noch einmal anpassen.
        if event.type() == QEvent.WindowStateChange and hasattr(self, "ergebnis_tab"):
            QTimer.singleShot(0, self, self.ergebnis_tab._spaltenbreiten_anpassen)
        # Bleibt der Überblick über Nacht offen, stünde sonst noch „Morgen ist Prüfungstag“ da.
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and hasattr(self, "ueberblick_ansicht"):
            QTimer.singleShot(0, self, self._ueberblick_auffrischen)
        super().changeEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:
        """Speichert automatisch noch nicht gespeicherte Ergebnisse, bevor das Programm
        beendet wird - auf Wunsch des Nutzers, damit beim Schließen (z.B. über das
        Fenster-X) nichts verloren geht, ohne dass dafür extra nachgefragt werden muss
        (anders als beim Wechsel der Ansicht oder des Termins, wo weiterhin gefragt wird, siehe
        _darf_wechseln/_ungespeicherte_ergebnisse_klaeren unten).

        QS-Fund (19./20.09.): alle_speichern() kann NICHT jede Zeile speichern - z.B.
        wenn nur eines von zwei zusammengehörigen Feldern ausgefüllt ist, zeigt es zwar
        eine Warnung, lässt die betroffene Zeile aber ungespeichert. Vorher schloss sich
        das Fenster direkt danach TROTZDEM (event.accept() ohne erneute Prüfung) - die
        Warnung verschwand zusammen mit dem Fenster, ohne dass die Änderung je gespeichert
        wurde und ohne dass der Nutzer noch die Möglichkeit gehabt hätte, sie zu
        korrigieren. Nach dem Speicherversuch wird deshalb erneut geprüft: bleiben
        Änderungen ungespeichert übrig, wird - genau wie bei
        _ungespeicherte_ergebnisse_klaeren (Terminwechsel, Demoprüfung) - nachgefragt, ob
        trotzdem beendet (und diese Änderungen
        verworfen) oder das Schließen abgebrochen werden soll, damit die fehlerhafte
        Zeile noch korrigiert werden kann. Vorbelegter Standard ist "Nein" (nicht
        schließen), wie bei allen Rückfragen, die Änderungen verwerfen würden; bei der
        ersten Rückfrage "Speichern/Verwerfen/Abbrechen" ist "Speichern" vorbelegt.

        H-4: Hat _sitzungsende_pruefen das Beenden durch Windows/Setup gerade erlaubt
        (Qt ruft closeEvent erst danach über quit() auf), wird ohne zweite Prüfung
        geschlossen - sonst kämen Warnung und Rückfrage doppelt, und ein "Nein" würde das
        bereits zugesagte Beenden blockieren. Wird das Abmelden doch abgebrochen, nimmt
        SitzungsendeFilter die Freigabe zurück (unter Linux _EingabeNachFreigabe)."""
        freigegeben = self._beenden_freigegeben
        self._beenden_freigegeben = False
        stand, self._stand_bei_freigabe = self._stand_bei_freigabe, None
        QApplication.instance().removeEventFilter(self._eingabe_nach_freigabe)
        if freigegeben:
            # Was bei der Zusage noch offen war, wurde ausdrücklich verworfen: nicht doch noch speichern.
            neue_eingaben = stand is None or self.ergebnis_tab.eingaben_stand() != stand
            if neue_eingaben and _FREIGABE_BLEIBT:
                # Ohne Fenster, das hielte nur das Abmelden auf (24.12.2026).
                self.ergebnis_tab.nach_zusage_speichern(stand)
            if not neue_eingaben or _FREIGABE_BLEIBT:
                event.accept()
                return
        # Der Container kommt zuletzt und nur hier: nicht beim Abmelden und nicht durch das Setup (Marco 25.12.2026).
        if self._beenden_vorbereiten() and self._container_klaeren():
            event.accept()
        else:
            event.ignore()

    def _beenden_vorbereiten(self, rueckfrage_moeglich: bool = True) -> bool:
        """Gemeinsame Logik für closeEvent und das Beenden durch Windows/Setup
        (_sitzungsende_pruefen): Demoprüfung beenden, ungespeicherte Ergebnisse automatisch
        speichern, bei Resten nachfragen. True = Beenden erlaubt. Ohne erlaubte Rückfrage
        (rueckfrage_moeglich=False) erscheint auch beim Speichern keine Meldung, und bei Resten
        wird nicht gefragt, sondern abgelehnt. Eine abgelehnte Eingabe („45,“) führt zu einer Rückfrage;
        ohne erlaubte Rückfrage hält sie das Beenden nicht auf, denn zu speichern ist daran nichts."""
        # Laufende Demoprüfung zuerst beenden: sie stellt den echten Termin wieder her (die
        # Prüfung unten gilt dann ihm) bzw. schließt ihr eigenes Fenster samt Demo-Termin.
        tour = self._demo_tour
        if tour is not None:
            tour.beenden()
            if tour.eigenes_fenster:
                return True
        ungespeichert = self.ergebnis_tab.hat_ungespeicherte_aenderungen()
        abgelehnt = self.ergebnis_tab.abgelehnte_eingabe()  # vorher: der Abgleich beim Speichern kann sie leeren
        if ungespeichert:
            # Ohne erlaubte Rückfrage auch keine Meldungsfenster (OFFEN.md B5).
            self.ergebnis_tab.aus_anderer_ansicht_speichern(meldungen=rueckfrage_moeglich)
            if self.ergebnis_tab.hat_ungespeicherte_aenderungen():
                if not rueckfrage_moeglich:
                    return False
                if not self._rest_verwerfen(
                        "Nicht alle Ergebnisse konnten automatisch gespeichert werden (siehe vorherige Meldung).",
                        "Programm trotzdem beenden und diese ungespeicherten Änderungen verwerfen?", abgelehnt):
                    return False
                abgelehnt = None  # stand schon in dieser Frage
        if abgelehnt and not rueckfrage_moeglich:
            self.ergebnis_tab.ablehnung_protokollieren()
        elif abgelehnt and not self._trotz_abgelehnter_eingabe(abgelehnt, "Programm trotzdem beenden"):
            return False
        if rueckfrage_moeglich and not self.abrechnung_klaeren("Programm trotzdem beenden"):
            return False
        # Marco 12.11.2026: Ein Löschen lässt sich nach dem Beenden nicht mehr zurücknehmen
        # („Rückgängig“ gilt nur bis dahin). Gefragt wird nur, solange es noch offen ist - nicht
        # bei jedem Beenden - und nie beim Beenden durch Windows/Setup (keine Meldungsfenster).
        return not rueckfrage_moeglich or self.loeschen_endgueltig(
            "Beenden nach dem Löschen", "Bis zum Beenden", "Programm trotzdem beenden?")

    def _container_klaeren(self) -> bool:
        """„Weiterlaufen lassen oder stoppen?“, wenn die Web-Version auf diesem Rechner läuft. False = hier bleiben."""
        if getattr(self, "_demo_termin", False):  # das Programm endet dabei nicht
            return True

        def ansicht():
            return self.rahmen.ansicht("web") if self.rahmen.oeffnen("web", rueckfrage=False) else None

        desktop_container.termin_nachsehen()
        return desktop_container.beenden_klaeren(self, ansicht)

    def abrechnung_klaeren(self, frage: str) -> bool:
        """Marco 24.12.2026: Eine ungültige Eingabe unter „Richter abrechnen“ („12x“) stand nur in der Fußzeile, die mit
        der Ansicht verschwindet. Beim Verlassen nachfragen wie bei den Ergebnissen; „Nein“ führt zurück in das Feld."""
        if not self.rahmen.ist_gebaut("abrechnung"):
            return True
        meldung = self.abrechnung_tab.nicht_uebernommene_eingabe()
        if meldung is None:
            return True
        if _ja_nein(self, "Eingabe nicht übernommen",
                    f"{meldung}\n\n{frage}? Bei „Nein“ geht es zurück zur Eingabe."):
            self.abrechnung_tab.eingabe_verwerfen()
            return True
        if self.rahmen.oeffnen("abrechnung", rueckfrage=False):
            self.abrechnung_tab.zurueck_zur_eingabe()
        return False

    def loeschen_endgueltig(self, titel: str, bis: str, frage: str) -> bool:
        """Beim Beenden, Terminwechsel (Marco 24.12.2026) und Umschalten auf den Demo-Termin: Nach einem Löschen, das
        „Rückgängig“ noch zurücknehmen könnte, nachfragen. False = hier bleiben."""
        if not self.teilnehmer_tab.loeschung_noch_rueckgaengig():
            return True
        # UX-Test 2026-12, B9d: Die Frage nennt die gelöschten Meldungen und sagt, wo „Rückgängig“ ist.
        # `geloeschte_meldungen` liefert die Ansicht Teilnehmer (Teilnehmer-Dicts der offenen Löschung).
        return _ja_nein(self, titel, beenden_nach_loeschen_text(self.teilnehmer_tab.geloeschte_meldungen(), bis, frage))

    def _trotz_abgelehnter_eingabe(self, meldung: str, frage: str) -> bool:
        """Marco 24.12.2026: Eine abgelehnte Eingabe („45,“) ging beim Schließen und beim Terminwechsel unbemerkt
        verloren. Fragt mit der `meldung`, die auch beim Speichern erscheint; „Nein“ führt zurück in das Feld."""
        text, zusatz = self._ablehnung_text(meldung)
        if _ja_nein(self, "Eingabe nicht übernommen", f"{text}\n\n{frage}?{zusatz}"):
            return True
        self._zurueck_zur_eingabe(text)
        return False

    def _rest_verwerfen(self, einleitung: str, frage: str, abgelehnt: str | None) -> bool:
        """Rückfrage, wenn nach dem Speichern etwas offen blieb; daneben `abgelehnt` wie in
        _trotz_abgelehnter_eingabe, damit nur ein Fenster erscheint."""
        text, zusatz = self._ablehnung_text(abgelehnt) if abgelehnt else ("", "")
        if _ja_nein(self, "Nicht alle Ergebnisse gespeichert",
                    "\n\n".join(teil for teil in (einleitung, text, frage + zusatz) if teil)):
            return True
        if abgelehnt:
            self._zurueck_zur_eingabe(text)
        return False

    def _ablehnung_text(self, meldung: str) -> tuple[str, str]:
        """Meldung zur abgelehnten Eingabe und was „Nein“ bewirkt. Ist das Feld inzwischen weg (Start gelöscht,
        zurückgezogen, disqualifiziert, andere Disziplin), verspricht der Text keine Rückkehr."""
        if self.ergebnis_tab.abgelehntes_feld_da():
            return meldung, " Bei „Nein“ geht es zurück zur Eingabe."
        return (f"{meldung} Das Feld dafür gibt es nicht mehr: Der Start wurde inzwischen "
                "zurückgezogen, gelöscht, disqualifiziert oder geändert."), ""

    def _zurueck_zur_eingabe(self, meldung: str) -> None:
        if self.rahmen.oeffnen("ergebnisse", rueckfrage=False):
            self.ergebnis_tab.zurueck_zur_abgelehnten_eingabe(meldung)

    def _sitzungsende_pruefen(self, manager) -> None:
        """Handler für QGuiApplication.commitDataRequest (siehe main()).

        Sicherheitshinweis H-4 (Verifikation 05.10.2026): Schließt Windows die App beim
        Abmelden oder das Setup beim Update (Restart Manager), fragt Qt 6 bei
        WM_QUERYENDSESSION nur über dieses Signal, ob beendet werden darf. closeEvent kommt
        erst danach (WM_ENDSESSION -> quit()), wenn die Zusage schon gegeben ist - ein
        Ablehnen ist nur hier möglich. Hier läuft deshalb dieselbe Logik wie beim
        Fenster-X; bleibt etwas ungespeichert und wird nicht ausdrücklich verworfen, lehnt
        manager.cancel() das Beenden ab (Setup meldet dann, dass die App noch läuft, weil
        installer.iss CloseApplications=yes statt force nutzt). Bei Zusage merkt sich das
        Fenster die Freigabe, damit das folgende closeEvent nicht erneut fragt (siehe
        SitzungsendeFilter für den abgebrochenen Fall)."""
        rueckfrage = manager.allowsInteraction()
        try:
            self._beenden_freigegeben = self._beenden_vorbereiten(rueckfrage_moeglich=rueckfrage)
            if not self._beenden_freigegeben:
                manager.cancel()
            else:
                self._stand_bei_freigabe = self.ergebnis_tab.eingaben_stand()
                if not _FREIGABE_BLEIBT:
                    QApplication.instance().installEventFilter(self._eingabe_nach_freigabe)
        finally:
            if rueckfrage:
                manager.release()

    def _termin_setzen(self, conn, pfad: str, demo: bool = False) -> None:
        """Verbindet das Fenster mit einem (neuen oder anfänglichen) Termin: setzt alle Ansichten
        für diesen Termin neu ein, setzt den Titel und zeigt den Überblick. `demo`: Termin der
        Demoprüfung - Titel mit "DEMO", Datensicherung (arbeitet auf den echten Terminen) und
        Richter am Handy gesperrt.

        Desktop-Prüfung 14.10.2026, Teil 7 Nr. 4 und 9: Erst werden die sofort nötigen Ansichten
        (sie lesen Meldungen, Ergebnisse und die Auswertung) vollständig aufgebaut und der Titel
        berechnet; scheitert das, bleibt das Fenster unverändert (Ausnahme an den Aufrufer). Erst danach
        wird ausgetauscht, und die alten Ansichten werden gelöscht statt bei jedem Terminwechsel liegen
        zu bleiben."""
        # Ein gemeinsames _Ablageort-Objekt für alle Ansichten mit Exporten (Teilnehmer,
        # Rangliste, Zeitplan, Ausdrucke …), damit ein bewusst gewählter Speicherort überall als
        # neuer Standard gilt (siehe _Ablageort).
        # UX-Test 02.10.2026, U7: PDFs standardmäßig in "Ausdrucke/<Termin>" statt
        # zwischen den Termin-Dateien.
        ablageort = _Ablageort(_ausdrucke_ordner(pfad) if pfad else str(termine_ordner()))
        # (Attribut am Fenster, Schlüssel in desktop_seitenleiste.ANSICHTEN, Fabrik)
        fabriken = [
            ("ueberblick_ansicht", "ueberblick", lambda: UeberblickAnsicht(conn)),
            ("teilnehmer_tab", "teilnehmer", lambda: TeilnehmerTab(conn, pfad=pfad, ablageort=ablageort)),
            ("ergebnis_tab", "ergebnisse", lambda: ErgebnisTab(conn, ablageort=ablageort)),
        ]
        # Erst beim ersten Zeigen gebaut (Attribute siehe _spaete_ansicht). Kein `self` in den Fabriken, sonst
        # hielten sie das Fenster am Leben; verbunden wird in _ansicht_verbinden.
        spaete = {
            "checkliste": lambda: ChecklisteAnsicht(conn, ablageort=ablageort, web=not demo),
            "termindaten": lambda: TermindatenAnsicht(conn),
            "meldungen": lambda: FormularImportTab(conn, ablageort=ablageort),
            "bedarf": lambda: TeilnehmerUebersichtTab(conn, ablageort=ablageort),
            "zeitplan": lambda: ZeitplanTab(conn, ablageort),
            "web": lambda: RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn, demo=demo),
            "rangliste": lambda: AuswertungTab(conn, ablageort),
            "ausdrucke": lambda: ExportTab(conn, pfad, ablageort),
            "abrechnung": lambda: AbrechnungTab(conn, ablageort),
            # Anders als die übrigen Ansichten NICHT an conn/pfad gebunden - arbeitet immer auf dem
            # gesamten Termine-Ordner (siehe DatensicherungTab), wird aber trotzdem hier neu
            # aufgebaut, damit sie sich beim Terminwechsel wie die anderen verhält.
            # aktueller_pfad wird nur mitgegeben, damit ein Wiederherstellen den gerade
            # geöffneten Termin nicht versehentlich überschreibt (siehe DatensicherungTab).
            "sicherung": lambda: DatensicherungTab(aktueller_pfad=pfad, conn=conn),
        }
        neue: list[tuple[str, str, QWidget]] = []
        try:
            for attribut, schluessel, fabrik in fabriken:
                neue.append((attribut, schluessel, fabrik()))
            fenstertitel = _fenstertitel(conn, pfad, demo)
        except BaseException:
            for _attribut, _schluessel, widget in neue:
                widget.deleteLater()
            raise

        # Scheitert der Austausch, gehört keine Ansicht nur noch der Python-Speicherbereinigung (unberechenbar, wann).
        self._eben_gebaut = [widget for _attribut, _schluessel, widget in neue]
        for widget in self._eben_gebaut:
            widget.setParent(self)

        # Ab hier nur noch Austausch.
        # UX-Test Web 19.11.2026 (E4): ein im Arbeitsspeicher gehaltenes Web-Passwort gilt nur bis zum
        # Terminwechsel (desktop_web.passwort_vergessen).
        desktop_web.passwort_vergessen()
        self.conn = conn
        self.pfad = pfad
        self._demo_termin = demo
        desktop_container.termin_setzen(None if demo else pfad, conn=conn)
        self.auto_sicherung_anlegen()
        for attribut, _schluessel, widget in neue:
            setattr(self, attribut, widget)
        self.rahmen.ansichten_setzen({schluessel: widget for _attribut, schluessel, widget in neue} | spaete)
        self.rahmen.oeffnen(START_ANSICHT, rueckfrage=False)
        gesperrt = {
            "web": "Während der Demoprüfung gesperrt – hier wird ein echter Termin auf den Web-Server geladen.",
            "sicherung": "Während der Demoprüfung gesperrt – diese Ansicht arbeitet mit deinen echten Terminen.",
        }
        for schluessel, grund in gesperrt.items():
            if demo:
                self.rahmen.sperren(schluessel, grund)
                self.ueberblick_ansicht.verweis_sperren(schluessel, grund)
            else:
                self.rahmen.freigeben(schluessel)
        self.ueberblick_ansicht.ungespeichert = self.ergebnis_tab.hat_ungespeicherte_aenderungen
        # Gebaut wurde er, als noch der vorige Termin galt; was die Web-Version betrifft, hängt daran (UX-Test 27.12.2026, T1).
        self.ueberblick_ansicht.auffrischen_falls_veraltet()
        self.ueberblick_ansicht.ziel_gewuenscht.connect(self._zum_ziel)
        self.ueberblick_ansicht.speichern_gewuenscht.connect(self._ergebnisse_aus_ueberblick_speichern)
        self.ueberblick_ansicht.checkliste_gewuenscht.connect(self._zur_checkliste)
        self.teilnehmer_tab.teilnehmer_geaendert.connect(self._teilnehmer_geaendert)
        # L3: neue Ansichten, also nichts mehr veraltet; die beim Darstellungswechsel aufgeschobenen
        # überwachen (Rangliste und Zeitplan in _ansicht_verbinden).
        self._veraltete_reiter.clear()
        self.teilnehmer_tab.installEventFilter(self._reiter_waechter)
        self.setWindowTitle(fenstertitel)
        self._kopf_aktualisieren()

    def _ansicht_verbinden(self, schluessel: str) -> None:
        """Eine spät gebaute Ansicht ist gerade entstanden (AnsichtenRahmen.nach_aufbau_setzen), noch vor dem Zeigen."""
        ansicht = self.rahmen.ansicht(schluessel)
        if schluessel == "rangliste":
            ansicht.ergebnisse_verbinden(self.ergebnis_tab, self.rahmen.oeffnen)
        elif schluessel == "ausdrucke":
            ansicht.ergebnisse_verbinden(self.ergebnis_tab)
        elif schluessel == "checkliste":
            ansicht.ziel_gewuenscht.connect(self._zum_ziel)
        elif schluessel == "termindaten":
            ansicht.veranstaltung_geaendert.connect(self._titel_aktualisieren)
        elif schluessel == "web":
            ansicht.ergebnisse_aus_web_uebernommen.connect(self._ergebnisse_aus_web_uebernommen)
            # Verzögert: Der Wechsel löscht die Ansicht, die das Signal gerade sendet.
            ansicht.termin_gewuenscht.connect(self.termin_oeffnen, Qt.QueuedConnection)
        if schluessel in ("rangliste", "zeitplan"):
            ansicht.installEventFilter(self._reiter_waechter)

    def _ohne_nachfrage_angleichen(self, an: bool) -> None:
        """„Dateien ohne Nachfrage…“ in den Einstellungen geändert: das Kästchen in „Ausdrucke“ zeigt
        denselben Stand (noch nicht gebaut, liest es ihn beim Aufbau). Umgekehrt lesen die Einstellungen ihn
        bei jedem Anzeigen neu."""
        if self.rahmen.ist_gebaut("ausdrucke"):
            self.export_tab.ohne_nachfrage_check.setChecked(an)

    def _titel_aktualisieren(self) -> None:
        """Fenstertitel aus Verein und Datum; fehlt der Verein (fremde Datei), der Dateiname
        statt „None“ (Desktop-Prüfung 14.10.2026, Teil 8 Nr. 3). Auch nach „Veranstaltungs-
        daten bearbeiten…“ aufgerufen (Teil 2 Nr. 5)."""
        self.setWindowTitle(_fenstertitel(self.conn, self.pfad, getattr(self, "_demo_termin", False)))
        self._kopf_aktualisieren()

    def _kopf_aktualisieren(self, teilnehmer: list[dict] | None = None) -> None:
        """Kopf der Seitenleiste: Verein (ohne Verein der Dateiname wie im Fenstertitel), Datum, Ort und
        Prüfungsordnung. Neben dem Titel von „Teilnehmer“: Starts, Hunde und Hundeführer (ohne „keine
        Teilnahme“, B9a). Nach Terminwechsel, „Veranstaltungsdaten bearbeiten…“ und jedem Neuladen
        der Teilnehmer; der Überblick liest seine Zahlen beim Anzeigen selbst.

        `teilnehmer`: die gerade geladenen Meldungen ohne „keine Teilnahme“ (L3, Vorschlag 2: kein
        zweites Einlesen nach dem Neuladen der Ansicht Teilnehmer); sonst aus der Datenbank."""
        veranstaltung = get_veranstaltung(self.conn) or {}
        verein = veranstaltung.get("verein") or os.path.basename(self.pfad or "") or "Termin"
        datum = kopf_unterzeile(veranstaltung.get("datum"), None, None, getattr(self, "_demo_termin", False))
        ort = " · ".join(t for t in (veranstaltung.get("ort"), po_kurz(self.conn)) if t)
        # Eine Kopie aus der Datensicherung heißt wie ihr Original (UX-Test 12/2026).
        self.rahmen.seitenleiste.termin_setzen(verein, [desktop_sicherungsvermerk.kopie_text(self.pfad), datum, ort])
        # UX-Test 2026-12, B9a (Marco 16.12.2026): „16 Teilnehmer“ zählte Meldungen - jetzt Starts,
        # Hunde und Hundeführer getrennt.
        if teilnehmer is None:
            teilnehmer = list_teilnehmer(self.conn, nur_teilnehmende=True)
        self.rahmen.zusatz_setzen("teilnehmer", kopf_zaehlung(teilnehmer))

    def nach_dem_oeffnen(self) -> None:
        """Was nach dem Öffnen eines Termins zu sagen ist, beim Programmstart und nach dem Wechsel."""
        desktop_web.offenen_bericht_zeigen(self, self.conn)
        if self.auto_sicherung_aktiv:
            self.laufwerk_hinweis_zeigen()
        auswahl = desktop_container.ziel_nehmen(self.pfad)  # Der Knopf im Startfenster hat mehr versprochen als nur das Öffnen
        if auswahl and not getattr(self, "_demo_termin", False):
            self._zum_ziel("web", auswahl)

    def laufwerk_hinweis_zeigen(self) -> None:
        """Liegt der Termin auf einem USB-Stick oder Netzlaufwerk, einmal darauf hinweisen
        (Marco 10.11.2026): Abziehen oder Verbindungsverlust stören das Speichern erst spät."""
        art = laufwerksart(self.pfad)
        if not art or getattr(self, "_demo_termin", False):
            return
        QMessageBox.information(
            self, f"Termin auf einem {art}",
            f"Der Termin liegt auf einem {art}:\n{self.pfad}\n\n"
            "Solange das Programm geöffnet ist, den Datenträger nicht abziehen und die Verbindung "
            "nicht trennen - Änderungen könnten sonst verloren gehen. Eine automatische Kopie des Termins "
            "legt das Programm zusätzlich auf diesem Rechner ab.")

    def auto_sicherung_anlegen(self, ohne_mindestabstand: bool = False, vor_loeschen: bool = False) -> None:
        """Automatische Kopie des Termins (Marco 10.11.2026) - nur im echten Programmlauf
        (`auto_sicherung_aktiv`, von main() gesetzt; Tests und Demo schreiben nichts).
        Beim Beenden `ohne_mindestabstand`: der Stand der Sitzung wird immer gesichert.
        `vor_loeschen`: getrennte Kopie vor dem Löschen von Teilnehmern (eigene Rotation)."""
        if not self.auto_sicherung_aktiv or getattr(self, "_demo_termin", False):
            return
        try:
            if vor_loeschen:
                auto_sicherung_erstellen(self.conn, self.pfad, vor_loeschen=True)
            elif ohne_mindestabstand:
                auto_sicherung_erstellen(self.conn, self.pfad, mindestabstand_sekunden=0)
            else:
                auto_sicherung_erstellen(self.conn, self.pfad)
        except Exception as exc:  # noqa: BLE001 - eine Sicherung darf die Arbeit nie stören
            fehler_protokollieren(exc)

    def _ergebnisse_aus_web_uebernommen(self) -> None:
        """Nach „Ergebnisse der Richter holen…“ (Richter am Handy): die Ansichten mit Ergebnissen neu aus der
        Datenbank laden. Ungespeicherte Eingaben der Ergebniserfassung wurden vorher geklärt."""
        self.ergebnis_tab.aktualisieren()
        for schluessel in ("rangliste", "bedarf"):
            if self.rahmen.ist_gebaut(schluessel):
                tab = self.rahmen.ansicht(schluessel)
                tab.aktualisieren()
                self._veraltete_reiter.discard(tab)  # L3: frisch geladen, nicht noch einmal
        self._kopf_aktualisieren()

    def _termin_wechseln(self) -> None:
        """Öffnet den Startdialog erneut, damit ohne Neustart der Anwendung zu einem
        anderen Termin gewechselt werden kann.

        Die Rückfrage nach ungespeicherten Ergebnissen kommt erst nach der Auswahl im
        Startdialog (offener Punkt 18.10.2026): bei „Abbrechen“ im Dialog wird gar nicht
        gefragt, und bei der Demo fragt deren Schritt 2 selbst (sonst käme die Frage zweimal)."""
        dialog = StartDialog(self, aktueller_pfad=self.pfad)
        ergebnis = _ausfuehren(dialog)
        # Im Startdialog lassen sich die Einstellungen öffnen - hier denselben Stand zeigen.
        self.einstellungen_ansicht.stand_auffrischen()
        self._ohne_nachfrage_angleichen(self.einstellungen_ansicht.ohne_nachfrage_check.isChecked())
        if ergebnis != QDialog.Accepted:
            return
        if dialog.demo_angefordert:
            try:
                DemoTour(fenster=self).starten()
            except Exception as exc:  # noqa: BLE001 - wie in _demo_starten (Teil 10 Nr. 5)
                QMessageBox.warning(self, "Demoprüfung nicht möglich",
                                    f"Die Demoprüfung konnte nicht gestartet werden.\n\n{_fehlertext(exc)}")
            return
        if dialog.pfad:
            self._termin_austauschen(dialog.pfad, getattr(dialog, "neu_angelegt", False))

    def termin_oeffnen(self, pfad: str, auswahl: str = "") -> None:
        """Aus „Richter am Handy“ oder der Frage beim Schließen: Gebraucht wird ein anderer Termin. Danach geht es dort mit `auswahl` weiter."""
        desktop_container.ziel_setzen(pfad, auswahl)
        self._termin_austauschen(pfad)

    def _termin_austauschen(self, pfad: str, neu_angelegt: bool = False) -> None:
        """Wechselt nach den üblichen Rückfragen zu `pfad`; der bisherige Termin bleibt offen, wenn der Nutzer abbricht oder es scheitert."""
        frage = "Trotzdem den Termin wechseln"
        if not (self._ungespeicherte_ergebnisse_klaeren(frage) and self.abrechnung_klaeren(frage)
                and self.loeschen_endgueltig("Terminwechsel nach dem Löschen", "Bis zum Terminwechsel", f"{frage}?")):
            desktop_container.ziel_setzen()
            if neu_angelegt:
                self._neu_angelegten_termin_entfernen(pfad)
            return

        neue_verbindung = _termin_oeffnen_mit_meldung(self, pfad)
        if neue_verbindung is None:
            desktop_container.ziel_setzen()
            return  # bisheriger Termin bleibt geöffnet
        _fremdobjekte_melden(self)
        bisher = (alte_verbindung := self.conn), self.pfad, getattr(self, "_demo_termin", False)
        try:
            self._termin_setzen(neue_verbindung, pfad)
        except Exception as exc:  # noqa: BLE001
            desktop_container.ziel_setzen()
            fehler_protokollieren(exc)
            if self.conn is not alte_verbindung:  # schon mitten im Austausch: ganz zurück, nicht halb der eine und halb der andere Termin
                gescheitert = self._eben_gebaut
                try:
                    self._termin_setzen(*bisher)
                    for widget in gescheitert:
                        if isValid(widget) and widget.parentWidget() is self:  # nie in den Rahmen gekommen
                            widget.deleteLater()
                except Exception as zweiter:  # noqa: BLE001 - beide Verbindungen bleiben offen, die Anzeige kann an jeder hängen
                    fehler_protokollieren(zweiter)
                    QMessageBox.critical(
                        self, "Programm bitte neu starten",
                        f"„{os.path.basename(pfad)}“ ließ sich nicht öffnen, und auch der bisherige Termin lässt sich gerade nicht wieder "
                        "anzeigen. Gespeichertes ist nicht verloren. Bitte jetzt nichts mehr eingeben, das Programm schließen und neu starten.")
                    return
            neue_verbindung.close()
            QMessageBox.warning(
                self, "Termin lässt sich nicht öffnen",
                f"„{os.path.basename(pfad)}“ ließ sich nicht anzeigen - die Datei enthält "
                "Angaben, die das Programm nicht verarbeiten kann. Der bisherige Termin bleibt "
                "geöffnet. (Details stehen im Absturzprotokoll, siehe „Einstellungen“ → "
                "„Version, Lizenzen und Diagnose…“ → „Diagnose kopieren“.)",
            )
            return
        alte_verbindung.close()
        self.nach_dem_oeffnen()

    def _neu_angelegten_termin_entfernen(self, pfad: str) -> None:
        """Der Startdialog hat den Termin eben erst angelegt, der Wechsel wurde dann bei der
        Rückfrage abgebrochen: die leere Datei kommt in den Papierkorb, statt liegen zu
        bleiben (Marco 18.10.2026). Klappt das nicht, bleibt sie liegen; der Hinweis nennt
        den Ort (sie kann außerhalb des Termine-Ordners liegen)."""
        name = os.path.basename(pfad)
        try:
            entfernt = StartDialog._in_papierkorb(pfad)
        except OSError:
            entfernt = False
        # Ist die Datei inzwischen ohnehin weg (z. B. FileNotFoundError), gilt sie als entfernt.
        entfernt = entfernt or not os.path.exists(pfad)
        if entfernt:
            text = f"Der eben neu angelegte Termin „{name}“ wurde wieder entfernt (Papierkorb)."
        else:
            text = (
                f"Der eben neu angelegte Termin „{name}“ ließ sich nicht in den Papierkorb "
                f"verschieben. Die leere Datei bleibt unter „{_pfad_anzeige(pfad)}“ und kann "
                "gelöscht werden (im Termine-Ordner auch auf dem Startbildschirm)."
            )
        QMessageBox.information(self, "Neuer Termin entfernt" if entfernt else "Neuer Termin bleibt", text)

    def _rueckfrage_ungespeichert(self, verwerfen: bool, ohne_speichern: str | None = None) -> str:
        """Gemeinsame Rückfrage bei ungespeicherten Ergebnissen (Desktop-Prüfung 14.10.2026,
        Teil 8 Nr. 2): "speichern", "weiter" (ohne Speichern) oder "abbrechen". Esc und das
        Fenster-X bedeuten Abbrechen. `verwerfen`: ob "ohne Speichern" die Eingaben verliert
        (Termin-/Demowechsel) oder sie nur ungespeichert stehen bleiben (andere Ansicht) - das
        steht ausdrücklich im Text, weil derselbe Knopf sonst Verschiedenes bedeutet."""
        if verwerfen and ohne_speichern:
            # Anderer Vorgang als der Terminwechsel („Ergebnisse der Richter holen…“, desktop_web.py).
            text = (
                "Unter „Ergebnisse eintragen“ gibt es noch nicht gespeicherte Änderungen.\n\n"
                f"„Speichern“ speichert sie jetzt. „Verwerfen“ {ohne_speichern} ohne sie zu speichern – "
                "die Änderungen gehen dann verloren. „Abbrechen“ bricht den Vorgang ab."
            )
            knoepfe = QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
        elif verwerfen:
            text = (
                "Unter „Ergebnisse eintragen“ gibt es noch nicht gespeicherte Änderungen.\n\n"
                "„Speichern“ speichert sie jetzt. „Verwerfen“ wechselt ohne Speichern – die "
                "Änderungen gehen dann verloren. „Abbrechen“ bleibt im aktuellen Termin."
            )
            knoepfe = QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel
        else:
            text = (
                "Unter „Ergebnisse eintragen“ gibt es noch nicht gespeicherte Änderungen.\n\n"
                "Jetzt speichern? Bei „Nein“ bleiben sie ungespeichert in der Tabelle stehen. "
                "„Abbrechen“ bleibt bei „Ergebnisse eintragen“."
            )
            knoepfe = QMessageBox.Save | QMessageBox.No | QMessageBox.Cancel
        antwort = QMessageBox.question(self, "Ungespeicherte Ergebnisse", text, knoepfe, QMessageBox.Save)
        # Yes/No zusätzlich, damit ältere Ja/Nein-Attrappen in Tests weiter passen.
        if antwort in (QMessageBox.Save, QMessageBox.Yes):
            return "speichern"
        if antwort in (QMessageBox.Discard, QMessageBox.No):
            return "weiter"
        return "abbrechen"

    def _rueckfrage_vor_vorgang(self, vorgang: Vorgang, abgelehnt: str | None = None) -> str:
        """Wie _rueckfrage_ungespeichert vor „Für die Richter veröffentlichen…“, Sicherung und Ausdruck (Marco 24.12.2026):
        Ohne Speichern geht nichts verloren, die Änderungen bleiben in der Tabelle. Deshalb ein eigener Knopf statt
        „Verwerfen“. Eine abgelehnte Eingabe steht mit im Fenster, damit danach kein zweites nach ihr fragt."""
        fenster = QMessageBox(self)
        fenster.setIcon(QMessageBox.Question)
        fenster.setWindowTitle("Ungespeicherte Ergebnisse")
        fenster.setTextFormat(Qt.PlainText)
        dazu = f"{abgelehnt} Diese Eingabe fehlt auch nach dem Speichern.\n\n" if abgelehnt else ""
        dazu += f"{vorgang.zudem}\n\n" if vorgang.zudem else ""
        fenster.setText(
            f"Unter „Ergebnisse eintragen“ gibt es noch nicht gespeicherte Änderungen.\n\n{dazu}"
            f"„Speichern“ speichert sie jetzt und {vorgang.speichern}. „{vorgang.knopf}“ {vorgang.ohne}: Die "
            f"Änderungen bleiben ungespeichert in der Tabelle stehen und {vorgang.fehlen}. „Abbrechen“ bricht den "
            "Vorgang ab."
        )
        speichern = fenster.addButton("Speichern", QMessageBox.AcceptRole)
        ohne = fenster.addButton(vorgang.knopf, QMessageBox.DestructiveRole)
        abbrechen = fenster.addButton("Abbrechen", QMessageBox.RejectRole)
        fenster.setDefaultButton(speichern)
        fenster.setEscapeButton(abbrechen)
        _ausfuehren(fenster)
        return {speichern: "speichern", ohne: "weiter"}.get(fenster.clickedButton(), "abbrechen")

    def _ungespeicherte_ergebnisse_klaeren(self, verwerfen_frage: str, ohne_speichern: str | None = None,
                                           vorgang: Vorgang | None = None) -> bool:
        """Vor dem Verlassen des Termins (Terminwechsel, Demoprüfung): bei ungespeicherten
        Ergebnissen nachfragen und ggf. speichern. False = Vorgang abbrechen. `ohne_speichern`
        beschreibt für andere Vorgänge als den Terminwechsel, was „Verwerfen“ tut (z. B. „holt …“);
        `vorgang`: Hochladen, Sichern, Drucken (desktop_ungespeichert), dabei wird nichts verworfen. Beim
        Verlassen des Termins, Sichern und Drucken fragt auch eine abgelehnte Eingabe („45,“) nach."""
        ungespeichert = self.ergebnis_tab.hat_ungespeicherte_aenderungen()
        abgelehnt = (None if ohne_speichern or vorgang is not None and vorgang.trotzdem is None
                     else self.ergebnis_tab.abgelehnte_eingabe())
        if ungespeichert:
            if vorgang is not None:
                antwort = self._rueckfrage_vor_vorgang(vorgang, abgelehnt)
                abgelehnt = None  # stand schon in dieser Frage
            elif ohne_speichern:
                antwort = self._rueckfrage_ungespeichert(verwerfen=True, ohne_speichern=ohne_speichern)
            else:
                antwort = self._rueckfrage_ungespeichert(verwerfen=True)
            if antwort == "abbrechen":
                return False
            if antwort == "weiter":
                return True
            if antwort == "speichern":
                self.ergebnis_tab.aus_anderer_ansicht_speichern()
                # Codeprüfung 22.09., G3: wie in closeEvent - alle_speichern() kann nicht
                # jede Zeile speichern (z. B. nur Suche ODER Anzeige eingetragen). Ohne
                # erneute Prüfung ging der Wechsel trotzdem weiter und die nicht
                # gespeicherte Zeile beim Neuaufbau der Ansichten still verloren. Standard ist
                # deshalb "Nein" (Wechsel abbrechen, Zeile korrigieren).
                if self.ergebnis_tab.hat_ungespeicherte_aenderungen():
                    frage = (f"{vorgang.knopf}? Sie bleiben ungespeichert in der Tabelle stehen."
                             if vorgang is not None else
                             f"{verwerfen_frage} und diese ungespeicherten Änderungen verwerfen?")
                    return self._rest_verwerfen(
                        "Nicht alle Ergebnisse konnten gespeichert werden (siehe vorherige Meldung).", frage, abgelehnt)
        zudem = f"{vorgang.zudem}\n\n" if vorgang is not None and vorgang.zudem else ""
        return not abgelehnt or self._trotz_abgelehnter_eingabe(abgelehnt, zudem + verwerfen_frage)

    def _darf_wechseln(self, von: str, nach: str) -> bool:
        """Vor jedem Wechsel der Ansicht (AnsichtenRahmen.rueckfrage_setzen): Beim Verlassen von „Ergebnisse
        eintragen“ mit noch nicht gespeicherten Änderungen nachfragen, statt sie stillschweigend zu
        verwerfen; ebenso bei „Richter abrechnen“ mit einer ungültigen Eingabe. False = dort bleiben; die neue
        Ansicht war dann nie zu sehen."""
        if von == "ergebnisse" and self.ergebnis_tab.hat_ungespeicherte_aenderungen():
            antwort = self._rueckfrage_ungespeichert(verwerfen=False)
            if antwort == "abbrechen":
                return False
            if antwort == "speichern":
                self.ergebnis_tab.alle_speichern()
        return von != "abrechnung" or self.abrechnung_klaeren("Trotzdem die Ansicht wechseln")

    def _ansicht_gewechselt(self, von: str, nach: str) -> None:
        """Lädt die angezeigte Ansicht frisch (verzögertes Laden: verborgene bleiben, wie sie sind)."""
        widget = self.rahmen.aktuelle_ansicht()
        if widget is self.hilfe_ansicht:
            # Beim Abschnitt der Ansicht, aus der man kommt, mit der Prüfungsordnung des Termins.
            self.hilfe_ansicht.stand_setzen(neue_po_gilt_fuer_veranstaltung(self.conn),
                                            pruefungsdatum_unlesbar(self.conn))
            self.hilfe_ansicht.zum_abschnitt(von)
            return
        if widget is self.teilnehmer_tab:
            # L3: Ansicht laden und Zahlen aus deren Liste füllen (ein Einlesen statt drei).
            self._reiter_neu_laden(widget)
            return
        if widget is self.ergebnis_tab and self.ergebnis_tab.hat_ungespeicherte_aenderungen():
            # Speichern wurde bewusst abgelehnt - neu laden, ohne diese Eingaben zu
            # verwerfen (z. B. damit ein inzwischen als "keine Teilnahme" markierter
            # Teilnehmer verschwindet).
            self.ergebnis_tab.aktualisieren_eingaben_erhalten()
            return
        if widget is self.ergebnis_tab:
            self.ergebnis_tab.aktualisieren_falls_geaendert()
            return
        if widget in self._veraltete_reiter:
            self._reiter_neu_laden(widget)  # löscht auch den Merker „veraltet“
        elif hasattr(widget, "aktualisieren"):
            widget.aktualisieren()


def _startdialog_schleife() -> str | None:
    """Zeigt den Startdialog, bis ein Termin gewählt oder abgebrochen wurde (None). Eine
    dort gestartete Demoprüfung läuft in einem eigenen Fenster; danach erscheint der
    Startdialog wieder."""
    while True:
        start = StartDialog()
        if _ausfuehren(start) != QDialog.Accepted:
            if desktop_container.beenden_klaeren(None, lambda: None):  # vielleicht gerade erst hier vorbereitet
                return None
            continue
        if start.demo_angefordert:
            try:
                demo_ohne_termin_ausfuehren(HauptFenster)
            except Exception as exc:  # noqa: BLE001
                # Teil 10 Nr. 5: Startfehler der Demo beendet nicht mehr das ganze Programm,
                # es geht zurück zum Startdialog.
                QMessageBox.warning(None, "Demoprüfung nicht möglich",
                                    f"Die Demoprüfung konnte nicht gestartet werden.\n\n{_fehlertext(exc)}")
            continue
        return start.pfad or None


_GEOMETRIE_SCHLUESSEL = "fenster/geometrie"


def _auto_sicherung_beim_beenden(fenster) -> None:
    try:
        fenster.auto_sicherung_anlegen(ohne_mindestabstand=True)
    except RuntimeError:
        pass  # Fenster schon zerstört


def _fenstergeometrie_merken(fenster: QMainWindow) -> None:
    """Merkt die verkleinerte Größe und Lage des Hauptfensters (Marco 10.11.2026). saveGeometry enthält sie
    auch, während das Fenster maximiert ist."""
    try:
        QSettings(_SETTINGS_ORG, _SETTINGS_APP).setValue(_GEOMETRIE_SCHLUESSEL, fenster.saveGeometry())
    except RuntimeError:
        pass  # Fenster schon zerstört


def _fenster_maximiert_zeigen(fenster: QMainWindow) -> None:
    """Das Hauptfenster startet immer maximiert (Marco 23.12.2026). Die zuletzt benutzte Größe und Lage
    gilt erst, wenn der Anwender es verkleinert."""
    geometrie = QSettings(_SETTINGS_ORG, _SETTINGS_APP).value(_GEOMETRIE_SCHLUESSEL)
    if geometrie:
        fenster.restoreGeometry(geometrie)
    # Größe nach „Verkleinern“: nie größer als der freie Bildschirm (1366x768 bei 125 % sind nur 1093x614).
    bildschirm = fenster.screen() or QApplication.primaryScreen()
    if bildschirm is not None:
        frei = bildschirm.availableGeometry()
        fenster.resize(min(fenster.width(), frei.width() - 16), min(fenster.height(), frei.height() - 48))
    fenster.showMaximized()


def main() -> int:
    # T1 (Marco 03.10.2026): "--selbsttest [protokoll]" prüft die gebündelte EXE ohne
    # Fenster (CI nach dem PyInstaller-Build und nach der Installation; auch zur
    # Fehlersuche beim Nutzer). Siehe selbsttest.py.
    if "--selbsttest" in sys.argv:
        from selbsttest import fuehre_selbsttest_aus

        position = sys.argv.index("--selbsttest")
        return fuehre_selbsttest_aus(sys.argv[position + 1] if len(sys.argv) > position + 1 else None)
    absturzprotokoll_einrichten(VERSION)
    laufkennung_setzen()  # für das Setup (AppMutex), siehe dort
    app = QApplication(sys.argv)
    # Fenster-, Taskleisten- und Dock-Symbol. Unter Linux (Wayland) ordnet die Desktop-
    # Umgebung das Fenster über den Namen der .desktop-Datei (AppImage/.deb) ihrem Symbol zu.
    app.setWindowIcon(programmsymbol())
    app.setDesktopFileName("shs-pruefungsprogramm")
    meldungsfenster_als_klartext()  # S-1: Namen in Meldungen nie als HTML
    fehlerfenster_einrichten(VERSION)  # unerwartete Fehler zusätzlich als Fenster zeigen
    qt_meldungen_protokollieren()
    deutsche_qt_texte_laden(app)
    _darstellung_anwenden(app)
    # Reste früherer Demoprüfungen (z. B. eine beim Beenden noch geöffnete PDF) wegräumen.
    if not zweitstart_pruefen():
        return 0
    demo_reste_aufraeumen()

    try:
        while True:
            pfad = _startdialog_schleife()
            if not pfad:
                return 0
            conn = _termin_oeffnen_mit_meldung(None, pfad)
            if conn is not None:
                break  # sonst zurück zum Startdialog
        _fremdobjekte_melden(None)

        fenster = HauptFenster(conn, pfad)
        sitzungsende_einrichten(app, fenster)
        # UX-Test 02.10.2026, U12: maximiert starten - bei 900x600 blieb für Tabellen und die
        # Zeitplan-Spalten zu wenig Platz.
        _fenster_maximiert_zeigen(fenster)
        fenster.auto_sicherung_aktiv = True
        fenster.auto_sicherung_anlegen()
        QTimer.singleShot(0, fenster.nach_dem_oeffnen)
        app.aboutToQuit.connect(lambda: _fenstergeometrie_merken(fenster))
        app.aboutToQuit.connect(lambda: _auto_sicherung_beim_beenden(fenster))
    except Exception as exc:  # noqa: BLE001 - Desktop-Prüfung 14.10.2026, Teil 9 Nr. 7
        fehler_protokollieren(exc)
        fehlerfenster_zeigen(
            VERSION, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            programm_endet=True,
        )
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
