"""
Veranstaltung, Teilnehmer, Startnummern-Bereiche und Datumsfelder.

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import datetime
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field

from db_verbindung import (
    angebotene_pruefungen,
    ALLE_PRUEFUNGEN,
    KopieWerteUnzulaessig,
    pruefung_nach_kuerzel,
    pruefe_werte_der_kopie,
    SCHEMA,
    schreibsperre,
    _mit_rollback,
    _PostgresConnection,
    _soll_spalten,
)
from web_beleg import (
    TABELLE,
    TABELLE_STARTER,
    abweichungen_lesen,
    belege_behalten,
    belege_zum_sichern,
    geloescht_merken,
    geloeschter_zurueck,
    starter_vergessen,
    starter_von,
    starter_zurueck,
    tabelle_heil,
)


def kurzer_text(wert, laenge: int = 60) -> str:
    """Ein Wert aus einer womöglich fremden Quelle (Datei, Import) für eine Meldung: einzeilig,
    nur druckbare Zeichen, auf `laenge` Zeichen gekürzt (Sicherheitskorrektur I-6)."""
    text = " ".join(str(wert if wert is not None else "").split())
    text = "".join(zeichen for zeichen in text if zeichen.isprintable())
    return text if len(text) <= laenge else text[:laenge - 1] + "…"


# --- Veranstaltung -----------------------------------------------------

# Sicherheitskorrektur I-5 (Veranstaltungsfelder): wie bei den Teilnehmern ein Höchstmaß je Textfeld,
# damit ein überlanger Wert keine Ausdrucke verhindert. Feld -> (Anzeigename, höchstens Zeichen).
VERANSTALTUNG_LAENGEN: dict[str, tuple[str, int]] = {
    "verein": ("Verein", 200), "ort": ("Ort", 200), "verband": ("Verband", 200),
    "vereins_nr": ("Vereins-Nr.", 40), "pruefungsnummer": ("Prüfungsnummer", 40),
    "wertungsrichter_1": ("Wertungsrichter 1", 100), "wertungsrichter_2": ("Wertungsrichter 2", 100),
    "wertungsrichter_3": ("Wertungsrichter 3", 100), "wertungsrichter_4": ("Wertungsrichter 4", 100),
    "wertungsrichter_5": ("Wertungsrichter 5", 100), "pruefungsleiter": ("Prüfungsleiter", 100),
    "meldestelle": ("Meldestelle", 2000),
}

def pruefe_veranstaltung_werte(conn: sqlite3.Connection, werte: dict) -> None:
    """Wirft ValueError, wenn ein Textfeld aus `werte` länger als in VERANSTALTUNG_LAENGEN erlaubt ist.
    Geprüft werden nur Felder, deren Wert sich gegenüber dem gespeicherten ändert: ein schon
    vorhandener langer Altwert blockiert so nie das Speichern anderer Angaben."""
    aktuell = get_veranstaltung(conn) or {}
    for feld, (bezeichnung, hoechstens) in VERANSTALTUNG_LAENGEN.items():
        wert = werte.get(feld)
        if isinstance(wert, str) and len(wert) > hoechstens and wert != aktuell.get(feld):
            raise ValueError(f"{bezeichnung} ist zu lang (höchstens {hoechstens} Zeichen, hier {len(wert)})")
    text = werte.get("startnummer_bereiche")
    if text and text != aktuell.get("startnummer_bereiche"):
        fehler = _startnummer_bereiche_fehler(text)
        if fehler:
            raise ValueError(fehler)

def _startnummer_bereiche_fehler(text: str) -> str | None:
    """Fehlertext, wenn der gespeicherte Bereichstext („DK1=1-20,ED1-Trümmerfeld=21-40“) unlesbar ist,
    Nummern außerhalb 1 bis HOECHSTE_STARTNUMMER enthält oder Bereiche sich überschneiden; sonst None."""
    bereiche: dict[str, tuple[int, int]] = {}
    for eintrag in text.split(","):
        kuerzel, _, spanne = eintrag.strip().partition("=")
        von, _, bis = spanne.partition("-")
        if not (von.strip().isascii() and von.strip().isdigit() and bis.strip().isascii() and bis.strip().isdigit()):
            return f"Startnummern-Bereiche: „{kurzer_text(eintrag.strip())}“ ist nicht lesbar."
        bereiche[kuerzel.strip()] = (int(von), int(bis))
    for kuerzel, (von, bis) in bereiche.items():
        if von < 1 or bis < von or bis > HOECHSTE_STARTNUMMER:
            return (f"Startnummern-Bereich {kuerzel}: {von}–{bis} ist ungültig "
                    f"(erlaubt sind 1 bis {HOECHSTE_STARTNUMMER}, bis nicht kleiner als von).")
    return pruefe_startnummer_bereiche(bereiche)


@_mit_rollback
def set_veranstaltung(
    conn: sqlite3.Connection,
    verein: str,
    datum: str,
    ort: str | None = None,
    vereins_nr: str | None = None,
    pruefungsnummer: str | None = None,
    wertungsrichter_1: str | None = None,
    wertungsrichter_2: str | None = None,
    wertungsrichter_3: str | None = None,
    wertungsrichter_4: str | None = None,
    wertungsrichter_5: str | None = None,
    pruefungsleiter: str | None = None,
    pruefungsgebuehr_ed: str | None = None,
    pruefungsgebuehr_dk: str | None = None,
    zeitplan_start: str | None = None,
    verband: str | None = None,
    meldestelle: str | None = None,
    angebotene_pruefungen: str | None = None,
    startnummer_bereiche: str | None = None,
    dk_mindestabstand: str | None = None,
    startnummer_bereichsgroesse: str | None = None,
    lr_km_satz: str | None = None,
    lr_tagespauschale: str | None = None,
    lr_abrechnung: str | None = None,
    checkliste: str | None = None,
    checkliste_eigene: str | None = None,
    *,
    commit: bool = True,
) -> None:
    """Speichert die Veranstaltungsdaten (eine Zeile). commit=False wie bei eintragen_ergebnis() (Web-Sync-Export
    in einer Transaktion, L6)."""
    pruefe_veranstaltung_werte(conn, {
        "verein": verein, "ort": ort, "verband": verband, "vereins_nr": vereins_nr,
        "pruefungsnummer": pruefungsnummer, "wertungsrichter_1": wertungsrichter_1,
        "wertungsrichter_2": wertungsrichter_2, "wertungsrichter_3": wertungsrichter_3,
        "wertungsrichter_4": wertungsrichter_4, "wertungsrichter_5": wertungsrichter_5,
        "pruefungsleiter": pruefungsleiter, "meldestelle": meldestelle,
        "startnummer_bereiche": startnummer_bereiche,
    })
    conn.execute(
        """
        INSERT INTO veranstaltung (
            id, verein, ort, datum, vereins_nr, pruefungsnummer,
            wertungsrichter_1, wertungsrichter_2, wertungsrichter_3, wertungsrichter_4, wertungsrichter_5,
            pruefungsleiter, pruefungsgebuehr_ed, pruefungsgebuehr_dk, zeitplan_start,
            verband, meldestelle, angebotene_pruefungen, startnummer_bereiche, dk_mindestabstand,
            startnummer_bereichsgroesse, lr_km_satz, lr_tagespauschale, lr_abrechnung, checkliste,
            checkliste_eigene
        ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            verein=excluded.verein, ort=excluded.ort, datum=excluded.datum,
            vereins_nr=excluded.vereins_nr, pruefungsnummer=excluded.pruefungsnummer,
            wertungsrichter_1=excluded.wertungsrichter_1, wertungsrichter_2=excluded.wertungsrichter_2,
            wertungsrichter_3=excluded.wertungsrichter_3, wertungsrichter_4=excluded.wertungsrichter_4,
            wertungsrichter_5=excluded.wertungsrichter_5,
            pruefungsleiter=excluded.pruefungsleiter,
            pruefungsgebuehr_ed=excluded.pruefungsgebuehr_ed, pruefungsgebuehr_dk=excluded.pruefungsgebuehr_dk,
            zeitplan_start=excluded.zeitplan_start,
            verband=excluded.verband, meldestelle=excluded.meldestelle,
            angebotene_pruefungen=excluded.angebotene_pruefungen,
            startnummer_bereiche=excluded.startnummer_bereiche,
            dk_mindestabstand=excluded.dk_mindestabstand,
            startnummer_bereichsgroesse=excluded.startnummer_bereichsgroesse,
            lr_km_satz=excluded.lr_km_satz, lr_tagespauschale=excluded.lr_tagespauschale,
            lr_abrechnung=excluded.lr_abrechnung, checkliste=excluded.checkliste,
            checkliste_eigene=excluded.checkliste_eigene
        """,
        (
            verein, ort, datum, vereins_nr, pruefungsnummer, wertungsrichter_1, wertungsrichter_2,
            wertungsrichter_3, wertungsrichter_4, wertungsrichter_5,
            pruefungsleiter, pruefungsgebuehr_ed, pruefungsgebuehr_dk, zeitplan_start,
            verband, meldestelle, angebotene_pruefungen, startnummer_bereiche, dk_mindestabstand,
            startnummer_bereichsgroesse, lr_km_satz, lr_tagespauschale, lr_abrechnung,
            checkliste, checkliste_eigene,
        ),
    )
    if commit:
        conn.commit()

def get_veranstaltung(conn: sqlite3.Connection) -> dict | None:
    row = conn.execute("SELECT * FROM veranstaltung WHERE id = 1").fetchone()
    return dict(row) if row else None

@_mit_rollback
def speichere_ausdrucke(conn: sqlite3.Connection, text: str) -> None:
    """Schreibt, wann welcher Ausdruck zuletzt erstellt wurde (JSON aus checkliste.ausdrucke_als_text). Eigene
    Anweisung statt eines Felds in set_veranstaltung: So lässt jeder andere Schreiber der Veranstaltungsdaten
    die Spalte stehen, auch ältere Programmversionen, die sie nicht kennen, und sie wandert weder in den
    Web-Stand noch in einen neuen Termin. Ohne Veranstaltung (leere Datei) passiert nichts."""
    conn.execute("UPDATE veranstaltung SET ausdrucke = ? WHERE id = 1", (text,))
    conn.commit()

#: Spalten, die nicht zu den Daten des Termins zählen: Nach der Sicherung wird sie vermerkt und abgehakt.
_NICHT_IM_TERMIN_STAND = {"checkliste", "ausdrucke"}

def termin_stand(conn: sqlite3.Connection) -> str:
    """Prüfsumme über alle Daten des Termins außer Haken und Vermerken der Checkliste. Sie zeigt, ob sich seit der
    letzten Datensicherung etwas geändert hat; Änderungszeit der Datei und Änderungszähler taugen dafür nicht,
    denn auch das Vermerken der Sicherung schreibt in die Datei. Leere Felder (NULL) zählen nicht mit: Eine später
    dazukommende leere Spalte ändert die Summe nicht. Eine neue Spalte mit Vorgabewert (`NOT NULL DEFAULT 0`)
    ändert sie, der Überblick erinnert dann einmal zu viel; 0 muss zählen, sonst fiele „leer“ gegen „0 Punkte“
    nicht auf."""
    summe = hashlib.sha256()
    for tabelle in re.findall(r"CREATE TABLE IF NOT EXISTS (\w+)", SCHEMA):
        zeilen = [
            {k: v for k, v in dict(zeile).items() if v is not None and k not in _NICHT_IM_TERMIN_STAND}
            for zeile in conn.execute(f"SELECT * FROM {tabelle}").fetchall()
        ]
        summe.update(json.dumps([tabelle, sorted(json.dumps(z, sort_keys=True, default=str) for z in zeilen)]).encode())
    return summe.hexdigest()

def pruefungsgebuehr_fuer_art(veranstaltung: dict | None, art: str) -> str | None:
    """Liefert die für Art (ED/DK) in den Veranstaltungsdaten hinterlegte Prüfungsgebühr,
    oder None, wenn dafür noch keine hinterlegt ist (z. B. bei einer vor Einführung
    dieses Felds angelegten Veranstaltung)."""
    if not veranstaltung:
        return None
    spalte = "pruefungsgebuehr_ed" if art == "ED" else "pruefungsgebuehr_dk"
    return veranstaltung.get(spalte)

# --- Teilnehmer ----------------------------------------------------------

@dataclass
class NeuerTeilnehmer:
    nachname: str
    vorname: str
    rufname_hund: str
    art: str  # "ED" oder "DK"
    stufe: int  # 1, 2 oder 3
    disziplin: str | None = None  # Pflicht bei ED, muss None sein bei DK
    verein: str | None = None
    zwingername: str | None = None
    geschlecht: str | None = None
    schulterhoehe_cm: int | None = None
    chip_nr: str | None = None
    startnummer: int | None = None
    gegenstand_1: str | None = None
    gegenstand_2: str | None = None
    gegenstand_3: str | None = None
    # Welcher Disziplin (Trümmerfeld/Flächensuche/Behältnisstrecke) ist der jeweilige
    # Gegenstand zugeordnet? None = "frei" (keiner bestimmten Disziplin zugeordnet, kein
    # Default). Siehe gegenstand_fuer_disziplin() weiter unten.
    gegenstand_1_disziplin: str | None = None
    gegenstand_2_disziplin: str | None = None
    gegenstand_3_disziplin: str | None = None
    bezahlt: bool = False
    # Verwaltungs-/Kontaktdaten (siehe SCHEMA oben) - "verband" meint den übergeordneten
    # Dachverband (z.B. VDH), nicht den lokalen "verein" oben.
    verband: str | None = None
    mitgliedsnummer: str | None = None
    wurftag: str | None = None
    strasse: str | None = None
    hausnummer: str | None = None
    plz: str | None = None
    ort: str | None = None
    email: str | None = None
    telefon: str | None = None
    # Rasse/Tollwutimpfung sowie ein optionaler Halter-Block (Nutzerwunsch 20.09., siehe
    # SCHEMA/_TEILNEHMER_NEUE_SPALTEN) - der Halter (Hundeeigentümer) kann laut
    # Meldeformular eine andere Person als der Hundeführer (nachname/vorname oben) sein.
    # Bleibt komplett leer, solange kein abweichender Halter angegeben wird.
    rasse: str | None = None
    tollwutimpfung_bis: str | None = None
    # Geburtsdatum des Hundeführers/der Hundeführerin (Nutzerwunsch 21.09., siehe SCHEMA/
    # _TEILNEHMER_NEUE_SPALTEN oben) - Grundlage für ist_jugendlicher() weiter unten.
    geburtsdatum: str | None = None
    halter_vorname: str | None = None
    halter_nachname: str | None = None
    halter_strasse: str | None = None
    halter_hausnummer: str | None = None
    halter_plz: str | None = None
    halter_ort: str | None = None
    halter_mitgliedsverein: str | None = None
    halter_mitgliedsnummer: str | None = None
    halter_lu_nr: str | None = None

# Sicherheitskorrektur I-5/I-1: Obergrenzen für Textfelder und die Schulterhöhe. Ein einzelner
# überlanger Wert (z. B. aus einem Formular oder einer CSV-Datei) darf keine Ausdrucke des ganzen
# Termins verhindern. Über der Grenze wird die Meldung mit Feldname abgelehnt, nichts wird still
# gekürzt. (Feldname im NeuerTeilnehmer, Anzeigename, höchstens Zeichen.)
_FELD_LAENGEN: tuple[tuple[str, str, int], ...] = (
    ("nachname", "Nachname", 100), ("vorname", "Vorname", 100), ("rufname_hund", "Rufname des Hundes", 100),
    ("halter_vorname", "Vorname des Halters", 100), ("halter_nachname", "Nachname des Halters", 100),
    ("verein", "Verein", 200), ("zwingername", "Zwingername", 200), ("rasse", "Rasse", 200),
    ("verband", "Verband", 200), ("strasse", "Straße", 200), ("ort", "Ort", 200),
    ("halter_strasse", "Straße des Halters", 200), ("halter_ort", "Ort des Halters", 200),
    ("halter_mitgliedsverein", "Mitgliedsverein des Halters", 200),
    ("gegenstand_1", "Gegenstand 1", 200), ("gegenstand_2", "Gegenstand 2", 200),
    ("gegenstand_3", "Gegenstand 3", 200), ("email", "E-Mail", 254),
    ("chip_nr", "Kennzeichnung", 40), ("mitgliedsnummer", "Mitgliedsnummer", 40),
    ("wurftag", "Wurftag", 40), ("geburtsdatum", "Geburtsdatum", 40),
    ("tollwutimpfung_bis", "Tollwutimpfung", 40), ("hausnummer", "Hausnummer", 40), ("plz", "PLZ", 40),
    ("telefon", "Telefon", 40), ("geschlecht", "Geschlecht", 40),
    ("halter_hausnummer", "Hausnummer des Halters", 40), ("halter_plz", "PLZ des Halters", 40),
    ("halter_mitgliedsnummer", "Mitgliedsnummer des Halters", 40), ("halter_lu_nr", "LU-Nr. des Halters", 40),
)
FELD_LAENGEN: dict[str, int] = {feld: hoechstens for feld, _name, hoechstens in _FELD_LAENGEN}
SCHULTERHOEHE_MIN = 1
SCHULTERHOEHE_MAX = 100  # wie die Eingabe im Teilnehmer-Dialog

def pruefe_teilnehmer_werte(t: NeuerTeilnehmer, bisher: dict | None = None) -> None:
    """Wirft ValueError mit einer für den Nutzer verständlichen Begründung, wenn ein Textfeld von `t`
    die Obergrenze aus FELD_LAENGEN überschreitet, die Schulterhöhe außerhalb von 1 bis 100 cm liegt
    oder eine Zahl nicht in die Datenbank passt (Sicherheitskorrektur I-5/I-1). Mit `bisher` (der
    vorhandene Datensatz beim Bearbeiten) werden nur geänderte Felder geprüft, damit ein Altwert über
    der Grenze das Speichern anderer Änderungen nicht blockiert."""
    for mangel in teilnehmer_maengel(t, bisher):
        raise ValueError(mangel)

def teilnehmer_maengel(t: NeuerTeilnehmer, bisher: dict | None = None) -> Iterator[str]:
    """Alle Angaben von `t`, die pruefe_teilnehmer_werte ablehnt, je ein Text. `bisher` wie dort."""
    bisher = bisher or {}
    for feld, bezeichnung, hoechstens in _FELD_LAENGEN:
        wert = getattr(t, feld)
        if isinstance(wert, str) and len(wert) > hoechstens and wert != bisher.get(feld):
            yield f"{bezeichnung} ist zu lang (höchstens {hoechstens} Zeichen, hier {len(wert)})"
    hoehe = t.schulterhoehe_cm
    if "schulterhoehe_cm" in bisher and bisher["schulterhoehe_cm"] == hoehe:
        hoehe = None  # unverändert: nicht erneut prüfen
    if hoehe is not None and (isinstance(hoehe, bool) or not isinstance(hoehe, (int, float))):
        yield "Schulterhöhe ist keine Zahl"  # z. B. Text oder BLOB aus einer fremden Datei
    elif hoehe is not None and not SCHULTERHOEHE_MIN <= hoehe <= SCHULTERHOEHE_MAX:
        yield (f"Schulterhöhe {hoehe if abs(hoehe) < 10**6 else 'außerhalb des Bereichs'} ist ungültig "
               f"– bitte eine ganze Zahl von {SCHULTERHOEHE_MIN} bis {SCHULTERHOEHE_MAX} cm angeben")
    for feld in ("startnummer", "stufe"):
        wert = getattr(t, feld)
        if isinstance(wert, int) and abs(wert) >= 2 ** 62:
            yield f"{feld} ist zu groß"
    nummer = t.startnummer
    if nummer is not None and nummer != bisher.get("startnummer") and (
            isinstance(nummer, bool) or not isinstance(nummer, int) or not 1 <= nummer <= HOECHSTE_STARTNUMMER):
        lesbar = isinstance(nummer, (int, float)) and abs(nummer) < 10**6
        yield (f"Startnummer {nummer if lesbar else 'außerhalb des Bereichs'} ist ungültig "
               f"– erlaubt sind die Zahlen 1 bis {HOECHSTE_STARTNUMMER}")

@_mit_rollback
def add_teilnehmer(conn: sqlite3.Connection, t: NeuerTeilnehmer, *, commit: bool = True) -> int:
    """Legt eine Meldung samt leerer Ergebniszeile an und gibt ihre ID zurück. commit=False wie bei
    eintragen_ergebnis() (Web-Sync-Export in einer Transaktion, L6)."""
    pruefe_teilnehmer_werte(t)
    cur = conn.execute(
        """
        INSERT INTO teilnehmer (
            nachname, vorname, verein, zwingername, rufname_hund, geschlecht,
            schulterhoehe_cm, chip_nr, art, stufe, disziplin, startnummer,
            gegenstand_1, gegenstand_2, gegenstand_3,
            gegenstand_1_disziplin, gegenstand_2_disziplin, gegenstand_3_disziplin, bezahlt,
            verband, mitgliedsnummer, wurftag, strasse, hausnummer, plz, ort, email, telefon,
            rasse, tollwutimpfung_bis, geburtsdatum,
            halter_vorname, halter_nachname, halter_strasse, halter_hausnummer,
            halter_plz, halter_ort, halter_mitgliedsverein, halter_mitgliedsnummer, halter_lu_nr
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        (
            t.nachname, t.vorname, t.verein, t.zwingername, t.rufname_hund, t.geschlecht,
            t.schulterhoehe_cm, t.chip_nr, t.art, t.stufe, t.disziplin, t.startnummer,
            t.gegenstand_1, t.gegenstand_2, t.gegenstand_3,
            t.gegenstand_1_disziplin, t.gegenstand_2_disziplin, t.gegenstand_3_disziplin, int(t.bezahlt),
            t.verband, t.mitgliedsnummer, t.wurftag, t.strasse, t.hausnummer, t.plz, t.ort, t.email, t.telefon,
            t.rasse, t.tollwutimpfung_bis, t.geburtsdatum,
            t.halter_vorname, t.halter_nachname, t.halter_strasse, t.halter_hausnummer,
            t.halter_plz, t.halter_ort, t.halter_mitgliedsverein, t.halter_mitgliedsnummer, t.halter_lu_nr,
        ),
    )
    teilnehmer_id = cur.lastrowid
    conn.execute("INSERT INTO ergebnisse (teilnehmer_id) VALUES (?)", (teilnehmer_id,))
    if commit:
        conn.commit()
    return teilnehmer_id

def list_teilnehmer(conn: sqlite3.Connection, nur_teilnehmende: bool = False) -> list[dict]:
    """Alle Teilnehmer des Termins. Mit `nur_teilnehmende=True` ohne die als "keine
    Teilnahme" markierten (Nutzerwunsch 02.10.2026) - so laden alle nachgelagerten
    Prozesse (Ergebniserfassung, Auswertung, Zeitplan, Bedarf, PDFs, Web-Export), damit
    nicht erschienene Teilnehmer dort nirgends mehr auftauchen. Ohne Filter bleibt es für
    die Teilnehmerliste selbst, Startnummern, Dubletten-Prüfungen und die
    Prüfungsleitungs-Übersicht (Gebühren)."""
    query = "SELECT * FROM teilnehmer"
    if nur_teilnehmende:
        query += " WHERE COALESCE(keine_teilnahme, 0) = 0"
    rows = conn.execute(query + " ORDER BY startnummer, nachname").fetchall()
    return [dict(r) for r in rows]

def vergebene_startnummern(conn: sqlite3.Connection, ausser_teilnehmer_id: int | None = None) -> set[int]:
    """Alle bereits vergebenen Startnummern in diesem Termin (für Dubletten-Prüfung/Vorschlag
    in der GUI). `ausser_teilnehmer_id` blendet die eigene Nummer beim Bearbeiten aus."""
    query = "SELECT startnummer FROM teilnehmer WHERE startnummer IS NOT NULL"
    params: list = []
    if ausser_teilnehmer_id is not None:
        query += " AND id != ?"
        params.append(ausser_teilnehmer_id)
    # Spaltenname statt Positionsindex (row[0]): sqlite3.Row erlaubt beides, die
    # dict-artigen Zeilen der PostgreSQL-Verbindung (_PostgresConnection) nur den Zugriff
    # per Spaltenname - siehe SCHEMA_POSTGRES/init_db_postgres weiter oben.
    return {row["startnummer"] for row in conn.execute(query, params).fetchall()}

# --- Startnummern-Bereiche und Sammelvergabe (UX-Test 02.10.2026, U1) ---------------
# Marcos Entscheidungen: Bereich je Prüfung (Art + LK + Disziplin), je Termin gespeichert;
# die Sammelvergabe vergibt nur an Teilnehmer OHNE Nummer (vergebene werden nie
# überschrieben), überspringt "keine Teilnahme", und ein Bereich ist Pflicht - ohne Bereich
# oder bei vollem Bereich bleiben die Teilnehmer ohne Nummer und werden gemeldet.
# Überlappende Bereiche sind nicht erlaubt.

def pruefungs_kuerzel(art: str, stufe: int, disziplin: str | None) -> str:
    """Kürzel der Prüfung eines Teilnehmers wie in ALLE_PRUEFUNGEN (z. B. "DK1",
    "ED2-Trümmerfeld")."""
    return f"DK{stufe}" if art == "DK" else f"ED{stufe}-{disziplin}"

def startnummer_bereiche(veranstaltung: dict | None) -> dict[str, tuple[int, int]]:
    """Liest die Startnummern-Bereiche ("DK1=1-20,ED1-Trümmerfeld=21-40") als
    {kuerzel: (von, bis)}. Unlesbare Einträge werden ignoriert."""
    text = (veranstaltung or {}).get("startnummer_bereiche") or ""
    bereiche: dict[str, tuple[int, int]] = {}
    for eintrag in text.split(","):
        kuerzel, _, spanne = eintrag.strip().partition("=")
        von, _, bis = spanne.partition("-")
        try:
            bereiche[kuerzel.strip()] = (int(von), int(bis))
        except ValueError:
            continue
    return bereiche

def startnummer_bereiche_als_text(bereiche: dict[str, tuple[int, int]]) -> str | None:
    """Speicherform für veranstaltung.startnummer_bereiche (None, wenn leer), in der
    Reihenfolge von ALLE_PRUEFUNGEN."""
    teile = [
        f"{p.kuerzel}={bereiche[p.kuerzel][0]}-{bereiche[p.kuerzel][1]}"
        for p in ALLE_PRUEFUNGEN if p.kuerzel in bereiche
    ]
    return ",".join(teile) or None

def pruefe_startnummer_bereiche(bereiche: dict[str, tuple[int, int]]) -> str | None:
    """Fehlertext für den Nutzer oder None: jeder Bereich von >= 1 und bis >= von,
    keine zwei Bereiche überschneiden sich."""
    def bezeichnung(kuerzel):
        pruefung = pruefung_nach_kuerzel(kuerzel)
        return pruefung.bezeichnung if pruefung else kuerzel

    for kuerzel, (von, bis) in bereiche.items():
        if von < 1 or bis < von:
            return f"{bezeichnung(kuerzel)}: Bereich {von}–{bis} ist ungültig (von ab 1, bis nicht kleiner als von)."
    eintraege = sorted(bereiche.items(), key=lambda e: e[1])
    for (k1, (_v1, b1)), (k2, (v2, _b2)) in zip(eintraege, eintraege[1:]):
        if v2 <= b1:
            return (
                f"Die Startnummern-Bereiche von {bezeichnung(k1)} und {bezeichnung(k2)} "
                "überschneiden sich."
            )
    return None

#: Standardgröße eines Startnummern-Bereichs je Prüfung (Marco 09.10.2026) und
#: höchste Startnummer (wie das Startnummer-Feld im Teilnehmer-Dialog).
STANDARD_BEREICHSGROESSE = 20

HOECHSTE_STARTNUMMER = 999

def startnummer_bereichsgroesse(veranstaltung: dict | None) -> int:
    """Gespeicherte Standardgröße der Startnummern-Bereiche (Standard 20)."""
    roh = (veranstaltung or {}).get("startnummer_bereichsgroesse")
    try:
        groesse = int(roh)
    except (TypeError, ValueError):
        return STANDARD_BEREICHSGROESSE
    return groesse if 1 <= groesse <= HOECHSTE_STARTNUMMER else STANDARD_BEREICHSGROESSE

def bereiche_automatisch_berechnen(
    groessen: dict[str, int], start: int = 1
) -> dict[str, tuple[int, int]]:
    """Lückenlose Startnummern-Bereiche ab `start` in der Reihenfolge von
    ALLE_PRUEFUNGEN (Marco 09.10.2026), z. B. {"ED1-Trümmerfeld": 20,
    "ED1-Flächensuche": 20} -> Trümmer 1-20, Fläche 21-40. Prüfungen, die nicht in
    `groessen` stehen oder eine Größe < 1 haben, bekommen keinen Bereich. Wirft
    ValueError mit einem Text für den Nutzer, wenn die Nummern über 999 hinauslaufen."""
    bereiche: dict[str, tuple[int, int]] = {}
    naechste = start
    for pruefung in ALLE_PRUEFUNGEN:
        groesse = groessen.get(pruefung.kuerzel, 0)
        if groesse < 1:
            continue
        bis = naechste + groesse - 1
        if bis > HOECHSTE_STARTNUMMER:
            raise ValueError(
                f"Die Bereiche passen nicht in die Startnummern 1–{HOECHSTE_STARTNUMMER} "
                f"({pruefung.bezeichnung} ginge bis {bis}). Bitte die Anzahl verkleinern."
            )
        bereiche[pruefung.kuerzel] = (naechste, bis)
        naechste = bis + 1
    return bereiche

def bereiche_ergaenzt(conn: sqlite3.Connection) -> dict[str, tuple[int, int]] | None:
    """Die gespeicherten Startnummern-Bereiche, ergänzt um einen Bereich für jede Prüfung, die noch keinen hat und Starter ohne
    Nummer; ist noch gar keiner festgelegt, für jede angebotene, wie „Bereiche automatisch festlegen“. None, wenn das nicht geht
    oder danach trotzdem jemand ohne Nummer bliebe. Schreibt nichts."""
    veranstaltung = get_veranstaltung(conn)
    if veranstaltung is None:
        return None
    da = startnummer_bereiche(veranstaltung)
    offen = Counter(_teilnehmer_kuerzel(t) for t in teilnehmer_ohne_startnummer(conn))
    alle = Counter(_teilnehmer_kuerzel(t) for t in list_teilnehmer(conn, nur_teilnehmende=True))
    neue = set(offen) if da else set(alle) | {p.kuerzel for p in angebotene_pruefungen(veranstaltung)}
    groesse = startnummer_bereichsgroesse(veranstaltung)
    try:
        bereiche = {**da, **bereiche_automatisch_berechnen(
            {k: max(groesse, alle[k]) for k in neue - set(da)}, max((bis for _von, bis in da.values()), default=0) + 1)}
    except ValueError:
        return None
    vergeben = vergebene_startnummern(conn)
    for kuerzel, zahl in offen.items():
        von, bis = bereiche.get(kuerzel, (1, 0))
        if sum(n not in vergeben for n in range(von, bis + 1)) < zahl:
            return None
    return None if pruefe_startnummer_bereiche(bereiche) else bereiche

@dataclass
class StartnummernVergabe:
    """Ergebnis von fehlende_startnummern_vergeben()."""
    vergeben: list[tuple[dict, int]] = field(default_factory=list)
    ohne_bereich: list[dict] = field(default_factory=list)
    bereich_voll: list[dict] = field(default_factory=list)

def _teilnehmer_kuerzel(t: dict) -> str:
    return pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"])

class StartnummernGeaendert(Exception):
    """Vergeben würde inzwischen etwas anderes als gezeigt. Geschrieben ist nichts."""


def startnummern_planen(
    conn: sqlite3.Connection, pruefung: str | None = None, bereiche: dict[str, tuple[int, int]] | None = None
) -> StartnummernVergabe:
    """Was fehlende_startnummern_vergeben tun würde. Schreibt nichts."""
    if bereiche is None:
        bereiche = startnummer_bereiche(get_veranstaltung(conn))
    reihenfolge = {p.kuerzel: i for i, p in enumerate(ALLE_PRUEFUNGEN)}
    offen = teilnehmer_ohne_startnummer(conn, pruefung)
    offen.sort(key=lambda t: (
        reihenfolge.get(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]), len(reihenfolge)),
        (t["nachname"] or "").casefold(), (t["vorname"] or "").casefold(), t["id"],
    ))
    vergeben_nummern = vergebene_startnummern(conn)
    ergebnis = StartnummernVergabe()
    for t in offen:
        bereich = bereiche.get(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]))
        if bereich is None:
            ergebnis.ohne_bereich.append(t)
            continue
        nummer = next(
            (n for n in range(bereich[0], bereich[1] + 1) if n not in vergeben_nummern), None
        )
        if nummer is None:
            ergebnis.bereich_voll.append(t)
            continue
        vergeben_nummern.add(nummer)
        ergebnis.vergeben.append((t, nummer))
    return ergebnis


