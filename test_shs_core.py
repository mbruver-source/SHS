"""
Tests für shs_core.py.

Drei Ebenen:
1. Schnelle Grenzwert-Tests (laufen immer, keine externe Datei nötig).
2. Der "mind. 70 Punkte je Einzeldisziplin"-Test - das Kernstück dieser Datei, siehe
   Docstring von shs_core.py. Deckt genau den Fehler ab, der ursprünglich im Programm
   übersehen wurde: eine hohe Gesamtpunktzahl beim DK reicht NICHT, wenn eine einzelne
   Disziplin unter 70 Punkten liegt.
3. Erschöpfender Abgleich der Notenberechnung gegen die Original-Tabelle
   "Hilfstabelle Wertnote" aus SHS Prüfungsprogramm_V2026.ods - prüft für den
   "bestanden"-Bereich (>= 70 Punkte je Disziplin bzw. Summe >= 210 beim DK) wirklich
   JEDEN möglichen Punktwert gegen die im Original hinterlegten Werte. Läuft nur, wenn
   die Originaldatei unter ODS_PATH gefunden wird (siehe unten), wird sonst übersprungen.
"""

import datetime
import os
import unittest

import shs_core
from shs_core import (
    ABBRUCH_GRUENDE,
    ABBRUCH_GRUENDE_2027,
    DQ_GRUENDE,
    MINDESTPUNKTE_JE_DISZIPLIN,
    PO_2027_STICHTAG,
    Teilnehmerergebnis,
    abbruch_code,
    abbruch_listentext,
    berechne_rangliste,
    berechne_wertnote_dk,
    berechne_wertnote_ed,
    dq_code,
    dq_eintrag,
    FREITAG_FRUEHESTER_BEGINN,
    freitag_beginn_zu_frueh,
    UMMELDUNG_FRIST_TAGE,
    ummeldung_zu_spaet,
    platz_text,
    stechen_gilt,
    stechen_gruppen,
    suchpunkte_entschieden,
)

ODS_PATH = os.environ.get(
    "SHS_ODS_PATH", os.path.join(os.path.dirname(__file__), "SHS Prüfungsprogramm_V2026.ods")
)


