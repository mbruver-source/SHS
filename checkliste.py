"""
Checkliste zum Abhaken in der Ansicht „Checkliste“ (Marco, 09.11.2026): der Ablauf eines
Prüfungstermins aus Kapitel 1 des Handbuchs in einzelnen Schritten, dazu eigene Kategorien und
Punkte. Reine Fachlogik ohne Qt und ohne Datenbankzugriff.

Gespeichert wird je Termin in zwei Spalten der Tabelle `veranstaltung`:

- `checkliste`: JSON-Liste der erledigten Schritt-Kennungen (feste und eigene).
- `checkliste_eigene`: JSON mit den eigenen Kategorien und Punkten,
  `{"kategorien": [{"id": "e1", "name": "..."}], "punkte": [{"id": "e2", "kategorie": "e1", "text": "..."}]}`.
  `kategorie` ist die Kennung einer eigenen Kategorie oder der Schlüssel einer festen
  (z. B. "vorher"). Eigene Kategorien stehen hinter den festen, eigene Punkte hinter den festen
  Punkten ihrer Kategorie. Zusätzlich `"ausgeblendet": ["zeitplan", "tag", ...]`: feste Punkte
  (Kennungen) und feste Kategorien (Schlüssel), die für diesen Termin nicht angezeigt und nicht
  mitgezählt werden (Marco 09.11.2026: Teile der Vorauswahl ignorieren). Feste Einträge werden
  nie gelöscht, nur ausgeblendet; „alle einblenden“ stellt sie wieder her.

Dazu `ausdrucke` (Marco 23.12.2026): wann ein Ausdruck oder eine Datensicherung zuletzt erstellt wurde,
`{"statistik": "2027-03-06"}` (Kennung des Punkts -> Tag). Die Checkliste weist nur darauf hin, abgehakt wird
von Hand. Bei „sicherung“ kommt unter SICHERUNG_STAND die Prüfsumme der gesicherten Daten dazu
(db.termin_stand). Die Spalte steht bewusst nicht in db.set_veranstaltung (siehe db.speichere_ausdrucke).

Die festen Kennungen und Schlüssel sind stabil (nie umbenennen oder wiederverwenden); unbekannte
Kennungen in der Datei werden beim Lesen ignoriert. Eigene Kennungen heißen "e1", "e2", ….
"""

from __future__ import annotations

import datetime
import json
import re
from dataclasses import dataclass

#: (Schlüssel, Titel, [(Kennung, Text), ...]) in der Reihenfolge des Ablaufs
CHECKLISTE: list[tuple[str, str, list[tuple[str, str]]]] = [
    ("vorher", "Wochen vorher", [
        ("veranstaltung", "Termin angelegt, Veranstaltungsdaten und angebotene Prüfungen eingetragen"),
        ("anmeldeformular", "Anmeldeformular (PDF) erzeugt und mit der Ausschreibung verschickt"),
    ]),
    ("meldungen", "Mit den Meldungen", [
        ("teilnehmer", "Teilnehmer erfasst (auch über „Meldungen einlesen“: Formulare, CSV oder OMA)"),
        ("zahlungen", "Zahlungen abgehakt"),
    ]),
    ("tage8", "8 Tage vorher", [
        ("zeitplan", "Zeitplan erstellt"),
        ("richter_kontakt", "Richter kontaktiert und Zeitplan (PDF) übermittelt"),
        ("zeitplan_aenderung", "Bei späteren Änderungen Zeitplan erneut gesendet"),
    ]),
    ("kurz", "Kurz vorher", [
        ("startnummern", "Startnummern geprüft"),
        ("gegenstaende", "Gegenstände geprüft"),
        ("bewertungsboegen", "Bewertungsbögen gedruckt"),
        ("listen", "Listen gedruckt"),
    ]),
    ("tag", "Am Prüfungstag", [
        ("ergebnisse", "Ergebnisse eingetragen"),
        ("speichern", "Regelmäßig gespeichert"),
    ]),
    ("danach", "Danach", [
        ("ergebnisliste", "Rangliste und Ergebnisliste erstellt"),
        ("etiketten", "Etiketten gedruckt"),
        ("statistik", "Statistik erstellt"),
        ("abrechnung", "Leistungsrichter abgerechnet (Quittungen unterschrieben)"),
    ]),
    ("schluss", "Zum Schluss", [
        ("sicherung", "Datensicherung erstellt"),
    ]),
]

