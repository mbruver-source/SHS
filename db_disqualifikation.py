"""
Disqualifikation und Abbruch: Umfang einer Disqualifikation, Vorschau und Schreiben.

Regel für Prüfungen ab der neuen PO (Marco 23.12.2026); davor gilt jede Änderung nur für den einen Start:

- Grund beim Hund oder ohne Grund: alle Starts dieses Hundes (weitere_starts_des_hundes).
- „Unsportliches Verhalten“ (shs_core.DQ_GRUND_HUNDEFUEHRER): alle Starts dieser Person, auch mit einem
  zweiten Hund, der einen eigenen Grund behält. Ein Start desselben Hundes mit einem anderen Hundeführer
  bleibt davon unberührt. Auf Wunsch (`nur_hund`) nur die Starts der Person mit diesem Hund.
- Rücknahme: alle Starts dieses Hundes, auch bei anderem Grund; bei unsportlichem Verhalten alle so
  disqualifizierten Starts der Person, nie der andere Hundeführer.
- Fällt der eigene Grund eines Hundes weg, während die Person mit einem anderen Hund wegen unsportlichen
  Verhaltens disqualifiziert ist, bleibt der Start disqualifiziert und der Grund wechselt.
- Der Abbruch steht in eigenen Spalten und bleibt unberührt; nach einer Rücknahme gilt er wieder.

Alle Änderungen eines Speicherns werden zusammen ausgewertet: Der Endzustand steht fest, bevor
geschrieben wird, und hängt nicht von der Reihenfolge der Zeilen ab (ersetzt C47).

Ein DQ-Wert ist None (nicht disqualifiziert), DQ_OHNE_GRUND oder ein Code aus shs_core.DQ_GRUENDE.
"""

from __future__ import annotations
import sqlite3
from collections.abc import Collection, Mapping
from dataclasses import dataclass

from db_ergebnisse import (
    _lade_hunde_meldungen,
    _weitere_meldungen_des_hundes,
    ergebnisse_je_teilnehmer,
    leistungsklasse_label,
    neue_po_gilt_fuer_veranstaltung,
)
from db_stamm import _hundefuehrer_schluessel, list_teilnehmer
from db_verbindung import _mit_rollback
from shs_core import (
    ABBRUCH_GRUENDE_NUR_NEU,
    ALLE_ABBRUCH_CODES,
    DQ_GRUENDE,
    DQ_GRUND_HUNDEFUEHRER,
    DQ_OHNE_GRUND,
    dq_wert,
)

#: Abbruch ohne Grund (Altdaten vor R7) als Wert für setze_status_mehrere.
ABBRUCH_OHNE_GRUND = "ohne_grund"

#: Zwei verschiedene Gründe für denselben Hund in EINEM Speichern: der weiter hinten stehende gilt.
_DQ_RANG = (DQ_OHNE_GRUND, *(code for code in DQ_GRUENDE if code != DQ_GRUND_HUNDEFUEHRER), DQ_GRUND_HUNDEFUEHRER)


@dataclass(frozen=True)
class DqFall:
    """Neue Disqualifikation wegen unsportlichen Verhaltens, die Starts mit einem anderen Hund trifft -
    für die Wahl „Alle“ oder „Nur Starts von <Hund>“. `ausloeser` sind die geänderten Starts der Person
    mit diesem Hund, `betroffen` ihre dadurch disqualifizierten Starts mit anderen Hunden."""

    ausloeser: tuple[int, ...]
    betroffen: tuple[int, ...]


@dataclass(frozen=True)
class DqVorschau:
    """Ergebnis von dq_vorschau: `vorher` und `nachher` nennen je ID den DQ-Wert aller Starts, die sich
    ändern (dazu die, bei denen die gewünschte Änderung nicht gilt), nach ID sortiert. `weitere` sind die
    Starts, deren Endzustand von der Eingabe abweicht - nur ihretwegen wird gefragt. `bleiben`: bereits
    disqualifizierte Starts desselben Hundes oder derselben Person, die ihren anderen Grund behalten."""

    vorher: dict[int, str | None]
    nachher: dict[int, str | None]
    weitere: tuple[int, ...]
    faelle: tuple[DqFall, ...]
    bleiben: tuple[int, ...]


