"""GUI-Tests: Barrierefreiheit (Tastatur und Bildschirmleser), seit 11.11.2026.

Prüft für die Hauptfenster-Reiter und die wichtigsten Dialoge, was sich ohne Bildschirmleser
messen lässt:
- Jedes bedienbare Element hat einen zugänglichen Namen (Text, accessibleName oder ein
  zugeordnetes Beschriftungsfeld „buddy“) - sonst liest ein Bildschirmleser nur „Schaltfläche“.
- Jedes bedienbare Element ist mit der Tastatur erreichbar (Fokus-Regel nicht „kein Fokus“).
- Tabellen haben einen Namen und lassen sich mit Pfeiltasten bedienen (Fokus erlaubt).
Fixtures und Hilfen stehen in gui_hilfen.py.
"""

from __future__ import annotations

import warnings

import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractScrollArea,
    QAbstractSpinBox,
    QApplication,
    QComboBox,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

import desktop_darstellung
from db import add_zeitplan_pruefungsblock, add_zeitplan_richter, set_veranstaltung
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _tab_folge
from app import HauptFenster, StartDialog
from desktop_bausteine import Kachel, RollBereich, enter_loest_knopf_aus
from desktop_dialoge import PauseDialog, TeilnehmerDialog, VeranstaltungsDialog
from desktop_hilfe import HilfeDialog
from desktop_programm import VersionDialog
from desktop_seitenleiste import ANSICHTEN, ANSICHTEN_UNTEN

_BEDIENELEMENTE = (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QPlainTextEdit, QTextEdit, QTableWidget,
                  QListWidget)


def _hat_namen(widget: QWidget) -> bool:
    """True, wenn ein Bildschirmleser einen Namen für das Element findet."""
    if widget.accessibleName().strip():
        return True
    if isinstance(widget, QAbstractButton) and widget.text().strip():
        return True
    # Beschriftungsfeld mit buddy() auf das Element (z. B. aus QFormLayout.addRow("Text", feld)).
    fenster = widget.window()
    for label in fenster.findChildren(QLabel):
        if label.buddy() is widget and label.text().strip():
            return True
    # Eingebettetes Feld eines Dreh- oder Kombifelds: gehört zum Elternelement.
    eltern = widget.parentWidget()
    if isinstance(eltern, (QAbstractSpinBox, QComboBox)):
        return True
    return False


def _bedienelemente(wurzel: QWidget):
    for widget in wurzel.findChildren(QWidget):
        if not isinstance(widget, _BEDIENELEMENTE):
            continue
        if widget.objectName().startswith("qt_"):  # Qt-eigene Innenteile (Bildlaufleisten, Spinbox-Feld …)
            continue
        if isinstance(widget, QLineEdit) and isinstance(widget.parentWidget(), (QAbstractSpinBox, QComboBox)):
            continue
        if isinstance(widget, QToolButton) and isinstance(widget.parentWidget(), QLineEdit):
            continue  # Löschknopf des Suchfelds (setClearButtonEnabled): gehört zum Feld
        yield widget


def _attributname(widget: QWidget) -> str:
    """Findet den Attributnamen des Elements an einem Elternobjekt (für lesbare Befunde)."""
    eltern = widget.parentWidget()
    while eltern is not None:
        for name, wert in vars(eltern).items():
            if wert is widget:
                return f"{type(eltern).__name__}.{name}"
        eltern = eltern.parentWidget()
    return "?"


def _beschreibung(widget: QWidget) -> str:
    text = widget.text() if hasattr(widget, "text") and not isinstance(widget, QTableWidget) else ""
    return f"{_attributname(widget)} {type(widget).__name__}(text={text[:25]!r}, tooltip={widget.toolTip()[:30]!r})"


def _befunde(wurzel: QWidget) -> list[str]:
    befunde = []
    for widget in _bedienelemente(wurzel):
        if not _hat_namen(widget):
            befunde.append("ohne Namen: " + _beschreibung(widget))
        # Kachel(klickbar=False) ist nur Anzeige: Sie nimmt auch keine Maus an, einen Namen braucht sie trotzdem.
        nur_anzeige = isinstance(widget, Kachel) and widget.testAttribute(Qt.WA_TransparentForMouseEvents)
        if (widget.isEnabled() and widget.focusPolicy() == Qt.NoFocus and not nur_anzeige
                and not isinstance(widget, (QTableWidget, QListWidget))):
            befunde.append("ohne Tastaturfokus: " + _beschreibung(widget))
        if isinstance(widget, (QTableWidget, QListWidget)) and widget.focusPolicy() == Qt.NoFocus:
            befunde.append("Tabelle ohne Tastaturfokus: " + _beschreibung(widget))
    return befunde


