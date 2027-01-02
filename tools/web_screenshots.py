"""Nimmt die Bilder der Web-Version fürs Handbuch auf (docs/bilder/handbuch_web_*.png).

    python tools/web_screenshots.py                     # alle Bilder nach docs/bilder
    python tools/web_screenshots.py --liste             # Namen und Größen, ohne Aufnahme
    python tools/web_screenshots.py --nur handbuch_web_dq_bestaetigen --ziel C:\\temp\\bilder

Die Schalter sind dieselben wie bei tools/screenshots.py (auch --pruefungstag). Die Fenster der Web-Anbindung am PC
(handbuch_web_verbindung, handbuch_web_bericht) nimmt tools/screenshots.py auf.

Die Web-Oberfläche läuft dafür im Prozess selbst, mit einer temporären SQLite-Termin-Datei statt PostgreSQL
(dieselben Ersatzfunktionen wie in test_app_web.py) und Demo-Daten aus tools/screenshots.py. Die Seiten werden
über den Flask-Testclient abgerufen (angemeldet als Administrator bzw. als Konto „richterin.a“ mit der Rolle
„eintragen“), als HTML zwischengespeichert und dann von Microsoft Edge (headless) als PNG aufgenommen, mehrere
gleichzeitig. Es wird nichts im Netz erreicht und kein echter Termin gelesen. Voraussetzungen: Edge (unter Windows
vorhanden) und die Python-Pakete aus requirements-dev.txt; Qt wird nicht gebraucht, nur die Demo-Daten aus
tools/screenshots.py (importiert PySide6, läuft offscreen).
"""
from __future__ import annotations

import datetime
import os
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

EDGE_PFADE = (
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
)
#: So viele Edge-Fenster nehmen gleichzeitig auf.
GLEICHZEITIG = 4
ADMIN, ADMIN_PW = "admin", "demo-passwort-1"
RICHTERIN, RICHTERIN_PW = "richterin.a", "demo-passwort-2"

#: Name -> (Seite, Breite, Höhe, Rolle). „@fehler“ und „@dq“ entstehen aus einem abgeschickten Formular.
#: Handyansicht mit 520 px (schmaler wird ein Edge-Fenster nicht), ab 1000 px mit Seitenleiste wie am Laptop.
BILDER = {
    "handbuch_web_login": ("/", 520, 500, None),
    "handbuch_web_teilnehmerliste": ("/teilnehmer", 520, 960, "richterin"),
    "handbuch_web_ergebnis_dk": ("/teilnehmer/@dk", 520, 960, "richterin"),
    "handbuch_web_ergebnis_fehler": ("@fehler", 520, 860, "richterin"),
    "handbuch_web_dq_bestaetigen": ("@dq", 520, 580, "richterin"),
    "handbuch_web_admin_termine": ("/admin/termine", 1200, 720, "admin"),
    "handbuch_web_ergebnistabelle": ("/ergebnisse", 1500, 840, "admin"),
    "handbuch_web_bewertungsbogen": ("/bewertungsbogen/@bogen/Tr%C3%BCmmerfeld", 1200, 1250, "admin"),
}


def _edge() -> str:
    for pfad in EDGE_PFADE:
        if Path(pfad).exists():
            return pfad
    sys.exit("Microsoft Edge nicht gefunden (wird für die Aufnahme gebraucht).")


