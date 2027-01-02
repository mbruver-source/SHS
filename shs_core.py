"""
Kernlogik des SHS-Prüfungsprogramms: Notenberechnung (Wertnote) und Rangbildung.

Die Punkt-zu-Note-Zuordnung wurde aus der Originaldatei "SHS Prüfungsprogramm_V2026.ods",
Tabellenblatt "Hilfstabelle Wertnote", extrahiert. Laut Rückmeldung ändern sich diese
Regeln aktuell nicht, sie sind daher hier als feste Konstanten hinterlegt.

WICHTIG - Mindestpunktzahl je Einzeldisziplin (siehe Tabellenblatt "Prüfungsteilnehmer",
Spalte AF, Originalformel):

    IF(AND(Art="EDB"; Anzeige_Behältnis>69); VLOOKUP(...); "nicht Bestanden")
    IF(AND(Art="EDT"; Anzeige_Trümmerfeld>69); VLOOKUP(...); "nicht Bestanden")
    IF(AND(Art="EDF"; Anzeige_Flächensuche>69); VLOOKUP(...); "nicht Bestanden")
    IF(AND(Art="DK"; Trümmerfeld>69; Flächensuche>69; Behältnis>69); VLOOKUP(...); "nicht Bestanden")

Das heißt: Unabhängig von der Gesamtpunktzahl gilt eine Prüfung nur dann als "bestanden",
wenn JEDE einzelne Disziplin (bei ED die eine, bei DK alle drei) mindestens 70 Punkte
(>69) erreicht. Nur dann wird überhaupt eine Wertnote aus der Tabelle nachgeschlagen -
andernfalls lautet das Ergebnis wörtlich "nicht Bestanden", unabhängig von der Summe.
Die Ranglisten-Formeln (Tabellenblatt "Hilfstabelle Rankingliste") bestätigen das: dort
wird für "nicht Bestanden"-Teilnehmer statt einer Platzierung ("RANK.EQ") das Kürzel
"nB" ausgegeben - sie werden also aus der Platzierung herausgenommen (aber weiterhin bei
"Anzahl Starter" mitgezählt).
"""

import datetime
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum

MINDESTPUNKTE_JE_DISZIPLIN = 70  # ">69" in der Originalformel = mindestens 70 Punkte


class Disziplinart(str, Enum):
    EINZELDISZIPLIN = "ED"   # max. 100 Punkte (eine Disziplin)
    DREIKAMPF = "DK"         # max. 300 Punkte (drei Disziplinen)


# Schwellenwerte je Disziplinart: (Mindestpunktzahl, Notentext, Abkürzung).
# Absteigend sortiert - die erste zutreffende Zeile (Punkte >= Mindestpunktzahl) gewinnt.
# Diese Tabellen werden NUR erreicht, nachdem die Mindestpunktzahl-je-Disziplin-Prüfung
# (s.o.) bereits bestanden wurde - die tiefsten Bänder ("ungenügend"/"Mangelhaft") aus
# der Original-Nachschlagetabelle sind daher toter Code (nie erreichbar, siehe Originalformel)
# und wurden hier bewusst weggelassen; ein Nichtbestehen wird stattdessen einheitlich als
# "nicht Bestanden" (Kürzel "nB") über MINDESTPUNKTE_JE_DISZIPLIN abgebildet.
WERTNOTEN_ED: list[tuple[int, str, str]] = [
    (96, "Vorzüglich", "V"),
    (90, "Sehr Gut", "SG"),
    (80, "Gut", "G"),
    (70, "Befriedigend", "B"),
]

WERTNOTEN_DK: list[tuple[int, str, str]] = [
    (286, "Vorzüglich", "V"),
    (270, "Sehr Gut", "SG"),
    (240, "Gut", "G"),
    (210, "Befriedigend", "B"),
]

PUNKTE_MAX = {
    Disziplinart.EINZELDISZIPLIN: 100,
    Disziplinart.DREIKAMPF: 300,
}

# Höchstpunkte je Disziplin für Suche und Anzeige - gemeinsam für Desktop (app.py) und Web
# (app_web.py); die CHECK-Constraints in db.SCHEMA müssen dazu passen (Test in test_db).
SUCHE_MAX = 60
ANZEIGE_MAX = 40

