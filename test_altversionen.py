"""Upgrade-Tests mit echten Dateien älterer Versionen (T3, mit Marco abgestimmt am 03.10.2026).

Die Dateien unter testdaten/altversionen/<tag>/ hat tools/altdaten_erzeugen.py mit dem Code
der jeweiligen alten Version geschrieben (nur erfundene Daten). Jede Datei wird hier mit dem
AKTUELLEN Code geöffnet (Migration) und geprüft: Stammdaten, Auswertung, Zeitplan,
PDF-Ausgaben und Wiederherstellung der Sicherungen. Die Dateien selbst bleiben unverändert -
getestet wird immer auf einer Kopie.

Inhalt jeder Altdatei (siehe Füllskript im Erzeugungs-Skript):
- ED LK 1 Trümmerfeld: Anna 96 (V, 1.), Ben 80 (G, 2.), Clara 69 (nB) -> "von 3"
- DK LK 2: Dieter 270 (SG, 1.); Emil nur Trümmerfeld -> ausstehend
- ED LK 2 Fläche: Frieda disqualifiziert (falls die Version das konnte, sonst ohne Ergebnis)
- ED LK 3 Behältnis: Gerd 100 Punkte, "Keine Teilnahme" (falls die Version das konnte)
- Zeitplan mit 2 Richtern und einer Mittagspause
"""

import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

import db
from db_sicherung import sicherung_inhalt, sicherung_wiederherstellen

ALTDATEN = Path(__file__).resolve().parent / "testdaten" / "altversionen"
PASSWORT = "Altdaten-Test-1"  # wie in tools/altdaten_erzeugen.py
VERSIONEN = sorted(
    (p for p in ALTDATEN.iterdir() if (p / "termin.sqlite").exists()) if ALTDATEN.exists() else [],
    key=lambda p: [int(x) for x in p.name.lstrip("v").split(".")],
)

try:
    import pdf_export
except ImportError:  # pragma: no cover - reportlab fehlt
    pdf_export = None


