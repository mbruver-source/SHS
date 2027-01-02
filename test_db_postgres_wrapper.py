"""Tests für den _PostgresConnection/_PostgresCursor-Kompatibilitäts-Layer in db.py
(siehe dortiger Modul-Docstring und die Kommentare bei SCHEMA_POSTGRES).

Anders als test_db.py (siehe dortige TestDatenbankPostgres/TestZeitplanPostgres) braucht
dieses Modul KEINEN echten PostgreSQL-Server und kein installiertes psycopg2 - stattdessen
wird die rohe psycopg2-Verbindung/der Cursor per unittest.mock ersetzt. Das prüft gezielt
die reine Übersetzungslogik des Wrappers (Platzhalter '?'->'%s', automatisches
'RETURNING id' für die drei betroffenen Tabellen, lastrowid-Emulation, Delegation von
executescript/commit/close) - unabhängig davon, ob in der jeweiligen Umgebung überhaupt
eine PostgreSQL-Anbindung verfügbar ist. Lief lokal bereits gegen einen echten
PostgreSQL-16-Server (siehe Entwicklungs-Notizen); diese Tests sichern die
Übersetzungslogik dauerhaft ab, ohne dafür einen Server zu benötigen."""

import os
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import db
import db_verbindung


class TestPostgresConnectionWrapper(unittest.TestCase):
    def setUp(self):
        self.roh_conn = MagicMock()
        self.roh_cursor = MagicMock()
        self.roh_conn.cursor.return_value = self.roh_cursor
        self.conn = db._PostgresConnection(self.roh_conn)

    def test_insert_in_lastrowid_tabelle_bekommt_returning_und_platzhalter_uebersetzt(self):
        self.roh_cursor.fetchone.return_value = {"id": 42}
        cur = self.conn.execute("INSERT INTO teilnehmer (nachname) VALUES (?)", ("X",))
        gesendetes_sql, gesendete_params = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql, "INSERT INTO teilnehmer (nachname) VALUES (%s) RETURNING id")
        self.assertEqual(gesendete_params, ("X",))
        self.assertEqual(cur.lastrowid, 42)

    def test_rowcount_kommt_vom_echten_cursor(self):
        """startnummern_entfernen prüft damit, ob jede Nummer noch passt; ohne die Eigenschaft brach es
        gegen PostgreSQL mit AttributeError ab (27.12.2026)."""
        self.roh_cursor.rowcount = 1
        self.assertEqual(self.conn.execute("UPDATE teilnehmer SET startnummer = NULL").rowcount, 1)
        self.assertEqual(db.startnummern_entfernen(self.conn, {1: 5, 2: 7}), 2)
        self.roh_conn.commit.assert_called_once()
        self.roh_cursor.rowcount = 0
        self.assertEqual(db.startnummern_entfernen(self.conn, {1: 5}), 0)
        self.roh_conn.rollback.assert_called_once()

    def test_fehlende_teilnehmer_iteriert_nicht_ueber_den_cursor(self):
        """_PostgresCursor ist anders als sqlite3.Cursor nicht iterierbar (27.12.2026)."""
        self.roh_cursor.fetchall.side_effect = [[{"id": 1}], [{"id": 1, "nachname": "A"}, {"id": 2, "nachname": "B"}]]
        self.assertEqual([t["id"] for t in db.fehlende_teilnehmer(self.conn, self.conn)], [2])

    def test_teilnehmer_wiederherstellen_setzt_die_alte_id_mit_overriding_system_value(self):
        """id ist in PostgreSQL GENERATED ALWAYS: ohne OVERRIDING SYSTEM VALUE scheitert das
        Rückgängig nach dem Löschen (CI-Fehler 11.11.2026)."""
        self.roh_cursor.fetchone.side_effect = [None, {"id": 7}]  # ID frei, dann RETURNING id
        sicherung = {"teilnehmer": {"id": 7, "nachname": "X", "startnummer": None}, "ergebnis": None}
        self.assertTrue(db.teilnehmer_wiederherstellen(self.conn, sicherung))
        sqls = [c[0][0] for c in self.roh_cursor.execute.call_args_list]
        insert = next(s for s in sqls if s.startswith("INSERT INTO teilnehmer"))
        self.assertIn(") OVERRIDING SYSTEM VALUE VALUES (", insert)

    def test_zeitplan_stand_herstellen_setzt_die_alten_ids_mit_overriding_system_value(self):
        richter = {"id": 3, "name": "Anna", "reihenfolge": 0}
        vorher = {"richter": [richter], "eintraege": [], "zeitplan_start": "09:00", "dk_mindestabstand": None,
                  "zeitplan_standard_dauer": None, "zeitplan_disziplin_einzeln": None, "starts": []}
        nachher = {**vorher, "richter": []}
        self.roh_cursor.fetchone.return_value = {"id": 3}
        with patch("db_zeitplan.zeitplan_stand", return_value=nachher):
            self.assertTrue(db.zeitplan_stand_herstellen(self.conn, vorher, nachher))
        sqls = [c[0][0] for c in self.roh_cursor.execute.call_args_list]
        insert = next(s for s in sqls if s.startswith("INSERT INTO zeitplan_richter"))
        self.assertIn(") OVERRIDING SYSTEM VALUE VALUES (", insert)

    def _sqls(self) -> list[str]:
        return [c[0][0] for c in self.roh_cursor.execute.call_args_list]

    def test_termin_loeschen_nimmt_zuerst_den_registry_eintrag(self):
        """Der Registry-Eintrag entscheidet, wer von zwei gleichzeitig Löschenden der erste ist."""
        for zeile, geloescht in (({"schema_name": "termin_5"}, True), (None, False)):
            with self.subTest(geloescht=geloescht):
                self.roh_cursor.execute.reset_mock()
                self.roh_cursor.fetchone.return_value = zeile
                self.assertIs(db.loesche_termin_postgres(self.conn, "termin_5"), geloescht)
                registry, schema = self._sqls()[-2:]
                self.assertTrue(registry.startswith("DELETE FROM termin_registry"))
                self.assertEqual(schema, "DROP SCHEMA IF EXISTS termin_5 CASCADE")
                self.roh_conn.commit.assert_called()

    def test_termin_und_kennung_des_hochladens_entstehen_zusammen(self):
        """In einer Anweisung: Es gibt keinen Augenblick, in dem der Termin da ist und die Kennung fehlt."""
        self.roh_cursor.fetchone.return_value = {"id": 5, "erstellt_am": "x"}
        with patch("db_web._richte_schema_im_aktuellen_suchpfad_ein"):
            termin = db.erstelle_termin_postgres(self.conn, "ab" * 32)
        self.assertEqual(termin.upload_kennung, "ab" * 32)
        einfuegen, = [a.args for a in self.roh_cursor.execute.call_args_list if a.args[0].startswith("INSERT INTO termin_registry")]
        self.assertEqual(tuple(einfuegen[1]), (5, "termin_5", "ab" * 32))

    @staticmethod
    def _fehler(code):
        fehler = RuntimeError("Datenbankfehler")
        fehler.pgcode = code  # wie psycopg2.Error; None ohne Antwort des Servers (Verbindung weg)
        return fehler

    def test_terminliste_wertet_nur_fehlende_oder_beschaedigte_tabellen_als_nicht_lesbar(self):
        faelle = {code: True for code in ("42P01", "42703", "42501", "3F000", "58P01", "XX001", "XX002")}
        faelle.update(dict.fromkeys(("55P03", "40P01", "40001", "57014", "57P01", "53300", "08006", "25P02", "XX000", None), False))
        for code, unlesbar in faelle.items():
            with self.subTest(code):
                def ausfuehren(sql, params=()):
                    if "FROM veranstaltung" in sql:
                        raise self._fehler(code)
                self.roh_cursor.execute.side_effect = ausfuehren
                self.roh_cursor.fetchall.return_value = [{"id": 5, "schema_name": "termin_5", "erstellt_am": "x", "upload_kennung": None}]
                self.roh_cursor.fetchone.return_value = {"vorhanden": 1}
                if unlesbar:
                    with self.assertLogs(level="ERROR"):
                        self.assertFalse(db.liste_termine_postgres(self.conn)[0].lesbar)
                else:  # vorübergehend: Fehler, nicht „beschädigt“
                    with self.assertRaises(RuntimeError):
                        db.liste_termine_postgres(self.conn)

    def test_terminliste_laesst_gerade_geloeschten_termin_aus(self):
        """Scheitert das Lesen, weil der Termin eben gelöscht wurde, fehlt er in der Liste; sonst steht er als nicht
        lesbar darin, damit er sich löschen lässt und die übrigen Termine erreichbar bleiben."""
        for noch_da in (False, True):
            with self.subTest(noch_da=noch_da):
                def ausfuehren(sql, params=()):
                    if "FROM veranstaltung" in sql:
                        raise self._fehler("42P01")
                self.roh_cursor.execute.side_effect = ausfuehren
                self.roh_cursor.fetchall.return_value = [{"id": 5, "schema_name": "termin_5", "erstellt_am": "x", "upload_kennung": None}]
                self.roh_cursor.fetchone.return_value = {"vorhanden": 1} if noch_da else None
                if noch_da:
                    with self.assertLogs(level="ERROR"):
                        termin, = db.liste_termine_postgres(self.conn)
                    self.assertEqual((termin.schema_name, termin.lesbar, termin.verein), ("termin_5", False, None))
                else:
                    self.assertEqual(db.liste_termine_postgres(self.conn), [])
                self.assertTrue(any(s.startswith("ROLLBACK TO SAVEPOINT") for s in self._sqls()))

    def test_termin_aus_registry_liest_keine_tabellen_des_termins(self):
        self.roh_cursor.fetchone.return_value = {"id": 5, "schema_name": "termin_5", "erstellt_am": "x"}
        termin = db.termin_aus_registry(self.conn, "termin_5")
        self.assertEqual((termin.id, termin.schema_name, termin.lesbar), (5, "termin_5", False))
        self.assertFalse([s for s in self._sqls() if "veranstaltung" in s or "teilnehmer" in s or "ergebnisse" in s])
        self.roh_cursor.fetchone.return_value = None
        self.assertIsNone(db.termin_aus_registry(self.conn, "termin_6"))

    def test_insert_in_andere_tabelle_bekommt_kein_returning(self):
        cur = self.conn.execute("INSERT INTO ergebnisse (teilnehmer_id) VALUES (?)", (1,))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql, "INSERT INTO ergebnisse (teilnehmer_id) VALUES (%s)")
        self.assertIsNone(cur.lastrowid)

    def test_mehrzeiliges_insert_mit_fuehrendem_whitespace_wird_erkannt(self):
        # So schreibt add_teilnehmer() sein INSERT tatsächlich (mehrzeiliger String mit
        # führendem Newline/Einrückung) - die Erkennung darf daran nicht scheitern.
        sql = """
        INSERT INTO teilnehmer (
            nachname, vorname
        ) VALUES (?, ?)
        """
        self.roh_cursor.fetchone.return_value = {"id": 1}
        self.conn.execute(sql, ("A", "B"))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertTrue(gesendetes_sql.rstrip().endswith("RETURNING id"))

    def test_update_bekommt_kein_returning_obwohl_tabelle_in_der_liste_ist(self):
        self.conn.execute("UPDATE teilnehmer SET bezahlt = ? WHERE id = ?", (1, 1))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertNotIn("RETURNING", gesendetes_sql)

    def test_bereits_vorhandenes_returning_wird_nicht_doppelt_angehaengt(self):
        self.roh_cursor.fetchone.return_value = {"id": 1, "nachname": "X"}
        self.conn.execute("INSERT INTO teilnehmer (nachname) VALUES (?) RETURNING id, nachname", ("X",))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql.count("RETURNING"), 1)

    def test_fragezeichen_innerhalb_eines_string_literals_wird_nicht_uebersetzt(self):
        """QS-Fund (19./20.09.): das frühere blinde sql.replace('?', '%s') hätte ein
        echtes, als Text gemeintes Fragezeichen innerhalb eines SQL-String-Literals
        fälschlich mitersetzt. Kommt aktuell in keiner echten Abfrage dieses Moduls vor -
        hier direkt simuliert, um die Übersetzungslogik selbst unabhängig davon
        abzusichern."""
        self.conn.execute("SELECT * FROM teilnehmer WHERE bemerkung = 'Wirklich?' AND id = ?", (1,))
        gesendetes_sql, gesendete_params = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql, "SELECT * FROM teilnehmer WHERE bemerkung = 'Wirklich?' AND id = %s")
        self.assertEqual(gesendete_params, (1,))

    def test_escapetes_apostroph_im_string_literal_wird_korrekt_erkannt(self):
        # SQL-Schreibweise für ein Apostroph INNERHALB eines String-Literals ist ein
        # doppeltes Apostroph (''), nicht ein Backslash - das Literal 'O''Brien?' endet
        # deshalb erst beim LETZTEN Apostroph, nicht schon beim mittleren.
        self.conn.execute("SELECT * FROM teilnehmer WHERE bemerkung = 'O''Brien?' AND id = ?", (1,))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql, "SELECT * FROM teilnehmer WHERE bemerkung = 'O''Brien?' AND id = %s")

    def test_mehrere_platzhalter_ausserhalb_von_string_literalen_werden_alle_uebersetzt(self):
        self.conn.execute("SELECT * FROM teilnehmer WHERE nachname = ? AND vorname = ?", ("A", "B"))
        gesendetes_sql, _ = self.roh_cursor.execute.call_args[0]
        self.assertEqual(gesendetes_sql, "SELECT * FROM teilnehmer WHERE nachname = %s AND vorname = %s")

    def test_executescript_leitet_an_execute_weiter(self):
        self.conn.executescript(db.SCHEMA_POSTGRES)
        self.roh_cursor.execute.assert_called_once_with(db.SCHEMA_POSTGRES)

    def test_commit_und_close_delegieren_an_die_rohe_verbindung(self):
        self.conn.commit()
        self.roh_conn.commit.assert_called_once()
        self.conn.close()
        self.roh_conn.close.assert_called_once()

    def test_rollback_delegiert_an_die_rohe_verbindung(self):
        # Gebraucht z.B. in test_db.TestBenutzerkontenPostgres.tearDown(), um nach einem
        # in einem Test absichtlich ausgelösten IntegrityError die von PostgreSQL als
        # abgebrochen markierte Transaktion zurückzusetzen, bevor die nächste Abfrage auf
        # derselben Verbindung läuft (siehe dortiger Kommentar).
        self.conn.rollback()
        self.roh_conn.rollback.assert_called_once()

    def test_fetchone_und_fetchall_delegieren_an_den_rohen_cursor(self):
        self.roh_cursor.fetchone.return_value = {"id": 1}
        self.roh_cursor.fetchall.return_value = [{"id": 1}, {"id": 2}]
        cur = self.conn.execute("SELECT * FROM teilnehmer")
        self.assertEqual(cur.fetchone(), {"id": 1})
        self.assertEqual(cur.fetchall(), [{"id": 1}, {"id": 2}])


