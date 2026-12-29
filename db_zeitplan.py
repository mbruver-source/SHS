"""
Zeitplan samt Überschneidungsprüfung und automatischer Verteilung.

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import copy
import datetime
import math
import random
import sqlite3
import unicodedata
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Collection
from functools import partial
from heapq import heappop, heappush

from db_ergebnisse import neue_po_gilt_fuer_veranstaltung, zeitplan_bezeichnung
from db_stamm import (
    dk_mindestabstand,
    _gleiche_merkmale,
    _hund_merkmale,
    _hundefuehrer_schluessel,
    get_veranstaltung,
    list_teilnehmer,
    STANDARD_PRUEFUNGSDAUER,
    mindestabstand_unlesbar,
    speichere_disziplin_einzeln,
    standard_dauer_unlesbar,
    zeitplan_disziplin_einzeln,
    _spalten_fuer_einfuegen,
    _spaltenliste,
)
from db_verbindung import (
    ALLE_DISZIPLINEN,
    _mit_rollback,
    _PostgresConnection,
)


# --- Zeitplan --------------------------------------------------------------
#
# Siehe Tabellenkommentar bei SCHEMA weiter oben: ein Zeitplan besteht aus einer frei
# wählbaren Anzahl "Richter"-Spuren, jede mit einer eigenen, frei sortierbaren
# Abfolge aus Prüfungsblöcken und Pausen. Ein Prüfungsblock deckt alle Teilnehmer einer
# Art/Leistungsklasse(/Disziplin bei ED) ab; wie viele das sind (und damit wie lange der
# Block insgesamt dauert) ergibt sich erst bei der Berechnung (berechne_zeitplan*) aus den
# aktuell erfassten Teilnehmern - der Eintrag selbst speichert nur die Dauer PRO Teilnehmer.

#: Startzeit, Mindestabstand, Standard-Prüfungsdauer und die Wahl „Dieselbe Disziplin nicht gleichzeitig“.
_FELDER_DES_ZEITPLANS = ("zeitplan_start", "dk_mindestabstand", "zeitplan_standard_dauer", "zeitplan_disziplin_einzeln")

def zeitplan_stand(conn: sqlite3.Connection) -> dict:
    """Alles, was der Zeitplan speichert, unverändert wie in der Datei: Richter, Einträge und die Felder der
    Veranstaltung aus _FELDER_DES_ZEITPLANS. Dazu unter "starts" die teilnehmenden Starts, aus denen sich Belegung und
    Zeiten der Blöcke ergeben. Grundlage für „Rückgängig“ (zeitplan_stand_herstellen)."""
    zeilen = conn.execute(f"SELECT {', '.join(_FELDER_DES_ZEITPLANS)} FROM veranstaltung WHERE id = 1").fetchall()
    return {
        "richter": [dict(z) for z in conn.execute("SELECT * FROM zeitplan_richter ORDER BY id").fetchall()],
        "eintraege": [dict(z) for z in conn.execute("SELECT * FROM zeitplan_eintrag ORDER BY id").fetchall()],
        **{feld: zeilen[0][feld] if zeilen else None for feld in _FELDER_DES_ZEITPLANS},
        "starts": sorted((t["id"], t["art"], t["stufe"], t["disziplin"] or "", t["startnummer"] or 0)
                         for t in list_teilnehmer(conn, nur_teilnehmende=True)),
    }

def zeitplan_stand_herstellen(conn: sqlite3.Connection, vorher: dict, nachher: dict) -> bool:
    """Stellt den Zeitplan `vorher` (zeitplan_stand) wieder her, mit denselben IDs und in einer Transaktion - aber
    nur, solange in der Datei noch genau `nachher` steht. Sonst ist der Plan inzwischen anderswo geändert worden
    (zweites Fenster, Demo) oder die Starts sind andere, und der alte Plan hätte andere Zeiten als damals: Dann
    bleibt alles, wie es ist, und das Ergebnis ist False. Von der Veranstaltung werden nur die Felder des
    Zeitplans geschrieben, Teilnehmer nie."""
    vorhandene = {zeile["id"] for zeile in vorher["richter"]}
    if isinstance(conn, _PostgresConnection) or all(e["richter_id"] in vorhandene for e in vorher["eintraege"]):
        return _stand_herstellen(conn, vorher, nachher)
    # Einträge ohne Richter (fremde oder beschädigte Datei): Die Fremdschlüssel ließen sie nicht wieder hinein.
    # Umschalten lässt sich die Prüfung nur außerhalb einer Transaktion.
    an = conn.execute("PRAGMA foreign_keys").fetchall()[0][0]
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        return _stand_herstellen(conn, vorher, nachher)
    finally:
        conn.execute(f"PRAGMA foreign_keys = {int(an)}")

@_mit_rollback
def _stand_herstellen(conn: sqlite3.Connection, vorher: dict, nachher: dict) -> bool:
    # Zuerst eine Schreibanweisung ohne Wirkung: Sie holt die Schreibsperre, zwischen Vergleich und Schreiben kommt
    # dann keine zweite Verbindung mehr dazwischen.
    conn.execute("UPDATE zeitplan_richter SET reihenfolge = reihenfolge WHERE id = -1")
    if zeitplan_stand(conn) != nachher:
        conn.rollback()
        return False
    for tabelle, liste in (("zeitplan_eintrag", "eintraege"), ("zeitplan_richter", "richter")):
        behalten = {zeile["id"] for zeile in vorher[liste]}
        for zeile in nachher[liste]:
            if zeile["id"] not in behalten:
                conn.execute(f"DELETE FROM {tabelle} WHERE id = ?", (zeile["id"],))
    postgres = isinstance(conn, _PostgresConnection)
    for tabelle, liste in (("zeitplan_richter", "richter"), ("zeitplan_eintrag", "eintraege")):
        vorhanden = {zeile["id"]: zeile for zeile in nachher[liste]}
        for zeile in vorher[liste]:
            if vorhanden.get(zeile["id"]) == zeile:
                continue
            spalten = _spalten_fuer_einfuegen(postgres, tabelle, zeile)  # nur bekannte Spaltennamen (D-1)
            if zeile["id"] in vorhanden:
                spalten.remove("id")
                conn.execute(f"UPDATE {tabelle} SET {', '.join(f'{s} = ?' for s in spalten)} WHERE id = ?",
                             [zeile[s] for s in spalten] + [zeile["id"]])
            else:  # wie teilnehmer_wiederherstellen: PostgreSQL vergibt die ID sonst selbst
                conn.execute(
                    f"INSERT INTO {tabelle} ({_spaltenliste(postgres, spalten)})"
                    f"{' OVERRIDING SYSTEM VALUE' if postgres else ''} VALUES ({', '.join('?' for _ in spalten)})",
                    [zeile[s] for s in spalten])
    conn.execute(
        f"UPDATE veranstaltung SET {', '.join(f'{feld} = ?' for feld in _FELDER_DES_ZEITPLANS)} WHERE id = 1",
        [vorher[feld] for feld in _FELDER_DES_ZEITPLANS])
    conn.commit()
    return True

def _richtername_vergleich(name: str | None) -> str:
    return "".join(unicodedata.normalize("NFC", str(name or "")).split()).casefold()

def gleiche_richternamen(namen: list[str | None]) -> list[str]:
    """Namen, die mehr als einmal vorkommen, je einmal in der Schreibweise des ersten (Marco 24.12.2026: Hinweis,
    keine Sperre). Groß-/Kleinschreibung und Leerzeichen sind kein Unterschied, leere Felder zählen nicht."""
    erste: dict[str, str] = {}
    doppelt: dict[str, str] = {}
    for name in namen:
        schluessel = _richtername_vergleich(name)
        if schluessel and schluessel in erste:
            doppelt[schluessel] = erste[schluessel]
        erste.setdefault(schluessel, str(name or "").strip())
    return list(doppelt.values())

def gleiche_richter_satz(namen: list[str | None]) -> str:
    """Der Hinweis dazu für Zeitplan und Veranstaltungsdaten, sonst ""."""
    doppelt = gleiche_richternamen(namen)
    return f"Mehrere Richter haben denselben Namen: {', '.join(f'„{name}“' for name in doppelt)}." if doppelt else ""

def list_zeitplan_richter(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT * FROM zeitplan_richter ORDER BY reihenfolge").fetchall()
    return [dict(r) for r in rows]

@_mit_rollback
def add_zeitplan_richter(conn: sqlite3.Connection, name: str | None = None) -> int:
    """Legt einen neuen Richter (Zeitplan-Spur) an und hängt ihn ans Ende an.
    Ohne Namen wird automatisch 'Richter N' vergeben (frei umbenennbar), mit der nächsten freien Nummer: Nach
    einem Löschen hießen sonst zwei „Richter 2“."""
    vorhandene = list_zeitplan_richter(conn)
    naechste_reihenfolge = len(vorhandene)
    if not name:
        belegt = {_richtername_vergleich(r["name"]) for r in vorhandene}
        nummer = naechste_reihenfolge + 1
        while _richtername_vergleich(f"Richter {nummer}") in belegt:
            nummer += 1
        name = f"Richter {nummer}"
    cur = conn.execute(
        "INSERT INTO zeitplan_richter (name, reihenfolge) VALUES (?, ?)",
        (name, naechste_reihenfolge),
    )
    conn.commit()
    return cur.lastrowid

def zeitplan_richter_aus_veranstaltung_anlegen(conn: sqlite3.Connection) -> int:
    """UX-Test 02.10.2026, U8: Legt für die in den Veranstaltungsdaten eingetragenen
    Richter 1-5 je eine Zeitplan-Spur mit ihrem Namen an - aber nur, solange der Zeitplan
    noch gar keine Richter hat (ein bestehender Zeitplan wird nie verändert). Liefert die
    Anzahl der angelegten Richter."""
    if list_zeitplan_richter(conn):
        return 0
    veranstaltung = get_veranstaltung(conn) or {}
    namen = [
        (veranstaltung.get(f"wertungsrichter_{nummer}") or "").strip() for nummer in range(1, 6)
    ]
    namen = [name for name in namen if name]
    for name in namen:
        add_zeitplan_richter(conn, name)
    return len(namen)

@_mit_rollback
def umbenennen_zeitplan_richter(conn: sqlite3.Connection, richter_id: int, name: str) -> None:
    conn.execute("UPDATE zeitplan_richter SET name = ? WHERE id = ?", (name, richter_id))
    conn.commit()

@_mit_rollback
def loesche_zeitplan_richter(conn: sqlite3.Connection, richter_id: int) -> None:
    """Löscht einen Richter samt aller seiner Zeitplan-Einträge (ON DELETE CASCADE)
    und rückt die reihenfolge der verbliebenen Richter lückenlos nach."""
    conn.execute("DELETE FROM zeitplan_richter WHERE id = ?", (richter_id,))
    for neue_position, richter in enumerate(list_zeitplan_richter(conn)):
        conn.execute(
            "UPDATE zeitplan_richter SET reihenfolge = ? WHERE id = ?",
            (neue_position, richter["id"]),
        )
    conn.commit()

@_mit_rollback
def verschiebe_zeitplan_richter(conn: sqlite3.Connection, richter_id: int, richtung: int) -> None:
    """Vertauscht die Reihenfolge mit dem Nachbarn (richtung: -1 = nach vorn, +1 = nach
    hinten). Am Rand (kein Nachbar in die Richtung) passiert nichts."""
    richter_liste = list_zeitplan_richter(conn)
    index = next((i for i, r in enumerate(richter_liste) if r["id"] == richter_id), None)
    if index is None:
        return
    ziel_index = index + richtung
    if not (0 <= ziel_index < len(richter_liste)):
        return
    a, b = richter_liste[index], richter_liste[ziel_index]
    conn.execute("UPDATE zeitplan_richter SET reihenfolge = ? WHERE id = ?", (b["reihenfolge"], a["id"]))
    conn.execute("UPDATE zeitplan_richter SET reihenfolge = ? WHERE id = ?", (a["reihenfolge"], b["id"]))
    conn.commit()

def list_zeitplan_eintraege(conn: sqlite3.Connection, richter_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM zeitplan_eintrag WHERE richter_id = ? ORDER BY reihenfolge",
        (richter_id,),
    ).fetchall()
    return [dict(r) for r in rows]

@_mit_rollback
def add_zeitplan_pruefungsblock(
    conn: sqlite3.Connection, richter_id: int, art: str, stufe: int, disziplin: str, dauer_minuten: int,
) -> int:
    """Fügt einen Prüfungsblock ans Ende der Spur des Richters an. `dauer_minuten` ist die
    Dauer PRO Teilnehmer in diesem Block (die Gesamtdauer ergibt sich erst zur Laufzeit aus
    der aktuellen Teilnehmerzahl, siehe berechne_zeitplan_bloecke)."""
    naechste_reihenfolge = len(list_zeitplan_eintraege(conn, richter_id))
    cur = conn.execute(
        """
        INSERT INTO zeitplan_eintrag (richter_id, reihenfolge, typ, art, stufe, disziplin, dauer_minuten)
        VALUES (?, ?, 'pruefung', ?, ?, ?, ?)
        """,
        (richter_id, naechste_reihenfolge, art, stufe, disziplin, dauer_minuten),
    )
    conn.commit()
    return cur.lastrowid

@_mit_rollback
def add_zeitplan_pause(
    conn: sqlite3.Connection, richter_id: int, dauer_minuten: int, bezeichnung: str | None = None,
    nach_eintrag_id: int | None = None,
) -> int:
    """Fügt eine Pause in die Spur des Richters ein - ans Ende oder (UX-Test 02.10.2026,
    U9) direkt nach dem Eintrag `nach_eintrag_id` (z. B. dem in der Liste markierten Block). Unterbricht eine feste
    Pause den Block, kommt die neue nach dem ganzen Block."""
    eintraege = next((s["bloecke"] for s in berechne_zeitplan_bloecke(conn) if s["richter_id"] == richter_id), [])
    position = len(eintraege)
    if nach_eintrag_id is not None:
        position = next((i + 1 for i, e in enumerate(eintraege) if e["id"] == nach_eintrag_id), position)
        while position < len(eintraege) and eintraege[position]["unterbricht"] is not None:
            position += 1
    pause_id = _pause_an_position_einfuegen(conn, richter_id, position, dauer_minuten, bezeichnung)
    conn.commit()
    return pause_id

def _pause_an_position_einfuegen(conn, richter_id: int, position: int, dauer_minuten: int, bezeichnung: str | None,
                                 fest_um: str | None = None) -> int:
    """Schiebt die Einträge ab `position` um eins nach hinten und fügt dort eine Pause ein
    (ohne commit - siehe Aufrufer). `fest_um` siehe _pausen_beginn; eine feste Pause unterbricht den Block davor
    (_unterbrechungen)."""
    for eintrag in list_zeitplan_eintraege(conn, richter_id)[position:][::-1]:
        conn.execute(
            "UPDATE zeitplan_eintrag SET reihenfolge = ? WHERE id = ?", (eintrag["reihenfolge"] + 1, eintrag["id"])
        )
    cur = conn.execute(
        """
        INSERT INTO zeitplan_eintrag (richter_id, reihenfolge, typ, dauer_minuten, bezeichnung, fest_um, teilt_block)
        VALUES (?, ?, 'pause', ?, ?, ?, ?)
        """,
        (richter_id, position, dauer_minuten, bezeichnung, fest_um, None if fest_um is None else 1),
    )
    return cur.lastrowid

#: R-B20 (Marco 05.11.2026): Ein Block, der weniger als so viele Minuten vor einer festen Pause
#: begonnen hätte, rückt hinter die Pause (Lücke davor). Ein länger laufender wird unterbrochen (Marco 25.12.2026),
#: aber nur, wenn vor und nach der Pause mindestens so viele Minuten geprüft werden.
FESTE_PAUSE_SCHWELLE_MINUTEN = 15

def _teams_vor_unterbrechung(minuten: float, dauer: int, teams: int, schon_pause: bool = False) -> int | None:
    """Wie viele der nächsten `teams` Teams noch vor einer festen Pause drankommen, die in `minuten` beginnen soll: die
    erste Grenze zwischen zwei Teams zu dieser Zeit oder danach. None, wenn der Block nicht unterbrochen wird.
    `schon_pause`: Er ist gerade schon unterbrochen, eine weitere fällige Pause schließt direkt an."""
    if schon_pause and minuten <= 0:
        davor = 0
    else:
        davor = math.ceil(max(minuten, FESTE_PAUSE_SCHWELLE_MINUTEN) / dauer)
    return davor if (teams - davor) * dauer >= FESTE_PAUSE_SCHWELLE_MINUTEN else None

def _unterbrechungen(eintraege: list[dict], stelle: int, beginn: datetime.datetime,
                     anzahl: int) -> list[tuple[int, int, datetime.datetime]]:
    """Feste Pausen, die den Prüfungsblock an `stelle` unterbrechen (Marco 25.12.2026): (Zahl der Teams davor, Stelle
    der Pause in `eintraege`, ihr Beginn). In Frage kommen die Pausen direkt hinter dem Block, bis zur nächsten
    Prüfung. Gespeichert bleibt immer ein Block: So behalten Startreihenfolge, „Offene Starts“, Verschieben und
    Rückgängig ihren Sinn, und eine ältere Programmversion zeigt die Pause einfach danach. Pausen ohne `teilt_block`
    (vor dieser Regel eingefügt) unterbrechen nie."""
    ergebnis: list[tuple[int, int, datetime.datetime]] = []
    zeit, teams, dauer = beginn, 0, eintraege[stelle]["dauer_minuten"]
    for i in range(stelle + 1, len(eintraege)):
        pause = eintraege[i]
        if pause["typ"] != "pause":
            break
        fest = feste_pausenzeit(pause) if pause.get("teilt_block") == 1 else None
        if fest is None:
            continue
        uhrzeit = datetime.datetime.strptime(fest, "%H:%M")
        wunsch = beginn.replace(hour=uhrzeit.hour, minute=uhrzeit.minute, second=0)
        if wunsch <= beginn:
            continue
        davor = _teams_vor_unterbrechung((wunsch - zeit).total_seconds() / 60, dauer, anzahl - teams, bool(ergebnis))
        if davor is None:
            continue
        teams += davor
        zeit += datetime.timedelta(minutes=davor * dauer)
        ergebnis.append((teams, i, zeit))
        zeit += datetime.timedelta(minutes=pause["dauer_minuten"])
    return ergebnis

def _pausen_position(bloecke: list[dict], zeitpunkt: datetime.datetime, fest: bool) -> int | None:
    """Stelle in den Blöcken eines Richters, an die eine Pause um `zeitpunkt` gehört; None, wenn sein Plan dann
    schon zu Ende ist. Eine Pause, die einen Block unterbricht, steht direkt hinter ihm. Regeln siehe
    add_zeitplan_pause_bei_allen."""
    position = next(
        (i for i, block in enumerate(bloecke) if block["start"].time() >= zeitpunkt.time()), len(bloecke)
    )
    # Nicht der letzte Eintrag: Er kann eine Pause mitten im Block davor sein.
    if position == len(bloecke) and (not bloecke or max(b["ende"] for b in bloecke).time() <= zeitpunkt.time()):
        return None
    if fest:
        stelle = next((i for i in range(position - 1, -1, -1) if not bloecke[i].get("unterbricht")), None)
        laufend = bloecke[stelle] if stelle is not None else None
        if (laufend is not None and laufend["typ"] == "pruefung" and laufend["ende"].time() > zeitpunkt.time()
                and zeitpunkt - laufend["start"].replace(year=1900, month=1, day=1)
                < datetime.timedelta(minutes=FESTE_PAUSE_SCHWELLE_MINUTEN)):
            position = stelle  # kurz vorher begonnen: der Block rückt hinter die Pause
    return position

def pausen_vorschau(conn: sqlite3.Connection, uhrzeit: str, fest: bool = False, ohne_richter: Collection[int] = (),
                    spuren: list[dict] | None = None) -> list[dict]:
    """Was add_zeitplan_pause_bei_allen täte, ohne etwas zu ändern (UX-Test 12/2026): je Richter "richter_id",
    "richter_name", "position" im Plan, "beginn" ("HH:MM"), beides None ohne Pause, "davor" (der Block, der bis zum
    Beginn läuft, oder None), "unterbricht" (der Block, den sie zwischen zwei Teams unterbricht, oder None) und
    "planende" ("HH:MM", None ohne Einträge). `spuren`: ein anderer Plan als der gespeicherte, siehe
    verteilung_vorschau."""
    zeitpunkt = datetime.datetime.strptime(uhrzeit.strip(), "%H:%M")
    beginn_plan = _zeitplan_startzeit(get_veranstaltung(conn))
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    ergebnis = []
    for spur in berechne_zeitplan_bloecke(conn) if spuren is None else spuren:
        if spur["richter_id"] in ohne_richter:
            continue
        bloecke = spur["bloecke"]
        position = _pausen_position(bloecke, zeitpunkt, fest)
        beginn = davor = unterbricht = None
        if position is not None:
            # Gerechnet wird der Plan mit der Pause; ihre Dauer ändert ihren eigenen Beginn nicht.
            plan = [*bloecke[:position], _neue_pause(uhrzeit, 1, fest), *bloecke[position:]]
            pause = _spur_bloecke(plan, alle_teilnehmer, beginn_plan)[position]
            beginn = pause["start"]
            unterbricht = pause["unterbricht"]
            davor = None if unterbricht else letzter_block_vor(bloecke[:position])
        ergebnis.append({
            "richter_id": spur["richter_id"], "richter_name": spur["richter_name"], "position": position,
            "beginn": beginn and beginn.strftime("%H:%M"), "davor": davor, "unterbricht": unterbricht,
            "planende": max(b["ende"] for b in bloecke).strftime("%H:%M") if bloecke else None,
        })
    return ergebnis

def letzter_block_vor(bloecke: list[dict]) -> dict | None:
    """Der Block oder die Pause, die unter diesen (berechneten) Einträgen zuletzt endet; ohne Dauer zählt keiner. Der
    letzte Eintrag allein genügt nicht: Eine Pause kann mitten in dem Block davor liegen."""
    return max((b for b in reversed(bloecke) if b["ende"] > b["start"]), key=lambda b: b["ende"], default=None)

def _neue_pause(uhrzeit: str, dauer_minuten: int, fest: bool) -> dict:
    """Eine Pause um `uhrzeit`, wie _pause_an_position_einfuegen sie anlegt, für Pläne im Speicher."""
    zeitpunkt = datetime.datetime.strptime(uhrzeit.strip(), "%H:%M")
    return {"typ": "pause", "art": None, "stufe": None, "disziplin": None, "startversatz": 0,
            "dauer_minuten": dauer_minuten, "bezeichnung": None,
            "fest_um": zeitpunkt.strftime("%H:%M") if fest else None, "teilt_block": 1 if fest else None}

def pausen_zur_uhrzeit(conn: sqlite3.Connection, uhrzeit: str, fest: bool = False) -> list[dict]:
    """Pausen, neben denen eine neue Pause bei allen Richtern um `uhrzeit` landete oder die schon fest zu dieser
    Uhrzeit vorgesehen sind (UX-Test 12/2026: ein zweites Mal eingefügt standen zwei Mittagspausen hintereinander),
    höchstens eine je Richter, mit "richter_name". Wartezeiten aus dem Verteilen zählen nicht."""
    zeitpunkt = datetime.datetime.strptime(uhrzeit.strip(), "%H:%M")
    ergebnis = []
    for spur in berechne_zeitplan_bloecke(conn):
        bloecke = spur["bloecke"]
        position = _pausen_position(bloecke, zeitpunkt, fest)
        if position is None:
            continue
        nachbarn = bloecke[max(position - 1, 0):position + 1]
        for block in bloecke:
            if (block["typ"] == "pause" and block["bezeichnung"] not in (WARTEZEIT_BEZEICHNUNG, WARTEZEIT_BEZEICHNUNG_ED)
                    and (block in nachbarn or feste_pausenzeit(block) == zeitpunkt.strftime("%H:%M"))):
                ergebnis.append({**block, "richter_name": spur["richter_name"]})
                break
    return ergebnis

@_mit_rollback
def aendere_feste_pause(conn: sqlite3.Connection, eintrag_id: int, uhrzeit: str, dauer_minuten: int,
                        bezeichnung: str | None) -> str | None:
    """Gibt einer Pause eine feste Uhrzeit bzw. eine andere (Marco 24.12.2026). Sie kommt an die Stelle, an die sie beim
    Anlegen um `uhrzeit` (HH:MM) käme, nur bei diesem Richter. Liefert ihren tatsächlichen Beginn "HH:MM"; None,
    wenn dann keine Prüfung mehr im Plan steht: Die Pause behält ihre Uhrzeit und Stelle, wie es beim Anlegen
    keine gäbe. Dauer und Bezeichnung gelten in jedem Fall."""
    zeitpunkt = datetime.datetime.strptime(uhrzeit.strip(), "%H:%M")
    conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = ?, bezeichnung = ? WHERE id = ?",
                 (dauer_minuten, bezeichnung, eintrag_id))
    spur = next(s for s in berechne_zeitplan_bloecke(conn, ohne_eintrag_id=eintrag_id)
                if s["richter_id"] == zeitplan_eintrag(conn, eintrag_id)["richter_id"])
    position = _pausen_position(spur["bloecke"], zeitpunkt, True)
    if position is None:
        conn.commit()
        return None
    ids = [block["id"] for block in spur["bloecke"]]
    ids.insert(position, eintrag_id)
    for reihenfolge, block_id in enumerate(ids):
        conn.execute("UPDATE zeitplan_eintrag SET reihenfolge = ? WHERE id = ?", (reihenfolge, block_id))
    conn.execute("UPDATE zeitplan_eintrag SET fest_um = ?, teilt_block = 1 WHERE id = ?",
                 (zeitpunkt.strftime("%H:%M"), eintrag_id))
    conn.commit()
    return next(block["start"].strftime("%H:%M") for s in berechne_zeitplan_bloecke(conn) for block in s["bloecke"]
                if block["id"] == eintrag_id)

@_mit_rollback
def loese_feste_pause(conn: sqlite3.Connection, eintrag_id: int, dauer_minuten: int, bezeichnung: str | None) -> None:
    """Nimmt einer Pause die feste Uhrzeit (Marco 24.12.2026): Sie bleibt an ihrer Stelle und folgt wieder direkt auf
    den Block davor. Dauer und Bezeichnung gelten zugleich."""
    conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = ?, bezeichnung = ?, fest_um = NULL, teilt_block = NULL "
                 "WHERE id = ?", (dauer_minuten, bezeichnung, eintrag_id))
    conn.commit()

def add_zeitplan_pause_bei_allen(
    conn: sqlite3.Connection, uhrzeit: str, dauer_minuten: int, bezeichnung: str | None = None,
    fest: bool = False, ohne_richter: Collection[int] = (),
) -> list[tuple[str | None, str | None]]:
    """UX-Test 02.10.2026, U9 (Marco öffnet damit bewusst die Entscheidung vom 14.09.):
    gleiche Pause bei allen Richtern. Je Spur wird sie vor dem ersten Eintrag eingefügt,
    der um `uhrzeit` (HH:MM) oder später beginnt - ohne `fest` wird ein gerade laufender Block also
    nicht geteilt. Alles in einer Transaktion.

    Liefert je Richter (Name, tatsächliche Startzeit "HH:MM") - UX-Nachtest 03.10.2026, N3:
    beginnt die Pause später (laufender Block), soll die Meldung das ehrlich sagen.
    UX-Test 03.11.2026, X1 (Marcos Entscheidung, ersetzt N3 „Pause ans Ende“): Ist ein Richter
    vor der Wunschzeit schon fertig (oder hat keinen Plan), bekommt er KEINE Pause - sie stand
    sonst als sinnlose letzte Zeile im Aushang. Für ihn steht (Name, None) in der Liste. `ohne_richter` bleiben
    ganz außen vor.

    R-B20 (Marco 05.11.2026): Mit `fest` beginnt die Pause genau um `uhrzeit` (fest_um). Ein
    Prüfungsblock, der zu dieser Zeit erst weniger als FESTE_PAUSE_SCHWELLE_MINUTEN läuft, rückt
    als Ganzes hinter die Pause - davor bleibt eine Lücke. Ein länger laufender Block wird an der nächsten Grenze
    zwischen zwei Teams unterbrochen (Marco 25.12.2026, siehe _unterbrechungen); bliebe danach weniger als die
    Schwelle übrig, folgt die Pause nach ihm."""
    zeitpunkt = datetime.datetime.strptime(uhrzeit.strip(), "%H:%M")
    try:
        eingefuegt = []  # (Name, Eintrags-ID oder None = weggelassen)
        for v in pausen_vorschau(conn, uhrzeit, fest, ohne_richter):
            eingefuegt.append((v["richter_name"], None if v["position"] is None else _pause_an_position_einfuegen(
                conn, v["richter_id"], v["position"], dauer_minuten, bezeichnung,
                zeitpunkt.strftime("%H:%M") if fest else None)))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    startzeiten = {
        block["id"]: block["start"].strftime("%H:%M")
        for spur in berechne_zeitplan_bloecke(conn) for block in spur["bloecke"]
    }
    return [(name, startzeiten.get(eintrag_id) if eintrag_id is not None else None)
            for name, eintrag_id in eingefuegt]

def zeitplan_eintrag(conn: sqlite3.Connection, eintrag_id: int) -> dict | None:
    """Ein einzelner Zeitplan-Eintrag (Prüfungsblock oder Pause) oder None - z. B. zum
    Bearbeiten, ohne den ganzen Blockplan zu berechnen (OFFEN.md B4, 19.10.2026)."""
    rows = conn.execute("SELECT * FROM zeitplan_eintrag WHERE id = ?", (eintrag_id,)).fetchall()
    return dict(rows[0]) if rows else None

@_mit_rollback
def aktualisiere_zeitplan_eintrag(
    conn: sqlite3.Connection, eintrag_id: int, dauer_minuten: int | None = None, bezeichnung: str | None = None,
) -> None:
    """Ändert Dauer und/oder Bezeichnung eines bestehenden Eintrags (Prüfungsblock oder
    Pause) nachträglich - z. B. um die je Block frei überschreibbare Dauer anzupassen."""
    if dauer_minuten is not None:
        conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = ? WHERE id = ?", (dauer_minuten, eintrag_id))
    if bezeichnung is not None:
        conn.execute("UPDATE zeitplan_eintrag SET bezeichnung = ? WHERE id = ?", (bezeichnung, eintrag_id))
    conn.commit()

@_mit_rollback
def loesche_zeitplan_eintrag(conn: sqlite3.Connection, eintrag_id: int) -> None:
    row = conn.execute("SELECT richter_id FROM zeitplan_eintrag WHERE id = ?", (eintrag_id,)).fetchone()
    if row is None:
        return
    richter_id = row["richter_id"]
    conn.execute("DELETE FROM zeitplan_eintrag WHERE id = ?", (eintrag_id,))
    for neue_position, eintrag in enumerate(list_zeitplan_eintraege(conn, richter_id)):
        conn.execute(
            "UPDATE zeitplan_eintrag SET reihenfolge = ? WHERE id = ?",
            (neue_position, eintrag["id"]),
        )
    conn.commit()

def _feste_pausen_einordnen(conn: sqlite3.Connection, spur: list[dict], ausser: Collection[int]) -> list[dict]:
    """Stellt nach „Hoch“/„Runter“ eines Blocks die festen Pausen, die Blöcke unterbrechen dürfen (`teilt_block`), wieder
    an die Stelle, an die sie beim Anlegen kämen, wenn sie dadurch nicht später beginnen. Sonst risse schon ein Schritt
    die Mittagspause mit. `ausser`: die Pausen, über die der Block gerade rückt; das ist gewollt."""
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    beginn_plan = _zeitplan_startzeit(get_veranstaltung(conn))
    for pause in [e for e in spur if e["typ"] == "pause" and e["teilt_block"] == 1 and e["id"] not in ausser]:
        fest = feste_pausenzeit(pause)
        rest = [e for e in spur if e["id"] != pause["id"]]
        stelle = fest and _pausen_position(_spur_bloecke(rest, alle_teilnehmer, beginn_plan),
                                           datetime.datetime.strptime(fest, "%H:%M"), True)
        if stelle is None:
            continue
        neu = [*rest[:stelle], pause, *rest[stelle:]]
        beginn, bisher = (next(b["start"] for b in _spur_bloecke(plan, alle_teilnehmer, beginn_plan)
                               if b["id"] == pause["id"]) for plan in (neu, spur))
        if beginn <= bisher:
            spur = neu
    return spur

@_mit_rollback
def verschiebe_zeitplan_eintrag(conn: sqlite3.Connection, eintrag_id: int, richtung: int) -> None:
    """Vertauscht die Reihenfolge mit dem Nachbarn innerhalb derselben Richter-Spur
    (richtung: -1 = nach vorn, +1 = nach hinten). Ein Block und die Pausen, die ihn gerade unterbrechen (Marco
    25.12.2026), wandern zusammen. Eine feste Pause selbst rückt vor den Block bzw. dahinter, bleibt dann, wo man sie
    hinlegt, und unterbricht keinen mehr (`teilt_block` leer). Rückt ein Block, halten die übrigen festen Pausen ihre
    Uhrzeit (_feste_pausen_einordnen)."""
    eintrag = zeitplan_eintrag(conn, eintrag_id)
    if eintrag is None:
        return
    bloecke = next((s["bloecke"] for s in berechne_zeitplan_bloecke(conn) if s["richter_id"] == eintrag["richter_id"]),
                   [])
    gruppen: list[list[dict]] = []  # wie angezeigt: Block samt seinen Pausen, sonst jeder Eintrag für sich
    for block in bloecke:
        if block["unterbricht"] is None:
            gruppen.append([block])
        else:
            next(g for g in gruppen if g[0] is block["unterbricht"]).append(block)
    index = next((i for i, g in enumerate(gruppen) if any(b["id"] == eintrag_id for b in g)), None)
    if index is None:
        return
    getauscht = None
    if gruppen[index][0]["id"] != eintrag_id:
        pause = next(b for b in gruppen[index] if b["id"] == eintrag_id)
        gruppen[index].remove(pause)
        gruppen.insert(index + (richtung > 0), [pause])
    elif 0 <= index + richtung < len(gruppen):
        getauscht = gruppen[index + richtung][0]
        gruppen[index], gruppen[index + richtung] = gruppen[index + richtung], gruppen[index]
    else:
        return
    neu = [b for g in gruppen for b in g]
    if eintrag["typ"] == "pruefung":
        # Die übersprungene Pause und die, die direkt an ihr hängen: Eine davon sonst zurückgestellt, käme der Block
        # nie an beiden vorbei.
        ausser = set()
        stelle = next(i for i, b in enumerate(neu) if b["id"] == getauscht["id"])
        while 0 <= stelle < len(neu) and neu[stelle]["typ"] == "pause":
            ausser.add(neu[stelle]["id"])
            stelle -= richtung
        neu = _feste_pausen_einordnen(conn, neu, ausser)
    else:
        conn.execute("UPDATE zeitplan_eintrag SET teilt_block = NULL WHERE id = ?", (eintrag_id,))
    # Die Zahlen bleiben dieselben, nur anders verteilt (fremde Dateien zählen womöglich mit Lücken).
    for reihenfolge, block in zip([b["reihenfolge"] for b in bloecke], neu):
        if block["reihenfolge"] != reihenfolge:
            conn.execute("UPDATE zeitplan_eintrag SET reihenfolge = ? WHERE id = ?", (reihenfolge, block["id"]))
    conn.commit()

@_mit_rollback
def verschiebe_zeitplan_eintrag_zu_richter(conn: sqlite3.Connection, eintrag_id: int, richter_id: int,
                                           vor_eintrag_id: int | None = None, nach_uhrzeit: bool = False) -> str | None:
    """Gibt einen Prüfungsblock oder eine Pause einem anderen Richter (Marco 24.12.2026): vor `vor_eintrag_id` bzw.
    ans Ende (None), mit `nach_uhrzeit` wie in `_spur_nach_umzug`. Alle übrigen Einträge behalten
    ihre Reihenfolge (nur eine feste Pause wechselt mit `nach_uhrzeit` die Stelle: nach vorn, wenn sie sonst später
    begänne, nach hinten, wenn vor ihr eine Lücke entstünde), beide Spalten sind danach lückenlos gezählt.
    Liefert den neuen Beginn "HH:MM"; None, wenn der Eintrag, der Zielrichter oder der Eintrag an der Zielstelle nicht mehr da ist oder der Eintrag schon bei diesem Richter steht (zweites
    Programmfenster): Dann bleibt alles, wie es ist."""
    conn.execute("UPDATE zeitplan_richter SET reihenfolge = reihenfolge WHERE id = -1")  # siehe _stand_herstellen
    spuren = {r["id"]: list_zeitplan_eintraege(conn, r["id"]) for r in list_zeitplan_richter(conn)}
    quelle = next((rid for rid, spur in spuren.items() if any(e["id"] == eintrag_id for e in spur)), None)
    ziel = spuren.get(richter_id)
    if quelle is None or ziel is None or quelle == richter_id or (
            vor_eintrag_id is not None and all(e["id"] != vor_eintrag_id for e in ziel)):
        conn.rollback()
        return None
    ids_quelle = [e["id"] for e in spuren[quelle] if e["id"] != eintrag_id]
    if nach_uhrzeit:
        nachher = {**spuren, richter_id: _spur_nach_umzug(conn, spuren, eintrag_id, quelle, richter_id)}
        ids = [e["id"] for e in nachher[richter_id]]
        ids_quelle = [e["id"] for e in _luecke_vor_fester_pause_fuellen(conn, nachher, eintrag_id, quelle)]
    else:
        ids = [e["id"] for e in ziel]
        ids.insert(next((i for i, e in enumerate(ziel) if e["id"] == vor_eintrag_id), len(ziel)), eintrag_id)
    conn.execute("UPDATE zeitplan_eintrag SET richter_id = ? WHERE id = ?", (richter_id, eintrag_id))
    for spur in (ids_quelle, ids):
        for reihenfolge, nummer in enumerate(spur):
            conn.execute("UPDATE zeitplan_eintrag SET reihenfolge = ? WHERE id = ?", (reihenfolge, nummer))
    beginn = next(block["start"].strftime("%H:%M") for s in berechne_zeitplan_bloecke(conn) for block in s["bloecke"]
                  if block["id"] == eintrag_id)
    conn.commit()
    return beginn

def _feste_pausen_halten(spur: list[dict], alle_teilnehmer: list[dict], beginn_plan, bisher: dict) -> list[dict]:
    """Rückt in einer Spur jede feste Pause, die jetzt später begänne als `bisher` (Eintrags-ID -> Beginn), an die
    Stelle, an die sie beim Anlegen käme: vor Blöcke, die erst zu ihrer Uhrzeit oder kurz davor beginnen."""
    pausen = [e for e in spur if e["typ"] == "pause" and feste_pausenzeit(e)]
    for pause in pausen * len(pausen):  # mehrmals: Rückt eine vor, kann das für eine andere Platz schaffen
        def beginn(plan: list[dict], pause_id=pause["id"]) -> datetime.datetime:
            return next(b["start"] for b in _spur_bloecke(plan, alle_teilnehmer, beginn_plan) if b["id"] == pause_id)

        jetzt = beginn(spur)
        if jetzt <= bisher.get(pause["id"], jetzt):
            continue
        rest = [e for e in spur if e["id"] != pause["id"]]
        stelle = _pausen_position(_spur_bloecke(rest, alle_teilnehmer, beginn_plan),
                                  datetime.datetime.strptime(feste_pausenzeit(pause), "%H:%M"), True)
        if stelle is not None:
            neu = rest[:stelle] + [pause] + rest[stelle:]
            if beginn(neu) < jetzt:
                spur = neu
    return spur

def _luecke_vor_fester_pause_fuellen(conn, spuren: dict[int, list[dict]], eintrag_id: int, quelle: int) -> list[dict]:
    """Die Einträge beim Richter `quelle` ohne den weggezogenen. Entsteht dadurch vor einer festen Pause eine Lücke,
    rückt die Pause an die Stelle, an die sie beim Anlegen käme, und die Blöcke dahinter füllen die Lücke: So führt
    „Zu …“ hin und zurück meist wieder zum alten Plan. Alles bleibt, wenn die Pause dadurch später begänne als vor dem Umzug,
    wenn sie danach wieder hinter einer Lücke stünde oder wenn eine neue Überschneidung entstünde; ebenso eine Lücke,
    die vorher schon da und so lang war, dass sie gewollt ist. `spuren`: der Plan nach dem Umzug, `quelle` davor."""
    veranstaltung = get_veranstaltung(conn)
    beginn_plan = _zeitplan_startzeit(veranstaltung)
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    schwelle = datetime.timedelta(minutes=FESTE_PAUSE_SCHWELLE_MINUTEN)

    def beginn_und_luecke(plan: list[dict], pause_id: int) -> tuple[datetime.datetime, datetime.timedelta]:
        ende = beginn_plan
        for block in _spur_bloecke(plan, alle_teilnehmer, beginn_plan):
            if block["id"] == pause_id:  # mitten in einem Block gibt es keine Lücke
                return block["start"], max(block["start"] - ende, datetime.timedelta(0))
            ende = max(ende, block["ende"])
        raise KeyError(pause_id)

    def konflikte(plan: list[dict]) -> set:
        return _konflikt_schluessel(_ueberschneidungen_im_plan(
            {**spuren, quelle: plan}, alle_teilnehmer, beginn_plan, dk_mindestabstand(veranstaltung),
            neue_po_gilt_fuer_veranstaltung(conn)))

    vorher = spuren[quelle]
    spur = [e for e in vorher if e["id"] != eintrag_id]
    for pause in [e for e in spur if e["typ"] == "pause" and feste_pausenzeit(e)]:
        beginn_vorher, bisher = beginn_und_luecke(vorher, pause["id"])
        if bisher >= schwelle or beginn_und_luecke(spur, pause["id"])[1] <= bisher:
            continue
        rest = [e for e in spur if e["id"] != pause["id"]]
        stelle = _pausen_position(_spur_bloecke(rest, alle_teilnehmer, beginn_plan),
                                  datetime.datetime.strptime(feste_pausenzeit(pause), "%H:%M"), True)
        stelle = len(rest) if stelle is None else stelle
        neu = rest[:stelle] + [pause] + rest[stelle:]
        beginn_neu, luecke_neu = beginn_und_luecke(neu, pause["id"])
        if (stelle > spur.index(pause) and beginn_neu <= beginn_vorher and luecke_neu < schwelle
                and konflikte(neu) <= konflikte(spur)):
            spur = neu
    return spur

def _spur_nach_umzug(conn, spuren: dict[int, list[dict]], eintrag_id: int, quelle: int, ziel: int) -> list[dict]:
    """Die Einträge beim Richter `ziel` samt dem umgezogenen, der möglichst um seine bisherige Uhrzeit beginnt; gäbe
    das eine neue Überschneidung, an der zeitlich nächsten Stelle ohne, sonst am Ende. Feste Pausen dort halten dabei
    ihre Uhrzeit, soweit kein Block länger davor läuft (UX-Test 12/2026). Eine umgezogene feste Pause kommt dahin, wo
    sie beim Anlegen stünde."""
    eintrag = next(e for e in spuren[quelle] if e["id"] == eintrag_id)
    andere = spuren[ziel]
    fest = feste_pausenzeit(eintrag) if eintrag["typ"] == "pause" else None
    if fest is not None:
        bloecke = next(s["bloecke"] for s in berechne_zeitplan_bloecke(conn) if s["richter_id"] == ziel)
        stelle = _pausen_position(bloecke, datetime.datetime.strptime(fest, "%H:%M"), True)
        stelle = len(andere) if stelle is None else stelle
        return andere[:stelle] + [eintrag] + andere[stelle:]
    veranstaltung = get_veranstaltung(conn)
    beginn_plan = _zeitplan_startzeit(veranstaltung)
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    def beginn(spur: list[dict]) -> datetime.datetime:
        return next(z["start"] for z in _zeitplan_zeilen(spur, alle_teilnehmer, beginn_plan)
                    if z["eintrag_id"] == eintrag_id)

    def konflikte(plan: dict[int, list[dict]]) -> set:
        return _konflikt_schluessel(_ueberschneidungen_im_plan(
            plan, alle_teilnehmer, beginn_plan, dk_mindestabstand(veranstaltung),
            neue_po_gilt_fuer_veranstaltung(conn)))

    bisher = beginn(spuren[quelle])
    ohne = {**spuren, quelle: [e for e in spuren[quelle] if e["id"] != eintrag_id]}
    schon_da = konflikte(ohne)
    versuche = [andere[:i] + [eintrag] + andere[i:] for i in range(len(andere) + 1)]
    zeiten = {b["id"]: b["start"] for b in _spur_bloecke(andere, alle_teilnehmer, beginn_plan)}
    # Erst mit gehaltenen Pausen; geht das nirgends ohne Überschneidung, dürfen sie rutschen.
    for auswahl in ([_feste_pausen_halten(v, alle_teilnehmer, beginn_plan, zeiten) for v in versuche], versuche):
        for versuch in sorted(auswahl, key=lambda v: abs(beginn(v) - bisher)):
            if konflikte({**ohne, ziel: versuch}) <= schon_da:
                return versuch
    return versuche[-1]

def zeitplan_gruppen(conn: sqlite3.Connection) -> list[dict]:
    """Fasst die aktuell erfassten Teilnehmer zu den Gruppen zusammen, für die je ein
    Prüfungsblock im Zeitplan sinnvoll ist: bei ED eine Gruppe je (Art, Stufe, Disziplin),
    bei DK eine Gruppe je Stufe UND Disziplin (da DK-Teilnehmer nacheinander in allen drei
    Disziplinen geprüft werden, taucht ein DK-Teilnehmer in bis zu drei Gruppen auf)."""
    teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    gruppen: dict[tuple, list] = {}
    for t in teilnehmer:
        if t["art"] == "ED":
            schluessel = (t["art"], t["stufe"], t["disziplin"])
            gruppen.setdefault(schluessel, []).append(t)
        else:
            for disziplin in ALLE_DISZIPLINEN:
                schluessel = (t["art"], t["stufe"], disziplin)
                gruppen.setdefault(schluessel, []).append(t)
    ergebnis = []
    for (art, stufe, disziplin), gruppen_teilnehmer in sorted(gruppen.items()):
        ergebnis.append({
            "art": art,
            "stufe": stufe,
            "disziplin": disziplin,
            "teilnehmer": sorted(
                gruppen_teilnehmer, key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0)
            ),
        })
    return ergebnis

def zeitplan_bloecke_je_pruefung(conn: sqlite3.Connection) -> dict[tuple, list[dict]]:
    """(Art, Stufe, Disziplin) -> die Prüfungsblöcke dafür, bei allen Richtern in Spaltenreihenfolge. Jeder Block
    umfasst alle Teilnehmer seiner Prüfung, geteilte Prüfungen gibt es nicht: Zwei Blöcke für dasselbe heißen für
    jedes Team zwei Startzeiten. Der Dreikampf hat je Disziplin einen eigenen Schlüssel."""
    ergebnis: dict[tuple, list[dict]] = {}
    for richter in list_zeitplan_richter(conn):
        for eintrag in list_zeitplan_eintraege(conn, richter["id"]):
            if eintrag["typ"] == "pruefung":
                ergebnis.setdefault((eintrag["art"], eintrag["stufe"], eintrag["disziplin"]), []).append(
                    {**eintrag, "richter_name": richter["name"]})
    return ergebnis

def zeitplan_gruppen_status(conn: sqlite3.Connection) -> list[dict]:
    """Wie zeitplan_gruppen(), zusätzlich je Gruppe mit "anzahl" (Teilnehmerzahl), "bloecke"
    (siehe zeitplan_bloecke_je_pruefung; mehr als einer = doppelt eingeplant) und
    "eingeplant" (bool), ob für diese Art/Stufe/Disziplin bereits mindestens ein
    Prüfungsblock in irgendeiner Richter-Spur angelegt wurde. Ein einzelner passender
    Block reicht dafür aus, egal bei welchem Richter - er deckt ohnehin automatisch ALLE
    Teilnehmer der Gruppe ab (siehe _teilnehmer_fuer_pruefungseintrag: die Zuteilung
    erfolgt live über Art/Stufe/Disziplin, nicht über eine gespeicherte Teilnehmerliste je
    Block). Grundlage für die Übersicht "Offene Starts" im Zeitplan-Tab (Nutzerwunsch
    21.09.: "ob ich von den benötigten Starts auch schon alles erwischt habe" - beim
    horizontalen Scrollen durch viele Richter-Spalten sonst schwer im Blick zu behalten)."""
    geplant = zeitplan_bloecke_je_pruefung(conn)
    ergebnis = []
    for gruppe in zeitplan_gruppen(conn):
        schluessel = (gruppe["art"], gruppe["stufe"], gruppe["disziplin"])
        ergebnis.append({
            **gruppe,
            "anzahl": len(gruppe["teilnehmer"]),
            "eingeplant": schluessel in geplant,
            "bloecke": geplant.get(schluessel, []),
        })
    return ergebnis

def doppelt_eingeplante_pruefungen(conn: sqlite3.Connection) -> list[dict]:
    """Prüfungen, die in mehr als einem Block stehen - ihre Teams hätten zwei Startzeiten: je Prüfung "bezeichnung"
    („Trümmer LK 1“) und "richter" (Namen, jeder einmal; leer = Richter ohne Namen). Für Hinweise außerhalb des
    Zeitplans; einen unlesbaren Zeitplan vorher mit zeitplan_schaeden ausschließen."""
    return [
        {"bezeichnung": zeitplan_bezeichnung(g["art"], g["stufe"], g["disziplin"]),
         "richter": list(dict.fromkeys(b["richter_name"] or "" for b in g["bloecke"]))}
        for g in zeitplan_gruppen_status(conn) if len(g["bloecke"]) > 1
    ]

class _Starts(list):
    """Die Teilnehmer für „Automatisch verteilen“, das Hunderte Pläne vergleicht: Was dabei für jeden Plan gleich ist,
    wird nur einmal gerechnet. Sonst wie die Liste selbst; sie ändert sich währenddessen nicht."""

    def __init__(self, teilnehmer: list[dict]):
        super().__init__(teilnehmer)
        self._je_pruefung: dict[tuple, list[dict]] = {}
        self._stoert: dict[bool, dict[int, list[tuple[int, bool]]]] = {}
        self._merkmale = [_team_merkmale(t) for t in teilnehmer]
        self.bewertungen: dict[tuple, tuple] = {}  # siehe _plan_bewerten

    def fuer_pruefung(self, art: str, stufe: int, disziplin: str | None) -> list[dict]:
        schluessel = (art, stufe, None if art == "DK" else disziplin)
        if schluessel not in self._je_pruefung:
            self._je_pruefung[schluessel] = _starts_der_pruefung(self, art, stufe, disziplin)
        return self._je_pruefung[schluessel]

    def stoert(self, neue_po: bool) -> dict[int, list[tuple[int, bool]]]:
        """Je Start, welche Starts nicht gleichzeitig laufen dürfen (er selbst in anderen Blöcken gehört dazu), und ob
        dabei auch der Mindestabstand gilt."""
        if neue_po not in self._stoert:
            je_start = self._stoert[neue_po] = {}
            for a in self._merkmale:
                je_start[a[0]] = liste = []
                for b in self._merkmale:
                    if _gleiches_team(a, b, neue_po):
                        liste.append((b[0], True))
                    elif a[2] is not None and a[2] == b[2] and not _gleiche_merkmale(a[1], b[1]):
                        liste.append((b[0], False))
        return self._stoert[neue_po]

    def ueberschneidungen(self, pruefungen: list[dict], mindestabstand: int, neue_po: bool):
        """Was _ueberschneidungen_in_zeilen in diesen Prüfungszeilen fände, als (frühere Zeile, spätere Zeile, stört nur
        der Hundeführer), in beliebiger Folge."""
        je_start: dict[int, list[tuple[datetime.datetime, int, dict]]] = {}
        for nr, zeile in enumerate(pruefungen):
            if zeile["teilnehmer"] is not None:  # leerer Block
                je_start.setdefault(zeile["teilnehmer"]["id"], []).append((zeile["start"], nr, zeile))
        abstand = datetime.timedelta(minutes=mindestabstand)
        stoert = self.stoert(neue_po)
        for start, zeilen in je_start.items():
            for anderer, mit_abstand in stoert[start]:
                for beginn_a, nr_a, a in zeilen if anderer in je_start else ():
                    frei_ab = a["ende"] + abstand if mit_abstand else a["ende"]
                    for beginn_b, nr_b, b in je_start[anderer]:
                        if (beginn_a, nr_a) < (beginn_b, nr_b) and beginn_b < frei_ab:
                            yield a, b, not mit_abstand

def _team_merkmale(t: dict) -> tuple:
    """(Teilnehmer-ID, _hund_merkmale, Hundeführer) für _gleiches_team."""
    return t["id"], _hund_merkmale(t), _hundefuehrer_schluessel(t)

def _starts_der_pruefung(alle_teilnehmer: list[dict], art: str, stufe: int, disziplin: str | None) -> list[dict]:
    gefiltert = [
        t for t in alle_teilnehmer
        if t["art"] == art and t["stufe"] == stufe and (art == "DK" or t["disziplin"] == disziplin)
    ]
    gefiltert.sort(key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0))
    return gefiltert

def _teilnehmer_fuer_pruefungseintrag(alle_teilnehmer: list[dict], eintrag: dict) -> list[dict]:
    """Filtert die zu einem Prüfungsblock-Eintrag passenden Teilnehmer (siehe zeitplan_gruppen
    für die Gruppenlogik) - wird bei jeder Zeitplan-Berechnung neu ausgewertet, damit
    nachträglich hinzugefügte/gelöschte Teilnehmer automatisch berücksichtigt werden."""
    pruefung = eintrag["art"], eintrag["stufe"], eintrag["disziplin"]
    gefiltert = (alle_teilnehmer.fuer_pruefung(*pruefung) if isinstance(alle_teilnehmer, _Starts)
                 else _starts_der_pruefung(alle_teilnehmer, *pruefung))
    # UX-Test 02.10.2026, U2: Startversatz = Rotation (Block beginnt mit dem k-ten Team).
    versatz = (eintrag.get("startversatz") or 0) % len(gefiltert) if gefiltert else 0
    return gefiltert[versatz:] + gefiltert[:versatz]

def _zeitplan_startzeit(veranstaltung: dict | None) -> datetime.datetime:
    start_text = (veranstaltung or {}).get("zeitplan_start") or "09:00"
    try:
        return datetime.datetime.strptime(str(start_text).strip(), "%H:%M")  # str: fremde Datei, siehe zeitplan_schaeden
    except ValueError:
        return datetime.datetime.strptime("09:00", "%H:%M")

#: Längere Dauern gelten als beschädigt (die Rechnung liefe über). Großzügig, weil „Automatisch verteilen“ mit sehr
#: vielen Starts lange Wartezeiten einsetzen kann.
_LAENGSTE_DAUER_MINUTEN = 1_000_000
#: Größere Stellen in der Spalte gelten als beschädigt: Beim Einfügen davor käme die Datenbank über ihre Grenze.
_GROESSTE_REIHENFOLGE = 1_000_000

def zeitplan_start_hinweis(veranstaltung: dict | None) -> str:
    """Satz für Ansicht, Verteilen und PDF, wenn die gespeicherte Startzeit nicht lesbar ist, sonst ""."""
    start = (veranstaltung or {}).get("zeitplan_start")
    return "Die Startzeit ist nicht lesbar, gerechnet wird ab 09:00 Uhr." if start and not _ist_uhrzeit(start) else ""

def zeitplan_schaeden(conn: sqlite3.Connection) -> tuple[list[str], list[str]]:
    """Prüft die gespeicherten Werte des Zeitplans, ohne etwas zu ändern (Marco 24.12.2026): (was sich nicht lesen
    lässt, sodass kein Plan gezeigt werden kann; was sich nicht lesen lässt und durch einen Standard ersetzt wird).
    Beim Öffnen prüft db_verbindung.termin_werte_verletzt nur einen Teil davon."""
    try:
        richter = [dict(z) for z in conn.execute("SELECT * FROM zeitplan_richter ORDER BY reihenfolge").fetchall()]
        eintraege = [dict(z) for z in conn.execute("SELECT * FROM zeitplan_eintrag ORDER BY reihenfolge").fetchall()]
        veranstaltung = get_veranstaltung(conn) or {}
    except sqlite3.OperationalError as exc:
        if "UTF-8" not in str(exc):
            raise  # gesperrte Datei und Ähnliches ist kein Schaden
        return ["Ein Name oder eine Bezeichnung im Zeitplan enthält unlesbare Zeichen."], []
    schaeden, hinweise = [], []
    if zeitplan_start_hinweis(veranstaltung):
        hinweise.append(zeitplan_start_hinweis(veranstaltung))
    if mindestabstand_unlesbar(veranstaltung):
        hinweise.append(f"Der Mindestabstand ist nicht lesbar, es gelten {dk_mindestabstand(veranstaltung)} Minuten.")
    if standard_dauer_unlesbar(veranstaltung):
        hinweise.append(f"Die Standard-Prüfungsdauer ist nicht lesbar, es gelten {STANDARD_PRUEFUNGSDAUER} Minuten.")
    namen = {}
    for nr, r in enumerate(richter, start=1):
        lesbar = isinstance(r["name"], str)
        namen[r["id"]] = f"„{r['name']}“" if lesbar else f"Richter {nr}"
        if not lesbar:
            schaeden.append(f"Der Name von Richter {nr} ist nicht lesbar.")
        if not isinstance(r["reihenfolge"], int):
            schaeden.append(f"Die Stelle der Spalte von {namen[r['id']]} ist nicht lesbar.")
    # Einträge ohne vorhandenen Richter gehen in keine Berechnung ein; ihre Werte stören deshalb nicht.
    ohne_richter = sum(e["richter_id"] not in namen for e in eintraege)
    if ohne_richter:
        hinweise.append("1 Eintrag gehört zu keinem Richter und wird nicht angezeigt." if ohne_richter == 1
                        else f"{ohne_richter} Einträge gehören zu keinem Richter und werden nicht angezeigt.")
    zaehler: dict[int, int] = {}
    stelle = {richter_id: nr for nr, richter_id in enumerate(namen)}
    for e in sorted((e for e in eintraege if e["richter_id"] in namen), key=lambda e: stelle[e["richter_id"]]):
        nr = zaehler[e["richter_id"]] = zaehler.get(e["richter_id"], 0) + 1
        wo = f"Bei {namen[e['richter_id']]}, Eintrag {nr}: "
        dauer = e["dauer_minuten"]
        for was, lesbar in (
            ("die Dauer", isinstance(dauer, int) and 0 < dauer <= _LAENGSTE_DAUER_MINUTEN),
            ("die Reihenfolge", isinstance(e["reihenfolge"], int) and abs(e["reihenfolge"]) <= _GROESSTE_REIHENFOLGE),
            ("das zuerst startende Team", e["startversatz"] is None or isinstance(e["startversatz"], int)),
            ("die Bezeichnung", e["bezeichnung"] is None or isinstance(e["bezeichnung"], str)),
            ("die Prüfung", e["typ"] == "pause" or (e["typ"] == "pruefung" and isinstance(e["art"], str)
                                                    and isinstance(e["stufe"], int)
                                                    and isinstance(e["disziplin"], (str, type(None))))),
        ):
            if not lesbar:
                schaeden.append(f"{wo}{was} ist nicht lesbar.")
        if e["fest_um"] and feste_pausenzeit(e) is None:
            hinweise.append(f"{wo}die feste Uhrzeit der Pause ist nicht lesbar, sie folgt auf den Block davor.")
    return schaeden, hinweise

def _ist_uhrzeit(wert) -> bool:
    try:
        datetime.datetime.strptime(str(wert).strip(), "%H:%M")
    except ValueError:
        return False
    return True

def berechne_zeitplan(conn: sqlite3.Connection) -> list[dict]:
    """Berechnet für jeden Richter die vollständige, zeilenweise Abfolge (eine
    Zeile je Teilnehmer bzw. je Pause) mit Start-/Endzeit - Grundlage für die Zeitplan-PDF
    sowie für die Planungsansicht im Zeitplan-Tab (dort werden so auch einzelne Teilnehmer
    statt nur ganzer Prüfungsblöcke angezeigt). Jede Zeile trägt zusätzlich "eintrag_id" -
    die ID des zugrundeliegenden Prüfungsblocks/der Pause -, damit z. B. die Oberfläche
    eine ausgewählte Teilnehmer-Zeile auf den passenden Block zum Verschieben/Bearbeiten/
    Löschen zurückführen kann. Hat ein Prüfungsblock (noch) keinen einzigen passenden
    Teilnehmer, erscheint trotzdem EINE Zeile dafür (mit teilnehmer=None, Dauer 0) - sonst
    würde ein leerer, aber bereits angelegter Block spurlos aus der Ansicht verschwinden
    und wäre nicht mehr auswähl-/verschiebbar. Für eine kompaktere Block-Ansicht (eine
    Zeile je Prüfungsblock/Pause, mit Teilnehmerzahl statt einzelner Teilnehmer) siehe
    berechne_zeitplan_bloecke."""
    veranstaltung = get_veranstaltung(conn)
    uhrzeit_start = _zeitplan_startzeit(veranstaltung)
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    return [
        {
            "richter_id": richter["id"], "richter": richter["name"],
            "zeilen": _zeitplan_zeilen(list_zeitplan_eintraege(conn, richter["id"]), alle_teilnehmer, uhrzeit_start),
        }
        for richter in list_zeitplan_richter(conn)
    ]

def feste_pausenzeit(eintrag: dict) -> str | None:
    """Die lesbare feste Uhrzeit einer Pause („HH:MM“, R-B20) oder None."""
    try:
        return datetime.datetime.strptime(str(eintrag.get("fest_um") or "").strip(), "%H:%M").strftime("%H:%M")
    except ValueError:
        return None

def _pausen_beginn(aktuelle_zeit: datetime.datetime, eintrag: dict) -> datetime.datetime:
    """Beginn einer Pause: direkt im Anschluss oder - mit fester Uhrzeit (`fest_um`, R-B20) -
    frühestens dann; davor bleibt eine Lücke. Eine unlesbare Angabe (fremde Datei) zählt
    nicht."""
    fest = feste_pausenzeit(eintrag)
    if fest is None:
        return aktuelle_zeit
    uhrzeit = datetime.datetime.strptime(fest, "%H:%M")
    return max(aktuelle_zeit, aktuelle_zeit.replace(hour=uhrzeit.hour, minute=uhrzeit.minute, second=0))

def _zeitplan_zeilen(eintraege: list[dict], alle_teilnehmer: list[dict], uhrzeit_start) -> list[dict]:
    """Zeilen (je Teilnehmer bzw. Pause) einer Richter-Spur mit Start-/Endzeit - siehe
    berechne_zeitplan. Auch für die automatische Verteilung (Plan im Speicher). Unterbricht eine feste Pause einen
    Block, steht ihre Zeile mitten darin ("unterbricht"), und das nächste Team trägt "fortsetzung"."""
    aktuelle_zeit = uhrzeit_start
    zeilen = []
    schon_gezeigt = set()  # Pausen mitten in einem Block

    def pausenzeile(pause: dict, start: datetime.datetime, unterbricht: bool) -> dict:
        return {
            "typ": "pause", "start": start, "ende": start + datetime.timedelta(minutes=pause["dauer_minuten"]),
            "bezeichnung": pause["bezeichnung"] or "Pause",
            "eintrag_id": pause["id"], "fest_um": pause.get("fest_um"), "unterbricht": unterbricht,
        }

    for stelle, eintrag in enumerate(eintraege):
        if eintrag["typ"] == "pause":
            if stelle in schon_gezeigt:
                continue
            zeilen.append(pausenzeile(eintrag, _pausen_beginn(aktuelle_zeit, eintrag), False))
            aktuelle_zeit = zeilen[-1]["ende"]
        else:
            teilnehmer_liste = _teilnehmer_fuer_pruefungseintrag(alle_teilnehmer, eintrag)
            if stelle + 1 < len(eintraege) and eintraege[stelle + 1]["typ"] == "pause":
                teile = _unterbrechungen(eintraege, stelle, aktuelle_zeit, len(teilnehmer_liste))
                schon_gezeigt.update(i for _davor, i, _start in teile)
            else:
                teile = []
            if not teilnehmer_liste:
                zeilen.append({
                    "typ": "pruefung", "start": aktuelle_zeit, "ende": aktuelle_zeit,
                    "art": eintrag["art"], "stufe": eintrag["stufe"], "disziplin": eintrag["disziplin"],
                    "teilnehmer": None, "eintrag_id": eintrag["id"],
                })
            for nr, t in enumerate(teilnehmer_liste):
                fortsetzung = False
                while teile and teile[0][0] == nr:
                    _davor, i, beginn = teile.pop(0)
                    zeilen.append(pausenzeile(eintraege[i], beginn, True))
                    aktuelle_zeit = zeilen[-1]["ende"]
                    fortsetzung = True
                start, ende = aktuelle_zeit, aktuelle_zeit + datetime.timedelta(minutes=eintrag["dauer_minuten"])
                zeilen.append({
                    "typ": "pruefung", "start": start, "ende": ende,
                    "art": eintrag["art"], "stufe": eintrag["stufe"], "disziplin": eintrag["disziplin"],
                    "teilnehmer": t, "eintrag_id": eintrag["id"], "fortsetzung": fortsetzung,
                })
                aktuelle_zeit = ende
    return zeilen

def _gleiches_team(a: tuple, b: tuple, neue_po: bool) -> bool:
    """a, b: (Teilnehmer-ID, _hund_merkmale, Hundeführer). Alte PO: derselbe Eintrag. Neue PO: auch derselbe
    Hund."""
    return a[0] == b[0] or (neue_po and _gleiche_merkmale(a[1], b[1]))

def _ueberschneidungen_in_zeilen(
    zeilen_je_richter: list[tuple[int, list[dict]]], mindestabstand: int, neue_po: bool = False,
) -> list[dict]:
    """Findet Teams, die gleichzeitig bzw. mit zu wenig Abstand in zwei Zeilen stehen.
    Ergebnis je Konflikt: teilnehmer, erste/zweite Zeile (mit richter_id), gleichzeitig, hundefuehrer.
    Mit `neue_po` zählt der Hund statt des Teilnehmer-Eintrags (db_stamm.gleicher_hund: Kennzeichnung bei beiden,
    sonst Hundeführer + Rufname; paarweise, weil der Vergleich nicht transitiv ist); `teilnehmer` ist dann der
    Eintrag der früheren Zeile, die Zeilen tragen jeweils ihren eigenen.

    Funktionstest 12/2026, F3 (Marco): Zwei Starts desselben Hundeführers (Nachname + Vorname) mit verschiedenen
    Hunden zählen ebenfalls, nach alter und neuer PO - eine Person kann nicht an zwei Stellen sein. Dafür genügt,
    dass sich die Zeiten nicht überlappen; der Mindestabstand gilt weiter nur für dasselbe Team. Derselbe Hund
    (gleicher_hund) zählt hier nicht: ab der neuen PO ist er schon dasselbe Team, nach alter PO ist die
    Doppelmeldung selbst unzulässig und wird in der Teilnehmerliste gemeldet. Ein nicht erkennbarer Hund (ohne
    Kennzeichnung und Rufname) gilt als anderer Hund. Solche Konflikte tragen "hundefuehrer": True (immer
    "gleichzeitig"). Beim Vergleich vieler Pläne rechnet _Starts.ueberschneidungen nach denselben Regeln."""
    abstand = datetime.timedelta(minutes=mindestabstand)
    eintraege: list[tuple[int, dict, tuple]] = []
    merkmale_je_id: dict[object, tuple] = {}
    for richter_id, zeilen in zeilen_je_richter:
        for zeile in zeilen:
            if zeile["typ"] == "pruefung" and zeile.get("teilnehmer") is not None:
                t = zeile["teilnehmer"]
                if t["id"] not in merkmale_je_id:
                    merkmale_je_id[t["id"]] = _team_merkmale(t)
                eintraege.append((richter_id, zeile, merkmale_je_id[t["id"]]))
    eintraege.sort(key=lambda e: e[1]["start"])
    konflikte = []
    for i, (richter_a, a, team_a) in enumerate(eintraege):
        for richter_b, b, team_b in eintraege[i + 1:]:
            if b["start"] >= a["ende"] + abstand:
                break  # nach Start sortiert: alle weiteren Zeilen liegen noch später
            gleichzeitig = b["start"] < a["ende"]
            if _gleiches_team(team_a, team_b, neue_po):
                hundefuehrer = False
            elif (gleichzeitig and team_a[2] is not None and team_a[2] == team_b[2]
                  and not _gleiche_merkmale(team_a[1], team_b[1])):
                hundefuehrer = True
            else:
                continue
            konflikte.append({
                "teilnehmer": a["teilnehmer"], "erste": {**a, "richter_id": richter_a},
                "zweite": {**b, "richter_id": richter_b}, "gleichzeitig": gleichzeitig,
                "hundefuehrer": hundefuehrer,
            })
    return konflikte

def zeitplan_ueberschneidungen(conn: sqlite3.Connection) -> list[dict]:
    """Alle Überschneidungen im aktuellen Zeitplan (auch nach Handbearbeitung) - Grundlage
    für die rote Markierung, die Warnliste und die Rückfrage vor dem Zeitplan-PDF. Ab der neuen PO
    (Veranstaltungsdatum ab 01.01.2027) zählen auch zwei Einzeldisziplin-Starts desselben Hundes."""
    plan = berechne_zeitplan(conn)
    return _ueberschneidungen_in_zeilen(
        [(r["richter_id"], r["zeilen"]) for r in plan], dk_mindestabstand(get_veranstaltung(conn)),
        neue_po_gilt_fuer_veranstaltung(conn),
    )

def berechne_zeitplan_bloecke(conn: sqlite3.Connection, ohne_eintrag_id: int | None = None) -> list[dict]:
    """Wie berechne_zeitplan, aber eine Zeile je Eintrag (Prüfungsblock als Ganzes bzw.
    Pause) statt je Teilnehmer - für die kompakte Planungsansicht in der Oberfläche.
    Jeder zurückgegebene Eintrag wird um start/ende/teilnehmer_anzahl ergänzt. `ohne_eintrag_id`: so gerechnet,
    als stünde dieser Eintrag nicht im Plan."""
    veranstaltung = get_veranstaltung(conn)
    uhrzeit_start = _zeitplan_startzeit(veranstaltung)
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    return [
        {"richter_id": richter["id"], "richter_name": richter["name"], "bloecke": _spur_bloecke(
            [e for e in list_zeitplan_eintraege(conn, richter["id"]) if e["id"] != ohne_eintrag_id],
            alle_teilnehmer, uhrzeit_start)}
        for richter in list_zeitplan_richter(conn)
    ]

def _spur_bloecke(eintraege: list[dict], alle_teilnehmer: list[dict], uhrzeit_start) -> list[dict]:
    """Die Einträge einer Spur mit start/ende/teilnehmer_anzahl (siehe berechne_zeitplan_bloecke), in gespeicherter
    Reihenfolge. Unterbricht eine Pause den Block davor, liegen ihre Zeiten in seinen, und "unterbricht" ist dieser
    Block (sonst None); "ende" des Blocks schließt sie ein."""
    aktuelle_zeit = uhrzeit_start
    bloecke = [dict(eintrag) for eintrag in eintraege]
    mitten_drin: dict[int, tuple[dict, datetime.datetime]] = {}  # Stelle der Pause -> (Block, Beginn)
    for stelle, eintrag in enumerate(bloecke):
        eintrag["teilnehmer_anzahl"], eintrag["unterbricht"] = None, None
        dauer_gesamt = eintrag["dauer_minuten"]
        if eintrag["typ"] == "pause":
            if stelle in mitten_drin:
                eintrag["unterbricht"], eintrag["start"] = mitten_drin[stelle]
                eintrag["ende"] = eintrag["start"] + datetime.timedelta(minutes=dauer_gesamt)
                continue
            eintrag["start"] = _pausen_beginn(aktuelle_zeit, eintrag)
        else:
            anzahl = len(_teilnehmer_fuer_pruefungseintrag(alle_teilnehmer, eintrag))
            dauer_gesamt *= anzahl
            eintrag["teilnehmer_anzahl"] = anzahl
            eintrag["start"] = aktuelle_zeit
            for _davor, i, start in _unterbrechungen(bloecke, stelle, aktuelle_zeit, anzahl):
                mitten_drin[i] = (eintrag, start)
                dauer_gesamt += bloecke[i]["dauer_minuten"]
        eintrag["ende"] = eintrag["start"] + datetime.timedelta(minutes=dauer_gesamt)
        aktuelle_zeit = eintrag["ende"]
    return bloecke

def automatische_zeitplan_verteilung(
    conn: sqlite3.Connection, richter_ids: list[int], standard_dauer_minuten: int,
    pause: tuple[str, int, bool] | None = None, disziplin_einzeln: bool | None = None,
) -> dict:
    """Ersetzt die Zeitplan-Einträge der übergebenen Richter durch einen automatischen
    Vorschlag: alle anfallenden Prüfungsblöcke (siehe zeitplan_gruppen) werden - größte
    Gruppe zuerst - jeweils dem Richter mit der aktuell geringsten Gesamtdauer zugeteilt
    (Longest-Processing-Time-Heuristik für eine ausgewogene Auslastung). Das Ergebnis ist
    nur ein Vorschlag und bleibt danach frei editierbar (verschieben, Dauer ändern, Pausen
    einfügen, zwischen Richtern verschieben). Endet ein anders verteilter Plan früher, gilt dieser (siehe
    _frueher_fertiger_plan). `pause` (Uhrzeit, Dauer, genau) ist die Pause, die der Aufrufer danach bei allen
    Richtern einfügt; gespeichert wird sie hier nicht, aber der Plan passt zu ihr.

    Marco 25.12.2026: Überschneidet sich im Vorschlag etwas, entsteht lieber ein längerer Tag mit Wartezeit
    (_ohne_ueberschneidungen). `disziplin_einzeln`: dieselbe Disziplin nie gleichzeitig bei zwei Richtern, wird mit dem
    Termin gemerkt; None = wie gemerkt. Liefert, wie viel länger der Tag dadurch dauert (_laenger_durch_wartezeit).

    DELETE und alle folgenden INSERTs laufen bewusst in EINER gemeinsamen Transaktion (ein
    einziges conn.commit() erst ganz am Ende, kein Zwischen-Commit nach dem DELETE) und bei
    einem Fehler mit conn.rollback() vollständig zurückgerollt: ein Teilfehler mittendrin
    (z. B. bei einem der INSERTs) soll weder den alten Zeitplan committet-gelöscht noch
    einen halb befüllten neuen zurücklassen, sondern garantiert den Stand VOR diesem Aufruf
    unangetastet erhalten (siehe Fund "kann bei Teilfehler den kompletten Zeitplan leeren",
    Codeprüfung 21.09.)."""
    if not richter_ids:
        return {"minuten": 0, "gruende": []}
    try:
        if disziplin_einzeln is None:
            disziplin_einzeln = zeitplan_disziplin_einzeln(get_veranstaltung(conn))
        else:
            speichere_disziplin_einzeln(conn, disziplin_einzeln, commit=False)
        for richter_id in richter_ids:
            conn.execute("DELETE FROM zeitplan_eintrag WHERE richter_id = ?", (richter_id,))
        # Reste ohne vorhandenen Richter (fremde oder beschädigte Datei) gehören zu keinem neuen Plan.
        conn.execute("DELETE FROM zeitplan_eintrag WHERE richter_id IS NULL "
                     "OR richter_id NOT IN (SELECT id FROM zeitplan_richter)")

        plan, laenger = _verteilung_planen(conn, richter_ids, standard_dauer_minuten, pause, disziplin_einzeln)
        for richter_id, eintraege in plan.items():
            for reihenfolge, e in enumerate(eintraege):
                conn.execute(
                    """
                    INSERT INTO zeitplan_eintrag
                        (richter_id, reihenfolge, typ, art, stufe, disziplin, dauer_minuten, bezeichnung, startversatz)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        richter_id, reihenfolge, e["typ"], e["art"], e["stufe"], e["disziplin"],
                        e["dauer_minuten"], e["bezeichnung"], e["startversatz"],
                    ),
                )
        conn.commit()
        return laenger
    except Exception:
        conn.rollback()
        raise

