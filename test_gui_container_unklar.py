"""Prüfung 17: Was die Fenster über geholte Ergebnisse sagen, wenn sich die Termin-Datei geändert hat (Sicherung, Kopie, von außen) oder im Web
etwas anderes steht als in ihr. Dazu: gleiche Starts aus zwei Web-Terminen, Tastatur und Rollstelle beim Auffrischen."""

# ruff: noqa: F811 - die Fixtures aus den anderen Testdateien heißen wie die Argumente der Tests

from __future__ import annotations

import datetime
import os
import sqlite3
from contextlib import closing

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

import container_weg as cw
import db_sicherung
import desktop_container as dc
import desktop_start
import desktop_verwaltung
import desktop_web
from db import delete_teilnehmer, eintragen_ergebnis, init_db, liste_termine, setze_ergebnis_status
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _konflikt_box_ersetzen, _teilnehmer_anlegen
from test_gui_container import ZWEITE, bereich, fenster, fertig, lager, vorbereitet  # noqa: F401 - die Fixtures
from test_gui_container_holen import (  # noqa: F401 - die Fixtures
    NEU, T, _frage, _hole, _id, _Server, _werte, _zweiter, aus_kopie, web)
from test_gui_web import _veranstaltung, berichte, meldungen, wahlen  # noqa: F401 - die Fixtures

TAG = datetime.date(2027, 5, 8)
BERUHIGT = ("Alle Starts haben ein Ergebnis", "Alles ist geholt", "nichts mehr zu tun", "alles ist geholt", "Eintragungen der Richter sind geholt",
            "Eintragungen der Richter geholt", cw.KURZ_FERTIG)


def _sagen() -> str:
    kasten = dc.start_kasten()
    return f"{kasten.titel} | {kasten.text}"


def _beruhigt(text: str) -> list[str]:
    return [x for x in BERUHIGT if x in text]


# --- F1: „alles geholt“ gehört zu genau diesem Stand der Datei -------------------------------------

@pytest.fixture
def geschlossen(qtbot, _termine_ordner_schuetzen, bereich, lager, meldungen, wahlen, berichte, monkeypatch):
    """Termin von heute, alle Starts mit Ergebnis, alles geholt, Web-Version gestoppt, Termin wirklich geschlossen. `alt`: seine Kopie von vor dem
    Holen."""
    ordner = _termine_ordner_schuetzen
    pfad = str(ordner / "Pruefung.sqlite")
    conn = init_db(pfad)
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    monkeypatch.setattr(desktop_start, "_heute", lambda: TAG)
    monkeypatch.setattr(desktop_start, "liste_termine", lambda: liste_termine(ordner))
    _veranstaltung(conn)
    for nummer, name in enumerate(("Alpha", "Beta"), 1):
        _teilnehmer_anlegen(conn, nachname=name, startnummer=nummer, disziplin="Trümmerfeld")
    bereich.ansicht.conn = conn
    dc.termin_setzen(pfad, bereich.ansicht)
    vorbereitet(qtbot, bereich, lager)
    server = _Server()
    monkeypatch.setattr(desktop_web.web_sync, "WebClient", server.client)
    monkeypatch.setattr(desktop_web.time, "sleep", lambda _s: None)
    lager.podman.exec_antwort["psql"] = server.psql
    server.ansicht, server.conn, server.datei, server.wahlen, server.ordner = bereich.ansicht, conn, pfad, wahlen, ordner
    desktop_web.termin_veroeffentlichen(bereich.ansicht)
    fertig(qtbot, bereich)
    server.zip = str(ordner.parent / "sicherung.zip")
    db_sicherung.sicherung_erstellen(server.zip, ordner=ordner)
    server.kopie = db_sicherung._vor_ueberschreiben_aufheben(ordner / "Pruefung.sqlite", ordner.parent / "Auto-Sicherung")
    dc.terminliste_setzen(liste_termine(ordner))
    server.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, server, "knopf")
    eintragen_ergebnis(conn, _id(conn, "Beta"), T, 11, 12)
    bereich._takt_abgelaufen()
    _frage(qtbot, bereich, lager, stoppen="stoppen")
    assert bereich.steuerung.lage.zustand != "laeuft"
    dc.termin_nachsehen()
    dc.termin_setzen(None)
    conn.close()
    lager.fragen.clear()
    return server


def _start(qtbot):
    dialog = desktop_start.StartDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog


def _zurueckspielen(qtbot, dialog, geschlossen, monkeypatch, wie) -> None:
    if wie == "sicherung":
        monkeypatch.setattr("desktop_verwaltung.QFileDialog.getOpenFileName", lambda *_a, **_k: (geschlossen.zip, ""))
        monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_bericht_zeigen", lambda *_a: None)
        gefragt = _konflikt_box_ersetzen(monkeypatch, "Überschreiben")
        dialog.sicherung_btn.click()
        assert gefragt
    elif wie == "kopie":
        dialog.uebernehmen_btn.click()
    else:  # außerhalb des Programms
        with open(geschlossen.kopie, "rb") as quelle, open(geschlossen.datei, "wb") as ziel:
            ziel.write(quelle.read())
        dialog._aktualisieren()