class TestWertnoteGrenzwerte(unittest.TestCase):
    """Prüft die bekannten Notengrenzen aus dem Original an den kritischen Übergängen."""

    def test_ed_grenzwerte_im_bestandenen_bereich(self):
        faelle = [
            (100, "V"), (96, "V"),
            (95, "SG"), (90, "SG"),
            (89, "G"), (80, "G"),
            (79, "B"), (70, "B"),
        ]
        for punkte, erwartete_abk in faelle:
            with self.subTest(punkte=punkte):
                note = berechne_wertnote_ed(punkte)
                self.assertEqual(note.abkuerzung, erwartete_abk)
                self.assertTrue(note.bestanden)

        self.assertEqual(berechne_wertnote_ed(96).notentext, "Vorzüglich")
        self.assertEqual(berechne_wertnote_ed(95).notentext, "Sehr Gut")
        self.assertEqual(berechne_wertnote_ed(70).notentext, "Befriedigend")

    def test_ed_unter_70_punkten_ist_nicht_bestanden(self):
        # Genau die Regel, die ursprünglich fehlte: unter 70 Punkten -> "nicht Bestanden",
        # unabhängig davon, wie "gut" der Wert sonst aussähe.
        for punkte in (69, 50, 36, 35, 1, 0):
            with self.subTest(punkte=punkte):
                note = berechne_wertnote_ed(punkte)
                self.assertEqual(note.abkuerzung, "nB")
                self.assertEqual(note.notentext, "nicht Bestanden")
                self.assertFalse(note.bestanden)
                self.assertEqual(note.punkte, punkte)  # Punktzahl bleibt trotzdem sichtbar

    def test_ed_ungueltige_punktzahl_wirft_fehler(self):
        with self.assertRaises(ValueError):
            berechne_wertnote_ed(101)
        with self.assertRaises(ValueError):
            berechne_wertnote_ed(-1)

    def test_dk_grenzwerte_im_bestandenen_bereich(self):
        # Alle drei Disziplinen jeweils gleich hoch, damit die Summe den Tabellengrenzen entspricht.
        faelle = [
            (100, 100, 100, "V"),   # 300
            (96, 95, 95, "V"),      # 286
            (95, 95, 95, "SG"),     # 285
            (90, 90, 90, "SG"),     # 270
            (90, 89, 90, "G"),      # 269
            (80, 80, 80, "G"),      # 240
            (80, 79, 80, "B"),      # 239
            (70, 70, 70, "B"),      # 210, exakt die Mindestpunktzahl in jeder Disziplin
        ]
        for t, f, b, erwartete_abk in faelle:
            with self.subTest(t=t, f=f, b=b):
                note = berechne_wertnote_dk(t, f, b)
                self.assertEqual(note.abkuerzung, erwartete_abk)
                self.assertTrue(note.bestanden)
                self.assertEqual(note.punkte, t + f + b)

    def test_dk_eine_disziplin_unter_70_ist_nicht_bestanden_trotz_hoher_summe(self):
        # Der ursprünglich gemeldete Fehler: Trümmerfeld und Flächensuche sind exzellent,
        # aber Behältnisstrecke liegt mit 69 Punkten unter der Mindestpunktzahl -> trotz einer
        # Summe von 269 (die für sich allein "Gut" wäre) lautet das Ergebnis "nicht Bestanden".
        note = berechne_wertnote_dk(100, 100, 69)
        self.assertEqual(note.notentext, "nicht Bestanden")
        self.assertEqual(note.abkuerzung, "nB")
        self.assertFalse(note.bestanden)
        self.assertEqual(note.punkte, 269)  # Summe wird weiterhin angezeigt, nur die Note ändert sich

        # Gilt unabhängig davon, welche der drei Disziplinen betroffen ist.
        self.assertFalse(berechne_wertnote_dk(69, 100, 100).bestanden)
        self.assertFalse(berechne_wertnote_dk(100, 69, 100).bestanden)
        self.assertFalse(berechne_wertnote_dk(69, 69, 69).bestanden)

    def test_mindestpunktzahl_konstante_ist_70(self):
        # Regressionsschutz: falls sich die Konstante versehentlich ändert, sollen die
        # Tests oben klar fehlschlagen statt still eine andere Grenze zu prüfen.
        self.assertEqual(MINDESTPUNKTE_JE_DISZIPLIN, 70)

    def test_dk_ungueltige_punktzahl_wirft_fehler(self):
        with self.assertRaises(ValueError):
            berechne_wertnote_dk(101, 50, 50)
        with self.assertRaises(ValueError):
            berechne_wertnote_dk(50, -1, 50)