NICHT_BESTANDEN_TEXT = "nicht Bestanden"
NICHT_BESTANDEN_ABK = "nB"

# Disqualifikation/Abbruch (Nutzerwunsch 21.09., siehe db.berechne_auswertung() und
# app.ErgebnisTab): zwei weitere, von "nicht Bestanden" unabhängige Status - bewusst
# eigene Konstanten statt Wiederverwendung von NICHT_BESTANDEN_*, damit z.B. die
# Statistik-PDF (pdf_export._statistik_praedikat_matrix) sie als eigene Prädikat-Zeilen
# zählen kann, statt sie mit echten "nicht bestanden"-Ergebnissen zu vermischen.
DISQUALIFIZIERT_TEXT = "Disqualifiziert"
DISQUALIFIZIERT_ABK = "DISQ"
ABBRUCH_TEXT = "Abbruch"
ABBRUCH_ABK = "ABBR"

#: R7 (PO 01.07.2022, II.3.4/II.3.5, Marco 01.11.2026): Grund eines Abbruchs - Code in
#: ergebnisse.abbruch_grund -> (Text der Auswahlliste, Eintrag laut PO). Mit Grund gilt eine
#: Teilbewertung: die eingetragenen Punkte (bei Ungehorsam nur die der fertigen Disziplinen)
#: werden samt Summe gezeigt, nie bestanden, kein Platz. Ein Abbruch ohne Grund (Daten vor
#: R7) bleibt nach der bisherigen PO ohne Punkte; ab der neuen PO gilt auch er als Teilbewertung.
ABBRUCH_GRUENDE: dict[str, tuple[str, str]] = {
    "ungehorsam": ("Ungehorsam", "Abbruch wegen Ungehorsams des Hundes"),
    "verletzung_hund": ("Verletzung Hund", "Abbruch wegen Verletzung des Hundes"),
    "krankheit": ("Krankheit", "Abbruch wegen Krankheit"),
    "verletzung_hf": ("Verletzung HF", "Abbruch wegen Verletzung des Hundeführers"),
}

#: PO4 (neue PO 14, Marco 15.12.2026): Abbruchgründe für Prüfungen ab PO_2027_STICHTAG - die
#: bisherigen vier plus „Fehlverhalten“, Einträge für die Leistungsurkunde laut neuer PO (14.2,
#: beim Hundeführer „…des Hundeführers“, Marco 15.12.2026). Die Punkte bis zum Abbruch bleiben in
#: allen Fällen bestehen (Teilbewertung), ab der neuen PO auch bei einem Abbruch ohne Grund. „fehlverhalten“ steht wegen des
#: CHECK in älteren Termin-Dateien in der Spalte ergebnisse.abbruch_grund_neu (siehe
#: ABBRUCH_GRUENDE_NUR_NEU und abbruch_code()).
ABBRUCH_GRUENDE_2027: dict[str, tuple[str, str]] = {
    "ungehorsam": ("Ungehorsam", "Abbruch wegen Ungehorsam"),
    "verletzung_hund": ("Verletzung Hund", "Abbruch wegen Krankheit des Hundes"),
    "krankheit": ("Krankheit", "Abbruch wegen Krankheit des Hundes"),
    "verletzung_hf": ("Verletzung HF", "Abbruch wegen Krankheit des Hundeführers"),
    # Listentext nach PO-Wortlaut (A6, Marco 16.12.2026), nicht mit der DQ wegen unsportlichen
    # Verhaltens zu verwechseln.
    # Zusatz = TEILBEWERTUNG_ZUSATZ (unten); Statustexte lassen ihn weg (abbruch_statustext).
    "fehlverhalten": ("Fehlverhalten des Hundes/Hundeführers (Teilbewertung)",
                      "Abbruch wegen Fehlverhalten des Hundes/Hundeführers"),
}

#: Codes, die die Spalte ergebnisse.abbruch_grund nicht annimmt (CHECK seit 1.0.55) und die deshalb
#: in ergebnisse.abbruch_grund_neu gespeichert werden.
ABBRUCH_GRUENDE_NUR_NEU = frozenset(ABBRUCH_GRUENDE_2027) - frozenset(ABBRUCH_GRUENDE)

#: Alle gültigen Abbruch-Codes (alte und neue PO).
ALLE_ABBRUCH_CODES = frozenset(ABBRUCH_GRUENDE) | frozenset(ABBRUCH_GRUENDE_2027)