@pytest.fixture
def fenster_mit_daten(qtbot, termin):
    conn, pfad = termin
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"Name{nr}", startnummer=nr, art="DK" if nr == 3 else "ED",
                            disziplin=None if nr == 3 else "Flächensuche")
    # Ein Richter mit Block und eine Pause, damit die Zeitplan-Spalte samt ihren Knöpfen entsteht.
    richter_id = add_zeitplan_richter(conn, "Richter A")
    add_zeitplan_pruefungsblock(conn, richter_id, "ED", 1, "Flächensuche", 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    return fenster


def test_hauptfenster_reiter_haben_namen_und_fokus(fenster_mit_daten):
    fenster = fenster_mit_daten
    rahmen = fenster.rahmen
    alle = []
    for schluessel in rahmen.schluessel():
        assert rahmen.oeffnen(schluessel)
        alle += [f"[{schluessel}] {b}" for b in _befunde(rahmen.aktuelle_ansicht())]
    # Die Seitenleiste ist ein einziger Tab-Halt (Pfeile verschieben den Rahmen): Nur der Halt nimmt den
    # Fokus, die übrigen Zeilen sind über ihn erreichbar (test_gui_seitenleiste).
    alle += [f"[Seitenleiste] {b}" for b in _befunde(rahmen.seitenleiste) if "_MenueKnopf" not in b]
    alle += [f"[Seitenleiste] ohne Namen: {_beschreibung(k)}"
             for k in _bedienelemente(rahmen.seitenleiste) if not k.accessibleName() and not k.text()]
    assert alle == [], "\n" + "\n".join(alle)


def test_dialoge_haben_namen_und_fokus(qtbot, termin):
    conn, pfad = termin
    dialoge = {
        "Teilnehmer": TeilnehmerDialog(None),
        "Veranstaltung": VeranstaltungsDialog(None),
        "Version": VersionDialog(None),
        "Hilfe": HilfeDialog(None),
        "Pause": PauseDialog(None),
        "Start": StartDialog(None),
    }
    alle = []
    for name, dialog in dialoge.items():
        qtbot.addWidget(dialog)
        dialog.show()
        alle += [f"[{name}] {b}" for b in _befunde(dialog)]
    assert alle == [], "\n" + "\n".join(alle)


def _per_tab_erreichbar(fenster: QWidget, erwartet: list[QWidget], schritte: int = 400) -> list[str]:
    """Wandert mit „Nächstes Element“ (Tab) durch das Fenster und meldet erwartete Elemente, die
    dabei nie den Fokus bekommen (Tastaturfalle oder unerreichbares Bedienelement)."""
    fenster.activateWindow()
    gesehen: set[int] = set()
    for _ in range(schritte):
        fenster.focusNextChild()
        aktuell = fenster.focusWidget()
        if aktuell is not None:
            gesehen.add(id(aktuell))
    return [_beschreibung(w) for w in erwartet if id(w) not in gesehen]


def _tab_ziele(wurzel: QWidget) -> list[QWidget]:
    """Alle sichtbaren, aktiven Bedienelemente, die per Tab erreichbar sein sollen."""
    ziele = []
    for widget in _bedienelemente(wurzel):
        gruppe = widget.group() if isinstance(widget, QAbstractButton) else None
        if gruppe is not None and gruppe.exclusive() and not widget.isChecked():
            continue  # Eine Auswahlgruppe ist ein Tab-Halt (der gewählte Punkt), weiter geht es mit den Pfeiltasten.
        if widget.isVisibleTo(wurzel) and widget.isEnabled() and widget.focusPolicy() & Qt.TabFocus:
            ziele.append(widget)
    return ziele


@pytest.mark.parametrize("dialog_klasse", [TeilnehmerDialog, VeranstaltungsDialog, VersionDialog, HilfeDialog])
def test_dialoge_sind_mit_tab_vollstaendig_erreichbar(qtbot, dialog_klasse):
    dialog = dialog_klasse(None)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    verfehlt = _per_tab_erreichbar(dialog, _tab_ziele(dialog))
    assert verfehlt == [], "\n" + "\n".join(verfehlt)


def test_hauptfenster_reiter_sind_mit_tab_vollstaendig_erreichbar(fenster_mit_daten, qtbot):
    fenster = fenster_mit_daten
    qtbot.waitExposed(fenster)
    rahmen = fenster.rahmen
    verfehlt = []
    for schluessel in rahmen.schluessel():
        assert rahmen.oeffnen(schluessel)
        ziele = _tab_ziele(rahmen.aktuelle_ansicht()) + [rahmen.seitenleiste.knopf(schluessel)]
        verfehlt += [f"[{schluessel}] {b}" for b in _per_tab_erreichbar(fenster, ziele)]
    assert verfehlt == [], "\n" + "\n".join(verfehlt)


@pytest.mark.parametrize("stufe", ["gross", "sehr_gross"])
def test_tab_von_aussen_zeigt_das_betretene_element(qtbot, termin, darstellung_speicher, stufe):
    """1280x672 ist ein Laptop mit 1280x720 abzüglich Taskleiste: Dort rollen die Ansichten."""
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2027-03-06", wertungsrichter_1="Rita Eins")
    for nr in range(1, 9):
        _teilnehmer_anlegen(conn, nachname=f"Name{nr}", startnummer=nr)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1280, 672)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    geprueft, falsch = set(), []
    for schluessel in ("ausdrucke", "bedarf", "web", "sicherung", "abrechnung", "termindaten", "checkliste"):
        fenster.rahmen.oeffnen(schluessel)
        qtbot.wait(30)
        ansicht = fenster.rahmen.aktuelle_ansicht()
        bereich = (ansicht.findChildren(RollBereich) or ansicht.findChildren(QScrollArea))[0]
        leiste = bereich.verticalScrollBar()
        halte = [w for w in _tab_folge(fenster) if bereich.widget().isAncestorOf(w)]
        if not leiste.maximum() or not halte:
            continue
        geprueft.add(schluessel)
        kopf = fenster.rahmen.seitenleiste.knopf(schluessel)
        for taste, umschalt, stand in ((Qt.Key_Tab, Qt.NoModifier, leiste.maximum()),
                                       (Qt.Key_Backtab, Qt.ShiftModifier, 0)):
            leiste.setValue(stand)
            kopf.setFocus(Qt.TabFocusReason)
            for _ in range(40):
                qtbot.keyClick(fenster.focusWidget(), taste, umschalt)
                if bereich.widget().isAncestorOf(fenster.focusWidget()):
                    break
            element = fenster.focusWidget()
            if isinstance(element, QTableWidget):
                r = element.visualRect(element.currentIndex())
                oben = element.viewport().mapTo(bereich.viewport(), r.topLeft()).y()
            else:
                r = element.rect()
                oben = element.mapTo(bereich.viewport(), r.topLeft()).y()
            if not (0 <= oben and oben + r.height() <= bereich.viewport().height()):
                falsch.append(f"{schluessel} {taste.name}: {_beschreibung(element)} bei {oben}")
    assert {"ausdrucke", "bedarf", "checkliste"} <= geprueft
    assert falsch == [], "\n" + "\n".join(falsch)