class TestWertnoteGegenOriginaldatei(unittest.TestCase):
    """Erschöpfender Abgleich gegen die echte Original-Nachschlagetabelle -
    ausschließlich für den Bereich, der laut Originalformel überhaupt erreichbar ist
    (>= 70 Punkte je Disziplin; darunter liefert das Original hart "nicht Bestanden",
    ohne die Tabelle überhaupt nachzuschlagen - das wird oben separat getestet)."""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(ODS_PATH):
            raise unittest.SkipTest(
                f"Originaldatei nicht gefunden unter '{ODS_PATH}' - Abgleich wird übersprungen. "
                "Pfad über Umgebungsvariable SHS_ODS_PATH setzen, um den Test auszuführen."
            )
        try:
            import pandas as pd  # noqa: F401
        except ImportError:
            raise unittest.SkipTest("pandas nicht installiert - Abgleich wird übersprungen.")

    def test_ed_tabelle_ab_mindestpunktzahl_identisch(self):
        import pandas as pd

        df = pd.read_excel(ODS_PATH, sheet_name="Hilfstabelle Wertnote", engine="odf", header=None)
        ed = df.iloc[4:, [10, 12]].dropna(subset=[10])
        abweichungen = []
        geprueft = 0
        for _, row in ed.iterrows():
            punkte = int(row[10])
            if punkte < MINDESTPUNKTE_JE_DISZIPLIN:
                continue  # unterhalb der Mindestpunktzahl: siehe test_ed_unter_70_punkten_ist_nicht_bestanden
            geprueft += 1
            erwartete_abk = row[12]
            berechnete_abk = berechne_wertnote_ed(punkte).abkuerzung
            if berechnete_abk != erwartete_abk:
                abweichungen.append((punkte, erwartete_abk, berechnete_abk))
        self.assertEqual(
            abweichungen, [], f"{len(abweichungen)} Abweichungen zur Originaltabelle (ED): {abweichungen[:10]}"
        )
        self.assertEqual(geprueft, 100 - MINDESTPUNKTE_JE_DISZIPLIN + 1)

    def test_dk_tabelle_ab_mindestpunktzahl_identisch(self):
        import pandas as pd

        df = pd.read_excel(ODS_PATH, sheet_name="Hilfstabelle Wertnote", engine="odf", header=None)
        dk = df.iloc[4:, [15, 17]].dropna(subset=[15])
        mindestsumme = MINDESTPUNKTE_JE_DISZIPLIN * 3
        abweichungen = []
        geprueft = 0
        for _, row in dk.iterrows():
            punkte = int(row[15])
            if punkte < mindestsumme:
                continue  # bei so geringer Summe wäre ohnehin mind. eine Einzeldisziplin < 70
            geprueft += 1
            erwartete_abk = row[17]
            # Möglichst gleichmäßig auf die drei Disziplinen verteilt (jede <= 100), damit
            # jede Disziplin für sich >= 70 bleibt - Summe bleibt exakt `punkte`.
            basis, rest = divmod(punkte, 3)
            t, f, b = (basis + 1 if i < rest else basis for i in range(3))
            berechnete_abk = berechne_wertnote_dk(t, f, b).abkuerzung
            if berechnete_abk != erwartete_abk:
                abweichungen.append((punkte, erwartete_abk, berechnete_abk))
        self.assertEqual(
            abweichungen, [], f"{len(abweichungen)} Abweichungen zur Originaltabelle (DK): {abweichungen[:10]}"
        )
        self.assertEqual(geprueft, 300 - mindestsumme + 1)


def _wn(punkte: int, bestanden: bool = True):
    """Testhilfe: baut eine Wertnote mit gegebener Gesamtpunktzahl, ohne dass der genaue
    Notentext für die Rangberechnung eine Rolle spielt."""
    from shs_core import Wertnote

    return Wertnote(punkte=punkte, notentext="Test", abkuerzung="T", bestanden=bestanden)


