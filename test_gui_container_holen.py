"""Web-Version auf diesem Rechner: vom Stoppen, Löschen und Beenden über das echte Holen bis zur nächsten Frage. Web-Server und Podman sind
Attrappen über denselben Daten."""

# ruff: noqa: F811 - die Fixtures aus den anderen Testdateien heißen wie die Argumente der Tests

from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import time
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")

import desktop_container as dc
import desktop_web
from container_attrappe import psql_vollstaendig
from db import eintragen_ergebnis, init_db, list_teilnehmer, set_veranstaltung, termin_kennung
from db_termine import TerminInfo
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _teilnehmer_anlegen
from test_gui_container import ZWEITE, bereich, fenster, fertig, lager, schliessen, vorbereitet  # noqa: F401 - die Fixtures
from test_gui_web import _veranstaltung, _WebServer, _werte, berichte, meldungen, wahlen  # noqa: F401

SCHON = "Gerade eben hast du geholt"
ALT, NEU = "2026-05-08", "2027-05-08"


class _Server(_WebServer):
    """Mit derselben Kennung im Web-Server und in der Datenbank."""
    unlesbar = False  # die Datenbank im Container lässt sich nicht lesen

    def __init__(self):
        super().__init__()
        self.verlauf = []

    def eintragen(self, schema, *a, **k):
        super().eintragen(schema, *a, **k)
        self.verlauf.append(schema)  # wie web_aenderungen: Auch eine zurückgenommene Eintragung ändert die Prüfsumme

    @staticmethod
    def _erstellt(schema):
        return datetime.datetime(2026, 5, 1, 9, int(schema[-1]), 0, 123456, tzinfo=datetime.timezone.utc)

    def kennung(self, schema):
        return termin_kennung(SimpleNamespace(schema_name=schema, erstellt_am=self._erstellt(schema)))

    def psql(self, eingabe):
        def zeilen(liste):
            return "".join(json.dumps(z) + "\n" for z in liste)

        if "'nachname'" in bytes(eingabe).decode("utf-8"):
            return psql_vollstaendig(zeilen({"schema": schema, "nummer": t["startnummer"], "nachname": t["nachname"], "vorname": t["vorname"],
                           "ergebnis": {k: v for k, v in t["ergebnis"].items() if v is not None and k != "teilnehmer_id"}}
                          for schema, (_meta, liste) in self.termine.items() for t in liste), zeilen({"schema": schema} for schema in self.termine))
        if self.unlesbar:
            return "unlesbar"
        return psql_vollstaendig("77\n" + zeilen({
            "schema": schema, "erstellt": self._erstellt(schema).strftime("%Y-%m-%dT%H:%M:%S.%f"), "verein": m["verein"], "ort": m["ort"],
            "datum": m["datum"], "summe": hashlib.sha256(f"{liste}{self.verlauf.count(schema)}".encode()).hexdigest(),
            "web": sum(eintrag[0] == schema for eintrag in self.von_richtern)} for schema, (m, liste) in self.termine.items()))


@pytest.fixture
def web(qtbot, lager, bereich, meldungen, wahlen, berichte, termin, monkeypatch):
    """Der geöffnete Termin steht zweimal im Web: termin_1 und, zusätzlich veröffentlicht, termin_2. Nur den zweiten merkt sich das Programm."""
    conn, pfad = termin
    _veranstaltung(conn)
    for nummer, name in enumerate(("Alpha", "Beta"), 1):
        _teilnehmer_anlegen(conn, nachname=name, startnummer=nummer, disziplin="Trümmerfeld")
    vorbereitet(qtbot, bereich, lager)
    server = _Server()
    server.datei = pfad
    monkeypatch.setattr(desktop_web.web_sync, "WebClient", server.client)
    monkeypatch.setattr(desktop_web.time, "sleep", lambda _s: None)
    lager.podman.exec_antwort["psql"] = server.psql
    server.wahlen, server.conn, server.ansicht = wahlen, conn, bereich.ansicht
    desktop_web.termin_veroeffentlichen(bereich.ansicht)
    fertig(qtbot, bereich)
    lager.fragen.clear()
    return server


def _zweiter(qtbot, web, bereich, lager, altes_datum=ALT):
    """`altes_datum`: das des ersten Termins; danach wurde es in der Datei berichtigt."""
    web.termine["termin_1"][0]["datum"] = altes_datum
    web.wahlen.antworten = ["zusaetzlich"]
    desktop_web.termin_veroeffentlichen(web.ansicht)
    fertig(qtbot, bereich)
    assert list(web.termine) == ["termin_1", "termin_2"]
    lager.fragen.clear()


def _frage(qtbot, bereich, lager, weg="stoppen", **antworten):
    """(Titel, Text, Knöpfe, Vorgabe) der letzten Frage nach „Stoppen“ oder „Löschen“; `antworten` nur für diesen Klick."""
    lager.fragen.clear()
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    alle = lager.antworten
    lager.antworten = {"Web-Version stoppen": antworten.get("stoppen", "abbrechen")}
    if "loeschen" in antworten:
        bisher = dc._wahl
        dc._wahl = lambda p, titel, *a, **k: (lager.wahl(p, titel, *a, **k), "abbrechen" if titel == ZWEITE else antworten["loeschen"])[1]
    try:
        {"stoppen": bereich.stoppen_btn, "loeschen": bereich.entfernen_btn}[weg].click()
        fertig(qtbot, bereich)
    finally:
        if "loeschen" in antworten:
            dc._wahl = bisher
        lager.antworten = alle
    return lager.fragen[-1] if lager.fragen else ("", "", [], "")


def _hole(qtbot, web, weg) -> None:
    if weg == "knopf":  # in der Ansicht; ihn drückt auch, was aus Überblick und Startfenster kommt
        web.ansicht.container._tun("holen")
        fertig(qtbot, web.ansicht.container)
    else:  # aus der Frage vor dem Stoppen, Löschen oder Beenden
        dc._holen_von(desktop_web.einstellungen_lesen().adresse, web.ansicht, web.ansicht, "gestoppt")


@pytest.mark.parametrize("weg", ["stoppen", "loeschen"])
@pytest.mark.parametrize("holweg", ["knopf", "frage"])
@pytest.mark.parametrize("fall", ["ohne", "unlesbar", "drei_runden", "fehler", "abgebrochen"])
def test_nur_das_letzte_holen_zaehlt(qtbot, web, bereich, lager, monkeypatch, fall, holweg, weg):
    """Erst gelingt ein Holen, das nächste bleibt unfertig: „Gerade eben hast du geholt“ gilt dann nicht mehr."""
    _zweiter(qtbot, web, bereich, lager)
    web.eintragen("termin_2", "Alpha", 30, 20)
    _hole(qtbot, web, "frage")
    web.unlesbar = True
    frage = _frage(qtbot, bereich, lager, weg)
    assert _werte(web.conn, "Alpha") == (30, 20) and SCHON in frage[1] and "holen" not in frage[2]
    web.unlesbar = False
    web.eintragen("termin_1", "Beta", 11, 12)
    web.eintragen("termin_2", "Alpha", 40, 20)
    web.wahlen.antworten = {"ohne": ["ohne"], "unlesbar": [], "abgebrochen": ["abbrechen"]}.get(fall, ["mit"])
    if fall == "unlesbar":
        web.termine["termin_1"][0]["lesbar"] = False
    elif fall == "fehler":
        einarbeiten = desktop_web.importiere_web_staende

        def mit_fehler(*a, **k):
            bericht = einarbeiten(*a, **k)
            bericht.fehler.append("Beta, Ina")
            return bericht

        monkeypatch.setattr(desktop_web, "importiere_web_staende", mit_fehler)
    elif fall == "drei_runden":
        sichern, runden = desktop_web.auto_sicherung_erstellen, []

        def und_aendern(*a, **k):
            kopie = sichern(*a, **k)
            runden.append(1)
            with closing(sqlite3.connect(web.datei)) as anderes_fenster:
                anderes_fenster.row_factory = sqlite3.Row
                beta = next(t["id"] for t in list_teilnehmer(anderes_fenster) if t["nachname"] == "Beta")
                eintragen_ergebnis(anderes_fenster, beta, "Trümmerfeld", len(runden), 1)
            return kopie

        monkeypatch.setattr(desktop_web, "auto_sicherung_erstellen", und_aendern)
    _hole(qtbot, web, holweg)
    if fall == "drei_runden":
        assert len(runden) == desktop_web._HOL_VERSUCHE
    web.unlesbar = True
    _titel, text, knoepfe, _vorgabe = _frage(qtbot, bereich, lager, weg)
    assert SCHON not in text and "holen" in knoepfe


@pytest.mark.parametrize("weg", ["stoppen", "loeschen"])
def test_beschaedigte_zuordnung_fragt_vor_dem_stoppen_und_loeschen(qtbot, web, bereich, lager, weg):
    """Alles ist geholt und belegt. Dann wird nur die Tabelle der veröffentlichten Starts beschädigt: Das Programm verlässt sich nicht mehr
    auf die Datei und sagt es."""
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    dc._belege_auffrischen([dc._gesehen()])
    assert dc.offene_titel() == [] and dc._ergebnis_hinweis(dc._gesehen()) == ""
    seite = web.conn.execute("SELECT rootpage FROM sqlite_master WHERE name = 'veroeffentlichte_starter'").fetchone()[0]
    groesse = web.conn.execute("PRAGMA page_size").fetchone()[0]
    with open(web.datei, "r+b") as datei:
        datei.seek((seite - 1) * groesse)
        datei.write(b"\xff" * groesse)
    text = _frage(qtbot, bereich, lager, weg)[1]
    assert "ist unklar bei" in text and "lässt sich gerade nicht lesen" in text and dc.offene_titel()


@pytest.mark.parametrize("altes_datum", [NEU, ALT], ids=["gleiches_datum", "anderes_datum"])
def test_jede_veroeffentlichung_der_datei_ist_ihre_eigene(qtbot, web, bereich, lager, altes_datum):
    """Eintragungen im früheren Web-Termin: Jede Stelle bietet das Holen in die geöffnete Datei an, und danach ist wirklich alles da."""
    _zweiter(qtbot, web, bereich, lager, altes_datum)
    dc.terminliste_setzen([TerminInfo(web.datei, "termin.sqlite", "Musterverein", None, "Musterstadt", NEU, 2, True)])
    web.eintragen("termin_1", "Beta", 11, 12)
    titel = dc.termin_titel("Musterverein", "Musterstadt", altes_datum)

    _titel, text, knoepfe, vorgabe = _frage(qtbot, bereich, lager)
    assert knoepfe == ["stoppen", "holen"] and vorgabe == "holen" and titel in text and "Anderer Termin" not in text
    assert dc.offene_termine() == ((titel,), ())
    hinweis = dc.ueberblick_hinweise(dc.pruefungsdatum(web.conn))[0]
    assert (hinweis.knopf, hinweis.auswahl) == ("Holen…", "holen") and titel in hinweis.text

    web.wahlen.antworten = [] if altes_datum == NEU else ["mit"]
    _frage(qtbot, bereich, lager, stoppen="holen")
    assert _werte(web.conn, "Beta") == (11, 12) and not web.wahlen.antworten
    assert dc.offene_termine() == ((), ()) and "holen" not in _frage(qtbot, bereich, lager)[2]


