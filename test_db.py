"""Tests für db.py - Datenschicht + Zusammenspiel mit shs_core."""

import os
import pathlib
import sqlite3
import tempfile
import logging
import unittest
from contextlib import closing
from unittest.mock import MagicMock, patch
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
    aktualisiere_zeitplan_eintrag,
    alle_leistungsklassen,
    automatische_zeitplan_verteilung,
    benutzer_anlegen,
    benutzer_loeschen,
    berechne_auswertung,
    behaeltnis_bedarf_zeilentexte,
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
    loesche_termin_postgres,
    loesche_zeitplan_eintrag,
    loesche_zeitplan_richter,
    naechste_freie_startnummer,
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
    naechste_freie_startnummer_im_bereich,
    pruefe_startnummer_bereiche,
    pruefungs_kuerzel,
    startnummer_bereiche,
    startnummer_bereiche_als_text,
    startnummer_bereichsgroesse,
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
    # Kernlogik (nicht nur die SQLite-spezifische Desktop-Variante) für die geplante
    # Podman/Web-Version tatsächlich funktioniert, ohne den ganzen Testsatz zu duplizieren.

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
        """Der PostgreSQL-Wrapper (_PostgresCursor) hat kein `rowcount`: setze_notiz darf es nicht
        nutzen (im Container gab es sonst einen 500er beim Speichern einer Notiz, 18.11.2026)."""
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
        zeilen = berechne_behaeltnis_bedarf(self.conn)
        self.assertEqual(
            [z["bezeichnung"] for z in zeilen],
            ["LK 1", "LK 2", "LK 3 ohne separates Behältnis", "LK 3 mit separatem Behältnis"],
        )
        for z in zeilen:
            self.assertEqual((z["teilnehmer"], z["leer"], z["mit_gegenstand"], z["gesamt"]), (0, 0, 0, 0))
        self.assertEqual([z["material_verleitung"] for z in zeilen], [None, None, None, 0])

    def test_behaeltnis_bedarf_beispiel(self):
        # Abgenommenes Beispiel vom 25.09.: LK1 2, LK2 3, LK3 4 Teilnehmer mit
        # Behältnisstrecke. ED Trümmerfeld/Flächensuche zählen nicht mit, DK schon.
        self._behaeltnis_teilnehmer([
            (1, "ED", "Behältnisstrecke"), (1, "DK", None), (1, "ED", "Flächensuche"),
            (2, "ED", "Behältnisstrecke"), (2, "ED", "Behältnisstrecke"), (2, "DK", None),
            (3, "ED", "Behältnisstrecke"), (3, "ED", "Behältnisstrecke"), (3, "DK", None), (3, "DK", None),
            (3, "ED", "Trümmerfeld"),
        ])
        zeilen = berechne_behaeltnis_bedarf(self.conn)
        self.assertEqual(
            [(z["teilnehmer"], z["leer"], z["mit_gegenstand"], z["material_verleitung"], z["gesamt"]) for z in zeilen],
            [(2, 5, 2, None, 7), (3, 7, 3, None, 10), (4, 9, 4, None, 13), (4, 9, 4, 4, 17)],
        )
        self.assertEqual(behaeltnis_bedarf_zeilentexte(zeilen[3]),
                         ["LK 3 mit separatem Behältnis", "4", "9", "4", "4", "17"])
        self.assertEqual(behaeltnis_bedarf_zeilentexte(zeilen[0])[4], "–")

    def test_behaeltnis_bedarf_nach_po_datum(self):
        """PO6 (Marco 15.12.2026): ab 01.01.2027 in LK 3 mit separaten Behältnissen 3 Verleitungs-
        Behältnisse je Teilnehmer statt 1; ohne separate Behältnisse und LK 1/2 unverändert."""
        from db import behaeltnis_bedarf_hinweis, BEHAELTNIS_BEDARF_HINWEIS
        self._behaeltnis_teilnehmer([
            (1, "ED", "Behältnisstrecke"), (2, "DK", None),
            (3, "ED", "Behältnisstrecke"), (3, "ED", "Behältnisstrecke"), (3, "DK", None), (3, "DK", None),
        ])
        for datum, erwartet in (
            ("2026-12-31", [(1, 5, 1, None, 6), (1, 7, 1, None, 8), (4, 9, 4, None, 13), (4, 9, 4, 4, 17)]),
            ("2027-01-01", [(1, 5, 1, None, 6), (1, 7, 1, None, 8), (4, 9, 4, None, 13), (4, 9, 4, 12, 25)]),
        ):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="Testverein", datum=datum)
                zeilen = berechne_behaeltnis_bedarf(self.conn)
                self.assertEqual(
                    [(z["teilnehmer"], z["leer"], z["mit_gegenstand"], z["material_verleitung"], z["gesamt"])
                     for z in zeilen], erwartet)
                neu = datum.startswith("2027")
                self.assertEqual(zeilen[3]["bezeichnung"],
                                 "LK 3 mit separaten Behältnissen" if neu else "LK 3 mit separatem Behältnis")
        self.assertEqual(behaeltnis_bedarf_hinweis(False), BEHAELTNIS_BEDARF_HINWEIS)
        self.assertIn("3 Behältnisse für die materialähnlichen Gegenstände", behaeltnis_bedarf_hinweis(True))
        # A7 (Marco 16.12.2026): „gesamt“ = alle bereitzustellenden Behältnisse, auf der Strecke nur die Positionen.
        from db import behaeltnis_bedarf_spalten
        positionen = "Auf der Strecke stehen gleichzeitig nur die Positionen: LK1 6, LK2 8, LK3 10."
        for neu in (False, True):
            with self.subTest(neue_po=neu):
                hinweis = behaeltnis_bedarf_hinweis(neu)
                self.assertTrue(hinweis.startswith("Gesamt bereitzustellen: leere Behältnisse einmal je LK"), hinweis)
                self.assertIn("für jeden Teilnehmer frisch", hinweis)
                self.assertTrue(hinweis.endswith(positionen), hinweis)
                self.assertEqual(behaeltnis_bedarf_spalten(neu)[5], "gesamt\nbereitzustellen")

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
        """PO6: ohne Veranstaltung oder mit unlesbarem Datum alte Bedarfsliste und alte Spaltenköpfe."""
        from db import BEHAELTNIS_BEDARF_SPALTEN, behaeltnis_bedarf_spalten, neue_po_gilt_fuer_veranstaltung
        self._behaeltnis_teilnehmer([(3, "DK", None)])
        alt = [(1, 9, 1, None, 10), (1, 9, 1, 1, 11)]
        self.assertFalse(neue_po_gilt_fuer_veranstaltung(self.conn))  # ohne Veranstaltung
        self.assertEqual([(z["teilnehmer"], z["leer"], z["mit_gegenstand"], z["material_verleitung"], z["gesamt"])
                          for z in berechne_behaeltnis_bedarf(self.conn)][2:], alt)
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01")
        self.conn.execute("UPDATE veranstaltung SET datum = ?", ("kein Datum",))
        self.conn.commit()
        self.assertFalse(neue_po_gilt_fuer_veranstaltung(self.conn))
        zeilen = berechne_behaeltnis_bedarf(self.conn)
        self.assertEqual([(z["teilnehmer"], z["leer"], z["mit_gegenstand"], z["material_verleitung"], z["gesamt"])
                          for z in zeilen][2:], alt)
        self.assertEqual(zeilen[3]["bezeichnung"], "LK 3 mit separatem Behältnis")
        self.assertEqual(behaeltnis_bedarf_spalten(False), BEHAELTNIS_BEDARF_SPALTEN)
        self.assertIn("materialähnliche", behaeltnis_bedarf_spalten(True)[4])

    def test_behaeltnis_bedarf_nur_lk2_belegt(self):
        # Unbelegte LK zeigen überall 0 (auch keine leeren Behältnisse).
        self._behaeltnis_teilnehmer([(2, "DK", None)])
        zeilen = berechne_behaeltnis_bedarf(self.conn)
        self.assertEqual([z["gesamt"] for z in zeilen], [0, 8, 0, 0])
        self.assertEqual(zeilen[1]["leer"], 7)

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

    def test_neue_po_dq_gilt_fuer_alle_starts_des_hundes(self):
        """PO3 (neue PO 13, Marco 15.12.2026): eine DQ trifft alle Starts desselben Hundes; vor dem
        Stichtag nur den einen Start."""
        def start(disziplin, nr, hund="Rex", vorname="Ina"):
            return add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Meier", vorname=vorname, rufname_hund=hund, art="ED", stufe=1,
                disziplin=disziplin, startnummer=nr))

        erster, zweiter = start("Trümmerfeld", 81), start("Flächensuche", 82)
        anderer_hund, andere_person = start("Flächensuche", 83, hund="Bea"), start("Flächensuche", 84, vorname="Jan")
        self._veranstaltung_am("2026-12-31")
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False), [])
        self.assertEqual(get_ergebnis(self.conn, zweiter)["disqualifiziert"], 0)

        # Datumsverlegung: eine schon bestehende DQ wird nicht nachträglich übertragen (Marco 15.12.2026).
        self._veranstaltung_am("2027-01-01")
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False), [])
        self.assertEqual(get_ergebnis(self.conn, zweiter)["disqualifiziert"], 0)
        setze_ergebnis_status(self.conn, erster, False, False)
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False, dq_grund="fehlverhalten_hf"), [zweiter])
        self.assertEqual((get_ergebnis(self.conn, zweiter)["disqualifiziert"], get_ergebnis(self.conn, zweiter)["dq_grund"]),
                         (1, "fehlverhalten_hf"))
        for tid in (anderer_hund, andere_person):
            self.assertEqual(get_ergebnis(self.conn, tid)["disqualifiziert"], 0)
        # Rücknahme je Start hält: eine spätere Änderung am schon disqualifizierten Start (Grund,
        # Abbruch) überträgt nicht erneut (Verifikation 15.12.2026, A2).
        setze_ergebnis_status(self.conn, zweiter, False, False)
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False, dq_grund="sozialvertraeglichkeit"), [])
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, True, abbruch_grund="krankheit"), [])
        self.assertEqual(get_ergebnis(self.conn, zweiter)["disqualifiziert"], 0)
        # Abgleich/Kopie: weitergeben=False überträgt nie.
        setze_ergebnis_status(self.conn, erster, False, False)
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False, weitergeben=False), [])
        self.assertEqual(get_ergebnis(self.conn, zweiter)["disqualifiziert"], 0)
        # Zurückgenommen wird nur der eine Start.
        setze_ergebnis_status(self.conn, erster, False, False)
        setze_ergebnis_status(self.conn, erster, True, False)
        setze_ergebnis_status(self.conn, erster, False, False)
        self.assertEqual(get_ergebnis(self.conn, zweiter)["disqualifiziert"], 1)
        # Ein schon disqualifizierter Start behält seinen eigenen Grund (Marco 15.12.2026, Punkt 5).
        setze_ergebnis_status(self.conn, zweiter, True, False, dq_grund="sozialvertraeglichkeit")
        self.assertEqual(setze_ergebnis_status(self.conn, erster, True, False, dq_grund="fehlverhalten_hf"), [])
        self.assertEqual(get_ergebnis(self.conn, zweiter)["dq_grund"], "sozialvertraeglichkeit")

    def test_neue_po_abgleich_uebertraegt_dq_eins_zu_eins(self):
        """Verifikation 15.12.2026, A1: Abgleich und Veröffentlichen übertragen den Stand 1:1 - eine
        im Web je Start zurückgenommene PO3-DQ kommt nicht zurück, unabhängig von der Reihenfolge."""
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
        setze_ergebnis_status(web, wa, True, False)
        setze_ergebnis_status(web, wb, False, False)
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
        self.assertEqual(ergebnis.importiert, 0)
        self.assertEqual(len(ergebnis.fehler), 1)
        self.assertIn("kein OMA-Export", ergebnis.fehler[0])
        self.assertEqual(list_teilnehmer(self.conn), [])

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
        self.assertIn("zu groß", oma_ergebnis.fehler[0])
        pdf_ergebnis = importiere_anmeldeformular_pdf(self.conn, [pdf_pfad])
        self.assertEqual(pdf_ergebnis.importiert, 0)
        self.assertIn("formular.pdf: Die Datei ist zu groß", pdf_ergebnis.fehler[0])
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

    def test_naechste_freie_startnummer(self):
        self.assertEqual(naechste_freie_startnummer(self.conn), 1)
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        self.assertEqual(naechste_freie_startnummer(self.conn), 3)

    def test_naechste_freie_startnummer_fuellt_luecken(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=3))
        delete_teilnehmer(self.conn, a)
        # Nummer 1 ist jetzt wieder frei (durch Löschen) und kleiner als eine neue "4"
        self.assertEqual(naechste_freie_startnummer(self.conn), 1)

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

        # Rückmeldung (22.09.): Gegenstand_3 hat weiterhin einen Text ("X"), steht aber
        # auf "gesucht in: frei" (disziplin=None) - das ist bewusst KEIN Fehler mehr
        # (die Zuordnung fehlt lediglich, der Gegenstand selbst ist ja erfasst), sondern
        # nur noch eine milde Info über teilnehmer_gegenstand_hinweis().
        nicht_alle_disziplinen_abgedeckt = dict(lk1, gegenstand_3_disziplin=None)
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(nicht_alle_disziplinen_abgedeckt), [])
        self.assertEqual(
            teilnehmer_gegenstand_hinweis(nicht_alle_disziplinen_abgedeckt),
            "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet",
        )

    def test_teilnehmer_gegenstand_hinweis_dk_mischfall_nur_info(self):
        # Abstimmung 23.09.: Sobald eine Disziplin ausgewählt ist, müssen alle 3 belegt
        # sein - ist die Mindestanzahl an Gegenständen erreicht, ist eine unvollständige
        # Zuordnung aber nur ein Hinweis, kein Fehler.
        mischfall = dict(
            chip_nr="1", art="DK", stufe=1,
            gegenstand_1="Schlüssel", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2=None, gegenstand_2_disziplin=None,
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

    def test_teilnehmer_gegenstand_hinweis_dk_lk1_mit_zwei_zuordnungen_ist_nur_info(self):
        # Abstimmung 23.09.: bei LK1 reicht ein Gegenstand - dass Gegenstand_3 leer ist,
        # ist daher kein Fehler mehr (früher: jedes leere Textfeld = Fehler), sondern nur
        # eine unvollständige Zuordnung (Behältnisstrecke fehlt) -> Info.
        lk1_ohne_dritten_text = dict(
            chip_nr="1", art="DK", stufe=1,
            gegenstand_1="X", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="X", gegenstand_2_disziplin="Flächensuche",
            gegenstand_3=None, gegenstand_3_disziplin=None,
        )
        self.assertEqual(teilnehmer_fehlende_pflichtangaben(lk1_ohne_dritten_text), [])
        self.assertEqual(
            teilnehmer_gegenstand_hinweis(lk1_ohne_dritten_text),
            "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet",
        )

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
        self.assertEqual(naechste_freie_startnummer_im_bereich(self.conn, (1, 3)), None)
        self.assertEqual(naechste_freie_startnummer_im_bereich(self.conn, (1, 3), ausser_teilnehmer_id=b), 3)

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
        with self.assertRaises(KopieWerteUnzulaessig):
            teilnehmer_wiederherstellen(self.conn, sicherung)
        self.assertEqual(list_teilnehmer(self.conn), [])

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

    def test_startnummer_bereichsgroesse_standard_und_gespeichert(self):
        self.assertEqual(startnummer_bereichsgroesse(None), 20)
        self.assertEqual(startnummer_bereichsgroesse({"startnummer_bereichsgroesse": "abc"}), 20)
        self.assertEqual(startnummer_bereichsgroesse({"startnummer_bereichsgroesse": "0"}), 20)
        set_veranstaltung(self.conn, verein="HSV", datum="2026-11-14", startnummer_bereichsgroesse="15")
        self.assertEqual(startnummer_bereichsgroesse(get_veranstaltung(self.conn)), 15)

    def _dk_teams(self, stufe, anzahl, start=1):
        return [self._teilnehmer("DK", stufe, startnummer=start + i, nachname=f"DK{stufe}-{i}") for i in range(anzahl)]

    def test_dk_mindestabstand_standard_und_gespeichert(self):
        # UX-Test 02.10.2026, U2: Standard 10 Minuten, ungültige Angaben fallen darauf zurück.
        self.assertEqual(dk_mindestabstand(None), 10)
        self.assertEqual(dk_mindestabstand({"dk_mindestabstand": "25"}), 25)
        self.assertEqual(dk_mindestabstand({"dk_mindestabstand": "abc"}), 10)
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
        r1 = add_zeitplan_richter(self.conn, name="R1")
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
        # (siehe StartDialog._neuer_termin in app.py).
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

        def _eintragen_ergebnis_mit_fehler(conn, teilnehmer_id, disziplin, suche, anzeige):
            if teilnehmer_id == fehler_ziel_id:
                raise sqlite3.IntegrityError("simulierter Fehler")
            return echtes_eintragen_ergebnis(conn, teilnehmer_id, disziplin, suche, anzeige)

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
        _, ziel_id = self._paar()  # im Web kein Status
        setze_ergebnis_status(self.ziel, ziel_id, True, True, abbruch_grund="krankheit")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, self._web_liste())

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
        eintrag["ergebnis"] = dict(eintrag["ergebnis"], notiz_truemmerfeld=None, notiz_flaechensuche="  bleibt gleich ")

        bericht = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])

        self.assertIsNone(self._notiz(ziel_id))  # im Web leer = gelöscht
        self.assertEqual(self._notiz(ziel_id, "Flächensuche"), "bleibt gleich")
        self.assertEqual(bericht.aktualisiert, 1)
        again = importiere_ergebnisse_aus_liste(self.ziel, [eintrag])
        self.assertEqual(again.aktualisiert, 0)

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
                quelle_id = self._teilnehmer(self.quelle, startnummer=nr, nachname=nachname_k, rufname_hund=hund_k,
                                             chip_nr=chip_k)
                ziel_id = self._teilnehmer(self.ziel, startnummer=nr, nachname=nachname_z, rufname_hund=hund_z,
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

        mock_erstelle.assert_called_once_with(postgres_conn)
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


# --- Dieselben Tests zusätzlich gegen PostgreSQL (geplante Podman/Web-Version) --------
#
# TestTerminuebersicht oben bleibt bewusst NUR gegen SQLite: sie testet die
# Datei-Verwaltung (termine_ordner/liste_termine/dateiname_vorschlagen) - "ein Termin =
# eine Datei" ist ein Konzept der Desktop-Version (siehe Moduldocstring in db.py) und hat
# für eine gemeinsame PostgreSQL-Datenbank kein direktes Gegenstück; wie die Web-Version
# einzelne Termine in einer gemeinsamen Datenbank unterscheidet, ist eine eigene, noch zu
# klärende Design-Frage (nicht Teil dieser Umstellung).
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
        self.assertEqual(ergebnis.importiert, 0)
        self.assertEqual(ergebnis.fehler, ["leer.pdf: keine Prüfung angekreuzt"])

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
            "a.pdf: die PDF ist kein SHS-Anmeldeformular (keine passenden Formularfelder)": "Reiter „Ausdrucke/Export“",
            "a.pdf: Datei ist keine lesbare PDF-Datei (x)": "erneut schicken",
            "Zeile 4 (Max Muster): Art „EDX“ ist ungültig – bitte ED oder DK eintragen": "korrigieren",
            "Zeile 5: Nachname/Vorname/Rufname des Hundes fehlt": "fehlende Angabe erfragen",
            "a.pdf: unbekannte Prüfung 'XY' angekreuzt": "Formular eines anderen Termins",
            "a.pdf: die PDF enthält keine Formularfelder (kein ausfüllbares Anmeldeformular)": "Reiter „Ausdrucke/Export“",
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

    def test_ungueltiger_schema_name_wird_abgelehnt(self):
        # Schützt davor, dass ein Schema-Name jemals ungeprüft in SET search_path/
        # CREATE/DROP SCHEMA landet (siehe _pruefe_schema_name in db.py).
        with self.assertRaises(ValueError):
            loesche_termin_postgres(self.conn, "public")
        with self.assertRaises(ValueError):
            loesche_termin_postgres(self.conn, "termin_1; DROP SCHEMA public CASCADE; --")
        with self.assertRaises(ValueError):
            oeffne_termin_postgres(self.conn, "nicht_erlaubt")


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


class TestDemoDaten(unittest.TestCase):
    """Die erfundenen Daten der Demoprüfung (demo_daten.py) müssen zur Datenschicht passen
    und genau die Wertnoten ergeben, die die Erklärtexte in desktop_demo.py beschreiben."""

    def setUp(self):
        import demo_daten
        from db import fehlende_startnummern_vergeben, set_veranstaltung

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
            "Fischer": "DISQ", "Gerdes": "SG", "Hansen": "G", "Iversen Trümmerfeld": "DISQ",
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