class TestRangliste(unittest.TestCase):
    def test_einfache_rangfolge_ohne_gleichstand(self):
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "DK LK 1", _wn(250)),
            Teilnehmerergebnis("2", "B", "DK LK 1", _wn(280)),
            Teilnehmerergebnis("3", "C", "DK LK 1", _wn(200)),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        by_name = {t.name: t for t in rangliste}
        self.assertEqual(by_name["B"].platzierung, 1)
        self.assertEqual(by_name["A"].platzierung, 2)
        self.assertEqual(by_name["C"].platzierung, 3)
        self.assertTrue(all(t.von_startern == 3 for t in rangliste))

    def test_gleichstand_teilt_sich_platz_und_naechster_rang_ueberspringt(self):
        # Zwei Teilnehmer mit identischer Punktzahl -> beide Platz 1, nächster Rang ist 3 (nicht 2)
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "ED LK 2 Trümmerfeld", _wn(90)),
            Teilnehmerergebnis("2", "B", "ED LK 2 Trümmerfeld", _wn(90)),
            Teilnehmerergebnis("3", "C", "ED LK 2 Trümmerfeld", _wn(85)),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        by_name = {t.name: t for t in rangliste}
        self.assertEqual(by_name["A"].platzierung, 1)
        self.assertEqual(by_name["B"].platzierung, 1)
        self.assertEqual(by_name["C"].platzierung, 3)

    def test_leistungsklassen_werden_getrennt_gerankt(self):
        # Ein Teilnehmer mit niedrigerer Punktzahl in einer anderen LK darf trotzdem Platz 1 sein
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "DK LK 1", _wn(200)),
            Teilnehmerergebnis("2", "B", "DK LK 3", _wn(290)),
            Teilnehmerergebnis("3", "C", "DK LK 3", _wn(250)),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        by_name = {t.name: t for t in rangliste}
        self.assertEqual(by_name["A"].platzierung, 1)
        self.assertEqual(by_name["A"].von_startern, 1)
        self.assertEqual(by_name["B"].platzierung, 1)
        self.assertEqual(by_name["B"].von_startern, 2)
        self.assertEqual(by_name["C"].platzierung, 2)

    def test_nicht_bestandene_bekommen_keine_platzierung_aber_zaehlen_bei_startern(self):
        # Entspricht der Original-Rankingliste: "nicht Bestanden" -> Kürzel "nB" statt einer
        # Platzzahl, aber weiterhin Teil von "Anzahl Starter".
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "DK LK 1", _wn(280, bestanden=True)),
            Teilnehmerergebnis("2", "B", "DK LK 1", _wn(269, bestanden=False)),  # z.B. eine Disziplin < 70
            Teilnehmerergebnis("3", "C", "DK LK 1", _wn(250, bestanden=True)),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        by_name = {t.name: t for t in rangliste}
        self.assertEqual(by_name["A"].platzierung, 1)
        self.assertEqual(by_name["C"].platzierung, 2)
        self.assertIsNone(by_name["B"].platzierung)
        # B hat trotz höherer Punktzahl als C keine bessere (oder überhaupt eine) Platzierung.
        self.assertTrue(all(t.von_startern == 3 for t in rangliste))

    def test_alle_nicht_bestanden_ergibt_keine_platzierungen(self):
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "ED LK 1 Trümmerfeld", _wn(50, bestanden=False)),
            Teilnehmerergebnis("2", "B", "ED LK 1 Trümmerfeld", _wn(60, bestanden=False)),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        self.assertTrue(all(t.platzierung is None for t in rangliste))
        self.assertTrue(all(t.von_startern == 2 for t in rangliste))


class TestNeuePOFreitagUndUmmeldung(unittest.TestCase):
    """Neue PO 8.2 (Freitag nicht vor 12:00) und 6.1 (Ummeldung spätestens 6 Tage vorher),
    Marco 15.12.2026: Hinweis bzw. Rückfrage, beides nur ab PO_2027_STICHTAG."""

    FREITAG = datetime.date(2027, 1, 8)

    def test_freitag_vor_zwoelf_uhr(self):
        self.assertEqual(FREITAG_FRUEHESTER_BEGINN, datetime.time(12, 0))
        self.assertEqual(self.FREITAG.weekday(), 4)
        self.assertTrue(freitag_beginn_zu_frueh(self.FREITAG, datetime.time(9, 0)))
        self.assertTrue(freitag_beginn_zu_frueh(self.FREITAG, datetime.time(11, 59)))
        self.assertFalse(freitag_beginn_zu_frueh(self.FREITAG, datetime.time(12, 0)))
        self.assertFalse(freitag_beginn_zu_frueh(self.FREITAG, datetime.time(13, 30)))

    def test_freitag_nur_freitags_und_nur_neue_po(self):
        self.assertEqual(datetime.date(2027, 1, 1).weekday(), 4)  # Stichtag selbst ist ein Freitag
        self.assertTrue(freitag_beginn_zu_frueh(datetime.date(2027, 1, 1), datetime.time(9, 0)))
        for tag in (datetime.date(2027, 1, 7), datetime.date(2027, 1, 9)):  # Do, Sa
            self.assertFalse(freitag_beginn_zu_frueh(tag, datetime.time(9, 0)), tag)
        self.assertEqual(datetime.date(2026, 12, 25).weekday(), 4)
        self.assertFalse(freitag_beginn_zu_frueh(datetime.date(2026, 12, 25), datetime.time(9, 0)))
        self.assertFalse(freitag_beginn_zu_frueh(None, datetime.time(9, 0)))
        self.assertFalse(freitag_beginn_zu_frueh(self.FREITAG, None))

    def test_ummeldung_frist(self):
        self.assertEqual(UMMELDUNG_FRIST_TAGE, 6)
        pruefung = datetime.date(2027, 3, 13)
        tage_davor = lambda n: pruefung - datetime.timedelta(days=n)  # noqa: E731
        self.assertFalse(ummeldung_zu_spaet(pruefung, tage_davor(30)))
        self.assertFalse(ummeldung_zu_spaet(pruefung, tage_davor(6)))  # genau 6 Tage: noch rechtzeitig
        self.assertTrue(ummeldung_zu_spaet(pruefung, tage_davor(5)))
        self.assertTrue(ummeldung_zu_spaet(pruefung, pruefung))  # am Prüfungstag
        self.assertTrue(ummeldung_zu_spaet(pruefung, tage_davor(-3)))  # danach

    def test_ummeldung_nur_neue_po(self):
        alt = datetime.date(2026, 12, 31)
        self.assertFalse(ummeldung_zu_spaet(alt, alt))
        self.assertFalse(ummeldung_zu_spaet(None, datetime.date(2027, 3, 13)))
        # Stichtag: auch eine Prüfung am 01.01.2027 fragt, wenn heute zu nah dran ist.
        self.assertTrue(ummeldung_zu_spaet(datetime.date(2027, 1, 1), datetime.date(2026, 12, 28)))


