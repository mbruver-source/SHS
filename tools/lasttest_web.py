"""Lasttest der Web-Version: mehrere Richter gleichzeitig, danach Abgleich mit der Datenbank.

    python tools/lasttest_web.py                          # 60 Starts, 5 Richter, 60 s, neue PO, SQLite
    python tools/lasttest_web.py --po alt --dauer 120
    python tools/lasttest_web.py --starts 1000 --richter 8
    python tools/lasttest_web.py --repo C:\\temp\\alter_stand   # anderen Programmstand messen
    python tools/lasttest_web.py --postgres               # braucht SHS_TEST_POSTGRES_DSN (nur dieser Rechner)

Ablauf: Ein eigener Prozess lädt app_web.py aus --repo, legt eine Wegwerf-Datenbank mit zwei erfundenen
Terminen und Richter-Konten an und bedient sie mit waitress auf 127.0.0.1 (freier Port). Die Richter melden sich
an, wählen den Termin und tragen über Einzelseite, Bewertungsbogen und Ergebnistabelle Punkte, Notizen,
Disqualifikationen und Abbrüche ein. Dazwischen gibt es „Treffen“: Alle laden dieselben Starts und speichern im
selben Moment. Formulare, Feldnamen und Auswahlwerte stammen immer aus der geladenen Seite.

Geprüft wird: Jede als gespeichert bestätigte Eingabe steht am Ende in der Datenbank, wurde von jemandem
geändert, der sie beim Laden schon sah, oder der Richter bekam eine Konfliktmeldung. Jeder Punktwert und jede
Notiz kommt je Feld nur einmal vor; vom Endstand führt deshalb eine eindeutige Kette „was stand beim Laden da?“
zurück zum Anfang. Eine bestätigte Eingabe außerhalb der Kette wurde still überschrieben:
- von einem gleichzeitig laufenden Speichern: bekanntes Zeitfenster (B19 in OFFEN.md), getrennt gezählt;
- sonst: Verlust, seit dem 24.12.2026 auch von der Einzelseite (C7: Sie meldet fremde Änderungen als Konflikt).
Eine Disqualifikation der neuen PO ändert weitere Starts derselben Person; beim Status genügt deshalb jede spätere
Statusänderung dieser Person als Erklärung (gröber als bei Punkten und Notizen).

Exit-Code: 0 in Ordnung (B19 wird nur genannt), 1 bei Verlusten, Fehlerseiten, Zeitüberschreitungen oder
wenn gar nichts gespeichert wurde, 2 wenn der Lauf nicht zustande kam.

Schutz: Es gibt keine Möglichkeit, eine Adresse anzugeben; Weiterleitungen und Formulare zu einer anderen Adresse
brechen den Schritt ab. PostgreSQL nur mit --postgres und nur, wenn der Host in der DSN ausdrücklich dieser Rechner
ist; benutzt wird immer eine eigene, neu angelegte Datenbank (Recht CREATEDB nötig), die am Ende gelöscht wird.

Abweichungen vom echten Betrieb: kein HTTPS-Proxy (Caddy) davor, kein Container, Client auf demselben Rechner. Bei
SQLite ist die PostgreSQL-Schicht ersetzt (je Anfrage eigene Verbindungen, WAL): Schreibende warten auf die ganze
Datei statt auf Zeilen, `ergebnisse_sperren` ist nachgebildet, Verbindungsaufbau und Abfragen kosten weniger. Für
Aussagen zu Sperren und Antwortzeiten im Betrieb deshalb --postgres nehmen. Die Richter laufen in einem Thread
(asyncio); ist dessen Anteil an der Rechenzeit hoch, sind die Antwortzeiten zu lang gemessen.
Nur ein Entwickler-Werkzeug - gehört nicht zum Programm und wird nicht mit ausgeliefert.
"""
from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import math
import os
import random
import re
import secrets
import shutil
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urljoin, urlsplit

ADRESSE = "127.0.0.1"
VEREIN = "Lasttest Musterverein"
NEBENVEREIN = "Lasttest Nebentermin"
DATUM = {"alt": "2026-12-12", "neu": "2027-03-13"}
STARTFRIST = 180  # Sekunden, bis der Server bereit sein muss (1000 Starts anlegen)

EINZELSEITE, BOGEN, TABELLE = "Einzelseite", "Bewertungsbogen", "Ergebnistabelle"
BESTAETIGT, KONFLIKT, ABGELEHNT, UNKLAR = "bestätigt", "Konflikt gemeldet", "nicht gespeichert (gemeldet)", "unklar"


# --- Server-Prozess ---------------------------------------------------------------------------------------
#
# Läuft als eigener Prozess (interner Aufruf mit --als-server). Nur er lädt Programmcode aus --repo.

class _SqliteVerbindung:
    """Verbindung EINER Anfrage: „public“ (Konten, Terminliste) und je Termin eine SQLite-Datei; der „search_path“
    wählt die Datei. Jede Anfrage öffnet eigene Verbindungen, damit Transaktionen getrennt bleiben."""

    def __init__(self, ordner: Path):
        self._ordner = ordner
        self._offen: dict[str, sqlite3.Connection] = {}
        self.aktuell = self.waehle("public")

    def waehle(self, schema: str) -> sqlite3.Connection:
        if schema not in self._offen:
            datei = self._ordner / f"{schema}.sqlite"
            if not datei.exists():
                raise LookupError(f"Schema {schema} gibt es nicht.")
            conn = sqlite3.connect(datei, timeout=60)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            self._offen[schema] = conn
        self.aktuell = self._offen[schema]
        return self.aktuell

    def __getattr__(self, name):
        return getattr(self.aktuell, name)

    def close(self):
        for conn in self._offen.values():
            conn.close()