#: PO5 (neue PO 13.1/13.2, Marco 15.12.2026): Grund einer Disqualifikation - Code in
#: ergebnisse.dq_grund -> (Text der Auswahlliste, Eintrag laut PO). NULL = ohne Grund. Die Listentexte
#: folgen dem PO-Wortlaut (A6, Marco 16.12.2026; Desktop und Web lesen sie von hier); die Codes bleiben.
DQ_GRUENDE: dict[str, tuple[str, str]] = {
    "sozialvertraeglichkeit": ("Mangelhafte Sozialverträglichkeit",
                               "Disqualifikation wegen mangelhafter Sozialverträglichkeit"),
    "fehlverhalten_hf": ("Unsportliches Verhalten des Hundeführers",
                         "Disqualifikation wegen unsportlichen Verhaltens des Hundeführers"),
}

#: Grund, der vom Hundeführer ausgeht: gilt ab der neuen PO für alle Starts dieser Person, auch mit einem
#: zweiten Hund (Marco 23.12.2026). Jeder andere Grund und „ohne Grund“ gelten für alle Starts des Hundes.
DQ_GRUND_HUNDEFUEHRER = "fehlverhalten_hf"

#: DQ-Wert (dq_wert) einer Disqualifikation ohne Grund.
DQ_OHNE_GRUND = "ohne_grund"

#: Abbruch ohne (gültigen) Grund: nur Altdaten vor R7 und fremde Dateien.
ABBRUCH_OHNE_GRUND = "ohne_grund"

#: Einträge laut bisheriger PO für Prüfungen vor PO_2027_STICHTAG (QS-Befund 15.12.2026): die bisherige
#: PO sieht „Disqualifikation wegen unsportlichen Verhaltens“ vor. Fehlt ein Code hier, gilt der Text aus
#: DQ_GRUENDE. Für „sozialvertraeglichkeit“ beginnen beide Fassungen gleich („Disqualifikation wegen
#: mangelhafter Sozialverträglichkeit“, bisherige PO II.6.3, neue PO 13); die bisherige PO hängt nur den
#: Hinweis auf die Begleithundeprüfung an.
DQ_EINTRAG_ALT: dict[str, str] = {
    "fehlverhalten_hf": "Disqualifikation wegen unsportlichen Verhaltens",
}


def abbruch_gruende(neue_po: bool) -> dict[str, tuple[str, str]]:
    """Auswahlliste der Abbruchgründe (Code -> (Listentext, Eintrag)) für die alte bzw. neue PO."""
    return ABBRUCH_GRUENDE_2027 if neue_po else ABBRUCH_GRUENDE


def abbruch_code(ergebnis: dict | None) -> str | None:
    """Gespeicherter Abbruchgrund einer Ergebniszeile (abbruch_grund oder, für Codes der neuen PO,
    abbruch_grund_neu); None ohne Abbruch, ohne Grund oder bei unbekanntem Wert."""
    if not ergebnis or not ergebnis.get("abbruch"):
        return None
    for spalte in ("abbruch_grund", "abbruch_grund_neu"):
        code = ergebnis.get(spalte)
        if code in ALLE_ABBRUCH_CODES:
            return code
    return None


def abbruch_eintrag(code: str | None, neue_po: bool) -> str | None:
    """Eintrag laut PO zu einem Abbruch-Code; ein Code der neuen PO in einer Prüfung nach alter PO
    (Datum nachträglich vorverlegt) bekommt trotzdem seinen Text."""
    if code is None:
        return None
    gruende = abbruch_gruende(neue_po)
    if code in gruende:
        return gruende[code][1]
    return ABBRUCH_GRUENDE_2027.get(code, ABBRUCH_GRUENDE.get(code, (None, None)))[1]


def abbruch_listentext(code: str | None) -> str | None:
    """Kurzer Listentext zu einem Abbruch-Code (gleich in alter und neuer PO)."""
    if code is None:
        return None
    return ABBRUCH_GRUENDE_2027.get(code, ABBRUCH_GRUENDE.get(code, (None, None)))[0]


#: Zusatz am Listentext „Fehlverhalten des Hundes/Hundeführers (Teilbewertung)“ (A6); nur für die Auswahlliste.
TEILBEWERTUNG_ZUSATZ = " (Teilbewertung)"


