"""Tests für tools/lasttest_web.py: Prüfregel (findet sie einen Verlust?), Lesen der Formulare, Schutz vor fremden
Adressen und ein sehr kurzer Lauf gegen das echte app_web mit SQLite. Nur erfundene Daten."""

import contextlib
import importlib.util
import io
import sys
import time
import unittest
from pathlib import Path

_DATEI = Path(__file__).resolve().parent / "tools" / "lasttest_web.py"
_SPEC = importlib.util.spec_from_file_location("lasttest_web", _DATEI)
lasttest = importlib.util.module_from_spec(_SPEC)
sys.modules["lasttest_web"] = lasttest  # dataclass sucht das Modul dort
_SPEC.loader.exec_module(lasttest)

T = "Trümmerfeld"
PUNKTE, STATUS = (1, "Punkte", T), (1, "Status", "")
LEER, FREI = ("", ""), (False, "", "")


def _eingabe(neu, geladen, start, seite=lasttest.TABELLE, einheit=PUNKTE, ausgang=lasttest.BESTAETIGT, dauer=1.0):
    return lasttest.Eingabe("richter01", seite, einheit, geladen, neu, start, start + dauer, ausgang)


def _pruefe(ende, *eingaben, einheit=PUNKTE, anfang=LEER, gruppen=None):
    return lasttest.pruefe_eingaben({einheit: anfang}, {einheit: ende}, list(eingaben), gruppen or {1: 1, 2: 2})


class TestPruefregel(unittest.TestCase):
    A, B = ("50", "30"), ("40", "20")

    def _zahlen(self, befund):
        return len(befund.verluste), len(befund.b19)

    def test_bestaetigt_und_vorhanden(self):
        self.assertEqual(self._zahlen(_pruefe(self.A, _eingabe(self.A, LEER, 1))), (0, 0))

    def test_bestaetigt_aber_nicht_vorhanden_ist_ein_verlust(self):
        befund = _pruefe(LEER, _eingabe(self.A, LEER, 1))
        self.assertEqual(self._zahlen(befund), (1, 0))
        protokoll = lasttest.Protokoll(time.perf_counter(), eingaben=[_eingabe(self.A, LEER, 1)])
        self.assertEqual(lasttest.exit_code(protokoll, befund), 1)
        self.assertEqual(lasttest.exit_code(protokoll, lasttest.Befund()), 0)

    def test_bewusst_geaendert_ist_kein_verlust(self):
        self.assertEqual(self._zahlen(_pruefe(
            self.B, _eingabe(self.A, LEER, 1), _eingabe(self.B, self.A, 5))), (0, 0))

    def test_veralteter_stand_je_nach_seite_und_zeit(self):
        erste = _eingabe(self.A, LEER, 1)
        for seite, start, erwartet in (
                (lasttest.TABELLE, 5, (1, 0)), (lasttest.BOGEN, 5, (1, 0)),
                (lasttest.EINZELSEITE, 5, (1, 0)), (lasttest.TABELLE, 1.5, (0, 1)),
                (lasttest.EINZELSEITE, 1.5, (0, 1))):
            with self.subTest(seite=seite, start=start):
                self.assertEqual(self._zahlen(_pruefe(self.B, erste, _eingabe(self.B, LEER, start, seite))), erwartet)

    def test_spaet_geladene_einzelseite_entschuldigt_nichts(self):
        erste, zweite = _eingabe(self.A, LEER, 1), _eingabe(self.B, LEER, 5, lasttest.EINZELSEITE)
        zweite.geladen_ab = 4  # nach dem Speichern geladen: Der Wert fehlte da schon
        self.assertEqual(self._zahlen(_pruefe(self.B, erste, zweite)), (1, 0))

    def test_fruehere_einzelseite_entschuldigt_nichts(self):
        self.assertEqual(self._zahlen(_pruefe(
            self.B, _eingabe(self.B, LEER, 1, lasttest.EINZELSEITE), _eingabe(self.A, self.B, 5))), (1, 0))

    def test_wert_ohne_bestaetigung_faellt_auf(self):
        self.assertEqual(self._zahlen(_pruefe(self.A)), (1, 0))
        self.assertEqual(self._zahlen(_pruefe(
            self.A, _eingabe(self.A, LEER, 1, ausgang=lasttest.KONFLIKT))), (1, 0))

    def test_unklare_eingabe_darf_dastehen_oder_fehlen(self):
        unklar = _eingabe(self.A, LEER, 1, ausgang=lasttest.UNKLAR)
        for ende in (self.A, LEER):
            self.assertEqual(self._zahlen(_pruefe(ende, unklar)), (0, 0))

    def test_status_und_folgen_fuer_weitere_starts(self):
        dq = (True, "", "")
        gesetzt = _eingabe(dq, FREI, 1, einheit=STATUS)
        self.assertEqual(self._zahlen(_pruefe(dq, gesetzt, einheit=STATUS, anfang=FREI)), (0, 0))
        self.assertEqual(self._zahlen(_pruefe(FREI, gesetzt, einheit=STATUS, anfang=FREI)), (1, 0))
        anderer_start = _eingabe(FREI, dq, 5, einheit=(2, "Status", ""))
        for gruppen, verluste in (({1: "a", 2: "a"}, 0), ({1: "a", 2: "b"}, 1)):
            befund = _pruefe(FREI, gesetzt, anderer_start, einheit=STATUS, anfang=FREI, gruppen=gruppen)
            self.assertEqual(self._zahlen(befund), (verluste, 0))

    def test_lauf_ohne_bestaetigte_eingabe_ist_ein_fehler(self):
        self.assertEqual(lasttest.exit_code(lasttest.Protokoll(0.0), lasttest.Befund()), 1)


