"""
Fenster „Aufbau der CSV-Datei“ (Marco 23.12.2026): alle Spalten der Teilnehmerliste mit Beschriftung,
Pflichtangabe und Erklärung. Sperrt das Programm nicht. Geöffnet aus „Meldungen einlesen“
(desktop_formular.py). Spalten, Texte und Pflicht kommen aus db_import.py, damit Fenster und Import
nie auseinanderlaufen.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from db_import import CSV_IMPORT_SPALTEN, CSV_SPALTEN_ERKLAERUNG, csv_pflicht
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen
from desktop_gemeinsam import tab_verlaesst_tabelle

#: Gültiges Beispiel (erfundene Namen), wird im Test wirklich eingelesen.
CSV_BEISPIEL = (
    "nachname;vorname;rufname_hund;art;stufe;disziplin\n"
    "Albers;Anna;Aika;DK;1;\n"
    "Ehlers;Emma;Enzo;ED;1;Trümmerfeld"
)


#: Angenommener Innenabstand einer Tabellenzelle je Seite, eher zu groß als zu klein.
_ZELLE_INNEN = 14


class CsvAufbauDialog(QDialog):
    """`vorlage_speichern(fenster)` speichert die leere Vorlage und zeigt seine Meldungen über `fenster`."""

    def __init__(self, vorlage_speichern: Callable[[QWidget], None], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Aufbau der CSV-Datei")
        self.setModal(False)

        einleitung = QLabel(
            "Die erste Zeile enthält die Spaltennamen, genau so geschrieben wie hier. Die Reihenfolge ist egal, "
            "weitere Spalten werden ignoriert. Getrennt wird mit Semikolon, Komma oder Tabulator. Beispiel:")
        einleitung.setWordWrap(True)
        beispiel = QLabel(CSV_BEISPIEL)
        beispiel.setTextFormat(Qt.PlainText)
        beispiel.setTextInteractionFlags(Qt.TextSelectableByMouse)
        beispiel.setIndent(12)

        self.tabelle = QTableWidget(0, 4)
        self.tabelle.setAccessibleName("Spalten der CSV-Datei")
        self.tabelle.setHorizontalHeaderLabels(["Nr.", "Spaltenname", "Feld im Programm", "Was steht darin?"])
        self.tabelle.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabelle.setSelectionMode(QTableWidget.NoSelection)
        tab_verlaesst_tabelle(self.tabelle)
        self.tabelle.verticalHeader().setVisible(False)
        self._tabelle_fuellen()
        kopf = self.tabelle.horizontalHeader()
        kopf.setSectionResizeMode(QHeaderView.ResizeToContents)
        kopf.setSectionResizeMode(3, QHeaderView.Stretch)
        # Verzögert: beim Wechsel der Schriftstufe kommt das Signal, bevor die neue Schrift überall gilt.
        self._hoehen_timer = QTimer(self)
        self._hoehen_timer.setSingleShot(True)
        self._hoehen_timer.timeout.connect(self._zeilenhoehen_anpassen)
        kopf.sectionResized.connect(lambda *_: self._hoehen_timer.start(0))

        self.kopieren_btn = QPushButton("Spaltennamen kopieren")
        self.kopieren_btn.setToolTip("Als Kopfzeile in eine leere Tabelle oder Textdatei einfügen")
        self.kopieren_btn.clicked.connect(self._kopieren)
        self.vorlage_btn = QPushButton("Leere CSV-Vorlage speichern…")
        self.vorlage_btn.clicked.connect(lambda: vorlage_speichern(self))
        schliessen_btn = QPushButton("Schließen")
        schliessen_btn.clicked.connect(self.close)
        self.status_label = QLabel("")
        for knopf in (self.kopieren_btn, self.vorlage_btn, schliessen_btn):
            knopf.setAutoDefault(False)  # nur nachschlagen: Enter löst nichts aus
        knoepfe = QHBoxLayout()
        knoepfe.addWidget(self.kopieren_btn)
        knoepfe.addWidget(self.vorlage_btn)
        knoepfe.addWidget(self.status_label, 1)
        knoepfe.addWidget(schliessen_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(einleitung)
        layout.addWidget(beispiel)
        layout.addWidget(self.tabelle, 1)
        layout.addLayout(knoepfe)
        _groesse_auf_bildschirm_begrenzen(self, 860, 640)
        schliessen_btn.setFocus()

    def _tabelle_fuellen(self) -> None:
        letzte_pflicht = max(i for i, spalte in enumerate(CSV_IMPORT_SPALTEN) if csv_pflicht(spalte))
        for nr, spalte in enumerate(CSV_IMPORT_SPALTEN):
            beschriftung, erklaerung = CSV_SPALTEN_ERKLAERUNG[spalte]
            was = ": ".join(teil for teil in (csv_pflicht(spalte), erklaerung) if teil)
            self._zeile(str(nr + 1), spalte, beschriftung, was)
            if nr == letzte_pflicht:
                self._zeile("Ab hier freiwillig")
                self.tabelle.setSpan(self.tabelle.rowCount() - 1, 0, 1, 4)

    def _zeile(self, *texte: str) -> None:
        zeile = self.tabelle.rowCount()
        self.tabelle.insertRow(zeile)
        for spalte, text in enumerate(texte):
            self.tabelle.setItem(zeile, spalte, QTableWidgetItem(text))

    def _zeilenhoehen_anpassen(self) -> None:
        """Zeilenhöhe nach der Breite der umbrochenen letzten Spalte. Selbst gerechnet, weil
        resizeRowsToContents() den Innenabstand der Zellen aus dem Stylesheet nicht abzieht und bei
        großer Schrift die letzte Textzeile abschneidet."""
        self.tabelle.resizeRowsToContents()
        breite = max(40, self.tabelle.columnWidth(3) - 2 * _ZELLE_INNEN)
        metrik = self.tabelle.fontMetrics()
        for zeile in range(self.tabelle.rowCount()):
            item = self.tabelle.item(zeile, 3)
            if item is not None and item.text():
                hoehe = metrik.boundingRect(0, 0, breite, 10_000, int(Qt.TextWordWrap), item.text()).height()
                self.tabelle.setRowHeight(zeile, max(self.tabelle.rowHeight(zeile), hoehe + _ZELLE_INNEN))

    def _kopieren(self) -> None:
        QApplication.clipboard().setText(";".join(CSV_IMPORT_SPALTEN))
        self.status_label.setText("Spaltennamen kopiert.")