def _pruefe_dq_wert(wert: str | None) -> None:
    if wert is not None and wert != DQ_OHNE_GRUND and wert not in DQ_GRUENDE:
        raise ValueError(f"Unbekannter Grund der Disqualifikation: {wert!r}")


class _Zuordnung:
    """Welche Meldungen des Termins gehören zum selben Hund bzw. zur selben Person? Die Meldungen werden
    einmal geladen, die Gruppen je Start erst bei Bedarf bestimmt."""

    def __init__(self, conn: sqlite3.Connection):
        self._meldungen, self._merkmale = _lade_hunde_meldungen(conn)
        self._je_id = {t["id"]: t for t in self._meldungen}
        self._person = {t["id"]: _hundefuehrer_schluessel(t) for t in self._meldungen}
        self._hund: dict[int, frozenset[int]] = {}

    def hund(self, tid: int) -> frozenset[int]:
        """Alle Starts dieses Hundes samt `tid`, auch zurückgezogene."""
        if tid not in self._hund:
            self._hund[tid] = frozenset(
                [tid, *_weitere_meldungen_des_hundes(self._meldungen, self._merkmale, tid, nur_teilnehmende=False)])
        return self._hund[tid]

    def person(self, tid: int) -> frozenset[int]:
        """Alle Starts des Hundeführers samt `tid`. Ohne Nachnamen ist die Person nicht erkennbar: dann nur
        die Starts desselben Hundes, bei denen der Nachname ebenfalls fehlt und der Vorname passt."""
        schluessel = self._person.get(tid)
        if schluessel is not None:
            return frozenset(x for x, person in self._person.items() if person == schluessel)
        return frozenset(x for x in self.hund(tid)
                         if x == tid or (self._person[x] is None and self._vorname(x) == self._vorname(tid)))

    def _vorname(self, tid: int) -> str:
        return " ".join((self._je_id.get(tid, {}).get("vorname") or "").split()).casefold()


def _endzustand(
    zuordnung: _Zuordnung, stand: Mapping[int, str | None], geaendert: Mapping[int, str], nur_hund: Collection[int],
) -> dict[int, str | None]:
    """Wendet die Regel oben auf alle Änderungen gleichzeitig an; liefert die DQ-Werte der berührten Starts.
    Setzen geht vor Zurücknehmen, bei zwei Gründen für denselben Hund gilt der Rang in _DQ_RANG."""
    gesetzt: dict[int, set[str]] = {}
    frei: set[int] = set()
    nur_wenn_frei: set[int] = set()  # Starts der Person mit einem anderen Hund: ein eigener Grund bleibt
    for tid, neu in geaendert.items():
        hund, person, war = zuordnung.hund(tid), zuordnung.person(tid), stand.get(tid)
        if neu == DQ_GRUND_HUNDEFUEHRER:
            for x in hund & person:
                gesetzt.setdefault(x, set()).add(neu)
            if tid not in nur_hund:
                nur_wenn_frei |= person - hund
            continue
        if war == DQ_GRUND_HUNDEFUEHRER:
            frei |= {x for x in person if stand.get(x) == DQ_GRUND_HUNDEFUEHRER}
        if neu is not None:
            # Die DQ eines anderen Hundeführers wegen dessen Verhaltens ist nicht die des Hundes.
            for x in hund:
                if x in person or stand.get(x) != DQ_GRUND_HUNDEFUEHRER:
                    gesetzt.setdefault(x, set()).add(neu)
        elif war == DQ_GRUND_HUNDEFUEHRER:
            frei |= hund & person
        else:
            frei |= {x for x in hund if x in person or stand.get(x) != DQ_GRUND_HUNDEFUEHRER}

    ende: dict[int, str | None] = dict.fromkeys(frei)
    ende.update({x: max(werte, key=_DQ_RANG.index) for x, werte in gesetzt.items()})
    for x in nur_wenn_frei:
        if ende.get(x, stand.get(x)) is None:
            ende[x] = DQ_GRUND_HUNDEFUEHRER
    bleibt_hf = {x for x, wert in stand.items()
                 if wert == DQ_GRUND_HUNDEFUEHRER and ende.get(x, wert) == DQ_GRUND_HUNDEFUEHRER}
    if bleibt_hf:
        for x in [x for x, wert in ende.items() if wert is None and stand.get(x) is not None]:
            if (zuordnung.person(x) - zuordnung.hund(x)) & bleibt_hf:
                ende[x] = DQ_GRUND_HUNDEFUEHRER
    return ende


