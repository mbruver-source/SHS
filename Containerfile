# "Containerfile" ist der von Podman bevorzugte Name (inhaltlich identisch zu einem
# Dockerfile) - funktioniert unverändert auch mit `docker build`/`docker compose`.
#
# Baut NUR das Web-Backend (app_web.py, Anmeldung mit Benutzerkonten)
# - siehe README_CONTAINER.md für den Gesamtablauf
# (compose.yaml, Versionsnummer, Prüfungstag) und Fortschritt.md für den Architektur-
# Hintergrund (Weg B: ein PostgreSQL-Schema je Termin). Enthält bewusst NICHT die
# SQLite-Desktop-Version (PySide6 aus requirements.txt wird hier nicht installiert,
# app.py nicht mit hineinkopiert) - die beiden Varianten bleiben unabhängig baubar,
# siehe Kommentar in requirements-postgres.txt. Ausnahme seit 18.11.2026: pdf_export.py
# (mit lr_abrechnung.py und den DejaVu-Schriften) liegt im Image, weil die Ergebnistabelle
# die benutzten Bewertungsbögen als Sammel-PDF liefert; es braucht nur reportlab, kein Qt.

# Feste Basis per Digest (Sicherheitshinweis H-2, Marco 05.10.2026): entspricht
# python:3.14.11-slim, Stand 02.01.2027. Nachziehen: siehe README_CONTAINER.md, "Versionen".
FROM python:3.14.11-slim@sha256:6d1ef73b35eb9aa9e2e268517bc82e2e8ec7a74dbac397b46c70b020331084d0

WORKDIR /app

# Erst nur die Abhängigkeiten kopieren (eigener Layer) - bei einer reinen Code-Änderung
# an db.py (und den db_*.py)/app_web.py muss `pip install` dadurch nicht jedes Mal neu laufen.
COPY requirements-postgres.txt requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements-postgres.txt -r requirements-web.txt

# Lizenzen der Fremdkomponenten (Python, Flask, waitress, psycopg2 ...), passend zu den eben
# installierten Paketen (Marco 25.10.2026). Liegt danach unter /app/THIRD_PARTY_LICENSES.txt.
# Dazu die Lizenz der Tabler Icons (Haken in der Teilnehmerliste, siehe tools/drittlizenzen.py).
COPY tools/drittlizenzen.py ./tools/
COPY symbole/LICENSE-Tabler.txt ./symbole/
# fonts/ (DejaVu-Schriften der PDF-Ausgabe, siehe unten) bleibt im Image; die Lizenz muss hier
# schon liegen, weil drittlizenzen.py sie in THIRD_PARTY_LICENSES.txt aufnimmt.
COPY fonts/ ./fonts/
# Schrift der Web-Oberfläche (Atkinson Hyperlegible Next, Marco 21.11.2026): die Lizenz muss für
# drittlizenzen.py schon hier liegen; die Schriftdateien kommen unten mit static/.
COPY static/schrift/LICENSE-Atkinson-Hyperlegible-Next.txt ./static/schrift/
RUN python tools/drittlizenzen.py web THIRD_PARTY_LICENSES.txt && rm -r tools symbole

# version.py (nicht version.txt/version_info.txt - die dienen nur dem PyInstaller-Build
# der Desktop-.exe, siehe bump_version.py) liefert dieselbe Versionsnummer wie die
# Desktop-Version, sichtbar in der Fußzeile jeder Web-Seite (siehe templates/base.html).
# db.py ist seit 11.11.2026 eine Fassade über die Schichtmodule db_*.py (Liste ausdrücklich,
# damit db_import.py/db_sicherung.py - Desktop, brauchen pypdf/pyzipper - nicht mitkommen).
COPY db.py db_verbindung.py db_stamm.py db_ergebnisse.py db_zeitplan.py db_disqualifikation.py db_termine.py db_web.py db_web_basis.py db_sync.py web_beleg.py ./
COPY shs_core.py app_web.py version.py ./
COPY app_web_regeln.py app_web_basis.py app_web_ablauf.py app_web_eingabe.py app_web_verwaltung.py app_web_api.py ./
# Sammel-PDF der Bewertungsbögen (app_web_eingabe.ergebnis_boegen_pdf, Import erst beim Aufruf): pdf_export.py
# importiert nur reportlab, db, lr_abrechnung (nur Standardbibliothek) und shs_core; die Schriften
# liegen in fonts/ (oben kopiert, gefunden über den Ordner neben pdf_export.py).
COPY pdf_export.py lr_abrechnung.py ./
COPY templates/ ./templates/
# Bilder und Schrift der Web-Oberfläche (Beagle im Kopf, seit 21.11.2026 static/schrift/ mit
# Atkinson Hyperlegible Next, beides in templates/base.html), ausgeliefert von Flask unter /static.
COPY static/ ./static/
# MIT-Lizenz des Programms; die Seite /lizenzen (app_web.py) zeigt sie zusammen mit
# THIRD_PARTY_LICENSES.txt an (Marco 01.11.2026).
COPY LICENSE ./

# Versionsangabe am Image (build-container.yml übergibt sie). Die Container-Verwaltung des Programms prüft sie zusammen mit
# version.py im Image; ein lokal ohne diese Angabe gebautes Image trägt ein leeres Label.
ARG SHS_VERSION=""
LABEL org.opencontainers.image.version="${SHS_VERSION}"

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Ohne root laufen (Podman ist im Einsatz meist ohnehin schon rootless, hier zusätzlich
# auch innerhalb des Containers ohne Root-Rechte).
RUN useradd --create-home --shell /usr/sbin/nologin shs
USER shs

EXPOSE 5000

# waitress statt des eingebauten Flask-Entwicklungsservers (app.run() in app_web.py ist
# ausdrücklich nur für lokale Tests gedacht, siehe dortiger Kommentar) - "app_web:app"
# verweist auf das fertige Flask-Objekt "app" im Modul app_web.py.
#
# HTTPS-Proxy (Desktop-Anbindung): vor diesem Dienst steht der Caddy-Proxy aus compose.yaml,
# der Port 5000 ist nur im internen Compose-Netz erreichbar. --trusted-proxy=* lässt
# waitress deshalb die vom Proxy gesetzte X-Forwarded-For-Kopfzeile übernehmen (letzter
# Eintrag, ein Proxy) - nötig, damit die Ratenbegrenzung der API die echte Client-IP sieht.
# Wird der Container ohne Proxy mit veröffentlichtem Port betrieben, wäre die Kopfzeile
# fälschbar (nur die IP-Zählung der Ratenbegrenzung wäre davon betroffen).
CMD ["waitress-serve", "--host=0.0.0.0", "--port=5000", "--trusted-proxy=*", "--trusted-proxy-count=1", "--trusted-proxy-headers=x-forwarded-for", "app_web:app"]
