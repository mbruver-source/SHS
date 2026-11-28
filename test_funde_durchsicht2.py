"""Tests zu den Funden der zweiten Durchsicht vom 28.11.2026 (berichte/Funde-2026-11-28b/aufgaben.md)."""

import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

import db
import sync_termin


def _t(nachname="Muster", vorname="Anna", rufname="Rex", **rest):
    werte = dict(nachname=nachname, vorname=vorname, rufname_hund=rufname)
    werte.update(rest)
    return werte


def _neu(conn, **kw):
    werte = dict(nachname="N", vorname="V", rufname_hund="R", art="ED", stufe=1, disziplin="Trümmerfeld")
    werte.update(kw)
    return db.add_teilnehmer(conn, db.NeuerTeilnehmer(**werte))


class TestDatumJahrVierstellig(unittest.TestCase):  # B3
    def test_jahr_unter_1000_behaelt_fuehrende_nullen_und_ist_wieder_lesbar(self):
        self.assertEqual(db.datum_anzeige("0019-01-01"), "01.01.0019")
        self.assertEqual(db.normalisiere_datum(db.datum_anzeige("0019-01-01")), "0019-01-01")

    def test_normales_jahr_unveraendert(self):
        self.assertEqual(db.datum_anzeige("2026-11-28"), "28.11.2026")


class TestHundeOhneRufname(unittest.TestCase):  # B4
    def test_eintrag_ohne_rufname_zaehlt_nicht_als_dritter_hund(self):
        for leer in ("", None, "  "):
            self.assertEqual(db.hundefuehrer_mit_zu_vielen_hunden([_t(rufname="Rex"), _t(rufname="Bella"), _t(rufname=leer)]), [])

    def test_drei_benannte_hunde_geben_weiter_den_hinweis(self):
        self.assertEqual(
            db.hundefuehrer_mit_zu_vielen_hunden([_t(rufname="Rex"), _t(rufname="Bella"), _t(rufname="Luna")]),
            [("Anna Muster", 3)])

    def test_sortierung_mehrfach_gemeldeter_hunde_bei_gleichem_hundefuehrer(self):  # B11
        eintraege = [_t(rufname="Zora"), _t(rufname="Zora"), _t(rufname="Bella"), _t(rufname="Bella")]
        self.assertEqual([h for h, _f, _n in db.hunde_in_mehreren_pruefungen(eintraege)], ["Bella", "Zora"])


class TestWebListeFalscheTypen(unittest.TestCase):  # B5
    def test_namen_ohne_text_werden_als_fehler_gemeldet(self):
        conn = db.init_db(":memory:")
        _neu(conn, nachname="N1", rufname_hund="R1", startnummer=1)
        basis = {"nachname": "N1", "vorname": "V", "art": "ED", "stufe": 1, "disziplin": "Trümmerfeld",
                 "rufname_hund": "R1", "startnummer": 1, "ergebnis": None}
        for falsch in (5, 1.5, True, [1], {"a": 1}, b"x"):
            for feld in ("nachname", "vorname", "rufname_hund"):
                eintrag = dict(basis, **{feld: falsch})
                bericht = db.importiere_ergebnisse_aus_liste(conn, [eintrag])
                self.assertEqual(bericht.fehler, ["Eintrag 1 der Web-Liste"], (feld, falsch))


class TestGegenstaendeOhneGrossKleinschreibung(unittest.TestCase):  # B6, B11
    def _dk3(self, g1, g2, g3, zuordnung=(None, None, None)):
        return dict(art="DK", stufe=3, chip_nr="1", gegenstand_1=g1, gegenstand_2=g2, gegenstand_3=g3,
                    gegenstand_1_disziplin=zuordnung[0], gegenstand_2_disziplin=zuordnung[1],
                    gegenstand_3_disziplin=zuordnung[2])

    def test_schreibvarianten_zaehlen_als_ein_gegenstand(self):
        self.assertEqual(db.teilnehmer_fehlende_pflichtangaben(self._dk3("Ball", "ball", "BALL ")),
                         ["Gegenstände unvollständig (Dreikampf)"])

    def test_drei_verschiedene_gegenstaende_sind_vollstaendig(self):
        t = self._dk3("Ball", "Seil", "Stoffhase")
        self.assertEqual(db.teilnehmer_fehlende_pflichtangaben(t), [])
        self.assertIsNone(db.teilnehmer_gegenstand_hinweis(t))

    def test_hinweis_bei_unvollstaendiger_zuordnung_auch_bei_lk3(self):  # B11 (Z. 670)
        t = self._dk3("Ball", "Seil", "Stoffhase", ("Trümmerfeld", None, None))
        self.assertEqual(db.teilnehmer_gegenstand_hinweis(t),
                         "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet")


