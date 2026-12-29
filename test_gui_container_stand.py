"""Web-Version auf diesem Rechner: Überblick, „Richter am Handy“, Vorbereiten-Fenster und Startfenster sagen in jeder Lage dasselbe
(UX-Test 27.12.2026). Mit der Podman-Attrappe und den Helfern aus test_gui_container."""

# ruff: noqa: F811 - die Fixtures aus test_gui_container heißen wie die Argumente der Tests

from __future__ import annotations

import json
import os
import re
import socket
import sqlite3
from contextlib import closing
from datetime import date, timedelta

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QPushButton

import app
import container_verwaltung as cw
import container_voraussetzungen as cv
import container_weg
import db_web_basis
import desktop_container as dc
import desktop_start
import desktop_verwaltung
import desktop_web
import version
import web_beleg
from container_attrappe import FINGERABDRUCK
from container_podman import ContainerFehler
from db import eintragen_ergebnis, init_db, set_veranstaltung, setze_skizze, skizzen_spalten, tausche_startnummern
from db_sync import ImportBericht, bericht_gesehen
from db_termine import TerminInfo
from desktop_dialoge_termin import SicherungErstellenDialog
from desktop_richter_handy import RichterHandyAnsicht, VorbereitenDialog
from desktop_ueberblick import UeberblickAnsicht
from desktop_verwaltung import DatensicherungTab
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _teilnehmer_anlegen
from test_gui_container import (  # noqa: F401 - die Fixtures
    TAG, ZWEITE, _dialoge, _gehoert, _laufen_lassen, _mit_termin, _termin_stand, alte_mehr, bereich, einrichten, fenster, fertig, gestoppt,
    knoepfe_sichtbar, lager, laeuft, schliessen, schritte, stand, stoppen, tag, vorbereitet)

HEUTE = date.fromisoformat(TAG)
KOENNEN = re.compile(r"Die Richter können (weiter |am Handy )?eintragen")
FEHLT = "Es fehlt noch: Termin veröffentlichen"


def _termin_info(pfad, verein, datum) -> TerminInfo:
    return TerminInfo(pfad, os.path.basename(pfad), verein, None, "", datum, 1, True)


def _datei(tmp_path, name, verein, datum) -> str:
    pfad = str(tmp_path / f"{name}.sqlite")
    conn = init_db(pfad)
    set_veranstaltung(conn, verein=verein, ort="", datum=datum)
    conn.close()
    return pfad


def _liste(*termine) -> None:
    """(Datei, Verein, Datum) stehen im Startfenster."""
    dc.terminliste_setzen([_termin_info(*t) for t in termine])


def _web(lager, datum: str, web: int, schema="termin_1", verein="HSV Muster") -> str:
    return json.dumps({"schema": schema, "verein": verein, "ort": "", "datum": datum, "summe": "aa", "web": web}) + "\n"


def _lesen(qtbot, bereich):
    s = bereich.steuerung
    s.kopf_pause = float("-inf")
    s.pruefen()
    fertig(qtbot, bereich)


# --- Überall dasselbe ----------------------------------------------------------------------------

@pytest.mark.parametrize("zustand", ["laeuft", "gestoppt", "maschine aus", "nur adresse", "nur adresse, aus"])
def test_alle_fenster_sagen_dasselbe(qtbot, termin, bereich, lager, monkeypatch, zustand):
    """Veröffentlicht? Aus? Etwas zu holen? In Ansicht, Vorbereiten-Fenster, Überblick und Startfenster dieselbe Antwort."""
    conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    _gehoert(bereich)
    s = bereich.steuerung
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    if zustand in ("gestoppt", "maschine aus"):
        s.handeln("x", lambda v: v.stoppen())
        fertig(qtbot, bereich)
        lager.podman.maschinen[0]["Running"] = zustand == "gestoppt"
    aus, falsch = zustand not in ("laeuft", "nur adresse"), []
    for datum in (HEUTE, HEUTE - timedelta(days=1), HEUTE + timedelta(days=10)):
        set_veranstaltung(conn, verein="HSV Muster", ort="", datum=datum.isoformat())
        _liste((pfad, "HSV Muster", datum.isoformat()))
        for web in (None, 0, 2):  # nicht veröffentlicht, nichts eingetragen, nicht geholt
            summe = f"s{web}"
            lager.stand_text = "77\n" + ("" if web is None else _web(lager, datum.isoformat(), web).replace('"aa"', f'"{summe}"'))
            gesehen = ("77", [] if web is None else [cw.TerminStand("termin_1", f"HSV Muster, {datum:%d.%m.%Y}", summe, web)])
            if web is None:
                desktop_web.zuordnung_vergessen(dc.rahmen().adresse, pfad)
            else:
                _gehoert(bereich)
            _lesen(qtbot, bereich)
            if zustand.startswith("nur adresse"):  # das Programm ist gerade erst geöffnet
                s.lage, s.antwortet = None, not aus
            dc._gesehen_merken(gesehen)
            dc._merken("geholt/77/termin_1", None)
            if web == 0:
                dc._merken("endstand", "x")
                dc.web_stand_merken(gesehen, "termin_1")
            u, ohne = bereich.umfeld(), dc.umfeld(pfad=None)
            oben, fenster = container_weg.gesamtstand(s.lage, u), container_weg.gesamtstand(s.lage, ohne)
            ueberblick, kasten = dc.ueberblick_hinweise(datum), dc.start_kasten()
            texte = {"Ansicht": f"{oben.titel} {oben.text}", "Vorbereiten": f"{fenster.titel} {fenster.text}",
                     "Startfenster": f"{kasten.titel} {kasten.text}", "Überblick": " ".join(f"{h.titel} {h.text}" for h in ueberblick)}
            aktionen = {"Ansicht": oben.aktion, "Vorbereiten": fenster.aktion, "Startfenster": kasten.auswahl,
                        "Überblick": [h.auswahl for h in ueberblick]}
            if datum < HEUTE and web is None:
                continue  # ohne geöffneten Termin weiß das Programm nicht, dass es um diesen geht
            regeln = {
                "Eintragen geht nie, solange sie aus oder der Termin nicht veröffentlicht ist":
                    not (aus or web is None) or not any(KOENNEN.search(t) for t in texte.values()),
                "„Bereit“ nur mit veröffentlichtem Termin": web is not None or not any(
                    re.search(r"\bBereit\b|bereit für|vorbereitet\b|genügt „Starten“", t) for t in texte.values()),
                "Fehlt der Termin, steht es überall": web is not None or aus and datum == HEUTE or all("eröffentlichen" in t for t in texte.values()),
                "Am Prüfungstag aus: überall nur „Starten“": not (aus and datum == HEUTE) or (
                    [oben.aktion, fenster.aktion, kasten.auswahl, *(h.auswahl for h in ueberblick if h.vorn)] == ["starten"] * 4),
                # Am Prüfungstag geht „Starten“ vor.
                "Nicht geholt steht überall": web != 2 or aus and datum == HEUTE or (
                    all("nicht geholt" in t for t in texte.values()) and "holen" in aktionen["Überblick"] and oben.aktion == kasten.auswahl == "holen"),
                "Nicht geholt steht sonst nirgends": web == 2 or not any("nicht geholt" in t for t in texte.values()),
                "Veröffentlichen raten alle oder keiner": len({"veroeffentlichen" in a if isinstance(a, list) else a == "veroeffentlichen"
                                                              for a in aktionen.values()}) == 1,
            }
            falsch += [f"{zustand}, Tag {(datum - HEUTE).days:+d}, web {web}: {regel}\n  {texte}\n  {aktionen}" for regel, ok in regeln.items() if not ok]
    assert not falsch, "\n".join(falsch)


BEREIT = re.compile(r"\b[Bb]ereit für|vorbereitet\b|genügt „Starten“")
STOPPEN = re.compile(r"(?<!Ist sie fertig, )kannst du (sie|die Web-Version)\b[^.]*\bstoppen|nicht mehr gebraucht|Rat: stoppen")
AKTUALISIEREN = re.compile(r"Bitte vor der Prüfung aktualisieren|Web-Version aktualisieren")
LAGEN = ("laeuft", "gestoppt", "maschine aus", "nur adresse", "nur adresse, aus", "ungeprueft", "stumm", "stumm, aus", "port belegt", "zwei staende",
         "podman weg", "konten unklar", "ergebnisse unklar", "alt laeuft", "alt gestoppt", "neuer")
BLOCKIERT = {"port belegt": "Der Anschluss ist belegt", "zwei staende": "Zwei Stände", "podman weg": "eingerichtet", "stumm": "Podman",
             "stumm, aus": "Unklar", "konten unklar": "Unklar"}
VEREIN_B = "Verein B, {:%d.%m.%Y}"


def _lagen(qtbot, bereich, lager) -> dict[str, tuple]:
    """Name -> (Lage, meldet sich die Adresse?), aus echten Abläufen mit der Attrappe abgeleitet."""
    s, R = bereich.steuerung, dc.replace
    laeuft_ = s.lage
    s.handeln("x", lambda v: v.stoppen())
    fertig(qtbot, bereich)
    aus = s.lage
    lager.podman.maschinen[0]["Running"] = False
    s.pruefen()
    fertig(qtbot, bereich)
    maschine = s.lage
    lager.podman.maschinen[0]["Running"] = True
    stumm = R(aus, stand=None, fakten=R(aus.fakten, container_unklar=True), admins=None, richter=None)
    ohne_podman = R(aus.fakten, podman_pfad=None, podman_version=None, maschinen=[])
    belegt = [cv.Pruefpunkt("port", "Anschluss belegt", "fehlt", "Ein anderes Programm benutzt den Port.")]
    lagen = (
        (laeuft_, True), (aus, False), (maschine, False), (None, True), (None, False), (None, None), (stumm, True), (stumm, False), (R(aus, punkte=belegt), False),
        (R(aus, stand=R(aus.stand, konflikt=[aus.stand.generation])), False),
        (R(aus, stand=None, fakten=ohne_podman, punkte=dc._punkte(ohne_podman, dc.rahmen(), [])), False),
        (R(laeuft_, admins=None, richter=None), True), (laeuft_, True),
        (R(laeuft_, stand=R(laeuft_.stand, version="1.0.1", aktuell=False)), True), (R(aus, stand=R(aus.stand, version="1.0.1", aktuell=False)), False),
        (R(aus, stand=R(aus.stand, version="99.0.1", aktuell=False, neuer_als_programm=True)), False))
    return dict(zip(LAGEN, lagen, strict=True))


def _setzen(s, name: str, lage, antwortet, stand_) -> None:
    """Als hätte das Programm genau das zuletzt gelesen."""
    ergebnisse = {"": stand_} if lage is not None and lage.zustand == "laeuft" and name != "ergebnisse unklar" else {}
    s.lage = lage and dc.replace(lage, ergebnisse=ergebnisse, antwortet=antwortet)
    s.antwortet, s.adresse_neu, s.kopf_von, s.kopf_pause, s.belege = antwortet, False, None, float("-inf"), {}
    dc._merken("eigener", {"alt": "1.0.1", "neuer": "99.0.1"}.get(name.split()[0], version.VERSION))
    dc._merken("vorbereitet", container_weg.Vorbereitet(version.VERSION, "01.11.2026", True, 2, True, True).als_text())
    dc._gesehen_merken(stand_)
    dc._merken("endstand", "x")
    for t in stand_[1]:
        if not t.web_aenderungen:
            dc._geholt_merken(stand_[0], t.schema, t.pruefsumme, s.termin_pfad)


def _sagen(lage, datum) -> tuple[dict[str, str], dict[str, list[str]], dict[str, str]]:
    """(Texte, Aktionen, Urteil) je Fenster; das Urteil gibt es nur für Ansicht und Vorbereiten-Fenster."""
    s = dc.steuerung()
    oben, vor = (container_weg.gesamtstand(lage, u) for u in (dc.umfeld(s.termin_conn, s.termin_pfad), dc.umfeld(pfad=None)))
    ueberblick, kasten = dc.ueberblick_hinweise(datum), dc.start_kasten()
    return ({"Ansicht": f"{oben.titel}. {oben.text}", "Vorbereiten": f"{vor.titel}. {vor.text}", "Überblick": " ".join(f"{h.titel}. {h.text}." for h in ueberblick),
             "Startfenster": f"{kasten.titel}. {kasten.text}."},
            {"Ansicht": [oben.aktion], "Vorbereiten": [vor.aktion], "Überblick": [h.auswahl for h in ueberblick], "Startfenster": [kasten.auswahl]},
            {"Überblick": oben.art, "Startfenster": vor.art})