def verteilung_vorschau(conn: sqlite3.Connection, richter_ids: list[int], standard_dauer_minuten: int,
                        pause: tuple[str, int, bool] | None = None, disziplin_einzeln: bool | None = None,
                        ) -> list[dict]:
    """Der Plan, den automatische_zeitplan_verteilung mit denselben Angaben anlegte, noch ohne die Pause und ohne etwas
    zu ändern; aufgebaut wie berechne_zeitplan_bloecke (für pausen_vorschau)."""
    alle_teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)
    veranstaltung = get_veranstaltung(conn)
    uhrzeit_start = _zeitplan_startzeit(veranstaltung)
    if disziplin_einzeln is None:
        disziplin_einzeln = zeitplan_disziplin_einzeln(veranstaltung)
    plan, _laenger = _verteilung_planen(conn, richter_ids, standard_dauer_minuten, pause, disziplin_einzeln)
    return [{"richter_id": r["id"], "richter_name": r["name"],
             "bloecke": _spur_bloecke(plan[r["id"]], alle_teilnehmer, uhrzeit_start)}
            for r in list_zeitplan_richter(conn) if r["id"] in plan]

def _verteilung_planen(conn: sqlite3.Connection, richter_ids: list[int], standard_dauer_minuten: int,
                       pause: tuple[str, int, bool] | None, disziplin_einzeln: bool,
                       ) -> tuple[dict[int, list[dict]], dict]:
    """Rechnet den Vorschlag von automatische_zeitplan_verteilung aus, ohne etwas zu schreiben: (Richter-ID ->
    Einträge, _laenger_durch_wartezeit)."""
    gruppen = [g for g in zeitplan_gruppen(conn) if g["teilnehmer"]]
    gruppen.sort(key=lambda g: len(g["teilnehmer"]), reverse=True)

    gesamtdauer_je_richter = {richter_id: 0 for richter_id in richter_ids}
    plan: dict[int, list[dict]] = {richter_id: [] for richter_id in richter_ids}
    for gruppe in gruppen:
        ziel_richter = min(richter_ids, key=lambda r: gesamtdauer_je_richter[r])
        plan[ziel_richter].append({
            "typ": "pruefung", "art": gruppe["art"], "stufe": gruppe["stufe"],
            "disziplin": gruppe["disziplin"], "dauer_minuten": standard_dauer_minuten,
            "startversatz": 0, "bezeichnung": None,
        })
        gesamtdauer_je_richter[ziel_richter] += len(gruppe["teilnehmer"]) * standard_dauer_minuten

    # UX-Test 02.10.2026, U2: DK-Blöcke so rotieren (Startversatz), dass kein Team
    # gleichzeitig bzw. ohne Mindestabstand an zwei Stellen steht; reicht die Rotation
    # nicht (z. B. nur 1-2 Teams), eine sichtbare Wartezeit vor dem Block einfügen. Hundeführer mit
    # mehreren Hunden (F3) zählen dabei schon mit, soweit sie in DK-Blöcken stehen.
    alle_teilnehmer = _Starts(list_teilnehmer(conn, nur_teilnehmende=True))
    uhrzeit_start = _zeitplan_startzeit(get_veranstaltung(conn))
    mindestabstand = dk_mindestabstand(get_veranstaltung(conn))
    unentzerrt, ohne_ruecksicht = copy.deepcopy(plan), copy.deepcopy(plan)
    _dk_bloecke_entzerren(plan, alle_teilnehmer, uhrzeit_start, mindestabstand)
    # Ab der neuen PO (Marco 15.12.2026) darf auch ein Hund mit zwei Einzeldisziplinen nicht
    # doppelt stehen. Nur wenn der bisherige Vorschlag das nicht schon erfüllt, wird neu entzerrt,
    # dann einschließlich der Einzeldisziplin-Blöcke - sonst entstünden Wartezeiten, die der
    # bisherige Vorschlag nicht braucht (Verifikation 15.12.2026). Ebenso, nach alter und neuer PO, wenn ein
    # Hundeführer mit zwei Teams gleichzeitig bei zwei Richtern steht (Funktionstest 12/2026, F3, Marco).
    neue_po = neue_po_gilt_fuer_veranstaltung(conn)
    rest = _ueberschneidungen_im_plan(plan, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po=neue_po)
    if rest and (neue_po or any(k["hundefuehrer"] for k in rest)):
        plan = unentzerrt
        _dk_bloecke_entzerren(plan, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po=neue_po,
                              alle_bloecke=True)
    lage = (alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, pause)
    ohne_wahl, mit_wahl = _fertige_plaene(plan, ohne_ruecksicht, *lage, disziplin_einzeln)
    return (mit_wahl if disziplin_einzeln else ohne_wahl), _laenger_durch_wartezeit(
        ohne_ruecksicht, ohne_wahl, mit_wahl if disziplin_einzeln else None, *lage)

