"""
PostgreSQL-Termine und Benutzerkonten der Web-Version.

Aus db.py ausgelagert (11.11.2026, Schichtenaufteilung); db.py bleibt als Fassade und reicht alle
Namen weiter. Code unverändert. Siehe Architektur.md.
"""

from __future__ import annotations
import datetime
import hashlib
import logging
import re
import secrets
from dataclasses import dataclass

from db_verbindung import (
    _migriere_ergebnisse_spalten,
    _migriere_teilnehmer_spalten,
    _migriere_veranstaltung_spalten,
    _migriere_zeitplan_spalten,
    _PostgresConnection,
    _richte_schema_im_aktuellen_suchpfad_ein,
    _vorhandene_spalten,
)


# --- Terminverwaltung für PostgreSQL (mehrere Termine in EINER gemeinsamen Datenbank) --
#
# Pendant zum Terminübersicht-Abschnitt oben, für die Web-Version mit
# Mehrbenutzerzugriff (siehe Grobkonzept/Fortschritt.md). Bei der SQLite-Desktop-Version
# entspricht ein Termin einer eigenen Datei - "alle Termine auflisten" heißt dort einfach
# "den Ordner auflisten" (liste_termine()), und "einen Termin löschen" heißt "die Datei
# löschen". Auf einem gemeinsam genutzten PostgreSQL-Server, auf den mehrere Nutzer
# gleichzeitig zugreifen, gibt es aber keine "Dateien" - stattdessen bekommt jeder Termin
# ein eigenes PostgreSQL-SCHEMA (ein Namensraum für Tabellen innerhalb einer Datenbank,
# z. B. "termin_17"), das dieselben Tabellen enthält wie eine SQLite-Termin-Datei. Das
# bildet dieselbe Isolation und dieselbe gezielte, vollständige Löschbarkeit nach, die im
# Grobkonzept aus Datenschutzgründen ausdrücklich gefordert ist (DROP SCHEMA ... CASCADE
# entspricht dabei dem Löschen einer Datei) - und der entscheidende Vorteil: alle ~40
# Datenfunktionen weiter oben in diesem Modul (add_teilnehmer, eintragen_ergebnis, ...)
# brauchen dafür KEINE Änderung. Welcher Termin gemeint ist, wird eine Ebene darüber
# entschieden, indem der search_path der Verbindung auf das passende Schema gesetzt wird
# (oeffne_termin_postgres()) - danach arbeiten alle übrigen Funktionen ganz normal auf
# `conn` weiter, exakt wie bei einer geöffneten SQLite-Termin-Datei.
#
# Eine schlanke "Registry"-Tabelle (im PostgreSQL-Standard-Schema "public", also
# außerhalb jedes einzelnen Termin-Schemas) führt Buch darüber, welche Schema-Namen zu
# welchem Termin gehören - das Pendant zum "Ordner mit *.sqlite-Dateien" der
# Desktop-Version. Absichtlich SCHLANK gehalten (nur id/schema_name/erstellt_am, keine
# Kopie von Verein/Ort/Datum): liste_termine_postgres() liest diese Angaben stattdessen
# direkt aus der "veranstaltung"-Tabelle jedes einzelnen Termin-Schemas, genau wie
# liste_termine() bei SQLite jede Datei kurz öffnet - so gibt es nur EINE Quelle der
# Wahrheit statt zwei, die auseinanderlaufen könnten.
#
# Bewusst NICHT Teil dieses Moduls: eine Auswertung ÜBER mehrere Termine hinweg (auf
# ausdrücklichen Wunsch nicht benötigt, siehe Chatverlauf) - jedes Schema bleibt
# vollständig eigenständig, wie bisher jede Termin-Datei.

# fullmatch statt match mit "^...$" (Codeprüfung 22.09., G7): Pythons "$" passt auch vor
# einem abschließenden "\n" - "termin_5\n" war damit ein "gültiger" Name, DROP SCHEMA
# gelang, das DELETE aus termin_registry traf aber 0 Zeilen (verwaister Registry-Eintrag).
_SCHEMA_NAME_MUSTER = re.compile(r"termin_[0-9]+")

def _pruefe_schema_name(schema_name: str) -> None:
    """Stellt sicher, dass `schema_name` dem erwarteten Muster ('termin_<Zahl>')
    entspricht, BEVOR er in einen SQL-Text eingesetzt wird (CREATE/DROP SCHEMA und SET
    search_path erlauben - anders als normale Werte - keine parametrisierten Platzhalter
    für Bezeichner). In der Praxis wird `schema_name` in diesem Modul ausschließlich
    intern aus der Registry-ID erzeugt (nie aus direkter Nutzereingabe übernommen) - diese
    Prüfung ist die zusätzliche Absicherung dagegen, falls sich das einmal ändert."""
    if not _SCHEMA_NAME_MUSTER.fullmatch(schema_name):
        raise ValueError(f"Ungültiger Schema-Name: {schema_name!r}")

def _setze_termin_suchpfad(conn, schema_name: str) -> None:
    """Wechselt die Verbindung auf das angegebene Schema ('public' für die
    Registry-Tabelle, sonst ein Termin-Schema) - siehe Abschnitts-Kommentar oben."""
    if schema_name != "public":
        _pruefe_schema_name(schema_name)
    conn.execute(f"SET search_path TO {schema_name}")

@dataclass
class TerminInfoPostgres:
    """Eintrag für die Terminübersicht der PostgreSQL/Web-Version - das Pendant zu
    TerminInfo (SQLite) oben, ohne die dort dateibezogenen Felder (pfad/dateiname),
    dafür mit der registrierten ID und dem Schema-Namen. Der Login läuft nicht
    mehr über einen Zugangscode je Termin (siehe Abschnitt "Benutzerkonten der
    Web-Version" weiter unten) - diese Klasse trägt deshalb keinen Zugangscode mehr."""
    id: int
    schema_name: str
    verein: str | None
    ort: str | None
    datum: str | None
    anzahl_teilnehmer: int
    erstellt_am: object  # datetime, vom psycopg2-Treiber geliefert
    lesbar: bool = True  # False: die Tabellen des Termins lassen sich nicht lesen, die übrigen Angaben fehlen dann
    upload_kennung: str | None = None  # zufälliger Wert, den das Desktop-Programm beim Hochladen mitgeschickt hat

