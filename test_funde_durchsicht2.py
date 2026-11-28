"""Tests zu den Funden der zweiten Durchsicht vom 28.11.2026 (berichte/Funde-2026-11-28b/aufgaben.md)."""

import unittest

import db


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


if __name__ == "__main__":
    unittest.main()