def abbruch_statustext(code: str | None) -> str | None:
    """Abbruchgrund für Status- und Berichtstexte („Abbruch: …“): der Listentext ohne TEILBEWERTUNG_ZUSATZ
    (Marco 16.12.2026)."""
    text = abbruch_listentext(code)
    return text.removesuffix(TEILBEWERTUNG_ZUSATZ) if text else text


def dq_code(ergebnis: dict | None) -> str | None:
    """Gespeicherter DQ-Grund einer Ergebniszeile; None ohne DQ, ohne Grund oder bei unbekanntem Wert."""
    if not ergebnis or not ergebnis.get("disqualifiziert"):
        return None
    code = ergebnis.get("dq_grund")
    return code if code in DQ_GRUENDE else None


def dq_wert(ergebnis: dict | None) -> str | None:
    """Disqualifikation einer Ergebniszeile als ein Wert: None (nicht disqualifiziert), DQ_OHNE_GRUND oder der
    Code aus DQ_GRUENDE."""
    if not ergebnis or not ergebnis.get("disqualifiziert"):
        return None
    return dq_code(ergebnis) or DQ_OHNE_GRUND


def abbruch_wert(ergebnis: dict) -> str | None:
    """Abbruch einer Ergebniszeile als ein Wert: None (kein Abbruch), ABBRUCH_OHNE_GRUND oder der Code (abbruch_code)."""
    return (abbruch_code(ergebnis) or ABBRUCH_OHNE_GRUND) if ergebnis.get("abbruch") else None


def punkte_gesperrt(disqualifiziert: bool, abbruch: str | None, neue_po: bool) -> bool:
    """Keine Punkte bei Disqualifikation und, nur nach der PO bis 31.12.2026, bei Abbruch ohne Grund. Sonst gilt nach einem
    Abbruch die Teilbewertung: Die Punkte bleiben und zählen (R7, Marco 01.11.2026; neue PO 14.1, Marco 15.12.2026)."""
    return disqualifiziert or (abbruch == ABBRUCH_OHNE_GRUND and not neue_po)


def teilbewertung_gilt(ergebnis: dict, neue_po: bool) -> bool:
    """Zählen nach dem Abbruch in `ergebnis` die eingetragenen Punkte? False auch ohne Abbruch."""
    return bool(ergebnis.get("abbruch")) and not punkte_gesperrt(
        bool(ergebnis.get("disqualifiziert")), abbruch_wert(ergebnis), neue_po)


def ergebnis_status_text(dq: str | None, abbruch: str | None) -> str | None:
    """„disqualifiziert: <Grund>“ bzw. „Abbruch: <Grund>“, ohne Grund nur das Wort; None ohne beides. Desktop und Web zeigen
    denselben Text. `dq` und `abbruch` wie dq_wert() und abbruch_wert()."""
    if dq:
        return f"disqualifiziert: {DQ_GRUENDE[dq][0]}" if dq in DQ_GRUENDE else "disqualifiziert"
    if not abbruch:
        return None
    return "Abbruch" if abbruch == ABBRUCH_OHNE_GRUND else f"Abbruch: {abbruch_statustext(abbruch) or abbruch}"


def ist_ganze_zahl(text: str) -> bool:
    """Nur Ziffern 0-9. int() nähme auch „4_5“ (als 45), „+5“ und Ziffern anderer Schriften an."""
    return text.isascii() and text.isdigit()


def punkte_lesen(text: str) -> int | None:
    """Eingegebene Punkte, leer = None. ValueError, wenn es keine ganze Zahl ist. Gilt für Desktop und Web."""
    text = text.strip()
    if text and not ist_ganze_zahl(text.removeprefix("-")):  # „-5“ lehnt erst die Prüfung auf 0 bis … ab, mit dem passenden Hinweis
        raise ValueError(f"Keine ganze Zahl: {text[:20]!r}")
    return int(text) if text else None


def dq_eintrag(code: str | None, neue_po: bool) -> str | None:
    """Eintrag laut PO zu einem DQ-Code: ab der neuen PO der Text aus DQ_GRUENDE, davor der der bisherigen
    PO (DQ_EINTRAG_ALT, sonst ebenfalls DQ_GRUENDE). None ohne oder mit unbekanntem Code."""
    if code not in DQ_GRUENDE:
        return None
    if not neue_po and code in DQ_EINTRAG_ALT:
        return DQ_EINTRAG_ALT[code]
    return DQ_GRUENDE[code][1]


