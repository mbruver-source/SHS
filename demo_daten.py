"""Erfundene Daten für die geführte Demoprüfung (siehe desktop_demo.py).

Bewusst ohne Qt, damit test_db.py die Daten auch ohne PySide6 gegen die Datenschicht
prüfen kann (TestDemoDaten). Alle Namen, Vereine und Chipnummern sind frei erfunden;
Chipnummern beginnen wie in docs/beispiel_teilnehmer.csv mit 999.

Die Ergebnisse sind so gewählt, dass die Demo jede Wertnote zeigt, die am Prüfungstag
typischerweise vorkommt: zweimal punktgleich "Vorzüglich" (Stechen), "Sehr Gut", "Gut",
"nicht Bestanden", eine Disqualifikation und zwei Dreikampf-Teams. Nach der neuen PO kommen die
Fälle aus TEILNEHMER_NUR_NEUE_PO dazu (siehe teilnehmer()).
"""

from __future__ import annotations

import datetime

from shs_core import PO_2027_STICHTAG

#: Veranstaltungsdaten in der Form von VeranstaltungsDialog.veranstaltung_werte() bzw.
#: db.set_veranstaltung() - nur das Datum wird erst beim Start der Demo eingesetzt (heute).
VERANSTALTUNG: dict = {
    "verein": "DEMO Hundefreunde Musterstadt",
    "ort": "Musterstadt",
    "vereins_nr": "0000",
    "pruefungsnummer": "DEMO-1",
    "pruefungsleiter": "Paula Muster",
    "wertungsrichter_1": "Erika Beispiel",
    "wertungsrichter_2": "Hans Probe",
    "verband": "Beispielverband (Demo)",
    "meldestelle": "Paula Muster\nMusterweg 1\n12345 Musterstadt\nmeldestelle@example.org",
}

#: Angebotene Prüfungen (Kürzel wie db.ALLE_PRUEFUNGEN) mit Startnummern-Bereich - je 20
#: Nummern wie „Bereiche automatisch festlegen“ bei der Vorgabe „Anzahl 20“ (Nachtest 2, N9:
#: „Zwanzig Stück, aber eins bis neunzehn?“).
PRUEFUNGEN: dict[str, tuple[int, int]] = {
    "DK1": (61, 80),
    "ED1-Trümmerfeld": (1, 20),
    "ED2-Behältnisstrecke": (41, 60),
    "ED1-Flächensuche": (21, 40),
}

