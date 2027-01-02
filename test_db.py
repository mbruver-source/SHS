"""Tests für db.py - Datenschicht + Zusammenspiel mit shs_core."""

import contextlib
import datetime
import io
import json
import os
import pathlib
import random
import shutil
import sqlite3
import subprocess
import tempfile
import logging
import unittest
import zipfile
from collections import Counter
from contextlib import closing
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import container_verwaltung
import db
import web_beleg
from db_testhilfen import patch_db

from db import (
    ALLE_PRUEFUNGEN,
    ANMELDEFORMULAR_HUENDIN,
    ANMELDEFORMULAR_KENNZEICHNUNG_CHIP,
    ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
    ANMELDEFORMULAR_PRUEFUNG_PRAEFIX,
    ANMELDEFORMULAR_RUEDE,
    ANMELDEFORMULAR_TEXTFELDER,
    DISZIPLIN_SPALTEN,
    NOTIZ_MAX,
    NOTIZ_SPALTEN,
    NeuerTeilnehmer,
    anmeldeformular_gegenstand_feld,
    angebotene_pruefungen,
    pruefung_nach_kuerzel,
    pruefungen_als_text,
    TerminInfoPostgres,
    add_teilnehmer,
    add_zeitplan_pause,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    admin_einrichten,
    admin_passwort_setzen,
    aktualisiere_zeitplan_eintrag,
    alle_leistungsklassen,
    automatische_zeitplan_verteilung,
    benutzer_anlegen,
    benutzer_loeschen,
    berechne_auswertung,
    behaeltnis_bedarf,
    behaeltnis_bedarf_zeilentexte,
    behaeltnis_gesamt_text,
    behaeltnis_lk3_texte,
    berechne_behaeltnis_bedarf,
    berechne_teilnehmer_lk_uebersicht,
    berechne_zeitplan,
    berechne_zeitplan_bloecke,
    dateiname_vorschlagen,
    delete_teilnehmer,
    eintragen_ergebnis,
    ergebnisse_je_teilnehmer,
    erstelle_termin_postgres,
    exportiere_termin_nach_postgres,
    gegenstand_fuer_disziplin,
    get_ergebnis,
    get_teilnehmer,
    get_veranstaltung,
    gibt_es_admin,
    hat_erfasste_ergebnisse,
    importiere_ergebnisse_aus_liste,
    moegliche_berichtigungen,
    setze_skizze,
    importiere_ergebnisse_aus_postgres,
    importiere_ergebnisse_nach_startnummer,
    init_db,
    init_db_postgres,
    ist_jugendlicher,
    normalisiere_datum,
    datum_anzeige,
    kopiere_termin_daten,
    liste_benutzer,
    liste_termine,
    oeffne_termin_lesend,
    sortierschluessel_text,
    SCHEMA,
    termin_oeffnen,
    TerminNichtOeffenbar,
    liste_termine_postgres,
    list_teilnehmer,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    lesestand_festhalten,
    loesche_termin_postgres,
    loesche_termin_wenn_unveraendert,
    loesche_zeitplan_eintrag,
    loesche_zeitplan_richter,
    oeffne_termin_postgres,
    benutzer_stand,
    pruefe_login,
    pruefungsgebuehr_fuer_art,
    set_veranstaltung,
    setze_bezahlt,
    setze_ergebnis_status,
    setze_keine_teilnahme,
    setze_notiz,
    tausche_startnummern,
    teilnehmer_fehlende_pflichtangaben,
    teilnehmer_gegenstand_hinweis,
    termine_ordner,
    umbenennen_zeitplan_richter,
    update_teilnehmer,
    verbinde_postgres_server,
    vergebene_startnummern,
    verschiebe_zeitplan_eintrag,
    verschiebe_zeitplan_richter,
    zeitplan_eintrag,
    zeitplan_gruppen,
    zeitplan_gruppen_status,
    zeitplan_richter_aus_veranstaltung_anlegen,
    fehlende_startnummern_vergeben,
    pruefe_startnummer_bereiche,
    pruefungs_kuerzel,
    startnummer_bereiche,
    startnummer_bereiche_als_text,
    startnummer_bereichsgroesse,
    startnummern_entfernen,
    startnummern_wiederherstellen,
    startnummern_zuruecksetzen,
    teilnehmer_sichern,
    teilnehmer_wiederherstellen,
    fehlende_startnummern_je_pruefung,
    bereiche_automatisch_berechnen,
    dk_mindestabstand,
    zeitplan_ueberschneidungen,
    add_zeitplan_pause_bei_allen,
)
from db_import import (
    importiere_anmeldeformular_pdf,
    importiere_teilnehmer_aus_csv,
    importiere_teilnehmer_aus_oma,
    importiere_teilnehmer_stammdaten,
    CSV_IMPORT_SPALTEN,
    exportiere_teilnehmer_csv,
    schreibe_csv_vorlage,
)
from shs_core import ABBRUCH_ABK, ABBRUCH_TEXT, DISQUALIFIZIERT_ABK, DISQUALIFIZIERT_TEXT


class TestDatenbank(unittest.TestCase):
    # Die folgenden drei Klassenattribute/-methoden werden von TestDatenbankPostgres
    # (siehe Dateiende) überschrieben, um genau dieselben Tests zusätzlich gegen eine
    # echte PostgreSQL-Datenbank laufen zu lassen - das stellt sicher, dass die
    # Kernlogik (nicht nur die SQLite-spezifische Desktop-Variante) für die
    # Web-Version tatsächlich funktioniert, ohne den ganzen Testsatz zu duplizieren.

    # sqlite3 und psycopg2 werfen bei einer CHECK-/UNIQUE-Verletzung unterschiedliche
    # Exception-Typen.
    IntegrityErrorTyp = sqlite3.IntegrityError
    # Für die drei test_migration_*-Tests unten: die "id"-Spalten-DDL einer bewusst
    # ohne die neueren Zusatzspalten angelegten "teilnehmer"-Tabelle (simuliert eine
    # ältere Termin-Datei/-Datenbank) - siehe SCHEMA_POSTGRES in db.py für denselben
    # Unterschied im eigentlichen Schema.
    _ID_SPALTE_DDL = "INTEGER PRIMARY KEY AUTOINCREMENT"
    # Ebenfalls dialektabhängig: SQLite kennt bei DROP TABLE kein CASCADE (und braucht
    # auch keins, da Fremdschlüssel hier standardmäßig nicht erzwungen werden); bei
    # PostgreSQL hängt dagegen die "ergebnisse"-Tabelle per Fremdschlüssel an
    # "teilnehmer" - ohne CASCADE schlägt das DROP TABLE in _lege_alte_teilnehmer_tabelle_an()
    # unten dort mit "cannot drop table teilnehmer because other objects depend on it" fehl
    # (in der echten CI gegen einen echten PostgreSQL-Server gefunden, siehe Fortschritt.md).
    _DROP_TEILNEHMER_SQL_ZUSATZ = ""

    def setUp(self):
        # Jeder Test bekommt eine frische, temporäre Termin-Datei.
        fd, self.pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.pfad)  # init_db soll die Datei selbst neu anlegen
        self.conn = init_db(self.pfad)

    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.pfad):
            os.remove(self.pfad)

    def test_status_und_ergebnis_ohne_commit_angabe_sind_dauerhaft(self):
        """Durchsicht 28.11.2026 (Mutationstest): Der Standard `commit=True` von setze_ergebnis_status und
        eintragen_ergebnis wird vom Rückhol-Import und anderen Aufrufern genutzt; nach dem Neuverbinden muss
        der Stand noch da sein."""
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="D", vorname="V", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        setze_ergebnis_status(self.conn, tid, True, False)
        neu = self._neu_verbinden()
        ergebnis = get_ergebnis(neu, tid)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis["anzeige_truemmerfeld"]), (50, 30))
        self.assertTrue(ergebnis["disqualifiziert"])

    def _neu_verbinden(self):
        """Schließt die aktuelle Verbindung und öffnet eine neue auf dieselbe Termin-
        Datei (führt dabei die Migrationen erneut aus) - simuliert, dass die Anwendung
        eine bereits vorhandene, ältere Termin-Datei erneut öffnet. Aktualisiert
        self.conn (auch relevant für tearDown) und gibt die neue Verbindung zusätzlich
        zurück. Von TestDatenbankPostgres überschrieben (dort: neue Verbindung zur
        selben PostgreSQL-Datenbank statt Datei-Neuöffnen)."""
        self.conn.close()
        self.conn = init_db(self.pfad)
        return self.conn

    def _lege_alte_teilnehmer_tabelle_an(self, zusatz_spalten_sql: str = "") -> None:
        """Ersetzt die Tabelle 'teilnehmer' durch eine ältere Fassung ohne die später
        hinzugekommenen Spalten (simuliert eine vor deren Einführung angelegte Termin-
        Datei/-Datenbank) - für die drei test_migration_*-Tests unten. Die id-Spalte ist
        dialektabhängig (siehe _ID_SPALTE_DDL), alles andere ist Standard-SQL und für
        SQLite wie PostgreSQL identisch gültig."""
        self.conn.execute(f"DROP TABLE teilnehmer{self._DROP_TEILNEHMER_SQL_ZUSATZ}")
        # Bei PostgreSQL reißt das obige "DROP TABLE ... CASCADE" auch die Fremdschlüssel-
        # Constraint von "ergebnisse" auf "teilnehmer" mit ab (sie hängt als abhängiges
        # Objekt daran) - die Tabelle "ergebnisse" selbst bleibt dabei aber bestehen, nur
        # OHNE Fremdschlüssel, und würde das für den Rest des gemeinsam genutzten Postgres-
        # Testlaufs auch bleiben, da init_db()/init_db_postgres() sie nur bei Bedarf neu
        # anlegt ("CREATE TABLE IF NOT EXISTS" ist dann ein No-Op, solange die Tabelle noch
        # existiert). Ohne diese Fremdschlüssel-Constraint löscht delete_teilnehmer()
        # (verlässt sich vollständig auf ON DELETE CASCADE, siehe db.py) keine zugehörige
        # ergebnisse-Zeile mehr mit - das führte in der echten CI zu einem falschen
        # "1 != 0" in test_teilnehmer_loeschen_entfernt_auch_ergebnis weiter unten
        # (derselbe gemeinsam genutzte Postgres-Testlauf, alphabetisch nach diesem Test
        # ausgeführt, siehe Fortschritt.md). Deshalb "ergebnisse" hier ebenfalls verwerfen,
        # damit die anschließende _neu_verbinden() sie samt Fremdschlüssel sauber neu
        # anlegt. Unproblematisch für SQLite (dort entsteht durch das DROP TABLE oben
        # ohnehin nie eine echte FK-Constraint) und für beide Dialekte gültiges Standard-
        # SQL (kein CASCADE nötig, da nichts auf "ergebnisse" verweist).
        self.conn.execute("DROP TABLE ergebnisse")
        self.conn.execute(
            f"CREATE TABLE teilnehmer (id {self._ID_SPALTE_DDL}, "
            "nachname TEXT NOT NULL, vorname TEXT NOT NULL, verein TEXT, zwingername TEXT, "
            "rufname_hund TEXT NOT NULL, geschlecht TEXT, schulterhoehe_cm INTEGER, "
            "chip_nr TEXT, art TEXT NOT NULL, stufe INTEGER NOT NULL, disziplin TEXT, "
            "startnummer INTEGER UNIQUE, gegenstand_1 TEXT, gegenstand_2 TEXT, gegenstand_3 TEXT"
            f"{zusatz_spalten_sql})"
        )

    def _lege_alte_ergebnisse_tabelle_an(self) -> None:
        """Ersetzt die Tabelle 'ergebnisse' durch eine ältere Fassung ohne die Status-
        Spalten 'disqualifiziert'/'abbruch' (simuliert eine vor deren Einführung
        angelegte Termin-Datei/-Datenbank) - für
        test_migration_ergaenzt_disqualifiziert_abbruch_spalten_in_alter_ergebnisse_tabelle
        unten. Standard-SQL, für SQLite wie PostgreSQL identisch gültig (keine
        Autoincrement-Spalte hier, siehe _lege_alte_teilnehmer_tabelle_an oben)."""
        self.conn.execute("DROP TABLE ergebnisse")
        self.conn.execute(
            "CREATE TABLE ergebnisse ("
            "teilnehmer_id INTEGER PRIMARY KEY REFERENCES teilnehmer(id), "
            "suche_truemmerfeld INTEGER, anzeige_truemmerfeld INTEGER, "
            "suche_flaechensuche INTEGER, anzeige_flaechensuche INTEGER, "
            "suche_behaeltnis INTEGER, anzeige_behaeltnis INTEGER)"
        )
        self.conn.commit()

    def test_migration_ergaenzt_disqualifiziert_abbruch_spalten_in_alter_ergebnisse_tabelle(self):
        # Nutzerwunsch (21.09.): init_db muss die beiden neuen Status-Spalten in einer
        # bereits vorher angelegten Termin-Datei/-Datenbank nachträglich ergänzen, ohne
        # bestehende Ergebnis-Daten zu verlieren. Bestehende Ergebniszeilen gelten dabei
        # als "weder disqualifiziert noch Abbruch" (Default 0).
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        self._lege_alte_ergebnisse_tabelle_an()
        self.conn.execute(
            "INSERT INTO ergebnisse (teilnehmer_id, suche_truemmerfeld, anzeige_truemmerfeld) "
            "VALUES (?, ?, ?)",
            (tid, 58, 38),
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        ergebnis = get_ergebnis(conn, tid)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 58)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 38)
        self.assertEqual(ergebnis["disqualifiziert"], 0)
        self.assertEqual(ergebnis["abbruch"], 0)
        # berechne_auswertung()/setze_ergebnis_status() funktionieren danach ganz normal weiter.
        fertig, _ausstehend = berechne_auswertung(conn)
        self.assertEqual(fertig[0].wertnote.abkuerzung, "V")
        setze_ergebnis_status(conn, tid, disqualifiziert=True, abbruch=False)
        self.assertEqual(get_ergebnis(conn, tid)["disqualifiziert"], 1)

    def test_migration_ergaenzt_notizspalten_in_alter_ergebnisse_tabelle(self):
        # Notizen zum Bewertungsbogen (18.11.2026): eine ältere Datei ohne die drei Spalten wird beim
        # Öffnen ergänzt, bestehende Werte bleiben, die Notizen sind leer und lassen sich setzen.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        self._lege_alte_ergebnisse_tabelle_an()
        self.conn.execute(
            "INSERT INTO ergebnisse (teilnehmer_id, suche_truemmerfeld, anzeige_truemmerfeld) VALUES (?, ?, ?)",
            (tid, 58, 38),
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        ergebnis = get_ergebnis(conn, tid)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 58)
        for spalte in NOTIZ_SPALTEN.values():
            self.assertIn(spalte, ergebnis)
            self.assertIsNone(ergebnis[spalte])
        setze_notiz(conn, tid, "Flächensuche", "Wind von links")
        self.assertEqual(get_ergebnis(conn, tid)["notiz_flaechensuche"], "Wind von links")
        self.assertEqual(get_ergebnis(conn, tid)["suche_truemmerfeld"], 58)

    def test_migration_ergaenzt_skizzenspalten_in_alter_ergebnisse_tabelle(self):
        # B21 (05.12.2026): ältere Datei ohne die Skizzen-Spalten wird beim Öffnen ergänzt.
        from db import SKIZZEN_SPALTEN, setze_skizze

        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="DK", stufe=3, startnummer=1))
        self._lege_alte_ergebnisse_tabelle_an()
        self.conn.execute("INSERT INTO ergebnisse (teilnehmer_id, suche_truemmerfeld) VALUES (?, ?)", (tid, 41))
        self.conn.commit()
        conn = self._neu_verbinden()
        ergebnis = get_ergebnis(conn, tid)
        for spalte in SKIZZEN_SPALTEN:
            self.assertIsNone(ergebnis[spalte])
        setze_skizze(conn, tid, "Behältnisstrecke", 10, 5)
        ergebnis = get_ergebnis(conn, tid)
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"], ergebnis["suche_truemmerfeld"]),
                         (10, 5, 41))

    def test_setze_skizze_prueft_bereich_je_lk_und_schreibt_nur_ihre_spalten(self):
        from db import pruefe_skizze, setze_skizze, skizze_text

        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        setze_notiz(self.conn, tid, "Trümmerfeld", "bleibt")
        vorher = get_ergebnis(self.conn, tid)
        setze_skizze(self.conn, tid, "Trümmerfeld", "9")
        setze_skizze(self.conn, tid, "Behältnisstrecke", 6, 3)  # LK 1: 6 Behältnisse, 3 Kammern
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual((ergebnis["position_truemmerfeld"], ergebnis["position_behaeltnis"],
                          ergebnis["kammer_behaeltnis"]), (9, 6, 3))
        for spalte in vorher:
            if not spalte.startswith(("position_", "kammer_")):
                self.assertEqual(ergebnis[spalte], vorher[spalte], spalte)
        for disziplin, position, kammer in (("Trümmerfeld", 10, None), ("Trümmerfeld", 0, None),
                                            ("Trümmerfeld", "x", None), ("Trümmerfeld", True, None),
                                            ("Trümmerfeld", 2.5, None), ("Trümmerfeld", 1, 1),
                                            ("Behältnisstrecke", 7, None), ("Behältnisstrecke", 1, 4),
                                            ("Behältnisstrecke", "٣", None), ("Gibt es nicht", 1, None)):
            with self.subTest(disziplin=disziplin, position=position, kammer=kammer):
                with self.assertRaises(ValueError):
                    setze_skizze(self.conn, tid, disziplin, position, kammer)
        self.assertEqual(get_ergebnis(self.conn, tid)["position_truemmerfeld"], 9)
        with self.assertRaises(ValueError):
            setze_skizze(self.conn, 99999, "Trümmerfeld", 1)
        setze_skizze(self.conn, tid, "Behältnisstrecke", "", None)  # keine Angabe löscht
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]), (None, None))
        self.assertEqual(pruefe_skizze("Behältnisstrecke", 3, "10", "5"), (10, 5))
        self.assertEqual(skizze_text("Behältnisstrecke", 3, 2), "Behältnis 3, Kammer 2")
        self.assertEqual(skizze_text("Flächensuche", None), "keine Angabe")

    def test_notiz_spalten_und_grenze(self):
        self.assertEqual(NOTIZ_SPALTEN, {"Trümmerfeld": "notiz_truemmerfeld", "Flächensuche": "notiz_flaechensuche",
                                         "Behältnisstrecke": "notiz_behaeltnis"})
        self.assertEqual(NOTIZ_MAX, 500)
        self.assertEqual(set(NOTIZ_SPALTEN), set(DISZIPLIN_SPALTEN))

    def test_setze_notiz_trimmt_schreibt_nur_ihre_spalte_und_leer_ist_null(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund="krankheit")
        vorher = get_ergebnis(self.conn, tid)

        setze_notiz(self.conn, tid, "Trümmerfeld", "  Hund ging gut mit\nzweite Zeile  ")
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["notiz_truemmerfeld"], "Hund ging gut mit\nzweite Zeile")
        for spalte in vorher:
            if spalte != "notiz_truemmerfeld":
                self.assertEqual(ergebnis[spalte], vorher[spalte], spalte)

        setze_notiz(self.conn, tid, "Trümmerfeld", "   ")
        self.assertIsNone(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"])
        setze_notiz(self.conn, tid, "Behältnisstrecke", "Ä" * NOTIZ_MAX)  # genau an der Grenze
        self.assertEqual(len(get_ergebnis(self.conn, tid)["notiz_behaeltnis"]), NOTIZ_MAX)
        setze_notiz(self.conn, tid, "Behältnisstrecke", None)
        self.assertIsNone(get_ergebnis(self.conn, tid)["notiz_behaeltnis"])

    def test_setze_notiz_fehler_aendern_nichts(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        setze_notiz(self.conn, tid, "Trümmerfeld", "bleibt")
        for disziplin, text in (("Trümmerfeld", "x" * (NOTIZ_MAX + 1)), ("Gibt es nicht", "text"),
                                ("Trümmerfeld", 5), ("Trümmerfeld", b"bytes")):
            with self.subTest(disziplin=disziplin, text=repr(text)[:20]):
                with self.assertRaises(ValueError):
                    setze_notiz(self.conn, tid, disziplin, text)
                self.assertEqual(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"], "bleibt")
        # Die Länge zählt nach dem Trimmen: Leerraum am Rand darf über die Grenze hinausragen.
        setze_notiz(self.conn, tid, "Trümmerfeld", " " + "x" * NOTIZ_MAX + " ")
        with self.assertRaisesRegex(ValueError, "Notiz"):
            setze_notiz(self.conn, tid, "Flächensuche", "x" * (NOTIZ_MAX + 1))
        with self.assertRaises(ValueError):
            setze_notiz(self.conn, 99999, "Trümmerfeld", "unbekannter Teilnehmer")

    def test_setze_notiz_commit_false_und_fehler_rollt_alles_zurueck(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        setze_notiz(self.conn, tid, "Trümmerfeld", "eins", commit=False)
        with self.assertRaises(ValueError):
            setze_notiz(self.conn, tid, "Flächensuche", "x" * (NOTIZ_MAX + 1), commit=False)
        self.assertIsNone(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"])  # offene Transaktion zurückgerollt
        setze_notiz(self.conn, tid, "Trümmerfeld", "zwei", commit=False)
        self.conn.commit()
        self.assertEqual(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"], "zwei")

    def test_setze_notiz_braucht_kein_rowcount_des_cursors(self):
        """Der PostgreSQL-Wrapper (_PostgresCursor) hatte bis 27.12.2026 kein `rowcount`; setze_notiz
        kommt ohne aus (im Container gab es sonst einen 500er beim Speichern einer Notiz, 18.11.2026)."""
        class _CursorOhneRowcount:
            def __init__(self, cursor):
                self._cursor = cursor

            def fetchone(self):
                return self._cursor.fetchone()

            def fetchall(self):
                return self._cursor.fetchall()

        class _VerbindungOhneRowcount:
            def __init__(self, conn):
                self._conn = conn

            def execute(self, *args):
                return _CursorOhneRowcount(self._conn.execute(*args))

            def commit(self):
                self._conn.commit()

            def rollback(self):
                self._conn.rollback()

        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        wrapper = _VerbindungOhneRowcount(self.conn)
        setze_notiz(wrapper, tid, "Trümmerfeld", "über den Wrapper")  # UPDATE-Pfad
        self.assertEqual(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"], "über den Wrapper")
        self.conn.execute("DELETE FROM ergebnisse WHERE teilnehmer_id = ?", (tid,))
        self.conn.commit()
        setze_notiz(wrapper, tid, "Trümmerfeld", "neu angelegt")  # INSERT-Pfad
        self.assertEqual(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"], "neu angelegt")
        with self.assertRaises(ValueError):
            setze_notiz(wrapper, 999999, "Trümmerfeld", "x")

    def test_setze_notiz_legt_fehlende_ergebniszeile_an(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        self.conn.execute("DELETE FROM ergebnisse WHERE teilnehmer_id = ?", (tid,))
        self.conn.commit()
        self.assertIsNone(get_ergebnis(self.conn, tid))
        setze_notiz(self.conn, tid, "Flächensuche", "Notiz ohne Zeile")
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["notiz_flaechensuche"], "Notiz ohne Zeile")
        self.assertEqual((ergebnis["disqualifiziert"], ergebnis["abbruch"]), (0, 0))
        self.assertIsNone(ergebnis["suche_truemmerfeld"])

    def test_notizen_ueberleben_loeschen_und_wiederherstellen_eines_teilnehmers(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        setze_notiz(self.conn, tid, "Trümmerfeld", "Rückgängig-Notiz")
        sicherung = teilnehmer_sichern(self.conn, tid)
        delete_teilnehmer(self.conn, tid)
        self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
        self.assertEqual(get_ergebnis(self.conn, tid)["notiz_truemmerfeld"], "Rückgängig-Notiz")

    def test_veranstaltung_anlegen_und_lesen(self):
        self.assertIsNone(get_veranstaltung(self.conn))
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19", ort="Köppern")
        v = get_veranstaltung(self.conn)
        self.assertEqual(v["verein"], "SGV Köppern e.V.")
        self.assertEqual(v["ort"], "Köppern")

        # Erneutes Setzen überschreibt statt einen zweiten Datensatz anzulegen
        set_veranstaltung(self.conn, verein="Anderer Verein", datum="2026-09-20")
        self.assertEqual(len(self.conn.execute("SELECT * FROM veranstaltung").fetchall()), 1)

    def test_veranstaltung_zusatzfelder_fuer_statistik(self):
        # Werden ohne die Zusatzfelder gesetzt: bleiben None statt zu fehlen.
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19")
        v = get_veranstaltung(self.conn)
        self.assertIsNone(v["vereins_nr"])
        self.assertIsNone(v["pruefungsleiter"])
        self.assertIsNone(v["wertungsrichter_3"])

        set_veranstaltung(
            self.conn, verein="SGV Köppern e.V.", datum="2026-09-19",
            vereins_nr="19010", pruefungsnummer="P-2026-04",
            wertungsrichter_1="A. Muster", wertungsrichter_2="B. Beispiel",
            wertungsrichter_3="C. Vorbild", wertungsrichter_4="D. Vorlage", wertungsrichter_5="E. Original",
            pruefungsleiter="Petra Beispiel",
        )
        v = get_veranstaltung(self.conn)
        self.assertEqual(v["vereins_nr"], "19010")
        self.assertEqual(v["pruefungsnummer"], "P-2026-04")
        self.assertEqual(v["wertungsrichter_1"], "A. Muster")
        self.assertEqual(v["wertungsrichter_2"], "B. Beispiel")
        self.assertEqual(v["wertungsrichter_3"], "C. Vorbild")
        self.assertEqual(v["wertungsrichter_4"], "D. Vorlage")
        self.assertEqual(v["wertungsrichter_5"], "E. Original")
        self.assertEqual(v["pruefungsleiter"], "Petra Beispiel")

    def test_pruefungsgebuehr_je_art_ed_und_dk(self):
        # Ohne hinterlegte Gebühren liefert pruefungsgebuehr_fuer_art None statt zu fehlen.
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19")
        v = get_veranstaltung(self.conn)
        self.assertIsNone(v["pruefungsgebuehr_ed"])
        self.assertIsNone(v["pruefungsgebuehr_dk"])
        self.assertIsNone(pruefungsgebuehr_fuer_art(v, "ED"))
        self.assertIsNone(pruefungsgebuehr_fuer_art(v, "DK"))

        # ED und DK können unterschiedliche Gebühren haben (Prüfungsleitungs-Übersicht).
        set_veranstaltung(
            self.conn, verein="SGV Köppern e.V.", datum="2026-09-19",
            pruefungsgebuehr_ed="12,00", pruefungsgebuehr_dk="18,00",
        )
        v = get_veranstaltung(self.conn)
        self.assertEqual(v["pruefungsgebuehr_ed"], "12,00")
        self.assertEqual(v["pruefungsgebuehr_dk"], "18,00")
        self.assertEqual(pruefungsgebuehr_fuer_art(v, "ED"), "12,00")
        self.assertEqual(pruefungsgebuehr_fuer_art(v, "DK"), "18,00")
        # pruefungsgebuehr_fuer_art kommt auch mit fehlender Veranstaltung klar.
        self.assertIsNone(pruefungsgebuehr_fuer_art(None, "ED"))

    def test_teilnehmer_lk_uebersicht_ohne_teilnehmer(self):
        # Ohne Teilnehmer sind alle Zähler 0 - insbesondere darf
        # leistungsrichter_benoetigt hier NICHT durch eine Division-durch-Null stolpern.
        ergebnis = berechne_teilnehmer_lk_uebersicht(self.conn)
        self.assertEqual(ergebnis["ed"][1], {
            "Trümmerfeld": 0, "Flächensuche": 0, "Behältnisstrecke": 0, "summe": 0, "abteilungen": 0,
        })
        self.assertEqual(ergebnis["ed_summe"], 0)
        self.assertEqual(ergebnis["dk"][1], {"summe": 0, "abteilungen": 0})
        self.assertEqual(ergebnis["dk_summe"], 0)
        self.assertEqual(ergebnis["teilnehmer_gesamt"], 0)
        self.assertEqual(ergebnis["abteilungen_gesamt"], 0)
        self.assertEqual(ergebnis["leistungsrichter_benoetigt"], 0)

    def test_teilnehmer_lk_uebersicht_gemischt(self):
        # Szenario aus der Original-Vorlage ("Übersicht Teilnehmer"): 13 ED-LK1-Teilnehmer
        # in Trümmerfeld, 2 DK-LK1- und 2 DK-LK2-Teilnehmer. Prüft insbesondere die
        # Abteilungen-Zählung (DK = 3 je Teilnehmer) und die daraus resultierende
        # Richterzahl.
        startnummer = 1
        for _ in range(13):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Muster", vorname="ED", rufname_hund="Bello",
                art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=startnummer,
            ))
            startnummer += 1
        for _ in range(2):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Muster", vorname="DK1", rufname_hund="Rex",
                art="DK", stufe=1, startnummer=startnummer,
            ))
            startnummer += 1
        for _ in range(2):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Muster", vorname="DK2", rufname_hund="Luna",
                art="DK", stufe=2, startnummer=startnummer,
            ))
            startnummer += 1

        ergebnis = berechne_teilnehmer_lk_uebersicht(self.conn)
        self.assertEqual(ergebnis["ed"][1]["Trümmerfeld"], 13)
        self.assertEqual(ergebnis["ed"][1]["summe"], 13)
        self.assertEqual(ergebnis["ed"][1]["abteilungen"], 13)
        self.assertEqual(ergebnis["ed_summe"], 13)
        self.assertEqual(ergebnis["dk"][1]["summe"], 2)
        self.assertEqual(ergebnis["dk"][1]["abteilungen"], 6)
        self.assertEqual(ergebnis["dk"][2]["summe"], 2)
        self.assertEqual(ergebnis["dk"][2]["abteilungen"], 6)
        self.assertEqual(ergebnis["dk_summe"], 4)
        self.assertEqual(ergebnis["teilnehmer_gesamt"], 17)
        self.assertEqual(ergebnis["abteilungen_gesamt"], 25)
        self.assertEqual(ergebnis["leistungsrichter_benoetigt"], 1)

    def _behaeltnis_teilnehmer(self, eintraege):
        for startnummer, (stufe, art, disziplin) in enumerate(eintraege, start=1):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"T{startnummer}", vorname="X", rufname_hund="H",
                art=art, stufe=stufe, disziplin=disziplin, startnummer=startnummer,
            ))

    def test_behaeltnis_bedarf_ohne_teilnehmer(self):
        bedarf = berechne_behaeltnis_bedarf(self.conn)
        self.assertEqual([(k["bezeichnung"], k["starts"], k["von"], k["bis"]) for k in bedarf["klassen"]],
                         [("LK 1", 0, 0, 0), ("LK 2", 0, 0, 0), ("LK 3", 0, 0, 0)])
        self.assertEqual([behaeltnis_bedarf_zeilentexte(z) for z in bedarf["zeilen"]],
                         [["LK 1", *"00000"], ["LK 2", *"00000"], ["LK 3", *"00000"]])
        self.assertEqual(bedarf["gesamt"], [0])
        self.assertEqual(behaeltnis_gesamt_text(bedarf), "Alle Klassen zusammen: 0 Behältnisse")

    def test_behaeltnis_bedarf_formeln(self):
        """Marco 23.12.2026: LK 1 5+n, LK 2 7+n; LK 3 neue PO 9+n, 9+n+3, 9+n+3n, bis 31.12.2026
        9+n, 9+n+1, 9+n+n; 0 Starts ergibt 0."""
        for n, lk1, lk2, alt, neu in (
            (0, 0, 0, [0], [0]), (1, 6, 8, [10, 11, 11], [10, 13, 13]), (2, 7, 9, [11, 12, 13], [11, 14, 17]),
            (60, 65, 67, [69, 70, 129], [69, 72, 249]),
        ):
            for neue_po, lk3 in ((False, alt), (True, neu)):
                with self.subTest(n=n, neue_po=neue_po):
                    bedarf = behaeltnis_bedarf({1: n, 2: n, 3: n}, neue_po)
                    self.assertEqual([z["gesamt"] for z in bedarf["zeilen"]], [lk1, lk2, *lk3])
                    self.assertEqual([(k["von"], k["bis"]) for k in bedarf["klassen"]],
                                     [(lk1, lk1), (lk2, lk2), (min(lk3), max(lk3))])
                    self.assertEqual(bedarf["gesamt"], sorted({lk1 + lk2 + wert for wert in lk3}))
                    for z in bedarf["zeilen"]:
                        self.assertEqual(z["leer"] + z["mit_gegenstand"] + z["verleitung"], z["gesamt"])

    def test_behaeltnis_bedarf_zaehlt_ed_behaeltnis_und_dk(self):
        # ED Trümmerfeld/Flächensuche zählen nicht mit, DK schon (Beispiel vom 25.09.2026).
        self._behaeltnis_teilnehmer([
            (1, "ED", "Behältnisstrecke"), (1, "DK", None), (1, "ED", "Flächensuche"),
            (2, "ED", "Behältnisstrecke"), (2, "ED", "Behältnisstrecke"), (2, "DK", None),
            (3, "ED", "Behältnisstrecke"), (3, "ED", "Behältnisstrecke"), (3, "DK", None), (3, "DK", None),
            (3, "ED", "Trümmerfeld"),
        ])
        for datum, lk3 in (("2026-12-31", [13, 14, 17]), ("2027-01-01", [13, 16, 25])):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="Testverein", datum=datum)
                bedarf = berechne_behaeltnis_bedarf(self.conn)
                self.assertEqual([k["starts"] for k in bedarf["klassen"]], [2, 3, 4])
                self.assertEqual([z["gesamt"] for z in bedarf["zeilen"]], [7, 10, *lk3])
                self.assertEqual(bedarf["gesamt"], [17 + wert for wert in lk3])
        self.assertEqual(behaeltnis_gesamt_text(bedarf),
                         "Alle Klassen zusammen: 30, 33 oder 42 Behältnisse, je nach Verleitung in LK 3")
        self.assertEqual(behaeltnis_bedarf_zeilentexte(bedarf["zeilen"][4]),
                         ["LK 3, separat, unterschiedliche Suchgegenstände", "4", "9", "4", "12", "25"])

    def test_behaeltnis_gesamt_ohne_doppelte_werte(self):
        """Bei einem Start in LK 3 sind „für alle dieselben“ und „für jeden eigene“ gleich viele."""
        self.assertEqual(behaeltnis_gesamt_text(behaeltnis_bedarf({3: 1}, True)),
                         "Alle Klassen zusammen: 10 oder 13 Behältnisse, je nach Verleitung in LK 3")
        self.assertEqual(behaeltnis_gesamt_text(behaeltnis_bedarf({1: 2, 2: 1}, True)),
                         "Alle Klassen zusammen: 15 Behältnisse")

    def test_behaeltnis_lk3_texte_je_po(self):
        """Marco 23.12.2026 (Runde 5): Fälle und Satz vor und nach dem Stichtag gleich, nur der Titel nicht."""
        self.assertEqual(behaeltnis_lk3_texte(True)["titel"],
                         "LK 3 hängt davon ab, wo die Verleitungen (materialähnliche Gegenstände) liegen")
        self.assertEqual(behaeltnis_lk3_texte(False)["titel"],
                         "LK 3 hängt davon ab, wo die Verleitung (Material-/baugleicher Gegenstand) liegt")
        for neue_po in (False, True):
            texte = behaeltnis_lk3_texte(neue_po)
            self.assertEqual(texte["faelle"], ("in vorhandenen Behältnissen", "separat, gleiche Suchgegenstände",
                                               "separat, unterschiedliche Suchgegenstände"))
            self.assertEqual(texte["hinweis"],
                             "Die materialähnlichen Gegenstände richten sich nach dem Suchgegenstand. Bei "
                             "unterschiedlichen Suchgegenständen braucht jeder Start eigene. Ob sie in zusätzlichen "
                             "Behältnissen bereitliegen, bitte mit dem Richter klären.")

    def test_behaeltnis_spaltenbeschriftungen(self):
        from db import BEHAELTNIS_BEDARF_SPALTEN
        self.assertEqual(BEHAELTNIS_BEDARF_SPALTEN,
                         ["Klasse", "Starts", "leer", "mit Gegenstand", "Verleitung", "zusammen"])

    def test_verleitungen_nach_po(self):
        """PO6: Hinweise der alten Vorlagen bzw. Wortlaut der neuen PO (12.1 bis 12.3), gleiche Schlüssel."""
        from db import VERLEITUNGEN, VERLEITUNGEN_2027, verleitungen
        self.assertIs(verleitungen(False), VERLEITUNGEN)
        self.assertIs(verleitungen(True), VERLEITUNGEN_2027)
        self.assertEqual(set(VERLEITUNGEN_2027), set(VERLEITUNGEN))
        for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            self.assertIsNone(VERLEITUNGEN_2027[(disziplin, 1)])
            self.assertIn("drei materialähnliche Gegenstände", VERLEITUNGEN_2027[(disziplin, 3)])
        self.assertTrue(all("Futter" not in (text or "") for text in VERLEITUNGEN_2027.values()))
        # Vollständiger Wortlaut (VDH PO-SHS 12.1 bis 12.3, Marco 15.12.2026), damit jede Änderung auffällt.
        eigengeruch_versteck = (
            "Eigengeruchsverleitung, der SHS-R bestimmt, welches Versteck durch den Hundeführer anzufassen ist. "
            "Mit beiden Händen (Handinnenflächen) muss das genannte Versteck ca. {} Sek. mit dem Eigengeruch des "
            "Hundeführers{}")  # B9e (Marco 16.12.2026): Genitiv-s ergänzt, sonst Wortlaut der PO
        eigengeruch_behaeltnis = (
            "die Eigengeruchsverleitung ist an den Seitenwänden eines Behältnisses anzubringen, wobei der SHS-R "
            "bestimmt, welche{} {} anzufassen ist. Mit beiden Händen (Handinnenflächen) muss {} genannte {} ca. {} "
            "Sek. mit dem Eigengeruch des Hundeführers bis zur Richtererwiderung kontaminiert werden.")
        verleitungen_lk2 = "{} verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände)"
        material = "drei materialähnliche Gegenstände zur Differenzierung"
        self.assertEqual(VERLEITUNGEN_2027, {
            ("Trümmerfeld", 1): None,
            ("Trümmerfeld", 2): verleitungen_lk2.format(5) + " • " + eigengeruch_versteck.format(
                3, " bis zur Richtererwiderung kontaminiert werden."),
            ("Trümmerfeld", 3): "10 verschiedene Verleitungen (5 Spielzeug und 5 Ausbildungsgegenstände) • "
                                + material + " • " + eigengeruch_versteck.format(
                                    5, ", bis Richtererwiderung kontaminiert werden."),
            ("Flächensuche", 1): None,
            ("Flächensuche", 2): verleitungen_lk2.format(5),
            ("Flächensuche", 3): material + " • 10 verschiedene Verleitungen (5 Spielzeuge und 5 Ausbildungsgegenstände)",
            ("Behältnisstrecke", 1): None,
            ("Behältnisstrecke", 2): verleitungen_lk2.format(2) + " • "
                                     + eigengeruch_behaeltnis.format("r", "Eimer", "der", "Eimer", 3)
                                     + " • die Verleitungseimer werden variabel in der Behältnisstrecke positioniert",
            ("Behältnisstrecke", 3): material + ", die sich in drei Behältnissen befinden • "
                                     + verleitungen_lk2.format(4) + " • "
                                     + eigengeruch_behaeltnis.format("s", "Behältnis", "das", "Behältnis", 5)
                                     + " • die Verleitungsbehältnisse werden variabel in der Behältnisstrecke "
                                       "positioniert",
        })

    def test_verleitungen_pdf_fassung(self):
        """PO6 (Marco 15.12.2026, Variante c): Im PDF ist nur die Anleitung zur Eigengeruchsverleitung der
        Behältnisstrecke gekürzt, damit DK-Seite 2 im Grenzfall bei zwei Seiten bleibt; der Online-Bogen zeigt
        den vollständigen Wortlaut."""
        from db import VERLEITUNGEN, VERLEITUNGEN_2027, VERLEITUNGEN_2027_PDF, verleitungen
        self.assertIs(verleitungen(True, pdf=True), VERLEITUNGEN_2027_PDF)
        self.assertIs(verleitungen(False, pdf=True), VERLEITUNGEN)
        abweichend = {k for k in VERLEITUNGEN_2027 if VERLEITUNGEN_2027_PDF[k] != VERLEITUNGEN_2027[k]}
        self.assertEqual(abweichend, {("Behältnisstrecke", 2), ("Behältnisstrecke", 3)})
        self.assertEqual(VERLEITUNGEN_2027_PDF[("Behältnisstrecke", 2)],
                         "2 verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände) • die "
                         "Eigengeruchsverleitung ist an den Seitenwänden eines Behältnisses anzubringen (ca. 3 Sek.) • "
                         "die Verleitungseimer werden variabel in der Behältnisstrecke positioniert")
        self.assertEqual(VERLEITUNGEN_2027_PDF[("Behältnisstrecke", 3)],
                         "drei materialähnliche Gegenstände zur Differenzierung, die sich in drei Behältnissen "
                         "befinden • 4 verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände) • "
                         "Eigengeruchsverleitung (ca. 5 Sek.) • die Verleitungsbehältnisse werden variabel in der "
                         "Behältnisstrecke positioniert")

    def test_po6_ohne_oder_mit_unlesbarem_datum_gilt_die_alte_po(self):
        """PO6: ohne Veranstaltung oder mit unlesbarem Datum rechnet LK 3 mit einer Verleitung."""
        from db import neue_po_gilt_fuer_veranstaltung
        self._behaeltnis_teilnehmer([(3, "DK", None), (3, "DK", None)])
        alt = behaeltnis_bedarf({3: 2}, False)
        self.assertFalse(neue_po_gilt_fuer_veranstaltung(self.conn))  # ohne Veranstaltung
        self.assertEqual(berechne_behaeltnis_bedarf(self.conn), alt)
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        self.assertEqual(berechne_behaeltnis_bedarf(self.conn), behaeltnis_bedarf({3: 2}, True))
        self.conn.execute("UPDATE veranstaltung SET datum = ?", ("kein Datum",))
        self.conn.commit()
        self.assertFalse(neue_po_gilt_fuer_veranstaltung(self.conn))
        self.assertEqual(berechne_behaeltnis_bedarf(self.conn), alt)

    def test_migration_ergaenzt_zusatzfelder_in_alter_termin_datei(self):
        # Simuliert eine Termin-Datei/-Datenbank, die vor Einführung der Zusatzfelder
        # angelegt wurde (Tabelle "veranstaltung" ohne diese Spalten) - erneutes Öffnen
        # (_neu_verbinden) muss sie nachträglich ergänzen, ohne bestehende Daten zu
        # verlieren. Die DDL hier kommt ohne AUTOINCREMENT aus und ist daher für SQLite
        # wie PostgreSQL unverändert gültig (siehe TestDatenbankPostgres für den
        # Postgres-Nachlauf dieses Tests).
        self.conn.execute("DROP TABLE veranstaltung")
        self.conn.execute(
            "CREATE TABLE veranstaltung (id INTEGER PRIMARY KEY CHECK (id = 1), "
            "verein TEXT NOT NULL, ort TEXT, datum TEXT NOT NULL)"
        )
        self.conn.execute(
            "INSERT INTO veranstaltung (id, verein, ort, datum) VALUES (1, 'Alt-Verein', 'Alt-Ort', '2025-01-01')"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        v = get_veranstaltung(conn)
        self.assertEqual(v["verein"], "Alt-Verein")
        self.assertIsNone(v["pruefungsnummer"])
        self.assertIsNone(v["pruefungsgebuehr_ed"])
        self.assertIsNone(v["pruefungsgebuehr_dk"])
        self.assertIsNone(v["wertungsrichter_5"])
        # Anmeldeformular-Angaben (Nutzerwunsch 28.09.2026) werden ebenso nachgerüstet.
        self.assertIsNone(v["verband"])
        self.assertIsNone(v["meldestelle"])
        self.assertIsNone(v["angebotene_pruefungen"])
        # set_veranstaltung funktioniert danach ganz normal weiter.
        set_veranstaltung(conn, verein="Alt-Verein", datum="2025-01-01", pruefungsnummer="P-1",
                          verband="BLV", meldestelle="Meldestelle X", angebotene_pruefungen="DK1")
        v = get_veranstaltung(conn)
        self.assertEqual(v["pruefungsnummer"], "P-1")
        self.assertEqual((v["verband"], v["meldestelle"], v["angebotene_pruefungen"]),
                         ("BLV", "Meldestelle X", "DK1"))

    def test_ed_teilnehmer_vollstaendiger_ablauf(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=4,
        ))
        # Vor Ergebniseintragung: Teilnehmer erscheint als "ausstehend"
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(fertig), 0)
        self.assertEqual(len(ausstehend), 1)

        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38)
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        self.assertEqual(len(fertig), 1)
        t = fertig[0]
        self.assertEqual(t.gesamtpunkte, 96)
        self.assertEqual(t.wertnote.abkuerzung, "V")
        self.assertEqual(t.platzierung, 1)
        self.assertEqual(t.von_startern, 1)

    def test_teilnehmer_ohne_ergebnisse_zeile_stuerzt_nicht_ab_sondern_gilt_als_ausstehend(self):
        """QS-Fund (19./20.09.): add_teilnehmer() legt normalerweise IMMER zusammen mit
        dem Teilnehmer eine passende Zeile in ergebnisse an (siehe dort) -
        berechne_auswertung() verließ sich bisher blind auf diese Invariante
        (ergebnis_rows[t["id"]]) und wäre mit einem harten KeyError für die GESAMTE
        Auswertung abgestürzt, sollte sie doch einmal verletzt sein. Hier absichtlich
        von Hand nachgestellt (z.B. wie durch einen künftigen Programmierfehler oder
        eine von Hand bearbeitete Termin-Datei), um zu prüfen, dass so ein Teilnehmer
        stattdessen einfach als "noch nicht vollständig bewertet" behandelt wird -
        ohne die Auswertung der ÜBRIGEN, korrekten Teilnehmer zu verhindern."""
        tid_kaputt = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Fehlerhaft", vorname="Otto", rufname_hund="Lücke",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=97,
        ))
        self.conn.execute("DELETE FROM ergebnisse WHERE teilnehmer_id = ?", (tid_kaputt,))
        self.conn.commit()

        tid_ok = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=4,
        ))
        eintragen_ergebnis(self.conn, tid_ok, "Trümmerfeld", suche=58, anzeige=38)

        fertig, ausstehend = berechne_auswertung(self.conn)

        self.assertEqual(len(fertig), 1)
        self.assertEqual(fertig[0].name, "Holst, Katrin")
        self.assertEqual(len(ausstehend), 1)
        self.assertEqual(ausstehend[0]["nachname"], "Fehlerhaft")

    def test_dk_teilnehmer_braucht_alle_drei_disziplinen(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Musterfrau", vorname="Erika", rufname_hund="Bella",
            art="DK", stufe=1, startnummer=13,
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=50, anzeige=30)
        eintragen_ergebnis(self.conn, tid, "Flächensuche", suche=45, anzeige=28)
        # Behältnisstrecke fehlt noch -> weiterhin ausstehend
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(fertig), 0)
        self.assertEqual(len(ausstehend), 1)

        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=42, anzeige=30)  # 72, ebenfalls >= 70
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        self.assertEqual(fertig[0].gesamtpunkte, 50 + 30 + 45 + 28 + 42 + 30)  # 225
        self.assertEqual(fertig[0].wertnote.abkuerzung, "B")
        self.assertTrue(fertig[0].bestanden)

    def test_dk_mit_einer_disziplin_unter_70_punkten_ist_nicht_bestanden(self):
        # Regressionstest für den gemeldeten Fehler: beim DK muss JEDE der drei
        # Disziplinen für sich mindestens 70 Punkte erreichen, sonst ist die Prüfung
        # "nicht Bestanden" - unabhängig von einer hohen Gesamtpunktzahl.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Vogel", vorname="Nils", rufname_hund="Rex",
            art="DK", stufe=1, startnummer=21,
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=60, anzeige=40)      # 100 - top
        eintragen_ergebnis(self.conn, tid, "Flächensuche", suche=60, anzeige=40)     # 100 - top
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=35, anzeige=34)  # 69 - unter der Mindestpunktzahl

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        self.assertEqual(len(fertig), 1)
        ergebnis = fertig[0]
        self.assertEqual(ergebnis.gesamtpunkte, 269)  # rechnerisch würde die Summe für "Gut" reichen
        self.assertEqual(ergebnis.wertnote.notentext, "nicht Bestanden")
        self.assertEqual(ergebnis.wertnote.abkuerzung, "nB")
        self.assertFalse(ergebnis.bestanden)
        self.assertIsNone(ergebnis.platzierung)  # keine Platzierung für nicht bestandene Teilnehmer

    def test_ed_unter_70_punkten_ist_nicht_bestanden(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Berger", vorname="Uwe", rufname_hund="Findus",
            art="ED", stufe=1, disziplin="Behältnisstrecke", startnummer=22,
        ))
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=35, anzeige=34)  # 69

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(fertig), 1)
        ergebnis = fertig[0]
        self.assertEqual(ergebnis.gesamtpunkte, 69)
        self.assertFalse(ergebnis.bestanden)
        self.assertEqual(ergebnis.wertnote.abkuerzung, "nB")
        self.assertIsNone(ergebnis.platzierung)

    def test_nicht_bestandener_teilnehmer_zaehlt_trotzdem_bei_startern_mit(self):
        # Entspricht der Original-Rankingliste ("Anzahl Starter" zählt auch "nB" mit).
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="Hund A", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=30))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="Hund B", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=31))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", suche=58, anzeige=38)  # 96, besteht
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", suche=30, anzeige=30)  # 60, nicht bestanden

        fertig, ausstehend = berechne_auswertung(self.conn)
        by_id = {t.id: t for t in fertig}
        self.assertEqual(by_id[str(a)].platzierung, 1)
        self.assertEqual(by_id[str(a)].von_startern, 2)
        self.assertIsNone(by_id[str(b)].platzierung)
        self.assertEqual(by_id[str(b)].von_startern, 2)

    def test_rangfolge_ueber_mehrere_teilnehmer_getrennt_nach_lk(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="Hund A", art="DK", stufe=1, startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="Hund B", art="DK", stufe=1, startnummer=2))
        c = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="C", vorname="C", rufname_hund="Hund C", art="ED", stufe=2,
            disziplin="Flächensuche", startnummer=3))

        for tid, punkte in [(a, (60, 40)), (b, (50, 30))]:
            eintragen_ergebnis(self.conn, tid, "Trümmerfeld", *punkte)
            eintragen_ergebnis(self.conn, tid, "Flächensuche", *punkte)
            eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", *punkte)
        eintragen_ergebnis(self.conn, c, "Flächensuche", suche=55, anzeige=35)

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        by_id = {t.id: t for t in fertig}
        # A (300 Punkte) vor B (240 Punkte) in DK LK 1
        self.assertEqual(by_id[str(a)].platzierung, 1)
        self.assertEqual(by_id[str(a)].von_startern, 2)
        self.assertEqual(by_id[str(b)].platzierung, 2)
        # C ist alleine in Fläche LK 2 -> eigener Platz 1, unabhängig von DK-Gruppe
        self.assertEqual(by_id[str(c)].platzierung, 1)
        self.assertEqual(by_id[str(c)].von_startern, 1)

    def test_disziplin_punkte_ist_die_eine_vollstaendigkeitsregel(self):
        # U16: öffentlich für app_web; fehlende Ergebniszeile ({}) heißt „noch nicht erfasst“.
        import db
        d = db.ALLE_DISZIPLINEN[0]
        suche, anzeige = db.DISZIPLIN_SPALTEN[d]
        self.assertIsNone(db.disziplin_punkte({}, d))
        self.assertIsNone(db.disziplin_punkte({suche: 40, anzeige: None}, d))
        self.assertEqual(db.disziplin_punkte({suche: 40, anzeige: 0}, d), 40)

    def test_disqualifiziert_bekommt_keine_aus_punkten_berechnete_wertnote(self):
        # Nutzerwunsch (21.09.): ein disqualifizierter Teilnehmer bekommt unabhängig von
        # ggf. doch vorhandenen Punktwerten KEINE aus Punkten berechnete Wertnote -
        # erscheint ähnlich einem "nicht bestanden"-Teilnehmer (keine Platzierung, zählt
        # aber als Starter mit), mit eigenem Status-Text statt Wertnote.
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="Hund A", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=50))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="Hund B", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=51))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", suche=58, anzeige=38)  # 96, "V"
        # b hat (z.B. vor der Disqualifikation) noch Punktwerte eingetragen - diese
        # dürfen die Wertnote trotzdem nicht mehr beeinflussen.
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", suche=58, anzeige=38)
        setze_ergebnis_status(self.conn, b, disqualifiziert=True, abbruch=False)

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        self.assertEqual(len(fertig), 2)
        by_id = {t.id: t for t in fertig}

        disq = by_id[str(b)]
        self.assertEqual(disq.wertnote.abkuerzung, DISQUALIFIZIERT_ABK)
        self.assertEqual(disq.wertnote.notentext, DISQUALIFIZIERT_TEXT)
        self.assertFalse(disq.bestanden)
        self.assertIsNone(disq.platzierung)
        self.assertEqual(disq.von_startern, 2)  # zählt trotzdem als Starter mit

        # A bleibt unbeeinflusst und bekommt weiterhin Platz 1.
        self.assertEqual(by_id[str(a)].platzierung, 1)
        self.assertEqual(by_id[str(a)].von_startern, 2)

    def test_abbruch_bekommt_keine_aus_punkten_berechnete_wertnote(self):
        # Analog zu Disqualifiziert oben, aber für den unabhängigen zweiten Status
        # "Abbruch" - hier ganz ohne eingetragene Punktwerte (Abbruch mitten in der
        # Prüfung, bevor überhaupt etwas eingetragen wurde).
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="C", vorname="C", rufname_hund="Hund C", art="DK", stufe=1, startnummer=52))
        setze_ergebnis_status(self.conn, tid, disqualifiziert=False, abbruch=True)

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(len(ausstehend), 0)
        self.assertEqual(len(fertig), 1)
        ergebnis = fertig[0]
        self.assertEqual(ergebnis.wertnote.abkuerzung, ABBRUCH_ABK)
        self.assertEqual(ergebnis.wertnote.notentext, ABBRUCH_TEXT)
        self.assertFalse(ergebnis.bestanden)
        self.assertIsNone(ergebnis.platzierung)
        self.assertEqual(ergebnis.von_startern, 1)

    def test_abbruch_mit_grund_ergibt_teilbewertung(self):
        """R7 (Marco 01.11.2026): Abbruch mit Grund - die eingetragenen Punkte zählen als
        Teilbewertung (Text laut PO), nie bestanden, kein Platz, aber Starter."""
        dk = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="DK", vorname="D", rufname_hund="H", art="DK", stufe=1, startnummer=61))
        eintragen_ergebnis(self.conn, dk, "Trümmerfeld", 55, 35)    # fertig: 90
        eintragen_ergebnis(self.conn, dk, "Flächensuche", 50, 30)   # fertig: 80
        # Behältnisstrecke wegen Ungehorsam abgebrochen -> bleibt leer.
        setze_ergebnis_status(self.conn, dk, False, True, abbruch_grund="ungehorsam")
        ed = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="ED", vorname="E", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=62))
        eintragen_ergebnis(self.conn, ed, "Trümmerfeld", 20, 0)
        setze_ergebnis_status(self.conn, ed, False, True, abbruch_grund="verletzung_hf")

        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(ausstehend, [])
        je_id = {e.id: e for e in fertig}
        self.assertEqual(
            (je_id[str(dk)].wertnote.notentext, je_id[str(dk)].gesamtpunkte, je_id[str(dk)].wertnote.abkuerzung),
            ("Abbruch wegen Ungehorsams des Hundes", 170, ABBRUCH_ABK))
        self.assertEqual(
            (je_id[str(ed)].wertnote.notentext, je_id[str(ed)].gesamtpunkte),
            ("Abbruch wegen Verletzung des Hundeführers", 20))
        for e in fertig:
            self.assertTrue(e.wertnote.teilbewertung)
            self.assertFalse(e.bestanden)
            self.assertIsNone(e.platzierung)
            self.assertEqual(e.von_startern, 1)

        # Disqualifiziert geht weiter vor; ohne Abbruch wird der Grund verworfen.
        setze_ergebnis_status(self.conn, ed, True, True, abbruch_grund="krankheit")
        e = {x.id: x for x in berechne_auswertung(self.conn)[0]}[str(ed)]
        self.assertEqual((e.wertnote.abkuerzung, e.wertnote.teilbewertung), ("DISQ", False))
        setze_ergebnis_status(self.conn, ed, False, False, abbruch_grund="krankheit")
        self.assertIsNone(get_ergebnis(self.conn, ed)["abbruch_grund"])
        with self.assertRaises(ValueError):
            setze_ergebnis_status(self.conn, ed, False, True, abbruch_grund="unbekannt")

    def _veranstaltung_am(self, datum: str) -> None:
        from db import set_veranstaltung

        set_veranstaltung(self.conn, verein="Testverein", datum=datum)

    def test_neue_po_abbruch_ohne_grund_teilbewertung(self):
        """Marco 15.12.2026: Ab der neuen PO zählt auch ein Abbruch ohne Grund (Altdaten) als
        Teilbewertung mit den eingetragenen Punkten; nach der bisherigen PO 0 Punkte."""
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="Ali", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=74))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", 30, 10)
        setze_ergebnis_status(self.conn, a, False, True)
        self._veranstaltung_am("2027-03-06")
        neu = {e.id: e for e in berechne_auswertung(self.conn)[0]}[str(a)]
        self.assertEqual((neu.gesamtpunkte, neu.wertnote.teilbewertung, neu.wertnote.bestanden), (40, True, False))
        self._veranstaltung_am("2026-12-31")
        alt = {e.id: e for e in berechne_auswertung(self.conn)[0]}[str(a)]
        self.assertEqual((alt.wertnote.punkte, alt.wertnote.teilbewertung), (0, False))

    def test_neue_po_abbruch_und_dq_gruende(self):
        """PO4/PO5 (Marco 15.12.2026): ab 2027 Einträge laut neuer PO, neuer Grund „Fehlverhalten“ in
        abbruch_grund_neu, DQ mit Grund."""
        self._veranstaltung_am("2027-03-06")
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="Ali", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=71))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="Bo", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=72))
        c = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="C", vorname="C", rufname_hund="Cid", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=73))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", 30, 10)
        setze_ergebnis_status(self.conn, a, False, True, abbruch_grund="fehlverhalten")
        setze_ergebnis_status(self.conn, b, False, True, abbruch_grund="verletzung_hf")
        setze_ergebnis_status(self.conn, c, True, False, dq_grund="sozialvertraeglichkeit")
        zeile = get_ergebnis(self.conn, a)
        self.assertEqual((zeile["abbruch_grund"], zeile["abbruch_grund_neu"]), (None, "fehlverhalten"))
        je_id = {e.id: e for e in berechne_auswertung(self.conn)[0]}
        self.assertEqual((je_id[str(a)].wertnote.notentext, je_id[str(a)].gesamtpunkte),
                         ("Abbruch wegen Fehlverhalten des Hundes/Hundeführers", 40))
        self.assertEqual(je_id[str(b)].wertnote.notentext, "Abbruch wegen Krankheit des Hundeführers")
        self.assertEqual(je_id[str(c)].wertnote.notentext, "Disqualifikation wegen mangelhafter Sozialverträglichkeit")
        # Vor dem Stichtag gelten für die alten Codes die alten Texte; ein neuer Code behält seinen.
        self._veranstaltung_am("2026-12-31")
        je_id = {e.id: e for e in berechne_auswertung(self.conn)[0]}
        self.assertEqual(je_id[str(b)].wertnote.notentext, "Abbruch wegen Verletzung des Hundeführers")
        self.assertEqual(je_id[str(a)].wertnote.notentext, "Abbruch wegen Fehlverhalten des Hundes/Hundeführers")
        # Gründe gelten nur mit ihrem Status; unbekannte Codes werden abgelehnt.
        setze_ergebnis_status(self.conn, a, False, False, abbruch_grund="fehlverhalten")
        setze_ergebnis_status(self.conn, c, False, False, dq_grund="sozialvertraeglichkeit")
        self.assertEqual((get_ergebnis(self.conn, a)["abbruch_grund_neu"], get_ergebnis(self.conn, c)["dq_grund"]),
                         (None, None))
        with self.assertRaises(ValueError):
            setze_ergebnis_status(self.conn, c, True, False, dq_grund="unbekannt")

    # --- Umfang einer Disqualifikation (Marco 23.12.2026, db_disqualifikation) ---------------------

    def _dq_start(self, nr, hund="Rex", disziplin="Trümmerfeld", nachname="Muster", vorname="Ina", chip=None):
        return add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art="ED", stufe=1, disziplin=disziplin,
            startnummer=nr, chip_nr=chip))

    def _dq(self, *ids):
        """DQ-Werte (None, "ohne_grund" oder Code) der Starts, aus der Datenbank."""
        from shs_core import dq_wert

        return [dq_wert(get_ergebnis(self.conn, tid)) for tid in ids]

    def _dq_setzen(self, tid, wert, **kwargs):
        """Setzt nur die DQ eines Starts wie die Oberflächen (None = Rücknahme)."""
        from db import setze_status_mehrere

        return setze_status_mehrere(self.conn, {tid: wert}, **kwargs)

    def _zwei_hunde(self):
        """Eine Person mit Rex (zwei Starts) und Bea (ein Start), dazu eine andere Person; neue PO."""
        self._veranstaltung_am("2027-01-01")
        return (self._dq_start(81), self._dq_start(82, disziplin="Flächensuche"),
                self._dq_start(83, hund="Bea", disziplin="Flächensuche"),
                self._dq_start(84, hund="Ulk", vorname="Jan", disziplin="Flächensuche"))

    def test_dq_vor_dem_stichtag_nur_fuer_den_einen_start(self):
        self._veranstaltung_am("2026-12-31")
        a = self._dq_start(81)
        b = self._dq_start(82, disziplin="Flächensuche")
        c = self._dq_start(83, hund="Bea", disziplin="Flächensuche")
        self.assertEqual(setze_ergebnis_status(self.conn, a, True, False, dq_grund="fehlverhalten_hf"), [])
        self.assertEqual(self._dq(a, b, c), ["fehlverhalten_hf", None, None])
        self._dq_setzen(b, "sozialvertraeglichkeit")
        self._dq_setzen(a, None)
        self.assertEqual(self._dq(a, b, c), [None, "sozialvertraeglichkeit", None])
        # Datumsverlegung: eine schon bestehende DQ wird nicht nachträglich übertragen (Marco 15.12.2026).
        self._veranstaltung_am("2027-01-01")
        self.assertEqual(setze_ergebnis_status(self.conn, b, True, True, dq_grund="sozialvertraeglichkeit"), [])
        self.assertEqual(self._dq(a, b, c), [None, "sozialvertraeglichkeit", None])

    def test_dq_grund_hund_und_ohne_grund_nur_fuer_diesen_hund(self):
        a, b, c, d = self._zwei_hunde()
        for wert in ("sozialvertraeglichkeit", "ohne_grund"):
            with self.subTest(wert=wert):
                self.assertEqual(self._dq_setzen(a, wert).weitere, (b,))
                self.assertEqual(self._dq(a, b, c, d), [wert, wert, None, None])
                self._dq_setzen(b, None)  # a) Rücknahme bei einem Start gilt für beide
                self.assertEqual(self._dq(a, b, c, d), [None] * 4)

    def test_dq_unsportliches_verhalten_fuer_alle_starts_der_person(self):
        a, b, c, d = self._zwei_hunde()
        plan = self._dq_setzen(a, "fehlverhalten_hf")
        self.assertEqual((plan.weitere, [(f.ausloeser, f.betroffen) for f in plan.faelle]), ((b, c), [((a,), (c,))]))
        self.assertEqual(self._dq(a, b, c, d), ["fehlverhalten_hf"] * 3 + [None])
        self.assertEqual(self._dq_setzen(c, None).weitere, (a, b))  # Rücknahme beim zweiten Hund: alle
        self.assertEqual(self._dq(a, b, c, d), [None] * 4)

    def test_dq_unsportliches_verhalten_nur_starts_dieses_hundes(self):
        a, b, c, d = self._zwei_hunde()
        self.assertEqual(self._dq_setzen(a, "fehlverhalten_hf", nur_hund={a}).weitere, (b,))
        self.assertEqual(self._dq(a, b, c, d), ["fehlverhalten_hf", "fehlverhalten_hf", None, None])

    def test_dq_ruecknahme_gilt_auch_bei_anderem_grund_desselben_hundes(self):
        """a) Verschiedene Gründe desselben Hundes gibt es nur aus älteren Ständen oder dem Abgleich."""
        a, b, c, _d = self._zwei_hunde()
        self._dq_setzen(a, "sozialvertraeglichkeit", weitergeben=False)
        self._dq_setzen(b, "ohne_grund", weitergeben=False)
        self._dq_setzen(a, None)
        self.assertEqual(self._dq(a, b, c), [None] * 3)

    def test_dq_zweiter_hund_behaelt_eigenen_grund(self):
        a, b, c, _d = self._zwei_hunde()
        for eigener in ("sozialvertraeglichkeit", "ohne_grund"):
            with self.subTest(eigener=eigener):
                self._dq_setzen(c, eigener)
                plan = self._dq_setzen(a, "fehlverhalten_hf")
                self.assertEqual((plan.weitere, plan.bleiben), ((b,), (c,)))
                self.assertEqual(self._dq_setzen(a, None).bleiben, (c,))
                self.assertEqual(self._dq(a, b, c), [None, None, eigener])
                self._dq_setzen(c, None)

    def test_dq_grundwechsel(self):
        a, b, c, _d = self._zwei_hunde()
        self._dq_setzen(a, "ohne_grund")
        self._dq_setzen(b, "fehlverhalten_hf")  # c) alle bekommen den Grund, der zweite Hund kommt dazu
        self.assertEqual(self._dq(a, b, c), ["fehlverhalten_hf"] * 3)
        for grund in ("sozialvertraeglichkeit", "ohne_grund"):  # b) der zweite Hund wird frei
            with self.subTest(grund=grund):
                self._dq_setzen(a, grund)
                self.assertEqual(self._dq(a, b, c), [grund, grund, None])
                self._dq_setzen(a, "fehlverhalten_hf")

    def test_dq_eigener_grund_faellt_weg_waehrend_die_person_disqualifiziert_ist(self):
        a, b, c, _d = self._zwei_hunde()
        self._dq_setzen(c, "sozialvertraeglichkeit")
        self._dq_setzen(a, "fehlverhalten_hf")
        plan = self._dq_setzen(c, None)
        self.assertEqual((plan.weitere, plan.nachher), ((c,), {c: "fehlverhalten_hf"}))
        self.assertEqual(self._dq(a, b, c), ["fehlverhalten_hf"] * 3)
        self.assertEqual(setze_ergebnis_status(self.conn, c, False, False), [a, b])

    def test_dq_gleicher_hund_mit_anderem_hundefuehrer(self):
        """Marco 23.12.2026: Bei unsportlichem Verhalten zählt nur die Person, beim Grund Hund und ohne Grund
        der Hund. Ein schon mit disqualifizierter Start des anderen Hundeführers bleibt unverändert."""
        self._veranstaltung_am("2027-01-01")
        chip = "999000000000001"
        a = self._dq_start(81, chip=chip)
        zweiter_hund = self._dq_start(82, hund="Bea", disziplin="Flächensuche")
        fremd = self._dq_start(83, vorname="Jan", disziplin="Flächensuche", chip=chip)
        fremd_bea = self._dq_start(84, hund="Ulk", vorname="Jan", disziplin="Behältnisstrecke")
        alle = (a, zweiter_hund, fremd, fremd_bea)
        self._dq_setzen(a, "fehlverhalten_hf")
        self.assertEqual(self._dq(*alle), ["fehlverhalten_hf", "fehlverhalten_hf", None, None])
        self._dq_setzen(a, None)
        for wert in ("sozialvertraeglichkeit", "ohne_grund"):
            with self.subTest(wert=wert):
                self._dq_setzen(a, wert)
                self.assertEqual(self._dq(*alle), [wert, None, wert, None])
                plan = self._dq_setzen(a, "fehlverhalten_hf")
                self.assertEqual(plan.bleiben, (fremd,))
                self.assertEqual(self._dq(*alle), ["fehlverhalten_hf", "fehlverhalten_hf", wert, None])
                self._dq_setzen(zweiter_hund, None)  # die Rücknahme trifft nie den anderen Hundeführer
                self.assertEqual(self._dq(*alle), [None, None, wert, None])
                self._dq_setzen(fremd, None)
                self.assertEqual(self._dq(*alle), [None] * 4)
        # Umgekehrt: die DQ des anderen Hundeführers wegen dessen Verhaltens ist nicht die des Hundes.
        self._dq_setzen(fremd, "fehlverhalten_hf")
        self._dq_setzen(a, "sozialvertraeglichkeit")
        self._dq_setzen(a, None)
        self.assertEqual(self._dq(*alle), [None, None, "fehlverhalten_hf", "fehlverhalten_hf"])

    def test_dq_gleicher_hund_zwei_hundefuehrer_gemischte_gruende(self):
        """Verschiedene Gründe bei demselben Hund (ältere Stände, Abgleich) und zwei Hundeführern."""
        self._veranstaltung_am("2027-01-01")
        chip, hf, sozial, ohne = "999000000000001", "fehlverhalten_hf", "sozialvertraeglichkeit", "ohne_grund"
        a = self._dq_start(81, chip=chip)
        a2 = self._dq_start(82, disziplin="Flächensuche", chip=chip)
        fremd = self._dq_start(83, vorname="Jan", disziplin="Flächensuche", chip=chip)
        bea = self._dq_start(84, hund="Bea", disziplin="Flächensuche")
        alle = (a, a2, fremd, bea)
        for vorher, neu, nachher in (
            # Rücknahme von „unsportlich“: a2 desselben Hundes wird trotz anderem Grund frei, Bea behält den eigenen.
            ((hf, ohne, sozial, ohne), None, [None, None, sozial, ohne]),
            ((hf, ohne, hf, hf), None, [None, None, hf, None]),
            # Grund Hund: auch der eigene Start mit „unsportlich“ bekommt ihn, der des anderen Hundeführers nicht.
            ((None, hf, hf, None), sozial, [sozial, sozial, hf, None]),
            # Grundwechsel: nur „unsportliche“ Starts der Person werden frei.
            ((hf, hf, ohne, ohne), sozial, [sozial, sozial, sozial, ohne]),
            ((hf, hf, ohne, hf), sozial, [sozial, sozial, sozial, None]),
            # Rücknahme eines Grundes beim Hund: a2 mit „unsportlich“ wird frei, der andere Hundeführer nicht.
            ((sozial, hf, hf, None), None, [None, None, hf, None]),
        ):
            with self.subTest(vorher=vorher, neu=neu):
                for tid, wert in zip(alle, vorher):
                    self._dq_setzen(tid, wert, weitergeben=False)
                self._dq_setzen(a, neu)
                self.assertEqual(self._dq(*alle), nachher)

    def test_dq_person_nach_schreibweise_und_ohne_nachnamen(self):
        self._veranstaltung_am("2027-01-01")
        a = self._dq_start(81, nachname="Müller")
        gleich = self._dq_start(82, hund="Bea", nachname=" MU\u0308LLER ", vorname="ina")
        anders = self._dq_start(83, hund="Cid", nachname="Müller", vorname="Ina Maria")
        self._dq_setzen(a, "fehlverhalten_hf")
        self.assertEqual(self._dq(a, gleich, anders), ["fehlverhalten_hf", "fehlverhalten_hf", None])
        # Ohne Nachnamen verbindet die Person nie; derselbe Hund (hier: Vorname + Rufname) gilt weiter mit.
        leer = self._dq_start(84, nachname=" ")
        leer_gleicher_hund = self._dq_start(85, nachname="", disziplin="Flächensuche")
        leer_anderer_hund = self._dq_start(86, nachname="", hund="Bea", disziplin="Flächensuche")
        self._dq_setzen(leer, "fehlverhalten_hf")
        self.assertEqual(self._dq(leer, leer_gleicher_hund, leer_anderer_hund),
                         ["fehlverhalten_hf", "fehlverhalten_hf", None])

    def test_dq_trifft_zurueckgezogene_starts(self):
        """e) Auch „keine Teilnahme“, beim selben und beim zweiten Hund."""
        from db import setze_keine_teilnahme

        a, b, c, _d = self._zwei_hunde()
        for tid in (b, c):
            setze_keine_teilnahme(self.conn, tid, True)
        self.assertEqual(self._dq_setzen(a, "fehlverhalten_hf").weitere, (b, c))
        self.assertEqual(self._dq(a, b, c), ["fehlverhalten_hf"] * 3)
        self._dq_setzen(a, None)
        self.assertEqual(self._dq(a, b, c), [None] * 3)

    def test_dq_ruecknahme_laesst_abbruch_und_punkte_wieder_gelten(self):
        a, b, _c, _d = self._zwei_hunde()
        eintragen_ergebnis(self.conn, b, "Flächensuche", 30, 10)
        setze_ergebnis_status(self.conn, b, False, True, abbruch_grund="krankheit")
        self._dq_setzen(a, "sozialvertraeglichkeit")
        self._dq_setzen(a, None)
        zeile = get_ergebnis(self.conn, b)
        self.assertEqual((zeile["disqualifiziert"], zeile["dq_grund"], zeile["abbruch"], zeile["abbruch_grund"],
                          zeile["suche_flaechensuche"]), (0, None, 1, "krankheit", 30))

    def test_dq_mehrere_aenderungen_unabhaengig_von_der_reihenfolge(self):
        """Ersetzt C47: der Endzustand steht vor dem Schreiben fest; Setzen geht vor Zurücknehmen."""
        import itertools

        from db import setze_status_mehrere

        a, b, c, d = self._zwei_hunde()
        hf, sozial = "fehlverhalten_hf", "sozialvertraeglichkeit"
        faelle = [  # (Stand davor, Änderungen, Endzustand) in der Reihenfolge a, b, c, d
            ((None, "ohne_grund", None, None), {a: sozial, b: None}, [sozial, sozial, None, None]),
            ((None, sozial, sozial, None), {a: hf, b: None, c: None}, [hf, hf, hf, None]),
            ((hf, hf, hf, None), {a: None, c: sozial}, [None, None, sozial, None]),
            ((hf, hf, hf, None), {a: None, b: None, c: None}, [None] * 4),
            ((None, None, None, None), {a: sozial, b: "ohne_grund", d: hf}, [sozial, sozial, None, hf]),
            ((None, None, None, None), {a: "ohne_grund", c: hf}, ["ohne_grund", "ohne_grund", hf, None]),
        ]
        for vorher, aenderungen, erwartet in faelle:
            for reihenfolge in itertools.permutations(aenderungen.items()):
                with self.subTest(vorher=vorher, reihenfolge=reihenfolge):
                    setze_status_mehrere(self.conn, dict(zip((a, b, c, d), vorher)), weitergeben=False)
                    setze_status_mehrere(self.conn, dict(reihenfolge))
                    self.assertEqual(self._dq(a, b, c, d), erwartet)

    def test_dq_vorschau_schreibt_nichts_und_rechnet_auf_angegebenem_stand(self):
        from db import dq_vorschau

        a, b, c, d = self._zwei_hunde()
        plan = dq_vorschau(self.conn, {a: "fehlverhalten_hf"})
        self.assertEqual(plan.nachher, dict.fromkeys((a, b, c), "fehlverhalten_hf"))
        self.assertEqual(self._dq(a, b, c, d), [None] * 4)
        plan = dq_vorschau(self.conn, {a: None}, stand=plan.nachher)
        self.assertEqual((plan.weitere, plan.nachher), ((b, c), dict.fromkeys((a, b, c))))
        self.assertEqual(dq_vorschau(self.conn, {a: None}).nachher, {})
        with self.assertRaises(ValueError):
            dq_vorschau(self.conn, {a: "unbekannt"})

    def test_dq_schreiben_scheitert_ganz(self):
        """Ein Fehler beim zweiten Start nimmt auch die DQ des ersten zurück."""
        a, b, c, _d = self._zwei_hunde()
        echt = self.conn

        class Stoerung:
            def __init__(self):
                self.updates = 0

            def execute(self, sql, *args):
                if sql.startswith("UPDATE ergebnisse"):
                    self.updates += 1
                    if self.updates == 2:
                        raise RuntimeError("Stick abgezogen")
                return echt.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(echt, name)

        from db import setze_status_mehrere

        with self.assertRaises(RuntimeError):
            setze_status_mehrere(Stoerung(), {a: "fehlverhalten_hf"})
        self.assertEqual(self._dq(a, b, c), [None] * 3)

    def test_dq_hinweis_fuer_nachtraeglich_angelegten_start(self):
        """Marco 23.12.2026: nur ein Hinweis, keine Sperre und keine Übertragung."""
        from db import bestehende_dq_je_start, dq_hinweis_neue_starts, setze_keine_teilnahme

        chip = "999000000000001"
        self._veranstaltung_am("2027-01-01")
        a = self._dq_start(81, chip=chip)
        self._dq_setzen(a, "fehlverhalten_hf")
        person = self._dq_start(82, hund="Bea", disziplin="Flächensuche")
        fremd = self._dq_start(83, vorname="Jan", disziplin="Flächensuche", chip=chip)
        self.assertEqual(self._dq(person, fremd), [None, None])
        self.assertEqual(bestehende_dq_je_start(self.conn, [a, person, fremd]), {person: [a]})
        text = dq_hinweis_neue_starts(self.conn, [person])
        for teil in ("Nr. 82 Ina Muster mit Bea", "Nr. 81 Ina Muster mit Rex", "Unsportliches Verhalten",
                     "nicht automatisch disqualifiziert"):
            self.assertIn(teil, text)
        self.assertIsNone(dq_hinweis_neue_starts(self.conn, [person], bekannt={person: [a]}))
        self._dq_setzen(a, "sozialvertraeglichkeit", weitergeben=False)
        self.assertEqual(bestehende_dq_je_start(self.conn, [person, fremd]), {fremd: [a]})
        setze_keine_teilnahme(self.conn, fremd, True)
        self.assertEqual(bestehende_dq_je_start(self.conn, [fremd]), {})
        setze_keine_teilnahme(self.conn, fremd, False)
        self._veranstaltung_am("2026-12-31")
        self.assertIsNone(dq_hinweis_neue_starts(self.conn, [person, fremd]))

    def test_neue_po_abgleich_uebertraegt_dq_eins_zu_eins(self):
        """Verifikation 15.12.2026, A1: Abgleich und Veröffentlichen übertragen den Stand 1:1 - eine
        nur bei einem Start eingetragene DQ bleibt dort, unabhängig von der Reihenfolge."""
        import tempfile

        from db import importiere_ergebnisse_nach_startnummer, kopiere_termin_daten, set_veranstaltung

        verzeichnis = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, verzeichnis, True)

        def termin(name):
            c = init_db(os.path.join(verzeichnis, name))
            self.addCleanup(c.close)
            set_veranstaltung(c, verein="Testverein", datum="2027-03-06")
            ids = [add_teilnehmer(c, NeuerTeilnehmer(
                nachname="Muster", vorname="Ina", rufname_hund="Rex", art="ED", stufe=1,
                disziplin=d, startnummer=nr)) for d, nr in (("Trümmerfeld", 2), ("Flächensuche", 1))]
            return c, ids

        web, (wa, wb) = termin("web.sqlite")
        setze_ergebnis_status(web, wa, True, False, weitergeben=False)
        datei, (da, db_) = termin("datei.sqlite")
        importiere_ergebnisse_nach_startnummer(web, datei)
        self.assertEqual((get_ergebnis(datei, da)["disqualifiziert"], get_ergebnis(datei, db_)["disqualifiziert"]), (1, 0))
        ziel = init_db(os.path.join(verzeichnis, "ziel.sqlite"))
        self.addCleanup(ziel.close)
        zuordnung = kopiere_termin_daten(web, ziel)
        self.assertEqual((get_ergebnis(ziel, zuordnung[wa])["disqualifiziert"],
                          get_ergebnis(ziel, zuordnung[wb])["disqualifiziert"]), (1, 0))

    def test_alter_server_ohne_abbruch_grund_neu_laesst_grund_stehen(self):
        """Verifikation 15.12.2026, B1: Ein älterer Server kennt abbruch_grund_neu nicht - ein Grund der
        neuen PO in der Datei bleibt beim Zurückholen stehen."""
        from db import importiere_ergebnisse_aus_liste, list_teilnehmer

        self._veranstaltung_am("2027-03-06")
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Ina", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=91))
        setze_ergebnis_status(self.conn, a, False, True, abbruch_grund="fehlverhalten")
        eintrag = dict(next(t for t in list_teilnehmer(self.conn) if t["id"] == a))
        ergebnis = dict(get_ergebnis(self.conn, a))
        for schluessel in ("abbruch_grund_neu", "dq_grund"):
            ergebnis.pop(schluessel)
        eintrag["ergebnis"] = ergebnis
        bericht = importiere_ergebnisse_aus_liste(self.conn, [eintrag])
        self.assertEqual(bericht.status_geaendert, [])
        self.assertEqual(get_ergebnis(self.conn, a)["abbruch_grund_neu"], "fehlverhalten")

    def test_sync_status_mit_neuen_gruenden(self):
        """PO4/PO5: Der Abgleich mit dem Web liest den Grund aus abbruch_grund oder abbruch_grund_neu und
        den DQ-Grund; ein älterer Server ohne dq_grund lässt den Grund der Datei stehen."""
        from db import DQ_GRUND_UNBEKANNT, _status_aus_ergebnis

        self.assertEqual(_status_aus_ergebnis({"disqualifiziert": 0, "abbruch": 1, "abbruch_grund_neu": "fehlverhalten",
                                               "dq_grund": None}), (False, True, "fehlverhalten", None))
        self.assertEqual(_status_aus_ergebnis({"disqualifiziert": 1, "abbruch": 0, "dq_grund": "fehlverhalten_hf"}),
                         (True, False, None, "fehlverhalten_hf"))
        self.assertIs(_status_aus_ergebnis({"disqualifiziert": 1, "abbruch": 0})[3], DQ_GRUND_UNBEKANNT)
        for falsch in ({"disqualifiziert": 0, "abbruch": 0, "dq_grund": "sozialvertraeglichkeit"},
                       {"disqualifiziert": 1, "abbruch": 0, "dq_grund": "quatsch"},
                       {"disqualifiziert": 0, "abbruch": 1, "abbruch_grund": "krankheit",
                        "abbruch_grund_neu": "fehlverhalten"}):
            with self.subTest(falsch=falsch), self.assertRaises(ValueError):
                _status_aus_ergebnis(falsch)

    def test_abbruch_grund_check_in_der_datenbank(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="X", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=63))
        with self.assertRaises(Exception):
            self.conn.execute("UPDATE ergebnisse SET abbruch_grund = 'quatsch' WHERE teilnehmer_id = ?", (tid,))
        self.conn.rollback()

    def test_setze_ergebnis_status_disqualifiziert_und_abbruch_sind_unabhaengig(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="D", vorname="D", rufname_hund="Hund D", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=53))
        # Neu angelegter Teilnehmer: beide Status zunächst 0 (siehe SCHEMA-Default).
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["disqualifiziert"], 0)
        self.assertEqual(ergebnis["abbruch"], 0)

        setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False)
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["disqualifiziert"], 1)
        self.assertEqual(ergebnis["abbruch"], 0)

        # Zurücksetzen funktioniert ebenso (z.B. Checkbox in der GUI wieder deaktiviert).
        setze_ergebnis_status(self.conn, tid, disqualifiziert=False, abbruch=False)
        ergebnis = get_ergebnis(self.conn, tid)
        self.assertEqual(ergebnis["disqualifiziert"], 0)
        self.assertEqual(ergebnis["abbruch"], 0)

    def test_ergebnisse_je_teilnehmer_liefert_alle_zeilen_nach_id(self):
        self.assertEqual(ergebnisse_je_teilnehmer(self.conn), {})
        tid_mit = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="M", vorname="M", rufname_hund="Hund M", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=61))
        tid_ohne = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="O", vorname="O", rufname_hund="Hund O", art="DK", stufe=1,
            startnummer=62))
        eintragen_ergebnis(self.conn, tid_mit, "Trümmerfeld", 50, 30)

        alle = ergebnisse_je_teilnehmer(self.conn)
        self.assertEqual(set(alle), {tid_mit, tid_ohne})
        # Dieselben Zeilen wie beim Einzelabruf über get_ergebnis().
        self.assertEqual(alle[tid_mit], get_ergebnis(self.conn, tid_mit))
        self.assertEqual(alle[tid_ohne], get_ergebnis(self.conn, tid_ohne))
        self.assertEqual(alle[tid_mit]["suche_truemmerfeld"], 50)
        self.assertIsNone(alle[tid_ohne]["suche_truemmerfeld"])

    def test_check_constraint_ed_braucht_disziplin(self):
        with self.assertRaises(self.IntegrityErrorTyp):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="X", vorname="Y", rufname_hund="Z", art="ED", stufe=1, disziplin=None))

    def test_check_constraint_dk_darf_keine_disziplin_haben(self):
        with self.assertRaises(self.IntegrityErrorTyp):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="X", vorname="Y", rufname_hund="Z", art="DK", stufe=1, disziplin="Trümmerfeld"))

    def test_check_constraint_punktzahl_ausserhalb_bereich(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="Y", rufname_hund="Z", art="ED", stufe=1, disziplin="Trümmerfeld"))
        with self.assertRaises(self.IntegrityErrorTyp):
            eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=61, anzeige=10)  # max. 60

    def test_eintragen_ergebnis_mit_none_loescht_zuvor_eingetragenes_ergebnis(self):
        # Regressionstest: in der Ergebniserfassung ein zuvor gespeichertes Ergebnis
        # wieder leeren (beide Felder auf None) muss die Werte in der DB auf NULL
        # setzen, statt dass sie beim nächsten Laden wieder auftauchen.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="Y", rufname_hund="Z", art="ED", stufe=1, disziplin="Trümmerfeld"))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38)

        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=None, anzeige=None)

        zeile = self.conn.execute(
            "SELECT suche_truemmerfeld, anzeige_truemmerfeld FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)
        ).fetchone()
        self.assertIsNone(zeile["suche_truemmerfeld"])
        self.assertIsNone(zeile["anzeige_truemmerfeld"])

    def test_ergebnis_ohne_commit_bleibt_in_offener_transaktion(self):
        # Lasttest 16.10.2026: "Alle speichern" bündelt ab 200 Teilnehmern die Schreibzugriffe
        # in einer Transaktion - commit=False darf daher nichts festschreiben.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="Y", rufname_hund="Z", art="ED", stufe=1, disziplin="Trümmerfeld"))

        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38, commit=False)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False, commit=False)
        self.conn.rollback()

        zeile = self.conn.execute(
            "SELECT suche_truemmerfeld, disqualifiziert FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)
        ).fetchone()
        self.assertIsNone(zeile["suche_truemmerfeld"])
        self.assertEqual(zeile["disqualifiziert"], 0)

    def test_teilnehmer_bearbeiten(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Alt", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        update_teilnehmer(self.conn, tid, NeuerTeilnehmer(
            nachname="Neu", vorname="A", rufname_hund="H", art="ED", stufe=2,
            disziplin="Flächensuche", startnummer=1))
        geladen = get_teilnehmer(self.conn, tid)
        self.assertEqual(geladen["nachname"], "Neu")
        self.assertEqual(geladen["stufe"], 2)
        self.assertEqual(geladen["disziplin"], "Flächensuche")

    def test_teilnehmer_neuanlage_ist_standardmaessig_nicht_bezahlt(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        self.assertEqual(get_teilnehmer(self.conn, tid)["bezahlt"], 0)

    def test_gegenstand_zuordnung_ohne_zuweisung_ist_frei_kein_default(self):
        # Ohne explizite Zuordnung ("frei") liefert gegenstand_fuer_disziplin für KEINE
        # Disziplin einen Treffer - es gibt bewusst keine automatische Zuordnung nach
        # Position (früher: Gegenstand 1 immer Trümmerfeld usw.).
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="DK", stufe=1, startnummer=1,
            gegenstand_1="Korken", gegenstand_2="Metall", gegenstand_3="Silber"))
        t = get_teilnehmer(self.conn, tid)
        self.assertIsNone(gegenstand_fuer_disziplin(t, "Trümmerfeld"))
        self.assertIsNone(gegenstand_fuer_disziplin(t, "Flächensuche"))
        self.assertIsNone(gegenstand_fuer_disziplin(t, "Behältnisstrecke"))

    def test_gegenstand_zuordnung_frei_waehlbar_unabhaengig_von_position(self):
        # Die Zuordnung ist frei wählbar - Gegenstand 2 kann z.B. der Trümmerfeld-Disziplin
        # zugeordnet werden, obwohl er an Position 2 (nicht 1) steht.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="DK", stufe=1, startnummer=1,
            gegenstand_1="Korken", gegenstand_1_disziplin="Behältnisstrecke",
            gegenstand_2="Metall", gegenstand_2_disziplin="Trümmerfeld",
            gegenstand_3="Silber",  # bleibt frei
        ))
        t = get_teilnehmer(self.conn, tid)
        self.assertEqual(gegenstand_fuer_disziplin(t, "Trümmerfeld"), "Metall")
        self.assertEqual(gegenstand_fuer_disziplin(t, "Behältnisstrecke"), "Korken")
        self.assertIsNone(gegenstand_fuer_disziplin(t, "Flächensuche"))

    def test_teilnehmer_bezahlt_ueber_neuanlage_und_bearbeiten_setzbar(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, bezahlt=True))
        self.assertEqual(get_teilnehmer(self.conn, tid)["bezahlt"], 1)

        update_teilnehmer(self.conn, tid, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, bezahlt=False))
        self.assertEqual(get_teilnehmer(self.conn, tid)["bezahlt"], 0)

    def test_setze_bezahlt_aendert_nur_den_bezahlt_status(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        setze_bezahlt(self.conn, tid, True)
        geladen = get_teilnehmer(self.conn, tid)
        self.assertEqual(geladen["bezahlt"], 1)
        self.assertEqual(geladen["nachname"], "A")

        setze_bezahlt(self.conn, tid, False)
        self.assertEqual(get_teilnehmer(self.conn, tid)["bezahlt"], 0)

    # --- "keine Teilnahme" (Nutzerwunsch 02.10.2026) ---------------------------

    def _zwei_ed1_teilnehmer(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Anwesend", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Fehlt", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        return a, b

    def test_termin_stand_erkennt_jede_aenderung_ausser_haken_und_vermerken(self):
        """Marco 24.12.2026 (15, 24): Grundlage der Erinnerung an die Datensicherung nach dem Prüfungstag."""
        from db import speichere_ausdrucke, termin_stand  # noqa: PLC0415
        set_veranstaltung(self.conn, verein="HSV", datum="2027-03-06")
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="D", vorname="V", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        staende = [termin_stand(self.conn)]
        speichere_ausdrucke(self.conn, '{"sicherung": "2027-03-07"}')
        self.conn.execute("UPDATE veranstaltung SET checkliste = ?", ('["sicherung"]',))
        self.conn.commit()
        self.assertEqual(termin_stand(self.conn), staende[0])
        # Neue Programmversion: leere Spalten zählen nicht, solange nichts darin steht.
        self.conn.execute("ALTER TABLE teilnehmer ADD COLUMN spaeter_ergaenzt TEXT")
        self.conn.commit()
        self.assertEqual(termin_stand(self.conn), staende[0])
        for aenderung in (
            lambda: eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30),
            lambda: eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 31),
            lambda: setze_keine_teilnahme(self.conn, tid, True),
            lambda: set_veranstaltung(self.conn, verein="HSV", datum="2027-03-06", lr_km_satz="0,40"),
            lambda: add_zeitplan_richter(self.conn, "Rita Richter"),
        ):
            aenderung()
            staende.append(termin_stand(self.conn))
        self.assertEqual(len(set(staende)), len(staende))
        self.assertEqual(termin_stand(self._neu_verbinden()), staende[-1])

    def test_setze_keine_teilnahme_filtert_nur_bei_nur_teilnehmende(self):
        a, b = self._zwei_ed1_teilnehmer()
        self.assertEqual(get_teilnehmer(self.conn, b)["keine_teilnahme"], 0)
        setze_keine_teilnahme(self.conn, b, True)
        self.assertEqual(get_teilnehmer(self.conn, b)["keine_teilnahme"], 1)
        self.assertEqual([t["id"] for t in list_teilnehmer(self.conn)], [a, b])
        self.assertEqual([t["id"] for t in list_teilnehmer(self.conn, nur_teilnehmende=True)], [a])
        # Startnummer bleibt reserviert.
        self.assertIn(2, vergebene_startnummern(self.conn))
        setze_keine_teilnahme(self.conn, b, False)
        self.assertEqual([t["id"] for t in list_teilnehmer(self.conn, nur_teilnehmende=True)], [a, b])

    def test_bearbeiten_setzt_keine_teilnahme_nicht_zurueck(self):
        _, b = self._zwei_ed1_teilnehmer()
        setze_keine_teilnahme(self.conn, b, True)
        update_teilnehmer(self.conn, b, NeuerTeilnehmer(
            nachname="Fehlt", vorname="Neu", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        self.assertEqual(get_teilnehmer(self.conn, b)["keine_teilnahme"], 1)

    def test_hat_erfasste_ergebnisse(self):
        a, b = self._zwei_ed1_teilnehmer()
        self.assertFalse(hat_erfasste_ergebnisse(self.conn, a))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", 50, 35)
        self.assertTrue(hat_erfasste_ergebnisse(self.conn, a))
        setze_ergebnis_status(self.conn, b, disqualifiziert=False, abbruch=True)
        self.assertTrue(hat_erfasste_ergebnisse(self.conn, b))
        setze_ergebnis_status(self.conn, b, disqualifiziert=True, abbruch=False)
        self.assertTrue(hat_erfasste_ergebnisse(self.conn, b))

    def test_keine_teilnahme_faellt_aus_auswertung_und_zaehlt_nicht_als_starter(self):
        a, b = self._zwei_ed1_teilnehmer()
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", 50, 35)
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", 55, 38)
        fertig, _ = berechne_auswertung(self.conn)
        self.assertEqual(fertig[0].von_startern, 2)

        setze_keine_teilnahme(self.conn, b, True)
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual([t.id for t in fertig], [str(a)])
        self.assertEqual(fertig[0].von_startern, 1)
        self.assertEqual(ausstehend, [])

        # Zurücknehmen: das gespeicherte Ergebnis ist wieder wirksam.
        setze_keine_teilnahme(self.conn, b, False)
        fertig, _ = berechne_auswertung(self.conn)
        self.assertEqual({t.id for t in fertig}, {str(a), str(b)})

    def test_keine_teilnahme_nicht_in_ausstehend_und_lk_uebersicht(self):
        a, b = self._zwei_ed1_teilnehmer()
        setze_keine_teilnahme(self.conn, b, True)
        _, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual([t["id"] for t in ausstehend], [a])
        self.assertEqual(berechne_teilnehmer_lk_uebersicht(self.conn)["ed"][1]["Trümmerfeld"], 1)
        setze_keine_teilnahme(self.conn, a, True)
        self.assertEqual(alle_leistungsklassen(self.conn), [])

    def test_migration_ergaenzt_keine_teilnahme_spalte_in_alter_termin_datei(self):
        self._lege_alte_teilnehmer_tabelle_an()
        self.conn.execute(
            "INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer) "
            "VALUES ('Alt', 'Vorname', 'Hund', 'ED', 1, 'Trümmerfeld', 1)"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        alt = list_teilnehmer(conn)[0]
        self.assertEqual(alt["keine_teilnahme"], 0)
        self.assertEqual(len(list_teilnehmer(conn, nur_teilnehmende=True)), 1)
        setze_keine_teilnahme(conn, alt["id"], True)
        self.assertEqual(list_teilnehmer(conn, nur_teilnehmende=True), [])

    def test_migration_ergaenzt_bezahlt_und_gegenstand_zuordnung_spalten_in_alter_termin_datei(self):
        # Simuliert eine Termin-Datei, die vor Einführung der Bezahlt-Markierung UND der
        # Gegenstand-Disziplin-Zuordnung angelegt wurde (Tabelle "teilnehmer" ohne diese
        # Spalten) - init_db muss sie nachträglich ergänzen, ohne bestehende Daten zu
        # verlieren. Bestehende Teilnehmer gelten dabei als "noch nicht bezahlt" und ihre
        # Gegenstände als "frei" (NULL), nicht als automatisch einer Disziplin zugeordnet.
        self._lege_alte_teilnehmer_tabelle_an()
        self.conn.execute(
            "INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer, gegenstand_1) "
            "VALUES ('Alt', 'Vorname', 'Hund', 'ED', 1, 'Trümmerfeld', 1, 'Korken')"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        alt = list_teilnehmer(conn)[0]
        self.assertEqual(alt["nachname"], "Alt")
        self.assertEqual(alt["bezahlt"], 0)
        self.assertIsNone(alt["gegenstand_1_disziplin"])
        self.assertIsNone(gegenstand_fuer_disziplin(alt, "Trümmerfeld"))
        # setze_bezahlt/update_teilnehmer funktionieren danach ganz normal weiter.
        setze_bezahlt(conn, alt["id"], True)
        self.assertEqual(get_teilnehmer(conn, alt["id"])["bezahlt"], 1)
        update_teilnehmer(conn, alt["id"], NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, gegenstand_1="Korken", gegenstand_1_disziplin="Trümmerfeld",
        ))
        self.assertEqual(get_teilnehmer(conn, alt["id"])["gegenstand_1_disziplin"], "Trümmerfeld")

    def test_migration_ergaenzt_verwaltungs_und_kontaktfelder_in_alter_termin_datei(self):
        # Simuliert eine Termin-Datei, die vor Einführung der Verwaltungs-/Kontaktdaten
        # (Verband, Mitgliedsnummer, Wurftag, Straße, Hausnummer, PLZ, Ort, E-Mail,
        # Telefon) angelegt wurde - init_db muss sie nachträglich ergänzen, ohne
        # bestehende Daten zu verlieren. Bestehende Teilnehmer gelten dabei als ohne
        # hinterlegte Verwaltungs-/Kontaktdaten (NULL), nicht mit irgendeinem Default.
        self._lege_alte_teilnehmer_tabelle_an(", bezahlt INTEGER NOT NULL DEFAULT 0")
        self.conn.execute(
            "INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer) "
            "VALUES ('Alt', 'Vorname', 'Hund', 'ED', 1, 'Trümmerfeld', 1)"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        alt = list_teilnehmer(conn)[0]
        self.assertEqual(alt["nachname"], "Alt")
        for spalte in (
            "verband", "mitgliedsnummer", "wurftag", "strasse", "hausnummer", "plz", "ort", "email", "telefon",
        ):
            self.assertIsNone(alt[spalte])
        # update_teilnehmer funktioniert danach ganz normal weiter, auch für die neuen Felder.
        update_teilnehmer(conn, alt["id"], NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, plz="61479", ort="Höppern",
        ))
        aktualisiert = get_teilnehmer(conn, alt["id"])
        self.assertEqual(aktualisiert["plz"], "61479")
        self.assertEqual(aktualisiert["ort"], "Höppern")

    def test_teilnehmer_verwaltungs_und_kontaktfelder_werden_gespeichert(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=4,
            verband="VDH", mitgliedsnummer="12345", wurftag="2023-04-01",
            strasse="Hauptstraße", hausnummer="12a", plz="61479", ort="Höppern",
            email="katrin.holst@example.com", telefon="06171 123456",
        ))
        t = get_teilnehmer(self.conn, tid)
        self.assertEqual(t["verband"], "VDH")
        self.assertEqual(t["mitgliedsnummer"], "12345")
        self.assertEqual(t["wurftag"], "2023-04-01")
        self.assertEqual(t["strasse"], "Hauptstraße")
        self.assertEqual(t["hausnummer"], "12a")
        self.assertEqual(t["plz"], "61479")
        self.assertEqual(t["ort"], "Höppern")
        self.assertEqual(t["email"], "katrin.holst@example.com")
        self.assertEqual(t["telefon"], "06171 123456")

        # Alle neuen Felder sind optional - ohne Angabe bleiben sie NULL.
        tid2 = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Ohne", vorname="Zusatzdaten", rufname_hund="Bello",
            art="DK", stufe=2, startnummer=5,
        ))
        t2 = get_teilnehmer(self.conn, tid2)
        for spalte in (
            "verband", "mitgliedsnummer", "wurftag", "strasse", "hausnummer", "plz", "ort", "email", "telefon",
        ):
            self.assertIsNone(t2[spalte])

    def test_teilnehmer_rasse_tollwutimpfung_und_halter_werden_gespeichert(self):
        # Nutzerwunsch (20.09., Anmerkung zum Programm): Rasse/Tollwutimpfung stehen auf
        # dem echten Meldeformular, ebenso ein eigener Halter-Block ("falls abweichend
        # von Teilnehmer"), der bewusst NUR befüllt wird, wenn der Halter tatsächlich
        # eine andere Person als der Hundeführer ist.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=4,
            rasse="Labrador Retriever", tollwutimpfung_bis="2027-05-01",
            halter_vorname="Peter", halter_nachname="Holst",
            halter_strasse="Nebenweg", halter_hausnummer="3",
            halter_plz="61479", halter_ort="Höppern",
            halter_mitgliedsverein="SGV Köppern e.V.", halter_mitgliedsnummer="98765",
            halter_lu_nr="LU-42",
        ))
        t = get_teilnehmer(self.conn, tid)
        self.assertEqual(t["rasse"], "Labrador Retriever")
        self.assertEqual(t["tollwutimpfung_bis"], "2027-05-01")
        self.assertEqual(t["halter_vorname"], "Peter")
        self.assertEqual(t["halter_nachname"], "Holst")
        self.assertEqual(t["halter_strasse"], "Nebenweg")
        self.assertEqual(t["halter_hausnummer"], "3")
        self.assertEqual(t["halter_plz"], "61479")
        self.assertEqual(t["halter_ort"], "Höppern")
        self.assertEqual(t["halter_mitgliedsverein"], "SGV Köppern e.V.")
        self.assertEqual(t["halter_mitgliedsnummer"], "98765")
        self.assertEqual(t["halter_lu_nr"], "LU-42")

        # Ohne abweichenden Halter (Normalfall) bleiben alle Halter-Felder NULL.
        tid2 = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Ohne", vorname="Halter", rufname_hund="Bello", art="DK", stufe=2, startnummer=5,
        ))
        t2 = get_teilnehmer(self.conn, tid2)
        for spalte in (
            "rasse", "tollwutimpfung_bis", "halter_vorname", "halter_nachname", "halter_strasse",
            "halter_hausnummer", "halter_plz", "halter_ort", "halter_mitgliedsverein",
            "halter_mitgliedsnummer", "halter_lu_nr",
        ):
            self.assertIsNone(t2[spalte])

    def test_migration_ergaenzt_rasse_tollwutimpfung_und_halterfelder_in_alter_termin_datei(self):
        # Simuliert eine Termin-Datei von vor Einführung von Rasse/Tollwutimpfung/Halter-
        # Block (Tabelle "teilnehmer" mit allen ZUVOR bereits vorhandenen, aber ohne die
        # NEUEN Spalten) - init_db muss sie nachträglich ergänzen, ohne bestehende Daten
        # zu verlieren.
        self._lege_alte_teilnehmer_tabelle_an(
            ", bezahlt INTEGER NOT NULL DEFAULT 0, gegenstand_1_disziplin TEXT, "
            "gegenstand_2_disziplin TEXT, gegenstand_3_disziplin TEXT, verband TEXT, "
            "mitgliedsnummer TEXT, wurftag TEXT, strasse TEXT, hausnummer TEXT, plz TEXT, "
            "ort TEXT, email TEXT, telefon TEXT"
        )
        self.conn.execute(
            "INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer) "
            "VALUES ('Alt', 'Vorname', 'Hund', 'ED', 1, 'Trümmerfeld', 1)"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        alt = list_teilnehmer(conn)[0]
        self.assertEqual(alt["nachname"], "Alt")
        for spalte in (
            "rasse", "tollwutimpfung_bis", "halter_vorname", "halter_nachname", "halter_strasse",
            "halter_hausnummer", "halter_plz", "halter_ort", "halter_mitgliedsverein",
            "halter_mitgliedsnummer", "halter_lu_nr",
        ):
            self.assertIsNone(alt[spalte])
        # update_teilnehmer funktioniert danach ganz normal weiter, auch für die neuen Felder.
        update_teilnehmer(conn, alt["id"], NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, rasse="Beagle", halter_vorname="Peter",
        ))
        aktualisiert = get_teilnehmer(conn, alt["id"])
        self.assertEqual(aktualisiert["rasse"], "Beagle")
        self.assertEqual(aktualisiert["halter_vorname"], "Peter")

    def test_migration_ergaenzt_geburtsdatum_spalte_in_alter_termin_datei(self):
        # Nutzerwunsch (21.09., Rückmeldung "Statistik/Jugendliche"): init_db muss das neue
        # Feld 'geburtsdatum' (Grundlage für ist_jugendlicher()) in einer bereits vorher
        # angelegten Termin-Datei/-Datenbank nachträglich ergänzen, ohne bestehende Daten
        # zu verlieren. Simuliert eine Termin-Datei von VOR dieser Migration, aber MIT den
        # bereits vorher vorhandenen Rasse/Tollwutimpfung/Halter-Feldern (die kamen früher
        # dazu, siehe vorheriger Test).
        self._lege_alte_teilnehmer_tabelle_an(
            ", bezahlt INTEGER NOT NULL DEFAULT 0, gegenstand_1_disziplin TEXT, "
            "gegenstand_2_disziplin TEXT, gegenstand_3_disziplin TEXT, verband TEXT, "
            "mitgliedsnummer TEXT, wurftag TEXT, strasse TEXT, hausnummer TEXT, plz TEXT, "
            "ort TEXT, email TEXT, telefon TEXT, rasse TEXT, tollwutimpfung_bis TEXT, "
            "halter_vorname TEXT, halter_nachname TEXT, halter_strasse TEXT, "
            "halter_hausnummer TEXT, halter_plz TEXT, halter_ort TEXT, "
            "halter_mitgliedsverein TEXT, halter_mitgliedsnummer TEXT, halter_lu_nr TEXT"
        )
        self.conn.execute(
            "INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer) "
            "VALUES ('Alt', 'Vorname', 'Hund', 'ED', 1, 'Trümmerfeld', 1)"
        )
        self.conn.commit()

        conn = self._neu_verbinden()
        alt = list_teilnehmer(conn)[0]
        self.assertEqual(alt["nachname"], "Alt")
        self.assertIsNone(alt["geburtsdatum"])
        # update_teilnehmer funktioniert danach ganz normal weiter, auch für das neue Feld.
        update_teilnehmer(conn, alt["id"], NeuerTeilnehmer(
            nachname="Alt", vorname="Vorname", rufname_hund="Hund", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, geburtsdatum="2010-05-01",
        ))
        self.assertEqual(get_teilnehmer(conn, alt["id"])["geburtsdatum"], "2010-05-01")

    def test_ist_jugendlicher_alterskriterium(self):
        # Nutzerwunsch (21.09.): unter 18 Jahre am Prüfungstag (Stichtag), nicht am
        # heutigen Tag - reine Datumsrechnung, braucht keine Datenbank.
        self.assertTrue(ist_jugendlicher("2010-01-01", "2026-09-19"))  # 16 Jahre
        self.assertFalse(ist_jugendlicher("2000-01-01", "2026-09-19"))  # 26 Jahre
        # Geburtstag ist genau der Stichtag: an diesem Tag bereits (gerade) volljährig.
        self.assertFalse(ist_jugendlicher("2008-09-19", "2026-09-19"))  # wird an diesem Tag 18
        # Einen Tag vor dem 18. Geburtstag noch minderjährig.
        self.assertTrue(ist_jugendlicher("2008-09-20", "2026-09-19"))
        # Fehlende/nicht lesbare Werte liefern sicher False statt eines Fehlers.
        self.assertFalse(ist_jugendlicher(None, "2026-09-19"))
        self.assertFalse(ist_jugendlicher("2010-01-01", None))
        self.assertFalse(ist_jugendlicher("keine-datumsangabe", "2026-09-19"))
        # Codeprüfung 22.09. (M5): ein Altbestand in TT.MM.JJJJ wird ebenfalls gelesen,
        # statt still als "nicht jugendlich" zu zählen.
        self.assertTrue(ist_jugendlicher("01.01.2010", "2026-09-19"))
        self.assertTrue(ist_jugendlicher("2010-01-01", "19.09.2026"))

    def test_importiere_teilnehmer_aus_csv_uebernimmt_und_normalisiert_datumsfelder(self):
        # Codeprüfung 22.09. (M5/M6): geburtsdatum wird jetzt importiert, TT.MM.JJJJ wird
        # in JJJJ-MM-TT umgewandelt, ein ungültiges Datum überspringt die Zeile.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin,geburtsdatum,wurftag,tollwutimpfung_bis\n"
                "Jung,Jana,Rex,DK,1,,1.5.2010,01.04.2023,2027-05-01\n"
                "Falsch,Fritz,Bello,DK,1,,,,31.02.2027\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 1)
            self.assertEqual(len(ergebnis.fehler), 1)
            self.assertIn("Zeile 3", ergebnis.fehler[0])
            self.assertIn("Tollwutimpfung", ergebnis.fehler[0])
            jung = list_teilnehmer(self.conn)[0]
            self.assertEqual(jung["geburtsdatum"], "2010-05-01")
            self.assertEqual(jung["wurftag"], "2023-04-01")
            self.assertEqual(jung["tollwutimpfung_bis"], "2027-05-01")
        finally:
            os.remove(pfad)

    def test_beispiel_csv_auf_der_projektseite_importiert_fehlerfrei(self):
        # docs/beispiel_teilnehmer.csv wird auf der Projektseite, im Handbuch und in der
        # App-Hilfe zum Ausprobieren angeboten (27.09.2026) - sie muss zu CSV_IMPORT_SPALTEN
        # und den Prüfregeln passen, auch wenn sich diese später ändern.
        pfad = pathlib.Path(__file__).resolve().parent / "docs" / "beispiel_teilnehmer.csv"
        ergebnis = importiere_teilnehmer_aus_csv(self.conn, str(pfad))
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(ergebnis.importiert, 20)
        teilnehmer = list_teilnehmer(self.conn)
        self.assertEqual(sum(t["art"] == "DK" for t in teilnehmer), 6)
        ed_kombinationen = {(t["stufe"], t["disziplin"]) for t in teilnehmer if t["art"] == "ED"}
        self.assertEqual(len(ed_kombinationen), 9)  # jede LK mit jeder Disziplin

    def test_importiere_teilnehmer_aus_csv_legt_teilnehmer_an(self):
        # Nutzerwunsch (20.09.): Meldeformulare per KI-System in eine CSV umwandeln lassen
        # (siehe FormularImportTab/_formular_import_prompt() in desktop_formular.py) und diese CSV hier
        # importieren, statt Teilnehmer von Hand abzutippen.
        # Eigene temporäre Datei statt einer Ableitung aus self.pfad (das existiert bei
        # TestDatenbankPostgres nicht - dort setzt _PostgresBackendMixin.setUp() kein
        # self.pfad, da es dort keine SQLite-Datei gibt; die CSV-Datei selbst hat mit dem
        # jeweiligen Datenbank-Backend ohnehin nichts zu tun, siehe CI-Fund in Fortschritt.md).
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin,verein,rasse,halter_vorname\n"
                "Holst,Katrin,Freda,ED,1,Trümmerfeld,SGV Köppern e.V.,Labrador,\n"
                "Meier,Jan,Rex,DK,2,,SGV Köppern e.V.,,Peter Meier\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 2)
            self.assertEqual(ergebnis.fehler, [])
            teilnehmer = {t["nachname"]: t for t in list_teilnehmer(self.conn)}
            self.assertEqual(teilnehmer["Holst"]["art"], "ED")
            self.assertEqual(teilnehmer["Holst"]["disziplin"], "Trümmerfeld")
            self.assertEqual(teilnehmer["Holst"]["rasse"], "Labrador")
            self.assertEqual(teilnehmer["Meier"]["art"], "DK")
            self.assertIsNone(teilnehmer["Meier"]["disziplin"])
            self.assertEqual(teilnehmer["Meier"]["halter_vorname"], "Peter Meier")
        finally:
            os.remove(pfad)

    def test_importiere_teilnehmer_aus_csv_ueberspringt_fehlerhafte_zeile_und_importiert_rest(self):
        # Eigene temporäre Datei statt Ableitung aus self.pfad, siehe Kommentar im
        # vorigen Test.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin\n"
                "Gut,Erster,Hund1,ED,1,Trümmerfeld\n"
                # Fehlt: rufname_hund
                ",Zweiter,,DK,1,\n"
                # Ungültige Art
                "Schlecht,Dritter,Hund3,XX,1,\n"
                "Gut,Vierter,Hund4,DK,3,\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 2)
            self.assertEqual(len(ergebnis.fehler), 2)
            self.assertIn("Zeile 3", ergebnis.fehler[0])
            self.assertIn("Zeile 4", ergebnis.fehler[1])
            namen = {t["nachname"] for t in list_teilnehmer(self.conn)}
            self.assertEqual(namen, {"Gut"})
        finally:
            os.remove(pfad)

    def test_import_ausdruecke_sind_gleichwertig_und_linear(self):
        """Sicherheitskorrektur I-2: Die Ersatzfunktionen für `\\s*cm\\s*$` und `„[^“]*“` liefern
        dasselbe wie die früheren Ausdrücke und brauchen auf sehr langen Werten kaum Zeit."""
        import re
        import time

        from db_import import _ohne_cm, _ohne_werte_in_anfuehrungszeichen
        for text in ("45 cm", "45cm", "45 CM  ", "cm", "  ", "", "45", "4 5 cm", "45 c m", "x cm cm", "12 Cm\t"):
            with self.subTest(cm=text):
                self.assertEqual(_ohne_cm(text), re.sub(r"\s*cm\s*$", "", text, flags=re.IGNORECASE))
        for text in ("Art „X“ ist ungültig", "„a“ und „b“ fehlt", "„offen", "a „x“ „y", "„“", "ohne", "„a„b“c“"):
            with self.subTest(zitat=text):
                self.assertEqual(_ohne_werte_in_anfuehrungszeichen(text), re.sub(r"„[^“]*“", "", text))
        beginn = time.monotonic()
        _ohne_cm("4" + " " * 400_000 + "5")
        _ohne_werte_in_anfuehrungszeichen("„" * 200_000)
        self.assertLess(time.monotonic() - beginn, 5)

    def test_csv_import_entfernt_unsichtbare_zeichen_und_kuerzt_meldungen(self):
        """Sicherheitskorrektur I-6/I-7: Nullbreiten-Zeichen im Namen verhindern die Dublettenerkennung
        nicht mehr, und ein langer Wert mit Umbruch erscheint einzeilig und gekürzt in der Meldung."""
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        nullbreit, weiches_trennzeichen = chr(0x200B), chr(0x00AD)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin\n"
                "Beispiel,Erster,Hund1,DK,1,\n"
                f"Beispiel{nullbreit},Erster,Hund{weiches_trennzeichen}1,DK,1,\n"
                f"Zeile,Zweiter,Hund2,\"X{chr(10)}{'Y' * 5000}\",1,\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.uebersprungen), 1)
        self.assertIn("bereits gemeldet", ergebnis.uebersprungen[0])
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertNotIn("\n", ergebnis.fehler[0])
        self.assertLess(len(ergebnis.fehler[0]), 300)

    def test_csv_formelschutz_sieht_hinter_unsichtbare_zeichen(self):
        """Sicherheitskorrektur I-8: Formelanfang hinter Steuer- oder Formatzeichen wird geschützt."""
        from db_import import _csv_zelle_absichern
        # Nullbreites Leerzeichen, Byte-Reihenfolge-Marke, Wortverbinder, weiches Trennzeichen,
        # Schreibrichtungs-Umkehr und Steuerzeichen (als Codepunkte, damit sie im Quelltext sichtbar sind).
        versteckte = [chr(punkt) for punkt in (0x200B, 0xFEFF, 0x2060, 0x00AD, 0x202E, 0x00)]
        for versteckt in (*versteckte, " " + chr(0x200B) + " "):
            for formel in ("=1+1", "+1+1", "@SUM(1)"):
                with self.subTest(versteckt=repr(versteckt), formel=formel):
                    self.assertTrue(_csv_zelle_absichern(versteckt + formel).startswith("'"))
        self.assertEqual(_csv_zelle_absichern("Anna"), "Anna")
        self.assertEqual(_csv_zelle_absichern(chr(0x200B) + "Anna"), chr(0x200B) + "Anna")

    def test_formelschutz_ist_linear_und_dublettenschluessel_ignoriert_unsichtbares(self):
        """Sicherheitskorrektur I-2/I-7: viele führende Hochkommas brauchen kaum Zeit; ein gespeicherter
        Name mit Nullbreiten-Zeichen gilt für die Dublettenerkennung als derselbe Name."""
        import time

        from db_import import _braucht_schutz, _meldungs_schluessel
        beginn = time.monotonic()
        self.assertTrue(_braucht_schutz("'" * 200_000 + "=1"))  # quadratisch wären das rund 5 s
        self.assertLess(time.monotonic() - beginn, 4)
        nullbreit = chr(0x200B)
        self.assertEqual(
            _meldungs_schluessel("Anna" + nullbreit, "B", "C", "DK", 1, None),
            _meldungs_schluessel("Anna", "B", "C", "DK", 1, None),
        )

    def test_add_teilnehmer_lehnt_ueberlange_felder_ab(self):
        """Sicherheitskorrektur I-5: Jedes Textfeld hat eine Obergrenze; darüber wird mit Feldname
        abgelehnt (nichts wird still gekürzt), genau auf der Grenze geht es noch."""
        import dataclasses

        from db import FELD_LAENGEN
        basis = NeuerTeilnehmer(nachname="A", vorname="B", rufname_hund="H", art="DK", stufe=1)
        for feld, hoechstens in FELD_LAENGEN.items():
            with self.subTest(feld=feld):
                if feld != "geschlecht":  # dort lässt die CHECK-Regel nur zwei Werte zu
                    add_teilnehmer(self.conn, dataclasses.replace(basis, **{feld: "x" * hoechstens}))
                with self.assertRaises(ValueError) as fehler:
                    add_teilnehmer(self.conn, dataclasses.replace(basis, **{feld: "x" * (hoechstens + 1)}))
                self.assertIn("zu lang", str(fehler.exception))
        self.assertEqual(len(list_teilnehmer(self.conn)), len(FELD_LAENGEN) - 1)

    def test_set_veranstaltung_begrenzt_textfelder_nur_bei_aenderung(self):
        """Sicherheitskorrektur I-5 (Veranstaltungsfelder): zu lange Werte werden abgelehnt, ein
        schon gespeicherter langer Altwert blockiert aber das Speichern anderer Angaben nicht."""
        from db import VERANSTALTUNG_LAENGEN
        for feld, (_bezeichnung, hoechstens) in VERANSTALTUNG_LAENGEN.items():
            with self.subTest(feld=feld):
                werte = {"verein": "V", "datum": "2026-11-14", feld: "x" * hoechstens}
                set_veranstaltung(self.conn, **werte)
                werte[feld] = "x" * (hoechstens + 1)
                with self.assertRaises(ValueError) as fehler:
                    set_veranstaltung(self.conn, **werte)
                self.assertIn("zu lang", str(fehler.exception))
        set_veranstaltung(self.conn, verein="V", datum="2026-11-14")
        self.conn.execute("UPDATE veranstaltung SET ort = ?", ("O" * 300,))
        self.conn.commit()
        set_veranstaltung(self.conn, verein="V", datum="2026-11-15", ort="O" * 300)  # unverändert: erlaubt
        with self.assertRaises(ValueError):
            set_veranstaltung(self.conn, verein="V", datum="2026-11-15", ort="O" * 301)

    def test_add_teilnehmer_prueft_schulterhoehe_und_zu_grosse_zahlen(self):
        """Sicherheitskorrektur I-1: Schulterhöhe nur 1 bis 100 cm, riesige Zahlen werden abgelehnt
        statt in der Datenbank zu scheitern."""
        basis = {"nachname": "A", "vorname": "B", "rufname_hund": "H", "art": "DK", "stufe": 1}
        for wert in (0, -1, 101, 10 ** 40):
            with self.subTest(schulterhoehe=wert), self.assertRaises(ValueError):
                add_teilnehmer(self.conn, NeuerTeilnehmer(schulterhoehe_cm=wert, **basis))
        with self.assertRaises(ValueError):
            add_teilnehmer(self.conn, NeuerTeilnehmer(startnummer=10 ** 40, **basis))
        for wert in (None, 1, 100):
            add_teilnehmer(self.conn, NeuerTeilnehmer(schulterhoehe_cm=wert, **basis))
        self.assertEqual(len(list_teilnehmer(self.conn)), 3)

    def test_update_teilnehmer_prueft_nur_geaenderte_felder(self):
        """Beim Bearbeiten gelten die Grenzen für geänderte Felder; ein Altwert über der Grenze
        blockiert andere Änderungen nicht."""
        basis = {"nachname": "A", "vorname": "B", "rufname_hund": "H", "art": "DK", "stufe": 1}
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(**basis))
        neu = NeuerTeilnehmer(**{**basis, "nachname": "N" * 101})
        with self.assertRaises(ValueError):
            update_teilnehmer(self.conn, tid, neu)
        with self.assertRaises(ValueError):
            update_teilnehmer(self.conn, tid, NeuerTeilnehmer(schulterhoehe_cm=101, **basis))
        self.assertEqual(get_teilnehmer(self.conn, tid)["nachname"], "A")
        # Altwert über der Grenze (z. B. aus einer älteren Datei) bleibt änderbar, solange er gleich bleibt
        self.conn.execute("UPDATE teilnehmer SET nachname = ?, schulterhoehe_cm = 150 WHERE id = ?",
                          ("N" * 150, tid))
        self.conn.commit()
        alt = NeuerTeilnehmer(**{**basis, "nachname": "N" * 150, "vorname": "Neu"}, schulterhoehe_cm=150)
        update_teilnehmer(self.conn, tid, alt)
        self.assertEqual(get_teilnehmer(self.conn, tid)["vorname"], "Neu")
        with self.assertRaises(ValueError):  # ein geänderter, weiterhin zu langer Wert wird abgelehnt
            update_teilnehmer(self.conn, tid, NeuerTeilnehmer(
                **{**basis, "nachname": "N" * 151}, schulterhoehe_cm=150))

    def test_csv_import_lehnt_ueberlange_werte_und_riesige_schulterhoehe_je_zeile_ab(self):
        """Sicherheitskorrektur I-5/I-1: Eine solche Zeile ist nur ihr eigener Fehler, der Rest wird
        importiert (vorher brach eine riesige Schulterhöhe den ganzen Import ab)."""
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin,schulterhoehe_cm\n"
                "Gut,Erster,Hund1,DK,1,,45\n"
                f"{'N' * 101},Zweiter,Hund2,DK,1,,\n"
                "Gut,Dritter,Hund3,DK,1,,1" + "0" * 40 + "\n"
                "Gut,Vierter,Hund4,DK,1,,0\n"
                "Gut,Fuenfter,Hund5,DK,1,,101\n"
                "Gut,Sechster,Hund6,DK,1,,100\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual(ergebnis.importiert, 2)
        self.assertEqual(len(ergebnis.fehler), 4)
        self.assertIn("zu lang", ergebnis.fehler[0])
        for fehler in ergebnis.fehler[1:]:
            self.assertIn("Schulterhöhe", fehler)

    def test_importiere_teilnehmer_aus_csv_ueberspringt_ungueltiges_geschlecht(self):
        # Regression: geschlecht wurde bisher nicht validiert, sodass ein von einer KI
        # gelieferter Wert wie "weiblich" statt "Hündin"/"Rüde" eine sqlite3.IntegrityError
        # auslöste, die NICHT vom try/except ValueError abgefangen wurde - dadurch brach der
        # komplette Import ab, statt nur die eine Zeile zu überspringen (im Widerspruch zum
        # eigenen Docstring von importiere_teilnehmer_aus_csv()). Siehe Fortschritt.md.
        # Eigene temporäre Datei statt Ableitung aus self.pfad, siehe Kommentar im
        # ersten CSV-Import-Test oben.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin,geschlecht\n"
                "Schlecht,Erster,Hund1,ED,1,Trümmerfeld,weiblich\n"
                "Gut,Zweiter,Hund2,DK,2,,Hündin\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 1)
            self.assertEqual(len(ergebnis.fehler), 1)
            self.assertIn("Zeile 2", ergebnis.fehler[0])
            self.assertIn("Geschlecht", ergebnis.fehler[0])
            namen = {t["nachname"] for t in list_teilnehmer(self.conn)}
            self.assertEqual(namen, {"Gut"})
        finally:
            os.remove(pfad)

    def test_importiere_teilnehmer_aus_csv_liest_windows_kodierung(self):
        # Eine mit Windows-ANSI statt UTF-8 gespeicherte CSV-Datei (auf deutschem Windows
        # beim "CSV speichern unter" in Excel der Standard). Ursprünglich (QS-Fund 21.09.)
        # ein Absturz, danach ein sauberer Abbruch mit Fehlermeldung; seit dem UX-Test
        # 02.10.2026 (U10/N1) wird die Datei stattdessen als Windows-1252 gelesen und
        # vollständig importiert - wie beim OMA-Import. Viele Zeilen, damit der Fall
        # "Sonderzeichen erst weit hinten in der Datei" mit abgedeckt ist.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "wb") as f:
            # Komplett Windows-1252 wie Excel "CSV (Trennzeichen-getrennt)" (UX-Test U10).
            f.write("nachname,vorname,rufname_hund,art,stufe,disziplin\n".encode("cp1252"))
            for i in range(300):
                f.write(f"Gut{i},Vorname{i},Hund{i},ED,1,Trümmerfeld\n".encode("cp1252"))
            # Eine mit Windows-1252 statt UTF-8 kodierte Zeile (enthält ein ü als 0xFC,
            # in UTF-8 ungültig als Fortsetzungsbyte) - löst beim Lesen als UTF-8 einen
            # UnicodeDecodeError aus.
            f.write("Schlecht,Zweiter,H\xfcndchen,ED,1,Trümmerfeld\n".encode("cp1252"))
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            # UX-Test 02.10.2026, U10/N1: nicht-UTF-8-Dateien (Excel "CSV (Trennzeichen-
            # getrennt)" speichert Windows-1252) werden jetzt als Windows-1252 gelesen,
            # statt mit einer Fehlermeldung abzubrechen - wie beim OMA-Import.
            self.assertEqual(ergebnis.fehler, [])
            self.assertEqual(ergebnis.importiert, 301)
            hunde = {t["rufname_hund"] for t in list_teilnehmer(self.conn)}
            self.assertIn("H\xfcndchen", hunde)
        finally:
            os.remove(pfad)

    def test_importiere_teilnehmer_aus_csv_mit_semikolon_wie_excel(self):
        # UX-Test 02.10.2026, U10: deutsches Excel trennt mit Semikolon.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="cp1252") as f:
            f.write("nachname;vorname;rufname_hund;art;stufe;disziplin;verein\r\n")
            f.write("Müller;Jörg;Bärli;ED;1;Trümmerfeld;SV Köln, Süd\r\n")
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (1, []))
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["nachname"], t["rufname_hund"], t["verein"]), ("Müller", "Bärli", "SV Köln, Süd"))

    def test_teilnehmer_csv_export_und_wieder_import(self):
        # UX-Test 02.10.2026, N1: Export Excel-freundlich (Semikolon, BOM, TT.MM.JJJJ)
        # mit Startnummer/Bezahlt/Status; derselbe Export lässt sich wieder einlesen.
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Müller", vorname="Jörg", rufname_hund="Bärli", art="ED", stufe=2,
            disziplin="Flächensuche", startnummer=7, verein="SV Köln; Süd", wurftag="2021-03-12",
            bezahlt=True,
        ))
        abgesagt = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Abs", vorname="Age", rufname_hund="Sagt", art="DK", stufe=1,
        ))
        setze_keine_teilnahme(self.conn, abgesagt, True)
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            self.assertEqual(exportiere_teilnehmer_csv(self.conn, pfad), 2)
            with open(pfad, "rb") as f:
                roh = f.read()
            self.assertTrue(roh.startswith(b"\xef\xbb\xbf"))
            text = roh.decode("utf-8-sig")
            kopf = text.splitlines()[0]
            erste = next(z for z in text.splitlines() if "Müller" in z)
            self.assertTrue(kopf.startswith("startnummer;nachname;vorname;"))
            self.assertIn("12.03.2021", erste)
            self.assertIn('"SV Köln; Süd"', erste)
            self.assertTrue(erste.endswith(";ja;"))

            ziel = init_db(os.path.join(tempfile.mkdtemp(), "ziel.sqlite"))
            ergebnis = importiere_teilnehmer_aus_csv(ziel, pfad)
            self.assertEqual((ergebnis.importiert, ergebnis.fehler), (2, []))
            mueller = next(t for t in list_teilnehmer(ziel) if t["nachname"] == "Müller")
            self.assertEqual((mueller["verein"], mueller["wurftag"], mueller["disziplin"]),
                             ("SV Köln; Süd", "2021-03-12", "Flächensuche"))
            ziel.close()
        finally:
            os.remove(pfad)

    def test_csv_formelschutz_telefon_und_symmetrie(self):
        """Desktop-Prüfung 14.10.2026, Teil 6 Nr. 3 und 10."""
        from db_import import _csv_wert, _csv_zelle_absichern

        self.assertEqual(_csv_zelle_absichern("+43-1-5551234"), "'+43-1-5551234")
        self.assertEqual(_csv_zelle_absichern("+49/170/1234567"), "'+49/170/1234567")
        self.assertEqual(_csv_zelle_absichern("+491701234567"), "'+491701234567")
        self.assertEqual(_csv_zelle_absichern("-1-1"), "'-1-1")
        self.assertEqual(_csv_zelle_absichern("+49 170 1234567"), "+49 170 1234567")
        self.assertEqual(_csv_zelle_absichern("-"), "-")
        for wert in ("+43-1-5551234", "+49/170/1234567", "' =x", "''=x", "' '=x", "'=x", "'\t=x",
                     "-", "+49 170 1234567", "'normal", "'+49 170 1234567", "'-", "' -",
                     "''-", "''+49 170 1234567"):
            with self.subTest(wert=wert):
                self.assertEqual(_csv_wert({"x": _csv_zelle_absichern(wert)}, "x"), wert.strip())

    def test_csv_import_liest_altexporte_mit_hochkomma_richtig(self):
        """OFFEN.md B3 (19.10.2026): Exporte vor dem 14.10.2026 schützten einen echten Wert
        "'+49 170 …" bzw. "'-" als "''+49 170 …"/"''-"; der Import nimmt ein "'" wieder ab."""
        from db_import import _csv_wert, _csv_zelle_absichern

        self.assertEqual(_csv_wert({"x": "''+49 170 1234567"}, "x"), "'+49 170 1234567")
        self.assertEqual(_csv_wert({"x": "''-"}, "x"), "'-")
        # Ohne vorangestelltes "'" bleiben Telefonnummer und "-" wie bisher ungeschützt.
        self.assertEqual(_csv_zelle_absichern("+49 170 1234567"), "+49 170 1234567")
        self.assertEqual(_csv_wert({"x": "+49 170 1234567"}, "x"), "+49 170 1234567")
        self.assertEqual(_csv_wert({"x": "-"}, "x"), "-")

    def test_excel_verdacht_telefon_erst_ab_neun_ziffern(self):
        """OFFEN.md B3 (19.10.2026): Ortsnummern ohne Vorwahl lösen keinen Hinweis aus."""
        ergebnis = self._csv_import(
            "nachname;vorname;rufname_hund;art;stufe;disziplin;telefon\n"
            "Ort;Olga;Rex;DK;1;;123456\n"
            "Ort;Otto;Bello;DK;1;;12345678\n"
            "Mobil;Mia;Max;DK;1;;17012345678\n"
        )
        self.assertEqual(ergebnis.importiert, 3)
        excel = [h for h in ergebnis.hinweise if "Excel" in h]
        self.assertEqual(len(excel), 1, excel)
        self.assertIn("Telefon „17012345678“ hat keine führende 0", excel[0])

    def test_csv_export_entschaerft_formeln_und_reimport_ist_verlustfrei(self):
        # Sicherheitsbefund N1 (Marco 03.10.2026: absichern): Werte, die Excel als Formel
        # ausführen würde, bekommen ein "'" vorangestellt; Telefonnummern bleiben; der
        # Re-Import entfernt das "'" wieder.
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="=HYPERLINK(\"http://x\")", vorname="@SUM(1)", rufname_hund="-Rex+1",
            art="ED", stufe=1, disziplin="Trümmerfeld", telefon="+49 170 1234567", verein="-",
            zwingername="'=x",
        ))
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            exportiere_teilnehmer_csv(self.conn, pfad)
            with open(pfad, encoding="utf-8-sig") as f:
                zeile = f.read().splitlines()[1]
            self.assertIn("'=HYPERLINK", zeile)
            self.assertIn(";'@SUM(1);", zeile)
            self.assertIn(";'-Rex+1;", zeile)
            self.assertIn(";+49 170 1234567;", zeile)
            ziel = init_db(os.path.join(tempfile.mkdtemp(), "ziel.sqlite"))
            importiere_teilnehmer_aus_csv(ziel, pfad)
            t = list_teilnehmer(ziel)[0]
            self.assertEqual((t["nachname"], t["vorname"], t["rufname_hund"], t["telefon"], t["zwingername"]),
                             ('=HYPERLINK("http://x")', "@SUM(1)", "-Rex+1", "+49 170 1234567", "'=x"))
            ziel.close()
        finally:
            os.remove(pfad)

    def _csv_import(self, inhalt, kodierung="utf-8"):
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            with open(pfad, "w", encoding=kodierung, newline="") as datei:
                datei.write(inhalt)
            return importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)

    @staticmethod
    def _tabellendateien() -> dict:
        """Künstliche Dateien mit den Merkmalen, an denen ein Tabellenprogramm erkannt wird; `None` = keine Tabelle."""
        import zipfile
        from db_import import MAX_LISTE_BYTES

        def zip_datei(*eintraege):
            puffer = io.BytesIO()
            with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as archiv:
                for name, inhalt in eintraege:
                    archiv.writestr(name, inhalt, zipfile.ZIP_STORED if name in ("mimetype", "fuell") else None)
            return puffer.getvalue()

        def ole_datei(*namen):
            kopf = bytearray(512)
            kopf[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
            kopf[30:32] = (9).to_bytes(2, "little")   # Sektoren zu 512 Byte
            kopf[48:52] = (5000).to_bytes(4, "little")  # Verzeichnis hinter 2,5 MB Inhalt
            eintraege = b"".join(n.encode("utf-16-le").ljust(128, b"\0") for n in ("Root Entry", *namen))
            return bytes(kopf) + bytes(5000 * 512) + eintraege.ljust(512, b"\0")

        xlsx = [("[Content_Types].xml", "<x/>"), ("xl/workbook.xml", "<x/>"), ("xl/worksheets/sheet1.xml", "<x/>")]
        ods = [("mimetype", "application/vnd.oasis.opendocument.spreadsheet"), ("content.xml", "<x/>")]
        docx = [("[Content_Types].xml", "<x/>"), ("word/document.xml", "<x/>")]
        fuell = ("fuell", os.urandom(MAX_LISTE_BYTES + 1000))
        # Eingebettete Dokumente liegen unkomprimiert am Ende, ihre Eintragsnamen sind im Inhalt lesbar.
        eingebettet = {name: ("fuell", zip_datei(*inhalt)) for name, inhalt in (("docx", docx), ("xlsx", xlsx))}
        return {
            "xlsx": (zip_datei(*xlsx), "Excel-Datei"),
            "xlsm": (zip_datei(*xlsx, ("xl/vbaProject.bin", "x")), "Excel-Datei"),
            "xlsx über 2 MB": (zip_datei(fuell, *xlsx), "Excel-Datei"),
            "xls über 2 MB": (ole_datei("Workbook"), "Excel-Datei"),
            "altes xls": (ole_datei("Book"), "Excel-Datei"),
            "xlsx mit Kennwort": (ole_datei("EncryptedPackage"), "Excel-Datei"),
            "ods": (zip_datei(*ods), "OpenDocument-Tabelle (.ods)"),
            "ods über 2 MB": (zip_datei(*ods, fuell), "OpenDocument-Tabelle (.ods)"),
            "xlsx mit Word-Dokument darin": (zip_datei(*xlsx, eingebettet["docx"]), "Excel-Datei"),
            "xlsx abgeschnitten": (zip_datei(*xlsx, fuell)[:9000], "Excel-Datei"),
            "docx": (zip_datei(*docx), None),
            "docx mit Excel-Tabelle darin": (zip_datei(*docx, eingebettet["xlsx"]), None),
            "pptx": (zip_datei(("[Content_Types].xml", "<x/>"), ("ppt/presentation.xml", "<x/>")), None),
            "doc": (ole_datei("WordDocument"), None),
        }

    def test_tabellendateien_werden_am_inhalt_erkannt_und_nicht_importiert(self):
        """Marco 23.12.2026: .xlsx, .xls, .xlsm und .ods mit eigener Meldung ablehnen, auch umbenannt und über
        2 MB; beim OMA-Import ebenso."""
        self._behaeltnis_teilnehmer([(1, "DK", None)])
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "umbenannt.csv")
            for name, (inhalt, art) in self._tabellendateien().items():
                with open(pfad, "wb") as datei:
                    datei.write(inhalt)
                for importiere in (importiere_teilnehmer_aus_csv, importiere_teilnehmer_aus_oma):
                    with self.subTest(datei=name, importiere=importiere.__name__):
                        ergebnis = importiere(self.conn, pfad)
                        self.assertEqual(ergebnis.importiert, 0)
                        if art is None:
                            self.assertNotIn("Das ist eine", ergebnis.abbruch or "")
                            continue
                        self.assertTrue(ergebnis.abbruch.startswith(f"Das ist eine {art}. Bitte "), ergebnis.abbruch)
                        self.assertTrue(ergebnis.abbruch.endswith("Es wurde nichts importiert."), ergebnis.abbruch)
                        self.assertNotIn("zu groß", ergebnis.abbruch)
                        self.assertEqual("Bitte als CSV speichern" in ergebnis.abbruch,
                                         importiere is importiere_teilnehmer_aus_csv)
                        if importiere is importiere_teilnehmer_aus_csv:
                            weg = "in Excel:" if art == "Excel-Datei" else "in LibreOffice:"
                            self.assertIn(weg, ergebnis.abbruch)
                            self.assertEqual("Excel" in ergebnis.abbruch, art == "Excel-Datei")
        self.assertEqual(len(list_teilnehmer(self.conn)), 1)

    def test_csv_spalten_erklaerung_passt_zu_den_spalten(self):
        from db_import import CSV_IMPORT_SPALTEN, CSV_PFLICHTSPALTEN, CSV_SPALTEN_ERKLAERUNG, csv_pflicht
        self.assertEqual(list(CSV_SPALTEN_ERKLAERUNG), CSV_IMPORT_SPALTEN)
        self.assertTrue(all(beschriftung for beschriftung, _ in CSV_SPALTEN_ERKLAERUNG.values()))
        self.assertEqual([s for s in CSV_IMPORT_SPALTEN if csv_pflicht(s) == "Pflicht"], CSV_PFLICHTSPALTEN)
        self.assertEqual([s for s in CSV_IMPORT_SPALTEN if csv_pflicht(s) == "Pflicht bei ED"], ["disziplin"])

    def test_csv_import_erkennt_von_excel_verstuemmelte_nummern(self):
        """Desktop-Prüfung 14.10.2026, Teil 5 Nr. 1: übernehmen, aber je Zeile warnen."""
        ergebnis = self._csv_import(
            "nachname;vorname;rufname_hund;art;stufe;disziplin;chip_nr;plz;telefon\n"
            "Meyer;Mia;Rex;DK;1;;2,76098E+14;1067;1701234567\n"
            "Ok;Otto;Bello;DK;1;;276098765432101;61440;06171 1234\n"
        )
        self.assertEqual(ergebnis.importiert, 2)
        excel = [h for h in ergebnis.hinweise if "Excel" in h]
        self.assertEqual(len(excel), 2, excel)
        self.assertIn("Chip-Nr. „2,76098E+14“ wurde von Excel gekürzt", excel[0])
        self.assertIn("Telefon „1701234567“ hat keine führende 0", excel[1])

    def test_csv_import_prueft_die_kopfzeile(self):
        """Teil 5 Nr. 2: falsche Spaltennamen ergeben einen klaren Abbruch statt Fehlern je Zeile."""
        ergebnis = self._csv_import("Name;Vorname;Hund\nMeyer;Mia;Rex\n")
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (0, []))
        self.assertIn("nicht die erwarteten Spalten (fehlend: nachname, rufname_hund, art, stufe", ergebnis.abbruch)
        oma = self._csv_import("OMA-Export,Verein,2026\nStarter_Nachname\tStarter_Vorname\nA\tB\n")
        self.assertIn("OMA-Export importieren", oma.abbruch)
        # Großschreibung und Leerzeichen in der Kopfzeile sind kein Problem.
        ok = self._csv_import("Nachname, Vorname, Rufname_Hund, Art, Stufe, Disziplin\nMeyer, Mia, Rex, DK, 1,\n")
        self.assertEqual((ok.importiert, ok.fehler), (1, []))

    def test_csv_import_ueberspringt_leere_excel_zeilen_und_liest_utf16(self):
        """Teil 5 Nr. 3 und Nr. 2 d."""
        ergebnis = self._csv_import(
            "nachname;vorname;rufname_hund;art;stufe\nMeyer;Mia;Rex;DK;1\n;;;;\n;;;;\n", kodierung="utf-16"
        )
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (1, []))
        tabulator = self._csv_import("nachname\tvorname\trufname_hund\tart\tstufe\nTab\tTina\tRex\tDK\t1\n",
                                     kodierung="utf-16")
        self.assertEqual((tabulator.importiert, tabulator.fehler, tabulator.abbruch), (1, [], None))
        nur_leer = self._csv_import("nachname;vorname;rufname_hund;art;stufe\n;;;;\n;;;;;;;;\n")
        self.assertEqual(nur_leer.fehler, [])
        self.assertIn("keine Teilnehmerzeilen", " ".join(nur_leer.hinweise))

    def test_csv_import_erkennt_dublette_trotz_anderer_unicode_form(self):
        """Teil 5 Nr. 6: "Müller" (NFC) und "Mu\u0308ller" (NFD) sind dieselbe Meldung."""
        ergebnis = self._csv_import(
            "nachname;vorname;rufname_hund;art;stufe\nMüller;Mia;Rex;DK;1\nMu\u0308ller;Mia;Rex;DK;1\n"
        )
        self.assertEqual((ergebnis.importiert, len(ergebnis.uebersprungen)), (1, 1))

    def test_csv_import_leere_datei_und_fuehrende_leerzeilen(self):
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            with open(pfad, "w", encoding="utf-8") as f:
                f.write("nachname;vorname;rufname_hund;art;stufe;disziplin\n")
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 0)
            self.assertTrue(any("keine Teilnehmerzeilen" in h for h in ergebnis.hinweise))

            with open(pfad, "w", encoding="utf-8") as f:
                f.write("\n\nnachname;vorname;rufname_hund;art;stufe;disziplin\n"
                        "A;B;C;ED;1;Trümmerfeld\nX;;Y;ED;1;Trümmerfeld\n")
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 1)
            # Zeilennummer bezieht sich auf die Datei (2 Leerzeilen + Kopf + 1 gute Zeile).
            self.assertTrue(ergebnis.fehler[0].startswith("Zeile 5 (X):"), ergebnis.fehler)
        finally:
            os.remove(pfad)

    def test_csv_import_zeilennummern_zaehlen_leerzeilen_im_inneren_mit(self):
        """QS-Fund 29.11.2026: Leerzeilen zwischen den Datenzeilen verschoben die Zeilennummern."""
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            with open(pfad, "w", encoding="utf-8") as f:
                f.write("nachname;vorname;rufname_hund;art;stufe;disziplin\n"
                        "A;B;C;ED;1;Trümmerfeld\n"
                        "\n"
                        "D;E;F;XX;1;\n"
                        "\n"
                        "G;H;I;DK;9;\n")
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
            self.assertEqual(ergebnis.importiert, 1)
            self.assertEqual(len(ergebnis.fehler), 2, ergebnis.fehler)
            self.assertTrue(ergebnis.fehler[0].startswith("Zeile 4 (E D):"), ergebnis.fehler)
            self.assertTrue(ergebnis.fehler[1].startswith("Zeile 6 (H G):"), ergebnis.fehler)
        finally:
            os.remove(pfad)

    def test_csv_vorlage_hat_nur_kopfzeile(self):
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        try:
            schreibe_csv_vorlage(pfad)
            with open(pfad, encoding="utf-8-sig") as f:
                self.assertEqual(f.read().splitlines(), [";".join(CSV_IMPORT_SPALTEN)])
        finally:
            os.remove(pfad)

    # OMA-Export (Nutzerwunsch 25.09.2026): Aufbau wie die Musterdatei
    # "OMA-ExportGeneric_Spürhundesport_MUSTER.csv" - Metazeile, Tabulator, Windows-1252,
    # mehrfach "RESERVE", "-" als Leerwert.
    OMA_KOPF = [
        "UeID", "Starter_Anrede", "Starter_Vorname", "Starter_Nachname", "Starter_Geburtstag",
        "Starter_EMail", "Starter_Verein", "Starter_Verband", "Starter_MitglNr", "Starter_Land",
    ] + ["RESERVE"] * 5 + [
        "Hund_Rufname", "Hund_Zwingername", "Hund_Rasse", "Hund_Geschlecht", "Hund_Wurftag",
        "Hund_ZBRegNr", "Hund_Chipnummer", "Hund_LBVerband", "Hund_LBNummer",
    ] + ["RESERVE"] * 5 + [
        "Meldung_Status", "Meldung_Mannschaft", "Meldung_Bezahlt", "Meldung_Startgeld",
        "Meldung_Kommentar",
    ] + ["RESERVE"] * 7 + ["SHS_Disziplinen"] + ["RESERVE"] * 5

    def _oma_zeile(self, **werte):
        standard = {
            "UeID": "100001", "Starter_Anrede": "0", "Starter_Vorname": "Max",
            "Starter_Nachname": "Mustermann", "Starter_Geburtstag": "15.06.1980",
            "Starter_EMail": "max@example.org", "Starter_Verein": "Hundesportverein Musterstadt e.V.",
            "Starter_Verband": "BLV", "Starter_MitglNr": "0000 1 234 5678", "Starter_Land": "DEU",
            "Hund_Rufname": "Bella", "Hund_Zwingername": "-", "Hund_Rasse": "Mix",
            "Hund_Geschlecht": "0", "Hund_Wurftag": "10.04.2021", "Hund_ZBRegNr": "-",
            "Hund_Chipnummer": "276000000000001", "Hund_LBVerband": "BLV", "Hund_LBNummer": "10001",
            "Meldung_Status": "1", "Meldung_Mannschaft": "", "Meldung_Bezahlt": "1",
            "Meldung_Startgeld": "15", "Meldung_Kommentar": "", "SHS_Disziplinen": "LK1 Trümmersuche",
        }
        standard.update(werte)
        return "\t".join(standard.get(spalte, "-") if spalte != "RESERVE" else "-" for spalte in self.OMA_KOPF)

    def _oma_datei(self, zeilen, kodierung="cp1252", kopf=None, zeilenende="\r\n", nach_metazeile=""):
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        inhalt = "[Spürhundesport,01.05.2027,Hundesportverein Musterstadt e.V. (BLV)]" + zeilenende + nach_metazeile
        inhalt += "\t".join(kopf or self.OMA_KOPF) + zeilenende
        inhalt += "".join(zeile + zeilenende for zeile in zeilen)
        with open(pfad, "wb") as f:
            f.write(inhalt.encode(kodierung))
        self.addCleanup(os.remove, pfad)
        return pfad

    def test_importiere_teilnehmer_aus_oma_uebernimmt_abgestimmte_felder(self):
        pfad = self._oma_datei([
            self._oma_zeile(),
            self._oma_zeile(UeID="100002", Hund_Rufname="Bruno", Hund_Zwingername="",
                            Hund_Rasse="Deutscher Schäferhund", Hund_Geschlecht="1",
                            Hund_Wurftag="20.08.2019", Hund_Chipnummer="276000000000002",
                            Hund_LBNummer="10002", SHS_Disziplinen="LK1 Flächensuche"),
        ])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen), (2, [], []))
        teilnehmer = {t["rufname_hund"]: t for t in list_teilnehmer(self.conn)}
        bella, bruno = teilnehmer["Bella"], teilnehmer["Bruno"]
        self.assertEqual(bella["vorname"], "Max")
        self.assertEqual(bella["nachname"], "Mustermann")
        self.assertEqual(bella["geburtsdatum"], "1980-06-15")
        self.assertEqual(bella["email"], "max@example.org")
        self.assertEqual(bella["verein"], "Hundesportverein Musterstadt e.V.")
        self.assertEqual(bella["verband"], "BLV")
        self.assertEqual(bella["mitgliedsnummer"], "0000 1 234 5678")
        self.assertIsNone(bella["zwingername"])  # "-" gilt als leer
        self.assertEqual(bella["rasse"], "Mix")
        self.assertEqual(bella["geschlecht"], "Hündin")
        self.assertEqual(bella["wurftag"], "2021-04-10")
        self.assertEqual(bella["chip_nr"], "276000000000001")
        self.assertEqual(bella["halter_lu_nr"], "10001")
        self.assertEqual((bella["art"], bella["stufe"], bella["disziplin"]), ("ED", 1, "Trümmerfeld"))
        self.assertEqual(bella["bezahlt"], 0)  # Meldung_Bezahlt wird bewusst ignoriert
        self.assertEqual(bruno["rasse"], "Deutscher Schäferhund")
        self.assertEqual(bruno["geschlecht"], "Rüde")
        self.assertEqual((bruno["art"], bruno["stufe"], bruno["disziplin"]), ("ED", 1, "Flächensuche"))

    def test_importiere_teilnehmer_aus_oma_ordnet_alle_disziplinen_zu(self):
        pfad = self._oma_datei([
            self._oma_zeile(Hund_Rufname="A", SHS_Disziplinen="LK2 Behältnissuche"),
            self._oma_zeile(Hund_Rufname="B", SHS_Disziplinen="LK3 Dreikampf"),
            self._oma_zeile(Hund_Rufname="C", SHS_Disziplinen="LK1 Mantrailing"),
            self._oma_zeile(Hund_Rufname="D", SHS_Disziplinen="LK4 Dreikampf"),
        ])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 2)
        self.assertEqual(len(ergebnis.fehler), 2)
        self.assertIn("Zeile 5", ergebnis.fehler[0])
        self.assertIn("Disziplin", ergebnis.fehler[0])
        self.assertIn("Zeile 6", ergebnis.fehler[1])
        teilnehmer = {t["rufname_hund"]: t for t in list_teilnehmer(self.conn)}
        self.assertEqual((teilnehmer["A"]["art"], teilnehmer["A"]["stufe"], teilnehmer["A"]["disziplin"]),
                         ("ED", 2, "Behältnisstrecke"))
        self.assertEqual((teilnehmer["B"]["art"], teilnehmer["B"]["stufe"], teilnehmer["B"]["disziplin"]),
                         ("DK", 3, None))

    def test_importiere_teilnehmer_aus_oma_lehnt_nicht_angebotene_pruefung_ab(self):
        # UX-Test 02.10.2026, U4: wie der PDF-Import, sobald angebotene Prüfungen hinterlegt sind.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          angebotene_pruefungen=pruefungen_als_text(["DK1", "ED2-Behältnisstrecke"]))
        pfad = self._oma_datei([
            self._oma_zeile(Hund_Rufname="A", SHS_Disziplinen="LK2 Behältnissuche"),
            self._oma_zeile(Hund_Rufname="B", SHS_Disziplinen="LK3 Dreikampf"),
        ])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertIn("DK LK 3 wird in diesem Termin nicht angeboten. Bitte mit dem Teilnehmer klären",
                      ergebnis.fehler[0])
        # UX-Nachtest N5: der Freischalt-Hinweis steht nur noch einmal in den Hinweisen.
        self.assertNotIn("Veranstaltungsdaten", ergebnis.fehler[0])
        self.assertEqual(len(ergebnis.hinweise), 2)
        self.assertIn("Veranstaltungsdaten bearbeiten", ergebnis.hinweise[0])
        # Nachtest 2 (N11): Gegenstände stehen nicht in der Liste - nachtragen.
        self.assertIn("Gegenstände stehen nicht in der Liste", ergebnis.hinweise[1])
        self.assertEqual([t["rufname_hund"] for t in list_teilnehmer(self.conn)], ["A"])

    def test_importiere_teilnehmer_aus_csv_lehnt_nicht_angebotene_pruefung_ab(self):
        # UX-Test 02.10.2026, U4: CSV wie PDF - nicht angebotene Prüfungen werden abgelehnt.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          angebotene_pruefungen=pruefungen_als_text(["ED1-Trümmerfeld"]))
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin\n"
                "Holst,Katrin,Freda,ED,1,Trümmerfeld\n"
                "Meier,Jan,Rex,ED,3,Flächensuche\n"
            )
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.fehler), 1)
        # UX-Nachtest N5: Name in der Meldung, Freischalt-Hinweis nur einmal.
        self.assertIn("Zeile 3 (Jan Meier): Fläche LK 3 wird in diesem Termin nicht angeboten", ergebnis.fehler[0])
        self.assertNotIn("Formular eines anderen Termins", ergebnis.fehler[0])
        self.assertEqual(len(ergebnis.hinweise), 2)
        self.assertIn("Veranstaltungsdaten bearbeiten", ergebnis.hinweise[0])
        # Nachtest 2 (N11): Gegenstände stehen nicht in der Liste - nachtragen.
        self.assertIn("Gegenstände stehen nicht in der Liste", ergebnis.hinweise[1])

    def test_csv_import_ueberspringt_bereits_gemeldete(self):
        """UX-Nachtest 03.10.2026, N1: dieselbe Datei zweimal -> keine Doppelten."""
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin\n"
                "Holst,Katrin,Freda,ED,1,Trümmerfeld\n"
                "Meier,Jan,Rex,DK,2,\n"
                "Meier,Jan,Rex,DK,2,\n"
            )
        try:
            erstes = importiere_teilnehmer_aus_csv(self.conn, pfad)
            zweites = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual((erstes.importiert, len(erstes.uebersprungen)), (2, 1))  # Doppel in der Datei
        self.assertEqual((zweites.importiert, len(zweites.uebersprungen)), (0, 3))
        self.assertIn("Zeile 2 (Katrin Holst) mit Freda ist bereits gemeldet", zweites.uebersprungen[0])
        self.assertEqual(len(list_teilnehmer(self.conn)), 2)
        self.assertEqual(zweites.hinweise, [])

    def test_import_nimmt_zweiten_hund_gleichen_namens_mit_anderem_chip(self):
        """Funktionstest 12/2026, F2: CSV und OMA überspringen nur denselben Hund (Chip-Regel). Ein zweiter Hund
        gleichen Namens mit anderem Chip wird angenommen; gleicher Chip oder ein fehlender bzw. Platzhalter-Chip
        auf einer Seite bleibt „bereits gemeldet“."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Klein", vorname="Klara", rufname_hund="Luna", art="ED",
                                                  stufe=1, disziplin="Trümmerfeld", chip_nr="276098100000010"))
        ergebnis = self._csv_import(
            "nachname;vorname;rufname_hund;art;stufe;disziplin;chip_nr\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;276098100000011\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;276-098-100-000-010\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;000000000000000\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;276098100000011\n"
            "Klein;Klara;Luna;ED;1;Trümmerfeld;276098100000012\n"
        )
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(ergebnis.importiert, 2)
        self.assertEqual([u.split(" mit ")[0] for u in ergebnis.uebersprungen],
                         ["Zeile 3 (Klara Klein)", "Zeile 4 (Klara Klein)", "Zeile 5 (Klara Klein)",
                          "Zeile 6 (Klara Klein)"])
        self.assertEqual(sorted(t["chip_nr"] for t in list_teilnehmer(self.conn)),
                         ["276098100000010", "276098100000011", "276098100000012"])
        # OMA: dieselbe Regel.
        pfad = self._oma_datei([
            self._oma_zeile(Hund_Chipnummer="276000000000001"),
            self._oma_zeile(Hund_Chipnummer="276000000000002"),
            self._oma_zeile(Hund_Chipnummer="276 000 000 000 001"),
        ])
        oma = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual((oma.importiert, len(oma.uebersprungen), oma.fehler), (2, 1, []))
        self.assertEqual(len(list_teilnehmer(self.conn)), 5)

    def test_csv_nimmt_woerter_des_anmeldeformulars(self):
        """Funktionstest 12/2026 (Meldestelle, V5): „Trümmer“, „Fläche“, „Behältnisse“ und Varianten werden wie die
        Disziplinnamen angenommen."""
        from db_import import _csv_zeile_zu_teilnehmer

        basis = {"nachname": "A", "vorname": "B", "rufname_hund": "H", "art": "ED", "stufe": "1"}
        for wort, disziplin in (("Trümmer", "Trümmerfeld"), ("trümmerfeld", "Trümmerfeld"),
                                ("Trümmersuche", "Trümmerfeld"), ("Truemmer", "Trümmerfeld"),
                                ("Fläche", "Flächensuche"), ("FLÄCHE", "Flächensuche"), ("Flaeche", "Flächensuche"),
                                ("Flächen-Suche", "Flächensuche"), ("Behältnisse", "Behältnisstrecke"),
                                ("Behältnis", "Behältnisstrecke"), ("Behaeltnisse", "Behältnisstrecke"),
                                ("Behältnissuche", "Behältnisstrecke"), ("Behältnisstrecke", "Behältnisstrecke")):
            with self.subTest(wort=wort):
                self.assertEqual(_csv_zeile_zu_teilnehmer({**basis, "disziplin": wort}).disziplin, disziplin)
        # Beim Dreikampf bleibt die Disziplin leer, auch mit einem Wort darin.
        self.assertIsNone(_csv_zeile_zu_teilnehmer({**basis, "art": "DK", "disziplin": "Fläche"}).disziplin)
        with self.assertRaises(ValueError):
            _csv_zeile_zu_teilnehmer({**basis, "disziplin": "Mantrailing"})

    def test_csv_nimmt_woerter_fuer_art_und_leistungsklasse(self):
        """Marco 16.12.2026: Auch „Dreikampf“, „Einzeldisziplin“, „ed“ und „LK 2“ werden angenommen."""
        from db_import import _csv_zeile_zu_teilnehmer

        basis = {"nachname": "A", "vorname": "B", "rufname_hund": "H", "disziplin": "Fläche"}
        for art_text, stufe_text, art, stufe in (("Dreikampf", "LK 2", "DK", 2), ("dk", "lk3", "DK", 3),
                                                 ("Einzeldisziplin", "Leistungsklasse 1", "ED", 1),
                                                 ("ed", "LK. 2", "ED", 2), ("ED", "3", "ED", 3)):
            with self.subTest(art=art_text, stufe=stufe_text):
                t = _csv_zeile_zu_teilnehmer({**basis, "art": art_text, "stufe": stufe_text})
                self.assertEqual((t.art, t.stufe), (art, stufe))
        for art_text, stufe_text in (("Zweikampf", "1"), ("ED", "LK 4"), ("ED", "12"), ("ED", "")):
            with self.subTest(art=art_text, stufe=stufe_text), self.assertRaises(ValueError):
                _csv_zeile_zu_teilnehmer({**basis, "art": art_text, "stufe": stufe_text})

    def test_importiere_teilnehmer_aus_csv_ohne_angebote_prueft_nicht_und_weist_darauf_hin(self):
        # UX-Test 02.10.2026, U4 (Marco): ohne hinterlegte Angebote wird wie bisher alles
        # übernommen, aber mit Hinweis.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write("nachname,vorname,rufname_hund,art,stufe,disziplin\nMeier,Jan,Rex,ED,3,Flächensuche\n")
        try:
            ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        finally:
            os.remove(pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.hinweise), 2)
        self.assertIn("keine angebotenen Prüfungen hinterlegt", ergebnis.hinweise[0])
        self.assertIn("über „Bearbeiten…“ nachtragen", ergebnis.hinweise[1])

    def test_importiere_teilnehmer_aus_oma_ungueltiges_geschlecht_ueberspringt_zeile(self):
        pfad = self._oma_datei([
            self._oma_zeile(Hund_Rufname="A", Hund_Geschlecht="2"),
            self._oma_zeile(Hund_Rufname="B", Hund_Geschlecht=""),
        ])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertIn("Zeile 3", ergebnis.fehler[0])
        self.assertIn("Geschlecht", ergebnis.fehler[0])
        self.assertIsNone(list_teilnehmer(self.conn)[0]["geschlecht"])

    def test_importiere_teilnehmer_aus_oma_verband_nur_ersatzweise_aus_leistungsheft(self):
        pfad = self._oma_datei([
            self._oma_zeile(Hund_Rufname="A", Starter_Verband="DVG", Hund_LBVerband="BLV"),
            self._oma_zeile(Hund_Rufname="B", Starter_Verband="-", Hund_LBVerband="BLV"),
        ])
        importiere_teilnehmer_aus_oma(self.conn, pfad)
        teilnehmer = {t["rufname_hund"]: t for t in list_teilnehmer(self.conn)}
        self.assertEqual(teilnehmer["A"]["verband"], "DVG")
        self.assertEqual(teilnehmer["B"]["verband"], "BLV")

    def test_importiere_teilnehmer_aus_oma_ueberspringt_bereits_vorhandene_meldungen(self):
        pfad = self._oma_datei([self._oma_zeile(), self._oma_zeile(Starter_Vorname=" max ")])
        erster = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(erster.importiert, 1)  # zweite Zeile ist Dublette innerhalb der Datei
        self.assertEqual(len(erster.uebersprungen), 1)
        self.assertIn("Zeile 4", erster.uebersprungen[0])
        # Nachmeldung: gleicher Hund in anderer Disziplin ist eine neue Meldung.
        pfad2 = self._oma_datei([self._oma_zeile(), self._oma_zeile(SHS_Disziplinen="LK2 Trümmersuche")])
        zweiter = importiere_teilnehmer_aus_oma(self.conn, pfad2)
        self.assertEqual(zweiter.importiert, 1)
        self.assertEqual(len(zweiter.uebersprungen), 1)
        self.assertEqual(len(list_teilnehmer(self.conn)), 2)

    def test_importiere_teilnehmer_aus_oma_liest_auch_utf8(self):
        pfad = self._oma_datei([self._oma_zeile(Hund_Rasse="Deutscher Schäferhund")], kodierung="utf-8-sig")
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(list_teilnehmer(self.conn)[0]["rasse"], "Deutscher Schäferhund")

    def test_importiere_teilnehmer_aus_oma_lehnt_andere_datei_ab(self):
        pfad = self._oma_datei(["Holst,Katrin,Freda"], kopf=["nachname,vorname,rufname_hund"])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (0, []))
        self.assertIn("kein OMA-Export", ergebnis.abbruch)
        self.assertIn("„CSV-Datei einlesen…“", ergebnis.abbruch)
        self.assertEqual(list_teilnehmer(self.conn), [])

    def test_oma_und_csv_import_nennen_bei_falscher_datei_den_grund(self):
        """Funktionstest 24.12.2026: „Import nicht möglich“ statt „Import abgeschlossen: … 1 Zeile(n) übersprungen“."""
        for name, inhalt in (("a.pdf", b"%PDF-1.7\n1 0 obj\n"), ("a.txt", "Grüße vom Verein".encode()),
                             ("a.png", b"\x89PNG\r\n\x1a\n\x00\x00"), ("leer.csv", b""), ("zeilen.csv", b" \r\n\r\n"),
                             ("bom.csv", b"\xef\xbb\xbf")):
            with self.subTest(name), tempfile.TemporaryDirectory() as ordner:
                pfad = os.path.join(ordner, name)
                with open(pfad, "wb") as datei:
                    datei.write(inhalt)
                for importieren in (importiere_teilnehmer_aus_oma, importiere_teilnehmer_aus_csv):
                    ergebnis = importieren(self.conn, pfad)
                    self.assertEqual((ergebnis.importiert, ergebnis.fehler), (0, []))
                    self.assertTrue(ergebnis.abbruch.endswith("Es wurde nichts importiert."), ergebnis.abbruch)
                    self.assertEqual(ergebnis.abbruch.startswith("Die Datei ist leer."), name.endswith(".csv"))
        self.assertEqual(list_teilnehmer(self.conn), [])

    def test_formular_import_erkennt_listen(self):
        """Funktionstest 24.12.2026: Eine Excel-, CSV- oder OMA-Datei ist keine beschädigte PDF."""
        from db_import import importiere_anmeldeformular_pdf, rat_bei_ablehnung
        kopf = "nachname;vorname;rufname_hund;art;stufe\n"
        with tempfile.TemporaryDirectory() as ordner:
            excel = os.path.join(ordner, "liste.pdf")
            with zipfile.ZipFile(excel, "w") as archiv:
                archiv.writestr("xl/workbook.xml", "x")
            faelle = [(excel, "das ist eine Excel-Datei, keine PDF-Datei", "Als CSV speichern")]
            for name, inhalt, grund, rat in (
                    ("a.csv", kopf.encode(), "das ist eine CSV-Datei, keine PDF-Datei", "„CSV-Datei einlesen…“"),
                    ("utf16.pdf", kopf.encode("utf-16"), "das ist eine CSV-Datei, keine PDF-Datei", "„CSV-Datei einlesen…“"),
                    ("oma.pdf", b"[Sport]\nStarter_Nachname\tStarter_Vorname\n", "das ist ein OMA-Export, keine PDF-Datei",
                     "„OMA-Export importieren…“"),
                    ("kaputt.pdf", b"%PDF-1.7 a;b", "Datei ist keine lesbare PDF-Datei", "erneut schicken")):
                pfad = os.path.join(ordner, name)
                with open(pfad, "wb") as datei:
                    datei.write(inhalt)
                faelle.append((pfad, grund, rat))
            for pfad, grund, rat in faelle:
                with self.subTest(os.path.basename(pfad)):
                    (fehler,) = importiere_anmeldeformular_pdf(self.conn, [pfad]).fehler
                    self.assertIn(f"{os.path.basename(pfad)}: {grund}", fehler)
                    self.assertIn(rat, rat_bei_ablehnung(fehler))

    def test_aendern_eines_geloeschten_teilnehmers_wird_gemeldet(self):
        """Funktionstest 24.12.2026: Das UPDATE traf keine Zeile, und die Eingabe ging still verloren."""
        from db import NeuerTeilnehmer, TeilnehmerGeloescht, tausche_startnummern, update_teilnehmer
        bleibt, weg = (add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=name, vorname="Y", rufname_hund="H", art="DK", stufe=1, startnummer=nummer))
            for name, nummer in (("Bleibt", 1), ("Weg", 2)))
        delete_teilnehmer(self.conn, weg)
        neu = NeuerTeilnehmer(nachname="Neu", vorname="N", rufname_hund="H", art="DK", stufe=1)
        for name, aendern in (
                ("Stammdaten", lambda: update_teilnehmer(self.conn, weg, neu)),
                ("bezahlt", lambda: setze_bezahlt(self.conn, weg, True)),
                ("Teilnahme", lambda: setze_keine_teilnahme(self.conn, weg, True)),
                ("Tausch", lambda: tausche_startnummern(self.conn, bleibt, weg))):
            with self.subTest(name), self.assertRaises(TeilnehmerGeloescht):
                aendern()
        self.assertEqual([(t["id"], t["startnummer"]) for t in list_teilnehmer(self.conn)], [(bleibt, 1)])

    # Randfälle aus der Verifikation vom 25.09.2026 (auf Marcos Wunsch behoben):

    def test_importiere_teilnehmer_aus_oma_riesiges_feld_bricht_nicht_ab(self):
        # Vorher: csv.Error "field larger than field limit" als unbehandelte Exception.
        pfad = self._oma_datei([self._oma_zeile(Meldung_Kommentar="x" * 200_000)])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (1, []))

    def test_importiere_teilnehmer_aus_oma_nur_cr_und_leerzeile_nach_metazeile(self):
        # Vorher: irreführende Meldung "kein OMA-Export".
        for zeilenende, nach_metazeile in (("\r", ""), ("\n", ""), ("\r\n", "\r\n"), ("\r", "\r\r")):
            with self.subTest(zeilenende=repr(zeilenende), nach_metazeile=repr(nach_metazeile)):
                for t in list_teilnehmer(self.conn):
                    delete_teilnehmer(self.conn, t["id"])
                pfad = self._oma_datei([self._oma_zeile()], zeilenende=zeilenende, nach_metazeile=nach_metazeile)
                ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
                self.assertEqual((ergebnis.importiert, ergebnis.fehler), (1, []))

    def test_importiere_teilnehmer_aus_oma_meldet_abgeschnittene_zeile_verstaendlich(self):
        # Vorher: "unbekannte Disziplin ''" statt eines Hinweises auf die zu kurze Zeile.
        vollstaendig = self._oma_zeile(Hund_Rufname="A")
        abgeschnitten = "\t".join(self._oma_zeile(Hund_Rufname="B").split("\t")[:20])
        pfad = self._oma_datei([abgeschnitten, vollstaendig])
        ergebnis = importiere_teilnehmer_aus_oma(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertIn("Zeile 3", ergebnis.fehler[0])
        self.assertIn("unvollständig", ergebnis.fehler[0])
        self.assertNotIn("Disziplin", ergebnis.fehler[0])

    def test_import_lehnt_zu_grosse_dateien_vor_dem_lesen_ab(self):
        """Sicherheitskorrektur I-9: Listen über 2 MB und Anmeldeformulare über 5 MB werden mit einer
        Meldung abgelehnt, ohne sie zu lesen; kleinere Dateien laufen wie bisher."""
        from db_import import (
            MAX_FORMULAR_BYTES,
            MAX_LISTE_BYTES,
            importiere_anmeldeformular_pdf,
            importiere_teilnehmer_aus_oma,
        )
        ordner = tempfile.mkdtemp()
        self.addCleanup(lambda: [os.remove(os.path.join(ordner, n)) for n in os.listdir(ordner)] and os.rmdir(ordner))
        csv_pfad, oma_pfad, pdf_pfad = (os.path.join(ordner, n) for n in ("liste.csv", "liste.txt", "formular.pdf"))
        for pfad, groesse in ((csv_pfad, MAX_LISTE_BYTES + 1), (oma_pfad, MAX_LISTE_BYTES + 1),
                              (pdf_pfad, MAX_FORMULAR_BYTES + 1)):
            with open(pfad, "wb") as datei:
                datei.write(b"x" * groesse)
        csv_ergebnis = importiere_teilnehmer_aus_csv(self.conn, csv_pfad)
        self.assertEqual(csv_ergebnis.importiert, 0)
        self.assertIn("zu groß", csv_ergebnis.abbruch)
        oma_ergebnis = importiere_teilnehmer_aus_oma(self.conn, oma_pfad)
        self.assertEqual(oma_ergebnis.importiert, 0)
        self.assertIn("zu groß", oma_ergebnis.abbruch)
        pdf_ergebnis = importiere_anmeldeformular_pdf(self.conn, [pdf_pfad])
        self.assertEqual(pdf_ergebnis.importiert, 0)
        self.assertIn("formular.pdf: Die Datei ist zu groß", pdf_ergebnis.fehler[0])
        self.assertTrue(pdf_ergebnis.fehler[0].endswith("das ist kein Anmeldeformular dieses Programms."))
        self.assertEqual(list_teilnehmer(self.conn), [])

    def test_importiere_teilnehmer_aus_csv_riesiges_feld_bricht_sauber_ab(self):
        # Gleicher Randfall im bestehenden Formular-CSV-Import: sauberer Abbruch statt
        # unbehandelter csv.Error.
        fd, pfad = tempfile.mkstemp(suffix=".csv")
        os.close(fd)
        self.addCleanup(os.remove, pfad)
        with open(pfad, "w", newline="", encoding="utf-8") as f:
            f.write(
                "nachname,vorname,rufname_hund,art,stufe,disziplin\n"
                "Gut,Erster,Hund1,DK,1,\n"
                f"Gross,Zweiter,{'x' * 200_000},DK,1,\n"
            )
        ergebnis = importiere_teilnehmer_aus_csv(self.conn, pfad)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertIn("abgebrochen", ergebnis.fehler[0])

    def test_teilnehmer_loeschen_entfernt_auch_ergebnis(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="Y", rufname_hund="Z", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        delete_teilnehmer(self.conn, tid)
        self.assertIsNone(get_teilnehmer(self.conn, tid))
        # Spaltenname statt Positionsindex (row[0]): siehe vergebene_startnummern() in
        # db.py - dieselbe sqlite3.Row-vs-RealDictCursor-Falle, hier im Test gefunden statt
        # in db.py selbst (fiel erst beim echten CI-Lauf gegen PostgreSQL auf, siehe
        # Fortschritt.md).
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) AS anzahl FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)
            ).fetchone()["anzahl"],
            0,
        )

    def test_startnummer_muss_eindeutig_sein(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=5))
        with self.assertRaises(self.IntegrityErrorTyp):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=5))

    def test_mehrere_teilnehmer_ohne_startnummer_erlaubt(self):
        # NULL ist in SQLite bei UNIQUE mehrfach erlaubt (kein Konflikt zwischen NULLs)
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld"))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld"))
        self.assertEqual(len(list_teilnehmer(self.conn)), 2)

    def test_vergebene_startnummern_ohne_eigene_beim_bearbeiten(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=7))
        self.assertEqual(vergebene_startnummern(self.conn), {7})
        self.assertEqual(vergebene_startnummern(self.conn, ausser_teilnehmer_id=tid), set())

    def test_tausche_startnummern_vertauscht_beide_nummern(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        tausche_startnummern(self.conn, a, b)
        self.assertEqual(get_teilnehmer(self.conn, a)["startnummer"], 2)
        self.assertEqual(get_teilnehmer(self.conn, b)["startnummer"], 1)

    def test_tausche_startnummern_rollt_bei_fehler_zurueck(self):
        """Desktop-Prüfung 14.10.2026, Teil 1 Nr. 7: scheitert der Tausch mitten drin (z. B.
        Ein-/Ausgabefehler), darf ein späterer Commit keinen halben Tausch speichern."""
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        echte = self.conn

        class _ZweitesUpdateScheitert:
            def __init__(self):
                self.updates = 0

            def execute(self, sql, *args):
                if sql.lstrip().upper().startswith("UPDATE"):
                    self.updates += 1
                    if self.updates == 2:
                        raise sqlite3.OperationalError("disk I/O error")
                return echte.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(echte, name)

        with self.assertRaises(sqlite3.OperationalError):
            tausche_startnummern(_ZweitesUpdateScheitert(), a, b)
        self.conn.commit()  # die nächste harmlose Aktion
        self.assertEqual(get_teilnehmer(self.conn, a)["startnummer"], 1)
        self.assertEqual(get_teilnehmer(self.conn, b)["startnummer"], 2)

    def test_tausche_startnummern_funktioniert_wenn_einer_noch_keine_hat(self):
        # Regression/Nutzerwunsch (20.09.): das darf NICHT an der UNIQUE-Constraint
        # scheitern, auch wenn einer der beiden (oder beide) noch gar keine Startnummer
        # hat (None) - siehe tausche_startnummern() in db.py.
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=5))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld"))
        tausche_startnummern(self.conn, a, b)
        self.assertIsNone(get_teilnehmer(self.conn, a)["startnummer"])
        self.assertEqual(get_teilnehmer(self.conn, b)["startnummer"], 5)

    def test_teilnehmer_fehlende_pflichtangaben_leer_wenn_vollstaendig(self):
        # ED LK1: genau 1 Gegenstand in der gewählten Disziplin reicht.
        vollstaendig = dict(
            chip_nr="123", art="ED", stufe=1, disziplin="Flächensuche",
            gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Flächensuche",
            gegenstand_2=None, gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(vollstaendig), [])

    def test_teilnehmer_fehlende_pflichtangaben_ed_meldet_chipnr_und_gegenstand(self):
        unvollstaendig = dict(
            chip_nr=None, art="ED", stufe=2, disziplin="Trümmerfeld",
            gegenstand_1=None, gegenstand_1_disziplin=None,
            gegenstand_2=None, gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(
            teilnehmer_fehlende_pflichtangaben(unvollstaendig),
            ["Chip-Nr. fehlt", "Gegenstand fehlt"],
        )

    def test_teilnehmer_fehlende_pflichtangaben_ed_braucht_in_jeder_lk_genau_einen_gegenstand(self):
        # Abstimmung 23.09.: ED hat nur eine Suchdisziplin und daher unabhängig von der
        # Leistungsklasse genau einen Gegenstand (früher fälschlich LK-Zahl = Anzahl,
        # was bei LK2/LK3 nie erfüllbar war).
        for stufe in (1, 2, 3):
            with self.subTest(stufe=stufe):
                ein_gegenstand = dict(
                    chip_nr="1", art="ED", stufe=stufe, disziplin="Trümmerfeld",
                    gegenstand_1="Dose", gegenstand_1_disziplin="Trümmerfeld",
                    gegenstand_2=None, gegenstand_2_disziplin=None,
                    gegenstand_3=None, gegenstand_3_disziplin=None,
                )
                self.assertEqual(teilnehmer_fehlende_pflichtangaben(ein_gegenstand), [])
                self.assertIsNone(teilnehmer_gegenstand_hinweis(ein_gegenstand))

    def test_teilnehmer_gegenstand_hinweis_ed_bei_mehr_als_einem_gegenstand(self):
        # Altdaten: bei ED mehr als ein Gegenstand erfasst - nur Hinweis, kein Fehler.
        zwei = dict(
            chip_nr="1", art="ED", stufe=2, disziplin="Trümmerfeld",
            gegenstand_1="Dose", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="Schlüssel", gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(zwei), [])
        self.assertEqual(teilnehmer_gegenstand_hinweis(zwei), "Bei ED ist nur ein Gegenstand vorgesehen")

    def test_teilnehmer_gegenstand_hinweis_ed_gegenstand_einer_anderen_disziplin_zugeordnet(self):
        andere = dict(
            chip_nr="1", art="ED", stufe=1, disziplin="Trümmerfeld",
            gegenstand_1=None, gegenstand_1_disziplin=None,
            gegenstand_2="Dose", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(andere), [])
        self.assertEqual(teilnehmer_gegenstand_hinweis(andere), "Gegenstand der Suchdisziplin nicht zugeordnet")

    def test_teilnehmer_fehlende_pflichtangaben_dk_alles_frei_reicht_mindestanzahl(self):
        # Abstimmung 23.09.: Stehen bei DK alle Gegenstände auf "frei", reicht die
        # Mindestanzahl unterschiedlicher Gegenstände (LK1=1, LK2=2, LK3=3) - ohne jede
        # Meldung, auch ohne Info.
        leer = dict(
            chip_nr="1", art="DK",
            gegenstand_1=None, gegenstand_1_disziplin=None,
            gegenstand_2=None, gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        faelle = {
            1: dict(leer, stufe=1, gegenstand_1="X"),
            2: dict(leer, stufe=2, gegenstand_1="X", gegenstand_3="Y"),
            3: dict(leer, stufe=3, gegenstand_1="X", gegenstand_2="Y", gegenstand_3="Z"),
        }
        for stufe, teilnehmer in faelle.items():
            with self.subTest(stufe=stufe):
                self.assertEqual(teilnehmer_fehlende_pflichtangaben(teilnehmer), [])
                self.assertIsNone(teilnehmer_gegenstand_hinweis(teilnehmer))

        lk2_nur_einer = dict(leer, stufe=2, gegenstand_1="X")
        self.assertEqual(
            teilnehmer_fehlende_pflichtangaben(lk2_nur_einer),
            ["Gegenstände unvollständig (Dreikampf)"],
        )
        # Derselbe Text zweimal zählt als ein Gegenstand.
        lk2_zweimal_derselbe = dict(leer, stufe=2, gegenstand_1="X", gegenstand_2="X")
        self.assertEqual(
            teilnehmer_fehlende_pflichtangaben(lk2_zweimal_derselbe),
            ["Gegenstände unvollständig (Dreikampf)"],
        )

    def test_teilnehmer_fehlende_pflichtangaben_dk_lk3_braucht_drei_verschiedene_gegenstaende(self):
        # LK3-Regel (Klärung 16.09., Fortschritt.md): 3 unterschiedliche Gegenstände, je
        # einer Disziplin zugeordnet.
        nur_zwei_verschiedene = dict(
            chip_nr="1", art="DK", stufe=3,
            gegenstand_1="A", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="A", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3="B", gegenstand_3_disziplin="Behältnisstrecke",
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(nur_zwei_verschiedene), ["Gegenstände unvollständig (Dreikampf)"])

        drei_verschiedene = dict(nur_zwei_verschiedene, gegenstand_2="C")
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(drei_verschiedene), [])

    def test_teilnehmer_fehlende_pflichtangaben_dk_lk1_reicht_ein_gegenstand_fuer_alle_disziplinen(self):
        # LK1-Regel: derselbe Gegenstand-Text darf für alle 3 Disziplinen stehen, solange
        # jede der drei Disziplinen einem der drei Felder zugeordnet ist.
        lk1 = dict(
            chip_nr="1", art="DK", stufe=1,
            gegenstand_1="X", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="X", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3="X", gegenstand_3_disziplin="Behältnisstrecke",
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(lk1), [])

        # Gegenstand_3 steht auf "gesucht in: frei" (disziplin=None): kein Fehler und seit dem 24.12.2026 auch kein
        # Hinweis mehr - der eine Gegenstand gilt im Dreikampf LK 1 ohnehin für alle drei Disziplinen.
        nicht_alle_disziplinen_abgedeckt = dict(lk1, gegenstand_3_disziplin=None)
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(nicht_alle_disziplinen_abgedeckt), [])
        self.assertIsNone(teilnehmer_gegenstand_hinweis(nicht_alle_disziplinen_abgedeckt))

    def test_gegenstand_dk_lk1_gilt_fuer_alle_disziplinen(self):
        # Frage 80/81 (24.12.2026): nur im Dreikampf LK 1 und nur, wenn genau ein Gegenstand erfasst ist.
        def je_disziplin(**felder):
            t = dict(art="DK", stufe=1, disziplin=None) | felder
            return [gegenstand_fuer_disziplin(t, d) for d in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke")]

        self.assertEqual(je_disziplin(gegenstand_1="Ball"), ["Ball"] * 3)
        self.assertEqual(je_disziplin(gegenstand_3="Ball", gegenstand_3_disziplin="Flächensuche"), ["Ball"] * 3)
        self.assertEqual(je_disziplin(gegenstand_1="Ball", gegenstand_2=" ball"), ["Ball"] * 3)
        self.assertEqual(je_disziplin(), [None] * 3)
        self.assertEqual(je_disziplin(gegenstand_1="  "), [None] * 3)
        self.assertEqual(je_disziplin(gegenstand_1="Ball", gegenstand_1_disziplin="Trümmerfeld", gegenstand_2="Seil"),
                         ["Ball", None, None])
        for andere in (dict(stufe=2), dict(stufe=3), dict(art="ED", disziplin="Trümmerfeld")):
            self.assertEqual(je_disziplin(gegenstand_1="Ball", **andere), [None] * 3)

    def test_teilnehmer_gegenstand_hinweis_dk_mischfall_nur_info(self):
        # Abstimmung 23.09.: Sobald eine Disziplin ausgewählt ist, müssen alle 3 belegt
        # sein - ist die Mindestanzahl an Gegenständen erreicht, ist eine unvollständige
        # Zuordnung aber nur ein Hinweis, kein Fehler.
        # Bei LK 1 seit dem 24.12.2026 nur noch, wenn mehrere verschiedene Gegenstände erfasst sind.
        mischfall = dict(
            chip_nr="1", art="DK", stufe=1,
            gegenstand_1="Schlüssel", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="Ball", gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(mischfall), [])
        self.assertEqual(
            teilnehmer_gegenstand_hinweis(mischfall),
            "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet",
        )

        # LK2: zwei verschiedene Gegenstände erfasst, allen 3 Disziplinen aber nur einer
        # davon zugeordnet - Mindestanzahl erfüllt, Zuordnung unvollständig -> Info.
        lk2 = dict(
            chip_nr="1", art="DK", stufe=2,
            gegenstand_1="X", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="X", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3="Y", gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(lk2), [])
        self.assertEqual(
            teilnehmer_gegenstand_hinweis(lk2),
            "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet",
        )

    def test_teilnehmer_gegenstand_hinweis_dk_lk1_mit_zwei_zuordnungen_ist_in_ordnung(self):
        # Abstimmung 23.09.: bei LK1 reicht ein Gegenstand - dass Gegenstand_3 leer ist, ist kein Fehler.
        # Seit dem 24.12.2026 auch kein Hinweis: der eine Gegenstand gilt für alle drei Disziplinen.
        lk1_ohne_dritten_text = dict(
            chip_nr="1", art="DK", stufe=1,
            gegenstand_1="X", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="X", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(lk1_ohne_dritten_text), [])
        self.assertIsNone(teilnehmer_gegenstand_hinweis(lk1_ohne_dritten_text))

    def test_teilnehmer_gegenstand_hinweis_none_bei_echtem_dk_fehler(self):
        # Fehlt die Mindestanzahl an Gegenständen, ist das ein echter Fehler - die Info
        # entfällt dann (Fehler hat Vorrang).
        lk3_nur_zwei = dict(
            chip_nr="1", art="DK", stufe=3,
            gegenstand_1="X", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="Y", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(
            teilnehmer_fehlende_pflichtangaben(lk3_nur_zwei),
            ["Gegenstände unvollständig (Dreikampf)"],
        )
        self.assertIsNone(teilnehmer_gegenstand_hinweis(lk3_nur_zwei))

    def test_teilnehmer_gegenstand_hinweis_ed_bei_text_ohne_zuordnung(self):
        # ED-Variante desselben Falls: Text vorhanden, aber "gesucht in: frei".
        text_ohne_zuordnung = dict(
            chip_nr="1", art="ED", stufe=1, disziplin="Flächensuche",
            gegenstand_1="Schlüsselbund", gegenstand_1_disziplin=None,
            gegenstand_2=None, gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(text_ohne_zuordnung), [])
        self.assertEqual(
            teilnehmer_gegenstand_hinweis(text_ohne_zuordnung),
            "Gegenstand der Suchdisziplin nicht zugeordnet",
        )

    def test_teilnehmer_gegenstand_hinweis_none_wenn_vollstaendig_oder_echter_fehler(self):
        vollstaendig = dict(
            chip_nr="123", art="ED", stufe=1, disziplin="Flächensuche",
            gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Flächensuche",
            gegenstand_2=None, gegenstand_2_disziplin=None,
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertIsNone(teilnehmer_gegenstand_hinweis(vollstaendig))

        text_fehlt = dict(vollstaendig, gegenstand_1=None, gegenstand_1_disziplin=None)
        self.assertIsNone(teilnehmer_gegenstand_hinweis(text_fehlt))

    def test_alle_leistungsklassen_sortiert_und_ohne_duplikate(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="DK", stufe=2, startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="DK", stufe=2, startnummer=2))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="C", vorname="C", rufname_hund="H", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=3))
        self.assertEqual(
            alle_leistungsklassen(self.conn),
            ["DK LK 2", "Fläche LK 1"],
        )
        # Nachtest 2 (N5): Reihenfolge des Anmeldeformulars, nicht alphabetisch
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="D", vorname="D", rufname_hund="H", art="ED", stufe=3,
            disziplin="Behältnisstrecke", startnummer=4))
        self.assertEqual(alle_leistungsklassen(self.conn), ["DK LK 2", "Behältnisse LK 3", "Fläche LK 1"])

    def test_nummern_ausserhalb_nach_tausch(self):
        # QS B22 (W5): die Zählung der Tausch-Warnung (Nachtest 2, N4) ohne Oberfläche.
        from db import nummern_ausserhalb_nach_tausch

        bereiche = {"ED1-Trümmerfeld": (1, 10), "ED1-Flächensuche": (11, 20)}

        def t(nummer, disziplin):
            return {"art": "ED", "stufe": 1, "disziplin": disziplin, "startnummer": nummer}

        self.assertEqual(nummern_ausserhalb_nach_tausch(bereiche, t(1, "Trümmerfeld"), t(11, "Flächensuche")), 2)
        self.assertEqual(nummern_ausserhalb_nach_tausch(bereiche, t(11, "Trümmerfeld"), t(1, "Flächensuche")), 0)
        self.assertEqual(nummern_ausserhalb_nach_tausch(bereiche, t(1, "Trümmerfeld"), t(None, "Flächensuche")), 1)
        self.assertEqual(nummern_ausserhalb_nach_tausch({}, t(1, "Trümmerfeld"), t(11, "Flächensuche")), 0)

    def test_pruefungsbezeichnung_wie_im_anmeldeformular(self):
        # Nachtest 2 (N5, Marco 04.11.2026): eine Schreibweise überall.
        from db import (
            ALLE_PRUEFUNGEN, leistungsklasse_label, pruefung_bezeichnung, pruefung_sortierschluessel,
            zeitplan_bezeichnung,
        )

        self.assertEqual(pruefung_bezeichnung("DK", 1, None), "DK LK 1")
        self.assertEqual(pruefung_bezeichnung("ED", 2, "Trümmerfeld"), "Trümmer LK 2")
        self.assertEqual(pruefung_bezeichnung("ED", "3", "Behältnisstrecke"), "Behältnisse LK 3")
        self.assertEqual(leistungsklasse_label({"art": "ED", "stufe": 1, "disziplin": "Flächensuche"}), "Fläche LK 1")
        self.assertEqual(leistungsklasse_label({"art": "DK", "stufe": 2, "disziplin": None}), "DK LK 2")
        self.assertEqual(pruefung_bezeichnung("ED", 4, "Trümmerfeld"), "ED LK 4 Trümmerfeld")  # unbekannt
        self.assertEqual([p.bezeichnung for p in ALLE_PRUEFUNGEN][:4], ["DK LK 1", "DK LK 2", "DK LK 3", "Trümmer LK 1"])
        self.assertEqual(zeitplan_bezeichnung("ED", 1, "Flächensuche"), "Fläche LK 1")
        self.assertEqual(zeitplan_bezeichnung("DK", 1, "Trümmerfeld"), "DK LK 1 – Trümmerfeld")
        self.assertEqual(
            sorted(["Fläche LK 1", "Unbekannt", "Trümmer LK 2", "DK LK 3", "Behältnisse LK 1"],
                   key=pruefung_sortierschluessel),
            ["DK LK 3", "Trümmer LK 2", "Behältnisse LK 1", "Fläche LK 1", "Unbekannt"],
        )
        # QS B22 (W1, W2): eine Stelle zum Sortieren, Suche nach der Bezeichnung
        from db import pruefung_nach_bezeichnung, sortiere_pruefungen

        self.assertEqual(sortiere_pruefungen({"Fläche LK 1", "DK LK 2"}), ["DK LK 2", "Fläche LK 1"])
        self.assertEqual(pruefung_nach_bezeichnung("Trümmer LK 2").kuerzel, "ED2-Trümmerfeld")
        self.assertIsNone(pruefung_nach_bezeichnung("ED LK 2 Trümmerfeld"))

    def test_teilnehmer_liste_sortiert_nach_startnummer(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Spät", vorname="X", rufname_hund="H1", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=9))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Früh", vorname="Y", rufname_hund="H2", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        namen = [t["nachname"] for t in list_teilnehmer(self.conn)]
        self.assertEqual(namen, ["Früh", "Spät"])


def _ohne_kennung(konto):
    """pruefe_login()/benutzer_stand() liefern seit C-1 (03.10.2026) zusätzlich die
    Konto-Kennung für die Session - für Vergleiche der übrigen Felder ausblenden."""
    return None if konto is None else {k: v for k, v in konto.items() if k != "kennung"}


def test_konto_kennung_aendert_sich_bei_neuanlage_und_passwort():
    """C-1: gleiche Kennung für dasselbe Konto, neue bei Neuanlage unter gleichem Namen."""
    import db as _db

    zeile = {"benutzername": "Helfer", "erstellt_am": "2026-10-03T10:00:00", "passwort_hash": "pbkdf2:a$x$1"}
    gleich = dict(zeile, benutzername="helfer")
    anderer_hash = dict(zeile, passwort_hash="pbkdf2:a$y$2")
    assert _db._konto_kennung(zeile) == _db._konto_kennung(gleich)
    assert _db._konto_kennung(zeile) != _db._konto_kennung(anderer_hash)


class TestFremdeTriggerUndViews(unittest.TestCase):
    def test_trigger_und_views_werden_beim_oeffnen_entfernt(self):
        """Sicherheitsprüfung 03.10.2026, H-1 (Codex-Nachweis): ein fremder Trigger setzte
        eingetragene Ergebnisse still auf 0 - init_db entfernt Trigger/Views vorab."""
        import db as _db

        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "fremd.sqlite")
            conn = init_db(pfad)
            tid = add_teilnehmer(conn, NeuerTeilnehmer(
                nachname="A", vorname="B", rufname_hund="H", art="ED", stufe=1,
                disziplin="Flächensuche", startnummer=1))
            conn.execute(
                "CREATE TRIGGER manipulation AFTER UPDATE OF suche_flaechensuche ON ergebnisse "
                "BEGIN UPDATE ergebnisse SET suche_flaechensuche = 0 WHERE teilnehmer_id = NEW.teilnehmer_id; END"
            )
            conn.execute("CREATE VIEW sicht AS SELECT * FROM teilnehmer")
            conn.execute('CREATE TRIGGER "bös""er name" AFTER INSERT ON teilnehmer BEGIN SELECT 1; END')
            conn.commit()
            conn.close()

            conn = init_db(pfad)
            try:
                self.assertEqual(
                    _db.entfernte_fremdobjekte(),
                    ['trigger bös"er name', "trigger manipulation", "view sicht"],
                )
                self.assertEqual(
                    conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type IN ('trigger','view')").fetchone()[0], 0
                )
                eintragen_ergebnis(conn, tid, "Flächensuche", 50, 30)
                self.assertEqual(get_ergebnis(conn, tid)["suche_flaechensuche"], 50)
            finally:
                conn.close()
            conn = init_db(pfad)  # sauber: nichts mehr zu entfernen
            conn.close()
            self.assertEqual(_db.entfernte_fremdobjekte(), [])


class TestCsvMeldungen(unittest.TestCase):
    def test_abgelehnte_zeilen_in_alltagssprache(self):
        """Vor-Build-Klärung 03.10.2026: keine "None"/Python-Listen in den Meldungen."""
        from db_import import _csv_zeile_zu_teilnehmer

        basis = {"nachname": "A", "vorname": "B", "rufname_hund": "H", "art": "ED", "stufe": "1"}
        with self.assertRaises(ValueError) as k:
            _csv_zeile_zu_teilnehmer(basis)
        self.assertEqual(
            str(k.exception),
            "Disziplin fehlt (bei Einzeldisziplin ED nötig) – bitte Trümmerfeld, Flächensuche "
            "oder Behältnisstrecke eintragen",
        )
        with self.assertRaises(ValueError) as k:
            _csv_zeile_zu_teilnehmer({**basis, "disziplin": "Mantrailing"})
        self.assertIn("Disziplin „Mantrailing“ ist ungültig", str(k.exception))
        with self.assertRaises(ValueError) as k:
            _csv_zeile_zu_teilnehmer({**basis, "art": "", "disziplin": "Trümmerfeld"})
        self.assertIn("Art fehlt – bitte ED (Einzeldisziplin) oder DK (Dreikampf)", str(k.exception))
        with self.assertRaises(ValueError) as k:
            _csv_zeile_zu_teilnehmer({**basis, "stufe": "4", "disziplin": "Trümmerfeld"})
        self.assertIn("Leistungsklasse „4“ ist ungültig – bitte 1, 2 oder 3", str(k.exception))
        # Desktop-Prüfung 14.10.2026, Teil 5 Nr. 10: alle Meldungen prüfen, nicht nur die letzte.
        meldungen = []
        for zeile in (basis, {**basis, "disziplin": "Mantrailing"}, {**basis, "art": "", "disziplin": "Trümmerfeld"},
                      {**basis, "stufe": "4", "disziplin": "Trümmerfeld"}):
            with self.assertRaises(ValueError) as k:
                _csv_zeile_zu_teilnehmer(zeile)
            meldungen.append(str(k.exception))
        for text in meldungen:
            self.assertNotIn("None", text)
            self.assertNotIn("[", text)


class TestPunktgrenzen(unittest.TestCase):
    def test_schema_passt_zu_gemeinsamen_punktgrenzen(self):
        """UX-Test U5a: Desktop und Web nutzen shs_core.SUCHE_MAX/ANZEIGE_MAX - die
        CHECK-Constraints der Datenbank müssen dieselben Grenzen haben."""
        import db

        for disziplin in ("truemmerfeld", "flaechensuche", "behaeltnis"):
            self.assertIn(f"suche_{disziplin} BETWEEN 0 AND {db.SUCHE_MAX}", " ".join(db.SCHEMA.split()))
            self.assertIn(f"anzeige_{disziplin} BETWEEN 0 AND {db.ANZEIGE_MAX}", " ".join(db.SCHEMA.split()))


class TestHundeAlter(unittest.TestCase):
    """R10 (PO 01.07.2022, II.1.1, Marco 28.11.2026): Mindestalter 15 Monate am Prüfungstag."""

    def test_volle_monate(self):
        from db import MINDESTALTER_HUND_MONATE, hund_alter_in_monaten

        self.assertEqual(MINDESTALTER_HUND_MONATE, 15)
        self.assertEqual(hund_alter_in_monaten("2025-01-15", "2026-04-14"), 14)
        self.assertEqual(hund_alter_in_monaten("2025-01-15", "2026-04-15"), 15)
        self.assertEqual(hund_alter_in_monaten("2025-01-31", "2025-02-28"), 0)  # Monatsende: noch kein voller Monat
        self.assertEqual(hund_alter_in_monaten("15.01.2025", "2026-04-15"), 15)  # beide Schreibweisen
        self.assertEqual(hund_alter_in_monaten("2027-01-01", "2026-12-31"), -1)  # Wurftag nach dem Prüfungstag

    def test_fehlende_oder_unlesbare_daten(self):
        from db import hund_alter_in_monaten

        for wurftag, stichtag in ((None, "2026-01-01"), ("2025-01-01", None), ("", "2026-01-01"),
                                  ("31.02.2025", "2026-01-01"), ("2025-01-01", "kein Datum")):
            with self.subTest(wurftag=wurftag, stichtag=stichtag):
                self.assertIsNone(hund_alter_in_monaten(wurftag, stichtag))


class TestHundeJeHundefuehrer(unittest.TestCase):
    """R14 (PO 01.07.2022, II.1, Marco 28.11.2026): höchstens 2 Hunde je Hundeführer, nur ein Hinweis."""

    @staticmethod
    def _t(nachname, vorname, hund, art="ED"):
        return {"nachname": nachname, "vorname": vorname, "rufname_hund": hund, "art": art}

    def test_ab_dem_dritten_hund(self):
        from db import MAX_HUNDE_JE_HUNDEFUEHRER, hundefuehrer_mit_zu_vielen_hunden

        self.assertEqual(MAX_HUNDE_JE_HUNDEFUEHRER, 2)
        zwei = [self._t("Meier", "Ina", "A"), self._t("Meier", "Ina", "B")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(zwei), [])
        drei = zwei + [self._t("Meier", "Ina", "C")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(drei), [("Ina Meier", 3)])

    def test_derselbe_hund_in_mehreren_pruefungen_zaehlt_einmal(self):
        from db import hundefuehrer_mit_zu_vielen_hunden

        teilnehmer = [self._t("Meier", "Ina", "A", "ED"), self._t("Meier", "Ina", "A", "DK"),
                      self._t("Meier", "Ina", "b"), self._t("Meier", "Ina", "B ")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(teilnehmer), [])  # nur A und B

    def test_hund_in_mehreren_pruefungen_ohne_rufnamen_nennt_erste_meldung(self):
        """Mutationstest 16.12.2026: Gleicher Chip unter zwei Hundeführern, keine Meldung mit Rufname - der Eintrag
        nennt den Hundeführer der ersten Meldung (Ersatz in db_stamm.hunde_in_mehreren_pruefungen)."""
        from db import hunde_in_mehreren_pruefungen

        chip = "276098100000077"
        teilnehmer = [dict(self._t("Meier", "Ina", ""), chip_nr=chip), dict(self._t("Huber", "Eva", ""), chip_nr=chip)]
        self.assertEqual(hunde_in_mehreren_pruefungen(teilnehmer), [("", "Ina Meier", 2)])
        self.assertEqual(hunde_in_mehreren_pruefungen(teilnehmer[::-1]), [("", "Eva Huber", 2)])

    def test_hund_in_mehreren_pruefungen_wird_gemeldet(self):
        """Marco 28.11.2026: Ein Team startet nur in einer Prüfung; jede ED-Disziplin und der Dreikampf sind je eine."""
        from db import hunde_hinweis, hunde_in_mehreren_pruefungen

        teilnehmer = [self._t("Meier", "Ina", "Rex", "ED"), self._t("meier", "ina", "REX ", "ED"),
                      self._t("Meier", "Ina", "Bea", "DK"), self._t("Meier", "Jan", "Rex", "DK")]
        self.assertEqual(hunde_in_mehreren_pruefungen(teilnehmer), [("Rex", "Ina Meier", 2)])
        self.assertEqual(hunde_in_mehreren_pruefungen([self._t("A", "B", "x")]), [])
        self.assertEqual(
            hunde_hinweis(teilnehmer),
            "Hinweis: Jeder Hund startet nur in einer Prüfung. In mehreren gemeldet: Rex (Ina Meier, 2 Meldungen).")
        beide = teilnehmer + [self._t("Meier", "Ina", "Cid", "DK")]
        self.assertEqual(
            hunde_hinweis(beide),
            "Hinweis: Nach der Prüfungsordnung darf ein Hundeführer höchstens 2 Hunde je Prüfung führen. Mehr gemeldet: "
            "Ina Meier (3 Hunde). Jeder Hund startet nur in einer Prüfung. In mehreren gemeldet: Rex (Ina Meier, 2 Meldungen).")

    def test_ein_hund_nur_ein_hundefuehrer(self):
        """Neue PO 6.1 (Marco 23.12.2026): derselbe Chip bei zwei Hundeführern - Hinweis nur ab der neuen PO."""
        from db import anders_gefuehrt, hunde_hinweis, hunde_mit_mehreren_hundefuehrern

        chip = "276000000000001"

        def ed(nachname, vorname, hund, nummer, disziplin="Flächensuche", **werte):
            return {**self._t(nachname, vorname, hund, "ED"), "disziplin": disziplin, "chip_nr": nummer, **werte}

        ina = ed("Meier", "Ina", "Rex", chip)
        olaf = ed("Probe", "Olaf", "Rex", "276 0000 0000 0001", "Trümmerfeld")
        self.assertEqual(hunde_mit_mehreren_hundefuehrern([ina, olaf]), [[ina, olaf]])
        self.assertEqual(anders_gefuehrt(ina, [olaf]), [olaf])
        self.assertEqual(
            hunde_hinweis([ina, olaf], neue_po=True),
            "Hinweis: Ein Hund darf an einem Prüfungstag nur von einem Hundeführer vorgeführt werden. Mit mehreren "
            "gemeldet: Rex (Ina Meier, Olaf Probe).")
        self.assertNotIn("nur von einem Hundeführer", hunde_hinweis([ina, olaf]) or "")

        for name, andere in (
            ("dieselbe Person, andere Schreibweise", ed("MEIER ", "ina", "Rex", chip, "Trümmerfeld")),
            ("anderer Chip", ed("Probe", "Olaf", "Rex", "276000000000002", "Trümmerfeld")),
            ("ohne Nachname", ed("", "Olaf", "Rex", chip, "Trümmerfeld")),
        ):
            with self.subTest(name):
                self.assertEqual(hunde_mit_mehreren_hundefuehrern([ina, andere]), [])
                self.assertEqual(anders_gefuehrt(ina, [andere]), [])
                self.assertEqual(anders_gefuehrt(andere, [ina]), [])
        taeto = [ed("Meier", "Ina", "Rex", "Täto AB 12345678"), ed("Probe", "Olaf", "Rex", "Tätowier-Nr. ab12345678")]
        self.assertEqual(hunde_mit_mehreren_hundefuehrern(taeto), [taeto])
        platzhalter = [ed("Meier", "Ina", "Rex", "unbekannt"), ed("Probe", "Olaf", "Bea", "unbekannt")]
        self.assertEqual(hunde_mit_mehreren_hundefuehrern(platzhalter), [])
        self.assertEqual(anders_gefuehrt(ina, [{**olaf, "keine_teilnahme": 1}]), [])

    def test_neue_po_zwei_ed_oder_ein_dreikampf(self):
        """PO2 (neue PO 6.1, Marco 15.12.2026): je Hund ein Dreikampf oder bis zu zwei verschiedene
        Einzeldisziplinen, keine Mischung."""
        from db import hunde_hinweis, hunde_in_mehreren_pruefungen

        def ed(hund, disziplin, fuehrer="Ina"):
            return {**self._t("Meier", fuehrer, hund, "ED"), "disziplin": disziplin}

        erlaubt = [ed("Rex", "Trümmerfeld"), ed("Rex", "Flächensuche"), self._t("Meier", "Ina", "Bea", "DK")]
        self.assertEqual(hunde_in_mehreren_pruefungen(erlaubt, neue_po=True), [])
        self.assertIsNone(hunde_hinweis(erlaubt, neue_po=True))
        # Alte PO: zwei ED sind schon zu viel.
        self.assertEqual(hunde_in_mehreren_pruefungen(erlaubt), [("Rex", "Ina Meier", 2)])

        for falsch, n in (
            ([ed("Rex", "Trümmerfeld"), ed("Rex", "Flächensuche"), ed("Rex", "Behältnisstrecke")], 3),
            ([ed("Rex", "Trümmerfeld"), ed("Rex", "Trümmerfeld")], 2),
            ([ed("Rex", "Trümmerfeld"), self._t("Meier", "Ina", "Rex", "DK")], 2),
            ([self._t("Meier", "Ina", "Rex", "DK"), self._t("Meier", "Ina", "Rex", "DK")], 2),
        ):
            with self.subTest(n=n, falsch=falsch):
                self.assertEqual(hunde_in_mehreren_pruefungen(falsch, neue_po=True), [("Rex", "Ina Meier", n)])
        self.assertEqual(
            hunde_hinweis([ed("Rex", "Trümmerfeld"), self._t("Meier", "Ina", "Rex", "DK")], neue_po=True),
            "Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine "
            "Mischung. Anders gemeldet: Rex (Ina Meier, 2 Meldungen).")

    def test_hunde_ohne_rufname_werden_nicht_als_mehrfach_gemeldet(self):
        """QS Korrektheit 28.11.2026: Leere Rufnamen (Import, Altdaten) sind kein erkennbarer Hund."""
        from db import hunde_hinweis, hunde_in_mehreren_pruefungen

        teilnehmer = [self._t("Meier", "Ina", ""), self._t("Meier", "Ina", " "), self._t("Meier", "Ina", None)]
        self.assertEqual(hunde_in_mehreren_pruefungen(teilnehmer), [])
        self.assertIsNone(hunde_hinweis(teilnehmer))

    def _c(self, nachname, vorname, hund, chip, art="ED"):
        return {**self._t(nachname, vorname, hund, art), "chip_nr": chip}

    def test_platzhalter_chip_aus_gleichen_ziffern(self):
        """Funktionstest 12/2026, F1: Lauter gleiche Ziffern sind ein Platzhalter und verknüpfen nichts;
        chip_ist_platzhalter erkennt alle Einträge, die keinen Hund erkennen (für den Hinweis „Chip-Nr. fehlt“)."""
        from db_stamm import chip_ist_platzhalter, chip_schluessel, gleicher_hund, hunde_gruppieren

        for platzhalter in ("000000000000000", "999999999999999", "111111111", "000 000 000 000 000",
                            "Täto 00000000"):
            with self.subTest(platzhalter=platzhalter):
                self.assertIsNone(chip_schluessel({"chip_nr": platzhalter}))
                self.assertTrue(chip_ist_platzhalter(platzhalter))
        nala = self._c("Igel", "Ida", "Nala", "000000000000000")
        nero = self._c("Jung", "Jan", "Nero", "000000000000000")
        self.assertFalse(gleicher_hund(nala, nero))
        self.assertEqual(len(hunde_gruppieren([nala, nero])), 2)
        for platzhalter in ("0", "folgt", "unbekannt", " - ", "Täto", "Täto 1"):
            with self.subTest(platzhalter=platzhalter):
                self.assertTrue(chip_ist_platzhalter(platzhalter))
        # Marco 16.12.2026: kurze Nummern mit verschiedenen Ziffern sind eingetragen, kein Platzhalter.
        for kein_platzhalter in (None, "", "  ", "276098100000010", "Täto AB 12", "Tattoo-Nr. ABC 12345678",
                                 "1000000000000000", "1234567", "998877"):
            with self.subTest(kein_platzhalter=kein_platzhalter):
                self.assertFalse(chip_ist_platzhalter(kein_platzhalter))

    def test_taetowier_schreibweisen_mit_nr(self):
        """Funktionstest 12/2026, F4: Schreibweisen mit „Nr.“ oder Abkürzung „Tät.“ sind dieselbe Tätowiernummer
        wie „Täto …“ mit denselben Zeichen."""
        from db_stamm import TAETO_PRAEFIXE, chip_schluessel, gleicher_hund

        for schreibweise in ("Täto ABC 12345678", "Tätowiernr. ABC 12345678", "Tätowier-Nr. ABC 12345678",
                             "Tattoo-Nr. ABC12345678", "Tät.-Nr. ABC 12345678", "Tät. ABC 12345678",
                             "Täto-Nr. ABC 12345678", "Täto-Nr.: ABC-12345678", "TÄTOWIERNUMMER: abc 12345678",
                             "Tätowierungsnummer ABC 12345678", "Taetowier-Nr. ABC 12345678",
                             "Tatoo Nr ABC 12345678", "Tätowiert: ABC12345678", "Tattoonr ABC 12345678",
                             "Tät Nr. ABC 12345678", "Tätow.-Nr. ABC 12345678", "Tätow. ABC 12345678"):
            with self.subTest(schreibweise=schreibweise):
                self.assertEqual(chip_schluessel({"chip_nr": schreibweise}), "tätoabc12345678")
                self.assertTrue(gleicher_hund(self._c("Ernst", "Emil", "Max", schreibweise),
                                              self._c("Ernst", "Emil", "Maxi", "Täto ABC 12345678")))
        # Jede bisher genannte Schreibweise wird weiter erkannt.
        for praefix in TAETO_PRAEFIXE:
            with self.subTest(praefix=praefix):
                self.assertEqual(chip_schluessel({"chip_nr": f"{praefix} 1234 5678"}), "täto12345678")
        # „Nr“ gehört nur dann zum Anfang, wenn kein Buchstabe folgt; „Tät“ nur als eigenes Wort.
        self.assertEqual(chip_schluessel({"chip_nr": "Täto NRW 12345678"}), "tätonrw12345678")
        self.assertEqual(chip_schluessel({"chip_nr": "Tätig 12345678"}), "12345678")
        # Eine Chipnummer bleibt eine Chipnummer.
        self.assertEqual(chip_schluessel({"chip_nr": "Chip-Nr. 276 098 106 123 456"}), "276098106123456")

    def test_gleicher_hund_nach_kennzeichnung(self):
        """Marco 15.12.2026: Ist bei beiden Meldungen eine Kennzeichnung erfasst, entscheidet sie (Schreibweise
        egal); fehlt sie bei einer, gilt Hundeführer + Rufname."""
        from db_stamm import chip_schluessel, gleicher_hund

        self.assertEqual(chip_schluessel({"chip_nr": " 999-000.000 0001 "}), "9990000000001")
        self.assertEqual(chip_schluessel({"chip_nr": "Täto AB 1234-5678"}), "tätoab12345678")
        # Marco 16.12.2026: unter 8 Ziffern (Platzhalter, kurze Tätowiernummer) zählt die Kennzeichnung nicht.
        for leer in (None, "", "  ", " - ", "0", "folgt", "unbekannt", "Täto AB 123", "1234567", "Täto 1234-567"):
            with self.subTest(leer=leer):
                self.assertIsNone(chip_schluessel({"chip_nr": leer}))
        self.assertEqual(chip_schluessel({"chip_nr": "1234 5678"}), "12345678")
        # Gleicher Chip: derselbe Hund, auch bei anderem Namen und ohne Rufname.
        self.assertTrue(gleicher_hund(self._c("Meier", "Ina", "Rex", "999 000 000 0001"),
                                      self._c("Maier", "Ina", "", "999-000-000-0001")))
        self.assertTrue(gleicher_hund(self._c("A", "B", "x", "ab12345678"), self._c("C", "D", "y", "AB 1234 5678")))
        # Marco 16.12.2026: Bei Chipnummern zählen nur die Ziffern, Wörter wie "Chip" oder "Nr." fallen weg.
        for schreibweise in ("Chip 276098106123456", "276098106123456", "276-098-106-123-456",
                             "Chip-Nr. 276 098 106 123 456"):
            with self.subTest(schreibweise=schreibweise):
                self.assertEqual(chip_schluessel({"chip_nr": schreibweise}), "276098106123456")
        self.assertIsNone(chip_schluessel({"chip_nr": "Chip Nr. 1234567"}))
        # Tätowiernummern bleiben von Chips getrennt, auch bei denselben Ziffern.
        self.assertEqual(chip_schluessel({"chip_nr": "Täto 1234 5678"}), "täto12345678")
        self.assertFalse(gleicher_hund(self._c("Meier", "Ina", "Rex", "Täto 12345678"),
                                       self._c("Meier", "Ina", "Rex", "12345678")))
        # Marco 16.12.2026: von Hand getippte Schreibweisen gelten ebenfalls als Tätowiernummer.
        for schreibweise in ("Tato 1234 5678", "Taeto 12345678", "Tattoo 1234-5678", "TATTO 12345678",
                             "Tätowiernummer 12345678", "Tätowierung: 1234 5678", "  täto12345678"):
            with self.subTest(schreibweise=schreibweise):
                self.assertEqual(chip_schluessel({"chip_nr": schreibweise}), "täto12345678")
                self.assertFalse(gleicher_hund(self._c("Meier", "Ina", "Rex", schreibweise),
                                               self._c("Meier", "Ina", "Rex", "12345678")))
        self.assertTrue(gleicher_hund(self._c("Meier", "Ina", "Rex", "Tattoo 12345678"),
                                      self._c("Kurz", "Ole", "Rex", "Täto 1234 5678")))
        # Platzhalter bei beiden: Hundeführer + Rufname entscheiden, nicht der gleiche Platzhalter.
        for platzhalter in ("0", "folgt", "unbekannt", "Täto 123"):
            with self.subTest(platzhalter=platzhalter):
                self.assertFalse(gleicher_hund(self._c("Meier", "Ina", "Rex", platzhalter),
                                               self._c("Huber", "Eva", "Bea", platzhalter)))
                self.assertTrue(gleicher_hund(self._c("Meier", "Ina", "Rex", platzhalter),
                                              self._c("Meier", "Ina", "Rex", "9990000000002")))
        # Verschiedener Chip bei gleichem Hundeführer + Rufname: verschiedene Hunde.
        self.assertFalse(gleicher_hund(self._c("Meier", "Ina", "Rex", "9990000000001"),
                                       self._c("Meier", "Ina", "Rex", "9990000000002")))
        # Chip nur bei einer Meldung: Hundeführer + Rufname entscheiden.
        mit = self._c("Meier", "Ina", "Rex", "9990000000001")
        for ohne_chip in (self._t("meier", "ina", "REX "), self._c("Meier", "Ina", "Rex", " ")):
            self.assertTrue(gleicher_hund(mit, ohne_chip))
            self.assertTrue(gleicher_hund(ohne_chip, mit))
        self.assertFalse(gleicher_hund(mit, self._t("Maier", "Ina", "Rex")))
        self.assertFalse(gleicher_hund(self._t("Meier", "Ina", ""), self._t("Meier", "Ina", "")))

    def test_po2_mehrfachmeldung_nach_kennzeichnung(self):
        """PO2 mit Kennzeichnung (Marco 15.12.2026): gleicher Chip trotz anderer Schreibweise = ein Hund,
        verschiedener Chip bei gleichem Namen = zwei Hunde, Chip nur bei einer Meldung = Name entscheidet."""
        from db import hunde_in_mehreren_pruefungen
        from db_stamm import hunde_gruppieren

        gleicher_chip = [self._c("Meier", "Ina", "Rex", "9990000000001"),
                         self._c("Maier", "Ina", "Rexi", "999 000 000 0001")]
        self.assertEqual(hunde_in_mehreren_pruefungen(gleicher_chip), [("Rex", "Ina Meier", 2)])
        verschiedene_chips = [self._c("Meier", "Ina", "Rex", "9990000000001"),
                              self._c("Meier", "Ina", "Rex", "9990000000002")]
        self.assertEqual(hunde_in_mehreren_pruefungen(verschiedene_chips), [])
        chip_bei_einer = [self._t("Meier", "Ina", "Rex"), self._c("meier", "Ina", "rex", "9990000000001")]
        self.assertEqual(hunde_in_mehreren_pruefungen(chip_bei_einer), [("Rex", "Ina Meier", 2)])
        # Nicht eindeutig: eine Meldung ohne Chip passt zu zwei Hunden mit verschiedenem Chip. Sie wird keinem
        # zugeschlagen, die beiden Hunde mit Chip bleiben getrennt.
        a, b, c = (self._c("Meier", "Ina", "Rex", "9990000000001"), self._t("Meier", "Ina", "Rex"),
                   self._c("Meier", "Ina", "Rex", "9990000000002"))
        self.assertEqual(hunde_gruppieren([a, b, c]), [[a], [b], [c]])
        self.assertEqual(hunde_in_mehreren_pruefungen([a, b, c]), [])
        # Gleicher Chip ohne Rufname zählt; ohne Chip und ohne Rufname fehlt die Meldung.
        d, e, f = (self._c("X", "Y", "", "9990000000005"), self._c("Z", "Y", None, "9990000000005"),
                   self._t("X", "Y", ""))
        self.assertEqual(hunde_gruppieren([d, f, e]), [[d, e]])
        # Hinweis nennt den Rufnamen einer Meldung, die einen hat, auch wenn die erste keinen hat (Marco 16.12.2026).
        from db import hunde_hinweis
        ohne_rufname_zuerst = [self._c("Maier", "Ina", " ", "9990000000006"), self._c("Meier", "Ina", "Rex", "9990000000006")]
        self.assertEqual(hunde_in_mehreren_pruefungen(ohne_rufname_zuerst), [("Rex", "Ina Meier", 2)])
        self.assertIn("In mehreren gemeldet: Rex (Ina Meier, 2 Meldungen).", hunde_hinweis(ohne_rufname_zuerst))
        self.assertEqual(hunde_in_mehreren_pruefungen([d, e]), [("", "Y X", 2)])  # keine hat einen Rufnamen
        # Platzhalter (unter 8 Ziffern) bei verschiedenen Hunden fassen nichts zusammen (Marco 16.12.2026).
        for platzhalter in ("0", "folgt", "unbekannt", "Täto 123"):
            with self.subTest(platzhalter=platzhalter):
                self.assertEqual(hunde_in_mehreren_pruefungen([self._c("Meier", "Ina", "Rex", platzhalter),
                                                               self._c("Huber", "Eva", "Bea", platzhalter)]), [])

    def test_hundefuehrer_zaehlt_hunde_nach_kennzeichnung(self):
        """Marco 16.12.2026: Auch die Zählung „höchstens 2 Hunde je Hundeführer“ erkennt Hunde über die
        Kennzeichnung: zwei Chips unter einem Rufnamen sind zwei Hunde, gleicher Chip unter zwei Rufnamen einer;
        Meldungen ohne Chip, die nicht eindeutig zu einem Chip-Hund passen, zählen wie bei PO2 als ein Hund."""
        from db import hundefuehrer_mit_zu_vielen_hunden

        drei_chips = [self._c("Meier", "Ina", "Rex", "9990000000001"), self._c("Meier", "Ina", "Rex", "9990000000002"),
                      self._c("Meier", "Ina", "Bea", "9990000000003")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(drei_chips), [("Ina Meier", 3)])
        ein_chip_zwei_rufnamen = [self._c("Meier", "Ina", "Rex", "9990000000001"),
                                  self._c("Meier", "Ina", "Rexi", "999 000 000 0001"), self._t("Meier", "Ina", "Bea")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(ein_chip_zwei_rufnamen), [])
        unklar = [self._c("Meier", "Ina", "Rex", "9990000000001"), self._t("Meier", "Ina", "Rex"),
                  self._c("Meier", "Ina", "Rex", "9990000000002")]
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(unklar), [("Ina Meier", 3)])
        # Zwei Meldungen ohne Chip neben zwei Chip-Hunden (Marco 16.12.2026): zusammen ein Hund, also drei.
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(unklar + [self._t("meier", "ina", "REX")]),
                         [("Ina Meier", 3)])
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(unklar + [self._t("Meier", "Ina", "Bea")]),
                         [("Ina Meier", 4)])
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(
            [self._c("Meier", "Ina", "Rex", "9990000000001"), self._t("Meier", "Ina", "Rex"),
             self._t("Meier", "Ina", "Bea")]), [])
        # Chip ohne Rufname zählt als Hund; Platzhalter zählen wie bisher nach Rufname.
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(
            [self._c("Meier", "Ina", "", "9990000000001"), self._t("Meier", "Ina", "Bea"),
             self._t("Meier", "Ina", "Cid")]), [("Ina Meier", 3)])
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(
            [self._c("Meier", "Ina", "Rex", "0"), self._c("Meier", "Ina", "Rex", "folgt"),
             self._t("Meier", "Ina", "Bea")]), [])

    def test_schreibweisen_und_verschiedene_personen(self):
        from db import hundefuehrer_mit_zu_vielen_hunden

        teilnehmer = [self._t("MEIER", "ina", "A"), self._t("Meier ", " Ina", "B"),
                      self._t("Meier", "Ina", "C"),
                      self._t("Meier", "Jan", "A"), self._t("Meier", "Jan", "B")]  # andere Person, nur zwei
        self.assertEqual(hundefuehrer_mit_zu_vielen_hunden(teilnehmer), [("ina MEIER", 3)])

    def test_hinweistext(self):
        from db import hunde_hinweis

        self.assertIsNone(hunde_hinweis([self._t("A", "B", "x")]))
        text = hunde_hinweis([self._t("Zed", "Zoe", h) for h in "abc"] + [self._t("Abel", "Ada", h) for h in "abcd"])
        self.assertEqual(text, "Hinweis: Nach der Prüfungsordnung darf ein Hundeführer höchstens 2 Hunde je Prüfung "
                               "führen. Mehr gemeldet: Ada Abel (4 Hunde), Zoe Zed (3 Hunde).")


class TestMindestzahlJePruefung(unittest.TestCase):
    """R18 (PO 01.07.2022, Marco 28.11.2026): Hinweis, wenn eine Prüfung (Art + LK) weniger als 8 Teilnehmer hat."""

    @staticmethod
    def _uebersicht(ed=(0, 0, 0), dk=(0, 0, 0)):
        return {"ed": {s: {"summe": n} for s, n in zip((1, 2, 3), ed)},
                "dk": {s: {"summe": n} for s, n in zip((1, 2, 3), dk)}}

    def test_grenze_sieben_acht_null(self):
        from db import MINDESTTEILNEHMER_JE_PRUEFUNG, pruefungen_unter_mindestzahl

        self.assertEqual(MINDESTTEILNEHMER_JE_PRUEFUNG, 8)
        self.assertEqual(pruefungen_unter_mindestzahl(self._uebersicht(ed=(7, 8, 0), dk=(1, 9, 0))),
                         [("ED LK 1", 7), ("DK LK 1", 1)])
        self.assertEqual(pruefungen_unter_mindestzahl(self._uebersicht(ed=(8, 8, 8), dk=(8, 8, 8))), [])
        self.assertEqual(pruefungen_unter_mindestzahl(self._uebersicht()), [])  # nichts angeboten: kein Hinweis

    def test_hinweistext(self):
        from db import mindestzahl_hinweis

        self.assertIsNone(mindestzahl_hinweis(self._uebersicht(ed=(8, 0, 0))))
        self.assertEqual(
            mindestzahl_hinweis(self._uebersicht(ed=(5, 0, 12), dk=(0, 3, 0))),
            # B6 (Marco 16.12.2026): Wortlaut wie im Reiter Übersicht.
            "Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: ED LK 1 (5), DK LK 2 (3).")

    def test_mit_echter_uebersicht(self):
        from db import berechne_teilnehmer_lk_uebersicht, mindestzahl_hinweis

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        conn = init_db(os.path.join(tmp.name, "m.sqlite"))
        self.addCleanup(conn.close)
        for i in range(8):
            add_teilnehmer(conn, NeuerTeilnehmer(nachname=f"E{i}", vorname="X", rufname_hund="H", art="ED", stufe=1,
                                                 disziplin="Trümmerfeld", startnummer=i + 1))
        add_teilnehmer(conn, NeuerTeilnehmer(nachname="D", vorname="X", rufname_hund="H", art="DK", stufe=2, startnummer=20))
        self.assertIn("DK LK 2 (1)", mindestzahl_hinweis(berechne_teilnehmer_lk_uebersicht(conn)))
        self.assertNotIn("ED LK 1", mindestzahl_hinweis(berechne_teilnehmer_lk_uebersicht(conn)))


class TestZeitplan(unittest.TestCase):
    """Tests für die Zeitplan-Verwaltung: Richter-Spuren mit frei sortierbaren
    Prüfungsblöcken/Pausen, Teilnehmer-Gruppierung, automatische Verteilung sowie die
    zeitliche Berechnung (Start-/Endzeiten je Zeile bzw. je Block)."""

    # Siehe TestDatenbank oben - von TestZeitplanPostgres (Dateiende) überschrieben.
    IntegrityErrorTyp = sqlite3.IntegrityError

    def test_verschieben_rollt_bei_fehler_zurueck(self):
        """Desktop-Prüfung 14.10.2026, Teil 4 Nr. 5: ein gescheitertes Verschieben darf nicht
        mit der nächsten harmlosen Aktion halb gespeichert werden."""
        richter = add_zeitplan_richter(self.conn, "Anna")
        erster = add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, "Trümmerfeld", 10)
        zweiter = add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, "Flächensuche", 10)
        echte = self.conn

        def reihenfolge():
            # fetchall() und Spaltenname: der PostgreSQL-Wrapper liefert Zeilen als dict und
            # lässt sich nicht direkt durchlaufen (CI).
            return [z["id"] for z in echte.execute(
                "SELECT id FROM zeitplan_eintrag WHERE richter_id = ? ORDER BY reihenfolge", (richter,)).fetchall()]

        vorher = reihenfolge()

        class _ZweitesUpdateScheitert:
            def __init__(self):
                self.updates = 0

            def execute(self, sql, *args):
                if sql.lstrip().upper().startswith("UPDATE"):
                    self.updates += 1
                    if self.updates == 2:
                        raise sqlite3.OperationalError("disk I/O error")
                return echte.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(echte, name)

        with self.assertRaises(sqlite3.OperationalError):
            verschiebe_zeitplan_eintrag(_ZweitesUpdateScheitert(), zweiter, -1)
        umbenennen_zeitplan_richter(self.conn, richter, "Berta")  # harmlose Folgeaktion
        self.assertEqual(reihenfolge(), vorher)
        self.assertEqual(vorher, [erster, zweiter])

    def setUp(self):
        fd, self.pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.pfad)
        self.conn = init_db(self.pfad)

    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.pfad):
            os.remove(self.pfad)

    def _teilnehmer(self, art, stufe, disziplin=None, startnummer=None, nachname="X", chip_nr=None):
        return add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname="Y", rufname_hund="H",
            art=art, stufe=stufe, disziplin=disziplin, startnummer=startnummer, chip_nr=chip_nr,
        ))

    def test_richter_anlegen_automatischer_name_und_reihenfolge(self):
        r1 = add_zeitplan_richter(self.conn)
        r2 = add_zeitplan_richter(self.conn)
        richter = list_zeitplan_richter(self.conn)
        self.assertEqual([r["id"] for r in richter], [r1, r2])
        self.assertEqual(richter[0]["name"], "Richter 1")
        self.assertEqual(richter[1]["name"], "Richter 2")
        self.assertEqual([r["reihenfolge"] for r in richter], [0, 1])

    def test_startnummer_bereiche_lesen_schreiben_und_pruefen(self):
        # UX-Test 02.10.2026, U1: Speicherform, Rundweg über set_/get_veranstaltung,
        # Überlappungs- und Gültigkeitsprüfung.
        bereiche = {"ED1-Trümmerfeld": (21, 40), "DK1": (1, 20)}
        text = startnummer_bereiche_als_text(bereiche)
        self.assertEqual(text, "DK1=1-20,ED1-Trümmerfeld=21-40")
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", startnummer_bereiche=text)
        self.assertEqual(startnummer_bereiche(get_veranstaltung(self.conn)), bereiche)
        self.assertIsNone(startnummer_bereiche_als_text({}))
        self.assertIsNone(pruefe_startnummer_bereiche(bereiche))
        fehler = pruefe_startnummer_bereiche({"DK1": (1, 20), "ED1-Trümmerfeld": (15, 30)})
        self.assertIn("DK LK 1", fehler)
        self.assertIn("Trümmer LK 1", fehler)
        self.assertIn("ungültig", pruefe_startnummer_bereiche({"DK1": (10, 5)}))
        self.assertIn("ungültig", pruefe_startnummer_bereiche({"DK1": (0, 5)}))
        self.assertEqual(pruefungs_kuerzel("ED", 2, "Flächensuche"), "ED2-Flächensuche")
        self.assertEqual(pruefungs_kuerzel("DK", 3, None), "DK3")

    def test_fehlende_startnummern_vergeben(self):
        # UX-Test 02.10.2026, U1 (Marcos Entscheidungen): nur Teilnehmer ohne Nummer,
        # vergebene bleiben, "keine Teilnahme" übersprungen, ohne Bereich bzw. bei vollem
        # Bereich keine Nummer; Reihenfolge nach Prüfung, darin nach Name.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          startnummer_bereiche="DK1=1-3,ED1-Trümmerfeld=10-11")
        vorhanden = self._teilnehmer("DK", 1, startnummer=2, nachname="Alt")
        b = self._teilnehmer("DK", 1, nachname="Bauer")
        a = self._teilnehmer("DK", 1, nachname="Albrecht")
        abgesagt = self._teilnehmer("DK", 1, nachname="Abgesagt")
        setze_keine_teilnahme(self.conn, abgesagt, True)
        t1 = self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T1")
        t2 = self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T2")
        t3 = self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T3")
        ohne = self._teilnehmer("ED", 2, "Flächensuche", nachname="Ohne")

        ergebnis = fehlende_startnummern_vergeben(self.conn)

        nummern = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual(nummern[vorhanden], 2)
        self.assertEqual(nummern[a], 1)
        self.assertEqual(nummern[b], 3)
        self.assertIsNone(nummern[abgesagt])
        self.assertEqual((nummern[t1], nummern[t2], nummern[t3]), (10, 11, None))
        self.assertIsNone(nummern[ohne])
        self.assertEqual(len(ergebnis.vergeben), 4)
        self.assertEqual([t["id"] for t in ergebnis.bereich_voll], [t3])
        self.assertEqual([t["id"] for t in ergebnis.ohne_bereich], [ohne])

    def test_teilnehmer_loeschen_und_wiederherstellen(self):
        """Marco 10.11.2026: „Rückgängig“ nach dem Löschen - gleiche ID, Stammdaten und Ergebnis."""
        tid = self._teilnehmer("ED", 1, "Flächensuche", startnummer=5, nachname="Albers")
        eintragen_ergebnis(self.conn, tid, "Flächensuche", 50, 30)
        sicherung = teilnehmer_sichern(self.conn, tid)
        self.assertEqual(sicherung["teilnehmer"]["nachname"], "Albers")
        self.assertIsNotNone(sicherung["ergebnis"])
        self.assertIsNone(teilnehmer_sichern(self.conn, 99999))

        delete_teilnehmer(self.conn, tid)
        self.assertEqual(list_teilnehmer(self.conn), [])
        self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
        zurueck = list_teilnehmer(self.conn)
        self.assertEqual([(t["id"], t["nachname"], t["startnummer"]) for t in zurueck], [(tid, "Albers", 5)])
        zeile = self.conn.execute(
            "SELECT suche_flaechensuche, anzeige_flaechensuche FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)
        ).fetchone()
        self.assertEqual((zeile["suche_flaechensuche"], zeile["anzeige_flaechensuche"]), (50, 30))
        # Zweimal geht nicht: die ID gibt es schon, nichts ändert sich.
        self.assertFalse(teilnehmer_wiederherstellen(self.conn, sicherung))
        self.assertEqual(len(list_teilnehmer(self.conn)), 1)

    def test_wiederherstellen_uebernimmt_nur_dem_programm_bekannte_spalten(self):
        """Sicherheitskorrektur D-1: Spaltennamen aus einer gesicherten (womöglich fremden) Datei
        gehen nie ungeprüft ins SQL; unbekannte Zusatzspalten werden nicht mit zurückgeholt,
        alle bekannten Felder kommen unverändert zurück. Nur SQLite (Termin-Datei)."""
        from db import _PostgresConnection
        if isinstance(self.conn, _PostgresConnection):
            self.skipTest("nur SQLite: Zusatzspalten gibt es nur in einer fremden Termin-Datei")
        tid = self._teilnehmer("ED", 1, "Flächensuche", startnummer=5, nachname="Albers")
        andere = self._teilnehmer("ED", 1, "Flächensuche", startnummer=6, nachname="Brandt")
        eintragen_ergebnis(self.conn, tid, "Flächensuche", 50, 30)
        eintragen_ergebnis(self.conn, andere, "Flächensuche", 55, 35)
        boese = 'x") SELECT 0 -- zusatz'
        boese_sql = boese.replace('"', '""')
        for tabelle in ("teilnehmer", "ergebnisse"):
            self.conn.execute(f'ALTER TABLE {tabelle} ADD COLUMN "{boese_sql}" INTEGER DEFAULT 7')
        self.conn.commit()
        sicherung = teilnehmer_sichern(self.conn, tid)
        self.assertEqual(sicherung["teilnehmer"][boese], 7)
        self.assertEqual(sicherung["ergebnis"][boese], 7)
        bekannt_vorher = {k: v for k, v in sicherung["teilnehmer"].items() if k != boese}

        delete_teilnehmer(self.conn, tid)
        self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))

        zeile = self.conn.execute("SELECT * FROM teilnehmer WHERE id = ?", (tid,)).fetchone()
        self.assertEqual({k: zeile[k] for k in bekannt_vorher}, bekannt_vorher)
        e = self.conn.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)).fetchone()
        self.assertEqual((e["suche_flaechensuche"], e["anzeige_flaechensuche"]), (50, 30))
        # Die unbekannten Zusatzspalten wurden nicht mit zurückgeholt (Vorgabewert greift), und die
        # Ergebnisse der anderen Teilnehmer sind unverändert.
        self.assertEqual(self.conn.execute(
            f'SELECT "{boese_sql}" FROM teilnehmer WHERE id = ?', (tid,)).fetchone()[0], 7)
        andere_ergebnis = self.conn.execute(
            "SELECT suche_flaechensuche, anzeige_flaechensuche FROM ergebnisse WHERE teilnehmer_id = ?",
            (andere,)).fetchone()
        self.assertEqual(tuple(andere_ergebnis), (55, 35))

    def test_wiederherstellen_ohne_zusatzspalten_bleibt_unveraendert(self):
        """D-1: Die Spaltenliste des Programms deckt alle Spalten von teilnehmer und ergebnisse ab
        (sonst gingen beim Wiederherstellen Felder verloren). Nur SQLite."""
        import db
        from db import _PostgresConnection
        if isinstance(self.conn, _PostgresConnection):
            self.skipTest("nur SQLite: die Liste stammt aus dem SQLite-Schema")
        soll = db._soll_spalten()
        for tabelle in ("teilnehmer", "ergebnisse"):
            ist = {z[1] for z in self.conn.execute(f'PRAGMA table_info("{tabelle}")')}
            self.assertEqual(ist, soll[tabelle], tabelle)

    def test_teilnehmer_wiederherstellen_mit_vergebener_startnummer(self):
        erster = self._teilnehmer("ED", 1, "Flächensuche", startnummer=5, nachname="Albers")
        sicherung = teilnehmer_sichern(self.conn, erster)
        delete_teilnehmer(self.conn, erster)
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=5, nachname="Brandt")  # Nummer inzwischen vergeben
        self.assertTrue(teilnehmer_wiederherstellen(self.conn, sicherung))
        nummern = {t["nachname"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual(nummern, {"Albers": None, "Brandt": 5})

    def test_teilnehmer_wiederherstellen_lehnt_ueberlange_werte_ab(self):
        """Nacharbeit zur Sicherheitsprüfung: Werte aus einer Kopie unterliegen denselben Längengrenzen
        wie beim Anlegen; abgelehnt wird vollständig, nichts wird geändert."""
        from db import _PostgresConnection, KopieWerteUnzulaessig
        if isinstance(self.conn, _PostgresConnection):
            self.skipTest("nur SQLite: der Wert wird per SQL in die Sicherung geschrieben")
        tid = self._teilnehmer("ED", 1, "Flächensuche", nachname="Albers")
        sicherung = teilnehmer_sichern(self.conn, tid)
        delete_teilnehmer(self.conn, tid)
        sicherung["teilnehmer"]["nachname"] = "N" * 3000
        with self.assertRaisesRegex(KopieWerteUnzulaessig, "Nachname .höchstens 100 Zeichen, hier 3000"):
            teilnehmer_wiederherstellen(self.conn, sicherung)
        self.assertEqual(list_teilnehmer(self.conn), [])

    def test_rueckgaengig_bringt_einen_ueberlangen_altwert_mit_zurueck(self):
        """QS-Prüfung 02.01.2027: Ein Telefonfeld aus der Zeit vor den Längengrenzen stand schon in dieser Datei. „Rückgängig“
        scheiterte daran dauerhaft und sprach von einer unbekannten Prüfungsart."""
        tid = self._teilnehmer("ED", 1, "Flächensuche", nachname="Albers")
        self.conn.execute("UPDATE teilnehmer SET telefon = ? WHERE id = ?", ("0" * 45, tid))
        self.conn.commit()
        sicherung = teilnehmer_sichern(self.conn, tid)
        delete_teilnehmer(self.conn, tid)
        self.assertEqual(teilnehmer_wiederherstellen(self.conn, sicherung, eigener_stand=True), tid)
        self.assertEqual(list_teilnehmer(self.conn)[0]["telefon"], "0" * 45)

    def test_veroeffentlichen_nennt_alle_mit_unzulaessigen_angaben(self):
        """QS-Prüfung 02.01.2027: Die Meldung nannte nur ein Feld, nicht den Teilnehmer. Geschrieben wird nichts."""
        from contextlib import closing

        from db import AngabenUnzulaessig, init_db, kopiere_termin_daten
        erster = self._teilnehmer("ED", 1, "Flächensuche", nachname="Albers", startnummer=4)
        self._teilnehmer("ED", 1, "Flächensuche", nachname="Brandt")
        dritter = self._teilnehmer("ED", 1, "Flächensuche", nachname="Conrad")
        fehlt = self._teilnehmer("ED", 1, "Flächensuche", nachname="Dorn")
        for tid in (erster, fehlt):
            self.conn.execute("UPDATE teilnehmer SET telefon = ?, plz = ? WHERE id = ?", ("0" * 45, "6" * 41, tid))
        self.conn.execute("UPDATE teilnehmer SET ort = ? WHERE id = ?", ("O" * 201, dritter))
        self.conn.execute("UPDATE teilnehmer SET keine_teilnahme = 1 WHERE id = ?", (fehlt,))
        self.conn.commit()
        with closing(init_db(":memory:")) as ziel:
            with self.assertRaises(AngabenUnzulaessig) as fehler:
                kopiere_termin_daten(self.conn, ziel)
            self.assertEqual(list_teilnehmer(ziel), [])
        zeilen = sorted(str(fehler.exception).splitlines()[1:], key=lambda z: "Conrad" in z)
        self.assertEqual(len(zeilen), 2)
        self.assertTrue(zeilen[0].startswith("– Nr. 4 Albers, "))
        self.assertIn("PLZ ist zu lang (höchstens 40 Zeichen, hier 41); Telefon ist zu lang (höchstens 40 Zeichen, hier 45)", zeilen[0])
        self.assertTrue(zeilen[1].startswith("– Conrad, "))

    def test_veroeffentlichen_nennt_notizen_und_unzulaessige_zeichen(self):
        """Funktionstest 02.01.2027: Solche Dateien scheiterten erst am Server oder ohne den Namen des Teilnehmers."""
        from contextlib import closing

        from db import AngabenUnzulaessig, init_db, kopiere_termin_daten, setze_notiz
        if not isinstance(self.conn, sqlite3.Connection):
            self.skipTest("PostgreSQL speichert das NUL-Zeichen gar nicht erst; veröffentlicht wird immer aus einer SQLite-Datei")
        set_veranstaltung(self.conn, verein="V", datum="2027-03-01", ort="O\0rt")
        lang = self._teilnehmer("ED", 1, "Flächensuche", nachname="Albers", startnummer=4)
        null = self._teilnehmer("ED", 1, "Flächensuche", nachname="Brandt", startnummer=5)
        self.conn.execute("UPDATE teilnehmer SET verein = ? WHERE id = ?", ("A\0B", null))
        gut = self._teilnehmer("ED", 1, "Flächensuche", nachname="Conrad", startnummer=6)
        for tid, notiz in ((lang, "x"), (null, "a\0b"), (gut, "n" * 500)):
            setze_notiz(self.conn, tid, "Flächensuche", notiz)
        # Bleibt in der Datei, darf also nicht sperren:
        self.conn.execute("UPDATE veranstaltung SET ausdrucke = ?, vereins_nr = ?", ("x\0y", "1" * 41))
        self.conn.execute("UPDATE ergebnisse SET notiz_flaechensuche = ? WHERE teilnehmer_id = ?", ("n" * 3000, lang))
        self.conn.commit()
        with closing(init_db(":memory:")) as ziel:
            with self.assertRaises(AngabenUnzulaessig) as fehler:
                kopiere_termin_daten(self.conn, ziel)
            self.assertEqual(list_teilnehmer(ziel), [])
        zeilen = str(fehler.exception).splitlines()[1:]
        self.assertEqual(len(zeilen), 4)
        self.assertEqual(zeilen.pop(0), "– Termindaten: Vereins-Nr. ist zu lang (höchstens 40 Zeichen, hier 41)")
        self.assertTrue(zeilen[0].startswith("– Termindaten: Ort enthält ein unzulässiges"))
        self.assertTrue(zeilen[1].startswith("– Nr. 4 Albers, ") and "Flächensuche: Die Notiz ist zu lang (höchstens 500" in zeilen[1])
        self.assertTrue(zeilen[2].startswith("– Nr. 5 Brandt, ") and "Verein enthält" in zeilen[2] and "Notiz zu Flächensuche enthält" in zeilen[2])
        self.assertNotIn("\0", str(fehler.exception))

    def test_veroeffentlichen_kuerzt_eine_lange_liste(self):
        from contextlib import closing

        from db import AngabenUnzulaessig, init_db, kopiere_termin_daten
        for nr in range(17):
            self._teilnehmer("ED", 1, "Flächensuche", nachname=f"Name{nr:02}")
        self.conn.execute("UPDATE teilnehmer SET telefon = ?", ("0" * 45,))
        self.conn.commit()
        with closing(init_db(":memory:")) as ziel, self.assertRaises(AngabenUnzulaessig) as fehler:
            kopiere_termin_daten(self.conn, ziel)
        zeilen = str(fehler.exception).splitlines()
        self.assertEqual(len(zeilen), 17)  # Einleitung, 15 Teilnehmer, Rest
        self.assertEqual(zeilen[-1], "… und 2 weitere")

    def test_startnummern_wiederherstellen(self):
        a = self._teilnehmer("DK", 1, startnummer=5, nachname="Bauer")
        b = self._teilnehmer("DK", 1, startnummer=7, nachname="Albrecht")
        vorher = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        startnummern_zuruecksetzen(self.conn)
        c = self._teilnehmer("DK", 1, startnummer=7, nachname="Neu")  # 7 ist inzwischen vergeben
        self.assertEqual(startnummern_wiederherstellen(self.conn, vorher), 1)
        nummern = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual(nummern, {a: 5, b: None, c: 7})
        self.assertEqual(startnummern_wiederherstellen(self.conn, vorher), 0)  # nichts mehr zu tun

    def test_startnummern_entfernen_alle_oder_keine(self):
        a = self._teilnehmer("DK", 1, startnummer=5, nachname="Bauer")
        b = self._teilnehmer("DK", 1, startnummer=7, nachname="Albrecht")
        self._teilnehmer("DK", 1, startnummer=9, nachname="Neu")

        def nummern():
            return {t["nachname"]: t["startnummer"] for t in list_teilnehmer(self.conn)}

        self.assertEqual(startnummern_entfernen(self.conn, {a: 5, b: 8}), 0)  # b hat inzwischen eine andere
        self.assertEqual(startnummern_entfernen(self.conn, {a: 5, 9999: 1}), 0)  # einen gibt es nicht mehr
        self.assertEqual(nummern(), {"Bauer": 5, "Albrecht": 7, "Neu": 9})
        self.assertEqual(startnummern_entfernen(self.conn, {a: 5, b: 7}), 2)
        self.assertEqual(nummern(), {"Bauer": None, "Albrecht": None, "Neu": 9})

    def test_startnummern_zuruecksetzen(self):
        # Marco 09.10.2026: alle Startnummern auf einmal entfernen, danach neu vergeben.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          startnummer_bereiche="DK1=1-20")
        self._teilnehmer("DK", 1, startnummer=5, nachname="Bauer")
        self._teilnehmer("DK", 1, startnummer=7, nachname="Albrecht")
        self._teilnehmer("DK", 1, nachname="Ohne")

        self.assertEqual(startnummern_zuruecksetzen(self.conn), 2)
        self.assertEqual([t["startnummer"] for t in list_teilnehmer(self.conn)], [None, None, None])
        self.assertEqual(startnummern_zuruecksetzen(self.conn), 0)

        fehlende_startnummern_vergeben(self.conn)
        nummern = {t["nachname"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual(nummern, {"Albrecht": 1, "Bauer": 2, "Ohne": 3})

    def test_startnummern_mit_pruefungsfilter(self):
        # Marco 09.10.2026: der Filter Art/LK schränkt Zurücksetzen und Vergabe auf eine
        # Prüfung ein; beim Zurücksetzen auch "keine Teilnahme". Nummern anderer Prüfungen
        # im Bereich bleiben belegt.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          startnummer_bereiche="DK1=1-5,ED1-Trümmerfeld=6-10")
        dk = self._teilnehmer("DK", 1, startnummer=1, nachname="DK")
        t1 = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=6, nachname="T1")
        abgesagt = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=7, nachname="Abgesagt")
        setze_keine_teilnahme(self.conn, abgesagt, True)
        fremd = self._teilnehmer("ED", 1, "Flächensuche", startnummer=8, nachname="Fremd")

        self.assertEqual(startnummern_zuruecksetzen(self.conn, "ED1-Trümmerfeld"), 2)
        nummern = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual((nummern[dk], nummern[t1], nummern[abgesagt], nummern[fremd]), (1, None, None, 8))

        dk_neu = self._teilnehmer("DK", 1, nachname="DK-Neu")
        t2 = self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T2")
        ergebnis = fehlende_startnummern_vergeben(self.conn, "ED1-Trümmerfeld")
        nummern = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        self.assertEqual((nummern[t1], nummern[t2]), (6, 7))
        self.assertIsNone(nummern[dk_neu])
        self.assertIsNone(nummern[abgesagt])
        self.assertEqual(len(ergebnis.vergeben), 2)
        self.assertEqual(fehlende_startnummern_je_pruefung(self.conn), [("DK1", 1)])

    def test_fehlende_startnummern_je_pruefung(self):
        self.assertEqual(fehlende_startnummern_je_pruefung(self.conn), [])
        self._teilnehmer("ED", 1, "Flächensuche", nachname="F")
        self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T1")
        self._teilnehmer("ED", 1, "Trümmerfeld", nachname="T2")
        self._teilnehmer("DK", 2, nachname="DK")
        self._teilnehmer("DK", 1, startnummer=3, nachname="Mit")
        abgesagt = self._teilnehmer("DK", 3, nachname="Abgesagt")
        setze_keine_teilnahme(self.conn, abgesagt, True)
        self.assertEqual(
            fehlende_startnummern_je_pruefung(self.conn),
            [("DK2", 1), ("ED1-Trümmerfeld", 2), ("ED1-Flächensuche", 1)],
        )

    def test_bereiche_automatisch_berechnen(self):
        # Marco 09.10.2026: lückenlos ab 1 in der Reihenfolge der Prüfungen (nicht der
        # Eingabe), Anzahl je Prüfung, Anzahl 0 = kein Bereich.
        self.assertEqual(
            bereiche_automatisch_berechnen({"ED1-Flächensuche": 20, "ED1-Trümmerfeld": 20}),
            {"ED1-Trümmerfeld": (1, 20), "ED1-Flächensuche": (21, 40)},
        )
        bereiche = bereiche_automatisch_berechnen({"DK2": 10, "DK1": 0, "ED3-Behältnisstrecke": 5})
        self.assertEqual(bereiche, {"DK2": (1, 10), "ED3-Behältnisstrecke": (11, 15)})
        self.assertIsNone(pruefe_startnummer_bereiche(bereiche))
        self.assertEqual(bereiche_automatisch_berechnen({}), {})
        self.assertEqual(bereiche_automatisch_berechnen({"DK1": 999}), {"DK1": (1, 999)})
        with self.assertRaises(ValueError) as kontext:
            bereiche_automatisch_berechnen({"DK1": 500, "DK2": 500})
        self.assertIn("DK LK 2", str(kontext.exception))

    def test_naechste_freie_nummern_in_einem_schritt(self):
        """UX-Test 27.12.2026: Für eine fehlende Nummer ging es durch drei Fenster."""
        import db
        self.conn.execute("DELETE FROM veranstaltung")
        self.assertIsNone(db.bereiche_ergaenzt(self.conn))
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", startnummer_bereichsgroesse="3",
                          startnummer_bereiche=db.startnummer_bereiche_als_text({"DK1": (1, 3)}))
        self._teilnehmer("DK", 1, startnummer=1, nachname="Alpha")
        self._teilnehmer("DK", 1, nachname="Beta")
        self.assertEqual(db.bereiche_ergaenzt(self.conn), {"DK1": (1, 3)})  # passt schon
        for n in range(4):
            self._teilnehmer("DK", 2, nachname=f"Neu{n}")
        bereiche = db.bereiche_ergaenzt(self.conn)
        self.assertEqual(bereiche, {"DK1": (1, 3), "DK2": (4, 7)})  # angehängt, groß genug
        self.assertEqual(startnummer_bereiche(get_veranstaltung(self.conn)), {"DK1": (1, 3)})  # noch nichts geschrieben
        gezeigt = db.startnummern_planen(self.conn, bereiche=bereiche)
        anderer = self._teilnehmer("DK", 2, startnummer=4, nachname="Dazwischen")
        with self.assertRaises(db.StartnummernGeaendert):  # die gezeigte Nummer ist inzwischen vergeben
            db.fehlende_startnummern_vergeben(self.conn, bereiche=bereiche, gezeigt=gezeigt)
        delete_teilnehmer(self.conn, anderer)
        gespeichert = lambda text: self.conn.execute("UPDATE veranstaltung SET startnummer_bereiche = ? WHERE id = 1", (text,))
        gespeichert("DK1=101-103")
        self.conn.commit()
        with self.assertRaises(db.StartnummernGeaendert):
            db.fehlende_startnummern_vergeben(self.conn, bereiche=bereiche, gezeigt=gezeigt)
        self.assertEqual(get_veranstaltung(self.conn)["startnummer_bereiche"], "DK1=101-103")
        self.assertEqual(sum(t["startnummer"] is None for t in list_teilnehmer(self.conn)), 5)
        # Gespeicherte bleiben Zeichen für Zeichen, auch was dieses Programm nicht kennt.
        gespeichert("DK1=1-3,NEU=x")
        db.fehlende_startnummern_vergeben(self.conn, bereiche=bereiche, gezeigt=gezeigt)
        self.assertEqual(get_veranstaltung(self.conn)["startnummer_bereiche"], "DK1=1-3,NEU=x,DK2=4-7")
        db.fehlende_startnummern_vergeben(self.conn, bereiche=bereiche)  # nichts mehr festzulegen: kein Schreiben
        self.assertEqual(get_veranstaltung(self.conn)["startnummer_bereiche"], "DK1=1-3,NEU=x,DK2=4-7")
        for t in list_teilnehmer(self.conn):
            if t["nachname"] != "Alpha":
                self.conn.execute("UPDATE teilnehmer SET startnummer = NULL WHERE id = ?", (t["id"],))
        gespeichert("DK1=1-3")
        db.fehlende_startnummern_vergeben(self.conn, bereiche=bereiche, gezeigt=gezeigt)
        self.assertEqual(startnummer_bereiche(get_veranstaltung(self.conn)), bereiche)
        self.assertEqual({t["nachname"]: t["startnummer"] for t in list_teilnehmer(self.conn)},
                         {"Alpha": 1, "Beta": 2, "Neu0": 4, "Neu1": 5, "Neu2": 6, "Neu3": 7})
        for n in range(2):  # DK1 hat nur noch eine freie: von Hand
            self._teilnehmer("DK", 1, nachname=f"Voll{n}")
        self.assertIsNone(db.bereiche_ergaenzt(self.conn))

    def test_bewertungsstand_geht_auf(self):
        import db
        self._teilnehmer("DK", 1, startnummer=1, nachname="Offen")
        halb = self._teilnehmer("DK", 1, startnummer=2, nachname="Halb")
        fertig = self._teilnehmer("ED", 1, "Flächensuche", startnummer=3, nachname="Fertig")
        abbruch = self._teilnehmer("DK", 1, startnummer=4, nachname="Abbruch")
        weg = self._teilnehmer("DK", 1, startnummer=5, nachname="Weg")
        setze_keine_teilnahme(self.conn, weg, True)
        eintragen_ergebnis(self.conn, halb, "Trümmerfeld", 0, None)
        eintragen_ergebnis(self.conn, fertig, "Flächensuche", 50, 30)
        setze_ergebnis_status(self.conn, abbruch, False, True)
        stand = db.bewertungsstand(self.conn)
        self.assertEqual([[t["nachname"] for t in g] for g in (stand.fertig, stand.offen)], [["Fertig", "Abbruch"], ["Offen"]])
        (t, fehlen), = stand.teilweise
        self.assertEqual((t["nachname"], len(fehlen)), ("Halb", 5))  # 0 Punkte sind eingetragen
        self.assertIn(("Trümmerfeld", "Anzeige"), fehlen)
        self.assertNotIn(("Trümmerfeld", "Suche"), fehlen)

    def test_startnummer_bereichsgroesse_standard_und_gespeichert(self):
        self.assertEqual(startnummer_bereichsgroesse(None), 20)
        self.assertEqual(startnummer_bereichsgroesse({"startnummer_bereichsgroesse": "abc"}), 20)
        self.assertEqual(startnummer_bereichsgroesse({"startnummer_bereichsgroesse": "0"}), 20)
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", startnummer_bereichsgroesse="15")
        self.assertEqual(startnummer_bereichsgroesse(get_veranstaltung(self.conn)), 15)

    def _dk_teams(self, stufe, anzahl, start=1):
        return [self._teilnehmer("DK", stufe, startnummer=start + i, nachname=f"DK{stufe}-{i}") for i in range(anzahl)]

    def test_standard_pruefungsdauer_gespeichert_kopiert_und_zurueckgenommen(self):
        from db import (
            speichere_standard_dauer,
            standard_dauer_unlesbar,
            zeitplan_stand,
            zeitplan_stand_herstellen,
            zeitplan_standard_dauer,
        )

        self.assertEqual(zeitplan_standard_dauer(None), 10)
        for wert, dauer, unlesbar in (("1", 1, False), ("240", 240, False), ("", 10, False), ("0", 10, True),
                                      ("241", 10, True), ("viel", 10, True), (b"\xff", 10, True)):
            v = {"zeitplan_standard_dauer": wert}
            self.assertEqual((zeitplan_standard_dauer(v), standard_dauer_unlesbar(v)), (dauer, unlesbar), wert)
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14")
        vorher = zeitplan_stand(self.conn)
        speichere_standard_dauer(self.conn, "20")
        ziel = init_db(":memory:")
        try:
            kopiere_termin_daten(self.conn, ziel)
            self.assertEqual(get_veranstaltung(ziel)["zeitplan_standard_dauer"], "20")
        finally:
            ziel.close()
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, zeitplan_stand(self.conn)))
        self.assertIsNone(get_veranstaltung(self.conn)["zeitplan_standard_dauer"])

    def test_hoch_kommt_an_zwei_festen_pausen_vorbei(self):
        """Verifikation 25.12.2026: Der Block wechselte sonst endlos zwischen den beiden Pausen."""
        for nr, anzahl in ((1, 9), (2, 3)):
            for i in range(anzahl):
                add_teilnehmer(self.conn, NeuerTeilnehmer(
                    nachname=f"N{nr}-{i}", vorname="T", rufname_hund="H", art="ED", stufe=1,
                    disziplin=("Trümmerfeld", "Flächensuche")[nr - 1], startnummer=nr * 20 + i))
        richter = add_zeitplan_richter(self.conn, "Anna")
        a, b = (add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, d, 20) for d in ("Trümmerfeld", "Flächensuche"))
        for dauer in (45, 15):
            add_zeitplan_pause_bei_allen(self.conn, "12:00", dauer, "Pause", fest=True)
        for _ in range(3):
            verschiebe_zeitplan_eintrag(self.conn, b, -1)
        ids = [e["id"] for e in list_zeitplan_eintraege(self.conn, richter)]
        self.assertLess(ids.index(b), ids.index(a))

    def test_selbst_verschobene_feste_pause_bleibt_liegen(self):
        for nr, disziplin in enumerate(("Trümmerfeld", "Flächensuche", "Behältnisstrecke")):
            for i in range(4):
                add_teilnehmer(self.conn, NeuerTeilnehmer(
                    nachname=f"N{nr}-{i}", vorname="T", rufname_hund="H", art="ED", stufe=1, disziplin=disziplin,
                    startnummer=nr * 10 + i + 1))
        richter = add_zeitplan_richter(self.conn, "Anna")
        bloecke = [add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, d, 20)
                   for d in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke")]
        add_zeitplan_pause_bei_allen(self.conn, "09:40", 30, "Pause", fest=True)
        pause = next(e["id"] for e in list_zeitplan_eintraege(self.conn, richter) if e["typ"] == "pause")
        verschiebe_zeitplan_eintrag(self.conn, pause, -1)
        verschiebe_zeitplan_eintrag(self.conn, bloecke[2], -1)
        self.assertEqual([e["id"] for e in list_zeitplan_eintraege(self.conn, richter)],
                         [pause, bloecke[0], bloecke[2], bloecke[1]])

    def test_wahl_ein_suchbereich_gespeichert_kopiert_und_zurueckgenommen(self):
        """Marco 25.12.2026: „Dieselbe Disziplin nicht gleichzeitig bei zwei Richtern“, Vorgabe aus."""
        from db import (
            speichere_disziplin_einzeln,
            zeitplan_disziplin_einzeln,
            zeitplan_stand,
            zeitplan_stand_herstellen,
        )

        for wert, an in ((None, False), ("", False), ("1", True), ("0", False), ("viel", False), (b"\xff", False)):
            self.assertIs(zeitplan_disziplin_einzeln({"zeitplan_disziplin_einzeln": wert}), an, wert)
        self.assertFalse(zeitplan_disziplin_einzeln(None))
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14")
        vorher = zeitplan_stand(self.conn)
        speichere_disziplin_einzeln(self.conn, True)
        ziel = init_db(":memory:")
        try:
            kopiere_termin_daten(self.conn, ziel)
            self.assertTrue(zeitplan_disziplin_einzeln(get_veranstaltung(ziel)))
        finally:
            ziel.close()
        set_veranstaltung(self.conn, verein="Neuer Verein", datum="2026-11-14")
        self.assertTrue(zeitplan_disziplin_einzeln(get_veranstaltung(self.conn)))
        jetzt = zeitplan_stand(self.conn)
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, jetzt))
        self.assertFalse(zeitplan_disziplin_einzeln(get_veranstaltung(self.conn)))

    def test_dk_mindestabstand_standard_und_gespeichert(self):
        # UX-Test 02.10.2026, U2: Standard 10 Minuten, ungültige Angaben fallen darauf zurück.
        self.assertEqual(dk_mindestabstand(None), 10)
        self.assertEqual(dk_mindestabstand({"dk_mindestabstand": "25"}), 25)
        self.assertEqual(dk_mindestabstand({"dk_mindestabstand": "abc"}), 10)
        for wert in ("99999999999", "3000000000", "241", "-5", 1e999):  # daran brachen Überblick und Zeitplan ab
            self.assertEqual(dk_mindestabstand({"dk_mindestabstand": wert}), 10, wert)
        self.assertEqual([dk_mindestabstand({"dk_mindestabstand": w}) for w in ("0", "240")], [0, 240])
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", dk_mindestabstand="15")
        self.assertEqual(dk_mindestabstand(get_veranstaltung(self.conn)), 15)

    def test_ueberschneidung_bei_parallelen_dk_bloecken_wird_erkannt(self):
        # UX-Test 02.10.2026, U2: drei DK-Blöcke derselben LK gleichzeitig bei drei
        # Richtern (ohne Versatz) = jedes Team dreifach zur selben Zeit.
        self._dk_teams(1, 4)
        for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "DK", 1, disziplin, 10)
        konflikte = zeitplan_ueberschneidungen(self.conn)
        self.assertTrue(konflikte)
        self.assertTrue(all(k["gleichzeitig"] for k in konflikte))
        self.assertEqual({k["teilnehmer"]["nachname"] for k in konflikte}, {"DK1-0", "DK1-1", "DK1-2", "DK1-3"})

    def test_ueberschneidung_gleicher_hund_in_zwei_einzeldisziplinen_ab_neuer_po(self):
        """Neue PO 6.1 (Prüfung 15.12.2026): zwei Einzeldisziplin-Meldungen desselben Hundes sind zwei
        Teilnehmer-Einträge; ab 01.01.2027 zählt der Hund (db_stamm.gleicher_hund: Chip, sonst Hundeführer + Rufname), bis 2026 weiter
        der Eintrag."""
        tf = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname="Hundbach")
        fs = self._teilnehmer("ED", 1, "Flächensuche", startnummer=2, nachname="hundbach ")  # gleicher Hund
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=3, nachname="Anderer")
        # Beide Starts des Hundes um 09:00 (je Richter ein Block, Hundbach jeweils zuerst).
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        starts = {z["teilnehmer"]["id"]: z["start"].strftime("%H:%M")
                  for r in berechne_zeitplan(self.conn) for z in r["zeilen"]}
        self.assertEqual((starts[tf], starts[fs]), ("09:00", "09:00"))
        for datum, erwartet in (("2026-12-31", 0), ("2027-01-01", 1), ("", 0)):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="HSV", datum=datum)
                konflikte = zeitplan_ueberschneidungen(self.conn)
                self.assertEqual(len(konflikte), erwartet)
                for k in konflikte:
                    self.assertTrue(k["gleichzeitig"])
                    self.assertEqual({k["erste"]["teilnehmer"]["id"], k["zweite"]["teilnehmer"]["id"]}, {tf, fs})
                    self.assertIn(k["teilnehmer"]["id"], {tf, fs})

    def test_ueberschneidung_neue_po_ohne_rufname_bleibt_beim_eintrag(self):
        """Ohne Rufname (Import, Altdaten) ist der Hund nicht erkennbar: auch ab der neuen PO zählt dann der
        Teilnehmer-Eintrag - zwei solche Einträge gelten nicht als derselbe Hund."""
        import datetime

        from db import _ueberschneidungen_in_zeilen

        basis = datetime.datetime(2027, 3, 6, 9, 0)

        def zeile(tid, rufname):
            return {"typ": "pruefung", "eintrag_id": tid, "start": basis, "ende": basis + datetime.timedelta(minutes=10),
                    "teilnehmer": {"id": tid, "nachname": "Muster", "vorname": "Eva", "rufname_hund": rufname}}

        ohne = [(1, [zeile(1, "")]), (2, [zeile(2, None)])]
        # Seit 16.12.2026 (Funktionstest) zählt derselbe Hundeführer gleichzeitig als eigene Überschneidung
        # („hundefuehrer“); als derselbe Hund gelten die beiden Einträge weiterhin nicht.
        self.assertTrue(all(k.get("hundefuehrer") for k in _ueberschneidungen_in_zeilen(ohne, 10, neue_po=True)))
        mit = [(1, [zeile(1, "Fips")]), (2, [zeile(2, " fips")])]
        self.assertEqual(len(_ueberschneidungen_in_zeilen(mit, 10, neue_po=True)), 1)
        self.assertEqual(_ueberschneidungen_in_zeilen(mit, 10), [])  # Standard: alte PO

    def test_ueberschneidung_ab_neuer_po_nach_kennzeichnung(self):
        """Marco 15.12.2026: Gleicher Chip trotz anderer Schreibweise des Namens = derselbe Hund (Überschneidung ab
        2027); verschiedener Chip bei gleichem Hundeführer + Rufname = zwei Hunde; Chip nur bei einem = Name."""
        faelle = (
            ("gleicher Chip, anderer Name", ("Hundbach", "999 000 000 0001"), ("Huntbach", "999-000-000-0001"), 1),
            ("verschiedener Chip", ("Hundbach", "9990000000001"), ("Hundbach", "9990000000002"), 0),
            ("Chip nur bei einem", ("Hundbach", "9990000000001"), ("hundbach", None), 1),
            ("Chip nur bei einem, anderer Name", ("Hundbach", "9990000000001"), ("Huntbach", None), 0),
        )
        for name, (name_a, chip_a), (name_b, chip_b), erwartet in faelle:
            with self.subTest(name):
                for richter in list_zeitplan_richter(self.conn):
                    loesche_zeitplan_richter(self.conn, richter["id"])
                for t in list_teilnehmer(self.conn):
                    delete_teilnehmer(self.conn, t["id"])
                set_veranstaltung(self.conn, verein="HSV", datum="2027-01-01")
                tf = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname=name_a, chip_nr=chip_a)
                fs = self._teilnehmer("ED", 1, "Flächensuche", startnummer=2, nachname=name_b, chip_nr=chip_b)
                for disziplin in ("Trümmerfeld", "Flächensuche"):
                    add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, disziplin, 10)
                # Nur Überschneidungen desselben Hundes zählen hier; derselbe Hundeführer mit zwei Hunden ist
                # seit 16.12.2026 eine eigene Überschneidung („hundefuehrer“, test_zeitplan_hundefuehrer.py).
                def hunde_konflikte():
                    return [k for k in zeitplan_ueberschneidungen(self.conn) if not k.get("hundefuehrer")]

                konflikte = hunde_konflikte()
                self.assertEqual(len(konflikte), erwartet)
                for k in konflikte:
                    self.assertEqual({k["erste"]["teilnehmer"]["id"], k["zweite"]["teilnehmer"]["id"]}, {tf, fs})
                set_veranstaltung(self.conn, verein="HSV", datum="2026-12-31")
                self.assertEqual(hunde_konflikte(), [])

    def test_startversatz_rotiert_die_reihenfolge_im_block(self):
        self._dk_teams(1, 4)
        richter = add_zeitplan_richter(self.conn)
        block = add_zeitplan_pruefungsblock(self.conn, richter, "DK", 1, "Trümmerfeld", 10)
        self.conn.execute("UPDATE zeitplan_eintrag SET startversatz = 2 WHERE id = ?", (block,))
        self.conn.commit()
        namen = [z["teilnehmer"]["nachname"] for z in berechne_zeitplan(self.conn)[0]["zeilen"]]
        self.assertEqual(namen, ["DK1-2", "DK1-3", "DK1-0", "DK1-1"])

    def test_automatische_verteilung_ohne_ueberschneidungen(self):
        # UX-Test 02.10.2026, U2 (Szenario aus dem UX-Test): DK-Teams verschiedener LK plus
        # ED, 1-4 Richter - der Vorschlag darf kein Team gleichzeitig bzw. ohne
        # Mindestabstand an zwei Stellen ansetzen.
        self._dk_teams(1, 4, start=1)
        self._dk_teams(2, 2, start=10)
        self._dk_teams(3, 1, start=20)
        for i, disziplin in enumerate(("Trümmerfeld", "Flächensuche", "Behältnisstrecke") * 3):
            self._teilnehmer("ED", 1 + i % 3, disziplin, startnummer=30 + i, nachname=f"ED{i}")
        for richterzahl in (1, 2, 3, 4):
            with self.subTest(richter=richterzahl):
                for r in list_zeitplan_richter(self.conn):
                    self.conn.execute("DELETE FROM zeitplan_richter WHERE id = ?", (r["id"],))
                self.conn.commit()
                ids = [add_zeitplan_richter(self.conn) for _ in range(richterzahl)]
                automatische_zeitplan_verteilung(self.conn, ids, 10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
                # Jedes Team ist weiterhin vollständig eingeplant (DK = 3 Starts).
                starts = {}
                for spur in berechne_zeitplan(self.conn):
                    for zeile in spur["zeilen"]:
                        if zeile["typ"] == "pruefung" and zeile["teilnehmer"]:
                            starts[zeile["teilnehmer"]["nachname"]] = starts.get(zeile["teilnehmer"]["nachname"], 0) + 1
                self.assertEqual(starts["DK1-0"], 3)
                self.assertEqual(starts["DK3-0"], 3)
                self.assertEqual(starts["ED0"], 1)

    def test_automatische_verteilung_entzerrt_zwei_einzeldisziplinen_eines_hundes_ab_neuer_po(self):
        """Marco 15.12.2026: Ab der neuen PO zieht „Automatisch verteilen…“ auch die beiden
        Einzeldisziplin-Starts eines Hundes auseinander (vorher war der Vorschlag sofort rot)."""
        self._dk_teams(1, 2, start=1)
        for i in range(3):  # drei Hunde mit je zwei Einzeldisziplinen in LK 1
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10 + 2 * i, nachname=f"Doppel{i}")
            self._teilnehmer("ED", 1, "Flächensuche", startnummer=11 + 2 * i, nachname=f"Doppel{i}")
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=30, nachname="Einzeln")

        def wartezeiten():
            return [e["bezeichnung"] for r in list_zeitplan_richter(self.conn)
                    for e in list_zeitplan_eintraege(self.conn, r["id"]) if e["typ"] == "pause"]

        for richterzahl in (1, 2, 3):
            for r in list_zeitplan_richter(self.conn):
                self.conn.execute("DELETE FROM zeitplan_richter WHERE id = ?", (r["id"],))
            self.conn.commit()
            ids = [add_zeitplan_richter(self.conn) for _ in range(richterzahl)]
            with self.subTest(richter=richterzahl, po="neu"):
                set_veranstaltung(self.conn, verein="HSV", datum="2027-01-01")
                automatische_zeitplan_verteilung(self.conn, ids, 10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
                # Jeder Start bleibt eingeplant.
                anzahl = sum(1 for spur in berechne_zeitplan(self.conn) for z in spur["zeilen"]
                             if z["typ"] == "pruefung" and z["teilnehmer"])
                self.assertEqual(anzahl, 2 * 3 + 6 + 1)
                self.assertTrue(set(wartezeiten()) <= {"Wartezeit (DK)", "Wartezeit"})
            with self.subTest(richter=richterzahl, po="bisher"):
                # Bis 2026 bleibt die Verteilung wie bisher: keine Wartezeit für Einzeldisziplinen.
                set_veranstaltung(self.conn, verein="HSV", datum="2026-12-31")
                automatische_zeitplan_verteilung(self.conn, ids, 10)
                self.assertNotIn("Wartezeit", wartezeiten())
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])

    def test_automatische_verteilung_wartezeit_zwischen_zwei_einzeldisziplinen_eines_hundes(self):
        """Ein Hund mit zwei Einzeldisziplinen bei nur einem Richter: die Blöcke liegen direkt
        hintereinander. Ab der neuen PO kommt eine Pause „Wartezeit“ (nicht „Wartezeit (DK)“) für den
        Mindestabstand dazwischen; bis 2026 nicht."""
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname="Doppel")
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=2, nachname="Doppel")
        richter = add_zeitplan_richter(self.conn)
        for datum, erwartet in (("2026-12-31", []), ("2027-01-01", ["Wartezeit"])):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="HSV", datum=datum)
                automatische_zeitplan_verteilung(self.conn, [richter], 10)
                pausen = [e["bezeichnung"] for e in list_zeitplan_eintraege(self.conn, richter) if e["typ"] == "pause"]
                self.assertEqual(pausen, erwartet)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])

    def test_automatische_verteilung_neue_po_ohne_doppelte_hunde_wie_bisher(self):
        """Ohne Hund mit zwei Einzeldisziplinen ändert die neue PO den Vorschlag nicht."""
        self._dk_teams(1, 2, start=1)
        for i, disziplin in enumerate(("Trümmerfeld", "Flächensuche", "Behältnisstrecke") * 2):
            self._teilnehmer("ED", 1 + i % 2, disziplin, startnummer=20 + i, nachname=f"ED{i}")
        ids = [add_zeitplan_richter(self.conn) for _ in range(2)]

        def plan():
            return [[(e["typ"], e["art"], e["stufe"], e["disziplin"], e["startversatz"], e["dauer_minuten"])
                     for e in list_zeitplan_eintraege(self.conn, r)] for r in ids]

        set_veranstaltung(self.conn, verein="HSV", datum="2026-12-31")
        automatische_zeitplan_verteilung(self.conn, ids, 10)
        bisher = plan()
        set_veranstaltung(self.conn, verein="HSV", datum="2027-01-01")
        automatische_zeitplan_verteilung(self.conn, ids, 10)
        self.assertEqual(plan(), bisher)

    def test_automatische_verteilung_einzelnes_dk_team_bei_einem_richter(self):
        # Verifikation U2a: ein einzelnes DK-Team bei nur einem Richter braucht
        # Wartezeiten zwischen seinen drei Starts - ohne Überschneidung.
        self._dk_teams(1, 1)
        for abstand in ("10", "30"):
            with self.subTest(abstand=abstand):
                set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", dk_mindestabstand=abstand)
                for r in list_zeitplan_richter(self.conn):
                    self.conn.execute("DELETE FROM zeitplan_richter WHERE id = ?", (r["id"],))
                self.conn.commit()
                automatische_zeitplan_verteilung(self.conn, [add_zeitplan_richter(self.conn)], 10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])

    def test_pause_nach_markiertem_eintrag_und_bei_allen_richtern(self):
        # UX-Test 02.10.2026, U9: Pause nach dem markierten Eintrag statt am Ende; gleiche
        # Pause bei allen Richtern vor dem ersten Block ab der Uhrzeit (kein Teilen).
        self._dk_teams(1, 3)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10, nachname="E1")
        r1, r2 = add_zeitplan_richter(self.conn), add_zeitplan_richter(self.conn)
        b1 = add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Trümmerfeld", 10)          # 09:30-09:40
        add_zeitplan_pruefungsblock(self.conn, r2, "ED", 1, "Trümmerfeld", 10)          # 09:00-09:10

        pause = add_zeitplan_pause(self.conn, r1, 15, "Kaffee", nach_eintrag_id=b1)
        self.assertEqual([e["id"] for e in list_zeitplan_eintraege(self.conn, r1)][1], pause)

        # UX-Nachtest N3: tatsächliche Startzeit je Richter statt nur der Anzahl.
        self.assertEqual(
            add_zeitplan_pause_bei_allen(self.conn, "09:05", 30, "Mittag"),
            [("Richter 1", "09:30"), ("Richter 2", "09:10")],
        )
        typen_r1 = [e["bezeichnung"] or e["disziplin"] for e in list_zeitplan_eintraege(self.conn, r1)]
        typen_r2 = [e["bezeichnung"] or e["disziplin"] for e in list_zeitplan_eintraege(self.conn, r2)]
        # r1: DK-Block läuft um 09:05 noch -> Mittag direkt danach (vor "Kaffee", der um 09:30 beginnt).
        self.assertEqual(typen_r1, ["Trümmerfeld", "Mittag", "Kaffee", "Trümmerfeld"])
        # r2: einziger Block läuft um 09:05 noch (bis 09:10) -> Mittag direkt danach.
        self.assertEqual(typen_r2, ["Trümmerfeld", "Mittag"])
        self.assertEqual(
            [e["reihenfolge"] for e in list_zeitplan_eintraege(self.conn, r1)], [0, 1, 2, 3]
        )

    def test_pause_bei_allen_laesst_fertige_richter_aus(self):
        """UX-Test 03.11.2026, X1 (Marcos Entscheidung, ersetzt N3): Wer vor der Wunschzeit
        schon fertig ist oder keinen Plan hat, bekommt keine Pause (vorher am Planende)."""
        self._dk_teams(1, 3)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10, nachname="E1")
        r1, r2, r3 = (add_zeitplan_richter(self.conn) for _ in range(3))
        add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
        add_zeitplan_pruefungsblock(self.conn, r2, "ED", 1, "Trümmerfeld", 10)    # 09:00-09:10
        self.assertEqual(
            add_zeitplan_pause_bei_allen(self.conn, "09:20", 15, "Mittag"),
            [("Richter 1", "09:30"), ("Richter 2", None), ("Richter 3", None)],
        )
        self.assertEqual([e["bezeichnung"] for e in list_zeitplan_eintraege(self.conn, r1)], [None, "Mittag"])
        self.assertEqual([e["bezeichnung"] for e in list_zeitplan_eintraege(self.conn, r2)], [None])
        self.assertEqual(list_zeitplan_eintraege(self.conn, r3), [])
        # Genau zum Planende (09:10) ist der Richter auch schon fertig.
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "09:10", 5)[1], ("Richter 2", None))

    def test_feste_pause_ruckt_kurz_vorher_begonnenen_block_dahinter(self):
        """R-B20 (Marco 05.11.2026): Pause „genau“ um 09:35 - der ED-Block hätte erst um 09:30
        begonnen (weniger als 15 Minuten vorher) und rückt hinter die Pause, davor bleibt eine
        Lücke. Wer vorher fertig ist, bekommt weiterhin keine Pause."""
        from db import berechne_zeitplan

        self._dk_teams(1, 3)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10, nachname="E1")
        r1, r2 = add_zeitplan_richter(self.conn), add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Trümmerfeld", 10)    # 09:30-09:40
        add_zeitplan_pruefungsblock(self.conn, r2, "ED", 1, "Trümmerfeld", 10)    # 09:00-09:10
        self.assertEqual(
            add_zeitplan_pause_bei_allen(self.conn, "09:35", 30, "Mittag", fest=True),
            [("Richter 1", "09:35"), ("Richter 2", None)],
        )
        eintraege = list_zeitplan_eintraege(self.conn, r1)
        self.assertEqual([e["bezeichnung"] or e["art"] for e in eintraege], ["DK", "Mittag", "ED"])
        self.assertEqual(eintraege[1]["fest_um"], "09:35")
        zeilen = next(p["zeilen"] for p in berechne_zeitplan(self.conn) if p["richter_id"] == r1)
        zeiten = [(z["typ"], z["start"].strftime("%H:%M"), z["ende"].strftime("%H:%M")) for z in zeilen]
        self.assertEqual(zeiten[3:], [("pause", "09:35", "10:05"), ("pruefung", "10:05", "10:15")])

    def test_feste_pause_vor_dem_ersten_block(self):
        """Durchsicht 28.11.2026 (Mutationstest): Liegt die feste Pause vor dem ersten Block (Position 0), steht sie
        ganz vorn; es wird kein „laufender“ Block gesucht."""
        self._dk_teams(1, 3)
        r1 = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "08:00", 15, "Frühstück", fest=True),
                         [("Richter 1", "09:00")])  # die Pause beginnt frühestens nach dem Planstart
        eintraege = list_zeitplan_eintraege(self.conn, r1)
        self.assertEqual([e["bezeichnung"] or e["art"] for e in eintraege], ["Frühstück", "DK"])
        self.assertEqual(eintraege[0]["fest_um"], "08:00")

    def test_feste_pause_schwelle_genau_15_minuten(self):
        """Durchsicht 28.11.2026 (Mutationstest): Begann der laufende Block genau 15 Minuten vorher, wird er
        nicht verschoben; bei 14 Minuten rückt er hinter die Pause."""
        self._dk_teams(1, 3)
        for i in range(3):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10 + i, nachname=f"E{i}")
        for pause, erwartet in (("09:45", ["DK", "ED", "Mittag"]), ("09:44", ["DK", "Mittag", "ED"])):
            with self.subTest(pause=pause):
                r1 = add_zeitplan_richter(self.conn)
                add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
                add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Trümmerfeld", 10)    # 09:30-10:00
                add_zeitplan_pause_bei_allen(self.conn, pause, 30, "Mittag", fest=True)
                self.assertEqual([e["bezeichnung"] or e["art"] for e in list_zeitplan_eintraege(self.conn, r1)], erwartet)
                loesche_zeitplan_richter(self.conn, r1)

    def test_feste_pause_rueckt_den_ersten_kurz_laufenden_block_hinter_sich(self):
        """Durchsicht 28.11.2026 (Mutationstest): Auch der erste Block (Position 1 der Prüfung) zählt als „laufend“:
        Pause 09:05, Block A begann 09:00 -> A rückt hinter die Pause."""
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname="A")
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=2, nachname="B")
        r1 = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Trümmerfeld", 10)    # 09:00-09:10
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Flächensuche", 10)   # 09:10-09:20
        add_zeitplan_pause_bei_allen(self.conn, "09:05", 5, "Kaffee", fest=True)
        self.assertEqual([e["bezeichnung"] or e["disziplin"] for e in list_zeitplan_eintraege(self.conn, r1)],
                         ["Kaffee", "Trümmerfeld", "Flächensuche"])

    def test_feste_pause_block_endet_genau_zur_pausenzeit(self):
        """Durchsicht 28.11.2026 (Mutationstest): Endet der Block genau zur Pausenzeit, läuft er nicht mehr - die
        Pause folgt ihm, auch wenn er erst 10 Minuten vorher begann."""
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname="A")
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=2, nachname="B")
        r1 = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Trümmerfeld", 10)    # 09:00-09:10
        add_zeitplan_pruefungsblock(self.conn, r1, "ED", 1, "Flächensuche", 10)   # 09:10-09:20
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "09:10", 5, "Kaffee", fest=True),
                         [("Richter 1", "09:10")])
        self.assertEqual([e["bezeichnung"] or e["disziplin"] for e in list_zeitplan_eintraege(self.conn, r1)],
                         ["Trümmerfeld", "Kaffee", "Flächensuche"])

    def test_ueberschneidung_grenzfaelle_abstand_und_leere_bloecke(self):
        """Durchsicht 28.11.2026 (Mutationstest): Start genau Ende + Mindestabstand ist erlaubt, eine Minute früher
        nicht; Start == Ende ist bei Abstand 0 erlaubt, sonst „zu wenig Abstand“, aber nicht „gleichzeitig“; Pausen
        und leere Blöcke (teilnehmer None) zählen nicht."""
        import datetime

        from db import _ueberschneidungen_in_zeilen

        basis = datetime.datetime(2026, 11, 14, 9, 0)

        def zeile(start_min, ende_min, tid=1, typ="pruefung"):
            return {"typ": typ, "teilnehmer": {"id": tid} if typ == "pruefung" else None, "eintrag_id": start_min,
                    "start": basis + datetime.timedelta(minutes=start_min), "ende": basis + datetime.timedelta(minutes=ende_min)}

        def konflikte(zweiter, abstand):
            return _ueberschneidungen_in_zeilen([(1, [zeile(0, 10)]), (2, [zweiter])], abstand)

        self.assertEqual(konflikte(zeile(20, 30), 10), [])                       # genau Ende + 10: frei
        self.assertEqual([k["gleichzeitig"] for k in konflikte(zeile(19, 29), 10)], [False])  # eine Minute zu früh
        self.assertEqual(konflikte(zeile(10, 20), 0), [])                        # Rücken an Rücken, Abstand 0
        self.assertEqual([k["gleichzeitig"] for k in konflikte(zeile(10, 20), 10)], [False])  # Abstand zu klein
        self.assertEqual([k["gleichzeitig"] for k in konflikte(zeile(5, 15), 0)], [True])
        leer = dict(zeile(5, 5), teilnehmer=None)
        self.assertEqual(konflikte(leer, 10), [])
        self.assertEqual(konflikte(zeile(5, 15, typ="pause"), 10), [])

    def test_feste_pausenzeit_nur_wenn_lesbar(self):
        # R-B20 (Verifikation B26): fremde Werte aus einer Datei zählen nicht.
        import datetime

        from db import _pausen_beginn, feste_pausenzeit

        neun = datetime.datetime(1900, 1, 1, 9, 0)
        for wert in ("abc", "25:00", "12:00:00", None, ""):
            with self.subTest(wert=wert):
                self.assertIsNone(feste_pausenzeit({"fest_um": wert}))
                self.assertEqual(_pausen_beginn(neun, {"fest_um": wert}), neun)
        self.assertEqual(feste_pausenzeit({"fest_um": "9:30"}), "09:30")
        self.assertEqual(_pausen_beginn(neun, {"fest_um": "9:30"}).strftime("%H:%M"), "09:30")

    def test_feste_pause_teilt_keinen_laenger_laufenden_block(self):
        """R-B20: Läuft der Block um die Pausenzeit schon 15 Minuten oder länger, folgt die
        Pause direkt nach ihm; ohne „genau“ bleibt alles wie bisher."""
        self._dk_teams(1, 3)
        r1 = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Trümmerfeld", 10)    # 09:00-09:30
        add_zeitplan_pruefungsblock(self.conn, r1, "DK", 1, "Flächensuche", 10)   # 09:30-10:00
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "09:20", 15, "Mittag", fest=True),
                         [("Richter 1", "09:30")])
        self.assertEqual([e["bezeichnung"] or e["disziplin"] for e in list_zeitplan_eintraege(self.conn, r1)],
                         ["Trümmerfeld", "Mittag", "Flächensuche"])
        # Ohne „genau“: auch ein kurz vorher begonnener Block läuft zu Ende (bisheriges Verhalten).
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "09:50", 5, "Kaffee"), [("Richter 1", "10:15")])
        self.assertIsNone(list_zeitplan_eintraege(self.conn, r1)[-1]["fest_um"])

    def test_zeitplan_stand_kommt_vollstaendig_zurueck(self):
        """„Rückgängig“ im Zeitplan (Marco 24.12.2026): Gelöschtes kommt mit derselben ID und allen Spalten zurück,
        Neues verschwindet, Geändertes hat den alten Wert."""
        from db import zeitplan_stand, zeitplan_stand_herstellen

        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14")
        for nr in range(1, 5):
            self._teilnehmer("DK", 1, startnummer=nr)
        anna, bernd = add_zeitplan_richter(self.conn, "Anna"), add_zeitplan_richter(self.conn, "Bernd")
        automatische_zeitplan_verteilung(self.conn, [anna, bernd], 10)
        add_zeitplan_pause_bei_allen(self.conn, "09:15", 20, "Mittag", fest=True)
        vorher = zeitplan_stand(self.conn)
        self.assertTrue(any(e["startversatz"] for e in vorher["eintraege"]))
        self.assertTrue(any(e["fest_um"] for e in vorher["eintraege"]))

        automatische_zeitplan_verteilung(self.conn, [anna, bernd], 25)
        loesche_zeitplan_richter(self.conn, bernd)
        umbenennen_zeitplan_richter(self.conn, anna, "Berta")
        add_zeitplan_pause(self.conn, add_zeitplan_richter(self.conn, "Neu"), 15)
        self.conn.execute("UPDATE veranstaltung SET zeitplan_start = '10:30', dk_mindestabstand = '45' WHERE id = 1")
        self.conn.commit()
        nachher = zeitplan_stand(self.conn)
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, nachher))
        self.assertEqual(zeitplan_stand(self.conn), vorher)
        # Danach vergibt die Datenbank weiter freie IDs.
        self.assertNotIn(add_zeitplan_richter(self.conn, "Danach"), (anna, bernd))

    def test_zeitplan_stand_ueberschreibt_nichts_neueres(self):
        """Steht nicht mehr genau der gemerkte Stand in der Datei, ändert „Rückgängig“ nichts."""
        from db import zeitplan_stand, zeitplan_stand_herstellen

        anna = add_zeitplan_richter(self.conn, "Anna")
        t = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        vorher = zeitplan_stand(self.conn)
        block = add_zeitplan_pruefungsblock(self.conn, anna, "ED", 1, "Trümmerfeld", 10)
        nachher = zeitplan_stand(self.conn)
        aktualisiere_zeitplan_eintrag(self.conn, block, dauer_minuten=11)
        self.assertFalse(zeitplan_stand_herstellen(self.conn, vorher, nachher))
        if hasattr(self.conn, "in_transaction"):
            self.assertFalse(self.conn.in_transaction)  # sonst bliebe die Datei für andere gesperrt
        self.assertEqual(list_zeitplan_eintraege(self.conn, anna)[0]["dauer_minuten"], 11)
        aktualisiere_zeitplan_eintrag(self.conn, block, dauer_minuten=10)
        setze_keine_teilnahme(self.conn, t, True)  # andere Starts: die alten Zeiten gäbe es nicht mehr
        self.assertFalse(zeitplan_stand_herstellen(self.conn, vorher, nachher))
        setze_keine_teilnahme(self.conn, t, False)
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, nachher))
        self.assertEqual(list_zeitplan_eintraege(self.conn, anna), [])

    def _feste_pause_im_plan(self):
        """Anna 09:00-09:30 DK Trümmer, 09:30-10:00 DK Fläche, 10:00-10:30 DK Behältnis, Pause fest um 09:30."""
        if not list_teilnehmer(self.conn):
            self._dk_teams(1, 3)
        anna = add_zeitplan_richter(self.conn, "Anna")
        for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            add_zeitplan_pruefungsblock(self.conn, anna, "DK", 1, disziplin, 10)
        add_zeitplan_pause_bei_allen(self.conn, "09:30", 15, "Mittag", fest=True)
        return anna, next(e["id"] for e in list_zeitplan_eintraege(self.conn, anna) if e["typ"] == "pause")

    def test_feste_pause_bekommt_eine_andere_uhrzeit(self):
        """Marco 24.12.2026 (Frage 5): Die Pause landet da, wo sie beim Anlegen um diese Uhrzeit läge."""
        from db import aendere_feste_pause

        for uhrzeit, beginn, stelle in (("10:00", "10:00", 2), ("9:5", "09:05", 0), ("09:20", "09:30", 1),
                                        ("10:10", "10:10", 2), ("08:00", "09:00", 0)):
            with self.subTest(uhrzeit=uhrzeit):
                anna, pause = self._feste_pause_im_plan()
                self.assertEqual(aendere_feste_pause(self.conn, pause, uhrzeit, 20, "Essen"), beginn)
                eintraege = list_zeitplan_eintraege(self.conn, anna)
                self.assertEqual([e["id"] for e in eintraege].index(pause), stelle)
                self.assertEqual([e["reihenfolge"] for e in eintraege], [0, 1, 2, 3])
                self.assertEqual((eintraege[stelle]["dauer_minuten"], eintraege[stelle]["bezeichnung"]), (20, "Essen"))
                # Dasselbe Ergebnis wie neu angelegt:
                neu = [(e["typ"], e["disziplin"], e["fest_um"], e["dauer_minuten"]) for e in eintraege]
                loesche_zeitplan_eintrag(self.conn, pause)
                add_zeitplan_pause_bei_allen(self.conn, uhrzeit, 20, "Essen", fest=True)
                self.assertEqual([(e["typ"], e["disziplin"], e["fest_um"], e["dauer_minuten"])
                                  for e in list_zeitplan_eintraege(self.conn, anna)], neu)
                loesche_zeitplan_richter(self.conn, anna)

    def test_feste_pause_nach_dem_letzten_block_behaelt_ihre_uhrzeit(self):
        from db import aendere_feste_pause

        anna, pause = self._feste_pause_im_plan()
        self.assertIsNone(aendere_feste_pause(self.conn, pause, "15:00", 20, "Essen"))
        eintraege = list_zeitplan_eintraege(self.conn, anna)
        self.assertEqual((eintraege[1]["id"], eintraege[1]["fest_um"], eintraege[1]["dauer_minuten"]),
                         (pause, "09:30", 20))

    def _pausen_plan(self, teams: int, dauer: int, start: str = "09:00", fest: str | None = None, minuten: int = 45):
        """Anna: ED Trümmer LK 1 ab `start`, danach ED Fläche mit zwei Teams; dazu ggf. eine feste Pause."""
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", zeitplan_start=start)
        for t in list_teilnehmer(self.conn):
            delete_teilnehmer(self.conn, t["id"])
        for i in range(teams):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=i + 1, nachname=f"T{i + 1}")
        for i in range(2):
            self._teilnehmer("ED", 1, "Flächensuche", startnummer=100 + i, nachname=f"F{i + 1}")
        anna = add_zeitplan_richter(self.conn, "Anna")
        ids = [add_zeitplan_pruefungsblock(self.conn, anna, "ED", 1, disziplin, dauer)
               for disziplin in ("Trümmerfeld", "Flächensuche")]
        if fest:
            add_zeitplan_pause_bei_allen(self.conn, fest, minuten, "Mittag", fest=True)
        return anna, ids

    def _zeilen(self):
        """Der Plan als kurze Zeilen: „09:00 T1“, „12:00 Pause“, erstes Team nach einer Unterbrechung mit „+“."""
        return [z["start"].strftime("%H:%M ") + ("Pause" if z["typ"] == "pause" else z["teilnehmer"]["nachname"])
                + ("+" if z.get("fortsetzung") else "")
                for spur in berechne_zeitplan(self.conn) for z in spur["zeilen"]]

    def test_feste_pause_unterbricht_den_laufenden_block_zwischen_zwei_teams(self):
        """Marco 25.12.2026: sein Beispiel, Trümmer von 11:20 bis 13:00, Pause um 12:00. Gespeichert bleibt ein Block."""
        from db import pausen_vorschau, zeitplan_stand, zeitplan_stand_herstellen

        _anna, (block, _flaeche) = self._pausen_plan(5, 20, "11:20")
        vorher = zeitplan_stand(self.conn)
        vorschau = pausen_vorschau(self.conn, "12:00", True)
        add_zeitplan_pause_bei_allen(self.conn, "12:00", 45, "Mittag", fest=True)
        self.assertEqual(self._zeilen(), ["11:20 T1", "11:40 T2", "12:00 Pause", "12:45 T3+", "13:05 T4", "13:25 T5",
                                          "13:45 F1", "14:05 F2"])
        self.assertEqual((vorschau[0]["beginn"], vorschau[0]["unterbricht"]["id"], vorschau[0]["davor"]),
                         ("12:00", block, None))
        bloecke = berechne_zeitplan_bloecke(self.conn)[0]["bloecke"]
        self.assertEqual([(b["start"].strftime("%H:%M"), b["ende"].strftime("%H:%M"), b["unterbricht"] is not None)
                          for b in bloecke], [("11:20", "13:45", False), ("12:00", "12:45", True), ("13:45", "14:25", False)])
        self.assertTrue(all(g["eingeplant"] and len(g["bloecke"]) == 1 for g in zeitplan_gruppen_status(self.conn)))
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, zeitplan_stand(self.conn)))
        self.assertEqual(zeitplan_stand(self.conn), vorher)

    def test_grenzen_der_unterbrechung(self):
        """Erste Teamgrenze zur Wunschzeit oder danach; davor und danach mindestens 15 Minuten, sonst wie bisher."""
        for teams, dauer, wunsch, pause, danach in (
                (6, 10, "09:25", "09:30", "T4+"),   # nie mitten im Team
                (6, 10, "09:15", "09:20", "T3+"),
                (6, 10, "09:14", "09:14", "T1"),   # erst 14 Minuten gelaufen: ganz nach die Pause
                (4, 10, "09:20", "09:20", "T3+"),   # danach bleiben genau 20 Minuten
                (4, 10, "09:25", "09:40", "F1"),    # danach blieben nur 10 Minuten
                (4, 15, "09:45", "09:45", "T4+"),   # genau 15 Minuten danach
                (4, 14, "09:42", "09:56", "F1"),    # 14 Minuten danach
                (2, 60, "09:01", "09:01", "T1"),
                (2, 60, "09:20", "10:00", "T2+"),
                (1, 90, "09:45", "10:30", "F1")):   # ein Team wird nie geteilt
            with self.subTest(teams=teams, dauer=dauer, wunsch=wunsch):
                anna, _ids = self._pausen_plan(teams, dauer, fest=wunsch)
                zeilen = self._zeilen()
                loesche_zeitplan_richter(self.conn, anna)
                stelle = next(i for i, z in enumerate(zeilen) if z.endswith("Pause"))
                self.assertEqual((zeilen[stelle][:5], zeilen[stelle + 1][6:]), (pause, danach))
                self.assertEqual(len(zeilen), teams + 3)

    def test_lose_und_fruehere_feste_pausen_unterbrechen_nicht(self):
        """Eine lose Pause teilt nie. Eine feste aus einer älteren Programmversion behält ihr Verhalten, bis sie
        geändert wird."""
        from db import aendere_feste_pause, loese_feste_pause

        danach = ["09:00 T1", "09:20 T2", "09:40 T3", "10:00 T4", "10:20 Pause", "11:05 F1", "11:25 F2"]
        mitten = ["09:00 T1", "09:20 T2", "09:40 Pause", "10:25 T3+", "10:45 T4", "11:05 F1", "11:25 F2"]
        anna, _ids = self._pausen_plan(4, 20)
        add_zeitplan_pause_bei_allen(self.conn, "09:40", 45, "Mittag")
        self.assertEqual(self._zeilen(), danach)
        loesche_zeitplan_richter(self.conn, anna)

        anna, _ids = self._pausen_plan(4, 20, fest="09:40")
        self.assertEqual(self._zeilen(), mitten)
        self.conn.execute("UPDATE zeitplan_eintrag SET teilt_block = NULL")  # wie aus Version 1.0.66
        self.conn.commit()
        self.assertEqual(self._zeilen(), danach)
        pause = next(e["id"] for e in list_zeitplan_eintraege(self.conn, anna) if e["typ"] == "pause")
        aktualisiere_zeitplan_eintrag(self.conn, pause, dauer_minuten=45)
        self.assertEqual(self._zeilen(), danach)
        self.assertEqual(aendere_feste_pause(self.conn, pause, "09:40", 45, "Mittag"), "09:40")
        self.assertEqual(self._zeilen(), mitten)
        loese_feste_pause(self.conn, pause, 45, "Mittag")
        self.assertEqual(self._zeilen(), danach)

    def test_unterbrochener_block_und_pause_verschieben(self):
        """Der Block wandert samt Pause; die Pause selbst rückt vor den Block bzw. dahinter und unterbricht dann nicht."""
        anna, (block, flaeche) = self._pausen_plan(4, 20, fest="09:40")
        pause = next(e["id"] for e in list_zeitplan_eintraege(self.conn, anna) if e["typ"] == "pause")

        def ids():
            return [e["id"] for e in list_zeitplan_eintraege(self.conn, anna)]

        verschiebe_zeitplan_eintrag(self.conn, block, -1)  # steht schon oben
        self.assertEqual(ids(), [block, pause, flaeche])
        verschiebe_zeitplan_eintrag(self.conn, block, 1)
        self.assertEqual(ids(), [flaeche, pause, block])  # die Pause bleibt um 09:40
        verschiebe_zeitplan_eintrag(self.conn, block, -1)
        self.assertEqual(ids(), [flaeche, block, pause])  # über die Pause gerückt, das ist gewollt
        verschiebe_zeitplan_eintrag(self.conn, block, -1)
        self.assertEqual(ids(), [block, pause, flaeche])
        self.assertEqual(self._zeilen()[2:4], ["09:40 Pause", "10:25 T3+"])
        weitere = add_zeitplan_pause(self.conn, anna, 5, "Kaffee", nach_eintrag_id=block)
        self.assertEqual(ids(), [block, pause, weitere, flaeche])  # nach dem ganzen Block
        loesche_zeitplan_eintrag(self.conn, weitere)
        verschiebe_zeitplan_eintrag(self.conn, pause, 1)
        self.assertEqual(self._zeilen()[2:6], ["09:40 T3", "10:00 T4", "10:20 Pause", "11:05 F1"])
        verschiebe_zeitplan_eintrag(self.conn, pause, -1)
        self.assertEqual(self._zeilen()[:2], ["09:40 Pause", "10:25 T1"])

    def test_zwei_feste_pausen_in_einem_block(self):
        self._pausen_plan(8, 20, fest="09:40", minuten=20)
        add_zeitplan_pause_bei_allen(self.conn, "10:50", 15, "Kaffee", fest=True)
        self.assertEqual(self._zeilen(), [
            "09:00 T1", "09:20 T2", "09:40 Pause", "10:00 T3+", "10:20 T4", "10:40 T5", "11:00 Pause", "11:15 T6+",
            "11:35 T7", "11:55 T8", "12:15 F1", "12:35 F2"])

    def test_unterbrechung_nach_spaeterer_startzeit(self):
        """Mutationstest 25.12.2026: Beginnt der Plan später, laufen vor der Pause trotzdem mindestens 15 Minuten; ein
        Block, der erst zur Pausenzeit beginnt, wird nicht mehr unterbrochen."""
        self._pausen_plan(12, 5, fest="09:30")
        for start, pause, danach in (("09:20", "09:35 Pause", "10:20 T4+"), ("09:30", "10:30 Pause", "11:15 F1")):
            with self.subTest(start=start):
                set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", zeitplan_start=start)
                zeilen = self._zeilen()
                stelle = zeilen.index(pause)
                self.assertEqual(zeilen[stelle + 1], danach)

    def test_zweite_pause_waehrend_der_ersten_schliesst_direkt_an(self):
        """Mutationstest 25.12.2026: kein Team zwischen zwei Pausen, wenn die zweite schon fällig ist."""
        self._pausen_plan(12, 10, fest="09:30")
        add_zeitplan_pause_bei_allen(self.conn, "10:00", 10, "Kaffee", fest=True)
        self.assertEqual(self._zeilen()[2:6], ["09:20 T3", "09:30 Pause", "10:15 Pause", "10:25 T4+"])

    def test_plan_endet_mit_dem_unterbrochenen_block(self):
        """Mutationstest 25.12.2026: Der letzte Eintrag ist die Pause im Block, der Plan endet aber erst mit ihm."""
        _anna, (_block, flaeche) = self._pausen_plan(6, 10, fest="09:30", minuten=60)
        loesche_zeitplan_eintrag(self.conn, flaeche)
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "10:45", 15, "Kaffee", fest=True), [("Anna", "11:00")])

    def test_verschobener_block_macht_die_pause_nicht_spaeter(self):
        """Mutationstest 25.12.2026: Neu eingeordnet begänne die Pause erst um 10:10, also bleibt sie stehen."""
        _anna, (block, _flaeche) = self._pausen_plan(5, 10, fest="10:00")
        verschiebe_zeitplan_eintrag(self.conn, block, 1)
        verschiebe_zeitplan_eintrag(self.conn, block, 1)
        self.assertEqual(self._zeilen()[:3], ["10:00 Pause", "10:45 F1", "10:55 F2"])

    def _umzug_plan(self):
        """Anna: DK Trümmer 09:00-09:20, Pause 09:20-09:40, ED Fläche 09:40-09:50. Bernd: ED Trümmer 09:00-09:30,
        ED Behältnis 09:30-10:00. Clara: nichts. Liefert Richter und Einträge nach Namen."""
        self._dk_teams(1, 2)
        for i in range(3):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10 + i, nachname=f"T{i}")
            self._teilnehmer("ED", 1, "Behältnisstrecke", startnummer=20 + i, nachname=f"B{i}")
        self._teilnehmer("ED", 1, "Flächensuche", startnummer=30, nachname="F")
        r = {name: add_zeitplan_richter(self.conn, name) for name in ("Anna", "Bernd", "Clara")}
        e = {"dk": add_zeitplan_pruefungsblock(self.conn, r["Anna"], "DK", 1, "Trümmerfeld", 10),
             "pause": add_zeitplan_pause(self.conn, r["Anna"], 20, "Kaffee"),
             "flaeche": add_zeitplan_pruefungsblock(self.conn, r["Anna"], "ED", 1, "Flächensuche", 10),
             "truemmer": add_zeitplan_pruefungsblock(self.conn, r["Bernd"], "ED", 1, "Trümmerfeld", 10),
             "behaeltnis": add_zeitplan_pruefungsblock(self.conn, r["Bernd"], "ED", 1, "Behältnisstrecke", 10)}
        return r, e

    def _spur(self, richter_id):
        eintraege = list_zeitplan_eintraege(self.conn, richter_id)
        self.assertEqual([e["reihenfolge"] for e in eintraege], list(range(len(eintraege))))
        return [e["id"] for e in eintraege]

    def test_eintrag_zu_anderem_richter_an_bestimmte_stelle(self):
        """Marco 24.12.2026: ein Schritt, beide Spalten danach lückenlos gezählt."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        r, e = self._umzug_plan()
        self.assertEqual(zu_richter(self.conn, e["pause"], r["Bernd"], vor_eintrag_id=e["behaeltnis"]), "09:30")
        self.assertEqual(self._spur(r["Anna"]), [e["dk"], e["flaeche"]])
        self.assertEqual(self._spur(r["Bernd"]), [e["truemmer"], e["pause"], e["behaeltnis"]])
        self.assertEqual(zu_richter(self.conn, e["dk"], r["Bernd"]), "10:20")  # ohne Angabe ans Ende
        self.assertEqual(self._spur(r["Bernd"]), [e["truemmer"], e["pause"], e["behaeltnis"], e["dk"]])
        self.assertEqual(zu_richter(self.conn, e["truemmer"], r["Clara"]), "09:00")  # leere Spalte
        self.assertEqual(self._spur(r["Clara"]), [e["truemmer"]])
        pause = next(z for z in list_zeitplan_eintraege(self.conn, r["Bernd"]) if z["id"] == e["pause"])
        self.assertEqual((pause["dauer_minuten"], pause["bezeichnung"], pause["fest_um"]), (20, "Kaffee", None))

    def test_eintrag_zu_anderem_richter_an_die_bisherige_uhrzeit(self):
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        r, e = self._umzug_plan()
        # Fläche bisher 09:40: bei Bernd ginge 09:00, 09:30 oder 10:00; am nächsten liegt 09:30.
        self.assertEqual(zu_richter(self.conn, e["flaeche"], r["Bernd"], nach_uhrzeit=True), "09:30")
        self.assertEqual(self._spur(r["Bernd"]), [e["truemmer"], e["flaeche"], e["behaeltnis"]])
        self.assertEqual(zu_richter(self.conn, e["dk"], r["Bernd"], nach_uhrzeit=True), "09:00")
        self.assertEqual(self._spur(r["Bernd"]), [e["dk"], e["truemmer"], e["flaeche"], e["behaeltnis"]])

    def test_eintrag_zu_anderem_richter_weicht_ueberschneidungen_aus(self):
        """Gäbe die bisherige Uhrzeit eine neue Überschneidung, zählt die nächste Stelle ohne, sonst das Ende."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        self._dk_teams(1, 2)
        for nr in (10, 11):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=nr, nachname=f"T{nr}")
        anna, bernd, clara = (add_zeitplan_richter(self.conn, n) for n in ("Anna", "Bernd", "Clara"))
        dk_a = add_zeitplan_pruefungsblock(self.conn, anna, "DK", 1, "Trümmerfeld", 10)  # 09:00-09:20
        lange = add_zeitplan_pause(self.conn, bernd, 40, "Pause")
        ed = add_zeitplan_pruefungsblock(self.conn, bernd, "ED", 1, "Trümmerfeld", 10)  # 09:40-10:00
        dk_c = add_zeitplan_pruefungsblock(self.conn, clara, "DK", 1, "Flächensuche", 10)  # 09:00-09:20, stößt an
        vorher = len(zeitplan_ueberschneidungen(self.conn))
        self.assertGreater(vorher, 0)
        self.assertEqual(zu_richter(self.conn, dk_c, bernd, nach_uhrzeit=True), "09:40")
        self.assertEqual(self._spur(bernd), [lange, dk_c, ed])
        self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
        # Jetzt ist nirgends Platz ohne Überschneidung: ans Ende.
        loesche_zeitplan_eintrag(self.conn, lange)
        loesche_zeitplan_eintrag(self.conn, ed)
        self.assertTrue(zeitplan_ueberschneidungen(self.conn))
        aktualisiere_zeitplan_eintrag(self.conn, dk_a, dauer_minuten=100)
        zusatz = add_zeitplan_pruefungsblock(self.conn, clara, "ED", 1, "Trümmerfeld", 10)
        self.assertEqual(zu_richter(self.conn, dk_c, clara, nach_uhrzeit=True), "09:20")
        self.assertEqual(self._spur(clara), [zusatz, dk_c])

    def test_feste_pause_zu_anderem_richter_behaelt_ihre_uhrzeit(self):
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        anna, pause = self._feste_pause_im_plan()  # Pause fest um 09:30
        bernd, clara = add_zeitplan_richter(self.conn, "Bernd"), add_zeitplan_richter(self.conn, "Clara")
        for i in range(2):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10 + i, nachname=f"T{i}")
            self._teilnehmer("ED", 1, "Behältnisstrecke", startnummer=20 + i, nachname=f"B{i}")
        a = add_zeitplan_pruefungsblock(self.conn, bernd, "ED", 1, "Trümmerfeld", 10)  # 09:00-09:20
        b = add_zeitplan_pruefungsblock(self.conn, bernd, "ED", 1, "Behältnisstrecke", 10)  # erst 10 Minuten im Gang
        self.assertEqual(zu_richter(self.conn, pause, bernd, nach_uhrzeit=True), "09:30")
        self.assertEqual(self._spur(bernd), [a, pause, b])
        self.assertEqual(zu_richter(self.conn, pause, clara, nach_uhrzeit=True), "09:30")  # nichts im Plan
        self.assertEqual(self._spur(clara), [pause])

    def _umzug_vor_feste_pause(self, dauer_umziehend):
        """Karin: 09:00 Trümmer, 11:00 Behältnis bis 12:00, dann die feste Pause und Fläche LK 2. Bernds Fläche LK 1
        (09:00) zieht zu ihr um."""
        for nr, (stufe, disziplin) in enumerate(((1, "Trümmerfeld"), (1, "Behältnisstrecke"), (2, "Flächensuche"),
                                                 (1, "Flächensuche")), start=1):
            self._teilnehmer("ED", stufe, disziplin, startnummer=nr, nachname=f"T{nr}")
        bernd, karin = add_zeitplan_richter(self.conn, "Bernd"), add_zeitplan_richter(self.conn, "Karin")
        zieht_um = add_zeitplan_pruefungsblock(self.conn, bernd, "ED", 1, "Flächensuche", dauer_umziehend)
        a = add_zeitplan_pruefungsblock(self.conn, karin, "ED", 1, "Trümmerfeld", 120)
        b = add_zeitplan_pruefungsblock(self.conn, karin, "ED", 1, "Behältnisstrecke", 60)
        c = add_zeitplan_pruefungsblock(self.conn, karin, "ED", 2, "Flächensuche", 30)
        add_zeitplan_pause_bei_allen(self.conn, "12:00", 45, "Mittagspause", fest=True)
        pause = next(e["id"] for e in list_zeitplan_eintraege(self.conn, karin) if e["typ"] == "pause")
        self.assertEqual(self._spur(karin), [a, b, pause, c])
        return karin, zieht_um, a, b, pause, c

    def _beginn(self, richter_id, eintrag_id):
        return next(b["start"].strftime("%H:%M") for s in berechne_zeitplan_bloecke(self.conn)
                    for b in s["bloecke"] if s["richter_id"] == richter_id and b["id"] == eintrag_id)

    def test_umzug_haelt_die_feste_pause_des_anderen_richters(self):
        """UX-Test 12/2026, S3: Nach „Zu …“ rutschte die feste Mittagspause nach hinten, obwohl der Block davor erst
        zur Pausenzeit begann."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        karin, zieht_um, a, b, pause, c = self._umzug_vor_feste_pause(50)  # b begänne um 11:50
        self.assertEqual(zu_richter(self.conn, zieht_um, karin, nach_uhrzeit=True), "09:00")
        self.assertEqual(self._spur(karin), [zieht_um, a, pause, b, c])
        self.assertEqual(self._beginn(karin, pause), "12:00")

    def test_umzug_hin_und_zurueck_ergibt_wieder_denselben_plan(self):
        """„Zu Karin“ und wieder zurück: Vor der festen Pause blieb sonst eine Stunde Lücke, der Block davor stand
        danach dahinter."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        karin, zieht_um, a, b, pause, c = self._umzug_vor_feste_pause(120)  # b begänne um 13:00
        bernd = next(r["id"] for r in list_zeitplan_richter(self.conn) if r["name"] == "Bernd")
        zu_richter(self.conn, zieht_um, karin, nach_uhrzeit=True)
        self.assertLess(self._spur(karin).index(pause), self._spur(karin).index(b))
        zu_richter(self.conn, zieht_um, bernd, nach_uhrzeit=True)
        self.assertEqual(self._spur(karin), [a, b, pause, c])
        self.assertEqual(self._beginn(karin, pause), "12:00")

    def test_umzug_weg_verschiebt_die_feste_pause_des_abgebenden_nicht(self):
        """Gibt Karin den Block vor der Mittagspause ab, bleibt ihre Pause um 12:00 und der Nachmittag, wie er ist: Der
        Block danach liefe sonst über die Pausenzeit (90 Min.) oder die Pause stünde nach Lücke am Ende (30 Min.)."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        karin, _zieht_um, a, b, pause, c = self._umzug_vor_feste_pause(20)
        bernd = next(r["id"] for r in list_zeitplan_richter(self.conn) if r["name"] == "Bernd")
        for dauer in (90, 30):
            with self.subTest(dauer=dauer):
                self.conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = ? WHERE id = ?", (dauer, c))
                zu_richter(self.conn, b, bernd, nach_uhrzeit=True)
                self.assertEqual(self._spur(karin), [a, pause, c])
                self.assertEqual((self._beginn(karin, pause), self._beginn(karin, c)), ("12:00", "12:45"))
                zu_richter(self.conn, b, karin, pause)

    def test_umzug_weg_laesst_eine_gewollte_luecke_vor_der_festen_pause(self):
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        karin, _zieht_um, a, b, pause, c = self._umzug_vor_feste_pause(20)
        bernd = next(r["id"] for r in list_zeitplan_richter(self.conn) if r["name"] == "Bernd")
        verschiebe_zeitplan_eintrag(self.conn, pause, -1)  # von Hand: Pause vor b, davor eine Stunde frei
        zu_richter(self.conn, a, bernd, nach_uhrzeit=True)
        self.assertEqual(self._spur(karin), [pause, b, c])

    def test_umzug_teilt_keinen_laenger_laufenden_block(self):
        """Marco 05.11.2026: Läuft davor ein Block schon 15 Minuten oder länger, folgt die Pause direkt nach ihm."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter

        karin, zieht_um, a, b, pause, c = self._umzug_vor_feste_pause(20)  # b läuft 11:20-12:20
        self.assertEqual(zu_richter(self.conn, zieht_um, karin, nach_uhrzeit=True), "09:00")
        self.assertEqual(self._spur(karin), [zieht_um, a, b, pause, c])
        self.assertEqual(self._beginn(karin, pause), "12:20")

    def test_eintrag_zu_anderem_richter_inzwischen_geloescht(self):
        """Zweites Programmfenster: Fehlt Eintrag, Richter oder Zielstelle, ändert sich nichts."""
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter
        from db import zeitplan_stand

        r, e = self._umzug_plan()
        loesche_zeitplan_richter(self.conn, r["Clara"])
        weg = add_zeitplan_pause(self.conn, r["Bernd"], 5, "weg")
        loesche_zeitplan_eintrag(self.conn, weg)
        vorher = zeitplan_stand(self.conn)
        for eintrag, richter, vor in ((e["dk"], r["Clara"], None), (weg, r["Bernd"], None), (e["dk"], r["Bernd"], weg),
                                      (e["dk"], r["Bernd"], e["pause"]), (e["dk"], r["Anna"], None)):
            for nach_uhrzeit in (False, True):
                self.assertIsNone(zu_richter(self.conn, eintrag, richter, vor, nach_uhrzeit))
        self.assertEqual(zeitplan_stand(self.conn), vorher)
        self.assertFalse(getattr(self.conn, "in_transaction", False))

    def test_eintrag_zu_anderem_richter_fehler_mittendrin(self):
        from db import verschiebe_zeitplan_eintrag_zu_richter as zu_richter
        from db import zeitplan_stand

        r, e = self._umzug_plan()
        vorher, echte = zeitplan_stand(self.conn), self.conn

        class _ViertesUpdateScheitert:
            updates = 0

            def execute(self, sql, *args):
                if sql.lstrip().upper().startswith("UPDATE"):
                    self.updates += 1
                    if self.updates == 4:
                        raise sqlite3.OperationalError("disk I/O error")
                return echte.execute(sql, *args)

            def __getattr__(self, name):
                return getattr(echte, name)

        with self.assertRaises(sqlite3.OperationalError):
            zu_richter(_ViertesUpdateScheitert(), e["dk"], r["Bernd"])
        self.assertEqual(zeitplan_stand(self.conn), vorher)

    def test_pausen_zur_uhrzeit(self):
        """UX-Test 12/2026: Eine vorhandene Pause zur selben Uhrzeit oder direkt daneben wird erkannt."""
        from db import WARTEZEIT_BEZEICHNUNG, pausen_zur_uhrzeit

        anna, pause = self._feste_pause_im_plan()  # 09:00 Block, 09:30 Pause, 09:45 Block, 10:15 Block
        add_zeitplan_richter(self.conn, "Bernd")
        for uhrzeit, fest in (("09:30", True), ("9:30", False), ("09:20", False), ("09:45", False)):
            self.assertEqual([(p["id"], p["richter_name"]) for p in pausen_zur_uhrzeit(self.conn, uhrzeit, fest)],
                             [(pause, "Anna")], uhrzeit)
        self.assertEqual(pausen_zur_uhrzeit(self.conn, "10:10", False), [])
        self.assertEqual(add_zeitplan_pause_bei_allen(self.conn, "09:30", 15, "Mittag", ohne_richter={anna}),
                         [("Bernd", None)])
        aktualisiere_zeitplan_eintrag(self.conn, pause, dauer_minuten=15, bezeichnung=WARTEZEIT_BEZEICHNUNG)
        self.conn.execute("UPDATE zeitplan_eintrag SET fest_um = NULL WHERE id = ?", (pause,))
        self.conn.commit()
        self.assertEqual(pausen_zur_uhrzeit(self.conn, "09:30", True), [])

    def test_feste_pause_loesen(self):
        from db import loese_feste_pause

        anna, pause = self._feste_pause_im_plan()
        stelle = zeitplan_eintrag(self.conn, pause)["reihenfolge"]
        loese_feste_pause(self.conn, pause, 25, "Kaffee")
        eintrag = zeitplan_eintrag(self.conn, pause)
        self.assertEqual((eintrag["fest_um"], eintrag["dauer_minuten"], eintrag["bezeichnung"], eintrag["reihenfolge"]),
                         (None, 25, "Kaffee", stelle))

    def test_doppelt_eingeplante_pruefung(self):
        """UX-Test 12/2026: zwei Blöcke für dieselbe Prüfung; der Dreikampf je Disziplin ist keine Doppelung."""
        from db import doppelt_eingeplante_pruefungen

        self.assertEqual(doppelt_eingeplante_pruefungen(self.conn), [])
        self._dk_teams(1, 2)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=10)
        anna, bernd = add_zeitplan_richter(self.conn, "Anna"), add_zeitplan_richter(self.conn, "Bernd")
        for i, disziplin in enumerate(("Trümmerfeld", "Flächensuche", "Behältnisstrecke")):
            add_zeitplan_pruefungsblock(self.conn, (anna, bernd)[i % 2], "DK", 1, disziplin, 10)
        add_zeitplan_pruefungsblock(self.conn, anna, "ED", 1, "Trümmerfeld", 10)
        self.assertTrue(all(len(g["bloecke"]) == 1 for g in zeitplan_gruppen_status(self.conn)))
        add_zeitplan_pruefungsblock(self.conn, bernd, "ED", 1, "Trümmerfeld", 10)
        doppelt = [g for g in zeitplan_gruppen_status(self.conn) if len(g["bloecke"]) > 1]
        self.assertEqual([(g["art"], [b["richter_name"] for b in g["bloecke"]]) for g in doppelt],
                         [("ED", ["Anna", "Bernd"])])
        self.assertEqual(doppelt_eingeplante_pruefungen(self.conn),
                         [{"bezeichnung": "Trümmer LK 1", "richter": ["Anna", "Bernd"]}])

    def test_gleiche_richternamen(self):
        """Marco 24.12.2026 (Frage 8): Groß-/Kleinschreibung und Leerzeichen sind kein Unterschied."""
        from db import gleiche_richter_satz, gleiche_richternamen

        self.assertEqual(gleiche_richternamen(["Anna Muster", " anna  MUSTER ", "AnnaMuster", "Bernd"]), ["Anna Muster"])
        self.assertEqual(gleiche_richternamen(["Straße", "STRASSE", "Müller", "Mu\u0308ller"]), ["Straße", "Müller"])
        self.assertEqual(gleiche_richternamen(["", None, "  ", "Anna", "Anne", "Muller", "Müller"]), [])
        self.assertEqual(gleiche_richter_satz(["Anna", "anna"]), "Mehrere Richter haben denselben Namen: „Anna“.")
        self.assertEqual(gleiche_richter_satz(["Anna"]), "")

    def test_automatischer_richtername_ist_frei(self):
        """Nach dem Löschen von „Richter 1“ hieß der nächste neue ebenfalls „Richter 2“."""
        r1 = add_zeitplan_richter(self.conn)
        add_zeitplan_richter(self.conn)
        loesche_zeitplan_richter(self.conn, r1)
        add_zeitplan_richter(self.conn)
        self.assertEqual([r["name"] for r in list_zeitplan_richter(self.conn)], ["Richter 2", "Richter 3"])

    def test_zeitplan_schaeden_ohne_schaden(self):
        """Alles, was das Programm selbst speichert, ist lesbar; auch in PostgreSQL."""
        from db import zeitplan_schaeden

        self.assertEqual(zeitplan_schaeden(self.conn), ([], []))
        anna, _pause = self._feste_pause_im_plan()
        automatische_zeitplan_verteilung(self.conn, [anna, add_zeitplan_richter(self.conn)], 240)
        self.assertEqual(zeitplan_schaeden(self.conn), ([], []))

    def test_zeitplan_schaeden_nennt_die_stelle(self):
        """Marco 24.12.2026 (Frage 44): Was nicht lesbar ist, steht mit Fundstelle da; alles Übrige lässt sich rechnen."""
        from db import berechne_zeitplan, zeitplan_schaeden

        if not hasattr(self.conn, "backup"):
            self.skipTest("PostgreSQL prüft die Spaltentypen selbst")
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14")
        self._feste_pause_im_plan()
        self.conn.execute("PRAGMA ignore_check_constraints = ON")
        faelle = (
            ("UPDATE zeitplan_eintrag SET startversatz = 'abc' WHERE id = 2", 0, "Bei „Anna“, Eintrag 3: das zuerst startende Team"),
            ("UPDATE zeitplan_eintrag SET bezeichnung = X'FF' WHERE typ = 'pause'", 0, "Eintrag 2: die Bezeichnung"),
            ("UPDATE zeitplan_eintrag SET bezeichnung = CAST(X'FF' AS TEXT) WHERE typ = 'pause'", 0, "unlesbare Zeichen"),
            ("UPDATE zeitplan_eintrag SET dauer_minuten = 9000000000000 WHERE id = 1", 0, "Eintrag 1: die Dauer"),
            ("UPDATE zeitplan_eintrag SET dauer_minuten = 'x' WHERE id = 1", 0, "Eintrag 1: die Dauer"),
            ("UPDATE zeitplan_eintrag SET reihenfolge = 'x' WHERE id = 1", 0, "Eintrag 4: die Reihenfolge"),
            ("UPDATE zeitplan_eintrag SET reihenfolge = 9223372036854775807 WHERE id = 1", 0, "Eintrag 4: die Reihenfolge"),
            ("UPDATE zeitplan_eintrag SET disziplin = X'FF' WHERE id = 1", 0, "Eintrag 1: die Prüfung"),
            ("UPDATE zeitplan_richter SET name = X'FF'", 0, "Der Name von Richter 1"),
            ("UPDATE zeitplan_richter SET reihenfolge = 'x'", 0, "Die Stelle der Spalte von „Anna“"),
            ("UPDATE zeitplan_eintrag SET fest_um = 'mittags' WHERE typ = 'pause'", 1, "Eintrag 2: die feste Uhrzeit"),
            ("UPDATE veranstaltung SET zeitplan_start = X'FF'", 1, "Die Startzeit"),
            ("UPDATE veranstaltung SET dk_mindestabstand = 'viel'", 1, "Der Mindestabstand"),
            ("UPDATE veranstaltung SET zeitplan_standard_dauer = '0'", 1, "Die Standard-Prüfungsdauer ist nicht lesbar"),
            ("UPDATE veranstaltung SET dk_mindestabstand = '99999999999'", 1, "Der Mindestabstand ist nicht lesbar, es gelten 10"),
        )
        for sql, art, text in faelle:
            with self.subTest(sql=sql):
                self.conn.execute(sql)
                ergebnis = zeitplan_schaeden(self.conn)
                self.assertEqual([len(liste) for liste in ergebnis], [1 - art, art])
                self.assertIn(text, ergebnis[art][0])
                if art:
                    berechne_zeitplan(self.conn)
                self.conn.rollback()

    def test_eintraege_ohne_richter(self):
        """Fremde oder beschädigte Datei: Einträge ohne vorhandenen Richter stören den Plan nicht, werden genannt,
        beim Verteilen ersetzt und von „Rückgängig“ unverändert zurückgebracht."""
        from db import berechne_zeitplan, zeitplan_schaeden, zeitplan_stand, zeitplan_stand_herstellen

        if not hasattr(self.conn, "backup"):
            self.skipTest("PostgreSQL lässt solche Einträge nicht zu")
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14")
        anna, pause = self._feste_pause_im_plan()
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys = OFF")
        self.conn.execute("PRAGMA ignore_check_constraints = ON")
        self.conn.execute("UPDATE zeitplan_eintrag SET richter_id = 77 WHERE id = ?", (pause,))
        self.conn.commit()
        self.assertEqual(zeitplan_schaeden(self.conn),
                         ([], ["1 Eintrag gehört zu keinem Richter und wird nicht angezeigt."]))
        self.conn.execute("UPDATE zeitplan_eintrag SET startversatz = 'abc' WHERE id = ?", (pause,))
        self.conn.commit()
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.assertEqual(zeitplan_schaeden(self.conn)[0], [])
        berechne_zeitplan(self.conn)
        vorher = zeitplan_stand(self.conn)
        automatische_zeitplan_verteilung(self.conn, [anna], 10)
        nachher = zeitplan_stand(self.conn)
        self.assertEqual({e["richter_id"] for e in nachher["eintraege"]}, {anna})
        self.assertEqual(zeitplan_schaeden(self.conn), ([], []))
        # Scheitert das Schreiben, ist die Prüfung der Fremdschlüssel danach trotzdem wieder an.
        for ereignis in ("INSERT", "UPDATE", "DELETE"):
            self.conn.execute(f"CREATE TEMP TRIGGER stoert_{ereignis} BEFORE {ereignis} ON zeitplan_eintrag "
                              "BEGIN SELECT RAISE(ABORT, 'gestört'); END")
        self.conn.commit()
        with self.assertRaises(sqlite3.Error):
            zeitplan_stand_herstellen(self.conn, vorher, nachher)
        self.assertEqual(self.conn.execute("PRAGMA foreign_keys").fetchall()[0][0], 1)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(zeitplan_stand(self.conn), nachher)
        for ereignis in ("INSERT", "UPDATE", "DELETE"):
            self.conn.execute(f"DROP TRIGGER stoert_{ereignis}")
        self.conn.commit()
        self.assertTrue(zeitplan_stand_herstellen(self.conn, vorher, nachher))
        self.assertEqual(zeitplan_stand(self.conn), vorher)
        self.assertEqual(self.conn.execute("PRAGMA foreign_keys").fetchall()[0][0], 1)

    def test_zeitplan_stand_kennt_jede_spalte_des_plans(self):
        """Eine neue Spalte des Zeitplans muss „Rückgängig“ mit zurückbringen."""
        from db import _soll_spalten, zeitplan_stand

        add_zeitplan_pause(self.conn, add_zeitplan_richter(self.conn, "Anna"), 15)
        stand = zeitplan_stand(self.conn)
        self.assertEqual(set(stand["richter"][0]), _soll_spalten()["zeitplan_richter"])
        self.assertEqual(set(stand["eintraege"][0]), _soll_spalten()["zeitplan_eintrag"])

    def test_zeitplan_eintrag_liest_einen_eintrag(self):
        """OFFEN.md B4 (19.10.2026): Einzelabfrage statt ganzem Blockplan."""
        richter_id = add_zeitplan_richter(self.conn, "R1")
        block_id = add_zeitplan_pruefungsblock(self.conn, richter_id, "ED", 1, "Trümmerfeld", 7)
        pause_id = add_zeitplan_pause(self.conn, richter_id, 20, "Mittag")
        block = zeitplan_eintrag(self.conn, block_id)
        self.assertEqual((block["typ"], block["dauer_minuten"], block["art"], block["stufe"]),
                         ("pruefung", 7, "ED", 1))
        pause = zeitplan_eintrag(self.conn, pause_id)
        self.assertEqual((pause["typ"], pause["dauer_minuten"], pause["bezeichnung"]), ("pause", 20, "Mittag"))
        self.assertIsNone(zeitplan_eintrag(self.conn, pause_id + 1000))

    def test_zeitplan_richter_aus_veranstaltung_anlegen(self):
        # UX-Test 02.10.2026, U8: Richter aus den Veranstaltungsdaten werden übernommen -
        # nur in einen leeren Zeitplan, leere Namen werden übersprungen.
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14",
                          wertungsrichter_1="Anna Richter", wertungsrichter_2="  ",
                          wertungsrichter_3="Clara Christ")
        self.assertEqual(zeitplan_richter_aus_veranstaltung_anlegen(self.conn), 2)
        self.assertEqual([r["name"] for r in list_zeitplan_richter(self.conn)],
                         ["Anna Richter", "Clara Christ"])
        # Zweiter Aufruf ändert einen bestehenden Zeitplan nicht.
        self.assertEqual(zeitplan_richter_aus_veranstaltung_anlegen(self.conn), 0)
        self.assertEqual(len(list_zeitplan_richter(self.conn)), 2)

    def test_zeitplan_gruppen_ohne_keine_teilnahme(self):
        # Nutzerwunsch 02.10.2026: nicht erschienene Teilnehmer fallen aus dem Zeitplan.
        a = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        b = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2)
        dk = self._teilnehmer("DK", 1, startnummer=3)
        setze_keine_teilnahme(self.conn, b, True)
        setze_keine_teilnahme(self.conn, dk, True)
        gruppen = zeitplan_gruppen(self.conn)
        self.assertEqual(len(gruppen), 1)
        self.assertEqual([t["id"] for t in gruppen[0]["teilnehmer"]], [a])

    def test_richter_eigener_name(self):
        add_zeitplan_richter(self.conn, name="Frau Muster")
        self.assertEqual(list_zeitplan_richter(self.conn)[0]["name"], "Frau Muster")

    def test_richter_umbenennen(self):
        rid = add_zeitplan_richter(self.conn, name="Alt")
        umbenennen_zeitplan_richter(self.conn, rid, "Neu")
        self.assertEqual(list_zeitplan_richter(self.conn)[0]["name"], "Neu")

    def test_richter_loeschen_rueckt_reihenfolge_nach(self):
        r1 = add_zeitplan_richter(self.conn, name="R1")
        r2 = add_zeitplan_richter(self.conn, name="R2")
        r3 = add_zeitplan_richter(self.conn, name="R3")
        loesche_zeitplan_richter(self.conn, r2)
        richter = list_zeitplan_richter(self.conn)
        self.assertEqual([r["id"] for r in richter], [r1, r3])
        self.assertEqual([r["reihenfolge"] for r in richter], [0, 1])

    def test_richter_loeschen_entfernt_auch_seine_eintraege(self):
        rid = add_zeitplan_richter(self.conn, name="R1")
        add_zeitplan_pause(self.conn, rid, dauer_minuten=15)
        loesche_zeitplan_richter(self.conn, rid)
        # Spaltenname statt Positionsindex - siehe Kommentar bei
        # test_teilnehmer_loeschen_entfernt_auch_ergebnis oben.
        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) AS anzahl FROM zeitplan_eintrag").fetchone()["anzahl"], 0,
        )

    def test_richter_verschieben_vertauscht_nachbarn(self):
        r1 = add_zeitplan_richter(self.conn, name="R1")
        r2 = add_zeitplan_richter(self.conn, name="R2")
        verschiebe_zeitplan_richter(self.conn, r2, -1)
        richter = list_zeitplan_richter(self.conn)
        self.assertEqual([r["id"] for r in richter], [r2, r1])

    def test_richter_verschieben_am_rand_passiert_nichts(self):
        r1 = add_zeitplan_richter(self.conn, name="R1")
        add_zeitplan_richter(self.conn, name="R2")
        verschiebe_zeitplan_richter(self.conn, r1, -1)  # r1 ist schon vorne
        self.assertEqual(list_zeitplan_richter(self.conn)[0]["id"], r1)

    def test_pruefungsblock_und_pause_anlegen(self):
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=20, bezeichnung="Mittagspause")
        eintraege = list_zeitplan_eintraege(self.conn, rid)
        self.assertEqual(len(eintraege), 2)
        self.assertEqual(eintraege[0]["typ"], "pruefung")
        self.assertEqual(eintraege[0]["dauer_minuten"], 10)
        self.assertEqual(eintraege[1]["typ"], "pause")
        self.assertEqual(eintraege[1]["bezeichnung"], "Mittagspause")

    def test_eintrag_aktualisieren_dauer_und_bezeichnung(self):
        rid = add_zeitplan_richter(self.conn)
        eid = add_zeitplan_pause(self.conn, rid, dauer_minuten=15)
        aktualisiere_zeitplan_eintrag(self.conn, eid, dauer_minuten=30, bezeichnung="Kaffeepause")
        eintrag = list_zeitplan_eintraege(self.conn, rid)[0]
        self.assertEqual(eintrag["dauer_minuten"], 30)
        self.assertEqual(eintrag["bezeichnung"], "Kaffeepause")

    def test_eintrag_loeschen_rueckt_reihenfolge_nach(self):
        rid = add_zeitplan_richter(self.conn)
        e1 = add_zeitplan_pause(self.conn, rid, dauer_minuten=5, bezeichnung="A")
        e2 = add_zeitplan_pause(self.conn, rid, dauer_minuten=5, bezeichnung="B")
        e3 = add_zeitplan_pause(self.conn, rid, dauer_minuten=5, bezeichnung="C")
        loesche_zeitplan_eintrag(self.conn, e2)
        eintraege = list_zeitplan_eintraege(self.conn, rid)
        self.assertEqual([e["id"] for e in eintraege], [e1, e3])
        self.assertEqual([e["reihenfolge"] for e in eintraege], [0, 1])

    def test_eintrag_verschieben_vertauscht_nachbarn(self):
        rid = add_zeitplan_richter(self.conn)
        e1 = add_zeitplan_pause(self.conn, rid, dauer_minuten=5, bezeichnung="A")
        e2 = add_zeitplan_pause(self.conn, rid, dauer_minuten=5, bezeichnung="B")
        verschiebe_zeitplan_eintrag(self.conn, e2, -1)
        eintraege = list_zeitplan_eintraege(self.conn, rid)
        self.assertEqual([e["id"] for e in eintraege], [e2, e1])

    def test_check_constraint_pause_ohne_art_stufe_disziplin(self):
        rid = add_zeitplan_richter(self.conn)
        with self.assertRaises(self.IntegrityErrorTyp):
            self.conn.execute(
                "INSERT INTO zeitplan_eintrag (richter_id, reihenfolge, typ, art, dauer_minuten) "
                "VALUES (?, 0, 'pause', 'ED', 10)",
                (rid,),
            )

    def test_zeitplan_gruppen_ed_je_lk_und_disziplin(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2)
        self._teilnehmer("ED", 2, "Flächensuche", startnummer=3)
        gruppen = zeitplan_gruppen(self.conn)
        self.assertEqual(len(gruppen), 2)
        truemmer_gruppe = next(g for g in gruppen if g["disziplin"] == "Trümmerfeld")
        self.assertEqual(len(truemmer_gruppe["teilnehmer"]), 2)

    def test_zeitplan_gruppen_dk_erscheint_in_allen_drei_disziplinen(self):
        self._teilnehmer("DK", 1, startnummer=1)
        gruppen = zeitplan_gruppen(self.conn)
        self.assertEqual(len(gruppen), 3)  # eine Gruppe je Disziplin für Stufe 1
        for g in gruppen:
            self.assertEqual(g["art"], "DK")
            self.assertEqual(len(g["teilnehmer"]), 1)

    def test_zeitplan_gruppen_ohne_teilnehmer_leer(self):
        self.assertEqual(zeitplan_gruppen(self.conn), [])

    def test_zeitplan_gruppen_status_markiert_eingeplant_und_offen(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2)
        self._teilnehmer("ED", 2, "Flächensuche", startnummer=3)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        status = zeitplan_gruppen_status(self.conn)
        self.assertEqual(len(status), 2)
        truemmer = next(g for g in status if g["disziplin"] == "Trümmerfeld")
        flaeche = next(g for g in status if g["disziplin"] == "Flächensuche")
        self.assertTrue(truemmer["eingeplant"])
        self.assertEqual(truemmer["anzahl"], 2)
        self.assertFalse(flaeche["eingeplant"])
        self.assertEqual(flaeche["anzahl"], 1)

    def test_zeitplan_gruppen_status_eingeplant_unabhaengig_vom_richter(self):
        # Ein passender Block reicht aus, egal bei welchem Richter er liegt - die
        # Zuteilung der Teilnehmer erfolgt ohnehin live über Art/Stufe/Disziplin.
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        add_zeitplan_richter(self.conn, name="R1")
        r2 = add_zeitplan_richter(self.conn, name="R2")
        add_zeitplan_pruefungsblock(self.conn, r2, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        status = zeitplan_gruppen_status(self.conn)
        self.assertEqual(len(status), 1)
        self.assertTrue(status[0]["eingeplant"])

    def test_zeitplan_gruppen_status_pause_zaehlt_nicht_als_eingeplant(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=15, bezeichnung="Pause")
        status = zeitplan_gruppen_status(self.conn)
        self.assertEqual(len(status), 1)
        self.assertFalse(status[0]["eingeplant"])

    def test_zeitplan_gruppen_status_ohne_teilnehmer_leer(self):
        self.assertEqual(zeitplan_gruppen_status(self.conn), [])

    def test_automatische_verteilung_balanciert_last(self):
        # 6 ED-Teilnehmer in derselben Gruppe, 2 Richter -> sollte NICHT beide Blöcke
        # demselben Richter zuteilen, wenn ein zweiter unbelasteter Richter frei ist.
        for i in range(6):
            self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=i + 1)
        for i in range(2):
            self._teilnehmer("ED", 1, "Flächensuche", startnummer=i + 10)
        r1 = add_zeitplan_richter(self.conn, name="R1")
        r2 = add_zeitplan_richter(self.conn, name="R2")
        automatische_zeitplan_verteilung(self.conn, [r1, r2], standard_dauer_minuten=10)

        e1 = list_zeitplan_eintraege(self.conn, r1)
        e2 = list_zeitplan_eintraege(self.conn, r2)
        # Größere Gruppe (6 Trümmerfeld) geht an den zuerst freien Richter, die kleinere
        # (2 Flächensuche) an den anderen - insgesamt landet je ein Block pro Richter.
        self.assertEqual(len(e1) + len(e2), 2)
        self.assertEqual(len(e1), 1)
        self.assertEqual(len(e2), 1)

    def test_automatische_verteilung_ersetzt_vorherigen_plan(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=99)  # alter, manuell angelegter Eintrag
        automatische_zeitplan_verteilung(self.conn, [rid], standard_dauer_minuten=10)
        eintraege = list_zeitplan_eintraege(self.conn, rid)
        self.assertEqual(len(eintraege), 1)
        self.assertEqual(eintraege[0]["typ"], "pruefung")

    def test_automatische_verteilung_ohne_richter_tut_nichts(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        automatische_zeitplan_verteilung(self.conn, [], standard_dauer_minuten=10)  # darf nicht crashen

    def test_automatische_verteilung_rollt_bei_teilfehler_komplett_zurueck(self):
        # Fund "automatische_zeitplan_verteilung kann bei Teilfehler den kompletten
        # Zeitplan leeren" (Codeprüfung 21.09.): DELETE wurde vorher sofort committet,
        # die INSERTs erst am Ende - ein Fehler beim zweiten INSERT hätte den alten Plan
        # (schon gelöscht) UND den neuen (nur halb eingefügt) verloren. Simuliert den
        # Teilfehler über eine gefälschte zweite Gruppe mit ungültiger Stufe (verletzt die
        # CHECK-Constraint auf zeitplan_eintrag.stufe) - die erste Gruppe würde ohne den
        # Fix bereits erfolgreich eingefügt UND committet.
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=99, bezeichnung="Alter Plan")
        gefaelschte_gruppen = [
            {"art": "ED", "stufe": 1, "disziplin": "Trümmerfeld", "teilnehmer": [1]},
            {"art": "ED", "stufe": 99, "disziplin": "Trümmerfeld", "teilnehmer": [1]},
        ]

        with patch_db("zeitplan_gruppen", return_value=gefaelschte_gruppen):
            with self.assertRaises(self.IntegrityErrorTyp):
                automatische_zeitplan_verteilung(self.conn, [rid], standard_dauer_minuten=10)

        # Weder der alte Plan blieb committet gelöscht, noch ein halb-neuer zurück - der
        # Stand VOR diesem fehlgeschlagenen Aufruf ist unverändert erhalten.
        eintraege = list_zeitplan_eintraege(self.conn, rid)
        self.assertEqual(len(eintraege), 1)
        self.assertEqual(eintraege[0]["typ"], "pause")
        self.assertEqual(eintraege[0]["bezeichnung"], "Alter Plan")

    def test_berechne_zeitplan_kaskadiert_startzeiten(self):
        set_veranstaltung(self.conn, verein="V", datum="2026-09-19", zeitplan_start="09:00")
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1, nachname="Erst")
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2, nachname="Zweit")
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=15, bezeichnung="Pause")

        [plan] = berechne_zeitplan(self.conn)
        zeilen = plan["zeilen"]
        self.assertEqual(len(zeilen), 3)  # 2 Teilnehmer + 1 Pause
        self.assertEqual(zeilen[0]["start"].strftime("%H:%M"), "09:00")
        self.assertEqual(zeilen[0]["ende"].strftime("%H:%M"), "09:10")
        self.assertEqual(zeilen[0]["teilnehmer"]["nachname"], "Erst")
        self.assertEqual(zeilen[1]["start"].strftime("%H:%M"), "09:10")
        self.assertEqual(zeilen[1]["teilnehmer"]["nachname"], "Zweit")
        self.assertEqual(zeilen[2]["typ"], "pause")
        self.assertEqual(zeilen[2]["start"].strftime("%H:%M"), "09:20")
        self.assertEqual(zeilen[2]["ende"].strftime("%H:%M"), "09:35")

    def test_berechne_zeitplan_ohne_startzeit_verwendet_default(self):
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        [plan] = berechne_zeitplan(self.conn)
        self.assertEqual(plan["zeilen"][0]["start"].strftime("%H:%M"), "09:00")

    def test_berechne_zeitplan_je_richter_unabhaengig(self):
        set_veranstaltung(self.conn, verein="V", datum="2026-09-19", zeitplan_start="09:00")
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        self._teilnehmer("ED", 2, "Flächensuche", startnummer=2)
        r1 = add_zeitplan_richter(self.conn, name="R1")
        r2 = add_zeitplan_richter(self.conn, name="R2")
        add_zeitplan_pause(self.conn, r1, dauer_minuten=30, bezeichnung="Pause R1")
        add_zeitplan_pruefungsblock(self.conn, r1, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        add_zeitplan_pruefungsblock(self.conn, r2, art="ED", stufe=2, disziplin="Flächensuche", dauer_minuten=10)

        plan = berechne_zeitplan(self.conn)
        plan1 = next(p for p in plan if p["richter"] == "R1")
        plan2 = next(p for p in plan if p["richter"] == "R2")
        # R1 hat vorher eine Pause -> Prüfungsblock beginnt erst um 09:30
        self.assertEqual(plan1["zeilen"][1]["start"].strftime("%H:%M"), "09:30")
        # R2 ohne Pause -> beginnt direkt um 09:00, unbeeinflusst von R1
        self.assertEqual(plan2["zeilen"][0]["start"].strftime("%H:%M"), "09:00")

    def test_berechne_zeitplan_bloecke_gesamtdauer_und_teilnehmerzahl(self):
        set_veranstaltung(self.conn, verein="V", datum="2026-09-19", zeitplan_start="09:00")
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=3)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=5)
        add_zeitplan_pause(self.conn, rid, dauer_minuten=10)

        [plan] = berechne_zeitplan_bloecke(self.conn)
        block, pause = plan["bloecke"]
        self.assertEqual(block["teilnehmer_anzahl"], 3)
        self.assertEqual(block["start"].strftime("%H:%M"), "09:00")
        self.assertEqual(block["ende"].strftime("%H:%M"), "09:15")  # 3 x 5 Minuten
        self.assertIsNone(pause["teilnehmer_anzahl"])
        self.assertEqual(pause["start"].strftime("%H:%M"), "09:15")
        self.assertEqual(pause["ende"].strftime("%H:%M"), "09:25")

    def test_berechne_zeitplan_beruecksichtigt_nachtraeglich_geloeschten_teilnehmer(self):
        # Start-/Endzeiten werden aus den AKTUELL erfassten Teilnehmern neu berechnet,
        # nicht aus einer beim Anlegen des Blocks "eingefrorenen" Anzahl.
        t1 = self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=2)
        rid = add_zeitplan_richter(self.conn)
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        [plan_vorher] = berechne_zeitplan(self.conn)
        self.assertEqual(len(plan_vorher["zeilen"]), 2)

        delete_teilnehmer(self.conn, t1)
        [plan_nachher] = berechne_zeitplan(self.conn)
        self.assertEqual(len(plan_nachher["zeilen"]), 1)

    def test_berechne_zeitplan_traegt_richter_id_und_eintrag_id(self):
        # Für die Planungsansicht in der Oberfläche muss sich jede Zeile eindeutig auf
        # ihren Richter bzw. den zugrundeliegenden Prüfungsblock/die Pause zurückführen
        # lassen (Auswahl/Verschieben/Bearbeiten/Löschen wirkt auf den Block, nicht auf
        # die einzelne Teilnehmer-Zeile).
        self._teilnehmer("ED", 1, "Trümmerfeld", startnummer=1)
        rid = add_zeitplan_richter(self.conn, name="R1")
        block_id = add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        pause_id = add_zeitplan_pause(self.conn, rid, dauer_minuten=15)

        [plan] = berechne_zeitplan(self.conn)
        self.assertEqual(plan["richter_id"], rid)
        self.assertEqual(plan["zeilen"][0]["eintrag_id"], block_id)
        self.assertEqual(plan["zeilen"][1]["eintrag_id"], pause_id)

    def test_berechne_zeitplan_zeigt_platzhalterzeile_fuer_block_ohne_teilnehmer(self):
        # Ein bereits angelegter, aber (noch) leerer Prüfungsblock darf nicht spurlos aus
        # der Planungsansicht verschwinden - er bleibt als Platzhalterzeile (ohne
        # Teilnehmer, Dauer 0) sichtbar und damit weiterhin verschieb-/löschbar.
        set_veranstaltung(self.conn, verein="V", datum="2026-09-19", zeitplan_start="09:00")
        rid = add_zeitplan_richter(self.conn)
        block_id = add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)

        [plan] = berechne_zeitplan(self.conn)
        self.assertEqual(len(plan["zeilen"]), 1)
        zeile = plan["zeilen"][0]
        self.assertIsNone(zeile["teilnehmer"])
        self.assertEqual(zeile["eintrag_id"], block_id)
        self.assertEqual(zeile["start"], zeile["ende"])
        self.assertEqual(zeile["start"].strftime("%H:%M"), "09:00")


class TestTerminuebersicht(unittest.TestCase):
    """Tests für die Terminübersicht (Startdialog): Standardordner, Dateinamen-Vorschlag,
    Auflisten vorhandener Termine inkl. Umgang mit beschädigten Dateien."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ordner = pathlib.Path(self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_dateiname_vorschlagen_ersetzt_sonderzeichen(self):
        name = dateiname_vorschlagen("SGV Köppern e.V.", "2026-09-19")
        # Desktop-Prüfung 14.10.2026, Teil 2 Nr. 10: Umlaute umgeschrieben, Länge begrenzt.
        self.assertEqual(name, "2026-09-19_SGV-Koeppern-e-V.sqlite")
        lang = dateiname_vorschlagen("Hundesportverein " * 20, "2026-09-19")
        self.assertLessEqual(len(lang), len("2026-09-19_") + 40 + len(".sqlite"))
        self.assertFalse(lang.removesuffix(".sqlite").endswith("-"))

    def test_dateiname_vorschlagen_mit_leeren_angaben(self):
        name = dateiname_vorschlagen("", "")
        self.assertEqual(name, "ohne-datum_Termin.sqlite")

    def test_termine_ordner_wird_im_benutzerprofil_angelegt(self):
        with patch.object(pathlib.Path, "home", return_value=self.ordner):
            ordner = termine_ordner()
        self.assertTrue(ordner.exists())
        self.assertEqual(ordner, self.ordner / "SHS-Pruefungsprogramm" / "Termine")

    def test_liste_termine_leerer_ordner(self):
        self.assertEqual(liste_termine(self.ordner), [])

    def test_liste_termine_zeigt_stammdaten_und_teilnehmerzahl(self):
        pfad = self.ordner / "2026-09-19_test.sqlite"
        conn = init_db(str(pfad))
        set_veranstaltung(
            conn, verein="SGV Köppern e.V.", datum="2026-09-19", ort="Köppern", vereins_nr="123",
            verband="HSVRM", startnummer_bereichsgroesse="25",
        )
        add_teilnehmer(conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld"))
        conn.close()

        termine = liste_termine(self.ordner)
        self.assertEqual(len(termine), 1)
        self.assertEqual(termine[0].verein, "SGV Köppern e.V.")
        # Nutzerwunsch (20.09.): vereins_nr steht in TerminInfo zur Verfügung, damit sich
        # beim Anlegen eines neuen Termins Verein/Vereins-Nr./Ort vorschlagen lassen
        # (siehe StartDialog._neuer_termin in desktop_start.py).
        self.assertEqual(termine[0].vereins_nr, "123")
        # Marco, 28.09.2026: auch der Verband wird für den neuen Termin vorgeschlagen.
        self.assertEqual(termine[0].verband, "HSVRM")
        # Marco 09.10.2026: die Standardgröße der Startnummern-Bereiche ebenso.
        self.assertEqual(termine[0].startnummer_bereichsgroesse, "25")
        self.assertEqual(termine[0].datum, "2026-09-19")
        self.assertEqual(termine[0].anzahl_teilnehmer, 1)
        self.assertTrue(termine[0].lesbar)
        self.assertEqual(termine[0].teilnehmer_anzeige, "1")

    def test_liste_termine_zaehlt_abgemeldete_getrennt(self):
        """UX-Test 03.11.2026, X13: Startbildschirm zeigt dieselbe Zahl wie der Kopfbalken
        (nur Teilnehmende), Abgemeldete als Zusatz."""
        pfad = self.ordner / "2026-11-14_test.sqlite"
        conn = init_db(str(pfad))
        set_veranstaltung(conn, verein="V", datum="2026-11-14")
        ids = [add_teilnehmer(conn, NeuerTeilnehmer(
            nachname=n, vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld"))
            for n in ("A", "B", "C")]
        setze_keine_teilnahme(conn, ids[0], True)
        conn.close()
        (termin,) = liste_termine(self.ordner)
        self.assertEqual((termin.anzahl_teilnehmer, termin.anzahl_abgemeldet), (3, 1))
        self.assertEqual(termin.teilnehmer_anzeige, "2 (+1 abgemeldet)")

    def test_liste_termine_alte_datei_ohne_verband_spalte(self):
        # liste_termine öffnet nur lesend, ohne Migration - eine Termin-Datei von vor dem
        # 28.09.2026 hat die Spalte "verband" noch nicht.
        pfad = self.ordner / "2025-05-01_alt.sqlite"
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.executescript(
                "CREATE TABLE veranstaltung (id INTEGER PRIMARY KEY, verein TEXT, ort TEXT, datum TEXT, vereins_nr TEXT);"
                "INSERT INTO veranstaltung VALUES (1, 'Alt-Verein', 'Ort', '2025-05-01', '9');"
                "CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY);"
            )
        termine = liste_termine(self.ordner)
        self.assertEqual((termine[0].verein, termine[0].verband, termine[0].lesbar), ("Alt-Verein", None, True))
        self.assertEqual(termine[0].anzahl_abgemeldet, 0)  # X13: Datei ohne Spalte keine_teilnahme

    def test_liste_termine_neueste_zuerst(self):
        for datum in ("2026-01-01", "2026-12-31", "2026-06-15"):
            conn = init_db(str(self.ordner / f"{datum}.sqlite"))
            set_veranstaltung(conn, verein="Verein", datum=datum)
            conn.close()
        termine = liste_termine(self.ordner)
        self.assertEqual([t.datum for t in termine], ["2026-12-31", "2026-06-15", "2026-01-01"])

    def test_liste_termine_zeigt_beschaedigte_datei_statt_abzustuerzen(self):
        (self.ordner / "kaputt.sqlite").write_text("das ist keine SQLite-Datenbank")
        termine = liste_termine(self.ordner)
        self.assertEqual(len(termine), 1)
        self.assertFalse(termine[0].lesbar)
        self.assertIsNone(termine[0].verein)

    def test_fremde_wal_datei_hinterlaesst_beim_lesen_keine_zusatzdateien(self):
        """OFFEN.md B6 (19.10.2026): Eine Termin-Datei im WAL-Modus durchläuft Übersicht,
        Prüfung und Momentaufnahme der Sicherung, ohne dass "-wal"/"-shm" liegen bleiben."""
        from db import termin_lesend_pruefen, termin_unversehrt_pruefen
        from db_sicherung import _momentaufnahme

        pfad = self.ordner / "fremd.sqlite"
        self._gueltiger_termin(pfad, verein="WAL-Verein")
        conn = sqlite3.connect(str(pfad))
        self.assertEqual(conn.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        conn.close()
        vorher = sorted(p.name for p in self.ordner.iterdir())
        self.assertEqual(vorher, ["fremd.sqlite"])

        termine = liste_termine(self.ordner)
        self.assertEqual([t.verein for t in termine], ["WAL-Verein"])
        pruef = termin_lesend_pruefen(pfad)
        try:
            termin_unversehrt_pruefen(pruef)
            self.assertEqual(pruef.execute("SELECT verein FROM veranstaltung").fetchone()[0], "WAL-Verein")
        finally:
            pruef.close()
        self.assertIsNotNone(_momentaufnahme(pfad))
        self.assertEqual(sorted(p.name for p in self.ordner.iterdir()), vorher)

    def test_wal_datei_mit_wal_daneben_liest_deren_inhalt_mit(self):
        """OFFEN.md B6: Liegt eine "-wal" daneben, wird ihr Inhalt weiter mitgelesen (kein
        immutable)."""
        pfad = self.ordner / "offen.sqlite"
        self._gueltiger_termin(pfad, verein="Alt")
        schreiber = sqlite3.connect(str(pfad))
        try:
            schreiber.execute("PRAGMA journal_mode=WAL")
            schreiber.execute("PRAGMA wal_autocheckpoint=0")
            schreiber.execute("UPDATE veranstaltung SET verein = 'Neu'")
            schreiber.commit()
            self.assertTrue((self.ordner / "offen.sqlite-wal").exists())
            leser = oeffne_termin_lesend(pfad)
            try:
                self.assertEqual(leser.execute("SELECT verein FROM veranstaltung").fetchone()[0], "Neu")
            finally:
                leser.close()
        finally:
            schreiber.close()

    def test_liste_termine_ignoriert_andere_dateitypen(self):
        (self.ordner / "notizen.txt").write_text("nicht relevant")
        self.assertEqual(liste_termine(self.ordner), [])

    def _gueltiger_termin(self, pfad: pathlib.Path, verein: str = "SGV") -> None:
        conn = init_db(str(pfad))
        set_veranstaltung(conn, verein=verein, datum="2026-11-14", ort="X")
        conn.close()

    def _fremde_datei(self, name: str, *sql: str) -> None:
        with closing(sqlite3.connect(str(self.ordner / name))) as conn:
            for befehl in sql:
                conn.execute(befehl)
            conn.commit()

    def test_liste_termine_sonderzeichen_im_pfad(self):
        """Desktop-Prüfung 14.10.2026, Teil 7 Nr. 6: "#" und "%xx" in Datei- oder Ordnernamen
        wurden als URI-Bestandteile gelesen - Termin "nicht lesbar", SQLite legte sogar eine
        fremde Datei an."""
        unterordner = self.ordner / "a#b"
        unterordner.mkdir()
        for name in ("Termin #2.sqlite", "Prüfung 50%41.sqlite"):
            self._gueltiger_termin(unterordner / name)
        vorher = sorted(p.name for p in self.ordner.rglob("*"))
        termine = liste_termine(unterordner)
        self.assertEqual(sorted(t.dateiname for t in termine), ["Prüfung 50%41.sqlite", "Termin #2.sqlite"])
        self.assertTrue(all(t.lesbar and t.verein == "SGV" for t in termine))
        self.assertEqual(sorted(p.name for p in self.ordner.rglob("*")), vorher)

    def test_liste_termine_fremde_datei_blockiert_die_uebrigen_nicht(self):
        """Desktop-Prüfung 14.10.2026: ungewöhnlich aufgebaute Dateien erscheinen als
        "nicht lesbar", die übrigen Termine bleiben sichtbar."""
        self._gueltiger_termin(self.ordner / "gut.sqlite")
        self._fremde_datei("nur_id.sqlite",
                           "CREATE TABLE veranstaltung (id INTEGER)", "INSERT INTO veranstaltung VALUES (1)",
                           "CREATE TABLE teilnehmer (id INTEGER)")
        self._fremde_datei("datum_zahl.sqlite",
                           "CREATE TABLE veranstaltung (id, verein, vereins_nr, ort, datum)",
                           "INSERT INTO veranstaltung VALUES (1, 'Zahl', NULL, NULL, 20261114)",
                           "CREATE TABLE teilnehmer (id INTEGER)")
        self._fremde_datei("ohne_tabellen.sqlite", "CREATE TABLE kunden (id INTEGER)")
        self._fremde_datei("berechnet.sqlite",
                           "CREATE TABLE veranstaltung (id, vereins_nr, ort, datum, "
                           "verein TEXT GENERATED ALWAYS AS (upper(ort)) VIRTUAL)",
                           "INSERT INTO veranstaltung (id, ort) VALUES (1, 'x')",
                           "CREATE TABLE teilnehmer (id INTEGER)")
        self._fremde_datei(
            "endlos.sqlite",
            "CREATE TABLE veranstaltung (id, verein, vereins_nr, ort, datum)",
            "INSERT INTO veranstaltung VALUES (1, 'Endlos', NULL, NULL, '2026-01-01')",
            "CREATE VIEW teilnehmer AS WITH RECURSIVE z(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM z) "
            "SELECT n AS id FROM z",
        )
        import time
        start = time.monotonic()
        termine = {t.dateiname: t for t in liste_termine(self.ordner)}
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(set(termine), {"gut.sqlite", "nur_id.sqlite", "datum_zahl.sqlite",
                                        "ohne_tabellen.sqlite", "endlos.sqlite", "berechnet.sqlite"})
        self.assertFalse(termine["berechnet.sqlite"].lesbar)
        self.assertTrue(termine["gut.sqlite"].lesbar)
        self.assertEqual(termine["datum_zahl.sqlite"].datum, "20261114")
        self.assertTrue(termine["nur_id.sqlite"].lesbar)
        self.assertIsNone(termine["nur_id.sqlite"].verein)
        self.assertFalse(termine["ohne_tabellen.sqlite"].lesbar)
        self.assertFalse(termine["endlos.sqlite"].lesbar)

    def test_berechnete_spalte_in_nebentabelle_macht_termin_nicht_lesbar(self):
        """Abschluss-QS 15.10.2026 (A19c): Terminübersicht und Termin-Import prüfen wie
        termin_oeffnen alle Tabellen auf berechnete Spalten, nicht nur veranstaltung und
        teilnehmer."""
        import db

        pfad = self.ordner / "neben.sqlite"
        self._gueltiger_termin(pfad)
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.execute("CREATE TABLE extra (a, b TEXT GENERATED ALWAYS AS (upper(a)) VIRTUAL)")
            conn.commit()
        self.assertFalse(liste_termine(self.ordner)[0].lesbar)
        with self.assertRaises(sqlite3.DatabaseError):
            db.termin_lesend_pruefen(pfad)
        # Die Verbindung ist nach dem Fehler geschlossen - unter Windows ließe sich die Datei
        # sonst nicht löschen.
        os.remove(pfad)

    def test_termin_lesend_pruefen_begrenzt_und_prueft(self):
        import db

        pfad = self.ordner / "gut.sqlite"
        self._gueltiger_termin(pfad)
        with closing(db.termin_lesend_pruefen(pfad)) as conn:
            self.assertEqual(conn.execute("SELECT verein FROM veranstaltung").fetchone()["verein"], "SGV")
            with self.assertRaises(sqlite3.OperationalError):  # nur lesend
                conn.execute("DELETE FROM teilnehmer")
            with self.assertRaises(sqlite3.OperationalError):  # Arbeit begrenzt
                conn.execute("WITH RECURSIVE z(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM z) "
                             "SELECT count(*) FROM z").fetchone()
        self._fremde_datei("fremd.sqlite", "CREATE TABLE kunden (id INTEGER)")
        with self.assertRaises(sqlite3.DatabaseError):
            db.termin_lesend_pruefen(self.ordner / "fremd.sqlite")
        os.remove(self.ordner / "fremd.sqlite")

    @unittest.skipUnless(os.name == "nt", "UNC-Pfade nur unter Windows")
    def test_oeffne_termin_lesend_mit_unc_pfad(self):
        pfad = self.ordner / "Termin #3.sqlite"
        self._gueltiger_termin(pfad)
        aufgeloest = str(pfad.resolve())
        unc = pathlib.Path("\\\\127.0.0.1\\" + aufgeloest[0] + "$" + aufgeloest[2:])
        try:
            vorhanden = unc.exists()
        except OSError:
            vorhanden = False
        if not vorhanden:
            self.skipTest("Administrative Freigabe nicht erreichbar")
        with closing(oeffne_termin_lesend(unc)) as conn:
            self.assertEqual(conn.execute("SELECT verein FROM veranstaltung").fetchone()[0], "SGV")

    def test_liste_termine_veraendert_dateien_nicht(self):
        pfad = self.ordner / "termin.sqlite"
        self._gueltiger_termin(pfad)
        inhalt = pfad.read_bytes()
        zeit = pfad.stat().st_mtime_ns
        liste_termine(self.ordner)
        self.assertEqual(pfad.read_bytes(), inhalt)
        self.assertEqual(pfad.stat().st_mtime_ns, zeit)


class TestTerminOeffnen(unittest.TestCase):
    """Desktop-Prüfung 14.10.2026, Teil 7 Nr. 4: db.termin_oeffnen prüft vor dem Schreiben."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ordner = pathlib.Path(self._tmpdir.name)

    def tearDown(self):
        for datei in self.ordner.iterdir():
            os.chmod(datei, 0o666)
        self._tmpdir.cleanup()

    def _termin(self, name="t.sqlite"):
        pfad = self.ordner / name
        conn = init_db(str(pfad))
        set_veranstaltung(conn, verein="SGV", datum="2026-11-14", ort="X")
        conn.close()
        return pfad

    def test_ungewoehnlich_grosse_datei(self):
        """Offene Punkte O2 (Marco 18.10.2026): über der Größengrenze fragt das Öffnen nach,
        Terminübersicht und lesende Prüfung behandeln die Datei als nicht lesbar."""
        import db
        pfad = self._termin()
        with patch_db("TERMIN_GROESSE_GRENZE", 100):
            with self.assertRaises(db.TerminUngewoehnlichGross) as kontext:
                termin_oeffnen(str(pfad))
            self.assertIn("ungewöhnlich groß", str(kontext.exception))
            with closing(termin_oeffnen(str(pfad), groesse_bestaetigt=True)) as conn:
                self.assertEqual(get_veranstaltung(conn)["verein"], "SGV")
            with self.assertRaises(db.TerminZuGross):
                db.termin_lesend_pruefen(pfad)
            [info] = db.liste_termine(self.ordner)
            self.assertFalse(info.lesbar)
            self.assertEqual(info.grund, db.GRUND_ZU_GROSS)
        with patch_db("TERMIN_GROESSE_GRENZE", 50 * 1024 * 1024), patch("db.os.path.getsize", return_value=50 * 1024 * 1024 + 300 * 1024):
            with self.assertRaises(db.TerminUngewoehnlichGross) as kontext:
                termin_oeffnen(str(pfad))
            self.assertIn("(50,3 MB)", str(kontext.exception))
        # Nach dem „Ja“ gilt die Schrittgrenze nicht mehr (Marco 19.10.2026), sonst schon.
        with patch_db("_LESE_SCHRITTWEITE", 1), patch_db("_LESE_HOECHSTSCHRITTE", 1):
            with self.assertRaises(db.TerminNichtOeffenbar) as kontext:
                termin_oeffnen(str(pfad))
            self.assertEqual(str(kontext.exception), db.SCHRITTGRENZE_TEXT)
            with patch_db("TERMIN_GROESSE_GRENZE", 100):
                with closing(termin_oeffnen(str(pfad), groesse_bestaetigt=True)) as conn:
                    self.assertEqual(get_veranstaltung(conn)["verein"], "SGV")
        # Genau auf der Grenze gilt die Datei noch nicht als zu groß.
        with patch_db("TERMIN_GROESSE_GRENZE", pfad.stat().st_size):
            with closing(termin_oeffnen(str(pfad))):
                pass
        # Gegenprobe: unter der Grenze bleibt alles wie bisher.
        [info] = db.liste_termine(self.ordner)
        self.assertTrue(info.lesbar)
        self.assertIsNone(info.grund)
        with closing(termin_oeffnen(str(pfad))):
            pass

    def test_schrittgrenze_heisst_nicht_beschaedigt(self):
        """Offene Punkte O2: scheitert das Lesen an db.lesen_begrenzen, nennen Übersicht und
        Öffnen das statt „beschädigt“."""
        import db
        pfad = self._termin()
        with patch_db("_LESE_SCHRITTWEITE", 1), patch_db("_LESE_HOECHSTSCHRITTE", 0):
            [info] = db.liste_termine(self.ordner)
            with self.assertRaises(TerminNichtOeffenbar) as kontext:
                termin_oeffnen(str(pfad))
        self.assertFalse(info.lesbar)
        self.assertEqual(info.grund, db.GRUND_ZU_AUFWENDIG)
        self.assertEqual(str(kontext.exception), db.SCHRITTGRENZE_TEXT)
        self.assertNotIn("beschädigt", str(kontext.exception))

    def test_normaler_leerer_und_fehlender_termin(self):
        with closing(termin_oeffnen(str(self._termin()))) as conn:
            self.assertEqual(get_veranstaltung(conn)["verein"], "SGV")
        # Abschluss-QS 15.10.2026 (K-3): eine fehlende Datei wird nicht still angelegt; eine
        # leere (frisch angelegte) Datei lässt sich öffnen.
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(self.ordner / "fehlt.sqlite"))
        self.assertFalse((self.ordner / "fehlt.sqlite").exists())
        (self.ordner / "leer.sqlite").write_bytes(b"")
        with closing(termin_oeffnen(str(self.ordner / "leer.sqlite"))) as conn:
            self.assertIsNone(get_veranstaltung(conn))

    def test_keine_sqlite_datei(self):
        pfad = self.ordner / "kaputt.sqlite"
        pfad.write_bytes(b"das ist keine Datenbank" * 10)
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(pfad))

    def test_fremde_datenbank_bleibt_unveraendert(self):
        pfad = self.ordner / "fremd.sqlite"
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.execute("CREATE TABLE kunden (id INTEGER)")
            conn.commit()
        vorher = pfad.read_bytes()
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(pfad))
        self.assertEqual(pfad.read_bytes(), vorher)

    def test_zusaetzliche_tabelle_mit_sonderzeichen_im_namen(self):
        """Abschluss-QS 15.10.2026: Tabellennamen aus der Datei landen nicht im SQL-Text."""
        pfad = self._termin("sonderzeichen.sqlite")
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.execute('CREATE TABLE "a""); select 1; --" (x)')
            conn.commit()
        with closing(termin_oeffnen(str(pfad))) as conn:
            self.assertEqual(get_veranstaltung(conn)["verein"], "SGV")
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.execute('CREATE TABLE "b""; x" (x, y AS (x + 1))')
            conn.commit()
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(pfad))

    def test_fremde_fremdschluessel_werden_abgelehnt(self):
        """Sicherheitskorrektur D-7: Fremdschlüssel, die das Programm nicht anlegt (Zusatzspalte,
        Zusatztabelle oder eine eigene Beziehung mit anderem Ziel oder anderer Aktion), machen die
        Datei unlesbar; eigene Dateien und Altdaten bleiben öffenbar."""
        import db
        faelle = (
            ("anderes_ziel", "UMBAU teilnehmer(id) -> teilnehmer(startnummer)"),
            ("andere_aktion", "UMBAU ON DELETE CASCADE -> ON DELETE CASCADE ON UPDATE CASCADE"),
            ("zusatzspalte", "ALTER TABLE teilnehmer ADD COLUMN gruppe INTEGER REFERENCES teilnehmer(id) "
                             "ON DELETE CASCADE"),
            ("zusatztabelle", "CREATE TABLE fremd (id INTEGER PRIMARY KEY, "
                              "t INTEGER REFERENCES teilnehmer(id) ON DELETE RESTRICT)"),
        )
        eigene = self._termin("eigene.sqlite")
        with closing(termin_oeffnen(str(eigene))) as conn:
            self.assertTrue(db._fremdschluessel(conn) <= db._soll_fremdschluessel())
        for name, sql in faelle:
            with self.subTest(name=name):
                pfad = self._termin(f"{name}.sqlite")
                with closing(sqlite3.connect(str(pfad))) as roh:
                    if sql.startswith("UMBAU "):  # die Tabelle ergebnisse mit geändertem Verweis neu anlegen
                        alt, neu = sql[len("UMBAU "):].split(" -> ")
                        ddl = roh.execute("SELECT sql FROM sqlite_master WHERE name = 'ergebnisse'").fetchone()[0]
                        self.assertIn(alt, ddl)
                        roh.execute("DROP TABLE ergebnisse")
                        roh.execute(ddl.replace(alt, neu))
                    else:
                        roh.execute(sql)
                    roh.commit()
                with self.assertRaises(TerminNichtOeffenbar):
                    termin_oeffnen(str(pfad))
                lesbar = {t.dateiname: t.lesbar for t in db.liste_termine(self.ordner)}
                self.assertIs(lesbar[f"{name}.sqlite"], False)
                self.assertIs(lesbar["eigene.sqlite"], True)

    def test_unbekannte_werte_werden_abgelehnt(self):
        for spalte, wert in (("art", "XX"), ("stufe", 7), ("disziplin", "Wasser"), ("gegenstand_1_disziplin", "x")):
            with self.subTest(spalte=spalte):
                pfad = self._termin(f"{spalte}.sqlite")
                with closing(init_db(str(pfad))) as conn:
                    add_teilnehmer(conn, NeuerTeilnehmer(nachname="A", vorname="B", rufname_hund="H",
                                                         art="ED", stufe=1, disziplin="Trümmerfeld"))
                    conn.execute("PRAGMA ignore_check_constraints = ON")
                    conn.execute(f"UPDATE teilnehmer SET {spalte} = ?", (wert,))
                    conn.commit()
                with self.assertRaises(TerminNichtOeffenbar):
                    termin_oeffnen(str(pfad))

    def test_alle_altversionen_lassen_sich_oeffnen(self):
        import shutil
        altdaten = sorted((pathlib.Path(__file__).resolve().parent / "testdaten" / "altversionen").glob("*/termin.sqlite"))
        if not altdaten:
            self.skipTest("testdaten/altversionen fehlt")
        for quelle in altdaten:
            with self.subTest(version=quelle.parent.name):
                ziel = self.ordner / f"{quelle.parent.name}.sqlite"
                shutil.copy(quelle, ziel)
                with closing(termin_oeffnen(str(ziel))) as conn:
                    self.assertTrue(list_teilnehmer(conn))

    def test_liegengebliebenes_journal_wird_zurueckgespielt(self):
        """Absturz mitten im Speichern: die zuletzt gespeicherten Daten bleiben öffenbar."""
        import subprocess
        import sys
        pfad = self._termin()
        skript = (
            "import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1]); "
            "c.execute(\"PRAGMA journal_mode=DELETE\"); c.execute('BEGIN'); "
            "c.execute(\"UPDATE veranstaltung SET verein = 'halb'\"); "
            "c.execute(\"INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe) "
            "SELECT 'x', 'y', 'z', 'DK', 1 FROM (WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n "
            "WHERE i < 3000) SELECT i FROM n)\"); os._exit(0)"
        )
        subprocess.run([sys.executable, "-c", skript, str(pfad)], check=False)
        if not os.path.exists(f"{pfad}-journal"):
            self.skipTest("kein Journal entstanden (Cache groß genug)")
        with closing(termin_oeffnen(str(pfad))) as conn:
            self.assertEqual(get_veranstaltung(conn)["verein"], "SGV")

    def test_journal_mit_verweis_wird_auf_keinem_weg_verarbeitet(self):
        """Sicherheitskorrektur D-2: Ein Journal mit Verweis auf eine weitere Datei wird nicht
        zurückgespielt, die Termin-Datei nicht geöffnet und die weitere Datei nicht angetastet -
        unabhängig von der SQLite-Version des Python (das Journal bleibt unverändert liegen)."""
        import db
        from db_testhilfen import journal_mit_verweis_schreiben
        pfad = self._termin()
        fremd = self.ordner / "fremd.txt"
        fremd.write_bytes(b"erfundene Daten, keine Termin-Datei\n" * 20)
        journal = journal_mit_verweis_schreiben(pfad, fremd)
        journal_vorher = journal.read_bytes()

        with self.assertRaises(TerminNichtOeffenbar) as fehler:
            termin_oeffnen(str(pfad))
        self.assertIn("Verweis", str(fehler.exception))
        with self.assertRaises(db.JournalMitVerweis):
            init_db(str(pfad))
        with self.assertRaises(db.JournalMitVerweis):
            db.oeffne_termin_lesend(pfad)
        with self.assertRaises(sqlite3.Error):
            db.termin_lesend_pruefen(pfad)
        db._journal_zurueckspielen(pfad)
        eintraege = db.liste_termine(self.ordner)
        self.assertEqual([(t.dateiname, t.lesbar) for t in eintraege], [("t.sqlite", False)])
        self.assertEqual(eintraege[0].grund, db.GRUND_JOURNAL)  # die Übersicht nennt den Grund

        self.assertEqual(journal.read_bytes(), journal_vorher)
        self.assertEqual(fremd.read_bytes(), b"erfundene Daten, keine Termin-Datei\n" * 20)

    def test_journal_ohne_verweis_bleibt_unveraendert_zulaessig(self):
        """D-2: Die Prüfung erkennt nur den Verweis am Dateiende, nicht jedes Journal."""
        import db
        kennung = bytes.fromhex("d9d505f920a163d7")
        self.assertFalse(db.journal_daten_haben_verweis(b""))
        self.assertFalse(db.journal_daten_haben_verweis(kennung))  # zu kurz
        self.assertFalse(db.journal_daten_haben_verweis(b"\0" * 8 + kennung))  # Namenslänge 0
        self.assertFalse(db.journal_daten_haben_verweis((5).to_bytes(4, "big") + b"\0" * 4 + b"x" * 8))
        self.assertTrue(db.journal_daten_haben_verweis(b"abc" + (5).to_bytes(4, "big") + b"\0" * 4 + kennung))
        pfad = self._termin()
        journal = pathlib.Path(f"{pfad}-journal")
        self.assertFalse(db.journal_hat_verweis(journal))  # gibt es nicht
        journal.write_bytes(b"\0" * 512)
        self.assertFalse(db.journal_hat_verweis(journal))
        journal.write_bytes(b"x")
        self.assertFalse(db.journal_hat_verweis(journal))
        db.pruefe_journal_ohne_verweis(pfad)

    def test_fremde_sortierregeln_und_typen_werden_abgelehnt(self):
        for name, ddl, wert in (
            ("nocase", "art TEXT COLLATE NOCASE", "ed"),
            ("rtrim", "art TEXT COLLATE RTRIM", "ED  "),
        ):
            with self.subTest(name=name):
                pfad = self.ordner / f"{name}.sqlite"
                with closing(sqlite3.connect(str(pfad))) as conn:
                    conn.executescript(SCHEMA.replace("art TEXT NOT NULL CHECK (art IN ('ED', 'DK'))", ddl, 1))
                    conn.execute("INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin) "
                                 "VALUES ('A', 'B', 'H', ?, 1, 'Trümmerfeld')", (wert,))
                    conn.commit()
                with self.assertRaises(TerminNichtOeffenbar):
                    termin_oeffnen(str(pfad))

    def test_ungueltige_zeitplan_und_punktwerte_werden_abgelehnt(self):
        faelle = (
            ("UPDATE zeitplan_eintrag SET stufe = 9", "zeitplan"),
            ("UPDATE zeitplan_eintrag SET dauer_minuten = 'x'", "dauer"),
            ("UPDATE ergebnisse SET suche_truemmerfeld = 999", "punkte"),
            ("UPDATE veranstaltung SET datum = x'41'", "datum"),
        )
        for sql, name in faelle:
            with self.subTest(name=name):
                pfad = self._termin(f"{name}.sqlite")
                with closing(init_db(str(pfad))) as conn:
                    tid = add_teilnehmer(conn, NeuerTeilnehmer(nachname="A", vorname="B", rufname_hund="H",
                                                               art="ED", stufe=1, disziplin="Trümmerfeld"))
                    eintragen_ergebnis(conn, tid, "Trümmerfeld", 50, 30)
                    richter = add_zeitplan_richter(conn, "R")
                    add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Trümmerfeld", 10)
                    conn.execute("PRAGMA ignore_check_constraints = ON")
                    conn.execute(sql)
                    conn.commit()
                with self.assertRaises(TerminNichtOeffenbar):
                    termin_oeffnen(str(pfad))

    def test_berechnete_spalte_und_fehlende_spalten_werden_abgelehnt(self):
        pfad = self.ordner / "berechnet.sqlite"
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.executescript(SCHEMA)
            conn.execute("CREATE TABLE extra (a, b TEXT GENERATED ALWAYS AS (upper(a)) VIRTUAL)")
            conn.commit()
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(pfad))
        pfad = self.ordner / "ohne_spalten.sqlite"
        with closing(sqlite3.connect(str(pfad))) as conn:
            conn.execute("CREATE TABLE veranstaltung (id INTEGER PRIMARY KEY, verein TEXT, datum TEXT)")
            conn.execute("CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY, nachname TEXT, vorname TEXT, "
                         "rufname_hund TEXT, art TEXT, stufe INTEGER, disziplin TEXT)")
            conn.commit()
        with self.assertRaises(TerminNichtOeffenbar):
            termin_oeffnen(str(pfad))

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "als root wirkt der Schreibschutz nicht")
    def test_schreibgeschuetzter_termin_faellt_beim_oeffnen_auf(self):
        pfad = self._termin()
        os.chmod(pfad, 0o444)
        with self.assertRaises(TerminNichtOeffenbar) as kontext:
            termin_oeffnen(str(pfad))
        self.assertIn("schreibgeschützt", str(kontext.exception))


class TestSortierschluessel(unittest.TestCase):
    """Desktop-Prüfung 14.10.2026, Teil 3 Nr. 4 und Teil 6 Nr. 5."""

    def test_umlaute_wie_grundbuchstabe_und_ohne_gross_klein(self):
        namen = ["Zorn", "von Berg", "Özdemir", "Ärmel", "Adler", "Bauer"]
        self.assertEqual(sorted(namen, key=sortierschluessel_text),
                         ["Adler", "Ärmel", "Bauer", "Özdemir", "von Berg", "Zorn"])
        self.assertEqual(sortierschluessel_text(None), "")


class TestDatumsfelder(unittest.TestCase):
    """Codeprüfung 22.09. (M5): Eingabe TT.MM.JJJJ oder JJJJ-MM-TT, Speicherform immer
    JJJJ-MM-TT, Anzeige TT.MM.JJJJ - reine Funktionen ohne Datenbank."""

    def test_normalisiere_datum_akzeptiert_beide_formate(self):
        self.assertEqual(normalisiere_datum("2026-09-27"), "2026-09-27")
        self.assertEqual(normalisiere_datum("27.09.2026"), "2026-09-27")
        self.assertEqual(normalisiere_datum(" 7.9.2026 "), "2026-09-07")
        self.assertIsNone(normalisiere_datum(""))
        self.assertIsNone(normalisiere_datum(None))
        self.assertEqual(normalisiere_datum("29.02.2024"), "2024-02-29")  # Schaltjahr
        with self.assertRaises(ValueError):
            normalisiere_datum("29.02.2025")

    def test_normalisiere_datum_lehnt_ungueltiges_ab(self):
        for ungueltig in ("31.02.2026", "2026/09/27", "27.09.26", "morgen", "2026-9-27", "20260927"):
            with self.subTest(ungueltig=ungueltig), self.assertRaises(ValueError):
                normalisiere_datum(ungueltig)

    def test_datum_anzeige(self):
        self.assertEqual(datum_anzeige("2026-09-07"), "07.09.2026")
        self.assertEqual(datum_anzeige(None), "")
        # Nicht lesbarer Altbestand bleibt sichtbar, damit er korrigiert werden kann.
        self.assertEqual(datum_anzeige("irgendwann"), "irgendwann")


class TestTerminSync(unittest.TestCase):
    """Testet die eigentliche Kopierlogik des Austauschs zwischen einer SQLite-Termin-
    Datei und einem PostgreSQL-Termin-Schema (kopiere_termin_daten/
    importiere_ergebnisse_nach_startnummer, siehe Abschnittskommentar "Austausch
    zwischen einer SQLite-Termin-Datei (Desktop) und einem PostgreSQL-Termin-Schema
    (Web)" in db.py) - bewusst mit ZWEI SQLite-Verbindungen statt einer echten
    PostgreSQL-Datenbank, da diese Funktionen dialektunabhängig sind (arbeiten nur über
    bereits getestete Funktionen/portables SQL) und dadurch überall ohne installiertes
    psycopg2 laufen. Die dünnen, tatsächlich an PostgreSQL gebundenen Wrapper-Funktionen
    exportiere_termin_nach_postgres/importiere_ergebnisse_aus_postgres selbst werden
    zusätzlich in TestTerminverwaltungPostgres weiter unten geprüft."""

    def setUp(self):
        self.quelle_pfad = self._neue_temp_datei()
        self.ziel_pfad = self._neue_temp_datei()
        self.quelle = init_db(self.quelle_pfad)
        self.ziel = init_db(self.ziel_pfad)

    def tearDown(self):
        self.quelle.close()
        self.ziel.close()
        for pfad in (self.quelle_pfad, self.ziel_pfad):
            if os.path.exists(pfad):
                os.remove(pfad)

    @staticmethod
    def _neue_temp_datei() -> str:
        fd, pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(pfad)  # init_db soll die Datei selbst neu anlegen
        return pfad

    def test_keine_teilnahme_wird_nicht_kopiert(self):
        # Nutzerwunsch 02.10.2026: nicht erschienene Teilnehmer gar nicht ins Web übertragen.
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Da", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        fehlt = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Fehlt", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        setze_keine_teilnahme(self.quelle, fehlt, True)

        kopiere_termin_daten(self.quelle, self.ziel)

        self.assertEqual([t["nachname"] for t in list_teilnehmer(self.ziel)], ["Da"])

    def _l6_quelle(self, anzahl: int = 4) -> list[int]:
        """Quelle mit Veranstaltung, Ergebnissen, DQ und Notiz für die L6-Tests."""
        from db import setze_notiz

        set_veranstaltung(self.quelle, verein="Testverein", datum="2027-03-06")
        ids = []
        for nr in range(1, anzahl + 1):
            tid = add_teilnehmer(self.quelle, NeuerTeilnehmer(
                nachname=f"Muster{nr}", vorname="Ina", rufname_hund="Rex", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
            eintragen_ergebnis(self.quelle, tid, "Trümmerfeld", 50, 30)
            setze_notiz(self.quelle, tid, "Trümmerfeld", f"Notiz {nr}")
            ids.append(tid)
        setze_ergebnis_status(self.quelle, ids[0], True, False, dq_grund="sozialvertraeglichkeit", weitergeben=False)
        return ids

    def test_l6_export_mit_einem_commit(self):
        """L6 (Lasttest 12/2026, Marco 16.12.2026): der ganze Export ist eine Transaktion mit einem Commit."""
        class ZaehlVerbindung:
            def __init__(self, conn):
                self._conn, self.commits = conn, 0

            def commit(self):
                self.commits += 1
                self._conn.commit()

            def __getattr__(self, name):
                return getattr(self._conn, name)

        ids = self._l6_quelle()
        ziel = ZaehlVerbindung(self.ziel)
        zuordnung = kopiere_termin_daten(self.quelle, ziel)
        self.assertEqual(ziel.commits, 1)
        # Alles ist im Ziel angekommen (über eine zweite Verbindung gelesen, also wirklich committet).
        with closing(init_db(self.ziel_pfad)) as pruefen:
            verein, anzahl = get_veranstaltung(pruefen)["verein"], len(list_teilnehmer(pruefen))
            erster = get_ergebnis(pruefen, zuordnung[ids[0]])
        self.assertEqual((verein, anzahl), ("Testverein", len(ids)))
        self.assertEqual((erster["suche_truemmerfeld"], erster["disqualifiziert"], erster["dq_grund"],
                          erster["notiz_truemmerfeld"]), (50, 1, "sozialvertraeglichkeit", "Notiz 1"))

    def test_l6_fehler_mittendrin_hinterlaesst_nichts(self):
        """L6: Scheitert der Export beim dritten Ergebnis, bleibt im Ziel nichts davon (ganz oder gar nicht), und
        der ursprüngliche Fehler kommt beim Aufrufer an."""
        import db_sync

        self._l6_quelle()
        echt, aufrufe = db_sync.eintragen_ergebnis, []

        def mit_fehler(*args, **kwargs):
            aufrufe.append(args)
            if len(aufrufe) == 3:
                raise sqlite3.OperationalError("Verbindung unterbrochen")
            return echt(*args, **kwargs)

        with patch.object(db_sync, "eintragen_ergebnis", side_effect=mit_fehler):
            with self.assertRaises(sqlite3.OperationalError):
                kopiere_termin_daten(self.quelle, self.ziel)
        self.assertEqual(len(aufrufe), 3)
        self.assertEqual(list_teilnehmer(self.ziel), [])
        self.assertIsNone(get_veranstaltung(self.ziel))
        with closing(init_db(self.ziel_pfad)) as pruefen:
            self.assertEqual(list_teilnehmer(pruefen), [])

    def test_l6_ungueltige_skizze_rollt_den_export_nicht_zurueck(self):
        """L6: Eine Skizzen-Angabe außerhalb der LK (Teilnehmer danach umgestuft) wird wie bisher nur
        weggelassen. Sie darf die offene Transaktion nicht zurückrollen (setze_skizze hat _mit_rollback), sonst
        fehlten die vorher kopierten Teilnehmer."""
        from db import setze_skizze

        ids = self._l6_quelle(3)
        setze_skizze(self.quelle, ids[2], "Trümmerfeld", 9)
        self.quelle.execute("UPDATE teilnehmer SET disziplin = 'Behältnisstrecke', stufe = 3 WHERE id = ?", (ids[2],))
        self.quelle.execute("UPDATE ergebnisse SET position_behaeltnis = 10, kammer_behaeltnis = 5 "
                            "WHERE teilnehmer_id = ?", (ids[2],))
        self.quelle.execute("UPDATE teilnehmer SET stufe = 1 WHERE id = ?", (ids[2],))  # umgestuft
        self.quelle.commit()

        zuordnung = kopiere_termin_daten(self.quelle, self.ziel)

        with closing(init_db(self.ziel_pfad)) as pruefen:
            anzahl = len(list_teilnehmer(pruefen))
            letzter, erster = get_ergebnis(pruefen, zuordnung[ids[2]]), get_ergebnis(pruefen, zuordnung[ids[0]])
        self.assertEqual(anzahl, 3)
        self.assertEqual(letzter["position_truemmerfeld"], 9)  # gültige Angabe kopiert
        self.assertIsNone(letzter["position_behaeltnis"])  # ungültige weggelassen
        self.assertEqual(erster["suche_truemmerfeld"], 50)

    def test_rueckholen_laesst_keine_teilnahme_unberuehrt(self):
        # Hin- und Rückweg: der nicht übertragene Teilnehmer behält sein Desktop-Ergebnis,
        # der übertragene bekommt die Web-Ergebnisse.
        da = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Da", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        fehlt = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Fehlt", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        eintragen_ergebnis(self.quelle, fehlt, "Trümmerfeld", 40, 20)
        setze_keine_teilnahme(self.quelle, fehlt, True)
        kopiere_termin_daten(self.quelle, self.ziel)
        web_da = list_teilnehmer(self.ziel)[0]["id"]
        eintragen_ergebnis(self.ziel, web_da, "Trümmerfeld", 55, 35)

        bericht = importiere_ergebnisse_nach_startnummer(self.ziel, self.quelle)

        self.assertEqual(bericht.nicht_gefunden, [])
        self.assertEqual(get_ergebnis(self.quelle, da)["suche_truemmerfeld"], 55)
        self.assertEqual(get_ergebnis(self.quelle, fehlt)["suche_truemmerfeld"], 40)
        self.assertEqual(get_teilnehmer(self.quelle, fehlt)["keine_teilnahme"], 1)

    def test_kopiert_veranstaltung_und_teilnehmer(self):
        set_veranstaltung(
            self.quelle, verein="Testverein", ort="Testort", datum="2026-09-19",
            wertungsrichter_1="Richter A", wertungsrichter_5="Richter E",
            verband="BLV", meldestelle="Meldestelle X", angebotene_pruefungen="DK1,ED2-Trümmerfeld",
            startnummer_bereichsgroesse="25",
        )
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, bezahlt=True,
        ))

        kopiere_termin_daten(self.quelle, self.ziel)

        veranstaltung = get_veranstaltung(self.ziel)
        self.assertEqual(veranstaltung["verein"], "Testverein")
        self.assertEqual(veranstaltung["wertungsrichter_1"], "Richter A")
        self.assertEqual(veranstaltung["wertungsrichter_5"], "Richter E")
        self.assertEqual(veranstaltung["verband"], "BLV")
        self.assertEqual(veranstaltung["meldestelle"], "Meldestelle X")
        self.assertEqual(veranstaltung["angebotene_pruefungen"], "DK1,ED2-Trümmerfeld")
        self.assertEqual(veranstaltung["startnummer_bereichsgroesse"], "25")  # Verifikation V2

        ziel_teilnehmer = list_teilnehmer(self.ziel)
        self.assertEqual(len(ziel_teilnehmer), 1)
        self.assertEqual(ziel_teilnehmer[0]["nachname"], "Muster")
        self.assertEqual(ziel_teilnehmer[0]["startnummer"], 1)
        self.assertTrue(ziel_teilnehmer[0]["bezahlt"])

    def test_kopiert_bereits_vorhandene_ergebnisse_mit(self):
        teilnehmer_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, teilnehmer_id, "Trümmerfeld", 45, 25)

        id_zuordnung = kopiere_termin_daten(self.quelle, self.ziel)

        neue_id = id_zuordnung[teilnehmer_id]
        ergebnis = get_ergebnis(self.ziel, neue_id)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 45)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 25)

    def test_kopiert_disqualifikation_und_abbruch_mit_grund_mit(self):
        # Marco 18.11.2026: ein im Desktop gesetzter Status darf im Web nicht verschwinden.
        dq = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Dq", vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        abbruch = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Abbruch", vorname="B", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=2))
        normal = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Normal", vorname="C", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=3))
        setze_ergebnis_status(self.quelle, dq, True, False)
        setze_ergebnis_status(self.quelle, abbruch, False, True, abbruch_grund="krankheit")

        zuordnung = kopiere_termin_daten(self.quelle, self.ziel)

        e_dq, e_abbruch, e_normal = (get_ergebnis(self.ziel, zuordnung[i]) for i in (dq, abbruch, normal))
        self.assertEqual((e_dq["disqualifiziert"], e_dq["abbruch"], e_dq["abbruch_grund"]), (1, 0, None))
        self.assertEqual((e_abbruch["disqualifiziert"], e_abbruch["abbruch"], e_abbruch["abbruch_grund"]),
                         (0, 1, "krankheit"))
        self.assertEqual((e_normal["disqualifiziert"], e_normal["abbruch"]), (0, 0))

    def test_id_zuordnung_liefert_alte_und_neue_id(self):
        alte_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1,
        ))
        id_zuordnung = kopiere_termin_daten(self.quelle, self.ziel)
        self.assertEqual(len(id_zuordnung), 1)
        neue_id = id_zuordnung[alte_id]
        self.assertIsNotNone(get_teilnehmer(self.ziel, neue_id))

    def test_import_ueberschreibt_ergebnisse_im_ziel_nach_startnummer(self):
        # Quelle simuliert den PostgreSQL-Stand nach der Prüfung, Ziel die lokale
        # SQLite-Datei mit demselben Teilnehmer (aber einer anderen internen ID, wie
        # nach einem echten Export/Import über zwei unabhängige Datenbanken).
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Irrelevant", vorname="X", rufname_hund="Y", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=99,
        ))
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)

        ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(bericht.ohne_startnummer_uebersprungen, [])
        self.assertEqual(bericht.nicht_gefunden, ["99"])
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 50)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 30)

    def test_import_uebergeht_teilnehmer_ohne_startnummer(self):
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Ohne", vorname="Nummer", rufname_hund="Rex", art="DK", stufe=1,
        ))
        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)
        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(bericht.ohne_startnummer_uebersprungen, ["Ohne, Nummer"])

    def test_export_und_import_end_zu_end_ueber_sqlite(self):
        """Simuliert den kompletten Export/Import-Ablauf rein mit SQLite (ohne die
        PostgreSQL-spezifische Terminverwaltung, die separat geprüft wird) - Teilnehmer
        kopieren, "am Prüfungstag" im Ziel Ergebnisse eintragen, danach zurück in die
        Quelle importieren."""
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1,
        ))
        kopiere_termin_daten(self.quelle, self.ziel)

        ziel_teilnehmer = list_teilnehmer(self.ziel)[0]
        for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            eintragen_ergebnis(self.ziel, ziel_teilnehmer["id"], disziplin, 40, 20)

        bericht = importiere_ergebnisse_nach_startnummer(self.ziel, self.quelle)
        self.assertEqual(bericht.aktualisiert, 1)

        quelle_teilnehmer = list_teilnehmer(self.quelle)[0]
        ergebnis = get_ergebnis(self.quelle, quelle_teilnehmer["id"])
        self.assertEqual(ergebnis["suche_truemmerfeld"], 40)
        self.assertEqual(ergebnis["suche_flaechensuche"], 40)
        self.assertEqual(ergebnis["suche_behaeltnis"], 40)

    def test_import_sammelt_fehler_und_macht_mit_naechstem_teilnehmer_weiter(self):
        # Fund "importiere_ergebnisse_nach_startnummer(): kein Teilbericht bei Fehler
        # mittendrin" (Codeprüfung 21.09.) - eintragen_ergebnis() committet pro
        # Teilnehmer einzeln; ein Fehler bei einem einzelnen Teilnehmer darf den Import
        # für die übrigen Teilnehmer nicht abbrechen, sondern landet im neuen
        # `fehler`-Feld des ImportBericht, während der nächste Teilnehmer trotzdem
        # übertragen wird.
        fehler_quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Fehler", vorname="Eins", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, fehler_quelle_id, "Trümmerfeld", 40, 20)
        ok_quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2,
        ))
        eintragen_ergebnis(self.quelle, ok_quelle_id, "Trümmerfeld", 45, 25)

        fehler_ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Fehler", vorname="Eins", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        ok_ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2,
        ))

        # eintragen_ergebnis() für den Fehler-Teilnehmer im Ziel künstlich scheitern
        # lassen (simuliert z. B. einen zwischenzeitlichen DB-Fehler), für alle anderen
        # normal durchreichen - die echte, unveränderte Funktion bleibt über die lokal
        # importierte Referenz erreichbar (patch() ersetzt nur das Attribut im db-Modul).
        echtes_eintragen_ergebnis = eintragen_ergebnis

        def _eintragen_ergebnis_mit_fehler(conn, teilnehmer_id, disziplin, suche, anzeige, **weiter):
            if teilnehmer_id == fehler_ziel_id:
                raise sqlite3.IntegrityError("simulierter Fehler")
            return echtes_eintragen_ergebnis(conn, teilnehmer_id, disziplin, suche, anzeige, **weiter)

        with patch_db("eintragen_ergebnis", side_effect=_eintragen_ergebnis_mit_fehler):
            bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(bericht.fehler, ["Fehler, Eins"])
        self.assertEqual(bericht.nicht_gefunden, [])
        ergebnis_ok = get_ergebnis(self.ziel, ok_ziel_id)
        self.assertEqual(ergebnis_ok["suche_truemmerfeld"], 45)
        self.assertEqual(ergebnis_ok["anzeige_truemmerfeld"], 25)

    def test_import_uebernimmt_nichts_bei_abweichendem_teilnehmer(self):
        # Codeprüfung 22.09. (M2): Startnummern wurden nach dem Veröffentlichen in der
        # Termin-Datei getauscht - die Ergebnisse dürfen NICHT still beim jeweils anderen
        # Teilnehmer landen, sondern werden als Abweichung gemeldet.
        for nr, name, hund, punkte in [(1, "Muster", "Rex", (50, 30)), (2, "Beispiel", "Bello", (40, 20))]:
            tid = add_teilnehmer(self.quelle, NeuerTeilnehmer(
                nachname=name, vorname="A", rufname_hund=hund, art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr,
            ))
            eintragen_ergebnis(self.quelle, tid, "Trümmerfeld", *punkte)
        ziel_ids = [
            add_teilnehmer(self.ziel, NeuerTeilnehmer(
                nachname=name, vorname="A", rufname_hund=hund, art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr,
            ))
            for nr, name, hund in [(2, "Muster", "Rex"), (1, "Beispiel", "Bello")]
        ]

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(len(bericht.abweichungen), 2)
        self.assertIn("Nr. 1", bericht.abweichungen[0])
        self.assertIn("Muster, A (Rex, Trümmer LK 1)", bericht.abweichungen[0])
        self.assertIn("Beispiel, A (Bello, Trümmer LK 1)", bericht.abweichungen[0])
        for ziel_id in ziel_ids:
            ergebnis = get_ergebnis(self.ziel, ziel_id)
            self.assertIsNone(ergebnis["suche_truemmerfeld"])

    def test_import_erkennt_abweichung_bei_art_oder_leistungsklasse(self):
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=2,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(len(bericht.abweichungen), 1)

    def test_import_ignoriert_gross_kleinschreibung_und_leerzeichen(self):
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname=" muster ", vorname="Anna", rufname_hund="REX", art="DK", stufe=1, startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1,
        ))

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(bericht.abweichungen, [])
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 50)

    def test_import_meldet_im_web_leere_disziplin_und_behaelt_zielwert(self):
        # Codeprüfung 22.09., G2: Disziplin im Web leer, in der Termin-Datei gefüllt - der
        # Wert der Termin-Datei bleibt erhalten, wird aber im Bericht gemeldet.
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=5,
        ))
        eintragen_ergebnis(self.quelle, quelle_id, "Flächensuche", 50, 30)
        ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=5,
        ))
        eintragen_ergebnis(self.ziel, ziel_id, "Trümmerfeld", 45, 30)

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(
            bericht.im_web_leer,
            ["Nr. 5 Muster, Anna – Trümmerfeld: in der Web-Erfassung leer, "
             "in der Termin-Datei 45/30 (beibehalten)"],
        )
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 45)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 30)
        self.assertEqual(ergebnis["suche_flaechensuche"], 50)

    def test_import_im_web_leer_bleibt_leer_ohne_zielwert(self):
        # Beide Seiten leer bzw. Web gefüllt: kein Hinweis (Codeprüfung 22.09., G2).
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        eintragen_ergebnis(self.ziel, ziel_id, "Trümmerfeld", 10, 10)

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(bericht.im_web_leer, [])
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 50)

    def test_import_im_web_leer_nicht_bei_abweichendem_teilnehmer(self):
        # Nicht zuordenbare Teilnehmer landen nur in `abweichungen`, nicht zusätzlich in
        # `im_web_leer` (Codeprüfung 22.09., G2).
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1,
        ))
        ziel_id = add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Beispiel", vorname="Bea", rufname_hund="Bello", art="DK", stufe=1, startnummer=1,
        ))
        eintragen_ergebnis(self.ziel, ziel_id, "Trümmerfeld", 45, 30)

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(len(bericht.abweichungen), 1)
        self.assertEqual(bericht.im_web_leer, [])


class TestZuordnungOhneStartnummer(unittest.TestCase):
    """UX-Test Container 25.12.2026 (G1, T1, H2): Holen ohne Startnummer und der Bericht mit alten und neuen Werten."""

    def setUp(self):
        self.web, self.datei = init_db(":memory:"), init_db(":memory:")
        self.addCleanup(self.web.close)
        self.addCleanup(self.datei.close)

    @staticmethod
    def _starter(conn, nummer=None, nachname="Muster", vorname="Anna", hund="Rex", pruefung=("DK", 1, None), punkte=None):
        tid = add_teilnehmer(conn, NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=pruefung[0], stufe=pruefung[1],
            disziplin=pruefung[2], startnummer=nummer))
        if punkte:
            eintragen_ergebnis(conn, tid, pruefung[2] or "Trümmerfeld", *punkte)
        return tid

    def _punkte(self, tid):
        e = get_ergebnis(self.datei, tid)
        return next(((e[s], e[a]) for s, a in DISZIPLIN_SPALTEN.values() if e[s] is not None), None)

    def _liste(self):
        return [dict(t, ergebnis=get_ergebnis(self.web, t["id"])) for t in list_teilnehmer(self.web)]

    def test_fehlende_nummer_auf_einer_oder_beiden_seiten(self):
        for im_web, in_datei in ((None, None), (None, 7), (7, None)):
            with self.subTest(im_web=im_web, in_datei=in_datei):
                self.setUp()
                self._starter(self.web, im_web, nachname="  MUSTER ", hund="Asta  vom Tal", punkte=(47, 36))
                tid = self._starter(self.datei, in_datei, hund="asta vom tal")
                bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
                self.assertEqual(self._punkte(tid), (47, 36))
                self.assertEqual((bericht.aktualisiert, bericht.ohne_nummer_zugeordnet, bericht.vollstaendig), (1, 1, True))
                self.assertEqual((bericht.ohne_startnummer_uebersprungen, bericht.nicht_gefunden, bericht.abweichungen), ([], [], []))

    def test_nummer_inzwischen_an_jemand_anderen_vergeben(self):
        self._starter(self.web, 7, punkte=(47, 36))
        anna = self._starter(self.datei, None)
        andere = self._starter(self.datei, 7, nachname="Beispiel", hund="Asta")
        self.assertTrue(importiere_ergebnisse_nach_startnummer(self.web, self.datei).vollstaendig)
        self.assertEqual((self._punkte(anna), self._punkte(andere)), ((47, 36), None))

    def test_zwei_verschiedene_nummern_bleiben_eine_abweichung(self):
        self._starter(self.web, 7, punkte=(47, 36))
        anna = self._starter(self.datei, 8)
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual((bericht.nicht_gefunden, self._punkte(anna)), (["7"], None))
        self.assertEqual(bericht.nicht_zugeordnet, [
            "Nr. 7 Muster, Anna (Rex, DK LK 1): Trümmerfeld 47/36 – Startnummer 7 gibt es in dieser Datei nicht; "
            "Muster hat hier die Startnummer 8"])
        self.assertFalse(bericht.vollstaendig)

    def test_vertauschte_nummern_bei_gleichem_nachnamen_und_hund(self):
        """Der Vorname entscheidet, wenn beide Personen auf beiden Seiten stehen; sonst gilt er als berichtigt."""
        for nummer, vorname, punkte in ((1, "Anna", (10, 5)), (2, "Ina", (20, 6))):
            self._starter(self.web, nummer, vorname=vorname, punkte=punkte)
        ids = [self._starter(self.datei, 2, vorname="Anna"), self._starter(self.datei, 1, vorname="Ina")]
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual([self._punkte(i) for i in ids], [None, None])
        self.assertEqual((len(bericht.abweichungen), len(bericht.nicht_zugeordnet)), (2, 2))
        self.setUp()  # Anna ist abgemeldet, Ina hat jetzt ihre Nummer
        self._starter(self.web, 1, vorname="Anna", punkte=(10, 5))
        self._starter(self.web, None, vorname="Ina", punkte=(20, 6))
        ina = self._starter(self.datei, 1, vorname="Ina")
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual((self._punkte(ina), len(bericht.nicht_zugeordnet)), ((20, 6), 1))
        self.setUp()
        self._starter(self.web, 1, vorname="Ana", punkte=(10, 5))
        berichtigt = self._starter(self.datei, 1, vorname="Anna")
        importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual(self._punkte(berichtigt), (10, 5))

    def test_mehrdeutig_keine_teilnahme_und_fehlender_hund(self):
        def doppelt_in_datei():
            return [self._starter(self.datei), self._starter(self.datei, 3)]

        def doppelt_im_web():
            self._starter(self.web, 9)
            return [self._starter(self.datei)]

        def keine_teilnahme():
            tid = self._starter(self.datei)
            setze_keine_teilnahme(self.datei, tid, True)
            return [tid]

        def zweiter_start():
            return [self._starter(self.datei, pruefung=("ED", 1, "Trümmerfeld")), self._starter(self.datei, hund="Asta")]

        for lage, grund in ((doppelt_in_datei, "mehrfach"), (doppelt_im_web, "mehrfach"),
                            (keine_teilnahme, "„keine Teilnahme“"), (zweiter_start, "keine Startnummer")):
            with self.subTest(lage.__name__):
                self.setUp()
                self._starter(self.web, punkte=(47, 36))
                ids = lage()
                bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
                self.assertEqual([self._punkte(i) for i in ids], [None] * len(ids))
                self.assertEqual(len(bericht.nicht_zugeordnet), 1)
                self.assertIn("Muster, Anna (Rex, DK LK 1): Trümmerfeld 47/36", bericht.nicht_zugeordnet[0])
                self.assertIn(grund, bericht.nicht_zugeordnet[0])

    def test_ohne_eintrag_im_web_ist_nichts_offen(self):
        self._starter(self.web)
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual((bericht.nicht_zugeordnet, bericht.ohne_startnummer_uebersprungen), ([], ["Muster, Anna"]))
        self.assertEqual(bericht.nicht_zugeordnet_leer, ["Muster, Anna (Rex, DK LK 1) – keine Startnummer"])
        self.assertTrue(bericht.vollstaendig)

    def test_nicht_zugeordnet_nennt_auch_status_und_notiz(self):
        tid = self._starter(self.web)
        setze_ergebnis_status(self.web, tid, False, True, abbruch_grund=None, weitergeben=False)
        setze_notiz(self.web, tid, "Flächensuche", "Wind  von\nlinks")
        text, = importiere_ergebnisse_nach_startnummer(self.web, self.datei).nicht_zugeordnet
        self.assertIn("Abbruch, Notiz Flächensuche: „Wind von links“", text)

    def test_bericht_nennt_alte_und_neue_werte(self):
        """H2: ersetzte Werte getrennt von neu hinzugekommenen."""
        self._starter(self.web, 1, punkte=(47, 36))
        self._starter(self.web, 2, nachname="Neu", punkte=(30, 20))
        gleich = self._starter(self.web, 3, nachname="Gleich", punkte=(11, 12))
        self._starter(self.datei, 1, punkte=(40, 20))
        self._starter(self.datei, 2, nachname="Neu")
        self._starter(self.datei, 3, nachname="Gleich", punkte=(11, 12))
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual(bericht.ersetzt, ["Nr. 1 Muster, Anna – Trümmerfeld: 40/20 → 47/36"])
        self.assertEqual(bericht.neu_eingetragen, ["Nr. 2 Neu, Anna – Trümmerfeld: 30/20"])
        self.assertEqual((bericht.aktualisiert, bericht.unveraendert), (2, 1))
        setze_notiz(self.web, gleich, "Trümmerfeld", "neu")
        setze_notiz(self.datei, list_teilnehmer(self.datei)[2]["id"], "Trümmerfeld", "alt")
        self.assertEqual(importiere_ergebnisse_nach_startnummer(self.web, self.datei).ersetzt,
                         ["Nr. 3 Gleich, Anna – Notiz Trümmerfeld: „alt“ → „neu“"])

    def test_zufall_nie_zum_falschen_teilnehmer(self):
        """Erfundene Termine mit vielen Gleichnamigen. Nach dem Veröffentlichen ändert sich die Datei; danach darf jeder
        Web-Wert nur beim wahren Teilnehmer stehen, sonst steht er im Bericht. Wer der wahre ist, weiß nur der Test."""
        import random

        pruefungen = [("DK", 1, None), ("ED", 1, "Trümmerfeld"), ("ED", 1, "Flächensuche"), ("ED", 2, "Trümmerfeld")]
        ueber_namen = offen = gefragt = 0
        for lauf in range(250):
            zufall = random.Random(lauf)
            self.web.close()
            self.datei.close()
            self.web, self.datei = init_db(":memory:"), init_db(":memory:")
            nummern = zufall.sample(range(1, 60), 40)
            person, im_web = {}, {}  # Datei-ID -> Person; Web-ID -> (Datei-ID, Punkte)

            def neu(nummer, person=person, zufall=zufall):
                wer = (zufall.choice(["Muster", "Beispiel"]), zufall.choice(["Anna", "Ina"]), zufall.choice(["Rex", "Asta"]),
                       zufall.choice(pruefungen))
                person[self._starter(self.datei, nummer, *wer[:3], pruefung=wer[3])] = wer

            for _ in range(zufall.randint(2, 9)):
                neu(nummern.pop() if zufall.random() < 0.6 else None)
            for tid in list(person):
                if zufall.random() < 0.1:
                    setze_keine_teilnahme(self.datei, tid, True)
            alte_nummer = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.datei)}
            for i, (alt, web_id) in enumerate(kopiere_termin_daten(self.datei, self.web).items()):
                if zufall.random() < 0.85:
                    im_web[web_id] = (alt, (i + 1, i + 1))
                    eintragen_ergebnis(self.web, web_id, person[alt][3][2] or "Trümmerfeld", i + 1, i + 1)
            wer_im_web = dict(person)  # `person` geht ab hier mit den Berichtigungen in der Datei mit
            for _ in range(zufall.randint(0, 6)):  # was in der Datei seither geschah
                da = [t for t in list_teilnehmer(self.datei)]
                was = zufall.choice(["neu", "loeschen", "nummer", "tausch", "fehlt", "schreibweise"] + ["tippfehler"] * 4)
                if was == "neu" or len(da) < 2:
                    neu(nummern.pop() if zufall.random() < 0.5 else None)
                    continue
                a, b = zufall.sample(da, 2)
                if was == "loeschen":
                    delete_teilnehmer(self.datei, a["id"])
                elif was == "nummer":
                    self.datei.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?",
                                       (nummern.pop() if zufall.random() < 0.6 else None, a["id"]))
                elif was == "tausch":
                    self.datei.execute("UPDATE teilnehmer SET startnummer = NULL WHERE id = ?", (a["id"],))
                    self.datei.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (a["startnummer"], b["id"]))
                    self.datei.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (b["startnummer"], a["id"]))
                elif was == "fehlt":
                    setze_keine_teilnahme(self.datei, a["id"], not a["keine_teilnahme"])
                elif was == "tippfehler":
                    n, v, h, p = person[a["id"]]
                    n, h = zufall.choice([(n + "x", h), (n, h + "x"), (n, h + "x"), (n + "x", h + "x")])
                    person[a["id"]] = n, v, h, p
                    self.datei.execute("UPDATE teilnehmer SET nachname = ?, rufname_hund = ? WHERE id = ?", (n, h, a["id"]))
                else:
                    self.datei.execute("UPDATE teilnehmer SET nachname = ?, rufname_hund = ? WHERE id = ?",
                                       (f" {a['nachname'].upper()} ", a["rufname_hund"].lower(), a["id"]))
            self.datei.commit()

            zweite = init_db(":memory:")
            self.addCleanup(zweite.close)
            self.datei.backup(zweite)
            dritte = init_db(":memory:")
            self.addCleanup(dritte.close)
            self.datei.backup(dritte)
            bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
            self.assertEqual(importiere_ergebnisse_aus_liste(zweite, self._liste()), bericht)
            jetzt = {t["id"]: t for t in list_teilnehmer(self.datei)}
            angekommen = {self._punkte(tid): tid for tid in jetzt if self._punkte(tid)}
            for alt, punkte in im_web.values():
                ziel = angekommen.pop(punkte, None)
                if ziel is None:
                    offen += 1
                    self.assertTrue(any(f" {punkte[0]}/{punkte[1]} – " in z for z in bericht.nicht_zugeordnet), (lauf, bericht))
                    continue
                if ziel == alt:
                    ueber_namen += alte_nummer[alt] is None or jetzt[ziel]["startnummer"] is None
                    continue
                gleiche_nummer = alte_nummer[alt] is not None and alte_nummer[alt] == jetzt[ziel]["startnummer"]
                if person[ziel] == wer_im_web[alt]:
                    # Zwei gleichlautende Meldungen: Dann zählt die Nummer, ohne sie nur, wenn die alte weg ist
                    # oder inzwischen anders heißt (dieselbe Person mit demselben Hund wurde noch einmal gemeldet).
                    self.assertTrue(gleiche_nummer or alt not in jetzt or person[alt] != wer_im_web[alt], lauf)
                else:
                    # Bleibt möglich wie bisher: gleiche Nummer, nur der Vorname anders, und keiner der beiden steht auch
                    # auf der anderen Seite. Das sieht genauso aus wie ein berichtigter Vorname.
                    self.assertTrue(gleiche_nummer, lauf)
                    self.assertNotIn(person[ziel], [wer_im_web[a] for a, _p in im_web.values()], lauf)
                    self.assertNotIn(wer_im_web[alt], [person[i] for i in jetzt], lauf)
                    self.assertEqual(person[ziel][0::2], wer_im_web[alt][0::2], lauf)
            self.assertEqual(angekommen, {}, lauf)
            self.assertEqual(len(bericht.nicht_zugeordnet), sum(self._punkte_offen(p) for _a, p in im_web.values()), lauf)

            # Alles bestätigen, wonach das Programm fragt: Nur diese Starts bekommen zusätzlich etwas.
            fragen = moegliche_berichtigungen(dritte, self._liste())
            gefragt += len(fragen)
            self.assertEqual((len(fragen), bericht.berichtigt), (bericht.nachfrage_moeglich, []), lauf)
            mit_ja = importiere_ergebnisse_aus_liste(dritte, self._liste(), fragen)
            self.assertEqual((len(mit_ja.berichtigt), mit_ja.nachfrage_moeglich), (len(fragen), 0), lauf)
            nach_nummer = {alte_nummer[alt]: (alt, punkte) for alt, punkte in im_web.values() if alte_nummer[alt] is not None}
            ziele = {}
            for b in fragen:
                alt, punkte = nach_nummer[b.web[0]]
                ziele[b.ziel_id] = punkte
                self.assertEqual(b.datei[0], b.web[0], lauf)
                if b.ziel_id != alt:  # die Nummer hat jetzt jemand anderes: nur, wenn das nicht zu erkennen ist
                    self.assertNotIn(person[b.ziel_id], wer_im_web.values(), lauf)
                    self.assertNotIn(wer_im_web[alt], [person[i] for i in jetzt], lauf)
            for tid in jetzt:
                e, ohne = get_ergebnis(dritte, tid), get_ergebnis(self.datei, tid)
                if tid in ziele:
                    suche, anzeige = DISZIPLIN_SPALTEN[jetzt[tid]["disziplin"] or "Trümmerfeld"]
                    self.assertEqual((e[suche], e[anzeige]), ziele[tid], lauf)
                    self.assertIsNone(self._punkte(tid), lauf)
                else:
                    self.assertEqual(e, ohne, lauf)
            nochmal = importiere_ergebnisse_aus_liste(dritte, self._liste())
            self.assertEqual((nochmal.aktualisiert, nochmal.berichtigt, nochmal.nachfrage_moeglich), (0, [], 0), lauf)
            self.assertEqual((nochmal.vollstaendig, nochmal.nicht_zugeordnet), (mit_ja.vollstaendig, mit_ja.nicht_zugeordnet), lauf)
        self.assertGreater(ueber_namen, 150)
        self.assertGreater(offen, 150)
        self.assertGreater(gefragt, 40)

    def _fragen(self):
        return moegliche_berichtigungen(self.datei, self._liste())

    def test_berichtigter_schreibfehler_wird_nur_mit_ja_uebernommen(self):
        """A7 (Marco 25.12.2026): Nummer, Vorname und Prüfung stimmen, Nachname ODER Hund weicht ab."""
        for feld, anders in (("Hund", {"hund": "Balu"}), ("Nachname", {"nachname": "Mustermann"})):
            with self.subTest(feld):
                self.setUp()
                self._starter(self.web, 12, hund="Balou", punkte=(47, 36))
                tid = self._starter(self.datei, 12, **{"hund": "Balou", **anders}, punkte=(40, 20))
                b, = self._fragen()
                self.assertEqual((b.feld, [str(a) for a in b.aenderungen]), (feld, ["Trümmerfeld: 40/20 → 47/36"]))
                self.assertEqual(b.abweichung, {"Hund": "Im Web Hund „Balou“, hier „Balu“",
                                                "Nachname": "Im Web Nachname „Muster“, hier „Mustermann“"}[feld])
                # sync_termin.py und der Browser-Weg fragen nicht: Abweichung wie bisher, mit Werten
                ohne = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
                self.assertEqual((self._punkte(tid), ohne.aktualisiert, ohne.nachfrage_moeglich), ((40, 20), 0, 1))
                self.assertEqual((len(ohne.abweichungen), ohne.vollstaendig), (1, False))
                self.assertIn("Trümmerfeld 47/36 – Startnummer 12 hat in dieser Datei", ohne.nicht_zugeordnet[0])
                ja = importiere_ergebnisse_aus_liste(self.datei, self._liste(), [b])
                self.assertEqual(self._punkte(tid), (47, 36))
                self.assertEqual((ja.aktualisiert, ja.ohne_nummer_zugeordnet, ja.nachfrage_moeglich, ja.vollstaendig), (1, 0, 0, True))
                self.assertEqual((ja.nicht_zugeordnet, ja.abweichungen, ja.nicht_gefunden), ([], [], []))
                self.assertEqual(ja.berichtigt, [f"Nr. 12 {b.datei[1]}, Anna: {b.abweichung}"])

    def test_bestaetigung_gilt_nur_fuer_den_gezeigten_stand(self):
        for was in ("web", "datei", "name"):
            with self.subTest(was):
                self.setUp()
                web = self._starter(self.web, 12, hund="Balou", punkte=(47, 36))
                tid = self._starter(self.datei, 12, hund="Balu", punkte=(40, 20))
                gezeigt = self._fragen()
                if was == "web":
                    eintragen_ergebnis(self.web, web, "Trümmerfeld", 48, 36)
                elif was == "datei":
                    eintragen_ergebnis(self.datei, tid, "Trümmerfeld", 41, 20)
                else:
                    self.datei.execute("UPDATE teilnehmer SET rufname_hund = 'Balo'")
                vorher = self._punkte(tid)
                bericht = importiere_ergebnisse_aus_liste(self.datei, self._liste(), gezeigt)
                self.assertEqual((self._punkte(tid), bericht.nachfrage_moeglich, bericht.vollstaendig), (vorher, 1, False))

    def test_keine_nachfrage_wenn_es_jemand_anderes_sein_kann(self):
        ed = ("ED", 1, "Trümmerfeld")

        def lage(im_web, in_datei):
            self.setUp()
            for conn, starter in ((self.web, im_web), (self.datei, in_datei)):
                for nummer, nachname, vorname, hund, pruefung in starter:
                    self._starter(conn, nummer, nachname, vorname, hund, pruefung, (nummer or 9, 5) if conn is self.web else None)

        dk = ("DK", 1, None)
        m = lambda nummer, hund, pruefung=dk, nachname="Muster", vorname="Anna": (nummer, nachname, vorname, hund, pruefung)  # noqa: E731
        for name, im_web, in_datei in (
                ("beides weicht ab", [m(1, "Balou")], [m(1, "Balu", nachname="Mustermann")]),
                ("auch der Vorname", [m(1, "Balou")], [m(1, "Balu", vorname="Ina")]),
                ("andere Prüfung", [m(1, "Balou")], [m(1, "Balu", ed)]),
                ("anderer Hund ohne Angabe", [m(1, "Balou")], [m(1, "")]),
                ("Web-Start steht in der Datei unter anderer Nummer", [m(1, "Balou")], [m(1, "Balu"), m(2, "Balou")]),
                ("Web-Start steht in der Datei ohne Nummer, doppelt", [m(1, "Balou")], [m(1, "Balu"), m(None, "Balou"), m(None, "Balou")]),
                ("Start der Datei steht im Web unter anderer Nummer", [m(1, "Balou"), m(2, "Balu")], [m(1, "Balu")]),
                ("zwei Hunde, Nummern getauscht", [m(1, "Rex"), m(2, "Asta")], [m(1, "Asta"), m(2, "Rex")]),
                ("getauscht, ein Hund berichtigt", [m(1, "Rex"), m(2, "Balou")], [m(1, "Balu"), m(2, "Rex")]),
                ("getauscht, beide Hunde berichtigt", [m(1, "Rexx"), m(2, "Balou")], [m(1, "Balu"), m(2, "Rex")]),
                ("getauscht, beide Nachnamen berichtigt", [m(1, "Rex", nachname="Ala"), m(2, "Rex", nachname="Bela")],
                 [m(1, "Rex", nachname="Bella"), m(2, "Rex", nachname="Alla")]),
                ("zwei Hunde zwischen zwei Prüfungen getauscht", [m(1, "Rex"), m(2, "Asta", ed)], [m(1, "Asta"), m(2, "Rex", ed)])):
            with self.subTest(name):
                lage(im_web, in_datei)
                self.assertEqual(self._fragen(), [])
                self.assertEqual(importiere_ergebnisse_nach_startnummer(self.web, self.datei).nachfrage_moeglich, 0)
        lage([m(1, "Balou"), m(2, "Balu", ed)], [m(1, "Balu"), m(2, "Balu", ed)])  # nur in einem von zwei Starts verschrieben
        self.assertEqual([b.web[0] for b in self._fragen()], [1])
        lage([m(1, "Balou")], [m(1, "Balu")])
        doppelt = self._liste() * 2  # nur eine fehlerhafte Antwort des Servers kann eine Nummer doppelt nennen
        self.assertEqual(moegliche_berichtigungen(self.datei, doppelt), [])
        doppelt[1].update(nachname="Vorlage", vorname="Ole")
        self.assertEqual(moegliche_berichtigungen(self.datei, doppelt), [])
        setze_keine_teilnahme(self.datei, 1, True)
        self.assertEqual(self._fragen(), [])

    def test_schreibfehler_erst_nach_dem_holen_berichtigt(self):
        """Steht der Web-Stand schon in der Datei (auch DQ, Abbruch, Notiz, Position), ist nichts offen und nichts zu fragen."""
        web = self._starter(self.web, 12, hund="Balou", punkte=(47, 36))
        tid = self._starter(self.datei, 12, hund="Balou")
        setze_notiz(self.web, web, "Trümmerfeld", "ruhig")
        setze_skizze(self.web, web, "Behältnisstrecke", 1)
        setze_ergebnis_status(self.web, web, False, True, abbruch_grund=None, weitergeben=False)
        self.assertTrue(importiere_ergebnisse_nach_startnummer(self.web, self.datei).vollstaendig)
        self.datei.execute("UPDATE teilnehmer SET rufname_hund = 'Balu'")
        bericht = importiere_ergebnisse_nach_startnummer(self.web, self.datei)
        self.assertEqual((bericht.aktualisiert, bericht.unveraendert, bericht.nachfrage_moeglich), (0, 1, 0))
        self.assertEqual((bericht.nicht_zugeordnet, bericht.abweichungen, bericht.berichtigt, bericht.vollstaendig), ([], [], [], True))
        self.assertEqual([b.aenderungen for b in self._fragen()], [()])
        for aendern in (lambda: setze_notiz(self.datei, tid, "Trümmerfeld", None),
                        lambda: setze_skizze(self.datei, tid, "Behältnisstrecke", 2),
                        lambda: setze_ergebnis_status(self.datei, tid, True, False, weitergeben=False),
                        lambda: eintragen_ergebnis(self.datei, tid, "Trümmerfeld", 1, 1)):
            aendern()
            b, = self._fragen()
            self.assertEqual(len(b.aenderungen), 1)
            self.assertFalse(importiere_ergebnisse_nach_startnummer(self.web, self.datei).vollstaendig)
            importiere_ergebnisse_aus_liste(self.datei, self._liste(), [b])
            self.assertEqual([x.aenderungen for x in self._fragen()], [()])

    def test_nur_ganze_zahlen_als_punkte(self):
        for wert in (True, 47.0, 47.5, "47", [47]):
            with self.subTest(wert=wert):
                self.setUp()
                self._starter(self.web, 1, punkte=(47, 36))
                tid = self._starter(self.datei, 1, punkte=(40, 20))
                liste = self._liste()
                liste[0]["ergebnis"].update(suche_truemmerfeld=wert, notiz_truemmerfeld="ruhig")
                bericht = importiere_ergebnisse_aus_liste(self.datei, liste)
                self.assertEqual((bericht.fehler, bericht.aktualisiert, bericht.vollstaendig), (["Muster, Anna"], 0, False))
                self.assertEqual((self._punkte(tid), get_ergebnis(self.datei, tid)["notiz_truemmerfeld"]), ((40, 20), None))

    def test_angaben_vom_server_stehen_kurz_in_einer_zeile(self):
        lang = "Zeile 1\nZeile 2\u2028\u202e" + "x" * 500
        self._starter(self.web, 1)
        self._starter(self.datei, 1, nachname="Beispiel")
        eintrag = self._liste()[0]
        werte = {"suche_truemmerfeld": lang, "anzeige_truemmerfeld": 10 ** 50, "notiz_truemmerfeld": lang}
        bericht = importiere_ergebnisse_aus_liste(self.datei, [
            dict(eintrag, nachname=lang, vorname=lang, rufname_hund=lang, disziplin=lang, art="ED", ergebnis=werte)])
        for text in (*bericht.nicht_zugeordnet, *bericht.abweichungen):
            self.assertTrue(text.isprintable() and len(text) < 700, text)
        self.web.execute("UPDATE teilnehmer SET rufname_hund = ? WHERE id = ?", (lang, self._starter(self.web, 2, nachname="Vorlage", punkte=(1, 1))))
        self._starter(self.datei, 2, nachname="Vorlage")
        b, = self._fragen()
        self.assertTrue(b.abweichung.isprintable() and len(b.abweichung) < 130, b.abweichung)

    def test_gleiche_nummer_mit_doppeltem_leerzeichen_ist_keine_abweichung(self):
        self._starter(self.web, 1, hund="Asta  vom Tal", punkte=(47, 36))
        tid = self._starter(self.datei, 1, hund="Asta vom Tal")
        self.assertTrue(importiere_ergebnisse_nach_startnummer(self.web, self.datei).vollstaendig)
        self.assertEqual(self._punkte(tid), (47, 36))

    def test_umlaut_anders_gespeichert_ist_keine_abweichung(self):
        import unicodedata
        for nummer in (1, None):  # mit Nummer und bei der Zuordnung über Name, Hund und Prüfung
            with self.subTest(nummer=nummer):
                self.setUp()
                self._starter(self.web, nummer, hund=unicodedata.normalize("NFD", "Bärbel"), punkte=(47, 36))
                tid = self._starter(self.datei, nummer, hund="Bärbel")
                self.assertTrue(importiere_ergebnisse_nach_startnummer(self.web, self.datei).vollstaendig)
                self.assertEqual(self._punkte(tid), (47, 36))

    def _punkte_offen(self, punkte) -> bool:
        return all(self._punkte(t["id"]) != punkte for t in list_teilnehmer(self.datei))


class TestWebBasis(unittest.TestCase):
    """Welcher Wert beim Holen gilt (Marco 25. und 26.12.2026): was seit dem letzten Mal geändert wurde, bei Änderungen auf beiden
    Seiten der Wert der Richter. Vergleichsbasis in der Termin-Datei, Nachfrage bei im Web
    gelöschten Punkten, mehrere Web-Termine zugleich. Web-Termine sind hier SQLite-Datenbanken mit einer Kennung."""

    T = "Trümmerfeld"

    def setUp(self):
        self.datei = self._db()
        set_veranstaltung(self.datei, verein="Testverein", datum="2027-05-01")
        self.anna = self._starter(1, "Alpha")
        self.web: dict[str, sqlite3.Connection] = {}
        self.upload_kennungen: dict[str, str] = {}  # was der Server zu jedem Termin abgelegt hat

    def _db(self):
        conn = init_db(":memory:")
        self.addCleanup(conn.close)
        return conn

    def _starter(self, nummer, nachname, **felder):
        return add_teilnehmer(self.datei, NeuerTeilnehmer(**{
            "nachname": nachname, "vorname": "Ina", "rufname_hund": "Rex", "art": "DK", "stufe": 1, "startnummer": nummer, **felder}))

    def _hochladen(self, kennung="k1", bestaetigt=True):
        """Wie das Desktop-Programm: vormerken, hochladen, Basis schreiben (`bestaetigt` False: vorher abgebrochen)."""
        self.upload_kennungen[kennung] = db.upload_vormerken(self.datei, db.hochgeladener_stand(self.datei)).kennung
        self.web[kennung] = self._db()
        kopiere_termin_daten(self.datei, self.web[kennung])
        if bestaetigt:
            self._zuordnen()

    def _stand(self, kennung):
        web = self.web[kennung]
        # über JSON, wie die Liste vom Server kommt
        liste = json.loads(json.dumps([dict(t, ergebnis=get_ergebnis(web, t["id"])) for t in list_teilnehmer(web)]))
        return db.web_stand(liste, kennung, kennung)

    def _zuordnen(self):
        for upload in db.uploads_lesen(self.datei):
            for kennung in self.web:
                db.basis_nach_upload(self.datei, upload, self._stand(kennung), self.upload_kennungen.get(kennung))

    def _holen(self, ja=(), nein=(), kennungen=None):
        self._zuordnen()
        return db.importiere_web_staende(self.datei, [self._stand(k) for k in kennungen or self.web], ja, nein)

    def _fragen(self):
        return db.offene_fragen(self.datei, [self._stand(k) for k in self.web])

    def _im_web(self, nachname, *punkte, kennung="k1"):
        tid = next(t["id"] for t in list_teilnehmer(self.web[kennung]) if t["nachname"] == nachname)
        eintragen_ergebnis(self.web[kennung], tid, self.T, *punkte)
        return tid

    def _punkte(self, tid=None):
        e = get_ergebnis(self.datei, tid or self.anna)
        return e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]

    def _kopie(self, quelle=None):
        kopie = self._db()
        (quelle or self.datei).backup(kopie)
        return kopie

    def test_entscheidung_je_wert(self):
        leer, a, b, c = (None, None), (40, 20), (47, 36), (0, 0)
        for datei, basis, web, art in (
                (a, a, a, "gleich"), (b, a, b, "gleich"), (b, a, a, "bleibt"), (leer, a, a, "bleibt"), (a, a, b, "web"),
                (a, a, c, "web"), (c, a, b, "beide"), (leer, a, b, "beide"), (a, a, leer, "geloescht"), (b, a, leer, "behalten"),
                (leer, a, leer, "gleich"), (leer, None, leer, "gleich"), (a, None, b, "web"), (a, None, leer, "leer"), (leer, None, a, "web"), (c, leer, a, "beide"),
                (a, leer, leer, "bleibt")):
            with self.subTest(datei=datei, basis=basis, web=web):
                e = db.entscheide("punkte:Trümmerfeld", datei, [db.WebWert(web, basis)])
                self.assertEqual((e.art, e.wert), (art, web if art in ("web", "beide") else None))
        # Notiz und Status: Auch das Löschen im Web ist eine Änderung, die gilt.
        self.assertEqual(db.entscheide("notiz:Trümmerfeld", ("x",), [db.WebWert((None,), ("x",))]).wert, (None,))
        self.assertEqual(db.entscheide("dq", (True, None), [db.WebWert((False, None), (True, None))]).wert, (False, None))
        for anzahl in (1, 2):  # ohne Basis löscht es nichts
            self.assertEqual(db.entscheide("dq", (True, None), [db.WebWert((False, None))] * anzahl).art, "leer")

    def test_entscheidung_bei_zwei_terminen_haengt_nicht_an_der_reihenfolge(self):
        leer, a, b, c = (None, None), (40, 20), (47, 36), (50, 30)
        w = db.WebWert
        for datei, web, art, wert in (
                (a, [w(b, a), w(a, a)], "web", b),  # nur in einem geändert
                (a, [w(b, a), w(b, a)], "web", b),
                (a, [w(b, a), w(c, a)], "widerspruch", None),
                (b, [w(b, a), w(c, a)], "widerspruch", None),
                (b, [w(b, b), w(c, a)], "widerspruch", None),  # der eine war schon geholt: gleiches Ergebnis wie zusammen
                (a, [w(leer, a), w(b, a)], "web", b),  # Punkte in den anderen Termin umgetragen
                (b, [w(b, b), w(a, a)], "gleich", None),
                (c, [w(a, a), w(b, b)], "bleibt", None),
                (a, [w(a, a), w(leer, None)], "gleich", None),
                (a, [w(leer, leer), w(leer, None)], "bleibt", None),  # aus dem einen ist bekannt, dass es hier dazukam
                (b, [w(b, b), w(a, None)], "widerspruch", None)):  # ob der ältere Wert neu ist, weiß niemand
            for reihenfolge in (web, web[::-1]):
                with self.subTest(datei=datei, web=reihenfolge):
                    e = db.entscheide("punkte:Trümmerfeld", datei, reihenfolge)
                    self.assertEqual((e.art, e.wert), (art, wert))

    def _anders(self, kennung, *neuere):
        return [a.wert for a in db.nicht_in_der_datei(self.datei, self._stand(kennung), neuere)]

    def _bewusst(self):
        anders = db.bewusst_abweichend(self.datei, self._stand("k1"))
        return None if anders is None else [wert for _ziel, _gruppe, wert in anders]

    def test_bewusst_abweichend_nur_wenn_holen_nichts_aendert(self):
        """Geholt und danach nur am PC geändert. Im Zweifel None: Dann gilt der Termin weiter als nicht geholt."""
        self._hochladen()
        self._im_web("Alpha", 30, 20)
        self.assertIsNone(self._bewusst())  # noch nicht geholt
        self._holen()
        self.assertEqual(self._bewusst(), [])
        eintragen_ergebnis(self.datei, self.anna, self.T, 31, 20)
        self.assertEqual(self._bewusst(), [(30, 20)])
        self._im_web("Alpha", 35, 20)
        self.assertIsNone(self._bewusst())  # neu im Web
        self._im_web("Alpha", 30, 20)
        self.assertEqual(self._bewusst(), [(30, 20)])
        kopie = self._kopie()
        eintragen_ergebnis(self.datei, self.anna, self.T, 5, 5)
        db.ergebnis_werte_wiederherstellen(self.datei, kopie, [(self.anna, self.T)])
        self.assertEqual(self._punkte(), (31, 20))
        self.assertIsNone(self._bewusst())  # derselbe Wert, aber aus einer Kopie
        kopie.backup(self.datei)
        self.assertEqual(self._bewusst(), [(30, 20)])
        db.delete_teilnehmer(self.datei, self.anna)
        self.assertIsNone(self._bewusst())  # gehört niemandem in der Datei mehr

    def test_im_neueren_termin_berichtigt_ist_erledigt(self):
        self._hochladen()
        self._im_web("Alpha", 30, 20)
        self._holen()
        self._hochladen("k2")
        self._im_web("Alpha", 40, 20, kennung="k2")
        self._holen()
        self._im_web("Alpha", 41, 20, kennung="k2")
        self._holen()
        self.assertEqual(self._punkte(), (41, 20))
        self.assertEqual((self._anders("k1"), self._anders("k1", "k2"), self._anders("k2", "k1")), ([(30, 20)], [], []))
        daneben, neuere = [self._stand("k1")], {"k1": ["k2"]}
        for staende, rest in ((["k1", "k2"], []), (["k2"], daneben), (["k1"], [self._stand("k2")])):
            with self.subTest(staende=staende):
                bericht = db.importiere_web_staende(self.datei, [self._stand(k) for k in staende], daneben=rest, neuere=neuere)
                self.assertEqual((bericht.bleibt, bericht.aktualisiert), ([], 0))
                self.assertEqual(db.importiere_web_staende(self.datei, [self._stand(k) for k in staende], daneben=rest).bleibt,
                                 ["Nr. 1 Alpha, Ina – Trümmerfeld: hier 41/20, im Web 30/20"])  # ohne die Reihenfolge: nennen
        kopie = self._kopie()  # Nach einem Wert aus einer Kopie lässt sich die Reihenfolge nicht mehr sagen.
        eintragen_ergebnis(self.datei, self.anna, self.T, 5, 5)
        db.ergebnis_werte_wiederherstellen(self.datei, kopie, [(self.anna, self.T)])
        self.assertEqual((self._punkte(), self._anders("k1", "k2")), ((41, 20), [(30, 20)]))
        kopie.backup(self.datei)
        self.assertEqual(self._anders("k1", "k2"), [])
        # Ein beschädigter Nachweis ist keiner.
        self.datei.execute("UPDATE web_basis SET werte = json_set(werte, '$.geholt', json('{\"punkte:Trümmerfeld\": [[41, 20], 5]}')) WHERE termin = 'k2'")
        self.assertEqual(self._anders("k1", "k2"), [(30, 20)])

    def test_spaeter_im_aelteren_termin_geaendert_ist_nicht_ueberholt(self):
        """Der neuere hat 30/20 ersetzt, nicht 35/20. Auch wenn der Nutzer dann den Wert der Datei behält."""
        self._hochladen()
        self._im_web("Alpha", 30, 20)
        self._holen()
        self._hochladen("k2")
        self._im_web("Alpha", 40, 20, kennung="k2")
        self._holen()
        self._im_web("Alpha", 35, 20)
        self.assertEqual(self._anders("k1", "k2"), [(35, 20)])  # noch nie geholt
        self._holen(ja=self._fragen())
        self.assertEqual((self._punkte(), self._anders("k1", "k2")), ((40, 20), [(35, 20)]))

    def test_nur_hochgeladen_ist_nicht_geholt(self):
        """40/20 kam aus dem dritten Termin; im zweiten stand es nur, weil es mit hochgeladen wurde."""
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._hochladen("k2")
        self._im_web("Alpha", 30, 20)
        self._holen()
        self._hochladen("k3")
        self._im_web("Alpha", 40, 20, kennung="k3")
        self._holen()
        self.assertEqual(self._punkte(), (40, 20))
        self.assertEqual((self._anders("k1", "k2"), self._anders("k1", "k3")), ([(30, 20)], []))

    def test_nur_ein_nachweislich_geholter_wert_ueberholt(self):
        """Zufällige Abläufe mit zwei Web-Terminen: Fehlt ein Wert aus dem älteren in der Liste, stand er schon in der Datei und wurde dort durch
        eine Eintragung aus dem neueren ersetzt; der Bericht nennt jeden anderen Unterschied."""
        zufall, erledigt, offen = random.Random(12), 0, 0
        for lauf in range(250):
            self.setUp()
            self._hochladen()
            verlauf = [((None, None), "pc")]  # was in der Datei stand, und woher
            for _schritt in range(zufall.randint(8, 16)):
                was = zufall.choice(["k1", "k2", "k2", "pc", *["holen"] * 7, "hochladen"])
                punkte = zufall.choice([(10, 10), (20, 20), (30, 20)])
                if was == "pc":
                    eintragen_ergebnis(self.datei, self.anna, self.T, *punkte)
                    verlauf.append((punkte, "pc"))
                elif was == "hochladen" and "k2" not in self.web:
                    self._hochladen("k2")
                elif was in self.web:
                    self._im_web("Alpha", *punkte, kennung=was)
                elif was == "holen":
                    vorher = self._punkte()
                    im_web = {k: next((e["suche_truemmerfeld"], e["anzeige_truemmerfeld"]) for _t, e in self._stand(k).paare) for k in self.web}
                    bericht = self._holen()
                    if self._punkte() != vorher:
                        verlauf.append((self._punkte(), {k for k, w in im_web.items() if w == self._punkte()}))
                    elif "k2" in self.web and not bericht.widersprueche:
                        for k in self.web:
                            for wert in self._anders(k):
                                self.assertIn(f"{wert[0]}/{wert[1]}", " ".join(bericht.bleibt), (lauf, k))
                if "k2" not in self.web:
                    continue
                ohne, mit = self._anders("k1"), self._anders("k1", "k2")
                offen += len(mit)
                if ohne != mit:
                    erledigt += 1
                    wert, woher = verlauf[-1]
                    # Von Hand noch einmal derselbe Wert getippt ändert daran nichts.
                    letzte = next(i for i in range(len(verlauf) - 1, -1, -1) if verlauf[i][0] == wert and "k2" in verlauf[i][1])
                    self.assertIn(ohne[0], [w for w, _woher in verlauf[:letzte]], (lauf, verlauf))
        self.assertGreater(erledigt, 20)
        self.assertGreater(offen, 50)

    def test_aenderung_am_pc_bleibt_und_steht_im_bericht(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        setze_ergebnis_status(self.datei, self.anna, True, False)
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        for _mal in range(2):
            bericht = self._holen()
            self.assertEqual(self._punkte(), (41, 21))
            self.assertEqual(get_ergebnis(self.datei, self.anna)["disqualifiziert"], 1)
            self.assertEqual(bericht.bleibt, ["Nr. 1 Alpha, Ina – Trümmerfeld: hier 41/21, im Web 40/20",
                                              "Nr. 1 Alpha, Ina – Disqualifikation: hier ja, im Web nein"])
            self.assertEqual((bericht.aktualisiert, bericht.vollstaendig), (0, True))

    def test_jeder_wert_fuer_sich(self):
        """Im Web die Punkte, am PC die Notiz: beides bleibt."""
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        setze_notiz(self.datei, self.anna, self.T, "vom PC")
        bericht = self._holen()
        self.assertEqual((self._punkte(), get_ergebnis(self.datei, self.anna)["notiz_truemmerfeld"]), ((47, 36), "vom PC"))
        self.assertEqual((bericht.neu_eingetragen, bericht.beide_geaendert), (["Nr. 1 Alpha, Ina – Trümmerfeld: 47/36"], []))

    def test_beide_geaendert_gilt_das_web_und_steht_oben(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        eintragen_ergebnis(self.datei, self.anna, self.T, 45, 30)
        bericht = self._holen()
        self.assertEqual(self._punkte(), (47, 36))
        self.assertEqual(bericht.abschnitte()[0], ("Im Web und hier geändert. Es gilt der Wert der Richter:",
                                                   ["Nr. 1 Alpha, Ina – Trümmerfeld: vorher hier 45/30, im Web 47/36"]))
        self.assertEqual(self._holen().abschnitte(), [])

    def test_ohne_basis_gilt_was_im_web_eingetragen_ist(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        setze_ergebnis_status(self.datei, self.anna, True, False)
        self.datei.execute("DROP TABLE web_basis")
        self._holen()
        self.assertEqual((self._punkte(), get_ergebnis(self.datei, self.anna)["disqualifiziert"]), ((47, 36), 1))
        eintragen_ergebnis(self.datei, self.anna, self.T, 48, 36)  # ab jetzt gibt es eine
        self._holen()
        self.assertEqual(self._punkte(), (48, 36))

    def test_im_web_geloeschte_punkte_werden_erfragt(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._im_web("Alpha", None, None)
        frage, = self._fragen()
        self.assertEqual(frage.text, "Nr. 1 Alpha, Ina – Trümmerfeld: im Web gelöscht, hier 40/20")
        # Ohne Frage (Browser, Kommandozeile): bleibt, wird genannt und später doch noch gefragt.
        bericht = self._holen()
        self.assertEqual((self._punkte(), bericht.im_web_geloescht, self._fragen()), ((40, 20), [frage.text], [frage]))
        kopie = self._kopie()
        bericht = self._holen(ja=[frage])
        self.assertEqual((self._punkte(), bericht.ersetzt, bericht.im_web_geloescht),
                         ((None, None), ["Nr. 1 Alpha, Ina – Trümmerfeld: 40/20 → gelöscht"], []))
        self.assertEqual((self._fragen(), self._holen().abschnitte()), ([], []))
        self.datei = kopie
        self.assertEqual(self._holen(nein=[frage]).im_web_geloescht, [frage.text])
        self.assertEqual((self._punkte(), self._fragen()), ((40, 20), []))  # nicht jedes Mal neu
        # UX-Test 27.12.2026: Beim nächsten Holen hieß es „hier geändert“, obwohl niemand etwas geändert hatte.
        bericht = self._holen()
        self.assertEqual((bericht.im_web_geloescht, bericht.bleibt), ([frage.text], []))
        self.assertEqual(dict(bericht.abschnitte())["Im Web gelöscht, hier behalten:"], [frage.text])
        self.assertTrue(db.holen_vorschau(self.datei, [self._stand("k1")]).nichts_neues)
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)  # jetzt wirklich hier geändert
        self.assertEqual((self._holen().bleibt, self._fragen()), (["Nr. 1 Alpha, Ina – Trümmerfeld: hier 41/21, im Web nichts"], []))
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._im_web("Alpha", 30, 10)
        self._holen()
        self._im_web("Alpha", None, None)  # erst ein neuer Stand fragt wieder
        self.assertEqual(self._fragen()[0].punkte, (30, 10))

    def test_geaenderte_punkte_werden_nicht_zum_loeschen_angeboten(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._im_web("Alpha", None, None)
        frage, = self._fragen()
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        self.assertEqual(self._fragen(), [])
        bericht = self._holen(ja=[frage])  # die Antwort galt einem anderen Stand
        self.assertEqual((self._punkte(), bericht.im_web_geloescht, bericht.bleibt, bericht.neu_geloescht), ((41, 21), [
            "Nr. 1 Alpha, Ina – Trümmerfeld: im Web gelöscht, hier steht inzwischen 41/21, bleibt"], [], 1))
        bericht = self._holen()  # beim nächsten Mal schon bekannt
        self.assertEqual((bericht.im_web_geloescht, bericht.bleibt, bericht.neu_geloescht),
                         (["Nr. 1 Alpha, Ina – Trümmerfeld: im Web gelöscht, hier 41/21"], [], 0))

    def test_stehen_gebliebener_wert_ist_keine_aenderung_am_pc(self):
        """Gelöscht, behalten, neu eingetragen: Am PC hat niemand etwas geändert."""
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._im_web("Alpha", None, None)
        self._holen(nein=self._fragen())
        self._im_web("Alpha", 50, 30)
        vorschau = db.holen_vorschau(self.datei, [self._stand("k1")])
        self.assertEqual((vorschau.beide, vorschau.ersetzt), (0, 1))
        anders = self._kopie()
        bericht = self._holen()
        self.assertEqual((bericht.beide_geaendert, bericht.ersetzt), ([], ["Nr. 1 Alpha, Ina – Trümmerfeld: 40/20 → 50/30"]))
        self.datei = anders  # hat doch jemand geändert, steht es wieder dort
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        self.assertEqual(len(self._holen().beide_geaendert), 1)

    def _listen(self):
        v = db.holen_vorschau(self.datei, [self._stand(k) for k in self.web])
        return v.eigene, v.vielleicht_eigene, v.ersetzungen

    def test_vorschau_trennt_eigene_aenderungen(self):
        """Für die Vorauswahl beim Holen (28.12.2026): Was am PC geändert oder geleert wurde, ist die eigene Änderung."""
        a, b, c, leer = (40, 20), (41, 21), (50, 30), (None, None)
        zeile = "Nr. 1 Alpha, Ina – Trümmerfeld: "
        for vorher, am_pc, im_web, erwartet in (
                (a, a, c, ([], [], [zeile + "40/20 → 50/30"])),  # nur das Web
                (a, b, c, ([zeile + "41/21 → 50/30"], [], [])),
                (a, leer, c, ([zeile + "leer → 50/30"], [], [])),
                (leer, b, c, ([zeile + "41/21 → 50/30"], [], [])),
                (leer, leer, c, ([], [], [])),  # nur neu
                (a, b, a, ([], [], []))):  # nur am PC: bleibt
            with self.subTest(vorher=vorher, am_pc=am_pc, im_web=im_web):
                self.setUp()
                eintragen_ergebnis(self.datei, self.anna, self.T, *vorher)
                self._hochladen()
                eintragen_ergebnis(self.datei, self.anna, self.T, *am_pc)
                self._im_web("Alpha", *im_web)
                self.assertEqual(self._listen(), erwartet)
                if not any(erwartet[0]):
                    continue
                self.datei.execute("DELETE FROM web_basis")  # Ausgangsstand unbekannt
                self.assertEqual(self._listen(), ([], [z for z in erwartet[0] if "leer" not in z], []))

    def test_vorschau_trennt_je_wert_und_nicht_je_teilnehmer(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        db.setze_notiz(self.datei, self.anna, self.T, "alt")
        self._hochladen()
        tid = self._im_web("Alpha", 50, 30)
        db.setze_notiz(self.web["k1"], tid, self.T, "Web")
        db.setze_ergebnis_status(self.web["k1"], tid, False, True)
        db.setze_notiz(self.datei, self.anna, self.T, "PC")
        db.setze_ergebnis_status(self.datei, self.anna, True, False)
        eigene, unklar, rest = self._listen()
        self.assertEqual((len(eigene), unklar, rest), (1, [], [
            "Nr. 1 Alpha, Ina – Trümmerfeld: 40/20 → 50/30", "Nr. 1 Alpha, Ina – disqualifiziert → disqualifiziert und Abbruch"]))  # die eigene bleibt
        self.assertIn("Notiz Trümmerfeld", eigene[0])

    def test_vorschau_status_am_pc_geaendert(self):
        db.setze_ergebnis_status(self.datei, self.anna, False, True)
        self._hochladen()
        tid = self._im_web("Alpha", 1, 1)
        db.setze_ergebnis_status(self.datei, self.anna, False, False)  # am PC zurückgenommen
        db.setze_ergebnis_status(self.web["k1"], tid, False, True, abbruch_grund=next(iter(db.ABBRUCH_GRUENDE)))
        eigene, unklar, rest = self._listen()
        self.assertEqual((len(eigene), unklar, rest), (1, [], []))

    def test_vorschau_stehen_gebliebener_wert_ist_vielleicht_eigen(self):
        """Im Web gelöscht, hier geblieben: Ob ihn der Nutzer geändert hatte, steht nirgends mehr."""
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        self._im_web("Alpha", None, None)
        self._holen()
        self._im_web("Alpha", 50, 30)
        self.assertEqual(self._listen(), ([], ["Nr. 1 Alpha, Ina – Trümmerfeld: 41/21 → 50/30"], []))

    def test_uebernommen_wird_nur_was_gezeigt_wurde(self):
        """Ein zweites Programmfenster ändert die Datei nach der Vorschau."""
        beta = self._starter(2, "Beta")
        self._hochladen()
        self._im_web("Alpha", 50, 30)
        stand = [self._stand("k1")]
        gezeigt = db.holen_vorschau(self.datei, stand)
        eintragen_ergebnis(self.datei, beta, self.T, 7, 7)  # betrifft das Holen nicht
        ohne = self._kopie()
        eintragen_ergebnis(self.datei, self.anna, self.T, 11, 11)
        with self.assertRaises(db.DateiGeaendert):
            db.importiere_web_staende(self.datei, stand, gezeigt=gezeigt, merken=True)
        self.assertEqual((self._punkte(), db.offener_bericht(self.datei), self.datei.in_transaction), ((11, 11), None, False))
        db.importiere_web_staende(self.datei, stand, gezeigt=db.holen_vorschau(self.datei, stand))
        self.assertEqual(self._punkte(), (50, 30))
        self.datei = ohne
        self.assertEqual(db.importiere_web_staende(self.datei, stand, gezeigt=gezeigt).fehler, [])
        self.assertEqual(self._punkte(), (50, 30))

    def test_aenderung_mitten_im_uebernehmen(self):
        """Zwischen dem Vergleich und dem Schreiben eines Teilnehmers: Er bleibt, wie er ist, und das Holen gilt als unvollständig."""
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "t.sqlite")
            self.datei = init_db(pfad)
            set_veranstaltung(self.datei, verein="Testverein", datum="2027-05-01")
            self.anna = self._starter(1, "Alpha")
            self._starter(2, "Beta")
            self._hochladen()
            self._im_web("Alpha", 50, 30)
            self._im_web("Beta", 51, 31)
            zweites = init_db(pfad)
            zweites.execute("PRAGMA busy_timeout = 0")
            echt, gesperrt = db.schreibsperre, []

            def sperre(conn):
                if not gesperrt:
                    eintragen_ergebnis(zweites, self.anna, self.T, 11, 11)
                echt(conn)
                with self.assertRaises(sqlite3.OperationalError):  # ab hier kommt niemand mehr dazwischen
                    eintragen_ergebnis(zweites, self.anna, self.T, 12, 12)
                gesperrt.append(1)

            stand = [self._stand("k1")]
            try:
                with patch("db_sync.schreibsperre", sperre):
                    bericht = db.importiere_web_staende(self.datei, stand, gezeigt=db.holen_vorschau(self.datei, stand), merken=True)
                self.assertEqual((self._punkte(), bericht.aktualisiert, bericht.vollstaendig, len(gesperrt)), ((11, 11), 1, False, 2))
                self.assertIn("Alpha, Ina: hat sich währenddessen", bericht.fehler[0])
                self.assertEqual(db.holen_vorschau(self.datei, stand).beide, 1)  # beim nächsten Holen wieder dabei
            finally:
                zweites.close()
                self.datei.close()

    def test_unpassende_inhalte_der_merktabellen(self):
        """Unlesbare Einträge gelten als nicht vorhanden."""
        brauchbar = json.dumps({"neu_eingetragen": ["Zeile"], "aktualisiert": ["ja"]})
        inhalte = [("a", brauchbar), (1, brauchbar), (None, "kein JSON"), (2.5, "[1, 2]"), (b"x", "[" * 5000), (3, None),
                   (4, '{"ersetzt": "Text"}'), (5, b"\xff"), (6, 7)]
        for tabelle, lesen, da in (("web_bericht", db.gemerkte_berichte, None),
                                   ("web_bericht_letzter", db.letzter_bericht_zeilen, db.letzter_bericht_da)):
            if da:
                self.assertFalse(da(self.datei))
            self.datei.execute(f"DROP TABLE IF EXISTS {tabelle}")
            self.datei.execute(f"CREATE TABLE {tabelle} (id, teilnehmer_id, zeilen)")
            self.datei.executemany(f"INSERT INTO {tabelle} VALUES (?, ?, ?)", [(i, self.anna, z) for i, z in inhalte])
            self.datei.commit()
            self.assertEqual([teil["neu_eingetragen"] for _tid, teil in lesen(self.datei) if "neu_eingetragen" in teil], [["Zeile"]] * 2)
            if da:
                self.assertTrue(da(self.datei))
        self.assertEqual(db.offener_bericht(self.datei).aktualisiert, 2)
        self.assertEqual(db.letzter_bericht(self.datei)[0].aktualisiert, 2)
        self.datei.execute("DROP TABLE IF EXISTS web_upload")
        self.datei.execute("CREATE TABLE web_upload (id, kennung, stand)")
        self.datei.executemany("INSERT INTO web_upload VALUES (?, ?, '[]')", [("a", "x"), (1, "y"), (None, "z")])
        self.datei.commit()
        self.assertEqual([u.kennung for u in db.uploads_lesen(self.datei)], ["x", "y", "z"])
        db.berichte_vergessen(self.datei, [])
        self.assertEqual((db.offener_bericht(self.datei), db.letzter_bericht_da(self.datei)), (None, False))
        for tabelle in ("web_bericht", "web_bericht_letzter"):  # eine Sicht mit denselben Spalten
            self.datei.execute(f"DROP TABLE {tabelle}")
            self.datei.execute(f"CREATE VIEW {tabelle} AS SELECT id, teilnehmer_id, fehlt AS zeilen FROM gibt_es_nicht")
        self.assertEqual((db.gemerkte_berichte(self.datei), db.letzter_bericht_da(self.datei)), ([], False))

    def test_andere_position_ist_ein_anderer_wert(self):
        eins, zwei = ({"position_truemmerfeld": n} for n in (3, 4))
        self.assertEqual(db.eingetragene_werte(eins), ["Skizze Trümmerfeld: Feld 3"])
        self.assertNotEqual(db.eingetragene_werte(eins), db.eingetragene_werte(zwei))

    def test_vorschau_vor_dem_holen(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        vorschau = lambda: db.holen_vorschau(self.datei, [self._stand("k1")])
        self.assertTrue(vorschau().nichts_neues)
        self._im_web("Alpha", 47, 36)
        v = vorschau()
        self.assertEqual((v.neu, v.ersetzt, v.beide, v.nichts_neues), (1, 1, 0, False))
        self.assertEqual(self._punkte(), (40, 20))  # schreibt nichts
        eintragen_ergebnis(self.datei, self.anna, self.T, 45, 30)
        self.assertEqual(vorschau().beide, 1)
        self._holen()
        self.assertTrue(vorschau().nichts_neues)
        eintragen_ergebnis(self.datei, self.anna, self.T, 48, 36)  # nur hier: Holen ändert nichts
        self.assertEqual((vorschau().nichts_neues, vorschau().bleibt), (True, 1))
        self._im_web("Alpha", None, None)
        v = vorschau()  # hier inzwischen anders: bleibt ohne Frage, ist aber neu
        self.assertEqual((v.nichts_neues, v.neu, v.entfernt, v.ersetzt, v.fragen), (False, 1, 1, 0, 0))
        self._holen()
        self.assertTrue(vorschau().nichts_neues)

    def test_vorschau_ohne_passenden_start_sagt_nie_nichts_neues(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        self.datei.execute("DELETE FROM teilnehmer")
        v = db.holen_vorschau(self.datei, [self._stand("k1")])
        self.assertEqual((v.passend, v.ungeklaert, v.nichts_neues), (0, 1, False))
        self.assertFalse(db.holen_vorschau(self.datei, []).nichts_neues)

    def test_letzter_bericht_bleibt_abrufbar(self):
        self._hochladen()
        self.assertIsNone(db.letzter_bericht(self.datei))
        self._im_web("Alpha", 47, 36)
        bericht = db.importiere_web_staende(self.datei, [self._stand("k1")], merken=True)
        bericht.nicht_zugeordnet = ["Nr. 9 Fremd, Fritz: 40/20"]
        db.bericht_gesehen(self.datei, bericht)
        self.assertIsNone(db.offener_bericht(self.datei))
        letzter, wann = db.letzter_bericht(self.datei)
        self.assertRegex(wann, r"^\d\d\.\d\d\.\d{4}, \d\d:\d\d$")
        self.assertEqual((letzter.aktualisiert, letzter.abschnitte()), (1, bericht.abschnitte()))
        # Ein Holen ohne Neues verdrängt ihn nicht, auch wenn etwas zu prüfen bleibt; eines mit Neuem schon.
        for offen in ({}, {"dq_teilweise": ["x"]}, {"nicht_zugeordnet": ["y"]}):
            ohne_neues = self._holen()
            for feld, zeilen in offen.items():
                setattr(ohne_neues, feld, zeilen)
            db.bericht_gesehen(self.datei, ohne_neues)
            self.assertEqual(db.letzter_bericht(self.datei)[0].neu_eingetragen, bericht.neu_eingetragen)
        self._im_web("Alpha", 48, 36)
        db.bericht_gesehen(self.datei, self._holen())
        self.assertEqual(db.letzter_bericht(self.datei)[0].ersetzt, ["Nr. 1 Alpha, Ina – Trümmerfeld: 47/36 → 48/36"])
        beta = self._starter(2, "Beta")
        bericht = db.letzter_bericht(self.datei)[0]
        bericht.je_start.append((beta, {"neu_eingetragen": ["Nr. 2 Beta"], "aktualisiert": ["ja"]}))
        bericht.aktualisiert, bericht.nicht_zugeordnet = 2, ["Nr. 9 Fremd, Fritz: 40/20"]
        db.bericht_gesehen(self.datei, bericht)
        wann = db.letzter_bericht(self.datei)[1]
        db.delete_teilnehmer(self.datei, beta)  # der Zeitpunkt bleibt, was sonst noch Namen nennen könnte, nicht
        letzter, danach = db.letzter_bericht(self.datei)
        self.assertEqual((letzter.nicht_zugeordnet, letzter.neu_eingetragen, len(letzter.ersetzt), danach), ([], [], 1, wann))
        db.delete_teilnehmer(self.datei, self.anna)  # mit ihm verschwindet auch, was über ihn darin steht
        self.assertIsNone(db.letzter_bericht(self.datei))

    def test_status_nur_in_der_datei_wird_vor_dem_ersetzen_genannt(self):
        self._hochladen()
        self.assertEqual(db.status_nur_hier(self.datei, [self._stand("k1")]), [])
        setze_ergebnis_status(self.datei, self.anna, True, False)
        zeile, = db.status_nur_hier(self.datei, [self._stand("k1")])
        self.assertTrue(zeile.startswith("Nr. 1 Alpha, Ina – Disqualifikation: im Web nein"), zeile)
        self.assertTrue(zeile.endswith(", hier ja"), zeile)
        self.assertEqual(db.abweichungen_zum_web(self.datei, [self._stand("k1")]), ([], []))  # hält das Ersetzen nicht auf

    def test_lange_notiz_nennt_die_abweichende_stelle(self):
        anfang = "Der Hund sucht ruhig und systematisch, die Führerin hält Abstand und lobt zur rechten Zeit. "
        self.assertIsNone(db._stelle("kurz gut", "kurz sehr gut"))
        self.assertIsNone(db._stelle(anfang, anfang + " \n"))
        self.assertEqual(db._stelle(anfang + "Anzeige gut am Ende.", anfang + "Anzeige sehr gut am Ende."),
                         ("„… Anzeige …“", "„… Anzeige sehr …“"))
        setze_notiz(self.datei, self.anna, self.T, anfang + "Note gut.")
        self._hochladen()
        web = next(t["id"] for t in list_teilnehmer(self.web["k1"]) if t["nachname"] == "Alpha")
        setze_notiz(self.web["k1"], web, self.T, anfang + "Note mangelhaft.")
        self.assertIn("(anders ist: „… Note gut.“ → „… Note mangelhaft.“)", self._kopie_holen().ersetzt[0])
        setze_notiz(self.datei, self.anna, self.T, anfang + "Note befriedigend.")
        self.assertIn("(anders ist: vorher hier „… Note befriedigend.“, im Web „… Note mangelhaft.“)", self._holen().beide_geaendert[0])

    def _kopie_holen(self):
        datei, self.datei = self.datei, self._kopie()
        try:
            return self._holen()
        finally:
            self.datei = datei

    def test_aeltere_kopie_der_datei_holt_alles_noch_einmal(self):
        """Marco 25.12.2026: holen, alte Kopie wiederherstellen, noch einmal holen. Auch nach mehreren Runden."""
        self._hochladen()
        kopien = [self._kopie()]
        for punkte in ((40, 20), (47, 36)):
            self._im_web("Alpha", *punkte)
            self._holen()
            kopien.append(self._kopie())
        for kopie in kopien:
            self.datei = self._kopie(kopie)
            bericht = self._holen()
            self.assertEqual((self._punkte(), bericht.bleibt), ((47, 36), []))
        vor_dem_veroeffentlichen = self._db()
        kopiere_termin_daten(self.datei, vor_dem_veroeffentlichen)
        vor_dem_veroeffentlichen.execute("UPDATE ergebnisse SET suche_truemmerfeld = NULL, anzeige_truemmerfeld = NULL")
        self.datei = vor_dem_veroeffentlichen
        self._holen()
        self.assertEqual(self._punkte(), (47, 36))

    def test_geloeschter_teilnehmer_aus_einer_kopie_bekommt_seine_punkte_wieder(self):
        """Die Basis der Datei ist neuer als die Werte aus der Kopie: Sie darf dann nicht gelten."""
        self._hochladen()
        alt = teilnehmer_sichern(self.datei, self.anna)
        self._im_web("Alpha", 47, 36)
        self._holen()
        delete_teilnehmer(self.datei, self.anna)
        self.assertTrue(teilnehmer_wiederherstellen(self.datei, alt))
        self.assertEqual(self._punkte(), (None, None))
        self._holen()
        self.assertEqual(self._punkte(), (47, 36))

    def test_einzelne_werte_aus_einer_kopie_und_wieder_holen(self):
        """Werte über „Ergebnisse aus Kopie“ zurückgesetzt: Was dadurch fehlt, holt das Programm wieder. Ein Wert, der aus der
        Kopie zurückkam, ist die letzte Änderung und bleibt."""
        beta = self._starter(2, "Beta")
        eintragen_ergebnis(self.datei, beta, self.T, 40, 20)
        self._hochladen()
        kopie = self._kopie()
        self._im_web("Beta", 47, 36)
        web_id = self._im_web("Alpha", 47, 36)
        setze_ergebnis_status(self.web["k1"], web_id, True, False)
        setze_notiz(self.web["k1"], web_id, self.T, "aus dem Web")
        setze_skizze(self.web["k1"], web_id, self.T, 3)
        self._holen()
        geholt = db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))
        auswahl = [(tid, w) for tid in (self.anna, beta) for w in db.ERGEBNIS_WERTE]
        db.ergebnis_werte_wiederherstellen(self.datei, kopie, auswahl)
        self.assertEqual((self._punkte(), self._punkte(beta)), ((None, None), (40, 20)))
        bericht = self._holen()
        self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), geholt)
        self.assertEqual((self._punkte(beta), bericht.bleibt), ((40, 20), ["Nr. 2 Beta, Ina – Trümmerfeld: hier 40/20, im Web 47/36"]))

    def test_nicht_uebernommenes_schiebt_die_basis_nicht_weiter(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        self.datei.execute("UPDATE teilnehmer SET startnummer = 9")
        self.datei.commit()
        for _mal in range(2):
            self.assertEqual(len(self._holen().nicht_zugeordnet), 1)
        self.datei.execute("UPDATE teilnehmer SET startnummer = 1, rufname_hund = 'Rexi'")
        self.datei.commit()
        frage, = self._fragen()
        for _mal in range(2):  # Nein bei „derselbe Start?“: beim nächsten Mal wieder fragen
            self.assertEqual(len(self._holen(nein=[frage]).nicht_zugeordnet), 1)
            self.assertEqual(self._fragen(), [frage])
        with patch_db("eintragen_ergebnis", side_effect=sqlite3.OperationalError("gesperrt")):
            self.assertEqual(self._holen(ja=[frage]).fehler, ["Alpha, Ina"])
        self.assertEqual((self._punkte(), self._fragen()), ((None, None), [frage]))
        self._holen(ja=[frage])
        self.assertEqual(self._punkte(), (47, 36))
        self._im_web("Alpha", 48, 36)  # das Ja gilt weiter
        self.assertEqual((self._fragen(), len(self._holen().berichtigt), self._punkte()), ([], 1, (48, 36)))

    def test_werte_und_basis_stehen_in_einer_transaktion(self):
        """Scheitert die Basis, stehen auch die Werte nicht in der Datei, und umgekehrt."""
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        setze_notiz(self.web["k1"], 1, self.T, "Notiz")
        vorher = db.basis_lesen(self.datei)
        for name in ("basis_schreiben", "setze_notiz"):
            with patch_db(name, side_effect=sqlite3.OperationalError("gesperrt")):
                bericht = self._holen()
            self.assertEqual((bericht.fehler, bericht.aktualisiert, bericht.neu_eingetragen), (["Alpha, Ina"], 0, []))
            self.assertEqual((self._punkte(), db.basis_lesen(self.datei)), ((None, None), vorher))
            self.assertFalse(self.datei.in_transaction)
        self.assertTrue(self._holen().vollstaendig)
        self.assertEqual(self._punkte(), (47, 36))

    def test_zwei_termine_reihenfolge_und_getrenntes_holen(self):
        """Unterbrochenes Ersetzen: alter und neuer Termin stehen im Web, eingetragen wurde nur in einem."""
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        for getrennt in (False, True):
            for reihenfolge in (("k1", "k2"), ("k2", "k1")):
                for wo in ("k1", "k2"):
                    with self.subTest(getrennt=getrennt, reihenfolge=reihenfolge, wo=wo):
                        self.web = {}
                        self.datei.execute("DROP TABLE IF EXISTS web_basis")
                        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
                        self._hochladen("k1")
                        self._hochladen("k2", bestaetigt=False)
                        self._im_web("Alpha", 47, 36, kennung=wo)
                        for kennungen in ([[k] for k in reihenfolge] if getrennt else [reihenfolge]):
                            self._holen(kennungen=kennungen)
                        self.assertEqual(self._punkte(), (47, 36))

    def test_widerspruch_zweier_termine_wird_nur_genannt(self):
        self._starter(2, "Beta")
        self._hochladen("k1")
        self._hochladen("k2")
        self._im_web("Alpha", 47, 36, kennung="k1")
        self._im_web("Alpha", 50, 30, kennung="k2")
        self._im_web("Beta", 11, 12, kennung="k2")
        for _mal in range(2):
            bericht = self._holen()
            self.assertEqual((self._punkte(), self._punkte(2)), ((None, None), (11, 12)))
            self.assertEqual(bericht.widersprueche,
                             ["Nr. 1 Alpha, Ina – Trümmerfeld: im Web 47/36 (k1) und 50/30 (k2), hier nichts"])
            self.assertFalse(bericht.vollstaendig)
        self._im_web("Alpha", 50, 30, kennung="k1")  # geklärt
        self.assertTrue(self._holen().vollstaendig)
        self.assertEqual(self._punkte(), (50, 30))

    def _verschieden(self):
        self._hochladen("k1")
        self._hochladen("k2")
        self._im_web("Alpha", 47, 36, kennung="k1")
        self._im_web("Alpha", 50, 30, kennung="k2")

    def test_widerspruch_endet_mit_dem_wert_am_pc(self):
        """Marco 26.12.2026: Wert am PC eintragen, noch einmal holen, bestätigen. Danach kommt er nicht wieder."""
        self._verschieden()
        self.assertEqual(self._fragen(), [])  # hier steht noch nichts, was gelten könnte
        self.assertFalse(self._holen().vollstaendig)
        eintragen_ergebnis(self.datei, self.anna, self.T, 48, 33)
        frage, = self._fragen()
        self.assertEqual(frage.text, "Nr. 1 Alpha, Ina – Trümmerfeld: im Web 47/36 (k1) und 50/30 (k2), hier 48/33")
        for antwort in ({}, {"nein": [frage]}):  # ohne Ja bleibt er offen, auch wenn hier etwas steht
            bericht = self._holen(**antwort)
            self.assertEqual((bericht.vollstaendig, bericht.widersprueche, self._fragen()), (False, [frage.text], [frage]))
        eintragen_ergebnis(self.datei, self.anna, self.T, 48, 34)
        self.assertFalse(self._holen(ja=[frage]).vollstaendig)  # das Ja galt einem anderen Wert
        for _mal in range(3):
            bericht = self._holen(ja=self._fragen())
            self.assertEqual((bericht.vollstaendig, bericht.widersprueche, self._fragen(), self._punkte()), (True, [], [], (48, 34)))
            self.assertEqual(bericht.bleibt, ["Nr. 1 Alpha, Ina – Trümmerfeld: hier 48/34, im Web 47/36 und 50/30"])
        self._im_web("Alpha", 51, 30, kennung="k2")  # erst eine neue Eintragung zählt wieder
        self._holen()
        self.assertEqual(self._punkte(), (51, 30))

    def test_widerspruch_bei_der_position_endet_im_web(self):
        """Am PC gibt es dafür keine Eingabe: Der Bericht sagt es, und gleiche Angaben im Web beenden den Widerspruch."""
        self._hochladen("k1")
        self._hochladen("k2")
        for kennung, position in (("k1", 5), ("k2", 7)):
            setze_skizze(self.web[kennung], 1, self.T, position)
        zeile, = self._holen().widersprueche
        self.assertIn("Die Position lässt sich nur im Web ändern. Trag sie dort in den genannten Terminen gleich ein.", zeile)
        self.assertEqual(self._fragen(), [])
        setze_skizze(self.web["k1"], 1, self.T, 7)
        for _mal in range(2):
            self.assertTrue(self._holen().vollstaendig)
            self.assertEqual(get_ergebnis(self.datei, self.anna)["position_truemmerfeld"], 7)
        setze_skizze(self.web["k1"], 1, self.T, 3)
        self._holen(kennungen=["k1"])
        setze_skizze(self.web["k2"], 1, self.T, 4)
        frage, = self._fragen()  # hier steht jetzt eine Position: Sie kann gelten
        self.assertIn("nur im Web ändern", frage.hinweis)
        self.assertTrue(self._holen(ja=[frage]).vollstaendig)
        self.assertEqual(get_ergebnis(self.datei, self.anna)["position_truemmerfeld"], 3)

    def test_widerspruch_der_wert_stand_schon_da(self):
        """Erst aus dem einen Termin geholt, dann im anderen etwas Verschiedenes: Dass hier schon der eine Wert steht, ist noch
        keine Entscheidung. Auch ein Status lässt sich so klären, dort zählt „nein“ als Antwort."""
        self._verschieden()
        self._holen(kennungen=["k1"])
        self.assertFalse(self._holen().vollstaendig)
        bericht = self._holen(ja=self._fragen())
        self.assertEqual((bericht.vollstaendig, self._punkte(), self._fragen()), (True, (47, 36), []))
        for kennung, grund in (("k1", "krankheit"), ("k2", "ungehorsam")):
            setze_ergebnis_status(self.web[kennung], 1, False, True, abbruch_grund=grund)
        frage, = self._fragen()
        self.assertEqual((frage.was, self._holen().vollstaendig), ("Abbruch", False))
        self.assertTrue(self._holen(ja=[frage]).vollstaendig)
        self.assertEqual((get_ergebnis(self.datei, self.anna)["abbruch"], self._fragen(), self._holen().widersprueche), (0, [], []))

    def test_eigen_ist_nur_was_aus_dieser_datei_kommt(self):
        self._hochladen("k1")
        self.web["fremd"] = self._db()
        kopiere_termin_daten(self.datei, self.web["fremd"])
        self._im_web("Alpha", 47, 36, kennung="fremd")
        self._holen()
        self.assertEqual((set(db.basis_lesen(self.datei)), db.eigene_termine(self.datei)), ({"k1", "fremd"}, {"k1"}))
        self._hochladen("k2")
        self.datei.execute("DELETE FROM web_basis WHERE termin = 'k2'")  # ohne Vergleichsbasis nicht nachweislich
        self.assertEqual(db.eigene_termine(self.datei), {"k1"})
        db.basis_vergessen(self.datei, "k1")
        self.assertEqual((set(db.basis_lesen(self.datei)), db.eigene_termine(self.datei)), ({"fremd"}, set()))
        self.assertEqual([z["termin"] for z in self.datei.execute("SELECT termin FROM web_eigen").fetchall()], ["k2"])

    def test_eigen_bleibt_nicht_ueber_den_abgleich_hinaus(self):
        """Ist der Abgleich entfernt, macht bloßes Holen den Termin nicht wieder zum eigenen."""
        self._hochladen("k1")
        web_beleg.beleg_eintragen(self.datei, "datenbank", "termin_1", "summe")
        for tabelle in ("web_basis", "web_upload", "web_eigen", web_beleg.TABELLE):
            self.datei.execute(f"DROP TABLE {tabelle}")
        self._im_web("Alpha", 47, 36)
        self._holen()
        self.assertEqual((set(db.basis_lesen(self.datei)), db.eigene_termine(self.datei)), ({"k1"}, set()))

    def test_veroeffentlichte_starter_gehoeren_zu_ihren_teilnehmern(self):
        """Mit dem Löschen verschwindet auch der Eintrag, mit „Rückgängig“ kommt er zurück, aber nicht in einen neueren Stand."""
        beta, k1, k2 = self._starter(2, "Beta"), ("d", "termin_1"), ("d", "termin_2")
        self.assertEqual(web_beleg.starter_lesen(self.datei), {})
        web_beleg.starter_eintragen(self.datei, *k1, {self.anna: "a", beta: "b"})
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k1: {"", "a", "b"}})
        sicherung = db.teilnehmer_sichern(self.datei, beta)
        db.delete_teilnehmer(self.datei, beta)
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k1: {"", "a"}})
        self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, sicherung))
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k1: {"", "a", "b"}})
        db.delete_teilnehmer(self.datei, beta)
        web_beleg.starter_eintragen(self.datei, *k2, {self.anna: "a"})
        self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, sicherung))
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k2: {"", "a"}})  # beim zweiten Veröffentlichen war er nicht dabei
        web_beleg.starter_eintragen(self.datei, *k1, {})
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k1: {""}})
        web_beleg.starter_leeren(self.datei)
        self.assertEqual(web_beleg.starter_lesen(self.datei), {})
        self.datei.executescript(f"DROP TABLE {web_beleg.TABELLE_STARTER}; CREATE TABLE {web_beleg.TABELLE_STARTER} (x)")
        self.assertEqual((web_beleg.starter_lesen(self.datei), web_beleg.starter_von(self.datei, self.anna)), ({}, []))
        web_beleg.starter_eintragen(self.datei, *k1, {self.anna: "a"})
        self.assertEqual(web_beleg.starter_lesen(self.datei), {k1: {"", "a"}})

    def test_ohne_vergleich_nennt_wen_das_web_ueberschreibt(self):
        beta = self._starter(2, "Beta")
        for tid in (self.anna, beta):
            eintragen_ergebnis(self.datei, tid, self.T, 40, 20)
        self._hochladen()
        self.datei.execute("DELETE FROM web_basis WHERE teilnehmer_id = ?", (beta,))
        self.datei.commit()
        for tid in (self.anna, beta):
            eintragen_ergebnis(self.datei, tid, self.T, 41, 21)
        self.assertEqual(db.ohne_vergleich(self.datei, [self._stand("k1")]), ["Nr. 2 Beta, Ina"])
        self._holen()
        self.assertEqual((self._punkte(), self._punkte(beta)), ((41, 21), (40, 20)))
        self.assertEqual(db.ohne_vergleich(self.datei, [self._stand("k1")]), [])

    def test_jede_aenderung_steht_nur_einmal_im_bericht(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        setze_notiz(self.web["k1"], 1, self.T, "neu")
        eintragen_ergebnis(self.datei, self.anna, self.T, 45, 30)
        bericht = self._holen()
        self.assertEqual((bericht.ersetzt, bericht.neu_eingetragen, bericht.aktualisiert, bericht.zu_pruefen),
                         ([], ["Nr. 1 Alpha, Ina – Notiz Trümmerfeld: „neu“"], 1, 1))
        self.assertEqual(len(bericht.beide_geaendert), 1)

    def test_abgebrochenes_veroeffentlichen_wird_wiedererkannt(self):
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen(bestaetigt=False)
        self._im_web("Alpha", 47, 36)  # ein Richter war schneller
        self.web["fremd"] = self._db()
        add_teilnehmer(self.web["fremd"], NeuerTeilnehmer("Fremd", "Eva", "Asta", "DK", 1, startnummer=1))
        setze_ergebnis_status(self.datei, self.anna, True, False)
        self._zuordnen()
        zeile, = db.basis_lesen(self.datei)["k1"].values()
        self.assertEqual(zeile.werte["punkte:Trümmerfeld"], (40, 20))  # das Hochgeladene, nicht das Eingetragene
        self.assertEqual((set(db.basis_lesen(self.datei)), db.uploads_lesen(self.datei)), ({"k1"}, []))
        del self.web["fremd"]
        self._holen()
        self.assertEqual((self._punkte(), get_ergebnis(self.datei, self.anna)["disqualifiziert"]), ((47, 36), 1))

    def test_nur_die_kennung_des_hochladens_belegt_den_eigenen_termin(self):
        """Dieselben Teilnehmer genügen nicht: Ein anderer Rechner kann dieselbe Datei veröffentlicht haben. Ein älterer Server
        nennt keine Kennung, dann gilt keiner als eigener."""
        self._hochladen(bestaetigt=False)
        upload, = db.uploads_lesen(self.datei)
        for fremde in ("0" * 64, "", None):
            self.upload_kennungen["k1"] = fremde
            self._zuordnen()
            self.assertEqual((db.basis_lesen(self.datei), db.eigene_termine(self.datei), db.uploads_lesen(self.datei)),
                             ({}, set(), [upload]))
        self.upload_kennungen["k1"] = upload.kennung
        self._zuordnen()
        self.assertEqual((db.eigene_termine(self.datei), db.uploads_lesen(self.datei)), ({"k1"}, []))

    def test_vormerkung_in_frueherem_aufbau_zaehlt_nicht(self):
        self.datei.executescript("CREATE TABLE web_upload (id INTEGER PRIMARY KEY, ersetzt INTEGER, vorhanden TEXT, stand TEXT);"
                                 "INSERT INTO web_upload VALUES (1, 1, '[]', '[]')")
        self.assertEqual(db.uploads_lesen(self.datei), [])
        self.assertEqual([u.id for u in (db.upload_vormerken(self.datei, []), *db.uploads_lesen(self.datei))], [1, 1])

    def test_zwei_abgebrochene_hochladen(self):
        """Beide sind doch noch angekommen: Jeder Termin gehört zu dem Stand, der mit ihm hochgeladen wurde."""
        self._hochladen("k1", bestaetigt=False)
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen("k2", bestaetigt=False)
        self._zuordnen()
        self.assertEqual({k: [z.werte["punkte:Trümmerfeld"] for z in zeilen.values()] for k, zeilen in db.basis_lesen(self.datei).items()},
                         {"k1": [(None, None)], "k2": [(40, 20)]})

    def test_nicht_unterscheidbare_starter_bekommen_keine_basis(self):
        for _mal in range(2):
            self._starter(None, "Doppelt")
        self._hochladen()
        self.assertEqual([z.teilnehmer_id for z in db.basis_lesen(self.datei)["k1"].values()], [self.anna])

    def test_termin_gehoert_zu_seinem_hochladen(self):
        """Vom ersten Versuch kam nichts an. Zählte er, hieße die Änderung danach „im Web geändert“ und käme am PC zurück."""
        db.upload_vormerken(self.datei, db.hochgeladener_stand(self.datei))
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen(bestaetigt=False)
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        bericht = self._holen()
        self.assertEqual((self._punkte(), bericht.beide_geaendert, len(bericht.bleibt)), ((41, 21), [], 1))

    def test_geloeschter_teilnehmer_hat_keine_basis_mehr(self):
        beta = self._starter(2, "Beta")
        self._hochladen()
        self._im_web("Beta", 40, 20)
        self._holen()
        delete_teilnehmer(self.datei, beta)
        self.assertEqual([z.teilnehmer_id for z in db.basis_lesen(self.datei)["k1"].values()], [self.anna])
        bericht = self._holen()
        self.assertFalse(bericht.vollstaendig)
        self.assertIn("40/20", "\n".join(bericht.nicht_zugeordnet))

    def _abgleich_text(self):
        """Alles, was in den Tabellen für den Abgleich steht."""
        return "".join(str(tuple(z)) for t in ("web_basis", "web_upload") for z in self.datei.execute(f"SELECT * FROM {t}").fetchall())

    def test_loeschen_entfernt_den_teilnehmer_auch_aus_dem_abgleich(self):
        beta = self._starter(2, "Beta")
        eintragen_ergebnis(self.datei, beta, self.T, 40, 20)
        self._hochladen("k1")
        self._hochladen("k2", bestaetigt=False)
        self.assertEqual(self._abgleich_text().count("Beta"), 3)  # Paar der Basis, Vormerkung
        sicherung = db.teilnehmer_sichern(self.datei, beta)
        delete_teilnehmer(self.datei, beta)
        self.assertNotIn("Beta", self._abgleich_text())
        self.assertIn("Alpha", self._abgleich_text())
        # Der Termin wird trotzdem wiedererkannt; nur für diesen Teilnehmer fehlt der Vergleich.
        self._zuordnen()
        self.assertEqual({k: [z.teilnehmer_id for z in zeilen.values()] for k, zeilen in db.basis_lesen(self.datei).items()},
                         {"k1": [self.anna], "k2": [self.anna]})
        # „Rückgängig“: Er ist wieder da, das Holen ordnet ihn wieder zu und übernimmt, was der Richter inzwischen eingetragen hat.
        self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, sicherung))
        self._im_web("Beta", 47, 36, kennung="k1")
        self._im_web("Beta", 47, 36, kennung="k2")
        self.assertEqual(db.ohne_vergleich(self.datei, [self._stand(k) for k in self.web]), ["Nr. 2 Beta, Ina"])
        bericht = self._holen()
        self.assertEqual((bericht.vollstaendig, self._punkte(beta), self._punkte()), (True, (47, 36), (None, None)))
        self.assertEqual(len(db.basis_lesen(self.datei)["k1"]), 2)

    def test_zurueckholen_nach_dem_loeschen_mit_einer_aelteren_version(self):
        """Sie lässt die Zeilen im Abgleich stehen. Die können neuer sein als der zurückgeholte Stand und gelten nicht mehr."""
        self._hochladen()
        sicherung = db.teilnehmer_sichern(self.datei, self.anna)
        self._im_web("Alpha", 47, 36)
        self._holen()
        with self.datei:
            self.datei.execute("DELETE FROM ergebnisse WHERE teilnehmer_id = ?", (self.anna,))
            self.datei.execute("DELETE FROM teilnehmer WHERE id = ?", (self.anna,))
        self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, sicherung))
        self.assertEqual(self._punkte(), (None, None))
        self._holen()
        self.assertEqual(self._punkte(), (47, 36))

    def test_loeschen_eines_von_zwei_gleichen_startern(self):
        """Danach ist der andere in der Vormerkung eindeutig, im Web aber nicht: Er bekommt keine Basis."""
        zwei = [self._starter(None, "Doppelt") for _mal in range(2)]
        self._hochladen(bestaetigt=False)
        delete_teilnehmer(self.datei, zwei[0])
        self._zuordnen()
        self.assertEqual([z.teilnehmer_id for z in db.basis_lesen(self.datei)["k1"].values()], [self.anna])

    def test_gemerkter_bericht(self):
        """Er steht mit den Werten in einer Transaktion in der Datei, je Teilnehmer; gelöschte und Beschädigtes fehlen."""
        beta = self._starter(2, "Beta")
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        self._im_web("Alpha", 47, 36)
        self._im_web("Beta", 30, 10)
        stand = self._stand("k1")
        with patch("db_sync.bericht_merken", side_effect=sqlite3.OperationalError):  # ohne Bericht keine Übernahme
            self.assertEqual(len(db.importiere_web_staende(self.datei, [stand], merken=True).fehler), 2)
        self.assertEqual((self._punkte(), db.offener_bericht(self.datei)), ((41, 21), None))
        bericht = db.importiere_web_staende(self.datei, [stand], merken=True)
        gemerkt = db.offener_bericht(self.datei)
        self.assertEqual((gemerkt.abschnitte(), gemerkt.aktualisiert), (bericht.abschnitte(), 2))
        self.assertIn("hier 41/21, im Web 47/36", gemerkt.beide_geaendert[0])
        self.assertEqual(db.importiere_web_staende(self.datei, [stand], merken=True).abschnitte(), [])  # nichts Neues dazu
        self.assertEqual(db.offener_bericht(self.datei).abschnitte(), bericht.abschnitte())
        delete_teilnehmer(self.datei, beta)
        self.assertEqual(self.datei.execute("SELECT COUNT(*) FROM web_bericht").fetchone()[0], 1)
        # Eine ältere Programmversion kennt die Tabelle nicht und lässt beim Löschen etwas stehen: Zu sehen ist es nie.
        self.datei.execute("INSERT INTO web_bericht (teilnehmer_id, zeilen) VALUES (?, ?)", (beta, '{"ersetzt": ["Beta"]}'))
        self.assertNotIn("Beta", str(db.offener_bericht(self.datei).abschnitte()))
        for kaputt in ("{", "[1]", "null", '{"ersetzt": 5}', '{"unbekannt": ["x"]}', "[" * 100000):
            with self.subTest(kaputt=kaputt[:20]):
                self.datei.execute("INSERT INTO web_bericht (teilnehmer_id, zeilen) VALUES (?, ?)", (self.anna, kaputt))
                self.assertEqual(db.offener_bericht(self.datei).aktualisiert, 1)
        db.berichte_vergessen(self.datei)
        self.assertIsNone(db.offener_bericht(self.datei))
        self.datei.executescript("DROP TABLE web_bericht; CREATE TABLE web_bericht (x)")
        self.assertIsNone(db.offener_bericht(self.datei))
        db.berichte_vergessen(self.datei)

    def test_disqualifikation_nur_bei_einem_teil_der_starts(self):
        """Marco 26.12.2026: nach dem Holen nur ein Hinweis, nach der Regel der Disqualifikation (neue PO)."""
        from shs_core import DQ_GRUND_HUNDEFUEHRER

        def web(nummer, **status):
            tid = next(t["id"] for t in list_teilnehmer(self.web["k1"]) if t["startnummer"] == nummer)
            db.setze_ergebnis_status(self.web["k1"], tid, weitergeben=False, **{"disqualifiziert": False, "abbruch": False, **status})

        chip = "999000000000001"
        fl = {"art": "ED", "disziplin": "Flächensuche"}
        with self.datei:
            self.datei.execute("UPDATE teilnehmer SET chip_nr = ? WHERE id = ?", (chip, self.anna))
        zweiter = self._starter(2, "Alpha", chip_nr=chip, **fl)
        dritter = self._starter(3, "Alpha", chip_nr=chip, art="ED", disziplin="Trümmerfeld")
        zweiter_hund = self._starter(4, "Alpha", rufname_hund="Bea", **fl)
        fremder = self._starter(5, "Gamma", vorname="Jan", chip_nr=chip, **fl)
        self._starter(6, "Beta", rufname_hund="Ulk")
        self._hochladen()
        self.assertEqual(self._holen().dq_teilweise, [])

        web(1, disqualifiziert=True)  # ohne Grund: alle Starts des Hundes, auch mit anderem Hundeführer
        bericht = db.importiere_web_staende(self.datei, [self._stand("k1")], merken=True)
        self.assertEqual(len(bericht.dq_teilweise), 1)
        zeile = bericht.dq_teilweise[0]
        dq, frei = zeile.split(". Nicht disqualifiziert: ")
        self.assertIn("Nr. 1 Ina Alpha mit Rex", dq)
        self.assertTrue(dq.endswith("Grund: ohne Grund"))
        self.assertEqual([n for n in range(1, 7) if f"Nr. {n} " in frei], [2, 3, 5])
        self.assertTrue(bericht.vollstaendig)  # hält das Ersetzen nicht auf
        self.assertEqual(bericht.zu_pruefen, 1)
        self.assertIn(bericht.dq_teilweise, [zeilen for _titel, zeilen in bericht.abschnitte()])
        self.assertFalse((get_ergebnis(self.datei, zweiter) or {}).get("disqualifiziert"))  # nichts geändert
        # Der nachgeholte Bericht nennt, was jetzt gilt.
        self.assertEqual(db.offener_bericht(self.datei).dq_teilweise, [zeile])
        delete_teilnehmer(self.datei, fremder)
        self.assertNotIn("Gamma", str(db.offener_bericht(self.datei).dq_teilweise))
        db.setze_keine_teilnahme(self.datei, dritter, True)
        self.assertNotIn("Nr. 3", str(db.offener_bericht(self.datei).dq_teilweise))
        db.setze_ergebnis_status(self.datei, zweiter, disqualifiziert=True, abbruch=False, weitergeben=False)
        self.assertEqual(db.offener_bericht(self.datei).dq_teilweise, [])
        db.berichte_vergessen(self.datei)
        self.assertIsNone(db.offener_bericht(self.datei))  # der Hinweis allein ist kein nachgeholter Bericht

        # Unsportliches Verhalten: alle Starts derselben Person, auch der zweite Hund.
        db.setze_ergebnis_status(self.datei, zweiter, disqualifiziert=True, abbruch=False, dq_grund=DQ_GRUND_HUNDEFUEHRER, weitergeben=False)
        web(1, disqualifiziert=True, dq_grund=DQ_GRUND_HUNDEFUEHRER)
        zeile, = self._holen().dq_teilweise
        dq, frei = zeile.split(". Nicht disqualifiziert: ")
        self.assertIn("Nr. 1 ", dq)
        self.assertIn("Nr. 2 ", dq)
        self.assertIn("Unsportliches Verhalten", dq)
        self.assertEqual([n for n in range(1, 7) if f"Nr. {n} " in frei], [4])
        self.assertFalse((get_ergebnis(self.datei, zweiter_hund) or {}).get("disqualifiziert"))
        web(4, disqualifiziert=True, dq_grund=DQ_GRUND_HUNDEFUEHRER)
        self.assertEqual(self._holen().dq_teilweise, [])  # einheitlich

    def test_nachgeholter_bericht_mit_grenze_und_in_einer_zeile(self):
        """Weit über jeder echten Prüfung wird gekürzt, aber nie ohne die Zahl der weiteren; lange Zeilen bleiben ganz."""
        self._hochladen()  # legt die Tabellen an
        lang = "Nr. 1 " + "x" * 3000
        db.bericht_merken(self.datei, self.anna, {"ersetzt": [f"Zeile {n}" for n in range(4998)] + [lang], "bleibt": ["eins\nzwei\u202e\x00drei"]})
        self.assertEqual(db.offener_bericht(self.datei).ersetzt[-1], lang)
        for _mal in range(2):
            db.bericht_merken(self.datei, self.anna, {"ersetzt": ["a", "b"]})
        bericht = db.offener_bericht(self.datei)
        self.assertEqual((len(bericht.ersetzt), bericht.ersetzt[-1]), (5001, "und 3 weitere"))
        self.assertEqual(bericht.bleibt, ["eins zwei drei"])
        # Auch der ganze Bericht hat eine Grenze. Das Wichtigste steht zuerst, der Rest wird gezählt, und die Werte bleiben unberührt.
        vorher = self.datei.execute("SELECT * FROM ergebnisse").fetchall()
        db.berichte_vergessen(self.datei)
        db.bericht_merken(self.datei, self.anna, {"bleibt": ["kurz"] * 7, "ersetzt": ["y" * 5000] * 400, "widersprueche": ["wichtig"]})
        bericht = db.offener_bericht(self.datei)
        self.assertEqual((bericht.widersprueche, bericht.ersetzt[0], bericht.bleibt), (["wichtig"], "y" * 3999 + "…", ["und 7 weitere"]))
        self.assertEqual((len(bericht.ersetzt), bericht.ersetzt[-1]), (250, "und 151 weitere"))
        self.assertLessEqual(sum(len(z) for _t, zeilen in bericht.abschnitte() for z in zeilen), 1_000_100)
        self.assertEqual([tuple(z) for z in self.datei.execute("SELECT * FROM ergebnisse")], [tuple(z) for z in vorher])
        # Eine mehrzeilige Notiz steht verständlich in einer Zeile, in der Datei bleibt sie mehrzeilig.
        tid = list_teilnehmer(self.web["k1"])[0]["id"]
        setze_notiz(self.web["k1"], tid, self.T, "ruhig gesucht\nspät angezeigt")
        self.assertIn("Notiz Trümmerfeld: „ruhig gesucht spät angezeigt“", self._holen().neu_eingetragen[0])
        self.assertEqual(get_ergebnis(self.datei, self.anna)["notiz_truemmerfeld"], "ruhig gesucht\nspät angezeigt")

    GLEICHER_ANFANG = "Hund arbeitet ruhig und systematisch, sucht die Trümmer in engen Bahnen ab und bleibt am Leinenende. "

    def _notizen(self, hier, *im_web):
        """Dieselbe Notiz „alt“ überall veröffentlicht, danach hier und in den Web-Terminen geändert (None: bleibt)."""
        db.setze_notiz(self.datei, self.anna, self.T, "alt")
        for nummer, notiz in enumerate(im_web, start=1):
            self._hochladen(f"k{nummer}")
            if notiz is not None:
                db.setze_notiz(self.web[f"k{nummer}"], list_teilnehmer(self.web[f"k{nummer}"])[0]["id"], self.T, notiz)
        self._zuordnen()
        if hier is not None:
            db.setze_notiz(self.datei, self.anna, self.T, hier)

    def test_ersetzte_notiz_steht_ganz_im_bericht(self):
        """Der Unterschied liegt hinter dem 80. Zeichen; bis zur Höchstlänge fehlt nichts."""
        ende = "Abzug 5 Punkte."
        hier = self.GLEICHER_ANFANG + "x" * (db.NOTIZ_MAX - len(self.GLEICHER_ANFANG) - len(ende)) + ende
        dort = self.GLEICHER_ANFANG + "Kein Abzug."
        self.assertEqual(len(hier), 500)
        self._notizen(hier, dort)  # beide geändert
        self.assertIn(f"hier „{hier}“, im Web „{dort}“", str(self._holen().abschnitte()))
        # Nur im Web geändert, jetzt wieder lang; dann im Web gelöscht: Der alte Wert steht jedes Mal ganz da.
        web = self.web["k1"]
        db.setze_notiz(web, list_teilnehmer(web)[0]["id"], self.T, hier)
        self.assertIn(f"„{dort}“ → „{hier}“", str(self._holen().ersetzt))
        db.setze_notiz(web, list_teilnehmer(web)[0]["id"], self.T, None)
        self.assertIn(f"„{hier}“ → gelöscht", str(self._holen().ersetzt))

    def test_gemerkter_bericht_nennt_die_ganze_notiz(self):
        hier, dort = (self.GLEICHER_ANFANG * 4 + ende for ende in ("Abzug.", "Kein Abzug."))
        self._notizen(hier, dort)
        db.importiere_web_staende(self.datei, [self._stand("k1")], merken=True)
        text = str(db.offener_bericht(self.datei).abschnitte())
        self.assertIn(hier, text)
        self.assertIn(dort, text)

    def test_widerspruch_und_abweichung_nennen_beide_notizen_ganz(self):
        hier, eins, zwei = (self.GLEICHER_ANFANG + ende for ende in ("Hier.", "Erster Termin.", "Zweiter Termin."))
        self._notizen(hier, eins, zwei)
        frage, = self._fragen()
        abweichungen = [a for teil in db.abweichungen_zum_web(self.datei, [self._stand("k1")]) for a in teil]
        for text in (frage.text, str(self._holen().widersprueche)):
            for notiz in (hier, eins, zwei):
                self.assertIn(f"„{notiz}“", text)
        for text in (*(a.text for a in abweichungen), *db.abweichungen_text(self.datei, abweichungen)):
            self.assertIn(f"im Web „{eins}“ (k1), hier „{hier}“", text)

    def test_nur_andere_zeilenumbrueche_werden_benannt(self):
        """In einer Zeile sehen beide gleich aus: Dann steht dabei, was anders ist, und nur dann."""
        self._notizen("Regen\nstark", "Regen stark", "Regen  stark")
        grund = "(anders sind nur Zeilenumbrüche, Leerzeichen oder unsichtbare Zeichen)"
        abweichungen = [a for teil in db.abweichungen_zum_web(self.datei, [self._stand("k1")]) for a in teil]
        for text in (self._fragen()[0].text, *(a.text for a in abweichungen), *db.abweichungen_text(self.datei, abweichungen),
                     *self._holen().widersprueche):
            self.assertEqual(text.count(grund), 1, text)
            self.assertNotIn("\n", text)
        aenderung, = db._aenderungen({"notiz_truemmerfeld": "Regen stark"}, {"stufe": 1}, {"notiz_truemmerfeld": "Regen\nstark"})[0]
        self.assertEqual(str(aenderung), f"Notiz Trümmerfeld: „Regen stark“ → „Regen stark“ {grund}")
        aenderung, = db._aenderungen({"notiz_truemmerfeld": "Regen"}, {"stufe": 1}, {"notiz_truemmerfeld": "Sonne"})[0]
        self.assertEqual(str(aenderung), "Notiz Trümmerfeld: „Sonne“ → „Regen“")

    def test_leer_aussehende_zeichen_zaehlen_als_leerzeichen(self):
        for zeichen in "\u115f\u1160\u2800\u3164\uffa0":
            self.assertEqual(db._einzeilig(f"Regen{zeichen * 150}stark{zeichen}"), "Regen stark")
            aenderung, = db._aenderungen({"notiz_truemmerfeld": "Regen stark"}, {"stufe": 1},
                                         {"notiz_truemmerfeld": f"Regen{zeichen}stark"})[0]
            self.assertIn("unsichtbare Zeichen)", str(aenderung))
        for zeichen in "\u034f\u17b4\u180b\ufe0f\U00016fe4\U000e0100":
            aenderung, = db._aenderungen({"notiz_truemmerfeld": "Regen stark"}, {"stufe": 1},
                                         {"notiz_truemmerfeld": f"Regen{zeichen} stark"})[0]
            self.assertIn("unsichtbare Zeichen)", str(aenderung), ascii(zeichen))
        self.assertEqual(db._einzeilig("Žofie Müller 김"), "Žofie Müller 김")

    def test_blosse_erwaehnung_einer_notiz_bleibt_kurz(self):
        lang = self.GLEICHER_ANFANG * 3
        db.setze_notiz(self.datei, self.anna, self.T, None)
        self._hochladen()
        db.setze_notiz(self.web["k1"], list_teilnehmer(self.web["k1"])[0]["id"], self.T, lang)
        neu, = self._holen().neu_eingetragen
        self.assertTrue(neu.endswith("…“") and len(neu) < 150, neu)

    def test_nicht_zugeordnete_notiz_steht_ganz_da(self):
        """Sie gibt es nur im Web, und der Nutzer trägt sie von Hand nach."""
        self._hochladen()
        web, lang = self.web["k1"], self.GLEICHER_ANFANG * 4 + "Ende."
        db.setze_notiz(web, list_teilnehmer(web)[0]["id"], self.T, lang)
        delete_teilnehmer(self.datei, self.anna)
        self.assertIn(lang, str(db.nur_im_web(self.datei, [self._stand("k1")])))
        self.assertIn(lang, str(self._holen().nicht_zugeordnet))

    def test_lange_namen_unterscheiden_sich_sichtbar(self):
        lang = "Muster" * 20
        b = db.Berichtigung("Nachname", (1, lang + "mann", "Ina", "Rex", "DK", 1, None), (1, lang + "frau", "Ina", "Rex", "DK", 1, None), 1, (), ())
        self.assertEqual(b.abweichung, f"Im Web Nachname „{lang}mann“, hier „{lang}frau“")
        eins, zwei = ({"nachname": lang + ende, "vorname": "Ina", "rufname_hund": "Rex", "art": "DK", "stufe": 1, "disziplin": None}
                      for ende in ("mann", "frau"))
        dort, hier = db._gegenueber(eins, zwei, db._teilnehmer_kurztext)
        self.assertTrue(lang + "mann" in dort and lang + "frau" in hier)
        self.assertEqual(db._gegenueber("A" * 200, "B" * 200), ("A" * 79 + "…", "B" * 79 + "…"))  # verschieden: kurz genügt
        web = db.WebStand((), None)
        name = db._anzeige_name({**zwei, "id": 1, "startnummer": 1}, [db._Beitrag(web, {**eins, "startnummer": 1}, {}, None, None)])
        self.assertEqual(name, f"Nr. 1 {lang}frau, Ina (im Web: {lang}mann, Ina)")

    def test_abweichungen_nennen_jede_art_von_wert_mit_dem_jetzigen_stand(self):
        """Der Wert der Datei wird erst für die Meldung gelesen, bei jeder Art von Eintrag."""
        eintragen_ergebnis(self.datei, self.anna, self.T, None, None)
        self._hochladen()
        tid = self._im_web("Alpha", 30, 10)
        dq, dq_2 = list(db.DQ_GRUENDE)[:2]
        ab, ab_2 = list(db.ALLE_ABBRUCH_CODES)[:2]
        je_art = {"punkte": ((30, 10), (40, 20)), "dq": ((True, dq), (True, dq_2)), "abbruch": ((True, ab), (True, ab_2)),
                  "notiz": (("Regen",), ("Sonne",)), "skizze": ((5, 1), (6, 2))}

        def setzen(conn, nummer, gruppe, wert):
            spalten = db._spalten_zum_wert(gruppe, wert)
            conn.execute(f"UPDATE ergebnisse SET {', '.join(f'{s} = ?' for s in spalten)} WHERE teilnehmer_id = ?",
                         (*spalten.values(), nummer))
            conn.commit()

        werte = {g: je_art[g.partition(":")[0]] for g in db.WERT_GRUPPEN}
        for gruppe, (im_web, _hier) in werte.items():
            setzen(self.web["k1"], tid, gruppe, im_web)
        offen, _ = db.abweichungen_zum_web(self.datei, [self._stand("k1")])
        self.assertEqual({a.gruppe for a in offen}, set(db.WERT_GRUPPEN))
        self.assertEqual(db.abweichungen_text(self.datei, offen), [a.text for a in offen])  # nichts geändert: dieselben Zeilen
        for gruppe, (_im_web, hier) in werte.items():
            setzen(self.datei, self.anna, gruppe, hier)
        jetzt, _ = db.abweichungen_zum_web(self.datei, [self._stand("k1")])
        self.assertEqual(db.abweichungen_text(self.datei, offen), [a.text for a in jetzt])
        self.assertEqual(len(jetzt), len(offen))
        self.assertNotIn("hier nichts", str(jetzt))
        for gruppe, (im_web, _hier) in werte.items():
            setzen(self.datei, self.anna, gruppe, im_web)
        self.assertEqual(db.abweichungen_text(self.datei, offen), [])
        self.datei.execute("DELETE FROM ergebnisse")
        self.assertEqual(len(db.abweichungen_text(self.datei, offen)), len(offen))

    def test_rueckgaengig_bringt_den_ungesehenen_bericht_zurueck(self):
        """Der ersetzte Wert steht nur dort: Löschen und „Rückgängig“ dürfen ihn nicht verlieren."""
        beta = self._starter(2, "Beta")
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)
        self._im_web("Alpha", 47, 36)
        self._im_web("Beta", 30, 10)
        db.importiere_web_staende(self.datei, [self._stand("k1")], merken=True)
        vorher = db.offener_bericht(self.datei)
        sicherung = db.teilnehmer_sichern(self.datei, self.anna)
        delete_teilnehmer(self.datei, self.anna)
        self.assertNotIn("Alpha", str(db.offener_bericht(self.datei).abschnitte()))
        self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, sicherung))
        nachher = db.offener_bericht(self.datei)
        self.assertEqual((nachher.beide_geaendert, sorted(nachher.neu_eingetragen), nachher.aktualisiert),
                         (vorher.beide_geaendert, sorted(vorher.neu_eingetragen), 2))
        self.assertFalse(db.teilnehmer_wiederherstellen(self.datei, sicherung))  # gibt es schon: nichts doppelt
        self.assertEqual(db.offener_bericht(self.datei).aktualisiert, 2)
        # War er inzwischen zu sehen, ist er nicht mehr gemerkt und kommt auch nicht zurück.
        db.berichte_vergessen(self.datei)
        sicherung = db.teilnehmer_sichern(self.datei, beta)
        delete_teilnehmer(self.datei, beta)
        db.teilnehmer_wiederherstellen(self.datei, sicherung)
        self.assertIsNone(db.offener_bericht(self.datei))
        # Eine Datei ohne diese Tabelle (oder mit einer fremden) nimmt den Teilnehmer trotzdem auf.
        for sql in ("DROP TABLE web_bericht", "CREATE TABLE web_bericht (x)"):
            self.datei.execute(sql)
            delete_teilnehmer(self.datei, beta)
            self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, {**sicherung, "web_berichte": ['{"ersetzt": ["x"]}']}))

    def test_nachgeholter_bericht_auch_bei_unlesbarem_namen(self):
        self._hochladen()
        db.bericht_merken(self.datei, self.anna, {"ersetzt": ["Zeile"]})
        self.datei.execute("UPDATE teilnehmer SET nachname = CAST(x'eda080' AS TEXT)")
        self.assertEqual((db.offener_bericht(self.datei).ersetzt, db.offener_bericht(self.datei).dq_teilweise), (["Zeile"], []))

    def test_kein_hinweis_bei_abbruch_und_vor_der_neuen_po(self):
        for datum, status, erwartet in (("2027-01-01", {"disqualifiziert": True}, 1), ("2026-12-31", {"disqualifiziert": True}, 0),
                                        ("2027-01-01", {"abbruch": True}, 0)):
            with self.subTest(datum=datum, status=status):
                self.setUp()
                set_veranstaltung(self.datei, verein="Testverein", datum=datum)
                self._starter(2, "Alpha", art="ED", disziplin="Flächensuche")
                self._hochladen()
                db.setze_ergebnis_status(self.web["k1"], list_teilnehmer(self.web["k1"])[0]["id"], weitergeben=False,
                                         **{"disqualifiziert": False, "abbruch": False, **status})
                bericht = self._holen()
                self.assertEqual((len(bericht.dq_teilweise), bericht.aktualisiert), (erwartet, 1))

    def test_andere_wege_merken_keinen_bericht(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        self._holen()
        self.assertIsNone(db.offener_bericht(self.datei))

    def test_eigene_termine_beachten(self):
        self._hochladen()
        self._hochladen("k2")
        self.assertEqual(db.eigene_beachten(self.datei, "s", {"k1": "Eins", "k2": "Zwei", "fremd": "X"}), {})
        self.assertEqual(db.eigene_beachten(self.datei, "anderer Server", {}), {})
        self.assertEqual(db.eigene_beachten(self.datei, "s", {"k2": "Zwei"}), {"k1": "Eins"})
        self.assertEqual(db.eigene_beachten(self.datei, "s", {"k2": "Zwei"}), {"k1": "Eins"})  # bis es gesagt ist
        db.eigene_nicht_beachten(self.datei, ["k1"])
        self.assertEqual(db.eigene_beachten(self.datei, "s", {"k2": "Zwei"}), {})
        self.assertEqual(db.eigene_termine(self.datei), {"k1", "k2"})

    def test_loeschen_geht_auch_mit_beschaedigtem_abgleich(self):
        for stand in ("{", "[1]", "null", "[[]]"):
            with self.subTest(stand=stand):
                self.setUp()
                self._hochladen(bestaetigt=False)
                self.datei.execute("UPDATE web_upload SET stand = ?", (stand,))
                delete_teilnehmer(self.datei, self.anna)
                self.assertEqual((list_teilnehmer(self.datei), self._abgleich_text()), ([], ""))
        self.setUp()
        self.datei.executescript("CREATE TABLE web_basis (x); CREATE TABLE web_upload (y)")
        delete_teilnehmer(self.datei, self.anna)
        self.assertEqual(list_teilnehmer(self.datei), [])

    def test_loeschen_und_rueckgaengig_gehen_auch_mit_unlesbaren_vermerken(self):
        for tabelle in (web_beleg.TABELLE, web_beleg.TABELLE_STARTER):
            with self.subTest(tabelle=tabelle):
                self.setUp()
                web_beleg.beleg_eintragen(self.datei, "77", "termin_1", "aa")
                web_beleg.starter_eintragen(self.datei, "77", "termin_1", {self.anna: "a"})
                self.datei.execute(f"UPDATE {tabelle} SET summe = CAST(x'ff' AS TEXT)")
                self.datei.commit()
                gesichert = db.teilnehmer_sichern(self.datei, self.anna)
                self.assertNotIn("web_belege" if tabelle == web_beleg.TABELLE else "web_starter", gesichert)
                delete_teilnehmer(self.datei, self.anna)
                self.assertEqual(list_teilnehmer(self.datei), [])
                self.assertTrue(db.teilnehmer_wiederherstellen(self.datei, gesichert))
                self.assertEqual([t["id"] for t in list_teilnehmer(self.datei)], [self.anna])
        # Was unlesbar war, belegt danach nichts mehr.
        for was in (lambda: web_beleg.belege_behalten(self.datei, {("77", "termin_1"): "aa"}), lambda: db.delete_teilnehmer(self.datei, self.anna)):
            self.setUp()
            eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
            web_beleg.beleg_eintragen(self.datei, "77", "termin_1", "aa")
            self.datei.execute(f"UPDATE {web_beleg.TABELLE} SET summe = CAST(x'ff' AS TEXT)")
            was()
            self.assertEqual(self.datei.execute(f"SELECT COUNT(*) FROM {web_beleg.TABELLE}").fetchone()[0], 0)

    def test_rueckgaengig_geht_auch_wenn_die_belege_waehrend_der_arbeit_beschaedigt_werden(self):
        """Tabelle oder Index beschädigt: Der gelöschte Teilnehmer kommt trotzdem zurück, und kein Beleg gilt mehr."""
        for beschaedigt in (web_beleg.TABELLE, f"sqlite_autoindex_{web_beleg.TABELLE}_1"):
            with self.subTest(beschaedigt=beschaedigt), tempfile.TemporaryDirectory() as ordner:
                pfad = os.path.join(ordner, "t.sqlite")
                with closing(init_db(pfad)) as conn:
                    anna = add_teilnehmer(conn, NeuerTeilnehmer(
                        nachname="Alpha", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
                    web_beleg.beleg_eintragen(conn, "77", "termin_1", "aa")
                    seite = conn.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (beschaedigt,)).fetchone()[0]
                    groesse = conn.execute("PRAGMA page_size").fetchone()[0]
                with open(pfad, "r+b") as datei:
                    datei.seek((seite - 1) * groesse)
                    datei.write(b"\xff" * 200)
                with closing(sqlite3.connect(pfad)) as conn:
                    conn.row_factory = sqlite3.Row
                    conn.execute("PRAGMA foreign_keys = ON")
                    web_beleg.starter_eintragen(conn, "77", "termin_1", {anna: "a"})  # sein Eintrag wird mit gelöscht: Schreiben vorweg
                    gesichert = db.teilnehmer_sichern(conn, anna)
                    delete_teilnehmer(conn, anna)
                    gesichert.pop("web_belege", None)  # wie nach einem Stand ohne Belege: Alle müssen weg
                    self.assertTrue(db.teilnehmer_wiederherstellen(conn, gesichert))
                with closing(sqlite3.connect(pfad)) as conn:
                    self.assertEqual(conn.execute("SELECT id, nachname FROM teilnehmer").fetchall(), [(anna, "Alpha")])
                    self.assertEqual([s for s in web_beleg.belege_lesen(conn).values() if s], [])

    def test_beschaedigte_vermerke_halten_nichts_auf(self):
        """Prüfung 11, F4: Eine der Tabellen zum Web (oder ihr Index) ist beschädigt, schon vor dem Löschen oder erst danach: Löschen,
        „Rückgängig“ und das Zurückholen eines Werts gehen und stehen in der Datei; sonst ändert sich nichts."""
        tabellen = (web_beleg.TABELLE, web_beleg.TABELLE_STARTER, "web_basis", "web_bericht", "web_bericht_letzter", "web_upload")
        for name in [*tabellen, *(f"sqlite_autoindex_{t}_1" for t in tabellen)]:
            for wann in ("vorher", "dazwischen"):
                with self.subTest(name=name, wann=wann), tempfile.TemporaryDirectory() as ordner:
                    pfad = os.path.join(ordner, "t.sqlite")

                    def oeffnen():
                        conn = sqlite3.connect(pfad)
                        conn.row_factory = sqlite3.Row
                        conn.execute("PRAGMA foreign_keys = ON")
                        return closing(conn)

                    def beschaedigen():
                        with oeffnen() as conn:
                            seite = conn.execute("SELECT rootpage FROM sqlite_master WHERE name = ?", (name,)).fetchone()
                            groesse = conn.execute("PRAGMA page_size").fetchone()[0]
                        if seite is None:
                            return False
                        with open(pfad, "r+b") as datei:
                            datei.seek((seite[0] - 1) * groesse)
                            datei.write(b"\xff" * 200)
                        return True

                    self.setUp()  # mit Vergleichsbasis, wie nach dem Hochladen
                    beta = self._starter(2, "Beta")
                    self._hochladen()
                    db.eintragen_ergebnis(self.datei, self.anna, self.T, 10, 10)
                    web_beleg.beleg_eintragen(self.datei, "77", "termin_1", "aa")
                    web_beleg.starter_eintragen(self.datei, "77", "termin_1", {self.anna: "a", beta: "b"})
                    with closing(sqlite3.connect(pfad)) as ziel:
                        self.datei.backup(ziel)
                    kopie = sqlite3.connect(":memory:")
                    kopie.row_factory = sqlite3.Row
                    self.addCleanup(kopie.close)
                    self.datei.backup(kopie)
                    with oeffnen() as conn:
                        db.eintragen_ergebnis(conn, self.anna, self.T, 30, 20)
                    if wann == "vorher" and not beschaedigen():
                        continue  # diese Tabelle hat keinen Index oder gibt es hier nicht
                    with oeffnen() as conn:
                        self.assertEqual(db.ergebnis_werte_wiederherstellen(conn, kopie, [(self.anna, self.T), (self.anna, "dq_grund")]), 2)  # auch ein leerer
                        belegt = [s for s in web_beleg.belege_lesen(conn).values() if s]
                        self.assertEqual(belegt, [] if (name, wann) == (web_beleg.TABELLE, "vorher") else ["aa"])  # auch die Kopie belegt ihn
                        self.assertEqual(web_beleg.aus_kopie_lesen(conn), None if wann == "vorher" and web_beleg.TABELLE in name
                                         else frozenset({self.anna}))  # None: dann lieber fragen
                        gesichert = db.teilnehmer_sichern(conn, self.anna)
                        delete_teilnehmer(conn, self.anna)
                    with oeffnen() as conn:
                        self.assertEqual([t["id"] for t in list_teilnehmer(conn)], [beta])
                    if wann == "dazwischen" and not beschaedigen():
                        continue
                    with oeffnen() as conn:
                        self.assertTrue(db.teilnehmer_wiederherstellen(conn, gesichert))
                    with oeffnen() as conn:
                        self.assertEqual([t["id"] for t in list_teilnehmer(conn)], [self.anna, beta])
                        self.assertEqual(db.get_ergebnis(conn, self.anna)["suche_truemmerfeld"], 10)

    def test_beleg_bleibt_nicht_still_stehen_wenn_die_datei_nur_gesperrt_ist(self):
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "t.sqlite")
            with closing(sqlite3.connect(pfad)) as conn, closing(sqlite3.connect(pfad, timeout=0)) as zweite:
                web_beleg.beleg_eintragen(conn, "77", "termin_1", "aa")
                conn.execute("BEGIN IMMEDIATE")
                with self.assertRaises(sqlite3.OperationalError):
                    web_beleg.belege_behalten(zweite, {})
                conn.rollback()
                self.assertEqual(web_beleg.belege_lesen(zweite), {("77", "termin_1"): "aa"})

    def test_was_nur_im_web_steht_wird_ohne_blick_auf_die_basis_genannt(self):
        beta = self._starter(2, "Beta")
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()

        def nur_im_web():
            return db.nur_im_web(self.datei, [self._stand("k1")])

        self.assertEqual(nur_im_web(), [])
        self._im_web("Beta", 47, 36)
        self.assertEqual(nur_im_web(), ["Nr. 2 Beta, Ina – Trümmerfeld: im Web 47/36 (k1), hier nichts"])
        self._holen()
        self.assertEqual(nur_im_web(), [])
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 21)  # am PC berichtigt
        setze_ergebnis_status(self.datei, self.anna, True, False)  # im Web leer: dort ginge nichts verloren
        eintragen_ergebnis(self.datei, beta, self.T, None, None)
        self.assertEqual(self._holen().vollstaendig, True)
        self.assertEqual(nur_im_web(), ["Nr. 1 Alpha, Ina – Trümmerfeld: im Web 40/20 (k1), hier 41/21",
                                        "Nr. 2 Beta, Ina – Trümmerfeld: im Web 47/36 (k1), hier nichts"])
        delete_teilnehmer(self.datei, beta)
        self.assertEqual(len(nur_im_web()), 2)
        self.assertIn("Trümmerfeld 47/36", nur_im_web()[1])

    NUR_HIER = ("Steht nur in deiner Datei und bleibt. Was vorher im Web stand, weiß das Programm nicht: Vielleicht hat ein "
                "Richter es dort entfernt. Dann lösch es hier selbst:")

    def _alles_nur_hier(self):
        setze_ergebnis_status(self.datei, self.anna, True, True, abbruch_grund="krankheit")
        db.setze_notiz(self.datei, self.anna, self.T, "nur hier")
        db.setze_skizze(self.datei, self.anna, self.T, 5, None)
        return db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))

    def test_ohne_basis_bleibt_was_nur_hier_steht(self):
        """Ob ein Richter es im Web entfernt hat, weiß das Programm nicht: Es bleibt, und der Bericht nennt es. Danach gibt es eine
        Basis, die das Behaltene nicht für den Stand im Web hält."""
        for termine in (1, 2):
            with self.subTest(termine=termine):
                self.setUp()
                for n in range(termine):
                    self._hochladen(f"k{n + 1}")
                stand = self._alles_nur_hier()
                eintragen_ergebnis(self.web["k1"], next(t["id"] for t in list_teilnehmer(self.web["k1"])), self.T, 47, 36)
                self.datei.execute("DROP TABLE web_basis")
                self.assertEqual(self._fragen(), [])
                bericht = self._holen()
                erwartet = {**stand, f"punkte:{self.T}": (47, 36)}
                self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), erwartet)
                self.assertEqual(dict(bericht.abschnitte())[self.NUR_HIER], [
                    "Nr. 1 Alpha, Ina – Disqualifikation: ja", "Nr. 1 Alpha, Ina – Abbruch: ja (Krankheit)",
                    "Nr. 1 Alpha, Ina – Notiz Trümmerfeld: „nur hier“",
                    "Nr. 1 Alpha, Ina – Skizze Trümmerfeld: " + db._wert_text(f"skizze:{self.T}", stand[f"skizze:{self.T}"])
                    + ". Die Position lässt sich nur im Web löschen: neu veröffentlichen, dort löschen, noch einmal holen"])
                self.assertEqual((bericht.vollstaendig, bericht.zu_pruefen, bericht.bleibt), (True, 4, []))
                for kennung in self.web:
                    self.assertFalse(db.neues_im_web(db.basis_lesen(self.datei)[kennung], [e for _t, e in self._stand(kennung).paare]))
                self.assertEqual(db.nur_im_web(self.datei, [self._stand(k) for k in self.web]), [])
                zweiter = self._holen()  # jetzt mit Basis: deine Änderung
                self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), erwartet)
                self.assertEqual((zweiter.aktualisiert, zweiter.nur_hier, len(zweiter.bleibt), zweiter.vollstaendig), (0, [], 4, True))
                # Neu veröffentlicht steht es auch im Web; dort gelöscht, verschwindet es beim nächsten Holen auch hier.
                self._hochladen("neu")
                self.web = {"neu": self.web["neu"]}
                self.assertEqual(self._holen().abschnitte(), [])
                self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), erwartet)
                web = self.web["neu"]
                im_web = next(t["id"] for t in list_teilnehmer(web))
                setze_ergebnis_status(web, im_web, False, False)
                db.setze_notiz(web, im_web, self.T, None)
                db.setze_skizze(web, im_web, self.T, None, None)
                self._holen()
                self.assertEqual({g for g, w in db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)).items() if not db.ist_leer(w)},
                                 {f"punkte:{self.T}"})

    def test_basis_ohne_einen_wert(self):
        """War ein Wert beim letzten Holen offen, fehlt er in der Basis: dieselbe Regel nur für ihn."""
        self._hochladen()
        stand = self._alles_nur_hier()
        werte = json.loads(self.datei.execute("SELECT werte FROM web_basis").fetchone()[0])
        for gruppe in ("dq", "abbruch", f"notiz:{self.T}", f"skizze:{self.T}"):
            del werte[gruppe]
        self.datei.execute("UPDATE web_basis SET werte = ?", (json.dumps(werte),))
        self.datei.commit()
        self.assertEqual(len(self._holen().nur_hier), 4)
        self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), stand)

    def test_ohne_basis_status_hier_und_im_web(self):
        """(Disqualifikation, Abbruch) mit Gründen: hier, im Web, danach, dazu wie viele Angaben der Bericht als „nur hier“ nennt.
        Beides nebeneinander ist zulässig (Marco 21.09.2026), deshalb bleibt jede Angabe, die nur hier steht."""
        dq = lambda grund=None: ((True, grund), (False, None))  # noqa: E731
        ab = lambda grund: ((False, None), (True, grund))  # noqa: E731
        beide = ((True, None), (True, "krankheit"))
        nichts = ((False, None), (False, None))
        for hier, web, danach, genannt in (
                (dq("fehlverhalten_hf"), nichts, dq("fehlverhalten_hf"), 1),
                (ab("krankheit"), nichts, ab("krankheit"), 1),
                (beide, nichts, beide, 2),
                (dq(), ab("krankheit"), beide, 1),
                (ab("krankheit"), dq(), beide, 1),
                (beide, ab("krankheit"), beide, 1),
                (beide, dq(), beide, 1),
                (beide, ab("ungehorsam"), (beide[0], (True, "ungehorsam")), 1),
                (dq("fehlverhalten_hf"), dq(), dq("fehlverhalten_hf"), 1),
                (ab("krankheit"), ab(None), ab("krankheit"), 1),
                (beide, ab(None), beide, 2),
                (nichts, beide, beide, 0),
                (ab("krankheit"), ab("ungehorsam"), ab("ungehorsam"), 0),
                (ab("fehlverhalten"), ab("ungehorsam"), ab("ungehorsam"), 0),  # Gründe der neuen PO haben eine eigene Spalte
                (ab("ungehorsam"), ab("fehlverhalten"), ab("fehlverhalten"), 0),
                (ab("fehlverhalten"), ab(None), ab("fehlverhalten"), 1),
                (dq(), dq("fehlverhalten_hf"), dq("fehlverhalten_hf"), 0)):
            for termine in (1, 2):
                with self.subTest(hier=hier, web=web, termine=termine):
                    self.setUp()
                    for n in range(termine):
                        self._hochladen(f"k{n + 1}")
                    setze_ergebnis_status(self.datei, self.anna, hier[0][0], hier[1][0], abbruch_grund=hier[1][1], dq_grund=hier[0][1])
                    for conn in self.web.values():
                        setze_ergebnis_status(conn, list_teilnehmer(conn)[0]["id"], web[0][0], web[1][0], abbruch_grund=web[1][1],
                                              dq_grund=web[0][1])
                    self.datei.execute("DROP TABLE web_basis")
                    bericht = self._holen()
                    werte = db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))
                    self.assertEqual(((werte["dq"], werte["abbruch"]), len(bericht.nur_hier)), (danach, genannt))
                    e = get_ergebnis(self.datei, self.anna)
                    self.assertIn(None, (e["abbruch_grund"], e["abbruch_grund_neu"]))
                    self.assertEqual(db.nur_im_web(self.datei, [self._stand(k) for k in self.web]), [])
                    self.assertEqual(bericht.vollstaendig, True)
                    if hier != danach and not db.ist_leer(hier[0] + hier[1]):
                        self.assertEqual(len(bericht.ersetzt), 1)
                    self.assertEqual(self._holen().vollstaendig, True)
                    werte = db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))
                    self.assertEqual((werte["dq"], werte["abbruch"]), danach)

    def test_ohne_basis_kammer_nur_hier(self):
        """(Behältnis, Kammer) hier, im Web, danach. Eine Kammer gehört zu ihrem Behältnis und wandert nicht zu einem anderen."""
        b = "Behältnisstrecke"
        for hier, web, danach, genannt, ersetzt in (
                ((2, 1), (2, None), (2, 1), ["Skizze Behältnisstrecke: Behältnis 2, Kammer 1 (im Web: Behältnis 2)"], []),
                ((2, None), (2, 1), (2, 1), [], ["Skizze Behältnisstrecke: Behältnis 2 → Behältnis 2, Kammer 1"]),
                ((2, 1), (3, None), (3, None), [], ["Skizze Behältnisstrecke: Behältnis 2, Kammer 1 → Behältnis 3"]),
                ((2, 1), (2, 3), (2, 3), [], ["Skizze Behältnisstrecke: Behältnis 2, Kammer 1 → Behältnis 2, Kammer 3"])):
            for termine in (1, 2):
                with self.subTest(hier=hier, web=web, termine=termine):
                    self.setUp()
                    for n in range(termine):
                        self._hochladen(f"k{n + 1}")
                    db.setze_skizze(self.datei, self.anna, b, *hier)
                    for conn in self.web.values():
                        db.setze_skizze(conn, list_teilnehmer(conn)[0]["id"], b, *web)
                    self.datei.execute("DROP TABLE web_basis")
                    bericht = self._holen()
                    self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))[f"skizze:{b}"], danach)
                    self.assertEqual([z.partition(" – ")[2].partition(". ")[0] for z in bericht.nur_hier], genannt)
                    self.assertEqual([z.partition(" – ")[2] for z in bericht.ersetzt], ersetzt)
                    self.assertEqual(db.nur_im_web(self.datei, [self._stand(k) for k in self.web]), [])
                    self._holen()
                    self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))[f"skizze:{b}"], danach)

    def test_mit_basis_verschwindet_ein_im_web_entfernter_teil(self):
        """Ist der letzte Abgleich bekannt, gilt weiter, was seither geändert wurde, auch für einen Grund oder eine Kammer."""
        b = "Behältnisstrecke"
        setze_ergebnis_status(self.datei, self.anna, True, True, abbruch_grund="krankheit", dq_grund="fehlverhalten_hf")
        db.setze_skizze(self.datei, self.anna, b, 2, 1)
        self._hochladen()
        web = self.web["k1"]
        im_web = list_teilnehmer(web)[0]["id"]
        setze_ergebnis_status(web, im_web, True, True)
        db.setze_skizze(web, im_web, b, 2, None)
        self.assertEqual(self._holen().nur_hier, [])
        werte = db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))
        self.assertEqual((werte["dq"], werte["abbruch"], werte[f"skizze:{b}"]), ((True, None), (True, None), (2, None)))

    def test_ohne_basis_aeltere_web_version_ohne_die_neuen_spalten(self):
        """Den Grund kann dort niemand entfernt haben: Er bleibt, und der Bericht behauptet nichts."""
        self._hochladen()
        setze_ergebnis_status(self.datei, self.anna, True, True, abbruch_grund="fehlverhalten", dq_grund="fehlverhalten_hf")
        db.setze_skizze(self.datei, self.anna, "Behältnisstrecke", 2, 1)
        vorher = db.werte_je_gruppe(get_ergebnis(self.datei, self.anna))
        self.datei.execute("DROP TABLE web_basis")
        (t, e), = self._stand("k1").paare
        e = {**{s: w for s, w in e.items() if s not in ("abbruch_grund_neu", "dq_grund", "kammer_behaeltnis")},
             "disqualifiziert": 1, "abbruch": 1, "position_behaeltnis": 2}
        bericht = importiere_ergebnisse_aus_liste(self.datei, [dict(t, ergebnis=e)])
        self.assertEqual(db.werte_je_gruppe(get_ergebnis(self.datei, self.anna)), vorher)
        self.assertEqual((bericht.nur_hier, bericht.aktualisiert), ([], 0))

    def test_ohne_basis_disqualifikation_hier_punkte_im_web(self):
        self._hochladen()
        setze_ergebnis_status(self.datei, self.anna, True, False)
        self._im_web("Alpha", 47, 36)
        self.datei.execute("DROP TABLE web_basis")
        bericht = self._holen()
        self.assertEqual((self._punkte(), get_ergebnis(self.datei, self.anna)["disqualifiziert"]), ((47, 36), 1))
        self.assertEqual((len(bericht.neu_eingetragen), len(bericht.nur_hier)), (1, 1))

    def test_ohne_basis_gleicher_hund_nur_teilweise_im_web(self):
        """Neue PO: hier gilt die Disqualifikation für beide Starts des Hundes, im Web steht sie nur bei einem."""
        set_veranstaltung(self.datei, verein="V", datum="2027-05-08")
        zweiter = self._starter(2, "Alpha", art="ED", stufe=1, disziplin="Flächensuche")
        self._hochladen()
        setze_ergebnis_status(self.datei, self.anna, True, False)
        self.assertEqual(get_ergebnis(self.datei, zweiter)["disqualifiziert"], 1)
        web = self.web["k1"]
        setze_ergebnis_status(web, list_teilnehmer(web)[0]["id"], True, False, weitergeben=False)
        self.datei.execute("DROP TABLE web_basis")
        bericht = self._holen()
        self.assertEqual([get_ergebnis(self.datei, t)["disqualifiziert"] for t in (self.anna, zweiter)], [1, 1])
        self.assertEqual(bericht.nur_hier, ["Nr. 2 Alpha, Ina – Disqualifikation: ja"])

    def test_neues_im_web(self):
        self._starter(2, "Beta")
        self._hochladen()

        def neues():
            return db.neues_im_web(db.basis_lesen(self.datei).get("k1"), [e for _t, e in self._stand("k1").paare])

        self.assertFalse(neues())
        self._im_web("Beta", 47, 36)
        self.assertTrue(neues())
        self._holen()
        self.assertFalse(neues())
        self._im_web("Beta", None, None)  # auch Gelöschtes ist neu
        self.assertTrue(neues())
        ergebnisse = [e for _t, e in self._stand("k1").paare]
        self.assertFalse(db.neues_im_web(None, ergebnisse))  # ohne Vergleich zählt nur, was eingetragen ist
        self._im_web("Beta", 0, 0)
        self.assertTrue(db.neues_im_web(None, [e for _t, e in self._stand("k1").paare]))
        self.assertTrue(db.neues_im_web(None, ["x"]))  # im Zweifel ja

    def test_unterschied_zwischen_zwei_terminen_ist_kein_fehlender_wert(self):
        self._hochladen()
        self._hochladen("k2")
        self._im_web("Alpha", 40, 20)
        self._im_web("Alpha", 47, 36, kennung="k2")
        eintragen_ergebnis(self.datei, self.anna, self.T, 47, 36)
        eins, zwei = self._stand("k1"), self._stand("k2")
        zeile = "Nr. 1 Alpha, Ina – Trümmerfeld: im Web 40/20 (k1), hier 47/36"
        self.assertEqual(db.unterschiede_zum_web(self.datei, [eins, zwei]), ([], [zeile]))
        self.assertEqual(db.unterschiede_zum_web(self.datei, [eins], [zwei]), ([], [zeile]))
        self.assertEqual(db.unterschiede_zum_web(self.datei, [eins]), ([zeile], []))
        self.assertEqual(db.unterschiede_zum_web(self.datei, [zwei], [eins]), ([], []))
        eintragen_ergebnis(self.datei, self.anna, self.T, 48, 37)
        self.assertEqual([len(z) for z in db.unterschiede_zum_web(self.datei, [eins, zwei])], [2, 0])

    def test_nur_neue_startnummern_sind_kein_fehlender_wert(self):
        self._hochladen()
        self._im_web("Alpha", 40, 20)
        self._holen()
        self.datei.execute("UPDATE teilnehmer SET startnummer = 11")
        self.assertEqual(db.nur_im_web(self.datei, [self._stand("k1")]), [])
        eintragen_ergebnis(self.datei, self.anna, self.T, 41, 20)
        self.assertEqual(len(db.nur_im_web(self.datei, [self._stand("k1")])), 1)

    def test_teilnehmer_vergleichen(self):
        """Wer aus einem Web-Termin nicht in der Datei steht; eine neue Startnummer oder „keine Teilnahme“ macht niemanden fremd."""
        beta = self._starter(2, "Beta")
        self._hochladen()
        stand = self._stand("k1")
        self.assertEqual(db.teilnehmer_vergleichen(self.datei, stand), (2, []))
        self.datei.execute("UPDATE teilnehmer SET startnummer = startnummer + 10, keine_teilnahme = 1")
        self.assertEqual(db.teilnehmer_vergleichen(self.datei, stand), (2, []))
        self.datei.execute("UPDATE teilnehmer SET startnummer = startnummer - 10, keine_teilnahme = 0")
        delete_teilnehmer(self.datei, beta)
        self._starter(2, "Gamma")
        passende, fremd = db.teilnehmer_vergleichen(self.datei, stand)
        self.assertEqual((passende, len(fremd)), (1, 1))
        self.assertIn("Beta", fremd[0])
        kaputt = db.web_stand([dict(t, ergebnis=dict(e), **({"stufe": "1"} if t["nachname"] == "Alpha" else {})) for t, e in stand.paare], "k1")
        self.assertEqual(db.teilnehmer_vergleichen(self.datei, kaputt)[1][-1], "Alpha, Ina")

    def test_teilnehmer_vergleichen_nach_bestaetigtem_start(self):
        """Nur der Nachname ist anders, und der Nutzer sagt „derselbe Start“: Die Werte kommen an, gleich heißt er deshalb nicht."""
        self._starter(2, "Beta")
        self._hochladen()
        self.datei.execute("UPDATE teilnehmer SET nachname = 'Alfa' WHERE nachname = 'Alpha'")
        self._im_web("Alpha", 40, 20)
        stand = self._stand("k1")
        db.importiere_web_staende(self.datei, [stand], db.offene_fragen(self.datei, [stand]))
        self.assertEqual(self._punkte(), (40, 20))
        passende, fremd = db.teilnehmer_vergleichen(self.datei, stand)
        self.assertEqual((passende, len(fremd)), (1, 1))
        self.assertIn("Alpha", fremd[0])

    def test_unbrauchbare_angaben_aus_dem_netz(self):
        """Ein Eintrag, mit dem sich nicht rechnen lässt, wird genannt und sonst übergangen; alles andere kommt an."""
        beta = self._starter(2, "Beta")
        self._hochladen(bestaetigt=False)
        self._im_web("Alpha", 47, 36)
        self._im_web("Beta", 48, 37)
        upload, = db.uploads_lesen(self.datei)
        for feld, wert in (("teilnehmer_id", 2 ** 70), ("teilnehmer_id", "1"), ("teilnehmer_id", [1]), ("teilnehmer_id", True),
                           ("suche_truemmerfeld", 2 ** 63), ("notiz_truemmerfeld", ["x"]), ("position_truemmerfeld", {"a": 1}),
                           ("art", ["DK"]), ("stufe", [1]), ("stufe", 2 ** 64), ("stufe", "1"), ("disziplin", {}), ("startnummer", 2 ** 64)):
            with self.subTest(feld=feld, wert=str(wert)[:20]):
                liste = [dict(t, ergebnis=dict(e)) for t, e in self._stand("k1").paare]
                (liste[1] if feld in liste[1] else liste[1]["ergebnis"])[feld] = wert
                stand = db.web_stand(liste, "k1", "k1")
                self.assertEqual((len(stand.paare), stand.ungueltig), (1, ("Beta, Ina",)))
                self.assertFalse(db.basis_nach_upload(self.datei, upload, stand, upload.kennung))
                ziel = self._kopie()
                self.assertEqual((db.offene_fragen(ziel, [stand]), db.ohne_vergleich(ziel, [stand])), ([], []))
                bericht = db.importiere_web_staende(ziel, [stand])
                self.assertEqual((bericht.fehler, bericht.vollstaendig), (["Beta, Ina"], False))
                self.assertEqual([get_ergebnis(ziel, i)["suche_truemmerfeld"] for i in (self.anna, beta)], [47, None])

    def test_basis_eines_anderen_teilnehmers_zaehlt_nicht(self):
        """Die Angaben zweier Starts wurden in der Datei getauscht: Der Web-Start gehört jetzt zum anderen. Dessen leere Felder
        sind keine Änderung am PC."""
        beta = self._starter(2, "Beta")
        self._hochladen()
        self._im_web("Alpha", 40, 20)
        self._holen()
        for tid, nachname, nummer in ((self.anna, "Zwischen", 9), (beta, "Alpha", 1), (self.anna, "Beta", 2)):
            self.datei.execute("UPDATE teilnehmer SET nachname = ?, startnummer = ? WHERE id = ?", (nachname, nummer, tid))
        self.datei.commit()
        self._holen()
        self.assertEqual(self._punkte(beta), (40, 20))

    def test_unberuehrt_nur_ohne_jede_aenderung(self):
        self._hochladen()
        ergebnisse = [e for _t, e in self._stand("k1").paare]
        zeilen = db.basis_lesen(self.datei)["k1"]
        self.assertTrue(db.basis_unberuehrt(zeilen, ergebnisse))
        for falsch in ({}, None):
            self.assertFalse(db.basis_unberuehrt(falsch, ergebnisse))
        for liste in ([], [None], [{}], [{**ergebnisse[0], "teilnehmer_id": 99}], [{**ergebnisse[0], "disqualifiziert": 1, "dq_grund": []}],
                      [{**ergebnisse[0], "position_truemmerfeld": 3}], ["x"]):
            self.assertFalse(db.basis_unberuehrt(zeilen, liste), liste)

    def test_kaputte_basis_zaehlt_als_keine(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        for spalte, wert in (("werte", "{"), ("werte", "[]"), ("werte", "1"), ("werte", '{"punkte:Trümmerfeld": 5}'), ("paar", "{x"),
                             ("werte", '{"punkte:Trümmerfeld": [{"a": 1}, 2]}'), ("werte", "[" * 100000), ("teilnehmer_id", "x")):
            with self.subTest(spalte=spalte, wert=wert[:20]):
                self.setUp()
                self._hochladen()
                self._im_web("Alpha", 47, 36)
                self.datei.execute(f"UPDATE web_basis SET {spalte} = ?", (wert,))
                self.assertEqual((self._holen().fehler, self._punkte()), ([], (47, 36)))
        self.setUp()
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        self.datei.executescript("DROP TABLE web_basis; CREATE TABLE web_basis (x); DROP TABLE web_upload; CREATE TABLE web_upload (y)")
        self.assertEqual((self._holen().fehler, self._punkte()), ([], (47, 36)))
        for stand in ("{", "[1]", '[[1, [{"a": 1}], {}]]', "null"):
            self.datei.executescript("DROP TABLE web_upload")
            db.upload_vormerken(self.datei, [])
            self.datei.execute("UPDATE web_upload SET stand = ?", (stand,))
            self.assertEqual(db.uploads_lesen(self.datei), [])

    def test_datei_bleibt_fuer_aeltere_versionen_lesbar(self):
        """Ältere Versionen lehnen unbekannte Fremdschlüssel ab, übergehen aber unbekannte Tabellen. Der Fingerabdruck der
        bekannten Fremdschlüssel steht hier fest, damit eine neue Tabelle mit einem auffällt."""
        self._hochladen()
        self._holen()
        db.pruefe_termin_aufbau(self.datei)
        self.assertEqual({(z[0], z[2]) for z in db._fremdschluessel(self.datei)}, {
            ("ergebnisse", "teilnehmer"), ("zeitplan_eintrag", "zeitplan_richter")})
        self.assertNotIn("web_basis", db._soll_spalten())  # nicht im Schema, sonst stünde sie auch in jedem Web-Termin

    def test_aeltere_version_holt_dazwischen(self):
        """Sie kennt die Basis nicht und lässt sie stehen; die ist dann älter als die Werte, nie neuer."""
        self._hochladen()
        self._im_web("Alpha", 40, 20)
        importiere_ergebnisse_aus_liste(self.datei, [dict(t, ergebnis=e) for t, e in self._stand("k1").paare])  # ohne Kennung
        self.assertEqual(self._punkte(), (40, 20))
        self.assertEqual(self._holen().abschnitte(), [])
        self._im_web("Alpha", 47, 36)
        self._holen()
        self.assertEqual(self._punkte(), (47, 36))

    def test_kopie_zum_hochladen_enthaelt_nur_was_der_server_uebernimmt(self):
        """Der Web-Termin wird daraus genau derselbe wie aus der Datei selbst, und die Datei bleibt, wie sie ist."""
        set_veranstaltung(self.datei, verein="Musterverein", datum="2027-05-08", ort="Musterstadt", meldestelle="Meldestelle 1")
        voll = dict.fromkeys(("verein", "zwingername", "strasse", "hausnummer", "plz", "ort", "email", "telefon", "rasse", "chip_nr",
                              "mitgliedsnummer", "halter_vorname", "halter_nachname", "halter_ort", "halter_lu_nr", "verband"), "Angabe 1")
        beta = self._starter(7, "Beta", **voll, bezahlt=True, schulterhoehe_cm=44, geburtsdatum="2001-02-03", geschlecht="Hündin")
        eintragen_ergebnis(self.datei, beta, self.T, 40, 20)
        setze_ergebnis_status(self.datei, beta, True, True, abbruch_grund="krankheit", dq_grund="fehlverhalten_hf")
        setze_notiz(self.datei, beta, self.T, "Notiz 1")
        setze_skizze(self.datei, beta, self.T, 5)
        db.setze_keine_teilnahme(self.datei, self._starter(3, "Gamma"), True)
        self._hochladen()
        web_beleg.beleg_eintragen(self.datei, "datenbank", "termin_1", "Belegsumme")
        web_beleg.starter_eintragen(self.datei, "datenbank", "termin_1", {beta: "Startersumme"})

        def inhalt(conn):
            return {t: [tuple(z) for z in conn.execute(f"SELECT * FROM {t}").fetchall()]
                    for t in sorted(z[0] for z in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall())}

        vorher, stand = inhalt(self.datei), db.hochgeladener_stand(self.datei)
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "termin.sqlite")
            self.assertEqual(db.kopie_zum_hochladen(self.datei, pfad), stand)
            self.assertEqual(os.listdir(ordner), ["termin.sqlite"])
            with contextlib.closing(init_db(pfad)) as kopie:
                aus_der_kopie, aus_der_datei = self._db(), self._db()
                kopiere_termin_daten(kopie, aus_der_kopie)
                self.assertFalse(set(inhalt(kopie)) & {"web_basis", "web_upload", "web_eigen", "web_bericht", web_beleg.TABELLE, web_beleg.TABELLE_STARTER})
        kopiere_termin_daten(self.datei, aus_der_datei)
        self.assertEqual(inhalt(aus_der_kopie), inhalt(aus_der_datei))
        self.assertEqual([t["nachname"] for t in list_teilnehmer(aus_der_kopie)], ["Alpha", "Beta"])
        self.assertEqual(inhalt(self.datei), vorher)

    def test_kennung_unabhaengig_von_der_zeitzone(self):
        zeit = datetime.datetime(2026, 12, 25, 10, 0, tzinfo=datetime.timezone.utc)
        def kennung(schema, wann):
            return db.termin_kennung(db.TerminInfoPostgres(1, schema, None, None, None, 0, wann))
        self.assertEqual(kennung("termin_1", zeit),
                         kennung("termin_1", zeit.astimezone(datetime.timezone(datetime.timedelta(hours=2)))))
        self.assertEqual(len({kennung("termin_1", zeit), kennung("termin_2", zeit),
                              kennung("termin_1", zeit + datetime.timedelta(microseconds=1))}), 3)

    def test_bericht_nennt_den_namen_der_datei(self):
        for nummer, felder in enumerate(({"vorname": "Ina"}, {"vorname": "INA "}, {"vorname": "Eva"}), start=1):
            with self.subTest(**felder):
                self.setUp()
                self._hochladen()
                self._im_web("Alpha", 47, 36)
                self.datei.execute("UPDATE teilnehmer SET vorname = ?", (felder["vorname"],))
                self.datei.commit()
                zusatz = " (im Web: Alpha, Ina)" if nummer == 3 else ""
                self.assertEqual(self._holen().neu_eingetragen,
                                 [f"Nr. 1 Alpha, {felder['vorname'].strip()}{zusatz} – Trümmerfeld: 47/36"])

    def test_keine_teilnahme_mit_eintrag_wird_genannt(self):
        self._hochladen()
        self._im_web("Alpha", 47, 36)
        self.datei.execute("UPDATE teilnehmer SET keine_teilnahme = 1")
        self.datei.commit()
        bericht = self._holen()
        self.assertEqual((self._punkte(), bericht.keine_teilnahme), ((47, 36), ["Nr. 1 Alpha, Ina: Trümmerfeld 47/36"]))
        self.assertEqual((bericht.neu_eingetragen, bericht.zu_pruefen), ([], 1))

    def test_neu_vergebene_nummern_ohne_neues_im_web(self):
        """Schon am PC eingetragene, nur mit hochgeladene Punkte sind nichts, was verloren gehen könnte."""
        eintragen_ergebnis(self.datei, self.anna, self.T, 40, 20)
        self._hochladen()
        self.datei.execute("UPDATE teilnehmer SET startnummer = 11")
        self.datei.commit()
        bericht = self._holen()
        self.assertEqual((bericht.nicht_zugeordnet, len(bericht.nicht_zugeordnet_leer), bericht.passende), ([], 1, 1))
        self._im_web("Alpha", 47, 36)
        self.assertEqual(len(self._holen().nicht_zugeordnet), 1)

    def test_zufall_nie_verschwindet_ein_wert_ohne_meldung(self):
        """PC und Web ändern und löschen, holen, veröffentlichen, ersetzen, abbrechen, alte Kopien einspielen, in beliebiger
        Reihenfolge. Nach jedem Holen gilt je Wert: Was in der Datei ersetzt wurde, steht mit altem Wert im Bericht oder war eine
        bestätigte Frage. Was im Web anders steht als in der Datei, steht im Bericht. Zwei Termine in umgekehrter Reihenfolge
        ergeben dasselbe."""
        import random

        gruppen = ("punkte:Trümmerfeld", "dq", "abbruch", "notiz:Trümmerfeld", "skizze:Trümmerfeld", "skizze:Behältnisstrecke")
        gezaehlt = Counter()

        def aendern(conn, zufall, nachnamen):
            nachname = zufall.choice([*nachnamen, "Alpha", "Alpha"])
            tid = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == nachname)
            gruppe = zufall.choice([*gruppen, gruppen[0], gruppen[0]])
            if gruppe.startswith("punkte"):
                eintragen_ergebnis(conn, tid, self.T, *zufall.choice([(None, None), (zufall.randint(0, 60), zufall.randint(0, 40))]))
            elif gruppe in ("dq", "abbruch"):
                e = get_ergebnis(conn, tid)
                wert = {"dq": bool(e["disqualifiziert"]), "abbruch": bool(e["abbruch"])}
                wert[gruppe] = not wert[gruppe]
                setze_ergebnis_status(conn, tid, wert["dq"], wert["abbruch"], weitergeben=False,
                                      abbruch_grund=zufall.choice([None, "krankheit", "ungehorsam", "fehlverhalten"]) if wert["abbruch"] else None,
                                      dq_grund=zufall.choice([None, "fehlverhalten_hf"]) if wert["dq"] else None)
            elif gruppe.startswith("notiz"):
                setze_notiz(conn, tid, self.T, zufall.choice([None, f"Text {zufall.randint(1, 99)}"]))
            elif gruppe == "skizze:Trümmerfeld":
                setze_skizze(conn, tid, self.T, zufall.choice([None, *range(1, 10)]))
            else:
                setze_skizze(conn, tid, "Behältnisstrecke", *zufall.choice([(None, None), (2, None), (2, 1), (2, 3), (3, None)]))

        def werte(conn):
            return {t["nachname"]: db.werte_je_gruppe(get_ergebnis(conn, t["id"])) for t in list_teilnehmer(conn)}

        ab = int(os.environ.get("SHS_ZUFALL_AB", 0))
        for lauf in range(ab, ab + int(os.environ.get("SHS_ZUFALL_LAEUFE", 100))):
            zufall = random.Random(lauf)
            self.lauf = lauf
            self.setUp()
            self._starter(2, "Beta")
            self._starter(None, "Gamma")
            namen = ["Alpha", "Beta", "Gamma"]
            kopien, zaehler = [], 0
            self.gesehen = {}  # was von jedem Web-Termin schon in der Datei angekommen ist oder gemeldet wurde; gehört zur Datei
            for schritt in range(40):
                was = zufall.choice(["pc"] * 4 + ["web"] * 6 + ["holen"] * 4 + ["hochladen", "ersetzen", "weg", "kopie", "alte_kopie", "vergessen"])
                gezaehlt[was] += 1
                if was == "pc":
                    aendern(self.datei, zufall, namen)
                elif was == "web" and self.web:
                    aendern(self.web[zufall.choice(list(self.web))], zufall, namen)
                elif was == "kopie":
                    kopien.append((self._kopie(), dict(self.gesehen)))
                elif was == "alte_kopie" and kopien:
                    kopie, self.gesehen = zufall.choice(kopien)
                    self.datei, self.gesehen = self._kopie(kopie), dict(self.gesehen)
                elif was == "vergessen" and self.web:  # der frühere Abgleich fehlt, z. B. auf einem anderen Rechner
                    kennung = zufall.choice(list(self.web))
                    self._zuordnen()
                    db.basis_vergessen(self.datei, kennung)
                    self.gesehen.pop(kennung, None)
                    if zufall.random() < 0.5:  # derselbe Status, der Grund steht nur hier: sonst käme das zu selten vor
                        for conn, grund in ((self.datei, "krankheit"), (self.web[kennung], None)):
                            tid = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Alpha")
                            setze_ergebnis_status(conn, tid, False, True, weitergeben=False, abbruch_grund=grund)
                elif was in ("hochladen", "ersetzen") and len(self.web) < 3:
                    zaehler += 1
                    alt = list(self.web)
                    if was == "ersetzen" and not self._pruefend_holen(zufall, werte, gezaehlt).vollstaendig:
                        continue
                    self._hochladen(f"k{zaehler}", bestaetigt=zufall.random() < 0.6)
                    self.gesehen[f"k{zaehler}"] = werte(self.datei)
                    if was == "ersetzen":  # der Server löscht nur einen Stand, der gerade geholt wurde, jeden einzeln
                        for kennung in alt:
                            if zufall.random() < 0.7:
                                del self.web[kennung]
                elif was == "weg" and len(self.web) > 1:
                    if self._pruefend_holen(zufall, werte, gezaehlt).vollstaendig:
                        del self.web[zufall.choice(list(self.web))]
                elif was == "holen" and self.web:
                    self._pruefend_holen(zufall, werte, gezaehlt)
        for art in ("holen", "ersetzen", "alte_kopie", "beide_geaendert", "bleibt", "widersprueche", "im_web_geloescht", "ja",
                    "ja_widerspruch", "nur_hier", "teil_nur_hier", "nichts_neues"):  # jede Art kommt wirklich vor
            self.assertGreater(gezaehlt[art], 5, art)
        self.assertGreater(gezaehlt["entfernt"], 0)

    @staticmethod
    def _nur_teilweise(gruppe, hier, dort):
        """Steht hier ein Grund oder eine Kammer, die im Web zum selben Eintrag fehlt?"""
        return len(hier) > 1 and hier[0] == dort[0] and hier[1] is not None and dort[1] is None

    def _pruefend_holen(self, zufall, werte, gezaehlt):
        self._zuordnen()
        namen = {t["id"]: t["nachname"] for t in list_teilnehmer(self.datei)}
        for kennung, zeilen in db.basis_lesen(self.datei).items():
            # Eine alte Kopie kann einen Termin über ihre offene Vormerkung wiedererkennen.
            self.gesehen.setdefault(kennung, {namen[z.teilnehmer_id]: z.werte for z in zeilen.values()})
        vorher = werte(self.datei)
        basis = db.basis_lesen(self.datei)
        fragen = self._fragen()
        ja = [f for f in fragen if zufall.random() < 0.5]
        nein = [f for f in fragen if f not in ja]
        andersherum, original = self._kopie(), self.datei
        db.berichte_vergessen(self.datei)
        staende = [self._stand(k) for k in self.web]
        vorschau, ohne_antwort = db.holen_vorschau(self.datei, staende), self._kopie()
        bericht = db.importiere_web_staende(self.datei, staende, ja, nein, merken=True)
        # Die Vorschau rechnet wie das Holen: „Nichts Neues“ nur, wenn sich wirklich nichts ändert und nichts offen ist.
        db.importiere_web_staende(ohne_antwort, staende)
        geaendert = {n for n, w in werte(ohne_antwort).items() if w != vorher[n]}
        gefragt = {f.ziel_id for f in fragen}
        entfernt = {t for t, n in namen.items() if any(n in z and "steht inzwischen" in z for z in bericht.im_web_geloescht)}
        self.assertEqual(vorschau.neu, len(gefragt | entfernt | {t for t, n in namen.items() if n in geaendert}))
        self.assertEqual(vorschau.entfernt, len(entfernt))
        gezaehlt["entfernt"] += len(entfernt)
        self.assertGreaterEqual(vorschau.ersetzt + vorschau.fragen, bool(bericht.ersetzt))
        if vorschau.nichts_neues:
            gezaehlt["nichts_neues"] += 1
            self.assertEqual((vorher, bericht.vollstaendig, bericht.widersprueche, bericht.nicht_zugeordnet, bericht.fehler, fragen),
                             (werte(self.datei), True, [], [], [], []))
            self.assertEqual(bericht.neu_geloescht, 0)
        if vorher != werte(self.datei):  # was nach einem Programmende zu sehen wäre, je Teilnehmer mit einer Änderung
            gemerkt = db.offener_bericht(self.datei)
            self.assertEqual(gemerkt.aktualisiert, bericht.aktualisiert)
            for feld in ("ersetzt", "neu_eingetragen", "beide_geaendert"):
                self.assertEqual(getattr(gemerkt, feld), getattr(bericht, feld), feld)
            for name, stand in werte(self.datei).items():
                if stand != vorher[name]:
                    for feld in ("nur_hier", "widersprueche", "im_web_geloescht", "bleibt", "im_web_leer"):
                        eigene = [z for z in getattr(bericht, feld) if name in z]
                        self.assertEqual([z for z in getattr(gemerkt, feld) if name in z], eigene, feld)
        self.datei = andersherum
        zweiter = self._holen(ja, nein, list(self.web)[::-1])
        self.assertEqual((werte(self.datei), db.basis_lesen(self.datei)), (werte(original), db.basis_lesen(original)))
        self.assertEqual((zweiter.vollstaendig, sorted(zweiter.bleibt)), (bericht.vollstaendig, sorted(bericht.bleibt)))
        self.datei = original
        nur_dort = "\n".join(db.nur_im_web(self.datei, [self._stand(k) for k in self.web]))
        for kennung, web in self.web.items():
            for name, stand in werte(web).items():
                for gruppe, wert in stand.items():
                    hier = werte(self.datei)[name][gruppe]
                    if not db.ist_leer(wert) and wert != hier and any(w not in (None, h) for w, h in zip(wert, hier)):
                        self.assertRegex(nur_dort, rf"(?m)^.*{name}.*{db._gruppe_text(gruppe)}.*\({kennung}\)")
        for kennung in self.web:  # Neues gibt es genau dort, wo etwas anders ist als beim letzten Abgleich
            paare, zeilen = self._stand(kennung).paare, db.basis_lesen(self.datei).get(kennung, {})
            anders = {t["nachname"] for t, e in paare for gruppe, wert in db.werte_je_gruppe(e).items()
                      if wert != getattr(zeilen.get(db.web_id(e)), "werte", {}).get(gruppe, (None,) if len(wert) == 1 else (
                          (False, None) if gruppe in ("dq", "abbruch") else (None,) * len(wert)))}
            self.assertEqual(db.neues_im_web(zeilen, [e for _t, e in paare]), bool(anders), (kennung, anders))
            if bericht.vollstaendig and not nein:
                self.assertEqual(anders, set())
        self.assertGreaterEqual(bericht.aktualisiert, len(bericht.ersetzt) + len(bericht.neu_eingetragen))
        self.assertEqual(bericht.aktualisiert, sum(vorher[n] != w for n, w in werte(self.datei).items()))
        gezaehlt["ja"] += len(ja)
        gezaehlt["ja_widerspruch"] += (geklaert := sum(isinstance(f, db.Widerspruch) for f in ja))
        if geklaert:  # damit ist er wirklich zu Ende: ohne Änderung nie wieder genannt oder gefragt
            danach = self._kopie()
            wieder = db.importiere_web_staende(danach, [self._stand(k) for k in self.web])
            offen = {(f.ziel_id, f.gruppe) for f in db.offene_fragen(danach, [self._stand(k) for k in self.web])
                     if isinstance(f, db.Widerspruch)}
            self.assertFalse(offen & {(f.ziel_id, f.gruppe) for f in ja if isinstance(f, db.Widerspruch)})
            self.assertEqual(len(wieder.widersprueche), len(bericht.widersprueche))
        for art in ("beide_geaendert", "bleibt", "widersprueche", "im_web_geloescht"):
            gezaehlt[art] += len(getattr(bericht, art))
        zeilen = [z for _titel, abschnitt in bericht.abschnitte() for z in abschnitt]
        nachher = werte(self.datei)
        im_web = {k: werte(web) for k, web in self.web.items()}
        for name, stand in vorher.items():  # Ohne Abgleich verschwindet nichts, was nur hier steht, und der Bericht nennt es.
            zeilen_zum_start = [{namen[z.teilnehmer_id]: z for z in basis.get(k, {}).values()}.get(name) for k in im_web]
            for gruppe, alt in stand.items():
                dort = {w[name][gruppe] for w in im_web.values() if not db.ist_leer(w[name][gruppe])}
                if not im_web or db.ist_leer(alt) or len(dort) > 1 or any(z is not None and gruppe in z.werte for z in zeilen_zum_start):
                    continue
                if dort and (gruppe.startswith("punkte") or not self._nur_teilweise(gruppe, alt, *dort)):
                    continue
                liste = bericht.im_web_leer if gruppe.startswith("punkte") else bericht.nur_hier
                self.assertTrue(any(name in z and db._gruppe_text(gruppe) in z for z in liste), (self.lauf, name, gruppe, zeilen))
                for vorher_da, jetzt in zip(alt, nachher[name][gruppe]):
                    self.assertTrue(vorher_da in (None, False, jetzt) or (dort and vorher_da not in (None, False) and jetzt in next(iter(dort))),
                                    (self.lauf, name, gruppe, alt, dort, nachher[name]))
                gezaehlt["teil_nur_hier" if dort else "nur_hier"] += 1
        for name, stand in nachher.items():
            for gruppe, wert in stand.items():
                was = db._gruppe_text(gruppe)
                status = gruppe in ("dq", "abbruch")
                alt = vorher[name][gruppe]
                hier = [z for z in zeilen if name in z and (was in z or status)]
                if alt != wert and not db.ist_leer(alt):
                    text = db._punkte_text(*alt) if gruppe.startswith("punkte") else (
                        ("→" if any("→" in z for z in hier) else "im Web") if status else
                        db._wert_text(gruppe, alt))
                    self.assertTrue(any(text in z for z in hier), (self.lauf, name, gruppe, alt, wert, zeilen))
                    if db.ist_leer(wert) and gruppe.startswith("punkte"):
                        self.assertTrue(any(isinstance(f, db.Loeschung) and f.punkte == alt for f in ja), (name, alt))
                for kennung, web in im_web.items():
                    dort = web[name][gruppe]
                    bekannt = self.gesehen.get(kennung, {}).get(name, {}).get(gruppe)
                    # Der Wert hier stammt aus einem anderen Termin, vielleicht ergänzt um eine Angabe, die nur hier steht: Über einen
                    # schon bekannten, seither unveränderten Wert sagt der Bericht dann nichts (vor dem Löschen: nur_im_web).
                    im_anderen = any(w[name][gruppe] == wert or self._nur_teilweise(gruppe, wert, w[name][gruppe])
                                     for w in im_web.values())
                    if dort == bekannt and any("im Web gelöscht" in z for z in hier):
                        continue  # im anderen Termin gelöscht: nur danach wird gefragt, das hier war schon gemeldet
                    if dort != wert and (dort != bekannt or not im_anderen) and not (
                            db.ist_leer(dort) and (im_anderen or bekannt in (None, dort))):  # leer und nicht neu sagt nichts
                        texte = ("gelöscht", "leer", "nichts", "keine", "nein", "→") if db.ist_leer(dort) else (db._wert_text(gruppe, dort),)
                        self.assertTrue(any(text in z for z in hier for text in texte), (self.lauf, name, gruppe, dort, wert, zeilen))
        self.gesehen.update(im_web)
        return bericht


class TestErgebnisseAusListe(unittest.TestCase):
    """importiere_ergebnisse_aus_liste (Ergebnisse vom Web-Server, 18.11.2026): dieselbe Kernlogik wie
    importiere_ergebnisse_nach_startnummer, aber mit einer Teilnehmerliste (JSON) statt einer
    Quell-Datenbank. `quelle` spielt hier den Web-Server, `ziel` die Termin-Datei."""

    def setUp(self):
        self.quelle_pfad = TestTerminSync._neue_temp_datei()
        self.ziel_pfad = TestTerminSync._neue_temp_datei()
        self.quelle = init_db(self.quelle_pfad)
        self.ziel = init_db(self.ziel_pfad)

    def tearDown(self):
        self.quelle.close()
        self.ziel.close()
        for pfad in (self.quelle_pfad, self.ziel_pfad):
            if os.path.exists(pfad):
                os.remove(pfad)

    _neue_temp_datei = staticmethod(TestTerminSync._neue_temp_datei)

    def _web_liste(self):
        """Die Quelle als JSON-Liste, wie der Server sie liefert (Teilnehmerfelder plus „ergebnis“)."""
        import json

        liste = [dict(t, ergebnis=get_ergebnis(self.quelle, t["id"])) for t in list_teilnehmer(self.quelle)]
        return json.loads(json.dumps(liste))

    def _teilnehmer(self, verbindung, startnummer=1, nachname="Muster", **felder):
        daten = dict(nachname=nachname, vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
                     disziplin="Trümmerfeld", startnummer=startnummer)
        daten.update(felder)
        return add_teilnehmer(verbindung, NeuerTeilnehmer(**daten))

    def test_liefert_dasselbe_wie_der_datenbankweg(self):
        quelle_id = self._teilnehmer(self.quelle)
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        self._teilnehmer(self.quelle, startnummer=99, nachname="Weg")
        ziel_id = self._teilnehmer(self.ziel)
        zweites_ziel = init_db(self._neue_temp_datei())
        self.addCleanup(zweites_ziel.close)
        self._teilnehmer(zweites_ziel)

        aus_liste = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())
        aus_db = importiere_ergebnisse_nach_startnummer(self.quelle, zweites_ziel)

        self.assertEqual(aus_liste, aus_db)
        self.assertEqual(aus_liste.aktualisiert, 1)
        self.assertEqual(aus_liste.nicht_gefunden, ["99"])
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis["anzeige_truemmerfeld"]), (50, 30))

    def test_ergebnis_null_und_leere_disziplin_bleibt_im_ziel(self):
        self._teilnehmer(self.quelle)  # ohne Ergebnis im Web
        ziel_id = self._teilnehmer(self.ziel)
        eintragen_ergebnis(self.ziel, ziel_id, "Trümmerfeld", 44, 22)

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(len(bericht.im_web_leer), 1)
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 44)

    def test_abweichender_teilnehmer_wird_nicht_uebernommen(self):
        quelle_id = self._teilnehmer(self.quelle, nachname="Anders")
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        ziel_id = self._teilnehmer(self.ziel, nachname="Muster")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(len(bericht.abweichungen), 1)
        self.assertIsNone((get_ergebnis(self.ziel, ziel_id) or {}).get("suche_truemmerfeld"))

    def test_ungueltige_eintraege_werden_als_fehler_gemeldet(self):
        quelle_id = self._teilnehmer(self.quelle)
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        ziel_id = self._teilnehmer(self.ziel)
        liste = self._web_liste() + ["kein dict", {"nachname": "ohne Rest"}, dict(self._web_liste()[0], startnummer=True),
                                     dict(self._web_liste()[0], ergebnis="falsch")]

        bericht = importiere_ergebnisse_aus_liste(self.ziel, liste)

        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(len(bericht.fehler), 4)
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 50)

    def test_ergebniswert_ausserhalb_des_bereichs_ist_ein_einzelfehler(self):
        quelle_id = self._teilnehmer(self.quelle)
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        zweiter = self._teilnehmer(self.quelle, startnummer=2, nachname="Zwei")
        eintragen_ergebnis(self.quelle, zweiter, "Trümmerfeld", 50, 30)
        self._teilnehmer(self.ziel)
        ziel_zwei = self._teilnehmer(self.ziel, startnummer=2, nachname="Zwei")
        liste = self._web_liste()
        liste[0]["ergebnis"]["suche_truemmerfeld"] = "kein Wert"

        bericht = importiere_ergebnisse_aus_liste(self.ziel, liste)

        self.assertEqual(bericht.fehler, ["Muster, Anna"])
        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(get_ergebnis(self.ziel, ziel_zwei)["suche_truemmerfeld"], 50)

    def _paar(self, **quelle_status):
        """Teilnehmer in Quelle und Ziel (Startnummer 1); Status nur in der Quelle (= Web) gesetzt."""
        quelle_id = self._teilnehmer(self.quelle)
        ziel_id = self._teilnehmer(self.ziel)
        if quelle_status:
            setze_ergebnis_status(self.quelle, quelle_id, quelle_status.get("dq", False),
                                  quelle_status.get("abbruch", False), abbruch_grund=quelle_status.get("grund"))
        return quelle_id, ziel_id

    def _status(self, ziel_id):
        e = get_ergebnis(self.ziel, ziel_id)
        return bool(e["disqualifiziert"]), bool(e["abbruch"]), e["abbruch_grund"]

    def test_disqualifikation_wird_gesetzt_und_gemeldet(self):
        _, ziel_id = self._paar(dq=True)

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(self._status(ziel_id), (True, False, None))
        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(bericht.status_geaendert, ["Nr. 1 Muster, Anna: ohne Status → disqualifiziert"])

    def test_status_aus_dem_web_wird_in_der_datei_zurueckgenommen(self):
        quelle_id, ziel_id = self._paar(dq=True, abbruch=True, grund="krankheit")
        importiere_ergebnisse_aus_liste(self.ziel, self._web_liste(), kennung="k")
        self.assertEqual(self._status(ziel_id), (True, True, "krankheit"))
        setze_ergebnis_status(self.quelle, quelle_id, False, False)
        ohne_kennung = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())  # ohne Abgleich bleibt es
        self.assertEqual((self._status(ziel_id), len(ohne_kennung.nur_hier)), ((True, True, "krankheit"), 2))

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste(), kennung="k")

        self.assertEqual(self._status(ziel_id), (False, False, None))
        self.assertEqual(len(bericht.status_geaendert), 1)
        self.assertIn("ohne Status", bericht.status_geaendert[0])

    def test_abbruch_mit_grund_wird_uebernommen_und_grundwechsel_gemeldet(self):
        _, ziel_id = self._paar(abbruch=True, grund="ungehorsam")
        setze_ergebnis_status(self.ziel, ziel_id, False, True, abbruch_grund="krankheit")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(self._status(ziel_id), (False, True, "ungehorsam"))
        self.assertEqual(len(bericht.status_geaendert), 1)

    def test_unveraenderter_status_wird_nicht_gemeldet(self):
        _, ziel_id = self._paar(dq=True)
        setze_ergebnis_status(self.ziel, ziel_id, True, False)

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(bericht.status_geaendert, [])
        self.assertEqual(bericht.aktualisiert, 0)
        self.assertEqual(self._status(ziel_id), (True, False, None))

    def test_status_und_punkte_gemeinsam(self):
        quelle_id, ziel_id = self._paar(abbruch=True, grund="krankheit")
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 40, 20)

        importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(self._status(ziel_id), (False, True, "krankheit"))
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 40)

    def test_ungueltiger_status_ist_ein_fehler_und_aendert_nichts(self):
        _, ziel_id = self._paar()
        basis = self._web_liste()[0]
        for ergebnis_aenderung in ({"abbruch": 1, "abbruch_grund": "gibt_es_nicht"},
                                   {"abbruch": 0, "abbruch_grund": "krankheit"},
                                   {"disqualifiziert": 2}, {"disqualifiziert": "ja"}, {"abbruch": 1.5},
                                   {"abbruch": 1, "abbruch_grund": 5}):
            with self.subTest(aenderung=ergebnis_aenderung):
                eintrag = dict(basis, ergebnis=dict(basis["ergebnis"], suche_truemmerfeld=50, anzeige_truemmerfeld=30,
                                                    **ergebnis_aenderung))
                bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
                self.assertEqual(bericht.fehler, ["Muster, Anna"])
                self.assertEqual(bericht.status_geaendert, [])
                self.assertEqual(self._status(ziel_id), (False, False, None))
                self.assertIsNone(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"])

    def test_abbruch_ohne_grund_ist_ein_altfall(self):
        _, ziel_id = self._paar(abbruch=True)

        importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(self._status(ziel_id), (False, True, None))

    def test_fehlende_statusschluessel_lassen_den_status_der_datei(self):
        _, ziel_id = self._paar()
        setze_ergebnis_status(self.ziel, ziel_id, True, False)
        eintrag = dict(self._web_liste()[0])
        eintrag["ergebnis"] = {"suche_truemmerfeld": 50, "anzeige_truemmerfeld": 30}

        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])

        self.assertEqual(bericht.status_geaendert, [])
        self.assertEqual(self._status(ziel_id), (True, False, None))
        self.assertEqual(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"], 50)

    def test_status_bei_abweichendem_teilnehmer_wird_nicht_uebernommen(self):
        quelle_id = self._teilnehmer(self.quelle, nachname="Anders")
        setze_ergebnis_status(self.quelle, quelle_id, True, False)
        ziel_id = self._teilnehmer(self.ziel, nachname="Muster")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(len(bericht.abweichungen), 1)
        self.assertEqual(bericht.status_geaendert, [])
        self.assertEqual(self._status(ziel_id), (False, False, None))

    def test_datenbankweg_uebernimmt_den_status_ebenfalls(self):
        _, ziel_id = self._paar(dq=True)

        bericht = importiere_ergebnisse_nach_startnummer(self.quelle, self.ziel)

        self.assertEqual(self._status(ziel_id), (True, False, None))
        self.assertEqual(len(bericht.status_geaendert), 1)

    def test_keine_liste_ist_ein_fehler(self):
        for falsch in (None, "text", {"teilnehmer": []}, 5):
            with self.subTest(falsch=falsch), self.assertRaises(ValueError):
                importiere_ergebnisse_aus_liste(self.ziel, falsch)

    def test_leere_liste(self):
        bericht = importiere_ergebnisse_aus_liste(self.ziel, [])
        self.assertEqual((bericht.aktualisiert, bericht.fehler, bericht.nicht_gefunden), (0, [], []))


    # --- Notizen zum Bewertungsbogen (18.11.2026) beim Veröffentlichen und beim Zurückholen ---

    def _notiz(self, ziel_id, disziplin="Trümmerfeld"):
        return get_ergebnis(self.ziel, ziel_id)[NOTIZ_SPALTEN[disziplin]]

    def test_zurueckholen_uebernimmt_notizen_und_zaehlt_sie_in_aktualisiert(self):
        quelle_id, ziel_id = self._paar()
        setze_notiz(self.quelle, quelle_id, "Trümmerfeld", "Im Web notiert")
        setze_notiz(self.quelle, quelle_id, "Flächensuche", "Zweite")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

        self.assertEqual(self._notiz(ziel_id), "Im Web notiert")
        self.assertEqual(self._notiz(ziel_id, "Flächensuche"), "Zweite")
        self.assertIsNone(self._notiz(ziel_id, "Behältnisstrecke"))
        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual((bericht.fehler, bericht.status_geaendert), ([], []))
        # Datenbankweg liefert dasselbe
        zweites = init_db(self._neue_temp_datei())
        self.addCleanup(zweites.close)
        zid = self._teilnehmer(zweites)
        self.assertEqual(importiere_ergebnisse_nach_startnummer(self.quelle, zweites), bericht)
        self.assertEqual(get_ergebnis(zweites, zid)["notiz_truemmerfeld"], "Im Web notiert")

    def test_web_stand_fuehrt_auch_beim_loeschen_und_unveraenderte_zaehlen_nicht(self):
        _quelle_id, ziel_id = self._paar()
        setze_notiz(self.ziel, ziel_id, "Trümmerfeld", "alte Notiz der Datei")
        setze_notiz(self.ziel, ziel_id, "Flächensuche", "bleibt gleich")
        eintrag = dict(self._web_liste()[0])
        eintrag["ergebnis"] = dict(eintrag["ergebnis"], notiz_truemmerfeld="alte Notiz der Datei", notiz_flaechensuche="  bleibt gleich ")
        self.assertEqual(importiere_ergebnisse_aus_liste(self.ziel, [eintrag], kennung="k").aktualisiert, 0)
        for leer in (None, "", "  "):  # ohne Abgleich bleibt sie
            eintrag["ergebnis"]["notiz_truemmerfeld"] = leer
            self.assertEqual(len(importiere_ergebnisse_aus_liste(self.ziel, [eintrag]).nur_hier), 1)
            self.assertEqual(self._notiz(ziel_id), "alte Notiz der Datei")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag], kennung="k")

        self.assertIsNone(self._notiz(ziel_id))  # im Web leer = gelöscht
        self.assertEqual(self._notiz(ziel_id, "Flächensuche"), "bleibt gleich")
        self.assertEqual(bericht.aktualisiert, 1)
        again = importiere_ergebnisse_aus_liste(self.ziel, [eintrag], kennung="k")
        self.assertEqual(again.aktualisiert, 0)

    def test_aeltere_web_version_loescht_nichts(self):
        """Sie kennt die Gründe der neuen PO und die Notizen nicht und hat für die Positionen nur die erste Spalte."""
        _quelle_id, ziel_id = self._paar()
        setze_notiz(self.ziel, ziel_id, "Trümmerfeld", "Davon weiß sie nichts")
        for dq, abbruch in ((True, False), (False, True), (True, True)):
            setze_ergebnis_status(self.ziel, ziel_id, dq, abbruch, dq_grund="fehlverhalten_hf" if dq else None,
                                  abbruch_grund="ungehorsam" if abbruch else None)
            vorher = get_ergebnis(self.ziel, ziel_id)
            eintrag = dict(self._web_liste()[0], ergebnis={"disqualifiziert": 0, "abbruch": 0, "abbruch_grund": None})
            bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
            self.assertEqual((get_ergebnis(self.ziel, ziel_id), len(bericht.nur_hier)), (vorher, dq + abbruch))

    def test_fehlende_notizschluessel_lassen_die_notiz_der_datei(self):
        _quelle_id, ziel_id = self._paar()
        setze_notiz(self.ziel, ziel_id, "Trümmerfeld", "Datei-Notiz")
        eintrag = dict(self._web_liste()[0])
        eintrag["ergebnis"] = {"suche_truemmerfeld": 50, "anzeige_truemmerfeld": 30,
                               "disqualifiziert": 0, "abbruch": 0, "abbruch_grund": None}  # älterer Server
        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        self.assertEqual(self._notiz(ziel_id), "Datei-Notiz")
        self.assertEqual(bericht.aktualisiert, 1)  # wegen der Punkte
        eintrag["ergebnis"] = {}
        importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        self.assertEqual(self._notiz(ziel_id), "Datei-Notiz")

    def test_ungueltige_notizen_sind_ein_fehler_und_aendern_fuer_den_teilnehmer_nichts(self):
        _quelle_id, ziel_id = self._paar()
        setze_notiz(self.ziel, ziel_id, "Flächensuche", "unberuehrt")
        basis = self._web_liste()[0]
        for falsch in ({"notiz_truemmerfeld": "x" * (NOTIZ_MAX + 1)}, {"notiz_truemmerfeld": 5},
                       {"notiz_behaeltnis": ["liste"]}, {"notiz_flaechensuche": {"a": 1}}):
            with self.subTest(falsch=repr(falsch)[:30]):
                ergebnis = dict(basis["ergebnis"], suche_truemmerfeld=50, anzeige_truemmerfeld=30,
                                notiz_flaechensuche="neu")
                ergebnis.update(falsch)
                eintrag = dict(basis, ergebnis=ergebnis)
                bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
                self.assertEqual(bericht.fehler, ["Muster, Anna"])
                self.assertEqual(bericht.aktualisiert, 0)
                self.assertIsNone(get_ergebnis(self.ziel, ziel_id)["suche_truemmerfeld"])
                self.assertEqual(self._notiz(ziel_id, "Flächensuche"), "unberuehrt")

    def test_notiz_bei_abweichendem_teilnehmer_wird_nicht_uebernommen(self):
        quelle_id = self._teilnehmer(self.quelle, nachname="Anders")
        setze_notiz(self.quelle, quelle_id, "Trümmerfeld", "falscher Hund")
        ziel_id = self._teilnehmer(self.ziel, nachname="Muster")
        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())
        self.assertEqual(len(bericht.abweichungen), 1)
        self.assertIsNone(self._notiz(ziel_id))

    def test_veroeffentlichen_kopiert_notizen_mit(self):
        quelle_id = self._teilnehmer(self.quelle)
        eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 50, 30)
        setze_notiz(self.quelle, quelle_id, "Trümmerfeld", "Hund unruhig")
        setze_notiz(self.quelle, quelle_id, "Behältnisstrecke", "Ä" * NOTIZ_MAX)
        ohne = self._teilnehmer(self.quelle, startnummer=2, nachname="Ohne")  # keine Notiz, kein Ergebnis

        zuordnung = kopiere_termin_daten(self.quelle, self.ziel)

        neu = get_ergebnis(self.ziel, zuordnung[quelle_id])
        self.assertEqual(neu["notiz_truemmerfeld"], "Hund unruhig")
        self.assertEqual(len(neu["notiz_behaeltnis"]), NOTIZ_MAX)
        self.assertIsNone(neu["notiz_flaechensuche"])
        self.assertEqual(neu["suche_truemmerfeld"], 50)
        self.assertTrue(all(v is None for k, v in get_ergebnis(self.ziel, zuordnung[ohne]).items() if k.startswith("notiz_")))

    def test_rundreise_veroeffentlichen_aendern_zurueckholen(self):
        quelle_id = self._teilnehmer(self.quelle)
        setze_notiz(self.quelle, quelle_id, "Trümmerfeld", "vorher")
        web = init_db(self._neue_temp_datei())  # spielt den Web-Server
        self.addCleanup(web.close)
        zuordnung = kopiere_termin_daten(self.quelle, web)
        setze_notiz(web, zuordnung[quelle_id], "Trümmerfeld", "im Web geändert")
        setze_notiz(web, zuordnung[quelle_id], "Flächensuche", "neu im Web")

        bericht = importiere_ergebnisse_nach_startnummer(web, self.quelle)

        self.assertEqual(bericht.aktualisiert, 1)
        ergebnis = get_ergebnis(self.quelle, quelle_id)
        self.assertEqual((ergebnis["notiz_truemmerfeld"], ergebnis["notiz_flaechensuche"]),
                         ("im Web geändert", "neu im Web"))

    def test_notiz_spalten_werden_beim_oeffnen_auf_typ_und_laenge_geprueft(self):
        from db import termin_werte_verletzt

        tid = self._teilnehmer(self.ziel)
        self.assertFalse(termin_werte_verletzt(self.ziel))
        setze_notiz(self.ziel, tid, "Trümmerfeld", "x" * NOTIZ_MAX)
        self.assertFalse(termin_werte_verletzt(self.ziel))
        for roh in ("x" * (NOTIZ_MAX + 1), b"blob"):  # (eine Zahl wandelt SQLite wegen der TEXT-Spalte in Text)
            with self.subTest(roh=repr(roh)[:15]):
                self.ziel.execute("UPDATE ergebnisse SET notiz_behaeltnis = ? WHERE teilnehmer_id = ?", (roh, tid))
                self.assertTrue(termin_werte_verletzt(self.ziel))
        self.ziel.execute("UPDATE ergebnisse SET notiz_behaeltnis = NULL WHERE teilnehmer_id = ?", (tid,))
        self.assertFalse(termin_werte_verletzt(self.ziel))

    # --- Skizze (B21, 05.12.2026) beim Veröffentlichen, Zurückholen und Wiederherstellen ---------

    def test_skizze_wird_veroeffentlicht_und_zurueckgeholt(self):
        from db import setze_skizze

        quelle_id = self._teilnehmer(self.quelle)
        setze_skizze(self.quelle, quelle_id, "Trümmerfeld", 2)
        web = init_db(self._neue_temp_datei())
        self.addCleanup(web.close)
        zuordnung = kopiere_termin_daten(self.quelle, web)
        self.assertEqual(get_ergebnis(web, zuordnung[quelle_id])["position_truemmerfeld"], 2)
        setze_skizze(web, zuordnung[quelle_id], "Trümmerfeld", 8)

        bericht = importiere_ergebnisse_nach_startnummer(web, self.quelle)

        self.assertEqual(bericht.skizzen_uebernommen, 1)
        self.assertEqual(bericht.aktualisiert, 1)
        self.assertEqual(get_ergebnis(self.quelle, quelle_id)["position_truemmerfeld"], 8)
        self.assertEqual(importiere_ergebnisse_nach_startnummer(web, self.quelle).skizzen_uebernommen, 0)

    def test_fehlende_skizzenschluessel_lassen_den_wert_der_datei_und_ungueltige_sind_fehler(self):
        from db import setze_skizze

        _quelle_id, ziel_id = self._paar()
        stufe = get_teilnehmer(self.ziel, ziel_id)["stufe"]
        setze_skizze(self.ziel, ziel_id, "Trümmerfeld", 4)
        setze_skizze(self.ziel, ziel_id, "Behältnisstrecke", 2, 1)
        eintrag = dict(self._web_liste()[0])
        eintrag["ergebnis"] = {"suche_truemmerfeld": 50, "anzeige_truemmerfeld": 30}  # älterer Server
        importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual((ergebnis["position_truemmerfeld"], ergebnis["position_behaeltnis"],
                          ergebnis["kammer_behaeltnis"]), (4, 2, 1))
        # Nur die Kammer geschickt: Behältnis bleibt aus der Datei
        eintrag["ergebnis"] = {"kammer_behaeltnis": 3}
        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        self.assertEqual(bericht.skizzen_uebernommen, 1)
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]), (2, 3))
        self.assertEqual(stufe, 1)
        # in keiner LK gültig (11 Behältnisse, Kammer 0); zur LK unpassende Werte siehe ..._nur_verworfen
        for falsch in ({"position_truemmerfeld": 10}, {"position_truemmerfeld": "5"},
                       {"position_behaeltnis": 11}, {"kammer_behaeltnis": 0},
                       {"position_flaechensuche": True}):
            with self.subTest(falsch=falsch):
                eintrag["ergebnis"] = dict(falsch, notiz_truemmerfeld="soll nicht ankommen")
                bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
                self.assertEqual(len(bericht.fehler), 1)
                self.assertIsNone(get_ergebnis(self.ziel, ziel_id)["notiz_truemmerfeld"])
                self.assertEqual(get_ergebnis(self.ziel, ziel_id)["position_truemmerfeld"], 4)

    def test_skizze_eines_umgestuften_teilnehmers_wird_nur_verworfen(self):
        # Marco 05.12.2026: Behältnis 9 passt nach Herabstufung auf LK 1 nicht mehr - nur die Skizze
        # fällt weg, Punkte und Notiz kommen an; der Bericht nennt den Fall.
        from db import setze_skizze

        _quelle_id, ziel_id = self._paar()
        self.ziel.execute("UPDATE teilnehmer SET stufe = 1 WHERE id = ?", (ziel_id,))
        self.ziel.commit()
        setze_skizze(self.ziel, ziel_id, "Behältnisstrecke", 2, 1)
        eintrag = dict(self._web_liste()[0], stufe=1)
        eintrag["ergebnis"] = {"suche_truemmerfeld": 50, "anzeige_truemmerfeld": 30,
                               "notiz_truemmerfeld": "kommt an", "position_behaeltnis": 9, "kammer_behaeltnis": 4,
                               "position_truemmerfeld": 6}
        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        self.assertEqual(bericht.fehler, [])
        self.assertEqual(len(bericht.skizzen_verworfen), 1)
        self.assertIn("Behältnisstrecke", bericht.skizzen_verworfen[0])
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual((ergebnis["suche_truemmerfeld"], ergebnis["notiz_truemmerfeld"], ergebnis["position_truemmerfeld"]),
                         (50, "kommt an", 6))
        self.assertEqual((ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]), (2, 1))  # Datei bleibt
        eintrag["ergebnis"] = {"position_behaeltnis": 11}  # in keiner LK gültig: weiter ein Fehler
        self.assertEqual(len(importiere_ergebnisse_aus_liste(self.ziel, [eintrag]).fehler), 1)

    def test_skizzen_spalten_werden_beim_oeffnen_geprueft(self):
        from db import termin_werte_verletzt

        tid = self._teilnehmer(self.ziel)
        for spalte, wert in (("position_truemmerfeld", 10), ("position_behaeltnis", 11),
                             ("kammer_behaeltnis", 6), ("position_flaechensuche", 2.5),
                             ("position_flaechensuche", b"x")):
            with self.subTest(spalte=spalte, wert=wert):
                # an der CHECK-Bedingung vorbei, wie eine von Hand veränderte Datei
                self.ziel.execute("PRAGMA ignore_check_constraints = ON")
                self.ziel.execute(f"UPDATE ergebnisse SET {spalte} = ? WHERE teilnehmer_id = ?", (wert, tid))
                self.assertTrue(termin_werte_verletzt(self.ziel))
                self.ziel.execute(f"UPDATE ergebnisse SET {spalte} = NULL WHERE teilnehmer_id = ?", (tid,))
                self.ziel.execute("PRAGMA ignore_check_constraints = OFF")
        self.assertFalse(termin_werte_verletzt(self.ziel))

    def test_notiz_und_skizze_lassen_sich_aus_der_kopie_wiederherstellen(self):
        # B20/B21: ERGEBNIS_WERTE kennt Notiz und Skizze je Disziplin.
        from db import ERGEBNIS_WERTE, ergebnis_unterschiede, ergebnis_wert_text, ergebnis_werte_wiederherstellen, setze_skizze

        quelle_id = self._teilnehmer(self.quelle)  # spielt die automatische Kopie
        ziel_id = self._teilnehmer(self.ziel)
        self.assertEqual(quelle_id, ziel_id)
        setze_notiz(self.quelle, quelle_id, "Flächensuche", "aus der Kopie")
        setze_skizze(self.quelle, quelle_id, "Behältnisstrecke", 3, 2)
        self.assertIn("notiz:Flächensuche", ERGEBNIS_WERTE)
        unterschiede = {w["schluessel"]: w for w in ergebnis_unterschiede(self.quelle, self.ziel)[0]["werte"]}
        self.assertEqual(set(unterschiede), {"notiz:Flächensuche", "skizze:Behältnisstrecke"})
        self.assertEqual(ergebnis_wert_text("skizze:Behältnisstrecke", unterschiede["skizze:Behältnisstrecke"]["kopie"]),
                         "Behältnis 3, Kammer 2")
        self.assertEqual(ergebnis_wert_text("notiz:Flächensuche", (None,)), "keine Notiz")
        zahl = ergebnis_werte_wiederherstellen(self.ziel, self.quelle,
                                               [(ziel_id, "notiz:Flächensuche"), (ziel_id, "skizze:Behältnisstrecke")])
        self.assertEqual(zahl, 2)
        ergebnis = get_ergebnis(self.ziel, ziel_id)
        self.assertEqual((ergebnis["notiz_flaechensuche"], ergebnis["position_behaeltnis"], ergebnis["kammer_behaeltnis"]),
                         ("aus der Kopie", 3, 2))

    def test_kopie_erkennt_denselben_teilnehmer_nach_kennzeichnung(self):
        """D-5 mit Kennzeichnung (Marco 16.12.2026): Ist sie in Kopie und Termin erfasst (ab 8 Ziffern), entscheidet
        sie; sonst Name samt Hund wie bisher (auch ohne Rufname)."""
        from db import ergebnis_unterschiede, ergebnis_werte_wiederherstellen

        faelle = (
            ("gleicher Chip, anderer Name", ("Muster", "Rex", "999 000 000 0001"), ("Mustermann", "Rexi", "9990000000001"), True),
            ("verschiedener Chip, gleicher Name", ("Muster", "Rex", "9990000000001"), ("Muster", "Rex", "9990000000002"), False),
            ("Chip nur in der Kopie, gleicher Name", ("Muster", "Rex", "9990000000001"), ("muster", "REX", None), True),
            ("Chip nur im Termin, anderer Name", ("Muster", "Rex", None), ("Anders", "Rex", "9990000000001"), False),
            ("Platzhalter, anderer Name", ("Muster", "Rex", "folgt"), ("Anders", "Ulk", "folgt"), False),
            ("ohne Rufname und Chip", ("Muster", "", None), ("Muster", "", None), True),
        )
        for nr, (name, (nachname_k, hund_k, chip_k), (nachname_z, hund_z, chip_z), erwartet) in enumerate(faelle, 1):
            with self.subTest(name):
                quelle_id = self._teilnehmer(self.quelle, startnummer=nr, nachname=nachname_k, vorname=f"V{nr}", rufname_hund=hund_k,
                                             chip_nr=chip_k)
                ziel_id = self._teilnehmer(self.ziel, startnummer=nr, nachname=nachname_z, vorname=f"V{nr}", rufname_hund=hund_z,
                                           chip_nr=chip_z)
                self.assertEqual(quelle_id, ziel_id)
                eintragen_ergebnis(self.quelle, quelle_id, "Trümmerfeld", 40, 20)
                angeboten = {u["teilnehmer_id"] for u in ergebnis_unterschiede(self.quelle, self.ziel)}
                self.assertEqual(ziel_id in angeboten, erwartet)
                self.assertEqual(ergebnis_werte_wiederherstellen(self.ziel, self.quelle, [(ziel_id, "Trümmerfeld")]),
                                 1 if erwartet else 0)

    def test_kopie_ohne_spalte_chip_nr_erkennt_teilnehmer_ueber_namen(self):
        """Regression (Marco 16.12.2026): Die Kopie einer älteren Version hat keine Spalte chip_nr. Vergleich und
        Wiederherstellen laufen ohne Fehler und erkennen den Teilnehmer über Name samt Hund."""
        from db import ergebnis_unterschiede, ergebnis_werte_wiederherstellen

        gleich_k = self._teilnehmer(self.quelle, startnummer=1)
        fremd_k = self._teilnehmer(self.quelle, startnummer=2, nachname="Anders", rufname_hund="Ulk")
        gleich_z = self._teilnehmer(self.ziel, startnummer=1, nachname="muster", rufname_hund="REX",
                                    chip_nr="9990000000001")
        fremd_z = self._teilnehmer(self.ziel, startnummer=2, nachname="Neu", rufname_hund="Bea",
                                   chip_nr="9990000000002")
        self.assertEqual((gleich_k, fremd_k), (gleich_z, fremd_z))
        for tid in (gleich_k, fremd_k):
            eintragen_ergebnis(self.quelle, tid, "Trümmerfeld", 40, 20)
        self.quelle.execute("ALTER TABLE teilnehmer DROP COLUMN chip_nr")
        self.quelle.commit()
        self.assertNotIn("chip_nr", [r[1] for r in self.quelle.execute("PRAGMA table_info(teilnehmer)").fetchall()])
        self.assertEqual([u["teilnehmer_id"] for u in ergebnis_unterschiede(self.quelle, self.ziel)], [gleich_z])
        self.assertEqual(ergebnis_werte_wiederherstellen(
            self.ziel, self.quelle, [(gleich_z, "Trümmerfeld"), (fremd_z, "Trümmerfeld")]), 1)
        self.assertEqual(get_ergebnis(self.ziel, gleich_z)["suche_truemmerfeld"], 40)
        self.assertIsNone(get_ergebnis(self.ziel, fremd_z)["suche_truemmerfeld"])


class TestExportiereTerminNachPostgresFehlerpfad(unittest.TestCase):
    """Prüft den Fehlerpfad von exportiere_termin_nach_postgres() rein über Mocks für
    erstelle_termin_postgres/kopiere_termin_daten/loesche_termin_postgres/
    _setze_termin_suchpfad (keine echte PostgreSQL-Verbindung nötig - läuft daher auch
    ohne SHS_TEST_POSTGRES_DSN/psycopg2 lokal). Fund "Postgres-Export nicht atomar"
    (Codeprüfung 21.09.): bricht kopiere_termin_daten() ab (seit L6, Lasttest 12/2026, rollt es
    seine eine Transaktion selbst zurück; das neue Schema ist aber schon committet), muss der
    gerade erst angelegte Termin per loesche_termin_postgres() wieder vollständig entfernt werden,
    statt als scheinbar vollständiger Termin in der Web-Terminauswahl stehen zu bleiben -
    und die ursprüngliche Exception muss unverändert weiter nach oben gereicht werden."""

    def test_bereinigt_angefangenen_termin_bei_fehler_und_reicht_exception_weiter(self):
        neuer_termin = TerminInfoPostgres(
            id=42, schema_name="termin_42", verein=None, ort=None, datum=None,
            anzahl_teilnehmer=0, erstellt_am="2026-09-21T00:00:00Z",
        )
        # Nur rollback() wird direkt aufgerufen, alles andere geht an die Mocks.
        postgres_conn = MagicMock()
        sqlite_conn = object()

        with patch_db("erstelle_termin_postgres", return_value=neuer_termin) as mock_erstelle, \
             patch_db("_setze_termin_suchpfad") as mock_suchpfad, \
             patch_db("kopiere_termin_daten", side_effect=RuntimeError("Verbindungsabbruch")) as mock_kopiere, \
             patch_db("loesche_termin_postgres") as mock_loesche, \
             patch_db("liste_termine_postgres") as mock_liste:
            with self.assertRaises(RuntimeError):
                exportiere_termin_nach_postgres(sqlite_conn, postgres_conn)

        mock_erstelle.assert_called_once_with(postgres_conn, None)
        mock_kopiere.assert_called_once_with(sqlite_conn, postgres_conn)
        # Der angefangene Termin wurde vollständig entfernt statt für die Web-Oberfläche
        # sichtbar zu bleiben.
        mock_loesche.assert_called_once_with(postgres_conn, "termin_42")
        # search_path: einmal auf das neue Schema (vor dem Kopieren), einmal zurück auf
        # "public" (vor der Bereinigung) - der Erfolgspfad danach (liste_termine_postgres,
        # also auch das dortige erneute Umschalten) wird NICHT mehr erreicht.
        mock_suchpfad.assert_any_call(postgres_conn, "termin_42")
        mock_suchpfad.assert_any_call(postgres_conn, "public")
        mock_liste.assert_not_called()

    def test_rollback_kommt_vor_der_bereinigung(self):
        # Codeprüfung 22.09. (M1): nach einem echten PostgreSQL-Fehler ist die Transaktion
        # abgebrochen - ohne vorheriges rollback() scheitert bereits das SET search_path
        # (InFailedSqlTransaction) und die Bereinigung läuft nie.
        neuer_termin = TerminInfoPostgres(
            id=42, schema_name="termin_42", verein=None, ort=None, datum=None,
            anzahl_teilnehmer=0, erstellt_am="2026-09-22T00:00:00Z",
        )
        reihenfolge = MagicMock()
        postgres_conn = reihenfolge.conn

        with patch_db("erstelle_termin_postgres", return_value=neuer_termin), \
             patch_db("_setze_termin_suchpfad", reihenfolge.suchpfad), \
             patch_db("kopiere_termin_daten", side_effect=RuntimeError("PG-Fehler")), \
             patch_db("loesche_termin_postgres", reihenfolge.loesche):
            with self.assertRaises(RuntimeError):
                exportiere_termin_nach_postgres(object(), postgres_conn)

        namen = [aufruf[0] for aufruf in reihenfolge.mock_calls]
        self.assertIn("conn.rollback", namen)
        self.assertLess(namen.index("conn.rollback"), namen.index("loesche"))
        # Das Umschalten auf "public" vor der Bereinigung kommt ebenfalls erst nach dem
        # rollback() (das erste suchpfad-Umschalten auf das neue Schema liegt davor).
        self.assertEqual(namen[namen.index("conn.rollback") + 1], "suchpfad")

    def test_fehler_bei_bereinigung_verdeckt_nicht_die_urspruengliche_exception(self):
        neuer_termin = TerminInfoPostgres(
            id=42, schema_name="termin_42", verein=None, ort=None, datum=None,
            anzahl_teilnehmer=0, erstellt_am="2026-09-22T00:00:00Z",
        )
        with patch_db("erstelle_termin_postgres", return_value=neuer_termin), \
             patch_db("_setze_termin_suchpfad"), \
             patch_db("kopiere_termin_daten", side_effect=RuntimeError("Ursprungsfehler")), \
             patch_db("loesche_termin_postgres", side_effect=ValueError("Bereinigung kaputt")):
            with self.assertRaises(RuntimeError) as kontext:
                exportiere_termin_nach_postgres(object(), MagicMock())
        self.assertEqual(str(kontext.exception), "Ursprungsfehler")


class TestTerminImportStammdaten(unittest.TestCase):
    """Testet importiere_teilnehmer_stammdaten() - 'Teilnehmer aus anderem Termin
    importieren' (Nutzerwunsch 20.09., siehe TerminImportDialog in app.py). Anders als
    kopiere_termin_daten() (siehe TestTerminSync oben, komplette 1:1-Übertragung für die
    Web-Sync) übernimmt diese Funktion gezielt nur eine Auswahl an Teilnehmern und nur
    deren Stammdaten - Startnummer/Gegenstände/Bezahlt-Status/Ergebnis bleiben immer
    zurückgesetzt, unabhängig davon, was die Quelle hatte."""

    def setUp(self):
        self.quelle_pfad = TestTerminSync._neue_temp_datei()
        self.ziel_pfad = TestTerminSync._neue_temp_datei()
        self.quelle = init_db(self.quelle_pfad)
        self.ziel = init_db(self.ziel_pfad)

    def tearDown(self):
        self.quelle.close()
        self.ziel.close()
        for pfad in (self.quelle_pfad, self.ziel_pfad):
            if os.path.exists(pfad):
                os.remove(pfad)

    def test_blob_werte_der_quelle_halten_den_eigenen_termin_oeffenbar(self):
        """Abschluss-QS 15.10.2026 (K-2): ein BLOB in einem Namensfeld der Quelle wird als Text
        übernommen - der eigene Termin bleibt danach öffenbar."""
        a = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1))
        self.quelle.execute("UPDATE teilnehmer SET vorname = X'C3A46263' WHERE id = ?", (a,))
        self.quelle.commit()
        self.assertEqual(importiere_teilnehmer_stammdaten(self.quelle, self.ziel, [a]), 1)
        self.assertEqual(list_teilnehmer(self.ziel)[0]["vorname"], "äbc")
        self.ziel.close()
        with closing(termin_oeffnen(self.ziel_pfad)) as conn:
            self.assertEqual(len(list_teilnehmer(conn)), 1)
        self.ziel = init_db(self.ziel_pfad)

    def test_ueberlange_altwerte_der_quelle_werden_gemeldet_statt_den_import_abzubrechen(self):
        """Sicherheitskorrektur I-5/I-1: Ein Teilnehmer der Quelle mit zu langem Wert oder
        unzulässiger Schulterhöhe wird als Fehlerzeile gemeldet, die übrigen werden importiert;
        ohne Fehlerliste wird die Ausnahme weitergereicht."""
        ids = [add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname=name, vorname="Anna", rufname_hund="Rex", art="DK", stufe=1))
            for name in ("Gut", "Lang", "Hoch", "Gut2")]
        self.quelle.execute("UPDATE teilnehmer SET nachname = ? WHERE id = ?", ("N" * 150, ids[1]))
        self.quelle.execute("UPDATE teilnehmer SET schulterhoehe_cm = 150 WHERE id = ?", (ids[2],))
        self.quelle.commit()
        fehler: list[str] = []
        self.assertEqual(importiere_teilnehmer_stammdaten(self.quelle, self.ziel, ids, fehler=fehler), 2)
        self.assertEqual(len(fehler), 2)
        self.assertIn("zu lang", fehler[0])
        self.assertIn("Schulterhöhe", fehler[1])
        self.assertEqual(len(list_teilnehmer(self.ziel)), 2)
        with self.assertRaises(ValueError):
            importiere_teilnehmer_stammdaten(self.quelle, self.ziel, [ids[1]])

    def test_text_oder_blob_als_schulterhoehe_der_quelle_wird_gemeldet(self):
        """Nacharbeit zur Sicherheitsprüfung: Text oder BLOB in der Schulterhöhe einer fremden Datei
        ist eine Fehlerzeile (vorher TypeError beim Vergleich)."""
        ids = [add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname=name, vorname="Anna", rufname_hund="Rex", art="DK", stufe=1))
            for name in ("Text", "Blob", "Gut")]
        self.quelle.execute("UPDATE teilnehmer SET schulterhoehe_cm = 'abc' WHERE id = ?", (ids[0],))
        self.quelle.execute("UPDATE teilnehmer SET schulterhoehe_cm = X'0102' WHERE id = ?", (ids[1],))
        self.quelle.commit()
        fehler: list[str] = []
        self.assertEqual(importiere_teilnehmer_stammdaten(self.quelle, self.ziel, ids, fehler=fehler), 1)
        self.assertEqual(len(fehler), 2)
        for zeile in fehler:
            self.assertIn("Schulterhöhe", zeile)

    def test_importiert_nur_ausgewaehlte_teilnehmer_mit_stammdaten(self):
        a = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", verein="Testverein", chip_nr="123", rasse="Schäferhund",
            startnummer=1, bezahlt=True,
            gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Trümmerfeld",
        ))
        add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Nicht", vorname="Gewollt", rufname_hund="Fido", art="ED", stufe=1,
            disziplin="Flächensuche",
        ))

        anzahl = importiere_teilnehmer_stammdaten(self.quelle, self.ziel, [a])

        self.assertEqual(anzahl, 1)
        ziel_teilnehmer = list_teilnehmer(self.ziel)
        self.assertEqual(len(ziel_teilnehmer), 1)  # nur der ausgewählte, nicht "Nicht Gewollt"
        importiert = ziel_teilnehmer[0]
        self.assertEqual(importiert["nachname"], "Muster")
        self.assertEqual(importiert["verein"], "Testverein")
        self.assertEqual(importiert["chip_nr"], "123")
        self.assertEqual(importiert["rasse"], "Schäferhund")
        self.assertEqual(importiert["art"], "ED")
        self.assertEqual(importiert["disziplin"], "Trümmerfeld")
        # Bewusst NICHT übernommen (Absprache mit dem Nutzer):
        self.assertIsNone(importiert["startnummer"])
        self.assertFalse(importiert["bezahlt"])
        self.assertIsNone(importiert["gegenstand_1"])
        self.assertIsNone(importiert["gegenstand_1_disziplin"])

    def test_bereits_vergebene_startnummer_in_quelle_blockiert_import_ins_ziel_nicht(self):
        # Regression: würde die Startnummer mitkopiert, könnte der Import an der
        # UNIQUE-Constraint im Ziel scheitern (z.B. wenn dort schon jemand dieselbe
        # Nummer hat) - da sie bewusst NICHT übernommen wird, kann das nicht passieren.
        add_teilnehmer(self.ziel, NeuerTeilnehmer(
            nachname="Schon", vorname="Da", rufname_hund="Bello", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))
        quelle_id = add_teilnehmer(self.quelle, NeuerTeilnehmer(
            nachname="Neu", vorname="Dazu", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))

        anzahl = importiere_teilnehmer_stammdaten(self.quelle, self.ziel, [quelle_id])

        self.assertEqual(anzahl, 1)
        self.assertEqual(len(list_teilnehmer(self.ziel)), 2)

    def test_nicht_mehr_vorhandene_id_wird_uebersprungen(self):
        anzahl = importiere_teilnehmer_stammdaten(self.quelle, self.ziel, [999])
        self.assertEqual(anzahl, 0)
        self.assertEqual(list_teilnehmer(self.ziel), [])


# --- Dieselben Tests zusätzlich gegen PostgreSQL (Web-Version) --------
#
# TestTerminuebersicht oben bleibt bewusst NUR gegen SQLite: sie testet die
# Datei-Verwaltung (termine_ordner/liste_termine/dateiname_vorschlagen) - "ein Termin =
# eine Datei" ist ein Konzept der Desktop-Version (siehe Moduldocstring in db.py) und hat
# für eine gemeinsame PostgreSQL-Datenbank kein direktes Gegenstück; dort hat jeder Termin ein
# eigenes Schema, geprüft in TestTerminverwaltungPostgres.
#
# TestDatenbank und TestZeitplan dagegen decken die eigentliche Kernlogik ab (Teilnehmer,
# Ergebnisse, Zeitplan) - genau die Funktionen, die künftig sowohl von der SQLite-
# Desktop- als auch der PostgreSQL-Web-Version genutzt werden. Über die beiden
# Unterklassen unten laufen exakt dieselben Testmethoden zusätzlich gegen eine echte
# PostgreSQL-Datenbank, ohne den Testsatz zu duplizieren (siehe _PostgresBackendMixin).

try:
    import psycopg2
except ImportError:
    psycopg2 = None

_POSTGRES_TEST_DSN = os.environ.get("SHS_TEST_POSTGRES_DSN")


try:
    from pypdf import PdfReader as _PdfReader  # nur als Verfügbarkeitsprüfung
    from reportlab.pdfgen import canvas as _pdf_canvas
except ImportError:  # pragma: no cover - lokal ohne pypdf/reportlab
    _PdfReader = None
    _pdf_canvas = None


class TestPruefungsangebote(unittest.TestCase):
    """Nutzerwunsch 28.09.2026: Liste der im Anmeldeformular ankreuzbaren Prüfungen und
    deren Speicherform in veranstaltung.angebotene_pruefungen."""

    def test_alle_pruefungen_reihenfolge_und_kuerzel_eindeutig(self):
        self.assertEqual(len(ALLE_PRUEFUNGEN), 12)
        self.assertEqual([p.kuerzel for p in ALLE_PRUEFUNGEN[:4]], ["DK1", "DK2", "DK3", "ED1-Trümmerfeld"])
        self.assertEqual(len({p.kuerzel for p in ALLE_PRUEFUNGEN}), 12)
        dk2 = pruefung_nach_kuerzel("DK2")
        self.assertEqual((dk2.art, dk2.stufe, dk2.disziplin), ("DK", 2, None))
        flaeche3 = pruefung_nach_kuerzel("ED3-Flächensuche")
        self.assertEqual((flaeche3.art, flaeche3.stufe, flaeche3.disziplin), ("ED", 3, "Flächensuche"))
        self.assertIsNone(pruefung_nach_kuerzel("XY1"))

    def test_pruefungen_als_text_und_zurueck(self):
        # Reihenfolge folgt ALLE_PRUEFUNGEN, nicht der Eingabe; leere Auswahl -> None.
        text = pruefungen_als_text(["ED2-Trümmerfeld", "DK1"])
        self.assertEqual(text, "DK1,ED2-Trümmerfeld")
        self.assertIsNone(pruefungen_als_text([]))
        with self.assertRaises(ValueError):
            pruefungen_als_text(["DK1", "XY1"])
        self.assertEqual(
            [p.kuerzel for p in angebotene_pruefungen({"angebotene_pruefungen": text})],
            ["DK1", "ED2-Trümmerfeld"],
        )
        # Unbekannte Kürzel in der Datenbank werden ignoriert, fehlende Angabe -> leer.
        self.assertEqual(
            [p.kuerzel for p in angebotene_pruefungen({"angebotene_pruefungen": " XY1 , DK3 "})], ["DK3"]
        )
        self.assertEqual(angebotene_pruefungen({"angebotene_pruefungen": None}), [])
        self.assertEqual(angebotene_pruefungen(None), [])


@unittest.skipIf(_PdfReader is None or _pdf_canvas is None,
                 "pypdf/reportlab nicht installiert - Anmeldeformular-Import wird übersprungen")
class TestChipZiffern(unittest.TestCase):
    def test_nur_ziffern_mit_falscher_laenge(self):
        """Marco 24.12.2026 (Frage 71)."""
        from db import chip_ziffern_falsch

        for chip, erwartet in (
            ("27609810000001", 14), ("276 098 100 000 01", 14), ("276-098.100/0000101", 16), ("12345", 5), ("998877", 6),
            ("276098100000010", 0), ("276 098 100 000 010", 0), ("Täto 12345", 0), ("AB12345", 0), ("Chip 12345", 0),
            ("", 0), (None, 0), ("0", 0), ("000000", 0), ("folgt", 0), ("-", 0), ("2,76098E+14", 0),
        ):
            with self.subTest(chip=chip):
                self.assertEqual(chip_ziffern_falsch(chip), erwartet)


class TestAnmeldeformularImport(unittest.TestCase):
    """Nutzerwunsch 28.09.2026: ausgefüllte Anmeldeformular-PDFs als Teilnehmer einlesen
    (db_import.importiere_anmeldeformular_pdf). Die Test-PDFs werden hier bewusst selbst mit
    reportlab (canvas.acroForm) und den Feldnamen aus db.py gebaut statt über
    pdf_export.erstelle_anmeldeformular_pdf() - so prüft der Test den Import unabhängig vom
    Formular-Layout, und der Rundlauf der Umlaut-Feldnamen (z. B. "pruefung_ED2-Trümmerfeld")
    durch reportlab + pypdf ist mit abgedeckt."""

    STANDARD_TEXTE = {
        "vorname": "Anna", "nachname": "Muster", "strasse": "Hauptstraße", "hausnummer": "5",
        "plz": "12345", "ort": "Musterstadt", "mitgliedsnummer": "M-1", "telefon": "0123 456",
        "email": "anna@example.org", "verein": "HSV Musterstadt", "verband": "BLV",
        "halter_vorname": "Bernd", "halter_nachname": "Halter", "halter_strasse": "Nebenweg",
        "halter_hausnummer": "7a", "halter_plz": "54321", "halter_ort": "Halterdorf",
        "halter_mitgliedsnummer": "H-2", "halter_mitgliedsverein": "SV Halterdorf",
        "halter_lu_nr": "LU-3", "zwingername": "vom Testhof", "rufname_hund": "Rex",
        "rasse": "Mischling", "wurftag": "01.02.2020", "schulterhoehe_cm": "45 cm",
        "tollwutimpfung_bis": "31.12.2027", "kennzeichnung_nr": "12345",
    }

    def setUp(self):
        fd, self.db_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.db_pfad)
        self.conn = init_db(self.db_pfad)
        # Alle 12 Prüfungen angeboten - der Import lehnt nicht angebotene ab (Verifikation
        # 28.09.2026, Befund 1), siehe test_nicht_angebotene_pruefung_wird_abgelehnt.
        set_veranstaltung(
            self.conn, verein="HSV Musterstadt", datum="2026-11-14",
            angebotene_pruefungen=pruefungen_als_text([p.kuerzel for p in ALLE_PRUEFUNGEN]),
        )
        self.ordner = tempfile.mkdtemp()
        # Zweite Verifikation 28.09.2026, N4: pypdf meldet beim absichtlichen Befüllen mit
        # auto_regenerate=False bzw. beim Lesen einer Nicht-PDF Warnungen über logging -
        # erwartetes Verhalten dieser Tests, nur Rauschen im Testlauf.
        self._pypdf_logger = logging.getLogger("pypdf")
        self._pypdf_level = self._pypdf_logger.level
        self._pypdf_logger.setLevel(logging.ERROR)

    def tearDown(self):
        self._pypdf_logger.setLevel(self._pypdf_level)
        self.conn.close()
        os.remove(self.db_pfad)
        for name in os.listdir(self.ordner):
            os.remove(os.path.join(self.ordner, name))
        os.rmdir(self.ordner)

    def _pdf(self, dateiname, texte=None, haken=(), ohne_felder=False):
        """Baut ein ausfüllbares PDF: alle Textfelder aus ANMELDEFORMULAR_TEXTFELDER (plus
        Gegenstandsfelder LK 1-3), alle Prüfungs-/Kennzeichnungs-/Geschlechts-Checkboxen;
        `haken` = Feldnamen der angekreuzten Checkboxen."""
        pfad = os.path.join(self.ordner, dateiname)
        c = _pdf_canvas.Canvas(pfad)
        if ohne_felder:
            c.drawString(50, 750, "Kein Formular")
        else:
            form = c.acroForm
            werte = self.STANDARD_TEXTE if texte is None else texte
            textfelder = list(ANMELDEFORMULAR_TEXTFELDER) + [
                anmeldeformular_gegenstand_feld(stufe, n) for stufe in (1, 2, 3) for n in range(1, stufe + 1)
            ]
            for i, feld in enumerate(textfelder):
                form.textfield(name=feld, value=werte.get(feld, ""), x=20 + (i % 4) * 140,
                               y=780 - (i // 4) * 25, width=130, height=18)
            checkboxen = [ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + p.kuerzel for p in ALLE_PRUEFUNGEN] + [
                ANMELDEFORMULAR_KENNZEICHNUNG_CHIP, ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
                ANMELDEFORMULAR_HUENDIN, ANMELDEFORMULAR_RUEDE,
            ]
            for i, feld in enumerate(checkboxen):
                form.checkbox(name=feld, checked=feld in haken, x=20 + (i % 8) * 60,
                              y=300 - (i // 8) * 30, size=14)
        c.showPage()
        c.save()
        return pfad

    def test_dreikampf_uebernimmt_alle_gegenstaende(self):
        # UX-Test 02.10.2026, U11: die Beschränkung auf einen Gegenstand gilt nur für ED.
        texte = dict(self.STANDARD_TEXTE, **{
            anmeldeformular_gegenstand_feld(2, 1): "Ball",
            anmeldeformular_gegenstand_feld(2, 2): "Leine",
        })
        pfad = self._pdf("dk.pdf", texte, haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK2",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual((ergebnis.importiert, ergebnis.hinweise), (1, []))
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["gegenstand_1"], t["gegenstand_2"]), ("Ball", "Leine"))

    def test_ed_nur_zweites_gegenstandsfeld_ausgefuellt(self):
        # UX-Test U11: bei ED zählt der erste AUSGEFÜLLTE Gegenstand, auch aus Feld 2.
        texte = dict(self.STANDARD_TEXTE, **{anmeldeformular_gegenstand_feld(2, 2): "Leine"})
        pfad = self._pdf("ed.pdf", texte, haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED2-Trümmerfeld",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual((ergebnis.importiert, ergebnis.hinweise), (1, []))
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["gegenstand_1"], t["gegenstand_2"]), ("Leine", None))
        # X3: zugeordnet, obwohl der Text aus Formularfeld 2 stammt.
        self.assertEqual((t["gegenstand_1_disziplin"], t["gegenstand_2_disziplin"]), ("Trümmerfeld", None))

    def test_vollstaendiges_formular_wird_uebernommen(self):
        texte = dict(self.STANDARD_TEXTE, **{
            anmeldeformular_gegenstand_feld(2, 1): "Handschuh",
            anmeldeformular_gegenstand_feld(2, 2): " Schlüssel ",
            # Gegenstand in einem anderen LK-Block wird ignoriert.
            anmeldeformular_gegenstand_feld(3, 3): "Socke",
        })
        pfad = self._pdf("anna.pdf", texte, haken=(
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED2-Trümmerfeld",
            ANMELDEFORMULAR_HUENDIN, ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
        ))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen), (1, [], []))
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["art"], t["stufe"], t["disziplin"]), ("ED", 2, "Trümmerfeld"))
        self.assertEqual((t["vorname"], t["nachname"], t["rufname_hund"]), ("Anna", "Muster", "Rex"))
        self.assertEqual(t["geschlecht"], "Hündin")
        self.assertEqual(t["chip_nr"], "Täto 12345")
        self.assertEqual(t["schulterhoehe_cm"], 45)
        self.assertEqual(t["wurftag"], "2020-02-01")
        self.assertEqual(t["tollwutimpfung_bis"], "2027-12-31")
        self.assertEqual((t["strasse"], t["email"], t["verband"]), ("Hauptstraße", "anna@example.org", "BLV"))
        for spalte in ("halter_vorname", "halter_nachname", "halter_strasse", "halter_hausnummer",
                       "halter_plz", "halter_ort", "halter_mitgliedsnummer", "halter_mitgliedsverein",
                       "halter_lu_nr"):
            self.assertEqual(t[spalte], self.STANDARD_TEXTE[spalte], spalte)
        # UX-Test 02.10.2026, U11: bei Einzeldisziplin nur der erste Gegenstand, der zweite
        # wird im Import-Ergebnis als nicht übernommen genannt.
        self.assertEqual((t["gegenstand_1"], t["gegenstand_2"], t["gegenstand_3"]), ("Handschuh", None, None))
        # UX-Test 03.11.2026, X3: bei ED gleich der einzigen Disziplin zugeordnet - sonst stand
        # direkt nach dem Import „Gegenstand der Suchdisziplin nicht zugeordnet“ in der Liste.
        self.assertEqual((t["gegenstand_1_disziplin"], t["gegenstand_2_disziplin"]), ("Trümmerfeld", None))
        self.assertIsNone(teilnehmer_gegenstand_hinweis(t))
        self.assertEqual(len(ergebnis.hinweise), 1)
        self.assertIn("nicht übernommen „Schlüssel“", ergebnis.hinweise[0])

    def test_chip_und_taeto_angekreuzt_nennt_der_import(self):
        """Funktionstest 12/2026, V6 (Marco 16.12.2026): beide angekreuzt -> als Chip-Nr. übernommen, mit Hinweis.
        Nur Täto oder nur Chip angekreuzt: kein Hinweis."""
        for nummer, haken, chip, hinweis in (
            (1, (ANMELDEFORMULAR_KENNZEICHNUNG_CHIP, ANMELDEFORMULAR_KENNZEICHNUNG_TAETO), "12345", True),
            (2, (ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,), "Täto 12345", False),
            (3, (ANMELDEFORMULAR_KENNZEICHNUNG_CHIP,), "12345", False),
        ):
            with self.subTest(haken=haken):
                texte = dict(self.STANDARD_TEXTE, rufname_hund=f"Hund{nummer}", **{
                    anmeldeformular_gegenstand_feld(1, 1): "Socke"})
                pfad = self._pdf(f"formular{nummer}.pdf", texte,
                                 haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Trümmerfeld", *haken))
                ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
                self.assertEqual(ergebnis.importiert, 1)
                t = next(t for t in list_teilnehmer(self.conn) if t["rufname_hund"] == f"Hund{nummer}")
                self.assertEqual(t["chip_nr"], chip)
                self.assertEqual(ergebnis.hinweise, [
                    f"formular{nummer}.pdf: „Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt – als Chip-Nr. übernommen, "
                    "bitte prüfen"] if hinweis else [])

    def test_dk_gegenstaende_bleiben_frei(self):
        # UX-Test 03.11.2026, X3: Die Zuordnung gilt nur für ED; bei DK bleibt Marcos
        # Entscheidung vom 28.09.2026 („frei“, Zuordnung erst am Prüfungstag).
        texte = dict(self.STANDARD_TEXTE, **{anmeldeformular_gegenstand_feld(1, 1): "Handschuh"})
        pfad = self._pdf("dk.pdf", texte, haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        self.assertEqual(importiere_anmeldeformular_pdf(self.conn, [pfad]).importiert, 1)
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["gegenstand_1"], t["gegenstand_1_disziplin"]), ("Handschuh", None))

    def test_nicht_angebotene_pruefung_wird_abgelehnt(self):
        # Verifikation 28.09.2026, Befund 1: Formular eines anderen Termins / falscher Termin.
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14",
                          angebotene_pruefungen=pruefungen_als_text(["DK1"]))
        pfad = self._pdf("alt.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED2-Trümmerfeld",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.importiert, 0)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertIn("alt.pdf: Trümmer LK 2 wird in diesem Termin nicht angeboten", ergebnis.fehler[0])
        self.assertEqual(list_teilnehmer(self.conn), [])
        self.assertTrue(any("Veranstaltungsdaten bearbeiten" in h for h in ergebnis.hinweise))

    def test_erneut_eingelesenes_formular_ist_dublette_auch_wenn_nicht_mehr_angeboten(self):
        """Desktop-Prüfung 14.10.2026, Teil 5 Nr. 7: wie bei CSV und OMA zuerst die Dublette -
        eine schon übernommene Meldung heißt „bereits gemeldet“, nicht „nicht angeboten“."""
        pfad = self._pdf("nachzuegler.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        self.assertEqual(importiere_anmeldeformular_pdf(self.conn, [pfad]).importiert, 1)
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14",
                          angebotene_pruefungen=pruefungen_als_text(["DK2"]))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(len(ergebnis.uebersprungen), 1)
        self.assertIn("bereits gemeldet", ergebnis.uebersprungen[0])
        # Der Freischalt-Hinweis kommt nur bei einer tatsächlich abgelehnten Prüfung (Nr. 9).
        self.assertFalse(any("Veranstaltungsdaten bearbeiten" in h for h in ergebnis.hinweise))

    def test_zerlegte_umlaute_werden_normalisiert_und_als_dublette_erkannt(self):
        # Verifikation 28.09.2026, Befund 2: "Mu" + kombinierendes Trema (NFD) statt "Mü".
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Müller", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1))
        from pypdf import PdfWriter

        def nfd_pdf(dateiname, pruefung):
            # reportlab kann den kombinierenden Umlaut nicht darstellen - der zerlegte Wert
            # wird deshalb wie von einem PDF-Programm nachträglich per pypdf gesetzt.
            pfad = self._pdf(dateiname, haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + pruefung,))
            writer = PdfWriter(clone_from=pfad)
            writer.update_page_form_field_values(
                writer.pages[0], {"nachname": "Müller", "ort": "München"},
                auto_regenerate=False,
            )
            with open(pfad, "wb") as datei:
                writer.write(datei)
            return pfad

        pfad_dk = nfd_pdf("nfd_dk.pdf", "DK1")
        pfad_ed = nfd_pdf("nfd_ed.pdf", "ED1-Flächensuche")
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad_dk, pfad_ed])
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(len(ergebnis.uebersprungen), 1)
        self.assertIn("nfd_dk.pdf", ergebnis.uebersprungen[0])
        neu = [t for t in list_teilnehmer(self.conn) if t["art"] == "ED"][0]
        self.assertEqual((neu["nachname"], neu["ort"]), ("Müller", "München"))

    def test_kreuz_nur_im_darstellungszustand_wird_erkannt(self):
        # Verifikation 28.09.2026, Befund 3: manche PDF-Programme setzen beim Ankreuzen nur
        # /AS des Widgets und lassen /V auf /Off.
        from pypdf import PdfWriter
        from pypdf.generic import NameObject

        pfad = self._pdf("as.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        writer = PdfWriter(clone_from=pfad)
        for annot in writer.pages[0]["/Annots"]:
            widget = annot.get_object()
            if widget.get("/T") in (ANMELDEFORMULAR_HUENDIN, ANMELDEFORMULAR_KENNZEICHNUNG_TAETO):
                an = [k for k in widget["/AP"]["/N"] if k != "/Off"][0]
                widget[NameObject("/AS")] = NameObject(an)
                self.assertEqual(widget.get("/V"), "/Off")
        with open(pfad, "wb") as datei:
            writer.write(datei)
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.fehler, [])
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["geschlecht"], t["chip_nr"]), ("Hündin", "Täto 12345"))

    def test_termin_ohne_angebotene_pruefungen_eigene_meldung(self):
        # Zweite Verifikation 28.09.2026, N1.
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14")
        pfad = self._pdf("anna.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.importiert, 0)
        self.assertIn("noch keine angebotenen Prüfungen hinterlegt", ergebnis.fehler[0])
        self.assertNotIn("anderen Termins", ergebnis.fehler[0])

    def test_unsaubere_annotationen_verhindern_den_import_nicht(self):
        # Zweite Verifikation 28.09.2026, L1: /Annots null bzw. null-Einträge und /Parent
        # null dürfen den /AS-Rückfallweg nicht zum Scheitern der ganzen Datei bringen.
        from pypdf import PdfWriter
        from pypdf.generic import DictionaryObject, NameObject, NullObject

        haken = (ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1", ANMELDEFORMULAR_RUEDE)
        pfad_kaputt = self._pdf("kaputt.pdf", haken=haken)
        writer = PdfWriter(clone_from=pfad_kaputt)
        annots = writer.pages[0]["/Annots"]
        annots.append(NullObject())
        annots.append(DictionaryObject({NameObject("/AS"): NameObject("/Yes"), NameObject("/Parent"): NullObject()}))
        with open(pfad_kaputt, "wb") as datei:
            writer.write(datei)

        pfad_ohne = self._pdf("ohne_annots.pdf", texte=dict(self.STANDARD_TEXTE, rufname_hund="Rex2"), haken=haken)
        writer = PdfWriter(clone_from=pfad_ohne)
        writer.pages[0][NameObject("/Annots")] = NullObject()
        with open(pfad_ohne, "wb") as datei:
            writer.write(datei)

        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad_kaputt, pfad_ohne])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (2, []))
        self.assertEqual({t["geschlecht"] for t in list_teilnehmer(self.conn)}, {"Rüde"})

    def test_chip_und_ruede_ohne_praefix_dk(self):
        pfad = self._pdf("bruno.pdf", haken=(
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1", ANMELDEFORMULAR_RUEDE, ANMELDEFORMULAR_KENNZEICHNUNG_CHIP,
        ))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.fehler, [])
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["art"], t["stufe"], t["disziplin"]), ("DK", 1, None))
        self.assertEqual((t["geschlecht"], t["chip_nr"], t["gegenstand_1"]), ("Rüde", "12345", None))

    def test_keine_pruefung_angekreuzt(self):
        pfad = self._pdf("leer.pdf", haken=(ANMELDEFORMULAR_HUENDIN,))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler), (0, []))
        (offen,) = ergebnis.ohne_pruefung
        self.assertEqual((offen.datei, offen.teilnehmer.nachname, offen.teilnehmer.geschlecht),
                         ("leer.pdf", self.STANDARD_TEXTE["nachname"], "Hündin"))
        # ohne Angebot im Termin gibt es nichts zu wählen
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14", angebotene_pruefungen="")
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual((ergebnis.fehler, ergebnis.ohne_pruefung), (["leer.pdf: keine Prüfung angekreuzt"], []))

    def test_ohne_pruefung_liest_alles_wie_der_import(self):
        """Marco 24.12.2026 (Frage 70): dieselbe Bereinigung und dieselben Grenzen, auch bei den Gegenständen."""
        texte = dict(self.STANDARD_TEXTE, schulterhoehe_cm="45 cm", halter_nachname="Halterin",
                     **{anmeldeformular_gegenstand_feld(2, 1): " Socke ", anmeldeformular_gegenstand_feld(2, 2): "Ball"})
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [self._pdf(
            "o.pdf", texte, haken=(ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,))])
        (offen,) = ergebnis.ohne_pruefung
        self.assertEqual((offen.teilnehmer.schulterhoehe_cm, offen.teilnehmer.halter_nachname, offen.gegenstaende),
                         (45, "Halterin", {2: ["Socke", "Ball"]}))
        self.assertTrue(offen.teilnehmer.chip_nr.startswith("Täto "))
        for feld, wert, grund in (("rufname_hund", "", "Rufname des Hundes fehlt"),
                                  ("wurftag", "31.02.2020", "Wurftag"),
                                  (anmeldeformular_gegenstand_feld(3, 2), "x" * 400, "zu lang")):
            with self.subTest(feld=feld):
                ergebnis = importiere_anmeldeformular_pdf(
                    self.conn, [self._pdf("p.pdf", dict(self.STANDARD_TEXTE, **{feld: wert}))])
                self.assertEqual(ergebnis.ohne_pruefung, [])
                self.assertTrue(ergebnis.fehler[0].startswith("p.pdf: keine Prüfung angekreuzt; außerdem: "))
                self.assertIn(grund, ergebnis.fehler[0])

    def test_ohne_pruefung_schon_gemeldet_wird_uebersprungen(self):
        mit = self._pdf("mit.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        ohne, nochmal = self._pdf("ohne.pdf"), self._pdf("nochmal.pdf")
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ohne, nochmal])
        self.assertEqual([a.datei for a in ergebnis.ohne_pruefung], ["ohne.pdf"])
        self.assertIn("nochmal.pdf", ergebnis.uebersprungen[0])
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ohne, mit])  # Reihenfolge egal
        self.assertEqual((ergebnis.importiert, ergebnis.ohne_pruefung), (1, []))
        self.assertIn("ist bereits gemeldet (DK LK 1), im Formular ist keine Prüfung angekreuzt", ergebnis.uebersprungen[0])
        self.assertNotIn("zweite Disziplin", ergebnis.uebersprungen[0])  # nach einem Dreikampf keine weitere

    def test_ohne_pruefung_nach_einzeldisziplin_nennt_die_zweite_disziplin(self):
        ohne = self._pdf("ohne.pdf")
        importiere_anmeldeformular_pdf(self.conn, [self._pdf("ed.pdf", haken=(
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Trümmerfeld",))])
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ohne])
        self.assertEqual((ergebnis.importiert, ergebnis.ohne_pruefung), (0, []))
        self.assertTrue(ergebnis.uebersprungen[0].endswith(
            "ist bereits gemeldet (Trümmer LK 1), im Formular ist keine Prüfung angekreuzt. Ist eine zweite Disziplin "
            "gemeint, bitte von Hand anlegen"), ergebnis.uebersprungen[0])
        self.assertEqual(len(list_teilnehmer(self.conn)), 1)

    def test_mehrere_pruefungen_angekreuzt(self):
        pfad = self._pdf("zwei.pdf", haken=(
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1", ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED3-Flächensuche",
        ))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.importiert, 0)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertTrue(ergebnis.fehler[0].startswith("zwei.pdf: mehrere Prüfungen angekreuzt"), ergebnis.fehler)
        self.assertIn("DK LK 1", ergebnis.fehler[0])
        self.assertIn("Fläche LK 3", ergebnis.fehler[0])

    def test_rat_bei_ablehnung_je_grund(self):
        # Nachtest 2 (N12): jeder Ablehnungsgrund des PDF-Imports bekommt einen eigenen Rat.
        from db_import import rat_bei_ablehnung

        faelle = {
            "a.pdf: mehrere Prüfungen angekreuzt (DK LK 1, Fläche LK 3) - je Formular": "eigenes Formular",
            "a.pdf: keine Prüfung angekreuzt": "gewünschte Prüfung erfragen",
            "a.pdf: Fläche LK 3 wird in diesem Termin nicht angeboten - Formular eines anderen "
            "Termins? Bitte mit dem Teilnehmer klären.": "angebotene Prüfung vereinbaren",
            "a.pdf: Hündin und Rüde sind beide angekreuzt": "Geschlecht des Hundes erfragen",
            "a.pdf: die PDF ist kein SHS-Anmeldeformular (keine passenden Formularfelder)": "Ansicht „Ausdrucke“",
            "a.pdf: Datei ist keine lesbare PDF-Datei (x)": "erneut schicken",
            "Zeile 4 (Max Muster): Art „EDX“ ist ungültig – bitte ED oder DK eintragen": "korrigieren",
            "Zeile 5: Nachname/Vorname/Rufname des Hundes fehlt": "fehlende Angabe erfragen",
            "a.pdf: unbekannte Prüfung 'XY' angekreuzt": "Formular eines anderen Termins",
            "a.pdf: die PDF enthält keine Formularfelder (kein ausfüllbares Anmeldeformular)": "Ansicht „Ausdrucke“",
            "a.pdf: Datei konnte nicht gelesen werden (gesperrt)": "eigenen Ordner speichern",
            "a.pdf: in diesem Termin sind noch keine angebotenen Prüfungen hinterlegt": "Veranstaltungsdaten",
            "Zeile 6 (Max Muster): Geburtsdatum: „31.02.2020“ ist kein gültiges Datum – diesen Tag "
            "gibt es nicht": "TT.MM.JJJJ",
            # Verifikation B16: eingegebene Werte und Namen bestimmen den Rat nicht
            "Zeile 7 (Max Muster): Art „fehlt“ ist ungültig – bitte ED oder DK eintragen": "korrigieren",
            "fehlt-ungültig.pdf: keine Prüfung angekreuzt": "gewünschte Prüfung erfragen",
        }
        for fehler, erwartet in faelle.items():
            with self.subTest(fehler=fehler):
                self.assertIn(erwartet, rat_bei_ablehnung(fehler) or "")
        self.assertIsNone(rat_bei_ablehnung("a.pdf: das Einlesen ist nicht verfügbar (pypdf fehlt)"))
        self.assertIsNone(rat_bei_ablehnung("etwas ganz anderes"))

    def test_huendin_und_ruede_angekreuzt(self):
        pfad = self._pdf("beide.pdf", haken=(
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1", ANMELDEFORMULAR_HUENDIN, ANMELDEFORMULAR_RUEDE,
        ))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.fehler, ["beide.pdf: Hündin und Rüde sind beide angekreuzt"])
        self.assertEqual(list_teilnehmer(self.conn), [])

    def test_ungueltiges_datum_wird_gemeldet(self):
        pfad = self._pdf("datum.pdf", dict(self.STANDARD_TEXTE, wurftag="32.13.2020"),
                         haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(ergebnis.importiert, 0)
        self.assertTrue(ergebnis.fehler[0].startswith("datum.pdf: Wurftag:"), ergebnis.fehler)

    def test_zweiter_hund_gleichen_namens_mit_anderer_kennzeichnung_wird_angelegt(self):
        """Funktionstest 12/2026, F2: Das Formular überspringt nur denselben Hund (Chip-Regel)."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, chip_nr="276098100000010"))
        haken = (ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",)
        pfade = [
            self._pdf("gleich.pdf", dict(self.STANDARD_TEXTE, kennzeichnung_nr="276098100000010"), haken=haken),
            self._pdf("anders.pdf", dict(self.STANDARD_TEXTE, kennzeichnung_nr="276098100000011"), haken=haken),
            self._pdf("anders_nochmal.pdf", dict(self.STANDARD_TEXTE, kennzeichnung_nr="276098100000011"),
                      haken=haken),
        ]
        ergebnis = importiere_anmeldeformular_pdf(self.conn, pfade)
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(ergebnis.uebersprungen, [
            "gleich.pdf: Anna Muster mit Rex ist bereits gemeldet",
            "anders_nochmal.pdf: Anna Muster mit Rex ist bereits gemeldet",
        ])
        self.assertEqual(len(list_teilnehmer(self.conn)), 2)

    def test_dubletten_in_datenbank_und_im_selben_aufruf_werden_uebersprungen(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="muster", vorname="ANNA", rufname_hund="rex", art="DK", stufe=1, disziplin=None,
        ))
        haken_dk1 = (ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1",)
        haken_ed = (ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Behältnisstrecke",)
        pfade = [
            self._pdf("schon_da.pdf", haken=haken_dk1),
            self._pdf("neu.pdf", haken=haken_ed),
            self._pdf("neu_nochmal.pdf", haken=haken_ed),
        ]
        ergebnis = importiere_anmeldeformular_pdf(self.conn, pfade)
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(ergebnis.fehler, [])
        self.assertEqual(ergebnis.uebersprungen, [
            "schon_da.pdf: Anna Muster mit Rex ist bereits gemeldet",
            "neu_nochmal.pdf: Anna Muster mit Rex ist bereits gemeldet",
        ])
        self.assertEqual(len(list_teilnehmer(self.conn)), 2)

    def test_pdf_ohne_formularfelder_und_keine_pdf_werden_gemeldet_rest_importiert(self):
        ohne = self._pdf("ohne.pdf", ohne_felder=True)
        kaputt = os.path.join(self.ordner, "kaputt.pdf")
        with open(kaputt, "w", encoding="utf-8") as datei:
            datei.write("das ist keine PDF-Datei")
        fehlt = os.path.join(self.ordner, "gibt_es_nicht.pdf")
        gut = self._pdf("gut.pdf", haken=(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK3",))
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ohne, kaputt, fehlt, gut])
        self.assertEqual(ergebnis.importiert, 1)
        self.assertEqual(len(ergebnis.fehler), 3)
        self.assertEqual(
            ergebnis.fehler[0],
            "ohne.pdf: die PDF enthält keine Formularfelder (kein ausfüllbares Anmeldeformular)",
        )
        self.assertTrue(ergebnis.fehler[1].startswith("kaputt.pdf: Datei ist keine lesbare PDF-Datei"))
        # Desktop-Prüfung 14.10.2026 (Teil 5 Nr. 4): eine fehlende Datei ist kein Fehler im PDF.
        self.assertTrue(ergebnis.fehler[2].startswith("gibt_es_nicht.pdf: Datei konnte nicht gelesen werden"))

    def test_fremdes_formular_wird_abgelehnt(self):
        pfad = os.path.join(self.ordner, "fremd.pdf")
        c = _pdf_canvas.Canvas(pfad)
        c.acroForm.textfield(name="irgendwas", value="x", x=50, y=700, width=100, height=18)
        c.showPage()
        c.save()
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [pfad])
        self.assertEqual(
            ergebnis.fehler, ["fremd.pdf: die PDF ist kein SHS-Anmeldeformular (keine passenden Formularfelder)"]
        )


def _postgres_frische_termin_tabellen(dsn: str):
    """Liefert eine Verbindung mit FRISCH angelegten Termin-Tabellen - das Pendant zur
    neuen, temporären SQLite-Datei in TestDatenbank.setUp, denn die Postgres-
    Testdatenbank ist eine dauerhafte, über alle Tests (und Testläufe) hinweg gemeinsam
    genutzte Datenbank. Die Tabellen werden dafür verworfen und von init_db_postgres()
    neu angelegt (IDs beginnen damit auch wieder bei 1).

    Früher wurden sie nur per TRUNCATE geleert. Die test_migration_*-Tests ersetzen
    "teilnehmer"/"ergebnisse" aber durch ältere Fassungen OHNE die CHECK-Constraints -
    die blieben dann in der Datenbank stehen, sodass die test_check_constraint_*-Tests
    bei einem ZWEITEN Lauf gegen dieselbe Datenbank fehlschlugen (im ersten Lauf laufen
    sie alphabetisch vor den Migrationstests; Befund vom 27.09.2026, siehe
    Fortschritt.md). In der CI fiel das nie auf, weil der Service-Container dort immer
    frisch ist."""
    conn = init_db_postgres(dsn)
    conn.execute(
        "DROP TABLE IF EXISTS ergebnisse, teilnehmer, veranstaltung, zeitplan_eintrag, "
        "zeitplan_richter CASCADE"
    )
    conn.commit()
    conn.close()
    return init_db_postgres(dsn)


class _PostgresBackendMixin:
    """Lässt die von TestDatenbank/TestZeitplan geerbten Testmethoden zusätzlich gegen
    eine echte PostgreSQL-Datenbank laufen (siehe init_db_postgres() in db.py). Wird per
    Mehrfachvererbung VOR TestDatenbank/TestZeitplan eingemischt (siehe die beiden
    Klassen unten), sodass setUp/tearDown/IntegrityErrorTyp/_ID_SPALTE_DDL/_neu_verbinden
    von hier verwendet werden, alle test_*-Methoden aber unverändert von der jeweiligen
    Basisklasse geerbt werden.

    Übersprungen (nicht fehlgeschlagen), wenn keine Testdatenbank über die
    Umgebungsvariable SHS_TEST_POSTGRES_DSN verfügbar ist oder psycopg2 nicht installiert
    ist - lokal typischerweise beides der Fall, läuft aber in der CI gegen einen echten
    PostgreSQL-Service-Container (siehe tests.yml)."""

    IntegrityErrorTyp = psycopg2.IntegrityError if psycopg2 is not None else Exception
    _ID_SPALTE_DDL = "INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY"
    # Siehe Kommentar bei TestDatenbank._DROP_TEILNEHMER_SQL_ZUSATZ oben - PostgreSQL
    # erzwingt die Fremdschlüsselbeziehung von "ergebnisse" auf "teilnehmer", SQLite
    # (Standardeinstellung) nicht.
    _DROP_TEILNEHMER_SQL_ZUSATZ = " CASCADE"

    def setUp(self):
        if not _POSTGRES_TEST_DSN:
            self.skipTest(
                "SHS_TEST_POSTGRES_DSN nicht gesetzt - PostgreSQL-Tests übersprungen "
                "(z. B. lokal ohne laufenden Postgres-Server; läuft in der CI)"
            )
        if psycopg2 is None:
            self.skipTest("psycopg2 nicht installiert - PostgreSQL-Tests übersprungen")
        self.conn = _postgres_frische_termin_tabellen(_POSTGRES_TEST_DSN)

    def tearDown(self):
        if getattr(self, "conn", None) is not None:
            self.conn.close()

    def _neu_verbinden(self):
        self.conn.close()
        self.conn = init_db_postgres(_POSTGRES_TEST_DSN)
        return self.conn


class TestDatenbankPostgres(_PostgresBackendMixin, TestDatenbank):
    """Wiederholt sämtliche TestDatenbank-Tests gegen PostgreSQL statt SQLite -
    siehe _PostgresBackendMixin."""


class TestZeitplanPostgres(_PostgresBackendMixin, TestZeitplan):
    """Wiederholt sämtliche TestZeitplan-Tests gegen PostgreSQL statt SQLite -
    siehe _PostgresBackendMixin."""


# --- Terminverwaltung für PostgreSQL (mehrere Termine in einer gemeinsamen Datenbank) --
#
# Für verbinde_postgres_server()/erstelle_termin_postgres()/oeffne_termin_postgres()/
# liste_termine_postgres()/loesche_termin_postgres() (siehe dortige Kommentare in db.py)
# gibt es - anders als für TestDatenbank/TestZeitplan oben - kein SQLite-Gegenstück zum
# Wiederverwenden: "mehrere Termine in einer gemeinsamen Datenbank" ist ein Konzept, das
# bei der Desktop-Version (ein Termin = eine Datei) so nicht existiert. Eigene,
# eigenständige Tests, mit demselben Skip-Verhalten wie oben (kein SHS_TEST_POSTGRES_DSN/
# psycopg2 lokal -> übersprungen, läuft in der CI).

class TestTerminverwaltungPostgres(unittest.TestCase):
    def setUp(self):
        if not _POSTGRES_TEST_DSN:
            self.skipTest(
                "SHS_TEST_POSTGRES_DSN nicht gesetzt - PostgreSQL-Tests übersprungen "
                "(z. B. lokal ohne laufenden Postgres-Server; läuft in der CI)"
            )
        if psycopg2 is None:
            self.skipTest("psycopg2 nicht installiert - PostgreSQL-Tests übersprungen")
        self.conn = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self._registry_leeren()

    def tearDown(self):
        if getattr(self, "conn", None) is not None:
            self._registry_leeren()
            self.conn.close()

    def _registry_leeren(self):
        """Entfernt alle Termin-Schemas und Registry-Einträge eines evtl. vorigen
        Testlaufs, damit jeder Test mit einer leeren Registry beginnt - Pendant zur
        frischen, temporären SQLite-Datei in TestDatenbank.setUp()."""
        zeilen = self.conn.execute("SELECT schema_name FROM public.termin_registry").fetchall()
        for zeile in zeilen:
            self.conn.execute(f"DROP SCHEMA IF EXISTS {zeile['schema_name']} CASCADE")
        # "public." nicht weglassen: search_path zeigt hier ggf. noch auf das
        # zuletzt per oeffne_termin_postgres() geöffnete (und oben gerade
        # gelöschte!) Termin-Schema statt auf "public" - ein unqualifiziertes
        # "termin_registry" schlägt dann mit UndefinedTable fehl, weil "public"
        # nicht im search_path steht (in der echten CI gefunden, siehe
        # Fortschritt.md).
        self.conn.execute("DELETE FROM public.termin_registry")
        # test_am_selben_datum_… springt in der Sequenz vor; ohne Neustart liefe sie auf einer dauerhaft
        # genutzten Testdatenbank irgendwann über INTEGER hinaus.
        self.conn.execute("ALTER SEQUENCE IF EXISTS public.termin_registry_id_seq RESTART")
        self.conn.commit()

    def test_verbindungsaufbau_wartet_nicht_auf_offene_fremde_transaktion(self):
        """Befund vom 27.09.2026: verbinde_postgres_server() führte bei JEDER Verbindung
        ALTER TABLE/CREATE INDEX aus und wartete dadurch unbegrenzt, solange eine andere
        Transaktion Sperren auf termin_registry/web_benutzer hielt. Hier hält self.conn
        genau solche Sperren (wie eine laufende Web-Anfrage); die zweite Verbindung
        bekommt ein lock_timeout von 2 s und würde mit LockNotAvailable scheitern, falls
        sie doch wieder eine Tabellensperre bräuchte. Das Timeout kommt über die
        libpq-Umgebungsvariable PGOPTIONS statt über die DSN - so funktioniert es mit
        URI- wie mit key=value-DSNs gleichermaßen."""
        self.conn.execute("LOCK TABLE public.termin_registry IN ACCESS SHARE MODE")
        self.conn.execute("LOCK TABLE public.web_benutzer IN ROW EXCLUSIVE MODE")
        try:
            with patch.dict(os.environ, {"PGOPTIONS": "-c lock_timeout=2000"}):
                zweite = verbinde_postgres_server(_POSTGRES_TEST_DSN)
            zweite.close()
        finally:
            self.conn.rollback()

    def test_gleichzeitiges_oeffnen_ergaenzt_fehlende_spalten_nur_einmal(self):
        """QS-Prüfung 02.01.2027: Nach einem Update der Web-Version öffnen mehrere Richter denselben älteren Termin zugleich.
        Beide sahen die fehlende Spalte, und der zweite bekam einen Fehler, weil es sie dann schon gab."""
        import threading

        termin = erstelle_termin_postgres(self.conn)
        anzahl, fehler = 8, []
        verbindungen = [verbinde_postgres_server(_POSTGRES_TEST_DSN) for _ in range(anzahl)]
        try:
            for _runde in range(5):
                for tabelle, spalte in (("ergebnisse", "notiz_behaeltnis"), ("teilnehmer", "geburtsdatum")):
                    self.conn.execute(f"ALTER TABLE {termin.schema_name}.{tabelle} DROP COLUMN {spalte}")
                self.conn.commit()
                start = threading.Barrier(anzahl)

                def oeffnen(conn):
                    try:
                        start.wait(10)
                        oeffne_termin_postgres(conn, termin.schema_name)
                        conn.commit()
                    except Exception as exc:  # noqa: BLE001 - im Hauptfaden ausgewertet
                        fehler.append(exc)
                        conn.rollback()

                faeden = [threading.Thread(target=oeffnen, args=(conn,)) for conn in verbindungen]
                for faden in faeden:
                    faden.start()
                for faden in faeden:
                    faden.join(30)
                self.assertFalse(any(faden.is_alive() for faden in faeden))
                self.assertEqual(fehler, [])
        finally:
            for conn in verbindungen:
                conn.close()

    def test_zwei_termine_sind_voneinander_isoliert(self):
        a = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, a.schema_name)
        set_veranstaltung(self.conn, verein="Verein A", datum="2026-09-19")
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1, disziplin="Trümmerfeld",
        ))

        b = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, b.schema_name)
        set_veranstaltung(self.conn, verein="Verein B", datum="2026-10-01")

        # Termin B sieht weder den Teilnehmer noch die Veranstaltungsdaten von Termin A
        self.assertEqual(list_teilnehmer(self.conn), [])
        self.assertEqual(get_veranstaltung(self.conn)["verein"], "Verein B")

        oeffne_termin_postgres(self.conn, a.schema_name)
        self.assertEqual(len(list_teilnehmer(self.conn)), 1)
        self.assertEqual(get_veranstaltung(self.conn)["verein"], "Verein A")

    def test_liste_termine_zeigt_verein_ort_datum_und_teilnehmerzahl_neueste_zuerst(self):
        a = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, a.schema_name)
        set_veranstaltung(self.conn, verein="Verein A", ort="Ort A", datum="2026-09-19")
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="X", vorname="Y", rufname_hund="Z", art="DK", stufe=1,
        ))
        # UX-Test 2026-11, T14: „keine Teilnahme“ zählt nicht mit (wie am Desktop).
        abgemeldet = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Ab", vorname="Gemeldet", rufname_hund="Z", art="DK", stufe=1,
        ))
        setze_keine_teilnahme(self.conn, abgemeldet, True)

        b = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, b.schema_name)
        set_veranstaltung(self.conn, verein="Verein B", ort="Ort B", datum="2026-10-01")

        termine = liste_termine_postgres(self.conn)
        self.assertEqual(len(termine), 2)
        self.assertEqual(termine[0].verein, "Verein B")  # neuestes Datum zuerst
        self.assertEqual(termine[0].ort, "Ort B")
        self.assertEqual(termine[0].anzahl_teilnehmer, 0)
        self.assertEqual(termine[1].verein, "Verein A")
        self.assertEqual(termine[1].anzahl_teilnehmer, 1)

    def test_am_selben_datum_steht_der_zuletzt_hochgeladene_zuerst(self):
        # Nach dem Namen sortiert stünde termin_9 vor termin_10 (bzw. termin_99 vor termin_100).
        erster = erstelle_termin_postgres(self.conn)
        self.conn.execute("SELECT setval('termin_registry_id_seq', ?)", (10 ** len(str(erster.id + 1)) - 2,)).fetchall()
        alt, neu = erstelle_termin_postgres(self.conn), erstelle_termin_postgres(self.conn)
        self.assertGreater(len(neu.schema_name), len(alt.schema_name))
        for termin in (alt, neu):
            oeffne_termin_postgres(self.conn, termin.schema_name)
            set_veranstaltung(self.conn, verein="Verein A", datum="2026-10-01")
        namen = [t.schema_name for t in liste_termine_postgres(self.conn)]
        self.assertEqual(namen[:2], [neu.schema_name, alt.schema_name])

    def test_loeschen_entfernt_nur_den_einen_termin(self):
        a = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, a.schema_name)
        set_veranstaltung(self.conn, verein="Verein A", datum="2026-09-19")

        b = erstelle_termin_postgres(self.conn)
        oeffne_termin_postgres(self.conn, b.schema_name)
        set_veranstaltung(self.conn, verein="Verein B", datum="2026-10-01")

        loesche_termin_postgres(self.conn, a.schema_name)

        termine = liste_termine_postgres(self.conn)
        self.assertEqual([t.schema_name for t in termine], [b.schema_name])

        vorhandene_schemas = {
            zeile["schema_name"]
            for zeile in self.conn.execute("SELECT schema_name FROM information_schema.schemata").fetchall()
        }
        self.assertNotIn(a.schema_name, vorhandene_schemas)

    def test_gleichzeitiges_loeschen_desselben_termins(self):
        """Zwei Verbindungen löschen denselben Termin: genau eine meldet „gelöscht“, die andere „war schon weg“."""
        import threading

        termin = erstelle_termin_postgres(self.conn)
        self.conn.commit()
        start, ergebnisse = threading.Barrier(2), []

        def loeschen(conn) -> None:
            start.wait(timeout=5)
            try:
                ergebnisse.append(loesche_termin_postgres(conn, termin.schema_name))
            except Exception as fehler:  # noqa: BLE001 - im Thread merken, unten vergleichen
                ergebnisse.append(repr(fehler))
            finally:
                conn.close()

        threads = [threading.Thread(target=loeschen, args=(verbinde_postgres_server(_POSTGRES_TEST_DSN),)) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)
        self.assertEqual(sorted(ergebnisse, key=str), [False, True])
        self.assertEqual(liste_termine_postgres(self.conn), [])

    def test_nicht_lesbarer_termin_nimmt_die_uebrigen_nicht_mit(self):
        """Fehlt einem Termin eine Tabelle, steht er als nicht lesbar in der Liste und lässt sich löschen."""
        for tabelle in ("ergebnisse", "teilnehmer", "veranstaltung"):
            with self.subTest(tabelle):
                kaputt, gut = erstelle_termin_postgres(self.conn), erstelle_termin_postgres(self.conn)
                self.conn.execute(f"DROP TABLE {kaputt.schema_name}.{tabelle} CASCADE")
                self.conn.commit()
                with self.assertLogs(level="ERROR"):
                    termine = {t.schema_name: t.lesbar for t in liste_termine_postgres(self.conn)}
                self.assertEqual(termine, {kaputt.schema_name: False, gut.schema_name: True})
                self.conn.rollback()
                self.assertTrue(loesche_termin_postgres(self.conn, kaputt.schema_name))
                self.assertEqual([t.schema_name for t in liste_termine_postgres(self.conn)], [gut.schema_name])
                loesche_termin_postgres(self.conn, gut.schema_name)

    def test_terminliste_waehrend_ein_termin_geloescht_wird(self):
        """Die Liste liest einen Termin, den eine andere Verbindung gerade löscht: Er fehlt dann, kein Fehler."""
        import threading

        weg, bleibt = erstelle_termin_postgres(self.conn), erstelle_termin_postgres(self.conn)
        self.conn.commit()
        andere = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        ergebnisse = []
        try:
            andere.execute("DELETE FROM public.termin_registry WHERE schema_name = ?", (weg.schema_name,))
            andere.execute(f"DROP SCHEMA {weg.schema_name} CASCADE")

            def lesen() -> None:
                try:
                    ergebnisse.append([t.schema_name for t in liste_termine_postgres(self.conn)])
                except Exception as fehler:  # noqa: BLE001
                    ergebnisse.append(repr(fehler))

            thread = threading.Thread(target=lesen)
            thread.start()
            thread.join(timeout=1)  # wartet auf die Sperre der löschenden Verbindung
            andere.commit()
            thread.join(timeout=10)
        finally:
            andere.close()
        self.assertEqual(ergebnisse, [[bleibt.schema_name]])

    def test_ungueltiger_schema_name_wird_abgelehnt(self):
        # Schützt davor, dass ein Schema-Name jemals ungeprüft in SET search_path/
        # CREATE/DROP SCHEMA landet (siehe _pruefe_schema_name in db.py).
        with self.assertRaises(ValueError):
            loesche_termin_postgres(self.conn, "public")
        with self.assertRaises(ValueError):
            loesche_termin_postgres(self.conn, "termin_1; DROP SCHEMA public CASCADE; --")
        with self.assertRaises(ValueError):
            oeffne_termin_postgres(self.conn, "nicht_erlaubt")


class TestContainerAbfragenPostgres(unittest.TestCase):
    """Die beiden Abfragen der Container-Verwaltung mit dem echten psql: Ob sie samt Schlusszeilen stimmen, zeigt nur eine echte Datenbank."""

    def setUp(self):
        if not _POSTGRES_TEST_DSN or psycopg2 is None:
            self.skipTest("SHS_TEST_POSTGRES_DSN nicht gesetzt oder psycopg2 fehlt (läuft in der CI)")
        if shutil.which("psql") is None:
            if os.environ.get("GITHUB_ACTIONS"):
                self.fail("psql fehlt in der CI, die Abfragen der Container-Verwaltung blieben ungeprüft")
            self.skipTest("psql nicht im PATH")
        self.conn = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self.addCleanup(self.conn.close)
        TestTerminverwaltungPostgres._registry_leeren(self)
        self.addCleanup(TestTerminverwaltungPostgres._registry_leeren, self)
        self.verwaltung = container_verwaltung.Verwaltung.__new__(container_verwaltung.Verwaltung)
        self.verwaltung.podman = SimpleNamespace(lauf=self._lauf)

    def _lauf(self, *args, eingabe, **_k):
        """Wie im Container, nur ohne „podman exec -i <id>“ und mit der Testdatenbank statt „-U shs -d shs“."""
        self.assertEqual((args[:4], args[-4::2]), (("exec", "-i", "cid", "psql"), ("-U", "-d")))
        r = subprocess.run([*args[3:-4], "-d", _POSTGRES_TEST_DSN], input=eingabe, capture_output=True, timeout=30,
                           env={**os.environ, "PGCLIENTENCODING": "UTF8"})
        self.assertEqual((r.returncode, r.stderr), (0, b""))
        self.zeilen = [json.loads(z) for z in r.stdout.decode("utf-8").split("\n") if z.startswith("{")]
        return SimpleNamespace(text=r.stdout.decode("utf-8"))

    def _lesen(self):
        self.conn.commit()
        stand, eintragungen = self.verwaltung._datenbank_lesen("cid"), self.verwaltung._eintragungen_lesen("cid")
        self.assertIs(container_verwaltung.passende_eintragungen(stand, eintragungen), eintragungen)
        self.assertEqual(self.zeilen[-1], {"ende": len(eintragungen)})
        return stand[1], eintragungen

    def test_mit_schlusszeilen(self):
        self.assertEqual(self._lesen(), ([], {}))
        namen = []
        for verein in ("Prüf 'Verein'\n%1$I", "Ohne Starter", "Ältere Web-Version"):
            namen.append(erstelle_termin_postgres(self.conn).schema_name)
            oeffne_termin_postgres(self.conn, namen[-1])
            set_veranstaltung(self.conn, verein=verein, datum="2026-11-14")
            if verein != "Ohne Starter":
                erster, _zweiter = [add_teilnehmer(self.conn, NeuerTeilnehmer(
                    nachname=n, vorname="Ina", rufname_hund="Rex", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=nr))
                    for nr, n in enumerate(("Müster", "Zweit"), 1)]
                eintragen_ergebnis(self.conn, erster, "Trümmerfeld", 40, 20)
        self.conn.execute(f"DROP TABLE IF EXISTS {namen[2]}.web_aenderungen")
        termine, eintragungen = self._lesen()
        self.assertEqual([(t.schema, t.ergebnisse, t.web_aenderungen < 0) for t in termine],
                         [(namen[0], 1, False), (namen[1], 0, False), (namen[2], 1, True)])
        self.assertEqual((list(eintragungen), eintragungen[namen[1]]), (namen, []))
        for schema in (namen[0], namen[2]):
            self.assertEqual((eintragungen[schema][0].nachname, eintragungen[schema][0].ergebnis["suche_truemmerfeld"]), ("Müster", 40))
        self.assertEqual({z["schema"]: z["anzahl"] for z in self.zeilen if "anzahl" in z}, {s: len(e) for s, e in eintragungen.items()})

    def test_noch_ohne_termin_tabelle(self):
        self.conn.execute("ALTER TABLE public.termin_registry RENAME TO termin_registry_weg")
        try:
            self.assertEqual(self._lesen(), ([], {}))
        finally:
            self.conn.rollback()
            self.conn.execute("ALTER TABLE public.termin_registry_weg RENAME TO termin_registry")
            self.conn.commit()


class TestBenutzerkontenPostgres(unittest.TestCase):
    """Prüft die globalen Web-Benutzerkonten (siehe db.py, Abschnitt "Benutzerkonten der
    Web-Version") gegen einen echten PostgreSQL-Server - abgelöst hat diese
    Benutzerverwaltung den früheren, hier bis vor Kurzem getesteten gemeinsamen
    Zugangscode je Termin (siehe Git-Historie dieser Datei). Dasselbe Skip-Verhalten wie
    TestTerminverwaltungPostgres oben (kein SHS_TEST_POSTGRES_DSN/psycopg2 lokal ->
    übersprungen, läuft in der CI)."""

    IntegrityErrorTyp = psycopg2.IntegrityError if psycopg2 is not None else Exception

    def setUp(self):
        if not _POSTGRES_TEST_DSN:
            self.skipTest(
                "SHS_TEST_POSTGRES_DSN nicht gesetzt - PostgreSQL-Tests übersprungen "
                "(z. B. lokal ohne laufenden Postgres-Server; läuft in der CI)"
            )
        if psycopg2 is None:
            self.skipTest("psycopg2 nicht installiert - PostgreSQL-Tests übersprungen")
        self.conn = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self.conn.execute("DELETE FROM public.web_benutzer")
        self.conn.commit()

    def tearDown(self):
        if getattr(self, "conn", None) is not None:
            # rollback() zuerst: einige Tests (z.B. test_doppelter_benutzername_wird_
            # abgelehnt) lösen absichtlich einen IntegrityError aus, um ihn zu prüfen -
            # PostgreSQL markiert die laufende Transaktion danach als abgebrochen, jeder
            # weitere Befehl auf derselben Verbindung schlägt dann mit
            # InFailedSqlTransaction fehl, bis zurückgerollt wurde (anders als SQLite,
            # das diese Einschränkung nicht kennt - deshalb fiel das hier erst beim
            # ersten echten Lauf gegen PostgreSQL auf). rollback() selbst ist auch ohne
            # abgebrochene Transaktion unschädlich.
            self.conn.rollback()
            self.conn.execute("DELETE FROM public.web_benutzer")
            self.conn.commit()
            self.conn.close()

    def test_ohne_konten_gibt_es_keinen_admin(self):
        self.assertFalse(gibt_es_admin(self.conn))

    def test_admin_einrichten_legt_ersten_admin_an(self):
        self.assertTrue(admin_einrichten(self.conn, "chef", "sicheres_passwort"))
        self.assertTrue(gibt_es_admin(self.conn))
        konto = pruefe_login(self.conn, "chef", "sicheres_passwort")
        self.assertEqual(_ohne_kennung(konto), {"benutzername": "chef", "ist_admin": True})
        # C-1 (03.10.2026): Konto-Kennung für die Session, gleich zu benutzer_stand().
        self.assertEqual(konto["kennung"], benutzer_stand(self.conn, "chef")["kennung"])

    def test_admin_einrichten_lehnt_zweiten_ersten_admin_ab(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        self.assertFalse(admin_einrichten(self.conn, "chef2", "anderes_passwort"))
        # Das ursprüngliche Konto bleibt unverändert der einzige Administrator.
        self.assertEqual([b["benutzername"] for b in liste_benutzer(self.conn) if b["ist_admin"]], ["chef"])

    def test_pruefe_login_mit_falschem_passwort_liefert_none(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        self.assertIsNone(pruefe_login(self.conn, "chef", "falsch"))

    def test_pruefe_login_mit_unbekanntem_benutzer_liefert_none(self):
        self.assertIsNone(pruefe_login(self.conn, "gibtsnicht", "irgendwas"))

    def test_benutzer_anlegen_ohne_adminrechte(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        konto = pruefe_login(self.conn, "helfer", "helferpasswort")
        self.assertEqual(_ohne_kennung(konto), {"benutzername": "helfer", "ist_admin": False})

    def test_liste_benutzer_alphabetisch_ohne_passwort_hash(self):
        admin_einrichten(self.conn, "zeno", "sicheres_passwort")
        benutzer_anlegen(self.conn, "anna", "anderes_passwort")
        namen = [b["benutzername"] for b in liste_benutzer(self.conn)]
        self.assertEqual(namen, ["anna", "zeno"])
        self.assertNotIn("passwort_hash", liste_benutzer(self.conn)[0])

    def test_doppelter_benutzername_wird_abgelehnt(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        with self.assertRaises(self.IntegrityErrorTyp):
            benutzer_anlegen(self.conn, "chef", "irgendein_passwort")

    def test_benutzername_der_sich_nur_in_gross_kleinschreibung_unterscheidet_wird_abgelehnt(self):
        """QS-Fund (19./20.09.): benutzername ist zwar PRIMARY KEY, das schützt aber nur
        vor exakt gleich geschriebenen Namen - pruefe_login() vergleicht beim Anmelden
        GROSS-/kleinschreibungs-UNABHÄNGIG (siehe dortiger Kommentar). Ohne den
        zusätzlichen Unique-Index auf LOWER(benutzername) (siehe
        _WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER) könnten "chef" und "Chef" gleichzeitig
        als zwei getrennte Konten existieren, obwohl der Login sie nicht unterscheiden
        kann."""
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        with self.assertRaises(self.IntegrityErrorTyp):
            benutzer_anlegen(self.conn, "Chef", "irgendein_passwort")
        # rollback() zwischen den beiden Versuchen nötig - siehe Kommentar in tearDown()
        # oben: PostgreSQL markiert die Transaktion nach dem ersten absichtlich
        # ausgelösten IntegrityError als abgebrochen, jeder weitere Befehl auf derselben
        # Verbindung (auch der zweite benutzer_anlegen()-Versuch hier) schlägt sonst mit
        # InFailedSqlTransaction statt mit dem hier erwarteten IntegrityError fehl.
        self.conn.rollback()
        with self.assertRaises(self.IntegrityErrorTyp):
            benutzer_anlegen(self.conn, "CHEF", "irgendein_passwort")

    def test_benutzer_loeschen_entfernt_konto(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        benutzer_loeschen(self.conn, "helfer")
        self.assertIsNone(pruefe_login(self.conn, "helfer", "helferpasswort"))

    def test_admin_passwort_setzen_nur_fuer_vorhandene_administratoren(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        benutzer_anlegen(self.conn, "zweiter", "zweites_passwort", ist_admin=True)
        benutzer_anlegen(self.conn, "helfer", "helferpasswort")
        vorher = benutzer_stand(self.conn, "chef")["kennung"]
        self.assertTrue(admin_passwort_setzen(self.conn, "chef", "neues_passwort"))
        self.assertIsNone(pruefe_login(self.conn, "chef", "sicheres_passwort"))
        self.assertTrue(pruefe_login(self.conn, "chef", "neues_passwort")["ist_admin"])
        self.assertNotEqual(benutzer_stand(self.conn, "chef")["kennung"], vorher)
        for name in ("helfer", "gibtsnicht", "chef' OR '1'='1", ""):
            self.assertFalse(admin_passwort_setzen(self.conn, name, "neues_passwort"), name)
        with self.assertRaises(ValueError):
            admin_passwort_setzen(self.conn, "chef", "zu_kurz")
        self.assertEqual({b["benutzername"]: b["ist_admin"] for b in liste_benutzer(self.conn)},
                         {"chef": True, "zweiter": True, "helfer": False})
        for name, passwort in (("zweiter", "zweites_passwort"), ("helfer", "helferpasswort"), ("chef", "neues_passwort")):
            self.assertIsNotNone(pruefe_login(self.conn, name, passwort), name)

    def test_letzter_admin_kann_nicht_geloescht_werden(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        with self.assertRaises(ValueError):
            benutzer_loeschen(self.conn, "chef")
        self.assertTrue(gibt_es_admin(self.conn))

    def test_einer_von_zwei_admins_kann_geloescht_werden(self):
        admin_einrichten(self.conn, "chef", "sicheres_passwort")
        benutzer_anlegen(self.conn, "chef2", "anderes_passwort", ist_admin=True)
        benutzer_loeschen(self.conn, "chef2")  # darf nicht werfen - "chef" bleibt Admin
        self.assertIsNone(pruefe_login(self.conn, "chef2", "anderes_passwort"))
        self.assertTrue(gibt_es_admin(self.conn))

    def test_login_ignoriert_gross_und_kleinschreibung_beim_benutzernamen(self):
        # Praxisfall: Der Benutzername wurde z. B. beim Anlegen als "Marco" gespeichert,
        # ein Mobilgerät schreibt beim späteren Anmelden aber automatisch den ersten
        # Buchstaben groß ("Autokapitalisierung") oder klein - der Login soll trotzdem
        # funktionieren, nur das Passwort bleibt GROSS-/kleinschreibungsempfindlich.
        admin_einrichten(self.conn, "Marco", "sicheres_passwort")
        self.assertEqual(
            _ohne_kennung(pruefe_login(self.conn, "marco", "sicheres_passwort")),
            {"benutzername": "Marco", "ist_admin": True},
        )
        self.assertEqual(
            _ohne_kennung(pruefe_login(self.conn, "MARCO", "sicheres_passwort")),
            {"benutzername": "Marco", "ist_admin": True},
        )
        self.assertIsNone(pruefe_login(self.conn, "Marco", "Sicheres_Passwort"))

    def test_gleichzeitiges_loeschen_beider_admins_laesst_mindestens_einen_uebrig(self):
        # QS-Review (19./20.09.): benutzer_loeschen() prüfte vorher "gibt es noch >1
        # Admin?" per einfachem COUNT(*) OHNE Sperre - zwei zeitgleiche Löschversuche
        # konnten beide denselben (noch nicht aktualisierten) Zählerstand sehen und am
        # Ende gemeinsam 0 statt mindestens 1 Administrator übrig lassen. Der Fix (SELECT
        # ... FOR UPDATE auf den Admin-Zeilen vor dem Zählen) wird hier mit zwei ECHTEN,
        # unabhängigen Verbindungen und einem threading.Barrier geprüft, das beide Threads
        # so gut wie gleichzeitig starten lässt - PostgreSQLs Zeilensperre serialisiert die
        # beiden Transaktionen dann so, dass der zweite Thread den bereits aktualisierten
        # Zählerstand sieht, statt den veralteten.
        import threading

        admin_einrichten(self.conn, "chef1", "sicheres_passwort")
        benutzer_anlegen(self.conn, "chef2", "anderes_passwort", ist_admin=True)

        start = threading.Barrier(2)
        ergebnisse: dict[str, str] = {}

        def loeschen(name: str, conn) -> None:
            start.wait(timeout=5)
            try:
                benutzer_loeschen(conn, name)
                ergebnisse[name] = "geloescht"
            except ValueError:
                ergebnisse[name] = "abgelehnt"
            finally:
                conn.close()

        conn_a = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        conn_b = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        t1 = threading.Thread(target=loeschen, args=("chef1", conn_a))
        t2 = threading.Thread(target=loeschen, args=("chef2", conn_b))
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        # Genau einer der beiden gleichzeitigen Versuche darf durchgekommen sein - NIEMALS
        # beide (das wäre der alte Bug: 0 Admins übrig, niemand kann sich mehr einloggen).
        self.assertEqual(sorted(ergebnisse.values()), ["abgelehnt", "geloescht"])
        self.assertEqual(
            [b["benutzername"] for b in liste_benutzer(self.conn) if b["ist_admin"]],
            ["chef1"] if ergebnisse["chef1"] == "abgelehnt" else ["chef2"],
        )


class TestTerminSyncPostgres(unittest.TestCase):
    """Prüft die dünnen, tatsächlich an PostgreSQL gebundenen Wrapper-Funktionen
    exportiere_termin_nach_postgres()/importiere_ergebnisse_aus_postgres() end-zu-Ende
    gegen einen echten Server (die eigentliche Kopierlogik dahinter ist bereits
    dialektunabhängig in TestTerminSync oben geprüft, siehe dortigen Klassen-Docstring)."""

    def setUp(self):
        if not _POSTGRES_TEST_DSN:
            self.skipTest(
                "SHS_TEST_POSTGRES_DSN nicht gesetzt - PostgreSQL-Tests übersprungen "
                "(z. B. lokal ohne laufenden Postgres-Server; läuft in der CI)"
            )
        if psycopg2 is None:
            self.skipTest("psycopg2 nicht installiert - PostgreSQL-Tests übersprungen")
        self.conn = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self._registry_leeren()

        fd, self.sqlite_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.sqlite_pfad)
        self.sqlite_conn = init_db(self.sqlite_pfad)

    def tearDown(self):
        if getattr(self, "sqlite_conn", None) is not None:
            self.sqlite_conn.close()
            if os.path.exists(self.sqlite_pfad):
                os.remove(self.sqlite_pfad)
        if getattr(self, "conn", None) is not None:
            self._registry_leeren()
            self.conn.close()

    def _registry_leeren(self):
        # Siehe ausführlicher Kommentar bei TestTerminverwaltungPostgres._registry_leeren
        # oben - "public." beim DELETE nicht weglassen.
        zeilen = self.conn.execute("SELECT schema_name FROM public.termin_registry").fetchall()
        for zeile in zeilen:
            self.conn.execute(f"DROP SCHEMA IF EXISTS {zeile['schema_name']} CASCADE")
        self.conn.execute("DELETE FROM public.termin_registry")
        self.conn.commit()

    def test_export_veroeffentlicht_termin(self):
        set_veranstaltung(self.sqlite_conn, verein="Testverein", datum="2026-09-19")
        add_teilnehmer(self.sqlite_conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))

        termin = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn)

        self.assertEqual(termin.verein, "Testverein")
        self.assertEqual(termin.anzahl_teilnehmer, 1)
        # Taucht danach in der Termin-Auswahl der Web-Oberfläche auf (kein Zugangscode
        # mehr - der Login läuft über die Benutzerkonten, siehe TestBenutzerkontenPostgres).
        self.assertIn(termin.schema_name, [t.schema_name for t in liste_termine_postgres(self.conn)])

    def test_export_und_import_end_zu_ende(self):
        teilnehmer_id = add_teilnehmer(self.sqlite_conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1,
        ))

        termin = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn)

        # "Am Prüfungstag": ein Richter trägt über die (hier simulierte) Web-Oberfläche
        # ein Ergebnis für den Teilnehmer mit Startnummer 1 ein.
        oeffne_termin_postgres(self.conn, termin.schema_name)
        postgres_teilnehmer = list_teilnehmer(self.conn)[0]
        eintragen_ergebnis(self.conn, postgres_teilnehmer["id"], "Trümmerfeld", 48, 28)

        bericht = importiere_ergebnisse_aus_postgres(self.conn, termin.schema_name, self.sqlite_conn)

        self.assertEqual(bericht.aktualisiert, 1)
        ergebnis = get_ergebnis(self.sqlite_conn, teilnehmer_id)
        self.assertEqual(ergebnis["suche_truemmerfeld"], 48)
        self.assertEqual(ergebnis["anzeige_truemmerfeld"], 28)

    def test_kennung_des_hochladens_steht_beim_termin(self):
        add_teilnehmer(self.sqlite_conn, NeuerTeilnehmer("A", "Anna", "Rex", "DK", 1, startnummer=1))
        mit = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn, "0a" * 32)
        ohne = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn)
        self.assertEqual([mit.upload_kennung, ohne.upload_kennung], ["0a" * 32, None])
        self.assertEqual({t.schema_name: t.upload_kennung for t in liste_termine_postgres(self.conn)},
                         {mit.schema_name: "0a" * 32, ohne.schema_name: None})

    def test_registry_einer_aelteren_version_bekommt_die_spalte(self):
        termin = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn)
        self.conn.execute("ALTER TABLE public.termin_registry DROP COLUMN upload_kennung")
        self.conn.commit()
        with closing(verbinde_postgres_server(_POSTGRES_TEST_DSN)) as neu:
            self.assertEqual([(t.schema_name, t.upload_kennung) for t in liste_termine_postgres(neu)], [(termin.schema_name, None)])

    def test_letzte_aenderung_zaehlt_nach_dem_veroeffentlichen(self):
        """Wie sync_termin.py: Der hochgeladene Stand wird zur Basis, mit den Datentypen von PostgreSQL."""
        ids = [add_teilnehmer(self.sqlite_conn, NeuerTeilnehmer(
            nachname=n, vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=i)) for i, n in enumerate("AB", start=1)]
        eintragen_ergebnis(self.sqlite_conn, ids[0], "Trümmerfeld", 40, 20)
        setze_notiz(self.sqlite_conn, ids[0], "Trümmerfeld", "vorher")
        termin = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn)
        db.basis_nach_export(self.sqlite_conn, self.conn, termin)
        kennung = db.termin_kennung(termin)
        self.assertEqual({k: len(z) for k, z in db.basis_lesen(self.sqlite_conn).items()}, {kennung: 2})
        self.assertEqual(db.uploads_lesen(self.sqlite_conn), [])
        bericht = importiere_ergebnisse_aus_postgres(self.conn, termin.schema_name, self.sqlite_conn)
        self.assertEqual((bericht.abschnitte(), bericht.unveraendert), ([], 2))
        self.assertTrue(db.basis_unberuehrt(db.basis_lesen(self.sqlite_conn)[kennung], ergebnisse_je_teilnehmer(self.conn).values()))
        setze_ergebnis_status(self.sqlite_conn, ids[0], True, False)
        setze_notiz(self.sqlite_conn, ids[0], "Trümmerfeld", "vom PC")
        web_ids = {t["nachname"]: t["id"] for t in list_teilnehmer(self.conn)}
        eintragen_ergebnis(self.conn, web_ids["A"], "Trümmerfeld", 47, 36)
        setze_ergebnis_status(self.conn, web_ids["B"], False, True)
        bericht = importiere_ergebnisse_aus_postgres(self.conn, termin.schema_name, self.sqlite_conn)
        a, b = (get_ergebnis(self.sqlite_conn, i) for i in ids)
        self.assertEqual((a["suche_truemmerfeld"], a["disqualifiziert"], a["notiz_truemmerfeld"], b["abbruch"]), (47, 1, "vom PC", 1))
        self.assertEqual((len(bericht.bleibt), bericht.beide_geaendert), (2, []))

    def test_geprueftes_loeschen_mit_richter_dazwischen(self):
        """Zweite Verbindung als Richter: gespeichert vor der Prüfung, mitten im Speichern, danach nichts mehr."""
        add_teilnehmer(self.sqlite_conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=1, startnummer=1))
        schema = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn).schema_name
        bleibt = exportiere_termin_nach_postgres(self.sqlite_conn, self.conn).schema_name
        richter = verbinde_postgres_server(_POSTGRES_TEST_DSN)
        self.addCleanup(richter.close)
        oeffne_termin_postgres(richter, schema)
        tid = list_teilnehmer(richter)[0]["id"]
        richter.commit()

        def stand(conn):
            return repr(sorted((k, sorted(v.items(), key=str)) for k, v in ergebnisse_je_teilnehmer(conn).items()))

        oeffne_termin_postgres(self.conn, schema)
        self.conn.commit()
        lesestand_festhalten(self.conn)
        geholt = stand(self.conn)
        eintragen_ergebnis(richter, tid, "Trümmerfeld", 40, 20)
        self.assertEqual(stand(self.conn), geholt)  # der festgehaltene Stand ändert sich beim Lesen nicht
        self.assertEqual(loesche_termin_wenn_unveraendert(self.conn, schema, geholt, stand), "geaendert")
        oeffne_termin_postgres(self.conn, schema)
        self.conn.commit()
        geholt = stand(self.conn)
        eintragen_ergebnis(richter, tid, "Trümmerfeld", 47, 36, commit=False)
        self.assertEqual(loesche_termin_wenn_unveraendert(self.conn, schema, geholt, stand), "belegt")
        richter.commit()  # der Richter kommt durch
        self.assertEqual(get_ergebnis(richter, tid)["suche_truemmerfeld"], 47)
        richter.commit()
        self.assertEqual(loesche_termin_wenn_unveraendert(self.conn, schema, geholt, stand), "geaendert")
        oeffne_termin_postgres(self.conn, schema)
        self.conn.commit()
        geholt = stand(self.conn)
        self.assertEqual(loesche_termin_wenn_unveraendert(self.conn, schema, geholt, stand), "geloescht")
        self.assertEqual([t.schema_name for t in liste_termine_postgres(self.conn)], [bleibt])
        self.assertEqual(loesche_termin_wenn_unveraendert(self.conn, schema, geholt, stand), "weg")


class TestGeprueftesLoeschen(unittest.TestCase):
    """loesche_termin_wenn_unveraendert ohne PostgreSQL: Reihenfolge der Anweisungen, kein commit() zwischen Sperre und
    Löschen, bei jedem Fehler rollback()."""

    class _Verbindung:
        def __init__(self, fehler_bei=None, code=None, registriert=True):
            self.ablauf, self.fehler_bei, self.code, self.registriert = [], fehler_bei, code, registriert

        def execute(self, sql, params=()):
            self.ablauf.append(sql)
            if self.fehler_bei and self.fehler_bei in sql:
                fehler = RuntimeError("Datenbankfehler")
                fehler.pgcode = self.code
                raise fehler
            zeilen = [{"schema_name": "termin_3"}] if self.registriert and "termin_registry" in sql else []
            return type("Cursor", (), {"fetchall": lambda _s: zeilen, "fetchone": lambda _s: zeilen[0] if zeilen else None})()

        def commit(self):
            self.ablauf.append("COMMIT")

        def rollback(self):
            self.ablauf.append("ROLLBACK")

    def _loeschen(self, conn, stand="a"):
        return loesche_termin_wenn_unveraendert(conn, "termin_3", "a", lambda c: c.ablauf.append("PRÜFEN") or stand)

    def test_eine_transaktion(self):
        conn = self._Verbindung()
        self.assertEqual(self._loeschen(conn), "geloescht")
        ablauf = conn.ablauf
        stellen = [next(i for i, z in enumerate(ablauf) if teil in z.replace("READ COMMITTED", "")) for teil in (
            "ROLLBACK", "FOR UPDATE", "ACCESS EXCLUSIVE", "PRÜFEN", "DELETE FROM termin_registry", "DROP SCHEMA", "COMMIT")]
        self.assertEqual(stellen, sorted(stellen))
        self.assertEqual((ablauf.count("COMMIT"), ablauf.count("ROLLBACK"), ablauf[-1]), (1, 1, "COMMIT"))
        self.assertEqual(ablauf[:2], ["ROLLBACK", "SET TRANSACTION ISOLATION LEVEL READ COMMITTED"])  # nur zu Beginn erlaubt

    def test_nichts_geloescht(self):
        for conn, stand, erwartet in (
                (self._Verbindung(), "b", "geaendert"), (self._Verbindung(registriert=False), "a", "weg"),
                (self._Verbindung("LOCK TABLE", "55P03"), "a", "belegt"), (self._Verbindung("DROP SCHEMA", "40P01"), "a", "belegt"),
                (self._Verbindung("DROP SCHEMA", "XX000"), "a", RuntimeError)):
            with self.subTest(erwartet=erwartet, bei=conn.fehler_bei):
                if erwartet is RuntimeError:
                    self.assertRaises(RuntimeError, self._loeschen, conn, stand)
                else:
                    self.assertEqual(self._loeschen(conn, stand), erwartet)
                self.assertNotIn("COMMIT", conn.ablauf)
                self.assertEqual(conn.ablauf[-1], "ROLLBACK")

    def test_nur_termin_schemas(self):
        self.assertRaises(ValueError, loesche_termin_wenn_unveraendert, self._Verbindung(), "public", "a", lambda c: "a")


class TestDemoDaten(unittest.TestCase):
    """Die erfundenen Daten der Demoprüfung (demo_daten.py) müssen zur Datenschicht passen
    und genau die Wertnoten ergeben, die die Erklärtexte in desktop_demo.py beschreiben."""

    def setUp(self):
        import demo_daten

        self.demo = demo_daten
        self.tmp = tempfile.TemporaryDirectory()
        import datetime

        self._termin_anlegen(datetime.date(2026, 12, 31))

    def _termin_anlegen(self, datum):
        """Demo-Termin wie in der geführten Demo: bis 2026 die bisherigen Daten, ab 2027 (oder bei
        „Neue PO vorführen“) zusätzlich die Fälle der neuen PO (Marco 16.12.2026)."""
        if getattr(self, "conn", None) is not None:
            self.conn.close()
        demo_daten = self.demo
        self.neue_po = datum.year >= 2027
        self.teilnehmer = demo_daten.teilnehmer(self.neue_po)
        self.conn = init_db(os.path.join(self.tmp.name, f"demo-{datum.isoformat()}.sqlite"))
        set_veranstaltung(self.conn, **demo_daten.veranstaltung(datum))
        self.ids = {}
        for eintrag in self.teilnehmer:  # erst alle Meldungen, wie in der Demo (PO3 braucht den zweiten Start)
            self.ids[demo_daten.schluessel(eintrag)] = add_teilnehmer(self.conn, NeuerTeilnehmer(**eintrag["daten"]))
        for eintrag in self.teilnehmer:
            tid = self.ids[demo_daten.schluessel(eintrag)]
            for disziplin, (suche, anzeige) in eintrag.get("ergebnis", {}).items():
                eintragen_ergebnis(self.conn, tid, disziplin, suche, anzeige)
            if eintrag.get("status") == "dq":
                setze_ergebnis_status(self.conn, tid, True, False, dq_grund=eintrag.get("grund"))
            elif eintrag.get("status") == "abbruch":
                setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund=eintrag.get("grund"))
            demo_daten.online_bogen_angaben_setzen(self.conn, eintrag, tid)  # B20/B21: gültig je LK
        self.vergabe = fehlende_startnummern_vergeben(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_jede_pruefung_ist_angeboten_und_alle_bekommen_eine_startnummer(self):
        from db import angebotene_pruefungen, get_veranstaltung, pruefungs_kuerzel

        angeboten = {p.kuerzel for p in angebotene_pruefungen(get_veranstaltung(self.conn))}
        for t in list_teilnehmer(self.conn):
            self.assertIn(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]), angeboten)
        self.assertEqual(len(self.vergabe.vergeben), len(self.demo.TEILNEHMER))
        self.assertEqual(self.vergabe.ohne_bereich, [])
        self.assertEqual(self.vergabe.bereich_voll, [])

    def test_neue_po_jede_pruefung_ist_angeboten_und_alle_bekommen_eine_startnummer(self):
        from db import angebotene_pruefungen, get_veranstaltung, pruefungs_kuerzel

        self._termin_anlegen(self.demo.NEUE_PO_DATUM)
        angeboten = {p.kuerzel for p in angebotene_pruefungen(get_veranstaltung(self.conn))}
        self.assertIn("ED3-Behältnisstrecke", angeboten)
        for t in list_teilnehmer(self.conn):
            self.assertIn(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]), angeboten)
        self.assertEqual(len(self.vergabe.vergeben), len(self.demo.teilnehmer(True)))
        self.assertEqual((self.vergabe.ohne_bereich, self.vergabe.bereich_voll), ([], []))
        self.assertTrue(all(bis - von + 1 == 20 for von, bis in self.demo.pruefungen(True).values()))
        # Die bisherige Demo bleibt unverändert (zwei Einzeldisziplinen wären dort nicht erlaubt).
        self.assertEqual(self.demo.teilnehmer(False), self.demo.TEILNEHMER)
        self.assertEqual(self.demo.pruefungen(False), self.demo.PRUEFUNGEN)

    def test_neue_po_faelle(self):
        """Marco 16.12.2026: Die Demo nach der neuen PO zeigt PO1 (Suchpunkte, geteilter Platz),
        PO2/PO3 (Hund in zwei ED, DQ für beide Starts), PO4 (Abbruch mit Teilbewertung) und PO6."""
        from db import hunde_in_mehreren_pruefungen

        self.assertEqual(self.demo.NEUE_PO_DATUM.weekday(), 5)  # Samstag - kein Freitag-Hinweis
        self._termin_anlegen(self.demo.NEUE_PO_DATUM)
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(ausstehend, [])
        je_id = {int(t.id): t for t in fertig}
        noten = {name: je_id[tid].wertnote.abkuerzung for name, tid in self.ids.items()}
        self.assertEqual(noten, {
            "Albers": "V", "Brandt": "V", "Claasen": "G", "Dietrich": "SG", "Ehlers": "nB",
            "Fischer": "DISQ", "Fischer Fiete": "DISQ", "Gerdes": "SG", "Hansen": "G", "Iversen Trümmerfeld": "DISQ",
            "Iversen Flächensuche": "DISQ", "Jansen": "SG", "Kramer": "SG", "Lorenz": "ABBR",
        })
        platz = {name: je_id[tid].platzierung for name, tid in self.ids.items()}
        self.assertEqual((platz["Albers"], platz["Brandt"]), (1, 2))  # Suchpunkte 58 zu 57
        self.assertEqual((platz["Dietrich"], platz["Jansen"]), (1, 1))  # geteilter Platz
        self.assertTrue(all(t.stechen is None for t in fertig))
        # Ida zählt als ein Hund in zwei erlaubten Einzeldisziplinen.
        self.assertEqual(hunde_in_mehreren_pruefungen(list_teilnehmer(self.conn), True), [])
        # Teilbewertung: die Punkte bis zum Abbruch bleiben (50 + 33 + 28 + 15).
        lorenz = je_id[self.ids["Lorenz"]]
        self.assertEqual(lorenz.wertnote.punkte, 126)
        self.assertFalse(lorenz.bestanden)

    def test_punkte_liegen_in_den_grenzen(self):
        from shs_core import ANZEIGE_MAX, SUCHE_MAX

        for eintrag in self.demo.teilnehmer(True):
            for suche, anzeige in eintrag.get("ergebnis", {}).values():
                self.assertTrue(0 <= suche <= SUCHE_MAX and 0 <= anzeige <= ANZEIGE_MAX)

    def _datum_setzen(self, datum):
        import datetime

        from db import set_veranstaltung

        set_veranstaltung(self.conn, **self.demo.veranstaltung(datetime.date.fromisoformat(datum)))

    def test_wertnoten_und_genau_ein_stechen(self):
        # Fest vor dem Stichtag der neuen PO (PO1), sonst hinge der Test am heutigen Datum.
        self._datum_setzen("2026-12-31")
        fertig, ausstehend = berechne_auswertung(self.conn)
        self.assertEqual(ausstehend, [])
        noten = {t.name.split(",")[0]: t.wertnote.abkuerzung for t in fertig}
        self.assertEqual(noten, {
            "Albers": "V", "Brandt": "V", "Claasen": "G", "Dietrich": "SG", "Ehlers": "nB",
            "Fischer": "DISQ", "Gerdes": "SG", "Hansen": "G",
        })
        offen = sorted(t.name.split(",")[0] for t in fertig if t.stechen == "offen")
        self.assertEqual(offen, ["Albers", "Brandt"])
        self.assertIn(self.demo.STECHEN_SIEGER, offen)

    def test_ab_neuer_po_kein_stechen(self):
        """PO1 (PO_01012027.md): Veranstaltung ab 01.01.2027 -> kein Stechen; bei je 96 Punkten
        entscheidet die Suche (Albers 58, Brandt 57). Ein früher gespeicherter Sieger zählt nicht."""
        from db import setze_stechen_sieger, stechen_gilt_fuer_veranstaltung

        albers, brandt = self.ids["Albers"], self.ids["Brandt"]
        setze_stechen_sieger(self.conn, brandt, [albers, brandt])
        self._datum_setzen("2026-12-31")
        self.assertTrue(stechen_gilt_fuer_veranstaltung(self.conn))
        fertig = {t.name.split(",")[0]: t for t in berechne_auswertung(self.conn)[0]}
        self.assertEqual((fertig["Albers"].platzierung, fertig["Brandt"].platzierung), (2, 1))

        self._datum_setzen("2027-01-01")
        self.assertFalse(stechen_gilt_fuer_veranstaltung(self.conn))
        fertig = {t.name.split(",")[0]: t for t in berechne_auswertung(self.conn)[0]}
        self.assertEqual(
            [(fertig[n].platzierung, fertig[n].stechen, fertig[n].suchpunkte) for n in ("Albers", "Brandt")],
            [(1, None, 58), (2, None, 57)],
        )
        # Die Spalte bleibt erhalten: zurück vor den Stichtag gilt der Sieger wieder.
        self._datum_setzen("2026-12-31")
        fertig = {t.name.split(",")[0]: t for t in berechne_auswertung(self.conn)[0]}
        self.assertEqual(fertig["Brandt"].stechen, "gewonnen")

    def test_stechen_gilt_ohne_veranstaltung(self):
        from db import stechen_gilt_fuer_veranstaltung

        self.conn.execute("DELETE FROM veranstaltung")
        self.assertTrue(stechen_gilt_fuer_veranstaltung(self.conn))

    def test_stechen_gilt_bei_unlesbarem_datum(self):
        # Verifikation PO1, Punkt 4: ein unlesbares Datum zählt wie keines -> weiter Stechen,
        # auch wenn es nach 2027 aussieht.
        from db import stechen_gilt_fuer_veranstaltung

        self.conn.execute("UPDATE veranstaltung SET datum = '31.02.2027' WHERE id = 1")
        self.assertTrue(stechen_gilt_fuer_veranstaltung(self.conn))

    def test_anmerkungen_zeigen_nur_die_fehlende_chip_nummer(self):
        """Die Erklärung zu Schritt 4 kündigt nur Hansens fehlende Chip-Nr. an - sonst darf
        die Spalte „Anmerkungen“ nichts zeigen (Verifikation 04.10.2026, Befund 1)."""
        from db import teilnehmer_fehlende_pflichtangaben, teilnehmer_gegenstand_hinweis

        for t in list_teilnehmer(self.conn):
            self.assertIsNone(teilnehmer_gegenstand_hinweis(t), t["nachname"])
            fehlend = teilnehmer_fehlende_pflichtangaben(t)
            if t["nachname"] == "Hansen":
                self.assertEqual(len(fehlend), 1)
                self.assertIn("Chip", fehlend[0])
            else:
                self.assertEqual(fehlend, [], t["nachname"])

    def test_chip_nummer_fehlt_nur_beim_hinweis_teilnehmer_und_ist_fiktiv(self):
        ohne_chip = [t["daten"]["nachname"] for t in self.demo.TEILNEHMER if not t["daten"].get("chip_nr")]
        self.assertEqual(ohne_chip, ["Hansen"])
        for eintrag in self.demo.TEILNEHMER:
            chip = eintrag["daten"].get("chip_nr")
            if chip:
                self.assertTrue(chip.startswith("999"))


class TestNeuePoAuswertungGezielt(unittest.TestCase):
    """Gezielte Tests zur neuen PO in db_ergebnisse (Testlücken aus einer Mutationsprüfung, 15.12.2026):
    Stechen nur nach der bisherigen PO, Gleichstand nach Suchpunkten, PO3 für alle Starts desselben Hundes
    (auch mit „keine Teilnahme“), Prüfungsdatum in Altformen, Einträge bei DQ/Abbruch ohne Grund und die Anzeige ergebnis_wert_text. Läuft per
    TestNeuePoAuswertungGezieltPostgres auch gegen PostgreSQL."""

    def setUp(self):
        fd, self.pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.pfad)
        self.conn = init_db(self.pfad)

    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.pfad):
            os.remove(self.pfad)

    def _start(self, nr, nachname="Muster", vorname="Ina", hund="Rex", art="ED", disziplin="Trümmerfeld", chip_nr=None):
        return add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, art=art, stufe=1,
            disziplin=disziplin if art == "ED" else None, startnummer=nr, chip_nr=chip_nr))

    def _auswertung(self):
        return {e.id: e for e in berechne_auswertung(self.conn)[0]}

    def test_stechen_nur_nach_bisheriger_po_sonst_suchpunkte(self):
        """PO1: Bis 31.12.2026 (und ohne Veranstaltung) entscheidet der gespeicherte Stechen-Sieger,
        ab 01.01.2027 die höhere Suchleistung; der Stechen-Sieger wird dann ignoriert."""
        from db import setze_stechen_sieger

        a, b = self._start(1, nachname="Alt", hund="Ali"), self._start(2, nachname="Berg", hund="Bo")
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", 60, 25)  # 85, Suche 60
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", 55, 30)  # 85, Suche 55
        setze_stechen_sieger(self.conn, b, [a, b])

        for datum in (None, "2026-12-31"):
            if datum:
                set_veranstaltung(self.conn, verein="Testverein", datum=datum)
            with self.subTest(datum=datum):
                je_id = self._auswertung()
                self.assertEqual((je_id[str(b)].platzierung, je_id[str(b)].stechen), (1, "gewonnen"))
                self.assertEqual(je_id[str(a)].platzierung, 2)

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        je_id = self._auswertung()
        self.assertEqual((je_id[str(a)].platzierung, je_id[str(b)].platzierung), (1, 2))
        self.assertEqual((je_id[str(a)].suchpunkte, je_id[str(b)].suchpunkte), (60, 55))
        self.assertNotEqual(je_id[str(b)].stechen, "gewonnen")

    def test_stechen_gilt_fuer_veranstaltung_nach_datum(self):
        from db_ergebnisse import stechen_gilt_fuer_veranstaltung

        self.assertTrue(stechen_gilt_fuer_veranstaltung(self.conn))  # ohne Veranstaltung
        set_veranstaltung(self.conn, verein="Testverein", datum="2026-12-31")
        self.assertTrue(stechen_gilt_fuer_veranstaltung(self.conn))
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        self.assertFalse(stechen_gilt_fuer_veranstaltung(self.conn))

    def test_suchpunkte_ed_dk_und_teilbewertung(self):
        """_suchpunkte: ED die eine Suchleistung, DK die Summe der drei; leere Felder zählen 0."""
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        ed = self._start(1, nachname="Ed", hund="Ed")
        dk = self._start(2, nachname="Dk", hund="Dk", art="DK")
        abbruch_dk = self._start(3, nachname="Ab", hund="Ab", art="DK")
        dq_ed = self._start(4, nachname="Dq", hund="Dq")
        eintragen_ergebnis(self.conn, ed, "Trümmerfeld", 50, 30)
        for disziplin, suche in (("Trümmerfeld", 50), ("Flächensuche", 55), ("Behältnisstrecke", 60)):
            eintragen_ergebnis(self.conn, dk, disziplin, suche, 30)
        eintragen_ergebnis(self.conn, abbruch_dk, "Trümmerfeld", 40, 10)
        setze_ergebnis_status(self.conn, abbruch_dk, False, True)
        setze_ergebnis_status(self.conn, dq_ed, True, False)
        je_id = self._auswertung()
        self.assertEqual(je_id[str(ed)].suchpunkte, 50)
        self.assertEqual(je_id[str(dk)].suchpunkte, 165)
        self.assertEqual((je_id[str(abbruch_dk)].suchpunkte, je_id[str(abbruch_dk)].gesamtpunkte), (40, 50))
        self.assertEqual(je_id[str(dq_ed)].suchpunkte, 0)

    def test_dq_und_abbruch_ohne_grund(self):
        """DQ ohne Grund: „Disqualifiziert“ mit 0 Punkten (auch mit eingetragenen Punkten), in beiden POs;
        Abbruch ohne Grund nach der bisherigen PO: „Abbruch“ mit 0 Punkten."""
        from shs_core import ABBRUCH_TEXT, DISQUALIFIZIERT_TEXT

        dq, ab = self._start(1, nachname="Dq", hund="Dq"), self._start(2, nachname="Ab", hund="Ab")
        for tid in (dq, ab):
            eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        setze_ergebnis_status(self.conn, dq, True, False)
        setze_ergebnis_status(self.conn, ab, False, True)
        for datum in ("2026-12-31", "2027-01-01"):
            set_veranstaltung(self.conn, verein="Testverein", datum=datum)
            with self.subTest(datum=datum):
                e = self._auswertung()[str(dq)]
                self.assertEqual((e.wertnote.notentext, e.wertnote.punkte, e.wertnote.teilbewertung),
                                 (DISQUALIFIZIERT_TEXT, 0, False))
        set_veranstaltung(self.conn, verein="Testverein", datum="2026-12-31")
        e = self._auswertung()[str(ab)]
        self.assertEqual((e.wertnote.notentext, e.wertnote.punkte, e.wertnote.teilbewertung), (ABBRUCH_TEXT, 0, False))

    def test_po3_trifft_auch_starts_mit_keine_teilnahme(self):
        """PO3 (Funktionstest 12/2026, N2): Die DQ gilt für alle Starts des Hundes, auch für einen mit „keine
        Teilnahme“ (sonst startet er nach dem Zurückholen ohne DQ), mit demselben Grund. Die Liste der
        teilnehmenden weiteren Starts (Vorgabe von weitere_starts_des_hundes) bleibt ohne ihn."""
        from db_ergebnisse import weitere_starts_des_hundes

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        erster = self._start(1, disziplin="Trümmerfeld")
        zweiter = self._start(2, disziplin="Flächensuche")
        nicht_da = self._start(3, disziplin="Behältnisstrecke")
        setze_keine_teilnahme(self.conn, nicht_da, True)
        self.assertEqual(weitere_starts_des_hundes(self.conn, erster), [zweiter])
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False, dq_grund="fehlverhalten_hf"),
                         [zweiter, nicht_da])
        for tid in (zweiter, nicht_da):
            with self.subTest(tid=tid):
                ergebnis = get_ergebnis(self.conn, tid)
                self.assertEqual((ergebnis["disqualifiziert"], ergebnis["dq_grund"]), (1, "fehlverhalten_hf"))
        setze_keine_teilnahme(self.conn, nicht_da, False)
        self.assertEqual(get_ergebnis(self.conn, nicht_da)["disqualifiziert"], 1)

    def test_po3_start_mit_keine_teilnahme_aendert_die_zuordnung_nicht(self):
        """N2-Weitergabe: Ein zurückgezogener Start mit anderem Chip darf einen teilnehmenden Start ohne Chip nicht
        mehrdeutig machen; die DQ geht weiter wie ohne ihn auf den Start ohne Chip, nicht auf den fremden Chip."""
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        chip_a = self._start(1, chip_nr="9990000000001")
        ohne_chip = self._start(2, disziplin="Flächensuche")
        chip_b = self._start(3, disziplin="Behältnisstrecke", chip_nr="9990000000002")
        setze_keine_teilnahme(self.conn, chip_b, True)
        self.assertEqual(setze_ergebnis_status(self.conn, chip_a, True, False), [ohne_chip])
        for tid, erwartet in ((ohne_chip, 1), (chip_b, 0)):
            with self.subTest(tid=tid):
                self.assertEqual(get_ergebnis(self.conn, tid)["disqualifiziert"], erwartet)

    def test_pruefungsdatum_in_altformen(self):
        """Funktionstest 12/2026, N1: Versionen bis 1.0.28 speicherten das Datum wie eingetippt. Diese Formen
        entscheiden die PO wie das normalisierte Datum; bleibt es unlesbar, meldet pruefungsdatum_unlesbar das."""
        import datetime

        from db_ergebnisse import ist_jugendlicher, neue_po_gilt_fuer_veranstaltung, pruefungsdatum_unlesbar
        from db_stamm import hund_alter_in_monaten, lies_pruefungsdatum

        self.assertFalse(pruefungsdatum_unlesbar(self.conn))  # ohne Veranstaltung
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        self.assertFalse(pruefungsdatum_unlesbar(self.conn))
        for roh, neue_po in (("2027-1-1", True), ("01.01.27", True), ("1.1.2027", True), ("2027/01/01", True),
                             ("2027-01-01T00:00", True), (" 2027-01-01 ", True), ("01.01.2027", True),
                             ("1.1.27", True), ("2027.1.1", True), ("31.12.26", False), ("2026-12-31", False)):
            self.conn.execute("UPDATE veranstaltung SET datum = ?", (roh,))
            self.conn.commit()
            with self.subTest(roh=roh):
                self.assertEqual(neue_po_gilt_fuer_veranstaltung(self.conn), neue_po)
                self.assertFalse(pruefungsdatum_unlesbar(self.conn))
        self.assertEqual(lies_pruefungsdatum("01.01.27"), datetime.date(2027, 1, 1))
        # Auch Alter von Hund und Hundeführer am Prüfungstag lesen das Prüfungsdatum so.
        self.assertEqual(hund_alter_in_monaten("2025-01-01", "01.01.27"), 24)
        self.assertTrue(ist_jugendlicher("2010-01-02", "2027-1-1"))
        for unlesbar in ("31.02.2027", "kein Datum", "2027-13-01", "1.1.", "01/01/2027"):
            self.conn.execute("UPDATE veranstaltung SET datum = ?", (unlesbar,))
            self.conn.commit()
            with self.subTest(unlesbar=unlesbar):
                self.assertIsNone(lies_pruefungsdatum(unlesbar))
                self.assertFalse(neue_po_gilt_fuer_veranstaltung(self.conn))
                self.assertTrue(pruefungsdatum_unlesbar(self.conn))
        for leer in ("", "  "):
            self.conn.execute("UPDATE veranstaltung SET datum = ?", (leer,))
            self.conn.commit()
            with self.subTest(leer=leer):
                self.assertFalse(pruefungsdatum_unlesbar(self.conn))

    def test_po3_ohne_rufname_keine_uebertragung(self):
        """PO3: Ohne Rufname ist der Hund nicht erkennbar - nichts wird übertragen, auch nicht auf andere
        Starts derselben Person ohne Rufname."""
        from db_ergebnisse import weitere_starts_des_hundes

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        erster = self._start(1, hund="", disziplin="Trümmerfeld")
        zweiter = self._start(2, hund="", disziplin="Flächensuche")
        mit_hund = self._start(3, hund="Rex", disziplin="Flächensuche")
        self.assertEqual(weitere_starts_des_hundes(self.conn, erster), [])
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False), [])
        for tid in (zweiter, mit_hund):
            self.assertEqual(get_ergebnis(self.conn, tid)["disqualifiziert"], 0)
        # Der eigene Start steht nie in der Liste.
        dritter = self._start(4, hund="Rex", disziplin="Behältnisstrecke")
        self.assertEqual(weitere_starts_des_hundes(self.conn, mit_hund), [dritter])

    def test_po3_gleicher_hund_nach_kennzeichnung(self):
        """PO3 mit Kennzeichnung (Marco 15.12.2026): Gleicher Chip trotz anderer Schreibweise (auch ohne Rufname)
        überträgt die DQ; Chip nur bei einem Start (oder ein Platzhalter unter 8 Ziffern): Hundeführer + Rufname
        entscheiden."""
        from db_ergebnisse import weitere_starts_des_hundes

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        erster = self._start(1, nachname="Muster", hund="Rex", chip_nr="999 000 000 0001")
        gleicher_chip = self._start(2, nachname="Mustermann", hund="Rexi", disziplin="Flächensuche",
                                    chip_nr="999-000-000-0001")
        ohne_rufname = self._start(3, nachname="Muster", hund="", disziplin="Behältnisstrecke",
                                   chip_nr="9990000000001")
        ohne_chip = self._start(4, nachname="muster", hund="REX", disziplin="Behältnisstrecke")
        platzhalter = self._start(5, nachname="Muster", hund="Rex", disziplin="Flächensuche", chip_nr="folgt")
        ohne_chip_fremd = self._start(6, nachname="Muster", hund="Bea", disziplin="Behältnisstrecke")
        fremd_platzhalter = self._start(7, nachname="Anders", hund="Ulk", chip_nr="folgt")
        erwartet_weitere = [gleicher_chip, ohne_rufname, ohne_chip, platzhalter]
        self.assertEqual(weitere_starts_des_hundes(self.conn, erster), erwartet_weitere)
        # Auch vom Start ohne Rufname aus erkennt der Chip den Hund.
        self.assertEqual(weitere_starts_des_hundes(self.conn, ohne_rufname),
                         [erster, gleicher_chip, ohne_chip, platzhalter])
        self.assertEqual(sorted(setze_ergebnis_status(self.conn, erster, True, False)), sorted(erwartet_weitere))
        for tid, erwartet in ((gleicher_chip, 1), (ohne_rufname, 1), (ohne_chip, 1), (platzhalter, 1),
                              (ohne_chip_fremd, 0), (fremd_platzhalter, 0)):
            with self.subTest(tid=tid):
                self.assertEqual(get_ergebnis(self.conn, tid)["disqualifiziert"], erwartet)

    def test_po3_verschiedener_chip_und_nicht_eindeutig(self):
        """PO3 (Marco 15./16.12.2026): Verschiedener Chip bei gleichem Hundeführer + Rufname = zwei Hunde. Passt ein
        Start ohne Chip zu beiden, ist er nicht eindeutig: wie bei PO2 wird von ihm aus und auf ihn nichts
        automatisch übertragen."""
        from db_ergebnisse import weitere_starts_des_hundes

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        chip_1 = self._start(1, chip_nr="9990000000001")
        chip_2 = self._start(2, disziplin="Flächensuche", chip_nr="9990000000002")
        ohne_chip = self._start(3, disziplin="Behältnisstrecke")
        for tid in (chip_1, chip_2, ohne_chip):
            with self.subTest(tid=tid):
                self.assertEqual(weitere_starts_des_hundes(self.conn, tid), [])
        self.assertEqual(setze_ergebnis_status(self.conn, ohne_chip, True, False), [])
        self.assertEqual(setze_ergebnis_status(self.conn, chip_1, True, False), [])
        self.assertEqual(get_ergebnis(self.conn, chip_2)["disqualifiziert"], 0)

    def test_po3_zwei_starts_ohne_chip_neben_zwei_chip_hunden(self):
        """Marco 16.12.2026: Zwei Starts ohne Chip mit gleichem Hundeführer + Rufname bleiben derselbe Hund, auch
        wenn es daneben zwei Hunde mit Chip unter diesem Namen gibt. Die DQ des einen geht auf den anderen, nicht
        auf die Chip-Hunde."""
        from db_ergebnisse import weitere_starts_des_hundes

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        chip_1 = self._start(1, chip_nr="9990000000001")
        chip_2 = self._start(2, disziplin="Flächensuche", chip_nr="9990000000002")
        ohne_chip_1 = self._start(3, disziplin="Behältnisstrecke")
        ohne_chip_2 = self._start(4, disziplin="Flächensuche")
        self.assertEqual(weitere_starts_des_hundes(self.conn, ohne_chip_1), [ohne_chip_2])
        self.assertEqual(weitere_starts_des_hundes(self.conn, chip_1), [])
        self.assertEqual(setze_ergebnis_status(self.conn, ohne_chip_1, True, False), [ohne_chip_2])
        for tid, erwartet in ((ohne_chip_2, 1), (chip_1, 0), (chip_2, 0)):
            with self.subTest(tid=tid):
                self.assertEqual(get_ergebnis(self.conn, tid)["disqualifiziert"], erwartet)

    def test_l2_gezielte_suche_gleich_wie_gruppieren_ueber_alle(self):
        """L2 (Lasttest 12/2026, Marco 16.12.2026): weitere_starts_des_hundes gruppiert nur noch die über
        Kennzeichnung oder Hundeführer + Rufname verbundenen Meldungen. Zufällige Termine mit wenigen Namen und
        Chips (Schreibweisen, Täto, Platzhalter, fehlender Rufname, „keine Teilnahme“, mehrdeutige Starts ohne
        Chip) ergeben für jeden Start genau das Ergebnis der bisherigen Berechnung über alle Meldungen."""
        import random

        from db_ergebnisse import weitere_starts_des_hundes
        from db_stamm import hunde_gruppieren, list_teilnehmer, setze_keine_teilnahme

        def bisher(tid, nur_teilnehmende):  # die Berechnung vor L2, unverändert
            def gruppe_von(meldungen):
                for gruppe in hunde_gruppieren(meldungen):
                    if any(t["id"] == tid for t in gruppe):
                        return [t["id"] for t in gruppe if t["id"] != tid]
                return []

            teilnehmende = gruppe_von(list_teilnehmer(self.conn, nur_teilnehmende=True))
            if nur_teilnehmende:
                return teilnehmende
            alle = list_teilnehmer(self.conn)
            zurueckgezogen = {t["id"] for t in alle if t.get("keine_teilnahme")}
            if tid in zurueckgezogen:
                return gruppe_von(alle)
            dazu = {t for t in gruppe_von(alle) if t in zurueckgezogen}
            return [t["id"] for t in alle if t["id"] in dazu or t["id"] in teilnehmende]

        set_veranstaltung(self.conn, verein="Testverein", datum="2027-03-06")
        chips = [None, None, "0", "folgt", "276098100000001", "276 098 100 000 001", "276-098-100-000-002",
                 "Täto ABC123456", "Tätowier-Nr. abc 123456", "999000000000003"]
        namen = [("Muster", "Ina", "Rex"), ("muster", " Ina ", "REX"), ("Muster", "Ina", "Luna"),
                 ("Berg", "Tom", "Rex"), ("Berg", "Tom", "")]
        zufall = random.Random(20261216)
        geprueft = 0
        for durchlauf in range(8):
            self.conn.execute("DELETE FROM ergebnisse")
            self.conn.execute("DELETE FROM teilnehmer")
            self.conn.commit()
            ids = []
            for nr in range(1, 13):
                nachname, vorname, hund = zufall.choice(namen)
                tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                    nachname=nachname, vorname=vorname, rufname_hund=hund, art="ED", stufe=1,
                    disziplin=zufall.choice(["Trümmerfeld", "Flächensuche", "Behältnisstrecke"]),
                    startnummer=zufall.choice([nr, None]), chip_nr=zufall.choice(chips)))
                if zufall.random() < 0.25:
                    setze_keine_teilnahme(self.conn, tid, True)
                ids.append(tid)
            for tid in ids:
                for nur_teilnehmende in (True, False):
                    with self.subTest(durchlauf=durchlauf, tid=tid, nur_teilnehmende=nur_teilnehmende):
                        # Sortiert wird wie bisher nach Startnummer und Name; bei gleichen Werten bestimmt die
                        # Datenbank die Reihenfolge (PostgreSQL nicht fest), deshalb als Menge verglichen.
                        neu, alt = weitere_starts_des_hundes(self.conn, tid, nur_teilnehmende), bisher(tid, nur_teilnehmende)
                        self.assertEqual(sorted(neu), sorted(alt))
                        self.assertEqual(len(neu), len(set(neu)))
                        geprueft += bool(bisher(tid, nur_teilnehmende))
        self.assertGreater(geprueft, 40)  # genug Fälle mit weiteren Starts

    def test_ergebnis_wert_text(self):
        from db_ergebnisse import ERGEBNIS_WERTE, ergebnis_wert_text

        for schluessel in ("notiz:Trümmerfeld", "skizze:Behältnisstrecke", "skizze:Trümmerfeld", "Trümmerfeld",
                           "abbruch", "dq_grund", "disqualifiziert", "stechen_sieger"):
            self.assertIn(schluessel, ERGEBNIS_WERTE)
        faelle = [
            ("abbruch", None, "–"),
            ("notiz:Trümmerfeld", ("Hund unruhig",), "Hund unruhig"),
            ("notiz:Trümmerfeld", ("",), "keine Notiz"),
            ("notiz:Trümmerfeld", (None,), "keine Notiz"),
            ("skizze:Behältnisstrecke", (3, 2), "Behältnis 3, Kammer 2"),
            ("skizze:Behältnisstrecke", (None, None), "keine Angabe"),
            ("skizze:Trümmerfeld", (5,) + (None,) * (len(ERGEBNIS_WERTE["skizze:Trümmerfeld"][1]) - 1), "Feld 5"),
            ("Trümmerfeld", (None, None), "nicht eingetragen"),
            ("Trümmerfeld", (50, 30), "Suche 50 / Anzeige 30"),
            ("Trümmerfeld", (0, 0), "Suche 0 / Anzeige 0"),
            # Nur ein Wert eingetragen: der fehlende als Strich (Marco 15.12.2026).
            ("Trümmerfeld", (50, None), "Suche 50 / Anzeige –"),
            ("Trümmerfeld", (None, 30), "Suche – / Anzeige 30"),
            ("Trümmerfeld", (None, 0), "Suche – / Anzeige 0"),
            ("abbruch", (0, "krankheit", None), "nein"),
            ("abbruch", (1, None, None), "ja"),
            ("abbruch", (1, "krankheit", None), "ja (Krankheit)"),
            # A6 (Marco 16.12.2026): ohne „(Teilbewertung)“, keine doppelten Klammern.
            ("abbruch", (1, None, "fehlverhalten"), "ja (Fehlverhalten des Hundes/Hundeführers)"),
            ("abbruch", (1, "unbekannt", None), "ja"),
            ("abbruch", (1, "unbekannt", "fehlverhalten"), "ja (Fehlverhalten des Hundes/Hundeführers)"),
            ("dq_grund", ("fehlverhalten_hf",), "Unsportliches Verhalten des Hundeführers"),
            ("dq_grund", (None,), "kein Grund"),
            ("dq_grund", ("unbekannt",), "kein Grund"),
            ("disqualifiziert", (1,), "ja"),
            ("disqualifiziert", (0,), "nein"),
            ("stechen_sieger", (1,), "ja"),
            ("stechen_sieger", (None,), "nein"),
        ]
        for schluessel, werte, erwartet in faelle:
            with self.subTest(schluessel=schluessel, werte=werte):
                self.assertEqual(ergebnis_wert_text(schluessel, werte), erwartet)


class TestNeuePoAuswertungGezieltPostgres(_PostgresBackendMixin, TestNeuePoAuswertungGezielt):
    """Wiederholt TestNeuePoAuswertungGezielt gegen PostgreSQL - siehe _PostgresBackendMixin."""


if __name__ == "__main__":
    unittest.main(verbosity=2)
