"""GUI-Tests: Häufiges steht bei genug Platz als eigener Knopf da, sonst unter „Mehr“ (UX-Test 24.12.2026):
„Startnummer tauschen…“ und „Löschen“ in Teilnehmer, „Prüfungsblock hinzufügen…“ und „Pause…“ im Zeitplan.

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import sys

import pytest
from PySide6.QtCore import QEvent, QObject, QPoint, QRect
from PySide6.QtWidgets import QApplication, QPushButton

import db
from app import HauptFenster
from db import set_veranstaltung
from desktop_bausteine import MehrKnopf
from desktop_gemeinsam import _kontextmenue_bauen
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _lesefolge, _tab_folge

GROESSEN = [(1280, 690), (1366, 728), (1540, 824), (1920, 1040)]
STUFEN = ["normal", "gross", "sehr_gross"]


@pytest.fixture
def fenster(qtbot, termin, darstellung_speicher):
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt")
    arten = [("DK", None, 1), ("ED", "Trümmerfeld", 2), ("ED", "Flächensuche", 3)]
    for nr in range(1, 13):
        art, disziplin, stufe = arten[nr % 3]
        _teilnehmer_anlegen(conn, nachname=f"Muster{nr}", vorname="Kim", startnummer=nr, art=art, stufe=stufe,
                            disziplin=disziplin, rufname_hund=f"Hund{nr}")
    f = HauptFenster(conn, pfad)
    qtbot.addWidget(f)
    f._an_bildschirm_anpassen = lambda: None
    f.resize(1366, 728)
    f.show()
    return f


def _groesse(qtbot, fenster, breite, hoehe):
    fenster.resize(breite, hoehe)
    qtbot.wait(20)


def _groesse_haelt(fenster, breite, hoehe) -> bool:
    """Unter Windows begrenzt das System ein Fenster auf den Bildschirm, erst im nächsten Durchlauf."""
    fenster.resize(breite, hoehe)
    if QApplication.platformName() == "offscreen":
        return True
    QApplication.processEvents()
    return (fenster.width(), fenster.height()) == (breite, hoehe)


def _einmal_erreichbar(knopf: QPushButton, mehr: MehrKnopf) -> bool:
    """Genau eines von beiden: als Knopf zu sehen oder ein Eintrag im sichtbaren „Mehr“."""
    mehr._fuellen()
    eintraege = [a.text() for a in mehr.menu().actions()].count(knopf.text())
    return mehr.isVisible() and eintraege + knopf.isVisible() == 1


def _sichtbare(wurzel, *knoepfe):
    return [k for k in knoepfe if k.isVisibleTo(wurzel)]


# --- Teilnehmer -------------------------------------------------------------------------------------


def _teilnehmer(fenster):
    fenster.rahmen.oeffnen("teilnehmer")
    tab = fenster.teilnehmer_tab
    tab.tabelle.selectRow(2)
    return tab


def test_loeschen_und_tauschen_offen_wenn_platz_ist(qtbot, fenster):
    tab = _teilnehmer(fenster)
    offen = {}
    for groesse in GROESSEN:
        _groesse(qtbot, fenster, *groesse)
        offen[groesse[0]] = [k.text() for k in _sichtbare(tab, tab.loeschen_btn, tab.tauschen_btn)]
    assert offen[1366] == ["Löschen"]  # für beide fehlte dem Text der Zeile der Platz
    assert offen[1920] == ["Löschen", "Startnummer tauschen…"]
    if sys.platform == "win32":  # in der Linux-CI reicht der Platz bei 1540 nicht
        assert offen[1540] == offen[1920]
    reihe = _lesefolge(tab.fuss, [k for k in tab.fuss.aktionen._eintraege if k.isVisible()])
    assert reihe == [tab.bearbeiten_btn, tab.bezahlt_btn, tab.teilnahme_btn, tab.tauschen_btn, tab.zeile_mehr,
                     tab.loeschen_btn]
    assert [w for w in _tab_folge(tab) if w in reihe] == reihe  # Tab-Taste wie auf dem Bildschirm


@pytest.mark.parametrize("stufe", STUFEN)
def test_teilnehmer_genau_einmal_erreichbar_und_ohne_pendeln(qtbot, fenster, stufe):
    tab = _teilnehmer(fenster)
    fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
    qtbot.wait(30)
    knoepfe = (tab.loeschen_btn, tab.tauschen_btn)
    stand: dict[int, tuple] = {}
    for breite in (*range(1280, 1921, 40), 1366, 1540, *range(1920, 1279, -40), 1540, 1366):
        if not _groesse_haelt(fenster, breite, 728):
            continue
        for durchlauf in range(3):  # schon beim ersten Zeichnen richtig, und es bleibt dabei
            jetzt = tuple(k.isVisible() for k in knoepfe), tab.fuss.height()
            assert jetzt == stand.setdefault(breite, jetzt), (breite, durchlauf)
            assert all(_einmal_erreichbar(k, tab.zeile_mehr) for k in knoepfe), breite
            leiste = [k for k in tab.fuss.aktionen._eintraege if k.isVisible()]
            flaechen = [QRect(k.mapTo(tab.fuss, QPoint(0, 0)), k.size()) for k in leiste]
            assert all(tab.fuss.rect().contains(f) for f in flaechen), breite
            assert not any(a.intersects(b) for i, a in enumerate(flaechen) for b in flaechen[i + 1:]), breite
            assert all(k.width() >= k.sizeHint().width() for k in leiste), breite
            QApplication.processEvents()
        if any(jetzt[0]):  # mit offenen Knöpfen bleibt es bei einer Zeile und genug Text
            assert len({f.top() for f in flaechen}) == 1
            assert tab.fuss.text_label.width() >= 40 * tab.fuss.fontMetrics().averageCharWidth()


def test_leiste_haengt_nicht_an_der_auswahl(qtbot, fenster):
    """Mit mehreren Zeilen ist „Startnummer tauschen…“ gesperrt, bleibt aber an seinem Platz."""
    tab = _teilnehmer(fenster)
    _groesse(qtbot, fenster, 1920, 1040)
    lage = [k.geometry() for k in tab.fuss.aktionen._eintraege]
    tab.tabelle.selectAll()
    qtbot.wait(20)
    assert not tab.tauschen_btn.isEnabled() and tab.tauschen_btn.isVisible()
    assert [k.geometry() for k in tab.fuss.aktionen._eintraege] == lage


def test_tastatur_geht_mit_ins_menue(qtbot, fenster):
    tab = _teilnehmer(fenster)
    fenster.activateWindow()
    _groesse(qtbot, fenster, 1920, 1040)
    tab.tauschen_btn.setFocus()
    assert fenster.focusWidget() is tab.tauschen_btn
    _groesse(qtbot, fenster, 1366, 728)
    assert fenster.focusWidget() is tab.zeile_mehr
    _groesse(qtbot, fenster, 1920, 1040)
    assert tab.tauschen_btn.isVisible() and fenster.focusWidget() is tab.zeile_mehr


def test_rechtsklickmenue_bleibt_gleich(qtbot, fenster, monkeypatch):
    menues = []

    def merken(*args):
        menue = _kontextmenue_bauen(*args)
        menues.append([(a.text(), a.isEnabled(), a.isSeparator()) for a in menue.actions()])
        menue.exec = lambda *_a: None
        return menue

    monkeypatch.setattr("desktop_gemeinsam._kontextmenue_bauen", merken)
    tab = _teilnehmer(fenster)
    for breite in (1100, 1920):
        _groesse(qtbot, fenster, breite, 728)
        tab.tabelle.customContextMenuRequested.emit(tab.tabelle.visualItemRect(tab.tabelle.item(2, 1)).center())
    assert menues[0] == menues[1]
    texte = [text for text, *_rest in menues[0]]
    assert texte.count("Löschen") == texte.count("Startnummer tauschen…") == 1


# --- Zeitplan ---------------------------------------------------------------------------------------


def _zeitplan(qtbot, fenster, richter: int):
    conn = fenster.conn
    ids = [db.add_zeitplan_richter(conn, f"Richterin {i}") for i in range(1, richter + 1)]
    db.automatische_zeitplan_verteilung(conn, ids, 10)
    fenster.rahmen.oeffnen("zeitplan")
    qtbot.wait(30)
    return fenster.zeitplan_tab


def _reihen(tab):
    """Je Spalte (Prüfungsblock, Pause, Mehr)."""
    return [(k._block, k._pause, k._mehr) for k in tab._spaltenknoepfe]


def _offen(tab) -> bool:
    staende = {k.isVisible() for block, pause, _mehr in _reihen(tab) for k in (block, pause)}
    assert len(staende) == 1  # alle Spalten gleich
    return staende.pop()


def test_zeitplan_knoepfe_offen_bei_zwei_richtern(qtbot, fenster):
    tab = _zeitplan(qtbot, fenster, 2)
    assert _offen(tab)
    block, pause, mehr = _reihen(tab)[0]
    assert (block.text(), pause.text(), pause.accessibleName()) == (
        "Prüfungsblock hinzufügen…", "Pause…", "Pause hinzufügen…")
    spalte = tab._spalten[0][0]
    for knopf in (block, pause):
        assert knopf.width() >= knopf.sizeHint().width()
        assert spalte.contentsRect().contains(QRect(knopf.mapTo(spalte, QPoint(0, 0)), knopf.size()))
    folge = [w for w in _tab_folge(spalte) if w in (mehr, block, pause, tab._listen[0])]
    assert folge == [mehr, block, pause, tab._listen[0]]


def test_zeitplan_drei_richter_auf_dem_laptop_behalten_ihre_spalten(qtbot, fenster):
    """Dort bleibt alles unter „Mehr“; Breite und Höhe der Spalten wie vorher (Marco 24.12.2026)."""
    tab = _zeitplan(qtbot, fenster, 3)
    assert not _offen(tab)
    kopf, liste = _reihen(tab)[0][2], tab._listen[0]
    unter_kopf = kopf.mapTo(tab, QPoint(0, kopf.height())).y()
    assert liste.mapTo(tab, QPoint(0, 0)).y() - unter_kopf <= 12  # keine leere Zeile dazwischen
    if _groesse_haelt(fenster, 1920, 1040):
        qtbot.wait(20)
        assert _offen(tab)


@pytest.mark.parametrize("stufe", STUFEN)
@pytest.mark.parametrize("richter", [1, 2, 3, 4])
def test_zeitplan_genau_einmal_erreichbar_und_ohne_pendeln(qtbot, fenster, richter, stufe):
    fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
    tab = _zeitplan(qtbot, fenster, richter)
    stand: dict[tuple, tuple] = {}
    wege = [*GROESSEN, *((b, 728) for b in range(1300, 1901, 60)), *reversed(GROESSEN),
            *((1366, h) for h in range(600, 901, 25)), *((1366, h) for h in range(900, 599, -25)), *GROESSEN]
    for groesse in wege:
        if not _groesse_haelt(fenster, *groesse):
            continue
        verlauf = []
        for _ in range(5):
            verlauf.append(_offen(tab))
            QApplication.processEvents()
        # Brechen Texte darüber anders um (offscreen nur bei „Sehr groß“), steht ihre Höhe erst einen Durchlauf später
        # fest; auch dann höchstens ein Wechsel, nie hin und zurück.
        einer = stufe == "sehr_gross" or QApplication.platformName() != "offscreen"
        assert sum(a != b for a, b in zip(verlauf, verlauf[1:])) <= einer, (groesse, verlauf)
        for durchlauf in range(3):
            jetzt = _offen(tab), tuple(s[0].width() for s in tab._spalten)
            assert jetzt == stand.setdefault(groesse, jetzt), (groesse, durchlauf)
            for block, pause, mehr in _reihen(tab):
                assert _einmal_erreichbar(block, mehr) and _einmal_erreichbar(pause, mehr), groesse
                if jetzt[0]:
                    innen = block.parentWidget().rect()
                    assert innen.contains(block.geometry()) and innen.contains(pause.geometry()), groesse
            QApplication.processEvents()


def test_zeitplan_spalten_nicht_breiter_durch_die_knoepfe(qtbot, fenster):
    """Die Knopfzeile ändert nichts an Breite und Anordnung der Spalten, nur die Liste darunter wird kürzer."""
    tab = _zeitplan(qtbot, fenster, 2)
    assert _offen(tab)
    breiten = [(s[0].width(), s[0].height(), s[2], s[3]) for s in tab._spalten]
    hoehe = tab._listen[0].height()
    for reihe in tab._spaltenknoepfe:
        reihe.zeigen(False)
    tab._spalten_layout.activate()
    QApplication.processEvents()
    tab._spalten = [tab._spalte_messen(box, knopf) for box, knopf, *_rest in tab._spalten]
    QApplication.processEvents()
    assert [(s[0].width(), s[0].height(), s[2], s[3]) for s in tab._spalten] == breiten
    assert 0 < tab._listen[0].height() - hoehe <= 45


def test_neuaufbau_flackert_nicht(qtbot, fenster):
    """Beim Neuaufbau der Spalten entstehen die Knöpfe gleich am richtigen Platz."""
    tab = _zeitplan(qtbot, fenster, 2)

    class Zaehler(QObject):
        gezeigt = 0

        def eventFilter(self, obj, event):  # noqa: N802
            if event.type() == QEvent.Paint and isinstance(obj, QPushButton) and obj.text() == "Pause hinzufügen…":
                self.gezeigt += 1
            return False

    zaehler = Zaehler()
    QApplication.instance().installEventFilter(zaehler)
    try:
        for _ in range(3):
            tab.aktualisieren()
            assert _offen(tab)
            qtbot.wait(20)
    finally:
        QApplication.instance().removeEventFilter(zaehler)
    assert zaehler.gezeigt == 0
    fenster.activateWindow()
    _reihen(tab)[0][0].setFocus()
    _groesse(qtbot, fenster, 1366, 600)
    assert not _offen(tab) and fenster.focusWidget() is _reihen(tab)[0][2]