@dataclass(frozen=True)
class Wertnote:
    punkte: int
    notentext: str
    abkuerzung: str
    bestanden: bool = True
    #: R7: Abbruch mit Grund - `punkte` ist die Summe der eingetragenen Teilpunkte und wird
    #: angezeigt (sonst steht bei DISQ/ABBR "–").
    teilbewertung: bool = False


def _wertnote_aus_tabelle(punkte: int, tabelle: list[tuple[int, str, str]]) -> tuple[str, str]:
    for schwelle, notentext, abkuerzung in tabelle:
        if punkte >= schwelle:
            return notentext, abkuerzung
    raise AssertionError(
        "unerreichbar - wird nur mit bereits bestandener Mindestpunktzahl aufgerufen"
    )


def berechne_wertnote_ed(punkte: int) -> Wertnote:
    """Wertnote für eine Einzeldisziplin (Trümmerfeld, Flächensuche ODER Behältnisstrecke).

    `punkte` ist die Summe aus Such- und Anzeigeleistung der jeweiligen Disziplin (0-100).
    Werden weniger als MINDESTPUNKTE_JE_DISZIPLIN (70) erreicht, ist die Prüfung
    "nicht Bestanden" - unabhängig davon, wie hoch die Punktzahl sonst wäre.
    """
    maximum = PUNKTE_MAX[Disziplinart.EINZELDISZIPLIN]
    if not (0 <= punkte <= maximum):
        raise ValueError(f"Punktzahl {punkte} außerhalb des gültigen Bereichs 0-{maximum}")

    if punkte < MINDESTPUNKTE_JE_DISZIPLIN:
        return Wertnote(punkte=punkte, notentext=NICHT_BESTANDEN_TEXT, abkuerzung=NICHT_BESTANDEN_ABK, bestanden=False)

    notentext, abkuerzung = _wertnote_aus_tabelle(punkte, WERTNOTEN_ED)
    return Wertnote(punkte=punkte, notentext=notentext, abkuerzung=abkuerzung, bestanden=True)


def berechne_wertnote_dk(truemmerfeld: int, flaechensuche: int, behaeltnisstrecke: int) -> Wertnote:
    """Wertnote für den Dreikampf (DK) aus den drei Einzeldisziplin-Punktzahlen (je 0-100).

    Bestehen setzt voraus, dass JEDE der drei Disziplinen für sich mindestens
    MINDESTPUNKTE_JE_DISZIPLIN (70) Punkte erreicht - eine hohe Gesamtpunktzahl allein
    reicht nicht, wenn eine einzelne Disziplin darunter liegt. In diesem Fall lautet das
    Ergebnis "nicht Bestanden", auch wenn die Summe rechnerisch für eine bessere Note
    reichen würde.
    """
    maximum = PUNKTE_MAX[Disziplinart.EINZELDISZIPLIN]
    einzelwerte = {
        "Trümmerfeld": truemmerfeld,
        "Flächensuche": flaechensuche,
        "Behältnisstrecke": behaeltnisstrecke,
    }
    for name, wert in einzelwerte.items():
        if not (0 <= wert <= maximum):
            raise ValueError(f"Punktzahl {wert} für {name} außerhalb des gültigen Bereichs 0-{maximum}")

    gesamtpunkte = truemmerfeld + flaechensuche + behaeltnisstrecke
    bestanden = all(wert >= MINDESTPUNKTE_JE_DISZIPLIN for wert in einzelwerte.values())

    if not bestanden:
        return Wertnote(punkte=gesamtpunkte, notentext=NICHT_BESTANDEN_TEXT, abkuerzung=NICHT_BESTANDEN_ABK, bestanden=False)

    notentext, abkuerzung = _wertnote_aus_tabelle(gesamtpunkte, WERTNOTEN_DK)
    return Wertnote(punkte=gesamtpunkte, notentext=notentext, abkuerzung=abkuerzung, bestanden=True)