class TestErgebnisseSperren(unittest.TestCase):
    def test_postgres_sperrt_in_fester_reihenfolge(self):
        roh_conn = MagicMock()
        db.ergebnisse_sperren(db._PostgresConnection(roh_conn))
        gesendet = [call.args[0] for call in roh_conn.cursor.return_value.execute.call_args_list]
        self.assertEqual(gesendet, ["SELECT teilnehmer_id FROM ergebnisse ORDER BY teilnehmer_id FOR UPDATE"])

    def test_andere_verbindungen_bleiben_unberuehrt(self):
        conn = MagicMock()
        db.ergebnisse_sperren(conn)
        conn.execute.assert_not_called()


class TestBenutzerLoeschenSperrtAdminZeilenBeiPostgres(unittest.TestCase):
    """QS-Review (19./20.09.): db.benutzer_loeschen() muss beim Löschen eines Admin-Kontos
    gegen eine ECHTE _PostgresConnection zuerst 'SELECT ... FOR UPDATE' auf den
    Admin-Zeilen ausführen, bevor gezählt wird (siehe Docstring dort) - sonst könnten zwei
    gleichzeitige Löschversuche beide denselben veralteten Zählerstand sehen. Die echte
    Nebenläufigkeits-Absicherung selbst kann nur gegen einen echten PostgreSQL-Server
    geprüft werden (siehe test_db.TestBenutzerkontenPostgres,
    test_gleichzeitiges_loeschen_beider_admins_laesst_mindestens_einen_uebrig) - dieser
    Test prüft hier nur unit-testbar (mit einer gemockten rohen Verbindung, kein
    Postgres-Server nötig), dass die FOR-UPDATE-Sperre bei diesem Verbindungstyp
    tatsächlich ausgelöst wird, in genau der richtigen Reihenfolge (VOR dem Zählen)."""

    def setUp(self):
        self.roh_conn = MagicMock()
        self.roh_cursor = MagicMock()
        self.roh_conn.cursor.return_value = self.roh_cursor
        self.conn = db._PostgresConnection(self.roh_conn)

    def test_loescht_zweiten_von_zwei_admins_mit_vorheriger_sperre(self):
        self.roh_cursor.fetchone.side_effect = [
            {"ist_admin": 1},  # Antwort auf "ist der zu löschende Benutzer Admin?"
            {"anzahl": 2},  # Antwort auf COUNT(*) NACH der Sperre
        ]

        db.benutzer_loeschen(self.conn, "chef2")

        gesendete_statements = [call.args[0] for call in self.roh_cursor.execute.call_args_list]
        sperr_index = next(i for i, sql in enumerate(gesendete_statements) if "FOR UPDATE" in sql)
        zaehl_index = next(i for i, sql in enumerate(gesendete_statements) if "COUNT(*)" in sql)
        loesch_index = next(i for i, sql in enumerate(gesendete_statements) if sql.strip().startswith("DELETE"))
        self.assertIn("ist_admin = 1", gesendete_statements[sperr_index])
        # Reihenfolge ist entscheidend für die Race-Condition-Absicherung: erst sperren,
        # dann zählen, erst danach löschen.
        self.assertLess(sperr_index, zaehl_index)
        self.assertLess(zaehl_index, loesch_index)

    def test_ohne_admin_konto_keine_sperre_noetig(self):
        self.roh_cursor.fetchone.return_value = {"ist_admin": 0}

        db.benutzer_loeschen(self.conn, "helfer")

        gesendete_statements = [call.args[0] for call in self.roh_cursor.execute.call_args_list]
        self.assertFalse(any("FOR UPDATE" in sql for sql in gesendete_statements))


