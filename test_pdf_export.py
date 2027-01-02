"""Tests für pdf_export.py - prüft nicht nur "läuft ohne Fehler", sondern liest den
erzeugten PDF-Text wieder ein und kontrolliert die wichtigsten Inhalte (Werte, die
"nicht Bestanden"-Regel, die LK-abhängigen Verleitungs-Hinweise/Behältnis-Positionen)."""

import datetime
import logging
import math
import os
import random
import tempfile
import unittest

try:
    from pypdf import PdfReader
except ImportError:  # pragma: no cover
    PdfReader = None

from db import (
    ALLE_PRUEFUNGEN,
    ANMELDEFORMULAR_HUENDIN,
    ANMELDEFORMULAR_KENNZEICHNUNG_CHIP,
    ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
    ANMELDEFORMULAR_PRUEFUNG_PRAEFIX,
    ANMELDEFORMULAR_RUEDE,
    ANMELDEFORMULAR_TEXTFELDER,
    ANMELDEFORMULAR_UNTERSCHRIFT_DATUM,
    ANMELDEFORMULAR_UNTERSCHRIFT_NAME,
    ANMELDEFORMULAR_VOLLJAEHRIG_JA,
    ANMELDEFORMULAR_VOLLJAEHRIG_NEIN,
    NOTIZ_SPALTEN,
    NeuerTeilnehmer,
    add_teilnehmer,
    add_zeitplan_pause,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    eintragen_ergebnis,
    anmeldeformular_gegenstand_feld,
    init_db,
    list_teilnehmer,
    pruefungen_als_text,
    get_veranstaltung,
    set_veranstaltung,
    setze_ergebnis_status,
    setze_stechen_sieger,
    setze_keine_teilnahme,
    setze_notiz,
)
import pdf_export


class TestImpfungHervorheben(unittest.TestCase):
    """Codeprüfung 22.09. (M5): echter Datumsvergleich statt Stringvergleich - braucht
    weder pypdf noch eine Datenbank."""

    def test_abgelaufen_gueltig_und_unbekannt(self):
        hervorheben = pdf_export.impfung_hervorheben
        self.assertFalse(hervorheben("2027-01-01", "2026-09-19"))
        self.assertTrue(hervorheben("2026-01-01", "2026-09-19"))
        self.assertTrue(hervorheben(None, "2026-09-19"))
        self.assertTrue(hervorheben("unleserlich", "2026-09-19"))
        # Vorher falsch: "30.08.2026" < "2026-09-19" ist als String False -> nicht rot.
        self.assertTrue(hervorheben("30.08.2026", "2026-09-19"))
        self.assertFalse(hervorheben("01.01.2027", "2026-09-19"))
        # Ohne Prüfungsdatum lässt sich "abgelaufen" nicht beurteilen.
        self.assertFalse(hervorheben("2026-01-01", None))
        # Funktionstest 16.12.2026 (N1): Prüfungsdatum in der Altform früher Versionen.
        self.assertTrue(hervorheben("2026-12-31", "1.1.27"))
        self.assertFalse(hervorheben("2027-02-01", "1.1.27"))


class TestNeuePoNachAltemDatum(unittest.TestCase):
    """Funktionstest 16.12.2026 (N1): Die PDFs lesen das Prüfungsdatum wie die Auswertung, auch in den
    Altformen früher Versionen - sonst werteten Auswertung und Ausdrucke nach verschiedenen PO."""

    def test_pdf_und_auswertung_lesen_dasselbe_datum(self):
        from db_stamm import lies_pruefungsdatum
        from shs_core import neue_po_gilt

        for datum in ("1.1.27", "2027-1-1", "01.01.2027", "31.12.26", "2026-12-31", "", None, "Anfang Januar"):
            with self.subTest(datum=datum):
                self.assertEqual(pdf_export._neue_po({"datum": datum}), neue_po_gilt(lies_pruefungsdatum(datum)))
        self.assertTrue(pdf_export._neue_po({"datum": "1.1.27"}))
        self.assertFalse(pdf_export._neue_po(None))


class TestRegelKonsistenz(unittest.TestCase):
    """Codeprüfung 22.09., G10: die Bewertungsregeln stehen bewusst an mehreren Stellen
    (shs_core-Tabellen, gedruckte Wertnoten-Bänder im Bewertungsbogen, CHECK-Constraints
    im db.SCHEMA, Überschriften "max. 60/40 P.") - statt sie umzubauen, schlagen diese
    Tests Alarm, sobald eine Stelle geändert wird und die anderen nicht mitziehen. Braucht
    weder pypdf noch eine Datenbank (prüft direkt die Tabellendaten/den Quelltext)."""

    # Erwartete Höchstpunktzahlen je Disziplin - bewusst hier als eigene Konstante, damit
    # eine Änderung an nur einer Produktionsstelle auffällt.
    SUCHE_MAX = 60
    ANZEIGE_MAX = 40

    @staticmethod
    def _band(text: str) -> tuple[int, int]:
        """"60 – 58" -> (60, 58)."""
        oben, unten = (int(teil.strip()) for teil in text.split("–"))
        return oben, unten

    def _pruefe_baender(self, zeile: list[str], maximum: int, untergrenzen: list[int]):
        """Zeile = [Beschriftung, V, SG, G, B, n.B.]: die Bänder müssen bei `maximum`
        beginnen, lückenlos absteigen, bei 0 enden und die erwarteten Untergrenzen haben."""
        baender = [self._band(zelle) for zelle in zeile[1:]]
        self.assertEqual(baender[0][0], maximum, zeile)
        self.assertEqual(baender[-1][1], 0, zeile)
        for (_, unten), (oben_naechstes, _) in zip(baender, baender[1:]):
            self.assertEqual(oben_naechstes, unten - 1, zeile)
        self.assertEqual([unten for _, unten in baender[:-1]], untergrenzen, zeile)

    def test_gedruckte_ed_baender_passen_zu_shs_core(self):
        from shs_core import MINDESTPUNKTE_JE_DISZIPLIN, PUNKTE_MAX, WERTNOTEN_ED, Disziplinart

        maximum = PUNKTE_MAX[Disziplinart.EINZELDISZIPLIN]
        self.assertEqual(maximum, self.SUCHE_MAX + self.ANZEIGE_MAX)
        daten = pdf_export._wertungsnoten_tabelle_ed()._cellvalues
        kopf, suche, anzeige, gesamt = daten

        schwellen = [schwelle for schwelle, _, _ in WERTNOTEN_ED]
        self.assertEqual(schwellen[-1], MINDESTPUNKTE_JE_DISZIPLIN)
        self.assertEqual(gesamt[0], f"von {maximum} P")
        self.assertEqual(
            [abk for _, _, abk in WERTNOTEN_ED], [zelle.split(" =")[0] for zelle in kopf[1:5]]
        )
        self._pruefe_baender(gesamt, maximum, schwellen)
        # Prozent-Kopfzeile (bei ED entsprechen Punkte von 100 genau Prozent).
        self.assertEqual(kopf[1], f"V = mind. {schwellen[0]}%")
        prozent_untergrenzen = [int(zelle.split("–")[1].rstrip("%")) for zelle in kopf[2:5]]
        self.assertEqual(prozent_untergrenzen, schwellen[1:])

        self.assertEqual(suche[0], "SUCHE")
        self.assertEqual(anzeige[0], "ANZEIGE")
        # Teilleistungs-Bänder = aufgerundeter Prozentsatz der Teil-Höchstpunktzahl.
        # (ANZEIGE "V" war bis 22.09. ab 38 gedruckt - auf Marcos Entscheidung auf 39
        # korrigiert, jetzt ohne Ausnahme.)
        def untergrenzen(teil_max: int) -> list[int]:
            return [math.ceil(schwelle * teil_max / maximum) for schwelle in schwellen]

        self._pruefe_baender(suche, self.SUCHE_MAX, untergrenzen(self.SUCHE_MAX))
        self._pruefe_baender(anzeige, self.ANZEIGE_MAX, untergrenzen(self.ANZEIGE_MAX))

    def test_gedruckte_dk_baender_passen_zu_shs_core(self):
        from shs_core import PUNKTE_MAX, WERTNOTEN_DK, Disziplinart

        maximum = PUNKTE_MAX[Disziplinart.DREIKAMPF]
        self.assertEqual(maximum, 3 * PUNKTE_MAX[Disziplinart.EINZELDISZIPLIN])
        kopf, gesamt = pdf_export._wertungsnoten_tabelle_dk()._cellvalues
        self.assertEqual(kopf[1:5], [abk for _, _, abk in WERTNOTEN_DK])
        self.assertEqual(gesamt[0], f"von {maximum} P")
        self._pruefe_baender(gesamt, maximum, [schwelle for schwelle, _, _ in WERTNOTEN_DK])

    def test_hoechstpunkte_im_db_schema(self):
        import re

        import db

        grenzen = re.findall(r"(suche|anzeige)_\w+ INTEGER CHECK \(\w+ BETWEEN 0 AND (\d+)\)", db.SCHEMA)
        self.assertEqual(len(grenzen), 2 * len(db.DISZIPLIN_SPALTEN))
        for art, grenze in grenzen:
            erwartet = self.SUCHE_MAX if art == "suche" else self.ANZEIGE_MAX
            self.assertEqual(int(grenze), erwartet, art)

    def test_hoechstpunkte_in_bewertungsbogen_ueberschrift(self):
        import inspect
        import re

        quelltext = inspect.getsource(pdf_export)
        self.assertEqual(
            re.findall(r"Suchleistung des Hundes \(max\. (\d+) P\.\)", quelltext), [str(self.SUCHE_MAX)]
        )
        self.assertEqual(
            re.findall(r"Anzeigeleistung des Hundes \(max\. (\d+) P\.\)", quelltext), [str(self.ANZEIGE_MAX)]
        )


def _text(pfad: str) -> str:
    reader = PdfReader(pfad)
    return "\n".join(seite.extract_text() for seite in reader.pages)


def test_etikett_masse_entsprechen_der_physischen_etikettengroesse():
    """Regressionstest für den gemeldeten Fehler: jedes Etikett muss exakt der
    physischen Etikettengröße entsprechen (aktuell vom Verein vorgegeben: Lang = 17 cm,
    Hoch = 2 cm) - vorher waren es ungewollt rund 17,8 cm Breite und eine von reportlab
    automatisch bestimmte, deutlich kleinere Höhe als 2 cm. Läuft unabhängig von
    PdfReader/pypdf, da direkt an den Bausteinen (Spaltenbreiten/Zeilenhöhen) geprüft,
    aus denen die Etiketten-Tabelle gebaut wird - reportlab selbst ist bereits über
    requirements.txt vorhanden."""
    import math

    from reportlab.lib.units import mm

    assert math.isclose(sum(pdf_export._ETIKETT_SPALTEN), pdf_export.ETIKETT_BREITE_MM * mm)
    assert math.isclose(sum(pdf_export._ETIKETT_ZEILEN), pdf_export.ETIKETT_HOEHE_MM * mm)


class TestImportImWebImage(unittest.TestCase):
    """Das Web-Image (Containerfile) enthält nur die dort per COPY genannten Dateien, kein Qt, kein pypdf,
    kein pyzipper. pdf_export muss sich damit importieren und einen Bogen erzeugen lassen (Sammel-PDF
    der Ergebnistabelle, 18.11.2026) - sonst fällt das erst im Container auf."""

    def test_pdf_export_laeuft_mit_den_dateien_des_web_images(self):
        import shutil
        import subprocess
        import sys

        projekt = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(projekt, "Containerfile"), encoding="utf-8") as f:
            copy_zeilen = [z.split()[1:-1] for z in f.read().splitlines() if z.startswith("COPY ") and "--from" not in z]
        dateien = {d for liste in copy_zeilen for d in liste if d.endswith(".py") and "/" not in d}
        self.assertIn("pdf_export.py", dateien)
        self.assertIn("lr_abrechnung.py", dateien)
        with open(os.path.join(projekt, ".containerignore"), encoding="utf-8") as f:
            ignoriert = {z.strip() for z in f if z.strip() and not z.startswith("#")}
        self.assertFalse({"pdf_export.py", "lr_abrechnung.py", "fonts/", "fonts"} & ignoriert,
                         "Dateien des Web-Images stehen in .containerignore")
        with tempfile.TemporaryDirectory() as ziel:
            for datei in dateien:
                shutil.copy(os.path.join(projekt, datei), ziel)
            shutil.copytree(os.path.join(projekt, "fonts"), os.path.join(ziel, "fonts"))
            skript = (
                "import sys\n"
                "sys.path.insert(0, '.')  # -I: das Arbeitsverzeichnis (= nur die Image-Dateien) selbst eintragen\n"
                "for name in ('PySide6', 'pypdf', 'pyzipper', 'checkliste', 'app', 'db_import', 'db_sicherung'):\n"
                "    sys.modules[name] = None  # Import dieser Module schlägt fehl\n"
                "import db, io, pdf_export\n"
                "assert pdf_export._SCHRIFT == 'DejaVuSans', pdf_export._SCHRIFT\n"
                "conn = db.init_db(':memory:')\n"
                "db.set_veranstaltung(conn, verein='V', datum='2026-11-18')\n"
                "tid = db.add_teilnehmer(conn, db.NeuerTeilnehmer(nachname='A', vorname='B', rufname_hund='C',\n"
                "                        art='DK', stufe=1, startnummer=1))\n"
                "db.setze_notiz(conn, tid, 'Flächensuche', 'Notiz')\n"
                "puffer = io.BytesIO()\n"
                "assert pdf_export.erstelle_alle_bewertungsboegen_pdf(conn, puffer, teilnehmer_ids={tid}) == 1\n"
                "assert puffer.getvalue().startswith(b'%PDF')\n"
            )
            ergebnis = subprocess.run([sys.executable, "-I", "-c", skript], cwd=ziel, capture_output=True, timeout=180)
            meldung = ergebnis.stderr.decode(errors="replace")
            if "reportlab" in meldung and "No module named" in meldung:
                self.skipTest("reportlab nicht installiert")
            self.assertEqual(ergebnis.returncode, 0, meldung)


class TestPositionsSkizzen(unittest.TestCase):
    """Positions-Skizzen nach den neuen Vorlagen (pdf/, 24.09.) - direkt an den
    reportlab-Zeichnungen geprüft, läuft daher auch ohne pypdf."""

    def test_behaeltnis_skizze_hat_je_lk_die_richtige_anzahl_nummern(self):
        from reportlab.graphics.shapes import String

        for stufe, anzahl in pdf_export._BEHAELTNIS_POSITIONEN.items():
            with self.subTest(stufe=stufe):
                zeichnung = pdf_export._skizze_behaeltnisse(anzahl)
                nummern = [e.text for e in zeichnung.contents if isinstance(e, String)]
                self.assertEqual(nummern, [str(i) for i in range(1, anzahl + 1)])
        self.assertEqual(pdf_export._BEHAELTNIS_POSITIONEN, {1: 6, 2: 8, 3: 10})

    def test_angegebene_position_wird_markiert_und_leer_bleibt_die_skizze_wie_bisher(self):
        # B21 (05.12.2026): Raster und Kreuz nur mit Angabe; Größe der Zeichnung ändert sich nie.
        from reportlab.graphics.shapes import Ellipse, Line

        for bauen in (pdf_export._skizze_truemmerfeld, pdf_export._skizze_flaeche):
            with self.subTest(skizze=bauen.__name__):
                leer = bauen()
                self.assertFalse([e for e in leer.contents if isinstance(e, Line)])
                for ungueltig in (None, 0, 10, True, "5"):
                    self.assertEqual(len(bauen(ungueltig).contents), len(leer.contents))
                markiert = bauen(5)
                self.assertEqual(len([e for e in markiert.contents if isinstance(e, Line)]), 4 + 2)  # Raster + Kreuz
                self.assertEqual((markiert.width, markiert.height), (leer.width, leer.height))
        leer = pdf_export._skizze_behaeltnisse(8)
        markiert = pdf_export._skizze_behaeltnisse(8, 3)
        self.assertEqual(len(markiert.contents), len(leer.contents) + 1)
        kreise = [e for e in markiert.contents if isinstance(e, Ellipse) and e.fillColor is None]
        self.assertEqual(len(kreise), 1)
        breite = 9 * 72 / 25.4  # 9 mm je Behältnis: der Kreis sitzt auf dem dritten
        self.assertTrue(2 * breite < kreise[0].cx < 3 * breite)
        self.assertEqual(len(pdf_export._skizze_behaeltnisse(8, 9).contents), len(leer.contents))

    def test_kreuz_liegt_im_richtigen_feld(self):
        from reportlab.graphics.shapes import Line

        zeichnung = pdf_export._skizze_truemmerfeld(3)  # oben rechts
        kreuz = [e for e in zeichnung.contents if isinstance(e, Line)][-2:]
        mitte_x = sum(l.x1 + l.x2 for l in kreuz) / 4
        mitte_y = sum(l.y1 + l.y2 for l in kreuz) / 4
        self.assertGreater(mitte_x, zeichnung.width * 2 / 3)
        self.assertGreater(mitte_y, zeichnung.height * 2 / 3)

    def test_skizzen_passen_in_die_linke_spalte(self):
        from reportlab.lib.units import mm

        for zeichnung in (pdf_export._skizze_truemmerfeld(), pdf_export._skizze_flaeche(),
                          pdf_export._skizze_behaeltnisse(10)):
            self.assertLessEqual(zeichnung.width, 100 * mm)


