"""Zeitplan: ein Hundeführer mit mehreren Hunden (Funktionstest 12/2026, F3, von Marco freigegeben).

Eine Person kann nicht gleichzeitig bei zwei Richtern stehen. Die Überschneidungsprüfung
(db.zeitplan_ueberschneidungen) und „Automatisch verteilen“ (db.automatische_zeitplan_verteilung) werten deshalb
nach alter und neuer PO auch zwei Starts desselben Hundeführers mit verschiedenen Hunden, die sich zeitlich
überlappen. Ein Mindestabstand wie beim Dreikampf gilt dafür nicht. Pläne ohne solche Hundeführer bleiben
unverändert. Alle Namen und Kennzeichnungen sind erfunden.
"""

import datetime
import os
import tempfile
import unittest
from unittest.mock import patch

import db_zeitplan
from db import (
    NeuerTeilnehmer,
    add_teilnehmer,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    automatische_zeitplan_verteilung,
    berechne_zeitplan,
    init_db,
    list_zeitplan_eintraege,
    set_veranstaltung,
    verschiebe_zeitplan_eintrag_zu_richter,
    zeitplan_ueberschneidungen,
)

ALTE_PO = "2026-12-12"
NEUE_PO = "2027-01-09"


class _Termin(unittest.TestCase):
    def setUp(self):
        fd, self.pfad = tempfile.mkstemp(suffix=".sqlite")
        os.close(fd)
        os.remove(self.pfad)  # init_db legt die Datei selbst an
        self.conn = init_db(self.pfad)
        self.nummer = 0

    def tearDown(self):
        self.conn.close()
        os.remove(self.pfad)

    def _neuer_termin(self) -> None:
        """Für Schleifen über mehrere Fälle: frische Termin-Datei (die alte wird geschlossen und gelöscht)."""
        self.tearDown()
        self.setUp()

    def _datum(self, datum: str) -> None:
        set_veranstaltung(self.conn, verein="Testverein", datum=datum)

    def _melden(self, nachname, vorname, hund, chip, art="ED", stufe=1, disziplin="Trümmerfeld") -> int:
        self.nummer += 1
        return add_teilnehmer(self.conn, NeuerTeilnehmer(
            nachname=nachname, vorname=vorname, rufname_hund=hund, chip_nr=chip, art=art, stufe=stufe,
            disziplin=disziplin if art == "ED" else None, startnummer=self.nummer,
        ))

    def _starts_je_teilnehmer(self) -> dict[int, list[tuple[datetime.datetime, datetime.datetime, int]]]:
        starts: dict[int, list] = {}
        for spur in berechne_zeitplan(self.conn):
            for z in spur["zeilen"]:
                if z["typ"] == "pruefung" and z["teilnehmer"] is not None:
                    starts.setdefault(z["teilnehmer"]["id"], []).append((z["start"], z["ende"], spur["richter_id"]))
        return starts

    def _ueberlappen(self, a: int, b: int) -> bool:
        starts = self._starts_je_teilnehmer()
        return any(sa < eb and sb < ea for sa, ea, _ in starts[a] for sb, eb, _ in starts[b])


