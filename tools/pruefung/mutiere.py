"""Mutationstest für eine reine Logik-Datei - arbeitet NUR auf einer Kopie des Projekts.

Je Mutante wird genau eine Stelle verändert (Vergleich, Rechenzeichen, und/oder, not, Zahl, bool, return);
danach laufen die angegebenen Tests (pytest, bei der ersten Abweichung Abbruch). Überlebt eine Mutante, prüft
kein Test diese Stelle - oder die Mutante ist gleichwertig (ergibt dasselbe Verhalten).

    python tools/pruefung/mutiere.py db_zeitplan.py test_db.py::TestZeitplan --zeilen 150-440
    python tools/pruefung/mutiere.py lr_abrechnung.py test_lr_abrechnung.py --nur ueberlebt.txt

Regeln (Durchsicht 28.11.2026):
- Nur Module ohne Datei- oder Löschzugriffe mutieren; die Sperrliste unten wird verweigert.
- Wenige Tests liefern viele Scheinüberlebende: Überlebende immer mit breiten Tests nachprüfen
  (`--nur <Datei mit den Zeilen "Zeile N: Art">` und breitere Testauswahl) und erst dann melden.
- Der Arbeitsordner liegt außerhalb des Projekts (Standard: Temp-Ordner) und wird beim Start neu angelegt.
"""
from __future__ import annotations

import argparse
import ast
import copy
import os
import shutil
import subprocess
import sys
import tempfile
import time

MARKE = ".shs_mutation"  # Kennzeichen eines Arbeitsordners, den dieses Skript selbst angelegt hat
SPERRLISTE = {"db_termine.py", "db_verbindung.py", "db_import.py", "db_sicherung.py", "desktop_gemeinsam.py"}
VERGLEICH = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
RECHNEN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Add, ast.FloorDiv: ast.Mult}


class Mutierer(ast.NodeTransformer):
    """Zählt Mutationsstellen (ziel_nr None) oder wendet genau die Stelle `ziel_nr` an."""

    def __init__(self, bereich: tuple[int, int], ziel_nr: int | None = None):
        self.bereich, self.ziel_nr, self.n, self.beschreibung = bereich, ziel_nr, 0, None

    def _treffer(self, knoten, text) -> bool:
        if not self.bereich[0] <= knoten.lineno <= self.bereich[1]:
            return False
        nr, self.n = self.n, self.n + 1
        if nr == self.ziel_nr:
            self.beschreibung = f"Zeile {knoten.lineno}: {text}"
            return True
        return False

    def visit_Compare(self, k):
        self.generic_visit(k)
        for i, op in enumerate(k.ops):
            if type(op) in VERGLEICH and self._treffer(k, f"{type(op).__name__} -> {VERGLEICH[type(op)].__name__}"):
                k.ops[i] = VERGLEICH[type(op)]()
        return k

    def visit_BinOp(self, k):
        self.generic_visit(k)
        if type(k.op) in RECHNEN and self._treffer(k, f"{type(k.op).__name__} -> {RECHNEN[type(k.op)].__name__}"):
            k.op = RECHNEN[type(k.op)]()
        return k

    def visit_BoolOp(self, k):
        self.generic_visit(k)
        if self._treffer(k, f"{type(k.op).__name__} getauscht"):
            k.op = ast.Or() if isinstance(k.op, ast.And) else ast.And()
        return k

    def visit_UnaryOp(self, k):
        self.generic_visit(k)
        if isinstance(k.op, ast.Not) and self._treffer(k, "not entfernt"):
            return k.operand
        return k

    def visit_Constant(self, k):
        if isinstance(k.value, bool):
            if self._treffer(k, f"{k.value} -> {not k.value}"):
                return ast.copy_location(ast.Constant(value=not k.value), k)
        elif isinstance(k.value, int) and abs(k.value) < 100000:
            if self._treffer(k, f"{k.value} -> {k.value + 1}"):
                return ast.copy_location(ast.Constant(value=k.value + 1), k)
        return k

    def visit_Return(self, k):
        self.generic_visit(k)
        if k.value is not None and not (isinstance(k.value, ast.Constant) and k.value.value is None):
            if self._treffer(k, "return -> return None"):
                return ast.copy_location(ast.Return(value=ast.Constant(value=None)), k)
        return k