def _sqlite_einsetzen(db, ordner: Path) -> None:
    """Ersetzt in allen Datenschicht-Modulen die Funktionen, die nur PostgreSQL kann."""
    with contextlib.closing(sqlite3.connect(ordner / "public.sqlite")) as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute(db._WEB_BENUTZER_SCHEMA.replace("public.web_benutzer", "web_benutzer"))
        conn.execute(db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER)
        conn.execute("CREATE TABLE termin_registry (id INTEGER PRIMARY KEY, schema_name TEXT, erstellt_am TEXT)")
        conn.commit()

    def suchpfad(conn, schema):
        conn.waehle(schema)

    def erstelle_termin(conn, _upload_kennung=None):
        public = conn.waehle("public")
        nummer = public.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM termin_registry").fetchone()[0]
        schema, jetzt = f"termin_{nummer}", "2026-12-01T00:00:00+00:00"
        with contextlib.closing(db.init_db(str(ordner / f"{schema}.sqlite"))) as neu:
            for name in ("_WEB_AENDERUNGEN_SCHEMA", "_WEB_BESTAETIGUNGEN_SCHEMA"):  # ältere Stände: nur teilweise
                if getattr(db, name, None):
                    neu.execute(getattr(db, name))
            neu.commit()
            neu.execute("PRAGMA journal_mode = WAL")
        public.execute("INSERT INTO termin_registry VALUES (?, ?, ?)", (nummer, schema, jetzt))
        public.commit()
        return db.TerminInfoPostgres(id=nummer, schema_name=schema, verein=None, ort=None, datum=None,
                                     anzahl_teilnehmer=0, erstellt_am=jetzt)

    def oeffne_termin(conn, schema):
        termin = conn.waehle(schema)
        for tabelle in ("veranstaltung", "teilnehmer", "ergebnisse", "zeitplan"):  # wie das Original je Anfrage
            migriere = getattr(db, f"_migriere_{tabelle}_spalten", None)
            if migriere:
                migriere(termin)

    def liste_termine(conn):
        termine = []
        for z in conn.waehle("public").execute("SELECT * FROM termin_registry ORDER BY id").fetchall():
            termin = conn.waehle(z["schema_name"])
            v = termin.execute("SELECT * FROM veranstaltung WHERE id = 1").fetchone()
            anzahl = termin.execute(
                "SELECT COUNT(*) FROM teilnehmer WHERE COALESCE(keine_teilnahme, 0) = 0").fetchone()[0]
            termine.append(db.TerminInfoPostgres(
                id=z["id"], schema_name=z["schema_name"], verein=v["verein"] if v else None,
                ort=v["ort"] if v else None, datum=v["datum"] if v else None, anzahl_teilnehmer=anzahl,
                erstellt_am=z["erstellt_am"]))
        conn.waehle("public")
        return sorted(termine, key=lambda t: (t.datum or "", t.id), reverse=True)

    def ergebnisse_sperren(conn):
        # Nächste Entsprechung zu SELECT … FOR UPDATE: Schreibsperre vor dem Lesen, bis zum Commit.
        if not conn.in_transaction:
            conn.execute("BEGIN IMMEDIATE")

    ersatz = {
        "verbinde_postgres_server": lambda dsn, password=None: _SqliteVerbindung(ordner),
        "_setze_termin_suchpfad": suchpfad, "erstelle_termin_postgres": erstelle_termin,
        "oeffne_termin_postgres": oeffne_termin, "liste_termine_postgres": liste_termine,
        "ergebnisse_sperren": ergebnisse_sperren,
    }
    for name, modul in list(sys.modules.items()):
        if name == "db" or name.startswith("db_"):
            for funktion, neu in ersatz.items():
                if hasattr(modul, funktion):
                    setattr(modul, funktion, neu)


def _termin_anlegen(db, server_conn, pfad: Path, verein: str, datum: str, starts: int) -> str:
    """Legt eine Termin-Datei mit erfundenen Starts an und veröffentlicht sie wie das Programm. Muster je fünf
    Starts: eine Person mit drei Starts und zwei Hunden (für Disqualifikationen mit Folgen), zwei Dreikämpfe."""
    truemmer, flaeche, behaeltnis = db.ALLE_DISZIPLINEN
    with contextlib.closing(db.init_db(str(pfad))) as conn:
        db.set_veranstaltung(conn, verein=verein, datum=datum, ort="Musterstadt")
        hoechste = getattr(db, "HOECHSTE_STARTNUMMER", 999)
        for i in range(starts):
            block, platz = divmod(i, 5)
            person, hund, art, stufe, disziplin = (
                ("A", "Rex", "ED", 1, truemmer), ("A", "Rex", "ED", 1 + block % 3, flaeche),
                ("A", "Luna", "ED", 1 + block % 3, behaeltnis), ("B", "Bello", "DK", 1 + block % 3, None),
                ("C", "Asta", "DK", 1 + (block + 1) % 3, None))[platz]
            tid = db.add_teilnehmer(conn, db.NeuerTeilnehmer(
                nachname=f"Muster{block:03d}", vorname=f"Person {person}", rufname_hund=f"{hund}{block:03d}", art=art,
                stufe=stufe, disziplin=disziplin, startnummer=i + 1 if i < hoechste else None))
            if i % 4 == 0:
                for d in ([disziplin] if disziplin else db.ALLE_DISZIPLINEN):
                    db.eintragen_ergebnis(conn, tid, d, 30 + i % 30, 10 + i % 30)
        return db.exportiere_termin_nach_postgres(conn, server_conn).schema_name


def _als_server(konfig_datei: Path) -> None:
    konfig = json.loads(konfig_datei.read_text(encoding="utf-8"))
    ordner, repo = konfig_datei.parent, Path(konfig["repo"])
    sys.path[0] = str(repo)  # statt tools/: nur Module des gemessenen Stands
    import waitress

    import app_web
    import version
    import db

    if Path(app_web.__file__).resolve().parent != repo:
        raise RuntimeError(f"app_web.py kommt nicht aus {repo}")
    if not konfig["postgres"]:
        _sqlite_einsetzen(db, ordner)
    conn = db.verbinde_postgres_server(app_web.app.config["SHS_POSTGRES_DSN"])
    try:
        haupt = _termin_anlegen(db, conn, ordner / "haupt.sqlite", VEREIN, konfig["datum"], konfig["starts"])
        neben = _termin_anlegen(db, conn, ordner / "neben.sqlite", NEBENVEREIN, konfig["datum"], 5)
        for i, (name, passwort) in enumerate(konfig["konten"]):
            db.benutzer_anlegen(conn, name, passwort, ist_admin=i == 0)
    finally:
        conn.close()
    # Wie im Containerfile (ein Prozess, waitress), nur an dieser Adresse und mit freiem Port.
    server = waitress.create_server(
        app_web.app, host=ADRESSE, port=0, threads=konfig["threads"], trusted_proxy="*", trusted_proxy_count=1,
        trusted_proxy_headers={"x-forwarded-for"})
    halb = ordner / "bereit.tmp"
    halb.write_text(json.dumps({
        "port": server.effective_port, "haupt": haupt, "neben": neben, "version": version.VERSION,
        "punkte": db.DISZIPLIN_SPALTEN, "notizen": getattr(db, "NOTIZ_SPALTEN", {})}), encoding="utf-8")
    halb.replace(ordner / "bereit.json")
    server.run()


# --- Seiten lesen -----------------------------------------------------------------------------------------

class Stoerung(Exception):
    """Ein Schritt eines Richters ist gescheitert; schon in Protokoll.fehler eingetragen."""


class SeitenFehler(Exception):
    """Die geladene Seite passt nicht zum Ablauf (Feld, Knopf oder Auswahlwert fehlt)."""


@dataclass
class Formular:
    aktion: str
    methode: str
    felder: dict[str, str] = field(default_factory=dict)  # was ein Browser mitschickte
    auswahl: dict[str, list[str]] = field(default_factory=dict)  # Auswahllisten und Radio-Knöpfe
    kaesten: dict[str, str] = field(default_factory=dict)  # Kontrollkästchen: Wert, wenn angehakt
    nur_lesen: set[str] = field(default_factory=set)
    knoepfe: list[tuple[str | None, str]] = field(default_factory=list)
    texte: list[str] = field(default_factory=list)

    def setze(self, name: str, wert: str) -> None:
        if name in self.nur_lesen or (name not in self.felder and name not in self.auswahl):
            raise SeitenFehler(f"Feld {name} fehlt oder ist gesperrt")
        if name in self.auswahl and wert not in self.auswahl[name]:
            raise SeitenFehler(f"Feld {name} bietet {wert!r} nicht an")
        self.felder[name] = wert

    def haken(self, name: str, an: bool) -> None:
        if name not in self.kaesten:
            raise SeitenFehler(f"Kontrollkästchen {name} fehlt")
        if an:
            self.felder[name] = self.kaesten[name]
        else:
            self.felder.pop(name, None)

    def daten(self, knopf: tuple[str | None, str]) -> list[tuple[str, str]]:
        if knopf not in self.knoepfe:
            raise SeitenFehler(f"Knopf {knopf} fehlt")
        return [*self.felder.items(), *([knopf] if knopf[0] else [])]