class TestRichterBedarfUndBehaeltnisse(unittest.TestCase):  # B11
    def test_grenze_36_einheiten_ist_ein_richter_37_sind_zwei(self):
        conn = db.init_db(":memory:")
        for i in range(36):
            _neu(conn, nachname=f"N{i}", startnummer=i + 1)
        self.assertEqual(db.berechne_teilnehmer_lk_uebersicht(conn)["leistungsrichter_benoetigt"], 1)
        _neu(conn, nachname="Extra", startnummer=99)
        self.assertEqual(db.berechne_teilnehmer_lk_uebersicht(conn)["leistungsrichter_benoetigt"], 2)

    def test_keine_teilnahme_zaehlt_nicht_im_behaeltnisbedarf(self):
        conn = db.init_db(":memory:")
        _neu(conn, nachname="Dabei", disziplin="Behältnisstrecke", startnummer=1)
        vorher = db.berechne_behaeltnis_bedarf(conn)
        weg = _neu(conn, nachname="Weg", disziplin="Behältnisstrecke", startnummer=2)
        db.setze_keine_teilnahme(conn, weg, True)
        self.assertEqual(db.berechne_behaeltnis_bedarf(conn), vorher)


class TestAnmeldeformularKopf(unittest.TestCase):  # B2
    def _breiten(self, verband, ort):
        import pdf_export
        pypdf = __import__("pypdf")
        from reportlab.pdfbase.pdfmetrics import stringWidth
        conn = db.init_db(":memory:")
        db.set_veranstaltung(conn, verein="SV Muster", datum="2027-02-02", verband=verband, ort=ort,
                             angebotene_pruefungen="DK1,ED1-Trümmerfeld")
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "f.pdf")
            pdf_export.erstelle_anmeldeformular_pdf(conn, pfad)
            seite = pypdf.PdfReader(pfad).pages[0]
            gefunden = []

            def besuch(text, cm, tm, fd, fs):
                if text.strip():
                    x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
                    gefunden.append((text, x + stringWidth(text, pdf_export._SCHRIFT, fs or 10)))
            seite.extract_text(visitor_text=besuch)
        return gefunden

    def test_langer_verband_und_ort_ragen_nicht_ueber_den_kasten(self):
        import pdf_export
        rand = pdf_export._AF_RAND + pdf_export._AF_BREITE
        lang = "Verband für das Deutsche Hundewesen (VDH) Landesverband Hessen Süd"
        for text, ende in self._breiten(lang, lang):
            self.assertLessEqual(ende, rand + 0.5, text)

    def test_kurzer_verband_bleibt_unveraendert(self):
        texte = [t for t, _e in self._breiten("VDH", "Köppern")]
        self.assertIn("VDH", "".join(texte))
        self.assertNotIn("…", "".join(texte))


class TestPdfHilfen(unittest.TestCase):  # B11
    def test_datum_lang_bei_unlesbarem_und_leerem_datum(self):
        import pdf_export
        self.assertEqual(pdf_export._datum_lang("irgendwas"), "irgendwas")
        self.assertEqual(pdf_export._datum_lang(None), "")
        self.assertEqual(pdf_export._datum_lang("2027-01-02"), "Samstag, 2. Januar 2027")

    def test_teil_text_nur_teilweise_erfasst(self):
        import pdf_export
        self.assertEqual(pdf_export._teil_text({"suche_truemmerfeld": 30, "anzeige_truemmerfeld": None}, "Trümmerfeld"), "30")
        self.assertEqual(pdf_export._teil_text({"suche_truemmerfeld": None, "anzeige_truemmerfeld": 20}, "Trümmerfeld"), "20")
        self.assertEqual(pdf_export._teil_text({"suche_truemmerfeld": 0, "anzeige_truemmerfeld": 0}, "Trümmerfeld"), "0")
        self.assertEqual(pdf_export._teil_text({}, "Trümmerfeld"), "-")