@pytest.mark.parametrize("tag", [TAG, TAG + datetime.timedelta(days=1)], ids=["heute", "gestern"])
@pytest.mark.parametrize("wie", ["sicherung", "kopie", "von_aussen"])
def test_startfenster_beruhigt_nach_dem_zurueckspielen_nicht(qtbot, geschlossen, monkeypatch, wie, tag):
    for modul in (dc, desktop_start):
        monkeypatch.setattr(modul, "_heute", lambda: tag)
    for art in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, art, lambda *a, **_k: pytest.fail(f"unerwartet: {a[1:3]}"))
    dc.terminliste_setzen(liste_termine(geschlossen.ordner))
    assert _beruhigt(_sagen()) or tag != TAG  # vorher stimmt es
    if wie == "kopie":
        os.rename(geschlossen.datei, geschlossen.ordner / ".Pruefung.sqlite.x.alt")
        (geschlossen.ordner / ".Pruefung.sqlite.y.tmp").write_bytes(b"halb")
    dialog = _start(qtbot)
    _zurueckspielen(qtbot, dialog, geschlossen, monkeypatch, wie)
    with closing(sqlite3.connect(geschlossen.datei)) as conn:
        conn.row_factory = sqlite3.Row
        assert _werte(conn, "Alpha") != (30, 20)
    text = _sagen()
    assert not _beruhigt(text), text
    assert dc.offene_titel() and "Unklar" in " ".join((text, dc.sicherung_hinweis()))


@pytest.mark.parametrize("wie", ["sicherung", "von_aussen"])
def test_geoeffnete_ansicht_beruhigt_nach_dem_zurueckspielen_nicht(qtbot, bereich, geschlossen, monkeypatch, wie):
    """Ohne Podman-Aufruf: Dass im Web etwas steht, was in der Datei fehlt, weiß das Programm vom letzten Nachsehen."""
    dialog = _start(qtbot)
    _zurueckspielen(qtbot, dialog, geschlossen, monkeypatch, wie)
    with closing(init_db(geschlossen.datei)) as conn:
        bereich.ansicht.conn = conn
        dc.termin_setzen(geschlossen.datei, bereich.ansicht)
        bereich.zeigen()
        text = f"{bereich.karte.titel_label.text()} | {bereich.stand_text.text()}"
        ueberblick = " ".join(f"{h.titel} {h.text}" for h in dc.ueberblick_hinweise(TAG))
        assert not _beruhigt(text) and not _beruhigt(ueberblick), (text, ueberblick)
        assert dc.offene_termine()[0] and "Unklar" in dc.sicherung_hinweis()
        dc.termin_setzen(None)


def test_oeffnen_und_schliessen_ohne_aenderung_bleibt_fertig(qtbot, bereich, geschlossen):
    dc.terminliste_setzen(liste_termine(geschlossen.ordner))
    vorher = _sagen()
    assert _beruhigt(vorher)
    for _runde in range(2):
        conn = init_db(geschlossen.datei)
        bereich.ansicht.conn = conn
        dc.termin_setzen(geschlossen.datei, bereich.ansicht)
        bereich.zeigen()
        dc.termin_nachsehen()
        dc.termin_setzen(None)
        conn.close()
        dc.terminliste_setzen(liste_termine(geschlossen.ordner))
        assert _sagen() == vorher


# --- F2: unklar statt „noch nicht geholt“, und Ruhe nach dem Bestätigen ----------------------------

@pytest.fixture
def abweichend(qtbot, web, bereich, lager, aus_kopie, monkeypatch):
    """Im Web steht 30/20, in der Datei wieder 10/10 aus einer älteren Kopie."""
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    dc.terminliste_setzen([dc_info(web)])
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    aus_kopie.zurueck()
    _hole(qtbot, web, "knopf")
    return web


def dc_info(web):
    from db_termine import TerminInfo
    return TerminInfo(web.datei, "termin.sqlite", "Musterverein", None, "Musterstadt", NEU, 2, True)


def _alle_stellen(qtbot, web, bereich) -> dict[str, str]:
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    stellen = {"ansicht": f"{bereich.karte.titel_label.text()} | {bereich.stand_text.text()}",
               "ueberblick": " ".join(f"{h.titel} | {h.text}" for h in dc.ueberblick_hinweise(TAG)), "sicherung": dc.sicherung_hinweis()}
    dc.termin_setzen(None)
    try:
        stellen["startfenster"] = _sagen()
    finally:
        dc.termin_setzen(web.datei, web.ansicht)
    return stellen


def _unklar(stellen: dict[str, str]) -> dict[str, bool]:
    return {wo: "Unklar, ob al" in text for wo, text in stellen.items()}


def test_abweichung_ist_ueberall_unklar_und_nennt_den_weg(qtbot, abweichend, bereich, lager):
    stellen = _alle_stellen(qtbot, abweichend, bereich)
    assert all(_unklar(stellen).values()), stellen
    for wo, text in stellen.items():
        assert "noch nicht geholt" not in text.lower() and "„Ergebnisse eintragen“" in text and "beim Stoppen" in text, (wo, text)
        assert ".." not in text and ". ." not in text, (wo, text)
    assert "ist unklar bei" in _frage(qtbot, bereich, lager)[1]


@pytest.mark.parametrize("danach", ["nichts", "geholt", "web", "datei"])
def test_nach_dem_bestaetigen_ist_ruhe_bis_sich_etwas_aendert(qtbot, abweichend, bereich, lager, danach):
    web = abweichend
    assert _frage(qtbot, bereich, lager, stoppen="stoppen")[0]
    bereich.steuerung.handeln("Start", lambda v: v.starten())
    fertig(qtbot, bereich)
    stellen = _alle_stellen(qtbot, web, bereich)
    assert not any(_unklar(stellen).values()), stellen
    for wo, text in stellen.items():  # Ruhe, aber keine falsche Beruhigung
        assert "noch nicht geholt" not in text.lower() and not _beruhigt(text), (wo, text)
    if danach == "geholt":
        _hole(qtbot, web, "knopf")
    elif danach == "web":
        web.eintragen("termin_1", "Alpha", 33, 20)
    elif danach == "datei":
        eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 12, 12)
    stellen = _alle_stellen(qtbot, web, bereich)
    frage = _frage(qtbot, bereich, lager)
    if danach in ("nichts", "geholt"):
        assert not any(_unklar(stellen).values()) and "ist unklar bei" not in frage[1], (stellen, frage)
        assert not any("noch nicht geholt" in t.lower() or _beruhigt(t) for t in stellen.values()), stellen
    elif danach == "web":  # etwas Neues, das sicher noch nicht geholt ist
        assert all("noch nicht geholt" in t.lower() for t in stellen.values()) and frage[0], stellen
    else:
        assert all(_unklar(stellen).values()) and "12/12" in frage[1], (stellen, frage)