def _schilder(lage) -> dict[str, tuple[str, str]]:
    """(Titel, Schild daneben) in Ansicht und Vorbereiten-Fenster."""
    s, ergebnis = dc.steuerung(), {}
    for wo, u in (("Ansicht", dc.umfeld(s.termin_conn, s.termin_pfad)), ("Vorbereiten", dc.umfeld(pfad=None))):
        oben = container_weg.gesamtstand(lage, u)
        ergebnis[wo] = (oben.titel, container_weg.schild(oben, lage, u)[0])
    return ergebnis


FAELLE = ("nein", "ja", "geaendert", "ungeholt", "anderer heute", "liste heute", "nein, liste heute", "anderer ohne datum", "zwei am tag")


@pytest.mark.parametrize("name", LAGEN)
def test_alle_fenster_sagen_dasselbe_in_jeder_lage(qtbot, tmp_path, termin, bereich, lager, monkeypatch, name):
    """Auch blockiert, mit älterer Web-Version, seitdem geändert, mit anderen Terminen, ohne Datum und mit zweien am selben Tag."""
    conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    _gehoert(bereich)
    s = bereich.steuerung
    lage0, antwortet = _lagen(qtbot, bereich, lager)[name]
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    pfad_b, falsch = str(tmp_path / "b.sqlite"), []
    vielleicht_an, aus = antwortet is not False, antwortet is False
    for tage in (-30, -1, 0, 10, None):
        datum = None if tage is None else HEUTE + timedelta(days=tage)
        iso = datum.isoformat() if datum else ""
        set_veranstaltung(conn, verein="HSV Muster", ort="", datum=iso)
        for fall in FAELLE:
            if fall == "zwei am tag" and datum is None or fall == "nein, liste heute" and tage == 0:
                continue
            nein, b_heute = fall.startswith("nein"), fall.endswith("liste heute")
            _liste((pfad, "HSV Muster", iso), *([(pfad_b, "Verein B", TAG if b_heute else iso)] if b_heute or fall == "zwei am tag" else []))
            web = [] if nein else [cw.TerminStand("termin_1", f"HSV Muster, {datum:%d.%m.%Y}" if datum else "HSV Muster", *(
                ("neu", 2) if fall == "ungeholt" else ("s", 0)))]
            web += {"anderer heute": [cw.TerminStand("termin_9", VEREIN_B.format(HEUTE), "q", 0)],
                    "anderer ohne datum": [cw.TerminStand("termin_9", "Verein B", "q", 0)]}.get(fall, [])
            (desktop_web.zuordnung_vergessen(dc.rahmen().adresse, pfad) if nein else _gehoert(bereich))
            _setzen(s, name, lage0, antwortet, ("77", web))
            dc.web_stand_merken(("77", web), "termin_1", nur_ohne_eintraege=True)  # gerade veröffentlicht
            _setzen(s, name, lage0, antwortet, ("77", web))
            neu = _teilnehmer_anlegen(conn, nachname="Nachmeldung", startnummer=77) if fall == "geaendert" else None
            texte, aktionen, urteil = _sagen(s.lage, datum)
            schilder = _schilder(s.lage)
            if neu is not None:
                conn.execute("DELETE FROM teilnehmer WHERE id = ?", (neu,))
                conn.commit()
            unbekannt = datum is None or fall == "anderer ohne datum" or name == "ergebnisse unklar"
            heute = tage in (0, -1) or fall == "anderer heute" or b_heute or unbekannt
            voraus, geht = tage is not None and tage >= 0, name in ("laeuft", "nur adresse", "gestoppt", "maschine aus", "nur adresse, aus")
            antwortet_sicher = name in ("laeuft", "nur adresse", "stumm", "alt laeuft")
            anderer_heute = (fall == "anderer heute" or b_heute) and tage != 0
            regeln = {
                "„Bereit“ sagt nur, wer auch oben „bereit“ sagt (vor dem Lesen: zuletzt bereit)": all(
                    urteil[f] in ("bereit", "ruhig") or not BEREIT.search(texte[f]) or fall == "ungeholt" and "nicht geholt" in texte[f]
                    for f in urteil),
                "Blockiert: niemand sagt „bereit“, und der Grund steht überall": name not in BLOCKIERT or tage != 10 or fall not in ("ja", "geaendert", "nein") or (
                    not any(BEREIT.search(t) for t in texte.values()) and all(BLOCKIERT[name] in t for t in texte.values())),
                "Vielleicht ist heute Prüfung: kein Rat zum Stoppen": not (vielleicht_an and heute) or (
                    not any(STOPPEN.search(t) for t in texte.values()) and not any("stoppen" in a for a in aktionen.values())),
                "Vielleicht ist heute Prüfung: kein Rat zum Aktualisieren": not (vielleicht_an and heute) or not name.startswith("alt") or (
                    not any(AKTUALISIEREN.search(t) for t in texte.values()) and not any("aktualisieren" in a for a in aktionen.values())),
                "Seitdem geändert: steht überall und vor „nicht hier eintippen“": fall != "geaendert" or not (
                    (voraus or tage is None) and geht or tage == 0 and antwortet_sicher) or aus and tage == 0 or all(
                    "noch einmal veröffentlichen" in t and "seitdem alle" not in t for t in texte.values()) and all("veroeffentlichen" in a for a in aktionen.values()),
                "Zwei am selben Tag: der fehlende steht mit Namen da": fall != "zwei am tag" or not voraus or not geht or aus and tage == 0 or all(
                    VEREIN_B.format(datum) in t for t in texte.values()),
                "Heute ist ein anderer dran: Das sagt auch der Überblick": not anderer_heute or not (geht or antwortet_sicher) or (
                    "in einem anderen Termin" in texte["Ansicht"] and "in einem anderen Termin" in texte["Überblick"]),
                "Heute ist ein anderer dran: In diesen tippt niemand doppelt": not anderer_heute or "hier eintippen" not in texte["Überblick"],
                "Heute, sie antwortet, der Termin fehlt: Das steht überall, mit Knopf": tage != 0 or fall != "nein" or not antwortet_sicher or all(
                    "eröffentlich" in t for t in texte.values()) and all("veroeffentlichen" in a for a in aktionen.values()),
                "Nicht geholt: steht überall": fall != "ungeholt" or not (geht or antwortet_sicher) or aus and tage == 0 or all(
                    re.search("[Nn]icht geholt", t) for t in texte.values()),
                "Nicht geholt und ohne Datum: Auch das Vorbereiten-Fenster bietet das Holen an": fall != "ungeholt" or tage is not None or not geht or (
                    "nicht geholt" in schilder["Vorbereiten"][0] and aktionen["Vorbereiten"] == aktionen["Startfenster"] == ["holen"]),
                "Nicht geholt, kommender Termin: Er bleibt „bereit“": fall != "ungeholt" or tage != 10 or name != "gestoppt" or (
                    schilder["Vorbereiten"][0] == container_weg.BEREIT),
                "Neben „nicht geholt“ steht nicht „noch nicht bereit“": not any(
                    "nicht geholt" in titel and text == "noch nicht bereit" for titel, text in schilder.values()),
                "Der Hinweis auf Podman steht je Fenster einmal": not any(t.count("antwortet gerade nicht") > 1 for t in texte.values()),
                "Ohne Datum veröffentlicht: niemand sagt, das Veröffentlichen fehle": tage is not None or fall not in ("ja", "anderer ohne datum") or not any(
                    "Termin veröffentlichen" in t for t in texte.values()),
                "Ein fremder Termin ohne Datum macht nichts „bereit“": tage != -30 or fall != "anderer ohne datum" or not any(
                    BEREIT.search(t) or "der Termin ist veröffentlicht" in t for t in texte.values()),
                "Eintragen geht nur, wenn sie läuft und veröffentlicht ist": not (aus or fall == "nein") or not any(
                    KOENNEN.search(re.sub(r"[^.]*(So können|vielleicht|Unklar)[^.]*\.", "", t)) for t in texte.values()),
            }
            falsch += [f"{name}, Tag {tage}, {fall}: {regel}\n  {texte}\n  {aktionen}" for regel, ok in regeln.items() if not ok]
    assert not falsch, f"{len(falsch)} Widersprüche\n" + "\n".join(falsch)


@pytest.mark.parametrize("name", LAGEN)
def test_kein_knopf_des_ueberblicks_bleibt_wortlos(qtbot, termin, bereich, lager, monkeypatch, name):
    """Was der Überblick anbietet, geschieht auch, oder die Ansicht sagt, warum nicht. Was dort der Hauptknopf ist, geschieht immer (Prüfung 10)."""
    conn, pfad = termin
    vorbereitet(qtbot, bereich, lager)
    _gehoert(bereich)
    s = bereich.steuerung
    lage0, antwortet = _lagen(qtbot, bereich, lager)[name]
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    bereich.window().show()
    getan, falsch = [], []
    monkeypatch.setattr(bereich, "_tun", getan.append)
    monkeypatch.setattr(s, "pruefen", lambda *_a, **_k: getan.append("pruefen"))
    status = bereich.ansicht.status_label
    for tage in (-1, 0, 10, None):
        datum = None if tage is None else HEUTE + timedelta(days=tage)
        set_veranstaltung(conn, verein="HSV Muster", ort="", datum=datum.isoformat() if datum else "")
        _liste((pfad, "HSV Muster", datum.isoformat() if datum else ""))
        titel = f"HSV Muster, {datum:%d.%m.%Y}" if datum else "HSV Muster"
        for fall in ("nein", "ja", "geaendert", "ungeholt"):
            web = [] if fall == "nein" else [cw.TerminStand("termin_1", titel, *(("neu", 2) if fall == "ungeholt" else ("s", 0)))]
            (desktop_web.zuordnung_vergessen(dc.rahmen().adresse, pfad) if fall == "nein" else _gehoert(bereich))
            _setzen(s, name, lage0, antwortet, ("77", web))
            dc.web_stand_merken(("77", web), "termin_1", nur_ohne_eintraege=True)
            _setzen(s, name, lage0, antwortet, ("77", web))
            neu = _teilnehmer_anlegen(conn, nachname="Nachmeldung", startnummer=77) if fall == "geaendert" else None
            haupt = container_weg.gesamtstand(s.lage, bereich.umfeld()).aktion
            angeboten = {h.auswahl for h in dc.ueberblick_hinweise(datum)}
            for auswahl in ("starten", "veroeffentlichen", "holen"):
                getan.clear()
                status.setText("")
                bereich.ausfuehren(auswahl)
                bereich._wunsch_erfuellen()
                bereich._wunsch = ""
                if not getan and not status.text() or auswahl in angeboten and s.lage is not None and auswahl == haupt and getan != [auswahl]:
                    falsch.append(f"{name}, Tag {tage}, {fall}: „{auswahl}“ -> {getan}, „{status.text()}“ (Hauptknopf {haupt}, angeboten {angeboten})")
            if neu is not None:
                conn.execute("DELETE FROM teilnehmer WHERE id = ?", (neu,))
                conn.commit()
    assert not falsch, "\n".join(falsch)


