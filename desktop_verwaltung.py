"""
Ansicht „Datensicherung“ der Desktop-Oberfläche (aus app.py ausgelagert, offene Punkte O6,
19.10.2026): Sicherungen der Termin-Dateien erstellen und wiederherstellen (Logik in
db_sicherung.py). Checkliste, Termindaten und Web-Anbindung stehen seit 23.12.2026 in
desktop_checkliste.py, desktop_termindaten.py und desktop_richter_handy.py.

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import datetime
import os
import pathlib
import sqlite3
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

import checkliste
import desktop_container
import desktop_sicherungsvermerk
from db import (
    datum_anzeige,
    ergebnis_werte_wiederherstellen,
    get_veranstaltung,
    kurzer_text,
    liste_termine,
    termin_stand,
    termine_ordner,
)
from db_sicherung import (
    AufhebenFehlgeschlagenError,
    NichtsErsetztError,
    auto_sicherungen_zu_termin,
    Fassung,
    fassung_im_ordner,
    fassung_in_sicherung,
    fassungen_vergleich,
    PasswortFalschError,
    sicherung_erstellen,
    sicherung_inhalt,
    sicherung_wiederherstellen,
    TeilweiseWiederhergestelltError,
    WEG_NUR_HAKEN,
    dateistand,
    was_wegfaellt,
)
from desktop_bausteine import AnsichtsKopf, FussLeiste, HinweisZeile, Karte, RollBereich, SpaltenReihe, UmbruchLabel, als_hauptknopf
from desktop_dialoge import (
    _wiederherstellungsziele_planen,
    ErgebnisseSicherungDialog,
    SicherungErstellenDialog,
)
from desktop_dialoge_basis import RollMeldung
from desktop_dialoge_termin import PasswortAbfrage, SICHERUNG_INHALT
from desktop_gemeinsam import (
    _ausfuehren,
    _datei_gespeichert_melden,
    _db_fehler_anzeigen,
    _erstellt_merken,
    _heute,
    _ja_nein,
    _fehlertext,
    _klartext_fehler,
    _pfad_anzeige,
    _technischer_text,
    _vermerk_versuchen,
    _wartecursor,
    fehler_protokollieren,
    kurzer_hinweis,
)
from desktop_ungespeichert import SICHERN, ergebnisse_klaeren, fehlt_text


#: UX-Test 2026-12, B9d: Satz in der Abschlussmeldung der Datensicherung.
SICHERUNG_WEITERGEBEN_HINWEIS = (
    "Liegt sie noch auf diesem Rechner, kopiere sie auf einen USB-Stick oder einen anderen Rechner; "
    "dort holst du die Termine "
    "über „Sicherung wiederherstellen…“ zurück."
)

#: UX-Test 2026-12, B9e: „ZIP“ kurz erklärt (vorher nur „ZIP-Datei (*.zip)“).
SICHERUNG_DATEIFILTER = "Sicherungsdatei – ZIP, eine gepackte Datei mit allen Terminen (*.zip)"


def _kopie_zusatz(zeit: datetime.datetime | None) -> str:
    """Woran eine Kopie zu erkennen ist (desktop_sicherungsvermerk.kopie_text), für die Meldungen."""
    return "Kopie vom …" if zeit else "Kopie aus einer Sicherung"


def _fassung_text(fassung: Fassung, zeitwort: str) -> str:
    """Eine Fassung in der Rückfrage „Termin bereits vorhanden“ (UX-Test 12/2026, B20)."""
    zeit = f"{zeitwort} {fassung.zeit:%d.%m.%Y, %H:%M} Uhr" if fassung.zeit else f"{zeitwort}: unbekannt"
    if not fassung.lesbar:
        return f"{zeit}\nInhalt nicht lesbar"
    zahlen = [f"{fassung.teilnehmer} Teilnehmer" if fassung.teilnehmer is not None else "Teilnehmerzahl unbekannt",
              f"{fassung.bewertet} bewertet" if fassung.bewertet is not None else "Zahl der Bewerteten unbekannt"]
    weitere = [f"{n} {eins if n == 1 else mehrere}" for n, eins, mehrere in (
        (fassung.startnummern, "Startnummer", "Startnummern"),
        (fassung.bezahlt, "Gebühr bezahlt", "Gebühren bezahlt")) if n is not None]
    return "\n".join([_termin_name(fassung.verein, fassung.datum), ", ".join(zahlen),
                      *([", ".join(weitere)] if weitere else []), zeit])


def _termin_name(verein: str | None, datum: str | None) -> str:
    return f"{kurzer_text(verein or '', 60) or 'ohne Verein'}, {kurzer_text(datum_anzeige(datum or ''), 20) or 'ohne Datum'}"


def _wegfall_text(vorhanden: Fassung, sicherung: Fassung) -> str:
    """Ein Satz dazu, was beim Überschreiben wegfiele."""
    weg = was_wegfaellt(vorhanden, sicherung)
    if weg is None:
        return "Was beim Überschreiben wegfällt, lässt sich nicht feststellen."
    # Umgekehrt gelesen: Was die Sicherung mehr hat, etwa eine hier zurückgenommene Disqualifikation, gilt danach wieder.
    dazu = (" Was nur in der Sicherung steht, kommt dazu, auch hier Gelöschtes und Zurückgenommenes."
            if set(was_wegfaellt(sicherung, vorhanden) or []) - {WEG_NUR_HAKEN} else "")
    if set(weg) <= {WEG_NUR_HAKEN}:
        return "Beim Überschreiben fällt nichts weg" + (f" außer {WEG_NUR_HAKEN}." if weg else ".") + dazu
    *vorn, letztes = weg
    fallen = "fallen" if vorn or not letztes.startswith(("1 ", "der ")) else "fällt"
    return f"Beim Überschreiben {fallen} weg: {' und '.join([*([', '.join(vorn)] if vorn else []), letztes])}.{dazu}"


def _termine(anzahl: int) -> str:
    return f"{anzahl} Termin{'' if anzahl == 1 else 'e'}"


def _im_termine_ordner(pfad: str) -> bool:
    ordner = os.path.dirname(os.path.abspath(pfad))
    try:
        return os.path.samefile(ordner, termine_ordner())
    except OSError:
        return os.path.normcase(ordner) == os.path.normcase(os.path.abspath(termine_ordner()))


class _InzwischenGeaendert(Exception):
    """Im Termine-Ordner hat sich während der Rückfragen etwas geändert; der Text sagt was."""


class Wiederherstellung:
    """Der Ablauf „Sicherung wiederherstellen…“, gemeinsam für die Ansicht „Datensicherung“ und das Startfenster
    (seit 27.12.2026, für einen neuen Rechner ohne Termin).

    `aktueller_pfad` ist der im Hauptfenster geöffnete Termin (None: keiner); ihn bietet die Rückfrage nicht zum
    Überschreiben an, das würde mit der noch offenen sqlite3.Connection kollidieren. `melden` bekommt den Text für die
    Statuszeile, `geschrieben` die Namen der übernommenen Dateien, auch nach einem Teilfehler und immer vor dem
    Meldungsfenster (ohne Namen, wenn nur die Liste neu zu lesen ist). `wo` sagt darin zur Zahl der übernommenen,
    wo sie jetzt stehen."""

    def __init__(self, eltern: QWidget, aktueller_pfad: str | None, *, wo: Callable[[int], str], melden: Callable[[str], object],
                 geschrieben: Callable[[list[str]], object] = lambda _namen: None):
        self.eltern = eltern
        self._aktueller_pfad = aktueller_pfad
        self._wo = wo
        self._melden = melden
        self._geschrieben = geschrieben
        #: (vorhandene, gesicherte) Fassung für die nächste Rückfrage in _konflikt_abfragen
        self._fassungen = (Fassung(), Fassung())

    def starten(self) -> None:
        zip_pfad, _ = QFileDialog.getOpenFileName(
            self.eltern, "Sicherung auswählen", os.path.expanduser("~"), SICHERUNG_DATEIFILTER
        )
        if not zip_pfad:
            return

        gelesen = self._sicherung_inhalt_lesen(zip_pfad)
        if gelesen is None:
            return
        namen, passwort = gelesen

        ordner = termine_ordner()
        vorhandene = {p.name for p in ordner.glob("*.sqlite")}
        # Sicherheitskorrektur Q-1 (07.10.2026), Details folgen. Teil 7 Nr. 1: nur, wenn der
        # geöffnete Termin auch wirklich im Termine-Ordner liegt (sonst ist eine gleichnamige
        # Datei dort eine andere).
        offener_name = (os.path.basename(self._aktueller_pfad).casefold()
                        if self._aktueller_pfad and _im_termine_ordner(self._aktueller_pfad) else None)

        dateien = {name.casefold(): name for name in vorhandene}  # Windows unterscheidet Groß und Klein nicht

        gefragt: dict[str, tuple] = {}  # Stand der vorhandenen Datei, als nach ihr gefragt wurde

        uebersprungen: list[tuple[str, str]] = []  # (Termin, Grund) für den Bericht

        def aktion_fuer(name: str) -> str:
            vorhandener = dateien[name.casefold()]
            with _wartecursor():
                gefragt.setdefault(vorhandener, dateistand(ordner / vorhandener))
                self._fassungen = (fassung_im_ordner(ordner / vorhandener), fassung_in_sicherung(zip_pfad, name, passwort))
            offen = name.casefold() == offener_name
            aktion = self._konflikt_abfragen(name, ist_offener_termin=offen)
            if aktion == "ueberspringen":
                uebersprungen.append((self._name_des_vorhandenen(vorhandener),
                                      "gerade geöffnet, unverändert" if offen else "schon vorhanden, unverändert"))
            return aktion

        entscheidungen, _anzahl = _wiederherstellungsziele_planen(namen, vorhandene, ordner, aktion_fuer)

        if not entscheidungen:
            namen_text = "; ".join(name for name, _grund in uebersprungen[:3])
            mehr = f" und {len(uebersprungen) - 3} weitere" if len(uebersprungen) > 3 else ""
            self._melden(f"Nichts wiederhergestellt, alles ist unverändert. Übersprungen: {namen_text}{mehr}.")
            return

        def noch_wie_gefragt() -> None:
            """Während der Rückfragen kann z. B. ein zweites Fenster etwas gespeichert haben: Ohne Frage dazu wird nichts ersetzt."""
            da = [z for z in entscheidungen.values() if (ordner / z).exists()]
            gruende = (("Diese Termine liegen inzwischen auch im Termine-Ordner:", [z for z in da if z not in vorhandene]),
                       ("Diese Termine haben sich während der Rückfragen geändert:",
                        [z for z in da if z in vorhandene and dateistand(ordner / z) != gefragt.get(z)]))
            if texte := ["\n".join([grund, *(f"  • {name}" for name in namen)]) for grund, namen in gruende if namen]:
                raise _InzwischenGeaendert("\n\n".join(texte))

        self._wiederherstellung_ausfuehren(zip_pfad, entscheidungen, passwort, uebersprungen, noch_wie_gefragt)

    def _sicherung_inhalt_lesen(self, zip_pfad: str) -> tuple[list[str], str | None] | None:
        """Liest das Inhaltsverzeichnis der Sicherung und fragt bei Bedarf das Passwort ab.
        Liefert (Namen, Passwort) oder None nach Abbruch bzw. Fehler (die Meldung ist dann schon
        gezeigt)."""
        passwort: str | None = None
        namen: list[str] | None = None
        # Desktop-Prüfung 14.10.2026 (Teil 7 Nr. 2): einmal ohne und dreimal mit Passwort -
        # vorher wurde das dritte eingegebene Passwort nie geprüft.
        for versuch in range(4):
            try:
                namen = sicherung_inhalt(zip_pfad, passwort=passwort)
                break
            except PasswortFalschError:
                if versuch == 3:
                    break
                titel = "Passwort erforderlich" if passwort is None else "Passwort falsch"
                text = "Diese Sicherung ist passwortgeschützt. Bitte Passwort eingeben:" if passwort is None \
                    else "Das Passwort war falsch. Bitte erneut eingeben:"
                eingabe = ""
                while not eingabe:
                    eingabe = PasswortAbfrage.fragen(self.eltern, titel, text)
                    if eingabe is None:
                        return None
                    # Teil 7 Nr. 11: leere Eingabe kostet keinen Versuch.
                    titel, text = "Passwort fehlt", "Bitte ein Passwort eingeben:"
                passwort = eingabe
            except ValueError as exc:
                QMessageBox.warning(self.eltern, "Sicherung nicht lesbar", str(exc))
                return None
            except OSError as exc:
                QMessageBox.warning(self.eltern, "Sicherung nicht lesbar",
                                    f"Die Sicherung konnte nicht gelesen werden.\n\n{_klartext_fehler(exc)}")
                return None
        if namen is None:
            QMessageBox.warning(self.eltern, "Passwort falsch", "Das Passwort war auch beim dritten Versuch falsch. Abgebrochen.")
            return None
        return namen, passwort

    def _wiederherstellung_ausfuehren(self, zip_pfad: str, entscheidungen: dict, passwort: str | None,
                                      uebersprungen: list[tuple[str, str]], noch_wie_gefragt: Callable[[], None]) -> None:
        """Stellt die gewählten Termine wieder her und meldet das Ergebnis (auch Teilfehler)."""
        aufgehoben: dict[str, str] = {}
        try:
            with _wartecursor():
                wiederhergestellt = sicherung_wiederherstellen(
                    zip_pfad, entscheidungen, passwort=passwort, vor_dem_ersetzen=noch_wie_gefragt, aufgehoben=aufgehoben)
        except _InzwischenGeaendert as exc:
            self._geschrieben([])
            QMessageBox.warning(self.eltern, "Nichts wiederhergestellt",
                                f"{exc}\n\nEs wurde nichts ersetzt. Bitte noch einmal „Sicherung wiederherstellen…“ wählen.")
            return
        except AufhebenFehlgeschlagenError as exc:
            ursache = _klartext_fehler(exc.ursache)
            name = self._namen_der_dateien([exc.ziel])[exc.ziel]
            QMessageBox.warning(
                self.eltern, "Nichts wiederhergestellt",
                f"Vor dem Überschreiben hebt das Programm den bisherigen Stand als Kopie auf. Das ging nicht bei:\n  • {name}\n\n"
                f"{ursache}\n\nEs wurde nichts ersetzt. Behebe die Ursache und versuche es noch einmal, oder wähle für diesen "
                "Termin „Als Kopie importieren“.")
            return
        except NichtsErsetztError as exc:
            QMessageBox.warning(
                self.eltern, "Nichts wiederhergestellt",
                f"Dieser Termin lässt sich gerade nicht ersetzen:\n  • {self._namen_der_dateien([exc.ziel])[exc.ziel]}\n\n"
                f"{self._gesperrt_text(exc.ursache)}\n\nEs wurde nichts ersetzt.")
            return
        except TeilweiseWiederhergestelltError as exc:
            # QS-Prüfung 07.10.2026, Befund 3: nennen, was schon ersetzt ist.
            ursache = self._gesperrt_text(exc.ursache) if isinstance(exc.ursache, PermissionError) else _klartext_fehler(exc.ursache)
            kopien = self._kopien_vermerken(zip_pfad, entscheidungen, passwort, exc.geschrieben)
            self._uebernommen(exc.geschrieben)
            fehlt = [ziel for ziel in entscheidungen.values() if ziel not in exc.geschrieben]
            namen = self._namen_der_dateien(fehlt)
            self._bericht_zeigen(
                "Wiederherstellen unvollständig", f"Die Sicherung wurde nur teilweise wiederhergestellt:\n\n{ursache}",
                self._bericht(exc.geschrieben, uebersprungen, kopien, aufgehoben)
                + ["Nicht wiederhergestellt:\n" + "\n".join(f"  • {namen[ziel]}" for ziel in fehlt)] * bool(fehlt), warnung=True)
            self._melden(f"Wiederherstellen unvollständig: {_termine(len(exc.geschrieben))} wiederhergestellt.")
            return
        except Exception as exc:
            # Teil 9 Nr. 5: ins Absturzprotokoll - außer bei erwartbaren Datei- und
            # Prüffehlern. Eine beschädigte Sicherung ist dabei kein Programmfehler, deshalb
            # ohne den Hinweis aus _fehlertext.
            if not isinstance(exc, (OSError, sqlite3.Error, ValueError)):
                fehler_protokollieren(exc)
                beschreibung = f"{type(exc).__name__}: {exc}"
            else:
                beschreibung = _klartext_fehler(exc)
            QMessageBox.critical(
                self.eltern, "Wiederherstellen fehlgeschlagen",
                f"Die Sicherung konnte nicht wiederhergestellt werden.\n\n{beschreibung}",
            )
            return

        kopien = self._kopien_vermerken(zip_pfad, entscheidungen, passwort, wiederhergestellt)
        self._uebernommen(wiederhergestellt)
        kurz = (f"{_termine(len(wiederhergestellt))} wiederhergestellt"
                + (f", {len(uebersprungen)} übersprungen" if uebersprungen else "") + f". {self._wo(len(wiederhergestellt))}").rstrip()
        self._melden(kurz)
        # Teil 7 Nr. 11: wie beim Erstellen ein Meldungsfenster statt nur der Statuszeile.
        self._bericht_zeigen("Wiederherstellen abgeschlossen", kurz,
                             self._bericht(wiederhergestellt, uebersprungen, kopien, aufgehoben))

    def _uebernommen(self, namen: list[str]) -> None:
        # Ein überschriebener Termin belegt vielleicht nicht mehr, dass die Ergebnisse der Richter geholt sind: gleich nachsehen.
        desktop_container.steuerung().belege_zeit = float("-inf")
        self._geschrieben(namen)

    @staticmethod
    def _gesperrt_text(exc: PermissionError) -> str:
        return ("Vermutlich ist er in einem zweiten Programmfenster geöffnet, oder ein anderes Programm (z. B. Virenscanner, "
                "Synchronisierung) benutzt die Datei gerade. Schließe das andere Fenster und wähle dann noch einmal „Sicherung "
                f"wiederherstellen…“.\n\n(Technisch: {_technischer_text(exc)})")

    def _name_des_vorhandenen(self, dateiname: str) -> str:
        fassung = self._fassungen[0]
        return _termin_name(fassung.verein, fassung.datum) if fassung.lesbar else dateiname

    @staticmethod
    def _namen_der_dateien(dateien: list[str]) -> dict[str, str]:
        """Dateiname -> „Verein, Datum“; mit Dateiname, wo das nicht eindeutig ist, und nur dieser, wenn nicht lesbar."""
        namen = dict.fromkeys(dateien, "")
        try:
            da = {t.dateiname.casefold(): _termin_name(t.verein, t.datum) for t in liste_termine(termine_ordner()) if t.lesbar}
        except (OSError, sqlite3.Error):
            da = {}
        for datei in dateien:
            namen[datei] = da.get(datei.casefold(), datei)
        gleich = list(namen.values())
        return {d: f"{n} ({d})" if gleich.count(n) > 1 else n for d, n in namen.items()}

    def _bericht(self, geschrieben: list[str], uebersprungen: list[tuple[str, str]], kopien: dict[str, str],
                 aufgehoben: dict[str, str]) -> list[str]:
        """Die Absätze des Schlussberichts: jeder Termin beim Namen (UX-Test 12/2026, N-5)."""
        namen = self._namen_der_dateien(geschrieben)

        def zeile(ziel: str) -> str:
            if ziel in kopien:
                return f"  • {namen[ziel]} – als Kopie, erkennbar am Zusatz „{kopien[ziel]}“"
            return f"  • {namen[ziel]}" + (" – überschrieben" if ziel in aufgehoben else "")

        absaetze = ["Wiederhergestellt:\n" + "\n".join(map(zeile, geschrieben))]
        if uebersprungen:
            absaetze.append("Übersprungen:\n" + "\n".join(f"  • {name} – {grund}" for name, grund in uebersprungen))
        if aufgehoben:
            einer = len(aufgehoben) == 1
            lesbar = {pfad for pfad in aufgehoben.values() if fassung_im_ordner(pathlib.Path(pfad)).lesbar}
            ordner = os.path.dirname(next(iter(aufgehoben.values())))
            absaetze.append(
                f"{'Der bisherige Stand ist' if einer else 'Die bisherigen Stände sind'} als Kopie aufgehoben:\n"
                + "\n".join(f"  • {namen.get(ziel, ziel)}: {os.path.basename(pfad)}"
                            + ("" if pfad in lesbar else " – war schon vorher nicht lesbar") for ziel, pfad in aufgehoben.items())
                + f"\nOrdner: {ordner}"
                + (f"\nSo öffnest du {'die Kopie' if einer else 'eine Kopie'}: in der Terminübersicht „Andere Termin-Datei "
                   "öffnen…“ wählen. Soll sie wieder gelten, kopiere sie in den Ordner „Termine“, dann steht sie in der Liste."
                   if lesbar else ""))
        return absaetze

    def _bericht_zeigen(self, titel: str, einleitung: str, absaetze: list[str], warnung: bool = False) -> None:
        """RollMeldung, weil eine Sicherung viele Termine enthalten kann."""
        _ausfuehren(RollMeldung(self.eltern, titel, "\n\n".join([einleitung, *absaetze]), [("ok", "OK")], warnung=warnung))

    @staticmethod
    def _kopien_vermerken(zip_pfad: str, entscheidungen: dict, passwort: str | None, geschrieben: list[str]) -> dict[str, str]:
        """Merkt sich zu jeder „Als Kopie“ importierten Datei, von wann ihr Stand ist (für Terminübersicht und
        Seitenleiste). Liefert je Zieldatei den Zusatz für den Bericht."""
        kopien = {name: ziel for name, ziel in entscheidungen.items()
                  if ziel in geschrieben and ziel.casefold() != name.casefold()}
        zusaetze = {}
        for name, ziel in kopien.items():
            zeit = fassung_in_sicherung(zip_pfad, name, passwort).zeit
            desktop_sicherungsvermerk.kopie_merken(str(termine_ordner() / ziel), zeit)
            zusaetze[ziel] = _kopie_zusatz(zeit)
        return zusaetze

    def _konflikt_abfragen(self, dateiname: str, ist_offener_termin: bool = False) -> str:
        """Fragt bei einem Namenskonflikt (Termin existiert bereits) nach, wie verfahren
        werden soll. Gibt "ueberschreiben", "kopie" oder "ueberspringen" zurück. Ist
        `dateiname` gerade der im Hauptfenster geöffnete Termin, wird "Überschreiben" gar
        nicht erst angeboten - die noch offene Datenbankverbindung würde damit kollidieren
        (auf Windows vermutlich mit einer schwer verständlichen Dateisperren-Fehlermeldung)."""
        vorhanden, sicherung = self._fassungen
        # Was wegfiele, steht oben: Bei „Sehr groß“ rollt der Text.
        wegfall = "" if ist_offener_termin else f" {_wegfall_text(vorhanden, sicherung)}"
        text = (
            f"„{self._name_des_vorhandenen(dateiname)}“ gibt es schon.{wegfall}\n\n"
            f"Vorhandener Termin:\n{_fassung_text(vorhanden, 'Zuletzt geöffnet oder geändert')}\n\n"
            f"In der Sicherung:\n{_fassung_text(sicherung, 'Gesichert')}\n\n"
            f"{fassungen_vergleich(vorhanden, sicherung)}\n\n"
        )
        if ist_offener_termin:
            text += ("Er ist gerade geöffnet und bleibt, wie er ist; zum Überschreiben erst einen anderen Termin "
                     "öffnen oder das Programm neu starten, dann noch einmal wiederherstellen.")
        else:
            text += ("Was soll mit dem vorhandenen Termin passieren? Vor dem "
                     "Überschreiben hebt das Programm ihn als Kopie auf.")
        # RollMeldung statt QMessageBox: Bei „Sehr groß“ lagen die Knöpfe sonst unter dem Bildschirmrand.
        meldung = RollMeldung(
            self.eltern, "Termin bereits vorhanden", text,
            [*([] if ist_offener_termin else [("ueberschreiben", "Überschreiben")]),
             ("kopie", "Als Kopie importieren"), ("ueberspringen", "Überspringen")])
        _ausfuehren(meldung)
        return meldung.gewaehlt


class DatensicherungTab(QWidget):
    """Export/Import ALLER Termine als ZIP-Datei (optional passwortgeschützt), unabhängig
    vom gerade im Hauptfenster geöffneten Termin - Datengrundlage ist immer der komplette
    Termine-Ordner (termine_ordner()), nicht die aktuelle Datenbankverbindung self.conn
    der übrigen Tabs. Deckt den bisher fehlenden Datensicherungsweg ab: bislang ließ sich
    der Termine-Ordner nur manuell (Datei-Explorer) sichern."""

    eigener_titel = True

    def __init__(self, parent=None, aktueller_pfad: str | None = None, conn=None):
        super().__init__(parent)
        self.conn = conn  # für „Ergebnisse wiederherstellen…“
        self._aktueller_pfad = aktueller_pfad

        # Kurz mit Hilfe-Symbol, der volle Text im Tooltip (Marco 01.11.2026). Das Wichtigste
        # - es sind ALLE Termine - steht in der kurzen Zeile.
        hinweis = kurzer_hinweis(
            # UX-Test 2026-11, T10: „Passwort getrennt aufbewahren“ klang, als sei ein Passwort
            # Pflicht (Werner erschrak) - es ist freiwillig.
            "Eine Datei mit ALLEN Terminen, auf Wunsch mit Passwort. Speichere sie am besten auf einem USB-Stick.",
            "Sichert bzw. liest ALLE Termine aus dem gemeinsamen Termine-Ordner "
            f"(„{termine_ordner()}“) als eine einzige Sicherungsdatei (ZIP-Datei: eine gepackte Datei mit der Endung .zip, "
            "die alle Termine enthält) - nicht "
            "nur den gerade geöffneten Termin. Ein Passwort ist freiwillig. Wer eines vergibt, "
            "bewahrt es am besten getrennt von der Sicherungsdatei auf (z. B. nicht auf "
            "demselben USB-Stick).",
        )

        erstellen_btn = QPushButton("Sicherung erstellen…")
        erstellen_btn.clicked.connect(self._sicherung_erstellen)

        wiederherstellen_btn = QPushButton("Sicherung wiederherstellen…")
        wiederherstellen_btn.clicked.connect(self._sicherung_wiederherstellen)

        # Marco 12.11.2026: einzelne Ergebniswerte aus den automatischen Kopien des geöffneten Termins
        # zurückholen (nicht aus der ZIP-Sicherung). Nicht bei PostgreSQL (dort gibt es keine Kopien).
        self.ergebnisse_aus_kopie_btn = QPushButton("Ergebnisse wiederherstellen…")
        self.ergebnisse_aus_kopie_btn.setToolTip(
            "Zeigt die automatischen Kopien des geöffneten Termins (Ordner „Auto-Sicherung“) und lässt "
            "einzelne Ergebniswerte per Haken auf deren Stand zurücksetzen.")
        self.ergebnisse_aus_kopie_btn.clicked.connect(self._ergebnisse_aus_kopie_holen)
        if conn is None or not hasattr(conn, "backup") or not aktueller_pfad:
            self.ergebnisse_aus_kopie_btn.setEnabled(False)
            self.ergebnisse_aus_kopie_btn.setToolTip(
                "Nur für Termine als Datei (SQLite); bei PostgreSQL sichert der Datenbankserver.")

        als_hauptknopf(erstellen_btn)

        self.kopf = AnsichtsKopf("Datensicherung", "Sichert alle deine Termine auf einmal")
        # Nicht geholte Ergebnisse der Richter fehlen in jeder Sicherung (Nachprobe 28.12.2026, N5).
        self.richter_hinweis = HinweisZeile("fehlt")
        if desktop_container.verfuegbar():
            desktop_container.steuerung().geaendert.connect(self._richter_hinweis_zeigen)

        inhalt = UmbruchLabel(SICHERUNG_INHALT)
        self.letzte_label = UmbruchLabel(name="leise")
        self.letzte_label.setToolTip(
            "Zählt jede Sicherung an diesem Rechner, in der dieser Termin enthalten war.")
        self.letzte_label.hide()  # füllt erst aktualisieren()
        sichern = Karte("Sichern")
        sichern.inhalt.addWidget(hinweis)
        sichern.inhalt.addWidget(inhalt)
        sichern.inhalt.addWidget(self.letzte_label)
        sichern.inhalt.addSpacing(4)
        sichern.inhalt.addWidget(erstellen_btn, 0, Qt.AlignLeft)
        sichern.inhalt.addStretch(1)

        holen = Karte("Zurückholen")
        holen.zeile("Ganze Sicherung", "zum Beispiel auf einem neuen Rechner", wiederherstellen_btn)
        holen.zeile("Frühere Ergebnisse", "aus den automatischen Kopien dieses Termins", self.ergebnisse_aus_kopie_btn)
        holen.zeile("Gelöschte Teilnehmer", "in der Ansicht „Teilnehmer“ über „Aus Sicherung holen…“")
        holen.inhalt.addStretch(1)

        self.fuss = FussLeiste("Bevor beim Zurückholen etwas ersetzt wird, fragt das Programm nach.")
        self.status_label = self.fuss.status_label  # reiner Text (S-1): enthält Pfade/Namen
        # Jede Aktion endet mit einer Meldung, dann stimmt auch „Zuletzt gesichert“ wieder.
        self.status_label.geaendert.connect(lambda _text: self.aktualisieren())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.kopf)
        layout.addWidget(self.richter_hinweis)
        layout.addWidget(RollBereich(SpaltenReihe(sichern, holen, zeichen=48)), 1)
        layout.addWidget(self.fuss)

    def _richter_hinweis_zeigen(self) -> None:
        if isValid(self) and self.isVisible():  # die Steuerung überlebt den Terminwechsel
            self.richter_hinweis.setzen(desktop_container.sicherung_hinweis())

    def aktualisieren(self) -> None:
        """Nur „Zuletzt gesichert“ (derselbe Vermerk wie in der Checkliste); die Aktionen lesen den
        Termine-Ordner jedes Mal frisch."""
        self.richter_hinweis.setzen(desktop_container.sicherung_hinweis())
        self.letzte_label.setHidden(self.conn is None)
        if self.conn is None:
            return
        try:
            veranstaltung = desktop_sicherungsvermerk.mit_vermerk(self.conn, get_veranstaltung(self.conn))
            tag = checkliste.ausdrucke_lesen(veranstaltung).get("sicherung")
            gesichert = checkliste.sicherung_stand(veranstaltung)  # fehlt in Vermerken älterer Versionen
            geaendert = tag is not None and gesichert is not None and gesichert != termin_stand(self.conn)
        except Exception as exc:  # noqa: BLE001 - wie _erstellt_merken: stört die gelungene Sicherung nicht
            fehler_protokollieren(exc)
            self.letzte_label.hide()
            return
        if tag is None:
            self.letzte_label.setText("Für diesen Termin ist noch keine Sicherung vermerkt.")
        else:
            wann = "heute" if tag == _heute() else f"am {tag:%d.%m.%Y}"
            fehlt = fehlt_text(self, "darin")
            self.letzte_label.setText(f"Dieser Termin wurde zuletzt {wann} gesichert."
                                      + (" Danach wurde er geändert, das fehlt in der Sicherung." if geaendert else "")
                                      + (f" {fehlt}" if fehlt else ""))

    def _ergebnisse_aus_kopie_holen(self) -> None:
        """Setzt angekreuzte Ergebniswerte des geöffneten Termins auf den Stand einer automatischen
        Kopie zurück (Marco 12.11.2026). Vor dem Überschreiben fragt das Programm nach."""
        kopien = auto_sicherungen_zu_termin(self._aktueller_pfad, auch_ersetzte=True) if self._aktueller_pfad else []
        dialog = ErgebnisseSicherungDialog(self, self.conn, kopien)
        try:
            if _ausfuehren(dialog) != QDialog.Accepted:
                return
            auswahl = dialog.ausgewaehlte_werte()
            if not auswahl:
                self.status_label.setText("Nichts ausgewählt, die Ergebnisse sind unverändert.")
                return
            teilnehmer = len({teilnehmer_id for teilnehmer_id, _wert in auswahl})
            if not _ja_nein(
                self, "Ergebnisse überschreiben",
                f"{len(auswahl)} Wert(e) von {teilnehmer} Teilnehmer(n) auf den Stand der Kopie "
                "zurücksetzen?\n\nDie jetzigen Werte werden überschrieben und lassen sich nicht "
                "rückgängig machen.",
            ):
                return
            try:
                with _wartecursor():
                    zahl = ergebnis_werte_wiederherstellen(self.conn, dialog.quelle_conn(), auswahl)
            except Exception as exc:  # noqa: BLE001 - z. B. gesperrte Datei; die Funktion rollt zurück
                _db_fehler_anzeigen(self, exc, "Die Ergebnisse konnten nicht zurückgesetzt werden.")
                return
        finally:
            dialog.schliesse_quelle()
        desktop_container.geholtes_ueberschrieben()
        self.status_label.setText(f"Aus automatischer Kopie wiederhergestellt: {zahl} Wert(e).")

    @staticmethod
    def _dateiname_vorschlag() -> str:
        """UX-Test 2026-11, T11 (Marco 04.11.2026): Tag und Umfang der Sicherung, z. B.
        "SHS-Sicherung_2026-11-04_alle-Termine.zip" (nach Datum sortierbar). Vorher (K10, 02.10.2026) standen Datum und
        Verein des geöffneten Termins im Namen - das wirkte, als sei nur dieser gesichert."""
        return f"SHS-Sicherung_{datetime.date.today().isoformat()}_alle-Termine.zip"

    def _offener_termin_im_ordner(self) -> bool:
        """Liegt der geöffnete Termin im Termine-Ordner (bzw. ist keiner geöffnet)?"""
        return not self._aktueller_pfad or _im_termine_ordner(self._aktueller_pfad)

    def _mitsichern_abfragen(self) -> list[str] | None:
        """Desktop-Prüfung 14.10.2026 (Teil 7 Nr. 1, Marcos Entscheidung): Liegt der geöffnete
        Termin außerhalb des Termine-Ordners (z. B. auf einem USB-Stick), wäre er nicht in der
        Sicherung - deshalb fragen. Liefert die zusätzlich zu sichernden Pfade ([] = ohne ihn)
        oder None bei Abbruch."""
        if self._offener_termin_im_ordner() or not os.path.isfile(self._aktueller_pfad):
            return []
        box = QMessageBox(self)
        box.setTextFormat(Qt.PlainText)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Geöffneter Termin außerhalb des Termine-Ordners")
        box.setText(
            "Der geöffnete Termin liegt nicht im Termine-Ordner und wäre deshalb nicht in der "
            f"Sicherung:\n{_pfad_anzeige(self._aktueller_pfad)}\n\nTermine-Ordner: "
            f"{_pfad_anzeige(str(termine_ordner()))}"
        )
        mit_btn = box.addButton("Mitsichern", QMessageBox.AcceptRole)
        ohne_btn = box.addButton("Ohne ihn fortfahren", QMessageBox.ActionRole)
        box.addButton("Abbrechen", QMessageBox.RejectRole)
        box.setDefaultButton(mit_btn)
        _ausfuehren(box)
        if box.clickedButton() is mit_btn:
            return [self._aktueller_pfad]
        if box.clickedButton() is ohne_btn:
            return []
        return None

    def _sicherung_erstellen(self) -> None:
        zusaetzliche = self._mitsichern_abfragen()
        if zusaetzliche is None:
            return
        # Nur wenn der geöffnete Termin in die Sicherung kommt.
        mit_offenem = bool(self._aktueller_pfad) and bool(zusaetzliche or self._offener_termin_im_ordner())
        if mit_offenem and not ergebnisse_klaeren(self, SICHERN):
            self.aktualisieren()
            return
        dialog = SicherungErstellenDialog(self, desktop_container.sicherung_hinweis())
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        passwort = dialog.passwort()

        vorschlag = os.path.join(os.path.expanduser("~"), self._dateiname_vorschlag())
        pfad, _ = QFileDialog.getSaveFileName(self, "Sicherung speichern", vorschlag, SICHERUNG_DATEIFILTER)
        if not pfad:
            return

        # Vor dem Sichern gelesen: Ändert währenddessen jemand etwas, erinnert der Überblick lieber noch einmal.
        stand: list[str] = []
        if self.conn is not None:
            _vermerk_versuchen(self.conn, lambda: stand.append(termin_stand(self.conn)))

        roh_gesichert: list[str] = []
        gesichert: dict[str, str] = {}
        try:
            with _wartecursor():
                anzahl = sicherung_erstellen(
                    pfad, passwort=passwort, zusaetzliche=zusaetzliche, roh_gesichert=roh_gesichert,
                    gesichert=gesichert,
                )
        except ValueError as exc:
            QMessageBox.warning(self, "Sicherung nicht möglich", str(exc))
            return
        except Exception as exc:  # breiter Fänger, z.B. Zielordner nicht beschreibbar
            QMessageBox.critical(
                self, "Sicherung fehlgeschlagen",
                f"Die Sicherung konnte nicht erstellt werden.\n\n{_fehlertext(exc)}",
            )
            return

        # Hinweis „erstellt“ in der Checkliste - nur wenn der geöffnete Termin in der Sicherung steckt.
        if self.conn is not None and (zusaetzliche or self._offener_termin_im_ordner()):
            _erstellt_merken(self.conn, "sicherung", stand[0] if stand else None)
        # Für alle enthaltenen Termine in den Programmeinstellungen (Frage 45), ihre Dateien bleiben unverändert.
        desktop_sicherungsvermerk.merken(gesichert, _heute())
        zusatz = ", passwortgeschützt" if passwort else ""
        fehlt = fehlt_text(self, "in der Sicherung") if mit_offenem else ""
        self.status_label.setText(f"Sicherung erstellt: {_pfad_anzeige(pfad)} ({anzahl} Termin(e){zusatz})."
                                  + (f"\n{fehlt}" if fehlt else ""))
        # UX-Test U7 (Marco 03.10.2026): auch hier ein Meldungsfenster statt nur der Statuszeile.
        # Offene Punkte O1 (Marco 18.10.2026): Dateien, die sich nicht als Termin lesen ließen,
        # sind roh gesichert - das soll der Anwender wissen.
        # UX-Test 2026-12, B9d (Marco 16.12.2026): Eine Sicherung auf demselben Rechner hilft
        # nicht, wenn er ausfällt - die Meldung sagt, wohin die Datei gehört.
        hinweis = f"{fehlt}\n\n{SICHERUNG_WEITERGEBEN_HINWEIS}" if fehlt else SICHERUNG_WEITERGEBEN_HINWEIS
        if roh_gesichert:
            hinweis += (
                "\n\nDiese Dateien ließen sich nicht als Termin lesen und wurden unverändert "
                "(samt einer eventuell vorhandenen Rücksprung-Datei) mitgesichert:\n"
                + "\n".join(f"• {name}" for name in roh_gesichert)
            )
        _datei_gespeichert_melden(
            self, pfad, f"Sicherung erstellt ({anzahl} Termin(e){zusatz})", datei_oeffnen_text=None,
            hinweis=hinweis,
        )

    def _sicherung_wiederherstellen(self) -> None:
        Wiederherstellung(self, self._aktueller_pfad, melden=self.status_label.setText,
                          wo=lambda _zahl: "Neue Termine erscheinen in der Terminübersicht unter „Anderer Termin“.").starten()