def _bereiche_dazu(conn, bereiche: dict[str, tuple[int, int]]) -> None:
    """Ohne Commit: legt fest, was in `bereiche` noch fehlt. Die gespeicherten bleiben, wie sie sind."""
    text = (get_veranstaltung(conn) or {}).get("startnummer_bereiche") or ""
    da = startnummer_bereiche({"startnummer_bereiche": text})
    if not set(bereiche) - set(da):
        return
    if text == (startnummer_bereiche_als_text(da) or ""):
        neu = startnummer_bereiche_als_text({**bereiche, **da})
    else:  # darin steht etwas, das dieses Programm nicht versteht
        neu = f"{text},{startnummer_bereiche_als_text({k: b for k, b in bereiche.items() if k not in da})}"
    conn.execute("UPDATE veranstaltung SET startnummer_bereiche = ? WHERE id = 1", (neu,))


def fehlende_startnummern_vergeben(
    conn: sqlite3.Connection, pruefung: str | None = None, bereiche: dict[str, tuple[int, int]] | None = None,
    gezeigt: StartnummernVergabe | None = None,
) -> StartnummernVergabe:
    """Vergibt allen Teilnehmern OHNE Startnummer (außer "keine Teilnahme") die jeweils
    kleinste freie Nummer im Bereich ihrer Prüfung - Reihenfolge nach Prüfung (wie
    ALLE_PRUEFUNGEN), darin nach Name. Bereits vergebene Nummern bleiben unangetastet.
    Teilnehmer ohne hinterlegten Bereich bzw. bei vollem Bereich bleiben ohne Nummer und
    werden im Ergebnis aufgeführt. Alles in einer Transaktion. Mit `pruefung` (Kürzel wie
    in ALLE_PRUEFUNGEN) nur für die Teilnehmer dieser Prüfung (Marco 09.10.2026: der
    Filter Art/LK unter „Teilnehmer“ schränkt die Vergabe ein). `bereiche` (bereiche_ergaenzt): Die davon noch fehlenden legt
    es in derselben Transaktion fest. `gezeigt` (startnummern_planen): Hat sich seither etwas geändert, auch an den
    Bereichen, schreibt es nichts (StartnummernGeaendert)."""
    try:
        schreibsperre(conn)  # vor dem Lesen: Vergeben wird genau das, was danach geprüft ist
        if gezeigt is not None and bereiche is not None and bereiche_ergaenzt(conn) != bereiche:
            raise StartnummernGeaendert
        ergebnis = startnummern_planen(conn, pruefung, bereiche)
        if gezeigt is not None and ergebnis != gezeigt:
            raise StartnummernGeaendert
        if bereiche is not None:
            _bereiche_dazu(conn, bereiche)
        for t, nummer in ergebnis.vergeben:
            conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer, t["id"]))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return ergebnis

