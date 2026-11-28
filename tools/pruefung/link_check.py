"""Prüft relative Links und Bilder in .md- und .html-Dateien (ohne historie/ und berichte/); Jinja-Platzhalter der
Templates sind Scheintreffer.
Aufruf: python tools/pruefung/link_check.py [Projektordner]   (nur lesend)
"""
import os
import re
import sys
from urllib.parse import unquote

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".")
fehler = []
anzahl = 0

md_link = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
html_link = re.compile(r"""(?:href|src)\s*=\s*["']([^"']+)["']""", re.I)


def pruefe(datei, ziel):
    global anzahl
    if re.match(r"^(https?:|mailto:|tel:|#|data:|javascript:)", ziel):
        return
    ziel = ziel.split("#")[0].split("?")[0]
    if not ziel:
        return
    anzahl += 1
    basis = os.path.dirname(datei)
    pfad = os.path.normpath(os.path.join(basis, unquote(ziel)))
    if not os.path.exists(pfad):
        fehler.append((os.path.relpath(datei, ROOT), ziel))


for ordner, dirs, dateien in os.walk(ROOT):
    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "_unveroeffentlicht", ".hypothesis", ".pytest_cache", ".ruff_cache", "historie", "berichte")]
    for name in dateien:
        pfad = os.path.join(ordner, name)
        if name.endswith(".md"):
            text = open(pfad, encoding="utf-8", errors="replace").read()
            for m in md_link.finditer(text):
                pruefe(pfad, m.group(1))
        elif name.endswith(".html"):
            text = open(pfad, encoding="utf-8", errors="replace").read()
            for m in html_link.finditer(text):
                pruefe(pfad, m.group(1))

print("geprüft:", anzahl, "relative Ziele")
for d, z in fehler:
    print("FEHLT:", d, "->", z)
print("Fehler:", len(fehler))
