"""GUI-Tests: noch nicht gespeicherte Ergebnisse vor Sicherungen und Ausdrucken (desktop_ungespeichert.py,
UX-Test 24.12.2026: Beides entstand ohne Hinweis und ohne die Eingaben).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import datetime
import random
import re
import sqlite3
import zipfile

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton

import desktop_rangliste
import desktop_verwaltung
from app import HauptFenster
from db import (
    ALLE_DISZIPLINEN, berechne_auswertung, eintragen_ergebnis, get_ergebnis, init_db, set_veranstaltung,
    setze_ergebnis_status,
)
from desktop_gemeinsam import _DQ_SPALTE
from desktop_ungespeichert import VEROEFFENTLICHEN, ergebnisse_klaeren
from gui_hilfen import *  # noqa: F401,F403
from shs_core import ABBRUCH_GRUENDE, DQ_GRUENDE
from gui_hilfen import _konflikt_box_ersetzen, _teilnehmer_anlegen

_SICHERN, _ERSTELLEN = "Ohne diese Änderungen sichern", "Ohne diese Änderungen erstellen"
_ABGELEHNT = "Keine ganze Zahl, nicht gespeichert: Nr. 2 Esch, Flächensuche Suche „45,“."


@pytest.fixture
def offen(qtbot, termin, tmp_path, monkeypatch):
    """Nr. 1 mit gespeicherten Punkten (40/20), Nr. 2 ohne; der Termin liegt im Termine-Ordner. Der Speicherort für
    Sicherung und Ausdruck steht fest. Liefert (Fenster, Ansicht „Ergebnisse eintragen“, IDs, Zieldatei)."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2027-03-06")
    ids = [_teilnehmer_anlegen(conn, nachname=name, startnummer=nr, disziplin="Flächensuche")
           for nr, name in ((1, "Albers"), (2, "Esch"))]
    eintragen_ergebnis(conn, ids[0], "Flächensuche", 40, 20)
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path)
    monkeypatch.setattr("db_sicherung.termine_ordner", lambda: tmp_path)
    ziel = tmp_path / "ziel" / "datei"
    ziel.parent.mkdir()
    monkeypatch.setattr("app.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel), ""))
    monkeypatch.setattr(desktop_verwaltung.SicherungErstellenDialog, "exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr(desktop_verwaltung.SicherungErstellenDialog, "passwort", lambda self: None)
    ueberall_ersetzen(monkeypatch, "_ohne_nachfrage_lesen", lambda: False)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("ergebnisse")
    yield fenster, fenster.ergebnis_tab, ids, ziel
    for zeile in range(fenster.ergebnis_tab.zeilenanzahl()):
        fenster.ergebnis_tab.punkte_eintragen(zeile, "Flächensuche", 40, 20)


def _ablehnen(qtbot, tab, tid) -> None:
    qtbot.keyClicks(tab.zelle_bearbeiten(tab.zeile_von(tid), "Flächensuche", "suche"), "45,")
    tab.tabelle.offenen_editor_beenden()


def _punkte_in_der_sicherung(ziel, tmp_path, tid):
    with zipfile.ZipFile(ziel) as archiv:
        name, = [n for n in archiv.namelist() if n.endswith("test_termin.sqlite")]
        (tmp_path / "gelesen.sqlite").write_bytes(archiv.read(name))
    kopie = sqlite3.connect(tmp_path / "gelesen.sqlite")
    try:
        zeile = kopie.execute("SELECT suche_flaechensuche, anzeige_flaechensuche FROM ergebnisse WHERE teilnehmer_id = ?",
                              (tid,)).fetchone()
    finally:
        kopie.close()
    return zeile or (None, None)


def _sichern(qtbot, fenster) -> None:
    assert fenster.rahmen.oeffnen("sicherung", rueckfrage=False)
    knopf, = [k for k in fenster.rahmen.ansicht("sicherung").findChildren(QPushButton)
              if k.text() == "Sicherung erstellen…"]
    qtbot.mouseClick(knopf, Qt.LeftButton)


@pytest.mark.parametrize("knopf, erstellt, gesichert", [("Speichern", True, (50, 30)), (_SICHERN, True, (None, None)),
                                                        ("Abbrechen", False, None), (None, False, None)])
def test_sicherung_fragt_bei_ungespeicherten_ergebnissen(qtbot, offen, tmp_path, monkeypatch, knopf, erstellt, gesichert):
    fenster, tab, (_, esch), ziel = offen
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    _sichern(qtbot, fenster)
    (titel, text, knoepfe, vorgabe), = gefragt
    assert titel == "Ungespeicherte Ergebnisse" and vorgabe == "Speichern"
    assert knoepfe == ["Abbrechen", _SICHERN, "Speichern"] and "fehlen in der Sicherung" in text
    ansicht = fenster.rahmen.ansicht("sicherung")
    assert ziel.exists() == erstellt
    if erstellt:
        assert _punkte_in_der_sicherung(ziel, tmp_path, esch) == gesichert
    fehlt = "1 Ergebnis ist noch nicht gespeichert und fehlt in der Sicherung."
    if knopf == _SICHERN:
        assert fehlt in meldungen_hinweise[-1] and fehlt in ansicht.status_label.text()
        assert ansicht.letzte_label.text() == ("Dieser Termin wurde zuletzt heute gesichert. 1 Ergebnis ist noch nicht "
                                               "gespeichert und fehlt darin.")
    elif knopf == "Speichern":
        assert "gespeichert und" not in meldungen_hinweise[-1] + ansicht.status_label.text() + ansicht.letzte_label.text()
    assert tab.punkte(tab.zeile_von(esch), "Flächensuche") == ("50", "30")


@pytest.mark.parametrize("tage", [0, 7])  # am Prüfungstag und danach
def test_nach_dem_speichern_ist_die_sicherung_nicht_mehr_aktuell(qtbot, offen, monkeypatch, tage):
    fenster, tab, (_, esch), _ziel = offen
    heute = datetime.date(2027, 3, 6) + datetime.timedelta(tage)
    ueberall_ersetzen(monkeypatch, "_heute", lambda: heute)
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    _konflikt_box_ersetzen(monkeypatch, _SICHERN)
    _sichern(qtbot, fenster)
    fenster.rahmen.oeffnen("ergebnisse")
    tab.alle_speichern()
    fenster.rahmen.oeffnen("sicherung")
    zeile = fenster.rahmen.ansicht("sicherung").letzte_label
    assert zeile.text() == ("Dieser Termin wurde zuletzt heute gesichert. Danach wurde er geändert, das fehlt in der "
                            "Sicherung.")
    _sichern(qtbot, fenster)
    assert zeile.text() == "Dieser Termin wurde zuletzt heute gesichert."


@pytest.mark.parametrize("mit", [True, False])
def test_termin_ausserhalb_des_ordners_fragt_nur_wenn_er_mitgesichert_wird(qtbot, offen, tmp_path, monkeypatch, mit):
    fenster, tab, (_, esch), ziel = offen
    ordner = tmp_path / "Termine"
    ordner.mkdir()
    anderer = init_db(str(ordner / "anderer.sqlite"))
    set_veranstaltung(anderer, verein="HSV", datum="2027-04-10")
    anderer.close()
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: ordner)
    monkeypatch.setattr("db_sicherung.termine_ordner", lambda: ordner)
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    titel = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: titel.append(box.windowTitle()) or 0)
    wahl = {"Mitsichern" if mit else "Ohne ihn fortfahren", _SICHERN}
    monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: next(b for b in box.buttons() if b.text() in wahl))
    _sichern(qtbot, fenster)
    assert titel == ["Geöffneter Termin außerhalb des Termine-Ordners"] + ["Ungespeicherte Ergebnisse"] * mit
    with zipfile.ZipFile(ziel) as archiv:
        assert len([n for n in archiv.namelist() if n.endswith(".sqlite")]) == 1 + mit
    fehlt = "1 Ergebnis ist noch nicht gespeichert und fehlt in der Sicherung."
    assert (fehlt in meldungen_hinweise[-1]) == mit
    zeile = fenster.rahmen.ansicht("sicherung").letzte_label.text()
    assert zeile.startswith("Dieser Termin wurde zuletzt heute gesichert." if mit else "Für diesen Termin ist noch keine")