class TestErkennung(_Termin):
    """Markierung im Reiter Zeitplan, Warnliste und Rückfrage vor dem PDF beruhen auf zeitplan_ueberschneidungen."""

    def _zwei_richter_gleichzeitig(self):
        """Nachstellung F3: Trümmer LK 1 bei Richter 1, Fläche LK 1 bei Richter 2, beide um 09:00."""
        arko = self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        bonny = self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        return arko, bonny

    def test_hundefuehrer_mit_zwei_hunden_gleichzeitig(self):
        arko, bonny = self._zwei_richter_gleichzeitig()
        for datum in (ALTE_PO, NEUE_PO, ""):
            with self.subTest(datum=datum):
                self._datum(datum)
                konflikte = zeitplan_ueberschneidungen(self.conn)
                self.assertEqual(len(konflikte), 1)
                k = konflikte[0]
                self.assertTrue(k["hundefuehrer"])
                self.assertTrue(k["gleichzeitig"])
                self.assertEqual({k["erste"]["teilnehmer"]["id"], k["zweite"]["teilnehmer"]["id"]}, {arko, bonny})
                self.assertNotEqual(k["erste"]["richter_id"], k["zweite"]["richter_id"])

    def test_schreibweise_des_namens_zaehlt_nicht(self):
        self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        self._melden(" achter ", "ANNA", "Bonny", "999000000000002", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        self._datum(ALTE_PO)
        self.assertEqual([k["hundefuehrer"] for k in zeitplan_ueberschneidungen(self.conn)], [True])

    def test_andere_person_ist_keine_ueberschneidung(self):
        for vorname, nachname in (("Anna", "Bechter"), ("Anne", "Achter")):
            with self.subTest(person=f"{vorname} {nachname}"):
                self._neuer_termin()
                self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
                self._melden(nachname, vorname, "Bonny", "999000000000002", disziplin="Flächensuche")
                add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
                add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
                for datum in (ALTE_PO, NEUE_PO):
                    self._datum(datum)
                    self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])

    def test_kein_mindestabstand_fuer_den_hundefuehrer(self):
        """Direkt nacheinander (09:00-09:10 und 09:10-09:20) ist keine Überschneidung, auch mit Mindestabstand."""
        self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        self._melden("Ost", "Otto", "Cäsar", "999000000000003", disziplin="Flächensuche")
        self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        for datum in (ALTE_PO, NEUE_PO):
            with self.subTest(datum=datum):
                set_veranstaltung(self.conn, verein="Testverein", datum=datum, dk_mindestabstand="30")
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])

    def test_teilweise_ueberlappung_zaehlt(self):
        """Verschiedene Dauern: 09:00-09:15 und 09:10-09:20 überlappen sich."""
        self._melden("Ost", "Otto", "Cäsar", "999000000000003", disziplin="Flächensuche")
        self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 15)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        self._datum(ALTE_PO)
        self.assertEqual([k["hundefuehrer"] for k in zeitplan_ueberschneidungen(self.conn)], [True])

    def test_dreikampf_und_einzeldisziplin_mit_verschiedenen_hunden(self):
        dk = self._melden("Achter", "Anna", "Arko", "999000000000001", art="DK")
        ed = self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "DK", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        self._datum(ALTE_PO)
        konflikte = zeitplan_ueberschneidungen(self.conn)
        self.assertEqual(len(konflikte), 1)
        self.assertEqual({konflikte[0]["erste"]["teilnehmer"]["id"], konflikte[0]["zweite"]["teilnehmer"]["id"]},
                         {dk, ed})

    def test_derselbe_hund_bleibt_bei_der_bisherigen_regel(self):
        """Derselbe Hund zählt nicht als Hundeführer-Konflikt: ab der neuen PO ist er dasselbe Team (mit
        Mindestabstand), nach alter PO bleibt es wie bisher (die Doppelmeldung meldet die Teilnehmerliste)."""
        self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Flächensuche")
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Trümmerfeld", 10)
        add_zeitplan_pruefungsblock(self.conn, add_zeitplan_richter(self.conn), "ED", 1, "Flächensuche", 10)
        self._datum(ALTE_PO)
        self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
        self._datum(NEUE_PO)
        self.assertEqual([k["hundefuehrer"] for k in zeitplan_ueberschneidungen(self.conn)], [False])

    def test_ohne_nachname_keine_zuordnung(self):
        zeilen = []
        basis = datetime.datetime(2027, 1, 9, 9, 0)
        for tid in (1, 2):
            zeilen.append((tid, [{
                "typ": "pruefung", "eintrag_id": tid, "start": basis, "ende": basis + datetime.timedelta(minutes=10),
                "disziplin": "Trümmerfeld",
                "teilnehmer": {"id": tid, "nachname": " ", "vorname": "Anna", "rufname_hund": f"Hund{tid}"},
            }]))
        self.assertEqual(db_zeitplan._ueberschneidungen_in_zeilen(zeilen, 10), [])


class TestZuAnderemRichter(_Termin):
    def test_bekannte_ueberschneidung_bleibt_dieselbe_in_anderer_reihenfolge(self):
        """Bonny und Cora überschneiden sich schon vorher. Rückt Bonny durch den Umzug hinter Cora, ist das keine neue
        Überschneidung: Der Block behält seine Uhrzeit, statt dahinter zu landen."""
        self._melden("Achter", "Anna", "Arko", "999000000000001", stufe=3)
        self._melden("Achter", "Anna", "Bonny", "999000000000002", stufe=3, disziplin="Flächensuche")
        self._melden("Ost", "Otto", "Dina", "999000000000003", disziplin="Flächensuche")
        self._melden("Achter", "Anna", "Cora", "999000000000004", disziplin="Flächensuche")
        self._datum(ALTE_PO)
        eins, zwei = add_zeitplan_richter(self.conn), add_zeitplan_richter(self.conn)
        umzug = add_zeitplan_pruefungsblock(self.conn, eins, "ED", 3, "Trümmerfeld", 10)
        dort = add_zeitplan_pruefungsblock(self.conn, zwei, "ED", 3, "Flächensuche", 20)
        add_zeitplan_pruefungsblock(self.conn, eins, "ED", 1, "Flächensuche", 10)
        self.assertEqual(verschiebe_zeitplan_eintrag_zu_richter(self.conn, umzug, zwei, nach_uhrzeit=True), "09:00")
        self.assertEqual([e["id"] for e in list_zeitplan_eintraege(self.conn, zwei)], [umzug, dort])