@pytest.mark.parametrize("laeuft_", [True, False], ids=["laeuft", "aus"])
def test_termin_ohne_datum_geschlossen_und_geaendert(qtbot, termin, bereich, lager, laeuft_):
    """Prüfung 10, R1: Vorbereiten- und Startfenster sagten „bereit“, obwohl eine Nachmeldung noch fehlte. Beide öffnen die richtige Datei."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="")
    vorbereitet(qtbot, bereich, lager)
    _gehoert(bereich)
    s, web = bereich.steuerung, ("77", [cw.TerminStand("termin_1", "HSV Muster", "s", 0)])
    _setzen(s, "x", _lagen(qtbot, bereich, lager)["laeuft" if laeuft_ else "gestoppt"][0], laeuft_, web)
    dc.web_stand_merken(web, "termin_1", nur_ohne_eintraege=True)
    _teilnehmer_anlegen(conn, nachname="Nachmeldung", startnummer=77)
    s.kopf_von, s.kopf_pause = None, float("-inf")
    bereich.aktualisieren()
    dc.termin_setzen(None)  # geschlossen
    _liste((pfad, "HSV Muster", ""))
    u, kasten = dc.umfeld(pfad=None), dc.start_kasten()
    oben = container_weg.gesamtstand(s.lage, u)
    assert (oben.titel, oben.knopf) == (container_weg.NOCH_EINMAL, container_weg.OEFFNEN_UND_VEROEFFENTLICHEN)
    assert "„HSV Muster“" in oben.text and (kasten.titel, kasten.auswahl) == (container_weg.NOCH_EINMAL, "veroeffentlichen")
    assert os.path.normcase(dc.datei_fuer("veroeffentlichen", u)) == os.path.normcase(os.path.abspath(pfad))


def test_ohne_datum_frisch_gestartet(qtbot, termin, bereich, lager):
    """Testumgebung 27.12.2026: Startfenster und Überblick sagten „aus“, obwohl die Web-Version lief und zwei Ergebnisse nicht geholt waren.
    Vor dem Nachsehen behaupten beide nichts, danach nennen sie, was zu holen ist."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="")
    vorbereitet(qtbot, bereich, lager)
    s = bereich.steuerung
    _setzen(s, "x", None, None, ("77", [cw.TerminStand("termin_1", "HSV Muster", "s", 0)]))
    dc.web_beleg.beleg_eintragen(conn, "77", "termin_1", "s")  # die Datei selbst belegt es
    s.abweichung = ""
    _liste((pfad, "HSV Muster", ""))

    def texte():
        s.kopf_von, s.kopf_pause = None, float("-inf")
        geoeffnet = [f"{h.titel} {h.text}" for h in dc.ueberblick_hinweise(None)]
        dc.termin_setzen(None)
        kasten = dc.start_kasten()
        dc.termin_setzen(pfad, bereich.ansicht, conn)
        return kasten, " ".join([*geoeffnet, kasten.titel, kasten.text])

    kasten, alles = texte()
    assert "noch nicht geprüft" in kasten.text and "ist aus" not in alles and "noch aus" not in alles, alles
    s._nachgesehen_merken(True, "", None)  # sie meldet sich
    s._ergebnisse_uebernehmen((dc._gesehen(), ("77", [cw.TerminStand("termin_1", "HSV Muster", "neu", 2)])))
    kasten, alles = texte()
    assert "nicht geholt" in kasten.titel and kasten.auswahl == "holen" and "ist aus" not in alles and "HSV Muster" in kasten.text, alles


# --- K1/K2: Vorbereiten-Fenster ------------------------------------------------------------------

@pytest.fixture
def dialog(qtbot, lager, monkeypatch):
    _dialoge(lager, monkeypatch)
    dialog = VorbereitenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog


def test_vorbereiten_fenster_am_pruefungstag(qtbot, tmp_path, dialog, lager, monkeypatch):
    """Ohne geöffneten Termin erkennt es den Prüfungstag aus der Terminliste, und nach „Starten“ ist noch nichts „bereit“."""
    pfad = _datei(tmp_path, "heute", "HSV Muster", TAG)
    b = dialog.ansicht.container
    vorbereitet(qtbot, b, lager)
    dc._probiert_merken(True)
    stoppen(qtbot, b)
    _liste((pfad, "HSV Muster", TAG), (_datei(tmp_path, "alt", "HSV Muster", "2026-01-10"), "HSV Muster", "2026-01-10"))
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    assert dialog.ansicht.kopf.titel_label.text() == "Web-Version vorbereiten"
    b.aktualisieren()
    # UX-Nachprobe 28.12.2026: Am Prüfungstag hieß es weiter „vorbereiten – Einmal zu Hause“.
    assert dialog.ansicht.kopf.titel_label.text() == "Web-Version für die Richter" and "zu Hause" not in dialog.ansicht.kopf.unterzeile_label.text()
    assert "vorbereiten" not in dialog.windowTitle()
    assert stand(b) == "Die Web-Version ist aus" and b.haupt_btn.text() == "Starten"
    b.haupt_btn.click()
    fertig(qtbot, b)
    assert laeuft(b) and stand(b) == FEHLT and b.schild.text() == "noch nicht bereit"
    assert b.haupt_btn.text() == container_weg.OEFFNEN_UND_VEROEFFENTLICHEN and "erst am Prüfungsort" not in b.stand_text.text()
    b.haupt_btn.click()
    assert dialog.gewuenscht == (os.path.abspath(pfad), "veroeffentlichen") and dialog.result() == VorbereitenDialog.Accepted


def test_vorbereiten_fenster_ohne_eindeutige_datei(qtbot, tmp_path, dialog, lager):
    """Zwei Termine am selben Tag: nicht raten, sondern sagen, was zu tun ist."""
    b = dialog.ansicht.container
    vorbereitet(qtbot, b, lager)
    dc._probiert_merken(True)
    bald = (dc._heute() + timedelta(days=9)).isoformat()
    _liste(*((_datei(tmp_path, n, n, bald), n, bald) for n in ("A", "B")))
    b.aktualisieren()
    b.haupt_btn.click()
    assert dialog.gewuenscht == ("", "") and dialog.isVisible()
    assert lager.meldungen[-1].windowTitle() == "Termin öffnen" and f"{date.fromisoformat(bald):%d.%m.%Y}" in lager.meldungen[-1].textfeld.toPlainText()


def test_fehlende_startnummern_schon_beim_vorbereiten(qtbot, termin, bereich, lager):
    conn, _pfad = termin
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=(dc._heute() + timedelta(days=9)).isoformat())
    _teilnehmer_anlegen(conn, startnummer=None)
    bereich.steuerung.kopf_pause = float("-inf")
    bereich.aktualisieren()
    assert stand(bereich) == FEHLT and "1 Start hat noch keine Startnummer" in bereich.stand_text.text()
    assert "Startnummer" in dc.ueberblick_hinweise(dc.pruefungsdatum(conn))[0].text


# --- K3: Startfenster ----------------------------------------------------------------------------

@pytest.fixture
def start(qtbot, tmp_path, lager, monkeypatch):
    """Startfenster mit dem Termin von heute in der zweiten Zeile."""
    _dialoge(lager, monkeypatch)
    heute = dc._heute()
    termine = [_termin_info(_datei(tmp_path, name, name, tag.isoformat()), name, tag.isoformat())
               for name, tag in (("Später", heute + timedelta(days=60)), ("Heutiger", heute), ("Alt", heute - timedelta(days=200)))]
    monkeypatch.setattr(desktop_start, "liste_termine", lambda *_a: termine)

    def oeffnen():
        fenster = desktop_start.StartDialog()
        qtbot.addWidget(fenster)
        return fenster

    return oeffnen, termine


def test_startfenster_markiert_den_termin_von_heute(qtbot, start):
    oeffnen, termine = start
    fenster = oeffnen()
    zellen = [fenster.tabelle.item(zeile, 0).text() for zeile in range(3)]
    assert [z.endswith(" · heute") for z in zellen] == [False, True, False]
    assert fenster._ausgewaehlter_termin().verein == "Heutiger"
    fenster.tabelle.selectRow(0)  # selbst gewählt: bleibt, auch wenn die Liste neu gelesen wird
    fenster._aktualisieren()
    assert fenster._ausgewaehlter_termin().verein == "Später"
    termine[1].datum = termine[0].datum
    assert oeffnen()._ausgewaehlter_termin().verein == "Später" and not oeffnen().tabelle.item(1, 0).text().endswith("heute")


def test_startfenster_kasten_folgt_dem_stand(qtbot, start, lager, monkeypatch):
    oeffnen, termine = start
    fenster = oeffnen()
    assert fenster.web_titel.text() == "Richter tragen am Handy ein?"
    dc._merken("eigener", version.VERSION)
    fenster._web_karte_fuellen()
    assert fenster.web_text.text() == "Ob sie schon läuft, ist noch nicht geprüft." and fenster.web_btn.text() == "Ansehen…"
    dc._merken("vorbereitet", container_weg.Vorbereitet(version.VERSION, "01.12.2026", True, 2, True, True).als_text())
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(dc.rahmen().adresse, "admin", FINGERABDRUCK))
    dc.steuerung().antwortet = False
    fenster._web_karte_fuellen()
    assert fenster.web_titel.text() == "Heute ist Prüfung: Web-Version starten" and fenster.web_btn.text() == "Termin öffnen und starten…"
    fenster.web_btn.click()
    assert fenster.pfad == termine[1].pfad and fenster.result() == desktop_start.QDialog.Accepted
    assert dc.steuerung().ziel == (os.path.abspath(termine[1].pfad), "starten")  # nach dem Öffnen geht es dort gleich weiter
    assert dc.ziel_nehmen(termine[0].pfad) == ""  # nur für die Datei, für die es gedacht war
    dc.ziel_setzen(termine[1].pfad, "starten")
    assert dc.ziel_nehmen(termine[1].pfad) == "starten" and dc.ziel_nehmen(termine[1].pfad) == ""
    # Der nächste ist erst in 60 Tagen: fehlt nur das Veröffentlichen, führt der Knopf dorthin, danach ist es „vorbereitet“.
    del termine[1]
    fenster = oeffnen()
    assert "nachsehen, ob der Termin veröffentlicht ist" in fenster.web_text.text()  # noch nie gelesen, was im Web steht
    dc._gesehen_merken(("77", []))
    fenster._web_karte_fuellen()
    assert fenster.web_titel.text() == FEHLT and fenster.web_btn.text() == container_weg.OEFFNEN_UND_VEROEFFENTLICHEN
    bald = date.fromisoformat(termine[0].datum)
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"Später, {bald:%d.%m.%Y}", "aa", 0)]))
    fenster._web_karte_fuellen()
    assert fenster.web_titel.text() == "Web-Version ist bereit für den Prüfungstag" and "genügt „Starten“" in fenster.web_text.text()
    assert not lager.podman.aufrufe


def test_vom_startfenster_bis_zum_laufenden_termin(qtbot, tmp_path, fenster, lager, monkeypatch):
    """„Termin öffnen und starten…“ hält, was der Knopf sagt: Der Termin geht auf, und die Web-Version läuft."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    vorbereitet(qtbot, fenster.rahmen.ansicht("web").container, lager)
    stoppen(qtbot, fenster.rahmen.ansicht("web").container)
    pfad = _datei(tmp_path, "heute", "Heutiger", dc._heute().isoformat())
    dc.ziel_setzen(pfad, "starten")
    fenster._termin_austauschen(pfad)
    fenster.nach_dem_oeffnen()
    qtbot.waitUntil(lambda: fenster.rahmen.aktueller_schluessel() == "web")
    b = fenster.rahmen.ansicht("web").container
    qtbot.waitUntil(lambda: dc.steuerung().auftrag is None and laeuft(b), timeout=15000)
    fertig(qtbot, b)
    assert fenster.pfad == pfad and stand(b) == FEHLT


# --- K4: Starten bleibt erreichbar ---------------------------------------------------------------

@pytest.mark.parametrize("tage", [0, 1, 5])
def test_gestoppt_ist_starten_immer_da(qtbot, tag, bereich, lager, monkeypatch, tage):
    """Auch wenn unklar ist, ob alles geholt ist: im Schritt und unter „Mehr“."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    dc._merken("endstand", None)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE + timedelta(days=tage))
    bereich.aktualisieren()
    QApplication.processEvents()
    assert stand(bereich) == "Die Web-Version ist aus" and "Starten" in knoepfe_sichtbar(bereich) and bereich.starten_btn.isEnabled()
    if tage:
        assert "nicht alles geholt" in bereich.stand_text.text()
    bereich.starten_btn.click()
    fertig(qtbot, bereich)
    assert laeuft(bereich) and not bereich.starten_btn.isEnabled()


# --- K5/K7: Überblick ----------------------------------------------------------------------------

