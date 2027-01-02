"""Tests für den Prüfkasten tools/pruefung/ (Durchsicht 28.11.2026, Aufgabe A14): die Werkzeuge arbeiten nur lesend
bzw. auf Kopien. Nur erfundene Mini-Projekte in temporären Ordnern."""

import ast
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest

ORDNER = os.path.dirname(os.path.abspath(__file__))
KASTEN = os.path.join(ORDNER, "tools", "pruefung")


def _ausfuehren(*argumente, env=None, cwd=None):
    umgebung = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    umgebung.update(env or {})
    return subprocess.run([sys.executable, *argumente], capture_output=True, text=True, encoding="utf-8",
                          env=umgebung, cwd=cwd)


def _importe(baum: ast.AST) -> dict[str, tuple[int, int, int]]:
    """Importierte Module, auch in Funktionen und über import_module/patch("modul.name"), mit der ersten Stelle
    (Zeile, Spalte, Platz in der Anweisung)."""
    gefunden: dict[str, tuple[int, int, int]] = {}
    for knoten in ast.walk(baum):
        namen = []
        if isinstance(knoten, ast.Import):
            namen = [a.name for a in knoten.names]
        elif isinstance(knoten, ast.ImportFrom) and not knoten.level:
            namen = [knoten.module or ""]
        elif (isinstance(knoten, ast.Call) and knoten.args and isinstance(knoten.args[0], ast.Constant)
              and getattr(knoten.func, "attr", getattr(knoten.func, "id", "")) in ("import_module", "__import__", "patch")):
            namen = [str(knoten.args[0].value)]
        for platz, name in enumerate(namen):
            name = name.split(".")[0]
            stelle = (knoten.lineno, knoten.col_offset, platz)
            gefunden[name] = min(stelle, gefunden.get(name, stelle))
    return gefunden


def _testklassen(baeume: dict[str, ast.AST]) -> set[str]:
    """Namen aller Klassen, die von TestCase erben, auch über andere Module, unter einem anderen Namen oder in if/try/Funktionen.
    Nur nach dem Namen: Zwei gleichnamige Klassen gelten als eine."""
    basen: dict[str, set[str]] = {}
    for baum in baeume.values():
        for knoten in ast.walk(baum):
            if isinstance(knoten, ast.ClassDef):
                basen.setdefault(knoten.name, set()).update(
                    getattr(b, "attr", getattr(b, "id", "")) for b in knoten.bases)
            elif isinstance(knoten, ast.ImportFrom):
                for a in knoten.names:
                    if a.asname:
                        basen.setdefault(a.asname, set()).add(a.name)
            elif isinstance(knoten, ast.Assign) and isinstance(knoten.value, (ast.Name, ast.Attribute)):
                for ziel in knoten.targets:
                    if isinstance(ziel, ast.Name):
                        basen.setdefault(ziel.id, set()).add(getattr(knoten.value, "attr", getattr(knoten.value, "id", "")))
    gruppe = {"TestCase", "IsolatedAsyncioTestCase"}
    while neu := {k for k, b in basen.items() if b & gruppe} - gruppe:
        gruppe |= neu
    return gruppe


def _import_im_text(text: str, oberflaeche: set[str]) -> str | None:
    """Das Modul der Oberfläche, das `text` als Python-Skript ohne Umleitung davor importiert."""
    try:
        importe = _importe(ast.parse(textwrap.dedent(text)))
    except (SyntaxError, ValueError):  # kein ganzes Skript, z. B. ein Teil eines f-Strings
        treffer = re.search(r"^\s*(?:from|import) (app|desktop_\w+)\b", text, re.MULTILINE)
        return treffer[1] if treffer and "testumgebung" not in text[:treffer.start()] else None
    stellen = {modul: stelle for modul, stelle in importe.items() if modul in oberflaeche - {"PySide6", "testumgebung"}}
    erstes = min(stellen, key=stellen.get, default=None)
    return erstes if erstes and importe.get("testumgebung", stellen[erstes]) >= stellen[erstes] else None


def _oberflaeche(importe: dict[str, dict]) -> set[str]:
    """Module, die PySide6 benutzen, selbst oder über andere."""
    gruppe = {"PySide6"}
    while neu := {m for m, i in importe.items() if i.keys() & gruppe} - gruppe:
        gruppe |= neu
    return gruppe