# --- Benutzerkonten der Web-Version (Login) -----------------------------------------
#
# Ursprünglich (V1) meldeten sich alle Richter/Helfer über einen einzigen, gemeinsamen
# sechsstelligen Zugangscode je Termin an (siehe _eindeutigen_zugangscode_erzeugen/
# pruefe_zugangscode_postgres in einer früheren Fassung dieser Datei - inzwischen
# entfernt). Auf ausdrücklichen Wunsch abgelöst durch echte, GLOBALE (nicht mehr an
# einen einzelnen Termin gebundene) Benutzerkonten mit Benutzername/Passwort:
#
#   - Beim allerersten Start (noch kein Konto vorhanden) richtet der Administrator sich
#     selbst mit einem frei gewählten Benutzernamen/Passwort ein (siehe gibt_es_admin/
#     admin_einrichten) - "Ersteinrichtung" in app_web.py.
#   - Danach kann der Administrator weitere Konten für Helfer/Richter anlegen
#     (benutzer_anlegen), die nur Ergebnisse eintragen dürfen (KEINE Benutzerverwaltung,
#     kein Löschen von Terminen o.ä.) - siehe app_web.py, Entscheidung "Admin + Eintragen"
#     (genau zwei Rollen, keine feinere Rechtevergabe).
#   - Weil Konten jetzt GLOBAL sind (nicht mehr an einen Termin gebunden wie vorher der
#     Zugangscode), muss nach dem Login zusätzlich ausgewählt werden, mit welchem gerade
#     veröffentlichten Termin weitergearbeitet werden soll (siehe app_web.py,
#     "/termin-waehlen" - wird übersprungen, wenn genau ein Termin offen ist).
#
# termin_registry.zugangscode (siehe verbinde_postgres_server) bleibt als Spalte
# bestehen (bereits veröffentlichte Registry-Einträge behalten ihren alten Wert), wird
# von diesem Modul aber nirgends mehr gelesen oder neu befüllt - reine Historie.
#
# Passwörter werden NIE im Klartext gespeichert, sondern über werkzeug.security
# (ohnehin schon eine Abhängigkeit von Flask, siehe requirements-web.txt) gehasht -
# keine zusätzliche pip-Abhängigkeit nötig.
_WEB_BENUTZER_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS public.web_benutzer ("
    "benutzername TEXT PRIMARY KEY, "
    "passwort_hash TEXT NOT NULL, "
    "ist_admin INTEGER NOT NULL DEFAULT 0 CHECK (ist_admin IN (0, 1)), "
    "erstellt_am TEXT NOT NULL)"
)

# QS-Fund (19./20.09.): web_benutzer.benutzername ist zwar PRIMARY KEY (schützt also vor
# exakt gleich geschriebenen Namen), pruefe_login() vergleicht beim Anmelden aber GROSS-/
# kleinschreibungs-UNABHÄNGIG (LOWER(benutzername), siehe dortiger Kommentar) - damit
# z. B. Mobilgeräte mit Autokapitalisierung nicht an der Schreibweise scheitern. Ohne
# diesen zusätzlichen, ebenfalls gross-/kleinschreibungsunabhängigen Unique-Index könnten
# zwei Konten wie "MHelfer" und "mhelfer" gleichzeitig angelegt werden - app_web.py prüft
# das zwar bereits VOR dem Anlegen (separate Python-Abfrage in admin_benutzer()), aber
# zwischen dieser Prüfung und dem eigentlichen INSERT bleibt ein kurzes Zeitfenster für
# einen echten Wettlauf zweier gleichzeitiger Anfragen - ganz analog zur
# Admin-Lösch-Race-Condition in benutzer_loeschen() weiter unten. Welches der beiden
# Konten sich dann beim Login durchsetzt, wäre von der SQL-Sortierung abhängig und für
# den Nutzer nicht nachvollziehbar. "CREATE UNIQUE INDEX ... ON (LOWER(...))" ist sowohl
# unter PostgreSQL als auch unter SQLite (ab 3.9, Ausdrucks-Indizes) identisch gültige
# Syntax - deshalb hier, wie schon bei _WEB_BENUTZER_SCHEMA, EINE gemeinsame Anweisung für
# beide Datenbanken statt einer Übersetzung je Datenbanktyp. IF NOT EXISTS sorgt dafür,
# dass auch bereits produktiv angelegte Datenbanken (ohne diesen Index) ihn beim nächsten
# verbinde_postgres_server()-Aufruf automatisch nachgerüstet bekommen.
_WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER = (
    "CREATE UNIQUE INDEX IF NOT EXISTS ix_web_benutzer_benutzername_lower "
    "ON web_benutzer (LOWER(benutzername))"
)

# --- Wer hat wann im Web eingetragen (UX-Test Web 19.11.2026, B6, Marco) --------------------------
#
# Je Teilnehmer und „Bereich“ (Disziplin für Punkte/Notiz, BEREICH_STATUS für Disqualifiziert/Abbruch)
# das Web-Konto und der Zeitpunkt der letzten Änderung. Die Tabelle liegt NUR im Termin-Schema der
# Web-Version (angelegt in erstelle_termin_postgres/oeffne_termin_postgres), nie in SCHEMA und damit nie in
# einer Termin-Datei; Veröffentlichen und Zurückholen lesen sie nicht. Kein Fremdschlüssel: Teilnehmer
# werden im Web nicht gelöscht, und ein Termin geht samt Schema (DROP SCHEMA … CASCADE). Gleiches SQL für
# SQLite (Tests) und PostgreSQL.
_WEB_AENDERUNGEN_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS web_aenderungen ("
    "teilnehmer_id INTEGER NOT NULL, "
    "bereich TEXT NOT NULL, "
    "benutzername TEXT NOT NULL, "
    "zeitpunkt TEXT NOT NULL, "
    "PRIMARY KEY (teilnehmer_id, bereich))"
)
BEREICH_STATUS = "Status"

# Wie web_aenderungen nur im Termin-Schema der Web-Version.
_WEB_BESTAETIGUNGEN_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS web_bestaetigungen ("
    "kennung TEXT PRIMARY KEY, "
    "zeitpunkt TEXT NOT NULL)"
)
_WEB_TABELLEN = {"web_aenderungen": _WEB_AENDERUNGEN_SCHEMA, "web_bestaetigungen": _WEB_BESTAETIGUNGEN_SCHEMA}