def _zeilen(ansicht) -> list[tuple[str, str]]:
    return [(z.titel_label.text(), next((k.text() for k in z.findChildren(QPushButton)), "")) for z in ansicht.zeilen]


def test_ueberblick_am_pruefungstag_warnt_vor_doppeltem_tippen(qtbot, tag, bereich, lager):
    conn, _pfad = tag
    _teilnehmer_anlegen(conn)
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    ansicht = UeberblickAnsicht(conn)
    qtbot.addWidget(ansicht)
    assert _zeilen(ansicht)[0] == ("Die Richter können am Handy eintragen", "Ansehen")
    assert "nicht zusätzlich hier eintippen" in ansicht.zeilen[0].erklaerung_label.text()
    _mit_termin(qtbot, bereich, lager, summe="neu")
    ansicht.auffrischen_falls_veraltet()
    assert _zeilen(ansicht)[0] == ("Ergebnisse der Richter sind noch nicht geholt", "Holen…")


@pytest.mark.parametrize("antwortet, liest", [(False, False), (None, False), (True, True)])
def test_ueberblick_ruft_podman_nur_wenn_sie_sich_meldet(qtbot, tag, bereich, lager, monkeypatch, antwortet, liest):
    """Wer nur den Überblick ansieht, weckt weder Podman noch WSL. Meldet sich die Web-Version, läuft es ohnehin."""
    conn, _pfad = tag
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    bereich.ansicht.hide()
    s = bereich.steuerung
    s.lage, s.antwortet, s.ergebnisse_zeit, s._probe_zeit = None, antwortet, float("-inf"), 0.0
    monkeypatch.setattr(dc, "_antwortet", lambda *_a: antwortet)
    monkeypatch.setattr(cv, "netz_lesen", lambda f, _r: f)
    monkeypatch.setattr(dc, "AUTOMATISCH", True)
    lager.stand_text = _termin_stand("neu")
    lager.podman.aufrufe.clear()
    ansicht = UeberblickAnsicht(conn)
    qtbot.addWidget(ansicht)
    ansicht.show()
    ansicht._web_uhr_abgelaufen()
    qtbot.waitUntil(lambda: not s._probt and not s._netz_laeuft and not s._liest, timeout=8000)
    assert bool(lager.podman.aufrufe) == liest
    assert not any(a[0] in ("start", "create", "run", "pull") or a[:2] in (("machine", "start"), ("machine", "init")) for a in lager.podman.aufrufe)
    assert (dc._gesehen()[1][0].pruefsumme == "neu") == liest