@dataclass
class Teilnehmerergebnis:
    """Ein Teilnehmer mit seinem Gesamtergebnis innerhalb einer Leistungsklasse.

    Die Wertnote wird von außen übergeben (bereits fertig berechnet über
    `berechne_wertnote_ed`/`berechne_wertnote_dk`), weil beim DK dafür die drei
    einzelnen Disziplin-Punktzahlen benötigt werden, nicht nur die Summe.
    """
    id: str
    name: str
    leistungsklasse: str
    wertnote: Wertnote
    #: PO1 (neue PO 15.3, Marco 15.12.2026): Suchpunkte für den Gleichstand - bei einer
    #: Einzeldisziplin die Suchleistung, beim Dreikampf die Summe der drei Suchleistungen.
    suchpunkte: int = 0
    platzierung: int | None = field(init=False, default=None)
    von_startern: int = field(init=False, default=0)
    # S1 (Marco 03.10.2026): Gleichstand um Platz 1 entscheidet ein Stechen.
    # "offen" = punktgleich auf Platz 1, Sieger noch nicht festgelegt;
    # "gewonnen" = Stechen-Sieger (Platz 1); sonst None.
    stechen: str | None = field(init=False, default=None)

    @property
    def gesamtpunkte(self) -> int:
        return self.wertnote.punkte

    @property
    def bestanden(self) -> bool:
        return self.wertnote.bestanden


#: PO1 (PO_01012027.md, Marco 01.11.2026): Ab diesem Veranstaltungsdatum gilt die neue
#: Prüfungsordnung (PO1 bis PO6, umgesetzt 15.12.2026) - unter anderem entfällt das Stechen um
#: Platz 1. Alle Umschaltungen hängen an neue_po_gilt(), sichtbare Texte nehmen das Datum aus
#: po_stichtag_text() (QS 16.12.2026); verschiebt sich die PO, nur hier ändern.
PO_2027_STICHTAG = datetime.date(2027, 1, 1)


def po_stichtag_text(tage: int = 0) -> str:
    """Stichtag der neuen PO als TT.MM.JJJJ für sichtbare Texte; mit tage=-1 der letzte Tag der
    bisherigen PO."""
    return (PO_2027_STICHTAG + datetime.timedelta(days=tage)).strftime("%d.%m.%Y")


def heute() -> datetime.date:
    """Heutiges Datum. Die Dialoge binden es als `_heute`, damit Tests den Tag dort festlegen können
    (QS 16.12.2026: vorher zweimal gleich geschrieben)."""
    return datetime.date.today()


def gleichstand_satz(platz: int, namen: str, punkte: int, suchpunkte: int, pruefung: str | None = None) -> str:
    """PO1 (neue PO 15.3): Satz zu einem geteilten Platz für Auswertung und Ergebnisliste (QS 16.12.2026:
    vorher an beiden Stellen getrennt geschrieben). `namen` ist bereits fertig (im PDF maskiert)."""
    ort = f" in {pruefung}" if pruefung else ""
    return (f"Gleichstand auf Platz {platz}{ort}: {namen} ({punkte} Punkte, Suche {suchpunkte}) – nach der "
            f"Prüfungsordnung ab {po_stichtag_text()} teilen sie sich den Platz.")


def stechen_gilt(veranstaltungsdatum: datetime.date | None) -> bool:
    """PO1: True, wenn für eine Prüfung an diesem Datum noch das Stechen um Platz 1 gilt (alte
    PO, vor PO_2027_STICHTAG). Ohne Datum gilt weiter das Stechen, damit sich ohne lesbares
    Datum nichts ändert."""
    return not neue_po_gilt(veranstaltungsdatum)


def neue_po_gilt(veranstaltungsdatum: datetime.date | None) -> bool:
    """True, wenn für eine Prüfung an diesem Datum die neue PO gilt (ab PO_2027_STICHTAG). Ohne
    Datum gilt die alte PO, damit sich ohne lesbares Datum nichts ändert."""
    return veranstaltungsdatum is not None and veranstaltungsdatum >= PO_2027_STICHTAG


#: Neue PO 8.2: Eine Freitagsprüfung beginnt nicht vor dieser Uhrzeit (Marco 15.12.2026: nur
#: Hinweis im Reiter Zeitplan, keine Sperre).
FREITAG_FRUEHESTER_BEGINN = datetime.time(12, 0)

