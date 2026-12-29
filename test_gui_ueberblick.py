"""GUI-Tests der Ansicht „Überblick“ (desktop_ueberblick.py): was ansteht, Kacheln, Sprünge, nächste Punkte der
Checkliste. Nur mit PySide6, siehe gui_hilfen.py."""

from __future__ import annotations

import contextlib
import datetime
import json
import os
import pathlib
import shutil
import sqlite3
import time
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QWidget

import checkliste
import db
import desktop_ueberblick
import desktop_verwaltung
from app import HauptFenster
from db import get_veranstaltung, set_veranstaltung
from desktop_checkliste import haken_speichern
from desktop_gemeinsam import _erstellt_merken
from desktop_seitenleiste import ANSICHTEN
from desktop_ueberblick import (
    lage_lesen,
    namen_kurz,
    SPEICHERN,
    tage_text,
    UeberblickAnsicht,
    was_ansteht,
)
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _lesefolge, _tab_folge, _teilnehmer_anlegen

TAG = datetime.date(2027, 3, 6)
VORHER = datetime.date(2027, 2, 20)


@pytest.fixture
def heute(monkeypatch):
    """`heute(tag)` setzt den Tag, mit dem das Programm rechnet."""
    def setzen(tag: datetime.date) -> None:
        ueberall_ersetzen(monkeypatch, "_heute", lambda: tag)
    setzen(VORHER)
    return setzen


def _fertiger_start(conn, nummer: int) -> int:
    return _teilnehmer_anlegen(conn, nachname=f"Muster{nummer}", startnummer=nummer, art="ED", stufe=1,
                               disziplin="Trümmerfeld", bezahlt=True, chip_nr=f"2760999{nummer:08d}")


def _titel(conn, heute: datetime.date, ungespeichert: bool = False) -> list[str]:
    return [p.titel for p in was_ansteht(conn, lage_lesen(conn, heute), ungespeichert)]


@pytest.fixture
def pruefung(conn):
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    return conn


@pytest.mark.parametrize("tage, text", [
    (0, "Heute ist Prüfungstag"), (1, "Morgen ist Prüfungstag"), (14, "Noch 14 Tage bis zur Prüfung"),
    (-1, "Die Prüfung war gestern"), (-5, "Die Prüfung war am 06.03.2027"),
])
def test_unterzeile_nennt_den_abstand(tage, text):
    assert tage_text(TAG, TAG - datetime.timedelta(days=tage)) == text


def test_unterzeile_ohne_lesbares_datum(qtbot, conn, heute):
    ansicht = UeberblickAnsicht(conn)  # leere Datei: keine Veranstaltung, keine Teilnehmer
    qtbot.addWidget(ansicht)
    assert ansicht.kopf.unterzeile_label.text() == "Das Prüfungsdatum fehlt oder ist nicht lesbar"
    assert [z.titel_label.text() for z in ansicht.zeilen] == ["Noch keine Teilnehmer"]
    assert ansicht.nummern_kachel.accessibleName() == "0 ohne Startnummer"  # nicht „alle haben …“


def test_namen_kurz():
    def t(vor, nach):
        return {"vorname": vor, "nachname": nach}
    a, b, c, d = t("Anna", "A"), t("Ben", "B"), t("Clara", "C"), t("Dora", "D")
    assert namen_kurz([a, b, a]) == "Anna A (2 Starts), Ben B"
    assert namen_kurz([a, b, c, d]) == "Anna A, Ben B, Clara C und 1 weiterer Start"
    assert namen_kurz([a, b, c, d, d]) == "Anna A, Ben B, Clara C und 2 weitere Starts"
    assert namen_kurz([t(None, "")]) == "ohne Namen"


def test_alles_erledigt(qtbot, pruefung, heute):
    _fertiger_start(pruefung, 1)
    richter = db.add_zeitplan_richter(pruefung, "A")
    db.add_zeitplan_pruefungsblock(pruefung, richter, "ED", 1, "Trümmerfeld", 10)
    assert _titel(pruefung, VORHER) == []
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    assert ansicht.knoepfe == []
    assert ansicht.nummern_kachel.accessibleName() == "alle haben eine Startnummer"
    assert ansicht.gebuehren_kachel.accessibleName() == "alle haben bezahlt"


def test_fehlende_angaben_in_der_reihenfolge_des_entwurfs(pruefung, heute):
    _teilnehmer_anlegen(pruefung, nachname="Offen", startnummer=None, chip_nr="folgt", bezahlt=False)
    assert _titel(pruefung, VORHER) == [
        "1 Start ohne Startnummer", "1 Gebühr ist offen", "1 Chip-Nummer fehlt", "Der Zeitplan fehlt noch"]
    _teilnehmer_anlegen(pruefung, nachname="Offen", startnummer=None, chip_nr="folgt", disziplin="Flächensuche")
    assert _titel(pruefung, VORHER)[0] == "2 Starts ohne Startnummer"


def test_zeitplan_hinweise_nur_bis_zum_tag_vor_der_pruefung(pruefung, heute):
    """Marco 23.12.2026: Der Zeitplan ist eine Orientierung vorab."""
    _fertiger_start(pruefung, 1)
    vortag = TAG - datetime.timedelta(days=1)
    assert _titel(pruefung, vortag) == ["Der Zeitplan fehlt noch"]
    assert not any("Zeitplan" in t for t in _titel(pruefung, TAG))
    assert not any("Zeitplan" in t for t in _titel(pruefung, TAG + datetime.timedelta(days=1)))
    _teilnehmer_anlegen(pruefung, nachname="Zwei", startnummer=2, art="ED", stufe=2, disziplin="Flächensuche",
                        bezahlt=True, chip_nr="276099900000002")
    richter = db.add_zeitplan_richter(pruefung, "A")
    db.add_zeitplan_pruefungsblock(pruefung, richter, "ED", 1, "Trümmerfeld", 10)
    punkt, = was_ansteht(pruefung, lage_lesen(pruefung, vortag))
    assert (punkt.titel, punkt.erklaerung) == (
        "1 Prüfung fehlt im Zeitplan", db.zeitplan_bezeichnung("ED", 2, "Flächensuche"))
    assert not any("Zeitplan" in t for t in _titel(pruefung, TAG))


