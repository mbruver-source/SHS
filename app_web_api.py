"""Schnittstelle /api/ für das Desktop-Programm (nur Administratoren).

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import os
import re
import sqlite3
import time
import threading
from datetime import date, datetime
from functools import wraps

from flask import Blueprint, abort, jsonify, request
from itsdangerous import BadSignature, URLSafeTimedSerializer

import db
from version import VERSION
from app_web_regeln import (
    _dublette_hinweis_pruefen, _hochgeladene_termin_datei_speichern, _loeschen_pruefwert, _termin_datei_oeffnen,
)
from app_web_basis import _postgres_verbindung, _unzulaessige_zeichen, app
from app_web_ablauf import _api_fehler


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