@pytest.mark.parametrize("altes_datum", [NEU, ALT], ids=["gleiches_datum", "anderes_datum"])
def test_loeschen_beenden_und_startfenster_kennen_den_frueheren(qtbot, web, bereich, lager, fenster, altes_datum):
    _zweiter(qtbot, web, bereich, lager, altes_datum)
    dc.terminliste_setzen([TerminInfo(web.datei, "termin.sqlite", "Musterverein", None, "Musterstadt", NEU, 2, True)])
    web.eintragen("termin_1", "Beta", 11, 12)
    titel, text, _knoepfe, vorgabe = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and "Beta" in text and vorgabe == "abbrechen" and lager.podman.volumes
    # Steht derselbe Wert schon in der Datei, nennt die Rückfrage ihn nicht als fehlend.
    beta = next(t["id"] for t in list_teilnehmer(web.conn) if t["nachname"] == "Beta")
    eintragen_ergebnis(web.conn, beta, "Trümmerfeld", 11, 12)
    titel, text, _knoepfe, _vorgabe = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and "hat auch deine geöffnete Termin-Datei" in text

    lager.fragen.clear()
    assert not schliessen(fenster)
    assert "holen" in lager.fragen[-1][2] and "oeffnen" not in lager.fragen[-1][2]

    dc.termin_setzen(None)
    kasten = dc.start_kasten()
    assert (kasten.knopf, kasten.auswahl) == ("Termin öffnen und holen…", "holen") and dc.datei_zum_titel(
        dc.offene_titel()[0]) == web.datei


def test_frueherer_termin_ohne_neues_gilt_als_geholt(qtbot, web, bereich, lager):
    """Eingetragen und wieder zurückgenommen: Zu holen ist dort nichts. Das weiß das Programm nach einem Holen und bietet es nicht endlos an."""
    _zweiter(qtbot, web, bereich, lager)
    web.eintragen("termin_1", "Beta", 11, 12)
    web.eintragen("termin_1", "Beta", None, None)
    assert "holen" in _frage(qtbot, bereich, lager)[2]
    _hole(qtbot, web, "frage")
    bereich.steuerung.pruefen()  # nicht über „Stoppen“: Das stoppte jetzt ohne Frage
    fertig(qtbot, bereich)
    assert not web.wahlen.antworten and not dc.offene_titel()
    web.eintragen("termin_1", "Beta", 13, 14)
    assert "holen" in _frage(qtbot, bereich, lager)[2]


# --- Geholt gilt nur, was auch in der Datei steht (Marco 27.12.2026) --------------------------------

T = "Trümmerfeld"
BEIDE = "Nr. 1 Alpha, Max – Trümmerfeld: im Web 30/20, hier 10/10"


def _id(conn, name):
    return next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == name)


@pytest.fixture
def aus_kopie(web, tmp_path):
    """Setzt Alpha über die Funktion des Programms auf den Wert einer älteren Kopie zurück."""
    kopie = sqlite3.connect(tmp_path / "kopie.sqlite")
    kopie.row_factory = sqlite3.Row

    def merken():
        web.conn.backup(kopie)

    def zurueck():
        from db import ergebnis_werte_wiederherstellen
        assert ergebnis_werte_wiederherstellen(web.conn, kopie, [(_id(web.conn, "Alpha"), T)]) == 1

    yield SimpleNamespace(merken=merken, zurueck=zurueck)
    kopie.close()


def _offen(qtbot, bereich) -> list[str]:
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    return dc.offene_titel()


def _alle_fragen(qtbot, bereich, lager) -> dict:
    """Text der Frage vor dem Stoppen, Entfernen und Schließen."""
    texte = {weg: _frage(qtbot, bereich, lager, weg)[1] for weg in ("stoppen", "loeschen")}
    lager.fragen.clear()
    lager.antworten["Die Web-Version läuft noch"] = "abbrechen"
    assert not dc.beenden_klaeren(bereich.ansicht, lambda: bereich.ansicht)  # aus dem Schließen des Hauptfensters
    return {**texte, "schliessen": lager.fragen[-1][1]}


@pytest.mark.parametrize("schema", ["termin_1", "termin_2"])
def test_alter_wert_aus_einer_kopie_gilt_nie_als_geholt(qtbot, web, bereich, lager, berichte, aus_kopie, schema):
    """Prüfung 11, F1: Ein Richterwert ist geholt, dann kommt der alte aus einer Kopie zurück. Auch nach noch einem Holen fragt das Programm vor
    dem Stoppen, Entfernen und Schließen und nennt beide Werte; der Bericht auch."""
    _zweiter(qtbot, web, bereich, lager)
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen(schema, "Alpha", 30, 20)
    web.wahlen.antworten = ["mit"] if schema == "termin_1" else []
    _hole(qtbot, web, "knopf")
    assert _werte(web.conn, "Alpha") == (30, 20) and not _offen(qtbot, bereich)
    aus_kopie.zurueck()
    for _runde in range(2):  # Holen ändert daran nichts, und das Programm fragt trotzdem wieder
        web.wahlen.antworten = []
        berichte.clear()
        _hole(qtbot, web, "knopf")
        assert _werte(web.conn, "Alpha") == (10, 10)
        bericht = "\n".join(f"{b.kopf.text()}\n{b.text_feld.toPlainText()}" for b in berichte)
        assert "30/20" in bericht and "10/10" in bericht
        assert "Im Web steht nichts Neues" not in bericht and "im Web nichts" not in bericht
        assert ("dort steht nichts Neues" in bericht) == (schema == "termin_2")  # über den anderen Termin, der wirklich leer ist
        for weg, text in _alle_fragen(qtbot, bereich, lager).items():
            assert BEIDE in text and SCHON not in text, (weg, text)
    # Erst wenn der Wert aus dem Web auch in der Datei steht, ist Ruhe.
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 30, 20)
    _hole(qtbot, web, "knopf")
    assert not _offen(qtbot, bereich) and _frage(qtbot, bereich, lager)[0] == ""


def test_samt_daten_loeschen_nennt_beide_werte(qtbot, web, bereich, lager, aus_kopie):
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    aus_kopie.zurueck()
    _hole(qtbot, web, "knopf")
    titel, text, _knoepfe, _vorgabe = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and "Trümmerfeld: im Web 30/20, hier 10/10" in text


@pytest.mark.parametrize("lesbar", [True, False])
def test_gerade_geholt_verfaellt_mit_einem_alten_wert(qtbot, web, bereich, lager, aus_kopie, lesbar):
    """Prüfung 11, F2: Danach fehlt der geholte Wert in der Datei; der Knopf zum Holen ist wieder da."""
    aus_kopie.merken()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "frage")
    web.unlesbar = True
    assert SCHON in _frage(qtbot, bereich, lager)[1]
    aus_kopie.zurueck()
    web.unlesbar = not lesbar
    for weg in ("stoppen", "loeschen"):
        _titel, text, knoepfe, _vorgabe = _frage(qtbot, bereich, lager, weg)
        assert SCHON not in text and "holen" in knoepfe, weg
    assert SCHON not in _alle_fragen(qtbot, bereich, lager)["schliessen"] and "holen" in lager.fragen[-1][2]


def test_gerade_geholt_gilt_nicht_nach_einer_auswahl(qtbot, web, bereich, lager, monkeypatch):
    """Prüfung 11, F2: Zwei Web-Termine heißen gleich, einer ist gewählt. Was im anderen steht, weiß das Programm nicht."""
    _zweiter(qtbot, web, bereich, lager, NEU)
    for tabelle in ("web_basis", "web_eigen"):
        web.conn.execute(f"DELETE FROM {tabelle} WHERE termin = ?", (web.kennung("termin_1"),))
    web.conn.commit()
    web.eintragen("termin_1", "Beta", 11, 12)
    monkeypatch.setattr(desktop_web, "_termin_waehlen", lambda _tab, termine, *_a, **_k: next(
        t for t in termine if t["schema_name"] == "termin_2"))
    _hole(qtbot, web, "frage")
    web.unlesbar = True
    for weg in ("stoppen", "loeschen"):
        _titel, text, knoepfe, _vorgabe = _frage(qtbot, bereich, lager, weg)
        assert SCHON not in text and "holen" in knoepfe, weg
    assert SCHON not in _alle_fragen(qtbot, bereich, lager)["schliessen"] and "holen" in lager.fragen[-1][2]


@pytest.mark.parametrize("schema", ["termin_1", "termin_2"])
def test_geloeschter_teilnehmer_bleibt_offen(qtbot, web, bereich, lager, schema):
    """Prüfung 11, F3: Beim Holen bleibt das Ergebnis eines gelöschten Teilnehmers im Web liegen. Der Termin gilt nicht als geholt."""
    from db import delete_teilnehmer
    _zweiter(qtbot, web, bereich, lager)
    web.eintragen(schema, "Beta", 11, 12)
    web.wahlen.antworten = ["mit"] if schema == "termin_1" else []
    _hole(qtbot, web, "frage")
    assert not _offen(qtbot, bereich)
    delete_teilnehmer(web.conn, _id(web.conn, "Beta"))
    web.wahlen.antworten = ["ohne"] if schema == "termin_1" else []
    _hole(qtbot, web, "frage")
    assert _offen(qtbot, bereich)
    for weg, text in _alle_fragen(qtbot, bereich, lager).items():
        assert "geholt" in text and SCHON not in text and "fehlt vielleicht etwas aus dem Web" in text, (weg, text)


# --- Einen Unterschied nur einmal bestätigen (Marco 27.12.2026) ---------------------------------------

ANDERS = "Im Web steht etwas anderes als in deiner Datei"


@pytest.fixture
def verschieden(qtbot, web, bereich, lager, aus_kopie):
    """Alpha: im Web 30/20, in der Datei 10/10; geholt ist alles, was zu holen ist."""
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    aus_kopie.zurueck()
    _hole(qtbot, web, "knopf")
    lager.fragen.clear()
    return web


def _stoppen(qtbot, bereich, lager, antwort="stoppen") -> str:
    """Text der Frage, "" ohne Frage. Danach läuft die Web-Version wieder."""
    text = _frage(qtbot, bereich, lager, stoppen=antwort)[1]
    if bereich.steuerung.lage.zustand != "laeuft":
        bereich.steuerung.handeln("Start", lambda v: v.starten())
        fertig(qtbot, bereich)
    return text


def _schliessen(bereich, lager, antwort) -> tuple[str, bool]:
    lager.fragen.clear()
    lager.antworten["Die Web-Version läuft noch"] = antwort
    zu = dc.beenden_klaeren(bereich.ansicht, lambda: bereich.ansicht)
    return next(f[1] for f in lager.fragen if f[0] == "Die Web-Version läuft noch"), zu


def test_unterschied_wird_nur_einmal_bestaetigt(qtbot, verschieden, bereich, lager):
    assert BEIDE in _stoppen(qtbot, bereich, lager, "abbrechen")
    assert BEIDE in _stoppen(qtbot, bereich, lager)  # Abbrechen merkt nichts
    assert _stoppen(qtbot, bereich, lager) == ""
    text = _schliessen(bereich, lager, "abbrechen")[0]
    assert ANDERS not in text and dc._BESTAETIGT in text and dc._ALLES_GEHOLT not in text
    # Das Fenster zum Entfernen kann alles löschen und nennt es deshalb immer.
    titel, text, *_rest = _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")
    assert titel == ZWEITE and "Trümmerfeld: im Web 30/20, hier 10/10" in text
    assert BEIDE in lager.fragen[-2][1]