class TestAltversionen(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="altversion_"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_altdaten_vorhanden(self):
        self.assertGreaterEqual(len(VERSIONEN), 8, "testdaten/altversionen fehlt oder ist unvollständig")
        self.assertEqual(VERSIONEN[0].name, "v1.0.0")

    def test_altdaten_haben_wirklich_das_alte_datenmodell(self):
        """Sonst würde die Migration gar nicht geprüft: die Originaldateien (ungeöffnet) dürfen
        die erst später eingeführten Spalten noch nicht haben."""
        import sqlite3

        spalte_seit = {"keine_teilnahme": "1.0.39", "startnummer_bereiche": "1.0.40", "strasse": "1.0.3",
                       "disqualifiziert": "1.0.21", "abbruch_grund": "1.0.55"}
        tabelle = {"keine_teilnahme": "teilnehmer", "startnummer_bereiche": "veranstaltung",
                   "strasse": "teilnehmer", "disqualifiziert": "ergebnisse", "abbruch_grund": "ergebnisse"}
        for ordner in VERSIONEN:
            version = [int(x) for x in ordner.name.lstrip("v").split(".")]
            roh = sqlite3.connect((ordner / "termin.sqlite").as_uri() + "?mode=ro", uri=True)
            try:
                for spalte, seit in spalte_seit.items():
                    with self.subTest(version=ordner.name, spalte=spalte):
                        vorhanden = spalte in [r[1] for r in roh.execute(f"PRAGMA table_info({tabelle[spalte]})")]
                        self.assertEqual(vorhanden, version >= [int(x) for x in seit.split(".")])
            finally:
                roh.close()

    def test_notizspalten_kommen_in_alten_dateien_nicht_vor_der_einfuehrung_vor(self):
        """Notizen zum Bewertungsbogen (18.11.2026, noch nicht ausgeliefert): Die Einführungsversion steht
        erst beim Build fest. Deshalb keine feste Versionsnummer, sondern: Sobald eine Altdatei die Spalten
        hat, haben sie alle späteren auch (kein Sprung zurück), die älteste hat sie nicht, und die Datei der
        gerade eingetragenen Programmversion (version.py) hat sie, falls es schon eine gibt."""
        import sqlite3

        import version

        spalten = ("notiz_truemmerfeld", "notiz_flaechensuche", "notiz_behaeltnis")
        gesehen = False
        for ordner in VERSIONEN:
            roh = sqlite3.connect((ordner / "termin.sqlite").as_uri() + "?mode=ro", uri=True)
            try:
                vorhanden = [s in [r[1] for r in roh.execute("PRAGMA table_info(ergebnisse)")] for s in spalten]
            finally:
                roh.close()
            with self.subTest(version=ordner.name):
                self.assertIn(sum(vorhanden), (0, len(spalten)), "alle drei Notizspalten oder keine")
                if gesehen:
                    self.assertTrue(all(vorhanden), "Notizspalten dürfen in späteren Versionen nicht fehlen")
                if ordner.name == "v1.0.0":
                    self.assertFalse(any(vorhanden))
                gesehen = gesehen or all(vorhanden)
        if gesehen and any(o.name == f"v{version.VERSION}" for o in VERSIONEN):
            letzte = [o for o in VERSIONEN if o.name == f"v{version.VERSION}"][0]
            roh = sqlite3.connect((letzte / "termin.sqlite").as_uri() + "?mode=ro", uri=True)
            try:
                namen = [r[1] for r in roh.execute("PRAGMA table_info(ergebnisse)")]
            finally:
                roh.close()
            self.assertTrue(all(s in namen for s in spalten))

    def _oeffnen(self, version_ordner: Path):
        kopie = self.tmp / f"{version_ordner.name}.sqlite"
        shutil.copy(version_ordner / "termin.sqlite", kopie)
        return db.init_db(str(kopie)), kopie

    def _kann(self, version_ordner: Path) -> dict:
        return json.loads((version_ordner / "info.json").read_text(encoding="utf-8"))["kann"]

    def test_stammdaten_bleiben_erhalten(self):
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _ = self._oeffnen(ordner)
                try:
                    v = db.get_veranstaltung(conn)
                    self.assertEqual((v["verein"], v["datum"], v["ort"]), ("Altdaten-Testverein", "2026-11-14", "Teststadt"))
                    teilnehmer = {t["nachname"]: t for t in db.list_teilnehmer(conn)}
                    self.assertEqual(sorted(teilnehmer), ["Anna", "Ben", "Clara", "Dieter", "Emil", "Frieda", "Gerd"])
                    self.assertEqual(
                        [teilnehmer[n]["startnummer"] for n in ("Anna", "Ben", "Clara", "Dieter", "Emil", "Frieda", "Gerd")],
                        [1, 2, 3, 4, 5, 6, 7],
                    )
                    self.assertTrue(teilnehmer["Anna"]["bezahlt"])
                    self.assertEqual(teilnehmer["Anna"]["chip_nr"], "276000000000001")
                    self.assertEqual(teilnehmer["Dieter"]["gegenstand_2"], "Metall")
                    kann = self._kann(ordner)
                    if kann["kontaktfelder"]:
                        self.assertEqual(teilnehmer["Anna"]["strasse"], "Testweg")
                    if kann["halter"]:
                        self.assertEqual(teilnehmer["Anna"]["halter_nachname"], "Halterin")
                    if kann["geburtsdatum"]:
                        self.assertEqual(teilnehmer["Anna"]["geburtsdatum"], "1980-05-01")
                    if kann["richter_3"]:
                        self.assertEqual(v["wertungsrichter_3"], "Richter C")
                    # Neue Felder haben in alten Dateien sinnvolle Standardwerte.
                    self.assertEqual(bool(teilnehmer["Anna"]["keine_teilnahme"]), False)
                    self.assertIsNone(v["startnummer_bereiche"])
                    self.assertEqual(db.dk_mindestabstand(v), 10)
                finally:
                    conn.close()

    def test_auswertung_und_rangliste(self):
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _ = self._oeffnen(ordner)
                try:
                    kann = self._kann(ordner)
                    fertig, ausstehend = db.berechne_auswertung(conn)
                    erg = {t.name.split(",")[0]: t for t in fertig}
                    self.assertEqual((erg["Anna"].wertnote.abkuerzung, erg["Anna"].platzierung, erg["Anna"].von_startern), ("V", 1, 3))
                    self.assertEqual((erg["Ben"].wertnote.abkuerzung, erg["Ben"].platzierung), ("G", 2))
                    self.assertEqual((erg["Clara"].wertnote.abkuerzung, erg["Clara"].platzierung), ("nB", None))
                    self.assertEqual((erg["Dieter"].wertnote.abkuerzung, erg["Dieter"].gesamtpunkte), ("SG", 270))
                    ausstehend_namen = [t["nachname"] for t in ausstehend]
                    if kann.get("abbruchgrund"):
                        # Ab 1.0.55 (R7): Abbruch wegen Verletzung mit Teilbewertung.
                        self.assertEqual(
                            (erg["Emil"].wertnote.notentext, erg["Emil"].gesamtpunkte, erg["Emil"].platzierung),
                            ("Abbruch wegen Verletzung des Hundes", 80, None))
                    else:
                        self.assertIn("Emil", ausstehend_namen)
                    if kann["disqualifikation"]:
                        self.assertEqual(erg["Frieda"].wertnote.abkuerzung, "DISQ")
                    else:
                        self.assertIn("Frieda", ausstehend_namen)
                    if kann["keine_teilnahme"]:
                        self.assertNotIn("Gerd", erg)
                        self.assertNotIn("Gerd", ausstehend_namen)
                    else:
                        self.assertEqual(erg["Gerd"].wertnote.abkuerzung, "V")
                finally:
                    conn.close()

    def test_zeitplan_bleibt_erhalten_und_ist_berechenbar(self):
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _ = self._oeffnen(ordner)
                try:
                    richter = db.list_zeitplan_richter(conn)
                    self.assertEqual([r["name"] for r in richter], ["Richterin A", "Richter B"])
                    bloecke = db.berechne_zeitplan_bloecke(conn)
                    alle = [b for spur in bloecke for b in spur["bloecke"]]
                    self.assertIn("Mittagspause", [b.get("bezeichnung") for b in alle])
                    self.assertTrue(any(b["typ"] != "pause" for b in alle))
                    self.assertEqual(alle[0]["start"].strftime("%H:%M"), "08:30")
                    db.zeitplan_ueberschneidungen(conn)  # darf auf Altdaten nicht scheitern
                finally:
                    conn.close()

    def test_pausen_in_alten_dateien_unterbrechen_nichts(self):
        """Marco 25.12.2026: Ein schon verteilter Plan ändert sich beim Öffnen nicht. Dazu trägt keine Pause aus einer
        alten Datei das neue Kennzeichen, auch keine mit fester Uhrzeit."""
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _ = self._oeffnen(ordner)
                try:
                    eintraege = [e for r in db.list_zeitplan_richter(conn)
                                 for e in db.list_zeitplan_eintraege(conn, r["id"])]
                    self.assertTrue(any(e["typ"] == "pause" for e in eintraege))
                    self.assertEqual({e["teilt_block"] for e in eintraege}, {None})
                    self.assertFalse(db.zeitplan_disziplin_einzeln(db.get_veranstaltung(conn)))
                    conn.execute("UPDATE zeitplan_eintrag SET fest_um = '08:46' WHERE typ = 'pause'")
                    conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = 30 WHERE typ = 'pruefung'")
                    for spur in db.berechne_zeitplan_bloecke(conn):
                        for davor, block in zip(spur["bloecke"], spur["bloecke"][1:]):
                            self.assertGreaterEqual(block["start"], davor["ende"])
                finally:
                    conn.close()

    @unittest.skipIf(pdf_export is None, "reportlab nicht installiert")
    def test_pdf_ausgaben_funktionieren(self):
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _ = self._oeffnen(ordner)
                try:
                    anna = next(t["id"] for t in db.list_teilnehmer(conn) if t["nachname"] == "Anna")
                    ausgaben = {
                        "ergebnisliste": lambda p: pdf_export.erstelle_ergebnisliste_pdf(conn, p),
                        "etiketten": lambda p: pdf_export.erstelle_ergebnisliste_etiketten_pdf(conn, p),
                        "bewertungsbogen": lambda p: pdf_export.erstelle_bewertungsbogen_pdf(conn, anna, p),
                        "zeitplan": lambda p: pdf_export.erstelle_zeitplan_pdf(conn, p),
                    }
                    for name, erzeugen in ausgaben.items():
                        ziel = self.tmp / f"{ordner.name}_{name}.pdf"
                        erzeugen(str(ziel))
                        self.assertGreater(ziel.stat().st_size, 500, name)
                finally:
                    conn.close()

    def test_sicherungen_lassen_sich_wiederherstellen(self):
        for ordner in VERSIONEN:
            for datei, passwort in (("sicherung.zip", None), ("sicherung_passwort.zip", PASSWORT)):
                with self.subTest(version=ordner.name, sicherung=datei):
                    ziel = self.tmp / f"{ordner.name}_{datei}"
                    ziel.mkdir()
                    namen = sicherung_inhalt(str(ordner / datei), passwort=passwort)
                    self.assertEqual(namen, ["termin.sqlite"])
                    sicherung_wiederherstellen(
                        str(ordner / datei), {"termin.sqlite": "termin.sqlite"}, passwort=passwort, ordner=ziel
                    )
                    conn = db.init_db(str(ziel / "termin.sqlite"))
                    try:
                        self.assertEqual(len(db.list_teilnehmer(conn)), 7)
                    finally:
                        conn.close()

    def test_notizen_zum_bewertungsbogen_nach_der_migration(self):
        """Ältere Dateien bekommen die Notiz-Spalten (leer) und lassen sich beschreiben."""
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, _kopie = self._oeffnen(ordner)
                try:
                    ids = [t["id"] for t in db.list_teilnehmer(conn)]
                    for tid in ids:
                        ergebnis = db.get_ergebnis(conn, tid)
                        for spalte in db.NOTIZ_SPALTEN.values():
                            self.assertIsNone(ergebnis[spalte])
                    db.setze_notiz(conn, ids[0], "Trümmerfeld", "  Hund sehr aufmerksam  ")
                    self.assertEqual(db.get_ergebnis(conn, ids[0])["notiz_truemmerfeld"], "Hund sehr aufmerksam")
                    self.assertFalse(db.termin_werte_verletzt(conn))
                finally:
                    conn.close()

    def test_vermerk_erstellter_ausdrucke_in_alten_dateien(self):
        """Die Spalte `ausdrucke` kommt leer dazu, lässt sich beschreiben und übersteht erneutes Öffnen."""
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, kopie = self._oeffnen(ordner)
                self.assertIsNone(db.get_veranstaltung(conn)["ausdrucke"])
                db.speichere_ausdrucke(conn, '{"statistik": "2027-03-06"}')
                conn.close()
                conn = db.termin_oeffnen(str(kopie))
                try:
                    self.assertEqual(db.get_veranstaltung(conn)["ausdrucke"], '{"statistik": "2027-03-06"}')
                finally:
                    conn.close()

    def test_standard_pruefungsdauer_in_alten_dateien(self):
        """Marco 24.12.2026: Alte Dateien behalten die bisherigen 10 Minuten; der Wert bleibt mit dem Termin
        gespeichert, auch wenn andere (auch ältere Versionen) die Veranstaltungsdaten schreiben."""
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, kopie = self._oeffnen(ordner)
                v = db.get_veranstaltung(conn)
                self.assertIsNone(v["zeitplan_standard_dauer"])
                self.assertEqual(db.zeitplan_standard_dauer(v), 10)
                self.assertFalse(db.standard_dauer_unlesbar(v))
                db.speichere_standard_dauer(conn, "20")
                db.set_veranstaltung(conn, verein="Neuer Verein", datum=v["datum"])
                conn.close()
                conn = db.termin_oeffnen(str(kopie))
                try:
                    self.assertEqual(db.zeitplan_standard_dauer(db.get_veranstaltung(conn)), 20)
                finally:
                    conn.close()

    def test_auf_2027_umdatiert_gelten_abbruch_und_dq_gruende_der_neuen_po(self):
        """PO4/PO5 (15.12.2026): Alte Termin-Dateien (ab 1.0.20) auf 2027 umdatiert speichern den neuen
        Abbruchgrund „Fehlverhalten“ (Spalte abbruch_grund_neu aus der Migration) und einen DQ-Grund und
        werten beide nach der neuen PO aus - auch nach erneutem Öffnen."""
        for ordner in VERSIONEN:
            if [int(x) for x in ordner.name.lstrip("v").split(".")] < [1, 0, 20]:
                continue
            with self.subTest(version=ordner.name):
                conn, kopie = self._oeffnen(ordner)
                try:
                    kann = self._kann(ordner)
                    conn.execute("UPDATE veranstaltung SET datum = '2027-03-06' WHERE id = 1")
                    conn.commit()
                    self.assertTrue(db.neue_po_gilt_fuer_veranstaltung(conn))
                    ids = {t["nachname"]: t["id"] for t in db.list_teilnehmer(conn)}
                    erg = {t.name.split(",")[0]: t for t in db.berechne_auswertung(conn)[0]}
                    if kann.get("abbruchgrund"):
                        # Gespeicherter alter Grund: Eintrag laut neuer PO, Punkte bleiben.
                        self.assertEqual((erg["Emil"].wertnote.notentext, erg["Emil"].gesamtpunkte),
                                         ("Abbruch wegen Krankheit des Hundes", 80))
                    emil = db.get_ergebnis(conn, ids["Emil"])
                    emil_punkte = (emil["suche_truemmerfeld"] or 0) + (emil["anzeige_truemmerfeld"] or 0)
                    self.assertGreater(emil_punkte, 0)
                    db.setze_ergebnis_status(conn, ids["Emil"], False, True, abbruch_grund="fehlverhalten")
                    self.assertEqual(db.setze_ergebnis_status(conn, ids["Frieda"], True, False,
                                                              dq_grund="sozialvertraeglichkeit"), [])
                    conn.close()
                    conn = db.init_db(str(kopie))
                    emil = db.get_ergebnis(conn, ids["Emil"])
                    self.assertEqual((emil["abbruch_grund"], emil["abbruch_grund_neu"]), (None, "fehlverhalten"))
                    self.assertEqual(db.get_ergebnis(conn, ids["Frieda"])["dq_grund"], "sozialvertraeglichkeit")
                    erg = {t.name.split(",")[0]: t for t in db.berechne_auswertung(conn)[0]}
                    self.assertEqual(
                        (erg["Emil"].wertnote.notentext, erg["Emil"].gesamtpunkte, erg["Emil"].wertnote.teilbewertung,
                         erg["Emil"].platzierung),
                        ("Abbruch wegen Fehlverhalten des Hundes/Hundeführers", emil_punkte, True, None))
                    self.assertEqual(
                        (erg["Frieda"].wertnote.notentext, erg["Frieda"].wertnote.abkuerzung, erg["Frieda"].gesamtpunkte),
                        ("Disqualifikation wegen mangelhafter Sozialverträglichkeit", "DISQ", 0))
                    # Die übrigen Ergebnisse bleiben unberührt.
                    self.assertEqual((erg["Anna"].platzierung, erg["Ben"].platzierung), (1, 2))
                    self.assertFalse(db.termin_werte_verletzt(conn))
                finally:
                    conn.close()

    def test_erneutes_oeffnen_ist_unschaedlich(self):
        for ordner in VERSIONEN:
            with self.subTest(version=ordner.name):
                conn, kopie = self._oeffnen(ordner)
                conn.close()
                conn = db.init_db(str(kopie))  # Migration ein zweites Mal
                try:
                    self.assertEqual(len(db.list_teilnehmer(conn)), 7)
                finally:
                    conn.close()


if __name__ == "__main__":
    unittest.main()
