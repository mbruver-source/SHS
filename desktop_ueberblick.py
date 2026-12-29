"""
Ansicht „Überblick“ der Desktop-Oberfläche: Startansicht mit Kennzahlen, dem, was als Nächstes ansteht, und
den nächsten Punkten der Checkliste (Entwurf der neuen Oberfläche, Marco 23.12.2026). Was ansteht, bestimmt
`was_ansteht` ohne Qt; die Ansicht zeigt es nur an und meldet per Signal, wohin es gehen soll.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

import datetime
import sqlite3
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QBoxLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget
from shiboken6 import isValid

import checkliste
import desktop_container
from db import (
    _hundefuehrer_schluessel,
    berechne_auswertung,
    chip_fehlt,
    doppelt_eingeplante_pruefungen,
    get_veranstaltung,
    hunde_anzahl,
    hunde_gruppieren,
    lies_pruefungsdatum,
    list_teilnehmer,
    neue_po_gilt_fuer_veranstaltung,
    termin_stand,
    zeitplan_bezeichnung,
    zeitplan_gruppen_status,
    zeitplan_schaeden,
    zeitplan_ueberschneidungen,
)
from desktop_bausteine import (
    als_hauptknopf,
    AnsichtsKopf,
    Fortschrittsbalken,
    HakenZeile,
    Kachel,
    Karte,
    KartenZeile,
    link_knopf,
    trennlinie,
    UmbruchLabel,
)
from desktop_checkliste import haken_speichern, hinweise_erstellt
from desktop_gemeinsam import _heute, _kurz_warten
from desktop_sicherungsvermerk import mit_vermerk
from lr_abrechnung import abrechnungszeilen

#: So viele offene Punkte der Checkliste zeigt der Überblick.
NAECHSTE_PUNKTE = 4


def kopf_zaehlung(teilnehmer: list[dict]) -> str:
    """UX-Test 2026-12, B9a: „16 Starts · 14 Hunde · 13 Hundeführer“ für Überblick und Teilnehmer. Ein Start
    ist eine Meldung; die Hunde erkennt hunde_gruppieren wie Teilnehmerliste, Zeitplan und DQ-Übertrag
    (Kennzeichnung, sonst Hundeführer + Rufname), die Hundeführer _hundefuehrer_schluessel wie die
    Überschneidungsprüfung. Eine Meldung, die sich keinem Hund bzw. Hundeführer zuordnen lässt (ohne Rufname
    und Kennzeichnung bzw. ohne Nachname), zählt als eigener."""
    hunde = hunde_anzahl(teilnehmer, hunde_gruppieren(teilnehmer))
    schluessel = [_hundefuehrer_schluessel(t) for t in teilnehmer]
    hundefuehrer = len({s for s in schluessel if s is not None}) + schluessel.count(None)
    starts = len(teilnehmer)
    return (f"{starts} {'Start' if starts == 1 else 'Starts'} · {hunde} {'Hund' if hunde == 1 else 'Hunde'} · "
            f"{hundefuehrer} Hundeführer")


def po_kurz(conn) -> str:
    """„PO 2027“ bzw. „PO 2022“ nach dem Prüfungsdatum des Termins."""
    return "PO 2027" if neue_po_gilt_fuer_veranstaltung(conn) else "PO 2022"


def namen_kurz(teilnehmer: list[dict]) -> str:
    """„Anna Albers, Ben Brandt (2 Starts), Clara Claasen und 5 weitere Starts“ - höchstens drei Namen."""
    je_name = Counter(" ".join(str(t.get(f) or "") for f in ("vorname", "nachname")).strip() or "ohne Namen"
                      for t in teilnehmer)
    eintraege = list(je_name.items())
    text = ", ".join(f"{name} ({starts} Starts)" if starts > 1 else name for name, starts in eintraege[:3])
    rest = sum(starts for _name, starts in eintraege[3:])
    return text + (f" und {rest} weitere{'r Start' if rest == 1 else ' Starts'}" if rest else "")


def hunde_und_namen(teilnehmer: list[dict], hunde: int) -> str:
    """Gezählt werden Hunde, die Liste zeigt Starts: „2 Hunde mit 3 Starts: Anna Albers (2 Starts), Ben Brandt“,
    ohne den Vorsatz, wenn jeder Hund nur einmal vorkommt."""
    namen = namen_kurz(teilnehmer)
    if hunde == len(teilnehmer):
        return namen
    return f"{hunde} {'Hund' if hunde == 1 else 'Hunde'} mit {len(teilnehmer)} Starts: {namen}"


def tage_text(datum: datetime.date | None, heute: datetime.date) -> str:
    """Unterzeile des Überblicks: „Heute ist Prüfungstag“, „Noch 14 Tage bis zur Prüfung“ …"""
    if datum is None:
        return "Das Prüfungsdatum fehlt oder ist nicht lesbar"
    tage = (datum - heute).days
    if tage == 0:
        return "Heute ist Prüfungstag"
    if tage == 1:
        return "Morgen ist Prüfungstag"
    if tage > 1:
        return f"Noch {tage} Tage bis zur Prüfung"
    return "Die Prüfung war gestern" if tage == -1 else f"Die Prüfung war am {datum:%d.%m.%Y}"


@dataclass(frozen=True)
class Anstehend:
    """Eine Zeile unter „Das steht an“. `ziel` ist der Schlüssel der Ansicht, `auswahl` ihr Filter (siehe
    UeberblickAnsicht.ziel_gewuenscht), `stand` (fertig, alle) für den Balken."""
    titel: str
    erklaerung: str
    knopf: str
    ziel: str
    auswahl: str = ""
    stand: tuple[int, int] | None = None


#: `Anstehend.auswahl` für „Jetzt speichern“: kein Filter, sondern die offenen Eingaben speichern.
SPEICHERN = "speichern"


@dataclass(frozen=True)
class Lage:
    """Zahlen des Termins für Kacheln und „Das steht an“ - einmal gelesen, mehrfach benutzt."""
    datum: datetime.date | None
    heute: datetime.date
    starts: list[dict]
    ohne_nummer: list[dict]
    unbezahlt: list[dict]
    ohne_chip: list[dict]
    hunde_ohne_chip: int
    ohne_ergebnis: list[dict]
    letzte_sicherung: datetime.date | None
    #: Beides nur nach dem Prüfungstag gelesen, vorher False.
    sicherung_veraltet: bool
    abrechnung_offen: bool

    @property
    def pruefungstag_erreicht(self) -> bool:
        return self.datum is not None and self.heute >= self.datum

    @property
    def bewertet(self) -> int:
        return len(self.starts) - len(self.ohne_ergebnis)


def lage_lesen(conn, heute: datetime.date) -> Lage:
    veranstaltung = mit_vermerk(conn, get_veranstaltung(conn) or {})
    starts = list_teilnehmer(conn, nur_teilnehmende=True)
    ohne_chip = [t for t in starts if chip_fehlt(t)]
    datum = lies_pruefungsdatum(veranstaltung.get("datum"))
    danach = datum is not None and heute > datum
    gesichert = checkliste.sicherung_stand(veranstaltung) if danach else None
    return Lage(
        datum=datum, heute=heute, starts=starts,
        ohne_nummer=[t for t in starts if t["startnummer"] is None],
        unbezahlt=[t for t in starts if not t["bezahlt"]],
        ohne_chip=ohne_chip, hunde_ohne_chip=hunde_anzahl(ohne_chip, hunde_gruppieren(starts)) if ohne_chip else 0,
        # Disqualifiziert und Abbruch gelten als bewertet, wie in der Rangliste.
        ohne_ergebnis=berechne_auswertung(conn)[1],
        letzte_sicherung=checkliste.ausdrucke_lesen(veranstaltung).get("sicherung"),
        sicherung_veraltet=danach and (gesichert is None or gesichert != termin_stand(conn)),
        abrechnung_offen=(danach and checkliste.ist_offen(veranstaltung, "abrechnung")
                          and bool(abrechnungszeilen(veranstaltung))),
    )


def _zeitplan_ansteht(conn) -> Anstehend | None:
    if zeitplan_schaeden(conn)[0]:  # Marco 24.12.2026: beschädigte Werte stören nur den Zeitplan
        return Anstehend("Der Zeitplan ist nicht lesbar", "Was hilft, steht in der Ansicht „Zeitplan“", "Ansehen",
                         "zeitplan")
    gruppen = zeitplan_gruppen_status(conn)
    fehlend = [g for g in gruppen if not g["eingeplant"]]
    if gruppen and len(fehlend) == len(gruppen):
        return Anstehend("Der Zeitplan fehlt noch", "Das Programm kann einen Vorschlag machen", "Zeitplan erstellen",
                         "zeitplan")
    if fehlend:
        namen = [zeitplan_bezeichnung(g["art"], g["stufe"], g["disziplin"]) for g in fehlend]
        rest = f" und {len(namen) - 3} weitere" if len(namen) > 3 else ""
        titel = "1 Prüfung fehlt" if len(namen) == 1 else f"{len(namen)} Prüfungen fehlen"
        return Anstehend(f"{titel} im Zeitplan", ", ".join(namen[:3]) + rest, "Zum Zeitplan", "zeitplan")
    doppelt = doppelt_eingeplante_pruefungen(conn)
    if doppelt:  # vor den Überschneidungen: Die entstehen oft erst dadurch
        texte = []
        for eintrag in doppelt:
            richter = ", ".join(name for name in eintrag["richter"] if name)
            texte.append(eintrag["bezeichnung"] + (f" ({richter})" if richter else ""))
        rest = f" und {len(texte) - 3} weitere" if len(texte) > 3 else ""
        titel = "1 Prüfung steht" if len(texte) == 1 else f"{len(texte)} Prüfungen stehen"
        return Anstehend(f"{titel} mehrfach im Zeitplan", ", ".join(texte[:3]) + rest, "Ansehen", "zeitplan")
    if zeitplan_ueberschneidungen(conn):
        return Anstehend("Im Zeitplan überschneidet sich etwas",
                         "Ein Team ist gleichzeitig oder zu kurz hintereinander dran", "Ansehen", "zeitplan")
    return None


def was_ansteht(conn, lage: Lage, ungespeichert: bool = False) -> list[Anstehend]:
    """Was der Termin gerade braucht, das Wichtigste zuerst (Reihenfolge des Entwurfs). Ab dem Prüfungstag
    keine Hinweise zum Zeitplan: Er ist eine Orientierung vorab (Marco 23.12.2026)."""
    punkte: list[Anstehend] = []
    if ungespeichert:
        punkte.append(Anstehend("Ergebnisse sind noch nicht gespeichert",
                                "Bitte speichern, bevor du das Programm schließt", "Jetzt speichern", "ergebnisse",
                                SPEICHERN))
    if not lage.starts:
        punkte.append(Anstehend("Noch keine Teilnehmer", "Anmeldeformulare oder eine Liste einlesen, oder unter "
                                "„Teilnehmer“ von Hand erfassen", "Meldungen einlesen", "meldungen"))
        return punkte
    if lage.pruefungstag_erreicht:
        fehlen = len(lage.ohne_ergebnis)
        if fehlen:
            punkte.append(Anstehend("1 Ergebnis fehlt noch" if fehlen == 1 else f"{fehlen} Ergebnisse fehlen noch",
                                    namen_kurz(lage.ohne_ergebnis), "Ergebnisse eintragen", "ergebnisse",
                                    stand=(lage.bewertet, len(lage.starts))))
        elif not ungespeichert:
            punkte.append(Anstehend("Alle Ergebnisse sind da", "Jetzt Rangliste ansehen und Ausdrucke erstellen",
                                    "Rangliste ansehen", "rangliste"))
    if lage.ohne_nummer:
        zahl = len(lage.ohne_nummer)
        punkte.append(Anstehend(f"{zahl} {'Start' if zahl == 1 else 'Starts'} ohne Startnummer",
                                namen_kurz(lage.ohne_nummer),
                                "Startnummern vergeben", "teilnehmer", "nr"))
    if lage.unbezahlt:
        zahl = len(lage.unbezahlt)
        punkte.append(Anstehend("1 Gebühr ist offen" if zahl == 1 else f"{zahl} Gebühren sind offen",
                                namen_kurz(lage.unbezahlt), "Anzeigen", "teilnehmer", "geld"))
    if lage.ohne_chip:
        zahl = lage.hunde_ohne_chip
        punkte.append(Anstehend("1 Chip-Nummer fehlt" if zahl == 1 else f"{zahl} Chip-Nummern fehlen",
                                hunde_und_namen(lage.ohne_chip, zahl), "Ergänzen", "teilnehmer", "chip"))
    if not lage.pruefungstag_erreicht:
        zeitplan = _zeitplan_ansteht(conn)
        if zeitplan is not None:
            punkte.append(zeitplan)
    if lage.abrechnung_offen:
        punkte.append(Anstehend("Leistungsrichter noch nicht abgerechnet",
                                "Kilometer eintragen, dann Übersicht oder Quittungen erstellen", "Richter abrechnen",
                                "abrechnung"))
    if lage.sicherung_veraltet:
        if lage.letzte_sicherung is None:
            titel, text = "Noch keine Datensicherung", "Für diesen Termin ist noch keine vermerkt. Bitte eine erstellen"
        else:
            titel = "Datensicherung ist nicht mehr aktuell"
            text = (f"Die letzte ist vom {lage.letzte_sicherung:%d.%m.%Y}, danach wurde der Termin geändert. "
                    "Bitte eine neue erstellen")
        punkte.append(Anstehend(titel, text, "Sicherung erstellen", "sicherung"))
    if lage.heute == lage.datum and lage.letzte_sicherung != lage.heute:
        letzte = f"Die letzte ist vom {lage.letzte_sicherung:%d.%m.%Y}. " if lage.letzte_sicherung else ""
        punkte.append(Anstehend("Heute noch keine Datensicherung", f"{letzte}Nach der Prüfung bitte eine neue machen",
                                "Sicherung erstellen", "sicherung"))
    return punkte


class UeberblickAnsicht(QWidget):
    """Liest bei jedem Anzeigen frisch aus der Datenbank (`aktualisieren`)."""

    eigener_titel = True

    #: (Ansicht, Auswahl): Ansicht öffnen und, wenn sie es kann, `filter_setzen(auswahl)` aufrufen. Auswahlen für
    #: „Teilnehmer“: "starts", "nr" (ohne Startnummer), "geld" (nicht bezahlt), "chip" (Chip-Nr. fehlt), immer ohne
    #: Meldungen mit „keine Teilnahme“ - so zeigt die Liste genau die gezählten Zeilen.
    ziel_gewuenscht = Signal(str, str)
    #: „Jetzt speichern“: die offenen Eingaben aus „Ergebnisse eintragen“ speichern.
    speichern_gewuenscht = Signal()
    #: Zur Checkliste, dort die erste offene Kategorie aufklappen.
    checkliste_gewuenscht = Signal()

    def __init__(self, conn, parent=None, ungespeichert: Callable[[], bool] | None = None):
        super().__init__(parent)
        self.conn = conn
        #: Liefert, ob in „Ergebnisse eintragen“ noch etwas ungespeichert ist (setzt das Hauptfenster).
        self.ungespeichert = ungespeichert or (lambda: False)
        self._gesperrt: dict[str, str] = {}
        self._gezeigt: object = None
        self._naechste: object = None
        self._umgekehrt: bool | None = None
        self._stand: tuple | None = None

        self.kopf = AnsichtsKopf("Überblick")

        self.starts_kachel = Kachel()
        self.nummern_kachel = Kachel()
        self.gebuehren_kachel = Kachel()
        self.bewertet_kachel = Kachel()
        self._kacheln = (self.starts_kachel, self.nummern_kachel, self.gebuehren_kachel, self.bewertet_kachel)
        for kachel, ziel, auswahl in zip(self._kacheln, ("teilnehmer",) * 3 + ("ergebnisse",),
                                         ("starts", "nr", "geld", ""), strict=True):
            kachel.clicked.connect(lambda _=False, z=ziel, a=auswahl: self.ziel_gewuenscht.emit(z, a))
        self._kachelreihe = QHBoxLayout()
        self._kachelreihe.setSpacing(12)
        for kachel in self._kacheln:
            self._kachelreihe.addWidget(kachel, 1)

        self.ansteht_karte = Karte("Das steht an")
        self.zeilen: list[KartenZeile] = []
        self.knoepfe: list[QPushButton] = []
        self._knopf_schluessel: dict[QPushButton, tuple[str, str]] = {}
        self._zeilen_layout = QVBoxLayout()
        self._zeilen_layout.setSpacing(8)
        self.ansteht_karte.inhalt.addLayout(self._zeilen_layout)
        self.ansteht_karte.inhalt.addStretch(1)

        self.checkliste_btn = link_knopf("Alle zeigen")
        self.checkliste_btn.setAccessibleName("Alle Punkte der Checkliste zeigen")
        self.checkliste_btn.setToolTip("Öffnet die Checkliste bei den ersten offenen Punkten")
        self.checkliste_btn.clicked.connect(self.checkliste_gewuenscht)
        self.checkliste_karte = Karte("Checkliste", self.checkliste_btn)
        self.checkliste_label = QLabel()
        self.checkliste_label.setTextFormat(Qt.PlainText)
        self.checkliste_label.setObjectName("leise")
        self.checkliste_balken = Fortschrittsbalken()
        self.checkliste_zeilen: dict[str, HakenZeile] = {}
        self._punkte_layout = QVBoxLayout()
        self._punkte_layout.setSpacing(8)
        self.checkliste_karte.inhalt.addWidget(self.checkliste_label)
        self.checkliste_karte.inhalt.addWidget(self.checkliste_balken)
        self.checkliste_karte.inhalt.addLayout(self._punkte_layout)
        self.checkliste_frueher_label = UmbruchLabel(name="leise")
        self.checkliste_karte.inhalt.addWidget(self.checkliste_frueher_label)
        self.checkliste_karte.inhalt.addStretch(1)

        self._karten = QBoxLayout(QBoxLayout.LeftToRight)
        self._karten.setSpacing(12)
        self._karten.addWidget(self.ansteht_karte, 3)
        self._karten.addWidget(self.checkliste_karte, 2)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.kopf)
        layout.addLayout(self._kachelreihe)
        layout.addLayout(self._karten)
        layout.addStretch(1)  # die Karten bleiben so hoch wie ihr Inhalt
        self._web_datum: datetime.date | None = None
        self.aktualisieren()
        if desktop_container.verfuegbar():
            steuerung = desktop_container.steuerung()
            steuerung.geaendert.connect(self._container_geaendert)
            QTimer.singleShot(2000, self, steuerung.beim_oeffnen_pruefen)  # erst, wenn das Fenster steht
            self._web_uhr = QTimer(self)
            self._web_uhr.timeout.connect(self._web_uhr_abgelaufen)
            self._web_uhr.start(60_000)

    def _web_uhr_abgelaufen(self) -> None:
        if self.isVisible():
            self._web_nachsehen()

    def _container_geaendert(self) -> None:
        if isValid(self) and self.isVisible():  # die Steuerung überlebt den Terminwechsel
            self.auffrischen_falls_veraltet()

    def aktualisieren(self) -> None:
        fokus = self.focusWidget()
        knopf = self._knopf_schluessel.get(fokus)
        kennung = next((k for k, z in self.checkliste_zeilen.items() if z.haken is fokus), None)
        platz = self.knoepfe.index(fokus) if fokus in self.knoepfe else (
            list(self.checkliste_zeilen).index(kennung) if kennung is not None else 0)
        # Erst alles lesen: Ist die Datei gesperrt, bleibt die Anzeige ganz beim alten Stand.
        stand = self._datei_stand()
        lage = lage_lesen(self.conn, _heute())
        punkte = was_ansteht(self.conn, lage, self.ungespeichert())
        # Vorn nur, was am Prüfungstag drängt: starten, Ergebnisse der Richter holen; „Jetzt speichern“ bleibt davor.
        web = self._web_hinweise(lage)
        vorn = sum(p.auswahl == SPEICHERN for p in punkte)
        punkte[vorn:vorn] = [Anstehend(h.titel, h.text, h.knopf, "web", h.auswahl) for h in web if h.vorn]
        punkte += [Anstehend(h.titel, h.text, h.knopf, "web", h.auswahl) for h in web if not h.vorn]
        veranstaltung = mit_vermerk(self.conn, get_veranstaltung(self.conn))
        self.kopf.unterzeile_setzen(tage_text(lage.datum, lage.heute))
        self._kacheln_zeigen(lage)
        self._ansteht_zeigen(punkte)
        self._checkliste_zeigen(veranstaltung, None if lage.datum is None else (lage.datum - lage.heute).days)
        self._tab_folge_setzen()
        self._stand = stand
        if fokus is None or fokus in self._knopf_schluessel or not self.isVisible():
            return
        # Der Neuaufbau hat den Knopf mit der Tastatur ersetzt: derselbe Punkt, sonst der an seiner Stelle.
        haken = [z.haken for z in self.checkliste_zeilen.values()]
        if knopf is not None:
            gleich = [k for k, schluessel in self._knopf_schluessel.items() if schluessel == knopf]
            ziel = (gleich or self.knoepfe[platz:] or self.knoepfe[-1:] or [self.checkliste_btn])[0]
        elif kennung is not None and fokus not in haken:
            gleich = [self.checkliste_zeilen[kennung].haken] if kennung in self.checkliste_zeilen else []
            ziel = (gleich or haken[platz:] or haken[-1:] or [self.checkliste_btn])[0]
        else:
            return
        QTimer.singleShot(0, ziel, ziel.setFocus)  # neue Knöpfe sind erst danach sichtbar

    def _web_hinweise(self, lage: Lage) -> list[desktop_container.UeberblickHinweis]:
        if "web" in self._gesperrt:
            return []
        self._web_datum = lage.datum
        self._web_nachsehen()
        return desktop_container.ueberblick_hinweise(lage.datum, bool(lage.ohne_ergebnis))

    def _web_nachsehen(self) -> None:
        """Am Prüfungstag und am Tag danach (vielleicht geht es weiter): Läuft die Web-Version, kommen die Handys heran, gibt es etwas zu holen?
        Alles im Hintergrund, und nichts davon startet Podman. Meldet sich etwas Neues, frischt `_container_geaendert` auf."""
        if not desktop_container.verfuegbar() or "web" in self._gesperrt:
            return
        datum, heute = desktop_container.tag_des_termins(self._web_datum), _heute()
        if datum == heute - datetime.timedelta(days=1) or desktop_container.heute_pruefung(datum):
            steuerung = desktop_container.steuerung()
            steuerung.adresse_proben()
            steuerung.netz_proben()
            steuerung.ergebnisse_nachlesen()

    def _datei_stand(self) -> tuple:
        """Ändert sich, wenn ein neuer Tag beginnt oder jemand die Termin-Datei ändert (hier oder anderswo)."""
        return (_heute(), self.conn.total_changes, self.conn.execute("PRAGMA data_version").fetchone()[0],
                desktop_container.merker_stand())

    def auffrischen_falls_veraltet(self) -> None:
        """Beim Aktivieren des Fensters, also auch nach jedem Dialog: liest nur, wenn es etwas Neues gibt. Hat
        gerade jemand anders die Datei gesperrt, wartet das Fenster nur kurz."""
        try:
            with _kurz_warten(self.conn):
                if self._datei_stand() != self._stand:
                    self.aktualisieren()
        except sqlite3.Error:
            pass  # gerade gesperrt oder geschlossen: Die Anzeige bleibt bis zum nächsten Mal

    def _tab_folge_setzen(self) -> None:
        """Tab folgt der Anzeige: Kacheln, „Das steht an“, Checkliste. Neu gebaute Knöpfe hinge Qt hinten an."""
        folge = [*(self._kacheln[::-1] if self._umgekehrt else self._kacheln), *self.knoepfe, self.checkliste_btn,
                 *(z.haken for z in self.checkliste_zeilen.values())]
        for vorher, nachher in zip(folge, folge[1:], strict=False):
            QWidget.setTabOrder(vorher, nachher)

    def verweis_sperren(self, schluessel: str, grund: str) -> None:
        """Wie der Eintrag in der Seitenleiste (Demoprüfung): Knöpfe zu dieser Ansicht sind gesperrt."""
        self._gesperrt[schluessel] = grund
        self._gezeigt = None
        self.aktualisieren()

    # --- Kacheln ---------------------------------------------------------------------------

    def _kacheln_zeigen(self, lage: Lage) -> None:
        starts = len(lage.starts)
        self.starts_kachel.setzen(str(starts), "Start" if starts == 1 else "Starts")
        zaehlung = kopf_zaehlung(lage.starts)
        self.starts_kachel.setToolTip(zaehlung)
        self.starts_kachel.setAccessibleDescription(zaehlung)
        for kachel, liste, offen, fertig in (
            (self.nummern_kachel, lage.ohne_nummer, "ohne Startnummer", "alle haben eine Startnummer"),
            (self.gebuehren_kachel, lage.unbezahlt, "Gebühren offen", "alle haben bezahlt"),
        ):
            if starts and not liste:
                kachel.setzen("", fertig, "fertig")
            else:
                text = "Gebühr offen" if kachel is self.gebuehren_kachel and len(liste) == 1 else offen
                kachel.setzen(str(len(liste)), text, "offen" if liste else "")
        self.bewertet_kachel.setzen(f"{lage.bewertet} von {starts}", "bewertet",
                                    "offen" if lage.pruefungstag_erreicht and lage.ohne_ergebnis else "")
        self._kacheln_ordnen(lage.pruefungstag_erreicht)

    def _kacheln_ordnen(self, umgekehrt: bool) -> None:
        """Ab dem Prüfungstag steht „bewertet“ vorn."""
        if self._umgekehrt == umgekehrt:
            return
        self._umgekehrt = umgekehrt
        reihe = self._kacheln[::-1] if umgekehrt else self._kacheln
        for kachel in self._kacheln:
            self._kachelreihe.removeWidget(kachel)
        for kachel in reihe:
            self._kachelreihe.addWidget(kachel, 1)

    # --- Das steht an ----------------------------------------------------------------------

    def _ansteht_zeigen(self, punkte: list[Anstehend]) -> None:
        if punkte == self._gezeigt:  # sonst ginge bei jedem Anzeigen der Tastaturfokus verloren
            return
        self._gezeigt = punkte
        _leeren(self._zeilen_layout)
        self.zeilen, self.knoepfe, self._knopf_schluessel = [], [], {}
        for punkt in punkte:
            knopf = QPushButton(punkt.knopf)
            knopf.setAccessibleDescription(punkt.titel)
            knopf.clicked.connect(lambda _=False, p=punkt: self._punkt_geklickt(p))
            if punkt.ziel in self._gesperrt:
                knopf.setEnabled(False)
                knopf.setToolTip(self._gesperrt[punkt.ziel])
            if not self.knoepfe:
                als_hauptknopf(knopf)
            balken = Fortschrittsbalken(*punkt.stand, "bewertet") if punkt.stand else None
            zeile = KartenZeile(punkt.titel, punkt.erklaerung, knopf, darunter=balken)
            self._zeilen_layout.addWidget(zeile)
            self.zeilen.append(zeile)
            self.knoepfe.append(knopf)
            self._knopf_schluessel[knopf] = (punkt.ziel, punkt.auswahl)
        if not punkte:
            self._zeilen_layout.addWidget(UmbruchLabel("Alles erledigt."))

    def _punkt_geklickt(self, punkt: Anstehend) -> None:
        if punkt.auswahl == SPEICHERN:
            self.speichern_gewuenscht.emit()
        else:
            self.ziel_gewuenscht.emit(punkt.ziel, punkt.auswahl)

    # --- Checkliste ------------------------------------------------------------------------

    def _checkliste_zeigen(self, veranstaltung: dict | None, tage: int | None) -> None:
        """Die nächsten offenen Punkte, passend zum Abstand zur Prüfung (`tage`). Hier Abgehaktes bleibt stehen, bis der
        Überblick neu geöffnet wird - so lässt sich ein versehentlicher Haken gleich wieder entfernen."""
        self._checkliste_stand_zeigen(veranstaltung)
        naechste, frueher = checkliste.naechste_punkte(veranstaltung, tage, NAECHSTE_PUNKTE)
        self.checkliste_frueher_label.setText(
            "1 früherer Punkt ist noch offen" if frueher == 1 else f"{frueher} frühere Punkte sind noch offen")
        self.checkliste_frueher_label.setHidden(not frueher)
        hinweise = hinweise_erstellt(veranstaltung)
        if naechste != self._naechste or any(z.haken.isChecked() for z in self.checkliste_zeilen.values()):
            self._naechste = naechste
            _leeren(self._punkte_layout)
            self.checkliste_zeilen = {}
            for punkt, kategorie in naechste:
                zeile = HakenZeile(punkt.text, kategorie)
                zeile.haken.toggled.connect(lambda an, k=punkt.kennung: self._haken_geaendert(k, an))
                self._punkte_layout.addWidget(trennlinie())
                self._punkte_layout.addWidget(zeile)
                self.checkliste_zeilen[punkt.kennung] = zeile
        for kennung, zeile in self.checkliste_zeilen.items():
            zeile.hinweis_setzen(hinweise.get(kennung, ""))

    def _checkliste_stand_zeigen(self, veranstaltung: dict | None) -> None:
        alle = checkliste.alle_kennungen(checkliste.struktur(veranstaltung))
        fertig = len(checkliste.erledigte(veranstaltung) & set(alle))
        self.checkliste_label.setText(f"{fertig} von {len(alle)} erledigt")
        self.checkliste_balken.setzen(fertig, len(alle))

    def _haken_geaendert(self, kennung: str, an: bool) -> None:
        if haken_speichern(self, self.conn, kennung, an):
            self._checkliste_stand_zeigen(get_veranstaltung(self.conn))
            self._stand = self._datei_stand()  # eigener Haken: kein Grund, neu aufzubauen
        else:  # zurück auf den gespeicherten Stand
            haken = self.checkliste_zeilen[kennung].haken
            haken.blockSignals(True)
            haken.setChecked(not an)
            haken.blockSignals(False)
            self.checkliste_zeilen[kennung].stand_zeigen()


def _leeren(anordnung) -> None:
    while anordnung.count():
        widget = anordnung.takeAt(0).widget()
        if widget is not None:
            widget.hide()
            widget.deleteLater()