def get_teilnehmer(conn: sqlite3.Connection, teilnehmer_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone()
    return dict(row) if row else None

class TeilnehmerGeloescht(ValueError):
    """Der Teilnehmer, der geändert werden soll, ist inzwischen gelöscht (z. B. in einem zweiten Programmfenster).
    Ohne diese Prüfung träfe das UPDATE keine Zeile, und die Eingabe ginge still verloren."""


def _vorhandener_teilnehmer(conn: sqlite3.Connection, teilnehmer_id: int) -> dict:
    """Der gespeicherte Teilnehmer, sonst TeilnehmerGeloescht. Vorher SELECT statt
    cursor.rowcount, wie db_ergebnisse.setze_notiz."""
    vorhanden = get_teilnehmer(conn, teilnehmer_id)
    if vorhanden is None:
        raise TeilnehmerGeloescht("Teilnehmer nicht gefunden")
    return vorhanden


@_mit_rollback
def update_teilnehmer(conn: sqlite3.Connection, teilnehmer_id: int, t: NeuerTeilnehmer) -> None:
    """Speichert die Stammdaten; TeilnehmerGeloescht, wenn es den Teilnehmer nicht mehr gibt."""
    pruefe_teilnehmer_werte(t, _vorhandener_teilnehmer(conn, teilnehmer_id))  # nur geänderte Felder
    conn.execute(
        """
        UPDATE teilnehmer SET
            nachname=?, vorname=?, verein=?, zwingername=?, rufname_hund=?, geschlecht=?,
            schulterhoehe_cm=?, chip_nr=?, art=?, stufe=?, disziplin=?, startnummer=?,
            gegenstand_1=?, gegenstand_2=?, gegenstand_3=?,
            gegenstand_1_disziplin=?, gegenstand_2_disziplin=?, gegenstand_3_disziplin=?, bezahlt=?,
            verband=?, mitgliedsnummer=?, wurftag=?, strasse=?, hausnummer=?, plz=?, ort=?, email=?, telefon=?,
            rasse=?, tollwutimpfung_bis=?, geburtsdatum=?,
            halter_vorname=?, halter_nachname=?, halter_strasse=?, halter_hausnummer=?,
            halter_plz=?, halter_ort=?, halter_mitgliedsverein=?, halter_mitgliedsnummer=?, halter_lu_nr=?
        WHERE id=?
        """,
        (
            t.nachname, t.vorname, t.verein, t.zwingername, t.rufname_hund, t.geschlecht,
            t.schulterhoehe_cm, t.chip_nr, t.art, t.stufe, t.disziplin, t.startnummer,
            t.gegenstand_1, t.gegenstand_2, t.gegenstand_3,
            t.gegenstand_1_disziplin, t.gegenstand_2_disziplin, t.gegenstand_3_disziplin,
            int(t.bezahlt),
            t.verband, t.mitgliedsnummer, t.wurftag, t.strasse, t.hausnummer, t.plz, t.ort, t.email, t.telefon,
            t.rasse, t.tollwutimpfung_bis, t.geburtsdatum,
            t.halter_vorname, t.halter_nachname, t.halter_strasse, t.halter_hausnummer,
            t.halter_plz, t.halter_ort, t.halter_mitgliedsverein, t.halter_mitgliedsnummer, t.halter_lu_nr,
            teilnehmer_id,
        ),
    )
    conn.commit()

def teilnehmer_sichern(conn: sqlite3.Connection, teilnehmer_id: int) -> dict | None:
    """Vollständiger Stand eines Teilnehmers (Stammdaten und Ergebnis) für „Rückgängig“ nach
    dem Löschen (Marco 10.11.2026); None, wenn es ihn nicht gibt."""
    row = conn.execute("SELECT * FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone()
    if row is None:
        return None
    ergebnis = conn.execute("SELECT * FROM ergebnisse WHERE teilnehmer_id = ?", (teilnehmer_id,)).fetchone()
    sicherung = {"teilnehmer": dict(row), "ergebnis": dict(ergebnis) if ergebnis else None}
    if belege := belege_zum_sichern(conn):
        sicherung["web_belege"] = belege
        sicherung["web_abweichend"] = abweichungen_lesen(conn)
    if berichte := _web_berichte(conn, teilnehmer_id):
        sicherung["web_berichte"] = berichte
    if starter := starter_von(conn, teilnehmer_id):
        sicherung["web_starter"] = starter
    return sicherung


@dataclass(frozen=True)
class _Startmerkmale:
    """Woran ein Start in einer anderen Fassung desselben Termins wiederzuerkennen ist."""
    id: object
    #: Art, LK und Disziplin; None, wenn die Datei sie nicht nennt
    pruefung: tuple | None
    chip: str | None
    #: Nachname, Vorname, Rufname
    name: tuple[str, str, str]

    @classmethod
    def aus(cls, t: dict) -> _Startmerkmale:
        def norm(wert) -> str:
            return " ".join(unicodedata.normalize("NFC", str(wert if wert is not None else "")).split()).casefold()

        bekannt = all(t.get(s) is not None for s in ("art", "stufe")) and "disziplin" in t
        return cls(t.get("id"), tuple(norm(t[s]) for s in ("art", "stufe", "disziplin")) if bekannt else None,
                   chip_schluessel(t), tuple(norm(t.get(s)) for s in ("nachname", "vorname", "rufname_hund")))

    def gleicher_start(self, andere: _Startmerkmale) -> bool:
        """Dieselbe Prüfung und dasselbe Team. Verschiedene Kennzeichnungen sind nie derselbe Hund (Marco 16.12.2026). Bei
        gleicher Kennzeichnung und gleicher Kennnummer darf der Name berichtigt sein, solange der Vorname bleibt: Denselben
        Hund kann auch jemand anderes führen."""
        if self.pruefung is None or self.pruefung != andere.pruefung or (self.chip and andere.chip and self.chip != andere.chip):
            return False
        if self.id == andere.id:
            return self.name == andere.name or bool(self.chip and andere.chip and self.name[1] == andere.name[1])
        return self.name == andere.name and bool(self.name[0] and self.name[2])


def starts_zuordnen(eigene: Sequence[dict], kopie: Sequence[dict]) -> dict[int, int]:
    """Kennnummer eines Starts -> Kennnummer desselben Starts in der Kopie (28.12.2026). Nur was eindeutig derselbe Start ist
    (_Startmerkmale.gleicher_start), im Zweifel fehlt er. Die Kennnummer allein sagt nichts: Zwei Rechner vergeben nach einer
    gemeinsamen Sicherung dieselbe für verschiedene Starts. Sie entscheidet nur zwischen mehreren gleichen, und das auch nur, wenn
    es in beiden dieselben sind."""
    hier, dort = ([_Startmerkmale.aus(t) for t in teil] for teil in (eigene, kopie))
    je_pruefung: dict[tuple | None, list[_Startmerkmale]] = {}
    for m in dort:
        je_pruefung.setdefault(m.pruefung, []).append(m)
    passend = {m.id: {k.id for k in je_pruefung.get(m.pruefung, ()) if m.gleicher_start(k)} for m in hier}
    umgekehrt: dict[object, set] = {}
    for eigen, ziele in passend.items():
        for ziel in ziele:
            umgekehrt.setdefault(ziel, set()).add(eigen)
    zuordnung = {}
    for eigen, ziele in passend.items():
        if len(ziele) == 1 and len(umgekehrt[ziel := next(iter(ziele))]) == 1:
            zuordnung[eigen] = ziel
        elif eigen in ziele and umgekehrt[eigen] == ziele:
            zuordnung[eigen] = eigen
    return zuordnung


def _starts_beider(quelle: sqlite3.Connection, conn: sqlite3.Connection) -> tuple[list[dict], list[dict]]:
    # SELECT *: Kopien älterer Versionen haben nicht jede Spalte (chip_nr).
    eigene, kopie = ([dict(z) for z in v.execute("SELECT * FROM teilnehmer ORDER BY nachname, vorname, id").fetchall()]
                     for v in (conn, quelle))
    return eigene, kopie


def fehlende_teilnehmer(quelle: sqlite3.Connection, conn: sqlite3.Connection) -> list[dict]:
    """Teilnehmer der Kopie `quelle` (z. B. aus „Auto-Sicherung“), die im Termin `conn` fehlen
    (Marco 12.11.2026: gelöschten Teilnehmer aus der Sicherung zurückholen). Verglichen wird die
    ID: sie wird nie neu vergeben (AUTOINCREMENT), eine fehlende ID ist also ein gelöschter
    Teilnehmer, außer derselbe Start steht unter einer anderen im Termin. Sortiert nach Nachname, Vorname."""
    eigene, kopie = _starts_beider(quelle, conn)
    da = {t["id"] for t in eigene} | set(starts_zuordnen(eigene, kopie).values())
    return [t for t in kopie if t["id"] not in da]


def verdraengte_teilnehmer(quelle: sqlite3.Connection, conn: sqlite3.Connection) -> list[tuple[dict, dict]]:
    """Für eine Kopie vor dem Überschreiben: Starts, unter deren Kennnummer im Termin etwas anderes steht, je mit diesem. Der
    überschreibende Stand kam vielleicht von einem anderen Rechner, der die Nummer selbst vergeben hat."""
    eigene, kopie = _starts_beider(quelle, conn)
    zuordnung = starts_zuordnen(eigene, kopie)
    je_id = {t["id"]: t for t in eigene}
    merkmale = [_Startmerkmale.aus(t) for t in eigene]
    return [(t, je_id[t["id"]]) for t in kopie if t["id"] in je_id and t["id"] not in zuordnung.values()
            and not any(m.gleicher_start(_Startmerkmale.aus(t)) for m in merkmale)]

@_mit_rollback
def teilnehmer_wiederherstellen(conn: sqlite3.Connection, sicherung: dict, neue_id: bool = False, *,
                                eigener_stand: bool = False) -> int | None:
    """Legt einen mit teilnehmer_sichern() gesicherten Teilnehmer wieder an (gleiche ID, mit
    Ergebnis). Ist seine Startnummer inzwischen vergeben, bleibt er ohne Nummer. Liefert die ID, oder
    None, wenn es sie schon gibt (nichts wird geändert); mit `neue_id` bekommt er dann eine neue (verdraengte_teilnehmer,
    nur SQLite). Stünden danach Werte in der Datei,
    die das Programm beim Öffnen ablehnt, wirft sie KopieWerteUnzulaessig und nichts wird
    geändert (Sicherheitskorrektur D-6).

    `eigener_stand`: Die Sicherung ist der Stand, der beim Löschen in genau dieser Datei stand („Rückgängig“). Ein
    überlanger Wert aus der Zeit vor den Längengrenzen war dann schon darin und kommt mit zurück."""
    daten = dict(sicherung["teilnehmer"])
    if conn.execute("SELECT 1 FROM teilnehmer WHERE id = ?", (daten["id"],)).fetchone():
        if not neue_id:
            return None
        # Was zum Web gehört, hängt an der alten Nummer und damit jetzt an einem anderen Start.
        sicherung = {k: w for k, w in sicherung.items() if k not in ("web_berichte", "web_starter")}
        # Höher als jede je vergebene: Zu einer gelöschten kann noch etwas aus dem Web gemerkt sein.
        daten["id"] = 1 + max(
            conn.execute("SELECT COALESCE(MAX(id), 0) FROM teilnehmer").fetchone()[0],
            conn.execute("SELECT COALESCE(MAX(seq), 0) FROM sqlite_sequence WHERE name = 'teilnehmer'").fetchone()[0])
    nummer = daten.get("startnummer")
    if nummer is not None and conn.execute(
            "SELECT 1 FROM teilnehmer WHERE startnummer = ?", (nummer,)).fetchone():
        daten["startnummer"] = None
    postgres = isinstance(conn, _PostgresConnection)
    heil = _web_tabellen_heil(conn)
    belege_behalten(conn, sicherung.get("web_belege") or {}, sicherung.get("web_abweichend", {}))  # vor allem Schreiben, siehe dort
    # Die Vergleichsbasis zum Web (db_web_basis) kann neuer sein als dieser Stand. Ohne sie holt das Programm beim nächsten
    # Mal alles, was im Web für ihn eingetragen ist.
    _web_abgleich_vergessen(conn, daten["id"], heil)
    if heil.get(TABELLE_STARTER):
        starter_zurueck(conn, daten["id"], sicherung.get("web_starter"))
    for feld, bezeichnung, hoechstens in _FELD_LAENGEN if not eigener_stand else ():
        wert = daten.get(feld)  # Längengrenzen wie beim Anlegen (Sicherheitskorrektur I-5)
        if isinstance(wert, str) and len(wert) > hoechstens:
            name = " ".join(str(daten.get(f) or "")[:80] for f in ("vorname", "nachname")).strip()
            raise KopieWerteUnzulaessig(
                f"Bei {name or 'einem Teilnehmer'} ist in der Kopie eine Angabe zu lang: {bezeichnung} "
                f"(höchstens {hoechstens} Zeichen, hier {len(wert)}). Dieser Teilnehmer wurde nicht übernommen.")
    spalten = _spalten_fuer_einfuegen(postgres, "teilnehmer", daten)
    # PostgreSQL: id ist GENERATED ALWAYS AS IDENTITY, die alte ID braucht OVERRIDING SYSTEM VALUE
    # (die Sequenz liegt ohnehin schon darüber, die ID wurde früher von ihr vergeben).
    ueberschreiben = " OVERRIDING SYSTEM VALUE" if postgres else ""
    conn.execute(
        f"INSERT INTO teilnehmer ({_spaltenliste(postgres, spalten)}){ueberschreiben} "
        f"VALUES ({', '.join('?' for _ in spalten)})",
        [daten[s] for s in spalten],
    )
    if sicherung.get("ergebnis"):
        ergebnis = {**sicherung["ergebnis"], "teilnehmer_id": daten["id"]}
        spalten = _spalten_fuer_einfuegen(postgres, "ergebnisse", ergebnis)
        conn.execute(
            f"INSERT INTO ergebnisse ({_spaltenliste(postgres, spalten)}) "
            f"VALUES ({', '.join('?' for _ in spalten)})",
            [ergebnis[s] for s in spalten],
        )
    geloeschter_zurueck(conn, daten["id"], heil.get(TABELLE))
    if heil.get("web_bericht") and _web_bericht_brauchbar(conn):  # Was das Holen an ihm ersetzt hat, war vielleicht noch nicht zu sehen
        for zeilen in sicherung.get("web_berichte") or ():
            conn.execute("INSERT INTO web_bericht (teilnehmer_id, zeilen) VALUES (?, ?)", (daten["id"], zeilen))
    pruefe_werte_der_kopie(conn)  # D-6: keine Werte speichern, die beim Öffnen abgelehnt würden
    conn.commit()
    return daten["id"]

def _spalten_fuer_einfuegen(postgres: bool, tabelle: str, werte: dict) -> list[str]:
    """Spaltennamen für das INSERT in teilnehmer_wiederherstellen (Sicherheitskorrektur D-1).
    Die Namen stammen aus einer gesicherten, womöglich fremden Termin-Datei: bei SQLite werden
    nur Spalten übernommen, die das Programm selbst kennt (SCHEMA); alles andere wird nicht
    zurückgeholt. PostgreSQL: das Schema stammt vom Programm, dort unverändert."""
    if postgres:
        return list(werte)
    bekannt = _soll_spalten()[tabelle]
    return [spalte for spalte in werte if spalte in bekannt]

def _spaltenliste(postgres: bool, spalten: list[str]) -> str:
    """Kommagetrennte Spaltenliste für ein INSERT; bei SQLite zusätzlich in Anführungszeichen."""
    return ", ".join(spalten if postgres else (f'"{spalte}"' for spalte in spalten))

def startnummern_wiederherstellen(conn: sqlite3.Connection, nummern: dict[int, int]) -> int:
    """Setzt Startnummern (Teilnehmer-ID -> Nummer) zurück, soweit der Teilnehmer noch keine
    hat und die Nummer frei ist - „Rückgängig“ nach „Startnummern zurücksetzen“. Liefert die
    Zahl der wiederhergestellten Nummern."""
    zahl = 0
    try:
        for teilnehmer_id, nummer in nummern.items():
            hat = conn.execute("SELECT startnummer FROM teilnehmer WHERE id = ?", (teilnehmer_id,)).fetchone()
            if hat is None or hat["startnummer"] is not None:
                continue
            if conn.execute("SELECT 1 FROM teilnehmer WHERE startnummer = ?", (nummer,)).fetchone():
                continue
            conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer, teilnehmer_id))
            zahl += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return zahl

