"""
Beleg in der Termin-Datei, welcher Stand der Web-Version vollständig in ihr steckt (seit 26.12.2026).

Vor dem Stoppen und Löschen der Web-Version auf diesem Rechner fragt das Programm nach nicht geholten Ergebnissen. Ein Merker nur
in den Einstellungen bliebe auf „geholt“, wenn jemand danach eine ältere Kopie der Termin-Datei einspielt. Der Beleg steht deshalb
in der Datei selbst: Eine ältere Kopie trägt ihn nicht oder einen älteren.

Eine eigene Tabelle, erst bei Bedarf angelegt und ohne Fremdschlüssel; ältere Programmversionen übergehen sie. Der Inhalt wird
beim Lesen wie eine Angabe von außen behandelt.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from collections.abc import Collection, Mapping
from contextlib import closing, suppress
from types import MappingProxyType

TABELLE = "geholt_belege"
_SPALTEN = ("datenbank", "termin", "summe")
_ANLEGEN = (f"CREATE TABLE IF NOT EXISTS {TABELLE} (datenbank TEXT NOT NULL, termin TEXT NOT NULL, summe TEXT NOT NULL, "
            "PRIMARY KEY (datenbank, termin))")
#: Statt der Belege, wenn sich die Datei nicht lesen lässt
FEHLT, UNLESBAR = "fehlt", "unlesbar"

#: (Kennung der Datenbank, Schema des Web-Termins) -> Prüfsumme der Ergebnisse; "": war belegt und ist es nicht mehr
Belege = dict[tuple[str, str], str]
#: (Teilnehmer der Datei, Wertgruppe wie in db_web_basis, Wert im Web)
Abweichend = tuple[int, str, tuple]


def tabelle_heil(conn, tabelle: str) -> bool | None:
    """True, wenn sich die Tabelle samt Index benutzen lässt (auch, wenn es sie nicht gibt); None, wenn nur ein Index beschädigt ist: Dann geht
    noch ein UPDATE von Spalten ohne Index, mit + vor den Spalten der Bedingung; False, wenn niemand sie noch lesen kann.
    Vor dem ersten Schreiben einer Transaktion fragen: Trifft SQLite darin auf eine beschädigte Seite, auch nur beim Lesen, scheitert
    später der Commit, und nichts ist gespeichert (nachgestellt 27.12.2026)."""
    if conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (tabelle,)).fetchone() is None:
        return True
    try:
        if [tuple(z) for z in conn.execute(f'PRAGMA quick_check("{tabelle}")').fetchall()] == [("ok",)]:
            return True
        spalten = [z[1] for z in conn.execute(f'PRAGMA table_xinfo("{tabelle}")').fetchall()]
        for _zeile in conn.execute(f'SELECT {", ".join(f"""hex("{s}")""" for s in spalten)} FROM "{tabelle}" NOT INDEXED'):
            pass
        return None
    except sqlite3.Error as exc:
        if getattr(exc, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_CORRUPT:
            raise  # zum Beispiel gerade gesperrt: Das ist kein Schaden
        return False


def _vorhanden(conn) -> bool:
    return isinstance(conn, sqlite3.Connection) and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (TABELLE,)).fetchone() is not None


def _brauchbar(conn) -> bool:
    return tuple(z[1] for z in conn.execute(f"PRAGMA table_xinfo({TABELLE})").fetchall()) == _SPALTEN


def belege_lesen(conn) -> Belege:
    """Ohne Angabe ({}), wenn sich die Tabelle nicht lesen lässt: Eine beschädigte Termin-Datei bleibt benutzbar, und fehlende
    Belege führen höchstens zu einer Frage zu viel."""
    try:
        return belege_lesen_streng(conn)
    except sqlite3.Error:
        return {}


def belege_lesen_streng(conn) -> Belege:
    """Wie `belege_lesen`, wirft aber, was SQLite wirft."""
    eingetragen = _eingetragene_belege(conn)
    if not any(eingetragen.values()):
        return eingetragen
    ausser_kraft, abweichend = _ausser_kraft(conn), _abweichungen(conn)
    if ausser_kraft is None or abweichend is None:
        return dict.fromkeys(eingetragen, "")
    da = {z[0] for z in conn.execute("SELECT id FROM teilnehmer").fetchall()} if abweichend else frozenset()
    return {k: "" if (*k, summe) in ausser_kraft or any(wer not in da for wer, _gruppe, _wert in abweichend.get(k, ())) else summe
            for k, summe in eingetragen.items()}


def _eingetragene_belege(conn) -> Belege:
    """Auch die, die nur gerade nicht gelten, weil danach ein Teilnehmer mit Ergebnis gelöscht wurde."""
    if not _vorhanden(conn) or not _brauchbar(conn):
        return {}
    return {(z[0], z[1]): z[2] for z in conn.execute(
        f"SELECT {', '.join(_SPALTEN)} FROM {TABELLE} WHERE +{_NUR_BELEGE} LIMIT 1000", _KEINE_BELEGE).fetchall()
            if all(isinstance(w, str) for w in tuple(z)) and z[0] and z[1]}


def belege_zum_sichern(conn) -> Belege:
    """Für teilnehmer_sichern: Werden mehrere nacheinander gelöscht, gilt beim zweiten schon kein Beleg mehr. „Rückgängig“ muss ihn trotzdem kennen."""
    try:
        return _eingetragene_belege(conn)
    except sqlite3.Error:
        return {}


def beleg_zuruecknehmen(conn: sqlite3.Connection, datenbank: str, termin: str) -> None:
    """In diesem Web-Termin steht etwas, das in der Datei fehlt oder anders lautet. War er hier nie belegt, ändert sich nichts. Wirft auch,
    wenn sich nur nicht nachsehen lässt: Dann steht der Beleg vielleicht noch da."""
    if not _eingetragene_belege(conn).get((datenbank, termin)):
        return
    try:
        conn.execute(f"UPDATE {TABELLE} SET summe = '' WHERE +datenbank = ? AND +termin = ?", (datenbank, termin))
        conn.commit()
    except sqlite3.Error:
        with suppress(sqlite3.Error):
            conn.rollback()
        raise


def offen_eintragen(conn: sqlite3.Connection, datenbank: str, termin: str) -> bool:
    """Aus diesem Web-Termin ist alles geholt, was sich holen ließ, aber dort steht noch etwas anderes als in der Datei: Sie belegt ihn ausdrücklich
    nicht, auch wenn sie das noch nie tat. Was der Nutzer bestätigt hat, bleibt. False, wenn die Tabelle das nicht aufnehmen kann."""
    if tabelle_heil(conn, TABELLE) is not True or _vorhanden(conn) and not _brauchbar(conn):
        return False
    try:
        conn.execute(_ANLEGEN)
        conn.execute(f"INSERT OR REPLACE INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, '')", (datenbank, termin))
        conn.commit()
    except sqlite3.Error:
        with suppress(sqlite3.Error):
            conn.rollback()
        raise
    return True


def beleg_eintragen(conn: sqlite3.Connection, datenbank: str, termin: str, summe: str, abweichend: Collection[Abweichend] = (),
                    bestaetigt_bleibt: Collection[str] = ()) -> None:
    """Dieser Stand des Web-Termins ist geholt. `abweichend`: Hier steht absichtlich etwas anderes (nur am PC geändert), Holen ändert daran
    nichts; `bestaetigt_bleibt`: was davon der Nutzer schon bestätigt hat (`bestaetigt_lesen`). Alles andere gilt nicht mehr als bestätigt."""
    if not abweichend and belege_lesen(conn).get((datenbank, termin)) == summe and not (abweichungen_lesen(conn) or {}).get((datenbank, termin)):
        _bestaetigtes_vergessen(conn, datenbank, termin)
        return
    try:
        if _vorhanden(conn) and not _brauchbar(conn):
            conn.execute(f"DROP TABLE {TABELLE}")
        conn.execute(_ANLEGEN)
        conn.execute(f"DELETE FROM {TABELLE} WHERE datenbank = ? AND termin = ?", (datenbank, termin))
        conn.execute(f"INSERT INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, ?)", (datenbank, termin, summe))
        kaputt = [_vermerke_loeschen(conn, art, datenbank, termin) for art in (_GELOESCHT, _ABWEICHEND)]
        if any(kaputt):  # zu welchem Termin das gehörte, weiß niemand: Dann gilt nur dieser
            conn.execute(f"UPDATE {TABELLE} SET summe = '' WHERE {_NUR_BELEGE} AND NOT (datenbank = ? AND termin = ?)",
                         (*_KEINE_BELEGE, datenbank, termin))
        # Was jetzt gleich ist, gilt nicht mehr als bestätigt. Wird es wieder verschieden, fragt das Programm neu.
        _vermerke_loeschen(conn, _BESTAETIGT, datenbank, termin, bestaetigt_bleibt)
        conn.executemany(f"INSERT OR REPLACE INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, ?)", [
            (_ABWEICHEND, _vermerk_schluessel(datenbank, termin, f"{wer} {gruppe}"), json.dumps(wert)) for wer, gruppe, wert in abweichend])
        conn.commit()
    except sqlite3.Error:
        with suppress(sqlite3.Error):
            conn.rollback()
        raise


def _bestaetigtes_vergessen(conn, datenbank: str, termin: str) -> None:
    """Wie in `beleg_eintragen`, wenn sonst nichts zu schreiben ist. Scheitert es, gilt der Termin trotzdem als geholt."""
    with suppress(sqlite3.Error):
        if (bestaetigt_lesen(conn, datenbank) or {}).get(termin):
            try:
                _vermerke_loeschen(conn, _BESTAETIGT, datenbank, termin)
                conn.commit()
            except sqlite3.Error:
                conn.rollback()


#: Statt der Datenbank, in derselben Tabelle: Für diesen Teilnehmer (statt des Termins) kam ein älterer Wert aus einer Kopie zurück. Danach
#: lässt sich nicht mehr sagen, ob ein anderer Wert im Web überholt ist oder der spätere war. `belege_lesen` übergeht diese Zeilen.
_AUS_KOPIE = "aus_kopie"
#: Ebenso: Ein Teilnehmer mit Ergebnis ist gelöscht, der Beleg dieses Web-Termins gilt so lange nicht (`geloescht_merken`)
_GELOESCHT = "geloescht"
#: Ebenso: Diesen Unterschied zwischen Web und Datei hat der Nutzer bestätigt (`bestaetigt_merken`)
_BESTAETIGT = "bestaetigt"
#: Ebenso: Hier steht in einem geholten Web-Termin etwas anderes, weil es nur am PC geändert wurde (`beleg_eintragen`)
_ABWEICHEND = "abweichend"
_KEINE_BELEGE = (_AUS_KOPIE, _GELOESCHT, _BESTAETIGT, _ABWEICHEND)
_NUR_BELEGE = f"datenbank NOT IN ({', '.join('?' * len(_KEINE_BELEGE))})"
#: Mehr Vermerke einer Art liest niemand; dann gilt das Vorsichtigere.
_VERMERKE_HOECHSTENS = 20000


def _vermerke(conn, art: str) -> list[tuple[str, str, str, str]] | None:
    """(Datenbank, Termin, wozu, Prüfsumme) je Vermerk dieser Art; None, wenn einer davon nicht vom Programm stammen kann."""
    zeilen = conn.execute(f"SELECT termin, summe FROM {TABELLE} WHERE +datenbank = ? LIMIT {_VERMERKE_HOECHSTENS}", (art,)).fetchall()
    if len(zeilen) >= _VERMERKE_HOECHSTENS:
        return None
    gelesen = []
    for schluessel, summe in map(tuple, zeilen):
        teile = _vermerk_teile(schluessel)
        if teile is None or not isinstance(summe, str):
            return None
        gelesen.append((*teile, summe))
    return gelesen


def _vermerk_teile(schluessel) -> list[str] | None:
    """[Datenbank, Termin, wozu]; None, wenn es nicht vom Programm stammt."""
    try:
        teile = json.loads(schluessel)
    except (TypeError, ValueError, RecursionError):  # auch ungültige Zeichen
        return None
    return teile if isinstance(teile, list) and len(teile) == 3 and all(isinstance(w, str) for w in teile) else None


def _vermerk_schluessel(datenbank: str, termin: str, wozu: str) -> str:
    return json.dumps([datenbank, termin, wozu])


def _vermerke_loeschen(conn, art: str, datenbank: str, termin: str, ausser: Collection[str] = ()) -> bool:
    """True, wenn auch etwas wegfiel, das nicht vom Programm stammen kann. Ohne Commit; nur, wenn die Tabelle benutzbar ist."""
    kaputt = False
    for zeile, schluessel, typ in map(tuple, conn.execute(
            f"SELECT rowid, CAST(termin AS BLOB), typeof(summe) FROM {TABELLE} WHERE datenbank = ?", (art,)).fetchall()):
        teile = _vermerk_teile(schluessel) if typ == "text" else None
        kaputt = kaputt or teile is None
        if teile is None or teile[:2] == [datenbank, termin] and teile[2] not in ausser:
            conn.execute(f"DELETE FROM {TABELLE} WHERE rowid = ?", (zeile,))
    return kaputt


def abweichungen_lesen(conn) -> dict[tuple[str, str], list[Abweichend]] | None:
    """(Kennung der Datenbank, Schema des Web-Termins) -> was dort anders steht; None, wenn sich das nicht lesen lässt."""
    try:
        return _abweichungen(conn) if _vorhanden(conn) and _brauchbar(conn) else {}
    except sqlite3.Error:
        return None


def _abweichungen(conn) -> dict[tuple[str, str], list[Abweichend]] | None:
    from db_web_basis import WERT_GRUPPEN  # hier, weil db_stamm dieses Modul benutzt

    gelesen: dict[tuple[str, str], list[Abweichend]] = {}
    if (vermerke := _vermerke(conn, _ABWEICHEND)) is None:
        return None
    for datenbank, termin, was, text in vermerke:
        wer, _, gruppe = was.partition(" ")
        try:
            wert = json.loads(text)
        except (ValueError, RecursionError):
            return None
        if not (wer.isascii() and wer.isdigit() and isinstance(wert, list) and len(wert) == len(WERT_GRUPPEN.get(gruppe, ()))
                and all(w is None or isinstance(w, str | int | float) for w in wert)):
            return None
        gelesen.setdefault((datenbank, termin), []).append((int(wer), gruppe, tuple(wert)))
    return gelesen


def _ausser_kraft(conn) -> frozenset[tuple[str, str, str]] | None:
    """(Datenbank, Termin, Prüfsumme) der Belege, die wegen eines gelöschten Teilnehmers nicht gelten; None: keiner gilt."""
    vermerke = _vermerke(conn, _GELOESCHT)
    return None if vermerke is None else frozenset((d, t, summe.partition(" ")[0]) for d, t, _id, summe in vermerke)


def _fingerabdruck(conn, teilnehmer_id: int) -> str | None:
    """Woran das Holen den Teilnehmer erkennt, und sein Ergebnis; None, wenn nichts eingetragen ist."""
    ergebnis = conn.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone()
    werte = {k: w for k, w in dict(ergebnis or {}).items() if k != "teilnehmer_id" and w is not None and w != ""
             and not (k in ("disqualifiziert", "abbruch", "stechen_sieger") and not w)}
    if not werte:
        return None
    wer = conn.execute("SELECT startnummer, nachname, vorname, rufname_hund FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone()
    return hashlib.sha256(json.dumps([list(tuple(wer)), werte], sort_keys=True, default=repr).encode()).hexdigest()


def geloescht_merken(conn, teilnehmer_id: int, heil: bool | None) -> None:
    """Vor dem Löschen eines Teilnehmers: Hat er ein Ergebnis, steht im Web vielleicht etwas, das danach in der Datei fehlt. Die Belege gelten
    dann nicht mehr, bis `geloeschter_zurueck`. Ohne Commit, gehört in dieselbe Transaktion. `heil`: `tabelle_heil`, vorher gefragt."""
    if heil is False or not _vorhanden(conn) or not _brauchbar(conn):
        return
    abdruck = _fingerabdruck(conn, teilnehmer_id)
    if abdruck is None and not any(wer == teilnehmer_id for je in (abweichungen_lesen(conn) or {}).values() for wer, _gruppe, _wert in je):
        return
    if heil is None:  # nur der Index ist beschädigt: Dann lässt es sich nicht umkehrbar vermerken
        conn.execute(f"UPDATE {TABELLE} SET summe = '' WHERE +{_NUR_BELEGE}", _KEINE_BELEGE)
        return
    try:
        belege = _eingetragene_belege(conn)
    except sqlite3.Error:  # ungültige Zeichen darin: Das liest niemand mehr und belegt also nichts
        conn.execute(f"DELETE FROM {TABELLE} WHERE {_NUR_BELEGE}", _KEINE_BELEGE)
        return
    conn.executemany(f"INSERT OR REPLACE INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, ?)", [
        (_GELOESCHT, _vermerk_schluessel(d, t, str(teilnehmer_id)), f"{summe} {abdruck or ''}") for (d, t), summe in belege.items() if summe])


def geloeschter_zurueck(conn, teilnehmer_id: int, heil: bool | None) -> None:
    """Nach „Rückgängig“: Steht er wieder genauso da wie vor dem Löschen, gilt der frühere Beleg wieder. Ohne Commit."""
    if heil is not True or not _vorhanden(conn) or not _brauchbar(conn):
        return
    abdruck = _fingerabdruck(conn, teilnehmer_id)
    try:
        vermerke = _vermerke(conn, _GELOESCHT) or ()
    except sqlite3.Error:  # ungültige Zeichen: Dann gilt weiter keiner
        return
    for datenbank, termin, wer, summe in vermerke:
        if wer == str(teilnehmer_id) and summe.partition(" ")[2] == (abdruck or ""):
            conn.execute(f"DELETE FROM {TABELLE} WHERE datenbank = ? AND termin = ?", (_GELOESCHT, _vermerk_schluessel(datenbank, termin, wer)))
            _vermerke_loeschen(conn, _BESTAETIGT, datenbank, termin)  # er gilt wieder als geholt, wie in `beleg_eintragen`


def bestaetigt_lesen(conn, datenbank: str) -> dict[str, dict[str, str]] | None:
    """Termin -> Unterschied -> Prüfsumme der beiden Werte, so wie der Nutzer sie zuletzt bestätigt hat; None, wenn sich das nicht lesen lässt."""
    try:
        if not _vorhanden(conn):
            return {}
        if not _brauchbar(conn) or tabelle_heil(conn, TABELLE) is not True or (vermerke := _vermerke(conn, _BESTAETIGT)) is None:
            return None
    except sqlite3.Error:
        return None
    gelesen: dict[str, dict[str, str]] = {}
    for d, termin, was, summe in vermerke:
        if d == datenbank:
            gelesen.setdefault(termin, {})[was] = summe
    return gelesen


#: Unter den bestätigten Unterschieden eines Web-Termins: der ganze Stand im Web (Prüfsumme) und, je Start daraus, was dabei in der Datei stand.
#: Beides gibt es nur, wenn alles bestätigt ist; das zweite nur, wenn in der Datei auch nichts fehlt.
STAND_IM_WEB, STAND_DER_DATEI = "", "datei"


def bestaetigte_staende(conn) -> dict[tuple[str, str], tuple[str, dict[str, str]]]:
    """(Datenbank, Termin) -> (Prüfsumme im Web, Start -> Prüfsumme seiner Werte in der Datei) der Web-Termine, bei denen der Nutzer alles
    bestätigt hat. Wirft wie `sqlite3`; was sich nicht deuten lässt, gilt als nicht bestätigt."""
    if not _vorhanden(conn) or not _brauchbar(conn):
        return {}
    je: dict[tuple[str, str], dict[str, str]] = {}
    for datenbank, termin, was, summe in _vermerke(conn, _BESTAETIGT) or ():
        if was in (STAND_IM_WEB, STAND_DER_DATEI):
            je.setdefault((datenbank, termin), {})[was] = summe
    staende = {}
    for wo, werte in je.items():
        try:
            datei = json.loads(werte[STAND_DER_DATEI])
        except (KeyError, ValueError, RecursionError):
            continue
        if isinstance(datei, dict) and werte.get(STAND_IM_WEB):
            staende[wo] = werte[STAND_IM_WEB], datei
    return staende


def bestaetigt_merken(conn, datenbank: str, termin: str, unterschiede: Mapping[str, str]) -> None:
    """Ersetzt, was zu diesem Web-Termin bestätigt war. Eine beschädigte Tabelle bleibt in Ruhe: Dann fragt das Programm eben wieder."""
    if not isinstance(conn, sqlite3.Connection) or tabelle_heil(conn, TABELLE) is not True or _vorhanden(conn) and not _brauchbar(conn):
        return
    try:
        conn.execute(_ANLEGEN)
        _vermerke_loeschen(conn, _BESTAETIGT, datenbank, termin)
        conn.executemany(f"INSERT INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, ?)", [
            (_BESTAETIGT, _vermerk_schluessel(datenbank, termin, was), summe) for was, summe in unterschiede.items()])
        conn.commit()
    except sqlite3.Error:
        with suppress(sqlite3.Error):
            conn.rollback()
        raise


def aus_kopie_merken(conn: sqlite3.Connection, teilnehmer) -> None:
    """Auch kein bestätigter Unterschied gilt danach noch, sonst fiele der zurückgeholte Wert nicht auf. Ohne Commit, gehört in dieselbe
    Transaktion; nur, wenn `tabelle_heil`."""
    if _vorhanden(conn) and not _brauchbar(conn):
        return
    conn.execute(_ANLEGEN)
    conn.execute(f"DELETE FROM {TABELLE} WHERE datenbank = ?", (_BESTAETIGT,))
    conn.executemany(f"INSERT OR IGNORE INTO {TABELLE} (datenbank, termin, summe) VALUES (?, ?, '')",
                     [(_AUS_KOPIE, str(nummer)) for nummer in teilnehmer])


def aus_kopie_lesen(conn) -> frozenset[int] | None:
    """Die Teilnehmer dazu; None, wenn sich das nicht lesen lässt."""
    try:
        if not _vorhanden(conn):
            return frozenset()
        if not _brauchbar(conn) or tabelle_heil(conn, TABELLE) is not True:
            return None
        return frozenset(int(z[0]) for z in conn.execute(f"SELECT termin FROM {TABELLE} WHERE +datenbank = ?", (_AUS_KOPIE,)).fetchall())
    except (sqlite3.Error, ValueError, TypeError):
        return None


#: Wie die Starts beim letzten Veröffentlichen aussahen, je Teilnehmer eine Prüfsumme. Gehört zu den Teilnehmern in derselben Datei und
#: verschwindet mit ihnen (db_stamm); in die hochgeladene Kopie kommt die Tabelle nicht. `teilnehmer_id` 0: „Es wurde veröffentlicht“, auch
#: wenn kein Start (mehr) dabei ist.
TABELLE_STARTER = "veroeffentlichte_starter"
_SPALTEN_STARTER = ("datenbank", "termin", "teilnehmer_id", "summe")


def _starter_brauchbar(conn) -> bool:
    return isinstance(conn, sqlite3.Connection) and conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (TABELLE_STARTER,)).fetchone() is not None and tuple(
        z[1] for z in conn.execute(f"PRAGMA table_xinfo({TABELLE_STARTER})").fetchall()) == _SPALTEN_STARTER


def starter_lesen(conn) -> dict[tuple[str, str], frozenset[str]]:
    """(Kennung der Datenbank, Schema des Web-Termins) -> Prüfsummen der veröffentlichten Starts."""
    if not _starter_brauchbar(conn):
        return {}
    gelesen: dict[tuple[str, str], set[str]] = {}
    for datenbank, termin, _id, summe in map(tuple, conn.execute(
            f"SELECT {', '.join(_SPALTEN_STARTER)} FROM {TABELLE_STARTER} LIMIT 20000").fetchall()):
        if all(isinstance(w, str) for w in (datenbank, termin, summe)):
            gelesen.setdefault((datenbank, termin), set()).add(summe)
    return {k: frozenset(w) for k, w in gelesen.items()}


def starter_eintragen(conn: sqlite3.Connection, datenbank: str, termin: str, summen: Mapping[int, str]) -> None:
    """Genau diese Starts stehen jetzt im Web-Termin. Nur der letzte Stand zählt, frühere fallen weg."""
    try:
        if not _starter_brauchbar(conn):
            conn.execute(f"DROP TABLE IF EXISTS {TABELLE_STARTER}")
        conn.execute(f"CREATE TABLE IF NOT EXISTS {TABELLE_STARTER} (datenbank TEXT NOT NULL, termin TEXT NOT NULL, "
                     "teilnehmer_id INTEGER NOT NULL, summe TEXT NOT NULL, PRIMARY KEY (datenbank, termin, teilnehmer_id))")
        conn.execute(f"DELETE FROM {TABELLE_STARTER}")
        conn.executemany(f"INSERT INTO {TABELLE_STARTER} VALUES (?, ?, ?, ?)", [
            (datenbank, termin, nummer, summe) for nummer, summe in {0: "", **summen}.items()])
        conn.commit()
    except sqlite3.Error:
        with suppress(sqlite3.Error):
            conn.rollback()
        raise


def starter_leeren(conn) -> None:
    """Die Web-Version mit allen Terminen darin ist gelöscht."""
    if _starter_brauchbar(conn):
        conn.execute(f"DELETE FROM {TABELLE_STARTER}")
        conn.commit()


def starter_vergessen(conn, teilnehmer_id: int, heil: bool | None = True) -> None:
    """Der Teilnehmer ist gelöscht. Ohne Commit, gehört in dieselbe Transaktion. `heil`: `tabelle_heil`, vorher gefragt."""
    if heil and _starter_brauchbar(conn):
        conn.execute(f"DELETE FROM {TABELLE_STARTER} WHERE teilnehmer_id = ?", (teilnehmer_id,))
    elif heil is None and _starter_brauchbar(conn):
        conn.execute(f"UPDATE {TABELLE_STARTER} SET summe = '' WHERE +teilnehmer_id = ?", (teilnehmer_id,))


def starter_von(conn, teilnehmer_id: int) -> list[tuple[str, str, str]]:
    """(Datenbank, Termin, Prüfsumme) für „Rückgängig“ nach dem Löschen; [] auch, wenn sich die Tabelle nicht lesen lässt."""
    try:
        return [tuple(z) for z in conn.execute(f"SELECT datenbank, termin, summe FROM {TABELLE_STARTER} WHERE teilnehmer_id = ?",
                                               (teilnehmer_id,)).fetchall()] if _starter_brauchbar(conn) else []
    except sqlite3.Error:
        return []


def starter_zurueck(conn, teilnehmer_id: int, zeilen) -> None:
    """Nur soweit seither nicht neu veröffentlicht oder die Web-Version gewechselt wurde. Ohne Commit; nur, wenn `tabelle_heil`."""
    if zeilen and _starter_brauchbar(conn):
        for datenbank, termin, summe in zeilen:
            conn.execute(f"INSERT OR IGNORE INTO {TABELLE_STARTER} SELECT datenbank, termin, ?, ? FROM {TABELLE_STARTER} "
                         "WHERE datenbank = ? AND termin = ? AND teilnehmer_id = 0", (teilnehmer_id, summe, datenbank, termin))


def belege_behalten(conn, gemeinsam: Mapping[tuple[str, str], str],
                    abweichend: Mapping[tuple[str, str], Collection[Abweichend]] | None = MappingProxyType({})) -> None:
    """Werte aus einem älteren Stand (Kopie, gelöschter Teilnehmer) kommen in die Datei: Es gilt nur noch, was auch jener Stand
    genauso belegt, mit denselben Werten, die im Web anders lauten (`abweichend`, wie `abweichungen_lesen`; None: unlesbar). Sonst gälte ein
    Wert als geholt, der nur in jenem Stand absichtlich anders war. Ohne Commit, gehört in dieselbe Transaktion und dort an den Anfang: Trifft SQLite in einer Transaktion auf eine
    beschädigte Seite, auch nur beim Lesen, scheitert später der Commit (nachgestellt 27.12.2026)."""
    if not _vorhanden(conn):
        return
    try:
        belege = _eingetragene_belege(conn)
        hier = _abweichungen(conn) if belege else {}  # alles lesen, bevor etwas geschrieben wird
    except sqlite3.Error as exc:
        # Beschädigte Seite: Die Belege liest niemand mehr, sie belegen also nichts. Sonst lieber keiner als ein falscher.
        if getattr(exc, "sqlite_errorcode", 0) & 0xFF != sqlite3.SQLITE_CORRUPT:
            conn.execute(f"DELETE FROM {TABELLE}")
        return
    for (datenbank, termin), summe in belege.items():
        gleich = hier is not None and abweichend is not None and (
            set(hier.get((datenbank, termin), ())) == set(abweichend.get((datenbank, termin), ())))
        if gemeinsam.get((datenbank, termin)) != summe or not gleich:
            # Leeren statt löschen, und mit + am Index vorbei: Das geht auch, wenn der Index beschädigt ist.
            conn.execute(f"UPDATE {TABELLE} SET summe = '' WHERE +datenbank = ? AND +termin = ?", (datenbank, termin))


def belege_der_datei(pfad: str) -> Belege | str:
    """Nur lesend; FEHLT oder UNLESBAR, wenn sich nichts sagen lässt. Kann auf einem Netzlaufwerk lange dauern."""
    from db_termine import lesen_begrenzen, oeffne_termin_lesend  # hier, weil db_stamm dieses Modul benutzt

    if not os.path.isfile(pfad):
        return FEHLT
    try:
        with closing(oeffne_termin_lesend(pfad)) as conn:
            lesen_begrenzen(conn)
            conn.execute("PRAGMA busy_timeout = 2000")
            conn.execute("SELECT 1 FROM teilnehmer LIMIT 1").fetchone()  # wirft, wenn es keine Termin-Datei ist
            return belege_lesen_streng(conn)
    except (sqlite3.Error, OSError, ValueError):
        return UNLESBAR