def ohne_umleitung(ordner: str) -> list[str]:
    """Testmodule, die mit `python -m unittest` in die echten Programmeinstellungen schreiben könnten.

    Gelesen wird nur der Quelltext der Module in `ordner`. Nicht erkannt werden deshalb: Importe über ein Unterpaket,
    `import_module` mit einer Variablen, ein Unterprozess über einen Skriptpfad oder `-m app` und ein zusammengesetzter
    Skripttext, dessen Teile keine Importzeile enthalten. Ein Skripttext, der `_haken_pfad()` aufruft, gilt als erlaubt."""
    baeume = {}
    for datei in sorted(os.listdir(ordner)):
        if datei.endswith(".py"):
            with open(os.path.join(ordner, datei), encoding="utf-8") as quelle:
                baeume[datei[:-3]] = ast.parse(quelle.read())
    importe = {name: _importe(baum) for name, baum in baeume.items()}
    oberflaeche = _oberflaeche(importe)
    testklassen = _testklassen(baeume)
    fehlt = []
    for name, baum in baeume.items():
        if not name.startswith("test_") and name != "gui_hilfen":
            continue
        # Reine pytest-Module führt unittest nicht aus, für sie sorgt conftest.py.
        mit_unittest = any(isinstance(k, ast.ClassDef) and k.name in testklassen
                           or isinstance(k, ast.FunctionDef) and k.name == "load_tests" for k in ast.walk(baum))
        zeilen = [stelle[0] for modul, stelle in importe[name].items() if modul in oberflaeche]
        umleitung = next((k.lineno for k in baum.body if isinstance(k, ast.Import) and k.names[0].name == "testumgebung"), None)
        if name.startswith("test_") and mit_unittest and zeilen and (umleitung is None or umleitung > min(zeilen)):
            fehlt.append(name)
        if name == "test_pruefkasten":  # die Texte unten sind Beispiele
            continue
        # Ein Unterprozess erbt die Umleitung nicht.
        for text in (k.value for k in ast.walk(baum) if isinstance(k, ast.Constant) and isinstance(k.value, str)):
            if "import" in text and "_haken_pfad()" not in text and (modul := _import_im_text(text, oberflaeche)):
                fehlt.append(f"{name}: Unterprozess mit „{modul}“")
    return fehlt