def _nicht_im_bild(element: QWidget) -> list[str]:
    """Rollflächen um `element`, in denen es (in Tabellen und Listen die gewählte Zeile) nicht zu sehen ist; von
    allem, was höher ist als der Ausschnitt, zählt der Anfang."""
    flaeche, r = element, element.rect()
    if isinstance(element, (QTableWidget, QListWidget)) and element.currentIndex().isValid():
        flaeche, r = element.viewport(), element.visualRect(element.currentIndex())
    befunde, eltern = [], flaeche.parentWidget()
    while eltern is not None:
        if isinstance(eltern, QAbstractScrollArea) and eltern.viewport().isAncestorOf(flaeche) or eltern is element:
            ausschnitt = eltern.viewport() if isinstance(eltern, QAbstractScrollArea) else eltern
            oben = flaeche.mapTo(ausschnitt, r.topLeft()).y()
            if not (-1 <= oben and oben + min(r.height(), ausschnitt.height()) <= ausschnitt.height() + 1):
                befunde.append(f"{type(eltern).__name__}: {_beschreibung(element)} bei {oben} von {ausschnitt.height()}")
        eltern = eltern.parentWidget()
    return befunde


@pytest.mark.parametrize("stufe, groesse", [("normal", (900, 460)), ("gross", (1024, 500)), ("sehr_gross", (1100, 560))])
def test_tab_rollt_auch_die_seite_selbst(qtbot, termin, darstellung_speicher, stufe, groesse):
    """In einem sehr kleinen Fenster rollt die Seite um die Ansicht: beim Betreten aus der Seitenleiste, unterwegs
    und beim Umlauf ist jedes Element zu sehen, im Zeitplan auch der weggerollte gewählte Block."""
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2027-03-06", wertungsrichter_1="Rita Eins")
    for nr in range(1, 13):
        _teilnehmer_anlegen(conn, nachname=f"Name{nr}", startnummer=nr, disziplin="Flächensuche")
    richter = add_zeitplan_richter(conn, "Rita Eins")
    for _ in range(3):
        add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Flächensuche", 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(*groesse)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    geprueft, falsch = set(), []
    for schluessel in ("ueberblick", "teilnehmer", "zeitplan"):
        fenster.rahmen.oeffnen(schluessel)
        qtbot.wait(30)
        ansicht = fenster.rahmen.aktuelle_ansicht()
        seite = ansicht.parentWidget().parentWidget()
        if schluessel == "zeitplan":
            fenster.zeitplan_tab._listen[0].setCurrentRow(1)
        menue = fenster.rahmen.seitenleiste.knopf(schluessel)
        if seite.verticalScrollBar().maximum():
            geprueft.add(schluessel)
        for taste, umschalt in ((Qt.Key_Tab, Qt.NoModifier), (Qt.Key_Backtab, Qt.ShiftModifier)):
            for flaeche in [seite, *ansicht.findChildren(QAbstractScrollArea)]:
                leiste = flaeche.verticalScrollBar()
                leiste.setValue(leiste.maximum() if taste == Qt.Key_Tab else 0)
            menue.setFocus(Qt.TabFocusReason)
            for schritt in range(60):
                qtbot.keyClick(fenster.focusWidget(), taste, umschalt)
                element = fenster.focusWidget()
                if ansicht.isAncestorOf(element):
                    falsch += [f"{schluessel} {taste.name} {schritt}: {b}" for b in _nicht_im_bild(element)]
    assert geprueft == {"ueberblick", "teilnehmer", "zeitplan"}
    assert falsch == [], "\n" + "\n".join(falsch)


