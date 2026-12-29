"""
Dialoge für Zeitplan und Ausdrucke: Prüfungsblock, Pause, automatisch verteilen, Bewertungsbogen- und Etiketten-Auswahl.

Aus desktop_dialoge.py ausgelagert (11.11.2026), Code unverändert; desktop_dialoge.py bleibt als
Fassade. Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations
import datetime
import sqlite3
from collections.abc import Callable
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSpinBox,
    QVBoxLayout,
)
from db import (
    ALLE_DISZIPLINEN,
)
from desktop_bausteine import UmbruchLabel, enter_loest_knopf_aus
from desktop_gemeinsam import kurzer_hinweis

#: Einzelheiten zur Uhrzeit einer Pause, hinter dem Hilfe-Symbol (UX-Test 12/2026: als Absatz ein Schachtelsatz).
_PAUSE_GENAU = (
    "Mit „genau“ wird eine laufende Prüfung für die Pause unterbrochen, aber nur zwischen zwei Teams. Danach geht sie "
    "weiter. Begänne sie erst weniger als 15 Minuten vorher, kommt sie ganz nach der Pause. Blieben nach der Pause "
    "weniger als 15 Minuten übrig, kommt die Pause danach. ")
_PAUSE_LOSE = "Ohne „genau“ wird keine Prüfung unterbrochen, die Pause beginnt nach der laufenden."


class _PausenVorschau(UmbruchLabel):
    """Sagt vor dem Einfügen, wann die Pause bei jedem Richter beginnt (UX-Test 12/2026). `text_holen` liefert den
    Text zu den jetzigen Eingaben, "" = nichts zu zeigen; gerechnet wird kurz nach der letzten Änderung."""

    def __init__(self, text_holen: Callable[[], str]):
        super().__init__()
        self._text_holen = text_holen
        self._warten = QTimer(self, singleShot=True, interval=300)
        self._warten.timeout.connect(self.zeigen)
        self.hide()

    def anfordern(self, *_args) -> None:
        self._warten.start()

    def ankuendigen(self, zeilen: int) -> None:
        """Rechnet erst, wenn das Fenster steht, und hält so viele Zeilen frei, damit die Knöpfe nicht springen."""
        self.setText("Die Pausenzeiten werden berechnet …" + "\n" * zeilen)
        self.show()
        self.anfordern()

    def abbrechen(self) -> None:
        self._warten.stop()

    def zeigen(self) -> None:
        try:
            text = self._text_holen()
        except sqlite3.Error:
            text = ""  # nur die Vorschau fehlt; das Einfügen danach meldet den Fehler
        self.setText(text)
        self.setHidden(not text)
        fenster = self.window()
        if fenster.isVisible():  # wächst mit, wird aber nicht wieder kleiner: Die Knöpfe sollen nicht hin- und herspringen
            breite = fenster.width()
            fenster.resize(breite, max(fenster.height(), fenster.layout().totalHeightForWidth(breite)))


def _uhrzeit_oder_leer(feld: QLineEdit) -> str:
    try:
        return uhrzeit_lesen(feld.text())
    except ValueError:
        return ""  # noch beim Tippen


def uhrzeit_lesen(text: str) -> str:
    """„8:30“, „08:30“ oder „8.30“ (UX-Test 12/2026) als „HH:MM“; ValueError, wenn es keine Uhrzeit ist."""
    return datetime.datetime.strptime(text.strip().replace(".", ":"), "%H:%M").strftime("%H:%M")


class _UhrzeitFeld(QLineEdit):
    """Schmales Feld für „HH:MM“, in jeder Schriftgröße breit genug (feste 70 px schnitten „12:00“ bei „Sehr groß“
    ab)."""

    def __init__(self, text: str):
        super().__init__(text)
        self.setPlaceholderText("HH:MM")
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(max(70, self.fontMetrics().horizontalAdvance("00:00") + 32), super().sizeHint().height())

    minimumSizeHint = sizeHint  # noqa: N815


class PruefungsblockDialog(QDialog):
    """Formular zum Hinzufügen eines Prüfungsblocks in einer Richter-Spur des
    Zeitplans. Anders als bei der Teilnehmererfassung ist die Disziplin hier auch bei DK
    Pflicht: ein Dreikampf-Teilnehmer durchläuft die drei Disziplinen nacheinander, im
    Zeitplan also als drei getrennte Blöcke (ggf. auf unterschiedliche Richter/Zeiten
    verteilt) - die Disziplin am Block sagt, welche der drei das jeweils ist."""

    def __init__(self, parent=None, standard_dauer_minuten: int = 10, vorgabe: tuple | None = None,
                 geplant: dict[tuple, str] | None = None):
        """`vorgabe`: vorgewählte Prüfung (Art, Leistungsklasse, Disziplin); `geplant`: bei welchen Richtern eine
        Prüfung schon steht."""
        super().__init__(parent)
        self.setWindowTitle("Prüfungsblock hinzufügen")
        self._geplant = geplant or {}

        self.art = QComboBox()
        self.art.addItems(["ED", "DK"])

        self.stufe = QComboBox()
        self.stufe.addItems(["1", "2", "3"])

        self.disziplin = QComboBox()
        self.disziplin.addItems(ALLE_DISZIPLINEN)

        self.stand = UmbruchLabel("")  # ob die gewählte Prüfung schon im Plan steht
        for feld, wert in zip((self.art, self.stufe, self.disziplin), vorgabe or ()):
            feld.setCurrentText(str(wert))
        for feld in (self.art, self.stufe, self.disziplin):
            feld.currentTextChanged.connect(self._stand_zeigen)

        self.dauer_minuten = QSpinBox()
        self.dauer_minuten.setRange(1, 240)
        self.dauer_minuten.setValue(standard_dauer_minuten)
        self.dauer_minuten.setSuffix(" Min.")

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow("Art*", self.art)
        form.addRow("Leistungsklasse*", self.stufe)
        form.addRow("Disziplin*", self.disziplin)
        form.addRow("Dauer je Teilnehmer*", self.dauer_minuten)

        hinweis = UmbruchLabel(
            "Der Block umfasst alle Teilnehmer dieser Prüfung, beim Dreikampf (DK) alle der Leistungsklasse. "
            "Kommen später Meldungen dazu, rücken sie von selbst nach.", name="leise")

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.stand)
        layout.addWidget(hinweis)
        layout.addWidget(buttons)
        enter_loest_knopf_aus(self)
        self._stand_zeigen()

    def _stand_zeigen(self) -> None:
        bei = self._geplant.get((self.art.currentText(), int(self.stufe.currentText()), self.disziplin.currentText()))
        self.stand.setText(f"Diese Prüfung steht schon bei {bei}." if bei else "Diese Prüfung ist noch nicht eingeplant.")

    def werte(self) -> dict:
        return {
            "art": self.art.currentText(),
            "stufe": int(self.stufe.currentText()),
            "disziplin": self.disziplin.currentText(),
            "dauer_minuten": self.dauer_minuten.value(),
        }


class PauseDialog(QDialog):
    """Formular zum Hinzufügen/Bearbeiten einer Pause in einer Richter-Spur. `fest_um`: Uhrzeit einer festen Pause,
    die sich beim Bearbeiten ändern oder lösen lässt (Marco 24.12.2026). `beginn`: jetziger Beginn einer Pause ohne
    feste Uhrzeit; sie lässt sich hier festlegen (UX-Test 12/2026). `vorschau` (Uhrzeit, genau) sagt für „Bei allen
    Richtern“, wann die Pause bei wem begänne."""

    def __init__(self, parent=None, dauer_minuten: int = 15, bezeichnung: str = "", neu: bool = False,
                 fest_um: str | None = None, beginn: str | None = None,
                 vorschau: Callable[[str, bool], str] | None = None):
        super().__init__(parent)
        self.setWindowTitle("Pause")

        self.dauer_minuten = QSpinBox()
        self.dauer_minuten.setRange(1, 480)
        self.dauer_minuten.setValue(dauer_minuten)
        self.dauer_minuten.setSuffix(" Min.")

        self.bezeichnung = QLineEdit(bezeichnung)
        self.bezeichnung.setPlaceholderText("z.B. Mittagspause (optional, Standard: „Pause“)")

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        form.addRow("Dauer*", self.dauer_minuten)
        form.addRow("Bezeichnung", self.bezeichnung)

        # UX-Test 02.10.2026, U9: beim Hinzufügen wahlweise dieselbe Pause bei allen
        # Richtern zu einer Uhrzeit (z. B. Mittagspause); sonst nach der markierten Zeile.
        # Beim Bearbeiten gibt es „bei allen Richtern“ nicht (OFFEN.md B4, 19.10.2026).
        self.fuer_alle: QCheckBox | None = None
        self.uhrzeit: QLineEdit | None = None
        self.genau: QCheckBox | None = None
        self.vorschau: _PausenVorschau | None = None
        hinweis = None
        if fest_um is not None or beginn is not None:
            self.uhrzeit = _UhrzeitFeld(fest_um or beginn)
            self.uhrzeit.setAccessibleName("Beginn der Pause (Uhrzeit HH:MM)")
            self.genau = QCheckBox("genau beginnen um")
            self.genau.setChecked(fest_um is not None)
            self.uhrzeit.setEnabled(self.genau.isChecked())
            self.genau.toggled.connect(self.uhrzeit.setEnabled)
            zeile = QHBoxLayout()
            zeile.addWidget(self.genau)
            zeile.addWidget(self.uhrzeit)
            zeile.addWidget(QLabel("Uhr (sonst direkt nach dem Block davor)"))
            zeile.addStretch()
            form.addRow(zeile)
            hinweis = kurzer_hinweis(
                "Gilt nur für diesen Richter. Mit „genau“ unterbricht die Pause eine laufende Prüfung zwischen zwei Teams.",
                "Mit einer neuen Uhrzeit wandert die Pause an die passende Stelle im Plan. " + _PAUSE_GENAU + _PAUSE_LOSE)
        if neu:
            self.fuer_alle = QCheckBox("Bei allen Richtern einfügen, um")
            self.uhrzeit = _UhrzeitFeld("12:00")
            self.uhrzeit.setAccessibleName("Beginn der Pause bei allen Richtern (Uhrzeit HH:MM)")
            self.uhrzeit.setEnabled(False)
            self.fuer_alle.toggled.connect(self.uhrzeit.setEnabled)
            alle_zeile = QHBoxLayout()
            alle_zeile.addWidget(self.fuer_alle)
            alle_zeile.addWidget(self.uhrzeit)
            alle_zeile.addWidget(QLabel("Uhr"))
            alle_zeile.addStretch()
            form.addRow(alle_zeile)
            # R-B20 (Marco 05.11.2026): Pause genau zur Uhrzeit, mit Lücke davor.
            self.genau = QCheckBox("genau um diese Uhrzeit beginnen")
            self.genau.setEnabled(False)
            self.fuer_alle.toggled.connect(self.genau.setEnabled)
            self._genau_gewaehlt = False  # selbst an- oder abgehakt: Die Vorgabe ändert es nicht mehr
            self.genau.clicked.connect(self._genau_merken)
            self.fuer_alle.toggled.connect(self._genau_vorbelegen)
            self.bezeichnung.textChanged.connect(self._genau_vorbelegen)
            form.addRow(self.genau)
            hinweis = kurzer_hinweis(
                "Ohne Haken kommt die Pause nach der markierten Zeile. Mit Haken bekommt sie jeder, der dann noch prüft.",
                "Ist keine Zeile markiert, kommt die Pause ans Ende. Bei allen Richtern: Wer vorher fertig ist, bekommt "
                "keine Pause. " + _PAUSE_GENAU + _PAUSE_LOSE)
            if vorschau is not None:
                self.vorschau = _PausenVorschau(lambda: vorschau(uhrzeit, self.genau.isChecked()) if (
                    self.fuer_alle.isChecked() and (uhrzeit := _uhrzeit_oder_leer(self.uhrzeit))) else "")
                for signal in (self.fuer_alle.toggled, self.genau.toggled, self.uhrzeit.textChanged):
                    signal.connect(self.vorschau.anfordern)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._pruefen_und_akzeptieren)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        if hinweis is not None:
            layout.addWidget(hinweis)  # nicht im Formular: dort schnitt Qt die letzten Zeilen ab
        if self.vorschau is not None:
            layout.addWidget(self.vorschau)
        layout.addStretch()
        layout.addWidget(buttons)
        enter_loest_knopf_aus(self)

    def _genau_merken(self) -> None:
        self._genau_gewaehlt = True

    def _genau_vorbelegen(self, *_args) -> None:
        """Eine Mittagspause bei allen Richtern beginnt ohne eigene Wahl genau zur Uhrzeit (Marco 25.12.2026)."""
        if not self._genau_gewaehlt:
            self.genau.setChecked(self.fuer_alle.isChecked()
                                  and self.bezeichnung.text().strip().casefold() == "mittagspause")

    def _pruefen_und_akzeptieren(self) -> None:
        if self.uhrzeit is not None and self.uhrzeit.isEnabled():
            try:
                self.uhrzeit.setText(uhrzeit_lesen(self.uhrzeit.text()))
            except ValueError:
                QMessageBox.warning(self, "Ungültige Uhrzeit", "Bitte die Uhrzeit als HH:MM eingeben, z. B. 12:00.")
                return
        self.accept()

    def werte(self) -> dict:
        return {
            "dauer_minuten": self.dauer_minuten.value(),
            "bezeichnung": self.bezeichnung.text().strip() or None,
        }


class VerteilenDialog(QDialog):
    """UX-Test 2026-11, T1 (Marco 04.11.2026): „Automatisch verteilen…“ mit optionaler
    Mittagspause. Sie wird nach dem Verteilen bei allen Richtern eingefügt (wie „Pause bei
    allen Richtern“). Steht im bisherigen Plan schon eine Mittagspause, ist sie vorbelegt -
    so bleibt sie beim Neu-Verteilen erhalten. `ersetzt_plan`: Warnung, dass der bisherige
    Plan ersetzt wird (vorher eine eigene Rückfrage, UX-Test 02.10.2026, U9). `vorschau` (Uhrzeit, Dauer, genau,
    Disziplin einzeln) sagt, wann die Pause im neuen Plan bei wem begänne, eine Zeile je Richter (`anzahl_richter`).
    `disziplin_einzeln`: der Haken, dass dieselbe Disziplin nie bei zwei Richtern gleichzeitig läuft."""

    def __init__(self, parent=None, ersetzt_plan: bool = False, pause: tuple[str, int] | None = None,
                 pause_fest: bool = False, vorschau: Callable[[str, int, bool, bool], str] | None = None,
                 disziplin_einzeln: bool = False, anzahl_richter: int = 0):
        super().__init__(parent)
        self.setWindowTitle("Automatisch verteilen")

        text = UmbruchLabel(
            "Erstellt einen ausgewogenen Vorschlag über ALLE angelegten Richter."
            + (" Der bisherige Zeitplan wird dabei ERSETZT (eingefügte Pausen und von Hand "
               "geänderte Reihenfolgen gehen verloren). „Rückgängig“ holt ihn direkt danach zurück."
               if ersetzt_plan else "")
        )
        self.warnung = text

        self.mit_pause = QCheckBox("Mittagspause einplanen um")
        self.uhrzeit = _UhrzeitFeld(pause[0] if pause else "12:00")
        self.uhrzeit.setAccessibleName("Beginn der Mittagspause (Uhrzeit HH:MM)")
        self.dauer_minuten = QSpinBox()
        self.dauer_minuten.setAccessibleName("Dauer der Mittagspause in Minuten")
        self.dauer_minuten.setRange(5, 240)
        self.dauer_minuten.setValue(pause[1] if pause else 45)
        self.dauer_minuten.setSuffix(" Min.")
        self.mit_pause.toggled.connect(self.uhrzeit.setEnabled)
        self.mit_pause.toggled.connect(self.dauer_minuten.setEnabled)
        self.mit_pause.setChecked(pause is not None)
        self.uhrzeit.setEnabled(pause is not None)
        self.dauer_minuten.setEnabled(pause is not None)
        pause_zeile = QHBoxLayout()
        pause_zeile.addWidget(self.mit_pause)
        pause_zeile.addWidget(self.uhrzeit)
        pause_zeile.addWidget(QLabel("Uhr für"))
        pause_zeile.addWidget(self.dauer_minuten)
        pause_zeile.addStretch()
        # R-B20 (Marco 05.11.2026): Mittagspause genau zur Uhrzeit, mit Lücke davor.
        self.pause_genau = QCheckBox("genau um diese Uhrzeit beginnen")
        self.pause_genau.setChecked(pause_fest)
        self.pause_genau.setEnabled(pause is not None)
        self.mit_pause.toggled.connect(self.pause_genau.setEnabled)
        pause_hinweis = kurzer_hinweis(
            "Mit „genau“ haben alle etwa gleichzeitig Pause: Eine laufende Prüfung wird zwischen zwei Teams unterbrochen.",
            _PAUSE_GENAU + _PAUSE_LOSE + " Wer vorher fertig ist, bekommt keine Pause.")
        # Marco 25.12.2026, mit dem Termin gemerkt.
        self.disziplin_einzeln = QCheckBox("Dieselbe Disziplin nicht gleichzeitig bei zwei Richtern")
        self.disziplin_einzeln.setChecked(disziplin_einzeln)
        disziplin_hinweis = kurzer_hinweis(
            "Für Prüfungen mit nur einem Suchbereich je Disziplin.",
            "Beispiel: Es gibt nur ein Trümmerfeld. Dann prüft dort immer nur ein Richter. Beim Dreikampf zählt jede "
            "Disziplin für sich. Der Tag kann dadurch deutlich länger dauern.")
        self.vorschau = _PausenVorschau(self._vorschau_text)
        self._vorschau = vorschau
        if vorschau is not None:
            for signal in (self.mit_pause.toggled, self.pause_genau.toggled, self.uhrzeit.textChanged,
                           self.dauer_minuten.valueChanged, self.disziplin_einzeln.toggled):
                signal.connect(self.vorschau.anfordern)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("Verteilen")
        buttons.accepted.connect(self._pruefen_und_akzeptieren)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(text)
        layout.addWidget(self.disziplin_einzeln)
        layout.addWidget(disziplin_hinweis)
        layout.addLayout(pause_zeile)
        layout.addWidget(self.pause_genau)
        layout.addWidget(pause_hinweis)
        layout.addWidget(self.vorschau)
        layout.addStretch()
        layout.addWidget(buttons)
        enter_loest_knopf_aus(self)
        self.finished.connect(self.vorschau.abbrechen)
        if vorschau is not None and pause is not None:
            self.vorschau.ankuendigen(anzahl_richter)

    def _vorschau_text(self) -> str:
        uhrzeit = _uhrzeit_oder_leer(self.uhrzeit) if self.mit_pause.isChecked() else ""
        return self._vorschau(uhrzeit, self.dauer_minuten.value(), self.pause_genau.isChecked(),
                              self.disziplin_einzeln.isChecked()) if uhrzeit else ""

    def _pruefen_und_akzeptieren(self) -> None:
        if self.mit_pause.isChecked():
            try:
                self.uhrzeit.setText(uhrzeit_lesen(self.uhrzeit.text()))
            except ValueError:
                QMessageBox.warning(self, "Ungültige Uhrzeit", "Bitte die Uhrzeit als HH:MM eingeben, z. B. 12:00.")
                self.uhrzeit.setFocus()
                return
        self.accept()

    def pause(self) -> tuple[str, int] | None:
        """(Uhrzeit „HH:MM“, Dauer in Minuten) oder None ohne Mittagspause."""
        if not self.mit_pause.isChecked():
            return None
        uhrzeit = datetime.datetime.strptime(self.uhrzeit.text().strip(), "%H:%M").strftime("%H:%M")
        return uhrzeit, self.dauer_minuten.value()

    def pause_fest(self) -> bool:
        """R-B20: Mittagspause genau zur Uhrzeit (mit Lücke davor)."""
        return self.mit_pause.isChecked() and self.pause_genau.isChecked()


class BewertungsbogenAuswahlDialog(QDialog):
    """Auswahl, welche Art/Leistungsklasse(n)/Disziplin(en) in die Sammel-PDF "alle
    Bewertungsbögen" aufgenommen werden (Nutzerwunsch 21.09., Marcos eigener Lösungs-
    vorschlag: "ggf. auch nur Auswählbar, welche LK/Disziplin ich gedruckt haben will?" -
    Hintergrund: bei doppelseitigem Druck der kompletten Sammel-PDF landet sonst auf der
    Rückseite eines Blatts ggf. ein anderes ED-Team). Standard = alle Einträge angehakt
    (heutiges Verhalten bleibt Default) - an dasselbe Checkbox-Listen-Muster wie
    TerminImportDialog oben angelehnt."""

    def __init__(self, parent, labels: list[str]):
        super().__init__(parent)
        self.setWindowTitle("Bewertungsbögen – Auswahl LK/Disziplin")
        self.resize(420, 420)

        self.liste = QListWidget()
        for label in labels:
            item = QListWidgetItem(label)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Checked)
            self.liste.addItem(item)

        alle_btn = QPushButton("Alle auswählen")
        alle_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Checked))
        keine_btn = QPushButton("Keine auswählen")
        keine_btn.clicked.connect(lambda: self._alle_umschalten(Qt.Unchecked))
        auswahl_zeile = QHBoxLayout()
        auswahl_zeile.addWidget(alle_btn)
        auswahl_zeile.addWidget(keine_btn)
        auswahl_zeile.addStretch()

        # Wunsch 10.11.2026: beim Dreikampf wahlweise ein Blatt je Disziplin (drei Stapel für
        # die Richter) statt des 2-Seiten-Bogens je Teilnehmer; ED bleibt unverändert.
        self.je_disziplin = QCheckBox("Dreikampf: ein Blatt je Disziplin (Trümmerfeld, Fläche, Behältnis)")
        self.je_disziplin.setToolTip(
            "Statt des 2-Seiten-Bogens bekommt jeder Dreikampf-Teilnehmer drei Blätter, nach "
            "Disziplin sortiert: erst alle Trümmerfeld-Blätter, dann alle Flächensuche, dann alle "
            "Behältnisstrecke - jeder Richter bekommt seinen Stapel. Einzeldisziplinen bleiben unverändert.")

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        # Desktop-Prüfung 14.10.2026 (Teil 6 Nr. 6): OK nur mit mindestens einem Haken - sonst
        # entstand ein leeres PDF mit „0 Bewertungsbögen gespeichert“.
        self.liste.itemChanged.connect(lambda _item: self._ok_aktualisieren())
        self._ok_aktualisieren()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            "Welche Art/Leistungsklasse(n) sollen in die Sammel-PDF aufgenommen werden? "
            "Standardmäßig sind alle angehakt."
            if labels else "Keine Teilnehmer erfasst."
        ))
        layout.addLayout(auswahl_zeile)
        layout.addWidget(self.liste)
        layout.addWidget(self.je_disziplin)
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)

    def _alle_umschalten(self, zustand) -> None:
        for row in range(self.liste.count()):
            self.liste.item(row).setCheckState(zustand)

    def _ok_aktualisieren(self) -> None:
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(self.ausgewaehlte_labels()))

    def ausgewaehlte_labels(self) -> set[str]:
        return {
            self.liste.item(row).text()
            for row in range(self.liste.count())
            if self.liste.item(row).checkState() == Qt.Checked
        }


class BehaeltnisEtikettenDialog(QDialog):
    """Einstellungen für die Etiketten der Behältnisse (Wunsch 10.11.2026): Größe der
    Klebefelder in mm, Ränder und ob die Etiketten auf einen Etikettenbogen (Raster, ohne
    Linien) oder auf normales Papier (mit Schnittlinien) gedruckt werden."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Etiketten für Behältnisse")

        self.bogen = QRadioButton("Etikettenbogen (Klebeetiketten, ohne Linien)")
        self.papier = QRadioButton("Normales Papier (mit Schnittlinien zum Ausschneiden)")
        self.bogen.setChecked(True)

        def feld(wert: float, minimum: float, maximum: float) -> QDoubleSpinBox:
            box = QDoubleSpinBox()
            box.setRange(minimum, maximum)
            box.setDecimals(1)
            box.setSuffix(" mm")
            box.setValue(wert)
            return box

        self.breite = feld(70, 30, 200)
        self.hoehe = feld(37, 20, 280)
        self.rand_links = feld(0, 0, 100)
        self.rand_oben = feld(0, 0, 100)
        self.hinweis = QLabel("")
        self.hinweis.setWordWrap(True)
        # Befund C: die Ränder nur beim Umschalten vorbelegen, solange der Nutzer sie nicht selbst geändert hat.
        self._rand_von_hand = False
        self._rand_wird_gesetzt = False
        self.papier.toggled.connect(self._papier_umgeschaltet)
        for box in (self.rand_links, self.rand_oben):
            box.valueChanged.connect(self._rand_geaendert)
        for box in (self.breite, self.hoehe, self.rand_links, self.rand_oben):
            box.valueChanged.connect(self._hinweis_aktualisieren)

        form = QFormLayout()
        form.addRow("Breite eines Etiketts", self.breite)
        form.addRow("Höhe eines Etiketts", self.hoehe)
        form.addRow("Rand links", self.rand_links)
        form.addRow("Rand oben", self.rand_oben)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Ein Etikett je Hund mit Behältnisstrecke: Startnummer, Name, Hund, "
                                "Prüfung und Gegenstand."))
        layout.addWidget(self.bogen)
        layout.addWidget(self.papier)
        layout.addLayout(form)
        layout.addWidget(self.hinweis)
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)
        self._hinweis_aktualisieren()

    def _rand_geaendert(self, *_args) -> None:
        if not self._rand_wird_gesetzt:
            self._rand_von_hand = True

    def _papier_umgeschaltet(self, papier: bool) -> None:
        # Auf normalem Papier brauchen die Etiketten einen Druckrand, auf dem Bogen sitzen sie am Raster.
        if not self._rand_von_hand:
            self._rand_wird_gesetzt = True
            for box in (self.rand_links, self.rand_oben):
                box.setValue(10 if papier else 0)
            self._rand_wird_gesetzt = False
        self._hinweis_aktualisieren()

    def spalten_zeilen(self) -> tuple[int, int]:
        return (int((210 - self.rand_links.value() + 0.01) // self.breite.value()),
                int((297 - self.rand_oben.value() + 0.01) // self.hoehe.value()))

    def _hinweis_aktualisieren(self, *_args) -> None:
        spalten, zeilen = self.spalten_zeilen()
        self.hinweis.setText(
            f"{spalten} x {zeilen} = {spalten * zeilen} Etiketten je A4-Seite." if spalten and zeilen
            else "Das Etikett ist größer als die Seite.")
        self.buttons.button(QDialogButtonBox.Ok).setEnabled(bool(spalten and zeilen))
