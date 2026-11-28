"""Tests für tools/monat_verschieben.py: der laufende Monat wandert unverändert nach historie/,
Verweise auf seine Abschnitte zeigen danach dorthin (Regel aus CLAUDE.md, Aufgabe A2 vom 28.11.2026).
Nur erfundene Mini-Projekte in einem temporären Ordner."""

import os
import subprocess
import sys
import tempfile
import unittest

SKRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "monat_verschieben.py")

FORTSCHRITT = """# Fortschritt: Beispiel

**Laufende Historie (ab 11.2026).** Ältere Monate stehen in `historie/`.

## 05.11.2026: Erster Abschnitt (Marco)

Text eins.

## 20.11.2026: Rückfragen aus dem UX-Test geklärt

Text zwei.

## Version 1.0.63

Text drei.
"""

OFFEN = """| A1 | Punkt | Fortschritt.md „05.11.2026: Erster Abschnitt …“; historie/2026-10.md „Alt“ |
| A2 | Punkt | Fortschritt.md (20.11.2026, Rückfragen) |
| A3 | Punkt | Fortschritt.md „Gibt es nicht“ |
Allgemein: `Fortschritt.md` ist die laufende Historie.
"""

ENTSCHEIDUNG = """- `Fortschritt.md`, Abschnitt „20.11.2026: Rückfragen aus dem UX-Test geklärt“
- `Fortschritt.md` „Version 1.0.63“
"""

README = """| Datei | Inhalt |
|---|---|
| `2026-10.md` | Oktober |
| `Fortschritt.md` (Wurzel) | laufender Monat (ab November 2026) |
"""


class TestMonatVerschieben(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wurzel = self.tmp.name
        os.makedirs(os.path.join(self.wurzel, "historie"))
        os.makedirs(os.path.join(self.wurzel, "entscheidungen"))
        self._schreiben("Fortschritt.md", FORTSCHRITT)
        self._schreiben("OFFEN.md", OFFEN)
        self._schreiben("entscheidungen/B99-beispiel.md", ENTSCHEIDUNG)
        self._schreiben("historie/README.md", README)

    def _schreiben(self, name, text):
        with open(os.path.join(self.wurzel, name), "w", encoding="utf-8", newline="") as f:
            f.write(text)

    def _lesen(self, name):
        with open(os.path.join(self.wurzel, name), encoding="utf-8", newline="") as f:
            return f.read()

    def _ausfuehren(self):
        return subprocess.run(
            [sys.executable, "-I", SKRIPT, self.wurzel, "2026-11", "November 2026", "01.12.2026"],
            capture_output=True, text=True, encoding="utf-8", check=True,
        ).stdout

    def test_monat_wird_unveraendert_verschoben(self):
        self._ausfuehren()
        archiv = self._lesen("historie/2026-11.md")
        self.assertTrue(archiv.startswith("# Fortschritt-Archiv 2026-11"))
        self.assertTrue(archiv.endswith("Text drei.\n"))
        for abschnitt in FORTSCHRITT.split("\n## ")[1:]:
            self.assertIn("## " + abschnitt.rstrip("\n"), archiv)
        neu = self._lesen("Fortschritt.md")
        self.assertIn("**Laufende Historie (ab 12.2026).**", neu)
        self.assertIn("## 01.12.2026: November 2026 nach `historie/2026-11.md` verschoben", neu)
        self.assertNotIn("Text eins", neu)
        readme = self._lesen("historie/README.md")
        self.assertIn("| `2026-11.md` | November 2026", readme)
        self.assertIn("| `Fortschritt.md` (Wurzel) | laufender Monat (ab 12.2026) |", readme)
        self.assertEqual(readme.count("Fortschritt.md"), 1)

    def test_verweise_zeigen_danach_ins_archiv(self):
        ausgabe = self._ausfuehren()
        offen = self._lesen("OFFEN.md")
        self.assertIn("historie/2026-11.md „05.11.2026: Erster Abschnitt …“", offen)
        self.assertIn("historie/2026-10.md „Alt“", offen)  # ältere Monate bleiben
        self.assertIn("historie/2026-11.md (20.11.2026, Rückfragen)", offen)
        self.assertIn("Fortschritt.md „Gibt es nicht“", offen)  # kein Treffer im Monat: unverändert
        self.assertIn("`Fortschritt.md` ist die laufende Historie", offen)  # allgemeine Erwähnung bleibt
        entscheidung = self._lesen("entscheidungen/B99-beispiel.md")
        self.assertIn("`historie/2026-11.md`, Abschnitt „20.11.2026: Rückfragen aus dem UX-Test geklärt“", entscheidung)
        self.assertIn("`historie/2026-11.md` „Version 1.0.63“", entscheidung)
        self.assertIn("Verweise umgestellt in 2 Dateien, zusammen 4", ausgabe)
        self.assertIn("Gibt es nicht", ausgabe)  # wird als ungelöst gemeldet

    def test_zweiter_lauf_ueberschreibt_das_archiv_nicht(self):
        """QS Sicherheit 28.11.2026: Ein zweiter Aufruf mit demselben Monat bricht ab, das Archiv bleibt."""
        self._ausfuehren()
        archiv = self._lesen("historie/2026-11.md")
        zweiter = subprocess.run([sys.executable, "-I", SKRIPT, self.wurzel, "2026-11", "November 2026", "01.12.2026"],
                                 capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(zweiter.returncode, 0)
        self.assertEqual(self._lesen("historie/2026-11.md"), archiv)

    def test_readme_text_als_argument_und_nichts_geschrieben_ohne_readme_zeile(self):
        """QS Korrektheit 28.11.2026: Der Text der README-Zeile kommt vom Aufrufer; fehlt die Zeile, bleibt alles unverändert."""
        subprocess.run([sys.executable, "-I", SKRIPT, self.wurzel, "2026-11", "November 2026", "01.12.2026", "Beispielinhalt"],
                       capture_output=True, check=True)
        self.assertIn("| `2026-11.md` | Beispielinhalt |", self._lesen("historie/README.md"))
        self.setUp()  # frischer Zustand ohne die Zeile in der README
        self._schreiben("historie/README.md", "| Datei | Inhalt |\n|---|---|\n")
        lauf = subprocess.run([sys.executable, "-I", SKRIPT, self.wurzel, "2026-11", "November 2026", "01.12.2026"],
                              capture_output=True, text=True, encoding="utf-8")
        self.assertNotEqual(lauf.returncode, 0)
        self.assertIn("Text eins", self._lesen("Fortschritt.md"))
        self.assertFalse(os.path.exists(os.path.join(self.wurzel, "historie", "2026-11.md")))

    def test_ungueltige_angaben_werden_abgelehnt(self):
        for monat, datum in (("2026-11/../x", "01.12.2026"), ("November", "01.12.2026"), ("2026-11", "2026-12-01")):
            with self.subTest(monat=monat, datum=datum):
                lauf = subprocess.run([sys.executable, "-I", SKRIPT, self.wurzel, monat, "November 2026", datum],
                                      capture_output=True, text=True, encoding="utf-8")
                self.assertNotEqual(lauf.returncode, 0)
        self.assertIn("Text eins", self._lesen("Fortschritt.md"))  # nichts verändert

    def test_crlf_bleibt_erhalten(self):
        self._schreiben("Fortschritt.md", FORTSCHRITT.replace("\n", "\r\n"))
        self._ausfuehren()
        self.assertIn("\r\n", self._lesen("historie/2026-11.md"))
        self.assertNotIn("\n", self._lesen("Fortschritt.md").replace("\r\n", ""))


if __name__ == "__main__":
    unittest.main()