ALLE_KENNUNGEN = [kennung for _s, _t, punkte in CHECKLISTE for kennung, _text in punkte]
_FESTE_SCHLUESSEL = [schluessel for schluessel, _t, _p in CHECKLISTE]

#: Punkt der Checkliste -> Anfang des vorgeschlagenen Dateinamens seines Ausdrucks (desktop_gemeinsam
#: ._export_dateiname). Verglichen wird der ganze Vorschlag, deshalb zählen z. B. die Rangliste nur einer
#: Prüfung, die leere Ergebnisliste oder die Etiketten für Behältnisse nicht. Die Abrechnung zählt auch als CSV.
AUSDRUCK_DATEINAMEN: dict[str, str] = {
    "anmeldeformular": "Anmeldeformular",
    "richter_kontakt": "Zeitplan",
    "bewertungsboegen": "Bewertungsboegen",
    "ergebnisliste": "Ergebnisliste",
    "etiketten": "Etiketten",
    "statistik": "Statistik",
    "abrechnung": "Abrechnung_Leistungsrichter",
}
#: Zählt ebenfalls zu „abrechnung“; dahinter steht der Name des Richters.
QUITTUNG_DATEINAME = "Quittung_"
#: Alle Punkte, zu denen sich die Termin-Datei einen Tag merkt.
MIT_ERSTELLT = (*AUSDRUCK_DATEINAMEN, "sicherung")
SICHERUNG_STAND = "sicherung_stand"

# Grenzen gegen Tippfehler und beschädigte Dateien
MAX_KATEGORIEN = 20
MAX_PUNKTE = 200
MAX_NAME = 60
MAX_TEXT = 120


@dataclass(frozen=True)
class Punkt:
    kennung: str
    text: str
    eigen: bool


@dataclass(frozen=True)
class Kategorie:
    schluessel: str
    titel: str
    eigen: bool
    punkte: tuple[Punkt, ...]


def _bereinigt(text, maximum: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:maximum]


def eigene_lesen(veranstaltung: dict | None) -> dict:
    """Eigene Kategorien und Punkte aus `checkliste_eigene`; Unlesbares ergibt eine leere
    Struktur, Punkte ohne vorhandene Kategorie entfallen."""
    leer = {"kategorien": [], "punkte": [], "ausgeblendet": []}
    roh = (veranstaltung or {}).get("checkliste_eigene")
    if not roh:
        return leer
    try:
        daten = json.loads(roh)
    except (TypeError, ValueError):
        return leer
    if not isinstance(daten, dict):
        return leer
    kategorien, punkte, benutzt = [], [], set(ALLE_KENNUNGEN) | set(_FESTE_SCHLUESSEL)
    for eintrag in daten.get("kategorien") if isinstance(daten.get("kategorien"), list) else []:
        if not isinstance(eintrag, dict) or len(kategorien) >= MAX_KATEGORIEN:
            continue
        kennung, name = eintrag.get("id"), _bereinigt(eintrag.get("name"), MAX_NAME)
        if isinstance(kennung, str) and re.fullmatch(r"e\d+", kennung) and name and kennung not in benutzt:
            benutzt.add(kennung)
            kategorien.append({"id": kennung, "name": name})
    gueltige = set(_FESTE_SCHLUESSEL) | {k["id"] for k in kategorien}
    for eintrag in daten.get("punkte") if isinstance(daten.get("punkte"), list) else []:
        if not isinstance(eintrag, dict) or len(punkte) >= MAX_PUNKTE:
            continue
        kennung, text = eintrag.get("id"), _bereinigt(eintrag.get("text"), MAX_TEXT)
        if (isinstance(kennung, str) and re.fullmatch(r"e\d+", kennung) and kennung not in benutzt
                and text and isinstance(eintrag.get("kategorie"), str) and eintrag["kategorie"] in gueltige):
            benutzt.add(kennung)
            punkte.append({"id": kennung, "kategorie": eintrag["kategorie"], "text": text})
    fest = set(ALLE_KENNUNGEN) | set(_FESTE_SCHLUESSEL)
    roh_ausgeblendet = daten.get("ausgeblendet")
    ausgeblendet = []
    for eintrag in roh_ausgeblendet if isinstance(roh_ausgeblendet, list) else []:
        if isinstance(eintrag, str) and eintrag in fest and eintrag not in ausgeblendet:
            ausgeblendet.append(eintrag)
    return {"kategorien": kategorien, "punkte": punkte, "ausgeblendet": ausgeblendet}


