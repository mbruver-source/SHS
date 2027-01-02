"""Tests für die Datensicherung (Export/Import als ZIP, siehe
db_sicherung.py). Reine Logik-/Dateisystem-Tests ohne Qt, im selben Stil wie test_db.py
(unittest, tempfile.TemporaryDirectory) - decken sowohl den unverschlüsselten Weg
(Standard-`zipfile`) als auch den AES-256-verschlüsselten Weg (`pyzipper`) ab."""

import contextlib
import dataclasses
import datetime
import os
import pathlib
import sqlite3
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from unittest.mock import patch

import pyzipper

import checkliste
import db
import db_sicherung
import db_web_basis
import web_beleg
from db import (
    NeuerTeilnehmer,
    add_teilnehmer,
    eintragen_ergebnis,
    init_db,
    list_teilnehmer,
    set_veranstaltung,
)
from db_sicherung import (
    AufhebenFehlgeschlagenError,
    Fassung,
    PasswortFalschError,
    TeilweiseWiederhergestelltError,
    _ist_sicherer_dateiname,
    eindeutigen_dateinamen_finden,
    fassung_im_ordner,
    fassung_in_sicherung,
    fassungen_vergleich,
    sicherung_erstellen,
    sicherung_inhalt,
    sicherung_wiederherstellen,
    was_wegfaellt,
)


def _termin_anlegen(ordner: pathlib.Path, dateiname: str, verein: str = "Testverein") -> pathlib.Path:
    """Legt eine echte, initialisierte Termin-Datei mit einem Teilnehmer an - für die
    Backup-Funktionen genügt eine gültige .sqlite-Datei, der genaue Inhalt spielt keine
    Rolle, nur dass sie existiert."""
    pfad = ordner / dateiname
    conn = init_db(str(pfad))
    set_veranstaltung(conn, verein=verein, datum="2026-09-19")
    add_teilnehmer(conn, NeuerTeilnehmer(
        nachname="Muster", vorname="Max", rufname_hund="Bello", art="ED", stufe=1, disziplin="Flächensuche"))
    conn.close()
    return pfad


def _beschaedigtes_zip_schreiben(zip_pfad: str) -> None:
    """Schreibt ein ZIP mit einem unkomprimierten Eintrag und verändert danach ein Byte
    seines Inhalts - das ZIP bleibt lesbar, der Eintrag scheitert an der Prüfsumme."""
    inhalt = b"SQLite format 3\0" + b"x" * 100
    with zipfile.ZipFile(zip_pfad, "w", compression=zipfile.ZIP_STORED) as zf:
        zf.writestr("a.sqlite", inhalt)
    daten = bytearray(pathlib.Path(zip_pfad).read_bytes())
    stelle = daten.index(inhalt) + 50
    daten[stelle] ^= 0xFF
    pathlib.Path(zip_pfad).write_bytes(bytes(daten))