class TestSeiten(unittest.TestCase):
    HTML = """<form method="post" action="/logout"><input type="hidden" name="csrf_token" value="x">
      <button type="submit">Abmelden</button></form>
      <form method="post" action="/ergebnisse"><input type="hidden" name="geladen_7" value="1,2||">
      <input name="suche_7" value="1"><input name="anzeige_7" value="2" readonly>
      <input type="checkbox" name="dq_7" value="1"><input type="radio" name="wahl" value="alle">
      <select name="abbruch_7"><option value="">keiner</option><option value="krankheit" selected>Krank</option></select>
      <textarea name="notiz_7">A &amp; B</textarea>
      <button type="submit">Speichern</button><button type="submit" name="weiter" value="bogen">Bogen</button></form>"""

    def test_formular_wie_im_browser(self):
        formular = lasttest.Seite(self.HTML).formular_mit("geladen_")
        self.assertEqual(formular.felder, {"geladen_7": "1,2||", "suche_7": "1", "anzeige_7": "2",
                                           "abbruch_7": "krankheit", "notiz_7": "A & B"})
        formular.haken("dq_7", True)
        self.assertIn(("dq_7", "1"), formular.daten((None, "")))
        self.assertNotIn(("weiter", "bogen"), formular.daten((None, "")))
        self.assertIn(("weiter", "bogen"), formular.daten(("weiter", "bogen")))

    def test_felder_werden_nie_geraten(self):
        formular = lasttest.Seite(self.HTML).formular_mit("geladen_")
        for schritt in (lambda: formular.setze("suche_8", "1"), lambda: formular.setze("anzeige_7", "3"),
                        lambda: formular.setze("abbruch_7", "unbekannt"), lambda: formular.haken("dq_8", True),
                        lambda: formular.daten(("weiter", "tabelle"))):
            self.assertRaises(lasttest.SeitenFehler, schritt)

    def _ausgaenge(self, html, *eingaben):
        antwort = lasttest.Antwort(200, {}, html, "/ergebnisse", 0, 1)
        problem = lasttest.ausgang_bestimmen(antwort, list(eingaben))
        return problem, [e.ausgang for e in eingaben]

    def test_konfliktmeldung_gilt_nur_fuer_ihre_zeile(self):
        html = f"""<table><tr id="zeile-1"><td></td></tr><tr class="meldung konflikt-zeile"><td><div role="alert">
          {T} wurde inzwischen von jemand anderem geändert</div></td></tr><tr id="zeile-2"><td></td></tr></table>"""
        eingaben = [_eingabe(("1", "1"), LEER, 0, einheit=(tid, "Punkte", T), ausgang=lasttest.UNKLAR)
                    for tid in (1, 2)]
        self.assertEqual(self._ausgaenge(html, *eingaben), (None, [lasttest.KONFLIKT, lasttest.BESTAETIGT]))

    def test_jeder_konflikttext_der_web_version_wird_zugeordnet(self):
        """Die Texte kommen aus app_web selbst, damit eine neue Formulierung hier auffällt."""
        import app_web_regeln
        texte = [app_web_regeln._gesperrt_konflikt_text({"disqualifiziert": 1}, [(T, 50, 30)]),
                 app_web_regeln._ohne_sperre_text([T], True)]
        for text in texte:
            with self.subTest(text):
                self.assertTrue(lasttest._meldung_betrifft(text, PUNKTE))
                self.assertFalse(lasttest._meldung_betrifft(text, (1, "Punkte", "Flächensuche")))
        self.assertTrue(lasttest._meldung_betrifft(
            app_web_regeln._status_konflikt_text({}, "wurde inzwischen von jemand anderem geändert"), STATUS))

    def test_unerwartete_antwort_wird_gemeldet(self):
        problem, ausgaenge = self._ausgaenge("<p>Etwas anderes</p>", _eingabe(
            ("1", "1"), LEER, 0, ausgang=lasttest.UNKLAR))
        self.assertIn("unerwartete Antwort", problem)
        self.assertEqual(ausgaenge, [lasttest.UNKLAR])