class TestVorhandeneSpaltenPostgresZweig(unittest.TestCase):
    """_vorhandene_spalten() muss für eine _PostgresConnection (kein sqlite3.Connection)
    über information_schema.columns statt PRAGMA table_info gehen - siehe db.py."""

    def test_nutzt_information_schema_columns_mit_spaltenname_statt_positionsindex(self):
        roh_conn = MagicMock()
        roh_cursor = MagicMock()
        roh_conn.cursor.return_value = roh_cursor
        roh_cursor.fetchall.return_value = [{"column_name": "id"}, {"column_name": "verein"}]
        conn = db._PostgresConnection(roh_conn)

        spalten = db._vorhandene_spalten(conn, "veranstaltung")

        self.assertEqual(spalten, {"id", "verein"})
        gesendetes_sql, gesendete_params = roh_cursor.execute.call_args[0]
        self.assertIn("information_schema.columns", gesendetes_sql)
        self.assertEqual(gesendete_params, ("veranstaltung",))



class TestVerbindePostgresServerPasswort(unittest.TestCase):
    """Sicherheitshinweis H-3 (05.10.2026): Das Passwort kann getrennt vom DSN übergeben
    werden (Secret-Datei) und wird dann als Schlüsselwort an psycopg2.connect gereicht."""

    def _verbinden(self, password):
        fake = MagicMock()
        roh_cursor = fake.connect.return_value.cursor.return_value
        roh_cursor.fetchone.return_value = {
            "registry": True, "zugangscode": True, "upload_kennung": True, "benutzer": True, "benutzer_index": True
        }
        with patch.dict(sys.modules, {"psycopg2": fake, "psycopg2.extras": fake.extras}):
            db.verbinde_postgres_server("postgresql://shs@db:5432/shs", password)
        return fake.connect.call_args

    def test_aeltere_registry_bekommt_nur_die_fehlende_spalte(self):
        """Sonst kein ALTER: Es wartet auf jede offene Transaktion."""
        for fehlt in (True, False):
            fake = MagicMock()
            cursor = fake.connect.return_value.cursor.return_value
            cursor.fetchone.return_value = {
                "registry": True, "zugangscode": True, "upload_kennung": not fehlt, "benutzer": True, "benutzer_index": True}
            with patch.dict(sys.modules, {"psycopg2": fake, "psycopg2.extras": fake.extras}):
                db.verbinde_postgres_server("postgresql://shs@db:5432/shs", "x")
            aendern = [a.args[0] for a in cursor.execute.call_args_list if "ALTER" in a.args[0]]
            self.assertEqual(aendern, ["ALTER TABLE public.termin_registry ADD COLUMN IF NOT EXISTS upload_kennung TEXT"] * fehlt)

    def test_passwort_wird_als_schluesselwort_weitergegeben(self):
        aufruf = self._verbinden("p@ss/wort:mit%sonderzeichen")
        self.assertEqual(aufruf.args, ("postgresql://shs@db:5432/shs",))
        self.assertEqual(aufruf.kwargs["password"], "p@ss/wort:mit%sonderzeichen")

    def test_ohne_passwort_kein_schluesselwort(self):
        for leer in (None, ""):
            with self.subTest(password=leer):
                self.assertNotIn("password", self._verbinden(leer).kwargs)