def test_tab_von_den_knoepfen_zurueck_ins_formular_rollt_nach_oben(qtbot):
    dialog = TeilnehmerDialog(vergebene_nummern=set())
    qtbot.addWidget(dialog)
    dialog.resize(700, 400)
    with qtbot.waitActive(dialog):
        dialog.show()
        dialog.activateWindow()
    dialog.resize(700, 400)
    qtbot.wait(20)
    bereich = dialog._inhalt_scroll
    leiste = bereich.verticalScrollBar()
    assert leiste.maximum() > 0
    leiste.setValue(leiste.maximum())
    erstes = next(w for w in _tab_folge(dialog) if bereich.widget().isAncestorOf(w))
    dialog.findChildren(QDialogButtonBox)[-1].buttons()[-1].setFocus()
    for _ in range(5):
        qtbot.keyClick(dialog.focusWidget(), Qt.Key_Tab)
        if dialog.focusWidget() is erstes:
            break
    oben = erstes.mapTo(bereich.viewport(), erstes.rect().topLeft()).y()
    assert dialog.focusWidget() is erstes and 0 <= oben < bereich.viewport().height()


# --- Enter löst Knöpfe aus (Handbuch, „Bedienung ohne Maus“; Baustein enter_loest_knopf_aus) ----------


def _taste(fenster: QWidget, art, wiederholt: bool = False) -> None:
    """Enter, wie es vom Betriebssystem kommt: an das Element mit dem Fokus, vor jedem Druck die Kürzelabfrage."""
    ziel = fenster.focusWidget() or fenster  # nie None: sendEvent stürzt damit ab
    if art == QEvent.KeyPress:
        abfrage = QKeyEvent(QEvent.ShortcutOverride, Qt.Key_Return, Qt.NoModifier, "\r", wiederholt)
        abfrage.ignore()
        QApplication.sendEvent(ziel, abfrage)
    QApplication.sendEvent(ziel, QKeyEvent(art, Qt.Key_Return, Qt.NoModifier, "\r", wiederholt))