class TestSicherungErstellen(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmpdir.name)
        self.ordner = basis / "termine"
        self.ordner.mkdir()
        self.ziel_ordner = basis

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_zusaetzlicher_termin_ausserhalb_wird_mitgesichert(self):
        """Desktop-Prüfung 14.10.2026, Teil 7 Nr. 1: der geöffnete Termin vom USB-Stick;
        ein gleichnamiger Termin im Ordner bleibt erhalten, derselbe nicht doppelt."""
        _termin_anlegen(self.ordner, "a.sqlite")
        stick = self.ziel_ordner / "stick"
        stick.mkdir()
        _termin_anlegen(stick, "a.sqlite")
        _termin_anlegen(stick, "b.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")

        anzahl = sicherung_erstellen(
            ziel, ordner=self.ordner,
            zusaetzliche=[str(stick / "a.sqlite"), str(stick / "b.sqlite"), str(self.ordner / "a.sqlite")],
        )

        self.assertEqual(anzahl, 3)
        with zipfile.ZipFile(ziel) as zf:
            self.assertEqual(sorted(zf.namelist()), ["a (2).sqlite", "a.sqlite", "b.sqlite"])

    def test_zusaetzlicher_termin_bekommt_wiederherstellbaren_namen(self):
        """Verifikation A11: andere Endung bzw. Gerätename -> Name, den das Wiederherstellen
        auch anbietet."""
        stick = self.ziel_ordner / "stick"
        stick.mkdir()
        _termin_anlegen(stick, "termin.db")
        _termin_anlegen(stick, "CON.x")
        ziel = str(self.ziel_ordner / "sicherung.zip")
        sicherung_erstellen(ziel, ordner=self.ordner,
                            zusaetzliche=[str(stick / "termin.db"), str(stick / "CON.x")])
        self.assertEqual(sicherung_inhalt(ziel), ["Termin.sqlite", "termin.db.sqlite"])

    def test_nur_zusaetzlicher_termin_bei_leerem_ordner(self):
        stick = self.ziel_ordner / "stick"
        stick.mkdir()
        _termin_anlegen(stick, "x.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")
        self.assertEqual(sicherung_erstellen(ziel, ordner=self.ordner, zusaetzliche=[str(stick / "x.sqlite")]), 1)

    def test_nicht_unterstuetztes_verfahren_wird_zu_valueerror(self):
        """Desktop-Prüfung 14.10.2026, Teil 7 Nr. 11: NotImplementedError beim Lesen eines
        Eintrags (fremdes Komprimierungsverfahren) ergibt eine verständliche Meldung."""
        _termin_anlegen(self.ordner, "a.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")
        sicherung_erstellen(ziel, ordner=self.ordner)

        def nicht_unterstuetzt(*_a, **_k):
            raise NotImplementedError("That compression method is not supported")

        with patch.object(pyzipper.AESZipFile, "open", nicht_unterstuetzt):  # seit D-3 wird über open gelesen
            with self.assertRaisesRegex(ValueError, "nicht unterstützt"):
                sicherung_inhalt(ziel)

    def test_ohne_passwort_erzeugt_normales_lesbares_zip(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        _termin_anlegen(self.ordner, "b.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")

        anzahl = sicherung_erstellen(ziel, ordner=self.ordner)

        self.assertEqual(anzahl, 2)
        with zipfile.ZipFile(ziel) as zf:
            self.assertEqual(sorted(zf.namelist()), ["a.sqlite", "b.sqlite"])

    def test_vergleichsbasis_zum_web_ist_dabei(self):
        """Was das Programm zuletzt im Web gesehen hat, gehört zur Termin-Datei: Nach dem Einspielen passt es zu deren Werten."""
        import db

        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        conn = init_db(str(pfad))
        db.basis_schreiben(conn, "kennung", {7: db.Basiszeile(1, {"dq": (1, None)})})
        conn.commit()
        erwartet = db.basis_lesen(conn)
        conn.close()
        ziel = str(self.ziel_ordner / "sicherung.zip")
        sicherung_erstellen(ziel, ordner=self.ordner)
        pfad.unlink()
        sicherung_wiederherstellen(ziel, {"a.sqlite": "a.sqlite"}, ordner=self.ordner)
        conn = init_db(str(pfad))
        danach = db.basis_lesen(conn)
        conn.close()
        self.assertEqual(len(erwartet["kennung"]), 1)
        self.assertEqual(danach, erwartet)

    def test_mit_passwort_erzeugt_verschluesseltes_zip(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")

        sicherung_erstellen(ziel, passwort="geheim123", ordner=self.ordner)

        # Ohne Passwort ist der Inhalt nicht lesbar (Datei ist verschlüsselt).
        with pyzipper.AESZipFile(ziel) as zf:
            with self.assertRaises(RuntimeError):
                zf.read("a.sqlite")

        # Mit dem richtigen Passwort schon.
        with pyzipper.AESZipFile(ziel) as zf:
            zf.setpassword(b"geheim123")
            daten = zf.read("a.sqlite")
        self.assertGreater(len(daten), 0)

    def test_nur_ausgewaehlte_dateien(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        _termin_anlegen(self.ordner, "b.sqlite")
        ziel = str(self.ziel_ordner / "sicherung.zip")

        anzahl = sicherung_erstellen(ziel, nur_dateien=["a.sqlite"], ordner=self.ordner)

        self.assertEqual(anzahl, 1)
        with zipfile.ZipFile(ziel) as zf:
            self.assertEqual(zf.namelist(), ["a.sqlite"])

    def test_leerer_ordner_wirft_value_error(self):
        ziel = str(self.ziel_ordner / "sicherung.zip")
        with self.assertRaises(ValueError):
            sicherung_erstellen(ziel, ordner=self.ordner)

    def test_hinterlaesst_keine_temporaeren_dateien(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(str(self.ziel_ordner / "sicherung.zip"), ordner=self.ordner)
        self.assertEqual(sorted(p.name for p in self.ziel_ordner.iterdir()), ["sicherung.zip", "termine"])

    def test_abbruch_laesst_vorhandene_sicherung_unveraendert(self):
        """QS-Prüfung 07.10.2026, Befund 2: Scheitert das Schreiben mittendrin (z. B.
        voller USB-Stick), bleibt eine gleichnamige ältere Sicherung byte-gleich erhalten,
        statt durch ein gültig aussehendes, unvollständiges ZIP ersetzt zu werden. Ohne
        Passwort schreibt zipfile, mit Passwort pyzipper - beide Wege werden geprüft."""
        _termin_anlegen(self.ordner, "a.sqlite")
        _termin_anlegen(self.ordner, "b.sqlite")
        ziel = self.ziel_ordner / "sicherung.zip"

        for passwort, zip_klasse in ((None, zipfile.ZipFile), ("geheim123", pyzipper.zipfile.ZipFile)):
            with self.subTest(passwort=passwort):
                sicherung_erstellen(str(ziel), passwort=passwort, ordner=self.ordner)
                vorher = ziel.read_bytes()

                original_write = zip_klasse.writestr
                aufrufe = []

                def write_mit_fehler(zf, *args, _original=original_write, _aufrufe=aufrufe, **kwargs):
                    _aufrufe.append(args)
                    if len(_aufrufe) == 2:
                        raise OSError(28, "No space left on device")
                    return _original(zf, *args, **kwargs)

                # Gesichert wird als Momentaufnahme über writestr (offene Punkte O1).
                with patch.object(zip_klasse, "writestr", write_mit_fehler):
                    with self.assertRaises(OSError):
                        sicherung_erstellen(str(ziel), passwort=passwort, ordner=self.ordner)

                self.assertEqual(len(aufrufe), 2)
                self.assertEqual(ziel.read_bytes(), vorher)
                self.assertEqual(sorted(p.name for p in self.ziel_ordner.iterdir()), ["sicherung.zip", "termine"])


class TestSicherungMomentaufnahme(unittest.TestCase):
    """Offene Punkte O1 (Marco 18.10.2026): Termine kommen als stimmige Momentaufnahme ins
    ZIP; was sich so nicht lesen lässt, wird roh samt Rücksprung-Datei gesichert, ohne die
    Quelle anzufassen."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmpdir.name)
        self.ordner = basis / "termine"
        self.ordner.mkdir()
        self.ziel = basis / "sicherung.zip"
        self.zurueck = basis / "zurueck"
        self.zurueck.mkdir()

    def tearDown(self):
        self._tmpdir.cleanup()

    def _halb_geschrieben(self, pfad: pathlib.Path) -> None:
        """Absturz mitten im Speichern (Muster aus test_db): Journal bleibt liegen."""
        import subprocess
        import sys
        skript = (
            "import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1]); "
            "c.execute(\"PRAGMA journal_mode=DELETE\"); c.execute('PRAGMA cache_size=2'); c.execute('BEGIN'); "
            "c.execute(\"UPDATE veranstaltung SET verein = 'halb'\"); "
            "c.execute(\"INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe) "
            "SELECT 'x', 'y', 'z', 'DK', 1 FROM (WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n "
            "WHERE i < 3000) SELECT i FROM n)\"); os._exit(0)"
        )
        subprocess.run([sys.executable, "-c", skript, str(pfad)], check=False)
        if not os.path.exists(f"{pfad}-journal"):
            self.skipTest("kein Journal entstanden (Cache groß genug)")

    def _aus_zip_lesen(self, name: str) -> tuple[str, int, str]:
        """Verein, Teilnehmerzahl und quick_check der Datei `name` aus der Sicherung."""
        import sqlite3
        from contextlib import closing
        datei = self.zurueck / name
        with zipfile.ZipFile(self.ziel) as zf:
            datei.write_bytes(zf.read(name))
        with closing(sqlite3.connect(datei)) as conn:
            return (
                conn.execute("SELECT verein FROM veranstaltung").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM teilnehmer").fetchone()[0],
                conn.execute("PRAGMA quick_check").fetchone()[0],
            )

    def test_offene_fremde_transaktion_ist_nicht_in_der_sicherung(self):
        import sqlite3
        from contextlib import closing
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        with closing(sqlite3.connect(pfad)) as andere:
            andere.execute("BEGIN")
            andere.execute("UPDATE veranstaltung SET verein = 'ungespeichert'")
            roh = []
            self.assertEqual(sicherung_erstellen(str(self.ziel), ordner=self.ordner, roh_gesichert=roh), 1)
            andere.rollback()
        self.assertEqual(roh, [])
        self.assertEqual(self._aus_zip_lesen("a.sqlite"), ("Testverein", 1, "ok"))

    def test_liegengebliebenes_journal_wird_roh_mitgesichert_und_zurueckgeschrieben(self):
        from contextlib import closing
        from db import get_veranstaltung, termin_oeffnen
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        self._halb_geschrieben(pfad)
        quelle_vorher = pfad.read_bytes()
        journal_vorher = pathlib.Path(f"{pfad}-journal").read_bytes()

        roh = []
        sicherung_erstellen(str(self.ziel), ordner=self.ordner, roh_gesichert=roh)

        self.assertEqual(roh, ["a.sqlite"])
        with zipfile.ZipFile(self.ziel) as zf:
            self.assertEqual(sorted(zf.namelist()), ["a.sqlite", "a.sqlite-journal"])
        # Die Quelle bleibt unberührt (kein Zurückspielen beim Sichern).
        self.assertEqual(pfad.read_bytes(), quelle_vorher)
        self.assertEqual(pathlib.Path(f"{pfad}-journal").read_bytes(), journal_vorher)
        # Die Rücksprung-Datei erscheint nicht als eigener Termin ...
        self.assertEqual(sicherung_inhalt(str(self.ziel)), ["a.sqlite"])
        # ... wird aber mit zurückgeschrieben, sodass der letzte gespeicherte Stand gilt.
        geschrieben = sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertEqual(geschrieben, ["neu.sqlite"])
        self.assertTrue((self.zurueck / "neu.sqlite-journal").exists())
        with closing(termin_oeffnen(str(self.zurueck / "neu.sqlite"))) as conn:
            self.assertEqual(get_veranstaltung(conn)["verein"], "Testverein")

    def test_journal_mit_verweis_in_der_sicherung_wird_abgelehnt(self):
        """Sicherheitskorrektur D-2: Eine Sicherung mit einem Journal mit Verweis auf eine weitere
        Datei wird abgelehnt, bevor ein Termin ersetzt ist; die weitere Datei bleibt unberührt."""
        from db_testhilfen import journal_mit_verweis_schreiben
        fremd = self.zurueck / "fremd.txt"
        fremd.write_bytes(b"erfundene Daten, keine Termin-Datei\n" * 20)
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        journal = journal_mit_verweis_schreiben(pfad, fremd)
        with zipfile.ZipFile(self.ziel, "w") as zf:
            zf.write(pfad, arcname="a.sqlite")
            zf.write(journal, arcname="a.sqlite-journal")
        with self.assertRaises(ValueError) as fehler:
            sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertIn("Verweis", str(fehler.exception))
        self.assertEqual(sorted(p.name for p in self.zurueck.iterdir()), ["fremd.txt"])
        self.assertEqual(fremd.read_bytes(), b"erfundene Daten, keine Termin-Datei\n" * 20)

    def test_zip_eintrag_mit_zu_kleiner_groessenangabe_wird_nicht_entpackt(self):
        """Sicherheitskorrektur D-3: Das Lesen bricht ab, sobald mehr Bytes kommen als im ZIP-Verzeichnis
        stehen; der Arbeitsspeicher bleibt klein, auch wenn der Datenstrom sehr groß wäre."""
        import struct
        import tracemalloc

        echt, angeblich = 60 * 1024 * 1024, 1000
        for verfahren in (zipfile.ZIP_DEFLATED, zipfile.ZIP_LZMA, zipfile.ZIP_BZIP2):
            with self.subTest(verfahren=verfahren):
                with zipfile.ZipFile(self.ziel, "w", verfahren) as zf:
                    zf.writestr("termin.sqlite", bytes(echt))
                roh = bytearray(self.ziel.read_bytes())
                zentral = roh.rfind(b"PK\x01\x02")
                self.assertEqual(struct.unpack_from("<I", roh, zentral + 24)[0], echt)
                struct.pack_into("<I", roh, zentral + 24, angeblich)  # Zentralverzeichnis: unkomprimierte Größe
                lokal = roh.find(b"PK\x03\x04")
                struct.pack_into("<I", roh, lokal + 22, angeblich)  # lokaler Kopf
                self.ziel.write_bytes(bytes(roh))
                tracemalloc.start()
                try:
                    with self.assertRaises(ValueError) as fehler:
                        sicherung_inhalt(str(self.ziel))
                    spitze = tracemalloc.get_traced_memory()[1]
                finally:
                    tracemalloc.stop()
                # DEFLATE: zipfile kürzt selbst auf die angegebene Größe, die Prüfsumme schlägt an.
                self.assertRegex(str(fehler.exception), "größer als angegeben|beschädigt")
                self.assertLess(spitze, 30 * 1024 * 1024)

    def test_gefaehrliche_windows_dateinamen_werden_abgelehnt(self):
        """Sicherheitskorrektur D-4: Punkt oder Leerzeichen am Ende, hochgestellte Ziffern bei COM/LPT und
        CONIN$/CONOUT$ gelten als unsicher; normale Namen bleiben erlaubt."""
        hoch1, hoch2, hoch3 = chr(0xB9), chr(0xB2), chr(0xB3)
        for name in ("termin.sqlite.", "termin.sqlite ", f"COM{hoch1}.sqlite", f"lpt{hoch2}.sqlite",
                     f"COM{hoch3}", "CONIN$.sqlite", "conout$.sqlite", "CON.sqlite", "nul.sqlite"):
            with self.subTest(name=name):
                self.assertFalse(_ist_sicherer_dateiname(name))
        for name in ("termin.sqlite", "Termin (2).sqlite", "2026-11-20_Verein-Muster.sqlite", "COM10.sqlite",
                     "console.sqlite"):
            with self.subTest(name=name):
                self.assertTrue(_ist_sicherer_dateiname(name))

    def test_journal_mit_verweis_kommt_nicht_in_eine_neue_sicherung(self):
        """D-2: Ein solches Journal neben einer Termin-Datei wird nicht mitgesichert, damit die
        Sicherung wiederherstellbar bleibt; die Quelle bleibt unberührt."""
        from db_testhilfen import journal_mit_verweis_schreiben
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        journal = journal_mit_verweis_schreiben(pfad, self.zurueck / "fremd.txt")
        journal_vorher = journal.read_bytes()
        roh = []
        sicherung_erstellen(str(self.ziel), ordner=self.ordner, roh_gesichert=roh)
        with zipfile.ZipFile(self.ziel) as zf:
            self.assertEqual(zf.namelist(), ["a.sqlite"])
        self.assertEqual(journal.read_bytes(), journal_vorher)

    def test_gesperrte_datei_wird_ohne_endloses_warten_roh_gesichert(self):
        """Verifikation O1: backup() wartete bei einer exklusiv gesperrten Quelle endlos. Gemessen wird deshalb nicht die Dauer (auf einem
        ausgelasteten Rechner zu lang), sondern dass es endet, solange die Sperre noch besteht."""
        import sqlite3
        import threading
        from contextlib import closing
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        with closing(sqlite3.connect(pfad)) as andere:
            andere.execute("BEGIN EXCLUSIVE")
            andere.execute("UPDATE veranstaltung SET verein = 'gesperrt'")
            roh, fehler = [], []

            def sichern():
                try:
                    sicherung_erstellen(str(self.ziel), ordner=self.ordner, roh_gesichert=roh)
                except BaseException as e:  # noqa: BLE001 - gehört in den Test, nicht in den Thread
                    fehler.append(e)

            faden = threading.Thread(target=sichern, daemon=True)
            faden.start()
            faden.join(180)
            wartet_noch = faden.is_alive()
            andere.rollback()  # auch dann, damit der Thread die Dateien loslässt
            faden.join(180)
        self.assertFalse(wartet_noch, "wartet, solange die Datei gesperrt ist")
        self.assertEqual(fehler, [])
        self.assertEqual(roh, ["a.sqlite"])

    def test_scheitert_das_zurueckschreiben_des_journals_bleibt_kein_halber_termin(self):
        """QS 19.10.2026: Termin-Datei und Journal werden als Einheit ersetzt."""
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        self._halb_geschrieben(pfad)
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        echt = os.replace
        aufrufe = []

        def journal_scheitert(quelle, ziel):
            aufrufe.append(ziel)
            if str(ziel).endswith("-journal") and not str(quelle).endswith(".alt"):
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", journal_scheitert):
            with self.assertRaises(PermissionError):
                sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertEqual([pathlib.Path(z).name for z in aufrufe], ["neu.sqlite", "neu.sqlite-journal"])
        self.assertEqual(list(self.zurueck.iterdir()), [])

    def test_scheitert_das_journal_kommen_alter_termin_und_altes_journal_zurueck(self):
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        self._halb_geschrieben(pfad)
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        alt = _termin_anlegen(self.zurueck, "neu.sqlite", verein="Alter Stand")
        self._halb_geschrieben(alt)
        vorher = {p.name: p.read_bytes() for p in self.zurueck.iterdir()}
        echt = os.replace

        def journal_scheitert(quelle, ziel):
            if str(ziel).endswith("-journal") and str(quelle).endswith(".tmp"):
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", journal_scheitert):
            with self.assertRaises(PermissionError):
                sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertEqual({p.name: p.read_bytes() for p in self.zurueck.iterdir()}, vorher)

    def test_zweiter_termin_scheitert_erster_bleibt_vollstaendig(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        _termin_anlegen(self.ordner, "b.sqlite")
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        echt = os.replace

        def b_gesperrt(quelle, ziel):
            if pathlib.Path(ziel).name == "b.sqlite":
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", b_gesperrt):
            with self.assertRaises(TeilweiseWiederhergestelltError) as kontext:
                sicherung_wiederherstellen(
                    str(self.ziel), {"a.sqlite": "a.sqlite", "b.sqlite": "b.sqlite"}, ordner=self.zurueck)
        self.assertEqual(kontext.exception.geschrieben, ["a.sqlite"])
        self.assertEqual(sorted(p.name for p in self.zurueck.iterdir()), ["a.sqlite"])

    def test_nicht_loeschbare_temp_datei_verdeckt_den_teilfehler_nicht(self):
        """27.12.2026: Hält z. B. ein Virenscanner die Temp-Datei fest, bleibt die Meldung, was schon ersetzt ist."""
        for name in ("a.sqlite", "b.sqlite"):
            _termin_anlegen(self.ordner, name)
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        ersetzen, loeschen = os.replace, os.remove

        def b_gesperrt(quelle, ziel):
            if pathlib.Path(ziel).name == "b.sqlite":
                raise PermissionError(13, "gesperrt", str(ziel))
            ersetzen(quelle, ziel)

        def temp_gesperrt(pfad):
            if str(pfad).endswith(".tmp"):
                raise PermissionError(13, "gesperrt", str(pfad))
            loeschen(pfad)

        with patch("db_sicherung.os.replace", b_gesperrt), patch("db_sicherung.os.remove", temp_gesperrt):
            with self.assertRaises(TeilweiseWiederhergestelltError) as kontext:
                sicherung_wiederherstellen(
                    str(self.ziel), {"a.sqlite": "a.sqlite", "b.sqlite": "b.sqlite"}, ordner=self.zurueck)
        self.assertEqual(kontext.exception.geschrieben, ["a.sqlite"])

    def test_einspruch_vor_dem_ersetzen_aendert_nichts(self):
        for name in ("a.sqlite", "b.sqlite"):
            _termin_anlegen(self.ordner, name)
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        (self.zurueck / "a.sqlite").write_text("alt")
        gesehen = []

        def einspruch():
            gesehen.append(sorted(p.suffix for p in self.zurueck.iterdir()))
            raise RuntimeError("geändert")

        with self.assertRaisesRegex(RuntimeError, "geändert"):
            sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "a.sqlite", "b.sqlite": "b.sqlite"},
                                       ordner=self.zurueck, vor_dem_ersetzen=einspruch)
        self.assertEqual(gesehen, [[".sqlite", ".tmp", ".tmp"]])  # erst, wenn alles entpackt ist
        self.assertEqual({p.name: p.read_text() for p in self.zurueck.iterdir()}, {"a.sqlite": "alt"})

    def test_altes_journal_am_ziel_wird_beim_wiederherstellen_entfernt(self):
        """Marco 19.10.2026: SQLite würde ein altes Journal neben dem Ziel sonst auf die
        wiederhergestellte Datei zurückspielen."""
        from contextlib import closing
        from db import get_veranstaltung, termin_oeffnen
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        alt = _termin_anlegen(self.zurueck, "neu.sqlite")
        self._halb_geschrieben(alt)

        geschrieben = sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)

        self.assertEqual(geschrieben, ["neu.sqlite"])
        self.assertEqual(sorted(p.name for p in self.zurueck.iterdir()), ["neu.sqlite"])
        with closing(termin_oeffnen(str(self.zurueck / "neu.sqlite"))) as conn:
            self.assertEqual(get_veranstaltung(conn)["verein"], "Testverein")

    def test_scheitert_das_ersetzen_bleibt_das_alte_journal_erhalten(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        alt = _termin_anlegen(self.zurueck, "neu.sqlite")
        self._halb_geschrieben(alt)
        vorher = {p.name: p.read_bytes() for p in self.zurueck.iterdir()}
        echt = os.replace

        def termin_gesperrt(quelle, ziel):
            if pathlib.Path(ziel).name == "neu.sqlite":
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", termin_gesperrt):
            with self.assertRaises(PermissionError):
                sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertEqual({p.name: p.read_bytes() for p in self.zurueck.iterdir()}, vorher)

    def test_scheitert_auch_das_zurueckholen_kommen_die_uebrigen_zurueck(self):
        """Vor-Build-Verifikation 19.10.2026: Scheitert beim Rückweg das Zurückholen einer
        Datei, kommen die anderen trotzdem zurück, und gemeldet wird der ursprüngliche Fehler."""
        pfad = _termin_anlegen(self.ordner, "a.sqlite")
        self._halb_geschrieben(pfad)
        sicherung_erstellen(str(self.ziel), ordner=self.ordner)
        alt = _termin_anlegen(self.zurueck, "neu.sqlite", verein="Alter Stand")
        self._halb_geschrieben(alt)
        termin_vorher = alt.read_bytes()
        journal_vorher = pathlib.Path(f"{alt}-journal").read_bytes()
        echt = os.replace

        def scheitert(quelle, ziel):
            quelle, ziel = str(quelle), str(ziel)
            if ziel.endswith("-journal") and quelle.endswith(".tmp"):
                raise PermissionError(13, "Journal gesperrt", ziel)
            if ziel.endswith("neu.sqlite") and quelle.endswith(".alt"):
                raise PermissionError(13, "Zurückholen gesperrt", ziel)
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", scheitert):
            with self.assertRaises(PermissionError) as kontext:
                sicherung_wiederherstellen(str(self.ziel), {"a.sqlite": "neu.sqlite"}, ordner=self.zurueck)
        self.assertEqual(kontext.exception.strerror, "Journal gesperrt")
        self.assertEqual(pathlib.Path(f"{alt}-journal").read_bytes(), journal_vorher)
        beiseite = [p for p in self.zurueck.iterdir() if p.name.endswith(".alt")]
        self.assertEqual([p.read_bytes() for p in beiseite], [termin_vorher])

    def test_nicht_lesbare_datei_wird_roh_gesichert(self):
        _termin_anlegen(self.ordner, "gut.sqlite")
        kaputt = self.ordner / "kaputt.sqlite"
        kaputt.write_bytes(b"keine Datenbank " * 64)

        roh = []
        self.assertEqual(sicherung_erstellen(str(self.ziel), ordner=self.ordner, roh_gesichert=roh), 2)

        self.assertEqual(roh, ["kaputt.sqlite"])
        with zipfile.ZipFile(self.ziel) as zf:
            self.assertEqual(zf.read("kaputt.sqlite"), kaputt.read_bytes())
            self.assertEqual(sorted(zf.namelist()), ["gut.sqlite", "kaputt.sqlite"])
        self.assertEqual(self._aus_zip_lesen("gut.sqlite"), ("Testverein", 1, "ok"))


class TestSicherungInhalt(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmpdir.name)
        self.ordner = basis / "termine"
        self.ordner.mkdir()
        self.zip_pfad = str(basis / "sicherung.zip")
        self._basis = basis

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_liefert_sortierte_dateinamen(self):
        _termin_anlegen(self.ordner, "b.sqlite")
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)

        self.assertEqual(sicherung_inhalt(self.zip_pfad), ["a.sqlite", "b.sqlite"])

    def test_ignoriert_nicht_sqlite_eintraege(self):
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("liesmich.txt", "kein Termin")
            zf.writestr("a.sqlite", "fake-inhalt")
        self.assertEqual(sicherung_inhalt(self.zip_pfad), ["a.sqlite"])

    def test_ohne_termin_dateien_wirft_value_error(self):
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("liesmich.txt", "kein Termin")
        with self.assertRaises(ValueError):
            sicherung_inhalt(self.zip_pfad)

    def test_verschluesselt_ohne_passwortangabe_wirft_passwortfehler(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, passwort="geheim123", ordner=self.ordner)

        with self.assertRaises(PasswortFalschError):
            sicherung_inhalt(self.zip_pfad)

    def test_mit_falschem_passwort_wirft_passwortfehler(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, passwort="geheim123", ordner=self.ordner)

        with self.assertRaises(PasswortFalschError):
            sicherung_inhalt(self.zip_pfad, passwort="falsch")

    def test_mit_richtigem_passwort_liefert_dateinamen(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, passwort="geheim123", ordner=self.ordner)

        self.assertEqual(sicherung_inhalt(self.zip_pfad, passwort="geheim123"), ["a.sqlite"])

    def test_ungueltige_datei_wirft_value_error(self):
        kaputt = str(self._basis / "kaputt.zip")
        pathlib.Path(kaputt).write_text("das ist kein ZIP")
        with self.assertRaises(ValueError):
            sicherung_inhalt(kaputt)

    def test_pfad_traversal_eintraege_werden_herausgefiltert(self):
        """QS-Fund (19./20.09.): Ein ZIP-Eintragsname mit Pfadanteilen (z.B.
        '../../wichtig.sqlite') darf dem Nutzer gar nicht erst als vermeintlicher
        Termin zur Auswahl angeboten werden - sonst würde er unverändert als Zielname
        beim Wiederherstellen verwendet und könnte eine Datei außerhalb des
        Termine-Ordners schreiben."""
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("../../boese.sqlite", "fake-inhalt")
            zf.writestr("unterordner/auch_boese.sqlite", "fake-inhalt")
            zf.writestr("a.sqlite", "fake-inhalt")
        self.assertEqual(sicherung_inhalt(self.zip_pfad), ["a.sqlite"])

    def test_beschaedigter_eintrag_wird_als_beschaedigt_gemeldet(self):
        """Marco 07.10.2026 (Nachtrag zur Verifikation): Lässt sich das ZIP öffnen, ein
        Eintrag aber nicht fehlerfrei lesen, lautet die Meldung "beschädigt" statt "keine
        gültige ZIP-Datei" - beim Prüfen des Inhalts wie beim Wiederherstellen."""
        _beschaedigtes_zip_schreiben(self.zip_pfad)
        with self.assertRaisesRegex(ValueError, "beschädigt"):
            sicherung_inhalt(self.zip_pfad)
        with self.assertRaisesRegex(ValueError, "beschädigt"):
            sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ordner)
        self.assertEqual(list(self.ordner.iterdir()), [])

    def test_entpackfehler_wird_als_beschaedigt_gemeldet(self):
        """Wie oben, für Fehler des Entpackers (zlib/lzma) statt der Prüfsumme."""
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        with patch.object(pyzipper.AESZipFile, "open", side_effect=zlib.error("invalid stored block lengths")):
            with self.assertRaisesRegex(ValueError, "beschädigt"):
                sicherung_inhalt(self.zip_pfad)

    def test_jedes_verfaelschte_byte_ergibt_eine_verstaendliche_meldung(self):
        """Funktionstest 02.01.2027: Manche Schäden kamen als EOFError, struct.error, AttributeError oder KeyError an."""
        _termin_anlegen(self.ordner, "a.sqlite")
        for passwort in (None, "geheim"):
            sicherung_erstellen(self.zip_pfad, passwort=passwort, ordner=self.ordner)
            heil = pathlib.Path(self.zip_pfad).read_bytes()
            for stelle in (*range(0, 60), *range(-150, 0)):
                for wert in (0, 127, 255):
                    daten = bytearray(heil)
                    daten[stelle] = wert
                    pathlib.Path(self.zip_pfad).write_bytes(daten)
                    with self.subTest(passwort=passwort, stelle=stelle, wert=wert):
                        with contextlib.suppress(ValueError, PasswortFalschError):
                            sicherung_inhalt(self.zip_pfad, passwort)
                        with contextlib.suppress(ValueError, PasswortFalschError, KeyError):  # KeyError: Eintrag heißt jetzt anders
                            sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "b.sqlite"}, passwort, ordner=self.ordner)

    def test_folgefehler_beim_lesen_heissen_beschaedigt(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        for fehler in (EOFError(), struct.error("unpack"), AttributeError("x"), OSError(22, "Invalid argument")):
            with self.subTest(fehler=fehler), patch.object(pyzipper.AESZipFile, "open", side_effect=fehler):
                with self.assertRaisesRegex(ValueError, "beschädigt"):
                    sicherung_inhalt(self.zip_pfad)

    def test_fehlende_oder_gesperrte_sicherung_bleibt_ein_dateifehler(self):
        with self.assertRaises(FileNotFoundError):
            sicherung_inhalt(str(self.ordner / "fehlt.zip"))
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        with patch.object(pyzipper.AESZipFile, "open", side_effect=OSError(5, "Stick abgezogen")), self.assertRaises(OSError):
            sicherung_inhalt(self.zip_pfad)

    def test_zip_nur_mit_traversal_eintraegen_wirft_value_error(self):
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("../../boese.sqlite", "fake-inhalt")
        with self.assertRaises(ValueError):
            sicherung_inhalt(self.zip_pfad)


class TestVermerkInDerSicherung(unittest.TestCase):
    """Ein wiederhergestellter Termin meldet nicht „keine Datensicherung“ (Nacharbeit zu Marco 24.12.2026, 15/24)."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        basis = pathlib.Path(self._tmpdir.name)
        self.ordner = basis / "termine"
        self.ordner.mkdir()
        self.zip_pfad = str(basis / "s.zip")

    def _vermerk(self, name: str):
        """(Tag der Sicherung, Stand unverändert?) nach dem Öffnen."""
        conn = init_db(str(self.ordner / name))
        try:
            veranstaltung = db.get_veranstaltung(conn)
            return (checkliste.ausdrucke_lesen(veranstaltung).get("sicherung"),
                    checkliste.sicherung_stand(veranstaltung) == db.termin_stand(conn))
        finally:
            conn.close()

    def _aendern(self, name: str, sql: str) -> None:
        with contextlib.closing(sqlite3.connect(self.ordner / name)) as conn:
            conn.execute(sql)
            conn.commit()

    def test_ueberschreiben_und_kopie_auch_mit_passwort(self):
        heute = datetime.date.today()
        for passwort in (None, "geheim"):
            with self.subTest(passwort=passwort):
                original = _termin_anlegen(self.ordner, "a.sqlite")
                _termin_anlegen(self.ordner, "b.sqlite")
                vorher = original.read_bytes()
                sicherung_erstellen(self.zip_pfad, passwort=passwort, ordner=self.ordner)
                self.assertEqual(original.read_bytes(), vorher)  # der Termin selbst bleibt unberührt
                self._aendern("a.sqlite", "UPDATE teilnehmer SET vorname = 'Neu'")
                andere = (self.ordner / "b.sqlite").read_bytes()
                sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "kopie.sqlite"}, passwort, self.ordner)
                sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, passwort, self.ordner)
                self.assertEqual((self.ordner / "b.sqlite").read_bytes(), andere)
                for name in ("a.sqlite", "kopie.sqlite"):
                    self.assertEqual(self._vermerk(name), (heute, True))
                self._aendern("a.sqlite", "UPDATE teilnehmer SET vorname = 'Neu'")
                self.assertEqual(self._vermerk("a.sqlite"), (heute, False))
                for datei in self.ordner.iterdir():
                    datei.unlink()

    def test_aeltere_datei_ohne_die_spalte_bleibt_wie_sie_ist(self):
        _termin_anlegen(self.ordner, "alt.sqlite")
        self._aendern("alt.sqlite", "ALTER TABLE veranstaltung DROP COLUMN ausdrucke")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        sicherung_wiederherstellen(self.zip_pfad, {"alt.sqlite": "neu.sqlite"}, ordner=self.ordner)
        self.assertEqual(self._vermerk("neu.sqlite"), (None, False))

    def test_nicht_lesbare_datei_kommt_unveraendert_zurueck(self):
        (self.ordner / "kaputt.sqlite").write_bytes(b"kein Termin")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        sicherung_wiederherstellen(self.zip_pfad, {"kaputt.sqlite": "neu.sqlite"}, ordner=self.ordner)
        self.assertEqual((self.ordner / "neu.sqlite").read_bytes(), b"kein Termin")

    def test_vermerk_der_sicherung_mit_arbeitsgrenze(self):
        """An der Grenze kommt der Termin ohne Vermerk, aber vollständig ins ZIP."""
        _termin_anlegen(self.ordner, "a.sqlite")
        roh: list[str] = []
        with patch("db_termine._LESE_HOECHSTSCHRITTE", 0), patch("db_termine._LESE_SCHRITTWEITE", 1):
            sicherung_erstellen(self.zip_pfad, ordner=self.ordner, roh_gesichert=roh)
        self.assertEqual(roh, [])
        sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "neu.sqlite"}, ordner=self.ordner)
        with (contextlib.closing(sqlite3.connect(self.ordner / "a.sqlite")) as alt,
              contextlib.closing(sqlite3.connect(self.ordner / "neu.sqlite")) as neu):
            self.assertEqual(list(neu.iterdump()), list(alt.iterdump()))
        self.assertEqual(self._vermerk("neu.sqlite"), (None, False))

    def test_grosser_termin_bleibt_weit_unter_der_arbeitsgrenze(self):
        """Fast 1000 Starts mit Ergebnissen: höchstens ein Drittel der Grenze."""
        import db_termine  # noqa: PLC0415
        _termin_anlegen(self.ordner, "a.sqlite")
        with contextlib.closing(init_db(str(self.ordner / "a.sqlite"))) as conn:
            for nummer in range(1, 1000):
                conn.execute("INSERT INTO teilnehmer (nachname, vorname, rufname_hund, art, stufe, disziplin, startnummer)"
                             " VALUES (?, 'V', 'H', 'ED', 1, 'Trümmerfeld', ?)", (f"M{nummer}", nummer))
            conn.execute("INSERT INTO ergebnisse (teilnehmer_id, suche_truemmerfeld, anzeige_truemmerfeld) "
                         "SELECT id, 50, 30 FROM teilnehmer WHERE id NOT IN (SELECT teilnehmer_id FROM ergebnisse)")
            conn.commit()
        with patch("db_termine._LESE_HOECHSTSCHRITTE", db_termine._LESE_HOECHSTSCHRITTE // 3):
            sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "neu.sqlite"}, ordner=self.ordner)
        self.assertEqual(self._vermerk("neu.sqlite"), (datetime.date.today(), True))

    def test_datei_mit_fremdem_trigger_bleibt_ohne_vermerk(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        self._aendern("a.sqlite", "CREATE TRIGGER t AFTER UPDATE ON veranstaltung BEGIN DELETE FROM teilnehmer; END")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "neu.sqlite"}, ordner=self.ordner)
        with contextlib.closing(sqlite3.connect(self.ordner / "neu.sqlite")) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM teilnehmer").fetchone()[0], 1)
        self.assertEqual(self._vermerk("neu.sqlite"), (None, False))

    def test_einzelne_teile_zurueckholen_ist_eine_aenderung(self):
        """Gelöschte Teilnehmer oder Ergebnisse aus einer Kopie: Der Stand weicht von der Sicherung ab, es sei
        denn, er ist danach wieder genau der gesicherte."""
        _termin_anlegen(self.ordner, "a.sqlite")
        with contextlib.closing(init_db(str(self.ordner / "a.sqlite"))) as conn:
            tid = list_teilnehmer(conn)[0]["id"]
            db.eintragen_ergebnis(conn, tid, "Flächensuche", 50, 30)
            kopie = db.teilnehmer_sichern(conn, tid)
            quelle = init_db(":memory:")
            self.addCleanup(quelle.close)
            conn.backup(quelle)
            mit_ergebnis = db.termin_stand(conn)
            db.eintragen_ergebnis(conn, tid, "Flächensuche", 40, 20)
            anderes_ergebnis = db.termin_stand(conn)
            db.ergebnis_werte_wiederherstellen(conn, quelle, [(tid, w) for w in db.ERGEBNIS_WERTE])
            self.assertNotEqual(db.termin_stand(conn), anderes_ergebnis)
            self.assertEqual(db.termin_stand(conn), mit_ergebnis)
            db.delete_teilnehmer(conn, tid)
            geloescht = db.termin_stand(conn)
            self.assertTrue(db.teilnehmer_wiederherstellen(conn, kopie))
            self.assertNotEqual(db.termin_stand(conn), geloescht)
            self.assertEqual(db.termin_stand(conn), mit_ergebnis)


class TestSicherungWiederherstellen(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmpdir.name)
        self.quell_ordner = basis / "quelle"
        self.quell_ordner.mkdir()
        self.ziel_ordner = basis / "ziel"
        self.ziel_ordner.mkdir()
        self.zip_pfad = str(basis / "sicherung.zip")

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_stellt_dateien_im_zielordner_wieder_her(self):
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        _termin_anlegen(self.quell_ordner, "b.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)

        wiederhergestellt = sicherung_wiederherstellen(
            self.zip_pfad, {"a.sqlite": "a.sqlite", "b.sqlite": "b.sqlite"}, ordner=self.ziel_ordner
        )

        self.assertEqual(sorted(wiederhergestellt), ["a.sqlite", "b.sqlite"])
        self.assertTrue((self.ziel_ordner / "a.sqlite").exists())
        self.assertTrue((self.ziel_ordner / "b.sqlite").exists())

    def test_nicht_in_entscheidungen_enthaltene_datei_wird_uebersprungen(self):
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        _termin_anlegen(self.quell_ordner, "b.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)

        wiederhergestellt = sicherung_wiederherstellen(
            self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ziel_ordner
        )

        self.assertEqual(wiederhergestellt, ["a.sqlite"])
        self.assertFalse((self.ziel_ordner / "b.sqlite").exists())

    def test_kann_unter_abweichendem_zielnamen_importieren(self):
        """Entspricht der Option "als Kopie importieren" im Konflikt-Dialog (app.py) -
        die vorhandene Datei bleibt dabei unangetastet."""
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)
        (self.ziel_ordner / "a.sqlite").write_text("bereits vorhanden")

        wiederhergestellt = sicherung_wiederherstellen(
            self.zip_pfad, {"a.sqlite": "a (2).sqlite"}, ordner=self.ziel_ordner
        )

        self.assertEqual(wiederhergestellt, ["a (2).sqlite"])
        self.assertTrue((self.ziel_ordner / "a (2).sqlite").exists())
        self.assertEqual((self.ziel_ordner / "a.sqlite").read_text(), "bereits vorhanden")

    def test_ueberschreibt_bei_gleichem_zielnamen(self):
        """Entspricht der Option "überschreiben" im Konflikt-Dialog (app.py)."""
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)
        (self.ziel_ordner / "a.sqlite").write_text("alter Inhalt")

        sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ziel_ordner)

        # Der wiederhergestellte Inhalt ist eine echte (binäre) SQLite-Datei - deshalb
        # bytes-weise lesen statt read_text() (das an den Binärdaten mit einem
        # UnicodeDecodeError scheitern würde).
        inhalt = (self.ziel_ordner / "a.sqlite").read_bytes()
        self.assertNotEqual(inhalt, b"alter Inhalt")
        self.assertTrue(inhalt.startswith(b"SQLite format 3"))

    def test_wiederherstellung_hinterlaesst_keine_temporaeren_dateien(self):
        """QS-Fund (19./20.09.): sicherung_wiederherstellen() schreibt jede Datei über
        eine temporäre Datei im selben Ordner (siehe Docstring dort) - nach einem
        erfolgreichen Lauf darf davon nichts mehr übrig bleiben, nur die echten
        Zieldateien."""
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)

        sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ziel_ordner)

        self.assertEqual([p.name for p in self.ziel_ordner.iterdir()], ["a.sqlite"])

    def test_unsicherer_zielname_wird_auch_hier_noch_abgelehnt(self):
        """QS-Fund (19./20.09., Path Traversal): sicherung_inhalt() filtert unsichere
        Namen zwar schon vorher heraus (siehe dortigen Test), aber
        sicherung_wiederherstellen() verlässt sich NICHT darauf, dass jeder Aufrufer das
        auch vorschaltet - eine zweite, unabhängige Prüfung hier verhindert, dass ein
        Ziel-Dateiname mit Pfadanteilen (z.B. aus versehentlich unvalidierten
        `entscheidungen`) tatsächlich zu einem Schreibversuch außerhalb des Zielordners
        führt. Simuliert direkt über die `entscheidungen`-Parameter, unabhängig davon,
        wie ein Aufrufer an so einen Namen gekommen wäre."""
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("boese.sqlite", "fake-inhalt")

        with self.assertRaises(ValueError):
            sicherung_wiederherstellen(
                self.zip_pfad, {"boese.sqlite": "../boese.sqlite"}, ordner=self.ziel_ordner
            )
        # Nichts außerhalb des Zielordners geschrieben, und auch keine liegen gebliebene
        # temporäre Datei im Zielordner selbst.
        self.assertEqual(list(self.ziel_ordner.iterdir()), [])
        self.assertFalse((self.ziel_ordner.parent / "boese.sqlite").exists())

    def test_abbruch_beim_schreiben_laesst_vorhandene_datei_unveraendert(self):
        """QS-Fund (19./20.09.): Bricht das Schreiben mittendrin ab (hier simuliert über
        einen Fehler beim abschließenden os.replace(), z.B. wie bei einem Stromausfall
        oder einer vollen Platte), muss die ZUVOR bestehende Termin-Datei unangetastet
        bleiben statt abgeschnitten/korrupt überschrieben zu werden - und es darf keine
        liegen gebliebene temporäre Datei zurückbleiben."""
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.quell_ordner)
        (self.ziel_ordner / "a.sqlite").write_text("alter Inhalt - darf nicht verloren gehen")

        with patch("db_sicherung.os.replace", side_effect=OSError("simulierter Schreibfehler")):
            with self.assertRaises(OSError):
                sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ziel_ordner)

        # Alte Datei unverändert...
        self.assertEqual((self.ziel_ordner / "a.sqlite").read_text(), "alter Inhalt - darf nicht verloren gehen")
        # ...und keine liegen gebliebene .tmp-Datei im Zielordner.
        self.assertEqual([p.name for p in self.ziel_ordner.iterdir()], ["a.sqlite"])

    def test_q1_doppelte_zielnamen_werden_abgelehnt(self):
        """Sicherheitskorrektur Q-1 (07.10.2026), Details folgen."""
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("a.sqlite", "eins")
            zf.writestr("A.sqlite", "zwei")

        with self.assertRaisesRegex(ValueError, "mehrfach"):
            sicherung_wiederherstellen(
                self.zip_pfad, {"a.sqlite": "a.sqlite", "A.sqlite": "A.sqlite"}, ordner=self.ziel_ordner
            )
        self.assertEqual(list(self.ziel_ordner.iterdir()), [])

    def test_lesefehler_ersetzt_noch_keinen_termin(self):
        """QS-Prüfung 07.10.2026, Befund 3: Alle Einträge werden erst vollständig entpackt,
        bevor ein vorhandener Termin ersetzt wird - ein Lesefehler beim zweiten Eintrag
        lässt den ersten Termin unverändert."""
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("a.sqlite", "neu")
        (self.ziel_ordner / "a.sqlite").write_text("alt")

        with self.assertRaises(KeyError):
            sicherung_wiederherstellen(
                self.zip_pfad, {"a.sqlite": "a.sqlite", "fehlt.sqlite": "fehlt.sqlite"}, ordner=self.ziel_ordner
            )
        self.assertEqual((self.ziel_ordner / "a.sqlite").read_text(), "alt")
        self.assertEqual([p.name for p in self.ziel_ordner.iterdir()], ["a.sqlite"])

    def test_abbruch_nach_erstem_ersetzen_nennt_wiederhergestellte_termine(self):
        """QS-Prüfung 07.10.2026, Befund 3: Scheitert das Ersetzen erst beim zweiten
        Termin (z. B. Datei unter Windows gesperrt), nennt die Ausnahme den bereits
        ersetzten ersten Termin. Temporäre Dateien bleiben nicht liegen."""
        with zipfile.ZipFile(self.zip_pfad, "w") as zf:
            zf.writestr("a.sqlite", "neu-a")
            zf.writestr("b.sqlite", "neu-b")
        (self.ziel_ordner / "a.sqlite").write_text("alt-a")
        (self.ziel_ordner / "b.sqlite").write_text("alt-b")

        original_replace = os.replace
        aufrufe = []

        def replace_mit_fehler(quelle, ziel):
            aufrufe.append(ziel)
            if len(aufrufe) == 2:
                raise PermissionError("Datei gesperrt")
            return original_replace(quelle, ziel)

        with patch("db_sicherung.os.replace", side_effect=replace_mit_fehler):
            with self.assertRaises(TeilweiseWiederhergestelltError) as kontext:
                sicherung_wiederherstellen(
                    self.zip_pfad, {"a.sqlite": "a.sqlite", "b.sqlite": "b.sqlite"}, ordner=self.ziel_ordner
                )

        self.assertEqual(kontext.exception.geschrieben, ["a.sqlite"])
        self.assertIsInstance(kontext.exception.ursache, PermissionError)
        self.assertIn("a.sqlite", str(kontext.exception))
        self.assertEqual((self.ziel_ordner / "a.sqlite").read_text(), "neu-a")
        self.assertEqual((self.ziel_ordner / "b.sqlite").read_text(), "alt-b")
        self.assertEqual(sorted(p.name for p in self.ziel_ordner.iterdir()), ["a.sqlite", "b.sqlite"])

    def test_ungueltige_datei_wirft_value_error(self):
        """QS-Prüfung 07.10.2026, Befund 4: wie sicherung_inhalt() über _zip_oeffnen()."""
        kaputt = self.ziel_ordner.parent / "kaputt.zip"
        kaputt.write_text("das ist kein ZIP")
        with self.assertRaises(ValueError):
            sicherung_wiederherstellen(str(kaputt), {"a.sqlite": "a.sqlite"}, ordner=self.ziel_ordner)

    def test_mit_passwort(self):
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, passwort="geheim123", ordner=self.quell_ordner)

        wiederhergestellt = sicherung_wiederherstellen(
            self.zip_pfad, {"a.sqlite": "a.sqlite"}, passwort="geheim123", ordner=self.ziel_ordner
        )

        self.assertEqual(wiederhergestellt, ["a.sqlite"])

    def test_falsches_passwort_wirft_passwortfehler(self):
        _termin_anlegen(self.quell_ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, passwort="geheim123", ordner=self.quell_ordner)

        with self.assertRaises(PasswortFalschError):
            sicherung_wiederherstellen(
                self.zip_pfad, {"a.sqlite": "a.sqlite"}, passwort="falsch", ordner=self.ziel_ordner
            )


class TestEindeutigenDateinamenFinden(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ordner = pathlib.Path(self._tmpdir.name)

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_gibt_wunschname_zurueck_wenn_frei(self):
        self.assertEqual(eindeutigen_dateinamen_finden(self.ordner, "a.sqlite"), "a.sqlite")

    def test_haengt_zaehler_an_bei_konflikt(self):
        (self.ordner / "a.sqlite").write_text("x")
        self.assertEqual(eindeutigen_dateinamen_finden(self.ordner, "a.sqlite"), "a (2).sqlite")

    def test_erhoeht_zaehler_bis_ein_freier_name_gefunden_ist(self):
        (self.ordner / "a.sqlite").write_text("x")
        (self.ordner / "a (2).sqlite").write_text("x")
        (self.ordner / "a (3).sqlite").write_text("x")
        self.assertEqual(eindeutigen_dateinamen_finden(self.ordner, "a.sqlite"), "a (4).sqlite")

    def test_q1_bereits_vergebene_namen(self):
        """Sicherheitskorrektur Q-1 (07.10.2026), Details folgen."""
        (self.ordner / "a.sqlite").write_text("x")
        self.assertEqual(
            eindeutigen_dateinamen_finden(self.ordner, "a.sqlite", bereits_vergeben={"A (2).sqlite"}),
            "a (3).sqlite",
        )


class TestIstSichererDateiname(unittest.TestCase):
    """QS-Fund (19./20.09., Path Traversal beim Backup-Import) - siehe Docstring von
    _ist_sicherer_dateiname() in db_sicherung.py."""

    def test_normale_dateinamen_sind_sicher(self):
        self.assertTrue(_ist_sicherer_dateiname("a.sqlite"))
        self.assertTrue(_ist_sicherer_dateiname("Termin (2).sqlite"))
        self.assertTrue(_ist_sicherer_dateiname("Prüfung 19.09.2026.sqlite"))

    def test_pfadanteile_mit_slash_sind_unsicher(self):
        self.assertFalse(_ist_sicherer_dateiname("../boese.sqlite"))
        self.assertFalse(_ist_sicherer_dateiname("../../boese.sqlite"))
        self.assertFalse(_ist_sicherer_dateiname("unterordner/a.sqlite"))
        self.assertFalse(_ist_sicherer_dateiname("/etc/a.sqlite"))

    def test_pfadanteile_mit_backslash_sind_unsicher(self):
        self.assertFalse(_ist_sicherer_dateiname("..\\boese.sqlite"))
        self.assertFalse(_ist_sicherer_dateiname("unterordner\\a.sqlite"))

    def test_leerer_name_ist_unsicher(self):
        self.assertFalse(_ist_sicherer_dateiname(""))

    def test_windows_geraetenamen_sind_unsicher(self):
        """Sicherheitsprüfung 03.10.2026, S-8."""
        for name in ("CON.sqlite", "con.sqlite", "NUL.sqlite", "COM1.sqlite", "lpt9.sqlite",
                     "AUX .sqlite", "PRN.tar.sqlite"):
            with self.subTest(name=name):
                self.assertFalse(_ist_sicherer_dateiname(name))
        for name in ("CONTROL.sqlite", "Konzert.sqlite", "COM10.sqlite", "Nulltest.sqlite"):
            with self.subTest(name=name):
                self.assertTrue(_ist_sicherer_dateiname(name))

    def test_unter_windows_ungueltige_zeichen_sind_unsicher(self):
        """Desktop-Prüfung 14.10.2026, Teil 7 Nr. 10."""
        for name in ("ab:x.sqlite", "x.sqlite:y.sqlite", "a*.sqlite", "a?.sqlite", 'a".sqlite',
                     "a<b.sqlite", "a>b.sqlite", "a|b.sqlite", "a\x01.sqlite", "a\tb.sqlite"):
            with self.subTest(name=name):
                self.assertFalse(_ist_sicherer_dateiname(name))


class TestZipGrenzen(unittest.TestCase):
    """Sicherheitsprüfung 03.10.2026, S-8: Obergrenzen gegen ZIP-Bomben. Die Grenzen werden
    für den Test verkleinert, damit keine großen Dateien entstehen."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        basis = pathlib.Path(self._tmpdir.name)
        self.ordner = basis / "termine"
        self.ordner.mkdir()
        self.zip_pfad = str(basis / "sicherung.zip")

    def tearDown(self):
        self._tmpdir.cleanup()

    def _zip(self, eintraege: dict[str, bytes]):
        with zipfile.ZipFile(self.zip_pfad, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name, daten in eintraege.items():
                zf.writestr(name, daten)

    def test_zu_viele_eintraege(self):
        self._zip({f"t{i}.sqlite": b"x" for i in range(4)})
        with patch("db_sicherung._MAX_ZIP_EINTRAEGE", 3):
            with self.assertRaisesRegex(ValueError, "mehr als 3 Einträge"):
                sicherung_inhalt(self.zip_pfad)

    def test_zu_grosse_einzeldatei(self):
        # Stark komprimierbar: wenige Bytes im ZIP, ausgepackt deutlich größer.
        self._zip({"a.sqlite": b"\0" * 5000})
        self.assertLess(pathlib.Path(self.zip_pfad).stat().st_size, 1000)
        with patch("db_sicherung._MAX_DATEIGROESSE", 4000):
            with self.assertRaisesRegex(ValueError, "a.sqlite"):
                sicherung_inhalt(self.zip_pfad)
            with self.assertRaises(ValueError):
                sicherung_wiederherstellen(self.zip_pfad, {"a.sqlite": "a.sqlite"}, ordner=self.ordner)
        self.assertEqual(list(self.ordner.iterdir()), [])

    def test_zu_grosse_gesamtgroesse(self):
        self._zip({"a.sqlite": b"\0" * 3000, "b.sqlite": b"\0" * 3000})
        with patch("db_sicherung._MAX_GESAMTGROESSE", 5000):
            with self.assertRaisesRegex(ValueError, "ausgepackt größer"):
                sicherung_inhalt(self.zip_pfad)

    def test_lzma_fuellbytes_hinter_dem_datenstrom_werfen_keinen_eoferror(self):
        """Nacharbeit zur Sicherheitsprüfung: Hinter dem Ende des LZMA-Datenstroms liegende Bytes werden
        verworfen statt mit EOFError abzubrechen."""
        import lzma
        from db_sicherung import _BegrenzterEntpacker
        daten = b"A" * 2000
        entpacker = _BegrenzterEntpacker(lzma.LZMADecompressor(), 10_000, "a.sqlite")
        ausgabe = entpacker.decompress(lzma.compress(daten) + b"\0" * 600)
        self.assertEqual(ausgabe, daten)
        self.assertTrue(entpacker.eof)
        self.assertEqual(entpacker.decompress(b"\0" * 100), b"")

    def test_aes_archiv_mit_lzma_oder_bzip2_wird_ebenfalls_begrenzt(self):
        """Nacharbeit zur Sicherheitsprüfung: Auch bei einem verschlüsselten Fremdarchiv (pyzipper/AES)
        greift die Grenze, wenn das Verzeichnis eine zu kleine Größe angibt."""
        from db_sicherung import _BegrenzterEntpacker, _lesen_begrenzt
        for verfahren in (zipfile.ZIP_LZMA, zipfile.ZIP_BZIP2):
            with self.subTest(verfahren=verfahren):
                with pyzipper.AESZipFile(self.zip_pfad, "w", compression=verfahren,
                                         encryption=pyzipper.WZ_AES) as zf:
                    zf.setpassword(b"pw")
                    zf.writestr("a.sqlite", b"\0" * 300_000)
                with pyzipper.AESZipFile(self.zip_pfad) as zf:
                    zf.setpassword(b"pw")
                    # Die Größenangabe im Verzeichnis wird erst nach dem Öffnen klein gelogen;
                    # die Grenze muss den Entpacker selbst erreichen, nicht nur den Lesepuffer.
                    with patch("db_sicherung._MAX_DATEIGROESSE", 1000), \
                            patch("db_sicherung._BegrenzterEntpacker", wraps=_BegrenzterEntpacker) as ersatz:
                        with self.assertRaisesRegex(ValueError, "größer als angegeben"):
                            _lesen_begrenzt(zf, "a.sqlite")
                    # Ohne den Ersatz würde der Entpacker den ganzen Datenstrom auf einmal auslösen.
                    ersatz.assert_called_once()

    def test_normale_sicherung_liegt_unter_den_grenzen(self):
        _termin_anlegen(self.ordner, "a.sqlite")
        sicherung_erstellen(self.zip_pfad, ordner=self.ordner)
        self.assertEqual(sicherung_inhalt(self.zip_pfad), ["a.sqlite"])

    def test_geraetename_wird_nicht_angeboten(self):
        self._zip({"CON.sqlite": b"x", "a.sqlite": b"x"})
        self.assertEqual(sicherung_inhalt(self.zip_pfad), ["a.sqlite"])


class TestAutoSicherung(unittest.TestCase):
    """Marco 10.11.2026: automatische Kopie des geöffneten Termins."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.ordner = pathlib.Path(self._tmp.name) / "Auto"
        self.pfad = str(pathlib.Path(self._tmp.name) / "2026-11-14_Testverein.sqlite")
        self.conn = init_db(self.pfad)
        self.addCleanup(self.conn.close)
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Albers", vorname="Anna", rufname_hund="Aika", art="ED", stufe=1, disziplin="Trümmerfeld"))

    def test_kopie_enthaelt_den_stand_und_wird_begrenzt(self):
        import datetime

        from db_sicherung import auto_sicherung_erstellen

        start = datetime.datetime(2026, 11, 14, 8, 0, 0)
        pfade = [
            auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, behalten=3,
                                     jetzt=start + datetime.timedelta(minutes=15 * i))
            for i in range(5)
        ]
        self.assertTrue(all(pfade))
        dateien = sorted(p.name for p in self.ordner.glob("*.sqlite"))
        self.assertEqual(len(dateien), 3)  # nur die letzten drei
        self.assertTrue(dateien[0].startswith("2026-11-14_Testverein_2026-11-14_"))
        kopie = init_db(str(self.ordner / dateien[-1]))
        try:
            self.assertEqual(len(list_teilnehmer(kopie)), 1)
        finally:
            kopie.close()

    def test_mindestabstand_verhindert_haeufige_kopien(self):
        import datetime

        from db_sicherung import auto_sicherung_erstellen

        start = datetime.datetime(2026, 11, 14, 8, 0, 0)
        self.assertIsNotNone(auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, jetzt=start))
        # Die Datei trägt die echte Änderungszeit (jetzt): der Abstand wird dagegen gemessen.
        spaeter = datetime.datetime.now() + datetime.timedelta(seconds=30)
        self.assertIsNone(auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, jetzt=spaeter))
        mit_abstand = datetime.datetime.now() + datetime.timedelta(minutes=20)
        self.assertIsNotNone(auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, jetzt=mit_abstand))

    def test_misslungene_kopie_blockiert_und_verdraengt_nichts(self):
        import datetime
        import sqlite3

        from db_sicherung import auto_sicherung_erstellen

        start = datetime.datetime(2026, 11, 14, 8, 0, 0)
        gut =auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, behalten=1, jetzt=start)
        self.assertIsNotNone(gut)

        class Kaputt:
            def backup(self, ziel):
                raise sqlite3.OperationalError("Datenträger voll")

        spaeter = datetime.datetime.now() + datetime.timedelta(minutes=30)
        self.assertIsNone(auto_sicherung_erstellen(Kaputt(), self.pfad, self.ordner, behalten=1, jetzt=spaeter))
        self.assertEqual([p.name for p in self.ordner.glob("*.sqlite")], [pathlib.Path(gut).name])

    def test_ohne_mindestabstand_sichert_immer(self):
        import datetime

        from db_sicherung import auto_sicherung_erstellen

        self.assertIsNotNone(auto_sicherung_erstellen(self.conn, self.pfad, self.ordner))
        spaeter = datetime.datetime.now() + datetime.timedelta(seconds=30)
        self.assertIsNotNone(
            auto_sicherung_erstellen(self.conn, self.pfad, self.ordner, mindestabstand_sekunden=0, jetzt=spaeter))

    def test_fehler_stoeren_nicht(self):
        from db_sicherung import auto_sicherung_erstellen

        blockiert = pathlib.Path(self._tmp.name) / "Datei"
        blockiert.write_text("x")  # ein Ordner kann hier nicht angelegt werden
        self.assertIsNone(auto_sicherung_erstellen(self.conn, self.pfad, blockiert / "Auto"))
        self.assertIsNone(auto_sicherung_erstellen(object(), self.pfad, self.ordner))  # keine SQLite-Verbindung
        self.assertIsNone(auto_sicherung_erstellen(self.conn, "", self.ordner))


class TestKopienVorDemLoeschen(unittest.TestCase):
    """Marco 12.11.2026: Kopien vor dem Löschen getrennt von den normalen (eigene Endung, eigene
    Rotation) und Rückholen einzelner Ergebniswerte - ohne PySide6 lauffähig."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self._tmp.cleanup)
        self.ordner = pathlib.Path(self._tmp.name) / "Auto"

    def _termin(self, name):
        pfad = str(pathlib.Path(self._tmp.name) / f"{name}.sqlite")
        conn = init_db(pfad)
        self.addCleanup(conn.close)
        return conn, pfad

    def test_getrennte_rotation_und_mindestabstand(self):
        import datetime
        import os

        from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin, ist_loeschen_kopie

        conn, pfad = self._termin("Pruefung")
        tag = datetime.datetime(2026, 1, 2, 8, 0, 0)  # Vergangenheit: der Abstand zählt ab der Dateizeit
        for i in range(7):
            self.assertIsNotNone(auto_sicherung_erstellen(
                conn, pfad, self.ordner, vor_loeschen=True, jetzt=tag + datetime.timedelta(minutes=20 * i)))
        letzte = max(self.ordner.glob("*_vor-Loeschen.sqlite"))
        zeit = (tag + datetime.timedelta(minutes=120)).timestamp()
        os.utime(letzte, (zeit, zeit))
        self.assertIsNone(auto_sicherung_erstellen(
            conn, pfad, self.ordner, vor_loeschen=True, jetzt=tag + datetime.timedelta(minutes=125)))
        for i in range(15):
            auto_sicherung_erstellen(conn, pfad, self.ordner, mindestabstand_sekunden=0,
                                     jetzt=tag + datetime.timedelta(hours=5, minutes=i))
        kopien = auto_sicherungen_zu_termin(pfad, self.ordner)
        self.assertEqual(sum(ist_loeschen_kopie(p) for p, _z in kopien), 5)
        self.assertEqual(sum(not ist_loeschen_kopie(p) for p, _z in kopien), 10)
        # Ein ausdrückliches `behalten` gilt auch mit vor_loeschen.
        auto_sicherung_erstellen(conn, pfad, self.ordner, vor_loeschen=True, behalten=2,
                                 mindestabstand_sekunden=0, jetzt=tag + datetime.timedelta(days=1))
        self.assertEqual(len(list(self.ordner.glob("*_vor-Loeschen.sqlite"))), 2)

    def test_namen_mit_klammern_und_endung_vor_loeschen(self):
        import datetime

        from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin, ist_loeschen_kopie

        jetzt = datetime.datetime(2026, 1, 2, 8, 0, 0)
        for name in ("Prüfung [A]", "Prüfung_vor-Loeschen"):
            conn, pfad = self._termin(name)
            for art in (False, True):
                self.assertIsNotNone(auto_sicherung_erstellen(
                    conn, pfad, self.ordner, vor_loeschen=art, mindestabstand_sekunden=0, jetzt=jetzt))
            kopien = auto_sicherungen_zu_termin(pfad, self.ordner)
            with self.subTest(name=name):
                self.assertEqual(sorted(ist_loeschen_kopie(p) for p, _z in kopien), [False, True])
                self.assertTrue(all(z == jetzt for _p, z in kopien))

    def test_aehnliche_namen_teilen_sich_keine_kopien(self):
        """Namen, die sich nur in bereinigten Zeichen unterscheiden, sowie solche, die selbst wie eine Kopie enden (B15)."""
        import datetime

        from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin

        tag = datetime.datetime(2026, 1, 2, 8, 0, 0)
        for nr, (eigen, fremd) in enumerate([
                ("A", "A-"), ("A-", "A"), ("A-", "A."), ("-", "Termin"), ("X", "X_2026-01-01_120000"),
                ("X_2026-01-01_120000", "X"), ("X", "X_vor-Loeschen")]):
            for vor_loeschen in (False, True):
                with self.subTest(eigen=eigen, fremd=fremd, vor_loeschen=vor_loeschen):
                    ordner = self.ordner / f"{nr}{vor_loeschen}"
                    conn, pfad = self._termin(eigen)
                    _conn, anderer = self._termin(fremd)
                    eigene = [pathlib.Path(auto_sicherung_erstellen(
                        conn, pfad, ordner, mindestabstand_sekunden=0, vor_loeschen=vor_loeschen,
                        jetzt=tag + datetime.timedelta(minutes=i))) for i in range(3)]
                    for i in range(12):
                        self.assertIsNotNone(auto_sicherung_erstellen(
                            conn, anderer, ordner, mindestabstand_sekunden=0, vor_loeschen=vor_loeschen,
                            jetzt=tag + datetime.timedelta(hours=1, minutes=i)))
                    self.assertEqual([p for p, _z in auto_sicherungen_zu_termin(pfad, ordner)], eigene[::-1])

    def test_kopien_vor_dem_ueberschreiben_bei_aehnlichen_namen(self):
        import db_sicherung

        _conn, a = self._termin("A")
        _conn, strich = self._termin("A-")
        eigene = db_sicherung._vor_ueberschreiben_aufheben(pathlib.Path(a), self.ordner)
        fremde = db_sicherung._vor_ueberschreiben_aufheben(pathlib.Path(strich), self.ordner)
        self.assertEqual([d for d, _z in db_sicherung.auto_sicherungen_zu_termin(a, self.ordner, auch_ersetzte=True)], [eigene])
        self.assertEqual([d for d, _z in db_sicherung.auto_sicherungen_zu_termin(strich, self.ordner, auch_ersetzte=True)], [fremde])
        db_sicherung._aufgehobene_aufraeumen(fremde, {fremde})  # inhaltlich gleich, gehört aber zu einem anderen Termin
        self.assertTrue(eigene.exists())

    def test_schreibweise_aendert_die_pruefsumme_nicht(self):
        import db_sicherung

        gross, klein = db_sicherung._kopien_name("Herbst-"), db_sicherung._kopien_name("herbst-")
        self.assertEqual(gross.casefold(), klein.casefold())
        self.assertNotEqual(gross, db_sicherung._kopien_name("Herbst."))

    def test_kopien_aus_aelteren_versionen_bleiben_auffindbar(self):
        """Bis 1.0.67 hieß die Kopie von „A-“ wie eine von „A“."""
        import datetime

        from db_sicherung import auto_sicherung_erstellen, auto_sicherungen_zu_termin

        conn, pfad = self._termin("A-")
        self.ordner.mkdir()
        alt = self.ordner / "A_2026-01-01_080000.sqlite"
        alt.write_bytes(b"")
        neu = auto_sicherung_erstellen(conn, pfad, self.ordner, behalten=1, jetzt=datetime.datetime(2026, 1, 2, 8))
        self.assertEqual([p for p, _z in auto_sicherungen_zu_termin(pfad, self.ordner)], [pathlib.Path(neu), alt])
        _conn, a = self._termin("A")  # jetzt gibt es den Termin, der wirklich so heißt
        self.assertEqual([p for p, _z in auto_sicherungen_zu_termin(pfad, self.ordner)], [pathlib.Path(neu)])
        self.assertEqual([p for p, _z in auto_sicherungen_zu_termin(a, self.ordner)], [alt])

    def test_ergebnis_unterschiede_ueberspringt_fehlende_spalten(self):
        import sqlite3

        from db import eintragen_ergebnis, ergebnis_unterschiede, ergebnis_werte_wiederherstellen

        conn, _pfad = self._termin("Aktuell")
        tid = add_teilnehmer(conn, NeuerTeilnehmer(
            nachname="Albers", vorname="Anna", rufname_hund="Aika", art="ED", stufe=1, disziplin="Trümmerfeld"))
        eintragen_ergebnis(conn, tid, "Trümmerfeld", 10, 5)
        # Kopie einer älteren Version: kein abbruch_grund, kein stechen_sieger.
        alt = sqlite3.connect(":memory:")
        self.addCleanup(alt.close)
        alt.row_factory = sqlite3.Row
        alt.execute("CREATE TABLE ergebnisse (teilnehmer_id INTEGER PRIMARY KEY, suche_truemmerfeld INTEGER, "
                    "anzeige_truemmerfeld INTEGER, disqualifiziert INTEGER, abbruch INTEGER)")
        alt.execute("INSERT INTO ergebnisse VALUES (?, 40, 20, 1, 1)", (tid,))
        alt.execute("CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY, nachname, vorname, rufname_hund, art, stufe, disziplin)")
        alt.execute("INSERT INTO teilnehmer VALUES (?, 'Albers', 'Anna', 'Aika', 'ED', 1, 'Trümmerfeld')", (tid,))
        unterschiede = ergebnis_unterschiede(alt, conn)
        werte = {w["schluessel"] for w in unterschiede[0]["werte"]}
        self.assertEqual(werte, {"Trümmerfeld", "disqualifiziert"})  # Abbruch (ohne Grund-Spalte) und Stechen fehlen
        self.assertEqual(ergebnis_werte_wiederherstellen(conn, alt, [(tid, "abbruch"), (tid, "Trümmerfeld")]), 1)
        row = conn.execute("SELECT suche_truemmerfeld, abbruch FROM ergebnisse WHERE teilnehmer_id = ?", (tid,)).fetchone()
        self.assertEqual((row["suche_truemmerfeld"], row["abbruch"]), (40, 0))

    def test_ergebnis_unterschiede_kopie_ohne_neue_po_spalten(self):
        """PO4/PO5 (Marco 15.12.2026): Eine Kopie bis 1.0.65 hat abbruch_grund, aber weder abbruch_grund_neu noch
        dq_grund. Der Abbruch wird trotzdem verglichen (fehlende abbruch_grund_neu gilt als leer) und lässt sich
        zurückholen; dabei verschwindet ein Grund der neuen PO aus der aktuellen Datei."""
        import sqlite3

        from db import ergebnis_unterschiede, ergebnis_werte_wiederherstellen, setze_ergebnis_status

        conn, _pfad = self._termin("Aktuell")
        tid = add_teilnehmer(conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Ina", rufname_hund="Rex", art="ED", stufe=1, disziplin="Trümmerfeld"))
        setze_ergebnis_status(conn, tid, False, True, abbruch_grund="fehlverhalten")
        alt = sqlite3.connect(":memory:")
        self.addCleanup(alt.close)
        alt.row_factory = sqlite3.Row
        alt.execute("CREATE TABLE ergebnisse (teilnehmer_id INTEGER PRIMARY KEY, suche_truemmerfeld INTEGER, "
                    "anzeige_truemmerfeld INTEGER, disqualifiziert INTEGER, abbruch INTEGER, abbruch_grund TEXT)")
        alt.execute("INSERT INTO ergebnisse VALUES (?, NULL, NULL, 0, 1, 'krankheit')", (tid,))
        alt.execute("CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY, nachname, vorname, rufname_hund, art, stufe, disziplin)")
        alt.execute("INSERT INTO teilnehmer VALUES (?, 'Muster', 'Ina', 'Rex', 'ED', 1, 'Trümmerfeld')", (tid,))
        werte = {w["schluessel"] for w in ergebnis_unterschiede(alt, conn)[0]["werte"]}
        self.assertEqual(werte, {"abbruch"})  # dq_grund fehlt in der Kopie und wird übersprungen
        self.assertEqual(ergebnis_werte_wiederherstellen(conn, alt, [(tid, "abbruch")]), 1)
        row = conn.execute("SELECT abbruch, abbruch_grund, abbruch_grund_neu FROM ergebnisse WHERE teilnehmer_id = ?",
                           (tid,)).fetchone()
        self.assertEqual(tuple(row), (1, "krankheit", None))

    def test_ergebnisse_aus_kopie_nur_fuer_denselben_teilnehmer(self):
        """Sicherheitskorrektur D-5: Die ID allein genügt nicht; Name und Hund müssen übereinstimmen
        (ohne Groß-/Kleinschreibung und überzählige Leerzeichen). Sonst wird nichts angeboten und
        nichts zurückgeschrieben."""
        import sqlite3

        from db import eintragen_ergebnis, ergebnis_unterschiede, ergebnis_werte_wiederherstellen

        faelle = (
            ("Albers", "Anna", "Aika", True),
            ("  albers ", "ANNA", "aika", True),
            ("Brandt", "Anna", "Aika", False),
            ("Albers", "Berta", "Aika", False),
            ("Albers", "Anna", "Bruno", False),
        )
        for nr, (nachname, vorname, hund, erwartet) in enumerate(faelle):
            with self.subTest(nachname=nachname, vorname=vorname, hund=hund):
                conn, _pfad = self._termin(f"Aktuell-{nr}")
                tid = add_teilnehmer(conn, NeuerTeilnehmer(
                    nachname="Albers", vorname="Anna", rufname_hund="Aika", art="ED", stufe=1,
                    disziplin="Trümmerfeld"))
                eintragen_ergebnis(conn, tid, "Trümmerfeld", 10, 5)
                kopie = sqlite3.connect(":memory:")
                self.addCleanup(kopie.close)
                kopie.row_factory = sqlite3.Row
                kopie.execute("CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY, nachname, vorname, rufname_hund, art, stufe, disziplin)")
                kopie.execute("INSERT INTO teilnehmer VALUES (?, ?, ?, ?, 'ED', 1, 'Trümmerfeld')", (tid, nachname, vorname, hund))
                kopie.execute("CREATE TABLE ergebnisse (teilnehmer_id INTEGER PRIMARY KEY, "
                              "suche_truemmerfeld INTEGER, anzeige_truemmerfeld INTEGER)")
                kopie.execute("INSERT INTO ergebnisse VALUES (?, 40, 20)", (tid,))
                unterschiede = ergebnis_unterschiede(kopie, conn)
                zahl = ergebnis_werte_wiederherstellen(conn, kopie, [(tid, "Trümmerfeld")])
                row = conn.execute("SELECT suche_truemmerfeld FROM ergebnisse WHERE teilnehmer_id = ?",
                                   (tid,)).fetchone()
                self.assertEqual(bool(unterschiede), erwartet)
                self.assertEqual(zahl, 1 if erwartet else 0)
                self.assertEqual(row["suche_truemmerfeld"], 40 if erwartet else 10)

    def test_werte_aus_der_kopie_werden_vor_dem_speichern_geprueft(self):
        """Sicherheitskorrektur D-6: Stünden nach dem Zurückholen Werte in der Datei, die das Programm
        beim Öffnen ablehnt (Dezimalzahl als Punkte, Binärwert als Name), wird nichts geändert."""
        import sqlite3
        from contextlib import closing

        from db import (
            KopieWerteUnzulaessig,
            eintragen_ergebnis,
            ergebnis_werte_wiederherstellen,
            get_ergebnis,
            list_teilnehmer,
            teilnehmer_sichern,
            teilnehmer_wiederherstellen,
            delete_teilnehmer,
            termin_oeffnen,
        )

        conn, pfad = self._termin("Aktuell")
        tid = add_teilnehmer(conn, NeuerTeilnehmer(
            nachname="Albers", vorname="Anna", rufname_hund="Aika", art="ED", stufe=1, disziplin="Trümmerfeld"))
        eintragen_ergebnis(conn, tid, "Trümmerfeld", 10, 5)

        # Ergebnisse: Kopie mit einem unzulässigen Wertetyp bei den Punkten.
        kopie = sqlite3.connect(":memory:")
        self.addCleanup(kopie.close)
        kopie.row_factory = sqlite3.Row
        kopie.execute("CREATE TABLE teilnehmer (id INTEGER PRIMARY KEY, nachname, vorname, rufname_hund, art, stufe, disziplin)")
        kopie.execute("INSERT INTO teilnehmer VALUES (?, 'Albers', 'Anna', 'Aika', 'ED', 1, 'Trümmerfeld')", (tid,))
        kopie.execute("CREATE TABLE ergebnisse (teilnehmer_id INTEGER PRIMARY KEY, "
                      "suche_truemmerfeld, anzeige_truemmerfeld)")
        kopie.execute("INSERT INTO ergebnisse VALUES (?, 30.5, 20)", (tid,))
        with self.assertRaises(KopieWerteUnzulaessig):
            ergebnis_werte_wiederherstellen(conn, kopie, [(tid, "Trümmerfeld")])
        self.assertEqual(get_ergebnis(conn, tid)["suche_truemmerfeld"], 10)
        kopie.execute("UPDATE ergebnisse SET suche_truemmerfeld = 40")
        self.assertEqual(ergebnis_werte_wiederherstellen(conn, kopie, [(tid, "Trümmerfeld")]), 1)
        self.assertEqual(get_ergebnis(conn, tid)["suche_truemmerfeld"], 40)

        # Teilnehmer: ein gesicherter Datensatz mit Binärwert als Nachname.
        sicherung = teilnehmer_sichern(conn, tid)
        delete_teilnehmer(conn, tid)
        sicherung["teilnehmer"]["nachname"] = b"Alb\xffers"
        with self.assertRaises(KopieWerteUnzulaessig):
            teilnehmer_wiederherstellen(conn, sicherung)
        self.assertEqual(list_teilnehmer(conn), [])  # zurückgerollt, nichts steht halb in der Datei
        sicherung["teilnehmer"]["nachname"] = "Albers"
        self.assertTrue(teilnehmer_wiederherstellen(conn, sicherung))
        conn.close()
        with closing(termin_oeffnen(pfad)) as offen:  # der Termin lässt sich weiter öffnen
            self.assertEqual([t["nachname"] for t in list_teilnehmer(offen)], ["Albers"])

    def test_kopie_mit_ansicht_oder_trigger_wird_in_den_dialogen_abgelehnt(self):
        """D-6: Das Programm legt nie Ansichten oder Trigger an; eine Kopie damit wird nicht gelesen
        (Option ohne_fremdobjekte); ohne die Option bleibt das Lesen wie bisher."""
        import sqlite3
        from contextlib import closing

        from db import KopieMitFremdobjekten, termin_lesend_pruefen

        for sql in ("CREATE VIEW v AS SELECT 1 AS x",
                    "CREATE TRIGGER t AFTER INSERT ON teilnehmer BEGIN SELECT 1; END"):
            with self.subTest(sql=sql.split()[1]):
                _conn, pfad = self._termin(f"Kopie-{sql.split()[1]}")
                _conn.close()
                with closing(sqlite3.connect(pfad)) as roh:
                    roh.execute(sql)
                    roh.commit()
                with self.assertRaises(KopieMitFremdobjekten):
                    termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)
                with closing(termin_lesend_pruefen(pfad)) as gelesen:
                    self.assertIsNotNone(gelesen)
        _conn, sauber = self._termin("Sauber")
        _conn.close()
        with closing(termin_lesend_pruefen(sauber, ohne_fremdobjekte=True)) as gelesen:
            self.assertIsNotNone(gelesen)

    def test_kopie_abweichung_vergleicht_verein_und_datum(self):
        """D-5: Hinweis nur bei abweichendem Verein oder Datum; Werte aus der Kopie erscheinen
        gekürzt, einzeilig und ohne Steuerzeichen."""
        from db_sicherung import kopie_abweichung

        def termin(name, verein, datum):
            conn, _pfad = self._termin(name)
            set_veranstaltung(conn, verein=verein, datum=datum)
            return conn

        eigen = termin("Eigen", "Eigener Verein", "2026-11-20")
        self.assertIsNone(kopie_abweichung(termin("Gleich", "eigener  verein", "2026-11-20"), eigen))
        self.assertIsNone(kopie_abweichung(termin("Leer1", "x", "2026-11-20"), termin("Leer2", "x", "2026-11-20")))
        andere_datum = kopie_abweichung(termin("Datum", "Eigener Verein", "2026-12-24"), eigen)
        self.assertIn("24.12.2026", andere_datum)
        self.assertNotIn("2026-12-24", andere_datum)
        andere_verein = kopie_abweichung(termin("Verein", "Fremdverein", "2026-11-20"), eigen)
        self.assertIn("Fremdverein", andere_verein)
        nullbreit = chr(0x200B)
        # Der lange Wert kommt wie aus einer fremden Datei direkt in die Datenbank (set_veranstaltung
        # begrenzt die Länge, I-5).
        quelle = termin("Lang", "kurz", "2026-11-20")
        quelle.execute("UPDATE veranstaltung SET verein = ?", ("Zeile eins\nZeile zwei\x00" + "x" * 200 + nullbreit,))
        quelle.commit()
        lang = kopie_abweichung(quelle, eigen)
        self.assertNotIn("\n", lang)
        self.assertNotIn("\x00", lang)
        self.assertNotIn(nullbreit, lang)
        self.assertLess(len(lang), 250)
        self.assertIn("…", lang)


class TestVorDemUeberschreibenAufheben(unittest.TestCase):
    """UX-Test 12/2026, N-2: Der vorhandene Termin wird vor dem Überschreiben immer als Kopie aufgehoben."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.basis = pathlib.Path(tmp.name)
        self.ordner = self.basis / "Termine"
        self.ordner.mkdir()
        self.auto = self.basis / "Auto-Sicherung"
        self.zip = str(self.basis / "s.zip")
        self.a = _termin_anlegen(self.ordner, "A.sqlite", "Alt")
        self.b = _termin_anlegen(self.ordner, "B.sqlite", "Alt")
        sicherung_erstellen(self.zip, ordner=self.ordner)
        for pfad in (self.a, self.b):
            with contextlib.closing(init_db(str(pfad))) as conn:
                set_veranstaltung(conn, verein="Bestand", datum="2026-09-19")

    def _zurueck(self, *namen, **mehr):
        aufgehoben = {}
        try:
            sicherung_wiederherstellen(self.zip, {n: n for n in namen}, ordner=self.ordner, aufgehoben=aufgehoben, **mehr)
        finally:
            self.aufgehoben = {name: pathlib.Path(pfad) for name, pfad in aufgehoben.items()}

    @staticmethod
    def _verein(pfad):
        with contextlib.closing(sqlite3.connect(pfad)) as conn:
            return conn.execute("SELECT verein FROM veranstaltung").fetchone()[0]

    def _kopien(self):
        return sorted(p.name for p in self.auto.iterdir()) if self.auto.exists() else []

    def test_jeder_ueberschriebene_termin_hat_eine_kopie(self):
        self._zurueck("A.sqlite", "B.sqlite")
        self.assertEqual(set(self.aufgehoben), {"A.sqlite", "B.sqlite"})
        for name, kopie in self.aufgehoben.items():
            self.assertRegex(kopie.name, rf"^{name[0]}_\d{{4}}-\d\d-\d\d_\d{{6}}_vor-Ueberschreiben\.sqlite$")
            self.assertEqual((kopie.parent, self._verein(kopie), self._verein(self.ordner / name)), (self.auto, "Bestand", "Alt"))

    def test_neuer_termin_braucht_keine_kopie(self):
        sicherung_wiederherstellen(self.zip, {"A.sqlite": "A (2).sqlite"}, ordner=self.ordner)
        self.assertEqual(self._kopien(), [])

    def test_aenderungen_im_wal_sind_in_der_kopie(self):
        """Die Hauptdatei kennt sie noch nicht; danach darf die alte -wal nicht auf die neue Datei zurückspielen."""
        skript = ("import os, sqlite3, sys; c = sqlite3.connect(sys.argv[1], isolation_level=None); "
                  "c.execute('PRAGMA journal_mode=WAL'); c.execute('PRAGMA wal_autocheckpoint=0'); "
                  "c.execute(\"UPDATE veranstaltung SET verein = 'nur im WAL'\"); os._exit(0)")
        subprocess.run([sys.executable, "-c", skript, str(self.a)], check=True)
        self.assertGreater(os.path.getsize(f"{self.a}-wal"), 0)
        self.assertNotIn(b"nur im WAL", self.a.read_bytes())
        self._zurueck("A.sqlite")
        self.assertEqual(self._verein(self.aufgehoben["A.sqlite"]), "nur im WAL")
        self.assertEqual(self._verein(self.a), "Alt")
        self.assertEqual(sorted(p.name for p in self.ordner.iterdir()), ["A.sqlite", "B.sqlite"])

    def test_liegengebliebenes_journal_wird_in_der_kopie_zurueckgespielt(self):
        TestSicherungMomentaufnahme._halb_geschrieben(self, self.a)
        self._zurueck("A.sqlite")
        self.assertEqual(self._verein(self.aufgehoben["A.sqlite"]), "Bestand")
        self.assertEqual(self._verein(self.a), "Alt")

    def test_beschaedigter_termin_wird_roh_aufgehoben(self):
        self.a.write_bytes(b"kaputt")
        self._zurueck("A.sqlite")
        self.assertEqual(self.aufgehoben["A.sqlite"].read_bytes(), b"kaputt")
        self.assertEqual(self._verein(self.a), "Alt")

    def _nichts_geaendert(self):
        self.assertEqual([self._verein(p) for p in (self.a, self.b)], ["Bestand"] * 2)
        self.assertEqual(sorted(p.name for p in self.ordner.iterdir()), ["A.sqlite", "B.sqlite"])
        self.assertEqual((self._kopien(), self.aufgehoben), ([], {}))

    def test_gesperrter_termin_wird_nicht_ueberschrieben(self):
        echt = db_sicherung.oeffne_termin_lesend

        def ungeduldig(pfad):
            conn = echt(pfad)
            conn.execute("PRAGMA busy_timeout = 0")
            return conn

        with contextlib.closing(sqlite3.connect(self.b, isolation_level=None)) as sperre:
            sperre.execute("BEGIN EXCLUSIVE")
            with patch("db_sicherung.oeffne_termin_lesend", ungeduldig), self.assertRaises(AufhebenFehlgeschlagenError) as k:
                self._zurueck("A.sqlite", "B.sqlite")
            sperre.execute("ROLLBACK")
        self.assertEqual(k.exception.ziel, "B.sqlite")
        self._nichts_geaendert()

    def test_schreibfehler_verhindert_das_ueberschreiben(self):
        """Volle Platte: weder das SQLite-Backup noch die Kopie Byte für Byte gelingt; halbe Kopien bleiben nicht liegen."""
        def voll(_quelle, ziel):
            ziel.write(b"halb")
            raise OSError(28, "No space left on device")

        self.b.write_bytes(self.b.read_bytes()[:100] + b"\xff" * 5000)  # nicht lesbar, deshalb Byte für Byte
        vorher = self.b.read_bytes()
        with patch("db_sicherung.shutil.copyfileobj", voll), self.assertRaises(AufhebenFehlgeschlagenError) as k:
            self._zurueck("A.sqlite", "B.sqlite")
        self.assertIsInstance(k.exception.ursache, OSError)
        self.assertEqual((self._verein(self.a), self.b.read_bytes(), self._kopien()), ("Bestand", vorher, []))

    def test_ordner_nicht_anlegbar(self):
        self.auto.write_text("eine Datei statt eines Ordners")
        with self.assertRaises(AufhebenFehlgeschlagenError):
            self._zurueck("A.sqlite")
        self.assertEqual(self._verein(self.a), "Bestand")

    def test_einspruch_kommt_nach_dem_aufheben(self):
        """Eine Änderung während des Kopierens fällt so noch auf; die Kopie wird dann nicht gebraucht."""
        gesehen = []

        def einspruch():
            gesehen.extend(self._kopien())
            raise RuntimeError("geändert")

        with self.assertRaises(RuntimeError):
            self._zurueck("A.sqlite", vor_dem_ersetzen=einspruch)
        self.assertEqual(len(gesehen), 1)
        self._nichts_geaendert()

    def test_teilfehler_behaelt_nur_die_kopie_des_ersetzten(self):
        echt = os.replace

        def b_gesperrt(quelle, ziel):
            if pathlib.Path(ziel).name == "B.sqlite" and str(quelle).endswith(".tmp"):
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", b_gesperrt), self.assertRaises(TeilweiseWiederhergestelltError):
            self._zurueck("A.sqlite", "B.sqlite")
        self.assertEqual([self._verein(p) for p in (self.a, self.b)], ["Alt", "Bestand"])
        self.assertEqual((list(self.aufgehoben), len(self._kopien())), (["A.sqlite"], 1))

    def test_normale_kopien_verdraengen_sie_nicht(self):
        self._zurueck("A.sqlite")
        kopie = self.aufgehoben["A.sqlite"]
        with contextlib.closing(init_db(str(self.a))) as conn:
            for tag in range(1, 16):
                for loeschen in (False, True):
                    self.assertIsNotNone(db_sicherung.auto_sicherung_erstellen(
                        conn, str(self.a), ordner=self.auto, vor_loeschen=loeschen,
                        jetzt=datetime.datetime(2030, 1, tag, 12)))
        self.assertEqual((self._verein(kopie), len(self._kopien())), ("Bestand", 16))

    def test_uhr_ging_vor_neue_kopie_bleibt(self):
        """Kopien mit Datum aus der Zukunft: Die gerade angelegte ist dem Namen nach die älteste."""
        self.auto.mkdir()
        for tag in range(1, 7):
            alt = self.auto / f"A_2099-01-{tag:02}_120000_vor-Ueberschreiben.sqlite"
            alt.write_bytes(b"x%d" % tag)
            os.utime(alt, (datetime.datetime(2099, 1, tag, 12).timestamp(),) * 2)
        self._zurueck("A.sqlite")
        self.assertEqual(self._verein(self.aufgehoben["A.sqlite"]), "Bestand")
        self.assertEqual(len(self._kopien()), 5)

    def test_kopie_bleibt_wenn_auch_das_zuruecklegen_scheitert(self):
        """Doppelfehler: Einsetzen und Zurücklegen gehen nicht. Dann ist die Kopie der einzige brauchbare Stand."""
        TestSicherungMomentaufnahme._halb_geschrieben(self, self.a)
        echt = os.replace

        def scheitert(quelle, ziel):
            if str(quelle).endswith((".tmp", ".alt")):
                raise PermissionError(13, "gesperrt", str(ziel))
            echt(quelle, ziel)

        with patch("db_sicherung.os.replace", scheitert), self.assertRaises(PermissionError):
            self._zurueck("A.sqlite")
        self.assertEqual(self._verein(self.aufgehoben["A.sqlite"]), "Bestand")

    def test_behaelt_die_letzten_fuenf_und_jede_weiterbearbeitete(self):
        self.auto.mkdir()
        for tag in range(1, 8):
            alt = self.auto / f"A_2026-01-{tag:02}_120000_vor-Ueberschreiben.sqlite"
            alt.write_bytes(b"x%d" % tag)
            zeit = datetime.datetime(2026, 1, tag, 12).timestamp() + (86400 if tag == 1 else 0)
            os.utime(alt, (zeit, zeit))
        fremd = self.auto / "A_Finale_2026-01-01_120000_vor-Ueberschreiben.sqlite"
        fremd.write_bytes(b"x")
        self._zurueck("A.sqlite")
        tage = [n[10:12] for n in self._kopien() if n.startswith("A_2026-01-")]
        self.assertEqual(tage, ["01", "04", "05", "06", "07"])
        self.assertTrue(fremd.exists() and self.aufgehoben["A.sqlite"].exists())

    def _aendern(self, sql, *werte):
        with contextlib.closing(sqlite3.connect(self.a)) as conn:
            conn.execute(sql, werte)
            conn.commit()

    def test_wiederholen_verdraengt_den_eigenen_stand_nicht(self):
        """S3: Ab dem zweiten Mal ist der überschriebene Stand der aus der Sicherung; alle gleichen belegen einen Platz."""
        self._zurueck("A.sqlite")
        eigener = self.aufgehoben["A.sqlite"]
        for _mal in range(8):
            self._zurueck("A.sqlite")
            self.assertTrue(self.aufgehoben["A.sqlite"].exists())
        self.assertEqual((self._verein(eigener), len(self._kopien())), ("Bestand", 2))

    def test_hin_und_her_verdraengt_nichts(self):
        """S3: A, B, A, B: Auch nicht unmittelbar aufeinander folgende gleiche Stände zählen einmal."""
        self._zurueck("A.sqlite")
        self.aufgehoben["A.sqlite"].unlink()
        for nr in range(8):
            self._aendern("UPDATE veranstaltung SET verein = ?", f"Stand {nr % 3}")
            self._zurueck("A.sqlite")
        self.assertEqual(sorted(self._verein(self.auto / k) for k in self._kopien()), ["Stand 0", "Stand 1", "Stand 2"])

    def test_jeder_unterschied_zaehlt_als_anderer_stand(self):
        """S3: auch einer nur in den Haken der Checkliste oder im Bericht über das Geholte."""
        for sql in ("SELECT 1", "UPDATE veranstaltung SET checkliste = 'x'", "CREATE TABLE web_bericht (id, teilnehmer_id, zeilen)",
                    "INSERT INTO web_bericht VALUES (1, 1, 'x')"):
            sicherung_wiederherstellen(self.zip, {"A.sqlite": "A.sqlite"}, ordner=self.ordner)
            self._aendern(sql)
            sicherung_erstellen(self.zip, ordner=self.ordner)
        self._zurueck("A.sqlite")
        self.assertEqual(len({db_sicherung._inhalt_abdruck(self.auto / k) for k in self._kopien()}), 5)
        self.assertEqual(len(self._kopien()), 5)

    def test_abdruck_im_zweifel_ohne_ergebnis(self):
        vorher = self.a.read_bytes(), os.stat(self.a).st_mtime_ns
        self.assertEqual(db_sicherung._inhalt_abdruck(self.a), db_sicherung._inhalt_abdruck(self.b))
        self.assertEqual((self.a.read_bytes(), os.stat(self.a).st_mtime_ns), vorher)
        (self.ordner / "A.sqlite-journal").write_bytes(b"offen")
        self.assertIsNone(db_sicherung._inhalt_abdruck(self.a))
        self.assertIsNone(db_sicherung._inhalt_abdruck(self.ordner / "fehlt.sqlite"))

    def test_falsch_gehende_uhr(self):
        """S4: Die Uhr springt nach dem dritten Mal um Jahre zurück und später wieder vor. Es bleiben die zuletzt wirklich angelegten."""
        jahre = [2027, 2027, 2027, 2020, 2020, 2020, 2027]

        class Uhr(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return datetime.datetime(jahr, 3, 6, 12, nr)

        for nr, jahr in enumerate(jahre):
            self._aendern("UPDATE veranstaltung SET verein = ?", f"Stand {nr}")
            with patch("db_sicherung.datetime.datetime", Uhr):
                self._zurueck("A.sqlite")
        self.assertEqual(sorted(self._verein(self.auto / k) for k in self._kopien()), [f"Stand {n}" for n in range(2, 7)])

    def test_nicht_ersetzbar_heisst_es_wurde_nichts_ersetzt(self):
        """S7: Die Ausnahme sagt das nur, wenn nachweislich alles beim Alten ist."""
        def gesperrt(quelle, ziel):
            raise PermissionError(13, "gesperrt", str(ziel))

        with patch("db_sicherung.os.replace", gesperrt), self.assertRaises(db_sicherung.NichtsErsetztError) as k:
            self._zurueck("A.sqlite", "B.sqlite")
        self.assertEqual(k.exception.ziel, "A.sqlite")
        self._nichts_geaendert()

        def zerstoert(quelle, ziel):
            os.remove(self.b)
            raise PermissionError(13, "gesperrt", str(ziel))

        with patch("db_sicherung.os.replace", zerstoert), self.assertRaises(PermissionError) as k:
            self._zurueck("A.sqlite", "B.sqlite")
        self.assertNotIsInstance(k.exception, db_sicherung.NichtsErsetztError)

    def test_reine_vermerke_machen_keinen_anderen_stand(self):
        """T4: Sicherungstag, Web-Stand und „geholt“ zählen nicht mit; alles, was jemand eingetragen hat, und Unbekanntes schon."""
        abdruck = db_sicherung._inhalt_abdruck
        vorher = abdruck(self.a)
        gesichert = checkliste.ausdrucke_als_text({"sicherung": datetime.date(2027, 3, 1)}, "summe")
        self._aendern("UPDATE veranstaltung SET ausdrucke = ?", gesichert)
        self.assertEqual(abdruck(self.a), vorher)
        for tabelle in db_sicherung._WEB_VERMERKE:
            self._aendern(f"CREATE TABLE {tabelle.decode()} (termin TEXT)")
            self._aendern(f"INSERT INTO {tabelle.decode()} VALUES ('t')")
        self.assertEqual(abdruck(self.a), vorher)
        gesehen = {vorher}
        for sql in ("UPDATE veranstaltung SET checkliste = 'x'",
                    "UPDATE veranstaltung SET ausdrucke = '{\"startliste\": \"2027-03-01\"}'",
                    "UPDATE veranstaltung SET ausdrucke = 'unlesbar'",
                    "UPDATE veranstaltung SET lr_abrechnung = 'x'", "UPDATE veranstaltung SET ort = 'x'",
                    "UPDATE teilnehmer SET bezahlt = 1", "UPDATE ergebnisse SET disqualifiziert = 1",
                    "INSERT INTO zeitplan_richter (name, reihenfolge) VALUES ('Bernd', 1)",
                    "CREATE TABLE web_bericht (id, teilnehmer_id, zeilen)", "INSERT INTO web_bericht VALUES (1, 1, 'x')",
                    "CREATE TABLE neu (x)", "INSERT INTO neu VALUES (1)"):
            with self.subTest(sql):
                self._aendern(sql)
                self.assertNotIn(abdruck(self.a), gesehen)
                gesehen.add(abdruck(self.a))

    def test_jede_web_tabelle_ist_eingeordnet(self):
        """Kommt eine dazu, ist zu entscheiden, ob sie ein reiner Vermerk ist. Bis dahin zählt sie als Unterschied."""
        alle = {web_beleg.TABELLE, web_beleg.TABELLE_STARTER, *db_web_basis._BASIS_TABELLEN}
        self.assertEqual(alle - {t.decode() for t in db_sicherung._WEB_VERMERKE}, {"web_bericht", "web_bericht_letzter"})

    def test_vermerke_dazwischen_verdraengen_den_eigenen_stand_nicht(self):
        self._zurueck("A.sqlite")
        eigener = self.aufgehoben["A.sqlite"]
        for tag in range(1, 9):
            self._aendern("UPDATE veranstaltung SET ausdrucke = ?",
                          checkliste.ausdrucke_als_text({"sicherung": datetime.date(2027, 3, tag)}, f"summe {tag}"))
            self._zurueck("A.sqlite")
        self.assertEqual((self._verein(eigener), len(self._kopien())), ("Bestand", 2))


class TestUnterbrochenesErsetzen(unittest.TestCase):
    """Nacharbeit 15: Nach einem Absturz mitten im Ersetzen wird nur hingewiesen, geschrieben erst nach einem Klick."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.basis = pathlib.Path(tmp.name)
        self.ordner = self.basis / "Termine"
        self.ordner.mkdir()
        self.auto = self.basis / "Auto-Sicherung"
        self.a = _termin_anlegen(self.ordner, "A.sqlite", "Alt")
        self.zip = str(self.basis / "s.zip")
        sicherung_erstellen(self.zip, ordner=self.ordner)
        self._verein_setzen(self.a, "Bestand")

    def _verein_setzen(self, pfad, verein):
        with contextlib.closing(sqlite3.connect(pfad)) as conn:
            conn.execute("UPDATE veranstaltung SET verein = ?", (verein,))
            conn.commit()

    _verein = staticmethod(TestVorDemUeberschreibenAufheben._verein)

    def _alles(self, ordner=None):
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in (ordner or self.ordner).iterdir()}

    def _hinweise(self, *unlesbar):
        vorher = self._alles()
        gefunden = db_sicherung.unterbrochene_ersetzungen(self.ordner, unlesbar)
        self.assertEqual(self._alles(), vorher, "Suchen darf nichts ändern")
        return [(u.name, self._verein(u.kopie)) for u in gefunden]

    def _abgebrochen(self, name="A.sqlite", kopie=True):
        """Wie nach einem Absturz zwischen dem Beiseitelegen und dem Einsetzen."""
        if kopie:
            db_sicherung._vor_ueberschreiben_aufheben(self.ordner / name, self.auto)
        os.rename(self.ordner / name, self.ordner / f".{name}.x1.alt")
        (self.ordner / f".{name}.x3.tmp").write_bytes(b"neu")

    def test_fehlender_termin_neben_einem_mit_aehnlichem_namen(self):
        _termin_anlegen(self.ordner, "A-.sqlite", "Strich")
        db_sicherung._vor_ueberschreiben_aufheben(self.a, self.auto)
        self._abgebrochen("A-.sqlite")
        self.assertEqual(self._hinweise(), [("A-.sqlite", "Strich")])

    def test_fehlender_termin_mit_kopie(self):
        self.assertEqual(self._hinweise(), [])
        self._abgebrochen()
        self.assertEqual(self._hinweise(), [("A.sqlite", "Bestand")])
        self.assertEqual(db_sicherung.unterbrochene_ersetzungen(self.basis / "gibt es nicht"), [])

    def test_mehrere_termine(self):
        for name in ("B.sqlite", "C.sqlite"):
            _termin_anlegen(self.ordner, name, f"Verein {name[0]}")
            self._abgebrochen(name)
        self.assertEqual(self._hinweise(), [("B.sqlite", "Verein B"), ("C.sqlite", "Verein C")])

    def test_kein_hinweis_ohne_grund(self):
        with self.subTest("keine Kopie"):
            self._abgebrochen(kopie=False)
            self.assertEqual(self._hinweise(), [])
        with self.subTest("Termin da und lesbar"):
            os.rename(self.ordner / ".A.sqlite.x1.alt", self.a)
            db_sicherung._vor_ueberschreiben_aufheben(self.a, self.auto)
            (self.ordner / ".A.sqlite.x1.alt").write_bytes(b"alt")
            self.assertEqual(self._hinweise(), [])
        with self.subTest("leerer Rest: noch nichts beiseitegelegt"):
            self.a.unlink()
            (self.ordner / ".A.sqlite.x1.alt").write_bytes(b"")
            self.assertEqual(self._hinweise(), [])
        with self.subTest("kein Rest: mit Absicht weg"):
            (self.ordner / ".A.sqlite.x1.alt").unlink()
            self.assertEqual(self._hinweise(), [])

    def test_unlesbarer_termin_braucht_eine_lesbare_kopie(self):
        self._abgebrochen()
        self.a.write_bytes(b"kaputt")
        self.assertEqual(self._hinweise(), [])
        self.assertEqual(self._hinweise("A.sqlite"), [("A.sqlite", "Bestand")])
        kopie, = self.auto.iterdir()
        kopie.write_bytes(b"auch kaputt")
        self.assertEqual(db_sicherung.unterbrochene_ersetzungen(self.ordner, ["A.sqlite"]), [])

    def test_juengste_kopie_auch_wenn_weiterbearbeitet(self):
        for verein in ("eins", "zwei"):
            self._verein_setzen(self.a, verein)
            juengste = db_sicherung._vor_ueberschreiben_aufheben(self.a, self.auto)
        self._abgebrochen(kopie=False)
        self.assertEqual(self._hinweise(), [("A.sqlite", "zwei")])
        self._verein_setzen(juengste, "weitergearbeitet")
        os.utime(juengste, (4e9, 4e9))
        self.assertEqual(self._hinweise(), [("A.sqlite", "weitergearbeitet")])

    def test_eine_aeltere_weiterbearbeitete_kopie_zaehlt_nicht(self):
        aeltere = db_sicherung._vor_ueberschreiben_aufheben(self.a, self.auto)
        self._verein_setzen(aeltere, "alt, weitergearbeitet")
        os.utime(aeltere, (4e9, 4e9))
        self._verein_setzen(self.a, "zuletzt")
        self._abgebrochen()
        self.assertEqual(self._hinweise(), [("A.sqlite", "zuletzt")])

    def test_waehrend_ein_anderes_fenster_ersetzt(self):
        """Dessen Zwischenstand ist kein Abbruch, und seine Dateien bleiben liegen. Ein echter zweiter Prozess, der dann abstürzt."""
        self._abgebrochen()
        skript = ("import pathlib, sys, db_sicherung\n"
                  "with db_sicherung._wiederherstellen_sperre(pathlib.Path(sys.argv[1])):\n"
                  "    print('da', flush=True); sys.stdin.read()")
        with subprocess.Popen([sys.executable, "-c", skript, str(self.ordner)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              cwd=os.path.dirname(os.path.abspath(db_sicherung.__file__))) as anderes:
            try:
                self.assertEqual(anderes.stdout.readline().strip(), b"da")
                self.assertEqual(self._hinweise(), [])
                vorher = self._alles()
                self.assertFalse(db_sicherung.reste_entfernen(self.a))
                self.assertEqual(self._alles(), vorher)
            finally:
                anderes.kill()
        self.assertEqual(self._hinweise(), [("A.sqlite", "Bestand")])
        self.assertTrue(db_sicherung.reste_entfernen(self.a))
        self.assertEqual(self._alles(), {})

    def test_wiederherstellen_haelt_die_sperre_und_gibt_sie_frei(self):
        def frei():
            with db_sicherung._wiederherstellen_sperre(self.ordner, allein=True) as allein:
                return allein

        gesehen = []
        for fehler in (None, RuntimeError("Einspruch")):
            def einspruch():
                gesehen.append(frei())
                with db_sicherung._wiederherstellen_sperre(self.ordner) as zweites:  # zwei Fenster dürfen zugleich
                    gesehen.append(zweites)
                gesehen.append(frei())  # das zweite nimmt dem ersten die Sperre nicht weg
                if fehler:
                    raise fehler

            with contextlib.suppress(RuntimeError):
                sicherung_wiederherstellen(self.zip, {"A.sqlite": "A.sqlite"}, ordner=self.ordner, vor_dem_ersetzen=einspruch)
            self.assertTrue(frei())
        self.assertEqual(gesehen, [False, True, False] * 2)

    def test_ohne_sperre_geht_das_wiederherstellen_trotzdem(self):
        with patch("db_sicherung.tempfile.gettempdir", lambda: str(self.basis / "gibt es nicht")):
            sicherung_wiederherstellen(self.zip, {"A.sqlite": "A.sqlite"}, ordner=self.ordner)
            self.assertFalse(db_sicherung.reste_entfernen(self.a))
        self.assertEqual(self._verein(self.a), "Alt")

    def test_kopie_als_termin_ueberschreibt_nie(self):
        self._abgebrochen()
        eintrag, = db_sicherung.unterbrochene_ersetzungen(self.ordner)
        kopie_vorher = self._alles(self.auto)
        self.assertEqual(db_sicherung.kopie_als_termin(self.ordner, eintrag), "A.sqlite")
        self.assertEqual((self._verein(self.a), self._alles(self.auto)), ("Bestand", kopie_vorher))
        self.assertEqual(self._hinweise(), [])
        self._verein_setzen(self.a, "Neu")
        self.assertEqual(db_sicherung.kopie_als_termin(self.ordner, eintrag), "A (2).sqlite")
        self.assertEqual((self._verein(self.a), self._verein(self.ordner / "A (2).sqlite")), ("Neu", "Bestand"))

    def test_kopie_als_termin_nicht_neben_ein_fremdes_journal(self):
        self._abgebrochen()
        (self.ordner / "A.sqlite-journal").write_bytes(b"fremd")
        (self.ordner / "A (2).sqlite-wal").write_bytes(b"fremd")
        eintrag, = db_sicherung.unterbrochene_ersetzungen(self.ordner)
        self.assertEqual(db_sicherung.kopie_als_termin(self.ordner, eintrag), "A (3).sqlite")

    def test_kopie_als_termin_nach_fehler_oder_wettlauf(self):
        self._abgebrochen()
        eintrag, = db_sicherung.unterbrochene_ersetzungen(self.ordner)
        vorher = self._alles()
        with patch("db_sicherung.oeffne_termin_lesend", side_effect=OSError(28, "voll")), self.assertRaises(OSError):
            db_sicherung.kopie_als_termin(self.ordner, eintrag)
        self.assertEqual(self._alles(), vorher)
        self.a.write_bytes(b"eben entstanden")  # nach der Wahl des Namens
        with patch("db_sicherung.eindeutigen_dateinamen_finden", lambda *_a: "A.sqlite"), self.assertRaises(FileExistsError):
            db_sicherung.kopie_als_termin(self.ordner, eintrag)
        self.assertEqual(self.a.read_bytes(), b"eben entstanden")

    def test_reste_entfernen_nur_von_diesem_termin(self):
        self.a.unlink()
        eigene = [".A.sqlite.x1.alt", ".A.sqlite.x2.tmp", ".A.sqlite-journal.x3.alt", ".A.sqlite-wal.x4.alt", ".A.sqlite-shm.x5.alt",
                  ".A.sqlite-journal.x6.tmp", "A.sqlite-journal", "A.sqlite-wal", "A.sqlite-shm"]
        fremde = [".A (2).sqlite.x1.alt", ".AA.sqlite.x1.tmp", ".A.sqlite.b.sqlite.x1.alt", "A (2).sqlite-journal", "A (2).sqlite",
                  ".A.sqlite", "A.sqlite.alt", ".A.sqlite.x.txt"]
        for name in eigene + fremde:
            (self.ordner / name).write_bytes(b"x")
        self.assertTrue(db_sicherung.reste_entfernen(self.a))
        self.assertEqual(sorted(self._alles()), sorted(fremde))

    def test_reste_entfernen_laesst_das_journal_eines_vorhandenen_termins(self):
        for name in ("A.sqlite-journal", ".A.sqlite.x1.alt"):
            (self.ordner / name).write_bytes(b"x")
        self.assertTrue(db_sicherung.reste_entfernen(self.a))
        self.assertEqual(sorted(self._alles()), ["A.sqlite", "A.sqlite-journal"])

    def test_absturz_an_jeder_stelle(self):
        """Echter Abbruch vor jeder Umbenennung, Termin und Sicherung mit Journal. Danach ist der Termin lesbar oder es gibt den
        Hinweis mit dem bisherigen Stand; nach dem Löschen bleibt nichts zurück."""
        TestSicherungMomentaufnahme._halb_geschrieben(self, self.a)
        mit_journal = str(self.basis / "j.zip")
        sicherung_erstellen(mit_journal, ordner=self.ordner)
        start = {p.name: p.read_bytes() for p in self.ordner.iterdir()}
        self.assertEqual(sorted(start), ["A.sqlite", "A.sqlite-journal"])
        skript = ("import os, pathlib, sys, db_sicherung\n"
                  "echt, n = os.replace, [int(sys.argv[3])]\n"
                  "def ersetzen(a, b):\n"
                  "    n[0] -= 1\n"
                  "    if n[0] < 0: os._exit(7)\n"
                  "    echt(a, b)\n"
                  "os.replace = ersetzen\n"
                  "db_sicherung.sicherung_wiederherstellen(sys.argv[1], {'A.sqlite': 'A.sqlite'}, ordner=pathlib.Path(sys.argv[2]))")
        hinweise = 0
        for schritt in range(20):
            for p in [*self.ordner.iterdir(), *(self.auto.iterdir() if self.auto.exists() else ())]:
                p.unlink()
            for name, inhalt in start.items():
                (self.ordner / name).write_bytes(inhalt)
            code = subprocess.run([sys.executable, "-c", skript, mit_journal, str(self.ordner), str(schritt)],
                                  cwd=os.path.dirname(os.path.abspath(db_sicherung.__file__)), check=False).returncode
            if code == 0:
                break
            self.assertEqual(code, 7)
            with self.subTest(schritt=schritt):
                unlesbar = [t.dateiname for t in db.liste_termine(self.ordner) if not t.lesbar]
                gefunden = db_sicherung.unterbrochene_ersetzungen(self.ordner, unlesbar)
                if gefunden:
                    hinweise += 1
                    self.assertEqual([self._verein(u.kopie) for u in gefunden], ["Bestand"])
                else:
                    self.assertEqual(unlesbar, [])
                    self.assertTrue(self.a.exists())
                self.a.unlink(missing_ok=True)
                self.assertTrue(db_sicherung.reste_entfernen(self.a))
                self.assertEqual(self._alles(), {})
                self.assertEqual(db_sicherung.unterbrochene_ersetzungen(self.ordner), [])
        self.assertEqual(code, 0)
        self.assertGreater(hinweise, 0)


class TestStartsZuordnen(unittest.TestCase):
    """Auftrag 14, S1/S2: Welcher Start der Kopie ist derselbe wie im Termin? Im Zweifel keiner."""

    CHIP, ANDERER = "276098100000001", "276098100000002"

    @staticmethod
    def _start(id, nachname="Muster", vorname="Max", hund="Rex", art="ED", stufe=1, disziplin="Flächensuche", chip=None):
        return {"id": id, "nachname": nachname, "vorname": vorname, "rufname_hund": hund, "art": art, "stufe": stufe,
                "disziplin": disziplin, "chip_nr": chip}

    def test_ein_start_gegen_einen(self):
        s, c, a = self._start, self.CHIP, self.ANDERER
        faelle = (
            ("gleich", s(2), s(2), True),
            ("andere Kennnummer", s(2), s(7), True),
            ("andere Schreibweise", s(2), s(7, nachname=" MUSTER ", stufe="1"), True),
            ("andere LK", s(2), s(2, stufe=2), False),
            ("andere Disziplin", s(2), s(2, disziplin="Trümmerfeld"), False),
            ("Einzeldisziplin und Dreikampf", s(2), s(2, art="DK", disziplin=None), False),
            ("Dreikampf ohne und mit leerer Disziplin", s(2, art="DK", disziplin=None), s(2, art="DK", disziplin=""), True),
            ("zweiter Hund", s(2), s(2, hund="Bo"), False),
            ("anderer Vorname", s(2), s(2, vorname="Mia"), False),
            ("gleicher Name, anderer Chip", s(2, chip=c), s(2, chip=a), False),
            ("Name berichtigt, gleicher Chip", s(2, chip=c), s(2, nachname="Mustermann", hund="Rexi", chip=c), True),
            ("Name und Kennnummer anders, gleicher Chip", s(2, chip=c), s(7, nachname="Mustermann", chip=c), False),
            ("gleicher Hund, andere führt", s(2, chip=c), s(2, vorname="Mia", chip=c), False),
            ("Chip nachgetragen", s(2, chip=c), s(2), True),
            ("ohne Rufname, gleiche Kennnummer", s(2, hund=""), s(2, hund=""), True),
            ("ohne Rufname, andere Kennnummer", s(2, hund=""), s(7, hund=""), False),
            ("fremde Werte", s(2), s(2, nachname=b"Muster", stufe=b"1"), False),
            ("Kopie ohne Angaben zur Prüfung", s(2), {"id": 2, "nachname": "Muster", "vorname": "Max", "rufname_hund": "Rex"}, False),
        )
        for name, eigen, kopie, erwartet in faelle:
            with self.subTest(name):
                self.assertEqual(db.starts_zuordnen([eigen], [kopie]), {2: kopie["id"]} if erwartet else {})
                self.assertEqual(db.starts_zuordnen([kopie], [eigen]), {kopie["id"]: 2} if erwartet else {})

    def test_mehrere_gleiche(self):
        s = self._start
        faelle = (
            ("dieselben Kennnummern", [s(1), s(2)], [s(1), s(2)], {1: 1, 2: 2}),
            ("einer fehlt im Termin", [s(1)], [s(1), s(2)], {}),
            ("einer fehlt in der Kopie", [s(1), s(2)], [s(2)], {}),
            ("ganz andere Kennnummern", [s(1), s(2)], [s(3), s(4)], {}),
            ("zwei Hunde gleichen Namens mit Chip", [s(1, chip=self.CHIP), s(2, chip=self.ANDERER)],
             [s(5, chip=self.ANDERER), s(6, chip=self.CHIP)], {1: 6, 2: 5}),
            ("ohne Chip passt zu beiden", [s(1)], [s(5, chip=self.ANDERER), s(6, chip=self.CHIP)], {}),
            ("über Kreuz", [s(1), s(2, hund="Bo")], [s(2), s(1, hund="Bo")], {1: 2, 2: 1}),
        )
        for name, eigene, kopie, erwartet in faelle:
            with self.subTest(name):
                self.assertEqual(db.starts_zuordnen(eigene, kopie), erwartet)


class TestZweiRechner(unittest.TestCase):
    """Auftrag 14, S1, S2 und S5: Beide Rechner haben nach einer gemeinsamen Sicherung einen Start mit derselben Kennnummer angelegt."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.basis = pathlib.Path(tmp.name)

    def _datei(self, name, *starts):
        conn = init_db(str(self.basis / name))
        self.addCleanup(conn.close)
        set_veranstaltung(conn, verein="V", datum="2027-03-06")
        ids = []
        for (nachname, hund, art, stufe, disziplin), punkte in starts:
            ids.append(add_teilnehmer(conn, NeuerTeilnehmer(nachname, "Max", hund, art, stufe, disziplin)))
            if punkte:
                eintragen_ergebnis(conn, ids[-1], "Flächensuche", *punkte)
        return conn, ids

    FL1, FL2, DK = ("Muster", "Rex", "ED", 1, "Flächensuche"), ("Muster", "Rex", "ED", 2, "Flächensuche"), ("Muster", "Rex", "DK", 1, None)

    def _punkte(self, conn):
        return [tuple(z) for z in conn.execute("SELECT teilnehmer_id, suche_flaechensuche FROM ergebnisse ORDER BY 1").fetchall()]

    def test_punkte_kommen_nie_in_einen_anderen_start(self):
        for anderer in (self.FL2, self.DK, ("Muster", "Bo", "ED", 1, "Flächensuche")):
            with self.subTest(anderer):
                kopie, _ids = self._datei(f"k{anderer}.sqlite", (self.FL1, (50, 30)))
                termin, (tid,) = self._datei(f"t{anderer}.sqlite", (anderer, None))
                self.assertEqual(db.ergebnis_unterschiede(kopie, termin), [])
                self.assertEqual(db.ergebnis_werte_wiederherstellen(termin, kopie, [(tid, "Flächensuche")]), 0)
                self.assertEqual(self._punkte(termin), [(tid, None)])
                nicht, nur_termin = db.ergebnisse_nicht_zuzuordnen(kopie, termin)
                self.assertEqual(nicht, [{"name": "Muster, Max – Rex (Fläche LK 1)", "werte": [
                    {"schluessel": "Flächensuche", "bezeichnung": "Flächensuche", "kopie": (50, 30)}]}])
                self.assertEqual(nur_termin, 0)

    def test_gleicher_start_unter_anderer_kennnummer(self):
        kopie, _ids = self._datei("k.sqlite", (self.DK, None), (self.FL2, None), (self.FL1, (50, 30)))
        db.delete_teilnehmer(kopie, 2)
        termin, (fl1, dk) = self._datei("t.sqlite", (self.FL1, (10, 5)), (self.DK, (20, 10)))
        unterschiede = db.ergebnis_unterschiede(kopie, termin)
        self.assertEqual([(u["teilnehmer_id"], u["name"], u["werte"][0]["kopie"]) for u in unterschiede],
                         [(fl1, "Muster, Max – Rex (Fläche LK 1)", (50, 30)), (dk, "Muster, Max – Rex (DK LK 1)", (None, None))])
        self.assertEqual(db.ergebnis_werte_wiederherstellen(termin, kopie, [(fl1, "Flächensuche")]), 1)
        self.assertEqual(self._punkte(termin), [(fl1, 50), (dk, 20)])
        self.assertEqual(db.ergebnisse_nicht_zuzuordnen(kopie, termin), ([], 0))
        self.assertEqual(db.fehlende_teilnehmer(kopie, termin), [])

    def test_ergebnisse_nur_im_termin_werden_gezaehlt(self):
        kopie, _ids = self._datei("k.sqlite", (self.FL1, (50, 30)))
        termin, _ids = self._datei("t.sqlite", (self.FL1, (50, 30)), (self.FL2, (0, 0)), (self.DK, None))
        self.assertEqual(db.ergebnis_unterschiede(kopie, termin), [])
        self.assertEqual(db.ergebnisse_nicht_zuzuordnen(kopie, termin), ([], 1))

    def test_verdraengter_start_kommt_zusaetzlich_zurueck(self):
        """S5: Unter seiner Kennnummer steht im Termin ein anderer Start. Er bekommt eine neue, der andere bleibt, wie er ist."""
        kopie, (alt,) = self._datei("k.sqlite", (self.FL1, (50, 30)))
        termin, ids = self._datei("t.sqlite", (self.FL2, (10, 5)), (self.DK, None))
        db.delete_teilnehmer(termin, ids[1])  # seine Nummer wird nicht neu vergeben
        self.assertEqual(db.fehlende_teilnehmer(kopie, termin), [])
        self.assertEqual([(t["id"], jetzt["stufe"]) for t, jetzt in db.verdraengte_teilnehmer(kopie, termin)], [(alt, 2)])
        web_beleg.starter_eintragen(kopie, "d", "t", {alt: "eigener"})
        web_beleg.starter_eintragen(termin, "d", "t", {ids[0]: "anderer"})
        sicherung = db.teilnehmer_sichern(kopie, alt)
        self.assertTrue(sicherung["web_starter"])
        self.assertIsNone(db.teilnehmer_wiederherstellen(termin, sicherung))
        neu = db.teilnehmer_wiederherstellen(termin, sicherung, neue_id=True)
        self.assertEqual(neu, ids[1] + 1)
        self.assertEqual(self._punkte(termin), [(ids[0], 10), (neu, 50)])
        self.assertEqual((web_beleg.starter_von(termin, ids[0]), web_beleg.starter_von(termin, neu)), ([("d", "t", "anderer")], []))
        self.assertEqual(db.verdraengte_teilnehmer(kopie, termin), [])  # nicht noch einmal
        self.assertEqual(add_teilnehmer(termin, NeuerTeilnehmer("Neu", "N", "Bo", "DK", 1)), neu + 1)


class TestWasWegfaellt(unittest.TestCase):
    """Der Satz „Beim Überschreiben fallen weg: …“ (UX-Test 12/2026, N-2)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.hier, self.dort = (pathlib.Path(tmp.name) / n for n in ("hier.sqlite", "dort.sqlite"))
        with contextlib.closing(init_db(str(self.hier))) as conn:
            set_veranstaltung(conn, verein="Testverein", datum="2026-09-19")
            for name in ("Albers", "Brandt", "Claasen"):
                add_teilnehmer(conn, NeuerTeilnehmer(nachname=name, vorname="A", rufname_hund="Aika", art="DK", stufe=1))
        self.dort.write_bytes(self.hier.read_bytes())

    def _sql(self, pfad, *befehle):
        with contextlib.closing(sqlite3.connect(pfad)) as conn, conn:
            for befehl in befehle:
                conn.execute(befehl)

    def _weg(self):
        return was_wegfaellt(fassung_im_ordner(self.hier), fassung_im_ordner(self.dort))

    def test_gleich(self):
        self.assertEqual(self._weg(), [])

    def test_was_nur_in_der_sicherung_steht_faellt_nicht_weg(self):
        self._sql(self.dort, "UPDATE teilnehmer SET startnummer = id, bezahlt = 1",
                  "UPDATE ergebnisse SET suche_flaechensuche = 50 WHERE teilnehmer_id = 1")
        self.assertEqual(self._weg(), [])

    def test_alles_was_zaehlt(self):
        self._sql(self.hier, "UPDATE teilnehmer SET startnummer = id WHERE id < 3", "UPDATE teilnehmer SET bezahlt = 1 WHERE id = 1",
                  "UPDATE ergebnisse SET suche_flaechensuche = 0 WHERE teilnehmer_id = 1",
                  "UPDATE teilnehmer SET verein = 'Neu' WHERE id = 2", "UPDATE veranstaltung SET ort = 'Halle'",
                  "INSERT INTO zeitplan_richter (name, reihenfolge) VALUES ('Muster', 1)")
        self.assertEqual(self._weg(), ["1 Ergebnis", "2 Startnummern", "1 bezahlte Gebühr", "andere Angaben zu 1 Teilnehmer",
                                       "der Zeitplan", "Termindaten"])

    def test_teilnehmer_mit_ergebnis_fehlt(self):
        self._sql(self.hier, "UPDATE ergebnisse SET suche_flaechensuche = 50 WHERE teilnehmer_id = 3")
        self._sql(self.dort, "DELETE FROM teilnehmer WHERE id >= 2")
        self.assertEqual(self._weg(), ["2 Teilnehmer (davon 1 mit Ergebnis)"])

    def test_berichtigter_name_ist_kein_verlorener_teilnehmer(self):
        self._sql(self.hier, "UPDATE teilnehmer SET nachname = 'Albertz', startnummer = 1 WHERE id = 1")
        self.assertEqual(self._weg(), ["1 Startnummer", "andere Angaben zu 1 Teilnehmer"])

    def test_gleiche_kennnummer_eines_anderen_starts(self):
        """Nach der Sicherung auf zwei Rechnern gemeldet: gleiche id, andere Person oder andere Prüfung."""
        self._sql(self.hier, "UPDATE teilnehmer SET startnummer = 7 WHERE id = 3")
        for aenderung in ("vorname = 'Jan', rufname_hund = 'Rex'", "nachname = 'Kurz', vorname = 'Eva'", "stufe = 2"):
            self.dort.write_bytes(self.hier.read_bytes())
            self._sql(self.dort, f"UPDATE teilnehmer SET {aenderung} WHERE id = 3")
            self.assertEqual(self._weg(), ["1 Teilnehmer"], aenderung)

    def test_aeltere_datei_ohne_neue_spalten_und_tabellen(self):
        self._sql(self.hier, "INSERT INTO zeitplan_richter (name, reihenfolge) VALUES ('Muster', 1)",
                  "INSERT INTO zeitplan_eintrag (richter_id, reihenfolge, typ, bezeichnung, dauer_minuten) "
                  "VALUES (1, 1, 'pause', 'Mittag', 30)")
        self.dort.write_bytes(self.hier.read_bytes())
        self._sql(self.dort, "ALTER TABLE zeitplan_eintrag DROP COLUMN startversatz")
        self.assertEqual(self._weg(), [])
        self._sql(self.dort, "DROP TABLE zeitplan_eintrag", "DROP TABLE zeitplan_richter")
        self.assertEqual(self._weg(), ["der Zeitplan"])

    def test_andere_kennnummern_stoeren_nicht(self):
        """Auf einem anderen Rechner neu eingelesen: gleiche Starts, andere ids."""
        self._sql(self.dort, "UPDATE teilnehmer SET id = id + 100")
        self.assertEqual(self._weg(), [])

    def test_haken_der_checkliste(self):
        """Sie zählen nicht zum Stand (schon das Sichern hakt etwas ab), gehen aber verloren und werden genannt."""
        self._sql(self.hier, "UPDATE veranstaltung SET checkliste = 'x'")
        self.assertEqual(self._weg(), [db_sicherung.WEG_NUR_HAKEN])

    def test_nicht_lesbar_ist_nicht_feststellbar(self):
        self.hier.write_bytes(b"kaputt")
        self.assertIsNone(self._weg())


class TestFassungen(unittest.TestCase):
    """Rückfrage „Termin bereits vorhanden“ und gleiche Zeilen der Terminliste (UX-Test 12/2026, B19 und B20)."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.ordner = pathlib.Path(self._tmpdir.name) / "termine"
        self.ordner.mkdir()
        self.zip = str(pathlib.Path(self._tmpdir.name) / "s.zip")
        self.pfad = _termin_anlegen(self.ordner, "A.sqlite")

    def tearDown(self):
        self._tmpdir.cleanup()

    def _aendern(self, verein="Geändert"):
        with contextlib.closing(init_db(str(self.pfad))) as conn:
            set_veranstaltung(conn, verein=verein, datum="2026-09-19")

    def _vergleich(self, passwort=None):
        return fassungen_vergleich(fassung_im_ordner(self.pfad), fassung_in_sicherung(self.zip, "A.sqlite", passwort))

    def test_angaben_beider_fassungen(self):
        with contextlib.closing(init_db(str(self.pfad))) as conn:
            eintragen_ergebnis(conn, list_teilnehmer(conn)[0]["id"], "Flächensuche", 50, 30)
            add_teilnehmer(conn, NeuerTeilnehmer(
                nachname="Beispiel", vorname="Eva", rufname_hund="Luna", art="DK", stufe=1))
        for passwort in (None, "geheim"):
            sicherung_erstellen(self.zip, passwort=passwort, ordner=self.ordner)
            for fassung in (fassung_im_ordner(self.pfad), fassung_in_sicherung(self.zip, "A.sqlite", passwort)):
                self.assertTrue(fassung.lesbar)
                self.assertEqual((fassung.verein, fassung.datum, fassung.teilnehmer, fassung.bewertet),
                                 ("Testverein", "2026-09-19", 2, 1))
                self.assertLess(abs((datetime.datetime.now() - fassung.zeit).total_seconds()), 60)
            self.assertEqual(self._vergleich(passwort), "Beide haben denselben Stand.")
        self.assertEqual(sorted(p.name for p in self.ordner.iterdir()), ["A.sqlite"])

    def test_aeltere_sicherung_wird_genannt(self):
        sicherung_erstellen(self.zip, ordner=self.ordner)
        self._aendern()
        spaeter = datetime.datetime.now().timestamp() + 3600
        os.utime(self.pfad, (spaeter, spaeter))
        self.assertIn("Sicherung ist vermutlich älter", self._vergleich())

    def test_neuere_sicherung(self):
        sicherung_erstellen(self.zip, ordner=self.ordner)
        self._aendern()
        vorher = datetime.datetime.now().timestamp() - 7200
        os.utime(self.pfad, (vorher, vorher))
        self.assertIn("Sicherung ist vermutlich neuer", self._vergleich())

    #: Zurückgeholte Kopie der Sicherung vom 01.09.: Die Dateizeit ist die des Imports.
    _ZURUECKGEHOLT = Fassung(zeit=datetime.datetime(2026, 9, 19, 12), lesbar=True, summe="a", vermerk="a",
                             gesichert=datetime.date(2026, 9, 1), unveraendert=True)
    _IM_ZIP = Fassung(zeit=datetime.datetime(2026, 9, 10, 8), lesbar=True, summe="b")

    def _satz(self, vorhanden=None, sicherung=None):
        return fassungen_vergleich(dataclasses.replace(self._ZURUECKGEHOLT, **(vorhanden or {})),
                                   dataclasses.replace(self._IM_ZIP, **(sicherung or {})),
                                   jetzt=datetime.datetime(2026, 9, 20))

    def test_vermerk_geht_der_dateizeit_vor(self):
        self.assertIn("Sicherung ist vermutlich neuer", self._satz())
        self.assertIn("später noch einmal gesichert (11.09.2026)", self._satz({"gesichert": datetime.date(2026, 9, 11)}))
        gleicher_tag = {"gesichert": datetime.date(2026, 9, 10)}
        self.assertIn("am selben Tag", self._satz(gleicher_tag))
        self.assertIn("am selben Tag", self._satz({**gleicher_tag, "unveraendert": False, "summe": "c"}))
        self.assertIn("Sicherung ist vermutlich älter",
                      self._satz({"gesichert": datetime.date(2026, 9, 11), "unveraendert": False, "summe": "c"}))

    def test_vergleich_zurueckgeholte_aeltere_fassung_neu_gesichert(self):
        """Verifikation 24.12.2026, Fall a: Die spätere Sicherung vom 02. enthält die neueren Daten."""
        self.assertTrue(self._satz({"gesichert": datetime.date(2026, 9, 12)}).startswith("Unklar"))

    def test_vergleich_zwei_rechner_am_selben_tag(self):
        """Fall b: hier am 10. geholt und um 12 Uhr geändert, dort um 18 Uhr gesichert."""
        hier = {"zeit": datetime.datetime(2026, 9, 10, 12), "gesichert": datetime.date(2026, 9, 10),
                "unveraendert": False, "summe": "c"}
        self.assertIn("vermutlich neuer", self._satz(hier, {"zeit": datetime.datetime(2026, 9, 10, 18)}))

    def test_vergleich_mit_falscher_uhr(self):
        """Fall c: Die Uhr des sichernden Rechners stand auf 2020 oder weit in der Zukunft."""
        for jahr in (2020, 2031):
            for unveraendert in (True, False):
                satz = self._satz({"unveraendert": unveraendert}, {"zeit": datetime.datetime(jahr, 2, 1, 8)})
                self.assertIn("Unklar", satz)
                self.assertIn("Uhr eines Rechners falsch", satz)

    def test_vergleich_nennt_belegte_spaetere_aenderung(self):
        """Der Termin stammt aus genau dieser Sicherung und wurde danach geändert, unabhängig von jeder Uhr."""
        sicherung_erstellen(self.zip, ordner=self.ordner)
        sicherung_wiederherstellen(self.zip, {"A.sqlite": "A.sqlite"}, ordner=self.ordner)
        self._aendern()
        for zeit in (1.5e9, datetime.datetime.now().timestamp()):
            os.utime(self.pfad, (zeit, zeit))
            self.assertIn("Der vorhandene Termin wurde nach dieser Sicherung noch geändert", self._vergleich())

    def test_vergleich_mit_ruecksprung_datei_bleibt_unbekannt(self):
        """Ohne die Rücksprung-Datei wäre der gelesene Stand womöglich widersprüchlich."""
        for journal in (False, True):
            with zipfile.ZipFile(self.zip, "w") as zf:
                zf.write(self.pfad, "A.sqlite")
                if journal:
                    zf.writestr("A.sqlite-journal", b"x")
            self.assertEqual(fassung_in_sicherung(self.zip, "A.sqlite").lesbar, not journal)

    def test_fassung_in_sicherung_mit_arbeitsgrenze(self):
        sicherung_erstellen(self.zip, ordner=self.ordner)
        self.assertTrue(fassung_in_sicherung(self.zip, "A.sqlite").lesbar)
        with patch("db_termine._LESE_HOECHSTSCHRITTE", 0), patch("db_termine._LESE_SCHRITTWEITE", 1):
            self.assertFalse(fassung_in_sicherung(self.zip, "A.sqlite").lesbar)

    def test_sicherung_ohne_pruefsumme_nennt_den_termin_nicht(self):
        """Lässt sich die Prüfsumme nicht bilden, kommt der Termin ins ZIP, gilt aber nicht als vermerkt gesichert."""
        _termin_anlegen(self.ordner, "B.sqlite", "Ohne")
        echt = db.termin_stand

        def stand(conn):
            if conn.execute("SELECT verein FROM veranstaltung").fetchone()[0] == "Ohne":
                raise sqlite3.OperationalError("geht nicht")
            return echt(conn)

        gesichert, roh = {}, []
        with patch("db_sicherung.termin_stand", stand):
            anzahl = sicherung_erstellen(self.zip, ordner=self.ordner, gesichert=gesichert, roh_gesichert=roh)
        self.assertEqual((anzahl, roh, list(gesichert)), (2, [], [str(self.pfad)]))
        self.assertEqual(sicherung_inhalt(self.zip), ["A.sqlite", "B.sqlite"])

    def test_unlesbares_verhindert_die_rueckfrage_nicht(self):
        sicherung_erstellen(self.zip, passwort="geheim", ordner=self.ordner)
        self.assertFalse(fassung_in_sicherung(self.zip, "A.sqlite", "falsch").lesbar)
        self.assertFalse(fassung_in_sicherung(self.zip, "fehlt.sqlite", "geheim").lesbar)
        _beschaedigtes_zip_schreiben(self.zip)
        self.assertFalse(fassung_in_sicherung(self.zip, "a.sqlite").lesbar)
        with zipfile.ZipFile(self.zip, "w") as zf:
            zf.writestr("A.sqlite", b"kein Termin")
            zf.writestr(zipfile.ZipInfo("ohne-zeit.sqlite"), b"")
        self.assertIn("Stand unbekannt", self._vergleich())
        self.assertIsNone(fassung_in_sicherung(self.zip, "ohne-zeit.sqlite").zeit)
        self.pfad.write_bytes(b"kaputt")
        self.assertFalse(fassung_im_ordner(self.pfad).lesbar)
        self.assertEqual(fassung_im_ordner(self.ordner / "fehlt.sqlite"), Fassung())

    def test_aeltere_datei_ohne_neue_spalten(self):
        with contextlib.closing(sqlite3.connect(self.pfad)) as conn:
            conn.execute("ALTER TABLE teilnehmer DROP COLUMN keine_teilnahme")
            conn.execute("ALTER TABLE veranstaltung DROP COLUMN ausdrucke")
            conn.commit()
        with zipfile.ZipFile(self.zip, "w") as zf:
            zf.write(self.pfad, "A.sqlite")
        for fassung in (fassung_im_ordner(self.pfad), fassung_in_sicherung(self.zip, "A.sqlite")):
            self.assertTrue(fassung.lesbar)
            self.assertEqual((fassung.verein, fassung.teilnehmer), ("Testverein", 1))

    def test_fremde_objekte_werden_nicht_gelesen(self):
        with contextlib.closing(sqlite3.connect(self.pfad)) as conn:
            conn.execute("CREATE TRIGGER t AFTER INSERT ON teilnehmer BEGIN SELECT 1; END")
            conn.commit()
        with zipfile.ZipFile(self.zip, "w") as zf:
            zf.write(self.pfad, "A.sqlite")
        self.assertFalse(fassung_im_ordner(self.pfad).lesbar)
        self.assertFalse(fassung_in_sicherung(self.zip, "A.sqlite").lesbar)


if __name__ == "__main__":
    unittest.main(verbosity=2)
