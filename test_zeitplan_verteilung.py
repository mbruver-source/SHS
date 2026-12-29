"""„Automatisch verteilen…“ füllt Wartezeiten mit passenden Blöcken (UX-Test 12/2026, Marco 24.12.2026).

Verglichen wird mit dem Vorschlag ohne diesen Schritt: nie eine neue Überschneidung, jede Prüfung genau einmal, nie
ein späteres Ende. Alle Namen sind erfunden.
"""

import datetime
import itertools
import os
import random
import time
import unittest
from collections import Counter
from unittest.mock import patch

import db_zeitplan
from db import (
    ALLE_DISZIPLINEN,
    NeuerTeilnehmer,
    add_teilnehmer,
    add_zeitplan_pause_bei_allen,
    add_zeitplan_richter,
    automatische_zeitplan_verteilung,
    berechne_zeitplan,
    get_veranstaltung,
    init_db,
    list_teilnehmer,
    list_zeitplan_eintraege,
    pausen_vorschau,
    set_veranstaltung,
    verschiebe_zeitplan_eintrag,
    verschiebe_zeitplan_eintrag_zu_richter,
    verteilung_vorschau,
    zeitplan_disziplin_einzeln,
    zeitplan_gruppen,
    zeitplan_stand,
    zeitplan_stand_herstellen,
    zeitplan_ueberschneidungen,
)

WARTEN = ("Wartezeit (DK)", "Wartezeit")


class _Verteilung(unittest.TestCase):
    def _termin(self, gruppen, richter: int, datum="2026-11-14", abstand="10", namen=None):
        """gruppen: (Art, LK, Disziplin, Anzahl)."""
        conn = init_db(":memory:")
        self.addCleanup(conn.close)
        set_veranstaltung(conn, verein="Testverein", datum=datum, dk_mindestabstand=abstand, zeitplan_start="09:00")
        nummer = 0
        for art, stufe, disziplin, anzahl in gruppen:
            for _ in range(anzahl):
                nummer += 1
                add_teilnehmer(conn, NeuerTeilnehmer(
                    nachname=namen(nummer) if namen else f"Name{nummer}", vorname="Test", rufname_hund=f"Hund{nummer}",
                    art=art, stufe=stufe, disziplin=disziplin if art == "ED" else None, startnummer=nummer))
        return conn, [add_zeitplan_richter(conn, f"Richter {i + 1}") for i in range(richter)]

    def _plan(self, conn, richter):
        return [[(e["typ"], e["art"], e["stufe"], e["disziplin"], e["dauer_minuten"], e["bezeichnung"],
                  e["startversatz"]) for e in list_zeitplan_eintraege(conn, r)] for r in richter]

    def _verteilen(self, conn, richter, dauer=10, pause=None):
        automatische_zeitplan_verteilung(conn, richter, dauer, pause=pause)
        ohne_pause = self._plan(conn, richter)
        if pause:
            add_zeitplan_pause_bei_allen(conn, pause[0], pause[1], "Mittagspause", fest=pause[2])
        return ohne_pause

    def _bisher(self, conn, richter, dauer=10, pause=None):
        with patch.object(db_zeitplan, "_frueher_fertiger_plan", lambda plan, *_a: plan), \
                patch.object(db_zeitplan, "_ohne_ueberschneidungen", lambda plan, *_a: plan):
            return self._verteilen(conn, richter, dauer, pause)

    def _ende(self, conn):
        return max(z["ende"] for s in berechne_zeitplan(conn) for z in s["zeilen"] if z["typ"] == "pruefung")

    def _konflikte(self, conn):
        return {(k["teilnehmer"]["id"], k["hundefuehrer"],
                 frozenset((k[z]["art"], k[z]["stufe"], k[z]["disziplin"]) for z in ("erste", "zweite")))
                for k in zeitplan_ueberschneidungen(conn)}

    def _warten(self, conn, richter):
        return sum(e["dauer_minuten"] for r in richter for e in list_zeitplan_eintraege(conn, r)
                   if e["bezeichnung"] in WARTEN)

    def _doppelte_disziplin(self, conn) -> float:
        """Minuten, in denen eine Disziplin bei mehreren Richtern zugleich läuft."""
        # Je Team statt je Block: Ein unterbrochener Block reicht über die Pause hinweg, in der niemand sucht.
        zeilen = [z for s in berechne_zeitplan(conn) for z in s["zeilen"] if z["typ"] == "pruefung"]
        minuten = 0
        for disziplin in ALLE_DISZIPLINEN:
            zeiten = [(z["start"], z["ende"]) for z in zeilen if z["disziplin"] == disziplin]
            grenzen = sorted({z for paar in zeiten for z in paar})
            for a, b in zip(grenzen, grenzen[1:]):
                laufend = sum(start <= a and b <= ende for start, ende in zeiten)
                minuten += max(0, laufend - 1) * (b - a).total_seconds() / 60
        return minuten