def _enter_festhalten(fenster: QWidget, wiederholungen: int = 5) -> None:
    _taste(fenster, QEvent.KeyPress)
    for _ in range(wiederholungen):
        _taste(fenster, QEvent.KeyRelease, wiederholt=True)
        _taste(fenster, QEvent.KeyPress, wiederholt=True)


def _enter_zaehlen(knoepfe) -> list:
    """Ersetzt die Aktionen der Knöpfe durch Zählen. Ein Knopf mit Menü zählt, wenn das Menü aufgeht."""
    ausgeloest = []
    for knopf in knoepfe:
        if knopf.menu() is not None:
            knopf.menu().aboutToShow.connect(lambda k=knopf: ausgeloest.append(k))
            continue
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)  # Umschalter hängen an `toggled`, nicht an `clicked`
            knopf.clicked.disconnect()
        knopf.clicked.connect(lambda *_, k=knopf: ausgeloest.append(k))
    return ausgeloest


@pytest.mark.parametrize("schluessel", [a.schluessel for a in (*ANSICHTEN, *ANSICHTEN_UNTEN)])
def test_enter_loest_jeden_knopf_im_hauptfenster_einmal_aus(fenster_mit_daten, qtbot, schluessel):
    fenster = fenster_mit_daten
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    assert fenster.rahmen.oeffnen(schluessel)
    ansicht = fenster.rahmen.aktuelle_ansicht()
    for tabelle in ansicht.findChildren(QTableWidget):
        if tabelle.isVisible() and tabelle.rowCount():
            tabelle.selectRow(0)  # zeigt auch die Knöpfe zur gewählten Zeile
    QApplication.processEvents()
    knoepfe = [k for k in ansicht.findChildren(QPushButton)
               if k.isVisible() and k.isEnabled() and k.focusPolicy() != Qt.NoFocus]
    assert knoepfe
    ausgeloest = _enter_zaehlen(knoepfe)
    falsch = []
    for knopf in knoepfe:
        for druecken in (lambda k: qtbot.keyClick(k, Qt.Key_Return),
                         lambda k: qtbot.keyClick(k, Qt.Key_Enter, Qt.KeypadModifier),
                         lambda _k: (_enter_festhalten(fenster), _taste(fenster, QEvent.KeyRelease))):
            if not (knopf.isVisible() and knopf.isEnabled()):  # ein Umschalter blendet andere aus oder sperrt sie
                continue
            ausgeloest.clear()
            knopf.setFocus()
            druecken(knopf)
            if knopf.menu() is not None:
                knopf.menu().hide()
            if ausgeloest != [knopf]:
                falsch.append(f"{_beschreibung(knopf)}: {[_beschreibung(k) for k in ausgeloest]}")
    assert falsch == [], "\n" + "\n".join(falsch)


def test_festgehaltenes_enter_beantwortet_die_rueckfrage_nicht(fenster_mit_daten, qtbot):
    """Der Knopf öffnet sein Fenster erst beim Loslassen, und das Enter, das es schließt, öffnet es nicht wieder."""
    fenster = fenster_mit_daten
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    fenster.rahmen.oeffnen("ausdrucke")
    knopf = next(k for k in fenster.rahmen.aktuelle_ansicht().findChildren(QPushButton) if k.isVisible() and k.isEnabled())
    antworten = []

    def fragen():
        frage = QMessageBox(QMessageBox.Question, "Frage", "?", QMessageBox.Yes | QMessageBox.No, fenster)
        frage.setDefaultButton(QMessageBox.Yes)
        QTimer.singleShot(50, lambda: _taste(frage, QEvent.KeyPress))  # schließt schon beim Drücken
        antworten.append(frage.exec())

    knopf.clicked.disconnect()
    knopf.clicked.connect(fragen)
    knopf.setFocus()
    _enter_festhalten(fenster)
    assert antworten == []
    _taste(fenster, QEvent.KeyRelease)
    assert antworten == [QMessageBox.Yes]
    assert fenster.focusWidget() is knopf
    _taste(fenster, QEvent.KeyPress, wiederholt=True)  # noch festgehalten, der Fokus liegt wieder auf dem Knopf
    _taste(fenster, QEvent.KeyRelease)
    assert len(antworten) == 1