class TestNeuePO2027OhneStechen(unittest.TestCase):
    """PO1 (PO_01012027.md, Marco 01.11.2026): ab der neuen PO entfällt das Stechen."""

    def test_stichtag_entscheidet(self):
        self.assertEqual(PO_2027_STICHTAG, datetime.date(2027, 1, 1))
        self.assertTrue(stechen_gilt(datetime.date(2026, 12, 31)))
        self.assertFalse(stechen_gilt(datetime.date(2027, 1, 1)))
        self.assertFalse(stechen_gilt(datetime.date(2027, 6, 1)))
        self.assertTrue(stechen_gilt(None))  # ohne Datum bleibt es beim Stechen

    def _gleichstand_um_platz_1(self):
        return [
            Teilnehmerergebnis("1", "A", "ED LK 1 Trümmerfeld", _wn(96)),
            Teilnehmerergebnis("2", "B", "ED LK 1 Trümmerfeld", _wn(96)),
            Teilnehmerergebnis("3", "C", "ED LK 1 Trümmerfeld", _wn(90)),
        ]

    def test_ohne_stechen_teilen_sich_punktgleiche_platz_1(self):
        # Auch ein (aus der Zeit vor dem Stichtag) gespeicherter Sieger wird ignoriert.
        rangliste = berechne_rangliste(self._gleichstand_um_platz_1(), {"1"}, mit_stechen=False)
        by_name = {t.name: t for t in rangliste}
        self.assertEqual({n: (t.platzierung, t.stechen) for n, t in by_name.items()},
                         {"A": (1, None), "B": (1, None), "C": (3, None)})
        self.assertEqual(platz_text(by_name["A"]), "1. von 3")
        self.assertEqual(stechen_gruppen(rangliste), {})

    def test_mit_stechen_unveraendert(self):
        rangliste = berechne_rangliste(self._gleichstand_um_platz_1())
        self.assertEqual({t.name: t.stechen for t in rangliste}, {"A": "offen", "B": "offen", "C": None})
        self.assertEqual(list(stechen_gruppen(rangliste)), ["ED LK 1 Trümmerfeld"])
        rangliste = berechne_rangliste(self._gleichstand_um_platz_1(), {"2"})
        by_name = {t.name: t for t in rangliste}
        self.assertEqual({n: t.platzierung for n, t in by_name.items()}, {"A": 2, "B": 1, "C": 3})
        # Nach entschiedenem Stechen bleibt die Gruppe erhalten (Auswahl wieder änderbar).
        self.assertEqual({t.name for t in stechen_gruppen(rangliste)["ED LK 1 Trümmerfeld"]}, {"A", "B"})

    def test_neue_po_suchpunkte_entscheiden_auf_jedem_platz(self):
        # PO1 (neue PO 15.3, Marco 15.12.2026): gleiche Endpunkte -> höhere Suchpunkte vorn,
        # auch unterhalb von Platz 1; erst bei gleichen Suchpunkten geteilter Platz.
        lk = "DK LK 1"
        teilnehmer = [
            Teilnehmerergebnis("1", "A", lk, _wn(280), suchpunkte=170),
            Teilnehmerergebnis("2", "B", lk, _wn(280), suchpunkte=172),
            Teilnehmerergebnis("3", "C", lk, _wn(250), suchpunkte=150),
            Teilnehmerergebnis("4", "D", lk, _wn(250), suchpunkte=150),
            Teilnehmerergebnis("5", "E", lk, _wn(250), suchpunkte=140),
        ]
        rangliste = berechne_rangliste(teilnehmer, mit_stechen=False)
        self.assertEqual({t.name: t.platzierung for t in rangliste},
                         {"B": 1, "A": 2, "C": 3, "D": 3, "E": 5})

    def test_alte_po_ignoriert_suchpunkte(self):
        teilnehmer = [
            Teilnehmerergebnis("1", "A", "ED LK 1 Fläche", _wn(90), suchpunkte=50),
            Teilnehmerergebnis("2", "B", "ED LK 1 Fläche", _wn(90), suchpunkte=55),
            Teilnehmerergebnis("3", "C", "ED LK 1 Fläche", _wn(80), suchpunkte=50),
            Teilnehmerergebnis("4", "D", "ED LK 1 Fläche", _wn(80), suchpunkte=44),
        ]
        rangliste = berechne_rangliste(teilnehmer)
        self.assertEqual({t.name: t.platzierung for t in rangliste}, {"A": 1, "B": 1, "C": 3, "D": 3})

    def test_suchpunkte_entschieden_gruppen_je_lk(self):
        """PO1 (neue PO 15.3): nur Bestandene mit gleicher Endpunktzahl und verschiedenen Plätzen bilden eine
        Gruppe; Gruppen nach Punkten absteigend, innerhalb nach Platz, Leistungsklassen nach dem Schlüssel."""
        lk1, lk2 = "ED LK 1 Fläche", "ED LK 2 Fläche"
        teilnehmer = [
            # LK 1 in umgekehrter Reihenfolge eingegeben, damit die Sortierung nach Platz greift.
            Teilnehmerergebnis("4", "D", lk1, _wn(80), suchpunkte=40),
            Teilnehmerergebnis("3", "C", lk1, _wn(80), suchpunkte=45),
            Teilnehmerergebnis("2", "B", lk1, _wn(90), suchpunkte=50),
            Teilnehmerergebnis("1", "A", lk1, _wn(90), suchpunkte=55),
            # Gleiche Punkte UND gleiche Suchpunkte: geteilter Platz, keine Gruppe.
            Teilnehmerergebnis("5", "E", lk1, _wn(70), suchpunkte=30),
            Teilnehmerergebnis("6", "F", lk1, _wn(70), suchpunkte=30),
            # Einzelner Bestandener mit 75 Punkten neben einem Nichtbestandenen mit 75: keine Gruppe.
            Teilnehmerergebnis("7", "G", lk1, _wn(75), suchpunkte=35),
            Teilnehmerergebnis("8", "H", lk1, _wn(75, bestanden=False), suchpunkte=20),
            Teilnehmerergebnis("9", "I", lk2, _wn(85), suchpunkte=50),
            Teilnehmerergebnis("10", "J", lk2, _wn(85), suchpunkte=40),
            # LK 2 mit einem Einzelnen: keine Gruppe.
            Teilnehmerergebnis("11", "K", lk2, _wn(95), suchpunkte=40),
        ]
        rangliste = berechne_rangliste(teilnehmer, mit_stechen=False)
        gruppen = suchpunkte_entschieden(rangliste)
        namen = {lk: [[t.name for t in g] for g in gs] for lk, gs in gruppen.items()}
        self.assertEqual(namen, {lk1: [["A", "B"], ["C", "D"]], lk2: [["I", "J"]]})
        self.assertEqual(list(gruppen), [lk1, lk2])
        # Der Sortierschlüssel bestimmt die Reihenfolge der Leistungsklassen.
        umgekehrt = suchpunkte_entschieden(rangliste, sortierschluessel=lambda lk: -int(lk.split()[2]))
        self.assertEqual(list(umgekehrt), [lk2, lk1])
        self.assertEqual(suchpunkte_entschieden([]), {})
        # Mutationstest 16.12.2026: Die Rangliste kommt schon nach Platz sortiert an; auch eine umgekehrte Eingabe
        # ergibt Gruppen in Platzreihenfolge.
        rueckwaerts = suchpunkte_entschieden(list(reversed(rangliste)))
        self.assertEqual({lk: [[t.name for t in g] for g in gs] for lk, gs in rueckwaerts.items()},
                         {lk1: [["A", "B"], ["C", "D"]], lk2: [["I", "J"]]})