class TestAutomatischVerteilen(_Termin):
    def _f3_termin(self):
        """Nachstellung F3: Anna Achter mit Arko (Trümmer LK 1) und Bonny (Fläche LK 1), je zwei weitere Teams."""
        arko = self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
        bonny = self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
        for i, (nachname, disziplin) in enumerate((("Bauer", "Trümmerfeld"), ("Christ", "Trümmerfeld"),
                                                   ("Dorn", "Flächensuche"), ("Eck", "Flächensuche"))):
            self._melden(nachname, "Test", f"Hund{i}", f"99900000000010{i}", disziplin=disziplin)
        return arko, bonny

    def test_f3_ohne_ueberschneidung(self):
        for datum in (ALTE_PO, NEUE_PO):
            with self.subTest(datum=datum):
                self._neuer_termin()
                self._datum(datum)
                arko, bonny = self._f3_termin()
                richter = [add_zeitplan_richter(self.conn) for _ in range(2)]
                automatische_zeitplan_verteilung(self.conn, richter, standard_dauer_minuten=10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
                self.assertFalse(self._ueberlappen(arko, bonny))

    def test_wartezeit_wenn_nur_die_beiden_hunde_gemeldet_sind(self):
        """Je Gruppe nur ein Team: die Rotation hilft nicht, also kommt eine Wartezeit vor einen Block."""
        for datum in (ALTE_PO, NEUE_PO):
            with self.subTest(datum=datum):
                self._neuer_termin()
                self._datum(datum)
                arko = self._melden("Achter", "Anna", "Arko", "999000000000001", disziplin="Trümmerfeld")
                bonny = self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
                richter = [add_zeitplan_richter(self.conn) for _ in range(2)]
                automatische_zeitplan_verteilung(self.conn, richter, standard_dauer_minuten=10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
                self.assertFalse(self._ueberlappen(arko, bonny))
                pausen = [e for r in richter for e in list_zeitplan_eintraege(self.conn, r) if e["typ"] == "pause"]
                self.assertEqual([p["bezeichnung"] for p in pausen], [db_zeitplan.WARTEZEIT_BEZEICHNUNG_ED])

    def test_dreikampf_und_einzeldisziplin(self):
        for datum in (ALTE_PO, NEUE_PO):
            with self.subTest(datum=datum):
                self._neuer_termin()
                self._datum(datum)
                dk = self._melden("Achter", "Anna", "Arko", "999000000000001", art="DK")
                ed = self._melden("Achter", "Anna", "Bonny", "999000000000002", disziplin="Flächensuche")
                for i in range(3):
                    self._melden(f"Team{i}", "Test", f"Hund{i}", f"99900000000020{i}", art="DK")
                    self._melden(f"Solo{i}", "Test", f"Hund{i}", f"99900000000030{i}", disziplin="Flächensuche")
                richter = [add_zeitplan_richter(self.conn) for _ in range(3)]
                automatische_zeitplan_verteilung(self.conn, richter, standard_dauer_minuten=10)
                self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])
                self.assertFalse(self._ueberlappen(dk, ed))