_SPAETER = {  # None: Das ist kein neuer Unterschied zum Web
    "neuer Start im Web": lambda web, conn, alpha: web.eintragen("termin_1", "Beta", 5, 5),
    "im Web gelöscht": lambda web, conn, alpha: web.eintragen("termin_1", "Alpha", None, None),
    "umgemeldet": lambda web, conn, alpha: conn.execute("UPDATE teilnehmer SET disziplin = 'Flächensuche' WHERE id = ?", (alpha,)),
    "andere Startnummer": lambda web, conn, alpha: conn.execute("UPDATE teilnehmer SET startnummer = 77 WHERE id = ?", (alpha,)),
    "gelöscht": lambda web, conn, alpha: delete_teilnehmer(conn, alpha),
    "Wert gelöscht": lambda web, conn, alpha: eintragen_ergebnis(conn, alpha, T, None, None),
    "disqualifiziert": None,  # nur in der Datei, im Web steht dazu nichts
    "neuer Start in der Datei": None,
    "eigene Punkte für Beta": None,
}


@pytest.mark.parametrize("was", _SPAETER)
def test_bestaetigtes_verdeckt_keine_spaetere_aenderung(qtbot, abweichend, bereich, lager, was):
    """Anzeige und Rückfrage vor dem Stoppen urteilen gleich. Was nur am PC dazukommt und im Web kein Gegenstück hat, ist kein neuer Unterschied."""
    web, conn = abweichend, abweichend.conn
    alpha = _id(conn, "Alpha")
    _frage(qtbot, bereich, lager, stoppen="stoppen")
    bereich.steuerung.handeln("Start", lambda v: v.starten())
    fertig(qtbot, bereich)
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    if _SPAETER[was] is not None:
        _SPAETER[was](web, conn, alpha)
    elif was == "disqualifiziert":
        setze_ergebnis_status(conn, _id(conn, "Beta"), disqualifiziert=True, abbruch=False)
    elif was == "neuer Start in der Datei":
        eintragen_ergebnis(conn, _teilnehmer_anlegen(conn, nachname="Gamma", startnummer=3, disziplin=T), T, 9, 9)
    else:
        eintragen_ergebnis(conn, _id(conn, "Beta"), T, 9, 9)
    conn.commit()
    stellen = _alle_stellen(qtbot, web, bereich)
    frage = _frage(qtbot, bereich, lager)[1]
    gemeldet = {wo: "Unklar, ob al" in t or "noch nicht geholt" in t.lower() for wo, t in stellen.items()}
    assert set(gemeldet.values()) == {_SPAETER[was] is not None}, stellen
    assert ("holen" in frage.lower() and ("ist unklar bei" in frage or "nicht geholt" in frage)) == (_SPAETER[was] is not None), frage
    for text in stellen.values():
        assert not any(x in text for x in ("Alles ist geholt", "alles ist geholt", cw.KURZ_FERTIG)), stellen


# Prüfung 18, F1: Was geholt war und danach in der Datei fehlt, lässt sich bestätigen, wenn die Frage es nennt.
_WEG = {
    "gelöscht": (lambda conn, i: delete_teilnehmer(conn, i), "- Nr. 2 Beta, Max: Trümmerfeld 25/15 (in deiner Datei nicht gefunden)"),
    "umbenannt": (lambda conn, i: conn.execute("UPDATE teilnehmer SET nachname = 'Gamma' WHERE id = ?", (i,)),
                  "- Nr. 2 Beta, Max: Trümmerfeld 25/15 (in deiner Datei nicht gefunden)"),
    "umnummeriert": (lambda conn, i: conn.execute("UPDATE teilnehmer SET startnummer = 77 WHERE id = ?", (i,)),
                     "- Nr. 2 Beta, Max: Trümmerfeld 25/15 (in deiner Datei nicht gefunden)"),
    "umgemeldet": (lambda conn, i: conn.execute("UPDATE teilnehmer SET disziplin = 'Flächensuche' WHERE id = ?", (i,)),
                   "- Nr. 2 Beta, Max – Trümmerfeld 25/15: steht in deiner Datei, zählt dort aber nicht (gemeldet für Flächensuche)"),
    "geleert": (lambda conn, i: eintragen_ergebnis(conn, i, T, None, None), "- Nr. 2 Beta, Max – Trümmerfeld: im Web 25/15, hier nichts"),
}


def _wieder_starten(qtbot, bereich) -> None:
    bereich.steuerung.handeln("Start", lambda v: v.starten())
    fertig(qtbot, bereich)


def _bestaetigen(qtbot, bereich, lager) -> str:
    """Text der Frage beim Stoppen; danach läuft die Web-Version wieder."""
    text = _frage(qtbot, bereich, lager, stoppen="stoppen")[1]
    _wieder_starten(qtbot, bereich)
    return text


def _beide_geholt_alpha_anders(qtbot, web, aus_kopie) -> None:
    """Alpha 30/20 und Beta 25/15 sind geholt, danach kommt bei Alpha 10/10 aus der Kopie zurück."""
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 30, 20)
    web.eintragen("termin_1", "Beta", 25, 15)
    _hole(qtbot, web, "knopf")
    aus_kopie.zurueck()
    _hole(qtbot, web, "knopf")


