"""
Anzeige „Vorgeschlagene Anzahl Behältnisse“ der Desktop-Oberfläche (Marco 23.12.2026): große Zahl je
Klasse, LK 3 als Spanne mit ihren drei Fällen, Aufschlüsselung zum Aufklappen und ganz unten klein die
Gesamtzahl. Teil der Ansicht „Richter & Behältnisse“ (desktop_bedarf.py), aber ohne Wissen über sie.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QGroupBox, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from db import (
    BEHAELTNIS_BEDARF_SPALTEN,
    BEHAELTNIS_KLASSEN_SATZ,
    BEHAELTNIS_RECHNUNG_SAETZE,
    BEHAELTNIS_RECHNUNG_TITEL,
    behaeltnis_bedarf_zeilentexte,
    behaeltnis_gesamt_text,
    behaeltnis_lk3_texte,
    berechne_behaeltnis_bedarf,
)
from desktop_bausteine import link_knopf
from desktop_gemeinsam import symbol_setzen


def _text(text: str = "") -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    return label


def _leeren(raster: QGridLayout) -> None:
    while raster.count():
        widget = raster.takeAt(0).widget()
        widget.hide()
        widget.deleteLater()


class BehaeltnisBedarfWidget(QWidget):
    """Zeigt das Ergebnis von db.berechne_behaeltnis_bedarf(); aktualisieren(conn) liest es neu."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.zahlen: dict[int, QLabel] = {}
        karten = QHBoxLayout()
        for stufe in (1, 2, 3):
            karte = QGroupBox(f"LK {stufe}")
            zahl = QLabel()
            zahl.setTextFormat(Qt.RichText)
            zahl.setAlignment(Qt.AlignCenter)
            QVBoxLayout(karte).addWidget(zahl)
            karten.addWidget(karte, 1)
            self.zahlen[stufe] = zahl

        # LK 3: nur mit Starts sichtbar.
        self.lk3_bereich = QWidget()
        self.lk3_titel = _text()
        self.lk3_hinweis = _text()
        self._faelle_raster = QGridLayout()
        self._faelle_raster.setColumnStretch(2, 1)  # Zahl dicht neben dem Text, Rest bleibt frei
        self._faelle_raster.setHorizontalSpacing(24)
        lk3 = QVBoxLayout(self.lk3_bereich)
        lk3.setContentsMargins(0, 6, 0, 0)
        lk3.addWidget(self.lk3_titel)
        lk3.addLayout(self._faelle_raster)
        lk3.addWidget(self.lk3_hinweis)

        self.rechnung_btn = link_knopf(BEHAELTNIS_RECHNUNG_TITEL)
        self.rechnung_btn.setCheckable(True)
        self.rechnung_btn.toggled.connect(self._rechnung_zeigen)
        self.rechnung_bereich = QWidget()
        self._rechnung_raster = QGridLayout()
        self._rechnung_raster.setColumnStretch(len(BEHAELTNIS_BEDARF_SPALTEN), 1)
        self._rechnung_raster.setHorizontalSpacing(12)  # mehr passt bei „Sehr groß“ nicht auf 1280 Pixel
        rechnung = QVBoxLayout(self.rechnung_bereich)
        rechnung.setContentsMargins(0, 0, 0, 0)
        rechnung.addLayout(self._rechnung_raster)
        for satz in BEHAELTNIS_RECHNUNG_SAETZE:
            rechnung.addWidget(_text(satz))

        self.gesamt_label = _text()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(karten)
        layout.addWidget(_text(BEHAELTNIS_KLASSEN_SATZ))
        layout.addWidget(self.lk3_bereich)
        layout.addWidget(self.rechnung_btn, 0, Qt.AlignLeft)
        layout.addWidget(self.rechnung_bereich)
        layout.addWidget(self.gesamt_label)
        self._rechnung_zeigen(False)

    def _rechnung_zeigen(self, offen: bool) -> None:
        self.rechnung_bereich.setVisible(offen)
        symbol_setzen(self.rechnung_btn, "chevron-down" if offen else "chevron-right")
        self.rechnung_btn.setAccessibleDescription("aufgeklappt" if offen else "zugeklappt")

    def aktualisieren(self, conn) -> None:
        """Rechnet aus der Datenbank neu (Teilnehmer, Prüfungsdatum) und zeigt das Ergebnis."""
        self.zeige(berechne_behaeltnis_bedarf(conn))

    def zeige(self, bedarf: dict) -> None:
        """Zeigt ein Ergebnis von db.behaeltnis_bedarf(). Große und kleine Schrift kommen aus dem Rich-Text: eine
        Schriftgröße aus einem Stylesheet überschreibt eine per setFont gesetzte, so folgt sie jeder
        Schriftstufe."""
        for klasse in bedarf["klassen"]:
            von, bis = klasse["von"], klasse["bis"]
            spanne = von != bis
            html = f'<font size="6">{von}</font>'
            if spanne:
                html += f' bis <font size="6">{bis}</font>'
            zahl = self.zahlen[klasse["stufe"]]
            zahl.setText(f"<b>{html}</b>")
            zahl.setAccessibleName(
                f"{klasse['bezeichnung']}: {f'{von} bis {bis}' if spanne else von} Behältnisse")

        texte = behaeltnis_lk3_texte(bedarf["neue_po"])
        faelle = [zeile for zeile in bedarf["zeilen"] if zeile["fall"]]
        self.lk3_bereich.setVisible(bool(faelle))
        self.lk3_titel.setText(f"<b>{texte['titel']}</b>")
        self.lk3_hinweis.setText(texte["hinweis"])
        _leeren(self._faelle_raster)
        for nr, zeile in enumerate(faelle):
            self._faelle_raster.addWidget(QLabel(zeile["fall"]), nr, 0)
            self._faelle_raster.addWidget(QLabel(f"<b>{zeile['gesamt']}</b>"), nr, 1, Qt.AlignRight)

        _leeren(self._rechnung_raster)
        for spalte, kopf in enumerate(BEHAELTNIS_BEDARF_SPALTEN):
            self._rechnung_raster.addWidget(
                QLabel(f"<b>{kopf}</b>"), 0, spalte, Qt.AlignRight if spalte else Qt.AlignLeft)
        for nr, zeile in enumerate(bedarf["zeilen"], start=1):
            for spalte, wert in enumerate(behaeltnis_bedarf_zeilentexte(zeile)):
                self._rechnung_raster.addWidget(
                    QLabel(wert), nr, spalte, Qt.AlignRight if spalte else Qt.AlignLeft)
        self.gesamt_label.setText(f"<small>{behaeltnis_gesamt_text(bedarf)}</small>")  # klein: Marco 23.12.2026

    def rechnung_texte(self) -> list[list[str]]:
        """Die angezeigte Aufschlüsselung zeilenweise, ohne Kopf (für Tests)."""
        raster = self._rechnung_raster
        spalten = len(BEHAELTNIS_BEDARF_SPALTEN)
        texte = [raster.itemAt(i).widget().text() for i in range(raster.count())]
        return [texte[i:i + spalten] for i in range(spalten, len(texte), spalten)]