@unittest.skipIf(PdfReader is None, "pypdf nicht installiert - PDF-Inhaltsprüfung wird übersprungen")
class TestPdfExport(unittest.TestCase):
    def setUp(self):
        fd, self.db_pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.db_pfad)
        self.conn = init_db(self.db_pfad)
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19", ort="Köppern")

        self.tmpdir = tempfile.mkdtemp()

    def tearDown(self):
        self.conn.close()
        if os.path.exists(self.db_pfad):
            os.remove(self.db_pfad)

    def _pfad(self, name: str) -> str:
        return os.path.join(self.tmpdir, name)

    def test_uebersicht_sortiert_umlaute_nach_deutscher_gewohnheit(self):
        """Desktop-Prüfung 14.10.2026, Teil 6 Nr. 5."""
        for nr, name in enumerate(("Zorn", "Özdemir", "Adler", "Ärmel"), start=1):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=name, vorname="V", rufname_hund="Rex", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
        ziel = self._pfad("uebersicht_sortierung.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, ziel)
        text = _text(ziel)
        positionen = [text.index(name) for name in ("Adler", "Ärmel", "Özdemir", "Zorn")]
        self.assertEqual(positionen, sorted(positionen))

    def test_sonderzeichen_ausserhalb_westeuropas_erscheinen_im_pdf(self):
        """Desktop-Prüfung 14.10.2026, Teil 6 Nr. 2: mit der mitgelieferten DejaVu-Schrift
        erscheinen „Paweł“ und „Łódź“ statt „■“."""
        self.assertEqual(pdf_export._SCHRIFT, "DejaVuSans")
        set_veranstaltung(self.conn, verein="Klub Łódź", datum="2026-09-19")
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Dvořák", vorname="Paweł", rufname_hund="Żaba", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, verein="Klub Łódź"))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        for name, erzeugen in (
            ("chipliste.pdf", pdf_export.erstelle_chipnummernliste_pdf),
            ("bogen.pdf", lambda conn, ziel: pdf_export.erstelle_bewertungsbogen_pdf(conn, tid, ziel)),
            ("ergebnis.pdf", pdf_export.erstelle_ergebnisliste_pdf),
        ):
            with self.subTest(name=name):
                ziel = self._pfad(name)
                erzeugen(self.conn, ziel)
                text = _text(ziel)
                self.assertIn("Paweł", text)
                self.assertIn("Łódź", text)

    def test_ohne_schriftdateien_bleibt_es_bei_helvetica(self):
        """Teil 6 Nr. 2: fehlt fonts/, fällt die Registrierung auf Helvetica zurück."""
        from unittest.mock import patch

        with patch.object(pdf_export, "_SCHRIFT_ORDNER", os.path.join(self.tmpdir, "fehlt")):
            self.assertEqual(pdf_export._schriften_registrieren(),
                             ("Helvetica", "Helvetica-Bold", "Helvetica-Oblique"))

    def test_sammel_bewertungsboegen_nur_erlaubte_labels(self):
        """Teil 6 Nr. 6 und 12: `erlaubte_labels` schränkt ein, ein leeres Set bedeutet keine."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Dk", vorname="A", rufname_hund="R",
                                                  art="DK", stufe=1, startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Ed", vorname="B", rufname_hund="S", art="ED",
                                                  stufe=1, disziplin="Trümmerfeld", startnummer=2))
        ziel = self._pfad("auswahl.pdf")
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, erlaubte_labels={"DK LK 1"}), 1)
        self.assertIn("Dk", _text(ziel))
        self.assertNotIn("Ed, B", _text(ziel))
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, erlaubte_labels=set()), 0)

    def test_dk_seite_2_zeigt_die_startnummer(self):
        """Rückmeldung 10.11.2026: die Startnummer steht auch oben auf Seite 2."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Dk", vorname="A", rufname_hund="R",
                                                  art="DK", stufe=2, startnummer=47))
        ziel = self._pfad("seite2.pdf")
        pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual(len(seiten), 2)
        for seite in seiten:
            self.assertIn("Start-Nr.", seite)
            self.assertIn("47", seite)

    def test_sammel_bewertungsboegen_nur_benutzte_disziplinen(self):
        """UX-Test Web 19.11.2026 (G1): im Web-Sammel-PDF beim teilweise bewerteten Dreikampf ohne
        Status nur Blätter benutzter Disziplinen (Punkte oder Notiz), je Teilnehmer in Disziplin-
        Reihenfolge; ohne benutzte Disziplin (nur Disqualifiziert) der ganze Bogen; ED unverändert."""
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Zwei", vorname="A", rufname_hund="R",
                                                      art="DK", stufe=1, startnummer=2))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Eins", vorname="B", rufname_hund="S",
                                                      art="DK", stufe=1, startnummer=1))
        c = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Ed", vorname="C", rufname_hund="T", art="ED",
                                                      stufe=1, disziplin="Trümmerfeld", startnummer=3))
        d = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Dq", vorname="D", rufname_hund="U",
                                                      art="DK", stufe=1, startnummer=4))
        eintragen_ergebnis(self.conn, a, "Behältnisstrecke", 40, 30)
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", 50, 30)
        setze_notiz(self.conn, b, "Flächensuche", "nur eine Notiz")
        setze_ergebnis_status(self.conn, d, True, False)
        ziel = self._pfad("benutzt.pdf")
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(
            self.conn, ziel, teilnehmer_ids={a, b, c, d}, nur_benutzte_disziplinen=True), 4)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        # Eins: Trümmerfeld + Flächensuche (Notiz), Zwei: Behältnis, Ed: 1, Dq: ganzer Bogen (2 Seiten)
        self.assertEqual(len(seiten), 1 + 1 + 1 + 1 + 2, [s[:60] for s in seiten])
        self.assertIn("Bewertung Trümmerfeld", seiten[0])
        self.assertIn("Eins", seiten[0])
        self.assertIn("Bewertung Flächensuche", seiten[1])
        self.assertIn("Bewertung Behältnisstrecke", seiten[2])
        self.assertIn("Zwei", seiten[2])
        self.assertIn("Ed", seiten[3])
        self.assertIn("Dq", seiten[4])

    def test_sammel_bewertungsboegen_nur_benutzte_behaelt_status_und_gesamt(self):
        """Verifikation U10: Status (Abbruch mit Grund, Disqualifiziert) und GESAMT/Wertnote stehen nur auf
        dem ganzen Bogen - mit Status oder vollständig bewertet bleibt es deshalb beim 2-Seiten-Bogen."""
        abbruch = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Abbruch", vorname="A", rufname_hund="R",
                                                            art="DK", stufe=1, startnummer=1))
        dq = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Dq", vorname="B", rufname_hund="S",
                                                       art="DK", stufe=1, startnummer=2))
        voll = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Voll", vorname="C", rufname_hund="T",
                                                         art="DK", stufe=1, startnummer=3))
        eintragen_ergebnis(self.conn, abbruch, "Trümmerfeld", 40, 30)
        setze_ergebnis_status(self.conn, abbruch, False, True, abbruch_grund="krankheit")
        eintragen_ergebnis(self.conn, dq, "Flächensuche", 40, 30)
        setze_ergebnis_status(self.conn, dq, True, False)
        for d in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            eintragen_ergebnis(self.conn, voll, d, 50, 40)
        ziel = self._pfad("status.pdf")
        pdf_export.erstelle_alle_bewertungsboegen_pdf(
            self.conn, ziel, teilnehmer_ids={abbruch, dq, voll}, nur_benutzte_disziplinen=True)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual(len(seiten), 6)  # je ganzer Bogen (2 Seiten)
        text = "\n".join(seiten)
        self.assertIn("Krankheit", text)
        self.assertIn("Disqualifiziert", text)
        self.assertIn("GESAMT", text)
        self.assertIn("270", text)

    def test_sammel_bewertungsboegen_je_disziplin(self):
        """Wunsch 10.11.2026: DK je Disziplin ein Blatt, nach Disziplin sortiert, ohne GESAMT;
        ED bleibt unverändert und steht vorweg."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Zwei", vorname="A", rufname_hund="R",
                                                  art="DK", stufe=1, startnummer=2))
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Eins", vorname="B", rufname_hund="S",
                                                  art="DK", stufe=1, startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Ed", vorname="C", rufname_hund="T", art="ED",
                                                  stufe=1, disziplin="Trümmerfeld", startnummer=3))
        ziel = self._pfad("je_disziplin.pdf")
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, je_disziplin=True), 3)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual(len(seiten), 7)  # 1 ED + 2 DK x 3 Disziplinen
        self.assertIn("Ed", seiten[0])
        erwartet = ["Trümmerfeld", "Trümmerfeld", "Flächensuche", "Flächensuche",
                    "Behältnisstrecke", "Behältnisstrecke"]
        for seite, disziplin in zip(seiten[1:], erwartet):
            self.assertIn(f"Bewertung {disziplin}", seite)
            self.assertNotIn("GESAMT", seite)
        self.assertIn("Eins", seiten[1])
        self.assertIn("Zwei", seiten[2])
        # Wertungsnoten-Tabelle steht auf jedem Blatt.
        for seite in seiten[1:]:
            self.assertIn("Wertungsnoten", seite)

    def test_checkliste_pdf(self):
        """Marco 10.11.2026: Checkliste als PDF mit Stand der Haken, Kategorien und eigenen
        Punkten."""
        import checkliste

        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19")
        kategorien = checkliste.struktur(get_veranstaltung(self.conn))
        erster = kategorien[0].punkte[0]
        eigene = checkliste.kategorie_hinzufuegen(checkliste.eigene_lesen(get_veranstaltung(self.conn)), "Zusatz ü")
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19",
                          checkliste=checkliste.als_text({erster.kennung}),
                          checkliste_eigene=checkliste.eigene_als_text(eigene))
        ziel = self._pfad("checkliste.pdf")
        pdf_export.erstelle_checkliste_pdf(self.conn, ziel)
        text = "\n".join(s.extract_text() for s in PdfReader(ziel).pages)
        self.assertIn("Checkliste zum Prüfungstermin", text)
        self.assertIn("[x]", text)
        self.assertIn("[ ]", text)
        self.assertIn(kategorien[0].titel, text)
        self.assertRegex(text, r"1 von \d+ Punkten erledigt")

    def test_einzelner_bewertungsbogen_je_disziplin(self):
        """Wunsch 10.11.2026: Der Bogen eines einzelnen DK-Teilnehmers (Reiter Teilnehmer)
        lässt sich als drei Blätter erzeugen; bei ED und ohne Wahl bleibt es wie bisher."""
        dk = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Drei", vorname="A", rufname_hund="R",
                                                       art="DK", stufe=1, startnummer=7))
        ed = add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Ed", vorname="C", rufname_hund="T", art="ED",
                                                       stufe=1, disziplin="Trümmerfeld", startnummer=8))
        ziel = self._pfad("dk_drei.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, dk, ziel, je_disziplin=True)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual(len(seiten), 3)
        for seite, disziplin in zip(seiten, ["Trümmerfeld", "Flächensuche", "Behältnisstrecke"]):
            self.assertIn(f"Bewertung {disziplin}", seite)
            self.assertNotIn("GESAMT", seite)
        ziel = self._pfad("dk_zwei.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, dk, ziel)
        self.assertEqual(len(PdfReader(ziel).pages), 2)
        ziel = self._pfad("ed.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, ed, ziel, je_disziplin=True)
        self.assertEqual(len(PdfReader(ziel).pages), 1)

    def test_behaeltnis_etiketten(self):
        """Wunsch 10.11.2026: ein Etikett je Hund mit Behältnisstrecke (DK und ED Behältnis),
        mit Startnummer, Name, Hund und dem Gegenstand der Behältnisstrecke."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Dk", vorname="A", rufname_hund="Rex", art="DK", stufe=1, startnummer=5,
            gegenstand_1="Holz", gegenstand_1_disziplin="Trümmerfeld",
            gegenstand_2="Gummi", gegenstand_2_disziplin="Behältnisstrecke"))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Ed", vorname="B", rufname_hund="Luna", art="ED", stufe=1,
            disziplin="Behältnisstrecke", startnummer=6, gegenstand_1="Horstz",
            gegenstand_1_disziplin="Behältnisstrecke"))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Fl", vorname="C", rufname_hund="Max", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=7))
        for linien in (False, True):
            ziel = self._pfad(f"behaelter_{linien}.pdf")
            self.assertEqual(pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, ziel, schnittlinien=linien), 2)
            text = _text(ziel)
            self.assertIn("Gegenstand: Gummi", text)
            self.assertIn("Gegenstand: Horstz", text)
            self.assertNotIn("Holz", text)
            self.assertNotIn("Fl, C", text)
        # Eigene Größe: 100 x 60 mm ergibt 2 x 4 = 8 Etiketten je Seite.
        with self.assertRaises(ValueError):
            pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, ziel, breite_mm=300)

    def test_behaeltnis_etiketten_kleine_hoehe_mehrere_seiten_ohne_teilnehmer(self):
        """Verifikation 10.11.2026 (A, G): auch auf niedrigen Etiketten bleibt der Gegenstand
        sichtbar; 0 Teilnehmer geben eine Hinweisseite, viele Teilnehmer mehrere Seiten; bei ED
        steht die Disziplin nicht doppelt im Label."""
        ziel = self._pfad("leer_etiketten.pdf")
        self.assertEqual(pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, ziel), 0)
        self.assertIn("Keine Teilnehmer", _text(ziel))

    def test_ergebnisliste_etiketten_ohne_teilnehmer_hat_eine_leere_seite(self):
        """Fuzzing 29.11.2026: früher eine PDF mit 0 Seiten, die PDF-Programme nicht öffnen."""
        ziel = self._pfad("leer_ergebnis_etiketten.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, ziel)
        self.assertEqual(len(PdfReader(ziel).pages), 1)
        for n in range(1, 31):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"N{n}", vorname="V", rufname_hund="H", art="ED", stufe=1,
                disziplin="Behältnisstrecke", startnummer=n, gegenstand_1=f"Ding{n}",
                gegenstand_1_disziplin="Behältnisstrecke"))
        for hoehe in (20, 25, 37):
            ziel = self._pfad(f"etikett_{hoehe}.pdf")
            self.assertEqual(pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, ziel, hoehe_mm=hoehe), 30)
            text = _text(ziel)
            self.assertIn("Gegenstand: Ding1", text)
            self.assertIn("Gegenstand: Ding30", text)
            self.assertNotIn("Behältnisse LK 1 – Behältnis", text)
        # 70 x 20 mm: 3 x 14 = 42 je Seite -> eine Seite; 70 x 37: 24 je Seite -> zwei Seiten.
        self.assertEqual(len(PdfReader(self._pfad("etikett_20.pdf")).pages), 1)
        self.assertEqual(len(PdfReader(self._pfad("etikett_37.pdf")).pages), 2)

    def test_lange_namen_brechen_in_ergebnislisten_um(self):
        """Desktop-Prüfung 14.10.2026, Teil 6 Nr. 4: lange Doppelnamen ragten als reiner
        String in die Nachbarspalte. Als Paragraph brechen sie um - die Namensspalte endet
        bei 18 mm Rand + 6 pt Rahmenabstand + Platz, Start-Nr. und Name (Ergebnisliste, seit B9b
        mit Spalte „Hund“, ERGEBNISLISTE_SPALTEN bzw. LEERE_ERGEBNISLISTE_SPALTEN); kein
        Textstück des Namens darf darüber hinausreichen."""
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth

        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Schmidt-Hohenstein-Lüdenscheidt", vorname="Anna-Katharina-Maria",
            rufname_hund="Rex", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 50, 30)
        for name, erzeugen, spalten_ende in (
            ("ergebnisliste", pdf_export.erstelle_ergebnisliste_pdf,
             18 * mm + 6 + sum(pdf_export.ERGEBNISLISTE_SPALTEN[:3])),
            ("leere_liste", pdf_export.erstelle_leere_ergebnisliste_pdf,
             18 * mm + 6 + sum(pdf_export.LEERE_ERGEBNISLISTE_SPALTEN[:3])),
        ):
            with self.subTest(pdf=name):
                ziel = self._pfad(f"lang_{name}.pdf")
                erzeugen(self.conn, ziel)
                stuecke = []

                def merken(text, _cm, tm, _font, groesse):
                    if any(teil in text for teil in ("Schmidt", "Hohenstein", "Katharina", "Maria")):
                        stuecke.append((text, tm[4] + stringWidth(text.strip(), pdf_export._SCHRIFT, groesse * tm[0])))

                PdfReader(ziel).pages[0].extract_text(visitor_text=merken)
                self.assertTrue(stuecke)
                for text, ende in stuecke:
                    self.assertLessEqual(ende, spalten_ende, text)
                self.assertIn("Maria", _text(ziel))

    def test_leere_liste_vereinsname_bleibt_lesbar_und_in_der_spalte(self):
        """A6-Prüfung (Marco 01.11.2026, kombiniert): Vereinsnamen werden höchstens bis
        7,5 pt verkleinert, längere brechen in der Zelle um statt in die Spalte
        „Gesamtpunkte“ zu ragen (Spaltenende 18 mm Rand + 6 pt + Spalten bis Verein,
        LEERE_ERGEBNISLISTE_SPALTEN, seit B9b mit Spalte „Hund“)."""
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth

        vereine = {1: "Hundesportverein Grünwald-Süd e. V.",
                   2: "Verein für Schutz- und Gebrauchshunde Oberschleißheim"}
        for nr, verein in vereine.items():
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"N{nr}", vorname="V", rufname_hund="Rex", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr, verein=verein))
        ziel = self._pfad("verein_lang.pdf")
        pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, ziel)
        stuecke = []

        def merken(text, _cm, tm, _font, groesse):
            if any(teil in text for teil in ("Hundesport", "Grünwald", "Schutz", "Gebrauchshunde", "Oberschleißheim")):
                stuecke.append((text, groesse * tm[0],
                                tm[4] + stringWidth(text.strip(), pdf_export._SCHRIFT, groesse * tm[0])))

        PdfReader(ziel).pages[0].extract_text(visitor_text=merken)
        self.assertTrue(stuecke)
        for text, groesse, ende in stuecke:
            self.assertGreaterEqual(groesse, 7.5, text)
            self.assertLessEqual(ende, 18 * mm + 6 + sum(pdf_export.LEERE_ERGEBNISLISTE_SPALTEN[:5]), text)
        self.assertIn("Oberschleißheim", _text(ziel))

    def test_bewertungsbogen_beschriftung_widerristhoehe_einzeilig(self):
        """A6-Prüfung (Marco 01.11.2026): bei 26 mm Spaltenbreite rutschte der Doppelpunkt
        von „Widerristhöhe:“ in DejaVu in eine eigene Zeile."""
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Test", vorname="A", rufname_hund="Rex", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, schulterhoehe_cm=45))
        ziel = self._pfad("bogen_widerrist.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel)
        self.assertIn("Widerristhöhe:", _text(ziel))

    def test_doppelnamen_brechen_am_bindestrich_um(self):
        """A6-Prüfung (Marco 01.11.2026): zu lange Doppelnamen brechen am Bindestrich um
        („Müller-“ / „Lüdenscheidt-“) statt mitten im Wort („Lüdensc“ / „heidt“)."""
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Müller-Lüdenscheidt-Großkopf", vorname="Anne-Kathrin", rufname_hund="Rex",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        ziel = self._pfad("doppelname.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, ziel)
        text = _text(ziel)
        for teil in ("Müller-", "Lüdenscheidt-", "Großkopf"):
            self.assertIn(teil, text)

    def test_bindestrich_bleibt_bei_mehrfachem_umbruch_stehen(self):
        """Funktionstest 02.01.2027: Im Ausdruck stand „AnnaLena“, weil Tabellen den Umbruch mehrmals berechnen."""
        for text in ("Max &amp; Anna-Lena", "<b>Hund:</b> Anna-Lena", "Anna-Lena"):
            for breite in range(20, 130, 3):
                absatz = pdf_export.Paragraph(text, pdf_export._TEXT)
                for _ in range(3):
                    absatz.wrap(breite, 1000)
                    with self.subTest(text=text, breite=breite):
                        self.assertIn("Anna-Lena", self._zeichen(absatz))

    def test_langer_namensteil_nach_dem_bindestrich_bleibt_in_der_spalte(self):
        """Funktionstest 02.01.2027: „Mini-Schokoladenkeks“ ragte in die Nachbarspalte."""
        for text in ("Mini-Schokoladenkeks", "<b>Hund:</b> Mini-Schokoladenkeks", "Schokoladenkeks-Mini &amp; Rex"):
            for breite in range(35, 130, 3):
                absatz = pdf_export.Paragraph(text, pdf_export._TEXT)
                for anlauf in (breite, 500, breite):
                    absatz.wrap(anlauf, 1000)
                rest = min(z[0] if absatz.blPara.kind == 0 else z.extraSpace for z in absatz.blPara.lines)
                with self.subTest(text=text, breite=breite):
                    self.assertGreaterEqual(rest, -0.01)
                    self.assertIn("Schokoladenkeks", self._zeichen(absatz))

    @staticmethod
    def _zeichen(absatz) -> str:
        """Alle gedruckten Zeichen eines umbrochenen Absatzes ohne Leerzeichen."""
        zeilen = absatz.blPara.lines
        teile = [w for z in zeilen for w in z[1]] if absatz.blPara.kind == 0 else [w.text for z in zeilen for w in z.words]
        return "".join("".join(teile).split())

    def test_etikett_pruefungsfeld_bleibt_einzeilig(self):
        """Nachtest 2 (N5): Das Etikett zeigt die Prüfung wie überall („Behältnisse LK 3“) -
        jede Bezeichnung muss bei fester Zeilenhöhe in eine Zeile passen."""
        from reportlab.platypus import Paragraph

        from db import ALLE_PRUEFUNGEN

        breite = pdf_export._ETIKETT_SPALTEN[1] - 12
        for p in ALLE_PRUEFUNGEN:
            text = pdf_export._etikett_art_lk_text({"art": p.art, "stufe": p.stufe, "disziplin": p.disziplin})
            self.assertEqual(text, p.bezeichnung)
            _b, hoehe = Paragraph(text, pdf_export._ETIKETT_TEXT).wrap(breite, 1000)
            self.assertLessEqual(hoehe, pdf_export._ETIKETT_TEXT.leading + 0.01, text)

    def test_etikett_vereinsname_wird_hoechstens_zweizeilig(self):
        """A6-Prüfung (Marco 01.11.2026): der austragende Verein links oben im Etikett wird
        verkleinert, bis er in zwei Zeilen passt (Mindestgröße 6,5 pt); kurze Namen bleiben
        bei 8,5 pt."""
        from reportlab.platypus import Paragraph

        breite = pdf_export._ETIKETT_SPALTEN[0] - 12
        self.assertEqual(pdf_export._etikett_verein_stil("SGV Köppern e.V.").fontSize, 8.5)
        lang = "SV Musterstadt-Nord Hundesport e. V."
        _b, hoehe = Paragraph(lang, pdf_export._ETIKETT_TEXT).wrap(breite, 1000)
        self.assertGreater(hoehe, 2 * pdf_export._ETIKETT_TEXT.leading)  # bei 8,5 pt dreizeilig
        stil = pdf_export._etikett_verein_stil(lang)
        self.assertLess(stil.fontSize, 8.5)
        self.assertGreaterEqual(stil.fontSize, 6.5)
        _b, hoehe = Paragraph(lang, stil).wrap(breite, 1000)
        self.assertLessEqual(hoehe, 2 * stil.leading + 0.01)
        sehr_lang = "Verein für Schutz- und Gebrauchshunde Oberschleißheim und Umgebung e. V."
        self.assertEqual(pdf_export._etikett_verein_stil(sehr_lang).fontSize, 6.5)

        # Die Etiketten-PDF nutzt den Stil auch wirklich.
        set_veranstaltung(self.conn, verein=lang, datum="2026-09-19")
        add_teilnehmer(self.conn, NeuerTeilnehmer(nachname="Test", vorname="A", rufname_hund="Rex",
                                                  art="DK", stufe=1, startnummer=1))
        ziel = self._pfad("etikett_verein.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, ziel)
        groessen = []

        def merken(text, _cm, tm, _font, groesse):
            if "Musterstadt" in text or "Hundesport" in text:
                groessen.append(round(groesse * tm[0], 1))

        PdfReader(ziel).pages[0].extract_text(visitor_text=merken)
        self.assertTrue(groessen)
        self.assertTrue(all(g == stil.fontSize for g in groessen), groessen)

    def test_alle_pdfs_maskieren_markup_in_allen_feldern(self):
        """Sicherheitsprüfung 03.10.2026, S-4 (Codex-Nachweis): reportlab-Markup in
        Vereins-, Richter- oder Teilnehmerdaten (z. B. aus einer fremden Termin-Datei) darf
        weder ein lokales Bild einbetten noch den Export abbrechen - für JEDES PDF."""
        import dataclasses

        from pypdf import PdfReader

        import struct
        import zlib

        def _chunk(art: bytes, daten: bytes) -> bytes:
            return struct.pack(">I", len(daten)) + art + daten + struct.pack(">I", zlib.crc32(art + daten))

        # Gültiges 1x1-PNG (Desktop-Prüfung 14.10.2026).
        bild = os.path.join(self.tmpdir, "marker.png")
        with open(bild, "wb") as datei:
            datei.write(b"\x89PNG\r\n\x1a\n"
                        + _chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
                        + _chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00\xff"))
                        + _chunk(b"IEND", b""))
        from reportlab.lib.utils import ImageReader
        self.assertEqual(ImageReader(bild).getSize(), (1, 1))
        markup = f'<img src="{bild}" width="5" height="5"/>&<font color="kaputt">X</font>'
        textfelder = ["verein", "ort", "vereins_nr", "pruefungsnummer", "pruefungsleiter",
                      "verband", "meldestelle"] + [f"wertungsrichter_{i}" for i in range(1, 6)]
        # set_veranstaltung begrenzt die Länge der Felder (Sicherheitskorrektur I-5); die langen
        # Markup-Werte kommen wie aus einer fremden Termin-Datei direkt in die Datenbank.
        set_veranstaltung(self.conn, datum="2026-09-19",
                          angebotene_pruefungen="DK1,ED1-Trümmerfeld",
                          **{feld: "x" for feld in textfelder})
        for feld in textfelder:
            self.conn.execute(f"UPDATE veranstaltung SET {feld} = ?", (f"{feld} {markup}",))
        self.conn.commit()
        felder = {f.name for f in dataclasses.fields(NeuerTeilnehmer)}
        text_werte = {f: f"{f} {markup}" for f in felder if f in (
            "nachname", "vorname", "rufname_hund", "verein", "zwingername", "rasse", "chip_nr",
            "strasse", "ort", "verband", "mitgliedsnummer", "email", "telefon", "gegenstand_1",
            "halter_vorname", "halter_nachname", "halter_ort", "halter_mitgliedsverein")}
        # add_teilnehmer begrenzt die Länge der Felder (Sicherheitskorrektur I-5); die langen Markup-Werte
        # kommen deshalb wie aus einer fremden Termin-Datei direkt in die Datenbank.
        kurz = {f: "x" for f in text_werte}
        ed = add_teilnehmer(self.conn, NeuerTeilnehmer(
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1, **kurz))
        dk = add_teilnehmer(self.conn, NeuerTeilnehmer(
            art="DK", stufe=1, startnummer=2, **kurz))
        for feld, wert in text_werte.items():
            self.conn.execute(f"UPDATE teilnehmer SET {feld} = ?", (wert,))
        self.conn.commit()
        eintragen_ergebnis(self.conn, ed, "Trümmerfeld", 50, 30)
        richter = add_zeitplan_richter(self.conn, f"Richterin {markup}")
        add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pause(self.conn, richter, 15, f"Pause {markup}")
        # Desktop-Prüfung 14.10.2026: weitere Felder, direkt in der Datenbank gesetzt.
        self.conn.execute("PRAGMA ignore_check_constraints = ON")
        self.conn.execute("UPDATE veranstaltung SET datum = ?, pruefungsgebuehr_ed = ?, pruefungsgebuehr_dk = ?",
                          (f"datum {markup}", f"12,00 {markup}", f"15,00 {markup}"))
        self.conn.execute("UPDATE teilnehmer SET tollwutimpfung_bis = ?, gegenstand_1_disziplin = ?",
                          (f"impfung {markup}", f"zuordnung {markup}"))
        self.conn.execute("UPDATE zeitplan_eintrag SET disziplin = ? WHERE typ = 'pruefung'",
                          (f"Trümmerfeld {markup}",))
        self.conn.commit()
        self.conn.execute("PRAGMA ignore_check_constraints = OFF")

        ausgaben = {
            "ergebnisliste": lambda p: pdf_export.erstelle_ergebnisliste_pdf(self.conn, p),
            "etiketten": lambda p: pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, p),
            "leere_liste": lambda p: pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, p),
            "statistik": lambda p: pdf_export.erstelle_statistik_pdf(self.conn, p),
            "uebersicht": lambda p: pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, p),
            "chipliste": lambda p: pdf_export.erstelle_chipnummernliste_pdf(self.conn, p),
            "richterbedarf": lambda p: pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, p),
            "zeitplan": lambda p: pdf_export.erstelle_zeitplan_pdf(self.conn, p),
            "anmeldeformular": lambda p: pdf_export.erstelle_anmeldeformular_pdf(self.conn, p),
            "bogen_ed": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(self.conn, ed, p),
            "bogen_dk": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(self.conn, dk, p),
            "alle_boegen": lambda p: pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, p),
        }
        for name, erzeugen in ausgaben.items():
            with self.subTest(pdf=name):
                ziel = self._pfad(f"markup_{name}.pdf")
                erzeugen(ziel)
                bilder = [b for seite in PdfReader(ziel).pages for b in seite.images]
                self.assertEqual(bilder, [], f"{name}: eingebettetes Bild aus Markup")
        # Die maskierten Werte erscheinen als lesbarer Text (z. B. Gebühr und Impfdatum).
        uebersicht = _text(self._pfad("markup_uebersicht.pdf"))
        self.assertIn("12,00", uebersicht)
        self.assertIn("kaputt", uebersicht)
        # Auch Prüfungsangaben des Teilnehmers (nur Exporte ohne Nachschlagen in festen Tabellen).
        self.conn.execute("PRAGMA ignore_check_constraints = ON")
        self.conn.execute("UPDATE teilnehmer SET disziplin = ? WHERE id = ?", (f"Trümmerfeld {markup}", ed))
        self.conn.commit()
        self.conn.execute("PRAGMA ignore_check_constraints = OFF")
        for name in ("leere_liste", "uebersicht"):
            with self.subTest(pdf=f"{name} mit disziplin"):
                ziel = self._pfad(f"markup_disziplin_{name}.pdf")
                ausgaben[name](ziel)
                self.assertEqual([b for seite in PdfReader(ziel).pages for b in seite.images], [])

    def _anwesend_und_fehlend(self):
        """Nutzerwunsch 02.10.2026: ein anwesender und ein als "keine Teilnahme"
        markierter Teilnehmer, beide mit Ergebnis."""
        da = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Anwesendmann", vorname="Anna", rufname_hund="Rex", chip_nr="111",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1,
        ))
        fehlt = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Fehltmann", vorname="Bernd", rufname_hund="Bello", chip_nr="222",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=2,
        ))
        eintragen_ergebnis(self.conn, da, "Trümmerfeld", suche=50, anzeige=35)
        eintragen_ergebnis(self.conn, fehlt, "Trümmerfeld", suche=55, anzeige=38)
        setze_keine_teilnahme(self.conn, fehlt, True)

    def test_keine_teilnahme_fehlt_in_nachgelagerten_pdfs(self):
        self._anwesend_und_fehlend()
        exporte = {
            "ergebnisliste": pdf_export.erstelle_ergebnisliste_pdf,
            "etiketten": pdf_export.erstelle_ergebnisliste_etiketten_pdf,
            "leere_ergebnisliste": pdf_export.erstelle_leere_ergebnisliste_pdf,
            "chipliste": pdf_export.erstelle_chipnummernliste_pdf,
            "bewertungsboegen": pdf_export.erstelle_alle_bewertungsboegen_pdf,
        }
        for name, funktion in exporte.items():
            with self.subTest(name):
                pfad = self._pfad(f"{name}.pdf")
                funktion(self.conn, pfad)
                text = _text(pfad)
                self.assertIn("Anwesendmann", text)
                self.assertNotIn("Fehltmann", text)
        self.assertIn("von 1", _text(self._pfad("ergebnisliste.pdf")))

    def test_keine_teilnahme_bleibt_in_pruefungsleitung_uebersicht_mit_vermerk(self):
        self._anwesend_und_fehlend()
        pfad = self._pfad("uebersicht.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Anwesendmann", text)
        self.assertIn("Fehltmann", text)
        self.assertEqual(text.count("keine Teilnahme"), 1)

    def test_bewertungsbogen_ed_enthaelt_stammdaten_und_punktzahl(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1,
            verein="SGV Köppern e.V.",
            gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Trümmerfeld",
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38)

        pfad = self._pfad("bogen_ed.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)

        self.assertIn("ED - LK 1", text)
        self.assertIn("Holst, Katrin", text)
        self.assertIn("Schlüsselbund", text)
        self.assertIn("58", text)  # Suchleistung
        self.assertIn("38", text)  # Anzeigeleistung
        self.assertIn("96", text)  # Gesamtpunktzahl (58+38)
        # ED LK 1 hat laut Original-Vorlage KEINEN Verleitungs-Hinweis
        self.assertNotIn("Spielzeugverleitung", text)
        # Fußzeile: Datum als TT.MM.JJJJ (Marcos Wunsch 22.09.).
        self.assertIn("Datum: 19.09.2026", text)

    def test_bewertungsbogen_mit_reportlab_sonderzeichen_in_freitext_bricht_nicht_ab(self):
        # QS-Fund (19./20.09.): Paragraph() aus reportlab parst seinen Text als kleine
        # Mini-Auszeichnungssprache (<b>, <i>, <br/> ...). Freitextfelder wie Zwingername,
        # Rufname, Verein oder Gegenstand sind aber ganz normaler, von Nutzern frei
        # eingegebener Text - enthält so ein Feld z.B. ein einzelnes "<" oder einen nicht
        # als Markup gemeinten Tag-Namen, ließ das den PDF-Export vorher mit einem
        # ValueError abstürzen (siehe _p_wert() in pdf_export.py). Dieser Test reproduziert
        # genau das und prüft zusätzlich, dass die Sonderzeichen unverändert (nicht als
        # könnte man aus vom Nutzer eingegebenem "&" ein sichtbares "&amp;" auf dem PDF
        # machen) im extrahierten PDF-Text erscheinen.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster & Sohn", vorname="<b>Max</wrongtag", rufname_hund="Rex</br>",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1,
            verein="H&K Sportverein", zwingername="vom Wald <i>Sued",
            gegenstand_1="Schlüssel <b>bund", gegenstand_1_disziplin="Trümmerfeld",
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38)

        pfad = self._pfad("bogen_sonderzeichen.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)  # darf nicht werfen
        text = _text(pfad)
        self.assertIn("Muster & Sohn", text)
        self.assertIn("vom Wald <i>Sued", text)
        self.assertIn("Schlüssel <b>bund", " ".join(text.split()))  # Gegenstand steht in schmaler Spalte, darf umbrechen
        self.assertNotIn("&amp;", text)
        self.assertNotIn("&lt;", text)

        # Die Sammel-PDF darf durch EINEN betroffenen Teilnehmer nicht komplett blockiert
        # werden (vorher: ein einziger "kaputter" Teilnehmer verhinderte den Export für alle).
        sammel_pfad = self._pfad("alle_sonderzeichen.pdf")
        anzahl = pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, sammel_pfad)
        self.assertEqual(anzahl, 1)

    def test_ergebnisliste_etiketten_und_zeitplan_mit_sonderzeichen_brechen_nicht_ab(self):
        # Dieselbe Sonderzeichen-Absicherung wie im obigen Test, aber für die drei weiteren
        # Stellen, an denen Freitext (Name, Verein, Rufname, Pausenbezeichnung) OHNE Umweg
        # über _wert() direkt in einen Paragraph eingebaut wurde (name_info bei den
        # Etiketten, "namen" der noch ausstehenden Teilnehmer in der Ergebnisliste, sowie
        # eine frei benannte Zeitplan-Pause).
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster & Sohn", vorname="<i>Max", rufname_hund="Rex<br/>",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1,
            verein="H&K Sportverein",
        ))
        # Bewusst OHNE Ergebnis -> landet in der "noch ausstehend"-Liste der Ergebnisliste.

        pdf_export.erstelle_ergebnisliste_pdf(self.conn, self._pfad("ergebnisliste_sz.pdf"))
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, self._pfad("etiketten_sz.pdf"))

        richter_id = add_zeitplan_richter(self.conn, "Richter A")
        add_zeitplan_pause(self.conn, richter_id, bezeichnung="Mittagspause <b>&amp;", dauer_minuten=30)
        pdf_export.erstelle_zeitplan_pdf(self.conn, self._pfad("zeitplan_sz.pdf"))  # darf nicht werfen

    def test_zeitplan_nennt_die_fortsetzung_nach_der_pause(self):
        """Marco 25.12.2026: Eine feste Pause unterbricht den Block zwischen zwei Teams."""
        from db import add_zeitplan_pause_bei_allen

        for i in range(4):
            add_teilnehmer(self.conn, NeuerTeilnehmer(nachname=f"Team{i}", vorname="T", rufname_hund="H", art="ED",
                                                      stufe=1, disziplin="Trümmerfeld", startnummer=i + 1))
        richter_id = add_zeitplan_richter(self.conn, "Richter A")
        add_zeitplan_pruefungsblock(self.conn, richter_id, "ED", 1, "Trümmerfeld", 20)
        add_zeitplan_pause_bei_allen(self.conn, "09:40", 30, "Mittagspause", fest=True)
        pdf_export.erstelle_zeitplan_pdf(self.conn, self._pfad("zeitplan_teil.pdf"))
        text = _text(self._pfad("zeitplan_teil.pdf"))
        self.assertEqual(text.count("Fortsetzung nach der Pause"), 1)
        self.assertLess(text.index("Mittagspause"), text.index("Fortsetzung"))
        self.assertLess(text.index("Team1"), text.index("Mittagspause"))
        self.assertLess(text.index("Fortsetzung"), text.index("Team2"))

    def test_bewertungsbogen_ed_ohne_gegenstand_zuordnung_zeigt_platzhalter(self):
        # Ohne explizite Zuordnung ("frei", der Default) erscheint der Gegenstand NICHT auf
        # dem Bogen - es gibt bewusst keine automatische Zuordnung mehr nach Position.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1,
            gegenstand_1="Schlüsselbund",  # keine gegenstand_1_disziplin gesetzt -> frei
        ))
        pfad = self._pfad("bogen_ed_frei.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)
        self.assertNotIn("Schlüsselbund", text)
        self.assertIn("Zu suchender Gegenstand:", text)

    def test_bewertungsbogen_dk_gegenstand_zuordnung_frei_waehlbar(self):
        # Gegenstand 2 wird der Trümmerfeld-Disziplin zugeordnet (nicht Position 1) und
        # Gegenstand 3 bleibt "frei" - beides muss sich korrekt in der PDF niederschlagen:
        # Gegenstand 2 erscheint auf der Trümmerfeld-Seite, Gegenstand 3 auf keiner
        # Disziplin-Seite und ohne Disziplin-Zusatz in der Kopf-Auflistung.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Musterfrau", vorname="Erika", rufname_hund="Bella",
            art="DK", stufe=1, startnummer=2, verein="RHV Musterstadt",
            gegenstand_1="Holzklotz", gegenstand_1_disziplin="Flächensuche",
            gegenstand_2="Lederhandschuh", gegenstand_2_disziplin="Trümmerfeld",
            gegenstand_3="Kunststoffdose",  # frei
        ))
        pfad = self._pfad("bogen_dk_zuordnung.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)

        self.assertIn("1. zu suchender Gegenstand: Holzklotz (Flächensuche)", text)
        self.assertIn("2. zu suchender Gegenstand: Lederhandschuh (Trümmerfeld)", text)
        self.assertIn("3. zu suchender Gegenstand: Kunststoffdose", text)
        # Kein Disziplin-Zusatz für den freien Gegenstand 3
        self.assertNotIn("Kunststoffdose (", text)
        # "Lederhandschuh" erscheint als Zu-suchender-Gegenstand auf der Trümmerfeld-Seite
        self.assertIn("Zu suchender Gegenstand: Lederhandschuh", " ".join(text.split()))
        self.assertIn("Zu suchender Gegenstand: Holzklotz", " ".join(text.split()))

    def test_bewertungsbogen_dk_lk3_verleitungen_und_behaeltnis_positionen(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Musterfrau", vorname="Erika", rufname_hund="Bella",
            art="DK", stufe=3, startnummer=2, verein="RHV Musterstadt",
            gegenstand_1="Holzklotz", gegenstand_2="Lederhandschuh", gegenstand_3="Kunststoffdose",
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=55, anzeige=35)
        eintragen_ergebnis(self.conn, tid, "Flächensuche", suche=52, anzeige=33)
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=50, anzeige=32)

        pfad = self._pfad("bogen_dk.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)

        self.assertIn("LK 3", text)
        self.assertIn("drei Suchgegenstände", text)
        # LK3-spezifische Verleitungs-Hinweise aus den Original-Vorlagen
        self.assertIn("5 Futterverleitungen", text)
        self.assertIn("1 Material-/baugleicher Gegenstand", text)
        # LK3 Behältnisstrecke hat 10 gezeichnete, nummerierte Behälter (LK1: 6, LK2: 8, LK3: 10)
        self.assertIn("1 2 3 4 5 6 7 8 9 10", " ".join(text.split()))
        # Gesamtpunktzahl (90+85+82=257) und Prädikat "G" (240-269 -> Gut)
        self.assertIn("257", text)
        self.assertIn("(G)", text)

    def test_bewertungsbogen_verleitungen_nach_po_datum(self):
        """PO6: bis 31.12.2026 die Hinweise der alten Vorlagen, ab 01.01.2027 der Wortlaut der neuen PO."""
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Musterfrau", vorname="Erika", rufname_hund="Bella", art="DK", stufe=3, startnummer=2))
        for datum, neu in (("2026-12-31", False), ("2027-01-01", True)):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
                pfad = self._pfad(f"bogen_verleitung_{datum}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                text = " ".join(_text(pfad).split())
                if neu:
                    self.assertNotIn("Futterverleitung", text)
                    self.assertNotIn("Material-/baugleicher", text)
                    self.assertEqual(text.count("drei materialähnliche Gegenstände zur Differenzierung"), 3)
                    self.assertIn("(5 Spielzeug und 5 Ausbildungsgegenstände)", text)
                    self.assertIn("(5 Spielzeuge und 5 Ausbildungsgegenstände)", text)
                    self.assertIn("die sich in drei Behältnissen befinden", text)
                    self.assertIn("4 verschiedene Verleitungen", text)
                    self.assertIn("die Verleitungsbehältnisse werden variabel in der Behältnisstrecke positioniert",
                                  text)
                    # Trümmerfeld vollständig, Behältnisstrecke gekürzt (VERLEITUNGEN_2027_PDF, Marco 15.12.2026).
                    self.assertIn("welches Versteck durch den Hundeführer anzufassen ist", text)
                    self.assertIn("Eigengeruchsverleitung (ca. 5 Sek.)", text)
                    self.assertNotIn("welches Behältnis anzufassen ist", text)
                else:
                    self.assertIn("5 Futterverleitungen", text)
                    self.assertIn("2 Futterverleitungen", text)
                    self.assertNotIn("materialähnlich", text)
        # Ohne lesbares Datum gilt die alte PO.
        self.conn.execute("UPDATE veranstaltung SET datum = ?", ("kein Datum",))
        self.conn.commit()
        pfad = self._pfad("bogen_verleitung_ohne_datum.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("5 Futterverleitungen", text)
        self.assertNotIn("materialähnlich", text)

    def test_bewertungsbogen_dk_nicht_bestanden_zeigt_trotzdem_summe(self):
        # Regressionsfall aus der Fehlerkorrektur: eine Disziplin unter 70 Punkten trotz
        # hoher Summe - der Bogen soll die Summe weiterhin zeigen (Prädikat wird nicht
        # extra als "nicht Bestanden" ausgeschrieben, das steht in der Ergebnisliste).
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Vogel", vorname="Nils", rufname_hund="Rex",
            art="DK", stufe=1, startnummer=3,
        ))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=60, anzeige=40)
        eintragen_ergebnis(self.conn, tid, "Flächensuche", suche=60, anzeige=40)
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=35, anzeige=34)  # 69 < 70

        pfad = self._pfad("bogen_dk_nb.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)
        self.assertIn("269", text)  # Summe wird trotzdem angezeigt

    def test_bewertungsbogen_ohne_ergebnis_bleibt_leer_ohne_fehler(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Jonas", rufname_hund="Bello",
            art="ED", stufe=2, disziplin="Behältnisstrecke", startnummer=4,
        ))
        pfad = self._pfad("bogen_leer.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Muster, Jonas", text)
        # LK2 Behältnisstrecke hat 8 gezeichnete Behälter
        self.assertIn("1 2 3 4 5 6 7 8 Gegenstand:", " ".join(text.split()))

    # Neue Vorlagen (pdf/, 24.09.): lange Namen reizen den Platz aus - die festen
    # Seitenumfänge müssen auch dann halten. Die Werte sind die realistischen Grenzfälle,
    # mit denen die Verifikation (24.09.) DK-Seite 2 vor dem Fix auf eine 3. Seite schob.
    _LANGE_NAMEN = dict(
        nachname="Musterin-Beispielhauser-Probenbergerin", vorname="Sabine-Charlotte", rufname_hund="Freda",
        zwingername="Crazy Cooper of the Silver Highland Moor",
        verein="Hundesportverein Musterstadt-Nord e.V.",
    )

    def test_bewertungsbogen_dk_hat_immer_genau_zwei_seiten(self):
        # Seitenaufteilung wie in der Vorlage: Seite 1 = Stammdaten + Trümmerfeld +
        # Fußzeile, Seite 2 = Kopfzeile "LK x HF/Hund" + Fläche + Behältnis + Gesamt.
        # PO6: auch mit den längeren Verleitungs-Hinweisen der neuen PO (Datum ab 01.01.2027).
        for datum, stufe in [(d, s) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)]:
            with self.subTest(datum=datum, stufe=stufe):
                set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
                startnummer = stufe + (10 if datum.startswith("2027") else 0)
                tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                    **self._LANGE_NAMEN, art="DK", stufe=stufe, startnummer=startnummer,
                    gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Trümmerfeld",
                    gegenstand_2="Futterbeutel mit Reißverschluss, blau gestreift",
                    gegenstand_2_disziplin="Flächensuche",
                    gegenstand_3="Dose", gegenstand_3_disziplin="Behältnisstrecke",
                ))
                for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                    eintragen_ergebnis(self.conn, tid, disziplin, suche=55, anzeige=36)
                pfad = self._pfad(f"bogen_dk_seiten_{startnummer}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                seiten = [s.extract_text() for s in PdfReader(pfad).pages]

                self.assertEqual(len(seiten), 2)
                self.assertIn("Bewertung Trümmerfeld", seiten[0])
                self.assertIn("austragender Verein", seiten[0])
                self.assertNotIn("Bewertung Flächensuche", seiten[0])
                self.assertIn(f"LK {stufe}", seiten[1])
                self.assertIn("Musterin-Beispielhauser-Probenbergerin", seiten[1])
                self.assertIn("Bewertung Flächensuche", seiten[1])
                self.assertIn("Bewertung Behältnisstrecke", seiten[1])
                self.assertIn("von 300 P", seiten[1])
                # Punkte-Band-Tabelle nur noch 2x (unter Trümmerfeld und Behältnis)
                self.assertEqual("".join(seiten).count("von 100 P"), 2)

    def test_bewertungsbogen_dk_bleibt_mit_abbruch_und_dq_zweiseitig(self):
        """Funktionstest 02.01.2027: Ein langer Grund im Feld GESAMT schob die Notentabelle auf eine dritte Seite."""
        extrem = {**self._LANGE_NAMEN, "zwingername": "Crazy Cooper of the Silver Highland Moor " * 4, "rufname_hund": "Anna-Lena " * 9,
                  "nachname": "Musterin-Beispielhauser " * 4, "vorname": "Sabine-Charlotte " * 5,
                  "verein": "Hundesportverein Musterstadt-Nord e.V. " * 5}
        notiz = "Hund sucht sehr ausdauernd, Anzeige deutlich und sicher. " * 8
        nummer = 0
        for datum, stufe, namen in [(d, s, n) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)
                                    for n in (self._LANGE_NAMEN, extrem)]:
            set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
            for grund, dq in (("verletzung_hf", False), ("ungehorsam", False), ("sozialvertraeglichkeit", True), ("fehlverhalten_hf", True)):
                nummer += 1
                tid = add_teilnehmer(self.conn, NeuerTeilnehmer(**namen, art="DK", stufe=stufe, startnummer=nummer))
                for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                    eintragen_ergebnis(self.conn, tid, disziplin, suche=50, anzeige=35)
                    if namen is extrem:
                        setze_notiz(self.conn, tid, disziplin, notiz)
                setze_ergebnis_status(self.conn, tid, dq, not dq, **{"dq_grund" if dq else "abbruch_grund": grund})
                pfad = self._pfad(f"bogen_dk_status_{nummer}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                seiten = [s.extract_text() for s in PdfReader(pfad).pages]
                with self.subTest(datum=datum, stufe=stufe, grund=grund, extrem=namen is extrem):
                    self.assertEqual(len(seiten), 2)
                    self.assertIn("austragender Verein", seiten[0])
                    self.assertIn("von 300 P", seiten[1])
                    self.assertIn("(DISQ)" if dq else "(ABBR)", seiten[1])

    # --- Dreikampf LK 1: ein Suchgegenstand für alle drei Disziplinen (Frage 80/81, 24.12.2026) ---

    def _dk(self, stufe=1, **extra):
        felder = dict(nachname="Muster", vorname="Anna", rufname_hund="Rex", art="DK", stufe=stufe, startnummer=7)
        return add_teilnehmer(self.conn, NeuerTeilnehmer(**(felder | extra)))

    def _bogen_seiten(self, tid, **kw):
        pfad = self._pfad("bogen_lk1.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad, **kw)
        return [" ".join(s.extract_text().split()) for s in PdfReader(pfad).pages]

    def test_dk_lk1_ein_gegenstand_steht_bei_allen_disziplinen(self):
        faelle = {
            "frei": dict(gegenstand_1="Lederball"),
            "einer Disziplin zugeordnet": dict(gegenstand_2="Lederball", gegenstand_2_disziplin="Flächensuche"),
            "dreimal derselbe": dict(gegenstand_1="Lederball", gegenstand_1_disziplin="Trümmerfeld",
                                     gegenstand_2="lederball ", gegenstand_3="Lederball"),
        }
        for datum in ("2026-12-31", "2027-01-01"):  # beide Prüfungsordnungen: LK 1 ein Suchgegenstand
            set_veranstaltung(self.conn, verein="HSV Musterstadt", datum=datum)
            for nr, (name, gegenstaende) in enumerate(faelle.items(), start=int(datum[3]) * 10):
                with self.subTest(datum=datum, fall=name):
                    tid = self._dk(startnummer=nr, **gegenstaende)
                    seiten = self._bogen_seiten(tid)
                    self.assertEqual(len(seiten), 2)
                    self.assertEqual(seiten[0].count("zu suchender Gegenstand:"), 1)  # eine Zeile statt drei
                    self.assertIn("1. zu suchender Gegenstand: Lederball Bewertung", seiten[0])
                    self.assertIn("Zu suchender Gegenstand: Lederball", seiten[0].split("Bewertung Trümmerfeld")[1])
                    flaeche, behaeltnis = seiten[1].split("Bewertung Behältnisstrecke")
                    self.assertIn("Zu suchender Gegenstand: Lederball", flaeche)
                    self.assertIn("Gegenstand: Lederball Kammer-Nr.: .......", behaeltnis)
                    einzeln = self._bogen_seiten(tid, je_disziplin=True)
                    self.assertEqual([s.count("Lederball") for s in einzeln], [2, 2, 2])

    def test_dk_lk1_ohne_gegenstand_eine_leere_zeile(self):
        seiten = self._bogen_seiten(self._dk())
        self.assertEqual(seiten[0].count("zu suchender Gegenstand:"), 1)
        self.assertIn("Zu suchender Gegenstand: .....................", seiten[1])
        self.assertIn("Gegenstand: ..................... Kammer-Nr.: .......", seiten[1])

    def test_dk_mehrere_gegenstaende_und_lk2_bleiben_unveraendert(self):
        for nr, extra in enumerate((dict(gegenstand_1="Ball", gegenstand_2="Seil"),
                                    dict(stufe=2, gegenstand_1="Ball"),
                                    dict(stufe=3, gegenstand_1="Ball")), start=1):
            with self.subTest(extra=extra):
                seiten = self._bogen_seiten(self._dk(startnummer=nr, **extra))
                self.assertEqual(seiten[0].count("zu suchender Gegenstand:"), 3)
                self.assertIn("1. zu suchender Gegenstand: Ball", seiten[0])
                self.assertNotIn("Ball", seiten[0].split("Bewertung Trümmerfeld")[1])
                self.assertNotIn("Ball", seiten[1])

    def test_behaeltnisstrecke_zugeordneter_gegenstand_neben_der_kammer(self):
        """Marco 25.12.2026: immer vordrucken, nicht nur im Dreikampf LK 1; ohne Zuordnung bleibt die Zeile leer."""
        leer = "Gegenstand: ..................... Kammer-Nr.: ......."
        nr = 0
        for datum in ("2026-12-31", "2027-01-01"):
            set_veranstaltung(self.conn, verein="HSV Musterstadt", datum=datum)
            for art, stufe in (("ED", 1), ("ED", 2), ("ED", 3), ("DK", 2), ("DK", 3)):
                for text in ("Lederball", "Handschuh aus grobem Leder, braun", "W" * 200, "Langer Gegenstand aus Holz & Leder mit Schnur <rot>, " * 3, None):
                    with self.subTest(datum=datum, art=art, stufe=stufe, text=text):
                        nr += 1
                        zuordnung = dict(gegenstand_1="Seil", gegenstand_1_disziplin="Trümmerfeld") if art == "DK" else {}
                        zuordnung["gegenstand_2"] = text or "Dose"
                        zuordnung["gegenstand_2_disziplin"] = "Behältnisstrecke" if text else None
                        tid = self._dk(startnummer=nr, art=art, stufe=stufe,
                                       disziplin="Behältnisstrecke" if art == "ED" else None, **zuordnung)
                        ausgaben = [self._bogen_seiten(tid)] + ([self._bogen_seiten(tid, je_disziplin=True)] * (art == "DK"))
                        self.assertEqual([len(s) for s in ausgaben], [1] if art == "ED" else [2, 3])
                        for seiten in ausgaben:
                            block = seiten[-1].split("Bewertung Behältnisstrecke")[1]
                            if text and len(text) < 40:
                                self.assertIn(f"Gegenstand: {text} Kammer-Nr.: .......", block)
                            elif text:
                                self.assertRegex(block, r"Gegenstand: (W{10}|Langer Gegenstand aus Holz).*… Kammer-Nr\.: \.{7}")
                                # Marco 29.12.2026: Gekürzt wird nur, was oben ganz steht (beim Umbrechen entstehen Leerzeichen).
                                oben = "".join(seiten[0].split("Bewertung ")[0].split())
                                self.assertIn("zusuchenderGegenstand:" + "".join(text.split()), oben)
                            else:
                                self.assertIn(leer, block)

    def test_ed_behaeltnis_mit_allem_lang_bleibt_eine_seite(self):
        """Die Zeile mit dem ganzen Gegenstand steht nur da, wenn er unten gekürzt ist, und kostet nie eine zweite Seite."""
        lang = "Langer Gegenstand aus Holz & Leder mit Schnur, " * 4
        for nr, (datum, stufe) in enumerate(((d, s) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)), start=1):
            for i, (text, oben) in enumerate((("Ball", False), (lang, True))):
                with self.subTest(datum=datum, stufe=stufe, text=text[:10]):
                    set_veranstaltung(self.conn, verein="HSV Musterstadt", datum=datum)
                    tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                        **self._LANGE_NAMEN, art="ED", stufe=stufe, disziplin="Behältnisstrecke", startnummer=nr * 2 + i,
                        gegenstand_1=text.strip(), gegenstand_1_disziplin="Behältnisstrecke"))
                    eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=50, anzeige=35)
                    self.conn.execute("UPDATE ergebnisse SET notiz_behaeltnis = ? WHERE teilnehmer_id = ?", ("Notiz " * 60, tid))
                    self.conn.commit()
                    seiten = self._bogen_seiten(tid)
                    self.assertEqual(len(seiten), 1)
                    self.assertEqual("zu suchender Gegenstand:" in seiten[0], oben)

    def test_ed_behaeltnis_ganzer_gegenstand_oben_genau_wenn_unten_gekuerzt(self):
        """Wie viel unten passt, hängt auch von der Kammer-Nr. ab (Punkte sind breiter als eine Ziffer)."""
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2027-01-02")
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Muster", vorname="Anna", rufname_hund="Rex", art="ED", stufe=2, disziplin="Behältnisstrecke",
            startnummer=1, gegenstand_1="Ball", gegenstand_1_disziplin="Behältnisstrecke"))
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=50, anzeige=35)
        gekuerzt_ab = {}
        for kammer in (None, 1):
            self.conn.execute("UPDATE ergebnisse SET kammer_behaeltnis = ? WHERE teilnehmer_id = ?", (kammer, tid))
            for laenge in range(28, 50):
                with self.subTest(kammer=kammer, laenge=laenge):
                    self.conn.execute("UPDATE teilnehmer SET gegenstand_1 = ? WHERE id = ?", ("n" * laenge, tid))
                    self.conn.commit()
                    seite, = self._bogen_seiten(tid)
                    gekuerzt = "…" in seite
                    self.assertEqual("zu suchender Gegenstand:" in seite, gekuerzt)
                    if gekuerzt:
                        gekuerzt_ab.setdefault(kammer, laenge)
        self.assertLess(gekuerzt_ab[None], gekuerzt_ab[1])  # sonst prüft der Test die Grenze nicht

    def test_dk_lk1_langer_gegenstand_bleibt_bei_zwei_seiten(self):
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2027-01-02")
        for nr, text in enumerate(("Futterbeutel mit Reißverschluss " * 6, "W" * 100), start=1):
            with self.subTest(text=text[:10]):
                tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                    **self._LANGE_NAMEN, art="DK", stufe=1, startnummer=nr, gegenstand_1=text.strip()))
                seiten = self._bogen_seiten(tid)
                self.assertEqual(len(seiten), 2)
                self.assertIn("von 300 P", seiten[1])
                self.assertIn("… Kammer-Nr.: .......", seiten[1])

    def test_behaeltnis_etikett_dk_lk1_zeigt_den_einen_gegenstand(self):
        self._dk(gegenstand_1="Lederball")
        self._dk(startnummer=8, gegenstand_1="Ball", gegenstand_2="Seil")
        self._dk(startnummer=9, stufe=2, gegenstand_1="Dose")
        pfad = self._pfad("etiketten_lk1.pdf")
        pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Gegenstand: Lederball", text)
        self.assertEqual(text.count("Gegenstand: .............."), 2)

    # --- Fußzeile „Stand …, Seite x von y“ der Listen (Frage 82, 24.12.2026) ---

    def _starts(self, anzahl, offen=0):
        for i in range(1, anzahl + 1):
            tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Muster{i:02d}", vorname="Anna", rufname_hund=f"Rex{i:02d}", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=i, verein="HSV Musterstadt", chip_nr=f"9{i:014d}"))
            if i > offen:
                eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=50, anzeige=35)

    def test_listen_haben_stand_und_seitenzahl_ohne_zusaetzliche_seite(self):
        from unittest import mock

        from reportlab.pdfgen import canvas

        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14", wertungsrichter_1="Rita Richter")
        richter = add_zeitplan_richter(self.conn, "Rita Richter")
        listen = {name: getattr(pdf_export, f"erstelle_{name}_pdf") for name in (
            "ergebnisliste", "leere_ergebnisliste", "statistik", "pruefungsleitung_uebersicht", "chipnummernliste",
            "leistungsrichter_bedarf", "abrechnung", "checkliste", "zeitplan")}
        add_zeitplan_pruefungsblock(self.conn, richter, "ED", 1, "Trümmerfeld", 10)
        zeit = datetime.datetime(2026, 11, 14, 8, 5)
        for zusatz in (0, 1, 27, 1, 1, 1, 1, 1, 1, 1, 1):  # leer, eine Seite, mehrere, dazu je eine Zeile mehr
            vorhanden = len(list_teilnehmer(self.conn))
            for i in range(vorhanden + 1, vorhanden + zusatz + 1):
                add_teilnehmer(self.conn, NeuerTeilnehmer(
                    nachname=f"Muster{i:02d}", vorname="Anna", rufname_hund="Rex", art="ED", stufe=1,
                    disziplin="Trümmerfeld", startnummer=i))
            for name, erstellen in listen.items():
                with self.subTest(liste=name, starts=vorhanden + zusatz):
                    pfad, ohne = self._pfad(f"{name}.pdf"), self._pfad(f"{name}_ohne.pdf")
                    with mock.patch.object(pdf_export, "_jetzt", lambda: zeit):
                        erstellen(self.conn, pfad)
                    with mock.patch.object(pdf_export, "_ListenCanvas", canvas.Canvas):
                        erstellen(self.conn, ohne)
                    seiten = [s.extract_text() for s in PdfReader(pfad).pages]
                    self.assertEqual(len(seiten), len(PdfReader(ohne).pages))
                    for nr, text in enumerate(seiten, start=1):
                        self.assertIn(f"Stand 14.11.2026 08:05, Seite {nr} von {len(seiten)}", text)

    def test_boegen_etiketten_quittungen_und_formular_ohne_stand(self):
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14", wertungsrichter_1="Rita Richter",
                          angebotene_pruefungen=pruefungen_als_text(["DK1"]))
        tid = self._dk()
        for name, erstellen in {
            "bogen": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, p),
            "boegen": lambda p: pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, p),
            "etiketten": lambda p: pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, p),
            "behaeltnisse": lambda p: pdf_export.erstelle_behaeltnis_etiketten_pdf(self.conn, p),
            "quittungen": lambda p: pdf_export.erstelle_quittungen_pdf(self.conn, p),
            "formular": lambda p: pdf_export.erstelle_anmeldeformular_pdf(self.conn, p),
        }.items():
            with self.subTest(name=name):
                pfad = self._pfad(f"ohne_stand_{name}.pdf")
                erstellen(pfad)
                self.assertNotRegex(_text(pfad), r"Stand \d|Seite \d+ von")

    # --- Kopf der Ergebnisliste und offene Starts in der Statistik (24.12.2026) ---

    def test_ergebnisliste_nennt_verein_und_richter(self):
        self._starts(1)
        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14", wertungsrichter_1="Rita Richter",
                          wertungsrichter_3="Bernd <Berger> & Co")
        pfad = self._pfad("ergebnisliste_kopf.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("Ergebnisliste – HSV Musterstadt (14.11.2026) Richter: Rita Richter, Bernd <Berger> & Co", text)

        set_veranstaltung(self.conn, verein="HSV Musterstadt", datum="2026-11-14", wertungsrichter_1="  ")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        self.assertNotIn("Richter", _text(pfad))

        set_veranstaltung(self.conn, verein="Hundesportverein " * 11, datum="2026-11-14",
                          **{f"wertungsrichter_{n}": f"{n}" + "Berger-Bergmann " * 6 for n in range(1, 6)})
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = "".join(_text(pfad).split())  # auch über einen Umbruch am Bindestrich
        self.assertEqual((text.count("Berger-Bergmann"), text.count("Hundesportverein")), (30, 11))

    def test_statistik_nennt_noch_offene_starts(self):
        set_veranstaltung(self.conn, verein="Hundesportverein " * 6, datum="2026-11-14",
                          **{f"wertungsrichter_{n}": "Berger-Bergmann " * 4 for n in range(1, 6)})
        self._starts(4, offen=3)
        pfad = self._pfad("statistik_offen.pdf")
        setze_keine_teilnahme(self.conn, list_teilnehmer(self.conn)[0]["id"], True)  # zählt nicht als offen
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        self.assertIn("Noch ohne vollständiges Ergebnis und nicht mitgezählt: 2 Starts.", " ".join(_text(pfad).split()))
        self.assertEqual(len(PdfReader(pfad).pages), 1)
        setze_keine_teilnahme(self.conn, list_teilnehmer(self.conn)[1]["id"], True)
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        self.assertIn("nicht mitgezählt: 1 Start.", " ".join(_text(pfad).split()))
        setze_keine_teilnahme(self.conn, list_teilnehmer(self.conn)[2]["id"], True)
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        self.assertNotIn("mitgezählt", _text(pfad))

    def test_bewertungsbogen_ed_alle_varianten_einseitig(self):
        startnummer = 0
        # PO6: alte und neue PO (andere Verleitungs-Hinweise).
        for datum, stufe in [(d, s) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)]:
            set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
            for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                with self.subTest(datum=datum, stufe=stufe, disziplin=disziplin):
                    startnummer += 1
                    tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                        **self._LANGE_NAMEN, art="ED", stufe=stufe, disziplin=disziplin,
                        startnummer=startnummer,
                    ))
                    eintragen_ergebnis(self.conn, tid, disziplin, suche=55, anzeige=36)
                    setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False)
                    pfad = self._pfad(f"bogen_ed_{startnummer}.pdf")
                    pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                    self.assertEqual(len(PdfReader(pfad).pages), 1)

    def test_sammel_pdf_seitenzahl_dk_zwei_ed_eine(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Dk", vorname="X", rufname_hund="H", art="DK", stufe=3, startnummer=1))
        for i, disziplin in enumerate(("Trümmerfeld", "Behältnisstrecke"), start=2):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Ed{i}", vorname="X", rufname_hund="H", art="ED", stufe=3,
                disziplin=disziplin, startnummer=i))
        pfad = self._pfad("sammel_seiten.pdf")
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, pfad), 3)
        self.assertEqual(len(PdfReader(pfad).pages), 4)

    def test_sammel_pdf_enthaelt_alle_teilnehmer(self):
        for i in range(3):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Person{i}", vorname="X", rufname_hund="H",
                art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=i + 1,
            ))
        pfad = self._pfad("sammel.pdf")
        anzahl = pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, pfad)
        self.assertEqual(anzahl, 3)
        text = _text(pfad)
        for i in range(3):
            self.assertIn(f"Person{i}, X", text)

    def test_sammel_pdf_ohne_teilnehmer_erzeugt_leeren_hinweis_statt_fehler(self):
        pfad = self._pfad("sammel_leer.pdf")
        anzahl = pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, pfad)
        self.assertEqual(anzahl, 0)
        self.assertTrue(os.path.exists(pfad))

    # --- Notiz zum Bogen und Teilnehmerauswahl (Marco 18.11.2026, Sammel-PDF im Web) ----------

    def _notiz_ed(self, notiz="Gegenstand hinten links", nr=1, stufe=1, disziplin="Flächensuche", **extra):
        felder = dict(nachname=f"Muster{nr}", vorname="Anna", rufname_hund="Rex", art="ED", stufe=stufe,
                      disziplin=disziplin, startnummer=nr)
        felder.update(extra)
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(**felder))
        eintragen_ergebnis(self.conn, tid, disziplin, 50, 30)
        if notiz is not None:
            self.conn.execute(
                f"UPDATE ergebnisse SET {NOTIZ_SPALTEN[disziplin]} = ? WHERE teilnehmer_id = ?", (notiz, tid))
            self.conn.commit()
        return tid

    def test_notiz_erscheint_nur_wenn_vorhanden_und_sonst_bleibt_der_bogen_gleich(self):
        # Ohne Notiz (fehlend, None, leer, nur Leerraum/Steuerzeichen) ist der Abschnitt derselbe: die
        # rechte Spalte der Positionszeile enthält exakt dieselben Flowables wie ohne Notiz.
        def rechte_spalte(notiz):
            abschnitt = pdf_export._bewertungsabschnitt("Flächensuche", 1, 50, 30, "Ball", notiz=notiz)
            return [type(e).__name__ for e in next(e for e in abschnitt if hasattr(e, "_cellvalues")
                                                   and len(e._cellvalues[0]) == 2
                                                   and isinstance(e._cellvalues[0][1], list))._cellvalues[0][1]]
        ohne = rechte_spalte(None)
        for notiz in ("", "   ", "\n\t \r\n", "\x00\x07"):
            with self.subTest(notiz=notiz):
                self.assertEqual(rechte_spalte(notiz), ohne)
        self.assertGreater(len(rechte_spalte("x")), len(ohne))
        # Im fertigen Bogen: nur Leerraum in der Datenbank = Text wie ohne Notiz.
        leer = self._notiz_ed(notiz="  ", nr=1)
        ohne_notiz = self._notiz_ed(notiz=None, nr=2)
        ziel = self._pfad("notiz_leer.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, leer, ziel)
        text = _text(ziel)
        self.assertNotIn("Notiz", text)
        self.assertEqual(len(PdfReader(ziel).pages), 1)
        ziel2 = self._pfad("notiz_keine.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, ohne_notiz, ziel2)
        self.assertEqual(" ".join(_text(ziel2).split()).replace("Muster2", "Muster1").replace("Start-Nr. 2 ", "Start-Nr. 1 "),
                         " ".join(text.split()))

    def test_kammer_nr_erscheint_im_bogen_und_dk_bleibt_bei_drei_seiten(self):
        # B21: angegebene Kammer steht auf der Linie, Behältnis eingekreist; DK-Seitenaufteilung bleibt.
        from db import setze_skizze

        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Skizze", vorname="Anna", rufname_hund="Rex", art="DK", stufe=3, startnummer=7))
        ziel_leer = self._pfad("skizze_leer.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel_leer)
        seiten_leer = len(PdfReader(ziel_leer).pages)
        self.assertIn("Kammer-Nr.: .......", _text(ziel_leer))
        setze_skizze(self.conn, tid, "Behältnisstrecke", 10, 5)
        setze_skizze(self.conn, tid, "Trümmerfeld", 1)
        setze_skizze(self.conn, tid, "Flächensuche", 9)
        setze_notiz(self.conn, tid, "Flächensuche", "Lange Notiz " * 40)
        ziel = self._pfad("skizze_voll.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel)
        text = _text(ziel)
        self.assertIn("Kammer-Nr.: 5", text)
        self.assertEqual(len(PdfReader(ziel).pages), seiten_leer)

    def test_skizze_allein_macht_die_disziplin_benutzt(self):
        self.assertFalse(pdf_export._disziplin_benutzt({"position_truemmerfeld": None}, "Trümmerfeld"))
        self.assertTrue(pdf_export._disziplin_benutzt({"position_truemmerfeld": 2}, "Trümmerfeld"))
        self.assertFalse(pdf_export._disziplin_benutzt({"position_truemmerfeld": 2}, "Flächensuche"))
        self.assertTrue(pdf_export._disziplin_benutzt({"kammer_behaeltnis": 1}, "Behältnisstrecke"))

    def test_notiz_erscheint_im_bogen_je_disziplin_und_nur_dort(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Dk", vorname="X", rufname_hund="H", art="DK", stufe=2, startnummer=1))
        for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
            eintragen_ergebnis(self.conn, tid, disziplin, 50, 30)
        self.conn.execute("UPDATE ergebnisse SET notiz_flaechensuche = ? WHERE teilnehmer_id = ?",
                          ("Gegenstand am Zaun gefunden", tid))
        self.conn.commit()
        ziel = self._pfad("notiz_dk.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual(len(seiten), 2)
        self.assertNotIn("Notiz", seiten[0])
        self.assertIn("Notiz:", seiten[1])
        self.assertIn("Gegenstand am Zaun gefunden", seiten[1])
        # je Disziplin: nur das Flächensuche-Blatt trägt die Notiz
        ziel = self._pfad("notiz_dk_je_disziplin.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel, je_disziplin=True)
        seiten = [s.extract_text() for s in PdfReader(ziel).pages]
        self.assertEqual([("Gegenstand am Zaun" in s) for s in seiten], [False, True, False])

    def test_notiz_mit_markup_zeichen_wird_woertlich_gedruckt(self):
        tid = self._notiz_ed(notiz="<b>fett</b> & <i>kursiv</i> &amp; <para>x</unknown> [a] 100% {x}")
        ziel = self._pfad("notiz_markup.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel)
        text = _text(ziel)
        for stueck in ("<b>fett</b>", "& <i>kursiv</i>", "&amp;", "<para>x</unknown>"):
            self.assertIn(stueck, text)

    def test_notiz_zeilen_kuerzen_und_brechen_auch_lange_woerter(self):
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth

        schrift, groesse, breite = pdf_export._SCHRIFT, 7.5, 100 * mm
        for text, erwartet_gekuerzt in (("wort " * 200, True), ("x" * 500, True), ("\n" * 300 + "a\n\n\nb", False),
                                        ("A&B<>" * 100, True), ("Kurz", False)):
            with self.subTest(text=text[:12]):
                zeilen, gekuerzt = pdf_export._notiz_zeilen(text, schrift, groesse, breite, 4)
                self.assertLessEqual(len(zeilen), 4)
                self.assertTrue(all(stringWidth(z, schrift, groesse) <= breite for z in zeilen))
                self.assertEqual(gekuerzt, erwartet_gekuerzt)
        zeilen, gekuerzt = pdf_export._notiz_zeilen("\n" * 300 + "a\n\n\nb", schrift, groesse, breite, 4)
        self.assertEqual((zeilen, gekuerzt), (["a", "b"], False))
        zeilen, gekuerzt = pdf_export._notiz_zeilen("wort " * 200, schrift, groesse, breite, 4)
        self.assertTrue(gekuerzt)
        self.assertTrue(zeilen[-1].endswith("…"))

    def test_lange_notiz_wird_im_pdf_gekuerzt_mit_hinweis(self):
        # Die Datenbank erlaubt höchstens 500 Zeichen; viele kurze Zeilen sprengen 4 Zeilen Platz.
        tid = self._notiz_ed(notiz="Anfang\n" + "".join(f"Zeile {n}\n" for n in range(2, 50)) + "ENDE")
        ziel = self._pfad("notiz_lang.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, ziel)
        text = _text(ziel)
        self.assertIn("Anfang", text)
        self.assertIn("…", text)
        self.assertIn("vollständig im Web", text)
        self.assertNotIn("ENDE", text)

    def test_hoechste_notizen_sprengen_die_festen_seitenzahlen_nicht(self):
        """„DK-Seite 2 darf nicht überlaufen“: längste Notizen in allen drei Disziplinen, dazu lange
        Namen und Gegenstände sowie ein Abbruch mit Grund (mehrzeilige GESAMT-Zelle)."""
        lang = "Gegenstand im hohen Gras hinter dem linken Baum, Hund zeigte spät an.\n" * 8
        # PO6: alte und neue PO (die Verleitungs-Hinweise der neuen PO sind länger).
        for datum, stufe in [(d, s) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)]:
            with self.subTest(art="DK", datum=datum, stufe=stufe):
                set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
                startnummer = stufe + (100 if datum.startswith("2027") else 0)
                tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                    **self._LANGE_NAMEN, art="DK", stufe=stufe, startnummer=startnummer,
                    gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Trümmerfeld",
                    gegenstand_2="Futterbeutel mit Reißverschluss, blau gestreift",
                    gegenstand_2_disziplin="Flächensuche",
                    gegenstand_3="Dose", gegenstand_3_disziplin="Behältnisstrecke"))
                for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                    eintragen_ergebnis(self.conn, tid, disziplin, suche=55, anzeige=36)
                self.conn.execute(
                    "UPDATE ergebnisse SET notiz_truemmerfeld = ?, notiz_flaechensuche = ?, notiz_behaeltnis = ? "
                    "WHERE teilnehmer_id = ?", (lang[:500], lang[:500], "x" * 500, tid))
                self.conn.commit()
                setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund="krankheit")
                pfad = self._pfad(f"notiz_dk_{startnummer}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                seiten = [s.extract_text() for s in PdfReader(pfad).pages]
                self.assertEqual(len(seiten), 2)
                self.assertEqual("".join(seiten).count("Notiz:"), 3)
                self.assertIn("Bewertung Behältnisstrecke", seiten[1])
                self.assertIn("von 300 P", seiten[1])
                pfad = self._pfad(f"notiz_dk_blaetter_{startnummer}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad, je_disziplin=True)
                self.assertEqual(len(PdfReader(pfad).pages), 3)
        nr = 10
        for datum, stufe in [(d, s) for d in ("2026-12-31", "2027-01-01") for s in (1, 2, 3)]:
            set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
            for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                with self.subTest(art="ED", datum=datum, stufe=stufe, disziplin=disziplin):
                    nr += 1
                    tid = self._notiz_ed(notiz=lang[:500], nr=nr, stufe=stufe, disziplin=disziplin, **{
                        k: v for k, v in self._LANGE_NAMEN.items() if k != "nachname"})
                    setze_ergebnis_status(self.conn, tid, True, False)
                    pfad = self._pfad(f"notiz_ed_{nr}.pdf")
                    pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                    self.assertEqual(len(PdfReader(pfad).pages), 1)

    def test_neue_po_alle_gruende_sprengen_die_festen_seitenzahlen_nicht(self):
        """PO6 mit PO4/PO5: ab 01.01.2027 jeder Abbruch- und DQ-Grund der neuen PO (Einträge in der GESAMT-Zelle)
        zusammen mit den Verleitungs-Hinweisen der neuen PO und längsten Notizen - DK bleibt bei 2 Seiten."""
        from shs_core import ABBRUCH_GRUENDE_2027, DQ_GRUENDE
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2027-01-01", ort="Köppern")
        lang = "Gegenstand im hohen Gras hinter dem linken Baum, Hund zeigte spät an.\n" * 8
        faelle = [(False, True, code) for code in ABBRUCH_GRUENDE_2027] + [(True, False, code) for code in DQ_GRUENDE]
        nr = 200
        for dq, abbruch, code in faelle:
            for stufe in (2, 3):
                with self.subTest(code=code, stufe=stufe):
                    nr += 1
                    tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                        **self._LANGE_NAMEN, art="DK", stufe=stufe, startnummer=nr,
                        gegenstand_1="Schlüsselbund", gegenstand_1_disziplin="Trümmerfeld",
                        gegenstand_2="Futterbeutel mit Reißverschluss, blau gestreift",
                        gegenstand_2_disziplin="Flächensuche",
                        gegenstand_3="Dose", gegenstand_3_disziplin="Behältnisstrecke"))
                    for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
                        eintragen_ergebnis(self.conn, tid, disziplin, suche=55, anzeige=36)
                    self.conn.execute(
                        "UPDATE ergebnisse SET notiz_truemmerfeld = ?, notiz_flaechensuche = ?, notiz_behaeltnis = ? "
                        "WHERE teilnehmer_id = ?", (lang[:500], lang[:500], "x" * 500, tid))
                    self.conn.commit()
                    if dq:
                        setze_ergebnis_status(self.conn, tid, True, False, dq_grund=code)
                    else:
                        setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund=code)
                    pfad = self._pfad(f"neue_po_gruende_{nr}.pdf")
                    pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                    seiten = [s.extract_text() for s in PdfReader(pfad).pages]
                    self.assertEqual(len(seiten), 2)
                    self.assertIn("drei materialähnliche" if stufe == 3 else "Eigengeruchsverleitung", seiten[1])
                    eintrag = (DQ_GRUENDE if dq else ABBRUCH_GRUENDE_2027)[code][1]
                    self.assertIn(eintrag.split()[-1], " ".join(seiten[1].split()))  # Eintrag steht auf Seite 2
                    self.assertIn("von 300 P", seiten[1])
                    pfad = self._pfad(f"neue_po_gruende_blaetter_{nr}.pdf")
                    pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad, je_disziplin=True)
                    self.assertEqual(len(PdfReader(pfad).pages), 3)
        for dq, abbruch, code in faelle:
            with self.subTest(art="ED", code=code):
                nr += 1
                tid = self._notiz_ed(notiz=lang[:500], nr=nr, stufe=3, disziplin="Behältnisstrecke", **{
                    k: v for k, v in self._LANGE_NAMEN.items() if k != "nachname"})
                if dq:
                    setze_ergebnis_status(self.conn, tid, True, False, dq_grund=code)
                else:
                    setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund=code)
                pfad = self._pfad(f"neue_po_gruende_ed_{nr}.pdf")
                pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                self.assertEqual(len(PdfReader(pfad).pages), 1)

    def test_sammel_pdf_teilnehmer_ids_waehlen_aus_und_behalten_die_reihenfolge(self):
        ids = {}
        for nr, name in ((1, "Alpha"), (2, "Beta"), (3, "Gamma")):
            ids[name] = add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=name, vorname="X", rufname_hund="H", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
        ziel = self._pfad("ids.pdf")
        # Reihenfolge der Teilnehmerliste (Startnummer), nicht die der übergebenen Menge
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(
            self.conn, ziel, teilnehmer_ids={ids["Gamma"], ids["Alpha"]}), 2)
        text = _text(ziel)
        self.assertIn("Alpha", text)
        self.assertIn("Gamma", text)
        self.assertNotIn("Beta", text)
        self.assertLess(text.index("Alpha"), text.index("Gamma"))
        self.assertEqual(len(PdfReader(ziel).pages), 2)
        # leeres Set = keiner, None = alle; unbekannte IDs schaden nicht; kombinierbar mit Labels
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, teilnehmer_ids=set()), 0)
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, teilnehmer_ids=None), 3)
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(self.conn, ziel, teilnehmer_ids={9999}), 0)
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(
            self.conn, ziel, teilnehmer_ids={ids["Alpha"]}, erlaubte_labels={"DK LK 1"}), 0)

    def test_sammel_pdf_in_den_speicher_und_mit_verbindung_ohne_rowcount(self):
        """Wie im Web: PDF in einen BytesIO, über einen Verbindungs-Ersatz mit dem eingeschränkten
        Cursor des PostgreSQL-Wrappers (nur fetchone/fetchall/lastrowid, Zeilen als dict)."""
        import io

        class _Cursor:
            def __init__(self, cur):
                self._cur = cur
                self.lastrowid = getattr(cur, "lastrowid", None)

            def fetchone(self):
                zeile = self._cur.fetchone()
                return None if zeile is None else dict(zeile)

            def fetchall(self):
                return [dict(z) for z in self._cur.fetchall()]

        class _Verbindung:
            def __init__(self, conn):
                self._conn = conn

            def execute(self, sql, params=()):
                return _Cursor(self._conn.execute(sql, params))

        tid = self._notiz_ed(notiz="Position <hinten>")
        puffer = io.BytesIO()
        self.assertEqual(pdf_export.erstelle_alle_bewertungsboegen_pdf(
            _Verbindung(self.conn), puffer, teilnehmer_ids={tid}), 1)
        self.assertTrue(puffer.getvalue().startswith(b"%PDF"))
        reader = PdfReader(io.BytesIO(puffer.getvalue()))
        self.assertEqual(len(reader.pages), 1)
        self.assertIn("Position <hinten>", reader.pages[0].extract_text())

    def test_ergebnisliste_zeigt_nb_ohne_platzzahl(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Gut", vorname="A", rufname_hund="H", art="DK", stufe=1, startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Schlecht", vorname="B", rufname_hund="H", art="DK", stufe=1, startnummer=2))
        for disziplin, punkte in [("Trümmerfeld", (60, 40)), ("Flächensuche", (60, 40)), ("Behältnisstrecke", (50, 30))]:
            eintragen_ergebnis(self.conn, a, disziplin, *punkte)
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", suche=60, anzeige=40)
        eintragen_ergebnis(self.conn, b, "Flächensuche", suche=60, anzeige=40)
        eintragen_ergebnis(self.conn, b, "Behältnisstrecke", suche=35, anzeige=34)  # nicht bestanden

        pfad = self._pfad("ergebnisliste.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Gut, A", text)
        self.assertIn("Schlecht, B", text)
        self.assertIn("nicht Bestanden", text)
        self.assertIn("nB", text)
        # Titel: Datum als TT.MM.JJJJ (Marcos Wunsch 22.09.).
        self.assertIn("(19.09.2026)", text)
        self.assertNotIn("2026-09-19", text)

    def test_ergebnisliste_mit_spalte_hund(self):
        """B9b (UX-Test 12/2026, Marco 16.12.2026): Spalte „Hund“ nach dem Namen, damit ein Hundeführer mit
        zwei Hunden unterscheidbar ist. Die Tabelle passt in den Satzspiegel, ein langer Rufname bleibt in
        seiner Spalte."""
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth

        for nr, rufname, punkte in ((1, "Bello", (60, 40)), (2, "Wirbelwind vom Hohen Wiesengrund", (55, 35))):
            tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Haller", vorname="Ina", rufname_hund=rufname, art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
            eintragen_ergebnis(self.conn, tid, "Trümmerfeld", *punkte)
        # Langer Eintrag der neuen PO in der Wertnote: „Hundes/Hundeführers“ darf nicht mitten im Wort brechen.
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2027-03-06")
        abbruch = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Abbruch", vorname="Ole", rufname_hund="Kira", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=3))
        eintragen_ergebnis(self.conn, abbruch, "Trümmerfeld", 40, 20)
        setze_ergebnis_status(self.conn, abbruch, False, True, abbruch_grund="fehlverhalten")
        pfad = self._pfad("ergebnisliste_hund.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("Platz Start-Nr. Name Hund Gesamtpunkte Wertnote", text)
        self.assertIn("Haller, Ina Bello 100", text)
        self.assertIn("Wiesengrund", text)
        self.assertIn("Hundes/Hundeführers", text)
        # B9e (Marco 16.12.2026): Gesamtpunkte der Teilbewertung gekennzeichnet, ganz in der Spalte.
        self.assertIn("Abbruch, Ole Kira 60 (Teilbewertung)", text)
        self.assertNotIn("Bello 100 (Teilbewertung)", text)
        punkte_ende = 18 * mm + 6 + 1 + sum(pdf_export.ERGEBNISLISTE_SPALTEN[:5])
        kennung = []
        PdfReader(pfad).pages[0].extract_text(visitor_text=lambda teil, _cm, tm, _f, groesse: kennung.append(
            tm[4] + stringWidth(teil.strip(), pdf_export._SCHRIFT, groesse * tm[0])) if "Teilbewertung" in teil else None)
        self.assertTrue(kennung)
        self.assertTrue(all(ende <= punkte_ende for ende in kennung), kennung)
        self.assertLessEqual(sum(pdf_export.ERGEBNISLISTE_SPALTEN), (210 - 2 * 18) * mm - 12)
        hund_ende = 18 * mm + 6 + 1 + sum(pdf_export.ERGEBNISLISTE_SPALTEN[:4])
        stuecke = []

        def merken(teil, _cm, tm, _font, groesse):
            if any(wort in teil for wort in ("Wirbelwind", "Hohen", "Wiesengrund")):
                stuecke.append((teil, tm[4] + stringWidth(teil.strip(), pdf_export._SCHRIFT, groesse * tm[0])))

        PdfReader(pfad).pages[0].extract_text(visitor_text=merken)
        self.assertTrue(stuecke)
        for teil, ende in stuecke:
            self.assertLessEqual(ende, hund_ende, teil)

    def test_ergebnisliste_zeigt_ausstehende_teilnehmer(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Wartend", vorname="C", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        pfad = self._pfad("ergebnisliste_offen.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("C Wartend", text)  # UX-Test K2: "Vorname Nachname"
        self.assertIn("Noch ohne vollständiges Ergebnis", text)
        # K9: ohne gewertete Starter keine "von x"-Erklärung.
        self.assertNotIn("in der Platz-Spalte", text)

        fertig = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Fertig", vorname="F", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        eintragen_ergebnis(self.conn, fertig, "Trümmerfeld", suche=60, anzeige=40)
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("„von 1“ in der Platz-Spalte zählt nur Starter mit vollständigem Ergebnis – 1 noch offen.", text)

    def test_ergebnisliste_nur_gewaehlte_leistungsklasse(self):
        """Druck-Button im Auswertungs-Tab (Nutzerwunsch 23.09.) übergibt die im Filter
        gewählte Leistungsklasse - nur diese erscheint dann in der PDF."""
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Flaeche", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Flächensuche", startnummer=1))
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Truemmer", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        eintragen_ergebnis(self.conn, a, "Flächensuche", suche=58, anzeige=38)
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", suche=55, anzeige=35)

        pfad = self._pfad("ergebnisliste_lk.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad, "Fläche LK 1")
        text = _text(pfad)
        self.assertIn("Flaeche, A", text)
        self.assertNotIn("Truemmer, B", text)
        self.assertNotIn("Trümmerfeld", text)

    def test_etiketten_ergebnisliste_enthaelt_werte_ohne_seitentitel(self):
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Siegreich", vorname="A", rufname_hund="Bella", verein="VPS Schwanheim",
            art="DK", stufe=1, startnummer=1))
        for disziplin, punkte in [("Trümmerfeld", (60, 40)), ("Flächensuche", (60, 40)), ("Behältnisstrecke", (50, 30))]:
            eintragen_ergebnis(self.conn, a, disziplin, *punkte)

        pfad = self._pfad("ergebnisliste_etiketten.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)

        # Zeile 1: austragender Verein, Art/LK, Punkte je Disziplin, Gesamtpunktzahl.
        self.assertIn("SGV Köppern e.V.", text)  # austragender Verein (siehe setUp)
        self.assertIn("DK LK 1", text)
        self.assertIn("Trümmer: 100", text)
        self.assertIn("Fläche: 100", text)
        self.assertIn("Behältnis: 80", text)
        self.assertIn("Gesamt: 280", text)
        # Zeile 2: Datum, Name, eigener Verein, Rufname des Hundes.
        self.assertIn("19.09.2026", text)  # Anzeige TT.MM.JJJJ (22.09.)
        self.assertNotIn("2026-09-19", text)
        self.assertIn("Siegreich, A, VPS Schwanheim, Bella", text)
        # Platzhalter-Feld zum späteren Abstempeln/Unterschreiben, „SH-R“ klein erklärt (B9e).
        self.assertIn("SH-R", text)
        self.assertIn("(Richter)", text)
        # Kein Seitentitel/keine Spaltenköpfe wie bei der normalen Ergebnisliste.
        self.assertNotIn("Ergebnisliste", text)
        self.assertNotIn("Platz", text)
        self.assertNotIn("Start-Nr.", text)

    def test_etiketten_ergebnisliste_zeigt_bindestrich_fuer_fehlende_disziplin(self):
        # ED: nur EINE Disziplin wird geprüft - die anderen beiden sollen "-" zeigen statt
        # fälschlich 0 Punkte zu suggerieren.
        b = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Moebus", vorname="Reni", rufname_hund="Rex", verein="SGV Köppern e.V.",
            art="ED", stufe=2, disziplin="Trümmerfeld", startnummer=2))
        eintragen_ergebnis(self.conn, b, "Trümmerfeld", suche=50, anzeige=30)

        pfad = self._pfad("ergebnisliste_etiketten_ed.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Trümmer: 80", text)
        self.assertIn("Fläche: -", text)
        self.assertIn("Behältnis: -", text)
        self.assertIn("Gesamt: 80", text)

    def test_etiketten_ergebnisliste_zeigt_auch_unvollstaendige_teilnehmer_mit_leeren_feldern(self):
        # Auch ohne vollständiges Ergebnis soll ein Etikett entstehen (z.B. um es schon
        # vorab zu beschriften) - die Punktzahl-Felder bleiben dann aber leer, statt
        # (falsche) Werte oder einen Bindestrich zu zeigen.
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Wartend", vorname="C", rufname_hund="H", verein="SGV Köppern e.V.",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        pfad = self._pfad("ergebnisliste_etiketten_offen.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Wartend, C", text)
        self.assertIn("Trümmer:", text)
        self.assertIn("Fläche:", text)
        self.assertIn("Behältnis:", text)
        self.assertIn("Gesamt:", text)
        self.assertNotIn("Trümmer: -", text)
        self.assertNotIn("Gesamt: None", text)

    def test_leere_ergebnisliste_zeigt_stammdaten_ohne_werte(self):
        from unittest import mock
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth

        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda", verein="SGV Köppern e.V.",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=2))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Musterfrau", vorname="Erika", rufname_hund="Bella", verein="RHV Musterstadt",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        # a hat bereits ein digitales Ergebnis - das leere Formular soll die Werte
        # trotzdem NICHT vorausfüllen (Sinn ist die papierbasierte Neu-Erfassung).
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", suche=58, anzeige=38)

        pfad = self._pfad("ergebnisliste_leer.pdf")
        # Feste Uhrzeit: Der Druckstand in der Fußzeile enthielte sonst um xx:58 selbst eine „58“.
        with mock.patch.object(pdf_export, "_jetzt", lambda: datetime.datetime(2026, 9, 19, 10, 0)):
            pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)

        self.assertIn("Formular zum Ausfüllen", text)
        self.assertIn("Holst, Katrin", text)
        self.assertIn("Musterfrau, Erika", text)
        self.assertIn("SGV Köppern e.V.", text)
        # B9b (Marco 16.12.2026): Spalte „Hund“ wie in der Ergebnisliste.
        einzeilig = " ".join(text.split())
        self.assertIn("Platz Start-Nr. Name Hund Verein Gesamtpunkte Wertnote", einzeilig)
        self.assertIn("Musterfrau, Erika Bella RHV Musterstadt", einzeilig)
        self.assertLessEqual(sum(pdf_export.LEERE_ERGEBNISLISTE_SPALTEN), (210 - 2 * 18) * mm - 12)
        # Jede Spaltenüberschrift (fett, 9 pt) lässt nach dem linken Innenabstand (6 pt) mindestens 3 pt
        # Luft zur nächsten Spalte - „Gesamtpunkte“ stieß bei 26 mm an die Nachbarspalte.
        for kopf, breite in zip(["Platz", "Start-Nr.", "Name", "Hund", "Verein", "Gesamtpunkte", "Wertnote"],
                                pdf_export.LEERE_ERGEBNISLISTE_SPALTEN):
            self.assertLessEqual(6 + stringWidth(kopf, pdf_export._SCHRIFT_FETT, 9) + 3, breite, kopf)
        # Trotz bereits erfasstem Ergebnis für Katrin Holst: keine Punktzahl im Formular.
        self.assertNotIn("96", text)
        self.assertNotIn("58", text)

    def test_leere_ergebnisliste_ohne_teilnehmer_erzeugt_hinweis_statt_fehler(self):
        pfad = self._pfad("ergebnisliste_leer_ohne_teilnehmer.pdf")
        pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Keine Teilnehmer erfasst.", text)

    def test_statistik_zeigt_kopfangaben_und_praedikat_matrix(self):
        set_veranstaltung(
            self.conn, verein="SGV Köppern e.V.", datum="2026-09-19", ort="Köppern",
            vereins_nr="19010", pruefungsnummer="P-2026-04",
            wertungsrichter_1="A. Muster", wertungsrichter_2="B. Beispiel",
            wertungsrichter_3="C. Vorbild", wertungsrichter_4="D. Vorlage", wertungsrichter_5="E. Original",
            pruefungsleiter="Petra Beispiel",
        )
        a = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        eintragen_ergebnis(self.conn, a, "Trümmerfeld", suche=58, anzeige=38)  # 96 -> Vorzüglich
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="DK", stufe=2, startnummer=2))  # ausstehend

        pfad = self._pfad("statistik.pdf")
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        text = _text(pfad)

        # Titel und Kopf-Angaben (Zusatzfelder aus set_veranstaltung).
        self.assertIn("Spürhundsport (SHS)", text)
        self.assertIn("19010", text)
        self.assertIn("P-2026-04", text)
        self.assertIn("A. Muster", text)
        self.assertIn("B. Beispiel", text)
        self.assertIn("C. Vorbild", text)
        self.assertIn("D. Vorlage", text)
        self.assertIn("E. Original", text)
        self.assertIn("Petra Beispiel", text)
        self.assertIn("Samstag, 19. September 2026", text)
        # Prädikat-Matrix: Spaltenüberschriften und die Zeile für den erreichten Wert.
        # Nutzerwunsch (21.09., "Kosmetik"): die Spalten wurden verbreitert und die
        # Kopfschrift verkleinert (siehe _stat_spalte_breite() in pdf_export.py), damit
        # "Trümmerfeld"/"Flächensuche"/"Behältnisstrecke" NICHT mehr mitten im Wort
        # umbrechen - text.replace("\n", "") ist dadurch nicht mehr zwingend nötig, bleibt
        # hier aber defensiv stehen (schadet nicht, falls künftig doch wieder umgebrochen
        # würde).
        text_ohne_umbrueche = text.replace("\n", "")
        self.assertIn("Dreikampf", text)
        self.assertIn("Einzeldisziplin", text)
        self.assertIn("Trümmerfeld", text_ohne_umbrueche)
        self.assertIn("Flächensuche", text_ohne_umbrueche)
        self.assertIn("Behältnisstrecke", text_ohne_umbrueche)
        self.assertIn("Vorzüglich (V)", text)
        self.assertIn("nicht Bestanden (nB)", text)
        # Der ausstehende Teilnehmer B fließt nicht in die Zählung ein.
        self.assertNotIn("B, B", text)
        # Jugendliche-Zusatztabelle (Nutzerwunsch 21.09., siehe eigener Test unten) ist
        # immer Teil der Statistik-PDF, auch ohne Jugendliche im Termin.
        self.assertIn("Jugendliche", text)

    def test_statistik_zaehlt_disqualifikation_und_abbruch_in_eigenen_zeilen(self):
        # Nutzerwunsch (21.09.): die Prädikat-Matrix bekommt zwei neue Zeilen
        # "Disqualifikation"/"Abbruch", die pro Art/LK-Spalte zählen wie viele
        # Teilnehmer den jeweiligen Status haben - wie die bestehenden Prädikat-Zeilen.
        disq = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Diskval", vorname="D", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        setze_ergebnis_status(self.conn, disq, disqualifiziert=True, abbruch=False)
        abbr = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Abbrecher", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2))
        setze_ergebnis_status(self.conn, abbr, disqualifiziert=False, abbruch=True)

        pfad = self._pfad("statistik_disq_abbruch.pdf")
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        text = _text(pfad)
        # Die Zeilenbeschriftung "Disqualifikation (DISQ)" passt seit der Spaltenbreiten-
        # Anpassung (21.09., siehe test_statistik_zeigt_kopfangaben_und_praedikat_matrix
        # oben) einzeilig in die Prädikat-Spalte, kein Umbruch mehr nötig.
        self.assertIn("Disqualifikation (DISQ)", text)
        self.assertIn("Abbruch (ABBR)", text)
        # Beide Teilnehmer fließen NICHT in die "ausstehend"-Behandlung, sondern werden
        # als eigene Zeile gezählt - kein Absturz und keine falsche Wertnote.
        self.assertNotIn("Diskval", text)  # Namen erscheinen nicht in der Statistik-PDF

    def _dk_mit_vollen_punkten(self, nachname: str, startnummer: int) -> int:
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname="A", rufname_hund="H", verein="SGV Köppern e.V.",
            art="DK", stufe=1, startnummer=startnummer))
        for disziplin, punkte in [("Trümmerfeld", (60, 40)), ("Flächensuche", (60, 40)), ("Behältnisstrecke", (50, 30))]:
            eintragen_ergebnis(self.conn, tid, disziplin, *punkte)
        return tid

    def test_bewertungsbogen_dk_disqualifiziert_zeigt_status_statt_wertnote(self):
        # Codeprüfung 22.09. (M3): trotz vollständiger, weiter gespeicherter Punkte darf
        # der Bogen keine berechnete Wertnote ("280 (SG)") zeigen - Einzelpunkte bleiben
        # als Dokumentation der Richterbewertung stehen (Marcos Entscheidung).
        tid = self._dk_mit_vollen_punkten("Diskval", 1)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False)

        pfad = self._pfad("bogen_dk_disq.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)
        self.assertIn("Disqualifiziert (DISQ)", text)
        self.assertNotIn("(SG)", text)
        self.assertNotIn("280", text)
        self.assertIn("100", text)  # Einzelpunkte Trümmer/Fläche bleiben sichtbar
        self.assertEqual(len(PdfReader(pfad).pages), 2)

    def test_bewertungsbogen_ed_abbruch_zeigt_punkte_und_status(self):
        # Nachtrag zu M3 (Marcos Entscheidung 22.09.): wie beim DK-Bogen bleiben die
        # Punkte stehen, zusätzlich erscheint der Status - ohne zusätzliche Seite.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Abbrecher", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=58, anzeige=38)
        normal_pfad = self._pfad("bogen_ed_normal.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, normal_pfad)
        self.assertNotIn("ERGEBNIS", _text(normal_pfad))

        setze_ergebnis_status(self.conn, tid, disqualifiziert=False, abbruch=True)
        pfad = self._pfad("bogen_ed_abbr.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = _text(pfad)
        self.assertIn("ERGEBNIS", text)
        self.assertIn("Abbruch (ABBR)", text)
        self.assertIn("96", text)
        self.assertEqual(len(PdfReader(pfad).pages), len(PdfReader(normal_pfad).pages))

    def test_etiketten_bei_disqualifikation_nur_status_ohne_punkte(self):
        # Codeprüfung 22.09. (M3, Marcos Entscheidung): auf dem offiziellen Etikett keine
        # Punkte, die nicht zählen, und kein irreführendes "Gesamt: 0".
        tid = self._dk_mit_vollen_punkten("Diskval", 1)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False)

        pfad = self._pfad("etiketten_disq.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        text = _text(pfad)
        # Einzeilig - kein Umbruch im Gesamt-Feld (dank kleinerer Schrift, siehe
        # _ETIKETT_FELD_STATUS).
        self.assertIn("Gesamt: DISQ", text)
        self.assertIn("Trümmer: -", text)
        self.assertIn("Fläche: -", text)
        self.assertIn("Behältnis: -", text)
        self.assertNotIn("Trümmer: 100", text)
        self.assertNotIn("Gesamt: 0", text)

    def test_etiketten_bei_abbruch_gesamt_einzeilig(self):
        # "Gesamt: ABBR" ist der breiteste Fall (50,2 von 53,5 pt in 7 pt) - bricht er
        # um, taucht er in der Textextraktion nicht mehr zusammenhängend auf.
        tid = self._dk_mit_vollen_punkten("Abbrecher", 1)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=False, abbruch=True)

        pfad = self._pfad("etiketten_abbr.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        self.assertIn("Gesamt: ABBR", _text(pfad))

    def test_abbruch_mit_grund_zeigt_teilbewertung_in_allen_ausdrucken(self):
        """R7 (Marco 01.11.2026): Ergebnisliste, Etiketten und Bewertungsbogen zeigen bei
        einem Abbruch mit Grund die Teilpunkte und den Eintrag laut PO."""
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Teil", vorname="T", rufname_hund="H", art="DK", stufe=1, startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 55, 35)
        eintragen_ergebnis(self.conn, tid, "Flächensuche", 50, 30)
        setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund="verletzung_hf")

        pfad = self._pfad("ergebnisliste_teil.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("170", text)
        self.assertIn("Abbruch wegen Verletzung des Hundeführers (ABBR)", text)

        pfad = self._pfad("etiketten_teil.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        text = _text(pfad)
        for teil in ("Trümmer: 90", "Fläche: 80", "Behältnis: -", "Gesamt: ABBR"):
            self.assertIn(teil, text)

        pfad = self._pfad("bogen_teil.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("170 (ABBR)", text)
        self.assertIn("Abbruch wegen Verletzung des Hundeführers", text)

    def test_bewertungsbogen_ed_abbruch_mit_grund(self):
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Krank", vorname="K", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=30, anzeige=5)
        setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund="krankheit")
        pfad = self._pfad("bogen_ed_krank.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("35 Punkte – Abbruch wegen Krankheit (ABBR)", text)

    def test_ergebnisliste_bei_abbruch_bindestrich_statt_null_punkte(self):
        tid = self._dk_mit_vollen_punkten("Abbrecher", 1)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=False, abbruch=True)

        pfad = self._pfad("ergebnisliste_abbr.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = _text(pfad)
        # Wörter statt Zeilen: pypdf trennt Tabellenzellen je nach Version mit Zeilenumbruch oder Leerzeichen.
        woerter = text.split()
        self.assertIn("– Abbruch (ABBR)", " ".join(woerter))
        self.assertNotIn("0", woerter)
        # UX-Test K3: Platz-Spalte "Abbr." statt "nB".
        self.assertIn("Abbr.", woerter)
        self.assertNotIn("nB", woerter)

    def test_etiketten_ohne_verein_ohne_doppelkomma_und_nb_gekennzeichnet(self):
        # UX-Test 02.10.2026, K5.
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Ohneverein", vorname="O", rufname_hund="Bello", art="DK", stufe=1, startnummer=1))
        for disziplin in ("Trümmerfeld", "Flächensuche"):
            eintragen_ergebnis(self.conn, tid, disziplin, suche=60, anzeige=40)
        eintragen_ergebnis(self.conn, tid, "Behältnisstrecke", suche=35, anzeige=34)  # nicht bestanden
        pfad = self._pfad("etiketten_k5.pdf")
        pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Ohneverein, O, Bello", text)
        self.assertNotIn(", ,", text)
        self.assertIn("Gesamt: 269 nB", text)

    def test_ergebnisliste_zeigt_stechen_offen_und_nach_stechen(self):
        # S1 (Marco 03.10.2026).
        a = self._dk_mit_vollen_punkten("Erster", 1)
        b = self._dk_mit_vollen_punkten("Zweiter", 2)
        pfad = self._pfad("ergebnisliste_stechen.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertEqual(text.count("1. von 2 (Stechen offen)"), 2)
        setze_stechen_sieger(self.conn, b, [a, b])
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertIn("1. von 2 (nach Stechen)", text)
        self.assertIn("2. von 2", text)

    def test_ergebnisliste_ab_neuer_po_ohne_stechen(self):
        # PO1 (PO_01012027.md): Veranstaltung ab 01.01.2027 -> beide 1., kein Vermerk.
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2027-01-02", ort="Köppern")
        a = self._dk_mit_vollen_punkten("Erster", 1)
        b = self._dk_mit_vollen_punkten("Zweiter", 2)
        setze_stechen_sieger(self.conn, b, [a, b])
        pfad = self._pfad("ergebnisliste_neue_po.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        self.assertEqual(text.count("1. von 2"), 2)
        self.assertNotIn("Stechen", text)

    def test_ergebnisliste_platz_spalte_disq_statt_nb(self):
        # UX-Test 02.10.2026, K3.
        tid = self._dk_mit_vollen_punkten("Disqualifiziert", 1)
        setze_ergebnis_status(self.conn, tid, disqualifiziert=True, abbruch=False)
        pfad = self._pfad("ergebnisliste_disq.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        woerter = _text(pfad).split()
        self.assertIn("Disq.", woerter)
        self.assertNotIn("nB", woerter)

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_lange_listen_beginnen_auf_der_ersten_seite(self):
        """Verifikation 24.12.2026: Ab 22 Startern einer Prüfung standen auf Seite 1 nur Titel und Fußzeile."""
        for i in range(1, 61):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Starter{i:02d}", vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld",
                startnummer=i))
            if i not in (22, 60):
                continue
            pfad = self._pfad(f"leer_{i}.pdf")
            pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, pfad)
            texte = [seite.extract_text() for seite in PdfReader(pfad).pages]
            zeilen = [t.count("Starter") for t in texte]
            self.assertGreaterEqual(zeilen[0], 18, zeilen)
            self.assertEqual(sum(zeilen), i)
            self.assertTrue(all("Gesamtpunkte" in t for t in texte))  # Kopfzeile auf jeder Seite
        # Die Ergebnisliste mit fertigen und mit nur offenen Starts.
        pfad = self._pfad("offen.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        self.assertIn("Starter01", PdfReader(pfad).pages[0].extract_text())
        for t in list_teilnehmer(self.conn):
            eintragen_ergebnis(self.conn, t["id"], "Trümmerfeld", suche=50, anzeige=30)
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        texte = [seite.extract_text() for seite in PdfReader(pfad).pages]
        self.assertGreater(texte[0].count("Starter"), 10)
        self.assertEqual(sum(t.count("Starter") for t in texte), 60)

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_checkliste_mit_langer_kategorie_beginnt_auf_der_ersten_seite(self):
        from unittest.mock import patch

        import checkliste

        kategorie = checkliste.Kategorie("lang", "Lange Kategorie", True, tuple(
            checkliste.Punkt(f"p{i}", f"Punkt Nummer {i:03d}", True) for i in range(60)))
        pfad = self._pfad("checkliste_lang.pdf")
        with patch("checkliste.struktur", return_value=[kategorie]):
            pdf_export.erstelle_checkliste_pdf(self.conn, pfad)
        texte = [seite.extract_text() for seite in PdfReader(pfad).pages]
        self.assertIn("Punkt Nummer 000", texte[0])
        self.assertEqual(sum(t.count("Punkt Nummer") for t in texte), 60)

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_ergebnislisten_keine_ueberschrift_allein_am_seitenende(self):
        """UX-Test 24.12.2026: Im leeren Formular stand „Fläche LK 1“ allein unten auf Seite 1. Je zusätzlichem
        Starter rutscht die zweite Überschrift eine Zeile tiefer, einmal davon genau an das Seitenende."""
        for i in range(1, 26):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Trümmer{i}", vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld",
                startnummer=i))
            if i == 1:
                for nr in (90, 91):
                    add_teilnehmer(self.conn, NeuerTeilnehmer(
                        nachname=f"Zuletzt{nr}", vorname="A", rufname_hund="H", art="ED", stufe=1,
                        disziplin="Flächensuche", startnummer=nr))
            for name, erstellen in (("leer", pdf_export.erstelle_leere_ergebnisliste_pdf),
                                    ("ergebnis", pdf_export.erstelle_ergebnisliste_pdf)):
                pfad = self._pfad(f"{name}_{i}.pdf")
                erstellen(self.conn, pfad)
                for nr, seite in enumerate(PdfReader(pfad).pages, start=1):
                    text = seite.extract_text()
                    if "Fläche LK 1" in text:
                        self.assertIn("Zuletzt90", text, f"{name}, {i} Starter, Seite {nr}")

    def _starter(self, nr, stufe=1, **felder):
        return add_teilnehmer(self.conn, NeuerTeilnehmer(**{
            "nachname": f"Starter{nr:03d}", "vorname": "A", "rufname_hund": "H", "art": "ED", "stufe": stufe,
            "disziplin": "Trümmerfeld", "startnummer": nr, **felder}))

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_listen_enden_nie_mit_einer_leeren_seite(self):
        """Prüfung 25.12.2026: Der Abstand nach der letzten Tabelle passte bei bestimmten Starterzahlen nicht mehr auf
        die Seite, dann kam eine Seite nur mit der Fußzeile. Je ein Bereich um das Seitenende."""
        faelle = [  # Liste, Richter, Klassen, mit Ergebnis, Starterzahlen um das Seitenende
            (pdf_export.erstelle_leere_ergebnisliste_pdf, None, 1, False, range(18, 23)),
            (pdf_export.erstelle_leere_ergebnisliste_pdf, None, 2, False, (18, 41)),
            (pdf_export.erstelle_ergebnisliste_pdf, None, 1, True, range(34, 39)),
            (pdf_export.erstelle_ergebnisliste_pdf, "Rita Muster", 1, True, range(73, 78)),
        ]
        for nr, (erstellen, richter, klassen, ergebnis, zahlen) in enumerate(faelle):
            self.conn.execute("DELETE FROM teilnehmer")
            set_veranstaltung(self.conn, verein="Musterverein", datum="2027-01-09", ort="Musterstadt",
                              wertungsrichter_1=richter)
            for n in range(1, max(zahlen) + 1):
                tid = self._starter(n, stufe=1 + n % klassen)
                if ergebnis:
                    eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche=50, anzeige=30)
                if n not in zahlen:
                    continue
                pfad = self._pfad(f"ende_{nr}.pdf")
                erstellen(self.conn, pfad)
                letzte = PdfReader(pfad).pages[-1].extract_text()
                self.assertIn("A Starter" if ergebnis else "Starter", letzte, f"{erstellen.__name__}, {n} Starter")

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_ergebnisliste_nennt_den_zwischenstand(self):
        """UX-Test 12/2026: Eine Liste mit offenen Starts sah aus wie die endgültige."""
        pfad = self._pfad("zwischenstand.pdf")

        def text(leistungsklasse=None):
            pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad, leistungsklasse)
            return " ".join(_text(pfad).split())

        eins, zwei, drei = self._starter(1), self._starter(2), self._starter(3, stufe=2)
        self.assertIn("Zwischenstand – es fehlen noch 3 Ergebnisse", text())
        self.assertLess(text().index("Zwischenstand"), text().index("Trümmer LK 1"))
        eintragen_ergebnis(self.conn, eins, "Trümmerfeld", suche=50, anzeige=30)
        eintragen_ergebnis(self.conn, drei, "Trümmerfeld", suche=50, anzeige=30)
        self.assertIn("Zwischenstand – es fehlt noch 1 Ergebnis", text())
        self.assertNotIn("Zwischenstand", text("Trümmer LK 2"))  # nur die gedruckte Prüfung zählt
        eintragen_ergebnis(self.conn, zwei, "Trümmerfeld", suche=50, anzeige=30)
        self.assertNotIn("Zwischenstand", text())

    def test_mit_ueberschrift_haelt_nur_zusammen_was_noetig_ist(self):
        """`ganz_bis` und der Zweig für lange Absätze: Reserviert werden Überschrift und zwei Zeilen der Tabelle bzw.
        drei Zeilen des Absatzes; bis `ganz_bis` bleibt alles zusammen."""
        from reportlab.pdfgen.canvas import Canvas
        from reportlab.platypus import Paragraph, Table

        def hoehe(letztes, **grenzen):
            block = pdf_export._MitUeberschrift(Paragraph("Titel", pdf_export._ABSCHNITT), letztes, **grenzen)
            block.canv = Canvas(self._pfad("hoehe.pdf"))
            block.wrap(400, 700)
            return block._H

        def tabelle(zeilen):
            return Table([["x"]] * zeilen, rowHeights=20, repeatRows=1)

        titel = hoehe(tabelle(1)) - 20
        self.assertAlmostEqual(hoehe(tabelle(3)), titel + 60)
        self.assertAlmostEqual(hoehe(tabelle(20)), titel + 60)
        self.assertAlmostEqual(hoehe(tabelle(20), ganz_bis=1000), titel + 400)
        self.assertAlmostEqual(hoehe(tabelle(20), ganz_bis=titel + 399), titel + 60)

        stil = pdf_export._TEXT
        kurz, lang = hoehe(Paragraph("Wort", stil)), hoehe(Paragraph("Wort " * 1000, stil))
        self.assertAlmostEqual(lang, kurz + 2 * stil.leading)

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_leere_ergebnisliste_lange_pruefung_beginnt_bei_der_ueberschrift(self):
        """Passt eine Prüfung nicht auf eine Seite, steht die Überschrift trotzdem bei der ersten Zeile."""
        for i in range(1, 61):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"Starter{i:02d}", vorname="A", rufname_hund="H", art="ED", stufe=1,
                disziplin="Trümmerfeld" if i <= 5 else "Flächensuche", startnummer=i))
        pfad = self._pfad("leer_lang.pdf")
        pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, pfad)
        texte = [seite.extract_text() for seite in PdfReader(pfad).pages]
        (mit_titel,) = [t for t in texte if "Fläche LK 1" in t]
        self.assertIn("Starter06", mit_titel)
        self.assertEqual(sum(t.count("Starter") for t in texte), 60)

    def test_statistik_zaehlt_jugendliche_getrennt(self):
        # Nutzerwunsch (21.09., Rückmeldung "Statistik/Jugendliche"): Teilnehmer, die zum
        # Prüfungsdatum noch unter 18 Jahre alt sind, werden in einer eigenen Zusatztabelle
        # gezählt - unabhängig vom erreichten Prädikat.
        set_veranstaltung(self.conn, verein="Verein", datum="2026-09-19", ort="Ort")
        jugendlich = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Jung", vorname="J", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, geburtsdatum="2009-09-20"))  # am 19.09.2026 noch 16
        eintragen_ergebnis(self.conn, jugendlich, "Trümmerfeld", suche=58, anzeige=38)
        erwachsen = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Alt", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2, geburtsdatum="2000-01-01"))
        eintragen_ergebnis(self.conn, erwachsen, "Trümmerfeld", suche=58, anzeige=38)
        ohne_geburtsdatum = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Unbekannt", vorname="U", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=3))
        eintragen_ergebnis(self.conn, ohne_geburtsdatum, "Trümmerfeld", suche=58, anzeige=38)

        pfad = self._pfad("statistik_jugendliche.pdf")
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        text = _text(pfad)

        self.assertIn("Jugendliche", text)
        # Nur EIN Jugendlicher wurde gezählt (Alt und Unbekannt zählen nicht mit) - die
        # Namen selbst erscheinen (wie bei der Prädikat-Matrix) nicht in der PDF, deshalb
        # hier indirekt über die Werte-Zeile der Jugendlichen-Tabelle (12 Spalten, davon
        # genau eine "1") geprüft.
        jugend_index = text.index("Anzahl")
        werte_zeile = text[jugend_index:].split("Stand ")[0]  # ohne Fußzeile
        self.assertEqual(werte_zeile.count("1"), 1)

    def test_statistik_ohne_teilnehmer_erzeugt_leere_matrix_statt_fehler(self):
        pfad = self._pfad("statistik_leer.pdf")
        pdf_export.erstelle_statistik_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Prädikat", text)

    def test_pruefungsleitung_uebersicht_zeigt_stammdaten_und_gebuehr_je_art(self):
        set_veranstaltung(
            self.conn, verein="SGV Köppern e.V.", datum="2026-09-19", ort="Köppern",
            pruefungsgebuehr_ed="12,00", pruefungsgebuehr_dk="18,00",
        )
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Schurig", vorname="Sandra", rufname_hund="Molly", verein="HSV Trailfreunde",
            chip_nr="276095300089410", art="DK", stufe=1, startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Moebus", vorname="Reni", rufname_hund="Rex", verein="SGV Köppern e.V.",
            chip_nr="981189900092729", art="ED", stufe=3, disziplin="Behältnisstrecke", startnummer=2))

        pfad = self._pfad("pruefungsleitung.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)

        self.assertIn("Übersicht für Prüfungsleitung", text)
        self.assertIn("Schurig", text)
        self.assertIn("276095300089410", text)
        self.assertIn("18,00 €", text)  # DK-Gebühr
        self.assertIn("Moebus", text)
        self.assertIn("12,00 €", text)  # ED-Gebühr
        # Nutzerwunsch (21.09.): "Abgabe Sportbeitrag" wurde ersatzlos entfernt, "Kontrolle
        # Impfpass erledigt?" ist jetzt die digitale Spalte "Impfpass gültig bis" (siehe
        # eigener Test unten für die Datums-/Hervorhebungslogik). "bezahlt?" selbst wird
        # weiterhin aus dem gepflegten Bezahlt-Status befüllt; beide Teilnehmer hier sind
        # (Standardwert) noch nicht als bezahlt markiert, also erscheint dort noch kein "Ja".
        self.assertIn("bezahlt?", text)
        self.assertIn("Impfpass", text)
        self.assertIn("gültig bis", text)
        self.assertNotIn("Kontrolle", text)
        self.assertNotIn("Sportbeitrag", text)
        self.assertNotIn("Ja", text)
        self.assertNotIn("Nein", text)

    def test_pruefungsleitung_uebersicht_zeigt_impfpass_datum(self):
        # Nutzerwunsch (21.09.): digitaler Impfpass mit Datum statt leerem Ankreuzfeld -
        # aus dem bestehenden Stammdatenfeld tollwutimpfung_bis befüllt (siehe
        # Modulkommentar in pdf_export.py). Drei Fälle: gültig (nach dem Prüfungstag),
        # abgelaufen (vor dem Prüfungstag) und gar nicht hinterlegt.
        set_veranstaltung(self.conn, verein="Verein", datum="2026-09-19", ort="Ort")
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Gueltig", vorname="G", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, tollwutimpfung_bis="2027-01-01"))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Abgelaufen", vorname="A", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2, tollwutimpfung_bis="2026-01-01"))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Unbekannt", vorname="U", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=3))

        pfad = self._pfad("pruefungsleitung_impfpass.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = _text(pfad)

        self.assertIn("01.01.2027", text)  # gültig, im kurzen TT.MM.JJJJ-Format
        self.assertIn("01.01.2026", text)  # abgelaufen, wird trotzdem angezeigt
        self.assertIn("–", text)  # kein Datum hinterlegt

    def test_pruefungsleitung_uebersicht_zeigt_bezahlt_status(self):
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Bezahlt", vorname="B", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1, bezahlt=True))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Offen", vorname="O", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=2, bezahlt=False))
        pfad = self._pfad("pruefungsleitung_bezahlt.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Bezahlt", text)
        self.assertIn("Ja", text)

    def test_pruefungsleitung_uebersicht_ohne_gebuehr_zeigt_leeres_feld(self):
        # Noch keine Prüfungsgebühr in den Veranstaltungsdaten hinterlegt.
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Wartend", vorname="C", rufname_hund="H", art="ED", stufe=1,
            disziplin="Trümmerfeld", startnummer=1))
        pfad = self._pfad("pruefungsleitung_ohne_gebuehr.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Wartend", text)
        self.assertNotIn("€", text)
        self.assertIn("Ohne Betrag gezählt: 1 Start,", " ".join(text.split()))

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_pruefungsleitung_uebersicht_mit_startnummern_und_summen(self):
        """UX-Test 12/2026: Startnummern und Summen; bezahlte Absagen zählen mit (25.12.2026)."""
        set_veranstaltung(self.conn, verein="Musterverein", datum="2027-01-09", pruefungsgebuehr_ed="12,50 €",
                          pruefungsgebuehr_dk="18")
        self._starter(71, bezahlt=True)
        self._starter(72, bezahlt=True, art="DK", disziplin=None)
        self._starter(73)
        setze_keine_teilnahme(self.conn, self._starter(74, bezahlt=True), True)
        setze_keine_teilnahme(self.conn, self._starter(75), True)
        pfad = self._pfad("pruefungsleitung_summen.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        for teil in ("71 Starter071", "Bezahlt 3 43,00 €", "Offen 1 12,50 €", "Gesamt 4 55,50 €",
                     "Unter „Bezahlt“ und „Gesamt“ sind 12,50 € von 1 Absage.", "Nicht bezahlte Absagen zählen nicht mit."):
            self.assertIn(teil, text)
        self.assertNotIn("Ohne Betrag", text)

        set_veranstaltung(self.conn, verein="Musterverein", datum="2027-01-09", pruefungsgebuehr_ed="nach Absprache",
                          pruefungsgebuehr_dk="18")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        text = " ".join(_text(pfad).split())
        for teil in ("Bezahlt 3 18,00 €", "Offen 1 –", "Gesamt 4 18,00 €", "Ohne Betrag gezählt: 3 Starts,",
                     "„Bezahlt“ und „Gesamt“ zählen 1 Absage mit."):
            self.assertIn(teil, text)

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_pruefungsleitung_summen_nur_unbezahlte_absagen(self):
        set_veranstaltung(self.conn, verein="Musterverein", datum="2027-01-09", pruefungsgebuehr_ed="12")
        setze_keine_teilnahme(self.conn, self._starter(1), True)
        pfad = self._pfad("nur_absagen.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        self.assertIn("Bezahlt 0 0,00 € Offen 0 0,00 € Gesamt 0 0,00 €", " ".join(_text(pfad).split()))

    @unittest.skipUnless(PdfReader, "pypdf nicht installiert")
    def test_pruefungsleitung_summen_gegen_eigene_rechnung(self):
        zufall = random.Random(25)
        set_veranstaltung(self.conn, verein="Musterverein", datum="2027-01-09", pruefungsgebuehr_ed="12,50",
                          pruefungsgebuehr_dk="1.018,05 €")
        cent = {"ED": 1250, "DK": 101805}
        for nr in range(1, 31):
            self._starter(nr)
        for _runde in range(12):
            soll = dict.fromkeys(("Bezahlt", "Offen", "Gesamt", "Absagen"), (0, 0))

            def zaehlen(name, art):
                soll[name] = (soll[name][0] + 1, soll[name][1] + cent[art])

            for t in list_teilnehmer(self.conn):
                art, bezahlt, weg = zufall.choice(("ED", "DK")), zufall.random() < 0.5, zufall.random() < 0.3
                self.conn.execute("UPDATE teilnehmer SET art=?, disziplin=?, bezahlt=? WHERE id=?",
                                  (art, "Trümmerfeld" if art == "ED" else None, int(bezahlt), t["id"]))
                setze_keine_teilnahme(self.conn, t["id"], weg)
                if bezahlt or not weg:
                    zaehlen("Bezahlt" if bezahlt else "Offen", art)
                    zaehlen("Gesamt", art)
                if bezahlt and weg:
                    zaehlen("Absagen", art)
            pfad = self._pfad("summen_zufall.pdf")
            pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
            text = " ".join(_text(pfad).split())

            def euro(betrag):
                return f"{betrag // 100:,}".replace(",", ".") + f",{betrag % 100:02} €"

            for name in ("Bezahlt", "Offen", "Gesamt"):
                self.assertIn(f"{name} {soll[name][0]} {euro(soll[name][1])}", text)
            anzahl, betrag = soll["Absagen"]
            if anzahl:
                self.assertIn(f"sind {euro(betrag)} von {anzahl} Absage", text)

    def test_pruefungsleitung_uebersicht_ohne_teilnehmer_zeigt_hinweis(self):
        pfad = self._pfad("pruefungsleitung_leer.pdf")
        pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Keine Teilnehmer erfasst.", text)

    def test_chipnummernliste_zeigt_start_nr_name_hund_und_chip_nr_sortiert_nach_startnummer(self):
        # Nutzerwunsch (21.09.): eigener, kompakter Export nur mit Start-Nr./Name/Hund/
        # Chip-Nr., sortiert nach Startnummer (Anwendungsfall: Abgleich am Prüfungstag,
        # z.B. an einer Chip-Scanner-Station) - bewusst unabhängig von der "Übersicht für
        # Prüfungsleitung" (die nach Name sortiert).
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Zweiter", vorname="Z", rufname_hund="Rex",
            chip_nr="981189900092729", art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=2))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Erster", vorname="E", rufname_hund="Molly",
            chip_nr="276095300089410", art="DK", stufe=1, startnummer=1))

        pfad = self._pfad("chipliste.pdf")
        pdf_export.erstelle_chipnummernliste_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)

        self.assertIn("Chipnummernliste", text)
        self.assertIn("Erster", text)
        self.assertIn("276095300089410", text)
        self.assertIn("Molly", text)
        self.assertIn("Zweiter", text)
        self.assertIn("981189900092729", text)
        # Nach Startnummer sortiert: Start-Nr. 1 (Erster) muss VOR Start-Nr. 2 (Zweiter)
        # im extrahierten Text erscheinen, obwohl "Zweiter" alphabetisch vor "Erster"
        # zuerst angelegt wurde.
        self.assertLess(text.index("Erster"), text.index("Zweiter"))

    def _chipliste_kaestchen(self, pfad):
        """Je Seite die linken unteren Ecken der Kästchen: vier Linien der Kantenlänge aus pdf_export."""
        kante = pdf_export._CHIPLISTE_KASTEN
        seiten = []
        for seite in PdfReader(pfad).pages:
            waagerecht, senkrecht, start = set(), set(), [None]

            def merken(op, args, cm, _tm, waagerecht=waagerecht, senkrecht=senkrecht, start=start):
                if op not in (b"m", b"l"):
                    return
                punkt = (cm[4] + float(args[0]), cm[5] + float(args[1]))
                if op == b"l":
                    dx, dy = (abs(p - s) for p, s in zip(punkt, start[0]))
                    ecke = tuple(round(min(p, s)) for p, s in zip(punkt, start[0]))
                    if abs(dx - kante) < 0.1 and dy < 0.1:
                        waagerecht.add(ecke)
                    elif abs(dy - kante) < 0.1 and dx < 0.1:
                        senkrecht.add(ecke)
                start[0] = punkt
            seite.extract_text(visitor_operand_before=merken)
            seiten.append(sorted(waagerecht & senkrecht))
        return seiten

    def test_chipnummernliste_hat_je_start_ein_leeres_kaestchen_geprueft(self):
        """Marco 27.12.2026: rechts eine Spalte „Geprüft“ zum Abhaken, auch auf Folgeseiten und bei langen Namen."""
        for nr in range(1, 61):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname="Musterfrau-Langenamen-Beispielhausen" if nr % 7 == 0 else f"Muster{nr}", vorname="Vorname",
                rufname_hund=f"Hund{nr}", chip_nr=None if nr == 5 else f"9811{nr:011d}", art="ED", stufe=1,
                disziplin="Trümmerfeld", startnummer=nr))
        pfad = self._pfad("chipliste_kaestchen.pdf")
        pdf_export.erstelle_chipnummernliste_pdf(self.conn, pfad)
        seiten = PdfReader(pfad).pages
        self.assertGreater(len(seiten), 1)
        kaestchen = self._chipliste_kaestchen(pfad)
        self.assertEqual(sum(map(len, kaestchen)), 60)
        self.assertEqual(pdf_export._chipliste_kaestchen()._cellvalues, [[""]])  # leer zum Abhaken
        for seite, gefunden in zip(seiten, kaestchen):
            self.assertIn("Geprüft", seite.extract_text())
            self.assertEqual(len({x for x, _y in gefunden}), 1)  # eine Spalte untereinander
            self.assertGreater(gefunden[0][0], float(seite.mediabox.width) * 0.75)  # ganz rechts
            self.assertLess(gefunden[0][0] + pdf_export._CHIPLISTE_KASTEN, float(seite.mediabox.width) - 15)

    def test_chipnummernliste_ohne_startnummer_stuerzt_nicht_ab(self):
        # Die Startnummer ist optional (INTEGER UNIQUE, kann NULL sein) - ein Teilnehmer
        # ohne Startnummer darf die Sortierung nicht mit einem TypeError abbrechen lassen.
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="OhneStartnummer", vorname="O", rufname_hund="H",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=None))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="MitStartnummer", vorname="M", rufname_hund="H",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))

        pfad = self._pfad("chipliste_ohne_startnummer.pdf")
        pdf_export.erstelle_chipnummernliste_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("OhneStartnummer", text)
        self.assertIn("MitStartnummer", text)
        self.assertEqual([len(k) for k in self._chipliste_kaestchen(pfad)], [2])

    def test_chipnummernliste_ohne_teilnehmer_zeigt_hinweis(self):
        pfad = self._pfad("chipliste_leer.pdf")
        pdf_export.erstelle_chipnummernliste_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Keine Teilnehmer erfasst.", text)

    def test_leistungsrichter_bedarf_berechnet_einheiten_und_richterzahl(self):
        # 2x DK (je 3 Suchen) + 2x ED (je 1 Suche) = 8 Suchen -> 1 Richter (36/Richter).
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="A", vorname="A", rufname_hund="H", art="DK", stufe=1, startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="B", vorname="B", rufname_hund="H", art="DK", stufe=1, startnummer=2))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="C", vorname="C", rufname_hund="H", art="ED", stufe=2,
            disziplin="Trümmerfeld", startnummer=3))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="D", vorname="D", rufname_hund="H", art="ED", stufe=3,
            disziplin="Behältnisstrecke", startnummer=4))

        pfad = self._pfad("leistungsrichter.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Richter-Bedarf", text)
        # Wörter wie in der Ansicht „Richter & Behältnisse“ (Marco 24.12.2026).
        flach = " ".join(text.split())
        for satz in ("Eine Einzeldisziplin (ED) ist eine Suche, ein Dreikampf (DK) sind drei. Ein Richter darf "
                     "höchstens 36 einzelne Suchen an einem Prüfungstag richten.",
                     "Prüfung Starts Suchen je Start Suchen", "DK LK 1 2 3 6",
                     "Einzelne Suchen: 8 (höchstens 36 je Richter)", "Richter mindestens nötig: 1"):
            self.assertIn(satz, flach)
        self.assertNotRegex(text, "Teilnehmer|Einheit|einheit|Abteilung|Benötigte Richter")
        # R18: alle vier Prüfungen haben weniger als 8 Starts.
        self.assertIn("Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: ED LK 2 (1), ED LK 3 (1), "
                      "DK LK 1 (2).", flach)  # B6: Wortlaut wie im Reiter Übersicht

    def test_leistungsrichter_bedarf_rundet_auf(self):
        # 13x DK = 39 Suchen -> über 36, also 2 Richter benötigt (aufgerundet).
        for i in range(13):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"T{i}", vorname="X", rufname_hund="H", art="DK", stufe=1, startnummer=i + 1))
        pfad = self._pfad("leistungsrichter_aufrunden.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Einzelne Suchen: 39 (", text)
        self.assertIn("Richter mindestens nötig: 2", text)

    def test_leistungsrichter_bedarf_ohne_teilnehmer_zeigt_null(self):
        pfad = self._pfad("leistungsrichter_leer.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Keine Starts erfasst.", text)
        self.assertIn("Einzelne Suchen: 0 (", text)
        self.assertNotIn("Prüfungsordnung", text)
        self.assertIn("Richter mindestens nötig: 0", text)
        # Die Behältnisse erscheinen auch ohne Teilnehmer, dann mit Nullen und ohne die Fälle der LK 3.
        zeilen = " ".join(text.split())
        self.assertIn("Vorgeschlagene Anzahl Behältnisse", zeilen)
        self.assertIn("LK 3 0 0 0 0 0", zeilen)
        self.assertNotIn("LK 3 hängt davon ab", zeilen)
        self.assertIn("Alle Klassen zusammen: 0 Behältnisse", zeilen)

    def test_leistungsrichter_bedarf_zeigt_behaeltnis_bedarf(self):
        # Abgenommenes Beispiel vom 25.09.: LK1 2, LK2 3, LK3 4 Teilnehmer mit
        # Behältnisstrecke (ED Behältnis + DK), ED Trümmerfeld zählt nicht mit.
        startnummer = 1
        for stufe, art, disziplin in [
            (1, "ED", "Behältnisstrecke"), (1, "DK", None),
            (2, "ED", "Behältnisstrecke"), (2, "ED", "Behältnisstrecke"), (2, "DK", None),
            (3, "ED", "Behältnisstrecke"), (3, "ED", "Behältnisstrecke"), (3, "DK", None), (3, "DK", None),
            (3, "ED", "Trümmerfeld"),
        ]:
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"T{startnummer}", vorname="X", rufname_hund="H", art=art, stufe=stufe,
                disziplin=disziplin, startnummer=startnummer))
            startnummer += 1
        pfad = self._pfad("leistungsrichter_behaeltnisse.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        zeilen = " ".join(_text(pfad).split())
        for text in ("Vorgeschlagene Anzahl Behältnisse", "13 bis 17", "Jede Klasse braucht eigene Behältnisse",
                     "in vorhandenen Behältnissen 13", "separat, gleiche Suchgegenstände 14",
                     "separat, unterschiedliche Suchgegenstände 17", "LK 1 2 5 2 0 7", "LK 2 3 7 3 0 10",
                     "LK 3, separat, unterschiedliche Suchgegenstände 4 9 4 4 17",
                     "(Material-/baugleicher Gegenstand)", "richten sich nach dem Suchgegenstand",
                     "Auf der Strecke stehen gleichzeitig nur 6 (LK 1), 8 (LK 2), 10 (LK 3) Behältnisse.",
                     "Alle Klassen zusammen: 30, 31 oder 34 Behältnisse, je nach Verleitung in LK 3"):
            self.assertIn(text, zeilen)
        self.assertNotIn("(materialähnliche Gegenstände)", zeilen)
        # Ganz unten auf der Seite steht die Gesamtzahl (hebt „keine Gesamtzeile“ vom 25.09.2026 auf).
        self.assertRegex(zeilen, r"je nach Verleitung in LK 3 Stand [\d.]+ [\d:]+, Seite 2 von 2$")

        # PO6: ab 01.01.2027 drei Verleitungen in LK 3.
        set_veranstaltung(self.conn, verein="Testverein", datum="2027-01-01", ort="Testort")
        pfad = self._pfad("leistungsrichter_behaeltnisse_neue_po.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        zeilen = " ".join(_text(pfad).split())
        for text in ("13 bis 25", "in vorhandenen Behältnissen 13", "separat, gleiche Suchgegenstände 16",
                     "separat, unterschiedliche Suchgegenstände 25",
                     "(materialähnliche Gegenstände)", "richten sich nach dem Suchgegenstand", "LK 1 2 5 2 0 7",
                     "Alle Klassen zusammen: 30, 33 oder 42 Behältnisse"):
            self.assertIn(text, zeilen)
        self.assertNotIn("baugleich", zeilen)

        # Unlesbares Datum: alte PO.
        self.conn.execute("UPDATE veranstaltung SET datum = ?", ("kein Datum",))
        self.conn.commit()
        pfad = self._pfad("leistungsrichter_behaeltnisse_ohne_datum.pdf")
        pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad)
        self.assertIn("13 bis 17", " ".join(_text(pfad).split()))

    def test_leistungsrichter_bedarf_bleibt_in_den_seitenraendern(self):
        """Alle Tabellen höchstens so breit wie der Satzspiegel (C13: die erste ragte in den Rand), und jeder
        Text der Aufschlüsselung passt in seine Spalte."""
        from unittest import mock
        from reportlab.lib.units import mm
        from reportlab.pdfbase.pdfmetrics import stringWidth
        from db import BEHAELTNIS_BEDARF_SPALTEN, behaeltnis_bedarf, behaeltnis_bedarf_zeilentexte
        for i in range(60):
            add_teilnehmer(self.conn, NeuerTeilnehmer(
                nachname=f"T{i}", vorname="X", rufname_hund="H", art="DK", stufe=i % 3 + 1, startnummer=i + 1))
        breiten = []
        echt = pdf_export.Table

        def tabelle(daten, colWidths=None, **kw):
            breiten.append(sum(colWidths))
            return echt(daten, colWidths=colWidths, **kw)

        with mock.patch.object(pdf_export, "Table", tabelle):
            pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, self._pfad("bedarf_rand.pdf"))
        self.assertEqual(len(breiten), 4)
        for breite in breiten:
            self.assertLessEqual(round(breite, 3), round(174 * mm, 3))
        for neue_po in (False, True):
            zeilen = [behaeltnis_bedarf_zeilentexte(z) for z in behaeltnis_bedarf({1: 300, 2: 300, 3: 300}, neue_po)["zeilen"]]
            for texte, schrift, groesse in [(BEHAELTNIS_BEDARF_SPALTEN, pdf_export._SCHRIFT_FETT, 8.5),
                                            *((z, pdf_export._SCHRIFT, 9) for z in zeilen)]:
                for text, breite in zip(texte, pdf_export.BEHAELTNIS_BEDARF_PDF_SPALTEN):
                    self.assertLessEqual(stringWidth(text, schrift, groesse) + 12, breite, text)

    def test_zeitplan_pdf_zeigt_seite_je_richter_mit_start_und_endzeiten(self):
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-09-19", zeitplan_start="09:00")
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda", verein="SGV Köppern e.V.",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Berger", vorname="Uwe", rufname_hund="Findus", verein="SGV Köppern e.V.",
            art="ED", stufe=3, disziplin="Flächensuche", startnummer=2))
        r1 = add_zeitplan_richter(self.conn, name="Herr Meier")
        r2 = add_zeitplan_richter(self.conn, name="Frau Schmidt")
        add_zeitplan_pruefungsblock(self.conn, r1, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=8)
        add_zeitplan_pruefungsblock(self.conn, r2, art="ED", stufe=3, disziplin="Flächensuche", dauer_minuten=12)

        pfad = self._pfad("zeitplan.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        reader = PdfReader(pfad)
        self.assertEqual(len(reader.pages), 2)  # eine Seite je Richter

        text = _text(pfad)
        self.assertIn("Zeitplan – Herr Meier", text)
        self.assertIn("Zeitplan – Frau Schmidt", text)
        self.assertIn("Holst, Katrin", text)
        self.assertIn("Berger, Uwe", text)
        self.assertIn("09:00", text)
        self.assertIn("09:08", text)  # Ende des ersten (einzigen) Blocks bei Herr Meier
        self.assertIn("09:12", text)  # Ende des Blocks bei Frau Schmidt (12 Minuten)

    def test_zeitplan_pdf_pause_verschiebt_folgende_startzeit(self):
        set_veranstaltung(self.conn, verein="V", datum="2026-09-19", zeitplan_start="09:00")
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Holst", vorname="Katrin", rufname_hund="Freda",
            art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=1))
        add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Berger", vorname="Uwe", rufname_hund="Findus",
            art="DK", stufe=2, startnummer=2))
        rid = add_zeitplan_richter(self.conn, name="Herr Meier")
        add_zeitplan_pause(self.conn, rid, dauer_minuten=15, bezeichnung="Kaffeepause")
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)

        pfad = self._pfad("zeitplan_pause.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Kaffeepause", text)
        self.assertIn("09:15", text)  # Ende der Pause = Beginn des anschließenden Blocks
        self.assertIn("09:25", text)  # Ende des Prüfungsblocks nach der Pause

    def test_zeitplan_pdf_ohne_richter_zeigt_hinweis(self):
        pfad = self._pfad("zeitplan_leer.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        self.assertTrue(os.path.exists(pfad))
        text = _text(pfad)
        self.assertIn("Zeitplan", text)
        self.assertIn("keine Richter", text)

    def test_zeitplan_pdf_richter_ohne_eintraege_zeigt_hinweis(self):
        add_zeitplan_richter(self.conn, name="Herr Ohne Plan")
        pfad = self._pfad("zeitplan_richter_leer.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertNotIn("Herr Ohne Plan", text)
        self.assertIn("Noch keine Prüfungsblöcke/Pausen eingeplant", text)

    def test_zeitplan_pdf_laesst_richter_ohne_eintraege_weg(self):
        # Nachtest 2 (N7): ein leerer „Richter 4“ stand sonst als eigene Seite darin.
        rid = add_zeitplan_richter(self.conn, name="Herr Meier")
        add_zeitplan_richter(self.conn, name="Richter 4")
        add_zeitplan_pause(self.conn, rid, dauer_minuten=15, bezeichnung="Kaffeepause")
        pfad = self._pfad("zeitplan_ohne_leere.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        self.assertEqual(len(PdfReader(pfad).pages), 1)
        text = _text(pfad)
        self.assertIn("Herr Meier", text)
        self.assertNotIn("Richter 4", text)

    def test_zeitplan_pdf_block_ohne_teilnehmer_zeigt_hinweiszeile(self):
        # Ein angelegter, aber noch leerer Prüfungsblock darf nicht spurlos aus der PDF
        # verschwinden (siehe db.berechne_zeitplan - Platzhalterzeile mit teilnehmer=None).
        rid = add_zeitplan_richter(self.conn, name="Herr Meier")
        add_zeitplan_pruefungsblock(self.conn, rid, art="ED", stufe=1, disziplin="Trümmerfeld", dauer_minuten=10)
        pfad = self._pfad("zeitplan_block_leer.pdf")
        pdf_export.erstelle_zeitplan_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Trümmer LK 1", text)  # Nachtest 2 (N5): Bezeichnung wie im Anmeldeformular
        self.assertIn("noch keine Teilnehmer gemeldet", text)

    def test_dq_eintrag_auf_dem_bogen_nach_pruefungsdatum(self):
        """QS-Befund 15.12.2026: bis 31.12.2026 der Eintrag der bisherigen PO („…unsportlichen Verhaltens“),
        ab 01.01.2027 der der neuen PO („…des Hundeführers“) - auf dem DK- und dem ED-Bogen."""
        nr = 300
        for datum, mit_hf in (("2026-12-31", False), ("2027-01-01", True)):
            set_veranstaltung(self.conn, verein="Testverein", datum=datum, ort="Testort")
            for art in ("DK", "ED"):
                with self.subTest(datum=datum, art=art):
                    nr += 1
                    tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
                        nachname="Muster", vorname="Ina", rufname_hund="Rex", art=art, stufe=1, startnummer=nr,
                        disziplin=None if art == "DK" else "Trümmerfeld"))
                    setze_ergebnis_status(self.conn, tid, True, False, dq_grund="fehlverhalten_hf")
                    pfad = self._pfad(f"dq_eintrag_{nr}.pdf")
                    pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
                    text = " ".join(" ".join(s.extract_text() for s in PdfReader(pfad).pages).split())
                    self.assertIn("unsportlichen Verhaltens", text)
                    self.assertEqual("Hundeführers" in text, mit_hf)

    def test_abbruch_ohne_grund_nach_po(self):
        """PO4 (Marco 15.12.2026): ab der neuen PO ist auch ein Abbruch ohne Grund eine Teilbewertung (Eintrag
        „Abbruch“), nach der bisherigen PO bleibt es beim Status ohne Punkte (kein Eintrag)."""
        ergebnis = {"abbruch": 1, "disqualifiziert": 0}
        self.assertEqual(pdf_export._abbruch_grund_text(ergebnis, neue_po=True), pdf_export.ABBRUCH_TEXT)
        self.assertIsNone(pdf_export._abbruch_grund_text(ergebnis, neue_po=False))
        self.assertIsNone(pdf_export._abbruch_grund_text(ergebnis))
        self.assertEqual(pdf_export._abbruch_grund_text(dict(ergebnis, abbruch_grund="krankheit"), neue_po=True),
                         "Abbruch wegen Krankheit des Hundes")
        self.assertIsNone(pdf_export._abbruch_grund_text({"abbruch": 1, "disqualifiziert": 1}, neue_po=True))
        self.assertIsNone(pdf_export._abbruch_grund_text({"abbruch": 0}, neue_po=True))

    def _dk_pkt_zeile(self, datum: str) -> str:
        """DK LK 1 mit Teilbewertung (Trümmer nur Suche, Fläche ganz, Behältnis leer) - die Werte der
        Tabelle „Pkt. Trümmer / Pkt. Fläche / Pkt. Behältnis / GESAMT“ auf Seite 2 des Bogens."""
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum=datum, ort="Köppern")
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname="Teil", vorname="T", rufname_hund="H", art="DK", stufe=1, startnummer=1))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", 55, None)
        eintragen_ergebnis(self.conn, tid, "Flächensuche", 50, 30)
        setze_ergebnis_status(self.conn, tid, False, True, abbruch_grund="verletzung_hf")
        pfad = self._pfad(f"bogen_teilpunkte_{datum}.pdf")
        pdf_export.erstelle_bewertungsbogen_pdf(self.conn, tid, pfad)
        seiten = PdfReader(pfad).pages
        self.assertEqual(len(seiten), 2)
        text = " ".join(seiten[1].extract_text().split())
        return text.split("Pkt. Behältnis GESAMT ")[1].split(" Abbruch wegen")[0]

    def test_dk_teilbewertung_zeigt_teilpunkte_je_disziplin_ab_neuer_po(self):
        """Marco 15.12.2026: ab der neuen PO stehen bei Teilbewertung die eingetragenen Teilpunkte in den
        Pkt.-Zellen (leeres Feld zählt 0, „-“ ohne Eintrag), damit die GESAMT-Summe nachvollziehbar ist."""
        self.assertEqual(self._dk_pkt_zeile("2027-01-01"), "55 80 - 135 (ABBR)")

    def test_dk_teilbewertung_vor_neuer_po_unveraendert(self):
        # Bis 31.12.2026 bleibt eine nur teilweise erfasste Disziplin leer (R7 wie bisher).
        self.assertEqual(self._dk_pkt_zeile("2026-12-31"), "80 135 (ABBR)")

    def _ed_ergebnis(self, nachname: str, nr: int, suche: int, anzeige: int) -> None:
        tid = add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname="A", rufname_hund="H", art="ED", stufe=1, disziplin="Trümmerfeld",
            startnummer=nr))
        eintragen_ergebnis(self.conn, tid, "Trümmerfeld", suche, anzeige)

    def test_ergebnisliste_erklaert_geteilte_plaetze_und_suchpunkte_ab_neuer_po(self):
        """Marco 15.12.2026 (neue PO 15.3): ein Satz unter der Tabelle, wenn Plätze geteilt sind oder die
        Suchpunkte entschieden haben - Wortlaut wie unter der Auswertung am Bildschirm."""
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2027-01-01", ort="Köppern")
        self._ed_ergebnis("Albers", 1, 60, 30)
        self._ed_ergebnis("Brandt", 2, 60, 30)
        self._ed_ergebnis("Claasen", 3, 55, 35)
        self._ed_ergebnis("Dorn", 4, 50, 30)
        self._ed_ergebnis("Ernst", 5, 50, 30)
        for leistungsklasse in (None, "Trümmer LK 1"):
            with self.subTest(leistungsklasse=leistungsklasse):
                pfad = self._pfad("ergebnisliste_gleichstand.pdf")
                pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad, leistungsklasse)
                seiten = PdfReader(pfad).pages
                self.assertEqual(len(seiten), 1)
                text = " ".join(_text(pfad).split())
                self.assertIn("Gleichstand auf Platz 1: A Albers (Nr. 1), A Brandt (Nr. 2) (90 Punkte, Suche 60) – "
                              "nach der Prüfungsordnung ab 01.01.2027 teilen sie sich den Platz.", text)
                self.assertIn("Gleichstand auf Platz 4: A Dorn (Nr. 4), A Ernst (Nr. 5) (80 Punkte, Suche 50)", text)
                self.assertIn("Bei gleicher Punktzahl entschied die Suchleistung: A Albers (Nr. 1) und A Brandt "
                              "(Nr. 2) (Suche 60) vor A Claasen (Nr. 3) (Suche 55).", text)
                # Unter der Tabelle: nach der letzten Zeile.
                self.assertLess(text.index("Ernst, A"), text.index("Gleichstand auf Platz 1"))

    def test_ergebnisliste_gleichstand_saetze_nur_ab_neuer_po_und_nur_wenn_noetig(self):
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2026-12-31", ort="Köppern")
        self._ed_ergebnis("Albers", 1, 60, 30)
        self._ed_ergebnis("Claasen", 3, 55, 35)
        self._ed_ergebnis("Zorn", 9, 50, 30)
        pfad = self._pfad("ergebnisliste_alt.pdf")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertNotIn("Suchleistung", text)  # bisherige PO: Stechen statt Suchpunkte
        self.assertNotIn("Gleichstand", text)
        set_veranstaltung(self.conn, verein="SGV Köppern e.V.", datum="2027-01-01", ort="Köppern")
        pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad)
        text = _text(pfad)
        self.assertIn("Suchleistung", text)  # 2027: Albers vor Claasen nach Suchpunkten
        self.assertNotIn("Gleichstand", text)  # kein Platz geteilt, Zorn allein mit 80
        self.assertNotIn("Zorn (Nr. 9) (Suche", text)


