"""
Web-Backend für die PostgreSQL/Podman-Variante des SHS-Prüfungsprogramms
(Mehrbenutzerzugriff am Prüfungstag) - siehe Fortschritt.md für den Architektur-
Hintergrund (Weg B: ein PostgreSQL-Schema je Termin) und db.py für die eigentliche
Datenschicht (init_db_postgres(), die Terminverwaltung ab erstelle_termin_postgres()
sowie den SQLite<->Postgres-Austausch ab exportiere_termin_nach_postgres()).

Umfang (mit dem Nutzer abgestimmt): NUR Ergebniseingabe. Termin anlegen,
Teilnehmerverwaltung, Zeitplan und PDF-Export bleiben Desktop-Aufgaben vor/nach dem
Prüfungstag. Das Veröffentlichen/Zurückholen selbst (Weiterreichen der SQLite-Termin-Datei
an/von PostgreSQL) kann seit Kurzem entweder über die Kommandozeile (`sync_termin.py`,
z. B. für Automatisierung/Skripte) ODER bequemer direkt über die Web-Oberfläche laufen
(`/admin/termine`, nur für Administratoren, siehe admin_termine() unten) - die
Termin-Datei wird dabei per Browser hochgeladen bzw. die aktualisierte Datei wieder
heruntergeladen, ohne dass der Administrator dafür psycopg2 installieren oder eine DSN von
Hand zusammensetzen müsste. Beide Wege rufen intern dieselben db.py-Funktionen auf
(exportiere_termin_nach_postgres()/importiere_ergebnisse_aus_postgres()).

Anmeldung: echte Benutzerkonten (Benutzername/Passwort, siehe db.py, Abschnitt
"Benutzerkonten der Web-Version") statt eines gemeinsamen Zugangscodes je Termin (frühere
V1, inzwischen abgelöst - auf ausdrücklichen Wunsch, um die Web-Version unabhängiger vom
"Windows-Team" nutzbar zu machen). Zwei Rollen (ebenfalls abgestimmt, keine feinere
Rechtevergabe):

  - Administrator: richtet sich beim allerersten Start selbst ein (siehe login() unten),
    kann danach weitere Konten anlegen/löschen (siehe /admin/benutzer).
  - Alle übrigen Konten: dürfen ausschließlich Ergebnisse eintragen.

Weil Konten global sind (nicht mehr an einen einzelnen Termin gebunden wie vorher der
Zugangscode), wählt jeder Nutzer nach dem Login zusätzlich aus, mit welchem gerade
veröffentlichten Termin er arbeiten möchte (siehe termin_waehlen() unten - wird
übersprungen, wenn genau ein Termin offen ist).

Deployment-Annahme (ebenfalls abgestimmt): läuft weiterhin NUR im lokalen Vereins-Netzwerk
am Prüfungstag, nicht öffentlich aus dem Internet erreichbar - deshalb bewusst kein
externes CSS/JS/Font-CDN in den Templates (könnte am Veranstaltungsort ohne Internetzugang
gar nicht geladen werden) und kein eigenes HTTPS/TLS in diesem Modul. Seit der
Desktop-Anbindung (API unter /api/, siehe Abschnitt "API für den Desktop" unten) ist HTTPS
aber Pflicht: compose.yaml schaltet einen Caddy-Proxy mit langlebigem, selbst signiertem
Zertifikat davor (siehe README_CONTAINER.md); das Session-Cookie trägt deshalb das
Secure-Flag (SHS_WEB_COOKIE_SECURE, Standard an).

Jede Anfrage bekommt ihre eigene, kurzlebige PostgreSQL-Verbindung (siehe
_postgres_verbindung()/_verbindung_schliessen() unten) statt einer global geteilten -
einfacher als ein Connection-Pool und unproblematisch bei der hier erwarteten
Nutzerzahl (eine Handvoll Richter an einem Prüfungstag), vermeidet aber auch, dass
sich `SET search_path` (siehe db._setze_termin_suchpfad) verschiedener gleichzeitiger
Anfragen in die Quere kommt.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
import threading
from datetime import date, datetime, timedelta, timezone
from contextlib import suppress
from functools import wraps
from collections.abc import Collection
from typing import NamedTuple
from urllib.parse import urlsplit

from flask import Blueprint, Flask, abort, g, jsonify, redirect, render_template, request, send_file, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from markupsafe import Markup
from werkzeug.datastructures import MultiDict
from werkzeug.exceptions import HTTPException
from werkzeug.utils import secure_filename

import db
from version import VERSION

app = Flask(__name__)
# Datumsanzeige TT.MM.JJJJ in den Templates (gespeichert wird JJJJ-MM-TT, siehe
# db.normalisiere_datum) - Marcos Wunsch 22.09., einheitlich mit Desktop und PDFs.
app.add_template_filter(db.datum_anzeige, "datum")


@app.context_processor
def _version_kontext():
    """Stellt die Versionsnummer allen Templates zur Verfügung (Fußzeile, siehe
    templates/base.html) - dieselbe Nummer wie in der Desktop-.exe (version.py wird von
    bump_version.py für beide zusammen erzeugt, siehe dortiger Kommentar und
    Containerfile), damit sich am Prüfungstag leicht erkennen lässt, ob Desktop- und
    Web-Version zusammenpassen."""
    return {"version": VERSION}


# --- CSRF-Schutz (QS-Review 19./20.09.: bisher komplett gefehlt) --------------------
#
# Ohne das könnte eine bösartige, in einem ANDEREN Browser-Tab geöffnete Seite über ein
# automatisch abgeschicktes Formular im Namen eines gerade angemeldeten Nutzers Aktionen
# auf DIESER Anwendung auslösen (z. B. einen Termin oder ein Benutzerkonto löschen) -
# allein weil der Browser das gültige Session-Cookie bei jedem Aufruf dieser Domain
# automatisch mitschickt, unabhängig davon, von welcher Seite aus der Aufruf kam. Ein
# Session-Cookie allein schützt davor NICHT.
#
# Bewusst als eigene, kleine before_request-Prüfung statt einer zusätzlichen
# Abhängigkeit wie Flask-WTF - das Projekt hält seine Web-Abhängigkeiten bewusst
# minimal (siehe requirements-web.txt) und braucht hier nur ein einfaches
# Token-in-Session/Token-im-Formular-Verfahren (das klassische "Synchronizer Token
# Pattern"), keine Formular-Bibliothek.


def _csrf_token() -> str:
    """Liefert das CSRF-Token der aktuellen Browser-Session, erzeugt bei Bedarf ein neues
    (einmal pro Session/Cookie, nicht pro Formular oder Anfrage) - wird über den
    Kontext-Prozessor unten allen Templates als Funktion `csrf_token()` bereitgestellt,
    damit jedes Formular es als verstecktes Feld mitschicken kann. Siehe _csrf_pruefen()
    für die Prüfung beim Empfang."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


@app.context_processor
def _csrf_kontext():
    return {"csrf_token": _csrf_token}


def _unzulaessige_zeichen(text: str) -> bool:
    """Zeichen, die PostgreSQL nicht speichern und UTF-8 nicht darstellen kann (NUL, einzelne Surrogate). Kein Browser
    schickt sie von selbst; ungeprüft endete die Anfrage in der Seite „Fehler im Programm“ (QS-Prüfung 02.01.2027)."""
    try:
        text.encode("utf-8")  # scheitert an Surrogaten; zeichenweise wäre es bei großen Formularen zu langsam
    except UnicodeEncodeError:
        return True
    return "\x00" in text


def _zeichen_pruefen(angaben: MultiDict) -> None:
    """400, wenn ein Name oder Wert in `angaben` unzulässige Zeichen hat."""
    if any(_unzulaessige_zeichen(text) for paar in angaben.items(multi=True) for text in paar):
        abort(400)


@app.before_request
def _adresse_pruefen():
    """Pfad und Angaben in der Adresse; die Formularfelder prüft _csrf_pruefen() nach dem Token."""
    if _unzulaessige_zeichen(request.path):
        abort(400)
    _zeichen_pruefen(request.args)


@app.before_request
def _csrf_pruefen():
    """Lehnt jede eingehende POST-Anfrage ohne exakt passendes CSRF-Token ab (siehe
    Abschnitts-Kommentar oben). Das Token liegt serverseitig in der (signierten, vom
    Browser selbst nicht lesbaren) Session - eine fremde Seite kennt es nicht und kann es
    deshalb auch nicht in einem automatisch abgeschickten Formular mitschicken, selbst
    wenn sie das Session-Cookie unfreiwillig mitsendet.

    secrets.compare_digest() statt '==' vergleicht in konstanter Zeit statt
    zeichenweise abzubrechen - dieselbe Vorsicht gegen Seitenkanal-Angriffe wie beim
    Passwortvergleich über werkzeug.security (siehe db.pruefe_login).

    Läuft als before_request VOR jeder einzelnen Ansicht, statt als Decorator an jeder
    POST-Route einzeln angebracht werden zu müssen - so kann keine künftige neue
    POST-Route versehentlich ungeprüft bleiben."""
    if request.method != "POST":
        return None
    # API für den Desktop (siehe Abschnitt "API für den Desktop" unten): dort zählt NIE ein
    # Cookie, sondern nur der Header "Authorization: Bearer <Token>" - ein Browser schickt
    # den nicht von selbst mit, ein CSRF-Angriff über eine fremde Seite ist dort also nicht
    # möglich. Die Ausnahme ist nur deshalb sicher, weil keine /api/-Route die Session
    # liest (Test: Cookie-Anmeldung allein ergibt dort 401).
    if request.path.startswith("/api/"):
        return None
    if request.path == "/ergebnisse" and session.get("benutzername"):
        # Die Ergebnistabelle schickt je Zeile mehrere Felder (siehe ergebnistabelle): ab etwa
        # 100 Teilnehmern überschritte sie Werkzeugs Standardgrenze von 1000 Formularfeldern.
        # Nur für angemeldete Nutzer: Eine nicht angemeldete Anfrage soll nicht mehr Daten
        # parsen lassen als die Standardgrenzen erlauben (das CSRF-Token wird erst danach geprüft).
        # Muss VOR dem ersten Zugriff auf request.form stehen (der Zugriff darunter parst).
        request.max_form_parts = _TABELLE_MAX_FORMULARFELDER
        request.max_form_memory_size = _TABELLE_MAX_FORMULARBYTES
    if not session.get("benutzername") and (request.content_length or 0) > _EINGABEN_MAX_BYTES:
        g.formular_veraltet = True
        abort(403)
    erwartet = session.get("csrf_token")
    erhalten = request.form.get("csrf_token", "")
    # Auf Bytes vergleichen (Codeprüfung 22.09.): compare_digest wirft bei str mit
    # Nicht-ASCII-Zeichen einen TypeError - ein manipuliertes Token hätte sonst einen 500
    # statt eines sauberen 403 ausgelöst.
    if not erwartet or not secrets.compare_digest(erwartet.encode("utf-8"), erhalten.encode("utf-8")):
        g.formular_veraltet = True  # nur für den Text der Fehlerseite (_fehlerseite)
        abort(403)
    _zeichen_pruefen(request.form)


# Sicherheitsprüfung 03.10.2026, S-6: zentrale Schutz-Header für jede Antwort.
# - Content-Security-Policy: nur eigene Inhalte; 'unsafe-inline' für Styles, weil die
#   Templates eingebettete <style>-Blöcke und style-Attribute nutzen. Skripte gibt es
#   keine (script-src 'none'). frame-ancestors/X-Frame-Options verhindern das Einbetten
#   in fremde Seiten (Clickjacking).
# - Cache-Control no-store: Teilnehmer-/Ergebnisdaten nicht im Browser-Cache ablegen
#   (gemeinsam genutzte Vereinsrechner).
_SICHERHEITS_HEADER = {
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'none'; "
        "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'"
    ),
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}


@app.after_request
def _sicherheits_header_setzen(antwort):
    for name, wert in _SICHERHEITS_HEADER.items():
        antwort.headers.setdefault(name, wert)
    return antwort


def geheimnis_lesen(name: str) -> str:
    """Liest ein Geheimnis aus der Datei in `<name>_FILE` (Docker-/Podman-Secret unter
    /run/secrets, siehe compose.yaml), sonst aus der Umgebungsvariablen `<name>`.
    Leerraum am Rand (z. B. der Zeilenumbruch am Dateiende) wird entfernt.

    Sicherheitshinweis H-3 (Marco 05.10.2026): Über Secrets stehen DB-Passwort,
    Signaturschlüssel und Einrichtungs-Code nicht mehr in der Container-Umgebung (sichtbar
    per `podman inspect`). Der Weg über die Umgebungsvariable bleibt für den Betrieb ohne
    Compose erhalten. Ist `<name>_FILE` gesetzt, die Datei aber nicht lesbar oder leer,
    bricht der Start mit einer verständlichen Meldung ab, statt still ohne Geheimnis
    weiterzulaufen (leer z. B., wenn der Befehl zum Erzeugen nichts ausgegeben hat - dann
    liefe die Web-Version sonst mit zufälligem Schlüssel und gesperrter Ersteinrichtung)."""
    pfad = os.environ.get(f"{name}_FILE", "").strip()
    if pfad:
        try:
            with open(pfad, encoding="utf-8") as datei:
                wert = datei.read().strip()
        except OSError as fehler:
            raise RuntimeError(
                f"Web-Version nicht gestartet: {name}_FILE verweist auf {pfad}, die Datei ist "
                f"nicht lesbar ({fehler.strerror}). Siehe README_CONTAINER.md, Abschnitt "
                "Geheimnisse."
            ) from None
        if not wert:
            raise RuntimeError(
                f"Web-Version nicht gestartet: Die Datei {pfad} ({name}_FILE) ist leer. Siehe "
                "README_CONTAINER.md, Abschnitt Geheimnisse."
            )
        return wert
    return os.environ.get(name, "").strip()


# Verbindungsstring zum gemeinsamen PostgreSQL-Server - siehe db.verbinde_postgres_server()
# für das Format. Bewusst über eine Umgebungsvariable statt hart im Code, analog zu
# SHS_TEST_POSTGRES_DSN in test_db.py. Das Passwort kann im DSN stehen oder getrennt über
# SHS_POSTGRES_PASSWORD(_FILE) kommen (H-3) - getrennt sind auch Sonderzeichen wie @ / :
# im Passwort kein Problem, die einen DSN-URL sonst zerlegen würden.
app.config["SHS_POSTGRES_DSN"] = os.environ.get("SHS_POSTGRES_DSN", "")
app.config["SHS_POSTGRES_PASSWORD"] = geheimnis_lesen("SHS_POSTGRES_PASSWORD")

# Signaturschlüssel für die Session-Cookies (Flask signiert damit, verschlüsselt aber
# NICHT den Cookie-Inhalt - dort landen Benutzername/Admin-Kennzeichen/Schema-Name, aber
# nie ein Passwort oder Passwort-Hash). Ohne gesetzte Umgebungsvariable wird bei jedem
# Programmstart ein neuer, zufälliger Schlüssel erzeugt - bequem zum Ausprobieren, hat
# aber zur Folge, dass sich alle angemeldeten Richter nach einem Neustart des
# Web-Servers erneut mit Benutzername/Passwort anmelden müssen. Für den echten Einsatz
# am Prüfungstag SHS_WEB_SECRET_KEY fest setzen (z.B. per
# `python -c "import secrets; print(secrets.token_hex(32))"` einmalig erzeugen).
# Sicherheitsprüfung 03.10.2026, S-2: Platzhalter aus .env.example bzw. zu kurze Werte
# werden abgelehnt - mit dem öffentlich bekannten Beispielschlüssel ließen sich Session-
# Cookies (auch eines Administrators) fälschen (Codex-Nachweis).
_MINDESTLAENGE_SCHLUESSEL = 32
_MINDESTLAENGE_EINRICHTUNGSCODE = 12


def pruefe_web_geheimnisse(schluessel: str, einrichtungscode: str) -> None:
    """Wirft RuntimeError mit verständlicher Anleitung, wenn SHS_WEB_SECRET_KEY bzw.
    SHS_ADMIN_SETUP_CODE noch Platzhalter oder zu kurz sind. Leere Werte sind erlaubt
    (Schlüssel: zufällig je Start; Einrichtungscode: Ersteinrichtung gesperrt)."""
    fehler = []
    if schluessel and (schluessel.startswith("bitte-hier") or len(schluessel) < _MINDESTLAENGE_SCHLUESSEL):
        fehler.append(
            f"SHS_WEB_SECRET_KEY ist ein Platzhalter oder kürzer als {_MINDESTLAENGE_SCHLUESSEL} Zeichen. "
            'Erzeugen mit: python -c "import secrets; print(secrets.token_hex(32))"'
        )
    if einrichtungscode and (
        einrichtungscode.startswith("bitte-hier") or len(einrichtungscode) < _MINDESTLAENGE_EINRICHTUNGSCODE
    ):
        fehler.append(
            f"SHS_ADMIN_SETUP_CODE ist ein Platzhalter oder kürzer als {_MINDESTLAENGE_EINRICHTUNGSCODE} Zeichen. "
            'Erzeugen mit: python -c "import secrets; print(secrets.token_urlsafe(16))"'
        )
    if fehler:
        raise RuntimeError(
            "Web-Version nicht gestartet (siehe secrets/ bzw. README_CONTAINER.md, Abschnitt Geheimnisse; "
            "unter Windows ohne Python mit der PowerShell-Funktion New-ShsGeheimnis von dort):\n- "
            + "\n- ".join(fehler))


_web_schluessel = geheimnis_lesen("SHS_WEB_SECRET_KEY")
pruefe_web_geheimnisse(_web_schluessel, geheimnis_lesen("SHS_ADMIN_SETUP_CODE"))
app.secret_key = _web_schluessel or secrets.token_hex(32)
del _web_schluessel

# Explizit gesetzt statt sich auf den Flask-Standard zu verlassen (QS-Review 19./20.09.):
# "Lax" schickt das Session-Cookie bei einer normalen Navigation zu dieser Seite (Link/
# Tippen der Adresse/Lesezeichen) weiterhin mit, aber NICHT bei einer von einer fremden
# Seite AUSGELÖSTEN Anfrage (z. B. einem automatisch abgeschickten Formular oder einem
# eingebetteten Bild/iframe) - zusätzlich zum CSRF-Token oben eine zweite, unabhängige
# Absicherungsebene, die auch dann noch greift, falls irgendeine künftige Route das
# Token einmal vergisst zu prüfen.
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"


def _umgebung_ein(name: str, standard: bool) -> bool:
    """Liest einen Ein/Aus-Schalter aus der Umgebung ("0", "false", "nein", "aus" = aus)."""
    wert = os.environ.get(name, "").strip().lower()
    if not wert:
        return standard
    return wert not in ("0", "false", "nein", "aus", "no", "off")


# Secure-Flag des Session-Cookies (Desktop-Anbindung): die Web-Version läuft jetzt hinter
# dem HTTPS-Proxy aus compose.yaml, der Browser schickt das Cookie also nur noch über
# HTTPS. Standard an; SHS_WEB_COOKIE_SECURE=0 nur für einen Start OHNE Proxy über http
# (siehe __main__ unten - dort gilt für den Entwicklungsserver "aus"). HSTS wird bewusst
# NICHT gesetzt (selbst signiertes Zertifikat: ein HSTS-Eintrag ließe sich im Browser
# nicht mehr per Warnseite umgehen).
app.config["SESSION_COOKIE_SECURE"] = _umgebung_ein("SHS_WEB_COOKIE_SECURE", True)

# Codeprüfung 22.09., G8: maximale Gültigkeit eines Session-Cookies 12 Stunden statt des
# Flask-Standards von 31 Tagen. Hintergrund: das Session-Cookie ist rein clientseitig
# (signiert, siehe oben) - "Abmelden" (logout() unten) löscht es nur im Browser des
# Nutzers, eine zuvor abgegriffene/kopierte Cookie-Zeichenkette bliebe serverseitig bis
# zu ihrem Ablauf gültig. 12 Stunden decken einen kompletten Prüfungstag ab.
#
# Wirkt auch OHNE session.permanent (wird in dieser Anwendung nirgends gesetzt): Flask
# prüft beim Einlesen JEDES Session-Cookies dessen signierten Zeitstempel gegen
# max_age = PERMANENT_SESSION_LIFETIME (flask.sessions.SecureCookieSessionInterface.
# open_session -> itsdangerous URLSafeTimedSerializer.loads(max_age=...), am
# installierten Flask 3.1.3/itsdangerous 2.2.0 nachgeprüft) - ein älteres Cookie gilt
# dann als ungültig (SignatureExpired, Unterklasse von BadSignature) und die Anfrage
# läuft mit einer leeren Session weiter, also Weiterleitung zum Login. Der Browser
# selbst verwirft das nicht-permanente Cookie zusätzlich beim Schließen.
#
# Wichtig zur Einordnung: der Zeitstempel wird bei jeder Antwort erneuert, in der die
# Session verändert wurde - und _aktueller_benutzer_oder_redirect() unten schreibt bei
# jeder angemeldeten Anfrage session["ist_admin"] neu. Praktisch sind die 12 Stunden
# deshalb eine Grenze für INAKTIVITÄT (bzw. für das Alter eines abgegriffenen, danach
# nicht mehr benutzten Cookies), keine absolute Höchstdauer einer aktiv genutzten
# Anmeldung.
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=12)

# Codeprüfung 22.09., G1: Einrichtungs-Code für die einmalige Ersteinrichtung des ersten
# Administrators (siehe login() unten). Ohne ihn konnte bisher JEDER im Vereinsnetz, der
# die Seite vor dem Verein aufruft, den ersten Administrator anlegen und damit die
# gesamte Web-Version übernehmen. Anders als bei SHS_WEB_SECRET_KEY oben gibt es hier
# bewusst KEINEN zufällig erzeugten Ersatzwert: ein zufälliger Signaturschlüssel ist ohne
# Konfiguration genauso sicher (nur unbequemer, siehe dort), ein Einrichtungs-Code muss
# dagegen dem Einrichtenden bekannt sein - ein Zufallswert wäre also entweder unbenutzbar
# oder müsste irgendwo (Konsole/Container-Log) ausgegeben werden. Deshalb sicherer
# Standard: ist die Variable leer/nicht gesetzt, wird die Ersteinrichtung verweigert
# (mit Hinweis auf der Seite), auch beim lokalen Entwicklungsstart über app.run(). Im
# Container ist sie über die Secret-Datei Pflicht (fehlt sie, startet compose nicht; ist
# sie leer, bricht geheimnis_lesen ab). Über app.config (wie
# SHS_POSTGRES_DSN), damit die Tests sie gezielt setzen können.
app.config["SHS_ADMIN_SETUP_CODE"] = geheimnis_lesen("SHS_ADMIN_SETUP_CODE")


def _postgres_verbindung():
    """Liefert die PostgreSQL-Verbindung der aktuellen Anfrage (legt sie beim ersten
    Zugriff an) - siehe Modul-Docstring oben zur Begründung für eine Verbindung je
    Anfrage statt einer global geteilten."""
    if "postgres_conn" not in g:
        dsn = app.config["SHS_POSTGRES_DSN"]
        if not dsn:
            raise RuntimeError(
                "SHS_POSTGRES_DSN ist nicht gesetzt - siehe Modul-Docstring/README für die Einrichtung."
            )
        g.postgres_conn = db.verbinde_postgres_server(dsn, app.config.get("SHS_POSTGRES_PASSWORD") or None)
    return g.postgres_conn


@app.teardown_appcontext
def _verbindung_schliessen(exception=None):
    conn = g.pop("postgres_conn", None)
    if conn is not None:
        conn.close()


def _aktueller_benutzer_oder_redirect():
    """Re-validiert session["benutzername"] gegen den AKTUELLEN Datenbankstand
    (db.benutzer_stand()) statt der Session blind zu vertrauen - QS-Fund (21.09.): ohne
    das blieb die Session eines Nutzers bis zum Abmelden/Sitzungsablauf voll nutzbar
    (ggf. sogar mit Admin-Rechten), selbst wenn ein Administrator dessen Konto
    zwischenzeitlich gelöscht hatte. Von _login_erforderlich, _admin_erforderlich UND
    _termin_erforderlich unten gemeinsam genutzt statt die Prüfung dreimal zu
    duplizieren.

    Liefert (True, None), wenn die Anmeldung noch gültig ist - dabei wird
    session["ist_admin"] nebenbei aktualisiert, falls sich die Rolle des Kontos
    zwischenzeitlich geändert hat (z. B. Administrator degradiert). Liefert sonst
    (False, <Redirect zum Login>) und leert dabei die Session (session.clear())."""
    benutzername = session.get("benutzername")
    if not benutzername:
        return False, redirect(url_for("login"))
    konto = db.benutzer_stand(_postgres_verbindung(), benutzername)
    # Sicherheitsprüfung 03.10.2026, C-1: auch die Konto-Kennung muss passen - sonst
    # übernähme ein altes Cookie ein unter gleichem Namen neu angelegtes Konto.
    if konto is None or session.get("konto_kennung") != konto["kennung"]:
        session.clear()
        return False, redirect(url_for("login"))
    session["ist_admin"] = konto["ist_admin"]
    return True, None


def _login_erforderlich(view):
    """Decorator für alle Ansichten, die ein angemeldetes Benutzerkonto voraussetzen
    (egal ob Admin oder "nur Eintragen") - Gegenstück zum früheren, rein
    zugangscodebasierten _termin_erforderlich (siehe unten)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        ok, antwort = _aktueller_benutzer_oder_redirect()
        if not ok:
            return antwort
        return view(*args, **kwargs)
    return wrapper


def _admin_erforderlich(view):
    """Decorator für die Benutzerverwaltung ('/admin/benutzer') - setzt zusätzlich zu
    _login_erforderlich voraus, dass das angemeldete Konto ein Administrator ist (siehe
    Entscheidung "zwei Rollen: Admin + Eintragen", db.py). Nicht-Admins bekommen 403 statt
    einer Weiterleitung zum Login, da sie ja bereits angemeldet sind.

    Räumt außerdem bei jedem Aufruf nebenbei abgelaufene Download-Tokens ab (siehe
    _bereinige_abgelaufene_downloads() weiter unten) - hier zentral statt in jeder
    einzelnen Admin-Ansicht, damit das nicht vom sorgfältigen Nachtragen bei künftigen
    neuen Admin-Routen abhängt."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        ok, antwort = _aktueller_benutzer_oder_redirect()
        if not ok:
            return antwort
        if not session.get("ist_admin"):
            abort(403)
        _bereinige_abgelaufene_downloads()
        return view(*args, **kwargs)
    return wrapper


# --- Formulare zu einem Termin --------------------------------------------------------------------
#
# Eine neue Ansicht mit _termin_erforderlich und eigenem Formular braucht darin das versteckte Feld
# `termin` (_termin_kontext), sonst nimmt _termin_erforderlich das Formular nicht an.

_TERMIN_FELD = "termin"
_TERMIN_WECHSELN = "termin_wechseln"
_NICHT_GEOEFFNET = "termin_nicht_geoeffnet"  # Sitzung: Termin, dessen Öffnen eben gescheitert ist
_TERMIN_GEWECHSELT_TEXT = (
    "Der Termin wurde gewechselt. Es ist noch nichts gespeichert: Bitte prüfe deine Eingaben und speichere sie.")
# Neutral: Auf einer offen gebliebenen Seite kann sich auch jemand anderes anmelden.
_EINGABEN_ZURUECK_TEXT = (
    "Die Eingaben von vor der Anmeldung stehen wieder da. Es ist noch nichts gespeichert: Bitte prüfe sie und speichere sie.")


def _termin_setzen(schema_name: str | None) -> None:
    """Wählt einen Termin (None: keinen). Bei einem anderen als bisher gilt die Disziplinwahl nicht weiter."""
    if session.get("schema_name") != schema_name:
        session.pop(_WAHL_SCHLUESSEL, None)
    if schema_name is None:
        session.pop("schema_name", None)
    else:
        session["schema_name"] = schema_name


@app.context_processor
def _termin_kontext():
    return {"termin_feld": session.get("schema_name") or ""}


def _termin_abweichung(conn):
    """Hinweisseite zu einem nicht angenommenen Formular: Gibt es seinen Termin
    noch, zeigt ein Knopf die Eingaben dort wieder an."""
    termine = {t.schema_name: t for t in db.liste_termine_postgres(conn) if t.lesbar}
    return render_template(
        "termin_abweichung.html",
        formular_termin=termine.get(request.form.get(_TERMIN_FELD, "")),
        gewaehlter_termin=termine.get(session.get("schema_name") or ""),
        ziel_url=request.script_root + request.full_path, felder=_felder_weiterreichen(request.form),
    ), 409


def _felder_weiterreichen(form) -> list[tuple[str, str]]:
    """Die Eingaben eines Formulars für versteckte Felder - ohne Token und ohne die Felder der
    Bestätigungsseiten, die nur für eine Anfrage gelten."""
    return [(name, wert) for name, wert in form.items(multi=True)
            if name not in ("csrf_token", _TERMIN_WECHSELN, _DQ_BESTAETIGT, _DQ_KENNUNG, _DQ_ABBRECHEN)
            and not name.startswith((_DQ_UMFANG, _DQ_ENDE))]


def _nur_anzeigen_text() -> str | None:
    """Hinweistext, wenn das Formular nur mit seinen Eingaben wieder angezeigt und nichts gespeichert werden soll
    („Abbrechen“ auf der Bestätigungsseite, Rückkehr zum Termin des Formulars, g.dq_nur_anzeigen), sonst None."""
    if _TERMIN_WECHSELN in request.form:
        return _EINGABEN_ZURUECK_TEXT if request.form[_TERMIN_WECHSELN] == "anmeldung" else _TERMIN_GEWECHSELT_TEXT
    if _DQ_ABBRECHEN in request.form:
        return _DQ_ABGEBROCHEN_TEXT
    return g.get("dq_nur_anzeigen")


class _SeiteVerbraucht(Exception):
    """Die Bestätigungsseite gilt nicht mehr; es ist nichts gespeichert (siehe _bestaetigung_ausfuehren)."""


class _EineTransaktion:
    """Verbindung für das Absenden einer Bestätigungsseite: commit() der Datenfunktionen wirkt erst mit
    abschliessen(). `geschrieben` sagt, ob seit dem letzten Zurücknehmen etwas geschrieben wurde."""

    def __init__(self, conn):
        self._conn = conn
        self.geschrieben = self.zurueckgenommen = False

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def execute(self, sql, params=()):
        if not sql.lstrip().upper().startswith("SELECT"):
            self.geschrieben = True
        return self._conn.execute(sql, params)

    def commit(self):
        pass

    def rollback(self):
        self._conn.rollback()
        self.geschrieben, self.zurueckgenommen = False, True

    def ergebnisse_sperren(self):
        """db.ergebnisse_sperren für die umhüllte Verbindung: Die Hülle selbst erkennt es nicht als PostgreSQL."""
        db.ergebnisse_sperren(self._conn)

    def beanspruchen(self) -> bool:
        """Verbraucht die Kennung des Formulars; mit allem Weiteren gespeichert oder zurückgenommen."""
        self.zurueckgenommen = False
        return _dq_kennung_verbrauchen(self._conn)

    def abschliessen(self):
        if self.zurueckgenommen:
            raise RuntimeError("Speichern unvollständig: Eine Datenfunktion hat die Transaktion zurückgenommen.")
        self._conn.commit()


def _ist_bestaetigungsseite() -> bool:
    form = request.form
    return request.method == "POST" and _TERMIN_WECHSELN not in form and (
        _DQ_KENNUNG in form or _DQ_BESTAETIGT in form)


def _bestaetigung_ausfuehren(conn, ansicht):
    """Führt `ansicht(conn)` für eine abgeschickte Bestätigungsseite aus: einmal in einer
    Transaktion mit dem Verbrauch ihrer Kennung. Gilt sie nicht (mehr), wird nichts gespeichert: Wäre auch nichts
    zu ändern, antwortet die Ansicht wie sonst; sonst fragt sie neu oder zeigt die Eingaben mit einem Hinweis."""
    sitzung = dict(session)

    def zuruecknehmen():
        transaktion.rollback()
        session.clear()
        session.update(sitzung)

    transaktion = _EineTransaktion(conn)
    try:
        if transaktion.beanspruchen():
            g.dq_seite_gilt = True
            try:
                antwort = app.make_response(ansicht(transaktion))
                transaktion.abschliessen()
                return antwort
            except _SeiteVerbraucht:
                zuruecknehmen()
                db.oeffne_termin_postgres(conn, session["schema_name"])
        g.dq_seite_gilt = False
        antwort = app.make_response(ansicht(transaktion))
        if _DQ_ABBRECHEN in request.form or g.get("dq_gefragt") or (
                antwort.status_code == 302 and not transaktion.geschrieben):
            conn.rollback()
            return antwort
        zuruecknehmen()
        db.oeffne_termin_postgres(conn, session["schema_name"])
        g.dq_nur_anzeigen = _DQ_ERNEUT_TEXT
        antwort = app.make_response(ansicht(transaktion))
        conn.rollback()
        return antwort
    except BaseException:
        zuruecknehmen()
        raise