WARTEZEIT_BEZEICHNUNG = "Wartezeit (DK)"
#: Wartezeit vor einem Einzeldisziplin-Block (neue PO: zwei Einzeldisziplinen eines Hundes).
WARTEZEIT_BEZEICHNUNG_ED = "Wartezeit"

def _wartezeit_vor(block: dict, minuten: int) -> dict:
    return {"typ": "pause", "art": None, "stufe": None, "disziplin": None, "startversatz": 0, "dauer_minuten": minuten,
            "bezeichnung": WARTEZEIT_BEZEICHNUNG if block["art"] == "DK" else WARTEZEIT_BEZEICHNUNG_ED}

def _dk_reihenfolge_auflockern(plan: dict[int, list[dict]]) -> None:
    """DK-Blöcke derselben Leistungsklasse in jeder Spur möglichst nicht direkt
    hintereinander (sonst steht ein Team ohne Abstand zweimal nacheinander an)."""
    for rid, eintraege in plan.items():
        rest, neu_geordnet = list(eintraege), []
        while rest:
            letzter = neu_geordnet[-1] if neu_geordnet else None
            gesperrt = ("DK", letzter["stufe"]) if letzter and letzter["art"] == "DK" else None
            wahl = next((e for e in rest if (e["art"], e["stufe"]) != gesperrt), rest[0])
            rest.remove(wahl)
            neu_geordnet.append(wahl)
        plan[rid] = neu_geordnet