@pytest.mark.parametrize("suche, anzeige", [("50", ""), ("65", "30")])
@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_sicherung_mit_nicht_speicherbarem_ergebnis(qtbot, offen, tmp_path, monkeypatch, suche, anzeige, antwort):
    fenster, tab, (_, esch), ziel = offen
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", suche, anzeige)
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    fragen = rueckfragen_sammeln(monkeypatch, antwort)
    _konflikt_box_ersetzen(monkeypatch, "Speichern")
    _sichern(qtbot, fenster)
    assert len(warnungen) == 1 and "Esch" in warnungen[0]
    assert fragen == ["Nicht alle Ergebnisse konnten gespeichert werden (siehe vorherige Meldung).\n\n"
                      f"{_SICHERN}? Sie bleiben ungespeichert in der Tabelle stehen."]
    assert ziel.exists() == (antwort == QMessageBox.Yes)
    if ziel.exists():
        assert _punkte_in_der_sicherung(ziel, tmp_path, esch) == (None, None)
        assert "1 Ergebnis ist noch nicht gespeichert und fehlt in der Sicherung." in meldungen_hinweise[-1]


@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_sicherung_mit_abgelehnter_eingabe(qtbot, offen, monkeypatch, antwort):
    fenster, tab, (_, esch), ziel = offen
    _ablehnen(qtbot, tab, esch)
    fragen = rueckfragen_sammeln(monkeypatch, antwort)
    _sichern(qtbot, fenster)
    assert len(fragen) == 1 and fragen[0].startswith(_ABGELEHNT) and "Ohne diese Eingabe sichern?" in fragen[0]
    assert ziel.exists() == (antwort == QMessageBox.Yes)
    if antwort == QMessageBox.Yes:
        assert _ABGELEHNT in meldungen_hinweise[-1]
    else:
        assert fenster.rahmen.aktueller_schluessel() == "ergebnisse"