# --- Ausfüllbares Anmeldeformular (Nutzerwunsch 28.09.2026) ------------------------


@unittest.skipIf(PdfReader is None, "pypdf nicht installiert - PDF-Inhaltsprüfung wird übersprungen")
class TestAnmeldeformular(unittest.TestCase):
    ANGEBOTEN = ["DK1", "DK2", "ED1-Trümmerfeld", "ED3-Trümmerfeld", "ED2-Behältnisstrecke", "ED1-Flächensuche"]
    MELDESTELLE = "Erika Mustermann\nMusterweg 12, 12345 Musterstadt\nmeldung@hsv-musterstadt.de"

    def setUp(self):
        self.conn = init_db(":memory:")
        self.tmpdir = tempfile.mkdtemp()
        self._veranstaltung(self.ANGEBOTEN)
        # Zweite Verifikation 28.09.2026, N4: pypdf meldet beim absichtlichen Befüllen mit
        # auto_regenerate=False bzw. beim Lesen einer Nicht-PDF Warnungen über logging -
        # erwartetes Verhalten dieser Tests, nur Rauschen im Testlauf.
        self._pypdf_logger = logging.getLogger("pypdf")
        self._pypdf_level = self._pypdf_logger.level
        self._pypdf_logger.setLevel(logging.ERROR)

    def tearDown(self):
        self._pypdf_logger.setLevel(self._pypdf_level)
        self.conn.close()

    def _veranstaltung(self, kuerzel: list[str], meldestelle: str | None = None, datum: str = "2026-11-14") -> None:
        set_veranstaltung(
            self.conn, verein="HSV Musterstadt e.V.", datum=datum, verband="Testverband",
            meldestelle=meldestelle or self.MELDESTELLE, angebotene_pruefungen=pruefungen_als_text(kuerzel),
        )

    def _erzeugen(self, name: str = "anmeldeformular.pdf") -> str:
        pfad = os.path.join(self.tmpdir, name)
        pdf_export.erstelle_anmeldeformular_pdf(self.conn, pfad)
        return pfad

    def test_eine_seite_mit_allen_festen_feldern(self):
        pfad = self._erzeugen()
        reader = PdfReader(pfad)
        self.assertEqual(len(reader.pages), 1)
        felder = set(reader.get_fields())
        erwartet = set(ANMELDEFORMULAR_TEXTFELDER) | {
            ANMELDEFORMULAR_KENNZEICHNUNG_CHIP, ANMELDEFORMULAR_KENNZEICHNUNG_TAETO,
            ANMELDEFORMULAR_HUENDIN, ANMELDEFORMULAR_RUEDE,
            ANMELDEFORMULAR_VOLLJAEHRIG_JA, ANMELDEFORMULAR_VOLLJAEHRIG_NEIN,
            ANMELDEFORMULAR_UNTERSCHRIFT_DATUM, ANMELDEFORMULAR_UNTERSCHRIFT_NAME,
        }
        self.assertLessEqual(erwartet, felder)

    def test_nur_angebotene_pruefungen_und_passende_gegenstandsfelder(self):
        felder = set(PdfReader(self._erzeugen()).get_fields())
        pruefungen = {f for f in felder if f.startswith(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX)}
        self.assertEqual(pruefungen, {ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + k for k in self.ANGEBOTEN})
        # Angeboten sind LK 1, 2 und 3 -> 1 + 2 + 3 Gegenstandsfelder.
        gegenstaende = {f for f in felder if f.startswith("gegenstand_")}
        self.assertEqual(gegenstaende, {
            anmeldeformular_gegenstand_feld(stufe, n) for stufe in (1, 2, 3) for n in range(1, stufe + 1)
        })

        # Nur LK 1 angeboten -> nur ein Gegenstandsfeld, keine LK-2/3-Kästchen.
        self._veranstaltung(["DK1", "ED1-Flächensuche"])
        felder = set(PdfReader(self._erzeugen("nur_lk1.pdf")).get_fields())
        self.assertEqual({f for f in felder if f.startswith("gegenstand_")}, {anmeldeformular_gegenstand_feld(1, 1)})
        self.assertEqual(
            {f for f in felder if f.startswith(ANMELDEFORMULAR_PRUEFUNG_PRAEFIX)},
            {ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1", ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Flächensuche"},
        )

    def test_kopfdaten_im_text_ohne_fremde_logos(self):
        text = _text(self._erzeugen())
        # B7 (Marco 16.12.2026): Titel nach der PO, nicht mehr „SHS-Wettkampf“/„Regelwerk“.
        self.assertIn("Anmeldung zur Prüfung (VDH PO-SHS)", text)
        self.assertNotIn("Wettkampf", text)  # auch nicht „Wettkampfteilnehmer“, jetzt „Hundeführer“
        self.assertIn("Hundeführer", text)
        self.assertNotIn("Regelwerk", text)
        self.assertIn("Prüfungsordnung Spürhundsport des VDH", " ".join(text.split()))
        self.assertIn("HSV Musterstadt e.V.", text)
        self.assertIn("Testverband", text)
        self.assertIn("meldung@hsv-musterstadt.de", text)
        self.assertIn("Musterweg 12, 12345 Musterstadt", text)
        self.assertIn("14.11.2026", text)
        self.assertIn("Trümmer LK 3", text)
        self.assertNotIn("Fläche LK 2", text)
        self.assertIn("Tierschutz-Hundeverordnung", text)
        self.assertNotIn("dhv", text.lower())
        self.assertNotIn("HSVRM", text)

    def test_ort_steht_im_kopf_und_formular_bleibt_einseitig(self):
        # UX-Test 02.10.2026, K6.
        self.assertNotIn("Ort:", _text(self._erzeugen("ohne_ort.pdf")))
        set_veranstaltung(
            self.conn, verein="HSV Musterstadt e.V.", datum="2026-11-14", ort="Testhausen",
            verband="Testverband", meldestelle=self.MELDESTELLE,
            angebotene_pruefungen=pruefungen_als_text([p.kuerzel for p in ALLE_PRUEFUNGEN]),
        )
        pfad = self._erzeugen("mit_ort.pdf")
        text = _text(pfad)
        self.assertIn("Ort:", text)
        self.assertIn("Testhausen", text)
        self.assertEqual(len(PdfReader(pfad).pages), 1)

    def test_ohne_angebotene_pruefungen_valueerror(self):
        set_veranstaltung(self.conn, verein="HSV Musterstadt e.V.", datum="2026-11-14")
        pfad = os.path.join(self.tmpdir, "leer.pdf")
        with self.assertRaises(ValueError) as kontext:
            pdf_export.erstelle_anmeldeformular_pdf(self.conn, pfad)
        self.assertIn("angebotenen Prüfungen", str(kontext.exception))
        self.assertFalse(os.path.exists(pfad))

    def test_alles_angeboten_und_lange_meldestelle_bleibt_auf_einer_seite(self):
        self._veranstaltung(
            [p.kuerzel for p in ALLE_PRUEFUNGEN],
            meldestelle="\n".join(f"Zeile {i} der Meldestelle" for i in range(1, 7)),
        )
        reader = PdfReader(self._erzeugen("voll.pdf"))
        self.assertEqual(len(reader.pages), 1)
        breite, hoehe = float(reader.pages[0].mediabox.width), float(reader.pages[0].mediabox.height)
        for annot in reader.pages[0]["/Annots"]:
            x1, y1, x2, y2 = (float(v) for v in annot.get_object()["/Rect"])
            # Unterer Rand mindestens 10 mm (28 pt), damit nichts im nicht bedruckbaren Bereich landet.
            self.assertTrue(0 < x1 < x2 <= breite and 28 < y1 < y2 <= hoehe, annot.get_object()["/T"])

    def test_hinweis_je_hund_ab_neuer_po_ohne_zusaetzliche_hoehe(self):
        """Neue PO 6.1 (Marco 15.12.2026): neben „Bitte ankreuzen!“ steht, was je Hund angekreuzt werden darf,
        über den Gegenstandsfeldern der passende Hinweis - nur ab 01.01.2027, das Formular bleibt einseitig
        und keine Zeile ist breiter als der Rahmen."""
        from reportlab.pdfbase.pdfmetrics import stringWidth

        alles = [p.kuerzel for p in ALLE_PRUEFUNGEN]
        meldestelle = "\n".join(f"Zeile {i} der Meldestelle" for i in range(1, 7))
        self._veranstaltung(alles, meldestelle=meldestelle)
        alt_pfad = self._erzeugen("alt.pdf")
        alt = " ".join(_text(alt_pfad).split())
        self.assertNotIn(pdf_export.AF_PRUEFUNGEN_HINWEIS_2027, alt)
        self.assertIn("nur den ersten Gegenstand angeben", alt)
        self._veranstaltung(alles, meldestelle=meldestelle, datum="2027-01-01")
        neu_pfad = self._erzeugen("neu.pdf")
        reader = PdfReader(neu_pfad)
        self.assertEqual(len(reader.pages), 1)
        neu = " ".join(_text(neu_pfad).split())
        self.assertIn(pdf_export.AF_PRUEFUNGEN_HINWEIS_2027, neu)
        for zeile in pdf_export.AF_GEGENSTAENDE_HINWEIS_2027:
            self.assertIn(zeile, neu)
        self.assertNotIn("nur den ersten Gegenstand angeben", neu)
        self.assertLessEqual(
            pdf_export._af_textbreite("Bitte ankreuzen!", fett=True) + 8
            + pdf_export._af_textbreite(pdf_export.AF_PRUEFUNGEN_HINWEIS_2027), pdf_export._AF_BREITE)
        # B7: erste Zeile hinter der Überschrift „Gegenstände“, zweite über die ganze Breite.
        erste, zweite = pdf_export.AF_GEGENSTAENDE_HINWEIS_2027
        self.assertLessEqual(pdf_export.AF_GEGENSTAENDE_HINWEIS_X
                             + stringWidth(erste, pdf_export._SCHRIFT, pdf_export._AF_SCHRIFT - 1),
                             pdf_export._AF_BREITE)
        self.assertLessEqual(stringWidth(zweite, pdf_export._SCHRIFT, pdf_export._AF_SCHRIFT - 1),
                             pdf_export._AF_BREITE)
        # Gleiche Höhe: alle Felder stehen an derselben Stelle wie im Formular der bisherigen PO; neu ist
        # nur das zweite Gegenstandsfeld für LK 1 (Marco 16.12.2026), in der LK-1-Zeile neben dem ersten.
        def rechtecke(pfad):
            return {str(a.get_object()["/T"]): [round(float(v), 1) for v in a.get_object()["/Rect"]]
                    for a in PdfReader(pfad).pages[0]["/Annots"]}
        alt_felder, neu_felder = rechtecke(alt_pfad), rechtecke(neu_pfad)
        lk1_2 = anmeldeformular_gegenstand_feld(1, 2)
        self.assertEqual(set(neu_felder) - set(alt_felder), {lk1_2})
        self.assertEqual({n: r for n, r in neu_felder.items() if n != lk1_2}, alt_felder)
        lk1_1 = neu_felder[anmeldeformular_gegenstand_feld(1, 1)]
        self.assertEqual(neu_felder[lk1_2][1::2], lk1_1[1::2])
        self.assertEqual(neu_felder[lk1_2][::2], neu_felder[anmeldeformular_gegenstand_feld(2, 2)][::2])

    def test_lk1_ab_neuer_po_zweites_gegenstandsfeld_und_hinweis(self):
        """Marco 16.12.2026: ab 2027 hat LK 1 ein zweites Gegenstandsfeld (zwei Einzeldisziplinen in LK 1),
        der Hinweis steht auch, wenn nur LK 1 angeboten ist; das Formular bleibt einseitig, auch mit langer
        Meldestelle. Vor 2027 bleibt es bei einem Feld und ohne Hinweis."""
        meldestelle = "\n".join(f"Zeile {i} der Meldestelle" for i in range(1, 41))
        self._veranstaltung(["DK1", "ED1-Flächensuche", "ED1-Trümmerfeld"], meldestelle=meldestelle)
        alt_pfad = self._erzeugen("lk1_alt.pdf")
        self.assertEqual({f for f in PdfReader(alt_pfad).get_fields() if f.startswith("gegenstand_")},
                         {anmeldeformular_gegenstand_feld(1, 1)})
        self.assertNotIn("Einzeldisziplin", " ".join(_text(alt_pfad).split()))

        self._veranstaltung(["DK1", "ED1-Flächensuche", "ED1-Trümmerfeld"], meldestelle=meldestelle,
                            datum="2027-01-01")
        neu_pfad = self._erzeugen("lk1_neu.pdf")
        reader = PdfReader(neu_pfad)
        self.assertEqual(len(reader.pages), 1)
        self.assertEqual({f for f in reader.get_fields() if f.startswith("gegenstand_")},
                         {anmeldeformular_gegenstand_feld(1, 1), anmeldeformular_gegenstand_feld(1, 2)})
        for zeile in pdf_export.AF_GEGENSTAENDE_HINWEIS_2027:
            self.assertIn(zeile, " ".join(_text(neu_pfad).split()))
        # B7: der Satz erklärt den Dreikampf LK 1 mit einem Beispiel.
        self.assertIn("LK 1 ein Gegenstand für alle drei Disziplinen", " ".join(_text(neu_pfad).split()))
        self.assertEqual(reader.metadata.title, "Anmeldung zur Prüfung (VDH PO-SHS)")
        for annot in reader.pages[0]["/Annots"]:
            _, y1, _, _ = (float(v) for v in annot.get_object()["/Rect"])
            self.assertGreater(y1, 28, annot.get_object()["/T"])

    def test_rundlauf_zwei_einzeldisziplinen_ab_neuer_po(self):
        """Marco 15.12.2026: echtes Formular ab 2027, zwei Einzeldisziplinen derselben LK angekreuzt -> zwei
        Teilnehmer, erster Gegenstand an die erste Disziplin (Formularreihenfolge), zweiter an die zweite."""
        from pypdf import PdfWriter

        from db_import import importiere_anmeldeformular_pdf

        self._veranstaltung([p.kuerzel for p in ALLE_PRUEFUNGEN], datum="2027-03-06")
        writer = PdfWriter(clone_from=PdfReader(self._erzeugen()))
        writer.update_page_form_field_values(writer.pages[0], {
            "vorname": "Jörg", "nachname": "Müller", "rufname_hund": "Bello",
            anmeldeformular_gegenstand_feld(2, 1): "Ball", anmeldeformular_gegenstand_feld(2, 2): "Leine",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED2-Flächensuche": "/Yes",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED2-Trümmerfeld": "/Yes",
        }, auto_regenerate=False)
        ausgefuellt = os.path.join(self.tmpdir, "zwei_ed.pdf")
        with open(ausgefuellt, "wb") as datei:
            writer.write(datei)

        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ausgefuellt])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen), (2, [], []))
        gegenstaende = {t["disziplin"]: (t["gegenstand_1"], t["gegenstand_1_disziplin"])
                        for t in list_teilnehmer(self.conn)}
        self.assertEqual(gegenstaende, {"Trümmerfeld": ("Ball", "Trümmerfeld"),
                                        "Flächensuche": ("Leine", "Flächensuche")})

    def test_rundlauf_zwei_einzeldisziplinen_lk1_ab_neuer_po(self):
        """Marco 16.12.2026: zwei Einzeldisziplinen in LK 1 - der zweite Gegenstand kommt aus dem
        zweiten LK-1-Feld des echten Formulars und gehört zur zweiten Disziplin."""
        from pypdf import PdfWriter

        from db_import import importiere_anmeldeformular_pdf

        self._veranstaltung(["DK1", "ED1-Flächensuche", "ED1-Behältnisstrecke"], datum="2027-03-06")
        writer = PdfWriter(clone_from=PdfReader(self._erzeugen()))
        writer.update_page_form_field_values(writer.pages[0], {
            "vorname": "Jörg", "nachname": "Müller", "rufname_hund": "Bello",
            anmeldeformular_gegenstand_feld(1, 1): "Ball", anmeldeformular_gegenstand_feld(1, 2): "Leine",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Flächensuche": "/Yes",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Behältnisstrecke": "/Yes",
        }, auto_regenerate=False)
        ausgefuellt = os.path.join(self.tmpdir, "zwei_ed_lk1.pdf")
        with open(ausgefuellt, "wb") as datei:
            writer.write(datei)

        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ausgefuellt])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen, ergebnis.hinweise),
                         (2, [], [], []))
        gegenstaende = {t["disziplin"]: (t["gegenstand_1"], t["gegenstand_1_disziplin"])
                        for t in list_teilnehmer(self.conn)}
        self.assertEqual(gegenstaende, {"Behältnisstrecke": ("Ball", "Behältnisstrecke"),
                                        "Flächensuche": ("Leine", "Flächensuche")})

    def test_sehr_lange_meldestelle_wird_gekuerzt_statt_winzig(self):
        # Verifikation 28.09.2026, Befund 7b: höchstens 7 Zeilen, danach "…".
        self._veranstaltung(
            ["DK1"], meldestelle="\n".join(f"Zeile {i} der Meldestelle" for i in range(1, 41)),
        )
        reader = PdfReader(self._erzeugen("lang.pdf"))
        self.assertEqual(len(reader.pages), 1)
        text = reader.pages[0].extract_text()
        self.assertIn("Zeile 7 der Meldestelle …", text)
        self.assertNotIn("Zeile 8 der Meldestelle", text)

    def test_langes_wort_in_meldestelle_wird_hart_umbrochen(self):
        # Zweite Verifikation 28.09.2026, N2: simpleSplit trennt nur an Leerzeichen.
        from reportlab.pdfbase.pdfmetrics import stringWidth

        wort = "meldung.fuer.den.spuerhundesport@" + "x" * 80 + ".example.org"
        zeilen = pdf_export._af_hart_umbrechen([wort], 150)
        self.assertGreater(len(zeilen), 1)
        self.assertEqual("".join(zeilen), wort)
        for zeile in zeilen:
            self.assertLessEqual(stringWidth(zeile, pdf_export._SCHRIFT, pdf_export._AF_SCHRIFT), 150)
        self._veranstaltung(["DK1"], meldestelle=f"Erika Muster\n{wort}")
        reader = PdfReader(self._erzeugen("langes_wort.pdf"))
        self.assertEqual(len(reader.pages), 1)

    def test_gekuerzte_letzte_zeile_passt_mit_auslassung(self):
        # Zweite Verifikation 28.09.2026, N3: " …" darf die volle 7. Zeile nicht verlängern.
        voll = "Sehr lange Zeile der Meldestelle mit vielen Angaben " * 3
        self._veranstaltung(["DK1"], meldestelle="\n".join(voll.strip() for _ in range(10)))
        text = PdfReader(self._erzeugen("voll_gekuerzt.pdf")).pages[0].extract_text()
        self.assertIn(" …", text)

    def test_rundlauf_generator_ausfuellen_import(self):
        # Verifikation 28.09.2026, Befund 5: die ganze Kette mit dem echten Generator -
        # fällt auf, wenn sich Feldnamen oder Exportwerte der Kreuze im Formular ändern.
        from pypdf import PdfWriter

        from db_import import importiere_anmeldeformular_pdf

        writer = PdfWriter(clone_from=PdfReader(self._erzeugen()))
        writer.update_page_form_field_values(writer.pages[0], {
            "vorname": "Jörg", "nachname": "Müller", "rufname_hund": "Bello",
            "strasse": "Hauptstraße", "hausnummer": "5", "plz": "12345", "ort": "Musterstadt",
            "wurftag": "01.02.2020", "schulterhoehe_cm": "45 cm", "kennzeichnung_nr": "276000",
            anmeldeformular_gegenstand_feld(1, 1): "Schlüsselbund",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Trümmerfeld": "/Yes",
            ANMELDEFORMULAR_RUEDE: "/Yes", ANMELDEFORMULAR_KENNZEICHNUNG_CHIP: "/Yes",
        }, auto_regenerate=False)
        ausgefuellt = os.path.join(self.tmpdir, "rundlauf.pdf")
        with open(ausgefuellt, "wb") as datei:
            writer.write(datei)

        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ausgefuellt])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen), (1, [], []))
        t = list_teilnehmer(self.conn)[0]
        self.assertEqual((t["vorname"], t["nachname"], t["rufname_hund"]), ("Jörg", "Müller", "Bello"))
        self.assertEqual((t["art"], t["stufe"], t["disziplin"]), ("ED", 1, "Trümmerfeld"))
        self.assertEqual((t["geschlecht"], t["chip_nr"], t["schulterhoehe_cm"]), ("Rüde", "276000", 45))
        self.assertEqual((t["strasse"], t["hausnummer"], t["plz"], t["ort"]),
                         ("Hauptstraße", "5", "12345", "Musterstadt"))
        self.assertEqual((t["wurftag"], t["gegenstand_1"]), ("2020-02-01", "Schlüsselbund"))

    def test_unterschrift_als_name_eintippen(self):
        """Marco 27.12.2026: Der eingetippte Name genügt als Unterschrift. Das Feld liegt auf der Linie rechts neben
        dem Datum im Rahmen; der Import übernimmt den Namen nicht und meldet dazu auch nichts."""
        from pypdf import PdfWriter

        from db_import import importiere_anmeldeformular_pdf

        pfad = self._erzeugen()
        self.assertIn("Name eintippen genügt", " ".join(_text(pfad).split()))
        rechtecke = {str(a.get_object()["/T"]): [float(v) for v in a.get_object()["/Rect"]]
                     for a in PdfReader(pfad).pages[0]["/Annots"]}
        datum, name = rechtecke[ANMELDEFORMULAR_UNTERSCHRIFT_DATUM], rechtecke[ANMELDEFORMULAR_UNTERSCHRIFT_NAME]
        self.assertEqual(name[1::2], datum[1::2])
        self.assertLess(datum[2], name[0])
        self.assertLessEqual(name[2], pdf_export._AF_RAND + pdf_export._AF_BREITE + 1)

        writer = PdfWriter(clone_from=PdfReader(pfad))
        writer.update_page_form_field_values(writer.pages[0], {
            "vorname": "Jörg", "nachname": "Müller", "rufname_hund": "Bello",
            anmeldeformular_gegenstand_feld(1, 1): "Schlüsselbund",
            ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Trümmerfeld": "/Yes",
            ANMELDEFORMULAR_UNTERSCHRIFT_DATUM: "01.10.2026", ANMELDEFORMULAR_UNTERSCHRIFT_NAME: "Erika Beispielname",
        }, auto_regenerate=False)
        ausgefuellt = os.path.join(self.tmpdir, "unterschrieben.pdf")
        with open(ausgefuellt, "wb") as datei:
            writer.write(datei)
        self.assertEqual(PdfReader(ausgefuellt).get_fields()[ANMELDEFORMULAR_UNTERSCHRIFT_NAME].get("/V"),
                         "Erika Beispielname")
        ergebnis = importiere_anmeldeformular_pdf(self.conn, [ausgefuellt])
        self.assertEqual((ergebnis.importiert, ergebnis.fehler, ergebnis.uebersprungen, ergebnis.hinweise),
                         (1, [], [], []))
        self.assertNotIn("Beispielname", str(dict(list_teilnehmer(self.conn)[0])))

    def test_ausgefuellt_zuruecklesen_inklusive_umlaut_feldname(self):
        from pypdf import PdfWriter

        reader = PdfReader(self._erzeugen())
        writer = PdfWriter(clone_from=reader)
        truemmer = ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "ED1-Trümmerfeld"
        writer.update_page_form_field_values(writer.pages[0], {
            "vorname": "Jörg", "nachname": "Müller", "rufname_hund": "Bello",
            anmeldeformular_gegenstand_feld(1, 1): "Schlüsselbund",
            truemmer: "/Yes", ANMELDEFORMULAR_RUEDE: "/Yes",
        }, auto_regenerate=False)
        ausgefuellt = os.path.join(self.tmpdir, "ausgefuellt.pdf")
        with open(ausgefuellt, "wb") as datei:
            writer.write(datei)

        felder = PdfReader(ausgefuellt).get_fields()
        self.assertEqual(felder["vorname"].get("/V"), "Jörg")
        self.assertEqual(felder["nachname"].get("/V"), "Müller")
        self.assertEqual(felder[anmeldeformular_gegenstand_feld(1, 1)].get("/V"), "Schlüsselbund")
        self.assertEqual(felder[truemmer].get("/V"), "/Yes")
        self.assertEqual(felder[ANMELDEFORMULAR_RUEDE].get("/V"), "/Yes")
        self.assertEqual(felder[ANMELDEFORMULAR_HUENDIN].get("/V"), "/Off")
        self.assertEqual(felder[ANMELDEFORMULAR_PRUEFUNG_PRAEFIX + "DK1"].get("/V"), "/Off")


if __name__ == "__main__":
    unittest.main(verbosity=2)