def test_doppelt_eingeplante_pruefung(qtbot, pruefung, heute):
    """UX-Test 12/2026: Hinweis mit Sprung zum Zeitplan, nur bis zum Tag vor der Prüfung und bei lesbarem Plan."""
    _fertiger_start(pruefung, 1)
    anna, bernd = db.add_zeitplan_richter(pruefung, "Anna"), db.add_zeitplan_richter(pruefung, "Bernd")
    db.add_zeitplan_pruefungsblock(pruefung, anna, "ED", 1, "Trümmerfeld", 10)
    assert not any("mehrfach" in t for t in _titel(pruefung, VORHER))
    db.add_zeitplan_pruefungsblock(pruefung, bernd, "ED", 1, "Trümmerfeld", 10)
    punkt = next(p for p in was_ansteht(pruefung, lage_lesen(pruefung, VORHER)) if "Zeitplan" in p.titel)
    assert (punkt.titel, punkt.erklaerung) == ("1 Prüfung steht mehrfach im Zeitplan", "Trümmer LK 1 (Anna, Bernd)")
    heute(VORHER)
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    knopf = next(k for k, z in ansicht._knopf_schluessel.items() if z[0] == "zeitplan")
    with qtbot.waitSignal(ansicht.ziel_gewuenscht) as signal:
        knopf.click()
    assert signal.args == ["zeitplan", ""]
    for tag in (TAG, TAG + datetime.timedelta(days=1)):
        assert not any("Zeitplan" in t for t in _titel(pruefung, tag))
    pruefung.execute("UPDATE zeitplan_richter SET name = CAST(X'53FF56' AS TEXT) WHERE id = ?", (anna,))
    assert [t for t in _titel(pruefung, VORHER) if "Zeitplan" in t] == ["Der Zeitplan ist nicht lesbar"]


def test_ueberschneidung_im_zeitplan(pruefung, heute, monkeypatch):
    _fertiger_start(pruefung, 1)
    richter = db.add_zeitplan_richter(pruefung, "A")
    db.add_zeitplan_pruefungsblock(pruefung, richter, "ED", 1, "Trümmerfeld", 10)
    monkeypatch.setattr("desktop_ueberblick.zeitplan_ueberschneidungen", lambda _conn: [{}])
    assert _titel(pruefung, VORHER) == ["Im Zeitplan überschneidet sich etwas"]
    assert not any("Zeitplan" in t for t in _titel(pruefung, TAG))


def test_pruefungstag_fehlende_ergebnisse_und_sicherung(pruefung, heute):
    """Disqualifikation und Abbruch gelten als bewertet, „keine Teilnahme“ zählt nicht mit."""
    ids = [_fertiger_start(pruefung, n) for n in (1, 2, 3, 4, 5)]
    db.eintragen_ergebnis(pruefung, ids[0], "Trümmerfeld", 50, 32)
    db.setze_ergebnis_status(pruefung, ids[1], True, False)
    db.setze_ergebnis_status(pruefung, ids[2], False, True, abbruch_grund="krankheit")
    db.setze_keine_teilnahme(pruefung, ids[4], True)
    punkte = was_ansteht(pruefung, lage_lesen(pruefung, TAG))
    assert [p.titel for p in punkte] == ["1 Ergebnis fehlt noch", "Heute noch keine Datensicherung"]
    assert punkte[0].stand == (3, 4)
    db.eintragen_ergebnis(pruefung, ids[3], "Trümmerfeld", 50, 32)
    db.speichere_ausdrucke(pruefung, checkliste.ausdrucke_als_text({"sicherung": VORHER}))
    punkte = was_ansteht(pruefung, lage_lesen(pruefung, TAG))
    assert [p.titel for p in punkte] == ["Alle Ergebnisse sind da", "Heute noch keine Datensicherung"]
    assert punkte[1].erklaerung.startswith("Die letzte ist vom 20.02.2027. ")
    db.speichere_ausdrucke(pruefung, checkliste.ausdrucke_als_text({"sicherung": TAG}))
    assert _titel(pruefung, TAG) == ["Alle Ergebnisse sind da"]
    assert _titel(pruefung, TAG, ungespeichert=True) == ["Ergebnisse sind noch nicht gespeichert"]


DANACH = TAG + datetime.timedelta(days=1)


def _erinnerungen(conn, heute=DANACH) -> list[tuple[str, str]]:
    return [(p.titel, p.erklaerung) for p in was_ansteht(conn, lage_lesen(conn, heute))
            if p.ziel in ("abrechnung", "sicherung")]