def startnummern_entfernen(conn: sqlite3.Connection, nummern: dict[int, int]) -> int:
    """Nimmt eben vergebene Startnummern (Teilnehmer-ID -> Nummer) wieder weg - „Rückgängig“ nach „Fehlende
    Startnummern vergeben“. Alle oder keine: Hat einer davon inzwischen eine andere Nummer oder fehlt er, bleibt
    alles, wie es ist. Liefert die Zahl der entfernten Nummern."""
    try:
        for teilnehmer_id, nummer in nummern.items():
            cursor = conn.execute(
                "UPDATE teilnehmer SET startnummer = NULL WHERE id = ? AND startnummer = ?", (teilnehmer_id, nummer))
            if cursor.rowcount != 1:
                conn.rollback()
                return 0
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(nummern)

def startnummern_zuruecksetzen(conn: sqlite3.Connection, pruefung: str | None = None) -> int:
    """Entfernt die Startnummern ALLER Teilnehmer des Termins (Marco 09.10.2026), z. B.
    um sie danach mit fehlende_startnummern_vergeben() neu zu vergeben - mit `pruefung`
    (Kürzel) nur die der Teilnehmer dieser Prüfung, einschließlich "keine Teilnahme".
    Liefert die Zahl der Teilnehmer, die vorher eine Nummer hatten."""
    ids = [
        t["id"] for t in list_teilnehmer(conn)
        if t["startnummer"] is not None and (pruefung is None or _teilnehmer_kuerzel(t) == pruefung)
    ]
    try:
        for teilnehmer_id in ids:
            conn.execute("UPDATE teilnehmer SET startnummer = NULL WHERE id = ?", (teilnehmer_id,))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return len(ids)