@pytest.mark.parametrize("was", ["web", "datei", "neuer", "web_geloescht", "neuer_fehlt", "geloescht", "beschaedigt", "eintrag_kaputt"])
def test_nach_einer_aenderung_fragt_das_programm_neu(qtbot, verschieden, bereich, lager, was):
    web = verschieden
    _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""
    erwartet = "geholt"
    if was == "web":
        web.eintragen("termin_1", "Alpha", 31, 20)
        erwartet = "im Web 31/20, hier 10/10"
    elif was == "datei":
        eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 11, 10)
        erwartet = "im Web 30/20, hier 11/10"
    elif was == "neuer":
        eintragen_ergebnis(web.conn, _id(web.conn, "Beta"), T, 5, 5)
        web.eintragen("termin_1", "Beta", 6, 6)
        erwartet = "im Web 6/6, hier 5/5"
    elif was == "web_geloescht":
        web.eintragen("termin_1", "Alpha", None, None)
    elif was == "neuer_fehlt":  # noch gar nicht in der Datei
        web.eintragen("termin_1", "Beta", 6, 6)
    elif was == "geloescht":
        from db import delete_teilnehmer
        delete_teilnehmer(web.conn, _id(web.conn, "Alpha"))
    else:
        web.conn.execute("UPDATE geholt_belege SET termin = 'x' WHERE datenbank = 'bestaetigt' AND termin LIKE '%\"\"%'"
                         if was == "eintrag_kaputt" else "UPDATE geholt_belege SET summe = 1 || summe WHERE datenbank = 'bestaetigt'")
        web.conn.commit()
        erwartet = BEIDE
    assert erwartet in _stoppen(qtbot, bereich, lager, "abbrechen")
    if was in ("web", "datei", "neuer"):
        text = _stoppen(qtbot, bereich, lager)
        assert was != "neuer" or BEIDE in text and text.index(erwartet) < text.index(BEIDE)  # Neues zuerst, Bestätigtes mit
        assert _stoppen(qtbot, bereich, lager) == ""


def test_bestaetigtes_gilt_weiter_wenn_anderes_geholt_ist(qtbot, verschieden, bereich, lager):
    """Die Richter tragen weiter ein, und das ist geholt: Zum selben Wertepaar fragt das Programm nicht noch einmal."""
    _stoppen(qtbot, bereich, lager)
    verschieden.eintragen("termin_1", "Beta", 6, 6)
    assert _stoppen(qtbot, bereich, lager, "abbrechen")
    _hole(qtbot, verschieden, "knopf")
    assert _werte(verschieden.conn, "Beta") == (6, 6)
    assert _stoppen(qtbot, bereich, lager) == ""


def test_im_web_geloeschtes_wird_genannt(qtbot, verschieden, bereich, lager):
    """Zusätzlich zum Bestätigten nimmt ein Richter Punkte zurück, die schon in der Datei stehen."""
    verschieden.eintragen("termin_1", "Beta", 6, 6)
    _hole(qtbot, verschieden, "knopf")
    _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""
    verschieden.eintragen("termin_1", "Beta", None, None)
    assert "Nr. 2 Beta, Max – Trümmerfeld: im Web nichts, hier 6/6" in _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""


def test_bestaetigen_beim_schliessen(qtbot, verschieden, bereich, lager):
    for antwort in ("abbrechen", "laufen"):  # damit ist nichts bestätigt
        assert BEIDE in _schliessen(bereich, lager, antwort)[0]
    text, zu = _schliessen(bereich, lager, "stoppen")
    assert BEIDE in text and zu
    bereich.steuerung.handeln("Start", lambda v: v.starten())
    fertig(qtbot, bereich)
    assert ANDERS not in _schliessen(bereich, lager, "abbrechen")[0]
    assert _stoppen(qtbot, bereich, lager) == ""


def test_entfernen_mit_daten_behalten_bestaetigt(qtbot, verschieden, bereich, lager):
    assert not dc.web_beleg.bestaetigt_lesen(verschieden.conn, "77")
    _frage(qtbot, bereich, lager, "loeschen", loeschen="container")
    assert set(dc.web_beleg.bestaetigt_lesen(verschieden.conn, "77")) == {"termin_1"}


def test_ersetzen_fragt_auch_bei_bestaetigten_werten(qtbot, verschieden, bereich, lager):
    _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""
    for _runde in range(2):
        verschieden.wahlen.gezeigt.clear()
        verschieden.wahlen.antworten = []  # überall die Vorgabe: erst holen, dann ersetzen; bei verschiedenen Werten abbrechen
        desktop_web.termin_veroeffentlichen(verschieden.ansicht)
        fertig(qtbot, bereich)
        titel, text, _knoepfe = verschieden.wahlen.gezeigt[-1]
        assert titel == "Im Web steht etwas anderes" and "30/20" in text and "10/10" in text


def test_nur_gezeigtes_gilt_als_bestaetigt(qtbot, verschieden, bereich, lager, monkeypatch):
    eintragen_ergebnis(verschieden.conn, _id(verschieden.conn, "Beta"), T, 5, 5)
    verschieden.eintragen("termin_1", "Beta", 6, 6)
    monkeypatch.setattr(dc, "_EINTRAGUNGEN_HOECHSTENS", 1)
    erste, zweite = (_stoppen(qtbot, bereich, lager) for _ in range(2))
    assert "… und 1 weitere" in erste and ("Alpha" in erste) != ("Alpha" in zweite) and ("Beta" in erste) != ("Beta" in zweite)
    assert _stoppen(qtbot, bereich, lager) == ""


# --- Vor dem endgültigen Löschen zählt die Datei selbst, nicht der Beleg (Prüfung 12, P1) ---------------------

def _daten_loeschen(qtbot, bereich, lager) -> str:
    """Text der zweiten Frage, "" ohne; bei "" sind die Daten danach wirklich gelöscht, sonst noch da."""
    lager.fragen.clear()
    lager.antworten.update({"Web-Version entfernen": "daten", ZWEITE: "abbrechen"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    gefragt = [text for titel, text, *_rest in lager.fragen if titel == ZWEITE]
    assert bool(gefragt) == bool(lager.podman.volumes), lager.fragen
    return gefragt[-1] if gefragt else ""


@pytest.fixture
def geholt(qtbot, web, bereich, lager):
    """Alpha: 30/20 aus dem Web, geholt und belegt."""
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    assert _werte(web.conn, "Alpha") == (30, 20) and not _offen(qtbot, bereich)
    lager.fragen.clear()
    return web


@pytest.mark.parametrize("gestoppt", [False, True], ids=["laeuft", "gestoppt"])
@pytest.mark.parametrize("was, hier", [((None, None), "nichts"), ((3, 2), "3/2")], ids=["geleert", "ueberschrieben"])
def test_von_hand_geaendert_fragt_nur_vor_dem_loeschen(qtbot, geholt, bereich, lager, was, hier, gestoppt):
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, *was)
    assert not _offen(qtbot, bereich)
    text = _schliessen(bereich, lager, "abbrechen")[0]
    assert ANDERS not in text and "es ist alles geholt" in text
    assert _stoppen(qtbot, bereich, lager) == ""
    if gestoppt:
        bereich.stoppen_btn.click()
        fertig(qtbot, bereich)
        assert bereich.steuerung.lage.zustand == "gestoppt"
    text = _daten_loeschen(qtbot, bereich, lager)
    assert f"- Nr. 1 Alpha, Max – Trümmerfeld: im Web 30/20, hier {hier}" in text and "nicht oder anders in deiner Termin-Datei" in text
    lager.antworten[ZWEITE] = "ja"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.volumes


@pytest.mark.parametrize("was", ["nichts", "mehr", "umbenannt"])
def test_nur_was_verloren_ginge_wird_genannt(qtbot, geholt, bereich, lager, was):
    """Was am PC nur dazukam, ist kein Verlust. Wen das Programm nicht wiederfindet, den nennt es."""
    alpha = _id(geholt.conn, "Alpha")
    if was == "mehr":
        geholt.conn.execute("UPDATE ergebnisse SET notiz_truemmerfeld = 'ruhig' WHERE teilnehmer_id = ?", (alpha,))
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Beta"), T, 5, 5)
    elif was == "umbenannt":
        geholt.conn.execute("UPDATE teilnehmer SET nachname = 'Gamma' WHERE id = ?", (alpha,))
    geholt.conn.commit()
    text = _daten_loeschen(qtbot, bereich, lager)
    assert ("Alpha, Max: Trümmerfeld 30/20 (in deiner Datei nicht gefunden)" in text) if was == "umbenannt" else text == ""


@pytest.mark.parametrize("warum", ["keine_datei", "gesperrt", "andere_datei", "unlesbar"])
def test_nicht_vergleichbar_heisst_fragen(qtbot, geholt, bereich, lager, monkeypatch, tmp_path, warum):
    if warum == "keine_datei":
        monkeypatch.setattr(bereich.ansicht, "_gesperrt", True)
    elif warum == "gesperrt":
        monkeypatch.setattr(dc, "list_teilnehmer", lambda _c: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked")))
    elif warum == "unlesbar":
        monkeypatch.setattr(dc, "_eintragungen_lesen", lambda *_a: None)
    else:  # geholt, aber in eine Datei, die gerade zu ist
        meta, liste = geholt.termine["termin_1"]
        geholt.termine["termin_9"] = ({**meta, "verein": "Anderer Verein"}, [{**liste[0], "ergebnis": dict(liste[0]["ergebnis"])}])
        geholt.eintragen("termin_9", "Alpha", 22, 11)
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        stand = dc._gesehen()
        summe = next(t.pruefsumme for t in stand[1] if t.schema == "termin_9")
        andere = str(tmp_path / "andere.sqlite")
        with closing(init_db(andere)) as conn:
            dc.web_beleg.beleg_eintragen(conn, "77", "termin_9", summe)
        dc._geholt_merken("77", "termin_9", summe, andere)
        dc._belege_auffrischen([stand])
        assert dc._ergebnis_hinweis(stand) == ""
    text = _daten_loeschen(qtbot, bereich, lager)
    if warum == "unlesbar":
        assert "ließ sich nicht lesen" in text
    elif warum == "andere_datei":
        assert "gerade nicht geöffnet oder gesperrt (Anderer Verein" in text and "Trümmerfeld 22/11" in text and "30/20" not in text
    else:
        assert "gerade nicht geöffnet oder gesperrt (" in text and "- Nr. 1 Alpha, Max: Trümmerfeld 30/20" in text and "in deiner Datei" not in text


def test_nie_etwas_im_web_eingetragen(qtbot, web, bereich, lager, monkeypatch):
    monkeypatch.setattr(dc, "_eintragungen_lesen", lambda *_a: None)
    assert _daten_loeschen(qtbot, bereich, lager) == ""


def test_datei_aendert_sich_waehrend_der_frage(qtbot, geholt, bereich, lager, monkeypatch):
    alpha, texte = _id(geholt.conn, "Alpha"), []
    eintragen_ergebnis(geholt.conn, alpha, T, 3, 2)

    def wahl(_p, titel, text, *_a, **_k):
        if titel != ZWEITE:
            return "daten"
        texte.append(text)
        if len(texte) == 1:
            eintragen_ergebnis(geholt.conn, alpha, T, 4, 4)
        return "ja" if len(texte) == 1 else "abbrechen"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert ["3/2" in texte[0], "4/4" in texte[1], len(texte)] == [True, True, 2] and lager.podman.volumes


@pytest.mark.parametrize("fall", ["nichts", "alter_wert", "dritter_wert", "geleert", "aus_kopie", "aelterer_neu"])
def test_ueberholter_wert_vor_dem_loeschen(qtbot, geholt, bereich, lager, aus_kopie, fall):
    """30/20 aus termin_1 hat ein Richter im neueren termin_2 auf 40/20 berichtigt: Steht das in der Datei, ist 30/20 kein Verlust."""
    aus_kopie.merken()
    _zweiter(qtbot, geholt, bereich, lager, NEU)
    geholt.eintragen("termin_2", "Alpha", 40, 20)
    _hole(qtbot, geholt, "knopf")
    assert _werte(geholt.conn, "Alpha") == (40, 20) and not _offen(qtbot, bereich)
    neu = {"alter_wert": (30, 20), "dritter_wert": (41, 20), "geleert": (None, None)}.get(fall)
    if neu:
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, *neu)
    elif fall == "aus_kopie":
        aus_kopie.zurueck()
    elif fall == "aelterer_neu":
        geholt.eintragen("termin_1", "Alpha", 33, 20)
    text = _daten_loeschen(qtbot, bereich, lager)
    genannt = {"nichts": [], "alter_wert": ["40/20"], "aus_kopie": ["40/20"], "aelterer_neu": ["33/20"]}.get(fall, ["30/20", "40/20"])
    assert [w for w in ("30/20", "33/20", "40/20") if f" – Trümmerfeld: im Web {w}, hier " in text] == genannt, text


def test_aelterer_termin_ueberholt_nichts(qtbot, web, bereich, lager, monkeypatch):
    """Der Wert der Datei stammt aus dem älteren Web-Termin. Auch wenn beide als geholt gälten, fragt das Programm: Die Reihenfolge entscheidet."""
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    _zweiter(qtbot, web, bereich, lager, NEU)  # trägt 30/20 schon beim Veröffentlichen
    web.eintragen("termin_1", "Alpha", 40, 20)
    _hole(qtbot, web, "knopf")
    monkeypatch.setattr(dc, "_offene", lambda *_a: ([], []))
    monkeypatch.setattr(dc, "_ergebnis_hinweis", lambda _s: "")
    assert _werte(web.conn, "Alpha") == (40, 20)
    assert "Trümmerfeld: im Web 30/20, hier 40/20" in _daten_loeschen(qtbot, bereich, lager)


@pytest.mark.parametrize("was", [(None, None), (3, 2)], ids=["geleert", "ueberschrieben"])
def test_ersetzen_nennt_von_hand_geaendertes(qtbot, geholt, bereich, was):
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, *was)
    geholt.wahlen.gezeigt.clear()
    geholt.wahlen.antworten = []
    desktop_web.termin_veroeffentlichen(geholt.ansicht)
    fertig(qtbot, bereich)
    titel, text, _knoepfe = geholt.wahlen.gezeigt[-1]
    assert titel == "Im Web steht etwas anderes" and "30/20" in text and ("3/2" in text if was[0] else "nichts" in text), text
    assert list(geholt.termine) == ["termin_1"]