def _dq_faelle(zuordnung: _Zuordnung, stand: Mapping[int, str | None], geaendert: Mapping[int, str | None],
               ende: Mapping[int, str | None], nur_hund: Collection[int]) -> tuple[DqFall, ...]:
    faelle: dict[frozenset[int], tuple[list[int], tuple[int, ...]]] = {}
    for tid in sorted(geaendert):
        if geaendert[tid] != DQ_GRUND_HUNDEFUEHRER or tid in nur_hund:
            continue
        hund, person = zuordnung.hund(tid), zuordnung.person(tid)
        betroffen = tuple(sorted(
            x for x in person - hund
            if ende.get(x) == DQ_GRUND_HUNDEFUEHRER and geaendert.get(x, stand.get(x)) != DQ_GRUND_HUNDEFUEHRER))
        if betroffen:
            faelle.setdefault(hund & person, ([], betroffen))[0].append(tid)
    return tuple(DqFall(tuple(ausloeser), betroffen) for ausloeser, betroffen in faelle.values())


def dq_vorschau(
    conn: sqlite3.Connection, aenderungen: Mapping[int, str | None], *, nur_hund: Collection[int] = (),
    stand: Mapping[int, str | None] | None = None,
) -> DqVorschau:
    """Was bewirken diese gewünschten DQ-Werte (ID -> Wert) zusammen? Schreibt nichts. Folgen hat nur ein
    Start, dessen DQ-Wert sich ändert; dieselbe DQ noch einmal zu speichern überträgt nichts.

    `nur_hund`: IDs aus `aenderungen`, bei denen „unsportliches Verhalten“ nur für die Starts mit diesem
    Hund gelten soll. `stand`: DQ-Werte, von denen ausgegangen wird (Desktop: der angezeigte, noch nicht
    gespeicherte Stand); Vorgabe ist die Datenbank."""
    for wert in aenderungen.values():
        _pruefe_dq_wert(wert)
    if stand is None:
        stand = {tid: dq_wert(ergebnis) for tid, ergebnis in ergebnisse_je_teilnehmer(conn).items()}
    geaendert = {tid: neu for tid, neu in aenderungen.items() if neu != stand.get(tid)}
    ende: dict[int, str | None] = dict(geaendert)
    faelle: tuple[DqFall, ...] = ()
    bleiben: tuple[int, ...] = ()
    if geaendert and neue_po_gilt_fuer_veranstaltung(conn):
        zuordnung = _Zuordnung(conn)
        ende = _endzustand(zuordnung, stand, geaendert, nur_hund)
        faelle = _dq_faelle(zuordnung, stand, geaendert, ende, nur_hund)
        nahe: set[int] = set()
        for tid, neu in geaendert.items():
            umfang = zuordnung.hund(tid)
            if DQ_GRUND_HUNDEFUEHRER in (neu, stand.get(tid)):
                umfang |= zuordnung.person(tid)
            nahe |= {x for x in umfang if stand.get(x) not in (None, neu)}
        bleiben = tuple(sorted(x for x in nahe if x not in geaendert and ende.get(x, stand[x]) == stand[x]))
    weitere = tuple(sorted(x for x, wert in ende.items() if wert != geaendert.get(x, stand.get(x))))
    beruehrt = sorted(x for x, wert in ende.items() if wert != stand.get(x) or x in weitere)
    return DqVorschau(
        vorher={x: stand.get(x) for x in beruehrt}, nachher={x: ende[x] for x in beruehrt},
        weitere=weitere, faelle=faelle, bleiben=bleiben)


