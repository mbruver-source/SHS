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
#: R7) bleibt wie bisher ohne Punkte.
ABBRUCH_GRUENDE: dict[str, tuple[str, str]] = {
    "ungehorsam": ("Ungehorsam", "Abbruch wegen Ungehorsams des Hundes"),
    "verletzung_hund": ("Verletzung Hund", "Abbruch wegen Verletzung des Hundes"),
    "krankheit": ("Krankheit", "Abbruch wegen Krankheit"),
    "verletzung_hf": ("Verletzung HF", "Abbruch wegen Verletzung des Hundeführers"),
}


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


#: PO1 (PO_01012027.md, Marco 01.11.2026): Ab diesem Veranstaltungsdatum gilt voraussichtlich
#: die neue Prüfungsordnung - das Stechen um Platz 1 entfällt. Verschiebt sich die PO, nur hier
#: ändern.
PO_2027_STICHTAG = datetime.date(2027, 1, 1)


def stechen_gilt(veranstaltungsdatum: datetime.date | None) -> bool:
    """PO1: True, wenn für eine Prüfung an diesem Datum noch das Stechen um Platz 1 gilt (alte
    PO, vor PO_2027_STICHTAG). Ohne Datum gilt weiter das Stechen, damit sich ohne lesbares
    Datum nichts ändert."""
    return veranstaltungsdatum is None or veranstaltungsdatum < PO_2027_STICHTAG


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
    Punktgleiche auf Platz 1 teilen ihn wie jeden anderen Platz (1., 1., 3.), `stechen_sieger`
    wird ignoriert. Die endgültige Gleichstandsregel der neuen PO ist noch offen
    (PO_01012027.md, PO1) und käme an dieser Stelle hinzu.
    """
    ergebnis: list[Teilnehmerergebnis] = []
    leistungsklassen = sorted({t.leistungsklasse for t in teilnehmer}, key=sortierschluessel)

    for lk in leistungsklassen:
        gruppe = [t for t in teilnehmer if t.leistungsklasse == lk]
        anzahl_starter = len(gruppe)

        bestandene = [t for t in gruppe if t.bestanden]
        nicht_bestandene = [t for t in gruppe if not t.bestanden]
        bestandene.sort(key=lambda t: t.gesamtpunkte, reverse=True)

        rang = 0
        letzte_punkte: int | None = None
        for position, t in enumerate(bestandene, start=1):
            if t.gesamtpunkte != letzte_punkte:
                rang = position
                letzte_punkte = t.gesamtpunkte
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


def geteilter_platz_1(ergebnisse: list[Teilnehmerergebnis],
                      sortierschluessel: Callable[[str], object] | None = None,
                      ) -> dict[str, list[Teilnehmerergebnis]]:
    """Leistungsklassen, in denen mehrere Bestandene den Platz 1 ohne Stechen teilen (neue PO ab
    PO_2027_STICHTAG, `berechne_rangliste(..., mit_stechen=False)`) - für den Hinweis in der Auswertung
    (Durchsicht 28.11.2026, R2). Ergebnisse mit Stechen-Vermerk zählen nicht (dort gilt `stechen_gruppen`)."""
    gruppen: dict[str, list[Teilnehmerergebnis]] = {}
    for lk in sorted({t.leistungsklasse for t in ergebnisse}, key=sortierschluessel):
        spitze = [t for t in ergebnisse if t.leistungsklasse == lk and t.bestanden and t.platzierung == 1]
        if len(spitze) > 1 and all(t.stechen is None for t in spitze):
            gruppen[lk] = spitze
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