def teilnehmer_ohne_startnummer(conn: sqlite3.Connection, pruefung: str | None = None) -> list[dict]:
    """Teilnehmende (ohne „keine Teilnahme“) ohne Startnummer, mit `pruefung` (Kürzel) nur
    die dieser Prüfung - gemeinsame Auswahl für die Vergabe, den Hinweis unter
    „Teilnehmer“ und die Rückfrage nach einem Import (UX-Test 2026-11, T14)."""
    return [
        t for t in list_teilnehmer(conn, nur_teilnehmende=True)
        if t["startnummer"] is None and (pruefung is None or _teilnehmer_kuerzel(t) == pruefung)
    ]

def fehlende_startnummern_je_pruefung(conn: sqlite3.Connection) -> list[tuple[str, int]]:
    """(Kürzel, Anzahl) der Prüfungen, in denen teilnehmende Teilnehmer noch keine
    Startnummer haben, in der Reihenfolge von ALLE_PRUEFUNGEN - für den Hinweis unter den
    Startnummern-Knöpfen der Ansicht „Teilnehmer“ (Marco 09.10.2026)."""
    anzahl: dict[str, int] = {}
    for t in teilnehmer_ohne_startnummer(conn):
        kuerzel = _teilnehmer_kuerzel(t)
        anzahl[kuerzel] = anzahl.get(kuerzel, 0) + 1
    reihenfolge = {p.kuerzel: i for i, p in enumerate(ALLE_PRUEFUNGEN)}
    return sorted(anzahl.items(), key=lambda e: (reihenfolge.get(e[0], len(reihenfolge)), e[0]))

@_mit_rollback
def tausche_startnummern(conn: sqlite3.Connection, teilnehmer_id_a: int, teilnehmer_id_b: int) -> None:
    """Tauscht die Startnummern zweier Teilnehmer atomar - über eine kurzzeitige NULL-
    Zwischenstufe, da 'startnummer INTEGER UNIQUE' ein direktes Vertauschen sonst als
    Dublette ablehnen würde (Teilnehmer B hätte für einen Moment dieselbe Nummer wie
    Teilnehmer A). Erleichtert das Umnummerieren, ohne dass man Startnummern vorher von
    Hand an anderer Stelle 'freimachen' muss (Nutzerwunsch 20.09., Anmerkung zum
    Programm: 'ich muss die Nummern die ich jetzt eigentlich bräuchte erst „frei
    machen“, weil ich nicht doppelt vergeben kann'). Funktioniert unabhängig davon, ob
    einer der beiden (oder beide) noch gar keine Startnummer haben (None)."""
    a = _vorhandener_teilnehmer(conn, teilnehmer_id_a)
    b = _vorhandener_teilnehmer(conn, teilnehmer_id_b)
    nummer_a, nummer_b = a["startnummer"], b["startnummer"]
    conn.execute("UPDATE teilnehmer SET startnummer = NULL WHERE id = ?", (teilnehmer_id_a,))
    conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer_a, teilnehmer_id_b))
    conn.execute("UPDATE teilnehmer SET startnummer = ? WHERE id = ?", (nummer_b, teilnehmer_id_a))
    conn.commit()

def nummern_ausserhalb_nach_tausch(bereiche: dict[str, tuple[int, int]], a: dict, b: dict) -> int:
    """Wie viele der beiden Startnummern nach einem Tausch zwischen `a` und `b` außerhalb des
    Bereichs der neuen Prüfung lägen (0-2) - für die Warnung vor dem Tausch (Nachtest 2, N4).
    Ohne Nummer oder ohne Bereich zählt nichts; liegen die Nummern schon über Kreuz, bringt der
    Tausch sie gerade zurück (0). Ohne Qt, einzeln testbar (QS B22, W5)."""
    ausserhalb = 0
    for neue_nummer, t in ((b["startnummer"], a), (a["startnummer"], b)):
        bereich = bereiche.get(pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]))
        if neue_nummer is not None and bereich and not bereich[0] <= neue_nummer <= bereich[1]:
            ausserhalb += 1
    return ausserhalb

@_mit_rollback
def setze_bezahlt(conn: sqlite3.Connection, teilnehmer_id: int, bezahlt: bool) -> None:
    """Setzt/entfernt die Bezahlt-Markierung eines Teilnehmers, ohne die übrigen
    Stammdaten anzufassen - für den schnellen Umschalten-Button in der Teilnehmerliste
    (z.B. am Anmeldetisch), ohne dafür den kompletten Bearbeiten-Dialog öffnen zu müssen."""
    _vorhandener_teilnehmer(conn, teilnehmer_id)
    conn.execute("UPDATE teilnehmer SET bezahlt = ? WHERE id = ?", (int(bezahlt), teilnehmer_id))
    conn.commit()

#: R14 (PO 01.07.2022, II.1, Marco 28.11.2026): höchstens 2 Hunde je Hundeführer und Prüfung.
MAX_HUNDE_JE_HUNDEFUEHRER = 2

