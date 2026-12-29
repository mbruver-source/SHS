"""
Ansicht „Rangliste“ der Desktop-Oberfläche mit Stechen (Dezember 2026 aus desktop_auswertung.py
ausgelagert): je Prüfung eine Karte mit Stand, Rangfolge und erklärenden Sätzen zu gleichen Punktzahlen.

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import pdf_export
from db import (
    ALLE_DISZIPLINEN,
    berechne_auswertung,
    disziplin_punkte,
    ergebnisse_je_teilnehmer,
    leistungsklasse_label,
    list_teilnehmer,
    pruefung_sortierschluessel,
    setze_stechen_sieger,
    sortiere_pruefungen,
    stechen_gilt_fuer_veranstaltung,
    termine_ordner,
    TeilnehmerGeloescht,
)
from desktop_bausteine import (
    UNTERZEILE_ROLLE,
    AktionsLeiste,
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    Karte,
    MehrKnopf,
    Schild,
    UmbruchLabel,
    WechselKnopf,
    als_hauptknopf,
    link_knopf,
    tabelle_einrichten,
    zeilenhoehe,
    zelle_ausstatten,
)
from desktop_darstellung import _farbe, zeilen_melder
from desktop_gemeinsam import (
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _ausfuehren,
    _bewertungsbogen_fuer_teilnehmer,
    _db_fehler_anzeigen,
    _export_dateiname,
    _ja_nein,
    _kontextmenue_aus_knoepfen,
    _name_passt,
    _NumerischSortierbaresItem,
    _pdf_exportieren,
    tab_verlaesst_tabelle,
    zugaengliche_namen_setzen,
)
from desktop_dialoge_basis import RollMeldung
from desktop_rollen import RollFlaeche, zuletzt_maus
from desktop_ungespeichert import (
    ERSTELLEN,
    eingaben_offen,
    ergebnisse_klaeren,
    ergebnisse_speichern,
    ungespeichert_text,
)
from shs_core import (
    ABBRUCH_ABK,
    ABBRUCH_TEXT,
    DISQUALIFIZIERT_ABK,
    DISQUALIFIZIERT_TEXT,
    MINDESTPUNKTE_JE_DISZIPLIN,
    gleichstand_satz,
    platz_text,
    stechen_gruppen,
    suchpunkte_entschieden,
)

#: Eintrag des Prüfungsfilters, der nichts ausblendet (wie in „Ergebnisse eintragen“).
ALLE_PRUEFUNGEN = "Alle Prüfungen"

SPALTEN = ("Platz", "Nr.", "Name", "Hund", "Punkte", "davon Suche", "Wertnote")
PLATZ, NR, NAME, HUND, PUNKTE, SUCHE, WERTNOTE = range(len(SPALTEN))
#: Diese Spalten teilen sich den Platz, den die übrigen lassen.
_DEHNBAR = (NAME, HUND, WERTNOTE)

_LANGNAMEN = {"DK": "Dreikampf", "Trümmer": "Trümmerfeld", "Fläche": "Flächensuche", "Behältnisse": "Behältnisstrecke"}


def _langer_name(pruefung: str) -> str:
    """„DK LK 1“ -> „Dreikampf, Leistungsklasse 1“; Unbekanntes (beschädigte Daten) ohne langen Namen."""
    kurz, _, stufe = pruefung.partition(" LK ")
    return f"{_LANGNAMEN[kurz]}, Leistungsklasse {stufe}" if kurz in _LANGNAMEN and stufe else ""


def _vorname_nachname(name: str) -> str:
    """"Nachname, Vorname" (Teilnehmerergebnis.name) -> "Vorname Nachname" (wie K2)."""
    nachname, _, vorname = name.partition(", ")
    return f"{vorname} {nachname}".strip()


def _ohne_ergebnis(ausstehend: list[dict], leistungsklasse: str | None) -> list[dict]:
    """Die Starts aus `ausstehend` (berechne_auswertung), die im Ausdruck stehen, nach Startnummer."""
    return sorted((t for t in ausstehend if leistungsklasse is None or leistungsklasse_label(t) == leistungsklasse),
                  key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0))


def _fehlende_starts(ansicht, conn, leistungsklasse: str | None) -> tuple[list[dict], list[dict]]:
    """(alle Starts ohne vollständiges Ergebnis, davon die ohne nicht gespeicherte Eingaben), nach Startnummer."""
    ergebnis_tab = getattr(ansicht.window(), "ergebnis_tab", None)
    alle = _ohne_ergebnis(berechne_auswertung(conn)[1], leistungsklasse)
    return alle, [t for t in alle if ergebnis_tab is None or not ergebnis_tab.offen_bei(t["id"])]


def _fehlende_text(offen: list[dict], wann: str) -> str:
    """„Nach dem Speichern fehlen noch 5 Ergebnisse, z. B. Kim Esch (Nr. 12), …“ mit `wann` als Anfang, sonst ""."""
    if not offen:
        return ""
    namen = ", ".join(f"{t['vorname']} {t['nachname']} "
                      f"({'ohne Nr.' if t['startnummer'] is None else 'Nr. ' + str(t['startnummer'])})" for t in offen[:3])
    if len(offen) == 1:
        return f"{wann} fehlt noch 1 Ergebnis: {namen}."
    return f"{wann} fehlen noch {len(offen)} Ergebnisse{', z. B.' if len(offen) > 3 else ':'} {namen}."


def trotz_fehlender_ergebnisse(ansicht, conn, folge, leistungsklasse: str | None = None) -> bool:
    """Fehlen Ergebnisse, vor dem Ausdruck fragen und die Starts nennen, keine Sperre (wie im Entwurf 12/2026). Um
    Starts mit nicht gespeicherten Eingaben ging es schon in ergebnisse_klaeren, hier nur noch um weitere.
    `folge(Anzahl)` sagt, was dem Ausdruck fehlt. True = trotzdem erstellen."""
    fenster = ansicht.window()
    rahmen, ergebnisse = getattr(fenster, "rahmen", None), getattr(fenster, "ergebnis_tab", None)
    alle, offen = _fehlende_starts(ansicht, conn, leistungsklasse)
    if not offen:
        return True
    if len(offen) == 1:
        titel = "1 Ergebnis fehlt noch" if len(alle) == 1 else "1 weiteres Ergebnis fehlt noch"
    else:
        titel = f"{len(offen)} {'' if len(offen) == len(alle) else 'weitere '}Ergebnisse fehlen noch"
    zeilen = "\n".join(
        f"{t['vorname']} {t['nachname']} ({'ohne Nr.' if t['startnummer'] is None else t['startnummer']}, "
        f"{leistungsklasse_label(t)})" for t in offen)
    eintragen = rahmen is not None and ergebnisse is not None and not rahmen.ist_gesperrt("ergebnisse")
    meldung = RollMeldung(
        ansicht, titel, f"{zeilen}\n\n{folge(len(offen))}",
        [("abbrechen", "Abbrechen"), ("trotzdem", "Trotzdem erstellen"),
         *([("eintragen", "Ergebnisse eintragen")] if eintragen else [])], abbruch="abbrechen", warnung=True)
    _ausfuehren(meldung)
    if meldung.gewaehlt == "eintragen" and rahmen.oeffnen("ergebnisse"):
        ergebnisse.nur_offene_zeigen()
    return meldung.gewaehlt == "trotzdem"


def _stechen_offen(conn, leistungsklasse: str | None, fertig: list | None = None) -> list[str]:
    """Prüfungen, in denen ein Stechen um Platz 1 noch offen ist; `fertig` aus berechne_auswertung statt der Datei."""
    if fertig is None:
        fertig, _ = berechne_auswertung(conn)
    return [
        lk for lk, g in stechen_gruppen(fertig, pruefung_sortierschluessel).items()
        if all(t.stechen == "offen" for t in g) and (leistungsklasse is None or lk == leistungsklasse)
    ]


def ergebnisliste_klaeren(ansicht, conn, leistungsklasse: str | None = None) -> bool:
    """Alles, was vor der Ergebnisliste zu fragen ist: nicht gespeicherte Eingaben und fehlende Ergebnisse in einem
    Fenster (UX-Test 12/2026: Eine Liste mit offenen Starts entstand ohne Hinweis), dazu ein offenes Stechen.
    False = nicht erstellen."""
    if eingaben_offen(ansicht):
        # Was nach dem Speichern fehlt, stimmt nur, wenn die Tabelle die jetzigen Meldungen zeigt.
        if not ansicht.window().ergebnis_tab.vor_dem_speichern_abgleichen():
            return False
    if eingaben_offen(ansicht):
        # Die Frage nennt den Stand nach „Speichern“: Eingaben können Starts fertig machen oder Punkte leeren, ein
        # Stechen erledigen oder erst ergeben.
        tab = ansicht.window().ergebnis_tab
        fertig, ausstehend = berechne_auswertung(conn, tab.ergebnisse_nach_dem_speichern())
        wann = "Nach dem Speichern" if tab.hat_ungespeicherte_aenderungen() else "Damit"
        fehlend = _fehlende_text(_ohne_ergebnis(ausstehend, leistungsklasse), wann)
        stechen = _stechen_offen(conn, leistungsklasse, fertig)
        anfang = "Auch das Stechen um Platz 1 ist dann" if fehlend else f"{wann} ist das Stechen um Platz 1"
        stechen_text = f"{anfang} noch offen: {', '.join(stechen)}." if stechen else ""
        if not ergebnisse_klaeren(ansicht, ERSTELLEN._replace(zudem=" ".join(t for t in (fehlend, stechen_text) if t))):
            return False
        # Ohne Speichern kann ein Stechen offen sein, das die Eingaben erledigt hätten; danach fragt das nächste Fenster.
        neu = set(_stechen_offen(conn, leistungsklasse)) - set(stechen)
        return not neu or _stechen_offen_bestaetigen(ansicht, conn, leistungsklasse)
    stechen = _stechen_offen(conn, leistungsklasse)
    if not _fehlende_starts(ansicht, conn, leistungsklasse)[0]:
        return _stechen_offen_bestaetigen(ansicht, conn, leistungsklasse)
    zudem = f"\n\nAußerdem ist das Stechen um Platz 1 noch offen: {', '.join(stechen)}." if stechen else ""
    return trotz_fehlender_ergebnisse(
        ansicht, conn, lambda _anzahl: "Die Ergebnisliste ist damit nur ein Zwischenstand, Plätze können sich noch "
                                       f"ändern. Oben im PDF steht das auch.{zudem}", leistungsklasse)


def _stechen_offen_bestaetigen(parent, conn, leistungsklasse: str | None = None) -> bool:
    """S1 (Marco 03.10.2026): Rückfrage vor der Ergebnisliste, wenn ein Stechen um Platz 1
    noch offen ist (wie beim Zeitplan mit Überschneidungen). True = trotzdem erzeugen."""
    offen = _stechen_offen(conn, leistungsklasse)
    if not offen:
        return True
    return _ja_nein(
        parent, "Stechen offen",
        "In " + ", ".join(offen) + " sind mehrere punktgleich auf Platz 1 – das Stechen ist noch "
        "nicht eingetragen („Rangliste“ → „Stechen-Sieger festlegen…“).\n\n"
        "Die Ergebnisliste trotzdem jetzt speichern? Dort steht dann „Stechen offen“.",
    )


def _eindeutige_texte(texte: list[str]) -> list[str]:
    """Hängt an mehrfach vorkommende Texte einen Zähler an („A [1]“, „A [2]“), damit eine
    Auswahl per Text eindeutig zugeordnet werden kann (Abschluss-QS 15.10.2026)."""
    gezaehlt: dict[str, int] = {}
    ergebnis = []
    for text in texte:
        if texte.count(text) > 1:
            gezaehlt[text] = gezaehlt.get(text, 0) + 1
            ergebnis.append(f"{text} [{gezaehlt[text]}]")
        else:
            ergebnis.append(text)
    return ergebnis


def spaltenbreiten(noetig: list[int], mindestens: list[int], breite: int, wertnote: int = 0) -> list[int]:
    """Verteilt `breite` auf die Spalten: Platz, Nummer und Punkte bekommen, was sie brauchen, Name, Hund und
    Wertnote teilen sich den Rest. Reicht er nicht, kürzt zuerst die zweite Zeile der Wertnote (`wertnote` ist
    die Breite ihrer ersten), danach geben alle drei anteilig nach, aber nie unter `mindestens`."""
    breiten = list(noetig)
    rest = breite - sum(breiten)
    if rest < 0 and wertnote:
        breiten[WERTNOTE] = noetig[WERTNOTE] - min(-rest, max(0, noetig[WERTNOTE] - wertnote))
        rest = breite - sum(breiten)
        if rest >= 0:
            return breiten
    if rest >= 0:
        for spalte in _DEHNBAR:
            breiten[spalte] += rest // len(_DEHNBAR)
        breiten[WERTNOTE] += breite - sum(breiten)
        return breiten
    spielraum = {s: max(0, breiten[s] - mindestens[s]) for s in _DEHNBAR}
    gesamt = sum(spielraum.values())
    for spalte, frei in spielraum.items():
        if gesamt:
            breiten[spalte] -= min(frei, -(rest * frei // gesamt))  # aufgerundet, sonst fehlt ein Pixel
    return breiten


class PruefungsKarte(Karte):
    """Karte einer Prüfung: Name, Stand, wer noch fehlt, die Rangfolge und die Sätze zu gleichen Punktzahlen.
    Die Tabelle ist so hoch wie ihr Inhalt; gerollt wird die ganze Ansicht."""

    def __init__(self, pruefung: str):
        super().__init__()
        self.pruefung = pruefung
        self.inhalt_nr = 0  # zählt jedes Füllen der Tabelle (noetige_breiten)
        self._breiten: list[int] = []
        self._breiten_stand: tuple | None = None
        self.inhalt.setContentsMargins(12, 8, 12, 8)
        self.inhalt.setSpacing(4)
        titel = QLabel(pruefung)
        titel.setObjectName("kartenTitel")
        titel.setTextFormat(Qt.PlainText)
        self.lang_label = QLabel(_langer_name(pruefung))
        self.lang_label.setObjectName("leise")
        self.lang_label.setTextFormat(Qt.PlainText)
        self.stand = Schild()
        self.anzahl_label = QLabel()
        self.anzahl_label.setObjectName("leise")
        kopf = QHBoxLayout()
        kopf.setSpacing(10)
        kopf.addWidget(titel)
        kopf.addWidget(self.lang_label)
        kopf.addWidget(self.stand, 0, Qt.AlignVCenter)
        kopf.addStretch()
        kopf.addWidget(self.anzahl_label)
        self.inhalt.addLayout(kopf)
        # UX-Test 02.10.2026, U12: Die Namensliste kann sehr lang werden, sie bricht deshalb um.
        self.fehlt_label = UmbruchLabel(name="leise")
        self.inhalt.addWidget(self.fehlt_label)

        self.tabelle = QTableWidget(0, len(SPALTEN))
        self.tabelle.setHorizontalHeaderLabels(list(SPALTEN))
        for spalte in (PUNKTE, SUCHE):
            self.tabelle.horizontalHeaderItem(spalte).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.tabelle.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabelle.setSelectionMode(QAbstractItemView.SingleSelection)
        tabelle_einrichten(self.tabelle)
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabelle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabelle.horizontalHeader().setSectionsClickable(True)
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.tabelle.setAccessibleName(f"Rangliste {pruefung}")
        tab_verlaesst_tabelle(self.tabelle)
        self.inhalt.addWidget(self.tabelle)
        self.saetze_label = UmbruchLabel()
        self.inhalt.addWidget(self.saetze_label)

    def texte_setzen(self, bewertet: int, fehlen: list[str], saetze: list[str]) -> None:
        self.stand.setHidden(not bewertet)
        self.stand.setzen("Zwischenstand" if fehlen else "vollständig", "fehlt" if fehlen else "fertig")
        self.anzahl_label.setText(f"{bewertet} von {bewertet + len(fehlen)} bewertet")
        # UX-Test 02.10.2026, K2: „Vorname Nachname; …“, sonst ist unklar, wo ein Name endet.
        self.fehlt_label.setText("Fehlt noch: " + "; ".join(fehlen) if fehlen else "")
        self.fehlt_label.setHidden(not fehlen)
        self.saetze_label.setText("\n".join(saetze))
        self.saetze_label.setHidden(not saetze)

    def noetige_breiten(self) -> list[int]:
        """Breite, mit der jede Spalte alles ungekürzt zeigt; gemessen nur nach neuem Inhalt oder neuer Schrift."""
        stand = (self.inhalt_nr, self.tabelle.font().key())
        if self._breiten_stand != stand:
            kopf = self.tabelle.horizontalHeader()
            self._breiten = [max(self.tabelle.sizeHintForColumn(s), kopf.sectionSizeHint(s))
                             for s in range(len(SPALTEN))]
            self._breiten_stand = stand
        return self._breiten

    def masse_verwerfen(self) -> None:
        self._breiten_stand = None

    def wertnote_erste_zeile(self) -> int:
        """Breite der Wertnote ohne ihre zweite Zeile (dort steht der Grund, ganz im Hinweis der Zelle)."""
        schrift = QFont(self.tabelle.font())
        schrift.setWeight(QFont.DemiBold)
        texte = {self.tabelle.item(r, WERTNOTE).text() for r in range(self.tabelle.rowCount())}
        return max((QFontMetrics(schrift).horizontalAdvance(t) for t in texte), default=0) + 16

    def breiten_setzen(self, breiten: list[int]) -> None:
        for spalte, breite in enumerate(breiten):
            if self.tabelle.columnWidth(spalte) != breite:
                self.tabelle.setColumnWidth(spalte, breite)

    def hoehe_anpassen(self) -> None:
        """Zeilen mit zweiter Zeile (Grund, Stechen) höher, die Tabelle genau so hoch wie ihr Inhalt."""
        t = self.tabelle
        einfach, doppelt = (zeilenhoehe(t.font(), zweizeilig) for zweizeilig in (False, True))
        for row in range(t.rowCount()):
            zweizeilig = any(t.item(row, s).data(UNTERZEILE_ROLLE) for s in (PLATZ, PUNKTE, WERTNOTE))
            t.setRowHeight(row, doppelt if zweizeilig else einfach)
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + t.verticalHeader().length() + 2 * t.frameWidth())


class _Kartenbereich(RollFlaeche):
    """Rollbereich der Karten; meldet, wenn sich die nutzbare Breite ändert (Fenster, Rollbalken)."""

    def __init__(self, breite_geaendert: Callable[[], None]):
        super().__init__()
        self._breite_geaendert = breite_geaendert
        self._breite = -1
        self.setFrameShape(QFrame.NoFrame)
        self.setFocusPolicy(Qt.NoFocus)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Ohne Wunschhöhe: Der Rollbereich der Seite verlangte sonst bei großer Schrift mehr, als das Fenster hat,
        # und die Fußleiste rutschte hinaus.
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Ignored)
        self.setMinimumHeight(180)

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        if self.viewport().width() != self._breite:
            self._breite = self.viewport().width()
            self._breite_geaendert()


class AuswertungTab(QWidget):
    eigener_titel = True  # die Knöpfe stehen neben der Überschrift (desktop_seitenleiste._Seite)

    def __init__(self, conn, ablageort: _Ablageort | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        # Für den Druck-Button (Nutzerwunsch 23.09.) - dasselbe Objekt wie in den Ansichten
        # „Zeitplan“ und „Ausdrucke“, wenn HauptFenster eines übergibt (siehe _Ablageort).
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))
        self._fertig: list = []
        self._ausstehend: list[dict] = []
        self._startnummer_je_id: dict[str, int | None] = {}
        self._rufname_hund_je_id: dict[str, str] = {}
        self._unter_mindestpunkten: dict[str, list[str]] = {}
        self._pruefungen: list[str] = []
        self._karten: dict[str, PruefungsKarte] = {}  # Zugriff von außen über `karten`
        self._karten_gebaut = False
        self._auswahl_verworfen: int | None = None  # gewählter Start, solange die Karten verworfen sind
        self._gezeigter_stand: tuple | None = None  # Daten, die die Karten zeigen (aktualisieren)
        # Marco 10.11.2026 (UI-Abgleich): Klick auf die Spaltenüberschrift sortiert, in allen Karten zugleich;
        # ohne Klick bleibt die Reihenfolge nach Platz.
        self._sortspalte: int | None = None
        self._sortaufsteigend = True
        self._waehlt = False
        self._ergebnis_tab = None
        self._oeffnen: Callable[[str], bool] | None = None

        self._filter_aufbauen()
        self._knoepfe_aufbauen()
        zugaengliche_namen_setzen(self, {
            "filter_combo": "Filter nach Prüfung",
            "filter_name": "Suche nach Name, Hund oder Startnummer",
        })
        self._layout_aufbauen()
        zeilen_melder.geaendert.connect(self._zeilen_gewechselt)
        self.aktualisieren()

    def ergebnisse_verbinden(self, ergebnis_tab, oeffnen: Callable[[str], bool]) -> None:
        """Verbindet mit der Ansicht „Ergebnisse eintragen“ desselben Termins: Hinweis auf dort noch
        Ungespeichertes und der Sprung zu den offenen Starts (`oeffnen` = AnsichtenRahmen.oeffnen)."""
        self._ergebnis_tab = ergebnis_tab
        self._oeffnen = oeffnen
        self.eintragen_btn.show()

    # --- Aufbau ----------------------------------------------------------------------------------

    def _filter_aufbauen(self) -> None:
        # Marco 10.11.2026 (UI-Abgleich): Suche wie in „Teilnehmer“ und „Ergebnisse eintragen“; eine Zahl
        # findet genau diese Startnummer.
        self.filter_name = QLineEdit()
        self.filter_name.setPlaceholderText("Name, Hund oder Startnummer")
        self.filter_name.setClearButtonEnabled(True)
        self.filter_name.setMinimumWidth(160)
        self.filter_name.setMaximumWidth(420)
        self.filter_name.textChanged.connect(self._rendern)
        self.filter_combo = QComboBox()
        # Passt die Breite der Box an den längsten Eintrag an, statt Text abzuschneiden.
        self.filter_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.filter_combo.currentTextChanged.connect(self._rendern)
        self.gezeigt_label = QLabel()
        self.gezeigt_label.setObjectName("leise")
        self.alle_zeigen_btn = link_knopf("Alle zeigen")
        self.alle_zeigen_btn.clicked.connect(self._alle_zeigen)

    def _knoepfe_aufbauen(self) -> None:
        self.aktualisieren_btn = QPushButton("Auswertung neu berechnen")
        self.aktualisieren_btn.clicked.connect(self.aktualisieren)

        # Nutzerwunsch 23.09.: Rangliste direkt als PDF ausgeben. Übernimmt die gewählte Prüfung, bewusst NICHT
        # die Suche (Marcos Entscheidung); was gedruckt wird, steht auf dem Knopf.
        self.drucken_btn = WechselKnopf(self._druck_text(None), self._druck_text("Behältnisse LK 3"))
        self.drucken_btn.clicked.connect(self._rangliste_drucken)
        # S1 (Marco 03.10.2026): Sieger eines Stechens bei Gleichstand um Platz 1 festlegen.
        self.stechen_btn = QPushButton("Stechen-Sieger festlegen…")
        self.stechen_btn.setToolTip("Bei Punktgleichheit auf Platz 1 entscheidet ein Stechen – hier den Sieger eintragen.")
        self.stechen_btn.clicked.connect(self._stechen_sieger_festlegen)

        # Marco 10.11.2026 (UI-Abgleich): Bewertungsbogen der markierten Zeile und der
        # Ablageort wie in den Ansichten Teilnehmer und Ausdrucke.
        self.bewertungsbogen_btn = QPushButton("Bewertungsbogen (PDF)…")
        self.bewertungsbogen_btn.setToolTip("Bewertungsbogen für den Teilnehmer der markierten Zeile")
        self.bewertungsbogen_btn.setEnabled(False)
        self.bewertungsbogen_btn.clicked.connect(self._bewertungsbogen_exportieren)
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))

        self.speichern_btn = QPushButton("Jetzt speichern")
        self.speichern_btn.clicked.connect(self._ergebnisse_speichern)
        self.eintragen_btn = QPushButton("Eintragen")
        self.eintragen_btn.setToolTip("Öffnet „Ergebnisse eintragen“ mit den offenen Starts")
        self.eintragen_btn.clicked.connect(self._offene_eintragen)

    def _layout_aufbauen(self) -> None:
        self.mehr_btn = MehrKnopf([self.aktualisieren_btn, self.ablageort_btn], "Weitere Aktionen")
        self.kopf = AnsichtsKopf("Rangliste", "Wird automatisch berechnet, sobald Ergebnisse gespeichert sind",
                                 neben=(self.stechen_btn,), mehr=self.mehr_btn, haupt=self.drucken_btn)
        filter_zeile = QHBoxLayout()
        filter_zeile.setSpacing(8)
        filter_zeile.addWidget(self.filter_name, 1)
        filter_zeile.addWidget(self.filter_combo)
        filter_zeile.addWidget(self.gezeigt_label)
        filter_zeile.addWidget(self.alle_zeigen_btn)
        filter_zeile.addStretch()

        self.hinweis_ungespeichert = HinweisZeile("fehlt", knopf=self.speichern_btn)
        self.hinweis_offen = HinweisZeile("ruhig", knopf=self.eintragen_btn)
        self.eintragen_btn.hide()  # bis zu ergebnisse_verbinden

        self.leer_label = UmbruchLabel()
        self.karten_bereich = _Kartenbereich(self._masse_anpassen)
        self._karten_flaeche = QWidget()
        self._karten_spalte = QVBoxLayout(self._karten_flaeche)
        self._karten_spalte.setContentsMargins(0, 0, 0, 0)
        self._karten_spalte.setSpacing(8)
        self._karten_spalte.addWidget(self.leer_label)
        self._karten_spalte.addStretch()
        self.karten_bereich.setWidget(self._karten_flaeche)

        self.fuss = FussLeiste("Zeile anklicken, um den Bewertungsbogen dazu zu drucken.",
                               AktionsLeiste(self.bewertungsbogen_btn))
        self.status_label = self.fuss.status_label

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self.kopf)
        layout.addLayout(filter_zeile)
        layout.addWidget(self.hinweis_ungespeichert)
        layout.addWidget(self.hinweis_offen)
        layout.addWidget(self.karten_bereich, 1)
        layout.addWidget(self.fuss)

    @property
    def karten(self) -> dict[str, PruefungsKarte]:
        """Prüfung -> Karte, in der Reihenfolge der Anzeige."""
        self._karten_bauen()
        return self._karten

    def _karten_bauen(self) -> None:
        """Baut die Karten erst zum ersten Anzeigen (oder Zugriff): Ein Dutzend Tabellen machte sonst das Öffnen
        des Termins und jeden Designwechsel langsamer, auch wenn niemand die Rangliste ansieht."""
        if self._karten_gebaut:
            return
        self._karten_gebaut = True
        self._karten_angleichen()
        self._rendern()
        if self._auswahl_verworfen is not None:
            self._waehlt = True
            try:
                for karte in self._karten.values():
                    self._zeile_waehlen(karte, self._auswahl_verworfen)
            finally:
                self._waehlt = False
            self._auswahl_verworfen = None
            self._auswahl_zeigen()

    def vor_darstellungswechsel(self) -> None:
        """Verwirft die Karten der verborgenen Ansicht, bevor Qt für ein neues Design jedes Widget neu gestaltet
        (rund 20 ms je Karte). Das nächste Anzeigen baut sie neu, mit derselben gewählten Zeile."""
        if not self._karten_gebaut or self.isVisible():
            return
        self._auswahl_verworfen = self._teilnehmer_id_der_aktuellen_zeile()
        for karte in self._karten.values():
            karte.deleteLater()
            QCoreApplication.sendPostedEvents(karte, QEvent.DeferredDelete.value)  # sofort, nicht erst danach
        self._karten = {}
        self._karten_gebaut = False
        self._gezeigter_stand = None

    def _karten_angleichen(self) -> None:
        """Genau eine Karte je Prüfung, in dieser Reihenfolge; vorhandene bleiben (samt Tastaturfokus)."""
        pruefungen = self._pruefungen
        if pruefungen == list(self._karten):
            return
        vorhanden = self._karten
        for pruefung in set(vorhanden) - set(pruefungen):
            karte = vorhanden.pop(pruefung)
            self._karten_spalte.removeWidget(karte)
            karte.hide()
            karte.deleteLater()
        self._karten = {p: vorhanden.get(p) or self._neue_karte(p) for p in pruefungen}
        for stelle, karte in enumerate(self._karten.values(), start=1):  # 0 ist leer_label
            self._karten_spalte.insertWidget(stelle, karte)

    def _neue_karte(self, pruefung: str) -> PruefungsKarte:
        karte = PruefungsKarte(pruefung)
        tabelle = karte.tabelle
        tabelle.horizontalHeader().sectionClicked.connect(self._spalte_geklickt)
        tabelle.itemSelectionChanged.connect(lambda: self._auswahl_geaendert(karte))
        _kontextmenue_aus_knoepfen(
            tabelle, [self.bewertungsbogen_btn, None, self.stechen_btn, self.aktualisieren_btn],
            allgemein=(self.stechen_btn, self.aktualisieren_btn))
        return karte

    # --- Maße ------------------------------------------------------------------------------------

    def _masse_anpassen(self) -> None:
        """Gleiche Spaltenbreiten in allen Karten, damit die Zahlen untereinander stehen."""
        karten = [k for k in self._karten.values() if not k.tabelle.isHidden() and not k.isHidden()]
        if not karten:
            return
        rand = karten[0].inhalt.contentsMargins()
        breite = (self.karten_bereich.viewport().width() - rand.left() - rand.right()
                  - 2 * karten[0].frameWidth() - 2 * karten[0].tabelle.frameWidth())
        noetig = [max(werte) for werte in zip(*(k.noetige_breiten() for k in karten))]
        kopf = karten[0].tabelle.horizontalHeader()
        breiten = spaltenbreiten(noetig, [kopf.sectionSizeHint(s) for s in range(len(SPALTEN))], breite,
                                 max(k.wertnote_erste_zeile() for k in karten))
        for karte in karten:
            karte.breiten_setzen(breiten)
            karte.hoehe_anpassen()

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._karten_bauen()
        self._masse_anpassen()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() == QEvent.FontChange and self.isVisible():
            self._masse_anpassen()

    def _zeilen_gewechselt(self) -> None:
        """Einstellung „Zeilen“ geändert: neue Zeilenhöhen; die gewählte Zeile, sonst die oberste Karte im Ausschnitt,
        bleibt an ihrer Stelle."""
        if not self._karten_gebaut:
            return
        flaeche, balken = self._karten_flaeche, self.karten_bereich.verticalScrollBar()
        gewaehlt = self._gewaehlte_zeile()

        def lage(karte: PruefungsKarte, zeile: int) -> int:
            tabelle = karte.tabelle
            return tabelle.viewport().mapTo(flaeche, QPoint(0, tabelle.rowViewportPosition(zeile))).y()

        zeilen = [(k, r) for k in self._karten.values() if not k.isHidden() for r in range(k.tabelle.rowCount())]
        oben, unten = balken.value(), balken.value() + self.karten_bereich.viewport().height()
        if gewaehlt is not None and oben <= lage(*gewaehlt) < unten:
            anker = gewaehlt
        else:
            anker = next(((k, r) for k, r in zeilen if lage(k, r) >= oben), None)
        stelle = lage(*anker) - oben if anker is not None else 0
        for karte in self._karten.values():
            karte.hoehe_anpassen()
        if anker is not None and oben > 0:
            # Auch eine verborgene Ansicht gleich neu anordnen, sonst gilt noch die alte Länge des Rollbalkens.
            for bereich in (*self._karten.values(), flaeche):
                bereich.layout().activate()
            QCoreApplication.sendEvent(self.karten_bereich, QEvent(QEvent.LayoutRequest))
            for bereich in (flaeche, *self._karten.values()):  # mit den neuen Größen, von außen nach innen
                bereich.layout().invalidate()
                bereich.layout().activate()
            balken.setValue(lage(*anker) - stelle)

    def nach_darstellungswechsel(self) -> None:
        """Misst die Spalten neu, sobald alles gestaltet ist: Während des Wechsels haben manche
        Spaltenüberschriften noch die alte Schrift, und das gemerkte Maß bliebe falsch."""
        for karte in self._karten.values():
            karte.masse_verwerfen()
        self._masse_anpassen()

    # --- Sortieren und Auswahl -------------------------------------------------------------------

    def _spalte_geklickt(self, spalte: int) -> None:
        self._sortaufsteigend = not self._sortaufsteigend if self._sortspalte == spalte else True
        self._sortspalte = spalte
        for karte in self._karten.values():
            self._sortierung_anwenden(karte)

    def _sortierung_anwenden(self, karte: PruefungsKarte) -> None:
        if self._sortspalte is not None:
            karte.tabelle.sortItems(
                self._sortspalte, Qt.AscendingOrder if self._sortaufsteigend else Qt.DescendingOrder)
            karte.hoehe_anpassen()  # die Zeilenhöhe gehört zur Zeile, nicht zum Inhalt

    def _gewaehlte_zeile(self) -> tuple[PruefungsKarte, int] | None:
        """Karte und Zeile der Auswahl; über alle Karten gibt es höchstens eine."""
        for karte in self._karten.values():
            zeilen = karte.tabelle.selectionModel().selectedRows()
            if zeilen and not karte.isHidden():
                return karte, zeilen[0].row()
        return None

    def _teilnehmer_id_der_aktuellen_zeile(self) -> int | None:
        gewaehlt = self._gewaehlte_zeile()
        return None if gewaehlt is None else gewaehlt[0].tabelle.item(gewaehlt[1], NR).data(Qt.UserRole)

    def _auswahl_geaendert(self, karte: PruefungsKarte) -> None:
        if self._waehlt:
            return
        self._waehlt = True
        try:
            if karte.tabelle.selectionModel().hasSelection():
                for andere in self._karten.values():
                    if andere is not karte:
                        andere.tabelle.setCurrentCell(-1, -1)
                        andere.tabelle.clearSelection()
        finally:
            self._waehlt = False
        self._auswahl_zeigen()
        gewaehlt = self._gewaehlte_zeile()
        if gewaehlt is not None and not zuletzt_maus(self):  # mit den Pfeiltasten aus dem Ausschnitt gelaufen
            tabelle = gewaehlt[0].tabelle
            r = tabelle.visualItemRect(tabelle.item(gewaehlt[1], NR))
            oben = tabelle.viewport().mapTo(self._karten_flaeche, QPoint(0, r.top())).y()
            self.karten_bereich.ensureVisible(0, oben + r.height() // 2, 0, r.height())

    def _auswahl_zeigen(self) -> None:
        """Fußleiste und Knopf passend zur gewählten Zeile."""
        gewaehlt = self._gewaehlte_zeile()
        self.bewertungsbogen_btn.setEnabled(gewaehlt is not None)
        if gewaehlt is None:
            self.fuss.auswahl_setzen("")
            return
        tabelle, row = gewaehlt[0].tabelle, gewaehlt[1]
        nummer, hund = tabelle.item(row, NR).text(), tabelle.item(row, HUND).text()
        name = _vorname_nachname(tabelle.item(row, NAME).text())
        self.fuss.auswahl_setzen(
            (f"Nr. {nummer} · " if nummer else "") + name + (f" mit {hund}" if hund else "") + f" · {gewaehlt[0].pruefung}")

    def _bewertungsbogen_exportieren(self) -> None:
        teilnehmer_id = self._teilnehmer_id_der_aktuellen_zeile()
        if teilnehmer_id is not None:
            _bewertungsbogen_fuer_teilnehmer(self, self.conn, self._ablageort, self.status_label, teilnehmer_id)

    # --- Stechen ---------------------------------------------------------------------------------

    def _stechen_bezeichnung(self, t) -> str:
        """Name mit Hund und Start-Nr. (Teil 4 Nr. 2), z. B. „Max Muster mit Ali (Nr. 1)“."""
        text = _vorname_nachname(t.name)
        hund = self._rufname_hund_je_id.get(str(t.id))
        nummer = self._startnummer_je_id.get(str(t.id))
        if hund:
            text += f" mit {hund}"
        if nummer is not None:
            text += f" (Nr. {nummer})"
        return text

    def _stechen_sieger_festlegen(self) -> None:
        """S1: je Gleichstand um Platz 1 den Stechen-Sieger wählen (oder offen lassen)."""
        gruppen = stechen_gruppen(self._fertig, pruefung_sortierschluessel)
        if not gruppen:
            QMessageBox.information(self, "Kein Stechen", "Es gibt keinen Gleichstand um Platz 1.")
            return
        offen_text = "Stechen noch offen"
        # Desktop-Prüfung 14.10.2026 (Teil 4 Nr. 2): Einträge mit Hund und Start-Nr. (eine Person
        # mit zwei Hunden stand sonst zweimal gleich da), jeder Text eindeutig; ohne Sieger ist
        # „noch offen“ vorgewählt.
        eintraege, zuordnung = [], []
        aktuell = None
        for lk, gruppe in gruppen.items():
            for t in gruppe:
                if t.stechen == "gewonnen":
                    aktuell = len(eintraege)
                eintraege.append(f"{lk}: {self._stechen_bezeichnung(t)} ({t.gesamtpunkte} Punkte)")
                zuordnung.append((lk, int(t.id)))
            if aktuell is None:
                aktuell = len(eintraege)
            eintraege.append(f"{lk}: {offen_text}")
            zuordnung.append((lk, None))
        # QInputDialog liefert nur den Text - gleichlautende Einträge (gleicher Name und Hund,
        # ohne Start-Nr.) bekommen deshalb einen Zähler (Abschluss-QS 15.10.2026).
        eintraege = _eindeutige_texte(eintraege)
        auswahl, ok = QInputDialog.getItem(
            self, "Stechen-Sieger festlegen",
            "Wer hat das Stechen gewonnen? Er wird 1., die anderen Punktgleichen werden 2.",
            eintraege, aktuell, False,
        )
        if not ok:
            return
        lk, sieger = zuordnung[eintraege.index(auswahl)]
        try:
            setze_stechen_sieger(self.conn, sieger, [int(t.id) for t in gruppen[lk]])
        except TeilnehmerGeloescht:
            self.aktualisieren()
            self.fuss.melden("Stechen-Sieger nicht gespeichert: Ein Start wurde inzwischen gelöscht, die Liste ist "
                             "aktualisiert.")
            return
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()
        self.fuss.melden("Das Stechen ist wieder offen." if sieger is None else "Stechen-Sieger gespeichert.")

    # --- Drucken ---------------------------------------------------------------------------------

    @staticmethod
    def _druck_text(leistungsklasse: str | None) -> str:
        return f"{leistungsklasse or 'Alle'} drucken (PDF)…"

    def _gewaehlte_leistungsklasse(self) -> str | None:
        """Label der im Filter gewählten Prüfung, None bei „Alle Prüfungen“."""
        filter_wert = self.filter_combo.currentText()
        return None if filter_wert in (ALLE_PRUEFUNGEN, "") else filter_wert

    def _rangliste_drucken(self) -> None:
        leistungsklasse = self._gewaehlte_leistungsklasse()
        weiter = ergebnisliste_klaeren(self, self.conn, leistungsklasse)
        self.aktualisieren()  # vielleicht gerade gespeichert
        if not weiter:
            return
        praefix = "Ergebnisliste" if leistungsklasse is None else f"Ergebnisliste_{leistungsklasse.replace(' ', '_')}"
        _pdf_exportieren(self, self._ablageort, self.status_label, "Rangliste speichern",
                         _export_dateiname(self.conn, praefix),
                         lambda pfad: pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad, leistungsklasse),
                         "Rangliste gespeichert")

    def _drucken_beschriften(self, fertig: bool) -> None:
        """Der Knopf nennt, was gedruckt wird. Hervorgehoben ist er erst, wenn alle Ergebnisse da sind."""
        leistungsklasse = self._gewaehlte_leistungsklasse()
        self.drucken_btn.setText(self._druck_text(leistungsklasse))
        umfang = f"nur für {leistungsklasse}" if leistungsklasse else "für alle Prüfungen"
        self.drucken_btn.setToolTip(
            f"Dieselbe Ergebnisliste wie unter „Ausdrucke“ → „Ergebnisliste“, hier {umfang}. "
            "Die Suche ändert daran nichts.")
        als_hauptknopf(self.drucken_btn, fertig)

    # --- Laden und Anzeigen ----------------------------------------------------------------------

    def aktualisieren(self) -> None:
        """Berechnet die Auswertung aus der Datenbank neu und aktualisiert den Filter."""
        self._fertig, self._ausstehend = berechne_auswertung(self.conn)
        # Teilnehmerergebnis (shs_core) kennt keine Startnummer - für die Anzeige/den
        # Filter hier separat aus den Stammdaten nachschlagen.
        stammdaten = list_teilnehmer(self.conn)
        self._startnummer_je_id = {str(t["id"]): t["startnummer"] for t in stammdaten}
        self._rufname_hund_je_id = {str(t["id"]): t["rufname_hund"] for t in stammdaten}
        self._unter_mindestpunkten = self._disziplinen_unter_mindestpunkten(stammdaten)

        alle_labels = sortiere_pruefungen({t.leistungsklasse for t in self._fertig}
                                          | {leistungsklasse_label(t) for t in self._ausstehend})
        bisherige_auswahl = self.filter_combo.currentText()
        self.filter_combo.blockSignals(True)
        self.filter_combo.clear()
        self.filter_combo.addItem(ALLE_PRUEFUNGEN)
        self.filter_combo.addItems(alle_labels)
        index = self.filter_combo.findText(bisherige_auswahl)
        self.filter_combo.setCurrentIndex(index if index >= 0 else 0)
        self.filter_combo.blockSignals(False)

        self._pruefungen = list(alle_labels)
        if self._karten_gebaut:
            self._karten_angleichen()
        if self._gezeigter_stand is not None and self._gezeigter_stand == self._stand():
            self._hinweise_setzen()  # Ungespeichertes in „Ergebnisse eintragen“ kann sich trotzdem geändert haben
        else:
            self._rendern()

    def _stand(self) -> tuple:
        """Alles aus der Datenbank, was die Karten zeigen, dazu die Farbe der Wertnote (Designwechsel)."""
        return (self._fertig, self._ausstehend, self._startnummer_je_id, self._rufname_hund_je_id,
                self._unter_mindestpunkten, self._pruefungen, stechen_gilt_fuer_veranstaltung(self.conn),
                _farbe("fehler").name())

    def _disziplinen_unter_mindestpunkten(self, stammdaten: list[dict]) -> dict[str, list[str]]:
        """Dreikampf: Disziplinen, an denen das Bestehen gescheitert ist (je Teilnehmer-ID)."""
        durchgefallen = {str(t.id) for t in self._fertig
                         if not t.bestanden and t.wertnote.abkuerzung not in (DISQUALIFIZIERT_ABK, ABBRUCH_ABK)}
        dreikampf = [t["id"] for t in stammdaten if t["art"] == "DK" and str(t["id"]) in durchgefallen]
        if not dreikampf:
            return {}
        ergebnisse = ergebnisse_je_teilnehmer(self.conn)
        return {
            str(tid): [d for d in ALLE_DISZIPLINEN
                       if (disziplin_punkte(ergebnisse.get(tid, {}), d) or 0) < MINDESTPUNKTE_JE_DISZIPLIN]
            for tid in dreikampf
        }

    def _alle_zeigen(self) -> None:
        self.filter_name.clear()
        self.filter_combo.setCurrentIndex(0)
        self.filter_name.setFocus()

    def _passt(self, startnummer: int | None, *namen) -> bool:
        suche = self.filter_name.text().strip()
        if suche.isdigit():  # genau diese Startnummer, bei „1“ nicht auch 10 bis 19
            return str(startnummer or "") == suche
        return _name_passt(suche, *namen)

    def _rendern(self) -> None:
        """Zeigt die zwischengespeicherte Auswertung nach Suche und gewählter Prüfung an."""
        gewaehlte_id = self._teilnehmer_id_der_aktuellen_zeile()
        nur = self._gewaehlte_leistungsklasse()
        gefiltert = bool(self.filter_name.text().strip()) or nur is not None
        stechen = stechen_gruppen(self._fertig, pruefung_sortierschluessel)
        mit_stechen = stechen_gilt_fuer_veranstaltung(self.conn)
        saetze = self._saetze_je_pruefung(stechen, mit_stechen)
        fertig_je_lk: dict[str, list] = {p: [] for p in self._pruefungen}
        offen_je_lk: dict[str, list[dict]] = {p: [] for p in self._pruefungen}
        # nicht bestandene Teilnehmer (platzierung=None) stehen am Ende ihrer Prüfung, statt sie mit
        # Platz 1 zu verwechseln.
        for t in sorted(self._fertig, key=lambda t: (t.platzierung is None, t.platzierung or 0)):
            fertig_je_lk[t.leistungsklasse].append(t)
        for t in self._ausstehend:
            offen_je_lk[leistungsklasse_label(t)].append(t)

        gezeigt = 0
        self._waehlt = True
        try:
            for pruefung in self._pruefungen:
                offen = offen_je_lk[pruefung]
                treffer = [t for t in fertig_je_lk[pruefung]
                           if self._passt(self._startnummer_je_id.get(t.id), t.name, self._rufname_hund_je_id.get(t.id, ""))]
                anzahl = len(treffer) + sum(
                    self._passt(t["startnummer"], t["nachname"], t["vorname"], t["rufname_hund"]) for t in offen)
                sichtbar = anzahl > 0 and nur in (None, pruefung)
                gezeigt += anzahl if sichtbar else 0
                karte = self._karten.get(pruefung)
                if karte is None:  # Karten noch nicht gebaut (_karten_bauen)
                    continue
                karte.setHidden(not sichtbar)
                if not sichtbar:
                    karte.tabelle.setRowCount(0)
                    continue
                fertig = fertig_je_lk[pruefung]
                texte = saetze.get(pruefung, []) if treffer else []
                if fertig and not treffer:
                    texte = ["Zu dieser Suche gibt es hier noch kein Ergebnis."]
                karte.texte_setzen(len(fertig), [self._offener_start(t) for t in offen], texte)
                self._karte_fuellen(karte, treffer, len(offen))
                self._zeile_waehlen(karte, gewaehlte_id)
        finally:
            self._waehlt = False

        self.leer_label.setText("" if gezeigt else "Kein Treffer. Suche oder Prüfung ändern." if self._pruefungen
                                else "Noch keine Starts in diesem Termin.")
        self.leer_label.setHidden(gezeigt > 0)
        self.gezeigt_label.setText(f"{gezeigt} Start{'' if gezeigt == 1 else 's'} gezeigt")
        self.gezeigt_label.setHidden(not gefiltert)
        self.alle_zeigen_btn.setHidden(not gefiltert)
        self.stechen_btn.setEnabled(bool(stechen))
        # PO1 (PO_01012027.md): ab der neuen PO (Veranstaltung ab 01.01.2027) gibt es kein
        # Stechen mehr - der Knopf entfällt dann ganz.
        self.stechen_btn.setHidden(not mit_stechen)
        self._hinweise_setzen()
        self._auswahl_zeigen()
        self._masse_anpassen()
        self._gezeigter_stand = self._stand() if self._karten_gebaut else None

    def _offener_start(self, t: dict) -> str:
        nummer = f"Nr. {t['startnummer']}" if t["startnummer"] else "ohne Nr."
        return f"{t['vorname']} {t['nachname']} ({nummer})"

    def _hinweise_setzen(self) -> None:
        """Zeilen über den Karten: Ungespeichertes in „Ergebnisse eintragen“ und fehlende Ergebnisse."""
        ungespeichert = ungespeichert_text(self._ergebnis_tab)
        self.hinweis_ungespeichert.setzen(ungespeichert)
        offen = len(self._ausstehend)
        self.hinweis_offen.setzen(
            "" if not offen
            else f"Noch ohne vollständiges Ergebnis: {offen} Start{'' if offen == 1 else 's'}. "
                 "Wer fehlt, steht bei der jeweiligen Prüfung.")
        self._drucken_beschriften(bool(self._fertig) and not offen and not ungespeichert)

    def _ergebnisse_speichern(self) -> None:
        ergebnisse_speichern(self._ergebnis_tab)
        self.aktualisieren()

    def _offene_eintragen(self) -> None:
        if self._oeffnen("ergebnisse"):
            self._ergebnis_tab.nur_offene_zeigen()

    # --- Inhalt der Karten -----------------------------------------------------------------------

    def _karte_fuellen(self, karte: PruefungsKarte, ergebnisse: list, offen: int) -> None:
        tabelle = karte.tabelle
        tabelle.setHidden(not ergebnisse)
        tabelle.setRowCount(len(ergebnisse))
        for row, t in enumerate(ergebnisse):
            self._ergebniszeile_fuellen(tabelle, row, t, offen)
        karte.inhalt_nr += 1
        self._sortierung_anwenden(karte)

    @staticmethod
    def _zeile_waehlen(karte: PruefungsKarte, teilnehmer_id: int | None) -> None:
        """Nach dem Neufüllen bleibt derselbe Start gewählt, auch wenn er jetzt in einer anderen Zeile steht."""
        tabelle = karte.tabelle
        for row in range(tabelle.rowCount()):
            if teilnehmer_id is not None and tabelle.item(row, NR).data(Qt.UserRole) == teilnehmer_id:
                tabelle.setCurrentCell(row, NR)
                return
        tabelle.setCurrentCell(-1, -1)
        tabelle.clearSelection()

    def _ergebniszeile_fuellen(self, tabelle: QTableWidget, row: int, t, offen: int) -> None:
        """Eine Zeile der Rangliste (Platz, Punkte, Wertnote, Sortierwerte, Tooltip)."""
        # Disqualifiziert/Abbruch (Nutzerwunsch 21.09.): db.berechne_auswertung() gibt
        # solchen Teilnehmern eine Platzhalter-Wertnote mit abkuerzung=DISQUALIFIZIERT_ABK/
        # ABBRUCH_ABK (bei einem Abbruch mit Grund mit den Teilpunkten, R7) statt einer
        # Wertnote - keine Platzierung, zählt als Starter, eigener Text statt Wertnote.
        ist_disqualifiziert = t.wertnote.abkuerzung == DISQUALIFIZIERT_ABK
        ist_abbruch = t.wertnote.abkuerzung == ABBRUCH_ABK
        punkte_unten = note_unten = ""
        punkte_text = str(t.gesamtpunkte)
        if ist_disqualifiziert or ist_abbruch:
            status_text = DISQUALIFIZIERT_TEXT if ist_disqualifiziert else ABBRUCH_TEXT
            # R7 (Marco 01.11.2026): Abbruch mit Grund -> Eintrag laut PO und Teilpunkte. PO5
            # (Marco 15.12.2026): eine Disqualifikation mit Grund zeigt ebenfalls den Eintrag laut PO
            # (ohne Grund ist notentext „Disqualifiziert“). Der Grund steht in der zweiten Zeile.
            eintrag = (t.wertnote.notentext if t.wertnote.teilbewertung
                       or (ist_disqualifiziert and t.wertnote.notentext) else status_text)
            note, wegen, grund = eintrag.partition(" wegen ")
            note_unten = f"wegen {grund}" if wegen else ""
            # UX-Test 2026-12, B9e (Marco 16.12.2026): Teilpunkte eines Abbruchs gekennzeichnet, „177“ allein
            # sah wie ein vollständiges Ergebnis aus.
            if not t.wertnote.teilbewertung:
                punkte_text = "–"
            elif ist_abbruch:
                punkte_unten = "Teilbewertung"
        else:
            status_text = t.wertnote.abkuerzung
            note = f"{t.wertnote.notentext} ({t.wertnote.abkuerzung})"
            if not t.bestanden:  # mindestens eine Disziplin unter 70 Punkten, keine Platzierung
                disziplinen = self._unter_mindestpunkten.get(str(t.id))
                note_unten = (f"unter {MINDESTPUNKTE_JE_DISZIPLIN}" + (f": {', '.join(disziplinen)}" if disziplinen
                                                                      else " Punkten"))

        # S1 (03.10.2026): "(Stechen offen)" / "(nach Stechen)" über shs_core.platz_text.
        platz, _, stechen = (platz_text(t) or "–").partition(" (")
        suche_text = "–" if punkte_text == "–" else str(t.suchpunkte)
        nummer = self._startnummer_je_id.get(t.id)
        ohne_punkte = punkte_text == "–"
        werte = {
            PLATZ: (platz, stechen.rstrip(")"), t.platzierung if t.platzierung is not None else 10_000),
            NR: (str(nummer or ""), "", nummer or 0),
            NAME: (t.name, "", None),
            HUND: (self._rufname_hund_je_id.get(t.id) or "", "", None),
            PUNKTE: (punkte_text, punkte_unten, -1 if ohne_punkte else t.gesamtpunkte),
            SUCHE: (suche_text, "", -1 if ohne_punkte else t.suchpunkte),
            WERTNOTE: (note, note_unten, None),
        }
        fett = QFont()
        fett.setWeight(QFont.DemiBold)
        for spalte, (text, unten, sortwert) in werte.items():
            item = QTableWidgetItem(text) if sortwert is None else _NumerischSortierbaresItem(text, sortwert)
            zelle_ausstatten(item, unterzeile=unten)
            if spalte in (PLATZ, NAME, PUNKTE):
                item.setFont(fett)
            if spalte in (PUNKTE, SUCHE):
                item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            tabelle.setItem(row, spalte, item)
        tabelle.item(row, NR).setData(Qt.UserRole, int(t.id))  # für „Bewertungsbogen (PDF)…“ der Zeile
        if not t.bestanden:
            tabelle.item(row, WERTNOTE).setForeground(_farbe("fehler"))
        # UX-Test 02.10.2026, K9 (Marco 03.10.: Hinweiszeile + Tooltip): "von x" zählt nur Starter mit
        # vollständigem Ergebnis - "1. von 2" bei 5 Gemeldeten wirkte sonst wie ein Fehler.
        tabelle.item(row, PLATZ).setToolTip(
            ("" if t.platzierung is not None else f"{status_text} (von {t.von_startern} Startern)\n")
            + f"„von {t.von_startern}“ zählt nur Starter mit vollständigem Ergebnis in {t.leistungsklasse}"
            + (f" – {offen} noch offen." if offen else "."))

    def _suchpunkte_reihenfolge(self, gruppe: list) -> str:
        """PO1: „Anna A. (Suche 172) vor Ben B. (Suche 170)“ für eine Gruppe punktgleicher Teams
        (nach Platz sortiert); Teams auf demselben Platz stehen mit „und“ zusammen."""
        plaetze: dict[int | None, list] = {}
        for t in gruppe:
            plaetze.setdefault(t.platzierung, []).append(t)
        return " vor ".join(
            " und ".join(_vorname_nachname(t.name) for t in teams) + f" (Suche {teams[0].suchpunkte})"
            for teams in plaetze.values())

    @staticmethod
    def _geteilte_plaetze(ergebnisse: list) -> list[tuple[str, int, list]]:
        """PO1 (neue PO 15.3): (Leistungsklasse, Platz, Teams) für jeden Platz, den sich mehrere Bestandene
        ohne Stechen teilen (gleiche Punkte und gleiche Suchpunkte) - auf allen Plätzen wie in der
        Ergebnisliste-PDF (pdf_export._gleichstand_hinweise), nicht nur auf Platz 1 (Marco 16.12.2026)."""
        plaetze: dict[tuple[str, int], list] = {}
        for t in ergebnisse:
            if t.bestanden and t.platzierung is not None and t.stechen is None:
                plaetze.setdefault((t.leistungsklasse, t.platzierung), []).append(t)
        return [
            (lk, platz, teams)
            for (lk, platz), teams in sorted(plaetze.items(),
                                             key=lambda paar: (pruefung_sortierschluessel(paar[0][0]), paar[0][1]))
            if len(teams) > 1
        ]

    def _saetze_je_pruefung(self, stechen: dict[str, list], mit_stechen: bool) -> dict[str, list[str]]:
        """Erklärende Sätze unter der Rangfolge: Gleichstand bzw. Stechen, und worauf sich „von x“ bezieht."""
        saetze: dict[str, list[str]] = {p: [] for p in self._pruefungen}
        if mit_stechen:
            for lk, g in stechen.items():  # S1 (Marco 03.10.2026): Gleichstand um Platz 1 -> Stechen
                if all(t.stechen == "offen" for t in g):
                    saetze[lk].append(
                        f"Stechen nötig in {lk}: " + ", ".join(self._stechen_bezeichnung(t) for t in g)
                        + f" ({g[0].gesamtpunkte} Punkte) – danach „Stechen-Sieger festlegen…“.")
        else:
            # PO1 (neue PO 15.3, Marco 15.12.2026): bei gleicher Punktzahl entscheiden die Suchpunkte;
            # einen Platz teilen sich nur Teams, bei denen auch die gleich sind - genannt wird jeder
            # geteilte Platz, wie in der Ergebnisliste-PDF (R2 28.11.2026, Marco 16.12.2026).
            for lk, platz, g in self._geteilte_plaetze(self._fertig):
                saetze[lk].append(gleichstand_satz(platz, ", ".join(self._stechen_bezeichnung(t) for t in g),
                                                   g[0].gesamtpunkte, g[0].suchpunkte, lk))
            for lk, gruppen in suchpunkte_entschieden(self._fertig, pruefung_sortierschluessel).items():
                saetze[lk].append(f"Bei gleicher Punktzahl entschied die Suchleistung in {lk}: "
                                  + "; ".join(self._suchpunkte_reihenfolge(g) for g in gruppen) + ".")
        von_je_lk = {t.leistungsklasse: t.von_startern for t in self._fertig}
        offen_je_lk: dict[str, int] = {}
        for t in self._ausstehend:
            offen_je_lk[leistungsklasse_label(t)] = offen_je_lk.get(leistungsklasse_label(t), 0) + 1
        for lk, von in von_je_lk.items():
            if offen_je_lk.get(lk):
                saetze[lk].append(f"Hinweis {lk}: „von {von}“ zählt nur Starter mit vollständigem Ergebnis – "
                                  f"{offen_je_lk[lk]} noch offen.")
        return saetze