# --- Alles geholt, nur am PC steht absichtlich etwas anderes (Nacharbeit 13, Q1) ---------------------------------

EINER = "Bei 1 Start steht im Web etwas anderes als in deiner Datei"


@pytest.fixture
def eigener_wert(qtbot, geholt, bereich, lager):
    """Alpha: 30/20 ist geholt, danach am PC auf 10/10 berichtigt und noch einmal geholt."""
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 10, 10)
    _hole(qtbot, geholt, "knopf")
    assert _werte(geholt.conn, "Alpha") == (10, 10)
    lager.fragen.clear()
    return geholt


def _heute_ist_pruefung(web, monkeypatch) -> None:
    """Und alle Starts haben ein Ergebnis, sobald geholt ist."""
    monkeypatch.setattr(dc, "_heute", lambda: datetime.date(2027, 5, 8))
    web.eintragen("termin_1", "Beta", 20, 20)


@pytest.mark.parametrize("fall", ["alles", "offen_bestaetigt", "eigener_wert", "eigener_bestaetigt"])
def test_schliessen_sagt_alles_geholt_nur_wenn_es_stimmt(qtbot, geholt, bereich, lager, monkeypatch, fall):
    """Prüfung 15, W1: Ein bestätigter, aber nicht geholter Richterwert zählte beim Schließen als geholt, „Stoppen“ war vorgewählt."""
    _heute_ist_pruefung(geholt, monkeypatch)
    _hole(qtbot, geholt, "knopf")
    if fall == "offen_bestaetigt":
        geholt.eintragen("termin_1", "Alpha", 40, 20)
        assert _stoppen(qtbot, bereich, lager) and _offen(qtbot, bereich)
    elif fall != "alles":
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 10, 10)
        _hole(qtbot, geholt, "knopf")
        if fall == "eigener_bestaetigt":
            assert _stoppen(qtbot, bereich, lager)
    text = _schliessen(bereich, lager, "abbrechen")[0]
    stimmt = fall in ("alles", "eigener_bestaetigt")
    assert (dc.container_weg.ALLE_DA in text) == stimmt and lager.fragen[-1][3] == ("stoppen" if stimmt else "laufen"), text
    if fall == "offen_bestaetigt":
        assert dc._BESTAETIGT in text and "es ist alles andere geholt" in text and dc._ALLES_GEHOLT not in text


@pytest.mark.parametrize("zustand", ["gestoppt", "unklar", "laeuft"])
def test_nicht_geholtes_neben_eigenem_wert(qtbot, eigener_wert, bereich, lager, monkeypatch, zustand):
    """Prüfung 15, W2: Im einen Web-Termin gilt der eigene Wert, aus dem anderen ist etwas nicht geholt. Überblick und Ansicht verschweigen das nie."""
    monkeypatch.setattr(dc, "_heute", lambda: datetime.date(2027, 5, 8))
    _zweiter(qtbot, eigener_wert, bereich, lager, NEU)
    eigener_wert.eintragen("termin_2", "Beta", 11, 12)
    assert _offen(qtbot, bereich)
    if zustand == "gestoppt":  # ohne die Frage beim Stoppen, wie nach einem Neustart des Rechners
        bereich.steuerung.handeln("Stopp", lambda v: v.stoppen())
        fertig(qtbot, bereich)
    elif zustand == "unklar":
        monkeypatch.setattr(dc.Verwaltung, "konten", lambda _s: (_ for _ in ()).throw(dc.ContainerFehler("weg")))
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    u, lage = dc.umfeld(eigener_wert.conn, dc.steuerung().termin_pfad), dc.steuerung().lage
    # Prüfung 16, X3: Der Titel steht auch in „Am selben Tag ist auch …“, der Hinweis auf nicht Geholtes bleibt trotzdem.
    oben = dc.container_weg.gesamtstand(lage, replace(u, fehlen=u.offen))
    assert "icht geholt" in oben.text and oben.text.count("och nicht geholt: ") <= 1, oben
    oben = dc.container_weg.gesamtstand(lage, u)
    assert u.offen and u.anders == 1 and (zustand != "unklar" or oben.art == "unklar"), oben
    texte = _texte_ueberall(eigener_wert.conn)
    assert "sind geholt" not in texte and "Alles geholt" not in texte, texte
    assert "icht geholt" in oben.text, oben
    if EINER in oben.text:
        assert oben.text.index("icht geholt") < oben.text.index(EINER) and oben.text.count("icht geholt") == 1


@pytest.mark.parametrize("noch_einmal", [False, True])
def test_alter_wert_aus_kopie_mit_demselben_web_stand(qtbot, eigener_wert, bereich, lager, aus_kopie, noch_einmal):
    """Prüfung 15, W3: Die Kopie belegt denselben Stand im Web, aber mit einem eigenen Wert, der in der Datei nicht mehr gilt."""
    aus_kopie.merken()  # 10/10, im Web 30/20
    eintragen_ergebnis(eigener_wert.conn, _id(eigener_wert.conn, "Alpha"), T, 30, 20)
    if noch_einmal:
        _hole(qtbot, eigener_wert, "knopf")
        assert not _offen(qtbot, bereich) and dc.umfeld(eigener_wert.conn, dc.steuerung().termin_pfad).anders == 0
    aus_kopie.zurueck()
    dc.geholtes_ueberschrieben()
    assert bool(_offen(qtbot, bereich)) == noch_einmal  # sonst steht in der Datei genau das, was geholt war, und das Programm nennt es so:
    assert _texte_ueberall(eigener_wert.conn).count(EINER) == (0 if noch_einmal else 3)
    for text in _alle_fragen(qtbot, bereich, lager).values():
        assert "10/10" in text and "30/20" in text, text


@pytest.mark.parametrize("weg", ["bestaetigt", "eingetragen"])
def test_wert_aus_kopie_bleibt_unklar_bis_er_bestaetigt_ist(qtbot, eigener_wert, bereich, lager, aus_kopie, weg):
    """Beobachtung aus Prüfung 16: Holen allein klärt einen abweichenden Wert aus einer Kopie nicht, denn niemand weiß, ob er noch gelten soll.
    Es heißt „unklar“ und nennt beide Werte; einmal bestätigt oder wie im Web eingetragen, ist Ruhe."""
    aus_kopie.merken()  # 10/10, im Web 30/20
    eintragen_ergebnis(eigener_wert.conn, _id(eigener_wert.conn, "Alpha"), T, 30, 20)
    aus_kopie.zurueck()
    dc.geholtes_ueberschrieben()
    _hole(qtbot, eigener_wert, "knopf")
    assert _werte(eigener_wert.conn, "Alpha") == (10, 10) and _offen(qtbot, bereich)
    if weg == "eingetragen":
        eintragen_ergebnis(eigener_wert.conn, _id(eigener_wert.conn, "Alpha"), T, 30, 20)
        _hole(qtbot, eigener_wert, "knopf")
        assert not _offen(qtbot, bereich)
    else:
        text = _stoppen(qtbot, bereich, lager)
        assert "ist unklar bei" in text and "och nicht geholt" not in text and "10/10" in text and "30/20" in text, text
    assert _stoppen(qtbot, bereich, lager) == ""