class TestGruendeAbbruchDq(unittest.TestCase):
    """R7/PO4/PO5: gespeicherte Abbruch- und DQ-Gründe einer Ergebniszeile und ihre Texte."""

    def test_abbruch_code_nur_mit_abbruch(self):
        self.assertIsNone(abbruch_code(None))
        self.assertIsNone(abbruch_code({}))
        # Grund gespeichert, aber kein Abbruch (mehr): kein Code.
        self.assertIsNone(abbruch_code({"abbruch": 0, "abbruch_grund": "ungehorsam"}))
        self.assertIsNone(abbruch_code({"abbruch": 0, "abbruch_grund_neu": "fehlverhalten"}))
        self.assertEqual(abbruch_code({"abbruch": 1, "abbruch_grund": "ungehorsam"}), "ungehorsam")
        self.assertEqual(abbruch_code({"abbruch": 1, "abbruch_grund_neu": "fehlverhalten"}), "fehlverhalten")
        self.assertIsNone(abbruch_code({"abbruch": 1, "abbruch_grund": "unbekannt"}))

    def test_dq_code_nur_mit_disqualifikation(self):
        self.assertIsNone(dq_code(None))
        self.assertIsNone(dq_code({}))
        self.assertIsNone(dq_code({"disqualifiziert": 0, "dq_grund": "fehlverhalten_hf"}))
        self.assertEqual(dq_code({"disqualifiziert": 1, "dq_grund": "fehlverhalten_hf"}), "fehlverhalten_hf")
        self.assertIsNone(dq_code({"disqualifiziert": 1, "dq_grund": "unbekannt"}))
        self.assertIsNone(dq_code({"disqualifiziert": 1}))

    def test_status_ein_text_fuer_desktop_und_web(self):
        for dq, abbruch, text in ((None, None, None), ("ohne_grund", None, "disqualifiziert"), ("unbekannt", None, "disqualifiziert"),
                                  ("fehlverhalten_hf", "fehlverhalten", "disqualifiziert: Unsportliches Verhalten des Hundeführers"),
                                  (None, "ohne_grund", "Abbruch"), (None, "fehlverhalten", "Abbruch: Fehlverhalten des Hundes/Hundeführers"),
                                  (None, "fremd", "Abbruch: fremd")):
            with self.subTest(dq=dq, abbruch=abbruch):
                self.assertEqual(shs_core.ergebnis_status_text(dq, abbruch), text)

    def test_punkte_gesperrt_und_teilbewertung(self):
        """Disqualifiziert: nie Punkte. Abbruch ohne Grund: bisherige PO keine, neue PO Teilbewertung. Abbruch mit Grund: Teilbewertung."""
        for dq, abbruch, alt, neu in ((False, None, False, False), (True, None, True, True), (True, "fehlverhalten", True, True),
                                      (False, "ohne_grund", True, False), (False, "fehlverhalten", False, False)):
            ergebnis = {"disqualifiziert": int(dq), "abbruch": int(abbruch is not None),
                        "abbruch_grund": abbruch if abbruch != "ohne_grund" else None}
            for neue_po, gesperrt in ((False, alt), (True, neu)):
                with self.subTest(dq=dq, abbruch=abbruch, neue_po=neue_po):
                    self.assertEqual(shs_core.abbruch_wert(ergebnis), abbruch)
                    self.assertEqual(shs_core.punkte_gesperrt(dq, abbruch, neue_po), gesperrt)
                    self.assertEqual(shs_core.teilbewertung_gilt(ergebnis, neue_po), abbruch is not None and not gesperrt)

    def test_punkte_lesen_nur_ziffern(self):
        for text, punkte in (("45", 45), (" 45 ", 45), ("0", 0), ("007", 7), ("-5", -5), ("", None), ("  ", None)):
            self.assertEqual(shs_core.punkte_lesen(text), punkte)
        for text in ("4_5", "+5", "--5", "-", "45,", "4.5", "٤٥", "²", "x"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                shs_core.punkte_lesen(text)

    def test_abbruch_statustext_ohne_teilbewertung(self):
        """A6 (Marco 16.12.2026): Status- und Berichtstexte nennen den Grund ohne
        „(Teilbewertung)“; die Auswahlliste behält den Zusatz. Andere Gründe bleiben unverändert."""
        from shs_core import abbruch_statustext

        self.assertEqual(abbruch_statustext("fehlverhalten"), "Fehlverhalten des Hundes/Hundeführers")
        self.assertTrue(abbruch_listentext("fehlverhalten").endswith("(Teilbewertung)"))
        self.assertIsNone(abbruch_statustext(None))
        self.assertIsNone(abbruch_statustext("unbekannt"))
        for code in ABBRUCH_GRUENDE:
            self.assertEqual(abbruch_statustext(code), abbruch_listentext(code))

    def test_abbruch_listentext(self):
        self.assertIsNone(abbruch_listentext(None))
        self.assertIsNone(abbruch_listentext("unbekannt"))
        self.assertEqual(abbruch_listentext("fehlverhalten"), "Fehlverhalten des Hundes/Hundeführers (Teilbewertung)")
        for code, (text, _eintrag) in ABBRUCH_GRUENDE.items():
            self.assertEqual(abbruch_listentext(code), text)
        for code, (text, _eintrag) in ABBRUCH_GRUENDE_2027.items():
            self.assertEqual(abbruch_listentext(code), text)

    def test_listentexte_nach_po_wortlaut(self):
        """A6 (Marco 16.12.2026): Auswahltexte nach PO-Wortlaut, Codes und Einträge unverändert."""
        self.assertEqual({code: texte[0] for code, texte in DQ_GRUENDE.items()},
                         {"sozialvertraeglichkeit": "Mangelhafte Sozialverträglichkeit",
                          "fehlverhalten_hf": "Unsportliches Verhalten des Hundeführers"})
        self.assertEqual({code: texte[1] for code, texte in DQ_GRUENDE.items()},
                         {"sozialvertraeglichkeit": "Disqualifikation wegen mangelhafter Sozialverträglichkeit",
                          "fehlverhalten_hf": "Disqualifikation wegen unsportlichen Verhaltens des Hundeführers"})
        self.assertEqual(ABBRUCH_GRUENDE_2027["fehlverhalten"],
                         ("Fehlverhalten des Hundes/Hundeführers (Teilbewertung)",
                          "Abbruch wegen Fehlverhalten des Hundes/Hundeführers"))

    def test_dq_eintrag_nach_po(self):
        """QS-Befund 15.12.2026: vor dem Stichtag der Eintrag der bisherigen PO, ab dann der neuen."""
        self.assertEqual(dq_eintrag("fehlverhalten_hf", neue_po=False), "Disqualifikation wegen unsportlichen Verhaltens")
        self.assertEqual(dq_eintrag("fehlverhalten_hf", neue_po=True),
                         "Disqualifikation wegen unsportlichen Verhaltens des Hundeführers")
        for neue_po in (False, True):
            self.assertEqual(dq_eintrag("sozialvertraeglichkeit", neue_po),
                             DQ_GRUENDE["sozialvertraeglichkeit"][1])
            self.assertIsNone(dq_eintrag(None, neue_po))
            self.assertIsNone(dq_eintrag("unbekannt", neue_po))


if __name__ == "__main__":
    unittest.main(verbosity=2)