@pytest.mark.parametrize("knopf", ["Speichern", _SICHERN])
def test_sicherung_fragt_nur_einmal_nach_beidem(qtbot, offen, monkeypatch, knopf):
    fenster, tab, (albers, esch), ziel = offen
    tab.punkte_eintragen(tab.zeile_von(albers), "Flächensuche", 50, 30)
    _ablehnen(qtbot, tab, esch)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    _sichern(qtbot, fenster)
    assert len(gefragt) == 1 and _ABGELEHNT in gefragt[0][1] and fragen == []
    assert ziel.exists() and _ABGELEHNT in meldungen_hinweise[-1]


def test_ohne_offenes_fragt_nichts(qtbot, offen, monkeypatch):
    fenster, _tab, (_, esch), ziel = offen
    fragen, gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.No), _konflikt_box_ersetzen(monkeypatch, None)
    _sichern(qtbot, fenster)
    ziel.unlink()
    eintragen_ergebnis(fenster.conn, esch, "Flächensuche", 40, 20)  # sonst fehlt der Liste ein Ergebnis
    ausdrucke = fenster.export_tab
    fenster.rahmen.oeffnen("ausdrucke")
    ausdrucke.ergebnisliste_btn.click()
    assert ziel.exists() and fragen == gefragt == []


# --- Ausdrucke ------------------------------------------------------------------------------------

_MIT_ERGEBNISSEN = ["ergebnisliste_btn", "etiketten_btn", "statistik_btn", "bewertungsboegen_btn"]


def _ausdruck(fenster, monkeypatch, weg):
    """Stößt den Ausdruck an. Die Auswahl der Bögen ist bestätigt."""
    monkeypatch.setattr("desktop_auswertung.BewertungsbogenAuswahlDialog.exec", lambda self: QDialog.Accepted)
    if weg == "rangliste":
        assert fenster.rahmen.oeffnen("rangliste", rueckfrage=False)
        fenster.auswertung_tab.drucken_btn.click()
        return fenster.auswertung_tab
    assert fenster.rahmen.oeffnen("ausdrucke", rueckfrage=False)
    getattr(fenster.export_tab, weg).click()
    return fenster.export_tab


@pytest.mark.parametrize("knopf, erstellt, gespeichert", [("Speichern", True, 50), (_ERSTELLEN, True, None),
                                                          ("Abbrechen", False, None)])
