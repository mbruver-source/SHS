"""Tests für den Prüfkasten tools/pruefung/ (Durchsicht 28.11.2026, Aufgabe A14): die Werkzeuge arbeiten nur lesend
bzw. auf Kopien. Nur erfundene Mini-Projekte in temporären Ordnern."""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ORDNER = os.path.dirname(os.path.abspath(__file__))
KASTEN = os.path.join(ORDNER, "tools", "pruefung")


def _ausfuehren(*argumente, env=None, cwd=None):
    umgebung = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    umgebung.update(env or {})
    return subprocess.run([sys.executable, *argumente], capture_output=True, text=True, encoding="utf-8",
                          env=umgebung, cwd=cwd)


class TestUhrSimulation(unittest.TestCase):
    def test_feste_uhr_nur_mit_umgebungsvariable(self):
        code = "import datetime; print(datetime.date.today(), datetime.datetime.now().isoformat())"
        mit = _ausfuehren("-c", code, env={"PYTHONPATH": KASTEN, "SHS_FAKE_HEUTE": "2027-01-02T12:00:00"})
        self.assertEqual(mit.stdout.split(), ["2027-01-02", "2027-01-02T12:00:00"], mit.stderr)
        ohne = _ausfuehren("-c", code, env={"PYTHONPATH": KASTEN, "SHS_FAKE_HEUTE": ""})
        self.assertNotEqual(ohne.stdout.split()[0], "2027-01-02")


@unittest.skipUnless(shutil.which("git"), "git fehlt")
class TestMutiere(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.projekt = os.path.join(self.tmp.name, "projekt")
        os.makedirs(self.projekt)
        self._datei("mini.py", "def gross(x):\n    return x > 10\n")
        self._datei("test_mini.py", "from mini import gross\n\n\ndef test_gross():\n    assert gross(11)\n    assert not gross(5)\n")
        self._datei("db_import.py", "X = 1\n")
        subprocess.run(["git", "init", "-q"], cwd=self.projekt, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.projekt, check=True)

    def _datei(self, name, text):
        with open(os.path.join(self.projekt, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)

    @staticmethod
    def _pruefsumme(pfad):
        with open(pfad, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    def test_findet_die_luecke_an_der_grenze_und_laesst_das_projekt_unberuehrt(self):
        vorher = self._pruefsumme(os.path.join(self.projekt, "mini.py"))
        arbeit = os.path.join(self.tmp.name, "arbeit")
        lauf = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py",
                           "--projekt", self.projekt, "--arbeit", arbeit)
        self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)
        self.assertIn("ÜBERLEBT: Zeile 2: Gt -> GtE", lauf.stdout)  # der Test prüft x == 10 nicht
        self.assertIn("getötet", lauf.stdout)
        self.assertEqual(self._pruefsumme(os.path.join(self.projekt, "mini.py")), vorher)
        # Die Kopie wird nach dem Lauf in den Ausgangszustand zurückgesetzt.
        self.assertEqual(self._pruefsumme(os.path.join(arbeit, "mini.py")), vorher)

    def test_nur_ausgewaehlte_ueberlebende_nachpruefen(self):
        liste = os.path.join(self.tmp.name, "nur.txt")
        with open(liste, "w", encoding="utf-8") as f:
            f.write("Zeile 2: Gt -> GtE\n")
        lauf = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py", "--projekt", self.projekt,
                           "--arbeit", os.path.join(self.tmp.name, "arbeit2"), "--nur", liste)
        self.assertIn("getötet 0, überlebt 1", lauf.stdout)

    def test_verweigert_fremden_arbeitsordner_und_pfade_ausserhalb(self):
        """QS Sicherheit 28.11.2026: Ein nicht leerer Ordner ohne Marke wird nie gelöscht; Modul nur relativ im Projekt."""
        fremd = os.path.join(self.tmp.name, "fremd")
        os.makedirs(fremd)
        wichtig = os.path.join(fremd, "wichtig.txt")
        with open(wichtig, "w", encoding="utf-8") as f:
            f.write("bleibt")
        lauf = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py", "--projekt", self.projekt,
                           "--arbeit", fremd)
        self.assertEqual(lauf.returncode, 2, lauf.stdout)
        self.assertTrue(os.path.exists(wichtig))
        ueber = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py", "--projekt", self.projekt,
                            "--arbeit", self.tmp.name)  # Elternordner des Projekts
        self.assertEqual(ueber.returncode, 2, ueber.stdout)
        self.assertTrue(os.path.exists(os.path.join(self.projekt, "mini.py")))
        for modul in (os.path.join(self.projekt, "mini.py"), "../mini.py"):
            with self.subTest(modul=modul):
                aus = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), modul, "test_mini.py", "--projekt", self.projekt)
                self.assertEqual(aus.returncode, 2, aus.stdout)
                self.assertIn("Verweigert", aus.stdout)

    def test_eigener_arbeitsordner_mit_marke_wird_neu_angelegt(self):
        arbeit = os.path.join(self.tmp.name, "eigene-kopie")
        for _ in range(2):  # der zweite Lauf überschreibt die Kopie des ersten (Marke vorhanden)
            lauf = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py", "--projekt", self.projekt,
                               "--arbeit", arbeit)
            self.assertEqual(lauf.returncode, 0, lauf.stdout + lauf.stderr)

    def test_verweigert_sperrliste_und_arbeitsordner_im_projekt(self):
        gesperrt = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "db_import.py", "test_mini.py", "--projekt", self.projekt)
        self.assertEqual(gesperrt.returncode, 2)
        self.assertIn("Verweigert", gesperrt.stdout)
        im_projekt = _ausfuehren(os.path.join(KASTEN, "mutiere.py"), "mini.py", "test_mini.py", "--projekt", self.projekt,
                                 "--arbeit", os.path.join(self.projekt, "kopie"))
        self.assertEqual(im_projekt.returncode, 2)
        self.assertIn("Verweigert", im_projekt.stdout)


class TestStatischePruefer(unittest.TestCase):
    def test_py311_check_findet_neuere_konstrukte(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "neu.py"), "w", encoding="utf-8") as f:
                f.write("import itertools\nx = {'a': 1}\nprint(f\"{x['a']}\")\nlist(itertools." + "batched([1], 1))\n")
            lauf = _ausfuehren(os.path.join(KASTEN, "py311_check.py"), tmp)
        self.assertIn("neu.py:", lauf.stdout)
        self.assertNotIn("Befunde: 0", lauf.stdout)

    def test_link_check_meldet_fehlendes_ziel(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.md"), "w", encoding="utf-8") as f:
                f.write("[ok](a.md) [kaputt](gibt-es-nicht.md) [extern](https://example.org)\n")
            lauf = _ausfuehren(os.path.join(KASTEN, "link_check.py"), tmp)
        self.assertIn("FEHLT: a.md -> gibt-es-nicht.md", lauf.stdout)
        self.assertIn("Fehler: 1", lauf.stdout)

    def test_projekt_ist_sauber_bei_den_billigen_pruefern(self):
        """Der Prüfkasten auf dem echten Projekt (nur lesend): keine 3.12-Konstrukte, OFFEN.md konsistent."""
        py = _ausfuehren(os.path.join(KASTEN, "py311_check.py"), ORDNER)
        self.assertIn("Befunde: 0", py.stdout, py.stdout)
        offen = _ausfuehren(os.path.join(KASTEN, "offen_check.py"), ORDNER)
        self.assertIn("in OFFEN verlinkt, Datei fehlt: []", offen.stdout)
        self.assertIn("nicht in OFFEN verlinkt: []", offen.stdout)


if __name__ == "__main__":
    unittest.main()
