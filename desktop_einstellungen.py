"""
Ansicht „Einstellungen“ (seit 23.12.2026 anstelle der Menüs „Ansicht“ und „Einstellungen“):
Schriftgröße, Zeilenhöhe, Design, Sicherheit und Dateien, Programmversion. Im Startdialog dieselbe Seite als Fenster
(EinstellungenDialog), damit alles auch ohne geöffneten Termin erreichbar ist.

Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from desktop_bausteine import (
    AnsichtsKopf,
    HakenZeile,
    Karte,
    UmbruchLabel,
    enter_loest_knopf_aus,
    trennlinie,
)
from desktop_darstellung import (
    _darstellung_anwenden,
    _design_speichern,
    _DESIGNS,
    _gespeicherte_schriftstufe_lesen,
    _gespeicherte_zeilen_lesen,
    _gespeichertes_design_lesen,
    _SCHRIFTSTUFEN,
    _schriftstufe_speichern,
    _ZEILENSTUFEN,
    zeilen_melder,
    zeilen_waehlen,
)
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen
from desktop_gemeinsam import (
    _ausfuehren,
    _ohne_nachfrage_lesen,
    _ohne_nachfrage_speichern,
    _sicherung_vor_loeschen_lesen,
    _sicherung_vor_loeschen_speichern,
    _wartecursor,
    symbole_auffrischen,
)
from desktop_programm import VERSION, VersionDialog
from desktop_rollen import RollFlaeche


def darstellung_neu_anwenden(ausloeser: QWidget) -> None:
    """Wendet Design und Schriftgröße nach einer Änderung auf alle offenen Fenster an (auch ein zweites
    Hauptfenster der Demo). Ein Fenster mit der Methode `darstellung_geaendert` färbt danach seine
    Tabellen neu (HauptFenster)."""
    # Lasttest 16.10.2026: Qt gestaltet dabei jedes Widget neu - bei 1000 Teilnehmern
    # rund 3 s (vor allem die Zellen der Ergebniserfassung), daher der Wartecursor.
    with _wartecursor():
        for fenster in QApplication.topLevelWidgets():
            vorbereiten = getattr(fenster, "vor_darstellungswechsel", None)
            if vorbereiten is not None:
                vorbereiten()
        _darstellung_anwenden(QApplication.instance())
        for fenster in QApplication.topLevelWidgets():
            if fenster is not ausloeser.window() and not fenster.isVisible():
                continue
            symbole_auffrischen(fenster)
            auffrischen = getattr(fenster, "darstellung_geaendert", None)
            if auffrischen is not None:
                auffrischen()


class _SchalterZeile(HakenZeile):
    """Schalter mit Erklärung. Anders als in der Checkliste heißt angehakt „an“, nicht „erledigt“: Der Text
    bleibt deshalb kräftig."""

    def stand_zeigen(self, *_an) -> None:
        self.haken.setAccessibleDescription(self._unterzeile)


class EinstellungenAnsicht(QWidget):
    """Alle Einstellungen des Programms. Jede Änderung wirkt sofort und wird gespeichert; der Stand wird
    bei jedem Anzeigen neu gelesen, weil es die Seite zweimal geben kann (Ansicht und Startdialog)."""

    eigener_titel = True  # siehe AnsichtsKopf

    #: „Dateien ohne Nachfrage…“ geändert - das Hauptfenster gleicht das Kästchen in „Ausdrucke“ an.
    ohne_nachfrage_geaendert = Signal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.kopf = AnsichtsKopf("Einstellungen", "Gelten für alle Termine und wirken sofort")
        self.design_knoepfe: dict[str, QRadioButton] = {}
        self.schrift_knoepfe: dict[str, QRadioButton] = {}
        schrift = self._auswahl("Schriftgröße", _SCHRIFTSTUFEN, self.schrift_knoepfe, self._schrift_gewaehlt)
        design = self._auswahl("Design", _DESIGNS, self.design_knoepfe, self._design_gewaehlt)
        self.zeilen_knoepfe: dict[str, QRadioButton] = {}
        zeilen = self._auswahl("Zeilen", _ZEILENSTUFEN, self.zeilen_knoepfe, self._zeilen_gewaehlt)
        zeilen.inhalt.insertWidget(zeilen.inhalt.count() - 1, UmbruchLabel(
            "„Kompakt“ zeigt in den Tabellen mehr Zeilen auf einmal, bei gleicher Schrift.", "leise"))
        aussehen = QHBoxLayout()
        aussehen.setSpacing(12)
        for karte in (schrift, zeilen, design):
            aussehen.addWidget(karte, 1)

        dateien = Karte("Sicherheit und Dateien")
        # Marco 12.11.2026: Wer weiß, was er tut, soll nicht bei jedem Löschen gebremst werden -
        # die Sicherung vor dem Löschen ist deshalb ein Schalter (Standard an).
        sicherung = _SchalterZeile(
            "Vor dem Löschen von Teilnehmern eine Sicherung anlegen",
            "Legt vor jedem Löschen eine Kopie des Termins im Ordner „Auto-Sicherung“ an "
            "(getrennt von den normalen Kopien, die letzten 5 je Termin).")
        self.sicherung_vor_loeschen_check = sicherung.haken
        # Marco 12.11.2026: dieselbe Einstellung wie das Kästchen in „Ausdrucke“, damit alle
        # Schalter an einem Ort zu finden sind; beide bleiben gleich.
        ohne_nachfrage = _SchalterZeile(
            "Dateien ohne Nachfrage im Ablageort speichern",
            "Gilt für alle Ansichten mit PDF-Export. Der Dateiname kommt aus dem Vorschlag; eine "
            "vorhandene Datei wird nie überschrieben, sondern bekommt „ (2)“ im Namen.")
        self.ohne_nachfrage_check = ohne_nachfrage.haken
        for schalter in (sicherung, ohne_nachfrage):
            dateien.inhalt.addWidget(trennlinie())
            dateien.inhalt.addWidget(schalter)

        # UX-Test 03.11.2026, X16, und 2026-11, T9: Der Weg zum Update wurde nicht gefunden.
        self.updates_btn = QPushButton("Nach Updates suchen…")
        self.updates_btn.clicked.connect(self._updates_suchen)
        self.version_btn = QPushButton("Version, Lizenzen und Diagnose…")
        self.version_btn.clicked.connect(self._version_anzeigen)
        programm = Karte("Programm")
        self.version_label = programm.zeile(f"Version {VERSION}", "", self.updates_btn).titel_label
        programm.zeile("Lizenzen und Fehlermeldungen", "", self.version_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.kopf)
        layout.addLayout(aussehen)
        layout.addWidget(dateien)
        layout.addWidget(programm)
        layout.addStretch(1)  # die Karten bleiben so hoch wie ihr Inhalt
        self.stand_auffrischen()
        zeilen_melder.geaendert.connect(self.stand_auffrischen)  # auch unter „Teilnehmer“ umschaltbar
        self.sicherung_vor_loeschen_check.toggled.connect(self._sicherung_vor_loeschen_geaendert)
        self.ohne_nachfrage_check.toggled.connect(self._ohne_nachfrage_geaendert)

    def _auswahl(self, titel: str, eintraege: dict, knoepfe: dict[str, QRadioButton], slot) -> Karte:
        """Karte mit genau einer wählbaren Möglichkeit. `clicked` statt `toggled`: Das Auffrischen des
        Stands löst so nichts aus. Der Schlüssel steht am Knopf, keine Lambdas mit `self` (sie hielten
        das Fenster am Leben)."""
        karte = Karte(titel)
        gruppe = QButtonGroup(self)
        for schluessel, daten in eintraege.items():
            knopf = QRadioButton(daten["anzeigename"])
            knopf.setProperty("schluessel", schluessel)
            knopf.setAccessibleDescription(titel)
            gruppe.addButton(knopf)
            karte.inhalt.addWidget(knopf)
            knoepfe[schluessel] = knopf
        gruppe.buttonClicked.connect(slot)
        karte.inhalt.addStretch(1)
        return karte

    def stand_auffrischen(self) -> None:
        """Zeigt die gespeicherten Werte (ohne etwas zu speichern)."""
        self.design_knoepfe[_gespeichertes_design_lesen()].setChecked(True)
        self.schrift_knoepfe[_gespeicherte_schriftstufe_lesen()].setChecked(True)
        self.zeilen_knoepfe[_gespeicherte_zeilen_lesen()].setChecked(True)
        for kaestchen, wert in ((self.sicherung_vor_loeschen_check, _sicherung_vor_loeschen_lesen()),
                                (self.ohne_nachfrage_check, _ohne_nachfrage_lesen())):
            kaestchen.blockSignals(True)
            kaestchen.setChecked(wert)
            kaestchen.blockSignals(False)

    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self.stand_auffrischen()

    def _design_gewaehlt(self, knopf: QRadioButton) -> None:
        _design_speichern(knopf.property("schluessel"))
        darstellung_neu_anwenden(self)

    def _schrift_gewaehlt(self, knopf: QRadioButton) -> None:
        _schriftstufe_speichern(knopf.property("schluessel"))
        darstellung_neu_anwenden(self)

    def _zeilen_gewaehlt(self, knopf: QRadioButton) -> None:
        zeilen_waehlen(knopf.property("schluessel"))

    def _sicherung_vor_loeschen_geaendert(self, an: bool) -> None:
        _sicherung_vor_loeschen_speichern(an)

    def _ohne_nachfrage_geaendert(self, an: bool) -> None:
        _ohne_nachfrage_speichern(an)
        self.ohne_nachfrage_geaendert.emit(an)

    def _version_anzeigen(self) -> None:
        _ausfuehren(VersionDialog(self))

    def _updates_suchen(self) -> None:
        _ausfuehren(VersionDialog(self, updates_sofort_suchen=True))


class EinstellungenDialog(QDialog):
    """Die Einstellungen als Fenster, für den Startdialog (noch kein Termin geöffnet)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Einstellungen")
        self.inhalt = EinstellungenAnsicht()
        self.inhalt.kopf.titel_label.hide()  # steht schon in der Titelleiste des Fensters
        self.inhalt.layout().setContentsMargins(0, 0, 8, 0)  # Abstand zur Bildlaufleiste
        bereich = RollFlaeche()
        bereich.setObjectName("ansichtBereich")
        bereich.setFocusPolicy(Qt.NoFocus)  # sonst ein Tab-Halt ohne sichtbaren Rahmen
        bereich.setFrameShape(QFrame.NoFrame)
        bereich.setWidget(self.inhalt)
        knoepfe = QDialogButtonBox(QDialogButtonBox.Close)
        knoepfe.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.addWidget(bereich, 1)
        layout.addWidget(knoepfe)
        # Dieses Fenster hat keinen Hauptknopf. Ohne den Aufruf macht Qt „Schließen“ dazu: fett gezeichnet, aber
        # mit der Breite der normalen Schrift - das „S“ und das „n“ waren angeschnitten.
        enter_loest_knopf_aus(self)
        _groesse_auf_bildschirm_begrenzen(self, 720, 640, self.inhalt)
        # Sonst läge der Fokus auf der ersten Möglichkeit statt auf der gewählten.
        self.inhalt.schrift_knoepfe[_gespeicherte_schriftstufe_lesen()].setFocus()
