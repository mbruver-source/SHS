"""Sucht Konstrukte, die erst ab Python 3.12 laufen (die CI nutzt 3.11, lokal läuft 3.14): type-Anweisung,
Typparameter, gleiche Anführungszeichen/Backslash im f-String-Ausdruck, einige neuere Standardbibliothek-Aufrufe.
Aufruf: python tools/pruefung/py311_check.py [Projektordner]   (nur lesend)
"""
import ast
import os
import re
import sys

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
befunde = []

API_VERDACHT = [
    r"\bitertools\.batched\b", r"\bfrom typing import[^\n]*\boverride\b", r"\btyping\.override\b",
    r"\.walk\(\)\s*$", r"\bPath\([^)]*\)\.walk\(", r"\bfull_match\(", r"warnings\.deprecated",
    r"\bsys\.monitoring\b", r"\bos\.process_cpu_count\b",
    r"\bcalendar\.Month\b", r"\bsqlite3\.autocommit\b", r"\bautocommit\s*=\s*(True|False)\b",
    r"\bshutil\.rmtree\([^)]*onexc\b", r"\bPath\.is_junction\b", r"\bos\.path\.isjunction\b",
    r"\bzipfile\.Path\b.*\bmkdir\b", r"\bTemporaryDirectory\([^)]*delete\s*=",
    r"\bNamedTemporaryFile\([^)]*delete_on_close\b", r"\btarfile\.[^\n]*filter=",
]

for ordner, dirs, dateien in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "_unveroeffentlicht", ".hypothesis", ".pytest_cache", ".ruff_cache", "historie", "berichte", "docs")]
    for name in dateien:
        if not name.endswith(".py"):
            continue
        pfad = os.path.join(ordner, name)
        quelle = open(pfad, encoding="utf-8").read()
        rel = os.path.relpath(pfad, ROOT)
        try:
            baum = ast.parse(quelle)
        except SyntaxError as e:
            befunde.append((rel, e.lineno, "SyntaxError " + str(e)))
            continue
        for knoten in ast.walk(baum):
            if "TypeAlias" in dir(ast) and isinstance(knoten, ast.TypeAlias):  # ast.TypeAlias gibt es erst ab 3.12
                befunde.append((rel, knoten.lineno, "type-Anweisung (3.12)"))
            if isinstance(knoten, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and getattr(knoten, "type_params", None):
                befunde.append((rel, knoten.lineno, "Typparameter [T] (3.12)"))
            if isinstance(knoten, ast.JoinedStr):
                seg = ast.get_source_segment(quelle, knoten)
                if not seg:
                    continue
                m = re.match(r'^[rRbBuUfF]*("""|\'\'\'|"|\')', seg)
                if not m:
                    continue
                q = m.group(1)
                for wert in knoten.values:
                    if isinstance(wert, ast.FormattedValue):
                        ausdruck = ast.get_source_segment(quelle, wert.value) or ""
                        if len(q) == 1 and q in ausdruck:
                            befunde.append((rel, wert.lineno, f"gleiches Anführungszeichen {q} im f-String-Ausdruck (3.12)"))
                        if "\\" in ausdruck:
                            befunde.append((rel, wert.lineno, "Backslash im f-String-Ausdruck (3.12)"))
                        if len(q) == 1 and "\n" in ausdruck:
                            befunde.append((rel, wert.lineno, "Zeilenumbruch im f-String-Ausdruck einfacher Anführungszeichen (3.12)"))
        zeilen = quelle.splitlines()
        for nr, zeile in enumerate(zeilen, 1):
            for muster in API_VERDACHT:
                if re.search(muster, zeile) and not zeile.lstrip().startswith("#"):
                    befunde.append((rel, nr, "API-Verdacht: " + zeile.strip()[:100]))

for rel, nr, text in befunde:
    print(f"{rel}:{nr}: {text}")
print("Befunde:", len(befunde))