#: Teilnehmer in Meldereihenfolge. "daten" sind die Felder von db.NeuerTeilnehmer,
#: "ergebnis" die Punkte je Disziplin als (Suche, Anzeige), "status" ggf. "dq" (nach der neuen PO auch
#: "abbruch", siehe TEILNEHMER_NUR_NEUE_PO) mit "grund" (Code aus shs_core.DQ_GRUENDE bzw. der
#: Abbruchgründe; UX-Test 12/2026, B8: eine DQ ohne Grund blieb in der Demo unerklärt), "notizen"/"skizze" ggf.
#: die Angaben des Online-Bewertungsbogens (siehe online_bogen_angaben_setzen).
TEILNEHMER: list[dict] = [
    {
        "daten": dict(nachname="Albers", vorname="Anna", rufname_hund="Aika", art="ED", stufe=1,
                      disziplin="Trümmerfeld", gegenstand_1_disziplin="Trümmerfeld", verein="SV Musterstadt", chip_nr="999000000000101",
                      gegenstand_1="Socke"),
        "ergebnis": {"Trümmerfeld": (58, 38)},  # 96 - V, punktgleich mit Brandt
    },
    {
        "daten": dict(nachname="Brandt", vorname="Ben", rufname_hund="Bruno", art="ED", stufe=1,
                      disziplin="Trümmerfeld", gegenstand_1_disziplin="Trümmerfeld", verein="Hundesport Beispielhausen",
                      chip_nr="999000000000102", gegenstand_1="Schlüsselbund"),
        "ergebnis": {"Trümmerfeld": (57, 39)},  # 96 - V
    },
    {
        "daten": dict(nachname="Claasen", vorname="Clara", rufname_hund="Cleo", art="ED", stufe=1,
                      disziplin="Trümmerfeld", gegenstand_1_disziplin="Trümmerfeld", verein="SV Musterstadt", chip_nr="999000000000103",
                      gegenstand_1="Handschuh"),
        "ergebnis": {"Trümmerfeld": (50, 32)},  # 82 - G
    },
    {
        "daten": dict(nachname="Dietrich", vorname="Daniel", rufname_hund="Dox", art="ED", stufe=1,
                      disziplin="Flächensuche", gegenstand_1_disziplin="Flächensuche", verein="Hundefreunde Probedorf",
                      chip_nr="999000000000104", gegenstand_1="Geldbörse"),
        "ergebnis": {"Flächensuche": (55, 36)},  # 91 - SG
    },
    {
        "daten": dict(nachname="Ehlers", vorname="Emma", rufname_hund="Enzo", art="ED", stufe=1,
                      disziplin="Flächensuche", gegenstand_1_disziplin="Flächensuche", verein="Hundesport Beispielhausen",
                      chip_nr="999000000000105", gegenstand_1="Mütze"),
        "ergebnis": {"Flächensuche": (40, 25)},  # 65 - nicht Bestanden
    },
    {
        "daten": dict(nachname="Fischer", vorname="Felix", rufname_hund="Frieda", art="ED", stufe=2,
                      disziplin="Behältnisstrecke", gegenstand_1_disziplin="Behältnisstrecke", verein="Hundefreunde Probedorf",
                      chip_nr="999000000000106", gegenstand_1="Taschentuch"),
        "status": "dq",
        "grund": "fehlverhalten_hf",
    },
    {
        "daten": dict(nachname="Gerdes", vorname="Greta", rufname_hund="Gino", art="DK", stufe=1,
                      verein="SV Musterstadt", chip_nr="999000000000107", gegenstand_1="Brille",
                      gegenstand_1_disziplin="Trümmerfeld", gegenstand_2="Brille", gegenstand_2_disziplin="Flächensuche",
                      gegenstand_3="Brille", gegenstand_3_disziplin="Behältnisstrecke"),
        # 86 + 92 + 92 = 270 - SG
        "ergebnis": {"Trümmerfeld": (52, 34), "Flächensuche": (55, 37), "Behältnisstrecke": (56, 36)},
        # Notiz und Skizze aus dem Online-Bewertungsbogen (B20/B21, 05.12.2026): Disziplin -> Text bzw.
        # Disziplin -> Position (Feld 1-9 bzw. Behältnis-Nr.) oder (Behältnis-Nr., Kammer-Nr.).
        "notizen": {"Trümmerfeld": "Gegenstand unter dem Brett hinten links, Hund zeigte ruhig und sicher an."},
        "skizze": {"Trümmerfeld": 7, "Flächensuche": 3, "Behältnisstrecke": (4, 2)},
    },
    {
        # Ohne Chip-Nr. - zeigt die Warnung "⚠ Chip-Nr. fehlt" in der Teilnehmerliste.
        "daten": dict(nachname="Hansen", vorname="Hugo", rufname_hund="Hexe", art="DK", stufe=1,
                      verein="Hundesport Beispielhausen", gegenstand_1="Kugelschreiber",
                      gegenstand_1_disziplin="Trümmerfeld", gegenstand_2="Kugelschreiber", gegenstand_2_disziplin="Flächensuche",
                      gegenstand_3="Kugelschreiber", gegenstand_3_disziplin="Behältnisstrecke"),
        # 80 + 78 + 82 = 240 - G
        "ergebnis": {"Trümmerfeld": (48, 32), "Flächensuche": (47, 31), "Behältnisstrecke": (50, 32)},
    },
]

#: Nachname des Teilnehmers, der in der Demo noch nicht bezahlt hat.
NICHT_BEZAHLT = "Hansen"

#: Nachname des Siegers im Stechen (Albers und Brandt sind punktgleich auf Platz 1).
STECHEN_SIEGER = "Albers"

#: Datum der Demo nach der neuen PO, solange "heute" noch vor dem Stichtag liegt (Marco 16.12.2026:
#: Auswahl beim Start). Der erste Samstag ab dem Stichtag (QS 16.12.2026: abgeleitet statt fest) - an
#: einem Freitag erschiene der Hinweis zur Freitagsprüfung.
NEUE_PO_DATUM = PO_2027_STICHTAG + datetime.timedelta(days=(5 - PO_2027_STICHTAG.weekday()) % 7)

