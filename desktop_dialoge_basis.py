"""
Gemeinsame Hilfen der Dialoge: Größe an den Bildschirm anpassen, scrollbare Fläche, Speichern vor dem Schließen,
Rückfrage vor dem Verwerfen von Eingaben.

Aus desktop_dialoge.py ausgelagert (11.11.2026), Code unverändert; desktop_dialoge.py bleibt als
Fassade. Bewusst KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations
import sqlite3
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)
from db import TeilnehmerGeloescht
from desktop_bausteine import als_hauptknopf, enter_loest_knopf_aus
from desktop_gemeinsam import (
    _db_fehler_anzeigen,
    _fehler_anzeigen,
    _ja_nein,
)
from desktop_rollen import RollFlaeche


#: Höchstens so viel des freien Bildschirms nimmt ein Dialog beim Öffnen ein (U3, N2, N14).
DIALOG_MAX_BREITE_ANTEIL = 0.95


DIALOG_MAX_HOEHE_ANTEIL = 0.9


def _groesse_auf_bildschirm_begrenzen(dialog, breite: int, hoehe: int, inhalt: QWidget | None = None,
                                      hoehe_nach_inhalt: bool = False) -> None:
    """Startgröße, begrenzt auf den verfügbaren Bildschirm (UX-Test 02.10.2026, U3), damit
    OK/Abbrechen auch auf kleinen Laptops sichtbar bleiben - gemeinsam für Teilnehmer- und
    Veranstaltungsdialog (Desktop-Prüfung 14.10.2026, Teil 2 Nr. 7). Mit `inhalt` (dem
    Formular in der Scrollfläche) mindestens so breit wie dessen Bedarf - bei Schrift „Groß“
    reichte die feste Breite nicht, und es gab einen waagerechten Bildlauf (Nachtest 2, N2).
    Mit `hoehe_nach_inhalt` auch mindestens so hoch (Termin-Dialog, Nachtest 2, N14) - der
    Bildlauf bleibt dann nur, wo der Bildschirm nicht reicht."""
    if inhalt is not None:
        # Erst polieren (Stylesheet-Ränder der Felder), dann messen; + Rand der Scrollfläche,
        # senkrechte Bildlaufleiste und Ränder des Dialogs.
        inhalt.ensurePolished()
        breite = max(breite, inhalt.sizeHint().width() + 100)
        if hoehe_nach_inhalt:
            # + Rand der Scrollfläche, OK/Abbrechen und Ränder des Dialogs
            hoehe = max(hoehe, inhalt.sizeHint().height() + 110)
    bildschirm = dialog.screen() or QApplication.primaryScreen()
    if bildschirm is not None:
        frei = bildschirm.availableGeometry()
        breite = min(breite, int(frei.width() * DIALOG_MAX_BREITE_ANTEIL))
        hoehe = min(hoehe, int(frei.height() * DIALOG_MAX_HOEHE_ANTEIL))
    dialog.resize(breite, hoehe)


def _scrollflaeche(inhalt) -> RollFlaeche:
    """Scrollfläche um den Formularinhalt, die selbst keinen Fokus nimmt (Teil 2 Nr. 6:
    sonst ging sofortiges Tippen beim Öffnen ins Leere)."""
    scroll = RollFlaeche()
    scroll.setWidget(inhalt)
    scroll.setFocusPolicy(Qt.NoFocus)
    return scroll


class RollMeldung(QDialog):
    """Meldung oder Rückfrage mit beliebig langem Text: Der Text rollt, die Knöpfe bleiben immer im Bild. Eine
    QMessageBox wächst mit dem Text und schob „OK“ unter den Bildschirmrand (UX-Test 24.12.2026).

        meldung = RollMeldung(parent, "Import abgeschlossen", text, [("ok", "OK")], warnung=True)
        _ausfuehren(meldung)
        meldung.gewaehlt        # Kennung des Knopfs; Esc und das Schließkreuz zählen als `abbruch`

    `knoepfe` sind (Kennung, Beschriftung) in dieser Reihenfolge, der letzte ist die Vorgabe (Enter), wenn `vorgabe`
    keinen anderen nennt. `hauptknopf` ist dunkel, auch wenn Enter einen anderen auslöst. Ohne `abbruch` gilt für Esc derselbe. Der Text wird nie als HTML gedeutet (S-1)."""

    #: Breite des Textes in durchschnittlichen Zeichen, bei jeder Schriftgröße gleich gut zu lesen
    ZEICHEN = 78

    def __init__(self, parent, titel: str, text: str, knoepfe: list[tuple[str, str]], abbruch: str | None = None,
                 warnung: bool = False, vorgabe: str | None = None, hauptknopf: str | None = None):
        super().__init__(parent)
        self.setWindowTitle(titel)
        self.setAccessibleDescription(text)
        self.warnung = warnung
        self.vorgabe = vorgabe if vorgabe is not None else knoepfe[-1][0]
        self.gewaehlt = self._abbruch = abbruch if abbruch is not None else self.vorgabe

        bild = QStyle.SP_MessageBoxWarning if warnung else QStyle.SP_MessageBoxInformation
        groesse = self.style().pixelMetric(QStyle.PM_MessageBoxIconSize, None, self)
        self._symbol = symbol = QLabel()
        symbol.setPixmap(self.style().standardIcon(bild, None, self).pixmap(groesse, groesse))
        self.textfeld = QPlainTextEdit(text)
        self.textfeld.setReadOnly(True)
        self.textfeld.setTabChangesFocus(True)
        self.textfeld.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)  # Der Text bricht um; bei großer Schrift blieb sonst eine leere Leiste
        self.textfeld.setAccessibleName(titel)
        oben = QHBoxLayout()
        oben.setSpacing(12)
        oben.addWidget(symbol, 0, Qt.AlignTop)
        oben.addWidget(self.textfeld, 1)

        leiste = QHBoxLayout()
        leiste.addStretch()
        self._knoepfe: dict[str, QPushButton] = {}
        for kennung, beschriftung in knoepfe:
            knopf = QPushButton(beschriftung.replace("&", "&&"))  # „&“ wäre sonst ein Tastenkürzel
            knopf.clicked.connect(lambda _an=False, k=kennung: self._waehlen(k))
            leiste.addWidget(knopf)
            self._knoepfe[kennung] = knopf

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.addLayout(oben, 1)
        layout.addLayout(leiste)
        if hauptknopf in (None, self.vorgabe):
            self.knopf(self.vorgabe).setDefault(True)
        else:  # Ein Standardknopf wäre auch dunkel. Enter löst den mit dem Tastaturfokus aus, das ist die Vorgabe
            als_hauptknopf(self.knopf(hauptknopf))
        enter_loest_knopf_aus(self)
        self.knopf(self.vorgabe).setFocus()
        self._groesse_setzen()

    def text(self) -> str:
        return self.textfeld.toPlainText()

    def knopf(self, kennung: str) -> QPushButton:
        return self._knoepfe[kennung]

    def beschriftungen(self) -> list[str]:
        return [knopf.text().replace("&&", "&") for knopf in self._knoepfe.values()]

    def reject(self) -> None:
        self.gewaehlt = self._abbruch
        super().reject()

    def _waehlen(self, kennung: str) -> None:
        self.gewaehlt = kennung
        self.accept()

    def _groesse_setzen(self) -> None:
        """So hoch wie der Text, höchstens so hoch, wie der Bildschirm erlaubt; der Rest rollt."""
        self.ensurePolished()
        self.textfeld.ensurePolished()
        metrik = self.textfeld.fontMetrics()
        rand = 2 * int(self.textfeld.document().documentMargin()) + 12  # dazu Rahmen und Innenabstand
        leiste = self.textfeld.verticalScrollBar().sizeHint().width()
        breite = self.ZEICHEN * metrik.averageCharWidth()
        hoehe = metrik.boundingRect(QRect(0, 0, breite, 1), Qt.TextWordWrap, self.text()).height() + metrik.lineSpacing()
        self.textfeld.setMinimumHeight(min(hoehe, 3 * metrik.lineSpacing()) + rand)
        bedarf = self.layout().minimumSize()
        neben = self.layout().contentsMargins().left() * 2 + self._symbol.sizeHint().width() + 12
        _groesse_auf_bildschirm_begrenzen(
            self, max(bedarf.width(), breite + rand + leiste + neben),
            hoehe + rand + bedarf.height() - self.textfeld.minimumHeight())


def _speichern_vor_dem_schliessen(dialog: QDialog, speichern) -> bool:
    """Desktop-Prüfung 14.10.2026, Teil 2 Nr. 1: Speichert über den Rückruf des Aufrufers,
    BEVOR der Dialog schließt. Scheitert das (Fachregel oder z. B. schreibgeschützte bzw.
    gesperrte Termin-Datei), erscheint eine Meldung und der Dialog bleibt mit allen Eingaben
    offen. Ohne Rückruf (z. B. in der Demoprüfung) schließt er wie bisher sofort."""
    if speichern is None:
        return True
    try:
        speichern(dialog)
    except TeilnehmerGeloescht:
        QMessageBox.warning(
            dialog, "Teilnehmer inzwischen gelöscht",
            "Diesen Teilnehmer gibt es im Termin nicht mehr, er wurde inzwischen gelöscht (z. B. in einem zweiten "
            "Programmfenster). Die Eingaben wurden nicht gespeichert, sie bleiben im Fenster stehen.\n\n"
            "Brauchst du sie noch, schreib sie dir auf, schließ dieses Fenster und lege den Teilnehmer mit "
            "„Teilnehmer hinzufügen…“ neu an.")
        return False
    except (sqlite3.IntegrityError, ValueError) as exc:  # ValueError: Wert zu lang o. Ä. (I-5)
        _fehler_anzeigen(dialog, exc)
        return False
    except sqlite3.Error as exc:
        _db_fehler_anzeigen(
            dialog, exc, "Die Eingaben wurden nicht gespeichert, sie bleiben im Fenster stehen."
        )
        return False
    return True


def _wert(feld: QWidget):
    """Rohwert eines Eingabefelds, zum Vergleichen."""
    if isinstance(feld, QLineEdit):
        return feld.text().strip()
    if isinstance(feld, QPlainTextEdit):
        return feld.toPlainText().strip()
    if isinstance(feld, QComboBox):
        return feld.currentText()
    return feld.isChecked() if isinstance(feld, QCheckBox) else feld.value()


class VerwerfenRueckfrage:
    """Baustein vor QDialog: Abbrechen, Esc und das Schließkreuz fragen „Eingaben verwerfen?“, wenn etwas geändert ist
    (neue Oberfläche, 12/2026). Der Dialog setzt `self.buttons` (rejected → `_abbrechen`) und merkt sich am Ende von
    `__init__` mit `self._beim_oeffnen = self._eingaben()` den Ausgangsstand; ohne ihn fragt er nie."""

    _beim_oeffnen: list | None = None

    def _eingaben(self, ohne: tuple = ()) -> list:
        """Alle Eingaben als Rohwerte, außer den Feldern in `ohne`."""
        return [_wert(feld) for typ in (QLineEdit, QComboBox, QSpinBox, QCheckBox, QPlainTextEdit)
                for feld in self.findChildren(typ) if not any(feld is f for f in ohne)]

    def geaendert(self) -> bool:
        return self._beim_oeffnen is not None and self._eingaben() != self._beim_oeffnen

    def _verwerfen_bestaetigt(self) -> bool:
        return not self.geaendert() or _ja_nein(
            self, "Eingaben verwerfen?",
            "Die Eingaben in diesem Fenster sind noch nicht gespeichert. Fenster schließen und die Eingaben verwerfen?")

    def _abbrechen(self) -> None:
        """`reject()` selbst fragt nicht: Damit schließt auch das Programm das Fenster."""
        if self.buttons.isEnabled() and self._verwerfen_bestaetigt():  # gesperrt: Demoprüfung
            self.reject()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self._abbrechen()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        if event.spontaneous() and self.buttons.isEnabled() and not self._verwerfen_bestaetigt():
            event.ignore()
            return
        super().closeEvent(event)
