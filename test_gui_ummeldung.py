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


def test_ummeldung_fragt_auch_bei_altem_datumsformat(qtbot, conn, monkeypatch):
    """Funktionstest 16.12.2026 (N1): Ein Prüfungsdatum in der Altform früher Versionen („13.3.27“) zählt wie
    „2027-03-13“, sonst entfiele die Rückfrage."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, _ = _bearbeiten_dialog(qtbot, conn, stichtag="13.3.27")
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel_vorgabe")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [(TITEL, QMessageBox.No)]


def test_ummeldung_wortlaut_und_nein_bleibt_im_dialog(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("3")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="text")
    dialog._pruefen_und_akzeptieren()
    # A9 (UX-Test 12/2026): Wortlaut nennt PO 6.1 und dass die Prüfungsleitung entscheidet.
    assert fragen == ["Ummeldung weniger als 6 Tage vor der Prüfung (PO 6.1). Ob sie noch angenommen wird, "
                      "entscheidet die Prüfungsleitung. Trotzdem ändern?"]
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


#: Bereiche wie bei einem echten Termin; im Bereich von Trümmer LK 2 sind 21 und 22 schon vergeben.
BEREICHE = {"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (21, 40), "ED2-Flächensuche": (61, 80)}


def _ummelde_dialog(qtbot, conn, bereiche=BEREICHE, vergeben=frozenset({21, 22}), **kwargs):
    """Bearbeiten von Rex (Trümmer LK 1, Nr. 5); `gespeichert` sammelt die Speicheraufrufe."""
    gespeichert = []
    dialog = TeilnehmerDialog(
        vorhandener=_vorhandener_ed_teilnehmer(conn, 5), vergebene_nummern=set(vergeben), bereiche=bereiche,
        stichtag=PRUEFUNG.isoformat(), speichern=gespeichert.append, **kwargs,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, gespeichert


def test_ummeldung_vergibt_freie_nummer_im_neuen_bereich_ohne_bereichsfrage(qtbot, conn, monkeypatch):
    """Funktionstest 16.12.2026 (V3): Wechsel in eine andere Prüfung - die kleinste freie Nummer der neuen Prüfung
    statt der Rückfrage „Startnummer außerhalb des Bereichs“; zurück in der alten Prüfung wieder die alte Nummer."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, gespeichert = _ummelde_dialog(qtbot, conn)
    assert not dialog.startnummer_hinweis.isVisible()
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 23
    assert dialog.startnummer_hinweis.isVisible()
    assert dialog.startnummer_hinweis.text() == (
        "Neue Startnummer 23 aus dem Bereich 21–40 für „Trümmer LK 2“ (bisher 5). Nur falls die Richter schon im "
        "Browser Ergebnisse erfassen (Termin im Web veröffentlicht): die bisherige Nummer behalten – dort werden die "
        "Ergebnisse über die Startnummer zugeordnet.")
    dialog.stufe.setCurrentText("1")
    assert dialog.startnummer.value() == 5 and not dialog.startnummer_hinweis.isVisible()
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [] and dialog.result() == QDialog.Accepted
    assert gespeichert[0].ergebnis().startnummer == 23


def test_ummeldung_mit_ergebnissen_behaelt_die_nummer(qtbot, conn, monkeypatch):
    """Marco 16.12.2026: Mit gespeicherten Ergebnissen keine neue Nummer von selbst, nur ein Hinweis."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _ = _ummelde_dialog(qtbot, conn, hat_ergebnisse=True)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 5
    assert dialog.startnummer_hinweis.isVisible()
    assert dialog.startnummer_hinweis.text() == (
        "Startnummer 5 bleibt, weil schon Ergebnisse gespeichert sind; sie liegt außerhalb des Bereichs 21–40 "
        "für „Trümmer LK 2“.")
    dialog.stufe.setCurrentText("1")
    assert not dialog.startnummer_hinweis.isVisible()


def test_spaete_ummeldung_fragt_nur_nach_der_frist(qtbot, conn, monkeypatch):
    """Die Ummeldungs-Rückfrage (neue PO, weniger als 6 Tage) bleibt; die Bereichsfrage kommt nicht mehr davor."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, gespeichert = _ummelde_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [TITEL] and gespeichert[0].ergebnis().startnummer == 23


def test_ummeldung_ueber_die_auswahl_pruefung(qtbot, conn, monkeypatch):
    """Über die Auswahl „Prüfung“ ändern sich Art, LK und Disziplin nacheinander - am Ende zählt die neue Prüfung."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn, angebotene={"ED1-Trümmerfeld", "ED2-Flächensuche"})
    dialog.pruefung_auswahl.setCurrentIndex(dialog.pruefung_auswahl.findData("ED2-Flächensuche"))
    assert dialog.startnummer.value() == 61


@pytest.mark.parametrize("bereiche, vergeben, frage", [
    # Bereich der neuen Prüfung voll: Nummer bleibt, die Bereichsfrage wie bisher
    ({"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (21, 22)}, {21, 22}, "Startnummer außerhalb des Bereichs"),
    # neue Prüfung ohne Bereich: Nummer bleibt, keine Frage
    ({"ED1-Trümmerfeld": (1, 20)}, set(), None),
    # alte Nummer passt auch in den neuen Bereich: bleibt
    ({"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (1, 40)}, set(), None),
])
def test_ummeldung_behaelt_nummer_ohne_freien_platz(qtbot, conn, monkeypatch, bereiche, vergeben, frage):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn, bereiche=bereiche, vergeben=vergeben)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 5 and not dialog.startnummer_hinweis.isVisible()
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == ([frage] if frage else [])


def test_ummeldung_laesst_von_hand_geaenderte_nummer_stehen(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn)
    dialog.startnummer.setValue(33)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 33 and not dialog.startnummer_hinweis.isVisible()


def test_ummeldung_ohne_startnummer_bleibt_ohne(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    gespeichert = []
    dialog = TeilnehmerDialog(vorhandener=_vorhandener_ed_teilnehmer(conn, None), vergebene_nummern=set(),
                              bereiche=BEREICHE, stichtag=PRUEFUNG.isoformat(), speichern=gespeichert.append)
    qtbot.addWidget(dialog)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer_unbekannt.isChecked()
    dialog._pruefen_und_akzeptieren()
    assert gespeichert[0].ergebnis().startnummer is None


def test_heute_ist_das_echte_tagesdatum():
    assert desktop_dialoge_teilnehmer._heute() == datetime.date.today()