@pytest.fixture
def zwei_knoepfe(qtbot):
    """Fenster mit dem Baustein und zwei Knöpfen; `ausgeloest` zählt mit."""
    fenster = QMainWindow()
    qtbot.addWidget(fenster)
    mitte = QWidget()
    knoepfe = [QPushButton("A"), QPushButton("B")]
    layout = QVBoxLayout(mitte)
    for knopf in knoepfe:
        layout.addWidget(knopf)
    fenster.setCentralWidget(mitte)
    ausgeloest = []
    for knopf in knoepfe:
        knopf.clicked.connect(lambda *_, k=knopf: ausgeloest.append(k.text()))
    enter_loest_knopf_aus(fenster)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    knoepfe[0].setFocus()
    return fenster, *knoepfe, ausgeloest


def test_loslassen_auf_einem_anderen_knopf_loest_nichts_aus(zwei_knoepfe):
    fenster, a, b, ausgeloest = zwei_knoepfe
    _taste(fenster, QEvent.KeyPress)
    b.setFocus()
    _taste(fenster, QEvent.KeyRelease)
    a.setFocus()
    _taste(fenster, QEvent.KeyRelease)
    assert ausgeloest == []


def test_fensterwechsel_vergisst_den_gedrueckten_knopf(zwei_knoepfe):
    fenster, _a, _b, ausgeloest = zwei_knoepfe
    for ereignis in (QEvent.WindowDeactivate, QEvent.Hide):
        _taste(fenster, QEvent.KeyPress)
        QApplication.sendEvent(fenster, QEvent(ereignis))
        _taste(fenster, QEvent.KeyRelease)
        assert ausgeloest == [], ereignis


def test_enter_und_leertaste_oder_maus_zusammen_loesen_einmal_aus(zwei_knoepfe, qtbot):
    fenster, a, _b, ausgeloest = zwei_knoepfe
    _taste(fenster, QEvent.KeyPress)
    qtbot.keyClick(a, Qt.Key_Space)  # während Enter gehalten ist
    _taste(fenster, QEvent.KeyRelease)
    assert ausgeloest == ["A"]
    ausgeloest.clear()
    _taste(fenster, QEvent.KeyPress)
    qtbot.mouseClick(a, Qt.LeftButton)
    _taste(fenster, QEvent.KeyRelease)
    assert ausgeloest == ["A"]
    ausgeloest.clear()
    qtbot.keyPress(a, Qt.Key_Space)  # umgekehrt: Enter, während die Leertaste gehalten ist
    qtbot.keyClick(a, Qt.Key_Return)
    qtbot.keyRelease(a, Qt.Key_Space)
    assert ausgeloest == ["A"]
    ausgeloest.clear()
    for _ in range(3):
        qtbot.keyClick(a, Qt.Key_Return)
    assert ausgeloest == ["A"] * 3


def test_loslassen_mit_strg_vergisst_den_gedrueckten_knopf(zwei_knoepfe, qtbot):
    fenster, a, _b, ausgeloest = zwei_knoepfe
    _taste(fenster, QEvent.KeyPress)
    qtbot.keyRelease(a, Qt.Key_Return, Qt.ControlModifier)
    _taste(fenster, QEvent.KeyRelease)
    assert ausgeloest == []


def test_enter_klappt_die_kategorien_der_checkliste(fenster_mit_daten, qtbot):
    fenster = fenster_mit_daten
    with qtbot.waitActive(fenster):
        fenster.activateWindow()
    fenster.rahmen.oeffnen("checkliste")
    koepfe = list(fenster.checkliste_ansicht.checkliste_koepfe.values())
    assert len(koepfe) >= 4
    for kopf in koepfe:
        vorher = kopf.isChecked()
        geklappt = []
        kopf.toggled.connect(geklappt.append)
        kopf.setFocus(Qt.TabFocusReason)
        qtbot.keyClick(kopf, Qt.Key_Return)
        assert geklappt == [not vorher]
        _enter_festhalten(fenster)
        _taste(fenster, QEvent.KeyRelease)
        assert geklappt == [not vorher, vorher]
        qtbot.keyClick(kopf, Qt.Key_Space)
        assert kopf.isChecked() is not vorher


