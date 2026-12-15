# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 12.2026).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

## 15.12.2026: Text der neuen Prüfungsordnung liegt vor (Marco)

- **Rückmeldung:** Marco hat die neue „VDH PO-SHS“ übergeben (gültig ab 01.01.2027, beschlossen
  14.12.2026). Abgelegt nur lokal in `_unveroeffentlicht/PO/vdh-po-shs-01.01.2027.pdf`.
- **Abgleich (Claude):** mit `PO_01012027.md` und dem Code verglichen. Programmänderungen nötig bei PO1
  (Gleichstand: bessere Suchpunkte entscheiden, auf allen Plätzen), PO2 (je Hund bis zu zwei
  Einzeldisziplinen), PO3 (DQ trifft alle Starts des Tages), PO4 (Abbruch immer mit Teilbewertung, neuer
  Grund „Fehlverhalten des Hundes/Hundeführers“, neue Einträge) und PO5 (feste DQ-Gründe). Der
  Regelkatalog R1–R24 hat eine eigene Abgleichstabelle zur neuen PO bekommen; R19 und R24 entfallen, R20, R22 und R23
  sind geändert, die Wertnoten (R3) unverändert.
- **Entscheidung (Marco):** erst nur eintragen, noch nichts umsetzen. Offene Rückfragen: PO1 (Dreikampf
  über die Summe der Suchpunkte?), PO2 (Hinweisgrenze), PO3 (DQ auf die zweite ED übertragen?), PO5
  (Auswahlfeld für den DQ-Grund?).
- Geändert: `PO_01012027.md`, `OFFEN.md` (Abschnitt PO). Kein Programmcode.

## 05.12.2026: Version 1.0.65 (Build auf Marcos Anforderung)

- Gebündelt seit 1.0.64: B20 (Notiz-Symbol und Notiz-Fenster in der Ergebniserfassung), B21 (Skizze und
  Verleitungs-Hinweis im Online-Bogen, Übernahme beim Zurückholen, Eintrag im PDF-Bogen), Umstellung auf
  Python 3.14, Web-Adresse mit Leer-/Steuerzeichen im Servernamen wird abgelehnt, Etiketten-Ergebnisliste
  ohne Teilnehmer ergibt eine leere Seite, QS-Funde zum CSV-Import (Zeilennummern bei Leerzeilen).
- Verifikation über alles seit 1.0.64: kein Hindernis. Zwei Kleinigkeiten, mit Marcos Go umgesetzt:
  `tools/pruefung/sitecustomize.py` nutzt statt des veralteten `utcfromtimestamp` jetzt
  `fromtimestamp(..., timezone.utc)`; der doppelte PySide6-Hinweis im Kopf von `requirements.txt` ist
  zusammengefasst.
- `RELEASE_NOTES.md` neu, Version 1.0.65, alle Screenshots (Desktop und Web) neu, `HANDBUCH.pdf` und
  `INSTALLATION_KURZ.pdf` neu.
- Quellcode-Spiegel nachgezogen: 522 Dateien kopiert (Workflows auch in die Wurzel), Byte-Abgleich ohne
  Abweichung. Veraltet im Spiegel: `tools/pruefung/py311_check.py` (im Repo entfernt), mit
  Marcos Ja gelöscht.
- Release 1.0.65 veröffentlicht, alle CI-Jobs grün (Marco 05.12.2026).
- Offen nach dem CI-Lauf: Programm auf Windows, macOS und Linux einmal starten (erstes Release mit 3.14).

## 05.12.2026: Umstellung auf Python 3.14 (Marco)

- **Frage:** Ist es sinnvoll, schon jetzt auf eine neuere Python-Version umzustellen? Laut B13 (19.10.2026) war der Wechsel für Mitte 2027 vorgesehen.
- **Antwort:** Für Nutzer ändert sich kaum etwas, weil die Geschwindigkeit an Qt, SQLite und den PDFs hängt. Die Vorteile liegen beim Entwickeln:
  - Lokal (Anaconda 3.14) und in der CI läuft dieselbe Version. Der 3.11-Prüfer und die Regel „keine Syntax ab 3.12“ entfallen.
  - Neuere Versionen der Bibliotheken bleiben erreichbar.
  - Es bleibt mehr Puffer bis zum Ende der Sicherheitsupdates für 3.11 im Oktober 2027.