def projekt_kopieren(projekt: str, arbeit: str) -> None:
    """Kopiert die von git verfolgten Dateien des Arbeitsstands (also mit nicht committierten Änderungen)."""
    dateien = subprocess.run(["git", "ls-files", "-z"], cwd=projekt, capture_output=True, check=True).stdout.split(b"\0")
    for roh in filter(None, dateien):
        rel = roh.decode("utf-8")
        if rel.startswith(("historie/", "berichte/")):
            continue
        quelle = os.path.join(projekt, rel)
        if os.path.isfile(quelle):
            ziel = os.path.join(arbeit, rel)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            shutil.copy2(quelle, ziel)


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # Umlaute auch bei Umleitung unter Windows
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("modul", help="Datei im Projektordner, z. B. lr_abrechnung.py")
    ap.add_argument("tests", nargs="+", help="pytest-Ziele, z. B. test_lr_abrechnung.py test_db.py::TestZeitplan")
    ap.add_argument("--projekt", default=".", help="Projektordner (Standard: aktueller Ordner)")
    ap.add_argument("--arbeit", help="Arbeitsordner für die Kopie (Standard: neuer Temp-Ordner)")
    ap.add_argument("--zeilen", default="1-999999", help="nur Mutationsstellen in diesem Zeilenbereich, z. B. 150-440")
    ap.add_argument("--nur", help="Datei mit Zeilen 'Zeile N: Art' (Überlebende eines früheren Laufs nachprüfen)")
    ap.add_argument("--zeitgrenze", type=int, default=300, help="Sekunden je Mutante (Standard 300)")
    a = ap.parse_args()

    projekt = os.path.abspath(a.projekt)
    if os.path.basename(a.modul) in SPERRLISTE:
        print("Verweigert: dieses Modul greift auf Dateien zu, siehe SPERRLISTE.")
        return 2
    if os.path.isabs(a.modul) or ".." in a.modul.replace("\\", "/").split("/"):
        print("Verweigert: das Modul muss ein relativer Pfad im Projekt sein (kein absoluter Pfad, kein „..“).")
        return 2
    arbeit = os.path.abspath(a.arbeit or tempfile.mkdtemp(prefix="shs_mutation_"))
    if arbeit == projekt or arbeit.startswith(projekt + os.sep) or projekt.startswith(arbeit + os.sep):
        print("Verweigert: Projekt- und Arbeitsordner dürfen nicht ineinander liegen.")
        return 2
    if os.path.exists(arbeit) and os.listdir(arbeit):
        if not os.path.exists(os.path.join(arbeit, MARKE)):
            print(f"Verweigert: {arbeit} ist nicht leer und stammt nicht von diesem Skript (es fehlt {MARKE}).")
            return 2
        shutil.rmtree(arbeit)
    os.makedirs(arbeit, exist_ok=True)
    with open(os.path.join(arbeit, MARKE), "w", encoding="utf-8") as f:
        f.write("Arbeitskopie von tools/pruefung/mutiere.py; darf überschrieben werden.\n")
    projekt_kopieren(projekt, arbeit)

    ziel = os.path.join(arbeit, a.modul)
    if os.path.commonpath([os.path.abspath(ziel), arbeit]) != arbeit:
        print("Verweigert: das Modul liegt nicht in der Kopie.")
        return 2
    original = open(ziel, encoding="utf-8", newline="").read()
    baum = ast.parse(original)
    try:
        lo, hi = (int(x) for x in a.zeilen.split("-"))
    except ValueError:
        print("Verweigert: --zeilen muss die Form VON-BIS haben, z. B. 150-440.")
        return 2
    nur = None
    if a.nur:
        nur = {z.strip() for z in open(a.nur, encoding="utf-8") if z.strip()}

    zaehler = Mutierer((lo, hi))
    zaehler.visit(copy.deepcopy(baum))
    print(f"{a.modul}: {zaehler.n} Mutationsstellen im Bereich {lo}-{hi}; Kopie in {arbeit}", flush=True)

    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", QT_QPA_PLATFORM="offscreen")
    befehl = [sys.executable, "-B", "-m", "pytest", "-p", "no:cacheprovider", "-q", "-x", *a.tests]
    basis = subprocess.run(befehl, cwd=arbeit, capture_output=True, text=True, env=env, timeout=1800)
    if basis.returncode != 0:
        print("Der Lauf ohne Mutation ist nicht grün, Abbruch:\n" + (basis.stdout + basis.stderr)[-1500:])
        return 2

    ueberlebt, getoetet, start = [], 0, time.time()
    try:
        for nr in range(zaehler.n):
            m = Mutierer((lo, hi), nr)
            neu = m.visit(copy.deepcopy(baum))
            ast.fix_missing_locations(neu)
            if nur is not None and m.beschreibung not in nur:
                continue
            try:
                code = ast.unparse(neu)
                compile(code, a.modul, "exec")
            except Exception:  # noqa: BLE001 - nicht übersetzbare Mutante überspringen
                continue
            with open(ziel, "w", encoding="utf-8", newline="") as f:
                f.write(code)
            try:
                lauf = subprocess.run(befehl, cwd=arbeit, capture_output=True, text=True, env=env, timeout=a.zeitgrenze)
                if lauf.returncode == 0:
                    ueberlebt.append(m.beschreibung)
                else:
                    getoetet += 1
            except subprocess.TimeoutExpired:
                getoetet += 1  # hängende Mutante gilt als entdeckt
    finally:
        with open(ziel, "w", encoding="utf-8", newline="") as f:
            f.write(original)
    print(f"getötet {getoetet}, überlebt {len(ueberlebt)}, Dauer {time.time() - start:.0f}s "
          f"(von {zaehler.n} Stellen; nicht übersetzbare Mutanten und mit --nur ausgelassene zählen nicht mit)")
    for beschreibung in ueberlebt:
        print("ÜBERLEBT:", beschreibung)
    return 0


if __name__ == "__main__":
    sys.exit(main())
