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

import io
import os
import secrets
import sqlite3
import tempfile
import time
import threading
from datetime import date, datetime, timedelta, timezone
from functools import wraps

from flask import Blueprint, Flask, abort, g, jsonify, redirect, render_template, request, send_file, session, url_for
from itsdangerous import BadSignature, URLSafeTimedSerializer
from markupsafe import Markup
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
    erwartet = session.get("csrf_token")
    erhalten = request.form.get("csrf_token", "")
    # Auf Bytes vergleichen (Codeprüfung 22.09.): compare_digest wirft bei str mit
    # Nicht-ASCII-Zeichen einen TypeError - ein manipuliertes Token hätte sonst einen 500
    # statt eines sauberen 403 ausgelöst.
    if not erwartet or not secrets.compare_digest(erwartet.encode("utf-8"), erhalten.encode("utf-8")):
        abort(403)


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
    Terminauswahl zurückschickt."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        ok, antwort = _aktueller_benutzer_oder_redirect()
        if not ok:
            return antwort
        schema_name = session.get("schema_name")
        if not schema_name:
            return redirect(url_for("termin_waehlen"))
        conn = _postgres_verbindung()
        try:
            db.oeffne_termin_postgres(conn, schema_name)
        except Exception:
            session.pop("schema_name", None)
            return redirect(url_for("termin_waehlen"))
        return view(conn, *args, **kwargs)
    return wrapper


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
        return render_template("ersteinrichtung.html", fehler=fehler, code_nicht_konfiguriert=False)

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
        konto = db.pruefe_login(conn, benutzername, passwort)
        if konto:
            session.clear()
            session["benutzername"] = konto["benutzername"]
            session["ist_admin"] = konto["ist_admin"]
            session["konto_kennung"] = konto["kennung"]
            return redirect(url_for("termin_waehlen"))
        fehler = "Benutzername oder Passwort falsch. Bitte erneut versuchen."
    # UX-Test Web 12/2026 (W23): Bestätigung nach dem Abmelden (?abgemeldet=1, fester Text).
    abgemeldet = request.method == "GET" and request.args.get("abgemeldet") == "1"
    return render_template("login.html", fehler=fehler, abgemeldet=abgemeldet)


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
    if len(passwort) < 8:
        return "Das Passwort muss mindestens 8 Zeichen lang sein."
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
    läuft)."""
    conn = _postgres_verbindung()
    # liste_termine_postgres() setzt den search_path selbst zuerst auf "public" zurück
    # (siehe dortiger Kommentar in db.py) - unabhängig davon, ob diese Verbindung vorher
    # schon per oeffne_termin_postgres() auf ein Termin-Schema gewechselt hatte.
    termine = db.liste_termine_postgres(conn)

    if request.method == "POST":
        schema_name = request.form.get("schema_name", "")
        if schema_name not in {t.schema_name for t in termine}:
            abort(400)
        session["schema_name"] = schema_name
        return redirect(url_for("teilnehmerliste"))

    if len(termine) == 1:
        # W25 (UX-Test Web 12/2026): kam der Aufruf über „Termin wechseln“ (schon dieser Termin gewählt),
        # sagt die Liste, warum es keine Auswahl gibt; nach der Anmeldung nicht.
        schon_gewaehlt = session.get("schema_name") == termine[0].schema_name
        session["schema_name"] = termine[0].schema_name
        return redirect(url_for("teilnehmerliste", **({"termin": "einzig"} if schon_gewaehlt else {})))

    return render_template("termin_waehlen.html", termine=termine)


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
    return render_template("admin_benutzer.html", benutzer=benutzer, fehler=fehler, meldung=meldung)


@app.route("/admin/benutzer/<benutzername>/loeschen", methods=["POST"])
@_admin_erforderlich
def admin_benutzer_loeschen(benutzername):
    conn = _postgres_verbindung()
    try:
        db.benutzer_loeschen(conn, benutzername)
    except ValueError:
        # Letzter verbleibender Administrator (siehe db.benutzer_loeschen) - ohne eigene
        # Fehleranzeige an dieser Stelle (kein Formular, nur ein Löschen-Knopf in
        # admin_benutzer.html): einfach zur Liste zurück, dort bleibt das Konto dann
        # sichtbar unverändert stehen.
        pass
    if benutzername == session.get("benutzername"):
        session.clear()
        return redirect(url_for("login"))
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
    return render_template("admin_termine.html", termine=db.liste_termine_postgres(conn))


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
                f"Hinweis: Es gibt bereits einen veröffentlichten Termin für "
                f"„{veranstaltung['verein']}“ am {db.datum_anzeige(veranstaltung['datum'])} "
                f"(Schema {bestehender.schema_name}) - bei Bedarf den alten selbst löschen."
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
            sqlite_conn = db.init_db(temp_pfad)
        except sqlite3.Error:
            return _ungueltige_termin_datei_fehler(conn)
        try:
            dublette_hinweis = _dublette_hinweis_pruefen(conn, db.get_veranstaltung(sqlite_conn))
            termin = db.exportiere_termin_nach_postgres(sqlite_conn, conn)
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

    if fehler:
        return render_template("admin_termine.html", termine=termine, fehler=fehler)

    temp_pfad = _hochgeladene_termin_datei_speichern(datei)
    try:
        sqlite_conn = db.init_db(temp_pfad)
    except sqlite3.Error:
        # Wie beim Veröffentlichen (siehe _ungueltige_termin_datei_fehler oben) wird die
        # temporäre Datei bei einer ungültigen/beschädigten Upload-Datei sofort gelöscht -
        # es gibt hier ja keinen nachfolgenden Download-Klick, der sie noch bräuchte.
        os.remove(temp_pfad)
        return _ungueltige_termin_datei_fehler(conn, termine=termine)
    try:
        try:
            bericht = db.importiere_ergebnisse_aus_postgres(conn, schema_name, sqlite_conn)
        finally:
            sqlite_conn.close()
    except Exception:
        # Anders als beim Veröffentlichen (siehe oben) wird die temporäre Datei hier NUR
        # bei einem Fehler sofort gelöscht - im Erfolgsfall bleibt sie für den
        # nachfolgenden Download-Klick bestehen (siehe unten).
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
    )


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


@app.route("/admin/termine/<schema_name>/loeschen", methods=["POST"])
@_admin_erforderlich
def admin_termin_loeschen(schema_name):
    conn = _postgres_verbindung()
    # Codeprüfung 22.09., G7: wie bei admin_termin_zurueckholen nur Schemas zulassen, die
    # tatsächlich als Termin registriert sind - sonst reichte der Schema-Name aus der URL
    # (allein durch db._pruefe_schema_name auf das Namensmuster geprüft) ungefiltert bis
    # zum "DROP SCHEMA ... CASCADE" durch.
    if schema_name not in {t.schema_name for t in db.liste_termine_postgres(conn)}:
        abort(400)
    db.loesche_termin_postgres(conn, schema_name)
    # Falls der Administrator gerade selbst mit diesem (jetzt gelöschten) Termin arbeitet,
    # die Auswahl zurücksetzen - sonst würde der nächste Aufruf einer
    # "_termin_erforderlich"-Ansicht auf ein nicht mehr existierendes Schema treffen.
    if session.get("schema_name") == schema_name:
        session.pop("schema_name", None)
    return redirect(url_for("admin_termine"))


def _name_passt_zur_suche(teilnehmer: dict, suche: str) -> bool:
    """Suche nach Name oder Hund (Teilnehmerliste und Ergebnistabelle): jedes durch Leerzeichen
    getrennte Wort muss in Nachname, Vorname oder Hund vorkommen (Groß-/Kleinschreibung egal)."""
    woerter = suche.casefold().split()
    text = " ".join(
        str(teilnehmer[feld] or "") for feld in ("nachname", "vorname", "rufname_hund")
    ).casefold()
    return all(w in text for w in woerter)


@app.route("/teilnehmer")
@_termin_erforderlich
def teilnehmerliste(conn):
    veranstaltung = db.get_veranstaltung(conn)
    # "keine Teilnahme"-Teilnehmer (Nutzerwunsch 02.10.2026) werden schon beim
    # Veröffentlichen nicht übertragen - der Filter hier ist nur die Absicherung dafür.
    alle_teilnehmer = db.list_teilnehmer(conn, nur_teilnehmende=True)
    ergebnis_je_id = db.ergebnisse_je_teilnehmer(conn)
    # W20 (UX-Test Web 12/2026): Teilbewertung nach einem Abbruch aus der Auswertung (eine Regel, wie der
    # Bogen), einmal je Aufruf berechnet - nur die Punkte, keine Plätze.
    teilbewertung_je_id = {int(e.id): e.wertnote.punkte for e in db.berechne_auswertung(conn)[0]
                           if e.wertnote.teilbewertung}
    zeilen = [
        {
            "teilnehmer": t,
            "label": db.leistungsklasse_label(t),
            "status": _listen_status(t, ergebnis_je_id.get(t["id"]) or {}, teilbewertung_je_id.get(t["id"])),
            # UX-Test Web 19.11.2026 (A1): Links zum Online-Bewertungsbogen je Disziplin.
            "disziplinen": _disziplinen_von(t),
        }
        for t in alle_teilnehmer
    ]
    # W19: Zählstand über alle Teilnehmer (nicht nur die gefundenen). „offen“ heißt: noch nicht fertig
    # (Status offen oder teilweise); Disqualifiziert und Abbruch zählen weder als bewertet noch als offen.
    bewertet = sum(1 for z in zeilen if z["status"]["art"] == "fertig")
    offen = sum(1 for z in zeilen if z["status"]["art"] in _LISTE_OFFEN)
    meldung = _meldung_nach_einzelseite(conn)
    if meldung:
        meldung += _letzter_start_hinweis()
    meldung = _mit_auch_dq_hinweis(conn, meldung)
    # Marco 10.11.2026 (UI-Abgleich, wie im Desktop-Programm): Suche nach Name oder Hund. Ohne
    # JavaScript (die Sicherheitsrichtlinie erlaubt keine Skripte), deshalb als GET-Formular:
    # jedes Wort muss in Nachname, Vorname oder Hund vorkommen (Groß-/Kleinschreibung egal).
    # W18 (UX-Test Web 12/2026): eine reine Zahl sucht die Start-Nr. (der Prüfungsleiter ruft Nummern).
    suche = (request.args.get("q") or "").strip()[:80]
    if suche.isascii() and suche.isdigit():
        zeilen = [z for z in zeilen if z["teilnehmer"]["startnummer"] == int(suche)]
    elif suche:
        zeilen = [z for z in zeilen if _name_passt_zur_suche(z["teilnehmer"], suche)]
    nur_offene = request.args.get("offen") == "1"  # W19: Filter „nur offene“
    if nur_offene:
        zeilen = [z for z in zeilen if z["status"]["art"] in _LISTE_OFFEN]
    # W25: „Termin wechseln“ bei nur einem Termin (termin_waehlen leitet dann mit ?termin=einzig hierher).
    hinweis = "Es ist nur ein Termin veröffentlicht." if request.args.get("termin") == "einzig" else None
    return render_template("teilnehmerliste.html", veranstaltung=veranstaltung, zeilen=zeilen,
                           suche=suche, nur_offene=nur_offene, gesamt=len(alle_teilnehmer), meldung=meldung,
                           hinweis=hinweis, anzahl_bewertet=bewertet, anzahl_offen=offen)


#: W19: Status-Arten der Teilnehmerliste, die als „offen“ zählen (Zählstand und Filter „nur offene“).
_LISTE_OFFEN = ("offen", "teilweise")


def _listen_status(teilnehmer: dict, ergebnis: dict, teilbewertung: int | None = None) -> dict:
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
    `teilbewertung` (Punkte laut db.berechne_auswertung) als „Abbruch: Teilbewertung n Punkte“; keine Plätze."""
    if ergebnis.get("disqualifiziert"):
        return {"text": _dq_text(ergebnis), "art": "dq"}
    if ergebnis.get("abbruch"):
        text = "Abbruch" if teilbewertung is None else f"Abbruch: Teilbewertung {teilbewertung} Punkte"
        return {"text": text, "art": "abbruch"}
    disziplinen = _disziplinen_von(teilnehmer)
    fertig = sum(1 for d in disziplinen if db.disziplin_punkte(ergebnis, d) is not None)
    angefangen = any(ergebnis.get(spalte) is not None for d in disziplinen for spalte in db.DISZIPLIN_SPALTEN[d])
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