def _nicht_belegt(conn) -> None:
    """Wie nach dem Holen, wenn etwas aus dem Web in der Datei fehlt."""
    s = dc.steuerung()
    kennung, termine = dc._gesehen()
    for t in termine:
        dc.web_beleg.beleg_zuruecknehmen(conn, kennung, t.schema)
    s.zahlen_von = None


@pytest.mark.parametrize("vorher", [False, True], ids=["allein", "nach anderem Bestätigten"])
@pytest.mark.parametrize("was", _WEG)
def test_was_in_der_datei_fehlt_wird_genannt_und_laesst_sich_bestaetigen(qtbot, abweichend, bereich, lager, aus_kopie, was, vorher):
    web, conn = abweichend, abweichend.conn
    if not vorher:
        eintragen_ergebnis(conn, _id(conn, "Alpha"), T, 30, 20)
        web.eintragen("termin_1", "Beta", 25, 15)
        _hole(qtbot, web, "knopf")
    else:
        _beide_geholt_alpha_anders(qtbot, web, aus_kopie)
        assert BETA_FEHLT not in _bestaetigen(qtbot, bereich, lager)
    aendern, zeile = _WEG[was]
    aendern(conn, _id(conn, "Beta"))
    conn.commit()
    _nicht_belegt(conn)
    stellen = _alle_stellen(qtbot, web, bereich)
    assert all(_unklar(stellen).values()), stellen
    text = _bestaetigen(qtbot, bereich, lager)
    assert zeile in text and ("vielleicht gelöscht, umbenannt" in text) == (was not in ("geleert", "umgemeldet")), text
    assert "steht genauso in deiner Datei" not in text
    for _runde in range(2):  # auch nach noch einem Holen
        stellen = _alle_stellen(qtbot, web, bereich)
        assert not any(_unklar(stellen).values()) and not any("noch nicht geholt" in t.lower() for t in stellen.values()), stellen
        assert not any(x in t for x in ("Alles ist geholt", "alles ist geholt", cw.KURZ_FERTIG) for t in stellen.values()), stellen
        assert "ist unklar bei" not in _frage(qtbot, bereich, lager)[1]
        _hole(qtbot, web, "knopf")
        if was != "gelöscht":  # das Holen findet ihn wieder oder trägt den Wert neu ein; dann ist er da oder es fragt neu
            break
    # Das endgültige Löschen fragt weiter, egal was bestätigt ist.
    if was == "gelöscht":
        titel, text, _knoepfe, _vorgabe = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
        assert titel == ZWEITE and zeile in text


BETA_FEHLT = "Beta, Max: Trümmerfeld 25/15 (in deiner Datei nicht gefunden)"


@pytest.mark.parametrize("wann", ["danach", "während der Frage"])
@pytest.mark.parametrize("was", ["Richter ändert", "Teilnehmer wieder da", "zweiter gelöscht", "zweiter umgemeldet"])
def test_bestaetigtes_fehlen_verdeckt_nichts_spaeteres(qtbot, abweichend, bereich, lager, monkeypatch, was, wann):
    web, conn = abweichend, abweichend.conn
    eintragen_ergebnis(conn, _id(conn, "Alpha"), T, 30, 20)
    web.eintragen("termin_1", "Beta", 25, 15)
    _hole(qtbot, web, "knopf")
    delete_teilnehmer(conn, _id(conn, "Beta"))

    def aendern():
        if was == "Richter ändert":
            web.eintragen("termin_1", "Beta", 26, 15)
        elif was == "Teilnehmer wieder da":  # neu angelegt, ohne den Wert aus dem Web
            _teilnehmer_anlegen(conn, nachname="Beta", startnummer=2, disziplin=T)
        elif was == "zweiter gelöscht":
            delete_teilnehmer(conn, _id(conn, "Alpha"))
        else:
            conn.execute("UPDATE teilnehmer SET disziplin = 'Flächensuche' WHERE nachname = 'Alpha'")
            conn.commit()

    if wann == "danach":
        assert BETA_FEHLT in _bestaetigen(qtbot, bereich, lager)
        assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
        aendern()
    else:
        echt = dc._wahl

        def wahl(parent, titel, *a, **k):
            if titel == "Web-Version stoppen":
                aendern()
            return echt(parent, titel, *a, **k)

        with monkeypatch.context() as patch:
            patch.setattr(dc, "_wahl", wahl)
            assert BETA_FEHLT in _bestaetigen(qtbot, bereich, lager)
    stellen = _alle_stellen(qtbot, web, bereich)
    assert all("Unklar, ob al" in t or "noch nicht geholt" in t.lower() for t in stellen.values()), stellen
    frage = _frage(qtbot, bereich, lager)[1]
    assert "holen" in frage.lower() and ("ist unklar bei" in frage or "nicht geholt" in frage.lower()), frage
    if was == "zweiter gelöscht":
        assert "Alpha, Max: Trümmerfeld 30/20 (in deiner Datei nicht gefunden)" in frage