def test_enter_laesst_symbolknoepfe_und_menueknoepfe_unberuehrt(qtbot):
    """Nur Klappköpfe: Symbolknöpfe in Feldern (Kalender, Löschkreuz) und Knöpfe mit Menü bleiben, wie Qt sie baut."""
    fenster = QMainWindow()
    qtbot.addWidget(fenster)
    symbol, mit_menue = QToolButton(), QToolButton()
    mit_menue.setCheckable(True)
    mit_menue.setMenu(QMenu(mit_menue))
    mitte = QWidget()
    layout = QVBoxLayout(mitte)
    ausgeloest = []
    for knopf in (symbol, mit_menue):
        knopf.setFocusPolicy(Qt.StrongFocus)
        knopf.clicked.connect(lambda *_: ausgeloest.append(1))
        layout.addWidget(knopf)
    fenster.setCentralWidget(mitte)
    enter_loest_knopf_aus(fenster)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    for knopf in (symbol, mit_menue):
        knopf.setFocus()
        qtbot.keyClick(knopf, Qt.Key_Return)
    assert ausgeloest == []


def test_enter_in_ergebnissen_wandert_weiter_und_loest_keinen_knopf_aus(fenster_mit_daten, qtbot):
    """Suche, Punktefelder und zurück in die Suche, im Hauptfenster und mit losgelassener Taste nach jedem Druck."""
    fenster = fenster_mit_daten
    with qtbot.waitActive(fenster):
        fenster.activateWindow()
    fenster.rahmen.oeffnen("ergebnisse")
    tab = fenster.rahmen.aktuelle_ansicht()
    ausgeloest = _enter_zaehlen(tab.findChildren(QPushButton))

    def enter():
        ziel = QApplication.focusWidget()
        _taste(fenster, QEvent.KeyPress)
        _taste(fenster, QEvent.KeyRelease)
        return ziel

    tab.filter_name.setFocus()
    qtbot.keyClicks(tab.filter_name, "3")  # Dreikampf: sechs Punktefelder
    enter()
    felder = []
    for wert in ("50", "30", "51", "31", "52", "32"):
        feld = tab.tabelle.indexWidget(tab.tabelle.currentIndex())
        felder.append(tab.tabelle.currentColumn())
        qtbot.keyClicks(feld, wert)
        assert enter() is feld
    assert felder == sorted(set(felder)) and len(felder) == 6
    assert QApplication.focusWidget() is tab.filter_name
    # Enter auf der markierten Zelle öffnet sie, auch festgehalten löst es nie einen Knopf aus.
    tab.tabelle.setFocus()
    tab.tabelle.setCurrentCell(tab.tabelle.currentRow(), felder[0])
    enter()
    assert tab.tabelle.indexWidget(tab.tabelle.currentIndex()) is not None
    _enter_festhalten(fenster)
    _taste(fenster, QEvent.KeyRelease)
    assert ausgeloest == []


def test_enter_in_der_seitenleiste_wechselt_nur_die_ansicht(fenster_mit_daten, qtbot):
    fenster = fenster_mit_daten
    with qtbot.waitActive(fenster):
        fenster.activateWindow()
    rahmen = fenster.rahmen
    for schluessel in ("teilnehmer", "web", "hilfe"):
        rahmen.oeffnen(schluessel)
        ausgeloest = _enter_zaehlen(rahmen.aktuelle_ansicht().findChildren(QPushButton))
        rahmen.oeffnen("ueberblick")
        rahmen.seitenleiste.knopf(schluessel).setFocus(Qt.TabFocusReason)
        _enter_festhalten(fenster)
        _taste(fenster, QEvent.KeyRelease)
        assert rahmen.aktueller_schluessel() == schluessel and ausgeloest == []


