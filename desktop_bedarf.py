"""
Ansicht „Richter & Behältnisse“ der Desktop-Oberfläche: Starts je Leistungsklasse, nötige Richter und
Anzahl Behältnisse (aus desktop_auswertung.py ausgelagert, Dezember 2026).

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

from PySide6.QtCore import QCoreApplication, QEvent, Qt, QTimer
from PySide6.QtWidgets import (
    QHeaderView,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import pdf_export
from db import (
    BEHAELTNIS_BEDARF_TITEL,
    LR_EINHEITEN_PRO_RICHTER,
    berechne_teilnehmer_lk_uebersicht,
    mindestzahl_hinweis,
    termine_ordner,
)
from desktop_bausteine import (
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    Kachel,
    Karte,
    MehrKnopf,
    RollBereich,
    SpaltenReihe,
    tabelle_einrichten,
)
from desktop_behaeltnisse import BehaeltnisBedarfWidget
from desktop_gemeinsam import (
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _export_dateiname,
    _pdf_exportieren,
    tab_verlaesst_tabelle,
    zugaengliche_namen_setzen,
)


class TeilnehmerUebersichtTab(QWidget):
    """Zeigt die Starts je Art/Leistungsklasse inkl. der ED-Disziplin-Aufschlüsselung
    sowie die daraus abgeleitete Mindestzahl nötiger Richter - entspricht der Sicht
    "Übersicht Teilnehmer" aus der ursprünglichen Excel-Vorlage (siehe Grobkonzept.md), hier
    mit "SH-R" durch den in diesem Programm sonst verwendeten Begriff "Richter"
    ersetzt. Datenquelle ist db.berechne_teilnehmer_lk_uebersicht() - wie bei AuswertungTab
    kein Zwischenspeicher, baut sich bei jedem Tabwechsel neu aus der DB auf. Daneben
    die vorgeschlagene Anzahl Behältnisse (desktop_behaeltnisse.BehaeltnisBedarfWidget). Kopf
    und Fußleiste bleiben stehen, der Rest liegt in einem Rollbereich."""

    eigener_titel = True  # siehe AnsichtsKopf

    _ZEILEN = [
        ("ed", 1, "ED LK 1"),
        ("ed", 2, "ED LK 2"),
        ("ed", 3, "ED LK 3"),
        ("dk", 1, "DK LK 1"),
        ("dk", 2, "DK LK 2"),
        ("dk", 3, "DK LK 3"),
    ]

    def __init__(self, conn, parent=None, ablageort: _Ablageort | None = None):
        super().__init__(parent)
        self.conn = conn
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))

        # Marco 10.11.2026 (UI-Abgleich): den Richter-Bedarf gab es als PDF nur unter
        # „Ausdrucke“ - deshalb auch hier.
        self.richterbedarf_btn = QPushButton("Richter-Bedarf (PDF)…")
        self.richterbedarf_btn.setToolTip("Dieselbe Übersicht als PDF (auch unter „Ausdrucke“)")
        self.richterbedarf_btn.clicked.connect(self._richterbedarf_exportieren)
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))
        self.kopf = AnsichtsKopf("Richter & Behältnisse", "Was ihr für die gemeldeten Starts braucht",
                                 mehr=MehrKnopf([self.ablageort_btn]), haupt=self.richterbedarf_btn)

        self.richter_kachel = Kachel(klickbar=False)
        self.starts_kachel = Kachel(klickbar=False)
        self.suchen_kachel = Kachel(klickbar=False)

        self._tabelle_aufbauen()
        self.behaeltnisse = BehaeltnisBedarfWidget()
        self.behaeltnisse.rechnung_btn.toggled.connect(self._sofort_ordnen)
        behaeltnis_karte = Karte(BEHAELTNIS_BEDARF_TITEL)
        behaeltnis_karte.inhalt.addWidget(self.behaeltnisse)
        behaeltnis_karte.inhalt.addStretch()
        self.mindestzahl_hinweis = HinweisZeile("ruhig")  # R18: Prüfungen mit weniger als 8 Starts
        starts_karte = Karte("Starts je Prüfung")
        starts_karte.inhalt.addWidget(self.tabelle)
        starts_karte.inhalt.addWidget(self.mindestzahl_hinweis)
        starts_karte.inhalt.addStretch()

        self.fuss = FussLeiste("Die Zahlen folgen den Meldungen unter „Teilnehmer“ und dem Prüfungsdatum.")
        self.status_label = self.fuss.status_label

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.kopf)
        layout.addWidget(RollBereich(
            SpaltenReihe(self.richter_kachel, self.starts_kachel, self.suchen_kachel, zeichen=18),
            SpaltenReihe(behaeltnis_karte, starts_karte)), 1)
        layout.addWidget(self.fuss)

        self.aktualisieren()

    def _tabelle_aufbauen(self) -> None:
        self.tabelle = QTableWidget(len(self._ZEILEN), 6)
        # Zweizeilig, damit die Tabelle neben die Karte mit den Behältnissen passt.
        self.tabelle.setHorizontalHeaderLabels(
            ["Prüfung", "Starts", "Trümmer-\nfeld", "Flächen-\nsuche", "Behältnis-\nstrecke", "Suchen"])
        tabelle_einrichten(self.tabelle)
        tab_verlaesst_tabelle(self.tabelle)
        kopf = self.tabelle.horizontalHeader()
        kopf.setStretchLastSection(False)
        kopf.setSectionResizeMode(QHeaderView.Stretch)
        for spalte in range(1, self.tabelle.columnCount()):
            self.tabelle.horizontalHeaderItem(spalte).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        # Im Rollbereich zeigt die Tabelle immer alle sechs Zeilen, gerollt wird nur außen.
        self.tabelle.setSizeAdjustPolicy(QTableWidget.AdjustToContents)
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabelle.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabelle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        zugaengliche_namen_setzen(self, {"tabelle": "Starts je Art und Leistungsklasse"})

    def _mindestbreite_setzen(self) -> None:
        """Die Spalten sind gleich breit, die breiteste gibt das Maß vor: So wird kein Kopf abgeschnitten."""
        kopf = self.tabelle.horizontalHeader()
        breiteste = max(max(kopf.sectionSizeHint(s), self.tabelle.sizeHintForColumn(s)) for s in range(kopf.count()))
        self.tabelle.setMinimumWidth(breiteste * kopf.count() + 4)

    def changeEvent(self, event) -> None:  # type: ignore[override]
        # Nach einem Wechsel der Schriftgröße erst messen, wenn die neue Schrift angekommen ist.
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            QTimer.singleShot(0, self, self._mindestbreite_setzen)
        super().changeEvent(event)

    @staticmethod
    def _sofort_ordnen() -> None:
        """Auf- und Zuklappen stellt die Karten um, das meldet Qt Ebene für Ebene weiter. Ohne diese Runden sieht
        man sie nach dem Zuklappen kurz in der alten Höhe."""
        for _ in range(6):
            QCoreApplication.sendPostedEvents(None, QEvent.LayoutRequest.value)

    def _richterbedarf_exportieren(self) -> None:
        _pdf_exportieren(
            self, self._ablageort, self.status_label, "Richter-Bedarf speichern",
            _export_dateiname(self.conn, "Richter_Bedarf"),
            lambda pfad: pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad),
            "Richter-Bedarf gespeichert")

    def aktualisieren(self) -> None:
        """Berechnet die Übersicht aus der Datenbank neu und aktualisiert Kacheln, Tabelle und Behältnisse."""
        daten = berechne_teilnehmer_lk_uebersicht(self.conn)

        for row, (art, lk, bezeichnung) in enumerate(self._ZEILEN):
            lk_daten = daten[art][lk]
            je_disziplin = [str(lk_daten[d]) if art == "ed" else "–"
                            for d in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke")]
            werte = [bezeichnung, str(lk_daten["summe"]), *je_disziplin, str(lk_daten["abteilungen"])]
            for col, wert in enumerate(werte):
                item = QTableWidgetItem(wert)
                item.setTextAlignment((Qt.AlignRight if col else Qt.AlignLeft) | Qt.AlignVCenter)
                self.tabelle.setItem(row, col, item)
        self._mindestbreite_setzen()

        # UX-Test 2026-12, B6 (Marco 16.12.2026): die Zahl ist eine Untergrenze, keine Vorgabe,
        # und der R18-Hinweis kein Verbot - beides stand missverständlich da. Den Hinweis liefert
        # mindestzahl_hinweis, gemeinsam mit dem Richter-Bedarf-PDF.
        self.richter_kachel.setzen(str(daten["leistungsrichter_benoetigt"]), "Richter mindestens nötig")
        self.starts_kachel.setzen(str(daten["teilnehmer_gesamt"]), "Starts")
        self.suchen_kachel.setzen(str(daten["abteilungen_gesamt"]),
                                  f"einzelne Suchen (höchstens {LR_EINHEITEN_PRO_RICHTER} je Richter)")
        self.mindestzahl_hinweis.setzen(mindestzahl_hinweis(daten) or "")

        self.behaeltnisse.aktualisieren(self.conn)