@pytest.mark.parametrize("was", ["umgemeldet", "geleert"])
def test_nach_dem_bestaetigen_wieder_gleich(qtbot, abweichend, bereich, lager, was):
    """Der Nutzer macht die bestätigte Änderung rückgängig: Die Frage sagt, dass alles gleich ist, und danach behauptet nichts mehr einen
    Unterschied (Prüfung 19)."""
    web, conn = abweichend, abweichend.conn
    eintragen_ergebnis(conn, _id(conn, "Alpha"), T, 30, 20)
    web.eintragen("termin_1", "Beta", 25, 15)
    _hole(qtbot, web, "knopf")
    aendern, zeile = _WEG[was]
    aendern(conn, _id(conn, "Beta"))
    conn.commit()
    _nicht_belegt(conn)
    assert zeile in _bestaetigen(qtbot, bereich, lager)
    if was == "umgemeldet":
        conn.execute("UPDATE teilnehmer SET disziplin = ? WHERE nachname = 'Beta'", (T,))
        conn.commit()
    else:
        eintragen_ergebnis(conn, _id(conn, "Beta"), T, 25, 15)
    assert all(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    text = _bestaetigen(qtbot, bereich, lager)
    assert "Alles, was im Web eingetragen ist, steht genauso in deiner Datei." in text and "Im Web steht etwas anderes" not in text, text
    stellen = _alle_stellen(qtbot, web, bereich)
    assert not any(_unklar(stellen).values()) and not any("noch etwas anderes" in t for t in stellen.values()), stellen


def test_neues_im_web_ohne_teilnehmer_wird_genannt_aber_nicht_bestaetigt(qtbot, web, bereich, lager, monkeypatch):
    """Noch nie geholt: Genannt wird es, „geholt“ oder erledigt ist es durch das Stoppen nicht."""
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    web.eintragen("termin_1", "Beta", 25, 15)
    for _runde in range(2):
        text = _bestaetigen(qtbot, bereich, lager)
        assert "Noch nicht geholt" in text and BETA_FEHLT in text
        assert "noch nicht geholt" in _alle_stellen(qtbot, web, bereich)["ansicht"].lower()


def test_geloeschter_ohne_wert_im_web(qtbot, web, bereich, lager, monkeypatch):
    """Sein Ergebnis stand nur in der Datei. Die Frage sagt, dass nichts fehlt, und danach ist Ruhe."""
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    dc.terminliste_setzen([dc_info(web)])
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    beta = _id(web.conn, "Beta")
    eintragen_ergebnis(web.conn, beta, T, 9, 9)
    delete_teilnehmer(web.conn, beta)
    assert all(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    assert "Alles, was im Web eingetragen ist, steht genauso in deiner Datei." in _bestaetigen(qtbot, bereich, lager)
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values()) and _frage(qtbot, bereich, lager)[1].count("unklar") == 0
    _wieder_starten(qtbot, bereich)  # ohne etwas zu fragen, hat das Programm gleich gestoppt
    web.eintragen("termin_1", "Beta", 25, 15)
    assert BETA_FEHLT in _frage(qtbot, bereich, lager)[1]


def test_fehlen_in_zwei_web_terminen(qtbot, web, bereich, lager, monkeypatch):
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    dc.terminliste_setzen([dc_info(web)])
    _zweiter(qtbot, web, bereich, lager, NEU)
    web.eintragen("termin_1", "Beta", 25, 15)
    web.eintragen("termin_2", "Beta", 25, 15)
    _hole(qtbot, web, "knopf")
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    assert all(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    assert _bestaetigen(qtbot, bereich, lager).count(BETA_FEHLT) == 1
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    web.eintragen("termin_2", "Beta", 26, 15)
    stellen = _alle_stellen(qtbot, web, bereich)
    assert all("noch nicht geholt" in t.lower() for t in stellen.values()), stellen


def test_mehr_fehlendes_als_die_frage_nennt(qtbot, abweichend, bereich, lager, aus_kopie, monkeypatch):
    """Bestätigt ist nur, was dastand; der Rest kommt beim nächsten Mal."""
    web, conn = abweichend, abweichend.conn
    _beide_geholt_alpha_anders(qtbot, web, aus_kopie)
    delete_teilnehmer(conn, _id(conn, "Beta"))
    monkeypatch.setattr(dc, "_EINTRAGUNGEN_HOECHSTENS", 1)
    assert "und 1 weitere" in _bestaetigen(qtbot, bereich, lager)
    assert all(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    _bestaetigen(qtbot, bereich, lager)
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())


def test_rat_passt_zur_ausgeschalteten_web_version(qtbot, abweichend, bereich, lager):
    assert "wähle „Starten“" not in _alle_stellen(qtbot, abweichend, bereich)["ansicht"]
    bereich.steuerung.handeln("Stopp", lambda v: v.stoppen())
    fertig(qtbot, bereich)
    for wo, text in _alle_stellen(qtbot, abweichend, bereich).items():
        if _unklar({wo: text})[wo]:
            assert "(wähle „Starten“, dann stoppen)" in text, (wo, text)
    assert "wähle „Starten“" in dc.sicherung_hinweis()


def test_rat_bei_geschlossener_datei(qtbot, abweichend, bereich, lager):
    """Ohne die Datei lässt sich in der Stoppfrage nichts vergleichen: zuerst öffnen, und ist die Web-Version aus, auch starten."""
    dc.termin_setzen(None)
    try:
        assert "(öffne diesen Termin, dann stoppen)" in dc.sicherung_hinweis()
    finally:
        dc.termin_setzen(abweichend.datei, abweichend.ansicht)
    bereich.steuerung.handeln("Stopp", lambda v: v.stoppen())
    fertig(qtbot, bereich)
    dc.termin_setzen(None)
    try:
        assert "(öffne diesen Termin und wähle „Starten“, dann stoppen)" in dc.sicherung_hinweis()
    finally:
        dc.termin_setzen(abweichend.datei, abweichend.ansicht)


# --- Nacharbeit 21: Nach fehlerfreiem Holen „unklar“ statt „noch nicht geholt“, wenn nur Unterschiede übrig bleiben -----------------

def _nicht_geholt(stellen: dict[str, str]) -> bool:
    return all("noch nicht geholt" in t.lower() for t in stellen.values()) and not any(_unklar(stellen).values())


def _nur_unklar(stellen: dict[str, str]) -> bool:
    return all(_unklar(stellen).values()) and not any("noch nicht geholt" in t.lower() or _beruhigt(t) for t in stellen.values())


def _bericht_text(monkeypatch) -> list[str]:
    texte, zeigen = [], desktop_web.bericht_text

    def merken(*a, **k):
        texte.append("\n".join(map(str, zeigen(*a, **k))))
        return zeigen(*a, **k)

    monkeypatch.setattr(desktop_web, "bericht_text", merken)
    return texte


@pytest.fixture
def heute(web, monkeypatch):
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    dc.terminliste_setzen([dc_info(web)])
    return web


def test_eintragung_nach_einem_unterschied(qtbot, abweichend, bereich, lager):
    """Alpha steht in der Datei anders. Danach trägt ein Richter bei Beta ein: Das Holen bringt es, übrig bleibt nur Alpha."""
    web = abweichend
    for beta in ((25, 15), (26, 15)):
        web.eintragen("termin_1", "Beta", *beta)
        assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))
        _hole(qtbot, web, "knopf")
        assert _werte(web.conn, "Beta") == beta
        stellen = _alle_stellen(qtbot, web, bereich)
        assert _nur_unklar(stellen), stellen
        _bestaetigen(qtbot, bereich, lager)
        stellen = _alle_stellen(qtbot, web, bereich)
        assert not any(_unklar(stellen).values()) and not any("noch nicht geholt" in t.lower() for t in stellen.values()), stellen
        assert not any(x in t for x in ("Alles ist geholt", "alles ist geholt", cw.KURZ_FERTIG) for t in stellen.values()), stellen
    titel, text, *_rest = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and "10/10" in text and "30/20" in text


