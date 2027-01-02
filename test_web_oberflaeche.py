"""Tests zur Gestaltung der Weboberfläche (Angleichung an die Desktop-Version, Marco 25.12.2026).

Baut jede Seite der Web-Version für jede Rolle auf (auch leer, mit Fehlern, Konflikten, langen Namen und 60 Starts)
und prüft:
- Formulare und Ziele: Alles, was es vor der Umgestaltung gab, ist noch da (Vergleich mit
  testdaten/web_formulare.json: Felder, versteckte Schutzfelder, Knöpfe und ihre Reihenfolge, Links).
- Breite, Tippflächen und Schriftgröße der Felder am Handy, gemessen in Microsoft Edge (nur wo Edge vorhanden ist).

Den Vergleichsstand neu schreiben, nur nach einer gewollten Änderung an Feldern, Knöpfen oder Links:

    python test_web_oberflaeche.py --bestand-schreiben
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import app_web
import db
import test_app_web as basis
from db_testhilfen import patch_web

BESTAND = Path(__file__).resolve().parent / "testdaten" / "web_formulare.json"
T, F, B = db.ALLE_DISZIPLINEN
RICHTER, RICHTER_PW = "richterin.a", "richterpasswort"
#: Werte, die bei jedem Aufruf anders sind.
_FLUECHTIG = ("csrf_token", "dq_bestaetigt", "dq_kennung")


class _Seitenleser(HTMLParser):
    """Formulare (Methode, Ziel, Felder und Knöpfe in Reihenfolge) und Links einer Seite."""

    def __init__(self):
        super().__init__()
        self.formulare: list[dict] = []
        self.links: set[str] = set()
        self._offen: dict | None = None
        self._select: dict | None = None
        self._text: dict | None = None
        self._fremd: list[tuple[str, dict]] = []

    def _eintragen(self, feld: dict, formular_id: str | None) -> None:
        if formular_id:
            self._fremd.append((formular_id, feld))
        elif self._offen is not None:
            self._offen["felder"].append(feld)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"):
            self.links.add(a["href"])
        elif tag == "form":
            self._offen = {"methode": a.get("method", "get"), "ziel": a.get("action", ""),
                           "art": a.get("enctype", ""), "id": a.get("id", ""), "felder": []}
            self.formulare.append(self._offen)
        elif tag in ("input", "button", "select", "textarea"):
            name, wert = a.get("name", ""), a.get("value") or ""
            feld = {"art": tag if tag != "input" else a.get("type", "text"), "name": name,
                    "wert": "*" if name in _FLUECHTIG else wert}
            for merkmal in ("required", "min", "max", "minlength", "maxlength", "readonly", "checked", "formnovalidate", "accept"):
                if merkmal in a:
                    feld[merkmal] = a[merkmal] or ""
            self._eintragen(feld, a.get("form"))
            if tag == "select":
                self._select, feld["optionen"] = feld, []
            elif tag in ("textarea", "button"):
                self._text, feld["text"] = feld, ""
        elif tag == "option" and self._select is not None:
            self._select["optionen"].append(a.get("value", "") + (" *" if "selected" in a else ""))

    def handle_data(self, data):
        if self._text is not None:
            self._text["text"] += data

    def handle_endtag(self, tag):
        if tag == "form":
            self._offen = None
        elif tag == "select":
            self._select = None
        elif tag in ("textarea", "button") and self._text is not None:
            self._text["text"] = " ".join(self._text["text"].split())
            self._text = None

    def ergebnis(self) -> dict:
        for formular_id, feld in self._fremd:
            next(f for f in self.formulare if f["id"] == formular_id)["felder"].append(feld)
        return {"formulare": self.formulare, "links": sorted(self.links)}


def _bestand(html: str) -> dict:
    leser = _Seitenleser()
    # Zufälliger Name des Downloads nach dem Zurückholen
    leser.feed(re.sub(r"/admin/termine/download/[\w-]+", "/admin/termine/download/TOKEN", html))
    return leser.ergebnis()


def _heutige_namen(formular: dict, neue_formulare: list[dict]) -> dict:
    """Bewusst geändert (QS-Prüfung 02.01.2027): Die Seite je Teilnehmer benennt ihre Felder wie Tabelle und Bogen mit der ID des
    Starts, und der geladene Stand steht in einem Feld geladen_<id> statt in einem je Wert."""
    werte = {f["name"]: f["wert"] for f in formular["felder"]}
    if "geladen_status" not in werte:
        return formular
    tid, = {f["name"].removeprefix("geladen_") for n in neue_formulare for f in n["felder"] if re.fullmatch(r"geladen_\d+", f["name"])}
    disziplinen = [n.removeprefix("geladen_suche_") for n in werte if n.startswith("geladen_suche_")]
    stand = "|".join([*(f"{werte[f'geladen_suche_{d}']},{werte[f'geladen_anzeige_{d}']}" for d in disziplinen), werte["geladen_status"]])
    mit_id = {"dq", "dq_grund", "abbruch", *(f"{art}_{d}" for d in disziplinen for art in ("suche", "anzeige"))}
    return {**formular, "felder": [
        {"art": "hidden", "name": f"geladen_{tid}", "wert": stand},
        *({**f, "name": f"{f['name']}_{tid}"} if f["name"] in mit_id else f
          for f in formular["felder"] if not f["name"].startswith("geladen_"))]}


def _absendeknoepfe(formular: dict) -> list[tuple[str, str]]:
    return [(f["name"], f["wert"]) for f in formular["felder"] if f["art"] == "button"]


class _Seiten(basis._AppWebTestBasis):
    """Baut alle Seiten auf (alle_seiten): Name -> HTML."""

    def _start(self, nr, name, vorname, hund, disziplin=None, stufe=1, **weitere) -> int:
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=name, vorname=vorname, rufname_hund=hund, art="ED" if disziplin else "DK", stufe=stufe,
            disziplin=disziplin, startnummer=nr, **weitere))

    def _termin_fuellen(self, starts: int = 60) -> None:
        db.set_veranstaltung(self.conn, verein="Verein der Spürhundefreunde Musterstadt-Beispielhausen e. V.",
                             datum="2027-03-13", ort="Beispielhausen an der Musterach")
        self.dk = self._start(1, "Testuser1", "Anna", "Bello", gegenstand_1="Leder",
                              verein="Verein für Deutsche Schäferhunde Beispielhausen", zwingername="Arko vom Musterberg")
        self.lang = self._start(2, "von Beispielhausen-Musterfrau", "Maximiliane-Katharina", "Donaudampfschiff Bella",
                                stufe=3, zwingername="Donaudampfschiffahrtsgesellschaft vom Langen Musterwald")
        self.ed = self._start(11, "Testuser3", "Clara", "Rocky", F, gegenstand_1="Metallröhrchen")
        self.ed_zweit = self._start(12, "Testuser3", "Clara", "Rocky", T)
        self.zweithund = self._start(13, "Testuser3", "Clara", "Bea", F)
        self.behaeltnis = self._start(14, "Testuser4", "David", "Emma", B, stufe=2)
        self.dq = self._start(15, "Testuser5", "Eva", "Max", F)
        self.abbruch = self._start(16, "Testuser6", "Felix", "Nala")
        for nr in range(17, starts + 11):
            self._start(nr, f"Testuser{nr}", "Kim", f"Hund{nr}", (F, T, B)[nr % 3] if nr % 4 else None, 1 + nr % 3)
        self._start(None, "Ohnenummer", "Olga", "Odin", F)
        self.fall2 = self._start(starts + 11, "Testuser7", "Greta", "Luna", T)
        self._start(starts + 12, "Testuser7", "Greta", "Momo", B, stufe=2)
        for d, punkte in zip((T, F, B), ((55, 36), (52, 34), (58, 38))):
            db.eintragen_ergebnis(self.conn, self.dk, d, *punkte)
        db.eintragen_ergebnis(self.conn, self.lang, T, 50, 32)
        db.setze_notiz(self.conn, self.dk, T, "Gegenstand unter dem Brett, Hund zeigte ruhig an.")
        db.setze_skizze(self.conn, self.dk, T, 4)
        db.eintragen_ergebnis(self.conn, self.dq, F, 40, 20)
        db.setze_ergebnis_status(self.conn, self.dq, True, False, dq_grund="fehlverhalten_hf")
        db.eintragen_ergebnis(self.conn, self.abbruch, T, 30, 10)
        db.setze_ergebnis_status(self.conn, self.abbruch, False, True, abbruch_grund="fehlverhalten")

    def _holen(self, pfad: str, status: int = 200) -> str:
        antwort = self.client.get(pfad, follow_redirects=True)
        self.assertEqual(antwort.status_code, status, pfad)
        return antwort.data.decode()

    def _senden(self, pfad: str, status: int = 200, **eingaben) -> str:
        """Formular der Seite mit geänderten Eingaben abschicken (None lässt ein Feld weg)."""
        daten = {**basis._FormularLeser_daten(self._holen(pfad)), **eingaben}
        antwort = self.client.post(pfad, data=daten, follow_redirects=True)
        self.assertEqual(antwort.status_code, status, pfad)
        return antwort.data.decode()

    def _abbrechen(self, pfad: str) -> str:
        """Disqualifikation eingeben und auf der Bestätigungsseite „Abbrechen“ wählen."""
        daten = basis._FormularLeser_daten(self._senden(pfad, **{f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "fehlverhalten_hf"}))
        return self.client.post(pfad, data={**daten, "dq_abbrechen": "1"}).data.decode()

    def _konto(self, name: str, passwort: str) -> None:
        self.client = app_web.app.test_client()
        self.client.post("/", data={"benutzername": name, "passwort": passwort})

    def _seiten_ohne_anmeldung(self) -> dict[str, str]:
        seiten = {"ersteinrichtung": self._holen("/"),
                  "ersteinrichtung_fehler": self.client.post("/", data={"einrichtungs_code": "falsch"}).data.decode()}
        app_web.app.config["SHS_ADMIN_SETUP_CODE"] = ""
        seiten["ersteinrichtung_gesperrt"] = self._holen("/")
        app_web.app.config["SHS_ADMIN_SETUP_CODE"] = basis._EINRICHTUNGS_CODE
        db.admin_einrichten(self.conn, basis._ADMIN_NAME, basis._ADMIN_PASSWORT)
        db.benutzer_anlegen(self.conn, RICHTER, RICHTER_PW)
        seiten["anmeldung"] = self._holen("/")
        seiten["anmeldung_abgemeldet"] = self._holen("/?abgemeldet=1")
        seiten["anmeldung_fehler"] = self.client.post("/", data={"benutzername": "x", "passwort": "y"}).data.decode()
        seiten["lizenzen"] = self._holen("/lizenzen")
        seiten["fehlerseite"] = self._holen("/gibt-es-nicht", 404)
        seiten["anmeldung_abgelaufen"] = self.client.post("/ergebnisse", data={"csrf_token": "alt"}).data.decode()
        return seiten

    def _seiten_termin(self) -> dict[str, str]:
        """Seiten zu einem Termin. Was gespeichert wird, macht `_zurueck` wieder rückgängig."""
        bogen, seite = "/bewertungsbogen/{}/{}".format, "/teilnehmer/{}".format
        s = {
            "termin_waehlen": self._holen("/termin-waehlen"),
            "liste": self._holen("/teilnehmer"),
            "liste_offen": self._holen("/teilnehmer?offen=1"),
            "liste_suche": self._holen("/teilnehmer?q=testuser3"),
            "liste_nichts": self._holen("/teilnehmer?q=gibtesnicht"),
            "liste_gespeichert": self._holen(f"/teilnehmer?gespeichert={self.lang}&aenderung=1&letzter=1"),
            "seite_ed": self._holen(seite(self.ed)),
            "seite_dk": self._holen(seite(self.lang)),
            "seite_dq": self._holen(seite(self.dq)),
            "seite_abbruch": self._holen(seite(self.abbruch)),
            "seite_gespeichert": self._holen(seite(self.dk) + "?gespeichert=1"),
            "tabelle": self._holen("/ergebnisse"),
            "tabelle_gefiltert": self._holen("/ergebnisse?q=testuser3"),
            "tabelle_nichts": self._holen("/ergebnisse?q=gibtesnicht"),
            "tabelle_gespeichert": self._holen("/ergebnisse?gespeichert=2"),
            "tabelle_ohne_boegen": self._holen("/ergebnisse?boegen=keine"),
            "bogen_truemmer": self._holen(bogen(self.dk, T)),
            "bogen_flaeche": self._holen(bogen(self.ed, F) + "?von=liste"),
            "bogen_behaeltnis": self._holen(bogen(self.lang, B) + "?von=teilnehmer"),
            "bogen_gespeichert": self._holen(bogen(self.dk, T) + "?gespeichert=1"),
            "bogen_dq": self._holen(bogen(self.dq, F)),
            "bogen_abbruch": self._holen(bogen(self.abbruch, T)),
            "bogen_letzter": self._holen(bogen(self.dk, T) + "?q=bello"),
            "seite_fehler": self._senden(seite(self.ed), **{f"suche_{F}_{self.ed}": "45", f"anzeige_{F}_{self.ed}": ""}),
            "tabelle_fehler": self._senden("/ergebnisse", **{f"suche_{F}_{self.ed}": "84", f"anzeige_{F}_{self.ed}": "30"}),
            "bogen_fehler": self._senden(bogen(self.ed, F), **{f"suche_{F}_{self.ed}": "45", f"anzeige_{F}_{self.ed}": ""}),
            "dq_bestaetigen": self._senden(seite(self.ed), **{f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "sozialvertraeglichkeit"}),
            "dq_bestaetigen_umfang": self._senden(seite(self.ed), **{f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "fehlverhalten_hf"}),
            "termin_abweichung": self._senden(seite(self.ed), 409, termin="termin_zwei"),
            "termin_abweichung_unbekannt": self._senden(seite(self.ed), 409, termin="weg"),
            "fehlerseite": self._holen("/teilnehmer/999999", 404),
            "seite_veraltet": self._senden(seite(self.ed), 403, csrf_token="alt"),
            "tabelle_mehrere_fehler": self._senden("/ergebnisse", **{
                f"suche_{F}_{self.ed}": "84", f"anzeige_{F}_{self.ed}": "30", f"suche_{B}_{self.behaeltnis}": "40",
                f"dq_{self.zweithund}": "", f"dq_grund_{self.zweithund}": "fehlverhalten_hf"}),
            # mehrere Hundeführer mit zweitem Hund: Auswahl je Fall statt Knöpfe
            "dq_bestaetigen_auswahl": self._senden("/ergebnisse", **{
                f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "fehlverhalten_hf",
                f"dq_{self.fall2}": "1", f"dq_grund_{self.fall2}": "fehlverhalten_hf"}),
            "dq_abgebrochen": self._abbrechen(seite(self.ed)),
        }
        # Disziplinwahl (Marco 29.12.2026); „Alle zeigen“ am Ende, die übrigen Seiten zeigen wieder alles.
        for name, wahl, pfad in (
                ("liste_wahl", T, "/teilnehmer"), ("liste_wahl_offen", T, "/teilnehmer?offen=1"),
                ("liste_wahl_gespeichert", T, f"/teilnehmer?gespeichert={self.lang}&aenderung=1"),
                ("liste_wahl_teil", T, "/teilnehmer?q=testuser3"), ("liste_wahl_nichts", T, "/teilnehmer?q=ohnenummer"),
                ("liste_wahl_nichts_offen", T, "/teilnehmer?q=2&offen=1"), ("liste_wahl_zwei", f"{F},{B}", "/teilnehmer")):
            self.client.post("/disziplinwahl", data={"disziplinen": wahl})
            s[name] = self._holen(pfad)
        self.client.post("/disziplinwahl", data={"disziplinen": ""})
        # Konflikte: jemand anderes speichert zwischen Laden und Speichern.
        for name, pfad, zusatz in (("seite_konflikt", seite(self.ed), f"_{self.ed}"), ("tabelle_konflikt", "/ergebnisse", f"_{self.ed}"),
                                   ("bogen_konflikt", bogen(self.ed, F), f"_{self.ed}")):
            daten = basis._FormularLeser_daten(self._holen(pfad))
            db.eintragen_ergebnis(self.conn, self.ed, F, 50, 30)
            daten.update({f"suche_{F}{zusatz}": "41", f"anzeige_{F}{zusatz}": "22"})
            s[name] = self.client.post(pfad, data=daten).data.decode()
            self._zurueck()
        # Dasselbe mit allem auf einmal: Punkte, Status, Notiz und Position, dazu eine fremde Disqualifikation in der Tabelle.
        for name, pfad, zusatz in (("seite_konflikt_alles", seite(self.ed), f"_{self.ed}"), ("bogen_konflikt_alles", bogen(self.ed, F), f"_{self.ed}"),
                                   ("tabelle_konflikt_alles", "/ergebnisse", f"_{self.ed}")):
            daten = basis._FormularLeser_daten(self._holen(pfad))
            db.eintragen_ergebnis(self.conn, self.ed, F, 50, 30)
            db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
            db.setze_notiz(self.conn, self.ed, F, "Hund müde.\n" + "Wind aus Nordwest, Suche unterbrochen. " * 5)
            db.setze_skizze(self.conn, self.ed, F, 3)
            daten.update({f"suche_{F}{zusatz}": "41", f"anzeige_{F}{zusatz}": "22", f"dq{zusatz}": "1",
                          f"dq_grund{zusatz}": "sozialvertraeglichkeit", f"notiz_{self.ed}": "Eigene Notiz", f"position_{self.ed}": "9"})
            if name.startswith("tabelle"):
                db.setze_ergebnis_status(self.conn, self.behaeltnis, True, False)
                daten.update({f"suche_{B}_{self.behaeltnis}": "44", f"anzeige_{B}_{self.behaeltnis}": "33",
                              f"abbruch_{self.behaeltnis}": "krankheit"})
            s[name] = self.client.post(pfad, data=daten).data.decode()
            # Der Konflikt bleibt offen: nach einem Eingabefehler, ohne Haken, auf der Bestätigungsseite und nach „Abbrechen“.
            offen = basis._FormularLeser_daten(s[name])
            if name.startswith("tabelle"):
                s[f"{name}_fehler"] = self.client.post(pfad, data={**offen, f"suche_{F}_{self.zweithund}": "99"}).data.decode()
                s[f"{name}_ohne_haken"] = self.client.post(pfad, data=offen).data.decode()
                offen[f"uebernehmen_{self.ed}"] = "1"
            else:
                s[f"{name}_fehler"] = self.client.post(pfad, data={**offen, f"suche_{F}{zusatz}": "99"}).data.decode()
            rueckfrage = self.client.post(pfad, data=offen).data.decode()
            s[f"dq_bestaetigen_offen_{name.split('_')[0]}"] = rueckfrage
            s[f"{name}_abgebrochen"] = self.client.post(
                pfad, data={**basis._FormularLeser_daten(rueckfrage), "dq_abbrechen": "1"}).data.decode()
            db.setze_ergebnis_status(self.conn, self.ed, False, False)
            db.setze_ergebnis_status(self.conn, self.behaeltnis, False, False)
            db.setze_notiz(self.conn, self.ed, F, None)
            db.setze_skizze(self.conn, self.ed, F, None)
            self._zurueck()
        # Disqualifikation bestätigt: Die Meldung nennt die mitbetroffenen Starts als Links.
        for name, pfad, zusatz in (("seite_dq_gespeichert", seite(self.ed), f"_{self.ed}"), ("tabelle_dq_gespeichert", "/ergebnisse", f"_{self.ed}"),
                                   ("bogen_dq_gespeichert", bogen(self.ed, F), f"_{self.ed}")):
            daten = basis._FormularLeser_daten(self._senden(pfad, **{f"dq{zusatz}": "1", f"dq_grund{zusatz}": "fehlverhalten_hf"}))
            s[name] = self.client.post(pfad, data={**daten, f"dq_umfang_{self.ed}": "alle"}, follow_redirects=True).data.decode()
            self.assertIn("Auch disqualifiziert", s[name])
            for start in (self.ed, self.ed_zweit, self.zweithund):
                db.setze_ergebnis_status(self.conn, start, False, False)
            self._zurueck()
        s |= self._seiten_eigene_eingaben(bogen, seite)
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-12-12")  # bisherige PO
        s["seite_alte_po"] = self._holen(seite(self.ed))
        s["bogen_alte_po"] = self._holen(bogen(self.ed, F))
        db.set_veranstaltung(self.conn, verein="Verein der Spürhundefreunde Musterstadt-Beispielhausen e. V.",
                             datum="2027-03-13", ort="Beispielhausen an der Musterach")
        return s

    def _seiten_eigene_eingaben(self, bogen, seite) -> dict[str, str]:
        """Zweite Persona-Runde 25.12.2026: abgelehnte Notiz, Rücknahme, fehlendes Häkchen, abgelaufene Anmeldung."""
        notiz = "Hund arbeitet ruhig und selbständig, zeigt am dritten Versteck passiv an.\n" + "Donaudampfschiffahrt" * 8
        pfad = bogen(self.ed, F)
        daten = basis._FormularLeser_daten(self._holen(pfad))
        db.setze_notiz(self.conn, self.ed, F, "Notiz von jemand anderem")
        db.setze_skizze(self.conn, self.ed, F, 3)
        daten.update({f"notiz_{self.ed}": notiz, f"position_{self.ed}": "9"})
        s = {"bogen_notiz_konflikt": self.client.post(pfad, data=daten).data.decode()}
        db.setze_notiz(self.conn, self.ed, F, None)
        db.setze_skizze(self.conn, self.ed, F, None)
        s["seite_ohne_haekchen"] = self._senden(seite(self.ed), **{f"dq_grund_{self.ed}": "fehlverhalten_hf"})
        s["tabelle_ohne_haekchen"] = self._senden("/ergebnisse", **{f"dq_grund_{self.ed}": "fehlverhalten_hf"})
        frei = {f"dq_{self.fall2}": None, f"dq_grund_{self.fall2}": ""}
        db.setze_status_mehrere(self.conn, {self.fall2: "fehlverhalten_hf"})
        s["dq_ruecknahme"] = self._senden("/ergebnisse", **frei)
        s["dq_aenderungen"] = self._senden("/ergebnisse", **frei, **{f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "fehlverhalten_hf"})
        db.setze_status_mehrere(self.conn, {self.fall2: None})

        angemeldet = self.client
        with angemeldet.session_transaction() as sitzung:
            konto = sitzung["benutzername"]
        for name, pfad, eingaben in (
                ("seite", seite(self.lang), {f"suche_{F}_{self.lang}": "41", f"anzeige_{F}_{self.lang}": "22", f"abbruch_{self.lang}": "krankheit"}),
                ("bogen", bogen(self.lang, B), {f"suche_{B}_{self.lang}": "41", f"notiz_{self.lang}": notiz}),
                ("tabelle", "/ergebnisse", {f"suche_{F}_{t['id']}": "41" for t in db.list_teilnehmer(self.conn)})):
            self.client = angemeldet
            daten = {**basis._FormularLeser_daten(self._holen(pfad)), **eingaben}
            self.client = app_web.app.test_client()
            s[f"abgelaufen_{name}"] = self.client.post(pfad, data=daten, headers={"Origin": "http://localhost"}).data.decode()
            daten = {**basis._FormularLeser_daten(s[f"abgelaufen_{name}"]), "benutzername": konto}
            s[f"abgelaufen_{name}_passwort"] = self.client.post("/", data={**daten, "passwort": "falsch"}).data.decode()
            daten["passwort"] = RICHTER_PW if konto == RICHTER else basis._ADMIN_PASSWORT
            s[f"eingaben_{name}"] = self.client.post("/", data=daten).data.decode()
            s[f"eingaben_{name}_zurueck"] = self.client.post(
                pfad, data={**basis._FormularLeser_daten(s[f"eingaben_{name}"]), "termin_wechseln": "anmeldung"}).data.decode()
        self.client = angemeldet
        s["seite_veraltet_werte"] = self.client.post(
            seite(self.ed), headers={"Origin": "http://localhost"},
            data={**basis._FormularLeser_daten(self._holen(seite(self.ed))), "csrf_token": "alt", f"suche_{F}_{self.ed}": "41"}).data.decode()
        return s

    def _zurueck(self) -> None:
        self.conn.execute("UPDATE ergebnisse SET suche_flaechensuche = NULL, anzeige_flaechensuche = NULL WHERE teilnehmer_id = ?", (self.ed,))
        self.conn.execute("DELETE FROM web_aenderungen")
        self.conn.commit()

    def _seiten_verwaltung(self) -> dict[str, str]:
        def datei():
            return {"sqlite_datei": (io.BytesIO(b""), "termin.sqlite")}

        def hochladen(pfad, daten):
            return self.client.post(pfad, data=daten, content_type="multipart/form-data").data.decode()

        self.export_ergebnis = basis._termin_info("termin_zwei", verein="Testverein", ort="Musterstadt", anzahl_teilnehmer=3)
        self.import_bericht = db.ImportBericht(
            aktualisiert=9, unveraendert=3, ohne_startnummer_uebersprungen=["Ohnenummer, Olga"], nicht_gefunden=[7, 8],
            abweichungen=["Nr. 5: im Web Muster, Anna (Rex), in der Datei Beispiel, Bernd (Bello)"],
            im_web_leer=["Nr. 2 Testuser2, Ben: Behältnisstrecke"], notizen_uebernommen=3)
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        konto_pfad, termin_pfad = "/admin/benutzer/loeschen", "/admin/termine/{}/loeschen".format

        def abschicken(pfad, daten):
            return self.client.post(pfad, data=daten, follow_redirects=True).data.decode()

        def bestaetigen(pfad, seite):
            return abschicken(pfad, {**basis._FormularLeser_daten(seite), "bestaetigt": "1"})

        loeschen = {
            "termin_loeschen": abschicken(termin_pfad(basis._TEST_SCHEMA), {}),
            "termin_loeschen_geaendert": abschicken(termin_pfad(basis._TEST_SCHEMA), {"bestaetigt": "1", "stand": "alt"}),
            "termin_geloescht": bestaetigen(termin_pfad("termin_zwei"), abschicken(termin_pfad("termin_zwei"), {})),
            "termin_schon_geloescht": abschicken(termin_pfad("termin_77"), {"bestaetigt": "1"}),
            "benutzer_loeschen": abschicken(konto_pfad, {"benutzername": "helfer"}),
            "benutzer_loeschen_geaendert": abschicken(konto_pfad, {"benutzername": "helfer", "bestaetigt": "1", "stand": "alt"}),
            "benutzer_letzter_admin": abschicken(konto_pfad, {"benutzername": basis._ADMIN_NAME})}
        with patch_web("_listen_zeilen", side_effect=KeyError("unlesbar")), self.assertLogs(app_web.app.logger, "ERROR"):
            loeschen["termin_loeschen_ohne_zahlen"] = abschicken(termin_pfad(basis._TEST_SCHEMA), {})
        loeschen["benutzer_geloescht"] = bestaetigen(konto_pfad, loeschen["benutzer_loeschen"])
        db.benutzer_anlegen(self.conn, "zweite.leitung", "leitungspasswort", ist_admin=True)
        loeschen["benutzer_loeschen_eigenes"] = abschicken(konto_pfad, {"benutzername": basis._ADMIN_NAME})
        db.benutzer_loeschen(self.conn, "zweite.leitung")
        self.termine.append(basis._termin_info("termin_zwei", verein="Beispielverein", ort="Beispielstadt", datum="2027-04-17",
                                               anzahl_teilnehmer=12))
        # Nichts übernommen, Datei eines anderen Termins; dazu ein Termin, dessen Daten sich nicht lesen lassen.
        bericht, self.import_bericht = self.import_bericht, db.ImportBericht(
            aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[7, 8])
        loeschen["termine_verwalten_nichts_uebernommen"] = hochladen("/admin/termine/termin_zwei/zurueckholen", {
            "sqlite_datei": basis.TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Verein mit einem anderen Namen", "2026-09-19")})
        self.import_bericht = bericht
        self.termine.append(basis._termin_info("termin_9", id=9, lesbar=False))
        loeschen["termine_verwalten_nicht_lesbar"] = self._holen("/admin/termine")
        loeschen["termin_loeschen_nicht_lesbar"] = abschicken(termin_pfad("termin_9"), {})
        self.termine.pop()
        return loeschen | {
            "termine_verwalten": self._holen("/admin/termine"),
            "termine_verwalten_fehler": hochladen("/admin/termine/veroeffentlichen", {}),
            "termine_verwalten_veroeffentlicht": hochladen("/admin/termine/veroeffentlichen", datei()),
            "termine_verwalten_zurueckgeholt": hochladen("/admin/termine/termin_zwei/zurueckholen", datei()),
            "benutzer": self._holen("/admin/benutzer"),
            "benutzer_fehler": self.client.post("/admin/benutzer", data={"benutzername": "neu", "passwort": "kurz"}).data.decode(),
        }

    def alle_seiten(self) -> dict[str, str]:
        seiten = {f"ohne/{k}": v for k, v in self._seiten_ohne_anmeldung().items()}
        self._termin_fuellen()
        zwei = [basis._termin_info(basis._TEST_SCHEMA, verein="Verein der Spürhundefreunde Musterstadt-Beispielhausen e. V.",
                                   ort="Beispielhausen an der Musterach", datum="2027-03-13", anzahl_teilnehmer=60),
                basis._termin_info("termin_zwei", verein="Beispielverein", ort="Beispielstadt", datum="2027-04-17",
                                   anzahl_teilnehmer=12)]
        for rolle, name, passwort in (("richter", RICHTER, RICHTER_PW), ("admin", basis._ADMIN_NAME, basis._ADMIN_PASSWORT)):
            self.termine = list(zwei)
            self._konto(name, passwort)
            self.client.post("/termin-waehlen", data={"schema_name": basis._TEST_SCHEMA})
            seiten.update({f"{rolle}/{k}": v for k, v in self._seiten_termin().items()})
            if rolle == "admin":
                seiten.update({f"{rolle}/{k}": v for k, v in self._seiten_verwaltung().items()})
            with patch.object(db, "oeffne_termin_postgres", side_effect=RuntimeError("gestört")), \
                    self.assertLogs(app_web.app.logger, "ERROR"):
                seiten[f"{rolle}/termin_waehlen_nicht_geoeffnet"] = self._holen("/teilnehmer")
            self.client.post("/termin-waehlen", data={"schema_name": basis._TEST_SCHEMA})
            self.termine = []
            seiten[f"{rolle}/termin_waehlen_leer"] = self._holen("/termin-waehlen")
            if rolle == "admin":
                seiten[f"{rolle}/termine_verwalten_leer"] = self._holen("/admin/termine")
        # Termin ohne Teilnehmer
        self.termine = zwei[:1]
        self.conn.execute("DELETE FROM ergebnisse")
        self.conn.execute("DELETE FROM teilnehmer")
        self.conn.commit()
        seiten["admin/liste_leer"] = self._holen("/teilnehmer?termin=einzig")
        seiten["admin/tabelle_leer"] = self._holen("/ergebnisse")
        return seiten


class TestFormulareUndZiele(_Seiten):
    """Die Umgestaltung ändert nur das Aussehen: Jede Seite hat weiter alle Formulare, Felder, Knöpfe und Links."""

    maxDiff = None

    def test_alles_vom_bisherigen_stand_ist_noch_da(self):
        alt = json.loads(BESTAND.read_text(encoding="utf-8"))
        neu = {name: _bestand(html) for name, html in self.alle_seiten().items()}
        self.assertEqual(set(alt) - set(neu), set())
        for name, seite in alt.items():
            with self.subTest(seite=name):
                # Sprungmarken innerhalb der Seite prüft test_ids_eindeutig_und_verweise_haben_ein_ziel
                self.assertEqual({k for k in seite["links"] if not k.startswith("#")} - set(neu[name]["links"]), set())
                # Neu am Knopf des Termins: wann er hochgeladen wurde.
                if name.endswith("/termin_waehlen"):
                    zeit = r"hochgeladen (heute|am \d\d\.\d\d\.\d{4}) um \d{1,2}:\d\d Uhr$"
                    knoepfe = [f for n in neu[name]["formulare"] for f in n["felder"] if "Teilnehmer" in f.get("text", "")]
                    self.assertTrue(knoepfe)
                    for knopf in knoepfe:
                        self.assertRegex(knopf["text"], zeit)
                        knopf["text"] = re.sub(zeit, "", knopf["text"]).strip()
                for formular in seite["formulare"]:
                    formular = _heutige_namen(formular, neu[name]["formulare"])
                    # Bewusst geändert: Der Name des zu löschenden Kontos steht im Formularfeld statt in der Adresse.
                    konto = re.fullmatch(r"/admin/benutzer/(.+)/loeschen", formular["ziel"])
                    if konto:
                        formular = {**formular, "ziel": "/admin/benutzer/loeschen", "felder": [
                            *formular["felder"], {"art": "hidden", "name": "benutzername", "wert": unquote(konto[1])}]}
                    # Ebenso: Mit einer Auswahl je Hundeführer heißt der Knopf „Auswahl übernehmen“.
                    if any(f["art"] == "radio" and f["name"].startswith("dq_umfang_") for f in formular["felder"]):
                        formular = {**formular, "felder": [
                            {**f, "text": "Auswahl übernehmen"} if f["art"] == "button" and not f["name"] else f
                            for f in formular["felder"]]}
                    # Das Anmeldeformular steht auch auf der Antwort auf ein Speichern mit abgelaufener Anmeldung und nennt
                    # deshalb sein Ziel; nach einem Fehler bleibt der Benutzername stehen.
                    if name.startswith("ohne/anmeldung"):
                        formular = {**formular, "ziel": "/"}
                    # Marco 25.12.2026: Nach einem Konflikt bleibt auch auf Bogen und Tabelle die eigene Eingabe im Feld. Der
                    # gezeigte Stand des anderen steht in einem eigenen Feld gezeigt_*, der geladene bleibt unverändert.
                    if name.endswith(("/bogen_konflikt", "/tabelle_konflikt", "/seite_konflikt")):
                        eigene = {f"suche_{F}_{self.ed}": "41", f"anzeige_{F}_{self.ed}": "22", f"geladen_{self.ed}": ",|0|"}
                        gezeigt = (f"gezeigt_{self.ed}", "50,30||")
                        self.assertTrue(any({"art": "hidden", "name": gezeigt[0], "wert": gezeigt[1]} in f["felder"]
                                            for f in neu[name]["formulare"]), gezeigt)
                        formular = {**formular, "felder": [{**f, "wert": eigene.get(f["name"], f.get("wert"))} if "wert" in f else f
                                                           for f in formular["felder"]]}
                    getippt = {"ohne/anmeldung_fehler": "x", "admin/benutzer_fehler": "neu"}.get(name)
                    if getippt:
                        formular = {**formular, "felder": [
                            {**f, "wert": getippt} if f["name"] == "benutzername" and f["art"] == "text" else f
                            for f in formular["felder"]]}
                    kandidaten = [f for f in neu[name]["formulare"]
                                  if all(f[k] == formular[k] for k in ("methode", "ziel", "art"))]
                    self.assertTrue(kandidaten, formular["ziel"])
                    fehlend = min(([feld for feld in formular["felder"] if feld not in k["felder"]] for k in kandidaten),
                                  key=len)
                    self.assertEqual(fehlend, [])
                    # Die Eingabetaste löst den ersten Knopf aus: gleiche Knöpfe in gleicher Reihenfolge.
                    # Neue Starts in den Testdaten bringen in der Tabelle eigene Knöpfe mit, die zählen nicht.
                    alte = _absendeknoepfe(formular)
                    knoepfe = [[k for k in _absendeknoepfe(f) if k in alte] for f in kandidaten]
                    if name.endswith("/bogen_behaeltnis"):  # „weiter mit <Disziplin>“ steht jetzt in der Leiste am Hauptknopf
                        alte, knoepfe = [alte[0], *sorted(alte[1:])], [k[:1] + sorted(k[1:]) for k in knoepfe]
                    self.assertIn(alte, knoepfe)
                    self.assertIn(alte[:1], [_absendeknoepfe(f)[:1] for f in kandidaten])

    def test_versteckte_schutzfelder_stehen_in_jedem_formular_genau_einmal(self):
        for name, html in self.alle_seiten().items():
            for formular in _bestand(html)["formulare"]:
                if formular["methode"] != "post":
                    continue
                with self.subTest(seite=name, ziel=formular["ziel"]):
                    namen = [f["name"] for f in formular["felder"]]
                    self.assertEqual(namen.count("csrf_token"), 1)
                    self.assertLessEqual(namen.count("termin"), 1)

    def test_ids_eindeutig_und_verweise_haben_ein_ziel(self):
        for name, html in self.alle_seiten().items():
            with self.subTest(seite=name):
                ids = re.findall(r'\sid="([^"]+)"', html)
                self.assertEqual(len(ids), len(set(ids)))
                verweise = re.findall(r'\s(?:for|form|aria-describedby|aria-labelledby)="([^"]+)"', html)
                self.assertEqual((set(verweise) | set(re.findall(r'\shref="#([^"]+)"', html))) - set(ids), set())
                self.assertNotIn("<script", html)
                self.assertNotRegex(html, r'(?:src|href|url\()\s*=?\s*["\']?https?://')


class TestTexte(_Seiten):
    def test_anrede_du_auf_allen_seiten(self):
        """Marco 25.12.2026: Die Weboberfläche spricht mit „du“ an - auch in Tooltips und für Bildschirmleser. Zurzeit
        kommt „Sie“ auch als Fürwort für Dinge nirgends vor; einen solchen Satz hier als Ausnahme eintragen."""
        for name, html in self.alle_seiten().items():
            text = re.sub(r"<style>.*?</style>", " ", html, flags=re.S)
            attribute = re.findall(r'\s(?:title|alt|placeholder|aria-label|content)="([^"]*)"', text)
            text = " ".join(" ".join([re.sub(r"<[^>]+>", " ", text), *attribute]).split())
            with self.subTest(seite=name):
                self.assertEqual(re.findall(r".{0,40}\b(?:Sie|Ihr|Ihre[mnrs]?|Ihnen)\b.{0,40}", text), [])

    def test_vorgaben_im_bogen_stehen_offen_da(self):
        """Was der Richter beim Bewerten wissen muss, ist nicht zugeklappt: Verleitungen (unter den Punktefeldern) und
        wofür Disqualifikation und Abbruch gelten."""
        ganze_pruefung = "Disqualifiziert und Abbruch gelten für die ganze Prüfung, nicht nur für diese Disziplin."
        alle_starts = ("Eine Disqualifikation gilt für alle Starts des Hundes, bei unsportlichem Verhalten für alle Starts des "
                       "Hundeführers.")
        seiten = self.alle_seiten()
        for name, dreikampf, neue_po, verleitung in (
                ("bogen_behaeltnis", True, True, "Verleitungen LK 3"), ("bogen_truemmer", True, True, "LK 1: keine Verleitungen"),
                ("bogen_flaeche", False, True, "LK 1: keine Verleitungen"), ("bogen_alte_po", False, False, "LK 1: keine Verleitungen")):
            with self.subTest(name):
                offen = " ".join(re.sub(r"<details.*?</details>", "", seiten[f"richter/{name}"], flags=re.S).split())
                self.assertEqual(ganze_pruefung in offen, dreikampf)
                self.assertEqual(alle_starts in offen, neue_po)
                self.assertLess(offen.index('id="anzeige"'), offen.index(verleitung))
                self.assertLess(offen.index(verleitung), offen.index('id="dq_grund"'))
                self.assertIn("Ein Abbruch braucht einen Grund.", offen)

    def test_vorgaben_der_einzelseite_und_der_tabelle_stehen_offen_da(self):
        seiten = self.alle_seiten()
        ganze_pruefung, grund = "Disqualifiziert und Abbruch gelten für die ganze Prüfung.", "Ein Abbruch braucht einen Grund."
        for name, texte, nicht in (
                ("seite_dk", (ganze_pruefung, grund), ()), ("seite_ed", (grund,), (ganze_pruefung,)),
                ("tabelle", ("Punkte werden bei Disqualifikation gespeichert, aber nicht gewertet.",), ())):
            offen = " ".join(re.sub(r"<details.*?</details>", "", seiten[f"richter/{name}"], flags=re.S).split())
            for text in texte:
                self.assertIn(text, offen, name)
            for text in nicht:
                self.assertNotIn(text, offen, name)

    def test_zitate_im_handbuch_stehen_so_im_web(self):
        """Marco 25.12.2026: „du“ auch in den Web-Texten, die das Handbuch im Wortlaut zitiert."""
        handbuch = (Path(__file__).resolve().parent / "docs" / "HANDBUCH.md").read_text(encoding="utf-8")
        teil = "".join(re.findall(r"^## (?:11|12)\. .*?(?=^## |\Z)", handbuch, re.S | re.M))  # die beiden Web-Kapitel
        zitate = re.findall(r"„([^„“]+)“", " ".join(teil.split()))
        self.assertGreater(len(zitate), 50)
        zitate.remove("Ihre Verbindung ist nicht privat")  # sagt der Browser
        self.assertEqual([z for z in zitate if re.search(r"\b(?:Sie|Ihr|Ihre[mnrs]?|Ihnen)\b", z)], [])
        self.assertIn("Du bist abgemeldet.", zitate)

    def test_einzelseite_nennt_den_stand_nur_einmal(self):
        seiten = self.alle_seiten()
        for name, zusatz in (("seite_ed", False), ("seite_dk", False), ("seite_dq", True), ("seite_abbruch", True)):
            self.assertEqual("Aktuell gespeichert:" in seiten[f"richter/{name}"], zusatz, name)

    def test_loeschseite_nennt_angefangene_starts(self):
        html = " ".join(self.alle_seiten()["admin/termin_loeschen"].split())
        self.assertRegex(html, r"\d+ Starts?, (?:davon )?\d+ bewertet[^<]*, 1 angefangen")


class TestSymbole(unittest.TestCase):
    def test_symbole_sind_die_der_desktop_version(self):
        """templates/_symbole.html enthält Kopien aus symbole/ (die Web-Version liefert den Ordner nicht aus)."""
        ordner = Path(__file__).resolve().parent
        vorlage = (ordner / "templates" / "_symbole.html").read_text(encoding="utf-8")
        verwendet = set()
        for datei in (ordner / "templates").glob("*.html"):
            verwendet |= set(re.findall(r"\bsymbol\('([\w-]+)'\)|eintrag\('\w+', '([\w-]+)'", datei.read_text(encoding="utf-8")))
        with app_web.app.app_context():
            symbol = app_web.app.jinja_env.from_string('{% import "_symbole.html" as s %}{{ s.symbol(name) }}')
            for name in sorted({a or b for a, b in verwendet}):
                with self.subTest(symbol=name):
                    self.assertIn(name, vorlage)
                    html = symbol.render(name=name)
                    formen = re.findall(r'<(?:path|circle|rect|line|polyline)\b[^>]*', html)
                    self.assertTrue(formen)
                    original = ordner / "symbole" / f"{name}.svg"
                    if original.exists():
                        pfade = set(re.findall(r'\bd="([^"]+)"', original.read_text(encoding="utf-8")))
                        pfade.discard("M0 0h24v24H0z")  # unsichtbarer Rahmen mancher Tabler-Dateien
                        self.assertEqual({d for f in formen for d in re.findall(r'\bd="([^"]+)"', f)}, pfade)


class TestNaechsterOffener(_Seiten):
    """Weg „Nächster offener Start“ in Liste und Einzelseite: Reihenfolge der Start-Nr. ab dem gespeicherten Start."""

    def test_reihenfolge(self):
        db.admin_einrichten(self.conn, basis._ADMIN_NAME, basis._ADMIN_PASSWORT)
        self._termin_fuellen(starts=6)
        self._konto(basis._ADMIN_NAME, basis._ADMIN_PASSWORT)

        def naechster(pfad):
            treffer = re.search(r'<a class="knopf" href="/teilnehmer/(\d+)">Nächster offener Start', self._holen(pfad))
            return int(treffer.group(1)) if treffer else None

        self.assertEqual(naechster("/teilnehmer"), self.lang)  # Nr. 2 ist teilweise bewertet
        self.assertEqual(naechster(f"/teilnehmer?gespeichert={self.lang}&aenderung=1"), self.ed)
        # 15 ist disqualifiziert, 16 abgebrochen
        self.assertEqual(naechster(f"/teilnehmer?gespeichert={self.behaeltnis}&aenderung=1"), self.fall2)
        self.assertEqual(naechster(f"/teilnehmer?gespeichert={self.fall2 + 1}&aenderung=1"), self._ohne_nummer())  # am Ende
        self.assertEqual(naechster(f"/teilnehmer?gespeichert={self._ohne_nummer()}&aenderung=1"), self.lang)  # wieder von vorn
        self.assertIsNone(naechster("/teilnehmer?q=testuser3"))
        for wert in ("abc", "²", "99999999999999999999", "-1"):
            self.assertEqual(naechster(f"/teilnehmer?gespeichert={wert}"), self.lang, wert)
        self.assertIsNone(naechster(f"/teilnehmer/{self.ed}"))  # Einzelseite nur nach dem Speichern
        self.assertEqual(naechster(f"/teilnehmer/{self.ed}?gespeichert=1"), self.ed_zweit)
        # Ist nur noch dieser Start selbst offen, führt die Einzelseite nicht wieder auf sich selbst.
        for t in db.list_teilnehmer(self.conn):
            if t["id"] != self.ed:
                db.setze_ergebnis_status(self.conn, t["id"], False, True, abbruch_grund="krankheit")
        self.assertEqual(naechster("/teilnehmer"), self.ed)
        self.assertIsNone(naechster(f"/teilnehmer/{self.ed}?gespeichert=1"))

    def test_starts_ohne_nummer_am_ende_der_liste(self):
        db.admin_einrichten(self.conn, basis._ADMIN_NAME, basis._ADMIN_PASSWORT)
        self._termin_fuellen(starts=20)
        self._konto(basis._ADMIN_NAME, basis._ADMIN_PASSWORT)
        liste = re.findall(r'<a [^>]*href="/teilnehmer/(\d+)"[^>]*>(?!Nächster)', self._holen("/teilnehmer"))
        tabelle = re.findall(r'id="zeile-(\d+)"', self._holen("/ergebnisse"))
        self.assertEqual(list(dict.fromkeys(liste)), tabelle)
        self.assertEqual(tabelle[-1], str(self._ohne_nummer()))

    def _ohne_nummer(self) -> int:
        return next(t["id"] for t in db.list_teilnehmer(self.conn) if t["nachname"] == "Ohnenummer")


class TestFehlerseiten(_Seiten):
    def test_fehlerseiten_im_aussehen_der_web_version(self):
        self.assertIn("<h1>Seite nicht gefunden</h1>", self._holen("/gibt-es-nicht", 404))
        antwort = self.client.get("/logout")
        self.assertEqual(antwort.status_code, 405)
        self.assertIn("POST", antwort.headers["Allow"])
        self.assertIn("script-src 'none'", antwort.headers["Content-Security-Policy"])
        self.assertIn("Zur Anmeldung", antwort.data.decode())
        self.assertEqual(self.client.get("/api/gibt-es-nicht").get_json()["fehler"] != "", True)

    def test_abgelaufene_anmeldung_und_veraltete_seite(self):
        abgelaufen = self.client.post("/ergebnisse", data={"csrf_token": "alt"})
        self.assertEqual(abgelaufen.status_code, 403)
        self.assertIn("Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert.", abgelaufen.data.decode())
        db.admin_einrichten(self.conn, basis._ADMIN_NAME, basis._ADMIN_PASSWORT)
        db.benutzer_anlegen(self.conn, RICHTER, RICHTER_PW)
        self._konto(RICHTER, RICHTER_PW)
        self.assertIn("Diese Seite war veraltet. Es wurde nichts gespeichert.",
                      self.client.post("/ergebnisse", data={"csrf_token": "alt"}).data.decode())
        kein_zugriff = self.client.get("/admin/termine")
        self.assertEqual(kein_zugriff.status_code, 403)
        self.assertIn("Dein Konto darf diese Seite nicht öffnen.", kein_zugriff.data.decode())


@contextlib.contextmanager
def seiten_server(seiten: dict[str, str], zusatz: dict[str, str] | None = None):
    """Liefert die Seiten unter /_seite/<Name>, `zusatz` unter /_zusatz/<Name> und /static über einen lokalen Server
    aus (die Schrift muss echt geladen werden, sonst stimmen die Breiten nicht)."""
    from werkzeug.serving import make_server

    statisch = app_web.app.wsgi_app
    ablage = {f"/_seite/{k}": v for k, v in seiten.items()} | {f"/_zusatz/{k}": v for k, v in (zusatz or {}).items()}

    def wsgi(environ, start_response):
        inhalt = ablage.get(environ.get("PATH_INFO", ""))
        if inhalt is None:
            return statisch(environ, start_response)
        koerper = inhalt.encode()
        start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(koerper)))])
        return [koerper]

    server = make_server("127.0.0.1", 0, wsgi, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()


#: Misst jede Seite in einem Rahmen der angegebenen Breite. Bedienelemente: alles Antippbare und Sichtbare; ein
#: Häkchen oder Radio-Knopf in einer Beschriftung zählt mit deren Fläche. Links mitten im Fließtext sind ausgenommen
#: (Klasse „im-text“, wie in WCAG 2.5.8).
_MESSEN = """<!DOCTYPE html><meta charset="utf-8"><body><script>
const AUFTRAEGE = %s;
const pause = ms => new Promise(r => setTimeout(r, ms));
onload = async () => {
  const funde = [];
  for (const [name, breite] of AUFTRAEGE) {
    const rahmen = document.createElement("iframe");
    rahmen.style = `width:${breite}px;height:844px;border:0`;
    rahmen.src = "/_seite/" + name;
    await new Promise(r => { rahmen.onload = r; document.body.append(rahmen); });
    const d = rahmen.contentDocument, w = rahmen.contentWindow;
    await d.fonts.ready;
    if (!d.fonts.check('16px "Atkinson Hyperlegible Next"')) funde.push([name, breite, "Schrift fehlt", ""]);
    d.querySelectorAll("header details").forEach(e => e.open = true);
    const inhalt = d.documentElement;
    if (inhalt.scrollWidth > inhalt.clientWidth) {
      const zu_breit = [...d.querySelectorAll("body *")].filter(e => e.getBoundingClientRect().right > inhalt.clientWidth + 1
        && !e.closest(".tabellenrahmen"));
      funde.push([name, breite, "rollt seitlich", inhalt.scrollWidth + " " + zu_breit.slice(0, 3).map(e => e.outerHTML.slice(0, 90)).join(" / ")]);
    }
    for (const e of d.querySelectorAll("a[href], button, input:not([type=hidden]), select, textarea, summary")) {
      if (e.classList.contains("im-text") || !e.checkVisibility({visibilityProperty: true})) continue;
      if (/^(text|number|password|select|textarea)/.test(e.type || "") && parseFloat(w.getComputedStyle(e).fontSize) < 16)
        funde.push([name, breite, "Schrift im Feld unter 16 px", e.outerHTML.slice(0, 90)]);
      let flaeche = e;
      if (/^(checkbox|radio)$/.test(e.type || "")) flaeche = e.closest("label") || e;
      const r = flaeche.getBoundingClientRect();
      if (r.height < 43.5 || r.width < 43.5)
        funde.push([name, breite, "Tippfläche zu klein", `${Math.round(r.width)}x${Math.round(r.height)} ` + e.outerHTML.slice(0, 90)]);
    }
    rahmen.remove();
  }
  const pre = document.createElement("pre");
  pre.id = "ergebnis"; pre.textContent = JSON.stringify(funde);
  document.body.append(pre);
};
</script>"""


@unittest.skipUnless(basis._EDGE, "braucht Microsoft Edge")
class TestMasse(_Seiten):
    BREITEN = (320, 360, 390, 430)

    def _messen(self, seiten: dict[str, str], breiten) -> list:
        return self._edge(seiten, _MESSEN % json.dumps([[name, breite] for name in seiten for breite in breiten]))

    def _edge(self, seiten: dict[str, str], messseite: str):
        """Ergebnis (JSON im Element #ergebnis) einer Messseite, die die Seiten in Rahmen lädt."""
        with seiten_server(seiten, {"messen": messseite}) as adresse, \
                tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profil:
            dom = subprocess.run(
                [basis._EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={profil}", "--window-size=1200,900",
                 "--virtual-time-budget=120000", "--dump-dom", f"{adresse}/_zusatz/messen"],
                capture_output=True, timeout=240, check=True).stdout.decode("utf-8", "replace")
        treffer = re.search(r'<pre id="ergebnis">(.*?)</pre>', dom, re.S)
        self.assertIsNotNone(treffer, dom[-800:])
        import html
        return json.loads(html.unescape(treffer.group(1)))

    def test_handy_ohne_seitliches_rollen_und_mit_grossen_tippflaechen(self):
        funde = self._messen(self.alle_seiten(), self.BREITEN)
        self.assertEqual(funde, [], "\n".join(map(str, funde[:40])))

    def test_tablet_und_pc_ohne_seitliches_rollen(self):
        funde = [f for f in self._messen(self.alle_seiten(), (768, 1024, 1366, 1920)) if f[2] != "Tippfläche zu klein"]
        self.assertEqual(funde, [], "\n".join(map(str, funde[:40])))


#: Führt Ausdrücke in Seiten fester Größe aus: [Name, Seite mit Sprungmarke, Breite, Höhe, Ausdruck] -> {Name: Ergebnis}.
#: `r(css)` liefert das Rechteck eines Elements, `sicht` die Höhe des Bildschirms.
_AUSWERTEN = """<!DOCTYPE html><meta charset="utf-8"><body style="margin:0"><script>
const AUFTRAEGE = %s;
onload = async () => {
  const werte = {};
  for (const [name, seite, breite, hoehe, ausdruck] of AUFTRAEGE) {
    const rahmen = document.createElement("iframe");
    rahmen.style = `width:${breite}px;height:${hoehe}px;border:0;display:block`;
    rahmen.src = "/_seite/" + seite;
    await new Promise(r => { rahmen.onload = r; document.body.append(rahmen); });
    const d = rahmen.contentDocument, w = rahmen.contentWindow, r = css => d.querySelector(css).getBoundingClientRect();
    await d.fonts.ready;
    if (w.location.hash) { const ziel = w.location.hash; w.location.hash = ""; w.location.hash = ziel; }
    await new Promise(r => setTimeout(r, 60));
    try { werte[name] = new Function("d", "w", "r", "sicht", ausdruck)(d, w, r, hoehe); }
    catch (fehler) { werte[name] = "" + fehler; }
    rahmen.remove();
  }
  const pre = document.createElement("pre");
  pre.id = "ergebnis"; pre.textContent = JSON.stringify(werte);
  document.body.append(pre);
};
</script>"""


@unittest.skipUnless(basis._EDGE, "braucht Microsoft Edge")
class TestOhneRollen(TestMasse):
    """Was am Handy (360x640, abzüglich der Leisten des Browsers rund 560 px) und am Laptop ohne Rollen zu sehen ist
    (UX-Test Web 25.12.2026)."""

    test_handy_ohne_seitliches_rollen_und_mit_grossen_tippflaechen = None
    test_tablet_und_pc_ohne_seitliches_rollen = None

    def _auswerten(self, seiten, auftraege) -> dict:
        return self._edge(seiten, _AUSWERTEN % json.dumps(auftraege))

    def test_wichtiges_im_ersten_bildschirm(self):
        seiten = self.alle_seiten()
        handy = []
        meldung = "const m = r('.karte-erfolg'); return [Math.round(m.top), Math.round(m.bottom), sicht]"
        for name in ("liste_gespeichert", "liste_wahl_gespeichert", "seite_gespeichert", "bogen_gespeichert"):
            handy.append([f"Meldung {name}", f"richter/{name}", 360, 560, meldung])
        handy.append(["Meldung tabelle", f"richter/tabelle_gespeichert#zeile-{self.behaeltnis}", 360, 560, meldung])
        for name in ("benutzer_geloescht", "termin_geloescht"):
            handy.append([f"Meldung {name}", f"admin/{name}", 360, 560, meldung])
        handy.append(["Treffer", "richter/liste_suche", 360, 560,
                      "const t = r('.teilnehmer-eintrag'); return [Math.round(t.top), Math.round(t.bottom), sicht]"])
        handy.append(["Treffer mit Wahl", "richter/liste_wahl_teil", 360, 560,
                      "const t = r('.teilnehmer-eintrag'); return [Math.round(t.top), Math.round(t.bottom), sicht]"])
        handy.append(["Kein Treffer in der Wahl", "richter/liste_wahl_nichts", 360, 560, """
            const k = r('.wahl-hinweis');
            return [Math.round(k.top), Math.round(k.bottom), sicht];"""])
        for name in ("bogen_truemmer", "bogen_flaeche", "bogen_behaeltnis", "bogen_dq", "seite_dk", "seite_ed"):
            handy.append([f"Punktfeld {name}", f"richter/{name}", 360, 560,
                          "const f = r('.punktefeld'); return [Math.round(f.top), Math.round(f.bottom), Math.round(r('.daumenleiste').top)]"])
            handy.append([f"Speichern {name}", f"richter/{name}", 360, 560,
                          "const k = r('.daumenleiste button'); return [Math.round(k.top), Math.round(k.bottom), sicht]"])
        for name in ("dq_bestaetigen", "dq_bestaetigen_umfang", "dq_bestaetigen_auswahl"):
            handy.append([f"Antworten {name}", f"richter/{name}", 360, 560,
                          "const a = r('.antworten'); return [Math.round(a.top), Math.round(a.bottom), sicht]"])
        for name, (oben, unten, grenze) in self._auswerten(seiten, handy).items():
            with self.subTest(name):
                self.assertGreaterEqual(oben, 0)
                self.assertLessEqual(unten, grenze)

    def test_auswahl_je_hundefuehrer_steht_im_ersten_bildschirm(self):
        """Beide Antworten zum ersten Hundeführer sind zu sehen, bevor man den festen Knopf „Auswahl übernehmen“ drückt."""
        werte = self._auswerten(self.alle_seiten(), [[f"{b}x{h}", "richter/dq_bestaetigen_auswahl", b, h, """
            const l = [...d.querySelectorAll('fieldset')[0].querySelectorAll('label')].map(e => e.getBoundingClientRect());
            return [Math.round(l[1].bottom), Math.round(r('.antworten').top)];"""] for b, h in ((320, 560), (360, 560), (390, 760))])
        for name, (auswahl_unten, balken_oben) in werte.items():
            with self.subTest(name):
                self.assertLessEqual(auswahl_unten, balken_oben)

    def test_kopf_der_leeren_tabelle_bricht_die_punktzahl_nicht_um(self):
        zeilen = self._auswerten(self.alle_seiten(), [[f"{name} {b}", name, b, 700, """
            return [...d.querySelectorAll('table.ergebnisse thead tr:last-child th')].map(th => {
              const text = th.firstChild, i = text.data.indexOf('('), bereich = d.createRange();
              if (i < 0) return 1;
              bereich.setStart(text, i); bereich.setEnd(text, text.data.trimEnd().length);
              return new Set([...bereich.getClientRects()].map(k => Math.round(k.top))).size;}).join('');"""]
            for name in ("admin/tabelle_leer", "richter/tabelle_nichts", "richter/tabelle") for b in (390, 768, 1024, 1366, 1920)])
        self.assertEqual(set(zeilen.values()), {"1" * 9}, zeilen)

    def test_farbe_und_haken_des_status_schilds(self):
        """Grün mit Haken nur, wenn dort wirklich alles eingetragen ist; „n Felder fehlen“ ist so neutral wie am PC.
        Dass etwas nicht gelöscht wurde, steht nie in Grün da."""
        seiten = self.alle_seiten()
        farben = {"rgb(226, 241, 231)": "grün", "rgb(238, 240, 236)": "neutral", "rgb(255, 240, 179)": "gelb",
                  "rgb(214, 220, 216)": "grau"}
        bogen, zeile, liste = ".bogen-gesamt .status", "#zeile-{} .status", '.teilnehmer-eintrag:has(a[href="/teilnehmer/{}"]) .status'
        faelle = [
            ("bogen_truemmer", bogen, "Trümmerfeld gespeichert", "grün mit Haken"),
            ("bogen_flaeche", bogen, "Flächensuche noch offen", "neutral"),
            ("bogen_behaeltnis", bogen, "Behältnisstrecke noch offen", "neutral"),  # das Trümmerfeld ist eingetragen
            ("bogen_dq", bogen, "disqualifiziert", "grau"),
            ("bogen_abbruch", bogen, "Abbruch", "grau"),
            ("seite_gespeichert", ".status", "gespeichert", "grün mit Haken"),
            ("seite_dk", ".status", "4 Felder fehlen", "neutral"),
            ("tabelle", zeile.format(self.dk), "gespeichert", "grün mit Haken"),
            ("tabelle", zeile.format(self.lang), "4 Felder fehlen", "neutral"),
            ("tabelle", zeile.format(self.ed), "offen", "neutral"),
            ("tabelle", zeile.format(self.dq), "disqualifiziert", "grau"),
            ("liste", liste.format(self.dk), "bewertet", "grün mit Haken"),
            ("liste", liste.format(self.lang), "teilweise", "gelb"),
            ("liste", liste.format(self.ed), "offen", "neutral"),
            ("liste", liste.format(self.abbruch), "Abbruch", "grau")]
        meldung = """const m = [...d.querySelectorAll('main [role=alert]')].find(e => e.textContent.includes('nicht gelöscht'));
            return [w.getComputedStyle(m).borderTopColor, d.querySelectorAll('.karte-erfolg').length];"""
        werte = self._auswerten(seiten, [[f"{name} {css}", f"richter/{name}", 390, 760, f"""
            const e = d.querySelector({json.dumps(css)});
            return [e.textContent.trim(), w.getComputedStyle(e).backgroundColor, !!e.querySelector('svg')];"""]
            for name, css, _text, _farbe in faelle] + [["letzter Administrator", "admin/benutzer_letzter_admin", 390, 760, meldung]])
        self.assertEqual(werte.pop("letzter Administrator"), ["rgb(179, 38, 30)", 0])
        for name, css, text, farbe in faelle:
            with self.subTest(name, css=css):
                ist, hintergrund, haken = werte[f"{name} {css}"]
                self.assertTrue(ist.startswith(text), ist)
                self.assertEqual(farben.get(hintergrund, hintergrund) + (" mit Haken" if haken else ""), farbe)

    def test_texte_nicht_getrennt_und_nicht_abgeschnitten(self):
        """„Anzeigeleistung“ am schmalen Handy in einer Zeile, „kein Abbruch“ in der Tabelle neben dem Pfeil der Auswahl."""
        werte = self._auswerten(self.alle_seiten(), [[f"seite {b}", "richter/seite_dk", b, 560, """
            return Math.max(...[...d.querySelectorAll('.bogen-punkte label')].map(l => {
              const wort = d.createRange(); wort.setStart(l.firstChild, 0); wort.setEnd(l.firstChild, l.firstChild.data.trimEnd().length);
              return new Set([...wort.getClientRects()].map(k => Math.round(k.top))).size;}));"""] for b in (320, 360, 390)]
            + [[f"tabelle {b}", "richter/tabelle", b, 650, """
            return Math.min(...['abbruch_', 'dq_grund_'].map(name => {
              const e = d.querySelector(`select[name^=${name}]`), s = w.getComputedStyle(e), stift = d.createElement('canvas').getContext('2d');
              stift.font = s.font;
              const platz = e.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - 20;  // 20 px für den Pfeil
              return Math.floor(platz - stift.measureText(e.options[0].text).width);}));"""] for b in (390, 1366, 1920)])
        for name, wert in werte.items():
            with self.subTest(name):
                self.assertTrue(wert == 1 if name.startswith("seite") else isinstance(wert, int) and wert >= 0, wert)

    def test_druck_zeigt_auch_zugeklappte_angaben(self):
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("pypdf fehlt")
        with seiten_server(self.alle_seiten()) as adresse, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            for seite, texte in (
                    ("bogen_truemmer", ("Arko vom Musterberg", "Schäferhunde Beispielhausen", "Austragender Verein",
                                        "LK 1: keine Verleitungen", "Ein Abbruch braucht einen Grund")),
                    ("bogen_behaeltnis", ("Donaudampfschiffahrtsgesellschaft", "Verleitungen LK 3", "Ein Abbruch braucht einen Grund"))):
                pdf = os.path.join(ordner, seite + ".pdf")
                subprocess.run([basis._EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={os.path.join(ordner, 'profil')}",
                                f"--print-to-pdf={pdf}", f"{adresse}/_seite/richter/{seite}"], capture_output=True, timeout=120, check=True)
                text = " ".join(" ".join(s.extract_text() for s in PdfReader(pdf).pages).split())
                for erwartet in texte:
                    with self.subTest(seite, text=erwartet):
                        self.assertIn(erwartet, text)

    def test_druck_des_bogens_hoechstens_zwei_seiten(self):
        """Ohne Menü und Knöpfe und ohne leere letzte Seite, auch im längsten Fall (Behältnis LK 3, lange Namen)."""
        try:
            from pypdf import PdfReader
        except ImportError:
            self.skipTest("pypdf fehlt")
        with seiten_server(self.alle_seiten()) as adresse, tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            for seite in ("bogen_truemmer", "bogen_flaeche", "bogen_behaeltnis", "bogen_dq", "bogen_notiz_konflikt", "bogen_konflikt_alles"):
                pdf = os.path.join(ordner, seite + ".pdf")
                subprocess.run([basis._EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={os.path.join(ordner, 'profil')}",
                                "--no-pdf-header-footer", f"--print-to-pdf={pdf}", f"{adresse}/_seite/richter/{seite}"],
                               capture_output=True, timeout=120, check=True)
                seiten = [" ".join(s.extract_text().split()) for s in PdfReader(pdf).pages]
                with self.subTest(seite):
                    self.assertLessEqual(len(seiten), 2)
                    self.assertGreater(len(seiten[-1]), 40)  # keine leere letzte Seite
                    self.assertIn("Start-Nr.", seiten[0])
                    # Die Konfliktmeldung gehört aufs Papier: Die Eingaben daneben sind nicht gespeichert.
                    text = " ".join(seiten)
                    self.assertEqual("Erneutes Speichern ersetzt" in text, "konflikt" in seite)
                    for knopf in ("Abmelden", "Speichern", "Zur Ergebnistabelle", "als PDF"):
                        self.assertNotIn(knopf, re.sub("Erneutes Speichern ersetzt|ohne Speichern zurück", "", text))

    def test_meldung_nach_dem_speichern_verdeckt_nichts(self):
        """Meldung, Tabellenkopf und die geänderte Zeile sind zusammen im Bild; der Knopf „Alle speichern“ liegt frei."""
        zeile = f"""
            const m = r('#meldung [role=status]'), kopf = r('table.ergebnisse thead'), z = r('#zeile-{self.behaeltnis_id()}'),
                  rahmen = r('.tabellenrahmen');
            const oben = [...d.querySelectorAll('.tabellenrahmen, main button:not(.tabellenrahmen *)')].every(e => {{
              const f = e.getBoundingClientRect();
              return f.bottom <= m.top || f.top >= m.bottom || f.bottom < 0;}});
            return {{meldung_da: m.top >= 0 && m.height > 20, frei: oben, kopf: kopf.top >= m.bottom && kopf.bottom < sicht,
                     zeile: z.top >= kopf.bottom - 1 && Math.min(z.bottom, z.top + 60) <= Math.min(sicht, rahmen.bottom) + 1}};"""
        knopf = """w.scrollTo(0, 0); const k = [...d.querySelectorAll('#ergebnisform button[type=submit]')].find(e => !e.name);
            k.scrollIntoView({block: 'center'}); const f = k.getBoundingClientRect();
            return {knopf_frei: k.contains(d.elementFromPoint(f.left + 9, f.top + f.height / 2))};"""
        werte = self._auswerten(self.alle_seiten(), [
            [f"{was} {name} {b}x{h}", f"richter/{name}{sprung}", b, h, js]
            for name in ("tabelle_gespeichert", "tabelle_dq_gespeichert")
            for was, sprung, js in (("Zeile", f"#zeile-{self.behaeltnis_id()}", zeile), ("Knopf", "", knopf))
            for b, h in ((360, 560), (390, 760), (768, 950), (1366, 650))])
        self.assertEqual({k: v for k, v in werte.items() if not isinstance(v, dict) or False in v.values()}, {})

    def behaeltnis_id(self) -> int:
        """ID des Starts Nr. 14; die Seiten werden erst danach gebaut, die Reihenfolge der Starts ist fest."""
        return 6

    def test_dreikampf_naechste_disziplin_ohne_rollen(self):
        werte = self._auswerten(self.alle_seiten(), [[f"{b}x{h}", "richter/bogen_behaeltnis", b, h, """
            const l = r('.daumenleiste'), k = [...d.querySelectorAll('.daumenleiste button')];
            return [k.map(e => e.value), k.every(e => e.getBoundingClientRect().bottom <= sicht && e.getBoundingClientRect().height >= 43.5),
                    l.height <= 110, r('.punktefeld').bottom <= l.top];"""] for b, h in ((320, 560), (360, 560), (390, 760), (1366, 650))])
        for name, wert in werte.items():
            with self.subTest(name):
                self.assertEqual(wert, [["naechster", f"disziplin:{F}"], True, True, True])

    def test_platzhalter_der_suche_passt_in_das_feld(self):
        werte = self._auswerten(self.alle_seiten(), [[f"{b}", "richter/liste", b, 560, """
            const e = d.querySelector('#q'), s = w.getComputedStyle(e), stift = d.createElement('canvas').getContext('2d');
            stift.font = w.getComputedStyle(e, '::placeholder').font;
            return Math.floor(e.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight) - stift.measureText(e.placeholder).width);"""]
            for b in (320, 360, 390)])
        for breite, platz in werte.items():
            with self.subTest(breite):
                self.assertGreaterEqual(platz, 0)

    def test_antworten_der_bestaetigungsseite_haben_abstand(self):
        abstaende = self._auswerten(self.alle_seiten(), [["a", "richter/dq_bestaetigen_umfang", 360, 560, """
            const k = [...d.querySelectorAll('.antworten button')].map(e => e.getBoundingClientRect());
            return k.slice(1).map((e, i) => Math.round(e.top - k[i].bottom));"""]])["a"]
        self.assertEqual(len(abstaende), 2)
        self.assertGreaterEqual(min(abstaende), 12)

    def test_hinweis_am_punktfeld_steht_ueber_dem_feld(self):
        werte = self._auswerten(self.alle_seiten(), [[name, f"richter/{name}", 360, 560, """
            const f = d.querySelector('.punktefeld'); f.value = 84;
            const h = f.nextElementSibling.getBoundingClientRect();
            return h.height > 0 && h.bottom <= f.getBoundingClientRect().top;"""] for name in ("bogen_flaeche", "seite_ed")])
        self.assertEqual(werte, {"bogen_flaeche": True, "seite_ed": True})

    def test_tabelle_sprung_zum_fehler_und_kopf_bleibt_sichtbar(self):
        seiten = self.alle_seiten()
        im_bild = f"""
            const f = r('#feld-%d'), rahmen = r('.tabellenrahmen'), kopf = r('table.ergebnisse thead'), spalte = r('#zeile-{self.ed} th');
            return {{links: f.left >= spalte.right, rechts: f.right <= rahmen.right, unter_kopf: f.top >= kopf.bottom,
                     im_bildschirm: f.bottom <= Math.min(sicht, rahmen.bottom), kopf_im_bild: kopf.top >= 0}};"""
        ende = """w.scrollTo(0, 1e6); const rahmen = d.querySelector('.tabellenrahmen'); rahmen.scrollTo(0, 1e6);
            return {oben: r('table.ergebnisse thead').top >= 0, ganz_unten: Math.round(r('footer').bottom) <= sicht};"""
        werte = self._auswerten(seiten, [
            [f"{feld} {b}x{h}", f"richter/tabelle_mehrere_fehler#feld-{feld}", b, h, im_bild % feld]
            for feld in (self.ed, self.behaeltnis) for b, h in ((360, 560), (390, 760), (768, 950), (1366, 650))]
            + [[f"ende {b}x{h}", f"richter/{name}", b, h, ende] for name in ("tabelle", "tabelle_gespeichert")
               for b, h in ((360, 560), (390, 760), (768, 950), (1366, 650))])
        for name, wert in werte.items():
            with self.subTest(name):
                self.assertIsInstance(wert, dict, wert)
                self.assertNotIn(False, wert.values(), wert)

    def test_haken_der_konfliktzeile_steht_links_und_hinweis_neben_dem_unteren_knopf(self):
        """Marco 25.12.2026: Der Haken ist ohne seitliches Suchen da, auch nach dem Wischen; unter der Tabelle führt ein Hinweis
        zur ersten offenen Zeile."""
        seiten = {k: v for k, v in self.alle_seiten().items() if k.startswith("richter/tabelle_konflikt")}
        self.assertEqual(len(seiten), 5)
        werte = self._auswerten(seiten, [[f"{name} {b}", name, b, 844, f"""
            const rahmen = d.querySelector('.tabellenrahmen'), lage = () => r('input[name=uebernehmen_{self.ed}]');
            const haken = d.querySelector('input[name=uebernehmen_{self.ed}]').closest('label').getBoundingClientRect(), vorher = lage().left;
            rahmen.scrollTo(400, 0);
            const danach = lage().left, k = d.querySelector('.offene-zeilen'), l = k.getBoundingClientRect();
            return [Math.round(haken.height), vorher === danach, haken.left >= 0 && haken.right <= w.innerWidth, Math.round(l.height),
                    l.right <= w.innerWidth, !!d.querySelector(k.getAttribute('href')), k.textContent];"""]
            for name in seiten for b in (320, 360, 390, 1366)])
        for name, (hoehe, bleibt, im_bild, hinweis, passt, ziel, text) in werte.items():
            with self.subTest(name):
                self.assertGreaterEqual(min(hoehe, hinweis), 44)
                self.assertEqual((bleibt, im_bild, passt, ziel), (True, True, True, True))
                self.assertRegex(text, r"^(1 Zeile|2 Zeilen) mit offenem Konflikt$")

    def test_name_in_der_festen_spalte_und_beide_punktfelder_am_handy(self):
        """Start-Nr. und Name bleiben beim seitlichen Wischen stehen, daneben sind Suche und Anzeige zu sehen (C1, W4)."""
        werte = self._auswerten(self.alle_seiten(), [[f"{b}", "richter/tabelle", b, 560, f"""
            const rahmen = d.querySelector('.tabellenrahmen'), name = () => r('#zeile-{self.dk} .name-teil');
            const anzeige = r('#zeile-{self.dk} td:nth-of-type(2) input'), vorher = name();
            rahmen.scrollTo(400, 0);
            return [Math.round(vorher.width), name().left === vorher.left, anzeige.right <= rahmen.getBoundingClientRect().right];"""]
            for b in (320, 360, 390)])
        for breite, (name, steht, anzeige_im_bild) in werte.items():
            with self.subTest(breite):
                self.assertGreaterEqual(name, 80)
                self.assertTrue(steht)
                self.assertTrue(anzeige_im_bild)

    def test_leiste_und_kopf_verdecken_keine_felder(self):
        """Jedes Feld und jeder Knopf ist nach dem Sprung mit der Tabulatortaste ganz zu sehen: am Handy, mit
        Bildschirmtastatur (rund 400 px Höhe) und bei 200 % Zoom am Laptop (683 px breit, 325 bis 384 px hoch)."""
        pruefen = """
            const verdeckt = [];
            d.querySelectorAll('details').forEach(e => { if (!e.closest('header')) e.open = true; });
            for (const e of d.querySelectorAll('main :is(a[href], button, input:not([type=hidden]), select, textarea, summary)')) {
              if (!e.checkVisibility({visibilityProperty: true})) continue;
              if (e.tabIndex > 0) verdeckt.push('tabindex ' + e.outerHTML.slice(0, 60));
              e.focus();
              // Von mehrzeiligen Feldern zählen die ersten Zeilen (der Browser hält beim Tippen den Textcursor im Bild).
              // Seitlich rollt Edge in der Tabelle nicht weiter, sobald rund 30 px eines Feldes zu sehen sind.
              const f = e.getBoundingClientRect(), hoch = e.tagName === 'TEXTAREA' ? 48 : f.height;
              const rahmen = e.closest('.tabellenrahmen');
              const links = rahmen ? Math.max(f.left, e.closest('tr').querySelector('th').getBoundingClientRect().right) : f.left;
              const rechts = rahmen ? Math.min(f.right, rahmen.getBoundingClientRect().right) : f.right;
              if (rechts - links < Math.min(f.width, 20)) { verdeckt.push('seitlich ' + e.outerHTML.slice(0, 80)); continue; }
              for (const y of [f.top + 2, f.top + hoch - 2]) {
                const oben = d.elementFromPoint((links + rechts) / 2, y);
                if (!oben || !(e.contains(oben) || oben.contains(e) || e.closest('label')?.contains(oben)))
                  verdeckt.push(Math.round(f.top) + ' ' + e.outerHTML.slice(0, 80));
              }
            }
            return verdeckt;"""
        groessen = ((320, 560), (360, 560), (390, 400), (390, 760), (683, 325), (683, 384), (768, 950), (1366, 650))
        seiten = ("liste", "liste_wahl", "liste_gespeichert", "bogen_truemmer", "bogen_behaeltnis", "bogen_fehler", "seite_dk", "tabelle_gespeichert")
        werte = self._auswerten(self.alle_seiten(), [[f"{name} {b}x{h}", f"richter/{name}", b, h, pruefen]
                                                     for name in seiten for b, h in groessen])
        self.assertEqual({k: v for k, v in werte.items() if v}, {})

    def test_leiste_steht_mit_bildschirmtastatur_nicht_fest(self):
        werte = self._auswerten(self.alle_seiten(), [[f"{h}", "richter/bogen_truemmer", 390, h, """
            return [w.getComputedStyle(d.querySelector('.daumenleiste')).position, r('.daumenleiste').height <= 110,
                    r('.punktefeld').bottom <= sicht];"""] for h in (400, 760)])
        self.assertEqual(werte, {"400": ["static", True, True], "760": ["sticky", True, True]})

    def test_tabelle_passt_auf_den_laptop(self):
        """Alle Spalten bis zum Status ab 1366 px, Zeilen mit üblichen Namen höchstens 80 px hoch (vorher rund 113)."""
        werte = self._auswerten(self.alle_seiten(), [[f"{rolle} {breite}", f"{rolle}/tabelle", breite, 650, """
            const t = d.querySelector('.tabellenrahmen'), h = [...d.querySelectorAll('tbody tr')].map(z => z.offsetHeight).sort((a, b) => a - b);
            return [t.scrollWidth - t.clientWidth, h[Math.floor(h.length / 2)]];"""]
            for rolle in ("richter", "admin") for breite in (1366, 1500, 1680, 1920)])
        for fall, (ueberstand, zeile) in werte.items():
            with self.subTest(fall):
                self.assertLessEqual(ueberstand, 0)
                self.assertLessEqual(zeile, 80)


def _bestand_schreiben() -> None:
    fall = _Seiten()
    fall.setUp()
    try:
        bestand = {name: _bestand(html) for name, html in fall.alle_seiten().items()}
    finally:
        fall.tearDown()
    zeilen = (f"{json.dumps(name)}: {json.dumps(seite, ensure_ascii=False)}" for name, seite in bestand.items())
    BESTAND.write_text("{\n" + ",\n".join(zeilen) + "\n}\n", encoding="utf-8", newline="\n")  # eine Zeile je Seite
    print(f"{BESTAND}: {len(bestand)} Seiten, {os.path.getsize(BESTAND) // 1024} KB")


if __name__ == "__main__":
    if "--bestand-schreiben" in sys.argv:
        _bestand_schreiben()
    else:
        unittest.main()
