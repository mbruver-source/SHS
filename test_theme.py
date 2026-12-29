"""Reine String-Logik-Tests fuer die Design-Erzeugung in desktop_darstellung.py - kein
Qt-Import noetig ausser dem, den desktop_darstellung.py selbst am Kopf schon mitbringt
(PySide6). Laeuft daher nur lokal, wenn PySide6 installiert ist - genau wie
die test_gui_*.py.

Erscheinungsbild „Schiefer und Signal“ (Marco 21.11.2026, berichte/Design-Richtung-2026-11.md):
drei Designs (Schiefer als Standard, Dunkel, Hoher Kontrast), der Akzent gehört zum Design;
die frühere Akzentfarb-Wahl und das Design „Hell“ sind entfallen.

Das Referenz-Stylesheet steht in testdaten/schiefer.qss. Nach einer gewollten Änderung neu schreiben mit
`python test_theme.py --referenz-schreiben` und den Unterschied im Diff durchsehen."""

import sys
import unittest
from pathlib import Path
from unittest import mock

import testumgebung  # noqa: F401 - vor allen Programm-Modulen: nie in die echten Einstellungen schreiben

import desktop_darstellung

# Referenz-Stylesheet des Standards (ohne den Kopfkommentar), Bildpfade auf /SHS/.
_REFERENZ_DATEI = Path(__file__).resolve().parent / "testdaten" / "schiefer.qss"


def _relative_leuchtdichte(hexfarbe: str) -> float:
    kanaele = []
    for i in (1, 3, 5):
        c = int(hexfarbe[i:i + 2], 16) / 255
        kanaele.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = kanaele
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _kontrast(farbe1: str, farbe2: str) -> float:
    hell, dunkel = sorted((_relative_leuchtdichte(farbe1), _relative_leuchtdichte(farbe2)), reverse=True)
    return (hell + 0.05) / (dunkel + 0.05)


def _schiefer_ohne_kopfkommentar() -> str:
    # Die Bildpfade (Häkchen, Pfeile) zeigen hier auf einen festen Ordner, die Schriftstufe ist „Normal“.
    with mock.patch.object(desktop_darstellung, "_haken_pfad", lambda: "/SHS/haken.png"), \
            mock.patch.object(desktop_darstellung, "_schrift_faktor", 1.0):
        qss = desktop_darstellung._erzeuge_qss()
    return qss[qss.index("*/") + len("*/"):].lstrip("\n")


class _Einstellungen:
    """QSettings-Ersatz: liefert einen festen gespeicherten Wert (None = nichts gespeichert)."""
    wert = None

    def __init__(self, *_args):
        pass

    def value(self, _schluessel, vorgabe=None):
        return vorgabe if _Einstellungen.wert is None else _Einstellungen.wert