def test_knopf_im_ueberblick_startet_wirklich(qtbot, fenster, tag, lager, monkeypatch):
    """„Starten…“ öffnete vorher nur die Ansicht."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    b = fenster.rahmen.ansicht("web").container
    vorbereitet(qtbot, b, lager)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, b)
    _teilnehmer_anlegen(tag[0])
    assert fenster.rahmen.oeffnen("ueberblick")
    ansicht = fenster.ueberblick_ansicht
    ansicht.aktualisieren()
    assert _zeilen(ansicht)[0][1] == "Starten…"
    ansicht.zeilen[0].findChild(QPushButton).click()
    fertig(qtbot, b)
    qtbot.waitUntil(lambda: laeuft(b), timeout=15000)
    # Wer weggeht, bevor es so weit ist, bekommt nichts hinter seinem Rücken.
    assert fenster.rahmen.oeffnen("ueberblick")
    b.ausfuehren("veroeffentlichen")
    monkeypatch.setattr(desktop_web, "termin_veroeffentlichen", lambda *_a: pytest.fail("der Nutzer ist weitergegangen"))
    QApplication.processEvents()
    fertig(qtbot, b)
    assert not b._wunsch


def test_ueberblick_nach_dem_terminwechsel(qtbot, tmp_path, fenster, lager):
    """T1: „Zum Holen dessen Datei öffnen“ stand dort noch, als sie schon offen war."""
    dc._merken("eigener", version.VERSION)
    heute = dc._heute()
    pfad = _datei(tmp_path, "zweiter", "Verein B", heute.isoformat())
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(dc.rahmen().adresse, "admin", FINGERABDRUCK))
    desktop_web.zuordnung_speichern(dc.rahmen().adresse, pfad, "termin_2")
    dc._gesehen_merken(("77", [cw.TerminStand("termin_2", f"Verein B, {heute:%d.%m.%Y}", "aa", 3)]))
    dc.steuerung().antwortet = True
    fenster.show()
    fenster.ueberblick_ansicht.aktualisieren()
    assert "dessen Datei öffnen" in " ".join(z.erklaerung_label.text() for z in fenster.ueberblick_ansicht.zeilen)
    fenster._termin_austauschen(pfad)
    ansicht = fenster.ueberblick_ansicht
    assert "dessen Datei öffnen" not in " ".join(z.erklaerung_label.text() for z in ansicht.zeilen)
    assert ("Ergebnisse der Richter sind noch nicht geholt", "Holen…") in _zeilen(ansicht)


# --- K6/K14: Schließen ---------------------------------------------------------------------------

@pytest.mark.parametrize("wo", ["datei", "web", "liste"])
def test_schliessen_am_pruefungstag_nie_keine_pruefung(qtbot, tmp_path, fenster, termin, lager, monkeypatch, wo):
    """Heute ist Prüfung, veröffentlicht ist noch nichts: Der Rat „stoppen, gerade ist keine Prüfung“ wäre falsch."""
    _laufen_lassen(lager)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    if wo == "datei":
        set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum=TAG)
    elif wo == "web":
        lager.stand_text = "77\n" + _web(lager, TAG, 0, "termin_4", "Verein B")
    else:
        _liste((_datei(tmp_path, "b", "Verein B", TAG), "Verein B", TAG))
    dc.steuerung().kopf_pause = float("-inf")
    assert not schliessen(fenster)
    _titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert "keine Prüfung" not in text and "Rat: stoppen" not in text and "Heute ist" in text
    assert "Es fehlt: Termin veröffentlichen" in text.split("\n")[0] if wo != "web" else "noch nicht eintragen" not in text
    assert vorgabe == ("laufen" if wo == "web" else "abbrechen") and "können die Richter auch ohne" not in text


def test_schliessen_bei_stummem_podman(qtbot, fenster, lager, monkeypatch):
    """Antwortet Podman schon länger nicht, wartet das Programm nicht noch einmal. „Weiterarbeiten“ statt „Abbrechen“."""
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    b = fenster.rahmen.ansicht("web").container
    _dialoge(lager, monkeypatch)
    vorbereitet(qtbot, b, lager)
    lager.fakten.update(podman_version=None, podman_fehler="stumm")
    b.steuerung.pruefen()
    fertig(qtbot, b)
    gesagt = []
    monkeypatch.setattr(dc, "_wahl", lambda _p, titel, text, _k, abbrechen=True, **_kw: gesagt.append((titel, text, abbrechen)) or "abbrechen")
    monkeypatch.setattr(dc, "_verwaltung_kurz", lambda *_a, **_k: pytest.fail("noch einmal gewartet"))
    assert not schliessen(fenster)
    titel, text, abbrechen = gesagt[-1]
    assert titel == "Die Web-Version läuft noch" and "Sie läuft weiter, auch wenn du" in text and "können weiter" not in text and abbrechen == "Weiterarbeiten"
    monkeypatch.setattr(dc, "_wahl", lager.wahl)
    lager.antworten["Die Web-Version läuft noch"] = "beenden"


# --- K8: Stoppen nennt den richtigen Termin ------------------------------------------------------

def test_stoppen_bietet_den_richtigen_termin_an(qtbot, tmp_path, tag, bereich, lager):
    conn, _pfad = tag
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    lager.stand_text += _web(lager, "2026-10-03", 3, "termin_2", "Verein B")
    _lesen(qtbot, bereich)
    gewuenscht = []
    bereich.ansicht.termin_gewuenscht.connect(lambda *a: gewuenscht.append(a))
    stoppen(qtbot, bereich)
    _titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert knoepfe == ["stoppen"] and vorgabe == "abbrechen" and "Für Verein B, 03.10.2026" in text  # die Datei ist nicht bekannt
    datei = _datei(tmp_path, "b", "Verein B", "2026-10-03")
    _liste((datei, "Verein B", "2026-10-03"))
    lager.antworten["Web-Version stoppen"] = "oeffnen"
    stoppen(qtbot, bereich)
    _titel, text, knoepfe, vorgabe = lager.fragen[-1]
    assert knoepfe == ["stoppen", "oeffnen"] and vorgabe == "abbrechen" and "Im geöffneten Termin ist nichts zu holen" in text
    assert gewuenscht == [(os.path.abspath(datei), "oeffnen")] and laeuft(bereich)


def test_hauptknopf_oeffnet_den_anderen_termin_bei_stummem_podman(qtbot, tmp_path, tag, bereich, lager):
    """Heute ist Prüfung im Termin B, geöffnet ist A: Der Knopf unter „dessen Datei öffnen“ öffnet B, ob dort etwas zu holen ist oder nicht."""
    conn, _pfad = tag
    vorbereitet(qtbot, bereich, lager)
    heute, spaeter = dc._heute(), (dc._heute() + timedelta(days=30)).isoformat()
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=spaeter)
    _mit_termin(qtbot, bereich, lager, web=0)
    datei = _datei(tmp_path, "b", "Verein B", heute.isoformat())
    _liste((datei, "Verein B", heute.isoformat()))
    antwortet = dict(lager.fakten)
    for web in (3, 0):
        lager.stand_text = "77\n" + _web(lager, spaeter, 0) + _web(lager, heute.isoformat(), web, "termin_2", "Verein B")
        lager.fakten.update(podman_fehler="")
        lager.fakten.update(antwortet)
        _lesen(qtbot, bereich)
        for schema in ("termin_1", *(() if web else ("termin_2",))):
            dc.web_stand_merken(dc._gesehen(), schema)
        lager.fakten.update(podman_version=None, podman_fehler="hat nicht rechtzeitig geantwortet")
        _lesen(qtbot, bereich)
        assert "Podman" in bereich.stand_text.text() and bereich.stand_text.text().count("dessen Datei öffnen") == 1
        assert bereich.haupt_btn.text() == container_weg.TERMIN_OEFFNEN
        gewuenscht = []
        verbindung = bereich.ansicht.termin_gewuenscht.connect(lambda *a, ziel=gewuenscht: ziel.append(a))
        bereich.haupt_btn.click()
        bereich.ansicht.termin_gewuenscht.disconnect(verbindung)
        assert gewuenscht == [(os.path.abspath(datei), "oeffnen")], web


def test_der_gewuenschte_termin_geht_auf(qtbot, tmp_path, fenster, lager, monkeypatch):
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    datei = _datei(tmp_path, "b", "Verein B", "2026-10-03")
    fenster.rahmen.ansicht("web").termin_gewuenscht.emit(datei, "ansehen")
    qtbot.waitUntil(lambda: fenster.pfad == datei and fenster.rahmen.aktueller_schluessel() == "web")


def _alte_version(qtbot, bereich, lager, laeuft: bool):
    lager.podman.compose_projekt("shs-alt", laeuft=True, port=5443)
    lager.stand_text = _termin_stand("aa")
    adresse = f"https://{socket.gethostname()}:5443"
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "chef", FINGERABDRUCK))
    _gehoert(bereich, adresse)
    dc._merken("weg", "server")
    bereich.steuerung.pruefen()
    fertig(qtbot, bereich)
    if not laeuft:
        gruppe = bereich.steuerung.lage.alte[0][0]
        bereich.steuerung.handeln("x", lambda v: v.alte_stoppen(gruppe))
        fertig(qtbot, bereich)


def test_eine_gestoppte_alte_version_holen_endet_nicht_wortlos(qtbot, bereich, lager, monkeypatch):
    """T7: „Erst Ergebnisse holen…“ startet sie dafür, holt, und fragt danach ohne den Knopf noch einmal."""
    _alte_version(qtbot, bereich, lager, laeuft=False)
    geholt = []
    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", lambda *_a: geholt.append(lager.podman.zaehlen("start")) or True)
    lager.podman.aufrufe.clear()
    echt, fragen = lager.wahl, []

    def wahl(*a, **k):
        antwort = echt(*a, **k)
        fragen.append(lager.fragen[-1])
        lager.antworten["Alte Web-Version löschen"] = "abbrechen"
        return antwort

    monkeypatch.setattr(dc, "_wahl", wahl)
    lager.antworten["Alte Web-Version löschen"] = "holen"
    alte_mehr(bereich).aktion("Samt Daten löschen…").trigger()
    fertig(qtbot, bereich)
    assert len(geholt) == 1 and geholt[0] > 0 and [f[0] for f in fragen] == ["Alte Web-Version löschen"] * 2
    assert "holen" in fragen[0][2] and "holen" not in fragen[1][2]
    # Lässt sie sich nicht starten, steht der Grund bei der alten Web-Version, und nichts ist gelöscht.
    bereich.steuerung.gerade_geholt = ("", float("-inf"))
    gruppe = bereich.steuerung.lage.alte[0][0]
    bereich.steuerung.handeln("x", lambda v: v.alte_stoppen(gruppe))
    fertig(qtbot, bereich)
    lager.podman.stoerung[("start", "")] =ContainerFehler("Port 5443 ist belegt.")
    lager.antworten["Alte Web-Version löschen"] = "holen"
    alte_mehr(bereich).aktion("Samt Daten löschen…").trigger()
    fertig(qtbot, bereich)
    assert len(geholt) == 1 and "5443" in bereich.fehler_zeile.text() and bereich.fehler_zeile.isVisible() and lager.podman.volumes


# --- K9: Vor dem Löschen steht da, was verloren geht ---------------------------------------------

def _eintragung(nummer, name="Muster", schema="termin_1", **werte) -> str:
    return json.dumps({"schema": schema, "nummer": nummer, "nachname": name, "vorname": "Ina", "ergebnis": werte}) + "\n"


@pytest.mark.parametrize("alte", [False, True], ids=["eigene", "alte"])
def test_samt_daten_loeschen_nennt_die_eintragungen(qtbot, tag, bereich, lager, alte):
    conn, _pfad = tag
    kennung = _teilnehmer_anlegen(conn, nachname="Gleich", vorname="Ina", startnummer=1, disziplin="Trümmerfeld")
    eintragen_ergebnis(conn, kennung, "Trümmerfeld", 40, 30)
    if alte:
        _alte_version(qtbot, bereich, lager, laeuft=True)
        titel, oeffnen, nein = "Alte Web-Version löschen", lambda: alte_mehr(bereich).aktion("Samt Daten löschen…").trigger(), "bitte jetzt nicht löschen"
    else:
        vorbereitet(qtbot, bereich, lager)
        _mit_termin(qtbot, bereich, lager)
        titel, oeffnen, nein = "Web-Version entfernen", bereich.entfernen_btn.click, "bitte jetzt nicht entfernen"
    lager.eintragungen_text = _eintragung(1, "Gleich", suche_truemmerfeld=40, anzeige_truemmerfeld=30) + _eintragung(
        2, "Leer") + "".join(_eintragung(n, f"Start{n}", suche_truemmerfeld=n, anzeige_truemmerfeld=10) for n in range(3, 13))
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG)
    _teilnehmer_anlegen(conn, nachname="Offen", startnummer=20)
    lager.antworten[titel] = "daten"
    oeffnen()
    fertig(qtbot, bereich)
    erste, zweite = lager.fragen[-2:]
    assert erste[0] == titel and "Heute ist Prüfung" in erste[1] and nein in erste[1] and erste[3] == "abbrechen"
    assert zweite[0] == ZWEITE and zweite[2:] == (["ja"], "abbrechen")
    assert "- Nr. 3 Start3, Ina: Trümmerfeld 3/10" in zweite[1] and "… und 2 weitere" in zweite[1] and "Start12" not in zweite[1]
    assert "Gleich" not in zweite[1] and "Leer" not in zweite[1] and lager.podman.volumes  # abgebrochen: alles noch da
    lager.eintragungen_text = "kaputt"
    oeffnen()
    fertig(qtbot, bereich)
    assert "ließ sich nicht lesen" in lager.fragen[-1][1] and lager.podman.volumes
    lager.antworten[ZWEITE] = "ja"  # Löschen bleibt möglich
    oeffnen()
    fertig(qtbot, bereich)
    assert not lager.podman.volumes


def test_zweite_frage_nennt_einen_start_mit_anderer_skizze(qtbot, tag, bereich, lager):
    """Weicht nur die Position in der Skizze ab, ginge auch sie beim Löschen verloren."""
    conn, _pfad = tag
    spalte = skizzen_spalten("Trümmerfeld")[0]
    for nummer, name in ((1, "Gleich"), (2, "Anders")):
        kennung = _teilnehmer_anlegen(conn, nachname=name, vorname="Ina", startnummer=nummer, disziplin="Trümmerfeld")
        eintragen_ergebnis(conn, kennung, "Trümmerfeld", 40, 30)
        setze_skizze(conn, kennung, "Trümmerfeld", 1)
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    lager.eintragungen_text = "".join(
        _eintragung(nummer, name, suche_truemmerfeld=40, anzeige_truemmerfeld=30, **{spalte: feld})
        for nummer, name, feld in ((1, "Gleich", 1), (2, "Anders", 2)))
    lager.antworten["Web-Version entfernen"] = "daten"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    titel, text = lager.fragen[-1][:2]
    assert titel == ZWEITE and "Nr. 2 Anders" in text and "Feld 2" in text and "Gleich" not in text and lager.podman.volumes


@pytest.mark.parametrize("lesbar", [True, False], ids=["lesbar", "unlesbar"])
@pytest.mark.parametrize("ausgang", ["unvollstaendig", "ohne_uebernahme"])
@pytest.mark.parametrize("weg", ["stoppen", "loeschen"])
def test_unfertiges_holen_gilt_nicht_als_geholt(qtbot, bereich, lager, monkeypatch, weg, ausgang, lesbar):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    if not lesbar:
        lager.stand_text = "kaputt"
    titel, knopf = (("Web-Version stoppen", bereich.stoppen_btn) if weg == "stoppen" else ("Web-Version entfernen", bereich.entfernen_btn))
    geholt = []

    def holen(*_a):
        geholt.append(1)
        lager.antworten[titel] = "abbrechen"
        if ausgang == "unvollstaendig":
            dc.unvollstaendig_geholt()
        return ausgang == "unvollstaendig"

    monkeypatch.setattr(desktop_web, "ergebnisse_aus_web_holen", holen)
    lager.fragen.clear()
    lager.antworten[titel] = "holen"
    knopf.click()
    fertig(qtbot, bereich)
    if ausgang == "ohne_uebernahme":  # es geht nicht von selbst weiter
        assert lager.titel() == [titel]
        knopf.click()
        fertig(qtbot, bereich)
    assert lager.titel() == [titel] * 2 and len(geholt) == 1
    text, knoepfe = lager.fragen[-1][1:3]
    assert "holen" in knoepfe and "Gerade eben hast du geholt" not in text and dc._ALLES_GEHOLT not in text
    assert laeuft(bereich) and lager.podman.volumes


def test_samt_daten_loeschen_ohne_zweite_frage_wenn_alles_geholt_ist(qtbot, bereich, lager):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    lager.antworten["Web-Version entfernen"] = "daten"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert ZWEITE not in lager.titel() and not lager.podman.volumes
    assert "Podman und WSL bleiben installiert" in next(f[1] for f in lager.fragen if f[0] == "Web-Version entfernen")


# --- K10/K11: Aktualisieren ----------------------------------------------------------------------

@pytest.mark.parametrize("tage, warnt", [(0, "Heute ist Prüfung"), (1, "Gestern war Prüfung"), (9, "")])
def test_aktualisieren_warnt_am_pruefungstag(qtbot, tag, bereich, lager, monkeypatch, tage, warnt):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE + timedelta(days=tage))
    _lesen(qtbot, bereich)
    bereich._tun("aktualisieren")
    fertig(qtbot, bereich)
    titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert titel == "Web-Version aktualisieren" and vorgabe == "abbrechen" and (warnt or "Welche") in (text if warnt else "Welche")
    assert "HSV Muster, 14.11.2026" in text and "bleiben beim Aktualisieren erhalten" in text
    assert bool(re.search("Heute ist Prüfung|Gestern war Prüfung", text)) == bool(warnt)


def test_veraltete_web_version_heisst_aktualisieren(qtbot, bereich, lager, monkeypatch):
    vorbereitet(qtbot, bereich, lager)
    stoppen(qtbot, bereich)
    monkeypatch.setattr(dc, "VERSION", "9.9.9")
    _lesen(qtbot, bereich)
    alle = schritte(bereich)
    text = " ".join(f"{t} {z.erklaerung_label.text()}" for t, z in alle.items())
    assert "Aktualisieren (etwa 300 MB)" in alle and "Konten, Zugänge und Termine bleiben" in text
    assert "1,3 GB" not in text and "Web-Version einrichten" not in alle and "Geht erst nach dem Aktualisieren" in text
    assert "2 Zugänge sind angelegt" in alle["Zugänge für die Richter anlegen"].erklaerung_label.text()
    assert "Starten" not in knoepfe_sichtbar(bereich) and not bereich.starten_btn.isEnabled()


# --- K12: Laufende Vorgänge ----------------------------------------------------------------------

def test_laufender_vorgang_steht_ueberall(qtbot, tag, bereich, lager):
    import threading
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    assert stand(bereich) == "Die Richter können eintragen"
    frei = threading.Event()
    bereich.steuerung.starten("Die Web-Version wird gestoppt…", lambda _a: frei.wait(10), abbrechbar=False)
    assert stand(bereich) == "Die Web-Version wird gestoppt…" and bereich.schild.text() == "in Arbeit"
    hinweis, = dc.ueberblick_hinweise(HEUTE)
    assert hinweis.titel == dc.start_kasten().titel == "Die Web-Version wird gestoppt…"
    frei.set()
    fertig(qtbot, bereich)
    assert stand(bereich) == "Die Richter können eintragen"


def test_vorgang_an_der_alten_version_beim_weg_eigener_server(qtbot, bereich, lager):
    """T6: Dort war weder der Fortschritt noch ein Fehler zu sehen, und „Die alte Web-Version läuft.“ blieb stehen."""
    import threading
    _alte_version(qtbot, bereich, lager, laeuft=False)
    bereich.ansicht.weg_waehlen("server")
    bereich.ansicht.aktualisieren()
    assert not bereich.karte.isVisible() and bereich.alte_karte.isVisible()
    frei = threading.Event()
    bereich.steuerung.starten("Die alte Web-Version wird gestartet…", lambda _a: frei.wait(10), ort="alte")
    assert bereich.auftrag_zeile.isVisible() and bereich.alte_karte.isAncestorOf(bereich.auftrag_zeile)
    assert not dc.umfeld().vorgang  # die eigene betrifft das nicht
    frei.set()
    fertig(qtbot, bereich)
    bereich._status("Die alte Web-Version läuft.")
    bereich._alte_loeschen(bereich.steuerung.lage.alte[0][0])
    assert "läuft." not in bereich.ansicht.status_label.text()
    fertig(qtbot, bereich)


# --- K13: Zugänge --------------------------------------------------------------------------------

def test_anleitung_bleibt_bis_ein_zugang_dazukommt(qtbot, termin, bereich, lager, monkeypatch):
    conn, _pfad = termin
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum="2027-05-08", wertungsrichter_1="Richter Eins", wertungsrichter_2="Richter Zwei")
    einrichten(qtbot, bereich, lager)
    monkeypatch.setattr(dc, "_url_oeffnen", lambda *_a: None)
    lager.antworten["Zugänge für die Richter"] = "ja"
    bereich.haupt_btn.click()
    assert "Die Adresse schreibst du erst am Prüfungstag dazu" in lager.fragen[-1][1] and "192.168" not in lager.fragen[-1][1]

    def text():
        return schritte(bereich)["Zugänge für die Richter anlegen"].erklaerung_label.text()

    assert "„Nur Eintragen“" in text() and "im Browser offen" in text()
    _lesen(qtbot, bereich)
    assert "im Browser offen" in text()
    lager.podman.richter = ["richter1"]
    _lesen(qtbot, bereich)
    assert text() == "1 Zugang angelegt, im Termin stehen 2 Richter. Am besten bekommt jeder einen eigenen."


# --- K14: Adresse --------------------------------------------------------------------------------

@pytest.mark.parametrize("adresse, zeigt", [("https://localhost:5443", False), ("https://127.0.0.1:5443", False), ("https://web.beispiel.invalid", True)])
def test_localhost_ist_nie_eine_adresse_fuer_richter(qtbot, termin, lager, adresse, zeigt):
    conn, pfad = termin
    dc._merken("weg", "server")
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "chef", FINGERABDRUCK))
    desktop_web.zuordnung_speichern(adresse, pfad, "termin_1")
    ansicht = RichterHandyAnsicht(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(ansicht)
    from PySide6.QtWidgets import QLabel
    text = " ".join(label.text().replace("\u200b", "") for label in ansicht.findChildren(QLabel) if label.isVisibleTo(ansicht))
    assert (adresse in text) == zeigt and ("nicht vom Handy" in text) != zeigt


# --- K15: Seit dem Veröffentlichen geändert ------------------------------------------------------

def test_seit_dem_veroeffentlichen_geaendert(qtbot, tag, bereich, lager):
    conn, _pfad = tag
    kennung = _teilnehmer_anlegen(conn)
    vorbereitet(qtbot, bereich, lager)
    _gehoert(bereich)
    lager.stand_text = _termin_stand("aa").replace('"web": 2', '"web": 0')
    _lesen(qtbot, bereich)

    def geaendert() -> bool:
        bereich.steuerung.kopf_pause = float("-inf")
        bereich.aktualisieren()
        text = schritte(bereich)["Für die Richter veröffentlichen"].erklaerung_label.text()
        assert ("seitdem geändert" in text) == ("noch einmal veröffentlichen" in bereich.stand_text.text())
        return "seitdem geändert, bitte noch einmal veröffentlichen" in text

    _teilnehmer_anlegen(conn, nachname="Vorher", startnummer=2)
    assert not geaendert()  # ohne Merker (anderer Rechner, ältere Version) sagt das Programm nichts
    dc.web_stand_merken(dc._gesehen(), "termin_1", nur_ohne_eintraege=True)  # veröffentlicht
    assert not geaendert()
    eintragen_ergebnis(conn, kennung, "Flächensuche", 40, 30)
    assert not geaendert()  # Ergebnisse zählen nicht
    neuer = _teilnehmer_anlegen(conn, nachname="Neu", startnummer=3)
    assert geaendert()
    conn.execute("DELETE FROM teilnehmer WHERE id = ?", (neuer,))
    conn.commit()
    assert not geaendert()
    conn.execute("UPDATE teilnehmer SET startnummer = 9 WHERE id = ?", (kennung,))
    conn.commit()
    assert geaendert()


# --- Letzter Bericht vom Holen -------------------------------------------------------------------

def test_letzter_bericht_steht_unter_mehr(termin, bereich, monkeypatch):
    conn, _pfad = termin
    bereich.aktualisieren()
    assert not bereich.mehr_btn.aktion("Letzter Bericht vom Holen…").isEnabled()
    bericht_gesehen(conn, ImportBericht(1, [], []))
    bereich.aktualisieren()
    gezeigt = []
    monkeypatch.setattr(desktop_web, "_ausfuehren", lambda dialog: gezeigt.append(dialog.kopf.text()))
    bereich.mehr_btn.aktion("Letzter Bericht vom Holen…").trigger()
    assert len(gezeigt) == 1 and gezeigt[0].startswith("Bericht vom ")


@pytest.mark.parametrize("wohin", ["lesbar", "gesperrt", "ohne"])
def test_angaben_des_vorigen_termins_gelten_nicht_weiter(qtbot, tmp_path, termin, bereich, wohin):
    """Letzter Bericht, fehlende Startnummern und Richter gehören zum geöffneten Termin, auch wenn der neue gerade nicht lesbar ist."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV Muster", ort="", datum=TAG, wertungsrichter_1="R Eins")
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=None)
    bericht_gesehen(conn, ImportBericht(1, [], []))
    bereich.aktualisieren()
    zahlen = bereich.steuerung.zahlen
    assert bereich.bericht_btn.isEnabled() and (zahlen.ohne_nummer, zahlen.richter, zahlen.bericht) == (1, 1, True)
    pfad_b = _datei(tmp_path, "zweiter", "Verein B", TAG)
    with closing(init_db(pfad_b)) as conn_b, closing(sqlite3.connect(pfad_b, isolation_level=None)) as fremd:
        if wohin == "gesperrt":
            fremd.execute("BEGIN EXCLUSIVE")
        ansicht = RichterHandyAnsicht(aktueller_pfad=None if wohin == "ohne" else pfad_b, conn=None if wohin == "ohne" else conn_b)
        qtbot.addWidget(ansicht)
        ansicht.container.aktualisieren()
        u = dc.umfeld(ansicht.conn, ansicht.aktueller_pfad)
        assert not ansicht.container.bericht_btn.isEnabled() and (u.ohne_nummer, u.richter_im_termin) == (0, 0)


