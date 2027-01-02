"""Schreibt die Texte aus docs/HANDBUCH.md und docs/UMSTIEG.md fest in die Seiten der Website.

Vorher lud die Website sie erst per JavaScript nach; Suchmaschinen sahen zunächst eine fast leere Seite (Marco 02.01.2027).
Erzeugt wird nur der Teil zwischen den ERZEUGT-Marken in

    docs/handbuch.html                 das ganze Handbuch
    docs/umstieg.html                  UMSTIEG.md
    docs/pruefungsordnung-2027.html    das Handbuch-Kapitel „Neue Prüfungsordnung ab 01.01.2027“

Nach jeder Änderung an den beiden Markdown-Dateien ausführen (auch nach bump_version.py):

    python tools/website_seiten.py

Der Test test_website_seiten bemerkt es, wenn das vergessen wurde. Voraussetzung: ``markdown-it-py`` und Pillow (in Anaconda
enthalten). Nur ein Entwickler-Werkzeug, gehört nicht zum Programm.
"""
from __future__ import annotations

import hashlib
import html
import re
import sys
from pathlib import Path
from urllib.parse import unquote

DOCS = Path(__file__).resolve().parent.parent / "docs"
REPO_ADRESSE = "https://github.com/mbruver-source/SHS/blob/main/"
SEITEN_ZU_MD = {"HANDBUCH.md": "handbuch.html", "UMSTIEG.md": "umstieg.html"}
PO_KAPITEL = "Neue Prüfungsordnung ab 01.01.2027"

#: Seite -> (Quelle, nur dieses Kapitel oder None für alles)
SEITEN = {
    "handbuch.html": ("HANDBUCH.md", None),
    "umstieg.html": ("UMSTIEG.md", None),
    "pruefungsordnung-2027.html": ("HANDBUCH.md", PO_KAPITEL),
}


def quelltext(datei: str) -> str:
    return (DOCS / datei).read_text(encoding="utf-8")  # Zeilenenden vereinheitlicht


def kapitel(text: str, titel: str) -> str:
    """Inhalt eines Kapitels (`## titel`) ohne seine Überschrift."""
    treffer = re.search(rf"^## {re.escape(titel)}\n(.*?)(?=^## |\Z)", text, re.MULTILINE | re.DOTALL)
    if treffer is None:
        raise SystemExit(f"Kapitel „{titel}“ nicht gefunden.")
    return treffer[1]


def quelle(seite: str) -> str:
    datei, nur_kapitel = SEITEN[seite]
    text = quelltext(datei)
    return kapitel(text, nur_kapitel) if nur_kapitel else text


def kennung(seite: str) -> str:
    return hashlib.sha256(quelle(seite).encode("utf-8")).hexdigest()[:16]


def anker(text: str, vergeben: set[str]) -> str:
    """Anker wie GitHub: klein, Satzzeichen weg (Umlaute bleiben), jedes Leerzeichen wird „-“."""
    basis = re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text.strip().lower()))
    name, nummer = basis, 1
    while name in vergeben:
        name, nummer = f"{basis}-{nummer}", nummer + 1
    vergeben.add(name)
    return name


def _verweis(ziel: str, seite: str) -> str:
    if re.match(r"(https?:|mailto:)", ziel, re.IGNORECASE):
        return ziel
    pfad, _, stelle = ziel.partition("#")
    stelle = f"#{stelle}" if stelle else ""
    if not pfad:
        # Aus einem einzelnen Kapitel heraus zeigen die Verweise ins Handbuch
        return SEITEN_ZU_MD[SEITEN[seite][0]] + stelle if SEITEN[seite][1] else stelle
    if pfad in SEITEN_ZU_MD:
        return SEITEN_ZU_MD[pfad] + stelle
    return REPO_ADRESSE + pfad[3:] + stelle if pfad.startswith("../") else ziel


def _bildgroesse(pfad: str) -> str:
    """Maße mitgeben, damit ein Sprung zum Anker nicht verrutscht, während die Bilder laden."""
    from PIL import Image
    with Image.open(DOCS / pfad) as bild:
        return f' width="{bild.width}" height="{bild.height}"'


def inhalt(seite: str) -> tuple[str, list[tuple[str, str]]]:
    """(HTML des Artikels, [(Anker, Titel)] für das Kapitelverzeichnis)."""
    from markdown_it import MarkdownIt
    text = quelle(seite)
    if SEITEN[seite][1]:
        text = re.sub(r"^#(#+ )", r"\1", text, flags=re.MULTILINE)  # aus ### wird ##
    else:
        # Das eigene „Inhalt“-Kapitel ersetzt die Seitenleiste
        text = re.sub(r"^## Inhalt\n.*?(?=^## )", "", text, flags=re.MULTILINE | re.DOTALL)
    ausgabe = MarkdownIt("commonmark").enable("table").render(text)

    vergeben: set[str] = set()
    verzeichnis: list[tuple[str, str]] = []

    def ueberschrift(treffer: re.Match) -> str:
        titel = html.unescape(re.sub(r"<[^>]+>", "", treffer[2]))
        name = anker(titel, vergeben)
        if treffer[1] == "2":
            verzeichnis.append((name, titel))
        return f'<h{treffer[1]} id="{html.escape(name)}">{treffer[2]}</h{treffer[1]}>'

    ausgabe = re.sub(r"<h([1-4])>(.*?)</h\1>", ueberschrift, ausgabe, flags=re.DOTALL)
    ausgabe = re.sub(r'<a href="([^"]*)"',
                     lambda t: f'<a href="{html.escape(_verweis(unquote(html.unescape(t[1])), seite))}"', ausgabe)
    ausgabe = re.sub(r'<img src="([^"]+)"', lambda t: f'<img loading="lazy"{_bildgroesse(unquote(t[1]))} src="{t[1]}"', ausgabe)
    ausgabe = ausgabe.replace("<table>", '<div class="tabelle-huelle"><table>').replace("</table>", "</table></div>")
    return ausgabe.strip(), verzeichnis


def _einsetzen(seite_text: str, name: str, neu: str) -> str:
    muster = re.compile(rf"(<!-- ERZEUGT {name}[^>]*-->).*?(<!-- /ERZEUGT {name} -->)", re.DOTALL)
    if not muster.search(seite_text):
        raise SystemExit(f"Marke „ERZEUGT {name}“ fehlt.")
    return muster.sub(lambda t: f"{t[1]}\n{neu}\n{t[2]}", seite_text)


def seite_erzeugen(seite: str) -> str:
    artikel, verzeichnis = inhalt(seite)
    liste = "\n".join(f'<li><a href="#{html.escape(a)}">{html.escape(t, quote=False)}</a></li>' for a, t in verzeichnis)
    text = (DOCS / seite).read_text(encoding="utf-8")
    for name, neu in (("navi", liste), ("navi-mobil", liste), ("text", artikel)):
        text = _einsetzen(text, name, neu)
    return re.sub(r'data-kennung="[^"]*"', f'data-kennung="{kennung(seite)}"', text, count=1)


def main() -> int:
    for seite in SEITEN:
        neu = seite_erzeugen(seite)  # vor dem Öffnen: „w“ leert die Datei
        with (DOCS / seite).open("w", encoding="utf-8", newline="\n") as f:
            f.write(neu)
        print(f"docs/{seite} erzeugt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
