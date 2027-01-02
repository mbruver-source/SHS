"""Anmeldung, Terminwahl und die Seiten der Administratoren: Benutzer, Termine veröffentlichen, zurückholen und löschen.

Teil der Web-Version; Reihenfolge und Überblick der Module stehen in app_web.py."""

from __future__ import annotations

import io
import os
import re
import secrets
import sqlite3
import time
from contextlib import suppress

from flask import abort, redirect, render_template, request, send_file, session, url_for
from werkzeug.utils import secure_filename

import db
from app_web_regeln import (
    _EINGABEN_FELD, _FILTER_FELD, _LOESCHEN_STAND, _NICHT_GEOEFFNET, _dublette_hinweis_pruefen, _eingaben_ausgepackt,
    _gekuerzt, _hochgeladene_termin_datei_speichern, _listen_zeilen, _loeschen_pruefwert, _termin_datei_oeffnen,
    _zaehlstand,
)
from app_web_basis import (
    _admin_erforderlich, _aktueller_benutzer_oder_redirect, _ausstehende_downloads, _login_erforderlich,
    _postgres_verbindung, app,
)
from app_web_ablauf import (
    _anmeldeseite_mit_eingaben, _eingaben_auspacken, _eingaben_zurueck, _tabellen_filter, _termin_setzen,
)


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

#: Rückmeldung je Seite: Eine Meldung zu einem Konto darf nicht auf „Termine verwalten“ erscheinen und umgekehrt.
_LOESCHMELDUNG_TERMIN = "loeschmeldung_termin"
_LOESCHMELDUNG_BENUTZER = "loeschmeldung_benutzer"


def _loeschen_bestaetigt() -> bool:
    return request.form.get(_LOESCHEN_BESTAETIGT) == "1"


def _loeschmeldung_merken(schluessel: str, text: str, fehler: bool = False) -> None:
    """Merkt die Rückmeldung für die nächste Seite in der Sitzung: Der gelöschte Eintrag steht nicht mehr in der
    Datenbank, und Text aus der Adresse zeigt die Seite nie an."""
    session[schluessel] = [text, fehler]


def _loeschmeldung_holen(schluessel: str) -> tuple[str | None, bool]:
    """(Text, Fehler?) der gemerkten Rückmeldung, einmalig."""
    text, fehler = session.pop(schluessel, None) or (None, False)
    return text, fehler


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

@app.route("/admin/termine")
@_admin_erforderlich
def admin_termine():
    conn = _postgres_verbindung()
    text, ist_fehler = _loeschmeldung_holen(_LOESCHMELDUNG_TERMIN)
    return render_template("admin_termine.html", termine=db.liste_termine_postgres(conn),
                           geloescht_meldung=None if ist_fehler else text, fehler=text if ist_fehler else None)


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