def eigene_als_text(eigene: dict) -> str | None:
    """Speicherform der eigenen Kategorien und Punkte; None, wenn es nichts zu speichern gibt."""
    if not eigene.get("kategorien") and not eigene.get("punkte") and not eigene.get("ausgeblendet"):
        return None
    return json.dumps(eigene, ensure_ascii=False, sort_keys=True)


def struktur(veranstaltung: dict | None) -> list[Kategorie]:
    """Alle Kategorien in Anzeigereihenfolge: feste, dann eigene; je Kategorie erst die festen,
    dann die eigenen Punkte."""
    eigene = eigene_lesen(veranstaltung)
    versteckt = set(eigene["ausgeblendet"])

    def eigene_punkte(schluessel: str) -> list[Punkt]:
        return [Punkt(p["id"], p["text"], True) for p in eigene["punkte"] if p["kategorie"] == schluessel]

    ergebnis = [
        Kategorie(schluessel, titel, False,
                  tuple([Punkt(k, t, False) for k, t in punkte if k not in versteckt]
                        + eigene_punkte(schluessel)))
        for schluessel, titel, punkte in CHECKLISTE
        if schluessel not in versteckt
    ]
    ergebnis += [Kategorie(k["id"], k["name"], True, tuple(eigene_punkte(k["id"]))) for k in eigene["kategorien"]]
    return ergebnis


def _ausdrucke_roh(veranstaltung: dict | None) -> dict:
    try:
        daten = json.loads((veranstaltung or {}).get("ausdrucke") or "{}")
    except (TypeError, ValueError, RecursionError):
        return {}
    return daten if isinstance(daten, dict) else {}


def ausdrucke_lesen(veranstaltung: dict | None) -> dict[str, datetime.date]:
    """Wann ein Ausdruck zuletzt erstellt wurde (Kennung -> Tag); Unlesbares und Unbekanntes entfällt."""
    daten = _ausdrucke_roh(veranstaltung)
    ergebnis = {}
    for kennung in MIT_ERSTELLT:
        try:
            ergebnis[kennung] = datetime.date.fromisoformat(daten[kennung])
        except (KeyError, TypeError, ValueError):
            continue
    return ergebnis


def sicherung_stand(veranstaltung: dict | None) -> str | None:
    """Prüfsumme der Daten bei der letzten vermerkten Datensicherung, None ohne Angabe."""
    stand = _ausdrucke_roh(veranstaltung).get(SICHERUNG_STAND)
    return stand if isinstance(stand, str) and stand else None


def ausdrucke_als_text(ausdrucke: dict[str, datetime.date], stand: str | None = None) -> str:
    daten = {k: ausdrucke[k].isoformat() for k in MIT_ERSTELLT if k in ausdrucke}
    if stand:
        daten[SICHERUNG_STAND] = stand
    return json.dumps(daten)