def hundefuehrer_mit_zu_vielen_hunden(teilnehmer: list[dict]) -> list[tuple[str, int]]:
    """Hundeführer (Nachname + Vorname, ohne Groß-/Kleinschreibung, Leerraum und Unicode-Schreibweise), die mit
    mehr als MAX_HUNDE_JE_HUNDEFUEHRER verschiedenen Hunden gemeldet sind, als [("Vorname Nachname", n)]. Die Hunde
    erkennt hunde_gruppieren (Kennzeichnung, sonst Rufname; Marco 16.12.2026): Dieselbe Person mit demselben Hund in
    mehreren Prüfungen zählt als ein Hund, zwei verschiedene Chips unter einem Rufnamen als zwei. Eine Gruppe
    ohne Kennzeichnung, die nicht eindeutig zu einem Hund mit Kennzeichnung passt, zählt wie bei PO2 als eigener
    Hund (Marco 16.12.2026). Übergeben werden die teilnehmenden Teilnehmer (list_teilnehmer mit
    nur_teilnehmende=True). Reiner Hinweis, nichts wird gesperrt."""
    def norm(text) -> str:
        return " ".join(unicodedata.normalize("NFC", text or "").split()).casefold()

    hund_je_meldung = {id(t): nr for nr, gruppe in enumerate(hunde_gruppieren(teilnehmer)) for t in gruppe}
    hunde: dict[tuple[str, str], set[int]] = {}
    namen: dict[tuple[str, str], str] = {}
    for t in teilnehmer:
        if hund_je_meldung.get(id(t)) is None:
            continue  # kein erkennbarer Hund: ohne Rufname und Kennzeichnung
        schluessel = (norm(t.get("nachname")), norm(t.get("vorname")))
        hunde.setdefault(schluessel, set()).add(hund_je_meldung[id(t)])
        namen.setdefault(schluessel, f"{(t.get('vorname') or '').strip()} {(t.get('nachname') or '').strip()}".strip())
    return sorted(((namen[k], len(h)) for k, h in hunde.items() if len(h) > MAX_HUNDE_JE_HUNDEFUEHRER),
                  key=lambda eintrag: eintrag[0].casefold())

def hund_schluessel(t: dict) -> tuple[str, str, str] | None:
    """Ein Hund (Hundeführer + Rufname) zum Wiedererkennen über mehrere Meldungen: ohne Groß-/Kleinschreibung,
    Leerraum und Unicode-Schreibweise; None ohne Rufname (Import, Altdaten)."""
    def norm(text) -> str:
        return " ".join(unicodedata.normalize("NFC", text or "").split()).casefold()

    if not norm(t.get("rufname_hund")):
        return None
    return norm(t.get("nachname")), norm(t.get("vorname")), norm(t.get("rufname_hund"))

#: Marco 16.12.2026: Eine Kennzeichnung zählt erst ab so vielen Ziffern; Platzhalter wie "0", "folgt" oder eine
#: kurze Tätowiernummer erkennen keinen Hund (dann entscheiden Hundeführer + Rufname).
MIN_ZIFFERN_KENNZEICHNUNG = 8

#: Beispiele für Anfänge, an denen eine Tätowiernummer erkannt wird (nach casefold). Der Import schreibt
#: "Täto ..."; von Hand getippte Schreibweisen gelten ebenso (Marco 16.12.2026). Maßgeblich ist _TAETO_MUSTER,
#: das alle diese Anfänge und weitere Formen erkennt (Funktionstest 12/2026, F4).
TAETO_PRAEFIXE = ("tätowiernummer", "tätowierung", "tätowiert", "tattoo", "tätto", "tatto", "taeto", "täto",
                  "tato")

#: Tätowiernummer am Anfang der Kennzeichnung (nach casefold): "Täto", "Tato", "Taeto", "Tätto", "Tattoo",
#: "Tätowierung", "Tätowiert", "Tätowier…" und die Abkürzungen "Tätow." und "Tät.", jeweils optional gefolgt von Satzzeichen und
#: "Nr."/"Nummer" (z. B. "Tätowiernr.", "Tätowier-Nr.", "Tattoo-Nr.", "Tät.-Nr.", "Täto-Nr.", "Tätowierungsnummer";
#: Funktionstest 12/2026, F4). "Nr" zählt nur, wenn kein Buchstabe folgt ("Täto NRW…" bleibt Teil der Nummer).
_TAETO_MUSTER = re.compile(
    r"\s*(?:t(?:ä|ae|a)tow(?:ier(?:ung|t)?|(?![a-zäöüß]))|t(?:ä|ae|a)t{1,2}o{1,2}|t(?:ä|ae)t(?![a-zäöüß]))"
    r"[\W_]*(?:s?(?:nummer|nr)(?![a-zäöüß])\.?)?"
)

def _kennzeichnung_text(chip_nr) -> str:
    return unicodedata.normalize("NFC", str(chip_nr or "")).casefold()

def chip_schluessel(t: dict) -> str | None:
    """Kennzeichnung (chip_nr) zum Vergleichen, ohne Groß-/Kleinschreibung und Unicode-Schreibweise; None, wenn
    keine erfasst ist, sie weniger als MIN_ZIFFERN_KENNZEICHNUNG Ziffern enthält oder alle Ziffern gleich sind
    (Platzhalter wie "000000000000000", Funktionstest 12/2026, F1). Bei einer Chipnummer zählen nur die Ziffern
    (Marco 16.12.2026: "Chip 276 098 ..." = "276-098-..."). Eine Tätowiernummer (beginnt mit einer Schreibweise
    nach _TAETO_MUSTER, z. B. "Täto", "Tato", "Tattoo", "Tätowier-Nr.") ergibt "täto" + Buchstaben und Ziffern
    danach und ist so nie gleich einer Chipnummer mit denselben Ziffern."""
    text = _kennzeichnung_text(t.get("chip_nr"))
    ziffern = "".join(z for z in text if z.isdigit())
    if len(ziffern) < MIN_ZIFFERN_KENNZEICHNUNG or len(set(ziffern)) == 1:
        return None
    taeto = _TAETO_MUSTER.match(text)
    if taeto:
        return "täto" + "".join(z for z in text[taeto.end():] if z.isalnum())
    return ziffern

def chip_ist_platzhalter(chip_nr: str | None) -> bool:
    """True, wenn statt einer Kennzeichnung nur ein Platzhalter eingetragen ist: ein Wort ohne Ziffern ("folgt",
    "unbekannt") oder lauter gleiche Ziffern ("0", "000000000000000"; Funktionstest 12/2026, F1). Für den Hinweis
    "Chip-Nr. fehlt" auch bei solchen Einträgen; leer ergibt False (fehlt ohnehin). Eine kurze Nummer mit
    verschiedenen Ziffern ("998877") ist kein Platzhalter (Marco 16.12.2026): Sie ist eingetragen, zählt aber
    erst ab 8 Ziffern zum Wiedererkennen (chip_schluessel); ebenso eine Tätowiernummer mit verschiedenen Ziffern."""
    text = _kennzeichnung_text(chip_nr).strip()
    if not text or chip_schluessel({"chip_nr": text}) is not None:
        return False
    return len({z for z in text if z.isdigit()}) <= 1

def chip_ziffern_falsch(chip_nr: str | None) -> int:
    """Zahl der Ziffern, wenn die Kennzeichnung nur aus Ziffern besteht, aber nicht aus 15 (Marco 24.12.2026, Frage
    71: Hinweis auf einen Tippfehler, keine Sperre), sonst 0. Leer- und Trennzeichen zählen nicht mit. Buchstaben
    (Tätowiernummer) und Platzhalter wie "0" lösen nichts aus."""
    zeichen = [z for z in _kennzeichnung_text(chip_nr) if z.isalnum()]
    if len(zeichen) in (0, 15) or not all(z.isdigit() for z in zeichen) or chip_ist_platzhalter(chip_nr):
        return 0
    return len(zeichen)

def chip_fehlt(t: dict) -> bool:
    """Keine Chip-Nr. eingetragen oder nur ein Platzhalter. Eine Regel für die Zahl im Überblick und den Filter
    „Chip-Nr. fehlt“ der Teilnehmerliste."""
    return not str(t.get("chip_nr") or "").strip() or chip_ist_platzhalter(t["chip_nr"])

def _hund_merkmale(t: dict) -> tuple[str | None, tuple[str, str, str] | None]:
    return chip_schluessel(t), hund_schluessel(t)

def _hundefuehrer_schluessel(t: dict) -> tuple[str, str] | None:
    """Hundeführer (Nachname, Vorname) zum Vergleichen, ohne Groß-/Kleinschreibung, Leerraum und
    Unicode-Schreibweise wie hund_schluessel; None ohne Nachname (nie gleich)."""
    def norm(text) -> str:
        return " ".join(unicodedata.normalize("NFC", text or "").split()).casefold()

    nachname = norm(t.get("nachname"))
    return (nachname, norm(t.get("vorname"))) if nachname else None

def anders_gefuehrt(t: dict, meldungen: list[dict]) -> list[dict]:
    """Die Meldungen aus `meldungen` mit derselben Kennzeichnung wie `t` (chip_schluessel, keine Platzhalter), aber
    einem anderen Hundeführer - ohne „keine Teilnahme“. Fehlt auf einer Seite der Nachname, ist die Person nicht
    erkennbar: dann kein Treffer."""
    chip, person = chip_schluessel(t), _hundefuehrer_schluessel(t)
    if chip is None or person is None:
        return []
    return [m for m in meldungen if not m.get("keine_teilnahme") and chip_schluessel(m) == chip
            and _hundefuehrer_schluessel(m) not in (None, person)]

def hunde_mit_mehreren_hundefuehrern(teilnehmer: list[dict]) -> list[list[dict]]:
    """Neue PO 6.1 (Marco 23.12.2026): „Ein Hund darf an einem Prüfungstag nur von einem Hundeführer vorgeführt
    werden.“ Liefert je Hund (gleiche Kennzeichnung wie in anders_gefuehrt), der bei mehreren Hundeführern gemeldet
    ist, alle seine Meldungen. Übergeben werden die teilnehmenden Teilnehmer; nur ein Hinweis, keine Sperre."""
    je_chip: dict[str, list[dict]] = {}
    for t in teilnehmer:
        chip = chip_schluessel(t)
        if chip is not None and _hundefuehrer_schluessel(t) is not None:
            je_chip.setdefault(chip, []).append(t)
    return [gruppe for gruppe in je_chip.values() if len({_hundefuehrer_schluessel(t) for t in gruppe}) > 1]

def hund_und_hundefuehrer_text(meldungen: list[dict]) -> str:
    """„Rex (Anna Muster, Ben Beispiel)“ zu den Meldungen eines Hundes; ohne Rufname „Hund ohne Rufname (…)“."""
    rufname = next((" ".join(t["rufname_hund"].split()) for t in meldungen if (t.get("rufname_hund") or "").strip()),
                   "Hund ohne Rufname")
    namen: dict = {}
    for t in meldungen:
        namen.setdefault(_hundefuehrer_schluessel(t),
                         f"{(t.get('vorname') or '').strip()} {(t.get('nachname') or '').strip()}".strip())
    return f"{rufname} ({', '.join(namen.values())})"

def _gleiche_merkmale(a: tuple, b: tuple) -> bool:
    (chip_a, name_a), (chip_b, name_b) = a, b
    if chip_a and chip_b:
        return chip_a == chip_b
    return name_a is not None and name_a == name_b

def gleicher_hund(a: dict, b: dict) -> bool:
    """Sind zwei Meldungen derselbe Hund (PO2, PO3, Zeitplan; Marco 15.12.2026)? Ist bei beiden eine
    Kennzeichnung erfasst, entscheidet sie allein (gleich = derselbe Hund, auch bei anderer Schreibweise oder
    fehlendem Rufname; verschieden = verschiedene Hunde). Sonst wie bisher Hundeführer + Rufname
    (hund_schluessel). Nicht transitiv: Meldung ohne Chip passt zu zwei Meldungen mit verschiedenem Chip."""
    return _gleiche_merkmale(_hund_merkmale(a), _hund_merkmale(b))