# PO3 (neue PO 13, Marco 15.12.2026): ab der neuen PO disqualifiziert db.setze_ergebnis_status einen
# Hund in allen seinen Starts der Veranstaltung mit. Die IDs der so mit disqualifizierten Starts merkt
# sich die Sitzung (nur Zahlen, an den Termin gebunden), bis die nächste Seite mit Meldung sie als
# Hinweis zeigt - auch über die Weiterleitungen nach dem Speichern hinweg. Name und Startnummer kommen
# beim Anzeigen aus der Datenbank, nie Text aus Formular oder Adresse.
_AUCH_DQ_SCHLUESSEL = "auch_dq"
_AUCH_DQ_MAX = 50
# Funktionstest 12/2026 (B1): IDs der Starts, deren Disqualifikation eben zurückgenommen wurde. Beim
# Anzeigen prüft _mit_auch_dq_hinweis in der Datenbank, welche weiteren Starts desselben Hundes noch
# disqualifiziert sind (die Rücknahme gilt je Start, PO3) - so gibt es keinen falschen Hinweis, wenn
# dasselbe Speichern auch den anderen Start zurückgenommen hat.
_DQ_ZURUECK_SCHLUESSEL = "dq_zurueck"


def _auch_dq_merken(ids: list[int], schluessel: str = _AUCH_DQ_SCHLUESSEL) -> None:
    """Merkt die IDs zusätzlich disqualifizierter Starts für _mit_auch_dq_hinweis (mit
    schluessel=_DQ_ZURUECK_SCHLUESSEL die IDs zurückgenommener Disqualifikationen)."""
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


def _noch_disqualifiziert_text(conn, zurueckgenommen: list[int]) -> Markup | None:
    """B1: Hinweis (als Markup mit Links zu den Bögen, W14), welche weiteren Starts der Hunde, deren
    Disqualifikation eben zurückgenommen wurde, weiterhin disqualifiziert bleiben (nur nach der neuen
    PO, nur wenn der zurückgenommene Start jetzt wirklich frei ist)."""
    if not zurueckgenommen or not db.neue_po_gilt_fuer_veranstaltung(conn):
        return None
    starts = []
    for tid in zurueckgenommen:
        if (db.get_ergebnis(conn, tid) or {}).get("disqualifiziert"):
            continue
        # Auch zurückgezogene Starts („keine Teilnahme“): Die DQ geht seit N2 auf sie über und bliebe sonst
        # unbemerkt hängen (Verifikation 16.12.2026).
        for weitere_id in db.weitere_starts_des_hundes(conn, tid, nur_teilnehmende=False):
            if weitere_id in [s[0] for s in starts]:
                continue
            if not (db.get_ergebnis(conn, weitere_id) or {}).get("disqualifiziert"):
                continue
            t = db.get_teilnehmer(conn, weitere_id)
            if t is None:
                continue
            # Hund dazu: speichert eine Tabelle mehrere Rücknahmen, ist sonst nicht klar, welcher gemeint ist.
            # W14 (UX-Test Web 12/2026): die Start-Nr. ist ein Link zum Bogen dieses Starts.
            nummer = Markup("{}, ").format(_start_verweis(t)) if t.get("startnummer") else ""
            zusatz = ", keine Teilnahme" if t.get("keine_teilnahme") else ""
            starts.append((weitere_id, Markup("{} ({}{}{})").format(
                db.leistungsklasse_label(t), nummer, t["rufname_hund"], zusatz)))
    if not starts:
        return None
    # „desselben Hundes“ statt „dieses Hundes“: nach „Speichern, nächster Start“ steht der Hinweis auf dem
    # Bogen eines anderen Hundes (Verifikation 16.12.2026); der Hund steht deshalb in jedem Eintrag.
    return Markup("Nach der Rücknahme bleiben weitere Starts desselben Hundes disqualifiziert: {}. "
                  "Bei Bedarf dort einzeln zurücknehmen.").format(Markup("; ").join(s[1] for s in starts))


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