@pytest.mark.parametrize("neustart", [False, True], ids=["", "neustart"])
def test_nie_zugeordneter_eintrag(qtbot, heute, bereich, lager, monkeypatch, neustart):
    """Der Teilnehmer war schon gelöscht, als der Richter eintrug. Der Bericht nennt ihn mit Punkten, dann fragt das Stoppen, und das Löschen immer."""
    web, berichte_ = heute, _bericht_text(monkeypatch)
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    web.eintragen("termin_1", "Beta", 25, 15)
    web.eintragen("termin_1", "Alpha", 30, 20)
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))
    for _runde in range(2):
        berichte_.clear()
        _hole(qtbot, web, "knopf")
        assert "Beta, Max" in berichte_[-1] and "25/15" in berichte_[-1], berichte_
        if neustart:  # Noch ist keine Datei nachgesehen: Auch dann beruhigt nichts
            s = dc.steuerung()
            s.belege.clear(), s.bestaetigt.clear(), s.beleg_stand.clear()
            monkeypatch.setattr(dc, "_belege_anstossen", lambda _stand: None)
            dc.termin_setzen(None)
            assert "Unklar, ob al" in dc.sicherung_hinweis() and "Unklar, ob al" in _sagen()
            dc.termin_setzen(web.datei, web.ansicht)
        stellen = _alle_stellen(qtbot, web, bereich)
        assert _nur_unklar(stellen), stellen
    assert BETA_FEHLT in _frage(qtbot, bereich, lager)[1]  # abgebrochen: noch nichts bestätigt
    assert _nur_unklar(_alle_stellen(qtbot, web, bereich))
    assert BETA_FEHLT in _bestaetigen(qtbot, bereich, lager)
    dc._belege_auffrischen([dc._gesehen()])
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    titel, text, *_rest = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and BETA_FEHLT in text
    web.eintragen("termin_1", "Beta", 26, 15)
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))


@pytest.mark.parametrize("fall", ["abgebrochen", "fehler", "widerspruch", "waehrenddessen", "nicht vergleichbar", "nicht genannt", "gewechselt"])
def test_unfertiges_holen_bleibt_nicht_geholt(qtbot, abweichend, bereich, lager, meldungen, monkeypatch, fall):
    web, erwartet = abweichend, desktop_web.importiere_web_staende
    web.eintragen("termin_1", "Beta", 25, 15)

    def einarbeiten(*a, **k):
        bericht = erwartet(*a, **k)
        if fall == "fehler":
            bericht.fehler.append("Beta, Max")
        elif fall == "widerspruch":
            bericht.widersprueche.append("Beta, Max")
        elif fall == "waehrenddessen":
            web.eintragen("termin_1", "Beta", 26, 15)
        elif fall == "gewechselt":
            for s in staende:
                s.gewechselt = True
        return bericht

    staende, laden = [], desktop_web._staende_laden
    monkeypatch.setattr(desktop_web, "_staende_laden", lambda *a, **k: staende.extend(neu := laden(*a, **k)) or neu)
    monkeypatch.setattr(desktop_web, "importiere_web_staende", einarbeiten)
    if fall == "abgebrochen":
        monkeypatch.setattr(desktop_web, "_soll", lambda *_a, **_k: False)
    elif fall == "nicht vergleichbar":
        monkeypatch.setattr(desktop_web, "nur_noch_unterschiede", lambda *_a: (_ for _ in ()).throw(ValueError("unlesbar")))
    elif fall == "nicht genannt":
        delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
        monkeypatch.setattr("db_sync._ohne_gegenstueck", lambda *_a: None)
    _hole(qtbot, web, "knopf")
    stellen = _alle_stellen(qtbot, web, bereich)
    assert _nicht_geholt(stellen), stellen
    assert "Noch nicht geholt" in _bestaetigen(qtbot, bereich, lager)  # daraus wird trotzdem nie „geholt“
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))