def _mit_termin(app, conn, seiten_holen):
    """Ruft `seiten_holen()` auf, während die Web-Oberfläche den Termin in `conn` zeigt."""
    import db
    import screenshots as s
    from db_testhilfen import patch_db
    from test_app_web import (
        _NichtSchliessendeVerbindung, _fake_oeffne_termin, _fake_setze_termin_suchpfad, _termin_info,
    )

    conn.execute(db._WEB_BENUTZER_SCHEMA.replace("public.web_benutzer", "web_benutzer"))
    conn.execute(db._WEB_BENUTZER_INDEX_BENUTZERNAME_LOWER)
    conn.execute(db._WEB_AENDERUNGEN_SCHEMA)  # „wer hat wann eingetragen“ (nur Web, UX-Test Web B6)
    termine = [
        _termin_info("termin_demo", verein="Musterverein", ort="Musterstadt", datum=s.PRUEFUNGSTAG.isoformat(),
                     anzahl_teilnehmer=8,
                     erstellt_am=datetime.datetime.combine(s.PRUEFUNGSTAG - datetime.timedelta(days=1),
                                                           datetime.time(17, 5), datetime.timezone.utc)),
        _termin_info("termin_demo2", verein="Beispielverein", ort="Beispielstadt",
                     datum=(s.PRUEFUNGSTAG - datetime.timedelta(weeks=5)).isoformat(), anzahl_teilnehmer=12,
                     erstellt_am=datetime.datetime.combine(s.PRUEFUNGSTAG - datetime.timedelta(weeks=5, days=1),
                                                           datetime.time(16, 20), datetime.timezone.utc)),
    ]
    patches = [
        patch_db("verbinde_postgres_server", lambda dsn, password=None: _NichtSchliessendeVerbindung(conn)),
        patch_db("oeffne_termin_postgres", _fake_oeffne_termin),
        patch_db("liste_termine_postgres", lambda c: termine),
        patch_db("_setze_termin_suchpfad", _fake_setze_termin_suchpfad),
    ]
    for p in patches:
        p.start()
    try:
        db.admin_einrichten(conn, ADMIN, ADMIN_PW)
        db.benutzer_anlegen(conn, RICHTERIN, RICHTERIN_PW)
        return seiten_holen()
    finally:
        for p in patches:
            p.stop()


def _client(app, rolle):
    """Testclient ohne Anmeldung (None), als Administrator oder als Richterin (Rolle „eintragen“) mit gewähltem Termin."""
    import secrets

    from flask.testing import FlaskClient

    c = FlaskClient(app, app.response_class)
    if rolle is None:
        return c
    name, pw = (ADMIN, ADMIN_PW) if rolle == "admin" else (RICHTERIN, RICHTERIN_PW)
    with c.session_transaction() as sitzung:
        token = sitzung["csrf_token"] = secrets.token_urlsafe(16)
    antwort = c.post("/", data={"benutzername": name, "passwort": pw, "csrf_token": token}, follow_redirects=True)
    assert antwort.status_code == 200, antwort.status_code
    with c.session_transaction() as sitzung:
        sitzung["schema_name"] = "termin_demo"
    return c


def _formular_abschicken(client, pfad: str, **eingaben):
    """Lädt das Formular unter `pfad` und schickt es mit `eingaben` ab, wie es ein Browser täte."""
    from test_app_web import _FormularLeser

    leser = _FormularLeser()
    leser.feed(client.get(pfad).data.decode())
    return client.post(pfad, data={**leser.daten, **eingaben})


def _seiten(app, tmp: Path, auswahl) -> dict[str, bytes]:
    """Baut die Demo-Termine auf und ruft alle gewünschten Seiten als HTML ab (Name -> HTML)."""
    import db
    import screenshots as s

    seiten = {}

    def merken(name: str, antwort, muss_enthalten: str = "") -> None:
        assert antwort.status_code == 200, f"{name}: HTTP {antwort.status_code}"
        assert muss_enthalten in antwort.data.decode(), f"{name}: „{muss_enthalten}“ fehlt auf der Seite"
        seiten[name] = antwort.data

    termine = s._Termine(tmp)
    normal = [name for name in auswahl if BILDER[name][0] != "@dq"]
    if normal:
        conn, _pfad, ids = termine.neu(ergebnisse="vorhanden")
        db.eintragen_ergebnis(conn, ids["Testuser5"], "Trümmerfeld", 58, 39)
        db.eintragen_ergebnis(conn, ids["Testuser3"], "Trümmerfeld", 50, 32)
        # Bild des Online-Bogens mit Position (B21) und Notiz
        db.setze_skizze(conn, ids["Testuser1"], "Trümmerfeld", 4)
        db.setze_notiz(conn, ids["Testuser1"], "Trümmerfeld", "Gegenstand unter dem Brett, Hund zeigte ruhig an.")

        def holen() -> None:
            for name in normal:
                pfad, _b, _h, rolle = BILDER[name]
                client = _client(app, rolle)
                if pfad == "@fehler":
                    # Einzelstarter-Formular mit nur einem der beiden Felder (Suche ohne Anzeige) -> Fehlermeldung
                    start = ids["Testuser7"]
                    antwort = _formular_abschicken(client, f"/teilnehmer/{start}", **{
                        f"suche_Flächensuche_{start}": "45", f"anzeige_Flächensuche_{start}": ""})
                    merken(name, antwort, "Bitte Suche UND Anzeige eintragen")
                else:
                    pfad = pfad.replace("@dk", str(ids["Testuser2"])).replace("@bogen", str(ids["Testuser1"]))
                    merken(name, client.get(pfad))

        _mit_termin(app, conn, holen)
        conn.close()
    if len(normal) < len(auswahl):
        # Eigener Termin: Nur ab der neuen PO gilt eine Disqualifikation für weitere Starts.
        conn, _pfad, start = s.neuer_po_termin(termine, mit_zweitem_hund=False)
        _mit_termin(app, conn, lambda: merken(
            "handbuch_web_dq_bestaetigen",
            _formular_abschicken(_client(app, "richterin"), f"/teilnehmer/{start}",
                                 **{f"dq_{start}": "1", f"dq_grund_{start}": "sozialvertraeglichkeit"}),
            "<h1>Disqualifikation bestätigen</h1>"))
        conn.close()
    return seiten


