"""
Ergebnisse, Bewertung und Auswertung je Teilnehmer.

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import json
import math
import sqlite3
from dataclasses import dataclass
from shs_core import (
    ABBRUCH_ABK,
    ABBRUCH_TEXT,
    DISQUALIFIZIERT_ABK,
    DISQUALIFIZIERT_TEXT,
    Teilnehmerergebnis,
    Wertnote,
    berechne_rangliste,
    berechne_wertnote_dk,
    berechne_wertnote_ed,
    stechen_gilt,
    neue_po_gilt,
    ALLE_ABBRUCH_CODES,
    DQ_GRUENDE,
    abbruch_code,
    abbruch_eintrag,
    abbruch_statustext,
    dq_code,
    dq_eintrag,
)

from db_stamm import (
    datum_oder_none,
    chip_schluessel,
    get_veranstaltung,
    hund_schluessel,
    hunde_gruppieren,
    lies_pruefungsdatum,
    list_teilnehmer,
    pruefungs_kuerzel,
    starts_zuordnen,
    _starts_beider,
    _vorhandener_teilnehmer,
)
from db_verbindung import (
    ALLE_DISZIPLINEN,
    ALLE_PRUEFUNGEN,
    DISZIPLIN_SPALTEN,
    BEHAELTNIS_KAMMERN,
    BEHAELTNIS_POSITIONEN,
    KAMMER_SPALTE,
    NOTIZ_MAX,
    NOTIZ_SPALTEN,
    POSITION_SPALTEN,
    RASTER_FELDER,
    pruefe_werte_der_kopie,
    pruefung_nach_kuerzel,
    sortierschluessel_text,
    _FORMULAR_POSITION,
    _mit_rollback,
)
from web_beleg import TABELLE, abweichungen_lesen, aus_kopie_merken, belege_behalten, belege_lesen, tabelle_heil


# --- Ergebnisse ------------------------------------------------------------

def get_ergebnis(conn: sqlite3.Connection, teilnehmer_id: int) -> dict | None:
    """Liefert die (ggf. teilweise oder noch gar nicht ausgefüllte) Ergebniszeile eines
    Teilnehmers - z. B. um ein Erfassungsformular mit bereits eingetragenen Werten
    vorzubelegen (siehe app_web.py). None, wenn der Teilnehmer selbst nicht existiert
    (jeder existierende Teilnehmer hat durch add_teilnehmer() immer eine - anfangs leere -
    Ergebniszeile, siehe dort)."""
    row = conn.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone()
    return dict(row) if row else None

def hat_erfasste_ergebnisse(conn: sqlite3.Connection, teilnehmer_id: int) -> bool:
    """True, sobald für den Teilnehmer irgendein Punktwert oder Disqualifiziert/Abbruch
    eingetragen ist - für die Rückfrage vor "keine Teilnahme" (Nutzerwunsch 02.10.2026)."""
    ergebnis = get_ergebnis(conn, teilnehmer_id)
    if ergebnis is None:
        return False
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return True
    return any(
        ergebnis.get(spalte) is not None
        for spalten in DISZIPLIN_SPALTEN.values()
        for spalte in spalten
    )

def ergebnisse_je_teilnehmer(conn: sqlite3.Connection) -> dict[int, dict]:
    """Liefert alle Ergebniszeilen auf einmal als {teilnehmer_id: Zeile} - gemeinsam
    genutzt von berechne_auswertung() und der Ergebnistabelle der Desktop-Version, damit
    die Oberfläche nicht selbst SQL gegen die Tabelle ergebnisse absetzt."""
    return {
        r["teilnehmer_id"]: dict(r)
        for r in conn.execute("SELECT * FROM ergebnisse").fetchall()
    }

def skizzen_spalten(disziplin: str) -> tuple[str, ...]:
    """Spalten der Skizze einer Disziplin (B21): Position, bei der Behältnisstrecke dazu die Kammer."""
    spalte = POSITION_SPALTEN[disziplin]
    return (spalte, KAMMER_SPALTE) if disziplin == "Behältnisstrecke" else (spalte,)


def skizze_text(disziplin: str, position, kammer=None) -> str:
    """Lesbarer Text der Skizzen-Angabe, z. B. „Feld 5“ oder „Behältnis 3, Kammer 2“."""
    if disziplin == "Behältnisstrecke":
        teile = ([f"Behältnis {position}"] if position else []) + ([f"Kammer {kammer}"] if kammer else [])
        return ", ".join(teile) or "keine Angabe"
    return f"Feld {position}" if position else "keine Angabe"


# Einzeln zurückholbare Werte einer Ergebniszeile (Marco 12.11.2026, „Aus automatischer Kopie
# wiederherstellen“): Schlüssel -> (Bezeichnung, Spalten). Suche und Anzeige einer Disziplin bilden
# einen Wert (nur beide oder keiner, siehe pruefe_ergebnis_eingabe), Abbruch gehört mit seinem Grund
# zusammen.
ERGEBNIS_WERTE: dict[str, tuple[str, tuple[str, ...]]] = {
    **{d: (d, spalten) for d, spalten in DISZIPLIN_SPALTEN.items()},
    "disqualifiziert": ("Disqualifiziert", ("disqualifiziert",)),
    "abbruch": ("Abbruch", ("abbruch", "abbruch_grund", "abbruch_grund_neu")),
    "dq_grund": ("Grund der Disqualifikation", ("dq_grund",)),
    "stechen_sieger": ("Stechen-Sieger", ("stechen_sieger",)),
    # B20/B21 (Marco 05.12.2026): Notiz und Skizze je Disziplin lassen sich ebenfalls einzeln zurückholen.
    **{f"notiz:{d}": (f"Notiz {d}", (s,)) for d, s in NOTIZ_SPALTEN.items()},
    **{f"skizze:{d}": (f"Skizze {d}", skizzen_spalten(d)) for d in POSITION_SPALTEN},
}


#: Spalten, die einem bestehenden Wert später hinzugefügt wurden; fehlen sie in einer älteren Kopie,
#: gelten sie dort als leer, statt den ganzen Wert zu überspringen.
_NACHGETRAGENE_SPALTEN = frozenset({"abbruch_grund_neu"})


def ergebnis_wert_text(schluessel: str, werte: tuple | None) -> str:
    """Lesbarer Text eines Wertes aus ERGEBNIS_WERTE für die Anzeige (None = Spalten fehlen)."""
    if werte is None:
        return "–"
    if schluessel.startswith("notiz:"):
        return werte[0] if werte[0] else "keine Notiz"
    if schluessel.startswith("skizze:"):
        return skizze_text(schluessel.split(":", 1)[1], *werte)
    if schluessel in DISZIPLIN_SPALTEN:
        suche, anzeige = werte
        if suche is None and anzeige is None:
            return "nicht eingetragen"
        # Nur ein Wert eingetragen (Import/Web): der fehlende als Strich statt „None“ (Marco 15.12.2026).
        return f"Suche {'–' if suche is None else suche} / Anzeige {'–' if anzeige is None else anzeige}"
    if schluessel == "abbruch":
        if not werte[0]:
            return "nein"
        code = next((w for w in werte[1:] if w in ALLE_ABBRUCH_CODES), None)
        grund = abbruch_statustext(code)  # ohne „(Teilbewertung)“, sonst doppelte Klammern (A6)
        return f"ja ({grund})" if grund else "ja"
    if schluessel == "dq_grund":
        return DQ_GRUENDE[werte[0]][0] if werte[0] in DQ_GRUENDE else "kein Grund"
    return "ja" if werte[0] else "nein"


def _alle_ergebnisse(conn) -> dict[int, dict]:
    return {z["teilnehmer_id"]: dict(z) for z in conn.execute("SELECT * FROM ergebnisse").fetchall()}


def _ohne_eintrag(schluessel: str, werte) -> bool:
    """Steht in diesem Wert (ERGEBNIS_WERTE) nichts? 0 Punkte sind ein Eintrag, ein Haken mit 0 ist keiner."""
    return all(w is None or w == "" or (w == 0 and schluessel not in DISZIPLIN_SPALTEN) for w in werte)


def _eingetragene_werte(ergebnis: dict | None) -> list[dict]:
    """Was in einer Ergebniszeile eingetragen ist: [{"schluessel", "bezeichnung", "kopie"}], wie in ergebnis_unterschiede."""
    werte = [(s, bezeichnung, tuple((ergebnis or {}).get(spalte) for spalte in spalten))
             for s, (bezeichnung, spalten) in ERGEBNIS_WERTE.items()]
    return [{"schluessel": s, "bezeichnung": b, "kopie": w} for s, b, w in werte if not _ohne_eintrag(s, w)]


def start_text(t: dict) -> str:
    """„Muster, Max – Bello (Fläche LK 1)“: Mit der Prüfung, denn ein Team kann mehrmals starten."""
    return f"{t['nachname']}, {t['vorname']} – {t['rufname_hund']} ({leistungsklasse_label(t)})"


def ergebnis_unterschiede(quelle: sqlite3.Connection, conn: sqlite3.Connection) -> list[dict]:
    """Vergleicht die Ergebnisse einer Kopie `quelle` mit dem Termin `conn` für Starts, die eindeutig
    dieselben sind (db_stamm.starts_zuordnen; Sicherheitskorrektur D-5), auch unter anderer Kennnummer. Was sich nicht
    zuordnen lässt, nennt ergebnisse_nicht_zuzuordnen. Je Teilnehmer mit Unterschieden:
    {"teilnehmer_id", "name", "werte": [{"schluessel", "bezeichnung", "aktuell", "kopie"}]};
    `aktuell`/`kopie` sind Tupel der Spaltenwerte. Spalten, die die Kopie nicht kennt (ältere
    Programmversion), werden übersprungen. Sortiert nach Nachname, Vorname."""
    aus_kopie, aktuell = _alle_ergebnisse(quelle), _alle_ergebnisse(conn)
    eigene, kopie = _starts_beider(quelle, conn)
    zuordnung = starts_zuordnen(eigene, kopie)
    ergebnis = []
    for t in eigene:
        alt, neu = aus_kopie.get(zuordnung.get(t["id"])), aktuell.get(t["id"])
        if alt is None or neu is None:
            continue
        werte = []
        for schluessel, (bezeichnung, spalten) in ERGEBNIS_WERTE.items():
            # abbruch_grund_neu (PO4) fehlt in älteren Kopien und gilt dort als leer.
            if not all(s in alt for s in spalten if s not in _NACHGETRAGENE_SPALTEN) or not all(s in neu for s in spalten):
                continue
            wert_kopie = tuple(alt.get(s) for s in spalten)
            wert_aktuell = tuple(neu[s] for s in spalten)
            if wert_kopie != wert_aktuell:
                werte.append({"schluessel": schluessel, "bezeichnung": bezeichnung,
                              "aktuell": wert_aktuell, "kopie": wert_kopie})
        if werte:
            ergebnis.append({
                "teilnehmer_id": t["id"],
                "name": start_text(t),
                "werte": werte,
            })
    return ergebnis


def ergebnisse_nicht_zuzuordnen(quelle: sqlite3.Connection, conn: sqlite3.Connection) -> tuple[list[dict], int]:
    """Was ergebnis_unterschiede nicht vergleichen kann: die Starts der Kopie mit eingetragenem Ergebnis, zu denen es im Termin
    keinen eindeutig gleichen gibt ({"name", "werte": [{"schluessel", "bezeichnung", "kopie"}]}), und die Zahl solcher Starts im
    Termin ohne Gegenstück in der Kopie."""
    aus_kopie, aktuell = _alle_ergebnisse(quelle), _alle_ergebnisse(conn)
    eigene, kopie = _starts_beider(quelle, conn)
    zuordnung = {e: k for e, k in starts_zuordnen(eigene, kopie).items() if e in aktuell and k in aus_kopie}
    zugeordnet = set(zuordnung.values())
    return ([{"name": start_text(t), "werte": werte} for t in kopie
             if t["id"] not in zugeordnet and (werte := _eingetragene_werte(aus_kopie.get(t["id"])))],
            sum(t["id"] not in zuordnung and bool(_eingetragene_werte(aktuell.get(t["id"]))) for t in eigene))


def _web_basis_vergessen(conn: sqlite3.Connection, teilnehmer_id: int, schluessel: str) -> None:
    """Der Wert ist nach dem Zurückholen aus einer Kopie leer. Bliebe die Vergleichsbasis zum Web (db_web_basis) stehen, hieße
    das „hier gelöscht, im Web schon geholt“, und beim nächsten Holen fehlte, was im Web eingetragen ist."""
    if not isinstance(conn, sqlite3.Connection) or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'web_basis'").fetchone():
        return
    gruppe = {"disqualifiziert": "dq", "dq_grund": "dq"}.get(
        schluessel, f"punkte:{schluessel}" if schluessel in DISZIPLIN_SPALTEN else schluessel)
    for termin, web_id, text in conn.execute(
            "SELECT termin, web_id, werte FROM web_basis WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchall():
        try:
            werte = {g: w for g, w in json.loads(text).items() if g != gruppe}
        except (AttributeError, TypeError, ValueError, RecursionError):
            continue  # unlesbar gilt sie ohnehin als keine
        # mit + am Index vorbei: Das geht auch, wenn er beschädigt ist
        conn.execute("UPDATE web_basis SET werte = ? WHERE +termin = ? AND +web_id = ?", (json.dumps(werte), termin, web_id))


@_mit_rollback
def ergebnis_werte_wiederherstellen(
    conn: sqlite3.Connection, quelle: sqlite3.Connection, auswahl: list[tuple[int, str]],
) -> int:
    """Setzt die gewählten Werte (Teilnehmer-ID, Schlüssel aus ERGEBNIS_WERTE) auf den Stand der
    Kopie `quelle` zurück und committet einmal; ein Fehler macht alles rückgängig. Liefert die Zahl
    der geschriebenen Werte (Teilnehmer oder Wert, die es nicht mehr gibt, zählen nicht; ebenso
    ein Teilnehmer ohne eindeutig gleichen Start in der Kopie, db_stamm.starts_zuordnen, Sicherheitskorrektur D-5).
    Stünden danach Werte in der Datei, die das Programm beim Öffnen ablehnt, wirft sie
    KopieWerteUnzulaessig und nichts wird geändert (Sicherheitskorrektur D-6)."""
    zahl = 0
    zuordnung = starts_zuordnen(*_starts_beider(quelle, conn))
    # Erst alles lesen, dann schreiben (web_beleg.tabelle_heil)
    basis_lesbar = not isinstance(conn, sqlite3.Connection) or tabelle_heil(conn, "web_basis") is not False
    merken = isinstance(conn, sqlite3.Connection) and tabelle_heil(conn, TABELLE) is True
    zu_schreiben: list[tuple[int, str, tuple[str, ...], list]] = []
    for teilnehmer_id, schluessel in auswahl:
        if schluessel not in ERGEBNIS_WERTE:
            raise ValueError(f"Unbekannter Wert: {schluessel!r}")
        if teilnehmer_id not in zuordnung:
            continue
        spalten = ERGEBNIS_WERTE[schluessel][1]
        zeile = quelle.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (zuordnung[teilnehmer_id],)).fetchone()
        if zeile is None or not all(s in zeile.keys() for s in spalten if s not in _NACHGETRAGENE_SPALTEN):
            continue
        zu_schreiben.append((teilnehmer_id, schluessel, spalten, [zeile[s] if s in zeile.keys() else None for s in spalten]))
    if zu_schreiben:
        belege_behalten(conn, belege_lesen(quelle), abweichungen_lesen(quelle))
        if merken:
            aus_kopie_merken(conn, {z[0] for z in zu_schreiben})
    for teilnehmer_id, schluessel, spalten, werte in zu_schreiben:
        cursor = conn.execute(
            f"UPDATE ergebnisse SET {', '.join(f'{s} = ?' for s in spalten)} WHERE teilnehmer_id = ?", [*werte, teilnehmer_id])
        zahl += 1 if cursor.rowcount else 0
        if basis_lesbar and _ohne_eintrag(schluessel, werte):
            _web_basis_vergessen(conn, teilnehmer_id, schluessel)
    if not zahl:
        conn.rollback()  # nichts zurückgeholt: Dann gelten auch die Belege weiter
        return 0
    pruefe_werte_der_kopie(conn)  # D-6: keine Werte speichern, die beim Öffnen abgelehnt würden
    conn.commit()
    return zahl


def pruefe_ergebnis_eingabe(suche: int | None, anzeige: int | None) -> str | None:
    """Gemeinsame Eingaberegel für Desktop und Web (Codeprüfung 22.09., G6): eine
    Disziplin ist entweder komplett (Suche UND Anzeige) oder gar nicht eingetragen.
    Liefert einen Fehlertext für den Nutzer oder None, wenn die Eingabe passt. Die
    Bereichsgrenzen (0-60/0-40) prüfen die Frontends weiterhin selbst bzw. die
    CHECK-Constraints der Datenbank."""
    if (suche is None) != (anzeige is None):
        return "Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen."
    return None

@_mit_rollback
def eintragen_ergebnis(
    conn: sqlite3.Connection, teilnehmer_id: int, disziplin: str, suche: int | None, anzeige: int | None,
    *, commit: bool = True,
) -> None:
    """Trägt Suchleistung/Anzeigeleistung für eine Disziplin eines Teilnehmers ein.

    suche/anzeige dürfen auch beide None sein - das löscht ein zuvor eingetragenes
    Ergebnis wieder (z.B. wenn in der Ergebniserfassung beide Felder einer Zeile geleert
    werden). Die CHECK-Constraints auf den Spalten (BETWEEN 0 AND 60/40) greifen bei
    NULL nicht, SQLite wertet einen NULL-Vergleich nicht als Verletzung.

    commit=False (Sammelspeichern der Ergebniserfassung, Lasttest 16.10.2026): der Aufrufer
    committet selbst. Ein Fehler rollt über _mit_rollback die GANZE offene Transaktion
    zurück, also auch die vorher ohne Commit geschriebenen Ergebnisse."""
    if disziplin not in DISZIPLIN_SPALTEN:
        raise ValueError(f"Unbekannte Disziplin: {disziplin!r}")
    spalte_suche, spalte_anzeige = DISZIPLIN_SPALTEN[disziplin]
    conn.execute(
        f"UPDATE ergebnisse SET {spalte_suche} = ?, {spalte_anzeige} = ? WHERE teilnehmer_id = ?",
        (suche, anzeige, teilnehmer_id),
    )
    if commit:
        conn.commit()

def pruefe_notiz(text) -> str | None:
    """Normalisiert eine Notiz zum Bewertungsbogen: None oder ein Text, der getrimmt wird; leer
    ergibt None. Wirft ValueError (deutsche Meldung) bei einem anderen Typ oder mehr als NOTIZ_MAX
    Zeichen. Gemeinsam genutzt von setze_notiz() und dem Zurückholen aus dem Web."""
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValueError("Die Notiz muss ein Text sein.")
    text = text.strip()
    if len(text) > NOTIZ_MAX:
        raise ValueError(f"Die Notiz ist zu lang (höchstens {NOTIZ_MAX} Zeichen, eingegeben {len(text)}).")
    return text or None

def skizze_hoechstwerte(disziplin: str, stufe: int) -> tuple[int, int | None]:
    """Größte zulässige Position und Kammer (None = keine Kammer) der Skizze einer Disziplin in der LK."""
    if disziplin not in POSITION_SPALTEN:
        raise ValueError(f"Unbekannte Disziplin: {disziplin!r}")
    if disziplin == "Behältnisstrecke":
        if stufe not in BEHAELTNIS_POSITIONEN:
            raise ValueError(f"Unbekannte Leistungsklasse: {stufe!r}")
        return BEHAELTNIS_POSITIONEN[stufe], BEHAELTNIS_KAMMERN[stufe]
    return RASTER_FELDER, None


def _skizzen_zahl(wert, hoechst: int, was: str) -> int | None:
    if wert is None or wert == "":
        return None
    if isinstance(wert, bool):
        raise ValueError(f"{was} muss eine Zahl sein.")
    if isinstance(wert, str):
        wert = wert.strip()
        if not wert.isdigit() or not wert.isascii():
            raise ValueError(f"{was} muss eine Zahl von 1 bis {hoechst} sein.")
        wert = int(wert)
    if not isinstance(wert, int) or not 1 <= wert <= hoechst:
        raise ValueError(f"{was} muss eine Zahl von 1 bis {hoechst} sein.")
    return wert


def pruefe_skizze(disziplin: str, stufe: int, position, kammer=None) -> tuple[int | None, int | None]:
    """Prüft die Angaben der Skizze (B21, Marco 05.12.2026): Position 1-9 im 3x3-Raster (Trümmerfeld,
    Fläche) bzw. Behältnis-Nr. 1-6/8/10 und Kammer-Nr. 1-3/4/5 je LK (Behältnisstrecke). Leer oder None
    = keine Angabe. Liefert (position, kammer) als int oder None; ValueError (deutsche Meldung) sonst.
    Eine Kammer außerhalb der Behältnisstrecke ist ein Fehler."""
    hoechst_pos, hoechst_kammer = skizze_hoechstwerte(disziplin, stufe)
    was = "Die Behältnis-Nr." if disziplin == "Behältnisstrecke" else "Das Feld der Skizze"
    pos = _skizzen_zahl(position, hoechst_pos, was)
    if hoechst_kammer is None:
        if kammer not in (None, ""):
            raise ValueError("Eine Kammer-Nr. gibt es nur bei der Behältnisstrecke.")
        return pos, None
    return pos, _skizzen_zahl(kammer, hoechst_kammer, "Die Kammer-Nr.")


@_mit_rollback
def setze_skizze(
    conn: sqlite3.Connection, teilnehmer_id: int, disziplin: str, position, kammer=None, *, commit: bool = True,
) -> None:
    """Speichert die Skizzen-Angabe einer Disziplin (B21) und schreibt nur deren Spalten. Geprüft wird
    gegen die LK des Teilnehmers (pruefe_skizze); unbekannter Teilnehmer ergibt ValueError. Fehlt die
    Ergebniszeile, wird sie angelegt. Vorher SELECT statt cursor.rowcount, wie setze_notiz."""
    if disziplin not in POSITION_SPALTEN:
        raise ValueError(f"Unbekannte Disziplin: {disziplin!r}")
    zeile = conn.execute("SELECT stufe FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone()
    if not zeile:
        raise ValueError(f"Unbekannter Teilnehmer: {teilnehmer_id!r}")
    pos, kammer = pruefe_skizze(disziplin, zeile["stufe"], position, kammer)
    spalten = skizzen_spalten(disziplin)
    werte = (pos, kammer)[: len(spalten)]
    if conn.execute("SELECT 1 FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone():
        conn.execute(f"UPDATE ergebnisse SET {', '.join(f'{s} = ?' for s in spalten)} WHERE teilnehmer_id = ?",
                     (*werte, teilnehmer_id))
    else:
        conn.execute(f"INSERT INTO ergebnisse (teilnehmer_id, {', '.join(spalten)}) "
                     f"VALUES (?, {', '.join('?' for _ in spalten)})", (teilnehmer_id, *werte))
    if commit:
        conn.commit()


@_mit_rollback
def setze_notiz(
    conn: sqlite3.Connection, teilnehmer_id: int, disziplin: str, text: str | None, *, commit: bool = True,
) -> None:
    """Speichert die Notiz zum Bewertungsbogen einer Disziplin (Marco 18.11.2026) und schreibt nur
    diese eine Spalte. Der Text wird getrimmt, leer ergibt NULL (Notiz gelöscht). Unbekannte
    Disziplin, ein Text über NOTIZ_MAX Zeichen oder ein unbekannter Teilnehmer ergeben ValueError.
    Fehlt die Ergebniszeile (add_teilnehmer legt sie sonst immer an), wird sie angelegt.
    commit=False wie bei eintragen_ergebnis()."""
    if disziplin not in NOTIZ_SPALTEN:
        raise ValueError(f"Unbekannte Disziplin: {disziplin!r}")
    wert = pruefe_notiz(text)
    spalte = NOTIZ_SPALTEN[disziplin]
    # SELECT statt cursor.rowcount: Der PostgreSQL-Wrapper (_PostgresCursor) kannte es bis 27.12.2026 nicht
    # (der Bogen im Container lief deshalb auf einen 500er, obwohl die SQLite-Tests grün waren).
    if not conn.execute("SELECT 1 FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone():
        raise ValueError(f"Unbekannter Teilnehmer: {teilnehmer_id!r}")
    if conn.execute("SELECT 1 FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone():
        conn.execute(f"UPDATE ergebnisse SET {spalte} = ? WHERE teilnehmer_id = ?", (wert, teilnehmer_id))
    else:
        conn.execute(f"INSERT INTO ergebnisse (teilnehmer_id, {spalte}) VALUES (?, ?)", (teilnehmer_id, wert))
    if commit:
        conn.commit()


def _verbundene_meldungen(meldungen: list[dict], merkmale: dict, teilnehmer_id: int) -> list[dict]:
    """L2: die Meldungen aus `meldungen` (Reihenfolge bleibt), die mit `teilnehmer_id` über eine Kette gleicher
    Kennzeichnung oder gleichen Hundeführers + Rufnamens verbunden sind; `merkmale` ist id -> (chip_schluessel,
    hund_schluessel). Die Menge enthält zu jeder vorkommenden Kennzeichnung und jedem vorkommenden Namen alle
    Meldungen damit. hunde_gruppieren bildet darauf deshalb für den Start dieselbe Gruppe wie über alle Meldungen:
    Ob eine Meldung ohne Kennzeichnung zu einem Chip gehört, hängt nur an den Meldungen ihres Namens, und die
    Mitglieder einer Gruppe hängen alle über Kennzeichnung oder Namen mit dem Start zusammen."""
    if not any(t["id"] == teilnehmer_id for t in meldungen):
        return []
    je_chip: dict[str, list[int]] = {}
    je_name: dict[tuple, list[int]] = {}
    for t in meldungen:
        chip, name = merkmale[t["id"]]
        if chip:
            je_chip.setdefault(chip, []).append(t["id"])
        if name is not None:
            je_name.setdefault(name, []).append(t["id"])
    gefunden, offen = {teilnehmer_id}, [teilnehmer_id]
    chips_gesehen: set[str] = set()
    namen_gesehen: set[tuple] = set()
    while offen:
        chip, name = merkmale[offen.pop()]
        nachbarn: list[int] = []
        if chip and chip not in chips_gesehen:
            chips_gesehen.add(chip)
            nachbarn += je_chip[chip]
        if name is not None and name not in namen_gesehen:
            namen_gesehen.add(name)
            nachbarn += je_name[name]
        for tid in nachbarn:
            if tid not in gefunden:
                gefunden.add(tid)
                offen.append(tid)
    return [t for t in meldungen if t["id"] in gefunden]


def _lade_hunde_meldungen(conn: sqlite3.Connection) -> tuple[list[dict], dict[int, tuple]]:
    """Alle Meldungen mit den Spalten zum Wiedererkennen von Hund und Hundeführer, dazu je ID ihre Merkmale
    (chip_schluessel, hund_schluessel) - für _weitere_meldungen_des_hundes."""
    alle = [dict(z) for z in conn.execute(
        "SELECT id, chip_nr, nachname, vorname, rufname_hund, keine_teilnahme FROM teilnehmer "
        "ORDER BY startnummer, nachname").fetchall()]
    return alle, {t["id"]: (chip_schluessel(t), hund_schluessel(t)) for t in alle}


def weitere_starts_des_hundes(conn: sqlite3.Connection, teilnehmer_id: int, nur_teilnehmende: bool = True) -> list[int]:
    """PO3: IDs der übrigen Meldungen desselben Hundes in diesem Termin (Vorgabe: nur teilnehmende, siehe
    nur_teilnehmende unten), zusammengefasst wie bei PO2
    (db_stamm.hunde_gruppieren: Kennzeichnung bei beiden, sonst Hundeführer + Rufname). Passt eine Meldung ohne
    Kennzeichnung zu mehreren Hunden mit verschiedener Kennzeichnung, ist sie nicht eindeutig: Von ihr aus und auf
    sie wird nichts übertragen, außer auf Meldungen ohne Kennzeichnung mit demselben Namen (Marco 16.12.2026).
    Mit nur_teilnehmende=False kommen die Meldungen mit "keine Teilnahme" desselben Hundes dazu (DQ-Weitergabe,
    Funktionstest 12/2026, N2). Die Zuordnung der teilnehmenden Starts bleibt dabei dieselbe: Ein zurückgezogener
    Start mit anderem Chip macht einen teilnehmenden Start ohne Chip nicht mehrdeutig.

    L2 (Lasttest 12/2026, Marco 16.12.2026): Statt alle Meldungen zweimal zu laden und zu gruppieren, liest die
    Funktion nur die nötigen Spalten einmal, berechnet die Merkmale je Meldung einmal und gruppiert nur die
    Meldungen, die über gleiche Kennzeichnung oder gleichen Hundeführer + Rufname mit dem Start verbunden sind
    (_verbundene_meldungen). Das Ergebnis ist dasselbe wie mit hunde_gruppieren über alle Meldungen."""
    return _weitere_meldungen_des_hundes(*_lade_hunde_meldungen(conn), teilnehmer_id, nur_teilnehmende)


def _weitere_meldungen_des_hundes(
    alle: list[dict], merkmale: dict[int, tuple], teilnehmer_id: int, nur_teilnehmende: bool,
) -> list[int]:
    """Kern von weitere_starts_des_hundes auf schon geladenen Meldungen (_lade_hunde_meldungen)."""
    def gruppe_von(meldungen: list[dict]) -> list[int]:
        for gruppe in hunde_gruppieren(_verbundene_meldungen(meldungen, merkmale, teilnehmer_id)):
            if any(t["id"] == teilnehmer_id for t in gruppe):
                return [t["id"] for t in gruppe if t["id"] != teilnehmer_id]
        return []

    teilnehmende = gruppe_von([t for t in alle if not t["keine_teilnahme"]])
    if nur_teilnehmende:
        return teilnehmende
    zurueckgezogen = {t["id"] for t in alle if t["keine_teilnahme"]}
    if teilnehmer_id in zurueckgezogen:  # der Start selbst ist zurückgezogen: die ganze Gruppe
        return gruppe_von(alle)
    dazu = {tid for tid in gruppe_von(alle) if tid in zurueckgezogen}
    return [t["id"] for t in alle if t["id"] in dazu or t["id"] in teilnehmende]

@_mit_rollback
def setze_stechen_sieger(conn: sqlite3.Connection, sieger_id: int | None, gruppe_ids: list[int]) -> None:
    """S1 (Marco 03.10.2026): legt den Sieger eines Stechens fest - alle `gruppe_ids` (die
    Punktgleichen auf Platz 1) verlieren die Markierung, `sieger_id` bekommt sie. Mit
    sieger_id=None wird das Stechen wieder auf "offen" gesetzt. Fehlt inzwischen ein Start der
    Gruppe, wirft sie TeilnehmerGeloescht und ändert nichts."""
    for tid in gruppe_ids:
        _vorhandener_teilnehmer(conn, tid)
    for tid in gruppe_ids:
        conn.execute(
            "UPDATE ergebnisse SET stechen_sieger = ? WHERE teilnehmer_id = ?",
            (int(tid == sieger_id), tid),
        )
    conn.commit()

def disziplin_punkte(ergebnis: dict, disziplin: str) -> int | None:
    """Summe aus Such- und Anzeigeleistung einer einzelnen Disziplin, oder None,
    wenn eine der beiden noch nicht erfasst ist (auch bei fehlender Ergebniszeile `{}`).
    Die eine Vollständigkeitsregel für Auswertung, Web-Teilnehmerliste und Bogen."""
    s_spalte, a_spalte = DISZIPLIN_SPALTEN[disziplin]
    suche, anzeige = ergebnis.get(s_spalte), ergebnis.get(a_spalte)
    if suche is None or anzeige is None:
        return None
    return suche + anzeige

def disziplinen_von(teilnehmer: dict) -> list[str]:
    """Die Disziplinen eines Starts: beim Dreikampf alle drei, sonst die eine."""
    return [teilnehmer["disziplin"]] if teilnehmer["art"] == "ED" else list(ALLE_DISZIPLINEN)

def teilpunkte_je_disziplin(ergebnis: dict, neue_po: bool) -> dict[str, int | None]:
    """Punkte je Disziplin eines Dreikampfs bei Teilbewertung, None = nichts zu zeigen. Ab der neuen PO zählt ein leeres Feld
    0, damit die Summe nachvollziehbar ist (Marco 15.12.2026); vorher stehen nur vollständige Disziplinen da."""
    punkte: dict[str, int | None] = {}
    for disziplin, spalten in DISZIPLIN_SPALTEN.items():
        werte = [ergebnis.get(spalte) for spalte in spalten]
        fehlt = all(w is None for w in werte) if neue_po else None in werte
        punkte[disziplin] = None if fehlt else sum(w or 0 for w in werte)
    return punkte

def _teilpunkte(teilnehmer: dict, ergebnis: dict) -> int:
    """R7: Summe aller eingetragenen Punkte der Disziplinen des Teilnehmers (leere Felder
    zählen 0) - für die Teilbewertung nach einem Abbruch mit Grund."""
    return sum(ergebnis.get(spalte) or 0 for d in disziplinen_von(teilnehmer) for spalte in DISZIPLIN_SPALTEN[d])

def _suchpunkte(teilnehmer: dict, ergebnis: dict) -> int:
    """PO1 (neue PO 15.3, Marco 15.12.2026): Suchpunkte für den Gleichstand - bei einer
    Einzeldisziplin die Suchleistung, beim Dreikampf die Summe der drei Suchleistungen."""
    return sum(ergebnis.get(DISZIPLIN_SPALTEN[d][0]) or 0 for d in disziplinen_von(teilnehmer))

def wertnote_aus_punkten(teilnehmer: dict, ergebnis: dict):
    """Berechnet die Wertnote (inkl. Mindestpunktzahl-je-Disziplin-Prüfung, siehe
    shs_core.berechne_wertnote_ed/_dk) - oder None, wenn noch nicht alle nötigen
    Disziplin-Ergebnisse erfasst sind."""
    if teilnehmer["art"] == "ED":
        punkte = disziplin_punkte(ergebnis, teilnehmer["disziplin"])
        if punkte is None:
            return None
        return berechne_wertnote_ed(punkte)

    # DK: alle drei Disziplinen müssen vollständig erfasst sein
    einzelpunkte = [disziplin_punkte(ergebnis, d) for d in ALLE_DISZIPLINEN]
    if any(p is None for p in einzelpunkte):
        return None
    truemmerfeld, flaechensuche, behaeltnisstrecke = einzelpunkte
    return berechne_wertnote_dk(truemmerfeld, flaechensuche, behaeltnisstrecke)

def pruefung_bezeichnung(art: str, stufe, disziplin: str | None) -> str:
    """Bezeichnung einer Prüfung wie auf dem Anmeldeformular („DK LK 1“, „Trümmer LK 2“,
    „Behältnisse LK 3“, „Fläche LK 1“) - eine Schreibweise für Listen, Filter, Zeitplan,
    Auswertung und PDFs (Nachtest 2, N5). Unbekannte Kombinationen (z. B. beschädigte Daten)
    ergeben „<Art> LK <Stufe> <Disziplin>“."""
    try:
        pruefung = pruefung_nach_kuerzel(pruefungs_kuerzel(art, int(stufe), disziplin))
    except (TypeError, ValueError):
        pruefung = None
    if pruefung is not None:
        return pruefung.bezeichnung
    return " ".join(str(teil) for teil in (art, "LK", stufe, disziplin if art != "DK" else None) if teil)

def leistungsklasse_label(teilnehmer: dict) -> str:
    """Menschenlesbares Label der Prüfung eines Teilnehmers (pruefung_bezeichnung) - dient
    auch als Filterkriterium in der GUI (Ergebniserfassung/Auswertung)."""
    return pruefung_bezeichnung(teilnehmer["art"], teilnehmer["stufe"], teilnehmer["disziplin"])

def zeitplan_bezeichnung(art: str, stufe, disziplin: str | None) -> str:
    """Bezeichnung eines Prüfungsblocks im Zeitplan: wie pruefung_bezeichnung, beim Dreikampf
    mit der Disziplin des Blocks („DK LK 1 – Trümmerfeld“), da er je Disziplin geplant wird."""
    if art == "DK":
        return f"{pruefung_bezeichnung(art, stufe, None)} – {disziplin}" if disziplin else pruefung_bezeichnung(art, stufe, None)
    return pruefung_bezeichnung(art, stufe, disziplin)

def pruefung_sortierschluessel(bezeichnung: str) -> tuple:
    """Sortierung von Prüfungsbezeichnungen in der Reihenfolge des Anmeldeformulars (DK,
    Trümmer, Behältnisse, Fläche, je LK 1-3) statt alphabetisch; Unbekanntes ans Ende."""
    if bezeichnung in _FORMULAR_POSITION:
        return (_FORMULAR_POSITION[bezeichnung], "")
    return (len(ALLE_PRUEFUNGEN), sortierschluessel_text(bezeichnung))

def sortiere_pruefungen(bezeichnungen) -> list[str]:
    """Prüfungsbezeichnungen in der Reihenfolge des Anmeldeformulars (pruefung_sortierschluessel)
    - eine Stelle für alle Listen, Filter und PDFs (QS B22, W1)."""
    return sorted(bezeichnungen, key=pruefung_sortierschluessel)

# Konstanten für die Richter-Bedarfsberechnung nach Vorgabe des Vereins: 1
# Einzeldisziplin (ED) = 1 Einheit, 1 Dreikampf (DK) = 3 Einheiten (ein Dreikampf-
# Teilnehmer durchläuft alle drei Disziplinen und bindet einen Richter entsprechend
# länger). Ein Richter darf höchstens 36 Einheiten an einem Prüfungstag richten -
# die benötigte Richterzahl ergibt sich aus den Gesamteinheiten, aufgerundet. Zentral hier
# statt doppelt gepflegt (analog dazu, wie shs_core.py die Wertnoten-Logik zentralisiert):
# gemeinsame Grundlage für pdf_export.erstelle_leistungsrichter_bedarf_pdf() und
# berechne_teilnehmer_lk_uebersicht() unten.
LR_EINHEITEN_JE_ART = {"ED": 1, "DK": 3}

LR_EINHEITEN_PRO_RICHTER = 36

def berechne_teilnehmer_lk_uebersicht(conn) -> dict:
    """Liefert eine Übersicht der Teilnehmerzahlen je Art/Leistungsklasse (bei ED
    zusätzlich je Disziplin aufgeschlüsselt), sowie die daraus resultierende Anzahl
    benötigter Richter. Grundlage für die Ansicht „Richter & Behältnisse“
    (siehe desktop_bedarf.py) - fachlich identisch mit
    pdf_export.erstelle_leistungsrichter_bedarf_pdf() (nutzt dieselben Konstanten
    LR_EINHEITEN_JE_ART/LR_EINHEITEN_PRO_RICHTER, daher immer konsistente Zahlen
    zwischen GUI-Reiter und PDF-Export).

    Rückgabe:
    {
        "ed": {
            1: {"Trümmerfeld": int, "Flächensuche": int, "Behältnisstrecke": int, "summe": int, "abteilungen": int},
            2: {...gleiche Struktur...},
            3: {...gleiche Struktur...},
        },
        "ed_summe": int,
        "dk": {
            1: {"summe": int, "abteilungen": int},
            2: {...gleiche Struktur...},
            3: {...gleiche Struktur...},
        },
        "dk_summe": int,
        "teilnehmer_gesamt": int,
        "abteilungen_gesamt": int,
        "leistungsrichter_benoetigt": int,
    }

    "Abteilungen" je Teilnehmer = LR_EINHEITEN_JE_ART[art] (ED=1, DK=3) - deckt sich mit
    der Originalvorlage ("Übersicht Teilnehmer"-Tabellenblatt), wo ein Dreikampf-Hund als
    3 Abteilungen zählt (eine je Disziplin) und ein ED-Hund als 1 Abteilung.
    "leistungsrichter_benoetigt" = ceil(abteilungen_gesamt / LR_EINHEITEN_PRO_RICHTER),
    0 wenn abteilungen_gesamt == 0 (kein aufgerundetes ceil(0/36) das fälschlich 0 ergäbe
    - math.ceil(0/36) ist ohnehin 0, aber explizit behandeln macht die Absicht klarer,
    analog zum bestehenden Muster in pdf_export.erstelle_leistungsrichter_bedarf_pdf())."""
    teilnehmer = list_teilnehmer(conn, nur_teilnehmende=True)

    ed = {
        stufe: {
            **{disziplin: 0 for disziplin in ALLE_DISZIPLINEN},
            "summe": 0,
            "abteilungen": 0,
        }
        for stufe in (1, 2, 3)
    }
    dk = {stufe: {"summe": 0, "abteilungen": 0} for stufe in (1, 2, 3)}

    for t in teilnehmer:
        abteilungen_je_teilnehmer = LR_EINHEITEN_JE_ART[t["art"]]
        if t["art"] == "ED":
            gruppe = ed[t["stufe"]]
            gruppe[t["disziplin"]] += 1
        else:
            gruppe = dk[t["stufe"]]
        gruppe["summe"] += 1
        gruppe["abteilungen"] += abteilungen_je_teilnehmer

    ed_summe = sum(gruppe["summe"] for gruppe in ed.values())
    dk_summe = sum(gruppe["summe"] for gruppe in dk.values())
    abteilungen_gesamt = sum(gruppe["abteilungen"] for gruppe in ed.values()) + sum(
        gruppe["abteilungen"] for gruppe in dk.values()
    )
    leistungsrichter_benoetigt = (
        math.ceil(abteilungen_gesamt / LR_EINHEITEN_PRO_RICHTER) if abteilungen_gesamt else 0
    )

    return {
        "ed": ed,
        "ed_summe": ed_summe,
        "dk": dk,
        "dk_summe": dk_summe,
        "teilnehmer_gesamt": ed_summe + dk_summe,
        "abteilungen_gesamt": abteilungen_gesamt,
        "leistungsrichter_benoetigt": leistungsrichter_benoetigt,
    }

#: R18 (PO 01.07.2022, I.3.1 und III.A: mindestens 8 Teilnehmer je Prüfung; Marco 28.11.2026): Zähleinheit ist
#: die Art mit Leistungsklasse (ED LK 1 mit allen Disziplinen zusammen, DK LK 1).
MINDESTTEILNEHMER_JE_PRUEFUNG = 8

def pruefungen_unter_mindestzahl(uebersicht: dict) -> list[tuple[str, int]]:
    """Art/Leistungsklasse mit mindestens einem, aber weniger als MINDESTTEILNEHMER_JE_PRUEFUNG Teilnehmern
    als [("ED LK 1", 5), ...] in der Reihenfolge ED 1-3, DK 1-3. `uebersicht` ist das Ergebnis von
    berechne_teilnehmer_lk_uebersicht. Leere Prüfungen werden nicht genannt (nicht angeboten)."""
    ergebnis = []
    for art in ("ed", "dk"):
        for stufe in (1, 2, 3):
            anzahl = uebersicht[art][stufe]["summe"]
            if 0 < anzahl < MINDESTTEILNEHMER_JE_PRUEFUNG:
                ergebnis.append((f"{art.upper()} LK {stufe}", anzahl))
    return ergebnis

def mindestzahl_hinweis(uebersicht: dict) -> str | None:
    """Hinweistext zu pruefungen_unter_mindestzahl (Ansicht „Richter & Behältnisse“ und Richter-Bedarf-PDF) oder
    None. Wortlaut an beiden Stellen gleich (B6, Marco 16.12.2026): die Mindestzahl ist ein Hinweis, kein Verbot."""
    zu_wenig = pruefungen_unter_mindestzahl(uebersicht)
    if not zu_wenig:
        return None
    return (f"Hinweis (kein Verbot): Prüfungen mit weniger als {MINDESTTEILNEHMER_JE_PRUEFUNG} Starts: "
            + ", ".join(f"{name} ({anzahl})" for name, anzahl in zu_wenig) + ".")

# Anzahl Behältnis-Positionen der Behältnisstrecke je Leistungsklasse (BEHAELTNIS_POSITIONEN) steht
# seit B21 in db_verbindung.py: gemeinsame Grundlage für die Behältnis-Skizze in pdf_export.py,
# berechne_behaeltnis_bedarf() unten und die Prüfung der Skizzen-Angaben (pruefe_skizze).

# Texte und Rechnung der Behältnisse - gemeinsam für die Anzeige (desktop_behaeltnisse.py) und die
# Richter-Bedarf-PDF, damit beide denselben Inhalt haben (Marco 23.12.2026).
BEHAELTNIS_BEDARF_TITEL = "Vorgeschlagene Anzahl Behältnisse"
BEHAELTNIS_KLASSEN_SATZ = "Jede Klasse braucht eigene Behältnisse, sie unterscheiden sich in Art und Größe."
BEHAELTNIS_RECHNUNG_TITEL = "So wird gerechnet"
BEHAELTNIS_BEDARF_SPALTEN = ["Klasse", "Starts", "leer", "mit Gegenstand", "Verleitung", "zusammen"]
BEHAELTNIS_RECHNUNG_SAETZE = (
    "Gezählt werden alle Starts mit Behältnisstrecke (Einzeldisziplin und Dreikampf). Leere Behältnisse "
    "einmal je Klasse, mit Gegenstand für jeden Start ein frisches.",
    "Auf der Strecke stehen gleichzeitig nur "
    + ", ".join(f"{anzahl} (LK {stufe})" for stufe, anzahl in BEHAELTNIS_POSITIONEN.items())
    + " Behältnisse. Separate Behältnisse mit Verleitung ersetzen dort leere, der Rest liegt zum "
    "Wechseln bereit.",
)

#: PO6 (Marco 15.12.2026): Behältnisse mit Material-Verleitung auf der Strecke der LK 3 - bisher
#: 1 Material-/baugleicher Gegenstand, ab der neuen PO drei materialähnliche Gegenstände in drei
#: Behältnissen (VDH PO-SHS 12.3).
MATERIAL_VERLEITUNGEN_JE_TEILNEHMER = 1
MATERIAL_VERLEITUNGEN_JE_TEILNEHMER_2027 = 3

def behaeltnis_lk3_texte(neue_po: bool) -> dict:
    """Texte zu den drei Fällen der LK 3: "titel", "faelle" (Reihenfolge wie die Zeilen aus
    behaeltnis_bedarf) und "hinweis". Fälle und Hinweis gelten vor und nach dem 01.01.2027 gleich
    (Marco 23.12.2026), nur der Titel nennt die Verleitung wie die jeweilige Prüfungsordnung."""
    return {
        "titel": "LK 3 hängt davon ab, wo die Verleitungen (materialähnliche Gegenstände) liegen" if neue_po
                 else "LK 3 hängt davon ab, wo die Verleitung (Material-/baugleicher Gegenstand) liegt",
        "faelle": ("in vorhandenen Behältnissen", "separat, gleiche Suchgegenstände",
                   "separat, unterschiedliche Suchgegenstände"),
        "hinweis": "Die materialähnlichen Gegenstände richten sich nach dem Suchgegenstand. Bei unterschiedlichen "
                   "Suchgegenständen braucht jeder Start eigene. Ob sie in zusätzlichen Behältnissen bereitliegen, "
                   "bitte mit dem Richter klären.",
    }

def behaeltnis_bedarf(starts: dict[int, int], neue_po: bool) -> dict:
    """Vorgeschlagene Anzahl Behältnisse aus den Starts mit Behältnisstrecke je Leistungsklasse
    (Marco 23.12.2026). Bei n > 0 Starts einer LK: Positionen - 1 leere (einmal je LK) und n mit
    Gegenstand, also LK 1 5+n, LK 2 7+n, LK 3 9+n. In LK 3 kommen je nach Unterbringung der
    v Verleitungen (3, bis 31.12.2026 1) dazu: nichts (in vorhandenen Behältnissen), v (separat,
    gleiche Suchgegenstände) oder v*n (separat, unterschiedliche Suchgegenstände). Bei n == 0 ist alles 0.

    Rückgabe:
    - "neue_po",
    - "klassen": je LK "stufe", "bezeichnung", "starts", "von", "bis" (von == bis außer in LK 3),
    - "zeilen": Aufschlüsselung mit "bezeichnung", "fall" (nur LK 3 mit Starts, sonst None), "starts",
      "leer", "mit_gegenstand", "verleitung", "gesamt"; LK 3 mit Starts hat drei Zeilen,
    - "gesamt": Summen aller Klassen, aufsteigend und ohne Doppelte (eine je verschiedenem LK-3-Fall).
      Das hebt „keine Gesamtzeile“ vom 25.09.2026 auf."""
    v = MATERIAL_VERLEITUNGEN_JE_TEILNEHMER_2027 if neue_po else MATERIAL_VERLEITUNGEN_JE_TEILNEHMER
    klassen, zeilen = [], []
    summen = [0, 0, 0]
    for stufe, positionen in BEHAELTNIS_POSITIONEN.items():
        n = starts.get(stufe, 0)
        leer = positionen - 1 if n else 0
        faelle = ([(None, 0)] if stufe != 3 or not n
                  else list(zip(behaeltnis_lk3_texte(neue_po)["faelle"], (0, v, v * n))))
        werte = [leer + n + verleitung for _fall, verleitung in faelle]
        for (fall, verleitung), gesamt in zip(faelle, werte):
            zeilen.append({"bezeichnung": f"LK {stufe}", "fall": fall, "starts": n, "leer": leer,
                           "mit_gegenstand": n, "verleitung": verleitung, "gesamt": gesamt})
        klassen.append({"stufe": stufe, "bezeichnung": f"LK {stufe}", "starts": n,
                        "von": min(werte), "bis": max(werte)})
        summen = [summe + wert for summe, wert in zip(summen, werte if len(werte) == 3 else werte * 3)]
    return {"neue_po": neue_po, "klassen": klassen, "zeilen": zeilen, "gesamt": sorted(set(summen))}

def behaeltnis_gesamt_text(bedarf: dict) -> str:
    """Kleine Zeile unter den Zahlen je Klasse, z. B. „Alle Klassen zusammen: 24, 27 oder 30 Behältnisse,
    je nach Verleitung in LK 3“."""
    *vorne, letzte = bedarf["gesamt"]
    if not vorne:
        return f"Alle Klassen zusammen: {letzte} Behältnisse"
    return (f"Alle Klassen zusammen: {', '.join(map(str, vorne))} oder {letzte} Behältnisse, "
            "je nach Verleitung in LK 3")

def behaeltnis_bedarf_zeilentexte(zeile: dict) -> list[str]:
    """Eine Zeile der Aufschlüsselung (behaeltnis_bedarf, "zeilen") als Anzeigetexte in der Reihenfolge
    von BEHAELTNIS_BEDARF_SPALTEN."""
    bezeichnung = zeile["bezeichnung"] + (f", {zeile['fall']}" if zeile["fall"] else "")
    return [bezeichnung] + [str(zeile[feld]) for feld in ("starts", "leer", "mit_gegenstand", "verleitung", "gesamt")]

def berechne_behaeltnis_bedarf(conn) -> dict:
    """behaeltnis_bedarf() für den Termin: gezählt werden alle Teilnehmenden, die die Behältnisstrecke
    laufen (ED mit Disziplin Behältnisstrecke und alle DK). Grundlage für die Anzeige
    (desktop_behaeltnisse.py) und die Richter-Bedarf-PDF (pdf_export.py)."""
    starts = {stufe: 0 for stufe in BEHAELTNIS_POSITIONEN}
    for t in list_teilnehmer(conn, nur_teilnehmende=True):
        if t["art"] == "DK" or t["disziplin"] == "Behältnisstrecke":
            starts[t["stufe"]] += 1
    return behaeltnis_bedarf(starts, neue_po_gilt_fuer_veranstaltung(conn))

_GEGENSTAND_FELDER = ("gegenstand_1", "gegenstand_2", "gegenstand_3")

def verschiedene_gegenstaende(teilnehmer: dict) -> list[str]:
    """Die erfassten Gegenstände ohne Doppelte, je in der Schreibweise des ersten. Groß-/Kleinschreibung und Leerraum
    zählen nicht als Unterschied („Ball“ = „ball “), Marco 28.11.2026."""
    texte: dict[str, str] = {}
    for feld in _GEGENSTAND_FELDER:
        text = " ".join(str(teilnehmer.get(feld) or "").split())
        if text:
            texte.setdefault(text.casefold(), text)
    return list(texte.values())

def dk_lk1_gegenstand(teilnehmer: dict) -> str | None:
    """Der eine Suchgegenstand im Dreikampf LK 1. Er gilt für alle drei Disziplinen (bisherige PO „SHS LK 1: Ein
    Suchgegenstand“, neue PO 11.3.2), auch ohne oder mit nur begonnener Zuordnung (Frage 80/81, 24.12.2026). None bei
    jeder anderen Prüfung und wenn keiner oder mehrere verschiedene erfasst sind - dann zählt nur die Zuordnung."""
    if teilnehmer.get("art") != "DK" or teilnehmer.get("stufe") != 1:
        return None
    verschiedene = verschiedene_gegenstaende(teilnehmer)
    return verschiedene[0] if len(verschiedene) == 1 else None

def gegenstand_fuer_disziplin(teilnehmer: dict, disziplin: str) -> str | None:
    """Liefert den (frei eingetragenen) Gegenstand, der der angegebenen Disziplin
    zugeordnet ist - oder None, wenn keiner der drei Gegenstände 1-3 dieser Disziplin
    zugeordnet ist (z.B. weil alle auf "frei" stehen, oder für ED ohne hinterlegte
    Zuordnung). Jeder der drei Gegenstände hat eine eigene, frei wählbare Zuordnung
    (gegenstand_N_disziplin: Trümmerfeld/Flächensuche/Behältnisstrecke/None="frei") -
    es gibt bewusst KEINE automatische Zuordnung nach Position (Gegenstand 1 also nicht
    automatisch Trümmerfeld usw.), da das nicht zuverlässig der tatsächlichen Zuteilung
    entsprach. Einzige Ausnahme: der eine Gegenstand im Dreikampf LK 1 (dk_lk1_gegenstand).
    Fließt in die Bewertungsbögen (PDF und Web) und die Etiketten der Behältnisse ein."""
    for feld in _GEGENSTAND_FELDER:
        if teilnehmer.get(feld) and teilnehmer.get(f"{feld}_disziplin") == disziplin:
            return teilnehmer[feld]
    return dk_lk1_gegenstand(teilnehmer)

def _dk_gegenstand_status(teilnehmer: dict, stufe: int) -> str:
    """Prüft die Gegenstände für Dreikampf (DK) gegen die mit Marco am 23.09.
    präzisierte Leistungsklassen-Regel (Fix 4 vom 16.09. weitergeführt, siehe
    Fortschritt.md): LK1 = mind. 1, LK2 = mind. 2, LK3 = 3 unterschiedliche
    Gegenstand-Texte.
    - Stehen alle Gegenstände auf "gesucht in: frei", reicht diese Mindestanzahl - das ist
      ein gültiger Zustand ohne jede Meldung.
    - Sobald mindestens eine Disziplin ausgewählt ist, müssen alle 3 Disziplinen
      (Trümmerfeld/Flächensuche/Behältnisstrecke) einem Gegenstand zugeordnet sein
      (derselbe Text darf dafür in mehreren Feldern stehen) - mit mindestens der
      Mindestanzahl unterschiedlicher zugeordneter Texte. Ein solcher Mischfall ist nur
      ein Hinweis, kein Fehler.
    - LK1 mit genau einem Gegenstand ist immer "ok": er gilt für alle drei Disziplinen
      (24.12.2026, dk_lk1_gegenstand).
    Nutzt aus, dass eine Disziplin nie zwei Gegenstand-Feldern zugleich zugeordnet sein
    kann (wird beim Speichern in TeilnehmerDialog._pruefen_und_akzeptieren,
    desktop_dialoge_teilnehmer.py, verhindert).

    Liefert "ok", "fehlt" (zu wenig unterschiedliche Gegenstand-Texte - echter Fehler)
    oder "nicht_zugeordnet" (genug Texte, aber die begonnene Disziplin-Zuordnung ist
    unvollständig - nur Hinweis)."""
    mindestanzahl = {1: 1, 2: 2, 3: 3}.get(stufe, 3)
    if len(verschiedene_gegenstaende(teilnehmer)) < mindestanzahl:
        return "fehlt"
    if stufe == 1 and len(verschiedene_gegenstaende(teilnehmer)) == 1:
        return "ok"  # der eine Gegenstand gilt für alle drei Disziplinen (dk_lk1_gegenstand)
    text_je_disziplin: dict[str, str] = {}
    for feld in _GEGENSTAND_FELDER:
        disziplin = teilnehmer.get(f"{feld}_disziplin")
        text = teilnehmer.get(feld)
        if disziplin and text:
            text_je_disziplin[disziplin] = text
    if not text_je_disziplin:
        return "ok"  # alles "frei" - gültig, Mindestanzahl ist erreicht
    alle_disziplinen_abgedeckt = set(text_je_disziplin) == set(ALLE_DISZIPLINEN)
    if alle_disziplinen_abgedeckt and len({" ".join(t.split()).casefold() for t in text_je_disziplin.values()}) >= mindestanzahl:
        return "ok"
    return "nicht_zugeordnet"

def _ed_gegenstand_status(teilnehmer: dict, disziplin: str) -> str:
    """Prüft die Gegenstände für Einzeldisziplin (ED): Es gibt nur eine Suchdisziplin
    und daher unabhängig von der Leistungsklasse genau EINEN Gegenstand (Abstimmung mit
    Marco 23.09. - die frühere, von DK übertragene Regel "LK-Zahl = Anzahl Gegenstände"
    konnte bei LK2/LK3 nie erfüllt werden). Der Teilnehmer-Dialog ordnet diesen einen
    Gegenstand bei ED automatisch der gewählten Disziplin zu; "nicht_zugeordnet" und
    "zu_viele" betreffen daher nur Altdaten.

    Liefert "ok", "fehlt" (kein Gegenstand-Text - echter Fehler), "zu_viele" (mehr als
    ein Gegenstand-Text - Hinweis) oder "nicht_zugeordnet" (der eine Text ist nicht der
    ED-Disziplin zugeordnet - Hinweis)."""
    felder_mit_text = [feld for feld in _GEGENSTAND_FELDER if teilnehmer.get(feld)]
    if not felder_mit_text:
        return "fehlt"
    if len(felder_mit_text) > 1:
        return "zu_viele"
    if teilnehmer.get(f"{felder_mit_text[0]}_disziplin") != disziplin:
        return "nicht_zugeordnet"
    return "ok"

def teilnehmer_fehlende_pflichtangaben(teilnehmer: dict) -> list[str]:
    """Liefert eine Liste kurzer, für die Oberfläche gedachter Beschreibungen fehlender
    Prüfungsdaten (leere Liste = vollständig) - Grundlage für das Warnsymbol in der
    Teilnehmerliste (Nutzerwunsch 20.09., Anmerkung zum Programm: 'in der Übersicht von
    den Teilnehmern fehlt mir aktuell aber noch der Überblick, ob ich auch wirklich
    alles erfasst habe [...] ein „Kontrollbutton“ [...], der dann nochmal prüft ob auch
    alle Sachen Bspl. 3 Gegenstände bei LK 3 erfasst sind'). Geprüft werden bewusst nur
    Chip-Nr. und die zur Leistungsklasse passende Gegenstand-Disziplin-Zuordnung - nicht
    die übrigen, weiterhin bewusst optionalen Erfassungsfelder (Absprache mit dem
    Nutzer, siehe Fortschritt.md).

    Rückmeldung 22.09.: "Gegenstände unvollständig" erscheint hier bewusst NUR noch, wenn
    tatsächlich ein Gegenstand-Textfeld fehlt - der mildere Fall "Text vorhanden, aber
    'gesucht in: frei'" ist kein Fehler mehr und taucht hier nicht auf, sondern nur noch
    als reine Info über teilnehmer_gegenstand_hinweis() (siehe unten). Abstimmung 23.09.:
    ED hat nur einen Gegenstand, daher dort "Gegenstand fehlt" (Einzahl)."""
    fehlend: list[str] = []
    if not teilnehmer.get("chip_nr"):
        fehlend.append("Chip-Nr. fehlt")
    stufe = teilnehmer.get("stufe")
    art = teilnehmer.get("art")
    if stufe in (1, 2, 3):
        if art == "DK":
            if _dk_gegenstand_status(teilnehmer, stufe) == "fehlt":
                fehlend.append("Gegenstände unvollständig (Dreikampf)")
        elif art == "ED":
            disziplin = teilnehmer.get("disziplin")
            if disziplin and _ed_gegenstand_status(teilnehmer, disziplin) == "fehlt":
                fehlend.append("Gegenstand fehlt")
    return fehlend

def teilnehmer_gegenstand_hinweis(teilnehmer: dict) -> str | None:
    """Liefert eine milde Info (kein Fehler, siehe teilnehmer_fehlende_pflichtangaben()),
    wenn genug Gegenstand-Texte erfasst sind, die Disziplin-Zuordnung aber unvollständig
    ist (DK: begonnene Zuordnung deckt nicht alle 3 Disziplinen ab; ED: der Gegenstand
    ist nicht der ED-Disziplin zugeordnet) oder bei ED mehr als ein Gegenstand erfasst
    ist - oder None, wenn das nicht zutrifft (entweder in Ordnung, oder es liegt
    stattdessen ein echter Fehler vor, siehe teilnehmer_fehlende_pflichtangaben(), das
    hat Vorrang)."""
    stufe = teilnehmer.get("stufe")
    art = teilnehmer.get("art")
    if stufe not in (1, 2, 3):
        return None
    if art == "DK":
        if _dk_gegenstand_status(teilnehmer, stufe) == "nicht_zugeordnet":
            return "Gegenstände den Suchdisziplinen nicht vollständig zugeordnet"
        return None
    if art == "ED":
        disziplin = teilnehmer.get("disziplin")
        if not disziplin:
            return None
        status = _ed_gegenstand_status(teilnehmer, disziplin)
        if status == "nicht_zugeordnet":
            return "Gegenstand der Suchdisziplin nicht zugeordnet"
        if status == "zu_viele":
            return "Bei ED ist nur ein Gegenstand vorgesehen"
    return None

def alle_leistungsklassen(conn: sqlite3.Connection) -> list[str]:
    """Sortierte Liste aller in diesem Termin tatsächlich vorkommenden Art/LK-Label -
    zum Befüllen eines Filters in der Oberfläche."""
    labels = {leistungsklasse_label(t) for t in list_teilnehmer(conn, nur_teilnehmende=True)}
    return sortiere_pruefungen(labels)

# Nutzerwunsch (21.09., Rückmeldung "Statistik/Jugendliche"): "bei uns im Verband müssen
# Jugendliche gesondert ausgewiesen werden" - als generelles Feature umgesetzt (nicht
# verbandsspezifisch konfigurierbar, siehe Rückfrage-Antwort). Alterskriterium: unter 18
# Jahre, Stichtag ist das Prüfungsdatum (veranstaltung.datum) - nicht das heutige Datum,
# da die Statistik auch nach dem Prüfungstag noch unverändert erzeugt werden können soll.
JUGENDLICHE_ALTERSGRENZE = 18

def ist_jugendlicher(geburtsdatum: str | None, stichtag: str | None) -> bool:
    """True, wenn die Person am `stichtag` (i.d.R. das Prüfungsdatum) jünger als
    JUGENDLICHE_ALTERSGRENZE (18) Jahre ist. Gespeichert wird JJJJ-MM-TT (siehe
    normalisiere_datum); ein Altbestand in TT.MM.JJJJ wird ebenfalls gelesen (M5, 22.09.).
    Fehlt eines der beiden Daten oder lässt es sich nicht als Datum lesen (z. B. leeres
    Geburtsdatum, noch nicht gepflegtes Prüfungsdatum), liefert die Funktion bewusst False
    statt eines Fehlers - ohne bekanntes Geburtsdatum kann niemand als Jugendliche/r
    ausgewiesen werden, das ist der sichere Default (keine falsche Zuordnung)."""
    geburt = datum_oder_none(geburtsdatum)
    tag = lies_pruefungsdatum(stichtag)  # auch Altformen des Prüfungsdatums (Funktionstest 12/2026, N1)
    if geburt is None or tag is None:
        return False
    alter = tag.year - geburt.year - ((tag.month, tag.day) < (geburt.month, geburt.day))
    return alter < JUGENDLICHE_ALTERSGRENZE

def _veranstaltungsdatum(conn: sqlite3.Connection):
    """Datum der Veranstaltung dieses Termins; None ohne Veranstaltung oder bei unlesbarem Datum. Versteht auch
    die Altformen aus Versionen bis 1.0.28 (db_stamm.lies_pruefungsdatum, Funktionstest 12/2026, N1)."""
    veranstaltung = get_veranstaltung(conn)
    return lies_pruefungsdatum(veranstaltung.get("datum") if veranstaltung else None)

def pruefungsdatum_unlesbar(conn: sqlite3.Connection) -> bool:
    """True, wenn für diesen Termin ein Veranstaltungsdatum eingetragen, aber nicht lesbar ist (auch nicht als
    Altform, lies_pruefungsdatum). Dann gelten Stechen und alte PO; die Oberfläche kann darauf hinweisen
    (Funktionstest 12/2026, N1). Ohne Veranstaltung oder ohne Datum: False."""
    veranstaltung = get_veranstaltung(conn)
    roh = ((veranstaltung or {}).get("datum") or "").strip()
    return bool(roh) and lies_pruefungsdatum(roh) is None

def stechen_gilt_fuer_veranstaltung(conn: sqlite3.Connection) -> bool:
    """PO1 (PO_01012027.md, Marco 01.11.2026): gilt für die Veranstaltung dieses Termins noch
    das Stechen um Platz 1? Entscheidet das Veranstaltungsdatum (shs_core.stechen_gilt). Ohne
    Veranstaltung oder mit unlesbarem Datum gilt weiter das Stechen."""
    return stechen_gilt(_veranstaltungsdatum(conn))

def neue_po_gilt_fuer_veranstaltung(conn: sqlite3.Connection) -> bool:
    """PO1-PO5 (PO_01012027.md): gilt für die Veranstaltung dieses Termins die neue PO
    (shs_core.neue_po_gilt)? Ohne Veranstaltung oder mit unlesbarem Datum: nein."""
    return neue_po_gilt(_veranstaltungsdatum(conn))

@dataclass(frozen=True)
class Bewertungsstand:
    """Alle teilnehmenden Starts, jeder in genau einer Gruppe. `teilweise`: mit den Punktefeldern, die noch leer sind, als
    (Disziplin, „Suche“ oder „Anzeige“)."""
    fertig: list[dict]
    teilweise: list[tuple[dict, list[tuple[str, str]]]]
    offen: list[dict]


def bewertungsstand(conn: sqlite3.Connection) -> Bewertungsstand:
    """Gezählt wie in „Ergebnisse eintragen“: Nach Disqualifikation oder Abbruch muss nichts mehr hinein."""
    ergebnisse, stand = ergebnisse_je_teilnehmer(conn), Bewertungsstand([], [], [])
    for t in list_teilnehmer(conn, nur_teilnehmende=True):
        ergebnis = ergebnisse.get(t["id"]) or {}
        disziplinen = disziplinen_von(t)
        felder = [(d, name, ergebnis.get(spalte)) for d in disziplinen
                  for name, spalte in zip(("Suche", "Anzeige"), DISZIPLIN_SPALTEN[d])]
        fehlen = [(d, name) for d, name, wert in felder if wert is None]
        if not fehlen or ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
            stand.fertig.append(t)
        elif len(fehlen) == len(felder):
            stand.offen.append(t)
        else:
            stand.teilweise.append((t, fehlen))
    return stand


def berechne_auswertung(conn: sqlite3.Connection, ergebnis_rows: dict[int, dict] | None = None,
                        ) -> tuple[list[Teilnehmerergebnis], list[dict]]:
    """Liefert (gerankte Teilnehmer mit Ergebnis, Teilnehmer ohne vollständiges Ergebnis). `ergebnis_rows` in der Form
    von ergebnisse_je_teilnehmer() statt der gespeicherten (Desktop: Stand nach dem Speichern)."""
    teilnehmer_rows = list_teilnehmer(conn, nur_teilnehmende=True)
    if ergebnis_rows is None:
        ergebnis_rows = ergebnisse_je_teilnehmer(conn)

    fertig: list[Teilnehmerergebnis] = []
    ausstehend: list[dict] = []
    stechen_sieger = {str(tid) for tid, e in ergebnis_rows.items() if e.get("stechen_sieger")}
    neue_po = neue_po_gilt_fuer_veranstaltung(conn)

    for t in teilnehmer_rows:
        # add_teilnehmer() legt für jeden Teilnehmer sofort eine passende Zeile in
        # ergebnisse an (siehe dort) - diese Invariante gilt also im Normalfall immer.
        # QS-Fund (19./20.09.): ein direkter Zugriff über ergebnis_rows[t["id"]] hätte
        # die komplette Auswertung mit einem harten KeyError abstürzen lassen, sollte
        # diese Invariante doch einmal verletzt sein (z.B. durch einen künftigen
        # Programmierfehler oder eine von Hand bearbeitete Termin-Datei) - .get() plus
        # Behandlung wie "noch nicht vollständig bewertet" ist die sichere Variante:
        # der betroffene Teilnehmer taucht dann einfach in der ausstehend-Liste statt
        # die Auswertung für ALLE Teilnehmer zu verhindern.
        ergebnis = ergebnis_rows.get(t["id"])
        if ergebnis is None:
            ausstehend.append(t)
            continue
        if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
            # Disqualifiziert/Abbruch (Nutzerwunsch 21.09.): keine Wertnote aus den Punkten
            # (bei Disqualifiziert und - nur nach der bisherigen PO - bei einem Abbruch ohne Grund
            # werden auch hinterlegte Punkte ignoriert; ein Abbruch mit Grund, ab der neuen PO jeder
            # Abbruch, zählt sie als Teilbewertung, R7/PO4) -
            # stattdessen eine Platzhalter-Wertnote mit dem jeweiligen Status-Text, damit
            # der Teilnehmer wie ein "nicht bestanden"-Teilnehmer in der Rangliste
            # erscheint (keine Platzierung, zählt aber als Starter, siehe
            # berechne_rangliste()) statt fälschlich als "noch ausstehend" zu gelten.
            if ergebnis.get("disqualifiziert"):
                # PO5: mit Grund steht der Eintrag laut PO statt „Disqualifiziert“.
                dq = dq_code(ergebnis)
                wertnote = Wertnote(punkte=0, notentext=dq_eintrag(dq, neue_po) if dq else DISQUALIFIZIERT_TEXT,
                                    abkuerzung=DISQUALIFIZIERT_ABK, bestanden=False)
            elif (code := abbruch_code(ergebnis)) is not None:
                # R7 (Marco 01.11.2026): Teilbewertung - die eingetragenen Punkte zählen
                # (leere Felder als 0), Text laut PO, nie bestanden. PO4: Text der neuen PO ab 2027.
                wertnote = Wertnote(
                    punkte=_teilpunkte(t, ergebnis),
                    notentext=abbruch_eintrag(code, neue_po),
                    abkuerzung=ABBRUCH_ABK, bestanden=False, teilbewertung=True,
                )
            elif neue_po:
                # PO4 (neue PO 14.1, Marco 15.12.2026): auch ohne Grund bleiben die Punkte bis zum
                # Abbruch bestehen (Teilbewertung).
                wertnote = Wertnote(punkte=_teilpunkte(t, ergebnis), notentext=ABBRUCH_TEXT,
                                    abkuerzung=ABBRUCH_ABK, bestanden=False, teilbewertung=True)
            else:
                wertnote = Wertnote(punkte=0, notentext=ABBRUCH_TEXT, abkuerzung=ABBRUCH_ABK, bestanden=False)
        else:
            wertnote = wertnote_aus_punkten(t, ergebnis)
            if wertnote is None:
                ausstehend.append(t)
                continue
        fertig.append(
            Teilnehmerergebnis(
                id=str(t["id"]),
                name=f"{t['nachname']}, {t['vorname']}",
                leistungsklasse=leistungsklasse_label(t),
                wertnote=wertnote,
                suchpunkte=_suchpunkte(t, ergebnis),
            )
        )

    # PO1: ab der neuen PO (Veranstaltungsdatum ab 01.01.2027) kein Stechen mehr; ein früher
    # gespeicherter stechen_sieger bleibt in der Datenbank, wird dann aber nicht ausgewertet.
    return berechne_rangliste(fertig, stechen_sieger, not neue_po,
                              sortierschluessel=pruefung_sortierschluessel), ausstehend
