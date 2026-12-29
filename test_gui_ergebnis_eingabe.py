"""GUI-Tests: Eingabefluss, Rückgängig, Filter und Spaltenmaße der neuen Ansicht „Ergebnisse eintragen“
(desktop_ergebnis_eingabe.py, desktop_ergebnis_aufbau.py; seit 23.12.2026).

Was die Ansicht schon vorher konnte, prüft weiter test_gui_ergebnis.py."""

from __future__ import annotations

import sqlite3
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QAccessible, QFocusEvent, QFont, QFontMetrics, QImage, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QStyleOptionViewItem, QTableWidget

from app import HauptFenster
from db import (
    leistungsklasse_label,
    delete_teilnehmer,
    eintragen_ergebnis,
    ergebnisse_je_teilnehmer,
    get_ergebnis,
    set_veranstaltung,
    setze_ergebnis_status,
    setze_keine_teilnahme,
)
from desktop_demo import DemoTour
from desktop_ergebnis_aufbau import KOPFNAMEN
from desktop_ergebnis_zellen import (
    HUND_SPALTE,
    NAME_SPALTE,
    PRUEFUNG_SPALTE,
    ABBRUCH_KURZTEXTE_ENG,
    _AbbruchDelegate,
    _AbbruchItem,
    _NOTIZ_ROLLE,
    _UNLESBAR_ROLLE,
    _notiz_symbol_rechteck,
    kleine_schrift,
    textbreite,
    zweite_zeile,
)
from desktop_gemeinsam import _ABBRUCH_SPALTE, _DQ_SPALTE, _ERGEBNIS_SPALTEN_JE_DISZIPLIN, _STATUS_SPALTE
from gui_hilfen import *  # noqa: F401,F403


@pytest.fixture
def drei_starts(conn):
    """Nr. 11 Dreikampf, Nr. 12 Trümmerfeld, Nr. 112 Flächensuche (Hund von Nr. 12)."""
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    return conn, [
        _teilnehmer_anlegen(conn, nachname="Dorn", rufname_hund="Asta", startnummer=11, art="DK", disziplin=None),
        _teilnehmer_anlegen(conn, nachname="Esch", rufname_hund="Bolle", startnummer=12, disziplin="Trümmerfeld",
                            chip_nr="276099800000012"),
        _teilnehmer_anlegen(conn, nachname="Esch", rufname_hund="Bolle", startnummer=112, disziplin="Flächensuche",
                            chip_nr="276099800000012"),
    ]


def _offenes_feld(tab):
    return tab.tabelle.indexWidget(tab.tabelle.currentIndex())


def _aktiv(qtbot, tab):
    """Fokus und Tastenkürzel wirken nur im aktiven Fenster."""
    tab.activateWindow()
    qtbot.waitUntil(tab.isActiveWindow, timeout=2000)
    if QApplication.platformName() == "windows" and QApplication.activeWindow() is None:
        pytest.skip("Windows gibt dem Test den Vordergrund nicht, Tastenkürzel wirken dann nicht")


def _suchen(qtbot, tab, text):
    tab.filter_name.setFocus()
    tab.filter_name.selectAll()
    qtbot.keyClicks(tab.filter_name, text)
    qtbot.keyClick(tab.filter_name, Qt.Key_Return)


def _tippen(qtbot, tab, text):
    """Tippt ins offene Punktefeld und drückt Enter."""
    qtbot.keyClicks(_offenes_feld(tab), text)
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)


def _status(tab, zeile):
    return tab.tabelle.item(zeile, _STATUS_SPALTE).text()


# --- Suche, Enter, Punkte, zurück in die Suche ---------------------------------------------------


def test_ablauf_startnummer_enter_punkte_zurueck_zur_suche(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    _suchen(qtbot, tab, "11")  # genau Nr. 11, nicht auch 112
    assert tab.tabelle.currentRow() == tab.zeile_von(dk)
    for wert in ("50", "30", "51", "31", "52", "32"):
        _tippen(qtbot, tab, wert)
    zeile = tab.zeile_von(dk)
    assert [tab.punkte(zeile, d) for d in _ERGEBNIS_SPALTEN_JE_DISZIPLIN] == [("50", "30"), ("51", "31"), ("52", "32")]
    # Nie in die nächste Zeile: Die nächste getippte Startnummer landet in der Suche.
    assert _offenes_feld(tab) is None
    assert QApplication.focusWidget() is tab.filter_name and tab.filter_name.selectedText() == "11"
    qtbot.keyClicks(tab.filter_name, "12")
    qtbot.keyClick(tab.filter_name, Qt.Key_Return)
    assert tab.tabelle.currentRow() == tab.zeile_von(ed)
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("", "")


def test_enter_oeffnet_das_erste_leere_feld_und_ueberspringt_fremde_disziplinen(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    eintragen_ergebnis(conn, dk, "Trümmerfeld", 50, 30)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _suchen(qtbot, tab, "11")
    assert tab.tabelle.currentColumn() == _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Flächensuche"][0]
    # Sind alle Felder voll, beginnt Enter beim ersten; Enter ohne Eingabe lässt den Wert stehen.
    _suchen(qtbot, tab, "12")
    assert _offenes_feld(tab).selectedText() == "40"
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("40", "20")
    assert not tab.hat_ungespeicherte_aenderungen()


def test_enter_in_der_suche_ohne_eindeutigen_offenen_start_meldet_das(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _suchen(qtbot, tab, "Esch")
    assert tab.status_label.text() == "2 Treffer. Bitte die Startnummer eingeben."
    _suchen(qtbot, tab, "999")
    assert tab.status_label.text().startswith("Kein Treffer")
    assert tab.leer_label.isVisible()
    tab.status_setzen(tab.zeile_von(dk), dq=True)
    _suchen(qtbot, tab, "11")
    assert tab.status_label.text().startswith("Punkte gesperrt")
    assert _offenes_feld(tab) is None


def test_enter_auf_markierter_punktezelle_oeffnet_sie(qtbot, drei_starts):
    conn, (_, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.tabelle.setCurrentCell(tab.zeile_von(ed), _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][1])
    qtbot.keyClick(tab.tabelle, Qt.Key_Return)
    assert _offenes_feld(tab).accessibleName() == "Nr. 12 Esch, Trümmerfeld Anzeige, höchstens 40"


# --- Unzulässige Werte ------------------------------------------------------------------------------


@pytest.mark.parametrize("tasten, hinweis", [
    ("65", "Höchstens 60 Punkte. Rücktaste löscht, Esc verwirft."),
    ("4,5", "Nur ganze Punkte von 0 bis 60. Rücktaste löscht, Esc verwirft."),
])
def test_unzulaessiger_wert_bleibt_stehen_bis_er_geloescht_ist(qtbot, drei_starts, tasten, hinweis):
    stehen_bleibt = tasten
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _suchen(qtbot, tab, "11")
    feld = _offenes_feld(tab)
    _tippen(qtbot, tab, tasten)
    assert _offenes_feld(tab) is feld and feld.text() == stehen_bleibt
    assert tab.feld_hinweis.isVisible() and tab.feld_hinweis.text() == hinweis
    qtbot.keyClicks(feld, "30")  # schon für das nächste Feld getippt: ersetzt den Fehler nicht und geht nicht verloren
    qtbot.keyClick(feld, Qt.Key_Return)
    assert _offenes_feld(tab) is feld and feld.text() == stehen_bleibt + "30"
    qtbot.keyClick(feld, Qt.Key_Backspace)
    assert feld.text() == "" and not tab.feld_hinweis.isVisible()
    _tippen(qtbot, tab, "55")
    assert tab.tabelle.item(tab.zeile_von(dk), _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0]).text() == "55"
    assert _offenes_feld(tab) is not feld


def test_hinweis_am_feld_verdeckt_kein_punktefeld(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.resize(1300, 600)
    for disziplin, spalten in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items():
        qtbot.keyClicks(tab.zelle_bearbeiten(tab.zeile_von(dk), disziplin, "suche"), "99")
        assert tab.feld_hinweis.isVisible()
        for zeile in range(tab.zeilenanzahl()):
            for spalte in (s for paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.values() for s in paar):
                assert not tab.feld_hinweis.geometry().intersects(tab.zellrechteck(zeile, spalte)), (disziplin, spalte)
        tab.tabelle.offenen_editor_beenden(uebernehmen=False)
        assert not tab.feld_hinweis.isVisible()


# --- Rückgängig -------------------------------------------------------------------------------------


def test_rueckgaengig_nimmt_den_letzten_wert_zurueck(qtbot, drei_starts):
    conn, (_, ed, _) = drei_starts
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    assert not tab.rueck_btn.isEnabled()
    zeile = tab.zeile_von(ed)
    tab.punkte_eintragen(zeile, "Trümmerfeld", suche=48)
    assert tab.status_label.text() == "Nr. 12: Trümmerfeld Suche 40 → 48."
    assert tab.melde_rueck_btn.isVisible()
    # Strg+Z gilt auch, wenn der Cursor nach dem letzten Feld in der Suche steht.
    tab.filter_name.setFocus()
    tab.filter_name.setText("12")
    qtbot.keyClick(tab.filter_name, Qt.Key_Z, Qt.ControlModifier)
    assert tab.filter_name.text() == "12"
    assert tab.punkte(zeile, "Trümmerfeld") == ("40", "20") and not tab.zeile_ungespeichert(zeile)
    assert not tab.rueck_btn.isEnabled() and not tab.melde_rueck_btn.isVisible()


def test_strg_z_im_naechsten_leeren_feld_nimmt_den_vorigen_wert_zurueck(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    _suchen(qtbot, tab, "11")
    _tippen(qtbot, tab, "50")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Z, Qt.ControlModifier)
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("", "")
    # Mit eigener Eingabe gilt Strg+Z wie gewohnt dem Feld selbst.
    feld = tab.zelle_bearbeiten(tab.zeile_von(dk), "Flächensuche", "suche")
    qtbot.keyClicks(feld, "4")
    qtbot.keyClick(feld, Qt.Key_Z, Qt.ControlModifier)
    assert feld.text() == "" and _offenes_feld(tab) is feld


def test_rueckgaengig_springt_ins_zurueckgenommene_feld(qtbot, drei_starts):
    """Sonst landete die Berichtigung im nächsten Feld."""
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    _suchen(qtbot, tab, "11")
    _tippen(qtbot, tab, "50")
    tab.rueckgaengig()
    suche = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0]
    assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(dk), suche)
    qtbot.keyClicks(tab.tabelle, "4")
    _tippen(qtbot, tab, "1")
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("41", "")


def test_teilweises_speichern_beendet_rueckgaengig(qtbot, drei_starts, monkeypatch):
    """Die Disqualifikation des zurückgezogenen Starts steht schon in der Datenbank, eine Rücknahme nur in der
    Tabelle ließe sie dort stehen."""
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    conn, (dk, ed, zurueck) = drei_starts
    setze_keine_teilnahme(conn, zurueck, True)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(dk), "Trümmerfeld", suche=40)  # unvollständig: wird abgelehnt
    tab.status_setzen(tab.zeile_von(ed), dq="sozialvertraeglichkeit")
    assert tab.rueck_btn.isEnabled()
    tab.alle_speichern()
    assert tab.hat_ungespeicherte_aenderungen()
    assert get_ergebnis(conn, zurueck)["disqualifiziert"]
    assert not tab.rueck_btn.isEnabled()


def test_rueckgaengig_bleibt_wenn_nichts_gespeichert_wurde(qtbot, drei_starts, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: None)
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(dk), "Trümmerfeld", suche=40)
    tab.alle_speichern()
    tab.rueck_btn.click()
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("", "")


def test_sortieren_mit_neuem_datenstand_beendet_rueckgaengig(qtbot, drei_starts):
    """Rückgängig setzt die ganze Zeile zurück und brächte sonst alte Punkte über inzwischen gespeicherte."""
    conn, (dk, _, _) = drei_starts
    eintragen_ergebnis(conn, dk, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(dk), "Flächensuche", suche=41, anzeige=30)
    eintragen_ergebnis(conn, dk, "Trümmerfeld", 55, 35)  # von anderer Stelle
    tab._spalte_geklickt(0)
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("55", "35")
    tab.rueckgaengig()
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("55", "35")
    assert tab.punkte(tab.zeile_von(dk), "Flächensuche") == ("41", "30")


def test_sortieren_behaelt_die_zelle_beim_selben_start(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    spalte = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][1]
    tab.tabelle.setCurrentCell(tab.zeile_von(dk), spalte)
    zeile = tab.zeile_von(dk)
    tab._spalte_geklickt(0)
    if tab.zeile_von(dk) == zeile:
        tab._spalte_geklickt(0)
    assert tab.zeile_von(dk) != zeile
    assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(dk), spalte)


@pytest.mark.parametrize("spalte", [0, _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0], _DQ_SPALTE, _STATUS_SPALTE])
@pytest.mark.parametrize("behalten", [False, True])
def test_neu_laden_behaelt_die_zelle_beim_selben_start(qtbot, drei_starts, spalte, behalten):
    """Die Tabelle entsteht dabei zuerst in der Reihenfolge der Datenbank, danach sortiert."""
    conn, (dk, ed, _) = drei_starts
    eintragen_ergebnis(conn, dk, "Trümmerfeld", 55, 35)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    ziel = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][1]
    for _ in range(2):  # auf- und absteigend
        tab._spalte_geklickt(spalte)
        for tid in (dk, ed):
            tab.tabelle.setCurrentCell(tab.zeile_von(tid), ziel)
            for _ in range(2):
                tab.aktualisieren_eingaben_erhalten() if behalten else tab.aktualisieren()
                assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(tid), ziel)


def test_gesperrte_zelle_waehlt_keinen_fremden_start(qtbot, drei_starts):
    """Der gewählte Start ist inzwischen anderswo disqualifiziert: Die nächste Zahl darf keinen anderen treffen."""
    conn, (dk, ed, _) = drei_starts
    eintragen_ergebnis(conn, dk, "Trümmerfeld", 55, 35)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    spalte = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0]
    tab._spalte_geklickt(spalte)
    tab.tabelle.setCurrentCell(tab.zeile_von(ed), spalte)
    setze_ergebnis_status(conn, ed, True, False, dq_grund="sozialvertraeglichkeit")
    tab.aktualisieren()
    for _ in range(3):
        assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(ed), NAME_SPALTE)
        qtbot.keyClicks(tab.tabelle, "7")
        assert not tab.hat_ungespeicherte_aenderungen()
        tab._spalte_geklickt(spalte)


@pytest.mark.parametrize("gefiltert", [False, True])
@pytest.mark.parametrize("stelle", ["strich", "nummer", "keine", "gesperrt"])
def test_ziffer_auf_einer_festen_zelle_trifft_keinen_fremden_start(qtbot, drei_starts, monkeypatch, stelle, gefiltert):
    """Qts Tippsuche sprang mit „4“ auf den Start mit 45 Punkten, die „1“ danach überschrieb ihn, auch wenn der
    Filter ihn ausblendet. `gesperrt`: Disqualifikation gespeichert, zurückgenommen, Strg+Z."""
    conn, (dk, ed, flaeche) = drei_starts
    for tid in (dk, ed):
        eintragen_ergebnis(conn, tid, "Trümmerfeld", 45, 30)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    spalte, ziel = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0], flaeche
    if stelle == "gesperrt":
        ziel = ed
        setze_ergebnis_status(conn, ed, True, False)
        tab.aktualisieren()
        tab.status_setzen(tab.zeile_von(ed), dq=False)
    if gefiltert:
        tab.filter_name.setText({flaeche: "112", ed: "12"}[ziel])
    tab.tabelle.setFocus()
    if stelle == "keine":
        tab.tabelle.setCurrentCell(-1, -1)
    else:
        tab.tabelle.setCurrentCell(tab.zeile_von(ziel), 0 if stelle == "nummer" else spalte)
    if stelle == "gesperrt":
        qtbot.keyClick(tab.tabelle, Qt.Key_Z, Qt.ControlModifier)
        assert tab.zelle_gesperrt(tab.zeile_von(ed), "Trümmerfeld")
    vorher = tab._gewaehlte_zelle()
    for ziffer in "1" if stelle in ("nummer", "keine") else "41":
        qtbot.keyClicks(QApplication.focusWidget(), ziffer)
        assert tab._gewaehlte_zelle() == vorher and _offenes_feld(tab) is None
    assert not tab.hat_ungespeicherte_aenderungen()
    qtbot.keyClick(tab.tabelle, Qt.Key_S, Qt.ControlModifier)
    assert [get_ergebnis(conn, tid)["suche_truemmerfeld"] for tid in (dk, ed, flaeche)] == [45, 45, None]