def _aufnehmen(edge: str, tmp: Path, ziel: Path, name: str, adresse: str) -> Path:
    _pfad, breite, hoehe, _rolle = BILDER[name]
    datei = ziel / f"{name}.png"
    # Build-Vorbereitung 1.0.63: Edge endete gelegentlich ohne Fehler, aber ohne die Datei zu
    # schreiben (vor allem bei großen Fenstern) - das alte Bild blieb dann unbemerkt liegen.
    # Deshalb vorher löschen, danach prüfen und bis zu drei Versuche, sonst Abbruch mit Fehler.
    for versuch in range(1, 4):
        datei.unlink(missing_ok=True)
        profil = tmp / f"edge-{name}-{versuch}"
        subprocess.run(
            [edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={profil}",
             f"--screenshot={datei}", f"--window-size={breite},{hoehe}", adresse],
            check=True, capture_output=True, timeout=120)
        if datei.is_file() and datei.stat().st_size > 0:
            print(f"{datei.name}: {breite} x {hoehe}, {datei.stat().st_size // 1024} KB")
            return datei
    raise SystemExit(f"{datei.name}: Edge hat nach drei Versuchen kein Bild geschrieben.")


def main(argv: list[str] | None = None) -> list[Path]:
    import screenshots as s

    args = s.argumente(argv, __doc__.splitlines()[0], {name: (b, h) for name, (_p, b, h, _r) in BILDER.items()})
    if args.liste:
        return []
    ziel = args.ziel.resolve()  # Edge schreibt sonst relativ zum eigenen Ordner
    ziel.mkdir(parents=True, exist_ok=True)
    edge = _edge()

    with tempfile.TemporaryDirectory(prefix="shs-webbilder-", ignore_cleanup_errors=True) as ordner:
        tmp = Path(ordner)
        # Wie in tools/screenshots.py: nichts im Benutzerordner lesen oder schreiben.
        (tmp / "heim").mkdir()
        os.environ["USERPROFILE"] = os.environ["HOME"] = str(tmp / "heim")

        import logging

        import app_web
        from werkzeug.serving import make_server

        logging.getLogger("werkzeug").setLevel(logging.ERROR)  # keine Zeile je Abruf
        app_web.app.config.update(
            TESTING=True, SHS_POSTGRES_DSN="postgresql://demo", SESSION_COOKIE_SECURE=False)
        seiten = _seiten(app_web.app, tmp, args.nur)
        # Die zwischengespeicherten Seiten und /static (Logo) über einen kleinen lokalen Server ausliefern.
        statisch = app_web.app.wsgi_app

        def wsgi(environ, start_response):
            pfad = environ.get("PATH_INFO", "")
            if pfad.startswith("/_seite/"):
                koerper = seiten[pfad.removeprefix("/_seite/")]
                start_response("200 OK", [("Content-Type", "text/html; charset=utf-8"),
                                          ("Content-Length", str(len(koerper)))])
                return [koerper]
            return statisch(environ, start_response)

        server = make_server("127.0.0.1", 0, wsgi, threaded=True)  # 0 = freier Port
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            with ThreadPoolExecutor(GLEICHZEITIG) as helfer:
                return list(helfer.map(
                    lambda name: _aufnehmen(edge, tmp, ziel, name, f"http://127.0.0.1:{server.server_port}/_seite/{name}"),
                    args.nur))
        finally:
            server.shutdown()


if __name__ == "__main__":
    main()
    sys.stdout.flush()
    os._exit(0)  # offscreen-Qt aus tools/screenshots.py: kein sauberes Beenden nötig