# --- Prüfung 9: Abbrechen, andere Termine, Merker -------------------------------------------------

def _haengt_bis_zum_abbrechen(lager, monkeypatch) -> list[int]:
    """Das erste Prüfen dauert, bis jemand abbricht. Zurück kommt, wie oft geprüft wurde."""
    echt, gelesen = lager.fakten_lesen, []

    def langsam(rahmen, **k):
        gelesen.append(1)
        if len(gelesen) == 1:
            assert k["abbruch"].wait(10)
            raise dc.Abgebrochen()
        return echt(rahmen, **k)

    monkeypatch.setattr(cv, "fakten_lesen", langsam)
    return gelesen


@pytest.mark.parametrize("weg", ["starten", "holen", "veroeffentlichen", "startfenster"])
def test_abbrechen_verwirft_was_der_knopf_versprochen_hat(qtbot, fenster, tag, lager, monkeypatch, weg):
    """M6: Der Knopf im Überblick prüft erst. Wer das abbricht, will auch nicht, was danach käme."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    b = fenster.rahmen.ansicht("web").container
    vorbereitet(qtbot, b, lager)
    _mit_termin(qtbot, b, lager)
    s = b.steuerung
    if weg in ("starten", "startfenster"):
        s.handeln("x", lambda v: v.stoppen())
        fertig(qtbot, b)
    for name in ("ergebnisse_aus_web_holen", "termin_veroeffentlichen"):
        monkeypatch.setattr(desktop_web, name, lambda *_a: pytest.fail("abgebrochen"))
    fenster.rahmen.oeffnen("ueberblick")
    s.lage, s.antwortet = None, weg in ("holen", "veroeffentlichen")
    gelesen = _haengt_bis_zum_abbrechen(lager, monkeypatch)
    if weg == "startfenster":
        dc.ziel_setzen(fenster.pfad, "starten")
        fenster.nach_dem_oeffnen()
    else:
        fenster._zum_ziel("web", weg)
    qtbot.waitUntil(lambda: bool(gelesen))
    lager.podman.aufrufe.clear()
    b.abbrechen_btn.click()
    fertig(qtbot, b)
    qtbot.wait(50)
    fertig(qtbot, b)
    assert len(gelesen) == 1 and not b._wunsch and s.ziel == ("", "") and not lager.podman.zaehlen("start")
    assert "Abgebrochen" in s.fehler


def test_abbrechen_kurz_vor_schluss_fuehrt_nichts_mehr_aus(qtbot, bereich, lager):
    """Die Arbeit ist schon durch, wenn „Abbrechen“ ankommt: Gelesenes gilt, die Folge bleibt aus."""
    vorbereitet(qtbot, bereich, lager)
    s, danach = bereich.steuerung, []
    s.lage = None
    s.pruefen(danach=lambda: danach.append("geprüft"))
    qtbot.waitUntil(lambda: lager.gelesen >= 3)
    s.abbrechen()
    fertig(qtbot, bereich)
    assert not danach
    assert s.starten("x", lambda _a: "fertig", danach.append)
    s.abbrechen()
    fertig(qtbot, bereich)
    assert not danach and s.fehler.startswith("Abgebrochen")
    assert s.starten("x", lambda _a: "fertig", danach.append)  # der nächste Auftrag ist nicht betroffen
    fertig(qtbot, bereich)
    assert danach == ["fertig"]


def test_anderen_termin_oeffnen_laesst_die_verbindung(qtbot, tmp_path, fenster, tag, lager, monkeypatch):
    """M7: „Termin … öffnen…“ beim Stoppen einer von Hand eingerichteten Web-Version."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    b = fenster.rahmen.ansicht("web").container
    vorbereitet(qtbot, b, lager)
    _alte_version(qtbot, b, lager, laeuft=True)
    lager.stand_text = "77\n" + _web(lager, "2026-10-03", 3, "termin_2", "Verein B")
    _lesen(qtbot, b)
    datei = _datei(tmp_path, "b", "Verein B", "2026-10-03")
    _liste((datei, "Verein B", "2026-10-03"))
    vorher = dc.weg(), desktop_web.einstellungen_lesen()
    assert vorher[0] == "server"
    lager.antworten["Web-Version stoppen"] = "oeffnen"
    b._stoppen(b.steuerung.lage.alte[0][0])
    qtbot.waitUntil(lambda: fenster.pfad == datei and fenster.rahmen.aktueller_schluessel() == "web")
    QApplication.processEvents()
    assert (dc.weg(), desktop_web.einstellungen_lesen()) == vorher


def test_umbenannte_datei_wird_gleich_erkannt(qtbot, tmp_path, fenster, lager, monkeypatch):
    """G1: Auch ohne Besuch in „Richter am Handy“ weiß der Überblick, dass der veröffentlichte Termin schon offen ist."""
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    dc._merken("eigener", version.VERSION)
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"HSV Muster, {HEUTE:%d.%m.%Y}", "aa", 3)]))
    dc.steuerung().antwortet = True
    fenster.show()
    neu = _datei(tmp_path, "umbenannt", "HSV Muster", TAG)
    fenster._termin_austauschen(neu)
    text = " ".join(z.erklaerung_label.text() for z in fenster.ueberblick_ansicht.zeilen)
    assert "dessen Datei öffnen" not in text
    assert "Holen…" in [k for _t, k in _zeilen(fenster.ueberblick_ansicht)]


def test_heute_ein_anderer_steht_auch_im_ueberblick(qtbot, tag, bereich, lager, monkeypatch):
    """G2 und M5: Geöffnet ist einer in zehn Tagen, heute ist ein anderer dran."""
    vorbereitet(qtbot, bereich, lager)
    dc._probiert_merken(True)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE - timedelta(days=10))
    _mit_termin(qtbot, bereich, lager, web=0)
    _liste(("b.sqlite", "Verein B", (HEUTE - timedelta(days=10)).isoformat()))

    def text() -> str:
        return " ".join(f"{h.titel} {h.text}" for h in dc.ueberblick_hinweise(HEUTE))

    assert "Heute ist Prüfung in einem anderen Termin" in text()
    s = bereich.steuerung
    s.lage = dc.replace(s.lage, stand=dc.replace(s.lage.stand, version="1.0.1", aktuell=False))
    dc._merken("eigener", "1.0.1")
    assert "Bitte vor der Prüfung aktualisieren" not in text()
    _liste()
    assert "ktualisieren" in text()


def test_vorbereiten_ueber_offenem_termin_sagt_wie_man_holt(qtbot, tag, bereich, lager):
    """G3: Im Vorbereiten-Fenster lässt sich nicht holen, also steht da, wo es geht."""
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    dialog = VorbereitenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    fertig(qtbot, dialog.ansicht.container)
    stoppen(qtbot, dialog.ansicht.container)
    _titel, text, knoepfe, _vorgabe = lager.fragen[-1]
    assert knoepfe == ["stoppen"] and "Im geöffneten Termin geht es dann unter „Richter am Handy“" in text