#: Zusätzlich angebotene Prüfung nach der neuen PO (PO6: Verleitungen und vorgeschlagene Anzahl Behältnisse in LK 3).
PRUEFUNGEN_NUR_NEUE_PO: dict[str, tuple[int, int]] = {
    "ED3-Behältnisstrecke": (81, 100),
}

#: Zusätzliche Teilnehmer nach der neuen PO (Marco 16.12.2026). "schluessel" unterscheidet zwei
#: Meldungen desselben Hundeführers (sonst gilt der Nachname), "status" ist "dq" oder "abbruch",
#: "grund" der Code aus shs_core.DQ_GRUENDE bzw. ABBRUCH_GRUENDE_2027.
TEILNEHMER_NUR_NEUE_PO: list[dict] = [
    {
        # Marco 23.12.2026: Felix Fischer startet auch mit einem zweiten Hund. Friedas Disqualifikation wegen
        # unsportlichen Verhaltens (TEILNEHMER) gilt für die Person und damit auch für Fiete (Schritt 9).
        "schluessel": "Fischer Fiete",
        "daten": dict(nachname="Fischer", vorname="Felix", rufname_hund="Fiete", art="ED", stufe=1,
                      disziplin="Flächensuche", gegenstand_1_disziplin="Flächensuche",
                      verein="Hundefreunde Probedorf", chip_nr="999000000000113", gegenstand_1="Schal"),
    },
    {
        # PO2/PO3: derselbe Hund (gleiche Chip-Nr.) in zwei Einzeldisziplinen; die Disqualifikation im
        # Trümmerfeld gilt auch für die Flächensuche.
        "schluessel": "Iversen Trümmerfeld",
        "daten": dict(nachname="Iversen", vorname="Ilka", rufname_hund="Ida", art="ED", stufe=1,
                      disziplin="Trümmerfeld", gegenstand_1_disziplin="Trümmerfeld", verein="SV Musterstadt",
                      chip_nr="999000000000109", gegenstand_1="Feuerzeug"),
        "status": "dq",
        "grund": "sozialvertraeglichkeit",
    },
    {
        "schluessel": "Iversen Flächensuche",
        "daten": dict(nachname="Iversen", vorname="Ilka", rufname_hund="Ida", art="ED", stufe=1,
                      disziplin="Flächensuche", gegenstand_1_disziplin="Flächensuche", verein="SV Musterstadt",
                      chip_nr="999000000000109", gegenstand_1="Notizbuch"),
    },
    {
        # PO1: gleiche Punkte und gleiche Suchleistung wie Dietrich - beide teilen sich Platz 1.
        "daten": dict(nachname="Jansen", vorname="Jonas", rufname_hund="Juno", art="ED", stufe=1,
                      disziplin="Flächensuche", gegenstand_1_disziplin="Flächensuche",
                      verein="Hundefreunde Probedorf", chip_nr="999000000000110", gegenstand_1="Tuch"),
        "ergebnis": {"Flächensuche": (55, 36)},  # 91 - SG, wie Dietrich
    },
    {
        # PO6: Behältnisstrecke LK 3 - Bewertungsbogen mit den Verleitungen der neuen PO, Bedarfsliste LK 3.
        "daten": dict(nachname="Kramer", vorname="Karla", rufname_hund="Kira", art="ED", stufe=3,
                      disziplin="Behältnisstrecke", gegenstand_1_disziplin="Behältnisstrecke",
                      verein="Hundesport Beispielhausen", chip_nr="999000000000111", gegenstand_1="Lederband"),
        "ergebnis": {"Behältnisstrecke": (57, 37)},  # 94 - SG
    },
    {
        # PO4: Abbruch im Dreikampf (Fehlverhalten) nach der Flächensuche - die Punkte bis dahin zählen
        # als Teilbewertung (Dreikampf-Bogen zeigt die Teilpunkte, die Behältnisstrecke bleibt leer).
        "daten": dict(nachname="Lorenz", vorname="Lena", rufname_hund="Luna", art="DK", stufe=1,
                      verein="SV Musterstadt", chip_nr="999000000000112", gegenstand_1="Gürtel",
                      gegenstand_1_disziplin="Trümmerfeld", gegenstand_2="Gürtel", gegenstand_2_disziplin="Flächensuche",
                      gegenstand_3="Gürtel", gegenstand_3_disziplin="Behältnisstrecke"),
        "ergebnis": {"Trümmerfeld": (50, 33), "Flächensuche": (28, 15)},
        "status": "abbruch",
        "grund": "fehlverhalten",
    },
]