class TestHaertungWerte(unittest.TestCase):  # H1, H2
    def test_startnummer_bereiche_werden_geprueft(self):
        conn = db.init_db(":memory:")
        for text in ("DK1=1-5000", "DK1=0-5", "DK1=5-2", "DK1=1-5,DK2=3-9", "DK1=abc", "DK1=1-"):
            with self.assertRaises(ValueError, msg=text):
                db.set_veranstaltung(conn, verein="V", datum="2027-01-01", startnummer_bereiche=text)
        db.set_veranstaltung(conn, verein="V", datum="2027-01-01", startnummer_bereiche="DK1=1-20,DK2=21-999")
        self.assertEqual(db.get_veranstaltung(conn)["startnummer_bereiche"], "DK1=1-20,DK2=21-999")

    def test_startnummer_ausserhalb_1_bis_999_wird_abgelehnt(self):
        conn = db.init_db(":memory:")
        for nummer in (0, -3, 1000, 1_000_000, True):
            with self.assertRaises(ValueError, msg=str(nummer)):
                _neu(conn, startnummer=nummer)
        self.assertGreater(_neu(conn, startnummer=999), 0)

    def test_termin_mit_absurd_langem_text_oder_blob_wird_beim_oeffnen_abgelehnt(self):
        import sqlite3

        import db_termine
        blob = bytes([255, 0, 1])
        with tempfile.TemporaryDirectory() as ordner:
            for tabelle, spalte, wert in (("teilnehmer", "chip_nr", "9" * 400), ("veranstaltung", "ort", "O" * 700),
                                          ("veranstaltung", "angebotene_pruefungen", blob)):
                pfad = os.path.join(ordner, "t.sqlite")
                conn = db.init_db(pfad)
                db.set_veranstaltung(conn, verein="V", datum="2027-01-01")
                _neu(conn)
                conn.close()
                roh = sqlite3.connect(pfad)
                roh.execute(f"UPDATE {tabelle} SET {spalte} = ?", (wert,))
                roh.commit()
                roh.close()
                with self.assertRaises(db_termine.TerminNichtOeffenbar, msg=spalte):
                    db_termine.termin_oeffnen(pfad)
                os.remove(pfad)

    def test_normaler_termin_oeffnet_weiter(self):
        import db_termine
        with tempfile.TemporaryDirectory() as ordner:
            pfad = os.path.join(ordner, "t.sqlite")
            conn = db.init_db(pfad)
            db.set_veranstaltung(conn, verein="V", datum="2027-01-01", angebotene_pruefungen="DK1")
            _neu(conn, nachname="N" * 100, chip_nr="1" * 40)
            conn.close()
            db_termine.termin_oeffnen(pfad).close()


class TestHaertungSicherungUndDownloads(unittest.TestCase):  # H3, H4
    def test_zu_lange_dateinamen_gelten_nicht_als_sicher(self):
        import db_sicherung
        self.assertTrue(db_sicherung._ist_sicherer_dateiname("a" * 190 + ".sqlite"))
        self.assertTrue(db_sicherung._ist_sicherer_dateiname("a" * 200))
        self.assertFalse(db_sicherung._ist_sicherer_dateiname("a" * 201))
        self.assertFalse(db_sicherung._ist_sicherer_dateiname("a" * 250 + ".sqlite"))

    def test_kopie_mit_ungueltigen_startnummern_wird_mit_klarem_text_abgelehnt(self):
        # Ein Termin mit Werten, die die Oberfläche nie zulässt (nur über Fremddatei), lässt sich nicht
        # veröffentlichen; die Meldung nennt den Grund (Randfall der Härtung H2).
        for spalte_tabelle, wert, erwartet in (
                ("veranstaltung", "DK1=1-20,DK2=10-30", "überschneiden"),
                ("veranstaltung", "DK1=1-5000", "ungültig"),
                ("teilnehmer", 0, "Startnummer 0 ist ungültig"),
                ("teilnehmer", 1500, "Startnummer 1500 ist ungültig")):
            quelle = db.init_db(":memory:")
            db.set_veranstaltung(quelle, verein="V", datum="2027-01-01")
            _neu(quelle, art="DK", stufe=1, disziplin=None)
            if spalte_tabelle == "veranstaltung":
                quelle.execute("UPDATE veranstaltung SET startnummer_bereiche = ?", (wert,))
            else:
                quelle.execute("UPDATE teilnehmer SET startnummer = ?", (wert,))
            quelle.commit()
            with self.assertRaises(ValueError) as fehler:
                db.kopiere_termin_daten(quelle, db.init_db(":memory:"))
            self.assertIn(erwartet, str(fehler.exception))

    def test_bereinigung_uebersteht_bereits_entfernten_eintrag(self):
        import time

        import app_web

        class Woerterbuch(dict):
            def pop(self, token, *standard):
                dict.pop(self, token, None)  # ein anderer Thread entfernt ihn zuerst
                return dict.pop(self, token, *standard)

        original = app_web._ausstehende_downloads
        app_web._ausstehende_downloads = Woerterbuch({"x": ("gibt-es-nicht", "x", time.monotonic() - 10 ** 6)})
        try:
            app_web._bereinige_abgelaufene_downloads()  # früher KeyError
        finally:
            app_web._ausstehende_downloads = original
        self.assertNotIn("x", original)


if __name__ == "__main__":
    unittest.main()