def _sichern(qtbot, conn, pfad, monkeypatch, tmp_path) -> None:
    """Über die Ansicht „Datensicherung“, mit einer echten Sicherungsdatei."""
    ueberall_ersetzen(monkeypatch, "_ausfuehren", lambda _dialog: QDialog.Accepted)
    monkeypatch.setattr(desktop_verwaltung.SicherungErstellenDialog, "passwort", lambda self: None)
    monkeypatch.setattr(desktop_verwaltung.DatensicherungTab, "_mitsichern_abfragen", lambda self: [pfad])
    monkeypatch.setattr(desktop_verwaltung.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "s.zip"), ""))
    tab = desktop_verwaltung.DatensicherungTab(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(tab)
    tab._sicherung_erstellen()


def test_nach_dem_pruefungstag_an_die_sicherung_erinnern(
        qtbot, termin, heute, monkeypatch, tmp_path, gespeichert_meldungen):
    """Marco 24.12.2026 (15, 24): bis nach der letzten Änderung am Termin gesichert ist."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    tid = _fertiger_start(conn, 1)
    assert _erinnerungen(conn, VORHER) == []
    fehlt = ("Noch keine Datensicherung", "Für diesen Termin ist noch keine vermerkt. Bitte eine erstellen")
    veraltet = ("Datensicherung ist nicht mehr aktuell",
                "Die letzte ist vom 06.03.2027, danach wurde der Termin geändert. Bitte eine neue erstellen")
    assert _erinnerungen(conn) == [fehlt]
    heute(TAG)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)  # am Prüfungstag, vor den letzten Ergebnissen
    assert len(gespeichert_meldungen) == 1
    assert _erinnerungen(conn, TAG) == _erinnerungen(conn) == []
    db.eintragen_ergebnis(conn, tid, "Trümmerfeld", 50, 32)
    assert _erinnerungen(conn, TAG) == []  # am Prüfungstag selbst genügt eine
    assert _erinnerungen(conn) == [veraltet]
    heute(DANACH)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    assert _erinnerungen(conn) == []


def test_sicherung_bleibt_aktuell_ohne_aenderung(qtbot, termin, heute, monkeypatch, tmp_path, gespeichert_meldungen):
    """Haken setzen, Ausdrucke vermerken, alle Ansichten öffnen: keine Änderung am Termin."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    db.eintragen_ergebnis(conn, _fertiger_start(conn, 1), "Trümmerfeld", 50, 32)
    heute(DANACH)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    for ansicht in (*ANSICHTEN, ANSICHTEN[0]):
        fenster.rahmen.oeffnen(ansicht.schluessel)
    assert haken_speichern(fenster, conn, "sicherung", True)
    _erstellt_merken(conn, "statistik")
    assert _erinnerungen(conn) == []


@pytest.fixture
def nebentermine(_termine_ordner_schuetzen):
    """Zwei weitere Termine im Termine-Ordner, geschlossen: „neu“ und „alt“ (vor der Spalte für Vermerke, 1.0.66)."""
    pfade = {name: str(_termine_ordner_schuetzen / f"{name}.sqlite") for name in ("neu", "alt")}
    for name, pfad in pfade.items():
        with contextlib.closing(db.init_db(pfad)) as conn:
            set_veranstaltung(conn, verein=f"SV {name}", datum=TAG.isoformat())
            db.eintragen_ergebnis(conn, _fertiger_start(conn, 1), "Trümmerfeld", 50, 32)
            if name == "alt":
                conn.execute("ALTER TABLE veranstaltung DROP COLUMN ausdrucke")
                conn.commit()
    return pfade


def _offen(pfad: str):
    return contextlib.closing(db.termin_oeffnen(pfad))


@pytest.mark.parametrize("name", ["neu", "alt"])
def test_sicherung_zaehlt_fuer_alle_enthaltenen_termine(
        qtbot, termin, heute, monkeypatch, tmp_path, gespeichert_meldungen, nebentermine, name):
    """Frage 45 (24.12.2026): auch für nicht geöffnete, ohne deren Dateien zu ändern; bis zur nächsten Änderung."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    neben = nebentermine[name]
    with open(neben, "rb") as datei:
        vorher = datei.read()
    heute(DANACH)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    with open(neben, "rb") as datei:
        assert datei.read() == vorher
    with _offen(neben) as anderer:
        assert _erinnerungen(anderer) == []
        assert checkliste.ausdrucke_lesen(get_veranstaltung(anderer)) == {}  # nur in den Einstellungen
        assert haken_speichern(None, anderer, "abrechnung", True) and _erinnerungen(anderer) == []
        tab = desktop_verwaltung.DatensicherungTab(aktueller_pfad=neben, conn=anderer)
        qtbot.addWidget(tab)
        tab.aktualisieren()
        assert tab.letzte_label.text() == "Dieser Termin wurde zuletzt heute gesichert."
        db.setze_ergebnis_status(anderer, 1, True, False)
        assert [titel for titel, _text in _erinnerungen(anderer)] == ["Datensicherung ist nicht mehr aktuell"]
        assert "07.03.2027" in _erinnerungen(anderer)[0][1]


def test_nur_enthaltene_termine_gelten_als_gesichert(
        qtbot, termin, heute, monkeypatch, tmp_path, gespeichert_meldungen, nebentermine):
    """Nicht: gescheiterte Sicherung, erst danach angelegter Termin, neuer Termin unter dem alten Dateinamen."""
    import desktop_sicherungsvermerk as vermerk

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    heute(DANACH)
    echt = desktop_verwaltung.sicherung_erstellen

    def gescheitert(*_a, **_k):
        raise ValueError("voll")

    monkeypatch.setattr(desktop_verwaltung, "sicherung_erstellen", gescheitert)
    monkeypatch.setattr(desktop_verwaltung.QMessageBox, "warning", lambda *a, **k: None)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    with _offen(nebentermine["neu"]) as anderer:
        assert [t for t, _text in _erinnerungen(anderer)] == ["Noch keine Datensicherung"]
    monkeypatch.setattr(desktop_verwaltung, "sicherung_erstellen", echt)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    spaeter = nebentermine["neu"].replace("neu", "spaeter")
    with contextlib.closing(db.init_db(spaeter)) as neuer:
        set_veranstaltung(neuer, verein="SV Spät", datum=TAG.isoformat())
        _fertiger_start(neuer, 1)
        assert [t for t, _text in _erinnerungen(neuer)] == ["Noch keine Datensicherung"]
    vermerk.vergessen(nebentermine["neu"])  # ruft „Neuen Termin anlegen“ auf
    with _offen(nebentermine["neu"]) as anderer:
        assert [t for t, _text in _erinnerungen(anderer)] == ["Noch keine Datensicherung"]
    with _offen(nebentermine["alt"]) as anderer:
        assert _erinnerungen(anderer) == []


def test_vermerk_gilt_nicht_fuer_einen_anderen_termin_gleichen_namens(
        qtbot, termin, heute, monkeypatch, tmp_path, gespeichert_meldungen, nebentermine):
    """Verifikation 24.12.2026: Ein nie gesicherter Termin trug nach Umbenennen im Explorer „zuletzt am … gesichert“."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    fremd = str(tmp_path / "fremd.sqlite")
    with contextlib.closing(db.init_db(fremd)) as anderer:
        set_veranstaltung(anderer, verein="SV Nie", datum=TAG.isoformat())
        _fertiger_start(anderer, 1)
    heute(DANACH)
    _sichern(qtbot, conn, pfad, monkeypatch, tmp_path)
    neben = nebentermine["neu"]
    kopie = tmp_path / "kopie.sqlite"
    shutil.copy(neben, kopie)
    os.replace(fremd, neben)
    with _offen(neben) as anderer:
        assert [t for t, _text in _erinnerungen(anderer)] == ["Noch keine Datensicherung"]
        tab = desktop_verwaltung.DatensicherungTab(aktueller_pfad=neben, conn=anderer)
        qtbot.addWidget(tab)
        tab.aktualisieren()
        assert "noch keine Sicherung" in tab.letzte_label.text()
    # Kommt genau der gesicherte Stand zurück, zählt die Sicherung wieder.
    os.replace(kopie, neben)
    with _offen(neben) as anderer:
        assert _erinnerungen(anderer) == []


@pytest.mark.parametrize("weg", ["anlegen", "papierkorb", "endgueltig"])
def test_anlegen_und_loeschen_verwerfen_den_vermerk(qtbot, monkeypatch, nebentermine, weg):
    """Der nächste Termin unter diesem Dateinamen gilt nicht als gesichert."""
    import desktop_sicherungsvermerk as vermerk
    import desktop_start

    pfad = nebentermine["neu"]
    vermerk.merken({pfad: "stand", nebentermine["alt"]: "stand"}, TAG)
    if weg == "anlegen":
        os.remove(pfad)
        desktop_start._termin_datei_anlegen(SimpleNamespace(
            pfad_feld=SimpleNamespace(text=lambda: pfad),
            veranstaltung_werte=lambda: {"verein": "SV Frisch", "datum": TAG.isoformat()}))
    else:
        monkeypatch.setattr(desktop_start, "liste_termine", lambda: db.liste_termine(pathlib.Path(pfad).parent))
        monkeypatch.setattr(desktop_start, "_ja_nein", lambda *a, **k: True)
        monkeypatch.setattr(desktop_start.StartDialog, "_in_papierkorb",
                            staticmethod(lambda p: weg == "papierkorb" and os.remove(p) is None))
        dialog = desktop_start.StartDialog()
        qtbot.addWidget(dialog)
        dialog.tabelle.selectRow([t.pfad for t in dialog._angezeigt].index(pfad))
        dialog._termin_loeschen()
        assert not os.path.exists(pfad)
    assert list(vermerk._lesen()) == [vermerk._kennung(nebentermine["alt"])]


def test_vermerk_in_datei_und_einstellungen(termin, heute):
    """Es gilt, was zum jetzigen Stand passt (auch eine ältere, zurückgeholte Fassung), sonst der neuere Tag."""
    import desktop_sicherungsvermerk as vermerk

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    _fertiger_start(conn, 1)
    stand = db.termin_stand(conn)

    def lage(datei, einstellung):
        db.speichere_ausdrucke(conn, checkliste.ausdrucke_als_text({"sicherung": datei[0]}, datei[1]))
        vermerk.merken({pfad: einstellung[1]}, einstellung[0])
        ergebnis = lage_lesen(conn, DANACH)
        return ergebnis.letzte_sicherung, ergebnis.sicherung_veraltet

    assert lage((VORHER, stand), (TAG, "anders")) == (VORHER, False)
    assert lage((TAG, "anders"), (VORHER, stand)) == (VORHER, False)
    assert lage((VORHER, "a"), (TAG, "b")) == (TAG, True)
    assert lage((TAG, "a"), (VORHER, "b")) == (TAG, True)
    assert lage((VORHER, stand), (TAG, stand)) == (TAG, False)
    vermerk._einstellungen().setValue(vermerk._SCHLUESSEL, "[kaputt")
    assert lage_lesen(conn, DANACH).letzte_sicherung == VORHER


def test_nach_dem_pruefungstag_an_die_abrechnung_erinnern(pruefung, heute):
    """Marco 24.12.2026 (15): bis Abrechnung oder Quittung erstellt oder der Punkt abgehakt ist."""
    _fertiger_start(pruefung, 1)

    def abrechnung(tag=DANACH):
        return [e for e in _erinnerungen(pruefung, tag) if "Leistungsrichter" in e[0]]

    assert abrechnung() == []  # kein Richter eingetragen: nichts abzurechnen
    set_veranstaltung(pruefung, verein="HSV", datum=TAG.isoformat(), wertungsrichter_1="Rita Richter")
    assert abrechnung(TAG) == []
    erinnerung = ("Leistungsrichter noch nicht abgerechnet",
                  "Kilometer eintragen, dann Übersicht oder Quittungen erstellen")
    assert abrechnung() == [erinnerung]
    assert haken_speichern(None, pruefung, "abrechnung", True) and abrechnung() == []
    assert haken_speichern(None, pruefung, "abrechnung", False) and abrechnung() == [erinnerung]
    db.speichere_ausdrucke(pruefung, checkliste.ausdrucke_als_text({"abrechnung": DANACH}))
    assert abrechnung() == []
    db.speichere_ausdrucke(pruefung, "{}")
    set_veranstaltung(pruefung, verein="HSV", datum=TAG.isoformat(), wertungsrichter_1="Rita Richter",
                      checkliste_eigene='{"ausgeblendet": ["danach"]}')
    assert abrechnung() == []  # der Verein braucht den Punkt nicht


def test_kacheln_am_pruefungstag_umgekehrt_auch_mit_tab(qtbot, pruefung, heute):
    _teilnehmer_anlegen(pruefung, nachname="Offen", startnummer=None)
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    ansicht.resize(1000, 700)
    ansicht.show()

    def reihe():
        QApplication.processEvents()
        return [k.accessibleName() for k in sorted(ansicht._kacheln, key=lambda k: k.x())]

    vorher = reihe()
    assert vorher == ["1 Start", "1 ohne Startnummer", "1 Gebühr offen", "0 von 1 bewertet"]
    assert ansicht.bewertet_kachel.property("zustand") == ""
    heute(TAG)
    ansicht.aktualisieren()
    assert reihe() == vorher[::-1]
    assert ansicht.bewertet_kachel.property("zustand") == "offen"
    assert ansicht.bewertet_kachel.nextInFocusChain() is ansicht.gebuehren_kachel


def test_genau_ein_hauptknopf_und_fokus_bleibt_beim_neuladen(qtbot, pruefung, heute):
    _teilnehmer_anlegen(pruefung, nachname="Offen", startnummer=None)
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    assert [k.objectName() == "primaerButton" for k in ansicht.knoepfe].count(True) == 1
    knoepfe = list(ansicht.knoepfe)
    assert knoepfe[0].objectName() == "primaerButton"
    ansicht.aktualisieren()
    assert ansicht.knoepfe == knoepfe  # unverändert, also nicht neu gebaut


def test_spruenge_und_filter(qtbot, termin, heute):
    """Der Überblick öffnet die Ansicht und reicht die Auswahl weiter, wenn sie `filter_setzen` anbietet."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    _teilnehmer_anlegen(conn, nachname="Offen", startnummer=None)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    gefiltert = []
    fenster.teilnehmer_tab.filter_setzen = gefiltert.append
    ueberblick = fenster.ueberblick_ansicht
    for knopf, ziel in [(ueberblick.starts_kachel, "teilnehmer"), (ueberblick.nummern_kachel, "teilnehmer"),
                        (ueberblick.gebuehren_kachel, "teilnehmer"), (ueberblick.bewertet_kachel, "ergebnisse"),
                        *zip(ueberblick.knoepfe, ("teilnehmer", "teilnehmer", "teilnehmer", "zeitplan"), strict=True)]:
        fenster.rahmen.oeffnen("ueberblick")
        knopf.click()
        assert fenster.rahmen.aktueller_schluessel() == ziel
    assert gefiltert == ["starts", "nr", "geld", "nr", "geld", "chip"]


def test_sprung_zeigt_genau_die_gezaehlten_teilnehmer(qtbot, termin, heute):
    """Kachel und Liste nennen dieselben Starts, auch wenn dort vorher ein anderer Filter stand."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    _teilnehmer_anlegen(conn, nachname="Nummer", startnummer=None, bezahlt=True, chip_nr="276099900000001")
    _teilnehmer_anlegen(conn, nachname="Geld", startnummer=2, bezahlt=False, chip_nr="276099900000002")
    _teilnehmer_anlegen(conn, nachname="Chip", startnummer=3, bezahlt=True, chip_nr="")
    for nummer in (4, 5, 6):  # „Angaben prüfen“, aber mit Chip-Nr.: derselbe Hund zu oft gemeldet
        _teilnehmer_anlegen(conn, nachname="Oft", startnummer=nummer, bezahlt=True, chip_nr="276099900000004")
    weg = _teilnehmer_anlegen(conn, nachname="Weg", startnummer=None, bezahlt=False, chip_nr="")
    db.setze_keine_teilnahme(conn, weg, True)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab, ueberblick = fenster.teilnehmer_tab, fenster.ueberblick_ansicht

    def gezeigt():
        return sorted(tab._teilnehmer_je_id[tab.tabelle.item(z, 0).data(Qt.UserRole)]["nachname"]
                      for z in range(tab.tabelle.rowCount()) if not tab.tabelle.isRowHidden(z))

    assert ueberblick.starts_kachel.accessibleName() == "6 Starts"
    for knopf, namen, filter_name in [
        (ueberblick.nummern_kachel, ["Nummer"], "Ohne Startnummer 1"),
        (ueberblick.gebuehren_kachel, ["Geld"], "Nur Teilnehmende 6"),
        (ueberblick.knoepfe[2], ["Chip"], "Chip-Nr. fehlt 1"),
        (ueberblick.starts_kachel, ["Chip", "Geld", "Nummer", "Oft", "Oft", "Oft"], "Nur Teilnehmende 6"),
    ]:
        tab.filter_name.setText("gibt es nicht")
        fenster.rahmen.oeffnen("ueberblick")
        knopf.click()
        assert gezeigt() == namen
        # Erkennbar gefiltert, mit einem Weg zurück
        assert tab.chips.chip(tab.chips.wahl()).text() == filter_name
        assert tab.treffer_label.text() == f"{len(namen)} von 7 gezeigt"
        tab.alle_zeigen_btn.click()
        assert len(gezeigt()) == 7


def test_fehlende_chips_je_hund(qtbot, termin, heute):
    """Marco 24.12.2026 (22, 36): gezählt werden Hunde, die Liste zeigt deren Starts und nennt beide Zahlen."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())

    def melden(nachname, chip, disziplin="Trümmerfeld", hund="Rex"):
        return _teilnehmer_anlegen(conn, nachname=nachname, vorname="Kim", rufname_hund=hund, chip_nr=chip,
                                   disziplin=disziplin, bezahlt=True, startnummer=len(db.list_teilnehmer(conn)) + 1)

    def punkt():
        return next(p for p in was_ansteht(conn, lage_lesen(conn, VORHER)) if p.auswahl == "chip")

    melden("Ahorn", "folgt")  # Platzhalter zählt als fehlend
    melden("Ahorn", "", "Flächensuche")
    assert (punkt().titel, punkt().erklaerung) == ("1 Chip-Nummer fehlt", "1 Hund mit 2 Starts: Kim Ahorn (2 Starts)")
    melden("Birke", "276099900000001")
    melden("Birke", "", "Flächensuche")  # derselbe Hund, nur an einem Start eingetragen
    db.setze_keine_teilnahme(conn, melden("Ceder", ""), True)
    assert (punkt().titel, punkt().erklaerung) == (
        "2 Chip-Nummern fehlen", "2 Hunde mit 3 Starts: Kim Ahorn (2 Starts), Kim Birke")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    next(k for k in fenster.ueberblick_ansicht.knoepfe if k.text() == "Ergänzen").click()
    assert fenster.teilnehmer_tab.treffer_label.text() == "3 von 5 gezeigt (2 Hunde)"


@pytest.mark.parametrize("klappt", [True, False])
def test_jetzt_speichern(qtbot, termin, heute, monkeypatch, klappt):
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    _fertiger_start(conn, 1)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    offen = [True]
    ueberblick = fenster.ueberblick_ansicht
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: offen[0])
    ueberblick.ungespeichert = lambda: offen[0]
    monkeypatch.setattr(fenster.ergebnis_tab, "alle_speichern", lambda: offen.__setitem__(0, not klappt))
    ueberblick.aktualisieren()
    assert ueberblick._gezeigt[0].auswahl == SPEICHERN
    ueberblick.knoepfe[0].click()
    if klappt:
        assert fenster.rahmen.aktueller_schluessel() == "ueberblick"
        assert "gespeichert" not in ueberblick.zeilen[0].titel_label.text()
    else:
        assert fenster.rahmen.aktueller_schluessel() == "ergebnisse"


def test_gesperrte_ansicht_sperrt_auch_den_knopf(qtbot, pruefung, heute):
    _fertiger_start(pruefung, 1)
    heute(TAG)
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    ansicht.verweis_sperren("sicherung", "Während der Demo gesperrt")
    sperren = {k.text(): (k.isEnabled(), k.toolTip()) for k in ansicht.knoepfe}
    assert sperren["Sicherung erstellen"] == (False, "Während der Demo gesperrt")
    assert sperren["Ergebnisse eintragen"][0]


def test_checkliste_naechste_punkte_abhaken(qtbot, pruefung, heute):
    db.speichere_ausdrucke(pruefung, checkliste.ausdrucke_als_text({"anmeldeformular": VORHER}))
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    ansicht.resize(1000, 700)
    ansicht.show()
    assert list(ansicht.checkliste_zeilen) == checkliste.ALLE_KENNUNGEN[:4]
    assert ansicht.checkliste_zeilen["anmeldeformular"].schild.text() == "heute erstellt, bitte abhaken"
    assert checkliste.erledigte(get_veranstaltung(pruefung)) == set()
    zeile = ansicht.checkliste_zeilen["anmeldeformular"]
    qtbot.mouseClick(zeile, Qt.LeftButton, pos=zeile.text_label.geometry().center())  # Klick auf den Text
    assert checkliste.erledigte(get_veranstaltung(pruefung)) == {"anmeldeformular"}
    assert ansicht.checkliste_label.text() == "1 von 18 erledigt"
    assert ansicht.checkliste_zeilen["anmeldeformular"] is zeile  # bleibt zum Zurücknehmen stehen
    zeile.haken.setFocus()
    qtbot.keyClick(zeile.haken, Qt.Key_Space)
    assert checkliste.erledigte(get_veranstaltung(pruefung)) == set()
    zeile.haken.setChecked(True)
    ansicht.aktualisieren()  # erst beim nächsten Anzeigen rückt der nächste Punkt nach
    assert "anmeldeformular" not in ansicht.checkliste_zeilen and len(ansicht.checkliste_zeilen) == 4


def test_haken_nimmt_sich_zurueck_wenn_das_speichern_scheitert(qtbot, pruefung, heute, monkeypatch):
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    monkeypatch.setattr("desktop_ueberblick.haken_speichern", lambda *a: False)
    zeile = ansicht.checkliste_zeilen["veranstaltung"]
    zeile.haken.setChecked(True)
    assert not zeile.haken.isChecked() and zeile.text_label.objectName() == ""


def _namen(widgets) -> list[str]:
    return [w.accessibleName() or w.text() for w in widgets]


def test_tab_folge_wie_auf_dem_bildschirm(qtbot, pruefung, heute):
    """Kacheln, dann „Das steht an“, dann die Checkliste - auch nach jedem Neuaufbau."""
    for i in range(3):
        _teilnehmer_anlegen(pruefung, nachname=f"Offen{i}", startnummer=None)
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    ansicht.resize(1100, 700)
    ansicht.show()
    for tag in (VORHER, TAG, VORHER):
        heute(tag)
        ansicht.aktualisieren()
        qtbot.wait(20)
        haken = [z.haken for z in ansicht.checkliste_zeilen.values()]
        soll = [*_lesefolge(ansicht, ansicht._kacheln), *_lesefolge(ansicht, ansicht.knoepfe),
                ansicht.checkliste_btn, *_lesefolge(ansicht, haken)]
        assert len(ansicht.knoepfe) >= 2 and len(haken) == 4
        assert _namen(_tab_folge(ansicht)) == _namen(soll)


def _ueberblick_im_fenster(qtbot, termin, tag):
    fenster = HauptFenster(*termin)
    qtbot.addWidget(fenster)
    qtbot.gehalten = fenster
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    qtbot.waitUntil(fenster.isActiveWindow)
    fenster.rahmen.oeffnen("ueberblick")
    qtbot.wait(20)
    return fenster


def _fenster_wechseln(qtbot, fenster):
    anderes = QWidget()
    qtbot.addWidget(anderes)
    anderes.show()
    anderes.activateWindow()
    qtbot.waitUntil(lambda: not fenster.isActiveWindow())
    anderes.close()
    qtbot.wait(20)
    qtbot.waitUntil(lambda: fenster.activateWindow() or fenster.isActiveWindow())
    qtbot.wait(20)


def test_nach_mitternacht_frischt_das_aktivieren_den_ueberblick_auf(qtbot, termin, heute):
    conn, _pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    _teilnehmer_anlegen(conn, nachname="Offen", startnummer=None)
    heute(TAG - datetime.timedelta(days=1))
    fenster = _ueberblick_im_fenster(qtbot, termin, TAG)
    ansicht = fenster.ueberblick_ansicht
    assert ansicht.kopf.unterzeile_label.text() == "Morgen ist Prüfungstag"
    knopf = next(k for k in ansicht.knoepfe if k.text() == "Startnummern vergeben")
    knopf.setFocus()
    qtbot.waitUntil(knopf.hasFocus)
    heute(TAG)
    _fenster_wechseln(qtbot, fenster)
    assert ansicht.kopf.unterzeile_label.text() == "Heute ist Prüfungstag"
    neu = fenster.focusWidget()
    assert neu in ansicht.knoepfe and neu.text() == "Startnummern vergeben"


def test_aktivieren_ohne_aenderung_liest_nicht_neu(qtbot, termin, heute, monkeypatch):
    """Jeder geschlossene Dialog aktiviert das Fenster; ein gerade gesetzter Haken bleibt dabei stehen."""
    conn, _pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    fenster = _ueberblick_im_fenster(qtbot, termin, TAG)
    ansicht = fenster.ueberblick_ansicht
    haken = next(iter(ansicht.checkliste_zeilen.values())).haken
    haken.click()
    gelesen = []
    echt = ansicht.aktualisieren
    monkeypatch.setattr(ansicht, "aktualisieren", lambda: (gelesen.append(1), echt()))
    _fenster_wechseln(qtbot, fenster)
    assert gelesen == [] and haken.isChecked()


def test_aktivieren_zeigt_aenderungen_eines_anderen_programms(qtbot, termin, heute, monkeypatch):
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    fenster = _ueberblick_im_fenster(qtbot, termin, TAG)
    gelesen = []
    monkeypatch.setattr(fenster.ueberblick_ansicht, "aktualisieren", lambda: gelesen.append(1))
    with contextlib.closing(sqlite3.connect(pfad)) as zweite:
        zweite.execute("UPDATE veranstaltung SET ort = 'Neustadt'")
        zweite.commit()
    _fenster_wechseln(qtbot, fenster)
    assert gelesen == [1]


def _ansicht_stand(ansicht) -> list[str]:
    return [label.text() for label in ansicht.findChildren(QLabel) if label.isVisible()]


@pytest.mark.parametrize("ab_abfrage", [0, 1, 2, 3])
def test_gesperrte_datei_haelt_das_aktivieren_nicht_auf(qtbot, termin, heute, monkeypatch, ab_abfrage):
    """Gesperrt: gleich weiter mit dem alten Stand, beim nächsten Mal der neue. Die Sperre kommt auch mitten im
    Lesen (vor der n-ten Leseabfrage des Auffrischens), dann mischt sich nichts."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    fenster = _ueberblick_im_fenster(qtbot, termin, TAG)
    ansicht = fenster.ueberblick_ansicht
    alt = _ansicht_stand(ansicht)
    with contextlib.closing(sqlite3.connect(pfad, isolation_level=None)) as fremd:
        fremd.execute("UPDATE veranstaltung SET datum = '2030-01-01'")
        gelesen = []

        def sperren(was):
            if len(gelesen) == ab_abfrage:
                fremd.execute("BEGIN EXCLUSIVE")
            gelesen.append(was)

        for name in ("lage_lesen", "was_ansteht", "get_veranstaltung"):
            echt = getattr(desktop_ueberblick, name)
            monkeypatch.setattr(desktop_ueberblick, name,
                                lambda *a, _echt=echt, _name=name, **k: (sperren(_name), _echt(*a, **k))[1])
        if ab_abfrage == 0:
            sperren("vorab")
        anfang = time.monotonic()
        ansicht.auffrischen_falls_veraltet()
        assert time.monotonic() - anfang < 1.5
        if fremd.in_transaction:
            assert _ansicht_stand(ansicht) == alt
            fremd.execute("ROLLBACK")
        ansicht.auffrischen_falls_veraltet()
        assert _ansicht_stand(ansicht) != alt
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000


def test_aenderung_waehrend_des_lesens_kommt_beim_naechsten_mal(qtbot, termin, heute, monkeypatch):
    """Ändert jemand die Datei, nachdem das Datum schon gelesen ist, gilt die Anzeige weiter als veraltet."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum=TAG.isoformat())
    ansicht = _ueberblick_im_fenster(qtbot, termin, TAG).ueberblick_ansicht
    alt = _ansicht_stand(ansicht)
    echt = desktop_ueberblick.was_ansteht
    with contextlib.closing(sqlite3.connect(pfad, isolation_level=None)) as fremd:
        def dazwischen(*a, **k):
            fremd.execute("UPDATE veranstaltung SET datum = '2030-01-01'")
            return echt(*a, **k)

        monkeypatch.setattr(desktop_ueberblick, "was_ansteht", dazwischen)
        ansicht.aktualisieren()
        monkeypatch.setattr(desktop_ueberblick, "was_ansteht", echt)
        assert _ansicht_stand(ansicht) == alt
        ansicht.auffrischen_falls_veraltet()
        assert _ansicht_stand(ansicht) != alt


def test_haken_behaelt_den_fokus_beim_neuaufbau(qtbot, pruefung, heute):
    ansicht = UeberblickAnsicht(pruefung)
    qtbot.addWidget(ansicht)
    ansicht.show()
    qtbot.waitExposed(ansicht)
    ansicht.activateWindow()
    kennungen = list(ansicht.checkliste_zeilen)
    dritter = ansicht.checkliste_zeilen[kennungen[2]].haken
    dritter.setFocus()
    qtbot.waitUntil(dritter.hasFocus)
    ansicht.checkliste_zeilen[kennungen[0]].haken.setChecked(True)
    ansicht.aktualisieren()
    qtbot.wait(20)
    assert ansicht.focusWidget() is ansicht.checkliste_zeilen[kennungen[2]].haken


# --- Checkliste nach dem Abstand zum Prüfungstag (UX-Test 12/2026, B16) ---------------------------


def _checkliste_im_ueberblick(qtbot, conn) -> tuple[list[str], str]:
    ansicht = UeberblickAnsicht(conn)
    qtbot.addWidget(ansicht)
    fruehere = ansicht.checkliste_frueher_label
    return list(ansicht.checkliste_zeilen), "" if fruehere.isHidden() else fruehere.text()


@pytest.mark.parametrize("tage, erster, frueher", [
    (30, "veranstaltung", 0), (9, "veranstaltung", 0), (8, "zeitplan", 4), (4, "zeitplan", 4),
    (3, "startnummern", 7), (1, "startnummern", 7), (0, "ergebnisse", 11), (-1, "ergebnisliste", 13),
    (-200, "ergebnisliste", 13),
])
def test_checkliste_beginnt_mit_der_passenden_kategorie(qtbot, pruefung, heute, tage, erster, frueher):
    """Am Prüfungstag standen im Überblick noch die Punkte aus „Wochen vorher“."""
    heute(TAG - datetime.timedelta(days=tage))
    kennungen, text = _checkliste_im_ueberblick(qtbot, pruefung)
    anfang = checkliste.ALLE_KENNUNGEN.index(erster)
    assert kennungen == checkliste.ALLE_KENNUNGEN[anfang:anfang + 4]
    assert text == (f"{frueher} frühere Punkte sind noch offen" if frueher else "")


def test_checkliste_zeigt_fruehere_punkte_wenn_sonst_nichts_offen_ist(qtbot, pruefung, heute):
    heute(TAG)
    offen = {"zahlungen", "listen"}
    set_veranstaltung(pruefung, verein="HSV", datum=TAG.isoformat(),
                      checkliste=checkliste.als_text(set(checkliste.ALLE_KENNUNGEN) - offen))
    assert _checkliste_im_ueberblick(qtbot, pruefung) == (["zahlungen", "listen"], "")
    set_veranstaltung(pruefung, verein="HSV", datum=TAG.isoformat(),
                      checkliste=checkliste.als_text(set(checkliste.ALLE_KENNUNGEN) - offen
                                                     - {"ergebnisse", "speichern", "sicherung"}))
    assert _checkliste_im_ueberblick(qtbot, pruefung) == (
        ["ergebnisse", "speichern", "sicherung", "zahlungen"], "1 früherer Punkt ist noch offen")


def test_checkliste_eigene_und_ausgeblendete_kategorien(qtbot, pruefung, heute):
    """Eigene Kategorien gehören zu keinem Zeitpunkt, auch nicht mit dem Namen einer festen; sie stehen wie bisher
    hinter den festen. Ist die passende Kategorie ausgeblendet, geht es mit der nächsten weiter."""
    heute(TAG)
    eigene = checkliste.eigene_lesen(None)
    eigene = checkliste.kategorie_hinzufuegen(eigene, "Wochen vorher")
    eigene = checkliste.punkt_hinzufuegen(eigene, "e1", "Zelt ausleihen")
    eigene = checkliste.punkt_hinzufuegen(eigene, "vorher", "Platz mieten")
    eigene = checkliste.punkt_hinzufuegen(eigene, "danach", "Pokale übergeben")
    eigene = checkliste.ausblenden(eigene, "tag")
    eigene = checkliste.ausblenden(eigene, "kurz")

    def speichern(erledigt):
        set_veranstaltung(pruefung, verein="HSV", datum=TAG.isoformat(), checkliste=json.dumps(sorted(erledigt)),
                          checkliste_eigene=checkliste.eigene_als_text(eigene))

    speichern(set())
    assert _checkliste_im_ueberblick(qtbot, pruefung) == (
        ["ergebnisliste", "etiketten", "statistik", "abrechnung"], "8 frühere Punkte sind noch offen")
    speichern({"ergebnisliste", "etiketten", "statistik", "abrechnung"})
    assert _checkliste_im_ueberblick(qtbot, pruefung) == (
        ["e4", "sicherung", "e2", "veranstaltung"], "7 frühere Punkte sind noch offen")


def test_checkliste_ohne_lesbares_datum_wie_bisher(qtbot, conn, heute):
    assert _checkliste_im_ueberblick(qtbot, conn) == (checkliste.ALLE_KENNUNGEN[:4], "")