class TestSpaltenErgaenzen(unittest.TestCase):
    def _ablauf(self, *spaltenstaende):
        conn = db._PostgresConnection(MagicMock())
        sqls = []
        conn.execute = lambda sql, params=(): sqls.append(sql) or MagicMock()
        with patch("db_verbindung._vorhandene_spalten", side_effect=[set(s) for s in spaltenstaende]):
            db_verbindung._migriere_spalten(conn, "teilnehmer", ["neu", ("zahl", "INTEGER")])
        return sqls

    def test_ohne_fehlende_spalte_keine_sperre(self):
        """Läuft bei jeder Anfrage: Im Normalfall darf nichts aufeinander warten."""
        self.assertEqual(self._ablauf(["neu", "zahl"]), [])

    def test_fehlende_spalte_erst_sperren_dann_noch_einmal_nachsehen(self):
        sperre, ergaenzt = self._ablauf([], ["neu"])
        self.assertIn("pg_advisory_xact_lock", sperre)
        self.assertEqual(ergaenzt, "ALTER TABLE teilnehmer ADD COLUMN zahl INTEGER")


class TestSyncTerminAufruf(unittest.TestCase):
    """Die Befehlszeile von sync_termin.py (QS-Prüfung 02.01.2027: main() war ungetestet)."""

    def _aufruf(self, *argumente):
        import contextlib
        import io

        import sync_termin

        ausgabe, fehler = io.StringIO(), io.StringIO()
        code = 0
        with (patch.object(sys, "argv", ["sync_termin.py", *argumente]), contextlib.redirect_stdout(ausgabe),
              contextlib.redirect_stderr(fehler)):
            try:
                sync_termin.main()
            except SystemExit as ende:
                code = ende.code
        return code, ausgabe.getvalue(), fehler.getvalue()

    def test_fehlende_termin_datei_wird_nicht_angelegt(self):
        with tempfile.TemporaryDirectory() as ordner, patch.object(db, "verbinde_postgres_server") as verbinden:
            pfad = os.path.join(ordner, "Tippfehler.sqlite")
            for argumente in (("export", pfad), ("import", "termin_1", pfad)):
                with self.subTest(befehl=argumente[0]):
                    code, _aus, fehler = self._aufruf(*argumente, "--dsn", "postgresql://shs@db/shs")
                    self.assertEqual(code, 1)
                    self.assertIn("Die Termin-Datei gibt es nicht", fehler)
                    self.assertEqual(os.listdir(ordner), [])
            verbinden.assert_not_called()

    def test_befehle_reichen_ihre_angaben_weiter(self):
        with patch("sync_termin._export") as export, patch("sync_termin._import") as holen:
            self.assertEqual(self._aufruf("export", "a.sqlite", "--dsn", "dsn1")[0], 0)
            self.assertEqual(self._aufruf("import", "termin_3", "b.sqlite")[0], 0)
        export.assert_called_once_with("a.sqlite", "dsn1")
        holen.assert_called_once_with(None, "termin_3", "b.sqlite")

    def test_ohne_befehl_endet_mit_hinweis(self):
        code, _aus, fehler = self._aufruf()
        self.assertEqual(code, 2)
        self.assertIn("befehl", fehler)

    def test_ueberlange_angabe_ergibt_eine_meldung_statt_eines_tracebacks(self):
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "termin.sqlite")
            db.init_db(pfad).close()
            with (patch.object(db, "verbinde_postgres_server"),
                  patch.object(db, "exportiere_termin_nach_postgres", side_effect=db.AngabenUnzulaessig("Telefon ist zu lang"))):
                code, _aus, fehler = self._aufruf("export", pfad, "--dsn", "postgresql://shs@db/shs")
        self.assertEqual((code, fehler.strip()), (1, "Telefon ist zu lang"))