@pytest.mark.parametrize("weg", _MIT_ERGEBNISSEN + ["rangliste"])
def test_ausdruck_mit_ergebnissen_fragt(offen, monkeypatch, weg, knopf, erstellt, gespeichert):
    fenster, tab, (_, esch), ziel = offen
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    ansicht = _ausdruck(fenster, monkeypatch, weg)
    (_titel, text, knoepfe, vorgabe), = gefragt
    assert knoepfe == ["Abbrechen", _ERSTELLEN, "Speichern"] and vorgabe == "Speichern"
    assert "fehlen im Ausdruck" in text and ziel.exists() == erstellt
    ergebnis = get_ergebnis(fenster.conn, esch)
    assert (ergebnis["suche_flaechensuche"] if ergebnis else None) == gespeichert
    assert ansicht.hinweis_ungespeichert.isHidden() == (gespeichert is not None)


@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
@pytest.mark.parametrize("weg", _MIT_ERGEBNISSEN + ["rangliste"])
def test_ausdruck_mit_abgelehnter_eingabe_fragt(qtbot, offen, monkeypatch, weg, antwort):
    fenster, tab, (_, esch), ziel = offen
    _ablehnen(qtbot, tab, esch)
    fragen = rueckfragen_sammeln(monkeypatch, antwort)
    _ausdruck(fenster, monkeypatch, weg)
    assert len(fragen) == 1 and "Ohne diese Eingabe erstellen?" in fragen[0]
    assert ziel.exists() == (antwort == QMessageBox.Yes)


@pytest.mark.parametrize("weitere", [[], ["Fink"], ["Fink", "Gans"]])
@pytest.mark.parametrize("knopf", ["Speichern", _ERSTELLEN, "Yes"])  # Yes: nur „45,“, „Ohne diese Eingabe erstellen“
def test_etiketten_fragen_danach_nur_nach_weiteren_starts(qtbot, offen, monkeypatch, knopf, weitere):
    """Zu einem Start nie zwei Fragen: Was die erste nennt, zählt die Frage nach fehlenden Ergebnissen nicht mit."""
    fenster, tab, (_, esch), ziel = offen
    for nr, name in enumerate(weitere, 3):
        _teilnehmer_anlegen(fenster.conn, nachname=name, startnummer=nr, disziplin="Flächensuche")
    tab.aktualisieren()
    if knopf == "Yes":
        _ablehnen(qtbot, tab, esch)
        gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    else:
        tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
        gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    fehlend = []

    def antworten(meldung):
        fehlend.append((meldung.windowTitle(), meldung.text()))
        meldung.gewaehlt = "trotzdem"

    monkeypatch.setattr("desktop_rangliste._ausfuehren", antworten)
    _ausdruck(fenster, monkeypatch, "etiketten_btn")
    assert len(gefragt) == 1 and ziel.exists() and len(fehlend) == bool(weitere)
    if weitere:
        (titel, text), = fehlend
        assert "Esch" not in text and all(name in text for name in weitere)
        wort = "" if knopf == "Speichern" else "weiteres " if len(weitere) == 1 else "weitere "
        assert titel == f"{len(weitere)} {wort}{'Ergebnis fehlt' if len(weitere) == 1 else 'Ergebnisse fehlen'} noch"


@pytest.mark.parametrize("weg", ["teilnehmerliste_btn", "pruefungsleitung_btn", "chipliste_btn", "leere_ergebnisliste_btn",
                                 "abrechnung_btn", "checkliste_btn"])
def test_ausdruck_ohne_ergebnisse_fragt_nicht(offen, monkeypatch, weg):
    fenster, tab, (_, esch), ziel = offen
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    gefragt = _konflikt_box_ersetzen(monkeypatch, None)
    _ausdruck(fenster, monkeypatch, weg)
    assert ziel.exists() and gefragt == []


def test_ausdrucke_zeigen_den_hinweis_mit_speichern(offen):
    fenster, tab, (_, esch), _ziel = offen
    fenster.rahmen.oeffnen("ausdrucke")
    ansicht = fenster.export_tab
    assert ansicht.hinweis_ungespeichert.isHidden()
    fenster.rahmen.oeffnen("ergebnisse")
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    fenster.rahmen.oeffnen("ausdrucke", rueckfrage=False)
    assert ansicht.hinweis_ungespeichert.isVisible()
    assert ansicht.hinweis_ungespeichert.text() == ("1 Ergebnis ist noch nicht gespeichert und fehlt in Ausdrucken mit "
                                                    "Ergebnissen.")
    ansicht.speichern_btn.click()
    assert get_ergebnis(fenster.conn, esch)["suche_flaechensuche"] == 50
    assert ansicht.hinweis_ungespeichert.isHidden()


