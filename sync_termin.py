#!/usr/bin/env python3
"""
Kommandozeilen-Werkzeug zum Austausch EINES Termins zwischen der lokalen
SQLite-Desktop-Datei und der gemeinsam genutzten PostgreSQL-Datenbank der
Web-Version - siehe db.exportiere_termin_nach_postgres()/
db.importiere_ergebnisse_aus_postgres() für die eigentliche Logik sowie app_web.py für
den Web-Server selbst.

Ablauf am Prüfungstag:

  1. Termin wie bisher in der Desktop-Version anlegen und vorbereiten (Teilnehmer,
     Zeitplan, ...).
  2. VOR der Prüfung: `python sync_termin.py export <Termin-Datei> --dsn <Postgres-DSN>`
     veröffentlicht den Termin als eigenen PostgreSQL-Termin - er taucht danach in der
     Termin-Auswahl der Web-Oberfläche auf (siehe unten, kein Zugangscode mehr nötig: der
     Login läuft über die Benutzerkonten, die der Administrator einmalig einrichtet bzw.
     unter "Benutzer verwalten" anlegt).
  3. Die Richter melden sich mit ihrem Benutzernamen/Passwort an der Web-Oberfläche
     (app_web.py) an, wählen (falls mehr als ein Termin offen ist) den richtigen Termin
     aus und tragen währenddessen gleichzeitig Ergebnisse ein.
  4. NACH der Prüfung: `python sync_termin.py import <Schema-Name> <Termin-Datei>
     --dsn <Postgres-DSN>` holt die eingetragenen Ergebnisse zurück in dieselbe
     Termin-Datei (Zuordnung über die Startnummer, haben beide geändert, gilt der Wert der Richter) - danach laufen
     PDF-Export/Auswertung/Zeitplan wie gewohnt in der Desktop-Version weiter.

Beispiele (empfohlen: Verbindungsstring ohne Passwort über die Umgebungsvariable
SHS_POSTGRES_DSN, das Passwort getrennt über PGPASSWORD - siehe README_CONTAINER.md):
  Windows (PowerShell):  $env:SHS_POSTGRES_DSN = "postgresql://shs@localhost:5432/shs"
                         $env:PGPASSWORD = (Get-Content secrets/db_passwort.txt -Raw).Trim()
  Linux/macOS:           export SHS_POSTGRES_DSN="postgresql://shs@localhost:5432/shs"
                         export PGPASSWORD="$(cat secrets/db_passwort.txt)"
  python sync_termin.py export Herbstpruefung_2026.sqlite
  python sync_termin.py import termin_3 Herbstpruefung_2026.sqlite

--dsn ist weiterhin möglich, z. B. --dsn "postgresql://user@host/db" mit dem Passwort in
PGPASSWORD bzw. einer .pgpass-Datei. Sicherheitsprüfung 03.10.2026, S-10: Ein PASSWORT direkt
in --dsn ist für andere Benutzer desselben Rechners in der Prozessliste sichtbar und landet in
der Befehlshistorie - das Werkzeug warnt dann.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from urllib.parse import parse_qs, urlsplit

import db


def dsn_enthaelt_passwort(dsn: str) -> bool:
    """S-10: True, wenn der Verbindungsstring ein Passwort enthält - als URL
    (postgresql://user:passwort@host/db) oder als Schlüssel-Wert-Paar (password=...)."""
    if "://" in dsn:
        try:
            teile = urlsplit(dsn)
            # libpq erlaubt das Passwort auch als Parameter: postgresql://u@h/db?password=...
            return bool(teile.password) or "password" in {k.lower() for k in parse_qs(teile.query)}
        except ValueError:
            return False
    return re.search(r"(^|\s)password\s*=", dsn, re.IGNORECASE) is not None


def _postgres_dsn(uebergeben: str | None) -> str:
    if uebergeben and dsn_enthaelt_passwort(uebergeben):
        print(
            "Hinweis: Das Passwort in --dsn ist für andere Benutzer dieses Rechners in der "
            "Prozessliste sichtbar und steht in der Befehlshistorie. Besser den "
            "Verbindungsstring über die Umgebungsvariable SHS_POSTGRES_DSN übergeben "
            "(siehe python sync_termin.py --help).",
            file=sys.stderr,
        )
    dsn = uebergeben or os.environ.get("SHS_POSTGRES_DSN")
    if not dsn:
        print(
            "Kein PostgreSQL-Verbindungsstring angegeben (weder als Argument noch über "
            "SHS_POSTGRES_DSN).",
            file=sys.stderr,
        )
        sys.exit(1)
    return dsn


def _termin_datei_pruefen(sqlite_pfad: str) -> None:
    """Beendet das Werkzeug, wenn es die Termin-Datei nicht gibt: init_db() legte sonst eine leere an, und bei einem
    Tippfehler im Pfad stand ein leerer Termin im Web (QS-Prüfung 02.01.2027)."""
    if not os.path.isfile(sqlite_pfad):
        print(f"Die Termin-Datei gibt es nicht: {sqlite_pfad}", file=sys.stderr)
        sys.exit(1)


def _export(sqlite_pfad: str, postgres_dsn: str | None) -> None:
    _termin_datei_pruefen(sqlite_pfad)
    dsn = _postgres_dsn(postgres_dsn)
    sqlite_conn = db.init_db(sqlite_pfad)
    postgres_conn = db.verbinde_postgres_server(dsn)
    try:
        try:
            termin = db.exportiere_termin_nach_postgres(sqlite_conn, postgres_conn)
        except db.AngabenUnzulaessig as fehler:
            print(fehler, file=sys.stderr)
            sys.exit(1)
        try:
            db.basis_nach_export(sqlite_conn, postgres_conn, termin)
        except Exception as fehler:  # noqa: BLE001 - veröffentlicht ist der Termin trotzdem
            print(f"Hinweis: Der veröffentlichte Stand ließ sich nicht in der Termin-Datei merken ({type(fehler).__name__}). Beim "
                  "ersten Zurückholen gilt deshalb der Stand aus dem Web.", file=sys.stderr)
    finally:
        sqlite_conn.close()
        postgres_conn.close()

    print(f"Termin veröffentlicht: Schema '{termin.schema_name}', {termin.anzahl_teilnehmer} Teilnehmer.")
    print()
    print("  Ab sofort in der Termin-Auswahl der Web-Oberfläche wählbar (nach Anmeldung")
    print("  mit einem Benutzerkonto - siehe README_CONTAINER.md, 'Benutzerkonten').")
    print()
    print("Zum Zurückholen der Ergebnisse nach der Prüfung:")
    print(f"  python sync_termin.py import {termin.schema_name} {sqlite_pfad} --dsn <Postgres-DSN>")


def _import(postgres_dsn: str | None, schema_name: str, sqlite_pfad: str) -> None:
    _termin_datei_pruefen(sqlite_pfad)
    dsn = _postgres_dsn(postgres_dsn)
    postgres_conn = db.verbinde_postgres_server(dsn)
    sqlite_conn = db.init_db(sqlite_pfad)
    try:
        bericht = db.importiere_ergebnisse_aus_postgres(postgres_conn, schema_name, sqlite_conn)
    finally:
        postgres_conn.close()
        sqlite_conn.close()

    # „aktualisiert“ zählt nur Teilnehmer mit einer Änderung in der Datei (UX-Test Web U9); Text wie im
    # Desktop-Bericht und in der Web-Verwaltung.
    print(f"{bericht.aktualisiert} Teilnehmer geändert, {bericht.unveraendert} unverändert.")
    if bericht.notizen_uebernommen:
        print(f"{bericht.notizen_uebernommen} Notiz(en) zum Bewertungsbogen übernommen.")
    if bericht.notizen_geloescht:
        print(f"{bericht.notizen_geloescht} Notiz(en) im Web gelöscht und in der Datei entfernt.")
    if bericht.skizzen_uebernommen:
        print(f"{bericht.skizzen_uebernommen} Skizzen-Angabe(n) (Position des Gegenstands) übernommen.")
    for titel, zeilen in bericht.abschnitte():
        print(titel)
        for zeile in zeilen:
            print(f"  {zeile}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    unterbefehle = parser.add_subparsers(dest="befehl", required=True)

    export_parser = unterbefehle.add_parser(
        "export", help="Termin aus einer .sqlite-Datei nach PostgreSQL veröffentlichen"
    )
    export_parser.add_argument("sqlite_pfad", help="Pfad zur bestehenden Termin-Datei (.sqlite)")
    export_parser.add_argument(
        "--dsn", dest="postgres_dsn", help="PostgreSQL-Verbindungsstring (sonst SHS_POSTGRES_DSN)"
    )

    import_parser = unterbefehle.add_parser(
        "import", help="Ergebnisse aus PostgreSQL zurück in eine .sqlite-Datei holen"
    )
    import_parser.add_argument("schema_name", help="Schema-Name des Termins, z. B. termin_3")
    import_parser.add_argument("sqlite_pfad", help="Pfad zur Termin-Datei (.sqlite), die aktualisiert wird")
    import_parser.add_argument(
        "--dsn", dest="postgres_dsn", help="PostgreSQL-Verbindungsstring (sonst SHS_POSTGRES_DSN)"
    )

    args = parser.parse_args()
    if args.befehl == "export":
        _export(args.sqlite_pfad, args.postgres_dsn)
    else:
        _import(args.postgres_dsn, args.schema_name, args.sqlite_pfad)


if __name__ == "__main__":
    main()