- **Empfehlung (Claude):** den Wechsel erst nach den Releases zur neuen Prüfungsordnung (01.01.2027) zu machen, etwa im März 2027.
- **Entscheidung (Marco):** jetzt wechseln, Ziel 3.14. B13 ist damit erledigt.
- **Vorprüfung:** Kein Produktivcode bricht unter 3.14. Die in 3.13 entfernten Module werden nicht genutzt. Die sqlite3-Datumsumwandlungen aus B13 werden nicht genutzt (weder `detect_types` noch `register_adapter`/`register_converter`). Die Mac- und Linux-Pakete bündeln das Python aus `actions/setup-python` und brauchen keine fest vorgegebene Version.
- **Geändert (Commit „Umstellung auf Python 3.14“, kein Build):**
  - `.github/workflows/tests.yml` (Linux und Windows) und `build-installer.yml` (Windows, macOS, Linux): `python-version` 3.11 → 3.14. `pyinstaller==6.22.3` lässt 3.14 zu.
  - `Containerfile`: Basis-Image `python:3.14.10-slim@sha256:f57c4c23…`, Stand 05.12.2026, Digest über die Docker-Hub-Registry ermittelt (gleich dem von `3.14-slim`).
  - `tools/drittlizenzen.py`: Hinweis zum Container-Image auf `python:3.14-slim`. Im Hinweis zu den Bibliotheken, die Python unter macOS und Linux mitbringt, steht jetzt auch zstd (BSD, neu in 3.14; Hinweis der Verifikation, Marco: ergänzen).
  - `requirements.txt`: `PySide6>=6.11` (die mit 3.14 getestete Version; 6.10.0 lässt 3.14 noch nicht zu). `requirements-postgres.txt`: `psycopg2-binary>=2.9.11` (erste Version mit Wheels für 3.14).
  - `tools/pruefung/py311_check.py` entfernt, dazu der Test und der Aufruf in `test_pruefkasten.py`, die Zeile in `tools/pruefung/README.md` und die Erwähnung in `Modulreferenz.md`.
  - `CLAUDE.md` (daraus `AGENTS.md` neu erzeugt), `README.md`, `README_INSTALLER.md`, `README_CONTAINER.md`, `OFFEN.md` B13 und `entscheidungen/B13-python-version-anheben.md`.
- **Noch offen:** Installer, Mac- und Linux-Pakete sowie das Container-Image werden erst mit dem nächsten Build in der CI gebaut. Danach sollte das Programm auf allen drei Plattformen einmal gestartet werden.

## 05.12.2026: B20 und B21 umgesetzt: Notizen im Desktop, Skizze und Verleitungs-Hinweis im Online-Bogen (Marco)

Marco hat am 05.12.2026 entschieden: B17 (Stechen im Web) wird verworfen, B20 und B21 werden umgesetzt.
Rückfragen in der Sitzung: Bei der Behältnisstrecke gibt es zwei Angaben (Behältnis-Nr. wie die Skizze und
Kammer-Nr. im Behältnis), beide werden erfasst (Kammern je LK 3/4/5); im Desktop öffnet nur ein Doppelklick
genau auf das Notiz-Symbol die Notiz, sonst bleibt Doppelklick = Punkte bearbeiten, dazu immer der
Kontextmenü-Eintrag.

- **B20 Desktop:** Ergebniserfassung zeigt eine vorhandene Notiz als Symbol oben rechts in der Suche-Zelle der
  Disziplin, Tooltip mit dem Text (zusammen mit „Höchstens … Punkte.“). Doppelklick auf das Symbol bzw.
  Rechtsklick „Notiz zu <Disziplin> …“ öffnet ein Fenster (höchstens 500 Zeichen, Zähler); OK speichert sofort
  über `setze_notiz`, ohne die Tabelle neu aufzubauen; ungespeicherte Punkte bleiben ungespeichert. Notiz und
  Skizze je Disziplin lassen sich jetzt einzeln „aus automatischer Kopie wiederherstellen“ (`ERGEBNIS_WERTE`).
  Der Rückhol-Bericht sagt nicht mehr, dass Notizen im Desktop nicht angezeigt werden.
