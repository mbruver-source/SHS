"""Flask-Anwendung der Web-Version: Einstellungen, Geheimnisse, CSRF-Schutz, Schutz-Header, Datenbankverbindung und
Anmeldeprüfung je Anfrage.

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import os
import secrets
import time
from datetime import datetime, timedelta, timezone
from functools import wraps

from flask import Flask, abort, g, redirect, request, session, url_for
from werkzeug.datastructures import MultiDict

import db
from version import VERSION
from app_web_regeln import _EINGABEN_MAX_BYTES, _TABELLE_MAX_FORMULARBYTES, _TABELLE_MAX_FORMULARFELDER, _deutsche_zeit


app = Flask("app_web")  # Ordner und Protokollname wie vor der Aufteilung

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