@pytest.mark.parametrize("fall", ["gleich", "anders", "start", "gesund", "lesen", "stopp", "abbruch", "laeuft_schon"])
def test_gestoppt_samt_daten_loeschen_vergleicht(qtbot, geholt, bereich, lager, monkeypatch, fall):
    """Prüfung 15, W4: Nach dem Stoppen startet das Programm zum Vergleichen kurz die Datenbank, und nur sie. Danach ist alles wie vorher."""
    if fall == "anders":
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 3, 2)
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)
    p, namen = lager.podman, lambda: sorted(c["Name"].rsplit("-", 1)[1] for c in lager.podman.container.values() if c["State"]["Running"])
    endstand, gelaufen, starten = dc._merker("endstand"), set(), p._start
    assert endstand and namen() == [] and bereich.steuerung.lage.zustand == "gestoppt"

    def start(a, e):
        ergebnis = starten(a, e)
        gelaufen.update(namen())
        return ergebnis

    p._start = start
    db_id = next(c["Id"] for c in p.container.values() if c["Name"].endswith("-db"))
    if fall == "start":
        p.stoerung["start", db_id] = p._fehler("kaputt")
    elif fall == "gesund":
        monkeypatch.setattr(dc.Verwaltung, "_warten_gesund", lambda *_a, **_k: (_ for _ in ()).throw(dc.ContainerFehler("nicht gesund")))
    elif fall == "lesen":
        geholt.unlesbar = True
    elif fall == "stopp":
        p.stoerung["stop", db_id] = p._fehler("noch nicht")
    elif fall == "abbruch":
        monkeypatch.setattr(dc.Verwaltung, "_datenbank_lesen", lambda *_a, **_k: (_ for _ in ()).throw(dc.Abgebrochen()))
    if fall == "laeuft_schon":  # nur zum Teil an: Dann startet das Programm nichts dazu
        p(["p", "start", next(c["Id"] for c in p.container.values() if c["Name"].endswith("-web"))])
        gelaufen.clear()
    lager.fragen.clear()
    lager.antworten.update({"Web-Version entfernen": "daten", ZWEITE: "abbrechen"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert gelaufen <= {"db"} and bool(gelaufen) == (fall not in ("start", "laeuft_schon")), gelaufen
    if fall == "gleich":  # die übliche Folge nach der Prüfung: eine Bestätigung, keine Warnung ohne Grund
        assert lager.titel()[0] == "Web-Version entfernen" and ZWEITE not in lager.titel() and not p.volumes and "icht geholt" not in lager.fragen[0][1]
        return
    assert p.volumes and namen() == (["web"] if fall == "laeuft_schon" else [])
    if fall != "laeuft_schon":
        assert dc._merker("endstand") and dc.umfeld(geholt.conn, dc.steuerung().termin_pfad).alles_gesehen  # nicht „Unklar, ob alles geholt ist“
        assert fall == "start" or dc._merker("endstand") != endstand
    if fall == "abbruch":
        assert not lager.fragen and "Abgebrochen" in bereich.steuerung.fehler
        return
    zweite = next(text for titel, text, *_r in lager.fragen if titel == ZWEITE)
    if fall == "anders":
        assert "\n\nDie Web-Version ist gestoppt. Zum Nachsehen" in zweite
        assert "Trümmerfeld: im Web 30/20, hier 3/2" in zweite and "ließ sich nicht lesen" not in zweite
    else:
        assert "ließ sich nicht lesen" in zweite


def _loeschen_versuchen(qtbot, bereich, lager) -> list[tuple]:
    lager.fragen.clear()
    lager.antworten.update({"Web-Version entfernen": "daten", ZWEITE: "abbrechen"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    return lager.fragen


@pytest.mark.parametrize("zustand", ["laeuft", "gestoppt"])
@pytest.mark.parametrize("fall", ["teilnehmer", "termin", "schluss", "leer", "anderer", "stand_termin", "stand_schluss", "stand_leer"])
def test_unvollstaendige_antwort_loescht_nie_ohne_zweite_frage(qtbot, geholt, bereich, lager, fall, zustand):
    """Prüfung 16, X1: Die Datenbank antwortet unvollständig, aber ohne Fehler. In der Datei stehen andere Werte."""
    if zustand == "gestoppt":
        bereich.stoppen_btn.click()
        fertig(qtbot, bereich)
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 3, 2)
    gekuerzt = []

    def psql(eingabe):
        antwort = geholt.psql(eingabe)
        zeilen, fuer_stand = antwort.splitlines(), fall.startswith("stand_")
        if ("'nachname'" not in bytes(eingabe).decode("utf-8")) != fuer_stand:
            return antwort
        gekuerzt.append(antwort)
        if fall == "teilnehmer":
            zeilen = [z for z in zeilen if "Alpha" not in z]
        elif fall in ("termin", "stand_termin"):
            zeilen = [z for z in zeilen if "termin_1" not in z]
        elif fall in ("schluss", "stand_schluss"):
            zeilen.pop()
        elif fall == "anderer":  # in sich vollständig, aber nicht derselbe Termin
            zeilen = [z.replace("termin_1", "termin_9") for z in zeilen]
        else:
            zeilen = zeilen[:1] if fuer_stand else []
        return "\n".join(zeilen)

    lager.podman.exec_antwort["psql"] = psql
    fragen = _loeschen_versuchen(qtbot, bereich, lager)
    assert gekuerzt and lager.podman.volumes and fragen[-1][0] == ZWEITE and "ließ sich nicht lesen" in fragen[-1][1], fragen


@pytest.mark.parametrize("danach", ["gestoppt", "laeuft"])
def test_start_gleich_nach_dem_vergleich_zaehlt(qtbot, geholt, bereich, lager, monkeypatch, danach):
    """Prüfung 16, X2: Zwischen Vergleich und Rückfrage startet jemand die Web-Version und trägt etwas ein."""
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)
    lesen, alle = dc.Verwaltung.gestoppte_lesen, [c["Id"] for c in lager.podman.container.values()]

    def dann_eingetragen(*a):
        gelesen = lesen(*a)
        assert gelesen.eintragungen
        for cid in alle:
            lager.podman(["p", "start", cid])
        geholt.eintragen("termin_1", "Alpha", 41, 21)
        if danach == "gestoppt":
            for cid in alle:
                lager.podman(["p", "stop", cid])
        else:
            geholt.unlesbar = True
        return gelesen

    monkeypatch.setattr(dc.Verwaltung, "gestoppte_lesen", dann_eingetragen)
    fragen = _loeschen_versuchen(qtbot, bereich, lager)
    assert lager.podman.volumes and fragen[-1][0] == ZWEITE and "ließ sich nicht lesen" in fragen[-1][1], fragen


@pytest.mark.parametrize("fall", ["anders", "gleich", "unlesbar", "abbruch"])
def test_datenbank_laesst_sich_nicht_wieder_stoppen(qtbot, geholt, bereich, lager, monkeypatch, fall):
    """Prüfung 16, X4: Das wird gesagt, und keine Frage behauptet, die Web-Version sei gestoppt."""
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)
    if fall == "anders":
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 3, 2)
    elif fall == "unlesbar":
        geholt.unlesbar = True
    elif fall == "abbruch":
        monkeypatch.setattr(dc.Verwaltung, "_datenbank_lesen", lambda *_a, **_k: (_ for _ in ()).throw(dc.Abgebrochen()))
    p = lager.podman
    monkeypatch.setattr(p, "_stop", lambda _a, _e: p._fehler("geht nicht"))
    lager.fragen.clear()
    lager.antworten.update({"Web-Version entfernen": "abbrechen" if fall == "gleich" else "daten", ZWEITE: "abbrechen"})
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert p.volumes and [c["Name"][-3:] for c in p.container.values() if c["State"]["Running"]] == ["-db"]
    gesagt = bereich.steuerung.fehler if fall == "abbruch" else lager.fragen[0][1]
    assert dc.DATENBANK_LAEUFT in gesagt and "„Web-Version stoppen…“" in gesagt, gesagt
    assert bool(lager.fragen) == (fall != "abbruch") and not any("ist gestoppt" in f[1] for f in lager.fragen)
    if fall in ("anders", "unlesbar"):
        assert lager.fragen[-1][0] == ZWEITE and "Die Web-Version läuft nur zum Teil. Zum Nachsehen" in lager.fragen[-1][1]
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    assert bereich.stoppen_btn.isEnabled()


def test_gestoppt_loeschen_merkt_einen_start_waehrend_der_frage(qtbot, geholt, bereich, lager, monkeypatch):
    """Startet jemand die Web-Version, während die Rückfrage offen ist, wird nichts gelöscht."""
    bereich.stoppen_btn.click()
    fertig(qtbot, bereich)
    fragen = []

    def wahl(_p, titel, text, *_a, **_k):
        fragen.append(text)
        if len(fragen) == 1:
            for c in lager.podman.container.values():
                lager.podman(["p", "start", c["Id"]])
        return "daten" if len(fragen) == 1 else "abbrechen"

    monkeypatch.setattr(dc, "_wahl", wahl)
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert len(fragen) == 2 and "Es wurde nichts gelöscht" in fragen[1] and lager.podman.volumes


def _texte_ueberall(conn) -> str:
    """Ansicht, Überblick und Startfenster zusammen."""
    u, lage = dc.umfeld(conn, dc.steuerung().termin_pfad), dc.steuerung().lage
    oben, kasten = dc.container_weg.gesamtstand(lage, u), dc.start_kasten()
    hinweise = [f"{h.titel} {h.text} {h.knopf}" for h in dc.ueberblick_hinweise(dc.pruefungsdatum(conn))]
    return "\n".join([oben.titel, oben.text, oben.knopf, *hinweise, kasten.titel, kasten.text, kasten.knopf])


def test_geholt_mit_eigenem_wert(qtbot, eigener_wert, bereich, lager):
    """Ansicht, Überblick, Startfenster und Rückfrage sagen dasselbe; „Erst Ergebnisse holen…“ gibt es nicht, denn Holen änderte nichts."""
    assert not _offen(qtbot, bereich)
    dc.terminliste_setzen([TerminInfo(eigener_wert.datei, "termin.sqlite", "Musterverein", None, "Musterstadt", NEU, 2, True)])
    texte = _texte_ueberall(eigener_wert.conn)
    assert texte.count(EINER) == 3 and "icht geholt" not in texte, texte
    for weg in ("stoppen", "schliessen"):
        text = _stoppen(qtbot, bereich, lager, "abbrechen") if weg == "stoppen" else _schliessen(bereich, lager, "abbrechen")[0]
        knoepfe = lager.fragen[-1][2]
        assert dc._ALLES_GEHOLT in text and f"{EINER}:\n- {BEIDE}\nDeine Werte bleiben" in text and "Ergebnisse eintragen" in text, text
        assert "holen" not in knoepfe and "Erst Ergebnisse holen" not in text and "icht geholt" not in text and "erst holen" not in text
    assert _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""  # bestätigt
    assert EINER not in _texte_ueberall(eigener_wert.conn) and not dc.offene_titel()
    _hole(qtbot, eigener_wert, "knopf")  # noch einmal holen ändert nichts daran
    assert _stoppen(qtbot, bereich, lager) == "" and not dc.offene_titel()
    text = _daten_loeschen(qtbot, bereich, lager)
    assert "Trümmerfeld: im Web 30/20, hier 10/10" in text