#: Neue PO 6.1: Ummeldung in eine andere Leistungsklasse spätestens so viele Tage vor der Prüfung
#: (Marco 15.12.2026: Rückfrage im Teilnehmer-Dialog, keine Sperre).
UMMELDUNG_FRIST_TAGE = 6


def freitag_beginn_zu_frueh(pruefungsdatum: datetime.date | None, beginn: datetime.time | None) -> bool:
    """Neue PO 8.2: True, wenn die Prüfung an einem Freitag unter der neuen PO vor
    FREITAG_FRUEHESTER_BEGINN beginnt. Ohne Datum oder Uhrzeit: False."""
    return (
        neue_po_gilt(pruefungsdatum) and beginn is not None
        and pruefungsdatum.weekday() == 4 and beginn < FREITAG_FRUEHESTER_BEGINN
    )


def ummeldung_zu_spaet(pruefungsdatum: datetime.date | None, heute: datetime.date) -> bool:
    """Neue PO 6.1: True, wenn eine Ummeldung in eine andere Leistungsklasse an `heute` später
    als UMMELDUNG_FRIST_TAGE Tage vor der Prüfung läge (am Prüfungstag und danach ebenfalls).
    Genau UMMELDUNG_FRIST_TAGE Tage vorher ist noch rechtzeitig. Alte PO oder ohne Datum: False."""
    return neue_po_gilt(pruefungsdatum) and (pruefungsdatum - heute).days < UMMELDUNG_FRIST_TAGE


def berechne_rangliste(
    teilnehmer: list[Teilnehmerergebnis],
    stechen_sieger: set[str] | frozenset[str] = frozenset(),
    mit_stechen: bool = True,
    sortierschluessel: Callable[[str], object] | None = None,
) -> list[Teilnehmerergebnis]:
    """Berechnet die Platzierung je Leistungsklasse (höhere Punktzahl = besserer Rang).

    Verwendet "Standard Competition Ranking" (wie Excel/Calc RANK.EQ): Teilnehmer
    mit gleicher Punktzahl erhalten denselben Rang, der nächste Rang überspringt
    entsprechend viele Plätze (1, 1, 3, 4, ...).

    Teilnehmer mit Ergebnis "nicht Bestanden" erhalten KEINE Platzierung (platzierung
    bleibt None) - genau wie im Original, wo die Rankingliste für sie statt einer Zahl
    das Kürzel "nB" ausweist. Sie zählen aber weiterhin bei "von X Startern" mit, da das
    Original auch sie in "Anzahl Starter" mitzählt.

    Das Original bildet das über die riesige Kreuztabelle "Hilfstabelle Rankingliste"
    (25.200 Formeln) ab - hier reicht dafür ein einfaches Sortieren pro
    Leistungsklassen-Gruppe.

    Stechen (S1, Marco 03.10.2026): Sind mehrere Bestandene punktgleich auf Platz 1,
    entscheidet ein Stechen. Ist GENAU einer von ihnen in `stechen_sieger` (IDs), wird er
    1. (stechen="gewonnen") und die übrigen Punktgleichen teilen Platz 2; sonst bleiben alle
    auf Platz 1 mit stechen="offen". Die Plätze danach zählen wie bisher weiter (1., 2., 2.,
    4.). Gleichstand auf anderen Plätzen: unverändert, kein Stechen.

    Ohne Stechen (`mit_stechen=False`, neue PO ab PO_2027_STICHTAG, siehe stechen_gilt()):
    Gleichstandsregel der neuen PO (15.3, PO_01012027.md PO1): Bei gleicher Endpunktzahl
    entscheiden die höheren `suchpunkte` (Dreikampf: Summe der drei Suchleistungen), auf jedem
    Platz. Sind auch sie gleich, teilen die Teams den Platz (1., 1., 3.). `stechen_sieger`
    wird ignoriert.
    """
    ergebnis: list[Teilnehmerergebnis] = []
    leistungsklassen = sorted({t.leistungsklasse for t in teilnehmer}, key=sortierschluessel)

    for lk in leistungsklassen:
        gruppe = [t for t in teilnehmer if t.leistungsklasse == lk]
        anzahl_starter = len(gruppe)

        bestandene = [t for t in gruppe if t.bestanden]
        nicht_bestandene = [t for t in gruppe if not t.bestanden]
        def wertung(t: Teilnehmerergebnis) -> tuple[int, ...]:
            return (t.gesamtpunkte,) if mit_stechen else (t.gesamtpunkte, t.suchpunkte)

        bestandene.sort(key=wertung, reverse=True)

        rang = 0
        letzte_wertung: tuple[int, ...] | None = None
        for position, t in enumerate(bestandene, start=1):
            if wertung(t) != letzte_wertung:
                rang = position
                letzte_wertung = wertung(t)
            t.platzierung = rang
            t.von_startern = anzahl_starter
            ergebnis.append(t)

        spitze = [t for t in bestandene if t.platzierung == 1]
        if mit_stechen and len(spitze) > 1:
            sieger = [t for t in spitze if t.id in stechen_sieger]
            for t in spitze:
                if len(sieger) == 1:
                    t.stechen = "gewonnen" if t is sieger[0] else None
                    t.platzierung = 1 if t is sieger[0] else 2
                else:
                    t.stechen = "offen"

        for t in nicht_bestandene:
            t.platzierung = None
            t.von_startern = anzahl_starter
            ergebnis.append(t)

    return ergebnis