def test_veroeffentlichen_fragt_weiter_nicht_nach_abgelehnter_eingabe(qtbot, offen, monkeypatch):
    """Frage 41 im Einbauplan: Vor dem Veröffentlichen bleibt das Verhalten, wie es war."""
    fenster, tab, (_, esch), _ziel = offen
    _ablehnen(qtbot, tab, esch)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    assert ergebnisse_klaeren(fenster.export_tab, VEROEFFENTLICHEN) and fragen == []


@pytest.mark.parametrize("eigener", [True, False])
def test_einzelner_bogen_mit_abgelehnter_eingabe(qtbot, offen, monkeypatch, eigener):
    fenster, tab, (albers, esch), ziel = offen
    _ablehnen(qtbot, tab, esch)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    tab.tabelle.setCurrentCell(tab.zeile_von(esch if eigener else albers), 1)
    tab.bewertungsbogen_btn.click()
    assert len(fragen) == eigener and ziel.exists() != eigener


@pytest.mark.parametrize("knopf, erstellt", [("Speichern", True), ("Abbrechen", False)])
def test_einzelner_bogen_mit_offener_disqualifikation(offen, monkeypatch, knopf, erstellt):
    """Der Grund ist in der Liste gewählt, die Liste noch offen."""
    fenster, tab, (_, esch), ziel = offen
    zeile = tab.zeile_von(esch)
    tab.tabelle.setCurrentCell(zeile, _DQ_SPALTE)
    tab.tabelle.editItem(tab.tabelle.item(zeile, _DQ_SPALTE))
    auswahl = tab.tabelle.indexWidget(tab.tabelle.currentIndex())
    auswahl.setCurrentIndex(auswahl.findData("fehlverhalten_hf"))
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    tab.bewertungsbogen_btn.click()
    assert [g[0] for g in gefragt] == ["Ungespeicherte Ergebnisse"] and ziel.exists() == erstellt
    ergebnis = get_ergebnis(fenster.conn, esch)
    assert bool(ergebnis and ergebnis["disqualifiziert"]) == erstellt
    tab.status_setzen(zeile, dq=None)
    tab.alle_speichern()


@pytest.mark.parametrize("ansicht", ["teilnehmer_tab", "ergebnis_tab", "auswertung_tab"])
@pytest.mark.parametrize("eigener", [True, False])
def test_einzelner_bogen_fragt_nur_bei_diesem_start(offen, monkeypatch, ansicht, eigener):
    fenster, tab, (albers, esch), ziel = offen
    from desktop_gemeinsam import _bewertungsbogen_fuer_teilnehmer

    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Speichern")
    quelle = getattr(fenster, ansicht)
    _bewertungsbogen_fuer_teilnehmer(quelle, fenster.conn, quelle._ablageort, quelle.status_label,
                                     esch if eigener else albers)
    assert len(gefragt) == eigener and ziel.exists()
    ergebnis = get_ergebnis(fenster.conn, esch)
    assert (ergebnis["suche_flaechensuche"] if ergebnis else None) == (50 if eigener else None)


# --- Ergebnisliste mit fehlenden Ergebnissen (UX-Test 12/2026) ----------------------------------------------------


def _roll_ersetzen(monkeypatch, antwort):
    """Beantwortet die Frage nach fehlenden Ergebnissen; liefert (Titel, Text, Knöpfe) je Fenster."""
    gezeigt = []

    def antworten(meldung):
        gezeigt.append((meldung.windowTitle(), meldung.text(), meldung.beschriftungen()))
        meldung.reject() if antwort is None else meldung.knopf(antwort).click()

    monkeypatch.setattr("desktop_rangliste._ausfuehren", antworten)
    return gezeigt


@pytest.mark.parametrize("weg", ["ergebnisliste_btn", "rangliste"])
@pytest.mark.parametrize("antwort, erstellt, ansicht", [("trotzdem", True, None), ("eintragen", False, "ergebnisse"),
                                                        (None, False, None)])