def test_neu_laden_ohne_den_gewaehlten_start_hebt_die_auswahl_auf(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.tabelle.setCurrentCell(tab.zeile_von(dk), 1)
    setze_keine_teilnahme(conn, dk, True)
    tab.aktualisieren()
    assert tab.tabelle.currentRow() == -1


def test_sortieren_laesst_den_ausschnitt_stehen(qtbot, conn):
    for nr in range(1, 61):
        _teilnehmer_anlegen(conn, nachname=f"Start{nr:02}", startnummer=nr)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.tabelle.setCurrentCell(0, 1)
    assert tab.tabelle.verticalScrollBar().value() == 0
    for _ in range(2):  # beim zweiten Klick steht Nr. 1 ganz unten
        tab._spalte_geklickt(0)
        qtbot.wait(20)
        assert tab.tabelle.verticalScrollBar().value() == 0


def test_ausgeblendete_zeile_nimmt_keine_eingabe_an(qtbot, drei_starts):
    """„Nur offene“: Nach Strg+S verschwindet die fertige Zeile. Die nächste Startnummer gehört in die Suche und
    darf nicht ungesehen deren Punkte überschreiben."""
    conn, (_, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    tab.chip_offen.setChecked(True)
    editor = tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche")
    qtbot.keyClicks(editor, "50")
    qtbot.keyClick(editor, Qt.Key_Return)
    qtbot.keyClicks(_offenes_feld(tab), "30")
    tab.alle_speichern()
    assert tab.tabelle.isRowHidden(tab.zeile_von(ed))
    assert tab.tabelle.currentRow() == -1
    assert tab.filter_name.hasFocus()
    qtbot.keyClicks(QApplication.focusWidget(), "112")
    assert tab.filter_name.text() == "112"
    tab.alle_speichern()
    e = get_ergebnis(conn, ed)
    assert (e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]) == (50, 30)


def test_suche_hebt_zelle_in_ausgeblendeter_zeile_auf(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.tabelle.setCurrentCell(tab.zeile_von(dk), _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0])
    tab.filter_name.setText("12")
    assert tab.tabelle.currentRow() == -1
    tab.tabelle.setFocus()
    qtbot.keyClicks(tab.tabelle, "4")
    tab.tabelle.offenen_editor_beenden()
    assert tab.punkte(tab.zeile_von(dk), "Trümmerfeld") == ("", "")


def test_rueckgaengig_nach_sortieren_trifft_denselben_start(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(dk), "Flächensuche", suche=41)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche=48)
    tab._spalte_geklickt(0)
    tab._spalte_geklickt(0)  # absteigend: andere Zeilen
    assert tab.rueck_btn.isEnabled()
    tab.rueck_btn.click()
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("", "")
    assert tab.punkte(tab.zeile_von(dk), "Flächensuche") == ("41", "")  # nur eine Ebene


def test_rueckgaengig_einer_dq_ueber_mehrere_starts_samt_getippten_punkten(qtbot, drei_starts):
    conn, (_, ed, zweiter) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 48, 33)
    tab.status_setzen(tab.zeile_von(ed), dq="sozialvertraeglichkeit")
    assert [tab.dq_grund(tab.zeile_von(x)) for x in (ed, zweiter)] == ["sozialvertraeglichkeit"] * 2
    assert tab.status_label.text().startswith("Nr. 12, Nr. 112: Disqualifiziert, ")
    tab.rueck_btn.click()
    assert [tab.dq_grund(tab.zeile_von(x)) for x in (ed, zweiter)] == [None, None]
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("48", "33")
    assert not tab.zelle_gesperrt(tab.zeile_von(ed), "Trümmerfeld")
    assert not tab.zeile_ungespeichert(tab.zeile_von(zweiter))
    tab.alle_speichern(meldungen=False)
    assert get_ergebnis(conn, ed)["suche_truemmerfeld"] == 48 and not get_ergebnis(conn, ed)["disqualifiziert"]