def aenderung_merken(conn, teilnehmer_id: int, bereich: str, benutzername: str, commit: bool = True) -> None:
    """Merkt Konto und Zeitpunkt (UTC) der letzten Web-Änderung eines Teilnehmers in einem Bereich."""
    conn.execute(
        "INSERT INTO web_aenderungen (teilnehmer_id, bereich, benutzername, zeitpunkt) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (teilnehmer_id, bereich) DO UPDATE SET "
        "benutzername = excluded.benutzername, zeitpunkt = excluded.zeitpunkt",
        (teilnehmer_id, bereich, benutzername, _jetzt_iso()),
    )
    if commit:
        conn.commit()


def aenderungen_lesen(conn) -> dict[int, dict[str, tuple[str, str]]]:
    """{teilnehmer_id: {bereich: (benutzername, zeitpunkt_iso)}} für den geöffneten Termin."""
    ergebnis: dict[int, dict[str, tuple[str, str]]] = {}
    for zeile in conn.execute(
            "SELECT teilnehmer_id, bereich, benutzername, zeitpunkt FROM web_aenderungen").fetchall():
        ergebnis.setdefault(zeile["teilnehmer_id"], {})[zeile["bereich"]] = (zeile["benutzername"], zeile["zeitpunkt"])
    return ergebnis


def ergebnisse_sperren(conn) -> None:
    """Sperrt bei PostgreSQL bis zum Commit alle Ergebniszeilen des Termins in fester Reihenfolge. Aufrufen, bevor
    eine Transaktion mehrere Zeilen in anderer Reihenfolge schreibt: Zwei solche Anfragen warten dann aufeinander,
    statt sich gegenseitig zu blockieren (vgl. db_disqualifikation.setze_status_mehrere). SQLite braucht das nicht."""
    if isinstance(conn, _PostgresConnection):
        conn.execute("SELECT teilnehmer_id FROM ergebnisse ORDER BY teilnehmer_id FOR UPDATE").fetchall()


def lesestand_festhalten(conn) -> None:
    """Alle folgenden Abfragen bis zum nächsten commit()/rollback() sehen denselben Stand, ohne die Richter beim Speichern
    aufzuhalten. Nur direkt nach commit() oder rollback(). SQLite (Tests) braucht das nicht."""
    if isinstance(conn, _PostgresConnection):
        conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")


def bestaetigung_verbrauchen(conn, kennung: str, aufbewahren: datetime.timedelta) -> bool:
    """Trägt `kennung` ein und liefert True, wenn sie noch nicht eingetragen war. Ohne Commit: Der Eintrag gilt
    zusammen mit dem, was der Aufrufer danach in derselben Transaktion schreibt. Einträge, die älter als
    `aufbewahren` sind, werden dabei gelöscht."""
    neu = conn.execute(
        "INSERT INTO web_bestaetigungen (kennung, zeitpunkt) VALUES (?, ?) ON CONFLICT (kennung) DO NOTHING "
        "RETURNING kennung", (kennung, _jetzt_iso())).fetchall()
    if not neu:
        return False
    ergebnisse_sperren(conn)
    grenze = (datetime.datetime.now(datetime.timezone.utc) - aufbewahren).isoformat()
    conn.execute("DELETE FROM web_bestaetigungen WHERE zeitpunkt < ?", (grenze,))
    return True


def _web_tabellen_sicherstellen(conn) -> None:
    """Legt die Web-eigenen Tabellen im aktuellen Termin-Schema an, falls eine fehlt (ältere Web-Termine). Erst
    nachsehen (to_regclass), dann anlegen und committen - wie bei web_benutzer keine DDL bei jeder
    Anfrage. Die Sperre bis zum Commit gilt für mehrere Prozesse, die das gleichzeitig tun."""
    fehlend = [schema for name, schema in _WEB_TABELLEN.items()
               if conn.execute(f"SELECT to_regclass('{name}') AS t").fetchone()["t"] is None]
    if fehlend:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('shs_web_tabellen'))").fetchall()
        for schema in fehlend:
            conn.execute(schema)
        conn.commit()


def _jetzt_iso() -> str:
    """ISO-8601-Zeitstempel (UTC) für web_benutzer.erstellt_am - bewusst als TEXT von
    Python aus gesetzt statt per DEFAULT now()/CURRENT_TIMESTAMP in der Tabellendefinition
    (die zwischen SQLite und PostgreSQL nicht identisch geschrieben werden), damit
    _WEB_BENUTZER_SCHEMA unverändert gegen beide Datenbanken läuft - genau wie SCHEMA/
    SCHEMA_POSTGRES weiter oben, nur ohne den Umweg über eine .replace()-Übersetzung."""
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def gibt_es_admin(conn) -> bool:
    """Liefert True, sobald mindestens ein Administrator-Konto existiert - Grundlage
    dafür, ob app_web.py beim Aufruf von '/' die einmalige Ersteinrichtung oder den
    normalen Login zeigt."""
    _setze_termin_suchpfad(conn, "public")
    treffer = conn.execute(
        "SELECT 1 AS vorhanden FROM web_benutzer WHERE ist_admin = 1 LIMIT 1"
    ).fetchone()
    return treffer is not None

def admin_einrichten(conn, benutzername: str, passwort: str) -> bool:
    """Richtet den ERSTEN Administrator ein (einmalige Ersteinrichtung, siehe
    gibt_es_admin) - lehnt ab (liefert False, legt nichts an), falls in der Zwischenzeit
    bereits ein Administrator existiert (z. B. zwei gleichzeitig geöffnete
    Ersteinrichtungs-Formulare), damit nie unbemerkt ein zweiter "erster" Admin
    entsteht."""
    _setze_termin_suchpfad(conn, "public")
    if gibt_es_admin(conn):
        return False
    benutzer_anlegen(conn, benutzername, passwort, ist_admin=True)
    return True