def ist_offen(veranstaltung: dict | None, kennung: str) -> bool:
    """Weder abgehakt noch erstellt - und nicht ausgeblendet, dann braucht der Verein den Punkt nicht."""
    return (kennung in alle_kennungen(struktur(veranstaltung)) and kennung not in erledigte(veranstaltung)
            and kennung not in ausdrucke_lesen(veranstaltung))


#: Bis so viele Tage vor der Prüfung ist eine Kategorie an der Reihe, die späteste zuerst (UX-Test 12/2026, B16).
#: Vorher beginnt die Liste ganz vorn, nach dem Prüfungstag mit „danach“.
_AB_TAGEN = ((0, "tag"), (3, "kurz"), (8, "tage8"))


def _kategorie_an_der_reihe(tage: int | None) -> str:
    if tage is None:
        return _FESTE_SCHLUESSEL[0]
    if tage < 0:
        return "danach"
    return next((schluessel for grenze, schluessel in _AB_TAGEN if tage <= grenze), _FESTE_SCHLUESSEL[0])


def einstieg(kategorien: list[Kategorie], erledigt: set[str], tage: int | None) -> tuple[str | None, list[str]]:
    """Wo die Ansicht `tage` vor der Prüfung beginnt: Schlüssel der passenden Kategorie (ist sie ausgeblendet, der
    nächsten danach; None ohne Datum) und die Kategorien davor, je offenem Punkt einmal."""
    if tage is None:
        return None, []
    ab = _FESTE_SCHLUESSEL.index(_kategorie_an_der_reihe(tage))
    feste = [(_FESTE_SCHLUESSEL.index(k.schluessel), k) for k in kategorien if not k.eigen]
    passend = next((k.schluessel for stelle, k in feste if stelle >= ab), None)
    return passend, [k.schluessel for stelle, k in feste if stelle < ab
                     for p in k.punkte if p.kennung not in erledigt]


def naechste_punkte(veranstaltung: dict | None, tage: int | None, hoechstens: int) -> tuple[list[tuple[Punkt, str]], int]:
    """Die nächsten offenen Punkte mit dem Titel ihrer Kategorie, `tage` vor der Prüfung (None: kein Datum): zuerst
    die Kategorie, die gerade an der Reihe ist, dann die späteren und die eigenen, zuletzt die früheren. Dazu, wie
    viele frühere Punkte offen, aber nicht dabei sind. Es zählt der feste Schlüssel, nie der Name einer Kategorie."""
    erledigt = erledigte(veranstaltung)
    frueher_als = _FESTE_SCHLUESSEL.index(_kategorie_an_der_reihe(tage))
    frueher, jetzt = [], []
    for kat in struktur(veranstaltung):
        vorbei = not kat.eigen and _FESTE_SCHLUESSEL.index(kat.schluessel) < frueher_als
        (frueher if vorbei else jetzt).extend((p, kat.titel) for p in kat.punkte if p.kennung not in erledigt)
    return (jetzt + frueher)[:hoechstens], len(frueher) - max(0, min(len(frueher), hoechstens - len(jetzt)))


def erstellt_text(tag: datetime.date, heute: datetime.date) -> str:
    """Hinweis an einem noch nicht abgehakten Punkt, z. B. „heute erstellt, bitte abhaken“."""
    wann = "heute" if tag == heute else f"am {tag.day:02d}.{tag.month:02d}.{tag.year}"
    return f"{wann} erstellt, bitte abhaken"


def alle_kennungen(kategorien: list[Kategorie]) -> list[str]:
    return [p.kennung for k in kategorien for p in k.punkte]


def _naechste_kennung(eigene: dict) -> str:
    zahlen = [int(e["id"][1:]) for e in eigene["kategorien"] + eigene["punkte"]]
    return f"e{max(zahlen, default=0) + 1}"