def _ueberschneidungen_im_plan(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start,
                               mindestabstand: int, neue_po: bool) -> list[dict]:
    """Überschneidungen eines Plans im Speicher. Einträge ohne Datenbank-ID (siehe automatische_zeitplan_verteilung)
    bekommen ihre Stelle als ID."""
    return _ueberschneidungen_in_zeilen(
        [(rid, _zeitplan_zeilen([{"id": i, **e} for i, e in enumerate(eintraege)], alle_teilnehmer, uhrzeit_start))
         for rid, eintraege in plan.items()],
        mindestabstand, neue_po,
    )

def _konflikt_schluessel(konflikte) -> set:
    """Kennzeichnet Überschneidungen unabhängig von ihrer Reihenfolge: beide Starts, jeder mit seinem Block. Nur mit
    dem früheren Start galt dieselbe Überschneidung als neu, sobald der andere zuerst dran war."""
    return {
        frozenset((k[z]["eintrag_id"], k[z]["teilnehmer"]["id"]) for z in ("erste", "zweite")) for k in konflikte
    }

class _DkEntzerrer:
    """Arbeitsstand von _dk_bloecke_entzerren: der Plan (im Speicher), die schon
    festgelegten Blöcke (`fixiert`) und die Hilfen, mit denen ein einzelner DK-Block
    gesetzt wird. Der Plan muss vorher temporäre Eintrags-IDs tragen. Mit `neue_po` zählen
    Überschneidungen je Hund (db_stamm.gleicher_hund). Mit `alle_bloecke` (neue PO oder ein Hundeführer mit
    mehreren Teams, F3) werden auch Einzeldisziplin-Blöcke gesetzt."""

    def __init__(self, plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start, mindestabstand: int,
                 neue_po: bool = False, alle_bloecke: bool | None = None):
        self.plan = plan
        self.alle_teilnehmer = (alle_teilnehmer if isinstance(alle_teilnehmer, _Starts) else _Starts(alle_teilnehmer))
        self.uhrzeit_start = uhrzeit_start
        self.mindestabstand = mindestabstand
        self.neue_po = neue_po
        self.alle_bloecke = neue_po if alle_bloecke is None else alle_bloecke
        self.fixiert: list[str] = []

    def zeilen_je_richter(self):
        return [
            (rid, _zeitplan_zeilen(eintraege, self.alle_teilnehmer, self.uhrzeit_start))
            for rid, eintraege in self.plan.items()
        ]

    def _pruefungen(self) -> list[dict]:
        """Alle Teams des Plans mit ihren Zeiten."""
        return [z for _rid, zeilen in self.zeilen_je_richter() for z in zeilen
                if z["typ"] == "pruefung" and z["teilnehmer"] is not None]

    def _konflikte_der_festgelegten(self, pruefungen: list[dict]):
        """Überschneidungen allein zwischen den schon festgelegten Blöcken, gekennzeichnet wie _konflikt_schluessel."""
        festgelegt = set(self.fixiert)
        for a, b, _hundefuehrer in self.alle_teilnehmer.ueberschneidungen(
                [z for z in pruefungen if z["eintrag_id"] in festgelegt], self.mindestabstand, self.neue_po):
            yield frozenset((z["eintrag_id"], z["teilnehmer"]["id"]) for z in (a, b))

    def bekannte_konflikte(self) -> set:
        return set(self._konflikte_der_festgelegten(self._pruefungen()))

    def offene_dk_bloecke(self) -> list[tuple[int, dict]]:
        """Die zu setzenden Blöcke: DK-Blöcke, mit `alle_bloecke` auch Einzeldisziplin-Blöcke (ohne
        Überschneidung bleiben sie unverändert, weil Versatz 0 an der geplanten Stelle zuerst geprüft wird)."""
        return [
            (rid, e) for rid, eintraege in self.plan.items() for e in eintraege
            if e["typ"] == "pruefung" and (e["art"] == "DK" or self.alle_bloecke)
        ]

    def frueheste_zuerst(self, offen: list[tuple[int, dict]]) -> None:
        """Sortiert die offenen Blöcke nach ihrem Beginn im aktuellen Plan."""
        zeilen = dict(self.zeilen_je_richter())

        def beginn(paar):
            rid, e = paar
            return min(
                (z["start"] for z in zeilen[rid] if z.get("eintrag_id") == e["id"]), default=self.uhrzeit_start
            )

        offen.sort(key=beginn)

    def passender_versatz(self, eintrag: dict, anzahl: int, bekannte: set) -> bool:
        # Erfolgreich, wenn KEINE NEUE Überschneidung entsteht - eine früher nicht
        # auflösbare (dann in der Oberfläche markierte) soll nicht alle weiteren
        # Blöcke blockieren.
        eintrag["startversatz"] = 0
        pruefungen = self._pruefungen()
        # Auch zwischen zwei festgelegten: verschiebt sich der aktuelle Block, rücken andere Einträge derselben Spur mit.
        if any(schluessel not in bekannte for schluessel in self._konflikte_der_festgelegten(pruefungen)):
            return False
        festgelegt = set(self.fixiert)
        versatz = self._erster_freier_versatz([z for z in pruefungen if z["eintrag_id"] == eintrag["id"]],
                                              [z for z in pruefungen if z["eintrag_id"] in festgelegt], anzahl)
        eintrag["startversatz"] = versatz or 0
        return versatz is not None

    def _erster_freier_versatz(self, block: list[dict], andere: list[dict], anzahl: int) -> int | None:
        """Mit welchem Team zuerst sich der Block (Zeilen mit Startversatz 0) mit `andere` und in sich nicht
        überschneidet. Mit Versatz v steht das k-te Team an der Stelle (k - v) mod `anzahl`."""
        gesperrt = set()
        beginne, dauer = [z["start"] for z in block], [z["ende"] - z["start"] for z in block]
        stelle_im_block = {z["teilnehmer"]["id"]: k for k, z in enumerate(block)}
        je_start: dict[int, list[dict]] = {}
        for z in andere:
            je_start.setdefault(z["teilnehmer"]["id"], []).append(z)
        stoert = self.alle_teilnehmer.stoert(self.neue_po)
        for team, k in stelle_im_block.items():
            for anderer, mit_abstand in stoert[team]:
                abstand = datetime.timedelta(minutes=self.mindestabstand if mit_abstand else 0)
                for z in je_start.get(anderer, ()):
                    for stelle in range(bisect_right(beginne, z["start"] - dauer[0] - abstand),
                                        bisect_left(beginne, z["ende"] + abstand)):
                        gesperrt.add((k - stelle) % anzahl)
                k2 = stelle_im_block.get(anderer, k)
                if k2 > k:  # derselbe Hund steht zweimal in diesem Block
                    for versatz in range(anzahl):
                        a, b = sorted(((k - versatz) % anzahl, (k2 - versatz) % anzahl))
                        if beginne[b] < beginne[a] + dauer[a] + abstand:
                            gesperrt.add(versatz)
        return next((v for v in range(anzahl) if v not in gesperrt), None)

    def an_anderer_stelle_der_spur(self, eintrag: dict, eintraege: list[dict], anzahl: int, bekannte: set) -> bool:
        """1. Versuch: an der geplanten Stelle oder - damit kein Leerlauf entsteht - an
        einer anderen Stelle der Spur desselben Richters, zuerst weiter hinten, dann
        weiter vorn (andere Blöcke füllen dann die Lücke). Ohne Erfolg steht der Block
        danach wieder an seiner ursprünglichen Stelle."""
        ursprung = eintraege.index(eintrag)
        # Nicht hinter noch offene DK-Blöcke derselben LK (dieselben Teams) rücken - sonst
        # stünde ein offener Block direkt vor dem festgelegten, und keine spätere Wartezeit
        # könnte den Abstand zwischen beiden noch herstellen (Verifikation U2a).
        ohne_aktuellen = [e for e in eintraege if e is not eintrag]
        grenze = min(
            (i for i, e in enumerate(ohne_aktuellen)
             if eintrag["art"] == "DK" and e["typ"] == "pruefung" and e["art"] == "DK"
             and e["stufe"] == eintrag["stufe"] and e["id"] not in self.fixiert),
            default=len(ohne_aktuellen),
        )
        positionen = list(range(ursprung, grenze + 1)) + list(range(ursprung - 1, -1, -1))
        for ziel in positionen:
            eintraege.remove(eintrag)
            eintraege.insert(ziel, eintrag)
            if self.passender_versatz(eintrag, anzahl, bekannte):
                return True
        eintraege.remove(eintrag)
        eintraege.insert(ursprung, eintrag)
        return False

    def mit_wartezeit(self, eintrag: dict, eintraege: list[dict], anzahl: int, bekannte: set) -> None:
        """2. Versuch: sichtbare Wartezeit vor dem Block, schrittweise verlängert."""
        wartezeit = None
        for warte_schritte in range(0, 4 * anzahl + 10):
            if warte_schritte:
                if wartezeit is None:
                    wartezeit = {
                        "typ": "pause", "art": None, "stufe": None, "disziplin": None,
                        "dauer_minuten": eintrag["dauer_minuten"], "startversatz": 0,
                        "bezeichnung": WARTEZEIT_BEZEICHNUNG if eintrag["art"] == "DK" else WARTEZEIT_BEZEICHNUNG_ED,
                        "id": f"plan-warte-{id(eintrag)}",
                    }
                    eintraege.insert(eintraege.index(eintrag), wartezeit)
                else:
                    wartezeit["dauer_minuten"] = warte_schritte * eintrag["dauer_minuten"]
            if self.passender_versatz(eintrag, anzahl, bekannte):
                break
        else:
            # Nicht auflösbar (z. B. ein einzelnes Team bei nur einem Richter und großem
            # Mindestabstand): keine nutzlose Wartezeit stehen lassen - die verbleibende
            # Überschneidung wird in der Oberfläche markiert.
            if wartezeit is not None:
                eintraege.remove(wartezeit)
            eintrag["startversatz"] = 0

    def block_festlegen(self, rid: int, eintrag: dict) -> None:
        anzahl = len(_teilnehmer_fuer_pruefungseintrag(self.alle_teilnehmer, eintrag)) or 1
        eintraege = self.plan[rid]
        bekannte = self.bekannte_konflikte()
        if not self.an_anderer_stelle_der_spur(eintrag, eintraege, anzahl, bekannte):
            self.mit_wartezeit(eintrag, eintraege, anzahl, bekannte)
        self.fixiert.append(eintrag["id"])