class TestSchutz(unittest.TestCase):
    def test_browser_bleibt_auf_dem_testserver(self):
        browser = lasttest.Browser(5555, 1, lasttest.Protokoll(time.perf_counter()), "richter01")
        self.assertEqual(browser._pfad("/teilnehmer/1", "/ergebnisse?q=a#meldung"), "/ergebnisse?q=a")
        for ziel in ("http://example.org/", "//example.org/x", "https://127.0.0.1:5555/", "http://127.0.0.1:5000/"):
            with self.subTest(ziel=ziel):
                self.assertRaises(lasttest.Stoerung, browser._pfad, "/", ziel)

    @unittest.skipUnless(importlib.util.find_spec("psycopg2"), "psycopg2 fehlt")
    def test_postgres_nur_auf_diesem_rechner(self):
        for dsn in ("postgresql://u:p@localhost:5432/x", "host=127.0.0.1 dbname=x"):
            self.assertIn(lasttest.lokale_dsn(dsn)["host"], lasttest.LOKALE_HOSTS)
        for dsn in ("", "dbname=x", "postgresql://u:p@db.example.org/x", "host=localhost,db.example.org dbname=x",
                    "host=localhost hostaddr=192.0.2.1 dbname=x", "service=echt host=localhost",
                    "postgresql://u:p@localhost/x?host=db.example.org"):
            with self.subTest(dsn=dsn):
                self.assertRaises(ValueError, lasttest.lokale_dsn, dsn)


@unittest.skipUnless(importlib.util.find_spec("flask") and importlib.util.find_spec("waitress"), "Flask/waitress fehlen")
class TestKurzerLauf(unittest.TestCase):
    def test_alte_und_neue_po(self):
        for po in ("alt", "neu"):
            with self.subTest(po=po):
                aus, fehler = io.StringIO(), io.StringIO()
                with contextlib.redirect_stdout(aus), contextlib.redirect_stderr(fehler):
                    code = lasttest.main(["--starts", "10", "--richter", "2", "--threads", "2", "--dauer", "1",
                                          "--pause", "0", "--frist", "60", "--zufall", "1", "--po", po])
                self.assertEqual(code, 0, aus.getvalue() + fehler.getvalue())
                self.assertIn("SQLite", aus.getvalue())
                self.assertRegex(aus.getvalue(), r"bestätigt: \d+")


if __name__ == "__main__":
    unittest.main()