@pytest.mark.parametrize("weg", ["stoppen", "schliessen"])
@pytest.mark.parametrize("eigen", [True, False])
def test_vorgabe_beim_holen_vor_dem_stoppen(qtbot, geholt, bereich, lager, meldungen, weg, eigen):
    """„Erst Ergebnisse holen…“ in der Frage: Geht dabei eine eigene Änderung verloren, bricht Enter das Holen ab."""
    geholt.eintragen("termin_1", "Alpha", 33, 22)
    if eigen:
        eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 10, 10)
    meldungen.vorgaben.clear()
    meldungen.antworten = [False]
    if weg == "stoppen":
        _frage(qtbot, bereich, lager, stoppen="holen")
    else:
        bereich.steuerung.pruefen()
        fertig(qtbot, bereich)
        assert not _schliessen(bereich, lager, "holen")[1]
        fertig(qtbot, bereich)
    assert meldungen.vorgaben == [(desktop_web._HOLEN, "abbrechen" if eigen else "ja")]
    assert _werte(geholt.conn, "Alpha") == ((10, 10) if eigen else (30, 20))


def test_eigener_wert_bei_gesperrter_datei(qtbot, eigener_wert, bereich):
    """Der Hinweis bleibt stehen, und das Fenster wartet nur einmal kurz."""
    assert not _offen(qtbot, bereich) and dc.umfeld(eigener_wert.conn).anders == 1
    with closing(sqlite3.connect(eigener_wert.datei, isolation_level=None)) as fremd:
        fremd.execute("BEGIN EXCLUSIVE")
        anfang = time.monotonic()
        dc._anders_auffrischen(eigener_wert.conn, eigener_wert.datei)  # wie nach dem Holen, auch vor dem Kopf des Termins
        assert dc.steuerung().kopf_pause > anfang
        assert [dc.umfeld(eigener_wert.conn).anders for _ in range(3)] == [1, 1, 1]
        assert time.monotonic() - anfang < 1.2
        fremd.execute("ROLLBACK")


@pytest.mark.parametrize("danach", ["web_neu", "von_hand_uebernommen", "nochmal_geaendert", "aus_kopie", "geloescht"])
def test_eigener_wert_und_danach(qtbot, eigener_wert, bereich, lager, aus_kopie, danach):
    alpha = _id(eigener_wert.conn, "Alpha")
    if danach == "web_neu":
        eigener_wert.eintragen("termin_1", "Beta", 6, 6)
    elif danach == "von_hand_uebernommen":
        eintragen_ergebnis(eigener_wert.conn, alpha, T, 30, 20)
    elif danach == "nochmal_geaendert":
        eintragen_ergebnis(eigener_wert.conn, alpha, T, 12, 12)
    elif danach == "aus_kopie":  # genau der Stand, der auch mit diesem Unterschied als geholt galt
        aus_kopie.merken()
        assert _stoppen(qtbot, bereich, lager) and not _stoppen(qtbot, bereich, lager)
        eintragen_ergebnis(eigener_wert.conn, alpha, T, 9, 9)
        aus_kopie.zurueck()
    else:
        from db import delete_teilnehmer
        eintragen_ergebnis(eigener_wert.conn, alpha, T, None, None)
        delete_teilnehmer(eigener_wert.conn, alpha)
        dc.belege_geaendert()  # wie nach dem Löschen im Programm
    offen = _offen(qtbot, bereich)
    _titel, text, knoepfe, _vorgabe = _frage(qtbot, bereich, lager)
    if danach == "von_hand_uebernommen":  # kein Unterschied mehr: keine Frage, kein Nebensatz
        assert not offen and text == "" and EINER not in _texte_ueberall(eigener_wert.conn)
    elif danach in ("nochmal_geaendert", "aus_kopie"):  # auch wieder gefragt, obwohl es vor der Kopie bestätigt war
        assert not offen and f"im Web 30/20, hier {'12/12' if danach == 'nochmal_geaendert' else '10/10'}" in text and "holen" not in knoepfe
    else:
        assert offen and "holen" in knoepfe, text


@pytest.mark.parametrize("wert, hier", [((None, None), "nichts"), ((10, 10), "10/10")], ids=["geleert", "geaendert"])
def test_eigener_wert_nach_neuem_vom_richter(qtbot, geholt, bereich, lager, wert, hier):
    """Ein Richter trägt danach etwas anderes ein: Das Holen brächte es, also ist nicht alles geholt. Danach gilt der neue Wert."""
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, *wert)
    _hole(qtbot, geholt, "knopf")
    assert f"im Web 30/20, hier {hier}" in _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""
    geholt.eintragen("termin_1", "Alpha", 31, 20)
    text = _stoppen(qtbot, bereich, lager, "abbrechen")
    assert "Noch nicht geholt" in text and "holen" in lager.fragen[-1][2]
    _hole(qtbot, geholt, "knopf")
    assert _werte(geholt.conn, "Alpha") == (31, 20) and _stoppen(qtbot, bereich, lager) == ""
    assert not dc.web_beleg.bestaetigt_lesen(geholt.conn, "77") and not dc.web_beleg.abweichungen_lesen(geholt.conn)


def test_abgebrochenes_holen_nimmt_nichts_zurueck(qtbot, eigener_wert, bereich, lager, monkeypatch):
    """Holen beginnt und wird abgebrochen: Es bleibt bei „geholt“, denn dort ist nichts Neues."""
    monkeypatch.setattr(desktop_web, "_termin_bestaetigt", lambda *_a, **_k: False)
    _hole(qtbot, eigener_wert, "knopf")
    assert not _offen(qtbot, bereich) and "holen" not in _frage(qtbot, bereich, lager)[2]


def test_eigener_wert_ohne_schreibzugriff(qtbot, geholt, bereich, lager):
    """Lässt sich der Unterschied nicht vermerken, gilt der Termin nicht als geholt."""
    eintragen_ergebnis(geholt.conn, _id(geholt.conn, "Alpha"), T, 10, 10)
    geholt.conn.execute("PRAGMA busy_timeout = 50")
    with closing(sqlite3.connect(geholt.datei, timeout=0)) as zweites:
        zweites.execute("BEGIN IMMEDIATE")
        _hole(qtbot, geholt, "knopf")
    assert _offen(qtbot, bereich)
    _hole(qtbot, geholt, "knopf")
    assert not _offen(qtbot, bereich) and BEIDE in _frage(qtbot, bereich, lager)[1]


def test_beides_zugleich(qtbot, eigener_wert, bereich, lager):
    """Ein Web-Termin ist geholt und weicht ab, im anderen steht Neues: Beides steht in der Frage, geholt wird nur wegen des Neuen."""
    _zweiter(qtbot, eigener_wert, bereich, lager)
    eigener_wert.eintragen("termin_2", "Beta", 11, 12)
    text = _stoppen(qtbot, bereich, lager, "abbrechen")
    assert "Noch nicht geholte Eintragungen" in text and EINER in text and "holen" in lager.fragen[-1][2]


@pytest.mark.parametrize("lage", ["eigener", "offen"])
def test_lange_notizen_stehen_vollstaendig_da(qtbot, geholt, bereich, lager, lage):
    """Q2: Zwei lange Notizen unterscheiden sich erst am Ende. Beide stehen ganz in der Frage, und die Stelle ist genannt."""
    anfang = "Der Hund arbeitet ruhig und sucht sauber von links nach rechts, zeigt am dritten Behältnis deutlich an und bleibt " * 2
    dort, hier = f"{anfang}lange liegen", f"{anfang}kurz sitzen"
    alpha = _id(geholt.conn, "Alpha")
    for teilnehmer in geholt.termine["termin_1"][1]:
        if teilnehmer["nachname"] == "Alpha":
            teilnehmer["ergebnis"]["notiz_truemmerfeld"] = dort
    geholt.verlauf.append("termin_1")
    if lage == "eigener":
        _hole(qtbot, geholt, "knopf")
    geholt.conn.execute("UPDATE ergebnisse SET notiz_truemmerfeld = ? WHERE teilnehmer_id = ?", (hier, alpha))
    geholt.conn.commit()
    if lage == "eigener":
        _hole(qtbot, geholt, "knopf")
    for text in (_stoppen(qtbot, bereich, lager, "abbrechen"), _schliessen(bereich, lager, "abbrechen")[0], _daten_loeschen(qtbot, bereich, lager)):
        assert dort in text and hier in text and "anders ist: hier „… bleibt kurz sitzen“, im Web „… bleibt lange liegen“" in text, text


def _alpha_im_web(web) -> dict:
    return next(t["ergebnis"] for t in web.termine["termin_1"][1] if t["nachname"] == "Alpha")


def _setzen(conn, werte: dict) -> None:
    for spalte, wert in werte.items():
        conn.execute(f"UPDATE ergebnisse SET {spalte} = ? WHERE teilnehmer_id = ?", (wert, _id(conn, "Alpha")))
    conn.commit()


#: Je Angabe zwei verschiedene Fassungen (Web, Datei) und was davon dastehen muss.
_ANGABEN = {
    "flaeche": ({"suche_flaechensuche": 54, "anzeige_flaechensuche": 28}, {"suche_flaechensuche": 40, "anzeige_flaechensuche": 20},
                "Flächensuche: im Web 54/28, hier 40/20"),
    "nur_im_web": ({"suche_behaeltnis": 50, "anzeige_behaeltnis": 30}, {}, "Behältnisstrecke: im Web 50/30, hier nichts"),
    "nur_hier": ({}, {"suche_behaeltnis": 50, "anzeige_behaeltnis": 30}, "Behältnisstrecke: im Web nichts, hier 50/30"),
    "dq": ({"disqualifiziert": 1}, {}, "Disqualifikation: im Web ja, hier nein"),
    "abbruch": ({"abbruch": 1, "abbruch_grund": "krankheit"}, {"abbruch": 1, "abbruch_grund": "ungehorsam"}, "Abbruch: im Web ja ("),
    "notiz": ({"notiz_flaechensuche": "ruhig"}, {"notiz_flaechensuche": "unruhig"}, "Notiz Flächensuche: im Web „ruhig“, hier „unruhig“"),
    "skizze": ({"position_truemmerfeld": 3}, {"position_truemmerfeld": 7}, "Skizze Trümmerfeld: im Web "),
}


@pytest.mark.parametrize("faelle", [*([f] for f in _ANGABEN if f != "nur_hier"), ["flaeche", "nur_hier"], ["flaeche", "dq", "notiz", "skizze"]],
                         ids="-".join)
def test_zweite_loeschfrage_nennt_nur_und_jede_abweichung(qtbot, geholt, bereich, lager, faelle):
    """UX-Nachprobe 28.12.2026, N7: Beim Dreikampf stand alles da, der Unterschied war nicht zu finden."""
    im_web, hier = _alpha_im_web(geholt), {}
    for f in faelle:
        im_web.update(_ANGABEN[f][0])
        hier.update(_ANGABEN[f][1])
    geholt.verlauf.append("termin_1")
    _setzen(geholt.conn, hier)
    zeile = next(z for z in _daten_loeschen(qtbot, bereich, lager).split("\n") if "Alpha" in z)
    assert zeile.startswith("- Nr. 1 Alpha, Max – ") and all(_ANGABEN[f][2] in zeile for f in faelle), zeile
    assert "30/20" not in zeile and zeile.count("im Web ") == len(faelle), zeile  # Trümmerfeld ist gleich