def dq_spalten(wert: str | None) -> dict[str, object]:
    """Spalten der Tabelle ergebnisse zu einem DQ-Wert."""
    return {"disqualifiziert": int(wert is not None), "dq_grund": wert if wert in DQ_GRUENDE else None}


def abbruch_spalten(grund: str | None) -> dict[str, object]:
    """Spalten der Tabelle ergebnisse zu einem Abbruch (None, ABBRUCH_OHNE_GRUND oder Code)."""
    # PO4: Codes der neuen PO nimmt abbruch_grund wegen seines CHECK nicht an.
    return {"abbruch": int(grund is not None),
            "abbruch_grund": grund if grund in ALLE_ABBRUCH_CODES and grund not in ABBRUCH_GRUENDE_NUR_NEU else None,
            "abbruch_grund_neu": grund if grund in ABBRUCH_GRUENDE_NUR_NEU else None}


@_mit_rollback
def setze_status_mehrere(
    conn: sqlite3.Connection, dq: Mapping[int, str | None], abbruch: Mapping[int, str | None] | None = None,
    *, nur_hund: Collection[int] = (), weitergeben: bool = True, commit: bool = True,
) -> DqVorschau:
    """Schreibt Disqualifikation (`dq`: ID -> DQ-Wert) und Abbruch (`abbruch`: ID -> None, ABBRUCH_OHNE_GRUND
    oder Code) mehrerer Starts mit allen Folgen in EINER Transaktion; ein Fehler macht alles rückgängig. Was
    in einer der beiden Angaben fehlt, bleibt unverändert, ebenso die Punkte. Geändert wird in fester
    ID-Reihenfolge, damit sich zwei gleichzeitige Web-Anfragen nicht gegenseitig sperren.

    weitergeben=False (Abgleich, Kopien, schon ausgerechneter Stand des Desktops) schreibt genau `dq`.
    commit=False wie bei eintragen_ergebnis(). Rückgabe: die Vorschau, nach der geschrieben wurde."""
    abbruch = abbruch or {}
    for grund in abbruch.values():
        if grund is not None and grund != ABBRUCH_OHNE_GRUND and grund not in ALLE_ABBRUCH_CODES:
            raise ValueError(f"Unbekannter Abbruchgrund: {grund!r}")
    if weitergeben:
        plan = dq_vorschau(conn, dq, nur_hund=nur_hund)
    else:
        for wert in dq.values():
            _pruefe_dq_wert(wert)
        plan = DqVorschau({}, dict(sorted(dq.items())), (), (), ())
    endstand = {**dq, **plan.nachher}
    for tid in sorted({*endstand, *abbruch}):
        spalten = {**(dq_spalten(endstand[tid]) if tid in endstand else {}),
                   **(abbruch_spalten(abbruch[tid]) if tid in abbruch else {})}
        conn.execute(
            f"UPDATE ergebnisse SET {', '.join(f'{s} = ?' for s in spalten)} WHERE teilnehmer_id = ?",
            (*spalten.values(), tid))
    if commit:
        conn.commit()
    return plan


def setze_ergebnis_status(
    conn: sqlite3.Connection, teilnehmer_id: int, disqualifiziert: bool, abbruch: bool,
    *, abbruch_grund: str | None = None, dq_grund: str | None = None, commit: bool = True,
    weitergeben: bool = True, nur_hund: bool = False,
) -> list[int]:
    """Setzt die beiden unabhängigen Status "Disqualifiziert"/"Abbruch" eines Teilnehmers (Nutzerwunsch
    21.09.). Bei Disqualifiziert und (nur nach der bisherigen PO) bei einem Abbruch ohne Grund bildet
    berechne_auswertung() KEINE Wertnote aus den Punktwerten; die Punkte in suche_*/anzeige_* bleiben
    dabei unangetastet.

    R7/PO4: `abbruch_grund` (Code aus shs_core.ALLE_ABBRUCH_CODES) gilt nur zusammen mit abbruch. PO5:
    `dq_grund` (Code aus shs_core.DQ_GRUENDE) gilt nur zusammen mit disqualifiziert.

    PO3: Welche weiteren Starts eine Änderung mit trifft, steht im Moduldocstring; weitergeben, nur_hund
    und commit siehe setze_status_mehrere. Rückgabe: IDs der weiteren Starts, deren Disqualifikation sich
    geändert hat."""
    if abbruch_grund is not None and abbruch_grund not in ALLE_ABBRUCH_CODES:
        raise ValueError(f"Unbekannter Abbruchgrund: {abbruch_grund!r}")
    if dq_grund is not None and dq_grund not in DQ_GRUENDE:
        raise ValueError(f"Unbekannter Grund der Disqualifikation: {dq_grund!r}")
    plan = setze_status_mehrere(
        conn, {teilnehmer_id: (dq_grund or DQ_OHNE_GRUND) if disqualifiziert else None},
        {teilnehmer_id: (abbruch_grund or ABBRUCH_OHNE_GRUND) if abbruch else None},
        nur_hund=(teilnehmer_id,) if nur_hund else (), weitergeben=weitergeben, commit=commit)
    return [tid for tid in plan.weitere if tid != teilnehmer_id]