def benutzer_anlegen(conn, benutzername: str, passwort: str, ist_admin: bool = False) -> None:
    """Legt ein neues Web-Benutzerkonto an (vom Administrator über '/admin/benutzer',
    siehe app_web.py) - Benutzername muss eindeutig sein (Primärschlüssel der Tabelle,
    siehe _WEB_BENUTZER_SCHEMA, PLUS der zusätzliche Unique-Index auf LOWER(benutzername),
    siehe _WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER - schützt auch vor einer Schreibweise,
    die sich nur in Groß-/Kleinschreibung von einem vorhandenen Konto unterscheidet), sonst
    wirft dies denselben IntegrityError wie jede andere doppelt vergebene eindeutige Spalte
    in diesem Modul. app_web_verwaltung.admin_benutzer() prüft das zwar schon vorher explizit, damit
    der Admin sofort eine verständliche Fehlermeldung sieht - dieser Unique-Index ist die
    zusätzliche, race-sichere Absicherung auf Datenbankebene für den seltenen Fall zweier
    gleichzeitiger Anfragen (siehe dortiger Kommentar).

    Importiert werkzeug.security bewusst erst hier statt am Modulanfang - genau wie
    psycopg2 in verbinde_postgres_server() weiter oben: werkzeug ist nur eine
    Abhängigkeit des Web-Servers (Flask zieht es mit, siehe requirements-web.txt), die
    Desktop-Version (requirements.txt) soll sie nicht mitinstallieren müssen, obwohl sie
    dasselbe db.py-Modul importiert."""
    from werkzeug.security import generate_password_hash

    _setze_termin_suchpfad(conn, "public")
    conn.execute(
        "INSERT INTO web_benutzer (benutzername, passwort_hash, ist_admin, erstellt_am) "
        "VALUES (?, ?, ?, ?)",
        (benutzername.strip(), generate_password_hash(passwort), 1 if ist_admin else 0, _jetzt_iso()),
    )
    conn.commit()

#: Mindestlänge für Passwörter der Web-Version (Formulare in app_web.py, Fenster im Desktop-Programm).
PASSWORT_MINDESTLAENGE = 8

def admin_passwort_setzen(conn, benutzername: str, passwort: str) -> bool:
    """Setzt ein neues Passwort für ein VORHANDENES Administrator-Konto (Container-Verwaltung im
    Desktop-Programm, Marco 25.12.2026: Passwort vergessen). False, wenn es kein solches Konto gibt;
    legt nie eines an und macht keines zum Administrator. Mit dem neuen Hash ändert sich die
    Kontokennung (_konto_kennung): Bestehende Sitzungen und API-Token des Kontos gelten nicht mehr."""
    from werkzeug.security import generate_password_hash

    if len(passwort) < PASSWORT_MINDESTLAENGE:
        raise ValueError(f"Das Passwort muss mindestens {PASSWORT_MINDESTLAENGE} Zeichen lang sein.")
    _setze_termin_suchpfad(conn, "public")
    # benutzername ist der Primärschlüssel: höchstens eine Zeile. RETURNING statt rowcount, das der
    # PostgreSQL-Wrapper nicht kennt.
    geaendert = conn.execute(
        "UPDATE web_benutzer SET passwort_hash = ? WHERE benutzername = ? AND ist_admin = 1 RETURNING benutzername",
        (generate_password_hash(passwort), benutzername),
    ).fetchall()
    conn.commit()
    return len(geaendert) == 1

def benutzer_loeschen(conn, benutzername: str) -> None:
    """Löscht ein Web-Benutzerkonto. Verhindert dabei, dass der LETZTE verbleibende
    Administrator gelöscht wird (sonst gäbe es niemanden mehr, der neue Konten anlegen
    oder die Ersteinrichtung erneut durchlaufen könnte, ohne direkt in der Datenbank zu
    hantieren) - wirft in diesem Fall ValueError, ganz analog zur Schema-Namen-Prüfung
    in _pruefe_schema_name weiter oben.

    Sperrt bei PostgreSQL vor dem Zählen ALLE Admin-Zeilen (SELECT ... FOR UPDATE) - ohne
    das könnten zwei gleichzeitige Löschversuche (z. B. zwei Administratoren, die im
    selben Moment je ihr eigenes Konto löschen) beide unabhängig "es gibt noch 2 Admins"
    sehen, bevor einer committet, und am Ende gemeinsam 0 statt mindestens 1
    Administrator übrig lassen - eine sperrfreie COUNT(*)-Prüfung allein reicht dafür
    NICHT, da ein reiner lesender Zugriff unter PostgreSQLs Standard-Isolationsstufe
    (READ COMMITTED) keine anderen Transaktionen blockiert (QS-Review 19./20.09.). Für
    SQLite (nur in Tests relevant - web_benutzer existiert produktiv ausschließlich in
    der PostgreSQL-Variante, siehe verbinde_postgres_server) gibt es kein FOR UPDATE und
    keine echte Nebenläufigkeit auf derselben Verbindung. Bewusst POSITIV auf
    _PostgresConnection geprüft statt negativ auf sqlite3.Connection (wie in
    _vorhandene_spalten() weiter oben) - test_app_web.py lässt db.verbinde_postgres_server
    für seine SQLite-Testdatei durch einen eigenen, NICHT-sqlite3.Connection-Test-Wrapper
    (_NichtSchliessendeVerbindung) ersetzen, der aber ebenfalls kein FOR UPDATE kann."""
    _setze_termin_suchpfad(conn, "public")
    zeile = conn.execute(
        "SELECT ist_admin FROM web_benutzer WHERE benutzername = ?", (benutzername,)
    ).fetchone()
    if zeile is None:
        return
    if zeile["ist_admin"]:
        if isinstance(conn, _PostgresConnection):
            conn.execute("SELECT benutzername FROM web_benutzer WHERE ist_admin = 1 FOR UPDATE")
        anzahl_admins = conn.execute(
            "SELECT COUNT(*) AS anzahl FROM web_benutzer WHERE ist_admin = 1"
        ).fetchone()["anzahl"]
        if anzahl_admins <= 1:
            raise ValueError("Der letzte verbleibende Administrator kann nicht gelöscht werden.")
    conn.execute("DELETE FROM web_benutzer WHERE benutzername = ?", (benutzername,))
    conn.commit()

def liste_benutzer(conn) -> list[dict]:
    """Für die Benutzerverwaltung ('/admin/benutzer', nur für Administratoren
    sichtbar) - alphabetisch nach Benutzername, OHNE die Passwort-Hashes (die Ansicht
    braucht sie nicht, unnötig sensible Daten unnötig weiterzureichen)."""
    _setze_termin_suchpfad(conn, "public")
    zeilen = conn.execute(
        "SELECT benutzername, ist_admin, erstellt_am FROM web_benutzer ORDER BY benutzername"
    ).fetchall()
    return [
        {"benutzername": z["benutzername"], "ist_admin": bool(z["ist_admin"]), "erstellt_am": z["erstellt_am"]}
        for z in zeilen
    ]