def _dk_bloecke_entzerren(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start, mindestabstand: int,
                          neue_po: bool = False, alle_bloecke: bool | None = None) -> None:
    """Wählt im Plan (im Speicher, siehe automatische_zeitplan_verteilung) für jeden
    DK-Block - in der Reihenfolge seines Beginns - den Startversatz, der keine
    Überschneidung mit den bereits festgelegten Blöcken erzeugt. Gelingt das mit keinem
    Versatz, wird vor dem Block eine Wartezeit (Vielfaches der Block-Dauer) eingefügt.
    Ab der neuen PO (`neue_po`) gilt das auch für Einzeldisziplin-Blöcke, und Überschneidungen
    zählen je Hund (zwei Einzeldisziplinen eines Hundes, Marco 15.12.2026). `alle_bloecke` setzt die
    Einzeldisziplin-Blöcke auch nach alter PO (Hundeführer mit mehreren Teams, F3); ohne Angabe wie `neue_po`."""
    _dk_reihenfolge_auflockern(plan)

    # Temporäre IDs, damit sich die berechneten Zeilen ihren Plan-Einträgen zuordnen lassen.
    for eintraege in plan.values():
        for e in eintraege:
            e["id"] = f"plan-{id(e)}"

    entzerrer = _DkEntzerrer(plan, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, alle_bloecke)
    offen = entzerrer.offene_dk_bloecke()
    while offen:
        # Nächster Block (DK, mit `alle_bloecke` auch ED) = der mit dem frühesten Beginn im aktuellen Plan.
        entzerrer.frueheste_zuerst(offen)
        rid, eintrag = offen.pop(0)
        entzerrer.block_festlegen(rid, eintrag)

    for eintraege in plan.values():
        for e in eintraege:
            e.pop("id", None)