def test_enter_in_einem_eingabefeld_loest_keinen_knopf_aus(qtbot):
    """Auch nicht, wenn das Feld den Fokus mit Enter an einen Knopf weitergibt."""
    fenster = QMainWindow()
    qtbot.addWidget(fenster)
    mitte = QWidget()
    feld, knopf = QLineEdit(), QPushButton("Speichern")
    layout = QVBoxLayout(mitte)
    layout.addWidget(feld)
    layout.addWidget(knopf)
    fenster.setCentralWidget(mitte)
    enter_loest_knopf_aus(fenster)
    ausgeloest = []
    knopf.clicked.connect(lambda *_: ausgeloest.append(1))
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    feld.setFocus()
    qtbot.keyClick(feld, Qt.Key_Return)
    feld.returnPressed.connect(lambda: knopf.setFocus())
    qtbot.keyClick(feld, Qt.Key_Return)
    assert fenster.focusWidget() is knopf and ausgeloest == []
    qtbot.keyClick(knopf, Qt.Key_Return, Qt.ControlModifier)
    assert ausgeloest == []
    qtbot.keyClick(knopf, Qt.Key_Return)
    assert ausgeloest == [1]


@pytest.mark.parametrize("breite", [1093, 1500])
def test_teilnehmer_loeschen_per_enter_fragt_mit_vorgabe_nein(fenster_mit_daten, qtbot, monkeypatch, breite):
    """Schmal steht „Löschen“ unter „Mehr“, breit als eigener Knopf daneben."""
    fenster = fenster_mit_daten
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    fenster.rahmen.oeffnen("teilnehmer")
    tab = fenster.teilnehmer_tab
    tab.tabelle.selectRow(0)
    fragen = []
    monkeypatch.setattr("app.QMessageBox.question", lambda *a, **_k: fragen.append(a) or QMessageBox.No)
    fenster.resize(breite, 728)
    qtbot.wait(20)
    assert tab.loeschen_btn.isVisible() == (breite == 1500)
    if tab.loeschen_btn.isVisible():
        tab.loeschen_btn.setFocus()
        qtbot.keyClick(tab.loeschen_btn, Qt.Key_Return)
    else:
        menue = tab.zeile_mehr.menu()
        tab.zeile_mehr.setFocus()
        qtbot.keyClick(tab.zeile_mehr, Qt.Key_Return)
        assert menue.isVisible() and fragen == []
        menue.setActiveAction(next(a for a in menue.actions() if a.text() == "Löschen"))
        qtbot.keyClick(menue, Qt.Key_Return)  # im offenen Menü gehört Enter dem Eintrag
        assert not menue.isVisible()
    assert len(fragen) == 1 and fragen[0][4] == QMessageBox.No
    assert tab.tabelle.rowCount() == 3


@pytest.mark.parametrize("name, fabrik", [
    ("neuer Termin", lambda: VeranstaltungsDialog(None)),
    ("Termindaten", lambda: VeranstaltungsDialog(vorbelegung={"verein": "SV", "datum": "2026-11-14"}, bearbeiten=True)),
    ("Teilnehmer", lambda: TeilnehmerDialog(vergebene_nummern=set(), mit_naechstem=True)),
])
def test_enter_in_den_grossen_dialogen(qtbot, name, fabrik):
    """Enter löst den fokussierten Knopf aus, im Eingabefeld weiter „OK“ bzw. „Speichern“; nur der ist dunkel."""
    dialog = fabrik()
    qtbot.addWidget(dialog)
    with qtbot.waitActive(dialog):  # nur im aktiven Fenster macht Qt den fokussierten Knopf zum Standardknopf
        dialog.show()
        dialog.activateWindow()
    knoepfe = [k for k in dialog.findChildren(QPushButton) if k.isVisible() and k.isEnabled()]
    (haupt,) = [k for k in knoepfe if k.isDefault()]
    assert haupt.text() in ("OK", "Speichern") and len(knoepfe) >= 4
    for box in dialog.findChildren(QDialogButtonBox):
        box.blockSignals(True)
    ausgeloest = _enter_zaehlen(knoepfe)
    for knopf in knoepfe:
        ausgeloest.clear()
        knopf.setFocus(Qt.TabFocusReason)
        assert [k for k in knoepfe if k.isDefault()] == [haupt], knopf.text()
        qtbot.keyClick(knopf, Qt.Key_Return)
        assert ausgeloest == [knopf], knopf.text()
    feld = dialog.nachname if name == "Teilnehmer" else dialog.verein
    ausgeloest.clear()
    feld.setFocus()
    qtbot.keyClick(feld, Qt.Key_Return)
    assert ausgeloest == [haupt] and dialog.isVisible()
