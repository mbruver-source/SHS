"""Tests für app_web.py - Flask-Backend der Web-Version (siehe
Modul-Docstring dort für den Architektur-Hintergrund).

Testet die eigentliche Anfragen-Logik (Ersteinrichtung/Login mit Benutzerkonten,
Termin-Auswahl, Benutzerverwaltung, Termin veröffentlichen/zurückholen per Upload,
Teilnehmerliste, Ergebnis erfassen inkl. Validierung) mit dem Flask-Test-Client GEGEN EINE
ECHTE, temporäre SQLite-Termin-Datei (über db.init_db() - dieselbe, bereits in test_db.py
ausführlich geprüfte Fachlogik wie die Desktop-Version). Nur die PostgreSQL-spezifischen
"Klebefunktionen" (verbinde_postgres_server/oeffne_termin_postgres/liste_termine_postgres/
loesche_termin_postgres/exportiere_termin_nach_postgres/importiere_ergebnisse_aus_postgres/
_setze_termin_suchpfad) werden dafür durch einfache Ersatzfunktionen ausgetauscht, die
stattdessen mit der SQLite-Datei arbeiten bzw. eine von den Tests steuerbare Termin-Liste/
ein steuerbares Veröffentlichen-Ergebnis/einen steuerbaren Übertragungsbericht liefern -
diese Funktionen selbst sind bereits in test_db.py (TestTerminverwaltungPostgres/
TestBenutzerkontenPostgres/TestTerminSyncPostgres) gegen einen echten PostgreSQL-Server
geprüft. Der Datei-Upload/-Download selbst (app_web_regeln._hochgeladene_termin_datei_speichern/
send_file) läuft dagegen echt, mit einer harmlosen leeren .sqlite-Datei als Upload-Inhalt
(eine 0-Byte-Datei ist eine gültige, leere SQLite-Datenbank).

Die eigentliche Konten-Logik (gibt_es_admin/admin_einrichten/benutzer_anlegen/
benutzer_loeschen/liste_benutzer/pruefe_login) wird dagegen NICHT gemockt, sondern läuft
für echt gegen die SQLite-Testdatei (_setze_termin_suchpfad wird dafür durch einen No-Op
ersetzt - SQLite kennt kein "SET search_path", eine einzelne Datei braucht diesen
PostgreSQL-Schema-Wechsel aber ohnehin nicht). So braucht dieses Modul kein installiertes
psycopg2 und läuft überall, deckt aber die komplette übrige Anwendungslogik
(Formularvalidierung, Session, Weiterleitung, Statusanzeige, Rollenprüfung) mit echten
Datenbankzugriffen statt gemockten Rückgabewerten ab."""

import ast
import dataclasses
import io
import os
import random
import re
import secrets
import sqlite3
import subprocess
import tempfile
import time
import unittest
from collections import Counter
from datetime import datetime, timezone
from html import escape, unescape
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, quote, unquote, urlsplit
from db_testhilfen import patch_db, patch_web

from flask import session
from flask.testing import FlaskClient
from werkzeug.datastructures import MultiDict

import app_web
import app_web_ablauf
import app_web_api
import app_web_basis
import app_web_regeln
import app_web_verwaltung
import db
from version import VERSION


def _ohne_leerraum(text: str) -> str:
    """CSS-Regeln unabhängig von Zeilenumbrüchen und Einrückung vergleichen (U17)."""
    return re.sub(r"\s+", "", text)

#: Microsoft Edge zum Ausmessen von Seiten (unter Windows vorhanden), sonst None.
_EDGE = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                          r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)), None)

_TEST_SCHEMA = "termin_test"  # Platzhalter - die SQLite-Ersatzfunktion unten ignoriert
                               # den Schema-Namen ohnehin (eine einzelne Datei kennt
                               # keine Schemas/search_path)
_ADMIN_NAME = "chef"
_ADMIN_PASSWORT = "sicheres_passwort"
# Codeprüfung 22.09., G1: Einrichtungs-Code für die Ersteinrichtung (in den Tests über
# app.config statt der Umgebungsvariablen SHS_ADMIN_SETUP_CODE gesetzt, siehe setUp).
_EINRICHTUNGS_CODE = "test-einrichtungs-code"


def _termin_info(schema_name: str, **override) -> db.TerminInfoPostgres:
    werte = {
        "id": 1, "schema_name": schema_name, "verein": None, "ort": None, "datum": None,
        "anzahl_teilnehmer": 0, "erstellt_am": "2026-09-19T00:00:00+00:00",
    }
    werte.update(override)
    return db.TerminInfoPostgres(**werte)


class _NichtSchliessendeVerbindung:
    """Wickelt die eine, für den gesamten Testfall offene SQLite-Verbindung, ignoriert
    aber .close() - im echten Betrieb öffnet/schließt app_web je HTTP-Anfrage eine neue
    PostgreSQL-Verbindung (siehe app_web_basis._postgres_verbindung), hier soll die
    Termin-Datei dagegen über mehrere Anfragen EINES Tests hinweg bestehen bleiben."""
    def __init__(self, conn):
        self._conn = conn

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def close(self):
        pass


def _fake_oeffne_termin(conn, schema_name):
    pass


def _fake_setze_termin_suchpfad(conn, schema_name):
    pass


def _fake_loesche_termin(fall, conn, schema_name):
    """Ersatz für db.loesche_termin_postgres - entfernt den Termin aus der von den
    Tests steuerbaren self.termine-Liste und protokolliert den Aufruf, statt ein
    echtes "DROP SCHEMA ... CASCADE" auszuführen (SQLite kennt keine Schemas)."""
    fall.geloeschte_termine.append(schema_name)
    fall.termine = [t for t in fall.termine if t.schema_name != schema_name]
    return True


def _fake_exportiere_termin(fall, sqlite_conn, postgres_conn, upload_kennung):
    """Ersatz für db.exportiere_termin_nach_postgres - liefert das von den Tests
    steuerbare fall.export_ergebnis statt tatsächlich in eine PostgreSQL-Schema zu
    schreiben. Öffnet die hochgeladene Datei aber wirklich (sqlite_conn), damit
    Fehler beim Öffnen selbst (z. B. eine kaputte Datei) real durchschlagen."""
    fall.export_aufrufe.append(sqlite_conn)
    return dataclasses.replace(fall.export_ergebnis, upload_kennung=upload_kennung)


def _fake_importiere_ergebnisse(fall, postgres_conn, schema_name, sqlite_conn):
    """Ersatz für db.importiere_ergebnisse_aus_postgres - liefert den von den Tests
    steuerbaren fall.import_bericht statt echt aus einem PostgreSQL-Schema zu lesen."""
    fall.import_aufrufe.append(schema_name)
    return fall.import_bericht


# TestCsrfSchutz weiter unten braucht bewusst den UNVERÄNDERTEN Flask-Test-Client zurück
# (statt des _CsrfTestClient direkt unten), um den CSRF-Mechanismus selbst zu prüfen -
# siehe dortiger Docstring. app.test_client_class ist standardmäßig None (Flask
# verwendet dann intern FlaskClient) - hier deshalb explizit importiert statt vom
# (noch ungesetzten) Attribut abgeleitet.
class _CsrfTestClient(FlaskClient):
    """Test-Client, der jeder POST-Anfrage automatisch ein gültiges CSRF-Token beilegt
    (siehe app_web_basis._csrf_pruefen/_csrf_token) - genau wie es ein echter Browser hätte,
    der zuvor die Seite mit dem jeweiligen Formular aufgerufen und dessen verstecktes
    csrf_token-Feld übernommen hätte. Ohne das müssten alle ~30 POST-Testaufrufe in
    dieser Datei einzeln um dieses rein technische Feld ergänzt werden, obwohl sie
    eigentlich die FACHLICHE Formularlogik prüfen sollen. Der CSRF-Mechanismus selbst
    (Ablehnung OHNE oder mit FALSCHEM Token) wird unabhängig davon in
    TestCsrfSchutz weiter unten geprüft - dort bewusst OHNE diesen Test-Client."""

    def post(self, *args, **kwargs):
        with self.session_transaction() as sess:
            token = sess.get("csrf_token")
            if not token:
                token = secrets.token_urlsafe(32)
                sess["csrf_token"] = token
            # Der Termin des Formulars: wie das Token das versteckte Feld einer eben
            # geladenen Seite. Tests zu einem anderen oder fehlenden Termin geben ihn an (None lässt ihn weg).
            zusatz = {"csrf_token": token, "termin": sess.get("schema_name", "")}
        daten = kwargs.get("data")
        if daten is None or isinstance(daten, dict):
            daten = {**zusatz, **(daten or {})}
            kwargs["data"] = _mit_id({name: wert for name, wert in daten.items() if wert is not None}, args)
        return super().post(*args, **kwargs)


def _mit_id(daten: dict, args: tuple) -> dict:
    """Seite je Teilnehmer: Die Tests schreiben die Felder des einen Starts ohne seine ID (suche_Flächensuche, dq). Stammt das
    übrige Formular von der geladenen Seite, bekommen sie hier die ID wie dort. Sonst bleibt es ein Formular mit den alten
    Namen, das die Web-Version weiter annimmt (app_web_regeln._einzelseite_altes_formular)."""
    treffer = re.fullmatch(r"/teilnehmer/(\d+)", unquote(urlsplit(args[0]).path)) if args and isinstance(args[0], str) else None
    if treffer is None or f"geladen_{treffer[1]}" not in daten:
        return daten
    kurz = re.compile(r"dq|dq_grund|abbruch|(suche|anzeige)_[^\W\d_]+")
    return {**{n: w for n, w in daten.items() if not kurz.fullmatch(n)},
            **{f"{n}_{treffer[1]}": w for n, w in daten.items() if kurz.fullmatch(n)}}


class _AppWebTestBasis(unittest.TestCase):
    """Gemeinsames setUp/tearDown/_anmelden für TestAppWeb UND TestCsrfSchutz weiter
    unten (Testdatenbank, gemockte PostgreSQL-Klebefunktionen, Login-Hilfsfunktion) -
    OHNE eigene test_*-Methoden, damit TestCsrfSchutz nicht versehentlich die komplette
    fachliche Testsuite von TestAppWeb mit dem dortigen, CSRF-Token automatisch
    beilegenden Test-Client noch einmal mitlaufen lässt (siehe dortiger Docstring: dort
    ist genau das ja erwünscht, hier hingegen nicht)."""

    def setUp(self):
        fd, self.pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.pfad)
        self.conn = db.init_db(self.pfad)
        # web_benutzer existiert normalerweise erst nach verbinde_postgres_server() (hier
        # gemockt) - für die Konten-Tests hier einmalig von Hand in derselben
        # SQLite-Testdatei anlegen. Dieselbe Tabellendefinition wie db._WEB_BENUTZER_SCHEMA,
        # nur ohne das "public."-Präfix (SQLite kennt - anders als PostgreSQL - kein
        # gleichnamiges Schema/keine gleichnamige Datenbank "public").
        self.conn.execute(db._WEB_BENUTZER_SCHEMA.replace("public.web_benutzer", "web_benutzer"))
        # Derselbe zusätzliche Unique-Index wie in verbinde_postgres_server() (siehe dort
        # und db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER) - ohne ihn würde die
        # Nebenläufigkeits-Absicherung gegen unterschiedlich geschriebene Benutzernamen in
        # dieser SQLite-Testdatei gar nicht mitgeprüft.
        self.conn.execute(db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER)
        # Wer hat wann eingetragen (UX-Test Web 19.11.2026, B6): im Web legt oeffne_termin_postgres die
        # Tabelle an, das hier ersetzt wird - deshalb wie web_benutzer von Hand.
        self.conn.execute(db._WEB_AENDERUNGEN_SCHEMA)
        self.conn.execute(db._WEB_BESTAETIGUNGEN_SCHEMA)

        # Von den Tests steuerbare "aktuell veröffentlichte Termine" für termin_waehlen()
        # - Standard: genau ein Termin (passend zu _TEST_SCHEMA), damit die Auswahl wie
        # bisher automatisch übersprungen wird und bestehende Tests unverändert bis zur
        # Teilnehmerliste durchlaufen.
        self.termine = [_termin_info(_TEST_SCHEMA)]

        # Von den Tests steuerbarer Rückgabewert/Protokoll für die neuen
        # Veröffentlichen/Zurückholen/Löschen-Routen (siehe _fake_*-Funktionen oben).
        self.export_ergebnis = _termin_info(_TEST_SCHEMA, verein="Testverein", anzahl_teilnehmer=3)
        self.export_aufrufe = []
        self.import_bericht = db.ImportBericht(
            aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[]
        )
        self.import_aufrufe = []
        self.geloeschte_termine = []

        self._patches = [
            patch_db("verbinde_postgres_server", lambda dsn, password=None: _NichtSchliessendeVerbindung(self.conn)),
            patch_db("oeffne_termin_postgres", _fake_oeffne_termin),
            patch_db("liste_termine_postgres", lambda conn: self.termine),
            patch_db("_setze_termin_suchpfad", _fake_setze_termin_suchpfad),
            patch_db("loesche_termin_postgres", lambda conn, schema_name: _fake_loesche_termin(self, conn, schema_name)),
            patch_db("exportiere_termin_nach_postgres", lambda sqlite_conn, postgres_conn, upload_kennung=None: _fake_exportiere_termin(self, sqlite_conn, postgres_conn, upload_kennung)),
            patch_db("importiere_ergebnisse_aus_postgres", lambda postgres_conn, schema_name, sqlite_conn: _fake_importiere_ergebnisse(self, postgres_conn, schema_name, sqlite_conn)),
        ]
        for p in self._patches:
            p.start()

        self._alter_einrichtungs_code = app_web.app.config.get("SHS_ADMIN_SETUP_CODE")
        app_web.app.config.update(
            TESTING=True, SHS_POSTGRES_DSN="postgresql://test-dsn", SHS_ADMIN_SETUP_CODE=_EINRICHTUNGS_CODE,
        )
        # _CsrfTestClient statt des normalen Test-Clients - siehe dortiger Docstring:
        # ergänzt jede POST-Anfrage automatisch um ein gültiges CSRF-Token, damit diese
        # Tests weiterhin die fachliche Formularlogik prüfen, ohne an der (separat
        # geprüften) CSRF-Absicherung zu scheitern.
        app_web.app.test_client_class = _CsrfTestClient
        self.client = app_web.app.test_client()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        app_web.app.config["SHS_ADMIN_SETUP_CODE"] = self._alter_einrichtungs_code
        self.conn.close()
        if os.path.exists(self.pfad):
            os.remove(self.pfad)

    def _anmelden(self, benutzername=_ADMIN_NAME, passwort=_ADMIN_PASSWORT):
        """Richtet bei Bedarf den ersten Administrator ein (siehe _ersteinrichtung) und
        meldet ihn an - mit dem Standard-self.termine (genau ein Termin) landet man damit
        direkt auf der Teilnehmerliste, wie es die bestehenden Tests unten erwarten."""
        return self.client.post(
            "/",
            data={
                "benutzername": benutzername, "passwort": passwort, "passwort_wiederholung": passwort,
                "einrichtungs_code": _EINRICHTUNGS_CODE,
            },
            follow_redirects=True,
        )


class TestAppWeb(_AppWebTestBasis):
    # --- Ersteinrichtung ---------------------------------------------------------

    def test_ersteinrichtung_wird_angezeigt_wenn_kein_admin_existiert(self):
        antwort = self.client.get("/")
        self.assertIn("Ersteinrichtung".encode(), antwort.data)

    def test_ersteinrichtung_legt_admin_an_und_meldet_direkt_an(self):
        antwort = self._anmelden()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Teilnehmer".encode(), antwort.data)
        self.assertTrue(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_lehnt_zu_kurzes_passwort_ab(self):
        antwort = self.client.post(
            "/", data={
                "benutzername": _ADMIN_NAME, "passwort": "kurz", "passwort_wiederholung": "kurz",
                "einrichtungs_code": _EINRICHTUNGS_CODE,
            }
        )
        self.assertIn("mindestens 8 Zeichen".encode(), antwort.data)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_lehnt_unterschiedliche_passwoerter_ab(self):
        antwort = self.client.post(
            "/",
            data={
                "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT, "passwort_wiederholung": "anders123",
                "einrichtungs_code": _EINRICHTUNGS_CODE,
            },
        )
        self.assertIn("stimmen nicht überein".encode(), antwort.data)
        self.assertFalse(db.gibt_es_admin(self.conn))

    # Codeprüfung 22.09., G1: Ersteinrichtung nur mit dem Einrichtungs-Code aus
    # SHS_ADMIN_SETUP_CODE (hier über app.config gesetzt, siehe setUp).

    def _ersteinrichtung_mit_code(self, code):
        daten = {"benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT, "passwort_wiederholung": _ADMIN_PASSWORT}
        if code is not None:
            daten["einrichtungs_code"] = code
        return self.client.post("/", data=daten)

    def test_ersteinrichtung_mit_falschem_code_legt_keinen_admin_an(self):
        antwort = self._ersteinrichtung_mit_code("falscher-code")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Einrichtungs-Code ist falsch".encode(), antwort.data)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_ohne_code_feld_legt_keinen_admin_an(self):
        antwort = self._ersteinrichtung_mit_code(None)
        self.assertIn("Einrichtungs-Code ist falsch".encode(), antwort.data)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_mit_nicht_ascii_code_liefert_fehler_statt_absturz(self):
        # secrets.compare_digest wirft bei str mit Nicht-ASCII-Zeichen einen TypeError -
        # deshalb vergleicht login() Bytes (siehe dortiger Kommentar).
        antwort = self._ersteinrichtung_mit_code("Prüfung-ä")
        self.assertEqual(antwort.status_code, 200)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_mit_richtigem_code_legt_admin_an(self):
        antwort = self._ersteinrichtung_mit_code(_EINRICHTUNGS_CODE)
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(db.gibt_es_admin(self.conn))

    def test_ersteinrichtung_ohne_konfigurierten_code_wird_verweigert(self):
        for nicht_konfiguriert in ("", None):
            with self.subTest(code=nicht_konfiguriert):
                app_web.app.config["SHS_ADMIN_SETUP_CODE"] = nicht_konfiguriert
                seite = self.client.get("/")
                self.assertIn("Ersteinrichtung ist gesperrt".encode(), seite.data)
                self.assertNotIn(b'name="benutzername"', seite.data)
                # Auch ein leer mitgeschickter Code darf gegen einen leeren
                # "konfigurierten" Code NICHT als Treffer durchgehen.
                antwort = self._ersteinrichtung_mit_code("")
                self.assertIn("Ersteinrichtung ist gesperrt".encode(), antwort.data)
                self.assertFalse(db.gibt_es_admin(self.conn))

    def test_normaler_login_erscheint_sobald_admin_existiert(self):
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.get("/")
        self.assertNotIn("Ersteinrichtung".encode(), antwort.data)
        self.assertIn("Benutzername".encode(), antwort.data)

    # --- Login ---------------------------------------------------------------

    def test_login_mit_falschem_passwort_zeigt_fehler(self):
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.post("/", data={"benutzername": _ADMIN_NAME, "passwort": "falsches_passwort"})
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("falsch".encode(), antwort.data)

    def test_login_mit_unbekanntem_benutzer_zeigt_denselben_fehler(self):
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.post("/", data={"benutzername": "gibtsnicht", "passwort": "irgendwas123"})
        self.assertIn("falsch".encode(), antwort.data)

    def test_login_ignoriert_gross_und_kleinschreibung_beim_benutzernamen(self):
        # Praxisfall (siehe db.pruefe_login): ein Konto wurde z. B. als "chef" angelegt,
        # beim Anmelden - insbesondere auf Mobilgeräten mit automatischer
        # Groß-/Kleinschreibung des ersten Buchstabens - wird aber "Chef" eingegeben.
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.post(
            "/",
            data={"benutzername": _ADMIN_NAME.upper(), "passwort": _ADMIN_PASSWORT},
            follow_redirects=True,
        )
        self.assertNotIn("falsch".encode(), antwort.data)
        self.assertIn("Teilnehmer".encode(), antwort.data)

    def test_login_ruft_check_password_hash_auch_bei_unbekanntem_benutzernamen_auf(self):
        """QS-Fund 21.09. (Timing-Seitenkanal): db.pruefe_login() rief
        check_password_hash() (teures PBKDF2) früher NUR bei bekanntem Benutzernamen
        auf - bei unbekanntem Benutzernamen kam der Funktionsaufruf gar nicht erst
        zustande, die Antwortzeit unterschied sich dadurch messbar. Prüft hier direkt
        (statt über eine im CI unzuverlässige Zeitmessung), dass jetzt in BEIDEN Fällen
        genau einmal check_password_hash() aufgerufen wird - bei unbekanntem
        Benutzernamen gegen den in db._DUMMY_PASSWORT_HASH einmalig erzeugten
        Dummy-Hash."""
        self._anmelden()
        with patch("werkzeug.security.check_password_hash", return_value=False) as mock_check:
            self.assertIsNone(db.pruefe_login(self.conn, "gibtsnicht", "irgendwas123"))
            self.assertEqual(mock_check.call_count, 1)
            self.assertIsNone(db.pruefe_login(self.conn, _ADMIN_NAME, "falsches_passwort"))
            self.assertEqual(mock_check.call_count, 2)

    def test_teilnehmerliste_ohne_login_leitet_zum_login(self):
        antwort = self.client.get("/teilnehmer")
        self.assertEqual(antwort.status_code, 302)

    # --- UX-Test Web 19.11.2026: U4 (A2, A3, B1, F3) -----------------------------------

    def test_startseite_leitet_angemeldete_weiter(self):
        self._anmelden()  # genau ein Termin: der ist gewählt
        antwort = self.client.get("/")
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].endswith("/teilnehmer"), antwort.headers["Location"])
        with self.client.session_transaction() as sitzung:
            sitzung.pop("schema_name", None)
        antwort = self.client.get("/")
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("/termin-waehlen", antwort.headers["Location"])

    def test_startseite_zeigt_formular_bei_veralteter_sitzung(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"})
        db.benutzer_loeschen(self.conn, "helfer")
        antwort = self.client.get("/")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn('name="passwort"', antwort.data.decode())
        with self.client.session_transaction() as sitzung:
            self.assertNotIn("benutzername", sitzung)

    def test_startseite_mit_geloeschtem_termin_endet_bei_terminauswahl(self):
        self._anmelden()
        with self.client.session_transaction() as sitzung:
            sitzung["schema_name"] = "termin_gibt_es_nicht"
        original = db.oeffne_termin_postgres

        def oeffnen(conn, schema_name):
            if schema_name == "termin_gibt_es_nicht":
                raise RuntimeError("Schema fehlt")
            return original(conn, schema_name)

        # Kette: / -> /teilnehmer (veraltetes Schema wird entfernt) -> /termin-waehlen -> /teilnehmer
        # mit dem einzigen echten Termin; endet nach wenigen Schritten (keine Schleife).
        pfade = []
        with patch.object(db, "oeffne_termin_postgres", side_effect=oeffnen):
            adresse = "/"
            for _ in range(6):
                antwort = self.client.get(adresse)
                pfade.append(adresse)
                if antwort.status_code != 302:
                    break
                adresse = antwort.headers["Location"]
        self.assertEqual(antwort.status_code, 200, pfade)
        self.assertEqual(pfade, ["/", "/teilnehmer", "/termin-waehlen", "/teilnehmer"])

    def test_einziger_termin_laesst_sich_nicht_oeffnen(self):
        """Dann steht er mit einer Meldung in der Auswahl, statt dass die Seiten hin und her leiten."""
        self._anmelden()
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein")]
        with patch.object(db, "oeffne_termin_postgres", side_effect=RuntimeError("gestört")), \
                self.assertLogs(app_web.app.logger, "ERROR"):
            for antwort in (self.client.get("/teilnehmer", follow_redirects=True),
                            self.client.post("/termin-waehlen", data={"schema_name": _TEST_SCHEMA}, follow_redirects=True)):
                self.assertEqual((antwort.status_code, antwort.request.path), (200, "/termin-waehlen"))
                html = antwort.data.decode()
                self.assertIn("ließ sich nicht öffnen", html)
                self.assertIn('name="schema_name"', html)
        # Geht es wieder, führt die Auswahl wie sonst ohne Umweg zur Liste.
        antwort = self.client.get("/termin-waehlen", follow_redirects=True)
        self.assertEqual(antwort.request.path, "/teilnehmer")

    def test_terminauswahl_ohne_termin_knopf_nur_fuer_admins(self):
        self.termine = []
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        antwort = self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"},
                                   follow_redirects=True)
        html = antwort.data.decode()
        self.assertIn("kein Termin veröffentlicht", html)
        self.assertNotIn('<a class="knopf" href="/admin/termine">', html)
        for wort in ("sync_termin", "README", "Termine verwalten"):  # UX-Test 27.12.2026: damit kann ein Richter nichts anfangen
            self.assertNotIn(wort, html)

    def test_startseite_ohne_anmeldung_zeigt_formular(self):
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.get("/")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn('name="passwort"', antwort.data.decode())

    def test_navigation_termine_verwalten_eindeutig(self):
        self._anmelden()
        html = self.client.get("/teilnehmer").data.decode()
        self.assertIn(">Termine verwalten</a>", html)
        self.assertIn(">Termin wechseln</a>", html)
        self.assertNotIn(">Termine</a>", html)

    def test_meldung_nach_benutzer_anlegen(self):
        self._anmelden()
        antwort = self.client.post("/admin/benutzer", data={
            "benutzername": "helfer", "passwort": "helferpasswort",
            "passwort_wiederholung": "helferpasswort", "rolle": "eintragen"})
        self.assertEqual(antwort.status_code, 302)
        html = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Benutzer „helfer“ wurde angelegt.", html)
        # Kein beliebiger Text über die Adresse: nur existierende Konten werden gemeldet.
        html = self.client.get("/admin/benutzer?angelegt=gibtsnicht").data.decode()
        self.assertNotIn("wurde angelegt", html)

    def test_einrichtungs_code_ist_sichtbar(self):
        html = self.client.get("/").data.decode()
        self.assertRegex(html, r'<input type="text" id="einrichtungs_code"')
        self.assertIn('<input type="password" id="passwort"', html)

    def test_logout_per_get_meldet_nicht_ab(self):
        """S-6: Abmelden nur per POST mit CSRF-Token - ein GET (z. B. über ein Bild auf
        einer fremden Seite) beendet die Sitzung nicht."""
        self._anmelden()
        antwort = self.client.get("/logout")
        self.assertEqual(antwort.status_code, 405)
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)

    def test_abmelde_formular_mit_csrf_token(self):
        self._anmelden()
        seite = self.client.get("/teilnehmer").data.decode()
        self.assertRegex(
            seite,
            r'<form class="abmelden" method="post" action="/logout">\s*'
            r'<input type="hidden" name="csrf_token" value="[^"]+">',
        )

    def test_sicherheits_header_in_jeder_antwort(self):
        """S-6: Schutz-Header gegen Einbetten, MIME-Raten, Caching und fremde Skripte."""
        for antwort in (self.client.get("/"), self.client.get("/teilnehmer")):
            with self.subTest(pfad=antwort.request.path):
                self.assertEqual(antwort.headers["X-Frame-Options"], "DENY")
                self.assertEqual(antwort.headers["X-Content-Type-Options"], "nosniff")
                self.assertEqual(antwort.headers["Cache-Control"], "no-store")
                self.assertEqual(antwort.headers["Referrer-Policy"], "same-origin")
                csp = antwort.headers["Content-Security-Policy"]
                self.assertIn("frame-ancestors 'none'", csp)
                self.assertIn("script-src 'none'", csp)

    def test_logout_entfernt_session(self):
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.get("/teilnehmer")
        self.assertEqual(antwort.status_code, 302)

    # --- Termin-Auswahl --------------------------------------------------------

    def test_bei_einem_offenen_termin_wird_auswahl_uebersprungen(self):
        antwort = self._anmelden()  # self.termine hat genau einen Eintrag (Standard)
        self.assertIn("Teilnehmer".encode(), antwort.data)

    def test_bei_mehreren_terminen_wird_liste_gezeigt(self):
        self.termine = [
            _termin_info("termin_a", verein="Verein A"),
            _termin_info("termin_b", verein="Verein B"),
        ]
        antwort = self._anmelden()
        self.assertIn("Verein A".encode(), antwort.data)
        self.assertIn("Verein B".encode(), antwort.data)

    def test_terminauswahl_zeigt_datum_deutsch(self):
        # Marcos Wunsch 22.09.: Datum überall als TT.MM.JJJJ (Template-Filter "datum").
        self.termine = [
            _termin_info("termin_a", verein="Verein A", datum="2026-09-27"),
            _termin_info("termin_b", verein="Verein B"),
        ]
        antwort = self._anmelden()
        self.assertIn(b"27.09.2026", antwort.data)
        self.assertNotIn(b"2026-09-27", antwort.data)
        self.assertIn(b"ohne Datum", antwort.data)

    def test_gleiche_termine_sind_an_der_hochladezeit_unterscheidbar(self):
        """Marco 27.12.2026: Nach erneutem Veröffentlichen standen in „Termin wählen“ zwei gleiche Einträge."""
        gleich = {"verein": "Verein A", "ort": "Musterstadt", "datum": "2026-09-27", "anzahl_teilnehmer": 23}
        self.termine = [
            _termin_info("termin_2", erstellt_am=datetime(2026, 9, 26, 16, 5, tzinfo=timezone.utc), **gleich),
            _termin_info("termin_1", erstellt_am="2026-09-25T22:30:00+00:00", **gleich),
        ]
        auswahl = self._anmelden().get_data(as_text=True)
        verwalten = self.client.get("/admin/termine").get_data(as_text=True)
        for seite in (auswahl, verwalten):
            self.assertIn("hochgeladen am 26.09.2026 um 18:05 Uhr", seite)
            self.assertIn("hochgeladen am 26.09.2026 um 0:30 Uhr", seite)  # Tageswechsel in deutscher Zeit

    def test_hochladezeit_heute_und_ohne_zeitpunkt(self):
        text = app_web_basis._hochgeladen_text
        winter = datetime(2026, 12, 27, 8, 40, tzinfo=timezone.utc)
        self.assertEqual(text(winter, jetzt=winter), "hochgeladen heute um 9:40 Uhr")
        self.assertEqual(text("2026-12-27T08:40:00", jetzt=winter), "hochgeladen heute um 9:40 Uhr")
        # 23:30 UTC am 26.12. ist in Deutschland schon der 27.12.
        self.assertEqual(text("2026-12-26T23:30:00+00:00", jetzt=winter), "hochgeladen heute um 0:30 Uhr")
        self.assertEqual(text("2026-12-26T22:30:00+00:00", jetzt=winter), "hochgeladen am 26.12.2026 um 23:30 Uhr")
        self.assertEqual((text(None), text("kaputt")), ("", ""))
        self.termine = [_termin_info("termin_a", erstellt_am=None), _termin_info("termin_b", erstellt_am=None)]
        self.assertNotIn("hochgeladen", self._anmelden().get_data(as_text=True))

    def test_termin_auswahl_per_post_setzt_schema_und_leitet_weiter(self):
        self.termine = [
            _termin_info("termin_a", verein="Verein A"),
            _termin_info("termin_b", verein="Verein B"),
        ]
        self._anmelden()
        antwort = self.client.post("/termin-waehlen", data={"schema_name": "termin_b"}, follow_redirects=True)
        self.assertIn("Teilnehmer".encode(), antwort.data)

    def test_termin_auswahl_lehnt_unbekanntes_schema_ab(self):
        self.termine = [
            _termin_info("termin_a", verein="Verein A"),
            _termin_info("termin_b", verein="Verein B"),
        ]
        self._anmelden()
        antwort = self.client.post("/termin-waehlen", data={"schema_name": "nicht_offen"})
        self.assertEqual(antwort.status_code, 400)

    def test_ohne_offene_termine_zeigt_hinweis(self):
        self.termine = []
        antwort = self._anmelden()
        self.assertIn("kein Termin veröffentlicht".encode(), antwort.data)
        # Der Hinweis verweist auf Desktop und Web-Oberfläche, nicht nur auf das Kommandozeilenskript
        # (UX-Test Web 19.11.2026, A3: Admin bekommt zusätzlich den Knopf „Termine verwalten“).
        html = antwort.data.decode()
        self.assertIn("„Für die Richter veröffentlichen…“", html)
        self.assertIn('<a class="knopf" href="/admin/termine">Termine verwalten</a>', html)
        self.assertNotIn("sync_termin", html)

    def test_passwortfeld_hat_dieselbe_gestaltung_wie_textfelder(self):
        """Das Passwortfeld der Anmeldung war schmal und ungestaltet (offener Punkt 23.09.)."""
        antwort = self.client.get("/")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn(b"input[type=password]", antwort.data)

    def test_geloeschtes_termin_schema_leitet_sauber_zur_terminauswahl_um(self):
        """QS-Fund 21.09.: löschte ein Administrator einen Termin, während ein anderer
        Nutzer noch mit dessen schema_name in der Session unterwegs war, scheiterte der
        nächste Datenbankzugriff bisher mit einer unbehandelten Exception (rohe
        500-Fehlerseite) statt einer sauberen Weiterleitung zu '/termin-waehlen'.
        Simuliert das geänderte/gelöschte Schema hier, indem db.oeffne_termin_postgres()
        für diese eine Anfrage eine Exception wirft (im normalen Testaufbau ein No-Op,
        siehe _fake_oeffne_termin)."""
        self._anmelden()  # setzt session["schema_name"], self.termine hat 1 Eintrag
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)

        def _schema_existiert_nicht_mehr(conn, schema_name):
            raise Exception("Schema existiert nicht mehr (simuliert gelöscht)")

        with patch("db.oeffne_termin_postgres", _schema_existiert_nicht_mehr):
            antwort = self.client.get("/teilnehmer")
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("/termin-waehlen", antwort.headers["Location"])

        # Die veraltete Session-Auswahl wurde entfernt - ein normaler Folgeaufruf (ohne
        # die simulierte Exception) landet wieder sauber bei der Teilnehmerliste, statt
        # dauerhaft auf dem kaputten Schema hängenzubleiben.
        antwort2 = self.client.get("/teilnehmer", follow_redirects=True)
        self.assertEqual(antwort2.status_code, 200)
        self.assertIn("Teilnehmer".encode(), antwort2.data)

    # --- Benutzerverwaltung ------------------------------------------------------

    def test_nicht_admin_bekommt_403_bei_benutzerverwaltung(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"})
        antwort = self.client.get("/admin/benutzer")
        self.assertEqual(antwort.status_code, 403)

    def test_admin_kann_benutzer_anlegen(self):
        self._anmelden()
        antwort = self.client.post(
            "/admin/benutzer",
            data={
                "benutzername": "helfer", "passwort": "helferpasswort",
                "passwort_wiederholung": "helferpasswort", "rolle": "eintragen",
            },
            follow_redirects=True,
        )
        self.assertIn("helfer".encode(), antwort.data)
        konto = db.pruefe_login(self.conn, "helfer", "helferpasswort")
        self.assertEqual({k: konto[k] for k in ("benutzername", "ist_admin")}, {"benutzername": "helfer", "ist_admin": False})
        self.assertEqual(len(konto["kennung"]), 32)  # C-1: Konto-Kennung für die Session

    def test_admin_benutzeranlage_lehnt_doppelten_namen_ab(self):
        self._anmelden()
        antwort = self.client.post(
            "/admin/benutzer",
            data={
                "benutzername": _ADMIN_NAME, "passwort": "irgendein_passwort",
                "passwort_wiederholung": "irgendein_passwort", "rolle": "eintragen",
            },
        )
        self.assertIn("bereits vergeben".encode(), antwort.data)

    def test_admin_benutzeranlage_lehnt_doppelten_namen_unabhaengig_von_gross_kleinschreibung_ab(self):
        # Passend zum groß-/kleinschreibungsunabhängigen Login (siehe oben) darf auch
        # keine zweite, nur anders geschriebene Variante eines bestehenden Benutzernamens
        # angelegt werden können (z. B. "Chef" neben bereits vorhandenem "chef").
        self._anmelden()
        antwort = self.client.post(
            "/admin/benutzer",
            data={
                "benutzername": _ADMIN_NAME.upper(), "passwort": "irgendein_passwort",
                "passwort_wiederholung": "irgendein_passwort", "rolle": "eintragen",
            },
        )
        self.assertIn("bereits vergeben".encode(), antwort.data)

    def test_race_zwischen_vorabpruefung_und_insert_wird_ueber_datenbank_index_abgefangen(self):
        """QS-Fund (19./20.09.): die Vorab-Prüfung in admin_benutzer() (siehe oben) ist
        eine separate Python-Abfrage VOR dem eigentlichen INSERT - zwischen beiden bleibt
        theoretisch ein Zeitfenster für eine zweite, gleichzeitige Anfrage. Simuliert hier
        direkt, indem db.liste_benutzer() für die Vorab-Prüfung (nicht aber für den
        anschließenden Render-Aufruf) so getan wird, als gäbe es den Namen noch nicht -
        der INSERT selbst muss trotzdem am Unique-Index auf LOWER(benutzername)
        (db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER) scheitern und darf NICHT als rohe
        Server-Fehlerseite durchschlagen, sondern muss dieselbe verständliche Meldung wie
        beim normalen Duplikat zeigen."""
        self._anmelden()
        with patch("db.liste_benutzer", return_value=[]):
            antwort = self.client.post(
                "/admin/benutzer",
                data={
                    "benutzername": _ADMIN_NAME.upper(), "passwort": "irgendein_passwort",
                    "passwort_wiederholung": "irgendein_passwort", "rolle": "eintragen",
                },
            )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("bereits vergeben".encode(), antwort.data)
        # Es wurde tatsächlich kein zweites Konto angelegt.
        self.assertEqual(len(db.liste_benutzer(self.conn)), 1)

    def test_admin_kann_benutzer_loeschen(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self._benutzer_loeschen("helfer")
        self.assertIsNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))

    def _loeschseite(self, name: str) -> str:
        """Rückfrage „Benutzer löschen?“ zu diesem Konto."""
        return self.client.post("/admin/benutzer/loeschen", data={"benutzername": name}).data.decode()

    def _endgueltig(self, seite: str, pfad: str = "/admin/benutzer/loeschen"):
        """Schickt die gezeigte Rückfrage mit „Endgültig löschen“ ab."""
        return self.client.post(pfad, data={**_FormularLeser_daten(seite), "bestaetigt": "1"}, follow_redirects=True)

    def _benutzer_loeschen(self, name: str) -> str:
        return self._endgueltig(self._loeschseite(name)).data.decode()

    def test_loeschen_ist_an_das_angezeigte_konto_gebunden(self):
        """Hat sich das Konto seit der Rückfrage geändert, fragt die Seite neu, statt zu löschen."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        seite = self._loeschseite("helfer")
        self.conn.execute("UPDATE web_benutzer SET ist_admin = 1 WHERE benutzername = ?", ("helfer",))
        self.conn.commit()
        neu = self._endgueltig(seite).data.decode()
        self.assertIsNotNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        self.assertIn("<strong>helfer</strong> (Administrator)", neu)
        self.assertIn("Es wurde nichts gelöscht", neu)
        # Konto gleichen Namens neu angelegt
        self.conn.execute("UPDATE web_benutzer SET erstellt_am = ? WHERE benutzername = ?", ("2027-01-01T00:00:00+00:00", "helfer"))
        self.conn.commit()
        neu = self._endgueltig(neu).data.decode()
        self.assertIsNotNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        # Bestätigung ganz ohne Angabe, welches Konto gezeigt wurde
        self.client.post("/admin/benutzer/loeschen", data={"benutzername": "helfer", "bestaetigt": "1"})
        self.assertIsNotNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        self.assertIn("Benutzer „helfer“ wurde gelöscht.", self._endgueltig(neu).data.decode())
        self.assertIsNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        self.assertIn("Dieses Konto gibt es nicht mehr.", self._endgueltig(neu).data.decode())

    def test_konten_mit_schraegstrich_und_punkten_sind_loeschbar(self):
        self._anmelden()
        for name in ("a/b", ".", "..", "../termine", "a?b#c%2F", "<b>&"):
            with self.subTest(name=name):
                db.benutzer_anlegen(self.conn, name, "helferpasswort")
                liste = self.client.get("/admin/benutzer").data.decode()
                self.assertIn(f'<input type="hidden" name="benutzername" value="{escape(name)}">', liste)
                self.assertIn(f"Benutzer „{escape(name)}“ wurde gelöscht.", self._benutzer_loeschen(name))
                self.assertIsNone(db.pruefe_login(self.conn, name, "helferpasswort"))
        self.assertEqual(self.client.post("/admin/benutzer/helfer/loeschen").status_code, 404)  # alte Adresse

    def test_loeschmeldungen_je_seite_und_fehler_nie_gruen(self):
        self._anmelden()
        # Die Meldung zum Konto wartet noch, während die Seite „Termine verwalten“ aufgerufen wird.
        self.client.post("/admin/benutzer/loeschen", data={"benutzername": _ADMIN_NAME})
        self.assertNotIn("nicht gelöscht", self.client.get("/admin/termine").data.decode())
        seite = self.client.get("/admin/benutzer").data.decode()
        self.assertRegex(seite, r'<div class="fehler" role="alert">Benutzer „chef“ wurde nicht gelöscht')
        with self.client.session_transaction() as sitzung:
            sitzung[app_web_verwaltung._LOESCHMELDUNG_TERMIN] = ["Der Termin wurde nicht gelöscht.", True]
        seite = self.client.get("/admin/termine").data.decode()
        self.assertIn('<div class="fehler" role="alert">Der Termin wurde nicht gelöscht.</div>', seite)
        self.assertNotIn("karte-erfolg", seite.split("<main")[1])

    def test_letzter_admin_kann_sich_nicht_selbst_loeschen(self):
        self._anmelden()
        for daten in ({}, {"bestaetigt": "1"}):
            html = self.client.post("/admin/benutzer/loeschen", data={"benutzername": _ADMIN_NAME, **daten},
                                    follow_redirects=True).data.decode()
            self.assertIsNotNone(db.pruefe_login(self.conn, _ADMIN_NAME, _ADMIN_PASSWORT))
            self.assertIn(f"Benutzer „{_ADMIN_NAME}“ wurde nicht gelöscht: Das ist der letzte Administrator.", html)
        # Auch wenn die anderen Administratoren erst zwischen Anzeigen und Löschen verschwinden (ValueError, siehe db.py).
        db.benutzer_anlegen(self.conn, "zweite.leitung", "leitungspasswort", ist_admin=True)
        with patch.object(db, "benutzer_loeschen", side_effect=ValueError("letzter Administrator")):
            html = self._benutzer_loeschen(_ADMIN_NAME)
        self.assertIn("wurde nicht gelöscht: Das ist der letzte Administrator.", html)

    def test_benutzer_loeschen_fragt_erst_nach(self):
        """UX-Test Web 25.12.2026: ein POST ohne Bestätigung zeigt nur die Rückfrage und löscht nichts."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        for daten in ({}, {"bestaetigt": ""}, {"bestaetigt": "0"}):
            antwort = self.client.post("/admin/benutzer/loeschen", data={"benutzername": "helfer", **daten})
            self.assertEqual(antwort.status_code, 200)
            self.assertIsNotNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        html = antwort.data.decode()
        self.assertIn("<h1>Benutzer löschen?</h1>", html)
        self.assertIn("<strong>helfer</strong> (Nur Eintragen)", html)
        self.assertIn("Dieses Konto kann sich danach nicht mehr anmelden.", html)
        self.assertNotIn("dein eigenes Konto", html)
        self.assertLess(html.index(">Abbrechen</a>"), html.index(">Endgültig löschen</button>"))
        self.assertNotIn("Es wurde nichts gelöscht", html)  # nur nach einer Änderung
        html = self._endgueltig(html).data.decode()
        self.assertIsNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        self.assertIn("Benutzer „helfer“ wurde gelöscht.", html)
        self.assertNotIn("wurde gelöscht", self.client.get("/admin/benutzer").data.decode())  # nur einmal
        # inzwischen schon gelöscht: zurück zur Liste, kein Fehler
        self.assertEqual(self.client.post("/admin/benutzer/loeschen", data={"benutzername": "helfer"}).status_code, 302)

    def test_eigenes_konto_loeschen_warnt_und_meldet_ab(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "zweite.leitung", "leitungspasswort", ist_admin=True)
        seite = self._loeschseite(_ADMIN_NAME)
        self.assertIn("Das ist dein eigenes Konto. Du wirst sofort abgemeldet.", seite)
        self.assertIn("Anmelden</h1>", self._endgueltig(seite).data.decode())
        self.assertEqual([b["benutzername"] for b in db.liste_benutzer(self.conn)], ["zweite.leitung"])

    def test_loeschen_beide_schritte_nur_fuer_admin_und_mit_token(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        pfade = ("/admin/benutzer/loeschen", f"/admin/termine/{_TEST_SCHEMA}/loeschen")
        schritte = ({"benutzername": "helfer"}, {"benutzername": "helfer", "bestaetigt": "1"})
        for pfad in pfade:
            for daten in schritte:
                for token in (None, "anderes"):  # None lässt das Feld weg
                    self.assertEqual(self.client.post(pfad, data={**daten, "csrf_token": token}).status_code, 403, pfad)
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"})
        for pfad in pfade:
            for daten in schritte:
                self.assertEqual(self.client.post(pfad, data=daten).status_code, 403, pfad)
        self.assertIsNotNone(db.pruefe_login(self.conn, "helfer", "helferpasswort"))
        self.assertEqual(self.geloeschte_termine, [])

    def test_geloeschtes_konto_wird_bei_naechster_anfrage_ausgeloggt(self):
        """QS-Fund 21.09.: _login_erforderlich/_admin_erforderlich/_termin_erforderlich
        prüften bisher nur den in der Session hinterlegten Stand, nie den aktuellen
        Datenbankstand - löschte ein Administrator währenddessen das Konto eines
        anderen angemeldeten Nutzers, blieb dessen Session bis zum Abmelden/
        Sitzungsablauf voll nutzbar. Simuliert hier: "helfer" ist angemeldet, ein
        (anderer) Administrator löscht sein Konto direkt in der Datenbank - der nächste
        Aufruf von "helfer" muss zum Login zurückschicken UND die Session tatsächlich
        geleert haben (nicht nur einmalig abweisen)."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post(
            "/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True
        )
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)

        db.benutzer_loeschen(self.conn, "helfer")

        antwort = self.client.get("/teilnehmer", follow_redirects=True)
        self.assertIn("Benutzername".encode(), antwort.data)  # zurück auf der Login-Seite
        # Die Session wurde wirklich geleert (session.clear()), nicht nur diese eine
        # Anfrage abgewiesen - auch admin-geschützte Bereiche sind jetzt wieder zu.
        self.assertEqual(self.client.get("/admin/benutzer").status_code, 302)

    def test_altes_cookie_gilt_nicht_fuer_neu_angelegtes_konto_gleichen_namens(self):
        """Sicherheitsprüfung 03.10.2026, C-1 (Codex-Nachweis): Konto "helfer" wird
        gelöscht und unter demselben Namen als ADMIN neu angelegt - das alte Cookie darf
        weder das neue Konto noch Admin-Rechte bekommen."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post(
            "/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True
        )
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)

        db.benutzer_loeschen(self.conn, "helfer")
        db.benutzer_anlegen(self.conn, "helfer", "ganz-neues-passwort", ist_admin=True)

        self.assertEqual(self.client.get("/admin/benutzer").status_code, 302)
        self.assertEqual(self.client.get("/teilnehmer").status_code, 302)

    def test_platzhalter_und_zu_kurze_geheimnisse_werden_abgelehnt(self):
        """Sicherheitsprüfung 03.10.2026, S-2: Werte aus .env.example bzw. zu kurze Werte
        verhindern den Start; leer bleibt erlaubt."""
        pruefe = app_web_basis.pruefe_web_geheimnisse
        pruefe("", "")
        pruefe("a" * 64, "b" * 16)
        for schluessel, code in (
            ("bitte-hier-einen-erzeugten-schluessel-eintragen", ""),
            ("zu-kurz", ""),
            ("a" * 64, "bitte-hier-einen-erzeugten-code-eintragen"),
            ("a" * 64, "kurz"),
        ):
            with self.subTest(schluessel=schluessel, code=code):
                with self.assertRaises(RuntimeError):
                    pruefe(schluessel, code)

    def test_geheimnis_wird_aus_secret_datei_gelesen(self):
        """Sicherheitshinweis H-3 (05.10.2026): <NAME>_FILE hat Vorrang vor <NAME>,
        Leerraum am Rand (Zeilenumbruch am Dateiende) wird entfernt."""
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "geheimnis.txt")
            with open(pfad, "w", encoding="utf-8") as datei:
                datei.write("  aus-der-datei\r\n")
            with patch.dict(os.environ, {"SHS_TEST_GEHEIMNIS_FILE": pfad, "SHS_TEST_GEHEIMNIS": "aus-env"}):
                self.assertEqual(app_web_basis.geheimnis_lesen("SHS_TEST_GEHEIMNIS"), "aus-der-datei")

    def test_geheimnis_ohne_datei_kommt_aus_der_umgebung(self):
        with patch.dict(os.environ, {"SHS_TEST_GEHEIMNIS": " aus-env \n"}):
            os.environ.pop("SHS_TEST_GEHEIMNIS_FILE", None)
            self.assertEqual(app_web_basis.geheimnis_lesen("SHS_TEST_GEHEIMNIS"), "aus-env")
        with patch.dict(os.environ, {}):
            os.environ.pop("SHS_TEST_GEHEIMNIS", None)
            os.environ.pop("SHS_TEST_GEHEIMNIS_FILE", None)
            self.assertEqual(app_web_basis.geheimnis_lesen("SHS_TEST_GEHEIMNIS"), "")

    def test_nicht_lesbare_secret_datei_bricht_mit_klarer_meldung_ab(self):
        """Ist <NAME>_FILE gesetzt, die Datei aber nicht lesbar, darf die Web-Version nicht
        still ohne Geheimnis (z. B. mit zufälligem Schlüssel oder gesperrter
        Ersteinrichtung) weiterlaufen."""
        with tempfile.TemporaryDirectory() as ordner:
            fehlt = os.path.join(ordner, "fehlt.txt")
            with patch.dict(os.environ, {"SHS_TEST_GEHEIMNIS_FILE": fehlt, "SHS_TEST_GEHEIMNIS": "aus-env"}):
                with self.assertRaises(RuntimeError) as kontext:
                    app_web_basis.geheimnis_lesen("SHS_TEST_GEHEIMNIS")
        self.assertIn("SHS_TEST_GEHEIMNIS_FILE", str(kontext.exception))
        self.assertIn("nicht lesbar", str(kontext.exception))

    def test_leere_secret_datei_bricht_mit_klarer_meldung_ab(self):
        """Verifikation 05.10.2026: Eine leere Datei (z. B. weil der Befehl zum Erzeugen
        nichts ausgegeben hat) darf nicht als "nicht gesetzt" durchgehen."""
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "leer.txt")
            with open(pfad, "w", encoding="utf-8") as datei:
                datei.write(" \n")
            with patch.dict(os.environ, {"SHS_TEST_GEHEIMNIS_FILE": pfad}):
                with self.assertRaises(RuntimeError) as kontext:
                    app_web_basis.geheimnis_lesen("SHS_TEST_GEHEIMNIS")
        self.assertIn("ist leer", str(kontext.exception))

    def test_db_passwort_wird_getrennt_an_die_verbindung_gereicht(self):
        """H-3: Das Passwort aus SHS_POSTGRES_PASSWORD(_FILE) geht getrennt vom DSN an
        db.verbinde_postgres_server; ohne Passwort wird None übergeben."""
        aufrufe = []

        def verbinden(dsn, password=None):
            aufrufe.append((dsn, password))
            return _NichtSchliessendeVerbindung(self.conn)

        for passwort, erwartet in (("p@ss/wort", "p@ss/wort"), ("", None)):
            with self.subTest(passwort=passwort):
                aufrufe.clear()
                with patch.dict(app_web.app.config, {"SHS_POSTGRES_PASSWORD": passwort}), patch(
                    "db.verbinde_postgres_server", verbinden
                ):
                    with app_web.app.app_context():
                        app_web_basis._postgres_verbindung()
                self.assertEqual(aufrufe, [(app_web.app.config["SHS_POSTGRES_DSN"], erwartet)])

    def test_rollenaenderung_wird_ohne_neuanmeldung_uebernommen(self):
        """Teil desselben Fixes: _aktueller_benutzer_oder_redirect() aktualisiert
        session["ist_admin"] bei JEDER Anfrage neu aus der Datenbank - ein
        zwischenzeitlich auf die Rolle "Eintragen" zurückgestuftes Konto verliert damit
        seine Admin-Rechte, ohne sich neu anmelden zu müssen (und ohne dass die stale
        Session weiterhin Admin-Zugriff gewähren würde)."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort", ist_admin=True)
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"})
        self.assertEqual(self.client.get("/admin/benutzer").status_code, 200)

        self.conn.execute("UPDATE web_benutzer SET ist_admin = 0 WHERE benutzername = 'helfer'")
        self.conn.commit()

        self.assertEqual(self.client.get("/admin/benutzer").status_code, 403)

    # --- Teilnehmerliste ---------------------------------------------------------

    def test_teilnehmerliste_suche_nach_name_oder_hund(self):
        """Marco 10.11.2026: Suche ohne JavaScript (GET-Formular), Treffer nach Name oder Hund."""
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-09-19")
        for nr, (nach, hund) in enumerate([("Albers", "Aika"), ("Brandt", "Bruno <b>"), ("Claasen", "Cleo")], start=1):
            db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
                nachname=nach, vorname="A", rufname_hund=hund, art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
        self._anmelden()
        text = self.client.get("/teilnehmer").data.decode()
        self.assertIn("Albers, A", text)
        self.assertIn("Brandt, A", text)
        text = self.client.get("/teilnehmer?q=bruno").data.decode()
        self.assertIn("Brandt, A", text)
        self.assertNotIn("Albers, A", text)
        self.assertIn("1 von 3 Teilnehmern", text)
        text = self.client.get("/teilnehmer?q=ALB+a").data.decode()
        self.assertIn("Albers, A", text)
        self.assertNotIn("Claasen, A", text)
        # Eingabe wird maskiert zurückgegeben, nichts gefunden -> Hinweis
        text = self.client.get("/teilnehmer?q=%3Cscript%3E").data.decode()
        self.assertNotIn("<script>", text)
        self.assertIn("Kein Teilnehmer passt", text)

    def test_teilnehmerliste_zeigt_status_offen_und_fertig(self):
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-09-19")
        db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Offen", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        fertig_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Fertig", vorname="B", rufname_hund="Bello", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2,
        ))
        db.eintragen_ergebnis(self.conn, fertig_id, "Trümmerfeld", 50, 30)

        self._anmelden()
        antwort = self.client.get("/teilnehmer")
        text = antwort.data.decode()
        self.assertIn("Testverein", text)
        self.assertIn("Offen, A", text)
        self.assertIn("Fertig, B", text)
        self.assertIn("status-offen", text)
        self.assertIn("status-fertig", text)

    def test_teilnehmerliste_status_in_vier_stufen(self):
        # UX-Test Web 19.11.2026 (B2): vorher „bewertet“ auch bei Disqualifikation/Abbruch und
        # „offen“ trotz gespeicherter Disziplin beim Dreikampf.
        def dk(name, nummer):
            return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
                nachname=name, vorname="X", rufname_hund="Hund", art="DK", stufe=2, startnummer=nummer))
        offen = dk("Offen", 1)
        teilweise = dk("Teilweise", 2)
        db.eintragen_ergebnis(self.conn, teilweise, db.ALLE_DISZIPLINEN[0], 40, 30)
        fertig = dk("Fertig", 3)
        for disziplin in db.ALLE_DISZIPLINEN:
            db.eintragen_ergebnis(self.conn, fertig, disziplin, 40, 30)
        dq = dk("Dq", 4)
        for disziplin in db.ALLE_DISZIPLINEN:
            db.eintragen_ergebnis(self.conn, dq, disziplin, 40, 30)
        db.setze_ergebnis_status(self.conn, dq, True, False)
        abbruch = dk("Abbruch", 5)
        db.setze_ergebnis_status(self.conn, abbruch, False, True, abbruch_grund=next(iter(db.ABBRUCH_GRUENDE)))
        self._anmelden()
        html = self.client.get("/teilnehmer").data.decode()

        def status_von(tid):
            start = html.index(f'href="/teilnehmer/{tid}"')
            return re.search(r'<span class="status (status-\w+)">(?:<svg.*?</svg>)?([^<]*)</span>',
                             html[start:]).groups()

        self.assertEqual(status_von(offen), ("status-offen", "offen"))
        self.assertEqual(status_von(teilweise), ("status-teilweise", f"teilweise (1 von {len(db.ALLE_DISZIPLINEN)})"))
        # W20 (12/2026): „bewertet“ mit Summe, Abbruch mit Teilbewertung (hier ohne Punkte: 0)
        self.assertEqual(status_von(fertig), ("status-fertig", f"bewertet: {70 * len(db.ALLE_DISZIPLINEN)} Punkte"))
        self.assertEqual(status_von(dq), ("status-dq", "disqualifiziert"))
        self.assertEqual(status_von(abbruch), ("status-abbruch", "Abbruch: Teilbewertung 0 Punkte"))

    def test_listen_status_vorrang_und_fehlende_ergebniszeile(self):
        dk = {"art": "DK", "disziplin": None}
        self.assertEqual(app_web_regeln._listen_status(dk, {})["art"], "offen")
        spalten = db.DISZIPLIN_SPALTEN[db.ALLE_DISZIPLINEN[0]]
        teilpunkte = {spalten[0]: 40, spalten[1]: 30}
        # Abbruch geht vor „teilweise“, Disqualifiziert vor Abbruch.
        self.assertEqual(app_web_regeln._listen_status(dk, {**teilpunkte, "abbruch": 1})["art"], "abbruch")
        self.assertEqual(app_web_regeln._listen_status(dk, {**teilpunkte, "abbruch": 1, "disqualifiziert": 1})["art"], "dq")
        self.assertEqual(app_web_regeln._listen_status(dk, teilpunkte)["art"], "teilweise")

    def test_listen_status_angefangene_disziplin_ist_teilweise(self):
        # Marco nach der QS in U13: auch nur Suche (oder nur Anzeige) zählt als angefangen.
        such, anz = db.DISZIPLIN_SPALTEN["Flächensuche"]
        ed = {"art": "ED", "disziplin": "Flächensuche"}
        self.assertEqual(app_web_regeln._listen_status(ed, {such: 40}), {"text": "teilweise", "art": "teilweise"})
        self.assertEqual(app_web_regeln._listen_status(ed, {anz: 0})["art"], "teilweise")  # 0 ist ein Wert
        self.assertEqual(app_web_regeln._listen_status(ed, {such: None, anz: None})["art"], "offen")
        dk = {"art": "DK", "disziplin": None}
        halb = {db.DISZIPLIN_SPALTEN[d][0]: 10 for d in db.ALLE_DISZIPLINEN}
        self.assertEqual(app_web_regeln._listen_status(dk, halb)["text"], f"teilweise (0 von {len(db.ALLE_DISZIPLINEN)})")

    def test_teilnehmerliste_ed_vollstaendig_ist_bewertet(self):
        tid = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1))
        db.eintragen_ergebnis(self.conn, tid, "Flächensuche", 40, 30)
        self._anmelden()
        html = self.client.get("/teilnehmer").data.decode()
        self.assertNotIn('class="status status-teilweise"', html)
        self.assertIn("bewertet: 70 Punkte</span>", html)  # W20 (12/2026): mit der Summe

    def test_keine_teilnahme_fehlt_in_liste_und_erfassung_liefert_404(self):
        # Nutzerwunsch 02.10.2026: "keine Teilnahme" wird beim Veröffentlichen gar nicht
        # erst übertragen. Wer NACH dem Veröffentlichen markiert, muss neu veröffentlichen
        # (das Flag selbst wird nie übertragen) - dieser Filter ist nur eine zusätzliche
        # Absicherung für eine Web-Datenbank, die das Flag doch enthält.
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-09-19")
        db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Da", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        fehlt_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Fehlt", vorname="B", rufname_hund="Bello", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2,
        ))
        db.setze_keine_teilnahme(self.conn, fehlt_id, True)

        self._anmelden()
        text = self.client.get("/teilnehmer").data.decode()
        self.assertIn("Da, A", text)
        self.assertNotIn("Fehlt, B", text)
        self.assertEqual(self.client.get(f"/teilnehmer/{fehlt_id}").status_code, 404)

    # --- Ergebnis erfassen -------------------------------------------------------

    @staticmethod
    def _formularfeld(html: str, name: str) -> str:
        """Liest den value-Attributwert eines Formularfelds (Eingabe- oder verstecktes
        Feld) direkt aus dem gerenderten HTML - für die Lost-Update-/
        Validierungsfehler-Tests unten, die prüfen, was tatsächlich im wiederholt
        angezeigten Formular steht bzw. es als Formulardaten eines "geladenen" Richters
        weiterverwenden."""
        treffer = re.search(rf'name="{re.escape(name)}"[^>]*value="([^"]*)"', html)
        assert treffer, f"Feld {name} fehlt auf der Seite"
        return treffer.group(1)

    @classmethod
    def _formulardaten_aus_seite(cls, html: str, disziplinen, teilnehmer_id: int) -> dict:
        """Baut die Formulardaten nach, die ein Browser beim Absenden der Seite
        mitschicken würde - inklusive des versteckten Felds "geladen_<id>" (siehe
        templates/ergebnis_erfassen.html) -,
        basierend auf dem gerade per GET geladenen Formularstand. Simuliert damit einen
        Richter, der die Seite geladen hat und sie (ggf. mit ein paar geänderten
        Feldern) wieder abschickt. Die Namen der Punktefelder stehen wie in den übrigen Tests ohne ID da (siehe _mit_id)."""
        daten = {f"geladen_{teilnehmer_id}": cls._formularfeld(html, f"geladen_{teilnehmer_id}")}
        for disziplin in disziplinen:
            for prefix in ("suche_", "anzeige_"):
                daten[f"{prefix}{disziplin}"] = cls._formularfeld(html, f"{prefix}{disziplin}_{teilnehmer_id}")
        return daten

    def test_ergebnis_speichern_ed(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Flächensuche": "45", "anzeige_Flächensuche": "25"},
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertEqual(ergebnis["suche_flaechensuche"], 45)
        self.assertEqual(ergebnis["anzeige_flaechensuche"], 25)

    def test_einzelseite_bestaetigt_speichern_in_der_liste(self):
        # UX-Test Web 19.11.2026 (B2): nach dem Speichern eine sichtbare Bestätigung in der Liste.
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Flächensuche": "45", "anzeige_Flächensuche": "25"},
        )
        self.assertEqual(antwort.status_code, 302)
        self.assertIn(f"gespeichert={teilnehmer_id}", antwort.headers["Location"])
        self.assertIn("aenderung=1", antwort.headers["Location"])
        html = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn('role="status">Gespeichert: Start-Nr. 1, Muster, A.', html)  # W21: mit Start-Nr.

        # Zweites Absenden ohne Änderung (gleiche Werte als „geladen“): keine Änderung gemeldet.
        antwort = self.client.post(f"/teilnehmer/{teilnehmer_id}", data={
            "suche_Flächensuche": "45", "anzeige_Flächensuche": "25",
            "geladen_suche_Flächensuche": "45", "geladen_anzeige_Flächensuche": "25",
        })
        self.assertIn("aenderung=0", antwort.headers["Location"])
        html = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Keine Änderungen zu speichern (Start-Nr. 1, Muster, A).", html)

    def test_liste_ohne_oder_mit_ungueltiger_bestaetigung_zeigt_keine_meldung(self):
        db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        for adresse in ("/teilnehmer", "/teilnehmer?gespeichert=abc", "/teilnehmer?gespeichert=999999",
                        "/teilnehmer?gespeichert=99999999999999999999999", "/teilnehmer?gespeichert=-1"):
            antwort = self.client.get(adresse)
            self.assertEqual(antwort.status_code, 200, adresse)
            self.assertNotIn('karte-erfolg" role="status"', antwort.data.decode(), adresse)

    def test_liste_und_einzelseite_fuehren_zum_bewertungsbogen(self):
        # UX-Test Web 19.11.2026 (A1): der Bogen war nur über die Ergebnistabelle erreichbar.
        ed = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        dk = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="B", rufname_hund="Bello", art="DK", stufe=2, startnummer=2,
        ))
        self._anmelden()
        liste = self.client.get("/teilnehmer").data.decode()
        self.assertIn(f'href="/bewertungsbogen/{ed}/Fl%C3%A4chensuche?von=liste"', liste)
        self.assertEqual(liste.count(f"/bewertungsbogen/{dk}/"), len(db.ALLE_DISZIPLINEN))
        self.assertEqual(liste.count(f"/bewertungsbogen/{ed}/"), 1)

        seite = self.client.get(f"/teilnehmer/{dk}").data.decode()
        for disziplin in db.ALLE_DISZIPLINEN:
            self.assertIn(f'name="bogen" value="{disziplin}"', seite)
        # „Speichern“ steht vor den Bogen-Knöpfen (die Eingabetaste löst den ersten Absendeknopf aus).
        self.assertLess(seite.index(">Speichern</button>"), seite.index('name="bogen"'))

    def test_bogen_knopf_speichert_zuerst_und_oeffnet_den_bogen(self):
        dk = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="B", rufname_hund="Bello", art="DK", stufe=2, startnummer=2,
        ))
        self._anmelden()
        disziplin = db.ALLE_DISZIPLINEN[1]
        antwort = self.client.post(f"/teilnehmer/{dk}", data={
            f"suche_{disziplin}": "40", f"anzeige_{disziplin}": "30", "bogen": disziplin,
        })
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].startswith(f"/bewertungsbogen/{dk}/"))
        self.assertTrue(antwort.headers["Location"].endswith("?von=teilnehmer"), antwort.headers["Location"])
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        ergebnis = db.get_ergebnis(self.conn, dk)
        self.assertEqual((ergebnis[spalte_suche], ergebnis[spalte_anzeige]), (40, 30))
        self.assertEqual(self.client.get(antwort.headers["Location"]).status_code, 200)

    def test_bogen_knopf_mit_fremder_disziplin_fuehrt_zur_liste(self):
        ed = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        for fremd in ("Gebäudesuche", "//evil.example"):
            antwort = self.client.post(f"/teilnehmer/{ed}", data={"bogen": fremd})
            self.assertEqual(antwort.status_code, 302)
            self.assertTrue(antwort.headers["Location"].startswith("/teilnehmer?gespeichert="),
                            antwort.headers["Location"])

    def test_bogen_links_der_liste_gelten_fuer_rolle_eintragen(self):
        ed = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")  # Rolle „eintragen“ (kein Admin)
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)
        liste = self.client.get("/teilnehmer").data.decode()
        self.assertIn(f"/bewertungsbogen/{ed}/", liste)
        self.assertEqual(self.client.get(f"/bewertungsbogen/{ed}/Fl%C3%A4chensuche").status_code, 200)

    def test_bogen_knopf_bei_fehler_bleibt_auf_der_seite(self):
        ed = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))
        self._anmelden()
        antwort = self.client.post(f"/teilnehmer/{ed}", data={
            "suche_Flächensuche": "84", "anzeige_Flächensuche": "25", "bogen": "Flächensuche",
        })
        self.assertEqual(antwort.status_code, 200)
        self.assertIsNone((db.get_ergebnis(self.conn, ed) or {}).get("suche_flaechensuche"))

    # --- Disqualifiziert/Abbruch auf der Einzelseite (UX-Test Web 19.11.2026, D1) ---------

    def _ed_teilnehmer(self):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1,
        ))

    def test_einzelseite_zeigt_disqualifikation_und_abbruch(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        seite = self.client.get(f"/teilnehmer/{tid}").data.decode()
        self.assertIn(f'name="dq_{tid}" value="1"', seite)
        self.assertIn(f'<select id="abbruch" name="abbruch_{tid}">', seite)
        self.assertRegex(seite, r'name="geladen_\d+" value="[^"]*[|]0[|]"')
        for code in db.ABBRUCH_GRUENDE:
            self.assertIn(f'<option value="{code}"', seite)
        self.assertNotIn('value="ohne_grund"', seite)  # nur als Altdatum
        self.assertLess(seite.index(f'name="dq_{tid}"'), seite.index(">Speichern</button>"))

    def test_einzelseite_disqualifiziert_speichern(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "", "anzeige_Flächensuche": "",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|", "dq": "1",
        })
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("aenderung=1", antwort.headers["Location"])
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["disqualifiziert"])
        self.assertRegex(self.client.get(f"/teilnehmer/{tid}").data.decode(), r'name="geladen_\d+" value="[^"]*[|]1[|]"')

    def test_einzelseite_abbruch_mit_grund_und_teilbewertung(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        grund = next(iter(db.ABBRUCH_GRUENDE))
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|", "abbruch": grund,
        })
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["abbruch"])
        self.assertEqual(ergebnis["abbruch_grund"], grund)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (30, 20))

    def test_einzelseite_abbruch_ohne_grund_und_unbekannter_grund_abgelehnt(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        for abbruch, text in (("ohne_grund", "Ein Abbruch braucht einen Grund"),
                              ("gibtsnicht", "Unbekannter Abbruchgrund")):
            antwort = self.client.post(f"/teilnehmer/{tid}", data={
                "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
                "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
                "geladen_status": "0|", "abbruch": abbruch,
            })
            self.assertEqual(antwort.status_code, 200, abbruch)
            html = antwort.data.decode()
            self.assertIn(text, html)
            self.assertIn('value="30"', html)  # Eingaben bleiben stehen
            ergebnis = db.get_ergebnis(self.conn, tid) or {}  # nichts gespeichert
            self.assertIsNone(ergebnis.get("suche_flaechensuche"), abbruch)
            self.assertFalse(ergebnis.get("abbruch"), abbruch)

    def test_einzelseite_disqualifiziert_speichert_gueltige_punkte_mit(self):
        tid = self._ed_teilnehmer()
        db.eintragen_ergebnis(self.conn, tid, "Flächensuche", 40, 30)
        self._anmelden()
        daten = {
            "suche_Flächensuche": "84", "anzeige_Flächensuche": "30",
            "geladen_suche_Flächensuche": "40", "geladen_anzeige_Flächensuche": "30",
            "geladen_status": "0|", "dq": "1",
        }
        # Ein Wert über dem Höchstwert wird gemeldet; gespeichert ist dann nichts, auch nicht die DQ.
        antwort = self.client.post(f"/teilnehmer/{tid}", data=daten)
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn("Suchleistung Flächensuche: nur Werte von 0 bis 60 möglich.", html)
        self.assertNotIn("pointer-events: none", html)  # sonst ließe sich der Wert nicht berichtigen
        self.assertIn(f'name="dq_{tid}" value="1" checked', html)
        self.assertFalse(db.get_ergebnis(self.conn, tid)["disqualifiziert"])
        # Marco 23.12.2026 („Auch im Web mitspeichern“): gültige Punkte werden mitgespeichert.
        self.assertEqual(self.client.post(f"/teilnehmer/{tid}", data={**daten, "suche_Flächensuche": "48"}).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["disqualifiziert"])
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (48, 30))

    def test_einzelseite_status_konflikt_ueberschreibt_nicht(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        # Ein anderer Richter disqualifiziert, nachdem diese Seite mit „0|“ geladen wurde.
        db.setze_ergebnis_status(self.conn, tid, True, False)
        grund = next(iter(db.ABBRUCH_GRUENDE))
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|", "abbruch": grund,
        })
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", html)
        # Die Zeile ist inzwischen gesperrt: auch die Punkte aus dem alten Stand werden (wie in
        # der Tabelle) nicht geschrieben. Funktionstest 12/2026 (F1): der Hinweis nennt den neuen
        # Status, nicht (unveränderte) Punkte.
        self.assertIn("Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: disqualifiziert) - "
                      "deine Punkte (Flächensuche 30/20) wurden nicht gespeichert.", html)
        self.assertNotIn("Flächensuche wurde inzwischen von jemand anderem geändert", html)
        self.assertNotIn("Die übrigen Eingaben wurden gespeichert.", html)
        self.assertRegex(html, r'name="geladen_\d+" value="[^"]*[|]1[|]"')  # Seite zeigt den aktuellen Stand
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["disqualifiziert"])
        self.assertFalse(ergebnis["abbruch"])
        self.assertIsNone(ergebnis["suche_flaechensuche"])

    def test_einzelseite_status_konflikt_speichert_punkte_einer_ungesperrten_zeile(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        grund_fremd, grund_eigen = list(db.ABBRUCH_GRUENDE)[:2]
        db.setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund=grund_fremd)  # anderer Richter
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|", "abbruch": grund_eigen, "bogen": "Flächensuche",
        })
        self.assertEqual(antwort.status_code, 200)  # Konflikt: kein Weiterleiten zum Bogen
        html = antwort.data.decode()
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen", html)
        self.assertIn("Die übrigen Eingaben wurden gespeichert.", html)
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["abbruch_grund"], grund_fremd)  # nicht überschrieben
        # Abbruch mit Grund sperrt nicht: die Punkte sind eine eigene Einheit und gespeichert.
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (30, 20))

    def test_einzelseite_fremd_gesperrt_ohne_meldung_wenn_wert_schon_gleich(self):
        tid = self._ed_teilnehmer()
        db.eintragen_ergebnis(self.conn, tid, "Flächensuche", 30, 20)
        db.setze_ergebnis_status(self.conn, tid, True, False)  # anderer Richter, nach dem Laden
        self._anmelden()
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|",
        })
        self.assertEqual(antwort.status_code, 302)

    def test_einzelseite_unveraenderter_status_ueberschreibt_fremde_aenderung_nicht(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        db.setze_ergebnis_status(self.conn, tid, True, False)  # anderer Richter
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|",  # Status nicht angefasst
        })
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: disqualifiziert)",
                      antwort.data.decode())
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["disqualifiziert"])
        self.assertIsNone(ergebnis["suche_flaechensuche"])

    def test_einzelseite_dk_status_gilt_fuer_alle_disziplinen(self):
        dk = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="B", rufname_hund="Bello", art="DK", stufe=2, startnummer=2,
        ))
        self._anmelden()
        daten = {"geladen_status": "0|", "dq": "1"}
        for disziplin in db.ALLE_DISZIPLINEN:
            daten.update({f"suche_{disziplin}": "", f"anzeige_{disziplin}": "",
                          f"geladen_suche_{disziplin}": "", f"geladen_anzeige_{disziplin}": ""})
        self.assertEqual(self.client.post(f"/teilnehmer/{dk}", data=daten).status_code, 302)
        self.assertTrue(db.get_ergebnis(self.conn, dk)["disqualifiziert"])
        seite = self.client.get(f"/teilnehmer/{dk}").data.decode()
        self.assertEqual(seite.count(f'name="dq_{dk}"'), 1)
        self.assertIn("Aktuell gespeichert: disqualifiziert", seite)

    def test_einzelseite_kaputtes_statusfeld_ist_ein_konflikt(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "", "anzeige_Flächensuche": "",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "kaputt", "dq": "1",
        })
        self.assertEqual(antwort.status_code, 200)
        self.assertFalse((db.get_ergebnis(self.conn, tid) or {}).get("disqualifiziert"))
        # Die Seite nennt den gespeicherten Stand; noch einmal gespeichert gilt die Eingabe.
        antwort = self.client.post(f"/teilnehmer/{tid}", data=_FormularLeser_daten(antwort.data.decode()))
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(db.get_ergebnis(self.conn, tid)["disqualifiziert"])

    def test_einzelseite_fehler_behaelt_haken_und_auswahl(self):
        tid = self._ed_teilnehmer()
        self._anmelden()
        grund = next(iter(db.ABBRUCH_GRUENDE))
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "",  # unvollständig
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|", "abbruch": grund,
        })
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn(f'<option value="{grund}" selected>', html)
        self.assertRegex(html, r'name="geladen_\d+" value="[^"]*[|]0[|]"')
        self.assertFalse(db.get_ergebnis(self.conn, tid)["abbruch"])

    def test_einzelseite_ohne_statusfeld_laesst_status_unberuehrt(self):
        # Ältere Formulare/Skripte ohne geladen_status ändern Disqualifiziert/Abbruch nicht.
        tid = self._ed_teilnehmer()
        db.setze_ergebnis_status(self.conn, tid, True, False)
        self._anmelden()
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "30", "anzeige_Flächensuche": "20"})
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["disqualifiziert"])
        self.assertEqual(ergebnis["suche_flaechensuche"], 30)

    def test_einzelseite_bietet_ohne_grund_nur_bei_altdaten(self):
        tid = self._ed_teilnehmer()
        db.setze_ergebnis_status(self.conn, tid, False, True)  # Abbruch ohne Grund (Altdaten)
        self._anmelden()
        seite = self.client.get(f"/teilnehmer/{tid}").data.decode()
        self.assertIn('<option value="ohne_grund" selected>', seite)
        self.assertRegex(seite, r'name="geladen_\d+" value="[^"]*[|]0[|]ohne_grund"')
        # Unverändert speichern ist erlaubt (kein „braucht einen Grund“).
        antwort = self.client.post(f"/teilnehmer/{tid}", data={
            "suche_Flächensuche": "", "anzeige_Flächensuche": "",
            "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "",
            "geladen_status": "0|ohne_grund", "abbruch": "ohne_grund",
        })
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, tid)
        self.assertTrue(ergebnis["abbruch"])
        self.assertIsNone(ergebnis["abbruch_grund"])

    def test_ergebnis_dk_zeigt_alle_drei_disziplinen(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="B", rufname_hund="Bello", art="DK", stufe=2, startnummer=2,
        ))
        self._anmelden()
        antwort = self.client.get(f"/teilnehmer/{teilnehmer_id}")
        text = antwort.data.decode()
        for disziplin in db.ALLE_DISZIPLINEN:
            self.assertIn(disziplin, text)

    def test_ungueltiger_wert_wird_abgelehnt_und_nichts_gespeichert(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="C", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=3,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "999", "anzeige_Trümmerfeld": "10"},
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("nur Werte von 0 bis 60".encode(), antwort.data)
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertIsNone(ergebnis["suche_truemmerfeld"])

    def test_nicht_numerischer_wert_wird_abgelehnt(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="D", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=4,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "abc", "anzeige_Trümmerfeld": ""},
        )
        self.assertIn("nur Zahlen".encode(), antwort.data)

    def test_leere_felder_loeschen_vorhandenes_ergebnis(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="E", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=5,
        ))
        db.eintragen_ergebnis(self.conn, teilnehmer_id, "Trümmerfeld", 40, 20)
        self._anmelden()
        self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "", "anzeige_Trümmerfeld": ""},
        )
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertIsNone(ergebnis["suche_truemmerfeld"])
        self.assertIsNone(ergebnis["anzeige_truemmerfeld"])

    def test_unbekannter_teilnehmer_liefert_404(self):
        self._anmelden()
        antwort = self.client.get("/teilnehmer/999999")
        self.assertEqual(antwort.status_code, 404)

    def test_dk_lost_update_schutz_bei_gleichzeitiger_bearbeitung_durch_zwei_richter(self):
        """QS-Fund 21.09. (höchste Priorität): bei einem Dreikampf-Teilnehmer wurden
        bisher IMMER alle drei Disziplinen gemeinsam gespeichert, basierend auf dem beim
        Laden der Seite sichtbaren Stand. Bearbeiten zwei Richter gleichzeitig
        verschiedene Disziplinen desselben Hundes, überschrieb der später speichernde
        Richter die zwischenzeitliche Eintragung des anderen mit dem bei ihm noch alten
        (leeren) Wert. Simuliert hier: beide Richter laden zuerst dieselbe (leere) Seite,
        Richter A speichert Trümmerfeld, DANACH speichert Richter B (mit dem beim Laden
        noch leeren Formularstand) Flächensuche - Richter As Eintragung darf dabei NICHT
        verloren gehen."""
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="F", rufname_hund="Rex", art="DK", stufe=2, startnummer=6,
        ))
        self._anmelden()
        seite_a = self.client.get(f"/teilnehmer/{teilnehmer_id}").data.decode()
        seite_b = self.client.get(f"/teilnehmer/{teilnehmer_id}").data.decode()
        formular_a = self._formulardaten_aus_seite(seite_a, db.ALLE_DISZIPLINEN, teilnehmer_id)
        formular_b = self._formulardaten_aus_seite(seite_b, db.ALLE_DISZIPLINEN, teilnehmer_id)

        formular_a["suche_Trümmerfeld"] = "50"
        formular_a["anzeige_Trümmerfeld"] = "30"
        antwort_a = self.client.post(f"/teilnehmer/{teilnehmer_id}", data=formular_a)
        self.assertEqual(antwort_a.status_code, 302)

        # Richter B schickt sein Formular ab, das noch auf dem ALTEN (vor Richter As
        # Speicherung geladenen) Stand basiert - er hat nur Flächensuche geändert.
        formular_b["suche_Flächensuche"] = "40"
        formular_b["anzeige_Flächensuche"] = "20"
        antwort_b = self.client.post(f"/teilnehmer/{teilnehmer_id}", data=formular_b)
        self.assertEqual(antwort_b.status_code, 302)

        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 50)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 30)
        self.assertEqual(ergebnis["suche_flaechensuche"], 40)
        self.assertEqual(ergebnis["anzeige_flaechensuche"], 20)

    def test_dk_validierungsfehler_behaelt_korrekt_eingegebene_werte_der_anderen_disziplin(self):
        """QS-Fund 21.09.: bei einem Validierungsfehler wurde die Seite bisher aus dem
        GESPEICHERTEN DB-Stand neu aufgebaut statt aus den gerade abgeschickten
        Formulardaten - alle korrekt eingegebenen Werte derselben Absendung gingen
        dadurch verloren, auch wenn nur EINE Disziplin einen ungültigen Wert enthielt."""
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="G", rufname_hund="Rex", art="DK", stufe=2, startnummer=7,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={
                "suche_Trümmerfeld": "999", "anzeige_Trümmerfeld": "10",
                "suche_Flächensuche": "42", "anzeige_Flächensuche": "22",
            },
        )
        self.assertEqual(antwort.status_code, 200)
        text = antwort.data.decode()
        self.assertIn("nur Werte von 0 bis 60".encode(), antwort.data)
        # Der korrekt eingegebene Wert der ANDEREN Disziplin steht weiterhin im
        # erneut angezeigten Formular, statt verworfen worden zu sein.
        self.assertEqual(self._formularfeld(text, f"suche_Flächensuche_{teilnehmer_id}"), "42")
        self.assertEqual(self._formularfeld(text, f"anzeige_Flächensuche_{teilnehmer_id}"), "22")
        # Nichts wurde gespeichert (wie bisher schon bei einem Validierungsfehler).
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertIsNone(ergebnis["suche_truemmerfeld"])
        self.assertIsNone(ergebnis["suche_flaechensuche"])

    # --- Halb ausgefüllte Disziplin (Codeprüfung 22.09., G6) ---------------------

    def test_nur_suche_ohne_anzeige_wird_abgelehnt_und_nichts_gespeichert(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="H", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=8,
        ))
        self._anmelden()
        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "45", "anzeige_Trümmerfeld": ""},
        )
        self.assertEqual(antwort.status_code, 200)
        text = antwort.data.decode()
        self.assertIn("Suche UND Anzeige", text)
        # Eingabe bleibt im Formular stehen.
        self.assertEqual(self._formularfeld(text, f"suche_Trümmerfeld_{teilnehmer_id}"), "45")
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertIsNone(ergebnis["suche_truemmerfeld"])
        self.assertIsNone(ergebnis["anzeige_truemmerfeld"])

    def test_dk_halbe_disziplin_blockiert_speichern_aller_disziplinen(self):
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="I", rufname_hund="Rex", art="DK", stufe=2, startnummer=9,
        ))
        self._anmelden()
        seite = self.client.get(f"/teilnehmer/{teilnehmer_id}").data.decode()
        formular = self._formulardaten_aus_seite(seite, db.ALLE_DISZIPLINEN, teilnehmer_id)
        formular["suche_Flächensuche"] = "40"
        formular["anzeige_Flächensuche"] = "20"
        formular["anzeige_Trümmerfeld"] = "30"  # Suche fehlt
        antwort = self.client.post(f"/teilnehmer/{teilnehmer_id}", data=formular)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Suche UND Anzeige", antwort.data.decode())
        self.assertIn("Trümmerfeld", antwort.data.decode())
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertIsNone(ergebnis["suche_flaechensuche"])
        self.assertIsNone(ergebnis["anzeige_truemmerfeld"])

    def test_unveraenderter_halber_altbestand_blockiert_andere_disziplin_nicht(self):
        """Eine bereits halb gespeicherte Disziplin (Altbestand von vor dieser Prüfung)
        wird nur dann bemängelt, wenn der Richter sie selbst bearbeitet - das Speichern
        einer ANDEREN Disziplin desselben Teilnehmers muss weiterhin klappen, und der
        Altbestand bleibt unangetastet (Lost-Update-Schutz)."""
        teilnehmer_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="J", rufname_hund="Rex", art="DK", stufe=2, startnummer=10,
        ))
        # Direkt per SQL statt über db.eintragen_ergebnis, damit der Altbestand auch dann
        # entsteht, falls eintragen_ergebnis selbst halbe Eingaben künftig ablehnt.
        self.conn.execute(
            "UPDATE ergebnisse SET suche_truemmerfeld = 50, anzeige_truemmerfeld = NULL WHERE teilnehmer_id = ?",
            (teilnehmer_id,),
        )
        self.conn.commit()
        self._anmelden()
        seite = self.client.get(f"/teilnehmer/{teilnehmer_id}").data.decode()
        formular = self._formulardaten_aus_seite(seite, db.ALLE_DISZIPLINEN, teilnehmer_id)
        self.assertEqual(formular["suche_Trümmerfeld"], "50")
        formular["suche_Flächensuche"] = "40"
        formular["anzeige_Flächensuche"] = "20"
        antwort = self.client.post(f"/teilnehmer/{teilnehmer_id}", data=formular)
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, teilnehmer_id)
        self.assertEqual(ergebnis["suche_flaechensuche"], 40)
        self.assertEqual(ergebnis["anzeige_flaechensuche"], 20)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 50)
        self.assertIsNone(ergebnis["anzeige_truemmerfeld"])

        # Bearbeitet der Richter den halben Altbestand dagegen selbst (weiterhin halb),
        # wird er abgelehnt.
        seite = self.client.get(f"/teilnehmer/{teilnehmer_id}").data.decode()
        formular = self._formulardaten_aus_seite(seite, db.ALLE_DISZIPLINEN, teilnehmer_id)
        formular["suche_Trümmerfeld"] = "55"
        antwort = self.client.post(f"/teilnehmer/{teilnehmer_id}", data=formular)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Suche UND Anzeige", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, teilnehmer_id)["suche_truemmerfeld"], 50)

    # --- Termine veröffentlichen/zurückholen/löschen (Upload/Download) -----------

    @staticmethod
    def _leere_sqlite_datei():
        """Eine 0-Byte-Datei ist eine gültige, leere SQLite-Datenbank - reicht als
        Upload-Inhalt, weil db.init_db() sie in der gefakten Export/Import-Funktion
        ohnehin nur öffnet, nicht fachlich auswertet (siehe _fake_exportiere_termin/
        _fake_importiere_ergebnisse oben)."""
        import io
        return (io.BytesIO(b""), "termin_verein.sqlite")

    @staticmethod
    def _kaputte_sqlite_datei():
        """Eine Datei mit der richtigen Endung (.sqlite), aber ungültigem Inhalt - QS-Fund
        21.09.: db.init_db() scheitert dabei mit sqlite3.DatabaseError ("file is not a
        database", eine Unterklasse von sqlite3.Error), siehe
        app_web_verwaltung._ungueltige_termin_datei_fehler."""
        return (io.BytesIO(b"das ist keine sqlite-datenbank, nur irgendein text"), "termin.sqlite")

    @staticmethod
    def _echte_sqlite_datei_mit_veranstaltung(verein: str, datum: str):
        """Baut - anders als _leere_sqlite_datei() oben - eine ECHTE, gültige
        Termin-Datei MIT befüllten Veranstaltungsdaten (für den
        Dubletten-Hinweis-Test unten, der db.get_veranstaltung() der hochgeladenen Datei
        braucht, um sie mit den bereits veröffentlichten Terminen zu vergleichen)."""
        fd, pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(pfad)
        sqlite_conn = db.init_db(pfad)
        db.set_veranstaltung(sqlite_conn, verein=verein, datum=datum)
        sqlite_conn.close()
        with open(pfad, "rb") as f:
            inhalt = f.read()
        os.remove(pfad)
        return (io.BytesIO(inhalt), "termin_verein.sqlite")

    def test_nicht_admin_bekommt_403_bei_termineverwaltung(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"})
        for pfad, methode in [
            ("/admin/termine", "get"),
            ("/admin/termine/veroeffentlichen", "post"),
            (f"/admin/termine/{_TEST_SCHEMA}/zurueckholen", "post"),
            (f"/admin/termine/{_TEST_SCHEMA}/loeschen", "post"),
        ]:
            antwort = getattr(self.client, methode)(pfad)
            self.assertEqual(antwort.status_code, 403, pfad)

    def test_termin_veroeffentlichen_zeigt_bestaetigung(self):
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen",
            data={"sqlite_datei": self._leere_sqlite_datei()},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Testverein".encode(), antwort.data)
        self.assertEqual(len(self.export_aufrufe), 1)

    def test_termin_veroeffentlichen_formular_nennt_desktop_termine_ordner(self):
        self._anmelden()
        antwort = self.client.get("/admin/termine")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn(r"SHS-Pruefungsprogramm\Termine".encode(), antwort.data)

    def test_termin_veroeffentlichen_ohne_datei_zeigt_fehler(self):
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen", data={}, content_type="multipart/form-data"
        )
        self.assertIn("Bitte eine".encode(), antwort.data)
        self.assertEqual(self.export_aufrufe, [])

    def test_termin_veroeffentlichen_lehnt_falsche_dateiendung_ab(self):
        import io
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen",
            data={"sqlite_datei": (io.BytesIO(b""), "termin.txt")},
            content_type="multipart/form-data",
        )
        self.assertIn("keine .sqlite-Termin-Datei".encode(), antwort.data)
        self.assertEqual(self.export_aufrufe, [])

    def test_termin_veroeffentlichen_mit_beschaedigter_datei_zeigt_verstaendliche_meldung(self):
        """QS-Fund 21.09.: eine Upload-Datei mit der richtigen Endung, aber ungültigem
        Inhalt führte bisher zu einer rohen 500-Fehlerseite (db.init_db() scheiterte mit
        einer unbehandelten sqlite3.DatabaseError) statt der sonst üblichen
        verständlichen Fehlermeldung."""
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen",
            data={"sqlite_datei": self._kaputte_sqlite_datei()},
            content_type="multipart/form-data",
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("keine gültige SHS-Termin-Datei".encode(), antwort.data)
        self.assertEqual(self.export_aufrufe, [])

    def test_termin_veroeffentlichen_nennt_unzulaessige_angaben(self):
        self._anmelden()
        with patch_db("exportiere_termin_nach_postgres",
                      MagicMock(side_effect=db.AngabenUnzulaessig("Nr. 4 Albers: Telefon ist zu lang"))):
            antwort = self.client.post(
                "/admin/termine/veroeffentlichen",
                data={"sqlite_datei": self._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19")},
                content_type="multipart/form-data")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Nr. 4 Albers: Telefon ist zu lang", antwort.get_data(as_text=True))

    def test_termin_veroeffentlichen_zeigt_dublette_hinweis_bei_gleichem_verein_und_datum(self):
        """QS-Fund 21.09. (niedrigste Priorität der 6): bisher legte jeder Klick auf
        "Veröffentlichen" einen neuen, unabhängigen Termin an, auch wenn bereits ein
        Termin mit demselben Verein+Datum veröffentlicht war. Blockiert das
        Veröffentlichen NICHT, zeigt aber einen Hinweis auf der Erfolgsseite."""
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein", datum="2026-09-19")]
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen",
            data={"sqlite_datei": self._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("ein weiterer Termin im Web".encode(), antwort.data)
        self.assertIn("Testverein".encode(), antwort.data)

    def test_termin_veroeffentlichen_ohne_dublette_zeigt_keinen_hinweis(self):
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Anderer Verein", datum="2020-01-01")]
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/veroeffentlichen",
            data={"sqlite_datei": self._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertNotIn("ein weiterer Termin im Web".encode(), antwort.data)

    def test_termin_zurueckholen_zeigt_abweichungen(self):
        # Codeprüfung 22.09. (M2): nicht übernommene Ergebnisse wegen abweichendem
        # Teilnehmer müssen für den Admin sichtbar sein.
        self.import_bericht = db.ImportBericht(
            aktualisiert=0, ohne_startnummer_uebersprungen=[], nicht_gefunden=[],
            nicht_zugeordnet=["Nr. 1 Muster, A (Rex, Trümmer LK 1): Trümmerfeld 40/20 – Startnummer 1 hat in dieser Datei "
                              "Beispiel, B (Bello, Trümmer LK 1)"], nachfrage_moeglich=1,
        )
        self._anmelden()
        antwort = self.client.post(
            f"/admin/termine/{_TEST_SCHEMA}/zurueckholen",
            data={"sqlite_datei": self._leere_sqlite_datei()},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        text = antwort.data.decode()
        self.assertIn("Nicht alles aus dem Web ist in der Datei angekommen.", text)
        self.assertIn("Nicht übernommen, bitte von Hand nachtragen:", text)
        self.assertIn("Trümmerfeld 40/20 – Startnummer 1 hat in dieser Datei Beispiel, B (Bello, Trümmer LK 1)", text)
        self.assertIn("Das Programm fragt dort nach", text)

    def test_termin_zurueckholen_zeigt_bericht_und_download_funktioniert(self):
        self.import_bericht = db.ImportBericht(
            aktualisiert=2, ohne_startnummer_uebersprungen=["Muster, A"], nicht_gefunden=[], unveraendert=5,
            nicht_zugeordnet_leer=["Muster, A (Rex, DK LK 1) – keine Startnummer"], ersetzt=["Nr. 4 Beispiel, B – Trümmerfeld: 40/20 → 47/36"],
        )
        self._anmelden()
        antwort = self.client.post(
            f"/admin/termine/{_TEST_SCHEMA}/zurueckholen",
            data={"sqlite_datei": self._leere_sqlite_datei()},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        text = antwort.data.decode()
        self.assertIn("2 Teilnehmer geändert, 5 unverändert.", text)  # wie im Desktop (U16)
        self.assertIn("Muster, A (Rex, DK LK 1) – keine Startnummer", text)
        self.assertIn("Trümmerfeld: 40/20 → 47/36", text)
        self.assertNotIn("Nicht alles aus dem Web", text)
        self.assertNotIn("Das Programm fragt dort nach", text)
        self.assertEqual(self.import_aufrufe, [_TEST_SCHEMA])

        # Der Download-Link in der Antwort funktioniert genau einmal.
        import re
        treffer = re.search(r'href="(/admin/termine/download/[^"]+)"', text)
        self.assertIsNotNone(treffer)
        download_antwort = self.client.get(treffer.group(1))
        self.assertEqual(download_antwort.status_code, 200)
        zweite_antwort = self.client.get(treffer.group(1))
        self.assertEqual(zweite_antwort.status_code, 404)

    def test_termin_zurueckholen_nennt_status_und_notizen(self):
        # Durchsicht 28.11.2026 (B1): wie im Desktop-Bericht.
        self.import_bericht = db.ImportBericht(
            aktualisiert=2, ohne_startnummer_uebersprungen=[], nicht_gefunden=[],
            ersetzt=["Nr. 1 Muster, A – disqualifiziert → ohne Status"],
            notizen_uebernommen=3, notizen_geloescht=2, skizzen_uebernommen=4,
        )
        self._anmelden()
        antwort = self.client.post(
            f"/admin/termine/{_TEST_SCHEMA}/zurueckholen",
            data={"sqlite_datei": self._leere_sqlite_datei()},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        text = antwort.data.decode()
        self.assertIn("Gespeicherte Werte ersetzt (vorher → jetzt):", text)
        self.assertIn("disqualifiziert → ohne Status", text)
        self.assertIn("3 Notiz(en) zum Bewertungsbogen übernommen", text)
        self.assertIn("2 Notiz(en) im Web gelöscht", text)
        self.assertIn("4 Skizzen-Angabe(n) (Position des Gegenstands) übernommen", text)  # B21

    def test_termin_zurueckholen_mit_unbekanntem_schema_liefert_400(self):
        self._anmelden()
        antwort = self.client.post(
            "/admin/termine/unbekanntes_schema/zurueckholen",
            data={"sqlite_datei": self._leere_sqlite_datei()},
            content_type="multipart/form-data",
        )
        self.assertEqual(antwort.status_code, 400)

    def test_termin_zurueckholen_ohne_datei_zeigt_fehler(self):
        self._anmelden()
        antwort = self.client.post(
            f"/admin/termine/{_TEST_SCHEMA}/zurueckholen", data={}, content_type="multipart/form-data"
        )
        self.assertIn("Bitte dieselbe".encode(), antwort.data)
        self.assertEqual(self.import_aufrufe, [])

    def test_termin_zurueckholen_mit_beschaedigter_datei_zeigt_verstaendliche_meldung(self):
        """QS-Fund 21.09. - Gegenstück zu
        test_termin_veroeffentlichen_mit_beschaedigter_datei_zeigt_verstaendliche_meldung
        oben, für die "Ergebnisse zurückholen"-Route."""
        self._anmelden()
        antwort = self.client.post(
            f"/admin/termine/{_TEST_SCHEMA}/zurueckholen",
            data={"sqlite_datei": self._kaputte_sqlite_datei()},
            content_type="multipart/form-data",
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("keine gültige SHS-Termin-Datei".encode(), antwort.data)
        self.assertEqual(self.import_aufrufe, [])

    def test_admin_bereinigt_abgelaufene_download_tokens_und_loescht_temporaere_datei(self):
        """QS-Fund (19./20.09.): klickt der Administrator den Download-Link nach
        "Ergebnisse zurückholen" nie an, blieben Eintrag UND die temporäre .sqlite-Datei
        mit personenbezogenen Teilnehmer-/Ergebnisdaten unbegrenzt lange liegen (siehe
        Kommentar bei app_web_basis._ausstehende_downloads). Simuliert hier einen "alten"
        Eintrag direkt (statt _DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN in einem Test wirklich
        abzuwarten) und prüft, dass ein beliebiger Aufruf einer admin-geschützten Ansicht
        (hier: die Terminliste selbst) ihn zusammen mit der Datei abräumt."""
        self._anmelden()
        fd, temp_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        alter_token = secrets.token_urlsafe(16)
        app_web_basis._ausstehende_downloads[alter_token] = (
            temp_pfad, "alt.sqlite",
            self._monotonic_vor(app_web_basis._DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN + 1),
        )

        self.client.get("/admin/termine")

        self.assertNotIn(alter_token, app_web_basis._ausstehende_downloads)
        self.assertFalse(os.path.exists(temp_pfad))

    def test_admin_laesst_noch_gueltige_download_tokens_unangetastet(self):
        self._anmelden()
        fd, temp_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        self.addCleanup(lambda: os.path.exists(temp_pfad) and os.remove(temp_pfad))
        frischer_token = secrets.token_urlsafe(16)
        app_web_basis._ausstehende_downloads[frischer_token] = (temp_pfad, "frisch.sqlite", time.monotonic())

        self.client.get("/admin/termine")

        self.assertIn(frischer_token, app_web_basis._ausstehende_downloads)
        self.assertTrue(os.path.exists(temp_pfad))

    @staticmethod
    def _monotonic_vor(sekunden):
        """Liefert einen Zeitstempel im selben Zeitmaß wie time.monotonic(), der so weit
        in der Vergangenheit liegt, wie er hier als Sekunden übergeben wird - ohne dafür
        wirklich warten oder time.monotonic() selbst mocken zu müssen (das würde auch das
        Flask/Werkzeug-interne Timing der Testanfrage verfälschen)."""
        return time.monotonic() - sekunden

    def test_termin_loeschen_entfernt_termin_und_session(self):
        self._anmelden()
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)
        antwort = self._termin_endgueltig_loeschen(self._termin_loeschseite())
        self.assertEqual(antwort.status_code, 200)
        self.assertRegex(antwort.data.decode(), r"Der Termin „[^“]+“ wurde gelöscht\.")
        self.assertEqual(self.geloeschte_termine, [_TEST_SCHEMA])
        self.assertEqual(self.termine, [])
        # Die Session-Auswahl wurde entfernt - ein erneuter Aufruf der Teilnehmerliste
        # landet deshalb wieder bei der (jetzt leeren) Terminauswahl.
        antwort = self.client.get("/teilnehmer", follow_redirects=True)
        self.assertIn("kein Termin veröffentlicht".encode(), antwort.data)

    def _termin_loeschseite(self) -> str:
        return self.client.post(f"/admin/termine/{_TEST_SCHEMA}/loeschen").data.decode()

    def _termin_endgueltig_loeschen(self, seite: str):
        """Schickt die gezeigte Rückfrage mit „Endgültig löschen“ ab."""
        return self.client.post(f"/admin/termine/{_TEST_SCHEMA}/loeschen",
                                data={**_FormularLeser_daten(seite), "bestaetigt": "1"}, follow_redirects=True)

    def test_termin_loeschen_fragt_nach_neuen_ergebnissen_noch_einmal(self):
        self._anmelden()
        F, T = "Flächensuche", "Trümmerfeld"
        start = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Testuser1", vorname="Kim", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
        seite = self._termin_loeschseite()
        # Auch eine einzelne Disziplin, die am Zählstand („0 bewertet“) nichts ändert, darf nicht unbemerkt verloren gehen.
        for disziplin in (F, T):
            db.eintragen_ergebnis(self.conn, start, disziplin, 50, 30)
            seite = self._termin_endgueltig_loeschen(seite).data.decode()
            self.assertEqual(self.geloeschte_termine, [])
            self.assertIn("inzwischen Ergebnisse dazugekommen", " ".join(seite.split()))
        # Bestätigung ohne Angabe des gezeigten Stands
        self.client.post(f"/admin/termine/{_TEST_SCHEMA}/loeschen", data={"bestaetigt": "1"})
        self.assertEqual(self.geloeschte_termine, [])
        self._termin_endgueltig_loeschen(seite)
        self.assertEqual(self.geloeschte_termine, [_TEST_SCHEMA])

    def test_termin_ohne_auswertbaren_stand_bleibt_loeschbar(self):
        self._anmelden()
        with patch_web("_listen_zeilen", side_effect=KeyError("unlesbar")), self.assertLogs(app_web.app.logger, "ERROR"):
            seite = self._termin_loeschseite()
            self.assertIn("Anzahl nicht ermittelbar", seite)
            self.assertNotIn("bewertet", seite.split("<h1>")[1])
            self.assertIn("wurde gelöscht.", self._termin_endgueltig_loeschen(seite).data.decode())
        self.assertEqual(self.geloeschte_termine, [_TEST_SCHEMA])

    def test_termin_inzwischen_wieder_auswertbar_fragt_neu(self):
        self._anmelden()
        with patch_web("_listen_zeilen", side_effect=KeyError("unlesbar")), self.assertLogs(app_web.app.logger, "ERROR"):
            seite = self._termin_loeschseite()
        self.assertIn("Termin löschen?", self._termin_endgueltig_loeschen(seite).data.decode())
        self.assertEqual(self.geloeschte_termine, [])

    def test_termin_gleichzeitig_geloescht_meldet_das_statt_fehlerseite(self):
        self._anmelden()
        seite = self._termin_loeschseite()
        with patch.object(db, "loesche_termin_postgres", return_value=False):  # der andere war zwischen Prüfen und Löschen schneller
            html = self._termin_endgueltig_loeschen(seite).data.decode()
        self.assertIn("wurde schon gelöscht.", html)
        # schon beim Aufruf nicht mehr da
        for daten in ({}, {"bestaetigt": "1"}):
            antwort = self.client.post("/admin/termine/termin_77/loeschen", data=daten, follow_redirects=True)
            self.assertEqual(antwort.status_code, 200)
            self.assertIn("Der Termin wurde schon gelöscht.", antwort.data.decode())
        self.assertEqual(self.geloeschte_termine, [])

    def test_loeschmeldung_kuerzt_langen_vereinsnamen(self):
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Ä" * 5000, ort="Ö" * 5000, datum="2027-03-13")]
        self._anmelden()
        antwort = self.client.post(f"/admin/termine/{_TEST_SCHEMA}/loeschen",
                                   data={**_FormularLeser_daten(self._termin_loeschseite()), "bestaetigt": "1"})
        self.assertLess(max(len(c) for c in antwort.headers.getlist("Set-Cookie")), 2500)  # Browser verwerfen ab 4096
        self.assertRegex(self.client.get("/admin/termine").data.decode(), "Der Termin „Ä{79}…, Ö{39}…, 13.03.2027“ wurde gelöscht")

    def test_termin_loeschen_lehnt_unbekanntes_schema_ab(self):
        # Codeprüfung 22.09., G7: wie beim Zurückholen nur registrierte Termine - ein
        # unbekannter (wenn auch formal gültiger) Schema-Name erreicht
        # db.loesche_termin_postgres gar nicht erst.
        self._anmelden()
        for daten in ({}, {"bestaetigt": "1"}):
            antwort = self.client.post("/admin/termine/termin_unbekannt/loeschen", data=daten)
            self.assertEqual(antwort.status_code, 400)
        self.assertEqual(self.geloeschte_termine, [])
        self.assertEqual([t.schema_name for t in self.termine], [_TEST_SCHEMA])

    def test_termin_loeschen_fragt_erst_nach(self):
        """UX-Test Web 25.12.2026: Rückfrage mit Starts und Stand; ohne Bestätigung wird nichts gelöscht."""
        self._anmelden()
        F = "Flächensuche"
        starts = [db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=f"Testuser{nr}", vorname="Kim", rufname_hund="Rex", art="ED", stufe=1, disziplin=F, startnummer=nr))
            for nr in range(1, 5)]
        db.eintragen_ergebnis(self.conn, starts[0], F, 50, 30)
        db.setze_ergebnis_status(self.conn, starts[1], True, False)
        db.setze_ergebnis_status(self.conn, starts[2], False, True, abbruch_grund="krankheit")
        gesamt = len(db.list_teilnehmer(self.conn, nur_teilnehmende=True))
        antwort = self.client.post(f"/admin/termine/{_TEST_SCHEMA}/loeschen")
        self.assertEqual(antwort.status_code, 200)
        self.assertEqual(self.geloeschte_termine, [])
        html = " ".join(antwort.data.decode().split())
        self.assertIn("<h1>Termin löschen?</h1>", html)
        self.assertIn(self.termine[0].verein or "(ohne Vereinsnamen)", html)
        self.assertIn(f"{gesamt} Starts, davon 1 bewertet, 1 Abbruch, 1 disqualifiziert.", html)
        self.assertIn("Ergebnisse, die noch nicht zurückgeholt sind, gehen endgültig verloren.", html)
        self.assertLess(html.index(">Abbrechen</a>"), html.index(">Endgültig löschen</button>"))

    # --- Session-Gültigkeit (Codeprüfung 22.09., G8) -----------------------------

    def _session_cookie_mit_alter(self, sekunden: int) -> str:
        """Erzeugt ein korrekt signiertes Session-Cookie für den angemeldeten Admin,
        dessen (von itsdangerous mitsignierter) Zeitstempel `sekunden` in der
        Vergangenheit liegt - simuliert ein altes, z. B. abgegriffenes Cookie."""
        serializer = app_web.app.session_interface.get_signing_serializer(app_web.app)
        # C-1 (03.10.2026): eine gültige Session enthält auch die Konto-Kennung.
        kennung = db.benutzer_stand(self.conn, _ADMIN_NAME)["kennung"]
        daten = {"benutzername": _ADMIN_NAME, "ist_admin": True, "schema_name": _TEST_SCHEMA,
                 "konto_kennung": kennung}
        with patch("time.time", return_value=time.time() - sekunden):
            return serializer.dumps(daten)

    def test_session_lebensdauer_ist_12_stunden(self):
        from datetime import timedelta
        self.assertEqual(app_web.app.permanent_session_lifetime, timedelta(hours=12))

    def test_session_cookie_aelter_als_12_stunden_wird_abgewiesen(self):
        db.admin_einrichten(self.conn, _ADMIN_NAME, _ADMIN_PASSWORT)
        cookie_name = app_web.app.config["SESSION_COOKIE_NAME"]

        # Gegenprobe: ein 11 Stunden altes Cookie gilt noch.
        self.client.set_cookie(cookie_name, self._session_cookie_mit_alter(11 * 3600))
        self.assertEqual(self.client.get("/teilnehmer").status_code, 200)

        # 13 Stunden alt: abgewiesen, leere Session -> Weiterleitung zum Login.
        self.client.set_cookie(cookie_name, self._session_cookie_mit_alter(13 * 3600))
        antwort = self.client.get("/teilnehmer")
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].endswith("/"))


class _FormularLeser(HTMLParser):
    """Liest aus der Ergebnistabelle, was ein Browser beim Absenden mitschickte: Eingabefelder
    (auch versteckte), angehakte Kontrollkästchen und die gewählten Einträge der Auswahllisten."""

    def __init__(self):
        super().__init__()
        self.daten: dict[str, str] = {}
        self._select: str | None = None
        self._erste_option: str | None = None
        self._gewaehlt = False
        self._textarea: str | None = None

    def handle_data(self, data):
        if self._textarea is not None:
            self.daten[self._textarea] += data

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "textarea" and a.get("name"):
            self._textarea = a["name"]
            self.daten[self._textarea] = ""
        elif tag == "input" and a.get("name"):
            if a.get("type") in ("checkbox", "radio"):  # Radio-Knöpfe (Skizze, B21): nur der gewählte
                if "checked" in a:
                    self.daten[a["name"]] = a.get("value", "on")
            else:
                self.daten[a["name"]] = a.get("value") or ""
        elif tag == "select":
            self._select, self._erste_option, self._gewaehlt = a.get("name"), None, False
        elif tag == "option" and self._select:
            wert = a.get("value", "")
            if self._erste_option is None:
                self._erste_option = wert
            if "selected" in a:
                self.daten[self._select] = wert
                self._gewaehlt = True

    def handle_endtag(self, tag):
        if tag == "textarea":
            self._textarea = None
        if tag == "select" and self._select:
            if not self._gewaehlt:
                self.daten[self._select] = self._erste_option or ""
            self._select = None


class TestErgebnistabelle(_AppWebTestBasis):
    """Ergebnistabelle /ergebnisse (Marco 18.11.2026): Anzeige, Filter, Speichern, Validierung,
    Lost-Update-Schutz, Sperrregel für Disqualifiziert/Abbruch, Rechte und Sicherheit."""

    T, F, B = db.ALLE_DISZIPLINEN  # Trümmerfeld, Flächensuche, Behältnisstrecke

    def setUp(self):
        super().setUp()
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", "ED", 1, 1, "Flächensuche")
        self.dk = self._teilnehmer("Beispiel", "Bernd", "Bello", "DK", 2, 2)
        self.ed2 = self._teilnehmer("Probe", "Cora", "Luna", "ED", 3, 3, "Trümmerfeld")

    def _teilnehmer(self, nachname, vorname, hund, art, stufe, nr, disziplin=None):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=stufe,
            disziplin=disziplin, startnummer=nr,
        ))

    def _seite(self, pfad="/ergebnisse", client=None) -> dict:
        antwort = (client or self.client).get(pfad)
        self.assertEqual(antwort.status_code, 200)
        leser = _FormularLeser()
        leser.feed(antwort.data.decode())
        return leser.daten

    def _speichern(self, daten, pfad="/ergebnisse", client=None, **kw):
        return (client or self.client).post(pfad, data=daten, **kw)

    # --- Anzeige und Filter -------------------------------------------------------

    def test_zeigt_eine_zeile_je_teilnehmenden_teilnehmer_mit_status(self):
        keine = self._teilnehmer("Fehlt", "Dora", "Nix", "ED", 1, 4, "Trümmerfeld")
        db.setze_keine_teilnahme(self.conn, keine, True)
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.setze_ergebnis_status(self.conn, self.ed2, True, False)
        self._anmelden()
        antwort = self.client.get("/ergebnisse")
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        daten = self._seite()
        for t in (self.ed, self.dk, self.ed2):
            self.assertIn(f"geladen_{t}", daten)
        self.assertNotIn(f"geladen_{keine}", daten)
        self.assertIn("Muster, Anna", html)
        self.assertNotIn("Fehlt, Dora", html)
        self.assertEqual(daten[f"suche_{self.F}_{self.ed}"], "40")
        self.assertEqual(daten[f"anzeige_{self.F}_{self.ed}"], "30")
        # ED: nur die eigene Disziplin hat Eingabefelder, DK alle drei
        self.assertNotIn(f"suche_{self.T}_{self.ed}", daten)
        for d in db.ALLE_DISZIPLINEN:
            self.assertIn(f"suche_{d}_{self.dk}", daten)
        self.assertIn(">gespeichert</span>", html)
        self.assertIn(">disqualifiziert</span>", html)
        self.assertIn(">offen</span>", html)  # wie am PC, vorher „noch kein Ergebnis“
        self.assertEqual(daten[f"dq_{self.ed2}"], "1")
        self.assertIn("Suche (0-60)", html)
        self.assertIn("Anzeige (0-40)", html)
        self.assertIn('inputmode="numeric"', html)

    def test_abbruch_status_nennt_den_grund(self):
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        self._anmelden()
        daten = self._seite()
        self.assertEqual(daten[f"abbruch_{self.dk}"], "krankheit")
        self.assertIn("Abbruch: Krankheit", self.client.get("/ergebnisse").data.decode())

    def test_filter_nach_art_startnummer_und_name(self):
        self._anmelden()
        lk_dk = db.leistungsklasse_label(db.get_teilnehmer(self.conn, self.dk))
        daten = self._seite("/ergebnisse?lk=" + lk_dk.replace(" ", "+"))
        self.assertEqual([k for k in daten if k.startswith("geladen_")], [f"geladen_{self.dk}"])
        daten = self._seite("/ergebnisse?nr=3")
        self.assertEqual([k for k in daten if k.startswith("geladen_")], [f"geladen_{self.ed2}"])
        daten = self._seite("/ergebnisse?q=rex")
        self.assertEqual([k for k in daten if k.startswith("geladen_")], [f"geladen_{self.ed}"])
        daten = self._seite("/ergebnisse?q=muster+anna")
        self.assertEqual([k for k in daten if k.startswith("geladen_")], [f"geladen_{self.ed}"])
        # unbekannte Art/LK wird wie „Alle“ behandelt
        daten = self._seite("/ergebnisse?lk=gibt-es-nicht")
        self.assertEqual(len([k for k in daten if k.startswith("geladen_")]), 3)

    # --- Wer hat wann eingetragen (UX-Test Web 19.11.2026, B6) -------------------------------------

    def _als_helfer(self):
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")  # Rolle „eintragen“
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)

    def test_tabelle_merkt_konto_je_disziplin_und_status(self):
        self._anmelden()
        self._als_helfer()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        daten[f"dq_{self.dk}"] = "1"
        self.assertEqual(self._speichern(daten).status_code, 302)
        aenderungen = db.aenderungen_lesen(self.conn)
        self.assertEqual(set(aenderungen), {self.ed, self.dk})
        self.assertEqual(aenderungen[self.ed][self.F][0], "helfer")
        self.assertEqual(aenderungen[self.dk][db.BEREICH_STATUS][0], "helfer")
        self.assertNotIn(self.ed2, aenderungen)  # nichts geändert, nichts gemerkt
        # Richter sehen es nicht ...
        self.assertNotIn("zuletzt helfer", self.client.get("/ergebnisse").data.decode())
        # ... der Admin schon, mit Einzelheiten im Tooltip
        self.client.post("/logout")
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        self.assertIn(f"zuletzt helfer, gerade eben ({self.F})", html)
        self.assertIn(f'title="{db.BEREICH_STATUS}: helfer, gerade eben"', html)

    def test_unveraendertes_speichern_merkt_nichts_und_letzter_gewinnt(self):
        self._anmelden()
        self._speichern(self._seite())
        self.assertEqual(db.aenderungen_lesen(self.conn), {})
        db.aenderung_merken(self.conn, self.ed, self.F, "alt")
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        self._speichern(daten)
        self.assertEqual(db.aenderungen_lesen(self.conn)[self.ed][self.F][0], _ADMIN_NAME)

    def test_einzelseite_und_bogen_merken_das_konto(self):
        self._anmelden()
        self._als_helfer()
        self.client.post(f"/teilnehmer/{self.ed}", data={
            f"suche_{self.F}": "40", f"anzeige_{self.F}": "30", "geladen_status": "0|", "abbruch": "krankheit"})
        aenderungen = db.aenderungen_lesen(self.conn)[self.ed]
        self.assertEqual(set(aenderungen), {self.F, db.BEREICH_STATUS})
        pfad = f"/bewertungsbogen/{self.ed2}/{quote(self.T)}"
        leser = _FormularLeser()
        leser.feed(self.client.get(pfad).data.decode())
        daten = leser.daten
        daten[f"notiz_{self.ed2}"] = "nur eine Notiz"
        self.client.post(pfad, data=daten)
        self.assertEqual(set(db.aenderungen_lesen(self.conn)[self.ed2]), {self.T})

    def test_status_allein_von_der_einzelseite_wird_gemerkt(self):
        self._anmelden()
        self.client.post(f"/teilnehmer/{self.ed}", data={
            f"suche_{self.F}": "", f"anzeige_{self.F}": "",
            f"geladen_suche_{self.F}": "", f"geladen_anzeige_{self.F}": "",
            "geladen_status": "0|", "dq": "1"})
        self.assertEqual(set(db.aenderungen_lesen(self.conn)[self.ed]), {db.BEREICH_STATUS})

    def test_einzelseite_schreibt_gleichen_fremden_wert_nicht_dem_konto_zu(self):
        # QS U13: wie `schon_gleich` der Tabelle - steht der Wert schon so da, wird nichts geschrieben.
        self._anmelden()
        self._als_helfer()
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.aenderung_merken(self.conn, self.ed, self.F, "fremd")
        antwort = self.client.post(f"/teilnehmer/{self.ed}", data={
            f"suche_{self.F}": "40", f"anzeige_{self.F}": "30",
            f"geladen_suche_{self.F}": "", f"geladen_anzeige_{self.F}": "", "geladen_status": "0|"})
        self.assertIn("aenderung=0", antwort.headers["Location"])
        self.assertEqual(db.aenderungen_lesen(self.conn)[self.ed][self.F][0], "fremd")

    def test_vor_wann(self):
        from datetime import datetime, timezone
        jetzt = datetime(2026, 11, 20, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(app_web_regeln._vor_wann("2026-11-20T11:59:30+00:00", jetzt), "gerade eben")
        self.assertEqual(app_web_regeln._vor_wann("2026-11-20T11:55:00+00:00", jetzt), "vor 5 Min.")
        self.assertEqual(app_web_regeln._vor_wann("2026-11-20T09:00:00+00:00", jetzt), "vor 3 Std.")
        self.assertEqual(app_web_regeln._vor_wann("2026-11-18T09:00:00+00:00", jetzt), "am 18.11.")
        self.assertEqual(app_web_regeln._vor_wann("kaputt", jetzt), "?")

    def test_vor_wann_datum_in_deutscher_zeit(self):
        # Marco nach der QS in U13: 23:30 UTC ist in Deutschland schon der nächste Tag.
        from datetime import datetime, timezone
        jetzt = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(app_web_regeln._vor_wann("2026-11-18T23:30:00+00:00", jetzt), "am 19.11.")  # Winterzeit +1
        self.assertEqual(app_web_regeln._vor_wann("2026-11-18T22:30:00+00:00", jetzt), "am 18.11.")
        sommer = datetime(2026, 7, 25, 12, 0, tzinfo=timezone.utc)
        self.assertEqual(app_web_regeln._vor_wann("2026-07-18T22:30:00+00:00", sommer), "am 19.07.")  # Sommerzeit +2

    def test_vor_wann_ohne_zonendaten_faellt_auf_die_eu_regel_zurueck(self):
        import zoneinfo
        from datetime import datetime, timezone
        from unittest import mock

        def fehlt(_name):
            raise zoneinfo.ZoneInfoNotFoundError("Europe/Berlin")

        jetzt = datetime(2026, 11, 25, 12, 0, tzinfo=timezone.utc)
        with mock.patch.object(zoneinfo, "ZoneInfo", fehlt):
            self.assertEqual(app_web_regeln._vor_wann("2026-11-18T23:30:00+00:00", jetzt), "am 19.11.")

    def test_deutsche_zeit_ohne_zonendaten_nach_eu_regel(self):
        from datetime import datetime, timezone
        regel = app_web_regeln._deutsche_zeit_nach_eu_regel
        # 2026: Sommerzeit vom 29.03. 01:00 UTC bis 25.10. 01:00 UTC
        self.assertEqual(regel(datetime(2026, 3, 29, 0, 59, tzinfo=timezone.utc)).utcoffset().total_seconds(), 3600)
        self.assertEqual(regel(datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc)).utcoffset().total_seconds(), 7200)
        self.assertEqual(regel(datetime(2026, 10, 25, 0, 59, tzinfo=timezone.utc)).utcoffset().total_seconds(), 7200)
        self.assertEqual(regel(datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc)).utcoffset().total_seconds(), 3600)

    def test_eu_regel_stimmt_mit_zoneinfo_ueberein(self):
        from datetime import datetime, timedelta, timezone
        try:
            from zoneinfo import ZoneInfo
            berlin = ZoneInfo("Europe/Berlin")
        except (ImportError, KeyError, OSError):
            self.skipTest("keine Zonendaten für Europe/Berlin")
        # stündlich rund um beide Wechsel 2027 (28.03. und 31.10.) und je ein Tag mitten im Jahr
        for start in (datetime(2027, 3, 27, tzinfo=timezone.utc), datetime(2027, 10, 30, tzinfo=timezone.utc),
                      datetime(2027, 1, 15, tzinfo=timezone.utc), datetime(2027, 7, 15, tzinfo=timezone.utc)):
            for stunde in range(72):
                t = start + timedelta(hours=stunde)
                self.assertEqual(app_web_regeln._deutsche_zeit_nach_eu_regel(t).utcoffset(),
                                 t.astimezone(berlin).utcoffset(), t)

    def test_web_aenderungen_nie_in_der_termin_datei(self):
        # Die Tabelle gehört nur ins Web-Schema: nicht in SCHEMA, also nie in eine Termin-Datei.
        self.assertNotIn("web_aenderungen", db.SCHEMA)
        fd, pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(pfad)
        conn = db.init_db(pfad)
        try:
            namen = {z[0] for z in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        finally:
            conn.close()
            os.remove(pfad)
        self.assertNotIn("web_aenderungen", namen)

    def test_sortierung_nach_startnummer(self):
        # UX-Test Web 19.11.2026 (C2, Marco): nach Start-Nr. statt nach Prüfung (vorher DK, Trümmerfeld,
        # Behältnisse, Fläche). Nr. 10 nach Nr. 9 (Zahl, nicht Text), ohne Nummer am Ende.
        self._teilnehmer("Zehn", "Zora", "Zack", "ED", 1, 10, "Flächensuche")
        self._teilnehmer("Neun", "Nina", "Nemo", "DK", 2, 9)
        self._teilnehmer("Ohne", "Olga", "Odin", "ED", 1, None, "Trümmerfeld")
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        namen = ("Muster, Anna", "Beispiel, Bernd", "Probe, Cora", "Neun, Nina", "Zehn, Zora", "Ohne, Olga")
        positionen = [html.index(name) for name in namen]
        self.assertEqual(positionen, sorted(positionen))

    def test_tabelle_mobil_kopfzeile_fest_und_filter_springt_zur_tabelle(self):
        # UX-Test Web 19.11.2026 (C1, C4)
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        self.assertIn(_ohne_leerraum("table.ergebnisse thead { position: sticky; top: 0;"), _ohne_leerraum(html))
        self.assertIn('<div class="tabellenrahmen" id="tabelle">', html)
        self.assertIn('action="/ergebnisse#tabelle" role="search"', html)
        self.assertIn('class="nur-handy"', html)
        self.assertIn("min-height:44px", _ohne_leerraum(html))

    def test_speichern_behaelt_den_filter(self):
        self._anmelden()
        html = self.client.get("/ergebnisse?q=rex").data.decode()
        # (B3) Anker #meldung: der Browser springt nach dem Speichern zur Meldung.
        self.assertIn('action="/ergebnisse?q=rex#meldung"', html)
        self.assertIn('<div id="meldung"', html)
        daten = self._seite("/ergebnisse?q=rex")
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "50", "35"
        antwort = self._speichern(daten, "/ergebnisse?q=rex")
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("q=rex", antwort.headers["Location"])
        # die nicht angezeigten Teilnehmer bleiben unangetastet
        self.assertIsNone(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"])
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 50)

    # --- Speichern ----------------------------------------------------------------

    def test_speichern_ok_fuer_ed_und_dk(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        for d, (s, a) in zip(db.ALLE_DISZIPLINEN, [("50", "30"), ("41", "22"), ("55", "38")]):
            daten[f"suche_{d}_{self.dk}"], daten[f"anzeige_{d}_{self.dk}"] = s, a
        antwort = self._speichern(daten, follow_redirects=True)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Gespeichert: 2 Teilnehmer.", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["anzeige_flaechensuche"], 25)
        dk = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((dk["suche_truemmerfeld"], dk["anzeige_behaeltnis"]), (50, 38))
        self.assertEqual(dk["suche_flaechensuche"], 41)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed2)["suche_truemmerfeld"])

    def test_unveraenderte_zeilen_werden_nicht_geschrieben(self):
        self._anmelden()
        daten = self._seite()
        with patch.object(db, "eintragen_ergebnis") as eintragen, patch.object(db, "setze_status_mehrere") as status:
            antwort = self._speichern(daten, follow_redirects=True)
        self.assertIn("Keine Änderungen zu speichern", antwort.data.decode())
        eintragen.assert_not_called()
        status.assert_not_called()

    def test_leeren_beider_felder_loescht_das_ergebnis(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"] = daten[f"anzeige_{self.F}_{self.ed}"] = ""
        self._speichern(daten)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertIsNone(ergebnis["suche_flaechensuche"])
        self.assertIsNone(ergebnis["anzeige_flaechensuche"])

    def test_maximalwerte_sind_erlaubt_und_ein_mehr_wird_abgelehnt(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "60", "40"
        self._speichern(daten)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 60)
        for suche, anzeige, text in (("61", "10", "von 0 bis 60"), ("10", "41", "von 0 bis 40"), ("-1", "10", "von 0 bis 60")):
            daten = self._seite()
            daten[f"suche_{self.T}_{self.ed2}"], daten[f"anzeige_{self.T}_{self.ed2}"] = suche, anzeige
            antwort = self._speichern(daten)
            self.assertEqual(antwort.status_code, 200)
            self.assertIn(text, antwort.data.decode())
            self.assertIsNone(db.get_ergebnis(self.conn, self.ed2)["suche_truemmerfeld"])

    def test_validierungsfehler_speichert_nichts_und_behaelt_alle_eingaben(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"  # gültig
        daten[f"suche_{self.T}_{self.ed2}"], daten[f"anzeige_{self.T}_{self.ed2}"] = "30", ""  # unvollständig
        antwort = self._speichern(daten)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Es wurde nichts gespeichert", html)
        self.assertIn("Bitte Suche UND Anzeige eintragen", html)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed2)["suche_truemmerfeld"])
        neu = _FormularLeser()
        neu.feed(html)
        self.assertEqual(neu.daten[f"suche_{self.F}_{self.ed}"], "45")  # gültige Eingabe bleibt stehen
        self.assertEqual(neu.daten[f"anzeige_{self.F}_{self.ed}"], "25")
        self.assertEqual(neu.daten[f"suche_{self.T}_{self.ed2}"], "30")
        # der geladene Stand bleibt der ursprüngliche (leere), nicht die Eingabe
        self.assertEqual(neu.daten[f"geladen_{self.ed}"], daten[f"geladen_{self.ed}"])
        # ... und ein zweiter Versuch mit korrigiertem Wert speichert beide Zeilen
        neu.daten[f"anzeige_{self.T}_{self.ed2}"] = "20"
        self._speichern(neu.daten)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 45)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed2)["anzeige_truemmerfeld"], 20)

    def test_nicht_numerische_eingabe_wird_abgelehnt(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "abc", "10"
        antwort = self._speichern(daten)
        self.assertIn("nur Zahlen", antwort.data.decode())
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["anzeige_flaechensuche"])

    # --- Lost Update ---------------------------------------------------------------

    def test_lost_update_zweiter_richter_ueberschreibt_nicht(self):
        self._anmelden()
        richter_a = self._seite()
        richter_b = self._seite()
        richter_a[f"suche_{self.T}_{self.dk}"], richter_a[f"anzeige_{self.T}_{self.dk}"] = "50", "30"
        self._speichern(richter_a)
        # B hat die alte (leere) Seite geladen und ändert dieselbe Disziplin sowie eine andere
        richter_b[f"suche_{self.T}_{self.dk}"], richter_b[f"anzeige_{self.T}_{self.dk}"] = "10", "10"
        richter_b[f"suche_{self.F}_{self.dk}"], richter_b[f"anzeige_{self.F}_{self.dk}"] = "44", "22"
        antwort = self._speichern(richter_b)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("inzwischen von jemand anderem geändert", html)
        dk = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((dk["suche_truemmerfeld"], dk["anzeige_truemmerfeld"]), (50, 30))  # A bleibt
        self.assertEqual((dk["suche_flaechensuche"], dk["anzeige_flaechensuche"]), (44, 22))  # B's andere Disziplin
        neu = _FormularLeser()
        neu.feed(html)
        self.assertEqual(neu.daten[f"suche_{self.T}_{self.dk}"], "10")  # die eigene Eingabe bleibt (Marco 25.12.2026)
        self.assertIn("aktuell Suche/Anzeige: 50/30", html)
        self.assertIn("deine Eingabe 10/10", html)

    def test_lost_update_bei_status(self):
        self._anmelden()
        seite_b = self._seite()
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")  # Richter A
        seite_b[f"dq_{self.ed}"] = "1"
        antwort = self._speichern(seite_b)
        self.assertIn("inzwischen von jemand anderem geändert", antwort.data.decode())
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"]), (0, 1))

    def test_punkte_nach_fremder_disqualifikation_werden_nicht_geschrieben(self):
        self._anmelden()
        seite_b = self._seite()
        db.setze_ergebnis_status(self.conn, self.ed, True, False)  # Richter A
        seite_b[f"suche_{self.F}_{self.ed}"], seite_b[f"anzeige_{self.F}_{self.ed}"] = "40", "20"
        antwort = self._speichern(seite_b)
        self.assertIn("inzwischen von jemand anderem geändert", antwort.data.decode())
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_unveraenderte_felder_ueberschreiben_fremde_aenderungen_nicht(self):
        self._anmelden()
        seite_b = self._seite()
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 33, 11)  # Richter A
        antwort = self._speichern(seite_b)  # B ändert nichts
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 33)

    # --- Disqualifiziert / Abbruch ---------------------------------------------------

    def test_disqualifiziert_wird_gesetzt_und_speichert_punkte_der_zeile_mit(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 30, 20)
        self._anmelden()
        daten = self._seite()
        daten[f"dq_{self.ed}"] = "1"
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "5", ""
        # Unvollständige Punkte werden gemeldet statt still verworfen; das Feld bleibt bearbeitbar.
        html = self._speichern(daten).data.decode()
        self.assertIn("Bitte Suche UND Anzeige eintragen", html)
        self.assertNotRegex(html, rf'name="suche_{self.F}_{self.ed}"[^>]*readonly')
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"], 0)
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "40", "20"
        antwort = self._speichern(daten)
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual(ergebnis["disqualifiziert"], 1)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (40, 20))
        # gesperrte Zeile: Felder nur lesbar, Punkte bleiben sichtbar
        html = self.client.get("/ergebnisse").data.decode()
        self.assertRegex(html, rf'name="suche_{self.F}_{self.ed}"[^>]*readonly')
        # Häkchen wieder weg: Punkte sind weiter da
        daten = self._seite()
        del daten[f"dq_{self.ed}"]
        self._speichern(daten)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (0, 40))

    def test_abbruch_mit_grund_laesst_teilbewertung_zu(self):
        self._anmelden()
        daten = self._seite()
        daten[f"abbruch_{self.dk}"] = "verletzung_hund"
        daten[f"suche_{self.T}_{self.dk}"], daten[f"anzeige_{self.T}_{self.dk}"] = "30", "20"
        self._speichern(daten)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["abbruch"], ergebnis["abbruch_grund"]), (1, "verletzung_hund"))
        self.assertEqual(ergebnis["suche_truemmerfeld"], 30)
        # Abbruch zurücknehmen
        daten = self._seite()
        daten[f"abbruch_{self.dk}"] = ""
        self._speichern(daten)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["abbruch"], ergebnis["abbruch_grund"]), (0, None))

    def test_abbruch_ohne_grund_wird_abgelehnt(self):
        self._anmelden()
        daten = self._seite()
        daten[f"abbruch_{self.ed}"] = "ohne_grund"
        antwort = self._speichern(daten)
        self.assertIn("Abbruch braucht einen Grund", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["abbruch"], 0)

    def test_unbekannter_abbruchgrund_wird_abgelehnt(self):
        self._anmelden()
        daten = self._seite()
        daten[f"abbruch_{self.ed}"] = "Quatsch"
        antwort = self._speichern(daten)
        self.assertIn("Unbekannter Abbruchgrund", antwort.data.decode())

    def test_alter_abbruch_ohne_grund_bleibt_erhalten_und_sperrt_punkte(self):
        self.conn.execute("UPDATE ergebnisse SET abbruch = 1, abbruch_grund = NULL WHERE teilnehmer_id = ?", (self.ed,))
        self.conn.commit()
        self._anmelden()
        daten = self._seite()
        self.assertEqual(daten[f"abbruch_{self.ed}"], "ohne_grund")
        self.assertIn("Abbruch (ohne Grund, Altdaten)", self.client.get("/ergebnisse").data.decode())
        self.assertEqual(self._speichern(daten).status_code, 302)  # unverändert: kein Fehler
        daten[f"dq_{self.ed}"] = "1"
        self._speichern(daten)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"], ergebnis["abbruch_grund"]), (1, 1, None))

    # --- Rechte und Sicherheit -------------------------------------------------------

    def test_nicht_angemeldet_wird_zum_login_geleitet(self):
        antwort = self.client.get("/ergebnisse")
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].endswith("/"))
        antwort = self.client.post("/ergebnisse", data={f"geladen_{self.ed}": "x"})
        self.assertEqual(antwort.status_code, 302)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_ohne_gewaehlten_termin_geht_es_zur_terminauswahl(self):
        self.termine = [_termin_info(_TEST_SCHEMA), _termin_info("termin_zwei", id=2)]
        self._anmelden()
        antwort = self.client.get("/ergebnisse")
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("/termin-waehlen", antwort.headers["Location"])

    def test_post_ohne_csrf_token_wird_abgelehnt(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        daten.pop("csrf_token")
        # FlaskClient.post direkt: umgeht das automatische Token des _CsrfTestClient
        antwort = FlaskClient.post(self.client, "/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 403)
        antwort = FlaskClient.post(self.client, "/ergebnisse", data={**daten, "csrf_token": "falsch"})
        self.assertEqual(antwort.status_code, 403)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_viele_formularfelder_nur_fuer_angemeldete(self):
        felder = {f"feld_{n}": "1" for n in range(1500)}  # über Werkzeugs Standardgrenze (1000)
        # Nicht angemeldet: es gelten die Standardgrenzen, die Anfrage wird abgelehnt, bevor das
        # CSRF-Token zählt (413 statt 403).
        # (Die Feldgrenze gilt nur für multipart-Formulare, wie sie die Tabelle sendet.)
        antwort = FlaskClient.post(
            app_web.app.test_client(), "/ergebnisse", data=felder, content_type="multipart/form-data")
        self.assertEqual(antwort.status_code, 413)
        # Angemeldet: die höhere Grenze gilt, die Anfrage kommt bis zur normalen Prüfung.
        self._anmelden()
        antwort = FlaskClient.post(self.client, "/ergebnisse", data=felder, content_type="multipart/form-data")
        self.assertEqual(antwort.status_code, 403)  # CSRF-Token fehlt, aber nicht 413

    def test_rolle_eintragen_darf_die_tabelle_nutzen(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)
        with self.client.session_transaction() as sitzung:
            self.assertEqual(sitzung.get("benutzername"), "helfer")
            self.assertFalse(sitzung.get("ist_admin"))
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        daten[f"abbruch_{self.dk}"] = "ungehorsam"
        self.assertEqual(self._speichern(daten).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 45)
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["abbruch_grund"], "ungehorsam")

    def test_fremde_oder_nicht_teilnehmende_ids_werden_ignoriert(self):
        keine = self._teilnehmer("Fehlt", "Dora", "Nix", "ED", 1, 4, "Trümmerfeld")
        db.setze_keine_teilnahme(self.conn, keine, True)
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "45", "25"
        for fremd in (999999, keine):
            daten[f"geladen_{fremd}"] = ",|0|"
            daten[f"suche_{self.T}_{fremd}"], daten[f"anzeige_{self.T}_{fremd}"] = "10", "10"
            daten[f"dq_{fremd}"] = "1"
        daten["geladen_abc"] = "x"
        daten["geladen_-5"] = "x"
        antwort = self._speichern(daten)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Gespeichert: 1 Teilnehmer.", html)
        self.assertIn("2 Zeilen gehören nicht (mehr) zu diesem Termin", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 45)
        ergebnis = db.get_ergebnis(self.conn, keine)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_truemmerfeld"]), (0, None))
        self.assertIsNone(db.get_ergebnis(self.conn, 999999))

    def test_manipulierte_geladen_felder_fuehren_nicht_zum_absturz(self):
        self._anmelden()
        daten = self._seite()
        for kaputt in ("", "quatsch", "1,2|3,4|5,6|1|x", "|||"):
            db.eintragen_ergebnis(self.conn, self.dk, self.T, 41, 21)
            daten[f"geladen_{self.dk}"] = kaputt
            daten[f"suche_{self.T}_{self.dk}"], daten[f"anzeige_{self.T}_{self.dk}"] = "11", "12"
            antwort = self._speichern(daten)
            self.assertEqual(antwort.status_code, 200)  # Vergleichsstand unlesbar: ein Konflikt
            self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 41)
            neu = {**_FormularLeser_daten(antwort.data.decode()), f"uebernehmen_{self.dk}": "1"}
            self.assertEqual(self._speichern(neu).status_code, 302)
            self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 11)

    def test_tabelle_laesst_sich_ohne_javascript_und_mit_festem_kopf_ausliefern(self):
        self._anmelden()
        antwort = self.client.get("/ergebnisse")
        html = antwort.data.decode()
        self.assertNotIn("<script", html)
        self.assertIn("position:sticky", _ohne_leerraum(html))
        self.assertRegex(html, r"\.tabellenrahmen\s*\{[^}]*overflow:\s*auto;")  # seit U5 in beide Richtungen
        self.assertIn("script-src 'none'", antwort.headers["Content-Security-Policy"])

    def test_navigation_und_links_zwischen_liste_und_tabelle(self):
        self._anmelden()
        liste = self.client.get("/teilnehmer").data.decode()
        self.assertIn('href="/ergebnisse"', liste)
        tabelle = self.client.get("/ergebnisse").data.decode()
        self.assertIn('href="/teilnehmer"', tabelle)

    # --- Große Zahl Zeilen -----------------------------------------------------------

    def test_viele_zeilen_werden_in_einer_transaktion_gespeichert(self):
        for i in range(250):
            self._teilnehmer(f"Viel{i:03d}", "X", f"Hund{i}", "DK", 1, 100 + i)
        self._anmelden()
        daten = self._seite()
        ids = [int(k[len("geladen_"):]) for k in daten if k.startswith("geladen_")]
        self.assertEqual(len(ids), 253)
        self.assertGreater(len(daten), 1000)  # mehr als Werkzeugs Standardgrenze für Formularfelder
        for tid in ids:
            daten[f"suche_{self.T}_{tid}"], daten[f"anzeige_{self.T}_{tid}"] = "20", "10"
        antwort = self._speichern(daten, follow_redirects=True)
        self.assertEqual(antwort.status_code, 200)
        # alle außer self.ed (ED Flächensuche: das Feld für Trümmerfeld gibt es dort nicht)
        self.assertIn("Gespeichert: 252 Teilnehmer.", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, max(ids))["suche_truemmerfeld"], 20)

    def test_sammelspeichern_sperrt_die_zeilen_vor_dem_schreiben(self):
        tid = self._teilnehmer("Reihe", "X", "Hund", "ED", 1, 100, "Trümmerfeld")
        self._anmelden()
        for grenze, erwartet in ((0, ["sperren", "schreiben"]), (200, ["schreiben"])):
            with self.subTest(grenze=grenze):
                daten = self._seite()
                daten[f"suche_{self.T}_{tid}"], daten[f"anzeige_{self.T}_{tid}"] = "20", str(10 + len(erwartet))
                ablauf, echt = [], db.eintragen_ergebnis

                def schreiben(*args, **kwargs):
                    ablauf.append("schreiben")
                    return echt(*args, **kwargs)

                with patch_web("_TABELLE_SAMMELSPEICHERN_UEBER", grenze), \
                        patch.object(db, "ergebnisse_sperren", lambda conn: ablauf.append("sperren")), \
                        patch.object(db, "eintragen_ergebnis", schreiben):
                    self._speichern(daten)
                self.assertEqual(ablauf, erwartet)

    def test_sammelspeichern_rollt_bei_einem_fehler_alles_zurueck(self):
        for i in range(210):
            self._teilnehmer(f"Viel{i:03d}", "X", f"Hund{i}", "ED", 1, 100 + i, "Trümmerfeld")
        self._anmelden()
        daten = self._seite()
        ids = [int(k[len("geladen_"):]) for k in daten if k.startswith("geladen_")]
        for tid in ids:
            daten[f"suche_{self.T}_{tid}"], daten[f"anzeige_{self.T}_{tid}"] = "20", "10"
        echt = db.eintragen_ergebnis
        zaehler = {"n": 0}

        def fehlerhaft(*args, **kwargs):
            zaehler["n"] += 1
            if zaehler["n"] == 100:  # CHECK-Verletzung mitten im Sammelspeichern
                return echt(args[0], args[1], args[2], 999, 999, **kwargs)
            return echt(*args, **kwargs)

        with patch.object(db, "eintragen_ergebnis", fehlerhaft), self.assertRaises(sqlite3.IntegrityError):
            self._speichern(daten)
        gespeichert = [r for r in db.ergebnisse_je_teilnehmer(self.conn).values() if r["suche_truemmerfeld"] is not None]
        self.assertEqual(gespeichert, [])


class TestBewertungsbogen(_AppWebTestBasis):
    """Online-Bewertungsbogen /bewertungsbogen/<id>/<Disziplin> (Marco 18.11.2026): Anzeige, Speichern
    in die Ergebnisspalten, Validierung, Lost-Update-Schutz, Notiz, Rechte und die Knöpfe in der
    Ergebnistabelle."""

    T, F, B = db.ALLE_DISZIPLINEN  # Trümmerfeld, Flächensuche, Behältnisstrecke

    def setUp(self):
        super().setUp()
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", "ED", 1, 1, "Flächensuche")
        self.dk = self._teilnehmer("Beispiel", "Bernd", "Bello", "DK", 2, 2)
        self.ed2 = self._teilnehmer("Probe", "Cora", "Luna", "ED", 3, 3, "Trümmerfeld")
        self.conn.execute(
            "UPDATE teilnehmer SET gegenstand_1 = ?, gegenstand_1_disziplin = ? WHERE id = ?",
            ("Metallröhrchen", self.F, self.ed))
        self.conn.execute(
            "UPDATE teilnehmer SET gegenstand_1 = ?, gegenstand_1_disziplin = ?, gegenstand_2 = ?, gegenstand_2_disziplin = ? WHERE id = ?",
            ("Holzwürfel", self.T, "Stoffball", self.B, self.dk))
        self.conn.commit()

    def _teilnehmer(self, nachname, vorname, hund, art, stufe, nr, disziplin=None):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=stufe,
            disziplin=disziplin, startnummer=nr,
        ))

    @staticmethod
    def _pfad(tid, disziplin, filter_=""):
        return f"/bewertungsbogen/{tid}/{quote(disziplin)}{filter_}"

    _seite = TestErgebnistabelle._seite  # Formular der Ergebnistabelle lesen (Knopf „Bogen“)

    def _bogen(self, tid, disziplin, client=None) -> dict:
        antwort = (client or self.client).get(self._pfad(tid, disziplin))
        self.assertEqual(antwort.status_code, 200)
        leser = _FormularLeser()
        leser.feed(antwort.data.decode())
        return leser.daten

    def _senden(self, daten, tid, disziplin, **kw):
        return self.client.post(self._pfad(tid, disziplin), data=daten, **kw)

    def _punkte(self, daten, tid, disziplin, suche, anzeige):
        daten[f"suche_{disziplin}_{tid}"], daten[f"anzeige_{disziplin}_{tid}"] = suche, anzeige

    # --- Anzeige ---------------------------------------------------------------------

    def test_zeigt_den_bogen_einer_ed_disziplin(self):
        self._anmelden()
        antwort = self.client.get(self._pfad(self.ed, self.F))
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Bewertungsbogen SHS – Spürhundsport", html)
        # Der Punktebereich steht in einem eigenen Element, damit „(0-60)“ nie umbricht.
        for text in ("Muster, Anna", "Rex", "Flächensuche", "Metallröhrchen",
                     'Suchleistung – Punktzahl <span class="bereich">(0-60)</span>',
                     'Anzeige – Punktzahl <span class="bereich">(0-40)</span>', "Disqualifiziert",
                     "Notiz zum Bogen (Besonderheiten)", "Speichern und zurück zur Tabelle"):
            self.assertIn(text, html)
        self.assertIn("Gesamtpunktzahl Flächensuche", html)
        daten = self._bogen(self.ed, self.F)
        for name in (f"suche_{self.F}_{self.ed}", f"anzeige_{self.F}_{self.ed}", f"geladen_{self.ed}",
                     f"geladen_notiz_{self.ed}", f"notiz_{self.ed}", f"abbruch_{self.ed}", "csrf_token"):
            self.assertIn(name, daten)

    @unittest.skipUnless(_EDGE, "braucht Microsoft Edge")
    def test_punktefelder_stehen_auf_gleicher_hoehe(self):
        """Bilder zum Handbuch 25.12.2026: „(0-60)“ brach mitten im Bereich um, und das Feld der Suche stand
        tiefer als das der Anzeige. Gemessen in Edge, am Handy (360 px) ohne seitliches Rollen; auch mit
        Fehlerhinweis unter einem der Felder."""
        self._anmelden()
        seite = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        zu_hoch = seite.replace('id="suche"', 'id="suche" data-hoch')
        rahmen = "".join(
            f'<iframe data-breite="{breite}" style="width:{breite}px;height:3000px;border:0" srcdoc="{escape(html)}"></iframe>'
            for breite in (360, 700, 900) for html in (seite, zu_hoch))
        # Seite je Teilnehmer: dieselben Auswahlfelder mit langen Gründen, hier zählt nur die Breite am Handy
        einzelseite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
        self.assertIn('class="status-auswahl"', einzelseite)
        rahmen += f'<iframe id="einzelseite" style="width:360px;height:3000px;border:0" srcdoc="{escape(einzelseite)}"></iframe>'
        # onload wartet auch auf die Rahmen. Die letzten beiden Werte: in wie vielen Zeilen der Bereich steht.
        messen = """<script>onload = () => {
            const einzelseite = document.getElementById("einzelseite").contentDocument.documentElement;
            const werte = [...document.querySelectorAll("iframe[data-breite]")].map(f => {
              const d = f.contentDocument, hoch = d.querySelector("[data-hoch]");
              if (hoch) hoch.value = 84;
              const oben = id => Math.round(d.getElementById(id).getBoundingClientRect().top);
              const zeilen = [...d.querySelectorAll(".bogen-punkte label")].map(label => {
                const texte = d.createTreeWalker(label, NodeFilter.SHOW_TEXT), bereich = d.createRange();
                let text;
                while ((text = texte.nextNode()) && !text.data.includes("(0-"));
                bereich.setStart(text, text.data.indexOf("(0-"));
                bereich.setEnd(text, text.data.indexOf(")") + 1);
                return new Set([...bereich.getClientRects()].map(r => Math.round(r.top))).size;
              });
              return [f.dataset.breite, oben("suche"), oben("anzeige"),
                      d.documentElement.scrollWidth, d.documentElement.clientWidth, ...zeilen].join(" ");
            });
            document.body.innerHTML = "<pre id=ergebnis>" + werte.join(";") + "|" + einzelseite.scrollWidth + "</pre>";
          }</script>"""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as ordner:
            datei = Path(ordner) / "seite.html"
            datei.write_text(f"<!DOCTYPE html><meta charset=utf-8><body>{rahmen}{messen}", encoding="utf-8")
            dom = subprocess.run(
                [_EDGE, "--headless=new", "--disable-gpu", f"--user-data-dir={Path(ordner) / 'profil'}",
                 "--virtual-time-budget=5000", "--dump-dom", datei.as_uri()],
                capture_output=True, timeout=60, check=True).stdout.decode("utf-8", "replace")
        treffer = re.search(r"<pre id=\"ergebnis\">([^<]+)</pre>", dom)
        self.assertIsNotNone(treffer, dom[-500:])
        bogen, einzelseite_breite = treffer.group(1).split("|")
        self.assertLessEqual(int(einzelseite_breite), 360)
        werte = [[int(w) for w in zeile.split()] for zeile in bogen.split(";")]
        self.assertEqual([w[0] for w in werte], [360, 360, 700, 700, 900, 900])
        for breite, suche, anzeige, inhalt, sichtbar, zeilen_suche, zeilen_anzeige in werte:
            with self.subTest(breite=breite):
                self.assertEqual((zeilen_suche, zeilen_anzeige), (1, 1))
                self.assertLessEqual(inhalt, sichtbar)
                self.assertEqual(suche, anzeige)  # seit 25.12.2026 auch am Handy nebeneinander

    def test_zeigt_bei_dk_nur_die_gewaehlte_disziplin_mit_ihrem_gegenstand(self):
        self._anmelden()
        html = self.client.get(self._pfad(self.dk, self.T)).data.decode()
        self.assertIn("Holzwürfel", html)
        self.assertNotIn("Stoffball", html)
        daten = self._bogen(self.dk, self.T)
        self.assertIn(f"suche_{self.T}_{self.dk}", daten)
        self.assertNotIn(f"suche_{self.F}_{self.dk}", daten)
        self.assertNotIn(f"suche_{self.B}_{self.dk}", daten)
        self.assertIn("Stoffball", self.client.get(self._pfad(self.dk, self.B)).data.decode())
        # ohne zugeordneten Gegenstand entfällt die Zeile (UX-Test Web 19.11.2026, D4: „nicht hinterlegt“ war unklar)
        html = self.client.get(self._pfad(self.dk, self.F)).data.decode()
        self.assertNotIn("nicht hinterlegt", html)
        self.assertNotIn("Zu suchender Gegenstand", html)

    def test_dreikampf_lk1_zeigt_den_einen_gegenstand_bei_jeder_disziplin(self):
        # Frage 80/81 (24.12.2026): ein Suchgegenstand für alle drei Disziplinen, auch ohne Zuordnung.
        tid = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Beispiel", vorname="Jan", rufname_hund="Bella", art="DK", stufe=1, startnummer=977,
            gegenstand_1="Lederball"))
        self._anmelden()
        for disziplin in (self.T, self.F, self.B):
            self.assertIn("<dd>Lederball</dd>", self.client.get(self._pfad(tid, disziplin)).data.decode())

    def test_bogen_zeigt_hinweis_bei_ungueltigen_punkten_und_erklaert_hf(self):
        # UX-Test Web 19.11.2026 (B4, D3): Hinweis direkt am Feld (per CSS bei :invalid sichtbar).
        self._anmelden()
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertIn('<p class="feld-hinweis" id="hinweis-suche">Bitte eine ganze Zahl von 0 bis 60 eintragen.</p>', html)
        self.assertIn('<p class="feld-hinweis" id="hinweis-anzeige">Bitte eine ganze Zahl von 0 bis 40 eintragen.</p>', html)
        self.assertIn('aria-describedby="hinweis-suche"', html)
        self.assertIn(_ohne_leerraum("input:invalid + .feld-hinweis { display: block; }"), _ohne_leerraum(html))
        self.assertIn("„HF“ = Hundeführer bzw.", html)  # seit W6 (12/2026) ohne eigene Kopie der Listentexte
        # A4: feste Kopfleiste ab Tablet-Breite
        self.assertIn(_ohne_leerraum("header { position: sticky; top: 0; z-index: 20; }"), _ohne_leerraum(html))

    def test_gemeinsame_bausteine_auf_einzelseite_bogen_und_tabelle(self):
        # U17: Abbruch-Auswahl, Erklärtext und Zahlenfeld kommen aus templates/_bausteine.html.
        self._anmelden()
        einzel = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
        bogen = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        tabelle = self.client.get("/ergebnisse").data.decode()
        for html in (einzel, bogen, tabelle):
            self.assertIn('<option value="">kein Abbruch</option>', html)
        for html in (einzel, bogen):
            self.assertIn('class="status-erklaerung"', html)
            self.assertIn("„HF“ = Hundeführer bzw.", html)
            self.assertIn('class="feld-hinweis"', html)
        self.assertIn("nicht nur für diese Disziplin", bogen)
        self.assertNotIn("nicht nur für diese Disziplin", einzel)
        self.assertIn('aria-describedby="hinweis-suche-1"', einzel)
        # Dreikampf: drei Disziplinen auf einer Seite - jede ID nur einmal, jeder Verweis hat ein Ziel.
        dk_seite = self.client.get(f"/teilnehmer/{self.dk}").data.decode()
        ids = re.findall(r'\bid="([^"]+)"', dk_seite)
        self.assertEqual(len(ids), len(set(ids)), ids)
        for verweis in re.findall(r'(?:for|aria-describedby)="([^"]+)"', dk_seite):
            self.assertIn(verweis, ids)

    def test_bogen_aus_der_liste_fuehrt_zur_liste_zurueck(self):
        self._anmelden()
        pfad = self._pfad(self.ed, self.F, "?von=liste")
        html = self.client.get(pfad).data.decode()
        self.assertIn("Speichern und zurück zur Teilnehmerliste", html)
        self.assertIn('href="/teilnehmer">Abbrechen', html)
        daten = self._bogen(self.ed, self.F)
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "40", "30"
        daten["weiter"] = "tabelle"
        antwort = self.client.post(pfad, data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(antwort.headers["Location"], f"/teilnehmer?gespeichert={self.ed}&aenderung=1")

    # --- „Speichern, nächster Start“ (Marco 21.11.2026, „Schiefer und Signal“) -----------------

    @staticmethod
    def _parameter(ziel: str) -> dict:
        from urllib.parse import parse_qs, urlsplit
        return {k: v[0] for k, v in parse_qs(urlsplit(ziel).query).items()}

    def test_naechster_start_ist_hauptknopf_und_steht_zuerst(self):
        self._anmelden()
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertIn('<button type="submit" name="weiter" value="naechster" aria-describedby="naechster-hinweis">'
                      'Speichern, nächster Start</button>', html)
        self.assertIn(">Nur speichern</button>", html)
        # Die Eingabetaste löst den ersten Knopf des Formulars aus.
        self.assertLess(html.index('value="naechster"'), html.index('value="tabelle"'))
        self.assertIn('value="tabelle" class="knopf-sekundaer"', html)
        # Persona Heinz (21.11.2026): wer als Nächstes kommt; „Abbrechen“ als Textlink, nicht als Knopf.
        self.assertIn('id="naechster-hinweis"><span class="kuerzbar">Danach: Start-Nr. 2, Beispiel, Bernd (Bello)</span></p>', html)
        self.assertIn('<p class="abbrechen"><a href="', html)
        self.assertNotIn('class="knopf knopf-sekundaer" href="/ergebnisse', html)
        # Der Hinweis folgt dem Tabellenfilter wie der Knopf selbst (Nr. 1 ist bei q=Rex der einzige).
        gefiltert = self.client.get(self._pfad(self.ed, self.F, "?q=Rex")).data.decode()
        self.assertIn("Das ist der letzte Start in dieser Disziplin", gefiltert)
        # Namen werden maskiert.
        self.conn.execute("UPDATE teilnehmer SET nachname = ? WHERE id = ?", ("<b>Bei</b>", self.dk))
        self.conn.commit()
        maskiert = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertIn("Danach: Start-Nr. 2, &lt;b&gt;Bei&lt;/b&gt;, Bernd (Bello)", maskiert)
        self.assertNotIn("<b>Bei</b>", maskiert)
        letzter = self.client.get(self._pfad(self.dk, self.F, "?von=liste")).data.decode()
        self.assertIn("Das ist der letzte Start in dieser Disziplin - danach geht es zurück zur Teilnehmerliste.",
                      letzter)

    def test_naechster_start_geht_zur_naechsten_startnummer_derselben_disziplin(self):
        self._anmelden()
        pfad = self._pfad(self.ed, self.F, "?von=liste")
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "40", "30")
        daten["weiter"] = "naechster"
        antwort = self.client.post(pfad, data=daten)
        self.assertEqual(antwort.status_code, 302)
        ziel = antwort.headers["Location"]
        self.assertTrue(ziel.startswith(self._pfad(self.dk, self.F, "?")), ziel)
        self.assertEqual(self._parameter(ziel), {"vorher": str(self.ed), "gespeichert": "1", "von": "liste"})
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 40)
        html = self.client.get(ziel).data.decode()
        self.assertIn("Gespeichert: Start-Nr. 1, Muster, Anna. Weiter mit dem nächsten Start.", html)
        self.assertIn("Beispiel, Bernd", html)  # der Bogen zeigt schon den nächsten Start

    def test_naechster_start_ueberspringt_teilnehmer_ohne_diese_disziplin(self):
        self._anmelden()
        daten = self._bogen(self.dk, self.T)
        daten["weiter"] = "naechster"
        ziel = self._senden(daten, self.dk, self.T).headers["Location"]
        # Nr. 1 (ED Flächensuche) hat kein Trümmerfeld; nach Nr. 2 (DK) kommt Nr. 3 (ED Trümmerfeld).
        self.assertTrue(ziel.startswith(self._pfad(self.ed2, self.T, "?")), ziel)
        self.assertEqual(self._parameter(ziel)["gespeichert"], "0")
        self.assertIn("Keine Änderungen zu speichern (Start-Nr. 2, Beispiel, Bernd). Weiter mit dem nächsten Start.",
                      self.client.get(ziel).data.decode())

    def test_naechster_start_nach_dem_letzten_zurueck_mit_hinweis(self):
        self._anmelden()
        hinweis = "Das war der letzte Start in dieser Disziplin."
        # aus der Liste
        daten = self._bogen(self.dk, self.F)
        daten["weiter"] = "naechster"
        ziel = self._senden(daten, self.dk, self.F, query_string={"von": "liste"}).headers["Location"]
        self.assertTrue(ziel.startswith("/teilnehmer?"), ziel)
        self.assertEqual(self._parameter(ziel), {"gespeichert": str(self.dk), "aenderung": "0", "letzter": "1"})
        self.assertIn(hinweis, self.client.get(ziel).data.decode())
        # von der Seite des Teilnehmers
        ziel = self._senden(daten, self.dk, self.F, query_string={"von": "teilnehmer"}).headers["Location"]
        self.assertTrue(ziel.startswith(f"/teilnehmer/{self.dk}?"), ziel)
        self.assertIn(hinweis, self.client.get(ziel).data.decode())
        # aus der Tabelle: zur Zeile, Hinweis in der Meldung
        ziel = self._senden(daten, self.dk, self.F).headers["Location"]
        self.assertTrue(ziel.startswith("/ergebnisse?") and ziel.endswith(f"#zeile-{self.dk}"), ziel)
        self.assertEqual(self._parameter(ziel.split("#")[0])["letzter"], "1")
        self.assertIn(hinweis, self.client.get(ziel).data.decode())
        # ohne ?letzter=1 kein Hinweis
        self.assertNotIn(hinweis, self.client.get(f"/teilnehmer?gespeichert={self.dk}&aenderung=0").data.decode())

    def test_naechster_start_blaettert_innerhalb_des_tabellenfilters(self):
        """Marco 21.11.2026: aus einer gefilterten Tabelle nur unter den gefilterten Teilnehmern."""
        self._anmelden()
        neu = self._teilnehmer("Weiter", "Wanda", "Wega", "ED", 1, 4, "Trümmerfeld")
        daten = self._bogen(self.ed2, self.T)
        daten["weiter"] = "naechster"
        # Ohne Filter folgt auf Nr. 3 (Luna) die Nr. 4 (Wega).
        ohne = self.client.post(self._pfad(self.ed2, self.T), data=daten).headers["Location"]
        self.assertTrue(ohne.startswith(self._pfad(neu, self.T, "?")), ohne)
        # Mit Filter q=Luna steht nur Nr. 3 in der Tabelle: sie ist der letzte Start, zurück zur
        # gefilterten Tabelle mit Hinweis.
        mit = self.client.post(self._pfad(self.ed2, self.T, "?q=Luna"), data=daten).headers["Location"]
        self.assertTrue(mit.startswith("/ergebnisse?") and mit.endswith(f"#zeile-{self.ed2}"), mit)
        self.assertEqual(self._parameter(mit.split("#")[0]), {"gespeichert": "0", "letzter": "1", "q": "Luna"})
        # Der Filter bleibt beim Weiterblättern erhalten (Rückweg des nächsten Bogens).
        daten_dk = self._bogen(self.dk, self.T)
        daten_dk["weiter"] = "naechster"
        weiter = self.client.post(self._pfad(self.dk, self.T, "?lk=DK%20LK%202"), data=daten_dk).headers["Location"]
        self.assertEqual(self._parameter(weiter.split("#")[0])["letzter"], "1")  # nur Nr. 2 ist DK LK 2

    def test_naechster_start_ueberspringt_abgemeldete_und_ohne_nummer_am_ende(self):
        self._anmelden()
        ohne_nr = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Ohne", vorname="Nummer", rufname_hund="Nix", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=None))
        abgemeldet = self._teilnehmer("Fort", "Fritz", "Fips", "ED", 1, 4, "Trümmerfeld")
        self.conn.execute("UPDATE teilnehmer SET keine_teilnahme = 1 WHERE id = ?", (abgemeldet,))
        self.conn.commit()
        daten = self._bogen(self.ed2, self.T)
        daten["weiter"] = "naechster"
        # Nr. 3 -> (Nr. 4 abgemeldet, übersprungen) -> Teilnehmer ohne Startnummer am Ende
        ziel = self._senden(daten, self.ed2, self.T).headers["Location"]
        self.assertTrue(ziel.startswith(self._pfad(ohne_nr, self.T, "?")), ziel)
        daten = self._bogen(ohne_nr, self.T)
        daten["weiter"] = "naechster"
        ziel = self._senden(daten, ohne_nr, self.T).headers["Location"]
        self.assertEqual(self._parameter(ziel.split("#")[0])["letzter"], "1")
        # Bestätigung ohne „Start-Nr.“, wenn der gerade gespeicherte Teilnehmer keine hat
        html = self.client.get(self._pfad(self.dk, self.T, f"?vorher={ohne_nr}&gespeichert=1")).data.decode()
        self.assertIn("Gespeichert: Ohne, Nummer. Weiter mit dem nächsten Start.", html)

    def test_naechster_start_bei_konflikt_bleibt_der_bogen(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 50, 30)  # ein anderer war schneller
        self._punkte(daten, self.ed, self.F, "40", "20")
        daten["weiter"] = "naechster"
        antwort = self._senden(daten, self.ed, self.F)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn('class="fehler warnung"', antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 50)

    def test_naechster_start_bei_fehler_bleibt_der_bogen(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "84", "30")
        daten["weiter"] = "naechster"
        antwort = self._senden(daten, self.ed, self.F)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Es wurde nichts gespeichert", antwort.data.decode())

    def test_vorheriger_start_ungueltige_werte_zeigen_die_normale_meldung(self):
        self._anmelden()
        for unsinn in ("x", "<b>", "9999999999", "999999"):
            html = self.client.get(self._pfad(self.dk, self.F, f"?vorher={quote(unsinn)}&gespeichert=1")).data.decode()
            self.assertIn("Gespeichert: Start-Nr. 2, Beispiel, Bernd.", html)  # W17/W21 (12/2026)
            self.assertNotIn("Weiter mit dem nächsten Start", html)

    def test_bogen_von_der_einzelseite_fuehrt_dorthin_zurueck(self):
        self._anmelden()
        pfad = self._pfad(self.ed, self.F, "?von=teilnehmer")
        html = self.client.get(pfad).data.decode()
        self.assertIn("Speichern und zurück zur Seite des Teilnehmers", html)
        self.assertIn(f'href="/teilnehmer/{self.ed}">Abbrechen', html)
        daten = self._bogen(self.ed, self.F)
        daten["weiter"] = "tabelle"
        antwort = self.client.post(pfad, data=daten)
        self.assertEqual(antwort.headers["Location"], f"/teilnehmer/{self.ed}?gespeichert=0")
        self.assertIn("Keine Änderungen im Bewertungsbogen zu speichern.",
                      self.client.get(antwort.headers["Location"]).data.decode())
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "40", "30"
        antwort = self.client.post(pfad, data=daten)
        self.assertEqual(antwort.headers["Location"], f"/teilnehmer/{self.ed}?gespeichert=1")
        self.assertIn("Bewertungsbogen gespeichert.", self.client.get(antwort.headers["Location"]).data.decode())
        for unsinn in ("2", "<b>", "1x"):  # andere Werte zeigen nichts
            html = self.client.get(f"/teilnehmer/{self.ed}?gespeichert={unsinn}").data.decode()
            self.assertNotIn("Bewertungsbogen gespeichert", html)
            self.assertNotIn("Keine Änderungen im Bewertungsbogen", html)

    def test_bogen_speichern_behaelt_die_herkunft_und_verwirft_tabellenfilter(self):
        self._anmelden()
        pfad = self._pfad(self.ed, self.F, "?von=liste&q=rex&lk=x")
        html = self.client.get(pfad).data.decode()
        self.assertIn(f'action="{self._pfad(self.ed, self.F, "?von=liste")}"', html)
        daten = self._bogen(self.ed, self.F)
        daten["weiter"] = "bogen"
        antwort = self.client.post(self._pfad(self.ed, self.F, "?von=liste"), data=daten)
        ziel = antwort.headers["Location"]
        self.assertTrue(ziel.startswith(self._pfad(self.ed, self.F, "?")), ziel)
        self.assertEqual(sorted(ziel.split("?", 1)[1].split("&")), ["gespeichert=0", "von=liste"])
        # Fehlerfall: Seite bleibt, Formular sendet weiter mit ?von=liste
        daten[f"suche_{self.F}_{self.ed}"] = "84"
        html = self.client.post(self._pfad(self.ed, self.F, "?von=liste"), data=daten).data.decode()
        self.assertIn("Es wurde nichts gespeichert", html)
        self.assertIn(f'action="{self._pfad(self.ed, self.F, "?von=liste")}"', html)

    def test_bogen_unbekannte_herkunft_fuehrt_zur_tabelle(self):
        self._anmelden()
        html = self.client.get(self._pfad(self.ed, self.F, "?von=//evil.example")).data.decode()
        self.assertIn("Speichern und zurück zur Tabelle", html)
        self.assertNotIn("evil", html)

    def test_zeigt_gespeicherte_werte_und_notiz(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.setze_notiz(self.conn, self.ed, self.F, "Ecke links hinten")
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self.assertEqual((daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"]), ("40", "30"))
        self.assertEqual(daten[f"notiz_{self.ed}"], "Ecke links hinten")
        self.assertEqual(daten[f"geladen_notiz_{self.ed}"], "Ecke links hinten")
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertRegex(html, r"Gesamtpunktzahl Flächensuche:\s*<strong>70</strong>")

    def test_ist_ohne_javascript_und_mit_notizfeld_grenze(self):
        self._anmelden()
        antwort = self.client.get(self._pfad(self.ed, self.F))
        html = antwort.data.decode()
        self.assertNotIn("<script", html)
        self.assertIn("script-src 'none'", antwort.headers["Content-Security-Policy"])
        self.assertIn(f'maxlength="{db.NOTIZ_MAX}"', html)

    def test_falsche_disziplin_fremde_id_und_nicht_teilnehmende_sind_404(self):
        keine = self._teilnehmer("Fehlt", "Dora", "Nix", "ED", 1, 4, "Trümmerfeld")
        db.setze_keine_teilnahme(self.conn, keine, True)
        self._anmelden()
        for tid, disziplin in ((self.ed, self.T), (self.ed, self.B), (self.ed2, self.F), (self.dk, "Quatsch"),
                               (999999, self.T), (keine, self.T)):
            self.assertEqual(self.client.get(self._pfad(tid, disziplin)).status_code, 404, (tid, disziplin))
            self.assertEqual(self.client.post(self._pfad(tid, disziplin), data={}).status_code, 404, (tid, disziplin))

    # --- Speichern -------------------------------------------------------------------

    def test_speichern_schreibt_punkte_in_die_ergebnisspalten_und_zeigt_gesamt_und_wertnote(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "55", "35")
        antwort = self._senden(daten, self.ed, self.F)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn(self._pfad(self.ed, self.F), antwort.headers["Location"])
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (55, 35))
        html = self.client.get(antwort.headers["Location"]).data.decode()
        # W17/W21 (12/2026): Bestätigung mit Start-Nr., Gesamtpunktzahl und Status
        self.assertIn("Gespeichert: Start-Nr. 1, Muster, Anna. Gesamtpunktzahl Flächensuche: 90, Status: gespeichert.",
                      html)
        self.assertRegex(html, r"Gesamtpunktzahl Flächensuche:\s*<strong>90</strong>")
        self.assertIn("Wertnote Flächensuche", html)
        self.assertIn("gespeichert", html)
        # dieselben Werte stehen in der Ergebnistabelle
        tabelle = _FormularLeser()
        tabelle.feed(self.client.get("/ergebnisse").data.decode())
        self.assertEqual((tabelle.daten[f"suche_{self.F}_{self.ed}"], tabelle.daten[f"anzeige_{self.F}_{self.ed}"]), ("55", "35"))

    def test_speichern_und_zurueck_leitet_zur_zeile_in_der_tabelle(self):
        self._anmelden()
        daten = self._bogen(self.ed2, self.T)
        self._punkte(daten, self.ed2, self.T, "40", "20")
        antwort = self._senden({**daten, "weiter": "tabelle"}, self.ed2, self.T)
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].endswith(f"#zeile-{self.ed2}"), antwort.headers["Location"])
        self.assertIn("/ergebnisse", antwort.headers["Location"])
        self.assertEqual(db.get_ergebnis(self.conn, self.ed2)["suche_truemmerfeld"], 40)

    def test_filter_der_tabelle_bleibt_erhalten(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        antwort = self._senden({**daten, "weiter": "tabelle"}, self.ed, self.F)  # ohne Filter
        self.assertNotIn("q=", antwort.headers["Location"])
        html = self.client.get(self._pfad(self.ed, self.F, "?q=rex")).data.decode()
        self.assertIn(f'action="{self._pfad(self.ed, self.F, "?q=rex")}"', html)
        self.assertIn('href="/ergebnisse?q=rex#zeile-', html)
        antwort = self.client.post(self._pfad(self.ed, self.F, "?q=rex"), data={**daten, "weiter": "tabelle"})
        self.assertIn("q=rex", antwort.headers["Location"])

    def test_dk_speichern_veraendert_nur_diese_disziplin(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 44, 22)
        db.eintragen_ergebnis(self.conn, self.dk, self.B, 50, 30)
        self._anmelden()
        daten = self._bogen(self.dk, self.T)
        self._punkte(daten, self.dk, self.T, "60", "40")
        self._senden(daten, self.dk, self.T)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis["anzeige_truemmerfeld"]), (60, 40))
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (44, 22))
        self.assertEqual((ergebnis["suche_behaeltnis"], ergebnis["anzeige_behaeltnis"]), (50, 30))

    def test_dk_wertnote_erst_wenn_alle_drei_disziplinen_vollstaendig_sind(self):
        self._anmelden()
        for d, (s, a) in ((self.T, ("50", "30")), (self.F, ("45", "30"))):
            daten = self._bogen(self.dk, d)
            self._punkte(daten, self.dk, d, s, a)
            self._senden(daten, self.dk, d)
        html = self.client.get(self._pfad(self.dk, self.F)).data.decode()
        self.assertRegex(html, r"Gesamtpunktzahl Flächensuche:\s*<strong>75</strong>")
        self.assertNotIn("Wertnote Dreikampf", html)
        self.assertIn("sobald für alle drei Disziplinen", html)
        daten = self._bogen(self.dk, self.B)
        self._punkte(daten, self.dk, self.B, "50", "30")
        self._senden(daten, self.dk, self.B)
        html = self.client.get(self._pfad(self.dk, self.B)).data.decode()
        self.assertIn("Wertnote Dreikampf", html)
        self.assertNotIn("sobald für alle drei Disziplinen", html)

    def test_leeren_beider_felder_loescht_die_punkte(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "", "")
        self._senden(daten, self.ed, self.F)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (None, None))

    def test_unveraendert_speichern_schreibt_nichts(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        with patch.object(db, "eintragen_ergebnis") as eintragen, patch.object(db, "setze_status_mehrere") as status, \
                patch.object(db, "setze_notiz") as notiz:
            antwort = self._senden(daten, self.ed, self.F, follow_redirects=True)
        self.assertIn("Keine Änderungen zu speichern", antwort.data.decode())
        eintragen.assert_not_called()
        status.assert_not_called()
        notiz.assert_not_called()

    # --- Validierung -----------------------------------------------------------------

    def test_maximalwerte_gehen_und_ein_mehr_wird_abgelehnt(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "60", "40")
        self._senden(daten, self.ed, self.F)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 60)
        for suche, anzeige, text in (("61", "10", "von 0 bis 60"), ("10", "41", "von 0 bis 40"), ("-1", "10", "von 0 bis 60"),
                                     ("abc", "10", "nur Zahlen")):
            daten = self._bogen(self.ed2, self.T)
            self._punkte(daten, self.ed2, self.T, suche, anzeige)
            antwort = self._senden(daten, self.ed2, self.T)
            self.assertEqual(antwort.status_code, 200)
            self.assertIn(text, antwort.data.decode())
            self.assertIsNone(db.get_ergebnis(self.conn, self.ed2)["suche_truemmerfeld"])

    def test_nur_eines_von_beiden_wird_abgelehnt_und_die_eingaben_bleiben(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "30", "")
        daten[f"notiz_{self.ed}"] = "bleibt stehen"
        antwort = self._senden(daten, self.ed, self.F)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Es wurde nichts gespeichert", html)
        self.assertIn("Bitte Suche UND Anzeige eintragen", html)
        neu = _FormularLeser()
        neu.feed(html)
        self.assertEqual(neu.daten[f"suche_{self.F}_{self.ed}"], "30")
        self.assertEqual(neu.daten[f"notiz_{self.ed}"], "bleibt stehen")
        self.assertEqual(neu.daten[f"geladen_{self.ed}"], daten[f"geladen_{self.ed}"])
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertIsNone(ergebnis["suche_flaechensuche"])
        self.assertIsNone(ergebnis[db.NOTIZ_SPALTEN[self.F]])  # auch die Notiz wurde nicht gespeichert
        # zweiter Versuch mit korrigiertem Wert
        neu.daten[f"anzeige_{self.F}_{self.ed}"] = "20"
        self._senden(neu.daten, self.ed, self.F)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (30, 20))
        self.assertEqual(ergebnis[db.NOTIZ_SPALTEN[self.F]], "bleibt stehen")

    # --- Lost Update -----------------------------------------------------------------

    def test_lost_update_bei_den_punkten_ueberschreibt_nichts(self):
        self._anmelden()
        richter_b = self._bogen(self.dk, self.T)
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 50, 30)  # Richter A war schneller
        self._punkte(richter_b, self.dk, self.T, "10", "10")
        antwort = self._senden(richter_b, self.dk, self.T)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("inzwischen von jemand anderem geändert", html)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis["anzeige_truemmerfeld"]), (50, 30))
        neu = _FormularLeser()
        neu.feed(html)
        self.assertEqual(neu.daten[f"suche_{self.T}_{self.dk}"], "10")  # die eigene Eingabe bleibt (Marco 25.12.2026)
        self.assertIn("Deine Eingabe ist nicht gespeichert. Gespeichert: Suche 50, Anzeige 30.", html)

    def test_lost_update_bei_der_notiz(self):
        self._anmelden()
        richter_a = self._bogen(self.ed, self.F)
        richter_b = self._bogen(self.ed, self.F)
        richter_a[f"notiz_{self.ed}"] = "Notiz von A"
        self._senden(richter_a, self.ed, self.F)
        richter_b[f"notiz_{self.ed}"] = "Notiz von B"
        antwort = self._senden(richter_b, self.ed, self.F)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Die Notiz wurde inzwischen von jemand anderem geändert", html)
        self.assertIn('<div class="fehler warnung" role="alert">', html)  # gelbe Konfliktbox (U17)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], "Notiz von A")
        neu = _FormularLeser()
        neu.feed(html)
        self.assertEqual(neu.daten[f"notiz_{self.ed}"], "Notiz von B")  # die eigene bleibt (Marco 25.12.2026)
        self.assertEqual(neu.daten[f"gezeigt_notiz_{self.ed}"], "Notiz von A")

    # --- Skizze und Verleitungs-Hinweis (B21, Marco 05.12.2026) ---------------------------------

    def test_raster_speichert_position_und_ist_beschriftet(self):
        self._anmelden()
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertEqual(html.count(f'type="radio" name="position_{self.ed}"'), 10)  # 9 Felder + keine Angabe
        self.assertIn("<legend>Position Gegenstand", html)
        self.assertIn("unten rechts", html)
        daten = self._bogen(self.ed, self.F)
        self.assertEqual(daten[f"position_{self.ed}"], "")  # „keine Angabe“ vorgewählt
        daten[f"position_{self.ed}"] = "7"
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"], 7)
        self.assertEqual(self._bogen(self.ed, self.F)[f"position_{self.ed}"], "7")  # wieder gewählt
        daten = self._bogen(self.ed, self.F)
        daten[f"position_{self.ed}"] = ""  # „keine Angabe“ löscht
        self._senden(daten, self.ed, self.F)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"])

    def test_behaeltnis_und_kammer_als_auswahl_je_lk(self):
        self._anmelden()
        html = self.client.get(self._pfad(self.dk, self.B)).data.decode()  # DK LK 2: 8 Behältnisse, 4 Kammern
        self.assertIn('<option value="8">8</option>', html)
        self.assertNotIn('<option value="9">9</option>', html)
        self.assertIn("Kammer-Nr.", html)
        daten = self._bogen(self.dk, self.B)
        daten[f"position_{self.dk}"], daten[f"kammer_{self.dk}"] = "8", "4"
        self.assertEqual(self._senden(daten, self.dk, self.B).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]), (8, 4))

    def test_ungueltige_skizzen_werte_werden_abgelehnt(self):
        self._anmelden()
        for disziplin, tid, feld, wert in ((self.F, self.ed, "position", "10"), (self.F, self.ed, "position", "x"),
                                           (self.B, self.dk, "position", "9"), (self.B, self.dk, "kammer", "5"),
                                           (self.F, self.ed, "position", "0"), (self.F, self.ed, "position", "-1")):
            with self.subTest(disziplin=disziplin, feld=feld, wert=wert):
                daten = self._bogen(tid, disziplin)
                daten[f"{feld}_{tid}"] = wert
                antwort = self._senden(daten, tid, disziplin)
                self.assertEqual(antwort.status_code, 200)
                self.assertIn("Es wurde nichts gespeichert", antwort.data.decode())
                ergebnis = db.get_ergebnis(self.conn, tid)
                self.assertIsNone(ergebnis[db.POSITION_SPALTEN[disziplin]])
                self.assertIsNone(ergebnis["kammer_behaeltnis"])

    def test_unvollstaendiges_skizzenformular_laesst_die_angabe_unangetastet(self):
        self._anmelden()
        db.setze_skizze(self.conn, self.dk, self.B, 5, 2)
        daten = self._bogen(self.dk, self.B)
        daten.pop(f"position_{self.dk}")  # nur die Kammer kommt an
        daten[f"kammer_{self.dk}"] = "3"
        self.assertEqual(self._senden(daten, self.dk, self.B).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]), (5, 2))

    def test_skizze_braucht_csrf(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        daten.pop("csrf_token")
        daten[f"position_{self.ed}"] = "3"
        antwort = FlaskClient.post(self.client, self._pfad(self.ed, self.F), data=daten)
        self.assertEqual(antwort.status_code, 403)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"])

    def test_lost_update_bei_der_skizze(self):
        self._anmelden()
        richter_a = self._bogen(self.ed, self.F)
        richter_b = self._bogen(self.ed, self.F)
        richter_a[f"position_{self.ed}"] = "1"
        self._senden(richter_a, self.ed, self.F)
        richter_b[f"position_{self.ed}"] = "9"
        html = self._senden(richter_b, self.ed, self.F).data.decode()
        self.assertIn("Position des Gegenstands wurde inzwischen von jemand anderem geändert", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"], 1)
        # unverändert abgeschickt überschreibt eine fremde Angabe nicht
        richter_c = self._bogen(self.ed, self.F)
        db.setze_skizze(self.conn, self.ed, self.F, 5)
        self._punkte(richter_c, self.ed, self.F, "40", "20")
        self.assertEqual(self._senden(richter_c, self.ed, self.F).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"], 5)

    def test_verleitungs_hinweis_wie_auf_dem_papierbogen(self):
        self._anmelden()
        html_lk2 = self.client.get(self._pfad(self.dk, self.T)).data.decode()
        self.assertIn('<p class="verleitung">(Eigengeruchsverleitung, 5 Spielzeugverleitungen)</p>', html_lk2)
        html_lk1 = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        # LK 1 ohne Verleitungen - seit W9 (12/2026) steht das auch da
        self.assertIn('<p class="verleitung">LK 1: keine Verleitungen</p>', html_lk1)

    def _verleitungen(self, html: str) -> str:
        """Die Liste im Bogen (ein Punkt je Zeile) wieder als eine Zeile: Wortlaut und Reihenfolge wie in der PO."""
        liste = re.search(r'<ul class="verleitung">(.*?)</ul>', html, re.S).group(1)
        punkte = re.findall(r"<li>(.*?)</li>", liste, re.S)
        self.assertGreater(len(punkte), 1)
        return " • ".join(punkte)

    def test_verleitungs_hinweis_nach_po_datum(self):
        """PO6: bis 31.12.2026 der Hinweis der alten Vorlage, ab 01.01.2027 der Wortlaut der neuen PO."""
        self._anmelden()
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-12-31")
        html = self.client.get(self._pfad(self.ed2, self.T)).data.decode()
        self.assertIn("5 Futterverleitungen", html)
        self.assertNotIn("materialähnliche", html)
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        html = self.client.get(self._pfad(self.ed2, self.T)).data.decode()
        self.assertEqual(self._verleitungen(html), db.VERLEITUNGEN_2027[(self.T, 3)])
        self.assertNotIn("Futter", html)
        html_lk2 = self.client.get(self._pfad(self.dk, self.B)).data.decode()
        self.assertEqual(self._verleitungen(html_lk2), db.VERLEITUNGEN_2027[(self.B, 2)])
        self.assertIn("die Verleitungseimer werden variabel in der Behältnisstrecke positioniert</li>", html_lk2)
        self.assertIn('<p class="verleitung">LK 1: keine Verleitungen</p>',
                      self.client.get(self._pfad(self.ed, self.F)).data.decode())
        # Unlesbares Datum: alte PO.
        self.conn.execute("UPDATE veranstaltung SET datum = ?", ("kein Datum",))
        self.conn.commit()
        html = self.client.get(self._pfad(self.ed2, self.T)).data.decode()
        self.assertIn("5 Futterverleitungen", html)

    def test_skizze_allein_zaehlt_als_benutzter_bogen(self):
        self.assertFalse(app_web_regeln._bogen_benutzt({"position_truemmerfeld": None}))
        self.assertTrue(app_web_regeln._bogen_benutzt({"position_truemmerfeld": 4}))
        self.assertTrue(app_web_regeln._bogen_benutzt({"kammer_behaeltnis": 2}))

    def test_unveraenderte_notiz_ueberschreibt_fremde_aenderung_nicht(self):
        self._anmelden()
        richter_b = self._bogen(self.ed, self.F)
        db.setze_notiz(self.conn, self.ed, self.F, "Notiz von A")
        self._punkte(richter_b, self.ed, self.F, "40", "20")  # B ändert nur Punkte
        self.assertEqual(self._senden(richter_b, self.ed, self.F).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual(ergebnis[db.NOTIZ_SPALTEN[self.F]], "Notiz von A")
        self.assertEqual(ergebnis["suche_flaechensuche"], 40)

    def test_punkte_nach_fremder_disqualifikation_werden_nicht_geschrieben(self):
        self._anmelden()
        richter_b = self._bogen(self.ed, self.F)
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._punkte(richter_b, self.ed, self.F, "40", "20")
        antwort = self._senden(richter_b, self.ed, self.F)
        self.assertIn("inzwischen von jemand anderem geändert", antwort.data.decode())
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    # --- Disqualifiziert / Abbruch ---------------------------------------------------

    def test_disqualifiziert_speichert_die_punkte_mit(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 20)
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        daten[f"dq_{self.ed}"] = "1"
        self._punkte(daten, self.ed, self.F, "5", "")
        # Unvollständige Punkte werden gemeldet, die Felder sind zum Berichtigen offen.
        antwort = self._senden(daten, self.ed, self.F)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Bitte Suche UND Anzeige eintragen", antwort.data.decode())
        self.assertNotIn("pointer-events: none", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"], 0)
        self._punkte(daten, self.ed, self.F, "5", "3")
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]),
                         (1, 5, 3))
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        # W11: gesperrt per CSS (:has), nicht mehr `readonly` - Rücknahme und Punkte in einem Schritt
        self.assertNotRegex(html, rf'name="suche_{self.F}_{self.ed}"[^>]*readonly')
        self.assertIn("form.bogen:has(input[name^=dq_]:checked) .bogen-punkte input", html)
        self.assertIn("disqualifiziert", html)
        self.assertNotIn("Wertnote", html)

    def test_abbruch_mit_grund_laesst_teilbewertung_zu_ohne_grund_wird_abgelehnt(self):
        self._anmelden()
        daten = self._bogen(self.dk, self.T)
        daten[f"abbruch_{self.dk}"] = "ohne_grund"
        antwort = self._senden(daten, self.dk, self.T)
        self.assertIn("Abbruch braucht einen Grund", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["abbruch"], 0)
        daten[f"abbruch_{self.dk}"] = "verletzung_hund"
        self._punkte(daten, self.dk, self.T, "30", "20")
        self.assertEqual(self._senden(daten, self.dk, self.T).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["abbruch"], ergebnis["abbruch_grund"], ergebnis["suche_truemmerfeld"]),
                         (1, "verletzung_hund", 30))
        self.assertIn("Abbruch: Verletzung", self.client.get(self._pfad(self.dk, self.T)).data.decode())
        daten = self._bogen(self.dk, self.T)
        daten[f"abbruch_{self.dk}"] = "Quatsch"
        self.assertIn("Unbekannter Abbruchgrund", self._senden(daten, self.dk, self.T).data.decode())

    # --- Notiz -----------------------------------------------------------------------

    def test_notiz_wird_je_disziplin_gespeichert_getrimmt_und_geleert(self):
        self._anmelden()
        daten = self._bogen(self.dk, self.T)
        daten[f"notiz_{self.dk}"] = "  Zeile 1\r\nZeile 2  "
        self._senden(daten, self.dk, self.T)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual(ergebnis[db.NOTIZ_SPALTEN[self.T]], "Zeile 1\nZeile 2")
        self.assertIsNone(ergebnis[db.NOTIZ_SPALTEN[self.F]])
        # der Bogen zeigt sie wieder, ein erneutes Speichern ohne Änderung schreibt nichts
        daten = self._bogen(self.dk, self.T)
        self.assertEqual(daten[f"notiz_{self.dk}"], "Zeile 1\nZeile 2")
        with patch.object(db, "setze_notiz") as notiz:
            daten[f"notiz_{self.dk}"] = "Zeile 1\r\nZeile 2"  # so schickt ein Browser sie zurück
            self._senden(daten, self.dk, self.T)
        notiz.assert_not_called()
        daten[f"notiz_{self.dk}"] = "   "
        self._senden(daten, self.dk, self.T)
        self.assertIsNone(db.get_ergebnis(self.conn, self.dk)[db.NOTIZ_SPALTEN[self.T]])

    def test_zu_lange_notiz_wird_abgelehnt_und_genau_die_grenze_geht(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "40", "20")
        daten[f"notiz_{self.ed}"] = "x" * (db.NOTIZ_MAX + 1)
        antwort = self._senden(daten, self.ed, self.F)
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Die Notiz ist zu lang", html)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertIsNone(ergebnis[db.NOTIZ_SPALTEN[self.F]])
        self.assertIsNone(ergebnis["suche_flaechensuche"])  # auch die Punkte wurden nicht gespeichert
        daten[f"notiz_{self.ed}"] = "x" * db.NOTIZ_MAX
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], "x" * db.NOTIZ_MAX)

    def test_notiz_wird_html_maskiert(self):
        db.setze_notiz(self.conn, self.ed, self.F, '<b>"fett"</b> & mehr')
        self._anmelden()
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertNotIn("<b>", html)
        self.assertEqual(self._bogen(self.ed, self.F)[f"notiz_{self.ed}"], '<b>"fett"</b> & mehr')

    def test_notiz_mit_skript_und_textarea_ende_kann_den_bogen_nicht_aufbrechen(self):
        boese = '</textarea><script>alert(1)</script><img src=x onerror=alert(2)>'
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        daten[f"notiz_{self.ed}"] = boese
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], boese)
        for pfad in (self._pfad(self.ed, self.F), "/ergebnisse"):
            html = self.client.get(pfad).data.decode()
            self.assertNotIn("<script>alert(1)", html, pfad)
            self.assertNotIn("<img src=x", html, pfad)
        html = self.client.get(self._pfad(self.ed, self.F)).data.decode()
        self.assertIn("&lt;/textarea&gt;&lt;script&gt;", html)
        # Der Bogen liefert den Text unverändert zurück (der Browser setzt ihn wieder ein).
        self.assertEqual(self._bogen(self.ed, self.F)[f"notiz_{self.ed}"], boese)

    def test_notiz_mit_unicode_und_umbruechen_bleibt_erhalten(self):
        text = "Größe ✓ – Straße, Zeile 2: 犬\nZeile 3"
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        daten[f"notiz_{self.ed}"] = text.replace("\n", "\r\n")  # so sendet ein Browser Zeilenumbrüche
        self._senden(daten, self.ed, self.F)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], text)
        self.assertEqual(self._bogen(self.ed, self.F)[f"notiz_{self.ed}"], text)

    def test_notiz_ohne_geladen_feld_wird_ohne_konfliktpruefung_geschrieben(self):
        # Bekannter Randfall (B19): fehlt `geladen_notiz_<id>` (veraltete Seite, gebauter POST), gibt es
        # keine Konfliktprüfung für die Notiz; das Verhalten ist so gewollt und hier festgehalten.
        db.setze_notiz(self.conn, self.ed, self.F, "von jemand anderem")
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        daten.pop(f"geladen_notiz_{self.ed}")
        daten[f"notiz_{self.ed}"] = "meine Notiz"
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], "meine Notiz")

    # --- Rechte und Sicherheit -------------------------------------------------------

    def test_nicht_angemeldet_wird_zum_login_geleitet(self):
        antwort = self.client.get(self._pfad(self.ed, self.F))
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(antwort.headers["Location"].endswith("/"))
        antwort = self.client.post(self._pfad(self.ed, self.F), data={f"suche_{self.F}_{self.ed}": "40"})
        self.assertEqual(antwort.status_code, 302)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_post_ohne_csrf_token_wird_abgelehnt(self):
        self._anmelden()
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "45", "25")
        daten.pop("csrf_token")
        antwort = FlaskClient.post(self.client, self._pfad(self.ed, self.F), data=daten)
        self.assertEqual(antwort.status_code, 403)
        antwort = FlaskClient.post(self.client, self._pfad(self.ed, self.F), data={**daten, "csrf_token": "falsch"})
        self.assertEqual(antwort.status_code, 403)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_rolle_eintragen_darf_den_bogen_nutzen(self):
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)
        with self.client.session_transaction() as sitzung:
            self.assertFalse(sitzung.get("ist_admin"))
        daten = self._bogen(self.ed, self.F)
        self._punkte(daten, self.ed, self.F, "45", "25")
        daten[f"notiz_{self.ed}"] = "von Helfer"
        self.assertEqual(self._senden(daten, self.ed, self.F).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis[db.NOTIZ_SPALTEN[self.F]]), (45, "von Helfer"))

    def test_manipulierte_geladen_felder_fuehren_nicht_zum_absturz(self):
        self._anmelden()
        daten = self._bogen(self.dk, self.T)
        self._punkte(daten, self.dk, self.T, "11", "12")
        for kaputt in ("", "quatsch", "1,2|3,4|5,6|1|x"):
            db.eintragen_ergebnis(self.conn, self.dk, self.T, 41, 21)
            daten[f"geladen_{self.dk}"] = kaputt
            antwort = self._senden(daten, self.dk, self.T)
            self.assertEqual(antwort.status_code, 200)  # Vergleichsstand unlesbar: ein Konflikt
            self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 41)
            self.assertEqual(self._senden(_FormularLeser_daten(antwort.data.decode()), self.dk, self.T).status_code, 302)
            self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 11)

    # --- Knöpfe in der Ergebnistabelle -----------------------------------------------

    def test_tabelle_hat_je_aktiver_disziplin_einen_bogen_knopf(self):
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        # Seit UX-Test Web 19.11.2026 (C3) ist „Bogen“ ein Absendeknopf: erst speichern, dann öffnen.
        self.assertEqual(html.count(">Bogen</button>"), 1 + 3 + 1)  # ED, DK, ED
        self.assertIn(f'name="bogen" value="{self.ed}:{self.F}"', html)
        self.assertNotIn(f'name="bogen" value="{self.ed}:{self.T}"', html)  # ED: nur die eigene Disziplin
        for d in db.ALLE_DISZIPLINEN:
            self.assertIn(f'name="bogen" value="{self.dk}:{d}"', html)
        self.assertIn(f'aria-label="Speichern und Bewertungsbogen {self.T} öffnen: Beispiel, Bello"', html)
        self.assertIn("„Bogen“ speichert zuerst alle Eingaben", html)
        # „Alle speichern“ ist der erste Absendeknopf (die Eingabetaste löst ihn aus, nicht „Bogen“).
        formular = html[html.index('id="ergebnisform"'):]
        self.assertLess(formular.index(">Alle speichern</button>"), formular.index('name="bogen"'))

    def test_tabelle_hat_zeilenanker_und_gibt_den_filter_an_die_knoepfe_weiter(self):
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        for tid in (self.ed, self.dk, self.ed2):
            self.assertIn(f'id="zeile-{tid}"', html)
        html = self.client.get("/ergebnisse?q=rex").data.decode()
        self.assertEqual(html.count(">Bogen</button>"), 1)
        # Der Filter steht in der Adresse des Speicher-Formulars und geht an den Bogen weiter.
        daten = self._seite("/ergebnisse?q=rex")
        daten["bogen"] = f"{self.ed}:{self.F}"
        antwort = self.client.post("/ergebnisse?q=rex", data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(antwort.headers["Location"], self._pfad(self.ed, self.F, "?q=rex"))

    def test_bogen_knopf_speichert_zuerst_die_tabelle(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "44", "33"
        daten["bogen"] = f"{self.dk}:{self.T}"
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(antwort.headers["Location"], self._pfad(self.dk, self.T))
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 44)

    def test_bogen_knopf_bei_fehler_bleibt_in_der_tabelle(self):
        self._anmelden()
        daten = self._seite()
        daten[f"suche_{self.F}_{self.ed}"] = "84"  # über dem Höchstwert, Anzeige fehlt
        daten["bogen"] = f"{self.ed}:{self.F}"
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Es wurde nichts gespeichert", antwort.data.decode())

    def test_bogen_knopf_bei_konflikt_bleibt_in_der_tabelle_mit_hinweis(self):
        self._anmelden()
        daten = self._seite()
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 50, 30)  # anderer Richter, nach dem Laden
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "44", "33"
        daten["bogen"] = f"{self.ed}:{self.F}"
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn("Bei 1 Teilnehmer wurde inzwischen", html)
        self.assertIn("Der Bewertungsbogen wurde deshalb nicht geöffnet", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 50)

    def test_bogen_knopf_mit_fremdem_wert_fuehrt_zur_tabelle(self):
        self._anmelden()
        for wert in (f"{self.ed}:{self.T}", "999999:Trümmerfeld", "abc", "//evil.example:x", f"{self.ed}"):
            daten = self._seite()
            daten["bogen"] = wert
            antwort = self.client.post("/ergebnisse", data=daten)
            self.assertEqual(antwort.status_code, 302, wert)
            self.assertTrue(antwort.headers["Location"].startswith("/ergebnisse?gespeichert="), wert)

    def test_tabelle_mit_den_knoepfen_bleibt_ohne_javascript(self):
        self._anmelden()
        self.assertNotIn("<script", self.client.get("/ergebnisse").data.decode())

    def test_nicht_teilnehmende_haben_keinen_knopf(self):
        keine = self._teilnehmer("Fehlt", "Dora", "Nix", "ED", 1, 4, "Trümmerfeld")
        db.setze_keine_teilnahme(self.conn, keine, True)
        self._anmelden()
        self.assertNotIn(f"/bewertungsbogen/{keine}/", self.client.get("/ergebnisse").data.decode())


try:
    import reportlab  # noqa: F401 - nur zur Prüfung, ob die PDF-Tests laufen können
except ImportError:  # pragma: no cover
    reportlab = None
try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None


class TestBoegenPdf(_AppWebTestBasis):
    """Sammel-PDF der benutzten Bewertungsbögen /ergebnisse/boegen.pdf (Marco 18.11.2026): Rechte,
    Filter, was als „benutzt“ zählt, Download-Antwort, Fehlerfälle und der Knopf in der Tabelle."""

    T, F, B = db.ALLE_DISZIPLINEN
    URL = "/ergebnisse/boegen.pdf"

    def setUp(self):
        super().setUp()
        db.set_veranstaltung(self.conn, verein="Hundefreunde Köln/Süd", datum="2026-11-18", ort="Köln")
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", "ED", 1, 1, "Flächensuche")
        self.dk = self._teilnehmer("Beispiel", "Bernd", "Bello", "DK", 2, 2)
        self.ed2 = self._teilnehmer("Probe", "Cora", "Luna", "ED", 3, 3, "Trümmerfeld")
        self.leer = self._teilnehmer("Unbenutzt", "Dora", "Nix", "ED", 1, 4, "Trümmerfeld")

    def _teilnehmer(self, nachname, vorname, hund, art, stufe, nr, disziplin=None):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=stufe,
            disziplin=disziplin, startnummer=nr,
        ))

    def _seiten(self, antwort) -> list[str]:
        return [s.extract_text() for s in PdfReader(io.BytesIO(antwort.data)).pages]

    # --- Rechte -----------------------------------------------------------------------

    def test_ohne_anmeldung_geht_es_zum_login(self):
        antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 302)
        self.assertNotIn("pdf", antwort.headers.get("Content-Type", ""))

    def test_ohne_gewaehlten_termin_geht_es_zur_terminauswahl(self):
        self.termine = [_termin_info(_TEST_SCHEMA), _termin_info("termin_zwei", id=2)]
        self._anmelden()
        antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("/termin-waehlen", antwort.headers["Location"])

    def test_beide_rollen_duerfen_die_pdf_holen(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)
        with self.client.session_transaction() as sitzung:
            self.assertFalse(sitzung.get("ist_admin"))
        antwort = self.client.get(self.URL)
        self.assertNotEqual(antwort.status_code, 403)
        self.assertNotEqual(antwort.status_code, 500)

    def test_nur_get_ist_erlaubt(self):
        self._anmelden()
        self.assertEqual(self.client.post(self.URL).status_code, 405)

    # --- Keine passenden Teilnehmer / Fehler (ohne reportlab pruefbar) ----------------------

    def test_ohne_eintragungen_geht_es_mit_hinweis_zur_tabelle(self):
        self._anmelden()
        antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("/ergebnisse?boegen=keine", antwort.headers["Location"])
        html = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Keine benutzten Bewertungsbögen", html)
        # nur ein neutraler Hinweis, kein roter Fehler
        self.assertIn('<div class="karte" role="status">Keine benutzten Bewertungsbögen', html)
        self.assertNotIn('<div class="fehler" role="alert">Keine benutzten', html)

    def test_filter_ohne_benutzte_boegen_gibt_hinweis_und_behaelt_den_filter(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        antwort = self.client.get(self.URL + "?q=Probe")
        self.assertEqual(antwort.status_code, 302)
        ort = antwort.headers["Location"]
        self.assertIn("boegen=keine", ort)
        self.assertIn("q=Probe", ort)

    def test_nur_leerraum_notiz_und_nicht_teilnehmende_zaehlen_nicht(self):
        self.conn.execute("UPDATE ergebnisse SET notiz_flaechensuche = ? WHERE teilnehmer_id = ?", ("  \n ", self.ed))
        keine = self._teilnehmer("Fehlt", "Eva", "Weg", "ED", 1, 5, "Trümmerfeld")
        db.eintragen_ergebnis(self.conn, keine, self.T, 40, 30)
        db.setze_keine_teilnahme(self.conn, keine, True)
        self.conn.commit()
        self._anmelden()
        self.assertIn("boegen=keine", self.client.get(self.URL).headers["Location"])

    def test_fehler_beim_erzeugen_ergibt_hinweis_statt_500(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        import pdf_export  # in diesem Zweig nötig: der Test patcht die Funktion
        with patch.object(pdf_export, "erstelle_alle_bewertungsboegen_pdf",
                          side_effect=RuntimeError("geheim: /app/intern.py Zeile 5")), \
                self.assertLogs(app_web.app.logger, level="ERROR"):  # der Fehler wird nur protokolliert
            antwort = self.client.get(self.URL)
            self.assertEqual(antwort.status_code, 302)
            self.assertIn("boegen=fehler", antwort.headers["Location"])
            html = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Die PDF konnte nicht erstellt werden", html)
        self.assertNotIn("geheim", html)
        self.assertNotIn("intern.py", html)

    def test_ohne_pdf_modul_startet_die_app_und_meldet_den_fehler(self):
        """pdf_export wird erst beim Aufruf importiert; fehlt reportlab, gibt es den Hinweis."""
        import sys
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        with patch.dict(sys.modules, {"pdf_export": None}), \
                self.assertLogs(app_web.app.logger, level="ERROR"):  # import pdf_export -> ImportError
            antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("boegen=fehler", antwort.headers["Location"])

    def test_hinweiscodes_in_der_adresse_zeigen_nur_feste_texte(self):
        self._anmelden()
        html = self.client.get("/ergebnisse?boegen=%3Cscript%3Ealert(1)%3C/script%3E").data.decode()
        self.assertNotIn("alert(1)", html)
        self.assertNotIn("Keine benutzten Bewertungsbögen", html)

    def test_app_importiert_pdf_export_nicht_beim_start(self):
        import subprocess
        import sys
        ergebnis = subprocess.run(
            [sys.executable, "-I", "-c", "import sys; sys.path.insert(0, '.'); import app_web; "
             "raise SystemExit(1 if 'pdf_export' in sys.modules or 'reportlab' in sys.modules else 0)"],
            cwd=os.path.dirname(os.path.abspath(__file__)) or ".", capture_output=True, timeout=120)
        self.assertEqual(ergebnis.returncode, 0, ergebnis.stderr.decode(errors="replace"))

    # --- Die PDF ----------------------------------------------------------------------------

    def test_antwort_ist_ein_pdf_als_anhang_mit_sicherem_dateinamen(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 200)
        self.assertTrue(antwort.data.startswith(b"%PDF"))
        self.assertEqual(antwort.mimetype, "application/pdf")
        disposition = antwort.headers["Content-Disposition"]
        self.assertTrue(disposition.startswith("attachment"))
        # secure_filename: ASCII, ohne Leerzeichen, Umlaute und "/" des Vereinsnamens
        self.assertIn("filename=Bewertungsboegen_Hundefreunde_Koln_Sud_2026-11-18.pdf", disposition)
        self.assertTrue(disposition.isascii())
        self.assertEqual(antwort.headers["Cache-Control"], "no-store")
        self.assertEqual(antwort.headers["X-Content-Type-Options"], "nosniff")

    def test_dateiname_ohne_vereinsangaben_bleibt_gueltig(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.set_veranstaltung(self.conn, verein="äöü /", datum="2026-11-18")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        self._anmelden()
        disposition = self.client.get(self.URL).headers["Content-Disposition"]
        self.assertRegex(disposition, r'filename="?Bewertungsboegen[A-Za-z0-9_.-]*\.pdf"?')

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_nur_benutzte_boegen_dk_nur_benutzte_disziplin_ed_eine_in_startnummernfolge(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 55, 35)
        db.setze_ergebnis_status(self.conn, self.ed2, True, False)  # nur disqualifiziert
        # self.leer bleibt ohne Eintragung
        self._anmelden()
        antwort = self.client.get(self.URL)
        seiten = self._seiten(antwort)
        # ED 1 + DK nur das Trümmerfeld-Blatt (UX-Test Web 19.11.2026, G1: keine leeren Seiten) + ED 1
        self.assertEqual(len(seiten), 3)
        self.assertIn(f"Bewertung {self.T}", seiten[1])
        text = "\n".join(seiten)
        for name in ("Muster, Anna", "Beispiel, Bernd", "Probe, Cora"):
            self.assertIn(name, text)
        self.assertNotIn("Unbenutzt", text)
        self.assertLess(text.index("Muster, Anna"), text.index("Beispiel, Bernd"))
        self.assertLess(text.index("Beispiel, Bernd"), text.index("Probe, Cora"))
        self.assertIn("Punktzahl: 40", seiten[0])
        self.assertIn("Punktzahl: 30", seiten[0])
        self.assertIn("disqualifiziert", text.lower())

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_filter_wirkt_auf_die_pdf(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.eintragen_ergebnis(self.conn, self.ed2, self.T, 50, 20)
        self._anmelden()
        text = "\n".join(self._seiten(self.client.get(self.URL + "?nr=3")))
        self.assertIn("Probe, Cora", text)
        self.assertNotIn("Muster, Anna", text)
        text = "\n".join(self._seiten(self.client.get(self.URL + "?q=rex")))
        self.assertIn("Muster, Anna", text)
        self.assertNotIn("Probe, Cora", text)
        # unbekannte Art/LK wie in der Tabelle: wie „Alle“
        text = "\n".join(self._seiten(self.client.get(self.URL + "?lk=gibt-es-nicht")))
        self.assertIn("Muster, Anna", text)
        self.assertIn("Probe, Cora", text)

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_notiz_allein_macht_einen_bogen_benutzt_und_erscheint_im_pdf(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.setze_notiz(self.conn, self.ed2, self.T, "Gegenstand hinter dem Reifen")
        self._anmelden()
        seiten = self._seiten(self.client.get(self.URL))
        self.assertEqual(len(seiten), 1)
        self.assertIn("Probe, Cora", seiten[0])
        self.assertIn("Notiz:", seiten[0])
        self.assertIn("Gegenstand hinter dem Reifen", seiten[0])

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_notiz_mit_markup_und_sehr_lange_notiz_brechen_die_pdf_nicht(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.setze_notiz(self.conn, self.ed, self.F, "<b>fett</b> & <i>x</unknown> &amp; <para>")
        lang = "".join(f"Zeile {n}\n" for n in range(1, 80))[:db.NOTIZ_MAX]
        db.setze_notiz(self.conn, self.dk, self.T, lang)
        db.setze_notiz(self.conn, self.dk, self.F, "x" * db.NOTIZ_MAX)  # ein Wort ohne Leerzeichen
        db.setze_notiz(self.conn, self.dk, self.B, "Ende")
        self._anmelden()
        antwort = self.client.get(self.URL)
        self.assertEqual(antwort.status_code, 200)
        seiten = self._seiten(antwort)
        self.assertEqual(len(seiten), 3)  # ED 1 + DK (alle Disziplinen benutzt: ganzer Bogen) genau 2: auch mit langen Notizen
        for stueck in ("<b>fett</b> & <i>x</unknown>", "&amp;", "<para>"):  # wörtlich, nicht als Markup gedeutet
            self.assertIn(stueck, seiten[0])
        text = "\n".join(seiten)
        self.assertIn("…", text)
        self.assertNotIn("Zeile 79", text)  # sehr lange Notiz ist gekürzt

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_dreikampf_hat_auch_mit_abbruch_und_notizen_genau_zwei_seiten(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        for d in db.ALLE_DISZIPLINEN:
            db.eintragen_ergebnis(self.conn, self.dk, d, 40, 30)
            db.setze_notiz(self.conn, self.dk, d, "Hund zeigte spät an, Wind von links. " * 12)
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        self._anmelden()
        seiten = self._seiten(self.client.get(self.URL + "?nr=2"))
        self.assertEqual(len(seiten), 2)  # mit Status ganzer Bogen; lange Notizen sprengen nichts
        self.assertIn("Krankheit", "\n".join(seiten))  # Status bleibt sichtbar (Verifikation U10)

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_dreikampf_teilweise_ohne_status_mit_punkten_im_statusfall_ganzer_bogen(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 40, 30)
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        self._anmelden()
        seiten = self._seiten(self.client.get(self.URL + "?nr=2"))
        self.assertEqual(len(seiten), 2)
        self.assertIn("Krankheit", "\n".join(seiten))

    @unittest.skipIf(PdfReader is None, "pypdf nicht installiert")
    def test_dreikampf_nur_disqualifiziert_bekommt_den_ganzen_bogen(self):
        if reportlab is None:
            self.skipTest("reportlab nicht installiert")
        db.setze_ergebnis_status(self.conn, self.dk, True, False)
        self._anmelden()
        self.assertEqual(len(self._seiten(self.client.get(self.URL + "?nr=2"))), 2)

    def test_pdf_hinweis_nennt_was_nach_dem_klick_passiert(self):
        # UX-Test Web 19.11.2026 (B5): ohne Skript keine Fortschrittsanzeige, deshalb vorher erklärt
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        self.assertIn("das kann bei vielen Teilnehmern einige Sekunden dauern", html)
        self.assertIn("beim Dreikampf nur die Blätter der Disziplinen mit Eintragung", html)

    # --- Knopf in der Tabelle -----------------------------------------------------------------

    def test_tabelle_hat_den_knopf_mit_filter_und_ohne_javascript(self):
        self._anmelden()
        html = self.client.get("/ergebnisse").data.decode()
        self.assertIn("Benutzte Bögen als PDF", html)
        self.assertIn('href="/ergebnisse/boegen.pdf"', html)
        self.assertIn("Nicht gespeicherte Eingaben der Tabelle sind nicht enthalten", html)
        self.assertNotIn("<script", html)
        html = self.client.get("/ergebnisse?q=rex&nr=1").data.decode()
        self.assertIn('href="/ergebnisse/boegen.pdf?nr=1&amp;q=rex"', html)
        self.assertIn("für die gefilterten Teilnehmer", html)


class TestLizenzseite(_AppWebTestBasis):
    """Öffentliche Seite /lizenzen mit der MIT-Lizenz und den Lizenzen der Fremdkomponenten,
    verlinkt in der Fußzeile jeder Seite (Marco 01.11.2026)."""

    def _datei(self, inhalt: str) -> str:
        fd, pfad = tempfile.mkstemp(suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as datei:
            datei.write(inhalt)
        self.addCleanup(os.remove, pfad)
        return pfad

    def test_lizenzseite_ohne_anmeldung_erreichbar(self):
        antwort = self.client.get("/lizenzen")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn(b"MIT License", antwort.data)
        self.assertIn(b"Copyright (c) 2026 Marco", antwort.data)
        # Dieselben Schutz-Header wie jede andere Seite (S-6).
        self.assertIn("script-src 'none'", antwort.headers["Content-Security-Policy"])

    def test_lizenzseite_auch_angemeldet_erreichbar(self):
        self._anmelden()
        antwort = self.client.get("/lizenzen")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn(b"MIT License", antwort.data)

    def test_fusszeile_verlinkt_lizenzseite(self):
        # Ersteinrichtung (noch kein Administrator) ...
        self.assertIn(b'href="/lizenzen"', self.client.get("/").data)
        # ... und die normale Anmeldeseite nach dem Abmelden.
        self._anmelden()
        self.client.post("/logout")
        antwort = self.client.get("/")
        self.assertIn("Anmelden".encode(), antwort.data)
        self.assertIn(b'href="/lizenzen"', antwort.data)

    def test_fehlende_drittlizenzen_zeigen_hinweis_statt_fehler(self):
        fehlt = os.path.join(tempfile.gettempdir(), "gibt-es-nicht-" + secrets.token_hex(8) + ".txt")
        with patch_web("DRITTLIZENZEN_DATEI", fehlt):
            antwort = self.client.get("/lizenzen")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("wird beim Bauen des Container-Images erzeugt".encode(), antwort.data)
        # Die MIT-Lizenz bleibt trotzdem sichtbar.
        self.assertIn(b"MIT License", antwort.data)

    def test_fehlende_lizenzdatei_zeigt_hinweis_statt_fehler(self):
        fehlt = os.path.join(tempfile.gettempdir(), "gibt-es-nicht-" + secrets.token_hex(8))
        with patch_web("LIZENZ_DATEI", fehlt):
            antwort = self.client.get("/lizenzen")
        self.assertEqual(antwort.status_code, 200)
        self.assertIn(b"Die Lizenzdatei (LICENSE) fehlt", antwort.data)

    def test_lizenztexte_werden_maskiert(self):
        pfad = self._datei("Paket <script>x</script> & Co")
        with patch_web("DRITTLIZENZEN_DATEI", pfad):
            antwort = self.client.get("/lizenzen")
        self.assertEqual(antwort.status_code, 200)
        self.assertNotIn(b"<script>x</script>", antwort.data)
        self.assertIn(b"&lt;script&gt;x&lt;/script&gt; &amp; Co", antwort.data)


class TestErscheinungsbild(_AppWebTestBasis):
    """Kopf mit Beagle und Termin-Angaben, Bild über /static (Marco 01.11.2026,
    Erscheinungsbild „Beagle“)."""

    def test_beagle_bild_ohne_anmeldung_erreichbar(self):
        antwort = self.client.get("/static/beagle.png")
        self.assertEqual(antwort.status_code, 200)
        self.assertEqual(antwort.mimetype, "image/png")
        self.assertTrue(antwort.data.startswith(b"\x89PNG"))
        antwort.close()

    def test_schrift_ohne_anmeldung_vom_eigenen_server(self):
        """„Schiefer und Signal“ (Marco 21.11.2026): Atkinson Hyperlegible Next aus /static/schrift,
        nie von Drittanbietern; CSP erlaubt Schriften nur von 'self' (default-src)."""
        for datei in ("AtkinsonHyperlegibleNext-Regular.ttf", "AtkinsonHyperlegibleNext-SemiBold.ttf"):
            with self.subTest(datei=datei):
                antwort = self.client.get(f"/static/schrift/{datei}")
                self.assertEqual(antwort.status_code, 200)
                self.assertEqual(antwort.data[:4], b"\x00\x01\x00\x00")  # TrueType
                antwort.close()
        html = self.client.get("/").data.decode()
        self.assertIn('url("/static/schrift/AtkinsonHyperlegibleNext-Regular.ttf")', html)
        self.assertNotIn("fonts.googleapis", html)
        self.assertIn("default-src 'self'", self.client.get("/").headers["Content-Security-Policy"])

    def test_loeschen_auffaellig_und_fehler_mit_warnzeichen(self):
        """Persona Heinz, Wunsch 5 (Marco 21.11.2026): Löschknöpfe rot umrandet, Fehlermeldungen mit
        Warnzeichen (data:-Bild, CSP img-src erlaubt data:)."""
        self._anmelden()
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        html = self.client.get("/admin/benutzer").data.decode()
        self.assertIn('<button type="submit" class="knopf-gefahr">Löschen</button>', html)
        css = _ohne_leerraum(html)
        self.assertIn(".knopf-gefahr{background:var(--karte);color:var(--rot);border:2pxsolidvar(--rot);", css)
        self.assertIn(".fehler::before{", css)
        self.assertIn(".fehler.warnung::before{background-image:url(\"data:image/svg+xml,", css)
        self.assertIn("stroke='%231B2220'", html)  # Warnzeichen bei Konflikten in Tinte
        self.assertIn("url(\"data:image/svg+xml,", html)
        self.assertIn("img-src 'self' data:", self.client.get("/").headers["Content-Security-Policy"])
        termine = os.path.join(os.path.dirname(os.path.abspath(app_web.__file__)), "templates", "admin_termine.html")
        with open(termine, encoding="utf-8") as datei:
            self.assertIn('<button type="submit" class="knopf-gefahr">Termin löschen</button>', datei.read())

    def test_farben_schiefer_und_signal(self):
        css = _ohne_leerraum(self.client.get("/").data.decode())
        for wert in ("--akzent:#2A3035;", "--grau-hell:#EEF0EC;", "--text:#1B2220;", "--rand:#7A837E;",
                     "--warnung-hg:#FFD43B;", "--signal:#D9480F;"):
            self.assertIn(wert, css)
        for alt in ("#8C5A32", "#FBF8F3", "--gruen"):  # Lohbraun und Creme sind weg
            self.assertNotIn(alt, css)

    def test_anmeldeseite_zeigt_beagle_und_programmnamen(self):
        self._anmelden()
        self.client.post("/logout")
        seite = self.client.get("/").data.decode()
        self.assertIn("Anmelden", seite)
        kopf = seite.split("</header>")[0]
        self.assertIn('<img src="/static/beagle.png"', kopf)
        self.assertIn("SHS-Prüfungsprogramm", kopf)
        self.assertIn("Ergebniserfassung", kopf)

    def test_kopf_zeigt_verein_datum_und_ort_des_termins(self):
        db.set_veranstaltung(self.conn, verein="Hundefreunde Musterstadt", datum="2026-11-14", ort="Musterstadt")
        self._anmelden()
        kopf = self.client.get("/teilnehmer").data.decode().split("</header>")[0]
        self.assertIn("Hundefreunde Musterstadt", kopf)
        self.assertIn("14.11.2026 · Musterstadt", kopf)
        self.assertNotIn("Ergebniserfassung", kopf)

    def test_ergebnisseite_zeigt_termin_im_kopf_und_navigation_ohne_trennpunkte(self):
        """Am Tablet arbeiten die Richter auf der Ergebnisseite - auch dort steht der Termin
        im Kopf. Die Navigation trennt per CSS statt mit „·“ (blieb beim Umbruch allein am
        Zeilenende stehen)."""
        db.set_veranstaltung(self.conn, verein="Hundefreunde Musterstadt", datum="2026-11-14", ort="Musterstadt")
        tid = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Test", vorname="A", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
        self._anmelden()
        kopf = self.client.get(f"/teilnehmer/{tid}").data.decode().split("</header>")[0]
        self.assertIn("Hundefreunde Musterstadt", kopf)
        self.assertIn("14.11.2026 · Musterstadt", kopf)
        nav = kopf.split("<nav>")[1]
        self.assertNotIn("·", nav)
        self.assertIn("Termin wechseln", nav)

    def test_kopf_ohne_ort_zeigt_nur_datum(self):
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-09-19")
        self._anmelden()
        kopf = self.client.get("/teilnehmer").data.decode().split("</header>")[0]
        self.assertRegex(kopf, r'<span class="unterzeile">19\.09\.2026</span>')

    def test_status_bewertet_mit_haken_symbol(self):
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-09-19")
        fertig_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Fertig", vorname="B", rufname_hund="Bello", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2,
        ))
        db.eintragen_ergebnis(self.conn, fertig_id, "Trümmerfeld", 50, 30)
        self._anmelden()
        seite = self.client.get("/teilnehmer").data.decode()
        # W20 (12/2026): mit der Summe
        self.assertRegex(seite, r'<span class="status status-fertig"><svg [^>]*aria-hidden="true"[^>]*>.*?</svg>'
                                r'bewertet: 80 Punkte</span>')

    def test_csp_erlaubt_eigene_bilder(self):
        for pfad in ("/", "/static/beagle.png"):
            with self.subTest(pfad=pfad):
                antwort = self.client.get(pfad)
                csp = antwort.headers["Content-Security-Policy"]
                self.assertIn("img-src 'self'", csp)
                self.assertIn("script-src 'none'", csp)
                antwort.close()


class TestNeuePoWeb(_AppWebTestBasis):
    """Neue PO ab Veranstaltungsdatum 01.01.2027 im Web (PO_01012027.md, Marco 15.12.2026): PO4 Abbruchgründe
    (mit „Fehlverhalten“, Teilbewertung auch ohne Grund), PO5 Grund der Disqualifikation (unabhängig vom Datum),
    PO3 Umfang einer Disqualifikation mit Bestätigungsseite (Marco 23.12.2026)."""

    F, T = "Flächensuche", "Trümmerfeld"
    ALT, NEU = "2026-11-14", "2027-03-06"

    def setUp(self):
        super().setUp()
        db.set_veranstaltung(self.conn, verein="Testverein", datum=self.NEU)
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", 1, self.F)

    def _teilnehmer(self, nachname, vorname, hund, nr, disziplin):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art="ED", stufe=1,
            disziplin=disziplin, startnummer=nr,
        ))

    def _datum(self, datum):
        db.set_veranstaltung(self.conn, verein="Testverein", datum=datum)

    def _formular(self, pfad) -> dict:
        antwort = self.client.get(pfad)
        self.assertEqual(antwort.status_code, 200)
        leser = _FormularLeser()
        leser.feed(antwort.data.decode())
        return leser.daten

    def _einzelseite(self, tid=None, **status):
        """POST der Einzelseite eines ED-Teilnehmers (Flächensuche) mit leeren Punkten und `status`."""
        daten = {"suche_Flächensuche": "", "anzeige_Flächensuche": "",
                 "geladen_suche_Flächensuche": "", "geladen_anzeige_Flächensuche": "", "geladen_status": "0|"}
        daten.update(status)
        return self.client.post(f"/teilnehmer/{tid or self.ed}", data=daten)

    # --- PO4: Abbruchgründe ----------------------------------------------------------------------

    def test_abbruchgruende_und_erklaerung_haengen_vom_datum_ab(self):
        self._anmelden()
        for datum, mit_fehlverhalten in ((self.ALT, False), (self.NEU, True)):
            self._datum(datum)
            for pfad in (f"/teilnehmer/{self.ed}", "/ergebnisse", f"/bewertungsbogen/{self.ed}/Fl%C3%A4chensuche"):
                html = self.client.get(pfad).data.decode()
                self.assertEqual('<option value="fehlverhalten"' in html, mit_fehlverhalten, (datum, pfad))
                for code in db.ABBRUCH_GRUENDE:
                    self.assertIn(f'<option value="{code}"', html, (datum, pfad))
                if pfad != "/ergebnisse":  # die Tabelle hat keinen Erklärtext
                    self.assertEqual("Punkte bleiben stehen (Teilbewertung)" in html, mit_fehlverhalten)
                    self.assertEqual("für alle Starts desselben Hundes" in html, mit_fehlverhalten)

    def test_fehlverhalten_wird_gespeichert_und_wieder_angezeigt(self):
        self._anmelden()
        antwort = self._einzelseite(abbruch="fehlverhalten")
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertTrue(ergebnis["abbruch"])
        self.assertEqual((ergebnis["abbruch_grund"], ergebnis["abbruch_grund_neu"]), (None, "fehlverhalten"))
        seite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
        self.assertIn('<option value="fehlverhalten" selected>', seite)
        self.assertRegex(seite, r'name="geladen_\d+" value="[^"]*[|]0[|]fehlverhalten"')
        self.assertIn("Aktuell gespeichert: Abbruch: Fehlverhalten", seite)
        self.assertIn("Abbruch: Fehlverhalten", self.client.get("/ergebnisse").data.decode())

    def test_fehlverhalten_bleibt_nach_vorverlegtem_datum_erhalten(self):
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="fehlverhalten")
        self._datum(self.ALT)  # Datum nachträglich vor den Stichtag verlegt
        self._anmelden()
        seite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
        self.assertIn('<option value="fehlverhalten" selected>', seite)
        # Unverändert speichern (Tabelle und Bogen) löscht den Abbruch nicht.
        for pfad in ("/ergebnisse", f"/bewertungsbogen/{self.ed}/Fl%C3%A4chensuche"):
            daten = self._formular(pfad)
            self.assertEqual(daten[f"abbruch_{self.ed}"], "fehlverhalten", pfad)
            self.assertIn(self.client.post(pfad, data=daten).status_code, (200, 302), pfad)
            self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, self.ed)), "fehlverhalten", pfad)

    def _gewertet(self, tid):
        return next(e.wertnote.punkte for e in db.berechne_auswertung(self.conn)[0] if e.id == str(tid))

    def test_abbruch_ohne_grund_speichert_punkte_und_wertet_sie_nur_nach_neuer_po(self):
        """Marco 23.12.2026 („Auch mitspeichern“): bis 31.12.2026 gespeichert, aber nicht gewertet."""
        self._anmelden()
        for nr in range(8):
            for datum, gewertet in ((self.ALT, 0), (self.NEU, 50)):
                with self.subTest(weg=nr, datum=datum):
                    self._datum(datum)
                    db.eintragen_ergebnis(self.conn, self.ed, self.F, None, None)
                    db.setze_ergebnis_status(self.conn, self.ed, False, True)  # Abbruch ohne Grund (Altdaten)
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"suche_{self.F}{zusatz}": "70", f"anzeige_{self.F}{zusatz}": "20",
                             **knopf}
                    self.assertEqual(daten[f"abbruch{zusatz}"], "ohne_grund")
                    self.assertIn("nur Werte von 0 bis 60", self.client.post(pfad, data=daten).data.decode())
                    daten[f"suche_{self.F}{zusatz}"] = "30"
                    self.assertEqual(self.client.post(pfad, data=daten).status_code, 302)
                    ergebnis = db.get_ergebnis(self.conn, self.ed)
                    self.assertEqual((ergebnis["abbruch"], ergebnis["suche_flaechensuche"],
                                      ergebnis["anzeige_flaechensuche"]), (1, 30, 20))
                    self.assertEqual(self._gewertet(self.ed), gewertet)
                    seite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
                    self.assertEqual("gespeichert, aber zurzeit nicht gewertet" in seite, gewertet == 0)
                    daten = {**self._formular(pfad), f"abbruch{zusatz}": ""}
                    self.assertEqual(self.client.post(pfad, data=daten).status_code, 302)
                    self.assertEqual(self._gewertet(self.ed), 50)

    def test_punkte_und_dq_in_einem_schritt_auf_allen_wegen(self):
        """Marco 23.12.2026 („Auch im Web mitspeichern“): gespeichert, nicht gewertet, nach der Rücknahme zählt es;
        mit weiterem Start desselben Hundes (neue PO) über die Bestätigungsseite."""
        for nr in range(8):
            for datum, mit_seite in ((self.ALT, False), (self.NEU, False), (self.NEU, True)):
                with self.subTest(weg=nr, datum=datum, mit_seite=mit_seite):
                    self.tearDown()
                    self.setUp()
                    self._datum(datum)
                    if mit_seite:
                        self._zwei_hunde()
                    self._anmelden()
                    pfad, zusatz, knopf, ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"suche_{self.F}{zusatz}": "50",
                             f"anzeige_{self.F}{zusatz}": "30", **knopf}
                    antwort = self.client.post(pfad, data=daten)
                    if mit_seite:
                        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])
                        antwort = self._bestaetigen(pfad, antwort)
                    self.assertEqual(antwort.status_code, 302)
                    self.assertIn(ziel, antwort.headers["Location"])
                    ergebnis = db.get_ergebnis(self.conn, self.ed)
                    self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"],
                                      ergebnis["anzeige_flaechensuche"]), (1, 50, 30))
                    self.assertEqual(self._gewertet(self.ed), 0)
                    daten = self._formular(pfad)
                    del daten[f"dq{zusatz}"]
                    antwort = self.client.post(pfad, data=daten)
                    if mit_seite:
                        antwort = self._bestaetigen(pfad, antwort)
                    self.assertEqual(antwort.status_code, 302)
                    self.assertEqual(self._gewertet(self.ed), 80)

    def test_punkte_und_dq_ungueltige_punkte_werden_gemeldet(self):
        self._zwei_hunde()
        self._anmelden()
        for nr in range(8):
            for punkte, meldung in ((("70", "30"), "nur Werte von 0 bis 60"), (("50", ""), "Suche UND Anzeige"),
                                    (("x", "30"), "nur Zahlen")):
                with self.subTest(weg=nr, punkte=punkte):
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"suche_{self.F}{zusatz}": punkte[0],
                             f"anzeige_{self.F}{zusatz}": punkte[1], **knopf}
                    html = self.client.post(pfad, data=daten).data.decode()
                    self.assertIn(meldung, html)
                    self.assertNotIn(self.BESTAETIGUNG, html)
                    leser = _FormularLeser()
                    leser.feed(html)
                    self.assertEqual((leser.daten[f"dq{zusatz}"], leser.daten[f"suche_{self.F}{zusatz}"]), ("1", punkte[0]))
                    self.assertEqual(self._dq_werte(self.ed), [None])

    def test_punkte_und_dq_konflikte_mit_anderen(self):
        """Hat jemand anderes inzwischen disqualifiziert, gilt der bisherige Konfliktweg (Marco 02.10.2026); hat er
        andere Punkte gespeichert, werden sie nicht überschrieben. Beides wird genannt."""
        for nr in range(8):
            for fremd in ("dq", "dq_nach_abbruch", "punkte"):
                with self.subTest(weg=nr, fremd=fremd):
                    self.tearDown()
                    self.setUp()
                    self._datum(self.ALT)
                    self._anmelden()
                    if fremd == "dq_nach_abbruch":  # beim Laden schon durch Abbruch ohne Grund gesperrt
                        db.setze_ergebnis_status(self.conn, self.ed, False, True)
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"suche_{self.F}{zusatz}": "50", f"anzeige_{self.F}{zusatz}": "30",
                             **knopf}
                    if fremd != "dq_nach_abbruch":
                        daten[f"dq{zusatz}"] = "1"
                    if fremd == "punkte":
                        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
                    else:
                        db.setze_ergebnis_status(self.conn, self.ed, True, fremd == "dq_nach_abbruch")
                    antwort = self.client.post(pfad, data=daten)
                    self.assertEqual(antwort.status_code, 200)
                    ergebnis = db.get_ergebnis(self.conn, self.ed)
                    self.assertEqual(ergebnis["disqualifiziert"], 1)
                    if fremd == "punkte":
                        self.assertIn("(aktuell Suche/Anzeige: 41/21) - deine Eingabe 50/30 wurde nicht gespeichert.",
                                      antwort.data.decode())
                        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]), (41, 21))
                    else:
                        self.assertIn("(aktuell: disqualifiziert) - deine Punkte (Flächensuche 50/30) wurden nicht "
                                      "gespeichert.", antwort.data.decode())
                        self.assertIsNone(ergebnis["suche_flaechensuche"])

    def test_punkte_und_dq_ohne_sperre_am_ende_werden_genannt(self):
        """Der Status wird nicht übernommen (fremder Abbruch) oder die Sperre ist inzwischen anderswo zurückgenommen:
        Gespeichert würden die Punkte sofort gewertet, deshalb werden sie nicht gespeichert, sondern genannt."""
        for nr in range(8):
            for fall, wahl in (("abbruch", "Disqualifiziert"), ("dq_zurueck", "Disqualifiziert"),
                               ("abbruch_zurueck", "Abbruch ohne Grund")):
                with self.subTest(weg=nr, fall=fall):
                    self.tearDown()
                    self.setUp()
                    self._datum(self.ALT)
                    self._anmelden()
                    if fall != "abbruch":
                        db.setze_ergebnis_status(self.conn, self.ed, fall == "dq_zurueck", fall == "abbruch_zurueck")
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"suche_{self.F}{zusatz}": "50", f"anzeige_{self.F}{zusatz}": "30",
                             **knopf}
                    if fall == "abbruch":
                        daten[f"dq{zusatz}"] = "1"
                        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
                    else:
                        db.setze_ergebnis_status(self.conn, self.ed, False, False)
                    antwort = self.client.post(pfad, data=daten)
                    self.assertEqual(antwort.status_code, 200)
                    self.assertIn("Die eingetragenen Punkte (Flächensuche) wurden nicht gespeichert, weil im Formular "
                                  f"„{wahl}“ {'angehakt' if wahl == 'Disqualifiziert' else 'gewählt'} war.",
                                  antwort.data.decode())
                    self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_punkte_und_dq_fremde_dq_waehrend_der_bestaetigungsseite(self):
        for nr in range(8):
            with self.subTest(weg=nr):
                self.tearDown()
                self.setUp()
                self._zwei_hunde()
                self._anmelden()
                pfad, zusatz, knopf, _ziel = self._wege()[nr]
                daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"suche_{self.F}{zusatz}": "50",
                         f"anzeige_{self.F}{zusatz}": "30", **knopf}
                seite = self.client.post(pfad, data=daten)
                db.setze_ergebnis_status(self.conn, self.ed, True, False)  # jemand anderes, samt zweitem Start
                antwort = self._bestaetigen(pfad, seite)
                self.assertEqual(antwort.status_code, 200)
                self.assertIn("deine Punkte (Flächensuche 50/30) wurden nicht gespeichert.", antwort.data.decode())
                self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    def test_punkte_und_dq_im_sammelspeichern(self):
        rex2, _bea = self._zwei_hunde()
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"suche_{self.F}_{self.ed}": "50", f"anzeige_{self.F}_{self.ed}": "30",
                      f"suche_{self.T}_{rex2}": "44", f"anzeige_{self.T}_{rex2}": "33"})
        with patch_web("_TABELLE_SAMMELSPEICHERN_UEBER", 0), \
                patch.object(db, "ergebnisse_sperren", wraps=db.ergebnisse_sperren) as sperren:
            antwort = self._bestaetigen("/ergebnisse", self.client.post("/ergebnisse", data=daten))
        self.assertEqual(antwort.status_code, 302)
        sperren.assert_called()
        self.assertEqual(self._dq_werte(self.ed, rex2), ["ohne_grund"] * 2)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 50)
        self.assertEqual(db.get_ergebnis(self.conn, rex2)["suche_truemmerfeld"], 44)

    def test_neu_gewaehlte_dq_bleibt_bei_fehler_in_anderer_zeile_bearbeitbar(self):
        rex2, _bea = self._zwei_hunde()
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"suche_{self.F}_{self.ed}": "50", f"anzeige_{self.F}_{self.ed}": "30",
                      f"suche_{self.T}_{rex2}": "70", f"anzeige_{self.T}_{rex2}": "33"})
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertIn("Es wurde nichts gespeichert", html)
        self.assertNotRegex(html, r"<input[^>]*\sreadonly")
        # Hat inzwischen jemand anderes disqualifiziert, ist nur die Zeile ohne Fehler nur lesbar.
        db.setze_ergebnis_status(self.conn, rex2, True, False)
        daten[f"dq_{rex2}"] = "1"
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertRegex(html, rf'name="suche_{self.F}_{self.ed}"[^>]*readonly')
        self.assertNotRegex(html, rf'name="suche_{self.T}_{rex2}"[^>]*readonly')

    def test_verletzung_hf_ergibt_eintrag_der_neuen_po(self):
        self._anmelden()
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 30, 20)
        self.assertEqual(self._einzelseite(abbruch="verletzung_hf",
                                           **{"suche_Flächensuche": "30", "anzeige_Flächensuche": "20",
                                              "geladen_suche_Flächensuche": "30",
                                              "geladen_anzeige_Flächensuche": "20"}).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["abbruch_grund"], "verletzung_hf")
        for datum, eintrag in ((self.NEU, "Abbruch wegen Krankheit des Hundeführers"),
                               (self.ALT, "Abbruch wegen Verletzung des Hundeführers")):
            self._datum(datum)
            fertig, _ausstehend = db.berechne_auswertung(self.conn)
            self.assertEqual([t.wertnote.notentext for t in fertig], [eintrag], datum)
            self.assertIn("Abbruch: Verletzung HF", self.client.get("/ergebnisse").data.decode())

    # --- PO5: Grund der Disqualifikation ---------------------------------------------------------

    def test_dq_grund_auf_allen_seiten_auswaehlbar(self):
        self._anmelden()
        for datum in (self.ALT, self.NEU):  # unabhängig vom Datum
            self._datum(datum)
            for pfad in (f"/teilnehmer/{self.ed}", "/ergebnisse", f"/bewertungsbogen/{self.ed}/Fl%C3%A4chensuche"):
                html = self.client.get(pfad).data.decode()
                self.assertIn(f'name="dq_grund_{self.ed}"', html, pfad)
                self.assertIn('<option value="">ohne Grund</option>', html, pfad)
                for code, (text, _eintrag) in db.DQ_GRUENDE.items():
                    self.assertIn(f'<option value="{code}">{text}</option>', html, pfad)

    def test_dq_grund_wird_gespeichert_und_angezeigt(self):
        self._anmelden()
        self._datum(self.ALT)
        antwort = self._einzelseite(dq="1", dq_grund="sozialvertraeglichkeit")
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["dq_grund"]), (1, "sozialvertraeglichkeit"))
        seite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
        self.assertIn('<option value="sozialvertraeglichkeit" selected>', seite)
        self.assertRegex(seite, r'name="geladen_\d+" value="[^"]*[|]sozialvertraeglichkeit[|]"')
        # W6/W15 (UX-Test 12/2026): der Listentext kommt aus shs_core (PO-Wortlaut), nicht aus einer Kopie.
        status = f"disqualifiziert: {db.DQ_GRUENDE['sozialvertraeglichkeit'][0]}"
        self.assertIn(f"Aktuell gespeichert: {status}", seite)
        self.assertIn(status, self.client.get("/teilnehmer").data.decode())
        self.assertIn(status, self.client.get("/ergebnisse").data.decode())
        bogen = self.client.get(f"/bewertungsbogen/{self.ed}/Fl%C3%A4chensuche").data.decode()
        self.assertIn(status, bogen)
        # Ohne Grund bleibt der Text wie bisher.
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self.assertIn(">disqualifiziert</span>", self.client.get("/ergebnisse").data.decode())

    def test_unbekannter_dq_grund_wird_abgelehnt(self):
        self._anmelden()
        antwort = self._einzelseite(dq="1", dq_grund="<script>x</script>")
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn("Unbekannter Grund der Disqualifikation.", html)
        self.assertNotIn("<script>x</script>", html)
        self.assertFalse(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"])
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "gibtsnicht"})
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Unbekannter Grund der Disqualifikation.", antwort.data.decode())
        self.assertFalse(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"])

    def test_dq_grund_ohne_haken_abgelehnt_aber_dq_zuruecknehmen_geht(self):
        self._anmelden()
        antwort = self._einzelseite(dq_grund="fehlverhalten_hf")  # Grund neu gewählt, Häkchen vergessen
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("gilt nur zusammen mit „Disqualifiziert“", antwort.data.decode())
        self.assertFalse(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"])
        # Stand der Grund schon so da, nimmt das Entfernen des Häkchens die Disqualifikation zurück.
        db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund="fehlverhalten_hf")
        daten = self._formular(f"/teilnehmer/{self.ed}")
        daten.pop(f"dq_{self.ed}")
        self.assertEqual(daten[f"dq_grund_{self.ed}"], "fehlverhalten_hf")
        self.assertEqual(self.client.post(f"/teilnehmer/{self.ed}", data=daten).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["dq_grund"]), (0, None))

    def test_nur_den_dq_grund_aendern_wird_gespeichert(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        self.assertEqual(daten[f"geladen_{self.ed}"], ",|1|")  # Format ohne Grund unverändert
        daten[f"dq_grund_{self.ed}"] = "fehlverhalten_hf"
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("gespeichert=1", antwort.headers["Location"])
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["dq_grund"], "fehlverhalten_hf")
        self.assertEqual(self._formular("/ergebnisse")[f"geladen_{self.ed}"], ",|fehlverhalten_hf|")

    def test_fremd_geaenderter_dq_grund_ergibt_konflikt(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund="sozialvertraeglichkeit")  # anderer Richter
        daten[f"dq_grund_{self.ed}"] = "fehlverhalten_hf"
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", antwort.data.decode())
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["dq_grund"], "sozialvertraeglichkeit")
        # Unverändert abgeschickt (Grund wie geladen) ist dagegen kein Konflikt und ändert nichts.
        daten = self._formular("/ergebnisse")
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["dq_grund"], "sozialvertraeglichkeit")

    def test_kaputter_dq_teil_im_geladen_feld_ist_ein_konflikt(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten[f"geladen_{self.ed}"] = ",|gibtsnicht|"
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "sozialvertraeglichkeit"})
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        self.assertFalse((db.get_ergebnis(self.conn, self.ed) or {}).get("disqualifiziert"))
        daten = {**_FormularLeser_daten(antwort.data.decode()), f"uebernehmen_{self.ed}": "1"}
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["dq_grund"], "sozialvertraeglichkeit")

    # --- PO3: Umfang einer Disqualifikation, Bestätigungsseite (Marco 23.12.2026) ---------------------

    HF, SOZIAL = "fehlverhalten_hf", "sozialvertraeglichkeit"
    #: Steht nur auf der Bestätigungsseite; ihre Überschrift richtet sich nach der Eingabe (TestWebUxRunde2).
    BESTAETIGUNG = '<input type="hidden" name="dq_bestaetigt"'

    def _dq_werte(self, *ids):
        return [db.dq_wert(db.get_ergebnis(self.conn, tid)) for tid in ids]

    def _zwei_hunde(self):
        """Dieselbe Person: Rex mit zweitem Start, dazu Bea als zweiter Hund."""
        return (self._teilnehmer("Muster", "Anna", "Rex", 2, self.T),
                self._teilnehmer("Muster", "Anna", "Bea", 3, self.F))

    def _bestaetigen(self, pfad, seite, **knopf):
        """Schickt die Bestätigungsseite so ab, wie es der Browser mit dem genannten Knopf täte."""
        html = seite.data.decode()
        self.assertEqual(seite.status_code, 200)
        self.assertIn(self.BESTAETIGUNG, html)
        leser = _FormularLeser()
        leser.feed(html)
        return self.client.post(pfad, data={**leser.daten, **knopf})

    def _wege(self):
        """Alle acht Speicherwege: (Pfad, Feld-Zusatz, Knopf des Formulars, Teil der Zieladresse)."""
        bogen = f"/bewertungsbogen/{self.ed}/{quote(self.F)}"
        return [
            (f"/teilnehmer/{self.ed}", f"_{self.ed}", {}, "/teilnehmer"),
            (f"/teilnehmer/{self.ed}", f"_{self.ed}", {"bogen": self.F}, bogen),
            ("/ergebnisse", f"_{self.ed}", {}, "/ergebnisse"),
            ("/ergebnisse", f"_{self.ed}", {"bogen": f"{self.ed}:{self.F}"}, bogen),
            (bogen, f"_{self.ed}", {"weiter": "naechster"}, "/"),
            (bogen, f"_{self.ed}", {"weiter": "tabelle"}, "/ergebnisse"),
            (bogen, f"_{self.ed}", {"weiter": "bogen"}, bogen),
            (bogen, f"_{self.ed}", {"weiter": f"disziplin:{self.T}"}, "/bewertungsbogen/"),
        ]

    def test_bestaetigungsseite_auf_allen_acht_wegen(self):
        for nr, (_pfad, _zusatz, _knopf, _ziel) in enumerate(self._wege()):
            for umfang in ("alle", "hund", "abbrechen"):
                with self.subTest(weg=nr, umfang=umfang):
                    self.tearDown()
                    self.setUp()
                    rex2, bea = self._zwei_hunde()
                    self._anmelden()
                    pfad, zusatz, knopf, ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.HF, **knopf}
                    seite = self.client.post(pfad, data=daten)
                    self.assertEqual(self._dq_werte(self.ed, rex2, bea), [None] * 3)
                    html = seite.data.decode()
                    self.assertIn("Start-Nr. 3, Muster, Anna mit Bea (Fläche LK 1)", html)
                    self.assertNotIn("<script", html)
                    if umfang == "abbrechen":
                        antwort = self._bestaetigen(pfad, seite, dq_abbrechen="1")
                        self.assertEqual(antwort.status_code, 200)
                        self.assertIn("Mit diesem Schritt wurde nichts gespeichert. Deine Eingaben stehen noch da.",
                                      antwort.data.decode())
                        leser = _FormularLeser()
                        leser.feed(antwort.data.decode())
                        self.assertEqual((leser.daten[f"dq{zusatz}"], leser.daten[f"dq_grund{zusatz}"]), ("1", self.HF))
                        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [None] * 3)
                        continue
                    antwort = self._bestaetigen(pfad, seite, **{f"dq_umfang_{self.ed}": umfang})
                    self.assertEqual(antwort.status_code, 302)
                    self.assertIn(ziel, antwort.headers["Location"])
                    self.assertEqual(self._dq_werte(self.ed, rex2, bea),
                                     [self.HF, self.HF, self.HF if umfang == "alle" else None])

    def test_bestaetigungsseite_zeigt_im_kopf_den_termin(self):
        """Bilder zum Handbuch 25.12.2026: Im Kopf stand „SHS-Prüfungsprogramm“ statt Verein und Datum."""
        self._zwei_hunde()
        self._anmelden()
        kopf = re.compile(r'<span class="titel">.*?</span></span>', re.S)
        vorher = kopf.search(self.client.get(f"/teilnehmer/{self.ed}").data.decode()).group()
        self.assertIn("Testverein", vorher)
        self.assertIn("06.03.2027", vorher)
        for pfad, zusatz, knopf, _ziel in self._wege():
            with self.subTest(pfad=pfad, knopf=knopf):
                daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.HF, **knopf}
                html = self.client.post(pfad, data=daten).data.decode()
                self.assertIn(self.BESTAETIGUNG, html)
                self.assertEqual(kopf.search(html).group(), vorher)

    def test_grund_hund_und_ohne_grund_mit_hinweis_danach(self):
        rex2, bea = self._zwei_hunde()
        fremd = self._teilnehmer("Beispiel", "Bernd", "Bello", 4, self.T)
        self._anmelden()
        pfad = f"/teilnehmer/{self.ed}"
        seite = self._einzelseite(dq="1", dq_grund=self.SOZIAL)
        self.assertNotIn("Nur Starts von", seite.data.decode())  # nur ein Hund: keine Wahl
        antwort = self._bestaetigen(pfad, seite)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea, fremd), [self.SOZIAL, self.SOZIAL, None, None])
        liste = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Auch disqualifiziert: Start-Nr. 2, Muster, Anna mit Rex (Trümmer LK 1).", liste)
        self.assertNotIn("Auch disqualifiziert", self.client.get("/teilnehmer").data.decode())  # nur einmal

    def test_ruecknahme_gilt_fuer_alle_starts(self):
        """a) und e): auch bei anderem Grund und bei „keine Teilnahme“; der zweite Hund behält seinen Grund."""
        rex2, bea = self._zwei_hunde()
        db.setze_keine_teilnahme(self.conn, rex2, True)
        db.setze_status_mehrere(self.conn, {self.ed: self.SOZIAL, rex2: "ohne_grund", bea: self.SOZIAL},
                                weitergeben=False)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        del daten[f"dq_{self.ed}"]
        seite = self.client.post("/ergebnisse", data=daten)
        self.assertIn("Alle zurücknehmen", seite.data.decode())
        self.assertIn("Start-Nr. 2, Muster, Anna mit Rex (Trümmer LK 1, keine Teilnahme)", seite.data.decode())
        antwort = self._bestaetigen("/ergebnisse", seite)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [None, None, self.SOZIAL])
        self.assertIn("Disqualifikation auch zurückgenommen: Start-Nr. 2",
                      self.client.get(antwort.headers["Location"]).data.decode())

    def test_grundwechsel_und_eigener_grund_faellt_weg(self):
        rex2, bea = self._zwei_hunde()
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        pfad = f"/bewertungsbogen/{self.ed}/{quote(self.F)}"

        def grund_waehlen(grund, **knopf):
            daten = {**self._formular(pfad), f"dq_grund_{self.ed}": grund, "weiter": "bogen"}
            return self._bestaetigen(pfad, self.client.post(pfad, data=daten), **knopf)

        grund_waehlen(self.HF, **{f"dq_umfang_{self.ed}": "alle"})  # c) alle bekommen den Grund
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [self.HF] * 3)
        grund_waehlen(self.SOZIAL)  # b) der zweite Hund wird frei
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [self.SOZIAL, self.SOZIAL, None])
        # Eigener Grund von Bea, dann unsportliches Verhalten mit Rex: ihre Rücknahme wechselt nur den Grund.
        db.setze_ergebnis_status(self.conn, bea, True, False, dq_grund=self.SOZIAL)
        db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund=self.HF)
        daten = self._formular("/ergebnisse")
        del daten[f"dq_{bea}"]
        seite = self.client.post("/ergebnisse", data=daten)
        self.assertIn("anders als eingegeben", seite.data.decode())
        self._bestaetigen("/ergebnisse", seite)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [self.HF] * 3)

    def test_gleicher_hund_mit_anderem_hundefuehrer(self):
        chip = "999000000000001"
        db.delete_teilnehmer(self.conn, self.ed)
        self.ed, fremd = (db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname=vorname, rufname_hund="Rex", art="ED", stufe=1, disziplin=self.F,
            startnummer=nr, chip_nr=chip)) for vorname, nr in (("Anna", 1), ("Jan", 2)))
        self._anmelden()
        self.assertEqual(self._einzelseite(dq="1", dq_grund=self.HF).status_code, 302)  # keine Rückfrage
        self.assertEqual(self._dq_werte(self.ed, fremd), [self.HF, None])
        db.setze_ergebnis_status(self.conn, self.ed, False, False)
        self._bestaetigen(f"/teilnehmer/{self.ed}", self._einzelseite(dq="1", dq_grund=self.SOZIAL))
        self.assertEqual(self._dq_werte(self.ed, fremd), [self.SOZIAL] * 2)

    def test_keine_rueckfrage_ohne_weitere_starts_oder_nach_alter_po(self):
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        daten = self._formular("/ergebnisse")
        # d) Beide Starts in einem Formular: nichts Weiteres betroffen, auch kein Scheinkonflikt.
        daten.update({f"dq_{self.ed}": "1", f"dq_{rex2}": "1"})
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), ["ohne_grund", "ohne_grund", None])
        self._datum(self.ALT)
        daten = self._formular("/ergebnisse")
        daten[f"dq_grund_{self.ed}"] = self.HF
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [self.HF, "ohne_grund", None])
        self.assertNotIn("Auch disqualifiziert", self.client.get(antwort.headers["Location"]).data.decode())

    def test_tabelle_eine_seite_fuer_alles(self):
        """Mehrere Fälle und Punkte in einem Formular: eine Seite, Wahl je Fall, danach alles gespeichert."""
        rex2, bea = self._zwei_hunde()
        ulk, ulk2, kim = (self._teilnehmer("Beispiel", "Bernd", hund, nr, disziplin)
                          for hund, nr, disziplin in (("Ulk", 4, self.F), ("Ulk", 5, self.T), ("Kim", 6, self.F)))
        andere = self._teilnehmer("Probe", "Paul", "Bello", 7, self.F)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        for tid in (self.ed, ulk):
            daten.update({f"dq_{tid}": "1", f"dq_grund_{tid}": self.HF})
        daten.update({f"suche_{self.F}_{andere}": "50", f"anzeige_{self.F}_{andere}": "30",
                      f"suche_{self.T}_{rex2}": "40", f"anzeige_{self.T}_{rex2}": "20"})
        seite = self.client.post("/ergebnisse", data=daten)
        html = seite.data.decode()
        self.assertEqual(html.count("<fieldset>"), 2)
        # Die Auswahl steht vor der Liste, und der Knopf verspricht nichts anderes als die Auswahl.
        self.assertLess(html.rindex("<fieldset>"), html.index("Wird disqualifiziert</h2>"))
        self.assertIn('<button type="submit">Auswahl übernehmen</button>', html)
        self.assertNotIn(">Alle disqualifizieren</button>", html)
        self.assertIsNone(db.get_ergebnis(self.conn, andere)["suche_flaechensuche"])
        # Ohne Wahl je Fall fragt der Server noch einmal, statt eine Vorgabe anzunehmen.
        seite = self._bestaetigen("/ergebnisse", seite)
        self.assertIn("Bitte noch einmal prüfen", seite.data.decode())
        antwort = self._bestaetigen("/ergebnisse", seite, **{f"dq_umfang_{self.ed}": "alle", f"dq_umfang_{ulk}": "hund"})
        self.assertEqual(antwort.status_code, 302)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea, ulk, ulk2, kim), [self.HF] * 5 + [None])
        self.assertEqual(db.get_ergebnis(self.conn, andere)["suche_flaechensuche"], 50)
        # Punkte eines eben mit disqualifizierten Starts bleiben erhalten und zählen nur nicht.
        self.assertEqual(db.get_ergebnis(self.conn, rex2)["suche_truemmerfeld"], 40)

    def test_bestaetigen_prueft_konflikte_und_liste_neu(self):
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF})
        seite = self.client.post("/ergebnisse", data=daten)
        # Inzwischen kommt ein Start der Person dazu: die Liste stimmt nicht mehr, der Server fragt erneut.
        neu = self._teilnehmer("Muster", "Anna", "Cid", 8, self.T)
        seite = self._bestaetigen("/ergebnisse", seite, **{f"dq_umfang_{self.ed}": "alle"})
        self.assertIn("Bitte noch einmal prüfen", seite.data.decode())
        self.assertEqual(self._dq_werte(self.ed, rex2, bea, neu), [None] * 4)
        # Dann ändert jemand anderes den Status der Zeile selbst: Konflikt, nichts wird überschrieben.
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
        antwort = self._bestaetigen("/ergebnisse", seite, **{f"dq_umfang_{self.ed}": "alle"})
        self.assertIn("wurde inzwischen von jemand anderem", antwort.data.decode())
        self.assertEqual(self._dq_werte(self.ed, rex2, bea, neu), [None] * 4)

    def test_einzelseite_punktekonflikt_hinter_der_bestaetigungsseite(self):
        """C7: Speichert jemand anderes Punkte, während die Bestätigungsseite offen ist, gilt die Bestätigung nur für
        die Disqualifikation; die Punkte sind ein Konflikt und werden erst mit dem nächsten Speichern ersetzt."""
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        pfad = f"/teilnehmer/{self.ed}"
        daten = {**self._formular(pfad), "dq": "1", "dq_grund": self.HF,
                 f"suche_{self.F}": "40", f"anzeige_{self.F}": "20"}
        seite = self.client.post(pfad, data=daten)
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 33, 32)
        antwort = self._bestaetigen(pfad, seite, **{f"dq_umfang_{self.ed}": "alle"})
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 200)
        self.assertIn("(aktuell Suche/Anzeige: 33/32) - deine Eingabe 40/20 wurde nicht gespeichert.", html)
        self.assertIn("Auch disqualifiziert: ", html)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [self.HF] * 3)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 33)
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu.get(f"dq_{self.ed}"), neu[f"suche_{self.F}_{self.ed}"]), ("1", "40"))
        self.assertEqual(self.client.post(pfad, data=neu).status_code, 302)  # ohne neue Rückfrage
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 40)

    def test_aenderung_zwischen_pruefung_und_schreiben_fragt_neu(self):
        """Kommt genau zwischen Prüfung und Schreiben ein Start der Person dazu, wird nichts gespeichert, sondern
        neu gefragt - auch wenn zuvor keine oder eine andere Liste bestätigt war."""
        original = db.setze_status_mehrere
        for nr in (0, 2, 6):  # Einzelseite, Tabelle, Bogen
            for bestaetigt in (False, True):
                with self.subTest(weg=nr, bestaetigt=bestaetigt):
                    self.tearDown()
                    self.setUp()
                    bekannt = [self._teilnehmer("Muster", "Anna", "Bea", 3, self.F)] if bestaetigt else []
                    self._anmelden()
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    daten = {**self._formular(pfad), f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.HF, **knopf}
                    neu = []

                    def schreiben(conn, *args, _neu=neu, **kwargs):
                        if not _neu:
                            _neu.append(self._teilnehmer("Muster", "Anna", "Cid", 8, self.T))
                        return original(conn, *args, **kwargs)

                    wahl = {f"dq_umfang_{self.ed}": "alle"}
                    if bestaetigt:
                        seite = self.client.post(pfad, data=daten)
                        with patch.object(db, "setze_status_mehrere", schreiben):
                            seite = self._bestaetigen(pfad, seite, **wahl)
                        self.assertIn("Bitte noch einmal prüfen", seite.data.decode())
                    else:
                        with patch.object(db, "setze_status_mehrere", schreiben):
                            seite = self.client.post(pfad, data=daten)
                    self.assertIn("mit Cid", seite.data.decode())
                    alle = (self.ed, *bekannt, *neu)
                    self.assertEqual(self._dq_werte(*alle), [None] * len(alle))
                    self.assertEqual(self._bestaetigen(pfad, seite, **wahl).status_code, 302)
                    self.assertEqual(self._dq_werte(*alle), [self.HF] * len(alle))

    def test_huelle_der_bestaetigungsseite_sperrt_die_umhuellte_verbindung(self):
        roh = MagicMock()
        huelle = app_web_ablauf._EineTransaktion(db._PostgresConnection(roh))
        huelle.ergebnisse_sperren()
        self.assertEqual([c.args[0] for c in roh.cursor.return_value.execute.call_args_list],
                         ["SELECT teilnehmer_id FROM ergebnisse ORDER BY teilnehmer_id FOR UPDATE"])
        self.assertFalse(huelle.geschrieben)

    def test_aenderung_beim_warten_auf_die_sperre_ergibt_konflikt(self):
        """Was ein anderer speichert, während das Speichern in einer Transaktion auf die Zeilensperre wartet, wird
        gemeldet statt überschrieben (Punkte und Status)."""
        rex2, _bea = self._zwei_hunde()
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"suche_{self.F}_{self.ed}": "50", f"anzeige_{self.F}_{self.ed}": "30",
                      f"abbruch_{rex2}": "krankheit"})

        def anderer_speichert(_conn):
            db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
            db.setze_ergebnis_status(self.conn, rex2, False, True, abbruch_grund="ungehorsam")

        with patch_web("_TABELLE_SAMMELSPEICHERN_UEBER", 0), \
                patch.object(db, "ergebnisse_sperren", anderer_speichert):
            antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        self.assertIn("(aktuell Suche/Anzeige: 41/21) - deine Eingabe 50/30 wurde nicht gespeichert.", html)
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 41)
        self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, rex2)), "ungehorsam")

    def test_sperre_vor_jedem_versuch(self):
        """Nach dem Zurücknehmen beginnt das Speichern von vorn, mit neuer Sperre - beim Sammelspeichern wie auf der
        Bestätigungsseite, dort auf der umhüllten Verbindung."""
        schreiben_echt, lesen_echt = db.setze_status_mehrere, db.ergebnisse_je_teilnehmer
        for bestaetigt in (False, True):
            with self.subTest(bestaetigt=bestaetigt):
                self.tearDown()
                self.setUp()
                if bestaetigt:
                    self._zwei_hunde()
                self._anmelden()
                daten = {**self._formular("/ergebnisse"), f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF}
                seite = self.client.post("/ergebnisse", data=daten) if bestaetigt else None
                ablauf = []

                def sperren(conn):
                    self.assertNotIsInstance(conn, app_web_ablauf._EineTransaktion)
                    ablauf.append("sperren")

                def lesen(conn):
                    ablauf.append("lesen")
                    return lesen_echt(conn)

                def schreiben(conn, *args, **kwargs):
                    if "schreiben" not in ablauf:
                        self._teilnehmer("Muster", "Anna", "Cid", 8, self.T)
                    ablauf.append("schreiben")
                    return schreiben_echt(conn, *args, **kwargs)

                with patch_web("_TABELLE_SAMMELSPEICHERN_UEBER", 200 if bestaetigt else 0), \
                        patch.object(db, "ergebnisse_sperren", sperren), \
                        patch.object(db, "ergebnisse_je_teilnehmer", lesen), \
                        patch.object(db, "setze_status_mehrere", schreiben):
                    antwort = (self._bestaetigen("/ergebnisse", seite, **{f"dq_umfang_{self.ed}": "alle"}) if bestaetigt
                               else self.client.post("/ergebnisse", data=daten))
                self.assertIn("mit Cid", antwort.data.decode())
                self.assertEqual(ablauf[:5], ["sperren", "lesen", "schreiben", "sperren", "lesen"])

    def test_staendig_andere_folgen_zeigen_die_eingaben_statt_einer_fehlerseite(self):
        """Ändert sich bei jedem Versuch genau vor dem Schreiben etwas, wird nichts gespeichert; das Formular steht mit
        den Eingaben und einem Hinweis wieder da und lässt sich danach speichern."""
        original, aufrufe = db.setze_status_mehrere, []

        def schreiben(*args, **kwargs):
            aufrufe.append(1)
            plan = original(*args, **kwargs)
            return dataclasses.replace(plan, vorher={**plan.vorher, self.ed: "anders"})

        for nr in (0, 2, 6):  # Einzelseite, Tabelle, Bogen
            for bestaetigt in (False, True):
                with self.subTest(weg=nr, bestaetigt=bestaetigt):
                    self.tearDown()
                    self.setUp()
                    aufrufe.clear()
                    ids = (self.ed, *(self._zwei_hunde() if bestaetigt else ()))
                    self._anmelden()
                    pfad, zusatz, knopf, _ziel = self._wege()[nr]
                    eingaben = {f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.HF}
                    daten = {**self._formular(pfad), **eingaben, **knopf}
                    wahl = {f"dq_umfang_{self.ed}": "alle"}
                    if bestaetigt:
                        seite = self.client.post(pfad, data=daten)
                    with patch.object(db, "setze_status_mehrere", schreiben):
                        antwort = (self._bestaetigen(pfad, seite, **wahl) if bestaetigt
                                   else self.client.post(pfad, data=daten))
                    self.assertEqual((antwort.status_code, len(aufrufe)), (200, app_web_regeln._DQ_VERSUCHE))
                    self.assertIn("Bitte speichere noch einmal.", antwort.data.decode())
                    self.assertEqual(self._dq_werte(*ids), [None] * len(ids))
                    leser = _FormularLeser()
                    leser.feed(antwort.data.decode())
                    self.assertEqual({k: leser.daten.get(k) for k in eingaben}, eingaben)
                    antwort = self.client.post(pfad, data={**leser.daten, **knopf})
                    if bestaetigt:
                        antwort = self._bestaetigen(pfad, antwort, **wahl)
                    self.assertEqual(antwort.status_code, 302)
                    self.assertEqual(self._dq_werte(*ids), [self.HF] * len(ids))

    def test_fremde_aenderung_direkt_vor_dem_schreiben_ist_ein_konflikt(self):
        self._anmelden()
        daten = {**self._formular("/ergebnisse"), f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.SOZIAL}
        original, aufrufe = db.setze_status_mehrere, []

        def schreiben(conn, *args, **kwargs):
            aufrufe.append(1)
            if len(aufrufe) == 1:
                original(conn, {self.ed: self.HF})
            return original(conn, *args, **kwargs)

        with patch.object(db, "setze_status_mehrere", schreiben):
            antwort = self.client.post("/ergebnisse", data=daten)
        self.assertIn("wurde inzwischen von jemand anderem", antwort.data.decode())
        self.assertEqual(self._dq_werte(self.ed), [self.HF])

    def test_konfliktzeile_steht_nicht_in_der_vorschau(self):
        """Eine Zeile, die inzwischen jemand anderes geändert hat, wird nicht geschrieben und fragt auch nicht."""
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        daten = {**self._formular("/ergebnisse"), f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF}
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertNotIn(self.BESTAETIGUNG, html)
        self.assertIn("wurde inzwischen von jemand anderem", html)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [None] * 3)

    def test_aenderung_wird_auch_fuer_mitgeaenderte_starts_gemerkt(self):
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        pfad = f"/teilnehmer/{self.ed}"
        seite = self.client.post(pfad, data={**self._formular(pfad), "dq": "1", "dq_grund": self.HF})
        self.assertEqual(db.aenderungen_lesen(self.conn), {})
        self._bestaetigen(pfad, seite, **{f"dq_umfang_{self.ed}": "hund"})
        gemerkt = db.aenderungen_lesen(self.conn)
        self.assertEqual({tid: gemerkt[tid][db.BEREICH_STATUS][0] for tid in gemerkt},
                         {self.ed: _ADMIN_NAME, rex2: _ADMIN_NAME})

    def test_bestaetigungsseite_schreibt_vorher_auch_keine_notiz(self):
        self._zwei_hunde()
        self._anmelden()
        pfad = f"/bewertungsbogen/{self.ed}/{quote(self.F)}"
        notiz = "\nZeile <b>1</b>\n„Zeile 2“ & mehr"
        daten = {**self._formular(pfad), f"dq_{self.ed}": "1", f"notiz_{self.ed}": notiz, "weiter": "bogen"}
        with patch.object(db, "setze_notiz") as setze_notiz:
            seite = self.client.post(pfad, data=daten)
        setze_notiz.assert_not_called()
        self.assertNotIn("<b>1</b>", seite.data.decode())
        # Auch Zeilenumbrüche der Notiz kommen unverändert wieder an.
        self._bestaetigen(pfad, seite)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], notiz.strip())

    def test_bestaetigung_braucht_csrf_token(self):
        rex2, bea = self._zwei_hunde()
        self._anmelden()
        seite = self._einzelseite(dq="1", dq_grund=self.HF)
        leser = _FormularLeser()
        leser.feed(seite.data.decode())
        self.assertTrue(leser.daten["csrf_token"])
        antwort = FlaskClient.post(self.client, f"/teilnehmer/{self.ed}", data={
            **leser.daten, "csrf_token": "falsch", f"dq_umfang_{self.ed}": "alle"})
        self.assertEqual(antwort.status_code, 403)
        self.assertEqual(self._dq_werte(self.ed, rex2, bea), [None] * 3)

    def _sammelformular(self, schreibfehler: bool):
        """Tabelle mit mehr als 200 Zeilen (Sammelspeichern): DQ am ersten Start von „Rex“ und Punkte in der
        letzten Zeile. Mit `schreibfehler` scheitert das Schreiben dieser Punkte (Datenbankfehler -> 500).
        Liefert (Antwort, ID des zweiten Starts von Rex)."""
        zweiter = self._teilnehmer("Muster", "Anna", "Rex", 2, self.T)
        letzter = [self._teilnehmer(f"Fuell{i}", "X", f"Hund{i}", 100 + i, self.F) for i in range(205)][-1]
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "sozialvertraeglichkeit",
                      f"suche_{self.F}_{letzter}": "20", f"anzeige_{self.F}_{letzter}": "7"})
        seite = self.client.post("/ergebnisse", data=daten)
        if not schreibfehler:
            return self._bestaetigen("/ergebnisse", seite), zweiter
        alt = app_web.app.config.get("PROPAGATE_EXCEPTIONS")
        app_web.app.config["PROPAGATE_EXCEPTIONS"] = False  # sonst reicht der Testclient die Ausnahme durch
        try:
            with patch.object(db, "eintragen_ergebnis", side_effect=sqlite3.OperationalError("disk I/O error")):
                antwort = self._bestaetigen("/ergebnisse", seite)
        finally:
            app_web.app.config["PROPAGATE_EXCEPTIONS"] = alt
        self.conn.rollback()  # wie das Schließen der Verbindung nach dem 500
        return antwort, zweiter

    def test_gescheitertes_sammelspeichern_zeigt_keinen_auch_dq_hinweis(self):
        """Prüfung 15.12.2026 (a): Scheitert das Sammelspeichern (mehr als 200 Zeilen) mit einem
        Datenbankfehler, ist nichts gespeichert - dann darf die Folgeseite auch nichts von „Auch
        disqualifiziert“ erzählen."""
        antwort, zweiter = self._sammelformular(schreibfehler=True)
        self.assertEqual(antwort.status_code, 500)
        self.assertEqual(self._dq_werte(self.ed, zweiter), [None, None])
        self.assertNotIn("Auch disqualifiziert", self.client.get("/ergebnisse").data.decode())
        self.assertNotIn("Auch disqualifiziert", self.client.get("/teilnehmer").data.decode())

    def test_erfolgreiches_sammelspeichern_zeigt_den_auch_dq_hinweis(self):
        antwort, zweiter = self._sammelformular(schreibfehler=False)
        self.assertEqual(antwort.status_code, 302)
        self.assertTrue(db.get_ergebnis(self.conn, zweiter)["disqualifiziert"])
        tabelle = self.client.get(antwort.headers["Location"]).data.decode()
        self.assertIn("Auch disqualifiziert: Start-Nr. 2, Muster, Anna", tabelle)

    def test_tabelle_behaelt_abbruch_unabhaengig_von_der_zeilenreihenfolge(self):
        """Der Abbruch einer Zeile, deren Start dasselbe Formular mit disqualifiziert, bleibt eingetragen; setzt
        sie selbst eine DQ mit anderem Grund, gilt „unsportliches Verhalten“ - egal, welche Zeile vorne steht."""
        for dq_bei_erstem in (True, False):
            for eigene_dq in (False, True):
                with self.subTest(dq_bei_erstem=dq_bei_erstem, eigene_dq=eigene_dq):
                    self.tearDown()
                    self.setUp()
                    zweiter = self._teilnehmer("Muster", "Anna", "Rex", 2, self.T)
                    mit_dq, mit_abbruch = (self.ed, zweiter) if dq_bei_erstem else (zweiter, self.ed)
                    self._anmelden()
                    daten = self._formular("/ergebnisse")
                    daten.update({f"dq_{mit_dq}": "1", f"dq_grund_{mit_dq}": self.SOZIAL,
                                  f"abbruch_{mit_abbruch}": "krankheit"})
                    if eigene_dq:
                        daten.update({f"dq_{mit_abbruch}": "1", f"dq_grund_{mit_abbruch}": self.HF})
                    antwort = self._bestaetigen("/ergebnisse", self.client.post("/ergebnisse", data=daten))
                    self.assertEqual(antwort.status_code, 302)
                    self.assertEqual(self._dq_werte(mit_dq, mit_abbruch), [self.HF if eigene_dq else self.SOZIAL] * 2)
                    ergebnis = db.get_ergebnis(self.conn, mit_abbruch)
                    self.assertEqual((ergebnis["abbruch"], ergebnis["abbruch_grund"]), (1, "krankheit"))

    def test_punktekonflikt_im_mit_disqualifizierten_start_bleibt_gemeldet(self):
        """Gegenprüfung 15.12.2026: Ein echter fremder Punktekonflikt bleibt als solcher gemeldet."""
        ausloeser = self._teilnehmer("Muster", "Anna", "Rex", 2, self.T)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 50, 20)  # jemand anderes
        daten.update({f"suche_{self.F}_{self.ed}": "60", f"anzeige_{self.F}_{self.ed}": "30",
                      f"dq_{ausloeser}": "1"})
        seite = self._bestaetigen("/ergebnisse", self.client.post("/ergebnisse", data=daten)).data.decode()
        self.assertIn("wurde inzwischen von jemand anderem etwas", seite)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["suche_flaechensuche"], ergebnis["disqualifiziert"]), (50, 1))

    # --- Gezielte Tests aus der Mutationsprüfung 15.12.2026 -----------------------------------

    def test_auch_dq_merken_sammelt_nur_im_selben_termin(self):
        with app_web.app.test_request_context():
            session["schema_name"] = "termin_a"
            app_web_ablauf._auch_dq_merken([11])
            app_web_ablauf._auch_dq_merken([12, 11])
            self.assertEqual(session[app_web_regeln._AUCH_DQ_SCHLUESSEL], {"termin": "termin_a", "ids": [11, 12]})
            session["schema_name"] = "termin_b"  # anderer Termin: das Gemerkte gilt nicht mehr
            app_web_ablauf._auch_dq_merken([13])
            self.assertEqual(session[app_web_regeln._AUCH_DQ_SCHLUESSEL], {"termin": "termin_b", "ids": [13]})

    def test_auch_dq_hinweis_uebergeht_geloeschte_und_nennt_zurueckgezogene_starts(self):
        keine = self._teilnehmer("Muster", "Anna", "Rex", 2, self.T)
        db.setze_keine_teilnahme(self.conn, keine, True)
        geloescht = self._teilnehmer("Muster", "Anna", "Rex", 3, self.T)
        db.delete_teilnehmer(self.conn, geloescht)
        with app_web.app.test_request_context():
            session["schema_name"] = "termin_a"
            app_web_ablauf._auch_dq_merken([geloescht])
            self.assertEqual(app_web_ablauf._mit_auch_dq_hinweis(self.conn, "Gespeichert."), "Gespeichert.")
            self.assertNotIn(app_web_regeln._AUCH_DQ_SCHLUESSEL, session)
            app_web_ablauf._auch_dq_merken([geloescht, keine])
            self.assertEqual(
                app_web_ablauf._mit_auch_dq_hinweis(self.conn, None),
                "Auch disqualifiziert: Start-Nr. 2, Muster, Anna mit Rex (Trümmer LK 1, keine Teilnahme).")

    def test_einzelseite_kaputtes_geladen_status_passt_zu_keinem_stand(self):
        for roh in ("kaputt|", "0", "1|gibtsnicht"):
            with self.subTest(roh):
                self._anmelden()
                antwort = self._einzelseite(geladen_status=roh, dq="1")
                self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", antwort.data.decode())
                self.assertFalse((db.get_ergebnis(self.conn, self.ed) or {}).get("disqualifiziert"))

    def test_einheit_entscheiden_ueberspringt_unveraendertes(self):
        for unveraendert, schon_gleich in ((True, False), (False, True), (True, True)):
            self.assertEqual(app_web_regeln._einheit_entscheiden(unveraendert, schon_gleich, True, False),
                             app_web_regeln._UEBERSPRINGEN)
        self.assertEqual(app_web_regeln._einheit_entscheiden(False, False, True, False), app_web_regeln._KONFLIKT)
        self.assertEqual(app_web_regeln._einheit_entscheiden(False, False, True, True), app_web_regeln._SCHREIBEN)

    def test_status_einheiten_und_aenderung_committen_standardmaessig(self):
        self.assertFalse(self.conn.in_transaction)
        with app_web.app.test_request_context():
            session["benutzername"] = "richter"
            app_web_ablauf._aenderung_merken(self.conn, self.ed, db.BEREICH_STATUS)
            self.assertFalse(self.conn.in_transaction)
            freigabe = app_web_regeln._DqFreigabe(frozenset(), app_web_regeln._dq_pruefwert(
                db.dq_vorschau(self.conn, {self.ed: None})))
            geschrieben, konflikte, _plan = app_web_ablauf._status_einheiten_schreiben(
                self.conn, {self.ed: ((False, "krankheit", ""), (False, "", ""))}, {}, freigabe)
            self.assertEqual((geschrieben, konflikte), ({self.ed}, {}))
            self.assertFalse(self.conn.in_transaction)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["abbruch"], 1)

    def test_status_einheiten_melden_konflikt_als_nicht_geschrieben(self):
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")  # jemand anderes
        with app_web.app.test_request_context():
            geschrieben, konflikte, plan = app_web_ablauf._status_einheiten_schreiben(
                self.conn, {self.ed: ((True, "", ""), (False, "", ""))},
                {self.ed: db.get_ergebnis(self.conn, self.ed)}, app_web_regeln._DqFreigabe(frozenset(), ""))
        self.assertEqual((geschrieben, plan), (set(), None))
        self.assertIn("inzwischen von jemand anderem geändert", konflikte[self.ed])
        self.assertFalse(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"])


class TestFunktionstestRichterWeb(_AppWebTestBasis):
    """Funktionstest 12/2026, Leistungsrichter am Tablet (berichte/Funktionstest-2026-12/richter-web.md):
    F1 Konflikttext bei fremder Sperre, F2 Abbruchgrund passend zur PO, B2 Punktefelder der Einzelseite, B3 Fehlerzeile mit Startnummer, B4 „Gespeichert: 0“, B5
    Teilbewertung im Dreikampf-Bogen. Nur erfundene Daten."""

    F, T, B = "Flächensuche", "Trümmerfeld", "Behältnisstrecke"
    ALT, NEU = "2026-12-12", "2027-01-09"

    def setUp(self):
        super().setUp()
        self._datum(self.NEU)
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", 1, self.F)

    def _datum(self, datum):
        db.set_veranstaltung(self.conn, verein="Testverein", datum=datum)

    def _teilnehmer(self, nachname, vorname, hund, nr, disziplin):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art="ED", stufe=1,
            disziplin=disziplin, startnummer=nr,
        ))

    def _dk(self, nr=7):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Probe", vorname="Paul", rufname_hund="Bello", art="DK", stufe=2, startnummer=nr,
        ))

    def _formular(self, pfad) -> dict:
        antwort = self.client.get(pfad)
        self.assertEqual(antwort.status_code, 200)
        leser = _FormularLeser()
        leser.feed(antwort.data.decode())
        return leser.daten

    def _bogen(self, tid, disziplin):
        return f"/bewertungsbogen/{tid}/{quote(disziplin)}"

    def _seite_nach(self, antwort) -> str:
        """Folgt einer Weiterleitung (oder nimmt die Seite selbst) und liefert den Text."""
        if antwort.status_code == 302:
            return self.client.get(antwort.headers["Location"]).data.decode()
        self.assertEqual(antwort.status_code, 200)
        return antwort.data.decode()

    # --- F2: Abbruchgrund passend zur PO des Termins ---------------------------------------------

    def test_f2_fehlverhalten_in_alter_po_auf_allen_wegen_abgelehnt(self):
        self._datum(self.ALT)
        self._anmelden()
        for pfad, feld in ((f"/teilnehmer/{self.ed}", "abbruch"), ("/ergebnisse", f"abbruch_{self.ed}"),
                           (self._bogen(self.ed, self.F), f"abbruch_{self.ed}")):
            with self.subTest(pfad=pfad):
                daten = self._formular(pfad)
                daten[feld] = "fehlverhalten"
                antwort = self.client.post(pfad, data=daten)
                self.assertEqual(antwort.status_code, 200)
                self.assertIn(f"Den Abbruchgrund „{db.abbruch_listentext('fehlverhalten')}“ gibt es erst nach der "
                              "neuen Prüfungsordnung", antwort.data.decode())
                self.assertFalse(db.get_ergebnis(self.conn, self.ed)["abbruch"])

    def test_f2_fehlverhalten_in_neuer_po_angenommen(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten[f"abbruch_{self.ed}"] = "fehlverhalten"
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, self.ed)), "fehlverhalten")

    def test_f2_gespeichertes_fehlverhalten_blockiert_nach_datumsverlegung_nichts(self):
        """Ein schon gespeichertes „Fehlverhalten“ bleibt nach dem Vorverlegen gültig: die Zeile steht
        unverändert im Formular, und eine andere Zeile derselben Tabelle wird gespeichert."""
        andere = self._teilnehmer("Beispiel", "Bert", "Luna", 2, self.T)
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="fehlverhalten")
        self._datum(self.ALT)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"suche_{self.T}_{andere}": "40", f"anzeige_{self.T}_{andere}": "30"})
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, andere)["suche_truemmerfeld"], 40)
        self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, self.ed)), "fehlverhalten")

    def test_f2_alte_gruende_und_dq_gruende_in_alter_po_weiter_moeglich(self):
        self._datum(self.ALT)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten[f"abbruch_{self.ed}"] = "krankheit"
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        daten = self._formular("/ergebnisse")
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": "fehlverhalten_hf"})
        self.assertEqual(self.client.post("/ergebnisse", data=daten).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["dq_grund"], "fehlverhalten_hf")

    # --- F1: Konflikttext bei fremder Sperre -----------------------------------------------------

    def test_f1_tabelle_und_bogen_nennen_den_neuen_status(self):
        dk = self._dk()
        for pfad in ("/ergebnisse", self._bogen(dk, self.B)):
            with self.subTest(pfad=pfad):
                db.setze_ergebnis_status(self.conn, dk, False, False)
                self._anmelden()
                daten = self._formular(pfad)
                # Ein anderer Richter disqualifiziert inzwischen (mit Grund).
                db.setze_ergebnis_status(self.conn, dk, True, False, dq_grund="fehlverhalten_hf")
                daten.update({f"suche_{self.B}_{dk}": "36", f"anzeige_{self.B}_{dk}": "30", "weiter": "bogen"})
                if pfad == "/ergebnisse":
                    daten.update({f"suche_{self.T}_{dk}": "50", f"anzeige_{self.T}_{dk}": "30"})
                seite = self.client.post(pfad, data=daten).data.decode()
                self.assertIn("Dieser Start wurde inzwischen von jemand anderem geändert "
                              f"(aktuell: disqualifiziert: {db.DQ_GRUENDE['fehlverhalten_hf'][0]}) - deine Punkte (",
                              seite)
                self.assertIn("Behältnisstrecke 36/30", seite)
                self.assertNotIn("Behältnisstrecke wurde inzwischen von jemand anderem geändert", seite)
                self.assertEqual(seite.count("Dieser Start wurde inzwischen"), 1)  # einmal je Zeile, nicht je Disziplin
                self.assertIsNone(db.get_ergebnis(self.conn, dk)["suche_behaeltnis"])

    def test_f1_echter_punktekonflikt_nennt_weiter_die_punkte(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 33, 33)  # anderer Richter
        daten.update({f"suche_{self.F}_{self.ed}": "40", f"anzeige_{self.F}_{self.ed}": "30"})
        seite = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertIn("Flächensuche wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: 33/33)", seite)

    # --- B3/B4: Meldungen der Tabelle -------------------------------------------------------------

    def test_b3_fehlerzeile_nennt_startnummer_und_name(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten.update({f"suche_{self.F}_{self.ed}": "40", f"anzeige_{self.F}_{self.ed}": "41"})
        seite = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertIn('<div role="alert">Start-Nr. 1, Muster, Anna: Anzeigeleistung', seite)

    def test_b4_kein_gespeichert_0(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 33, 33)  # anderer Richter: Konflikt
        daten.update({f"suche_{self.F}_{self.ed}": "40", f"anzeige_{self.F}_{self.ed}": "30"})
        seite = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertNotIn("Gespeichert: 0 Teilnehmer", seite)
        self.assertIn("Nichts gespeichert.", seite)
        # Nur eine nicht (mehr) vorhandene Zeile: keine Änderungen.
        daten = self._formular("/ergebnisse")
        daten["geladen_999999"] = ""
        seite = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertNotIn("Gespeichert: 0 Teilnehmer", seite)
        self.assertIn("Keine Änderungen zu speichern. 1 Zeile gehören nicht", seite)

    # --- B2: Punktefelder der Einzelseite --------------------------------------------------------

    def test_b2_sperre_folgt_dem_haekchen_ohne_readonly(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        for datum, mit_ohne_grund in ((self.NEU, False), (self.ALT, True)):
            self._datum(datum)
            seite = self.client.get(f"/teilnehmer/{self.ed}").data.decode()
            self.assertIn(f'form.einzelseite:has(input[name=dq_{self.ed}]:checked) input.punktefeld', seite)
            self.assertEqual('option[value=ohne_grund]:checked' in seite, mit_ohne_grund, datum)
            self.assertIn('class="punktefeld" id="suche_Flächensuche"', seite)
            self.assertNotRegex(seite, r"<input[^>]*\sreadonly")
            self.assertIn("Zum Ändern der Punkte das Häkchen bei „Disqualifiziert“ entfernen", seite)

    def test_b2_punkte_bei_bleibender_dq_werden_gespeichert(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        daten = self._formular(f"/teilnehmer/{self.ed}")
        daten.update({"suche_Flächensuche": "50", "anzeige_Flächensuche": "30"})
        antwort = self.client.post(f"/teilnehmer/{self.ed}", data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("aenderung=1", antwort.headers["Location"])
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (1, 50))
        # Danach Häkchen entfernen und speichern: die Punkte sind noch da.
        daten = self._formular(f"/teilnehmer/{self.ed}")
        del daten[f"dq_{self.ed}"]
        self.assertEqual(self.client.post(f"/teilnehmer/{self.ed}", data=daten).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]),
                         (0, 50, 30))

    def test_b2_hinweis_bei_statuskonflikt_behauptet_keine_sperre(self):
        self._anmelden()
        daten = self._formular(f"/teilnehmer/{self.ed}")
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")  # anderer Richter
        daten.update({"dq": "1", "suche_Flächensuche": "50", "anzeige_Flächensuche": "30"})
        seite = self.client.post(f"/teilnehmer/{self.ed}", data=daten).data.decode()
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", seite)
        # Gespeichert würden die Punkte sofort als Teilbewertung zählen.
        self.assertIn("wurden nicht gespeichert, weil im Formular „Disqualifiziert“ angehakt war", seite)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (0, None))

    def test_b2_ruecknahme_und_punkte_in_einem_schritt(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        self._anmelden()
        daten = self._formular(f"/teilnehmer/{self.ed}")
        del daten[f"dq_{self.ed}"]
        daten.update({"suche_Flächensuche": "50", "anzeige_Flächensuche": "30"})
        self.assertEqual(self.client.post(f"/teilnehmer/{self.ed}", data=daten).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (0, 50))

    def test_b2_alte_po_abbruch_ohne_grund_und_unveraenderte_punkte(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.setze_ergebnis_status(self.conn, self.ed, False, True)  # Abbruch ohne Grund (Altdatum)
        self._datum(self.ALT)
        self._anmelden()
        daten = self._formular(f"/teilnehmer/{self.ed}")
        # Unverändert speichern: kein Hinweis.
        self.assertEqual(self.client.post(f"/teilnehmer/{self.ed}", data=daten).status_code, 302)
        daten.update({"suche_Flächensuche": "45"})
        self.assertEqual(self.client.post(f"/teilnehmer/{self.ed}", data=daten).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["abbruch"], ergebnis["suche_flaechensuche"]), (1, 45))  # Marco 23.12.2026

    # --- B5: Teilbewertung im Dreikampf-Bogen ----------------------------------------------------

    def _dk_mit_abbruch(self, datum, abbruch_grund, nur_suche_truemmer=False):
        self._datum(datum)
        dk = self._dk()
        if nur_suche_truemmer:
            self.conn.execute("UPDATE ergebnisse SET suche_truemmerfeld = 50 WHERE teilnehmer_id = ?", (dk,))
            self.conn.commit()
        else:
            db.eintragen_ergebnis(self.conn, dk, self.T, 50, 30)
        db.eintragen_ergebnis(self.conn, dk, self.F, 40, 30)
        db.setze_ergebnis_status(self.conn, dk, False, True, abbruch_grund=abbruch_grund)
        return dk

    def _teilbewertung_seite(self, dk):
        self._anmelden()
        return self.client.get(self._bogen(dk, self.B)).data.decode()

    def _auswertung_punkte(self, dk):
        fertig, _ = db.berechne_auswertung(self.conn)
        return next(e for e in fertig if e.id == str(dk)).wertnote.punkte

    def test_b5_teilbewertung_beide_pos(self):
        for datum, grund in ((self.NEU, "fehlverhalten"), (self.ALT, "krankheit"), (self.NEU, None)):
            with self.subTest(datum=datum, grund=grund):
                self.tearDown()
                self.setUp()
                dk = self._dk_mit_abbruch(datum, grund)
                seite = self._teilbewertung_seite(dk)
                self.assertEqual(self._auswertung_punkte(dk), 150)
                self.assertIn("Teilbewertung Dreikampf: <strong>150 Punkte</strong>", seite)
                self.assertIn("(Trümmerfeld 80, Flächensuche 70, Behältnisstrecke –)", seite)

    def test_b5_teilpunkte_je_disziplin_wie_pdf(self):
        for datum, truemmer in ((self.NEU, "50"), (self.ALT, "–")):
            with self.subTest(datum=datum):
                self.tearDown()
                self.setUp()
                dk = self._dk_mit_abbruch(datum, "ungehorsam", nur_suche_truemmer=True)
                seite = self._teilbewertung_seite(dk)
                self.assertEqual(self._auswertung_punkte(dk), 120)
                self.assertIn("Teilbewertung Dreikampf: <strong>120 Punkte</strong>", seite)
                self.assertIn(f"(Trümmerfeld {truemmer}, Flächensuche 70, Behältnisstrecke –)", seite)

    def test_b5_keine_teilbewertung_ohne_grund_alt_bei_dq_und_bei_ed(self):
        dk = self._dk_mit_abbruch(self.ALT, None)  # alte PO, Abbruch ohne Grund: keine Teilbewertung
        self.assertNotIn("Teilbewertung Dreikampf", self._teilbewertung_seite(dk))
        db.setze_ergebnis_status(self.conn, dk, True, False)
        self.assertNotIn("Teilbewertung Dreikampf", self._teilbewertung_seite(dk))
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
        self.assertNotIn("Teilbewertung Dreikampf", self.client.get(self._bogen(self.ed, self.F)).data.decode())


class TestCsrfSchutz(_AppWebTestBasis):
    """Prüft den CSRF-Mechanismus selbst (QS-Review 19./20.09., siehe
    app_web_basis._csrf_pruefen/_csrf_token) - bewusst mit dem UNVERÄNDERTEN Flask-Test-Client
    (FlaskClient statt des _CsrfTestClient von oben, der diesen Schutz für TestAppWeb
    automatisch umgeht), damit hier tatsächlich geprüft wird, was ein echter Browser
    ohne (oder mit einem falschen) Token erlebt. Erbt von _AppWebTestBasis (nicht von
    TestAppWeb!) nur wegen des gemeinsamen setUp/tearDown (Testdatenbank, gemockte
    PostgreSQL-Klebefunktionen) - führt dadurch keinen der fachlichen Tests aus
    TestAppWeb ein zweites Mal aus."""

    def setUp(self):
        super().setUp()
        app_web.app.test_client_class = FlaskClient
        self.client = app_web.app.test_client()

    def test_post_ohne_csrf_token_wird_mit_403_abgelehnt(self):
        antwort = self.client.post(
            "/",
            data={
                "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT,
                "passwort_wiederholung": _ADMIN_PASSWORT,
            },
        )
        self.assertEqual(antwort.status_code, 403)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_post_mit_falschem_csrf_token_wird_mit_403_abgelehnt(self):
        self.client.get("/")  # legt ein echtes Token in der Session an
        antwort = self.client.post(
            "/",
            data={
                "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT,
                "passwort_wiederholung": _ADMIN_PASSWORT, "csrf_token": "ein-falsches-token",
            },
        )
        self.assertEqual(antwort.status_code, 403)
        self.assertFalse(db.gibt_es_admin(self.conn))

    def test_csrf_token_mit_sonderzeichen_ergibt_403_statt_500(self):
        # Codeprüfung 22.09.: compare_digest auf str mit Nicht-ASCII warf TypeError (500).
        self.client.get("/")
        antwort = self.client.post("/", data={"benutzername": "x", "csrf_token": "Tökén"})
        self.assertEqual(antwort.status_code, 403)

    def test_post_mit_dem_echten_token_aus_der_seite_funktioniert(self):
        """Entspricht dem normalen Ablauf eines echten Browsers: erst die Seite mit dem
        Formular laden (das versteckte csrf_token-Feld kommt von dort), dann genau
        dieses Token beim Abschicken mitschicken."""
        import re
        seite = self.client.get("/")
        treffer = re.search(r'name="csrf_token" value="([^"]+)"', seite.data.decode())
        self.assertIsNotNone(treffer)
        antwort = self.client.post(
            "/",
            data={
                "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT,
                "passwort_wiederholung": _ADMIN_PASSWORT, "csrf_token": treffer.group(1),
                "einrichtungs_code": _EINRICHTUNGS_CODE,
            },
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        self.assertTrue(db.gibt_es_admin(self.conn))

    def test_unzulaessige_zeichen_ergeben_400_statt_500(self):
        """QS-Prüfung 02.01.2027: NUL-Zeichen kann PostgreSQL nicht speichern, die Anfrage endete in „Fehler im Programm“."""
        self.client.get("/")
        with self.client.session_transaction() as sitzung:
            token = sitzung["csrf_token"]
        for felder in ({"benutzername": "a\x00b"}, {"na\x00me": "x"}):
            with self.subTest(felder=felder):
                self.assertEqual(self.client.post("/", data={**felder, "csrf_token": token}).status_code, 400)
        for adresse in ("/?q=a%00b", "/?a%00=1", "/tei%00l"):
            with self.subTest(adresse=adresse):
                antwort = self.client.get(adresse)
                self.assertEqual(antwort.status_code, 400)
                self.assertIn("Das hat nicht geklappt", antwort.get_data(as_text=True))
        for text, unzulaessig in (("a\ud800", True), ("\udfff", True), ("Zoë 🐕", False), ("", False)):
            self.assertEqual(app_web_basis._unzulaessige_zeichen(text), unzulaessig)
        for koerper in ({"benutzername": "a\x00", "passwort": "x"}, {"benutzername": "a", "passwort": "\ud800"}):
            with self.subTest(koerper=koerper):
                self.assertEqual(self.client.post("/api/login", json=koerper).status_code, 400)

    def test_get_anfragen_brauchen_kein_csrf_token(self):
        # GET verändert nichts - hier wäre eine CSRF-Prüfung wirkungslos gegen den
        # eigentlichen Angriff (unerwünschte SCHREIBENDE Aktionen) und würde nur ganz
        # normales Navigieren/Verlinken behindern.
        self.assertEqual(self.client.get("/").status_code, 200)


class TestKennungDesHochladens(_AppWebTestBasis):
    def test_steht_auf_keiner_seite(self):
        """Sie ist nur für die Schnittstelle des Desktop-Programms da, die Administratoren vorbehalten ist."""
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein", datum="2026-09-19", upload_kennung="0a" * 32),
                        _termin_info("termin_9", verein="Zweitverein", datum="2026-09-20", upload_kennung="0a" * 32)]
        self._anmelden()
        for seite in ("/termin-waehlen", "/admin/termine"):
            antwort = self.client.get(seite)
            self.assertEqual(antwort.status_code, 200, seite)
            self.assertIn("Testverein", antwort.get_data(as_text=True))
            self.assertNotIn("0a" * 32, antwort.get_data(as_text=True))


class TestApiDesktop(_AppWebTestBasis):
    """API für den Desktop (/api/, siehe app_web, Abschnitt "API für den Desktop"):
    Token-Anmeldung, Ratenbegrenzung, Termine veröffentlichen/auflisten, Ergebnisse holen.
    Läuft mit dem UNVERÄNDERTEN Flask-Test-Client (kein automatisches CSRF-Token) - die
    API darf gerade keines brauchen."""

    _API_ADMIN = "apiadmin"
    _API_PASSWORT = "api_passwort_123"

    def setUp(self):
        super().setUp()
        app_web.app.test_client_class = FlaskClient
        self.client = app_web.app.test_client()
        app_web_api._login_fehlversuche.clear()
        db.admin_einrichten(self.conn, self._API_ADMIN, self._API_PASSWORT)
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")

    def tearDown(self):
        app_web_api._login_fehlversuche.clear()
        super().tearDown()

    def _login(self, benutzername=None, passwort=None, client=None):
        return (client or self.client).post(
            "/api/login",
            json={
                "benutzername": benutzername or self._API_ADMIN,
                "passwort": passwort or self._API_PASSWORT,
            },
        )

    def _kopf(self, token=None):
        if token is None:
            token = self._login().get_json()["token"]
        return {"Authorization": f"Bearer {token}"}

    # --- Anmeldung --------------------------------------------------------------

    def test_login_liefert_token_und_gueltigkeit(self):
        antwort = self._login()
        self.assertEqual(antwort.status_code, 200)
        daten = antwort.get_json()
        self.assertIsInstance(daten["token"], str)
        self.assertEqual(daten["gueltig_sekunden"], 8 * 60 * 60)
        self.assertEqual(antwort.headers["Cache-Control"], "no-store")
        # Das Token öffnet die geschützten Routen.
        self.assertEqual(self.client.get("/api/termine", headers=self._kopf(daten["token"])).status_code, 200)

    def test_login_ohne_csrf_token_und_ohne_cookie_moeglich(self):
        antwort = self._login()
        self.assertEqual(antwort.status_code, 200)
        self.assertNotIn("Set-Cookie", antwort.headers)

    def test_login_mit_falschem_passwort_ergibt_401(self):
        antwort = self._login(passwort="falsch")
        self.assertEqual(antwort.status_code, 401)
        self.assertIn("fehler", antwort.get_json())

    def test_login_mit_unbekanntem_konto_ergibt_401(self):
        self.assertEqual(self._login(benutzername="gibtsnicht").status_code, 401)

    def test_login_eines_nicht_admins_ergibt_403(self):
        antwort = self._login(benutzername="helfer", passwort="helferpasswort")
        self.assertEqual(antwort.status_code, 403)
        self.assertIn("fehler", antwort.get_json())

    def test_login_ohne_json_ergibt_400(self):
        self.assertEqual(self.client.post("/api/login", data={"benutzername": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/api/login", json=["x"]).status_code, 400)
        self.assertEqual(self.client.post("/api/login", json={"benutzername": "x"}).status_code, 400)
        self.assertEqual(self.client.post("/api/login", json={"benutzername": 1, "passwort": 2}).status_code, 400)

    def test_ratenbegrenzung_sperrt_die_client_ip(self):
        for _ in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE):
            self.assertEqual(self._login(passwort="falsch").status_code, 401)
        gesperrt = self._login(passwort="falsch")
        self.assertEqual(gesperrt.status_code, 429)
        self.assertGreater(int(gesperrt.headers["Retry-After"]), 0)
        self.assertIn("fehler", gesperrt.get_json())
        # Auch das richtige Passwort kommt während der Sperre nicht durch.
        self.assertEqual(self._login().status_code, 429)

    def test_ratenbegrenzung_zaehlt_nicht_je_benutzername(self):
        # Fehlversuche einer fremden IP mit dem Admin-Namen sperren den Admin nicht aus.
        fremd = app_web.app.test_client()
        for _ in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE + 2):
            antwort = fremd.post(
                "/api/login",
                json={"benutzername": self._API_ADMIN, "passwort": "falsch"},
                environ_overrides={"REMOTE_ADDR": "203.0.113.9"},
            )
        self.assertEqual(antwort.status_code, 429)
        self.assertEqual(self._login().status_code, 200)

    def test_ratenbegrenzung_je_client_ip_mit_wechselnden_namen(self):
        for nummer in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE):
            self.assertEqual(self._login(benutzername=f"unbekannt{nummer}", passwort="x").status_code, 401)
        # Ein weiterer Benutzername von derselben IP ist ebenfalls gesperrt.
        self.assertEqual(self._login().status_code, 429)

    def test_ratenbegrenzung_laeuft_nach_dem_zeitfenster_ab(self):
        jetzt = [1000.0]
        with patch_web("_api_zeit", lambda: jetzt[0]):
            for _ in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE):
                self._login(passwort="falsch")
            self.assertEqual(self._login().status_code, 429)
            jetzt[0] += app_web_api._LOGIN_FENSTER_SEKUNDEN + 1
            self.assertEqual(self._login().status_code, 200)

    def test_erfolgreicher_login_setzt_den_benutzerzaehler_zurueck(self):
        for _ in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE - 1):
            self._login(passwort="falsch")
        self.assertEqual(self._login().status_code, 200)
        self.assertEqual(self._login(passwort="falsch").status_code, 401)

    def test_web_login_bleibt_ohne_ratenbegrenzung(self):
        # Bewusst akzeptiert (CLAUDE.md) - die Begrenzung gilt nur für /api/login.
        for _ in range(app_web_api._LOGIN_MAX_FEHLVERSUCHE + 3):
            antwort = self.client.post("/", data={"benutzername": "x", "passwort": "y"})
            self.assertNotEqual(antwort.status_code, 429)

    # --- Token-Prüfung ----------------------------------------------------------

    def test_ohne_token_ergibt_401(self):
        antwort = self.client.get("/api/termine")
        self.assertEqual(antwort.status_code, 401)
        self.assertEqual(antwort.headers["WWW-Authenticate"], "Bearer")
        self.assertIn("fehler", antwort.get_json())

    def test_ungueltiges_token_ergibt_401(self):
        for kopf in ("Bearer abc", "Bearer ", "Basic abc", "abc", "Bearer " + "x" * 200):
            antwort = self.client.get("/api/termine", headers={"Authorization": kopf})
            self.assertEqual(antwort.status_code, 401, kopf)

    def test_token_mit_anderem_salz_ergibt_401(self):
        from itsdangerous import URLSafeTimedSerializer
        konto = db.benutzer_stand(self.conn, self._API_ADMIN)
        fremd = URLSafeTimedSerializer(app_web.app.secret_key, salt="anderes-salz").dumps(
            {"b": konto["benutzername"], "k": konto["kennung"]}
        )
        self.assertEqual(self.client.get("/api/termine", headers=self._kopf(fremd)).status_code, 401)

    def test_version_ohne_anmeldung_und_ohne_datenbank(self):
        self.conn.execute("DELETE FROM web_benutzer")  # auch vor der Ersteinrichtung
        self.conn.commit()
        with patch_web("_postgres_verbindung", side_effect=AssertionError("ohne Datenbank")):
            antwort = self.client.get("/api/version")
        self.assertEqual((antwort.status_code, antwort.get_json()), (200, {"version": VERSION}))
        self.assertNotIn("Set-Cookie", antwort.headers)

    def test_neues_passwort_beendet_sitzung_und_token(self):
        db.benutzer_anlegen(self.conn, "zweiter", "zweiterpasswort", ist_admin=True)
        kopf, anderer = self._kopf(), self._kopf(self._login("zweiter", "zweiterpasswort").get_json()["token"])
        konto = db.benutzer_stand(self.conn, self._API_ADMIN)
        with self.client.session_transaction() as sitzung:
            sitzung.update(benutzername=konto["benutzername"], ist_admin=True, konto_kennung=konto["kennung"])
        self.assertEqual(self.client.get("/admin/benutzer").status_code, 200)
        self.assertTrue(db.admin_passwort_setzen(self.conn, self._API_ADMIN, "ganz-neues-passwort"))
        self.assertEqual(self.client.get("/admin/benutzer").status_code, 302)
        self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 401)
        self.assertEqual(self.client.get("/api/termine", headers=anderer).status_code, 200)
        self.assertEqual(self._login().status_code, 401)
        self.assertEqual(self._login(passwort="ganz-neues-passwort").status_code, 200)

    def test_abgelaufenes_token_ergibt_401(self):
        kopf = self._kopf()
        with patch_web("_API_TOKEN_GUELTIGKEIT_SEKUNDEN", -1):
            self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 401)

    def test_token_eines_geloeschten_kontos_ergibt_401(self):
        db.benutzer_anlegen(self.conn, "zweiter", "zweiterpasswort", ist_admin=True)
        kopf = self._kopf(self._login("zweiter", "zweiterpasswort").get_json()["token"])
        self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 200)
        db.benutzer_loeschen(self.conn, "zweiter")
        self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 401)

    def test_token_eines_neu_angelegten_kontos_gleichen_namens_ergibt_401(self):
        db.benutzer_anlegen(self.conn, "zweiter", "zweiterpasswort", ist_admin=True)
        kopf = self._kopf(self._login("zweiter", "zweiterpasswort").get_json()["token"])
        db.benutzer_loeschen(self.conn, "zweiter")
        db.benutzer_anlegen(self.conn, "zweiter", "zweiterpasswort", ist_admin=True)
        self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 401)

    def test_token_eines_herabgestuften_admins_ergibt_403(self):
        db.benutzer_anlegen(self.conn, "zweiter", "zweiterpasswort", ist_admin=True)
        kopf = self._kopf(self._login("zweiter", "zweiterpasswort").get_json()["token"])
        self.conn.execute("UPDATE web_benutzer SET ist_admin = 0 WHERE benutzername = ?", ("zweiter",))
        self.conn.commit()
        self.assertEqual(self.client.get("/api/termine", headers=kopf).status_code, 403)

    def test_cookie_sitzung_allein_zaehlt_auf_api_nie(self):
        # Browser-Anmeldung als Administrator (Cookie), danach /api/ OHNE Bearer-Token.
        seite = self.client.get("/")
        treffer = re.search(r'name="csrf_token" value="([^"]+)"', seite.data.decode())
        anmeldung = self.client.post(
            "/", data={
                "benutzername": self._API_ADMIN, "passwort": self._API_PASSWORT, "csrf_token": treffer.group(1),
            },
        )
        self.assertEqual(anmeldung.status_code, 302)
        self.assertEqual(self.client.get("/admin/termine").status_code, 200)  # Cookie gilt im Web
        self.assertEqual(self.client.get("/api/termine").status_code, 401)
        self.assertEqual(self.client.get(f"/api/termine/{_TEST_SCHEMA}/ergebnisse").status_code, 401)
        # POST: die CSRF-Ausnahme darf keinen Zugriff öffnen - 401, nicht 403 oder 201.
        antwort = self.client.post(
            "/api/termine", data={"sqlite_datei": (io.BytesIO(b""), "t.sqlite")},
            content_type="multipart/form-data",
        )
        self.assertEqual(antwort.status_code, 401)
        self.assertEqual(self.export_aufrufe, [])

    def test_unbekannte_api_pfade_und_methoden_liefern_json_fehler(self):
        self.assertEqual(self.client.get("/api/gibtsnicht").get_json()["fehler"], "Nicht gefunden.")
        antwort = self.client.delete("/api/termine", headers=self._kopf())
        self.assertEqual(antwort.status_code, 405)
        self.assertIn("fehler", antwort.get_json())

    # --- Termine ------------------------------------------------------------------

    def test_termine_liste(self):
        self.termine = [
            _termin_info("termin_1", verein="Verein A", ort="Ort A", datum="2026-09-19", anzahl_teilnehmer=4,
                         upload_kennung="ab" * 32),
            _termin_info("termin_2"),
        ]
        antwort = self.client.get("/api/termine", headers=self._kopf())
        self.assertEqual(antwort.status_code, 200)
        kennungen = [db.termin_kennung(t) for t in self.termine]
        self.assertEqual(len(set(kennungen)), 2)
        self.assertEqual(antwort.get_json(), {"termine": [
            {"schema_name": "termin_1", "verein": "Verein A", "ort": "Ort A", "datum": "2026-09-19",
             "anzahl_teilnehmer": 4, "lesbar": True, "kennung": kennungen[0],
             "veroeffentlicht": "2026-09-19T00:00:00+00:00", "upload_kennung": "ab" * 32},
            {"schema_name": "termin_2", "verein": None, "ort": None, "datum": None, "anzahl_teilnehmer": 0, "lesbar": True,
             "kennung": kennungen[1], "veroeffentlicht": "2026-09-19T00:00:00+00:00", "upload_kennung": None},
        ]})
        self.termine = [_termin_info("termin_3", lesbar=False)]
        eintrag, = self.client.get("/api/termine", headers=self._kopf()).get_json()["termine"]
        self.assertEqual((eintrag["schema_name"], eintrag["lesbar"]), ("termin_3", False))

    def test_ergebnisse_eines_nicht_lesbaren_termins(self):
        self.termine = [_termin_info("termin_3", lesbar=False), _termin_info("termin_4")]
        antwort = self.client.get("/api/termine/termin_3/ergebnisse", headers=self._kopf())
        self.assertEqual(antwort.status_code, 409)
        self.assertIn("nicht lesbar", antwort.get_json()["fehler"])
        with patch.object(db, "oeffne_termin_postgres", side_effect=RuntimeError("geheim")), \
                self.assertLogs(app_web.app.logger, "ERROR"):
            antwort = self.client.get("/api/termine/termin_4/ergebnisse", headers=self._kopf())
        self.assertEqual((antwort.status_code, antwort.get_json()),
                         (500, {"fehler": "Dieser Termin ließ sich auf dem Server nicht öffnen."}))

    def test_nicht_admin_token_gibt_es_nicht(self):
        # Ein Helfer bekommt gar kein Token (403 beim Login) - siehe oben; hier zusätzlich:
        # ein von Hand gebautes Helfer-Token wird mit 403 abgewiesen.
        from itsdangerous import URLSafeTimedSerializer
        konto = db.benutzer_stand(self.conn, "helfer")
        token = URLSafeTimedSerializer(app_web.app.secret_key, salt=app_web_api._API_TOKEN_SALZ).dumps(
            {"b": konto["benutzername"], "k": konto["kennung"]}
        )
        self.assertEqual(self.client.get("/api/termine", headers=self._kopf(token)).status_code, 403)

    def _veroeffentlichen(self, datei, **zusatz):
        return self.client.post(
            "/api/termine", headers=self._kopf(), data={"sqlite_datei": datei},
            content_type="multipart/form-data", **zusatz,
        )

    def test_veroeffentlichen_ok(self):
        self.termine = []
        antwort = self._veroeffentlichen(TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"))
        self.assertEqual(antwort.status_code, 201)
        daten = antwort.get_json()
        self.assertRegex(daten["termin"].pop("kennung"), "^[0-9a-f]{64}$")
        self.assertTrue(daten["termin"].pop("veroeffentlicht"))
        self.assertEqual(daten["termin"], {
            "schema_name": _TEST_SCHEMA, "verein": "Testverein", "ort": None, "datum": None,
            "anzahl_teilnehmer": 3, "lesbar": True, "upload_kennung": None,  # ältere Desktop-Version: schickt keine mit
        })
        self.assertIsNone(daten["dublette_hinweis"])
        self.assertEqual(len(self.export_aufrufe), 1)

    def test_veroeffentlichen_mit_kennung_des_hochladens(self):
        def hochladen(kennung):
            return self.client.post("/api/termine", headers=self._kopf(), content_type="multipart/form-data", data={
                "sqlite_datei": TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"),
                "upload_kennung": kennung})

        self.assertEqual(hochladen("0a" * 32).get_json()["termin"]["upload_kennung"], "0a" * 32)
        self.export_aufrufe.clear()
        for ungueltig in ("", "0a" * 31, "0A" * 32, "0a" * 32 + "\n", "x" * 64):
            antwort = hochladen(ungueltig)
            self.assertEqual((antwort.status_code, antwort.get_json()), (400, {"fehler": "Die Angabe upload_kennung ist ungültig."}))
        self.assertEqual(self.export_aufrufe, [])

    def test_veroeffentlichen_nennt_unzulaessige_angaben(self):
        """QS-Prüfung 02.01.2027: ein überlanger Altwert ergab 500 ohne Hinweis, welcher Teilnehmer gemeint ist."""
        text = "Bitte ändern:\n– Nr. 4 Albers, Ina: Telefon ist zu lang"
        with patch_db("exportiere_termin_nach_postgres", MagicMock(side_effect=db.AngabenUnzulaessig(text))):
            antwort = self._veroeffentlichen(TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"))
        self.assertEqual((antwort.status_code, antwort.get_json()), (400, {"fehler": text}))

    def test_veroeffentlichen_meldet_dublette_ohne_zu_blockieren(self):
        self.termine = [_termin_info("termin_9", verein="Testverein", datum="2026-09-19")]
        antwort = self._veroeffentlichen(TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"))
        self.assertEqual(antwort.status_code, 201)
        self.assertIn("ein weiterer Termin im Web", antwort.get_json()["dublette_hinweis"])
        self.assertNotIn("löschen", antwort.get_json()["dublette_hinweis"])
        self.assertEqual(len(self.export_aufrufe), 1)

    def test_veroeffentlichen_loescht_die_temp_datei(self):
        temp_dateien = []
        original = app_web_regeln._hochgeladene_termin_datei_speichern

        def merken(datei):
            pfad = original(datei)
            temp_dateien.append(pfad)
            return pfad

        with patch_web("_hochgeladene_termin_datei_speichern", merken):
            self._veroeffentlichen(TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"))
            self._veroeffentlichen(TestAppWeb._kaputte_sqlite_datei())
        self.assertEqual(len(temp_dateien), 2)
        for pfad in temp_dateien:
            self.assertFalse(os.path.exists(pfad), pfad)

    def test_veroeffentlichen_mit_falscher_endung_ergibt_400(self):
        antwort = self._veroeffentlichen((io.BytesIO(b""), "termin.txt"))
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("keine .sqlite-Termin-Datei", antwort.get_json()["fehler"])
        self.assertEqual(self.export_aufrufe, [])

    def test_veroeffentlichen_ohne_datei_ergibt_400(self):
        antwort = self.client.post(
            "/api/termine", headers=self._kopf(), data={}, content_type="multipart/form-data",
        )
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("fehler", antwort.get_json())
        self.assertEqual(self.export_aufrufe, [])

    def test_veroeffentlichen_mit_kaputter_datei_ergibt_400(self):
        antwort = self._veroeffentlichen(TestAppWeb._kaputte_sqlite_datei())
        self.assertEqual(antwort.status_code, 400)
        self.assertIn("keine gültige SHS-Termin-Datei", antwort.get_json()["fehler"])

    def test_veroeffentlichen_zu_gross_ergibt_413(self):
        with patch_web("_API_MAX_UPLOAD_BYTES", 2000):
            antwort = self._veroeffentlichen((io.BytesIO(b"\0" * 5000), "gross.sqlite"))
        self.assertEqual(antwort.status_code, 413)
        self.assertIn("zu groß", antwort.get_json()["fehler"])
        self.assertEqual(self.export_aufrufe, [])

    def test_veroeffentlichen_limit_gilt_nur_fuer_diese_route(self):
        self.assertIsNone(app_web.app.config.get("MAX_CONTENT_LENGTH"))

    def test_veroeffentlichen_serverfehler_ergibt_500_json_und_loescht_temp(self):
        def kaputt(*_a):
            raise RuntimeError("interner Fehler mit Details")

        with patch_db("exportiere_termin_nach_postgres", kaputt), self.assertLogs(app_web.app.logger, "ERROR"):
            antwort = self._veroeffentlichen(TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2026-09-19"))
        self.assertEqual(antwort.status_code, 500)
        self.assertNotIn("Details", antwort.get_json()["fehler"])

    # --- Ergebnisse -----------------------------------------------------------------

    def test_ergebnisse_liefert_teilnehmer_mit_ergebnis(self):
        self.termine = [_termin_info("termin_7")]
        mit_id = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Beispiel", vorname="Anna", rufname_hund="Rex", art="ED", stufe=2,
            disziplin="Trümmerfeld", startnummer=5,
        ))
        db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Muster", vorname="Max", rufname_hund="Bello", art="DK", stufe=1,
        ))
        db.eintragen_ergebnis(self.conn, mit_id, "Trümmerfeld", 50, 30)
        antwort = self.client.get("/api/termine/termin_7/ergebnisse", headers=self._kopf())
        self.assertEqual(antwort.status_code, 200)
        teilnehmer = {t["nachname"]: t for t in antwort.get_json()["teilnehmer"]}
        self.assertEqual(set(teilnehmer), {"Beispiel", "Muster"})
        anna = teilnehmer["Beispiel"]
        for schluessel, erwartet in (
            ("startnummer", 5), ("vorname", "Anna"), ("rufname_hund", "Rex"), ("art", "ED"),
            ("stufe", 2), ("disziplin", "Trümmerfeld"),
        ):
            self.assertEqual(anna[schluessel], erwartet, schluessel)
        self.assertEqual(set(anna), {
            "startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin", "ergebnis",
        })
        self.assertEqual(anna["ergebnis"]["suche_truemmerfeld"], 50)
        self.assertEqual(anna["ergebnis"]["anzeige_truemmerfeld"], 30)
        self.assertIsNone(anna["ergebnis"]["suche_flaechensuche"])
        self.assertEqual(
            set(anna["ergebnis"]),
            {"teilnehmer_id", "suche_truemmerfeld", "anzeige_truemmerfeld", "suche_flaechensuche",
             "anzeige_flaechensuche", "suche_behaeltnis", "anzeige_behaeltnis", "disqualifiziert",
             "abbruch", "abbruch_grund", "abbruch_grund_neu", "dq_grund", "stechen_sieger",
             "notiz_truemmerfeld", "notiz_flaechensuche", "notiz_behaeltnis",
             "position_truemmerfeld", "position_flaechensuche", "position_behaeltnis", "kammer_behaeltnis"},
        )
        self.assertIsNone(teilnehmer["Muster"]["startnummer"])
        # Keine Kontaktdaten o. Ä. in der Antwort.
        self.assertNotIn("email", anna)

    def test_pruefwert_steht_fuer_alles_was_geholt_wird(self):
        """Jede Änderung, die der Import übernehmen würde, ändert den Prüfwert; ohne Änderung bleibt er gleich."""
        self.termine = [_termin_info("termin_7")]
        tid = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Beispiel", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1))
        kopf = self._kopf()

        def stand():
            return self.client.get("/api/termine/termin_7/ergebnisse", headers=kopf).get_json()["pruefwert"]

        # Dieselbe Kennung wie in der Terminliste: Darunter merkt sich die Termin-Datei, was sie gesehen hat.
        self.assertEqual(self.client.get("/api/termine/termin_7/ergebnisse", headers=kopf).get_json()["kennung"],
                         self.client.get("/api/termine", headers=kopf).get_json()["termine"][0]["kennung"])
        werte = [stand()]
        self.assertEqual(stand(), werte[0])
        spalten = [s for s in db.get_ergebnis(self.conn, tid) if s != "teilnehmer_id"]
        for spalte in spalten:
            wert = {"abbruch_grund": "krankheit", "abbruch_grund_neu": "fehlverhalten", "dq_grund": "sozialvertraeglichkeit"}.get(
                spalte, "x" if spalte.startswith("notiz") else 1)
            self.conn.execute(f"UPDATE ergebnisse SET {spalte} = ? WHERE teilnehmer_id = ?", (wert, tid))
            self.conn.commit()
            werte.append(stand())
            self.conn.execute(f"UPDATE ergebnisse SET {spalte} = ? WHERE teilnehmer_id = ?",
                              (0 if spalte in ("disqualifiziert", "abbruch", "stechen_sieger") else None, tid))
            self.conn.commit()
        self.assertEqual(len(set(werte)), len(spalten) + 1)
        self.assertEqual(stand(), werte[0])

    def test_loeschen_nur_mit_pruefwert_und_nur_als_administrator(self):
        self.termine = [_termin_info("termin_7"), _termin_info("termin_8", lesbar=False)]
        pfad, kopf = "/api/termine/termin_7/loeschen", self._kopf()
        self.assertEqual(self.client.post(pfad, json={"pruefwert": "x"}).status_code, 401)
        self.client.post("/", data={"benutzername": self._API_ADMIN, "passwort": self._API_PASSWORT})
        self.assertEqual(self.client.post(pfad, json={"pruefwert": "x"}).status_code, 401)  # Cookie zählt hier nie
        konto = db.benutzer_stand(self.conn, "helfer")
        helfer = self._kopf(app_web_api._api_token_erzeugen(konto))
        self.assertEqual(self.client.post(pfad, json={"pruefwert": "x"}, headers=helfer).status_code, 403)
        for koerper in ({}, {"pruefwert": None}, {"pruefwert": ""}, {"pruefwert": 1}, []):
            self.assertEqual(self.client.post(pfad, json=koerper, headers=kopf).status_code, 400, koerper)
        for schema in ("termin_9", "public", "termin_7; DROP SCHEMA public"):
            self.assertEqual(self.client.post(f"/api/termine/{schema}/loeschen", json={"pruefwert": "x"},
                                              headers=kopf).status_code, 404, schema)
        self.assertEqual(self.client.post("/api/termine/termin_8/loeschen", json={"pruefwert": "x"}, headers=kopf).status_code, 409)
        self.assertEqual(self.client.get(pfad, headers=kopf).status_code, 405)
        for ausgang, status in (("geloescht", 200), ("weg", 404), ("geaendert", 409), ("belegt", 503)):
            with patch.object(db, "loesche_termin_wenn_unveraendert", return_value=ausgang):
                self.assertEqual(self.client.post(pfad, json={"pruefwert": "x"}, headers=kopf).status_code, status)
        with patch.object(db, "loesche_termin_wenn_unveraendert", side_effect=RuntimeError("geheim")), \
                self.assertLogs(app_web.app.logger, "ERROR"):
            antwort = self.client.post(pfad, json={"pruefwert": "x"}, headers=kopf)
        self.assertEqual(antwort.status_code, 500)
        self.assertNotIn("geheim", antwort.get_json()["fehler"])

    def test_ergebnisse_fuer_unbekanntes_schema_ergibt_404(self):
        self.termine = [_termin_info("termin_7")]
        kopf = self._kopf()
        for schema in ("termin_8", "gibtsnicht", "termin_7; DROP SCHEMA public", "public"):
            antwort = self.client.get(f"/api/termine/{schema}/ergebnisse", headers=kopf)
            self.assertEqual(antwort.status_code, 404, schema)
            self.assertIn("fehler", antwort.get_json())

    def test_secure_cookie_standard_ist_an(self):
        self.assertTrue(app_web_basis._umgebung_ein("SHS_GIBT_ES_NICHT", True))
        with patch.dict(os.environ, {"SHS_WEB_COOKIE_SECURE": "0"}):
            self.assertFalse(app_web_basis._umgebung_ein("SHS_WEB_COOKIE_SECURE", True))
        with patch.dict(os.environ, {"SHS_WEB_COOKIE_SECURE": "1"}):
            self.assertTrue(app_web_basis._umgebung_ein("SHS_WEB_COOKIE_SECURE", True))
        self.assertTrue(app_web.app.config["SESSION_COOKIE_SECURE"])


try:
    import psycopg2
except ImportError:
    psycopg2 = None

_POSTGRES_TEST_DSN =os.environ.get("SHS_TEST_POSTGRES_DSN")


class TestAppWebPostgres(unittest.TestCase):
    """Wenige HTTP-Abläufe end-zu-Ende gegen einen ECHTEN PostgreSQL-Server (Codex-
    Architekturprüfung 27.09.2026): anders als TestAppWeb oben ohne jeden db.*-Patch -
    Login, Terminwahl, Ergebniserfassung und Rückimport laufen also genau wie im
    Container über db.verbinde_postgres_server()/search_path je Termin-Schema. Dasselbe
    Skip-Verhalten wie die PostgreSQL-Tests in test_db.py (lokal ohne
    SHS_TEST_POSTGRES_DSN/psycopg2 übersprungen, läuft in der CI)."""

    _anmelden = _AppWebTestBasis._anmelden

    def setUp(self):
        if not _POSTGRES_TEST_DSN:
            self.skipTest(
                "SHS_TEST_POSTGRES_DSN nicht gesetzt - PostgreSQL-Tests übersprungen "
                "(z. B. lokal ohne laufenden Postgres-Server; läuft in der CI)"
            )
        if psycopg2 is None:
            self.skipTest("psycopg2 nicht installiert - PostgreSQL-Tests übersprungen")
        # Aufräumen über addCleanup statt tearDown: läuft auch dann, wenn setUp nach dem
        # Verbindungsaufbau scheitert (tearDown würde unittest in dem Fall überspringen).
        # Reihenfolge rückwärts: Config zurück, Datenbank leeren, Dateien löschen,
        # Verbindung schließen.
        self.pg = db.verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self.addCleanup(self.pg.close)
        self._temp_dateien = []
        self.addCleanup(self._temp_dateien_loeschen)
        self._postgres_leeren()
        self.addCleanup(self._postgres_leeren)

        alte_config = {
            k: app_web.app.config.get(k) for k in ("SHS_POSTGRES_DSN", "SHS_ADMIN_SETUP_CODE")
        }
        self.addCleanup(app_web.app.config.update, alte_config)
        app_web.app.config.update(
            TESTING=True, SHS_POSTGRES_DSN=_POSTGRES_TEST_DSN, SHS_ADMIN_SETUP_CODE=_EINRICHTUNGS_CODE,
        )
        app_web.app.test_client_class = _CsrfTestClient
        self.client = app_web.app.test_client()

    def _temp_dateien_loeschen(self):
        for pfad in self._temp_dateien:
            if os.path.exists(pfad):
                os.remove(pfad)

    def _postgres_leeren(self):
        """Entfernt Termin-Schemas, Registry-Einträge und Web-Konten eines evtl. vorigen
        Testlaufs - wie TestTerminverwaltungPostgres/TestBenutzerkontenPostgres in
        test_db.py (rollback() zuerst, "public." nicht weglassen, siehe dort)."""
        self.pg.rollback()
        zeilen = self.pg.execute("SELECT schema_name FROM public.termin_registry").fetchall()
        for zeile in zeilen:
            self.pg.execute(f"DROP SCHEMA IF EXISTS {zeile['schema_name']} CASCADE")
        self.pg.execute("DELETE FROM public.termin_registry")
        self.pg.execute("DELETE FROM public.web_benutzer")
        self.pg.commit()

    # Wichtig: jede Hilfsfunktion, die über self.pg liest oder schreibt, schließt ihre
    # Transaktion mit commit() ab, damit self.pg keine Tabellensperren offen hält, während
    # die App über eigene Verbindungen arbeitet. Beim ersten lokalen Lauf gegen einen
    # echten Server hat genau das den Verbindungsaufbau der App hängen lassen: Damals
    # führte verbinde_postgres_server() bei JEDER Verbindung ein ALTER TABLE aus. Seit
    # 1.0.37 läuft die Einrichtung nur noch, wenn im Katalog etwas fehlt (siehe
    # test_db.TestTerminverwaltungPostgres.test_verbindungsaufbau_wartet_nicht_auf_offene_fremde_transaktion).

    def _termin_datei(self, verein: str) -> str:
        """Legt eine echte SQLite-Termin-Datei mit einem ED-Teilnehmer (Startnummer 1)
        an und liefert ihren Pfad."""
        fd, pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(pfad)
        self._temp_dateien.append(pfad)
        conn = db.init_db(pfad)
        try:
            db.set_veranstaltung(conn, verein=verein, datum="2026-09-27")
            db.add_teilnehmer(conn, db.NeuerTeilnehmer(
                nachname=f"Muster{verein}", vorname="Anna", rufname_hund="Rex", art="ED",
                stufe=1, disziplin="Trümmerfeld", startnummer=1,
            ))
        finally:
            conn.close()
        return pfad

    def _veroeffentlichen(self, pfad: str) -> db.TerminInfoPostgres:
        conn = db.init_db(pfad)
        try:
            return db.exportiere_termin_nach_postgres(conn, self.pg)
        finally:
            conn.close()
            self.pg.commit()

    def _pg_teilnehmer(self, schema_name: str) -> dict:
        db.oeffne_termin_postgres(self.pg, schema_name)
        teilnehmer = db.list_teilnehmer(self.pg)[0]
        self.pg.commit()
        return teilnehmer

    def test_api_holen_und_geprueft_loeschen(self):
        """Beide Wege laufen nach der Kontoprüfung auf derselben Verbindung: fester Lesestand und Löschsperre müssen dort gehen."""
        schema = self._veroeffentlichen(self._termin_datei("VereinA")).schema_name
        db.admin_einrichten(self.pg, "apiadmin", "api_passwort_123")
        self.pg.commit()
        app_web_api._login_fehlversuche.clear()
        client = FlaskClient(app_web.app, app_web.app.response_class)
        token = client.post("/api/login", json={"benutzername": "apiadmin", "passwort": "api_passwort_123"}).get_json()["token"]
        kopf, pfad = {"Authorization": f"Bearer {token}"}, f"/api/termine/{schema}"

        def pruefwert():
            antwort = client.get(f"{pfad}/ergebnisse", headers=kopf)
            self.assertEqual(antwort.status_code, 200, antwort.data)
            return antwort.get_json()["pruefwert"]

        stand = pruefwert()
        self.assertEqual(pruefwert(), stand)
        teilnehmer = self._pg_teilnehmer(schema)
        db.eintragen_ergebnis(self.pg, teilnehmer["id"], "Trümmerfeld", 40, 20)
        self.pg.commit()
        self.assertEqual(client.post(f"{pfad}/loeschen", json={"pruefwert": stand}, headers=kopf).status_code, 409)
        antwort = client.post(f"{pfad}/loeschen", json={"pruefwert": pruefwert()}, headers=kopf)
        self.assertEqual((antwort.status_code, antwort.get_json()), (200, {"geloescht": True}))
        self.assertEqual(client.post(f"{pfad}/loeschen", json={"pruefwert": stand}, headers=kopf).status_code, 404)

    def test_ersteinrichtung_abmelden_und_erneut_anmelden(self):
        self._veroeffentlichen(self._termin_datei("VereinA"))
        antwort = self._anmelden()
        self.assertIn(b"MusterVereinA", antwort.data)
        admin_vorhanden = db.gibt_es_admin(self.pg)
        self.pg.commit()
        self.assertTrue(admin_vorhanden)

        self.client.post("/logout")
        self.assertEqual(self.client.get("/teilnehmer").status_code, 302)
        antwort = self.client.post(
            "/", data={"benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT}, follow_redirects=True,
        )
        self.assertIn(b"MusterVereinA", antwort.data)

    def test_terminwahl_zeigt_daten_des_gewaehlten_termins(self):
        self._veroeffentlichen(self._termin_datei("VereinA"))
        termin_b = self._veroeffentlichen(self._termin_datei("VereinB"))
        antwort = self._anmelden()
        self.assertIn(b"VereinA", antwort.data)
        self.assertIn(b"VereinB", antwort.data)

        antwort = self.client.post(
            "/termin-waehlen", data={"schema_name": termin_b.schema_name}, follow_redirects=True,
        )
        self.assertIn(b"MusterVereinB", antwort.data)
        self.assertNotIn(b"MusterVereinA", antwort.data)

    def test_ergebnis_speichern_landet_in_postgres(self):
        termin = self._veroeffentlichen(self._termin_datei("VereinA"))
        teilnehmer_id = self._pg_teilnehmer(termin.schema_name)["id"]
        self._anmelden()

        antwort = self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "45", "anzeige_Trümmerfeld": "25"},
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)

        db.oeffne_termin_postgres(self.pg, termin.schema_name)
        ergebnis = db.get_ergebnis(self.pg, teilnehmer_id)
        self.pg.commit()
        self.assertEqual(ergebnis["suche_truemmerfeld"], 45)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 25)

    def test_wer_hat_eingetragen_steht_nur_im_web_schema(self):
        # UX-Test Web 19.11.2026 (B6): web_aenderungen entsteht im Termin-Schema (auch für ältere
        # Termine beim Öffnen nachgerüstet), wird beim Speichern gefüllt und vom Admin gesehen.
        termin = self._veroeffentlichen(self._termin_datei("VereinA"))
        teilnehmer_id = self._pg_teilnehmer(termin.schema_name)["id"]
        db.oeffne_termin_postgres(self.pg, termin.schema_name)
        self.pg.execute("DROP TABLE web_aenderungen")  # Stand eines älteren Web-Termins
        self.pg.commit()
        self._anmelden()  # öffnet den Termin: Tabelle wird nachgerüstet
        self.client.post(f"/teilnehmer/{teilnehmer_id}", data={"suche_Trümmerfeld": "45", "anzeige_Trümmerfeld": "25"})
        db.oeffne_termin_postgres(self.pg, termin.schema_name)
        aenderungen = db.aenderungen_lesen(self.pg)
        self.pg.commit()
        self.assertEqual(aenderungen[teilnehmer_id]["Trümmerfeld"][0], _ADMIN_NAME)
        self.assertIn(f"zuletzt {_ADMIN_NAME}", self.client.get("/ergebnisse").data.decode())

    def test_rueckimport_ueber_admin_termine_mit_download(self):
        pfad = self._termin_datei("VereinA")
        termin = self._veroeffentlichen(pfad)
        teilnehmer_id = self._pg_teilnehmer(termin.schema_name)["id"]
        self._anmelden()
        self.client.post(
            f"/teilnehmer/{teilnehmer_id}",
            data={"suche_Trümmerfeld": "48", "anzeige_Trümmerfeld": "28"},
        )

        with open(pfad, "rb") as f:
            inhalt = f.read()
        antwort = self.client.post(
            f"/admin/termine/{termin.schema_name}/zurueckholen",
            data={"sqlite_datei": (io.BytesIO(inhalt), "termin_verein.sqlite")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(antwort.status_code, 200)
        text = antwort.data.decode()
        self.assertIn("1 Teilnehmer", text)

        treffer = re.search(r'href="(/admin/termine/download/[^"]+)"', text)
        self.assertIsNotNone(treffer)
        download = self.client.get(treffer.group(1))
        self.assertEqual(download.status_code, 200)

        # Die heruntergeladene Termin-Datei enthält das im Web erfasste Ergebnis.
        fd, zurueck_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        self._temp_dateien.append(zurueck_pfad)
        with open(zurueck_pfad, "wb") as f:
            f.write(download.data)
        conn = db.init_db(zurueck_pfad)
        try:
            ergebnis = db.get_ergebnis(conn, db.list_teilnehmer(conn)[0]["id"])
        finally:
            conn.close()
        self.assertEqual(ergebnis["suche_truemmerfeld"], 48)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 28)


class TestUxTestWebBlockW(_AppWebTestBasis):
    """UX-Test Web 12/2026, Block W (berichte/UX-Test-2026-12/aufgaben.md, Entscheidungen Marco 16.12.2026):
    Fehlerhinweise, Ergebnistabelle, Bogen, Teilnehmerliste, Anrede. Termin nach der neuen PO, nur erfundene
    Daten. Gegenprobe: jeder Test lief vor der Umsetzung rot."""

    F, T, B = "Flächensuche", "Trümmerfeld", "Behältnisstrecke"
    NEU = "2027-01-09"

    def setUp(self):
        super().setUp()
        db.set_veranstaltung(self.conn, verein="Testverein", datum=self.NEU)
        self.ed = self._teilnehmer("Muster", "Anna", "Rex", "ED", 1, 5, self.F)
        self.zweit = self._teilnehmer("Muster", "Anna", "Rex", "ED", 1, 37, self.T)  # gleicher Hund
        self.dk = self._teilnehmer("Probe", "Paul", "Bello", "DK", 2, 18)
        self.ed3 = self._teilnehmer("Rotdorn", "Falk", "Nika", "ED", 2, 25, self.F)

    def _teilnehmer(self, nachname, vorname, hund, art, stufe, nr, disziplin=None):
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=stufe,
            disziplin=disziplin, startnummer=nr,
        ))

    @staticmethod
    def _bogen_pfad(tid, disziplin, zusatz=""):
        return f"/bewertungsbogen/{tid}/{quote(disziplin)}{zusatz}"

    def _formular(self, pfad) -> dict:
        antwort = self.client.get(pfad)
        self.assertEqual(antwort.status_code, 200)
        leser = _FormularLeser()
        leser.feed(antwort.data.decode())
        return leser.daten

    def _html(self, pfad) -> str:
        antwort = self.client.get(pfad)
        self.assertEqual(antwort.status_code, 200)
        return antwort.data.decode()

    def _seite_nach(self, antwort) -> str:
        if antwort.status_code == 302:
            return self.client.get(antwort.headers["Location"]).data.decode()
        self.assertEqual(antwort.status_code, 200)
        return antwort.data.decode()

    @staticmethod
    def _fehlerkasten(html: str) -> str:
        """Inhalt der roten Fehlermeldung oben (Bogen und Einzelseite: div.fehler ohne .warnung)."""
        treffer = re.search(r'<div class="fehler" role="alert">(.*?)</div>', html, re.S)
        return treffer.group(1) if treffer else ""

    # --- W7: „Keine Anzeige mehr? Dann 0 eintragen.“ ----------------------------------------------

    def test_w7_abbruch_ohne_anzeige_nennt_die_0(self):
        self._anmelden()
        for pfad, felder in ((self._bogen_pfad(self.ed, self.F), (f"suche_{self.F}_{self.ed}", f"anzeige_{self.F}_{self.ed}",
                                                                 f"abbruch_{self.ed}")),
                             (f"/teilnehmer/{self.ed}", (f"suche_{self.F}", f"anzeige_{self.F}", "abbruch"))):
            with self.subTest(pfad=pfad):
                daten = self._formular(pfad)
                daten[felder[0]], daten[felder[1]], daten[felder[2]] = "30", "", "krankheit"
                antwort = self.client.post(pfad, data=daten)
                self.assertEqual(antwort.status_code, 200)
                self.assertIn("Keine Anzeige mehr? Dann 0 eintragen.", self._fehlerkasten(antwort.data.decode()))
                # Ohne Abbruch bleibt die bisherige Meldung ohne den Satz.
                daten[felder[2]] = ""
                antwort = self.client.post(pfad, data=daten)
                kasten = self._fehlerkasten(antwort.data.decode())
                self.assertIn("Bitte Suche UND Anzeige eintragen", kasten)
                self.assertNotIn("Dann 0 eintragen", kasten)
        # Tabelle: an der Fehlerzeile.
        daten = self._formular("/ergebnisse")
        daten[f"suche_{self.F}_{self.ed}"], daten[f"abbruch_{self.ed}"] = "30", "krankheit"
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertRegex(html, r'fehler-zeile"><td colspan="\d+"><div role="alert">[^<]*Keine Anzeige mehr\? Dann 0 eintragen\.')

    def test_w7_satz_steht_im_abbruch_erklaertext(self):
        self._anmelden()
        for neue_po in (True, False):
            with self.subTest(neue_po=neue_po):
                db.set_veranstaltung(self.conn, verein="Testverein", datum=self.NEU if neue_po else "2026-12-12")
                html = self._html(self._bogen_pfad(self.ed, self.F))
                erklaerung = re.search(r'<p class="status-erklaerung">(.*?)</p>', html, re.S).group(1)
                self.assertIn("Keine Anzeige mehr? Dann 0 eintragen.", _leerraum_einfach(erklaerung))

    # --- W6/W15: Gründe aus shs_core, Spaltenkopf „Grund der DQ“ -----------------------------------

    def test_w6_erklaertext_kopiert_keine_listentexte(self):
        """Die Gründe-Texte kommen aus shs_core; der Erklärtext darf keine eigene Fassung davon haben."""
        self._anmelden()
        html = self._html(self._bogen_pfad(self.ed, self.F))
        erklaerung = re.search(r'<p class="status-erklaerung">(.*?)</p>', html, re.S).group(1)
        self.assertNotIn("„Fehlverhalten“", erklaerung)
        self.assertNotIn("„Verletzung HF“", erklaerung)
        for code, (text, _eintrag) in db.abbruch_gruende(True).items():
            self.assertIn(f'<option value="{code}">{text}</option>', html)

    def test_w6_spaltenkopf_grund_der_dq_ueber_der_auswahl(self):
        self._anmelden()
        html = self._html("/ergebnisse")
        self.assertRegex(html, r"<th[^>]*>Disqualifiziert<br>\s*<small>Grund der DQ</small></th>")
        # In jeder Zeile steht „Grund der DQ“ direkt über der Auswahl.
        self.assertRegex(html, rf'Grund der DQ</span>\s*<select name="dq_grund_{self.ed}"')

    # --- W1/W2: Prüfung des Programms statt Browserblase, Sprungmarke zur Fehlerzeile -------------

    def test_w1_tabelle_ohne_browserpruefung_max(self):
        self._anmelden()
        html = self._html("/ergebnisse")
        felder = re.findall(r'<input class="punkt"[^>]*>', html)
        self.assertTrue(felder)
        for feld in felder:
            self.assertNotIn("max=", feld)
        # Der Bogen behält seinen Feldhinweis (B4/U7, nicht Teil von W1).
        self.assertIn('max="60"', self._html(self._bogen_pfad(self.ed, self.F)))

    def test_w2_fehlermeldung_nennt_start_nr_als_sprungmarke(self):
        ohne_nr = self._teilnehmer("<b>Fett</b>", "Ida", "Kim", "ED", 1, None, self.B)
        self._anmelden()
        daten = self._formular("/ergebnisse")
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "84", "30"
        daten[f"suche_{self.B}_{ohne_nr}"], daten[f"anzeige_{self.B}_{ohne_nr}"] = "20", ""
        antwort = self.client.post("/ergebnisse", data=daten)
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        meldung = re.search(r'<div class="fehler" role="alert">(.*?)</div>', html, re.S).group(1)
        self.assertIn("Es wurde nichts gespeichert: 2 Zeilen mit Fehlern", meldung)
        self.assertIn(f'<a href="#feld-{self.ed}">Start-Nr. 5</a>', meldung)
        # ohne Startnummer: der Name, maskiert
        self.assertIn(f'<a href="#feld-{ohne_nr}">&lt;b&gt;Fett&lt;/b&gt;, Ida</a>', meldung)
        # Ziel ist das betroffene Feld: Suche (84 Punkte) bzw. die fehlende Anzeige
        for feld, tid in ((f"suche_{self.F}_{self.ed}", self.ed), (f"anzeige_{self.B}_{ohne_nr}", ohne_nr)):
            self.assertRegex(html, rf'<input[^>]*name="{feld}"[^>]*id="feld-{tid}" aria-invalid="true">')
        self.assertEqual(html.count('aria-invalid="true"'), 2)
        self.assertNotIn("<b>Fett", html)
        self.assertIn(f'id="zeile-{self.ed}" class="zeile-fehler"', html)
        self.assertIn("Suchleistung Flächensuche: nur Werte von 0 bis 60 möglich.", html)
        self.assertIsNone(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"])

    # --- W4: am Handy Start-Nr. und gekürzter Name in der festen Spalte ---------------------------

    def test_w4_feste_spalte_am_handy_start_nr_und_gekuerzter_name(self):
        ohne_nr = self._teilnehmer("Ohne", "Nummer", "Kim", "ED", 1, None, self.B)
        self._anmelden()
        html = self._html("/ergebnisse")
        self.assertRegex(html, r'<span class="startnummer">#5</span><span class="name-teil">Muster, Anna<br>')
        # ohne Startnummer bleibt der Name immer sichtbar
        self.assertRegex(html, r'<span class="startnummer">–</span>Ohne, Nummer<br>')
        stil = re.search(r"@media \(max-width: 700px\) \{(.*?)\n  \}", html, re.S).group(1)
        self.assertIn(".name-teil", stil)
        self.assertIn("text-overflow: ellipsis", re.search(r"\.name-teil \{[^}]*\}", stil).group(0))
        self.assertIn(f'id="zeile-{ohne_nr}"', html)

    # --- W8: Dreikampf-Bogen mit den anderen Disziplinen, „Danach:“ mit Kennzeichnung --------------

    def test_w8_dk_bogen_speichert_und_wechselt_die_disziplin(self):
        self._anmelden()
        html = self._html(self._bogen_pfad(self.dk, self.T, "?lk=x"))
        for disziplin in (self.F, self.B):
            self.assertIn(f'<button type="submit" name="weiter" value="disziplin:{disziplin}"', html)
        self.assertNotIn(f'value="disziplin:{self.T}"', html)
        # Hauptknopf bleibt der erste Absendeknopf (Eingabetaste).
        self.assertLess(html.index('value="naechster"'), html.index('value="disziplin:'))
        self.assertNotIn('value="disziplin:', self._html(self._bogen_pfad(self.ed, self.F)))
        daten = self._formular(self._bogen_pfad(self.dk, self.T, "?nr=18"))
        daten[f"suche_{self.T}_{self.dk}"], daten[f"anzeige_{self.T}_{self.dk}"] = "50", "30"
        daten["weiter"] = f"disziplin:{self.F}"
        antwort = self.client.post(self._bogen_pfad(self.dk, self.T, "?nr=18"), data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn(f"/bewertungsbogen/{self.dk}/{quote(self.F)}", antwort.headers["Location"])
        self.assertIn("nr=18", antwort.headers["Location"])
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 50)
        # eine fremde Disziplin oder ein ED-Start: wie „Nur speichern“
        daten["weiter"] = "disziplin:Unsinn"
        antwort = self.client.post(self._bogen_pfad(self.dk, self.T), data=daten)
        self.assertIn(f"/bewertungsbogen/{self.dk}/{quote(self.T)}", antwort.headers["Location"])
        # Meldung nach dem Wechsel nennt die Herkunft; ein unbekanntes ?aus= gibt die normale Meldung.
        self.assertIn(f"Gespeichert: {self.T}.", self._html(self._bogen_pfad(self.dk, self.F, f"?gespeichert=1&aus={quote(self.T)}")))
        html = self._html(self._bogen_pfad(self.dk, self.F, "?gespeichert=1&aus=%3Cb%3EUnsinn"))
        self.assertNotIn("Unsinn", html)
        self.assertIn("Gespeichert: Start-Nr.", html)

    def test_w8_danach_kennzeichnet_bewertete_starts(self):
        self._anmelden()

        def hinweis(teilnehmer_id):  # ohne die <span>, die den Namen am Handy kürzen
            html = _leerraum_einfach(self._html(self._bogen_pfad(teilnehmer_id, self.F)))
            return re.sub(r"<[^>]*>", "", re.search(r'id="naechster-hinweis">(.*?)</p>', html).group(1))

        self.assertEqual(hinweis(self.ed), "Danach: Start-Nr. 18, Probe, Paul (Bello)")  # noch offen
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 40, 30)
        # Der Dreikampf ist damit erst teilweise bewertet, deshalb nicht „bereits bewertet“ (25.12.2026).
        self.assertEqual(hinweis(self.ed), f"Danach: Start-Nr. 18, Probe, Paul (Bello) – {self.F} schon eingetragen")
        db.setze_ergebnis_status(self.conn, self.ed3, True, False)
        self.assertEqual(hinweis(self.dk), "Danach: Start-Nr. 25, Rotdorn, Falk (Nika) – disqualifiziert")

    def test_tabelle_status_in_den_worten_der_desktop_version(self):
        dk = {"art": "DK", "disziplin": None}
        s, a = db.DISZIPLIN_SPALTEN[self.T]
        voll = {spalte: 10 for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten}
        self.assertEqual(app_web_regeln._tabellen_stand(dk, {}), "offen")
        self.assertEqual(app_web_regeln._tabellen_stand(dk, {s: 0, a: 0}), "4 Felder fehlen")  # 0 ist ein Wert
        self.assertEqual(app_web_regeln._tabellen_stand(dk, {**voll, s: None}), "1 Feld fehlt")
        self.assertEqual(app_web_regeln._tabellen_stand(dk, voll), "gespeichert")
        self.assertEqual(app_web_regeln._tabellen_stand({"art": "ED", "disziplin": self.T}, {s: 40, a: 30}), "gespeichert")
        self.assertEqual(app_web_regeln._tabellen_stand(dk, {s: 40, "disqualifiziert": 1}), "disqualifiziert")
        self.assertEqual(app_web_regeln._tabellen_stand(dk, {s: 40, a: 1, "abbruch": 1, "abbruch_grund": "krankheit"}),
                         "Abbruch: " + db.abbruch_statustext("krankheit"))
        # Farbe wie am PC (desktop_ergebnis_zellen._status_malen): „n Felder fehlen“ im selben neutralen Schild wie „offen“.
        with app_web.app.test_request_context():
            schild = app_web.app.jinja_env.get_template("_bausteine.html").module.tabellen_status
            for text, art in (("offen", "offen"), ("1 Feld fehlt", "offen"), ("4 Felder fehlen", "offen"), ("gespeichert", "fertig"),
                              ("Trümmerfeld gespeichert", "fertig"), ("Trümmerfeld noch offen", "offen"),
                              ("disqualifiziert", "dq"), ("Abbruch: Krankheit", "abbruch")):
                self.assertIn(f'<span class="status status-{art}">', schild(text), text)

    # --- W13/W14: Herkunft einer übertragenen DQ, Start-Nr. als Link --------------------------------

    def test_w13_bogen_nennt_weiteren_dq_start_des_hundes(self):
        db.setze_ergebnis_status(self.conn, self.ed, True, False)  # neue PO: geht auf Start-Nr. 37 über
        self.assertTrue(db.get_ergebnis(self.conn, self.zweit)["disqualifiziert"])
        self._anmelden()
        html = _leerraum_einfach(self._html(self._bogen_pfad(self.zweit, self.T)))
        self.assertIn(f'Diese Disqualifikation gilt auch für <a href="/bewertungsbogen/{self.ed}/{quote(self.F)}">'
                      "Start-Nr. 5</a>.", html)
        html = _leerraum_einfach(self._html(self._bogen_pfad(self.ed, self.F)))
        self.assertIn(f'<a href="/bewertungsbogen/{self.zweit}/{quote(self.T)}">Start-Nr. 37</a>', html)
        db.setze_ergebnis_status(self.conn, self.zweit, False, False)
        self.assertNotIn("Diese Disqualifikation gilt auch für", self._html(self._bogen_pfad(self.ed, self.F)))
        self.assertNotIn("Diese Disqualifikation gilt auch für", self._html(self._bogen_pfad(self.ed3, self.F)))

    def test_w13_hinweis_nur_nach_der_neuen_po(self):
        # Marco 16.12.2026: nach der alten PO wird nichts übertragen - zwei getrennt disqualifizierte
        # Starts desselben Hundes bekommen keinen Hinweis, der nach Übertragung klingt.
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2026-11-14")
        db.setze_ergebnis_status(self.conn, self.ed, True, False)
        db.setze_ergebnis_status(self.conn, self.zweit, True, False)
        self._anmelden()
        self.assertNotIn("Diese Disqualifikation gilt auch für", self._html(self._bogen_pfad(self.ed, self.F)))
        self.assertNotIn("Diese Disqualifikation gilt auch für", self._html(self._bogen_pfad(self.zweit, self.T)))

    def test_w13_unsportliches_verhalten_nennt_den_zweiten_hund(self):
        bea = self._teilnehmer("Muster", "Anna", "Bea", "ED", 1, 38, self.T)
        db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund="fehlverhalten_hf")
        self._anmelden()
        html = _leerraum_einfach(self._html(self._bogen_pfad(bea, self.T)))
        self.assertIn("Diese Disqualifikation gilt auch für", html)
        self.assertIn(f'<a href="/bewertungsbogen/{self.ed}/{quote(self.F)}">Start-Nr. 5</a>', html)

    # --- W18/W19/W20/W22: Teilnehmerliste ------------------------------------------------------------

    def test_w18_zahl_sucht_die_start_nr(self):
        self._anmelden()
        html = self._html("/teilnehmer?q=18")
        self.assertIn("Probe, Paul", html)
        self.assertNotIn("Muster, Anna", html)
        self.assertIn("Suche nach Start-Nr., Name oder Hund", html)
        self.assertIn("Kein Teilnehmer passt zu „99“.", self._html("/teilnehmer?q=99"))
        self.assertIn("Muster, Anna", self._html("/teilnehmer?q=rex"))  # Namen wie bisher

    def test_w19_zaehlstand_und_filter_nur_offene(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)          # bewertet
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 40, 30)          # teilweise
        db.setze_ergebnis_status(self.conn, self.ed3, True, False)         # disqualifiziert
        self._anmelden()
        html = self._html("/teilnehmer")
        self.assertIn("1 von 4 bewertet, 2 offen", html)  # offen: Start-Nr. 37 (offen) und 18 (teilweise)
        html = self._html("/teilnehmer?offen=1")
        self.assertIn('name="offen" value="1" checked', html)
        self.assertIn("Probe, Paul", html)
        self.assertIn(f'href="/teilnehmer/{self.zweit}"', html)
        self.assertNotIn(f'href="/teilnehmer/{self.ed}"', html)
        self.assertNotIn("Rotdorn, Falk", html)
        self.assertIn("1 von 4 bewertet, 2 offen", html)  # Zählstand immer über alle
        # Filter und Suche zusammen
        self.assertNotIn("Probe, Paul", self._html("/teilnehmer?offen=1&q=rex"))
        # Ein Abbruch zählt weder als bewertet noch als offen.
        db.setze_ergebnis_status(self.conn, self.zweit, False, True, abbruch_grund="krankheit")
        self.assertIn("1 von 4 bewertet, 1 offen, 1 Abbruch, 1 disqualifiziert", self._html("/teilnehmer"))

    def test_w20_status_zeigt_summe_und_teilbewertung(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 30)
        db.eintragen_ergebnis(self.conn, self.ed3, self.F, 30, None)
        db.setze_ergebnis_status(self.conn, self.ed3, False, True, abbruch_grund="krankheit")
        self._anmelden()
        html = _leerraum_einfach(self._html("/teilnehmer"))
        self.assertIn("bewertet: 70 Punkte</span>", html)
        self.assertIn(">Abbruch: Teilbewertung 30 Punkte</span>", html)
        self.assertNotIn("Platz", html)

    def test_w22_status_am_handy_unter_dem_namen(self):
        db.setze_ergebnis_status(self.conn, self.ed3, True, False)
        self._anmelden()
        html = self._html("/teilnehmer")
        self.assertIn('<span class="status-zelle"><span class="status status-dq">', html)
        # am Handy und Tablet unter dem Namen, erst ab 1200 px in einer eigenen Spalte daneben
        self.assertIn(".teilnehmer-zeile { display: block;", html)  # läuft mit Hund und Prüfung unter dem Namen
        self.assertIn(".status-zelle { grid-column: 3; }", html)

    # --- Kleinigkeiten ---------------------------------------------------------------------------------

    def test_w5_nichts_gespeichert_gelb_statt_gruen(self):
        self._anmelden()
        daten = self._formular("/ergebnisse")
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 50, 30)  # jemand anderes
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "55", "37"
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        self.assertIn('<div class="karte karte-warnung" role="status">Nichts gespeichert.', html)
        self.assertNotIn('karte-erfolg" role="status">Nichts gespeichert.', html)

    def test_w9_lk1_ohne_verleitungen_steht_da(self):
        self._anmelden()
        self.assertIn('<p class="verleitung">LK 1: keine Verleitungen</p>', self._html(self._bogen_pfad(self.ed, self.F)))
        self.assertNotIn("keine Verleitungen", self._html(self._bogen_pfad(self.dk, self.F)))

    def test_w11_dq_ruecknahme_und_punkte_in_einem_schritt(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 20)
        db.setze_ergebnis_status(self.conn, self.ed, True, False, weitergeben=False)  # nur dieser Start
        self._anmelden()
        html = self._html(self._bogen_pfad(self.ed, self.F))
        self.assertNotRegex(html, r'<input[^>]*class="punktefeld"[^>]*readonly')
        self.assertIn("form.bogen:has(input[name^=dq_]:checked) .bogen-punkte input", html)
        self.assertIn("Rücknahme und Punkte werden dann zusammen gespeichert", html)
        daten = self._formular(self._bogen_pfad(self.ed, self.F))
        del daten[f"dq_{self.ed}"]
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "55", "35"
        daten["weiter"] = "bogen"
        self.assertEqual(self.client.post(self._bogen_pfad(self.ed, self.F), data=daten).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (0, 55))

    def test_w11_punkte_bei_gesetztem_haekchen_werden_gespeichert(self):
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 20)
        self._anmelden()
        daten = self._formular(self._bogen_pfad(self.ed, self.F))
        daten[f"dq_{self.ed}"] = "1"
        daten[f"suche_{self.F}_{self.ed}"] = "45"
        db.delete_teilnehmer(self.conn, self.zweit)  # kein weiterer Start: keine Rückfrage zur Disqualifikation
        antwort = self.client.post(self._bogen_pfad(self.ed, self.F), data=daten)
        self.assertEqual(antwort.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"]), (1, 45))

    def test_w11_punkte_mit_dq_ueberschreiben_keine_fremde_eingabe(self):
        # Verifikation W11: A lädt den Bogen leer, B speichert inzwischen 50/30, A hakt DQ an und tippt
        # 40/20 - das darf B's Punkte nicht still überschreiben, sondern muss einen Konflikt melden. A's
        # Eingabe bleibt im Feld (Marco 25.12.2026); erst das erneute Speichern ersetzt den genannten Stand.
        self._anmelden()
        pfad = self._bogen_pfad(self.ed3, self.F)
        daten = self._formular(pfad)
        db.eintragen_ergebnis(self.conn, self.ed3, self.F, 50, 30)
        daten[f"dq_{self.ed3}"] = "1"
        daten[f"suche_{self.F}_{self.ed3}"], daten[f"anzeige_{self.F}_{self.ed3}"] = "40", "20"
        daten["weiter"] = "bogen"
        erste = self.client.post(pfad, data=daten)
        self.assertEqual(erste.status_code, 200)
        self.assertIn("(aktuell Suche/Anzeige: 50/30) - deine Eingabe 40/20 wurde nicht gespeichert", erste.data.decode())
        daten2 = _FormularLeser_daten(erste.data.decode())
        self.assertEqual((daten2[f"suche_{self.F}_{self.ed3}"], daten2[f"anzeige_{self.F}_{self.ed3}"]), ("40", "20"))
        self.assertEqual(db.get_ergebnis(self.conn, self.ed3)["suche_flaechensuche"], 50)
        daten2.pop(f"dq_{self.ed3}", None)
        daten2["weiter"] = "bogen"
        zweite = self.client.post(pfad, data=daten2)
        self.assertEqual(zweite.status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.ed3)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["suche_flaechensuche"], ergebnis["anzeige_flaechensuche"]),
                         (0, 40, 20))

    def test_w12_dq_gesamtpunkte_werden_nicht_gewertet(self):
        db.eintragen_ergebnis(self.conn, self.ed3, self.F, 50, 32)
        db.setze_ergebnis_status(self.conn, self.ed3, True, False)
        self._anmelden()
        html = _leerraum_einfach(self._html(self._bogen_pfad(self.ed3, self.F)))
        self.assertIn("<strong>82</strong> (wird nicht gewertet)", html)
        db.setze_ergebnis_status(self.conn, self.ed3, False, False)
        self.assertNotIn("wird nicht gewertet", self._html(self._bogen_pfad(self.ed3, self.F)))

    def test_w16_konflikt_nennt_benutzer_und_zeit_wie_die_tabelle(self):
        self._anmelden()
        daten = self._formular(self._bogen_pfad(self.ed, self.F))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 52, 34)
        db.aenderung_merken(self.conn, self.ed, self.F, "helfer")
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "55", "37"
        html = self.client.post(self._bogen_pfad(self.ed, self.F), data=daten).data.decode()
        self.assertIn("Flächensuche wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: 52/34) - "
                      "deine Eingabe 55/37 wurde nicht gespeichert. Zuletzt geändert: helfer, gerade eben.", html)
        # Wer es war, sehen wie in der Tabelle (B6) nur Administratoren; die Zeit sehen alle.
        db.benutzer_anlegen(self.conn, "richter", "richterpasswort")
        self.client.post("/logout")
        self.client.post("/", data={"benutzername": "richter", "passwort": "richterpasswort"}, follow_redirects=True)
        del daten["csrf_token"]  # neue Sitzung, der Test-Client setzt das passende Token
        html = self.client.post(self._bogen_pfad(self.ed, self.F), data=daten).data.decode()
        self.assertIn("deine Eingabe 55/37 wurde nicht gespeichert. Zuletzt geändert: gerade eben.", html)
        self.assertNotIn("helfer", html)

    def test_bogen_zeigt_den_stand_dieser_disziplin(self):
        """Unter „Gespeicherter Stand“ steht der Stand der Disziplin des Bogens, nicht der des ganzen Starts."""
        dk = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Testuser1", vorname="Kim", rufname_hund="Rex", art="DK", stufe=1, startnummer=77))
        self._anmelden()

        def stand(tid, disziplin):
            karte = self._html(self._bogen_pfad(tid, disziplin)).split("Gespeicherter Stand</h2>")[1].split("</div>")[0]
            text = " ".join(re.sub(r"<svg.*?</svg>|<[^>]+>", " ", karte, flags=re.S).split())
            return re.search(r"Status: (.*?)(?= Die Wertnote| Wertnote| Teilbewertung|$)", text).group(1)

        T, F, B = db.ALLE_DISZIPLINEN
        self.assertEqual(stand(dk, T), f"{T} noch offen 0 von 3 Disziplinen")
        db.eintragen_ergebnis(self.conn, dk, T, 50, 30)
        self.assertEqual(stand(dk, T), f"{T} gespeichert 1 von 3 Disziplinen")
        self.assertEqual(stand(dk, F), f"{F} noch offen 1 von 3 Disziplinen")
        self.conn.execute("UPDATE ergebnisse SET suche_behaeltnis = 40 WHERE teilnehmer_id = ?", (dk,))
        self.conn.commit()
        self.assertEqual(stand(dk, B), f"{B}: 1 Feld fehlt 1 von 3 Disziplinen")
        self.assertEqual(stand(self.ed, self.F), f"{self.F} noch offen")  # Einzelstarter ohne Zählung
        db.setze_ergebnis_status(self.conn, dk, True, False, dq_grund="fehlverhalten_hf")
        self.assertRegex(stand(dk, F), r"^disqualifiziert: .+$")
        db.setze_ergebnis_status(self.conn, dk, False, True, abbruch_grund="krankheit")
        self.assertRegex(stand(dk, F), "^Abbruch: ")

    def test_w17_w21_bestaetigung_mit_start_nr_gesamt_und_status(self):
        self._anmelden()
        daten = self._formular(self._bogen_pfad(self.ed, self.F))
        daten[f"suche_{self.F}_{self.ed}"], daten[f"anzeige_{self.F}_{self.ed}"] = "50", "32"
        daten["weiter"] = "bogen"
        seite = _leerraum_einfach(self._seite_nach(self.client.post(self._bogen_pfad(self.ed, self.F), data=daten)))
        self.assertIn('role="status">Gespeichert: Start-Nr. 5, Muster, Anna. Gesamtpunktzahl Flächensuche: 82, '
                      "Status: gespeichert.</div>", seite)
        # Liste nach der Einzelseite (W21)
        daten = self._formular(f"/teilnehmer/{self.ed3}")
        daten[f"suche_{self.F}"], daten[f"anzeige_{self.F}"] = "40", "30"
        seite = self._seite_nach(self.client.post(f"/teilnehmer/{self.ed3}", data=daten))
        self.assertIn('role="status">Gespeichert: Start-Nr. 25, Rotdorn, Falk.', seite)

    def test_w23_abmelde_bestaetigung_und_anrede_du(self):
        self._anmelden()
        seite = self._seite_nach(self.client.post("/logout"))
        self.assertIn("Du bist abgemeldet.", seite)
        self.assertIn("Bitte mit deinem Benutzernamen", seite)
        self.assertNotIn("Du bist abgemeldet.", self._html("/"))
        self.assertNotIn("Du bist abgemeldet.", self._html("/?abgemeldet=<b>"))

    def test_anrede_in_vorlagen_und_meldungen_du(self):
        """Marco 25.12.2026: „du“ statt „Sie“ (vorher W23: „Sie“). Hier alle Texte in Vorlagen und Programm, auch
        solche, die auf keiner Testseite vorkommen; die fertigen Seiten prüft test_web_oberflaeche."""
        wurzel = os.path.dirname(os.path.abspath(__file__))
        muster = re.compile(r"\b(Sie|Ihr|Ihre|Ihrem|Ihren|Ihrer|Ihres|Ihnen)\b")
        for name in sorted(os.listdir(os.path.join(wurzel, "templates"))):
            with open(os.path.join(wurzel, "templates", name), encoding="utf-8") as datei:
                text = re.sub(r"\{#.*?#\}|/\*.*?\*/", "", datei.read(), flags=re.S)  # Kommentare zählen nicht
            self.assertIsNone(muster.search(" ".join(text.split())), name)
        for name in ("app_web.py", "db_web.py", "web_sync.py"):
            with open(os.path.join(wurzel, name), encoding="utf-8") as datei:
                baum = ast.parse(datei.read())
            ohne = {id(k.body[0].value) for k in ast.walk(baum)  # Docstrings zählen nicht
                    if isinstance(k, (ast.Module, ast.FunctionDef, ast.ClassDef)) and k.body and isinstance(k.body[0], ast.Expr)}
            for k in ast.walk(baum):
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and id(k) not in ohne:
                    self.assertIsNone(muster.search(k.value), f"{name}:{k.lineno}: {k.value}")

    def test_w24_mindestlaenge_am_passwortfeld(self):
        self._anmelden()
        html = self._html("/admin/benutzer")
        self.assertRegex(html, r'<input type="password" id="passwort"[^>]*aria-describedby="passwort-hinweis"')
        self.assertIn('<small id="passwort-hinweis">mindestens 8 Zeichen</small>', html)

    def test_w25_nur_ein_termin_beim_termin_wechseln(self):
        self._anmelden()  # einziger Termin: ohne Hinweis direkt zur Liste
        self.assertNotIn("Es ist nur ein Termin veröffentlicht.", self._html("/teilnehmer"))
        seite = self._seite_nach(self.client.get("/termin-waehlen"))
        self.assertIn("Es ist nur ein Termin veröffentlicht.", seite)
        self.assertNotIn("Es ist nur ein Termin veröffentlicht.", self._html("/teilnehmer?termin=<x>"))


class TestEinzelseiteKonflikt(_AppWebTestBasis):
    """C7 (Marco 24.12.2026): Die Einzelseite meldet fremde Änderungen wie Tabelle und Bogen, statt sie zu
    überschreiben. Die eigenen Eingaben bleiben stehen, ein erneutes Speichern ersetzt den genannten Stand."""

    T, F, B = db.ALLE_DISZIPLINEN
    OFFEN = "Deine nicht gespeicherten Eingaben stehen noch im Formular."

    def setUp(self):
        super().setUp()
        self.dk = db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname="Probe", vorname="Paul", rufname_hund="Bello", art="DK", stufe=2, startnummer=7))
        self.pfad = f"/teilnehmer/{self.dk}"
        self._anmelden()

    def _kurz(self, html) -> dict:
        """Das Formular, die Eingabefelder ohne die ID des Starts (die der Testclient beim Absenden ergänzt)."""
        return {n if n.startswith(("geladen_", "gezeigt_")) else n.removesuffix(f"_{self.dk}"): w
                for n, w in _FormularLeser_daten(html).items()}

    def _stand_im_feld(self, daten, feld) -> dict:
        """geladen_<id> bzw. gezeigt_<id>, zerlegt je Disziplin und „status“."""
        *punkte, dq, abbruch = daten[f"{feld}_{self.dk}"].split("|")
        return {**dict(zip(db.ALLE_DISZIPLINEN, punkte, strict=True)), "status": f"{dq}|{abbruch}"}

    def _formular(self) -> dict:
        antwort = self.client.get(self.pfad)
        self.assertEqual(antwort.status_code, 200)
        return self._kurz(antwort.data.decode())

    def _konflikt(self, daten) -> tuple[str, dict]:
        antwort = self.client.post(self.pfad, data=daten)
        self.assertEqual(antwort.status_code, 200)
        html = antwort.data.decode()
        return html, self._kurz(html)

    def _punkte(self, disziplin):
        ergebnis = db.get_ergebnis(self.conn, self.dk) or {}
        return tuple(ergebnis.get(s) for s in db.DISZIPLIN_SPALTEN[disziplin])

    def _eintragen(self, daten, disziplin, suche, anzeige):
        daten.update({f"suche_{disziplin}": suche, f"anzeige_{disziplin}": anzeige})

    def _felder(self, daten, disziplin):
        return daten[f"suche_{disziplin}"], daten[f"anzeige_{disziplin}"]

    def test_fremde_punkte_werden_gemeldet_und_erst_bewusst_ersetzt(self):
        daten = self._formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)  # jemand anderes: Konflikt
        db.eintragen_ergebnis(self.conn, self.dk, self.B, 22, 21)  # hier nicht angefasst: kein Konflikt
        self._eintragen(daten, self.T, "50", "30")
        self._eintragen(daten, self.F, "40", "20")
        daten["bogen"] = self.F  # auch „Bewertungsbogen … öffnen“ speichert zuerst
        html, neu = self._konflikt(daten)
        self.assertIn("Flächensuche wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: 33/32) - "
                      "deine Eingabe 40/20 wurde nicht gespeichert.", html)
        self.assertEqual(html.count("wurde inzwischen von jemand anderem"), 1)
        self.assertIn(self.OFFEN, html)
        self.assertIn("Die übrigen Eingaben wurden gespeichert.", html)
        self.assertEqual([self._punkte(d) for d in (self.T, self.F, self.B)], [(50, 30), (33, 32), (22, 21)])
        self.assertEqual([self._felder(neu, d) for d in (self.T, self.F, self.B)],
                         [("50", "30"), ("40", "20"), ("22", "21")])
        self.assertEqual(self._stand_im_feld(neu, "gezeigt")[self.F], "33,32")
        # Bewusst noch einmal gespeichert: Die eigene Eingabe ersetzt den genannten Stand.
        self.assertEqual(self.client.post(self.pfad, data=neu).status_code, 302)
        self.assertEqual([self._punkte(d) for d in (self.T, self.F, self.B)], [(50, 30), (40, 20), (22, 21)])

    def test_erneute_fremde_aenderung_ist_wieder_ein_konflikt(self):
        daten = self._formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        self._eintragen(daten, self.F, "40", "20")
        _html, neu = self._konflikt(daten)
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 11, 12)
        html, _neu = self._konflikt(neu)
        self.assertIn("(aktuell Suche/Anzeige: 11/12) - deine Eingabe 40/20", html)
        self.assertEqual(self._punkte(self.F), (11, 12))

    def test_fremd_geloeschte_punkte_sind_ein_konflikt(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        daten = self._formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, None, None)
        self._eintragen(daten, self.F, "40", "20")
        html, _neu = self._konflikt(daten)
        self.assertIn("(aktuell Suche/Anzeige: –/–)", html)
        self.assertEqual(self._punkte(self.F), (None, None))

    def test_gleiche_oder_unveraenderte_eingabe_ist_kein_konflikt(self):
        daten = self._formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 40, 20)
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 10, 10)
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        self._eintragen(daten, self.F, "40", "20")
        antwort = self.client.post(self.pfad, data=daten)
        self.assertEqual(antwort.status_code, 302)
        self.assertIn("aenderung=0", antwort.headers["Location"])
        self.assertEqual((self._punkte(self.T), db.abbruch_code(db.get_ergebnis(self.conn, self.dk))),
                         ((10, 10), "krankheit"))

    def test_fremde_dq_bleibt_angehakt_und_punkte_bleiben_stehen(self):
        """Fremde Disqualifikation samt Punkten: Beides wird genannt. Das nächste Speichern trägt nur die Punkte ein,
        es nimmt die Disqualifikation nicht nebenbei zurück."""
        daten = self._formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        db.setze_ergebnis_status(self.conn, self.dk, True, False)
        self._eintragen(daten, self.F, "40", "20")
        daten["abbruch"] = "krankheit"
        html, neu = self._konflikt(daten)
        self.assertIn("Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: disqualifiziert)", html)
        self.assertIn("(aktuell Suche/Anzeige: 33/32) - deine Eingabe 40/20", html)
        self.assertEqual((neu.get("dq"), neu["abbruch"], self._stand_im_feld(neu, "geladen")["status"]), ("1", "", "1|"))
        self.assertEqual(self._felder(neu, self.F), ("40", "20"))
        self.assertNotIn("pointer-events: none", html)  # nicht gespeicherte Punkte lassen sich berichtigen
        self.assertEqual(self._punkte(self.F), (33, 32))
        self.assertEqual(self.client.post(self.pfad, data=neu).status_code, 302)
        self.assertEqual((self._punkte(self.F), db.get_ergebnis(self.conn, self.dk)["disqualifiziert"]), ((40, 20), 1))

    def test_eigener_status_bleibt_nach_einem_konflikt_stehen(self):
        daten = self._formular()
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        daten.update({"dq": "1", "dq_grund": "fehlverhalten_hf"})
        self._eintragen(daten, self.F, "40", "20")
        html, neu = self._konflikt(daten)
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert (aktuell: Abbruch: ", html)
        self.assertIn(self.OFFEN, html)
        self.assertEqual((neu.get("dq"), neu["dq_grund"], self._stand_im_feld(neu, "gezeigt")["status"]), ("1", "fehlverhalten_hf", "0|krankheit"))
        self.assertEqual(self._punkte(self.F), (None, None))
        self.assertFalse(db.get_ergebnis(self.conn, self.dk)["disqualifiziert"])
        self.assertEqual(self.client.post(self.pfad, data=neu).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["dq_grund"], self._punkte(self.F)),
                         (1, "fehlverhalten_hf", (40, 20)))

    def test_nur_ein_status_konflikt_laesst_die_punktefelder_gesperrt(self):
        daten = self._formular()
        db.setze_ergebnis_status(self.conn, self.dk, True, False)
        daten["abbruch"] = "krankheit"
        html, neu = self._konflikt(daten)
        self.assertNotIn(self.OFFEN, html)  # die fremde Disqualifikation steht da, nichts Eigenes ist offen
        self.assertEqual(neu.get("dq"), "1")
        self.assertIn("pointer-events: none", html)
        self.assertIn("Deine Wahl „Abbruch: ", html)

    WEG = " steht nicht mehr im Formular, weil dort die gespeicherte Disqualifikation angehakt bleibt."

    def test_weggefallene_statuswahl_wird_genannt(self):
        krank = f"Deine Wahl „Abbruch: {db.abbruch_statustext('krankheit')}“"
        zurueck, ab_zurueck = "Deine Rücknahme der Disqualifikation", "Deine Rücknahme des Abbruchs"
        # (geladen, eigene Wahl, inzwischen gespeichert) je als (dq, dq_grund, abbruch)
        for geladen, eigene, fremd, text in (
                ((0, "", ""), (0, "", "krankheit"), (1, "", ""), krank),
                ((1, "", ""), (0, "", ""), (1, "fehlverhalten_hf", ""), zurueck),
                ((0, "", "krankheit"), (0, "", ""), (1, "", "krankheit"), ab_zurueck),
                ((0, "", ""), (0, "", "krankheit"), (1, "", "krankheit"), None)):  # die Wahl steht noch da
            with self.subTest(geladen=geladen, eigene=eigene, fremd=fremd):
                def setzen(stand):
                    db.setze_ergebnis_status(self.conn, self.dk, bool(stand[0]), bool(stand[2]),
                                             abbruch_grund=stand[2] or None, dq_grund=stand[1] or None)
                setzen(geladen)
                db.eintragen_ergebnis(self.conn, self.dk, self.F, None, None)
                daten = self._formular()
                setzen(fremd)
                daten.pop("dq", None)
                daten.update({"dq_grund": eigene[1], "abbruch": eigene[2]})
                self._eintragen(daten, self.F, "40", "20")
                html, neu = self._konflikt(daten)
                self.assertEqual((neu.get("dq"), neu["abbruch"], self._felder(neu, self.F)),
                                 ("1", fremd[2], ("40", "20")))
                if text:
                    self.assertIn(text + self.WEG, html)
                    self.assertNotIn(self.OFFEN, html)
                    # War der Start schon beim Laden disqualifiziert, sind die Punkte gespeichert: nichts mehr offen.
                    self.assertEqual("Deine übrigen nicht gespeicherten Eingaben stehen noch im Formular." in html,
                                     not geladen[0])
                else:
                    self.assertNotIn(self.WEG, html)
                    self.assertIn(self.OFFEN, html)

    def test_zurueckgenommene_fremde_dq_wird_nicht_als_eigene_wahl_genannt(self):
        daten = self._formular()
        db.setze_ergebnis_status(self.conn, self.dk, True, False)
        self._eintragen(daten, self.F, "40", "20")
        _html, neu = self._konflikt(daten)
        self.assertEqual(neu.get("dq"), "1")
        db.setze_ergebnis_status(self.conn, self.dk, False, False)
        html, _neu = self._konflikt(neu)
        self.assertNotIn("„Disqualifiziert“ gewählt", html)
        self.assertIn("Die eingetragenen Punkte (Flächensuche) wurden nicht gespeichert, weil im Formular "
                      "„Disqualifiziert“ angehakt war.", html)
        self.assertEqual(self._punkte(self.F), (None, None))

    def test_abbruch_ohne_grund_nach_konflikt_verlangt_einen_grund(self):
        db.setze_ergebnis_status(self.conn, self.dk, False, True)  # Altdaten
        daten = self._formular()
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        daten["dq"] = "1"
        html, neu = self._konflikt(daten)
        self.assertEqual(neu["abbruch"], "ohne_grund")
        self.assertIn("Wähle beim Abbruch zuerst einen anderen Grund („ohne Grund“ lässt sich nicht mehr "
                      "speichern). Erneutes Speichern ersetzt dann den aktuellen Stand.", html)
        self.assertNotIn("Erneutes Speichern ersetzt damit", html)
        self.assertIn("Ein Abbruch braucht einen Grund", self.client.post(self.pfad, data=neu).data.decode())
        neu["abbruch"] = "krankheit"  # wie verlangt: jetzt klappt es
        self.assertEqual(self.client.post(self.pfad, data=neu).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["disqualifiziert"], 1)

    # --- Seite aus einer Version bis 1.0.67, die beim Update noch offen war ----------------------

    def _altes_formular(self) -> dict:
        """Dasselbe Formular mit den Feldnamen bis 1.0.67."""
        neu = self._formular()
        stand = self._stand_im_feld(neu, "geladen")
        alt = {n: w for n, w in neu.items() if not n.startswith("geladen_")}
        for disziplin in db.ALLE_DISZIPLINEN:
            alt[f"geladen_suche_{disziplin}"], alt[f"geladen_anzeige_{disziplin}"] = stand[disziplin].split(",")
        return {**alt, "geladen_status": stand["status"]}

    def test_altes_formular_wird_gespeichert_und_meldet_fremde_aenderungen(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.B, 20, 20)
        daten = self._altes_formular()
        self._eintragen(daten, self.T, "50", "30")
        self.assertEqual(self.client.post(self.pfad, data=daten).status_code, 302)
        self.assertEqual([self._punkte(d) for d in (self.T, self.F, self.B)], [(50, 30), (None, None), (20, 20)])
        daten = self._altes_formular()
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        db.eintragen_ergebnis(self.conn, self.dk, self.B, 22, 21)  # im Formular unverändert
        self._eintragen(daten, self.F, "40", "20")
        html, neu = self._konflikt(daten)
        self.assertIn("(aktuell Suche/Anzeige: 33/32) - deine Eingabe 40/20 wurde nicht gespeichert.", html)
        self.assertEqual((self._punkte(self.F), self._punkte(self.B)), ((33, 32), (22, 21)))
        self.assertEqual(self._felder(neu, self.F), ("40", "20"))
        self.assertEqual(self.client.post(self.pfad, data=neu).status_code, 302)
        self.assertEqual(self._punkte(self.F), (40, 20))

    def test_altes_formular_ueberschreibt_keinen_fremden_status(self):
        daten = {**self._altes_formular(), "abbruch": "krankheit"}
        db.setze_ergebnis_status(self.conn, self.dk, True, False)
        html, _neu = self._konflikt(daten)
        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", html)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"]), (1, 0))

    def test_altes_formular_mit_offener_eingabe_ersetzt_nur_den_gezeigten_stand(self):
        """gezeigt_*: nach einem Konflikt in der alten Version noch einmal gespeichert."""
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        daten = {**self._altes_formular(), f"geladen_suche_{self.F}": "", f"geladen_anzeige_{self.F}": "",
                 f"gezeigt_{self.F}": "33,32"}
        self._eintragen(daten, self.F, "40", "20")
        self.assertEqual(self.client.post(self.pfad, data=daten).status_code, 302)
        self.assertEqual(self._punkte(self.F), (40, 20))
        self._eintragen(daten, self.F, "41", "21")
        self._konflikt(daten)  # gezeigt war 33/32, gespeichert ist 40/20
        self.assertEqual(self._punkte(self.F), (40, 20))

    def test_ohne_geladenen_status_bleibt_der_status_unberuehrt(self):
        """Gebaute Anfragen: auch mit mitgeschicktem Status, mit gemischten Namen und ganz ohne Felder."""
        alt = {n: w for n, w in self._altes_formular().items() if n not in ("geladen_status", "dq", "dq_grund", "abbruch")}
        for dq in (False, True):
            for zusatz in ({"dq": "1"}, {"abbruch": "krankheit"}, {f"dq_{self.dk}": ""}, {f"dq_{self.dk}": "1"}):
                with self.subTest(dq=dq, zusatz=zusatz):
                    db.setze_ergebnis_status(self.conn, self.dk, dq, False)
                    self.assertEqual(self.client.post(self.pfad, data={**alt, **zusatz}).status_code, 302)
                    ergebnis = db.get_ergebnis(self.conn, self.dk)
                    self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"]), (int(dq), 0))
                with self.subTest(dq=dq, zusatz=zusatz, namen="heutige"):
                    db.setze_ergebnis_status(self.conn, self.dk, dq, False)
                    heute = {f"{n.removesuffix(f'_{self.dk}')}_{self.dk}": w for n, w in zusatz.items()}
                    self.assertEqual(self.client.post(self.pfad, data={f"dq_grund_{self.dk}": "", **heute}).status_code, 302)
                    ergebnis = db.get_ergebnis(self.conn, self.dk)
                    self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"]), (int(dq), 0))
        self.client.post(self.pfad, data={})
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["disqualifiziert"], 1)
        # Auf dem Weg über die Anmeldung wird kein Status erfunden.
        for felder in ({f"suche_{self.T}_{self.dk}": "41"}, {f"suche_{self.T}": "41"}):
            self.assertNotIn(f"dq_{self.dk}", app_web_regeln._einzelseite_altes_formular(MultiDict(felder), self.dk, [self.T]))

    def test_fremde_punkte_waehrend_des_speicherns_sind_ein_konflikt(self):
        """Jemand speichert zwischen Status und Punkten desselben Speicherns (Seite je Teilnehmer und Bogen)."""
        echt = app_web_ablauf._status_einheiten_schreiben

        def dazwischen(*args, **kwargs):
            ergebnis = echt(*args, **kwargs)
            db.eintragen_ergebnis(self.conn, self.dk, self.T, 55, 35)
            return ergebnis

        for pfad in (self.pfad, f"/bewertungsbogen/{self.dk}/{self.T}"):
            with self.subTest(pfad=pfad):
                db.eintragen_ergebnis(self.conn, self.dk, self.T, None, None)
                daten = {**_FormularLeser_daten(self.client.get(pfad).data.decode()),
                         f"suche_{self.T}_{self.dk}": "40", f"anzeige_{self.T}_{self.dk}": "20"}
                with patch_web("_status_einheiten_schreiben", side_effect=dazwischen):
                    antwort = self.client.post(pfad, data=daten)
                self.assertEqual(antwort.status_code, 200)
                self.assertIn("(aktuell Suche/Anzeige: 55/35) - deine Eingabe 40/20 wurde nicht gespeichert.", antwort.data.decode())
                self.assertEqual(self._punkte(self.T), (55, 35))

    def test_alte_eingaben_ueberstehen_die_anmeldung(self):
        daten = self._altes_formular()
        self._eintragen(daten, self.T, "51", "30")
        antwort = app_web.app.test_client().post(self.pfad, data=daten, headers={"Origin": "http://localhost"})
        self.assertEqual(antwort.status_code, 403)
        html = antwort.data.decode()
        self.assertIn("Trümmerfeld, Suche", html)
        self.assertIn('name="eingaben"', html)
        # In der alten Version verpackt, nach dem Update ausgepackt
        felder = [(n, w) for n, w in daten.items() if n != "csrf_token"]
        eingaben = app_web_regeln._eingaben_ausgepackt(
            {"ansicht": "ergebnis_erfassen", "teile": {"teilnehmer_id": self.dk}, "felder": felder, "zeilen": {}})
        self.assertEqual(eingaben.werte, [("Trümmerfeld, Suche", "51"), ("Trümmerfeld, Anzeige", "30")])


def _leerraum_einfach(text: str) -> str:
    """Jeder Leerraum (Zeilenumbrüche der Templates) als ein Leerzeichen, für Vergleiche ganzer Sätze."""
    return re.sub(r"\s+", " ", text)


class _WebUxBasis(_AppWebTestBasis):
    """UX-Test Web 25.12.2026, zweite Runde: ein Dreikampf (LK 2), ein Einzelstart und ein zweiter Hund ab der neuen PO."""

    T, F, B = db.ALLE_DISZIPLINEN
    HF, SOZIAL = "fehlverhalten_hf", "sozialvertraeglichkeit"

    def setUp(self):
        super().setUp()
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        self.dk = self._start("Probe", "Bello", 7, stufe=2)
        self.ed = self._start("Muster", "Rex", 8, self.F)
        self.ed_zweit = self._start("Muster", "Rex", 9, self.T)
        self.zweithund = self._start("Muster", "Bea", 10, self.F)
        self._anmelden()

    def _start(self, name, hund, nr, disziplin=None, stufe=1) -> int:
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=name, vorname="Kim", rufname_hund=hund, art="ED" if disziplin else "DK", stufe=stufe,
            disziplin=disziplin, startnummer=nr))

    def _html(self, pfad, client=None) -> str:
        antwort = (client or self.client).get(pfad, follow_redirects=True)
        self.assertEqual(antwort.status_code, 200)
        return antwort.data.decode()

    def _senden(self, pfad, **eingaben) -> str:
        """Schickt das Formular der Seite mit geänderten Eingaben ab und liefert die Folgeseite."""
        daten = {**_FormularLeser_daten(self._html(pfad)), **eingaben}
        return self.client.post(pfad, data=daten, follow_redirects=True).data.decode()

    def _bogen(self, tid, disziplin) -> str:
        return f"/bewertungsbogen/{tid}/{quote(disziplin)}"

    def _stand(self) -> str:
        """Alles, was Speichern ändern könnte."""
        return "\n".join(str([tuple(z) for z in self.conn.execute(f"SELECT * FROM {tabelle}").fetchall()])
                         for tabelle in ("teilnehmer", "ergebnisse", "web_aenderungen"))


class TestAbgelaufeneAnmeldung(_WebUxBasis):
    """Speichern mit abgelaufener Anmeldung: Die Anmeldeseite nennt die eigenen Eingaben und führt nach der Anmeldung
    zu ihnen zurück; gespeichert wird dabei nichts."""

    NOTIZ = "Hund <b>zeigt</b> ruhig an.\nZweite Zeile"

    def _abgelaufen(self, pfad, kopf=None, **eingaben):
        """(neuer Client, Antwort): das vorher geladene Formular ohne gültige Anmeldung abgeschickt."""
        daten = {**_FormularLeser_daten(self._html(pfad)), **eingaben}
        client = app_web.app.test_client()
        return client, client.post(pfad, data=daten, headers={"Origin": "http://localhost"} if kopf is None else kopf)

    def _anmelden_mit(self, client, html, passwort=_ADMIN_PASSWORT):
        return client.post("/", data={**_FormularLeser_daten(html), "benutzername": _ADMIN_NAME, "passwort": passwort})

    def _faelle(self):
        einzel, bogen = f"/teilnehmer/{self.dk}", self._bogen(self.dk, self.T)
        return [
            (einzel, {f"suche_{self.T}_{self.dk}": "51", f"anzeige_{self.T}_{self.dk}": "0", f"abbruch_{self.dk}": "krankheit"},
             ("Trümmerfeld, Suche", "51", "Abbruch")),
            (bogen + "?von=teilnehmer", {f"suche_{self.T}_{self.dk}": "52", f"anzeige_{self.T}_{self.dk}": "30",
                                          f"notiz_{self.dk}": self.NOTIZ,f"position_{self.dk}": "9"},
             ("Trümmerfeld, Suche", "52", "Hund &lt;b&gt;zeigt&lt;/b&gt; ruhig an.\nZweite Zeile", "Position des Gegenstands")),
            ("/ergebnisse?q=probe", {f"suche_{self.F}_{self.dk}": "53", f"anzeige_{self.F}_{self.dk}": "30", f"dq_{self.dk}": "1", f"dq_grund_{self.dk}": self.SOZIAL},
             ("Zeile 1: Flächensuche, Suche", "53", "Zeile 1: Disqualifiziert", "ja, ")),
        ]

    def test_eingaben_ueberstehen_die_anmeldung(self):
        for pfad, eingaben, texte in self._faelle():
            with self.subTest(pfad):
                vorher = self._stand()
                client, antwort = self._abgelaufen(pfad, **eingaben)
                html = antwort.data.decode()
                self.assertEqual(antwort.status_code, 403)
                self.assertIn("Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert.", html)
                for text in texte:
                    self.assertIn(text, html)
                for fremd in ("Probe", "Bello", "Testverein", "06.03.2027"):  # nichts aus der Datenbank
                    self.assertNotIn(fremd, html)
                # Nichts davon im Sitzungs-Cookie.
                with client.session_transaction() as sitzung:
                    self.assertLessEqual(set(sitzung), {"csrf_token"})
                # Falsches Passwort: die Eingaben sind weiter da.
                html = self._anmelden_mit(client, html, "falsch").data.decode()
                self.assertIn("Benutzername oder Passwort falsch.", html)
                self.assertIn(texte[1], html)
                self.assertEqual(self._stand(), vorher)

                antwort = self._anmelden_mit(client, html)
                self.assertEqual(antwort.status_code, 200)
                html = antwort.data.decode()
                self.assertIn("Eingaben von vor der Anmeldung", html)
                self.assertIn("Nicht deine?", html)
                self.assertLess(html.index(">Ohne diese Eingaben weiter</a>"), html.index(texte[0]))  # vor der langen Liste
                ziel = re.search(r'<form method="post" action="(/(?:teilnehmer|bewertungsbogen|ergebnisse)[^"]*)"', html).group(1)
                self.assertEqual(unquote(ziel), unquote(pfad))  # mit Suchfilter, auch nach dem falschen Passwort
                antwort = client.post(ziel, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"})
                self.assertEqual(antwort.status_code, 200)
                html = antwort.data.decode()
                self.assertIn("Die Eingaben von vor der Anmeldung stehen wieder da. Es ist noch nichts gespeichert", html)
                self.assertEqual(self._stand(), vorher)  # auch die Rückkehr speichert nichts
                felder = _FormularLeser_daten(html)
                self.assertEqual({k: felder.get(k) for k in eingaben}, eingaben)

    def test_suchfilter_geht_neben_den_signierten_eingaben_mit(self):
        filter_ = {"lk": "LK 1 <ED>", "nr": "7", "q": "Probe & Co"}
        client, antwort = self._abgelaufen("/ergebnisse", **{f"suche_{self.F}_{self.dk}": "53"})
        self.assertNotIn('name="filter_', antwort.data.decode())
        daten = {**_FormularLeser_daten(self._html("/ergebnisse")), f"suche_{self.F}_{self.dk}": "53"}
        client = app_web.app.test_client()
        antwort = client.post("/ergebnisse", query_string={**filter_, "fremd": "x"}, data=daten, headers={"Origin": "http://localhost"})
        felder = _FormularLeser_daten(antwort.data.decode())
        self.assertEqual({k: v for k, v in felder.items() if k.startswith("filter_")},
                         {f"filter_{k}": v for k, v in filter_.items()})
        self.assertEqual(self._verpackt(antwort.data.decode())["filter"], {})
        html = client.post("/", data={**felder, "filter_q": "Probe & Co" + "x" * 500, "filter_ansicht": "x",
                                      "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT}).data.decode()
        ziel = urlsplit(unescape(re.search(r'<form method="post" action="(/ergebnisse[^"]*)"', html)[1]))
        self.assertEqual((ziel.netloc, ziel.path), ("", "/ergebnisse"))
        self.assertEqual(parse_qs(ziel.query), {"lk": [filter_["lk"]], "nr": ["7"], "q": [("Probe & Co" + "x" * 500)[:80]]})

    def test_danach_speichert_erst_der_knopf(self):
        pfad = self._bogen(self.dk, self.T)
        client, antwort = self._abgelaufen(pfad, **{f"suche_{self.T}_{self.dk}": "52", f"anzeige_{self.T}_{self.dk}": "31"})
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        html = client.post(pfad, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()
        self.assertIsNone((db.get_ergebnis(self.conn, self.dk) or {}).get("suche_truemmerfeld"))
        self.assertEqual(client.post(pfad, data=_FormularLeser_daten(html)).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.dk)["suche_truemmerfeld"], 52)

    def test_fremde_aenderung_in_der_zwischenzeit_bleibt_ein_konflikt(self):
        pfad = f"/teilnehmer/{self.ed}"
        client, antwort = self._abgelaufen(pfad, **{f"suche_{self.F}": "52", f"anzeige_{self.F}": "31"})
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 40, 20)
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        html = client.post(pfad, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()
        html = client.post(pfad, data=_FormularLeser_daten(html)).data.decode()
        self.assertIn("wurde inzwischen von jemand anderem geändert", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 40)

    def test_termin_der_eingaben_gilt_weiter(self):
        """Zurück führt es nur zum Termin der Eingaben; gibt es ihn nicht mehr, stehen sie zum Abschreiben da."""
        pfad = f"/teilnehmer/{self.ed}"
        faelle = [([_termin_info("termin_zwei", id=2)], self._abgelaufen(pfad, **{f"suche_{self.F}": "52"})),
                  ([_termin_info(_TEST_SCHEMA, lesbar=False)], self._abgelaufen(pfad, **{f"suche_{self.F}": "52"}))]
        for self.termine, (client, antwort) in faelle:
            html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
            self.assertIn("nicht mehr veröffentlicht", html)
            self.assertIn("52", html)
            self.assertNotIn(f'action="{pfad}"', html)

    def test_ohne_gueltige_angaben_normale_anmeldung(self):
        pfad = f"/teilnehmer/{self.ed}"
        client, antwort = self._abgelaufen(pfad, **{f"suche_{self.F}": "52"})
        gueltig = _FormularLeser_daten(antwort.data.decode())["eingaben"]
        for eingaben in ("", "kaputt", gueltig[:-3] + "abc", "x" * 300_000):
            antwort = client.post("/", data={"benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT, "eingaben": eingaben})
            self.assertEqual((antwort.status_code, antwort.headers["Location"]), (302, "/termin-waehlen"), eingaben[:10])
            client.post("/logout")
        with patch("time.time", return_value=time.time() + 13 * 3600):  # älter als eine Sitzung
            antwort = client.post("/", data={"benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT, "eingaben": gueltig})
        self.assertEqual(antwort.status_code, 302)

    def test_nur_eigene_seiten_zeigen_die_werte(self):
        for kopf in ({}, {"Origin": "https://example.org"}, {"Origin": "null"}, {"Sec-Fetch-Site": "cross-site", "Origin": "http://localhost"}):
            with self.subTest(kopf):
                _client, antwort = self._abgelaufen(f"/teilnehmer/{self.ed}", kopf, **{f"suche_{self.F}": "5277"})
                self.assertEqual(antwort.status_code, 403)
                self.assertNotIn("5277", antwort.data.decode())
                self.assertNotIn('name="eingaben"', antwort.data.decode())

    def test_menge_ist_begrenzt(self):
        for nr in range(11, 71):
            self._start(f"Weitere{nr}", "Hund", nr, self.F)
        eingaben = {f"suche_{self.F}_{t['id']}": "41" for t in db.list_teilnehmer(self.conn) if t["disziplin"] == self.F}
        _client, antwort = self._abgelaufen("/ergebnisse", **eingaben)
        html = antwort.data.decode()
        self.assertEqual(html.count("<dd>41</dd>"), 40)
        self.assertIn(f"… und {len(eingaben) - 40} weitere Angaben.", html)
        with patch_web("_EINGABEN_MAX_ZEICHEN", 100):  # zu viel: nur die Liste
            _client, antwort = self._abgelaufen("/ergebnisse", **eingaben)
        self.assertIn("Notiere dir die Eingaben", antwort.data.decode())
        self.assertNotIn('name="eingaben"', antwort.data.decode())

    def test_ohne_geaenderte_werte_und_auf_anderen_seiten_nur_der_hinweis(self):
        for pfad, daten in ((f"/teilnehmer/{self.ed}", {}), ("/admin/benutzer", {"benutzername": "geheim", "passwort": "geheim123"})):
            _client, antwort = self._abgelaufen(pfad, **daten)
            self.assertEqual(antwort.status_code, 403)
            self.assertNotIn('name="eingaben"', antwort.data.decode())
            self.assertNotIn("geheim", antwort.data.decode())

    def test_veraltete_seite_nennt_die_eingaben(self):
        """Noch angemeldet, aber das Formular stammt aus einer früheren Sitzung."""
        daten = {**_FormularLeser_daten(self._html(f"/teilnehmer/{self.ed}")), f"suche_{self.F}": "52", "csrf_token": "alt"}
        antwort = self.client.post(f"/teilnehmer/{self.ed}", data=daten, headers={"Origin": "http://localhost"})
        html = antwort.data.decode()
        self.assertEqual(antwort.status_code, 403)
        self.assertIn("Diese Seite war veraltet. Es wurde nichts gespeichert.", html)
        self.assertIn("Flächensuche, Suche", html)
        self.assertIn("<dd>52</dd>", html)

    def test_grosse_tabelle_uebersteht_die_anmeldung(self):
        """150 Starts, über 1000 Felder: Das versteckte Feld der Anmeldeseite reicht dafür."""
        for nr in range(11, 161):
            self._start(f"Weitere{nr}", "Hund", nr)
        eingaben = {f"{art}_{d}_{t['id']}": "33" for t in db.list_teilnehmer(self.conn) if t["art"] == "DK"
                    for d in db.ALLE_DISZIPLINEN for art in ("suche", "anzeige")}
        client, antwort = self._abgelaufen("/ergebnisse", **eingaben)
        felder = _FormularLeser_daten(antwort.data.decode())
        self.assertGreater(len(eingaben), 900)
        self.assertLess(len(felder["eingaben"]), 50_000)
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        zurueck = _FormularLeser_daten(html)
        self.assertEqual({k: zurueck.get(k) for k in eingaben}, eingaben)


    # --- Robuster bei großen und fehlerhaften Anfragen --------------------------------------------------

    def _verpackt(self, html) -> dict:
        return app_web_ablauf._eingaben_auspacken(_FormularLeser_daten(html)["eingaben"])

    def test_nur_geaenderte_felder_gehen_mit(self):
        db.setze_notiz(self.conn, self.dk, self.T, "Gespeicherte Notiz")
        db.setze_skizze(self.conn, self.dk, self.T, 4)
        pfad = self._bogen(self.dk, self.T)
        client, antwort = self._abgelaufen(pfad + "?von=liste&q=probe&nr=7", unbekannt="x" * 1000, weiter="naechster",
                                           **{f"suche_{self.T}_{self.dk}": "52"})
        daten = self._verpackt(antwort.data.decode())
        self.assertEqual({name for name, _ in daten["felder"]}, {
            "termin", f"geladen_{self.dk}", f"suche_{self.T}_{self.dk}", f"anzeige_{self.T}_{self.dk}", f"dq_grund_{self.dk}",
            f"abbruch_{self.dk}"})
        self.assertEqual(daten["filter"], {"von": "liste"})
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        html = client.post(pfad, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()
        # Was nicht mitging, zeigt der Bogen aus dem Gespeicherten; Speichern lässt es stehen.
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[f"notiz_{self.dk}"], neu[f"geladen_notiz_{self.dk}"], neu[f"position_{self.dk}"]),
                         ("Gespeicherte Notiz", "Gespeicherte Notiz", "4"))
        self.assertEqual(client.post(pfad, data={**neu, f"anzeige_{self.T}_{self.dk}": "31"}).status_code, 302)
        ergebnis = db.get_ergebnis(self.conn, self.dk)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis[db.NOTIZ_SPALTEN[self.T]], ergebnis["position_truemmerfeld"]),
                         (52, "Gespeicherte Notiz", 4))

    def test_tabelle_nimmt_nur_geaenderte_zeilen_mit_und_behaelt_ihre_nummer(self):
        db.setze_ergebnis_status(self.conn, self.ed_zweit, True, False, dq_grund=self.HF, weitergeben=False)
        client, antwort = self._abgelaufen("/ergebnisse", **{f"suche_{self.T}_{self.ed_zweit}": "53"})
        self.assertIn("Zeile 3: Trümmerfeld, Suche", antwort.data.decode())
        self.assertEqual({n.rpartition("_")[2] for n, _ in self._verpackt(antwort.data.decode())["felder"]}, {"termin", str(self.ed_zweit)})
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        self.assertIn("Zeile 3: Trümmerfeld, Suche", html)
        neu = _FormularLeser_daten(client.post("/ergebnisse", data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode())
        self.assertEqual((neu[f"dq_{self.ed_zweit}"], neu[f"suche_{self.T}_{self.ed_zweit}"]), ("1", "53"))  # DQ bleibt angehakt
        self.assertIn(f"geladen_{self.ed}", neu)

    def test_zahl_der_weiteren_angaben_steht_auch_nach_der_anmeldung(self):
        for nr in range(11, 71):
            self._start(f"Weitere{nr}", "Hund", nr, self.F)
        eingaben = {f"suche_{self.F}_{t['id']}": "41" for t in db.list_teilnehmer(self.conn) if t["disziplin"] == self.F}
        client, antwort = self._abgelaufen("/ergebnisse", **eingaben)
        html = self._anmelden_mit(client, antwort.data.decode()).data.decode()
        self.assertIn(f"… und {len(eingaben) - 40} weitere Angaben.", html)
        # Auch angemeldet mit einem Formular aus einer früheren Sitzung.
        daten = {**_FormularLeser_daten(self._html("/ergebnisse")), **eingaben, "csrf_token": "alt"}
        html = self.client.post("/ergebnisse", data=daten, headers={"Origin": "http://localhost"}).data.decode()
        self.assertIn(f"… und {len(eingaben) - 40} weitere Angaben.", html)

    def test_viele_felder(self):
        vergleiche = Counter()

        class Zahl(int):
            __hash__ = int.__hash__

            def __eq__(self, anderes):
                vergleiche["eq"] += 1
                return int(self) == int(anderes)

        formular = MultiDict([(f"geladen_{nr}", "") for nr in range(30_000)] + [("geladen_007", "")])
        with patch.object(app_web_regeln, "int", Zahl, create=True):
            ids = app_web_regeln._zeilen_ids_aus_formular(formular)
        self.assertEqual((len(ids), ids[:3]), (30_000, [0, 1, 2]))
        self.assertLess(vergleiche["eq"], 100_000)

    def test_zu_grosses_formular_ohne_anmeldung_wird_nicht_ausgewertet(self):
        def senden(koerper):
            with patch_web("_eingaben_lesen", wraps=app_web_regeln._eingaben_lesen) as lesen:
                antwort = app_web.app.test_client().post("/ergebnisse", data=koerper, headers={"Origin": "http://localhost"},
                                                         content_type="application/x-www-form-urlencoded")
            self.assertEqual(antwort.status_code, 403)
            self.assertIn("Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert.", antwort.data.decode())
            return lesen.call_count, 'name="eingaben"' in antwort.data.decode()

        zeile = f"geladen_{self.ed}=,|0|&suche_{quote(self.F)}_{self.ed}=52"
        self.assertEqual(senden(zeile), (1, True))
        self.assertEqual(senden(zeile + "".join(f"&geladen_{nr}=" for nr in range(1000, 31_000))), (0, False))  # zu viele Felder
        self.assertEqual(senden(zeile + "&x=1" * 10_001), (0, False))  # auch gleichnamige zählen
        with patch_web("_felder_weiterreichen", side_effect=AssertionError):
            self.assertEqual(senden(zeile + "&x=" + "A" * 600_000), (0, False))  # zu groß

    def test_grosse_unbekannte_felder_gehen_nicht_mit(self):
        client, antwort = self._abgelaufen(f"/teilnehmer/{self.ed}", **{f"suche_{self.F}": "52", "x": "A" * 400_000})
        self.assertLess(len(antwort.data), 60_000)
        with patch_web("URLSafeTimedSerializer", side_effect=AssertionError):  # vor dem Verpacken gemessen
            _client, antwort = self._abgelaufen(f"/teilnehmer/{self.ed}", **{f"suche_{self.F}": "5" * 300_000})
        self.assertEqual(antwort.status_code, 403)
        self.assertNotIn('name="eingaben"', antwort.data.decode())

    def test_ungueltige_herkunft_ist_keine_eigene_seite(self):
        for herkunft in ("http://[x", "http://[::1", "//[", "http://[::1]:x"):
            with self.subTest(herkunft):
                _client, antwort = self._abgelaufen(f"/teilnehmer/{self.ed}", {"Origin": herkunft}, **{f"suche_{self.F}": "5277"})
                self.assertEqual(antwort.status_code, 403)
                self.assertNotIn("5277", antwort.data.decode())

    def test_fehlerseite_scheitert_nie(self):
        daten = {**_FormularLeser_daten(self._html(f"/teilnehmer/{self.ed}")), f"suche_{self.F}": "52", "csrf_token": "alt"}
        with patch_web("render_template", side_effect=RuntimeError("intern")), self.assertLogs(app_web.app.logger, "ERROR"):
            for antwort, code, text in (
                    (self.client.get("/gibt-es-nicht"), 404, "Diese Seite gibt es nicht"),
                    (self.client.post(f"/teilnehmer/{self.ed}", data=daten, headers={"Origin": "http://localhost"}), 403, "Kein Zugriff")):
                self.assertEqual(antwort.status_code, code)
                self.assertIn(text, antwort.data.decode())
                self.assertNotIn("intern", antwort.data.decode())
        with patch.dict(app_web.app.config, {"PROPAGATE_EXCEPTIONS": False, "TESTING": False}), \
                patch_web("render_template", side_effect=RuntimeError("intern")), self.assertLogs(app_web.app.logger, "ERROR"):
            antwort = self.client.get("/teilnehmer")
        self.assertEqual(antwort.status_code, 500)
        self.assertIn("Fehler im Programm", antwort.data.decode())
        # Die Liste der Eingaben gehört nur zur Seite mit Code 403.
        with patch.dict(app_web.app.config, {"PROPAGATE_EXCEPTIONS": False, "TESTING": False}), \
                patch_web("_anfrage_von_eigener_seite", side_effect=RuntimeError) as pruefen, \
                self.assertLogs(app_web.app.logger, "ERROR"):
            antwort = self.client.post(f"/teilnehmer/{self.ed}", data=daten)
        self.assertEqual((antwort.status_code, pruefen.call_count), (403, 1))


class TestWebUxRunde2(_WebUxBasis):
    # --- Bogen: abgelehnte Notiz und Skizze -----------------------------------------------------------

    def test_eigene_notiz_bleibt_nach_konflikt_im_feld(self):
        pfad, feld = self._bogen(self.ed, self.F), f"notiz_{self.ed}"
        daten = _FormularLeser_daten(self._html(pfad))
        fremd = "Text <von> A\n" + "und " * 60
        db.setze_notiz(self.conn, self.ed, self.F, fremd)
        eigene = "Eigener Text <mit> Zeichen\n" + "lang " * 60
        html = self.client.post(pfad, data={**daten, feld: eigene, "weiter": "naechster"}).data.decode()
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[feld], neu[f"gezeigt_{feld}"]), (eigene.strip(), fremd.strip()))
        kasten = html.split('id="gespeicherte-notiz"')[1].split("<textarea")[0]
        self.assertIn(fremd.strip().replace("<", "&lt;").replace(">", "&gt;"), kasten)
        self.assertIn('<a href="#gespeicherte-notiz">', html)
        self.assertIn("(aktuell: „Text &lt;von&gt; A und ", html)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], fremd.strip())
        # Erst das bewusste erneute Speichern ersetzt sie.
        self.assertEqual(self.client.post(pfad, data=neu).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]], eigene.strip())

    def test_fremd_geloeschte_notiz_ist_ein_konflikt(self):
        db.setze_notiz(self.conn, self.ed, self.F, "alt")
        pfad, feld = self._bogen(self.ed, self.F), f"notiz_{self.ed}"
        daten = _FormularLeser_daten(self._html(pfad))
        db.setze_notiz(self.conn, self.ed, self.F, "")
        html = self.client.post(pfad, data={**daten, feld: "alt und neu"}).data.decode()
        self.assertIn("(aktuell: leer) - deine Notiz wurde nicht gespeichert.", html)
        self.assertIn("Gespeichert: keine Notiz.", html)
        self.assertNotIn('"gespeicherte-notiz"', html)
        self.assertEqual(_FormularLeser_daten(html)[feld], "alt und neu")

    def test_tabelle_behaelt_nur_die_eingaben_mit_konflikt(self):
        daten = _FormularLeser_daten(self._html("/ergebnisse?q=Muster"))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        db.setze_ergebnis_status(self.conn, self.zweithund, False, True, abbruch_grund="krankheit")
        s, a = f"suche_{self.F}_", f"anzeige_{self.F}_"
        daten.update({f"{s}{self.ed}": "50", f"{a}{self.ed}": "30", f"{s}{self.zweithund}": "52", f"{a}{self.zweithund}": "32",
                      f"abbruch_{self.zweithund}": "ungehorsam", f"suche_{self.T}_{self.ed_zweit}": "53",
                      f"anzeige_{self.T}_{self.ed_zweit}": "33"})
        html = self.client.post("/ergebnisse?q=Muster", data=daten).data.decode()
        zeile = {tid: html.split(f'id="zeile-{tid}"')[1].split("</tr>")[0] for tid in (self.ed, self.ed_zweit, self.zweithund)}
        self.assertEqual([zeile[t].count("Eingabe nicht gespeichert") for t in zeile], [1, 0, 1])
        self.assertEqual([len(re.findall(r'<td class="[^"]*offen"', zeile[t])) for t in zeile], [2, 0, 2])
        self.assertIn(">gespeichert</span>", zeile[self.ed])  # der Status ist der gespeicherte Stand
        self.assertIn("Muster, Rex (nicht gespeichert)", zeile[self.ed])
        self.assertIn('Eingaben verwerfen: <a href="/ergebnisse?q=Muster">', html)
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[f"{s}{self.ed}"], neu[f"gezeigt_{self.ed}"]), ("50", "41,21||"))
        self.assertEqual((neu[f"abbruch_{self.zweithund}"], neu[f"geladen_{self.zweithund}"], neu[f"gezeigt_{self.zweithund}"]),
                         ("ungehorsam", "52,32|0|", "|0|krankheit"))
        self.assertEqual(db.get_ergebnis(self.conn, self.ed_zweit)["suche_truemmerfeld"], 53)
        self.assertEqual(db.get_ergebnis(self.conn, self.zweithund)["suche_flaechensuche"], 52)
        # Verlassen ohne Speichern lässt den anderen Stand, erneutes Speichern ersetzt ihn nur mit Haken je Zeile.
        self.assertEqual(_FormularLeser_daten(self._html("/ergebnisse"))[f"{s}{self.ed}"], "41")
        self.assertEqual(self.client.post("/ergebnisse?q=Muster", data=neu).status_code, 200)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 41)
        self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, self.zweithund)), "krankheit")
        haken = {f"uebernehmen_{tid}": "1" for tid in (self.ed, self.zweithund)}
        self.assertEqual(self.client.post("/ergebnisse?q=Muster", data={**neu, **haken}).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["suche_flaechensuche"], 50)
        self.assertEqual(db.abbruch_code(db.get_ergebnis(self.conn, self.zweithund)), "ungehorsam")

    def test_tabelle_zeigt_die_konfliktzeile_auch_ausserhalb_des_filters(self):
        daten = _FormularLeser_daten(self._html("/ergebnisse?nr=8"))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        self.conn.execute("UPDATE teilnehmer SET startnummer = 88 WHERE id = ?", (self.ed,))
        self.conn.commit()
        daten.update({f"suche_{self.F}_{self.ed}": "50", f"anzeige_{self.F}_{self.ed}": "30"})
        html = self.client.post("/ergebnisse?nr=8", data=daten).data.decode()
        self.assertEqual(_FormularLeser_daten(html)[f"suche_{self.F}_{self.ed}"], "50")
        self.assertIn(f'<a href="#zeile-{self.ed}">Start-Nr. 88</a>', html)

    def _status(self, tid) -> tuple:
        ergebnis = db.get_ergebnis(self.conn, tid)
        return bool(ergebnis["disqualifiziert"]), db.dq_code(ergebnis) or "", app_web_regeln._abbruch_code(ergebnis)

    def test_fremd_geaenderte_disqualifikation_endet_nur_angekuendigt(self):
        """Die eigene Rücknahme ersetzt eine fremde Änderung nicht. Fällt sie als Folge der Rücknahme an einem anderen
        Start weg, nennt die Bestätigungsseite den Start vorher."""
        for auch_zweithund in (False, True):
            with self.subTest(auch_zweithund=auch_zweithund):
                db.setze_ergebnis_status(self.conn, self.zweithund, True, False, dq_grund=self.HF, weitergeben=False)
                db.setze_ergebnis_status(self.conn, self.ed_zweit, True, False, weitergeben=False)
                daten = _FormularLeser_daten(self._html("/ergebnisse"))
                frei = [self.ed_zweit] + [self.zweithund] * auch_zweithund
                for tid in frei:
                    del daten[f"dq_{tid}"]
                    daten[f"dq_grund_{tid}"] = ""
                daten[f"abbruch_{self.ed_zweit}"] = "krankheit"
                fremd = (True, self.HF, "krankheit")
                db.setze_ergebnis_status(self.conn, self.ed_zweit, True, True, abbruch_grund="krankheit", dq_grund=self.HF, weitergeben=False)
                html = self.client.post("/ergebnisse", data=daten).data.decode()
                self.assertEqual(self._status(self.ed_zweit), fremd)
                if not auch_zweithund:
                    self.assertIn("(aktuell: ", html)
                    self.assertNotIn('name="dq_kennung"', html)
                    continue
                self.assertRegex(html, r"wird zurückgenommen</h2>\s*<ul>\s*<li>Start-Nr\. 9,")
                self.client.post("/ergebnisse", data=_FormularLeser_daten(html))
                self.assertEqual((self._status(self.ed_zweit), self._status(self.zweithund)),
                                 ((False, "", "krankheit"), (False, "", "")))

    def test_angekuendigtes_ende_ist_kein_konflikt_anderes_schon(self):
        """Rücknahme, die laut Bestätigungsseite als „Unsportliches Verhalten“ endet: Steht inzwischen genau das da, ist
        nichts mehr zu melden, sonst ist es ein Konflikt."""
        pfad = self._bogen(self.ed, self.F)
        for grund, code in ((self.HF, 302), (self.SOZIAL, 200)):
            with self.subTest(grund):
                db.setze_ergebnis_status(self.conn, self.zweithund, True, False, dq_grund=self.HF, weitergeben=False)
                db.setze_ergebnis_status(self.conn, self.ed, True, False, weitergeben=False)
                daten = _FormularLeser_daten(self._html(pfad))
                del daten[f"dq_{self.ed}"]
                html = self.client.post(pfad, data=daten).data.decode()
                self.assertIn("Unsportliches Verhalten des Hundeführers – <strong>anders als eingegeben</strong>", html)
                db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund=grund, weitergeben=False)
                antwort = self.client.post(pfad, data=_FormularLeser_daten(html))
                self.assertEqual((antwort.status_code, self._status(self.ed)), (code, (True, grund, "")))
                if code == 200:
                    self.assertIn("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert", antwort.data.decode())

    def test_konfliktmeldung_auf_allen_drei_seiten_gleich_aufgebaut(self):
        """Wer und was, Wert des anderen, eigene Eingabe, was zu tun ist."""
        zurueck = "Erneutes Speichern ersetzt damit den aktuellen Stand. Soll er bleiben: ohne Speichern zurück zur "
        for pfad, zusatz, weiter in ((f"/teilnehmer/{self.ed}", f"_{self.ed}", zurueck + "Teilnehmerliste."),
                                     (self._bogen(self.ed, self.F), f"_{self.ed}", zurueck + "Tabelle."),
                                     (self._bogen(self.ed, self.F) + "?von=liste", f"_{self.ed}", zurueck + "Teilnehmerliste."),
                                     ("/ergebnisse", f"_{self.ed}", "Haken „Meinen Wert übernehmen“ setzen und speichern ersetzt "
                                      "den aktuellen Stand; ohne Haken bleibt er. Eingaben verwerfen: Tabelle neu öffnen.")):
            with self.subTest(pfad):
                db.eintragen_ergebnis(self.conn, self.ed, self.F, None, None)
                daten = _FormularLeser_daten(self._html(pfad))
                db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
                html = self.client.post(pfad, data={**daten, f"suche_{self.F}{zusatz}": "50",
                                                    f"anzeige_{self.F}{zusatz}": "30"}).data.decode()
                text = " ".join(re.sub(r"<[^>]+>", "", html).split())
                for satz in ("Flächensuche wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: 41/21) - deine "
                             "Eingabe 50/30 wurde nicht gespeichert.", "Deine nicht gespeicherten Eingaben stehen noch",
                             weiter):
                    self.assertIn(satz, text)

    def test_neben_nicht_gespeicherten_eingaben_steht_nicht_dass_punkte_gespeichert_werden(self):
        for pfad, zusatz in ((f"/teilnehmer/{self.ed}", f"_{self.ed}"), (self._bogen(self.ed, self.F), f"_{self.ed}")):
            with self.subTest(pfad):
                db.setze_ergebnis_status(self.conn, self.ed, False, False)
                daten = {**_FormularLeser_daten(self._html(pfad)), f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.SOZIAL}
                db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
                html = self.client.post(pfad, data=daten).data.decode()
                self.assertIn("Gespeichert: Abbruch: Krankheit", html)
                self.assertNotIn("aber zurzeit nicht gewertet", html)

    def test_abgelehnte_notiz_bleibt_lesbar(self):
        pfad = self._bogen(self.ed, self.F)
        text = "a" * (db.NOTIZ_MAX + 50)
        html = self._senden(pfad, **{f"notiz_{self.ed}": text})
        self.assertIn(text[:db.NOTIZ_MAX], html)
        self.assertIsNone((db.get_ergebnis(self.conn, self.ed) or {}).get(db.NOTIZ_SPALTEN[self.F]))

    def test_konflikt_der_skizze_nennt_die_eigene_angabe(self):
        pfad = self._bogen(self.ed, self.F)
        daten = _FormularLeser_daten(self._html(pfad))
        db.setze_skizze(self.conn, self.ed, self.F, 2)
        html = self.client.post(pfad, data={**daten, f"position_{self.ed}": "9"}).data.decode()
        self.assertIn("deine Angabe (Feld 9, unten rechts) wurde nicht gespeichert", html)
        self.assertIn("(aktuell: Feld 2, oben Mitte)", html)
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[f"position_{self.ed}"], neu[f"gezeigt_skizze_{self.ed}"]), ("9", "2,"))
        self.assertEqual(self.client.post(pfad, data=neu).status_code, 302)
        self.assertEqual(db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"], 9)

    # --- Bogen: Wege nach dem Speichern ----------------------------------------------------------------

    def test_naechste_disziplin_in_der_festen_leiste(self):
        def leiste(tid, disziplin):
            return re.search(r'<div class="daumenleiste.*?</div>', self._html(self._bogen(tid, disziplin)), re.S).group()

        html = leiste(self.dk, self.T)
        self.assertLess(html.index('value="naechster"'), html.index(f'value="disziplin:{self.F}"'))  # Hauptknopf zuerst
        self.assertNotIn(f'value="disziplin:{self.B}"', html)
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 50, 30)  # schon fertig: die nächste offene
        self.assertIn(f'value="disziplin:{self.B}"', leiste(self.dk, self.T))
        self.assertNotIn("disziplin:", leiste(self.ed, self.F))
        for disziplin in (self.F, self.B):  # jede andere Disziplin genau einmal auf der Seite
            self.assertEqual(self._html(self._bogen(self.dk, self.T)).count(f'value="disziplin:{disziplin}"'), 1)

    def test_letzter_start_nennt_offene_ohne_nummer(self):
        self._start("Ohne", "Ajax", None, self.F)
        letzter = self._start("Zuletzt", "Zora", None, self.F)
        self.assertIn("offen (Start-Nr. 7, 8, 10, ohne Nummer).", self._senden(self._bogen(letzter, self.F), weiter="naechster"))
        db.delete_teilnehmer(self.conn, self.dk)
        for tid in (self.ed, self.zweithund):
            db.eintragen_ergebnis(self.conn, tid, self.F, 40, 20)
        self.assertIn("noch 1 Start offen (ohne Nummer).", self._senden(self._bogen(letzter, self.F), weiter="naechster"))

    def test_letzter_start_nennt_offene_davor(self):
        werte = {f"suche_{self.F}_{self.zweithund}": "50", f"anzeige_{self.F}_{self.zweithund}": "30", "weiter": "naechster"}
        pfad = self._bogen(self.zweithund, self.F)
        html = self._senden(pfad, **werte)
        self.assertIn("Das war der letzte Start in dieser Disziplin. Davor sind noch 2 Starts offen (Start-Nr. 7, 8).", html)
        self.assertNotIn("Davor", self._html("/teilnehmer?letzter=1&gespeichert=1"))  # nur einmal
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")  # Abbruch ist erledigt
        self.assertIn("Davor ist noch 1 Start offen (Start-Nr. 7).", self._senden(pfad, weiter="naechster"))
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 50, 30)
        html = self._senden(pfad, weiter="naechster")
        self.assertIn("Das war der letzte Start in dieser Disziplin.", html)
        self.assertNotIn("Davor", html)

    def test_verweis_auf_den_amtlichen_bogen(self):
        pfad = self._bogen(self.ed, self.F)
        self.assertIn("sobald für den Start etwas gespeichert ist", self._html(pfad))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 50, 30)
        ziel = re.search(r'<a href="([^"]+)">Amtlicher Bewertungsbogen als PDF', self._html(pfad)).group(1)
        antwort = self.client.get(ziel.replace("&amp;", "&"))
        self.assertEqual((antwort.status_code, antwort.mimetype), (200, "application/pdf"))
        db.benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        helfer = app_web.app.test_client()
        helfer.post("/", data={"benutzername": "helfer", "passwort": "helferpasswort"}, follow_redirects=True)
        self.assertEqual(helfer.get(ziel.replace("&amp;", "&")).status_code, 200)

    # --- Bestätigungsseite -----------------------------------------------------------------------------

    def _abschnitte(self, html) -> dict[str, str]:
        return dict(re.findall(r'<h2 class="abschnitt">(.*?)</h2>\s*<ul>(.*?)</ul>', html, re.S))

    def _ueberschrift(self, html) -> str:
        return re.search(r"<h1>(.*?)</h1>", html).group(1)

    def test_liste_trennt_sichere_starts_von_der_wahl(self):
        html = self._senden(f"/teilnehmer/{self.ed}", dq="1", dq_grund=self.HF)
        teile = self._abschnitte(html)
        self.assertEqual(set(teile), {"Wird disqualifiziert", "Nur bei „Alle disqualifizieren“ auch"})
        self.assertIn("Start-Nr. 9", teile["Wird disqualifiziert"])
        self.assertNotIn("Bea", teile["Wird disqualifiziert"])
        self.assertIn("Start-Nr. 10", teile["Nur bei „Alle disqualifizieren“ auch"])
        self.assertEqual(self._ueberschrift(html), "Disqualifikation bestätigen")

    def test_ueberschrift_und_knopf_nach_der_eingabe(self):
        # Ein Hund zu zwei Starts und eine Hundeführerin mit zwei Hunden, dazu eine Rücknahme bei einer weiteren Person.
        dritte, dritte_2 = self._start("Dritte", "Max", 11, self.F), self._start("Dritte", "Max", 12, self.T)
        db.setze_status_mehrere(self.conn, {dritte: self.SOZIAL, dritte_2: self.SOZIAL}, weitergeben=False)
        ruecknahme = {f"dq_{dritte}": None, f"dq_grund_{dritte}": ""}
        html = self._senden("/ergebnisse", **ruecknahme)
        self.assertEqual(self._ueberschrift(html), "Rücknahme bestätigen")
        self.assertIn("Alle zurücknehmen", html)
        self.assertNotIn("Wird disqualifiziert", html)
        beides = {**ruecknahme, f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF}
        html = self._senden("/ergebnisse", **beides)
        self.assertEqual(self._ueberschrift(html), "Änderungen bestätigen")
        # Auswahl und Rücknahme zusammen: Der Knopf speichert mehr als die Auswahl.
        self.assertIn(f'name="dq_umfang_{self.ed}" value="alle"', html)
        self.assertIn('<button type="submit">Alles so speichern</button>', html)
        self.assertNotIn("Auswahl übernehmen", html)

    # --- Meldungen und Markierungen --------------------------------------------------------------------

    def test_kurzer_konflikt_auf_der_einzelseite(self):
        pfad = f"/teilnehmer/{self.dk}"
        daten = _FormularLeser_daten(self._html(pfad))
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 33, 32)
        html = self.client.post(pfad, data={**daten, f"suche_{self.F}": "40", f"anzeige_{self.F}": "20",
                                            f"suche_{self.T}": "50", f"anzeige_{self.T}": "30"}).data.decode()
        kasten = html.split('<div class="fehler warnung" role="alert">')[1].split("</div>")[0]
        fett = " ".join(re.sub(r"<[^>]+>", " ", kasten.split('<p class="weiter">')[0]).split())
        self.assertTrue(fett.startswith("Flächensuche wurde inzwischen von jemand anderem geändert"), fett)
        self.assertLess(len(fett), 200)
        self.assertNotIn("karte-erfolg", html.split("<main")[1])
        self.assertNotIn('class="status gespeichert', html.split("<main")[1].split("fehler warnung")[0])

    def test_betroffenes_feld_ist_markiert(self):
        def markiert(html):
            return re.findall(r'<(?:input|select|textarea|fieldset)[^>]*?\bid="([^"]+)"[^>]*aria-invalid="true"', html)

        html = self._senden(f"/teilnehmer/{self.ed}", **{f"suche_{self.F}": "45"})
        ziel, = markiert(html)
        self.assertIn("anzeige", ziel)
        self.assertIn(f'<a href="#{ziel}">', html)
        html = self._senden(f"/teilnehmer/{self.ed}", dq_grund=self.HF)
        self.assertEqual(markiert(html), ["dq"])
        self.assertIn('<a href="#dq">', html)
        self.assertEqual(markiert(self._senden(self._bogen(self.ed, self.F), **{f"suche_{self.F}_{self.ed}": "45"})), ["anzeige"])
        self.assertEqual(markiert(self._senden(self._bogen(self.ed, self.F), **{f"dq_grund_{self.ed}": self.HF})), ["dq"])
        html = self._senden("/ergebnisse", **{f"dq_grund_{self.ed}": self.HF})
        self.assertRegex(html, rf'name="dq_{self.ed}"[^>]*id="feld-{self.ed}"[^>]*aria-invalid="true"')
        self.assertIn(f'<a href="#feld-{self.ed}">', html)
        self.assertEqual(markiert(self._html(f"/teilnehmer/{self.ed}")), [])

    def test_konflikt_der_tabelle_verlinkt_die_zeilen(self):
        daten = _FormularLeser_daten(self._html("/ergebnisse"))
        for tid in (self.ed, self.zweithund):
            db.eintragen_ergebnis(self.conn, tid, self.F, 33, 32)
            daten.update({f"suche_{self.F}_{tid}": "40", f"anzeige_{self.F}_{tid}": "20"})
        html = self.client.post("/ergebnisse", data=daten).data.decode()
        kasten = html.split('id="meldung"')[1].split("</form>")[0].split("<table")[0]
        for tid in (self.ed, self.zweithund):
            self.assertIn(f'href="#zeile-{tid}"', kasten)
            self.assertIn(f'id="zeile-{tid}"', html)

    def test_benutzername_bleibt_nach_einem_fehler_stehen(self):
        client = app_web.app.test_client()
        seiten = []
        for name in (_ADMIN_NAME, "gibt<es>nicht"):
            html = client.post("/", data={"benutzername": name, "passwort": "falsch"}).data.decode()
            self.assertEqual(_FormularLeser_daten(html)["benutzername"], name)
            self.assertEqual(_FormularLeser_daten(html).get("passwort", ""), "")
            seiten.append(html.replace(name.replace("<", "&lt;").replace(">", "&gt;"), "NAME"))
        self.assertEqual(*seiten)  # die Antwort verrät nicht, ob es den Namen gibt
        html = self.client.post("/admin/benutzer", data={
            "benutzername": "neue.leitung", "passwort": "passwort1", "passwort_wiederholung": "passwort2", "rolle": "admin"}).data.decode()
        self.assertEqual({k: _FormularLeser_daten(html).get(k, "") for k in ("benutzername", "rolle", "passwort")},
                         {"benutzername": "neue.leitung", "rolle": "admin", "passwort": ""})
        html = self.client.post("/admin/benutzer", data={
            "benutzername": "neue.leitung", "passwort": "passwort1", "passwort_wiederholung": "passwort1", "rolle": "eintragen"},
            follow_redirects=True).data.decode()
        self.assertEqual(_FormularLeser_daten(html)["benutzername"], "")  # nach dem Anlegen wieder leer

    # --- Termine verwalten -----------------------------------------------------------------------------

    def _zurueckholen(self, verein, datum) -> str:
        return self.client.post(f"/admin/termine/{_TEST_SCHEMA}/zurueckholen", content_type="multipart/form-data",
                                data={"sqlite_datei": TestAppWeb._echte_sqlite_datei_mit_veranstaltung(verein, datum)}).data.decode()

    def test_zurueckholen_ohne_ergebnisse_ist_kein_erfolg(self):
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein", datum="2027-03-06")]
        html = self._zurueckholen(" testverein ", "2027-03-06")
        self.assertRegex(html, r'karte-warnung" role="status">\s*<h2>Keine Ergebnisse übernommen</h2>')
        self.assertNotIn("karte-erfolg", html.split("<main")[1])
        self.assertNotIn("passen nicht zusammen", html)  # Schreibweise zählt nicht
        self.import_bericht = db.ImportBericht(aktualisiert=2, ohne_startnummer_uebersprungen=[], nicht_gefunden=[])
        html = self._zurueckholen("Anderer Verein", "2026-09-19")
        self.assertRegex(html, r'karte-erfolg" role="status">\s*<h2>Ergebnisse zurückgeholt</h2>')
        self.assertIn("Verein in der Datei „Anderer Verein“, im Web „Testverein“; Datum in der Datei „19.09.2026“, im Web „06.03.2027“", html)
        self.assertEqual(len(self.import_aufrufe), 2)  # nur ein Hinweis, keine Sperre
        self.assertNotIn("passen nicht zusammen", self._zurueckholen("", ""))

    def test_zurueckholen_mit_fremder_oder_ungewoehnlicher_datei(self):
        def datei(*befehle, neu=True) -> bytes:
            with tempfile.TemporaryDirectory() as ordner:
                pfad = os.path.join(ordner, "t.sqlite")
                conn = db.init_db(pfad) if neu else sqlite3.connect(pfad)
                if neu:
                    db.set_veranstaltung(conn, verein="Testverein", datum="2027-03-06")
                for befehl, werte in befehle:
                    conn.execute(befehl, werte)
                conn.commit()
                conn.close()
                with open(pfad, "rb") as f:
                    return f.read()

        def senden(ziel, inhalt):
            gemerkt = []
            speichern = app_web_regeln._hochgeladene_termin_datei_speichern
            with patch_web("_hochgeladene_termin_datei_speichern",
                              side_effect=lambda d: gemerkt.append(speichern(d)) or gemerkt[-1]):
                antwort = self.client.post(ziel, content_type="multipart/form-data",
                                           data={"sqlite_datei": (io.BytesIO(inhalt), "t.sqlite")})
            return antwort, os.path.exists(gemerkt[0])

        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein", datum="2027-03-06")]
        holen = f"/admin/termine/{_TEST_SCHEMA}/zurueckholen"
        for tabelle in ("veranstaltung", "teilnehmer", "ergebnisse"):
            fremd = datei((f"CREATE TABLE {tabelle} (a TEXT)", ()), neu=False)
            for ziel in (holen, "/admin/termine/veroeffentlichen"):
                with self.subTest(tabelle=tabelle, ziel=ziel):
                    antwort, noch_da = senden(ziel, fremd)
                    self.assertEqual((antwort.status_code, noch_da), (200, False))
                    self.assertIn("Diese Datei ist keine gültige SHS-Termin-Datei.", antwort.data.decode())
        self.assertEqual(self.import_aufrufe, [])
        for spalte in ("datum", "verein"):
            for wert in (5, 2.5, b"\xff\x00"):
                with self.subTest(spalte=spalte, wert=wert):
                    antwort, noch_da = senden(holen, datei((f"UPDATE veranstaltung SET {spalte} = ?", (wert,))))
                    html = antwort.data.decode()
                    self.assertEqual((antwort.status_code, noch_da), (200, True))  # wartet auf den Download
                    if isinstance(wert, bytes):  # Zahlen macht SQLite in einer Textspalte zu Text
                        self.assertNotIn("passen nicht zusammen", html)
                    self.client.get(re.search(r"/admin/termine/download/[\w-]+", html).group())
        with patch.object(db, "importiere_ergebnisse_aus_postgres", side_effect=RuntimeError), \
                patch.object(os, "remove", wraps=os.remove) as entfernen, self.assertRaises(RuntimeError):
            senden(holen, datei())
        self.assertFalse(os.path.exists(entfernen.call_args[0][0]))

    def test_nicht_lesbarer_termin(self):
        """Er steht als nicht lesbar in der Verwaltung, lässt sich nach Rückfrage löschen und sonst nirgends auswählen."""
        self.termine = [_termin_info(_TEST_SCHEMA, verein="Testverein"), _termin_info("termin_9", id=9, lesbar=False)]
        html = self._html("/admin/termine")
        self.assertIn("Testverein", html)
        self.assertIn("Nicht lesbar", html)
        self.assertNotIn("/admin/termine/termin_9/zurueckholen", html)
        self.assertNotIn("termin_9", self._html("/termin-waehlen"))
        antwort = self.client.post("/admin/termine/termin_9/zurueckholen", content_type="multipart/form-data",
                                   data={"sqlite_datei": TestAppWeb._echte_sqlite_datei_mit_veranstaltung("Testverein", "2027-03-06")})
        self.assertIn("Dieser Termin ist nicht lesbar.", antwort.data.decode())
        self.assertEqual(self.import_aufrufe, [])
        seite = self.client.post("/admin/termine/termin_9/loeschen").data.decode()
        self.assertIn("Nicht lesbarer Termin", seite)
        self.assertEqual(self.geloeschte_termine, [])
        html = self.client.post("/admin/termine/termin_9/loeschen", data={**_FormularLeser_daten(seite), "bestaetigt": "1"},
                                follow_redirects=True).data.decode()
        self.assertIn("Der Termin „termin_9“ wurde gelöscht.", html)
        self.assertEqual(self.geloeschte_termine, ["termin_9"])

    def test_loeschen_geht_auch_wenn_die_terminliste_scheitert(self):
        """Dann genügt der Registry-Eintrag; gelöscht wird auch hier erst nach der Rückfrage."""
        eintraege = {"termin_9": _termin_info("termin_9", id=9, lesbar=False)}
        with patch.object(db, "liste_termine_postgres", side_effect=RuntimeError("gestört")), \
                patch.object(db, "termin_aus_registry", side_effect=lambda conn, name: eintraege.get(name)), \
                self.assertLogs(app_web.app.logger, "ERROR"):
            seite = self.client.post("/admin/termine/termin_9/loeschen").data.decode()
            self.assertIn("Nicht lesbarer Termin", seite)
            self.assertEqual(self.geloeschte_termine, [])
            antwort = self.client.post("/admin/termine/termin_9/loeschen", data={**_FormularLeser_daten(seite), "bestaetigt": "1"})
            self.assertEqual((antwort.status_code, self.geloeschte_termine), (302, ["termin_9"]))
            self.assertEqual(self.client.post("/admin/termine/unbekannt/loeschen").status_code, 400)
            self.assertEqual(self.geloeschte_termine, ["termin_9"])

    def test_loeschen_fragt_nach_dq_abbruch_und_notiz_neu(self):
        """Der Prüfwert der Rückfrage umfasst auch, was keine Punkte sind."""
        pfad = f"/admin/termine/{_TEST_SCHEMA}/loeschen"
        for name, aendern in (
                ("DQ", lambda: db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund=self.HF)),
                ("Grund", lambda: db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund=self.SOZIAL)),
                ("Abbruch", lambda: db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")),
                ("Notiz", lambda: db.setze_notiz(self.conn, self.ed_zweit, self.T, "Notiz"))):
            with self.subTest(name):
                seite = self.client.post(pfad).data.decode()
                aendern()
                html = self.client.post(pfad, data={**_FormularLeser_daten(seite), "bestaetigt": "1"}).data.decode()
                self.assertIn("inzwischen Ergebnisse dazugekommen", " ".join(html.split()))
                self.assertEqual(self.geloeschte_termine, [])

    def test_loeschen_beendet_vorher_die_lesende_transaktion(self):
        """Das Lesen des Stands hält Sperren; ohne rollback warteten zwei gleichzeitig Löschende aufeinander."""
        pfad, ablauf = f"/admin/termine/{_TEST_SCHEMA}/loeschen", []
        seite = self.client.post(pfad).data.decode()
        lesen_echt = app_web_regeln._listen_zeilen

        class Verbindung(_NichtSchliessendeVerbindung):
            def rollback(self):
                ablauf.append("rollback")
                self._conn.rollback()

        def lesen(conn):
            ablauf.append("lesen")
            return lesen_echt(conn)

        def loeschen(_conn, _schema):
            ablauf.append("löschen")
            return True

        with patch.object(db, "verbinde_postgres_server", lambda *_a, **_k: Verbindung(self.conn)), \
                patch_web("_listen_zeilen", lesen), patch.object(db, "loesche_termin_postgres", loeschen):
            self.client.post(pfad, data={**_FormularLeser_daten(seite), "bestaetigt": "1"})
        self.assertEqual(ablauf[:ablauf.index("löschen") + 1][-3:], ["lesen", "rollback", "löschen"])


class TestHakenJeKonfliktzeile(_WebUxBasis):
    """Marco 25.12.2026: In der Ergebnistabelle ersetzt nur der Haken „Meinen Wert übernehmen“ den Stand des anderen."""

    PFAD = "/ergebnisse"

    def _punkte(self, tid, suche, anzeige, disziplin=None) -> dict:
        disziplin = disziplin or self.F
        return {f"suche_{disziplin}_{tid}": str(suche), f"anzeige_{disziplin}_{tid}": str(anzeige)}

    def _gespeichert(self, tid, disziplin=None) -> tuple:
        ergebnis = db.get_ergebnis(self.conn, tid) or {}
        return tuple(ergebnis.get(s) for s in db.DISZIPLIN_SPALTEN[disziplin or self.F])

    def _status(self, tid) -> tuple:
        ergebnis = db.get_ergebnis(self.conn, tid) or {}
        return bool(ergebnis.get("disqualifiziert")), db.dq_code(ergebnis) or "", app_web_regeln._abbruch_code(ergebnis)

    def _post(self, daten, **eingaben):
        return self.client.post(self.PFAD, data={k: v for k, v in {**daten, **eingaben}.items() if v is not None})

    def _haken(self, html) -> dict:
        """{Teilnehmer-ID: angehakt} aller Haken der Seite."""
        return {int(tid): "checked" in rest for tid, rest in re.findall(r'<input type="checkbox" name="uebernehmen_(\d+)"([^>]*)>', html)}

    def _text(self, html) -> str:
        return " ".join(re.sub(r"<[^>]+>", " ", html.split("<main")[1]).split())

    def _punktekonflikt(self) -> str:
        """Seite mit Punktekonflikt beim Einzelstart: fremd 41/21, eigene Eingabe 50/30."""
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        return self._post({**daten, **self._punkte(self.ed, 50, 30)}).data.decode()

    def _statuskonflikt(self) -> str:
        """Dazu ein Statuskonflikt in derselben Zeile: fremd Abbruch „Krankheit“, eigene Eingabe „Ungehorsam“."""
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
        return self._post({**daten, **self._punkte(self.ed, 50, 30), f"abbruch_{self.ed}": "ungehorsam"}).data.decode()

    def test_nur_die_konfliktzeile_hat_einen_leeren_haken(self):
        self.assertEqual(self._haken(self._html(self.PFAD)), {})
        html = self._punktekonflikt()
        self.assertEqual(self._haken(html), {self.ed: False})
        beschriftung = re.search(rf'<label><input type="checkbox" name="uebernehmen_{self.ed}".*?</label>', html, re.S).group()
        self.assertEqual(" ".join(re.sub(r"<[^>]+>", "", beschriftung).split()), "Meinen Wert übernehmen, Start-Nr. 8, Muster, Kim")
        for pfad in (f"/teilnehmer/{self.ed}", self._bogen(self.ed, self.F)):  # dort bleibt es beim erneuten Speichern
            self.assertNotIn("uebernehmen_", self._html(pfad))

    def test_ohne_haken_bleibt_der_andere_stand_und_der_rest_wird_gespeichert(self):
        for knopf in ({}, {"bogen": f"{self.zweithund}:{self.F}"}):
            with self.subTest(knopf):
                db.eintragen_ergebnis(self.conn, self.ed, self.F, None, None)
                daten = _FormularLeser_daten(self._punktekonflikt())
                antwort = self._post(daten, **self._punkte(self.zweithund, 33 + len(knopf), 20), **knopf)
                html = antwort.data.decode()
                self.assertEqual((antwort.status_code, self._gespeichert(self.ed)), (200, (41, 21)))
                self.assertEqual(self._gespeichert(self.zweithund), (33 + len(knopf), 20))
                self.assertEqual(_FormularLeser_daten(html)[f"suche_{self.F}_{self.ed}"], "50")
                self.assertEqual(self._haken(html), {self.ed: False})
                self.assertIn("Bei 1 Teilnehmer fehlt der Haken „Meinen Wert übernehmen“", self._text(html))
                self.assertIn("Flächensuche: Deine Eingabe 50/30 ist nicht gespeichert, der Haken „Meinen Wert übernehmen“ fehlt "
                              "(aktuell Suche/Anzeige: 41/21).", self._text(html))
                self.assertNotIn("jemand anderem", self._text(html))
                self.assertEqual("Der Bewertungsbogen wurde deshalb nicht geöffnet" in html, bool(knopf))

    def test_neuer_eigener_wert_ohne_haken_wird_nicht_gespeichert(self):
        daten = _FormularLeser_daten(self._punktekonflikt())
        html = self._post(daten, **self._punkte(self.ed, 55, 35)).data.decode()
        self.assertEqual(self._gespeichert(self.ed), (41, 21))
        self.assertIn("Deine Eingabe 55/35 ist nicht gespeichert, der Haken", self._text(html))
        self.assertEqual(_FormularLeser_daten(html)[f"suche_{self.F}_{self.ed}"], "55")

    def test_mit_haken_wird_die_ganze_zeile_uebernommen(self):
        daten = _FormularLeser_daten(self._statuskonflikt())
        self.assertEqual(self._post(daten, **{f"uebernehmen_{self.ed}": "1"}).status_code, 302)
        self.assertEqual((self._gespeichert(self.ed), self._status(self.ed)), ((50, 30), (False, "", "ungehorsam")))

    def test_mit_haken_nur_beim_genannten_stand(self):
        daten = _FormularLeser_daten(self._punktekonflikt())
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 42, 22)
        html = self._post(daten, **{f"uebernehmen_{self.ed}": "1"}).data.decode()
        self.assertEqual((self._gespeichert(self.ed), self._haken(html)), ((42, 22), {self.ed: False}))
        self.assertIn("(aktuell Suche/Anzeige: 42/22)", html)

    def test_wert_des_anderen_erledigt_den_konflikt(self):
        daten = _FormularLeser_daten(self._statuskonflikt())
        html = self._post(daten, **self._punkte(self.ed, 41, 21)).data.decode()  # nur die Punkte
        self.assertEqual(self._haken(html), {self.ed: False})
        self.assertNotIn("Flächensuche: Deine Eingabe", self._text(html))
        antwort = self._post(_FormularLeser_daten(html), **{f"abbruch_{self.ed}": "krankheit"})
        self.assertEqual((antwort.status_code, self._status(self.ed)), (302, (False, "", "krankheit")))

    def test_feld_ohne_konflikt_in_derselben_zeile_wird_gespeichert(self):
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 41, 21)
        html = self._post({**daten, **self._punkte(self.dk, 50, 30)}).data.decode()
        html = self._post(_FormularLeser_daten(html), **self._punkte(self.dk, 44, 24, self.T),
                          **{f"abbruch_{self.dk}": "krankheit"}).data.decode()
        self.assertEqual((self._gespeichert(self.dk), self._gespeichert(self.dk, self.T), self._status(self.dk)),
                         ((41, 21), (44, 24), (False, "", "krankheit")))
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[f"geladen_{self.dk}"], neu[f"gezeigt_{self.dk}"]), ("44,24|,|,|0|krankheit", "|41,21|||"))

    def test_punkte_neben_offener_disqualifikation_werden_genannt(self):
        """Die eigene Disqualifikation ist noch nicht gespeichert: Neue Punkte würden sofort gewertet und bleiben auch offen."""
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        html = self._post({**daten, f"dq_{self.dk}": "1", f"dq_grund_{self.dk}": self.SOZIAL}).data.decode()
        html = self._post(_FormularLeser_daten(html), **self._punkte(self.dk, 44, 24)).data.decode()
        self.assertEqual((self._gespeichert(self.dk), self._status(self.dk)), ((None, None), (False, "", "krankheit")))
        self.assertIn("Die eingetragenen Punkte (Flächensuche) wurden nicht gespeichert", self._text(html))
        self.assertEqual(self._post(_FormularLeser_daten(html), **{f"uebernehmen_{self.dk}": "1"}).status_code, 302)
        self.assertEqual((self._gespeichert(self.dk), self._status(self.dk)), ((44, 24), (True, self.SOZIAL, "")))

    def test_haken_ohne_konflikt_ist_wirkungslos(self):
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        for wert in ("1", "0", "ja"):  # alte Seite mit untergeschobenem Haken: normaler Konflikt
            html = self._post({**daten, **self._punkte(self.ed, 50, 30)}, **{f"uebernehmen_{self.ed}": wert}).data.decode()
            self.assertEqual((self._gespeichert(self.ed), self._haken(html)), ((41, 21), {self.ed: False}))
            self.assertIn("inzwischen von jemand anderem geändert", html)
        for wert in ("0", "ja", ""):  # nur „1“ zählt
            self._post(_FormularLeser_daten(html), **{f"uebernehmen_{self.ed}": wert})
            self.assertEqual(self._gespeichert(self.ed), (41, 21))
        self.assertEqual(self._post(_FormularLeser_daten(self._html(self.PFAD)), **{f"uebernehmen_{self.zweithund}": "1"}).status_code, 302)

    def test_zeile_bleibt_nach_einem_fehler_in_einer_anderen_offen(self):
        daten = _FormularLeser_daten(self._statuskonflikt())
        html = self._post(daten, **{f"uebernehmen_{self.ed}": "1"}, **self._punkte(self.zweithund, 99, 20)).data.decode()
        self.assertIn("Es wurde nichts gespeichert", html)
        neu = _FormularLeser_daten(html)
        self.assertEqual((self._haken(html), neu[f"gezeigt_{self.ed}"]), ({self.ed: False}, "41,21|0|krankheit"))
        self.assertEqual((neu[f"suche_{self.F}_{self.ed}"], neu[f"abbruch_{self.ed}"]), ("50", "ungehorsam"))
        self.assertIn("Deine Eingabe 50/30 ist nicht gespeichert (aktuell Suche/Anzeige: 41/21).", self._text(html))
        self.assertIn("Deine Änderung ist nicht gespeichert (aktuell: Abbruch: ", self._text(html))
        self.assertIn("Den Haken „Meinen Wert übernehmen“ bitte neu setzen.", self._text(html))
        self._post(neu, **self._punkte(self.zweithund, 33, 20))
        self.assertEqual((self._gespeichert(self.zweithund), self._gespeichert(self.ed)), ((33, 20), (41, 21)))

    def test_disqualifikation_nur_mit_haken_und_bestaetigung(self):
        db.setze_ergebnis_status(self.conn, self.ed, False, False)
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
        daten.update({f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.SOZIAL})
        html = self._post(daten).data.decode()
        self.assertNotIn('name="dq_kennung"', html)
        html = self._post(_FormularLeser_daten(html)).data.decode()  # ohne Haken: keine Rückfrage, nichts geändert
        self.assertNotIn('name="dq_kennung"', html)
        self.assertEqual(self._status(self.ed), (False, "", "krankheit"))
        haken = {f"uebernehmen_{self.ed}": "1"}
        rueckfrage = self._post(_FormularLeser_daten(html), **haken).data.decode()
        self.assertIn('name="dq_kennung"', rueckfrage)
        self.assertEqual(self._status(self.ed), (False, "", "krankheit"))
        abgebrochen = self._post(_FormularLeser_daten(rueckfrage), dq_abbrechen="1").data.decode()
        self.assertEqual((self._haken(abgebrochen), self._status(self.ed)), ({self.ed: True}, (False, "", "krankheit")))
        self.assertIn("Deine Änderung ist nicht gespeichert (aktuell: Abbruch: ", self._text(abgebrochen))
        rueckfrage = self._post(_FormularLeser_daten(abgebrochen)).data.decode()
        self.assertEqual(self._post(_FormularLeser_daten(rueckfrage)).status_code, 302)
        self.assertEqual((self._status(self.ed), self._status(self.ed_zweit)[:2]), ((True, self.SOZIAL, ""), (True, self.SOZIAL)))

    def test_offener_status_ohne_haken_wird_auch_neben_einer_bestaetigung_nicht_geschrieben(self):
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        html = self._post({**daten, f"dq_{self.dk}": "1", f"dq_grund_{self.dk}": self.SOZIAL}).data.decode()
        rueckfrage = self._post(_FormularLeser_daten(html), **{f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.SOZIAL}).data.decode()
        listen, offene = rueckfrage.split("Offene Konflikte")
        self.assertIn("Start-Nr. 9", listen)
        self.assertNotIn("Start-Nr. 7", listen)
        self.assertIn("Start-Nr. 7", offene)
        self.assertIn("bleibt, der Haken „Meinen Wert übernehmen“ fehlt", offene)
        html = self._post(_FormularLeser_daten(rueckfrage)).data.decode()
        self.assertEqual((self._status(self.ed)[0], self._status(self.ed_zweit)[0]), (True, True))
        self.assertEqual((self._status(self.dk), self._haken(html)), ((False, "", "krankheit"), {self.dk: False}))

    def test_fremde_disqualifikation_nimmt_nur_der_haken_zurueck(self):
        daten = _FormularLeser_daten(self._html(self.PFAD))
        db.setze_ergebnis_status(self.conn, self.dk, True, False, dq_grund=self.SOZIAL)
        html = self._post({**daten, f"abbruch_{self.dk}": "krankheit"}).data.decode()
        self.assertIn("Der Haken nimmt die Disqualifikation zurück.", self._text(html))
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu.get(f"dq_{self.dk}"), neu[f"abbruch_{self.dk}"]), (None, "krankheit"))
        html = self._post(neu).data.decode()
        self.assertEqual(self._status(self.dk), (True, self.SOZIAL, ""))
        self.assertEqual(self._post(_FormularLeser_daten(html), **{f"uebernehmen_{self.dk}": "1"}).status_code, 302)
        self.assertEqual(self._status(self.dk), (False, "", "krankheit"))

    def test_nach_abgelaufener_anmeldung_ist_der_haken_leer(self):
        daten = {**_FormularLeser_daten(self._statuskonflikt()), f"uebernehmen_{self.ed}": "1"}
        client = app_web.app.test_client()
        html = client.post(self.PFAD, data=daten, headers={"Origin": "http://localhost"}).data.decode()
        html = client.post("/", data={**_FormularLeser_daten(html), "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT}).data.decode()
        html = client.post(self.PFAD, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()
        self.assertEqual((self._haken(html), self._gespeichert(self.ed)), ({self.ed: False}, (41, 21)))
        neu = _FormularLeser_daten(html)
        self.assertEqual((neu[f"suche_{self.F}_{self.ed}"], neu[f"gezeigt_{self.ed}"]), ("50", "41,21|0|krankheit"))
        self.assertIn("Deine Eingabe 50/30 ist nicht gespeichert (aktuell Suche/Anzeige: 41/21).", self._text(html))

    def test_folge_der_eigenen_ruecknahme_nennt_niemand_anderen(self):
        """Die Rücknahme an Start 8 nimmt auch Start 9 zurück; dessen Punkte bleiben liegen, geändert hat ihn aber
        niemand anderes."""
        db.setze_status_mehrere(self.conn, {self.ed: self.SOZIAL}, {})
        self.assertTrue(self._status(self.ed_zweit)[0])
        daten = _FormularLeser_daten(self._html(self.PFAD))
        rueckfrage = self._post(daten, **{f"dq_{self.ed}": None, f"dq_grund_{self.ed}": ""},
                                **self._punkte(self.ed_zweit, 44, 24, self.T)).data.decode()
        html = self._post(_FormularLeser_daten(rueckfrage)).data.decode()
        self.assertEqual((self._status(self.ed_zweit)[0], self._gespeichert(self.ed_zweit, self.T)), (False, (None, None)))
        self.assertIn("Bei 1 Teilnehmer wurde inzwischen etwas geändert", self._text(html))
        self.assertNotIn("jemand anderem", self._text(html))


class TestOffeneKonflikteBleiben(_WebUxBasis):
    """Ein offener Konflikt bleibt über Eingabefehler, „Abbrechen“ und eine neue Anmeldung hinweg gekennzeichnet, mit dem
    Stand von jetzt; ersetzt wird nur, was auf der abgeschickten Seite stand (Marco 25.12.2026)."""

    def _seiten(self) -> dict:
        """{Pfad: Zusatz der Feldnamen}"""
        return dict.fromkeys((f"/teilnehmer/{self.ed}", self._bogen(self.ed, self.F), "/ergebnisse"), f"_{self.ed}")

    def _punkte(self) -> tuple:
        ergebnis = db.get_ergebnis(self.conn, self.ed)
        return tuple(ergebnis[s] for s in db.DISZIPLIN_SPALTEN[self.F])

    def _konflikt(self, pfad, zusatz) -> dict:
        """Formular nach dem Konflikt: gespeichert 41/21, eigene Eingabe 50/30."""
        db.eintragen_ergebnis(self.conn, self.ed, self.F, None, None)
        db.setze_ergebnis_status(self.conn, self.ed, False, False)
        daten = _FormularLeser_daten(self._html(pfad))
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
        daten.update({f"suche_{self.F}{zusatz}": "50", f"anzeige_{self.F}{zusatz}": "30"})
        html = self.client.post(pfad, data=daten).data.decode()
        self._offen(html, pfad, "41", "21")
        return _FormularLeser_daten(html)

    def _offen(self, html, pfad, suche, anzeige):
        """Markierung, Meldung und der Stand des anderen stehen da."""
        self.assertIn(f"Suche/Anzeige: {suche}/{anzeige})", html)
        if pfad == "/ergebnisse":
            zeile = html.split(f'id="zeile-{self.ed}"')[1]
            self.assertIn("Eingabe nicht gespeichert", zeile.split("</tr>")[0])
            self.assertIn("konflikt-zeile", zeile.split('<tr id="zeile-')[0])
            self.assertIn(f'<a class="offene-zeilen" href="#zeile-{self.ed}">1 Zeile mit offenem Konflikt</a>', html)
            self.assertIn(f'<a href="#zeile-{self.ed}">Start-Nr. 8</a>', html)
        else:
            self.assertIn(f"Deine Eingabe ist nicht gespeichert. Gespeichert: Suche {suche}, Anzeige {anzeige}.", html)
            self.assertIn("Erneutes Speichern ersetzt damit den aktuellen Stand.", html)

    def _zwischenschritte(self, pfad, zusatz, daten):
        """(Name, Seite danach); zwischendurch ändert jemand anderes auf 42/22."""
        db.eintragen_ergebnis(self.conn, self.ed, self.F, 42, 22)
        fehler = {f"abbruch{zusatz}": "gibt es nicht"} if pfad != "/ergebnisse" else {f"suche_{self.F}_{self.zweithund}": "99"}
        yield "Eingabefehler", self.client.post(pfad, data={**daten, **fehler}).data.decode()
        html = self.client.post(pfad, data={**daten, f"dq{zusatz}": "1", f"dq_grund{zusatz}": self.HF}).data.decode()
        self.assertRegex(" ".join(html.split()), "Start-Nr. 8, [^<]*Flächensuche: gespeichert ist 42/22 – bleibt")
        yield "Abbrechen", self.client.post(pfad, data={**_FormularLeser_daten(html), "dq_abbrechen": "1"}).data.decode()
        yield "Anmeldung", self._neu_anmelden(pfad, daten)

    def _neu_anmelden(self, pfad, daten) -> str:
        self.client = client = app_web.app.test_client()
        html = client.post(pfad, data=daten, headers={"Origin": "http://localhost"}).data.decode()
        html = client.post("/", data={**_FormularLeser_daten(html), "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT}).data.decode()
        return client.post(pfad, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()

    def test_bestaetigen_wenn_die_ruecknahme_eines_anderen_starts_keine_wirkung_hat(self):
        """Ein Start wird wegen des Hundeführers disqualifiziert und im selben Schritt der ebenso disqualifizierte zweite Hund
        zurückgenommen: Eine Bestätigung genügt, und doppelt abgeschickt ändert sie nichts mehr."""
        for umfang, zweithund in (("alle", (1, self.HF)), ("hund", (0, None))):
            with self.subTest(umfang):
                for tid in (self.ed, self.ed_zweit, self.zweithund):
                    db.setze_ergebnis_status(self.conn, tid, False, False)
                db.setze_ergebnis_status(self.conn, self.zweithund, True, False, dq_grund=self.HF, nur_hund=True)
                daten = _FormularLeser_daten(self._html("/ergebnisse"))
                daten.pop(f"dq_{self.zweithund}")
                html = self.client.post("/ergebnisse", data={
                    **daten, f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF, f"dq_grund_{self.zweithund}": ""}).data.decode()
                self.assertIn("anders als eingegeben", html)
                bestaetigung = {**_FormularLeser_daten(html), f"dq_umfang_{self.ed}": umfang}
                self.assertEqual(self.client.post("/ergebnisse", data=bestaetigung).status_code, 302)
                stand = [tuple(db.get_ergebnis(self.conn, tid)[s] for s in ("disqualifiziert", "dq_grund"))
                         for tid in (self.ed, self.ed_zweit, self.zweithund)]
                self.assertEqual(stand, [(1, self.HF), (1, self.HF), zweithund])
                vorher = self._stand()
                self.client.post("/ergebnisse", data=bestaetigung)
                self.assertEqual(self._stand(), vorher)

    def test_fremde_disqualifikation_ist_wieder_weg(self):
        """Neben der offenen Eingabe steht der Status, nicht, ob Punkte gespeichert sind."""
        for pfad, zusatz in self._seiten().items():
            for punkte in ((None, None), (41, 21)):
                with self.subTest(pfad, punkte=punkte):
                    db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
                    db.eintragen_ergebnis(self.conn, self.ed, self.F, *punkte)
                    daten = _FormularLeser_daten(self._html(pfad))
                    db.setze_ergebnis_status(self.conn, self.ed, False, False)
                    html = self.client.post(pfad, data={**daten, f"abbruch{zusatz}": "ungehorsam"}).data.decode()
                    self.assertIn("(aktuell: kein Abbruch, nicht disqualifiziert)", html)
                    if pfad != "/ergebnisse":
                        self.assertIn("Gespeichert: kein Abbruch, nicht disqualifiziert.", html)

    def test_bestaetigungsseite_nennt_die_folge_fuer_eine_offene_zeile(self):
        """Ohne Haken wird die eigene Eingabe nicht geschrieben; die Folge der Rücknahme am anderen Start gilt trotzdem, und die
        Seite sagt nicht zugleich, der Stand bleibe."""
        db.setze_status_mehrere(self.conn, {self.ed: self.SOZIAL})
        daten = _FormularLeser_daten(self._html("/ergebnisse"))
        db.setze_ergebnis_status(self.conn, self.ed_zweit, True, True, abbruch_grund="krankheit", dq_grund=self.SOZIAL)
        daten[f"abbruch_{self.ed_zweit}"] = "ungehorsam"
        daten = _FormularLeser_daten(self.client.post("/ergebnisse", data=daten).data.decode())
        daten.pop(f"dq_{self.ed}")
        html = self.client.post("/ergebnisse", data={**daten, f"dq_grund_{self.ed}": ""}).data.decode()
        text = " ".join(html.split())
        self.assertIn("Rücknahme bestätigen", text)
        self.assertRegex(text, "Start-Nr. 9, [^<]*der Haken „Meinen Wert übernehmen“ fehlt; die Änderung oben gilt trotzdem")
        self.assertNotIn("– bleibt, ", text)
        self.client.post("/ergebnisse", data=_FormularLeser_daten(html))
        ergebnis = db.get_ergebnis(self.conn, self.ed_zweit)
        self.assertFalse(ergebnis["disqualifiziert"])
        self.assertEqual(app_web_regeln._abbruch_code(ergebnis), "krankheit")

    def test_konflikt_bleibt_ueber_zwischenschritte_offen(self):
        for pfad, zusatz in self._seiten().items():
            daten = self._konflikt(pfad, zusatz)
            for name, html in self._zwischenschritte(pfad, zusatz, daten):
                with self.subTest(pfad=pfad, schritt=name):
                    self._offen(html, pfad, "42", "22")
                    self.assertEqual(_FormularLeser_daten(html)[f"suche_{self.F}{zusatz}"], "50")
                    self.assertEqual(self._punkte(), (42, 22))

    def test_danach_ersetzt_speichern_nur_den_gezeigten_stand(self):
        for pfad, zusatz in self._seiten().items():
            with self.subTest(pfad):
                daten = _FormularLeser_daten(self._neu_anmelden(pfad, self._konflikt(pfad, zusatz)))
                haken = {f"uebernehmen_{self.ed}": "1"} if pfad == "/ergebnisse" else {}
                db.eintragen_ergebnis(self.conn, self.ed, self.F, 43, 23)
                html = self.client.post(pfad, data={**daten, **haken}).data.decode()
                self._offen(html, pfad, "43", "23")
                self.assertEqual(self._punkte(), (43, 23))
                self.assertEqual(self.client.post(pfad, data={**_FormularLeser_daten(html), **haken}).status_code, 302)
                self.assertEqual(self._punkte(), (50, 30))

    def test_fehlende_oder_falsche_konfliktfelder_ersetzen_nichts(self):
        for pfad, zusatz in self._seiten().items():
            for falsch in (None, "", "kaputt", "41", "41,21|0", "40,20", "|".join(["41,21"] * 9)):
                with self.subTest(pfad=pfad, wert=falsch):
                    daten = self._konflikt(pfad, zusatz)
                    felder = [name for name in daten if name.startswith("gezeigt_")]
                    self.assertTrue(felder)
                    for name in felder:
                        daten.pop(name)
                        if falsch is not None:
                            daten[name] = falsch
                    html = self.client.post(pfad, data={**daten, f"uebernehmen_{self.ed}": "1"}).data.decode()
                    self.assertEqual(self._punkte(), (41, 21))
                    self._offen(html, pfad, "41", "21")

    def test_nur_der_geladene_stand_ist_kaputt(self):
        """Der gezeigte Stand gilt weiter; in der Tabelle ersetzt ihn trotzdem nur der Haken."""
        daten = self._konflikt("/ergebnisse", f"_{self.ed}")
        html = self.client.post("/ergebnisse", data={**daten, f"geladen_{self.ed}": "kaputt"}).data.decode()
        self.assertEqual(self._punkte(), (41, 21))
        self._offen(html, "/ergebnisse", "41", "21")

    def _wieder_zeigen(self, schritt, pfad, zusatz, daten) -> dict:
        """Das Formular nach dem Zwischenschritt, ein ungültiger Wert ist danach berichtigt."""
        if schritt == "Anmeldung":
            return _FormularLeser_daten(self._neu_anmelden(pfad, daten))
        if schritt == "Eingabefehler":  # in einem anderen Feld: Tabelle anderer Start, sonst Status bzw. Punkte
            feld = f"suche_{self.F}_{self.zweithund}" if pfad == "/ergebnisse" else f"abbruch{zusatz}"
            html = self.client.post(pfad, data={**daten, feld: "99"}).data.decode()
            self.assertIn("Es wurde nichts gespeichert", html)
            return {**_FormularLeser_daten(html), feld: daten.get(feld, "")}
        # Den eigenen Start mit seinem Status in Ruhe lassen: in der Tabelle an einem anderen Start disqualifizieren.
        ziel = f"_{self.zweithund}" if pfad == "/ergebnisse" else zusatz
        html = self.client.post(pfad, data={**daten, f"dq{ziel}": "1", f"dq_grund{ziel}": self.HF}).data.decode()
        self.assertIn('name="dq_kennung"', html)
        html = self.client.post(pfad, data={**_FormularLeser_daten(html), "dq_abbrechen": "1"}).data.decode()
        neu = _FormularLeser_daten(html)
        neu.pop(f"dq{ziel}")
        return {**neu, f"dq_grund{ziel}": daten.get(f"dq_grund{ziel}", "")}

    def _einst_offen(self, setzen, lesen, eigene, werte, seiten, schritte=("Eingabefehler", "Abbrechen", "Anmeldung")):
        """leer geladen, `eigene` Eingabe, dann gespeichert fremd (Konflikt) -> genau die eigene -> Zwischenschritt -> wieder
        anders: Das nächste Speichern ersetzt das nicht still, sondern nennt es; erst danach gilt die eigene Eingabe."""
        leer, eigener_wert, fremd = werte
        for pfad, zusatz in seiten.items():
            for schritt in schritte:
                for danach in (fremd, leer):  # `leer` war beim Laden der Stand
                    with self.subTest(pfad=pfad, schritt=schritt, danach=danach):
                        for start in (self.ed, self.ed_zweit, self.zweithund):
                            db.setze_ergebnis_status(self.conn, start, False, False)
                        setzen(leer)
                        daten = {**_FormularLeser_daten(self._html(pfad)), **eigene(zusatz)}
                        setzen(fremd)
                        daten = _FormularLeser_daten(self.client.post(pfad, data=daten).data.decode())
                        self.assertEqual(lesen(), fremd)
                        setzen(eigener_wert)
                        for _ in range(2):  # auch zweimal hintereinander
                            daten = self._wieder_zeigen(schritt, pfad, zusatz, daten)
                        setzen(danach)
                        antwort = self.client.post(pfad, data=daten)
                        self.assertEqual((antwort.status_code, lesen()), (200, danach))
                        self.assertIn("icht gespeichert", antwort.data.decode())
                        daten = _FormularLeser_daten(antwort.data.decode())
                        self.assertEqual({k: daten[k] for k in eigene(zusatz)}, eigene(zusatz))
                        haken = {f"uebernehmen_{self.ed}": "1"} if pfad == "/ergebnisse" else {}
                        self.assertEqual(self.client.post(pfad, data={**daten, **haken}).status_code, 302)
                        self.assertEqual(lesen(), eigener_wert)

    def test_gleicher_wert_zwischendurch_hebt_den_schutz_nicht_auf_punkte(self):
        self._einst_offen(lambda werte: db.eintragen_ergebnis(self.conn, self.ed, self.F, *werte), self._punkte,
                          lambda zusatz: {f"suche_{self.F}{zusatz}": "30", f"anzeige_{self.F}{zusatz}": "30"},
                          ((None, None), (30, 30), (20, 20)), self._seiten())

    def test_gleicher_wert_zwischendurch_hebt_den_schutz_nicht_auf_status(self):
        self._einst_offen(
            lambda grund: db.setze_ergebnis_status(self.conn, self.ed, False, bool(grund), abbruch_grund=grund or None),
            lambda: app_web_regeln._abbruch_code(db.get_ergebnis(self.conn, self.ed)), lambda zusatz: {f"abbruch{zusatz}": "ungehorsam"},
            ("", "ungehorsam", "krankheit"), {"/ergebnisse": f"_{self.ed}"})
        # Einzelseite und Bogen: Der Eingabefehler steht bei den Punkten, die Rückfrage zur Disqualifikation träfe den Status.
        with patch.object(self, "_wieder_zeigen", self._punktfehler):
            self._einst_offen(
                lambda grund: db.setze_ergebnis_status(self.conn, self.ed, False, bool(grund), abbruch_grund=grund or None),
                lambda: app_web_regeln._abbruch_code(db.get_ergebnis(self.conn, self.ed)), lambda zusatz: {f"abbruch{zusatz}": "ungehorsam"},
                ("", "ungehorsam", "krankheit"), dict(list(self._seiten().items())[:2]), ("Eingabefehler", "Anmeldung"))

    def _punktfehler(self, schritt, pfad, zusatz, daten) -> dict:
        if schritt == "Anmeldung":
            return _FormularLeser_daten(self._neu_anmelden(pfad, daten))
        feld = f"suche_{self.F}{zusatz}"
        return {**_FormularLeser_daten(self.client.post(pfad, data={**daten, feld: "99"}).data.decode()), feld: ""}

    def test_gleicher_wert_zwischendurch_hebt_den_schutz_nicht_auf_notiz_und_skizze(self):
        bogen = {self._bogen(self.ed, self.F): f"_{self.ed}"}
        self._einst_offen(lambda text: db.setze_notiz(self.conn, self.ed, self.F, text),
                          lambda: db.get_ergebnis(self.conn, self.ed)[db.NOTIZ_SPALTEN[self.F]] or "",
                          lambda zusatz: {f"notiz{zusatz}": "Eigene"}, ("", "Eigene", "Fremde"), bogen)
        self._einst_offen(lambda feld: db.setze_skizze(self.conn, self.ed, self.F, feld),
                          lambda: db.get_ergebnis(self.conn, self.ed)["position_flaechensuche"],
                          lambda zusatz: {f"position{zusatz}": "9"}, (None, 9, 3), bogen)

    def test_wert_des_anderen_erledigt_den_konflikt_auch_beim_wiederanzeigen(self):
        for pfad, zusatz in self._seiten().items():
            with self.subTest(pfad):
                daten = {**self._konflikt(pfad, zusatz), f"suche_{self.F}{zusatz}": "041", f"anzeige_{self.F}{zusatz}": "21"}
                html = next(iter(self._zwischenschritte(pfad, zusatz, daten)))[1]
                self.assertNotIn("offen-hinweis\"", html.split("</style>")[-1])
                self.assertNotIn("konflikt-zeile\"", html)
                db.eintragen_ergebnis(self.conn, self.ed, self.F, 41, 21)
                html = self.client.post(pfad, data={**daten, f"suche_{self.F}{zusatz}": "41",
                                                    f"abbruch{zusatz}": "gibt es nicht"}).data.decode()
                self.assertNotIn("Deine Eingabe", html)

    def test_fremde_disqualifikation_bleibt_auch_nach_einem_eingabefehler(self):
        """Neben einem offenen Abbruch wird inzwischen disqualifiziert: Auf Einzelseite und Bogen nimmt das nächste Speichern
        sie nicht zurück."""
        for pfad, zusatz in list(self._seiten().items())[:2]:
            with self.subTest(pfad):
                db.setze_ergebnis_status(self.conn, self.ed, False, False)
                daten = _FormularLeser_daten(self._html(pfad))
                db.setze_ergebnis_status(self.conn, self.ed, False, True, abbruch_grund="krankheit")
                neu = _FormularLeser_daten(self.client.post(pfad, data={**daten, f"abbruch{zusatz}": "ungehorsam"}).data.decode())
                db.setze_ergebnis_status(self.conn, self.ed, True, False, dq_grund=self.SOZIAL)
                html = self.client.post(pfad, data={**neu, f"suche_{self.F}{zusatz}": "99"}).data.decode()
                self.assertIn("Deine Änderung ist nicht gespeichert (aktuell: disqualifiziert", html)
                self.assertIn("Erneutes Speichern behält die gespeicherte Disqualifikation.", html)
                html = self.client.post(pfad, data={**_FormularLeser_daten(html), f"suche_{self.F}{zusatz}": ""}).data.decode()
                self.assertIn("steht nicht mehr im Formular", html)
                self.assertEqual(db.get_ergebnis(self.conn, self.ed)["disqualifiziert"], 1)

    def test_notiz_und_skizze_bleiben_offen(self):
        pfad = self._bogen(self.ed, self.F)
        for fremde_notiz, text in (("Fremde <Notiz>", "Fremde &lt;Notiz&gt;"), ("", "Gespeichert: keine Notiz.")):
            db.setze_notiz(self.conn, self.ed, self.F, "Anfang")
            db.setze_skizze(self.conn, self.ed, self.F, 1)
            daten = {**_FormularLeser_daten(self._html(pfad)), f"notiz_{self.ed}": "Eigene", f"position_{self.ed}": "9"}
            db.setze_notiz(self.conn, self.ed, self.F, "Zwischenstand")
            db.setze_skizze(self.conn, self.ed, self.F, 3)
            neu = _FormularLeser_daten(self.client.post(pfad, data=daten).data.decode())
            db.setze_notiz(self.conn, self.ed, self.F, fremde_notiz)
            db.setze_skizze(self.conn, self.ed, self.F, 2)
            rueckfrage = self.client.post(pfad, data={**neu, f"dq_{self.ed}": "1", f"dq_grund_{self.ed}": self.HF}).data.decode()
            self.assertEqual(rueckfrage.count("bleibt, deine Eingabe wird nicht gespeichert"), 2)
            for name, html in (
                    ("Eingabefehler", self.client.post(pfad, data={**neu, f"suche_{self.F}_{self.ed}": "99"}).data.decode()),
                    ("Abbrechen", self.client.post(pfad, data={**_FormularLeser_daten(rueckfrage), "dq_abbrechen": "1"}).data.decode()),
                    ("Anmeldung", self._neu_anmelden(pfad, neu))):
                with self.subTest(schritt=name, notiz=fremde_notiz):
                    self.assertIn(text, html)
                    self.assertIn("Gespeichert: Feld 2, oben Mitte.", html)
                    felder = _FormularLeser_daten(html)
                    self.assertEqual((felder[f"notiz_{self.ed}"], felder[f"position_{self.ed}"]), ("Eigene", "9"))
                    ohne = {k: v for k, v in felder.items() if not k.startswith("gezeigt_")}
                    self.client.post(pfad, data={**ohne, f"suche_{self.F}_{self.ed}": ""})
                    ergebnis = db.get_ergebnis(self.conn, self.ed)
                    self.assertEqual((ergebnis[db.NOTIZ_SPALTEN[self.F]] or "", ergebnis["position_flaechensuche"]), (fremde_notiz, 2))
            self.assertEqual(self.client.post(pfad, data=felder).status_code, 302)
            ergebnis = db.get_ergebnis(self.conn, self.ed)
            self.assertEqual((ergebnis[db.NOTIZ_SPALTEN[self.F]], ergebnis["position_flaechensuche"]), ("Eigene", 9))

    def test_haken_nach_abbrechen_nur_beim_genannten_stand(self):
        for fremd, gesetzt in (((41, 21), True), ((42, 22), False)):
            daten = {**self._konflikt("/ergebnisse", f"_{self.ed}"), f"uebernehmen_{self.ed}": "1",
                     f"dq_{self.dk}": "1", f"dq_grund_{self.dk}": self.HF}
            if not gesetzt:
                daten[f"abbruch_{self.ed}"] = ""
            db.setze_ergebnis_status(self.conn, self.ed, False, False)
            self.conn.execute("UPDATE teilnehmer SET nachname = 'Muster', rufname_hund = 'Rex' WHERE id = ?", (self.dk,))
            self.conn.commit()
            rueckfrage = self.client.post("/ergebnisse", data=daten).data.decode()
            self.assertIn("gespeichert ist 41/21 – wird durch deine Eingabe ersetzt", " ".join(rueckfrage.split()))
            db.eintragen_ergebnis(self.conn, self.ed, self.F, *fremd)
            html = self.client.post("/ergebnisse", data={**_FormularLeser_daten(rueckfrage), "dq_abbrechen": "1"}).data.decode()
            kaestchen = re.search(rf'name="uebernehmen_{self.ed}"([^>]*)>', html)[1]
            self.assertEqual("checked" in kaestchen, gesetzt)
            self.assertEqual("bitte neu setzen" in html, not gesetzt)
            self._offen(html, "/ergebnisse", *map(str, fremd))


class TestKonflikteZufaellig(_WebUxBasis):
    """C7 (Marco 25.12.2026): Zwei Benutzer, zufällige Eingaben und Konflikte auf Einzelseite, Bogen und Tabelle gegen ein
    Sollmodell: Nichts wird still überschrieben, nichts Getipptes geht verloren. Ein fremder Wert wird nur ersetzt, wenn er
    auf der abgeschickten Seite zu lesen war (self.gesehen, aus dem sichtbaren Text), in der Tabelle nur mit Haken - auch
    nach einem Eingabefehler, „Abbrechen“ oder einer neuen Anmeldung dazwischen. SHS_KONFLIKT_LAEUFE und SHS_KONFLIKT_SAAT
    für längere Läufe."""

    LAEUFE = int(os.environ.get("SHS_KONFLIKT_LAEUFE", "150"))
    SAAT = int(os.environ.get("SHS_KONFLIKT_SAAT", "1"))
    ABBRUECHE = ("", "krankheit", "ungehorsam")
    PASST_NIE = ("passt nie", "", "")  # Vergleichsstand einer einst offenen Eingabe, siehe app_web_regeln._PASST_NIE

    # Eine Einheit ist (Start, Art, Disziplin): Punkte, Status, Notiz und Skizze werden je für sich gespeichert.

    def _einheiten(self, seite) -> list[tuple]:
        art, tid, disziplin = seite
        if art == "bogen":
            return [(tid, "punkte", disziplin), (tid, "status", ""), (tid, "notiz", disziplin), (tid, "skizze", disziplin)]
        starts = [tid] if art == "einzelseite" else list(self.disziplinen)
        return [(t, "punkte", d) for t in starts for d in self.disziplinen[t]] + [(t, "status", "") for t in starts]

    def _gespeichert(self, einheiten) -> dict:
        werte = {}
        for tid, art, disziplin in einheiten:
            ergebnis = db.get_ergebnis(self.conn, tid) or {}
            if art == "status":
                wert = (bool(ergebnis.get("disqualifiziert")), db.dq_code(ergebnis) or "", app_web_regeln._abbruch_code(ergebnis))
            elif art == "notiz":
                wert = ergebnis.get(db.NOTIZ_SPALTEN[disziplin]) or ""
            else:
                spalten = db.DISZIPLIN_SPALTEN[disziplin] if art == "punkte" else db.skizzen_spalten(disziplin)
                wert = tuple("" if ergebnis.get(s) is None else str(ergebnis[s]) for s in spalten)
            werte[tid, art, disziplin] = wert
        return werte

    def _feldnamen(self, einheit) -> list[str]:
        tid, art, disziplin = einheit
        if art == "status":
            return [f"dq_{tid}", f"dq_grund_{tid}", f"abbruch_{tid}"]
        if art == "notiz":
            return [f"notiz_{tid}"]
        if art == "skizze":
            return [f"position_{tid}"] + ([f"kammer_{tid}"] if disziplin == self.B else [])
        return [f"suche_{disziplin}_{tid}", f"anzeige_{disziplin}_{tid}"]

    def _eingegeben(self, seite, daten) -> dict:
        werte = {}
        for einheit in self._einheiten(seite):
            felder = [daten.get(name, "") for name in self._feldnamen(einheit)]
            if einheit[1] == "status":
                werte[einheit] = (felder[0] == "1", felder[1] if felder[0] == "1" else "", felder[2])
            else:
                werte[einheit] = " ".join(felder).strip() if einheit[1] == "notiz" else tuple(felder)
        return werte

    def _geladen(self, seite, daten) -> dict:
        """Vergleichsstand je Einheit: der neben einer offenen Eingabe gezeigte (gezeigt_*), sonst der geladene."""
        werte = self._geladen_felder(seite, daten, "geladen_")
        gezeigt = {k: v for k, v in daten.items() if k.startswith("gezeigt_")}
        return {**werte, **(self._geladen_felder(seite, gezeigt, "gezeigt_") if gezeigt else {})}

    def _geladen_felder(self, seite, daten, vorsatz) -> dict:
        werte = {}
        if vorsatz == "gezeigt_":  # nur offene Einheiten sind da
            for tid, art, disziplin in self._einheiten(seite):
                u = (tid, art, disziplin)
                if art == "notiz" and f"gezeigt_notiz_{tid}" in daten:
                    werte[u] = daten[f"gezeigt_notiz_{tid}"]
                elif art == "skizze" and daten.get(f"gezeigt_skizze_{tid}"):
                    werte[u] = tuple(daten[f"gezeigt_skizze_{tid}"].split(","))[:2 if disziplin == self.B else 1]
                elif art == "punkte":
                    reihe = [disziplin] if seite[0] == "bogen" else self.disziplinen[tid]
                    teil = daten.get(f"gezeigt_{tid}", "|" * 9).split("|")[reihe.index(disziplin)]
                    if teil:
                        werte[u] = tuple(teil.split(","))
                elif art == "status":
                    teile = daten.get(f"gezeigt_{tid}", "|").split("|")
                    if teile[-2]:
                        werte[u] = (teile[-2] != "0", teile[-2] if teile[-2] not in ("0", "1") else "", teile[-1])
            return {u: self.PASST_NIE if app_web_regeln._PASST_NIE in wert or wert == app_web_regeln._NOTIZ_PASST_NIE else wert
                    for u, wert in werte.items()}
        for tid, art, disziplin in self._einheiten(seite):
            if art == "notiz":
                wert = daten[f"geladen_notiz_{tid}"]
            elif art == "skizze":
                wert = tuple(daten[f"geladen_skizze_{tid}"].split(","))[:2 if disziplin == self.B else 1]
            else:
                teile = daten[f"geladen_{tid}"].split("|")
                reihe = [disziplin] if seite[0] == "bogen" else self.disziplinen[tid]
                wert = (tuple(teile[reihe.index(disziplin)].split(",")) if art == "punkte"
                        else (teile[-2] != "0", teile[-2] if teile[-2] not in ("0", "1") else "", teile[-1]))
            werte[tid, art, disziplin] = wert
        return werte

    def _zufallswert(self, wuerfel, einheit):
        _tid, art, disziplin = einheit
        if art == "punkte":
            # Kleiner Vorrat: Derselbe Wert soll oft von beiden kommen und wiederkehren.
            return wuerfel.choice((("", ""), ("20", "10"), ("30", "15"), ("41", "0"), (str(wuerfel.randint(0, 60)), "7")))
        if art == "notiz":
            return wuerfel.choice(("", "Wind", "Hund <b>müde</b>"))
        if art == "skizze":
            position = str(wuerfel.randint(1, 3))
            return (position, wuerfel.choice(("", "1", "2"))) if disziplin == self.B else (wuerfel.choice(("", position)),)
        dq = wuerfel.random() < 0.4
        return dq, wuerfel.choice(("", self.HF, self.SOZIAL)) if dq else "", wuerfel.choice(self.ABBRUECHE)

    def _tippen(self, wuerfel, seite, daten):
        for einheit in self._einheiten(seite):
            if wuerfel.random() < (0.15 if seite[0] == "tabelle" else 0.4):
                wert = self._zufallswert(wuerfel, einheit)
                werte = ["1" if wert[0] else "", *wert[1:]] if einheit[1] == "status" else [wert] if einheit[1] == "notiz" else wert
                daten.update(zip(self._feldnamen(einheit), werte))
                if not werte[0] and einheit[1] == "status":
                    del daten[self._feldnamen(einheit)[0]]  # nicht angehakt

    def _anderer(self, wuerfel, seite, daten):
        """Jemand anderes speichert, oft gerade das, was auf der Seite schon geändert, aber nicht gespeichert ist."""
        geladen, getippt = self._geladen(seite, daten), self._eingegeben(seite, daten)
        for einheit in self._einheiten(seite):
            if wuerfel.random() < (0.6 if getippt[einheit] != geladen[einheit] else 0.1):
                (tid, art, disziplin), wert = einheit, self._zufallswert(wuerfel, einheit)
                if art == "status":
                    ohne_grund = wuerfel.random() < 0.1  # Altdaten: Abbruch ohne Grund
                    db.setze_ergebnis_status(self.conn, tid, wert[0], bool(wert[2]) or ohne_grund,
                                             abbruch_grund=None if ohne_grund else wert[2] or None, dq_grund=wert[1] or None)
                elif art == "notiz":
                    db.setze_notiz(self.conn, tid, disziplin, wert)
                else:
                    zahlen = [int(w) if w else None for w in wert]
                    (db.eintragen_ergebnis if art == "punkte" else db.setze_skizze)(self.conn, tid, disziplin, *zahlen)

    def _pruefen(self, seite, geladen, getippt, vorher, nachher, antwort, bestaetigt, haken) -> dict | None:
        """Vergleicht einen Speicherschritt mit dem Sollmodell; liefert das neue Formular, None nach einer Weiterleitung.
        `haken`: Zeilen der Tabelle mit „Meinen Wert übernehmen“."""
        html = antwort.data.decode()
        neu = _FormularLeser_daten(html) if antwort.status_code == 200 else None
        fehler = neu is not None and "Es wurde nichts gespeichert" in html
        steht, stand = (self._eingegeben(seite, neu), self._geladen(seite, neu)) if neu is not None else ({}, {})
        for u, wert in getippt.items():
            fall = (u, "geladen", geladen[u], "getippt", wert, "vorher", vorher[u], "nachher", nachher[u], "Formular", steht.get(u))
            ohne_haken = seite[0] == "tabelle" and u in self.offen and u[0] not in haken
            if u[1] == "status" and bestaetigt is not None and (wert != nachher[u] or vorher[u] != geladen[u] or ohne_haken):
                folge = self._bestaetigte_folge(u, bestaetigt, geladen, getippt, vorher, nachher, ohne_haken)
                if folge:
                    self.zaehler[folge] += 1
                    if nachher[u][2] != wert[2] != geladen[u][2]:  # der eigene Abbruch kam nicht an: genannt
                        self.assertIsNotNone(neu, ("Abbruch verloren", fall))
                        self.assertIn("Disqualifiziert/Abbruch wurde inzwischen", html)
                    continue
            if fehler:
                self.assertEqual((nachher[u], steht[u], stand[u]), (vorher[u], wert, geladen[u]), fall)
            elif wert in (geladen[u], vorher[u]):  # nicht angefasst oder schon so gespeichert
                self.assertEqual(nachher[u], vorher[u], fall)
                if neu is not None:
                    self.assertEqual((steht[u], stand[u]), (nachher[u], nachher[u]), fall)
            elif nachher[u] == wert:
                self.assertEqual(self.gesehen[u], vorher[u], ("ersetzt, ohne dass es auf der Seite stand", fall))
                self.assertEqual(vorher[u], geladen[u], ("still überschrieben", fall))
                if u in self.offen and seite[0] == "tabelle":
                    self.assertIn(u[0], haken, ("ohne Haken ersetzt", fall))
                    self.assertEqual(vorher[u], self.offen[u], ("anderer Stand als genannt", fall))
                    self.zaehler["mit Haken"] += 1
            else:
                self.zaehler["konflikt" if vorher[u] != geladen[u] else "nicht gespeichert"] += 1
                self.assertEqual(nachher[u], vorher[u], fall)
                self.assertIsNotNone(neu, ("verloren", fall, bestaetigt))
                self.zaehler["ohne Haken"] += ohne_haken
                if seite[0] != "tabelle" and u[1] == "status" and vorher[u][0] and not wert[0]:  # fremde Disqualifikation bleibt angehakt
                    self.assertEqual((steht[u], stand[u]), (nachher[u], nachher[u]), fall)
                    # Genannt wird sie, außer die gewählte Angabe zum Abbruch steht ohnehin da.
                    weg = geladen[u][0] or wert[2] != vorher[u][2]
                    self.assertEqual("steht nicht mehr im Formular" in html, weg or "steht nicht mehr" in html, fall)
                    self.zaehler["weggefallen"] += weg
                else:
                    self.assertEqual((steht[u], stand[u]), (wert, vorher[u]), fall)
                    self.assertIn("icht gespeichert", html)
        if neu is not None:
            self.assertFalse(fehler)
            self.offen = {u: nachher[u] for u, wert in getippt.items() if steht[u] == wert != nachher[u]}
            self._offene_stehen_da(seite, html, steht, stand, nachher)
            if seite[0] == "tabelle":
                self.assertEqual(self._haken(html), ({u[0] for u in self.offen}, set()))
        return neu

    @staticmethod
    def _status_text(ergebnis) -> str:
        return (app_web_regeln._tabellen_status_text(ergebnis) if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")
                else "kein Abbruch, nicht disqualifiziert")

    def _zu_lesen(self, seite, html, u) -> bool:
        """Steht der gespeicherte Stand neben der offenen Eingabe im sichtbaren Text der Seite?"""
        tid, art, disziplin = u
        html = html.split("</style>")[-1]
        ergebnis = db.get_ergebnis(self.conn, tid) or {}
        paar = [ergebnis.get(s) for s in db.DISZIPLIN_SPALTEN[disziplin]] if art == "punkte" else []
        if seite[0] == "tabelle":
            zeile = html.split(f'id="zeile-{tid}"')[1].split('<tr id="zeile-')[0]
            meldung = zeile.split("konflikt-zeile")[-1] if "konflikt-zeile" in zeile else ""
            if art == "status":
                return f"(aktuell: {self._status_text(ergebnis)})" in meldung
            text = app_web_regeln._paar_text(*paar)
            return any(disziplin in satz and f"Suche/Anzeige: {text})" in satz or "Gespeichert sind weiter" in satz
                       and f"{disziplin} {text}" in satz for satz in meldung.split("<br>"))
        if art == "notiz":
            notiz = ergebnis.get(db.NOTIZ_SPALTEN[disziplin])
            return (f"<div>{escape(notiz)}</div>" if notiz else "Gespeichert: keine Notiz.") in html
        if art == "skizze":
            teil = html.split('class="skizze', 1)[1]
            text = app_web_regeln._skizze_beschreiben(disziplin, app_web_regeln._skizze_gespeichert(ergebnis, disziplin))
        elif art == "status":
            teil = html.split('class="status-auswahl')[1].split('class="skizze')[0]
            text = self._status_text(ergebnis)
        else:
            teil = (html if seite[0] == "bogen" else html.split(f"<h2>{disziplin}</h2>")[1]).split('class="bogen-punkte')[1]
            teil = teil.split('class="status-auswahl')[0].split("</section>")[0]
            text = "keine Punkte" if paar == [None, None] else "Suche {}, Anzeige {}".format(*("–" if w is None else w for w in paar))
        return f"Deine Eingabe ist nicht gespeichert. Gespeichert: {text}." in teil

    def _offene_stehen_da(self, seite, html, steht, stand, jetzt):
        """Nach jeder Seite: Jede offene Eingabe steht neben dem Stand von jetzt; führt self.gesehen nach."""
        for u, wert in steht.items():
            if u in self.offen:
                gelesen = self._zu_lesen(seite, html, u)
                if gelesen:
                    self.gesehen[u] = jetzt[u]
                elif self.gesehen[u] != jetzt[u] or u in self.genannt and any(jetzt[u]):  # Leeres geht nicht verloren
                    self.gesehen[u] = "nicht (mehr) genannt"
                if gelesen:
                    self.genannt.add(u)
            elif wert == jetzt[u] == stand[u]:  # nur wieder angezeigte eigene Eingaben sagen nichts über den Stand
                self.gesehen[u] = wert
            elif stand[u] == self.PASST_NIE:  # war offen, der Stand gleicht gerade der Eingabe: genannt ist nichts mehr
                self.gesehen[u] = "nicht (mehr) genannt"

    def _wieder_angezeigt(self, seite, geladen, getippt, html, schritt) -> dict:
        """Das Formular kam nur mit den Eingaben zurück: Nichts gespeichert, alles steht noch da, Konflikte bleiben offen."""
        neu = _FormularLeser_daten(html)
        jetzt, steht, stand = self._gespeichert(self._einheiten(seite)), self._eingegeben(seite, neu), self._geladen(seite, neu)
        einst = {u for u in getippt if u in self.offen or geladen[u] == self.PASST_NIE}
        self.offen = {u: jetzt[u] for u in einst if getippt[u] not in (geladen[u], jetzt[u])}
        einst = {u for u in einst - set(self.offen) if getippt[u] != geladen[u]}
        self.zaehler["einst offen"] += bool(einst)
        for u, wert in getippt.items():
            fall = (schritt, u, "geladen", geladen[u], "getippt", wert, "gespeichert", jetzt[u], "Formular", steht[u], stand[u])
            if wert != geladen[u]:
                self.assertEqual(steht[u], wert, fall)
                if u not in self.offen:
                    self.assertEqual(stand[u], self.PASST_NIE if u in einst else geladen[u], fall)
        self._offene_stehen_da(seite, html, steht, stand, jetzt)
        self.zaehler[f"offen nach {schritt}"] += bool(self.offen)
        return neu

    def _eingabefehler(self, wuerfel, seite, pfad, daten) -> dict:
        """Ein ungültiger Wert, oft in einem anderen Feld; danach berichtigt."""
        u = wuerfel.choice([u for u in self._einheiten(seite) if u[1] == "punkte"])
        feld = self._feldnamen(u)[0]
        richtig, geladen = daten.get(feld, ""), self._geladen(seite, daten)
        falsch = {**{k: v for k, v in daten.items() if not k.startswith("uebernehmen_")}, feld: "99"}
        vorher = self._gespeichert(self._einheiten(seite))
        html = self.client.post(pfad, data=falsch).data.decode()
        self.assertIn("Es wurde nichts gespeichert", html)
        self.assertEqual(self._gespeichert(self._einheiten(seite)), vorher)
        neu = self._wieder_angezeigt(seite, geladen, self._eingegeben(seite, falsch), html, "Eingabefehler")
        if seite[0] == "tabelle":
            self.assertEqual(self._haken(html), ({v[0] for v in self.offen}, set()))
        return {**neu, feld: richtig}

    def _neu_angemeldet(self, seite, pfad, daten) -> dict:
        """Die Anmeldung ist abgelaufen: neu angemeldet und zurück zu den Eingaben (None, wenn nichts geändert war)."""
        geladen, getippt = self._geladen(seite, daten), self._eingegeben(seite, daten)
        vorher = self._gespeichert(self._einheiten(seite))
        client = app_web.app.test_client()
        html = client.post(pfad, data=daten, headers={"Origin": "http://localhost"}).data.decode()
        html = client.post("/", data={**_FormularLeser_daten(html), "benutzername": _ADMIN_NAME, "passwort": _ADMIN_PASSWORT}).data.decode()
        if "termin_wechseln" not in html:
            self.assertEqual(geladen, getippt)
            return daten
        self.client = client
        html = client.post(pfad, data={**_FormularLeser_daten(html), "termin_wechseln": "anmeldung"}).data.decode()
        self.assertEqual(self._gespeichert(self._einheiten(seite)), vorher)
        neu = self._wieder_angezeigt(seite, geladen, getippt, html, "Anmeldung")
        if seite[0] == "tabelle":
            self.assertEqual(self._haken(html), ({v[0] for v in self.offen}, set()))
        return neu

    @staticmethod
    def _haken(html) -> tuple[set, set]:
        """(Zeilen mit Haken, davon angehakt)"""
        alle = re.findall(r'name="uebernehmen_(\d+)"([^>]*)', html)
        return {int(tid) for tid, _ in alle}, {int(tid) for tid, rest in alle if "checked" in rest}

    def _angekuendigt(self, html) -> set[tuple]:
        """Was die Bestätigungsseite ankündigt: {(ID, disqualifiziert, Text des Grundes)}."""
        nummern = {db.get_teilnehmer(self.conn, tid)["startnummer"]: tid for tid in self.disziplinen}
        ende = set()
        for titel, liste in re.findall(r'<h2 class="abschnitt">([^<]*)</h2>\s*<ul>(.*?)</ul>', html, re.S):
            for nummer, rest in re.findall(r"<li>Start-Nr\. (\d+),(.*?)</li>", liste, re.S):
                grund = re.search(r", Grund: (.*?)\s*(?:–|$)", rest)
                ende.add((nummern[int(nummer)], "zurückgenommen" not in titel, grund[1] if grund else ""))
        return ende

    def _bestaetigte_folge(self, u, bestaetigt, geladen, getippt, vorher, nachher, ohne_haken) -> str | None:
        """Endet der Status dieses Starts so, wie es die letzte Bestätigungsseite für ihn angekündigt hat, obwohl er anders
        eingegeben oder inzwischen fremd geändert ist? „schon so“: Er stand vorher schon so da. „mitbetroffen“: Er
        wurde geändert. Hatte ihn jemand anderes geändert oder fehlt der Haken (`ohne_haken`), muss das von der Änderung an einem ANDEREN Start kommen, der ohne
        Konflikt gespeichert ist; die eigene Eingabe darf den fremden Stand nicht ersetzt haben."""
        dq, grund, _abbruch = nachher[u]
        # Weiter gilt eine Disqualifikation nur für die Starts desselben Hundes, bei unsportlichem Verhalten des Hundeführers.
        person = {t: db.get_teilnehmer(self.conn, t) for t in self.disziplinen}
        verwandt = {t for t in person if person[t]["nachname"] == person[u[0]]["nachname"] and (
            person[t]["rufname_hund"] == person[u[0]]["rufname_hund"]
            or self.HF in (getippt.get((t, "status", ""), [""] * 2)[1], vorher.get((t, "status", ""), [""] * 2)[1]))}
        if (u[0], dq, db.dq_wert_text(grund or db.DQ_OHNE_GRUND) if dq else "") not in bestaetigt:
            return None
        if nachher[u] == vorher[u]:
            return "schon so" if nachher[u][2] == getippt[u][2] else None
        return "mitbetroffen" if nachher[u][2] in (vorher[u][2], getippt[u][2]) and (vorher[u] == geladen[u] and not ohne_haken or any(
            a != u and a[1] == "status" and a[0] in verwandt and getippt[a][:2] != geladen[a][:2] and vorher[a] == geladen[a]
            and nachher[a] != vorher[a] and nachher[a][0] == getippt[a][0] for a in getippt)) else None

    def _schicken(self, wuerfel, seite, pfad, daten, stoeren) -> dict | None:
        einheiten = self._einheiten(seite)
        geladen, getippt = self._geladen(seite, daten), self._eingegeben(seite, daten)
        vorher, bestaetigt = self._gespeichert(einheiten), None
        haken: set = set()
        if seite[0] == "tabelle":  # auch für Zeilen ohne Konflikt: wirkungslos
            haken = {tid for tid in self.disziplinen if not stoeren or wuerfel.random() < 0.3}
            daten = {**{k: v for k, v in daten.items() if not k.startswith("uebernehmen_")},
                     **{f"uebernehmen_{tid}": "1" for tid in haken}}
        antwort, gefragt = self.client.post(pfad, data=daten), 0
        while 'name="dq_kennung"' in antwort.data.decode():
            gefragt += 1
            self.assertLess(gefragt, 20, "Die Bestätigungsseite kommt immer wieder")
            self.assertEqual(self._gespeichert(einheiten), vorher)  # die Rückfrage speichert nichts
            if stoeren and wuerfel.random() < 0.4:
                self._anderer(wuerfel, seite, daten)
                vorher = self._gespeichert(einheiten)
            html = antwort.data.decode()
            umfang = {name: wuerfel.choice(("alle", "hund")) for name in re.findall(r'name="(dq_umfang_\d+)"', html)}
            abbrechen = stoeren and wuerfel.random() < 0.3
            antwort = self.client.post(pfad, data={**_FormularLeser_daten(html), **(
                {"dq_abbrechen": "1"} if abbrechen else umfang)})
            self.zaehler["abgebrochen" if abbrechen else "bestätigt"] += 1
            if abbrechen:
                self.assertEqual(self._gespeichert(einheiten), vorher)
                neu = self._wieder_angezeigt(seite, geladen, getippt, antwort.data.decode(), "Abbrechen")
                self.assertEqual(self._eingegeben(seite, neu), getippt)
                if seite[0] == "tabelle":  # der Haken bleibt nur, wenn er noch genau den genannten Stand ersetzt
                    zeilen = {u[0] for u in self.offen}
                    self.assertEqual(self._haken(antwort.data.decode()), (zeilen, {
                        tid for tid in zeilen & haken if all(geladen[u] == stand for u, stand in self.offen.items() if u[0] == tid)}))
                return neu
            bestaetigt = self._angekuendigt(html)
        return self._pruefen(seite, geladen, getippt, vorher, self._gespeichert(einheiten), antwort, bestaetigt, haken)

    def test_nichts_ueberschrieben_und_nichts_verloren(self):
        self.zaehler = Counter()
        self.disziplinen = {self.dk: [self.T, self.F, self.B], self.ed: [self.F], self.ed_zweit: [self.T], self.zweithund: [self.F]}
        for lauf in range(self.LAEUFE):
            wuerfel = random.Random(f"{self.SAAT}-{lauf}")
            with self.subTest(saat=self.SAAT, lauf=lauf):
                db.set_veranstaltung(self.conn, verein="Testverein", datum=wuerfel.choice(("2026-12-05", "2027-03-06")))
                tid = wuerfel.choice(list(self.disziplinen))
                seite = (wuerfel.choice(("einzelseite", "bogen", "tabelle")), tid, wuerfel.choice(self.disziplinen[tid]))
                pfad = {"einzelseite": f"/teilnehmer/{tid}", "bogen": self._bogen(tid, seite[2]), "tabelle": "/ergebnisse"}[seite[0]]
                daten, self.offen, self.genannt = _FormularLeser_daten(self._html(pfad)), {}, set()
                self.gesehen = self._eingegeben(seite, daten)
                for runde in range(4):
                    if runde == 0 or wuerfel.random() < 0.3:
                        self._tippen(wuerfel, seite, daten)
                    if wuerfel.random() < 0.7:
                        self._anderer(wuerfel, seite, daten)
                    if wuerfel.random() < 0.25:
                        daten = self._eingabefehler(wuerfel, seite, pfad, daten)
                    if wuerfel.random() < 0.15:
                        daten = self._neu_angemeldet(seite, pfad, daten)
                    daten = self._schicken(wuerfel, seite, pfad, daten, stoeren=True)
                    if daten is None:
                        break
                # Bewusst weiter gespeichert, ohne dass jemand dazwischenkommt: Jede Eingabe kommt an.
                for _ in range(4):
                    if daten is None:
                        break
                    for name in [n for n, wert in daten.items() if n.startswith("abbruch") and wert == "ohne_grund"]:
                        daten[name] = "krankheit"  # „ohne Grund“ lässt sich nicht neu wählen
                    daten = self._schicken(wuerfel, seite, pfad, daten, stoeren=False)
                self.assertIsNone(daten)
        for fall in ("konflikt", "nicht gespeichert", "weggefallen", "abgebrochen", "bestätigt", "mitbetroffen", "mit Haken", "ohne Haken",
                     "offen nach Eingabefehler", "offen nach Abbrechen", "offen nach Anmeldung", "einst offen"):
            self.assertGreater(self.zaehler[fall], 0, self.zaehler)


    def test_allein_nennt_die_tabelle_niemand_anderen(self):
        """Speichert sonst niemand, kommt jede Änderung eines anderen Starts von der eigenen Eingabe."""
        self.zaehler, neutral = Counter(), 0
        self.disziplinen = {self.dk: [self.T, self.F, self.B], self.ed: [self.F], self.ed_zweit: [self.T], self.zweithund: [self.F]}
        for lauf in range(self.LAEUFE):
            wuerfel = random.Random(f"allein-{self.SAAT}-{lauf}")
            with self.subTest(saat=self.SAAT, lauf=lauf):
                seite = ("tabelle", self.ed, self.F)
                daten = _FormularLeser_daten(self._html("/ergebnisse"))
                for _ in range(4):
                    self._tippen(wuerfel, seite, daten)
                    antwort, gefragt = self.client.post("/ergebnisse", data=daten), 0
                    while 'name="dq_kennung"' in antwort.data.decode():
                        gefragt += 1
                        self.assertLess(gefragt, 3, "Die Bestätigungsseite kommt immer wieder")
                        html = antwort.data.decode()
                        umfang = {n: wuerfel.choice(("alle", "hund")) for n in re.findall(r'name="(dq_umfang_\d+)"', html)}
                        antwort = self.client.post("/ergebnisse", data={**_FormularLeser_daten(html), **umfang})
                    html = antwort.data.decode()
                    self.assertNotIn("jemand anderem", html)
                    neutral += "wurde inzwischen etwas geändert" in html
                    daten = _FormularLeser_daten(html if antwort.status_code == 200 else self._html("/ergebnisse"))
        self.assertGreater(neutral, 0)


class TestDisziplinwahl(_AppWebTestBasis):
    """Disziplinwahl in der Teilnehmerliste (Marco 29.12.2026): Liste, „offen“, Zählstand und der Link zum nächsten
    offenen Start richten sich nach dem, was der Richter richtet. Nur erfundene Daten."""

    T, F, B = db.ALLE_DISZIPLINEN

    def setUp(self):
        super().setUp()
        db.set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        self.dk = self._start("Probe", "Bello", 1)
        self.f1 = self._start("Muster", "Rex", 2, self.F)
        self.t1 = self._start("Muster", "Rex", 3, self.T)
        self.b1 = self._start("Beispiel", "Luna", 4, self.B)
        self.dk2 = self._start("Rotdorn", "Nika", 5)
        self.t2 = self._start("Weissdorn", "Emma", 6, self.T)
        self._anmelden()

    def _start(self, name, hund, nr, disziplin=None) -> int:
        return db.add_teilnehmer(self.conn, db.NeuerTeilnehmer(
            nachname=name, vorname="Kim", rufname_hund=hund, art="ED" if disziplin else "DK", stufe=1,
            disziplin=disziplin, startnummer=nr))

    def _html(self, pfad="/teilnehmer") -> str:
        antwort = self.client.get(pfad, follow_redirects=True)
        self.assertEqual(antwort.status_code, 200)
        return _leerraum_einfach(antwort.data.decode())

    def _waehlen(self, *disziplinen, **weitere) -> str:
        antwort = self.client.post("/disziplinwahl", data={"disziplinen": ",".join(disziplinen), **weitere}, follow_redirects=True)
        self.assertEqual(antwort.status_code, 200)
        return _leerraum_einfach(antwort.data.decode())

    @staticmethod
    def _gezeigt(html: str) -> list[int]:
        return [int(i) for i in re.findall(r'<a class="teilnehmer-zeile" href="/teilnehmer/(\d+)"', html)]

    @staticmethod
    def _naechster(html: str) -> int | None:
        treffer = re.search(r'<a class="knopf" href="/teilnehmer/(\d+)">Nächster offener Start', html)
        return int(treffer.group(1)) if treffer else None

    @staticmethod
    def _knoepfe(html: str) -> dict[str, tuple[str, bool]]:
        """Beschriftung -> (Wert, gedrückt) der Knöpfe zur Disziplinwahl."""
        return {re.sub(r"<[^>]+>", "", text).strip(): (wert, gedrueckt == "true") for wert, gedrueckt, text in re.findall(
            r'<button type="submit" name="disziplinen" value="([^"]*)" aria-pressed="(true|false)"[^>]*>(.*?)</button>', html)}

    def _status(self, html: str, tid: int) -> str:
        return re.search(rf'href="/teilnehmer/{tid}">.*?<span class="status status-(\w+)">(?:<svg.*?</svg>)?(.*?)</span>', html).group(1, 2)

    # --- ohne Wahl ---

    def test_ohne_wahl_wie_bisher(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 40, 30)
        html = self._html()
        self.assertEqual(self._gezeigt(html), [self.dk, self.f1, self.t1, self.b1, self.dk2, self.t2])
        self.assertIn("0 von 6 bewertet, 6 offen", html)
        self.assertEqual(self._status(html, self.dk), ("teilweise", "teilweise (1 von 3)"))
        self.assertEqual(self._naechster(html), self.dk)
        self.assertIn(">Alle 6</a>", html)
        self.assertIn(">Nur offene 6</a>", html)
        for text in ("Du siehst nur", "Alle zeigen", ">Auswahl "):
            self.assertNotIn(text, html)
        self.assertIn("Kein Teilnehmer passt zu „gibtesnicht“.", self._html("/teilnehmer?q=gibtesnicht"))

    # --- mit Wahl ---

    def test_knoepfe_waehlen_eine_und_mehrere(self):
        knoepfe = self._knoepfe(self._html())
        self.assertEqual(knoepfe, {"Trümmer": (self.T, False), "Fläche": (self.F, False), "Behältnisse": (self.B, False)})
        html = self._waehlen(knoepfe["Trümmer"][0])
        self.assertEqual(self._gezeigt(html), [self.dk, self.t1, self.dk2, self.t2])
        self.assertIn("Trümmerfeld: 4 von 4 offen", html)
        self.assertIn("Du siehst nur 4 von 6 Starts.", html)
        self.assertIn("Alle zeigen", html)
        knoepfe = self._knoepfe(html)
        self.assertEqual(knoepfe, {"Trümmer": ("", True), "Fläche": (f"{self.T},{self.F}", False),
                                   "Behältnisse": (f"{self.T},{self.B}", False)})
        html = self._waehlen(knoepfe["Behältnisse"][0])
        self.assertEqual(self._gezeigt(html), [self.dk, self.t1, self.b1, self.dk2, self.t2])
        self.assertIn("Trümmerfeld und Behältnisstrecke: 5 von 5 offen", html)
        self.assertIn("Du siehst nur 5 von 6 Starts.", html)
        knoepfe = self._knoepfe(html)
        self.assertEqual(knoepfe["Trümmer"], (self.B, True))
        # Die Wahl bleibt beim Blättern bestehen; „Alle zeigen“ hebt sie auf.
        self.assertEqual(self._gezeigt(self._html()), [self.dk, self.t1, self.b1, self.dk2, self.t2])
        self.assertEqual(len(self._gezeigt(self._waehlen())), 6)
        self.assertNotIn("Du siehst nur", self._html())

    def test_alle_disziplinen_sind_keine_einschraenkung(self):
        html = self._waehlen(self.T, self.F, self.B)
        self.assertEqual(len(self._gezeigt(html)), 6)
        self.assertIn("0 von 6 bewertet, 6 offen", html)
        self.assertNotIn("Du siehst nur", html)
        self.assertFalse(any(gedrueckt for _, gedrueckt in self._knoepfe(html).values()))

    def test_dreikampf_ist_fertig_wenn_die_gewaehlte_disziplin_fertig_ist(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 40, 30)
        html = self._waehlen(self.T)
        self.assertIn("Trümmerfeld: 3 von 4 offen", html)
        self.assertEqual(self._status(html, self.dk), ("fertig", "Trümmerfeld gespeichert"))
        self.assertEqual(self._status(html, self.dk2), ("offen", "offen"))
        self.assertEqual(self._naechster(html), self.t1)
        self.assertEqual(self._gezeigt(self._html("/teilnehmer?offen=1")), [self.t1, self.dk2, self.t2])
        # Für die Fläche ist derselbe Start noch gar nicht angefangen, für beide zusammen teilweise.
        html = self._waehlen(self.F)
        self.assertEqual(self._status(html, self.dk), ("offen", "offen"))
        self.assertEqual(self._naechster(html), self.dk)
        html = self._waehlen(self.T, self.F)
        self.assertEqual(self._status(html, self.dk), ("teilweise", "teilweise (1 von 2)"))
        self.assertIn("Trümmerfeld und Flächensuche: 5 von 5 offen", html)
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 40, 30)
        html = self._html()
        self.assertEqual(self._status(html, self.dk), ("fertig", "Trümmerfeld und Flächensuche gespeichert"))
        self.assertIn("4 von 5 offen", html)

    def test_nur_die_suche_eingetragen_ist_noch_offen(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 40, None)
        html = self._waehlen(self.T)
        self.assertEqual(self._status(html, self.dk), ("teilweise", "teilweise"))
        self.assertIn("Trümmerfeld: 4 von 4 offen", html)

    def test_einzelstart_zeigt_weiter_die_punkte(self):
        db.eintragen_ergebnis(self.conn, self.t1, self.T, 40, 30)
        self.assertEqual(self._status(self._waehlen(self.T), self.t1), ("fertig", "bewertet: 70 Punkte"))

    def test_abbruch_und_disqualifikation_sind_erledigt(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.F, 30, 10)
        db.setze_ergebnis_status(self.conn, self.dk, False, True, abbruch_grund="krankheit")
        db.setze_ergebnis_status(self.conn, self.dk2, True, False)
        html = self._waehlen(self.T)
        self.assertIn("Trümmerfeld: 2 von 4 offen, 1 Abbruch, 1 disqualifiziert", html)
        self.assertEqual(self._status(html, self.dk), ("abbruch", "Abbruch: Teilbewertung 40 Punkte"))
        self.assertEqual(self._status(html, self.dk2)[0], "dq")
        self.assertEqual(self._gezeigt(self._html("/teilnehmer?offen=1")), [self.t1, self.t2])

    def test_alles_erledigt(self):
        for tid in (self.dk, self.dk2, self.t1, self.t2):
            db.eintragen_ergebnis(self.conn, tid, self.T, 40, 30)
        html = self._waehlen(self.T, offen="1")
        self.assertEqual(self._gezeigt(html), [])
        self.assertIn("In deiner Auswahl (Trümmerfeld) ist kein Start mehr offen.", html)
        self.assertIsNone(self._naechster(html))
        self.assertIn("Alle zeigen", html)

    # --- Suche ---

    def test_suche_sagt_wenn_treffer_ausserhalb_der_wahl_liegen(self):
        self._waehlen(self.T)
        html = self._html("/teilnehmer?q=luna")
        self.assertEqual(self._gezeigt(html), [])
        self.assertIn("In der ganzen Liste gibt es zu „luna“ 1 Treffer.", html)
        self.assertIn("Kein Teilnehmer in deiner Auswahl (Trümmerfeld) passt zu „luna“.", html)
        # „Alle zeigen“ behält die Suche
        self.assertEqual(self._gezeigt(self._waehlen(q="luna")), [self.b1])
        self._waehlen(self.T)
        self.assertNotIn("In der ganzen Liste", self._html("/teilnehmer?q=gibtesnicht"))
        self.assertIn("In der ganzen Liste gibt es zu „4“ 1 Treffer.", self._html("/teilnehmer?q=4"))
        # nur ein Teil der Treffer gehört zur Wahl
        html = self._html("/teilnehmer?q=rex")
        self.assertEqual(self._gezeigt(html), [self.t1])
        self.assertIn("Wegen deiner Auswahl fehlt hier 1 Treffer.", html)
        self.assertIn("Du siehst nur 4 von 6 Starts.", self._html("/teilnehmer?q=emma"))

    def test_suche_mit_nur_offene_findet_den_fertigen_dreikampf(self):
        db.eintragen_ergebnis(self.conn, self.dk, self.T, 40, 30)
        self._waehlen(self.T)
        html = self._html("/teilnehmer?q=1&offen=1")
        self.assertIn("(Trümmerfeld, nur offene) passt zu „1“", html)
        hinweis = re.search(r'<form class="wahl-hinweis".*?</form>', html).group()
        self.assertIn("In der ganzen Liste gibt es zu „1“ 1 offenen Treffer.", hinweis)
        self.assertIn('name="offen"', hinweis)
        self.assertEqual(self._gezeigt(self._waehlen(q="1", offen="1")), [self.dk])  # „Alle zeigen“: ohne Wahl noch offen
        # Steht schon ein Treffer da, zählen nur die, die „Alle zeigen“ mit „Nur offene“ dazubringt.
        self._waehlen(self.T)
        self.assertIn("Wegen deiner Auswahl fehlt hier 1 Treffer.", self._html("/teilnehmer?q=rex&offen=1"))
        db.eintragen_ergebnis(self.conn, self.f1, self.F, 40, 30)
        self.assertIn("Du siehst nur 4 von 6 Starts.", self._html("/teilnehmer?q=rex&offen=1"))
        # Fertig und nicht in der Wahl: den blendet schon „Nur offene“ aus, „Alle zeigen“ brächte ihn nicht.
        self.assertNotIn("In der ganzen Liste", self._html("/teilnehmer?q=2&offen=1"))

    def test_suche_wird_maskiert(self):
        self._start("<b>Muster", "Rex", 9, self.F)
        self._waehlen(self.T)
        html = self._html("/teilnehmer?q=" + quote("<b>"))
        self.assertIn("In der ganzen Liste gibt es zu „&lt;b&gt;“ 1 Treffer.", html)
        self.assertNotIn("„<b>", html)

    # --- Link zum nächsten offenen Start ---

    def test_naechster_nach_einzelseite(self):
        self._waehlen(self.T)
        daten = {**_FormularLeser_daten(self.client.get(f"/teilnehmer/{self.dk}").data.decode()),
                 f"suche_{self.T}": "40", f"anzeige_{self.T}": "30"}
        html = _leerraum_einfach(self.client.post(f"/teilnehmer/{self.dk}", data=daten, follow_redirects=True).data.decode())
        self.assertIn("Gespeichert: Start-Nr. 1", html)
        self.assertIn("Trümmerfeld: 3 von 4 offen", html)
        self.assertEqual(self._naechster(html), self.t1)
        # ab einem Start, der nicht zur Wahl gehört, geht es nach dessen Nummer weiter
        self.assertEqual(self._naechster(self._html(f"/teilnehmer?gespeichert={self.b1}&aenderung=1")), self.dk2)
        self.assertEqual(self._naechster(self._html(f"/teilnehmer?gespeichert={self.t2}&aenderung=1")), self.t1)

    def test_naechster_nach_dem_bogen(self):
        self._waehlen(self.T)
        for von, pfad in (("teilnehmer", f"/teilnehmer/{self.dk}"), ("liste", "/teilnehmer")):
            with self.subTest(von=von):
                bogen = f"/bewertungsbogen/{self.dk}/{quote(self.T)}?von={von}"
                daten = {**_FormularLeser_daten(self.client.get(bogen).data.decode()), "weiter": "tabelle",
                         f"suche_{self.T}_{self.dk}": "41" if von == "liste" else "40", f"anzeige_{self.T}_{self.dk}": "30"}
                antwort = self.client.post(bogen, data=daten)
                self.assertEqual(urlsplit(antwort.headers["Location"]).path, pfad)
                self.assertEqual(self._naechster(self._html(antwort.headers["Location"])), self.t1)
        # Ohne Wahl ist der nächste offene Start der Flächensuche an der Reihe.
        self._waehlen()
        self.assertEqual(self._naechster(self._html(f"/teilnehmer/{self.dk}?gespeichert=1")), self.f1)

    # --- wie lange die Wahl gilt ---

    def test_abmelden_hebt_die_wahl_auf(self):
        self._waehlen(self.T)
        self.client.post("/logout")
        self._anmelden()
        self.assertEqual(len(self._gezeigt(self._html())), 6)

    def test_terminwechsel_hebt_die_wahl_auf(self):
        self.termine.append(_termin_info("termin_zwei"))
        self._waehlen(self.T)
        self.client.post("/termin-waehlen", data={"schema_name": _TEST_SCHEMA})  # derselbe Termin: kein Wechsel
        self.assertEqual(len(self._gezeigt(self._html())), 4)
        self.client.post("/termin-waehlen", data={"schema_name": "termin_zwei"})
        self.assertEqual(len(self._gezeigt(self._html())), 6)
        self.client.post("/termin-waehlen", data={"schema_name": _TEST_SCHEMA})  # und kommt nicht wieder
        self.assertEqual(len(self._gezeigt(self._html())), 6)

    def test_wechsel_zum_termin_eines_formulars_hebt_die_wahl_auf(self):
        self.termine.append(_termin_info("termin_zwei"))
        self._waehlen(self.T)
        daten = {**_FormularLeser_daten(self.client.get(f"/teilnehmer/{self.dk}").data.decode()),
                 "termin": "termin_zwei", "termin_wechseln": "1"}
        self.assertEqual(self.client.post(f"/teilnehmer/{self.dk}", data=daten).status_code, 200)
        self.assertEqual(len(self._gezeigt(self._html())), 6)

    def test_einziger_neuer_termin_hebt_die_wahl_auf(self):
        self._waehlen(self.T)
        self._html("/termin-waehlen")  # „Termin wechseln“ bei nur einem Termin: kein Wechsel
        self.assertEqual(len(self._gezeigt(self._html())), 4)
        self.termine = [_termin_info("termin_zwei")]
        self._html("/termin-waehlen")
        self.assertEqual(len(self._gezeigt(self._html())), 6)

    def test_geloeschter_termin_hebt_die_wahl_auf(self):
        self._waehlen(self.T)
        pfad = f"/admin/termine/{_TEST_SCHEMA}/loeschen"
        seite = self.client.post(pfad).data.decode()
        self.assertIn("6 Starts", _leerraum_einfach(seite))  # die Rückfrage zählt immer alle
        self.client.post(pfad, data={**_FormularLeser_daten(seite), "bestaetigt": "1"})
        self.assertEqual(self.geloeschte_termine, [_TEST_SCHEMA])
        with self.client.session_transaction() as sitzung:
            self.assertNotIn("disziplinwahl", sitzung)

    def test_nicht_mehr_vorhandener_termin_hebt_die_wahl_auf(self):
        self._waehlen(self.T)
        with patch.object(db, "oeffne_termin_postgres", side_effect=RuntimeError("weg")), \
                self.assertLogs(app_web.app.logger, "ERROR"):
            self.client.get("/teilnehmer")
        with self.client.session_transaction() as sitzung:
            self.assertNotIn("disziplinwahl", sitzung)

    # --- ungültige Anfragen ---

    def test_ungueltige_werte_werden_ignoriert(self):
        self._waehlen(self.T)
        for wert in ("Quatsch", "<script>", ",,", "Trümmer"):
            with self.subTest(wert=wert):
                self.assertEqual(len(self._gezeigt(self._waehlen(wert))), 4)  # die bisherige Wahl bleibt
        self.assertEqual(self.client.post("/disziplinwahl").status_code, 302)
        self.assertEqual(len(self._gezeigt(self._html())), 4)
        self.assertEqual(self._gezeigt(self._waehlen("Quatsch", self.B, self.B)), [self.dk, self.b1, self.dk2])
        self.assertEqual(self.client.get("/disziplinwahl").status_code, 405)
        for gemerkt in ("kaputt", {"termin": _TEST_SCHEMA}, {"termin": _TEST_SCHEMA, "disziplinen": ["Quatsch", 5]},
                        {"termin": _TEST_SCHEMA, "disziplinen": 7}, {"termin": "termin_zwei", "disziplinen": [self.T]}):
            with self.client.session_transaction() as sitzung:
                sitzung["disziplinwahl"] = gemerkt
            self.assertEqual(len(self._gezeigt(self._html())), 6, gemerkt)

    def test_seite_eines_anderen_termins_aendert_nichts(self):
        self._waehlen(self.T)
        html = self._waehlen(self.B, termin="termin_zwei")
        self.assertIn("Die Seite gehörte zu einem anderen Termin.", html)
        self.assertEqual(self._gezeigt(html), [self.dk, self.t1, self.dk2, self.t2])

    def test_ohne_csrf_token_oder_anmeldung(self):
        self._waehlen(self.T)
        antwort = FlaskClient.post(self.client, "/disziplinwahl", data={"disziplinen": self.B, "termin": _TEST_SCHEMA})
        self.assertEqual(antwort.status_code, 403)
        self.assertEqual(self._gezeigt(self._html()), [self.dk, self.t1, self.dk2, self.t2])
        fremd = app_web.app.test_client()
        antwort = fremd.post("/disziplinwahl", data={"disziplinen": self.T})
        self.assertEqual((antwort.status_code, antwort.headers["Location"]), (302, "/"))
        with fremd.session_transaction() as sitzung:
            self.assertNotIn("disziplinwahl", sitzung)

    # --- Angebot ---

    def test_nur_angebotene_disziplinen(self):
        for tid in (self.dk, self.dk2, self.b1):
            db.delete_teilnehmer(self.conn, tid)
        self.assertEqual(set(self._knoepfe(self._html())), {"Trümmer", "Fläche"})
        self.assertEqual(len(self._gezeigt(self._waehlen(self.B))), 3)  # nicht (mehr) angeboten: keine Einschränkung
        self.assertEqual(len(self._gezeigt(self._waehlen(self.F))), 1)
        db.delete_teilnehmer(self.conn, self.f1)  # nur noch das Trümmerfeld
        html = self._html()
        self.assertEqual(self._knoepfe(html), {})
        self.assertNotIn("Was richtest du?", html)
        self.assertEqual(self._gezeigt(html), [self.t1, self.t2])
        self.assertIn("0 von 2 bewertet, 2 offen", html)


def _FormularLeser_daten(html: str) -> dict:
    leser = _FormularLeser()
    leser.feed(html)
    return leser.daten


if __name__ == "__main__":
    unittest.main(verbosity=2)