def test_ergebnisliste_nennt_vorher_die_fehlenden_starts(offen, monkeypatch, weg, antwort, erstellt, ansicht):
    fenster, _tab, _ids, ziel = offen
    gezeigt = _roll_ersetzen(monkeypatch, antwort)
    fragen, gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.No), _konflikt_box_ersetzen(monkeypatch, None)
    _ausdruck(fenster, monkeypatch, weg)
    (titel, text, knoepfe), = gezeigt
    assert titel == "1 Ergebnis fehlt noch" and "Esch" in text and "nur ein Zwischenstand" in text
    assert knoepfe == ["Abbrechen", "Trotzdem erstellen", "Ergebnisse eintragen"]
    assert ziel.exists() == erstellt and fragen == gefragt == []
    erwartet = ansicht or ("rangliste" if weg == "rangliste" else "ausdrucke")
    assert fenster.rahmen.aktueller_schluessel() == erwartet


@pytest.mark.parametrize("weg", ["ergebnisliste_btn", "rangliste"])
@pytest.mark.parametrize("knopf", ["Speichern", _ERSTELLEN, "Yes"])  # Yes: nur „45,“, „Ohne diese Eingabe erstellen“
def test_ergebnisliste_fragt_nach_ungespeichertem_und_fehlendem_nur_einmal(qtbot, offen, monkeypatch, weg, knopf):
    fenster, tab, (_, esch), ziel = offen
    for nr, name in enumerate(("Fink", "Gans", "Holz", "Igel"), 3):
        _teilnehmer_anlegen(fenster.conn, nachname=name, startnummer=nr, disziplin="Flächensuche")
    tab.aktualisieren()
    gezeigt = _roll_ersetzen(monkeypatch, None)
    if knopf == "Yes":
        _ablehnen(qtbot, tab, esch)
        gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    else:
        tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
        gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)
    _ausdruck(fenster, monkeypatch, weg)
    assert len(gefragt) == 1 and gezeigt == [] and ziel.exists()
    text = gefragt[0] if knopf == "Yes" else gefragt[0][1]
    # „45,“ macht den Start nicht fertig: Er zählt mit, damit die Zahl die des Ausdrucks ist.
    erwartet = "Damit fehlen noch 5 Ergebnisse, z. B." if knopf == "Yes" else "Nach dem Speichern fehlen noch 4 Ergebnisse, z. B."
    assert erwartet in text and "Fink (Nr. 3)" in text and "Igel" not in text


def test_ergebnisliste_nennt_offenes_stechen_im_selben_fenster(offen, monkeypatch):
    fenster, _tab, _ids, ziel = offen
    set_veranstaltung(fenster.conn, verein="Musterverein", datum="2026-11-14")  # Stechen nur nach der alten PO
    for nr, name in ((11, "Fink"), (12, "Gans")):
        eintragen_ergebnis(fenster.conn, _teilnehmer_anlegen(
            fenster.conn, nachname=name, startnummer=nr, disziplin="Trümmerfeld"), "Trümmerfeld", 58, 37)
    gezeigt, fragen = _roll_ersetzen(monkeypatch, "trotzdem"), rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    _ausdruck(fenster, monkeypatch, "ergebnisliste_btn")
    assert "Außerdem ist das Stechen um Platz 1 noch offen: Trümmer LK 1." in gezeigt[0][1]
    assert fragen == [] and ziel.exists()


def test_rangliste_mit_filter_fragt_nur_nach_der_gezeigten_pruefung(offen, monkeypatch):
    fenster, _tab, _ids, ziel = offen
    eintragen_ergebnis(fenster.conn, _teilnehmer_anlegen(
        fenster.conn, nachname="Fink", startnummer=11, disziplin="Trümmerfeld"), "Trümmerfeld", 58, 37)
    monkeypatch.setattr(fenster.auswertung_tab, "_gewaehlte_leistungsklasse", lambda: "Trümmer LK 1")
    gezeigt = _roll_ersetzen(monkeypatch, None)
    _ausdruck(fenster, monkeypatch, "rangliste")
    assert gezeigt == [] and ziel.exists()


