"""Die Website-Seiten mit festem Handbuchtext passen zum Stand der Markdown-Dateien (tools/website_seiten.py)."""
import html
import importlib.util
import re
import unittest
from pathlib import Path

HIER = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("website_seiten", HIER / "tools" / "website_seiten.py")
website_seiten = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(website_seiten)


class TestWebsiteSeiten(unittest.TestCase):
    def test_seiten_passen_zur_quelle(self):
        for seite in website_seiten.SEITEN:
            with self.subTest(seite=seite):
                text = (website_seiten.DOCS / seite).read_text(encoding="utf-8")
                self.assertIn(f'data-kennung="{website_seiten.kennung(seite)}"', text,
                              "Text geändert: python tools/website_seiten.py ausführen")
                self.assertGreater(text.count("<h2 id="), 3)  # der Text steht wirklich in der Seite

    @unittest.skipUnless(importlib.util.find_spec("markdown_it") and importlib.util.find_spec("PIL"), "markdown-it-py oder Pillow fehlt")
    def test_seiten_sind_unveraendert_erzeugt(self):
        for seite in website_seiten.SEITEN:
            with self.subTest(seite=seite):
                self.assertEqual((website_seiten.DOCS / seite).read_text(encoding="utf-8"), website_seiten.seite_erzeugen(seite))

    def test_verweise_der_website_haben_ein_ziel(self):
        seiten = {p.name: p.read_text(encoding="utf-8") for p in website_seiten.DOCS.glob("*.html")}
        anker = {name: {html.unescape(i) for i in re.findall(r'id="([^"]+)"', t)} for name, t in seiten.items()}
        for name, text in seiten.items():
            for ziel in map(html.unescape, re.findall(r'(?:href|src)="([^"]+)"', text)):
                if re.match(r"[a-z]+:", ziel):
                    continue
                datei, _, stelle = ziel.partition("#")
                datei = datei or name
                with self.subTest(seite=name, ziel=ziel):
                    self.assertTrue((website_seiten.DOCS / datei).exists())
                    if stelle and datei in anker:
                        self.assertIn(stelle, anker[datei])


if __name__ == "__main__":
    unittest.main()
