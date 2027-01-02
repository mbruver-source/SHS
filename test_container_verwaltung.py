"""Container-Verwaltung ohne Qt: Aufrufe, Voraussetzungen, Abläufe (Marco 25.12.2026). Alles mit Attrappen, läuft auch unter
Linux ohne Podman; Installationen, Firewall und erhöhte Schritte werden nie wirklich ausgeführt."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import itertools
import json
import os
import random
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import container_podman as cp
import container_verwaltung as cw
import container_voraussetzungen as cv
import container_weg as cg
import db
import web_beleg
from container_attrappe import FINGERABDRUCK, ZEITUEBERSCHREITUNG, PodmanAttrappe, psql_vollstaendig
from db import (
    NeuerTeilnehmer,
    add_teilnehmer,
    delete_teilnehmer,
    eintragen_ergebnis,
    ergebnis_werte_wiederherstellen,
    init_db,
    teilnehmer_sichern,
    teilnehmer_wiederherstellen,
)
from version import VERSION

HIER = Path(__file__).resolve().parent
CADDY = (HIER / "Caddyfile").read_text(encoding="utf-8")


def verwaltung(attrappe, version="1.0.67", abbruch=None, **rahmen):
    podman = cp.Podman("podman", "podman-machine-default", abbruch, attrappe)
    return cw.Verwaltung(podman, cw.Rahmen(version, CADDY, **rahmen))


class TestAufrufe(unittest.TestCase):
    def test_ausgabe_lesen(self):
        self.assertEqual(cp.text_aus("Größe\r\n".encode("utf-16-le")), "Größe\r\n")
        self.assertEqual(cp.text_aus(b"\xff\xfe" + "ja".encode("utf-16-le")), "ja")
        self.assertEqual(cp.text_aus("Größe".encode()), "Größe")
        for kurz in (b"", b"[]", b"ja\n", b"5"):  # kurze Ausgaben galten als UTF-16
            self.assertEqual(cp.text_aus(kurz), kurz.decode())

    def test_programm_eingabe_ausgabe_und_code(self):
        r = cp.programm_starten([sys.executable, "-c", "import sys;print(sys.stdin.read()[::-1]);sys.stderr.write('oh');sys.exit(3)"],
                                eingabe=b"abc")
        self.assertEqual((r.code, r.text.strip(), r.fehler), (3, "cba", "oh"))

    def test_zeitgrenze_und_abbruch_beenden_das_programm(self):
        warten = [sys.executable, "-c", "import time;time.sleep(60)"]
        anfang = time.monotonic()
        with self.assertRaises(cp.Zeitueberschreitung):
            cp.programm_starten(warten, zeitgrenze=0.3)
        abbruch = threading.Event()
        threading.Timer(0.3, abbruch.set).start()
        with self.assertRaises(cp.Abgebrochen):
            cp.programm_starten(warten, abbruch=abbruch)
        self.assertLess(time.monotonic() - anfang, 20)

    def test_gesamtgrenze_fuer_alle_aufrufe(self):
        uhr, grenzen = [100.0], []

        def starter(_args, zeitgrenze, **_k):
            grenzen.append(zeitgrenze)
            uhr[0] += 6
            return cp.Rueckgabe(0, b"", "")

        with mock.patch.object(cp.time, "monotonic", lambda: uhr[0]):
            podman = cp.Podman("podman", starter=starter, hoechstens=15)
            for _ in range(3):
                podman.lauf("ps")
            with self.assertRaises(cp.Zeitueberschreitung):
                podman.lauf("ps")
        self.assertEqual(grenzen, [15, 9, 3])

    def test_nur_absolute_pfade_und_nie_shell(self):
        with self.assertRaises(ValueError):
            cp.programm_starten(["podman", "ps"])
        for datei in ("container_podman.py", "container_verwaltung.py", "container_voraussetzungen.py", "desktop_container.py"):
            self.assertIsNone(re.search(r"^[^#\n]*[(,] ?shell=", (HIER / datei).read_text(encoding="utf-8"), re.MULTILINE), datei)

    def test_umgebung_lenkt_nicht_auf_fremde_rechner(self):
        with mock.patch.dict(os.environ, {"CONTAINER_HOST": "ssh://fremd", "DOCKER_HOST": "tcp://fremd"}):
            self.assertFalse({"CONTAINER_HOST", "DOCKER_HOST"} & set(cp._umgebung()))

    def test_podman_nicht_im_aktuellen_ordner_suchen(self):
        with tempfile.TemporaryDirectory() as ordner:
            datei = Path(ordner, "podman.exe" if sys.platform == "win32" else "podman")
            datei.touch()
            with mock.patch.object(cp, "_pfad_ordner", return_value=[]), mock.patch.dict(
                    os.environ, {"ProgramFiles": "", "LOCALAPPDATA": "."}):
                self.assertIsNone(cp.podman_finden())
            with mock.patch.object(cp, "_pfad_ordner", return_value=[ordner]), mock.patch.dict(
                    os.environ, {"ProgramFiles": "", "LOCALAPPDATA": ""}):
                self.assertEqual(cp.podman_finden(), str(datei))
        with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", "", "bin"])}), mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(cp._pfad_ordner(), [])

    def test_fehlertexte(self):
        for roh, erwartet in (("dial tcp: lookup ghcr.io: no such host", "Internet"), ("manifest unknown", "Programmversion"),
                              ("bind: address already in use", "Port"), ("write: no space left on device", "Speicherplatz"),
                              ("etwas\nganz anderes", "ganz anderes")):
            self.assertIn(erwartet, cp.fehlermeldung("Laden", cp.Rueckgabe(125, b"", roh)))

    def test_verbindung_der_eigenen_maschine(self):
        antwort = '[{"Name":"fremder-server","Default":true},{"Name":"pm","Default":false},{"Name":"pm-root","Default":false}]'
        podman = cp.Podman("podman", starter=lambda *a, **k: cp.Rueckgabe(0, antwort.encode(), ""))
        podman.verbinden("pm")
        self.assertEqual(podman.verbindung, "pm")


GUT = dict(windows_build=22631, hypervisor=True, wsl="ok", podman_pfad="p", podman_version=(5, 8, 1),
           maschinen=[{"name": "pm", "laeuft": True}], winget="w", platz=100 * 1024 ** 3, ram=16 * 1024 ** 3, images_fehlen=0,
           netze=[cv.Netz("Verein", 1, ["192.168.1.5"])], firewall="ok", weiterleitung="ok")


GUTE_REGEL = {"an": 1, "richtung": 1, "aktion": 2, "profil": 2, "protokoll": "TCP", "port": "5443", "von": "LocalSubnet"}


class TestVoraussetzungen(unittest.TestCase):
    def punkt(self, kennung, **anders):
        return {p.kennung: p for p in cv.bewerten(cv.Fakten(**{**GUT, **anders}), 5444, 5443)}[kennung]

    def test_alles_in_ordnung(self):
        self.assertEqual({p.zustand for p in cv.bewerten(cv.Fakten(**GUT), 5444, 5443)}, {"ok"})
        self.assertEqual(cv.Fakten(**GUT).adressen_im_netz(), ["192.168.1.5"])

    def test_jeder_mangel(self):
        ohne = {"podman_pfad": None, "podman_version": None, "maschinen": []}
        for kennung, anders, zustand, aktion, text in (
                ("windows", {"windows_build": 17763}, "fehlt", "", "zu alt"),
                ("windows", {"arm": True}, "hinweis", "", "ARM"),
                ("virtualisierung", {**ohne, "hypervisor": False, "virtualisierung_bios": False}, "fehlt", "", "BIOS"),
                ("virtualisierung", {**ohne, "hypervisor": None}, "hinweis", "", "nicht feststellen"),
                ("virtualisierung", {**ohne, "hypervisor": False, "virtualisierung_bios": True}, "ok", "", ""),
                ("wsl", {**ohne, "wsl": "fehlt"}, "fehlt", "wsl", "Fehlt"),
                ("wsl", {**ohne, "wsl": "alt"}, "fehlt", "wsl_neu", "Zu alt"),
                ("wsl", {**ohne, "wsl": "haengt"}, "fehlt", "", "neu starten"),
                ("wsl", {**ohne, "wsl": "fehlt", "neustart_noetig": True}, "fehlt", "", "neu gestartet"),
                ("podman", ohne, "fehlt", "podman", "Fehlt"),
                ("podman", {"podman_version": (4, 9, 0)}, "fehlt", "podman_neu", "4.9.0"),
                ("podman", {"podman_version": None, "podman_fehler": "hängt"}, "fehlt", "", "hängt"),
                ("maschine", {"maschinen": []}, "fehlt", "maschine_anlegen", "angelegt"),
                ("maschine", {"maschinen": [{"name": "pm", "laeuft": False}]}, "fehlt", "maschine_starten", "läuft"),
                ("platz", {"platz": 5 * 10 ** 8}, "fehlt", "", "0,5 GB"),
                ("platz", {"platz": 3 * 1024 ** 3, "images_fehlen": 3}, "hinweis", "", "3 GB"),
                ("ram", {"ram": 2 * 1024 ** 3}, "hinweis", "", "knapp"),
                ("internet", {"images_fehlen": 2, "internet": False}, "fehlt", "", "Keine Verbindung"),
                ("internet", {"images_fehlen": 2, "internet": True}, "hinweis", "", "geladen"),
                ("port", {"port_lokal_frei": False}, "fehlt", "", "5444"),
                ("port", {"port_netz_frei": False, "weiterleitung": "fehlt"}, "fehlt", "", "5443"),
                ("port", {"port_lokal_frei": False, "eigener_laeuft": True}, "ok", "", ""),
                ("netz", {"firewall": "fehlt"}, "hinweis", "netz", "Nur teilweise"),
                ("netz", {"firewall": "anders"}, "hinweis", "netz", "mehr Geräte"),
                ("netz", {"firewall": "anders", "netze": [cv.Netz("Café", 0, ["10.0.0.2"])]}, "hinweis", "netz", "mehr Geräte"),
                ("netz", {"firewall": "anders", "weiterleitung": "fehlt"}, "hinweis", "netz", "nur an diesem Rechner"),
                ("netz", {"weiterleitung": "gemischt"}, "hinweis", "", "ändert sie nicht"),
                ("netz", {"weiterleitung": "fehlt"}, "hinweis", "netz", "nur an diesem Rechner"),
                ("netz", {"weiterleitung": "fremd"}, "hinweis", "", "ändert sie nicht"),
                ("netz", {"netze": [cv.Netz("Café", 0, ["10.0.0.2"])]}, "hinweis", "", "stellt das nicht selbst um"),
                ("netz", {"netze": []}, "hinweis", "", "keinem Netz")):
            with self.subTest(kennung=kennung, anders=anders):
                p = self.punkt(kennung, **anders)
                self.assertEqual((p.zustand, p.aktion), (zustand, aktion))
                self.assertIn(text, p.text)

    def test_schweigendes_podman_ist_unklar(self):
        """UX-Test 25.12.2026: Bei hängendem Podman stand dort „Noch nicht geladen“ und „Port belegt“, obwohl beides der eigene war."""
        stumm = {"podman_version": None, "podman_fehler": "hängt"}
        for anders in ({**stumm, "images_fehlen": None}, {"podman_version": (4, 9, 0), "images_fehlen": None}, {"container_unklar": True, "images_fehlen": None}):
            for kennung in ("internet", "port"):
                p = self.punkt(kennung, port_lokal_frei=False, internet=True, **anders)
                self.assertEqual(p.zustand, "hinweis")
                self.assertIn("Unklar", p.text)
        steht = self.punkt("internet", maschinen=[{"name": "pm", "laeuft": False}], images_fehlen=None, internet=True)
        self.assertIn("Unklar", steht.text)
        ohne = self.punkt("internet", podman_pfad=None, podman_version=None, maschinen=[], images_fehlen=None, internet=True)
        self.assertIn("geladen", ohne.text)
        self.assertNotIn("Unklar", ohne.text)

    def test_belegter_port_verweist_nur_auf_vorhandene_alte(self):
        fakten = cv.Fakten(**{**GUT, "port_lokal_frei": False})
        for alte, drin, nicht in ((True, "siehe unten", "anderen Programm"), (False, "anderen Programm", "siehe unten")):
            p = {p.kennung: p for p in cv.bewerten(fakten, 5444, 5443, alte_laufen=alte)}["port"]
            self.assertIn(drin, p.text)
            self.assertNotIn(nicht, p.text)
            self.assertEqual(p.schild, "belegt")

    def test_wsl_nach_rueckgabewert_statt_text(self):
        def starter(status, version=(0, "WSL-Version: 2.7.3.0"), kodierung="utf-16-le"):
            def laufen(args, **_k):
                antwort = status if "--status" in args else version
                if isinstance(antwort, Exception):
                    raise antwort
                return cp.Rueckgabe(antwort[0], antwort[1].encode(kodierung), "")
            return laufen

        with mock.patch.object(cv, "systemordner", return_value="/s"), mock.patch("os.path.isfile", return_value=True):
            self.assertEqual(cv.wsl_stand(starter((0, "Standardversion: 2"))), "ok")
            self.assertEqual(cv.wsl_stand(starter((50, "nicht installiert"))), "fehlt")
            self.assertEqual(cv.wsl_stand(starter((0, ""), (1, "Ungültige Option"))), "alt")
            self.assertEqual(cv.wsl_stand(starter(ZEITUEBERSCHREITUNG)), "haengt")
            with self.assertRaises(cp.Abgebrochen):
                cv.wsl_stand(starter(cp.Abgebrochen()))
        with mock.patch.object(cv, "systemordner", return_value="/s"), mock.patch("os.path.isfile", return_value=False):
            self.assertEqual(cv.wsl_stand(), "fehlt")

    def test_neustart_erst_nach_echtem_neustart_erledigt(self):
        with mock.patch.object(cv, "startzeit_windows", return_value=1_000_000):
            self.assertTrue(cv.neustart_steht_aus(1_000_030))
            self.assertFalse(cv.neustart_steht_aus(900_000))
            self.assertFalse(cv.neustart_steht_aus(0))

    def test_firewall_stand(self):
        gut = {"an": 1, "richtung": 1, "aktion": 2, "profil": 2, "protokoll": "TCP", "port": "5443", "von": "LocalSubnet"}
        self.assertEqual(cv.firewall_stand([gut], 5443), "ok")
        self.assertEqual(cv.firewall_stand([], 5443), "fehlt")
        self.assertEqual(cv.firewall_stand(None, 5443), "unklar")
        for feld, wert in (("an", 2), ("profil", 6), ("von", "Any"), ("port", "Any"), ("aktion", 4)):
            self.assertEqual(cv.firewall_stand([gut, {**gut, feld: wert}], 5443), "anders", feld)

    def test_weiterleitung_stand(self):
        eigene = {"0.0.0.0/5443": "127.0.0.1/5446"}
        for eintraege, erwartet in (({**eigene, "0.0.0.0/80": "10.0.0.1/80"}, "ok"), ({"0.0.0.0/80": "10.0.0.1/80"}, "fehlt"),
                                    ({"0.0.0.0/5443": "172.20.1.2/5443"}, "fremd"), ({"0.0.0.0/5443": "127.0.0.1/5444"}, "fremd"),
                                    ({**eigene, "192.168.0.5/5443": "x/1"}, "gemischt"), ({**eigene, "v6 0.0.0.0/5443": "::1/1"}, "gemischt")):
            self.assertEqual(cv.weiterleitung_stand(eintraege, 5446, 5443), erwartet)
        # Eine Liste ist nicht (ganz) lesbar: Was gelesen wurde, geht vor, sonst bleibt es offen.
        for eintraege, erwartet in (({}, "unklar"), ({"0.0.0.0/80": "x/1"}, "unklar"), (eigene, "unklar"), ({"0.0.0.0/5443": "x/1"}, "fremd"),
                                    ({"v6 0.0.0.0/5443": "x/1"}, "fremd"), ({**eigene, "192.168.0.5/5443": "x/1"}, "gemischt")):
            self.assertEqual(cv.weiterleitung_stand({**eintraege, "v4tov6": None}, 5446, 5443), erwartet)

    def test_weiterleitungen_lesen_unterscheidet_leer_und_nicht_lesbar(self):
        """Nur eine Liste, die es nicht gibt, ist leer."""
        def lesen(v4, v6):
            listen = {"v4tov4": v4, "v4tov6": v6}

            def oeffnen(_wurzel, pfad):
                inhalt = listen[pfad.split("\\")[-2]]
                if isinstance(inhalt, OSError):
                    raise inhalt
                return contextlib.nullcontext(inhalt)

            def wert(inhalt, i):
                if isinstance(inhalt[i], OSError):
                    raise inhalt[i]
                return (*inhalt[i], 1)

            winreg = SimpleNamespace(HKEY_LOCAL_MACHINE=0, OpenKey=oeffnen, QueryInfoKey=lambda inhalt: (0, len(inhalt), 0), EnumValue=wert)
            with mock.patch.dict(sys.modules, winreg=winreg):
                return cv._weiterleitungen_lesen()

        weg, zu = FileNotFoundError(2, "x"), PermissionError(13, "x")
        a, b = ("0.0.0.0/5443", "127.0.0.1/5446"), ("0.0.0.0/80", "x/1")
        self.assertEqual(lesen(weg, weg), {})
        self.assertEqual(lesen([a], weg), dict([a]))
        self.assertEqual(lesen(zu, weg), {"v4tov4": None})
        self.assertEqual(lesen([a], zu), {**dict([a]), "v4tov6": None})
        self.assertEqual(lesen([a, OSError(259, "x"), b], [b]), {**dict([a]), "v4tov4": None, "v6 0.0.0.0/80": "x/1"})
        self.assertEqual(lesen([weg], weg), {"v4tov4": None})  # beim Lesen eines Werts ist es kein leerer Zustand

    def windows(self, eintraege, regeln, tun, *, vorher_lesbar=True, nachher_lesbar=True, regeln_lesbar=True, wirkt=True):
        """Ein nachgestelltes Windows. Liefert (Einträge danach, erhöhte Befehle, Antwort oder Fehlertext, Reihenfolge)."""
        welt, regel, befehle, folge = dict(eintraege), list(regeln), [], []

        def erhoeht(_programm, parameter, **_k):
            folge.append("erhöht")
            befehle.append(parameter)
            if wirkt:
                regel[:] = [GUTE_REGEL] if "add rule" in parameter else []
                if "portproxy set" in parameter:
                    welt["0.0.0.0/5443"] = "127.0.0.1/5446"
                if "portproxy delete" in parameter:
                    welt.pop("0.0.0.0/5443", None)
            return 0

        def lesen():
            folge.append("gelesen")
            return {**welt} if (nachher_lesbar if befehle else vorher_lesbar) else {"v4tov4": None}

        with mock.patch.object(cv, "_weiterleitungen_lesen", lesen), mock.patch.object(
                cv, "windows_abfragen", lambda *_a, **_k: {"regeln": list(regel) if regeln_lesbar else None}), mock.patch.object(
                cv, "systemordner", lambda: folge.append("Ordner") or "S"):
            try:
                antwort = tun(cw.Rahmen("1.0.0", ""), erhoeht)
            except cp.ContainerFehler as fehler:
                antwort = fehler.meldung
        return welt, befehle, antwort, folge

    def test_freigeben_nur_wenn_nachweislich_nichts_fremdes_da_ist(self):
        eigene, fremde = {"0.0.0.0/5443": "127.0.0.1/5446"}, {"0.0.0.0/5443": "10.0.0.9/80"}
        for eintraege, lesbar, text in (({}, False, "sagt gerade nicht"), (eigene, False, "sagt gerade nicht"), (fremde, False, "sagt gerade nicht"),
                                        (fremde, True, "andere Weiterleitung"), ({**eigene, "v6 0.0.0.0/5443": "x/1"}, True, "andere Weiterleitung")):
            with self.subTest(eintraege=eintraege, lesbar=lesbar):
                welt, befehle, antwort, _folge = self.windows(eintraege, [], cv.netz_freigeben, vorher_lesbar=lesbar)
                self.assertEqual((welt, befehle), (eintraege, []))
                self.assertIn(text, antwort)
                self.assertIn("nichts geändert", antwort)
        for eintraege in ({}, eigene):
            welt, befehle, antwort, folge = self.windows(eintraege, [], cv.netz_freigeben)
            self.assertEqual((welt, len(befehle), antwort), (eigene, 1, None))
            self.assertEqual(folge[:3], ["Ordner", "gelesen", "erhöht"])  # nichts dazwischen
        self.assertIn("an einem Handy testen", self.windows({}, [], cv.netz_freigeben, nachher_lesbar=False)[2])

    def test_sperren_sagt_nur_was_nachgewiesen_ist(self):
        eigene, andere = {"0.0.0.0/5443": "127.0.0.1/5446"}, {"192.168.0.5/5443": "10.0.0.9/443"}
        fremd = {"0.0.0.0/5443": "10.0.0.9/80"}
        gesperrt, vielleicht = "Der Zugriff der Handys ist gesperrt.", "Vielleicht kommen die Handys noch heran."
        for eintraege, k, danach, ja, nein in (
                (eigene, {}, {}, [gesperrt], []),
                ({}, {}, {}, [gesperrt], []),
                ({**eigene, **andere}, {}, andere, ["Die Weiterleitung ist entfernt.", "noch eine andere Weiterleitung"], [gesperrt]),
                (fremd, {}, fremd, ["Eine Weiterleitung dieses Programms gibt es nicht.", "noch eine andere Weiterleitung"], [gesperrt, "Weiterleitung ist entfernt"]),
                (fremd, dict(vorher_lesbar=False), fremd, ["noch eine andere Weiterleitung"], [gesperrt, "Weiterleitung ist entfernt"]),
                (fremd, dict(vorher_lesbar=False, nachher_lesbar=False), fremd, ["sagt Windows gerade nicht", vielleicht], [gesperrt, "Weiterleitung ist entfernt"]),
                (eigene, dict(vorher_lesbar=False), eigene, ["Weiterleitung dieses Programms ist noch da", vielleicht], [gesperrt]),
                (eigene, dict(vorher_lesbar=False, nachher_lesbar=False), eigene, ["Ob es noch eine Weiterleitung", vielleicht], [gesperrt, "Weiterleitung ist entfernt"]),
                (eigene, dict(nachher_lesbar=False), {}, ["Ob es noch eine Weiterleitung", vielleicht], [gesperrt, "Weiterleitung ist entfernt"]),
                (eigene, dict(regeln_lesbar=False), {}, ["Die Weiterleitung ist entfernt.", "Ob die Firewall-Regel weg ist"], [gesperrt, vielleicht]),
                ({}, dict(regeln_lesbar=False), {}, ["Ob die Firewall-Regel weg ist", vielleicht], [gesperrt, "Weiterleitung ist entfernt"]),
                (eigene, dict(wirkt=False), eigene, ["Weiterleitung dieses Programms ist noch da", "Firewall-Regel ist noch da", vielleicht], [gesperrt])):
            with self.subTest(eintraege=eintraege, k=k):
                welt, befehle, antwort, folge = self.windows(eintraege, [GUTE_REGEL], cv.netz_sperren, **k)
                self.assertEqual(welt, danach)
                self.assertEqual("portproxy delete" in befehle[0], eintraege.get("0.0.0.0/5443") == "127.0.0.1/5446" and k.get("vorher_lesbar", True))
                self.assertEqual(folge[:3], ["Ordner", "gelesen", "erhöht"])
                for text in ja:
                    self.assertIn(text, antwort)
                for text in nein:
                    self.assertNotIn(text, antwort)
                self.assertEqual("nicht nachweislich entfernt" in antwort, vielleicht in ja or "Ob die Firewall-Regel weg ist" in ja)

    def test_sperren_nimmt_nur_das_eigene_zurueck(self):
        eigene, andere = {"0.0.0.0/5443": "127.0.0.1/5446"}, {"192.168.0.5/5443": "10.0.0.9/443"}
        for vorher, nachher, weiterleitung in (({**eigene, **andere}, andere, True), (eigene, {}, True), (andere, andere, False)):
            erhoeht = mock.Mock(return_value=0)
            with mock.patch.object(cv, "_weiterleitungen_lesen", side_effect=(vorher, nachher)), mock.patch.object(
                    cv, "windows_abfragen", return_value={"regeln": []}), mock.patch.object(cv, "systemordner", return_value="S"):
                cv.netz_sperren(cw.Rahmen("1.0.0", ""), erhoeht)
            self.assertEqual("portproxy delete" in erhoeht.call_args.args[1], weiterleitung)
        for regeln, nachher in (([], eigene), ([], {**eigene, **andere}), ([{}], {})):
            with mock.patch.object(cv, "_weiterleitungen_lesen", side_effect=(eigene, nachher)), mock.patch.object(
                    cv, "windows_abfragen", return_value={"regeln": regeln}), mock.patch.object(cv, "systemordner", return_value="S"):
                with self.assertRaises(cp.ContainerFehler):
                    cv.netz_sperren(cw.Rahmen("1.0.0", ""), mock.Mock())

    def test_erhoehte_befehle_sind_fest(self):
        self.assertEqual(
            cv.freigabe_befehl(5446, 5443, r"C:\Windows\system32"),
            r'/d /s /c ""C:\Windows\system32\netsh.exe" advfirewall firewall delete rule name="SHS-Pruefungsprogramm Web" >nul & '
            r'"C:\Windows\system32\netsh.exe" advfirewall firewall add rule name="SHS-Pruefungsprogramm Web" dir=in action=allow '
            r'protocol=TCP localport=5443 profile=private remoteip=localsubnet && "C:\Windows\system32\netsh.exe" interface portproxy '
            r'set v4tov4 listenaddress=0.0.0.0 listenport=5443 connectaddress=127.0.0.1 connectport=5446"')
        self.assertIn("portproxy delete v4tov4 listenaddress=0.0.0.0 listenport=5443", cv.sperre_befehl(5443, "S"))
        self.assertNotIn("portproxy", cv.sperre_befehl(5443, "S", weiterleitung=False))

    def freigeben(self, vorher, nachher, erhoeht=None):
        rahmen = cw.Rahmen("1.0.0", "")
        erhoeht = erhoeht or mock.Mock(return_value=0)
        with mock.patch.object(cv, "_weiterleitungen_lesen", return_value=vorher), mock.patch.object(
                cv, "_netz_stand", return_value=nachher), mock.patch.object(cv, "systemordner", return_value="S"):
            cv.netz_freigeben(rahmen, erhoeht)
        return erhoeht

    def test_freigabe_prueft_das_ergebnis_und_laesst_fremdes(self):
        self.freigeben({}, ("ok", "ok")).assert_called_once()
        with self.assertRaises(cp.ContainerFehler):
            self.freigeben({}, ("ok", "fehlt"))
        fremd = mock.Mock()
        with self.assertRaises(cp.ContainerFehler):
            self.freigeben({"0.0.0.0/5443": "10.0.0.9/443"}, ("ok", "ok"), fremd)
        fremd.assert_not_called()
        with self.assertRaises(cv.RechteVerweigert):
            self.freigeben({}, ("fehlt", "fehlt"), mock.Mock(side_effect=cv.RechteVerweigert()))

    def test_wsl_installieren(self):
        for code in (0, 3010):
            erhoeht = mock.Mock(return_value=code)
            cv.wsl_installieren(erhoeht=erhoeht)
            self.assertEqual(erhoeht.call_args.args, ("wsl.exe", "--install --no-distribution"))
        with self.assertRaises(cp.ContainerFehler) as fehler:
            cv.wsl_installieren(erhoeht=mock.Mock(return_value=1))
        self.assertIn(cv.LINK_WSL, fehler.exception.meldung)

    def test_podman_installieren(self):
        def lauf(code, **k):
            starter = mock.Mock(return_value=cp.Rueckgabe(code, b"", ""))
            return cv.podman_installieren("winget", starter=starter, **k), starter.call_args.args[0]

        neustart, befehl = lauf(0)
        self.assertFalse(neustart)
        self.assertEqual(befehl[1:7], ["install", "--id", "RedHat.Podman", "--exact", "--source", "winget"])
        self.assertEqual(lauf(0x8A15002B, aktualisieren=True)[1][1], "upgrade")
        self.assertTrue(lauf(0x8A150109)[0])
        self.assertTrue(lauf(0x8A150109 - 2 ** 32)[0])  # als Zahl mit Vorzeichen
        for code, text in ((0x8A150107, "Internet"), (0x8A15010C, "abgelehnt"), (0x8A15003A, "gesperrt"), (0x8A150105, "Speicherplatz"),
                           (0x8A150011, "Prüfsumme"), (0x8A159999, "0x8A159999")):
            with self.assertRaises(cp.ContainerFehler) as fehler:
                lauf(code)
            self.assertIn(text, fehler.exception.meldung)

    def fakten(self, attrappe, pfad="podman", **k):
        with mock.patch.object(cv.sys, "getwindowsversion", create=True, return_value=mock.Mock(build=22631)), mock.patch.object(
                cv, "podman_finden", return_value=pfad), mock.patch.object(
                cv, "Podman", lambda p, abbruch=None: cp.Podman(p, abbruch=abbruch, starter=attrappe)), mock.patch.object(
                cv, "windows_abfragen", return_value={"hypervisor": True, "netze": [{"name": "V", "kategorie": 1, "adressen": ["10.1.1.1"]}],
                                                      "regeln": []}), mock.patch.object(
                cv, "wsl_stand", return_value="ok"), mock.patch.object(cv, "_weiterleitungen_lesen", return_value={}), mock.patch.object(
                cv, "port_frei", return_value=True), mock.patch.object(cv, "internet_da", return_value=False), mock.patch.object(
                cv, "_ram", return_value=None):
            return cv.fakten_lesen(cw.Rahmen("1.0.0", ""), **k)

    def test_fakten_lesen(self):
        a = PodmanAttrappe()
        f, podman = self.fakten(a, gruendlich=True)
        self.assertEqual((f.bereit, f.images_fehlen, f.internet, f.firewall), (True, 3, False, "fehlt"))
        self.assertEqual(podman.verbindung, "podman-machine-default")
        a.maschinen[0]["Running"] = False
        f, podman = self.fakten(a)
        self.assertEqual((f.bereit, podman, f.images_fehlen), (False, None, None))
        self.assertFalse(a.zaehlen("machine", "start"))  # Prüfen startet nichts
        self.assertEqual(self.fakten(a, pfad=None)[0].podman_version, None)
        a.stoerung[("machine", "list")] = ZEITUEBERSCHREITUNG
        self.assertIn("rechtzeitig", self.fakten(a)[0].podman_fehler)

    def test_prozessor_ohne_umweg_ueber_die_eingabeaufforderung(self):
        import platform

        with mock.patch.object(platform, "uname", side_effect=AssertionError("startet bei gestörter Windows-Verwaltung cmd")):
            self.fakten(PodmanAttrappe())
            self.assertIsInstance(cv._arm(), bool)

    def test_port_belegt(self):
        import socket

        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            self.assertFalse(cv.port_frei("127.0.0.1", s.getsockname()[1]))
        self.assertTrue(cv.port_frei("127.0.0.1", 0))


class TestImages(unittest.TestCase):
    def test_wie_compose(self):
        """Beide Stellen nennen dieselben Digests, der Web-Container dieselbe Version (bump_version.py erhöht beide)."""
        compose = (HIER / "compose.yaml").read_text(encoding="utf-8")
        for name, image in (("postgres", cw.DB_IMAGE), ("caddy", cw.PROXY_IMAGE)):
            digest = re.search(rf"image: {name}:\S+@(sha256:[0-9a-f]{{64}})", compose)[1]
            self.assertEqual(image, f"docker.io/library/{name}@{digest}")
        self.assertIn(f":-{cw.Rahmen(VERSION, '').web_image}}}", compose)

    def test_haertung_wie_compose(self):
        r = cw.Rahmen("1.0.67", CADDY)
        for rolle in cw.ROLLEN:
            befehl = " ".join(r.befehl(rolle, 1))
            dienst = re.search(rf"^  {rolle}:\n(.*?)(?=^  \w|^\w)", (HIER / "compose.yaml").read_text(encoding="utf-8"),
                               re.MULTILINE | re.DOTALL)[1]
            self.assertIn("security_opt:\n      - no-new-privileges:true", dienst, rolle)
            for teil in ("--security-opt no-new-privileges", "--restart no", "--pull never",
                         *(("--read-only", "--cap-drop all") if rolle != "db" else ())):
                self.assertIn(teil, befehl)
        self.assertNotIn("--publish", r.befehl("db", 1) + r.befehl("web", 1))
        self.assertEqual([r.befehl("proxy", 1)[i + 1] for i, x in enumerate(r.befehl("proxy", 1)) if x == "--publish"],
                         ["127.0.0.1:5444:8443", "127.0.0.1:5446:8444"])
        compose = (HIER / "compose.yaml").read_text(encoding="utf-8")
        for name in re.findall(r"^      (SHS_\w+):", compose, re.MULTILINE):
            self.assertTrue(any(a.startswith(name + "=") for a in r.befehl("web", 1)), name)

    def test_programm_und_weiterleitung_haben_getrennte_eingaenge(self):
        """Die Weiterleitung zeigt nur auf den zweiten; compose.yaml veröffentlicht weiter nur den ersten."""
        eingaenge = dict(re.findall(r"^https://:(\d+) \{\n\timport shs_web (\S+)\n\}", CADDY, re.MULTILINE))
        self.assertEqual(eingaenge, {"8443": "{remote_host}", "8444": "192.0.2.1"})
        self.assertIn("header_up X-Forwarded-For {args[0]}", CADDY)
        self.assertNotIn("8444", (HIER / "compose.yaml").read_text(encoding="utf-8"))

    def test_caddyfile_wird_mitgeliefert(self):
        self.assertIn('("Caddyfile", ".")', (HIER / "build.spec").read_text(encoding="utf-8"))

    def test_adresse_ohne_https_wird_umgeleitet(self):
        """Marcos Abnahme 29.12.2026. Die Reihenfolge zählt: Nach „tls“ käme die Umleitung nie an die Reihe."""
        self.assertRegex(CADDY, r"listener_wrappers \{\s+http_redirect\s+tls\s+\}")


class MitAttrappe(unittest.TestCase):
    def setUp(self):
        self.a = PodmanAttrappe()
        self.dienst = FINGERABDRUCK  # Zertifikat, das unter der Adresse antwortet
        for ziel, ersatz in ((cw.web_sync, {"hole_fingerabdruck": lambda *_a: self.antwort()}),
                             (cw.Verwaltung, {"_pause": lambda _s, _sek: None}), (cw.time, {"monotonic": self.uhr})):
            for name, neu in ersatz.items():
                p = mock.patch.object(ziel, name, neu)
                p.start()
                self.addCleanup(p.stop)
        self._zeit = 0.0

    def uhr(self):
        self._zeit += 5
        return self._zeit

    def antwort(self):
        if isinstance(self.dienst, Exception):
            raise self.dienst
        return self.dienst

    def eingerichtet(self, version="1.0.67"):
        v = verwaltung(self.a, version)
        v.starten()
        return v


class TestAblauf(MitAttrappe):
    def test_einrichten_starten_stoppen(self):
        v = verwaltung(self.a)
        self.assertEqual(v.stand().zustand, "nichts")
        self.assertEqual(v.starten(), FINGERABDRUCK)
        stand = v.stand()
        self.assertEqual((stand.zustand, stand.aktuell, stand.fingerabdruck), ("laeuft", True, FINGERABDRUCK))
        self.assertEqual(self.a.images, set(v.rahmen.images()))
        geheim = dict(self.a.inhalte)
        v.stoppen()
        self.assertEqual(v.stand().zustand, "gestoppt")
        v.starten()
        self.assertEqual(dict(self.a.inhalte), geheim)
        self.assertEqual(self.a.zaehlen("create"), 3)

    def test_geheimnisse_nur_ueber_die_eingabe(self):
        v = self.eingerichtet()
        alles = "\n".join(teil for a in self.a.aufrufe for teil in a)
        werte = [s.decode() for n, s in self.a.inhalte.items() if "caddyfile" not in n]
        self.assertEqual(len(werte), 4)
        self.assertEqual(len(set(werte)), 4)
        for wert in werte:
            self.assertNotIn(wert, alles)
        self.assertTrue(v.admin_anlegen(" admin ", "ganz-geheim"))
        self.assertFalse(v.admin_anlegen("zweiter", "ganz-geheim"))
        v.admin_passwort_setzen("admin", "neu-und-ganz-geheim")
        self.assertEqual(self.a.admins, {"admin": "neu-und-ganz-geheim"})
        self.assertNotIn("ganz-geheim", "\n".join(teil for a in self.a.aufrufe for teil in a))
        self.a.exec_antwort["python"] = lambda _e: cp.Rueckgabe(1, b"", "Traceback ... ganz-geheim")
        for handlung in (v.admin_anlegen, v.admin_passwort_setzen):
            with self.assertRaises(cp.ContainerFehler) as fehler:
                handlung("admin", "ganz-geheim")
            self.assertNotIn("ganz-geheim", str(fehler.exception))
            self.assertNotIn("Traceback", str(fehler.exception))  # nichts aus dem Container anzeigen

    def test_administrator_passwort_nur_fuer_vorhandene(self):
        v = self.eingerichtet()
        self.a.admins = {"chef": "alt-alt-alt", "zweiter": "alt-alt-alt"}
        geheim = dict(self.a.inhalte)
        with self.assertRaises(cp.ContainerFehler) as fehler:
            v.admin_passwort_setzen("helfer", "neu-neu-neu")
        self.assertIn("nichts geändert", fehler.exception.meldung)
        v.admin_passwort_setzen("chef", "neu-neu-neu")
        self.assertEqual(self.a.admins, {"chef": "neu-neu-neu", "zweiter": "alt-alt-alt"})
        self.assertEqual(self.a.inhalte, geheim)  # der Schlüssel der Web-Version bleibt
        self.assertEqual(v.administratoren(), ["chef", "zweiter"])

    def test_administrator_passwort_nur_im_eigenen_passenden_container(self):
        v = self.eingerichtet()
        self.a.admins = {"chef": "alt-alt-alt"}
        self.dienst = "ab" * 32  # ein anderes Programm antwortet
        with self.assertRaises(cp.ContainerFehler):
            v.admin_passwort_setzen("chef", "neu-neu-neu")
        self.dienst = FINGERABDRUCK
        with self.assertRaises(cp.ContainerFehler):
            verwaltung(self.a, "1.0.68").admin_passwort_setzen("chef", "neu-neu-neu")
        v.stoppen()
        with self.assertRaises(cp.ContainerFehler):
            v.admin_passwort_setzen("chef", "neu-neu-neu")
        self.assertEqual(self.a.admins, {"chef": "alt-alt-alt"})
        self.assertFalse(any(b"neu-neu-neu" in e for e in self.a.eingaben))

    def test_abgebrochene_einrichtung_geht_an_jeder_stelle_weiter(self):
        """Bricht nach jedem einzelnen Befehl einmal ab; das nächste Starten macht fertig, ohne etwas zu überschreiben."""
        self.eingerichtet()
        schritte = len(self.a.aufrufe)
        for n in range(1, schritte):
            a = PodmanAttrappe()
            abbruch = threading.Event()

            def starter(args, _a=a, _n=n, _ab=abbruch, **k):
                ergebnis = _a(args, **k)
                if len(_a.aufrufe) >= _n:
                    _ab.set()
                return ergebnis

            v = cw.Verwaltung(cp.Podman("podman", "c", abbruch, starter), cw.Rahmen("1.0.67", CADDY))
            try:
                v.starten()
            except cp.Abgebrochen:
                self.assertFalse([c["Name"] for c in a.container.values() if c["State"]["Running"]], n)
            passwort = a.inhalte.get("shs-programm-db-passwort")
            verwaltung(a).starten()
            self.assertEqual(verwaltung(a).stand().zustand, "laeuft", n)
            if passwort:
                self.assertEqual(a.inhalte["shs-programm-db-passwort"], passwort)

    def test_fehler_beim_starten_stoppt_wieder(self):
        for was in ("ungesund", "faellt_um"):
            with self.subTest(was):
                a = self.a = PodmanAttrappe()
                getattr(a, was).add(cw.Rahmen("1.0.67", "").web_image)
                with self.assertRaises(cp.ContainerFehler):
                    verwaltung(a).starten()
                self.assertFalse(any(c["State"]["Running"] for c in a.container.values()))

    def test_kein_internet(self):
        self.a.stoerung[("pull", "caddy")] = cp.Rueckgabe(125, b"", "dial tcp: lookup registry-1.docker.io: no such host")
        with self.assertRaises(cp.ContainerFehler) as fehler:
            verwaltung(self.a).starten()
        self.assertIn("Internet", fehler.exception.meldung)
        self.assertFalse(self.a.container)
        verwaltung(self.a).starten()

    def test_fremder_dienst_unter_der_adresse(self):
        self.dienst = "ab" * 32
        with self.assertRaises(cp.ContainerFehler) as fehler:
            verwaltung(self.a).starten()
        self.assertIn("anderes Programm", fehler.exception.meldung)
        self.assertFalse(any(c["State"]["Running"] for c in self.a.container.values()))

    def test_fremdes_mit_gleichem_namen_bleibt(self):
        for quelle, name in (("volumes", "shs-programm-g1-daten"), ("netze", "shs-programm-g1-netz")):
            a = PodmanAttrappe()
            getattr(a, quelle)[name] = {"Name": name, "Labels": {}}
            with self.assertRaises(cp.ContainerFehler) as fehler:
                verwaltung(a).starten()
            self.assertIn("nichts geändert", fehler.exception.meldung)
            self.assertIn(name, getattr(a, quelle))
        a = PodmanAttrappe()
        a.secrets["shs-programm-tls"] = {"Name": "shs-programm-tls", "Spec": {"Labels": {}}}
        with self.assertRaises(cp.ContainerFehler):
            verwaltung(a).starten()

    def test_label_allein_macht_keinen_eigenen(self):
        r = cw.Rahmen("1.0.67", CADDY)
        for nr, (name, rolle) in enumerate((("fremd-db", "db"), ("shs-programm-g1-web", "db"), ("shs-programm-g2-db", "db"))):
            self.a.anlegen(name, "docker.io/library/postgres:16", {r.label: r.label_wert, "rolle": rolle, "generation": "1"}, [f"d{nr}"],
                           laeuft=True)
        self.a.volumes["fremde-daten"] = {"Name": "fremde-daten", "Labels": {r.label: r.label_wert, "generation": "1"}}
        v = verwaltung(self.a)
        self.assertEqual(v.stand().zustand, "nichts")
        v._stoppen([c["Id"] for c in self.a.container.values() if c["Name"] == "fremd-db"])
        self.assertEqual(self.a.zaehlen("stop"), 0)
        v.entfernen(True)
        self.assertEqual((len(self.a.container), list(self.a.volumes)), (3, ["fremde-daten"]))

    def test_entfernen_ohne_daten_loescht_nie_daten(self):
        v = self.eingerichtet()
        geheim = dict(self.a.secrets)
        v.entfernen(mit_daten=False)
        self.assertEqual((self.a.container, list(self.a.volumes), self.a.secrets), ({}, ["shs-programm-g1-daten"], geheim))
        self.assertFalse(self.a.zaehlen("volume", "rm") + self.a.zaehlen("secret", "rm"))

    def test_vor_dem_loeschen_neu_gelesen(self):
        """Nach der Rückfrage kam etwas dazu: nichts löschen, neu fragen (`Geaendert`), und der Container läuft weiter."""
        v = self.eingerichtet()
        self.a.exec_antwort["psql"] = lambda _e: psql_vollstaendig(self.text)
        zeile = '77\n{"schema": "termin_1", "verein": "HSV Muster", "ort": null, "datum": "2026-11-14", "summe": "%s", "web": 3}\n'

        def neue_eintragung():
            self.text = zeile % "bb"

        def neu_gestartet():
            next(c for c in self.a.container.values() if c["Name"].endswith("-db"))["State"]["StartedAt"] = "2026-12-25T11:00:00Z"

        for aendern in (neue_eintragung, neu_gestartet, lambda: verwaltung(self.a, "1.0.68").aktualisieren()):
            self.text = zeile % "aa"
            gesehen = v.gesehen()
            aendern()
            for mit_daten in (True, False):
                with self.assertRaises(cw.Geaendert):
                    v.entfernen(mit_daten, gesehen)
            self.assertEqual((len(self.a.container), len(self.a.volumes)), (3, 1))
            self.assertEqual(v.stand().zustand, "laeuft")
        v.entfernen(True, v.gesehen())
        self.assertEqual((self.a.container, self.a.volumes), ({}, {}))

    def test_vergleich_scheitert(self):
        v = self.eingerichtet()
        gesehen = v.gesehen()
        ps = self.a._ps
        self.a._ps = lambda a, e: self.a._fehler("weg") if self.a.zaehlen("stop") else ps(a, e)
        with self.assertRaises(cp.ContainerFehler):
            v.entfernen(True, gesehen)
        self.a._ps = ps
        self.assertEqual(v.stand().zustand, "laeuft")

    def test_label_unmittelbar_vor_dem_loeschen(self):
        """Gehört etwas zwischen Suchen und Löschen nicht mehr dem Programm, bleibt es."""
        for art, quelle in (("container", "container"), ("volume", "volumes"), ("network", "netze"), ("secret", "secrets")):
            with self.subTest(art):
                a = self.a = PodmanAttrappe()
                v = self.eingerichtet()
                v.stoppen()
                echt, gelesen = a._inspizieren if art != "container" else a._container, []

                def dazwischen(*args, _echt=echt, _art=art, _q=quelle, _gelesen=gelesen, **k):
                    antwort = _echt(*args, **k)
                    # Netze liest das Entfernen nur einmal, direkt vor dem Löschen: schon beim Suchen der Datenträger ändern.
                    if _art == "container" or args[2] == {"network": "volume"}.get(_art, _art):
                        _gelesen.append(1)
                        if len(_gelesen) == 1:
                            for o in getattr(a, _q).values():
                                ziel = o["Config"] if _art == "container" else o.get("Spec", o)
                                ziel["labels" if _art == "network" else "Labels"] = {}
                    return antwort

                setattr(a, "_inspizieren" if art != "container" else "_container", dazwischen)
                vorher = len(getattr(a, quelle))
                try:
                    v.entfernen(True)
                except cp.ContainerFehler:
                    pass
                self.assertEqual(len(getattr(a, quelle)), vorher)

    def test_entfernen_nur_eigenes(self):
        self.a.anlegen("fremd", "docker.io/library/postgres:16", {"rolle": "db", "generation": "1"}, ["fremd-daten"], [], True)
        self.a.volumes["fremd-daten"] = {"Name": "fremd-daten", "Labels": {}}
        v = self.eingerichtet()
        v.entfernen(mit_daten=False)
        self.assertEqual(sorted(self.a.volumes), ["fremd-daten", "shs-programm-g1-daten"])
        self.assertEqual(v.stand().zustand, "unvollstaendig")
        v.starten()
        v.entfernen(mit_daten=True)
        self.assertEqual((list(self.a.volumes), self.a.secrets, self.a.netze), (["fremd-daten"], {}, {}))
        self.assertEqual([c["Name"] for c in self.a.container.values()], ["fremd"])
        self.assertTrue(self.a.images)
        self.assertFalse([x for x in self.a.aufrufe if "prune" in x or x[0] in ("rmi", "machine")])

    def test_label_unmittelbar_vor_dem_stoppen(self):
        """Verschwindet das Label zwischen Suchen und Stoppen, bleibt der Container in Ruhe."""
        v = self.eingerichtet()
        ids = list(self.a.container)
        for c in self.a.container.values():
            c["Config"]["Labels"] = {}
        v._stoppen(ids)
        self.assertEqual(self.a.zaehlen("stop"), 0)

    def test_eingriff_ist_nicht_noetig_wenn_alles_laeuft(self):
        v = self.eingerichtet()
        vorher = self.a.zaehlen("start")
        v.starten()
        self.assertEqual(self.a.zaehlen("start"), vorher)

    def test_ein_teil_fehlt(self):
        v = self.eingerichtet()
        v.stoppen()
        web = next(c for c in self.a.container.values() if c["Name"].endswith("-web"))
        del self.a.container[web["Id"]]
        self.assertEqual(v.stand().zustand, "unvollstaendig")
        v.starten()
        self.assertEqual(v.stand().zustand, "laeuft")


class TestVersion(MitAttrappe):
    """Marco 25.12.2026: Der geladene Container passt immer zur installierten Version."""

    def scheitert(self, v, *teile, tun="starten", art=cp.ContainerFehler):
        with self.assertRaises(art) as fehler:
            getattr(v, tun)()
        for teil in teile:
            self.assertIn(teil, fehler.exception.meldung)

    def test_genau_die_installierte_version(self):
        self.assertEqual(cw.Rahmen(VERSION, "").web_image, f"ghcr.io/mbruver-source/shs-web:{VERSION}")
        for falsch in ("latest", "", "1.0", "1.0.6 6", "1.0.66@x"):
            with self.assertRaises(ValueError):
                cw.Rahmen(falsch, "")
        v = self.eingerichtet("1.0.67")
        self.assertEqual({a[-1] for a in self.a.aufrufe if a[0] == "pull"}, set(v.rahmen.images()))
        for datei in ("container_podman.py", "container_verwaltung.py", "container_voraussetzungen.py", "desktop_container.py"):
            self.assertNotIn("latest", (HIER / datei).read_text(encoding="utf-8"), datei)

    def test_erhoehen_nimmt_alle_stellen_mit(self):
        """bump_version.py auf Kopien: version.txt, version.py, compose.yaml und damit das Image der Verwaltung."""
        import bump_version as bv

        with tempfile.TemporaryDirectory() as ordner:
            ziel = Path(ordner)
            for konstante, name in (("VERSION_DATEI", "version.txt"), ("VERSION_INFO_DATEI", "version_info.txt"),
                                    ("VERSION_PY_DATEI", "version.py"), ("COMPOSE_DATEI", "compose.yaml"),
                                    ("HANDBUCH_DATEI", "docs/HANDBUCH.md")):
                (ziel / Path(name).name).write_bytes((HIER / name).read_bytes())
                p = mock.patch.object(bv, konstante, ziel / Path(name).name)
                p.start()
                self.addCleanup(p.stop)
            neu = bv.main()
            self.assertNotEqual(neu, VERSION)
            raum = {}
            exec((ziel / "version.py").read_text(encoding="utf-8"), raum)
            image = re.search(r"(ghcr\.io/\S+/shs-web:[\d.]+)", (ziel / "compose.yaml").read_text(encoding="utf-8"))[1]
            self.assertEqual({(ziel / "version.txt").read_text(encoding="utf-8").strip(), raum["VERSION"], image.rpartition(":")[2]}, {neu})
            self.assertEqual(cw.Rahmen(raum["VERSION"], "").web_image, image)
            self.assertIn(f"Version {neu}.", (ziel / "HANDBUCH.md").read_text(encoding="utf-8"))

    def test_image_traegt_die_version(self):
        self.assertIn("COPY shs_core.py app_web.py version.py ./", (HIER / "Containerfile").read_text(encoding="utf-8"))
        self.assertIn('LABEL org.opencontainers.image.version="${SHS_VERSION}"', (HIER / "Containerfile").read_text(encoding="utf-8"))
        self.assertIn("SHS_VERSION=${{ steps.version.outputs.version }}",
                      (HIER / ".github/workflows/build-container.yml").read_text(encoding="utf-8"))

    def test_auskunft_des_dienstes(self):
        """Der Aufruf im Container und die Adresse in app_web_api.py gehören zusammen."""
        adresse = re.search(r"localhost:5000/api(/\w+)'", cw.Verwaltung._DIENST_VERSION)[1]
        self.assertIn(f'@api.get("{adresse}")', (HIER / "app_web_api.py").read_text(encoding="utf-8"))
        self.assertIn('return jsonify({"version": VERSION})', (HIER / "app_web_api.py").read_text(encoding="utf-8"))

    def test_falsche_version_im_image(self):
        v = verwaltung(self.a)
        self.a.versionen[v.rahmen.web_image] = "1.0.66"
        self.scheitert(v, "erwartet Version 1.0.67", "gefunden 1.0.66", art=cp.LadeFehler)
        self.assertFalse(self.a.container)
        self.a.versionen.clear()
        self.a.version_labels[v.rahmen.web_image] = "1.0.65"
        self.scheitert(v, "gefunden 1.0.65")
        self.a.version_labels[v.rahmen.web_image] = "1.0.67"
        v.starten()

    def test_falsches_lokales_image_wird_einmal_neu_geladen(self):
        v = verwaltung(self.a)
        web = v.rahmen.web_image
        self.a.images.add(web)
        self.a.versionen[web] = "1.0.60"
        echt = self.a._pull
        self.a._pull = lambda a, e: (self.a.versionen.pop(a[-1], None), echt(a, e))[1]
        v.starten()
        self.assertEqual(self.a.zaehlen("pull", "--quiet", web), 1)

    def test_dienst_meldet_andere_version(self):
        v = verwaltung(self.a)
        self.a.dienst_version = "1.0.60"
        self.scheitert(v, "gemeldet 1.0.60")
        proxy = next(c for c in self.a.container.values() if c["Name"].endswith("proxy"))
        self.assertEqual(proxy["State"]["StartedAt"], cw._NIE)  # nie erreichbar gewesen
        self.assertFalse(any(c["State"]["Running"] for c in self.a.container.values()))
        self.a.dienst_version = None
        v.starten()

    def test_version_noch_nicht_veroeffentlicht(self):
        for text in ("manifest unknown", "denied", "unauthorized"):
            self.a.stoerung[("pull", "shs-web")] = cp.Rueckgabe(125, b"", "Error: " + text)
            self.scheitert(verwaltung(self.a), "1.0.67", "Eine andere Version nimmt das Programm nicht", art=cp.LadeFehler)
        self.assertEqual({a[-1] for a in self.a.aufrufe if a[0] == "pull"}, {"ghcr.io/mbruver-source/shs-web:1.0.67"})
        self.assertFalse(self.a.images)
        verwaltung(self.a).starten()

    def test_vor_jedem_start_vergleichen(self):
        self.eingerichtet("1.0.66").stoppen()
        starts = self.a.zaehlen("start")
        self.scheitert(verwaltung(self.a, "1.0.67"), "1.0.66", "1.0.67", "Aktualisieren")
        self.assertEqual(self.a.zaehlen("start"), starts)

    def test_laufender_alter_bleibt_in_ruhe(self):
        self.eingerichtet("1.0.66")
        self.scheitert(verwaltung(self.a, "1.0.67"), "Aktualisieren")
        self.assertEqual(self.a.zaehlen("stop"), 0)

    def test_neuer_container_wird_nie_zurueckgestuft(self):
        neu = self.eingerichtet("1.0.67")
        alt = verwaltung(self.a, "1.0.66")
        for nur_daten in (False, True):  # auch, wenn nur noch der Datenträger da ist
            if nur_daten:
                neu.entfernen(mit_daten=False)
            vorher = (set(self.a.container), list(self.a.volumes))
            self.assertTrue(alt.stand().neuer_als_programm)
            self.scheitert(alt, "Programm aktualisieren")
            self.scheitert(alt, "Programm aktualisieren", tun="aktualisieren")
            self.assertEqual((set(self.a.container), list(self.a.volumes)), vorher)

    def test_alte_daten_ohne_container_werden_kopiert(self):
        self.eingerichtet("1.0.66").entfernen(mit_daten=False)
        self.a.faellt_um.add("ghcr.io/mbruver-source/shs-web:1.0.67")
        self.scheitert(verwaltung(self.a, "1.0.67"))
        self.assertEqual(list(self.a.volumes), ["shs-programm-g1-daten"])
        self.a.faellt_um.clear()
        verwaltung(self.a, "1.0.67").starten()
        self.assertEqual(list(self.a.volumes), ["shs-programm-g2-daten"])
        self.assertTrue(any(a[0] == "run" and "cp -a" in a[-1] for a in self.a.aufrufe))

    def test_andere_einstellungen_gelten_als_nicht_aktuell(self):
        self.eingerichtet()
        self.assertTrue(verwaltung(self.a).stand().aktuell)
        self.assertFalse(verwaltung(self.a, port_weiter=6000).stand().aktuell)

    def test_hoechste_gelaufene_generation_gilt(self):
        v = self.eingerichtet()
        for n in (9, 10):
            v._aufbauen(n, rollen=("db", "web"), beleg="ab")
        self.assertEqual(v.stand().generation.nummer, 1)
        for n in (9, 10):
            v._container_anlegen(n, "proxy")
        self.assertEqual((v.stand().generation.nummer, [g.nummer for g in v.stand().weitere]), (10, [1, 9]))

    def test_kein_eingang_gelaufen_dann_gilt_der_niedrigste(self):
        """Ein höherer Stand ohne Eingang ist nur der Rest eines Aktualisierens. Mit Eingang kann ihn auch jemand von Hand öffnen."""
        v = verwaltung(self.a)
        v._aufbauen(1)
        v._aufbauen(2, rollen=("db", "web"), beleg="ab")
        self.assertEqual((v.stand().generation.nummer, [g.nummer for g in v.stand().weitere], v.stand().konflikt), (1, [2], []))
        v._hochfahren(2, ("db", "web"))  # alles außer dem Eingang
        self.assertEqual(v.stand().generation.nummer, 1)
        v._container_anlegen(2, "proxy")
        self.assertEqual(v.stand().generation.nummer, 2)

    def test_fehlender_datentraeger_wird_nicht_durch_einen_leeren_ersetzt(self):
        for version in ("1.0.66", "1.0.67"):
            with self.subTest(version):
                self.a = PodmanAttrappe()
                self.eingerichtet(version).stoppen()
                self.a.volumes.clear()
                v = verwaltung(self.a)
                vorher = [c["Id"] for c in self.a.container.values()]
                for handlung in (v.starten if version == "1.0.67" else v.aktualisieren, v.aktualisieren):
                    with self.assertRaises(cp.ContainerFehler) as fehler:
                        handlung()
                    self.assertIn("fehlt der Datenträger", fehler.exception.meldung)
                self.assertEqual((self.a.volumes, [c["Id"] for c in self.a.container.values()]), ({}, vorher))
                v.entfernen(True)
                self.assertEqual((self.a.container, self.a.secrets), ({}, {}))

    def test_teststand(self):
        v = verwaltung(self.a, web_image="localhost/shstest-web:dev", teststand=True)
        self.scheitert(v, "Teststand", art=cp.LadeFehler)
        self.assertEqual(self.a.zaehlen("pull"), 0)
        self.a.images.add("localhost/shstest-web:dev")
        self.scheitert(v, "gefunden dev")  # auch hier muss die Version stimmen
        self.a.versionen["localhost/shstest-web:dev"] = "1.0.67"
        v.starten()


class TestAktualisieren(MitAttrappe):
    def setUp(self):
        super().setUp()
        self.eingerichtet("1.0.66")
        self.neu = verwaltung(self.a, "1.0.67")

    def namen(self):
        return sorted(c["Name"] for c in self.a.container.values() if c["State"]["Running"])

    def test_aktualisieren(self):
        self.assertFalse(self.neu.stand().aktuell)
        self.neu.aktualisieren()
        stand = self.neu.stand()
        self.assertEqual((stand.zustand, stand.aktuell, stand.version, stand.generation.nummer), ("laeuft", True, "1.0.67", 2))
        self.assertEqual(list(self.a.volumes), ["shs-programm-g2-daten"])
        self.assertEqual(len(self.a.container), 3)
        self.assertEqual(self.a.images, set(self.neu.rahmen.images()))  # das vorige Web-Image ist weg

    def test_voriges_image_bleibt_wenn_es_jemand_benutzt(self):
        alt = "ghcr.io/mbruver-source/shs-web:1.0.66"
        self.a.compose_projekt("shs-alt", web=alt)
        self.neu.aktualisieren()
        self.assertIn(alt, self.a.images)
        self.assertEqual(self.a.zaehlen("rmi", "--no-prune", alt), 1)
        self.assertEqual(self.neu.stand().zustand, "laeuft")

    def test_neuer_war_schon_erreichbar(self):
        """Dann kann dort schon etwas eingetragen sein: nicht zurücknehmen, nichts löschen."""
        self.dienst = cw.web_sync.WebFehler("nicht erreichbar")
        with self.assertRaises(cp.ContainerFehler) as fehler:
            self.neu.aktualisieren()
        self.assertIn("schon auf Version 1.0.67 umgestellt", fehler.exception.meldung)
        self.assertEqual((self.neu.stand().version, sorted(self.a.volumes)), ("1.0.67", ["shs-programm-g1-daten", "shs-programm-g2-daten"]))
        self.dienst = FINGERABDRUCK
        self.neu.starten()
        self.assertEqual((self.neu.stand().zustand, list(self.a.volumes)), ("laeuft", ["shs-programm-g2-daten"]))

    def test_waehrend_der_kopie_gestartet(self):
        """Jemand startet die alte Datenbank, während sie kopiert wird: Die Kopie ist vielleicht unvollständig und wird verworfen."""
        def kopiert(_von, _nach):
            for tun in ("start", "stop"):
                self.a(["p", tun, "shs-programm-g1-db"])

        with mock.patch.object(self.a, "kopiert", kopiert, create=True), self.assertRaises(cp.ContainerFehler) as fehler:
            self.neu.aktualisieren()
        self.assertIn("während der Kopie gestartet", fehler.exception.meldung)
        self.assertIn("läuft weiter", fehler.exception.meldung)
        self.assertEqual((self.neu.stand().generation.nummer, list(self.a.volumes)), (1, ["shs-programm-g1-daten"]))

    def test_unklar_ob_der_neue_erreichbar_war(self):
        """Der neue Eingang startet vielleicht noch, und Podman sagt nichts dazu: nichts löschen, nichts zurücknehmen, und nichts behaupten."""
        self.dienst = cw.web_sync.WebFehler("nicht erreichbar")
        with mock.patch.object(cw.Verwaltung, "_eingang_weg", return_value=None), self.assertRaises(cp.ContainerFehler) as fehler:
            self.neu.aktualisieren()
        self.assertIn("unklar, ob schon der neue Stand gilt", fehler.exception.meldung)
        self.assertEqual(sorted(self.a.volumes), ["shs-programm-g1-daten", "shs-programm-g2-daten"])
        self.dienst = FINGERABDRUCK
        self.assertFalse(self.neu.stand().konflikt)  # die Kopie ist vollständig: Der neue gilt, der alte ist ein Rest
        self.neu.starten()
        self.assertEqual((self.neu.stand().zustand, list(self.a.volumes)), ("laeuft", ["shs-programm-g2-daten"]))

    def test_scheitert_auch_das_aufraeumen_fragt_nichts(self):
        """Der Eingang ließ sich nicht anlegen, und der Rest der Kopie bleibt liegen: Sie war nie offen, also gilt der alte Stand ohne Frage."""
        anlegen, volume = cw.Verwaltung._container_anlegen, self.a._volume

        def ohne_eingang(selbst, nummer, rolle):
            anlegen(selbst, nummer, rolle)
            if rolle == "proxy":
                raise cp.ContainerFehler("kaputt")

        self.a._volume = lambda a, e: self.a._fehler("kaputt") if a[0] == "rm" else volume(a, e)
        with mock.patch.object(cw.Verwaltung, "_container_anlegen", ohne_eingang), self.assertRaises(cp.ContainerFehler):
            self.neu.aktualisieren()
        self.a._volume = volume
        self.assertIn("shs-programm-g2-daten", self.a.volumes)
        stand = self.neu.stand()
        self.assertEqual((stand.generation.nummer, stand.konflikt), (1, []))

    def test_beleg_gilt_nicht_mit_eingang(self):
        """Podman legt den Eingang verspätet doch noch an: Dann kann jemand eingetragen haben, egal was der Beleg sagt."""
        self.neu.aktualisieren()
        g = self.neu.stand().generation
        nummer, beleg = g.nummer, cw._labels(g.volume)["beleg"]
        self.neu._beleg_schreiben(nummer, "ungeoeffnet", beleg)

        def nie_offen() -> bool:
            gens = self.neu._generationen()
            self.neu._belege_lesen(gens)  # von selbst erst bei mehreren Ständen
            return gens[-1].nie_offen

        self.assertFalse(nie_offen())
        self.a(["p", "rm", "--force", f"shs-programm-g{nummer}-proxy"])
        self.assertTrue(nie_offen())

    def test_aufraeumen_haelt_den_alten_nicht_auf(self):
        """Scheitert beim Zurücknehmen jedes Aufräumen, läuft der alte Container trotzdem wieder."""
        self.a.faellt_um.add(self.neu.rahmen.web_image)
        rm, volume = self.a._rm, self.a._volume
        self.a._rm = lambda a, e: self.a._fehler("kaputt")
        self.a._volume = lambda a, e: self.a._fehler("kaputt") if a[0] == "rm" else volume(a, e)
        with self.assertRaises(cp.ContainerFehler) as fehler:
            self.neu.aktualisieren()
        self.assertIn("alte Stand ist wieder da", fehler.exception.meldung)
        self.assertEqual((self.neu.stand().version, self.neu.stand().zustand), ("1.0.66", "laeuft"))
        self.a._rm, self.a._volume = rm, volume
        self.a.faellt_um.clear()
        self.neu.aktualisieren()
        self.assertEqual(list(self.a.volumes), ["shs-programm-g2-daten"])

    def test_keine_herabstufung(self):
        self.neu.aktualisieren()
        alt = verwaltung(self.a, "1.0.66").stand()
        self.assertTrue(alt.neuer_als_programm)
        self.assertFalse(self.neu.stand().neuer_als_programm)
        self.assertTrue(verwaltung(self.a, "1.0.9").stand().neuer_als_programm)

    def test_zweites_fenster_wartet(self):
        """Sonst hielte das erste Fenster nach dem Laden den Stand des zweiten für einen Rest und löschte ihn samt Daten."""
        zweites, meldungen, laden = verwaltung(self.a), [], self.a._pull

        def pull(a, e):
            for handlung in (zweites.aktualisieren, zweites.starten, zweites.stoppen, lambda: zweites.entfernen(True),
                             lambda: zweites.admin_passwort_setzen("admin", "neues-passwort")):
                with self.assertRaises(cp.ContainerFehler) as fehler:
                    handlung()
                meldungen.append(fehler.exception.meldung)
            return laden(a, e)

        self.a.images.clear()
        self.a._pull = pull
        verwaltung(self.a).aktualisieren()
        self.assertTrue(meldungen and all("anderes Programmfenster" in m for m in meldungen), meldungen)
        self.assertEqual(verwaltung(self.a).stand().zustand, "laeuft")
        zweites.stoppen()  # danach wieder frei

    def test_stand_aendert_sich_beim_laden(self):
        laden = cw.Verwaltung.images_laden

        def dazwischen(v, images=None):
            laden(v, images)
            if images is None:
                self.a.volumes["shs-programm-g2-daten"] = {"Name": "shs-programm-g2-daten", "Labels": {
                    v.rahmen.label: v.rahmen.label_wert, "generation": "2"}}

        with mock.patch.object(cw.Verwaltung, "images_laden", dazwischen), self.assertRaises(cp.ContainerFehler) as fehler:
            verwaltung(self.a).aktualisieren()
        self.assertIn("inzwischen geändert", fehler.exception.meldung)
        self.assertIn("shs-programm-g2-daten", self.a.volumes)

    def test_jeder_fehlschlag_laesst_den_alten_stand_laufen(self):
        vorher = self.namen()
        self.a.images.discard(self.neu.rahmen.web_image)
        for stelle in (("pull", "shs-web"), ("create", "-web"), ("run", "cp -a"), ("start", ""), ("healthcheck", "")):
            with self.subTest(stelle):
                if stelle[0] == "pull":
                    self.a.images.discard(self.neu.rahmen.web_image)
                stoerung = ZEITUEBERSCHREITUNG if stelle[0] != "create" else cp.Rueckgabe(125, b"", "kaputt")
                self.a.stoerung[stelle] = stoerung
                with self.assertRaises(cp.ContainerFehler):
                    self.neu.aktualisieren()
                self.assertEqual(self.a.stoerung, {}, "Störung nicht erreicht")
                self.assertEqual(self.namen(), vorher)
                self.assertEqual(list(self.a.volumes), ["shs-programm-g1-daten"])

    def test_neue_version_wird_nicht_gesund(self):
        self.a.faellt_um.add(self.neu.rahmen.web_image)
        with self.assertRaises(cp.ContainerFehler) as fehler:
            self.neu.aktualisieren()
        self.assertIn("alte Stand ist wieder da", fehler.exception.meldung)
        self.assertEqual(self.neu.stand().version, "1.0.66")
        self.assertEqual(self.neu.stand().zustand, "laeuft")

    def test_aufraeumen_scheitert_ist_kein_fehler(self):
        self.a.stoerung[("rm", "")] = ZEITUEBERSCHREITUNG
        self.neu.aktualisieren()
        self.assertEqual((self.neu.stand().version, len(self.neu.stand().weitere)), ("1.0.67", 1))
        self.neu.starten()
        self.assertEqual(self.neu.stand().weitere, [])

    def test_nach_dem_proxy_nicht_mehr_abbrechbar(self):
        abbruch = threading.Event()

        def starter(args, **k):
            ergebnis = self.a(args, **k)
            if args[-2] == "start" and self.a.container[args[-1]]["Name"] == "shs-programm-g2-proxy":
                abbruch.set()
            return ergebnis

        cw.Verwaltung(cp.Podman("podman", "c", abbruch, starter), cw.Rahmen("1.0.67", CADDY)).aktualisieren()
        self.assertEqual(self.neu.stand().version, "1.0.67")

    def test_laufende_datenbank_wird_nie_kopiert(self):
        self.a._stop = lambda *_a: None  # Podman meldet Erfolg, der Container läuft aber weiter
        with self.assertRaises(cp.ContainerFehler):
            self.neu.aktualisieren()
        self.assertFalse([a for a in self.a.aufrufe if a[0] == "run" and "cp -a" in a[-1]])
        self.assertEqual(list(self.a.volumes)[0], "shs-programm-g1-daten")

    def test_verbindungsfehler_ist_nicht_gibt_es_nicht(self):
        self.a.stoerung[("container", "inspect")] = cp.Rueckgabe(125, b"[]", "dial tcp: lookup x: no such host")
        with self.assertRaises(cp.ContainerFehler):
            self.neu.stand()

    def test_absturz_mittendrin(self):
        """Das Programm endet während des Wechsels: Solange der neue keinen Eingang hat, gilt der alte, danach der neue Stand."""
        g1 = {c["Name"]: c for c in self.a.container.values()}
        self.neu._aufbauen(2, rollen=("db", "web"), beleg="ab")
        self.neu._stoppen([c["Id"] for c in g1.values()])
        stand = self.neu.stand()
        self.assertEqual((stand.generation.nummer, len(stand.weitere)), (1, 1))
        verwaltung(self.a, "1.0.66").starten()
        self.assertEqual(self.neu.stand().weitere, [])

    def test_ohne_angabe_der_herkunft_wird_nichts_geloescht(self):
        self.neu._aufbauen(2)
        self.neu.stoppen()
        self.neu._hochfahren(2)
        stand = self.neu.stand()
        self.assertEqual((stand.generation.nummer, [g.nummer for g in stand.konflikt]), (2, [1]))

    def test_gestoppt_bleibt_beim_fehlschlag_gestoppt(self):
        self.neu.stoppen()
        self.a.faellt_um.add(self.neu.rahmen.web_image)
        with self.assertRaises(cp.ContainerFehler):
            self.neu.aktualisieren()
        self.assertEqual(self.neu.stand().zustand, "gestoppt")


class TestErgebnisStand(MitAttrappe):
    def test_lesen(self):
        v = self.eingerichtet()
        self.a.exec_antwort["psql"] = lambda _e: psql_vollstaendig(
            '77\n{"schema": "termin_1", "verein": "HSV Muster", "ort": null, "datum": "2026-11-14", "summe": "aa", "web": 3, '
            '"ergebnisse": 2, "letzte": "2026-11-14T09:30:00+00:00"}\n')
        self.assertEqual(v.ergebnis_stand(), ("77", [cw.TerminStand("termin_1", "HSV Muster, 14.11.2026", "aa", 3, 2,
                                                                    "2026-11-14T09:30:00+00:00")]))
        # Dieselbe Kennung wie vom Web-Server, mit und ohne Bruchteile einer Sekunde.
        for erstellt, sekunde in (("2026-11-14T08:00:00.123456", 123456), ("2026-11-14T08:00:00.000000", 0)):
            self.a.exec_antwort["psql"] = lambda _e, erstellt=erstellt: psql_vollstaendig(
                '77\n{"schema": "termin_1", "erstellt": "%s", "verein": "A", "summe": "aa", "web": 0}\n' % erstellt)
            wann = datetime.datetime(2026, 11, 14, 9, 0, 0, sekunde, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))
            self.assertEqual(v.ergebnis_stand()[1][0].kennung,
                             db.termin_kennung(db.TerminInfoPostgres(1, "termin_1", None, None, None, 0, wann)))
        v.stoppen()
        self.assertIsNone(v.ergebnis_stand())

    def test_eintragungen_lesen(self):
        """Für die Rückfrage vor dem Löschen: gelesen wird nur in der laufenden Datenbank, und Unerwartetes heißt nie „nichts eingetragen“."""
        v = self.eingerichtet()
        eingaben = []
        gut = '{"schema": "termin_1", "nummer": null, "nachname": "Muster", "vorname": null, "ergebnis": {"suche_unterordnung": 40}}'

        def psql(eingabe, antwort=f"{gut}\n\n{gut.replace('termin_1', 'termin_2')}\n"):
            eingaben.append(bytes(eingabe).decode("utf-8"))
            return psql_vollstaendig(antwort, '{"schema": "termin_3"}')

        self.a.exec_antwort["psql"] = psql
        eintragung = cw.Eintragung(None, "Muster", "", {"suche_unterordnung": 40})
        self.assertEqual(v.eintragungen(), {"termin_1": [eintragung], "termin_2": [eintragung], "termin_3": []})
        self.assertNotRegex(eingaben[0].upper(), r"\b(INSERT|UPDATE|DELETE|DROP|ALTER)\b")
        for kaputt in ("kein json", "[]", '{"schema": "termin_1"}', gut.replace('{"suche_unterordnung": 40}', "null")):
            with self.subTest(kaputt=kaputt), self.assertRaises((ValueError, KeyError, TypeError)):
                self.a.exec_antwort["psql"] = lambda _e, kaputt=kaputt: f'{kaputt}\n{{"schema": "termin_1", "anzahl": 1}}\n{{"ende": 1}}'
                v.eintragungen()
        self.a.exec_antwort["psql"] = lambda _e: '{"ende": 0}\n'
        self.assertEqual(v.eintragungen(), {})
        v.stoppen()
        self.assertIsNone(v.eintragungen())

    def test_unvollstaendige_antwort_gilt_nicht(self):
        """Prüfung 16, X1: Reißt die Antwort ab, ohne dass psql einen Fehler meldet, ist das nie „nichts eingetragen“ oder „kein Termin“."""
        v = self.eingerichtet()
        wer = '{"schema": "termin_%d", "nummer": %d, "nachname": "Muster", "vorname": "", "ergebnis": {}}'
        eintragungen = psql_vollstaendig("\n".join(wer % x for x in ((1, 1), (1, 2), (2, 1))), '{"schema": "termin_3"}').splitlines()
        self.assertEqual(len(eintragungen), 7)  # 3 Teilnehmer, 3 Termine, Schluss
        stand = psql_vollstaendig("77\n" + "\n".join('{"schema": "termin_%d", "summe": "a", "web": 1}' % n for n in (1, 2))).splitlines()
        self.a.exec_antwort["psql"] = lambda _e: "\n".join(zeilen)
        zeilen = eintragungen
        self.assertEqual({s: len(e) for s, e in v.eintragungen().items()}, {"termin_1": 2, "termin_2": 1, "termin_3": 0})
        zeilen = stand
        self.assertEqual([t.schema for t in v.ergebnis_stand()[1]], ["termin_1", "termin_2"])
        for weg in range(1, 2 ** len(eintragungen)):  # jede Auswahl fehlender Zeilen
            zeilen = [z for i, z in enumerate(eintragungen) if not weg >> i & 1]
            with self.subTest(eintragungen=bin(weg)), self.assertRaises((ValueError, KeyError, TypeError)):
                v.eintragungen()
        for weg in range(1, 2 ** len(stand)):
            zeilen = [z for i, z in enumerate(stand) if not weg >> i & 1]
            with self.subTest(stand=bin(weg)):
                self.assertIsNone(v.ergebnis_stand())
        zeilen = [*eintragungen, eintragungen[0]]  # nach dem Schluss kommt nichts mehr
        self.assertRaises(ValueError, v.eintragungen)

    def test_unerwartete_werte_im_stand_gelten_als_nicht_lesbar(self):
        """Prüfung 17, H7: `null` oder etwas anderes statt einer Zahl ist kein Absturz, sondern „ließ sich nicht lesen“."""
        v = self.eingerichtet()
        gut = {"schema": "termin_1", "verein": "A", "summe": "aa", "web": 1, "ergebnisse": 2}
        for falsch in ({"ergebnisse": None}, {"web": None}, {"web": "viele"}, {"web": []}, {"erstellt": 5}, {"erstellt": "gestern"}):
            with self.subTest(falsch=falsch):
                self.a.exec_antwort["psql"] = lambda _e, z=json.dumps({**gut, **falsch}): psql_vollstaendig(f"77\n{z}\n")
                self.assertIsNone(v.ergebnis_stand())
        self.a.exec_antwort["psql"] = lambda _e: psql_vollstaendig(f"77\n{json.dumps(gut)}\n")
        self.assertEqual(v.ergebnis_stand()[1][0].ergebnisse, 2)

    def test_beide_antworten_nennen_dieselben_termine(self):
        stand = ("77", [cw.TerminStand("a", "A", "1", 2), cw.TerminStand("b", "B", "1", 2)])
        for eintragungen, passt in (({"a": [], "b": []}, True), ({"a": []}, False), ({}, False), ({"a": [], "b": [], "c": []}, False), (None, False)):
            self.assertEqual(cw.passende_eintragungen(stand, eintragungen), eintragungen if passt else None)
        self.assertIsNone(cw.passende_eintragungen(None, {}))
        self.assertEqual(cw.passende_eintragungen(("77", []), {}), {})

    def test_zeilen_trennt_nur_der_zeilenumbruch(self):
        """Zeilen werden unter Linux und Windows gleich getrennt."""
        v = self.eingerichtet()
        for zeichen, ende in itertools.product((" ", chr(0x2028), chr(0x2029), chr(0x85)), ("\n", "\r\n")):
            with self.subTest(zeichen=ascii(zeichen), ende=ende):
                text = f"a{zeichen}b"
                eintragung = json.dumps({"schema": "termin_1", "nummer": 3, "nachname": "Gut", "vorname": "Ina", "ergebnis": {"notiz": text}},
                                        ensure_ascii=False)
                self.a.exec_antwort["psql"] = lambda _e, z=f'{eintragung}{ende}{eintragung}{ende}{{"schema": "termin_1", "anzahl": 2}}{ende}{{"ende": 1}}{ende}': z
                self.assertEqual(v.eintragungen(), {"termin_1": [cw.Eintragung(3, "Gut", "Ina", {"notiz": text})] * 2})
                stand = json.dumps({"schema": "termin_1", "verein": text, "ort": "", "datum": "2026-11-14", "summe": "aa", "web": 1}, ensure_ascii=False)
                self.a.exec_antwort["psql"] = lambda _e, z=f'77{ende}{stand}{ende}{{"ende": 1}}{ende}': z
                datenbank, termine = v.ergebnis_stand()
                self.assertEqual((datenbank, [(t.schema, t.web_aenderungen) for t in termine]), ("77", [("termin_1", 1)]))

    def test_titel_in_einer_zeile_und_wie_in_der_datei(self):
        """Der Titel aus der Web-Version ist genau der, den das Programm zur geöffneten Datei zeigt; die Kennung bleibt unverändert."""
        v = self.eingerichtet()
        for verein, ort, datum, titel in (
                ("HSV\n\nNord\u202e", "A\tB", "2026-11-14", "HSV Nord, A B, 14.11.2026"),
                (None, None, None, "termin_1"), ("x" * 200, "y" * 200, "2026-11-14", "x" * 200 + ", " + "y" * 200 + ", 14.11.2026"),
                ("x" * 5000, "", "2026-11-14", "x" * 199 + "…, 14.11.2026"), ("V", "", "z" * 99, "V, " + "z" * 19 + "…"),
                ("V", "", "2027-1-1", "V, 01.01.2027")):
            with self.subTest(titel=titel[:40]):
                zeile = json.dumps(dict(schema="termin_1", verein=verein, ort=ort, datum=datum, summe="aa", web=0))
                self.a.exec_antwort["psql"] = lambda _e, zeile=zeile: psql_vollstaendig(f"77\n{zeile}\n")
                (stand,) = v.ergebnis_stand()[1]
                self.assertEqual((stand.schema, stand.titel), ("termin_1", titel))
                self.assertEqual(db.termin_titel(verein, ort, datum), "" if titel == "termin_1" else titel)

    def test_offen_unklar_geholt(self):
        stand = ("77", [cw.TerminStand("a", "A", "1", 2), cw.TerminStand("b", "B", "1", 2), cw.TerminStand("c", "C", "1", 2),
                        cw.TerminStand("d", "D", "1", 0), cw.TerminStand("e", "E", "1", -1)])
        gemerkt = {("77", "a"): "1", ("77", "b"): "alt"}
        self.assertEqual(cw.offene_ergebnisse(stand, lambda k, s: gemerkt.get((k, s))), (["B"], ["C", "E"]))
        self.assertEqual(cw.offene_ergebnisse(None, lambda k, s: None), ([], [""]))

    def test_geholt_nur_mit_beleg(self):
        stand = ("77", [cw.TerminStand("a", "A", "1", 2), cw.TerminStand("b", "B", "2", 2), cw.TerminStand("c", "C", "1", 0, 3),
                        cw.TerminStand("d", "D", "1", 0, 0)])
        # Leer veröffentlicht und nichts eingetragen („D“): Ohne Beleg fehlt trotzdem nichts.
        self.assertEqual(cw.offene_ergebnisse(stand, lambda k, s: "1", lambda k, s: False), (["B"], ["A", "C"]))
        self.assertEqual(cw.offene_ergebnisse(stand, lambda k, s: "1", lambda k, s: True), (["B"], []))


class TestBeleg(unittest.TestCase):
    """web_beleg.py: Die Termin-Datei sagt selbst, welcher Web-Stand vollständig in ihr steckt."""

    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.pfad = os.path.join(ordner.name, "Prüfung #1 100%.sqlite")
        self.conn = init_db(self.pfad)
        self.addCleanup(self.conn.close)

    def test_schreiben_lesen_ersetzen(self):
        self.assertEqual(web_beleg.belege_der_datei(self.pfad), {})
        for summe in ("aa", "bb"):
            web_beleg.beleg_eintragen(self.conn, "77", "termin_1", summe)
        web_beleg.beleg_eintragen(self.conn, "78", "termin_1", "cc")
        self.assertEqual(web_beleg.belege_der_datei(self.pfad), {("77", "termin_1"): "bb", ("78", "termin_1"): "cc"})
        init_db(self.pfad).close()  # auch nach dem nächsten Öffnen noch da
        self.assertEqual(len(web_beleg.belege_der_datei(self.pfad)), 2)

    def test_nicht_lesbar(self):
        self.assertEqual(web_beleg.belege_der_datei(self.pfad + "x"), web_beleg.FEHLT)
        with open(self.pfad + "x", "wb") as datei:
            datei.write(b"PK" + bytes(1000))
        self.assertEqual(web_beleg.belege_der_datei(self.pfad + "x"), web_beleg.UNLESBAR)

    def test_andere_datenbank_ist_keine_termin_datei(self):
        """Lesbar und mit passender Tabelle, aber ohne Teilnehmer: Der Beleg darin belegt nichts."""
        with closing(sqlite3.connect(self.pfad + "y")) as conn:
            web_beleg.beleg_eintragen(conn, "77", "termin_1", "aa")
        self.assertEqual(web_beleg.belege_der_datei(self.pfad + "y"), web_beleg.UNLESBAR)

    def test_untergeschobenes_zaehlt_nicht(self):
        for aufbau in ("CREATE VIEW geholt_belege AS SELECT '77' AS datenbank, 'termin_1' AS termin, 'aa' AS summe",
                       "CREATE TABLE geholt_belege (datenbank TEXT)",
                       "CREATE TABLE geholt_belege (datenbank, termin, summe)"):
            with self.subTest(aufbau):
                self.conn.execute(aufbau)
                if "termin, summe)" in aufbau:
                    self.conn.execute("INSERT INTO geholt_belege VALUES (77, 'termin_1', x'00')")
                self.conn.commit()
                self.assertEqual(web_beleg.belege_der_datei(self.pfad), {})
                self.conn.execute("DROP VIEW geholt_belege" if "VIEW" in aufbau else "DROP TABLE geholt_belege")

    def _teilnehmer(self):
        return add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Bello", art="ED", stufe=1, disziplin="Trümmerfeld"))

    def test_werte_aus_einer_kopie(self):
        """Werte aus einer Kopie zurückgeholt: Nur was auch sie belegt, gilt danach noch."""
        tid = self._teilnehmer()
        web_beleg.beleg_eintragen(self.conn, "77", "termin_2", "zz")
        kopie = sqlite3.connect(":memory:")
        self.addCleanup(kopie.close)
        kopie.row_factory = sqlite3.Row
        self.conn.backup(kopie)
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 40, 20)
        web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
        self.assertEqual(ergebnis_werte_wiederherstellen(self.conn, kopie, [(tid, "Trümmerfeld")]), 1)
        self.assertEqual(web_beleg.belege_der_datei(self.pfad), {("77", "termin_1"): "", ("77", "termin_2"): "zz"})  # "": belegt nichts mehr

    def test_geloeschten_teilnehmer_zurueckholen(self):
        tid = self._teilnehmer()
        aeltere = teilnehmer_sichern(self.conn, tid)
        web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
        gleich = teilnehmer_sichern(self.conn, tid)
        for sicherung, bleibt in ((gleich, True), (aeltere, False)):
            delete_teilnehmer(self.conn, tid)
            self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
            self.assertEqual(web_beleg.belege_der_datei(self.pfad), {("77", "termin_1"): "aa" if bleibt else ""})

    def _mit_ergebnis(self, zahl):
        ids = [self._teilnehmer() for _ in range(zahl)]
        for nummer, tid in enumerate(ids, 1):
            self.conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer, tid))
            eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 40, 20)
        return ids

    def _gilt(self):
        return web_beleg.belege_der_datei(self.pfad).get(("77", "termin_1"))

    def test_loeschen_mit_ergebnis_nimmt_den_beleg_zurueck(self):
        """Marco 27.12.2026: Der Web-Termin gilt sofort als nicht geholt, und „Rückgängig“ stellt das wieder her, wenn alles wieder da ist."""
        a, b = self._mit_ergebnis(2)
        ohne = self._teilnehmer()
        web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
        delete_teilnehmer(self.conn, ohne)
        self.assertEqual(self._gilt(), "aa")  # ohne Ergebnis geht nichts verloren
        sicherungen = []
        for tid in (a, b):
            sicherungen.append(teilnehmer_sichern(self.conn, tid))
            delete_teilnehmer(self.conn, tid)
            self.assertEqual(self._gilt(), "")
        for sicherung, gilt in zip(sicherungen, ("", "aa")):  # erst, wenn beide wieder da sind
            self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
            self.assertEqual(self._gilt(), gilt)

    def test_unvollstaendig_zurueckgeholt_belegt_nichts(self):
        for was in ("nummer", "ergebnis", "ohne_ergebnis"):
            with self.subTest(was=was):
                self.conn.execute("DELETE FROM teilnehmer")
                self.conn.commit()
                a, = self._mit_ergebnis(1)
                web_beleg.beleg_eintragen(self.conn, "77", "termin_1", was)
                sicherung = teilnehmer_sichern(self.conn, a)
                delete_teilnehmer(self.conn, a)
                if was == "nummer":  # inzwischen vergeben
                    self.conn.execute("UPDATE teilnehmer SET startnummer = 1 WHERE id = ?", (self._teilnehmer(),))
                    self.conn.commit()
                elif was == "ergebnis":  # aus einer Kopie mit anderem Stand
                    sicherung["ergebnis"]["suche_truemmerfeld"] = 39
                else:
                    sicherung["ergebnis"] = None
                self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
                self.assertEqual(self._gilt(), "")

    def test_loeschen_und_zurueckholen_in_zufaelliger_folge(self):
        """Gegen ein einfaches Modell: Es gilt nur ein Beleg, zu dem niemand mit Ergebnis fehlt und den seither nichts anderes aufgehoben hat."""
        zufall = random.Random(12)
        for lauf in range(25):
            self.conn.execute("DELETE FROM teilnehmer")
            self.conn.execute("DROP TABLE IF EXISTS geholt_belege")
            self.conn.commit()
            da, weg, beleg, fehlen, folge = set(self._mit_ergebnis(3)), {}, None, set(), []
            for _schritt in range(25):
                was = zufall.choice(["loeschen", "loeschen", "zurueck", "zurueck", "zurueck", "holen", "abweichung", "kopie"])
                if was == "loeschen" and da:
                    tid = zufall.choice(sorted(da))
                    weg[tid] = teilnehmer_sichern(self.conn, tid), beleg
                    delete_teilnehmer(self.conn, tid)
                    da.remove(tid)
                    fehlen |= {tid} if beleg else set()
                elif was == "zurueck" and weg:
                    tid = zufall.choice(sorted(weg))
                    sicherung, damals = weg.pop(tid)
                    self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
                    da.add(tid)
                    fehlen.discard(tid)
                    if beleg and damals != beleg:
                        beleg = ""
                elif was == "holen":
                    beleg = zufall.choice(["aa", "bb"])
                    web_beleg.beleg_eintragen(self.conn, "77", "termin_1", beleg)
                    fehlen.clear()
                elif was == "abweichung" and beleg:
                    web_beleg.beleg_zuruecknehmen(self.conn, "77", "termin_1")
                    beleg = ""
                elif was == "kopie" and beleg:
                    web_beleg.belege_behalten(self.conn, {})
                    self.conn.commit()
                    beleg = ""
                folge.append(was)
                self.assertEqual(self._gilt(), beleg if not (beleg and fehlen) else "", (lauf, folge))

    def test_kaputter_vermerk_zu_geloeschten_belegt_nichts(self):
        for termin in ("termin_1", "termin_2"):
            web_beleg.beleg_eintragen(self.conn, "77", termin, "aa")
        self.conn.execute("INSERT INTO geholt_belege VALUES ('geloescht', '[1]', 'aa x')")
        self.conn.commit()
        self.assertEqual(set(web_beleg.belege_lesen(self.conn).values()), {""})
        web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
        self.assertEqual(web_beleg.belege_lesen(self.conn), {("77", "termin_1"): "aa", ("77", "termin_2"): ""})

    def test_bestaetigte_unterschiede(self):
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {})
        web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
        web_beleg.bestaetigt_merken(self.conn, "77", "termin_1", {"a": "1", "b": "2"})
        web_beleg.bestaetigt_merken(self.conn, "77", "termin_2", {"a": "3"})
        web_beleg.bestaetigt_merken(self.conn, "77", "termin_1", {"b": "4"})  # ersetzt, was zu diesem Termin bestätigt war
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {"termin_1": {"b": "4"}, "termin_2": {"a": "3"}})
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "78"), {})
        for summe in ("aa", "neu", "aa"):  # wieder als geholt eingetragen, auch wenn der Beleg schon da ist: Nur zu diesem Termin verfällt es
            web_beleg.bestaetigt_merken(self.conn, "77", "termin_1", {"b": "4"})
            web_beleg.beleg_eintragen(self.conn, "77", "termin_1", summe)
            self.assertFalse(self.conn.in_transaction)
            self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {"termin_2": {"a": "3"}})
        web_beleg.aus_kopie_merken(self.conn, [1])
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {})
        self.conn.rollback()  # nichts zurückgeholt: Dann bleibt es
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {"termin_2": {"a": "3"}})
        self.assertEqual(web_beleg.belege_der_datei(self.pfad), {("77", "termin_1"): "aa"})  # kein Beleg
        self.assertEqual(web_beleg.aus_kopie_lesen(self.conn), frozenset())
        for kaputt in ("'kein json'", "'[1, 2, 3]'", "CAST(x'ff' AS TEXT)", "'" + "[" * 100000 + "'"):
            with self.subTest(kaputt=kaputt[:30]):
                self.conn.execute(f"INSERT INTO geholt_belege VALUES ('bestaetigt', {kaputt}, 'x')")
                self.conn.commit()
                self.assertIsNone(web_beleg.bestaetigt_lesen(self.conn, "77"))
                self.assertEqual(self._gilt(), "aa")
                web_beleg.bestaetigt_merken(self.conn, "77", "termin_1", {"b": "4"})  # räumt es weg
                self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {"termin_1": {"b": "4"}, "termin_2": {"a": "3"}})


    def test_bewusst_abweichend(self):
        """Geholt, aber die Datei behält einen eigenen Wert: Der Beleg gilt, der Unterschied steht dabei."""
        t = "termin_1"
        a, b = (1, "punkte:Trümmerfeld", (30, 20)), (2, "abbruch", (True, None, None))
        for nummer in (1, 2):
            self.conn.execute("INSERT INTO teilnehmer (id, nachname, vorname, rufname_hund, art, stufe) VALUES (?, ?, 'Ina', 'Rex', 'DK', 1)", (nummer, f"Muster{nummer}"))
        self.conn.commit()
        web_beleg.bestaetigt_merken(self.conn, "77", t, {"a": "1", "b": "2"})
        web_beleg.beleg_eintragen(self.conn, "77", t, "aa", [a, b], ["a"])
        self.assertEqual((self._gilt(), web_beleg.abweichungen_lesen(self.conn)), ("aa", {("77", t): [a, b]}))
        self.assertEqual(web_beleg.bestaetigt_lesen(self.conn, "77"), {t: {"a": "1"}})  # nur, was noch verschieden ist
        web_beleg.beleg_eintragen(self.conn, "77", t, "aa", [a])
        self.assertEqual(web_beleg.abweichungen_lesen(self.conn), {("77", t): [a]})
        web_beleg.beleg_eintragen(self.conn, "77", t, "aa")  # derselbe Stand, jetzt ohne Unterschied
        self.assertEqual((self._gilt(), web_beleg.abweichungen_lesen(self.conn)), ("aa", {}))

    def test_abweichender_ist_geloescht(self):
        """Der Wert steht nur noch im Web, denn in der Datei war er geleert: Ohne den Teilnehmer gilt nichts mehr als geholt."""
        t = "termin_1"
        from db import delete_teilnehmer
        self.conn.execute("INSERT INTO teilnehmer (id, nachname, vorname, rufname_hund, art, stufe) VALUES (1, 'Muster', 'Ina', 'Rex', 'DK', 1)")
        self.conn.commit()
        for ueber_programm in (True, False):
            with self.subTest(ueber_programm=ueber_programm):
                self.conn.execute("INSERT OR IGNORE INTO teilnehmer (id, nachname, vorname, rufname_hund, art, stufe) VALUES (1, 'Muster', 'Ina', 'Rex', 'DK', 1)")
                self.conn.commit()
                web_beleg.beleg_eintragen(self.conn, "77", t, "aa", [(1, "punkte:Trümmerfeld", (30, 20))])
                self.assertEqual(self._gilt(), "aa")
                if ueber_programm:
                    delete_teilnehmer(self.conn, 1)
                    self.conn.execute("INSERT INTO teilnehmer (id, nachname, vorname, rufname_hund, art, stufe) VALUES (1, 'Neu', 'Ina', 'Rex', 'DK', 1)")
                else:
                    self.conn.execute("DELETE FROM teilnehmer WHERE id = 1")
                self.conn.commit()
                self.assertFalse(self._gilt())

    def test_beschaedigte_abweichung_belegt_nichts(self):
        for schluessel, summe in (("x", "[1, 2]"), ('["77", "termin_1", "1 punkte:Unbekannt"]', "[1, 2]"), ('["77", "termin_1", "1 dq"]', "[1]"),
                                  ('["77", "termin_1", "x dq"]', "[1, 2]"), ('["77", "termin_1", "1 dq"]', "{}"), ('["77", "termin_1", "1 dq"]', "kein json"),
                                  ('["77", "termin_1", "1 dq"]', "[1, [2]]"), ('["77", "termin_1", "1 dq"]', "[" * 100000)):
            with self.subTest(schluessel=schluessel, summe=summe[:20]):
                web_beleg.beleg_eintragen(self.conn, "77", "termin_1", "aa")
                self.conn.execute("INSERT INTO geholt_belege VALUES ('abweichend', ?, ?)", (schluessel, summe))
                self.conn.commit()
                self.assertFalse(self._gilt())
                self.assertIsNone(web_beleg.abweichungen_lesen(self.conn))
                self.conn.execute("DELETE FROM geholt_belege")
                self.conn.commit()


class TestAlteContainer(MitAttrappe):
    def gruppen(self):
        return verwaltung(self.a).alte_gruppen()

    def test_erkennen(self):
        self.a.compose_projekt("shs-alt")
        self.eingerichtet()
        gruppe, = self.gruppen()
        self.assertEqual([n for _r, _i, n in gruppe.container], ["shs-alt_db_1", "shs-alt_web_1", "shs-alt_proxy_1"])
        self.assertEqual((gruppe.volumes, gruppe.netze, gruppe.erstellt), (("shs-alt_shs_postgres_daten",), ("shs-alt_default",), "2026-11-21"))

    def test_im_zweifel_nicht_anbieten(self):
        for anders in ({"web": "docker.io/fremd/shs-web:1"}, {"web": "ghcr.io/mbruver-source/shs-web-extra:1"},
                       {"db": "docker.io/library/mysql:8"}, {"zusatz": (("extra", "docker.io/library/redis:7"),)}):
            with self.subTest(anders):
                self.a = PodmanAttrappe()
                self.a.compose_projekt("p", **anders)
                self.assertEqual(self.gruppen(), [])
        self.a = PodmanAttrappe()
        self.a.anlegen("shs_web_1", "ghcr.io/mbruver-source/shs-web:1.0.60", {})  # ohne Compose-Labels
        self.assertEqual(self.gruppen(), [])

    def test_geteiltes_wird_nicht_angeboten(self):
        self.a.compose_projekt("shs-alt")
        self.a.anlegen("fremd", "docker.io/library/redis:7", {}, ["shs-alt_shs_postgres_daten"], ["shs-alt_default"])
        gruppe, = self.gruppen()
        self.assertEqual((gruppe.volumes, gruppe.netze), ((), ()))
        self.a = PodmanAttrappe()
        self.a.compose_projekt("shs-alt")
        self.a.volumes["shs-alt_shs_postgres_daten"]["Labels"] = {}
        self.assertEqual(self.gruppen()[0].volumes, ())

    def test_starten_stoppen_loeschen(self):
        self.a.compose_projekt("shs-alt")
        self.a.compose_projekt("shs-zwei", laeuft=True)
        v = verwaltung(self.a)
        gruppe = self.gruppen()[0]
        v.alte_starten(gruppe)
        self.assertTrue(v.alte_laeuft(gruppe))
        v.alte_stoppen(gruppe)
        self.assertFalse(v.alte_laeuft(gruppe))
        v.alte_loeschen(gruppe, mit_daten=False)
        self.assertFalse(self.a.zaehlen("volume", "rm"))
        self.assertIn("shs-alt_shs_postgres_daten", self.a.volumes)
        rest, zwei = self.gruppen()  # die Daten bleiben sichtbar und lassen sich später löschen
        self.assertEqual((rest.projekt, rest.container, rest.volumes), ("shs-alt", (), ("shs-alt_shs_postgres_daten",)))
        self.assertFalse(v.alte_laeuft(rest))
        self.assertIsNone(v.ergebnis_stand(rest))
        v.alte_loeschen(rest, True, v.gesehen(rest))
        v.alte_loeschen(zwei, mit_daten=True)
        self.assertEqual((self.a.container, self.a.volumes, self.a.netze), ({}, {}, {}))

    def test_daten_bleiben_sichtbar_wenn_das_loeschen_scheitert(self):
        self.a.compose_projekt("shs-alt")
        volume = self.a._volume
        self.a._volume = lambda a, e: self.a._fehler("kaputt") if a[0] == "rm" else volume(a, e)
        with self.assertRaises(cp.ContainerFehler):
            verwaltung(self.a).alte_loeschen(self.gruppen()[0], True)
        self.a._volume = volume
        rest, = self.gruppen()
        self.assertEqual((rest.container, rest.volumes, rest.netze), ((), ("shs-alt_shs_postgres_daten",), ("shs-alt_default",)))
        verwaltung(self.a).alte_loeschen(rest, True)
        self.assertEqual((self.a.volumes, self.a.netze, self.gruppen()), ({}, {}, []))

    def test_fremde_datentraeger_erscheinen_nicht(self):
        marke = {"io.podman.compose.project": "x"}
        for name, labels in (("x_shs_postgres_daten", {}), ("y_shs_postgres_daten", marke), ("x_daten", marke), ("_shs_postgres_daten", marke)):
            self.a.volumes[name] = {"Name": name, "Labels": labels}
        self.a.volumes["z_shs_postgres_daten"] = {"Name": "z_shs_postgres_daten", "Labels": {"io.podman.compose.project": "z"}}
        self.a.anlegen("fremd", "docker.io/library/redis:7", {}, ["z_shs_postgres_daten"])
        self.assertEqual(self.gruppen(), [])

    def test_vor_dem_loeschen_neu_gelesen(self):
        self.a.compose_projekt("shs-alt", laeuft=True)
        v, gruppe = verwaltung(self.a), self.gruppen()[0]
        self.a.exec_antwort["psql"] = lambda _e: psql_vollstaendig(self.text)
        self.text = "77\n"
        gesehen = v.gesehen(gruppe)
        self.text = '77\n{"schema": "termin_1", "verein": "A", "ort": null, "datum": null, "summe": "bb", "web": 1}\n'
        with self.assertRaises(cw.Geaendert):
            v.alte_loeschen(gruppe, True, gesehen)
        self.assertTrue(all(c["State"]["Running"] for c in self.a.container.values()))
        self.assertEqual((len(self.a.container), len(self.a.volumes)), (3, 1))
        v.alte_loeschen(gruppe, True, v.gesehen(gruppe))
        self.assertEqual((self.a.container, self.a.volumes), ({}, {}))

    def test_label_unmittelbar_vor_dem_loeschen(self):
        self.a.compose_projekt("shs-alt")
        v, gruppe = verwaltung(self.a), self.gruppen()[0]
        with mock.patch.object(v, "_bestaetigen"):
            self.a.volumes["shs-alt_shs_postgres_daten"]["Labels"] = self.a.netze["shs-alt_default"]["labels"] = {}
            for c in self.a.container.values():
                c["Config"]["Labels"] = {}
            v.alte_loeschen(gruppe, True)
        self.assertEqual((len(self.a.container), len(self.a.volumes)), (3, 1))

    def test_sperre_gilt_auch_hier(self):
        self.a.compose_projekt("shs-alt")
        v, gruppe = verwaltung(self.a), self.gruppen()[0]
        with cw.sperre(v.rahmen):
            for handlung in (lambda: v.alte_starten(gruppe), lambda: v.alte_stoppen(gruppe), lambda: v.alte_loeschen(gruppe, True)):
                with self.assertRaises(cp.ContainerFehler) as fehler:
                    handlung()
                self.assertIn("anderes Programmfenster", fehler.exception.meldung)
        v.alte_starten(gruppe)  # danach wieder frei

    def test_mit_zertifikat_finden(self):
        self.a.compose_projekt("shs-alt", laeuft=True, port=5443)
        self.a.compose_projekt("shs-ohne", laeuft=True)
        v = verwaltung(self.a)
        self.assertEqual(self.gruppen()[0].port, 5443)
        self.assertEqual(v.alte_mit_zertifikat(FINGERABDRUCK).projekt, "shs-alt")
        self.assertIsNone(v.alte_mit_zertifikat("ab" * 32))
        self.assertIsNone(v.alte_mit_zertifikat(""))
        v.alte_stoppen(self.gruppen()[0])
        self.assertIsNone(v.alte_mit_zertifikat(FINGERABDRUCK))

    def test_mit_zertifikat_nur_bei_laufendem_eingang_und_eindeutig(self):
        """Zwei alte Projekte am selben Port: Es zählt das, dessen Eingang läuft, nicht das erste."""
        self.a.compose_projekt("a", port=5443)
        self.a.compose_projekt("b", port=5443, laeuft=True)
        v = verwaltung(self.a)
        self.a._finden("a_db_1")["State"]["Running"] = self.a._finden("a_web_1")["State"]["Running"] = True
        self.assertEqual(v.alte_mit_zertifikat(FINGERABDRUCK).projekt, "b")
        self.a._finden("a_proxy_1")["State"]["Running"] = True  # das Zertifikat allein sagt dann nicht, wer antwortet
        self.assertIsNone(v.alte_mit_zertifikat(FINGERABDRUCK))

    def test_ohne_eingebaute_pruefung(self):
        self.a.compose_projekt("shs-alt", web="ghcr.io/mbruver-source/shs-web:1.0.1")
        for c in self.a.container.values():
            del c["Config"]["Healthcheck"]
        self.a.ungesund.add("ghcr.io/mbruver-source/shs-web:1.0.1")
        v = verwaltung(self.a)
        v.alte_starten(self.gruppen()[0])
        self.assertTrue(v.alte_laeuft(self.gruppen()[0]))

    def test_version_aus_dem_image(self):
        self.a.compose_projekt("a", web="ghcr.io/mbruver-source/shs-web:1.0.60")
        self.a.compose_projekt("b", web="ghcr.io/mbruver-source/shs-web:latest")
        self.assertEqual([g.version for g in self.gruppen()], ["1.0.60", ""])

    def test_halb_geloescht_bleibt_sichtbar(self):
        for rest in (1, 2, 3):  # so viele Container bleiben beim ersten Versuch übrig (Datenbank, Web, Proxy)
            with self.subTest(rest):
                self.a = PodmanAttrappe()
                self.a.compose_projekt("shs-alt")
                self.a.stoerung[("rm", str(rest).rjust(64, "0"))] = ZEITUEBERSCHREITUNG
                with self.assertRaises(cp.ContainerFehler):
                    verwaltung(self.a).alte_loeschen(self.gruppen()[0], True)
                self.assertEqual(len(self.a.container), rest)
                self.a.stoerung.clear()
                verwaltung(self.a).alte_loeschen(self.gruppen()[0], True)
                self.assertEqual((self.a.container, self.a.volumes, self.a.netze), ({}, {}, {}))

    def test_nur_eine_fremde_datenbank_erscheint_nicht(self):
        self.a.anlegen("anderes_db_1", "docker.io/library/postgres:16",
                       {"io.podman.compose.project": "anderes", "io.podman.compose.service": "db"}, ["anderes_daten"])
        self.assertEqual(self.gruppen(), [])

    def test_inzwischen_geaendert(self):
        self.a.compose_projekt("shs-alt")
        gruppe, = self.gruppen()
        self.a.anlegen("shs-alt_extra_1", "docker.io/library/redis:7", {"io.podman.compose.project": "shs-alt",
                                                                       "io.podman.compose.service": "extra"})
        v = verwaltung(self.a)
        for handlung in (lambda: v.alte_loeschen(gruppe, True), lambda: v.alte_stoppen(gruppe), lambda: v.alte_starten(gruppe)):
            with self.assertRaises(cp.ContainerFehler):
                handlung()
        self.assertEqual(len(self.a.container), 4)


class Absturz(BaseException):
    """Das Programm endet mittendrin."""


class _MitDaten(PodmanAttrappe):
    """Datenträger mit Inhalt; jeder Start eines Proxys bringt eine Eintragung. Ab dem `n`-ten Aufruf stört `modus`."""

    def __init__(self):
        super().__init__()
        self.inhalt: dict[str, tuple] = {}
        self.eintraege: tuple = ()
        self.modus, self.n, self.zahl, self.getroffen = "", 0, 0, False
        self.spaeter, self.verzoegerung = [], 0  # Aufrufe, die nach der Zeitüberschreitung doch noch ausgeführt werden

    def nachholen(self, alles=True):
        for wann, args in list(self.spaeter):
            if alles or self.zahl >= wann:
                self.spaeter.remove((wann, args))
                try:
                    super().__call__(args)
                except AssertionError:
                    pass  # z. B. inzwischen schon angelegt

    def kopiert(self, von, nach):
        assert not any(c["State"]["Running"] and von in [m["Name"] for m in c["Mounts"]] for c in self.container.values())
        self.inhalt[nach] = self.inhalt.get(von, ())

    def _start(self, a, e):
        lief = (self._finden(a[0]) or {}).get("State", {}).get("Running")
        antwort, name = super()._start(a, e), (self._finden(a[0]) or {}).get("Name", "")
        if name.endswith("-proxy") and antwort is None and not lief:
            daten = name.removesuffix("proxy") + "daten"
            self.eintraege += (len(self.eintraege),)
            self.inhalt[daten] = self.inhalt.get(daten, ()) + self.eintraege[-1:]
        return antwort

    def __call__(self, args, **k):
        if not self.modus:
            return super().__call__(args, **k)
        self.zahl += 1
        self.nachholen(alles=False)
        weiter = self.modus in ("absturz_vor", "absturz_nach", "tot")  # danach geht gar nichts mehr
        if self.zahl < self.n or self.zahl > self.n and not weiter:
            return super().__call__(args, **k)
        self.getroffen = True
        if self.modus == "spaet":
            self.spaeter.append((self.zahl + self.verzoegerung, args))
        if self.modus == "fehler":
            return cp.Rueckgabe(125, b"", "Error: kaputt")
        if self.modus.endswith("_nach") and self.zahl == self.n:
            super().__call__(args, **k)
        raise Absturz() if self.modus.startswith("absturz") else ZEITUEBERSCHREITUNG


class TestZweiStaende(MitAttrappe):
    """Der alte Stand lief nach der Kopie noch einmal: In beiden kann etwas eingetragen sein."""

    def setUp(self):
        super().setUp()
        self.a = _MitDaten()
        self.eingerichtet("1.0.66")
        self.v = verwaltung(self.a)
        with mock.patch.object(cw.Verwaltung, "_reste_entfernen", lambda _s: None):
            self.v.aktualisieren()
        self.assertEqual((len(self.v.stand().weitere), self.v.stand().konflikt), (1, []))  # noch ist er nur ein Rest
        self.v.stoppen()
        for rolle in cw.ROLLEN:
            self.a(["p", "start", f"shs-programm-g1-{rolle}"])
        self.assertEqual(self.a.inhalt, {"shs-programm-g1-daten": (0, 2), "shs-programm-g2-daten": (0, 1)})
        self.a.exec_antwort["psql"] = lambda _e: psql_vollstaendig(
            '77\n{"schema": "termin_1", "verein": "HSV Muster", "ort": null, "datum": "2026-11-14", "summe": "aa", "web": 3, "ergebnisse": 2}\n')

    def test_nichts_geschieht_von_selbst(self):
        self.a.admins = {"chef": "alt-alt-alt"}
        for handlung in (self.v.starten, self.v.aktualisieren, lambda: self.v.entfernen(True), lambda: self.v.entfernen(False),
                         lambda: self.v.admin_passwort_setzen("chef", "neu-neu-neu")):
            with self.assertRaises(cw.ZweiStaende):
                handlung()
        self.assertEqual((len(self.a.volumes), len(self.a.container), self.a.admins["chef"]), (2, 6, "alt-alt-alt"))
        self.v.stoppen()  # das geht immer
        self.assertFalse(self.v.stand().irgendetwas_laeuft)

    def test_lesen(self):
        angaben, _gesehen = self.v.staende_lesen()
        self.assertEqual([(x.nummer, x.version, x.laeuft, x.neuer_als_programm, x.ergebnisse[1][0].ergebnisse) for x in angaben],
                         [(1, "1.0.66", True, False, 2), (2, "1.0.67", False, False, 2)])
        self.assertTrue(all(x.geoeffnet.startswith("2026-12-25T10:") for x in angaben))
        with mock.patch.object(cw.Verwaltung, "_eintragungen_lesen", return_value={"termin_1": []}):
            self.assertEqual([x.eintragungen for x in self.v.staende_lesen()[0]], [{"termin_1": []}] * 2)
        with mock.patch.object(cw.Verwaltung, "_eintragungen_lesen", side_effect=ValueError):  # dann fehlen nur sie
            self.assertEqual([(x.ergebnisse is None, x.eintragungen) for x in self.v.staende_lesen()[0]], [(False, None)] * 2)
        with mock.patch.object(cw.Verwaltung, "_eintragungen_lesen", side_effect=cp.Abgebrochen()), self.assertRaises(cp.Abgebrochen):
            self.v.staende_lesen()
        self.assertEqual([c["Name"] for c in self.a.container.values() if c["State"]["Running"]],
                         [f"shs-programm-g1-{r}" for r in cw.ROLLEN])
        self.a.stoerung[("start", "")] = ZEITUEBERSCHREITUNG
        self.assertEqual([x.ergebnisse is None for x in self.v.staende_lesen()[0]], [False, True])
        self.assertEqual(self.a.eintraege, (0, 1, 2))  # zum Lesen geht kein Eingang auf

    def test_mit_dem_geltenden_weiterarbeiten(self):
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        stand = self.v.stand()
        self.assertEqual((stand.zustand, stand.generation.nummer, stand.konflikt, [g.nummer for g in stand.daneben]), ("laeuft", 2, [], [1]))
        self.assertEqual(self.a.inhalt["shs-programm-g1-daten"], (0, 2))
        self.v.stand_loeschen(1, self.v.staende_lesen()[1])
        self.assertEqual((self.v.stand().konflikt, self.v.starten(), list(self.a.volumes)), ([], FINGERABDRUCK, ["shs-programm-g2-daten"]))

    def test_mit_dem_anderen_weiterarbeiten(self):
        """Er wird zur neuen Generation; der bisher geltende bleibt vollständig liegen und lässt sich später ebenso nehmen."""
        self.v.stand_nehmen(1, self.v.staende_lesen()[1])
        stand = self.v.stand()
        self.assertEqual((stand.zustand, stand.aktuell, stand.generation.nummer, stand.konflikt, [g.nummer for g in stand.daneben]),
                         ("laeuft", True, 3, [], [2]))
        self.assertEqual(self.a.inhalt["shs-programm-g2-daten"], (0, 1))
        self.assertEqual(self.a.inhalt["shs-programm-g3-daten"][:2], (0, 2))
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        self.assertEqual([g.nummer for g in [self.v.stand().generation, *self.v.stand().daneben]], [4, 3])
        self.assertEqual(self.a.inhalt["shs-programm-g4-daten"][:2], (0, 1))
        self.assertEqual(len(self.a.volumes), 2)

    def test_die_wahl_gilt_bis_sich_etwas_aendert(self):
        """Nach der Wahl ist alles wie mit einem Stand; der andere wird nie von selbst gelöscht."""
        self.a.admins = {"chef": "alt-alt-alt"}
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        for _ in range(2):  # Stoppen, Starten, Ansehen und das Administrator-Passwort ändern nichts an der Wahl
            self.v.stoppen()
            self.v.starten()
            self.assertEqual(len(self.v.staende_lesen()[0]), 2)
            self.v.admin_passwort_setzen("chef", "neu-neu-neu")
            self.assertEqual(([g.nummer for g in self.v.stand().daneben], self.v.stand().konflikt), ([1], []))
        for mit_daten in (True, False):
            with self.assertRaises(cw.ZweiStaende):
                self.v.entfernen(mit_daten)
        spaeter = verwaltung(self.a, "1.0.68")  # das nächste Update nimmt den gewählten, ohne neue Frage
        spaeter.aktualisieren()
        self.assertEqual((spaeter.stand().generation.nummer, [g.nummer for g in spaeter.stand().daneben]), (3, [1]))
        self.assertEqual(self.a.inhalt["shs-programm-g1-daten"], (0, 2))
        spaeter.stoppen()
        self.a(["p", "start", "shs-programm-g1-db"])  # von Hand
        self.assertEqual([g.nummer for g in spaeter.stand().konflikt], [1])
        with self.assertRaises(cw.ZweiStaende):
            spaeter.starten()

    def test_die_wahl_nicht_gemerkt(self):
        gesehen = self.v.staende_lesen()[1]
        with mock.patch.object(self.v, "_wahl_labels", side_effect=cp.ContainerFehler("kaputt")):
            self.v._wahl_merken()  # wirft nicht
        with mock.patch.object(self.v, "_wahl_merken"):
            self.v.stand_nehmen(2, gesehen)
        self.assertEqual([g.nummer for g in self.v.stand().konflikt], [1])

    def test_gescheitertes_update_laesst_die_wahl(self):
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        spaeter = verwaltung(self.a, "1.0.68")
        self.a.faellt_um.add(spaeter.rahmen.web_image)
        with self.assertRaises(cp.ContainerFehler) as fehler:
            spaeter.aktualisieren()
        self.assertIn("läuft weiter", fehler.exception.meldung)
        self.assertEqual((spaeter.stand().generation.nummer, [g.nummer for g in spaeter.stand().daneben]), (2, [1]))

    def aufraeumen(self):
        """Wie „podman container prune“ von Hand: Alle gestoppten Container sind weg."""
        for cid in [i for i, c in self.a.container.items() if not c["State"]["Running"]]:
            del self.a.container[cid]

    def test_gestoppte_container_von_hand_aufgeraeumt(self):
        """Der geöffnete neuere Stand bleibt auch ohne Container erkennbar; ohne Beleg wird nichts gelöscht."""
        def nichts_verloren():
            v = verwaltung(self.a)
            for schritt in (v.starten, v.aktualisieren, v.starten):
                try:
                    schritt()
                except cp.ContainerFehler:
                    pass
            self.assertEqual({e for daten in self.a.inhalt.values() for e in daten}, set(self.a.eintraege))

        self.v.stoppen()
        self.aufraeumen()
        self.assertEqual((self.v.stand().generation.nummer, [g.nummer for g in self.v.stand().konflikt]), (2, [1]))
        nichts_verloren()
        self.setUp()
        self.v.stoppen()
        for rolle in ("proxy", "web"):
            self.a(["p", "rm", f"shs-programm-g2-{rolle}"])
        self.assertEqual([g.nummer for g in self.v.stand().konflikt], [1])
        nichts_verloren()
        for nummer in (1, 2):  # nach der Entscheidung ebenso
            self.setUp()
            self.v.stand_nehmen(nummer, self.v.staende_lesen()[1])
            self.v.stoppen()
            self.aufraeumen()
            nichts_verloren()

    def test_von_hand_geoeffnet_nach_einem_absturz(self):
        """Das Programm endet irgendwo beim Aktualisieren. Jemand startet den neuen Stand von Hand, ein Richter trägt ein, dann wird in Podman
        aufgeräumt: Das Eingetragene bleibt, egal ob das Programm dazwischen nachgesehen hat."""
        geoeffnet = 0
        for nachsehen in (False, True):
            for n in range(1, 400):
                a = self.a = _MitDaten()
                self.eingerichtet("1.0.66")
                a.modus, a.n, a.zahl = "absturz_nach", n, 0
                try:
                    verwaltung(a).aktualisieren()
                    break
                except Absturz:
                    pass
                a.modus = ""
                if not a._finden("shs-programm-g2-proxy"):
                    continue
                geoeffnet += 1
                for rolle in cw.ROLLEN:
                    a(["p", "start", f"shs-programm-g2-{rolle}"])
                if nachsehen:
                    verwaltung(a).stand()
                verwaltung(a).stoppen()
                self.aufraeumen()
                try:
                    verwaltung(a).starten()
                except cw.ZweiStaende:
                    pass
                self.assertEqual(set(a.eintraege), set().union(*(a.inhalt[v] for v in a.volumes if v in a.inhalt)), n)
        self.assertGreater(geoeffnet, 4)

    def test_anderer_stand_waehrend_des_ladens_beschrieben(self):
        """Der liegende Stand wird während des nächsten Updates gestartet: Das war nicht mitentschieden, also abbrechen und neu fragen."""
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        neu, laden, war = verwaltung(self.a, "1.0.68"), cw.Verwaltung.images_laden, []

        def images_laden(selbst, *args):
            laden(selbst, *args)
            if not war:
                war.append(1)
                for rolle in cw.ROLLEN:
                    self.a(["p", "stop", f"shs-programm-g2-{rolle}"])
                for tun in ("start", "stop"):
                    for rolle in cw.ROLLEN:
                        self.a(["p", tun, f"shs-programm-g1-{rolle}"])

        with mock.patch.object(cw.Verwaltung, "images_laden", images_laden), self.assertRaises(cp.ContainerFehler) as fehler:
            neu.aktualisieren()
        self.assertIn("inzwischen geändert", fehler.exception.meldung)
        self.assertEqual([g.nummer for g in neu.stand().konflikt], [1])

    def test_nach_dem_update_gilt_die_wahl_nur_fuer_die_bekannten_staende(self):
        """Das Aktualisieren merkt die Wahl mit den Ständen, die beim Entscheiden da waren, nicht mit allem, was inzwischen liegt."""
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        gemerkt, echt = [], cw.Verwaltung._wahl_merken

        def merken(selbst, entschieden=None):
            gemerkt.append(entschieden and sorted(g.nummer for g in entschieden))
            echt(selbst, entschieden)

        neu = verwaltung(self.a, "1.0.68")
        with mock.patch.object(cw.Verwaltung, "_wahl_merken", merken):
            neu.aktualisieren()
        self.assertEqual(gemerkt, [[1, 2]])
        self.assertEqual((neu.stand().konflikt, [g.nummer for g in neu.stand().daneben]), ([], [1]))

    def test_wahl_gilt_nicht_fuer_einen_spaeter_geaenderten_stand(self):
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        entschieden = self.v._generationen()
        for tun in ("start", "stop"):
            self.a(["p", tun, "shs-programm-g1-db"])
        self.v._wahl_merken(entschieden)
        self.assertEqual([g.nummer for g in self.v.stand().konflikt], [1])
        self.v._wahl_merken(self.v._generationen())
        self.assertEqual([g.nummer for g in self.v.stand().daneben], [1])

    def test_stoppen_liest_zuletzt(self):
        """Gelesen wird erst, wenn der Eingang zu ist; sonst käme nach dem Lesen noch etwas dazu."""
        self.v.stand_nehmen(2, self.v.staende_lesen()[1])
        laeuft = []

        def lesen(selbst, _gruppe=None):
            laeuft.append(sorted(c["Name"].rsplit("-", 1)[1] for c in self.a.container.values() if c["State"]["Running"]))
            return "77", []

        with mock.patch.object(cw.Verwaltung, "ergebnis_stand", lesen):
            ergebnis, herkunft = self.v.stoppen_und_lesen()
        self.assertEqual((laeuft, ergebnis), ([["db"]], ("77", [])))
        self.assertEqual((herkunft, self.v.stand().zustand), (self.v.stand().generation.herkunft, "gestoppt"))
        self.v.starten()
        self.assertNotEqual(self.v.stand().generation.herkunft, herkunft)
        with mock.patch.object(cw.Verwaltung, "ergebnis_stand", side_effect=cp.ContainerFehler("nicht lesbar")):
            self.assertEqual(self.v.stoppen_und_lesen(), (None, ""))
        self.assertEqual(self.v.stand().zustand, "gestoppt")

    def test_ohne_beleg_bleibt_der_neuere_stand(self):
        """Ein Stand ohne Merkmal (ältere Programmversion) oder mit dem eines anderen Datenträgers."""
        for kennung in ("", "andere"):
            with self.subTest(kennung):
                self.setUp()
                self.v.stoppen()
                self.aufraeumen()
                if kennung:
                    self.v._beleg_schreiben(2, "ungeoeffnet", kennung)
                    self.a.secrets["shs-programm-g2-herkunft"]["Spec"]["Labels"]["beleg"] = kennung
                else:
                    self.a.volumes["shs-programm-g2-daten"]["Labels"].pop("beleg")
                self.assertEqual((self.v.stand().generation.nummer, [g.nummer for g in self.v.stand().konflikt]), (2, [1]))

    def test_eine_ungeoeffnete_kopie_belegt_nichts(self):
        """g2 enthält alles aus g1, war aber nie offen und verschwindet selbst: Dann darf g1 nicht weg."""
        for n in range(1, 400):
            a = self.a = _MitDaten()
            self.eingerichtet("1.0.66")
            a.modus, a.n = "absturz_nach", n
            with self.assertRaises(Absturz):
                verwaltung(a).aktualisieren()
            a.modus = ""
            if "shs-programm-g2-herkunft" in a.secrets:
                break
        v = verwaltung(a)
        g1, g2 = v._generationen()
        self.assertEqual((g2.nie_offen, g2.quelle), (True, g1.herkunft))
        self.assertIs(v._darf_weg(g1, [g1, g2]), False)
        self.assertEqual((v.stand().generation.nummer, v.stand().konflikt), (1, []))
        verwaltung(a, "1.0.66").starten()
        self.assertEqual(list(a.volumes), ["shs-programm-g1-daten"])

    def test_nur_lesen_ohne_hilfscontainer(self):
        self.a = _MitDaten()
        self.eingerichtet("1.0.66")
        v = verwaltung(self.a)
        with mock.patch.object(cw.Verwaltung, "_reste_entfernen", lambda _s: None):
            v.aktualisieren()
        for cid in [i for i, c in self.a.container.items() if "-g1-" in c["Name"]]:
            del self.a.container[cid]
        self.a.aufrufe.clear()
        stand = v.stand(nur_lesen=True)
        self.assertEqual((len(stand.weitere), stand.behalten), (1, []))  # ungeklärt bleibt still
        self.assertEqual({x[0] for x in self.a.aufrufe} - {"ps", "volume", "container", "secret"}, set())
        v.stoppen()
        self.a.volumes["shs-programm-g1-daten"]["Labels"].pop("beleg", None)
        self.a.secrets.pop("shs-programm-g2-herkunft")
        self.assertEqual([g.nummer for g in v.stand(nur_lesen=True).konflikt], [1])

    def test_lesen_sagt_wenn_die_datenbank_weiterlaeuft(self):
        """Prüfung 16, X4, bei zwei Ständen."""
        stopp = self.a._stop
        self.a._stop = lambda a, e: self.a._fehler("geht nicht") if "-g2-db" in self.a._finden(a[-1])["Name"] else stopp(a, e)
        self.assertEqual([(x.datenbank_laeuft, x.ergebnisse is None) for x in self.v.staende_lesen()[0]], [(False, False), (True, True)])
        self.a(["p", "stop", "shs-programm-g2-db"])
        self.a._stop = stopp
        self.v._stoppen([self.a._finden("shs-programm-g2-db")["Id"]])
        self.assertEqual([(x.datenbank_laeuft, x.ergebnisse is None) for x in self.v.staende_lesen()[0]], [(False, False)] * 2)

    def test_lesen_gilt_nicht_mehr_wenn_der_stand_danach_lief(self):
        """Prüfung 16, X2, bei zwei Ständen: Der erste ist gelesen, danach startet und stoppt ihn jemand."""
        self.v.stoppen()
        lesen = cw.Verwaltung._lesen_und_stoppen

        def dazwischen(s, g, *a):
            if g.nummer == 2:
                for was in ("start", "stop"):
                    self.a(["p", was, "shs-programm-g1-db"])
            return lesen(s, g, *a)

        with mock.patch.object(cw.Verwaltung, "_lesen_und_stoppen", dazwischen):
            self.assertEqual([x.ergebnisse is None for x in self.v.staende_lesen()[0]], [True, False])

    def test_scheitert_das_nehmen_bleiben_beide(self):
        self.a.faellt_um.add(self.v.rahmen.web_image)
        with self.assertRaises(cp.ContainerFehler):
            self.v.stand_nehmen(1, self.v.staende_lesen()[1])
        self.assertEqual(sorted(self.a.volumes), ["shs-programm-g1-daten", "shs-programm-g2-daten"])
        self.assertEqual([g.nummer for g in self.v.stand().konflikt], [1])
        self.assertTrue(self.a._finden("shs-programm-g1-proxy")["State"]["Running"])  # lief vorher und läuft wieder

    def test_loeschen_nur_was_die_rueckfrage_gezeigt_hat(self):
        gesehen = self.v.staende_lesen()[1]
        with self.assertRaises(cp.ContainerFehler) as fehler:
            self.v.stand_loeschen(1, gesehen)
        self.assertIn("läuft gerade", fehler.exception.meldung)
        self.v.stoppen()
        for rolle in cw.ROLLEN:
            self.a(["p", "start", f"shs-programm-g2-{rolle}"])
        for handlung in (self.v.stand_loeschen, self.v.stand_nehmen):
            with self.assertRaises(cw.Geaendert):
                handlung(1, gesehen)
        self.v.stand_loeschen(1, self.v.staende_lesen()[1])
        self.assertEqual(list(self.a.volumes), ["shs-programm-g2-daten"])

    def test_ohne_container_entscheidet_der_inhalt(self):
        """Podman kennt den letzten Start der Datenbank nicht mehr; dann zeigt der Datenträger selbst, ob er noch einmal lief."""
        def container_weg():
            for cid in [i for i, c in self.a.container.items() if "-g1-" in c["Name"]]:
                del self.a.container[cid]

        container_weg()
        self.assertEqual([g.nummer for g in self.v.stand().konflikt], [1])
        self.assertIsNone(self.v.staende_lesen()[0][0].ergebnisse)
        self.a = _MitDaten()
        self.eingerichtet("1.0.66")
        v = verwaltung(self.a)
        with mock.patch.object(cw.Verwaltung, "_reste_entfernen", lambda _s: None):
            v.aktualisieren()
        container_weg()
        self.assertEqual((len(v.stand().weitere), v.stand().konflikt), (1, []))
        v.starten()
        self.assertEqual(list(self.a.volumes), ["shs-programm-g2-daten"])

    def test_andere_zeitzone_aendert_die_herkunft_nicht(self):
        g = [cw.Generation(1, {"db": {"State": {"StartedAt": t}}}).herkunft for t in (
            "2026-12-25T10:00:00.123456789+01:00", "2026-12-25T09:00:00.123456789Z", "2026-12-25T09:00:01Z")]
        self.assertEqual((g[0] == g[1], g[0] == g[2]), (True, False))


class TestUnterbrechung(MitAttrappe):
    """Jeder einzelne Podman-Aufruf scheitert einmal, hängt, wird noch ausgeführt oder ist der letzte vor einem Absturz."""

    def durchspielen(self, vorbereiten, tun, pruefen):
        for modus in ("fehler", "zeit_vor", "zeit_nach", "tot", "absturz_vor", "absturz_nach"):
            for n in range(1, 400):
                a = _MitDaten()
                vorbereiten(a)
                a.modus, a.n, fehler = modus, n, None
                try:
                    tun(a)
                except (cp.ContainerFehler, Absturz) as exc:
                    fehler = exc
                if not a.getroffen:
                    break
                a.modus, a.modus_war = "", modus
                with self.subTest(modus=modus, n=n):
                    pruefen(a, fehler)
            else:
                self.fail("kein Ende")

    def daten_da(self, a):
        """Der gültige Stand enthält jede Eintragung, die jemand machen konnte."""
        g = verwaltung(a).stand().generation
        if a.eintraege:
            self.assertEqual(a.inhalt[g.volume["Name"]], a.eintraege)

    def am_ende_aktuell(self, a):
        v = verwaltung(a)
        v.aktualisieren() if v.stand().generation and v.stand().generation.container and not v.stand().aktuell else v.starten()
        self.daten_da(a)
        self.assertEqual((v.stand().zustand, v.stand().version, len(a.container), len(a.volumes)), ("laeuft", "1.0.67", 3, 1))

    def test_einrichten(self):
        self.durchspielen(lambda a: None, lambda a: verwaltung(a).starten(), lambda a, _f: self.am_ende_aktuell(a))

    def test_aktualisieren(self):
        for lief in (True, False):
            def vorbereiten(a, lief=lief):
                verwaltung(a, "1.0.66").starten()
                if not lief:
                    verwaltung(a, "1.0.66").stoppen()

            def pruefen(a, fehler, lief=lief):
                self.daten_da(a)
                stand = verwaltung(a).stand()
                if isinstance(fehler, cp.ContainerFehler) and a.zahl > a.n and lief and a.modus_war != "tot":
                    self.assertEqual((stand.zustand, stand.version), ("laeuft", "1.0.66"), fehler.meldung)
                self.am_ende_aktuell(a)

            self.durchspielen(vorbereiten, lambda a: verwaltung(a).aktualisieren(), pruefen)

    def nichts_verloren(self, a):
        """Jede Eintragung steht im geltenden Stand, oder das Programm fragt und beide Stände sind noch da."""
        stand = verwaltung(a).stand()
        teile = [set(a.inhalt[g.volume["Name"]]) for g in [stand.generation, *stand.konflikt]]
        self.assertEqual(set().union(*teile), set(a.eintraege))
        if not stand.konflikt:
            self.assertEqual(teile[0], set(a.eintraege))

    def test_verspaetete_wirkung(self):
        """Podman meldet eine Zeitüberschreitung und führt den Befehl erst einige Schritte später aus."""
        for lief in (True, False):
            for verzoegerung in (1, 3, 8, 18):
                for n in range(1, 400):
                    a = _MitDaten()
                    verwaltung(a, "1.0.66").starten()
                    if not lief:
                        verwaltung(a, "1.0.66").stoppen()
                    a.modus, a.n, a.verzoegerung = "spaet", n, verzoegerung
                    try:
                        verwaltung(a).aktualisieren()
                    except cp.ContainerFehler:
                        pass
                    a.modus = ""
                    a.nachholen()
                    if not a.getroffen:
                        break
                    with self.subTest(lief=lief, verzoegerung=verzoegerung, n=n):
                        self.nichts_verloren(a)
                        self.am_ende_aktuell(a)

    def test_handeingriff_nach_absturz(self):
        """Nach einem Absturz startet jemand Container von Hand, erst die einen, dann die anderen."""
        def an(a, *generationen):
            for g in generationen:
                for rolle in cw.ROLLEN:
                    if a._finden(f"shs-programm-g{g}-{rolle}"):
                        a(["p", "start", f"shs-programm-g{g}-{rolle}"])

        def aus(a):
            for c in a.container.values():
                c["State"]["Running"] = False

        for fall in (lambda a: an(a, 1, 2), lambda a: an(a, 2, 1), lambda a: an(a, 2), lambda a: (an(a, 1), aus(a), an(a, 2))):
            gefragt = 0
            for n in range(1, 400):
                a = _MitDaten()
                verwaltung(a, "1.0.66").starten()
                a.modus, a.n = "absturz_nach", n
                try:
                    verwaltung(a).aktualisieren()
                    break
                except Absturz:
                    a.modus = ""
                with self.subTest(n=n):
                    fall(a)
                    self.nichts_verloren(a)
                    v = verwaltung(a)
                    try:
                        v.starten() if v.stand().aktuell else v.aktualisieren()
                    except cw.ZweiStaende:
                        gefragt += 1
                        self.assertEqual(len(a.volumes), 2)
                    self.nichts_verloren(a)
            self.assertLess(gefragt, 40)

    def test_entfernen(self):
        for mit_daten in (True, False):
            def tun(a, mit_daten=mit_daten):
                verwaltung(a).entfernen(mit_daten, verwaltung(a).gesehen())

            def pruefen(a, _fehler, mit_daten=mit_daten):
                if not mit_daten:
                    self.daten_da(a)
                elif verwaltung(a).stand().zustand == "nichts":
                    self.assertFalse(a.volumes or a.container)
                verwaltung(a).entfernen(mit_daten)
                self.assertEqual((a.container, bool(a.volumes)), ({}, not mit_daten))

            self.durchspielen(lambda a: verwaltung(a).starten(), tun, pruefen)

    def test_alte_loeschen(self):
        for mit_daten in (True, False):
            def tun(a, mit_daten=mit_daten):
                v = verwaltung(a)
                for gruppe in v.alte_gruppen():
                    v.alte_loeschen(gruppe, mit_daten, v.gesehen(gruppe))

            def pruefen(a, _fehler, mit_daten=mit_daten):
                if not mit_daten or not self.gruppen(a):
                    self.assertEqual(bool(a.volumes), not mit_daten)  # nie weg ohne Auftrag, nie unsichtbar übrig
                tun(a)
                self.assertEqual((a.container, bool(a.volumes)), ({}, not mit_daten))

            self.durchspielen(lambda a: a.compose_projekt("shs-alt", laeuft=True), tun, pruefen)

    @staticmethod
    def gruppen(a):
        return verwaltung(a).alte_gruppen()


def lage(zustand="laeuft", alte=(), admins=("admin",), richter=2, stand=True, version=VERSION, aktuell=True, konflikt=(), **fakten):
    """Gestellte Lage wie desktop_container.Lage, ohne Qt."""
    f = cv.Fakten(**{**dict(windows_build=26100, hypervisor=True, wsl="ok", podman_pfad="p", podman_version=(5, 8, 1), winget="w",
                            maschinen=[{"name": "p", "laeuft": True}], platz=10 ** 12, ram=16 * 1024 ** 3, images_fehlen=0,
                            netze=[cv.Netz("Verein", 1, ["192.168.1.5"])], firewall="ok", weiterleitung="ok"), **fakten})
    s = None
    if stand:
        an = zustand == "laeuft"
        g = None if zustand == "nichts" else cw.Generation(
            1, {} if zustand == "unvollstaendig" else {r: {"Name": r, "State": {"Running": an}} for r in cw.ROLLEN}, {"Name": "daten"})
        s = cw.Stand(g, version=version, fingerabdruck="ab" * 32, aktuell=aktuell, konflikt=list(konflikt))
        f.eigener_laeuft = an
    return SimpleNamespace(fakten=f, stand=s, zustand=s.zustand if s else "unbekannt", punkte=cv.bewerten(f, 5444, 5443), alte=list(alte),
                           admin=bool(admins) if zustand == "laeuft" and stand else None, richter=richter if zustand == "laeuft" and stand else None)


class TestWeg(unittest.TestCase):
    """Oben steht immer der wahre Stand mit genau einem nächsten Schritt."""

    def umfeld(self, **k):
        return cg.Umfeld(**{**dict(version=VERSION, pruefungstag=True, veroeffentlicht=True, verbindung="eigen", benutzer=True, eigener=VERSION,
                                   antwortet=True, alles_gesehen=True,
                                   vorbereitet=cg.Vorbereitet(VERSION, "01.03.2027", True, 2, True, True)), **k})

    def test_stand_und_knopf(self):
        stumm = dict(stand=False, podman_version=None, podman_fehler="antwortet nicht")
        aus = dict(stand=False, maschinen=[{"name": "p", "laeuft": False}])
        for l, u, titel, aktion in (
                (lage(), {}, "Die Richter können eintragen", "holen"),
                (lage(), dict(veroeffentlicht=False), "Termin veröffentlichen", "veroeffentlichen"),
                (lage(), dict(veroeffentlicht=False, pruefungstag=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (lage(), dict(geaendert=True, pruefungstag=False), "Es fehlt noch: Termin noch einmal", "veroeffentlichen"),
                (lage(), dict(geaendert=True), "Es fehlt noch: Termin noch einmal", "veroeffentlichen"),  # sonst fehlt die Nachmeldung
                (lage("gestoppt"), dict(geaendert=True, pruefungstag=False), "Es fehlt noch: Termin noch einmal", "veroeffentlichen"),
                (lage("gestoppt"), dict(veroeffentlicht=False, pruefungstag=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (lage("gestoppt"), dict(veroeffentlicht=None, pruefungstag=False), "Unklar, ob der Termin", "starten"),
                (lage(), dict(vorgang="Die Web-Version wird gestoppt…"), "Die Web-Version wird gestoppt…", "pruefen"),
                (lage(admins=()), {}, "Administrator-Konto", "admin"),
                (lage(), dict(verbindung="keine", veroeffentlicht=False), "verbinden", "verbinden"),
                (lage(), dict(benutzer=False), "Konto wählen", "benutzer"),
                (lage(firewall="fehlt", weiterleitung="fehlt"), {}, "Handys freigeben", "freigeben"),
                (lage(netze=[cv.Netz("x", 0, ["10.0.0.1"])]), {}, "„Privat“", "netz_windows"),
                (lage(netze=[]), {}, "Mit dem WLAN verbinden", "pruefen"),
                (lage(richter=0), {}, "Zugänge", "zugaenge"),
                (lage(), dict(passwort_falsch=True, veroeffentlicht=False), "Passwort", "anmelden"),
                (lage(), dict(passwort_falsch=True), "Die Richter können eintragen", "holen"),
                (lage(), dict(pruefungstag=False, vorbei=True, offen=("A",)), "noch nicht geholt", "holen"),
                (lage(), dict(pruefungstag=False, vorbei=True), "Alles geholt", "stoppen"),
                (lage("gestoppt"), {}, "Die Web-Version ist aus", "starten"),
                (lage(**aus), {}, "Die Web-Version ist aus", "starten"),
                (lage("gestoppt"), dict(pruefungstag=False), "Bereit für den Prüfungstag", "starten"),
                (lage("gestoppt"), dict(offen=("A",)), "Die Web-Version ist aus", "starten"),  # heute sollen die Richter eintragen
                (lage("gestoppt"), dict(offen=("A",), pruefungstag=False), "Ergebnisse noch nicht geholt", "holen"),
                (lage("gestoppt"), dict(offen_andere=("A",), pruefungstag=False), "Bereit für den Prüfungstag", "starten"),
                (lage("gestoppt"), dict(vorbereitet=cg.Vorbereitet(VERSION, "x", True, 2, False, True), pruefungstag=False), "ausprobieren", "probe"),
                (lage("gestoppt"), dict(vorbereitet=cg.Vorbereitet(VERSION, "x", True, 0, False, True), pruefungstag=False), "noch nicht fertig",
                 "starten"),
                (lage("gestoppt"), dict(pruefungstag=False, vorbei=True, veroeffentlicht=False), "Die Web-Version ist aus", "starten"),
                (lage("gestoppt"), dict(pruefungstag=False, vorbei=True), "Die Web-Version ist aus", "starten"),
                (lage("gestoppt"), dict(pruefungstag=False, vorbei=True, offen_andere=("A",)), "Die Web-Version ist aus", "starten"),
                (lage(netze=[]), dict(pruefungstag=False), "Bereit für den Prüfungstag", "stoppen"),  # das WLAN zählt erst am Prüfungsort
                (lage(netze=[]), dict(pruefungstag=False, veroeffentlicht=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (lage(netze=[], richter=0), dict(pruefungstag=False), "Zugänge", "zugaenge"),
                (lage(netze=None), dict(pruefungstag=False, vorbereitet=cg.Vorbereitet(VERSION, "x", True, 2, False, True)), "ausprobieren", "probe"),
                (lage(netze=[cv.Netz("x", 0, ["10.0.0.1"])]), dict(pruefungstag=False), "Bereit für den Prüfungstag", "stoppen"),
                (lage(netze=[]), dict(pruefungstag=False, veroeffentlicht=None), "Unklar, ob der Termin", "pruefen"),
                (lage("gestoppt"), dict(pruefungstag=False, vorbei=True, alles_gesehen=False), "Die Web-Version ist aus", "holen"),
                (lage(), dict(antwortet=False), "antwortet nicht", "pruefen"),
                (lage(), dict(antwortet=None), "Unklar, ob die Richter", "pruefen"),
                (lage(), dict(pruefungstag=False, vorbei=True, veroeffentlicht=False), "Die Prüfung ist vorbei", "stoppen"),
                (lage(), dict(pruefungstag=False, vorbei=True, offen_andere=("A",)), "Die Prüfung ist vorbei", "stoppen"),
                (lage(), dict(vorbei=True, heute_anderer=True), "Die Web-Version läuft", "termin"),  # heute ist ein anderer Termin dran
                (lage(), dict(offen_andere=("A",), veroeffentlicht=False), "Termin veröffentlichen", "veroeffentlichen"),
                (lage(), dict(veroeffentlicht=None), "Unklar, ob der Termin", "pruefen"),
                (lage(firewall="unklar"), {}, "Unklar, ob die Handys", "pruefen"),
                (lage(netze=None), {}, "Unklar, ob die Handys", "pruefen"),
                (lage(richter=None), {}, "Unklar, ob die Richter", "pruefen"),
                (lage(**aus, version="x"), dict(eigener="0.0.1"), "aktualisieren", "einrichten"),
                (lage("gestoppt", version="0.0.1", aktuell=False), {}, "aktualisieren", "aktualisieren"),
                (lage(version="0.0.1", aktuell=False), {}, "Heute nicht mehr aktualisieren", "holen"),
                (lage(version="0.0.1", aktuell=False, firewall="fehlt"), {}, "Heute nicht mehr aktualisieren", "freigeben"),
                (lage(version="0.0.1", aktuell=False), dict(veroeffentlicht=False), "Heute nicht mehr aktualisieren", "veroeffentlichen"),
                (lage(version="0.0.1", aktuell=False), dict(veroeffentlicht=False, pruefungstag=False), "aktualisieren", "aktualisieren"),
                (lage(konflikt=(1,)), {}, "Zwei Stände", "staende"),
                (lage("unvollstaendig"), dict(offen=("A",)), "Noch nicht fertig eingerichtet", "einrichten"),
                (lage("nichts"), dict(eigener=""), "Noch nicht eingerichtet", "einrichten"),
                (lage("nichts"), dict(eigener="", begonnen=True), "Noch nicht fertig eingerichtet", "einrichten"),
                (lage("gestoppt", port_lokal_frei=False), {}, "belegt", "pruefen"),
                (lage(**stumm), dict(antwortet=True), "können weiter eintragen", "holen"),
                (lage(**stumm, firewall="fehlt", weiterleitung="fehlt"), dict(antwortet=True), "Handys freigeben", "freigeben"),
                (lage(**stumm, netze=[cv.Netz("x", 0, ["10.0.0.1"])]), dict(antwortet=True), "„Privat“", "netz_windows"),
                (lage(**stumm), dict(antwortet=True, veroeffentlicht=False), "Termin veröffentlichen", "veroeffentlichen"),
                (lage(**stumm), dict(antwortet=True, vorbereitet=cg.Vorbereitet()), "Unklar, ob die Richter", "pruefen"),
                (lage(**stumm), dict(antwortet=False), "Unklar. Die Richter können vielleicht", "pruefen"),
                (lage(**stumm), dict(antwortet=False, pruefungstag=False), "Unklar, ob", "pruefen"),
                (lage(stand=False, wsl="fehlt", neustart_noetig=True, podman_pfad=None, podman_version=None, maschinen=[]), dict(eigener=""),
                 "Rechner neu starten", "einrichten"),
                (None, dict(eigener=""), "Noch nicht eingerichtet", "einrichten"),
                (None, dict(pruefungstag=False, antwortet=None), "Bereit für den Prüfungstag", "starten"),
                (None, dict(pruefungstag=False, antwortet=False), "Bereit für den Prüfungstag", "starten"),
                (None, dict(antwortet=None), "Die Web-Version ist eingerichtet", "starten"),
                (None, dict(antwortet=False), "Die Web-Version ist aus", "starten"),
                (None, dict(pruefungstag=False, antwortet=False, veroeffentlicht=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (None, dict(pruefungstag=False, antwortet=None, geaendert=True), "Es fehlt noch: Termin noch einmal", "veroeffentlichen"),
                (None, dict(pruefungstag=False, antwortet=False, offen=("A",)), "noch nicht geholt", "holen"),
                (None, dict(veroeffentlicht=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (None, dict(offen=("A",)), "noch nicht geholt", "holen"),
                (None, {}, "Die Web-Version läuft, der Termin ist veröffentlicht", "holen"),
                (None, dict(pruefungstag=False), "Bereit für den Prüfungstag", "pruefen"),  # so steht es auch im Überblick
                (None, dict(pruefungstag=False, vorbereitet=cg.Vorbereitet()), "Die Web-Version läuft", "pruefen"),
                (lage(netze=[]), dict(termin=False, pruefungstag=False), "Bereit für den Prüfungstag", "stoppen"),
                (lage(), dict(termin=False, veroeffentlicht=False, pruefungstag=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen"),
                (lage(), dict(termin=False, veroeffentlicht=False), "Es fehlt noch: Termin veröffentlichen", "veroeffentlichen")):
            with self.subTest(titel=titel, u=u):
                stand = cg.gesamtstand(l, self.umfeld(**u))
                self.assertIn(titel, stand.titel)
                self.assertEqual(stand.aktion, aktion)
                self.assertTrue(stand.knopf and stand.text)
                # „Bereit“ und „genügt Starten“ nur mit veröffentlichtem Termin; ist sie aus, steht das zuerst da, und „Starten“ ist erreichbar.
                umfeld = self.umfeld(**u)
                if stand.titel.startswith("Bereit") or "genügt „Starten“" in stand.text:
                    self.assertIs(umfeld.veroeffentlicht, True)
                    self.assertEqual(cg.noch_offen(l, umfeld), [])
                if cg.startbar(l, umfeld) and l is not None:
                    self.assertIn("Starten", [s.knopf for s in cg.pruefungstag(l, umfeld)])
                for schritte in (cg.vorbereitung(l, self.umfeld(**u)), cg.pruefungstag(l, self.umfeld(**u))):
                    self.assertLessEqual(sum(s.stand == "jetzt" for s in schritte), 1)

    def test_eintragen_nur_wenn_alles_bestaetigt_ist(self):
        """Alle Kombinationen gegen eine zweite, einfache Regel: „können eintragen“ genau dann, wenn jede Bedingung sicher erfüllt ist;
        „Bereit“ nur nach „Alles ausprobieren“; und was unklar ist, heißt nie „Noch nicht bereit“."""
        privat, oeffentlich = [cv.Netz("a", 1, ["192.168.1.5"])], [cv.Netz("a", 0, ["10.0.0.5"])]
        arten = {"laeuft": {}, "alt": dict(version="0.0.1", aktuell=False), "gestoppt": dict(zustand="gestoppt"),
                 "stumm": dict(stand=False, podman_version=None, podman_fehler="antwortet nicht")}
        gesehen = set()
        for art, netze, frei, admins, richter, veroeff, verbunden, benutzer, antwortet, probiert, tag in itertools.product(
                arten, (privat, oeffentlich, [], None), (("ok", "ok", ""), ("fehlt", "fehlt", "x"), ("unklar", "ok", ""), ("unklar", "ok", "x"),
                                                              ("ok", "fremd", "x"), ("anders", "ok", "x")), (("a",), (), None),
                (2, 0, None), (True, False, None), (True, False), (True, False), (True, False, None), (True, False), (True, False)):
            if veroeff is not False and not verbunden or art in ("gestoppt", "stumm") and (admins, richter) != (("a",), 2):
                continue
            l = lage(netze=netze, firewall=frei[0], weiterleitung=frei[1], richter=richter, **arten[art])
            if art in ("laeuft", "alt"):
                l.admin = None if admins is None else bool(admins)
            frei_ok = frei in (("ok", "ok", ""), ("unklar", "ok", "x"))  # gelesen, oder nicht lesbar und vom Nutzer bestätigt
            u = self.umfeld(veroeffentlicht=veroeff, verbindung="eigen" if verbunden else "keine", benutzer=benutzer, antwortet=antwortet, bestaetigt=frei[2],
                            pruefungstag=tag, eigener=VERSION if art != "alt" else "0.0.1",
                            vorbereitet=cg.Vorbereitet(VERSION, "x", True, 2, probiert, True))
            oben = cg.gesamtstand(l, u)
            sagt_ja = oben.titel in ("Die Richter können eintragen", "Die Richter können weiter eintragen") or (
                "können die Richter weiter eintragen" in oben.text)
            ja = (netze is privat and frei_ok and verbunden and benutzer and veroeff is True and antwortet is True and (
                art in ("laeuft", "alt") and bool(admins) and richter == 2 or art == "stumm"))
            with self.subTest(art=art, netze=netze, frei=frei, admins=admins, richter=richter, veroeff=veroeff, antwortet=antwortet, tag=tag):
                self.assertEqual(sagt_ja, ja and (art != "alt" or tag), oben.titel)
                self.assertEqual("von dir bestätigt am x" in oben.text, frei == ("unklar", "ok", "x") and (
                    oben.titel == "Bereit für den Prüfungstag" or sagt_ja and art != "alt"), oben)
                if oben.titel == "Bereit für den Prüfungstag":
                    self.assertTrue(probiert and frei_ok and not tag and veroeff is True)
                    self.assertTrue(art == "gestoppt" or antwortet is True)
                    if art == "laeuft":  # Fehlt nur das WLAN, steht der Grund dabei
                        self.assertEqual("erst am Prüfungsort" in oben.text, netze is not privat)
                elif art == "laeuft" and not tag:  # Es liegt nie allein am WLAN
                    self.assertNotIn("WLAN", oben.titel)
                    self.assertFalse(frei_ok and admins and richter and verbunden and benutzer and antwortet and probiert
                                     and veroeff is True and not ja, oben.titel)
                if frei[0] == "unklar":
                    self.assertNotEqual(oben.aktion, "freigeben")
                self.assertTrue(oben.knopf and oben.aktion)
            gesehen.add((art, sagt_ja))
        self.assertEqual(gesehen, {("laeuft", True), ("alt", True), ("stumm", True), *((a, False) for a in arten)})

    def test_netz_hinweis_nennt_den_wirklichen_grund(self):
        """Eine fehlende Freigabe zählt sofort, nur das WLAN erst am Prüfungsort."""
        gast = [cv.Netz("x", 0, ["10.0.0.1"])]
        for fakten, grund, spaeter in (
                (dict(), "", False), (dict(netze=gast), "nicht als „Privat“", True), (dict(netze=[]), "mit keinem Netz", True),
                (dict(netze=None), "Das Netz ließ sich", True), (dict(netze=[cv.Netz("x", 1, [])]), "keine Adresse", True),
                (dict(firewall="fehlt", weiterleitung="fehlt"), "noch nicht freigegeben", False), (dict(firewall="fehlt", netze=gast), "noch nicht freigegeben", False),
                (dict(firewall="unklar"), "ließ sich nicht prüfen", False), (dict(firewall="anders"), "wurde verändert", False),
                (dict(weiterleitung="fremd", netze=[]), "andere Weiterleitung", False), (dict(weiterleitung="gemischt"), "andere Weiterleitung", False)):
            with self.subTest(fakten=fakten):
                text = cg.netz_hinweis(lage(**fakten), self.umfeld())
                self.assertTrue(grund in text if grund else not text, text)
                self.assertEqual("erst am Prüfungsort" in text, spaeter)

    def test_unklare_weiterleitung_ueberall_gleich(self):
        """Einzelheiten, Stand oben, Schritt und „Alles ausprobieren“: nie „fehlt“, und nie ein „Freigeben…“, das gleich abbricht."""
        for firewall in ("ok", "unklar", "fehlt", "anders"):
            for netze in ([cv.Netz("Verein", 1, ["192.168.1.5"])], [cv.Netz("Gast", 0, ["10.0.0.7"])], None):
                with self.subTest(firewall=firewall, netze=netze):
                    l, u = lage(firewall=firewall, weiterleitung="unklar", netze=netze), self.umfeld()
                    l.punkte = cv.bewerten(l.fakten, 5444, 5443)
                    punkt = {p.kennung: p for p in l.punkte}["netz"]
                    oben, schritt = cg.gesamtstand(l, u), {s.kennung: s for s in cg.vorbereitung(l, u)}["freigeben"]
                    bekannt = firewall in ("fehlt", "anders")
                    # Ein erkanntes öffentliches WLAN geht dem Unklaren vor.
                    self.assertEqual((punkt.aktion, oben.aktion), ("", "netz_windows" if netze and netze[0].kategorie == 0 and not bekannt else "pruefen"))
                    self.assertNotIn("Freigeben", schritt.knopf)
                    self.assertNotIn("Freigegeben", punkt.text)
                    self.assertIn("Handys freigeben" if bekannt else "Freigabe der Handys prüfen", cg.fehlt_zur_vorbereitung(l, u))
                    self.assertEqual("Anlegen geht im Moment nicht" in cg.netz_hinweis(l, u), bekannt)
                    self.assertEqual("Anlegen geht im Moment nicht" in schritt.text, bekannt)
                    self.assertEqual("Anlegen geht im Moment nicht" in punkt.text, bekannt)
                    self.assertTrue(l.fakten.netz_eingerichtet)
        belegt = {p.kennung: p for p in cv.bewerten(cv.Fakten(**{**GUT, "port_netz_frei": False, "weiterleitung": "unklar"}), 5444, 5443)}["port"]
        self.assertEqual(belegt.zustand, "hinweis")

    def test_freigabe_bestaetigen_nur_wenn_windows_nichts_sagt(self):
        """Marco 26.12.2026: Was das Programm selbst liest, geht der Bestätigung immer vor."""
        for fakten, am, knopf, stand in (
                (dict(firewall="unklar"), "", "Bestätigen…", "jetzt"), (dict(firewall="unklar"), "01.03.2027", "Zurücknehmen", "fertig"),
                (dict(firewall="fehlt"), "01.03.2027", "Freigeben…", "jetzt"), (dict(firewall="anders"), "01.03.2027", "Freigeben…", "jetzt"),
                (dict(firewall="unklar", weiterleitung="fehlt"), "01.03.2027", "Freigeben…", "jetzt"),
                (dict(firewall="unklar", weiterleitung="fremd"), "01.03.2027", "", "jetzt"), (dict(), "01.03.2027", "", "fertig"),
                # Sagt Windows nichts zur Weiterleitung, belegt der Test am Handy auch sie. Eine fehlende oder veränderte Regel geht vor.
                (dict(weiterleitung="unklar"), "", "Bestätigen…", "jetzt"), (dict(weiterleitung="unklar"), "01.03.2027", "Zurücknehmen", "fertig"),
                (dict(firewall="unklar", weiterleitung="unklar"), "", "Bestätigen…", "jetzt"),
                (dict(firewall="unklar", weiterleitung="unklar"), "01.03.2027", "Zurücknehmen", "fertig"),
                (dict(firewall="fehlt", weiterleitung="unklar"), "01.03.2027", "", "jetzt"),
                (dict(firewall="anders", weiterleitung="unklar"), "01.03.2027", "", "jetzt")):
            with self.subTest(fakten=fakten, am=am):
                l, u = lage(**fakten), self.umfeld(bestaetigt=am)
                schritt = {s.kennung: s for s in cg.vorbereitung(l, u)}["freigeben"]
                self.assertEqual((schritt.knopf, schritt.stand), (knopf, stand))
                self.assertEqual("Von dir bestätigt am 01.03.2027" in schritt.text, knopf == "Zurücknehmen")
                self.assertEqual("Geht hier nicht" in schritt.text, "fremd" in fakten.values())
                self.assertEqual(bool(cg.adressen(l, u)), stand == "fertig")
                self.assertIs(cg.handys(l, u), True if stand == "fertig" else None if knopf == "Bestätigen…" else False)
        gestoppt = {s.kennung: s for s in cg.vorbereitung(lage("gestoppt", firewall="unklar"), self.umfeld())}["freigeben"]
        self.assertEqual(gestoppt.knopf, "")  # ohne laufende Web-Version lässt sich am Handy nichts testen
        self.assertIn("WLAN", cg.gesamtstand(lage(firewall="unklar", netze=[]), self.umfeld(bestaetigt="01.03.2027")).titel)

    def test_am_folgetag_kann_die_pruefung_weitergehen(self):
        """Marco 26.12.2026: zweitägige Prüfungen. Ab dem übernächsten Tag bleibt es wie bisher."""
        for l, k, titel, text, aktion in (
                (lage(), {}, "Die Richter können eintragen", "Geht sie heute weiter", "holen"),
                (lage(), dict(offen=("A",)), "Ergebnisse der Richter noch nicht geholt", "A. Gestern war Prüfung. Geht sie heute weiter, tragen", "holen"),
                (lage(netze=[cv.Netz("V", 0, ["10.0.0.1"])]), dict(offen=("A",)), "noch nicht geholt", "nicht als „Privat“ eingestellt, deshalb "
                 "kommen im Moment keine Handys heran. Wie du das änderst, steht unter „Einzelheiten“.", "holen"),
                (lage(netze=[]), dict(offen=("A",)), "noch nicht geholt", "Geht sie heute weiter: Dieser Rechner ist gerade mit keinem Netz", "holen"),
                (lage(firewall="fehlt"), dict(offen=("A",)), "noch nicht geholt", "Geht sie heute weiter: Die Handys sind noch nicht freigegeben", "holen"),
                (lage(firewall="unklar"), dict(offen=("A",)), "noch nicht geholt", "Ob die Handys freigegeben sind, ließ sich nicht", "holen"),
                (lage(richter=0), dict(offen=("A",)), "noch nicht geholt", "Jeder Richter braucht", "holen"),
                (lage(), dict(folgetag="anderer", offen=("A",)), "noch nicht geholt", "Gestern war Prüfung in einem anderen Termin", "holen"),
                (lage(netze=[]), {}, "Die Web-Version läuft", "fehlt noch: WLAN prüfen", "pruefen"),
                (lage(firewall="fehlt"), {}, "Die Web-Version läuft", "fehlt noch: Handys freigeben", "freigeben"),
                (lage(), dict(veroeffentlicht=False), "Die Web-Version läuft", "Termin veröffentlichen", "veroeffentlichen"),
                (lage(richter=None), {}, "Unklar, ob die Richter eintragen können", "Konten", "pruefen"),
                (lage(), dict(folgetag="anderer"), "Die Web-Version läuft", "in einem anderen Termin", "termin"),
                (lage(), dict(folgetag="anderer", pruefungstag=True, heute_anderer=True), "Die Web-Version läuft", "Heute ist Prüfung in einem anderen", "termin"),
                (lage("gestoppt"), {}, "Die Web-Version ist aus", "alle Eintragungen der Richter geholt. Geht sie heute weiter", "starten"),
                (lage("gestoppt"), dict(offen_andere=("B",)), "Die Web-Version ist aus", "Gestern war Prüfung. Geht sie heute weiter", "starten"),
                (lage("gestoppt"), dict(alles_gesehen=False), "Die Web-Version ist aus", "Geht die Prüfung heute weiter, die Web-Version bitte wieder starten", "holen"),
                (lage("gestoppt"), dict(offen=("A",)), "Ergebnisse noch nicht geholt", "", "holen")):
            with self.subTest(titel=titel, k=k):
                u = self.umfeld(**{**dict(pruefungstag=False, vorbei=True, folgetag="hier"), **k})
                oben = cg.gesamtstand(l, u)
                self.assertIn(titel, oben.titel)
                self.assertIn(text, oben.text)
                self.assertEqual(oben.aktion, aktion)
                self.assertNotIn("nicht mehr gebraucht", oben.text)
                self.assertNotIn("vorbei", oben.titel + oben.text)
        schritte = {s.kennung: s for s in cg.pruefungstag(lage(), self.umfeld(pruefungstag=False, vorbei=True, folgetag="hier", veroeffentlicht=False))}
        self.assertEqual(schritte["veroeffentlichen"].knopf, cg.VEROEFFENTLICHEN)
        schritte = {s.kennung: s for s in cg.pruefungstag(lage(), self.umfeld(pruefungstag=False, vorbei=True, folgetag="hier"))}
        self.assertEqual((schritte["holen"].stand, schritte["stoppen"].stand), ("jetzt", "offen"))

    def test_pruefung_von_gestern_nur_in_der_web_version(self):
        """Der geöffnete Termin ist später oder ohne gültiges Datum: Der Hinweis auf gestern steht trotzdem oben, in jeder Lage."""
        for l, aktion in ((lage(), "termin"), (lage("gestoppt"), "starten"), (None, "termin"), (lage(version="1.0.1", aktuell=False), "termin")):
            for k in ({}, dict(vorbei=True)):
                with self.subTest(l=l and l.zustand, k=k):
                    u = self.umfeld(**{**dict(pruefungstag=False, folgetag="anderer"), **k})
                    oben = cg.gesamtstand(l, u)
                    self.assertEqual(oben.text.count("Gestern war Prüfung in einem anderen Termin. Geht sie heute weiter, bitte dessen Datei öffnen."), 1)
                    self.assertEqual(oben.aktion, aktion)
                    self.assertNotIn("Gestern", cg.gesamtstand(l, self.umfeld(**{**k, "pruefungstag": True, "heute_anderer": True, "folgetag": "anderer"})).text)
                    self.assertNotIn("Gestern", cg.gesamtstand(l, self.umfeld(**{**k, "pruefungstag": False})).text)
        self.assertIn("„Privat“", cg.gesamtstand(lage(netze=[cv.Netz("V", 0, ["10.0.0.1"])]), self.umfeld(pruefungstag=False, folgetag="anderer")).text)
        self.assertNotIn("Gestern", cg.gesamtstand(lage("nichts"), self.umfeld(pruefungstag=False, folgetag="anderer", eigener="")).text)

    def test_am_zweiten_tag_nicht_mehr_aktualisieren(self):
        alt = dict(version="1.0.1", aktuell=False)
        for l, k, titel, aktion in (
                (lage(**alt), dict(folgetag="hier", vorbei=True), "Heute nicht mehr aktualisieren", "holen"),
                (lage(netze=[], **alt), dict(folgetag="hier", vorbei=True), "Heute nicht mehr aktualisieren", "pruefen"),
                (lage(**alt), dict(folgetag="anderer", veroeffentlicht=False), "Heute nicht mehr aktualisieren", "termin"),
                (lage(**alt), dict(pruefungstag=True, folgetag="anderer", veroeffentlicht=False), "Heute nicht mehr aktualisieren", "veroeffentlichen"),
                (lage(**alt), dict(folgetag="hier", vorbei=True, veroeffentlicht=False), "Heute nicht mehr aktualisieren", "pruefen"),
                (lage(**alt), dict(pruefungstag=True, heute_anderer=True, folgetag="hier", vorbei=True, veroeffentlicht=False),
                 "Heute nicht mehr aktualisieren", "termin"),
                (lage(**alt), dict(pruefungstag=True, heute_anderer=True, termin=False, veroeffentlicht=False), "Heute nicht mehr aktualisieren", "pruefen"),
                (lage(**alt), dict(tage_bekannt=False, veroeffentlicht=False), "Unklar, ob heute noch eingetragen wird", "pruefen"),
                (lage(**alt), dict(tage_bekannt=False, pruefungstag=True), "Heute nicht mehr aktualisieren", "holen"),
                (lage(**alt), dict(pruefungstag=True, termin=False, veroeffentlicht=False), "Heute nicht mehr aktualisieren", "veroeffentlichen"),
                (lage("gestoppt", **alt), dict(pruefungstag=True, heute_anderer=True), "Web-Version aktualisieren", "aktualisieren"),
                (lage(**alt), dict(vorbei=True), "Web-Version aktualisieren", "aktualisieren"),
                (lage("gestoppt", **alt), dict(folgetag="hier", vorbei=True), "Web-Version aktualisieren", "aktualisieren")):  # startet nie wieder
            with self.subTest(titel=titel, k=k):
                oben = cg.gesamtstand(l, self.umfeld(**{"pruefungstag": False, **k}))
                self.assertIn(titel, oben.titel)
                self.assertEqual(oben.aktion, aktion)

    def test_nur_aktualisieren_wenn_dort_sicher_keine_pruefung_ist(self):
        """Gegen eine zweite, einfache Regel über alle Kombinationen (Marco 26.12.2026)."""
        alt = dict(version="1.0.1", aktuell=False)
        for heute, anderer, folge, termin, veroeff, bekannt, netze, antwort in itertools.product(
                (True, False), (True, False), ("hier", "anderer", ""), (True, False), (True, None, False), (True, False),
                ([cv.Netz("V", 1, ["192.168.1.5"])], []), (True, None, False)):
            if anderer and not heute or not termin and (veroeff is not False or folge == "hier" or heute and not anderer):
                continue
            u = dict(pruefungstag=heute, heute_anderer=anderer, folgetag=folge, termin=termin, veroeffentlicht=veroeff, tage_bekannt=bekannt,
                     antwortet=antwort, vorbei=folge == "hier")
            with self.subTest(u=u, netze=netze):
                oben = cg.gesamtstand(lage(netze=netze, **alt), self.umfeld(**u))
                frei = not heute and folge == "" and bekannt
                self.assertEqual(oben.aktion == "aktualisieren", frei)
                self.assertEqual("Heute nicht mehr" in oben.titel, heute or folge != "")
                self.assertEqual("Heute ist Prüfung in einem anderen Termin" in oben.text, anderer)
                self.assertNotIn("wieder starten", oben.text)  # die alte Version startet nicht noch einmal
                self.assertNotIn("  ", oben.text)
                if anderer and antwort and not netze:
                    self.assertIn("keinem Netz", oben.text)
                if anderer and antwort is False:
                    self.assertIn("meldet sich aber nicht", oben.text)
                self.assertIn("aktualisieren", oben.text.lower())

    def test_pruefung_von_heute_in_einem_anderen_termin(self):
        """Fehlendes WLAN und eine stumme Web-Version stehen oben, gleich welches Datum der geöffnete Termin hat."""
        stumm = dict(stand=False, podman_version=None, podman_fehler="antwortet nicht")
        satz = "Heute ist Prüfung in einem anderen Termin. Zum Veröffentlichen und Holen bitte dessen Datei öffnen."
        stummes_netz = lage(netze=[], **stumm)
        oeffentlich = [cv.Netz("G", 0, ["10.0.0.1"])]
        for k in ({}, dict(veroeffentlicht=False), dict(vorbei=True), dict(vorbei=True, offen=("A",)), dict(vorbei=True, folgetag="hier"),
                  dict(vorbei=True, folgetag="hier", offen=("A",)), dict(folgetag="anderer")):
            for l, dazu, text, aktion in (
                    (lage(), {}, "", "holen" if "offen" in k else "termin"), (lage(netze=[]), {}, "keinem Netz", None),
                    (lage(netze=oeffentlich), {}, "Privat", None), (lage(), dict(antwortet=False), "meldet sich", None),
                    (lage(firewall="fehlt"), {}, "", None), (lage("gestoppt"), {}, "", "starten"),
                    (stummes_netz, {}, "keinem Netz", None), (lage(**stumm), {}, "Podman", None)):
                with self.subTest(k=k, text=text):
                    oben = cg.gesamtstand(l, self.umfeld(heute_anderer=True, **{**k, **dazu}))
                    if text != "Podman" and l is not stummes_netz and "offen" not in k:  # sonst steht Podman bzw. „Offen bei: …“ im Vordergrund
                        offen = self.umfeld(heute_anderer=True, **{**k, **dazu, "offen_andere": ["Verein X"]})
                        self.assertIn("Noch nicht geholt aus einem anderen Termin: Verein X.", cg.gesamtstand(l, offen).text)
                    self.assertEqual(oben.text.count("Heute ist Prüfung in einem anderen Termin"), 1)
                    self.assertIn(satz, oben.text)
                    self.assertNotIn("Gestern", oben.text)
                    self.assertIn(text, oben.text)
                    self.assertNotIn("  ", oben.text)
                    self.assertNotEqual(oben.aktion, "veroeffentlichen")
                    self.assertNotIn("Termin veröffentlichen", oben.titel)
                    if aktion:
                        self.assertEqual(oben.aktion, aktion)

    def test_ungelesen_heisst_nie_aus(self):
        """Gleich nach dem Programmstart ist noch nichts gelesen: Kein Fenster behauptet, die Web-Version sei aus oder laufe. Danach stimmt es."""
        lagen = [dict(zip(("pruefungstag", "vorbei", "folgetag", "termin", "tag", "veroeffentlicht", "offen_andere"), w)) for w in itertools.product(
            (False, True), (False, True), ("", "hier", "anderer"), (False, True), ("", "09.01.2027"), (None, False, True), ((), ("A",)))]
        for k in lagen:
            with self.subTest(k=k):
                u = self.umfeld(**k, antwortet=None)
                for oben in (cg.gesamtstand(None, u), cg.kurz(None, u)):
                    text = f"{oben.titel}. {oben.text}"
                    self.assertNotRegex(text, r"ist aus\b|läuft gerade nicht|noch aus\b|Die Web-Version läuft")
        ohne_tag = self.umfeld(pruefungstag=False, termin=False, antwortet=None)
        self.assertEqual(cg.kurz(None, ohne_tag).text, "Ob sie schon läuft, ist noch nicht geprüft")
        self.assertEqual(cg.kurz(None, dataclasses.replace(ohne_tag, antwortet=False)).titel, cg.AUS)
        self.assertEqual(cg.kurz(lage("gestoppt"), dataclasses.replace(ohne_tag, antwortet=False)).titel, cg.AUS)
        self.assertEqual(cg.kurz(lage(), dataclasses.replace(ohne_tag, antwortet=True, offen_andere=("A",))).aktion, "holen")

    def test_hauptknopf_oeffnet_den_anderen_termin(self):
        """Alles läuft, und der Text bittet nur darum, die andere Datei zu öffnen: Dann tut der Hauptknopf das. Hält etwas auf, geht das vor."""
        for k in (dict(heute_anderer=True), dict(folgetag="anderer"), dict(folgetag="anderer", vorbei=True)):
            u = self.umfeld(**{"pruefungstag": False, **k})
            for l in (lage(), None, lage(version="1.0.1", aktuell=False)):
                with self.subTest(k=k, l=l and l.zustand):
                    self.assertEqual((cg.gesamtstand(l, u).knopf, cg.gesamtstand(l, u).aktion), (cg.TERMIN_OEFFNEN, "termin"))
                    ohne = cg.gesamtstand(l, dataclasses.replace(u, termin=False))  # im Startfenster steht die Liste gleich dahinter
                    self.assertNotEqual(ohne.aktion, "termin")
            for l, dazu in ((lage(), dict(antwortet=False)), (lage("gestoppt"), {}), (lage(netze=[]), {}), (lage(version="1.0.1", aktuell=False, netze=[]), {})):
                with self.subTest(k=k, dazu=dazu, l=l.zustand):
                    self.assertNotEqual(cg.gesamtstand(l, dataclasses.replace(u, **dazu)).aktion, "termin")

    def test_geholt_mit_eigenen_werten(self):
        """Alles ist geholt, die Datei behält absichtlich andere Werte: nirgends „nicht geholt“, überall derselbe Satz, kein Knopf zum Holen deshalb."""
        self.assertEqual([cg.anders_satz(n) for n in (0, 1, 2)], ["", "Bei 1 Start steht im Web etwas anderes als in deiner Datei.",
                                                                 "Bei 2 Starts steht im Web etwas anderes als in deiner Datei."])
        for l in (lage(), lage("gestoppt"), None):
            for k in (dict(pruefungstag=False, vorbei=True), dict(pruefungstag=False, vorbei=True, folgetag="hier"), dict(pruefungstag=False), {}):
                with self.subTest(l=l and l.zustand, k=k):
                    u = self.umfeld(alles_gesehen=True, **k)
                    ohne, mit = cg.gesamtstand(l, u), cg.gesamtstand(l, dataclasses.replace(u, anders=1))
                    self.assertEqual((mit.titel, mit.aktion, mit.knopf, mit.schild), (ohne.titel, ohne.aktion, ohne.knopf, ohne.schild))
                    self.assertEqual(mit.text.count(cg.anders_satz(1)), 0 if ohne.art == "offen" else 1)
                    self.assertNotIn("icht geholt", mit.titel + mit.text)

    def test_knopf_passt_zum_anderen_termin(self):
        """Zu holen ist etwas aus einem anderen Termin: Dann öffnet der Hauptknopf ihn, und der Hinweis darauf steht nur einmal da."""
        stumm = lage(stand=False, podman_version=None, podman_fehler="antwortet nicht")
        for k in (dict(heute_anderer=True), dict(heute_anderer=True, vorbei=True), dict(heute_anderer=True, veroeffentlicht=False),
                  dict(vorbei=True), dict(folgetag="anderer"), dict(folgetag="anderer", vorbei=True)):
            for l in (stumm, lage(), None):
                with self.subTest(k=k, l=l and l.zustand):
                    u = self.umfeld(**{"pruefungstag": False, "offen_andere": ("HSV Muster, 09.01.2027",), **k})
                    oben = cg.gesamtstand(l, u)
                    self.assertNotEqual(oben.knopf, cg.HOLEN)
                    if l is stumm and "veroeffentlicht" not in k:
                        self.assertEqual((oben.knopf, oben.aktion), (cg.TERMIN_OEFFNEN, "termin"))
                    if "heute_anderer" in k:
                        self.assertEqual(oben.text.count("dessen Datei öffnen"), 1)
                    self.assertIn("HSV Muster, 09.01.2027", oben.text)
                    # Aus dem geöffneten selbst ist etwas zu holen: Dann bleibt es beim Holen.
                    if l is stumm:
                        eigen = cg.gesamtstand(l, dataclasses.replace(u, offen=("Eigener",)))
                        self.assertEqual((eigen.knopf, eigen.aktion), (cg.HOLEN, "holen"))
        for k in (dict(), dict(offen_andere=("A",)), dict(pruefungstag=False, vorbei=True, folgetag="hier", offen_andere=("A",))):
            self.assertEqual(cg.gesamtstand(stumm, self.umfeld(**k)).knopf, cg.HOLEN)  # die Prüfung des geöffneten läuft

    def test_pruefung_von_gestern_bei_stummem_podman(self):
        stumm = dict(stand=False, podman_version=None, podman_fehler="antwortet nicht")
        u = dict(pruefungstag=False, vorbei=True, folgetag="hier", veroeffentlicht=False)
        oben = cg.gesamtstand(lage(**stumm), self.umfeld(**u))
        self.assertEqual(oben.titel, "Podman antwortet nicht")
        self.assertIn("Gestern war Prüfung. Geht sie heute weiter: ", oben.text)
        self.assertIn("keinem Netz", cg.gesamtstand(lage(netze=[], **stumm), self.umfeld(**{**u, "veroeffentlicht": True})).text)
        self.assertIn("meldet sich", cg.gesamtstand(lage(), self.umfeld(pruefungstag=False, folgetag="anderer", antwortet=False)).text)

    def test_kein_doppeltes_leerzeichen(self):
        for l, k in ((lage(), dict(antwortet=False)), (lage(netze=[]), {}), (lage(), dict(antwortet=False, vorbei=True))):
            for folge in ("hier", "anderer", ""):
                oben = cg.gesamtstand(l, self.umfeld(**{**dict(pruefungstag=False, folgetag=folge, offen=("A",), offen_andere=("B",)), **k}))
                self.assertNotIn("  ", oben.text)

    def test_unerwartete_antworten_von_windows_sind_unklar(self):
        regel = GUTE_REGEL
        for regeln, erwartet in (
                ([regel], "ok"), ([{**regel, "von": "localsubnet"}], "ok"), ([], "fehlt"),
                ([{**regel, "von": "LocalSubnet 1.2.3.4"}], "anders"), ([{**regel, "von": "LocalSubnet,10.0.0.0/8"}], "anders"),
                ([{**regel, "von": "LocalSubnetX"}], "anders"), ([{**regel, "von": " "}], "anders"), ([regel, {**regel, "von": "Any"}], "anders"),
                (None, "unklar"), ("", "unklar"), (0, "unklar"), ({}, "unklar"), ("x", "unklar"), ([None], "unklar"), (["x"], "unklar"), ([[]], "unklar"),
                ([regel, {"an": 1}], "unklar"), ([{**regel, "an": True}], "unklar"), ([{**regel, "von": ["LocalSubnet"]}], "unklar"),
                ([{**regel, "port": 5443}], "unklar")):
            with self.subTest(regeln=regeln):
                self.assertEqual(cv.firewall_stand(regeln, 5443), erwartet)
        netz = {"name": "V", "kategorie": 1, "adressen": ["10.0.0.1"]}
        self.assertEqual(cv._netze({"netze": [netz]}), [cv.Netz("V", 1, ["10.0.0.1"])])
        for netze in (None, 5, "x", {}, [1], [None], [{**netz, "kategorie": "1"}], [{**netz, "kategorie": True}], [{**netz, "adressen": "10.0.0.1"}],
                      [{**netz, "adressen": None}], [netz, {}]):
            with self.subTest(netze=netze):
                self.assertIsNone(cv._netze({"netze": netze}))
        for text in ("", "[]", "5", "null", "[" * 200_000, "{", '{"a":' * 200_000):
            self.assertEqual(cv.windows_abfragen(lambda *_a, text=text, **_k: SimpleNamespace(text=text)), {})

    def test_verfallene_bestaetigung_zaehlt_auch_vor_dem_ersten_pruefen_nicht(self):
        v = cg.Vorbereitet(VERSION, "01.03.2027", True, 2, True, True, True)
        for bestaetigt, bereit in (("01.03.2027", True), ("", False)):
            u = self.umfeld(pruefungstag=False, vorbereitet=v, bestaetigt=bestaetigt, antwortet=None)
            self.assertEqual(cg.noch_offen(None, u), [] if bereit else ["Freigabe der Handys prüfen"])
            self.assertEqual(cg.gesamtstand(None, u).titel == "Bereit für den Prüfungstag", bereit)
            self.assertEqual(next(s for s in cg.vorbereitung(None, u) if s.kennung == "freigeben").stand == "fertig", bereit)
        self.assertEqual(cg.noch_offen(None, self.umfeld(vorbereitet=cg.Vorbereitet(VERSION, "01.03.2027", True, 2, True, True))), [])

    @unittest.skipUnless(sys.platform == "win32", "nur Windows hat diese PowerShell")
    def test_powershell_abfrage_mit_nachgestellten_antworten(self):
        """Die echte Abfrage, aber jeder Befehl darin ist durch eine Attrappe ersetzt: Es wird nichts von diesem Rechner gelesen."""
        def attrappe(name, inhalt):
            return "function %s { [CmdletBinding()] param([Parameter(ValueFromPipeline)]$x, $DisplayName, $InterfaceIndex, $AddressFamily, " \
                   "[Parameter(Position=0)]$Klasse) process { %s } }\n" % (name, inhalt)

        nichts, fehler = "Write-Error -ErrorId 'CmdletizationQuery_NotFound_X' 'nichts'", "Write-Error -ErrorId 'Zugriff' 'verweigert'"
        gut = {"Get-CimInstance": "[pscustomobject]@{HypervisorPresent=$true; VirtualizationFirmwareEnabled=$true}",
               "Get-NetConnectionProfile": "[pscustomobject]@{Name='V'; NetworkCategory=1; InterfaceIndex=7}",
               "Get-NetIPAddress": "[pscustomobject]@{IPAddress='10.0.0.1'}",
               "Get-NetFirewallRule": "[pscustomobject]@{Enabled=1; Direction=1; Action=2; Profile=2}",
               "Get-NetFirewallPortFilter": "[pscustomobject]@{Protocol='TCP'; LocalPort='5443'}",
               "Get-NetFirewallAddressFilter": "[pscustomobject]@{RemoteAddress='LocalSubnet'}"}
        netz = [cv.Netz("V", 1, ["10.0.0.1"])]
        for anders, netze, regel in (
                ({}, netz, "ok"), ({"Get-NetConnectionProfile": fehler}, None, "ok"), ({"Get-NetIPAddress": fehler}, None, "ok"),
                ({"Get-NetConnectionProfile": nichts}, [], "ok"), ({"Get-NetFirewallRule": nichts}, netz, "fehlt"),
                ({"Get-NetFirewallRule": fehler}, netz, "unklar"), ({"Get-NetFirewallPortFilter": fehler}, netz, "unklar"),
                ({"Get-NetFirewallAddressFilter": fehler}, netz, "unklar"), ({"Get-CimInstance": fehler}, netz, "ok")):
            with self.subTest(anders=anders):
                vorweg = "".join(attrappe(n, i) for n, i in (gut | anders).items())
                antwort = subprocess.run([cv._powershell(), "-NoProfile", "-NonInteractive", "-Command", vorweg + cv._ABFRAGE], capture_output=True,
                                         timeout=120, creationflags=subprocess.CREATE_NO_WINDOW).stdout.decode("utf-8")
                w = json.loads(antwort)
                self.assertEqual((cv._netze(w), cv.firewall_stand(w["regeln"], 5443)), (netze, regel))

    def test_nicht_lesbares_netz_ist_nicht_kein_netz(self):
        """PowerShell antwortet, aber einzelne Abfragen scheitern (null statt leerer Liste)."""
        with mock.patch.object(cv, "windows_abfragen", return_value={"netze": None, "regeln": None}), mock.patch.object(
                cv, "_weiterleitungen_lesen", return_value={}):
            f = cv.netz_lesen(lage().fakten, SimpleNamespace(port_netz=5443, port_weiter=5446))
        self.assertEqual((f.netze, f.firewall, f.weiterleitung), (None, "unklar", "fehlt"))

    def test_freigeben_und_sperren_ohne_auskunft_von_windows(self):
        r = SimpleNamespace(port_netz=5443, port_weiter=5446)
        with mock.patch.object(cv, "windows_abfragen", return_value={}), mock.patch.object(cv, "systemordner", return_value="C:/x"), mock.patch.object(
                cv, "_weiterleitungen_lesen", return_value={"0.0.0.0/5443": "127.0.0.1/5446"}) as weiter:
            with self.assertRaisesRegex(cp.ContainerFehler, "an einem Handy testen"):
                cv.netz_freigeben(r, lambda *_a, **_k: 0)
            with self.assertRaisesRegex(cp.ContainerFehler, "ist noch da"):
                cv.netz_sperren(r, lambda *_a, **_k: 0)
            weiter.return_value = {}
            with self.assertRaisesRegex(cp.ContainerFehler, "Ob die Firewall-Regel weg ist"):
                cv.netz_sperren(r, lambda *_a, **_k: 0)

    def test_windows_antwortet_nicht_auf_die_netzabfrage(self):
        with mock.patch.object(cv, "windows_abfragen", return_value={}), mock.patch.object(
                cv, "_weiterleitungen_lesen", return_value={"0.0.0.0/5443": "127.0.0.1/5446"}):
            f = cv.netz_lesen(lage().fakten, SimpleNamespace(port_netz=5443, port_weiter=5446))
        self.assertEqual((f.netze, f.firewall, f.weiterleitung), (None, "unklar", "ok"))

    def test_handys_kennt_drei_antworten(self):
        for l, antwortet, erwartet in ((lage(), True, True), (lage(), None, None), (lage(), False, False), (lage(firewall="unklar"), True, None),
                                       (lage(firewall="unklar"), False, False), (lage(netze=None), True, None), (lage(netze=[]), True, False),
                                       (lage(firewall="fehlt"), True, False), (lage("gestoppt"), None, False)):
            self.assertIs(cg.handys(l, cg.Umfeld(VERSION, antwortet=antwortet)), erwartet)

    def test_nach_der_pruefung_kein_veroeffentlichen(self):
        for l in (lage(), lage("gestoppt"), None):
            for veroeff in (False, None):
                schritte = cg.pruefungstag(l, self.umfeld(pruefungstag=False, vorbei=True, veroeffentlicht=veroeff))
                self.assertNotIn(cg.VEROEFFENTLICHEN, [s.knopf for s in schritte])

    def test_schritt_holen_ist_nur_mit_beleg_fertig(self):
        for gesehen in (True, False):
            u = self.umfeld(pruefungstag=False, vorbei=True, alles_gesehen=gesehen)
            stand = {s.kennung: s.stand for s in cg.pruefungstag(lage("gestoppt"), u)}
            self.assertEqual((stand["holen"] == "fertig", stand["stoppen"] == "fertig"), (gesehen, gesehen))

    def test_nicht_geholtes_wird_immer_genannt(self):
        for l in (lage(), lage("gestoppt"), None, lage("unvollstaendig")):
            for tag, vorbei in ((True, False), (False, True), (False, False)):
                for veroeff in (True, False):
                    text = cg.gesamtstand(l, self.umfeld(pruefungstag=tag, vorbei=vorbei, veroeffentlicht=veroeff, offen_andere=("Alt, 01.01.2026",))).text
                    self.assertIn("Alt, 01.01.2026", text)

    def test_bei_stummem_podman_kein_rat_zum_neustart_am_pruefungstag(self):
        l = lage(stand=False, podman_version=None, podman_fehler="antwortet nicht")
        for antwortet in (True, False, None):
            text = cg.gesamtstand(l, self.umfeld(antwortet=antwortet)).text
            self.assertNotIn("Rechner neu starten", text.replace("nicht neu starten", ""))

    def test_adresse_nur_wenn_sie_stimmt(self):
        u = self.umfeld()
        self.assertEqual(cg.adressen(lage(), u), ["https://192.168.1.5:5443"])
        for l in (None, lage("gestoppt"), lage(firewall="fehlt"), lage(netze=[cv.Netz("x", 0, ["1.2.3.4"])]), lage(netze=None)):
            self.assertEqual(cg.adressen(l, u), [])

    def test_vorbereitet_gilt_nur_fuer_die_version(self):
        text = cg.Vorbereitet("1.0.0", "01.01.2027", True, 3, True, True).als_text()
        self.assertEqual(cg.Vorbereitet.lesen(text, "1.0.0").richter, 3)
        for kaputt in (text.replace("1.0.0", "1.0.1"), "", "[]", "{", "null", "3"):
            self.assertEqual(cg.Vorbereitet.lesen(kaputt, "1.0.0"), cg.Vorbereitet())
        self.assertEqual(cg.fehlt_zur_vorbereitung(None, self.umfeld()), [])
        self.assertIn("Handys freigeben", cg.fehlt_zur_vorbereitung(None, self.umfeld(vorbereitet=cg.Vorbereitet(VERSION, "x", True, 2, True))))

    def test_rat_beim_schliessen(self):
        """Zum Stoppen rät die Frage nur, wenn sicher keine Prüfung ist und nichts fehlt."""
        for sicher, moeglich, unbekannt, fertig, offen, holen in itertools.product(*[(False, True)] * 3, ("", "Heute."), *[(False, True)] * 2):
            rat, weiter = cg.beim_beenden(sicher, moeglich, unbekannt, fertig, offen, holen)
            with self.subTest(rat=rat):
                self.assertEqual(weiter, bool(sicher or moeglich or unbekannt or fertig or offen))
                self.assertEqual("Rat: stoppen" in rat, not weiter)

        # Alle Starts haben ein Ergebnis: „Stoppen“ ist nur dann dran, wenn wirklich nichts mehr offen ist (UX-Nachprobe 28.12.2026).
        for sicher, moeglich, offen in itertools.product(*[(False, True)] * 3):
            weiter = cg.beim_beenden(sicher, moeglich, False, "Heute.", offen, False, alle_da=True)[1]
            self.assertEqual(weiter, sicher or moeglich or offen, (sicher, moeglich, offen))

    def test_oeffentliches_wlan_im_ueberblick_in_einem_satz(self):
        """UX-Nachprobe 28.12.2026: Die ganze Anleitung stand im Überblick und sprach von einem Fenster, das dort nicht aufgeht."""
        l = lage(netze=[cv.Netz("x", 0, ["10.0.0.1"])])
        kurz = cg.kurz(l, self.umfeld())
        self.assertEqual((kurz.titel, kurz.knopf, kurz.aktion), ("Die Handys der Richter kommen noch nicht heran", "Ansehen", "ansehen"))
        self.assertTrue(len(kurz.text) < 90 and "Fenster" not in kurz.text, kurz.text)

    def test_was_den_richtern_fehlt(self):
        """Alles Fehlende auf einmal. „Können eintragen“ gilt nur, wenn nachweislich nichts fehlt."""
        self.assertEqual((cg.fehlt_den_richtern(lage(), self.umfeld()), cg.koennen_eintragen(lage(), self.umfeld())), ([], True))
        l, u = lage(netze=[cv.Netz("x", 0, ["10.0.0.1"])]), self.umfeld(veroeffentlicht=False)
        self.assertEqual(cg.fehlt_den_richtern(l, u), ["WLAN auf „Privat“ stellen", cg.TERMIN])
        self.assertEqual(cg.fehlt_den_richtern(l, self.umfeld(veroeffentlicht=False, heute_anderer=True)), ["WLAN auf „Privat“ stellen"])
        self.assertFalse(cg.koennen_eintragen(l, u))
        self.assertIsNone(cg.koennen_eintragen(lage(netze=None), self.umfeld()))

    def test_das_urteil_kommt_aus_einer_stelle(self):
        """Überblick, Startfenster und Schließen-Frage rechnen nicht selbst nach, ob noch etwas fehlt (Prüfung 9)."""
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "desktop_container.py"), encoding="utf-8") as datei:
            quelle = datei.read()
        for name in ("noch_offen(", "nur_termin_fehlt("):
            self.assertNotIn(name, quelle)

    @mock.patch.object(cw.web_sync, "hole_fingerabdruck", lambda *_a: FINGERABDRUCK)
    def test_konten_lesen(self):
        a = PodmanAttrappe()
        verwaltung(a).starten()
        a.admins, a.richter = {"chef": "x"}, ["r1", "r2"]
        self.assertEqual(verwaltung(a).konten(), (["chef"], 2))

    def test_port_benutzer(self):
        for text, name in (("node\r\n", "node"), ("svchost", ""), ("", ""), ("a" * 61, "")):
            self.assertEqual(cv.port_benutzer([5444], starter=lambda *_a, t=text, **_k: cp.Rueckgabe(0, t.encode(), "")), name)

    @mock.patch.object(cw.web_sync, "hole_fingerabdruck", lambda *_a: FINGERABDRUCK)
    def test_starten_laedt_nie_nach_und_behaelt_das_zertifikat(self):
        a = PodmanAttrappe()
        verwaltung(a).starten()
        verwaltung(a).stoppen()
        geheim = dict(a.inhalte)
        a.aufrufe.clear()
        a._pull = lambda *_a: self.fail("nachgeladen")
        with mock.patch.object(cv, "internet_da", side_effect=AssertionError):
            self.assertEqual(verwaltung(a).starten(), FINGERABDRUCK)
        self.assertEqual((a.zaehlen("pull"), a.inhalte), (0, geheim))


if __name__ == "__main__":
    unittest.main()