def test_ergebnisliste_nennt_starts_die_auch_nach_dem_speichern_unvollstaendig_sind(offen, monkeypatch):
    """Dreikampf mit einer von drei Disziplinen: Das PDF war ein Zwischenstand, ohne dass die Frage es sagte."""
    fenster, tab, (_, esch), ziel = offen
    eintragen_ergebnis(fenster.conn, esch, "Flächensuche", 40, 20)
    dorn = _teilnehmer_anlegen(fenster.conn, nachname="Dorn", startnummer=5, art="DK", disziplin=None)
    tab.aktualisieren()
    tab.punkte_eintragen(tab.zeile_von(dorn), "Flächensuche", 50, 30)
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Speichern")
    _ausdruck(fenster, monkeypatch, "ergebnisliste_btn")
    assert len(gefragt) == 1 and ziel.exists()
    assert "Nach dem Speichern fehlt noch 1 Ergebnis:" in gefragt[0][1] and "Dorn (Nr. 5)" in gefragt[0][1]


def test_ergebnisliste_nennt_offenes_stechen_mit_den_ungespeicherten_eingaben(offen, monkeypatch):
    fenster, tab, (_, esch), ziel = offen
    set_veranstaltung(fenster.conn, verein="Musterverein", datum="2026-11-14")
    for nr, name in ((11, "Fink"), (12, "Gans")):
        eintragen_ergebnis(fenster.conn, _teilnehmer_anlegen(
            fenster.conn, nachname=name, startnummer=nr, disziplin="Flächensuche"), "Flächensuche", 58, 37)
    tab.aktualisieren()
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", 50, 30)
    fragen, gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.No), _konflikt_box_ersetzen(monkeypatch, "Speichern")
    _ausdruck(fenster, monkeypatch, "ergebnisliste_btn")
    assert "Nach dem Speichern ist das Stechen um Platz 1 noch offen: Fläche LK 1." in gefragt[0][1]
    assert len(gefragt) == 1 and fragen == [] and ziel.exists()


@pytest.mark.parametrize("weg", ["punkte", "dq", "abbruch"])
def test_ergebnisliste_nennt_starts_die_erst_das_speichern_unvollstaendig_macht(offen, monkeypatch, weg):
    """Nachprüfung 12/2026: In der Datei sind beide fertig, die Frage schwieg, das PDF war ein Zwischenstand."""
    fenster, tab, (albers, esch), ziel = offen
    set_veranstaltung(fenster.conn, verein="Musterverein", datum="2026-11-14")
    if weg == "punkte":
        eintragen_ergebnis(fenster.conn, esch, "Flächensuche", 40, 30)
    else:
        setze_ergebnis_status(fenster.conn, esch, weg == "dq", weg == "abbruch")
    tab.aktualisieren()
    zeile = tab.zeile_von(esch)
    if weg == "punkte":
        tab.punkte_eintragen(zeile, "Flächensuche", "", "")
    else:
        tab.status_setzen(zeile, **{weg: False})
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Speichern")
    _ausdruck(fenster, monkeypatch, "ergebnisliste_btn")
    assert "Nach dem Speichern fehlt noch 1 Ergebnis: " in gefragt[0][1] and "Esch (Nr. 2)" in gefragt[0][1]
    assert len(berechne_auswertung(fenster.conn)[1]) == 1 and ziel.exists()


@pytest.mark.parametrize("knopf", ["Speichern", _ERSTELLEN])
@pytest.mark.parametrize("vorher, nachher", [((58, 37), (50, 30)), ((50, 30), (58, 37))])
def test_ergebnisliste_nennt_das_stechen_nach_dem_speichern(offen, monkeypatch, vorher, nachher, knopf):
    """Die Eingaben erledigen das Stechen oder ergeben es erst: Gefragt wird nach dem Stand, der gedruckt wird."""
    fenster, tab, (albers, esch), ziel = offen
    set_veranstaltung(fenster.conn, verein="Musterverein", datum="2026-11-14")
    eintragen_ergebnis(fenster.conn, albers, "Flächensuche", 58, 37)
    eintragen_ergebnis(fenster.conn, esch, "Flächensuche", *vorher)
    tab.aktualisieren()
    tab.punkte_eintragen(tab.zeile_von(esch), "Flächensuche", *nachher)
    fragen, gefragt = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes), _konflikt_box_ersetzen(monkeypatch, knopf)
    _ausdruck(fenster, monkeypatch, "ergebnisliste_btn")
    ergibt = nachher == (58, 37)
    assert ("Nach dem Speichern ist das Stechen um Platz 1 noch offen" in gefragt[0][1]) == ergibt
    assert len(gefragt) == 1 and len(fragen) == (knopf == _ERSTELLEN and not ergibt) and ziel.exists()