def schluessel(eintrag: dict) -> str:
    """Name, unter dem die Demo einen Teilnehmer wiederfindet (zwei Meldungen eines Hundeführers
    brauchen einen eigenen Schlüssel)."""
    return eintrag.get("schluessel") or eintrag["daten"]["nachname"]


def teilnehmer(neue_po: bool) -> list[dict]:
    """Die Teilnehmer der Demo: nach der bisherigen PO genau TEILNEHMER, nach der neuen zusätzlich
    die Fälle aus TEILNEHMER_NUR_NEUE_PO (zwei Einzeldisziplinen wären vorher nicht erlaubt)."""
    return TEILNEHMER + TEILNEHMER_NUR_NEUE_PO if neue_po else list(TEILNEHMER)


def pruefungen(neue_po: bool) -> dict[str, tuple[int, int]]:
    """Angebotene Prüfungen mit Startnummern-Bereich, siehe PRUEFUNGEN und PRUEFUNGEN_NUR_NEUE_PO."""
    return {**PRUEFUNGEN, **PRUEFUNGEN_NUR_NEUE_PO} if neue_po else dict(PRUEFUNGEN)


#: Beginn des Zeitplans, wenn nichts anderes gilt (wie db_zeitplan._zeitplan_startzeit ohne Angabe).
ZEITPLAN_STANDARD_START = datetime.time(9, 0)


def zeitplan_start(datum: datetime.date) -> str | None:
    """Beginn des Demo-Zeitplans („HH:MM“) oder None für den Standard (09:00). Fällt die Demo nach der neuen PO auf
    einen Freitag, beginnt sie um 12:00 (PO 8.2), damit sie nicht ihren eigenen Freitag-Hinweis auslöst
    (Funktionstest 12/2026, N3)."""
    from shs_core import FREITAG_FRUEHESTER_BEGINN, freitag_beginn_zu_frueh

    if freitag_beginn_zu_frueh(datum, ZEITPLAN_STANDARD_START):
        return FREITAG_FRUEHESTER_BEGINN.strftime("%H:%M")
    return None


def veranstaltung(datum: datetime.date | None = None) -> dict:
    """Vollständige Argumente für db.set_veranstaltung() (Datum: heute, sofern nicht
    angegeben) - für Tests und als Vorlage der im Dialog eingetragenen Werte. Die angebotenen
    Prüfungen richten sich nach der PO, die an diesem Datum gilt, der Zeitplan-Beginn nach zeitplan_start()."""
    from db import pruefungen_als_text, startnummer_bereiche_als_text
    from shs_core import neue_po_gilt

    datum = datum or datetime.date.today()
    angebot = pruefungen(neue_po_gilt(datum))
    return {
        **VERANSTALTUNG,
        "datum": datum.isoformat(),
        "angebotene_pruefungen": pruefungen_als_text(list(angebot)),
        "startnummer_bereiche": startnummer_bereiche_als_text(angebot),
        "zeitplan_start": zeitplan_start(datum),
    }


def online_bogen_angaben_setzen(conn, eintrag: dict, teilnehmer_id: int) -> None:
    """Schreibt Notizen und Skizzen-Angaben eines Demo-Teilnehmers (wie aus dem Online-Bewertungsbogen
    zurückgeholt, B20/B21) über db.setze_notiz/db.setze_skizze."""
    from db import setze_notiz, setze_skizze

    for disziplin, text in eintrag.get("notizen", {}).items():
        setze_notiz(conn, teilnehmer_id, disziplin, text)
    for disziplin, wert in eintrag.get("skizze", {}).items():
        setze_skizze(conn, teilnehmer_id, disziplin, *(wert if isinstance(wert, tuple) else (wert,)))