def test_rueckgaengig_einer_dq_ruecknahme_sperrt_wieder(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    zeile = tab.zeile_von(dk)
    tab.punkte_eintragen(zeile, "Trümmerfeld", 48, 33)
    tab.status_setzen(zeile, dq=True)
    tab.status_setzen(zeile, dq=False)
    tab.rueck_btn.click()
    assert tab.status(zeile) == (True, False) and tab.zelle_gesperrt(zeile, "Trümmerfeld")
    tab.status_setzen(zeile, dq=False)  # die getippten Punkte sind weiter gemerkt
    assert tab.punkte(zeile, "Trümmerfeld") == ("48", "33")


def test_nach_speichern_gibt_es_nichts_mehr_zurueckzunehmen(qtbot, drei_starts):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    zeile = tab.zeile_von(dk)
    tab.punkte_eintragen(zeile, "Trümmerfeld", 48, 33)
    tab.status_setzen(zeile, dq=True)
    tab.alle_speichern(meldungen=False)
    assert not tab.rueck_btn.isEnabled()
    tab.rueckgaengig()  # ohne Wirkung
    assert tab.status(zeile) == (True, False) and not tab.hat_ungespeicherte_aenderungen()
    # Rückgängig nach der nächsten Änderung bringt den gespeicherten Stand, nicht alte getippte Punkte.
    tab.status_setzen(zeile, abbruch="krankheit")
    tab.rueck_btn.click()
    assert not tab.hat_ungespeicherte_aenderungen()


def test_verletzung_hund_weist_nur_auf_den_weiteren_start_hin(qtbot, drei_starts):
    """Marco 23.12.2026: Hinweis auf den weiteren Start, keine Automatik."""
    conn, (_, ed, zweiter) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(tab.zeile_von(ed), abbruch="verletzung_hund")
    assert tab.status_label.text().startswith("Nr. 12: Abbruch, Verletzung Hund. Bolle ist noch einmal gemeldet: Nr. 112")
    assert tab.status(tab.zeile_von(zweiter)) == (False, False)


# --- Zähler, Filter, Sortieren ----------------------------------------------------------------------


def test_zaehler_speicherknopf_und_statustexte(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    assert tab.zaehler_label.text() == "0 von 3 fertig bewertet"
    assert tab.speichern_btn.text() == "Alles gespeichert" and _status(tab, tab.zeile_von(dk)) == "offen"
    tab.punkte_eintragen(tab.zeile_von(dk), "Trümmerfeld", 50, 30)
    assert tab.speichern_btn.text() == "1 Änderung speichern"
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    assert tab.speichern_btn.text() == "2 Änderungen speichern"
    assert tab.zaehler_label.text() == "0 von 3 fertig bewertet"  # erst gespeichert ist fertig
    qtbot.mouseClick(tab.speichern_btn, Qt.LeftButton)
    assert tab.speichern_btn.text() == "Alles gespeichert"
    assert tab.zaehler_label.text() == "1 von 3 fertig bewertet"
    assert [_status(tab, tab.zeile_von(x)) for x in (dk, ed)] == ["4 Felder fehlen", "gespeichert"]


def test_disqualifiziert_und_abbruch_zaehlen_als_fertig(qtbot, drei_starts):
    conn, (dk, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(tab.zeile_von(dk), dq=True)
    tab.status_setzen(tab.zeile_von(ed), abbruch="krankheit")
    tab.alle_speichern(meldungen=False)
    assert tab.zaehler_label.text() == "2 von 3 fertig bewertet"


def test_nur_offene_blendet_fertige_aus_und_die_suche_findet_sie_trotzdem(qtbot, drei_starts):
    conn, (dk, ed, zweiter) = drei_starts
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)

    def gezeigt():
        return [tab.teilnehmer_der_zeile(z)["id"] for z in range(tab.zeilenanzahl()) if not tab.tabelle.isRowHidden(z)]

    tab.chip_offen.click()
    assert gezeigt() == [dk, zweiter]
    assert tab.zaehler_label.text() == "1 von 3 fertig bewertet · 2 gezeigt"
    # Eine gerade ausgefüllte Zeile verschwindet erst nach dem Speichern.
    tab.punkte_eintragen(tab.zeile_von(zweiter), "Flächensuche", 50, 30)
    assert gezeigt() == [dk, zweiter]
    tab.alle_speichern(meldungen=False)
    assert gezeigt() == [dk]
    tab.filter_name.setText("bolle")
    assert gezeigt() == [ed, zweiter]
    tab.alle_zeigen_btn.click()
    assert gezeigt() == [dk, ed, zweiter] and tab.chip_alle.isChecked() and not tab.alle_zeigen_btn.isVisible()


def test_kopf_der_namensspalte_sortiert_nach_dem_angeklickten_wort(qtbot, drei_starts):
    conn, _ = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    kopf = tab.tabelle.horizontalHeader()
    for spalte in (HUND_SPALTE, PRUEFUNG_SPALTE, NAME_SPALTE):
        x = next(x for s, _wort, x in kopf._namensteile() if s == spalte)
        qtbot.mouseClick(kopf.viewport(), Qt.LeftButton, pos=QPoint(x + 6, kopf.height() // 2))
        assert tab._sortierspalte == spalte
        assert tab.tabelle.isColumnHidden(HUND_SPALTE) and tab.tabelle.isColumnHidden(PRUEFUNG_SPALTE)


def test_menue_sortiert_nach_jeder_spalte(qtbot, drei_starts):
    conn, _ = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    menue = next(m for m in tab.aktionen_btn.menu().findChildren(QMenu) if m.title() == "Sortieren nach")
    assert [a.text() for a in menue.actions()] == list(KOPFNAMEN.values())
    for spalte, aktion in zip(KOPFNAMEN, menue.actions()):
        aktion.trigger()
        assert tab._sortierspalte == spalte
    menue.aboutToShow.emit()
    assert [a.text() for a in menue.actions() if a.isChecked()] == ["Status"]


# --- Platz ------------------------------------------------------------------------------------------


@pytest.mark.langsam
def test_ergebnis_passt_neben_der_seitenleiste(qtbot, termin, darstellung_speicher):
    """Mit Seitenleiste bei 1280 und 1366 px in allen Schriftstufen: kein Querrollen, Schrift ab 11 pt, Köpfe und
    „nicht gespeichert“ ganz zu lesen; mindestens 9 Zeilen, wo zuletzt 7 zu sehen waren."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    for nr in range(1, 41):
        _teilnehmer_anlegen(conn, nachname=f"Obermüller-Tannenberg {nr}", vorname="Maximiliane", startnummer=nr,
                            rufname_hund="Zorro vom Eichenhain", art="DK" if nr % 3 else "ED",
                            disziplin=None if nr % 3 else "Behältnisstrecke")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster._an_bildschirm_anpassen = lambda: None
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    tab, t = fenster.ergebnis_tab, fenster.ergebnis_tab.tabelle
    tab.status_setzen(0, dq="sozialvertraeglichkeit")
    tab.status_setzen(1, abbruch="verletzung_hund")
    try:
        for stufe in ("normal", "gross", "sehr_gross"):
            fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
            fenster.rahmen.oeffnen("ergebnisse")
            for breite, hoehe in ((1280, 720), (1366, 768)):
                fenster.resize(breite, hoehe)
                qtbot.wait(20)
                if fenster.width() != breite:
                    continue  # Mindestbreite des Fensters bei dieser Schrift
                fall = (stufe, breite)
                assert t.horizontalScrollBar().maximum() == 0, fall
                assert t.font().pointSizeF() >= 11, fall
                klein = QFontMetrics(kleine_schrift(t.font()))
                for spalte in range(t.columnCount()):
                    if not t.isColumnHidden(spalte):
                        text = t.horizontalHeaderItem(spalte).text()
                        assert klein.horizontalAdvance(text) + 6 <= t.columnWidth(spalte), (*fall, text)
                for disziplin, (suche, anzeige) in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items():
                    platz = t.columnWidth(suche) + t.columnWidth(anzeige)
                    assert klein.horizontalAdvance(disziplin) + 6 <= platz, (*fall, disziplin)
                # Müssen die Gründe kürzen, dann beide etwa gleich viel („V…“ sagt nichts mehr).
                for spalte in (_DQ_SPALTE, _ABBRUCH_SPALTE):
                    assert t.columnWidth(spalte) >= klein.horizontalAdvance("Verle…") + _AbbruchDelegate.PLATZ_NEBEN_TEXT, fall
                assert t.sizeHintForIndex(t.model().index(0, _STATUS_SPALTE)).width() <= t.columnWidth(_STATUS_SPALTE), fall
                sichtbar = t.viewport().height() // t.rowHeight(0)
                assert sichtbar >= 9, (*fall, sichtbar)
        fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()
        fenster.rahmen.oeffnen("ergebnisse")
        fenster.resize(1366, 768)
        qtbot.wait(20)
        klein = QFontMetrics(kleine_schrift(t.font()))
        for spalte, text in ((_DQ_SPALTE, "Sozialverträglichkeit"), (_ABBRUCH_SPALTE, "Verletzung Hund")):
            assert klein.horizontalAdvance(text) + _AbbruchDelegate.PLATZ_NEBEN_TEXT <= t.columnWidth(spalte), text
    finally:
        fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()


def _gemalter_text(tabelle, delegate, breite: int, zeile: int = 0, spalte: int = 0) -> str:
    """Text, den der Delegate in eine `breite` Pixel breite Zelle malt."""
    gemalt = []
    bild = QImage(breite, 40, QImage.Format_ARGB32)
    painter = QPainter(bild)
    option = QStyleOptionViewItem()
    option.rect, option.font = QRect(0, 0, breite, 40), tabelle.font()
    echt = QPainter.drawText
    QPainter.drawText = lambda p, *args: gemalt.append(args[-1]) or echt(p, *args)
    try:
        delegate.paint(painter, option, tabelle.model().index(zeile, spalte))
    finally:
        QPainter.drawText = echt
        painter.end()
    return gemalt[-1]


@pytest.mark.parametrize("abstand", [0, 0.03])
def test_verletzung_hund_und_hf_sind_auch_gekuerzt_zu_unterscheiden(qtbot, abstand):
    """Marco 24.12.2026: Beide standen bei wenig Platz als „Verletz…“ da. Mit `abstand` sind die Zeichen auch
    offscreen Bruchteile von Pixeln breit wie unter Windows (dort stand in einer Breite „Verletzung …“)."""
    tabelle = QTableWidget(1, 1)
    qtbot.addWidget(tabelle)
    schrift = tabelle.font()
    schrift.setLetterSpacing(QFont.AbsoluteSpacing, abstand)
    tabelle.setFont(schrift)
    delegate = _AbbruchDelegate(tabelle)
    masse = QFontMetrics(kleine_schrift(tabelle.font()))
    # Ab der schmalsten Spalte laut test_ergebnis_passt_neben_der_seitenleiste.
    schmal, breit = masse.horizontalAdvance("Verle…") + delegate.PLATZ_NEBEN_TEXT, masse.horizontalAdvance("Verletzung Hund") + 80
    formen = {}
    for code in ("verletzung_hund", "verletzung_hf"):
        tabelle.setItem(0, 0, _AbbruchItem(code, neue_po=True))
        formen[code] = [_gemalter_text(tabelle, delegate, breite) for breite in range(schmal, breit)]
    for hund, hf in zip(formen["verletzung_hund"], formen["verletzung_hf"]):
        # Gekürzt mindestens „Hu…“ bzw. „HF…“; ganz ausgeschrieben unterscheidet sie das zweite Wort.
        assert hund == "Verletzung Hund" or hund.startswith("Hu"), hund
        assert hf == "Verletzung HF" or hf.startswith("HF"), hf
    assert {"Hund verletzt", "Verletzung Hund"} <= set(formen["verletzung_hund"])
    assert {"HF verletzt", "Verletzung HF"} <= set(formen["verletzung_hf"])


def test_verletzungen_in_schmalem_fenster_unterscheidbar(qtbot, termin, darstellung_speicher):
    """1366 x 768 bei 125 % sind rund 1090 px: Dort stand beide Male „H…“."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    for nr in range(1, 9):
        _teilnehmer_anlegen(conn, nachname=f"Obermüller-Tannenberg {nr}", vorname="Maximiliane", startnummer=nr,
                            rufname_hund="Zorro vom Eichenhain", art="DK", disziplin=None)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster._an_bildschirm_anpassen = lambda: None
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    tab, t = fenster.ergebnis_tab, fenster.ergebnis_tab.tabelle
    for zeile, grund in enumerate(("verletzung_hund", "verletzung_hf")):
        tab.status_setzen(zeile, abbruch=grund)
    tab.status_setzen(2, dq="sozialvertraeglichkeit")
    delegate = t.itemDelegateForColumn(_ABBRUCH_SPALTE)
    try:
        for stufe in ("normal", "gross", "sehr_gross"):
            fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
            fenster.rahmen.oeffnen("ergebnisse", rueckfrage=False)
            for breite in range(800, 1400, 60):
                fenster.resize(breite, 760)
                QApplication.processEvents()
                fall = (stufe, fenster.width())
                hund, hf = (_gemalter_text(t, delegate, t.columnWidth(_ABBRUCH_SPALTE), zeile, _ABBRUCH_SPALTE)
                            for zeile in (0, 1))
                assert hund.startswith(("Hu", "Verletzung Hund")) and hf.startswith(("HF", "Verletzung HF")), (fall, hund, hf)
                assert t.sizeHintForIndex(t.model().index(0, _STATUS_SPALTE)).width() <= t.columnWidth(_STATUS_SPALTE), fall
    finally:
        fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()
        tab.alle_speichern()


@pytest.mark.parametrize("neue_po", [False, True])
@pytest.mark.parametrize("code, voll", [("verletzung_hund", "Verletzung Hund"), ("verletzung_hf", "Verletzung HF")])
def test_kurzform_aendert_nur_die_anzeige(qtbot, conn, neue_po, code, voll):
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13" if neue_po else "2026-11-14")
    tid = _teilnehmer_anlegen(conn, startnummer=1)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(0, abbruch=code)
    zelle = tab.tabelle.item(0, _ABBRUCH_SPALTE)
    baum = QAccessible.queryAccessibleInterface(tab.tabelle)
    vorgelesen = [baum.child(i).text(QAccessible.Text.Name) for i in range(baum.childCount()) if baum.child(i)]
    assert voll in vorgelesen and zelle.text() == voll
    assert ABBRUCH_KURZTEXTE_ENG[code] not in vorgelesen
    assert "Verletzung" in zelle.toolTip()
    if neue_po:  # der Eintrag laut PO spricht von Krankheit, der gewählte Grund steht deshalb davor
        assert zelle.toolTip().startswith(f"{voll}: Abbruch wegen Krankheit des Hunde")
    tab.alle_speichern()
    assert get_ergebnis(conn, tid)["abbruch_grund"] == code


def test_zweite_zeile_kuerzt_den_hund_nicht_die_pruefung(qapp):
    masse = QFontMetrics(qapp.font())
    ganz = "Zorro vom Eichenhain · Behältnisse LK 3"
    # + 1: Hund und Prüfung werden einzeln aufgerundet.
    assert zweite_zeile("Zorro vom Eichenhain", "Behältnisse LK 3", masse, textbreite(masse, ganz) + 1) == ganz
    for breite in range(textbreite(masse, ganz) - 60, textbreite(masse, ganz) - 20):
        kurz = zweite_zeile("Zorro vom Eichenhain", "Behältnisse LK 3", masse, breite)
        assert kurz.startswith("Zorro") and kurz.endswith("… · Behältnisse LK 3")
        assert masse.elidedText(kurz, Qt.ElideRight, breite) == kurz  # beim Zeichnen kein zweites „…“


def test_feldhinweis_steht_im_sichtbaren_bereich(qtbot, drei_starts):
    conn, _ = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.resize(1300, 600)
    qtbot.keyClicks(tab.zelle_bearbeiten(2, "Flächensuche", "suche"), "99")
    sichtbar = QRect(QPoint(0, 0), tab.tabelle.viewport().size())
    assert sichtbar.contains(tab.feld_hinweis.geometry())


# --- Speichern aus einer anderen Ansicht -----------------------------------------------------------

#: Was inzwischen anderswo mit dem Start geschah -> Text der Meldung „Eingaben verworfen“.
_INZWISCHEN = {
    "disziplin": "Punkte wurden verworfen:\n\nNr. 1 – Aal, Max (Flächensuche: Disziplin inzwischen geändert)",
    "disqualifiziert": "Punkte wurden verworfen:\n\nNr. 1 – Aal, Max (inzwischen „Disqualifiziert“ oder „Abbruch“ "
                       "gespeichert)",
    "zurueckgezogen": "Eingaben wurden verworfen:\n\nNr. 1 – Aal, Max: Flächensuche 50/30 (Meldung inzwischen "
                      "zurückgezogen)",
    "geloescht": "Eingaben wurden verworfen:\n\nNr. 1 – Aal, Max: Flächensuche 50/30 (Meldung inzwischen gelöscht)",
}


def _inzwischen(conn, tid, was):
    if was == "disziplin":
        conn.execute("UPDATE teilnehmer SET disziplin = 'Trümmerfeld' WHERE id = ?", (tid,))
        conn.commit()
    elif was == "disqualifiziert":
        setze_ergebnis_status(conn, tid, True, False)
    elif was == "zurueckgezogen":
        setze_keine_teilnahme(conn, tid, True)
    else:
        delete_teilnehmer(conn, tid)


@pytest.fixture
def veraltet(qtbot, termin, monkeypatch):
    """`veraltet(was)`: Punkte für Aal und Bohne getippt, nicht gespeichert, dann unter „Teilnehmer“ Aal geändert.
    Liefert (Fenster, IDs, gesammelte „Eingaben verworfen“)."""
    conn, pfad = termin

    def bauen(was):
        set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
        ids = [_teilnehmer_anlegen(conn, nachname=name, startnummer=nr, rufname_hund=name, disziplin="Flächensuche")
               for nr, name in enumerate(("Aal", "Bohne"), 1)]
        rueckfragen_beantworten(monkeypatch, QMessageBox.No)
        meldungen_sammeln(monkeypatch, "warning")
        infos = meldungen_sammeln(monkeypatch, "information", merke="titel_text")
        fenster = HauptFenster(conn, pfad)
        qtbot.addWidget(fenster)
        fenster.show()
        fenster.rahmen.oeffnen("ergebnisse")
        for tid in ids:
            fenster.ergebnis_tab.punkte_eintragen(fenster.ergebnis_tab.zeile_von(tid), "Flächensuche", 50, 30)
        fenster.rahmen.oeffnen("teilnehmer")
        _inzwischen(conn, ids[0], was)
        fenster.teilnehmer_tab.aktualisieren()
        return fenster, ids, infos

    return bauen


def _punkte_in_der_datei(conn, tid):
    e = get_ergebnis(conn, tid)
    return e and (e["suche_flaechensuche"], e["anzeige_flaechensuche"])


@pytest.mark.parametrize("was", list(_INZWISCHEN))
@pytest.mark.parametrize("weg", ["ueberblick", "rangliste", "terminwechsel", "demo", "schliessen", "sitzungsende"])
def test_speichern_von_anderswo_gleicht_vorher_ab(veraltet, monkeypatch, weg, was):
    """Vor dem Speichern gilt dasselbe wie bei der Rückkehr zur Ansicht: Punkte zu einer geänderten Meldung werden
    nicht geschrieben, und gezählt wird nur, was gespeichert ist."""
    fenster, (aal, bohne), infos = veraltet(was)
    conn = fenster.conn
    if weg == "ueberblick":
        fenster.rahmen.oeffnen("ueberblick")
        fenster.ueberblick_ansicht.knoepfe[0].click()
        assert fenster.rahmen.aktueller_schluessel() == "ueberblick"
    elif weg == "rangliste":
        fenster.rahmen.oeffnen("rangliste")
        fenster.auswertung_tab.speichern_btn.click()
    elif weg == "terminwechsel":
        monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "speichern")
        assert fenster._ungespeicherte_ergebnisse_klaeren("Wechseln")
    elif weg == "demo":
        DemoTour._ansicht_zeigen(SimpleNamespace(_fenster=fenster), "zeitplan")
        assert fenster.rahmen.aktueller_schluessel() == "zeitplan"
    elif weg == "schliessen":
        fenster.close()
        assert not fenster.isVisible()
    else:
        manager = _FakeSitzungsManager(interaktion=True)
        fenster._sitzungsende_pruefen(manager)
        assert not manager.abgebrochen
        fenster.close()  # Qt schließt nach der Zusage selbst
    assert _punkte_in_der_datei(conn, aal) == (None if was == "geloescht" else (None, None))
    assert _punkte_in_der_datei(conn, bohne) == (50, 30)
    assert fenster.ergebnis_tab.status_label.text() == "1 Teilnehmer gespeichert."
    assert infos == [("Eingaben verworfen", f"Folgende noch nicht gespeicherte {_INZWISCHEN[was]}")]


@pytest.mark.parametrize("was", ["zurueckgezogen", "geloescht"])
def test_rueckkehr_nennt_entfallene_punkte_einmal(veraltet, was):
    """Marco 24.12.2026: Bisher entfielen getippte Punkte ohne Meldung."""
    fenster, _ids, infos = veraltet(was)
    fenster.rahmen.oeffnen("ergebnisse")
    assert infos == [("Eingaben verworfen", f"Folgende noch nicht gespeicherte {_INZWISCHEN[was]}")]
    fenster.ergebnis_tab._von_hand_speichern()
    fenster.close()
    assert len(infos) == 1


def test_von_hand_gespeichert_und_dann_geschlossen_meldet_den_verlust_einmal(qtbot, termin, monkeypatch):
    """Ein zweites Programm löscht die Meldung, während die Ansicht offen ist: Beim Speichern steht die Eingabe noch
    da, erst beim Schließen entfällt sie."""
    conn, pfad = termin
    tid = _teilnehmer_anlegen(conn, nachname="Aal", startnummer=1, disziplin="Flächensuche")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    infos = meldungen_sammeln(monkeypatch, "information")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    fenster.ergebnis_tab.punkte_eintragen(0, "Flächensuche", 50, 30)
    delete_teilnehmer(conn, tid)
    fenster.ergebnis_tab._von_hand_speichern()
    assert len(warnungen) == 1 and infos == [] and fenster.ergebnis_tab.punkte(0, "Flächensuche") == ("50", "30")
    fenster.close()
    assert len(warnungen) == 1 and len(infos) == 1 and "Flächensuche 50/30 (Meldung inzwischen gelöscht)" in infos[0]
    assert fragen == [] and not fenster.isVisible()


@pytest.mark.parametrize("datum, dq_bleibt", [("2027-03-13", True), ("2026-11-14", False)])
def test_entfallene_eingaben_nennen_punkte_und_status(qtbot, drei_starts, monkeypatch, datum, dq_bleibt):
    """Ein Eintrag je Start mit allem, was entfällt. Ab der neuen PO gilt eine Disqualifikation auch für
    zurückgezogene Starts; sie bleibt und wird deshalb nicht genannt."""
    conn, (dk, ed, _) = drei_starts
    set_veranstaltung(conn, verein="SGV", datum=datum)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 40, 20)
    infos = meldungen_sammeln(monkeypatch, "information")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(dk), "Trümmerfeld", 0, "")
    tab.punkte_eintragen(tab.zeile_von(dk), "Flächensuche", 50, 30)
    tab.status_setzen(tab.zeile_von(dk), abbruch="verletzung_hf")
    tab.status_setzen(tab.zeile_von(dk), dq=True)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", "", "")
    setze_keine_teilnahme(conn, dk, True)
    setze_keine_teilnahme(conn, ed, True)
    tab.aktualisieren_eingaben_erhalten()
    dq = "" if dq_bleibt else "; Disqualifikation"
    assert infos == [
        "Folgende noch nicht gespeicherte Eingaben wurden verworfen:\n\n"
        f"Nr. 11 – Dorn, Max: Trümmerfeld 0/–; Flächensuche 50/30{dq}; Abbruch „Verletzung HF“ (Meldung inzwischen "
        "zurückgezogen)\n"
        "Nr. 12 – Esch, Max: Trümmerfeld geleert (Meldung inzwischen zurückgezogen)"]
    assert tab.hat_ungespeicherte_aenderungen() == dq_bleibt


def test_anderswo_schon_gespeicherte_punkte_gelten_nicht_als_entfallen(qtbot, drei_starts, monkeypatch):
    conn, (_, ed, _) = drei_starts
    infos = meldungen_sammeln(monkeypatch, "information")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 50, 30)
    setze_keine_teilnahme(conn, ed, True)
    tab.aktualisieren_eingaben_erhalten()
    assert infos == [] and not tab.hat_ungespeicherte_aenderungen()


def test_nach_der_zusage_an_windows_erscheint_kein_fenster(veraltet, monkeypatch):
    """Windows beendet gerade: Ein Fenster hielte das Abmelden auf. Der Verlust steht im Protokoll."""
    fenster, (_aal, bohne), infos = veraltet("zurueckgezogen")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    protokoll = []
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda _kopf, text: protokoll.append(text))
    monkeypatch.setattr("app._FREIGABE_BLEIBT", True)
    fenster._beenden_freigegeben = True
    fenster.close()
    assert not fenster.isVisible() and infos == [] and warnungen == []
    assert _punkte_in_der_datei(fenster.conn, bohne) == (50, 30)
    assert len(protokoll) == 1 and "1 Teilnehmer" in protokoll[0] and "Aal" not in protokoll[0]


@pytest.mark.parametrize("was", list(_INZWISCHEN))
def test_sitzungsende_gleicht_still_ab_und_protokolliert_den_verlust(veraltet, monkeypatch, was):
    fenster, (aal, bohne), infos = veraltet(was)
    protokoll = []
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda kopf, text: protokoll.append(text))
    manager = _FakeSitzungsManager(interaktion=False)
    fenster._sitzungsende_pruefen(manager)
    assert not manager.abgebrochen and infos == []
    assert _punkte_in_der_datei(fenster.conn, aal) == (None if was == "geloescht" else (None, None))
    assert _punkte_in_der_datei(fenster.conn, bohne) == (50, 30)
    assert len(protokoll) == 1 and "1 Teilnehmer" in protokoll[0] and "Aal" not in protokoll[0]