def kategorie_hinzufuegen(eigene: dict, name: str) -> dict:
    """Neue eigene Kategorie; ValueError bei leerem Namen oder wenn die Grenze erreicht ist."""
    name = _bereinigt(name, MAX_NAME)
    if not name:
        raise ValueError("Der Name der Kategorie fehlt.")
    if len(eigene["kategorien"]) >= MAX_KATEGORIEN:
        raise ValueError(f"Es sind höchstens {MAX_KATEGORIEN} eigene Kategorien möglich.")
    neu = _kopie(eigene)
    neu["kategorien"].append({"id": _naechste_kennung(eigene), "name": name})
    return neu


def punkt_hinzufuegen(eigene: dict, schluessel: str, text: str) -> dict:
    """Neuer eigener Punkt in einer festen oder eigenen Kategorie."""
    text = _bereinigt(text, MAX_TEXT)
    if not text:
        raise ValueError("Der Text des Punkts fehlt.")
    if (schluessel not in _FESTE_SCHLUESSEL and schluessel not in {k["id"] for k in eigene["kategorien"]}) \
            or schluessel in eigene["ausgeblendet"]:
        raise ValueError("Unbekannte Kategorie.")
    if len(eigene["punkte"]) >= MAX_PUNKTE:
        raise ValueError(f"Es sind höchstens {MAX_PUNKTE} eigene Punkte möglich.")
    neu = _kopie(eigene)
    neu["punkte"].append({"id": _naechste_kennung(eigene), "kategorie": schluessel, "text": text})
    return neu


def _kopie(eigene: dict) -> dict:
    return {"kategorien": list(eigene["kategorien"]), "punkte": list(eigene["punkte"]),
            "ausgeblendet": list(eigene.get("ausgeblendet", []))}


def punkt_loeschen(eigene: dict, kennung: str) -> dict:
    neu = _kopie(eigene)
    neu["punkte"] = [p for p in eigene["punkte"] if p["id"] != kennung]
    return neu


def kategorie_loeschen(eigene: dict, kennung: str) -> dict:
    """Löscht eine eigene Kategorie samt ihren Punkten."""
    neu = _kopie(eigene)
    neu["kategorien"] = [k for k in eigene["kategorien"] if k["id"] != kennung]
    neu["punkte"] = [p for p in eigene["punkte"] if p["kategorie"] != kennung]
    return neu


def ausblenden(eigene: dict, kennung: str) -> dict:
    """Blendet einen festen Punkt (Kennung) oder eine feste Kategorie (Schlüssel) aus; eigene
    Einträge werden gelöscht, nicht ausgeblendet (ValueError)."""
    if kennung not in ALLE_KENNUNGEN and kennung not in _FESTE_SCHLUESSEL:
        raise ValueError("Nur vorgegebene Einträge lassen sich ausblenden.")
    neu = _kopie(eigene)
    if kennung not in neu["ausgeblendet"]:
        neu["ausgeblendet"].append(kennung)
    return neu


def alle_einblenden(eigene: dict) -> dict:
    neu = _kopie(eigene)
    neu["ausgeblendet"] = []
    return neu


def anzahl_ausgeblendet(eigene: dict) -> int:
    return len(eigene.get("ausgeblendet", []))


def erledigte(veranstaltung: dict | None) -> set[str]:
    """Erledigte Schritte aus `checkliste` (feste und eigene, soweit sie noch existieren);
    Unlesbares oder Unbekanntes ergibt keinen Fehler."""
    roh = (veranstaltung or {}).get("checkliste")
    if not roh:
        return set()
    try:
        daten = json.loads(roh)
    except (TypeError, ValueError):
        return set()
    if not isinstance(daten, list):
        return set()
    gueltig = set(alle_kennungen(struktur(veranstaltung)))
    return {k for k in daten if isinstance(k, str) and k in gueltig}


def als_text(kennungen: set[str], reihenfolge: list[str] | None = None) -> str | None:
    """Speicherform in der Reihenfolge der Checkliste (`reihenfolge`, Standard: nur die festen
    Schritte); unbekannte Kennungen entfallen. None, wenn nichts erledigt ist."""
    gehakt = [k for k in (reihenfolge or ALLE_KENNUNGEN) if k in kennungen]
    return json.dumps(gehakt) if gehakt else None
