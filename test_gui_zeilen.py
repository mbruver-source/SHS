"""GUI-Tests: Zeilenhöhe der Tabellen, „Einstellungen“ → „Zeilen“ Normal oder Kompakt (Marco 24.12.2026).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import gc

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QColor, QFontMetrics, QImage, QPainter
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem

import desktop_darstellung
from app import HauptFenster, StartDialog
from db import eintragen_ergebnis, set_veranstaltung
from desktop_darstellung import _darstellung_anwenden
from desktop_rangliste import NAME
from gui_hilfen import *  # noqa: F401,F403

GROESSEN = [(1280, 690), (1366, 728), (1540, 824), (1920, 1040)]
STUFEN = ["normal", "gross", "sehr_gross"]


@pytest.fixture
def fenster(qtbot, termin, darstellung_speicher):
    """40 Starts in vier Prüfungen, die ersten 30 mit Ergebnis."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt")
    arten = [("DK", None, 1), ("ED", "Trümmerfeld", 2), ("ED", "Flächensuche", 3), ("ED", "Behältnisstrecke", 1)]
    for nr in range(1, 41):
        art, disziplin, stufe = arten[(nr - 1) // 10]
        tid = _teilnehmer_anlegen(conn, nachname=f"Übergjy{nr}", vorname="Jörg", startnummer=nr, art=art, stufe=stufe,
                                  disziplin=disziplin, rufname_hund=f"Ågypj{nr}", verein="Hundesportverein Jägerburg")
        for eine in ([disziplin] if disziplin else ["Trümmerfeld", "Flächensuche", "Behältnisstrecke"]) * (nr <= 30):
            eintragen_ergebnis(conn, tid, eine, 60 - nr, 30)
    f = HauptFenster(conn, pfad)
    qtbot.addWidget(f)
    f._an_bildschirm_anpassen = lambda: None
    f.resize(1366, 728)
    f.show()
    yield f
    f.ergebnis_tab.tabelle.offenen_editor_beenden(uebernehmen=False)


def _oeffnen(qtbot, fenster, schluessel):
    assert fenster.rahmen.oeffnen(schluessel, rueckfrage=False)
    qtbot.wait(30)
    return fenster.rahmen.ansicht(schluessel)


def _stellen(fenster, stufe):
    fenster.einstellungen_ansicht.zeilen_knoepfe[stufe].click()


def _ganze_zeilen(tabelle) -> int:
    hoehe = tabelle.viewport().height()
    return sum(tabelle.rowViewportPosition(r) >= 0
               and tabelle.rowViewportPosition(r) + tabelle.rowHeight(r) <= hoehe for r in range(tabelle.rowCount()))


def test_einstellung_wirkt_sofort_und_bleibt_gespeichert(qtbot, fenster, darstellung_speicher, monkeypatch):
    knoepfe = fenster.einstellungen_ansicht.zeilen_knoepfe
    assert [(k.text(), k.isChecked()) for k in knoepfe.values()] == [("Normal", True), ("Kompakt", False)]
    teilnehmer, ergebnis = fenster.teilnehmer_tab.tabelle, fenster.ergebnis_tab.tabelle
    rangliste = _oeffnen(qtbot, fenster, "rangliste").karten["Trümmer LK 2"].tabelle
    _oeffnen(qtbot, fenster, "ergebnisse")  # erst angezeigt hat die Tabelle ihre Schrift
    _oeffnen(qtbot, fenster, "einstellungen")
    tabellen = (teilnehmer, ergebnis, rangliste)
    vorher = [t.rowHeight(0) for t in tabellen]
    schrift = [t.font().pointSizeF() for t in tabellen]
    monkeypatch.setattr(fenster.teilnehmer_tab, "aktualisieren", lambda *_a: pytest.fail("neu geladen"))

    knoepfe["kompakt"].click()
    assert darstellung_speicher["zeilen"] == "kompakt"
    assert all(t.rowHeight(0) < alt for t, alt in zip(tabellen, vorher))
    assert [t.font().pointSizeF() for t in tabellen] == schrift

    knoepfe["normal"].click()
    assert darstellung_speicher["zeilen"] == "normal"
    assert [t.rowHeight(0) for t in tabellen] == vorher


def test_gespeicherte_zeilen_und_unbekannter_wert(monkeypatch):
    """Speichern und Lesen über QSettings (conftest.py lenkt sie um)."""
    try:
        assert desktop_darstellung._gespeicherte_zeilen_lesen() == "normal"
        for wert, erwartet in (("kompakt", "kompakt"), ("winzig", "normal"), (7, "normal")):
            desktop_darstellung._zeilen_speichern(wert)
            assert desktop_darstellung._gespeicherte_zeilen_lesen() == erwartet
    finally:
        desktop_darstellung._zeilen_speichern("normal")


def test_kompakt_gilt_beim_start(qtbot, termin, darstellung_speicher):
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Anders", startnummer=1)
    darstellung_speicher["zeilen"] = "kompakt"
    _darstellung_anwenden(QApplication.instance())
    f = HauptFenster(conn, pfad)
    qtbot.addWidget(f)
    f.show()
    assert f.einstellungen_ansicht.zeilen_knoepfe["kompakt"].isChecked()
    hoehe = f.teilnehmer_tab.tabelle.fontMetrics().height()
    assert f.teilnehmer_tab.tabelle.rowHeight(0) == hoehe + 10


def test_zwoelf_teilnehmer_auf_dem_laptop(qtbot, fenster):
    tabelle = _oeffnen(qtbot, fenster, "teilnehmer").tabelle
    assert fenster.height() == 728
    normal = _ganze_zeilen(tabelle)
    _stellen(fenster, "kompakt")
    qtbot.wait(20)
    assert _ganze_zeilen(tabelle) >= 12 > normal
    assert tabelle.rowHeight(0) >= 24  # noch gut zu treffen; die Schrift ist unter Windows flacher


@pytest.mark.parametrize("stufe", STUFEN)
def test_mehr_zeilen_in_jeder_groesse(qtbot, fenster, stufe):
    fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
    for ansicht in ("teilnehmer", "ergebnisse"):
        tab = _oeffnen(qtbot, fenster, ansicht)
        for groesse in GROESSEN:
            zeilen = {}
            for wahl in ("normal", "kompakt"):
                _stellen(fenster, wahl)
                fenster.resize(*groesse)
                qtbot.wait(20)
                zeilen[wahl] = _ganze_zeilen(tab.tabelle)
                assert not _abgeschnitten(tab), (ansicht, groesse, wahl)
            assert zeilen["kompakt"] >= zeilen["normal"], (ansicht, groesse, zeilen)
            if ansicht == "teilnehmer":
                assert zeilen["kompakt"] >= 1.4 * zeilen["normal"], (groesse, zeilen)


@pytest.mark.parametrize("stufe", STUFEN)
def test_kompakt_rollt_nie_eher_quer_als_normal(qtbot, termin, darstellung_speicher, stufe):
    """„Nachname, Vorname“ in einer Zeile braucht Breite; quer rollen soll dafür niemand."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", datum="2027-03-13")
    namen = [("Schmidt", "Anna"), ("Hoffmann", "Alexander"), ("Müller-Lüdenscheid", "Katharina"), ("Wagner", "Jens"),
             ("Zimmermann", "Christiane")]
    for nr, (nachname, vorname) in enumerate(namen * 4):  # mehrere Hunde je Person: dazu ein Symbol am Namen
        _teilnehmer_anlegen(conn, nachname=nachname, vorname=vorname, startnummer=nr + 1,
                            rufname_hund=("Asta", "Bolle", "Cassiopeia")[nr % 3], verein="HSV Musterstadt e.V.",
                            disziplin="Behältnisstrecke", stufe=1)
    f = HauptFenster(conn, pfad)
    qtbot.addWidget(f)
    f._an_bildschirm_anpassen = lambda: None
    f.show()
    f.einstellungen_ansicht.schrift_knoepfe[stufe].click()
    tabelle = _oeffnen(qtbot, f, "teilnehmer").tabelle
    kopf = tabelle.horizontalHeader()
    for groesse in GROESSEN:
        ueberhang, name = {}, {}
        for wahl in ("normal", "kompakt"):
            _stellen(f, wahl)
            f.resize(*groesse)
            qtbot.wait(20)
            ueberhang[wahl] = max(0, kopf.length() - tabelle.viewport().width())
            name[wahl] = kopf.sectionSize(1)
        assert ueberhang["kompakt"] <= ueberhang["normal"], (groesse, ueberhang)
        assert name["kompakt"] >= name["normal"], (groesse, name)
        if stufe != "sehr_gross" or groesse[0] > 1366:
            assert ueberhang["kompakt"] == 0, (groesse, ueberhang)


def test_gekuerzter_name_zeigt_drei_punkte_und_den_ganzen_namen(qtbot, fenster):
    """Auch wenn für den Vornamen gar kein Platz mehr ist, sagt „…“, dass etwas fehlt."""
    tabelle = _oeffnen(qtbot, fenster, "teilnehmer").tabelle
    _stellen(fenster, "kompakt")
    index = tabelle.model().index(0, 1)
    nachname = QFontMetrics(tabelle.font()).horizontalAdvance(tabelle.item(0, 1).text())
    gezeichnet = []
    delegate = tabelle.itemDelegate()
    echt = type(delegate)._zeile

    def _zeile(maler, r, text, schrift, farbe, waagrecht):
        gezeichnet.append(QFontMetrics(schrift).elidedText(text, Qt.ElideRight, r.width()))
        echt(maler, r, text, schrift, farbe, waagrecht)

    delegate._zeile = _zeile
    try:
        for breite in range(nachname - 20, 3 * nachname, 3):
            tabelle.setColumnWidth(1, breite)
            gezeichnet.clear()
            _tinte(tabelle, 0, 1, tabelle.rowHeight(0))
            ganz = "".join(gezeichnet)
            assert ganz == "Übergjy1, Jörg" or "…" in ganz, (breite, ganz)
            option = QStyleOptionViewItem()
            tabelle.initViewItemOption(option)
            hinweis = delegate.gekuerzter_text(tabelle, option, index)
            assert ("Übergjy1<br>Jörg" in hinweis) or "…" not in ganz, (breite, ganz, hinweis)
    finally:
        del delegate._zeile


def _tinte(tabelle, zeile, spalte, hoehe) -> int:
    """Zahl der dunklen Bildpunkte einer Zelle, gezeichnet in `hoehe`."""
    index = tabelle.model().index(zeile, spalte)
    option = QStyleOptionViewItem()
    option.initFrom(tabelle)
    option.font, option.fontMetrics, option.widget = tabelle.font(), tabelle.fontMetrics(), tabelle
    option.rect = QRect(0, 10, tabelle.columnWidth(spalte), hoehe)
    bild = QImage(option.rect.width(), hoehe + 20, QImage.Format_RGB32)
    bild.fill(QColor("white"))
    maler = QPainter(bild)
    tabelle.itemDelegateForIndex(index).paint(maler, option, index)
    maler.end()
    return sum(bild.pixelColor(x, y).lightness() < 150 for x in range(bild.width()) for y in range(bild.height()))


@pytest.mark.parametrize("stufe", STUFEN)
def test_kompakt_schneidet_keinen_text_ab(qtbot, fenster, stufe):
    """Dieselbe Zelle in einer viel höheren Zeile zeigt nicht mehr Schrift: Unterlängen und Umlautpunkte sind ganz da."""
    fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
    _stellen(fenster, "kompakt")
    teilnehmer = _oeffnen(qtbot, fenster, "teilnehmer").tabelle
    karte = _oeffnen(qtbot, fenster, "rangliste").karten["Trümmer LK 2"].tabelle
    ergebnis = _oeffnen(qtbot, fenster, "ergebnisse").tabelle
    for tabelle, spalten in ((teilnehmer, (0, 1, 3, 4, 5)), (karte, range(karte.columnCount()))):
        for spalte in spalten:
            assert _tinte(tabelle, 2, spalte, tabelle.rowHeight(2)) == _tinte(tabelle, 2, spalte, 120), spalte
    # Zwei Zeilen übereinander dürfen sich an einzelnen Bildpunkten berühren, mehr nicht.
    eng, weit = (_tinte(ergebnis, 2, 1, h) for h in (ergebnis.rowHeight(2), 120))
    assert weit - eng <= 0.02 * weit


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_kompakt_bleibt_bei_design_und_schriftwechsel(qtbot, fenster, design):
    _stellen(fenster, "kompakt")
    einstellungen = fenster.einstellungen_ansicht
    einstellungen.design_knoepfe[design].click()
    tabelle = _oeffnen(qtbot, fenster, "teilnehmer").tabelle
    einstellungen.schrift_knoepfe["gross"].click()
    qtbot.wait(20)
    assert tabelle.rowHeight(0) == tabelle.fontMetrics().height() + 10
    _stellen(fenster, "normal")
    assert tabelle.rowHeight(0) == 2 * tabelle.fontMetrics().height() + 8


def test_keine_speicherbereinigung_waehrend_qt_umgestaltet(qtbot, fenster, monkeypatch):
    """Sonst löst Python geschlossene Fenster auf, während Qt über alle Widgets geht: Absturz unter Windows."""
    laeuft = []
    echt = desktop_darstellung._klassenschriften_angleichen
    monkeypatch.setattr(desktop_darstellung, "_klassenschriften_angleichen",
                        lambda app: (laeuft.append(gc.isenabled()), echt(app)))
    fenster.einstellungen_ansicht.design_knoepfe["dunkel"].click()
    assert laeuft == [False]
    assert gc.isenabled()


def test_speicherbereinigung_laeuft_nach_einem_fehler_beim_designwechsel_weiter(qtbot, fenster, monkeypatch):
    def kaputt(_app):
        raise RuntimeError("Fehler beim Umgestalten")

    monkeypatch.setattr(desktop_darstellung, "_klassenschriften_angleichen", kaputt)
    try:
        with pytest.raises(RuntimeError):
            _darstellung_anwenden(QApplication.instance())
        assert gc.isenabled()
    finally:
        gc.enable()


def test_auswahl_und_rollstand_bleiben_in_teilnehmer(qtbot, fenster):
    tabelle = _oeffnen(qtbot, fenster, "teilnehmer").tabelle
    tabelle.setCurrentCell(24, 0)
    tabelle.scrollToItem(tabelle.item(24, 0), tabelle.ScrollHint.PositionAtCenter)
    qtbot.wait(20)
    vorher = tabelle.rowViewportPosition(24)
    for sichtbar in (True, False):  # im zweiten Hauptfenster offen oder hinter den Einstellungen
        if not sichtbar:
            _oeffnen(qtbot, fenster, "einstellungen")
        for wahl in ("kompakt", "normal"):
            _stellen(fenster, wahl)
            assert abs(tabelle.rowViewportPosition(24) - vorher) <= 2, (sichtbar, wahl)
            assert [i.row() for i in tabelle.selectionModel().selectedRows()] == [24]
    _oeffnen(qtbot, fenster, "teilnehmer")
    assert abs(tabelle.rowViewportPosition(24) - vorher) <= 2
    tabelle.setCurrentCell(0, 0)
    tabelle.verticalScrollBar().setValue(20 * tabelle.rowHeight(0))  # gewählte Zeile nicht zu sehen
    _stellen(fenster, "kompakt")
    assert tabelle.rowAt(1) == 20


def test_offenes_feld_und_ungespeichertes_bleiben_stehen(qtbot, fenster):
    tab = _oeffnen(qtbot, fenster, "ergebnisse")
    tab.punkte_eintragen(1, "Flächensuche", suche=41)
    feld = tab.zelle_bearbeiten(20, "Flächensuche", "suche")
    qtbot.keyClick(feld, Qt.Key_A, Qt.ControlModifier)
    qtbot.keyClicks(feld, "99")
    assert tab.feld_hinweis.isVisible()
    lage = tab.tabelle.rowViewportPosition(20)
    for wahl in ("kompakt", "normal"):
        _stellen(fenster, wahl)
        assert tab.tabelle.indexWidget(tab.tabelle.currentIndex()) is feld and feld.text() == "99"
        assert abs(tab.tabelle.rowViewportPosition(20) - lage) <= 2
        zelle = tab.tabelle.visualRect(tab.tabelle.currentIndex())
        assert zelle.contains(feld.geometry()) and feld.height() >= feld.fontMetrics().height() + 4
        assert tab.feld_hinweis.isVisible()
        assert abs(tab.feld_hinweis.geometry().center().y() - zelle.center().y()) <= 6
    tab.tabelle.offenen_editor_beenden(uebernehmen=False)
    assert tab.zeile_ungespeichert(1) and tab.punkte(1, "Flächensuche")[0] == "41"


def test_auswahl_und_rollstand_bleiben_in_der_rangliste(qtbot, fenster):
    tab = _oeffnen(qtbot, fenster, "rangliste")
    tabelle = tab.karten["Fläche LK 3"].tabelle
    tabelle.setCurrentCell(4, NAME)
    qtbot.wait(20)
    balken = tab.karten_bereich.verticalScrollBar()

    def lage():
        return tabelle.viewport().mapTo(tab.karten_bereich.viewport(), QPoint(0, tabelle.rowViewportPosition(4))).y()

    balken.setValue(balken.value() + lage() - 260)  # darunter bleibt auch bei Kompakt genug zum Rollen
    vorher = lage()
    assert balken.value() > 0
    for wahl in ("kompakt", "normal"):
        _oeffnen(qtbot, fenster, "einstellungen")
        _stellen(fenster, wahl)
        assert _oeffnen(qtbot, fenster, "rangliste") is tab
        assert abs(lage() - vorher) <= 2, wahl
        assert tabelle.currentRow() == 4


def test_startfenster_und_einstellungen_als_fenster(qtbot, tmp_path, darstellung_speicher, monkeypatch):
    """Auch ohne geöffneten Termin wählbar; die Terminliste folgt."""
    from desktop_einstellungen import EinstellungenDialog
    from test_gui_start import TERMINE
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path)
    monkeypatch.setattr("desktop_start.liste_termine", lambda: list(TERMINE))
    dialog = EinstellungenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    assert not _abgeschnitten(dialog)
    start = StartDialog()
    qtbot.addWidget(start)
    start.show()
    assert start.tabelle.rowCount()
    vorher = start.tabelle.rowHeight(0)
    dialog.inhalt.zeilen_knoepfe["kompakt"].click()
    assert start.tabelle.rowHeight(0) < vorher


def test_knoepfe_und_felder_der_abrechnung_bleiben_ganz(qtbot, fenster):
    """Dort bestimmt der Knopf „Quittung“ die Höhe der Zeile, auch beim Umschalten in der offenen Ansicht."""
    set_veranstaltung(fenster.conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt",
                      wertungsrichter_1="Richterin A", wertungsrichter_2="Richter B")
    tab = _oeffnen(qtbot, fenster, "abrechnung")
    tab.aktualisieren()
    qtbot.wait(30)
    tabelle = tab.tabelle
    assert tabelle.rowCount() == 2
    vorher = tabelle.rowHeight(0)
    for wahl in ("kompakt", "normal"):
        _stellen(fenster, wahl)
        qtbot.wait(20)
        for zeile in range(2):
            knopf = tabelle.cellWidget(zeile, tabelle.columnCount() - 1)
            assert knopf.height() >= knopf.sizeHint().height() and tabelle.rowHeight(zeile) == vorher, wahl