@pytest.mark.parametrize("interaktion", [True, False])
def test_abgleich_mit_lesefehler_speichert_nichts(veraltet, monkeypatch, interaktion):
    """Lässt sich die Datei gerade nicht lesen, bleiben alle Eingaben stehen, und das Beenden wird abgelehnt."""
    fenster, ids, infos = veraltet("disziplin")
    gezeigt, protokoll = [], []
    monkeypatch.setattr("desktop_ergebnis_speichern._db_fehler_anzeigen", lambda _s, exc, *_a: gezeigt.append(str(exc)))
    monkeypatch.setattr("desktop_ergebnis_speichern.fehler_protokollieren", lambda exc: protokoll.append(str(exc)))
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda *_a: None)
    with monkeypatch.context() as m:
        m.setattr("desktop_ergebnis.ergebnisse_je_teilnehmer",
                  lambda *_a: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
        manager = _FakeSitzungsManager(interaktion=interaktion)
        fenster._sitzungsende_pruefen(manager)
    assert manager.abgebrochen and infos == []
    assert (gezeigt, protokoll) == ((["disk I/O error"], []) if interaktion else ([], ["disk I/O error"]))
    tab = fenster.ergebnis_tab
    assert [tab.punkte(tab.zeile_von(tid), "Flächensuche") for tid in ids] == [("50", "30")] * 2
    assert [_punkte_in_der_datei(fenster.conn, tid) for tid in ids] == [(None, None)] * 2
    fenster._ergebnisse_aus_ueberblick_speichern()  # wieder lesbar: abgeglichen und gespeichert
    assert [_punkte_in_der_datei(fenster.conn, tid) for tid in ids] == [(None, None), (50, 30)] and len(infos) == 1


def test_abbruch_an_einem_inzwischen_zurueckgezogenen_start_entfaellt(qtbot, termin, monkeypatch):
    """Neue PO: Nur eine geänderte Disqualifikation gilt für zurückgezogene Starts weiter, ein Abbruch nicht."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    aal = _teilnehmer_anlegen(conn, nachname="Aal", startnummer=1)
    rueckfragen_beantworten(monkeypatch, QMessageBox.No)
    infos = meldungen_sammeln(monkeypatch, "information")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.ergebnis_tab
    fenster.rahmen.oeffnen("ergebnisse")
    tab.status_setzen(0, abbruch="verletzung_hund")
    fenster.rahmen.oeffnen("teilnehmer")
    setze_keine_teilnahme(conn, aal, True)
    fenster._ergebnisse_aus_ueberblick_speichern()
    e = get_ergebnis(conn, aal)
    assert (e["disqualifiziert"], e["abbruch"]) == (0, 0) and not tab.hat_ungespeicherte_aenderungen()
    assert len(infos) == 1 and "Nr. 1 – Aal, Max: Abbruch „Verletzung Hund“ (Meldung" in infos[0]
    assert tab.status_label.text() == "Keine Änderungen zu speichern."


@pytest.mark.parametrize("was, datum", [("zurueckgezogen", "2027-03-13"), ("zurueckgezogen", "2026-11-14"),
                                        ("geloescht", "2027-03-13")])
@pytest.mark.parametrize("still", [False, True])
def test_nicht_eingetragene_disqualifikation_ohne_zeile(qtbot, termin, monkeypatch, was, datum, still):
    """Auswahl wegen eines Lesefehlers noch nicht eingetragen, dann verschwindet die Zeile: Ab der neuen PO wird sie
    eingetragen, sonst entfällt sie mit Meldung. Knopf und Rückfrage sagen immer dasselbe."""
    conn, _pfad = termin
    set_veranstaltung(conn, verein="SGV", datum=datum)
    aal, bohne = (_teilnehmer_anlegen(conn, nachname=name, startnummer=nr, rufname_hund=name)
                  for nr, name in enumerate(("Aal", "Bohne"), 1))
    infos = meldungen_sammeln(monkeypatch, "information", merke="titel_text")
    protokoll = []
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda _kopf, text: protokoll.append(text))
    monkeypatch.setattr("desktop_ergebnis_dq.fehler_protokollieren", lambda *_a: None)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(aal), "Flächensuche", 50, 30)
    tab._dq_offen[aal] = "ohne_grund"
    _inzwischen(conn, aal, was)
    bleibt = was == "zurueckgezogen" and datum > "2027"
    if bleibt:
        with monkeypatch.context() as m:  # der Lesefehler hält noch an
            m.setattr("desktop_ergebnis_dq.dq_vorschau",
                      lambda *_a, **_k: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
            tab.aktualisieren_eingaben_erhalten()
        # Die Punkte entfallen sofort, die Disqualifikation bleibt offen.
        assert [text for _titel, text in infos] == [
            "Folgende noch nicht gespeicherte Eingaben wurden verworfen:\n\n"
            "Nr. 1 – Aal, Max: Flächensuche 50/30 (Meldung inzwischen zurückgezogen)"]
        infos.clear()
        assert tab.hat_ungespeicherte_aenderungen() and tab.speichern_btn.text() == "1 Änderung speichern"
        eintragen_ergebnis(conn, bohne, "Flächensuche", 41, 21)
    tab.vor_dem_speichern_abgleichen(meldungen=not still)
    assert tab.hat_ungespeicherte_aenderungen() == bleibt and tab._dq_offen == {}
    assert tab.speichern_btn.text() == ("1 Änderung speichern" if bleibt else "Alles gespeichert")
    if bleibt:
        assert infos == [] and protokoll == []
    elif still:
        assert infos == [] and len(protokoll) == 1 and "Eingaben zu 1 Teilnehmer(n)" in protokoll[0]
    else:
        weg = "gelöscht" if was == "geloescht" else "zurückgezogen"
        assert infos == [("Eingaben verworfen", "Folgende noch nicht gespeicherte Eingaben wurden verworfen:\n\n"
                          f"Nr. 1 – Aal, Max: Flächensuche 50/30; Disqualifikation (Meldung inzwischen {weg})")]
    tab.alle_speichern()
    assert not tab.hat_ungespeicherte_aenderungen()
    if was != "geloescht":
        assert get_ergebnis(conn, aal)["disqualifiziert"] == int(bleibt)


@pytest.mark.parametrize("hier, dort, erwartet", [
    ({"abbruch": "verletzung_hund"}, (True, False), (1, 1)),  # die fremde Disqualifikation bleibt
    ({"dq": True}, (False, True), (1, 1)),  # der fremde Abbruch bleibt
])
@pytest.mark.parametrize("sortieren", [False, True])
def test_abgleich_behaelt_den_anderswo_gespeicherten_zweiten_status(qtbot, drei_starts, hier, dort, erwartet, sortieren):
    """Hier nur Abbruch (oder nur Disqualifiziert) eingetragen, der andere Status inzwischen anderswo gespeichert:
    Das Speichern darf ihn nicht zurücknehmen."""
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(tab.zeile_von(dk), **hier)
    setze_ergebnis_status(conn, dk, *dort)
    if sortieren:
        tab._spalte_geklickt(_DQ_SPALTE)
    else:
        tab.aktualisieren_eingaben_erhalten()
    assert tab.status(tab.zeile_von(dk)) == (True, True)
    tab.alle_speichern()
    e = get_ergebnis(conn, dk)
    assert (e["disqualifiziert"], e["abbruch"]) == erwartet and not tab.hat_ungespeicherte_aenderungen()


@pytest.mark.parametrize("sortieren", [False, True])
def test_abgleich_nach_zurueckgenommenem_abbruch_behaelt_die_punkte(qtbot, drei_starts, monkeypatch, sortieren):
    """Gespeicherter Abbruch ohne Grund hier zurückgenommen und Punkte getippt: Der Abgleich sperrt sie nicht wieder."""
    conn, (dk, ed, _) = drei_starts
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14")  # nur nach der bisherigen PO gesperrt
    setze_ergebnis_status(conn, ed, False, True)
    infos = meldungen_sammeln(monkeypatch, "information")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    assert tab.zelle_gesperrt(tab.zeile_von(ed), "Trümmerfeld")
    tab.status_setzen(tab.zeile_von(ed), abbruch=False)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    eintragen_ergebnis(conn, dk, "Flächensuche", 41, 21)
    if sortieren:
        tab._spalte_geklickt(_ABBRUCH_SPALTE)
    else:
        tab.aktualisieren_eingaben_erhalten()
    zeile = tab.zeile_von(ed)
    assert tab.status(zeile) == (False, False) and not tab.zelle_gesperrt(zeile, "Trümmerfeld")
    assert tab.punkte(zeile, "Trümmerfeld") == ("50", "30") and infos == []
    tab.alle_speichern()
    e = get_ergebnis(conn, ed)
    assert (e["abbruch"], e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]) == (0, 50, 30)


@pytest.mark.parametrize("sammeln_ab", [0, 200])
@pytest.mark.parametrize("eingabe", ["punkte", "dq"])
def test_speichern_zaehlt_eine_inzwischen_geloeschte_meldung_nicht(qtbot, drei_starts, monkeypatch, eingabe, sammeln_ab):
    """Ein zweites Programm löscht die Meldung, während die Ansicht offen ist."""
    monkeypatch.setattr("desktop_ergebnis_speichern._SAMMELSPEICHERN_UEBER_TEILNEHMER", sammeln_ab)
    conn, (dk, ed, _) = drei_starts
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    if eingabe == "punkte":
        tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    else:
        tab.status_setzen(tab.zeile_von(ed), dq=True)
    delete_teilnehmer(conn, ed)
    tab.punkte_eintragen(tab.zeile_von(dk), "Flächensuche", 40, 20)
    tab.alle_speichern()
    assert _punkte_in_der_datei(conn, dk) == (40, 20)
    assert len(warnungen) == 1 and "Esch, Max: Diese Meldung gibt es nicht mehr" in warnungen[0]
    in_der_datei = [e for e in ergebnisse_je_teilnehmer(conn).values() if e["disqualifiziert"] or e["suche_flaechensuche"]]
    assert len(in_der_datei) == (1 if eingabe == "punkte" else 2)  # die Disqualifikation traf auch andere Starts
    assert tab.status_label.text() == f"{len(in_der_datei)} Teilnehmer gespeichert."


# --- Abgelehnte Eingabe bleibt nicht unbemerkt -------------------------------------------------------

_ABGELEHNT = "Keine ganze Zahl, nicht gespeichert: Nr. 12 Esch, Trümmerfeld Suche „45,“."


def _steht_rot(tab, zeile, disziplin, feld, text) -> bool:
    item = tab._punktefeld(zeile, disziplin, feld)
    return item.data(_UNLESBAR_ROLLE) == text and tab.zellzustand(zeile, disziplin, feld)["zu_hoch"]


@pytest.fixture
def fenster_mit_drei_starts(qtbot, termin, drei_starts, monkeypatch):
    _conn, pfad = termin
    rueckfragen_beantworten(monkeypatch, QMessageBox.No)
    fenster = HauptFenster(drei_starts[0], pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    _aktiv(qtbot, fenster)
    return fenster, fenster.ergebnis_tab, drei_starts[1]


@pytest.mark.parametrize("getippt", ["45,", "4x5"])
@pytest.mark.parametrize("weg", ["strg_s", "knopf", "ansicht"])
def test_abgelehnte_eingabe_wird_beim_speichern_und_verlassen_genannt(qtbot, fenster_mit_drei_starts, getippt, weg):
    fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), getippt)
    if weg == "strg_s":
        qtbot.keyClick(_offenes_feld(tab), Qt.Key_S, Qt.ControlModifier)
    elif weg == "knopf":
        qtbot.mouseClick(tab.speichern_btn, Qt.LeftButton)
    else:
        assert fenster.rahmen.oeffnen("teilnehmer") and fenster.rahmen.oeffnen("ergebnisse")
        fenster.rahmen.oeffnen("teilnehmer")
        eintragen_ergebnis(fenster.conn, ed, "Trümmerfeld", 41, 21)  # die Tabelle wird neu aufgebaut
        fenster.rahmen.oeffnen("ergebnisse")
    assert _steht_rot(tab, tab.zeile_von(ed), "Trümmerfeld", "suche", getippt)
    assert f"Trümmerfeld Suche „{getippt}“ ist keine ganze Zahl" in tab.zu_hoch_label.text()
    assert "beim Richter" not in tab.zu_hoch_label.text() and tab.zu_hoch_label.isVisible()
    if weg == "ansicht":
        assert _punkte_in_der_datei_truemmerfeld(fenster.conn, ed) == (41, 21)
        return
    for _mal in range(2):
        assert tab.status_label.text() == f"{_ABGELEHNT.replace('45,', getippt)} Nichts gespeichert."
        assert tab.status_label.isVisible()
        tab._von_hand_speichern()
    assert tab.speichern_btn.text() == "1 Änderung speichern"


def _punkte_in_der_datei_truemmerfeld(conn, tid):
    e = get_ergebnis(conn, tid)
    return e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]


@pytest.mark.parametrize("text", ["45,", "4,5", "4x", "4 5", "4.", "-5", "4²", "12³", "Text vom Zettel"])
def test_unlesbare_eingabe_speichert_und_loescht_nichts(qtbot, fenster_mit_drei_starts, monkeypatch, text):
    """Marco 24.12.2026: „45,“ blieb nicht im Feld. Sie bleibt rot stehen, gespeicherte Punkte rührt sie nicht an."""
    fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    eintragen_ergebnis(fenster.conn, ed, "Trümmerfeld", 41, 21)
    tab.aktualisieren()
    zeile = tab.zeile_von(ed)
    feld = tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche")
    QApplication.clipboard().setText(text)
    qtbot.keyClick(feld, Qt.Key_V, Qt.ControlModifier)
    assert feld.text() == text and feld.unzulaessig()
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab._von_hand_speichern()
    assert _steht_rot(tab, zeile, "Trümmerfeld", "suche", text)
    assert _punkte_in_der_datei_truemmerfeld(fenster.conn, ed) == (41, 21) and warnungen == []
    # Auch das zweite Feld geändert oder geleert: Die Disziplin bleibt, wie sie ist, und der Grund wird genannt.
    for anzeige in ("30", ""):
        tab.punkte_eintragen(zeile, "Trümmerfeld", anzeige=anzeige)
        warnungen.clear()
        tab._von_hand_speichern()
        assert f"Suche „{text}“ ist keine ganze Zahl" in warnungen[0] and "UND" not in warnungen[0]
        assert _punkte_in_der_datei_truemmerfeld(fenster.conn, ed) == (41, 21)
    tab.punkte_eintragen(zeile, "Trümmerfeld", "44", "30")
    tab._von_hand_speichern()
    assert _punkte_in_der_datei_truemmerfeld(fenster.conn, ed) == (44, 30)
    assert tab.zu_hoch_label.isHidden() and tab.speichern_btn.text() == "Alles gespeichert"


def test_unlesbare_eingabe_uebersteht_sortieren_neuladen_und_disqualifikation(qtbot, fenster_mit_drei_starts):
    fenster, tab, (dk, ed, _) = fenster_mit_drei_starts
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche="45,")

    def steht_da():
        return _steht_rot(tab, tab.zeile_von(ed), "Trümmerfeld", "suche", "45,")

    for spalte in (NAME_SPALTE, _SUCHE, _SUCHE):
        tab.tabelle.horizontalHeader().sectionClicked.emit(spalte)
        assert steht_da()
    fenster._ergebnisse_aus_web_uebernommen()
    assert steht_da()
    tab.status_setzen(tab.zeile_von(ed), dq=True)
    assert not steht_da() and tab.abgelehnte_eingabe() is None  # die Punkte sind gesperrt
    tab.status_setzen(tab.zeile_von(ed), dq=False)
    assert steht_da() and tab.abgelehnte_eingabe() == _ABGELEHNT
    assert sum(tab._punktefeld(z, d, f).data(_UNLESBAR_ROLLE) is not None for z in range(tab.zeilenanzahl())
               for d in tab.erfassbare_disziplinen(z) for f in ("suche", "anzeige")) == 1
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche="")


@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_liste_neu_laden_fragt_auch_bei_unlesbarer_eingabe(qtbot, abgelehnt_offen, antwort):
    _fenster, tab, (_, ed, _), monkeypatch = abgelehnt_offen
    fragen = rueckfragen_sammeln(monkeypatch, antwort)
    tab._aktualisieren_mit_rueckfrage()
    assert len(fragen) == 1
    assert _steht_rot(tab, tab.zeile_von(ed), "Trümmerfeld", "suche", "45,") == (antwort == QMessageBox.No)


@pytest.mark.parametrize("weg", ["entf", "enter_leer"])
def test_unlesbare_eingabe_laesst_sich_leeren(qtbot, fenster_mit_drei_starts, weg):
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.punkte_eintragen(zeile, "Trümmerfeld", suche="45,")
    if weg == "entf":
        tab.tabelle.setCurrentCell(zeile, _SUCHE)
        qtbot.keyClick(tab.tabelle, Qt.Key_Delete)
    else:
        feld = tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche")
        assert feld.text() == feld.selectedText() == "45,"
        qtbot.keyClick(feld, Qt.Key_Backspace)
        qtbot.keyClick(feld, Qt.Key_Return)
    assert tab.abgelehnte_eingabe() is None and tab.tabelle.item(zeile, _SUCHE).data(_UNLESBAR_ROLLE) is None
    assert tab.zu_hoch_label.isHidden()


def test_enter_in_der_suche_oeffnet_zuerst_das_unlesbare_feld(qtbot, fenster_mit_drei_starts):
    _fenster, tab, (dk, _, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(dk)
    tab.punkte_eintragen(zeile, "Trümmerfeld", 50, "4x")
    _suchen(qtbot, tab, "11")
    assert tab.tabelle.currentColumn() == _ANZEIGE and _offenes_feld(tab).text() == "4x"
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Escape)


def test_mehrere_unlesbare_eingaben_stehen_in_einer_frage(qtbot, abgelehnt_offen):
    fenster, tab, (dk, ed, _), monkeypatch = abgelehnt_offen
    tab.punkte_eintragen(tab.zeile_von(dk), "Flächensuche", anzeige="3x")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    fenster.close()
    assert len(fragen) == 1 and "Nr. 12 Esch, Trümmerfeld Suche „45,“" in fragen[0]
    assert "Flächensuche Anzeige „3x“" in fragen[0]


def test_abgelehnte_eingabe_neben_gespeicherten_steht_nach_der_rueckkehr_da(qtbot, fenster_mit_drei_starts, monkeypatch):
    """Beim Verlassen „Speichern“ gewählt: Die Meldung war nur einen Augenblick lang zu sehen."""
    fenster, tab, (_, ed, flaeche) = fenster_mit_drei_starts
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "speichern")
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "45,")
    assert fenster.rahmen.oeffnen("teilnehmer") and not tab.hat_ungespeicherte_aenderungen()
    assert fenster.rahmen.oeffnen("ergebnisse")
    assert _steht_rot(tab, tab.zeile_von(ed), "Trümmerfeld", "suche", "45,") and tab.zu_hoch_label.isVisible()


def test_abgelehnte_eingabe_ist_nach_der_naechsten_eingabe_erledigt(qtbot, fenster_mit_drei_starts):
    _fenster, tab, _ = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "45,")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)
    _suchen(qtbot, tab, "12")
    _tippen(qtbot, tab, "45")
    _tippen(qtbot, tab, "30")
    tab._von_hand_speichern()
    assert tab.status_label.text() == "1 Teilnehmer gespeichert."


def test_abgelehnte_eingabe_neben_einer_halben_steht_nur_einmal_da(qtbot, fenster_mit_drei_starts, monkeypatch):
    _fenster, tab, (_, ed, flaeche) = fenster_mit_drei_starts
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", suche=50)
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "45,")
    tab._von_hand_speichern()
    assert len(warnungen) == 1 and tab.status_label.text() == f"{_ABGELEHNT} Nichts gespeichert."


def test_abgelehnte_eingabe_steht_nach_dem_speichern_in_der_rangliste_noch_da(
        qtbot, fenster_mit_drei_starts, monkeypatch):
    fenster, tab, (dk, ed, flaeche) = fenster_mit_drei_starts
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "weiter")
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "45,")
    assert fenster.rahmen.oeffnen("rangliste")
    eintragen_ergebnis(fenster.conn, dk, "Flächensuche", 41, 21)  # sonst gleicht das Speichern nicht ab
    fenster.auswertung_tab._ergebnisse_speichern()
    assert _punkte_in_der_datei(fenster.conn, flaeche) == (50, 30)
    assert fenster.rahmen.oeffnen("ergebnisse")
    assert _steht_rot(tab, tab.zeile_von(ed), "Trümmerfeld", "suche", "45,") and tab.zu_hoch_label.isVisible()


@pytest.mark.parametrize("feld_verlassen", [False, True])
@pytest.mark.parametrize("weg", ["knopf", "strg_z"])
def test_rueckgaengig_nimmt_die_unlesbare_eingabe_zurueck(qtbot, fenster_mit_drei_starts, weg, feld_verlassen):
    """Wie jede andere Eingabe; der Schritt davor („45“) bleibt stehen."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    _tippen(qtbot, tab, "45")
    qtbot.keyClicks(_offenes_feld(tab), "3,")
    zeile = tab.zeile_von(ed)
    if feld_verlassen:
        tab.filter_name.setFocus()  # ein Klick hielte es fest
        assert _steht_rot(tab, zeile, "Trümmerfeld", "anzeige", "3,")
    if weg == "knopf":
        qtbot.mouseClick(tab.rueck_btn, Qt.LeftButton)
    else:
        tab.rueckgaengig()  # wie das Kürzel
    assert tab.punkte(zeile, "Trümmerfeld") == ("45", "") and tab.abgelehnte_eingabe() is None
    assert tab.tabelle.item(zeile, _ANZEIGE).data(_UNLESBAR_ROLLE) is None and tab.zu_hoch_label.isHidden()
    assert tab.status_label.text() == "Rückgängig gemacht: Nr. 12: Trümmerfeld Anzeige leer → 3,."


def test_rueckgaengig_bringt_die_unlesbare_eingabe_nach_dem_berichtigen_zurueck(qtbot, fenster_mit_drei_starts):
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.punkte_eintragen(zeile, "Trümmerfeld", suche="45,")
    tab.punkte_eintragen(zeile, "Trümmerfeld", suche="45")
    assert tab.abgelehnte_eingabe() is None
    tab.rueckgaengig()
    assert _steht_rot(tab, zeile, "Trümmerfeld", "suche", "45,") and tab.punkte(zeile, "Trümmerfeld") == ("", "")
    tab.punkte_eintragen(zeile, "Trümmerfeld", suche="")


def test_klick_in_die_abbruch_zelle_waehlt_sie(qtbot, fenster_mit_drei_starts):
    """Auch wenn zwischen Drücken und Loslassen eine andere Zelle gewählt wurde."""
    _fenster, tab, (dk, _ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(dk)
    for spalte in (_ABBRUCH_SPALTE, _DQ_SPALTE):
        tab.tabelle.setCurrentCell(zeile, NAME_SPALTE)
        tab.tabelle.clicked.emit(tab.tabelle.model().index(zeile, spalte))
        assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (zeile, spalte)


# --- Abgelehnte Eingabe beim Schließen und Terminwechsel (Marco 24.12.2026) ---------------------------

_TITEL_ABGELEHNT = "Eingabe nicht übernommen"


@pytest.fixture
def abgelehnt_offen(qtbot, fenster_mit_drei_starts, monkeypatch):
    """„45,“ steht bei Nr. 12 im offenen Feld. Liefert (Fenster, Ansicht, IDs, gestellte Rückfragen)."""
    fenster, tab, ids = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "45,")
    return fenster, tab, ids, monkeypatch


def _im_feld_von_nr_12(tab, ed) -> bool:
    feld = _offenes_feld(tab)
    return (feld is not None and tab.tabelle.currentRow() == tab.zeile_von(ed)
            and tab.tabelle.currentColumn() == _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0])


