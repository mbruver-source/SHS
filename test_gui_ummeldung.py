"""GUI-Tests: Rückfrage bei später Ummeldung in eine andere Leistungsklasse (neue PO 6.1,
Marco 15.12.2026: Rückfrage, keine Sperre, nur ab der neuen PO)."""

from __future__ import annotations

import datetime

import pytest
from PySide6.QtWidgets import QDialog, QMessageBox

import desktop_dialoge_teilnehmer
from desktop_dialoge import TeilnehmerDialog
from gui_hilfen import *  # noqa: F401,F403

PRUEFUNG = datetime.date(2027, 3, 13)
TITEL = "Ummeldung zu spät"


def _heute_setzen(monkeypatch, heute: datetime.date) -> None:
    monkeypatch.setattr(desktop_dialoge_teilnehmer, "_heute", lambda: heute)


def _bearbeiten_dialog(qtbot, conn, stichtag=PRUEFUNG.isoformat()):
    """Dialog für einen bestehenden ED-LK-1-Teilnehmer; `gespeichert` sammelt die Speicheraufrufe."""
    gespeichert = []
    dialog = TeilnehmerDialog(
        vorhandener=_vorhandener_ed_teilnehmer(conn, 5), vergebene_nummern=set(),
        stichtag=stichtag, speichern=gespeichert.append,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, gespeichert


@pytest.mark.parametrize("tage_vorher, gefragt", [(30, False), (6, False), (5, True), (0, True), (-2, True)])
def test_ummeldung_fragt_ab_fuenf_tagen_vor_der_pruefung(qtbot, conn, monkeypatch, tage_vorher, gefragt):
    """Genau 6 Tage vorher ist noch rechtzeitig; 5 Tage, der Prüfungstag und danach fragen."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=tage_vorher))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel_vorgabe")
    dialog._pruefen_und_akzeptieren()
    assert fragen == ([(TITEL, QMessageBox.No)] if gefragt else [])
    assert dialog.result() == QDialog.Accepted and len(gespeichert) == 1


def test_ummeldung_wortlaut_und_nein_bleibt_im_dialog(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("3")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="text")
    dialog._pruefen_und_akzeptieren()
    assert fragen == ["Ummeldung in eine andere Leistungsklasse laut Prüfungsordnung spätestens "
                      "6 Tage vor der Prüfung. Trotzdem ändern?"]
    assert dialog.result() != QDialog.Accepted and gespeichert == [] and dialog.isVisible()
    assert dialog.stufe.currentText() == "3"  # Eingabe bleibt stehen
    qtbot.waitUntil(dialog.stufe.hasFocus, timeout=WARTEZEIT_MS)


def test_ohne_wechsel_der_leistungsklasse_keine_rueckfrage(qtbot, conn, monkeypatch):
    """Andere Änderungen (auch eine andere Disziplin in derselben LK) fragen nicht."""
    _heute_setzen(monkeypatch, PRUEFUNG)
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.vorname.setText("Anders")
    dialog.disziplin.setCurrentText("Flächensuche")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and len(gespeichert) == 1


def test_neuer_teilnehmer_keine_rueckfrage(qtbot, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG)
    dialog = _teilnehmer_dialog_ausgefuellt(qtbot, stichtag=PRUEFUNG.isoformat())
    dialog.stufe.setCurrentText("3")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and dialog.result() == QDialog.Accepted


@pytest.mark.parametrize("stichtag", ["2026-12-31", None, "kein Datum"])
def test_alte_po_oder_ohne_datum_keine_rueckfrage(qtbot, conn, monkeypatch, stichtag):
    _heute_setzen(monkeypatch, datetime.date(2026, 12, 30))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn, stichtag=stichtag)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and len(gespeichert) == 1


def test_heute_ist_das_echte_tagesdatum():
    assert desktop_dialoge_teilnehmer._heute() == datetime.date.today()