@pytest.mark.parametrize("daneben", [False, True])
def test_zweite_loeschfrage_zeigt_im_zweifel_alles(qtbot, geholt, bereich, lager, monkeypatch, daneben):
    """Sehen die beiden Fassungen einer Angabe gleich aus, steht wieder alles da, auch neben einem deutlichen Unterschied."""
    _setzen(geholt.conn, {"suche_truemmerfeld": 3, **({"disqualifiziert": 1} if daneben else {})})
    echt = dc.nebeneinander
    monkeypatch.setattr(dc, "nebeneinander", lambda u: None if u.gruppe.startswith("punkte") else echt(u))
    text = _daten_loeschen(qtbot, bereich, lager)
    assert "Nr. 1 Alpha, Max: Trümmerfeld 30/20" in text and "(in deiner Datei: Trümmerfeld 3/20" in text


def test_zweite_loeschfrage_schneidet_keinen_unterschied_ab(qtbot, geholt, bereich, lager):
    """Auch neben den längsten erlaubten Notizen, die sich erst am Ende unterscheiden, steht alles andere da."""
    lang, notizen = "sucht ruhig " * 41, ("notiz_flaechensuche", "notiz_truemmerfeld", "notiz_behaeltnis")
    _alpha_im_web(geholt).update({n: lang + "liegt" for n in notizen}, position_truemmerfeld=3)
    geholt.verlauf.append("termin_1")
    _setzen(geholt.conn, {**{n: lang + "sitzt" for n in notizen}, "suche_truemmerfeld": 3, "position_truemmerfeld": 7})
    zeile = next(z for z in _daten_loeschen(qtbot, bereich, lager).split("\n") if "Alpha" in z)
    assert "Trümmerfeld: im Web 30/20, hier 3/20" in zeile and "Skizze Trümmerfeld: im Web " in zeile, zeile
    assert zeile.count("liegt“") == zeile.count("sitzt“") == 6, zeile  # der volle Text und die Stelle


@pytest.mark.parametrize("fall", ["pc", "richter", "beide", "kopie"])
def test_beruhigt_nur_wenn_nur_am_pc_geaendert_wurde(qtbot, geholt, bereich, lager, aus_kopie, monkeypatch, fall):
    """UX-Nachprobe 28.12.2026, N4: „Hast du es hier selbst geändert, ist alles in Ordnung“ stand auch da, wenn der Richter geändert hatte."""
    alpha = _id(geholt.conn, "Alpha")
    if fall == "kopie":
        eintragen_ergebnis(geholt.conn, alpha, T, 10, 10)
        _hole(qtbot, geholt, "knopf")
        aus_kopie.merken()
        eintragen_ergebnis(geholt.conn, alpha, T, 30, 20)
        _hole(qtbot, geholt, "knopf")
        aus_kopie.zurueck()
        dc.geholtes_ueberschrieben()
        assert _offen(qtbot, bereich)
    if fall in ("pc", "beide"):
        eintragen_ergebnis(geholt.conn, alpha, T, 10, 10)
    if fall in ("richter", "beide"):
        geholt.eintragen("termin_1", "Alpha", 50, 37)
    if fall == "pc":  # damit der Termin als offen gilt: Ein anderer Start ist neu
        geholt.eintragen("termin_1", "Beta", 11, 12)
    monkeypatch.setattr(dc, "_offene", lambda stand, termine: ([t.titel for t in termine], []))
    for text in (_stoppen(qtbot, bereich, lager, "abbrechen"), _frage(qtbot, bereich, lager, "loeschen", loeschen="abbrechen")[1]):
        assert ANDERS in text and ("ist alles in Ordnung" in text) == (fall == "pc") == ("auch ein Richter geändert" not in text), text
    assert "Bei „Samt Daten löschen“ sind die hier genannten Werte aus dem Web endgültig weg." in text


# --- Bestätigtes verfällt, sobald der Termin wieder als geholt gilt (Prüfung 12, P2) ---------------------------

@pytest.mark.parametrize("wie", ["von_hand", "aus_kopie", "nur_kopie"])
def test_bestaetigtes_verfaellt(qtbot, verschieden, bereich, lager, aus_kopie, wie):
    alpha = _id(verschieden.conn, "Alpha")
    _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""
    if wie != "nur_kopie":
        eintragen_ergebnis(verschieden.conn, alpha, T, 30, 20)
        _hole(qtbot, verschieden, "knopf")
        assert not _offen(qtbot, bereich) and not dc.web_beleg.bestaetigt_lesen(verschieden.conn, "77")
    if wie == "von_hand":
        eintragen_ergebnis(verschieden.conn, alpha, T, 10, 10)
        _hole(qtbot, verschieden, "knopf")
    else:
        aus_kopie.zurueck()
    assert BEIDE in _stoppen(qtbot, bereich, lager)
    assert _stoppen(qtbot, bereich, lager) == ""


# --- Teilnehmer mit geholten Punkten gelöscht (Marco 27.12.2026) ---------------------------------------