@dataclass
class Meldung:
    text: str
    konflikt: bool
    fehler: bool
    zeile: int | None  # Teilnehmer-ID der Tabellenzeile davor


class Seite(HTMLParser):
    """Formulare, Links, Meldungen (role=alert/status) und Text einer HTML-Seite."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.formulare: list[Formular] = []
        self.links: list[str] = []
        self.meldungen: list[Meldung] = []
        self._form: Formular | None = None
        self._textfeld: str | None = None
        self._auswahl: str | None = None
        self._meldung: tuple[Meldung, str] | None = None
        self._tiefe = 0
        self._zeile: int | None = None
        self._konfliktzeile = False
        self._texte: list[str] = []
        self.feed(html)
        self.close()
        self.text = " ".join("".join(self._texte).split())
        for m in self.meldungen:
            m.text = " ".join(m.text.split())

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        klassen = (a.get("class") or "").split()
        name, form = a.get("name"), self._form
        if self._meldung and tag == self._meldung[1]:
            self._tiefe += 1
        elif a.get("role") in ("alert", "status") and not self._meldung:
            konflikt = "warnung" in klassen or self._konfliktzeile
            meldung = Meldung("", konflikt, a["role"] == "alert" and not konflikt, self._zeile)
            self.meldungen.append(meldung)
            self._meldung, self._tiefe = (meldung, tag), 1
        if tag == "form":
            self._form = Formular(a.get("action") or "", (a.get("method") or "get").lower())
            self.formulare.append(self._form)
        elif tag == "a" and a.get("href"):
            self.links.append(a["href"])
        elif tag == "tr":
            if re.fullmatch(r"zeile-\d+", a.get("id") or ""):
                self._zeile = int(a["id"][6:])
            self._konfliktzeile = "konflikt-zeile" in klassen
        elif form is None or "disabled" in a:
            return
        elif tag == "input" and name:
            art = a.get("type") or "text"
            if art == "checkbox":
                form.kaesten[name] = a.get("value") or "on"
            elif art == "radio":
                form.auswahl.setdefault(name, []).append(a.get("value") or "")
            if art not in ("checkbox", "radio") or "checked" in a:
                form.felder[name] = a.get("value") or ""
            if "readonly" in a:
                form.nur_lesen.add(name)
        elif tag == "textarea" and name:
            self._textfeld, form.felder[name] = name, ""
        elif tag == "select" and name:
            self._auswahl, form.auswahl[name] = name, []
        elif tag == "option" and self._auswahl:
            wert = a.get("value") or ""
            if not form.auswahl[self._auswahl] or "selected" in a:
                form.felder[self._auswahl] = wert
            form.auswahl[self._auswahl].append(wert)
        elif tag == "button" and (a.get("type") or "submit") == "submit":
            form.knoepfe.append((name, a.get("value") or "") if name else (None, ""))

    def handle_endtag(self, tag):
        if self._meldung and tag == self._meldung[1]:
            self._tiefe -= 1
            if not self._tiefe:
                self._meldung = None
        if tag == "form":
            self._form = None
        elif tag == "textarea":
            self._textfeld = None
        elif tag == "select":
            self._auswahl = None

    def handle_data(self, data):
        self._texte.append(data)
        if self._form is not None:
            self._form.texte.append(data)
            if self._textfeld:
                self._form.felder[self._textfeld] += data
        if self._meldung:
            self._meldung[0].text += data

    def formular_mit(self, feld: str) -> Formular:
        """Das Formular, das ein Feld mit diesem Namen (oder Namensanfang, wenn er auf _ endet) hat."""
        for f in self.formulare:
            if any(n == feld or (feld.endswith("_") and n.startswith(feld)) for n in f.felder):
                return f
        raise SeitenFehler(f"Kein Formular mit Feld {feld}")


# --- Eingaben und Prüfregel -------------------------------------------------------------------------------

@dataclass
class Eingabe:
    """Eine Änderung EINER Einheit: (ID, "Punkte", Disziplin), (ID, "Notiz", Disziplin) oder (ID, "Status", "").
    Werte: (Suche, Anzeige) als Texte, Notiztext bzw. (disqualifiziert, Grund, Abbruch). `geladen` ist der auf der
    Seite sichtbare Wert, geladen_ab der Beginn dieses Ladens, start/ende die Zeit des (letzten) Absendens."""

    richter: str
    seite: str
    einheit: tuple[int, str, str]
    geladen: object
    neu: object
    start: float = 0.0
    ende: float = 0.0
    ausgang: str = UNKLAR
    geladen_ab: float = 0.0

    def __str__(self) -> str:
        tid, art, disziplin = self.einheit
        return (f"Start-ID {tid}, {art} {disziplin}".rstrip() + f": {self.neu!r} von {self.richter} über {self.seite} "
                f"({self.start:.2f}-{self.ende:.2f} s, geladen war {self.geladen!r})")


@dataclass
class Befund:
    verluste: list[str] = field(default_factory=list)
    b19: list[str] = field(default_factory=list)


def pruefe_eingaben(anfang: dict, ende: dict, eingaben: list[Eingabe], gruppen: dict[int, object]) -> Befund:
    """Vergleicht die Eingaben mit dem Datenbankstand vor und nach dem Lauf ({Einheit: Wert}); Regeln siehe
    Moduldocstring. `gruppen`: Starts mit gleichem Wert teilen sich Disqualifikationen (neue PO: dieselbe
    Person). Unklare Eingaben (Zeitüberschreitung, Fehlerseite) dürfen dastehen, müssen aber nicht."""
    befund = Befund()
    je_einheit: dict[tuple, list[Eingabe]] = {}
    je_gruppe: dict[object, list[Eingabe]] = {}
    for e in eingaben:
        if e.ausgang in (BESTAETIGT, UNKLAR):
            je_einheit.setdefault(e.einheit, []).append(e)
            if e.einheit[1] == "Status":
                je_gruppe.setdefault(gruppen[e.einheit[0]], []).append(e)
    for einheit, wert in ende.items():
        moeglich = je_einheit.get(einheit, [])
        if einheit[1] == "Status":
            gruppe = je_gruppe.get(gruppen[einheit[0]], [])
            if wert != anfang[einheit] and not gruppe:
                befund.verluste.append(f"Start-ID {einheit[0]}, Status: {wert!r} hat niemand bestätigt eingetragen")
            _pruefe_status(wert, moeglich, gruppe, befund)
        else:
            _pruefe_kette(einheit, anfang[einheit], wert, moeglich, befund)
    return befund


def _pruefe_kette(einheit: tuple, anfang, ende, moeglich: list[Eingabe], befund: Befund) -> None:
    nach_wert = {e.neu: e for e in moeglich}
    kette, wert = set(), ende
    while wert in nach_wert and wert not in kette:
        kette.add(wert)
        wert = nach_wert[wert].geladen
    if wert != anfang and wert not in kette:
        befund.verluste.append(f"Start-ID {einheit[0]}, {einheit[1]} {einheit[2]}: {wert!r} stand da, aber niemand "
                               "hat es bestätigt eingetragen")
    for e in moeglich:
        if e.ausgang == BESTAETIGT and e.neu not in kette:
            spaeter = [x for x in moeglich if x is not e and x.geladen != e.neu
                       and x.geladen_ab <= e.ende and x.ende >= e.start]
            _einordnen(e, spaeter, befund)


def _pruefe_status(wert, moeglich: list[Eingabe], gruppe: list[Eingabe], befund: Befund) -> None:
    """Statuswerte wiederholen sich, eine Kette wäre nicht eindeutig: Es genügt eine spätere Änderung, die den Wert
    beim Laden sah oder als Folge für weitere Starts bestätigt wurde."""
    for e in moeglich:
        if e.ausgang != BESTAETIGT or e.neu == wert:
            continue
        spaeter = [x for x in gruppe if x is not e and x.ende >= e.start]
        if not any(x.einheit != e.einheit or x.geladen == e.neu for x in spaeter):
            _einordnen(e, spaeter, befund)


def _einordnen(e: Eingabe, spaeter: list[Eingabe], befund: Befund) -> None:
    ziel = befund.b19 if any(x.start <= e.ende for x in spaeter) else befund.verluste
    ziel.append(str(e))


# --- Richter ----------------------------------------------------------------------------------------------

@dataclass
class Antwort:
    status: int
    kopf: dict[str, str]
    text: str
    pfad: str
    start: float
    ende: float

    @property
    def ziel(self) -> str | None:
        return self.kopf.get("location") if self.status in (301, 302, 303) else None


@dataclass
class Protokoll:
    beginn: float
    zeiten: dict[str, list[float]] = field(default_factory=dict)
    eingaben: list[Eingabe] = field(default_factory=list)
    fehler: list[str] = field(default_factory=list)
    verworfen: list[str] = field(default_factory=list)  # ohne Meldung nicht gespeichert
    ablaeufe: Counter = field(default_factory=Counter)

    def jetzt(self) -> float:
        return time.perf_counter() - self.beginn


def _seitenname(methode: str, pfad: str) -> str:
    pfad = urlsplit(pfad).path
    was = "speichern" if methode == "POST" else "laden"
    if pfad == "/":
        return "Anmelden" if methode == "POST" else "Anmeldeseite"
    if pfad == "/termin-waehlen":
        return "Termin wählen"
    if pfad == "/teilnehmer":
        return "Teilnehmerliste"
    for anfang, name in (("/teilnehmer/", EINZELSEITE), ("/bewertungsbogen/", BOGEN), ("/ergebnisse", TABELLE)):
        if pfad.startswith(anfang):
            return f"{name} {was}"
    return pfad


class Browser:
    """Kleiner HTTP-Client für genau einen Server auf 127.0.0.1: eigenes Cookie, eine Verbindung."""

    def __init__(self, port: int, frist: float, protokoll: Protokoll, name: str):
        self._port, self._frist, self._protokoll, self._name = port, frist, protokoll, name
        self._cookies: dict[str, str] = {}
        self._leser: asyncio.StreamReader | None = None
        self._schreiber: asyncio.StreamWriter | None = None

    def stoerung(self, text: str) -> Stoerung:
        self._protokoll.fehler.append(f"{self._protokoll.jetzt():.2f} s, {self._name}: {text}")
        return Stoerung(text)

    def _pfad(self, von: str, ziel: str) -> str:
        basis = f"http://{ADRESSE}:{self._port}"
        teile = urlsplit(urljoin(basis + von, ziel))
        if f"{teile.scheme}://{teile.netloc}" != basis:
            raise self.stoerung(f"Adresse außerhalb des Testservers: {ziel}")
        return quote(teile.path or "/", safe="/%:") + (f"?{quote(teile.query, safe='=&%+:,')}" if teile.query else "")

    def trennen(self) -> None:
        if self._schreiber:
            self._schreiber.close()
        self._leser = self._schreiber = None

    async def anfrage(self, methode: str, von: str, ziel: str, daten: list[tuple[str, str]] | None = None,
                      name: str | None = None) -> Antwort:
        pfad = self._pfad(von, ziel)
        koerper = urlencode(daten or []).encode() if methode == "POST" else b""
        kopf = [f"{methode} {pfad} HTTP/1.1", f"Host: {ADRESSE}:{self._port}"]
        if self._cookies:
            kopf.append("Cookie: " + "; ".join(f"{k}={v}" for k, v in self._cookies.items()))
        if methode == "POST":
            kopf += ["Content-Type: application/x-www-form-urlencoded", f"Content-Length: {len(koerper)}"]
        if self._leser is None or self._leser.at_eof():
            self.trennen()
        start = self._protokoll.jetzt()
        name = name or _seitenname(methode, pfad)
        try:
            async with asyncio.timeout(self._frist):
                if self._schreiber is None:
                    self._leser, self._schreiber = await asyncio.open_connection(ADRESSE, self._port)
                self._schreiber.write(("\r\n".join(kopf) + "\r\n\r\n").encode("latin-1") + koerper)
                await self._schreiber.drain()
                status, kopfzeilen, inhalt = await self._lesen()
        except TimeoutError:
            self.trennen()
            raise self.stoerung(f"Zeitüberschreitung nach {self._frist:g} s: {methode} {unquote(pfad)}") from None
        except (OSError, EOFError, ValueError) as fehler:
            self.trennen()
            raise self.stoerung(f"Verbindung abgebrochen: {methode} {unquote(pfad)} ({fehler!r})") from None
        ende = self._protokoll.jetzt()
        self._protokoll.zeiten.setdefault(name, []).append(ende - start)
        antwort = Antwort(status, kopfzeilen, inhalt.decode("utf-8", "replace"), pfad, start, ende)
        if status >= 400:
            raise self.stoerung(f"Fehlerseite {status}: {methode} {unquote(pfad)}")
        return antwort

    async def _lesen(self) -> tuple[int, dict[str, str], bytes]:
        zeilen = (await self._leser.readuntil(b"\r\n\r\n")).decode("latin-1").split("\r\n")
        kopf: dict[str, str] = {}
        for zeile in filter(None, zeilen[1:]):
            name, _, wert = zeile.partition(":")
            if name.lower() == "set-cookie":
                keks, _, inhalt = wert.strip().partition(";")[0].partition("=")
                self._cookies.pop(keks, None)
                if inhalt:
                    self._cookies[keks] = inhalt
            else:
                kopf[name.lower()] = wert.strip()
        if "content-length" not in kopf:
            raise ValueError("Antwort ohne Content-Length")
        inhalt = await self._leser.readexactly(int(kopf["content-length"]))
        if kopf.get("connection", "").lower() == "close":
            self.trennen()
        return int(zeilen[0].split()[1]), kopf, inhalt

    async def hole(self, pfad: str, von: str = "/") -> Antwort:
        """Lädt eine Seite und folgt Weiterleitungen."""
        for _ in range(6):
            antwort = await self.anfrage("GET", von, pfad)
            if antwort.ziel is None:
                return antwort
            von, pfad = antwort.pfad, antwort.ziel
        raise self.stoerung(f"Weiterleitung ohne Ende: {pfad}")


class Werte:
    """Vergibt je Einheit jeden Wert nur einmal, damit am Ende erkennbar ist, wessen Eingabe dasteht."""

    def __init__(self, zufall: random.Random, anfang: dict):
        self._zufall, self._anfang = zufall, anfang
        self._vorrat: dict[tuple, list] = {}
        self._notiz = 0

    def punkte(self, einheit: tuple) -> tuple[str, str]:
        if einheit not in self._vorrat:
            alle = [(str(s), str(a)) for s in range(61) for a in range(41)]
            alle.remove(self._anfang[einheit]) if self._anfang[einheit] in alle else None
            self._zufall.shuffle(alle)
            self._vorrat[einheit] = alle
        if not self._vorrat[einheit]:
            raise SeitenFehler(f"Für {einheit} sind alle 2501 Punktwerte verbraucht - Lauf kürzer wählen")
        return self._vorrat[einheit].pop()

    def notiz(self) -> str:
        self._notiz += 1
        return f"Lasttest-Notiz {self._notiz}: Gegenstand lag am Rand, Übergang geprüft"


@dataclass
class Vorhaben:
    """Eine ausgefüllte, noch nicht abgeschickte Seite."""
    seite: str
    pfad: str
    formular: Formular
    knopf: tuple[str | None, str]
    eingaben: list[Eingabe]


def _meldung_betrifft(text: str, einheit: tuple) -> bool:
    _tid, art, disziplin = einheit
    if art == "Status":
        return "Disqualifiziert/Abbruch wurde inzwischen" in text
    if art == "Notiz":
        return "Die Notiz wurde" in text
    klammern = re.findall(r"(?:Ihre|deine|Die eingetragenen) Punkte \(([^)]*)\)", text)
    return f"{disziplin} wurde inzwischen" in text or any(disziplin in k for k in klammern)


def ausgang_bestimmen(antwort: Antwort, eingaben: list[Eingabe]) -> str | None:
    """Trägt bei jeder Eingabe ein, was der Server dem Richter gesagt hat; liefert einen Text, wenn die Antwort nicht
    zum Ablauf passt (die Eingaben bleiben dann unklar)."""
    if antwort.ziel is not None:
        ziel = urlsplit(antwort.ziel)
        if ziel.path in ("/", "/termin-waehlen"):
            return "beim Speichern abgemeldet oder ohne Termin"
        for e in eingaben:
            e.ausgang = BESTAETIGT
        return None
    seite = Seite(antwort.text)
    texte = " ".join(m.text for m in seite.meldungen)
    if "Mit diesem Schritt wurde nichts gespeichert" in texte:
        for e in eingaben:
            e.ausgang = ABGELEHNT
        return None
    konflikte = [m for m in seite.meldungen if m.konflikt]
    if not konflikte:
        return f"unerwartete Antwort beim Speichern: {texte[:200] or seite.text[:200]}"
    ergebnis = {}
    for e in eingaben:
        texte_dazu = [m.text for m in konflikte if m.zeile in (None, e.einheit[0])]
        ergebnis[id(e)] = KONFLIKT if any(_meldung_betrifft(t, e.einheit) for t in texte_dazu) else BESTAETIGT
    if KONFLIKT not in ergebnis.values():
        return f"Konfliktmeldung passt zu keiner Eingabe: {' '.join(m.text for m in konflikte)[:200]}"
    for e in eingaben:
        e.ausgang = ergebnis[id(e)]
    return None


class Richter:
    def __init__(self, name: str, passwort: str, browser: Browser, protokoll: Protokoll, werte: Werte,
                 zufall: random.Random, pause: float):
        self.name, self._passwort, self._browser, self._protokoll = name, passwort, browser, protokoll
        self._werte, self._zufall, self._pause = werte, zufall, pause
        self._boegen: dict[tuple[int, str], str] = {}  # (ID, Disziplin) -> Link aus der Teilnehmerliste

    async def anmelden(self) -> None:
        antwort = await self._browser.hole("/")
        formular = Seite(antwort.text).formular_mit("passwort")
        formular.setze("benutzername", self.name)
        formular.setze("passwort", self._passwort)
        antwort = await self._browser.anfrage(
            "POST", antwort.pfad, formular.aktion, formular.daten(formular.knoepfe[0]))
        if antwort.ziel is None:
            raise self._browser.stoerung("Anmeldung abgelehnt")
        antwort = await self._browser.hole(antwort.ziel, antwort.pfad)
        formular = next((f for f in Seite(antwort.text).formulare if VEREIN in "".join(f.texte)), None)
        if formular is None:
            raise self._browser.stoerung("Terminauswahl ohne den Testtermin")
        antwort = await self._browser.anfrage(
            "POST", antwort.pfad, formular.aktion, formular.daten(formular.knoepfe[0]))
        await self.liste(antwort.ziel or "")

    async def liste(self, pfad: str = "/teilnehmer") -> None:
        antwort = await self._browser.hole(pfad)
        for link in Seite(antwort.text).links:
            treffer = re.fullmatch(r"/bewertungsbogen/(\d+)/([^/?]+).*", link)
            if treffer:
                self._boegen[int(treffer[1]), unquote(treffer[2])] = link
        if not self._boegen:
            raise self._browser.stoerung(f"Keine Teilnehmerliste unter {antwort.pfad}")

    # -- ausfüllen (jede Funktion liest nur, was die Seite anbietet) --

    @staticmethod
    def _status_lesen(formular: Formular, endung: str) -> tuple[bool, str, str]:
        dq = f"dq{endung}" in formular.felder
        return dq, formular.felder.get(f"dq_grund{endung}", "") if dq else "", formular.felder[f"abbruch{endung}"]

    def _punkte_eintragen(self, formular: Formular, seite: str, tid: int, disziplin: str, endung: str) -> Eingabe:
        einheit = (tid, "Punkte", disziplin)
        felder = (f"suche_{disziplin}{endung}", f"anzeige_{disziplin}{endung}")
        geladen = tuple(formular.felder.get(f, "") for f in felder)
        neu = self._werte.punkte(einheit)
        for feld, wert in zip(felder, neu):
            formular.setze(feld, wert)
        return Eingabe(self.name, seite, einheit, geladen, neu)

    def _status_eintragen(self, formular: Formular, seite: str, tid: int, endung: str) -> Eingabe:
        geladen = dq, _grund, abbruch = self._status_lesen(formular, endung)
        if dq:
            formular.haken(f"dq{endung}", False)
        elif abbruch or self._zufall.random() < 0.25:
            gruende = [w for w in formular.auswahl[f"abbruch{endung}"] if w not in ("", "ohne_grund")]
            formular.setze(f"abbruch{endung}", "" if abbruch else self._zufall.choice(gruende))
        else:
            formular.haken(f"dq{endung}", True)
            if f"dq_grund{endung}" in formular.auswahl:
                formular.setze(f"dq_grund{endung}", self._zufall.choice(formular.auswahl[f"dq_grund{endung}"]))
        return Eingabe(self.name, seite, (tid, "Status", ""), geladen, self._status_lesen(formular, endung))

    async def ausfuellen(self, seite: str, tid: int, disziplin: str, was: str) -> Vorhaben | None:
        """Lädt `seite` und trägt dort „Punkte“, „Notiz“ oder „Status“ eines Starts ein. None, wenn es nichts zu tun
        gibt (Punkte eines disqualifizierten Starts sind im Browser gesperrt)."""
        if was == "Notiz":
            seite = BOGEN
        ziel = {EINZELSEITE: f"/teilnehmer/{tid}", BOGEN: self._boegen[tid, disziplin], TABELLE: "/ergebnisse"}[seite]
        antwort = await self._browser.hole(ziel)
        inhalt = Seite(antwort.text)
        formular = inhalt.formular_mit("geladen_")
        endung = "" if "abbruch" in formular.felder else f"_{tid}"  # Seite je Teilnehmer bis 1.0.67 ohne ID (--repo)
        gesperrt = self._status_lesen(formular, endung)[0]
        eingaben: list[Eingabe] = []
        if was == "Status":
            eingaben.append(self._status_eintragen(formular, seite, tid, endung))
            # Neuer Stand (23.12.2026): Punkte dürfen im selben Schritt mit der Disqualifikation gespeichert werden.
            if not gesperrt and "gespeichert, aber nicht gewertet" in inhalt.text and self._zufall.random() < 0.5:
                eingaben.append(self._punkte_eintragen(formular, seite, tid, disziplin, endung))
        elif was == "Punkte" and not gesperrt:
            eingaben.append(self._punkte_eintragen(formular, seite, tid, disziplin, endung))
        if seite == BOGEN and (was == "Notiz" or self._zufall.random() < 0.4):
            feld, neu = f"notiz_{tid}", self._werte.notiz()
            geladen = formular.felder.get(feld, "").strip()
            formular.setze(feld, neu)
            eingaben.append(Eingabe(self.name, seite, (tid, "Notiz", disziplin), geladen, neu))
        if seite == TABELLE and was == "Punkte":
            eingaben += self._weitere_zeilen(formular, tid)
        if not eingaben:
            return None
        for e in eingaben:
            e.geladen_ab = antwort.start
        knopf = formular.knoepfe[0]
        if seite != TABELLE and self._zufall.random() < 0.4:
            knopf = self._zufall.choice(formular.knoepfe)  # „nächster Start“, „Nur speichern“, „Bogen öffnen“ …
        return Vorhaben(seite, antwort.pfad, formular, knopf, eingaben)

    def _weitere_zeilen(self, formular: Formular, ausser: int) -> list[Eingabe]:
        """Sammelspeichern: Punkte in bis zu acht weiteren Zeilen der Tabelle."""
        zeilen = [(tid, d) for tid, d in self._boegen
                  if tid != ausser and f"suche_{d}_{tid}" in formular.felder and f"dq_{tid}" not in formular.felder]
        gewaehlt = self._zufall.sample(zeilen, min(len(zeilen), self._zufall.randint(1, 8)))
        return [self._punkte_eintragen(formular, TABELLE, tid, d, f"_{tid}") for tid, d in gewaehlt]

    # -- absenden --

    async def absenden(self, v: Vorhaben) -> None:
        """Speichert, beantwortet Bestätigungsseiten und hält fest, was der Server gemeldet hat."""
        self._protokoll.eingaben += v.eingaben
        for e in v.eingaben:  # auch bei einer Zeitüberschreitung bekannt
            e.start, e.ende = self._protokoll.jetzt(), math.inf
        antwort = await self._browser.anfrage("POST", v.pfad, v.formular.aktion, v.formular.daten(v.knopf))
        for _ in range(8):
            formular = self._bestaetigung(antwort)
            if formular is None:
                break
            self._protokoll.ablaeufe["Bestätigungsseite"] += 1
            knopf = self._bestaetigung_ausfuellen(formular, v.eingaben)
            for e in v.eingaben:
                e.start = self._protokoll.jetzt()
            antwort = await self._browser.anfrage("POST", antwort.pfad, formular.aktion, formular.daten(knopf),
                                                  name="Bestätigungsseite absenden")
        else:
            raise self._browser.stoerung("Bestätigungsseite kam achtmal hintereinander")
        for e in v.eingaben:
            e.ende = antwort.ende
        problem = ausgang_bestimmen(antwort, v.eingaben)
        if problem:
            raise self._browser.stoerung(problem)
        if antwort.ziel is not None:
            angaben = parse_qs(urlsplit(antwort.ziel).query)
            if "0" in angaben.get("gespeichert", []) + angaben.get("aenderung", []) and any(
                    e.einheit[1] != "Status" for e in v.eingaben):
                self._protokoll.verworfen += [f"{e} - Meldung: keine Änderungen" for e in v.eingaben]
            await self._browser.hole(antwort.ziel, antwort.pfad)

    @staticmethod
    def _bestaetigung(antwort: Antwort) -> Formular | None:
        if antwort.ziel is not None or "dq_bestaetigt" not in antwort.text:
            return None
        return next((f for f in Seite(antwort.text).formulare if "dq_bestaetigt" in f.felder), None)

    def _bestaetigung_ausfuellen(self, formular: Formular, eingaben: list[Eingabe]) -> tuple[str | None, str]:
        for name, werte in formular.auswahl.items():
            formular.setze(name, self._zufall.choice(werte))
        for e in eingaben:
            ende = formular.felder.get(f"dq_ende_{e.einheit[0]}")
            if e.einheit[1] == "Status" and ende is not None:  # die Seite kündigt „anders als eingegeben“ an
                e.neu = (bool(ende), "" if ende == "ohne_grund" else ende, e.neu[2])
        abbrechen = [k for k in formular.knoepfe if k[0] == "dq_abbrechen"]
        if abbrechen and self._zufall.random() < 0.1:
            return abbrechen[0]
        return self._zufall.choice([k for k in formular.knoepfe if k not in abbrechen])

    # -- Abläufe --

    async def freier_ablauf(self, ziele: list[tuple[int, str]]) -> None:
        """Ein Start, eine Seite, eine Eingabe; jeder vierte Griff geht zu den ersten Starts der Liste (Gedränge)."""
        if self._zufall.random() < 0.15:
            await self.liste()
        tid, disziplin = self._zufall.choice(ziele[:4] if self._zufall.random() < 0.25 else ziele)
        seite = self._zufall.choices((EINZELSEITE, BOGEN, TABELLE), (4, 4, 2))[0]
        was = self._zufall.choices(("Punkte", "Status"), (85, 15))[0]
        v = await self.ausfuellen(seite, tid, disziplin, was)
        if v is not None:
            await asyncio.sleep(self._pause * self._zufall.uniform(0.5, 1.5))
            await self.absenden(v)
            self._protokoll.ablaeufe[f"{v.seite}: {was}"] += 1


async def _treffen(richter: list[Richter], ziele: list[tuple[int, str]], art: str, zufall: random.Random) -> None:
    """Alle laden zuerst, dann speichern alle gleichzeitig. „gleich“: dieselbe Disziplin desselben Starts;
    „Disziplinen“: derselbe Dreikampf, jeder Richter eine andere Disziplin; „Status“ und „Notiz“ am selben Start;
    „Tabelle“: alle mit dem Sammelspeichern."""
    je_start: dict[int, list[str]] = {}
    for tid, d in ziele:
        je_start.setdefault(tid, []).append(d)
    dreikaempfe = [tid for tid, ds in je_start.items() if len(ds) > 1]
    tid, disziplin = zufall.choice(ziele)
    if art == "Disziplinen" and not dreikaempfe:
        art = "gleich"
    versatz = zufall.randrange(3)
    auftraege = []
    for i, r in enumerate(richter):
        seite = TABELLE if art == "Tabelle" else (EINZELSEITE, BOGEN, TABELLE)[(i + versatz) % 3]
        ziel = (tid, disziplin)
        if art == "Disziplinen":
            start = dreikaempfe[(versatz + i // 3) % len(dreikaempfe)]
            ziel = (start, je_start[start][i % len(je_start[start])])
        auftraege.append(_stoerung_fangen(
            r, r.ausfuellen(seite, *ziel, art if art in ("Status", "Notiz") else "Punkte")))
    vorhaben = await asyncio.gather(*auftraege)
    await asyncio.gather(*(_stoerung_fangen(r, r.absenden(v)) for r, v in zip(richter, vorhaben) if v))
    richter[0]._protokoll.ablaeufe[f"Treffen „{art}“"] += 1


async def _stoerung_fangen(richter: Richter, schritt):
    """Der Lauf geht nach einem gescheiterten Schritt weiter; eingetragen ist er in Protokoll.fehler."""
    try:
        return await schritt
    except Stoerung:
        return None
    except SeitenFehler as fehler:
        richter._browser.stoerung(str(fehler))
        return None


async def _lauf(args, port: int, konten: list, anfang: dict, prozess: subprocess.Popen) -> Protokoll:
    protokoll = Protokoll(time.perf_counter())
    zufall = random.Random(args.zufall)
    werte = Werte(zufall, anfang)
    richter = [Richter(name, passwort, Browser(port, args.frist, protokoll, name), protokoll, werte, zufall, args.pause)
               for name, passwort in konten]
    ziele = [(tid, d) for tid, art, d in anfang if art == "Punkte"]

    async def runde(r: Richter):
        for _ in range(4):
            await _stoerung_fangen(r, r.freier_ablauf(ziele))

    try:
        await asyncio.gather(*(_stoerung_fangen(r, r.anmelden()) for r in richter))
        if protokoll.fehler:  # ohne alle Richter ist der Lauf nicht aussagekräftig
            return protokoll
        arten = ("gleich", "Disziplinen", "Status", "Notiz", "Tabelle")
        nummer = 0
        # mindestens eine Runde, auch wenn schon das Anmelden auf einem ausgelasteten Rechner die Dauer aufbraucht
        while ((nummer == 0 or protokoll.jetzt() < args.dauer) and prozess.poll() is None
               and len(protokoll.fehler) < 50):
            await asyncio.gather(*map(runde, richter))
            await _treffen(richter, ziele, arten[nummer % len(arten)], zufall)
            nummer += 1
    finally:
        for r in richter:
            r._browser.trennen()
    if prozess.poll() is not None:
        protokoll.fehler.append(f"Der Server-Prozess hat sich beendet (Code {prozess.returncode})")
    return protokoll


# --- Datenbank und Ablauf im Hauptprozess -----------------------------------------------------------------

LOKALE_HOSTS = ("localhost", "127.0.0.1", "::1")


def lokale_dsn(dsn: str) -> dict[str, str]:
    """Zerlegt die DSN und lehnt alles ab, was nicht ausdrücklich zu diesem Rechner führt (ValueError)."""
    from psycopg2.extensions import parse_dsn

    teile = parse_dsn(dsn)
    if "service" in teile or "hostaddr" in teile:
        raise ValueError("SHS_TEST_POSTGRES_DSN: service und hostaddr sind hier nicht erlaubt.")
    if teile.get("host") not in LOKALE_HOSTS:
        raise ValueError(f"SHS_TEST_POSTGRES_DSN: Der Host muss ausdrücklich {', '.join(LOKALE_HOSTS)} sein.")
    return teile


@contextlib.contextmanager
def _postgres_datenbank():
    """Legt eine eigene Datenbank an, liefert ihre DSN und löscht sie danach wieder."""
    import psycopg2
    from psycopg2.extensions import make_dsn

    for name in [n for n in os.environ if n.startswith("PG")]:  # PGHOSTADDR & Co. lenkten sonst um
        del os.environ[name]
    teile = lokale_dsn(os.environ.get("SHS_TEST_POSTGRES_DSN", ""))
    name = f"shs_lasttest_{secrets.token_hex(6)}"

    def verwalten(sql: str) -> None:
        try:
            with contextlib.closing(psycopg2.connect(**teile)) as conn:
                conn.autocommit = True
                conn.cursor().execute(sql)
        except psycopg2.Error as fehler:
            raise RuntimeError(f"PostgreSQL, {sql}: {fehler}") from fehler

    verwalten(f"CREATE DATABASE {name}")
    try:
        yield make_dsn(**{**teile, "dbname": name})
    finally:
        verwalten(f"DROP DATABASE {name} WITH (FORCE)")


def _zeilen(ordner: Path, dsn: str | None, schema: str) -> list[dict]:
    sql = ("SELECT * FROM {0}teilnehmer t LEFT JOIN {0}ergebnisse e ON e.teilnehmer_id = t.id "
           "ORDER BY t.startnummer IS NULL, t.startnummer, t.id")
    if dsn is None:
        with contextlib.closing(sqlite3.connect(ordner / f"{schema}.sqlite", timeout=60)) as conn:
            conn.row_factory = sqlite3.Row
            return [dict(z) for z in conn.execute(sql.format("")).fetchall()]
    import psycopg2
    import psycopg2.extras

    with contextlib.closing(psycopg2.connect(dsn, cursor_factory=psycopg2.extras.RealDictCursor)) as conn:
        cursor = conn.cursor()
        cursor.execute(sql.format(f"{schema}."))
        return [dict(z) for z in cursor.fetchall()]


def _stand(zeilen: list[dict], bereit: dict) -> dict[tuple, object]:
    """{Einheit: Wert} wie bei Eingabe, aus den Datenbankzeilen."""
    stand: dict[tuple, object] = {}
    for z in zeilen:
        tid = z["teilnehmer_id"]
        for d in ([z["disziplin"]] if z["disziplin"] else bereit["punkte"]):
            stand[tid, "Punkte", d] = tuple("" if z[s] is None else str(z[s]) for s in bereit["punkte"][d])
            if d in bereit["notizen"]:
                stand[tid, "Notiz", d] = z.get(bereit["notizen"][d]) or ""
        abbruch = (z.get("abbruch_grund") or z.get("abbruch_grund_neu") or "ohne_grund") if z["abbruch"] else ""
        dq = bool(z["disqualifiziert"])
        stand[tid, "Status", ""] = (dq, (z.get("dq_grund") or "") if dq else "", abbruch)
    return stand


@contextlib.contextmanager
def _server(args, ordner: Path, dsn: str | None, konten: list):
    """Startet den Server-Prozess und liefert (Prozess, Angaben aus bereit.json); beendet ihn am Ende."""
    konfig = {"repo": str(args.repo), "postgres": dsn is not None, "starts": args.starts, "datum": DATUM[args.po],
              "threads": args.threads, "konten": [["leitung", secrets.token_urlsafe(16)], *konten]}
    (ordner / "konfig.json").write_text(json.dumps(konfig), encoding="utf-8")
    umgebung = {k: v for k, v in os.environ.items() if not k.startswith(("SHS_", "PG", "PYTHONPATH"))}
    umgebung.update(
        SHS_POSTGRES_DSN=dsn or "sqlite-ersatz", SHS_WEB_SECRET_KEY=secrets.token_hex(32),
        SHS_ADMIN_SETUP_CODE=secrets.token_urlsafe(24), SHS_WEB_COOKIE_SECURE="0",
        PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    with open(ordner / "server.log", "wb") as log:
        prozess = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "--als-server", str(ordner / "konfig.json")],
            cwd=ordner, env=umgebung, stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        try:
            grenze = time.monotonic() + STARTFRIST
            while not (ordner / "bereit.json").exists():
                if prozess.poll() is not None or time.monotonic() > grenze:
                    raise RuntimeError("Der Server ist nicht gestartet:\n" + _logtext(ordner)[-3000:])
                time.sleep(0.05)
            yield prozess, json.loads((ordner / "bereit.json").read_text(encoding="utf-8"))
        finally:
            prozess.kill()
            prozess.wait(30)


def _logtext(ordner: Path) -> str:
    return (ordner / "server.log").read_text(encoding="utf-8", errors="replace")


def _abstuerze(log: str) -> list[str]:
    """Die Tracebacks aus dem Server-Protokoll, gleiche nur einmal (mit Anzahl)."""
    funde = Counter(re.findall(r"^Traceback \(most recent call last\):\n(?:[ \t].*\n)*\S.*", log, re.M))
    return [f"{anzahl}x\n{text}" for text, anzahl in funde.most_common(5)]


def _perzentil(werte: list[float], anteil: float) -> float:
    return sorted(werte)[max(0, math.ceil(anteil * len(werte)) - 1)]


def exit_code(protokoll: Protokoll, befund: Befund) -> int:
    bestaetigt = any(e.ausgang == BESTAETIGT for e in protokoll.eingaben)
    return int(bool(befund.verluste or protokoll.verworfen or protokoll.fehler or not bestaetigt))


def _bericht(protokoll: Protokoll, befund: Befund, log: str) -> None:
    ausgaenge = Counter(e.ausgang for e in protokoll.eingaben)
    print("\nAbläufe: " + ", ".join(f"{name} {n}" for name, n in sorted(protokoll.ablaeufe.items())))
    print(f"Eingaben: {len(protokoll.eingaben)} (" + ", ".join(f"{a}: {n}" for a, n in ausgaenge.most_common()) + ")")
    print(f"\n  {'Antwortzeit in ms':34s} {'Anzahl':>7s} {'Median':>8s} {'95 %':>8s} {'Maximum':>8s}")
    for name, werte in sorted(protokoll.zeiten.items()):
        print(f"  {name:34s} {len(werte):7d} {statistics.median(werte) * 1000:8.0f} "
              f"{_perzentil(werte, 0.95) * 1000:8.0f} {max(werte) * 1000:8.0f}")
    for titel, liste in (
            ("VERLUSTE (bestätigt, aber nicht in der Datenbank)", befund.verluste + protokoll.verworfen),
            ("FEHLER (Fehlerseiten, Zeitüberschreitungen, unerwartete Seiten)", protokoll.fehler),
            ("Abstürze laut Server-Protokoll", _abstuerze(log)),
            ("Bekannt, akzeptiert: Zeitfenster beim gleichzeitigen Speichern (B19)", befund.b19)):
        print(f"\n{titel}: {len(liste)}")
        for text in liste:
            print(f"  - {text}")


def _argumente(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--starts", type=int, default=60, help="Starts des Termins, 5 bis 1000 (Vorgabe 60)")
    parser.add_argument("--po", choices=("alt", "neu"), default="neu", help="Prüfungsordnung (Vorgabe neu)")
    parser.add_argument("--richter", type=int, default=5, help="gleichzeitige Richter (Vorgabe 5)")
    parser.add_argument("--dauer", type=float, default=60, help="Sekunden (Vorgabe 60)")
    parser.add_argument("--pause", type=float, default=0.2, help="mittlere Zeit zwischen Laden und Speichern in s")
    parser.add_argument("--frist", type=float, default=30, help="Zeitüberschreitung je Anfrage in s (Vorgabe 30)")
    parser.add_argument("--threads", type=int, default=4, help="waitress-Threads (Vorgabe 4 wie im Container)")
    parser.add_argument("--zufall", type=int, help="Startwert der Zufallsfolge")
    parser.add_argument("--postgres", action="store_true", help="PostgreSQL aus SHS_TEST_POSTGRES_DSN statt SQLite")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parent.parent,
                        help="Ordner des gemessenen Programmstands")
    args = parser.parse_args(argv)
    args.repo = args.repo.resolve()
    if not 5 <= args.starts <= 1000 or not 1 <= args.richter <= 50 or args.threads < 1:
        parser.error("Erlaubt sind 5 bis 1000 Starts, 1 bis 50 Richter und mindestens 1 Thread.")
    if not (args.repo / "app_web.py").is_file():
        parser.error(f"Kein app_web.py in {args.repo}")
    if args.zufall is None:
        args.zufall = secrets.randbelow(10**6)
    return args


def main(argv: list[str] | None = None) -> int:
    args = _argumente(argv)
    ordner = Path(tempfile.mkdtemp(prefix="shs_lasttest_web_")).resolve()
    konten = [[f"richter{i + 1:02d}", secrets.token_urlsafe(16)] for i in range(args.richter)]
    try:
        with _postgres_datenbank() if args.postgres else contextlib.nullcontext() as dsn:
            with _server(args, ordner, dsn, konten) as (prozess, bereit):
                print(f"Lasttest Web, Version {bereit['version']} ({args.repo})\n{args.starts} Starts, {args.po}e PO, "
                      f"{args.richter} Richter, {args.dauer:g} s, {'PostgreSQL' if dsn else 'SQLite-Ersatz'}, "
                      f"waitress mit {args.threads} Threads, --zufall {args.zufall}", flush=True)
                anfang = _stand(_zeilen(ordner, dsn, bereit["haupt"]), bereit)
                neben = _zeilen(ordner, dsn, bereit["neben"])
                rechenzeit, beginn = time.process_time(), time.perf_counter()
                protokoll = asyncio.run(_lauf(args, bereit["port"], konten, anfang, prozess))
                anteil = (time.process_time() - rechenzeit) / (time.perf_counter() - beginn)
            # Erst nach dem Ende des Servers lesen: Auch hängende Anfragen schreiben dann nichts mehr.
            zeilen = _zeilen(ordner, dsn, bereit["haupt"])
            # Neue PO: Eine Disqualifikation kann alle Starts derselben Person treffen.
            gruppen = {z["teilnehmer_id"]: (z["nachname"], z["vorname"]) if args.po == "neu" else z["teilnehmer_id"]
                       for z in zeilen}
            befund = pruefe_eingaben(anfang, _stand(zeilen, bereit), protokoll.eingaben, gruppen)
            if _zeilen(ordner, dsn, bereit["neben"]) != neben:
                befund.verluste.append("Der zweite Termin hat sich geändert, obwohl niemand ihn gewählt hat")
        _bericht(protokoll, befund, _logtext(ordner))
        code = exit_code(protokoll, befund)
        print(f"\nRechenzeit der simulierten Richter: {anteil:.0%} eines Kerns"
              + (" - Antwortzeiten zu lang gemessen, weniger Richter oder mehr --pause nehmen" if anteil > 0.7 else ""))
        print("Ergebnis: " + ("Fehler, siehe oben" if code else "keine Verluste, keine Fehler"))
        return code
    except (RuntimeError, ValueError, ImportError) as fehler:
        print(f"Lasttest nicht möglich: {fehler}", file=sys.stderr)
        return 2
    finally:
        shutil.rmtree(ordner, ignore_errors=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--als-server"]:
        _als_server(Path(sys.argv[2]))
    else:
        sys.exit(main())
