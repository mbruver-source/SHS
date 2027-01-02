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
(`/admin/termine`, nur für Administratoren, siehe app_web_verwaltung.admin_termine()) - die
Termin-Datei wird dabei per Browser hochgeladen bzw. die aktualisierte Datei wieder
heruntergeladen, ohne dass der Administrator dafür psycopg2 installieren oder eine DSN von
Hand zusammensetzen müsste. Beide Wege rufen intern dieselben db.py-Funktionen auf
(exportiere_termin_nach_postgres()/importiere_ergebnisse_aus_postgres()).

Anmeldung: echte Benutzerkonten (Benutzername/Passwort, siehe db.py, Abschnitt
"Benutzerkonten der Web-Version") statt eines gemeinsamen Zugangscodes je Termin (frühere
V1, inzwischen abgelöst - auf ausdrücklichen Wunsch, um die Web-Version unabhängiger vom
"Windows-Team" nutzbar zu machen). Zwei Rollen (ebenfalls abgestimmt, keine feinere
Rechtevergabe):

  - Administrator: richtet sich beim allerersten Start selbst ein (siehe app_web_verwaltung.login()),
    kann danach weitere Konten anlegen/löschen (siehe /admin/benutzer).
  - Alle übrigen Konten: dürfen ausschließlich Ergebnisse eintragen.

Weil Konten global sind (nicht mehr an einen einzelnen Termin gebunden wie vorher der
Zugangscode), wählt jeder Nutzer nach dem Login zusätzlich aus, mit welchem gerade
veröffentlichten Termin er arbeiten möchte (siehe app_web_verwaltung.termin_waehlen() - wird
übersprungen, wenn genau ein Termin offen ist).

Deployment-Annahme (ebenfalls abgestimmt): läuft weiterhin NUR im lokalen Vereins-Netzwerk
am Prüfungstag, nicht öffentlich aus dem Internet erreichbar - deshalb bewusst kein
externes CSS/JS/Font-CDN in den Templates (könnte am Veranstaltungsort ohne Internetzugang
gar nicht geladen werden) und kein eigenes HTTPS/TLS in diesem Modul. Seit der
Desktop-Anbindung (API unter /api/, siehe app_web_api.py) ist HTTPS
aber Pflicht: compose.yaml schaltet einen Caddy-Proxy mit langlebigem, selbst signiertem
Zertifikat davor (siehe README_CONTAINER.md); das Session-Cookie trägt deshalb das
Secure-Flag (SHS_WEB_COOKIE_SECURE, Standard an).

Jede Anfrage bekommt ihre eigene, kurzlebige PostgreSQL-Verbindung (siehe
_postgres_verbindung()/_verbindung_schliessen() in app_web_basis.py) statt einer global geteilten -
einfacher als ein Connection-Pool und unproblematisch bei der hier erwarteten
Nutzerzahl (eine Handvoll Richter an einem Prüfungstag), vermeidet aber auch, dass
sich `SET search_path` (siehe db._setze_termin_suchpfad) verschiedener gleichzeitiger
Anfragen in die Quere kommt.

Aufteilung (02.01.2027). Diese Datei ist nur der Einstieg („app_web:app“). Die Module nutzen jeweils nur die darüber:

  - app_web_regeln.py      Regeln ohne Anfrage und Sitzung: Formularwerte, Punkte, Status, Konflikte, Texte
  - app_web_basis.py       die Anwendung `app`: Einstellungen, CSRF-Schutz, Datenbankverbindung, Anmeldeprüfung
  - app_web_ablauf.py      gemeinsam für mehrere Seiten: gewählter Termin, Bestätigung einer DQ, Schreiben, Fehlerseiten
  - app_web_eingabe.py     Seiten der Richter
  - app_web_verwaltung.py  Anmeldung, Terminwahl, Seiten der Administratoren
  - app_web_api.py         Schnittstelle /api/ für das Desktop-Programm
"""

from __future__ import annotations

import os

# Die Seiten melden sich beim Import an der Anwendung an.
import app_web_eingabe  # noqa: F401
import app_web_verwaltung  # noqa: F401
from app_web_api import api
from app_web_basis import app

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