def test_loeschen_wirkt_sofort_und_rueckgaengig_auch(qtbot, web, bereich, lager, monkeypatch):
    import desktop_teilnehmer as dt
    web.eintragen("termin_1", "Beta", 11, 12)
    _hole(qtbot, web, "knopf")
    assert not _offen(qtbot, bereich)
    monkeypatch.setattr(dt, "_ja_nein", lambda *_a, **_k: True)
    tab = dt.TeilnehmerTab(web.conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.tabelle.selectRow(next(r for r in range(2) if tab.tabelle.item(r, 1).text() == "Beta"))
    tab.loeschen_btn.click()
    assert [t["nachname"] for t in list_teilnehmer(web.conn)] == ["Alpha"]
    assert dc.offene_titel()  # ohne erneutes Prüfen und Holen
    for weg, text in _alle_fragen(qtbot, bereich, lager).items():
        assert "fehlt vielleicht etwas aus dem Web" in text, (weg, text)
    tab.fuss.rueckgaengig.emit()
    assert len(list_teilnehmer(web.conn)) == 2 and not dc.offene_titel()
    assert _frage(qtbot, bereich, lager)[0] == ""


def test_nur_gesperrt_oder_beschaedigt(web):
    """Prüfung 11, F5: Ungültige Zeichen sind ein Schaden, den kein Warten behebt; eine gesperrte Datei ist keiner."""
    def lesen(conn):
        return conn.execute("SELECT summe FROM veroeffentlichte_starter").fetchall()

    assert dc._wenn_lesbar(lesen, web.conn, "kaputt") != "kaputt"
    with closing(sqlite3.connect(web.datei, timeout=0)) as andere:
        andere.execute("BEGIN EXCLUSIVE")
        web.conn.execute("PRAGMA busy_timeout = 0")
        with pytest.raises(sqlite3.OperationalError):
            dc._wenn_lesbar(lesen, web.conn, "kaputt")
    web.conn.execute("UPDATE veroeffentlichte_starter SET summe = CAST(x'ff' AS TEXT)")
    web.conn.commit()
    assert dc._wenn_lesbar(lesen, web.conn, "kaputt") == "kaputt"


# --- Der überholte Beleg lässt sich nicht aus der Datei nehmen (Gegenprüfung 27.12.2026) ------------------

def _neu_gestartet(dateien=True) -> None:
    """Was das Programm nach einem Neustart weiß: die Einstellungen und was es aus den Dateien liest."""
    s = dc.steuerung()
    s.belege.clear()
    s.gerade_geholt = ("", float("-inf"))
    if dateien:
        dc._belege_auffrischen([dc._gesehen()])


@pytest.fixture
def gesperrt(qtbot, web, bereich, lager, request):
    """30/20 aus dem Web ist geholt. Am PC ändert sich etwas, und beim nächsten Holen hält ein zweites Programm die Datei gesperrt."""
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    assert not _offen(qtbot, bereich)
    alpha = _id(web.conn, "Alpha")
    if request.param == "pc_wert":
        eintragen_ergebnis(web.conn, alpha, T, 10, 10)
    else:  # wie mit 1.0.66: Das kennt den Beleg nicht und lässt ihn stehen
        web.conn.execute("DELETE FROM ergebnisse WHERE teilnehmer_id = ?", (alpha,))
        web.conn.execute("DELETE FROM teilnehmer WHERE id = ?", (alpha,))
        web.conn.commit()
    web.conn.execute("PRAGMA busy_timeout = 50")
    with closing(sqlite3.connect(web.datei, timeout=0)) as zweites:
        zweites.execute("BEGIN IMMEDIATE")
        _hole(qtbot, web, "knopf")
    web.conn.execute("PRAGMA busy_timeout = 5000")
    assert any(dc.web_beleg.belege_lesen(web.conn).values())  # der überholte Beleg steht noch da
    lager.fragen.clear()
    return web


@pytest.mark.parametrize("gesperrt", ["pc_wert", "geloescht"], indirect=True)
def test_gesperrte_datei_macht_nichts_geholt(qtbot, gesperrt, bereich, lager, tmp_path):
    for danach in (lambda: None, _neu_gestartet, lambda: dc.termin_setzen(gesperrt.datei, bereich.ansicht, gesperrt.conn)):
        danach()
        assert _offen(qtbot, bereich)
        for weg, text in _alle_fragen(qtbot, bereich, lager).items():
            assert "geholt" in text and "fehlt vielleicht etwas aus dem Web" in text, (weg, text)
    assert _frage(qtbot, bereich, lager, "loeschen", loeschen="daten")[0] == ZWEITE and lager.podman.volumes
    # Bei geschlossenem Termin, im Startfenster
    dc.termin_setzen(None)
    _neu_gestartet()
    assert dc.offene_titel()
    # Unter anderem Namen trägt die Datei denselben überholten Beleg.
    kopie = tmp_path / "umbenannt.sqlite"
    with closing(sqlite3.connect(kopie)) as ziel:
        gesperrt.conn.backup(ziel)
    dc.termin_setzen(str(kopie), conn=gesperrt.conn)
    _neu_gestartet()
    assert dc.offene_titel()


@pytest.mark.parametrize("gesperrt", ["pc_wert"], indirect=True)
def test_nach_der_sperre_ist_wieder_alles_in_ordnung(qtbot, gesperrt, bereich, lager):
    eintragen_ergebnis(gesperrt.conn, _id(gesperrt.conn, "Alpha"), T, 30, 20)  # wie im Web
    _hole(qtbot, gesperrt, "knopf")
    for danach in (lambda: None, _neu_gestartet):
        danach()
        assert not _offen(qtbot, bereich) and _frage(qtbot, bereich, lager)[0] == ""
        bereich.steuerung.handeln("Start", lambda v: v.starten())
        fertig(qtbot, bereich)
    assert dc._zurueckgenommen("77", "termin_1") is None


@pytest.mark.parametrize("sperre", ["IMMEDIATE", "EXCLUSIVE"])
@pytest.mark.parametrize("stand", ["bekannt", "stumm", "nie_gesehen"])
def test_zuruecknehmen_scheitert_nie_still(qtbot, web, bereich, lager, sperre, stand):
    """Bei EXCLUSIVE lässt sich die Datei nicht einmal lesen. Ist der Stand der Web-Version nicht zu lesen, gilt es für jede Datenbank."""
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    jetzt, adresse = dc._gesehen(), desktop_web.einstellungen_lesen().adresse
    assert not any(dc.offene_ergebnisse(jetzt, dc._ergebnisse_gemerkt, dc._belegt))
    if stand == "nie_gesehen":
        dc._merken("gesehen/-", None)
        assert dc._gesehen() is None
    web.conn.execute("PRAGMA busy_timeout = 0")
    with closing(sqlite3.connect(web.datei, timeout=0)) as zweites:
        zweites.execute(f"BEGIN {sperre}")
        dc.web_stand_zuruecknehmen(jetzt if stand == "bekannt" else None, "termin_1", adresse)
    dc._gesehen_merken(jetzt)
    _neu_gestartet()
    assert any(dc.offene_ergebnisse(jetzt, dc._ergebnisse_gemerkt, dc._belegt))
    dc.web_stand_zuruecknehmen(jetzt, "termin_1", adresse)  # jetzt gelingt es
    assert dc._zurueckgenommen("77", "termin_1") is None and dc.web_beleg.belege_lesen(web.conn) == {("77", "termin_1"): ""}


def test_vermerk_gilt_je_datei(web, tmp_path):
    a, b, c = (str(tmp_path / n) for n in ("a", "b", "c"))
    s = dc.steuerung()
    s.belege = {dc.os.path.normcase(p): {("77", "t"): "x"} for p in (a, b, c)}

    def gilt():
        return [dc._beleg_in(p, "77", "t") for p in (a, b, c)]

    assert gilt() == ["x", "x", "x"]
    dc._zurueckgenommen_merken("77", "t", a, steht_noch=True)
    assert gilt() == ["", "", ""]
    dc._zurueckgenommen_merken("77", "t", b, steht_noch=False, gut=True)  # wirklich dorthin geholt
    assert gilt() == ["", "x", ""]
    dc._zurueckgenommen_merken("77", "t", b, steht_noch=True)
    assert gilt() == ["", "", ""]
    dc._zurueckgenommen_merken("77", "t", b, steht_noch=False)
    assert gilt() == ["", "", ""]
    dc._zurueckgenommen_merken("77", "t", a, steht_noch=False)
    assert gilt() == ["x", "x", "x"] and dc._zurueckgenommen("77", "t") is None
    dc._merken("zurueckgenommen/77/t", "kaputt")
    assert gilt() == ["", "", ""]


# --- Ein Richter berichtigt im neueren Web-Termin (Marco 27.12.2026: Die letzte Änderung zählt) ------------

@pytest.mark.parametrize("datum", [NEU, ALT], ids=["gleiches_datum", "anderes_datum"])
def test_im_neueren_termin_berichtigt(qtbot, web, bereich, lager, berichte, datum):
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    _zweiter(qtbot, web, bereich, lager, datum)
    web.eintragen("termin_2", "Alpha", 40, 20)
    _hole(qtbot, web, "knopf")
    assert _werte(web.conn, "Alpha") == (40, 20)
    for _runde in range(2):
        assert not _offen(qtbot, bereich)
        text = _schliessen(bereich, lager, "abbrechen")[0]
        assert "30/20" not in text and "es ist alles geholt" in text, text
        assert "30/20" not in _frage(qtbot, bereich, lager, "loeschen")[1] and _stoppen(qtbot, bereich, lager) == ""
        berichte.clear()
        _hole(qtbot, web, "knopf")
        text = berichte[-1].kopf.text() + berichte[-1].text_feld.toPlainText()
        assert "Hier geändert" not in text and "30/20" not in text and "steht nichts Neues" in text, text


@pytest.mark.parametrize("fall", ["von_hand", "aus_kopie", "aelterer", "zeit_unbekannt", "danach_geaendert"])
def test_im_zweifel_fragt_das_programm(qtbot, web, bereich, lager, berichte, aus_kopie, fall):
    """Gleich ist der Wert der Datei in einem anderen Web-Termin immer, aber nicht nachweislich von dort geholt und neuer."""
    alpha = _id(web.conn, "Alpha")
    anders = "30/20"
    if fall in ("von_hand", "aus_kopie"):  # 10/10 kam nur mit dem Veröffentlichen in termin_3
        eintragen_ergebnis(web.conn, alpha, T, 10, 10)
        aus_kopie.merken()
        for _mal in range(2):
            web.wahlen.antworten = ["zusaetzlich"]
            desktop_web.termin_veroeffentlichen(web.ansicht)
            fertig(qtbot, bereich)
        web.eintragen("termin_2", "Alpha", 30, 20)
        _hole(qtbot, web, "knopf")
        assert _werte(web.conn, "Alpha") == (30, 20)
        eintragen_ergebnis(web.conn, alpha, T, 10, 10) if fall == "von_hand" else aus_kopie.zurueck()
    else:
        web.eintragen("termin_1", "Alpha", 30, 20)
        _hole(qtbot, web, "knopf")
        _zweiter(qtbot, web, bereich, lager, NEU)
        if fall == "aelterer":  # berichtigt im ersten, der zweite trägt noch den früheren Wert
            web.eintragen("termin_1", "Alpha", 40, 20)
        else:
            web.eintragen("termin_2", "Alpha", 40, 20)
        if fall == "zeit_unbekannt":
            web.termine["termin_1"][0]["veroeffentlicht"] = None
        if fall == "danach_geaendert":
            _hole(qtbot, web, "knopf")
            eintragen_ergebnis(web.conn, alpha, T, 12, 12)
            anders = "40/20"
    berichte.clear()
    for _runde in range(2):
        _hole(qtbot, web, "knopf")
    text = berichte[-1].text_feld.toPlainText()
    assert anders in text, text  # auch bei gleichem Datum, „Nichts übernommen“ allein genügt nicht
    for weg, frage in _alle_fragen(qtbot, bereich, lager).items():
        assert anders in frage, (weg, frage)


@pytest.mark.parametrize("schaden", [False, True])
def test_anzeige_stimmt_gleich_nach_der_kopie(qtbot, web, bereich, lager, aus_kopie, schaden):
    eintragen_ergebnis(web.conn, _id(web.conn, "Alpha"), T, 10, 10)
    aus_kopie.merken()
    web.eintragen("termin_1", "Alpha", 30, 20)
    _hole(qtbot, web, "knopf")
    assert not _offen(qtbot, bereich)
    if schaden:
        seite = web.conn.execute("SELECT rootpage FROM sqlite_master WHERE name = 'geholt_belege'").fetchone()[0]
        groesse = web.conn.execute("PRAGMA page_size").fetchone()[0]
        with open(web.datei, "r+b") as datei:
            datei.seek((seite - 1) * groesse)
            datei.write(b"\xff" * groesse)
        web.conn.execute("PRAGMA shrink_memory")
    aus_kopie.zurueck()
    if not schaden:
        dc.steuerung().belege.clear()  # noch nie nachgesehen
    dc.geholtes_ueberschrieben()
    assert dc.offene_titel()


def test_frueherer_termin_behaelt_seinen_pruefungstag(qtbot, web, bereich, lager, monkeypatch):
    """Die Datei wurde auf den zweiten Tag umgestellt und noch einmal veröffentlicht: Vor dem Stoppen zählt auch der Tag des ersten Termins."""
    _zweiter(qtbot, web, bereich, lager, "2027-05-07")
    monkeypatch.setattr(dc, "_heute", lambda: datetime.date(2027, 5, 8))
    stand = dc.web_stand_lesen(desktop_web.einstellungen_lesen().adresse)
    assert "07.05.2027" in dc._pruefungen(stand, web.conn).gestern
    web.termine["termin_1"][0]["datum"] = NEU
    stand = dc.web_stand_lesen(desktop_web.einstellungen_lesen().adresse)
    assert not any(dc._pruefungen(stand, web.conn)[1:])


def test_umbenannte_datei_kennt_ihre_termine(qtbot, web, bereich, lager):
    """Die gemerkte Zuordnung hängt am Pfad, die Vergleichsbasis steht in der Datei."""
    _zweiter(qtbot, web, bereich, lager)
    desktop_web.zuordnung_vergessen(desktop_web.einstellungen_lesen().adresse, web.ansicht.aktueller_pfad)
    stand = dc.web_stand_lesen(desktop_web.einstellungen_lesen().adresse)
    assert dc._andere_termine(stand, None)[1] == []
    web.termine["termin_1"][0]["datum"] = NEU
    stand = dc.web_stand_lesen(desktop_web.einstellungen_lesen().adresse)
    assert dc._schema_im_web(web.ansicht.aktueller_pfad, dc._titel_hier(web.ansicht.aktueller_pfad), stand) == "termin_2"
    # Eine Datei, die keinen davon kennt, und ein anderer Titel: beides sind andere Termine.
    set_veranstaltung(web.conn, verein="Verein B", ort="", datum=NEU)
    for tabelle in ("web_basis", "web_eigen"):
        web.conn.execute(f"DELETE FROM {tabelle}")
    web.conn.commit()
    assert [t.schema for t in dc._andere_termine(stand, None)[1]] == ["termin_1", "termin_2"]

@pytest.mark.parametrize("weg", ["knopf", "frage", "nichts_mehr"])
def test_bericht_nennt_den_termin_und_wo_noch_etwas_ist(qtbot, tmp_path, web, bereich, lager, berichte, monkeypatch, weg):
    """UX-Nachprobe 28.12.2026: Der falsche Termin war geöffnet, das Holen fand nichts, und niemand sagte, wo die Ergebnisse sind."""
    import copy
    anderer = str(tmp_path / "anderer.sqlite")
    open(anderer, "wb").close()
    dc.terminliste_setzen([TerminInfo(anderer, "anderer.sqlite", "Verein B", None, "Dorf", NEU, 2, True)])
    meta, liste = copy.deepcopy(web.termine["termin_1"])
    web.termine["termin_7"] = (dict(meta, schema_name="termin_7", kennung=web.kennung("termin_7"), verein="Verein B", ort="Dorf",
                                    veroeffentlicht="2027-05-08T09:07:00", upload_kennung=None), liste)
    if weg != "nichts_mehr":
        web.eintragen("termin_7", "Alpha", 30, 20)
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    titel = dc.termin_titel("Verein B", "Dorf", NEU)
    assert dc.offene_termine() == ((), (titel,) if weg != "nichts_mehr" else ())
    geoeffnet = []
    bereich.ansicht.termin_gewuenscht.connect(lambda *a: geoeffnet.append(a))
    if weg == "knopf":
        monkeypatch.setattr(desktop_web.WebBerichtDialog, "exec", lambda d: berichte.append(d) or d.oeffnen_btn.click())
    _hole(qtbot, web, "frage" if weg == "frage" else "knopf")
    bericht, eigener = berichte[-1], dc.termin_titel("Musterverein", "Musterstadt", NEU)
    assert bericht.termin_zeile.text() == f"Geholt für: {eigener}"
    hinweis = bericht.anderswo_zeile.text_label.text()
    assert (titel in hinweis and "noch etwas zu holen" in hinweis) == (weg != "nichts_mehr")
    # Geht nach dem Holen das Stoppen oder Schließen weiter, kommt kein anderer Termin dazwischen.
    assert hasattr(bericht, "oeffnen_btn") == (weg == "knopf")
    assert "Die Ergebnisse stehen jetzt" not in bericht.text_feld.toPlainText()
    if weg == "knopf":
        assert bericht.oeffnen_btn.text() == "Termin vom 08.05.2027 öffnen…"
        qtbot.waitUntil(lambda: geoeffnet == [(anderer, "oeffnen")], timeout=3000)
    else:
        assert geoeffnet == []