def _termin_erforderlich(view):
    """Decorator für alle Ansichten, die zusätzlich zum Login (siehe _login_erforderlich)
    einen ausgewählten Termin voraussetzen (siehe termin_waehlen() unten) - wechselt die
    Verbindung vorab auf dessen Schema (siehe db.oeffne_termin_postgres()) und reicht conn
    als ersten Parameter durch, damit die Ansichten selbst ganz normal die
    db.py-Funktionen aufrufen können.

    QS-Fund (21.09.): löschte ein Administrator einen Termin, während ein anderer Nutzer
    noch mit dessen schema_name in der Session unterwegs war, scheiterte
    db.oeffne_termin_postgres() (Schema existiert nicht mehr) bisher mit einer
    unbehandelten Exception (rohe 500-Fehlerseite) statt einer sauberen Weiterleitung -
    deshalb jetzt in try/except, das die veraltete Session-Auswahl entfernt und zur
    Terminauswahl zurückschickt (ein abgeschicktes Formular bekommt stattdessen die Meldung,
    dass nichts gespeichert wurde)."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        ok, antwort = _aktueller_benutzer_oder_redirect()
        if not ok:
            return antwort
        schema_name = session.get("schema_name")
        conn = _postgres_verbindung()
        if request.method == "POST":
            formular_termin = request.form.get(_TERMIN_FELD, "")
            if formular_termin != schema_name and _TERMIN_WECHSELN in request.form and formular_termin in {
                    t.schema_name for t in db.liste_termine_postgres(conn) if t.lesbar}:
                # Bewusst gewählt (Knopf auf der Hinweisseite); die Ansicht zeigt nur an (_nur_anzeigen_text).
                schema_name = formular_termin
                _termin_setzen(schema_name)
            if not schema_name or formular_termin != schema_name:
                return _termin_abweichung(conn)
        elif not schema_name:
            return redirect(url_for("termin_waehlen"))
        try:
            db.oeffne_termin_postgres(conn, schema_name)
        except Exception:
            app.logger.exception("Termin %s lässt sich nicht öffnen", schema_name)
            _termin_setzen(None)
            session[_NICHT_GEOEFFNET] = schema_name  # sonst schickte termin_waehlen gleich wieder hierher
            if request.method == "POST":
                conn.rollback()
                return _termin_abweichung(conn)
            return redirect(url_for("termin_waehlen"))
        try:
            if _ist_bestaetigungsseite():
                return _bestaetigung_ausfuehren(conn, lambda c: view(c, *args, **kwargs))
            return view(conn, *args, **kwargs)
        except _DqAbweichung:
            # Andere haben bei jedem Versuch dazwischen gespeichert (_dq_speichern): das Formular mit den
            # Eingaben und einem Hinweis zeigen, gespeichert ist nichts.
            conn.rollback()
            db.oeffne_termin_postgres(conn, schema_name)
            g.dq_nur_anzeigen = _DQ_GLEICHZEITIG_TEXT
            return view(conn, *args, **kwargs)
    return wrapper


_BENUTZERNAME_ANZEIGE_MAX = 80  # so viel des getippten Namens steht nach einem Fehler wieder im Feld


@app.route("/", methods=["GET", "POST"])
def login():
    conn = _postgres_verbindung()
    fehler = None

    # Solange noch kein einziger Administrator existiert, ersetzt die einmalige
    # Ersteinrichtung den normalen Login (siehe db.gibt_es_admin/admin_einrichten sowie
    # Modul-Docstring oben) - danach nie wieder, auch nicht nach einem "Abmelden".
    if not db.gibt_es_admin(conn):
        # Codeprüfung 22.09., G1: ohne konfigurierten Einrichtungs-Code keine
        # Ersteinrichtung (siehe Kommentar bei app.config["SHS_ADMIN_SETUP_CODE"] oben) -
        # die Seite zeigt dann nur einen Hinweis statt des Formulars.
        erwarteter_code = app.config.get("SHS_ADMIN_SETUP_CODE") or ""
        if not erwarteter_code:
            return render_template("ersteinrichtung.html", fehler=None, code_nicht_konfiguriert=True)
        if request.method == "POST":
            benutzername = request.form.get("benutzername", "").strip()
            passwort = request.form.get("passwort", "")
            passwort_wiederholung = request.form.get("passwort_wiederholung", "")
            eingegebener_code = request.form.get("einrichtungs_code", "").strip()
            # compare_digest (konstante Laufzeit, siehe _csrf_pruefen oben) auf Bytes statt
            # auf str: mit str-Argumenten wirft es bei Nicht-ASCII-Zeichen (z. B. einem
            # "ä" im Code oder in der Eingabe) einen TypeError statt False zu liefern.
            if not secrets.compare_digest(eingegebener_code.encode("utf-8"), erwarteter_code.encode("utf-8")):
                fehler = "Der Einrichtungs-Code ist falsch (siehe secrets/admin_setup_code.txt)."
            else:
                fehler = _pruefe_benutzername_und_passwort(benutzername, passwort, passwort_wiederholung)
            if fehler is None:
                # False nur im seltenen Fall, dass zwischenzeitlich (z. B. zwei parallel
                # geöffnete Ersteinrichtungs-Formulare) bereits ein Administrator angelegt
                # wurde - dann ganz normal zum Login weiter, statt einen zweiten "ersten"
                # Administrator anzulegen (siehe db.admin_einrichten).
                if db.admin_einrichten(conn, benutzername, passwort):
                    konto = db.benutzer_stand(conn, benutzername)
                    session.clear()
                    session["benutzername"] = benutzername
                    session["ist_admin"] = True
                    session["konto_kennung"] = konto["kennung"] if konto else None
                    return redirect(url_for("termin_waehlen"))
                return redirect(url_for("login"))
        return render_template("ersteinrichtung.html", fehler=fehler, code_nicht_konfiguriert=False,
                               benutzername=request.form.get("benutzername", "")[:_BENUTZERNAME_ANZEIGE_MAX])

    # UX-Test Web 19.11.2026 (A2): Wer schon angemeldet ist, bekommt auf „/“ nicht wieder das
    # Anmeldeformular, sondern landet dort, wohin auch die Anmeldung führt (mit gewähltem Termin
    # die Teilnehmerliste, sonst „Termin wählen“). Eine veraltete Sitzung (Konto gelöscht) wird
    # dabei geleert, dann erscheint wie gewohnt das Formular.
    if request.method == "GET" and session.get("benutzername"):
        angemeldet, _ = _aktueller_benutzer_oder_redirect()
        if angemeldet:
            return redirect(url_for("teilnehmerliste" if session.get("schema_name") else "termin_waehlen"))

    if request.method == "POST":
        benutzername = request.form.get("benutzername", "")
        passwort = request.form.get("passwort", "")
        eingaben = _eingaben_auspacken(request.form.get(_EINGABEN_FELD, ""))
        konto = db.pruefe_login(conn, benutzername, passwort)
        if konto:
            session.clear()
            session["benutzername"] = konto["benutzername"]
            session["ist_admin"] = konto["ist_admin"]
            session["konto_kennung"] = konto["kennung"]
            if eingaben is not None:
                return _eingaben_zurueck(conn, eingaben, _tabellen_filter(request.form, _FILTER_FELD))
            return redirect(url_for("termin_waehlen"))
        fehler = "Benutzername oder Passwort falsch. Bitte erneut versuchen."
        # Der eben getippte Name bleibt stehen, egal ob es ihn gibt; die Meldung ist in beiden Fällen dieselbe.
        if eingaben is not None:
            return _anmeldeseite_mit_eingaben(
                request.form[_EINGABEN_FELD], _eingaben_ausgepackt(eingaben).werte,
                _tabellen_filter(request.form, _FILTER_FELD), fehler, benutzername[:_BENUTZERNAME_ANZEIGE_MAX])
    # UX-Test Web 12/2026 (W23): Bestätigung nach dem Abmelden (?abgemeldet=1, fester Text).
    abgemeldet = request.method == "GET" and request.args.get("abgemeldet") == "1"
    return render_template("login.html", fehler=fehler, abgemeldet=abgemeldet,
                           benutzername=request.form.get("benutzername", "")[:_BENUTZERNAME_ANZEIGE_MAX])


# S-6: Abmelden nur per POST (mit CSRF-Token, siehe _csrf_pruefen) - per GET hätte eine
# fremde Seite angemeldete Nutzer z. B. über ein eingebettetes Bild abmelden können.
@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login", abgemeldet=1))


# Lizenzseite (Marco 01.11.2026): MIT-Lizenz des Programms und Lizenzen der Fremdkomponenten,
# verlinkt in der Fußzeile jeder Seite (templates/base.html). Beide Dateien liegen neben
# app_web.py, im Container also unter /app (siehe Containerfile: COPY LICENSE, und
# THIRD_PARTY_LICENSES.txt erzeugt tools/drittlizenzen.py beim Bauen des Images). Als
# Modulvariablen, damit Tests sie umlenken können.
_PROGRAMMORDNER = os.path.dirname(os.path.abspath(__file__))
LIZENZ_DATEI = os.path.join(_PROGRAMMORDNER, "LICENSE")
DRITTLIZENZEN_DATEI = os.path.join(_PROGRAMMORDNER, "THIRD_PARTY_LICENSES.txt")


def _lizenztext_lesen(pfad: str, hinweis: str) -> str:
    """Liest eine Lizenzdatei; fehlt sie oder ist sie nicht lesbar, kommt der Hinweistext
    statt eines Fehlers 500 (z. B. beim Start aus dem Quellcode ohne Image-Build)."""
    try:
        with open(pfad, encoding="utf-8", errors="replace") as datei:
            return datei.read()
    except OSError:
        return hinweis


@app.route("/lizenzen")
def lizenzen():
    """Öffentlich wie die Anmeldeseite (kein _login_erforderlich): Die Lizenzen sollen auch
    ohne Konto einsehbar sein. Die Texte werden im Template automatisch maskiert."""
    return render_template(
        "lizenzen.html",
        lizenz=_lizenztext_lesen(
            LIZENZ_DATEI, "Die Lizenzdatei (LICENSE) fehlt in dieser Fassung."
        ),
        drittlizenzen=_lizenztext_lesen(
            DRITTLIZENZEN_DATEI,
            "Die Liste der Fremdkomponenten wird beim Bauen des Container-Images erzeugt und "
            "fehlt in dieser Fassung.",
        ),
    )


def _pruefe_benutzername_und_passwort(
    benutzername: str, passwort: str, passwort_wiederholung: str | None = None
) -> str | None:
    """Gemeinsame Formularvalidierung für Ersteinrichtung und Benutzerverwaltung (siehe
    login()/admin_benutzer_anlegen() unten). Liefert einen Fehlertext oder None."""
    if not benutzername:
        return "Bitte einen Benutzernamen eingeben."
    if len(passwort) < db.PASSWORT_MINDESTLAENGE:
        return f"Das Passwort muss mindestens {db.PASSWORT_MINDESTLAENGE} Zeichen lang sein."
    if passwort_wiederholung is not None and passwort != passwort_wiederholung:
        return "Die beiden Passwörter stimmen nicht überein."
    return None


@app.route("/termin-waehlen", methods=["GET", "POST"])
@_login_erforderlich
def termin_waehlen():
    """Auswahl, mit welchem gerade veröffentlichten Termin weitergearbeitet werden soll
    (siehe Modul-Docstring oben - Konten sind global, ein Termin-Schema entsteht dagegen
    weiterhin über sync_termin.py export). Bei genau einem offenen Termin wird die Auswahl
    automatisch übersprungen (bequem am Prüfungstag, wenn ohnehin nur eine Prüfung
    läuft) - außer er ließ sich eben nicht öffnen: Dann steht er mit einer Meldung in der Auswahl."""
    conn = _postgres_verbindung()
    # liste_termine_postgres() setzt den search_path selbst zuerst auf "public" zurück
    # (siehe dortiger Kommentar in db.py) - unabhängig davon, ob diese Verbindung vorher
    # schon per oeffne_termin_postgres() auf ein Termin-Schema gewechselt hatte.
    termine = [t for t in db.liste_termine_postgres(conn) if t.lesbar]

    schema_nicht_geoeffnet = session.pop(_NICHT_GEOEFFNET, None)

    if request.method == "POST":
        schema_name = request.form.get("schema_name", "")
        if schema_name not in {t.schema_name for t in termine}:
            abort(400)
        _termin_setzen(schema_name)
        return redirect(url_for("teilnehmerliste"))

    nicht_geoeffnet = next((t for t in termine if t.schema_name == schema_nicht_geoeffnet), None)
    if len(termine) == 1 and nicht_geoeffnet is None:
        # W25 (UX-Test Web 12/2026): kam der Aufruf über „Termin wechseln“ (schon dieser Termin gewählt),
        # sagt die Liste, warum es keine Auswahl gibt; nach der Anmeldung nicht.
        schon_gewaehlt = session.get("schema_name") == termine[0].schema_name
        _termin_setzen(termine[0].schema_name)
        return redirect(url_for("teilnehmerliste", **({"termin": "einzig"} if schon_gewaehlt else {})))

    return render_template("termin_waehlen.html", termine=termine, nicht_geoeffnet=nicht_geoeffnet)


@app.route("/admin/benutzer", methods=["GET", "POST"])
@_admin_erforderlich
def admin_benutzer():
    conn = _postgres_verbindung()
    fehler = None
    if request.method == "POST":
        benutzername = request.form.get("benutzername", "").strip()
        passwort = request.form.get("passwort", "")
        passwort_wiederholung = request.form.get("passwort_wiederholung", "")
        rolle = request.form.get("rolle", "eintragen")
        fehler = _pruefe_benutzername_und_passwort(benutzername, passwort, passwort_wiederholung)
        # Groß-/Kleinschreibung ignorieren, wie beim Login (siehe db.pruefe_login) - sonst
        # könnten "Richter1" und "richter1" als zwei getrennte Konten angelegt werden,
        # obwohl der spätere Login beide als denselben Benutzernamen behandelt.
        if fehler is None and benutzername.lower() in {
            b["benutzername"].lower() for b in db.liste_benutzer(conn)
        }:
            fehler = f"Der Benutzername '{benutzername}' ist bereits vergeben."
        if fehler is None:
            try:
                db.benutzer_anlegen(conn, benutzername, passwort, ist_admin=(rolle == "admin"))
            except Exception:
                # Die Prüfung oben schließt eine doppelte Schreibweise im Normalfall
                # bereits aus, lässt aber (wie bei der Admin-Lösch-Race-Condition, siehe
                # db.benutzer_loeschen) ein kurzes Zeitfenster für zwei gleichzeitige
                # Anfragen offen - der zusätzliche Unique-Index auf LOWER(benutzername)
                # (db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER) fängt genau diesen seltenen
                # Fall dann auf Datenbankebene ab. Statt eines rohen 500-Fehlers bekommt
                # der Admin dieselbe verständliche Meldung wie beim normalen Duplikat.
                conn.rollback()
                fehler = f"Der Benutzername '{benutzername}' ist bereits vergeben."
            else:
                return redirect(url_for("admin_benutzer", angelegt=benutzername))
    benutzer = db.liste_benutzer(conn)
    # UX-Test Web 19.11.2026 (B1): Bestätigung nach „Benutzer anlegen“. Nur für einen Namen, den
    # es wirklich gibt (keine beliebigen Texte über die Adresse).
    meldung = None
    angelegt = request.args.get("angelegt", "") if request.method == "GET" else ""
    gespeichert = {b["benutzername"].lower(): b["benutzername"] for b in benutzer}
    if angelegt and angelegt.lower() in gespeichert:
        meldung = f"Benutzer „{gespeichert[angelegt.lower()]}“ wurde angelegt."
    if request.method == "GET":
        text, ist_fehler = _loeschmeldung_holen(_LOESCHMELDUNG_BENUTZER)
        if ist_fehler:
            fehler = text
        else:
            meldung = text or meldung
    return render_template("admin_benutzer.html", benutzer=benutzer, fehler=fehler, meldung=meldung,
                           benutzername=request.form.get("benutzername", "")[:_BENUTZERNAME_ANZEIGE_MAX],
                           rolle=request.form.get("rolle", ""), nochmal=request.method == "POST")


# --- Löschen von Terminen und Benutzern nur nach Bestätigung (UX-Test Web 25.12.2026) ----------------------
#
# Vorher löschte schon der erste Tipp. Jetzt zeigt ein POST ohne das Feld `bestaetigt` nur die Bestätigungsseite
# (templates/loeschen_bestaetigen.html, ohne JavaScript); erst deren Knopf „Endgültig löschen“ schickt es mit. Beide
# Schritte laufen über dieselbe Route und damit durch dieselben Prüfungen (Administrator, CSRF-Token, bekannter Termin).
# Die Rückfrage gilt nur für das, was sie zeigt: Das Feld `stand` trägt dessen Prüfwert mit; passt er beim Bestätigen
# nicht mehr (oder fehlt er), wird neu gefragt statt gelöscht.

_LOESCHEN_BESTAETIGT = "bestaetigt"
_LOESCHEN_STAND = "stand"
#: Rückmeldung je Seite: Eine Meldung zu einem Konto darf nicht auf „Termine verwalten“ erscheinen und umgekehrt.
_LOESCHMELDUNG_TERMIN = "loeschmeldung_termin"
_LOESCHMELDUNG_BENUTZER = "loeschmeldung_benutzer"


def _loeschen_bestaetigt() -> bool:
    return request.form.get(_LOESCHEN_BESTAETIGT) == "1"


def _loeschen_pruefwert(*angaben) -> str:
    """Prüfwert der Angaben, auf die sich eine Rückfrage bezieht (Feld `stand`)."""
    return hashlib.sha256(json.dumps(angaben, sort_keys=True, default=str).encode()).hexdigest()


def _loeschmeldung_merken(schluessel: str, text: str, fehler: bool = False) -> None:
    """Merkt die Rückmeldung für die nächste Seite in der Sitzung: Der gelöschte Eintrag steht nicht mehr in der
    Datenbank, und Text aus der Adresse zeigt die Seite nie an."""
    session[schluessel] = [text, fehler]


def _loeschmeldung_holen(schluessel: str) -> tuple[str | None, bool]:
    """(Text, Fehler?) der gemerkten Rückmeldung, einmalig."""
    text, fehler = session.pop(schluessel, None) or (None, False)
    return text, fehler


def _gekuerzt(text: str, hoechstens: int) -> str:
    """Für Rückmeldungen in der Sitzung: Ihr Cookie darf nicht zu groß werden, sonst verwirft ihn der Browser."""
    return text if len(text) <= hoechstens else text[:hoechstens - 1] + "…"


@app.route("/admin/benutzer/loeschen", methods=["POST"])
@_admin_erforderlich
def admin_benutzer_loeschen():
    conn = _postgres_verbindung()
    benutzername = request.form.get("benutzername", "")
    benutzer = {b["benutzername"]: b for b in db.liste_benutzer(conn)}
    konto = benutzer.get(benutzername)
    if konto is None:  # inzwischen von jemand anderem gelöscht
        _loeschmeldung_merken(_LOESCHMELDUNG_BENUTZER, "Dieses Konto gibt es nicht mehr.")
        return redirect(url_for("admin_benutzer"))
    name = _gekuerzt(benutzername, 80)
    letzter_admin = konto["ist_admin"] and sum(1 for b in benutzer.values() if b["ist_admin"]) == 1
    if not letzter_admin:
        stand = _loeschen_pruefwert(benutzername, konto["erstellt_am"], bool(konto["ist_admin"]))
        if not _loeschen_bestaetigt() or request.form.get(_LOESCHEN_STAND) != stand:
            return render_template("loeschen_bestaetigen.html", benutzer=konto, pruefwert=stand,
                                   geaendert=_loeschen_bestaetigt(),
                                   eigenes_konto=benutzername == session.get("benutzername"))
        try:
            db.benutzer_loeschen(conn, benutzername)
        except ValueError:  # verbindliche Prüfung: gerade eben der letzte Administrator geworden
            letzter_admin = True
    if letzter_admin:
        _loeschmeldung_merken(
            _LOESCHMELDUNG_BENUTZER,
            f"Benutzer „{name}“ wurde nicht gelöscht: Das ist der letzte Administrator. Ohne Administrator "
            "könnte niemand mehr Termine und Benutzer verwalten. Bitte zuerst einen weiteren Administrator anlegen.",
            fehler=True)
        return redirect(url_for("admin_benutzer"))
    if benutzername == session.get("benutzername"):
        session.clear()
        return redirect(url_for("login"))
    _loeschmeldung_merken(_LOESCHMELDUNG_BENUTZER, f"Benutzer „{name}“ wurde gelöscht.")
    return redirect(url_for("admin_benutzer"))


# --- Termin veröffentlichen/zurückholen über die Web-Oberfläche (Alternative zur
# Kommandozeile sync_termin.py, siehe Modul-Docstring oben) --------------------------
#
# Läuft komplett über Datei-Upload/-Download im Browser statt über einen direkten
# Dateizugriff des Containers auf den Termine-Ordner des Administrators (bewusst so
# entschieden: funktioniert dadurch unabhängig davon, ob der Container später auf
# demselben Rechner oder einem separaten Gerät im Vereinsnetz läuft - siehe "Noch offen"
# in Fortschritt.md zur noch offenen Laufzeitumgebung -, und braucht keine zusätzliche
# Volume-Mount-Konfiguration in compose.yaml).
#
# _ausstehende_downloads hält die nach "Ergebnisse zurückholen" aktualisierte
# Termin-Datei kurzzeitig serverseitig vor (Token -> temporärer Pfad + ursprünglicher
# Dateiname), damit sie auf der folgenden Bestätigungsseite (mit dem Übertragungsbericht)
# tatsächlich heruntergeladen werden kann, statt sie im selben Zug wie den Bericht in
# einer einzigen Antwort ausliefern zu müssen. Ein einfaches Prozess-Dict genügt dafür -
# `app_web.py` läuft als ein einzelner Container-Prozess (siehe Containerfile/waitress),
# nicht über mehrere Worker-Prozesse hinweg verteilt.
#
# QS-Fund (19./20.09.): klickt der Administrator den Download-Link NICHT an (Tab
# geschlossen, Seite verlassen, Browser abgestürzt o. Ä.), blieb der Eintrag hier für
# immer stehen UND - schlimmer - die temporäre .sqlite-Datei mit den personenbezogenen
# Teilnehmer-/Ergebnisdaten lag unbegrenzt lange auf der Festplatte des Containers, ohne
# dass sie je automatisch abgeräumt worden wäre. Jeder Eintrag trägt deshalb jetzt
# zusätzlich seinen Erstellungszeitpunkt; _bereinige_abgelaufene_downloads() löscht
# Einträge (samt Datei), die länger als _DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN nicht
# abgeholt wurden.
_ausstehende_downloads: dict[str, tuple[str, str, float]] = {}

# Wie lange ein Download-Link gültig bleibt, bevor er (samt der zugehörigen temporären
# Datei) automatisch verworfen wird - großzügig genug, um dem Administrator Zeit für den
# Klick auf der Bestätigungsseite zu lassen, aber kurz genug, um personenbezogene Daten
# nicht unnötig lange auf der Festplatte des Containers liegen zu lassen.
_DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN = 15 * 60


def _bereinige_abgelaufene_downloads() -> None:
    """Entfernt alle Einträge aus _ausstehende_downloads, die älter als
    _DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN sind, und löscht dabei jeweils auch die
    zugehörige temporäre Datei von der Festplatte (siehe QS-Kommentar oben). Wird bei
    jedem Aufruf einer admin-geschützten Ansicht ausgeführt (siehe _admin_erforderlich
    unten) - so bleibt kein künftiger neuer Admin-Bereich versehentlich davon
    ausgenommen, und ein Administrator, der irgendetwas im Admin-Bereich tut, räumt dabei
    nebenbei auch verwaiste Downloads vorheriger Sitzungen mit auf."""
    jetzt = time.monotonic()
    abgelaufene_tokens = [
        token for token, (_, _, erstellt_um) in list(_ausstehende_downloads.items())  # Kopie: andere Threads ändern mit
        if jetzt - erstellt_um > _DOWNLOAD_TOKEN_GUELTIGKEIT_SEKUNDEN
    ]
    for token in abgelaufene_tokens:
        eintrag = _ausstehende_downloads.pop(token, None)  # ein anderer Thread kann ihn schon entfernt haben
        if eintrag is None:
            continue
        temp_pfad = eintrag[0]
        try:
            os.remove(temp_pfad)
        except FileNotFoundError:
            # Wurde die Datei bereits anderweitig entfernt (sollte nicht vorkommen,
            # aber kein Grund, die Bereinigung der übrigen Einträge abzubrechen).
            pass


def _hochgeladene_termin_datei_speichern(datei) -> str:
    """Speichert eine per Formular hochgeladene .sqlite-Termin-Datei in eine temporäre
    Datei und liefert deren Pfad - der Aufrufer ist dafür verantwortlich, die Datei
    hinterher wieder zu löschen (os.remove), außer sie wird für einen Download in
    _ausstehende_downloads vorgemerkt."""
    fd, temp_pfad = tempfile.mkstemp(suffix=".sqlite")
    os.close(fd)
    try:
        datei.save(temp_pfad)
    except BaseException:
        # Schlägt das Speichern fehl (z. B. Platte voll), bleibt sonst eine leere
        # Temp-Datei liegen - der Aufrufer bekommt den Pfad ja nie zu sehen.
        try:
            os.remove(temp_pfad)
        except OSError:
            pass
        raise
    return temp_pfad


@app.route("/admin/termine")
@_admin_erforderlich
def admin_termine():
    conn = _postgres_verbindung()
    text, ist_fehler = _loeschmeldung_holen(_LOESCHMELDUNG_TERMIN)
    return render_template("admin_termine.html", termine=db.liste_termine_postgres(conn),
                           geloescht_meldung=None if ist_fehler else text, fehler=text if ist_fehler else None)


def _termin_datei_oeffnen(pfad: str) -> tuple[sqlite3.Connection, dict | None]:
    """(Verbindung, Veranstaltung) einer hochgeladenen Termin-Datei. sqlite3.Error, wenn es keine ist: auch bei einer
    fremden Datenbank mit gleichnamigen Tabellen, denen die Schlüsselspalten fehlen."""
    sqlite_conn = db.init_db(pfad)
    try:
        sqlite_conn.execute("SELECT id FROM teilnehmer LIMIT 1").fetchall()
        sqlite_conn.execute("SELECT teilnehmer_id FROM ergebnisse LIMIT 1").fetchall()
        return sqlite_conn, db.get_veranstaltung(sqlite_conn)
    except BaseException:
        sqlite_conn.close()
        raise


def _ungueltige_termin_datei_fehler(conn, termine=None):
    """Gemeinsame Fehler-Antwort für admin_termin_veroeffentlichen()/
    admin_termin_zurueckholen(), wenn eine hochgeladene .sqlite-Datei zwar die richtige
    Dateiendung hat, ihr Inhalt aber keine gültige SQLite-Datenbank ist (db.init_db()
    scheitert dann mit sqlite3.Error - QS-Fund 21.09.: führte vorher zu einer rohen
    500-Fehlerseite statt der sonst üblichen verständlichen Meldung)."""
    return render_template(
        "admin_termine.html",
        termine=termine if termine is not None else db.liste_termine_postgres(conn),
        fehler="Diese Datei ist keine gültige SHS-Termin-Datei.",
    )


def _dublette_hinweis_pruefen(conn, veranstaltung: dict | None) -> str | None:
    """Prüft VOR dem eigentlichen Export, ob unter den bereits veröffentlichten Terminen
    schon einer mit demselben Verein+Datum existiert (QS-Fund 21.09.: bisher legte jeder
    Klick auf "Veröffentlichen" einen neuen, unabhängigen Termin an, auch wenn Verein+
    Datum bereits als veröffentlichter Termin vorhanden waren). Blockiert das
    Veröffentlichen selbst NICHT (ein Administrator könnte z. B. bewusst einen zweiten,
    korrigierten Stand hochladen wollen) - liefert stattdessen nur einen nicht
    blockierenden Hinweistext für die Erfolgsseite, oder None, falls keine Dublette
    gefunden wurde."""
    if not veranstaltung or not veranstaltung.get("verein") or not veranstaltung.get("datum"):
        return None
    for bestehender in db.liste_termine_postgres(conn):
        if bestehender.verein == veranstaltung["verein"] and bestehender.datum == veranstaltung["datum"]:
            return (
                f"Für „{veranstaltung['verein']}“ am {db.datum_anzeige(veranstaltung['datum'])} steht jetzt ein weiterer "
                "Termin im Web. Die Richter sehen beide. Sag ihnen, in welchem sie eintragen sollen."
            )
    return None


@app.route("/admin/termine/veroeffentlichen", methods=["POST"])
@_admin_erforderlich
def admin_termin_veroeffentlichen():
    conn = _postgres_verbindung()
    datei = request.files.get("sqlite_datei")
    fehler = None
    if not datei or not datei.filename:
        fehler = "Bitte eine .sqlite-Termin-Datei auswählen."
    elif not datei.filename.lower().endswith(".sqlite"):
        fehler = "Das ist keine .sqlite-Termin-Datei."

    if fehler:
        return render_template("admin_termine.html", termine=db.liste_termine_postgres(conn), fehler=fehler)

    temp_pfad = _hochgeladene_termin_datei_speichern(datei)
    try:
        try:
            sqlite_conn, veranstaltung = _termin_datei_oeffnen(temp_pfad)
        except sqlite3.Error:
            return _ungueltige_termin_datei_fehler(conn)
        try:
            dublette_hinweis = _dublette_hinweis_pruefen(conn, veranstaltung)
            termin = db.exportiere_termin_nach_postgres(sqlite_conn, conn)
        except db.AngabenUnzulaessig as unzulaessig:
            return render_template(
                "admin_termine.html", termine=db.liste_termine_postgres(conn), fehler=str(unzulaessig))
        finally:
            sqlite_conn.close()
    finally:
        os.remove(temp_pfad)

    return render_template(
        "admin_termine.html", termine=db.liste_termine_postgres(conn),
        veroeffentlicht=termin, dublette_hinweis=dublette_hinweis,
    )


@app.route("/admin/termine/<schema_name>/zurueckholen", methods=["POST"])
@_admin_erforderlich
def admin_termin_zurueckholen(schema_name):
    conn = _postgres_verbindung()
    termine = db.liste_termine_postgres(conn)
    if schema_name not in {t.schema_name for t in termine}:
        abort(400)

    datei = request.files.get("sqlite_datei")
    fehler = None
    if not datei or not datei.filename:
        fehler = "Bitte dieselbe .sqlite-Termin-Datei hochladen, mit der der Termin veröffentlicht wurde."
    elif not datei.filename.lower().endswith(".sqlite"):
        fehler = "Das ist keine .sqlite-Termin-Datei."

    web_termin = next(t for t in termine if t.schema_name == schema_name)
    if not web_termin.lesbar:
        fehler = "Dieser Termin ist nicht lesbar. Ergebnisse lassen sich nicht zurückholen."
    if fehler:
        return render_template("admin_termine.html", termine=termine, fehler=fehler)

    temp_pfad = _hochgeladene_termin_datei_speichern(datei)
    try:
        try:
            sqlite_conn, datei_termin = _termin_datei_oeffnen(temp_pfad)
        except sqlite3.Error:
            # Wie beim Veröffentlichen (siehe _ungueltige_termin_datei_fehler oben) wird die
            # temporäre Datei bei einer ungültigen/beschädigten Upload-Datei sofort gelöscht -
            # es gibt hier ja keinen nachfolgenden Download-Klick, der sie noch bräuchte.
            os.remove(temp_pfad)
            return _ungueltige_termin_datei_fehler(conn, termine=termine)
        try:
            abweichung = _datei_abweichung_text(datei_termin, web_termin)
            bericht = db.importiere_ergebnisse_aus_postgres(conn, schema_name, sqlite_conn)
        finally:
            sqlite_conn.close()
    except Exception:
        # Anders als beim Veröffentlichen (siehe oben) wird die temporäre Datei hier NUR
        # bei einem Fehler sofort gelöscht - im Erfolgsfall bleibt sie für den
        # nachfolgenden Download-Klick bestehen (siehe unten).
        with suppress(FileNotFoundError):
            os.remove(temp_pfad)
        raise

    # Die soeben aktualisierte Datei wird NICHT sofort mitgeschickt (die Antwort zeigt
    # stattdessen den Übertragungsbericht), sondern kurz für den nachfolgenden Download-
    # Klick vorgehalten - siehe Kommentar bei _ausstehende_downloads oben.
    token = secrets.token_urlsafe(16)
    download_name = secure_filename(datei.filename) or "termin.sqlite"
    _ausstehende_downloads[token] = (temp_pfad, download_name, time.monotonic())

    return render_template(
        "admin_termine.html", termine=db.liste_termine_postgres(conn),
        zurueckgeholt_bericht=bericht, zurueckgeholt_token=token, zurueckgeholt_name=download_name,
        zurueckgeholt_abweichung=abweichung,
    )


def _datei_abweichung_text(datei_termin: dict | None, web_termin) -> str | None:
    """Hinweis, wenn Verein oder Prüfungsdatum der hochgeladenen Datei nicht zum Web-Termin passen (vermutlich die
    falsche Datei). Kein Vergleich, wo eine Seite nichts oder keinen Text eingetragen hat; gesperrt wird nichts."""
    verein, datum = (wert if isinstance(wert, str) else None
                     for wert in ((datei_termin or {}).get("verein"), (datei_termin or {}).get("datum")))
    paare = [("Verein", verein, web_termin.verein), ("Datum", db.datum_anzeige(datum), db.datum_anzeige(web_termin.datum))]
    teile = [f"{was} in der Datei „{datei}“, im Web „{web}“" for was, datei, web in paare
             if datei and web and str(datei).strip().casefold() != str(web).strip().casefold()]
    return f"Datei und Web-Termin passen nicht zusammen: {'; '.join(teile)}. Ist es die richtige Datei?" if teile else None


@app.route("/admin/termine/download/<token>")
@_admin_erforderlich
def admin_termin_download(token):
    eintrag = _ausstehende_downloads.pop(token, None)
    if eintrag is None:
        abort(404)
    temp_pfad, download_name, _ = eintrag
    with open(temp_pfad, "rb") as f:
        daten = f.read()
    os.remove(temp_pfad)
    return send_file(io.BytesIO(daten), as_attachment=True, download_name=download_name)


def _termin_stand_zum_loeschen(conn, termin) -> tuple[dict | None, str]:
    """(Zählstand, Prüfwert) für die Rückfrage vor dem Löschen. Der Prüfwert umfasst alle Ergebniszeilen: Auch eine
    einzelne neue Disziplin, die den Zählstand nicht ändert, lässt neu fragen. Lässt sich der Termin nicht auswerten,
    bleibt er löschbar: Zählstand None, der Prüfwert steht dann nur für den Termin selbst."""
    if not termin.lesbar:
        return None, _loeschen_pruefwert(termin.schema_name, termin.erstellt_am, None)
    try:
        db.oeffne_termin_postgres(conn, termin.schema_name)
        zeilen = _listen_zeilen(conn)
        inhalt = [[z["teilnehmer"]["id"] for z in zeilen], sorted(db.ergebnisse_je_teilnehmer(conn).items())]
        stand = _zaehlstand(zeilen)
    except Exception:
        app.logger.exception("Termin lässt sich vor dem Löschen nicht auswerten")
        conn.rollback()
        stand = inhalt = None
    return stand, _loeschen_pruefwert(termin.schema_name, termin.erstellt_am, inhalt)


@app.route("/admin/termine/<schema_name>/loeschen", methods=["POST"])
@_admin_erforderlich
def admin_termin_loeschen(schema_name):
    conn = _postgres_verbindung()
    # Codeprüfung 22.09., G7: wie bei admin_termin_zurueckholen nur Schemas zulassen, die
    # tatsächlich als Termin registriert sind - sonst reichte der Schema-Name aus der URL
    # (allein durch db._pruefe_schema_name auf das Namensmuster geprüft) ungefiltert bis
    # zum "DROP SCHEMA ... CASCADE" durch.
    try:
        termin = next((t for t in db.liste_termine_postgres(conn) if t.schema_name == schema_name), None)
    except Exception:  # ein Termin stört die ganze Liste: Löschen muss trotzdem gehen
        app.logger.exception("Terminliste nicht lesbar, Löschen nach dem Registry-Eintrag")
        conn.rollback()
        termin = db.termin_aus_registry(conn, schema_name)
    if termin is None:
        if not re.fullmatch(r"termin_[0-9]+", schema_name):
            abort(400)
        _loeschmeldung_merken(_LOESCHMELDUNG_TERMIN, "Der Termin wurde schon gelöscht.")
    else:
        stand, pruefwert = _termin_stand_zum_loeschen(conn, termin)
        if not _loeschen_bestaetigt() or request.form.get(_LOESCHEN_STAND) != pruefwert:
            return render_template("loeschen_bestaetigen.html", termin=termin, stand=stand, pruefwert=pruefwert,
                                   geaendert=_loeschen_bestaetigt())
        conn.rollback()  # Lesesperren freigeben, siehe db.loesche_termin_postgres
        geloescht = db.loesche_termin_postgres(conn, schema_name)
        ohne_verein = "(ohne Vereinsnamen)" if termin.lesbar else schema_name
        name = ", ".join(teil for teil in (_gekuerzt(termin.verein or ohne_verein, 80), _gekuerzt(termin.ort or "", 40),
                                           _gekuerzt(db.datum_anzeige(termin.datum) or "", 40)) if teil)
        _loeschmeldung_merken(_LOESCHMELDUNG_TERMIN,
                              f"Der Termin „{name}“ wurde {'' if geloescht else 'schon '}gelöscht.")
    # Falls der Administrator gerade selbst mit diesem (jetzt gelöschten) Termin arbeitet,
    # die Auswahl zurücksetzen - sonst würde der nächste Aufruf einer
    # "_termin_erforderlich"-Ansicht auf ein nicht mehr existierendes Schema treffen.
    if session.get("schema_name") == schema_name:
        _termin_setzen(None)
    return redirect(url_for("admin_termine"))


def _name_passt_zur_suche(teilnehmer: dict, suche: str) -> bool:
    """Suche nach Name oder Hund (Teilnehmerliste und Ergebnistabelle): jedes durch Leerzeichen
    getrennte Wort muss in Nachname, Vorname oder Hund vorkommen (Groß-/Kleinschreibung egal)."""
    woerter = suche.casefold().split()
    text = " ".join(
        str(teilnehmer[feld] or "") for feld in ("nachname", "vorname", "rufname_hund")
    ).casefold()
    return all(w in text for w in woerter)


def _listen_zeilen(conn) -> list[dict]:
    """Alle Starts des Termins mit Prüfung, Status und Disziplinen, wie sie die Teilnehmerliste zeigt; Reihenfolge wie
    in der Tabelle (nach Start-Nr., ohne Nummer am Ende)."""
    # "keine Teilnahme"-Teilnehmer (Nutzerwunsch 02.10.2026) werden schon beim
    # Veröffentlichen nicht übertragen - der Filter dort ist nur die Absicherung dafür.
    alle_teilnehmer = _tabellen_teilnehmer(conn, {"lk": "", "nr": "", "q": ""})
    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    # W20 (UX-Test Web 12/2026): Teilbewertung nach einem Abbruch aus der Auswertung (eine Regel, wie der
    # Bogen), einmal je Aufruf berechnet - nur die Punkte, keine Plätze.
    teilbewertung_je_id = {int(e.id): e.wertnote.punkte for e in db.berechne_auswertung(conn)[0]
                           if e.wertnote.teilbewertung}
    return [
        {
            "teilnehmer": t,
            "label": db.leistungsklasse_label(t),
            "status": _listen_status(t, ergebnis_je_id.get(t["id"]) or {}, teilbewertung_je_id.get(t["id"])),
            "ergebnis": ergebnis_je_id.get(t["id"]) or {},  # für den Status in den gewählten Disziplinen
            # UX-Test Web 19.11.2026 (A1): Links zum Online-Bewertungsbogen je Disziplin.
            "disziplinen": _disziplinen_von(t),
        }
        for t in alle_teilnehmer
    ]


def _zaehlstand(zeilen: list[dict]) -> dict:
    """W19: Zählstand über die `zeilen` von _listen_zeilen (mit Disziplinwahl: _zeilen_der_wahl). „offen“ heißt: noch nicht fertig (Status offen
    oder teilweise), „angefangen“ davon die teilweisen. Abbruch und Disqualifikation zählen seit 25.12.2026 eigens,
    damit die Summe aufgeht."""
    arten = [z["status"]["art"] for z in zeilen]
    return {"gesamt": len(arten), "bewertet": arten.count("fertig"), "offen": sum(1 for a in arten if a in _LISTE_OFFEN),
            "angefangen": arten.count("teilweise"), "abbruch": arten.count("abbruch"), "dq": arten.count("dq")}


# --- Disziplinwahl der Richter (Marco 29.12.2026) ------------------------------------------------------
#
# In der Teilnehmerliste tippt der Richter an, was er richtet. Liste, Zählstand, „Nur offene“ und der Link zum nächsten
# offenen Start richten sich danach. Die Wahl steht in der Sitzung und gilt für ihren Termin, bis zum Abmelden oder
# Terminwechsel (_termin_setzen). Sie ändert nur die Anzeige: keine Rechte, kein Schreibweg, nicht die Ergebnistabelle.

_WAHL_SCHLUESSEL = "disziplinwahl"


def _disziplinwahl(zeilen: list[dict]) -> tuple[list[str], list[str]]:
    """(angebotene, gewählte) Disziplinen zu allen Starts des Termins (`zeilen` von _listen_zeilen). Gewählt ist nichts,
    wenn die Wahl nichts einschränkt: keine, oder alle angebotenen (dazu zählt auch ein Termin mit nur einer Disziplin)."""
    angebot = [d for d in db.ALLE_DISZIPLINEN if any(d in z["disziplinen"] for z in zeilen)]
    gemerkt = session.get(_WAHL_SCHLUESSEL)
    if not isinstance(gemerkt, dict) or gemerkt.get("termin") != session.get("schema_name"):
        return angebot, []
    disziplinen = gemerkt.get("disziplinen")
    gewaehlt = [d for d in angebot if isinstance(disziplinen, list) and d in disziplinen]
    return angebot, gewaehlt if len(gewaehlt) < len(angebot) else []


def _zeilen_der_wahl(zeilen: list[dict], gewaehlt: Collection[str]) -> list[dict]:
    """Die Starts mit mindestens einer gewählten Disziplin, mit dem Status nur in den gewählten: Ein Dreikampf mit
    fertigem Trümmerfeld ist für den Richter im Trümmerfeld fertig. Ohne Wahl unverändert alle."""
    if not gewaehlt:
        return zeilen
    auswahl = []
    for z in zeilen:
        disziplinen = [d for d in z["disziplinen"] if d in gewaehlt]
        if disziplinen and disziplinen != z["disziplinen"] and z["status"]["art"] not in ("dq", "abbruch"):
            z = {**z, "status": _listen_status(z["teilnehmer"], z["ergebnis"], disziplinen=disziplinen)}
        if disziplinen:
            auswahl.append(z)
    return auswahl


@app.route("/disziplinwahl", methods=["POST"])
@_login_erforderlich
def disziplin_waehlen():
    """Merkt die Disziplinwahl (Feld `disziplinen`: die ganze neue Wahl mit Komma getrennt, leer = alle zeigen) und führt
    zurück zur Liste mit derselben Suche. Unbekannte Werte zählen nicht; bleibt nichts übrig, ändert sich nichts. Ohne
    _termin_erforderlich, weil es keine Eingaben zu retten gibt: Die Seite eines anderen Termins ändert nichts."""
    if request.form.get(_TERMIN_FELD, "") != (session.get("schema_name") or ""):
        return redirect(url_for("teilnehmerliste", termin="gewechselt"))
    roh = request.form.get("disziplinen")
    genannt = (roh or "").split(",")
    gewaehlt = [d for d in db.ALLE_DISZIPLINEN if d in genannt]
    if gewaehlt:
        session[_WAHL_SCHLUESSEL] = {"termin": session.get("schema_name"), "disziplinen": gewaehlt}
    elif roh == "":
        session.pop(_WAHL_SCHLUESSEL, None)
    return redirect(url_for("teilnehmerliste", q=_listen_suche(request.form) or None,
                            offen=1 if request.form.get("offen") == "1" else None))


def _naechster_offener(zeilen: list[dict], nach_id: int | None, gewaehlt: Collection[str] = ()) -> dict | None:
    """Nächster offener Start in der Reihenfolge von `zeilen` (_listen_zeilen), gesucht ab dem Start `nach_id` und
    nach dem letzten wieder von vorn, zuletzt dieser selbst; None, wenn keiner offen ist. Mit Disziplinwahl
    (`gewaehlt`) nur Starts, in denen eine gewählte Disziplin fehlt; `nach_id` muss selbst nicht dazugehören."""
    offen = {z["teilnehmer"]["id"] for z in _zeilen_der_wahl(zeilen, gewaehlt) if z["status"]["art"] in _LISTE_OFFEN}
    reihe = [z["teilnehmer"] for z in zeilen]
    position = next((i for i, t in enumerate(reihe) if t["id"] == nach_id), -1)
    return next((t for t in reihe[position + 1:] + reihe[:position + 1] if t["id"] in offen), None)


@app.route("/teilnehmer")
@_termin_erforderlich
def teilnehmerliste(conn):
    veranstaltung = db.get_veranstaltung(conn)
    alle_zeilen = _listen_zeilen(conn)
    angebot, gewaehlt = _disziplinwahl(alle_zeilen)
    zeilen = _zeilen_der_wahl(alle_zeilen, gewaehlt)
    stand = _zaehlstand(zeilen)
    gespeichert = request.args.get("gespeichert", "")
    naechster = _naechster_offener(
        alle_zeilen, int(gespeichert) if gespeichert.isascii() and gespeichert.isdigit() and len(gespeichert) <= 9 else None,
        gewaehlt)
    meldung = _meldung_nach_einzelseite(conn)
    if meldung:
        meldung += _letzter_start_hinweis()
    meldung = _mit_auch_dq_hinweis(conn, meldung)
    suche = _listen_suche(request.args)
    zeilen = _zeilen_zur_suche(zeilen, suche)
    nur_offene = request.args.get("offen") == "1"  # W19: Filter „nur offene“
    if nur_offene:
        zeilen = [z for z in zeilen if z["status"]["art"] in _LISTE_OFFEN]
    # Treffer, die nur wegen der Disziplinwahl nicht dastehen (mit demselben Filter „Nur offene“).
    verdeckt = 0
    if suche and gewaehlt:
        treffer = [z for z in _zeilen_zur_suche(alle_zeilen, suche)
                   if not nur_offene or z["status"]["art"] in _LISTE_OFFEN]
        verdeckt = len({z["teilnehmer"]["id"] for z in treffer} - {z["teilnehmer"]["id"] for z in zeilen})
    # W25: „Termin wechseln“ bei nur einem Termin (termin_waehlen leitet dann mit ?termin=einzig hierher).
    hinweis = {"einzig": "Es ist nur ein Termin veröffentlicht.",
               "gewechselt": "Die Seite gehörte zu einem anderen Termin. Bitte tippe hier noch einmal an, was du richtest.",
               }.get(request.args.get("termin", ""))
    # Jeder Knopf schickt die ganze neue Wahl mit: Doppeltes Antippen oder eine ältere Seite kehrt nichts um.
    knoepfe = [{"text": _DISZIPLIN_KURZ[d], "gewaehlt": d in gewaehlt,
                "wert": ",".join(x for x in angebot if (x in gewaehlt) != (x == d))} for d in angebot]
    return render_template("teilnehmerliste.html", veranstaltung=veranstaltung, zeilen=zeilen,
                           suche=suche, nur_offene=nur_offene, stand=stand, meldung=meldung,
                           hinweis=hinweis, naechster=naechster, gewaehlt=gewaehlt, verdeckt=verdeckt,
                           wahl_knoepfe=knoepfe if len(angebot) > 1 else [], gesamt=len(alle_zeilen),
                           alle_disziplinen=db.ALLE_DISZIPLINEN, kurznamen=_DISZIPLIN_KURZ)


def _listen_suche(werte) -> str:
    """Suchtext der Teilnehmerliste aus Adresse oder Formular."""
    return (werte.get("q") or "").strip()[:80]


def _zeilen_zur_suche(zeilen: list[dict], suche: str) -> list[dict]:
    """Suche der Teilnehmerliste (Marco 10.11.2026, wie im Desktop-Programm): jedes Wort in Nachname, Vorname oder Hund.
    W18 (UX-Test Web 12/2026): eine reine Zahl sucht die Start-Nr. (der Prüfungsleiter ruft Nummern)."""
    if suche.isascii() and suche.isdigit():
        return [z for z in zeilen if z["teilnehmer"]["startnummer"] == int(suche)]
    return [z for z in zeilen if _name_passt_zur_suche(z["teilnehmer"], suche)] if suche else zeilen


#: Kurze Namen der Disziplinen für die Bogen-Knöpfe der Liste, wie in den Prüfungsbezeichnungen („Trümmer LK 1“).
_DISZIPLIN_KURZ = {d: db.pruefung_bezeichnung("ED", 1, d).removesuffix(" LK 1") for d in db.ALLE_DISZIPLINEN}

#: W19: Status-Arten der Teilnehmerliste, die als „offen“ zählen (Zählstand und Filter „nur offene“).
_LISTE_OFFEN = ("offen", "teilweise")


def _listen_status(teilnehmer: dict, ergebnis: dict, teilbewertung: int | None = None,
                   disziplinen: list[str] | None = None) -> dict:
    """Status eines Teilnehmers in der Teilnehmerliste (UX-Test Web 19.11.2026, B2, Marco: vier
    Stufen; vorher nur „offen“/„bewertet“, auch bei Disqualifikation und Abbruch). Liefert Text
    und Art (Name der CSS-Klasse status-<art>):
      - „disqualifiziert“ (dq) bzw. „Abbruch“ (abbruch) haben Vorrang,
      - „bewertet“ (fertig): alle Disziplinen mit Suche UND Anzeige,
      - „teilweise“ (teilweise): etwas eingetragen, aber nicht alles vollständig; beim Dreikampf mit
        Zähler „(n von 3)“ = vollständige Disziplinen (seit 20.11.2026 zählt auch eine angefangene
        Disziplin, z. B. nur die Suche, Marco nach der QS in U13),
      - „offen“ (offen): noch nichts eingetragen.
    PO5 (Marco 15.12.2026): ein Grund der Disqualifikation steht in Klammern dahinter.
    W20 (UX-Test Web 12/2026): „bewertet“ mit der Summe („bewertet: 182 Punkte“), ein Abbruch mit
    `teilbewertung` (Punkte laut db.berechne_auswertung) als „Abbruch: Teilbewertung n Punkte“; keine Plätze.
    Mit `disziplinen` (Disziplinwahl, _zeilen_der_wahl) zählt nur dieser Teil der Prüfung; ist er fertig, steht
    „Trümmerfeld gespeichert“ da wie im Bogen, keine Summe, weil die Prüfung noch nicht fertig sein muss."""
    if ergebnis.get("disqualifiziert"):
        return {"text": _dq_text(ergebnis), "art": "dq"}
    if ergebnis.get("abbruch"):
        text = "Abbruch" if teilbewertung is None else f"Abbruch: Teilbewertung {teilbewertung} Punkte"
        return {"text": text, "art": "abbruch"}
    nur_teil = disziplinen is not None
    disziplinen = disziplinen or _disziplinen_von(teilnehmer)
    fertig = sum(1 for d in disziplinen if db.disziplin_punkte(ergebnis, d) is not None)
    angefangen = any(ergebnis.get(spalte) is not None for d in disziplinen for spalte in db.DISZIPLIN_SPALTEN[d])
    if fertig == len(disziplinen) and nur_teil:
        return {"text": f"{' und '.join(disziplinen)} gespeichert", "art": "fertig"}
    if fertig == len(disziplinen):
        summe = sum(db.disziplin_punkte(ergebnis, d) for d in disziplinen)
        return {"text": f"bewertet: {summe} Punkte", "art": "fertig"}
    if angefangen:
        text = f"teilweise ({fertig} von {len(disziplinen)})" if len(disziplinen) > 1 else "teilweise"
        return {"text": text, "art": "teilweise"}
    return {"text": "offen", "art": "offen"}


def _meldung_nach_einzelseite(conn) -> str | None:
    """Bestätigung in der Teilnehmerliste nach dem Speichern auf der Einzelseite (UX-Test Web
    19.11.2026, B2: vorher kam man ohne jede Rückmeldung zurück zur Liste). Die Einzelseite leitet
    mit ?gespeichert=<id>&aenderung=0|1 hierher; unbekannte oder ungültige Werte zeigen nichts."""
    wert = request.args.get("gespeichert", "")
    if not (wert.isascii() and wert.isdigit()) or len(wert) > 9:  # riesige Zahlen: OverflowError in SQLite
        return None
    teilnehmer = db.get_teilnehmer(conn, int(wert))
    if teilnehmer is None or teilnehmer.get("keine_teilnahme"):
        return None
    # W21 (UX-Test Web 12/2026): mit Start-Nr., wie nach „Speichern, nächster Start“ im Bogen.
    nummer = f"Start-Nr. {teilnehmer['startnummer']}, " if teilnehmer.get("startnummer") else ""
    name = f"{nummer}{teilnehmer['nachname']}, {teilnehmer['vorname']}"
    if request.args.get("aenderung") == "0":
        return f"Keine Änderungen zu speichern ({name})."
    return f"Gespeichert: {name}."


# Umfang einer Disqualifikation ab der neuen PO (Marco 23.12.2026, db_disqualifikation): Eine Änderung kann
# weitere Starts mit treffen; davor steht die Bestätigungsseite (_dq_bestaetigen). Die IDs der so geänderten
# Starts merkt sich die Sitzung (nur Zahlen, an den Termin gebunden), bis die nächste Seite mit Meldung sie
# nennt - auch über die Weiterleitungen nach dem Speichern hinweg. Name und Startnummer kommen beim
# Anzeigen aus der Datenbank, nie Text aus Formular oder Adresse.
_AUCH_DQ_SCHLUESSEL = "auch_dq"
_AUCH_DQ_MAX = 50
#: Starts, deren Disqualifikation dabei mit zurückgenommen wurde.
_DQ_ZURUECK_SCHLUESSEL = "dq_zurueck"


def _auch_dq_merken(ids: list[int], schluessel: str = _AUCH_DQ_SCHLUESSEL) -> None:
    """Merkt die IDs mit disqualifizierter Starts für _mit_auch_dq_hinweis (mit
    schluessel=_DQ_ZURUECK_SCHLUESSEL die der mit zurückgenommenen Disqualifikationen)."""
    if not ids:
        return
    gemerkt = session.get(schluessel)
    bisher = gemerkt["ids"] if isinstance(gemerkt, dict) and gemerkt.get("termin") == session.get("schema_name") else []
    neu = [i for i in bisher if isinstance(i, int)] + [i for i in ids if i not in bisher]
    session[schluessel] = {"termin": session.get("schema_name"), "ids": neu[:_AUCH_DQ_MAX]}


def _gemerkte_ids(schluessel: str) -> list[int]:
    """Holt (und vergisst) die für den aktuellen Termin gemerkten IDs unter `schluessel`."""
    gemerkt = session.pop(schluessel, None)
    if not isinstance(gemerkt, dict) or gemerkt.get("termin") != session.get("schema_name"):
        return []
    return [tid for tid in gemerkt.get("ids") or [] if isinstance(tid, int)]


def _dq_folgen_merken(plan: db.DqVorschau | None) -> None:
    """Merkt nach dem erfolgreichen Schreiben (nach dem Commit), welche weiteren Starts der Plan geändert hat."""
    if plan is None:
        return
    _auch_dq_merken([tid for tid in plan.weitere if plan.vorher[tid] is None and plan.nachher[tid] is not None])
    _auch_dq_merken([tid for tid in plan.weitere if plan.nachher[tid] is None], _DQ_ZURUECK_SCHLUESSEL)


def _start_verweis(t: dict, bevorzugt: str | None = None) -> Markup:
    """W13/W14 (UX-Test Web 12/2026): „Start-Nr. N“ (ohne Startnummer „Nachname, Vorname“) als Link zum
    Bewertungsbogen dieses Starts - Disziplin `bevorzugt`, wenn der Start sie hat, sonst seine erste
    (Dreikampf: Trümmerfeld). Ein zurückgezogener Start („keine Teilnahme“) hat keinen Bogen: dann nur
    Text. Alle Teile werden maskiert (Markup.format)."""
    text = f"Start-Nr. {t['startnummer']}" if t.get("startnummer") else f"{t['nachname']}, {t['vorname']}"
    if t.get("keine_teilnahme"):
        return Markup("{}").format(text)
    disziplinen = _disziplinen_von(t)
    disziplin = bevorzugt if bevorzugt in disziplinen else disziplinen[0]
    return Markup('<a href="{}">{}</a>').format(
        url_for("bewertungsbogen", teilnehmer_id=t["id"], disziplin=disziplin), text)


def _dq_start_text(t: dict) -> str:
    """„Start-Nr. 12, Nachname, Vorname mit Hund (Trümmer LK 1)“ für Bestätigungsseite und Hinweise."""
    nummer = f"Start-Nr. {t['startnummer']}, " if t.get("startnummer") else ""
    hund = f" mit {t['rufname_hund']}" if t.get("rufname_hund") else ""
    zusatz = ", keine Teilnahme" if t.get("keine_teilnahme") else ""
    return f"{nummer}{t['nachname']}, {t['vorname']}{hund} ({db.leistungsklasse_label(t)}{zusatz})"


def _mit_auch_dq_hinweis(conn, meldung: str | None) -> str | None:
    """Hängt an `meldung` an, welche weiteren Starts beim letzten Speichern mit disqualifiziert bzw. mit
    zurückgenommen wurden (_dq_folgen_merken), und vergisst sie dabei."""
    hinweise = [meldung] if meldung else []
    for schluessel, text in ((_AUCH_DQ_SCHLUESSEL, "Auch disqualifiziert"),
                             (_DQ_ZURUECK_SCHLUESSEL, "Disqualifikation auch zurückgenommen")):
        starts = [db.get_teilnehmer(conn, tid) for tid in _gemerkte_ids(schluessel)]
        namen = [_dq_start_text(t) for t in starts if t is not None]
        if namen:
            hinweise.append(f"{text}: {'; '.join(namen)}.")
    return " ".join(hinweise) if hinweise else None


def _feld_zu_text(formular, name: str) -> str:
    return (formular.get(name) or "").strip()


def _disziplin_text_werte(formular, disziplin: str) -> tuple[str, str]:
    """Rohe (nicht geparste) Formulartexte einer Disziplin - gemeinsame Grundlage sowohl
    für die Validierung (_pruefe_und_parse_formular) als auch für den
    Lost-Update-Vergleich (siehe _geladene_werte_aus_formular/ergebnis_erfassen)."""
    return _feld_zu_text(formular, f"suche_{disziplin}"), _feld_zu_text(formular, f"anzeige_{disziplin}")


def _disziplin_unveraendert(formular, disziplin: str, geladene_werte: dict) -> bool:
    """True, wenn der Richter diese Disziplin seit dem Laden der Seite NICHT verändert hat
    (abgeschickter Text == versteckter "geladen_*"-Text) - Grundlage sowohl für den
    Lost-Update-Schutz beim Speichern (siehe ergebnis_erfassen) als auch für die
    Vollständigkeitsprüfung in _pruefe_und_parse_formular. Fehlt ein "geladen_*"-Feld,
    gilt die Disziplin als verändert (siehe _feld_roh)."""
    geladen = geladene_werte[disziplin]
    return None not in geladen and _disziplin_text_werte(formular, disziplin) == geladen


#: UX-Test Web 12/2026 (W7, Marco 16.12.2026): Zusatz zur Meldung „Bitte Suche UND Anzeige eintragen …“,
#: wenn ein Abbruch gewählt ist - ein fehlender Teil wird mit 0 eingetragen (historie/2026-11.md, R7).
_ABBRUCH_NULL_HINWEIS = "Keine Anzeige mehr? Dann 0 eintragen."


def _pruefe_und_parse_formular(
    formular, disziplinen: list[str], geladene_werte: dict | None = None, abbruch: bool = False
) -> tuple[dict, str | None]:
    """Parst und validiert die Formularfelder einer Ergebniserfassung. Liefert
    (Werte je Disziplin als {disziplin: (suche, anzeige)}, Fehlertext oder None).

    Codeprüfung 22.09., G6: zusätzlich die gemeinsame Regel "Suche UND Anzeige oder
    keins von beiden" (db.pruefe_ergebnis_eingabe, dieselbe wie in der Desktop-Version) -
    bisher speicherte das Web eine halb ausgefüllte Disziplin klaglos. Geprüft werden
    dabei NUR vom Richter veränderte Disziplinen (siehe _disziplin_unveraendert, dafür
    geladene_werte aus _geladene_werte_aus_formular): eine unveränderte Disziplin wird
    ohnehin nicht gespeichert (Lost-Update-Schutz), und ein bereits halb gespeicherter
    Altbestand (z. B. aus der Zeit vor dieser Prüfung) darf das Speichern der ANDEREN
    Disziplinen desselben Dreikampf-Teilnehmers nicht blockieren. Ohne geladene_werte
    (None) werden alle Disziplinen geprüft.

    Die Wertebereiche (0-60 Suchleistung, 0-40 Anzeigeleistung) werden hier bewusst
    VOR dem Speichern geprüft, nicht erst über die CHECK-Constraints der Datenbank
    abgefangen - eine fehlgeschlagene Anweisung würde bei PostgreSQL sonst die laufende
    Transaktion in einen Fehlerzustand versetzen (erst durch ROLLBACK wieder nutzbar).
    Da hier ohnehin für jede Anfrage eine frische Verbindung verwendet wird (siehe
    _postgres_verbindung) und der _PostgresConnection-Wrapper in db.py rollback()
    anbietet, wäre das zwar unkritisch, sauberer und mit besserer Fehlermeldung für die
    Richter ist aber, das erst gar nicht so weit kommen zu lassen."""
    werte: dict[str, tuple[int | None, int | None]] = {}
    for disziplin in disziplinen:
        suche_text, anzeige_text = _disziplin_text_werte(formular, disziplin)
        try:
            suche = int(suche_text) if suche_text else None
            anzeige = int(anzeige_text) if anzeige_text else None
        except ValueError:
            return {}, f"Bitte bei {disziplin} nur Zahlen eintragen."
        if suche is not None and not (0 <= suche <= db.SUCHE_MAX):
            return {}, f"Suchleistung {disziplin}: nur Werte von 0 bis {db.SUCHE_MAX} möglich."
        if anzeige is not None and not (0 <= anzeige <= db.ANZEIGE_MAX):
            return {}, f"Anzeigeleistung {disziplin}: nur Werte von 0 bis {db.ANZEIGE_MAX} möglich."
        if geladene_werte is None or not _disziplin_unveraendert(formular, disziplin, geladene_werte):
            unvollstaendig = db.pruefe_ergebnis_eingabe(suche, anzeige)
            if unvollstaendig is not None:
                zusatz = f" {_ABBRUCH_NULL_HINWEIS}" if abbruch else ""  # W7, `abbruch`: ein Abbruch ist gewählt
                return {}, f"{disziplin}: {unvollstaendig}{zusatz}"
        werte[disziplin] = (suche, anzeige)
    return werte, None


def _feld_roh(formular, name: str) -> str | None:
    """Wie _feld_zu_text, liefert aber None statt einer leeren Zeichenkette, wenn das
    Feld im Formular komplett FEHLT (nicht bloß leer ist) - wichtig für den
    Lost-Update-Vergleich in _geladene_werte_aus_formular unten: ein fehlendes
    "geladen_*"-Feld bedeutet "keine Information über den ursprünglich geladenen Stand
    vorhanden" und muss deshalb IMMER als "verändert" (also: speichern) behandelt werden
    - sicherer Standard, lieber einmal zu viel speichern als eine echte Eingabe
    stillschweigend verwerfen."""
    wert = formular.get(name)
    return None if wert is None else wert.strip()


def _geladene_werte_aus_formular(formular, disziplinen: list[str]) -> dict[str, tuple[str | None, str | None]]:
    """Liest die beim Laden der Seite (GET, siehe ergebnis_erfassen/_zeilen_aus_ergebnis)
    in versteckten Formularfeldern ("geladen_suche_<disziplin>"/"geladen_anzeige_
    <disziplin>", siehe templates/ergebnis_erfassen.html) mitgeschickten Werte je
    Disziplin aus - der zu diesem Zeitpunkt sichtbare DB-Stand. Dient als
    Vergleichsbasis gegen die gerade abgeschickten Formularwerte, um einen "Lost Update"
    bei gleichzeitiger Bearbeitung verschiedener Disziplinen desselben
    Dreikampf-Teilnehmers durch zwei Richter zu vermeiden (QS-Fund 21.09., siehe
    ergebnis_erfassen: ohne das überschrieb ein Richter beim Speichern IMMER alle drei
    Disziplinen mit dem bei ihm noch alten Stand, auch die von einem anderen Richter
    zwischenzeitlich geänderte). Hat die Seite neben einer offenen Eingabe einen fremden Stand gezeigt (_GEZEIGT_FELD),
    gilt dieser."""
    return {
        disziplin: _paar_lesen(_feld_roh(formular, f"{_GEZEIGT_FELD}{disziplin}")) or (
            _feld_roh(formular, f"geladen_suche_{disziplin}"), _feld_roh(formular, f"geladen_anzeige_{disziplin}"))
        for disziplin in disziplinen
    }


#: Vergleichsstand, der zu keinem gespeicherten Stand passt und deshalb immer einen Konflikt ergibt: je Teil eines Paares
#: bzw. als DQ-Teil, als Notiz ein Zeichen, das niemand eintippt. Für eine offene Eingabe, der der gespeicherte Stand
#: beim Wiederanzeigen gerade gleicht: Was danach gespeichert wird, stand nie daneben.
_PASST_NIE, _NOTIZ_PASST_NIE = "?", "\N{REPLACEMENT CHARACTER}"
_PAAR_PASST_NIE = (_PASST_NIE, _PASST_NIE)


def _paar_lesen(text: str | None) -> tuple[str, str] | None:
    """„41,21“ -> ("41", "21"); None, wenn der Text fehlt oder kaputt ist."""
    teile = tuple((text or "").split(","))
    if teile == _PAAR_PASST_NIE:
        return teile
    return teile if len(teile) == 2 and all(not w or (w.isascii() and w.isdigit()) for w in teile) else None


def _wert_zu_text(wert: int | None) -> str:
    return "" if wert is None else str(wert)


def _zeilen_aus_ergebnis(ergebnis: dict, disziplinen: list[str]) -> list[dict]:
    """Baut die Zeilen fürs Formular-Template beim erstmaligen Laden der Seite (GET) aus
    dem aktuellen DB-Stand auf - "suche"/"anzeige" (für die sichtbaren Eingabefelder)
    und "geladen_suche"/"geladen_anzeige" (für die versteckten Vergleichsfelder, siehe
    _geladene_werte_aus_formular) sind hier bewusst identisch: der "geladene" Stand ist
    genau der, der beim GET sichtbar war."""
    zeilen = []
    for disziplin in disziplinen:
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        suche_text = _wert_zu_text(ergebnis.get(spalte_suche))
        anzeige_text = _wert_zu_text(ergebnis.get(spalte_anzeige))
        zeilen.append({
            "disziplin": disziplin,
            "suche": suche_text, "anzeige": anzeige_text,
            "geladen_suche": suche_text, "geladen_anzeige": anzeige_text,
        })
    return zeilen


def _zeilen_aus_formular(formular, disziplinen: list[str]) -> list[dict]:
    """Baut die Zeilen fürs Formular-Template nach einem Validierungsfehler (POST) aus
    den GERADE ABGESCHICKTEN Werten auf, NICHT aus dem (ggf. davon abweichenden)
    DB-Stand - QS-Fund 21.09.: sonst gingen bei einem Fehler in einer Disziplin (z. B.
    Wert außerhalb 0-60) auch die korrekt eingegebenen Werte der übrigen Disziplinen
    derselben Absendung verloren. Die "geladen_*"-Felder werden dabei UNVERÄNDERT aus
    dem Formular übernommen (sie stammen aus dem ursprünglichen GET-Aufruf und müssen für
    den Lost-Update-Vergleich beim nächsten Speicherversuch weiterhin den ECHTEN
    ursprünglichen DB-Stand widerspiegeln, nicht die fehlerhafte Zwischeneingabe - siehe
    ergebnis_erfassen)."""
    geladene_werte = _geladene_werte_aus_formular(formular, disziplinen)
    zeilen = []
    for disziplin in disziplinen:
        suche_text, anzeige_text = _disziplin_text_werte(formular, disziplin)
        geladen_suche, geladen_anzeige = geladene_werte[disziplin]
        zeilen.append({
            "disziplin": disziplin,
            "suche": suche_text, "anzeige": anzeige_text,
            "geladen_suche": "" if geladen_suche is None else geladen_suche,
            "geladen_anzeige": "" if geladen_anzeige is None else geladen_anzeige,
        })
    return zeilen


# Offene Eingaben (Marco 24. und 25.12.2026, C7): Steht neben einer nicht gespeicherten Eingabe ein fremder Stand auf der
# Seite, trägt das Formular ihn in einem eigenen versteckten Feld gezeigt_*; die geladen_*-Felder behalten den Stand vom
# Laden. Ersetzt wird nur der gezeigte Stand. Fehlt das Feld oder ist es kaputt, gilt der geladene und es ist wieder ein
# Konflikt. Wird das Formular nur wieder angezeigt (Eingabefehler, „Abbrechen“, neue Anmeldung), bleiben die Eingaben
# offen; der fremde Stand kommt dabei immer frisch aus der Datenbank (_wieder_offen). Gleicht er gerade der eigenen
# Eingabe, steht nichts daneben: geladen_* behält den Stand vom Laden, gezeigt_* bekommt _PASST_NIE (_einst_offen).
_GEZEIGT_FELD = "gezeigt_"  # + Disziplin bzw. „status“ (Einzelseite), + ID (Tabelle, Bogen), + „notiz_“/„skizze_“ und ID


class _Konflikt(NamedTuple):
    """Was beim Speichern eines Starts offen blieb. `offen` sind die nicht gespeicherten Eingaben: {Disziplin bzw.
    db.BEREICH_STATUS: der im Konflikttext genannte aktuelle Stand}. Die Seite behält sie und nennt diesen Stand
    (_GEZEIGT_FELD): Erst ein erneutes Speichern ersetzt ihn, in der Tabelle nur mit dem Haken „Meinen Wert übernehmen“,
    und eine weitere fremde Änderung ist wieder ein Konflikt."""

    texte: list[str]  # was nicht gespeichert wurde
    offen: dict[str, tuple]
    weggefallen: str | None = None  # eigene Statuswahl, die nicht mehr im Formular steht (_weggefallene_wahl_text)
    # Listentext des stehen gebliebenen Abbruchgrunds, den ein erneutes Speichern ablehnt (_abbruch_fehler)
    abbruch_ungueltig: str | None = None
    ursachen: frozenset[str] = frozenset()  # _FREMD, _EIGEN, _OHNE_HAKEN, _WIEDER (für die Meldung über der Tabelle)
    dq_bleibt: bool = False  # das nächste Speichern behält die fremde Disqualifikation (_wieder_offen)


# Warum etwas offen blieb: jemand anderes hat den Stand geändert, die eigene Änderung an einem anderen Start hat ihn
# geändert (Folge einer Disqualifikation oder Rücknahme), der Haken der Konfliktzeile fehlt, oder das Formular wird nur
# wieder angezeigt.
_FREMD, _EIGEN, _OHNE_HAKEN, _WIEDER = "fremd", "eigen", "ohne Haken", "wieder angezeigt"


def _abbruch_ungueltig_text(konflikt: _Konflikt, ersetzen: str = "Erneutes Speichern") -> str | None:
    if konflikt.abbruch_ungueltig is None:
        return None
    return (f"Wähle beim Abbruch zuerst einen anderen Grund („{konflikt.abbruch_ungueltig}“ lässt sich nicht mehr "
            f"speichern). {ersetzen} ersetzt dann den aktuellen Stand.")


def _konflikt_erlaeuterungen(konflikt: _Konflikt, zurueck_ziel: str) -> list[str]:
    """Einzelseite und Bogen: wie es nach den Konflikttexten weitergeht."""
    texte = [konflikt.weggefallen] if konflikt.weggefallen else []
    if konflikt.offen:
        ersetzen = (_abbruch_ungueltig_text(konflikt)
                    or "Erneutes Speichern ersetzt damit den aktuellen Stand.")
        if konflikt.dq_bleibt:
            ersetzen = ("Erneutes Speichern behält die gespeicherte Disqualifikation"
                        + (" und ersetzt sonst den aktuellen Stand." if len(konflikt.offen) > 1 else "."))
        texte.append(f"Deine {'übrigen ' if konflikt.weggefallen else ''}nicht gespeicherten Eingaben stehen noch im "
                     f"Formular. {ersetzen} Soll er bleiben: ohne Speichern zurück {zurueck_ziel}.")
    return texte


def _offener_status(neu: tuple, geladen: tuple | None, aktuell: tuple, neue_po: bool, mit_haken: bool = False) -> _Konflikt:
    """Folgen eines Status-Konflikts für das Formular (ohne Konflikttext). Eine fremde Disqualifikation bleibt
    angehakt: Das nächste Speichern nähme sie sonst nebenbei zurück. In der Tabelle (`mit_haken`) verhindert das der
    Haken, dort bleibt die eigene Eingabe stehen."""
    if aktuell[0] and not neu[0] and not mit_haken:
        return _Konflikt([], {}, weggefallen=_weggefallene_wahl_text(neu, geladen, aktuell))
    return _Konflikt([], {db.BEREICH_STATUS: aktuell}, abbruch_ungueltig=_abbruch_ungueltig(neu, aktuell, neue_po))


def _abbruch_ungueltig(neu: tuple, aktuell: tuple, neue_po: bool) -> str | None:
    if not _abbruch_code_gueltig(neu[1]) or not _abbruch_fehler(neu[1], aktuell[1], neue_po):
        return None
    return "ohne Grund" if neu[1] == _ABBRUCH_OHNE_GRUND else db.abbruch_listentext(neu[1])


def _bleibt_offen(neu, geladen, gezeigt: bool, aktuell, auch_neue: bool = False) -> bool:
    """Steht im Formular eine eigene Eingabe neben einem anderen Stand, den ein Speichern nicht einfach ersetzen darf?
    `geladen` wie beim Speichern (None = unbekannt), `gezeigt`: Die Eingabe war schon offen. `auch_neue`: auch wenn der
    Konflikt noch nicht gemeldet ist; sonst meldet ihn erst das nächste Speichern."""
    if geladen is None or neu in (geladen, aktuell):
        return False
    return gezeigt or (auch_neue and geladen != aktuell)


def _einst_offen(neu, gezeigt) -> bool:
    """Eine beim Wiederanzeigen nicht mehr offene Eingabe, die vorher neben dem Stand `gezeigt` stand (None: nicht offen):
    Gleicht ihr der gespeicherte Stand nur gerade (True), oder hat der Benutzer den gezeigten übernommen (False)?"""
    return gezeigt is not None and neu != gezeigt


def _punkte_normal(paar: tuple[str, str]) -> tuple[str, str]:
    """Eingegebene Punkte wie gespeichert geschrieben („040“ -> „40“), Ungültiges unverändert."""
    return tuple((w.lstrip("0") or "0") if w.isascii() and w.isdigit() else w for w in paar)


def _wieder_offen(conn, teilnehmer_id: int, eingaben: dict[str, tuple[str, str]], geladene_werte: dict,
                  status: tuple[tuple, tuple | None] | None, gezeigt: Collection[str], ergebnis: dict, neue_po: bool, *,
                  mit_haken: bool = False, auch_neue: bool = False) -> _Konflikt:
    """Offene Eingaben eines Starts, dessen Formular nur wieder angezeigt wird (Eingabefehler, „Abbrechen“, neue
    Anmeldung) oder dessen Bestätigungsseite entsteht. `eingaben` sind die Punkte je Disziplin als Text, `status` (neu,
    geladen) oder None, `gezeigt` die schon offenen Einheiten, `ergebnis` der frisch gelesene Stand, `auch_neue` siehe
    _bleibt_offen. Eine fremde Disqualifikation, die noch nicht auf der Seite stand, nimmt auf Einzelseite und Bogen
    auch das nächste Speichern nicht zurück (`dq_bleibt`, wie _offener_status)."""
    texte: list[str] = []
    offen: dict[str, tuple] = {}
    ungueltig, dq_bleibt = None, False
    if status is not None:
        neu, geladen = status
        aktuell = _status_tupel(ergebnis)
        if _bleibt_offen(neu, geladen, db.BEREICH_STATUS in gezeigt, aktuell, auch_neue):
            offen[db.BEREICH_STATUS] = aktuell
            dq_bleibt = aktuell[0] and not neu[0] and geladen != aktuell and not mit_haken
            ungueltig = _abbruch_ungueltig(neu, aktuell, neue_po)
            texte.append(f"Disqualifiziert/Abbruch: Deine Änderung ist nicht gespeichert (aktuell: "
                         f"{_status_aktuell_text(ergebnis)})."
                         + (" Der Haken nimmt die Disqualifikation zurück." if mit_haken and aktuell[0] and not neu[0] else "")
                         + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS))
    for disziplin, eingabe in eingaben.items():
        aktuell = tuple(_wert_zu_text(ergebnis.get(spalte)) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        geladen = None if None in geladene_werte[disziplin] else geladene_werte[disziplin]
        if _bleibt_offen(_punkte_normal(eingabe), geladen, disziplin in gezeigt, aktuell, auch_neue):
            offen[disziplin] = aktuell
            texte.append(f"{disziplin}: Deine Eingabe {_paar_text(*eingabe)} ist nicht gespeichert (aktuell Suche/Anzeige: "
                         f"{_paar_text(*aktuell)})." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return _Konflikt(texte, offen, abbruch_ungueltig=ungueltig, ursachen=frozenset({_WIEDER} if offen else ()),
                     dq_bleibt=dq_bleibt)


def _offene_fuer_rueckfrage(start: dict, konflikt: _Konflikt, ersetzt: Collection[str], bleibt: str,
                            folge: bool = False) -> list[str]:
    """Offene Eingaben eines Starts für die Bestätigungsseite: `ersetzt` sind die Einheiten, die das Bestätigen speichert,
    `bleibt` steht bei den übrigen. `folge`: Die Änderung an einem anderen Start ändert den Status dieses Starts mit."""
    texte = []
    for einheit, stand in konflikt.offen.items():
        was, wert = (("Disqualifiziert/Abbruch", _status_stand_text(stand)) if einheit == db.BEREICH_STATUS
                     else (einheit, _paar_text(*stand) if einheit in db.ALLE_DISZIPLINEN else stand))
        gespeichert = f"gespeichert ist {wert}" if wert != _paar_text(None, None) else "noch keine Punkte gespeichert"
        texte.append(f"{_dq_start_text(start)}, {was}: {gespeichert} – "
                     + ("wird durch deine Eingabe ersetzt" if einheit in ersetzt
                        else bleibt.removeprefix("bleibt, ") + "; die Änderung oben gilt trotzdem"
                        if folge and einheit == db.BEREICH_STATUS else bleibt))
    return texte


def _punkte_schreiben(conn, teilnehmer_id: int, form, werte: dict, geladene_werte: dict, lesen, dq_gewaehlt: bool, *,
                      extern_gesperrt: bool, ohne_sperre: bool, ohne_haken: Collection[str] = (),
                      commit: bool = True) -> tuple[bool, _Konflikt]:
    """Schreibt die geprüften Punkte eines Starts je Disziplin als eigene Einheit mit Lost-Update-Schutz
    (_einheit_entscheiden); liefert (etwas geschrieben, was offen blieb). `lesen()` gibt die aktuelle Ergebniszeile.
    `extern_gesperrt` (_extern_gesperrt) und `ohne_sperre` (_ohne_sperre_text): Punkte nicht speichern, sondern
    nennen. `ohne_haken`: offene Disziplinen einer Konfliktzeile ohne Haken, sie werden nie geschrieben. Gemeinsam für
    Einzelseite, Tabelle und Bogen."""
    geschrieben = False
    ursachen: set[str] = set()
    texte: list[str] = []
    offen: dict[str, tuple] = {}
    verworfen: list[tuple] = []  # F1: wegen fremder Sperre nicht gespeicherte Punkte
    ohne_sperre_disziplinen: list[str] = []
    bleiben: list[str] = []  # Stand neben den wegen einer Sperre nicht gespeicherten Punkten
    for disziplin, (suche, anzeige) in werte.items():
        ergebnis = lesen()
        aktuell = tuple(ergebnis.get(spalte) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        aktuelle_texte = tuple(map(_wert_zu_text, aktuell))
        entscheidung = _einheit_entscheiden(
            unveraendert=_disziplin_unveraendert(form, disziplin, geladene_werte),
            schon_gleich=(suche, anzeige) == aktuell,
            geladen_bekannt=None not in geladene_werte[disziplin],
            aktuell_wie_geladen=aktuelle_texte == geladene_werte[disziplin],
        )
        if entscheidung == _UEBERSPRINGEN:
            continue
        if entscheidung == _SCHREIBEN and disziplin in ohne_haken:
            offen[disziplin] = aktuelle_texte
            ursachen.add(_OHNE_HAKEN)
            texte.append(f"{disziplin}: Deine Eingabe {_paar_text(suche, anzeige)} ist nicht gespeichert, der Haken "
                         f"„{_HAKEN_TEXT}“ fehlt (aktuell Suche/Anzeige: {_paar_text(*aktuelle_texte)}).")
            continue
        if entscheidung == _SCHREIBEN and not extern_gesperrt and not ohne_sperre:
            db.eintragen_ergebnis(conn, teilnehmer_id, disziplin, suche, anzeige, commit=commit)
            _aenderung_merken(conn, teilnehmer_id, disziplin, commit=commit)
            geschrieben = True
            continue
        offen[disziplin] = aktuelle_texte
        if extern_gesperrt:
            verworfen.append((disziplin, suche, anzeige))
            ursachen.add(_FREMD)
        elif ohne_sperre and entscheidung != _KONFLIKT:
            ohne_sperre_disziplinen.append(disziplin)
        if entscheidung != _KONFLIKT and any(aktuelle_texte):
            bleiben.append(f"{disziplin} {_paar_text(*aktuelle_texte)}")
        # Auch neben einer Sperre: Fremde Punkte, die ein erneutes Speichern ersetzt, nennt die Meldung immer.
        if entscheidung == _KONFLIKT:
            ursachen.add(_FREMD)
            texte.append(_punkte_konflikt_text(disziplin, suche, anzeige, aktuelle_texte)
                         + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    if verworfen:
        texte.append(_gesperrt_konflikt_text(lesen(), verworfen)
                     + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS))
    if ohne_sperre_disziplinen:
        texte.append(_ohne_sperre_text(ohne_sperre_disziplinen, dq_gewaehlt))
    if bleiben:
        texte.append(f"Gespeichert sind weiter die Punkte: {', '.join(bleiben)}.")
    return geschrieben, _Konflikt(texte, offen, ursachen=frozenset(ursachen))


def _weggefallene_wahl_text(neu: tuple, geladen: tuple | None, aktuell: tuple) -> str | None:
    """Nennt die eigene Statuswahl `neu` (ohne „Disqualifiziert“), die das Formular nach einem Konflikt mit der fremden
    Disqualifikation `aktuell` nicht mehr zeigt; None, wenn nichts weggefallen ist."""
    if neu[1] and neu[1] != aktuell[1]:
        grund = "Abbruch ohne Grund" if neu[1] == _ABBRUCH_OHNE_GRUND else f"Abbruch: {db.abbruch_statustext(neu[1])}"
        wahl = f"Deine Wahl „{grund}“"
    elif geladen and geladen[0]:
        wahl = "Deine Rücknahme der Disqualifikation"
    elif aktuell[1] and not neu[1]:
        wahl = "Deine Rücknahme des Abbruchs"
    else:
        return None
    return f"{wahl} steht nicht mehr im Formular, weil dort die gespeicherte Disqualifikation angehakt bleibt."


def _einzelseite_speichern(conn, teilnehmer_id: int, form, status_einheit: dict, werte: dict,
                           geladene_werte: dict, aktuell_ergebnis: dict, freigabe: _DqFreigabe) -> tuple[bool, _Konflikt]:
    """Schreibt die geprüften Eingaben der Einzelseite; liefert (etwas geschrieben, was offen blieb).

    Punkte je Disziplin (QS-Fund 21.09.): Bei einem Dreikampf wurden früher IMMER alle drei
    Disziplinen aus dem beim Laden sichtbaren Stand gespeichert - bearbeiteten zwei Richter
    gleichzeitig verschiedene Disziplinen desselben Hundes, überschrieb der später speichernde die
    Eintragung des anderen still. Deshalb je Disziplin: abgeschickter Wert == geladener (versteckter
    geladen_*-)Wert → diese Disziplin wurde nicht bearbeitet, nichts schreiben. Hat jemand anderes eine bearbeitete
    Disziplin inzwischen geändert, wird sie nicht überschrieben, sondern als Konflikt gemeldet (C7, Marco 24.12.2026).

    Status (seit 19.11.2026, UX-Test Web D1): mit denselben Hilfen wie die Tabelle
    (_status_einheiten_schreiben, _extern_gesperrt); `status_einheit` ist {ID: (neu, geladen)} oder leer,
    `aktuell_ergebnis` die aktuelle Ergebniszeile, `freigabe` siehe _dq_bestaetigen. Hat
    jemand anderes die Zeile inzwischen gesperrt, werden Punkte aus dem alten Stand nicht geschrieben, sondern als Konflikt gemeldet."""
    geschrieben = extern_gesperrt = ohne_sperre = dq_gewaehlt = False
    status = _Konflikt([], {})
    if status_einheit:
        neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
        status_neu, status_geladen = status_einheit[teilnehmer_id]
        dq_gewaehlt = status_neu[0]
        geschriebene, konflikte, plan = _status_einheiten_schreiben(
            conn, status_einheit, {teilnehmer_id: aktuell_ergebnis}, freigabe)
        _dq_folgen_merken(plan)
        geschrieben = teilnehmer_id in geschriebene
        status_aktuell = _status_tupel(aktuell_ergebnis)
        if konflikte:
            status = _offener_status(status_neu, status_geladen, status_aktuell, neue_po)._replace(
                texte=list(konflikte.values()))
        extern_gesperrt = _extern_gesperrt(status_geladen, status_aktuell, neue_po)
        ohne_sperre = _punkte_gesperrt(*status_neu, neue_po=neue_po) and not _punkte_gesperrt(
            *_status_tupel(db.get_ergebnis(conn, teilnehmer_id) or {}), neue_po=neue_po)
    punkte_geschrieben, punkte = _punkte_schreiben(
        conn, teilnehmer_id, form, werte, geladene_werte, lambda: db.get_ergebnis(conn, teilnehmer_id) or {}, dq_gewaehlt,
        extern_gesperrt=extern_gesperrt, ohne_sperre=ohne_sperre)
    return geschrieben or punkte_geschrieben, status._replace(
        texte=status.texte + punkte.texte, offen={**status.offen, **punkte.offen})


@app.route("/teilnehmer/<int:teilnehmer_id>", methods=["GET", "POST"])
@_termin_erforderlich
def ergebnis_erfassen(conn, teilnehmer_id):
    """GET zeigt die Erfassungsseite (vorbelegt mit dem aktuellen DB-Stand), POST prüft und
    speichert (_einzelseite_speichern). Die Seite trägt je Disziplin versteckte "geladen_*"-Felder
    und geladen_status mit dem beim GET sichtbaren Stand (siehe _zeilen_aus_ergebnis/
    templates/ergebnis_erfassen.html) - Grundlage für den Lost-Update-Schutz. Bei Eingabefehlern
    zeigt die Seite die abgeschickten Werte, bei Konflikten den Hinweis, die nicht gespeicherten Eingaben und
    sonst den aktuellen Stand."""
    teilnehmer = db.get_teilnehmer(conn, teilnehmer_id)
    if teilnehmer is None or teilnehmer.get("keine_teilnahme"):
        abort(404)
    disziplinen = [teilnehmer["disziplin"]] if teilnehmer["art"] == "ED" else db.ALLE_DISZIPLINEN

    fehler = None
    konflikt = None
    meldung = None
    status_formular = None  # abgeschickter Status (dq, abbruch, geladen) bei Neuaufbau, sonst None
    offen: dict[str, tuple] = {}  # nicht gespeicherte Eingaben nach einem Konflikt, siehe _Konflikt
    erlaeuterungen: list[str] = []
    if request.method == "POST":
        form = request.form
        # UX-Test Web 19.11.2026 (D1, B18 überholt): Disqualifiziert und Abbruch auch hier. Ein
        # Formular ohne das versteckte Feld geladen_status (ältere Seite, Skript) lässt den Status
        # unberührt.
        status = _einzelseite_status_lesen(form)
        if status is not None:
            fehler = _status_fehler(status["dq"], status["abbruch"], status["dq_grund"], status["geladen"],
                                    db.neue_po_gilt_fuer_veranstaltung(conn))
        geladene_werte = _geladene_werte_aus_formular(form, disziplinen)
        werte = {}
        if fehler is None:  # auch bei „Disqualifiziert“: gespeichert, aber nicht gewertet (Marco 23.12.2026)
            werte, fehler = _pruefe_und_parse_formular(form, disziplinen, geladene_werte,
                                                       abbruch=bool(status and status["abbruch"]))
        status_einheit = {} if status is None else {
            teilnehmer_id: (_status_neu(status["dq"], status["abbruch"], status["dq_grund"]), status["geladen"])}
        nur_anzeigen = _nur_anzeigen_text()

        def wieder_offen(ergebnis: dict, auch_neue: bool = False) -> _Konflikt:
            schon_offen = [d for d in disziplinen if _paar_lesen(_feld_roh(form, f"{_GEZEIGT_FELD}{d}"))]
            return _wieder_offen(
                conn, teilnehmer_id, {d: _disziplin_text_werte(form, d) for d in disziplinen}, geladene_werte,
                status_einheit.get(teilnehmer_id),
                schon_offen + ([db.BEREICH_STATUS] if status and status["gezeigt"] else []), ergebnis,
                db.neue_po_gilt_fuer_veranstaltung(conn), auch_neue=auch_neue)

        def offene_texte(stand: dict[int, dict], _folgen: Collection[int]) -> list[str]:
            ergebnis = stand.get(teilnehmer_id) or {}
            offene = wieder_offen(ergebnis, auch_neue=True)
            ersetzt = [d for d in offene.offen if (status["geladen"] if d == db.BEREICH_STATUS else geladene_werte[d])
                       == offene.offen[d]]
            return _offene_fuer_rueckfrage(teilnehmer, offene, ersetzt, "bleibt, deine Eingabe wird nicht gespeichert")

        if fehler is None and nur_anzeigen is None:
            seite, gespeichert = _dq_speichern(
                conn, status_einheit, url_for("ergebnis_erfassen", teilnehmer_id=teilnehmer_id),
                lambda stand, freigabe: _einzelseite_speichern(
                    conn, teilnehmer_id, form, status_einheit, werte, geladene_werte,
                    stand.get(teilnehmer_id) or {}, freigabe), offene_texte)
            if seite is not None:
                return seite
            geschrieben, offen_geblieben = gespeichert
            wieder = False
            if not offen_geblieben.texte:
                # UX-Test Web 19.11.2026 (A1): „Bewertungsbogen … öffnen“ speichert zuerst die
                # Eingaben dieser Seite (sonst gingen sie verloren) und öffnet dann den Bogen.
                bogen = form.get("bogen")
                if bogen in disziplinen:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=bogen,
                                            von="teilnehmer"))
                return redirect(url_for("teilnehmerliste", gespeichert=teilnehmer_id, aenderung=int(geschrieben)))
            # Konflikt: Nicht gespeicherte Eingaben bleiben stehen, alles andere zeigt den aktuellen Stand.
            konflikt = offen_geblieben.texte
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
            meldung = _mit_auch_dq_hinweis(conn, meldung)
            zeilen = _zeilen_aus_ergebnis(db.get_ergebnis(conn, teilnehmer_id) or {}, disziplinen)
            if db.BEREICH_STATUS in offen_geblieben.offen:
                dq_neu, abbruch_neu, grund_neu = status_einheit[teilnehmer_id][0]
                status_formular = {**status, "dq": dq_neu, "abbruch": abbruch_neu, "dq_grund": grund_neu}
        else:
            # Fehlerfall oder nur anzeigen (z. B. „Abbrechen“ auf der Bestätigungsseite): Seite mit den gerade abgeschickten
            # (nicht den gespeicherten) Werten neu aufbauen, siehe _zeilen_aus_formular.
            offen_geblieben = wieder_offen(db.get_ergebnis(conn, teilnehmer_id) or {})
            konflikt = ([] if fehler else [nur_anzeigen]) + offen_geblieben.texte
            zeilen = _zeilen_aus_formular(form, disziplinen)
            status_formular, wieder = status, True
        offen = offen_geblieben.offen
        erlaeuterungen = _konflikt_erlaeuterungen(offen_geblieben, _BOGEN_HERKUNFT_TEXT["liste"])
        for zeile in zeilen:
            disziplin = zeile["disziplin"]
            if disziplin in offen:
                zeile["suche"], zeile["anzeige"] = _disziplin_text_werte(form, disziplin)
                zeile["geladen_suche"], zeile["geladen_anzeige"] = (
                    _feld_zu_text(form, f"geladen_{art}_{disziplin}") for art in ("suche", "anzeige"))
                zeile["gezeigt"] = ",".join(offen[disziplin])
            elif wieder and _einst_offen(_punkte_normal((zeile["suche"], zeile["anzeige"])),
                                         _paar_lesen(_feld_roh(form, f"{_GEZEIGT_FELD}{disziplin}"))):
                zeile["geladen_suche"], zeile["geladen_anzeige"] = (
                    _feld_zu_text(form, f"geladen_{art}_{disziplin}") for art in ("suche", "anzeige"))
                zeile["gezeigt"] = ",".join(_PAAR_PASST_NIE)
        if status_formular is not None:
            gezeigt = status["gezeigt"] if offen_geblieben.dq_bleibt else offen.get(db.BEREICH_STATUS)
            if db.BEREICH_STATUS in offen and not status_formular["dq"] and fehler != _DQ_HAEKCHEN_FEHLT_TEXT:
                status_formular = {**status_formular, "dq_grund": ""}  # wie in _tabellenzeile
            if db.BEREICH_STATUS not in offen and _einst_offen(
                    _status_neu(status["dq"], status["abbruch"], status["dq_grund"]), status["gezeigt"]):
                status_formular = {**status, "dq_grund": status["dq_grund"] if status["dq"] else ""}
                gezeigt = _status_passt_nie(status["abbruch"])
            elif db.BEREICH_STATUS not in offen and status["geladen"] is not None:
                status_formular = {**status, "geladen_roh": _einzelseite_status_text(*status["geladen"])}
            status_formular["gezeigt"] = gezeigt and _einzelseite_status_text(*gezeigt)
    else:
        zeilen = _zeilen_aus_ergebnis(db.get_ergebnis(conn, teilnehmer_id) or {}, disziplinen)
        # Rückweg aus dem Bewertungsbogen („Speichern und zurück zur Seite des Teilnehmers“, Marco nach
        # der QS in U13): Bestätigung wie in Liste und Tabelle; andere Werte zeigen nichts.
        meldung = {"1": "Bewertungsbogen gespeichert.",
                   "0": "Keine Änderungen im Bewertungsbogen zu speichern."}.get(request.args.get("gespeichert", ""))
        if meldung:
            meldung += _letzter_start_hinweis()
        meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
    gespeicherter_abbruch = _abbruch_code(ergebnis)
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    if status_formular is not None:
        dq, abbruch, dq_grund = status_formular["dq"], status_formular["abbruch"], status_formular["dq_grund"]
        geladen_status = status_formular["geladen_roh"]
    else:
        dq, abbruch, dq_grund = _status_tupel(ergebnis)
        geladen_status = _einzelseite_status_text(dq, abbruch, dq_grund)
    # Nur nach dem Speichern (Rückweg vom Bogen): Weg zum nächsten offenen Start, aber nicht zu diesem selbst.
    naechster = None
    if meldung and request.method == "GET":
        listen_zeilen = _listen_zeilen(conn)
        naechster = _naechster_offener(listen_zeilen, teilnehmer_id, _disziplinwahl(listen_zeilen)[1])
        if naechster and naechster["id"] == teilnehmer_id:
            naechster = None

    return render_template(
        "ergebnis_erfassen.html",
        # Kopfbalken mit Verein, Datum und Ort wie in der Teilnehmerliste (Erscheinungsbild
        # „Beagle“, Marco 01.11.2026) - die Seite, auf der die Richter am Tablet arbeiten.
        veranstaltung=db.get_veranstaltung(conn),
        teilnehmer=teilnehmer,
        label=db.leistungsklasse_label(teilnehmer),
        zeilen=zeilen,
        fehler=fehler,
        konflikt=konflikt,
        erlaeuterungen=erlaeuterungen,
        fehlerfeld=_tabellen_fehlerfeld(fehler, {z["disziplin"]: (z["suche"], z["anzeige"]) for z in zeilen}),
        meldung=meldung,
        naechster=naechster,
        dq=dq,
        abbruch=abbruch,
        dq_grund=dq_grund,
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        geladen_status=geladen_status,
        gezeigt_status=status_formular and status_formular["gezeigt"],
        abbruch_gruende=_abbruch_auswahl(neue_po, abbruch, gespeicherter_abbruch),
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie in der Tabelle).
        abbruch_ohne_grund=_ABBRUCH_OHNE_GRUND in (abbruch, gespeicherter_abbruch),
        gesperrt=_punkte_gesperrt(dq, abbruch, neue_po=neue_po),
        offen=offen,
        status_offen=db.BEREICH_STATUS in offen,
        # Nach einem Fehler oder mit nicht gespeicherten Punkten sind die Felder trotz Sperre offen.
        punkte_offen=fehler is not None or any(d in offen for d in disziplinen),
        stand_text=_tabellen_stand(teilnehmer, ergebnis),
        status_aktuell=_status_aktuell_text(ergebnis),
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
    )


# --- Disqualifiziert/Abbruch auf der Seite je Teilnehmer ---------------------------------
#
# UX-Test Web 19.11.2026 (D1, Marco: B18 überholt). Gleiche Regeln wie in der Ergebnistabelle
# (gemeinsame Hilfen unten): ein Abbruch braucht einen Grund („ohne Grund“ nur als Altdatum),
# bei Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund werden die Punkte gespeichert, aber nicht
# gewertet, und der Status ist eine eigene Einheit mit Lost-Update-Schutz (_einheit_entscheiden). Der beim Laden
# sichtbare Stand steht im versteckten Feld geladen_status („0|“, „1|krankheit“ ...; PO5: mit
# Grund der Disqualifikation steht dessen Code statt der „1“, z. B. „sozialvertraeglichkeit|“).

def _einzelseite_status_text(dq: bool, abbruch: str, dq_grund: str = "") -> str:
    """Inhalt des versteckten Feldes geladen_status: „<DQ-Teil>|<Abbruchcode>“ (siehe _dq_teil)."""
    return f"{_dq_teil(dq, dq_grund)}|{abbruch}"


def _einzelseite_status_lesen(formular) -> dict | None:
    """Abgeschickter Status der Einzelseite oder None, wenn das Formular keinen Status trägt
    (weder geladen_status noch der gezeigte Stand). Ist geladen_status kaputt, passt geladen zu keinem Stand
    (_status_passt_nie)."""
    roh = _feld_roh(formular, "geladen_status")
    gezeigt = _status_lesen(_feld_roh(formular, f"{_GEZEIGT_FELD}status"))
    if roh is None and gezeigt is None:
        return None
    return {"dq": _feld_zu_text(formular, "dq") == "1", "abbruch": _feld_zu_text(formular, "abbruch"),
            "dq_grund": _feld_zu_text(formular, "dq_grund"), "gezeigt": gezeigt,
            "geladen": gezeigt or _status_lesen(roh) or (None if roh is None else _status_passt_nie()),
            "geladen_roh": roh or ""}


def _status_lesen(text: str | None) -> tuple[bool, str, str] | None:
    """Gegenstück zu _einzelseite_status_text als Status-Tupel (_status_tupel); None, wenn der Text fehlt oder kaputt ist."""
    dq_text, trenner, abbruch = (text or "").partition("|")
    dq_teil = (None, "") if dq_text == _PASST_NIE else _dq_teil_lesen(dq_text)
    if not trenner or dq_teil is None or not _abbruch_code_gueltig(abbruch):
        return None
    return dq_teil[0], abbruch, dq_teil[1]


def _status_passt_nie(abbruch: str = "") -> tuple[None, str, str]:
    """Status-Tupel zu _PASST_NIE; mit dem Abbruchgrund, der schon dasteht (sonst ließe _abbruch_fehler ihn nicht zu)."""
    return None, abbruch, ""


# Gemeinsame Regeln für Punkte, Disqualifiziert/Abbruch und Notiz: Ergebnistabelle (_tabelle_pruefen/
# _tabelle_schreiben), Online-Bogen (nutzt die Tabellen-Hilfen, dazu die Notiz) und Einzelseite
# (ergebnis_erfassen) nutzen dieselben Hilfen. Ein Status ist ein Tupel (Disqualifiziert, Abbruchcode,
# DQ-Grund), siehe _status_tupel. Jede Einheit (Punkte einer Disziplin, Status, Notiz) hat Lost-Update-Schutz über
# _einheit_entscheiden: unverändert oder schon so gespeichert → nichts tun; seit dem Laden von jemand
# anderem geändert → Konflikt (nichts überschreiben); sonst schreiben.

_UEBERSPRINGEN, _SCHREIBEN, _KONFLIKT = "überspringen", "schreiben", "konflikt"


def _einheit_entscheiden(unveraendert: bool, schon_gleich: bool, geladen_bekannt: bool, aktuell_wie_geladen: bool) -> str:
    """_UEBERSPRINGEN, _SCHREIBEN oder _KONFLIKT für eine Einheit (Punkte einer Disziplin, Status, Notiz)."""
    if unveraendert or schon_gleich:
        return _UEBERSPRINGEN
    if geladen_bekannt and not aktuell_wie_geladen:
        return _KONFLIKT
    return _SCHREIBEN


def _wert_entscheiden(neu, geladen, aktuell) -> str:
    """_einheit_entscheiden für eine Einheit, deren Wert direkt vergleichbar ist (Status-Paar, Notiz);
    `geladen` None heißt: beim Laden sichtbarer Stand unbekannt (dann zählt jede Eingabe als Änderung)."""
    return _einheit_entscheiden(
        unveraendert=geladen is not None and neu == geladen,
        schon_gleich=neu == aktuell,
        geladen_bekannt=geladen is not None,
        aktuell_wie_geladen=geladen is not None and aktuell == geladen,
    )


def _status_tupel(ergebnis: dict) -> tuple[bool, str, str]:
    """Gespeicherter Status als (Disqualifiziert, Abbruchcode, DQ-Grund): Abbruchcode siehe
    _abbruch_code, DQ-Grund ist der Code aus db.DQ_GRUENDE oder "" (PO5, Marco 15.12.2026; ohne
    Disqualifikation immer "")."""
    return bool(ergebnis.get("disqualifiziert")), _abbruch_code(ergebnis), db.dq_code(ergebnis) or ""


def _status_neu(dq: bool, abbruch: str, dq_grund: str) -> tuple[bool, str, str]:
    """Abgeschickter Status in der Form von _status_tupel: ohne Disqualifikation zählt ein
    gewählter Grund nicht (er wird auch nicht gespeichert, siehe db.setze_ergebnis_status)."""
    return dq, abbruch, dq_grund if dq else ""


def _punkte_gesperrt(dq: bool, abbruch: str, *_rest, neue_po: bool) -> bool:
    """Disqualifiziert oder (nach alter PO) ein Abbruch ohne Grund sperren die Punkte: Die Felder sind
    gesperrt, mitgeschickte gültige Punkte werden gespeichert, aber nicht gewertet (Marco 23.12.2026).
    Ab der neuen PO zählt auch ein Abbruch ohne Grund als Teilbewertung, die Punkte bleiben bearbeitbar
    (Marco 15.12.2026, wie db.berechne_auswertung). Weitere Teile eines Status-Tupels (DQ-Grund) spielen
    keine Rolle."""
    return dq or (abbruch == _ABBRUCH_OHNE_GRUND and not neue_po)


def _abbruch_code_gueltig(abbruch: str) -> bool:
    """Darf dieser Abbruchcode in einem Formular oder geladenen Stand stehen? "" (kein Abbruch),
    „ohne Grund“ (Altdatum) oder ein Code der alten bzw. neuen PO (PO4: db.ALLE_ABBRUCH_CODES - ein
    gespeicherter Grund bleibt gültig, auch wenn das Veranstaltungsdatum später verlegt wurde)."""
    return not abbruch or abbruch == _ABBRUCH_OHNE_GRUND or abbruch in db.ALLE_ABBRUCH_CODES


def _dq_teil(dq: bool | None, dq_grund: str) -> str:
    """DQ-Teil eines geladen-Feldes: „0“, „1“ (disqualifiziert ohne Grund) oder der Code des Grundes
    (PO5). So bleibt das Format für Zeilen ohne Grund unverändert. None: _status_passt_nie."""
    if dq is None:
        return _PASST_NIE
    if not dq:
        return "0"
    return dq_grund if dq_grund in db.DQ_GRUENDE else "1"


def _dq_teil_lesen(teil: str) -> tuple[bool, str] | None:
    """Gegenstück zu _dq_teil: (Disqualifiziert, DQ-Grund) oder None, wenn der Teil kaputt ist."""
    if teil in ("0", "1"):
        return teil == "1", ""
    if teil in db.DQ_GRUENDE:
        return True, teil
    return None


def _abbruch_fehler(abbruch: str, geladen_abbruch: str | None, neue_po: bool) -> str | None:
    """Ein Abbruch braucht einen bekannten Grund; „ohne Grund“ nur, wenn es schon so geladen war
    (Altdatum). geladen_abbruch None: geladener Stand unbekannt.

    Funktionstest 12/2026 (F2): ein NEU gewählter Grund muss zur PO des Termins passen
    (db.abbruch_gruende), „Fehlverhalten“ also erst ab der neuen PO. Ein schon so geladener Grund
    bleibt gültig (gespeichert, bevor das Datum vor den Stichtag verlegt wurde), wie „ohne Grund“."""
    if not _abbruch_code_gueltig(abbruch):
        return "Unbekannter Abbruchgrund."
    if abbruch == _ABBRUCH_OHNE_GRUND and geladen_abbruch != _ABBRUCH_OHNE_GRUND:
        return "Ein Abbruch braucht einen Grund - bitte einen Grund wählen."
    if (abbruch and abbruch != _ABBRUCH_OHNE_GRUND and abbruch not in db.abbruch_gruende(neue_po)
            and abbruch != geladen_abbruch):
        return (f"Den Abbruchgrund „{db.abbruch_listentext(abbruch)}“ gibt es erst nach der neuen "
                f"Prüfungsordnung (Prüfungen ab {db.po_stichtag_text()}) - bitte einen anderen Grund wählen.")
    return None


_DQ_HAEKCHEN_FEHLT_TEXT = ("Ein Grund der Disqualifikation gilt nur zusammen mit „Disqualifiziert“ - bitte das Häkchen "
                           "setzen oder „ohne Grund“ wählen.")


def _status_fehler(dq: bool, abbruch: str, dq_grund: str, geladen: tuple | None, neue_po: bool) -> str | None:
    """Prüft einen abgeschickten Status (`geladen` wie _status_tupel oder None = unbekannt).
    PO5: der DQ-Grund muss "" oder ein Code aus db.DQ_GRUENDE sein. Ein NEU gewählter Grund ohne
    Häkchen bei „Disqualifiziert“ ist ein Fehler (sonst ginge die Absicht still verloren); stand der
    Grund schon so da und wurde nur das Häkchen entfernt, wird die Disqualifikation einfach
    zurückgenommen (die Auswahl lässt sich ohne JavaScript nicht mit zurücksetzen)."""
    fehler = _abbruch_fehler(abbruch, geladen[1] if geladen else None, neue_po)
    if fehler:
        return fehler
    if dq_grund and dq_grund not in db.DQ_GRUENDE:
        return "Unbekannter Grund der Disqualifikation."
    if dq_grund and not dq and (geladen is None or geladen[2] != dq_grund):
        return _DQ_HAEKCHEN_FEHLT_TEXT
    return None


def _aenderung_merken(conn, teilnehmer_id: int, bereich: str, commit: bool = True) -> None:
    """Merkt das angemeldete Web-Konto und den Zeitpunkt einer Änderung (UX-Test Web 19.11.2026, B6;
    Anzeige nur für Admins in der Ergebnistabelle). Nach dem eigentlichen Schreiben aufrufen, mit
    demselben `commit` (beim Sammelspeichern ganz oder gar nicht)."""
    db.aenderung_merken(conn, teilnehmer_id, bereich, session.get("benutzername") or "?", commit=commit)


class _DqAbweichung(Exception):
    """Beim Schreiben ergaben sich andere Folgen als bestätigt; es ist nichts gespeichert (siehe _dq_speichern)."""


class _DqFreigabe(NamedTuple):
    """Ergebnis von _dq_bestaetigen: `nur_hund` sind die Starts mit der Wahl „Nur Starts von <Hund>“,
    `pruefwert` (_dq_pruefwert) steht für genau die Änderungen, die geschrieben werden dürfen."""

    nur_hund: frozenset[int]
    pruefwert: str


def _status_einheiten_schreiben(
    conn, einheiten: dict[int, tuple[tuple, tuple | None]], ergebnis_je_id: dict[int, dict], freigabe: _DqFreigabe,
    commit: bool = True,
) -> tuple[set[int], dict[int, str], db.DqVorschau | None]:
    """Schreibt die Status ({ID: (neu, geladen)}, Tupel wie _status_tupel) aller Zeilen eines Speicherns mit
    allen Folgen für weitere Starts (db.setze_status_mehrere) in EINER Transaktion, jede Zeile als eigene
    Einheit mit Lost-Update-Schutz. `ergebnis_je_id` ist der aktuelle DB-Stand, `freigabe` kommt von
    _dq_bestaetigen: Ergibt der Datenstand beim Schreiben andere Folgen, wird alles zurückgenommen und
    _DqAbweichung ausgelöst. Liefert (IDs mit geschriebenem Status, {ID: Konflikttext}, geschriebener Plan). Mit
    commit=False (Sammelspeichern) committet der Aufrufer; den Plan gibt er erst danach an _dq_folgen_merken,
    damit die Seite nach einem gescheiterten Speichern keine Folgen nennt."""
    dq: dict[int, str | None] = {}
    abbruch: dict[int, str | None] = {}
    konflikte: dict[int, str] = {}
    for tid, (neu, geladen) in einheiten.items():
        ergebnis = ergebnis_je_id.get(tid) or {}
        entscheidung = _status_entscheiden(tid, neu, geladen, _status_tupel(ergebnis))
        if entscheidung == _SCHREIBEN:
            dq[tid], abbruch[tid] = _dq_wert(neu), neu[1] or None
        elif entscheidung == _KONFLIKT:
            konflikte[tid] = (_status_konflikt_text(ergebnis, "wurde inzwischen von jemand anderem geändert")
                              + _zuletzt_geaendert_text(conn, tid, db.BEREICH_STATUS))
    if not dq:
        return set(), konflikte, None
    plan = db.setze_status_mehrere(conn, dq, abbruch, nur_hund=freigabe.nur_hund, commit=False)
    if _dq_pruefwert(plan) != freigabe.pruefwert:
        conn.rollback()
        raise _DqAbweichung
    for tid in sorted({*dq, *plan.nachher}):
        _aenderung_merken(conn, tid, db.BEREICH_STATUS, commit=False)
    if commit:
        conn.commit()
    return set(dq), konflikte, plan


def _status_konflikt_text(ergebnis: dict, geaendert: str) -> str:
    return (f"Disqualifiziert/Abbruch {geaendert} (aktuell: {_status_aktuell_text(ergebnis)}) - deine Änderung wurde "
            "nicht gespeichert.")


# --- Bestätigungsseite einer Disqualifikation (Marco 23.12.2026) ------------------------------------
#
# Trifft eine Änderung weitere Starts (nur Prüfungen ab der neuen PO), fragt der Server VOR jedem Schreiben
# nach - auch vor Punkten, Notiz und Skizze. Die Seite kommt ohne JavaScript aus: Sie führt alle Felder des
# Formulars versteckt mit (auch den gedrückten Knopf `bogen`/`weiter` und die geladen_*-Stände) und schickt
# sie an dieselbe Adresse zurück. Beim Bestätigen prüft der Server die Konflikte neu und rechnet die Liste
# neu aus; passt sie nicht mehr zur gezeigten (Prüfwert), fragt er noch einmal - auch dann, wenn sich der
# Datenstand erst zwischen dieser Prüfung und dem Schreiben ändert (_dq_speichern). Dazu
# _bestaetigung_ausfuehren. „Abbrechen“ zeigt das
# Formular mit allen Eingaben wieder, gespeichert ist nichts.

_DQ_ABBRECHEN = "dq_abbrechen"
_DQ_BESTAETIGT = "dq_bestaetigt"
_DQ_KENNUNG = "dq_kennung"  # gilt für genau eine Bestätigungsseite
_DQ_KENNUNGEN_MAX = 10  # so viele offene Bestätigungsseiten merkt sich die Sitzung
_DQ_UMFANG = "dq_umfang_"  # + ID des auslösenden Starts: „alle“ oder „hund“
_DQ_ENDE = "dq_ende_"  # + ID eines Starts, der „anders als eingegeben“ endet: angekündigter DQ-Wert ("" = frei)
_DQ_VERSUCHE = 5  # so oft prüft _dq_speichern neu, wenn andere gleichzeitig speichern
_DQ_ABGEBROCHEN_TEXT = "Abgebrochen: Mit diesem Schritt wurde nichts gespeichert. Deine Eingaben stehen noch da."
_DQ_ERNEUT_TEXT = (
    "Diese Bestätigung wurde schon einmal abgeschickt oder gilt nicht mehr. Mit diesem Schritt wurde nichts "
    "gespeichert. Deine Eingaben stehen noch da: Bitte prüfe sie und speichere bei Bedarf neu.")
_DQ_GLEICHZEITIG_TEXT = (
    "Während des Speicherns haben andere mehrmals etwas an den Disqualifikationen oder Teilnehmern geändert. Mit "
    "diesem Schritt wurde nichts gespeichert. Deine Eingaben stehen noch da: Bitte speichere noch einmal.")


def _dq_wert(status: tuple) -> str | None:
    """DQ-Wert der Datenschicht (None, db.DQ_OHNE_GRUND oder Code) zu einem Status wie _status_tupel."""
    dq, _abbruch, dq_grund = status
    return (dq_grund if dq_grund in db.DQ_GRUENDE else db.DQ_OHNE_GRUND) if dq else None


def _dq_kennungen_offen() -> list[str]:
    """Die Kennungen „<Zeit>.<Zufall>“ der Bestätigungsseiten, die diese Sitzung zuletzt gezeigt hat und die nicht älter
    als eine Sitzung sind."""
    grenze = time.time() - app.permanent_session_lifetime.total_seconds()
    return [k for k in session.get("dq_kennungen", [])
            if k.partition(".")[0].isdecimal() and int(k.partition(".")[0]) >= grenze]


def _dq_kennung_neu() -> str:
    """Kennung für eine neue Bestätigungsseite; die Sitzung merkt sie sich."""
    kennung = f"{int(time.time())}.{secrets.token_urlsafe(9)}"
    session["dq_kennungen"] = [*_dq_kennungen_offen(), kennung][-_DQ_KENNUNGEN_MAX:]
    return kennung


def _dq_kennung_verbrauchen(conn) -> bool:
    """Gehört das Formular zu einer Bestätigungsseite dieser Sitzung, die noch gilt? Danach gilt sie nicht mehr;
    maßgeblich ist die Datenbank (db.bestaetigung_verbrauchen, ohne Commit). Aufbewahrt wird doppelt so lange,
    wie eine Kennung gilt."""
    kennung = request.form.get(_DQ_KENNUNG)
    return kennung in _dq_kennungen_offen() and db.bestaetigung_verbrauchen(
        conn, kennung, 2 * app.permanent_session_lifetime)


def _status_entscheiden(tid: int, neu: tuple, geladen: tuple | None, aktuell: tuple) -> str:
    """_wert_entscheiden für den Status eines Starts. Steht schon der Stand da, den die Bestätigungsseite für einen
    „anders als eingegeben“ endenden Start angekündigt hat, ist nichts mehr zu tun: Sonst meldete ein doppelt
    abgeschicktes Formular einen Konflikt mit sich selbst. Gilt die Seite noch und ist der Stand der geladene, ist noch
    nichts geschehen: Der Start gehört dann weiter zur bestätigten Liste."""
    ende = request.form.get(f"{_DQ_ENDE}{tid}")
    erledigt = not g.get("dq_seite_gilt") or aktuell != geladen
    if ende is not None and erledigt and aktuell == (bool(ende), neu[1], ende if ende in db.DQ_GRUENDE else ""):
        return _UEBERSPRINGEN
    return _wert_entscheiden(neu, geladen, aktuell)


def _dq_pruefwert(plan: db.DqVorschau) -> str:
    """Kennung der gezeigten Liste, damit das Bestätigen nur für genau diese Folgen gilt."""
    inhalt = json.dumps([[tid, plan.vorher[tid], wert, tid in plan.weitere] for tid, wert in plan.nachher.items()]
                        + [[f.ausloeser, f.betroffen] for f in plan.faelle])
    return hashlib.sha256(inhalt.encode("utf-8")).hexdigest()


def _dq_bestaetigen(conn, einheiten: dict[int, tuple[tuple, tuple | None]], ergebnis_je_id: dict[int, dict],
                    ziel_url: str, seite_gilt: bool, offene_texte) -> tuple[str | None, _DqFreigabe | None]:
    """Vor dem Speichern aufrufen: Liefert (Bestätigungsseite, None), wenn die Status-Änderungen weitere Starts
    treffen und das Formular sie noch nicht (oder für eine andere Liste) bestätigt, sonst (None, Freigabe
    für _status_einheiten_schreiben). `einheiten` wie in
    _status_einheiten_schreiben, `ergebnis_je_id` der Stand ALLER Starts; Zeilen mit Konflikt werden
    nicht geschrieben und zählen nicht. `seite_gilt`: siehe _bestaetigung_ausfuehren. `offene_texte(ergebnis_je_id,
    folgen)` nennt die offenen Konflikte des Formulars (_offene_fuer_rueckfrage); `folgen`: IDs der mitgeänderten Starts."""
    wuensche = {tid: _dq_wert(neu) for tid, (neu, geladen) in einheiten.items()
                if _status_entscheiden(tid, neu, geladen, _status_tupel(ergebnis_je_id.get(tid) or {})) == _SCHREIBEN}
    # Konfliktprüfung, gezeigte Liste und Freigabe zu „Nur Starts von …“ rechnen mit demselben Stand.
    stand = {tid: db.dq_wert(ergebnis) for tid, ergebnis in ergebnis_je_id.items()}
    plan = db.dq_vorschau(conn, wuensche, stand=stand)
    if not plan.weitere:
        return None, _DqFreigabe(frozenset(), _dq_pruefwert(plan))
    form, pruefwert = request.form, _dq_pruefwert(plan)
    wahl = {fall: form.get(f"{_DQ_UMFANG}{fall.ausloeser[0]}") for fall in plan.faelle}
    if seite_gilt and form.get(_DQ_BESTAETIGT) == pruefwert and all(w in ("alle", "hund") for w in wahl.values()):
        nur_hund = frozenset(tid for fall, w in wahl.items() if w == "hund" for tid in fall.ausloeser)
        if nur_hund:
            plan = db.dq_vorschau(conn, wuensche, stand=stand, nur_hund=nur_hund)
        return None, _DqFreigabe(nur_hund, _dq_pruefwert(plan))

    starts = {t["id"]: t for t in db.list_teilnehmer(conn)}
    punkte_spalten = [spalte for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten]
    ergebnisse = db.ergebnisse_je_teilnehmer(conn)

    def eintraege(quelle: db.DqVorschau, ids) -> dict[str, list[dict]]:
        listen = {"gesetzt": [], "geaendert": [], "frei": []}
        for tid in ids:
            neu = quelle.nachher[tid]
            listen["frei" if neu is None else "gesetzt" if quelle.vorher[tid] is None else "geaendert"].append({
                "name": _dq_start_text(starts[tid]), "grund": db.dq_wert_text(neu),
                "punkte": any(ergebnisse[tid].get(s) is not None for s in punkte_spalten),
                "abweichend": tid in quelle.weitere and tid in wuensche,
            })
        return listen

    # Mit Wahl („Alle“ oder „Nur Starts von <Hund>“) stehen in den Listen nur die Folgen, die auf jeden Fall eintreten;
    # was von der Wahl abhängt, steht getrennt (UX-Test Web 25.12.2026).
    wenig = plan if not plan.faelle else db.dq_vorschau(
        conn, wuensche, stand=stand, nur_hund=[tid for fall in plan.faelle for tid in fall.ausloeser])
    sicher = [tid for tid, neu in plan.nachher.items() if tid in wenig.nachher and wenig.nachher[tid] == neu]
    immer = eintraege(plan, sicher)
    nur_alle = eintraege(plan, [tid for tid in plan.nachher if tid not in sicher])
    nur_dieser_hund = eintraege(wenig, [tid for tid in wenig.nachher if tid not in sicher])
    gesetzt, geaendert, frei = (immer[art] + nur_alle[art] for art in ("gesetzt", "geaendert", "frei"))
    faelle = [{"feld": f"{_DQ_UMFANG}{fall.ausloeser[0]}",
               "person": f"{starts[fall.ausloeser[0]]['vorname']} {starts[fall.ausloeser[0]]['nachname']}",
               "hund": starts[fall.ausloeser[0]]["rufname_hund"] or "diesem Hund",
               "nummern": ", ".join(_dq_start_text(starts[tid]) for tid in fall.betroffen)}
              for fall in plan.faelle]
    # Eine einzige Änderung: „Alle“ und „Nur Starts von <Hund>“ als Knöpfe, sonst die Wahl je Fall.
    als_knoepfe = len(faelle) == 1 and sum(
        wert != db.dq_wert(ergebnis_je_id.get(tid)) for tid, wert in wuensche.items()) == 1
    # Überschrift nach Eingabe und Folgen: Eine Rücknahme heißt nicht „Disqualifikation bestätigen“.
    geaendert_auf = {wert for tid, wert in wuensche.items() if wert != stand.get(tid)}
    ruecknahme = None in geaendert_auf or bool(frei)
    disqualifikation = bool(geaendert_auf - {None} or gesetzt or geaendert)
    titel = ("Änderungen bestätigen" if ruecknahme and disqualifikation
             else "Rücknahme bestätigen" if ruecknahme else "Disqualifikation bestätigen")
    if faelle and not als_knoepfe:  # der Knopf speichert mehr als die Auswahl, wenn auch etwas zurückgenommen wird
        knopf = "Alles so speichern" if ruecknahme else "Auswahl übernehmen"
    elif not frei and not geaendert:
        knopf = "Alle disqualifizieren"
    elif not gesetzt and not geaendert:
        knopf = "Alle zurücknehmen"
    else:
        knopf = "Alles so speichern"
    felder = _felder_weiterreichen(form) + [
        (f"{_DQ_ENDE}{tid}", wert or "") for tid, wert in plan.nachher.items() if tid in plan.weitere and tid in wuensche]
    return render_template(
        "dq_bestaetigen.html", veranstaltung=db.get_veranstaltung(conn),
        ziel_url=ziel_url, felder=felder, pruefwert=pruefwert, kennung=_dq_kennung_neu(),
        erneut=_DQ_BESTAETIGT in form,
        titel=titel, immer=immer, nur_alle=nur_alle, nur_dieser_hund=nur_dieser_hund,
        bleiben=[f"{_dq_start_text(starts[tid])}: {db.dq_wert_text(db.dq_wert(ergebnisse[tid]))}"
                 for tid in plan.bleiben],
        faelle=faelle, knopf=knopf, als_knoepfe=als_knoepfe, offene=offene_texte(ergebnis_je_id, set(plan.weitere)),
    ), None


def _dq_speichern(conn, einheiten: dict[int, tuple[tuple, tuple | None]], ziel_url: str, schreiben, offene_texte,
                  gesammelt: bool = False):
    """Fragt bei Bedarf nach (_dq_bestaetigen) und speichert: liefert (Bestätigungsseite, None) oder (None,
    Ergebnis von `schreiben(stand, freigabe)`). `stand`: Ergebniszeilen aller Starts je ID. `offene_texte`: siehe
    _dq_bestaetigen.
    Hat jemand anderes genau zwischen Prüfung und Schreiben etwas geändert, beginnt beides von vorn: Dann
    erscheint die Bestätigungsseite mit der neuen Liste bzw. die übliche Konfliktmeldung. Nach _DQ_VERSUCHE
    Versuchen zeigt _termin_erforderlich das Formular mit den Eingaben und einem Hinweis.
    Wird alles in EINER Transaktion geschrieben (`gesammelt` oder Bestätigungsseite), sperrt jeder Versuch die
    Ergebniszeilen vor dem Lesen: Was andere bis dahin speichern, steht im Stand und ergibt einen Konflikt."""
    for versuch in range(_DQ_VERSUCHE):
        if isinstance(conn, _EineTransaktion):
            conn.ergebnisse_sperren()
        elif gesammelt:
            db.ergebnisse_sperren(conn)
        stand = db.ergebnisse_je_teilnehmer(conn)
        seite, freigabe = _dq_bestaetigen(conn, einheiten, stand, ziel_url, bool(g.get("dq_seite_gilt")), offene_texte)
        if seite is not None:
            g.dq_gefragt = True
            return seite, None
        try:
            return None, schreiben(stand, freigabe)
        except _DqAbweichung:
            if versuch == _DQ_VERSUCHE - 1:
                raise
            # Das Zurücknehmen hat bei PostgreSQL auch die Wahl des Termin-Schemas zurückgenommen.
            db.oeffne_termin_postgres(conn, session["schema_name"])
            if g.get("dq_seite_gilt") and not conn.beanspruchen():  # auch der Verbrauch ist zurückgenommen
                raise _SeiteVerbraucht


def _zuletzt_geaendert_text(conn, teilnehmer_id: int, bereich: str) -> str:
    """UX-Test Web 12/2026 (W16): Zusatz zu einem Konflikttext, wer den Bereich (Disziplin bzw.
    db.BEREICH_STATUS) zuletzt und wann geändert hat - „ Zuletzt geändert: helfer, vor 2 Min.“. Den
    Benutzernamen sehen wie in der Ergebnistabelle (B6) nur Administratoren, die Zeit alle. Leer, wenn
    nichts gemerkt ist. Nur im seltenen Konfliktfall gelesen."""
    eintrag = (db.aenderungen_lesen(conn).get(teilnehmer_id) or {}).get(bereich)
    if not eintrag:
        return ""
    name, zeit = eintrag
    wer = f"{name}, " if session.get("ist_admin") else ""
    return f" Zuletzt geändert: {wer}{_vor_wann(zeit)}."


def _extern_gesperrt(geladen: tuple | None, aktuell: tuple, neue_po: bool) -> bool:
    """Hat jemand anderes die Zeile seit dem Laden disqualifiziert oder durch einen Abbruch ohne Grund
    gesperrt, sind Punkte aus dem alten Stand hinfällig (wie im Desktop: Eingaben verworfen)."""
    if geladen is None:
        return False
    return (aktuell[0] and not geladen[0]) or (
        _punkte_gesperrt(*aktuell, neue_po=neue_po) and not _punkte_gesperrt(*geladen, neue_po=neue_po))


def _ohne_sperre_text(disziplinen: list[str], dq: bool) -> str:
    """Hinweis, wenn Punkte nicht gespeichert wurden, weil der abgeschickte Status sie von der Wertung ausnehmen
    sollte (_punkte_gesperrt), der Start danach aber nicht gesperrt ist - etwa weil jemand anderes den Status
    inzwischen geändert hat. Gespeichert würden sie sofort gewertet. Neutral formuliert: Das Häkchen kann auch von
    jemand anderem stammen (beim Laden schon da oder nach einem Konflikt der Einzelseite stehen geblieben)."""
    wahl = "„Disqualifiziert“ angehakt" if dq else "„Abbruch ohne Grund“ gewählt"
    return (f"Die eingetragenen Punkte ({', '.join(disziplinen)}) wurden nicht gespeichert, weil im Formular {wahl} "
            "war. Bitte den aktuellen Stand prüfen.")


def _punkte_konflikt_text(disziplin: str, suche, anzeige, aktuelle_texte: tuple) -> str:
    """Hinweis, wenn die Punkte einer Disziplin nicht gespeichert wurden, weil sie inzwischen jemand
    anderes geändert hat; `aktuelle_texte` ist der aktuelle Stand als Texte (Suche, Anzeige)."""
    return (f"{disziplin} wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: {_paar_text(*aktuelle_texte)}) - "
            f"deine Eingabe {_paar_text(suche, anzeige)} wurde nicht gespeichert.")


def _paar_text(suche, anzeige) -> str:
    """Punkte einer Disziplin (Zahlen, Texte oder None) als „40/–“."""
    return "/".join("–" if wert in (None, "") else str(wert) for wert in (suche, anzeige))


def _gesperrt_konflikt_text(ergebnis: dict, eingaben: list[tuple]) -> str:
    """Funktionstest 12/2026 (F1): Hinweis, wenn Punkte nicht gespeichert wurden, weil jemand anderes
    den Start seit dem Laden gesperrt hat (_extern_gesperrt) - nennt den neuen Status statt geänderter
    Punkte. `ergebnis` ist der aktuelle Stand, `eingaben` die verworfenen (Disziplin, Suche, Anzeige)."""
    ihre = "; ".join(f"{d} {_wert_zu_text(s) or '–'}/{_wert_zu_text(a) or '–'}" for d, s, a in eingaben)
    return (f"Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: {_tabellen_status_text(ergebnis)}) - "
            f"deine Punkte ({ihre}) wurden nicht gespeichert.")


# --- Ergebnistabelle (/ergebnisse) -----------------------------------------------------
#
# Marco 18.11.2026: die Ergebniserfassung als Tabelle wie im Desktop-Reiter „Ergebniserfassung“
# (desktop_ergebnis.py), zusätzlich zur Erfassung je Teilnehmer (/teilnehmer/<id>). Eine Zeile je
# teilnehmenden Teilnehmer, je Disziplin Suche und Anzeige, dazu „Disqualifiziert“, „Abbruch“
# (Grund aus db.abbruch_gruende, ab der neuen PO mit „Fehlverhalten“), der Grund einer
# Disqualifikation (PO5, db.DQ_GRUENDE) und der Status. Reine Formulartabelle ohne JavaScript (CSP
# script-src 'none'): alles prüft der Server.
#
# Speichern (POST, ein Formular, „Alle speichern“):
#   - Es werden nur die Zeilen gespeichert, die im Formular stehen (also die sichtbaren: der
#     Filter ist ein GET-Formular, die Filterwerte hängen an der Adresse des Speicher-Formulars).
#   - Gemeinsame Regeln mit der Einzelseite: _pruefe_und_parse_formular (Zahlen, 0-60/0-40,
#     Suche UND Anzeige), über _ZeilenFormular für die Feldnamen einer Zeile.
#   - Validierungsfehler in IRGENDEINER Zeile: es wird NICHTS gespeichert, die Seite wird aus den
#     abgeschickten Werten neu aufgebaut (alle Eingaben bleiben), die Fehler stehen an der Zeile.
#   - Lost-Update-Schutz je Zeile und Einheit (Punkte einer Disziplin, Status Disqualifiziert/
#     Abbruch): jede Zeile trägt ein verstecktes Feld geladen_<id> mit dem beim Laden sichtbaren
#     Stand. Unveränderte Einheiten werden nicht geschrieben. Eine geänderte Einheit, deren DB-
#     Stand inzwischen vom geladenen abweicht (anderer Richter), wird NICHT überschrieben: die
#     Zeile erscheint mit dem Hinweis „inzwischen von jemand anderem geändert“ und dem aktuellen
#     Wert, die eigene Eingabe bleibt im Feld, bis sie erneut gespeichert wird (_Konflikt); die
#     übrigen Einheiten und Zeilen sind gespeichert (die Meldung nennt beides).
#   - Haken je Konfliktzeile (Marco 25.12.2026): Offene Einheiten stehen mit dem genannten Stand in gezeigt_<id>
#     (_GEZEIGT_FELD). Sie werden nur mit dem Haken „Meinen Wert übernehmen“ (_HAKEN_FELD) gespeichert, sonst bleibt der
#     andere Stand und die Zeile offen. Ohne offene Einheit ist der Haken wirkungslos; er ersetzt weder die
#     Konfliktprüfung noch die Bestätigungsseite. Vorbelegt ist er nur nach „Abbrechen“ auf der Bestätigungsseite.
#   - Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund: Punkte, die im selben Schritt
#     eingetragen sind, werden geprüft und gespeichert, aber nicht gewertet (Marco 23.12.2026, wie im
#     Desktop); nach einer Rücknahme zählen sie wieder. Ein Abbruch braucht einen Grund. Siehe
#     _punkte_gesperrt.

_HAKEN_FELD = "uebernehmen_"  # + ID
_HAKEN_TEXT = "Meinen Wert übernehmen"
_STATUS_OHNE_HAKEN = (None, "", "")  # geladener Status, der zu keinem Stand passt: ergibt immer einen Konflikt

_TABELLE_MAX_FORMULARFELDER = 10000
_TABELLE_MAX_FORMULARBYTES = 4 * 1024 * 1024
_TABELLE_SAMMELSPEICHERN_UEBER = 200  # wie _SAMMELSPEICHERN_UEBER_TEILNEHMER im Desktop
_ABBRUCH_OHNE_GRUND = "ohne_grund"  # wie desktop_ergebnis_zellen._ABBRUCH_OHNE_GRUND (Altdaten)


def _disziplinen_von(teilnehmer: dict) -> list[str]:
    return [teilnehmer["disziplin"]] if teilnehmer["art"] == "ED" else list(db.ALLE_DISZIPLINEN)


def _abbruch_code(ergebnis: dict) -> str:
    """"" (kein Abbruch), Code der alten oder neuen PO (aus abbruch_grund oder abbruch_grund_neu,
    db.abbruch_code) oder _ABBRUCH_OHNE_GRUND (Altdaten)."""
    if not ergebnis.get("abbruch"):
        return ""
    return db.abbruch_code(ergebnis) or _ABBRUCH_OHNE_GRUND


#: Auswahl des Grundes einer Disqualifikation (PO5, gilt unabhängig vom Datum): (Code, Listentext).
_DQ_AUSWAHL = [(code, texte[0]) for code, texte in db.DQ_GRUENDE.items()]


def _abbruch_auswahl(neue_po: bool, *gewaehlt: str) -> list[tuple[str, str]]:
    """Abbruchgründe der geltenden PO als (Code, Listentext) für die Auswahl (PO4). Ein gewählter oder
    gespeicherter Code, den diese PO nicht kennt (z. B. „Fehlverhalten“, nachdem das Datum vor den
    Stichtag verlegt wurde), kommt dazu - sonst zeigte die Auswahl „kein Abbruch“ und das nächste
    Speichern löschte den Abbruch still. Nur bekannte Codes, Texte immer aus der PO-Tabelle."""
    auswahl = [(code, texte[0]) for code, texte in db.abbruch_gruende(neue_po).items()]
    for code in gewaehlt:
        if code in db.ALLE_ABBRUCH_CODES and code not in dict(auswahl):
            auswahl.append((code, db.abbruch_listentext(code)))
    return auswahl


def _dq_text(ergebnis: dict) -> str:
    """„disqualifiziert“, mit Grund (PO5) z. B. „disqualifiziert (Sozialverträglichkeit)“."""
    code = db.dq_code(ergebnis)
    return f"disqualifiziert ({db.DQ_GRUENDE[code][0]})" if code else "disqualifiziert"


def _tabellen_status_text(ergebnis: dict) -> str:
    """Status wie im Desktop (_gespeicherter_status_text); PO5: mit Grund der Disqualifikation."""
    code = _abbruch_code(ergebnis)
    if ergebnis.get("disqualifiziert"):
        return _dq_text(ergebnis)
    if code == _ABBRUCH_OHNE_GRUND:
        return "Abbruch"
    if code:
        return f"Abbruch: {db.abbruch_statustext(code)}"
    if any(ergebnis.get(spalte) is not None for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten):
        return "gespeichert"
    return "noch kein Ergebnis"


def _status_stand_text(status: tuple) -> str:
    """Wie _tabellen_status_text, aber für ein Status-Tupel (_status_tupel) ohne Ergebniszeile."""
    dq, abbruch, _grund = status
    if dq:
        return f"disqualifiziert, {db.dq_wert_text(_dq_wert(status))}"
    if not abbruch:
        return "kein Abbruch, nicht disqualifiziert"
    return "Abbruch" if abbruch == _ABBRUCH_OHNE_GRUND else f"Abbruch: {db.abbruch_statustext(abbruch)}"


def _status_aktuell_text(ergebnis: dict) -> str:
    """Gespeicherter Status neben einer offenen Eingabe zu Disqualifiziert/Abbruch. Ohne beides steht das da und nicht,
    ob Punkte gespeichert sind."""
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return _tabellen_status_text(ergebnis)
    return _status_stand_text((False, "", ""))


def _tabellen_stand(teilnehmer: dict, ergebnis: dict) -> str:
    """Status einer Zeile der Ergebnistabelle in den Worten von „Ergebnisse eintragen“ am PC
    (desktop_ergebnis._zeilenstatus_setzen): „offen“, „n Felder fehlen“, sonst wie _tabellen_status_text."""
    text = _tabellen_status_text(ergebnis)
    if text == "noch kein Ergebnis":
        return "offen"
    if text != "gespeichert":
        return text
    fehlend = sum(ergebnis.get(spalte) is None for d in _disziplinen_von(teilnehmer) for spalte in db.DISZIPLIN_SPALTEN[d])
    return "gespeichert" if not fehlend else "1 Feld fehlt" if fehlend == 1 else f"{fehlend} Felder fehlen"


def _ergebnis_zustand(teilnehmer: dict, ergebnis: dict) -> dict:
    """Der in der Tabelle sichtbare Stand einer Zeile aus der Datenbank: Punkte je Disziplin als
    Text, Disqualifiziert, Abbruchcode, DQ-Grund."""
    punkte = {}
    for disziplin in _disziplinen_von(teilnehmer):
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        punkte[disziplin] = (_wert_zu_text(ergebnis.get(spalte_suche)), _wert_zu_text(ergebnis.get(spalte_anzeige)))
    dq, abbruch, dq_grund = _status_tupel(ergebnis)
    return {"punkte": punkte, "dq": dq, "abbruch": abbruch, "dq_grund": dq_grund}


def _zustand_status(zustand: dict) -> tuple[bool, str, str]:
    """Status-Tupel (wie _status_tupel) aus einem Zustand von _ergebnis_zustand bzw. _geladen_lesen."""
    return zustand["dq"], zustand["abbruch"], zustand["dq_grund"]


def _geladen_text(teilnehmer: dict, zustand: dict) -> str:
    """Inhalt des versteckten Feldes geladen_<id>: "S,A" je Disziplin (Reihenfolge von
    _disziplinen_von), dann der DQ-Teil (0/1 oder Code des DQ-Grundes, _dq_teil) und der
    Abbruchcode, getrennt durch "|"."""
    punkte = [",".join(zustand["punkte"][d]) for d in _disziplinen_von(teilnehmer)]
    return "|".join([*punkte, _dq_teil(zustand["dq"], zustand["dq_grund"]), zustand["abbruch"]])


def _gezeigt_text(teilnehmer: dict, offen: dict[str, tuple]) -> str:
    """Inhalt des versteckten Feldes gezeigt_<id> (_GEZEIGT_FELD): wie _geladen_text, aber nur mit den offenen Einheiten;
    die übrigen Teile bleiben leer. Ohne offene Einheit leer."""
    if not offen:
        return ""
    status = offen.get(db.BEREICH_STATUS)
    return "|".join([*(",".join(offen.get(d, ())) for d in _disziplinen_von(teilnehmer)),
                     _einzelseite_status_text(*status) if status else "|"])


def _gezeigt_lesen(teilnehmer: dict, roh: str | None) -> dict[str, tuple]:
    """Gegenstück zu _gezeigt_text; fehlende und kaputte Teile gelten als nicht gezeigt."""
    teile = (roh or "").split("|")
    disziplinen = _disziplinen_von(teilnehmer)
    if len(teile) != len(disziplinen) + 2:
        return {}
    stand = {d: _paar_lesen(teil) for d, teil in zip(disziplinen, teile)}
    stand[db.BEREICH_STATUS] = _status_lesen("|".join(teile[-2:]))
    return {einheit: wert for einheit, wert in stand.items() if wert is not None}


def _geladen_lesen(teilnehmer: dict, roh: str | None) -> dict | None:
    """Gegenstück zu _geladen_text. None, wenn das Feld fehlt oder kaputt ist; was daraus folgt, entscheidet
    _geladen_aus_formular."""
    if roh is None:
        return None
    teile = roh.split("|")
    disziplinen = _disziplinen_von(teilnehmer)
    if len(teile) != len(disziplinen) + 2:
        return None
    punkte = {}
    for disziplin, teil in zip(disziplinen, teile):
        suche, trenner, anzeige = teil.partition(",")
        if not trenner:
            return None
        punkte[disziplin] = (suche.strip(), anzeige.strip())
    dq_teil, abbruch = _dq_teil_lesen(teile[-2]), teile[-1]
    if dq_teil is None or not _abbruch_code_gueltig(abbruch):
        return None
    return {"punkte": punkte, "dq": dq_teil[0], "abbruch": abbruch, "dq_grund": dq_teil[1]}


def _geladen_aus_formular(teilnehmer: dict, formular) -> dict | None:
    """Vergleichsstand einer Zeile (Tabelle, Bogen) wie _geladen_lesen, für die offenen Einheiten der auf der Seite
    gezeigte Stand; diese stehen in `offen`. Fehlt geladen_<id>, ist der Stand unbekannt (None); ist es da, aber kaputt,
    passt es zu keinem Stand und jede Eingabe ist ein Konflikt."""
    tid = teilnehmer["id"]
    geladen = _geladen_lesen(teilnehmer, _feld_roh(formular, f"geladen_{tid}"))
    gezeigt = _gezeigt_lesen(teilnehmer, _feld_roh(formular, f"{_GEZEIGT_FELD}{tid}"))
    if geladen is None:
        if not gezeigt and f"geladen_{tid}" not in formular:
            return None
        geladen = {"punkte": {d: _PAAR_PASST_NIE for d in _disziplinen_von(teilnehmer)}, "dq": None, "abbruch": "", "dq_grund": ""}
    return _zustand_mit(geladen, gezeigt) | {"offen": frozenset(gezeigt)}


def _zustand_mit(zustand: dict, einheiten: dict[str, tuple]) -> dict:
    """`zustand` (wie _ergebnis_zustand), in dem die genannten Einheiten ersetzt sind."""
    dq, abbruch, dq_grund = einheiten.get(db.BEREICH_STATUS, _zustand_status(zustand))
    return {"punkte": {d: einheiten.get(d, paar) for d, paar in zustand["punkte"].items()},
            "dq": dq, "abbruch": abbruch, "dq_grund": dq_grund}


def _zeile_wieder_offen(conn, teilnehmer: dict, formular, ergebnis: dict, neue_po: bool, *, mit_haken: bool,
                        auch_neue: bool = False) -> _Konflikt:
    """_wieder_offen für eine abgeschickte Zeile der Tabelle bzw. den Bogen."""
    tid, disziplinen = teilnehmer["id"], _disziplinen_von(teilnehmer)
    geladen = _geladen_aus_formular(teilnehmer, formular)
    zeile = _ZeilenFormular(formular, tid, geladen)
    status = _status_neu(_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"), _feld_zu_text(zeile, "dq_grund"))
    return _wieder_offen(
        conn, tid, {d: _disziplin_text_werte(zeile, d) for d in disziplinen}, _geladene_werte_aus_formular(zeile, disziplinen),
        (status, geladen and _zustand_status(geladen)), geladen["offen"] if geladen else (), ergebnis, neue_po,
        mit_haken=mit_haken, auch_neue=auch_neue)


def _zeile_offene_texte(conn, teilnehmer: dict, formular, ergebnis: dict, neue_po: bool, *, mit_haken: bool,
                         folge: bool = False) -> list[str]:
    """Offene Konflikte einer Zeile bzw. des Bogens für die Bestätigungsseite (_offene_fuer_rueckfrage)."""
    konflikt = _zeile_wieder_offen(conn, teilnehmer, formular, ergebnis, neue_po, mit_haken=mit_haken, auch_neue=True)
    if not konflikt.offen:
        return []
    ohne_haken = mit_haken and _feld_zu_text(formular, f"{_HAKEN_FELD}{teilnehmer['id']}") != "1"
    geladen = _geladen_aus_formular(teilnehmer, formular)
    ersetzt = [] if ohne_haken else [
        einheit for einheit, stand in konflikt.offen.items() if (einheit in geladen["offen"] or not mit_haken)
        and geladen["punkte"].get(einheit, _zustand_status(geladen)) == stand]
    return _offene_fuer_rueckfrage(teilnehmer, konflikt, ersetzt,
                                   f"bleibt, der Haken „{_HAKEN_TEXT}“ fehlt" if ohne_haken
                                   else "bleibt, deine Eingabe wird nicht gespeichert", folge)


class _ZeilenFormular:
    """Sicht auf die Felder EINER Tabellenzeile mit den Feldnamen der Einzelseite
    (suche_<Disziplin>, geladen_suche_<Disziplin> ...), damit _pruefe_und_parse_formular und die
    Lost-Update-Hilfen unverändert wiederverwendet werden: Eingabefelder heißen in der Tabelle
    <name>_<Teilnehmer-ID>, der geladene Stand kommt aus dem einen Feld geladen_<id>."""

    def __init__(self, formular, teilnehmer_id: int, geladen: dict | None):
        self._formular = formular
        self._id = teilnehmer_id
        self._geladen = geladen

    def get(self, name: str, default=None):
        if name.startswith(_GEZEIGT_FELD):  # steckt schon in `geladen` (_geladen_aus_formular)
            return default
        if name.startswith(("geladen_suche_", "geladen_anzeige_")):
            art, _, disziplin = name[len("geladen_"):].partition("_")
            if self._geladen is None or disziplin not in self._geladen["punkte"]:
                return default
            return self._geladen["punkte"][disziplin][0 if art == "suche" else 1]
        return self._formular.get(f"{name}_{self._id}", default)


def _tabellen_filter(quelle=None, vorsatz: str = "") -> dict:
    """Filter aus der Adresse (GET und, über die Adresse des Speicher-Formulars, auch POST) oder aus den Feldern
    `vorsatz`<Name> eines Formulars."""
    quelle = request.args if quelle is None else quelle
    return {name: (quelle.get(vorsatz + name) or "").strip()[:laenge] for name, laenge in (("lk", 80), ("nr", 10), ("q", 80))}


def _tabellen_teilnehmer(conn, filter_: dict) -> list[dict]:
    """Teilnehmende Teilnehmer, die zum Filter passen, in der Reihenfolge der Tabelle: nach
    Startnummer aufsteigend (UX-Test Web 19.11.2026, C2, Marco; vorher nach Prüfung, dann
    Startnummer), ohne Startnummer am Ende und diese nach Prüfung und Name (Startnummern sind
    eindeutig)."""
    gefunden = []
    for t in db.list_teilnehmer(conn, nur_teilnehmende=True):
        if filter_["lk"] and db.leistungsklasse_label(t) != filter_["lk"]:
            continue
        if filter_["nr"] and str(t["startnummer"] or "") != filter_["nr"]:
            continue
        if filter_["q"] and not _name_passt_zur_suche(t, filter_["q"]):
            continue
        gefunden.append(t)
    gefunden.sort(key=lambda t: (
        t["startnummer"] is None, t["startnummer"] or 0,
        db.pruefung_sortierschluessel(db.leistungsklasse_label(t)), db.sortierschluessel_text(t["nachname"]),
    ))
    return gefunden


def _zeilen_ids_aus_formular(formular) -> list[int]:
    """Teilnehmer-IDs der abgeschickten Zeilen (aus den Feldern geladen_<id>), ohne Doppelte."""
    ids: dict[int, None] = {}
    for name in formular.keys():
        nummer = name[len("geladen_"):]
        if name.startswith("geladen_") and nummer.isascii() and nummer.isdigit() and len(nummer) <= 12:
            ids[int(nummer)] = None
    return list(ids)


def _tabelle_pruefen(formular, ids: list[int], teilnehmer_je_id: dict, neue_po: bool, *,
                     mit_haken: bool) -> tuple[dict, dict]:
    """Phase 1 des Speicherns: liest und prüft alle Zeilen. Liefert ({id: Plan}, {id: Fehlertext});
    gespeichert wird nur, wenn es keinen Fehler gibt. Die Punkte werden auch bei einem gesperrten Start
    (_punkte_gesperrt) geprüft. `neue_po`: gilt für den Termin die neue PO (für den Abbruchgrund). `ohne_haken` im Plan:
    die offenen Einheiten der Zeile, wenn der Haken „Meinen Wert übernehmen“ fehlt (`mit_haken`: nur in der Tabelle)."""
    plaene: dict[int, dict] = {}
    fehler: dict[int, str] = {}
    for tid in ids:
        t = teilnehmer_je_id[tid]
        disziplinen = _disziplinen_von(t)
        geladen = _geladen_aus_formular(t, formular)
        zeile = _ZeilenFormular(formular, tid, geladen)
        dq = _feld_zu_text(formular, f"dq_{tid}") == "1"
        abbruch = _feld_zu_text(formular, f"abbruch_{tid}")
        dq_grund = _feld_zu_text(formular, f"dq_grund_{tid}")
        ohne_haken = (geladen["offen"] if mit_haken and geladen is not None and _feld_zu_text(formular, f"{_HAKEN_FELD}{tid}") != "1"
                      else frozenset())
        status_geladen = None if geladen is None else _zustand_status(geladen)
        if db.BEREICH_STATUS in ohne_haken:
            # Ein stehen gebliebener Grund, der sich nicht mehr speichern lässt, hält die übrigen Zeilen nicht auf.
            status_geladen = (status_geladen[0], abbruch, status_geladen[2])
        status_fehler = _status_fehler(dq, abbruch, dq_grund, status_geladen, neue_po)
        if status_fehler:
            fehler[tid] = status_fehler
            continue
        geladene_werte = _geladene_werte_aus_formular(zeile, disziplinen)
        werte, text = _pruefe_und_parse_formular(zeile, disziplinen, geladene_werte, abbruch=bool(abbruch))
        if text is not None:
            fehler[tid] = text
            continue
        plaene[tid] = {"zeile": zeile, "geladen": geladen, "geladene_werte": geladene_werte,
                       "status": _status_neu(dq, abbruch, dq_grund), "werte": werte, "ohne_haken": ohne_haken}
    return plaene, fehler


def _status_einheiten(plaene: dict) -> dict[int, tuple[tuple, tuple | None]]:
    """{ID: (neuer Status, geladener Status)} aus den Plänen von _tabelle_pruefen. Ein offener Status ohne Haken bekommt
    _STATUS_OHNE_HAKEN: So schreibt ihn niemand, auch nicht nach der Bestätigungsseite."""
    einheiten = {}
    for tid, plan in plaene.items():
        geladen = None if plan["geladen"] is None else _zustand_status(plan["geladen"])
        if db.BEREICH_STATUS in plan["ohne_haken"] and plan["status"] != geladen:
            geladen = _STATUS_OHNE_HAKEN
        einheiten[tid] = plan["status"], geladen
    return einheiten


def _gesammelt_speichern(plaene: dict) -> bool:
    """Viele Zeilen: alles in EINER Transaktion speichern (ganz oder gar nicht)."""
    return len(plaene) > _TABELLE_SAMMELSPEICHERN_UEBER


def _tabelle_schreiben(conn, plaene: dict, ergebnis_je_id: dict,
                       freigabe: _DqFreigabe, *, mit_haken: bool) -> tuple[set, dict[int, _Konflikt]]:
    """Phase 2: Konfliktprüfung gegen den aktuellen DB-Stand und Schreiben. Liefert (IDs der
    Zeilen mit geschriebenen Werten, {id: was offen blieb}). Zuerst alle Status zusammen
    (_status_einheiten_schreiben, unabhängig von der Reihenfolge der Zeilen), dann die Punkte. Ab
    _TABELLE_SAMMELSPEICHERN_UEBER Zeilen alles in EINER Transaktion (ganz oder gar nicht; die Ergebniszeilen
    sperrt _dq_speichern vor dem Lesen, eine feste Reihenfolge der Zeilen gibt es hier nicht), sonst die
    Status in einer und die Punkte mit einem Commit je Wert. Punkte eines Starts, den dieses Speichern
    (mit) disqualifiziert, werden gespeichert und nur nicht gewertet; endet ein als disqualifiziert
    abgeschickter Start ohne Sperre, werden sie nicht gespeichert, sondern genannt (_ohne_sperre_text).
    `mit_haken`: Konfliktzeilen bekommen den Haken „Meinen Wert übernehmen“ (Tabelle, nicht Bogen)."""
    gesammelt = _gesammelt_speichern(plaene)
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    einheiten = _status_einheiten(plaene)
    gespeichert, status_konflikte, dq_plan = _status_einheiten_schreiben(
        conn, einheiten, ergebnis_je_id, freigabe, commit=not gesammelt)
    konflikte: dict[int, _Konflikt] = {}
    gesperrt = {tid for tid, plan in plaene.items() if _punkte_gesperrt(*plan["status"], neue_po=neue_po)}
    mitbetroffen = set(dq_plan.nachher) if dq_plan is not None else set()
    danach = db.ergebnisse_je_teilnehmer(conn) if gesperrt or mitbetroffen & set(status_konflikte) else {}
    ohne_sperre = {tid for tid in gesperrt
                   if not _punkte_gesperrt(*_status_tupel(danach.get(tid) or {}), neue_po=neue_po)}
    for tid, plan in plaene.items():
        ergebnis = ergebnis_je_id.get(tid) or {}
        status_neu, status_aktuell = plan["status"], _status_tupel(ergebnis)
        status_geladen = None if plan["geladen"] is None else _zustand_status(plan["geladen"])
        status = _Konflikt([], {})
        if tid in status_konflikte:
            text, ursache, stand = status_konflikte[tid], _FREMD, ergebnis
            if tid in mitbetroffen:  # Folge der eigenen Änderung an einem anderen Start: es gilt der Stand danach
                stand, ursache = danach.get(tid) or {}, _EIGEN
                text = _status_konflikt_text(stand, "wurde inzwischen geändert")
            elif db.BEREICH_STATUS in plan["ohne_haken"] and status_aktuell == status_geladen:
                ursache = _OHNE_HAKEN
                text = (f"Disqualifiziert/Abbruch: Deine Änderung ist nicht gespeichert, der Haken „{_HAKEN_TEXT}“ fehlt "
                        f"(aktuell: {_status_aktuell_text(ergebnis)}).")
            if _status_tupel(stand) != status_neu:
                if mit_haken and _status_tupel(stand)[0] and not status_neu[0]:
                    text += " Der Haken nimmt die Disqualifikation zurück."
                status = _offener_status(status_neu, status_geladen, _status_tupel(stand), neue_po, mit_haken)._replace(
                    texte=[text], ursachen=frozenset({ursache}))
        geschrieben, punkte = _punkte_schreiben(
            conn, tid, plan["zeile"], plan["werte"], plan["geladene_werte"], lambda stand=ergebnis: stand, status_neu[0],
            extern_gesperrt=_extern_gesperrt(status_geladen, status_aktuell, neue_po), ohne_sperre=tid in ohne_sperre,
            ohne_haken=plan["ohne_haken"], commit=not gesammelt)
        if geschrieben:
            gespeichert.add(tid)
        if status.texte or punkte.texte:
            # Ohne eigene Ursache: nur Punkte, die wegen des Hakens „Disqualifiziert“ liegen blieben (ohne_sperre).
            ursachen = status.ursachen | punkte.ursachen or {_EIGEN if tid in mitbetroffen else _FREMD}
            konflikte[tid] = status._replace(texte=status.texte + punkte.texte, offen={**status.offen, **punkte.offen},
                                             ursachen=frozenset(ursachen))
    if gesammelt:
        conn.commit()
    _dq_folgen_merken(dq_plan)
    return gespeichert, konflikte


def _tabellen_fehlerfeld(fehler: str | None, punkte: dict[str, tuple[str, str]]) -> str | None:
    """Name (ohne ID) des Feldes, das der Fehlertext einer Zeile meint: „suche_<Disziplin>“, „anzeige_<Disziplin>“,
    „abbruch“, „dq_grund“ oder „dq“ (das fehlende Häkchen) - Ziel der Sprungmarke und Markierung; None ohne Fehler
    oder wenn er keines dieser Felder meint."""
    if fehler is None:
        return None
    for disziplin, (suche, _anzeige) in punkte.items():
        if disziplin in fehler:
            # „Bitte Suche UND Anzeige eintragen“: das leere Feld
            anzeige_gemeint = fehler.startswith("Anzeigeleistung") or (not fehler.startswith("Suchleistung") and suche.isdigit())
            return f"{'anzeige' if anzeige_gemeint else 'suche'}_{disziplin}"
    if fehler == _DQ_HAEKCHEN_FEHLT_TEXT:
        return "dq"
    return "dq_grund" if "Disqualifi" in fehler else "abbruch" if "Abbruch" in fehler else None


def _tabellenzeile(t: dict, ergebnis: dict, formular=None, fehler: str | None = None, konflikt: list[str] | None = None,
                   offen: _Konflikt | None = None, wieder: bool = False, *, neue_po: bool, mit_haken: bool = False) -> dict:
    """Eine Tabellenzeile fürs Template, ohne `formular` ganz aus der Datenbank. Mit `formular` (dem abgeschickten) stammen
    die Einheiten aus `offen` von dort: Eingaben, Häkchen, Auswahl und in geladen_<id> der ursprünglich geladene Stand;
    der gezeigte steht in gezeigt_<id>. `wieder`: Das Formular wird nur wieder angezeigt (Eingabefehler, „Abbrechen“,
    neue Anmeldung), alle Eingaben und der geladene Stand kommen von dort (wie _zeilen_aus_formular). Status und
    Abbruch-Optionen zeigen immer den gespeicherten Stand. `neue_po`: Abbruchgründe und Sperre der Punkte nach der neuen PO.
    `gesperrt` (Punktefelder nur lesbar) gilt nur für gespeicherte Sperren und nicht für eine Zeile mit Fehler
    oder nicht gespeicherten Punkten: ohne JavaScript ließen sich die Punkte sonst nicht berichtigen.
    `mit_haken` (Tabelle): Eine Zeile mit offenen Einheiten bekommt den Haken."""
    zustand = _ergebnis_zustand(t, ergebnis)
    geladen = _geladen_text(t, zustand)
    dq, abbruch, dq_grund = _zustand_status(zustand)
    punkte = dict(zustand["punkte"])
    einheiten = offen.offen if offen is not None else {}
    gezeigt: dict[str, tuple] = {}
    einst_offen: dict[str, tuple] = {}
    haken_gesetzt = ungespeichert = False
    if formular is not None:
        zeile = _ZeilenFormular(formular, t["id"], None)
        roh = _feld_roh(formular, f"geladen_{t['id']}")
        urspruenglich, vorher = _geladen_lesen(t, roh), _geladen_aus_formular(t, formular)
        schon_gezeigt = _gezeigt_lesen(t, _feld_roh(formular, f"{_GEZEIGT_FELD}{t['id']}"))
        if wieder:
            einst_offen = {d: _PAAR_PASST_NIE for d in punkte if d not in einheiten and _einst_offen(
                _punkte_normal(_disziplin_text_werte(zeile, d)), schon_gezeigt.get(d))}
            status = _status_neu(_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"), _feld_zu_text(zeile, "dq_grund"))
            if db.BEREICH_STATUS not in einheiten and _einst_offen(status, schon_gezeigt.get(db.BEREICH_STATUS)):
                einst_offen[db.BEREICH_STATUS] = _status_passt_nie(status[1])
        if urspruenglich is None and (wieder or einheiten):
            geladen = roh or ""
        elif wieder or einheiten:
            geladen = _geladen_text(t, _zustand_mit(vorher if wieder else zustand, {
                e: urspruenglich["punkte"].get(e, _zustand_status(urspruenglich)) for e in (*einheiten, *einst_offen)}))
        gezeigt = {**einheiten, **einst_offen}
        if offen is not None and offen.dq_bleibt:  # nicht als gezeigt führen: Speichern ergibt wieder einen Konflikt
            gezeigt.pop(db.BEREICH_STATUS)
            if db.BEREICH_STATUS in schon_gezeigt:
                gezeigt[db.BEREICH_STATUS] = schon_gezeigt[db.BEREICH_STATUS]
        # Vorbelegt nur nach „Abbrechen“, und nur wenn er noch genau den genannten Stand ersetzt.
        haken_gesetzt = (_DQ_ABBRECHEN in formular and _feld_zu_text(formular, f"{_HAKEN_FELD}{t['id']}") == "1"
                         and all(schon_gezeigt.get(e) == stand for e, stand in einheiten.items()))
        if wieder or db.BEREICH_STATUS in einheiten:
            dq = _feld_zu_text(formular, f"dq_{t['id']}") == "1"
            abbruch = _feld_zu_text(formular, f"abbruch_{t['id']}")
            dq_grund = _feld_zu_text(formular, f"dq_grund_{t['id']}")
        for disziplin in punkte:
            if wieder or disziplin in einheiten:
                punkte[disziplin] = _disziplin_text_werte(zeile, disziplin)
        ungespeichert = (_status_neu(dq, abbruch, dq_grund) != _zustand_status(zustand)
                         or any(_punkte_normal(paar) != zustand["punkte"][d] for d, paar in punkte.items()))
    if (db.BEREICH_STATUS in einheiten or db.BEREICH_STATUS in einst_offen) and not dq and fehler != _DQ_HAEKCHEN_FEHLT_TEXT:
        dq_grund = ""  # sonst verlangte das nächste Speichern das Häkchen dazu (_status_fehler)
    punkte_offen = any(d in einheiten for d in punkte)
    gesperrt = (fehler is None and not punkte_offen and _punkte_gesperrt(dq, abbruch, neue_po=neue_po)
                and _punkte_gesperrt(*_zustand_status(zustand), neue_po=neue_po))
    return {
        "id": t["id"],
        "teilnehmer": t,
        "label": db.leistungsklasse_label(t),
        "geladen": geladen,
        "gezeigt": _gezeigt_text(t, gezeigt),
        "punkte": [
            {"disziplin": d, "aktiv": d in punkte, "offen": d in einheiten,
             "suche": punkte[d][0] if d in punkte else "", "anzeige": punkte[d][1] if d in punkte else ""}
            for d in db.ALLE_DISZIPLINEN
        ],
        "dq": dq,
        "abbruch": abbruch,
        "dq_grund": dq_grund,
        "abbruch_gruende": _abbruch_auswahl(neue_po, abbruch, zustand["abbruch"]),
        "gesperrt": gesperrt,
        "punkte_offen": punkte_offen,
        "status_offen": db.BEREICH_STATUS in einheiten,
        "ungespeichert": ungespeichert,
        "haken": mit_haken and bool(einheiten),
        "haken_gesetzt": haken_gesetzt,
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie im Desktop).
        "abbruch_ohne_grund": abbruch == _ABBRUCH_OHNE_GRUND or zustand["abbruch"] == _ABBRUCH_OHNE_GRUND,
        "status": _tabellen_stand(t, ergebnis),
        "status_aktuell": _status_aktuell_text(ergebnis),
        "fehler": fehler,
        "fehlerfeld": _tabellen_fehlerfeld(fehler, punkte),
        "konflikt": konflikt,
    }


def _letzter_sonntag(jahr: int, monat: int) -> int:
    """Tag des letzten Sonntags im Monat (für März und Oktober, je 31 Tage)."""
    return 31 - (datetime(jahr, monat, 31).weekday() + 1) % 7


def _deutsche_zeit(zeitpunkt: datetime) -> datetime:
    """Zeitpunkt (mit Zeitzone) in deutscher Zeit. Der Container läuft in UTC (Marco nach der QS in U13:
    sonst zeigte „am TT.MM.“ kurz nach Mitternacht den Vortag). Mit Zonendaten über zoneinfo; fehlen sie
    (schlankes Image, Windows ohne tzdata), nach der EU-Regel: Sommerzeit vom letzten Sonntag im März
    bis zum letzten Sonntag im Oktober, jeweils 01:00 UTC."""
    try:
        from zoneinfo import ZoneInfo
        return zeitpunkt.astimezone(ZoneInfo("Europe/Berlin"))
    except (ImportError, KeyError, OSError, ValueError):  # ZoneInfoNotFoundError ist ein KeyError
        return _deutsche_zeit_nach_eu_regel(zeitpunkt)


def _deutsche_zeit_nach_eu_regel(zeitpunkt: datetime) -> datetime:
    """Rückfall von _deutsche_zeit ohne Zonendaten: MEZ bzw. MESZ nach der EU-Regel (siehe dort)."""
    utc = zeitpunkt.astimezone(timezone.utc)
    beginn = datetime(utc.year, 3, _letzter_sonntag(utc.year, 3), 1, tzinfo=timezone.utc)
    ende = datetime(utc.year, 10, _letzter_sonntag(utc.year, 10), 1, tzinfo=timezone.utc)
    stunden = 2 if beginn <= utc < ende else 1
    return utc.astimezone(timezone(timedelta(hours=stunden)))


def _vor_wann(zeitpunkt_iso: str, jetzt: datetime | None = None) -> str:
    """„gerade eben“, „vor 5 Min.“, „vor 2 Std.“ oder „am 20.11.“ (Datum in deutscher Zeit) - relativ
    statt Uhrzeit, damit der Text auch ohne Zeitzonen-Kenntnis des Lesers stimmt."""
    try:
        zeitpunkt = datetime.fromisoformat(zeitpunkt_iso)
    except (TypeError, ValueError):
        return "?"
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=timezone.utc)
    jetzt = jetzt or datetime.now(timezone.utc)
    sekunden = (jetzt - zeitpunkt).total_seconds()
    if sekunden < 60:
        return "gerade eben"
    if sekunden < 3600:
        return f"vor {int(sekunden // 60)} Min."
    if sekunden < 24 * 3600:
        return f"vor {int(sekunden // 3600)} Std."
    ortszeit = _deutsche_zeit(zeitpunkt)
    return f"am {ortszeit.day:02d}.{ortszeit.month:02d}."


@app.template_filter("hochgeladen")
def _hochgeladen_text(erstellt_am, jetzt: datetime | None = None) -> str:
    """„hochgeladen heute um 9:40 Uhr“ bzw. „hochgeladen am 26.12.2026 um 18:05 Uhr“ (deutsche Zeit) für die
    Terminlisten: Nach erneutem Veröffentlichen gleichen sich zwei Termine sonst in Verein, Ort, Datum und
    Anzahl (Marco 27.12.2026). `erstellt_am` ist ein datetime aus psycopg2 (TIMESTAMPTZ) oder ISO-Text;
    ohne lesbaren Zeitpunkt leer, die Liste bleibt dann bedienbar."""
    try:
        zeitpunkt = erstellt_am if isinstance(erstellt_am, datetime) else datetime.fromisoformat(erstellt_am)
    except (TypeError, ValueError):
        return ""
    if zeitpunkt.tzinfo is None:
        zeitpunkt = zeitpunkt.replace(tzinfo=timezone.utc)
    ortszeit = _deutsche_zeit(zeitpunkt)
    heute = _deutsche_zeit(jetzt or datetime.now(timezone.utc)).date()
    tag = "heute" if ortszeit.date() == heute else f"am {ortszeit:%d.%m.%Y}"
    return f"hochgeladen {tag} um {ortszeit.hour}:{ortszeit.minute:02d} Uhr"


def _zuletzt_texte(aenderungen: dict[str, tuple[str, str]] | None) -> tuple[str | None, str | None]:
    """(Kurztext der letzten Änderung, Einzelheiten je Bereich) für eine Tabellenzeile (nur Admins, B6)."""
    if not aenderungen:
        return None, None
    reihenfolge = list(db.ALLE_DISZIPLINEN) + [db.BEREICH_STATUS]
    eintraege = sorted(aenderungen.items(), key=lambda e: reihenfolge.index(e[0]) if e[0] in reihenfolge else 99)
    bereich, (name, zeit) = max(aenderungen.items(), key=lambda e: e[1][1])
    kurz = f"zuletzt {name}, {_vor_wann(zeit)} ({bereich})"
    einzeln = "; ".join(f"{b}: {n}, {_vor_wann(z)}" for b, (n, z) in eintraege)
    return kurz, einzeln


def _anzahl(anzahl: int, einzahl: str, mehrzahl: str) -> str:
    """„1 Zeile“ / „3 Zeilen“ - Zählwort passend zur Anzahl."""
    return f"{anzahl} {einzahl if anzahl == 1 else mehrzahl}"


def _gespeichert_text(anzahl: int) -> str:
    """UX-Test Web 19.11.2026 (B3): verständlich statt „n Zeile(n) gespeichert.“"""
    return f"Gespeichert: {anzahl} Teilnehmer."


def _sprungmarken(ids, sichtbare: list[dict], ziel: str) -> Markup:
    """„ Zur Zeile: Start-Nr. 5, Start-Nr. 32.“ - Links auf #<ziel>-<id> zu den genannten sichtbaren Zeilen in der
    Reihenfolge der Tabelle, ohne Startnummer mit dem Namen; leer, wenn keine davon zu sehen ist."""
    marken = [Markup('<a href="#{}-{}">{}</a>').format(
        ziel, t["id"], f"Start-Nr. {t['startnummer']}" if t.get("startnummer") else f"{t['nachname']}, {t['vorname']}")
        for t in sichtbare if t["id"] in ids]
    return Markup(" Zur Zeile: {}.").format(Markup(", ").join(marken)) if marken else Markup("")


def _tabellen_fehlermeldung(fehler_je_id: dict[int, str], sichtbare: list[dict]) -> Markup:
    """UX-Test Web 12/2026 (W2): obere Meldung bei Fehlerzeilen mit Sprungmarken (ohne Skript) zu jeder
    Fehlerzeile, in der Reihenfolge der Tabelle: „Start-Nr. 32“, ohne Startnummer der Name. Seit 25.12.2026 führen
    sie zum betroffenen Feld (#feld-<id>, _tabellen_fehlerfeld), am Handy lag es sonst seitlich außer Sicht.
    Gespeichert wird weiterhin nichts (W3: alles oder nichts)."""
    return Markup("Es wurde nichts gespeichert: {} mit Fehlern (rot markiert).{} Alle Eingaben stehen noch in "
                  "der Tabelle.").format(_anzahl(len(fehler_je_id), "Zeile", "Zeilen"),
                                         _sprungmarken(fehler_je_id, sichtbare, "feld"))


def _tabellen_konfliktmeldung(konflikte: dict[int, _Konflikt]) -> str:
    """Meldung über der Tabelle: wie viele Zeilen inzwischen geändert sind und wie vielen nur der Haken fehlt. „von jemand
    anderem“ steht nur da, wenn keine davon eine Folge der eigenen Änderung an einem anderen Start ist."""
    geaendert = [k.ursachen for k in konflikte.values() if k.ursachen not in ({_OHNE_HAKEN}, {_WIEDER})]
    ohne_haken = sum(k.ursachen == {_OHNE_HAKEN} for k in konflikte.values())
    wieder = sum(k.ursachen == {_WIEDER} for k in konflikte.values())
    saetze = []
    if geaendert:
        von = "" if any(_EIGEN in ursachen for ursachen in geaendert) else "von jemand anderem "
        saetze.append(f"Bei {_anzahl(len(geaendert), 'Teilnehmer', 'Teilnehmern')} wurde inzwischen {von}etwas geändert; "
                      "diese Werte wurden NICHT überschrieben (gelb markiert).")
    if ohne_haken:
        saetze.append(f"Bei {_anzahl(ohne_haken, 'Teilnehmer', 'Teilnehmern')} fehlt der Haken „{_HAKEN_TEXT}“: Deine "
                      "Eingabe ist dort nicht gespeichert (gelb markiert).")
    if wieder:
        saetze.append(f"{_anzahl(wieder, 'Zeile', 'Zeilen')} mit offenem Konflikt: Dort ist inzwischen etwas anderes "
                      "gespeichert (gelb markiert).")
    return " ".join(saetze)


def _bogen_ziel(wert: str | None, teilnehmer_je_id: dict) -> tuple[int, str] | None:
    """Wert des Knopfs „Bogen“ der Tabelle („<Teilnehmer-ID>:<Disziplin>“) -> (ID, Disziplin), nur
    für einen teilnehmenden Teilnehmer dieses Termins und eine seiner Disziplinen, sonst None."""
    tid_text, trenner, disziplin = (wert or "").partition(":")
    if not trenner or not (tid_text.isascii() and tid_text.isdigit()) or len(tid_text) > 12:
        return None
    t = teilnehmer_je_id.get(int(tid_text))
    if t is None or disziplin not in _disziplinen_von(t):
        return None
    return t["id"], disziplin


@app.route("/ergebnisse", methods=["GET", "POST"])
@_termin_erforderlich
def ergebnistabelle(conn):
    """GET zeigt die Ergebnistabelle (Filter per Adresse: lk, nr, q), POST speichert sie (siehe
    Abschnittskommentar oben für die Regeln)."""
    filter_ = _tabellen_filter()
    alle_lk = db.alle_leistungsklassen(conn)
    if filter_["lk"] not in alle_lk:
        filter_["lk"] = ""
    meldung = None
    meldung_warnung = False
    hinweis = None
    fehlermeldung = None
    fehler_je_id: dict[int, str] = {}
    konflikte: dict[int, _Konflikt] = {}
    formular = None
    ids: list[int] = []
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)

    if request.method == "POST":
        # Maßgeblich sind alle teilnehmenden Teilnehmer dieses Termins, nicht nur die sichtbaren:
        # eine abgeschickte ID, die es hier nicht (mehr) gibt, wird ignoriert.
        teilnehmer_je_id = {t["id"]: t for t in db.list_teilnehmer(conn, nur_teilnehmende=True)}
        abgeschickt = _zeilen_ids_aus_formular(request.form)
        ids = [tid for tid in abgeschickt if tid in teilnehmer_je_id]
        ignoriert = len(abgeschickt) - len(ids)
        plaene, fehler_je_id = _tabelle_pruefen(request.form, ids, teilnehmer_je_id, neue_po, mit_haken=True)
        nur_anzeigen = _nur_anzeigen_text()
        if fehler_je_id:
            # Der Text mit den Sprungmarken zu den Fehlerzeilen (W2) entsteht unten, wenn die Reihenfolge der
            # sichtbaren Zeilen feststeht.
            formular = request.form
        elif nur_anzeigen is not None:
            formular = request.form
            hinweis = nur_anzeigen
        else:
            seite, geschrieben = _dq_speichern(
                conn, _status_einheiten(plaene),
                url_for("ergebnistabelle", _anchor="meldung", **{k: v for k, v in filter_.items() if v}),
                lambda stand, freigabe: _tabelle_schreiben(conn, plaene, stand, freigabe, mit_haken=True),
                lambda stand, folgen: [text for tid in ids for text in _zeile_offene_texte(
                    conn, teilnehmer_je_id[tid], request.form, stand.get(tid) or {}, neue_po, mit_haken=True, folge=tid in folgen)],
                gesammelt=_gesammelt_speichern(plaene))
            if seite is not None:
                return seite
            gespeichert, konflikte = geschrieben
            if not konflikte and not ignoriert:
                # UX-Test Web 19.11.2026 (C3): „Bogen“ ist ein Absendeknopf dieses Formulars - erst
                # speichern, dann den Bogen öffnen (vorher gingen nicht gespeicherte Eingaben verloren).
                bogen = _bogen_ziel(request.form.get("bogen"), teilnehmer_je_id)
                if bogen is not None:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=bogen[0], disziplin=bogen[1],
                                            **{k: v for k, v in filter_.items() if v}))
                # UX-Test Web 25.12.2026: zurück an die letzte geänderte Zeile statt an den Anfang der Tabelle; ohne
                # Änderung behält der Browser den Anker #meldung des Formulars.
                letzte = [tid for tid in ids if tid in gespeichert][-1:]
                return redirect(url_for("ergebnistabelle", gespeichert=len(gespeichert),
                                        _anchor=f"zeile-{letzte[0]}" if letzte else None,
                                        **{k: v for k, v in filter_.items() if v}))
            # Funktionstest 12/2026 (B4): statt „Gespeichert: 0 Teilnehmer.“ - mit Konflikten wurde
            # durchaus etwas geändert, nur nicht gespeichert.
            if gespeichert:
                teile = [_gespeichert_text(len(gespeichert))]
            else:
                teile = ["Nichts gespeichert." if konflikte else "Keine Änderungen zu speichern."]
                meldung_warnung = bool(konflikte)  # W5: gelb statt grün, wenn wirklich nichts gespeichert wurde
            if ignoriert:
                teile.append(f"{_anzahl(ignoriert, 'Zeile', 'Zeilen')} gehören nicht (mehr) zu diesem Termin und wurden ignoriert.")
            meldung = " ".join(teile)
    else:
        try:
            anzahl = int(request.args.get("gespeichert", ""))
        except ValueError:
            anzahl = None
        if anzahl is not None and 0 <= anzahl <= 100000:
            meldung = (_gespeichert_text(anzahl) if anzahl else "Keine Änderungen zu speichern.") \
                + _letzter_start_hinweis()
        # Rückmeldung von /ergebnisse/boegen.pdf: nur feste Texte zu festen Codes, nie Text aus der Adresse.
        boegen_hinweis = _BOEGEN_PDF_HINWEISE.get(request.args.get("boegen", ""))
        if boegen_hinweis is not None:
            # „keine benutzten Bögen“ ist nur ein Hinweis (neutral), nur ein echter Fehler wird rot gezeigt.
            if request.args.get("boegen") == "keine":
                hinweis = boegen_hinweis
            else:
                fehlermeldung = boegen_hinweis
    meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    if formular is not None:  # nur wieder angezeigt: Offene Konflikte bleiben offen
        for tid in ids:
            konflikt = _zeile_wieder_offen(conn, teilnehmer_je_id[tid], formular, ergebnis_je_id.get(tid) or {}, neue_po,
                                           mit_haken=True)
            if konflikt.offen:
                konflikte[tid] = konflikt
    # UX-Test Web 19.11.2026 (B6): nur Admins sehen, welches Konto wann zuletzt eingetragen hat.
    aenderungen = db.aenderungen_lesen(conn) if session.get("ist_admin") else {}
    sichtbare = _tabellen_teilnehmer(conn, filter_)
    # Zeilen mit nicht gespeicherten Eingaben bleiben da, auch wenn der Start inzwischen nicht mehr zum Filter passt.
    schon_sichtbar = {t["id"] for t in sichtbare}
    sichtbare += [teilnehmer_je_id[tid] for tid in ids if (formular is not None or tid in konflikte)
                  and tid not in schon_sichtbar]
    zeilen = []
    for t in sichtbare:
        wieder = formular is not None and f"geladen_{t['id']}" in formular
        konflikt = konflikte.get(t["id"])
        zeilen.append(_tabellenzeile(
            t, ergebnis_je_id.get(t["id"]) or {}, request.form if konflikt or wieder else None,
            fehler=fehler_je_id.get(t["id"]), konflikt=konflikt and [
                *konflikt.texte, *filter(None, (_abbruch_ungueltig_text(konflikt, "Haken setzen und speichern"),))],
            offen=konflikt, wieder=wieder, neue_po=neue_po, mit_haken=True,
        ))
        zeilen[-1]["zuletzt"], zeilen[-1]["zuletzt_einzeln"] = _zuletzt_texte(aenderungen.get(t["id"]))
        # Der Knopf „Bogen“ je aktiver Disziplin ist seit UX-Test Web 19.11.2026 (C3) ein Absendeknopf
        # (siehe _bogen_ziel); der Filter hängt an der Adresse des Speicher-Formulars.
    if konflikte:  # wie bei Fehlern: Sprungmarken zu den gelben Zeilen
        weiter = Markup("")
        kopf = Markup("{}{}{}").format(
            _tabellen_konfliktmeldung(konflikte), " Der Bewertungsbogen wurde deshalb nicht geöffnet - bitte erst prüfen."
            if request.form.get("bogen") and formular is None else "", _sprungmarken(konflikte, sichtbare, "zeile"))
        if any(k.offen for k in konflikte.values()):
            weiter = Markup(
                '<p class="weiter">Deine nicht gespeicherten Eingaben stehen noch in den markierten Feldern. Haken „{}“ '
                'setzen und speichern ersetzt den aktuellen Stand; ohne Haken bleibt er. Eingaben verwerfen: '
                '<a href="{}">Tabelle neu öffnen</a>.</p>').format(
                    _HAKEN_TEXT, url_for("ergebnistabelle", **{k: v for k, v in filter_.items() if v}))
        fehlermeldung = kopf + weiter
    if fehler_je_id:
        fehlermeldung = _tabellen_fehlermeldung(fehler_je_id, sichtbare)
        if konflikte:
            fehlermeldung += Markup('<p class="weiter">{}</p>').format(kopf) + weiter
    if formular is not None and any(
            z["haken"] and not z["haken_gesetzt"] and f"{_HAKEN_FELD}{z['id']}" in request.form for z in zeilen):
        neu_setzen = f" Den Haken „{_HAKEN_TEXT}“ bitte neu setzen."
        if fehler_je_id:
            fehlermeldung += neu_setzen
        else:
            hinweis = f"{hinweis or ''}{neu_setzen}".strip()

    return render_template(
        "ergebnis_tabelle.html",
        veranstaltung=db.get_veranstaltung(conn),
        zeilen=zeilen,
        disziplinen=list(db.ALLE_DISZIPLINEN),
        filter=filter_,
        alle_lk=alle_lk,
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
        meldung=meldung,
        meldung_warnung=meldung_warnung,
        hinweis=hinweis,
        fehlermeldung=fehlermeldung,
        ist_konflikt=bool(konflikte) and not fehler_je_id,
        offene_zeilen=[z["id"] for z in zeilen if z["haken"]],
        speichern_url=url_for("ergebnistabelle", **{k: v for k, v in filter_.items() if v}),
        boegen_pdf_url=url_for("ergebnis_boegen_pdf", **{k: v for k, v in filter_.items() if v}),
    )


# --- Benutzte Bewertungsbögen als Sammel-PDF (/ergebnisse/boegen.pdf) --------------------
#
# Marco 18.11.2026: ein Knopf in der Ergebnistabelle lädt alle BENUTZTEN Bewertungsbögen (Papierlayout
# wie am Desktop, mit eingetragenen Punkten, Status und Notizen) als eine PDF. Benutzt heißt: der
# Teilnehmer hat mindestens einen Punktwert, Disqualifiziert/Abbruch oder eine Notiz. Der Filter der
# Tabelle (lk, nr, q) gilt unverändert; gedruckt wird der GESPEICHERTE Stand (nicht gespeicherte
# Eingaben der Tabelle fehlen). Reihenfolge nach Startnummer, ED 1 Blatt, Dreikampf 2 Seiten - außer ein
# teilweise bewerteter Dreikampf ohne Status: dann nur die Blätter der benutzten Disziplinen (UX-Test Web
# 19.11.2026, G1; pdf_export.erstelle_alle_bewertungsboegen_pdf, nur_benutzte_disziplinen).
# pdf_export (reportlab) wird erst beim Aufruf importiert, damit die Web-App auch ohne reportlab startet.

_BOEGEN_PDF_HINWEISE = {
    "keine": "Keine benutzten Bewertungsbögen: Für die gewählten Teilnehmer ist noch nichts eingetragen "
             "(weder Punkte noch Disqualifikation, Abbruch oder Notiz).",
    "fehler": "Die PDF konnte nicht erstellt werden. Bitte später noch einmal versuchen; "
              "bleibt der Fehler, bitte den Administrator informieren.",
}


def _bogen_benutzt(ergebnis: dict | None) -> bool:
    """Hat dieser Teilnehmer einen Eintrag, der einen Bogen lohnt: Punktwert, Disqualifiziert,
    Abbruch oder eine Notiz (Leerraum zählt nicht)?"""
    if not ergebnis:
        return False
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return True
    if any(ergebnis.get(spalte) is not None for spalten in db.DISZIPLIN_SPALTEN.values() for spalte in spalten):
        return True
    if any(ergebnis.get(spalte) is not None for spalte in db.SKIZZEN_SPALTEN):  # Skizze, B21
        return True
    return any(_notiz_text(ergebnis.get(spalte)) for spalte in db.NOTIZ_SPALTEN.values())


@app.route("/ergebnisse/boegen.pdf")
@_termin_erforderlich
def ergebnis_boegen_pdf(conn):
    """Sammel-PDF der benutzten Bewertungsbögen (siehe Abschnittskommentar oben). Ohne passende
    Teilnehmer und bei einem Fehler beim Erzeugen geht es mit einem festen Hinweis zurück zur
    Tabelle (kein 500, nichts Internes)."""
    filter_ = _tabellen_filter()
    if filter_["lk"] not in db.alle_leistungsklassen(conn):
        filter_["lk"] = ""  # wie die Tabelle: ein unbekannter Filterwert zeigt dort (und hier) alle
    zurueck = {k: v for k, v in filter_.items() if v}
    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    ids = {t["id"] for t in _tabellen_teilnehmer(conn, filter_) if _bogen_benutzt(ergebnis_je_id.get(t["id"]))}
    if not ids:
        return redirect(url_for("ergebnistabelle", boegen="keine", **zurueck))
    try:
        import pdf_export  # erst hier: braucht reportlab (siehe oben)
        puffer = io.BytesIO()
        # UX-Test Web 19.11.2026 (G1): beim Dreikampf nur die Blätter benutzter Disziplinen
        pdf_export.erstelle_alle_bewertungsboegen_pdf(conn, puffer, teilnehmer_ids=ids, nur_benutzte_disziplinen=True)
        daten = puffer.getvalue()
        veranstaltung = db.get_veranstaltung(conn) or {}
    except Exception:  # noqa: BLE001 - jeder Fehler (auch fehlendes reportlab) -> feste Meldung
        app.logger.exception("Sammel-PDF der Bewertungsbögen konnte nicht erstellt werden")
        return redirect(url_for("ergebnistabelle", boegen="fehler", **zurueck))
    name = secure_filename(f"Bewertungsboegen_{veranstaltung.get('verein') or ''}_{veranstaltung.get('datum') or ''}")
    name = (name.strip("._") or "Bewertungsboegen") + ".pdf"
    antwort = send_file(io.BytesIO(daten), mimetype="application/pdf", as_attachment=True, download_name=name)
    # send_file setzt selbst Cache-Control (no-cache); der globale Header greift nur per setdefault.
    antwort.headers["Cache-Control"] = "no-store"
    return antwort


# --- Online-Bewertungsbogen (/bewertungsbogen/<id>/<Disziplin>) -------------------------
#
# Marco 18.11.2026: ein ausfüllbarer Bogen je Disziplin, geöffnet über den Knopf „Bogen“ in der
# Ergebnistabelle (bei Dreikampf je Richter sein Blatt für seine Disziplin, bei ED nur die eigene).
# Layout wie der Papierbogen (pdf_export._bewertungsabschnitt), aber eine reine Formularseite
# ohne JavaScript (CSP script-src 'none'). Die Punkte landen in denselben Ergebnisspalten wie in
# der Tabelle; die Notiz zum Bogen (Position des Gegenstands, Besonderheiten) liegt je Disziplin
# in ergebnisse.notiz_* (db.NOTIZ_SPALTEN).
#
# Die Regeln der Tabelle gelten auch hier, weil der Bogen sie wiederverwendet: der Teilnehmer
# erscheint dafür als Einzeldisziplin-Teilnehmer der einen Disziplin (_bogen_sicht), und die Felder
# heißen wie in der Tabelle (suche_<Disziplin>_<id>, dq_<id>, abbruch_<id>, geladen_<id>) - so
# prüfen und schreiben _tabelle_pruefen/_tabelle_schreiben ausschließlich diese Disziplin, die
# anderen Disziplinen eines Dreikampf-Teilnehmers bleiben unangetastet. Dazu kommen die Notiz
# (Lost-Update-Schutz über geladen_notiz_<id>, bei Konflikt wird nichts überschrieben) und seit
# 19.11.2026 die Herkunft (?von=liste|teilnehmer, Rückweg über _bogen_ruecksprung). Seit 21.11.2026
# blättert „Speichern, nächster Start“ zur nächsten Startnummer derselben Disziplin
# (_naechster_start, _vorheriger_start_text, _letzter_start_hinweis).

_BOGEN_NOTIZ_FELD = "notiz_{}"
_BOGEN_NOTIZ_GELADEN = "geladen_notiz_{}"
# Skizze (B21, Marco 05.12.2026): Position des Gegenstands (3x3-Raster bzw. Behältnis-Nr.) und Kammer-Nr.
# als reine Formularfelder; geladen_skizze_<id> hält „Position,Kammer“ beim Laden (Lost-Update-Schutz).
_BOGEN_POSITION_FELD = "position_{}"
_BOGEN_KAMMER_FELD = "kammer_{}"
_BOGEN_SKIZZE_GELADEN = "geladen_skizze_{}"
#: Beschriftung der Felder des 3x3-Rasters (für Screenreader), zeilenweise von links oben.
_RASTER_BESCHRIFTUNG = (
    "oben links", "oben Mitte", "oben rechts",
    "Mitte links", "Mitte", "Mitte rechts",
    "unten links", "unten Mitte", "unten rechts",
)


def _bogen_sicht(teilnehmer: dict, disziplin: str) -> dict:
    """Der Teilnehmer, wie ihn die Tabellen-Hilfen für den Bogen sehen sollen: als Einzeldisziplin
    der einen Disziplin (so gibt _disziplinen_von nur sie zurück)."""
    return dict(teilnehmer, art="ED", disziplin=disziplin)


def _notiz_text(text: str | None) -> str:
    """Notiz in der Form, in der sie gespeichert und verglichen wird: einheitliche Zeilenenden
    (Browser schicken beim Absenden CRLF) und ohne Leerraum am Rand (wie db.setze_notiz)."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _bogen_zusammenfassung(teilnehmer: dict, ergebnis: dict, disziplin: str) -> dict:
    """Gespeicherter Stand für die Anzeige unter dem Bogen: Gesamtpunktzahl der Disziplin (nur,
    wenn Suche UND Anzeige da sind), Status und die Wertnote nach shs_core. Bei ED ist das die
    Wertnote der Prüfung, bei DK braucht sie alle drei Disziplinen. Bei Disqualifiziert/Abbruch
    gibt es keine Wertnote aus den Punkten (wie in db.berechne_auswertung). Vollständigkeit und
    Wertnote kommen aus db (disziplin_punkte, wertnote_aus_punkten) - eine Regel für alle."""
    gesamt = db.disziplin_punkte(ergebnis, disziplin)
    wertnote = None
    hinweis = None
    if not (ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")):
        wertnote = db.wertnote_aus_punkten(teilnehmer, ergebnis)
        if wertnote is None and teilnehmer["art"] != "ED":
            hinweis = ("Die Wertnote des Dreikampfs steht fest, sobald für alle drei Disziplinen "
                       "Suche und Anzeige eingetragen sind.")
    # Stand dieser Disziplin, nicht des ganzen Starts: nie „gespeichert“, solange hier etwas fehlt. Wie weit der
    # Dreikampf insgesamt ist, steht daneben (`fortschritt`). Disqualifikation und Abbruch gelten für die ganze Prüfung.
    fortschritt = None
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        status = schild = _tabellen_status_text(ergebnis)
    else:
        fehlend = sum(ergebnis.get(spalte) is None for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        status, schild = (("gespeichert", f"{disziplin} gespeichert"), ("1 Feld fehlt", f"{disziplin}: 1 Feld fehlt"),
                          ("offen", f"{disziplin} noch offen"))[fehlend]
        disziplinen = _disziplinen_von(teilnehmer)
        if len(disziplinen) > 1:
            fertig = sum(db.disziplin_punkte(ergebnis, d) is not None for d in disziplinen)
            fortschritt = f"{fertig} von {len(disziplinen)} Disziplinen"
    # W12 (UX-Test Web 12/2026): `dq` - die Gesamtpunktzahl steht da, wird aber nicht gewertet.
    return {"gesamt": gesamt, "status": status, "schild": schild, "fortschritt": fortschritt, "wertnote": wertnote,
            "wertnote_hinweis": hinweis, "teilbewertung": None, "dq": bool(ergebnis.get("disqualifiziert"))}


def _weitere_dq_starts(conn, teilnehmer_id: int, disziplin: str) -> list[Markup]:
    """W13 (UX-Test Web 12/2026, Marco: beim Anzeigen ermitteln, kein neues Feld): die weiteren teilnehmenden
    Starts, für die die Disqualifikation dieses Starts auch gilt (db.gemeinsam_disqualifiziert), als Links zu
    ihrem Bogen. Welcher Start sie ausgelöst hat, ist nicht gespeichert - der Hinweis steht bei allen."""
    starts = (db.get_teilnehmer(conn, tid) for tid in db.gemeinsam_disqualifiziert(conn, teilnehmer_id))
    return [_start_verweis(t, disziplin) for t in starts if t is not None and not t.get("keine_teilnahme")]


def _bogen_gespeichert_text(teilnehmer: dict, ergebnis: dict, disziplin: str) -> str:
    """W17/W21 (UX-Test Web 12/2026): Bestätigung nach „Nur speichern“ mit Start-Nr., Gesamtpunktzahl
    und Status - am Tablet stehen beide sonst erst ganz unten."""
    nummer = f"Start-Nr. {teilnehmer['startnummer']}, " if teilnehmer.get("startnummer") else ""
    zusammenfassung = _bogen_zusammenfassung(teilnehmer, ergebnis, disziplin)
    teile = []
    if zusammenfassung["gesamt"] is not None:
        nicht_gewertet = " (wird nicht gewertet)" if zusammenfassung["dq"] else ""
        teile.append(f"Gesamtpunktzahl {disziplin}: {zusammenfassung['gesamt']}{nicht_gewertet}")
    teile.append(f"Status: {zusammenfassung['status']}")
    return f"Gespeichert: {nummer}{teilnehmer['nachname']}, {teilnehmer['vorname']}. {', '.join(teile)}."


def _dk_teilbewertung(conn, teilnehmer: dict, ergebnis: dict, neue_po: bool) -> dict | None:
    """Funktionstest 12/2026 (B5): Teilbewertung eines Dreikampfs nach einem Abbruch für die
    Zusammenfassung des Bogens, wie im PDF-Bogen (pdf_export, Zeile „Pkt. Trümmer … GESAMT“). Die
    Summe kommt aus db.berechne_auswertung (eine Regel: ob es eine Teilbewertung gibt und was zählt);
    je Disziplin nach der neuen PO die eingetragenen Teilpunkte („–“ ohne Eintrag), nach der alten PO
    nur vollständige Disziplinen. None ohne Teilbewertung (kein DK, kein Abbruch, disqualifiziert,
    alte PO ohne Grund)."""
    if teilnehmer["art"] != "DK" or not ergebnis.get("abbruch") or ergebnis.get("disqualifiziert"):
        return None
    fertig, _ausstehend = db.berechne_auswertung(conn)
    eintrag = next((e for e in fertig if e.id == str(teilnehmer["id"])), None)
    if eintrag is None or not eintrag.wertnote.teilbewertung:
        return None
    je_disziplin = []
    for disziplin in db.ALLE_DISZIPLINEN:
        werte = tuple(ergebnis.get(spalte) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        if neue_po:
            text = "–" if werte == (None, None) else str(sum(w or 0 for w in werte))
        else:
            text = "–" if None in werte else str(sum(werte))
        je_disziplin.append((disziplin, text))
    return {"je_disziplin": je_disziplin, "gesamt": eintrag.wertnote.punkte}


def _bogen_notiz_schreiben(conn, teilnehmer_id: int, disziplin: str, neu: str, geladen_roh: str | None,
                           ergebnis: dict) -> tuple[bool, str | None]:
    """Speichert die Notiz, wenn sie verändert wurde und niemand sie inzwischen anders geändert
    hat (gleiche Regel wie _einheit_entscheiden). Liefert (geschrieben, Konflikttext)."""
    aktuell = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
    geladen = None if geladen_roh is None else _notiz_text(geladen_roh)
    entscheidung = _wert_entscheiden(neu, geladen, aktuell)
    if entscheidung == _SCHREIBEN:
        try:
            db.setze_notiz(conn, teilnehmer_id, disziplin, neu)
        except ValueError as fehler:
            return False, f"Die Notiz wurde nicht gespeichert: {fehler}"
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        return True, None
    if entscheidung == _KONFLIKT:
        return False, (f"Die Notiz wurde inzwischen von jemand anderem geändert (aktuell: {_notiz_kurz(aktuell)}) - deine Notiz wurde "
                       "nicht gespeichert." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return False, None


def _notiz_kurz(notiz: str) -> str:
    einzeilig = " ".join(notiz.split())
    return "leer" if not notiz else f"„{einzeilig if len(einzeilig) <= 60 else einzeilig[:60].rstrip() + ' …'}“"


def _skizze_beschreiben(disziplin: str, werte: tuple) -> str:
    """(Position, Kammer) als Text für Meldungen, z. B. „Feld 9, unten rechts“ oder „Behältnis 3, Kammer 2“."""
    position, kammer = werte
    if disziplin != "Behältnisstrecke":
        return "keine Angabe" if position is None else f"Feld {position}, {_RASTER_BESCHRIFTUNG[position - 1]}"
    teile = [f"{was} {wert}" for was, wert in (("Behältnis", position), ("Kammer", kammer)) if wert is not None]
    return ", ".join(teile) or "keine Angabe"


def _skizze_gespeichert(ergebnis: dict, disziplin: str) -> tuple:
    """Gespeicherte Skizzen-Angabe der Disziplin als (Position, Kammer) (Kammer None außer Behältnis)."""
    werte = tuple(ergebnis.get(s) for s in db.skizzen_spalten(disziplin))
    return werte + (None,) * (2 - len(werte))


def _skizze_text_fuer_formular(werte: tuple) -> str:
    """(Position, Kammer) als Text des versteckten Feldes geladen_skizze_<id>, z. B. „3,“."""
    return ",".join("" if w is None else str(w) for w in werte)


def _skizze_geladen(roh: str | None, disziplin: str, stufe) -> tuple | None:
    """Liest geladen_skizze_<id> bzw. gezeigt_skizze_<id>; fehlt das Feld, None (= Stand unbekannt), ist es kaputt,
    _PAAR_PASST_NIE (= jede Eingabe ist ein Konflikt)."""
    if roh is None:
        return None
    try:
        return db.pruefe_skizze(disziplin, stufe, *roh.split(",")) if roh.count(",") == 1 else _PAAR_PASST_NIE
    except ValueError:
        return _PAAR_PASST_NIE


def _bogen_skizze_schreiben(conn, teilnehmer_id: int, disziplin: str, neu: tuple, geladen: tuple | None,
                            ergebnis: dict) -> tuple[bool, str | None]:
    """Speichert die Skizzen-Angabe wie _bogen_notiz_schreiben (gleiche Lost-Update-Regel)."""
    entscheidung = _wert_entscheiden(neu, geladen, _skizze_gespeichert(ergebnis, disziplin))
    if entscheidung == _SCHREIBEN:
        try:
            db.setze_skizze(conn, teilnehmer_id, disziplin, *neu)
        except ValueError as fehler:
            return False, (f"Die Position des Gegenstands ({_skizze_beschreiben(disziplin, neu)}) wurde nicht "
                           f"gespeichert: {fehler}")
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        return True, None
    if entscheidung == _KONFLIKT:
        jetzt = _skizze_beschreiben(disziplin, _skizze_gespeichert(ergebnis, disziplin))
        return False, (f"Die Position des Gegenstands wurde inzwischen von jemand anderem geändert (aktuell: {jetzt}) - deine "
                       f"Angabe ({_skizze_beschreiben(disziplin, neu)}) wurde nicht gespeichert." + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return False, None


_BOGEN_HERKUNFT_TEXT = {"liste": "zur Teilnehmerliste", "teilnehmer": "zur Seite des Teilnehmers"}


def _bogen_ruecksprung(von: str | None, teilnehmer_id: int, filter_: dict,
                       geschrieben: bool | None = None, letzter: bool = False) -> str:
    """Ziel von „Speichern und zurück …“ (mit `geschrieben` für die Bestätigung dort) bzw. von
    „Abbrechen / Zurück“ (geschrieben None): Teilnehmerliste, Seite des Teilnehmers oder die Zeile
    in der Tabelle (nur dort mit den Tabellenfiltern). `letzter` hängt ?letzter=1 an: „Speichern,
    nächster Start“ beim letzten Start der Disziplin (Hinweis dort, _letzter_start_hinweis)."""
    zusatz = {"letzter": 1} if letzter else {}
    if von == "liste":
        if geschrieben is None:
            return url_for("teilnehmerliste")
        return url_for("teilnehmerliste", gespeichert=teilnehmer_id, aenderung=int(geschrieben), **zusatz)
    bestaetigung = {} if geschrieben is None else {"gespeichert": int(geschrieben), **zusatz}
    if von == "teilnehmer":
        return url_for("ergebnis_erfassen", teilnehmer_id=teilnehmer_id, **bestaetigung)
    return url_for("ergebnistabelle", _anchor=f"zeile-{teilnehmer_id}", **bestaetigung, **filter_)


def _starts_der_disziplin(conn, disziplin: str, filter_: dict) -> list[dict]:
    """Teilnehmende Starts mit dieser Disziplin in der Reihenfolge der Tabelle, innerhalb ihres Filters."""
    tabellen_filter = {schluessel: filter_.get(schluessel, "") for schluessel in ("lk", "nr", "q")}
    return [t for t in _tabellen_teilnehmer(conn, tabellen_filter) if disziplin in _disziplinen_von(t)]


def _naechste_disziplin(ergebnis: dict, disziplin: str, andere: list[str]) -> str | None:
    """Disziplin für den zweiten Knopf in der festen Leiste („Speichern, weiter mit …“): beim Dreikampf die nächste
    noch nicht vollständige nach `disziplin`, nach der letzten wieder von vorn. None, wenn keine fehlt oder der Start
    disqualifiziert bzw. abgebrochen ist; die Knöpfe unter der Leiste gibt es trotzdem."""
    if ergebnis.get("disqualifiziert") or ergebnis.get("abbruch"):
        return None
    position = db.ALLE_DISZIPLINEN.index(disziplin)
    reihe = [*db.ALLE_DISZIPLINEN[position + 1:], *db.ALLE_DISZIPLINEN[:position]]
    return next((d for d in reihe if d in andere and db.disziplin_punkte(ergebnis, d) is None), None)


def _naechster_start(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> int | None:
    """ID des nächsten Starts derselben Disziplin für „Speichern, nächster Start“ (Marco
    21.11.2026): der nächste teilnehmende Teilnehmer in der Reihenfolge der Tabelle (nach
    Startnummer, ohne Startnummer am Ende), der diese Disziplin hat - bewertet oder nicht. Kam der
    Bogen aus einer gefilterten Tabelle (lk, nr, q in `filter_`), wird innerhalb dieses Filters
    geblättert (Marco 21.11.2026: „was der Richter gerade sieht“). None nach dem letzten."""
    reihe = [t["id"] for t in _starts_der_disziplin(conn, disziplin, filter_)]
    if teilnehmer_id not in reihe:
        return None
    position = reihe.index(teilnehmer_id)
    return reihe[position + 1] if position + 1 < len(reihe) else None


def _naechster_teilnehmer(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> dict | None:
    """Teilnehmer des nächsten Starts (für den Hinweis unter dem Hauptknopf), None beim letzten."""
    naechster = _naechster_start(conn, teilnehmer_id, disziplin, filter_)
    return db.get_teilnehmer(conn, naechster) if naechster is not None else None


def _naechster_zusatz(conn, naechster: dict | None, disziplin: str) -> str | None:
    """W8 (UX-Test Web 12/2026): Kennzeichnung hinter „Danach: …“, wenn der nächste Start schon erledigt ist -
    „disqualifiziert“, „Abbruch“ oder „Trümmerfeld schon eingetragen“ (Suche und Anzeige dieser Disziplin; der
    Dreikampf kann trotzdem erst teilweise bewertet sein)."""
    if naechster is None:
        return None
    ergebnis = db.get_ergebnis(conn, naechster["id"]) or {}
    if ergebnis.get("disqualifiziert"):
        return "disqualifiziert"
    if ergebnis.get("abbruch"):
        return "Abbruch"
    if db.disziplin_punkte(ergebnis, disziplin) is not None:
        return f"{disziplin} schon eingetragen"
    return None


#: Sitzung: Text zu den noch offenen Starts vor dem letzten, für die Seite nach der Weiterleitung.
_OFFENE_DAVOR_SCHLUESSEL = "offene_davor"
_OFFENE_DAVOR_MAX = 10


def _offene_davor_merken(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> None:
    """Merkt beim Speichern des letzten Starts der Disziplin, welche davor in ihr noch keine vollständigen Punkte
    haben (disqualifizierte und abgebrochene sind erledigt). Nur Startnummern, keine Namen in der Sitzung."""
    session.pop(_OFFENE_DAVOR_SCHLUESSEL, None)
    ergebnisse = db.ergebnisse_je_teilnehmer(conn)
    offene = []
    for t in _starts_der_disziplin(conn, disziplin, filter_):
        if t["id"] == teilnehmer_id:
            break
        ergebnis = ergebnisse.get(t["id"]) or {}
        if not (ergebnis.get("disqualifiziert") or ergebnis.get("abbruch")
                or db.disziplin_punkte(ergebnis, disziplin) is not None):
            offene.append(f"Start-Nr. {t['startnummer']}" if t["startnummer"] else "ohne Nummer")
    if offene:
        nummern = ", ".join(offene[:_OFFENE_DAVOR_MAX]).replace(", Start-Nr. ", ", ") + (" …" if len(offene) > _OFFENE_DAVOR_MAX else "")
        session[_OFFENE_DAVOR_SCHLUESSEL] = {
            "termin": session.get("schema_name"),
            "text": f" Davor {'ist' if len(offene) == 1 else 'sind'} noch {_anzahl(len(offene), 'Start', 'Starts')} "
                    f"offen ({nummern})."}


def _letzter_start_hinweis() -> str:
    """Zusatz zur Bestätigung, wenn „Speichern, nächster Start“ beim letzten Start der Disziplin
    zurückgeführt hat (?letzter=1); sonst leer. Sind davor noch Starts offen, steht das dabei (_offene_davor_merken)."""
    if request.args.get("letzter") != "1":
        return ""
    gemerkt = session.pop(_OFFENE_DAVOR_SCHLUESSEL, None) or {}
    offene = gemerkt.get("text", "") if gemerkt.get("termin") == session.get("schema_name") else ""
    return f" Das war der letzte Start in dieser Disziplin.{offene}"


def _vorheriger_start_text(conn) -> str | None:
    """Bestätigung auf dem Bogen nach „Speichern, nächster Start“ (?vorher=<id>&gespeichert=0|1):
    nennt, wer gerade gespeichert wurde - der Bogen zeigt ja schon den nächsten Start. Ungültige
    Werte zeigen nichts Eigenes."""
    wert = request.args.get("vorher", "")
    if not (wert.isascii() and wert.isdigit()) or len(wert) > 9:
        return None
    vorher = db.get_teilnehmer(conn, int(wert))
    if vorher is None or vorher.get("keine_teilnahme"):
        return None
    nummer = f"Start-Nr. {vorher['startnummer']}, " if vorher.get("startnummer") else ""
    name = f"{nummer}{vorher['nachname']}, {vorher['vorname']}"
    if request.args.get("gespeichert") == "0":
        return f"Keine Änderungen zu speichern ({name}). Weiter mit dem nächsten Start."
    return f"Gespeichert: {name}. Weiter mit dem nächsten Start."


@app.route("/bewertungsbogen/<int:teilnehmer_id>/<disziplin>", methods=["GET", "POST"])
@_termin_erforderlich
def bewertungsbogen(conn, teilnehmer_id, disziplin):
    """GET zeigt den Bogen einer Disziplin (vorbelegt mit dem gespeicherten Stand), POST speichert
    (siehe Abschnittskommentar oben). 404 für unbekannte oder nicht teilnehmende Teilnehmer und
    für eine Disziplin, die nicht zur Prüfung des Teilnehmers gehört. Knöpfe (Feld `weiter`):
    - „Speichern, nächster Start“ (naechster, Hauptknopf seit 21.11.2026) öffnet den Bogen derselben
      Disziplin für die nächste Startnummer (_naechster_start, bei gefilterter Tabelle innerhalb des
      Filters) mit ?vorher=<id>; nach dem letzten wie „Speichern und zurück …“, mit ?letzter=1;
    - „Nur speichern“ (bogen) bleibt auf dem Bogen (und zeigt Gesamtpunktzahl und Wertnote);
    - „Speichern und zurück …“ (tabelle) geht dorthin, woher der Bogen geöffnet wurde: mit
      ?von=liste zur Teilnehmerliste, mit ?von=teilnehmer zur Seite je Teilnehmer, sonst zur Zeile in
      der Tabelle; dann hängt der Filter der Tabelle (lk, nr, q) an der Adresse (auf den beiden
      anderen Wegen nicht).
    Bei Fehler oder Konflikt bleibt der Bogen stehen, egal welcher Knopf."""
    teilnehmer = db.get_teilnehmer(conn, teilnehmer_id)
    if teilnehmer is None or teilnehmer.get("keine_teilnahme") or disziplin not in _disziplinen_von(teilnehmer):
        abort(404)
    sicht = _bogen_sicht(teilnehmer, disziplin)
    filter_ = {k: v for k, v in _tabellen_filter().items() if v}
    # UX-Test Web 19.11.2026 (aus U1): Herkunft des Bogens (?von=liste bzw. ?von=teilnehmer), damit
    # „zurück“ dorthin führt statt immer in die Tabelle. Nur feste Werte, sonst die Tabelle.
    von = request.args.get("von") if request.args.get("von") in _BOGEN_HERKUNFT_TEXT else None
    if von:
        filter_ = {"von": von}  # die Tabellenfilter gelten auf diesen Wegen nicht
    notiz_feld = _BOGEN_NOTIZ_FELD.format(teilnehmer_id)
    notiz_geladen_feld = _BOGEN_NOTIZ_GELADEN.format(teilnehmer_id)
    position_feld = _BOGEN_POSITION_FELD.format(teilnehmer_id)
    kammer_feld = _BOGEN_KAMMER_FELD.format(teilnehmer_id)
    skizze_geladen_feld = _BOGEN_SKIZZE_GELADEN.format(teilnehmer_id)

    fehler = None
    konflikt = None
    fehlerfeld = None  # betroffenes Feld außerhalb der Tabellen-Hilfen: „notiz“ oder „position“
    formular = None
    meldung = None
    offen: dict[str, tuple] | None = None  # nicht gespeicherte Punkte und Status nach einem Konflikt, siehe _Konflikt
    notiz_offen: str | None = None  # ebenso Notiz und Skizze: der in der Meldung genannte Stand
    skizze_offen: tuple | None = None
    offen_geblieben: _Konflikt | None = None
    erlaeuterungen: list[str] = []
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    # W8 (UX-Test Web 12/2026): die anderen Disziplinen desselben Dreikampf-Starts.
    andere_disziplinen = [d for d in _disziplinen_von(teilnehmer) if d != disziplin]
    if request.method == "POST":
        form = request.form
        plaene, fehler_je_id = _tabelle_pruefen(form, [teilnehmer_id], {teilnehmer_id: sicht}, neue_po, mit_haken=False)
        fehler = fehler_je_id.get(teilnehmer_id)
        nur_anzeigen = _nur_anzeigen_text()
        notiz_neu = _notiz_text(form.get(notiz_feld)) if notiz_feld in form else None
        if fehler is None and notiz_neu is not None and len(notiz_neu) > db.NOTIZ_MAX:
            fehler = f"Die Notiz ist zu lang: höchstens {db.NOTIZ_MAX} Zeichen sind möglich."
            fehlerfeld = "notiz"
        # Skizze (B21): nur, wenn das Formular die Felder schickt; Server-seitig geprüft (Bereich je LK).
        skizze_neu = None
        # Nur wenn ALLE Felder der Skizze ankommen (Behältnis: Position und Kammer); ein unvollständiges
        # Formular lässt die gespeicherte Angabe unangetastet, statt einen fehlenden Teil zu löschen.
        skizze_felder = [position_feld] + ([kammer_feld] if disziplin == "Behältnisstrecke" else [])
        if all(f in form for f in skizze_felder):
            try:
                skizze_neu = db.pruefe_skizze(disziplin, teilnehmer["stufe"], form.get(position_feld),
                                              form.get(kammer_feld) if disziplin == "Behältnisstrecke" else None)
            except ValueError as skizzen_fehler:
                if fehler is None:
                    fehler, fehlerfeld = f"Position des Gegenstands: {skizzen_fehler}", "position"
        # Notiz und Skizze: Vergleichsstand ist der neben einer offenen Eingabe gezeigte, sonst der geladene.
        notiz_gezeigt = _feld_roh(form, f"{_GEZEIGT_FELD}notiz_{teilnehmer_id}")
        notiz_vergleich = form.get(notiz_geladen_feld) if notiz_gezeigt is None else notiz_gezeigt
        skizze_gezeigt = _skizze_geladen(_feld_roh(form, f"{_GEZEIGT_FELD}skizze_{teilnehmer_id}"), disziplin, teilnehmer["stufe"])
        skizze_vergleich = skizze_gezeigt or _skizze_geladen(form.get(skizze_geladen_feld), disziplin, teilnehmer["stufe"])

        def wieder_offen(ergebnis: dict, auch_neue: bool = False) -> tuple[_Konflikt, str | None, tuple | None]:
            """Offene Eingaben des wieder angezeigten Bogens; dazu der Stand von Notiz und Skizze, wenn sie offen sind."""
            konflikt = _zeile_wieder_offen(conn, sicht, form, ergebnis, neue_po, mit_haken=False)
            texte, notiz_stand, skizze_stand = list(konflikt.texte), None, None
            aktuell = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
            if notiz_neu is not None and notiz_vergleich is not None and _bleibt_offen(
                    notiz_neu, _notiz_text(notiz_vergleich), notiz_gezeigt is not None, aktuell, auch_neue):
                notiz_stand = aktuell
                texte.append(f"Deine Notiz ist nicht gespeichert (aktuell: {_notiz_kurz(aktuell)})."
                             + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
            aktuell = _skizze_gespeichert(ergebnis, disziplin)
            if skizze_neu is not None and _bleibt_offen(
                    skizze_neu, skizze_vergleich, skizze_gezeigt is not None, aktuell, auch_neue):
                skizze_stand = aktuell
                texte.append(f"Position des Gegenstands: Deine Angabe ({_skizze_beschreiben(disziplin, skizze_neu)}) ist nicht "
                             f"gespeichert (aktuell: {_skizze_beschreiben(disziplin, aktuell)})."
                             + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
            return konflikt._replace(texte=texte), notiz_stand, skizze_stand

        def offene_texte(stand: dict[int, dict], _folgen: Collection[int]) -> list[str]:
            ergebnis = stand.get(teilnehmer_id) or {}
            _, notiz_stand, skizze_stand = wieder_offen(ergebnis, auch_neue=True)
            weitere = {"Notiz": (notiz_stand and _notiz_kurz(notiz_stand), notiz_stand == _notiz_text(notiz_vergleich)),
                       "Position des Gegenstands": (skizze_stand and _skizze_beschreiben(disziplin, skizze_stand),
                                                    skizze_stand == skizze_vergleich)}
            if notiz_stand == "":
                weitere["Notiz"] = (_notiz_kurz(""), weitere["Notiz"][1])
            weitere = {name: wert for name, wert in weitere.items() if wert[0]}
            return _zeile_offene_texte(conn, sicht, form, ergebnis, neue_po, mit_haken=False) + _offene_fuer_rueckfrage(
                teilnehmer, _Konflikt([], {name: text for name, (text, _) in weitere.items()}),
                [name for name, (_, ersetzt) in weitere.items() if ersetzt], "bleibt, deine Eingabe wird nicht gespeichert")

        offen_geblieben = _Konflikt([], {})
        if fehler is not None or nur_anzeigen is not None:
            formular = form  # nichts gespeichert, alle Eingaben bleiben stehen
            offen_geblieben, notiz_offen, skizze_offen = wieder_offen(db.get_ergebnis(conn, teilnehmer_id) or {})
            konflikt_texte = ([] if fehler is not None else [nur_anzeigen]) + offen_geblieben.texte
        else:
            seite, tabelle_geschrieben = _dq_speichern(
                conn, _status_einheiten(plaene),
                url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin, **filter_),
                lambda stand, freigabe: _tabelle_schreiben(conn, plaene, stand, freigabe, mit_haken=False),
                offene_texte)
            if seite is not None:
                return seite
            gespeichert, konflikte = tabelle_geschrieben
            offen_geblieben = konflikte.get(teilnehmer_id) or _Konflikt([], {})
            konflikt_texte = list(offen_geblieben.texte)
            geschrieben = teilnehmer_id in gespeichert
            if notiz_neu is not None:
                stand = db.get_ergebnis(conn, teilnehmer_id) or {}
                notiz_geschrieben, notiz_konflikt = _bogen_notiz_schreiben(
                    conn, teilnehmer_id, disziplin, notiz_neu, notiz_vergleich, stand)
                geschrieben = geschrieben or notiz_geschrieben
                if notiz_konflikt:
                    konflikt_texte.append(notiz_konflikt)
                    notiz_offen = _notiz_text(stand.get(db.NOTIZ_SPALTEN[disziplin]))
            if skizze_neu is not None:
                stand = db.get_ergebnis(conn, teilnehmer_id) or {}
                skizze_geschrieben, skizze_konflikt = _bogen_skizze_schreiben(
                    conn, teilnehmer_id, disziplin, skizze_neu, skizze_vergleich, stand)
                geschrieben = geschrieben or skizze_geschrieben
                if skizze_konflikt:
                    konflikt_texte.append(skizze_konflikt)
                    skizze_offen = _skizze_gespeichert(stand, disziplin)
            if not konflikt_texte:
                if form.get("weiter") == "tabelle":  # „Speichern und zurück …“
                    return redirect(_bogen_ruecksprung(von, teilnehmer_id, filter_, geschrieben))
                if form.get("weiter") == "naechster":  # „Speichern, nächster Start“ (Marco 21.11.2026)
                    naechster = _naechster_start(conn, teilnehmer_id, disziplin, filter_)
                    if naechster is None:  # letzter Start: zurück, woher der Bogen kam
                        _offene_davor_merken(conn, teilnehmer_id, disziplin, filter_)
                        return redirect(_bogen_ruecksprung(von, teilnehmer_id, filter_, geschrieben, letzter=True))
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=naechster, disziplin=disziplin,
                                            vorher=teilnehmer_id, gespeichert=int(geschrieben), **filter_))
                ziel = (form.get("weiter") or "").removeprefix("disziplin:")
                if (form.get("weiter") or "").startswith("disziplin:") and ziel in andere_disziplinen:
                    # W8: „Speichern, weiter mit <Disziplin>“ - erst speichern (wie „Bogen“ in der Tabelle, C3).
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=ziel,
                                            gespeichert=int(geschrieben), aus=disziplin, **filter_))
                return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin,
                                        gespeichert=int(geschrieben), **filter_))
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
        # Wie auf der Einzelseite: Nicht gespeicherte Eingaben bleiben stehen; nach dem Speichern zeigt alles andere den
        # aktuellen Stand.
        konflikt, offen = konflikt_texte or None, offen_geblieben.offen
        erlaeuterungen = _konflikt_erlaeuterungen(
            offen_geblieben._replace(offen={**offen, **{name: stand for name, stand in (
                ("notiz", notiz_offen), ("skizze", skizze_offen)) if stand is not None}}),
            _BOGEN_HERKUNFT_TEXT.get(von, "zur Tabelle"))
    else:
        gespeichert_arg = request.args.get("gespeichert")
        aus = request.args.get("aus")
        if gespeichert_arg in ("0", "1"):
            meldung = _vorheriger_start_text(conn)
            if meldung is None and aus in andere_disziplinen:  # W8: aus einer anderen Disziplin gewechselt
                meldung = (f"Gespeichert: {aus}." if gespeichert_arg == "1"
                           else f"Keine Änderungen zu speichern ({aus}).")
            elif meldung is None:
                meldung = (_bogen_gespeichert_text(teilnehmer, db.get_ergebnis(conn, teilnehmer_id) or {}, disziplin)
                           if gespeichert_arg == "1" else "Keine Änderungen zu speichern.")
    meldung = _mit_auch_dq_hinweis(conn, meldung)

    ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
    zeile = _tabellenzeile(sicht, ergebnis, request.form if request.method == "POST" else None, fehler=fehler,
                           konflikt=konflikt, offen=offen_geblieben, wieder=formular is not None, neue_po=neue_po)
    gespeicherte_notiz = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
    notiz_im_formular, skizze_im_formular = notiz_offen, skizze_offen  # Inhalt der Felder gezeigt_*
    if formular is not None and notiz_feld in formular:  # nach der Anmeldung fehlt eine unveränderte Notiz (_eingaben_lesen)
        notiz = (formular.get(notiz_feld) or "")
        if notiz_offen is None and _einst_offen(notiz_neu, notiz_gezeigt and _notiz_text(notiz_gezeigt)):
            notiz_im_formular = _NOTIZ_PASST_NIE
        notiz_geladen = _feld_roh(formular, notiz_geladen_feld) if notiz_im_formular is not None else notiz_vergleich
    else:
        notiz = notiz_geladen = gespeicherte_notiz
        if notiz_offen is not None:
            notiz, notiz_geladen = notiz_neu, _feld_roh(form, notiz_geladen_feld)
    # Skizze (B21): bei einem Fehler bleiben die Eingaben stehen, sonst der gespeicherte Stand.
    skizze_gespeichert = _skizze_gespeichert(ergebnis, disziplin)
    if formular is not None and skizze_geladen_feld in formular:
        skizze_wahl = (formular.get(position_feld) or "", formular.get(kammer_feld) or "")
        if skizze_offen is None and skizze_neu is not None and _einst_offen(skizze_neu, skizze_gezeigt):
            skizze_im_formular = _PAAR_PASST_NIE
        skizze_geladen = (_feld_roh(formular, skizze_geladen_feld) or "" if skizze_im_formular is not None or skizze_vergleich is None
                          else _skizze_text_fuer_formular(skizze_vergleich))
    else:
        skizze_wahl = tuple("" if w is None else str(w) for w in skizze_gespeichert)
        skizze_geladen = _skizze_text_fuer_formular(skizze_gespeichert)
        if skizze_offen is not None:
            skizze_wahl = (form.get(position_feld) or "", form.get(kammer_feld) or "")
            skizze_geladen = _feld_roh(form, skizze_geladen_feld) or ""
    hoechst_position, hoechst_kammer = db.skizze_hoechstwerte(disziplin, teilnehmer["stufe"])
    naechster = _naechster_teilnehmer(conn, teilnehmer_id, disziplin, filter_)

    return render_template(
        "bewertungsbogen.html",
        veranstaltung=db.get_veranstaltung(conn),
        teilnehmer=teilnehmer,
        label=db.leistungsklasse_label(teilnehmer),
        disziplin=disziplin,
        gegenstand=db.gegenstand_fuer_disziplin(teilnehmer, disziplin),
        zeile=zeile,
        punkte=next(p for p in zeile["punkte"] if p["disziplin"] == disziplin),
        notiz=notiz,
        notiz_geladen=notiz_geladen,
        notiz_max=db.NOTIZ_MAX,
        erlaeuterungen=erlaeuterungen,
        offen=offen or {},
        notiz_offen=notiz_offen,
        skizze_offen=None if skizze_offen is None else _skizze_beschreiben(disziplin, skizze_offen),
        notiz_gezeigt=notiz_im_formular,
        skizze_gezeigt=None if skizze_im_formular is None else _skizze_text_fuer_formular(skizze_im_formular),
        fehlerfeld=fehlerfeld or zeile["fehlerfeld"],
        # Das PDF enthält nur benutzte Bögen und lässt sich über die Start-Nr. auf diesen Start eingrenzen.
        pdf_url=(url_for("ergebnis_boegen_pdf", nr=teilnehmer["startnummer"])
                 if teilnehmer.get("startnummer") and _bogen_benutzt(ergebnis) else None),
        # PO6: die Aufzählungspunkte der neuen PO einzeln, Wortlaut und Reihenfolge unverändert
        verleitungen=(db.verleitungen(neue_po).get((disziplin, teilnehmer["stufe"])) or "").split(" • "),
        skizze_position=skizze_wahl[0],
        skizze_kammer=skizze_wahl[1],
        skizze_geladen=skizze_geladen,
        positionen=range(1, hoechst_position + 1),
        kammern=range(1, hoechst_kammer + 1) if hoechst_kammer else None,
        raster_beschriftung=_RASTER_BESCHRIFTUNG,
        zusammenfassung=dict(_bogen_zusammenfassung(teilnehmer, ergebnis, disziplin),
                             teilbewertung=_dk_teilbewertung(conn, teilnehmer, ergebnis, neue_po)),
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
        meldung=meldung,
        speichern_url=url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=disziplin, **filter_),
        # Wer nach „Speichern, nächster Start“ kommt (Persona Heinz, 21.11.2026); None beim letzten.
        naechster=naechster,
        naechster_zusatz=_naechster_zusatz(conn, naechster, disziplin),
        andere_disziplinen=andere_disziplinen,
        naechste_disziplin=_naechste_disziplin(ergebnis, disziplin, andere_disziplinen),
        weitere_dq=_weitere_dq_starts(conn, teilnehmer_id, disziplin),
        tabelle_url=_bogen_ruecksprung(von, teilnehmer_id, filter_),
        zurueck_ziel=_BOGEN_HERKUNFT_TEXT.get(von, "zur Tabelle"),
    )


# --- API für den Desktop (/api/, nur Administratoren) -----------------------------------
#
# Das Desktop-Programm meldet sich mit dem Web-Administrator-Konto an, veröffentlicht
# Termine und holt die Web-Ergebnisse zurück - ohne Browser, ohne DSN auf dem eigenen
# Rechner. Der Vertrag (Schlüssel, Statuscodes) steht in den Docstrings der Routen und in
# Architektur.md, Abschnitt "API für den Desktop".
#
# Anmeldung: POST /api/login liefert ein signiertes Token (itsdangerous, Schlüssel =
# app.secret_key, eigenes Salz, 8 Stunden). Jede weitere Anfrage trägt es im Header
# "Authorization: Bearer <Token>"; es wird bei JEDER Anfrage gegen die Datenbank geprüft
# (Konto vorhanden, Konto-Kennung unverändert, noch Administrator) - ein gelöschtes oder
# herabgestuftes Konto verliert den Zugriff also sofort. Cookie-Sitzungen zählen hier nie
# (keine /api/-Route liest die Session) - darauf beruht die CSRF-Ausnahme oben.

api = Blueprint("api", __name__, url_prefix="/api")

_API_TOKEN_SALZ = "shs-api-token-v1"
_API_TOKEN_GUELTIGKEIT_SEKUNDEN = 8 * 60 * 60
# Nur für das Veröffentlichen über die API (Termin-Dateien sind sonst deutlich kleiner als
# 1 MB, siehe db_termine.TERMIN_GROESSE_GRENZE); gilt nicht für die übrigen Routen.
_API_MAX_UPLOAD_BYTES = 100 * 1024 * 1024

# Ratenbegrenzung NUR für POST /api/login (der Web-Login bleibt bewusst ohne Schutz,
# siehe CLAUDE.md "bewusst akzeptierte Funde"): je Client-IP höchstens
# _LOGIN_MAX_FEHLVERSUCHE Fehlversuche in _LOGIN_FENSTER_SEKUNDEN, danach 429 mit
# Retry-After. Zähler nur im Prozessspeicher (geht mit einem Neustart verloren, gilt je
# Prozess - der Container läuft mit einem Prozess). Hinter dem Proxy kommt die Client-IP
# über waitress (--trusted-proxy, siehe Containerfile) in request.remote_addr an.
_LOGIN_MAX_FEHLVERSUCHE = 10
_LOGIN_FENSTER_SEKUNDEN = 15 * 60
_LOGIN_MAX_EINTRAEGE = 10000
_login_fehlversuche: dict[str, list[float]] = {}
_login_sperre = threading.Lock()
_api_zeit = time.monotonic  # Modulvariable, damit Tests die Uhr umlenken können


def _api_fehler(text: str, status: int, **kopfzeilen):
    antwort = jsonify({"fehler": text})
    antwort.status_code = status
    for name, wert in kopfzeilen.items():
        antwort.headers[name.replace("_", "-")] = wert
    return antwort


#: Fehlerseiten: Überschrift und Erklärung je Statuscode, nur feste Texte.
_FEHLERTEXTE = {
    400: ("Das hat nicht geklappt", "Die Anfrage war unvollständig oder nicht mehr gültig. Es wurde nichts gespeichert."),
    403: ("Kein Zugriff", "Dein Konto darf diese Seite nicht öffnen."),
    404: ("Seite nicht gefunden", "Diese Seite gibt es nicht oder nicht mehr."),
    405: ("Seite nicht gefunden", "Diese Adresse lässt sich nicht direkt öffnen."),
    413: ("Zu viele Daten", "Die Datei oder das Formular ist zu groß. Es wurde nichts gespeichert."),
    500: ("Fehler im Programm", "Beim Bearbeiten ist ein Fehler aufgetreten. Bitte nachsehen, ob deine Eingaben gespeichert "
                                "sind. Bleibt der Fehler, bitte den Administrator informieren."),
}


# --- Nicht gespeicherte Eingaben nach abgelaufener Anmeldung ----------------------------------------
#
# Trifft ein Ergebnis-Formular auf eine abgelaufene Anmeldung, wird nichts gespeichert. Die Anmeldeseite nennt dann
# die geänderten Werte aus genau dieser Anfrage und nimmt sie signiert in einem versteckten Feld mit (nicht im
# Sitzungs-Cookie, nichts bleibt auf dem Server): je geändertem Start die Punkte- und Statusfelder samt geladenem Stand,
# Notiz und Skizze nur, wenn sie geändert sind. Das Feld ist signiert, nicht verschlüsselt. Der Suchfilter der Tabelle geht
# in eigenen Feldern daneben mit (_FILTER_FELD); er bestimmt nur, was die Seite danach zeigt. Nach der Anmeldung führt ein
# Knopf zurück zum selben Formular; dort stehen die Eingaben wieder, gespeichert wird erst mit dem Speichern-Knopf und den
# üblichen Prüfungen. Ohne Anmeldung liest dieser Weg nichts aus der Datenbank und nennt weder Termin noch Teilnehmer.

_EINGABEN_FELD = "eingaben"
_FILTER_FELD = "filter_"  # + lk, nr, q (_tabellen_filter)
_EINGABEN_SALZ = "shs-eingaben-v1"
_EINGABEN_MAX_ZEICHEN = 200_000  # vor und nach dem Verpacken
# Ohne gültige Anmeldung wird ein größeres Formular gar nicht erst gelesen bzw. ausgewertet.
_EINGABEN_MAX_BYTES = 500_000
_EINGABEN_MAX_FELDER = 10_000
_EINGABEN_MAX_WERTE = 40
#: Formulare mit Ergebnissen; nur zu ihnen führt der Weg zurück.
_EINGABEN_ANSICHTEN = ("ergebnis_erfassen", "bewertungsbogen", "ergebnistabelle")


def _anfrage_von_eigener_seite() -> bool:
    """Hat nachweislich eine Seite dieser Anwendung das Formular abgeschickt? Ohne Angabe des Browsers: nein."""
    herkunft = request.headers.get("Sec-Fetch-Site")
    if herkunft is not None:
        return herkunft == "same-origin"
    try:
        return urlsplit(request.headers.get("Origin", "")).netloc == request.host
    except ValueError:  # keine gültige Adresse
        return False


class _Eingaben(NamedTuple):
    """Geänderte Eingaben eines Ergebnis-Formulars (_eingaben_lesen)."""

    werte: list[tuple[str, str]]  # (Beschriftung, eingegebener Wert)
    felder: list[tuple[str, str]]  # die Formularfelder dazu, mit denen sich das Formular wieder anzeigen lässt
    zeilen: dict[str, int]  # Teilnehmer-ID -> Nummer der Tabellenzeile


def _eingaben_verpacken(eingaben: _Eingaben) -> str | None:
    """Ansicht und geänderte Eingaben der aktuellen Anfrage als signierter Text; None, wenn er zu groß würde."""
    if sum(len(name) + len(wert) for name, wert in eingaben.felder) > _EINGABEN_MAX_ZEICHEN:
        return None
    text = URLSafeTimedSerializer(app.secret_key, salt=_EINGABEN_SALZ).dumps({
        "ansicht": request.endpoint, "teile": request.view_args or {},
        "filter": {"von": request.args["von"][:20]} if "von" in request.args else {},
        "felder": eingaben.felder, "zeilen": eingaben.zeilen})
    return text if len(text) <= _EINGABEN_MAX_ZEICHEN else None


def _eingaben_auspacken(text: str) -> dict | None:
    """Gegenstück zu _eingaben_verpacken; None, wenn der Text fehlt, verändert oder älter als eine Sitzung ist."""
    if not text or len(text) > _EINGABEN_MAX_ZEICHEN:
        return None
    try:
        daten = URLSafeTimedSerializer(app.secret_key, salt=_EINGABEN_SALZ).loads(
            text, max_age=int(app.config["PERMANENT_SESSION_LIFETIME"].total_seconds()))
    except BadSignature:
        return None
    daten["felder"] = [(name, wert) for name, wert in daten["felder"]]
    return daten


def _eingaben_lesen(ansicht: str, form, zeilen: dict[str, int] | None = None) -> _Eingaben:
    """Die gegenüber dem geladenen Stand geänderten Eingaben, nur aus dem Formular selbst. Die Tabelle nennt statt Namen
    die Zeile, sie stehen nicht im Formular; `zeilen` sind die schon vergebenen Nummern."""
    werte: list[tuple[str, str]] = []
    namen = [_TERMIN_FELD]
    punkte = [f"{art}_{d}" for d in db.ALLE_DISZIPLINEN for art in ("suche", "anzeige")]
    status = ["dq", "dq_grund", "abbruch"]

    def ergebnis(zeilen: dict[str, int]) -> _Eingaben:
        return _Eingaben(werte, [(name, form[name]) for name in namen if name in form], zeilen)

    def vergleichen(vorsatz: str, zeile, punkte_geladen: dict, status_geladen: tuple | None) -> None:
        for disziplin in db.ALLE_DISZIPLINEN:
            for nr, (art, name) in enumerate((("suche", "Suche"), ("anzeige", "Anzeige"))):
                wert = _feld_roh(zeile, f"{art}_{disziplin}")
                if wert is not None and wert != (punkte_geladen.get(disziplin) or ("", ""))[nr]:
                    werte.append((f"{vorsatz}{disziplin}, {name}", wert or "(leer)"))
        dq, abbruch, grund = (_feld_zu_text(zeile, "dq") == "1", _feld_zu_text(zeile, "abbruch"),
                              _feld_zu_text(zeile, "dq_grund"))
        vorher = status_geladen or (False, "", "")
        if (dq, grund) != (vorher[0], vorher[2]):
            text = db.DQ_GRUENDE[grund][0] if grund in db.DQ_GRUENDE else "ohne Grund"
            werte.append((f"{vorsatz}Disqualifiziert", f"{'ja' if dq else 'nein'}{f', {text}' if dq or grund else ''}"))
        if abbruch != vorher[1]:
            werte.append((f"{vorsatz}Abbruch", (db.abbruch_listentext(abbruch) or "ohne Grund") if abbruch else "kein Abbruch"))

    if ansicht == "ergebnis_erfassen":
        abgeschickt = _einzelseite_status_lesen(form)
        vergleichen("", form, {d: tuple(w or "" for w in paar) for d, paar in _geladene_werte_aus_formular(
            form, list(db.ALLE_DISZIPLINEN)).items()}, abgeschickt["geladen"] if abgeschickt else None)
        namen += [*punkte, *status, *(f"geladen_{name}" for name in punkte), "geladen_status",
                  *(f"{_GEZEIGT_FELD}{name}" for name in (*db.ALLE_DISZIPLINEN, "status"))]
        return ergebnis({})
    geaendert: dict[str, int] = {}
    for nummer, tid in enumerate(_zeilen_ids_aus_formular(form), 1):
        nummer = (zeilen or {}).get(str(tid), nummer)
        vorher_genannt = len(werte)
        disziplinen = [d for d in db.ALLE_DISZIPLINEN if f"suche_{d}_{tid}" in form]
        roh = form.get(f"geladen_{tid}") or ""
        art = "DK" if roh.count("|") > 2 else "ED"
        geladen = (_geladen_aus_formular({"id": tid, "art": art, "disziplin": disziplinen[0]}, form)
                   if disziplinen else None)
        vergleichen(f"Zeile {nummer}: " if ansicht == "ergebnistabelle" else "", _ZeilenFormular(form, tid, geladen),
                    geladen["punkte"] if geladen else {}, _zustand_status(geladen) if geladen else None)
        notiz = _notiz_text(form.get(_BOGEN_NOTIZ_FELD.format(tid)))
        gezeigt = f"{_GEZEIGT_FELD}notiz_{tid}"
        if notiz != _notiz_text(form.get(gezeigt if gezeigt in form else _BOGEN_NOTIZ_GELADEN.format(tid))):
            werte.append(("Notiz", notiz or "(leer)"))
            namen += [_BOGEN_NOTIZ_FELD.format(tid), _BOGEN_NOTIZ_GELADEN.format(tid), gezeigt]
        skizze = tuple(_feld_zu_text(form, feld.format(tid)) for feld in (_BOGEN_POSITION_FELD, _BOGEN_KAMMER_FELD))
        gezeigt = f"{_GEZEIGT_FELD}skizze_{tid}"
        vorher = ((form.get(gezeigt) or form.get(_BOGEN_SKIZZE_GELADEN.format(tid)) or "").split(",") + ["", ""])[:2]
        if skizze != tuple(vorher):
            werte.append(("Position des Gegenstands", " / Kammer ".join(teil for teil in skizze if teil) or "keine Angabe"))
            namen += [feld.format(tid) for feld in (_BOGEN_POSITION_FELD, _BOGEN_KAMMER_FELD, _BOGEN_SKIZZE_GELADEN)] + [gezeigt]
        if len(werte) > vorher_genannt:
            geaendert[str(tid)] = nummer
            namen += [f"{name}_{tid}" for name in ("geladen", _GEZEIGT_FELD.rstrip("_"), *punkte, *status)]
    return ergebnis(geaendert)


def _anmeldeseite_mit_eingaben(eingaben: str | None, werte: list[tuple[str, str]], filter_: dict, fehler: str | None = None,
                               benutzername: str = "") -> str:
    return render_template("login.html", fehler=fehler, abgemeldet=False, benutzername=benutzername, abgelaufen=True,
                           eingaben=eingaben, filterfelder=[(_FILTER_FELD + name, wert) for name, wert in filter_.items() if wert],
                           **_eingaben_anzeige(werte))


def _eingaben_anzeige(werte: list[tuple[str, str]]) -> dict:
    """Vorlagenwerte für die Liste der Eingaben: höchstens _EINGABEN_MAX_WERTE und die Zahl der weiteren."""
    return {"werte": werte[:_EINGABEN_MAX_WERTE], "weitere": max(0, len(werte) - _EINGABEN_MAX_WERTE)}


def _eingaben_ausgepackt(daten: dict) -> _Eingaben:
    return _eingaben_lesen(daten["ansicht"], MultiDict(daten["felder"]), daten.get("zeilen"))


def _eingaben_zurueck(conn, daten: dict, filter_: dict) -> str:
    """Seite nach der Anmeldung: Der Knopf zeigt das Formular zum Termin der Eingaben wieder an (ohne zu speichern), mit
    dem Suchfilter von vorher."""
    formular_termin = dict(daten["felder"]).get(_TERMIN_FELD, "")
    termin = next((t for t in db.liste_termine_postgres(conn) if t.schema_name == formular_termin and t.lesbar), None)
    return render_template(
        "eingaben_zurueck.html", termin=termin, felder=daten["felder"],
        **_eingaben_anzeige(_eingaben_ausgepackt(daten).werte),
        ziel_url=url_for(daten["ansicht"], **{**{name: wert for name, wert in filter_.items() if wert}, **daten["filter"],
                                              **daten["teile"]}))


def _fehlerseite(fehler: HTTPException):
    """Fehlerseite wie die übrigen Seiten, ohne Datenbank; Statuscode und Kopfzeilen (z. B. Allow) bleiben die der
    Ausnahme. Codes ohne eigenen Text und Ausnahmen mit eigener Antwort gibt der Handler unverändert weiter."""
    if fehler.response is not None or fehler.code not in _FEHLERTEXTE:
        return fehler
    titel, text = _FEHLERTEXTE[fehler.code]
    werte, seite = [], None
    if fehler.code == 403 and g.get("formular_veraltet"):  # Formular ohne gültiges Token (_csrf_pruefen)
        # Eingaben nur bis zu einer festen Größe auswerten.
        if (request.endpoint in _EINGABEN_ANSICHTEN and (request.content_length or 0) <= _EINGABEN_MAX_BYTES
                and _anfrage_von_eigener_seite()
                and sum(len(liste) for _, liste in request.form.lists()) <= _EINGABEN_MAX_FELDER):
            eingaben = _eingaben_lesen(request.endpoint, request.form)
            werte = eingaben.werte
        if session.get("benutzername"):
            titel, text = "Nicht gespeichert", ("Diese Seite war veraltet. Es wurde nichts gespeichert. Bitte die Seite neu "
                                                "öffnen und die Eingaben wiederholen.")
        else:
            titel, text = "Nicht gespeichert", ("Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert. Bitte neu "
                                                "anmelden und die Eingaben wiederholen.")
            if werte:
                seite = _anmeldeseite_mit_eingaben(_eingaben_verpacken(eingaben), werte, _tabellen_filter())
    antwort = fehler.get_response()
    antwort.data = seite or render_template("fehlerseite.html", titel=titel, text=text, **_eingaben_anzeige(werte))
    antwort.content_type = "text/html; charset=utf-8"
    return antwort


@app.errorhandler(HTTPException)
def _http_fehler(fehler):
    """Unter /api/ immer JSON {"fehler": ...} statt der HTML-Fehlerseite; für alle übrigen
    Pfade eine Seite im Aussehen der Web-Oberfläche (_fehlerseite)."""
    if not request.path.startswith("/api/"):
        try:
            return _fehlerseite(fehler)
        except Exception:  # die Fehlerseite selbst darf nie scheitern
            app.logger.exception("Fehlerseite ließ sich nicht erstellen")
            titel, text = _FEHLERTEXTE.get(fehler.code, _FEHLERTEXTE[500])
            antwort = HTTPException.get_response(fehler)
            antwort.data = (f'<!DOCTYPE html><html lang="de"><meta charset="utf-8"><title>{titel}</title>'
                            f'<h1>{titel}</h1><p>{text}</p><p><a href="/">Zur Startseite</a></p></html>')
            antwort.content_type = "text/html; charset=utf-8"
            return antwort
    texte = {
        400: "Ungültige Anfrage.",
        401: "Anmeldung erforderlich.",
        403: "Keine Berechtigung.",
        404: "Nicht gefunden.",
        405: "Methode nicht erlaubt.",
        413: "Die Datei ist zu groß.",
    }
    antwort = _api_fehler(texte.get(fehler.code, "Anfrage fehlgeschlagen."), fehler.code or 500)
    erlaubt = fehler.get_response().headers.get("Allow")
    if erlaubt:
        antwort.headers["Allow"] = erlaubt
    return antwort


def _json_wert(wert):
    """Datum/Zeit als ISO-Text (Flask würde sie sonst im HTTP-Datumsformat ausgeben)."""
    if isinstance(wert, (datetime, date)):
        return wert.isoformat()
    return wert


def _termin_json(termin) -> dict:
    return {
        "schema_name": termin.schema_name,
        "verein": termin.verein,
        "ort": termin.ort,
        "datum": _json_wert(termin.datum),
        "anzahl_teilnehmer": termin.anzahl_teilnehmer,
        "lesbar": termin.lesbar,
        "kennung": db.termin_kennung(termin),
        "veroeffentlicht": _json_wert(termin.erstellt_am),
        "upload_kennung": termin.upload_kennung,
    }


def _api_token_erzeugen(konto: dict) -> str:
    return URLSafeTimedSerializer(app.secret_key, salt=_API_TOKEN_SALZ).dumps(
        {"b": konto["benutzername"], "k": konto["kennung"]}
    )


def _api_admin_erforderlich(view):
    """Decorator für alle /api/-Routen außer dem Login: prüft Header, Token-Signatur und
    -Alter und re-validiert das Konto gegen die Datenbank (wie
    _aktueller_benutzer_oder_redirect, aber mit JSON-Fehlern statt Weiterleitung).
    401 = nicht angemeldet/Token ungültig, abgelaufen oder Konto weg; 403 = kein
    Administrator."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        teile = request.headers.get("Authorization", "").split(None, 1)
        if len(teile) != 2 or teile[0].lower() != "bearer":
            return _api_fehler("Anmeldung erforderlich.", 401, WWW_Authenticate="Bearer")
        try:
            daten = URLSafeTimedSerializer(app.secret_key, salt=_API_TOKEN_SALZ).loads(
                teile[1].strip(), max_age=_API_TOKEN_GUELTIGKEIT_SEKUNDEN
            )
        except BadSignature:  # schließt SignatureExpired ein
            return _api_fehler("Token ungültig oder abgelaufen - bitte neu anmelden.", 401, WWW_Authenticate="Bearer")
        if not isinstance(daten, dict) or not isinstance(daten.get("b"), str) or not isinstance(daten.get("k"), str):
            return _api_fehler("Token ungültig oder abgelaufen - bitte neu anmelden.", 401, WWW_Authenticate="Bearer")
        konto = db.benutzer_stand(_postgres_verbindung(), daten["b"])
        if konto is None or konto["kennung"] != daten["k"]:
            return _api_fehler("Das Konto existiert nicht mehr - bitte neu anmelden.", 401, WWW_Authenticate="Bearer")
        if not konto["ist_admin"]:
            return _api_fehler("Nur Administratoren dürfen diese Schnittstelle nutzen.", 403)
        return view(*args, **kwargs)
    return wrapper


def _login_schluessel() -> list[str]:
    # Nur die Client-IP wird gezählt, nicht der Benutzername: sonst könnte ein Fremder, der den
    # Admin-Namen kennt, die Desktop-Anmeldung des Admins mit Fehlversuchen sperren.
    return ["i:" + (request.remote_addr or "?")]


def _login_wartezeit(schluessel: list[str]) -> int:
    """Sekunden bis zum nächsten erlaubten Versuch (0 = frei). Räumt dabei abgelaufene
    Zeitstempel ab."""
    jetzt = _api_zeit()
    wartezeit = 0
    with _login_sperre:
        if len(_login_fehlversuche) > _LOGIN_MAX_EINTRAEGE:
            for name in list(_login_fehlversuche):
                if all(jetzt - z >= _LOGIN_FENSTER_SEKUNDEN for z in _login_fehlversuche[name]):
                    del _login_fehlversuche[name]
        for name in schluessel:
            zeiten = [z for z in _login_fehlversuche.get(name, []) if jetzt - z < _LOGIN_FENSTER_SEKUNDEN]
            if zeiten:
                _login_fehlversuche[name] = zeiten
            else:
                _login_fehlversuche.pop(name, None)
            if len(zeiten) >= _LOGIN_MAX_FEHLVERSUCHE:
                frei_ab = zeiten[len(zeiten) - _LOGIN_MAX_FEHLVERSUCHE] + _LOGIN_FENSTER_SEKUNDEN
                wartezeit = max(wartezeit, int(frei_ab - jetzt) + 1)
    return wartezeit


def _login_fehlversuch_merken(schluessel: list[str]) -> None:
    jetzt = _api_zeit()
    with _login_sperre:
        for name in schluessel:
            _login_fehlversuche.setdefault(name, []).append(jetzt)


@api.get("/version")
def api_version():
    """GET /api/version - ohne Anmeldung und ohne Datenbank, für die Container-Verwaltung im Desktop-Programm: Sie prüft
    damit, ob der laufende Dienst zu ihr passt. Die Nummer steht auch in der Fußzeile jeder Seite.

    Antwort 200: {"version": "1.2.3"}."""
    return jsonify({"version": VERSION})


@api.post("/login")
def api_login():
    """POST /api/login - Anmeldung mit dem Web-Administrator-Konto.

    Anfrage: JSON {"benutzername": str, "passwort": str}.
    Antwort 200: {"token": str, "gueltig_sekunden": int}.
    Fehler: 400 (kein/ungültiges JSON), 401 (Benutzername oder Passwort falsch),
    403 (Konto ist kein Administrator), 429 (zu viele Fehlversuche, Header Retry-After in
    Sekunden). Jede Fehlerantwort: {"fehler": "<deutscher Text>"}."""
    daten = request.get_json(silent=True)
    if not isinstance(daten, dict):
        return _api_fehler("Erwartet wird JSON mit benutzername und passwort.", 400)
    benutzername, passwort = daten.get("benutzername"), daten.get("passwort")
    if not isinstance(benutzername, str) or not isinstance(passwort, str) or not benutzername.strip():
        return _api_fehler("Erwartet wird JSON mit benutzername und passwort.", 400)

    schluessel = _login_schluessel()
    wartezeit = _login_wartezeit(schluessel)
    if wartezeit:
        return _api_fehler(
            "Zu viele fehlgeschlagene Anmeldungen - bitte später erneut versuchen.", 429,
            Retry_After=str(wartezeit),
        )
    if _unzulaessige_zeichen(benutzername + passwort):
        return _api_fehler("Erwartet wird JSON mit benutzername und passwort.", 400)
    konto = db.pruefe_login(_postgres_verbindung(), benutzername, passwort)
    if not konto:
        _login_fehlversuch_merken(schluessel)
        return _api_fehler("Benutzername oder Passwort falsch.", 401)
    if not konto["ist_admin"]:
        return _api_fehler("Nur Administratoren dürfen diese Schnittstelle nutzen.", 403)
    with _login_sperre:
        _login_fehlversuche.pop(schluessel[0], None)
    return jsonify({"token": _api_token_erzeugen(konto), "gueltig_sekunden": _API_TOKEN_GUELTIGKEIT_SEKUNDEN})


@api.get("/termine")
@_api_admin_erforderlich
def api_termine():
    """GET /api/termine - alle veröffentlichten Termine.

    Antwort 200: {"termine": [{"schema_name": str, "verein": str|null, "ort": str|null,
    "datum": "JJJJ-MM-TT"|null, "anzahl_teilnehmer": int, "lesbar": bool, "kennung": str,
    "veroeffentlicht": Zeitpunkt nach ISO 8601, "upload_kennung": str|null}, ...]}. "kennung" steht
    für genau diesen Termin, auch nach einem Neuanfang des Servers. "upload_kennung" hat das Desktop-Programm beim Hochladen
    mitgeschickt; null bei Terminen, die anders entstanden sind. "lesbar": false heißt, dass sich die
    Tabellen des Termins nicht lesen lassen; Verein, Ort und Datum sind dann null, die Zahl 0. Ältere Desktop-Versionen
    kennen das Feld nicht und übergehen es."""
    termine = db.liste_termine_postgres(_postgres_verbindung())
    return jsonify({"termine": [_termin_json(t) for t in termine]})


@api.post("/termine")
@_api_admin_erforderlich
def api_termin_veroeffentlichen():
    """POST /api/termine - veröffentlicht eine Termin-Datei (gleiche Logik wie
    admin_termin_veroeffentlichen).

    Anfrage: multipart/form-data mit dem Feld "sqlite_datei" (Dateiname endet auf .sqlite,
    höchstens _API_MAX_UPLOAD_BYTES = 100 MB), dazu freiwillig "upload_kennung" (64 Hexzeichen, zufällig): Der Server legt sie zum
    Termin ab, damit das Desktop-Programm ihn auch dann wiedererkennt, wenn diese Antwort nicht ankommt.
    Antwort 201: {"termin": {"schema_name", "verein", "ort", "datum", "anzahl_teilnehmer", "lesbar", "kennung",
    "veroeffentlicht", "upload_kennung"},
    "dublette_hinweis": str|null} - der Hinweis (gleicher Verein und Datum bereits
    veröffentlicht) blockiert nicht.
    Fehler: 400 (Datei fehlt, falsche Endung, keine gültige SHS-Termin-Datei, ungültige upload_kennung, überlange Angaben),
    413 (zu groß), 500 (Serverfehler beim Veröffentlichen)."""
    request.max_content_length = _API_MAX_UPLOAD_BYTES
    if request.content_length is not None and request.content_length > _API_MAX_UPLOAD_BYTES:
        abort(413)
    datei = request.files.get("sqlite_datei")  # wirft 413, wenn der Upload das Limit sprengt
    if not datei or not datei.filename:
        return _api_fehler("Bitte eine .sqlite-Termin-Datei im Feld sqlite_datei senden.", 400)
    if not datei.filename.lower().endswith(".sqlite"):
        return _api_fehler("Das ist keine .sqlite-Termin-Datei.", 400)
    upload_kennung = request.form.get("upload_kennung")
    if upload_kennung is not None and not re.fullmatch("[0-9a-f]{64}", upload_kennung):
        return _api_fehler("Die Angabe upload_kennung ist ungültig.", 400)

    conn = _postgres_verbindung()
    temp_pfad = _hochgeladene_termin_datei_speichern(datei)
    try:
        try:
            sqlite_conn, veranstaltung = _termin_datei_oeffnen(temp_pfad)
        except sqlite3.Error:
            return _api_fehler("Diese Datei ist keine gültige SHS-Termin-Datei.", 400)
        try:
            dublette_hinweis = _dublette_hinweis_pruefen(conn, veranstaltung)
            termin = db.exportiere_termin_nach_postgres(sqlite_conn, conn, upload_kennung)
        except db.AngabenUnzulaessig as unzulaessig:
            return _api_fehler(str(unzulaessig), 400)
        except Exception:
            app.logger.exception("Veröffentlichen über die API fehlgeschlagen")
            return _api_fehler("Das Veröffentlichen ist auf dem Server fehlgeschlagen.", 500)
        finally:
            sqlite_conn.close()
    finally:
        try:
            os.remove(temp_pfad)
        except FileNotFoundError:
            pass
    antwort = jsonify({"termin": _termin_json(termin), "dublette_hinweis": dublette_hinweis})
    antwort.status_code = 201
    return antwort


def _api_teilnehmer(conn) -> list[dict]:
    """Teilnehmer und Ergebnisse des geöffneten Termins, wie api_termin_ergebnisse sie liefert."""
    ergebnisse = db.ergebnisse_je_teilnehmer(conn)
    felder = ("startnummer", "nachname", "vorname", "rufname_hund", "art", "stufe", "disziplin")
    return [{**{feld: t.get(feld) for feld in felder},
             "ergebnis": {k: _json_wert(v) for k, v in ergebnisse[t["id"]].items()} if t["id"] in ergebnisse else None}
            for t in db.list_teilnehmer(conn)]


def _api_pruefwert(termin, teilnehmer: list[dict]) -> str:
    """Steht für genau den Stand, den das Desktop-Programm geholt hat (siehe api_termin_loeschen)."""
    return _loeschen_pruefwert(termin.schema_name, termin.erstellt_am, teilnehmer)


@api.get("/termine/<schema_name>/ergebnisse")
@_api_admin_erforderlich
def api_termin_ergebnisse(schema_name):
    """GET /api/termine/<schema_name>/ergebnisse - Teilnehmer und Web-Ergebnisse eines
    Termins, so dass der Desktop importiere_ergebnisse_nach_startnummer (db_sync.py) ohne
    zweite Datenbankverbindung ausführen kann.

    Antwort 200: {"teilnehmer": [ {"startnummer": int|null, "nachname": str,
    "vorname": str, "rufname_hund": str, "art": "ED"|"DK", "stufe": 1|2|3,
    "disziplin": "Trümmerfeld"|"Flächensuche"|"Behältnisstrecke"|null,
    "ergebnis": {...}|null}, ... ], "pruefwert": str, "kennung": str}, sortiert nach Startnummer. "pruefwert" gehört zu
    genau dieser Liste und wird beim Löschen (POST .../loeschen) wieder mitgeschickt. "kennung" steht für diesen Termin, auch
    nach einem Neuanfang des Servers; darunter merkt sich die Termin-Datei, was sie zuletzt im Web gesehen hat
    (db_web_basis.py). Ältere Desktop-Versionen übergehen beide.
    "ergebnis" enthält alle Spalten der Tabelle ergebnisse: teilnehmer_id (Web-seitige ID,
    ordnet auf dem Desktop die Vergleichsbasis zu), suche_truemmerfeld, anzeige_truemmerfeld,
    suche_flaechensuche, anzeige_flaechensuche, suche_behaeltnis, anzeige_behaeltnis
    (je int|null), disqualifiziert, abbruch (0/1), abbruch_grund (str|null, Code der alten PO),
    abbruch_grund_neu (str|null, Code nur der neuen PO wie „fehlverhalten“, PO4), dq_grund (str|null,
    Grund der Disqualifikation, PO5),
    stechen_sieger (0/1), notiz_truemmerfeld/_flaechensuche/_behaeltnis (str|null),
    position_truemmerfeld/_flaechensuche/_behaeltnis und kammer_behaeltnis (int|null, Skizze B21);
    null, falls zum Teilnehmer keine Ergebniszeile existiert.
    Fehler: 404 (Schema-Name ungültig oder kein veröffentlichter Termin), 409 (Termin nicht lesbar), 500 (Termin
    lässt sich nicht öffnen)."""
    conn = _postgres_verbindung()
    try:
        db._pruefe_schema_name(schema_name)
    except ValueError:
        return _api_fehler("Termin nicht gefunden.", 404)
    termin = next((t for t in db.liste_termine_postgres(conn) if t.schema_name == schema_name), None)
    if termin is None:
        return _api_fehler("Termin nicht gefunden.", 404)
    if not termin.lesbar:
        return _api_fehler("Dieser Termin ist auf dem Server nicht lesbar: Seine Tabellen fehlen oder sind beschädigt.", 409)
    try:
        db.oeffne_termin_postgres(conn, schema_name)
    except Exception:
        app.logger.exception("Termin %s lässt sich nicht öffnen", schema_name)
        return _api_fehler("Dieser Termin ließ sich auf dem Server nicht öffnen.", 500)
    conn.commit()  # das Öffnen kann Spalten nachgerüstet haben; danach beginnt der festgehaltene Stand
    db.lesestand_festhalten(conn)
    teilnehmer = _api_teilnehmer(conn)
    return jsonify({"teilnehmer": teilnehmer, "pruefwert": _api_pruefwert(termin, teilnehmer),
                    "kennung": db.termin_kennung(termin)})


@api.post("/termine/<schema_name>/loeschen")
@_api_admin_erforderlich
def api_termin_loeschen(schema_name):
    """POST /api/termine/<schema_name>/loeschen - löscht einen Termin, aber nur mit unverändertem Stand. Damit ersetzt das
    Desktop-Programm einen Termin, ohne dass ein inzwischen eingetragenes Ergebnis verloren geht.

    Anfrage: JSON {"pruefwert": str} aus GET .../ergebnisse. Prüfen und Löschen stehen in einer Transaktion.
    Antwort 200: {"geloescht": true}.
    Fehler: 400 (kein Prüfwert), 404 (kein veröffentlichter Termin), 409 (seitdem geändert oder nicht lesbar: nichts
    gelöscht), 503 (gerade belegt, von einem Richter oder einer früheren Löschanfrage: später erneut versuchen), 500."""
    daten = request.get_json(silent=True)
    pruefwert = daten.get("pruefwert") if isinstance(daten, dict) else None
    if not isinstance(pruefwert, str) or not pruefwert or _unzulaessige_zeichen(pruefwert):
        return _api_fehler("Erwartet wird JSON mit pruefwert.", 400)
    conn = _postgres_verbindung()
    try:
        db._pruefe_schema_name(schema_name)
    except ValueError:
        return _api_fehler("Termin nicht gefunden.", 404)
    termin = next((t for t in db.liste_termine_postgres(conn) if t.schema_name == schema_name), None)
    if termin is None:
        return _api_fehler("Termin nicht gefunden.", 404)
    if not termin.lesbar:
        return _api_fehler("Dieser Termin ist auf dem Server nicht lesbar. Er wurde nicht gelöscht.", 409)
    try:
        db.oeffne_termin_postgres(conn, schema_name)  # vor der Sperre: das Nachrüsten von Spalten committet
        conn.commit()
        ausgang = db.loesche_termin_wenn_unveraendert(
            conn, schema_name, pruefwert, lambda c: _api_pruefwert(termin, _api_teilnehmer(c)))
    except Exception:
        app.logger.exception("Termin %s ließ sich nicht löschen", schema_name)
        return _api_fehler("Dieser Termin ließ sich auf dem Server nicht löschen.", 500)
    if ausgang == "geloescht":
        return jsonify({"geloescht": True})
    if ausgang == "weg":
        return _api_fehler("Termin nicht gefunden.", 404)
    if ausgang == "belegt":
        return _api_fehler("Im Web wird gerade gespeichert. Bitte gleich noch einmal versuchen.", 503)
    return _api_fehler("Im Web wurde seit dem Holen etwas geändert. Der Termin wurde nicht gelöscht.", 409)


app.register_blueprint(api)


if __name__ == "__main__":
    # Nur für lokale Tests/Entwicklung - der echte Einsatz am Prüfungstag läuft über
    # einen WSGI-Server (z.B. waitress/gunicorn) im Container (siehe Containerfile),
    # nicht über den eingebauten Flask-Entwicklungsserver. Ohne HTTPS-Proxy davor wäre ein
    # Secure-Cookie nie anmeldbar: der Entwicklungsserver setzt es deshalb auf "aus", außer
    # SHS_WEB_COOKIE_SECURE ist ausdrücklich gesetzt.
    if "SHS_WEB_COOKIE_SECURE" not in os.environ:
        app.config["SESSION_COOKIE_SECURE"] = False
    app.run(host="0.0.0.0", port=5000, debug=False)