@pytest.mark.parametrize("wo", ["web", "datei"])
def test_schliessen_ohne_bekannten_tag_raet_nicht_zum_stoppen(qtbot, fenster, termin, lager, monkeypatch, wo):
    """M8: Kein lesbares Datum heißt nicht „keine Prüfung“."""
    _laufen_lassen(lager)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE)
    monkeypatch.setattr(dc, "_beleg_fehlt", lambda *_a: "")
    set_veranstaltung(termin[0], verein="HSV Muster", ort="", datum="" if wo == "datei" else "2026-12-24")
    if wo == "web":
        lager.stand_text = "77\n" + _web(lager, "", 0, "termin_4", "Verein B")
        dc._geholt_merken("77", "termin_4", "aa", "")
    dc.steuerung().kopf_pause = float("-inf")
    assert not schliessen(fenster)
    _titel, text, _knoepfe, vorgabe = lager.fragen[-1]
    assert "Rat: im Zweifel weiterlaufen lassen" in text and "Rat: stoppen" not in text and vorgabe == "laufen"


@pytest.mark.parametrize("tage, vorgabe", [(1, "laufen"), (5, "stoppen"), (-5, "stoppen")])
def test_ausprobieren_waehlt_stoppen_nur_ohne_moegliche_pruefung(qtbot, tag, bereich, lager, monkeypatch, tage, vorgabe):
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    bereich.steuerung.handeln("x", lambda v: v.stoppen())
    fertig(qtbot, bereich)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE + timedelta(days=tage))
    bereich.steuerung.kopf_pause = float("-inf")
    lager.fakten["netze"] = []  # ohne WLAN lässt sich der Weg der Handys nicht mitprüfen
    lager.fragen.clear()
    bereich._tun("probe")
    fertig(qtbot, bereich)
    assert [f[3] for f in lager.fragen if "stoppen" in f[2] and "laufen" in f[2]] == [vorgabe]


def test_starter_stehen_nur_in_der_termin_datei(qtbot, tag, bereich, lager):
    conn, _pfad = tag
    _teilnehmer_anlegen(conn)
    vorbereitet(qtbot, bereich, lager)
    dc._merken("starter/termin_7", "alt")
    dc.Steuerung()
    assert dc._merker("starter/termin_7") == ""  # aus einem früheren Stand des Programms
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1", nur_ohne_eintraege=True)
    (summen,) = web_beleg.starter_lesen(conn).values()
    assert len(summen) == 2
    bereich.aktualisieren()
    speicher = desktop_web._einstellungen()
    werte = " ".join(f"{k}={speicher.value(k)}" for k in speicher.allKeys())
    assert not any(summe in werte for summe in summen if summe)
    lager.antworten["Web-Version entfernen"] = "daten"
    lager.antworten[ZWEITE] = "ja"
    bereich.entfernen_btn.click()
    fertig(qtbot, bereich)
    assert not lager.podman.volumes and web_beleg.starter_lesen(conn) == {}
    assert not [k for k in speicher.allKeys() if "container/geaendert" in k or "container/starter" in k]


@pytest.mark.parametrize("fehler", [TypeError("x"), ValueError("x"), sqlite3.DatabaseError("x"), RecursionError()])
def test_kaputte_termin_datei_haelt_die_anzeige_nicht_auf(qtbot, termin, bereich, monkeypatch, fehler):
    def lesen(*_a, **_k):
        raise fehler

    dc._merken("eigener", version.VERSION)
    monkeypatch.setattr(dc, "_zahlen_lesen", lesen)
    bereich.steuerung.kopf_von = None
    bereich.steuerung.kopf_pause = float("-inf")
    bereich.aktualisieren()
    assert stand(bereich) and dc.umfeld(*termin) and dc.start_kasten() is not None


@pytest.mark.parametrize("kaputt", [("veroeffentlichte_starter",), ("veroeffentlichte_starter", "geholt_belege", "web_eigen")], ids=["starter", "alles"])
def test_beschaedigte_tabelle_gibt_nichts_still_frei(qtbot, tmp_path, bereich, lager, kaputt):
    """Seiten der Termin-Datei sind beschädigt: Alles andere gilt weiter, eine bekannte Änderung bleibt bekannt, und nichts zählt als
    geholt."""
    pfad = _datei(tmp_path, "beschaedigt", "HSV Muster", TAG)
    conn = init_db(pfad)
    _teilnehmer_anlegen(conn)
    web_beleg.starter_eintragen(conn, "77", "termin_1", {1: "alt"})
    web_beleg.beleg_eintragen(conn, "77", "termin_1", "s")
    db_web_basis._web_tabellen_anlegen(conn)
    conn.commit()
    seiten = [conn.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (t,)).fetchone()[0] for t in kaputt]
    groesse = conn.execute("PRAGMA page_size").fetchone()[0]
    conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    conn.close()
    with open(pfad, "r+b") as datei:
        for seite in seiten:
            datei.seek((seite - 1) * groesse)
            datei.write(b"\xff" * groesse)
    vorbereitet(qtbot, bereich, lager)
    dc._gesehen_merken(("77", [cw.TerminStand("termin_1", f"HSV Muster, {HEUTE:%d.%m.%Y}", "s", 2)]))
    dc._geholt_merken("77", "termin_1", "s", pfad)
    dc._merken("geaendert/77/termin_1", True)
    s = bereich.steuerung
    with closing(sqlite3.connect(pfad)) as conn:
        conn.row_factory = sqlite3.Row
        with pytest.raises(sqlite3.DatabaseError):
            web_beleg.starter_lesen(conn)
        dc.termin_setzen(pfad, conn=conn)
        assert dc._termin_kopf(conn)[0] == HEUTE and s.zahlen.starter and s.zahlen.veroeffentlicht is None
        assert dc._starter_geaendert(pfad, dc._gesehen()) and dc._merker("geaendert/77/termin_1")
        dc._belege_auffrischen([dc._gesehen()])
        # Auch wenn der Beleg selbst lesbar blieb: nichts gilt als geholt, und Stoppen, Löschen und Beenden fragen
        assert dc.offene_titel() and "lässt sich gerade nicht lesen" in dc._ergebnis_hinweis(dc._gesehen())
        dc.termin_setzen(None)


def test_gesperrte_datei_gilt_nicht_als_beschaedigt():
    def gesperrt(_conn):
        fehler = sqlite3.OperationalError("database is locked")
        fehler.sqlite_errorcode = sqlite3.SQLITE_BUSY  # setzt sonst SQLite selbst
        raise fehler

    with pytest.raises(sqlite3.OperationalError):
        dc._wenn_lesbar(gesperrt, None, None)


WECHSEL = ["container", "sicherung", "ansichten", "oeffnen", "freigeben", "auffrischen", "titel", "kopf"]


@pytest.mark.parametrize("stelle", WECHSEL)
@pytest.mark.parametrize("dauerhaft", [False, True], ids=["einmal", "dauerhaft"])
def test_gescheiterter_terminwechsel_laesst_den_bisherigen(qtbot, tmp_path, fenster, tag, lager, monkeypatch, stelle, dauerhaft):
    """Scheitert der Wechsel mittendrin, gehören Pfad, Verbindung und Anzeige danach wieder alle zum bisherigen Termin."""
    conn, pfad = tag
    _teilnehmer_anlegen(conn, nachname="Bleibt")
    neu = _datei(tmp_path, "zweiter", "Verein B", "2026-10-03")
    fenster._titel_aktualisieren()
    vorher = fenster.windowTitle()
    ort, name = {
        "container": (dc, "termin_setzen"), "sicherung": (fenster, "auto_sicherung_anlegen"), "ansichten": (fenster.rahmen, "ansichten_setzen"),
        "oeffnen": (fenster.rahmen, "oeffnen"), "freigeben": (fenster.rahmen, "freigeben"), "auffrischen": (UeberblickAnsicht, "auffrischen_falls_veraltet"),
        "titel": (fenster, "setWindowTitle"), "kopf": (fenster, "_kopf_aktualisieren")}[stelle]
    echt, gescheitert, meldungen = getattr(ort, name), [], []

    def scheitert(*a, **k):
        if dauerhaft or not gescheitert:
            gescheitert.append(1)
            raise TypeError("mittendrin")
        return echt(*a, **k)

    monkeypatch.setattr(ort, name, scheitert)
    for art in ("warning", "critical"):
        monkeypatch.setattr(app.QMessageBox, art, lambda _p, titel, _text, *_a: meldungen.append(titel))
    fenster._termin_austauschen(neu)
    assert gescheitert
    assert fenster.pfad == pfad and fenster.conn is conn and conn.execute("SELECT COUNT(*) FROM teilnehmer").fetchone()[0] == 1
    if dauerhaft:
        assert meldungen == ["Programm bitte neu starten"]
        return
    assert meldungen == ["Termin lässt sich nicht öffnen"]
    assert dc.steuerung().termin_pfad == os.path.abspath(pfad) and dc.steuerung().termin_conn is conn
    assert fenster.windowTitle() == vorher and fenster.ueberblick_ansicht.conn is conn and fenster.teilnehmer_tab.conn is conn
    assert fenster.rahmen.ansicht("teilnehmer") is fenster.teilnehmer_tab
    monkeypatch.setattr(ort, name, echt)
    fenster._termin_austauschen(neu)  # danach geht der Wechsel wieder
    assert fenster.pfad == neu and fenster.conn is not conn


# --- Nachprobe 28.12.2026: Die Ansicht zeigt nie einen gemerkten Stand (N1) ------------------------

VEROEFFENTLICHT = "Für die Richter veröffentlichen"


def _gezeigt(bereich) -> tuple[bool, bool]:
    """Was wirklich dasteht, nicht was sich neu berechnen ließe: (oben, im Schritt) „noch einmal veröffentlichen“."""
    zeile = schritte(bereich)[VEROEFFENTLICHT]
    fertig_ = any(s.text() == "fertig" for s in zeile.findChildren(dc.Schild))
    return "noch einmal veröffentlichen" in f"{stand(bereich)} {bereich.stand_text.text()}", not fertig_