@pytest.mark.parametrize("feld_verlassen", [False, True])
@pytest.mark.parametrize("von", ["ergebnisse", "teilnehmer"])
@pytest.mark.parametrize("weg", ["schliessen", "terminwechsel", "sitzungsende"])
def test_nur_abgelehnte_eingabe_offen_warnt(qtbot, abgelehnt_offen, weg, von, feld_verlassen):
    fenster, tab, (_, ed, _), monkeypatch = abgelehnt_offen
    if feld_verlassen:  # wie beim Öffnen des Startfensters: Das Feld verliert den Fokus und schließt sich
        tab.filter_name.setFocus()
        assert tab.tabelle._offene_felder() == []
    fenster.rahmen.oeffnen(von)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes, merke="titel_text")

    def versuchen() -> bool:
        if weg == "schliessen":
            fenster.close()
            return not fenster.isVisible()
        if weg == "terminwechsel":
            return fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem den Termin wechseln")
        manager = _FakeSitzungsManager(interaktion=True)
        fenster._sitzungsende_pruefen(manager)
        assert manager.freigegeben
        return not manager.abgebrochen

    assert not versuchen()
    frage = "Trotzdem den Termin wechseln" if weg == "terminwechsel" else "Programm trotzdem beenden"
    assert fragen == [(_TITEL_ABGELEHNT, f"{_ABGELEHNT}\n\n{frage}? Bei „Nein“ geht es zurück zur Eingabe.")]
    # Zurück im Feld; die Meldung steht noch in der Statuszeile.
    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse" and _im_feld_von_nr_12(tab, ed)
    assert tab.status_label.text() == _ABGELEHNT
    qtbot.keyClicks(_offenes_feld(tab), "4x")
    assert versuchen() and len(fragen) == 2  # „Ja“
    if weg == "sitzungsende":
        fenster.close()  # nach der Zusage ohne zweite Frage
        assert not fenster.isVisible() and len(fragen) == 2


@pytest.mark.parametrize("weg", ["schliessen", "terminwechsel"])
def test_abgelehnte_eingabe_neben_gespeicherten_warnt_auch(abgelehnt_offen, weg):
    fenster, tab, (_, ed, flaeche), monkeypatch = abgelehnt_offen
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche")
    feld = _offenes_feld(tab)
    QTest.keyClicks(feld, "45,")
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "speichern")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes, merke="titel")
    if weg == "schliessen":
        fenster.close()
        assert fenster.isVisible()
    else:
        assert not fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem den Termin wechseln")
    assert fragen == [_TITEL_ABGELEHNT] and _im_feld_von_nr_12(tab, ed)
    assert _punkte_in_der_datei(fenster.conn, flaeche) == (50, 30)


@pytest.mark.parametrize("von", ["ergebnisse", "teilnehmer"])
@pytest.mark.parametrize("weg", ["schliessen", "terminwechsel"])
def test_abgelehnte_eingabe_neben_nicht_speicherbaren_fragt_einmal(qtbot, abgelehnt_offen, weg, von):
    """Auch hier nennt die Frage die Ablehnung, und „Nein“ führt zurück in ihr Feld."""
    fenster, tab, (_, ed, flaeche), monkeypatch = abgelehnt_offen
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", suche=50)
    qtbot.keyClicks(tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche"), "45,")
    fenster.rahmen.oeffnen(von, rueckfrage=False)
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "speichern")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes, merke="titel_text")
    if weg == "schliessen":
        fenster.close()
        assert fenster.isVisible()
        text = ("Nicht alle Ergebnisse konnten automatisch gespeichert werden (siehe vorherige Meldung).\n\n"
                f"{_ABGELEHNT}\n\nProgramm trotzdem beenden und diese ungespeicherten Änderungen verwerfen?")
    else:
        assert not fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem den Termin wechseln")
        text = ("Nicht alle Ergebnisse konnten gespeichert werden (siehe vorherige Meldung).\n\n"
                f"{_ABGELEHNT}\n\nTrotzdem den Termin wechseln und diese ungespeicherten Änderungen verwerfen?")
    assert len(warnungen) == 1
    assert fragen == [("Nicht alle Ergebnisse gespeichert", f"{text} Bei „Nein“ geht es zurück zur Eingabe.")]
    assert _im_feld_von_nr_12(tab, ed) and tab.punkte(tab.zeile_von(flaeche), "Flächensuche") == ("50", "")


@pytest.mark.parametrize("filter_", ["suche", "pruefung", "nur offene"])
def test_zurueck_zur_abgelehnten_eingabe_trotz_filter(qtbot, abgelehnt_offen, filter_):
    fenster, tab, (dk, ed, flaeche), monkeypatch = abgelehnt_offen
    if filter_ == "suche":
        tab.filter_name.setText("13")
    elif filter_ == "pruefung":
        tab.filter_name.clear()
        tab.filter_combo.setCurrentText(leistungsklasse_label(tab.teilnehmer_der_zeile(tab.zeile_von(flaeche))))
    else:
        tab.filter_name.clear()
        eintragen_ergebnis(fenster.conn, ed, "Trümmerfeld", 40, 20)
        tab.aktualisieren()
        feld = tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche")
        feld.selectAll()
        qtbot.keyClicks(feld, "45,")
        tab.chip_offen.click()
    tab.tabelle.offenen_editor_beenden()
    assert tab.tabelle.isRowHidden(tab.zeile_von(ed))
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.No, QMessageBox.Yes)
    fenster.close()
    assert "Bei „Nein“ geht es zurück zur Eingabe." in fragen[0]
    assert _im_feld_von_nr_12(tab, ed) and not tab.tabelle.isRowHidden(tab.zeile_von(ed))
    fenster.close()  # ohne neue Eingabe fragt es wieder
    assert fenster.isVisible() and len(fragen) == 2


@pytest.mark.parametrize("was", ["geloescht", "zurueckgezogen", "disqualifiziert"])
@pytest.mark.parametrize("weg", ["schliessen", "terminwechsel"])
@pytest.mark.parametrize("von", ["ergebnisse", "teilnehmer"])
def test_abgelehnte_eingabe_ohne_feld_verspricht_keine_rueckkehr(abgelehnt_offen, von, weg, was):
    fenster, tab, (_, ed, _), monkeypatch = abgelehnt_offen
    fenster.rahmen.oeffnen(von)
    if was == "geloescht":
        delete_teilnehmer(fenster.conn, ed)
    elif was == "zurueckgezogen":
        setze_keine_teilnahme(fenster.conn, ed, True)
    else:
        setze_ergebnis_status(fenster.conn, ed, True, False)
    infos = meldungen_sammeln(monkeypatch, "information")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes)
    if weg == "schliessen":
        fenster.close()
        assert fenster.isVisible()
        frage = "Programm trotzdem beenden?"
    else:
        assert not fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem den Termin wechseln")
        frage = "Trotzdem den Termin wechseln?"
    assert fragen == [f"{_ABGELEHNT} Das Feld dafür gibt es nicht mehr: Der Start wurde inzwischen "
                      f"zurückgezogen, gelöscht, disqualifiziert oder geändert.\n\n{frage}"]
    assert infos == [] and _offenes_feld(tab) is None
    assert _ABGELEHNT in tab.status_label.text()  # „Nein“: Dort steht sie noch, danach ist sie erledigt
    assert tab.abgelehnte_eingabe() is None


# --- Nach der Zusage an das System ----------------------------------------------------------------

@pytest.fixture
def zugesagt(qtbot, fenster_mit_drei_starts, monkeypatch):
    """Nr. 13 steht halb da und wurde beim Sitzungsende mit „Ja“ ausdrücklich verworfen."""
    fenster, tab, ids = fenster_mit_drei_starts
    tab.punkte_eintragen(tab.zeile_von(ids[2]), "Flächensuche", 50, "")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    fragen = rueckfragen_sammeln(monkeypatch, *[QMessageBox.Yes] * 3)
    protokoll = []
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda _kopf, text: protokoll.append(text))

    def zusagen(bleibt: bool = True):
        monkeypatch.setattr("app._FREIGABE_BLEIBT", bleibt)
        manager = _FakeSitzungsManager(interaktion=True)
        fenster._sitzungsende_pruefen(manager)
        assert not manager.abgebrochen and len(fragen) == 1
        fragen.clear()
        warnungen.clear()

    return fenster, tab, ids, zusagen, fragen, warnungen, protokoll