def benutzer_stand(conn, benutzername: str) -> dict | None:
    """Liefert den AKTUELLEN Stand eines Web-Benutzerkontos ({"benutzername": ...,
    "ist_admin": bool}) oder None, falls das Konto nicht (mehr) existiert - anders als
    pruefe_login() OHNE Passwort-Prüfung, dient also nicht dem Login selbst, sondern der
    Re-Validierung einer bereits bestehenden Session (siehe
    app_web_basis._aktueller_benutzer_oder_redirect()).

    QS-Fund (21.09.): _login_erforderlich/_admin_erforderlich/_termin_erforderlich in
    app_web.py prüften bisher nur den in der (signierten, aber sonst ungeprüften)
    Session hinterlegten Stand - löschte ein Administrator währenddessen das Konto eines
    anderen angemeldeten Nutzers, blieb dessen Session bis zum Abmelden/Sitzungsablauf
    voll nutzbar, ggf. sogar mit Admin-Rechten. Jede Anfrage re-validiert deshalb jetzt
    gegen diese Funktion.

    Analog zu liste_benutzer()/pruefe_login() implementiert (LOWER()-Vergleich wie beim
    Login, _setze_termin_suchpfad(conn, "public") nicht vergessen - web_benutzer liegt
    immer im "public"-Schema, unabhängig davon, auf welches Termin-Schema die Verbindung
    zuvor ggf. gewechselt war)."""
    _setze_termin_suchpfad(conn, "public")
    zeile = conn.execute(
        "SELECT benutzername, ist_admin, passwort_hash, erstellt_am FROM web_benutzer "
        "WHERE LOWER(benutzername) = LOWER(?)",
        (benutzername.strip(),),
    ).fetchone()
    if zeile is None:
        return None
    return {"benutzername": zeile["benutzername"], "ist_admin": bool(zeile["ist_admin"]),
            "kennung": _konto_kennung(zeile)}

def _konto_kennung(zeile) -> str:
    """Sicherheitsprüfung 03.10.2026, C-1: Fingerabdruck EINES konkreten Kontos für die
    Session. Der Benutzername allein reichte nicht - wurde ein Konto gelöscht und unter
    demselben Namen neu angelegt (ggf. als Administrator), übernahm ein altes Cookie dessen
    Rechte. Erstellzeit und (zufällig gesalzener) Passwort-Hash ändern sich bei jeder
    Neuanlage und bei jedem Passwortwechsel; gespeichert wird nur dieser Hash-Wert, nicht
    der Passwort-Hash selbst."""
    roh = f"{zeile['benutzername'].lower()}|{zeile['erstellt_am']}|{zeile['passwort_hash']}"
    return hashlib.sha256(roh.encode("utf-8")).hexdigest()[:32]

# Dummy-Passwort-Hash für den Timing-Seitenkanal-Schutz in pruefe_login() unten - EINMALIG
# lazy (beim ersten pruefe_login()-Aufruf, nicht bei jedem einzelnen) berechnet und dann
# wiederverwendet, nicht bereits hier auf Modulebene: werkzeug.security wird in diesem
# Modul bewusst erst innerhalb der jeweiligen Funktion importiert (siehe Begründung in
# benutzer_anlegen()), damit die Desktop-Version (die dieses Modul ebenfalls importiert,
# aber kein Flask/werkzeug installiert hat) nicht plötzlich davon abhängt. Der zufällige
# Klartext dahinter spielt keine Rolle - es wird nie ein echtes Passwort damit verglichen,
# nur die Rechenzeit von check_password_hash() an den "bekannter Benutzername"-Fall
# angeglichen (siehe pruefe_login()).
_DUMMY_PASSWORT_HASH: str | None = None

def pruefe_login(conn, benutzername: str, passwort: str) -> dict | None:
    """Prüft Benutzername/Passwort gegen web_benutzer und liefert bei Erfolg
    {"benutzername": ..., "ist_admin": bool}, sonst None - Grundlage für den Login in
    app_web.py. Absichtlich IMMER derselbe Rückgabeweg bei unbekanntem Benutzernamen wie
    bei falschem Passwort (kein 'Benutzer nicht gefunden' vs. 'Passwort falsch'), damit
    sich über die Fehlermeldung keine vorhandenen Benutzernamen erraten lassen. Importiert
    werkzeug.security bewusst erst hier - siehe Begründung in benutzer_anlegen().

    QS-Fund (21.09.): bei unbekanntem Benutzernamen wurde check_password_hash() (teures
    PBKDF2) bisher gar nicht erst aufgerufen, bei bekanntem Benutzernamen (falsches
    Passwort) dagegen schon - die Antwortzeit unterschied sich dadurch messbar und hätte
    sich zum Erraten gültiger Benutzernamen ausnutzen lassen (Timing-Seitenkanal). Deshalb
    jetzt IMMER genau ein check_password_hash()-Aufruf, bei unbekanntem Benutzernamen
    gegen den oben einmalig erzeugten Dummy-Hash - dessen Ergebnis wird verworfen (führt
    ohnehin zu None über den zeile-is-None-Zweig), nur die Rechenzeit soll angeglichen
    werden.

    Der Vergleich läuft über LOWER() auf beiden Seiten, GROSS-/Kleinschreibung beim
    Benutzernamen spielt also keine Rolle (Passwörter bleiben dagegen wie gespeichert
    GROSS-/kleinschreibungsempfindlich) - ohne das würden z. B. Mobilgeräte, die den
    ersten Buchstaben eines Textfelds automatisch groß schreiben ("Autokapitalisierung"),
    beim Anmelden leicht einen ansonsten korrekten Benutzernamen ablehnen, nur weil er beim
    Anlegen des Kontos anders geschrieben wurde als beim späteren Anmelden."""
    from werkzeug.security import check_password_hash, generate_password_hash

    global _DUMMY_PASSWORT_HASH
    if _DUMMY_PASSWORT_HASH is None:
        _DUMMY_PASSWORT_HASH = generate_password_hash(secrets.token_hex(32))

    _setze_termin_suchpfad(conn, "public")
    zeile = conn.execute(
        "SELECT benutzername, passwort_hash, ist_admin, erstellt_am FROM web_benutzer "
        "WHERE LOWER(benutzername) = LOWER(?)",
        (benutzername.strip(),),
    ).fetchone()
    if zeile is None:
        check_password_hash(_DUMMY_PASSWORT_HASH, passwort)  # Ergebnis verworfen, siehe Docstring oben
        return None
    if not check_password_hash(zeile["passwort_hash"], passwort):
        return None
    return {"benutzername": zeile["benutzername"], "ist_admin": bool(zeile["ist_admin"]),
            "kennung": _konto_kennung(zeile)}