class TestEinstellungenUmgeleitet(unittest.TestCase):
    """Kein Test schreibt in die echten Programmeinstellungen, auch nicht mit unittest, das conftest.py nicht lädt."""

    def test_jedes_testmodul_leitet_um(self):
        self.assertEqual(ohne_umleitung(ORDNER), [], "Dort als erstes Modul des Programms `import testumgebung` ergänzen")

    def test_neues_modul_ohne_umleitung_faellt_auf(self):
        faelle = {
            "test_neu": ("import unittest\nimport desktop_x\nclass T(unittest.TestCase): pass\n", True),
            "test_spaet": ("import unittest\nimport desktop_x\nimport testumgebung\nclass T(unittest.TestCase): pass\n", True),
            "test_innen": ("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        import desktop_x\n", True),
            "test_umweg": ("import unittest\nimport umweg\nclass T(unittest.TestCase): pass\n", True),
            "test_patch": ("import unittest\nfrom unittest import mock\nclass T(unittest.TestCase):\n    p = mock.patch('desktop_x.y')\n", True),
            "test_prozess": ("SKRIPT = 'import desktop_x'\n", True),
            "test_prozess_liste": ("SKRIPT = 'import os, desktop_x'\n", True),
            "test_prozess_zeile": ("SKRIPT = 'import os; import desktop_x'\n", True),
            "test_prozess_spaet": ("SKRIPT = 'import desktop_x, testumgebung'\n", True),
            "test_prozess_teil": ("SKRIPT = f'import desktop_x\\nprint({1}'\n", True),
            "test_prozess_gut": ("SKRIPT = 'import testumgebung, desktop_x'\n", False),
            "test_geerbt": ("import desktop_x\nfrom hilfe import Basis\nclass T(Basis): pass\n", True),
            "test_umbenannt": ("import desktop_x\nfrom unittest import TestCase as Fall\nclass T(Fall): pass\n", True),
            "test_in_if": ("import unittest\nimport desktop_x\nif True:\n    class T(unittest.TestCase): pass\n", True),
            "test_laden": ("import desktop_x\ndef load_tests(*a): pass\n", True),
            "test_nur_pytest": ("import unittest.mock\nimport desktop_x\nclass Attrappe: pass\n", False),
            "test_gut": ("import unittest\nimport testumgebung\nimport desktop_x\nclass T(unittest.TestCase): pass\n", False),
            "test_db": ("import unittest\nimport sqlite3\nclass T(unittest.TestCase): pass\n", False),
        }
        with tempfile.TemporaryDirectory() as ordner:
            for name, text in {"desktop_x": "from PySide6.QtCore import QSettings\n", "umweg": "import desktop_x\n",
                               "hilfe": "import unittest\nclass Mitte(unittest.TestCase): pass\nclass Basis(Mitte): pass\n",
                               **{name: text for name, (text, _) in faelle.items()}}.items():
                with open(os.path.join(ordner, f"{name}.py"), "w", encoding="utf-8") as datei:
                    datei.write(text)
            gemeldet = {name.split(":")[0] for name in ohne_umleitung(ordner)}
        self.assertEqual(gemeldet, {name for name, (_, schlecht) in faelle.items() if schlecht})

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 fehlt")
    def test_umleitung_greift_ohne_conftest(self):
        """Wie bei `python -m unittest`: erst das Testmodul, dann die Stelle im Programm. Liest nur den Ort."""
        code = ("import sys, unittest\nunittest.defaultTestLoader.loadTestsFromName(sys.argv[1])\n"
                "import desktop_web\nassert 'conftest' not in sys.modules\ne = desktop_web._einstellungen()\n"
                "print('UMGELEITET' if 'shs_qsettings_' in e.fileName() and e.format() == e.Format.IniFormat else e.fileName())\n")
        for modul in ("test_ende_zu_ende_web", "test_lr_abrechnung", "test_theme"):
            with self.subTest(modul=modul):
                lauf = _ausfuehren("-c", code, modul, cwd=ORDNER, env={"QT_QPA_PLATFORM": "offscreen"})
                self.assertEqual(lauf.stdout.split(), ["UMGELEITET"], lauf.stderr[-2000:])

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "PySide6 fehlt")
    def test_zu_spaete_umleitung_bricht_ab(self):
        lauf = _ausfuehren("-c", "import desktop_web, testumgebung", cwd=ORDNER)
        self.assertIn("schon geladen", lauf.stderr)


class TestUhrSimulation(unittest.TestCase):
    def test_feste_uhr_nur_mit_umgebungsvariable(self):
        code = "import datetime; print(datetime.date.today(), datetime.datetime.now().isoformat())"
        mit = _ausfuehren("-c", code, env={"PYTHONPATH": KASTEN, "SHS_FAKE_HEUTE": "2020-01-02T12:00:00"})
        self.assertEqual(mit.stdout.split(), ["2020-01-02", "2020-01-02T12:00:00"], mit.stderr)
        ohne = _ausfuehren("-c", code, env={"PYTHONPATH": KASTEN, "SHS_FAKE_HEUTE": ""})
        self.assertNotEqual(ohne.stdout.split()[0], "2020-01-02")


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
    def test_link_check_meldet_fehlendes_ziel(self):
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "a.md"), "w", encoding="utf-8") as f:
                f.write("[ok](a.md) [kaputt](gibt-es-nicht.md) [extern](https://example.org)\n")
            lauf = _ausfuehren(os.path.join(KASTEN, "link_check.py"), tmp)
        self.assertIn("FEHLT: a.md -> gibt-es-nicht.md", lauf.stdout)
        self.assertIn("Fehler: 1", lauf.stdout)

    def test_projekt_ist_sauber_bei_den_billigen_pruefern(self):
        """Der Prüfkasten auf dem echten Projekt (nur lesend): OFFEN.md konsistent."""
        offen = _ausfuehren(os.path.join(KASTEN, "offen_check.py"), ORDNER)
        self.assertIn("in OFFEN verlinkt, Datei fehlt: []", offen.stdout)
        self.assertIn("nicht in OFFEN verlinkt: []", offen.stdout)


if __name__ == "__main__":
    unittest.main()