class TestVorschlagOhneSolcheHundefuehrer(_Termin):
    """Ohne Hundeführer mit mehreren Hunden ist der Vorschlag derselbe wie ohne die neue Prüfung."""

    SZENARIEN = (
        # (DK je LK, ED je (LK, Disziplin))
        ({1: 4}, {(1, "Trümmerfeld"): 3, (1, "Flächensuche"): 2}),
        ({1: 2, 2: 3}, {(1, "Trümmerfeld"): 5, (2, "Behältnisstrecke"): 1}),
        ({1: 1}, {(1, "Trümmerfeld"): 1, (1, "Flächensuche"): 1, (1, "Behältnisstrecke"): 1}),
        ({}, {(1, "Trümmerfeld"): 6, (1, "Flächensuche"): 2}),
        ({1: 5, 3: 2}, {}),
    )

    def _vorschlag(self, richter: list[int]) -> list[list[tuple]]:
        automatische_zeitplan_verteilung(self.conn, richter, standard_dauer_minuten=10)
        return [[(e["typ"], e["art"], e["stufe"], e["disziplin"], e["dauer_minuten"], e["bezeichnung"],
                  e["startversatz"]) for e in list_zeitplan_eintraege(self.conn, r)] for r in richter]

    def test_gleicher_vorschlag(self):
        for nr, (dk, ed) in enumerate(self.SZENARIEN):
            for datum in (ALTE_PO, NEUE_PO):
                for anzahl_richter in (1, 2, 3, 4):
                    with self.subTest(szenario=nr, datum=datum, richter=anzahl_richter):
                        self._neuer_termin()
                        self._datum(datum)
                        lfd = 0
                        for stufe, anzahl in dk.items():
                            for _ in range(anzahl):
                                lfd += 1
                                self._melden(f"Name{lfd}", "Test", f"Hund{lfd}", f"9990000001{lfd:05d}", art="DK",
                                             stufe=stufe)
                        for (stufe, disziplin), anzahl in ed.items():
                            for _ in range(anzahl):
                                lfd += 1
                                self._melden(f"Name{lfd}", "Test", f"Hund{lfd}", f"9990000001{lfd:05d}",
                                             stufe=stufe, disziplin=disziplin)
                        richter = [add_zeitplan_richter(self.conn) for _ in range(anzahl_richter)]
                        mit = self._vorschlag(richter)
                        with patch.object(db_zeitplan, "_hundefuehrer_schluessel", lambda t: None):
                            ohne = self._vorschlag(richter)
                        self.assertEqual(mit, ohne)


class TestDemoFreitag(_Termin):
    """Funktionstest 12/2026, N3: Die Demo an einem Freitag nach der neuen PO beginnt um 12:00 (PO 8.2) und löst so
    ihren eigenen Freitag-Hinweis nicht aus. Die Bedienung prüft test_gui_demo."""

    FAELLE = (
        (datetime.date(2027, 1, 1), "12:00"),   # Freitag, Stichtag
        (datetime.date(2027, 1, 8), "12:00"),   # Freitag
        (datetime.date(2027, 1, 2), None),      # Samstag (demo_daten.NEUE_PO_DATUM)
        (datetime.date(2026, 12, 31), None),    # Donnerstag, alte PO
        (datetime.date(2026, 12, 25), None),    # Freitag, alte PO: kein Hinweis, Standardbeginn
    )

    def test_zeitplan_start_und_kein_freitag_hinweis(self):
        import demo_daten
        from db import get_veranstaltung
        from db_zeitplan import _zeitplan_startzeit
        from shs_core import freitag_beginn_zu_frueh

        self.assertIsNone(demo_daten.zeitplan_start(demo_daten.NEUE_PO_DATUM))
        for datum, erwartet in self.FAELLE:
            with self.subTest(datum=datum):
                self._neuer_termin()
                self.assertEqual(demo_daten.zeitplan_start(datum), erwartet)
                set_veranstaltung(self.conn, **demo_daten.veranstaltung(datum))
                beginn = _zeitplan_startzeit(get_veranstaltung(self.conn))
                self.assertEqual(beginn.strftime("%H:%M"), erwartet or "09:00")
                self.assertFalse(freitag_beginn_zu_frueh(datum, beginn.time()))
                # Gegenprobe: mit dem Standardbeginn käme der Hinweis genau an den Freitagen der neuen PO.
                self.assertEqual(freitag_beginn_zu_frueh(datum, demo_daten.ZEITPLAN_STANDARD_START),
                                 erwartet is not None)

    def test_demo_plan_beginnt_frueher_nicht(self):
        """Der automatische Vorschlag der Demo-Teilnehmer beginnt am Freitag um 12:00 und hat keine Überschneidung."""
        import demo_daten
        from db import zeitplan_richter_aus_veranstaltung_anlegen

        datum = datetime.date(2027, 1, 8)
        set_veranstaltung(self.conn, **demo_daten.veranstaltung(datum))
        for eintrag in demo_daten.teilnehmer(neue_po=True):
            add_teilnehmer(self.conn, NeuerTeilnehmer(**eintrag["daten"]))
        zeitplan_richter_aus_veranstaltung_anlegen(self.conn)
        richter = [r["id"] for r in db_zeitplan.list_zeitplan_richter(self.conn)]
        automatische_zeitplan_verteilung(self.conn, richter, standard_dauer_minuten=10)
        starts = [z["start"] for spur in berechne_zeitplan(self.conn) for z in spur["zeilen"]]
        self.assertEqual(min(starts).strftime("%H:%M"), "12:00")
        self.assertEqual(zeitplan_ueberschneidungen(self.conn), [])


if __name__ == "__main__":
    unittest.main()