def hunde_gruppieren(teilnehmer: list[dict]) -> list[list[dict]]:
    """Fasst Meldungen zu Hunden zusammen (gleicher_hund), in der Reihenfolge der ersten Meldung. Meldungen mit
    Kennzeichnung bilden je Kennzeichnung einen Hund. Eine Meldung ohne Kennzeichnung kommt zu dem Hund mit
    Kennzeichnung, zu dem Hundeführer + Rufname passen; passen sie zu keinem oder zu mehreren (verschiedene
    Chips, nicht eindeutig), bildet sie mit den übrigen solchen Meldungen gleichen Namens einen eigenen Hund.
    Meldungen ohne Kennzeichnung und ohne Rufname fehlen (nicht zuzuordnen)."""
    gruppen: list[list[dict]] = []
    je_chip: dict[str, int] = {}
    chips_je_name: dict[tuple[str, str, str], set[int]] = {}
    for t in teilnehmer:
        chip, name = _hund_merkmale(t)
        if chip:
            if chip not in je_chip:
                je_chip[chip] = len(gruppen)
                gruppen.append([])
            gruppen[je_chip[chip]].append(t)
            if name is not None:
                chips_je_name.setdefault(name, set()).add(je_chip[chip])
    ohne_chip: dict[tuple[str, str, str], int] = {}
    for t in teilnehmer:
        chip, name = _hund_merkmale(t)
        if chip or name is None:
            continue
        passende = chips_je_name.get(name, set())
        if len(passende) == 1:
            gruppen[next(iter(passende))].append(t)
            continue
        if name not in ohne_chip:
            ohne_chip[name] = len(gruppen)
            gruppen.append([])
        gruppen[ohne_chip[name]].append(t)
    reihenfolge = {id(t): i for i, t in enumerate(teilnehmer)}
    for gruppe in gruppen:
        gruppe.sort(key=lambda t: reihenfolge[id(t)])
    return sorted(gruppen, key=lambda g: reihenfolge[id(g[0])])

def hunde_anzahl(meldungen: list[dict], gruppen: list[list[dict]]) -> int:
    """Wie viele Hunde in `meldungen` vorkommen. `gruppen` ist hunde_gruppieren über alle Meldungen, aus denen
    `meldungen` (dieselben Datensätze) stammt: Erst die übrigen Starts zeigen, wer derselbe Hund ist. Eine
    Meldung, die sich keinem Hund zuordnen lässt, zählt als eigener."""
    offen = {id(t) for t in meldungen}
    hunde = 0
    for gruppe in gruppen:
        dabei = offen & {id(t) for t in gruppe}
        hunde += bool(dabei)
        offen -= dabei
    return hunde + len(offen)

#: PO2 (neue PO 6.1, Marco 15.12.2026): je Hund höchstens zwei Meldungen in Einzeldisziplinen.
MAX_ED_JE_HUND_2027 = 2

def _meldungen_unzulaessig(meldungen: list[dict], neue_po: bool) -> bool:
    """Sind diese Meldungen eines Hundes zu viele? Alte PO (Marco 28.11.2026): mehr als eine Prüfung. Neue PO
    (6.1, Marco 15.12.2026): erlaubt sind ein Dreikampf ODER bis zu zwei verschiedene Einzeldisziplinen, keine
    Mischung."""
    if not neue_po:
        return len(meldungen) > 1
    if any(m.get("art") == "DK" for m in meldungen):
        return len(meldungen) > 1
    disziplinen = [m.get("disziplin") for m in meldungen]
    return len(disziplinen) > MAX_ED_JE_HUND_2027 or len(set(disziplinen)) < len(disziplinen)

def hunde_in_mehreren_pruefungen(teilnehmer: list[dict], neue_po: bool = False) -> list[tuple[str, str, int]]:
    """Hunde (hunde_gruppieren: Kennzeichnung, sonst Hundeführer + Rufname), die öfter gemeldet sind als erlaubt,
    als [("Rufname", "Vorname Nachname", n)] mit Rufname und Hundeführer der ersten Meldung mit Rufname (Marco
    16.12.2026: bei gleichem Chip kann der Rufname einer Meldung fehlen), sonst der ersten Meldung. Alte PO (Marco
    28.11.2026): Ein Team startet an einem Prüfungstag nur in einer Prüfung (ein Dreikampf zählt als eine Prüfung,
    jede ED-Disziplin als eigene). Neue PO (`neue_po`, 6.1, Marco 15.12.2026): ein Dreikampf oder bis zu zwei
    verschiedene Einzeldisziplinen, keine Mischung. Übergeben werden die teilnehmenden Teilnehmer; jeder Eintrag
    ist eine Meldung für eine Prüfung."""
    ergebnis = []
    for meldungen in hunde_gruppieren(teilnehmer):
        if not _meldungen_unzulaessig(meldungen, neue_po):
            continue
        erste = next((m for m in meldungen if (m.get("rufname_hund") or "").strip()), meldungen[0])
        ergebnis.append((" ".join((erste.get("rufname_hund") or "").split()),
                         f"{(erste.get('vorname') or '').strip()} {(erste.get('nachname') or '').strip()}".strip(),
                         len(meldungen)))
    return sorted(ergebnis, key=lambda eintrag: (eintrag[1].casefold(), eintrag[0].casefold()))

def hunde_hinweis(teilnehmer: list[dict], neue_po: bool = False) -> str | None:
    """Hinweistext zu hundefuehrer_mit_zu_vielen_hunden, hunde_in_mehreren_pruefungen und (nur ab der neuen PO)
    hunde_mit_mehreren_hundefuehrern für die Teilnehmerliste (R14, Marco 28.11.2026; PO2 ab neuer PO), sonst None.
    Nur ein Hinweis, nichts wird gesperrt."""
    sätze = []
    zu_viele = hundefuehrer_mit_zu_vielen_hunden(teilnehmer)
    if zu_viele:
        sätze.append(f"Nach der Prüfungsordnung darf ein Hundeführer höchstens {MAX_HUNDE_JE_HUNDEFUEHRER} Hunde je "
                     "Prüfung führen. Mehr gemeldet: " + ", ".join(f"{name} ({n} Hunde)" for name, n in zu_viele) + ".")
    mehrfach = hunde_in_mehreren_pruefungen(teilnehmer, neue_po)
    if mehrfach and neue_po:
        sätze.append("Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine "
                     "Mischung. Anders gemeldet: "
                     + ", ".join(f"{hund} ({fuehrer}, {n} Meldungen)" for hund, fuehrer, n in mehrfach) + ".")
    elif mehrfach:
        # „Meldungen“ statt „Prüfungen“: auch zweimal dieselbe Prüfung zählt hier (Funktionstest 16.12.2026).
        sätze.append("Jeder Hund startet nur in einer Prüfung. In mehreren gemeldet: "
                     + ", ".join(f"{hund} ({fuehrer}, {n} Meldungen)" for hund, fuehrer, n in mehrfach) + ".")
    if neue_po and (mehrere := hunde_mit_mehreren_hundefuehrern(teilnehmer)):
        sätze.append("Ein Hund darf an einem Prüfungstag nur von einem Hundeführer vorgeführt werden. Mit mehreren "
                     "gemeldet: " + ", ".join(hund_und_hundefuehrer_text(gruppe) for gruppe in mehrere) + ".")
    return "Hinweis: " + " ".join(sätze) if sätze else None

@_mit_rollback
def setze_keine_teilnahme(conn: sqlite3.Connection, teilnehmer_id: int, keine_teilnahme: bool) -> None:
    """Markiert einen Teilnehmer als nicht erschienen bzw. nimmt die Markierung zurück
    (Nutzerwunsch 02.10.2026). Bereits erfasste Ergebnisse bleiben bewusst unangetastet:
    sie werden nur nicht mehr gewertet und sind nach dem Zurücknehmen wieder wirksam."""
    _vorhandener_teilnehmer(conn, teilnehmer_id)
    conn.execute(
        "UPDATE teilnehmer SET keine_teilnahme = ? WHERE id = ?", (int(keine_teilnahme), teilnehmer_id)
    )
    conn.commit()

@_mit_rollback
def delete_teilnehmer(conn: sqlite3.Connection, teilnehmer_id: int) -> None:
    heil = _web_tabellen_heil(conn)  # vor dem ersten Schreiben, siehe web_beleg.tabelle_heil
    geloescht_merken(conn, teilnehmer_id, heil.get(TABELLE))
    conn.execute("DELETE FROM teilnehmer WHERE id = ?", (teilnehmer_id,))
    _web_abgleich_vergessen(conn, teilnehmer_id, heil)
    conn.commit()

def _web_bericht_brauchbar(conn) -> bool:
    return not isinstance(conn, _PostgresConnection) and {"id", "teilnehmer_id", "zeilen"} == {
        z[1] for z in conn.execute("PRAGMA table_info(web_bericht)").fetchall()}


def _web_berichte(conn, teilnehmer_id: int) -> list[str]:
    """Noch nicht gezeigte Berichte über diesen Teilnehmer (db_web_basis.bericht_merken), unverändert; ohne, wenn die Tabelle beschädigt ist."""
    try:
        return [z[0] for z in conn.execute("SELECT zeilen FROM web_bericht WHERE teilnehmer_id = ? ORDER BY id", (teilnehmer_id,)).fetchall()
                ] if _web_bericht_brauchbar(conn) else []
    except sqlite3.Error:
        return []


def _web_tabellen_heil(conn) -> dict[str, bool | None]:
    """web_beleg.tabelle_heil für alles, was beim Löschen und Zurückholen eines Teilnehmers angefasst wird."""
    return {} if isinstance(conn, _PostgresConnection) else {t: tabelle_heil(conn, t) for t in (
        TABELLE, TABELLE_STARTER, "web_basis", "web_bericht", "web_bericht_letzter", "web_upload")}


def _web_abgleich_vergessen(conn, teilnehmer_id: int, heil: dict[str, bool | None]) -> None:
    """Entfernt den Teilnehmer aus den Tabellen für den Abgleich mit dem Web (db_web_basis), ohne Commit. `heil`: _web_tabellen_heil, vor dem
    ersten Schreiben gefragt. Eine Tabelle, die niemand mehr lesen kann, bleibt in Ruhe: Das Löschen und „Rückgängig“ gehen trotzdem."""
    if isinstance(conn, _PostgresConnection):
        return

    def _spalten(tabelle: str) -> set[str]:
        return {z[1] for z in conn.execute(f"PRAGMA table_info({tabelle})").fetchall()} if heil[tabelle] is not False else set()

    starter_vergessen(conn, teilnehmer_id, heil[TABELLE_STARTER])
    # Was nicht so aussieht wie vom Programm angelegt, liest es auch nicht.
    if {"teilnehmer_id", "paar", "werte"} <= _spalten("web_basis") and heil["web_basis"] is None:
        # Der Index ist beschädigt: am Index vorbei leeren. Bliebe die Zeile, gälte nach „Rückgängig“ als bekannt, was in der Datei fehlt.
        conn.execute("UPDATE web_basis SET teilnehmer_id = 0, paar = NULL, werte = '{}' WHERE +teilnehmer_id = ?", (teilnehmer_id,))
    elif {"teilnehmer_id"} <= _spalten("web_basis"):
        conn.execute("DELETE FROM web_basis WHERE teilnehmer_id = ?", (teilnehmer_id,))
    if {"teilnehmer_id"} <= _spalten("web_bericht"):
        conn.execute("DELETE FROM web_bericht WHERE teilnehmer_id = ?", (teilnehmer_id,))
    if {"id", "teilnehmer_id", "zeilen"} <= _spalten("web_bericht_letzter"):
        conn.execute("DELETE FROM web_bericht_letzter WHERE teilnehmer_id = ?", (teilnehmer_id,))
        # Unter 0 kann sein Name auch stehen: Es bleibt nur, wann der Bericht zu sehen war, und auch das nur zu einem Bericht.
        rest = conn.execute("SELECT 1 FROM web_bericht_letzter WHERE teilnehmer_id <> 0 LIMIT 1").fetchone()
        for nummer, zeilen in conn.execute("SELECT id, zeilen FROM web_bericht_letzter WHERE teilnehmer_id = 0").fetchall():
            try:
                zeit = json.loads(zeilen).get("zeit")
            except (AttributeError, TypeError, ValueError, RecursionError):
                zeit = None
            if rest and zeit:
                conn.execute("UPDATE web_bericht_letzter SET zeilen = ? WHERE id = ?", (json.dumps({"zeit": zeit}), nummer))
            else:
                conn.execute("DELETE FROM web_bericht_letzter WHERE id = ?", (nummer,))
    if {"id", "stand"} <= _spalten("web_upload"):
        for nummer, stand in conn.execute("SELECT id, stand FROM web_upload").fetchall():
            try:
                bleibt = [eintrag for eintrag in json.loads(stand) if eintrag[0] != teilnehmer_id]
            except (IndexError, KeyError, TypeError, ValueError, RecursionError):  # beschädigt, niemand kann sie noch lesen
                conn.execute("DELETE FROM web_upload WHERE id = ?", (nummer,))
                continue
            conn.execute("UPDATE web_upload SET stand = ? WHERE id = ?", (json.dumps(bleibt), nummer))

