# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 12.2026).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

## 05.12.2026: Umstellung auf Python 3.14 (Marco)

- **Frage:** Ist es sinnvoll, schon jetzt auf eine neuere Python-Version umzustellen? Laut B13 (19.10.2026) war der Wechsel für Mitte 2027 vorgesehen.
- **Antwort:** Für Nutzer ändert sich kaum etwas, weil die Geschwindigkeit an Qt, SQLite und den PDFs hängt. Die Vorteile liegen beim Entwickeln:
  - Lokal (Anaconda 3.14) und in der CI läuft dieselbe Version. Der 3.11-Prüfer und die Regel „keine Syntax ab 3.12“ entfallen.
  - Neuere Versionen der Bibliotheken bleiben erreichbar.
  - Es bleibt mehr Puffer bis zum Ende der Sicherheitsupdates für 3.11 im Oktober 2027.
- **Empfehlung (Claude):** den Wechsel erst nach den Releases zur neuen Prüfungsordnung (01.01.2027) zu machen, etwa im März 2027.
- **Entscheidung (Marco):** jetzt wechseln, Ziel 3.14. B13 ist damit erledigt.
- **Vorprüfung:** Kein Produktivcode bricht unter 3.14. Die in 3.13 entfernten Module werden nicht genutzt. Die sqlite3-Datumsumwandlungen aus B13 werden nicht genutzt (weder `detect_types` noch `register_adapter`/`register_converter`). Die Mac- und Linux-Pakete bündeln das Python aus `actions/setup-python` und brauchen keine fest vorgegebene Version.
- **Geändert (Arbeitsstand, kein Commit, kein Build):**
  - `.github/workflows/tests.yml` (Linux und Windows) und `build-installer.yml` (Windows, macOS, Linux): `python-version` 3.11 → 3.14. `pyinstaller==6.22.3` lässt 3.14 zu.
  - `Containerfile`: Basis-Image `python:3.14.10-slim@sha256:f57c4c23…`, Stand 05.12.2026, Digest über die Docker-Hub-Registry ermittelt (gleich dem von `3.14-slim`).
  - `tools/drittlizenzen.py`: Hinweis zum Container-Image auf `python:3.14-slim`. Im Hinweis zu den Bibliotheken, die Python unter macOS und Linux mitbringt, steht jetzt auch zstd (BSD, neu in 3.14; Hinweis der Verifikation, Marco: ergänzen).
  - `requirements.txt`: `PySide6>=6.11` (die mit 3.14 getestete Version; 6.10.0 lässt 3.14 noch nicht zu). `requirements-postgres.txt`: `psycopg2-binary>=2.9.11` (erste Version mit Wheels für 3.14).
  - `tools/pruefung/py311_check.py` entfernt, dazu der Test und der Aufruf in `test_pruefkasten.py`, die Zeile in `tools/pruefung/README.md` und die Erwähnung in `Modulreferenz.md`.
  - `CLAUDE.md` (daraus `AGENTS.md` neu erzeugt), `README.md`, `README_INSTALLER.md`, `README_CONTAINER.md`, `OFFEN.md` B13 und `entscheidungen/B13-python-version-anheben.md`.
- **Noch offen:** Installer, Mac- und Linux-Pakete sowie das Container-Image werden erst mit dem nächsten Build in der CI gebaut. Danach sollte das Programm auf allen drei Plattformen einmal gestartet werden.

## 01.12.2026: November 2026 nach `historie/2026-11.md` verschoben

Der Monat November 2026 steht unverändert in `historie/2026-11.md`; Verweise der Form „Fortschritt.md „Titel““ in `OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.