class TestSyncTerminDsnWarnung(unittest.TestCase):
    """Sicherheitsprüfung 03.10.2026, S-10: Warnung bei Passwort in --dsn."""

    def test_passwort_wird_erkannt(self):
        import sync_termin

        self.assertTrue(sync_termin.dsn_enthaelt_passwort("postgresql://shs:geheim@db/shs"))
        self.assertTrue(sync_termin.dsn_enthaelt_passwort("host=db user=shs password=geheim"))
        self.assertTrue(sync_termin.dsn_enthaelt_passwort("password = geheim host=db"))
        self.assertTrue(sync_termin.dsn_enthaelt_passwort("postgresql://shs@db/shs?password=geheim"))
        self.assertTrue(sync_termin.dsn_enthaelt_passwort("postgres://db/shs?user=shs&password=geheim"))
        self.assertFalse(sync_termin.dsn_enthaelt_passwort("postgresql://shs@db/shs?sslmode=require"))
        self.assertFalse(sync_termin.dsn_enthaelt_passwort("postgresql://shs@db/shs"))
        self.assertFalse(sync_termin.dsn_enthaelt_passwort("host=db user=shs"))
        self.assertFalse(sync_termin.dsn_enthaelt_passwort("host=db user=password_admin"))

    def test_warnung_nur_bei_passwort_im_argument(self):
        import contextlib
        import io

        import sync_termin

        fehler = io.StringIO()
        with contextlib.redirect_stderr(fehler):
            self.assertEqual(sync_termin._postgres_dsn("postgresql://shs:geheim@db/shs"),
                             "postgresql://shs:geheim@db/shs")
        self.assertIn("Prozessliste", fehler.getvalue())

        fehler = io.StringIO()
        with contextlib.redirect_stderr(fehler):
            sync_termin._postgres_dsn("postgresql://shs@db/shs")
        self.assertEqual(fehler.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