def _mit_auch_dq_hinweis(conn, meldung: str | None) -> Markup | None:
    """Hängt den PO3-Hinweis „Auch disqualifiziert (gleicher Hund): …“ an `meldung` an, wenn die
    Sitzung zusätzlich disqualifizierte Starts gemerkt hat (und vergisst sie dabei); ebenso den
    Hinweis auf weiterhin disqualifizierte Starts nach einer Rücknahme (B1). Liefert Markup (W14: der
    Rücknahme-Hinweis enthält Links); einfacher Text wird dabei maskiert (Markup.join)."""
    namen = []
    for tid in _gemerkte_ids(_AUCH_DQ_SCHLUESSEL):
        t = db.get_teilnehmer(conn, tid)
        if t is None or t.get("keine_teilnahme"):
            continue
        nummer = f"Start-Nr. {t['startnummer']}, " if t.get("startnummer") else ""
        namen.append(f"{nummer}{t['nachname']}, {t['vorname']} ({db.leistungsklasse_label(t)})")
    hinweise = [meldung] if meldung else []
    if namen:
        hinweise.append(f"Auch disqualifiziert (gleicher Hund): {'; '.join(namen)}.")
    noch_dq = _noch_disqualifiziert_text(conn, _gemerkte_ids(_DQ_ZURUECK_SCHLUESSEL))
    if noch_dq:
        hinweise.append(noch_dq)
    return Markup(" ").join(hinweise) if hinweise else None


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
    zwischenzeitlich geänderte)."""
    return {
        disziplin: (_feld_roh(formular, f"geladen_suche_{disziplin}"), _feld_roh(formular, f"geladen_anzeige_{disziplin}"))
        for disziplin in disziplinen
    }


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


def _einzelseite_speichern(conn, teilnehmer_id: int, form, status: dict | None, werte: dict,
                           geladene_werte: dict) -> tuple[bool, list[str]]:
    """Schreibt die geprüften Eingaben der Einzelseite; liefert (etwas geschrieben, Konflikttexte).

    Punkte je Disziplin (QS-Fund 21.09.): Bei einem Dreikampf wurden früher IMMER alle drei
    Disziplinen aus dem beim Laden sichtbaren Stand gespeichert - bearbeiteten zwei Richter
    gleichzeitig verschiedene Disziplinen desselben Hundes, überschrieb der später speichernde die
    Eintragung des anderen still. Deshalb je Disziplin: abgeschickter Wert == geladener (versteckter
    geladen_*-)Wert → diese Disziplin wurde nicht bearbeitet, nichts schreiben. Steht der Wert schon
    so da, ebenfalls nichts (wie `schon_gleich` der Tabelle, QS U13). Eine abweichende fremde Änderung
    einer bearbeiteten Disziplin überschreibt die Einzelseite weiter (C7, bekannt).

    Status (seit 19.11.2026, UX-Test Web D1): mit denselben Hilfen wie die Tabelle
    (_status_einheit_schreiben, _extern_gesperrt); hat jemand anderes die Zeile inzwischen gesperrt,
    werden Punkte aus dem alten Stand nicht geschrieben, sondern als Konflikt gemeldet."""
    geschrieben = False
    konflikt_texte: list[str] = []
    extern_gesperrt = False
    if status is not None:
        aktuell_ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
        status_geschrieben, status_konflikt, _weitere = _status_einheit_schreiben(
            conn, teilnehmer_id, _status_neu(status["dq"], status["abbruch"], status["dq_grund"]),
            status["geladen"], aktuell_ergebnis)
        geschrieben = status_geschrieben
        if status_konflikt:
            konflikt_texte.append(status_konflikt)
        extern_gesperrt = _extern_gesperrt(status["geladen"], _status_tupel(aktuell_ergebnis),
                                           db.neue_po_gilt_fuer_veranstaltung(conn))
    verworfen: list[tuple] = []  # F1: wegen fremder Sperre nicht gespeicherte Punkte
    for disziplin, (suche, anzeige) in werte.items():
        if _disziplin_unveraendert(form, disziplin, geladene_werte):
            continue
        spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
        vorher = db.get_ergebnis(conn, teilnehmer_id) or {}
        vorher_werte = (vorher.get(spalte_suche), vorher.get(spalte_anzeige))
        if (suche, anzeige) == vorher_werte:
            continue
        if extern_gesperrt:
            verworfen.append((disziplin, suche, anzeige))
            continue
        db.eintragen_ergebnis(conn, teilnehmer_id, disziplin, suche, anzeige)
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        geschrieben = True
    if verworfen:
        konflikt_texte.append(_gesperrt_konflikt_text(db.get_ergebnis(conn, teilnehmer_id) or {}, verworfen)
                              + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS))
    return geschrieben, konflikt_texte


def _einzelseite_punkte_verworfen_text(conn, teilnehmer_id: int, form, disziplinen: list[str],
                                       geladene_werte: dict, dq: bool) -> str | None:
    """Funktionstest 12/2026 (B2): Hinweis, wenn auf der Einzelseite Punkte eingetragen wurden, der
    abgeschickte Status sie aber sperrt (_punkte_gesperrt) - der Server ignoriert sie dann. Zählt nur
    Disziplinen, die seit dem Laden verändert wurden und nicht ohnehin so gespeichert sind."""
    ergebnis = db.get_ergebnis(conn, teilnehmer_id) or {}
    betroffen = []
    for disziplin in disziplinen:
        if _disziplin_unveraendert(form, disziplin, geladene_werte):
            continue
        gespeichert = tuple(_wert_zu_text(ergebnis.get(spalte)) for spalte in db.DISZIPLIN_SPALTEN[disziplin])
        if _disziplin_text_werte(form, disziplin) != gespeichert:
            betroffen.append(disziplin)
    if not betroffen:
        return None
    punkte = f"Die eingetragenen Punkte ({', '.join(betroffen)}) wurden nicht gespeichert"
    if not _punkte_gesperrt(*_status_tupel(ergebnis), neue_po=db.neue_po_gilt_fuer_veranstaltung(conn)):
        # Der Status wurde nicht gespeichert (Konflikt mit einem anderen Richter, eigener Hinweis dazu):
        # dann nicht behaupten, der Start sei gesperrt.
        wahl = "„Disqualifiziert“" if dq else "„Abbruch ohne Grund“"
        return f"{punkte}, weil Sie {wahl} gewählt hatten. Bitte den aktuellen Stand prüfen."
    if dq:
        return (f"{punkte}, weil der Start disqualifiziert ist. Die Disqualifikation ist gespeichert; sollen die "
                "Punkte nicht zählen, ist nichts weiter zu tun. Sonst das Häkchen bei „Disqualifiziert“ entfernen "
                "und erneut speichern.")
    return (f"{punkte}, weil ein Abbruch ohne Grund die Punkte sperrt. Zum Eintragen von Punkten einen Grund "
            "wählen.")


@app.route("/teilnehmer/<int:teilnehmer_id>", methods=["GET", "POST"])
@_termin_erforderlich
def ergebnis_erfassen(conn, teilnehmer_id):
    """GET zeigt die Erfassungsseite (vorbelegt mit dem aktuellen DB-Stand), POST prüft und
    speichert (_einzelseite_speichern). Die Seite trägt je Disziplin versteckte "geladen_*"-Felder
    und geladen_status mit dem beim GET sichtbaren Stand (siehe _zeilen_aus_ergebnis/
    templates/ergebnis_erfassen.html) - Grundlage für den Lost-Update-Schutz. Bei Eingabefehlern
    zeigt die Seite die abgeschickten Werte, bei Konflikten Hinweis und aktuellen Stand."""
    teilnehmer = db.get_teilnehmer(conn, teilnehmer_id)
    if teilnehmer is None or teilnehmer.get("keine_teilnahme"):
        abort(404)
    disziplinen = [teilnehmer["disziplin"]] if teilnehmer["art"] == "ED" else db.ALLE_DISZIPLINEN

    fehler = None
    konflikt = None
    meldung = None
    status_formular = None  # abgeschickter Status (dq, abbruch, geladen) bei Neuaufbau, sonst None
    if request.method == "POST":
        form = request.form
        # UX-Test Web 19.11.2026 (D1, B18 überholt): Disqualifiziert und Abbruch auch hier. Ein
        # Formular ohne das versteckte Feld geladen_status (ältere Seite, Skript) lässt den Status
        # unberührt.
        status = _einzelseite_status_lesen(form)
        if status is not None:
            fehler = _status_fehler(status["dq"], status["abbruch"], status["dq_grund"], status["geladen"],
                                    db.neue_po_gilt_fuer_veranstaltung(conn))
        gesperrt = status is not None and _punkte_gesperrt(
            status["dq"], status["abbruch"], neue_po=db.neue_po_gilt_fuer_veranstaltung(conn))
        geladene_werte = _geladene_werte_aus_formular(form, disziplinen)
        werte = {}
        if fehler is None and not gesperrt:  # gesperrt: Punkte ignoriert (wie in der Tabelle)
            werte, fehler = _pruefe_und_parse_formular(form, disziplinen, geladene_werte,
                                                       abbruch=bool(status and status["abbruch"]))
        if fehler is None:
            geschrieben, konflikt_texte = _einzelseite_speichern(
                conn, teilnehmer_id, form, status, werte, geladene_werte)
            verworfen_text = None
            if gesperrt:
                # B2: Punkte eines gesperrten Starts werden ignoriert - das nicht still tun, sondern
                # auf der Seite sagen (statt „Keine Änderungen zu speichern“ in der Liste).
                verworfen_text = _einzelseite_punkte_verworfen_text(
                    conn, teilnehmer_id, form, disziplinen, geladene_werte, status["dq"])
                if verworfen_text:
                    konflikt_texte.append(verworfen_text)
            if not konflikt_texte:
                # UX-Test Web 19.11.2026 (A1): „Bewertungsbogen … öffnen“ speichert zuerst die
                # Eingaben dieser Seite (sonst gingen sie verloren) und öffnet dann den Bogen.
                bogen = form.get("bogen")
                if bogen in disziplinen:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=teilnehmer_id, disziplin=bogen,
                                            von="teilnehmer"))
                return redirect(url_for("teilnehmerliste", gespeichert=teilnehmer_id, aenderung=int(geschrieben)))
            # Konflikt: Seite mit dem aktuellen Stand und dem Hinweis zeigen.
            konflikt = konflikt_texte
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
            meldung = _mit_auch_dq_hinweis(conn, meldung)
            if gesperrt and konflikt_texte == [verworfen_text]:
                # B2: nur die Punkte wurden wegen der Sperre nicht gespeichert - sie bleiben in den
                # Feldern stehen (mit dem beim Laden sichtbaren Stand als geladen_*), damit sie nach dem
                # Entfernen des Häkchens nicht neu eingetippt werden müssen.
                zeilen = _zeilen_aus_formular(form, disziplinen)
            else:
                zeilen = _zeilen_aus_ergebnis(db.get_ergebnis(conn, teilnehmer_id) or {}, disziplinen)
        else:
            # Fehlerfall: Seite mit den gerade abgeschickten (nicht den gespeicherten) Werten
            # neu aufbauen, siehe _zeilen_aus_formular.
            zeilen = _zeilen_aus_formular(form, disziplinen)
            status_formular = status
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
        meldung=meldung,
        dq=dq,
        abbruch=abbruch,
        dq_grund=dq_grund,
        dq_gruende=_DQ_AUSWAHL,
        neue_po=neue_po,
        geladen_status=geladen_status,
        abbruch_gruende=_abbruch_auswahl(neue_po, abbruch, gespeicherter_abbruch),
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie in der Tabelle).
        abbruch_ohne_grund=_ABBRUCH_OHNE_GRUND in (abbruch, gespeicherter_abbruch),
        gesperrt=_punkte_gesperrt(dq, abbruch, neue_po=neue_po),
        status_text=_tabellen_status_text(ergebnis),
        suche_max=db.SUCHE_MAX,
        anzeige_max=db.ANZEIGE_MAX,
    )


# --- Disqualifiziert/Abbruch auf der Seite je Teilnehmer ---------------------------------
#
# UX-Test Web 19.11.2026 (D1, Marco: B18 überholt). Gleiche Regeln wie in der Ergebnistabelle
# (gemeinsame Hilfen unten): ein Abbruch braucht einen Grund („ohne Grund“ nur als Altdatum),
# Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund sperren die Punkte (der Server ignoriert sie), und der
# Status ist eine eigene Einheit mit Lost-Update-Schutz (_einheit_entscheiden). Der beim Laden
# sichtbare Stand steht im versteckten Feld geladen_status („0|“, „1|krankheit“ ...; PO5: mit
# Grund der Disqualifikation steht dessen Code statt der „1“, z. B. „sozialvertraeglichkeit|“).

def _einzelseite_status_text(dq: bool, abbruch: str, dq_grund: str = "") -> str:
    """Inhalt des versteckten Feldes geladen_status: „<DQ-Teil>|<Abbruchcode>“ (siehe _dq_teil)."""
    return f"{_dq_teil(dq, dq_grund)}|{abbruch}"


def _einzelseite_status_lesen(formular) -> dict | None:
    """Abgeschickter Status der Einzelseite oder None, wenn das Formular keinen Status trägt
    (kein Feld geladen_status). geladen ist None, wenn das Feld kaputt ist (dann gilt der Status
    als verändert, wie _geladen_lesen)."""
    roh = _feld_roh(formular, "geladen_status")
    if roh is None:
        return None
    geladen = None
    dq_geladen, trenner, abbruch_geladen = roh.partition("|")
    dq_teil = _dq_teil_lesen(dq_geladen)
    if trenner and dq_teil is not None and _abbruch_code_gueltig(abbruch_geladen):
        geladen = (dq_teil[0], abbruch_geladen, dq_teil[1])
    return {"dq": _feld_zu_text(formular, "dq") == "1", "abbruch": _feld_zu_text(formular, "abbruch"),
            "dq_grund": _feld_zu_text(formular, "dq_grund"), "geladen": geladen, "geladen_roh": roh}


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
    """Disqualifiziert oder (nach alter PO) ein Abbruch ohne Grund sperren die Punkte (der Server
    ignoriert sie). Ab der neuen PO zählt auch ein Abbruch ohne Grund als Teilbewertung, die Punkte
    bleiben bearbeitbar (Marco 15.12.2026, wie db.berechne_auswertung). Weitere Teile eines
    Status-Tupels (DQ-Grund) spielen keine Rolle."""
    return dq or (abbruch == _ABBRUCH_OHNE_GRUND and not neue_po)


def _abbruch_code_gueltig(abbruch: str) -> bool:
    """Darf dieser Abbruchcode in einem Formular oder geladenen Stand stehen? "" (kein Abbruch),
    „ohne Grund“ (Altdatum) oder ein Code der alten bzw. neuen PO (PO4: db.ALLE_ABBRUCH_CODES - ein
    gespeicherter Grund bleibt gültig, auch wenn das Veranstaltungsdatum später verlegt wurde)."""
    return not abbruch or abbruch == _ABBRUCH_OHNE_GRUND or abbruch in db.ALLE_ABBRUCH_CODES


def _dq_teil(dq: bool, dq_grund: str) -> str:
    """DQ-Teil eines geladen-Feldes: „0“, „1“ (disqualifiziert ohne Grund) oder der Code des Grundes
    (PO5). So bleibt das Format für Zeilen ohne Grund unverändert."""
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
        return ("Ein Grund der Disqualifikation gilt nur zusammen mit „Disqualifiziert“ - bitte das Häkchen "
                "setzen oder „ohne Grund“ wählen.")
    return None


def _aenderung_merken(conn, teilnehmer_id: int, bereich: str, commit: bool = True) -> None:
    """Merkt das angemeldete Web-Konto und den Zeitpunkt einer Änderung (UX-Test Web 19.11.2026, B6;
    Anzeige nur für Admins in der Ergebnistabelle). Nach dem eigentlichen Schreiben aufrufen, mit
    demselben `commit` (beim Sammelspeichern ganz oder gar nicht)."""
    db.aenderung_merken(conn, teilnehmer_id, bereich, session.get("benutzername") or "?", commit=commit)


def _dq_zurueckgenommen(ergebnis_vorher: dict, neu: tuple) -> bool:
    """B1: Nimmt der geschriebene Status (Tupel wie _status_tupel) eine gespeicherte Disqualifikation zurück?"""
    return bool(ergebnis_vorher.get("disqualifiziert")) and not neu[0]


def _status_einheit_schreiben(conn, teilnehmer_id: int, neu: tuple, geladen: tuple | None, ergebnis: dict,
                              commit: bool = True, merken: bool = True) -> tuple[bool, str | None, list[int]]:
    """Schreibt den Status (Tupel wie _status_tupel) als eigene Einheit mit Lost-Update-Schutz
    (_einheit_entscheiden). `ergebnis` ist der aktuelle DB-Stand. Liefert (geschrieben, Konflikttext,
    IDs der wegen PO3 mit disqualifizierten weiteren Starts desselben Hundes); diese IDs merkt sich
    die Sitzung auch für den Hinweis (_auch_dq_merken) - außer mit merken=False: dann merkt sich der
    Aufrufer sie selbst, erst nach dem erfolgreichen Commit (Sammelspeichern der Ergebnistabelle)."""
    entscheidung = _wert_entscheiden(neu, geladen, _status_tupel(ergebnis))
    if entscheidung == _SCHREIBEN:
        dq, abbruch, dq_grund = neu
        weitere = db.setze_ergebnis_status(
            conn, teilnehmer_id, dq, bool(abbruch),
            abbruch_grund=abbruch if abbruch in db.ALLE_ABBRUCH_CODES else None,
            dq_grund=dq_grund if dq and dq_grund in db.DQ_GRUENDE else None, commit=commit) or []
        _aenderung_merken(conn, teilnehmer_id, db.BEREICH_STATUS, commit=commit)
        for weitere_id in weitere:
            _aenderung_merken(conn, weitere_id, db.BEREICH_STATUS, commit=commit)
        if merken:
            _auch_dq_merken(weitere)
            if _dq_zurueckgenommen(ergebnis, neu):
                _auch_dq_merken([teilnehmer_id], _DQ_ZURUECK_SCHLUESSEL)
        return True, None, weitere
    if entscheidung == _KONFLIKT:
        return False, ("Disqualifiziert/Abbruch wurde inzwischen von jemand anderem geändert "
                       f"(aktuell: {_tabellen_status_text(ergebnis)}) - Ihre Änderung wurde nicht gespeichert."
                       + _zuletzt_geaendert_text(conn, teilnehmer_id, db.BEREICH_STATUS)), []
    return False, None, []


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
    """Hat jemand anderes die Zeile seit dem Laden gesperrt (Disqualifiziert/Abbruch ohne Grund),
    sind Punkte aus dem alten Stand hinfällig (wie im Desktop: Eingaben verworfen)."""
    return (geladen is not None and _punkte_gesperrt(*aktuell, neue_po=neue_po)
            and not _punkte_gesperrt(*geladen, neue_po=neue_po))


def _punkte_konflikt_text(disziplin: str, suche, anzeige, aktuelle_texte: tuple) -> str:
    """Hinweis, wenn die Punkte einer Disziplin nicht gespeichert wurden, weil sie inzwischen jemand
    anderes geändert hat; `aktuelle_texte` ist der aktuelle Stand als Texte (Suche, Anzeige)."""
    ihre = f"{_wert_zu_text(suche) or '–'}/{_wert_zu_text(anzeige) or '–'}"
    jetzt = f"{aktuelle_texte[0] or '–'}/{aktuelle_texte[1] or '–'}"
    return (f"{disziplin} wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: {jetzt}) - "
            f"Ihre Eingabe {ihre} wurde nicht gespeichert.")


def _gesperrt_konflikt_text(ergebnis: dict, eingaben: list[tuple]) -> str:
    """Funktionstest 12/2026 (F1): Hinweis, wenn Punkte nicht gespeichert wurden, weil jemand anderes
    den Start seit dem Laden gesperrt hat (_extern_gesperrt) - nennt den neuen Status statt geänderter
    Punkte. `ergebnis` ist der aktuelle Stand, `eingaben` die verworfenen (Disziplin, Suche, Anzeige)."""
    ihre = "; ".join(f"{d} {_wert_zu_text(s) or '–'}/{_wert_zu_text(a) or '–'}" for d, s, a in eingaben)
    return (f"Dieser Start wurde inzwischen von jemand anderem geändert (aktuell: {_tabellen_status_text(ergebnis)}) - "
            f"Ihre Punkte ({ihre}) wurden nicht gespeichert.")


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
#     Wert; die übrigen Einheiten und Zeilen sind gespeichert (die Meldung nennt beides).
#   - Disqualifiziert oder (nur nach alter PO) Abbruch ohne Grund sperren die Punkte der Zeile: der
#     Server ignoriert sie (die gespeicherten Punkte bleiben unangetastet). Ein Abbruch braucht einen
#     Grund. Siehe _punkte_gesperrt.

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
    teile = [f"{s},{a}" for s, a in (zustand["punkte"][d] for d in _disziplinen_von(teilnehmer))]
    return "|".join(teile + [_dq_teil(zustand["dq"], zustand["dq_grund"]), zustand["abbruch"]])


def _geladen_lesen(teilnehmer: dict, roh: str | None) -> dict | None:
    """Gegenstück zu _geladen_text. None, wenn das Feld fehlt oder kaputt ist: dann gibt es keine
    Information über den geladenen Stand, und die Zeile gilt als verändert (wie _feld_roh)."""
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
        if name.startswith(("geladen_suche_", "geladen_anzeige_")):
            art, _, disziplin = name[len("geladen_"):].partition("_")
            if self._geladen is None or disziplin not in self._geladen["punkte"]:
                return default
            return self._geladen["punkte"][disziplin][0 if art == "suche" else 1]
        return self._formular.get(f"{name}_{self._id}", default)


def _tabellen_filter() -> dict:
    """Filter aus der Adresse (GET und, über die Adresse des Speicher-Formulars, auch POST)."""
    return {
        "lk": (request.args.get("lk") or "").strip()[:80],
        "nr": (request.args.get("nr") or "").strip()[:10],
        "q": (request.args.get("q") or "").strip()[:80],
    }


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
    ids: list[int] = []
    for name in formular.keys():
        nummer = name[len("geladen_"):]
        if name.startswith("geladen_") and nummer.isascii() and nummer.isdigit() and len(nummer) <= 12:
            if int(nummer) not in ids:
                ids.append(int(nummer))
    return ids


def _tabelle_pruefen(formular, ids: list[int], teilnehmer_je_id: dict, neue_po: bool) -> tuple[dict, dict]:
    """Phase 1 des Speicherns: liest und prüft alle Zeilen. Liefert ({id: Plan}, {id: Fehlertext});
    gespeichert wird nur, wenn es keinen Fehler gibt. `neue_po`: gilt für den Termin die neue PO
    (dann sperrt ein Abbruch ohne Grund die Punkte nicht, _punkte_gesperrt)."""
    plaene: dict[int, dict] = {}
    fehler: dict[int, str] = {}
    for tid in ids:
        t = teilnehmer_je_id[tid]
        disziplinen = _disziplinen_von(t)
        geladen = _geladen_lesen(t, _feld_roh(formular, f"geladen_{tid}"))
        zeile = _ZeilenFormular(formular, tid, geladen)
        dq = _feld_zu_text(formular, f"dq_{tid}") == "1"
        abbruch = _feld_zu_text(formular, f"abbruch_{tid}")
        dq_grund = _feld_zu_text(formular, f"dq_grund_{tid}")
        status_fehler = _status_fehler(dq, abbruch, dq_grund, None if geladen is None else _zustand_status(geladen),
                                       neue_po)
        if status_fehler:
            fehler[tid] = status_fehler
            continue
        werte = None
        geladene_werte = _geladene_werte_aus_formular(zeile, disziplinen)
        if not _punkte_gesperrt(dq, abbruch, neue_po=neue_po):  # sonst sind die Punkte gesperrt (ignoriert)
            werte, text = _pruefe_und_parse_formular(zeile, disziplinen, geladene_werte, abbruch=bool(abbruch))
            if text is not None:
                fehler[tid] = text
                continue
        plaene[tid] = {"zeile": zeile, "geladen": geladen, "geladene_werte": geladene_werte,
                       "status": _status_neu(dq, abbruch, dq_grund), "werte": werte}
    return plaene, fehler


#: Konflikttext einer Tabellenzeile, deren Start eben in DIESEM Speichern über PO3 mit disqualifiziert
#: wurde (Marco 15.12.2026, Punkt 6) - statt des irreführenden „von jemand anderem geändert“.
_EBEN_MIT_DQ_TEXT = ("Dieser Start wurde eben beim Speichern mit disqualifiziert (gleicher Hund, neue "
                     "Prüfungsordnung) - die übrigen Änderungen dieser Zeile wurden nicht gespeichert, bitte prüfen.")


def _status_nach_weitergabe(neu: tuple, geladen: tuple, aktuell: tuple) -> tuple[tuple, tuple]:
    """Status-Einheit einer Zeile, deren Start eben in DIESEM Speichern über PO3 mit disqualifiziert
    wurde (Prüfung 15.12.2026): Unterscheidet sich der aktuelle Stand vom geladenen nur durch diese
    DQ, gilt sie als Teil des geladenen Stands. Ein eingegebener Abbruch wird mit ihr gespeichert; hat
    die Zeile selbst „Disqualifiziert“ (mit eigenem Grund) gesetzt, gilt ihre Eingabe. So wie im
    Desktop und unabhängig davon, ob die Zeile vor oder nach dem auslösenden Start steht. Sonst bleibt
    alles wie es ist (Konflikt, _EBEN_MIT_DQ_TEXT). Liefert (neuer Status, Vergleichsbasis statt `geladen`)."""
    dq_neu, abbruch_neu, _grund_neu = neu
    dq_geladen, abbruch_geladen, _grund_geladen = geladen
    dq_aktuell, abbruch_aktuell, grund_aktuell = aktuell
    if dq_aktuell and not dq_geladen and abbruch_aktuell == abbruch_geladen:
        basis = (True, abbruch_geladen, grund_aktuell)
        return (neu if dq_neu else (True, abbruch_neu, grund_aktuell)), basis
    return neu, geladen


def _tabelle_schreiben(conn, plaene: dict, teilnehmer_je_id: dict, ergebnis_je_id: dict) -> tuple[set, dict]:
    """Phase 2: Konfliktprüfung gegen den aktuellen DB-Stand und Schreiben. Liefert (IDs der
    Zeilen mit geschriebenen Werten, {id: [Konflikttexte]}). Ab _TABELLE_SAMMELSPEICHERN_UEBER
    Zeilen in EINER Transaktion (ganz oder gar nicht), sonst mit einem Commit je Wert. Konflikte einer
    Zeile, die eben in diesem Speichern über PO3 mit disqualifiziert wurde, stehen als
    [_EBEN_MIT_DQ_TEXT] da; ihr Status wird gegen den Stand mit dieser DQ geprüft
    (_status_nach_weitergabe), ein eingegebener Abbruch bleibt also erhalten."""
    gesammelt = len(plaene) > _TABELLE_SAMMELSPEICHERN_UEBER
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    gespeichert: set[int] = set()
    konflikte: dict[int, list[str]] = {}
    eben_mit_dq: set[int] = set()
    nach_commit_merken: list[int] = []
    nach_commit_zurueck: list[int] = []  # B1: zurückgenommene Disqualifikationen (Sammelspeichern)
    # Nur Zeilen, die beim Bearbeiten SCHON mit disqualifiziert waren: ihre Konflikte kommen aus der
    # Weitergabe. Eine früher bearbeitete Zeile behält ihre Texte (z. B. ein echter fremder Punktekonflikt).
    nach_weitergabe: set[int] = set()
    for tid, plan in plaene.items():
        if tid in eben_mit_dq:
            nach_weitergabe.add(tid)
        t = teilnehmer_je_id[tid]
        aktuell_ergebnis = ergebnis_je_id.get(tid) or {}
        aktuell = _ergebnis_zustand(t, aktuell_ergebnis)
        geladen = plan["geladen"]
        meldungen = konflikte.setdefault(tid, [])

        geladen_status = None if geladen is None else _zustand_status(geladen)
        status_neu, status_basis = plan["status"], geladen_status
        if tid in eben_mit_dq and geladen_status is not None:
            status_neu, status_basis = _status_nach_weitergabe(status_neu, geladen_status, _status_tupel(aktuell_ergebnis))
        status_geschrieben, status_konflikt, weitere = _status_einheit_schreiben(
            conn, tid, status_neu, status_basis, aktuell_ergebnis, commit=not gesammelt, merken=not gesammelt)
        if status_geschrieben:
            gespeichert.add(tid)
        if status_konflikt:
            meldungen.append(status_konflikt)
        # PO3: mit disqualifizierte Starts desselben Hundes haben jetzt einen neuen Stand; spätere Zeilen
        # dieses Formulars werden gegen ihn geprüft, nicht gegen den Stand vor dem Speichern.
        for weitere_id in weitere:
            ergebnis_je_id[weitere_id] = db.get_ergebnis(conn, weitere_id) or {}
        eben_mit_dq.update(weitere)
        # Sammelspeichern: der Hinweis „Auch disqualifiziert“ wird erst nach dem Commit gemerkt, damit
        # ein gescheitertes (zurückgerollte) Speichern ihn nicht auf der Folgeseite zeigt.
        if gesammelt:
            nach_commit_merken.extend(weitere)
            if status_geschrieben and _dq_zurueckgenommen(aktuell_ergebnis, status_neu):
                nach_commit_zurueck.append(tid)

        if plan["werte"] is None:
            continue  # Punkte gesperrt: ignoriert, die gespeicherten Punkte bleiben
        extern_gesperrt = _extern_gesperrt(geladen_status, _zustand_status(aktuell), neue_po)
        verworfen: list[tuple] = []  # F1: wegen fremder Sperre nicht gespeicherte Punkte
        for disziplin, (suche, anzeige) in plan["werte"].items():
            aktuelle_texte = aktuell["punkte"][disziplin]
            spalte_suche, spalte_anzeige = db.DISZIPLIN_SPALTEN[disziplin]
            entscheidung = _einheit_entscheiden(
                unveraendert=_disziplin_unveraendert(plan["zeile"], disziplin, plan["geladene_werte"]),
                schon_gleich=(suche, anzeige) == (aktuell_ergebnis.get(spalte_suche), aktuell_ergebnis.get(spalte_anzeige)),
                geladen_bekannt=geladen is not None,
                aktuell_wie_geladen=geladen is not None and aktuelle_texte == geladen["punkte"].get(disziplin),
            )
            if entscheidung != _UEBERSPRINGEN and extern_gesperrt:
                verworfen.append((disziplin, suche, anzeige))
            elif entscheidung == _SCHREIBEN:
                db.eintragen_ergebnis(conn, tid, disziplin, suche, anzeige, commit=not gesammelt)
                _aenderung_merken(conn, tid, disziplin, commit=not gesammelt)
                gespeichert.add(tid)
            elif entscheidung == _KONFLIKT:
                meldungen.append(_punkte_konflikt_text(disziplin, suche, anzeige, aktuelle_texte)
                                 + _zuletzt_geaendert_text(conn, tid, disziplin))  # W16
        if verworfen:
            meldungen.append(_gesperrt_konflikt_text(aktuell_ergebnis, verworfen)
                             + _zuletzt_geaendert_text(conn, tid, db.BEREICH_STATUS))
    if gesammelt:
        conn.commit()
        _auch_dq_merken(nach_commit_merken)
        _auch_dq_merken(nach_commit_zurueck, _DQ_ZURUECK_SCHLUESSEL)
    for tid in nach_weitergabe & konflikte.keys():
        if konflikte[tid]:
            konflikte[tid] = [_EBEN_MIT_DQ_TEXT]
    return gespeichert, {tid: m for tid, m in konflikte.items() if m}


def _tabellenzeile(t: dict, ergebnis: dict, formular=None, fehler: str | None = None, konflikt: list[str] | None = None,
                   *, neue_po: bool) -> dict:
    """Eine Tabellenzeile fürs Template. Mit `formular` (Neuaufbau nach einem Validierungsfehler)
    stammen Eingaben, Häkchen und Auswahl aus den abgeschickten Werten, das versteckte Feld
    geladen_<id> UNVERÄNDERT aus dem Formular (der ursprünglich geladene Stand, siehe
    _zeilen_aus_formular); sonst alles aus der Datenbank. Status und Abbruch-Optionen zeigen
    immer den gespeicherten Stand. `neue_po`: Abbruchgründe und Sperre der Punkte nach der neuen PO."""
    zustand = _ergebnis_zustand(t, ergebnis)
    geladen = _geladen_text(t, zustand)
    dq, abbruch, dq_grund = _zustand_status(zustand)
    punkte = dict(zustand["punkte"])
    if formular is not None:
        zeile = _ZeilenFormular(formular, t["id"], None)
        geladen = _feld_roh(formular, f"geladen_{t['id']}") or ""
        dq = _feld_zu_text(formular, f"dq_{t['id']}") == "1"
        abbruch = _feld_zu_text(formular, f"abbruch_{t['id']}")
        dq_grund = _feld_zu_text(formular, f"dq_grund_{t['id']}")
        for disziplin in punkte:
            punkte[disziplin] = _disziplin_text_werte(zeile, disziplin)
    gesperrt = _punkte_gesperrt(dq, abbruch, neue_po=neue_po)
    return {
        "id": t["id"],
        "teilnehmer": t,
        "label": db.leistungsklasse_label(t),
        "geladen": geladen,
        "punkte": [
            {"disziplin": d, "aktiv": d in punkte,
             "suche": punkte[d][0] if d in punkte else "", "anzeige": punkte[d][1] if d in punkte else ""}
            for d in db.ALLE_DISZIPLINEN
        ],
        "dq": dq,
        "abbruch": abbruch,
        "dq_grund": dq_grund,
        "abbruch_gruende": _abbruch_auswahl(neue_po, abbruch, zustand["abbruch"]),
        "gesperrt": gesperrt,
        # „ohne Grund“ gibt es nur als Altdatum und wird nur dann angeboten (wie im Desktop).
        "abbruch_ohne_grund": abbruch == _ABBRUCH_OHNE_GRUND or zustand["abbruch"] == _ABBRUCH_OHNE_GRUND,
        "status": _tabellen_status_text(ergebnis),
        "fehler": fehler,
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


def _tabellen_fehlermeldung(fehler_je_id: dict[int, str], sichtbare: list[dict]) -> Markup:
    """UX-Test Web 12/2026 (W2): obere Meldung bei Fehlerzeilen mit Sprungmarken (#zeile-<id>, ohne Skript)
    zu jeder Fehlerzeile, in der Reihenfolge der Tabelle: „Start-Nr. 32“, ohne Startnummer der Name.
    Gespeichert wird weiterhin nichts (W3: alles oder nichts)."""
    sprungmarken = [Markup('<a href="#zeile-{}">{}</a>').format(
        t["id"], f"Start-Nr. {t['startnummer']}" if t.get("startnummer") else f"{t['nachname']}, {t['vorname']}")
        for t in sichtbare if t["id"] in fehler_je_id]
    zeilen = Markup(" Zur Zeile: {}.").format(Markup(", ").join(sprungmarken)) if sprungmarken else ""
    return Markup("Es wurde nichts gespeichert: {} mit Fehlern (rot markiert).{} Alle Eingaben stehen noch in "
                  "der Tabelle.").format(_anzahl(len(fehler_je_id), "Zeile", "Zeilen"), zeilen)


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
    konflikte: dict[int, list[str]] = {}
    formular = None
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)

    if request.method == "POST":
        # Maßgeblich sind alle teilnehmenden Teilnehmer dieses Termins, nicht nur die sichtbaren:
        # eine abgeschickte ID, die es hier nicht (mehr) gibt, wird ignoriert.
        teilnehmer_je_id = {t["id"]: t for t in db.list_teilnehmer(conn, nur_teilnehmende=True)}
        abgeschickt = _zeilen_ids_aus_formular(request.form)
        ids = [tid for tid in abgeschickt if tid in teilnehmer_je_id]
        ignoriert = len(abgeschickt) - len(ids)
        plaene, fehler_je_id = _tabelle_pruefen(request.form, ids, teilnehmer_je_id, neue_po)
        if fehler_je_id:
            # Der Text mit den Sprungmarken zu den Fehlerzeilen (W2) entsteht unten, wenn die Reihenfolge der
            # sichtbaren Zeilen feststeht.
            formular = request.form
        else:
            gespeichert, konflikte = _tabelle_schreiben(conn, plaene, teilnehmer_je_id, db.ergebnisse_je_teilnehmer(conn))
            if not konflikte and not ignoriert:
                # UX-Test Web 19.11.2026 (C3): „Bogen“ ist ein Absendeknopf dieses Formulars - erst
                # speichern, dann den Bogen öffnen (vorher gingen nicht gespeicherte Eingaben verloren).
                bogen = _bogen_ziel(request.form.get("bogen"), teilnehmer_je_id)
                if bogen is not None:
                    return redirect(url_for("bewertungsbogen", teilnehmer_id=bogen[0], disziplin=bogen[1],
                                            **{k: v for k, v in filter_.items() if v}))
                return redirect(url_for("ergebnistabelle", gespeichert=len(gespeichert), **{
                    k: v for k, v in filter_.items() if v}))
            # Funktionstest 12/2026 (B4): statt „Gespeichert: 0 Teilnehmer.“ - mit Konflikten wurde
            # durchaus etwas geändert, nur nicht gespeichert.
            if gespeichert:
                teile = [_gespeichert_text(len(gespeichert))]
            else:
                teile = ["Nichts gespeichert." if konflikte else "Keine Änderungen zu speichern."]
                meldung_warnung = bool(konflikte)  # W5: gelb statt grün, wenn wirklich nichts gespeichert wurde
            if konflikte:
                fremd = [tid for tid, texte in konflikte.items() if texte != [_EBEN_MIT_DQ_TEXT]]
                if fremd:
                    bei = _anzahl(len(fremd), "Teilnehmer", "Teilnehmern")
                    fehlermeldung = (f"Bei {bei} wurde inzwischen von jemand anderem etwas "
                                     "geändert; diese Werte wurden NICHT überschrieben (gelb markiert, die Tabelle "
                                     "zeigt den aktuellen Stand).")
                else:
                    fehlermeldung = ""
                eben = len(konflikte) - len(fremd)
                if eben:
                    fehlermeldung = (fehlermeldung + " " if fehlermeldung else "") + (
                        f"{_anzahl(eben, 'Start wurde', 'Starts wurden')} eben mit disqualifiziert (gleicher Hund); "
                        "die übrigen Änderungen dort wurden nicht gespeichert (gelb markiert).")
                if request.form.get("bogen"):
                    fehlermeldung += " Der Bewertungsbogen wurde deshalb nicht geöffnet - bitte erst prüfen."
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
    # UX-Test Web 19.11.2026 (B6): nur Admins sehen, welches Konto wann zuletzt eingetragen hat.
    aenderungen = db.aenderungen_lesen(conn) if session.get("ist_admin") else {}
    sichtbare = _tabellen_teilnehmer(conn, filter_)
    zeilen = []
    for t in sichtbare:
        eigenes_formular = formular if formular is not None and f"geladen_{t['id']}" in formular else None
        zeilen.append(_tabellenzeile(
            t, ergebnis_je_id.get(t["id"]) or {}, eigenes_formular,
            fehler=fehler_je_id.get(t["id"]), konflikt=konflikte.get(t["id"]), neue_po=neue_po,
        ))
        zeilen[-1]["zuletzt"], zeilen[-1]["zuletzt_einzeln"] = _zuletzt_texte(aenderungen.get(t["id"]))
        # Der Knopf „Bogen“ je aktiver Disziplin ist seit UX-Test Web 19.11.2026 (C3) ein Absendeknopf
        # (siehe _bogen_ziel); der Filter hängt an der Adresse des Speicher-Formulars.
    if fehler_je_id:
        fehlermeldung = _tabellen_fehlermeldung(fehler_je_id, sichtbare)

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
    # W12 (UX-Test Web 12/2026): `dq` - die Gesamtpunktzahl steht da, wird aber nicht gewertet.
    return {"gesamt": gesamt, "status": _tabellen_status_text(ergebnis), "wertnote": wertnote,
            "wertnote_hinweis": hinweis, "teilbewertung": None, "dq": bool(ergebnis.get("disqualifiziert"))}


def _weitere_dq_starts(conn, teilnehmer_id: int, ergebnis: dict, disziplin: str) -> list[Markup]:
    """W13 (UX-Test Web 12/2026, Marco: beim Anzeigen ermitteln, kein neues Feld): ist dieser Start
    disqualifiziert, die weiteren, ebenfalls disqualifizierten teilnehmenden Starts desselben Hundes
    (db.weitere_starts_des_hundes) als Links zu ihrem Bogen. Welcher Start die Disqualifikation ausgelöst
    hat, ist nicht gespeichert - der Hinweis steht deshalb bei allen Starts des Hundes. Nur nach der neuen
    PO (Marco 16.12.2026): nach der alten wird eine DQ nicht übertragen, der Satz klänge danach."""
    if not ergebnis.get("disqualifiziert") or not db.neue_po_gilt_fuer_veranstaltung(conn):
        return []
    verweise = []
    for weitere_id in db.weitere_starts_des_hundes(conn, teilnehmer_id):
        if not (db.get_ergebnis(conn, weitere_id) or {}).get("disqualifiziert"):
            continue
        t = db.get_teilnehmer(conn, weitere_id)
        if t is not None:
            verweise.append(_start_verweis(t, disziplin))
    return verweise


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
        return False, ("Die Notiz wurde inzwischen von jemand anderem geändert - Ihre Änderung wurde nicht "
                       "gespeichert (die Seite zeigt die aktuelle Notiz)."
                       + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
    return False, None


def _skizze_gespeichert(ergebnis: dict, disziplin: str) -> tuple:
    """Gespeicherte Skizzen-Angabe der Disziplin als (Position, Kammer) (Kammer None außer Behältnis)."""
    werte = tuple(ergebnis.get(s) for s in db.skizzen_spalten(disziplin))
    return werte + (None,) * (2 - len(werte))


def _skizze_text_fuer_formular(werte: tuple) -> str:
    """(Position, Kammer) als Text des versteckten Feldes geladen_skizze_<id>, z. B. „3,“."""
    return ",".join("" if w is None else str(w) for w in werte)


def _skizze_geladen(roh: str | None, disziplin: str, stufe) -> tuple | None:
    """Liest geladen_skizze_<id>; fehlt es oder ist es kaputt, None (= Stand unbekannt)."""
    if roh is None or roh.count(",") != 1:
        return None
    try:
        return db.pruefe_skizze(disziplin, stufe, *roh.split(","))
    except ValueError:
        return None


def _bogen_skizze_schreiben(conn, teilnehmer_id: int, disziplin: str, neu: tuple, geladen: tuple | None,
                            ergebnis: dict) -> tuple[bool, str | None]:
    """Speichert die Skizzen-Angabe wie _bogen_notiz_schreiben (gleiche Lost-Update-Regel)."""
    entscheidung = _wert_entscheiden(neu, geladen, _skizze_gespeichert(ergebnis, disziplin))
    if entscheidung == _SCHREIBEN:
        try:
            db.setze_skizze(conn, teilnehmer_id, disziplin, *neu)
        except ValueError as fehler:
            return False, f"Die Position des Gegenstands wurde nicht gespeichert: {fehler}"
        _aenderung_merken(conn, teilnehmer_id, disziplin)
        return True, None
    if entscheidung == _KONFLIKT:
        return False, ("Die Position des Gegenstands wurde inzwischen von jemand anderem geändert - Ihre "
                       "Änderung wurde nicht gespeichert (die Seite zeigt die aktuelle Angabe)."
                       + _zuletzt_geaendert_text(conn, teilnehmer_id, disziplin))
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


def _naechster_start(conn, teilnehmer_id: int, disziplin: str, filter_: dict) -> int | None:
    """ID des nächsten Starts derselben Disziplin für „Speichern, nächster Start“ (Marco
    21.11.2026): der nächste teilnehmende Teilnehmer in der Reihenfolge der Tabelle (nach
    Startnummer, ohne Startnummer am Ende), der diese Disziplin hat - bewertet oder nicht. Kam der
    Bogen aus einer gefilterten Tabelle (lk, nr, q in `filter_`), wird innerhalb dieses Filters
    geblättert (Marco 21.11.2026: „was der Richter gerade sieht“). None nach dem letzten."""
    tabellen_filter = {schluessel: filter_.get(schluessel, "") for schluessel in ("lk", "nr", "q")}
    reihe = [t["id"] for t in _tabellen_teilnehmer(conn, tabellen_filter) if disziplin in _disziplinen_von(t)]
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
    „disqualifiziert“, „Abbruch“ oder „bereits bewertet“ (Suche und Anzeige dieser Disziplin gespeichert)."""
    if naechster is None:
        return None
    ergebnis = db.get_ergebnis(conn, naechster["id"]) or {}
    if ergebnis.get("disqualifiziert"):
        return "disqualifiziert"
    if ergebnis.get("abbruch"):
        return "Abbruch"
    if db.disziplin_punkte(ergebnis, disziplin) is not None:
        return "bereits bewertet"
    return None


def _letzter_start_hinweis() -> str:
    """Zusatz zur Bestätigung, wenn „Speichern, nächster Start“ beim letzten Start der Disziplin
    zurückgeführt hat (?letzter=1); sonst leer."""
    return " Das war der letzte Start in dieser Disziplin." if request.args.get("letzter") == "1" else ""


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
    formular = None
    meldung = None
    punkte_behalten = None  # W11: wegen der Sperre nicht gespeicherte Punkte, die im Feld stehen bleiben
    punkte_geladen_alt = None  # W11: die beim Laden sichtbaren Punkte dieser Disziplin (Lost-Update-Schutz)
    neue_po = db.neue_po_gilt_fuer_veranstaltung(conn)
    # W8 (UX-Test Web 12/2026): die anderen Disziplinen desselben Dreikampf-Starts.
    andere_disziplinen = [d for d in _disziplinen_von(teilnehmer) if d != disziplin]
    if request.method == "POST":
        form = request.form
        plaene, fehler_je_id = _tabelle_pruefen(form, [teilnehmer_id], {teilnehmer_id: sicht}, neue_po)
        fehler = fehler_je_id.get(teilnehmer_id)
        notiz_neu = _notiz_text(form.get(notiz_feld)) if notiz_feld in form else None
        if fehler is None and notiz_neu is not None and len(notiz_neu) > db.NOTIZ_MAX:
            fehler = f"Die Notiz ist zu lang: höchstens {db.NOTIZ_MAX} Zeichen sind möglich."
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
                fehler = fehler or f"Position des Gegenstands: {skizzen_fehler}"
        if fehler is not None:
            formular = form  # nichts gespeichert, alle Eingaben bleiben stehen
        else:
            gespeichert, konflikte = _tabelle_schreiben(
                conn, plaene, {teilnehmer_id: sicht}, {teilnehmer_id: db.get_ergebnis(conn, teilnehmer_id) or {}})
            konflikt_texte = list(konflikte.get(teilnehmer_id, []))
            geschrieben = teilnehmer_id in gespeichert
            plan = plaene[teilnehmer_id]
            if plan["werte"] is None:
                # W11: Die Felder sind seit 12/2026 nicht mehr `readonly` (Rücknahme und Punkte in einem
                # Schritt); Punkte eines gesperrten Starts ignoriert der Server - das sagt er wie auf der
                # Einzelseite (B2), statt „Gespeichert“ zu melden.
                verworfen_text = _einzelseite_punkte_verworfen_text(
                    conn, teilnehmer_id, plan["zeile"], [disziplin], plan["geladene_werte"], plan["status"][0])
                if verworfen_text:
                    konflikt_texte.append(verworfen_text)
                    punkte_behalten = _disziplin_text_werte(plan["zeile"], disziplin)
                    if plan["geladen"] is not None:
                        punkte_geladen_alt = plan["geladen"]["punkte"].get(disziplin)
            if notiz_neu is not None:
                notiz_geschrieben, notiz_konflikt = _bogen_notiz_schreiben(
                    conn, teilnehmer_id, disziplin, notiz_neu, form.get(notiz_geladen_feld),
                    db.get_ergebnis(conn, teilnehmer_id) or {})
                geschrieben = geschrieben or notiz_geschrieben
                if notiz_konflikt:
                    konflikt_texte.append(notiz_konflikt)
            if skizze_neu is not None:
                skizze_geschrieben, skizze_konflikt = _bogen_skizze_schreiben(
                    conn, teilnehmer_id, disziplin, skizze_neu,
                    _skizze_geladen(form.get(skizze_geladen_feld), disziplin, teilnehmer["stufe"]),
                    db.get_ergebnis(conn, teilnehmer_id) or {})
                geschrieben = geschrieben or skizze_geschrieben
                if skizze_konflikt:
                    konflikt_texte.append(skizze_konflikt)
            if not konflikt_texte:
                if form.get("weiter") == "tabelle":  # „Speichern und zurück …“
                    return redirect(_bogen_ruecksprung(von, teilnehmer_id, filter_, geschrieben))
                if form.get("weiter") == "naechster":  # „Speichern, nächster Start“ (Marco 21.11.2026)
                    naechster = _naechster_start(conn, teilnehmer_id, disziplin, filter_)
                    if naechster is None:  # letzter Start: zurück, woher der Bogen kam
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
            konflikt = konflikt_texte
            if geschrieben:
                meldung = "Die übrigen Eingaben wurden gespeichert."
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
    zeile = _tabellenzeile(sicht, ergebnis, formular, fehler=fehler, konflikt=konflikt, neue_po=neue_po)
    if punkte_behalten is not None:
        # W11: wie die Einzelseite (B2) - die nicht gespeicherten Punkte bleiben im Feld. Im versteckten
        # geladenen Stand steht der Status aus der Datenbank (der ist gespeichert), für die Punkte dieser
        # Disziplin aber weiter der beim Laden sichtbare Stand: hat inzwischen jemand anderes Punkte
        # gespeichert, meldet das nächste Speichern einen Konflikt, statt sie still zu überschreiben.
        for p in zeile["punkte"]:
            if p["disziplin"] == disziplin:
                p["suche"], p["anzeige"] = punkte_behalten
        if punkte_geladen_alt is not None:
            zustand = _ergebnis_zustand(sicht, ergebnis)
            zustand["punkte"][disziplin] = punkte_geladen_alt
            zeile["geladen"] = _geladen_text(sicht, zustand)
    gespeicherte_notiz = _notiz_text(ergebnis.get(db.NOTIZ_SPALTEN[disziplin]))
    if formular is not None:
        notiz = (formular.get(notiz_feld) or "")
        notiz_geladen = _feld_roh(formular, notiz_geladen_feld) or ""
    else:
        notiz = notiz_geladen = gespeicherte_notiz
    # Skizze (B21): bei einem Fehler bleiben die Eingaben stehen, sonst der gespeicherte Stand.
    skizze_gespeichert = _skizze_gespeichert(ergebnis, disziplin)
    if formular is not None:
        skizze_wahl = (formular.get(position_feld) or "", formular.get(kammer_feld) or "")
        skizze_geladen = _feld_roh(formular, skizze_geladen_feld) or ""
    else:
        skizze_wahl = tuple("" if w is None else str(w) for w in skizze_gespeichert)
        skizze_geladen = _skizze_text_fuer_formular(skizze_gespeichert)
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
        verleitung=db.verleitungen(neue_po).get((disziplin, teilnehmer["stufe"])),  # PO6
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
        weitere_dq=_weitere_dq_starts(conn, teilnehmer_id, ergebnis, disziplin),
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


@app.errorhandler(HTTPException)
def _http_fehler(fehler):
    """Unter /api/ immer JSON {"fehler": ...} statt der HTML-Fehlerseite; für alle übrigen
    Pfade bleibt das Verhalten unverändert (die Ausnahme selbst ist die Antwort)."""
    if not request.path.startswith("/api/"):
        return fehler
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


def _login_schluessel(benutzername: str) -> list[str]:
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

    schluessel = _login_schluessel(benutzername)
    wartezeit = _login_wartezeit(schluessel)
    if wartezeit:
        return _api_fehler(
            "Zu viele fehlgeschlagene Anmeldungen - bitte später erneut versuchen.", 429,
            Retry_After=str(wartezeit),
        )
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
    "datum": "JJJJ-MM-TT"|null, "anzahl_teilnehmer": int}, ...]}."""
    termine = db.liste_termine_postgres(_postgres_verbindung())
    return jsonify({"termine": [_termin_json(t) for t in termine]})


@api.post("/termine")
@_api_admin_erforderlich
def api_termin_veroeffentlichen():
    """POST /api/termine - veröffentlicht eine Termin-Datei (gleiche Logik wie
    admin_termin_veroeffentlichen).

    Anfrage: multipart/form-data mit dem Feld "sqlite_datei" (Dateiname endet auf .sqlite,
    höchstens _API_MAX_UPLOAD_BYTES = 100 MB).
    Antwort 201: {"termin": {"schema_name", "verein", "ort", "datum", "anzahl_teilnehmer"},
    "dublette_hinweis": str|null} - der Hinweis (gleicher Verein und Datum bereits
    veröffentlicht) blockiert nicht.
    Fehler: 400 (Datei fehlt, falsche Endung, keine gültige SHS-Termin-Datei),
    413 (zu groß), 500 (Serverfehler beim Veröffentlichen)."""
    request.max_content_length = _API_MAX_UPLOAD_BYTES
    if request.content_length is not None and request.content_length > _API_MAX_UPLOAD_BYTES:
        abort(413)
    datei = request.files.get("sqlite_datei")  # wirft 413, wenn der Upload das Limit sprengt
    if not datei or not datei.filename:
        return _api_fehler("Bitte eine .sqlite-Termin-Datei im Feld sqlite_datei senden.", 400)
    if not datei.filename.lower().endswith(".sqlite"):
        return _api_fehler("Das ist keine .sqlite-Termin-Datei.", 400)

    conn = _postgres_verbindung()
    temp_pfad = _hochgeladene_termin_datei_speichern(datei)
    try:
        try:
            sqlite_conn = db.init_db(temp_pfad)
        except sqlite3.Error:
            return _api_fehler("Diese Datei ist keine gültige SHS-Termin-Datei.", 400)
        try:
            dublette_hinweis = _dublette_hinweis_pruefen(conn, db.get_veranstaltung(sqlite_conn))
            termin = db.exportiere_termin_nach_postgres(sqlite_conn, conn)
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


@api.get("/termine/<schema_name>/ergebnisse")
@_api_admin_erforderlich
def api_termin_ergebnisse(schema_name):
    """GET /api/termine/<schema_name>/ergebnisse - Teilnehmer und Web-Ergebnisse eines
    Termins, so dass der Desktop importiere_ergebnisse_nach_startnummer (db_sync.py) ohne
    zweite Datenbankverbindung ausführen kann.

    Antwort 200: {"teilnehmer": [ {"startnummer": int|null, "nachname": str,
    "vorname": str, "rufname_hund": str, "art": "ED"|"DK", "stufe": 1|2|3,
    "disziplin": "Trümmerfeld"|"Flächensuche"|"Behältnisstrecke"|null,
    "ergebnis": {...}|null}, ... ]}, sortiert nach Startnummer.
    "ergebnis" enthält alle Spalten der Tabelle ergebnisse: teilnehmer_id (Web-seitige ID,
    für den Desktop ohne Bedeutung), suche_truemmerfeld, anzeige_truemmerfeld,
    suche_flaechensuche, anzeige_flaechensuche, suche_behaeltnis, anzeige_behaeltnis
    (je int|null), disqualifiziert, abbruch (0/1), abbruch_grund (str|null, Code der alten PO),
    abbruch_grund_neu (str|null, Code nur der neuen PO wie „fehlverhalten“, PO4), dq_grund (str|null,
    Grund der Disqualifikation, PO5),
    stechen_sieger (0/1), notiz_truemmerfeld/_flaechensuche/_behaeltnis (str|null),
    position_truemmerfeld/_flaechensuche/_behaeltnis und kammer_behaeltnis (int|null, Skizze B21);
    null, falls zum Teilnehmer keine Ergebniszeile existiert.
    Fehler: 404 (Schema-Name ungültig oder kein veröffentlichter Termin)."""
    conn = _postgres_verbindung()
    try:
        db._pruefe_schema_name(schema_name)
    except ValueError:
        return _api_fehler("Termin nicht gefunden.", 404)
    if schema_name not in {t.schema_name for t in db.liste_termine_postgres(conn)}:
        return _api_fehler("Termin nicht gefunden.", 404)
    db.oeffne_termin_postgres(conn, schema_name)
    teilnehmer = []
    for t in db.list_teilnehmer(conn):
        ergebnis = db.get_ergebnis(conn, t["id"])
        teilnehmer.append({
            "startnummer": t.get("startnummer"),
            "nachname": t.get("nachname"),
            "vorname": t.get("vorname"),
            "rufname_hund": t.get("rufname_hund"),
            "art": t.get("art"),
            "stufe": t.get("stufe"),
            "disziplin": t.get("disziplin"),
            "ergebnis": None if ergebnis is None else {k: _json_wert(v) for k, v in ergebnis.items()},
        })
    return jsonify({"teilnehmer": teilnehmer})


app.register_blueprint(api)


if __name__ == "__main__":
    # Nur für lokale Tests/Entwicklung - der echte Einsatz am Prüfungstag läuft über
    # einen WSGI-Server (z.B. waitress/gunicorn) innerhalb des geplanten Podman-Containers,
    # nicht über den eingebauten Flask-Entwicklungsserver. Ohne HTTPS-Proxy davor wäre ein
    # Secure-Cookie nie anmeldbar: der Entwicklungsserver setzt es deshalb auf "aus", außer
    # SHS_WEB_COOKIE_SECURE ist ausdrücklich gesetzt.
    if "SHS_WEB_COOKIE_SECURE" not in os.environ:
        app.config["SESSION_COOKIE_SECURE"] = False
    app.run(host="0.0.0.0", port=5000, debug=False)