# --- Früher fertig werden (Marco 24.12.2026) --------------------------------------------
# Der Vorschlag oben verteilt zuerst nach Gesamtdauer und rückt Überschneidungen danach auseinander. Ein dritter
# Richter wartete dadurch am Anfang, obwohl passende Blöcke da waren. Zum Vergleich entstehen deshalb weitere Pläne:
# Wer als Nächster frei ist, bekommt den ersten Block einer Rangfolge, der sofort ohne Überschneidung beginnen kann.

#: So viele Rangfolgen werden verglichen. Eine feste Zahl statt einer Zeitgrenze: Gleiche Eingabe, gleicher Plan.
_ANZAHL_RANGFOLGEN = 150
#: Höchstens etwa so viele Einzelvergleiche je Suche. Nur sehr große Termine und solche, bei denen wenige Personen viele
#: Hunde führen, erreichen das; sie dauerten sonst lange. Gezählt statt gestoppt: gleiche Eingabe, gleicher Plan.
_GROESSTER_AUFWAND = 1_000_000
#: So viele der besten Pläne werden vollständig nachgerechnet.
_ANZAHL_NACHRECHNEN = 12

class _Listenplaner:
    """Verteilt die Blöcke eines Plans neu; gerechnet wird in Schritten der Prüfungsdauer ab dem Beginn."""

    def __init__(self, bloecke: list[dict], richter_ids: list[int], alle_teilnehmer: list[dict], mindestabstand: int,
                 neue_po: bool, disziplin_einzeln: bool = False):
        self.disziplin_einzeln = disziplin_einzeln  # dieselbe Disziplin nie bei zwei Richtern zugleich
        # Ohne den Versatz des bisherigen Plans: Der neue zählt ab dem ersten Team.
        self.bloecke = bloecke = [{**b, "startversatz": 0} for b in bloecke]
        self.richter_ids = richter_ids
        self.dauer = bloecke[0]["dauer_minuten"]
        self.teams = [[t["id"] for t in _teilnehmer_fuer_pruefungseintrag(alle_teilnehmer, b)] for b in bloecke]
        self.abstand = -(-mindestabstand // self.dauer)
        stoert = (alle_teilnehmer if isinstance(alle_teilnehmer, _Starts) else _Starts(alle_teilnehmer)).stoert(neue_po)
        self.aufwand = 0
        # Je Team, welche Stellen in welchen Blöcken es stört, solange es läuft: [(Block, Stelle, gilt der Mindestabstand)].
        # Meist ist das wenig, und davon hängt die Rechenzeit ab.
        self.betrifft: dict[int, list[tuple[int, int, bool]]] = {}
        for nummer, teams in enumerate(self.teams):
            for k, team in enumerate(teams):
                for anderer, mit_abstand in stoert[team]:
                    self.betrifft.setdefault(anderer, []).append((nummer, k, mit_abstand))
        self.teams_gesamt = teams_gesamt = sum(len(teams) for teams in self.teams)
        dreikampf = any(b["art"] == "DK" for b in bloecke)
        self.frueheste_dauer = max(-(-teams_gesamt // len(richter_ids)), *(len(teams) for teams in self.teams),
                                   3 + 2 * self.abstand if dreikampf else 0)

    def rangfolgen(self):
        """Zuerst nach festen Regeln, dann Abwandlungen davon in immer gleicher Folge; jede Rangfolge nur einmal."""
        gesehen = set()
        for rangfolge in self._alle_rangfolgen():
            if tuple(rangfolge) not in gesehen:
                gesehen.add(tuple(rangfolge))
                yield rangfolge

    def _alle_rangfolgen(self):
        nummern = range(len(self.bloecke))
        je_klasse = Counter()
        for i in nummern:
            if self.bloecke[i]["art"] == "DK":
                je_klasse[self.bloecke[i]["stufe"]] += len(self.teams[i])
        regeln = (
            lambda i: (-len(self.teams[i]), i),
            lambda i: (self.bloecke[i]["art"] != "DK", -je_klasse[self.bloecke[i]["stufe"]], -len(self.teams[i]), i),
            lambda i: (self.bloecke[i]["art"] == "DK", -len(self.teams[i]), i),
        )
        for regel in regeln:
            yield sorted(nummern, key=regel)
        zufall = random.Random(1)  # nur zum Abwandeln, immer dieselbe Folge
        for nr in range(_ANZAHL_RANGFOLGEN - len(regeln)):
            streuung = 1 + nr % 4
            gewicht = {i: len(self.teams[i]) + zufall.uniform(0, 2 * streuung) for i in nummern}
            dreikampf_zuerst = nr % 2 == 0
            yield sorted(nummern, key=lambda i: (dreikampf_zuerst and self.bloecke[i]["art"] != "DK", -gewicht[i], i))

    def _noetige_wartezeit(self, nummer: int, beginn: int, gestoert: dict[int, list[tuple[int, int, int]]]) -> list[int]:
        """Je Startversatz des Blocks, um wie viele Schritte er nach `beginn` mindestens noch warten müsste, damit sich
        nichts von dem überschneidet, was ab `beginn` stört; 0 = er kann sofort laufen. `gestoert`: je Block (Stelle, von,
        bis), wann das Team an dieser Stelle nicht beginnen darf."""
        anzahl = len(self.teams[nummer])
        noetig = [0] * anzahl
        # Der Beginn wächst beim Planen nur: Was vorbei ist, stört nie wieder.
        gestoert[nummer] = stoerungen = [s for s in gestoert[nummer] if s[2] >= beginn]
        self.aufwand += 1 + len(stoerungen) * (1 + min(anzahl, 2 * self.abstand + 1))
        for k, von, bis in stoerungen:
            for stelle in range(max(von - beginn, 0), min(bis - beginn, anzahl - 1) + 1):
                versatz = (k - stelle) % anzahl
                if noetig[versatz] <= bis - beginn - stelle:
                    noetig[versatz] = bis - beginn - stelle + 1
        return noetig

    def _disziplin_belegt_bis(self, nummer: int, laeuft: dict[str, int]) -> int:
        """Bis wann der Block warten muss, weil seine Disziplin bei einem anderen Richter läuft; 0 = gar nicht. Der
        Beginn wächst beim Planen nur, deshalb genügt das jeweils späteste Ende."""
        return laeuft.get(self.bloecke[nummer]["disziplin"], 0) if self.disziplin_einzeln else 0

    def planen(self, rangfolge: list[int], disziplin_meiden: bool = False, spaetestens: float = math.inf,
               ) -> tuple[int, int, dict[int, list[tuple[int, int, int]]]] | None:
        """(Ende, Wartezeit, je Richter (Block, Beginn, Versatz)), gerechnet in Schritten. `disziplin_meiden`: zuerst
        Blöcke, deren Disziplin gerade bei keinem anderen läuft. None, sobald feststeht, dass der Plan nach
        `spaetestens` endet."""
        frei = dict.fromkeys(self.richter_ids, 0)
        plan: dict[int, list[tuple[int, int, int]]] = {r: [] for r in self.richter_ids}
        gestoert: dict[int, list[tuple[int, int, int]]] = {nummer: [] for nummer in rangfolge}
        offen = list(rangfolge)
        laeuft: dict[str, int] = {}  # Disziplin -> bis wann
        rest = self.teams_gesamt
        while offen:
            richter = min(self.richter_ids, key=frei.__getitem__)
            beginn = frei[richter]
            if sum(max(spaetestens - z, 0) for z in frei.values()) < rest:
                return None
            wahl = offen if not disziplin_meiden else sorted(
                offen, key=lambda i: laeuft.get(self.bloecke[i]["disziplin"], 0) > beginn)
            wartezeit = None
            for nummer in wahl:
                noetig = self._noetige_wartezeit(nummer, beginn, gestoert)
                disziplin_frei = self._disziplin_belegt_bis(nummer, laeuft) - beginn
                if disziplin_frei <= 0 and 0 in noetig:
                    versatz = noetig.index(0)
                    break
                warten = max(min(noetig), disziplin_frei)
                wartezeit = warten if wartezeit is None else min(wartezeit, warten)
            else:
                frei[richter] += wartezeit
                continue
            offen.remove(nummer)
            del gestoert[nummer]
            teams = self.teams[nummer]
            for stelle in range(len(teams)):
                for anderer, k, mit_abstand in self.betrifft.get(teams[(versatz + stelle) % len(teams)], ()):
                    if anderer in gestoert:
                        abstand = self.abstand if mit_abstand else 0
                        gestoert[anderer].append((k, beginn + stelle - abstand, beginn + stelle + abstand))
            plan[richter].append((nummer, beginn, versatz))
            frei[richter] = beginn + len(teams)
            if frei[richter] > spaetestens:
                return None
            rest -= len(teams)
            disziplin = self.bloecke[nummer]["disziplin"]
            laeuft[disziplin] = max(laeuft.get(disziplin, 0), frei[richter])
        ende = warten = 0
        for eintraege in plan.values():
            bisher = 0
            for nummer, beginn, _versatz in eintraege:
                warten += beginn - bisher
                bisher = beginn + len(self.teams[nummer])
            ende = max(ende, bisher)
        return ende, warten, plan

    def als_eintraege(self, plan: dict[int, list[tuple[int, int, int]]]) -> dict[int, list[dict]]:
        ergebnis = {}
        for richter, eintraege in plan.items():
            ergebnis[richter] = liste = []
            bisher = 0
            for nummer, beginn, versatz in eintraege:
                block = self.bloecke[nummer]
                if beginn > bisher:
                    liste.append(_wartezeit_vor(block, (beginn - bisher) * self.dauer))
                liste.append({**block, "startversatz": versatz})
                bisher = beginn + len(self.teams[nummer])
        return ergebnis

def _plan_mit_pause(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start,
                    pause: tuple[str, int, bool]) -> dict[int, list[dict]]:
    """Der Plan mit der Pause bei allen Richtern, wie add_zeitplan_pause_bei_allen sie einfügt."""
    zeitpunkt = datetime.datetime.strptime(pause[0].strip(), "%H:%M")
    ergebnis = {}
    for rid, eintraege in plan.items():
        ergebnis[rid] = list(eintraege)
        position = _pausen_position(_spur_bloecke(eintraege, alle_teilnehmer, uhrzeit_start), zeitpunkt, pause[2])
        if position is not None:
            ergebnis[rid].insert(position, _neue_pause(*pause))
    return ergebnis

def _plan_bewerten(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start, mindestabstand: int,
                   neue_po: bool, pause: tuple[str, int, bool] | None) -> tuple[set, tuple, float]:
    """(Überschneidungen, (Ende der letzten Prüfung, Wartezeit in Minuten), Minuten, in denen eine Disziplin bei
    mehreren Richtern zugleich läuft)."""
    if not isinstance(alle_teilnehmer, _Starts):
        alle_teilnehmer = _Starts(alle_teilnehmer)
    schluessel = (repr(plan), uhrzeit_start, mindestabstand, neue_po, pause)
    if schluessel not in alle_teilnehmer.bewertungen:
        alle_teilnehmer.bewertungen[schluessel] = _plan_rechnen(
            plan, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, pause)
    return alle_teilnehmer.bewertungen[schluessel]

def _plan_rechnen(plan: dict[int, list[dict]], alle_teilnehmer: _Starts, uhrzeit_start, mindestabstand: int,
                  neue_po: bool, pause: tuple[str, int, bool] | None) -> tuple[set, tuple, float]:
    if pause is not None:
        plan = _plan_mit_pause(plan, alle_teilnehmer, uhrzeit_start, pause)
    warten = sum(e["dauer_minuten"] for eintraege in plan.values() for e in eintraege
                 if e["bezeichnung"] in (WARTEZEIT_BEZEICHNUNG, WARTEZEIT_BEZEICHNUNG_ED))
    zeilen = [(rid, _zeitplan_zeilen([{"id": i, **e} for i, e in enumerate(eintraege)], alle_teilnehmer, uhrzeit_start))
              for rid, eintraege in plan.items()]
    pruefungen = [z for _rid, liste in zeilen for z in liste if z["typ"] == "pruefung"]
    konflikte = {(a["teilnehmer"]["id"], hundefuehrer, frozenset((z["art"], z["stufe"], z["disziplin"]) for z in (a, b)))
                 for a, b, hundefuehrer in alle_teilnehmer.ueberschneidungen(pruefungen, mindestabstand, neue_po)}
    je_disziplin: dict[str, list[tuple]] = {}
    for z in pruefungen:
        je_disziplin.setdefault(z["disziplin"], []).append((z["start"], z["ende"]))
    parallel = 0.0
    for zeiten in je_disziplin.values():
        bis = None
        for start, ende in sorted(zeiten):
            if bis is not None and start < bis:
                parallel += (min(ende, bis) - start).total_seconds() / 60
            bis = ende if bis is None else max(bis, ende)
    return konflikte, (max(z["ende"] for z in pruefungen), warten), parallel

def _frueher_fertiger_plan(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], uhrzeit_start,
                           mindestabstand: int, neue_po: bool, pause: tuple[str, int, bool] | None,
                           disziplin_einzeln: bool = False) -> dict[int, list[dict]]:
    """Ein Plan, der früher endet als `plan`, ab drei Richtern auch einer mit gleichem Ende und weniger Wartezeit;
    sonst `plan`. Nie mit einer Überschneidung, die `plan` nicht hat. Ob dieselbe Disziplin bei mehreren Richtern
    zugleich läuft, entscheidet nur zwischen sonst gleich guten Plänen (Marco 25.12.2026). Mit `disziplin_einzeln` darf
    es gar nicht vorkommen: Tut es das in `plan`, gilt der am frühesten fertige Plan ohne, auch wenn er später endet."""
    bloecke = [e for eintraege in plan.values() for e in eintraege if e["typ"] == "pruefung"]
    if not bloecke:
        return plan
    bewerten = partial(_plan_bewerten, alle_teilnehmer=alle_teilnehmer, uhrzeit_start=uhrzeit_start,
                       mindestabstand=mindestabstand, neue_po=neue_po, pause=pause)
    konflikte, ergebnis, parallel = bewerten(plan)
    bloecke.sort(key=lambda b: (b["art"], b["stufe"], b["disziplin"] or ""))
    planer = _Listenplaner(bloecke, list(plan), alle_teilnehmer, mindestabstand, neue_po, disziplin_einzeln)
    unzulaessig = disziplin_einzeln and parallel > 0
    if not (konflikte or unzulaessig) and ergebnis[1] == 0 and pause is None and (
            ergebnis[0] <= uhrzeit_start + datetime.timedelta(minutes=planer.frueheste_dauer * planer.dauer)):
        return plan  # besser geht es nicht
    # Pläne, die dieselbe Disziplin meiden, kommen nur hinzu und verdrängen keinen anderen: Sonst endete der Tag
    # ihretwegen später.
    # Was später endet als `plan`, käme nie infrage; die Pause verschiebt das Ende höchstens nach hinten.
    spaetestens = math.inf if unzulaessig else (ergebnis[0] - uhrzeit_start).total_seconds() / 60 / planer.dauer
    auswahl: dict[str, dict] = {}
    for meiden in (False,) if disziplin_einzeln else (False, True):
        kandidaten: dict[str, tuple] = {}
        for nr, rangfolge in enumerate(planer.rangfolgen()):
            if planer.aufwand > _GROESSTER_AUFWAND:
                break
            grenze = spaetestens
            if len(kandidaten) >= _ANZAHL_NACHRECHNEN:  # nur, was unter die käme, die nachgerechnet werden
                ende, warten = sorted(k[:2] for k in kandidaten.values())[_ANZAHL_NACHRECHNEN - 1]
                grenze = min(grenze, ende if warten else ende - 1)
            geplant = planer.planen(rangfolge, meiden, grenze)
            if geplant is not None:
                ende, warten, neu = geplant
                kandidaten.setdefault(repr(neu), (ende, warten, nr, neu))
        for *_rang, neu in sorted(kandidaten.values(), key=lambda k: k[:3])[:_ANZAHL_NACHRECHNEN]:
            auswahl.setdefault(repr(neu), neu)
    gewaehlt, bester = plan, None if unzulaessig else (*ergebnis, len(konflikte), parallel)
    for neu in auswahl.values():
        neu = planer.als_eintraege(neu)
        neue_konflikte, neues_ergebnis, neu_parallel = bewerten(neu)
        if unzulaessig:
            besser = neu_parallel == 0
        else:
            besser = len(plan) > 2 or neues_ergebnis[0] < ergebnis[0]
        guete = (*neues_ergebnis, len(neue_konflikte), neu_parallel)
        if besser and neue_konflikte <= konflikte and (bester is None or guete < bester):
            gewaehlt, bester = neu, guete
    return gewaehlt

# --- Lieber länger als eine Überschneidung (Marco 25.12.2026) ---------------------------------------------
# Bleibt im Vorschlag samt Pause eine Überschneidung (oder mit der Wahl „nicht gleichzeitig“ dieselbe Disziplin bei zwei
# Richtern), entstehen Pläne, die sie mit Wartezeit vermeiden. Gerechnet wird in Minuten statt in Schritten der
# Prüfungsdauer: Nach einer Pause liegen die Blöcke nicht mehr im selben Raster.

def _verstoesse(konflikte: set, parallel: float, disziplin_einzeln: bool) -> tuple[int, float]:
    """Was sich mit Wartezeit vermeiden ließe, aus den Werten von _plan_bewerten. Zwei Starts im selben Block gehören
    nicht dazu: Sie stehen immer hintereinander."""
    return sum(len(paar) > 1 for *_wer, paar in konflikte), parallel if disziplin_einzeln else 0

class _Minutenplaner:
    """Setzt die Blöcke wie _Listenplaner nacheinander, kennt aber die Pause und wartet, bis nichts mehr stört. Ob der
    Plan stimmt, entscheidet danach _plan_bewerten."""

    def __init__(self, planer: _Listenplaner, beginn: int, mindestabstand: int, pause: tuple[str, int, bool] | None):
        self.planer = planer
        self.dauer = planer.dauer
        self.beginn = beginn  # Minuten seit Mitternacht, wie alle Zeiten hier
        self.mindestabstand = mindestabstand
        self.pause = None
        if pause is not None:
            zeitpunkt = datetime.datetime.strptime(pause[0].strip(), "%H:%M")
            self.pause = (zeitpunkt.hour * 60 + zeitpunkt.minute, pause[1], pause[2])
        self.aufwand = 0
        self.halten = True  # siehe _frueheste_zeit
        self.gehalten = False

    def plaene(self, rangfolge: list[int], spaetestens: float = math.inf):
        """Die Pläne zu einer Rangfolge wie `planen`. Hält die Suche kurz vor der Pause an, geht der Block oft früher an
        einen wartenden Richter; manchmal nähme ihn sonst ein anderer ohne Wartezeit. Dann entsteht auch dieser Plan."""
        self.halten, self.gehalten = True, False
        yield self.planen(rangfolge, spaetestens)
        if self.gehalten:
            self.halten = False
            yield self.planen(rangfolge, spaetestens)

    def _ablauf(self, frei: int, ab: int, teams: int, pause_offen: bool) -> tuple[list[int], int, bool, bool]:
        """(Beginn je Team, Ende, kommt die Pause vor dem Block, steht sie danach noch aus) für einen Block, der um
        `ab` beginnen soll, wenn der Richter ab `frei` nichts mehr hat. Regeln wie in _pausen_position."""
        ende = ab + teams * self.dauer
        gerade = [ab + i * self.dauer for i in range(teams)]
        if not pause_offen or self.pause is None:
            return gerade, ende, False, False
        uhrzeit, laenge, fest = self.pause
        if ab >= uhrzeit or (fest and uhrzeit - ab < FESTE_PAUSE_SCHWELLE_MINUTEN and ende > uhrzeit):
            versatz = max(max(frei, uhrzeit) + laenge - ab, 0)
            return [b + versatz for b in gerade], ende + versatz, True, False
        if ende <= uhrzeit:
            return gerade, ende, False, True
        davor = _teams_vor_unterbrechung(uhrzeit - ab, self.dauer, teams) if fest else None
        if davor is not None:
            gerade = [b + laenge * (i >= davor) for i, b in enumerate(gerade)]
        return gerade, ende + laenge, False, False

    def _schieben(self, nummer: int, beginne: list[int], gestoert: dict[int, list[tuple[int, int, int]]],
                  disziplinen: dict[str, list[tuple[int, int]]]) -> list[int]:
        """Je Startversatz, um wie viele Minuten der Block mit diesen Beginnzeiten mindestens nach hinten müsste; 0 = es
        überschneidet sich nichts. `gestoert`: je Block (Stelle, nach, bis), zwischen welchen Zeiten das Team an dieser
        Stelle nicht beginnen darf."""
        anzahl = len(beginne)
        stoerungen = gestoert[nummer]
        self.aufwand += 1 + len(stoerungen) * (1 + min(anzahl, 2 * self.planer.abstand + 1))
        # Dieselbe Disziplin stört bei jedem Versatz gleich, nach dem Block davor also bis zu dessen Ende.
        alle = 0
        for von, bis in disziplinen.get(self.planer.bloecke[nummer]["disziplin"], ()):
            stelle = bisect_right(beginne, von - self.dauer)
            if stelle < anzahl and beginne[stelle] < bis:
                alle = max(alle, bis - beginne[stelle])
        if alle:
            return [alle] * anzahl
        schieben = [0] * anzahl
        erster, letzter = beginne[0], beginne[-1]
        for k, nach, bis in stoerungen:
            if bis > erster and nach < letzter:
                for stelle in range(bisect_right(beginne, nach), bisect_left(beginne, bis)):
                    versatz = (k - stelle) % anzahl
                    if schieben[versatz] < bis - beginne[stelle]:
                        schieben[versatz] = bis - beginne[stelle]
        return schieben

    def _frueheste_zeit(self, nummer: int, ab: int, vor: float, schieben: list[int], frei: int, pause_offen: bool,
                        gestoert: dict[int, list[tuple[int, int, int]]],
                        disziplinen: dict[str, list[tuple[int, int]]]) -> float:
        """Der früheste Beginn nach `ab`, zu dem der Block mit irgendeinem Versatz läuft; `vor`, wenn er nicht davor
        liegt. `schieben`: _schieben zu `ab`."""
        # Vor der Pause nicht über die Zeiten springen, ab denen der Block ganz hinter ihr läge.
        halt = () if self.pause is None or not pause_offen or not self.halten else (
            self.pause[0] - FESTE_PAUSE_SCHWELLE_MINUTEN + 1, self.pause[0])
        zeit, wartend, zeiten = ab, {ab: list(range(len(schieben)))}, []
        while zeit < vor:
            naechster_halt = min((h for h in halt if h > zeit), default=math.inf)
            for versatz in wartend.pop(zeit):
                if not schieben[versatz]:
                    return zeit  # die Zeiten kommen aufsteigend dran: früher geht es mit keinem Versatz
                danach = zeit + schieben[versatz]
                if danach > naechster_halt:
                    danach = naechster_halt
                    self.gehalten = True
                if danach not in wartend:
                    wartend[danach] = []
                    heappush(zeiten, danach)
                wartend[danach].append(versatz)
            zeit = heappop(zeiten)
            if zeit < vor:
                beginne = self._ablauf(frei, zeit, len(schieben), pause_offen)[0]
                schieben = self._schieben(nummer, beginne, gestoert, disziplinen)
        return vor

    def planen(self, rangfolge: list[int], spaetestens: float = math.inf,
               ) -> tuple[int, int, dict[int, list[dict]]] | None:
        """(Ende, Wartezeit, Plan) zu einer Rangfolge: Wer als Nächster frei ist, bekommt den ersten Block, der sofort
        geht; geht keiner, wartet er. None, sobald feststeht, dass der Plan nach `spaetestens` endet."""
        richter_ids = self.planer.richter_ids
        frei = dict.fromkeys(richter_ids, self.beginn)
        ab = dict(frei)
        pause_offen = dict.fromkeys(richter_ids, self.pause is not None)
        plan: dict[int, list[dict]] = {r: [] for r in richter_ids}
        gestoert: dict[int, list[tuple[int, int, int]]] = {nummer: [] for nummer in rangfolge}
        # Wann eine Disziplin läuft (von, bis), nur mit `disziplin_einzeln`; dazu, wie viele Minuten von ihr fehlen.
        disziplinen: dict[str, list[tuple[int, int]]] = {}
        fehlt = Counter()
        if self.planer.disziplin_einzeln:
            for block, teams in zip(self.planer.bloecke, self.planer.teams):
                fehlt[block["disziplin"]] += len(teams) * self.dauer
        offen = list(rangfolge)
        rest = self.planer.teams_gesamt * self.dauer
        gewartet = letztes_ende = 0
        while offen:
            richter = min(richter_ids, key=ab.__getitem__)
            zeit = ab[richter]
            if (sum(max(spaetestens - z, 0) for z in ab.values()) < rest
                    or zeit + max(fehlt.values(), default=0) > spaetestens):
                return None
            geprueft = []
            for nummer in offen:
                ablauf = self._ablauf(frei[richter], zeit, len(self.planer.teams[nummer]), pause_offen[richter])
                # `zeit` wächst nur: Was vorbei ist, stört nie wieder.
                gestoert[nummer] = [s for s in gestoert[nummer] if s[2] > zeit]
                schieben = self._schieben(nummer, ablauf[0], gestoert, disziplinen)
                if 0 in schieben:
                    versatz = schieben.index(0)
                    break
                geprueft.append((nummer, schieben))
            else:
                naechste = math.inf
                for nummer, schieben in geprueft:
                    naechste = self._frueheste_zeit(nummer, zeit, naechste, schieben, frei[richter],
                                                    pause_offen[richter], gestoert, disziplinen)
                ab[richter] = naechste
                continue
            beginne, ende, pause_davor, pause_offen[richter] = ablauf
            letztes_ende = max(letztes_ende, beginne[-1] + self.dauer)  # ohne eine Pause danach
            if letztes_ende > spaetestens:
                return None
            offen.remove(nummer)
            del gestoert[nummer]
            rest -= len(beginne) * self.dauer
            block = self.planer.bloecke[nummer]
            warten = [zeit - frei[richter]]
            if pause_davor and zeit >= self.pause[0]:
                # Bis zur Pause und danach getrennt, damit sie beim Einfügen dazwischen kommt.
                bis_pause = max(self.pause[0] - frei[richter], 0)
                warten = [bis_pause, beginne[0] - (frei[richter] + bis_pause + self.pause[1])]
            for minuten in warten:
                if minuten > 0:
                    gewartet += minuten
                    plan[richter].append(_wartezeit_vor(block, minuten))
            plan[richter].append({**block, "startversatz": versatz})
            teams = self.planer.teams[nummer]
            for i, beginn in enumerate(beginne):
                for anderer, k, mit_abstand in self.planer.betrifft.get(teams[(versatz + i) % len(teams)], ()):
                    if anderer in gestoert:
                        abstand = self.dauer + (self.mindestabstand if mit_abstand else 0)
                        gestoert[anderer].append((k, beginn - abstand, beginn + abstand))
            if self.planer.disziplin_einzeln:
                fehlt[block["disziplin"]] -= len(beginne) * self.dauer
                laeuft = disziplinen.setdefault(block["disziplin"], [])
                for beginn in beginne:
                    if laeuft and laeuft[-1][1] == beginn:
                        laeuft[-1] = (laeuft[-1][0], beginn + self.dauer)
                    else:
                        laeuft.append((beginn, beginn + self.dauer))
            frei[richter] = ab[richter] = ende
        return letztes_ende, gewartet, plan

def _ohne_ueberfluessige_wartezeit(plan: dict[int, list[dict]], guete) -> dict[int, list[dict]]:
    """Lässt jede Wartezeit weg, ohne die der Plan nach `guete` (kleiner ist besser) nicht schlechter ist."""
    bisher = guete(plan)
    for richter in plan:
        for eintrag in [e for e in plan[richter] if e["typ"] == "pause"]:
            neu = {**plan, richter: [e for e in plan[richter] if e is not eintrag]}
            if guete(neu) <= bisher:
                plan, bisher = neu, guete(neu)
    return plan

def _ohne_ueberschneidungen(plan: dict[int, list[dict]], weitere: list[dict[int, list[dict]]],
                            alle_teilnehmer: list[dict], uhrzeit_start,
                            mindestabstand: int, neue_po: bool, pause: tuple[str, int, bool] | None,
                            disziplin_einzeln: bool) -> dict[int, list[dict]]:
    """Der am frühesten fertige gefundene Plan mit den wenigsten Verstößen, notfalls mit Wartezeit. Überschneidet sich
    in `plan` nichts, bleibt es bei ihm, außer einer endet früher. `weitere`: schon bekannte Pläne, zuerst die einfache
    Verteilung ohne Rücksicht auf Überschneidungen; endet `plan` nicht später als sie, gibt es nichts zu suchen."""
    def guete(kandidat: dict[int, list[dict]]) -> tuple:
        konflikte, (ende, warten), parallel = _plan_bewerten(
            kandidat, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, pause)
        return *_verstoesse(konflikte, parallel, disziplin_einzeln), ende, warten, parallel

    bloecke = [e for eintraege in plan.values() for e in eintraege if e["typ"] == "pruefung"]
    if not bloecke:
        return plan
    bisher = guete(plan)
    zulaessig = bisher[:2] == (0, 0)
    if zulaessig and bisher[2] <= guete(weitere[0])[2]:
        return plan
    bloecke.sort(key=lambda b: (b["art"], b["stufe"], b["disziplin"] or ""))
    planer = _Listenplaner(bloecke, list(plan), alle_teilnehmer, mindestabstand, neue_po, disziplin_einzeln)
    minuten = _Minutenplaner(planer, uhrzeit_start.hour * 60 + uhrzeit_start.minute, mindestabstand, pause)
    gewaehlt, beste = plan, bisher
    gesehen = set()

    def vergleichen(neu: dict[int, list[dict]]) -> None:
        nonlocal gewaehlt, beste
        if (schluessel := repr(neu)) in gesehen:
            return
        gesehen.add(schluessel)
        neue = guete(neu)
        if neue < beste and (not zulaessig or neue[:3] < bisher[:3]):
            gewaehlt, beste = neu, neue

    for bekannter in weitere:
        vergleichen(bekannter)
    for rangfolge in planer.rangfolgen():
        # Ohne Verstoß zählt zuerst das Ende, dann die Wartezeit: Schlechtere Pläne brechen früh ab.
        grenze = (math.inf, math.inf)
        if beste[:2] == (0, 0):
            grenze = (minuten.beginn + (beste[2] - uhrzeit_start).total_seconds() / 60, beste[3])
            if beste[3:] == (0, 0):
                grenze = (grenze[0] - 1, math.inf)  # besser wäre nur noch ein früheres Ende
        for geplant in minuten.plaene(rangfolge, grenze[0]):
            if geplant is not None and (geplant[0] < grenze[0] or geplant[1] <= grenze[1]):
                vergleichen(geplant[2])
        if minuten.aufwand > _GROESSTER_AUFWAND:
            break
    return gewaehlt if zulaessig and gewaehlt is plan else _ohne_ueberfluessige_wartezeit(gewaehlt, guete)

def _fertige_plaene(plan: dict[int, list[dict]], einfach: dict[int, list[dict]], alle_teilnehmer: list[dict],
                    uhrzeit_start, mindestabstand: int, neue_po: bool, pause: tuple[str, int, bool] | None,
                    disziplin_einzeln: bool) -> tuple[dict[int, list[dict]], dict[int, list[dict]] | None]:
    """Die fertigen Vorschläge ohne und mit der Wahl „Dieselbe Disziplin nicht gleichzeitig“. Beide entstehen zusammen:
    Was mit der Wahl gilt, gilt auch ohne sie, und umgekehrt ein Plan ohne sie, in dem keine Disziplin doppelt läuft. So
    endet der Tag ohne die Wahl nie später als mit ihr, und ihr Preis lässt sich nennen. Ist die Wahl nicht getroffen
    (`disziplin_einzeln`) und kann ein Plan mit ihr nicht früher enden, steht an seiner Stelle None."""
    if not any(e["typ"] == "pruefung" for eintraege in plan.values() for e in eintraege):
        return plan, plan
    lage = (alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, pause)

    def bewertet(kandidat: dict[int, list[dict]]) -> tuple[int, datetime.datetime, int, float]:
        konflikte, (ende, warten), parallel = _plan_bewerten(kandidat, *lage)
        return _verstoesse(konflikte, parallel, False)[0], ende, warten, parallel

    bisher = _frueher_fertiger_plan(plan, *lage)
    ohne_wahl = _ohne_ueberschneidungen(bisher, [einfach], *lage, False)
    guete = verstoesse, ende, warten, parallel = bewertet(ohne_wahl)
    auch_bei_gleichstand = len(plan) > 2  # wie in _frueher_fertiger_plan
    # Kann ein Plan mit der Wahl nicht früher enden und ist auch sonst nichts zu gewinnen, wird keiner gesucht.
    if (not verstoesse and not (disziplin_einzeln and parallel) and not (auch_bei_gleichstand and (warten or parallel))
            and ende <= uhrzeit_start + datetime.timedelta(
                minutes=_mindestdauer_mit_wahl(ohne_wahl, alle_teilnehmer, mindestabstand))):
        return ohne_wahl, None if parallel else ohne_wahl
    mit_wahl = _ohne_ueberschneidungen(bisher, [einfach, _frueher_fertiger_plan(plan, *lage, True), ohne_wahl], *lage,
                                       True)
    neue = bewertet(mit_wahl)
    if neue < guete and (auch_bei_gleichstand or neue[:2] < guete[:2]):
        ohne_wahl = mit_wahl
    return ohne_wahl, mit_wahl

def _mindestdauer_mit_wahl(plan: dict[int, list[dict]], alle_teilnehmer: list[dict], mindestabstand: int) -> int:
    """So viele Minuten dauert jede Verteilung dieser Prüfungen auf diese Richter mindestens, wenn dieselbe Disziplin
    nicht gleichzeitig laufen darf."""
    bloecke = [e for eintraege in plan.values() for e in eintraege if e["typ"] == "pruefung"]
    dauer = bloecke[0]["dauer_minuten"]  # beim Verteilen für alle gleich
    je_disziplin = Counter()
    for block in bloecke:
        je_disziplin[block["disziplin"]] += len(_teilnehmer_fuer_pruefungseintrag(alle_teilnehmer, block))
    return max(-(-sum(je_disziplin.values()) // len(plan)) * dauer, max(je_disziplin.values()) * dauer,
               3 * dauer + 2 * mindestabstand if any(b["art"] == "DK" for b in bloecke) else 0)

def _laenger_durch_wartezeit(einfach: dict[int, list[dict]], ohne_wahl: dict[int, list[dict]],
                             mit_wahl: dict[int, list[dict]] | None, alle_teilnehmer: list[dict], uhrzeit_start,
                             mindestabstand: int, neue_po: bool, pause: tuple[str, int, bool] | None) -> dict:
    """Wie viele "minuten" der Tag länger dauert und was das vermeidet ("gruende": "gleichzeitig", "abstand",
    "disziplin"), beides aus fertigen Plänen: Überschneidungen kosten, was `ohne_wahl` später endet als `einfach` (die
    Verteilung ohne jede Rücksicht), die Wahl „nicht gleichzeitig“ das, was `mit_wahl` später endet als `ohne_wahl`.
    `mit_wahl`: None ohne die Wahl. Siehe _fertige_plaene."""
    if not any(einfach.values()):
        return {"minuten": 0, "gruende": []}

    def ende(kandidat: dict[int, list[dict]]) -> datetime.datetime:
        return _plan_bewerten(kandidat, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po, pause)[1][0]

    def spaeter(kandidat: dict[int, list[dict]], als: dict[int, list[dict]]) -> int:
        return max(int((ende(kandidat) - ende(als)).total_seconds() // 60), 0)

    gruende = set()
    if minuten := spaeter(ohne_wahl, einfach):
        if pause is not None:
            einfach = _plan_mit_pause(einfach, alle_teilnehmer, uhrzeit_start, pause)
        # Zwei Starts im selben Block stehen immer hintereinander, siehe _verstoesse.
        gruende = {"gleichzeitig" if k["gleichzeitig"] else "abstand" for k in _ueberschneidungen_im_plan(
                       einfach, alle_teilnehmer, uhrzeit_start, mindestabstand, neue_po)
                   if any(k["erste"][f] != k["zweite"][f] for f in ("art", "stufe", "disziplin"))}
    if mit_wahl is not None and (mehr := spaeter(mit_wahl, ohne_wahl)):
        minuten += mehr
        gruende.add("disziplin")
    return {"minuten": minuten, "gruende": [g for g in ("gleichzeitig", "abstand", "disziplin") if g in gruende]}