def platz_text(t: Teilnehmerergebnis) -> str | None:
    """Platzierung zur Anzeige ("1. von 4", mit Stechen-Vermerk); None ohne Platzierung."""
    if t.platzierung is None:
        return None
    text = f"{t.platzierung}. von {t.von_startern}"
    if t.stechen == "offen":
        return text + " (Stechen offen)"
    if t.stechen == "gewonnen":
        return text + " (nach Stechen)"
    return text


def suchpunkte_entschieden(ergebnisse: list[Teilnehmerergebnis],
                           sortierschluessel: Callable[[str], object] | None = None,
                           ) -> dict[str, list[list[Teilnehmerergebnis]]]:
    """PO1 (neue PO 15.3): Gruppen Bestandener mit gleicher Endpunktzahl, deren Plätze die Suchpunkte
    verschieden gemacht haben - je Leistungsklasse, für den erklärenden Hinweis in der Auswertung.
    Jede Gruppe ist nach Platz sortiert. Erwartet berechne_rangliste(..., mit_stechen=False)."""
    gruppen: dict[str, list[list[Teilnehmerergebnis]]] = {}
    for lk in sorted({t.leistungsklasse for t in ergebnisse}, key=sortierschluessel):
        bestandene = [t for t in ergebnisse if t.leistungsklasse == lk and t.bestanden]
        for punkte in sorted({t.gesamtpunkte for t in bestandene}, reverse=True):
            gruppe = sorted((t for t in bestandene if t.gesamtpunkte == punkte), key=lambda t: t.platzierung or 0)
            if len({t.platzierung for t in gruppe}) > 1:
                gruppen.setdefault(lk, []).append(gruppe)
    return gruppen


def stechen_gruppen(ergebnisse: list[Teilnehmerergebnis],
                    sortierschluessel: Callable[[str], object] | None = None,
                    ) -> dict[str, list[Teilnehmerergebnis]]:
    """Leistungsklassen mit Gleichstand um Platz 1 (Stechen offen ODER schon entschieden) -
    für Hinweis, Auswahl des Siegers und die Rückfrage vor dem Druck.

    Erwartet das Ergebnis von berechne_rangliste(). Wurde dort ohne Stechen gerechnet (PO1,
    neue PO), hat niemand einen Stechen-Vermerk und das Ergebnis ist leer. `sortierschluessel`
    legt die Reihenfolge der Leistungsklassen fest (db.pruefung_sortierschluessel, N5)."""
    gruppen: dict[str, list[Teilnehmerergebnis]] = {}
    for lk in sorted({t.leistungsklasse for t in ergebnisse}, key=sortierschluessel):
        gruppe = [t for t in ergebnisse if t.leistungsklasse == lk and t.bestanden]
        if not gruppe:
            continue
        hoechste = max(t.gesamtpunkte for t in gruppe)
        spitze = [t for t in gruppe if t.gesamtpunkte == hoechste]
        # Nach entschiedenem Stechen trägt nur der Sieger einen Vermerk ("gewonnen").
        if len(spitze) > 1 and any(t.stechen is not None for t in spitze):
            gruppen[lk] = spitze
    return gruppen