def test_zweiter_web_termin_ohne_neues(qtbot, heute, bereich, lager, monkeypatch):
    """Im zweiten steht nur etwas zu einem gelöschten Teilnehmer; der gewählte ist in Ordnung. Beide zählen für sich."""
    web, texte = heute, _bericht_text(monkeypatch)
    _zweiter(qtbot, web, bereich, lager, NEU)
    web.eintragen("termin_1", "Beta", 25, 15)
    web.wahlen.antworten = ["mit"]
    _hole(qtbot, web, "knopf")
    assert _werte(web.conn, "Beta") == (25, 15)
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    web.verlauf.append("termin_1")  # eingetragen und zurückgenommen: andere Prüfsumme, dieselben Werte
    web.eintragen("termin_2", "Alpha", 30, 20)
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))
    _hole(qtbot, web, "knopf")
    assert "Beta, Max" in texte[-1] and "25/15" in texte[-1], texte[-1]
    kennung, termine = dc._gesehen()
    assert [dc._beleg_hier(kennung, t.schema) == t.pruefsumme for t in termine] == [False, True]
    stellen = _alle_stellen(qtbot, web, bereich)
    assert _nur_unklar(stellen), stellen
    assert BETA_FEHLT in _bestaetigen(qtbot, bereich, lager)
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    web.eintragen("termin_2", "Alpha", 31, 20)
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))


def test_umgemeldet_als_erster_unterschied(qtbot, heute, bereich, lager):
    """Mit dem Holen dazwischen: Es ordnet den Start nicht mehr zu, die Punkte stehen aber noch in der Datei."""
    web, conn = heute, heute.conn
    web.eintragen("termin_1", "Beta", 25, 15)
    _hole(qtbot, web, "knopf")
    conn.execute("UPDATE teilnehmer SET disziplin = 'Flächensuche' WHERE id = ?", (_id(conn, "Beta"),))
    conn.commit()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    stellen = _alle_stellen(qtbot, web, bereich)
    assert _nur_unklar(stellen), stellen
    assert _WEG["umgemeldet"][1] in _bestaetigen(qtbot, bereich, lager)
    assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
    conn.execute("UPDATE teilnehmer SET disziplin = 'Trümmerfeld' WHERE nachname = 'Beta'")
    conn.commit()
    assert _nur_unklar(_alle_stellen(qtbot, web, bereich))


def test_datei_zurueckgespielt_nach_dem_bestaetigen(qtbot, heute, bereich, lager, tmp_path):
    """Die ältere Datei kennt weder das Holen noch die Bestätigung."""
    web = heute
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    web.eintragen("termin_1", "Beta", 25, 15)
    web.eintragen("termin_1", "Alpha", 30, 20)
    with closing(sqlite3.connect(tmp_path / "vorher.sqlite")) as vorher:
        web.conn.backup(vorher)
        _hole(qtbot, web, "knopf")
        _bestaetigen(qtbot, bereich, lager)
        assert not any(_unklar(_alle_stellen(qtbot, web, bereich)).values())
        vorher.backup(web.conn)
    stellen = _alle_stellen(qtbot, web, bereich)
    assert _nur_unklar(stellen), stellen
    text = _frage(qtbot, bereich, lager)[1]
    assert BETA_FEHLT in text and "im Web 30/20, hier nichts" in text


def test_nur_beim_veroeffentlichen_angesehen_ist_nicht_geholt(qtbot, abweichend, bereich, lager):
    web = abweichend
    web.eintragen("termin_1", "Beta", 25, 15)
    web.wahlen.antworten = ["abbrechen"]
    desktop_web.termin_veroeffentlichen(web.ansicht)
    fertig(qtbot, bereich)
    assert _nicht_geholt(_alle_stellen(qtbot, web, bereich))
    web.wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(web.ansicht)
    fertig(qtbot, bereich)
    assert list(web.termine) == ["termin_1", "termin_2"] and _nicht_geholt(_alle_stellen(qtbot, web, bereich))


def test_der_takt_liest_nur_nach_einer_aenderung(qtbot, abweichend, bereich, lager, monkeypatch):
    """Bei einem großen Termin darf das Vergleichen nicht jede Sekunde laufen."""
    _frage(qtbot, bereich, lager, stoppen="stoppen")
    bereich._takt_abgelaufen()
    gelesen = []
    for modul, name in ((dc, "_start_werte"), (dc, "_zahlen_lesen"), (dc.web_beleg, "belege_lesen_streng"), (dc, "_belege_nachlesen")):
        monkeypatch.setattr(modul, name, lambda *a, _echt=getattr(modul, name), _name=name: (gelesen.append(_name), _echt(*a))[1])
    for _takt in range(5):
        bereich._takt_abgelaufen()
        dc.umfeld(abweichend.conn, abweichend.datei)
        dc.ueberblick_hinweise(TAG)
        dc.terminliste_setzen([dc_info(abweichend)])
    assert gelesen == []
    eintragen_ergebnis(abweichend.conn, _id(abweichend.conn, "Beta"), T, 9, 9)
    for _takt in range(5):
        bereich._takt_abgelaufen()
    assert gelesen.count("_start_werte") == 1 and gelesen.count("_zahlen_lesen") == 1, gelesen


def test_alles_eingetragen_und_abweichung_bestaetigt_heisst_nicht_alles_geholt(qtbot, abweichend, bereich, lager):
    eintragen_ergebnis(abweichend.conn, _id(abweichend.conn, "Beta"), T, 11, 12)
    _frage(qtbot, bereich, lager, stoppen="stoppen")
    stellen = _alle_stellen(qtbot, abweichend, bereich)
    for wo, text in stellen.items():
        assert not any(x in text for x in ("Alles ist geholt", "alles ist geholt", cw.KURZ_FERTIG)) and not _unklar(stellen)[wo], (wo, text)