# --- CSV-Import (Meldeformular) ---------------------------------------------
#
# --- Datumsfelder (Codeprüfung 22.09., M5) -----------------------------------------------
#
# Alle Datumsfelder (Veranstaltungsdatum, Geburtsdatum, Wurftag, Tollwutimpfung) werden
# intern IMMER als JJJJ-MM-TT gespeichert - darauf bauen ist_jugendlicher(), der
# Impfpass-Vergleich im PDF und die Dateinamen auf. Eingegeben werden dürfen aber auch
# deutsche Schreibweisen (TT.MM.JJJJ, auch ohne führende Nullen); vorher landete z. B.
# "27.09.2026" unverändert in der Datenbank und ließ Jugendlichen-Statistik und
# Impf-Hervorhebung still falsch rechnen.
_DATUM_ISO_MUSTER = re.compile(r"(\d{4})-(\d{2})-(\d{2})")

_DATUM_DEUTSCH_MUSTER = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4})")

def lies_datum(text: str | None) -> datetime.date | None:
    """Liest ein Datum in JJJJ-MM-TT oder TT.MM.JJJJ. None bei leerem Wert; ValueError bei
    einem nicht lesbaren oder ungültigen Datum (z. B. 31.02.2026)."""
    wert = (text or "").strip()
    if not wert:
        return None
    iso = _DATUM_ISO_MUSTER.fullmatch(wert)
    deutsch = _DATUM_DEUTSCH_MUSTER.fullmatch(wert)
    if iso:
        jahr, monat, tag = iso.groups()
    elif deutsch:
        tag, monat, jahr = deutsch.groups()
    else:
        # UX-Test 02.10.2026, U14: mit Beispiel statt nur Formatkürzeln.
        raise ValueError(
            f"„{kurzer_text(wert)}“ ist kein gültiges Datum – bitte z. B. 14.11.2026 eingeben (TT.MM.JJJJ)")
    try:
        return datetime.date(int(jahr), int(monat), int(tag))
    except ValueError:
        raise ValueError(f"„{wert}“ ist kein gültiges Datum – diesen Tag gibt es nicht") from None

#: R10 (PO 01.07.2022, II.1.1, Marco 28.11.2026): Hunde müssen am Prüfungstag mindestens so viele Monate alt sein.
MINDESTALTER_HUND_MONATE = 15

def hund_alter_in_monaten(wurftag: str | None, stichtag: str | None) -> int | None:
    """Volle Monate zwischen Wurftag und Stichtag (Prüfungsdatum). None, wenn eines der Daten fehlt oder
    nicht lesbar ist; negativ, wenn der Wurftag nach dem Stichtag liegt (dann greift die Zukunftsprüfung).
    Streng gerechnet: Ein Wurftag am 29. bis 31. gilt in kürzeren Monaten erst am Monatsersten als voller Monat
    (die Prüfungsordnung nennt keine Rechenregel; die Rückfrage kommt dann höchstens einige Tage zu früh)."""
    # Der Stichtag ist das Prüfungsdatum, auch in den Altformen (lies_pruefungsdatum, Funktionstest 12/2026, N1).
    geboren, tag = datum_oder_none(wurftag), lies_pruefungsdatum(stichtag)
    if geboren is None or tag is None:
        return None
    return (tag.year - geboren.year) * 12 + tag.month - geboren.month - (1 if tag.day < geboren.day else 0)

def normalisiere_datum(text: str | None) -> str | None:
    """Wandelt eine Datumseingabe (siehe lies_datum) in die Speicherform JJJJ-MM-TT um.
    None bei leerem Wert, ValueError bei ungültigem Datum."""
    datum = lies_datum(text)
    return datum.isoformat() if datum else None

def datum_anzeige(gespeichert: str | None) -> str:
    """Speicherform JJJJ-MM-TT -> TT.MM.JJJJ für Eingabefelder/Anzeige. Ein nicht lesbarer
    Altbestand wird unverändert angezeigt (damit er korrigiert werden kann, statt zu
    verschwinden)."""
    try:
        datum = lies_datum(gespeichert)
    except ValueError:
        return gespeichert or ""
    return f"{datum.day:02d}.{datum.month:02d}.{datum.year:04d}" if datum else ""

def datum_oder_none(text: str | None) -> datetime.date | None:
    """Wie lies_datum(), aber tolerant: None statt ValueError - für Auswertungen, die bei
    einem nicht lesbaren Altbestand nicht abbrechen dürfen."""
    try:
        return lies_datum(text)
    except ValueError:
        return None

#: Altformen des Veranstaltungsdatums: Versionen bis 1.0.28 speicherten es wie eingetippt (Funktionstest 12/2026,
#: N1), z. B. "2027-1-1", "2027/01/01", "2027-01-01T00:00" oder "01.01.27".
_ALT_DATUM_ISO_MUSTER = re.compile(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ]\d{1,2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?")
_ALT_DATUM_DEUTSCH_MUSTER = re.compile(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{2}|\d{4})")

def lies_pruefungsdatum(text: str | None) -> datetime.date | None:
    """Liest das gespeicherte Veranstaltungsdatum tolerant: alles, was lies_datum versteht, dazu die Altformen
    aus Versionen bis 1.0.28 (_ALT_DATUM_ISO_MUSTER, _ALT_DATUM_DEUTSCH_MUSTER; zweistellige Jahre als 20xx).
    None bei leerem, unlesbarem oder ungültigem Datum. Nur für das Prüfungsdatum gedacht: Bei Geburtsdaten
    wäre "01.01.85" als 2085 falsch."""
    wert = (text or "").strip()
    datum = datum_oder_none(wert)
    if datum is not None or not wert:
        return datum
    iso = _ALT_DATUM_ISO_MUSTER.fullmatch(wert)
    deutsch = _ALT_DATUM_DEUTSCH_MUSTER.fullmatch(wert)
    if iso:
        jahr, monat, tag = (int(teil) for teil in iso.groups())
    elif deutsch:
        tag, monat, jahr = (int(teil) for teil in deutsch.groups())
        if len(deutsch.group(3)) == 2:
            jahr += 2000
    else:
        return None
    try:
        return datetime.date(jahr, monat, tag)
    except ValueError:
        return None

# --- Überschneidungen (UX-Test 02.10.2026, U2) -----------------------------------------
# Marco: ein Team darf nie gleichzeitig an zwei Stellen eingeplant sein; zwischen zwei
# Starts desselben Teams (z. B. DK-Disziplinen) gilt ein einstellbarer Mindestabstand.
STANDARD_MINDESTABSTAND = 10
#: Mehr lässt das Feld im Zeitplan nicht zu; andere Werte stammen aus einer beschädigten Datei.
GROESSTER_MINDESTABSTAND = 240

def dk_mindestabstand(veranstaltung: dict | None) -> int:
    """Mindestabstand in Minuten zwischen zwei Starts desselben Teams (Standard 10)."""
    abstand = _gespeicherter_mindestabstand(veranstaltung)
    return STANDARD_MINDESTABSTAND if abstand is None else abstand

def _gespeicherter_mindestabstand(veranstaltung: dict | None) -> int | None:
    """Der gespeicherte Mindestabstand; None ohne Angabe und bei einem unlesbaren oder unmöglichen Wert."""
    try:
        abstand = int((veranstaltung or {}).get("dk_mindestabstand"))
    except (OverflowError, TypeError, ValueError):
        return None
    return abstand if 0 <= abstand <= GROESSTER_MINDESTABSTAND else None

def mindestabstand_unlesbar(veranstaltung: dict | None) -> bool:
    """Steht etwas in der Datei, mit dem sich nicht rechnen lässt? Dann gilt der Standard."""
    roh = (veranstaltung or {}).get("dk_mindestabstand")
    return roh is not None and str(roh).strip() != "" and _gespeicherter_mindestabstand(veranstaltung) is None

#: Standard-Prüfungsdauer je Teilnehmer, solange der Termin keine eigene hat; mehr als GROESSTE lässt das Feld im
#: Zeitplan nicht zu.
STANDARD_PRUEFUNGSDAUER = 10
GROESSTE_PRUEFUNGSDAUER = 240

def _gespeicherte_standard_dauer(veranstaltung: dict | None) -> int | None:
    try:
        dauer = int((veranstaltung or {}).get("zeitplan_standard_dauer"))
    except (OverflowError, TypeError, ValueError):
        return None
    return dauer if 1 <= dauer <= GROESSTE_PRUEFUNGSDAUER else None

def zeitplan_standard_dauer(veranstaltung: dict | None) -> int:
    """Standard-Prüfungsdauer des Termins in Minuten (Marco 24.12.2026); 10 ohne Angabe (alte Dateien) und bei einem
    unlesbaren oder unmöglichen Wert."""
    dauer = _gespeicherte_standard_dauer(veranstaltung)
    return STANDARD_PRUEFUNGSDAUER if dauer is None else dauer

def speichere_standard_dauer(conn: sqlite3.Connection, dauer: str | None, commit: bool = True) -> None:
    """Eigene Anweisung statt eines Felds in set_veranstaltung (wie speichere_ausdrucke): So lässt jeder
    andere Schreiber der Veranstaltungsdaten den Wert stehen, auch ältere Programmversionen."""
    conn.execute("UPDATE veranstaltung SET zeitplan_standard_dauer = ? WHERE id = 1", (dauer,))
    if commit:
        conn.commit()

def zeitplan_disziplin_einzeln(veranstaltung: dict | None) -> bool:
    """Soll „Automatisch verteilen“ dieselbe Disziplin nie gleichzeitig zu zwei Richtern legen (Marco 25.12.2026)?
    Nein ohne Angabe (alte Dateien) und bei einem unlesbaren Wert."""
    return str((veranstaltung or {}).get("zeitplan_disziplin_einzeln") or "").strip() == "1"

def speichere_disziplin_einzeln(conn: sqlite3.Connection, an: bool, commit: bool = True) -> None:
    """Eigene Anweisung wie speichere_standard_dauer."""
    conn.execute("UPDATE veranstaltung SET zeitplan_disziplin_einzeln = ? WHERE id = 1", ("1" if an else None,))
    if commit:
        conn.commit()

def standard_dauer_unlesbar(veranstaltung: dict | None) -> bool:
    """Wie mindestabstand_unlesbar."""
    roh = (veranstaltung or {}).get("zeitplan_standard_dauer")
    return roh is not None and str(roh).strip() != "" and _gespeicherte_standard_dauer(veranstaltung) is None