@pytest.mark.parametrize("datum", ["2026-11-14", "2027-03-06"])
def test_stand_nach_dem_speichern_stimmt_in_allen_zustaenden(offen, monkeypatch, datum):
    """Zufällige Eingaben über zufälligen gespeicherten Ständen: Vorhergesagt wird genau, was das Speichern ergibt."""
    fenster, tab, _ids, _ziel = offen
    conn, zufall = fenster.conn, random.Random(12)
    set_veranstaltung(conn, verein="Musterverein", datum=datum)
    for nr in range(3, 15):
        art = "DK" if nr % 2 else "ED"
        _teilnehmer_anlegen(conn, nachname=f"Start{nr}", startnummer=nr, art=art, chip_nr=f"27609810000{nr // 3:04}",  # ab 2027 trifft eine DQ alle Starts des Hundes
                            disziplin=None if art == "DK" else "Flächensuche")
    for name in ("critical", "warning", "information"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **k: QMessageBox.Ok)
    ueberall_ersetzen(monkeypatch, "_ausfuehren", lambda *_a: 0)
    gruende = {"dq": (False, True, *DQ_GRUENDE), "abbruch": (False, True, *ABBRUCH_GRUENDE)}
    werte = ("", "0", "30", "40", "58", "65", "45,")
    verglichen = beide_richtungen = 0
    gefragt = []
    monkeypatch.setattr(desktop_rangliste, "ergebnisse_klaeren", lambda _a, vorgang: gefragt.append(vorgang.zudem) or False)

    def ohne_ergebnis() -> set[int]:
        """Unabhängig von berechne_auswertung gezählt."""
        punkte = {"Trümmerfeld": "truemmerfeld", "Flächensuche": "flaechensuche", "Behältnisstrecke": "behaeltnis"}
        ergebnis = set()
        for z in conn.execute("SELECT * FROM ergebnisse JOIN teilnehmer ON teilnehmer.id = teilnehmer_id"):
            noetig = [z["disziplin"]] if z["art"] == "ED" else list(punkte)
            leer = any(z[f"{teil}_{punkte[d]}"] is None for d in noetig for teil in ("suche", "anzeige"))
            if leer and not z["disqualifiziert"] and not z["abbruch"]:
                ergebnis.add(z["teilnehmer_id"])
        return ergebnis

    for _runde in range(25):
        for tid, in conn.execute("SELECT teilnehmer_id FROM ergebnisse").fetchall():
            for disziplin in ALLE_DISZIPLINEN:
                eintragen_ergebnis(conn, tid, disziplin, *zufall.choice(((None, None), (40, 30), (58, 37), (58, 37))))
            setze_ergebnis_status(conn, tid, zufall.random() < 0.15, zufall.random() < 0.15, weitergeben=False)
        tab.aktualisieren()
        for zeile in range(tab.zeilenanzahl()):
            for _ in range(zufall.randrange(4)):
                if zufall.random() < 0.3:
                    feld = zufall.choice(("dq", "abbruch"))
                    tab.status_setzen(zeile, **{feld: zufall.choice(gruende[feld])})
                    continue
                disziplin = zufall.choice(tab.erfassbare_disziplinen(zeile))
                if tab.zelle_gesperrt(zeile, disziplin):
                    continue
                paar = zufall.choice((("", ""), ("58", "37"), (zufall.choice(werte), zufall.choice(werte))))
                tab.punkte_eintragen(zeile, disziplin, *paar)

        vorher = ohne_ergebnis()
        gefragt.clear()
        desktop_rangliste.ergebnisliste_klaeren(tab, conn)
        vorhergesagt = berechne_auswertung(conn, tab.ergebnisse_nach_dem_speichern())
        assert ohne_ergebnis() == vorher  # die Vorhersage schreibt nichts
        tab.alle_speichern()
        nachher = ohne_ergebnis()
        assert berechne_auswertung(conn) == vorhergesagt
        if gefragt:
            zahl = re.search(r"(?:fehlt|fehlen) noch (\d+) Ergebnis", gefragt[0])
            assert (int(zahl[1]) if zahl else 0) == len(nachher)
            verglichen += 1
        beide_richtungen += bool(vorher - nachher) and bool(nachher - vorher)
        tab.aktualisieren()  # abgelehnte Eingaben verwerfen
    assert verglichen == 25 and beide_richtungen > 5