def _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch):
    """Hauptfenster am Prüfungstag, die Web-Version läuft, der Termin steht mit einem Start darin."""
    _dialoge(lager, monkeypatch)
    fenster.show()
    assert fenster.rahmen.oeffnen("web")
    b = fenster.rahmen.ansicht("web").container
    _teilnehmer_anlegen(conn)
    vorbereitet(qtbot, b, lager)
    _mit_termin(qtbot, b, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1", nur_ohne_eintraege=True)
    b.steuerung.geaendert.emit()
    assert _gezeigt(b) == (False, False)
    return b


def test_ansicht_und_ueberblick_sagen_dasselbe_ohne_neu_pruefen(qtbot, fenster, tag, lager, monkeypatch):
    """N1: anlegen, ansehen, zurücknehmen, ansehen. Dazwischen drückt niemand „Neu prüfen“, und Podman wird dafür nicht gefragt."""
    conn, _pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    lager.podman.aufrufe.clear()

    def ueberall() -> set[bool]:
        assert fenster.rahmen.oeffnen("ueberblick")
        im_ueberblick = "Termin noch einmal veröffentlichen" in [titel for titel, _knopf in _zeilen(fenster.ueberblick_ansicht)]
        assert fenster.rahmen.oeffnen("web")
        return {im_ueberblick, *_gezeigt(b)}

    assert ueberall() == {False}
    assert fenster.rahmen.oeffnen("teilnehmer")
    _teilnehmer_anlegen(conn, nachname="Nachmeldung", startnummer=None)
    assert ueberall() == {True}
    assert "keine Startnummer" in bereich_text(b)
    conn.execute("DELETE FROM teilnehmer WHERE nachname = 'Nachmeldung'")
    conn.commit()
    assert ueberall() == {False}
    # „Startnummer tauschen…“ und „Rückgängig“ in der Ansicht „Teilnehmer“
    _teilnehmer_anlegen(conn, nachname="Zweiter", startnummer=2)
    dc.web_stand_merken(dc._gesehen(), "termin_1", nur_ohne_eintraege=True)  # noch einmal veröffentlicht
    assert ueberall() == {False}
    assert fenster.rahmen.oeffnen("teilnehmer")
    tab = fenster.teilnehmer_tab
    vorher = [tuple(zeile) for zeile in conn.execute("SELECT id, startnummer FROM teilnehmer ORDER BY id")]
    tausche_startnummern(conn, *(kennung for kennung, _nummer in vorher))
    getauscht = dict(tuple(zeile) for zeile in conn.execute("SELECT id, startnummer FROM teilnehmer"))
    tab._rueckgaengig_merken("Startnummern tauschen", lambda: tab._tausch_zurueck(getauscht, "Zurückgenommen."))
    assert ueberall() == {True}
    assert fenster.rahmen.oeffnen("teilnehmer")
    tab._rueckgaengig_ausfuehren()
    assert [tuple(zeile) for zeile in conn.execute("SELECT id, startnummer FROM teilnehmer ORDER BY id")] == vorher
    assert ueberall() == {False}
    assert not lager.podman.aufrufe


def bereich_text(bereich) -> str:
    return " ".join([bereich.stand_text.text(), *(z.erklaerung_label.text() for z in schritte(bereich).values())])


@pytest.mark.parametrize("wie", ["fenster", "takt"])
def test_offene_ansicht_folgt_einer_aenderung(qtbot, fenster, tag, lager, monkeypatch, wie):
    """Die Ansicht ist schon offen, und der Termin ändert sich: in einem Fenster davor oder an einem anderen Rechner."""
    conn, pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    lager.podman.aufrufe.clear()
    gebaut, echt = [], b._schritte_bauen
    monkeypatch.setattr(b, "_schritte_bauen", lambda *a: gebaut.append(1) or echt(*a))

    def nachsehen():
        if wie == "takt":
            b._takt_abgelaufen()
        else:
            QApplication.sendEvent(b, QEvent(QEvent.WindowActivate))
            QApplication.processEvents()

    nachsehen()
    nachsehen()
    assert not gebaut  # nichts Neues: nichts neu bauen
    with closing(sqlite3.connect(pfad)) as fremd:
        fremd.execute("UPDATE teilnehmer SET startnummer = 8")
        fremd.commit()
    nachsehen()
    assert _gezeigt(b) == (True, True) and len(gebaut) == 1
    nachsehen()
    assert len(gebaut) == 1 and not lager.podman.aufrufe


def test_offene_ansicht_nach_einer_gesperrten_datei_und_mitternacht(qtbot, fenster, tag, lager, monkeypatch):
    conn, pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    with closing(sqlite3.connect(pfad, isolation_level=None)) as fremd:
        fremd.execute("BEGIN EXCLUSIVE")
        fremd.execute("UPDATE teilnehmer SET startnummer = 8")
        b._takt_abgelaufen()
        assert _gezeigt(b) == (False, False)  # noch nicht zu lesen: Es bleibt, was dasteht
        fremd.execute("COMMIT")
    b.steuerung.kopf_pause = float("-inf")
    b._takt_abgelaufen()
    assert _gezeigt(b) == (True, True)
    monkeypatch.setattr(dc, "_heute", lambda: HEUTE + timedelta(days=1))
    b._takt_abgelaufen()
    assert "Gestern war Prüfung" in b.stand_text.text()


def test_ansicht_nach_dem_terminwechsel(qtbot, tmp_path, fenster, tag, lager, monkeypatch):
    conn, pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    assert fenster.rahmen.oeffnen("teilnehmer")
    _teilnehmer_anlegen(conn, nachname="Nachmeldung", startnummer=2)
    fenster._termin_austauschen(_datei(tmp_path, "zweiter", "Verein B", "2027-10-03"))
    assert fenster.rahmen.oeffnen("web")
    neu = fenster.rahmen.ansicht("web").container
    assert neu is not b and "Termin noch einmal" not in stand(neu)
    fenster._termin_austauschen(pfad)
    assert fenster.rahmen.oeffnen("web")
    assert _gezeigt(fenster.rahmen.ansicht("web").container) == (True, True)


# --- Nachprobe 28.12.2026: Alles fertig und gestoppt (N2) ------------------------------------------

FAELLE = ["fertig", "ein Ergebnis fehlt", "nicht geholt", "nicht feststellbar", "geändert", "zweiter Termin heute"]


@pytest.mark.parametrize("fall", FAELLE)
@pytest.mark.parametrize("maschine", [True, False], ids=["podman an", "podman aus"])
def test_nach_dem_letzten_ergebnis_ist_starten_nicht_mehr_dran(qtbot, tmp_path, tag, bereich, lager, fall, maschine):
    conn, pfad = tag
    kennung = _teilnehmer_anlegen(conn)
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager, web=0)
    dc.web_stand_merken(dc._gesehen(), "termin_1", nur_ohne_eintraege=True)  # veröffentlicht
    _mit_termin(qtbot, bereich, lager, summe="neu")
    if fall != "ein Ergebnis fehlt":
        eintragen_ergebnis(conn, kennung, "Flächensuche", 40, 30)
    if fall != "nicht geholt":
        dc.web_stand_merken(dc._gesehen(), "termin_1")
    termine = [(pfad, "HSV Muster", TAG)]
    if fall == "zweiter Termin heute":
        termine.append((_datei(tmp_path, "b", "Verein B", TAG), "Verein B", TAG))
    _liste(*termine)
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, bereich)
    if fall == "nicht feststellbar":  # lief seitdem ohne das Programm
        dc._merken("endstand", None)
    elif fall == "geändert":
        conn.execute("UPDATE teilnehmer SET startnummer = 7")
        conn.commit()
    if not maschine:
        lager.podman.maschinen[0]["Running"] = False
    _lesen(qtbot, bereich)
    dran = [titel for titel, z in schritte(bereich).items() if any(s.text() == "jetzt dran" for s in z.findChildren(dc.Schild))]
    titel, kasten = stand(bereich), dc.start_kasten()
    ueberblick = [h.auswahl for h in dc.ueberblick_hinweise(HEUTE, fall == "ein Ergebnis fehlt")]
    starten = next(k for k in schritte(bereich)["Starten"].findChildren(QPushButton)) if fall == "fertig" else bereich.haupt_btn
    assert bereich.starten_btn.isEnabled() and starten.isEnabled() and starten.text() == "Starten"  # geht immer
    if fall == "geändert":  # auch am Prüfungstag zuerst „Starten“, das Veröffentlichen kommt danach
        assert container_weg.FERTIG != titel and kasten.titel != container_weg.KURZ_ALLES_FERTIG
    if fall != "fertig":
        assert (titel, dran, kasten.titel) == (container_weg.AUS, ["Starten"], "Heute ist Prüfung: Web-Version starten")
        return
    assert titel == container_weg.FERTIG and not dran and bereich.schild.text() == "fertig"
    assert "ist aus" in bereich.stand_text.text() and "nichts mehr zu tun" in bereich.stand_text.text()
    assert kasten.auswahl == "ansehen" and "starten" not in kasten.titel and "nichts mehr zu tun" in kasten.text
    assert "starten" not in ueberblick
    bereich.starten_btn.click()
    fertig(qtbot, bereich)
    assert laeuft(bereich)


def test_startfenster_weiss_es_nach_dem_schliessen(qtbot, fenster, tag, lager, monkeypatch):
    """Ohne geöffneten Termin sagt es der Merker. Er folgt der letzten Änderung, auch wenn danach niemand mehr nachgesehen hat."""
    conn, pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    kennung = conn.execute("SELECT id FROM teilnehmer").fetchone()[0]
    _liste((pfad, "HSV Muster", TAG))
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, b)

    def nach_dem_schliessen() -> str:
        assert schliessen(fenster)
        s = dc.steuerung()
        s.termin_conn, s.termin_pfad = None, ""
        titel = dc.start_kasten().titel
        s.termin_conn, s.termin_pfad = conn, os.path.abspath(pfad)
        return titel

    assert "Web-Version starten" in nach_dem_schliessen()
    eintragen_ergebnis(conn, kennung, "Flächensuche", 40, 30)
    assert "starten" not in nach_dem_schliessen()
    _teilnehmer_anlegen(conn, nachname="Neu", startnummer=2)
    assert "Web-Version starten" in nach_dem_schliessen()


def test_startfenster_ueber_dem_geoeffneten_termin_und_nach_dem_wechsel(qtbot, tmp_path, fenster, tag, lager, monkeypatch):
    """„Anderer Termin“ gleich nach der Änderung, ohne vorher „Richter am Handy“ zu öffnen: Das Startfenster kennt sie trotzdem."""
    conn, pfad = tag
    b = _im_fenster_veroeffentlicht(qtbot, fenster, conn, lager, monkeypatch)
    kennung = conn.execute("SELECT id FROM teilnehmer").fetchone()[0]
    _liste((pfad, "HSV Muster", TAG))
    lager.antworten["Web-Version stoppen"] = "stoppen"
    stoppen(qtbot, b)
    eintragen_ergebnis(conn, kennung, "Flächensuche", 40, 30)
    assert "starten" not in dc.start_kasten().titel
    assert fenster.rahmen.oeffnen("teilnehmer")
    _teilnehmer_anlegen(conn, nachname="Neu", startnummer=2)
    assert "Web-Version starten" in dc.start_kasten().titel
    conn.execute("DELETE FROM teilnehmer WHERE nachname = 'Neu'")
    conn.commit()
    assert "starten" not in dc.start_kasten().titel
    _teilnehmer_anlegen(conn, nachname="Neu", startnummer=2)
    fenster._termin_austauschen(_datei(tmp_path, "zweiter", "Verein B", "2027-10-03"))
    _liste((pfad, "HSV Muster", TAG))
    assert "Web-Version starten" in dc.start_kasten().titel


# --- Nachprobe 28.12.2026: Sicherung ohne nicht geholte Ergebnisse (N5) ----------------------------

def _sicherung_hinweise(qtbot, conn, pfad) -> tuple[str, str]:
    """(in der Ansicht, im Fenster) sichtbarer Hinweis. Das Fenster öffnet der Knopf der Ansicht, hier wird es abgebrochen."""
    tab = DatensicherungTab(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.aktualisieren()
    dialoge = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(tab, "_mitsichern_abfragen", lambda: [])  # die Test-Datei liegt nicht im Termine-Ordner
        patch.setattr(desktop_verwaltung, "_ausfuehren", lambda dialog: dialoge.append(dialog) or 0)
        tab._sicherung_erstellen()
    assert len(dialoge) == 1
    return tuple("" if h.isHidden() else h.text_label.text() for h in (tab.richter_hinweis, dialoge[0].richter_hinweis))


def test_sicherung_sagt_dass_ergebnisse_der_richter_fehlen(qtbot, tag, bereich, lager):
    conn, pfad = tag
    vorbereitet(qtbot, bereich, lager)
    assert _sicherung_hinweise(qtbot, conn, pfad) == ("", "")
    _mit_termin(qtbot, bereich, lager)
    lager.podman.aufrufe.clear()
    for text in _sicherung_hinweise(qtbot, conn, pfad):
        assert "HSV Muster, 14.11.2026" in text and "noch nicht geholt" in text and "„Richter am Handy“" in text
    assert not lager.podman.aufrufe
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    assert _sicherung_hinweise(qtbot, conn, pfad) == ("", "")


def test_sicherung_haelt_der_hinweis_nicht_auf(qtbot, tag, bereich, lager, monkeypatch):
    """Keine Frage mehr als sonst, und „OK“ geht wie immer. Ohne Web-Version auf diesem Rechner steht nichts da."""
    conn, pfad = tag
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    dialog = SicherungErstellenDialog(None, "Nicht in der Sicherung: …")
    qtbot.addWidget(dialog)
    dialog._pruefen_und_akzeptieren()
    assert dialog.result() == dialog.DialogCode.Accepted
    monkeypatch.setattr(dc, "verfuegbar", lambda: False)
    assert _sicherung_hinweise(qtbot, conn, pfad) == ("", "")


def test_sicherung_ansicht_folgt_dem_holen(qtbot, tag, bereich, lager):
    conn, pfad = tag
    vorbereitet(qtbot, bereich, lager)
    _mit_termin(qtbot, bereich, lager)
    tab = DatensicherungTab(aktueller_pfad=pfad, conn=conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.aktualisieren()
    assert not tab.richter_hinweis.isHidden()
    dc.web_stand_merken(dc._gesehen(), "termin_1")
    dc.steuerung().geaendert.emit()
    assert tab.richter_hinweis.isHidden()