def start_bezeichnung(t: Mapping) -> str:
    """„Nr. 12 Vorname Nachname mit Hund (Trümmer LK 1)“ für Rückfrage und Hinweise zur Disqualifikation;
    ein zurückgezogener Start bekommt den Zusatz „keine Teilnahme“."""
    nummer = f"Nr. {t['startnummer']} " if t.get("startnummer") is not None else ""
    name = " ".join(teil for teil in (t.get("vorname"), t.get("nachname")) if teil)
    hund = f" mit {t['rufname_hund']}" if t.get("rufname_hund") else ""
    zusatz = ", keine Teilnahme" if t.get("keine_teilnahme") else ""
    return f"{nummer}{name}{hund} ({leistungsklasse_label(dict(t))}{zusatz})"


def dq_wert_text(wert: str | None) -> str:
    """Grund als Text: „Unsportliches Verhalten des Hundeführers“, „ohne Grund“ oder "" (nicht disqualifiziert)."""
    if wert is None:
        return ""
    return DQ_GRUENDE[wert][0] if wert in DQ_GRUENDE else "ohne Grund"


def bestehende_dq_je_start(conn: sqlite3.Connection, teilnehmer_ids: Collection[int]) -> dict[int, list[int]]:
    """Zu den genannten Starts, die selbst nicht disqualifiziert sind: IDs schon disqualifizierter Starts,
    deren Disqualifikation sie mit getroffen hätte (dieselbe Person wegen unsportlichen Verhaltens, derselbe
    Hund aus einem anderen oder ohne Grund). Leer vor der neuen PO und bei „keine Teilnahme“."""
    if not teilnehmer_ids:
        return {}
    stand = {tid: dq_wert(ergebnis) for tid, ergebnis in ergebnisse_je_teilnehmer(conn).items()}
    disqualifiziert = {tid for tid, wert in stand.items() if wert is not None}
    if not disqualifiziert or not neue_po_gilt_fuer_veranstaltung(conn):
        return {}
    teilnehmende = {t["id"] for t in list_teilnehmer(conn, nur_teilnehmende=True)}
    zuordnung = _Zuordnung(conn)
    gefunden: dict[int, list[int]] = {}
    for tid in teilnehmer_ids:
        if tid not in teilnehmende or tid in disqualifiziert:
            continue
        treffer = {x for x in zuordnung.person(tid) if stand.get(x) == DQ_GRUND_HUNDEFUEHRER}
        treffer |= {x for x in zuordnung.hund(tid) & disqualifiziert if stand[x] != DQ_GRUND_HUNDEFUEHRER}
        if treffer:
            gefunden[tid] = sorted(treffer)
    return gefunden