class TestFrueherFertig(_Verteilung):
    def test_dritter_richter_wartet_nicht_am_anfang(self):
        """Der Fall aus dem UX-Test: Ende 10:40, obwohl Blöcke in die Wartezeit passten; möglich ist 10:10, wenn eine
        Disziplin auch bei zwei Richtern gleichzeitig laufen darf."""
        conn, richter = self._termin((("DK", 1, None, 3), ("ED", 2, "Trümmerfeld", 3), ("ED", 3, "Flächensuche", 3),
                                      ("ED", 3, "Trümmerfeld", 2)), 3)
        self._bisher(conn, richter)
        self.assertEqual(self._ende(conn).strftime("%H:%M"), "10:40")
        self.assertTrue(any(list_zeitplan_eintraege(conn, r)[0]["bezeichnung"] in WARTEN for r in richter))
        self._verteilen(conn, richter)
        self.assertEqual(self._ende(conn).strftime("%H:%M"), "10:10")
        self.assertFalse(any(list_zeitplan_eintraege(conn, r)[0]["bezeichnung"] in WARTEN for r in richter))
        self.assertEqual(zeitplan_ueberschneidungen(conn), [])

    def test_sechzig_starts_und_fuenf_richter_dauern_nicht_lange(self):
        rng = random.Random(3)
        gruppen = [("DK" if rng.random() < 0.35 else "ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN), 1)
                   for _ in range(60)]
        conn, richter = self._termin(gruppen, 5, datum="2027-03-06")
        beginn = time.perf_counter()
        self._verteilen(conn, richter)
        self.assertLess(time.perf_counter() - beginn, 5)  # gemessen 0,3 s; Reserve für langsame Rechner

    def test_viele_starts_weniger_hundefuehrer_dauern_nicht_lange(self):
        """120 Starts von zehn Hundeführern dauerten rund 8 s, das Fenster stand so lange still."""
        rng = random.Random(4)
        gruppen = [("DK" if rng.random() < 0.4 else "ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN), 1)
                   for _ in range(120)]
        conn, richter = self._termin(gruppen, 4, namen=lambda _n: f"Name{rng.randint(1, 10)}")
        beginn = time.process_time()  # Rechenzeit, unabhängig von der übrigen Last
        automatische_zeitplan_verteilung(conn, richter, 10, pause=("12:00", 45, True), disziplin_einzeln=True)
        self.assertLess(time.process_time() - beginn, 5)  # gemessen unter 1 s; Reserve für langsame Rechner

    def test_aufwand_ist_begrenzt(self):
        """Prüfungen von einer Minute bei vier Stunden Mindestabstand: Die Suche hört auf, jede Prüfung steht im Plan."""
        conn, richter = self._termin((("DK", 1, None, 8), ("ED", 1, "Trümmerfeld", 5)), 3, abstand="240")
        aufrufe = {}
        for grenze in (float("inf"), 500):
            for planer in (db_zeitplan._Listenplaner, db_zeitplan._Minutenplaner):
                with patch.object(db_zeitplan, "_GROESSTER_AUFWAND", grenze), \
                        patch.object(planer, "planen", autospec=True, side_effect=planer.planen) as planen:
                    self._verteilen(conn, richter, dauer=1)
                aufrufe[planer, grenze] = planen.call_count
        for planer in (db_zeitplan._Listenplaner, db_zeitplan._Minutenplaner):
            self.assertLess(aufrufe[planer, 500], aufrufe[planer, float("inf")] / 2)
        self.assertEqual(sum(e["typ"] == "pruefung" for r in richter for e in list_zeitplan_eintraege(conn, r)), 4)


    def test_mittagspause_zaehlt_beim_vergleich_der_plaene(self):
        """Mit der Pause gerechnet endet ein anderer Plan früher als der, der ohne sie der beste wäre."""
        f, t, b = "Flächensuche", "Trümmerfeld", "Behältnisstrecke"
        for gruppen, pause, ohne, mit in (
                ((("DK", 3, f, 2), ("DK", 1, t, 2), ("ED", 2, t, 1)), ("10:00", 30, False), "10:40", "10:10"),
                ((("ED", 2, f, 2), ("DK", 3, b, 2), ("ED", 3, f, 2), ("ED", 2, b, 3)), ("10:00", 30, True),
                 "10:50", "10:10")):
            with self.subTest(pause=pause):
                conn, richter = self._termin(gruppen, 2)
                automatische_zeitplan_verteilung(conn, richter, 10)  # die Pause bleibt unberücksichtigt
                add_zeitplan_pause_bei_allen(conn, pause[0], pause[1], "Mittagspause", fest=pause[2])
                self.assertEqual(self._ende(conn).strftime("%H:%M"), ohne)
                self._verteilen(conn, richter, pause=pause)
                self.assertEqual(self._ende(conn).strftime("%H:%M"), mit)

    def test_ab_drei_richtern_auch_bei_gleichem_ende_weniger_wartezeit(self):
        gruppen = (("ED", 2, "Behältnisstrecke", 2), ("ED", 1, "Flächensuche", 3), ("DK", 3, None, 1))
        conn, richter = self._termin(gruppen, 3)
        self._bisher(conn, richter)
        self.assertEqual((self._ende(conn).strftime("%H:%M"), self._warten(conn, richter)), ("09:50", 30))
        self._verteilen(conn, richter)
        self.assertEqual((self._ende(conn).strftime("%H:%M"), self._warten(conn, richter)), ("09:50", 10))


class TestZufaelligeTermine(_Verteilung):
    def test_gleiche_disziplin_gleichzeitig_kostet_ohne_haken_nichts(self):
        """Marco 25.12.2026: Ohne den Haken entscheidet „dieselbe Disziplin gleichzeitig“ nur zwischen sonst gleich
        guten Plänen. Der Tag endet nie später als ganz ohne diese Rücksicht, und keine Überschneidung kommt hinzu."""
        planen, bewerten = db_zeitplan._Listenplaner.planen, db_zeitplan._plan_bewerten
        ab, bis = int(os.environ.get("SHS_ZUFALL_AB", 0)), int(os.environ.get("SHS_ZUFALL_BIS", 40))
        weniger = 0
        for saat in range(ab, bis):
            rng = random.Random(saat)
            personen = rng.choice((6, 12, 1000))  # mehrere Hunde je Hundeführer
            gruppen = [("DK" if rng.random() < 0.4 else "ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN),
                        rng.randint(1, 5)) for _ in range(rng.choice((3, 5, 7)))]
            conn, richter = self._termin(
                gruppen, rng.randint(2, 5), datum=rng.choice(("2026-11-14", "2027-03-06")),
                abstand=rng.choice(("0", "10", "30", "60")), namen=lambda _n: f"Name{rng.randint(1, personen)}")
            dauer = rng.choice((5, 10, 15, 20))
            pause = rng.choice((None, None, ("12:00", 45, True), ("11:00", 30, True), ("10:30", 30, False)))
            with self.subTest(saat=saat, richter=len(richter), pause=pause):
                with patch.object(db_zeitplan._Listenplaner, "planen",
                                  lambda planer, rangfolge, _meiden, spaetestens: planen(
                                      planer, rangfolge, False, spaetestens)), \
                        patch.object(db_zeitplan, "_plan_bewerten", lambda *a, **k: (*bewerten(*a, **k)[:2], 0.0)):
                    self._verteilen(conn, richter, dauer, pause)
                ohne = (self._ende(conn), self._konflikte(conn))
                doppelt = self._doppelte_disziplin(conn)
                self._verteilen(conn, richter, dauer, pause)
                self.assertLessEqual(self._ende(conn), ohne[0])
                self.assertLessEqual(self._konflikte(conn), ohne[1])
                weniger += self._doppelte_disziplin(conn) < doppelt
            conn.close()
        if bis - ab >= 40:
            self.assertGreater(weniger, (bis - ab) // 10)  # bei Gleichstand wirkt sie

    def test_schneller_vergleich_findet_dieselben_ueberschneidungen(self):
        """_Starts.ueberschneidungen und _ueberschneidungen_in_zeilen: zwei Rechenwege, eine Regel."""
        gefunden = Counter()
        for saat in range(60):
            rng = random.Random(f"regel{saat}")
            conn = init_db(":memory:")
            for nummer in range(1, rng.randint(4, 15)):
                art = rng.choice(("ED", "DK"))
                add_teilnehmer(conn, NeuerTeilnehmer(
                    nachname=f"Name{rng.randint(1, 4)}", vorname="Test", rufname_hund=rng.choice(("", "Rex", "Bo")),
                    chip_nr=rng.choice(("", "", "900000000000001", "900000000000002")), art=art, stufe=1,
                    disziplin=rng.choice(ALLE_DISZIPLINEN) if art == "ED" else None, startnummer=nummer))
            teilnehmer = list_teilnehmer(conn)
            plan = {richter: [{"id": f"{richter}-{nr}", "typ": "pruefung", "stufe": 1, "startversatz": rng.randint(0, 3),
                               "dauer_minuten": 10, "art": rng.choice(("ED", "DK")),
                               "disziplin": rng.choice(ALLE_DISZIPLINEN)} for nr in range(2)] for richter in range(3)}
            zeilen = [(r, [z for z in db_zeitplan._zeitplan_zeilen(e, teilnehmer, datetime.datetime(1900, 1, 1, 9))
                           if z["teilnehmer"]]) for r, e in plan.items()]
            alle = [z for _r, liste in zeilen for z in liste]
            for neue_po in (False, True):
                for abstand in (0, 15):
                    def schluessel(a, b, hundefuehrer):
                        return a["teilnehmer"]["id"], a["eintrag_id"], b["teilnehmer"]["id"], b["eintrag_id"], hundefuehrer
                    langsam = sorted(schluessel(k["erste"], k["zweite"], k["hundefuehrer"])
                                     for k in db_zeitplan._ueberschneidungen_in_zeilen(zeilen, abstand, neue_po))
                    schnell = sorted(schluessel(*k) for k in db_zeitplan._Starts(teilnehmer).ueberschneidungen(
                        alle, abstand, neue_po))
                    self.assertEqual(schnell, langsam)
                    gefunden[neue_po] += len(langsam)
            conn.close()
        self.assertGreater(min(gefunden[False], gefunden[True]), 100)

    def _vorschau_pruefen(self, conn, richter, dauer, pause):
        """Der Text vor dem Verteilen nennt genau die Zeiten, die danach im Plan stehen, und ändert nichts."""
        vorher = zeitplan_stand(conn)
        vorschau = pausen_vorschau(conn, pause[0], pause[2], spuren=verteilung_vorschau(conn, richter, dauer, pause))
        self.assertEqual(zeitplan_stand(conn), vorher)
        automatische_zeitplan_verteilung(conn, richter, dauer, pause=pause)
        self.assertEqual([(v["richter_name"], v["beginn"], v["planende"]) for v in vorschau],
                         [(v["richter_name"], v["beginn"], v["planende"])
                          for v in pausen_vorschau(conn, pause[0], pause[2])])
        eingefuegt = add_zeitplan_pause_bei_allen(conn, pause[0], pause[1], "Mittagspause", fest=pause[2])
        self.assertEqual([(v["richter_name"], v["beginn"]) for v in vorschau], eingefuegt)

    @patch.object(db_zeitplan, "_ohne_ueberschneidungen", lambda plan, *_a: plan)  # siehe TestLieberLaenger
    def test_nie_schlechter_als_bisher(self):
        ab, bis = int(os.environ.get("SHS_ZUFALL_AB", 0)), int(os.environ.get("SHS_ZUFALL_BIS", 60))
        frueher = 0
        for saat in range(ab, bis):
            rng = random.Random(saat)
            anzahl = rng.choice((2, 4, 8, 12, 20, 35, 60))
            personen = max(2, anzahl // rng.choice((1, 1, 2)))  # mehrere Hunde je Hundeführer
            gruppen = [("DK" if rng.random() < 0.35 else "ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN), 1)
                       for _ in range(anzahl)]
            conn, richter = self._termin(
                gruppen, rng.randint(1, 5), datum=rng.choice(("2026-11-14", "2027-03-06")),
                abstand=rng.choice(("0", "10", "15", "30")), namen=lambda _n: f"Name{rng.randint(1, personen)}")
            dauer = rng.choice((5, 8, 10, 20))
            pause = rng.choice((None, None, ("10:00", 30, False), ("10:30", 45, True), ("12:00", 30, True)))
            with self.subTest(saat=saat, richter=len(richter), pause=pause):
                if pause:
                    self._vorschau_pruefen(conn, richter, dauer, pause)
                bisher = self._bisher(conn, richter, dauer, pause)
                ende, konflikte = self._ende(conn), self._konflikte(conn)
                doppelt, warten = self._doppelte_disziplin(conn), self._warten(conn, richter)
                neu = self._verteilen(conn, richter, dauer, pause)
                self.assertLessEqual(self._ende(conn), ende)
                self.assertLessEqual(self._konflikte(conn), konflikte)
                if (self._ende(conn), self._konflikte(conn), self._warten(conn, richter)) == (ende, konflikte, warten):
                    self.assertLessEqual(self._doppelte_disziplin(conn), doppelt)  # entscheidet nur bei Gleichstand
                self.assertEqual(
                    sorted(e[1:4] for spur in neu for e in spur if e[0] == "pruefung"),
                    sorted((g["art"], g["stufe"], g["disziplin"]) for g in zeitplan_gruppen(conn)))
                self.assertTrue(all(e[4] == dauer for spur in neu for e in spur if e[0] == "pruefung"))
                if len(richter) < 3 and neu != bisher:
                    self.assertLess(self._ende(conn), ende)
                frueher += self._ende(conn) < ende
                self.assertEqual(self._verteilen(conn, richter, dauer, pause), neu)  # gleiche Eingabe, gleicher Plan
            conn.close()
        if bis - ab >= 60:
            self.assertGreater(frueher, (bis - ab) // 10)


class TestLieberLaenger(_Verteilung):
    """Marco 25.12.2026: Lässt sich eine Überschneidung nur mit Wartezeit vermeiden, endet der Tag später; auf Wunsch
    läuft dieselbe Disziplin nie bei zwei Richtern gleichzeitig."""

    def test_disziplin_nur_bei_einem_richter_gleichzeitig(self):
        gruppen = (("ED", 1, "Trümmerfeld", 4), ("ED", 2, "Trümmerfeld", 4))
        conn, richter = self._termin(gruppen, 2)
        self.assertEqual(automatische_zeitplan_verteilung(conn, richter, 10), {"minuten": 0, "gruende": []})
        self.assertEqual((self._ende(conn).strftime("%H:%M"), self._doppelte_disziplin(conn)), ("09:40", 40))
        info = automatische_zeitplan_verteilung(conn, richter, 10, disziplin_einzeln=True)
        self.assertEqual(info, {"minuten": 40, "gruende": ["disziplin"]})
        self.assertEqual((self._ende(conn).strftime("%H:%M"), self._doppelte_disziplin(conn)), ("10:20", 0))
        # Die Wahl bleibt mit dem Termin gespeichert.
        self.assertEqual(automatische_zeitplan_verteilung(conn, richter, 10)["minuten"], 40)
        automatische_zeitplan_verteilung(conn, richter, 10, disziplin_einzeln=False)
        self.assertFalse(zeitplan_disziplin_einzeln(get_veranstaltung(conn)))
        self.assertEqual(self._ende(conn).strftime("%H:%M"), "09:40")

    def test_laengerer_tag_statt_ueberschneidung(self):
        """Großer Mindestabstand und eine Pause: Bisher stand das Team mit zu wenig Abstand im Plan."""
        conn, richter = self._termin((("DK", 2, None, 1),), 3, abstand="60")
        pause = ("09:30", 30, True)
        with patch.object(db_zeitplan, "_ohne_ueberschneidungen", lambda plan, *_a: plan):
            self._verteilen(conn, richter, pause=pause)
        ende = self._ende(conn)
        self.assertTrue(self._konflikte(conn))
        info = automatische_zeitplan_verteilung(conn, richter, 10, pause=pause)
        add_zeitplan_pause_bei_allen(conn, *pause[:2], "Mittagspause", fest=True)
        self.assertEqual(self._konflikte(conn), set())
        self.assertEqual([e.strftime("%H:%M") for e in (ende, self._ende(conn))], ["10:50", "11:30"])
        # Ohne Rücksicht auf das Team wäre um 09:10 Schluss.
        self.assertEqual(info, {"minuten": 140, "gruende": ["gleichzeitig"]})

    def test_verlaengerung_auch_bei_schon_entzerrtem_vorschlag_gemeldet(self):
        """Verifikation 25.12.2026: Ein Dreikampf-Team braucht zwischen drei Richtern Wartezeit; einfach verteilt
        stünde es um 09:00 bei allen dreien."""
        conn, richter = self._termin((("DK", 1, None, 1),), 3)
        self.assertEqual(automatische_zeitplan_verteilung(conn, richter, 10),
                         {"minuten": 40, "gruende": ["gleichzeitig"]})
        self.assertEqual(self._ende(conn).strftime("%H:%M"), "09:50")

    def test_nicht_laenger_als_noetig(self):
        """Verifikation 25.12.2026: Auch ein Vorschlag ohne Überschneidung endete zu spät, und die Meldung nannte eine
        Verlängerung, obwohl nichts zu vermeiden war."""
        conn, richter = self._termin((("ED", 3, "Flächensuche", 2), ("ED", 1, "Behältnisstrecke", 5),
                                      ("ED", 1, "Flächensuche", 3), ("ED", 1, "Trümmerfeld", 5),
                                      ("ED", 3, "Trümmerfeld", 3), ("ED", 2, "Flächensuche", 7), ("DK", 2, None, 3)), 3)
        pause = ("10:30", 30, False)
        # Die gemeldete Verlängerung ist der Unterschied zum Plan ohne Haken. Der hat keine Überschneidung, also liegt
        # es nur an der Disziplin.
        for einzeln, ende, meldung in ((False, "11:00", {"minuten": 0, "gruende": []}),
                                       (True, "11:30", {"minuten": 30, "gruende": ["disziplin"]})):
            info = automatische_zeitplan_verteilung(conn, richter, 10, pause=pause, disziplin_einzeln=einzeln)
            add_zeitplan_pause_bei_allen(conn, *pause[:2], "Mittagspause")
            self.assertEqual((self._ende(conn).strftime("%H:%M"), info), (ende, meldung))
            self.assertEqual(self._konflikte(conn), set())
        self.assertEqual(self._doppelte_disziplin(conn), 0)
        conn, richter = self._termin((("DK", 3, None, 4), ("ED", 2, "Flächensuche", 2), ("ED", 3, "Behältnisstrecke", 4)),
                                     4, abstand="30")
        automatische_zeitplan_verteilung(conn, richter, 20, pause=("12:00", 45, True))
        self.assertEqual(self._ende(conn).strftime("%H:%M"), "12:00")
        # Ohne Wartezeit im Plan, aber trotzdem länger: Einfach verteilt stünden alle vier Teams bei allen drei Richtern
        # zugleich und wären um 09:40 fertig.
        conn, richter = self._termin((("DK", 1, None, 4),), 3)
        self.assertEqual(automatische_zeitplan_verteilung(conn, richter, 10), {"minuten": 40, "gruende": ["gleichzeitig"]})
        self.assertEqual((self._ende(conn).strftime("%H:%M"), self._warten(conn, richter)), ("10:20", 0))
        # Der letzte Block läuft über die lose Pause: Sie folgt erst danach und verlängert die Prüfungen nicht.
        conn, richter = self._termin((("DK", 3, None, 3), ("ED", 3, "Flächensuche", 1)), 2, abstand="30")
        pause = ("11:30", 45, False)
        info = automatische_zeitplan_verteilung(conn, richter, 20, pause=pause)
        add_zeitplan_pause_bei_allen(conn, *pause[:2], "Mittagspause")
        self.assertEqual((self._ende(conn).strftime("%H:%M"), info["minuten"]), ("11:40", 40))

    def _mit_und_ohne_haken(self, conn, richter, dauer, pause=None):
        """Je Haken (Ende, Meldung); dazu das Ende der einfachen Verteilung ohne jede Rücksicht. Prüft, dass die Vorschau
        denselben Plan zeigt und dass ab drei Richtern der Plan ohne Haken auch bei gleichem Ende nicht schlechter ist."""
        ergebnis, guete = [], []
        for einzeln in (False, True):
            vorschau = pause and [
                (v["richter_name"], v["beginn"]) for v in pausen_vorschau(
                    conn, pause[0], pause[2], spuren=verteilung_vorschau(conn, richter, dauer, pause, einzeln))]
            info = automatische_zeitplan_verteilung(conn, richter, dauer, pause=pause, disziplin_einzeln=einzeln)
            if pause:
                self.assertEqual(vorschau, add_zeitplan_pause_bei_allen(conn, *pause[:2], "Mittagspause", fest=pause[2]))
            ergebnis.append((self._ende(conn), info))
            guete.append((self._ende(conn), self._warten(conn, richter), self._doppelte_disziplin(conn)))
        if len(richter) > 2:
            self.assertLessEqual(*guete)
        with patch.object(db_zeitplan, "_fertige_plaene", lambda _plan, einfach, *_a: (einfach, einfach)):
            self._verteilen(conn, richter, dauer, pause)
        return *ergebnis, self._ende(conn)

    def test_haken_nennt_nur_was_er_kostet(self):
        """Verifikation 25.12.2026: Ohne den Haken endete der Tag später als mit ihm, die Meldung nannte die Disziplin,
        obwohl der Haken nichts kostete, oder ließ sie weg, obwohl er etwas kostete."""
        f, t = "Flächensuche", "Trümmerfeld"
        nichts, zugleich = (0, []), ["gleichzeitig"]
        for gruppen, richter, dauer, abstand, ohne, mit in (
                ((("DK", 2, None, 3), ("ED", 2, f, 2)), 2, 20, "10", ("11:00", nichts), ("11:00", nichts)),
                ((("DK", 1, None, 1), ("ED", 1, t, 1)), 2, 10, "30", ("10:30", (70, [*zugleich, "abstand"])),
                 ("10:30", (70, [*zugleich, "abstand"]))),
                ((("DK", 2, None, 2), ("ED", 2, f, 4)), 3, 20, "10", ("10:40", (20, zugleich)),
                 ("11:00", (40, [*zugleich, "disziplin"])))):
            with self.subTest(gruppen=gruppen):
                conn, ids = self._termin(gruppen, richter, abstand=abstand)
                *ergebnis, _einfach = self._mit_und_ohne_haken(conn, ids, dauer)
                self.assertEqual([(ende.strftime("%H:%M"), (info["minuten"], info["gruende"])) for ende, info in ergebnis],
                                 [ohne, mit])

    def test_keine_wartezeit_wenn_ein_richter_alles_nacheinander_prueft(self):
        """Verifikation 25.12.2026: Vor der Pause nahm ein wartender Richter den Block, den der andere ohne Wartezeit
        hätte prüfen können. Der Tag endete gleich, aber mit drei „Wartezeit“-Zeilen."""
        conn, richter = self._termin((("DK", 1, None, 1),), 2, abstand="0")
        for einzeln in (False, True):
            automatische_zeitplan_verteilung(conn, richter, 20, pause=("09:30", 20, True), disziplin_einzeln=einzeln)
            self.assertEqual(self._warten(conn, richter), 0)
            add_zeitplan_pause_bei_allen(conn, "09:30", 20, "Mittagspause", fest=True)
            self.assertEqual(self._ende(conn).strftime("%H:%M"), "10:30")

    def test_zufaellig_mit_und_ohne_haken(self):
        """Ein Plan, der mit dem Haken gilt, gilt auch ohne ihn. Die gemeldeten Minuten sind die Summe der Gründe."""
        ab, bis = int(os.environ.get("SHS_ZUFALL_AB", 0)), int(os.environ.get("SHS_ZUFALL_BIS", 60))
        gekostet = 0
        for saat in range(ab, bis):
            rng = random.Random(f"haken{saat}")
            gruppen = [("DK", rng.randint(1, 2), None, rng.randint(1, 3))] + [
                ("ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN), rng.randint(1, 4))
                for _ in range(rng.randint(0, 3))]
            personen = rng.choice((5, 1000))
            conn, richter = self._termin(gruppen, rng.randint(2, 4), abstand=rng.choice(("0", "10", "30")),
                                         namen=lambda _n: f"Name{rng.randint(1, personen)}")
            pause = rng.choice((None, ("10:00", 30, True), ("10:15", 45, False)))
            with self.subTest(saat=saat, pause=pause):
                (ohne, info_ohne), (mit, info_mit), einfach = self._mit_und_ohne_haken(
                    conn, richter, rng.choice((10, 15, 20)), pause)
                self.assertLessEqual(ohne, mit)
                haken = int((mit - ohne).total_seconds() // 60)
                ueberschneidung = max(int((ohne - einfach).total_seconds() // 60), 0)
                self.assertEqual((info_ohne["minuten"], info_mit["minuten"]), (ueberschneidung, ueberschneidung + haken))
                self.assertEqual("disziplin" in info_mit["gruende"], haken > 0)
                self.assertEqual(bool({"gleichzeitig", "abstand"} & {*info_mit["gruende"]}), ueberschneidung > 0)
                self.assertEqual(info_ohne["gruende"], [g for g in info_mit["gruende"] if g != "disziplin"])
                gekostet += haken > 0
            conn.close()
        if bis - ab >= 60:
            self.assertGreater(gekostet, 5)

    def _regeln_pruefen(self, conn):
        """Unabhängig vom Programm nachgerechnet: jedes Team genau einmal je Block, nichts gleichzeitig, Lücken nur vor
        einer festen Pause, die Pause an der ersten möglichen Grenze zwischen zwei Teams. Liefert die Unterbrechungen."""
        def minuten(z):
            return (z.day - 1) * 1440 + z.hour * 60 + z.minute

        anzahl = 0
        for spur in berechne_zeitplan(conn):
            eintraege = {e["id"]: e for e in list_zeitplan_eintraege(conn, spur["richter_id"])}
            zeilen = [(minuten(z["start"]), minuten(z["ende"]), z["eintrag_id"],
                       z["typ"] == "pruefung" and z["teilnehmer"]["id"]) for z in spur["zeilen"]]
            jetzt = 9 * 60
            for start, ende, eintrag, _team in zeilen:
                self.assertEqual(ende - start, eintraege[eintrag]["dauer_minuten"])
                self.assertGreaterEqual(start, jetzt)
                if start > jetzt:
                    self.assertEqual("%02d:%02d" % divmod(start, 60), eintraege[eintrag]["fest_um"])
                jetzt = ende
            liste = sorted(eintraege.values(), key=lambda e: e["reihenfolge"])
            for stelle, e in enumerate(liste):
                eigene = [z for z in zeilen if z[2] == e["id"]]
                if e["typ"] == "pause":
                    self.assertEqual(len(eigene), 1)
                    continue
                teams = [t["id"] for t in list_teilnehmer(conn) if (t["art"], t["stufe"]) == (e["art"], e["stufe"])
                         and (t["art"] == "DK" or t["disziplin"] == e["disziplin"])]
                self.assertEqual(sorted(z[3] for z in eigene), sorted(teams))
                dahinter = list(itertools.takewhile(lambda e: e["typ"] == "pause", liste[stelle + 1:]))
                pause = next((e for e in dahinter if e["fest_um"]), None)
                if not pause:
                    self.assertTrue(all(a[1] == b[0] for a, b in zip(eigene, eigene[1:])))
                    continue
                beginn = next(z[0] for z in zeilen if z[2] == pause["id"])
                davor = sum(z[0] < beginn for z in eigene)
                wunsch = int(pause["fest_um"][:2]) * 60 + int(pause["fest_um"][3:])
                grenzen = [n for n in range(1, len(eigene)) if n * e["dauer_minuten"] >= 15
                           and eigene[0][0] + n * e["dauer_minuten"] >= wunsch > eigene[0][0]]
                if grenzen and (len(eigene) - grenzen[0]) * e["dauer_minuten"] >= 15:
                    self.assertEqual((davor, beginn), (grenzen[0], eigene[grenzen[0] - 1][1]))
                    anzahl += 1
                else:
                    self.assertEqual(davor, len(eigene))
        return anzahl

    def test_zufaellige_enge_termine(self):
        """Mit und ohne feste Pause, mit und ohne „nicht gleichzeitig“: nie eine Überschneidung zwischen zwei Blöcken;
        Verschieben hält die Regeln ein, und „Rückgängig“ stellt genau her."""
        ab, bis = int(os.environ.get("SHS_ZUFALL_AB", 0)), int(os.environ.get("SHS_ZUFALL_BIS", 60))
        laenger = unterbrochen = 0
        for saat in range(ab, bis):
            rng = random.Random(saat)
            anzahl = rng.choice((3, 6, 10, 18))
            gruppen = [("DK" if rng.random() < 0.5 else "ED", rng.randint(1, 3), rng.choice(ALLE_DISZIPLINEN),
                        rng.randint(1, 5)) for _ in range(anzahl // 3 + 1)]
            conn, richter = self._termin(
                gruppen, rng.randint(1, 5), datum=rng.choice(("2026-11-14", "2027-03-06")),
                abstand=rng.choice(("0", "10", "60")), namen=lambda _n: f"Name{rng.randint(1, anzahl)}")
            einzeln = rng.random() < 0.4
            pause = rng.choice((None, ("09:40", 30, True), ("10:10", 45, True), ("10:00", 30, False)))
            with self.subTest(saat=saat, einzeln=einzeln, pause=pause):
                info = automatische_zeitplan_verteilung(conn, richter, rng.choice((5, 7, 10, 20)), pause=pause,
                                                        disziplin_einzeln=einzeln)
                laenger += info["minuten"] > 0
                self.assertEqual(bool(info["minuten"]), bool(info["gruende"]))
                if pause:
                    add_zeitplan_pause_bei_allen(conn, pause[0], pause[1], "Mittagspause", fest=pause[2])
                konflikte = [k for k in zeitplan_ueberschneidungen(conn)
                             if k["erste"]["eintrag_id"] != k["zweite"]["eintrag_id"]]
                self.assertEqual(konflikte, [])
                if einzeln:
                    self._nie_zugleich(conn)
                unterbrochen += self._regeln_pruefen(conn)
                for _ in range(6):
                    vorher = zeitplan_stand(conn)
                    if not vorher["eintraege"]:
                        break
                    eintrag = rng.choice([e["id"] for r in richter for e in list_zeitplan_eintraege(conn, r)])
                    if rng.random() < 0.5:
                        verschiebe_zeitplan_eintrag(conn, eintrag, rng.choice((-1, 1)))
                    else:
                        verschiebe_zeitplan_eintrag_zu_richter(conn, eintrag, rng.choice(richter),
                                                               nach_uhrzeit=rng.random() < 0.7)
                    if not any(e["fest_um"] and e["teilt_block"] is None for r in richter
                               for e in list_zeitplan_eintraege(conn, r)):
                        self._regeln_pruefen(conn)
                    if rng.random() < 0.3:
                        self.assertTrue(zeitplan_stand_herstellen(conn, vorher, zeitplan_stand(conn)))
                        self.assertEqual(zeitplan_stand(conn), vorher)
            conn.close()
        if bis - ab >= 60:
            self.assertGreater(laenger, 3)
            self.assertGreater(unterbrochen, 3)

    def _nie_zugleich(self, conn):
        zeilen = [(z["start"], z["ende"], s["richter_id"], z["disziplin"]) for s in berechne_zeitplan(conn)
                  for z in s["zeilen"] if z["typ"] == "pruefung"]
        self.assertFalse([(a, b) for a in zeilen for b in zeilen
                          if a[3] == b[3] and a[2] < b[2] and a[0] < b[1] and b[0] < a[1]])


if __name__ == "__main__":
    unittest.main()