def verbinde_postgres_server(dsn: str, password: str | None = None) -> _PostgresConnection:
    """Öffnet eine Verbindung zum gemeinsam genutzten PostgreSQL-Server für die
    Terminverwaltung (anlegen/auflisten/öffnen/löschen, siehe die Funktionen unten) - das
    Pendant zum Anzeigen der Terminübersicht beim Programmstart der Desktop-Version
    (termine_ordner()/liste_termine()). Legt bei Bedarf die Registry-Tabelle sowie die
    Benutzerverwaltung (siehe Abschnitt "Benutzerkonten der Web-Version" weiter unten) an.

    Importiert psycopg2 bewusst erst hier statt am Modulanfang - siehe init_db_postgres()
    weiter oben für die Begründung.

    dsn: vollständiger PostgreSQL-Verbindungsstring (ohne Bezug zu einem bestimmten
    Termin - die Datenbank selbst wird von allen Terminen gemeinsam genutzt, siehe
    Abschnitts-Kommentar oben), z. B. "postgresql://benutzer:passwort@host:5432/shs".
    password: optional getrennt übergebenes Passwort (Sicherheitshinweis H-3, Secret-Datei
    statt Passwort im DSN, siehe app_web_basis.geheimnis_lesen). psycopg2 führt es mit dem DSN
    zusammen; Sonderzeichen müssen dann nicht URL-kodiert werden.
    """
    import psycopg2
    import psycopg2.extras

    extra = {"password": password} if password else {}
    roh_verbindung = psycopg2.connect(dsn, cursor_factory=psycopg2.extras.RealDictCursor, **extra)
    conn = _PostgresConnection(roh_verbindung)
    # Die Einrichtung (Registry-Tabelle, nachgerüstete Spalte, Benutzertabelle samt Index)
    # läuft nur noch, wenn im Systemkatalog tatsächlich etwas fehlt - also praktisch nur
    # beim allerersten Start gegen eine neue Datenbank. Vorher lief sie bei JEDER
    # Verbindung (= jeder Web-Anfrage): "ALTER TABLE ... ADD COLUMN IF NOT EXISTS" braucht
    # aber auch dann eine exklusive Sperre auf termin_registry, wenn die Spalte längst
    # existiert, und "CREATE INDEX IF NOT EXISTS" eine Sperre, die mit laufenden
    # Schreibzugriffen auf web_benutzer kollidiert - eine andere, noch offene Transaktion
    # ließ den Verbindungsaufbau dadurch unbegrenzt warten (Befund aus der Codex-
    # Architekturprüfung vom 27.09.2026, siehe Fortschritt.md). Die reine Katalogabfrage
    # braucht keine Tabellensperren.
    stand = conn.execute(
        "SELECT to_regclass('public.termin_registry') IS NOT NULL AS registry, "
        "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = 'termin_registry' AND column_name = 'zugangscode') AS zugangscode, "
        "EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
        "AND table_name = 'termin_registry' AND column_name = 'upload_kennung') AS upload_kennung, "
        "to_regclass('public.web_benutzer') IS NOT NULL AS benutzer, "
        "to_regclass('public.ix_web_benutzer_benutzername_lower') IS NOT NULL AS benutzer_index"
    ).fetchone()
    if not stand["registry"]:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS public.termin_registry ("
            "id INTEGER PRIMARY KEY, schema_name TEXT NOT NULL UNIQUE, "
            "zugangscode TEXT, upload_kennung TEXT, "
            "erstellt_am TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
    elif not stand["zugangscode"]:
        # Bereits vor der Zugangscode-Einführung angelegte Registry-Tabellen bekommen die
        # Spalte hier nachgerüstet - dasselbe Prinzip wie _migriere_veranstaltung_spalten()
        # für einzelne Termine, hier aber genügt eine einzelne feste ALTER-Anweisung, da es
        # nur um eine einzige, unabhängige Spalte ohne Constraints geht.
        conn.execute("ALTER TABLE public.termin_registry ADD COLUMN IF NOT EXISTS zugangscode TEXT")
    if stand["registry"] and not stand["upload_kennung"]:
        conn.execute("ALTER TABLE public.termin_registry ADD COLUMN IF NOT EXISTS upload_kennung TEXT")
    if not stand["benutzer"]:
        conn.execute(_WEB_BENUTZER_SCHEMA)
    if not stand["benutzer_index"]:
        conn.execute(_WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER)
    conn.commit()
    return conn

def erstelle_termin_postgres(conn, upload_kennung: str | None = None) -> TerminInfoPostgres:
    """Legt einen neuen, leeren Termin als eigenes PostgreSQL-Schema an (Postgres-Pendant
    zu einer neuen, leeren Termin-Datei bei der SQLite-Desktop-Version) - Isolation und
    spätere gezielte Löschbarkeit bleiben dadurch erhalten (siehe loesche_termin_postgres
    unten). Enthält danach dieselben (leeren) Tabellen wie init_db()/init_db_postgres().
    Verein/Ort/Datum werden anschließend ganz normal über set_veranstaltung() gesetzt,
    NACHDEM mit oeffne_termin_postgres() auf das neue Schema gewechselt wurde (hier noch
    None, wie bei einer frisch angelegten SQLite-Termin-Datei vor dem ersten Ausfüllen).

    Die Schema-ID kommt aus einer eigenen Sequenz statt aus der Registry-Tabelle selbst
    (die 'id' dort könnte sonst erst NACH dem Einfügen der Zeile bekannt sein, obwohl der
    Schema-Name - der ja von der ID abhängt - schon beim Einfügen gebraucht wird). Eine
    Sequenz vergibt zudem nie zweimal denselben Wert, auch nicht nach einem Löschen - ein
    neuer Termin bekommt also nie versehentlich den Schema-Namen eines zuvor gelöschten.

    Bekommt KEINEN Zugangscode mehr zugewiesen - der Login läuft über die globalen
    Benutzerkonten (siehe Abschnitt "Benutzerkonten der Web-Version" weiter oben); nach
    dem Login wird der Termin stattdessen über '/termin-waehlen' in app_web.py
    ausgewählt."""
    _setze_termin_suchpfad(conn, "public")
    conn.execute("CREATE SEQUENCE IF NOT EXISTS termin_registry_id_seq")
    neue_id = conn.execute("SELECT nextval('termin_registry_id_seq') AS id").fetchone()["id"]
    schema_name = f"termin_{neue_id}"
    conn.execute(
        "INSERT INTO termin_registry (id, schema_name, upload_kennung) VALUES (?, ?, ?)",
        (neue_id, schema_name, upload_kennung),
    )
    conn.execute(f"CREATE SCHEMA {schema_name}")
    _setze_termin_suchpfad(conn, schema_name)
    _richte_schema_im_aktuellen_suchpfad_ein(conn)
    for schema in _WEB_TABELLEN.values():  # nur im Web (B6), nicht Teil von SCHEMA
        conn.execute(schema)
    zeile = conn.execute(
        "SELECT erstellt_am FROM public.termin_registry WHERE id = ?", (neue_id,)
    ).fetchone()
    _setze_termin_suchpfad(conn, "public")
    return TerminInfoPostgres(
        id=neue_id, schema_name=schema_name, verein=None, ort=None, datum=None,
        anzahl_teilnehmer=0, erstellt_am=zeile["erstellt_am"], upload_kennung=upload_kennung,
    )

def oeffne_termin_postgres(conn, schema_name: str) -> None:
    """Wechselt die Verbindung auf das Schema eines bestehenden Termins (Postgres-Pendant
    zum Öffnen einer Termin-Datei bei der SQLite-Desktop-Version) und führt dabei - genau
    wie init_db()/init_db_postgres() - die Migrationen erneut aus, damit auch ein älterer
    Termin automatisch auf den aktuellen Stand gebracht wird. Alle übrigen Funktionen in
    diesem Modul (add_teilnehmer, eintragen_ergebnis, berechne_auswertung, ...) arbeiten
    danach ganz normal auf `conn` weiter - bis zum nächsten Wechsel (ein erneuter Aufruf
    hier, oder _setze_termin_suchpfad(conn, "public") für die Registry-Funktionen)."""
    _setze_termin_suchpfad(conn, schema_name)
    _migriere_veranstaltung_spalten(conn)
    _migriere_teilnehmer_spalten(conn)
    _migriere_ergebnisse_spalten(conn)
    _migriere_zeitplan_spalten(conn)
    _web_tabellen_sicherstellen(conn)

def liste_termine_postgres(conn) -> list[TerminInfoPostgres]:
    """Postgres-Pendant zu liste_termine() (SQLite) - ein Registry-Eintrag entspricht
    dabei einer Datei im Termine-Ordner. Für jeden registrierten Termin wird kurz auf
    dessen Schema gewechselt, um Verein/Ort/Datum/Teilnehmerzahl zu lesen - genau die
    gleiche Vorgehensweise wie bei liste_termine(), das jede Datei kurz öffnet. Neueste
    zuerst (nach Datum, wie liste_termine(); am selben Datum der zuletzt hochgeladene, nach der
    Nummer statt nach dem Schema-Namen, sonst stünde termin_9 vor termin_10)."""
    _setze_termin_suchpfad(conn, "public")
    eintraege = conn.execute(
        "SELECT id, schema_name, erstellt_am, upload_kennung FROM termin_registry ORDER BY erstellt_am"
    ).fetchall()
    ergebnisse: list[TerminInfoPostgres] = []
    for eintrag in eintraege:
        conn.execute("SAVEPOINT termin_lesen")
        try:
            ergebnisse.append(_termin_postgres_lesen(conn, eintrag))
        except Exception as fehler:
            if not _termin_tabellen_unlesbar(fehler):
                raise  # vorübergehend (Sperre, Verbindung weg) oder ein Programmfehler: sagt nichts über den Termin
            # Löscht gerade jemand anderes diesen Termin, sind seine Tabellen beim Lesen weg: dann auslassen. Sonst
            # steht er als nicht lesbar in der Liste und nimmt die übrigen Termine nicht mit.
            conn.execute("ROLLBACK TO SAVEPOINT termin_lesen")
            if conn.execute("SELECT 1 AS vorhanden FROM public.termin_registry WHERE schema_name = ?",
                            (eintrag["schema_name"],)).fetchone() is not None:
                logging.getLogger(__name__).exception("Termin %s ist nicht lesbar", eintrag["schema_name"])
                ergebnisse.append(TerminInfoPostgres(
                    id=eintrag["id"], schema_name=eintrag["schema_name"], verein=None, ort=None, datum=None,
                    anzahl_teilnehmer=0, erstellt_am=eintrag["erstellt_am"], lesbar=False,
                    upload_kennung=eintrag["upload_kennung"]))
        conn.execute("RELEASE SAVEPOINT termin_lesen")
    _setze_termin_suchpfad(conn, "public")
    ergebnisse.sort(key=lambda t: (t.datum or "", t.id), reverse=True)
    return ergebnisse

def _termin_tabellen_unlesbar(fehler: Exception) -> bool:
    """Heißt der Fehler, dass Tabellen des Termins fehlen oder nicht lesbar sind? Nach SQLSTATE: 42 (Tabelle oder Spalte
    fehlt, keine Rechte), 3F (Schema fehlt), 58 (Datei der Tabelle fehlt oder ist nicht lesbar), XX001/XX002 (beschädigt).
    KeyError: Spalte der Veranstaltung fehlt; ValueError: ungültiger Schema-Name in der Registry."""
    code = getattr(fehler, "pgcode", None) or ""
    return code.startswith(("42", "3F", "58")) or code in ("XX001", "XX002") or (
        not code and isinstance(fehler, (KeyError, ValueError)))

def termin_aus_registry(conn, schema_name: str) -> TerminInfoPostgres | None:
    """Ein registrierter Termin, ohne seine Tabellen zu lesen (deshalb ohne Angaben und lesbar=False), oder None. Zum
    Löschen, wenn liste_termine_postgres scheitert."""
    _setze_termin_suchpfad(conn, "public")
    eintrag = conn.execute(
        "SELECT id, schema_name, erstellt_am FROM termin_registry WHERE schema_name = ?", (schema_name,)).fetchone()
    return None if eintrag is None else TerminInfoPostgres(
        id=eintrag["id"], schema_name=eintrag["schema_name"], verein=None, ort=None, datum=None, anzahl_teilnehmer=0,
        erstellt_am=eintrag["erstellt_am"], lesbar=False)

def _termin_postgres_lesen(conn, eintrag) -> TerminInfoPostgres:
    """Angaben zu einem Registry-Eintrag aus dessen Schema (für liste_termine_postgres)."""
    schema_name = eintrag["schema_name"]
    _setze_termin_suchpfad(conn, schema_name)
    v = conn.execute("SELECT * FROM veranstaltung WHERE id = 1").fetchone()
    # UX-Test 2026-11, T14: nur Teilnehmende wie am Desktop (TerminInfo.teilnehmend). Der
    # Web-Export überträgt „keine Teilnahme“ ohnehin nicht, gezählt wird trotzdem ausdrücklich.
    # Ein seit dem 02.10.2026 nie geöffnetes Schema hat die Spalte noch nicht (migriert wird
    # erst in oeffne_termin_postgres) - dann wie bisher alle (Verifikation B7).
    bedingung = (" WHERE COALESCE(keine_teilnahme, 0) = 0"
                 if "keine_teilnahme" in _vorhandene_spalten(conn, "teilnehmer") else "")
    anzahl = conn.execute(f"SELECT COUNT(*) AS anzahl FROM teilnehmer{bedingung}").fetchone()["anzahl"]
    conn.execute("SELECT teilnehmer_id FROM ergebnisse LIMIT 1").fetchall()  # fehlt sie, ist der Termin nicht lesbar
    return TerminInfoPostgres(
        id=eintrag["id"], schema_name=schema_name,
        verein=v["verein"] if v else None, ort=v["ort"] if v else None,
        datum=v["datum"] if v else None, anzahl_teilnehmer=anzahl,
        erstellt_am=eintrag["erstellt_am"], upload_kennung=eintrag["upload_kennung"],
    )

def loesche_termin_postgres(conn, schema_name: str) -> bool:
    """Löscht einen Termin vollständig und gezielt (Postgres-Pendant zum Löschen einer
    Termin-Datei bei der SQLite-Desktop-Version - siehe Grobkonzept: aus
    Datenschutzgründen ausdrücklich geforderte, gezielte Löschmöglichkeit, ohne andere
    Termine zu berühren). DROP SCHEMA ... CASCADE entfernt dabei alle Tabellen/Daten
    dieses einen Termins auf einen Schlag.

    Liefert False, wenn der Termin schon weg war. Der Registry-Eintrag geht zuerst: Seine Zeilensperre lässt einen
    zweiten, der gleichzeitig löscht, warten; er findet danach nichts mehr vor. Die Verbindung darf vorher keine
    Tabellen des Termins gelesen haben (sonst vorher rollback()), zwei Löschende könnten sich sonst gegenseitig sperren."""
    _pruefe_schema_name(schema_name)
    _setze_termin_suchpfad(conn, "public")
    geloescht = conn.execute(
        "DELETE FROM termin_registry WHERE schema_name = ? RETURNING schema_name", (schema_name,)
    ).fetchone() is not None
    conn.execute(f"DROP SCHEMA IF EXISTS {schema_name} CASCADE")
    conn.commit()
    return geloescht

def _termin_exklusiv_sperren(conn, schema_name: str) -> bool:
    """Sperrt den Termin bis zum Ende der Transaktion für alle anderen und wechselt auf sein Schema; False, wenn er nicht
    (mehr) registriert ist. Zuerst die Zeile der Registry wie in loesche_termin_postgres, dann die Tabellen. Wartet nur
    kurz: Speichert gerade ein Richter, gibt die Sperre nach, bevor PostgreSQL einen von beiden abbricht."""
    # Nach dem Warten auf die Sperre müssen die folgenden Abfragen sehen, was andere inzwischen gespeichert haben. Das ist die
    # Vorgabe von PostgreSQL, hängt so aber nicht von der Einstellung des Servers ab. Muss die erste Anweisung sein.
    conn.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
    _setze_termin_suchpfad(conn, "public")
    conn.execute("SET LOCAL lock_timeout = '500ms'")
    if not conn.execute("SELECT schema_name FROM termin_registry WHERE schema_name = ? FOR UPDATE",
                        (schema_name,)).fetchall():
        return False
    _setze_termin_suchpfad(conn, schema_name)
    conn.execute("LOCK TABLE teilnehmer, ergebnisse IN ACCESS EXCLUSIVE MODE")
    return True

def loesche_termin_wenn_unveraendert(conn, schema_name: str, pruefwert: str, berechnen) -> str:
    """Löscht den Termin nur, wenn `berechnen(conn)` unter der Sperre noch `pruefwert` liefert. Prüfen und Löschen stehen in
    einer Transaktion: Was ein Richter bis dahin gespeichert hat, zählt mit, danach kann er nichts mehr eintragen.

    Liefert „geloescht“, „geaendert“, „weg“ (gibt es nicht mehr) oder „belegt“ (jemand speichert gerade); außer bei
    „geloescht“ ist nichts verändert. `berechnen` darf nicht committen, sonst wäre die Sperre weg."""
    _pruefe_schema_name(schema_name)
    conn.rollback()  # Lesesperren aus früheren Abfragen freigeben
    try:
        if not _termin_exklusiv_sperren(conn, schema_name):
            conn.rollback()
            return "weg"
        if berechnen(conn) != pruefwert:
            conn.rollback()
            return "geaendert"
        return "geloescht" if loesche_termin_postgres(conn, schema_name) else "weg"
    except Exception as fehler:
        conn.rollback()
        if getattr(fehler, "pgcode", None) in ("55P03", "40P01"):  # Sperre nicht bekommen, gegenseitige Sperre
            return "belegt"
        raise