class TestDesigns(unittest.TestCase):
    maxDiff = None

    def test_standard_schiefer_referenz(self):
        self.assertEqual(_schiefer_ohne_kopfkommentar(), _REFERENZ_DATEI.read_text(encoding="utf-8"))

    def test_drei_designs_schiefer_ist_standard(self):
        self.assertEqual(set(desktop_darstellung._DESIGNS.keys()), {"schiefer", "dunkel", "kontrast"})
        self.assertEqual(desktop_darstellung._DESIGN_DEFAULT, "schiefer")
        self.assertEqual(desktop_darstellung._DESIGNS["schiefer"]["anzeigename"], "Schiefer (Standard)")
        self.assertEqual(desktop_darstellung._erzeuge_qss("schiefer"), desktop_darstellung._erzeuge_qss())
        # Die Akzentfarb-Wahl gibt es nicht mehr.
        self.assertFalse(hasattr(desktop_darstellung, "_THEMES"))
        self.assertFalse(hasattr(desktop_darstellung, "_gespeichertes_theme_lesen"))

    def test_kernfarben_der_richtung(self):
        d = desktop_darstellung._DESIGNS["schiefer"]
        self.assertEqual((d["HINTERGRUND"], d["TEXT"], d["KOPF"], d["AKZENT"], d["ungespeichert_bg"]),
                         ("#EEF0EC", "#1B2220", "#2A3035", "#2A3035", "#FFD43B"))

    def test_fruehere_designs_werden_schiefer(self):
        with mock.patch.object(desktop_darstellung, "QSettings", _Einstellungen):
            for gespeichert, erwartet in (("sand", "schiefer"), ("beagle", "schiefer"), ("hell", "schiefer"),
                                          ("dunkel", "dunkel"), ("kontrast", "kontrast"), (None, "schiefer"),
                                          ("gibt-es-nicht", "schiefer"), (["x"], "schiefer")):
                with self.subTest(gespeichert=gespeichert):
                    _Einstellungen.wert = gespeichert
                    self.assertEqual(desktop_darstellung._gespeichertes_design_lesen(), erwartet)

    def test_keine_marker_uebrig(self):
        for design in desktop_darstellung._DESIGNS:
            with self.subTest(design=design):
                self.assertNotIn("@@", desktop_darstellung._erzeuge_qss(design))

    def test_unbekanntes_design_faellt_auf_standard_zurueck(self):
        self.assertEqual(desktop_darstellung._erzeuge_qss("gibt-es-nicht"), desktop_darstellung._erzeuge_qss("schiefer"))

    def test_alle_designs_haben_dieselben_schluessel(self):
        erwartet = set(desktop_darstellung._DESIGNS["schiefer"].keys())
        for name, design in desktop_darstellung._DESIGNS.items():
            with self.subTest(design=name):
                self.assertEqual(set(design.keys()), erwartet)

    def test_haken_url_in_anfuehrungszeichen_und_listen_kaestchen(self):
        # Desktop-Prüfung 14.10.2026, Teil 9 Nr. 2 und 9.
        with mock.patch.object(desktop_darstellung, "_haken_pfad", lambda: "/SHS/haken.png"):
            for design, bild in (("schiefer", "/SHS/haken.png"), ("kontrast", "/SHS/haken.png"),
                                 ("dunkel", "/SHS/haken_1A1F22.png")):
                with self.subTest(design=design):
                    self.assertTrue(desktop_darstellung._DESIGNS[design]["eigene_haken"])
                    qss = desktop_darstellung._erzeuge_qss(design)
                    # Häkchen in der Schriftfarbe auf dem Akzent (im dunklen Design dunkel).
                    self.assertIn(f'image: url("{bild}")', qss)
                    self.assertIn("QAbstractItemView::indicator", qss)
        self.assertEqual(desktop_darstellung._qss_url('a\\b"c'), 'a\\\\b\\"c')

    def test_pfeile_der_zahlenfelder_je_design(self):
        with mock.patch.object(desktop_darstellung, "_haken_pfad", lambda: "/SHS/haken.png"):
            for name, d in desktop_darstellung._DESIGNS.items():
                with self.subTest(design=name):
                    qss = desktop_darstellung._erzeuge_qss(name)
                    self.assertIn(f'url("/SHS/pfeil_hoch_{d["TEXT_BUTTON"][1:]}.png")', qss)
                    self.assertIn(f'url("/SHS/pfeil_runter_{d["TEXT_DISABLED"][1:]}.png")', qss)
                    self.assertIn("QAbstractSpinBox::up-arrow", qss)
                    # Auswahlfelder brauchen einen eigenen Pfeil, sonst sieht man nicht, dass sie aufklappen.
                    self.assertIn("QComboBox::down-arrow {\n    image: url(", qss)

    def test_designs_unterscheiden_sich_im_hintergrund(self):
        self.assertIn("#1A1F22", desktop_darstellung._erzeuge_qss("dunkel"))
        self.assertIn("#EEF0EC", desktop_darstellung._erzeuge_qss("schiefer"))
        self.assertIn("background: #FFFFFF;", desktop_darstellung._erzeuge_qss("kontrast"))

    def test_nebentexte_und_spaltenkoepfe_gut_lesbar(self):
        # UX-Test 02.10.2026, U14: Laien fanden (damals) Reiternamen und Spaltenköpfe zu blass.
        for name, d in desktop_darstellung._DESIGNS.items():
            with self.subTest(design=name):
                self.assertGreaterEqual(_kontrast(d["TEXT_GEDAEMPFT"], d["HINTERGRUND"]), 5.5)
                self.assertGreaterEqual(_kontrast(d["TEXT_HEADER"], d["TABELLE_ALT"]), 4.5)

    def test_textkontrast_nach_wcag(self):
        for name, d in desktop_darstellung._DESIGNS.items():
            mindestens = 7.0 if name == "kontrast" else 4.5
            with self.subTest(design=name):
                self.assertGreaterEqual(_kontrast(d["TEXT"], d["HINTERGRUND"]), mindestens)
                self.assertGreaterEqual(_kontrast(d["TEXT"], d["KARTE"]), mindestens)
                self.assertGreaterEqual(_kontrast(d["TEXT_BUTTON"], d["FLAECHE"]), 4.5)
                self.assertGreaterEqual(_kontrast(d["TEXT"], d["ungespeichert_bg"]), 4.5)

    def test_raender_der_bedienelemente_sichtbar(self):
        # Richtung „Schiefer und Signal“: Felder und Knöpfe müssen sich auch draußen bzw. bei
        # hellem Licht abheben - mindestens 3:1 (WCAG 1.4.11) zu Fläche, Grund und Karte.
        for name, d in desktop_darstellung._DESIGNS.items():
            for flaeche in ("FLAECHE", "HINTERGRUND", "KARTE", "FLAECHE_HOVER"):
                with self.subTest(design=name, flaeche=flaeche):
                    self.assertGreaterEqual(_kontrast(d["RAND"], d[flaeche]), 3.0)

    def test_akzent_fuellung_und_schrift_darauf(self):
        for name, d in desktop_darstellung._DESIGNS.items():
            for fuellung in ("AKZENT", "AKZENT_HOVER", "AKZENT_PRESSED"):
                with self.subTest(design=name, fuellung=fuellung):
                    self.assertGreaterEqual(_kontrast(d["AKZENT_TEXT"], d[fuellung]), 4.5)
            with self.subTest(design=name, farbe="Akzent zum Grund"):
                # Hauptknopf und angehakte Box heben sich vom Grund ab.
                self.assertGreaterEqual(_kontrast(d["AKZENT"], d["HINTERGRUND"]), 3.0)

    def test_gesperrter_haken_erkennbar(self):
        # Marco 21.11.2026 (Verifikation): eine gesperrte, angehakte Box zeigt ihr Häkchen in
        # HAKEN_AUS auf TEXT_DISABLED - vorher im dunklen Design nur 2,9:1.
        with mock.patch.object(desktop_darstellung, "_haken_pfad", lambda: "/SHS/haken.png"):
            for name, d in desktop_darstellung._DESIGNS.items():
                with self.subTest(design=name):
                    self.assertGreaterEqual(_kontrast(d["HAKEN_AUS"], d["TEXT_DISABLED"]), 4.5)
                    qss = desktop_darstellung._erzeuge_qss(name)
                    block = qss.split("QAbstractItemView::indicator:checked:disabled {", 1)[1].split("}", 1)[0]
                    self.assertIn(f'image: url("{desktop_darstellung._haken_pfad_fuer(d["HAKEN_AUS"])}")', block)

    def test_link_und_fokus_sichtbar(self):
        # LINK ist auch der Fokusrahmen von Eingabefeldern und Punktezellen.
        for name, d in desktop_darstellung._DESIGNS.items():
            for flaeche in ("HINTERGRUND", "KARTE", "FLAECHE", "ungespeichert_bg"):
                with self.subTest(design=name, flaeche=flaeche):
                    self.assertGreaterEqual(_kontrast(d["LINK"], d[flaeche]), 3.0)

    def test_fokusrahmen_der_seitenleiste_sichtbar(self):
        # Rahmen auf der dunklen Leiste und auf der hervorgehobenen Zeile der aktuellen Ansicht.
        for name, d in desktop_darstellung._DESIGNS.items():
            for flaeche in ("KOPF", "KOPF_HOVER"):
                with self.subTest(design=name, flaeche=flaeche):
                    self.assertGreaterEqual(_kontrast(d["FOKUS_DUNKEL"], d[flaeche]), 3.0)

    def test_auswahl_lesbar(self):
        for name, d in desktop_darstellung._DESIGNS.items():
            with self.subTest(design=name):
                self.assertGreaterEqual(_kontrast(d["TEXT"], d["AUSWAHL"]), 4.5)

    def test_semantische_farben_lesbar(self):
        for name, d in desktop_darstellung._DESIGNS.items():
            for farbe in ("ok", "warnung", "fehler", "gedaempft"):
                with self.subTest(design=name, farbe=farbe):
                    self.assertGreaterEqual(_kontrast(d[farbe], d["zeile_bg"]), 3.0)
            with self.subTest(design=name, farbe="warnung auf ungespeichert"):
                self.assertGreaterEqual(_kontrast(d["warnung"], d["ungespeichert_bg"]), 3.0)

    def test_farben_der_bausteine(self):
        # desktop_bausteine (Marco 23.12.2026): Schrift mindestens 4,5:1, Ränder und Balken 3:1.
        schrift = [("BAND_TEXT", "BAND_HELL"), ("ROT_TEXT", "ROT_HELL"), ("GUT_TEXT", "GUT_HELL"),
                   ("TEXT_GEDAEMPFT", "HINTERGRUND"), ("TEXT_GEDAEMPFT", "AUSWAHL"), ("GUT_TEXT", "KARTE"),
                   ("GUT_TEXT", "AUSWAHL"), ("GUT_TEXT", "ungespeichert_bg"), ("TEXT", "ungespeichert_bg"),
                   ("MELDUNG_TEXT", "MELDUNG_GRUND"), ("FOKUS_DUNKEL", "MELDUNG_GRUND")]
        raender = [("FOKUS_HAUPT", "AKZENT"), ("BALKEN_WERT", "BALKEN_GRUND"), ("AKZENT", "AUSWAHL")]
        for name, d in desktop_darstellung._DESIGNS.items():
            for paare, mindestens in ((schrift, 4.5), (raender, 3.0)):
                for vorn, hinten in paare:
                    with self.subTest(design=name, vorn=vorn, hinten=hinten):
                        self.assertGreaterEqual(_kontrast(d[vorn], d[hinten]), mindestens)

    def test_kopf_und_gruppentitel_lesbar(self):
        for name, d in desktop_darstellung._DESIGNS.items():
            with self.subTest(design=name):
                self.assertGreaterEqual(_kontrast(d["KOPF_TEXT"], d["KOPF"]), 4.5)
                self.assertGreaterEqual(_kontrast(d["KOPF_TEXT2"], d["KOPF"]), 4.5)
                self.assertGreaterEqual(_kontrast(d["KOPF_TEXT"], d["KOPF_HOVER"]), 4.5)
                self.assertGreaterEqual(_kontrast(d["GRUPPE_TITEL"], d["HINTERGRUND"]), 4.5)
                self.assertGreaterEqual(_kontrast(d["GRUPPE_TITEL"], d["KARTE"]), 4.5)

    def test_hoher_kontrast_ohne_zwischentoene_im_kopf(self):
        d = desktop_darstellung._DESIGNS["kontrast"]
        self.assertEqual((d["KOPF"], d["KOPF_TEXT"], d["KOPF_RAND"]), ("#000000", "#FFFFFF", "#FFFFFF"))
        for name in desktop_darstellung._DESIGNS:
            with self.subTest(design=name):
                self.assertNotIn("rgba(", desktop_darstellung._erzeuge_qss(name))

    def test_kopf_regeln_im_stylesheet(self):
        qss = desktop_darstellung._erzeuge_qss()
        for selektor in ("#seitenleiste {", "#kopfBalken {", "#kopfBalken QLabel#kopfUnterzeile",
                         "QGroupBox::title", "QLabel#kurzHinweis"):
            self.assertIn(selektor, qss)
        self.assertIn("background: #2A3035;", qss)  # Seitenleiste und Kopf in Schiefer
        # Trennlinien in Tabellen ruhiger als die Ränder der Bedienelemente.
        self.assertIn("gridline-color: #C9CFCB;", qss)

    def test_grundschrift_und_stufen(self):
        # Marco 23.12.2026: 11 pt im ganzen Programm, die Schriftgröße in den Einstellungen rechnet darauf auf.
        self.assertEqual(desktop_darstellung.GRUNDSCHRIFT_PT, 11)
        titel = {}
        for faktor in (1.0, 1.3):
            with mock.patch.object(desktop_darstellung, "_schrift_faktor", faktor):
                block = desktop_darstellung._erzeuge_qss().split("QLabel#ansichtTitel {", 1)[1].split("}", 1)[0]
            titel[faktor] = float(block.split("font-size:", 1)[1].split("pt", 1)[0])
        self.assertAlmostEqual(titel[1.3], titel[1.0] * 1.3, delta=0.6)


if __name__ == "__main__":
    if "--referenz-schreiben" in sys.argv:
        _REFERENZ_DATEI.write_text(_schiefer_ohne_kopfkommentar(), encoding="utf-8")
    else:
        unittest.main()