@pytest.mark.parametrize("bleibt", [True, False])
def test_ausdruecklich_verworfenes_wird_nach_der_zusage_nicht_gespeichert(zugesagt, monkeypatch, bleibt):
    """Die Datei war gesperrt, „Ja“ verwirft die Punkte; danach ist sie wieder frei."""
    fenster, tab, (_, ed, flaeche), zusagen, fragen, warnungen, _protokoll = zugesagt
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    with monkeypatch.context() as gesperrt:
        gesperrt.setattr("desktop_ergebnis_speichern.eintragen_ergebnis", _schreibfehler)
        ueberall_ersetzen(gesperrt, "_db_fehler_anzeigen", lambda *_a: None)
        zusagen(bleibt)
        monkeypatch.setattr("app._FREIGABE_BLEIBT", bleibt)
    monkeypatch.setattr("app._FREIGABE_BLEIBT", bleibt)
    if bleibt:  # inzwischen noch getippt: Nur das kommt in die Datei
        tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 41, 21)
    fenster.close()
    assert not fenster.isVisible() and fragen == [] and warnungen == []
    e = get_ergebnis(fenster.conn, flaeche)
    assert (e["suche_flaechensuche"], e["anzeige_flaechensuche"]) == (None, None)
    assert get_ergebnis(fenster.conn, ed)["suche_truemmerfeld"] == (41 if bleibt else None)


def test_verworfene_disqualifikation_bleibt_nach_der_zusage_weg(fenster_mit_drei_starts):
    fenster, tab, (_, ed, flaeche) = fenster_mit_drei_starts
    tab.status_setzen(tab.zeile_von(flaeche), dq=True)
    tab.status_setzen(tab.zeile_von(ed), abbruch="krankheit")
    stand = tab.eingaben_stand()
    tab.status_setzen(tab.zeile_von(ed), abbruch="verletzung_hf")
    tab.nach_zusage_speichern(stand)
    assert get_ergebnis(fenster.conn, flaeche)["disqualifiziert"] == 0
    assert get_ergebnis(fenster.conn, ed)["abbruch_grund"] == "verletzung_hf"


def test_nach_der_zusage_wird_nur_kurz_auf_eine_gesperrte_datei_gewartet(zugesagt):
    fenster, tab, (_, ed, _), zusagen, _fragen, warnungen, protokoll = zugesagt
    zusagen()
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 41, 21)
    datei = fenster.conn.execute("PRAGMA database_list").fetchone()[2]
    andere = sqlite3.connect(datei)
    andere.execute("BEGIN IMMEDIATE")
    try:
        beginn = time.monotonic()
        fenster.close()
        dauer = time.monotonic() - beginn
    finally:
        andere.rollback()
        andere.close()
    assert not fenster.isVisible() and warnungen == [] and dauer < 3  # sonst 5 s je Zugriff
    assert any("Speichern abgebrochen" in text for text in protokoll)
    assert fenster.conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


@pytest.mark.parametrize("eingabe", ["halb", "abgelehnt", "taste"])
def test_linux_nimmt_die_freigabe_bei_neuer_eingabe_zurueck(qtbot, zugesagt, eingabe):
    """Unter X11 meldet niemand ein abgebrochenes Abmelden: Das nächste Schließen prüft wieder normal."""
    fenster, tab, (_, ed, _), zusagen, fragen, _warnungen, _protokoll = zugesagt
    zusagen(bleibt=False)
    if eingabe == "halb":
        tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 41, "")
    elif eingabe == "abgelehnt":
        qtbot.keyClicks(tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche"), "45,")
    else:
        qtbot.keyClick(tab.filter_name, Qt.Key_End)
        assert not fenster._beenden_freigegeben
    fenster.close()
    assert len(fragen) == 1


def test_gemerkte_disqualifikation_einer_geloeschten_meldung_wird_genannt(qtbot, termin, monkeypatch):
    """Disqualifiziert, dann zurückgezogen (die Auswahl gilt weiter), neu geladen, dann gelöscht."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    tid = _teilnehmer_anlegen(conn, nachname="Aal", startnummer=1)
    infos = meldungen_sammeln(monkeypatch, "information")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    tab = fenster.ergebnis_tab
    tab.status_setzen(0, dq=True)
    setze_keine_teilnahme(conn, tid, True)
    tab.aktualisieren_eingaben_erhalten()
    assert infos == [] and tab.hat_ungespeicherte_aenderungen()
    delete_teilnehmer(conn, tid)
    fenster.close()
    assert not fenster.isVisible() and warnungen == [] and infos == [
        "Folgende noch nicht gespeicherte Eingaben wurden verworfen:\n\n"
        "Nr. 1 – Aal, Max: Disqualifikation (Meldung inzwischen gelöscht)"]


def test_gemerkte_disqualifikation_ohne_meldung_beim_speichern_von_hand(qtbot, termin, monkeypatch):
    conn, _pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    tid = _teilnehmer_anlegen(conn, nachname="Aal", startnummer=1)
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(0, dq=True)
    setze_keine_teilnahme(conn, tid, True)
    tab.aktualisieren_eingaben_erhalten()
    delete_teilnehmer(conn, tid)
    tab._von_hand_speichern()
    assert len(warnungen) == 1 and not tab.hat_ungespeicherte_aenderungen()
    assert ("Nr. 1 – Aal, Max: Die Disqualifikation oder ihre Rücknahme entfällt, diese Meldung gibt es nicht "
            "mehr.") in warnungen[0]


def test_verwerfen_beim_terminwechsel_fragt_nicht_noch_einmal(qtbot, abgelehnt_offen):
    fenster, tab, (_, ed, flaeche), monkeypatch = abgelehnt_offen
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    qtbot.keyClicks(tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche"), "45,")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Discard, merke="titel")
    assert fenster._ungespeicherte_ergebnisse_klaeren("Trotzdem den Termin wechseln")
    assert fragen == ["Ungespeicherte Ergebnisse"]


def test_abgelehnte_eingabe_haelt_das_sitzungsende_nicht_auf(abgelehnt_offen):
    """Ohne erlaubte Rückfrage kein Fenster und kein Abbruch: Zu speichern ist nichts, und die Ablehnung bliebe
    sonst bei jedem Versuch bestehen."""
    fenster, _tab, _ids, monkeypatch = abgelehnt_offen
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    protokoll = []
    monkeypatch.setattr("desktop_ergebnis_speichern.meldung_protokollieren", lambda _kopf, text: protokoll.append(text))
    manager = _FakeSitzungsManager(interaktion=False)
    fenster._sitzungsende_pruefen(manager)
    fenster.close()
    assert not manager.abgebrochen and not fenster.isVisible() and fragen == []
    assert len(protokoll) == 1 and "unzulässiges Zeichen" in protokoll[0] and "Esch" not in protokoll[0]


@pytest.mark.parametrize("weg", ["gespeichert", "ansicht", "naechstes_feld"])
def test_unlesbare_eingabe_warnt_auch_nach_ihrer_meldung(qtbot, abgelehnt_offen, weg):
    """Marco 24.12.2026: Beim Schließen kam keine Warnung mehr, nachdem die Meldung einmal da stand."""
    fenster, tab, (dk, _, _), monkeypatch = abgelehnt_offen
    if weg == "gespeichert":
        tab._von_hand_speichern()
    elif weg == "ansicht":
        assert fenster.rahmen.oeffnen("teilnehmer") and fenster.rahmen.oeffnen("ergebnisse")
    else:
        tab.zelle_bearbeiten(tab.zeile_von(dk), "Trümmerfeld", "suche")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes)
    fenster.close()
    assert fenster.isVisible() and len(fragen) == 1


@pytest.mark.parametrize("von_nein", [False, True])
def test_esc_im_feld_verwirft_die_unlesbare_eingabe(qtbot, abgelehnt_offen, von_nein):
    """P60: „Nein“ in der Frage beim Schließen, dann Esc im Feld: Danach fragt nichts mehr."""
    fenster, tab, (_, ed, _), monkeypatch = abgelehnt_offen
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    if von_nein:
        fenster.close()
        assert len(fragen) == 1 and _im_feld_von_nr_12(tab, ed) and _offenes_feld(tab).text() == "45,"
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Escape)
    assert tab.tabelle.item(tab.zeile_von(ed), _SUCHE).data(_UNLESBAR_ROLLE) is None
    fenster.close()
    assert not fenster.isVisible() and len(fragen) == von_nein


@pytest.mark.parametrize("erledigt", ["neu eingegeben", "esc"])
def test_erledigte_ablehnung_warnt_beim_schliessen_nicht(qtbot, abgelehnt_offen, erledigt):
    fenster, tab, _ids, monkeypatch = abgelehnt_offen
    if erledigt == "neu eingegeben":
        _offenes_feld(tab).clear()
        qtbot.keyClicks(_offenes_feld(tab), "45")
        _tippen(qtbot, tab, "")
        _tippen(qtbot, tab, "30")
    else:
        qtbot.keyClick(_offenes_feld(tab), Qt.Key_Escape)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    fenster.close()
    assert not fenster.isVisible() and fragen == []


# --- Statuszeile nach unvollständigem Speichern -------------------------------------------------------


@pytest.mark.parametrize("weg", ["ansicht", "ueberblick"])
def test_nur_halbe_punkte_melden_nichts_gespeichert(qtbot, fenster_mit_drei_starts, monkeypatch, weg):
    fenster, tab, (_, ed, flaeche) = fenster_mit_drei_starts
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", lambda **_k: "weiter")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche=20)
    for erwartet in ("1 Teilnehmer gespeichert.", "Nichts gespeichert."):
        if weg == "ansicht":
            tab._von_hand_speichern()
        else:
            assert fenster.rahmen.oeffnen("ueberblick")
            fenster._ergebnisse_aus_ueberblick_speichern()
            assert fenster.rahmen.aktueller_schluessel() == "ergebnisse"
        assert tab.status_label.text() == erwartet and tab.status_label.isVisible()
    assert len(warnungen) == 2
    if weg == "ueberblick":
        fenster.rahmen.oeffnen("teilnehmer")
        fenster.rahmen.oeffnen("ergebnisse")
        assert tab.status_label.text() == ""  # einmal gezeigt genügt


# --- Zähler des Speicherknopfs mit nicht eingetragener Disqualifikation -----------------------------------


@pytest.mark.parametrize("andere_zeile", [True, False])
def test_nicht_eingetragene_disqualifikation_zaehlt_im_speicherknopf(qtbot, drei_starts, monkeypatch, andere_zeile):
    conn, (dk, ed, _) = drei_starts
    monkeypatch.setattr("desktop_ergebnis_dq.fehler_protokollieren", lambda *_a: None)
    monkeypatch.setattr("desktop_ergebnis_dq.meldung_protokollieren", lambda *_a: None)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    zeile = tab.zeile_von(dk)
    if andere_zeile:
        tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    else:
        tab.punkte_eintragen(zeile, "Trümmerfeld", 50, 30)
    tab.tabelle.setCurrentCell(zeile, _DQ_SPALTE)
    tab.tabelle.editItem(tab.tabelle.item(zeile, _DQ_SPALTE))
    auswahl = _offenes_feld(tab)
    auswahl.setCurrentIndex(auswahl.findData("ohne_grund"))
    with monkeypatch.context() as m:
        m.setattr("desktop_ergebnis_dq.dq_vorschau",
                  lambda *_a, **_k: (_ for _ in ()).throw(sqlite3.OperationalError("disk I/O error")))
        assert tab.hat_ungespeicherte_aenderungen()
    assert tab.dq_grund(zeile) is None
    assert tab.speichern_btn.text() == ("2 Änderungen speichern" if andere_zeile else "1 Änderung speichern")
    tab.alle_speichern(meldungen=False)
    assert tab.speichern_btn.text() == "Alles gespeichert" and get_ergebnis(conn, dk)["disqualifiziert"] == 1


# --- Offenes Feld und gewählte Zelle gehören zusammen -----------------------------------------------------


def _zweiter_klick_an(qtbot, tab, zeile, spalte, dazwischen):
    """Doppelklick mit Press, Release, DblClick, Release; `dazwischen` läuft zwischen den beiden Klicks."""
    flaeche, punkt = tab.tabelle.viewport(), tab.zellrechteck(zeile, spalte).center()
    qtbot.mouseClick(flaeche, Qt.LeftButton, pos=punkt)
    dazwischen()
    qtbot.mouseDClick(flaeche, Qt.LeftButton, pos=punkt)
    qtbot.mouseRelease(flaeche, Qt.LeftButton, pos=punkt)


@pytest.mark.parametrize("dazwischen", ["tab", "sortieren"])
def test_doppelklick_waehlt_die_zelle_deren_feld_er_oeffnet(qtbot, fenster_mit_drei_starts, dazwischen):
    _fenster, tab, (dk, ed, _) = fenster_mit_drei_starts
    zeile, spalte = tab.zeile_von(dk), _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0]

    def zelle_wechselt():
        if dazwischen == "tab":
            qtbot.keyClick(tab.tabelle, Qt.Key_Tab)
        else:
            tab._spalte_geklickt(NAME_SPALTE)
            tab._spalte_geklickt(NAME_SPALTE)

    _zweiter_klick_an(qtbot, tab, zeile, spalte, zelle_wechselt)
    offen = [feld for _index, feld in tab.tabelle._offene_felder()]
    if offen:  # nach dem Sortieren liegt unter der Maus evtl. ein Start ohne diese Disziplin
        assert (offen[0].zeile, offen[0].spalte) == (tab.tabelle.currentRow(), tab.tabelle.currentColumn())
    if dazwischen == "tab":
        assert len(offen) == 1 and (offen[0].zeile, offen[0].spalte) == (zeile, spalte)
    else:
        assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (zeile, spalte)


@pytest.mark.parametrize("weg", ["strg_s", "knopf", "ansicht", "schliessen"])
def test_offenes_feld_wird_auch_neben_der_gewaehlten_zelle_uebernommen(qtbot, fenster_mit_drei_starts, monkeypatch, weg):
    """Zweite Sicherung: Die getippte Zahl geht nicht verloren, egal welche Zelle gewählt ist."""
    fenster, tab, (dk, ed, _) = fenster_mit_drei_starts
    spalte, spalte2 = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"]
    eintragen_ergebnis(tab.conn, dk, "Trümmerfeld", 45, 30)
    tab.aktualisieren()
    zeile = tab.zeile_von(dk)
    tab.tabelle.setCurrentCell(zeile, spalte2)
    tab.tabelle.editItem(tab.tabelle.item(zeile, spalte))  # so stand es vorher nach dem Doppelklick
    feld = tab.tabelle.indexWidget(tab.tabelle.model().index(zeile, spalte))
    assert _offenes_feld(tab) is None and feld is not None
    feld.selectAll()
    qtbot.keyClicks(feld, "22")
    rueckfragen_beantworten(monkeypatch, QMessageBox.Save)
    if weg == "strg_s":
        qtbot.keyClick(feld, Qt.Key_S, Qt.ControlModifier)
    elif weg == "knopf":
        tab.speichern_btn.click()
    elif weg == "ansicht":
        fenster.rahmen.oeffnen("ueberblick")
    else:
        assert fenster._beenden_vorbereiten()
    assert get_ergebnis(tab.conn, dk)["suche_truemmerfeld"] == 22
    assert tab.tabelle._offene_felder() == []


def test_auswahlliste_neben_der_gewaehlten_zelle_wird_uebernommen(qtbot, fenster_mit_drei_starts):
    _fenster, tab, (dk, _, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(dk)
    tab.tabelle.setCurrentCell(zeile, NAME_SPALTE)
    tab.tabelle.editItem(tab.tabelle.item(zeile, _DQ_SPALTE))
    auswahl = tab.tabelle.indexWidget(tab.tabelle.model().index(zeile, _DQ_SPALTE))
    auswahl.setCurrentIndex(auswahl.findData("ohne_grund"))
    tab._von_hand_speichern()
    assert get_ergebnis(tab.conn, dk)["disqualifiziert"] == 1


# --- Funde aus dem UX-Test vom 24.12.2026 -------------------------------------------------------------

_SUCHE, _ANZEIGE = _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"]


def _getippt(qtbot, feld, text):
    """Tippt und liefert den Feldinhalt danach."""
    qtbot.keyClicks(feld, text)
    return feld.text()


@pytest.mark.parametrize("weg", ["seitenleiste", "strg_f"])
def test_alter_suchtext_ist_markiert_und_wird_ersetzt(qtbot, fenster_mit_drei_starts, weg):
    """Aus „9“ wurde nach der Rückkehr „99“."""
    fenster, tab, _ = fenster_mit_drei_starts
    suche = tab.filter_name
    suche.setFocus()
    assert _getippt(qtbot, suche, "12") == "12"  # beim Tippen wird nichts markiert
    if weg == "seitenleiste":
        fenster.rahmen.oeffnen("teilnehmer")
        qtbot.mouseClick(fenster.rahmen.seitenleiste.knopf("ergebnisse"), Qt.LeftButton)
        assert suche.selectedText() == "12"
        suche.setFocus()
    else:
        qtbot.keyClick(suche, Qt.Key_F, Qt.ControlModifier)
    assert _getippt(qtbot, suche, "9") == "9"


@pytest.mark.parametrize("grund", [Qt.ActiveWindowFocusReason, Qt.PopupFocusReason, Qt.MenuBarFocusReason])
def test_programmwechsel_und_menue_beim_tippen_markieren_die_suche_nicht(qtbot, fenster_mit_drei_starts, grund):
    """ActiveWindow kommt auch nach dem Wiederherstellen des verkleinerten Fensters."""
    _fenster, tab, _ = fenster_mit_drei_starts
    tab.filter_name.setFocus()
    qtbot.keyClicks(tab.filter_name, "1")
    for art in (QEvent.FocusOut, QEvent.FocusIn):
        QApplication.sendEvent(tab.filter_name, QFocusEvent(art, grund))
    assert _getippt(qtbot, tab.filter_name, "2") == "12"


def test_mausklick_setzt_in_der_suche_nur_den_cursor(qtbot, fenster_mit_drei_starts):
    _fenster, tab, _ = fenster_mit_drei_starts
    tab.filter_name.setText("1")
    tab.tabelle.setFocus()
    qtbot.mouseClick(tab.filter_name, Qt.LeftButton, pos=QPoint(tab.filter_name.width() - 60, 10))
    assert tab.filter_name.hasFocus() and tab.filter_name.selectedText() == ""
    assert _getippt(qtbot, tab.filter_name, "2") == "12"


@pytest.mark.parametrize("von", ["seitenleiste", "rueckgaengig", "alle", "dq_fenster"])
def test_strg_s_wirkt_in_der_ganzen_ansicht_und_meldet_sich(qtbot, fenster_mit_drei_starts, monkeypatch, von):
    fenster, tab, (dk, ed, flaeche) = fenster_mit_drei_starts
    fenster.rahmen.seitenleiste.knopf("ergebnisse").setFocus()  # dort liegt der Fokus nach der Wahl mit der Tastatur
    tab.punkte_eintragen(tab.zeile_von(dk), "Trümmerfeld", "50", "30")
    if von == "rueckgaengig":
        tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", "40", "")
        tab.rueck_btn.click()
    elif von == "alle":
        tab.chip_alle.click()
    elif von == "dq_fenster":
        monkeypatch.setattr(QMessageBox, "exec", lambda f: f.buttons()[0].click())
        tab._dq_auswaehlen(tab.zeile_von(flaeche), "sozialvertraeglichkeit")
    tab.status_label.setText("")
    QTest.keyClick(QApplication.focusWidget(), Qt.Key_S, Qt.ControlModifier)
    assert get_ergebnis(fenster.conn, dk)["suche_truemmerfeld"] == 50
    assert "gespeichert" in tab.status_label.text() and tab.status_label.isVisible()


@pytest.mark.parametrize("liste_offen", [True, False])
@pytest.mark.parametrize("taste", [Qt.Key_Delete, Qt.Key_Backspace])
@pytest.mark.parametrize("spalte", [_DQ_SPALTE, _ABBRUCH_SPALTE])
def test_entf_nimmt_auch_nach_einem_mausklick_zurueck(qtbot, fenster_mit_drei_starts, monkeypatch, spalte, taste,
                                                      liste_offen):
    """Der Klick klappt die Liste gleich auf; dort tat Entf nichts, obwohl Hilfe und Handbuch es versprechen."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)
    monkeypatch.setattr(QMessageBox, "exec", lambda f: f.buttons()[0].click())
    zeile = tab.zeile_von(ed)
    if spalte == _DQ_SPALTE:
        tab.status_setzen(zeile, dq=True)
    else:
        tab.status_setzen(zeile, abbruch="krankheit")
    ort = tab.tabelle.visualRect(tab.tabelle.model().index(zeile, spalte)).center()
    qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=ort)
    (_index, auswahl), = tab.tabelle._offene_felder()
    qtbot.waitUntil(lambda: auswahl.view().isVisible())
    if not liste_offen:
        auswahl.hidePopup()
    qtbot.keyClick(auswahl.view() if liste_offen else auswahl, taste)
    assert tab.tabelle.item(zeile, spalte).text() == ""
    assert tab.tabelle._offene_felder() == [] and not auswahl.view().isVisible()