- **B21 Web/Daten/PDF:** Online-Bogen mit 3×3-Raster aus Radio-Knöpfen (Trümmerfeld, Fläche; Feld 1 oben
  links bis 9 unten rechts, für Screenreader beschriftet, „keine Angabe“) bzw. Auswahl von Behältnis-Nr.
  (1–6/8/10) und Kammer-Nr. (1–3/4/5) je LK, ohne JavaScript. Verleitungs-Hinweis wie auf dem Papierbogen
  (Text zentral in `db_verbindung.VERLEITUNGEN`). Neue Spalten `position_truemmerfeld`,
  `position_flaechensuche`, `position_behaeltnis`, `kammer_behaeltnis` mit Migration (SQLite und PostgreSQL,
  dasselbe Schema), Prüfung beim Öffnen einer Datei. Server prüft die Werte je LK (`pruefe_skizze`), CSRF wie
  alle Formulare, Lost-Update-Schutz wie bei der Notiz. Veröffentlichen nimmt die Angaben mit, „Ergebnisse
  aus Web holen“ übernimmt sie (Web-Stand führt, fehlender Schlüssel lässt den Wert der Datei, ungültige Werte
  sind ein Fehler des Teilnehmers), der Bericht nennt die Zahl. Nach der Verifikation entschieden (Marco):
  Passt eine Behältnis-Angabe nur nicht zur LK in der Datei (Teilnehmer nach dem Veröffentlichen
  herabgestuft), wird nur die Skizze verworfen (Wert der Datei bleibt), Punkte und Notiz kommen an; der
  Bericht nennt den Fall (`ImportBericht.skizzen_verworfen`). Auf dem PDF-Bogen: gestricheltes Raster mit
  Kreuz, eingekreistes Behältnis, Kammer-Nr. auf der Linie; ohne Angabe bleibt der Bogen unverändert. Eine
  Positionsangabe allein macht einen Bogen „benutzt“ (Sammel-PDF).
- **Neue Prüfungsordnung ab 01.01.2027:** `PO_01012027.md` berührt Skizzen und Notizen nicht (nur R21,
  Behältnisse 6/8/10, schon umgesetzt); die Verleitungs-Hinweise sind in der Liste nicht als geändert vermerkt.
- **Demo/Doku:** Demo-Teilnehmerin Gerdes hat eine Notiz und Skizzen-Angaben (Schritt 10 der Demo erklärt das
  Symbol), Handbuch Kap. 7, 9 und 11 ergänzt, Screenshots `handbuch_ergebniserfassung.png`,
  `ergebniserfassung.png` und `handbuch_web_bewertungsbogen.png` neu, `Modulreferenz.md` Nachtrag.
- Tests: `test_db` (Migration, Setzen/Prüfen, Sync, Prüfung beim Öffnen, Wiederherstellen, Demo),
  `test_app_web` (Raster, Auswahl je LK, ungültige Werte, CSRF, Lost-Update, Verleitung, Bericht),
  `test_pdf_export` (Markierung, Kammer-Nr., Seitenzahl DK), `test_gui_ergebnis` (8 Tests B20), `test_gui_web`.
- Nachgezogen vor dem Build (Marco): `Architektur.md` (Skizze, Verleitung, Notiz im Desktop), `UML.md`; der
  Online-Bogen speichert die Skizze nur, wenn alle ihre Felder ankommen (Behältnis: Behältnis- und Kammer-Nr.),
  sonst bleibt die gespeicherte Angabe; `desktop_ergebnis_zellen` holt `NOTIZ_MAX` aus `db_verbindung`.
  Handtest in der echten Oberfläche: der erste Doppelklick auf das Symbol öffnet die Notiz, Speichern wirkt,
  Doppelklick daneben öffnet die Punkte, Kontextmenü „Notiz zu …“ auch ohne Notiz.
- Ausgeliefert mit 1.0.65 (Commit f6aa702).

## 01.12.2026: November 2026 nach `historie/2026-11.md` verschoben

Der Monat November 2026 steht unverändert in `historie/2026-11.md`; Verweise der Form „Fortschritt.md „Titel““ in `OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.