def gemeinsam_disqualifiziert(conn: sqlite3.Connection, teilnehmer_id: int) -> list[int]:
    """IDs der weiteren Starts, für die die Disqualifikation dieses Starts auch gilt: bei unsportlichem
    Verhalten die aus diesem Grund disqualifizierten Starts der Person, sonst die disqualifizierten Starts des
    Hundes. Leer ohne Disqualifikation und vor der neuen PO (dort wird nichts übertragen)."""
    stand = {tid: dq_wert(ergebnis) for tid, ergebnis in ergebnisse_je_teilnehmer(conn).items()}
    wert = stand.get(teilnehmer_id)
    if wert is None or not neue_po_gilt_fuer_veranstaltung(conn):
        return []
    zuordnung = _Zuordnung(conn)
    hf = wert == DQ_GRUND_HUNDEFUEHRER
    umfang = zuordnung.person(teilnehmer_id) if hf else zuordnung.hund(teilnehmer_id)
    return sorted(x for x in umfang if x != teilnehmer_id and stand.get(x) is not None
                  and (stand[x] == DQ_GRUND_HUNDEFUEHRER) == hf)


def dq_hinweis_zeilen(
    conn: sqlite3.Connection, teilnehmer_ids: Collection[int], bekannt: Mapping[int, list[int]] | None = None,
) -> list[str]:
    """Je neuem oder geändertem Start, der zu einem schon disqualifizierten Hund oder Hundeführer gehört, eine
    Zeile mit dem Start und den bestehenden Disqualifikationen samt Startnummer und Grund (Marco 23.12.2026:
    Hinweis, keine Sperre, keine Übertragung). `bekannt`: Ergebnis von bestehende_dq_je_start vor einer
    Änderung - nur neu dazugekommene Treffer zählen."""
    treffer = {tid: [x for x in ids if x not in (bekannt or {}).get(tid, [])]
               for tid, ids in bestehende_dq_je_start(conn, teilnehmer_ids).items()}
    treffer = {tid: ids for tid, ids in treffer.items() if ids}
    if not treffer:
        return []
    je_id = {t["id"]: t for t in list_teilnehmer(conn)}
    ergebnisse = ergebnisse_je_teilnehmer(conn)
    return [
        f"{start_bezeichnung(je_id[tid])}\nSchon disqualifiziert: "
        + "; ".join(f"{start_bezeichnung(je_id[x])}, Grund: {dq_wert_text(dq_wert(ergebnisse[x]))}" for x in ids)
        for tid, ids in treffer.items()
    ]


def dq_uneinheitlich(conn: sqlite3.Connection) -> list[str]:
    """Hunde und Hundeführer, die nur bei einem Teil ihrer Starts disqualifiziert sind, je eine Zeile mit Startnummern und
    Grund (Marco 26.12.2026: nach dem Holen aus dem Web nur ein Hinweis). Es gilt die Regel von bestehende_dq_je_start; ein
    Abbruch gilt immer nur für den einen Start und zählt nicht."""
    je_id = {t["id"]: t for t in list_teilnehmer(conn)}
    gruppen: dict[tuple[int, ...], list[int]] = {}
    for tid, ids in bestehende_dq_je_start(conn, list(je_id)).items():
        gruppen.setdefault(tuple(ids), []).append(tid)
    if not gruppen:
        return []
    ergebnisse = ergebnisse_je_teilnehmer(conn)
    return [
        "Disqualifiziert: "
        + "; ".join(f"{start_bezeichnung(je_id[x])}, Grund: {dq_wert_text(dq_wert(ergebnisse[x]))}" for x in ids)
        + ". Nicht disqualifiziert: " + "; ".join(start_bezeichnung(je_id[x]) for x in frei)
        for ids, frei in gruppen.items()
    ]


def dq_hinweis_neue_starts(
    conn: sqlite3.Connection, teilnehmer_ids: Collection[int], bekannt: Mapping[int, list[int]] | None = None,
) -> str | None:
    """Der ganze Hinweistext zu dq_hinweis_zeilen (für ein eigenes Fenster), None ohne Treffer."""
    zeilen = dq_hinweis_zeilen(conn, teilnehmer_ids, bekannt)
    if not zeilen:
        return None
    einer = len(zeilen) == 1
    return (f"{'Dieser Start gehört' if einer else 'Diese Starts gehören'} zu einem schon disqualifizierten Hund "
            f"oder Hundeführer, {'ist' if einer else 'sind'} aber nicht automatisch disqualifiziert:\n\n"
            + "\n\n".join(zeilen)
            + "\n\nBitte prüfen und bei Bedarf unter „Ergebnisse eintragen“ disqualifizieren.")