@pytest.mark.parametrize("grund", ["fehlt", "unlesbar"])
def test_unklar_ohne_datei_raet_nicht_zum_vergleichen(qtbot, web, bereich, lager, monkeypatch, grund):
    """Zweiter Grund: Die Datei, in die geholt wurde, ist weg oder nicht lesbar. Vergleichen geht dann nicht."""
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    monkeypatch.setattr(dc, "_belege_aus", lambda _pfad: dc.web_beleg.FEHLT if grund == "fehlt" else dc.web_beleg.UNLESBAR)
    dc.termin_setzen(None)
    dc._belege_auffrischen([dc._gesehen()])
    text = _sagen()
    assert "Unklar, ob al" in text and "noch einmal holen" in text and "Ergebnisse eintragen" not in text, text
    assert ("nicht mehr da" if grund == "fehlt" else "nicht lesen") in text


def test_sicher_offenes_und_unklares_stehen_getrennt(qtbot, web, bereich, lager, aus_kopie, monkeypatch):
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    _zweiter(qtbot, web, bereich, lager)
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen("termin_2", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    aus_kopie.zurueck()
    _hole(qtbot, web, "knopf")
    web.eintragen("termin_1", "Beta", 5, 5)
    text = _alle_stellen(qtbot, web, bereich)
    sicher, unklar = "Musterverein, Musterstadt, 08.05.2026", "Musterverein, Musterstadt, 08.05.2027"
    for wo in ("ansicht", "ueberblick", "sicherung"):
        assert "noch nicht geholt" in text[wo].lower() and "Unklar, ob al" in text[wo], (wo, text[wo])
        vorn, hinten = text[wo].split("Unklar, ob al", 1)
        assert sicher in vorn and unklar not in vorn and unklar in hinten, (wo, text[wo])


# --- H3: derselbe Start in zwei Web-Terminen --------------------------------------------------------

@pytest.mark.parametrize("gleich", [True, False])
def test_zeilen_aus_zwei_web_terminen(qtbot, web, bereich, lager, gleich):
    _zweiter(qtbot, web, bereich, lager, NEU)
    web.eintragen("termin_1", "Alpha", 30, 20)
    web.eintragen("termin_2", "Alpha", 30, 20 if gleich else 21)
    titel, text, _knoepfe, _vorgabe = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    zeilen = [z for z in text.split("\n") if z.startswith("- ") and "Alpha" in z]
    assert titel == ZWEITE and len(zeilen) == (1 if gleich else 2), text
    assert ["Veröffentlichung" in z for z in zeilen] == ([False] if gleich else [True, True])
    if not gleich:
        assert "1. Veröffentlichung" in zeilen[0] and "2. Veröffentlichung" in zeilen[1]


# --- H5 und H6: Auffrischen während der Bedienung ---------------------------------------------------

@pytest.fixture
def klein(qtbot, web, bereich, monkeypatch):
    monkeypatch.setattr(dc, "_heute", lambda: TAG)
    bereich.ansicht.resize(700, 380)
    bereich.ansicht.activateWindow()
    bereich._takt_abgelaufen()
    QApplication.processEvents()
    return web


def _aufgabe_wechseln(bereich, monkeypatch) -> None:
    echt = cw.gesamtstand
    monkeypatch.setattr(cw, "gesamtstand", lambda *a: dc.replace(echt(*a), knopf="Stoppen…", aktion="stoppen"))


def test_tastendruck_loest_nichts_anderes_aus(qtbot, klein, bereich, monkeypatch):
    getan = []
    monkeypatch.setattr(bereich, "_tun", getan.append)
    bereich.haupt_btn.setFocus()
    aktion = bereich._stand_oben.aktion
    assert aktion != "stoppen" and bereich.haupt_btn.hasFocus()
    QTest.keyPress(bereich.haupt_btn, Qt.Key_Space)
    assert bereich.haupt_btn.isDown()
    _aufgabe_wechseln(bereich, monkeypatch)
    bereich.zeigen()
    QApplication.processEvents()
    fokus = bereich.window().focusWidget()
    assert not bereich.haupt_btn.isDown() and not isinstance(fokus, QPushButton)
    QTest.keyRelease(bereich.haupt_btn, Qt.Key_Space)
    QTest.keyClick(fokus, Qt.Key_Space)
    QTest.keyClick(fokus, Qt.Key_Return)
    assert getan == []


def test_gleiche_aufgabe_behaelt_den_tastendruck(qtbot, klein, bereich, monkeypatch):
    getan = []
    monkeypatch.setattr(bereich, "_tun", getan.append)
    bereich.haupt_btn.setFocus()
    QTest.keyPress(bereich.haupt_btn, Qt.Key_Space)
    bereich.zeigen()
    assert bereich.haupt_btn.hasFocus()
    QTest.keyRelease(bereich.haupt_btn, Qt.Key_Space)
    assert getan == [bereich._stand_oben.aktion]


def test_auffrischen_laesst_rollstelle_und_fokus(qtbot, klein, bereich):
    """Nach einer Änderung im Termin: Der Ausschnitt springt nicht, und die Tastatur landet nie auf einem anderen Knopf."""
    ansicht = bereich.ansicht
    leiste = ansicht.rollbereich.verticalScrollBar()

    def knoepfe():
        return [k for k in bereich.findChildren(QPushButton) if k.isVisible() and k.isEnabled() and k.focusPolicy() != Qt.NoFocus]

    assert leiste.maximum() > 50 and len(knoepfe()) > 2
    for i in range(len(knoepfe())):
        knopf = knoepfe()[i]
        name = knopf.accessibleName() or knopf.text()
        knopf.setFocus()
        leiste.setValue(leiste.maximum() // 2)
        QApplication.processEvents()
        stelle = leiste.value()
        _teilnehmer_anlegen(klein.conn, nachname=f"X{i}", startnummer=None if i % 2 else 50 + i, disziplin=T)
        bereich._takt_abgelaufen()
        QApplication.processEvents()
        assert leiste.value() == min(stelle, leiste.maximum()), name
        fokus = ansicht.window().focusWidget()
        assert not isinstance(fokus, QPushButton) or (fokus.accessibleName() or fokus.text()) == name