@pytest.mark.parametrize("taste", [Qt.Key_Delete, Qt.Key_Backspace])
def test_entf_leert_ein_angeklicktes_punktefeld(qtbot, fenster_mit_drei_starts, taste):
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.punkte_eintragen(zeile, "Trümmerfeld", "40", "20")
    index = tab.tabelle.model().index(zeile, _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Trümmerfeld"][0])
    qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=tab.tabelle.visualRect(index).center())
    qtbot.keyClick(QApplication.focusWidget(), taste)
    assert tab.punkte(zeile, "Trümmerfeld") == ("", "20")
    tab.punkte_eintragen(zeile, "Trümmerfeld", "", "")


def test_nach_dem_dq_fenster_liegt_der_fokus_in_der_tabelle(qtbot, fenster_mit_drei_starts, monkeypatch):
    fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    fenster.rahmen.seitenleiste.knopf("ergebnisse").setFocus()
    monkeypatch.setattr(QMessageBox, "exec", lambda f: f.buttons()[0].click())
    tab._dq_auswaehlen(tab.zeile_von(ed), "sozialvertraeglichkeit")
    assert tab.tabelle.hat_fokus()


def test_strg_s_meldet_sich_auch_neben_dem_hinweis_zur_eingabe(qtbot, fenster_mit_drei_starts):
    """Ein Komma als erstes Zeichen fällt nur weg; sein Hinweis verdeckte die Meldung."""
    _fenster, tab, _ = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), ",45")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)
    tab.tabelle.offenen_editor_beenden(uebernehmen=False)
    tab.punkte_eintragen(tab.tabelle.currentRow(), "Trümmerfeld", "", "")
    qtbot.keyClicks(tab.zelle_bearbeiten(tab.tabelle.currentRow(), "Trümmerfeld", "suche"), ",")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_S, Qt.ControlModifier)
    assert tab.status_label.text() == "Keine Änderungen zu speichern." and tab.status_label.isVisible()


_VERLASSEN = ["enter", "tab", "umschalt_tab", "runter", "hoch", "bild_ab", "bild_auf", "strg_f", "suche", "zelle", "kopf",
              "filter", "chip"]


def _verlassen(qtbot, tab, weg):
    feld = _offenes_feld(tab)
    tasten = {"enter": (Qt.Key_Return, Qt.NoModifier), "tab": (Qt.Key_Tab, Qt.NoModifier),
              "umschalt_tab": (Qt.Key_Backtab, Qt.ShiftModifier), "runter": (Qt.Key_Down, Qt.NoModifier),
              "hoch": (Qt.Key_Up, Qt.NoModifier), "bild_ab": (Qt.Key_PageDown, Qt.NoModifier),
              "bild_auf": (Qt.Key_PageUp, Qt.NoModifier), "strg_f": (Qt.Key_F, Qt.ControlModifier)}
    if weg in tasten:
        qtbot.keyClick(feld, *tasten[weg])
    elif weg == "zelle":
        qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=tab.zellrechteck(0, _ANZEIGE).center())
    elif weg == "kopf":
        kopf = tab.tabelle.horizontalHeader()
        qtbot.mouseClick(kopf.viewport(), Qt.LeftButton, pos=QPoint(kopf.sectionViewportPosition(NAME_SPALTE) + 10, 10))
    else:
        ziel = {"suche": tab.filter_name, "filter": tab.filter_combo, "chip": tab.chip_offen}[weg]
        qtbot.mouseClick(ziel, Qt.LeftButton)


@pytest.mark.parametrize("weg", _VERLASSEN)
@pytest.mark.parametrize("getippt", ["505", "4,5", "45,", "65"])
def test_unzulaessige_eingabe_bleibt_auf_jedem_weg_stehen(qtbot, fenster_mit_drei_starts, weg, getippt):
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    tab.filter_name.setText("")
    feld = _offenes_feld(tab)
    assert feld is not None
    qtbot.keyClicks(feld, getippt)
    _verlassen(qtbot, tab, weg)
    qtbot.wait(20)
    assert _offenes_feld(tab) is feld and feld.text() == getippt and feld.hasFocus()
    assert "Rücktaste löscht, Esc verwirft." in tab.feld_hinweis.text() and tab.feld_hinweis.isVisible()
    assert not tab.chip_offen.isChecked() and tab._sortierspalte is None
    # Berichtigt geht es auf demselben Weg weiter.
    qtbot.keyClick(feld, Qt.Key_Backspace)
    qtbot.keyClicks(feld, "55")
    _verlassen(qtbot, tab, weg)
    qtbot.wait(20)
    assert tab.tabelle.item(tab.zeile_von(ed), _SUCHE).text() == "55"


def test_klick_verlaesst_ein_schon_eingetragenes_ungueltiges_feld(qtbot, fenster_mit_drei_starts):
    """Nichts getippt, also geht nichts verloren."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche=65)
    tab.zelle_bearbeiten(tab.zeile_von(ed), "Trümmerfeld", "suche")
    qtbot.mouseClick(tab.filter_name, Qt.LeftButton)
    assert tab.tabelle._offene_felder() == [] and tab.filter_name.hasFocus()
    assert tab.tabelle.item(tab.zeile_von(ed), _SUCHE).text() == "65"


@pytest.mark.parametrize("wert", ["65", "45,"])
@pytest.mark.parametrize("weg", ["enter", "tab", "umschalt_tab", "runter", "hoch", "bild_ab", "bild_auf", "strg_f"])
def test_schon_eingetragener_ungueltiger_wert_haelt_nicht_auf(qtbot, fenster_mit_drei_starts, weg, wert):
    """Nur wieder geöffnet und nichts getippt: Der Wert bleibt rot, die Eingabe geht im nächsten Feld weiter."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    qtbot.keyClicks(tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche"), wert)
    tab.tabelle.offenen_editor_beenden()
    feld = tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche")
    assert feld.text() == wert
    _verlassen(qtbot, tab, weg)
    assert _offenes_feld(tab) is not feld
    if weg in ("enter", "tab"):
        assert tab.tabelle.currentColumn() == _ANZEIGE
        assert _offenes_feld(tab).hasFocus()
        qtbot.keyClicks(_offenes_feld(tab), "30")
        tab.tabelle.offenen_editor_beenden()
        assert tab.tabelle.item(zeile, _ANZEIGE).text() == "30"
    elif weg == "strg_f":
        assert tab.filter_name.hasFocus()
    assert tab.zellzustand(zeile, "Trümmerfeld", "suche")["zu_hoch"]  # schließt ein offenes Feld


@pytest.mark.parametrize("taste", ["1", "f1", "n", "menue", "neu_laden", "rechtsklick", "programmwechsel"])
def test_getippter_zu_hoher_wert_geht_auf_keinem_anderen_weg_verloren(qtbot, fenster_mit_drei_starts, monkeypatch, taste):
    """Wege aus der Ansicht oder dem Fenster: Der Wert steht danach noch im Feld oder rot in der Zelle."""
    fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    monkeypatch.setattr(QMessageBox, "exec", lambda f: 0)
    monkeypatch.setattr("app._ausfuehren", lambda dialog: dialog.deleteLater())  # Hilfe
    fenster.teilnehmer_tab.hinzufuegen_btn.blockSignals(True)  # Strg+N: ohne das Fenster
    _suchen(qtbot, tab, "12")
    feld = _offenes_feld(tab)
    qtbot.keyClicks(feld, "505")
    if taste in ("1", "f1", "n"):
        qtbot.keyClick(feld, {"1": Qt.Key_1, "f1": Qt.Key_F1, "n": Qt.Key_N}[taste],
                       Qt.NoModifier if taste == "f1" else Qt.ControlModifier)
    elif taste == "menue":
        qtbot.mouseClick(fenster.rahmen.seitenleiste.knopf("teilnehmer"), Qt.LeftButton)
    elif taste == "neu_laden":
        tab._aktualisieren_mit_rueckfrage()
    elif taste == "rechtsklick":
        qtbot.mouseClick(tab.tabelle.viewport(), Qt.RightButton, pos=tab.zellrechteck(0, NAME_SPALTE).center())
    else:
        QApplication.sendEvent(feld, QFocusEvent(QEvent.FocusOut, Qt.ActiveWindowFocusReason))
    offen = _offenes_feld(tab)
    assert (offen is feld and offen.text() == "505") or tab.tabelle.item(tab.zeile_von(ed), _SUCHE).text() == "505"
    tab.tabelle.offenen_editor_beenden()
    assert tab.hat_ungespeicherte_aenderungen()


@pytest.mark.parametrize("pause", [0, 100, 700])
@pytest.mark.parametrize("weg", ["gewaehlte", "andere", "doppelklick", "doppelklick_gewaehlte", "klick_f2"])
def test_nach_dem_klick_zaehlt_jede_getippte_ziffer(qtbot, fenster_mit_drei_starts, weg, pause):
    """Klick auf die schon gewählte Zelle: Qt wartet auf einen Doppelklick und verwarf solange jede Taste. Aus „41“
    wurde so 1."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.punkte_eintragen(zeile, "Trümmerfeld", 50, 30)
    tab.tabelle.setCurrentCell(zeile, _ANZEIGE if weg in ("andere", "doppelklick") else _SUCHE)
    tab.filter_name.setFocus()
    ansicht, ort = tab.tabelle.viewport(), tab.zellrechteck(zeile, _SUCHE).center()
    qtbot.mouseClick(ansicht, Qt.LeftButton, pos=ort)
    if weg.startswith("doppelklick"):
        ziel = _offenes_feld(tab) or ansicht  # beim zweiten Klick liegt das Feld schon unter der Maus
        QTest.mouseDClick(ziel, Qt.LeftButton, Qt.NoModifier, ziel.rect().center() if ziel is not ansicht else ort)
    elif weg == "klick_f2":
        qtbot.keyClick(QApplication.focusWidget(), Qt.Key_F2)
    qtbot.wait(pause)
    qtbot.keyClicks(QApplication.focusWidget(), "4")
    qtbot.wait(700)  # länger als ein Doppelklick
    qtbot.keyClicks(QApplication.focusWidget(), "1")
    assert _offenes_feld(tab).text() == "41"
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Return)
    assert tab.tabelle.item(zeile, _SUCHE).text() == "41"


def test_doppelklick_ins_offene_feld_markiert_auch_eine_kommazahl_ganz(qtbot, fenster_mit_drei_starts):
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    qtbot.keyClicks(tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche"), "4,5")
    tab.tabelle.offenen_editor_beenden()
    feld = tab.zelle_bearbeiten(zeile, "Trümmerfeld", "suche")
    QTest.mouseDClick(feld, Qt.LeftButton, Qt.NoModifier, feld.rect().center())
    assert feld.selectedText() == "4,5"


def test_klick_auf_das_notiz_symbol_der_gewaehlten_zelle_oeffnet_kein_feld(qtbot, fenster_mit_drei_starts):
    """Sonst träfe der zweite Klick des Doppelklicks das Feld statt der Notiz."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.tabelle.item(zeile, _SUCHE).setData(_NOTIZ_ROLLE, "Hund war unruhig")
    tab.tabelle.setCurrentCell(zeile, _SUCHE)
    symbol = _notiz_symbol_rechteck(tab.zellrechteck(zeile, _SUCHE)).center()
    qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=symbol)
    assert _offenes_feld(tab) is None


def test_strg_z_wirkt_mit_dem_fokus_in_der_seitenleiste(qtbot, fenster_mit_drei_starts):
    fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, None)
    knopf = fenster.rahmen.seitenleiste.knopf("ergebnisse")
    knopf.setFocus()
    qtbot.keyClick(knopf, Qt.Key_Z, Qt.ControlModifier)
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("", "")
    qtbot.keyClick(knopf, Qt.Key_Z, Qt.ControlModifier)
    assert tab.status_label.text() == "Es gibt nichts mehr zurückzunehmen."


@pytest.mark.parametrize("danach", ["nichts", "rueckgaengig", "speichern"])
def test_strg_z_aendert_nach_einer_punkteaenderung_nicht_die_suche(qtbot, fenster_mit_drei_starts, danach):
    _fenster, tab, _ = fenster_mit_drei_starts
    suche = tab.filter_name
    _suchen(qtbot, tab, "11")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Escape)
    _suchen(qtbot, tab, "12")
    _tippen(qtbot, tab, "50")
    _tippen(qtbot, tab, "30")  # zurück in der Suche
    assert suche.hasFocus() and suche.selectedText() == "12"
    if danach == "speichern":
        qtbot.keyClick(suche, Qt.Key_S, Qt.ControlModifier)
    else:
        qtbot.keyClick(suche, Qt.Key_Z, Qt.ControlModifier)
        assert tab.status_label.text().startswith("Rückgängig gemacht")
    qtbot.keyClick(suche, Qt.Key_Z, Qt.ControlModifier)
    assert suche.text() == "12"
    assert tab.status_label.text() == "Es gibt nichts mehr zurückzunehmen." and tab.status_label.isVisible()
    if danach == "nichts":  # gerade Getipptes lässt sich weiter zurücknehmen
        qtbot.keyClicks(suche, "7")
        qtbot.keyClick(suche, Qt.Key_Z, Qt.ControlModifier)
        assert suche.text() == "12"


def test_strg_z_ohne_schritt_laesst_das_offene_feld_offen(qtbot, fenster_mit_drei_starts):
    _fenster, tab, _ = fenster_mit_drei_starts
    _suchen(qtbot, tab, "12")
    feld = _offenes_feld(tab)
    qtbot.keyClick(feld, Qt.Key_Z, Qt.ControlModifier)
    assert _offenes_feld(tab) is feld and tab.status_label.text() == "Es gibt nichts mehr zurückzunehmen."


def test_enter_in_der_suche_oeffnet_zuerst_das_ungueltige_feld(qtbot, fenster_mit_drei_starts):
    _fenster, tab, (dk, _, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(dk)
    tab.punkte_eintragen(zeile, "Trümmerfeld", 50, 30)
    tab.punkte_eintragen(zeile, "Behältnisstrecke", 65, 30)
    _suchen(qtbot, tab, "11")
    assert tab.tabelle.currentColumn() == _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Behältnisstrecke"][0]
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Backspace)
    _tippen(qtbot, tab, "55")
    _suchen(qtbot, tab, "11")
    assert tab.tabelle.currentColumn() == _ERGEBNIS_SPALTEN_JE_DISZIPLIN["Flächensuche"][0]


@pytest.mark.parametrize("suche, anzeige, erwartet, nicht", [
    (65, None, ["Suche höchstens 60 Punkte (eingegeben: 65)", "Bitte Suche UND Anzeige eintragen"], []),
    (None, 45, ["Anzeige höchstens 40 Punkte (eingegeben: 45)", "Bitte Suche UND Anzeige eintragen"], []),
    (65, 30, ["Suche höchstens 60 Punkte (eingegeben: 65)"], ["UND"]),
    (50, None, ["Bitte Suche UND Anzeige eintragen"], ["höchstens"]),
])
def test_speichern_nennt_je_zeile_den_wahren_grund(qtbot, drei_starts, monkeypatch, suche, anzeige, erwartet, nicht):
    conn, (_, ed, _) = drei_starts
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", suche, anzeige)
    tab.alle_speichern()
    zeile = next(z for z in warnungen[0].splitlines() if z.startswith("Esch"))
    assert all(text in zeile for text in erwartet) and not any(text in zeile for text in nicht)


def _fenster_mit_langen_namen(qtbot, termin):
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV", datum="2027-03-13")
    for nr in range(1, 21):
        _teilnehmer_anlegen(conn, nachname=f"Obermüller-Tannenberg {nr}", vorname="Maximiliane", startnummer=nr,
                            rufname_hund="Zorro vom Eichenhain", art="DK", disziplin=None)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster._an_bildschirm_anpassen = lambda: None
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    return fenster, fenster.ergebnis_tab


def test_schrift_kopf_und_zeilenhoehe_bleiben_bei_jedem_grund_gleich(qtbot, termin, darstellung_speicher):
    """Bei „Sehr groß“ schrumpfte nach „Sozialverträglichkeit“ die Schrift der ganzen Tabelle."""
    fenster, tab = _fenster_mit_langen_namen(qtbot, termin)
    t = tab.tabelle
    try:
        for stufe in ("normal", "gross", "sehr_gross"):
            fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
            fenster.rahmen.oeffnen("ergebnisse", rueckfrage=False)
            for breite in (1280, 1366, 1920):
                fenster.resize(breite, 760)
                QApplication.processEvents()

                def stand():
                    return t.font().pointSizeF(), t.rowHeight(0), t.horizontalHeader().height()

                vorher = stand()
                for zeile, werte in enumerate(({"dq": "sozialvertraeglichkeit"}, {"dq": "fehlverhalten_hf"},
                                               {"abbruch": "verletzung_hund"}, {"abbruch": "fehlverhalten"})):
                    tab.status_setzen(zeile, **werte)
                    assert stand() == vorher, (stufe, breite, werte)
                    # Qt rechnet den Rollbalken erst im nächsten Durchlauf nach.
                    qtbot.waitUntil(lambda: t.horizontalScrollBar().maximum() == 0, timeout=2000)
                for zeile in range(4):
                    tab.status_setzen(zeile, dq=False, abbruch=False)
    finally:
        fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()
        tab.alle_speichern()


def test_hoechstpunkte_stehen_in_jeder_schriftstufe_im_kopf(qtbot, termin, darstellung_speicher):
    fenster, tab = _fenster_mit_langen_namen(qtbot, termin)
    kopf = tab.tabelle.horizontalHeader()
    try:
        for stufe in ("normal", "gross", "sehr_gross"):
            fenster.einstellungen_ansicht.schrift_knoepfe[stufe].click()
            fenster.rahmen.oeffnen("ergebnisse", rueckfrage=False)
            for breite in (1280, 1366, 1920):
                fenster.resize(breite, 760)
                QApplication.processEvents()
                gemalt = []
                echt = QPainter.drawText
                QPainter.drawText = lambda p, *args: gemalt.append(args[-1]) or echt(p, *args)
                try:
                    kopf.grab()
                finally:
                    QPainter.drawText = echt
                assert sum(text.endswith("/60") for text in gemalt) == 3, (stufe, breite, gemalt)
                assert sum(text.endswith("/40") for text in gemalt) == 3, (stufe, breite, gemalt)
    finally:
        fenster.einstellungen_ansicht.schrift_knoepfe["normal"].click()


@pytest.mark.parametrize("spalte, code, kurz, voll", [
    (_DQ_SPALTE, "fehlverhalten_hf", "Unsportlich", "Unsportliches Verhalten des Hundeführers"),
    (_ABBRUCH_SPALTE, "verletzung_hund", "Hu", "Verletzung Hund"),
])
def test_offene_auswahl_zeigt_kurzform_und_vollen_text_in_der_liste(qtbot, termin, darstellung_speicher, spalte, code,
                                                                    kurz, voll):
    """Während der Rückfrage stand „Unsportli“ in der schmalen Zelle."""
    fenster, tab = _fenster_mit_langen_namen(qtbot, termin)
    fenster.resize(1366, 760)
    QApplication.processEvents()
    t = tab.tabelle
    t.setCurrentCell(0, spalte)
    t.editItem(t.item(0, spalte))
    auswahl = t.indexWidget(t.model().index(0, spalte))
    auswahl.setCurrentIndex(auswahl.findData(code))
    text = auswahl.sichtbarer_text()
    assert text.startswith(kurz) and QFontMetrics(auswahl.font()).horizontalAdvance(text) <= auswahl.textplatz()
    assert voll in auswahl.toolTip() or code == "fehlverhalten_hf" and "Hundeführers" in auswahl.toolTip()
    auswahl.showPopup()
    liste = auswahl.view()
    assert liste.viewport().width() >= max(liste.sizeHintForIndex(auswahl.model().index(i, 0)).width()
                                           for i in range(auswahl.count()))
    auswahl.hidePopup()
    t.offenen_editor_beenden(uebernehmen=False)


# --- UX-Test 12/2026, zweite Runde: leere Suche, Esc, Auswahllisten per Tastatur --------------------------


def _alles_eintragen(tab):
    for zeile, t in enumerate(tab._teilnehmer_je_zeile):
        for disziplin in tab._boxen_je_zeile[zeile]:
            tab.punkte_eintragen(zeile, disziplin, 50, 30)


@pytest.mark.parametrize("nur_offene", [True, False])
def test_enter_in_der_leeren_suche_oeffnet_das_erste_offene_feld(qtbot, drei_starts, nur_offene):
    """Sabine (S5): „Nur offene“, Enter, Punkte tippen: Nichts öffnete sich, die Punkte standen in der Suche."""
    conn, (dk, ed, _) = drei_starts
    for disziplin in _ERGEBNIS_SPALTEN_JE_DISZIPLIN:
        eintragen_ergebnis(conn, dk, disziplin, 50, 30)
    eintragen_ergebnis(conn, ed, "Trümmerfeld", 50, None)
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    tab.chip_offen.setChecked(nur_offene)
    _suchen(qtbot, tab, "")
    assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(ed), _ANZEIGE)
    qtbot.keyClicks(QApplication.focusWidget(), "31")
    qtbot.keyClick(QApplication.focusWidget(), Qt.Key_Return)
    assert tab.punkte(tab.zeile_von(ed), "Trümmerfeld") == ("50", "31") and tab.filter_name.text() == ""
    # Der Cursor steht wieder in der leeren Suche: Enter führt zum nächsten offenen Start.
    qtbot.keyClick(QApplication.focusWidget(), Qt.Key_Return)
    assert tab._teilnehmer_je_zeile[tab.tabelle.currentRow()]["startnummer"] == 112 and _offenes_feld(tab) is not None


def test_enter_in_der_leeren_suche_beginnt_beim_unzulaessigen_wert(qtbot, drei_starts):
    conn, (_, ed, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _alles_eintragen(tab)
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 99)
    _suchen(qtbot, tab, "")
    assert (tab.tabelle.currentRow(), tab.tabelle.currentColumn()) == (tab.zeile_von(ed), _ANZEIGE)


@pytest.mark.parametrize("gespeichert, nur_offene, text", [
    (True, True, "Hier fehlen keine Punkte mehr. „Alle“ zeigt wieder alle Starts."),
    (True, False, "Hier fehlen keine Punkte mehr. Zum Ändern die Startnummer eingeben."),
    (False, True, "Hier fehlen keine Punkte mehr. Bitte noch speichern (Strg+S)."),
])
def test_enter_in_der_leeren_suche_sagt_wenn_nichts_fehlt(qtbot, drei_starts, gespeichert, nur_offene, text):
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _alles_eintragen(tab)
    tab.status_setzen(tab.zeile_von(dk), dq=True)
    if gespeichert:
        tab.alle_speichern(meldungen=False)
    tab.chip_offen.setChecked(nur_offene)
    _suchen(qtbot, tab, "")
    assert tab.status_label.text() == text and _offenes_feld(tab) is None


def test_enter_in_der_leeren_suche_ueberspringt_abgebrochene_starts(qtbot, drei_starts):
    """Ein abgebrochener Start ist mit leeren Feldern fertig; getippte Punkte verfälschten seine Teilbewertung."""
    conn, (dk, ed, flaeche) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    tab.status_setzen(tab.zeile_von(dk), abbruch="ungehorsam")
    tab.alle_speichern(meldungen=False)
    assert tab.status(tab.zeile_von(dk))[1]
    _suchen(qtbot, tab, "")
    assert tab.tabelle.currentRow() == tab.zeile_von(ed) and _offenes_feld(tab) is not None
    tab.punkte_eintragen(tab.zeile_von(ed), "Trümmerfeld", 50, 30)
    tab.punkte_eintragen(tab.zeile_von(flaeche), "Flächensuche", 50, 30)
    tab.alle_speichern(meldungen=False)
    _suchen(qtbot, tab, "")
    assert tab.status_label.text().startswith("Hier fehlen keine Punkte mehr.")


def test_enter_in_der_leeren_suche_ohne_starts_sagt_es(qtbot, conn):
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _suchen(qtbot, tab, "")
    assert tab.status_label.text() == "Noch keine Starts gemeldet."


def test_esc_leert_die_suche_aber_nicht_das_punktefeld(qtbot, drei_starts):
    """S6: wie unter „Teilnehmer“."""
    conn, _ = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _suchen(qtbot, tab, "12")
    qtbot.keyClicks(_offenes_feld(tab), "4")
    qtbot.keyClick(_offenes_feld(tab), Qt.Key_Escape)
    assert tab.filter_name.text() == "12" and tab.punkte(tab.tabelle.currentRow(), "Trümmerfeld") == ("", "")
    qtbot.keyClick(tab.filter_name, Qt.Key_Escape)
    assert tab.filter_name.text() == "" and tab._anzahl_gezeigt == 3


@pytest.mark.parametrize("spalte", [_ABBRUCH_SPALTE, _DQ_SPALTE])
@pytest.mark.parametrize("taste", [Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter, Qt.Key_F2])
def test_auswahllisten_oeffnen_mit_denselben_tasten(qtbot, drei_starts, spalte, taste):
    """S7: „Abbruch“ und „Disqualifiziert“ gleich; Pfeil und Enter wählen dann den ersten Grund."""
    conn, (dk, _, _) = drei_starts
    tab = _ergebnis_tab_gezeigt(qtbot, conn)
    _aktiv(qtbot, tab)
    zeile = tab.zeile_von(dk)
    tab.tabelle.setCurrentCell(zeile, spalte)
    qtbot.keyClick(tab.tabelle, taste)
    # Windows klappt die Liste mit einer Animation von rund 200 ms auf.
    qtbot.waitUntil(lambda: _offenes_feld(tab) is not None and _offenes_feld(tab).view().isVisible(), timeout=2000)
    liste = _offenes_feld(tab)
    qtbot.keyClick(liste.view(), Qt.Key_Down)
    qtbot.keyClick(liste.view(), Qt.Key_Return)
    qtbot.wait(20)
    assert _offenes_feld(tab) is None
    assert any(tab.status(zeile))


def test_klick_oeffnet_nur_die_schon_gewaehlte_punktezelle(qtbot, fenster_mit_drei_starts):
    """Der erste Klick wählt die Zelle, erst der zweite öffnet ihr Feld, und zwar sofort."""
    _fenster, tab, (_, ed, _) = fenster_mit_drei_starts
    zeile = tab.zeile_von(ed)
    tab.tabelle.setCurrentCell(zeile, _ANZEIGE)
    ort = tab.zellrechteck(zeile, _SUCHE).center()
    qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=ort)
    assert tab.tabelle.currentColumn() == _SUCHE and _offenes_feld(tab) is None
    qtbot.wait(QApplication.doubleClickInterval() + 100)
    assert _offenes_feld(tab) is None
    qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=ort)
    assert _offenes_feld(tab) is not None
