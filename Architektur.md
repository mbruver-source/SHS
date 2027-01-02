# Architekturüberblick: SHS-Prüfungsprogramm

Stand: 20.09.2026 (Modul-/Testübersicht aktualisiert 22.09.2026, Modulaufteilung 27.09.2026, Anmeldeformular 28.09.2026, UX-Test-Umsetzung 03.10.2026, neue Prüfungsordnung ab 01.01.2027 am 15.12.2026, neue Oberfläche mit Seitenleiste 24.12.2026). Ergänzt `Grobkonzept.md` (ursprünglicher Migrationsplan, Stand 10.09.) um den
aktuellen, tatsächlich umgesetzten Stand inkl. der später hinzugekommenen Web/PostgreSQL-Variante.
Gedacht als schneller Einstieg für neue Sitzungen/Subagents, die den Code noch nicht kennen -
Details und Historie einzelner Entscheidungen stehen weiterhin in `Fortschritt.md`.
Die Abläufe (Programmstart, Termin öffnen, Teilnehmer, Zeitplan, Ergebniserfassung,
Auswertung, Web-Erfassung, Datensicherung, Update, Demoprüfung) sowie die Klassen der
Desktop-App zeigt `UML.md` als Mermaid-Diagramme. Offene, zurückgestellte und akzeptierte
Punkte stehen gesammelt in `OFFEN.md`.

## 1. Zwei Laufzeitumgebungen, eine gemeinsame Datenschicht

Das Programm existiert in zwei parallelen Frontends, die auf denselben Fachfunktionen aufsetzen:

- **Desktop-App** (`app.py` + `desktop_*.py`, PySide6) - läuft lokal bei der Prüfungsleitung, eine Person,
  eine SQLite-Datei je Termin (`termine_ordner()`), volle Funktionalität (Termin anlegen,
  Teilnehmer, Ergebnisse, Zeitplan, PDF-Ausgabe, Datensicherung).
- **Web-Backend** (`app_web.py` + `app_web_*.py`, Flask) - läuft im Container am Prüfungstag, mehrere Richter
  gleichzeitig, NUR Ergebniserfassung (bewusst eingeschränkter Umfang, siehe Modul-Docstring
  dort). Datenhaltung in PostgreSQL, ein Schema je Termin ("Weg B").

Beide Frontends rufen dieselben Funktionen in `db.py`/`shs_core.py`/`pdf_export.py` auf - die
Fachlogik (Wertnoten, Rangliste, Migrationen) existiert nur EINMAL, nicht getrennt für
SQLite und PostgreSQL.

```mermaid
flowchart TB
    subgraph Desktop["Desktop-App (PySide6)"]
        AppPy["app.py<br/>Hauptfenster, main()"]
        DeskStart["desktop_start.py<br/>Startfenster mit der Terminauswahl"]
        DeskRahmen["desktop_seitenleiste.py<br/>Seitenleiste und Ansichtswechsel<br/>(feste Schlüssel, Sperren, Rückfrage)"]
        DeskReiter["Ansichten: desktop_ueberblick, _checkliste, _termindaten,<br/>_formular, _teilnehmer, _bedarf, _zeitplan, _ergebnis,<br/>_richter_handy, _rangliste, _auswertung (Ausdrucke), _abrechnung,<br/>_verwaltung (Datensicherung), _einstellungen, _hilfe"]
        DeskProgramm["desktop_programm.py<br/>Versionsfenster/Update,<br/>Sitzungsende, Zweitstart"]
        DeskDialoge["desktop_dialoge.py (Fassade) über<br/>desktop_dialoge_basis/_teilnehmer/_termin/_planung<br/>und desktop_hilfe: Dialoge (Teilnehmer, Termin-Import,<br/>Zeitplan, Sicherung, Hilfe, Veranstaltung)"]
        DeskGemeinsam["desktop_gemeinsam.py<br/>gemeinsame GUI-Hilfen<br/>(Ablageorte, PDF-Speichern, Fehlermeldungen)"]
        DeskDarstellung["desktop_darstellung.py<br/>Stylesheet, Designs, Schrift"]
        DeskBausteine["desktop_bausteine.py<br/>Bausteine der Ansichten<br/>(Kopf, Karte, Schild, Fußleiste, Tabellenstil)"]
        DeskDemo["desktop_demo.py + demo_daten.py<br/>geführte Demoprüfung<br/>(Temp-Termin, Erklärfenster)"]
        DbImport["db_import.py<br/>CSV-/OMA-/Stammdaten-Import,<br/>ausgefüllte Anmeldeformulare (PDF, pypdf)"]
        DbSicherung["db_sicherung.py<br/>Datensicherung (ZIP/pyzipper)"]
    end

    subgraph WebBackend["Web-Backend (Flask, im Container)"]
        AppWeb["app_web.py (Einstieg) über app_web_regeln, _basis, _ablauf,<br/>_eingabe, _verwaltung, _api: Login/CSRF, Termin-Auswahl,<br/>Ergebniserfassung, Admin (Benutzer/Termine), API"]
        Templates["templates/*.html<br/>(Jinja2)"]
    end

    subgraph Shared["Gemeinsame Schicht"]
        DbPy["db.py = Fassade über db_verbindung, db_stamm,<br/>db_ergebnisse, db_disqualifikation, db_zeitplan, db_termine, db_web, db_web_basis, db_sync<br/>Datenzugriff SQLite + PostgreSQL (_PostgresConnection-Wrapper),<br/>Terminverwaltung, Benutzerkonten, Ergebnisse, Zeitplan"]
        ShsCore["shs_core.py (klein)<br/>Wertnoten- &amp; Rangliste-Logik<br/>(reine Funktionen, KEIN DB-Zugriff)"]
        PdfExport["pdf_export.py<br/>PDF-Reports (reportlab): Bewertungsbögen,<br/>Ergebnislisten, Statistik, Zeitplan,<br/>ausfüllbares Anmeldeformular"]
    end

    subgraph Stores["Datenhaltung"]
        Sqlite[("SQLite-Datei je Termin<br/>(Desktop, lokal)")]
        Postgres[("PostgreSQL<br/>ein Schema je Termin<br/>(Web, 'Weg B')")]
    end

    Sync["Brücke SQLite &lt;-&gt; PostgreSQL:<br/>sync_termin.py (CLI)<br/>+ app_web_verwaltung.py /admin/termine<br/>(Veröffentlichen/Zurückholen per Upload/Download)"]

    AppPy --> DbPy
    AppPy --> DeskStart
    DeskStart --> DeskDialoge
    DeskStart --> DeskGemeinsam
    DeskStart --> DbPy
    DeskReiter --> DeskBausteine
    AppPy --> DeskDialoge
    AppPy --> DeskGemeinsam
    AppPy --> DeskDarstellung
    AppPy --> DbImport
    AppPy --> DeskRahmen
    AppPy --> DeskReiter
    DeskRahmen --> DeskGemeinsam
    AppPy --> DeskProgramm
    DeskReiter --> DeskDialoge
    DeskReiter --> DeskGemeinsam
    DeskReiter --> DbPy
    DeskReiter --> DbSicherung
    DeskProgramm --> DeskGemeinsam
    AppPy --> DeskDemo
    DeskDemo --> DeskDialoge
    DeskDemo --> DeskGemeinsam
    DeskDemo --> PdfExport
    DeskDemo --> DbPy
    DeskDialoge --> DeskGemeinsam
    DeskDialoge --> DbPy
    DeskGemeinsam --> DbPy
    DbImport --> DbPy
    DbSicherung --> DbPy
    AppPy --> ShsCore
    AppPy --> PdfExport
    AppWeb --> DbPy
    AppWeb --> Templates
    DbPy --> ShsCore
    PdfExport --> DbPy
    DbPy --> Sqlite
    DbPy --> Postgres
    Sync -.exportiere_termin_nach_postgres /<br/>importiere_ergebnisse_aus_postgres.-> DbPy

    subgraph Deploy["Deployment"]
        Container["Containerfile + compose.yaml<br/>Services: proxy (Caddy, HTTPS), web (Flask/waitress)<br/>und db (postgres:16)"]
    end
    subgraph CI[".github/workflows"]
        Tests["tests.yml<br/>pytest unter Linux (inkl. PostgreSQL-Service-Container)<br/>und Windows, jeweils mit PySide6-GUI-Tests (pytest-qt)"]
        Installer["build-installer.yml<br/>PyInstaller + Inno Setup (Windows)<br/>+ .dmg (macOS) / AppImage + .deb (Linux), Vorschau<br/>ausgelöst durch Tag 'vX.Y.Z'<br/>-> GitHub Release"]
        ContainerBuild["build-container.yml<br/>Image-Build -> ghcr.io"]
    end

    WebBackend --> Container
    Postgres --> Container
```

## 2. Modultabelle

Ein Satz je Modul; Einzelheiten (Funktionen, Sonderfälle, Historie) stehen in `Modulreferenz.md` und im Docstring des Moduls.

| Datei | Zweck | Test |
|---|---|---|
| `app.py` | Desktop-Einstieg: `HauptFenster`, `main()` | `test_gui_termin.py` |
| `desktop_start.py` | Startfenster mit der Terminauswahl (`StartDialog`) | `test_gui_start.py` |
| `desktop_seitenleiste.py` | Rahmen des Hauptfensters: Seitenleiste und Ansichtswechsel über feste Schlüssel (`ANSICHTEN`, `AnsichtenRahmen`) | `test_gui_seitenleiste.py`, `test_gui_funktionen.py` |
| `desktop_ueberblick.py` | Ansicht Überblick (Startansicht: Zahlen des Termins, „Das steht an“, nächste Punkte der Checkliste) | `test_gui_ueberblick.py` |
| `desktop_checkliste.py` | Ansicht Checkliste (Haken, eigene Punkte, Hinweis auf erstellte Ausdrucke, PDF; Logik in `checkliste.py`) | `test_gui_verwaltung.py` |
| `desktop_termindaten.py` | Ansicht Termindaten (Anzeige und „Veranstaltungsdaten bearbeiten…“) | `test_gui_termin.py`, `test_gui_funktionen.py` |
| `desktop_startnummern.py` | Texte zu Startnummern und Bereichen: Vorschau vor dem Vergeben und vor „Bereiche automatisch festlegen“, unpassende alte Nummern | `test_gui_teilnehmer_schritte.py` |
| `desktop_richterabgleich.py` | Hinweise „nur im Zeitplan“ / „nur in den Termindaten“ mit „Übernehmen“ (Termindaten, Richter abrechnen) | `test_gui_termin.py`, `test_gui_verwaltung.py` |
| `desktop_richter_handy.py` | Ansicht Richter am Handy (Knöpfe der Web-Anbindung aus `desktop_web.py`) | `test_gui_web.py` |
| `desktop_einstellungen.py` | Ansicht und Fenster Einstellungen (Design, Schriftgröße, Speichern, Updates, Version) | `test_gui_darstellung.py` |
| `desktop_teilnehmer.py` | Ansicht Teilnehmer (Tabelle, Dialoge, Tauschen, Rückgängig) | `test_gui_teilnehmer.py` |
| `desktop_import_meldungen.py` | Meldungen und Abläufe nach Importen (CSV, OMA, Formular, anderer Termin) | `test_gui_teilnehmer.py` |
| `desktop_formular.py` | Ansicht Meldungen einlesen (Anmeldeformulare, KI-Liste) | `test_gui_teilnehmer.py` |
| `desktop_csv_aufbau.py` | Fenster „Aufbau der CSV-Datei“ (Spalten, Pflicht, Vorlage) | `test_gui_teilnehmer.py` |
| `desktop_ergebnis.py` | Ansicht Ergebnisse eintragen (Aufbau, Zeilen, Filter, Sortierung) | `test_gui_ergebnis.py` |
| `desktop_ergebnis_speichern.py` | Speichern der Ergebniserfassung (Einzel- und Sammel-Commit, Meldungen; Mixin von `ErgebnisTab`) | `test_gui_ergebnis.py` |
| `desktop_ergebnis_dq.py` | Disqualifikation in der Ergebniserfassung: Rückfrage bei weiteren betroffenen Starts, Übertragen auf die Zeilen (Mixin von `ErgebnisTab`) | `test_gui_ergebnis.py` |
| `desktop_rueckgaengig.py` | `RueckgaengigSpeicher`: eine Ebene „Rückgängig“ samt Knopf und Suchfeld, dessen Strg+Z der Tabelle gilt (genutzt von `TeilnehmerTab` und `ErgebnisTab`) | `test_gui_teilnehmer.py` |
| `desktop_ergebnis_zellen.py` | Zellen, Delegates, Punktefeld und Tabelle der Ergebniserfassung | `test_gui_ergebnis.py` |
| `desktop_ergebnis_eingabe.py` | Eingabefluss der Ergebniserfassung (Mixin): Suche, Enter, Meldungen, Rückgängig | `test_gui_ergebnis_eingabe.py` |
| `desktop_ergebnis_aufbau.py` | Kopfzeile, Meldungen, Spaltenmaße und Stil der Ergebniserfassung | `test_gui_ergebnis_eingabe.py` |
| `desktop_rangliste.py` | Ansicht Rangliste (eine Karte je Prüfung) mit Stechen | `test_gui_rangliste.py`, `test_gui_auswertung.py` |
| `desktop_auswertung.py` | Ansicht Ausdrucke | `test_gui_auswertung.py` |
| `desktop_sicherungsvermerk.py` | Merkt sich in den Programmeinstellungen je Termin-Datei Tag und Prüfsumme der letzten Datensicherung, damit auch nicht geöffnete Termine als gesichert gelten | `test_gui_ueberblick.py` |
| `desktop_ungespeichert.py` | Hinweis und Rückfrage bei nicht gespeicherten Ergebnissen vor Hochladen, Sicherung und Ausdruck (die Fenster stellt `HauptFenster`) | `test_gui_ungespeichert.py` |
| `desktop_bedarf.py` | Ansicht Richter & Behältnisse | `test_gui_auswertung.py` |
| `desktop_behaeltnisse.py` | Anzeige „Vorgeschlagene Anzahl Behältnisse“ in der Ansicht Richter & Behältnisse | `test_gui_auswertung.py` |
| `desktop_zeitplan.py` | Ansicht Zeitplan (Spuren, Blöcke, Pausen, Verteilung) | `test_gui_zeitplan.py`, `test_gui_zeitplan_rueckgaengig.py`, `test_gui_zeitplan_pruefungen.py`, `test_db.py` |
| `desktop_verwaltung.py` | Ansicht Datensicherung | `test_gui_verwaltung.py`, `test_backup.py` |
| `desktop_web.py`, `web_sync.py`, `web_tresor.py` | Web-Anbindung des Desktops (Ansicht Richter am Handy): Termin ins Web veröffentlichen, Ergebnisse holen. `web_sync.py` = HTTPS-Client ohne Qt mit Zertifikat-Pinning (SHA-256-Fingerabdruck, Erstverbindung per Bestätigung), `web_tresor.py` = Passwort im Windows-Tresor (ctypes, sonst kein Speichern), `desktop_web.py` = Einstellungen (QSettings „web/…“), Dialoge, Abläufe, ohne Tresor bzw. ohne „merken“ das Passwort nur im Arbeitsspeicher bis Programmende (gebunden an Adresse, Benutzer, Fingerabdruck; verworfen bei Terminwechsel über `app._termin_setzen`, 401 und „Gemerktes Passwort löschen…“); Import über `db_sync.importiere_web_staende` | `test_web_sync.py`, `test_gui_web.py`, `test_db.py` |
| `desktop_container.py`, `container_weg.py`, `container_verwaltung.py`, `container_voraussetzungen.py`, `container_podman.py` | Container-Verwaltung nur unter Windows (Web-Version auf diesem Rechner, Ansicht Richter am Handy und Startfenster): Fenster und Hintergrundaufträge in `desktop_container.py`, der Rest ohne Qt. Zwei Phasen: einmal vorbereiten, am Prüfungstag nur starten; `container_weg.py` rechnet Gesamtstand und nächsten Schritt aus. Was als geholt gilt, belegt die Termin-Datei selbst (`web_beleg.py`). Prüft und installiert WSL/Podman, richtet Datenbank, Web-Version und Proxy ein, startet, stoppt, aktualisiert, sichert, entfernt und verwaltet alte Compose-Container | `test_container_verwaltung.py`, `test_gui_container.py`, `test_gui_container_stand.py` (alle Fenster sagen dasselbe); alle mit `container_attrappe.py`, ohne Podman |
| `desktop_abrechnung.py` | Ansicht Richter abrechnen | `test_gui_verwaltung.py`, `test_lr_abrechnung.py` |
| `desktop_programm.py` | Versionsfenster, Update-Prüfung, Sitzungsende, Zweitstart | `test_gui_darstellung.py`, `test_gui_termin.py` |
| `desktop_dialoge.py` | Fassade der Dialoge (seit 11.11.2026): reicht alle Namen der fünf Module darunter weiter, `from desktop_dialoge import …` gilt wie vorher | `test_gui_*.py` |
| `desktop_dialoge_basis.py` | Gemeinsame Dialog-Hilfen: Größe an den Bildschirm anpassen, scrollbare Fläche, Speichern vor dem Schließen, Rückfrage vor dem Verwerfen von Eingaben | `test_gui_darstellung.py` |
| `desktop_dialoge_teilnehmer.py` | `TeilnehmerDialog` und `StartnummerTauschenDialog` | `test_gui_teilnehmer.py` |
| `desktop_dialoge_termin.py` | `VeranstaltungsDialog`, `TerminImportDialog`, `SicherungTeilnehmerDialog`, `SicherungErstellenDialog` | `test_gui_termin.py` |
| `desktop_dialoge_planung.py` | Prüfungsblock, Pause, automatisch verteilen, Bewertungsbogen- und Etiketten-Auswahl | `test_gui_zeitplan.py`, `test_gui_auswertung.py` |
| `desktop_hilfe.py` | Ansicht Hilfe (`HilfeAnsicht`) und `HilfeDialog` (F1) mit Suchfeld, Inhaltsverzeichnis und dem Hilfetext; oben der Abschnitt „PO Stand“ (welche Prüfungsordnung für den offenen Termin gilt, nach dessen Datum, mit der Liste der Änderungen ab 01.01.2027 `PO_2027_AENDERUNGEN_HTML`), dazu `po_stand_zeigen` für den Knopf „PO Stand“ | `test_gui_darstellung.py` |
| `desktop_gemeinsam.py` | Gemeinsame GUI-Hilfen (Speichern, Meldungen, Klartext-Tooltips, Absturzprotokoll, Kopfbalken des Startfensters) | `test_gui_*.py` |
| `desktop_darstellung.py` | Designs, Schrift der Oberfläche, Stylesheet | `test_theme.py`, `test_gui_darstellung.py` |
| `desktop_bausteine.py` | Gemeinsame Bausteine der Ansichten: Kopfzeile mit Hauptknopf und „Mehr“, Karte, Kachel, Schild, Hinweiszeile, Filter, Fußleiste, Tabellenstil | `test_gui_bausteine.py` |
| `desktop_rollen.py` | Rollflächen der Ansichten und Dialoge: Tastatur rollt mit, nach einem Mausklick bleibt der Ausschnitt stehen | `test_gui_bausteine.py`, `test_gui_barrierefreiheit.py` |
| `desktop_demo.py` | Geführte Demoprüfung: `DemoTour` (Steuerung, Countdown, Beenden) | `test_gui_demo.py` |
| `desktop_demo_panel.py` | Erklärfenster `DemoPanel`, Markierung `DemoMarkierung`, `DemoSchritt` | `test_gui_demo.py` |
| `desktop_demo_schritte.py` | Schrittliste und Aktionen der Demo (Mixin von `DemoTour`) | `test_gui_demo.py` |
| `demo_daten.py` | Erfundene Daten der Demoprüfung | `test_db.py` |
| `desktop_beagle.py` | Beagle in der Seitenleiste (Klickzähler, Zeichnung) | `test_gui_darstellung.py` |
| `lr_abrechnung.py` | Rechenlogik der Leistungsrichter-Abrechnung (ohne Qt/DB) | `test_lr_abrechnung.py` |
| `checkliste.py` | Fachlogik der Checkliste (ohne Qt/DB) | `test_lr_abrechnung.py` |
| `app_web.py`, `templates/` | Flask-Web-Backend: Einstieg (`app_web:app`), seit 02.01.2027 auf die folgenden Module verteilt; jedes nutzt nur die davor | `test_app_web.py`, `test_web_oberflaeche.py` |
| `app_web_regeln.py` | Regeln ohne Anfrage und Sitzung: Formularwerte, Punkte, Status, Konflikte, Texte | `test_app_web.py` |
| `app_web_basis.py` | Anwendung `app`: Einstellungen, CSRF-Schutz, Datenbankverbindung, Anmeldeprüfung | `test_app_web.py` |
| `app_web_ablauf.py` | Gemeinsame Abläufe: gewählter Termin, Bestätigung einer Disqualifikation, Schreiben, Fehlerseiten | `test_app_web.py` |
| `app_web_eingabe.py` | Seiten der Richter: Teilnehmerliste, Seite je Teilnehmer, Ergebnistabelle, Bewertungsbogen | `test_app_web.py` |
| `app_web_verwaltung.py` | Anmeldung, Terminwahl, Benutzer- und Terminverwaltung | `test_app_web.py` |
| `app_web_api.py` | JSON-Schnittstelle `/api/` für das Desktop-Programm | `test_app_web.py`, `test_web_sync.py` |
| `db.py` | Fassade der Datenschicht (seit 11.11.2026): reicht alle Namen der neun Schichtmodule weiter, `from db import …` und `db.<Name>` gelten wie vorher | `test_db_fassade.py` |
| `db_verbindung.py` | Schicht 0: Verbindung, Schema, Migrationen, Prüfung fremder Termin-Dateien (`pruefe_fremdschluessel`, `pruefe_werte_der_kopie`), `_PostgresConnection`, `_mit_rollback` | `test_db.py`, `test_db_postgres_wrapper.py` |
| `db_stamm.py` | Schicht 1: Veranstaltung, Teilnehmer, Startnummern-Bereiche, Datumsfelder, Längengrenzen der Textfelder (`FELD_LAENGEN`, `pruefe_teilnehmer_werte`) | `test_db.py` |
| `db_ergebnisse.py` | Schicht 2: Ergebnisse, Bewertung und Auswertung je Teilnehmer | `test_db.py` |
| `db_disqualifikation.py` | Zwischen Schicht 2 und 3 (nutzt `db_ergebnisse` und `db_zeitplan`): Disqualifikation und Abbruch setzen und zurücknehmen, Umfang je Grund, Vorschau, Hinweis bei später angelegten Starts | `test_db.py` |
| `db_zeitplan.py` | Schicht 2: Zeitplan, Überschneidungen, automatische Verteilung | `test_db.py`, `test_gui_zeitplan.py` |
| `db_termine.py` | Schicht 2: Terminübersicht, sicheres Öffnen und Lesen von Termin-Dateien | `test_db.py` |
| `db_web.py` | Schicht 3: PostgreSQL-Termine und Benutzerkonten der Web-Version; seit 20.11.2026 die Web-eigene Tabelle `web_aenderungen` im Termin-Schema (wer hat wann eingetragen, nur Admin-Anzeige, nie in der Termin-Datei), ebenso seit 23.12.2026 `web_bestaetigungen` | `test_db.py`, `test_app_web.py` |
| `db_web_basis.py` | Zwischen Schicht 3 und 4: Vergleichsbasis in der Termin-Datei (was zuletzt im Web gesehen wurde) und die Entscheidung je Wert (haben beide geändert, gilt das Web) | `test_db.py` (`TestWebBasis`) |
| `db_sync.py` | Schicht 4: Austausch SQLite-Termin-Datei ↔ PostgreSQL | `test_db.py` |
| `db_testhilfen.py` | nur Tests: `patch_db` ersetzt einen Namen in der Fassade und allen Schichtmodulen | – |
| `db_import.py` | Teilnehmer-Import (CSV, OMA, Formular-PDF) und CSV-Export | `test_db.py` |
| `db_sicherung.py` | Datensicherung (ZIP, begrenztes Entpacken) und automatische Kopie | `test_backup.py` |
| `shs_core.py` | Reine Fachlogik: Wertnoten, Rangliste, Punktgrenzen, Abbruch- und DQ-Gründe; Umschaltung auf die neue Prüfungsordnung über das Veranstaltungsdatum (`PO_2027_STICHTAG`, `neue_po_gilt`; bis 31.12.2026 PO vom 01.07.2022, ab 01.01.2027 VDH PO-SHS, siehe `PO_01012027.md`) | `test_shs_core.py`, `test_bewertung_referenz.py` |
| `pdf_export.py` | Alle PDFs (Bewertungsbögen, Listen, Etiketten, Zeitplan, Formular) | `test_pdf_export.py` |
| `sync_termin.py` | Kommandozeile zum Veröffentlichen/Zurückholen eines Termins (Web) | über `test_db.py` |
| `selbsttest.py` | `--selbsttest` der Desktop-App (auch für die CI) | `test_gui_termin.py` |
| `gui_hilfen.py` | Gemeinsame Fixtures und Hilfen der GUI-Tests | – |
| `testumgebung.py` | nur Tests: leitet Programmeinstellungen und Benutzerordner in einen Temp-Ordner um, auch bei `python -m unittest` (vor `app`/`desktop_*` importieren) | `test_pruefkasten.py` |
| `bump_version.py` | Versionsnummer für Releases hochzählen | `test_bump_version.py` |
| `tools/` | Screenshots, Handbuch-PDF, Altdaten, Lizenzliste, Software-Stücklisten (`stueckliste.py`, Übersicht `STUECKLISTE.md`), Programmsymbol, Linux-Pakete | `test_gui_darstellung.py`, `test_altversionen.py`, `test_drittlizenzen.py` |
| `Containerfile`, `compose.yaml`, `Caddyfile`, `tools/zertifikat_erzeugen.ps1` | Container und Compose-Setup der Web-Version samt HTTPS-Proxy und Zertifikat-Skript | `build-container.yml` |
| `installer.iss`, `build.spec` | Windows-Installer und PyInstaller-Bündelung | `build-installer.yml` |
| `symbole/`, `symbol/`, `fonts/`, `schrift/`, `static/`, `lizenzen/` | Icons, Programmsymbol, PDF-Schrift, Schrift der Desktop-Oberfläche, Web-Dateien, Lizenztexte | Selbsttest |

## 3. Wichtige Architekturentscheidungen (Kurzfassung - Details in `Fortschritt.md`, `historie/` und `entscheidungen/`)

- **"Weg B" (Schema-pro-Termin) statt eigener Datenbank je Termin**: alle Termine teilen sich
  eine PostgreSQL-Datenbank, aber je Termin ein eigenes Schema (`_setze_termin_suchpfad`,
  `SET search_path`) - hält Termine voneinander isoliert, ohne für jeden Termin eine neue
  Datenbank anzulegen.
- **`_PostgresConnection`/`_PostgresCursor`**: bildet die `sqlite3.Connection`-Schnittstelle für
  PostgreSQL nach (`?`→`%s`-Übersetzung, automatisches `RETURNING id`, `lastrowid`-Emulation) -
  dadurch kann `db.py`s übrige Fachlogik unverändert auf beiden Backends laufen, ohne
  Verzweigungen im Code für "welche Datenbank".
- **Automatische Kopie des Termins (Desktop, SQLite)**: `db_sicherung.auto_sicherung_erstellen`
  sichert den geöffneten Termin per SQLite-`backup` nach `Auto-Sicherung` (neben `Termine`), beim
  Öffnen (Mindestabstand 10 Minuten), beim Beenden (immer) und - nur bei eingeschaltetem Schalter
  unter „Einstellungen“ - vor jedem Löschen von Teilnehmern, je Termin die letzten 10 normalen
  und getrennt davon die letzten 5 „vor dem Löschen“ (Endung `_vor-Loeschen`, eigene Rotation,
  Mindestabstand 10 Minuten, damit normales Starten sie nie verdrängt). Enthält der Terminname Zeichen, die im Namen der Kopie
  ersetzt werden oder am Ende wegfallen, trennt ihn eine Prüfsumme von ähnlichen Namen (`_kopien_name`). Ebenfalls dort und getrennt liegt der
  Stand, den „Sicherung wiederherstellen…“ überschreibt (`_vor-Ueberschreiben`, letzte 5 verschiedene Stände in der Reihenfolge des Anlegens, weiterbearbeitete bleiben):
  `sicherung_wiederherstellen` legt ihn immer vorher an, samt Änderungen in Journal oder WAL, und ersetzt ohne ihn nichts.
  Bricht es mitten im Ersetzen ab, schreibt das Startfenster nichts von selbst: `unterbrochene_ersetzungen` findet Termine, die fehlen
  oder nicht lesbar sind und von denen ein versteckter Rest und eine Kopie da sind; erst „Kopie übernehmen“ legt mit `kopie_als_termin` eine
  Abschrift in den Ordner, nie über eine vorhandene Datei. Beim Löschen eines Termins gehen seine versteckten Reste mit
  (`reste_entfernen`). Dass gerade ein anderes Fenster ersetzt, zeigt eine Dateisperre im Ordner für temporäre Dateien. „Aus Sicherung holen…“
  (Ansicht Teilnehmer) zeigt je nach Schalter die einen oder die anderen, dazu die vor dem Überschreiben; in der Ansicht
  Datensicherung holt `ErgebnisseSicherungDialog` einzelne Ergebniswerte aus allen Kopien zurück
  (`db_ergebnisse.ergebnis_unterschiede`/`ergebnis_werte_wiederherstellen`, Werte je Disziplin,
  Disqualifiziert, Abbruch mit Grund, Stechen-Sieger). Welcher Start der Kopie derselbe ist, sagt nur
  `db_stamm.starts_zuordnen` (Team und Prüfung, im Zweifel keiner), nie die Kennnummer allein; eine
  misslungene Kopie wird gelöscht, Fehler stören nie. Aktiv nur im echten Lauf
  (`HauptFenster.auto_sicherung_aktiv`), nicht in Tests/Demo/PostgreSQL. Liegt der Termin auf
  USB-Stick oder Netzlaufwerk (`desktop_gemeinsam.laufwerksart`), weist `laufwerk_hinweis_zeigen`
  beim Start und beim Terminwechsel darauf hin.
- **Web-Umfang bewusst eng gehalten**: nur Ergebniserfassung + Admin (Benutzer/Termine).
  Termin anlegen, Teilnehmerverwaltung, Zeitplan, PDF-Export bleiben Desktop-Aufgaben.
- **Ergebnistabelle im Web (`/ergebnisse`, `ergebnistabelle` in `app_web_eingabe.py`, Template
  `ergebnis_tabelle.html`, 18.11.2026)**: zusätzlich zur Erfassung je Teilnehmer
  (`/teilnehmer/<id>`) eine Tabelle ähnlich der Desktop-Ansicht „Ergebnisse eintragen“ (Start-Nr./Name/Hund,
  Art/LK, je Disziplin Suche und Anzeige, Disqualifiziert, Abbruch mit Grund aus
  `ABBRUCH_GRUENDE`, Status). Beide Rollen dürfen sie nutzen, Termin über `_termin_erforderlich`.
  Reine Formulartabelle ohne JavaScript (CSP `script-src 'none'`): Filter (Art/LK, Start-Nr.,
  Name/Hund) als GET-Formular, die Filterwerte hängen an der Adresse des Speicher-Formulars; die
  erste Spalte bleibt per `position: sticky` stehen. Gespeichert wird mit „Alle speichern“ in zwei
  Phasen (seit 02.01.2027 speichert auch die Einzelseite so, mit denselben Feldnamen und Hilfen `_tabelle_pruefen`,
  `_tabelle_schreiben`, `_tabellenzeile`; ein Formular aus einer Version bis 1.0.67 übersetzt
  `_einzelseite_altes_formular`): (1) alle abgeschickten Zeilen prüfen (`_pruefe_und_parse_formular`
  über die Feldsicht `_ZeilenFormular`), **bei einem Fehler in
  irgendeiner Zeile wird nichts gespeichert** und die Seite aus den abgeschickten Werten neu
  aufgebaut, oben mit Sprungmarken `#zeile-<id>` zu jeder Fehlerzeile (`_tabellen_fehlermeldung`, seit
  16.12.2026). Die Tabellenfelder haben kein `max`-Attribut mehr, damit der Browser einen zu großen
  Wert nicht vorab abfängt und die Meldung des Servers samt Sprungmarke erscheint (Bogen und Einzelseite
  behalten `max`); (2) je Zeile und Einheit (Punkte einer Disziplin, Status DQ/Abbruch) Konfliktprüfung
  gegen den DB-Stand mit dem versteckten Feld `geladen_<id>` (der beim Laden sichtbare Stand):
  unveränderte Einheiten werden nicht geschrieben, eine inzwischen von einem anderen Richter
  geänderte Einheit wird nicht überschrieben (Zeile mit Hinweis und aktuellem Wert), der Rest ist
  gespeichert. Die eigene Eingabe bleibt dann im Feld (`_Konflikt`, seit 25.12.2026 auf Einzelseite, Tabelle und
  Bogen, C7), und das Formular trägt den genannten Stand in `gezeigt_*` (`_GEZEIGT_FELD`): Nur dieser wird beim erneuten
  Speichern ersetzt, in der Tabelle nur mit dem Haken `uebernehmen_<id>`. Fehlt `gezeigt_*`, gilt wieder `geladen_*`, und
  es ist wieder ein Konflikt. Nach Eingabefehler, „Abbrechen“ und neuer Anmeldung liest `_wieder_offen` den Stand frisch
  und zeigt den Konflikt erneut an. Gleicht er gerade der eigenen Eingabe, bekommt `gezeigt_*` einen Wert, der zu keinem
  Stand passt (`_PASST_NIE`): Jede spätere fremde Änderung ist wieder ein Konflikt. Bei Disqualifiziert oder (alte PO) Abbruch ohne Grund werden die Punkte der Zeile
  geprüft und gespeichert, aber nicht gewertet (seit 23.12.2026, auf Einzelseite und Bogen ebenso);
  ein Abbruch braucht einen Grund („ohne Grund“ gibt es nur als Altdatum). Ab 200 Zeilen wird in einer Transaktion geschrieben (wie im Desktop), sonst
  mit einem Commit je Wert. Kein Stechen, keine Summe/Platz/Note (wie in der Desktop-Ansicht).
  `request.max_form_parts` wird für diese Route in `_csrf_pruefen` angehoben (Standard 1000 Felder).
- **Online-Bewertungsbogen im Web (`GET/POST /bewertungsbogen/<id>/<Disziplin>`, `bewertungsbogen` in
  `app_web_eingabe.py`, Template `bewertungsbogen.html`, 18.11.2026)**: je Zeile und aktiver Disziplin der
  Ergebnistabelle ein Knopf „Bogen“ (Dreikampf drei, ED einer; Zeilenanker `#zeile-<id>`), der im
  selben Tab den ausfüllbaren Bogen einer Disziplin öffnet - ein Blatt je Richter. Seit 19.11.2026
  (UX-Test Web, A1) auch über Links je Disziplin in der Teilnehmerliste und über „Bewertungsbogen …
  öffnen“ auf der Seite je Teilnehmer (speichert vorher deren Eingaben). Aufbau wie der
  Papierbogen (`pdf_export._bewertungsabschnitt`): Kopf mit Start-Nr., Art/LK, Teilnehmer, Hund,
  Verein/Datum, Disziplin und zu suchendem Gegenstand (`db.gegenstand_fuer_disziplin`, kein
  `pdf_export`-/reportlab-Import), Suchleistung (0-60) und Anzeige (0-40) nebeneinander,
  Disqualifiziert, Abbruch, Notiz. Reine Formularseite ohne JavaScript; 404 für unbekannte oder nicht
  teilnehmende Teilnehmer und eine Disziplin, die nicht zur Prüfung gehört. **Datenfluss:** der Bogen
  verwendet die Tabellen-Hilfen unverändert (`_tabelle_pruefen`, `_tabelle_schreiben`,
  `_tabellenzeile`) - der Teilnehmer erscheint ihnen dafür über `_bogen_sicht` als
  Einzeldisziplin-Teilnehmer der einen Disziplin, die Felder heißen wie in der Tabelle
  (`suche_<D>_<id>`, `dq_<id>`, `abbruch_<id>`, `geladen_<id>`). Dadurch gelten dieselben Regeln
  (Wertebereiche, Suche UND Anzeige, Sperre bei Disqualifiziert/Abbruch ohne Grund, Teilbewertung bei
  Abbruch mit Grund, Abbruch ohne Grund abgelehnt, Lost-Update-Schutz je Einheit) und die Punkte landen
  in denselben Ergebnisspalten; die anderen Disziplinen eines Dreikampf-Teilnehmers bleiben
  unangetastet. Neu ist nur die **Notiz** (`ergebnisse.notiz_truemmerfeld/_flaechensuche/_behaeltnis`,
  `db.NOTIZ_SPALTEN`, höchstens `db.NOTIZ_MAX` = 500 Zeichen, `db.setze_notiz`) mit eigenem Lost-Update-
  Schutz über `geladen_notiz_<id>` (`_bogen_notiz_schreiben`, gleiche Entscheidung wie
  `_einheit_entscheiden`; Zeilenenden vor dem Vergleich vereinheitlicht). Validierungsfehler (auch eine zu
  lange Notiz): nichts gespeichert, Eingaben bleiben. Konflikt: nichts Fremdes überschrieben, die Seite nennt
  den aktuellen Stand, die eigenen Eingaben samt Notiz und Position bleiben stehen (`gezeigt_<id>`, `gezeigt_notiz_<id>`,
  `gezeigt_skizze_<id>`). „Speichern“ bleibt auf dem Bogen und zeigt unter dem Formular den
  gespeicherten Stand (`_bogen_zusammenfassung`): Gesamtpunktzahl der Disziplin (nur mit Suche und
  Anzeige), Status und die Wertnote nach `shs_core` (ED: `berechne_wertnote_ed`; DK: `berechne_wertnote_dk`
  erst, wenn alle drei Disziplinen vollständig sind; bei Disqualifiziert/Abbruch keine; beim DK-Abbruch
  stattdessen die Zeile „Teilbewertung Dreikampf“ aus `_dk_teilbewertung`, Summe aus `berechne_auswertung`,
  Werte je Disziplin nach der Regel des PDF-Bogens, seit 16.12.2026). Beim Dreikampf führen
  „Speichern, weiter mit …“ (je andere Disziplin, `weiter=disziplin:<D>`, seit 16.12.2026) nach dem Speichern zum Bogen
  derselben Startnummer in der anderen Disziplin; bei Fehler oder Konflikt bleibt der Bogen stehen. „Speichern und
  zurück …“ leitet dorthin, woher der Bogen kam (seit 19.11.2026): `?von=liste` zur Teilnehmerliste (mit
  Bestätigung), `?von=teilnehmer` zur Seite je Teilnehmer, sonst `/ergebnisse#zeile-<id>`; nur auf dem
  Tabellenweg hängt der Tabellenfilter (`lk`, `nr`, `q`) an den Adressen. Die Notizen werden im Web gespeichert und mit „Ergebnisse der Richter holen“ in die
  Termin-Datei übernommen; der PDF-Bewertungsbogen (Desktop und Web) druckt sie, wenn eine Notiz vorhanden
  ist, und die Ergebniserfassung des Desktops zeigt sie seit 05.12.2026 (B20) als Symbol in der Suche-Zelle
  (Tooltip, Bearbeiten per Doppelklick auf das Symbol oder Kontextmenü, `desktop_ergebnis_zellen._NotizDialog`).
  **Skizze und Verleitungs-Hinweis (B21, 05.12.2026):** Der Bogen erfasst die Position des Gegenstands ohne
  JavaScript: Trümmerfeld und Fläche als 3×3-Raster aus Radio-Knöpfen (`position_<id>`, Feld 1-9 zeilenweise
  von links oben), Behältnisstrecke mit Auswahl von Behältnis-Nr. (`position_<id>`, 1-6/8/10 je LK) und
  Kammer-Nr. (`kammer_<id>`, 1-3/4/5 je LK); dazu der Verleitungs-Hinweis aus `db.VERLEITUNGEN` (gemeinsam mit
  dem Papierbogen; ab der neuen PO `db.VERLEITUNGEN_2027` im Online-Bogen vollständig, im PDF-Bogen
  die Fassung `db.VERLEITUNGEN_2027_PDF` mit gekürzter Eigengeruch-Anleitung der Behältnisstrecke; Auswahl über
  `db.verleitungen(neue_po, pdf=False/True)`, PO6). Spalten `ergebnisse.position_truemmerfeld/_flaechensuche/_behaeltnis`, `kammer_behaeltnis`
  (`db.POSITION_SPALTEN`, `db.KAMMER_SPALTE`); Prüfung je LK in `db.pruefe_skizze`, Speichern über
  `db.setze_skizze` mit Lost-Update-Schutz über `geladen_skizze_<id>` (`_bogen_skizze_schreiben`). Gespeichert
  wird nur, wenn das Formular alle Felder der Skizze schickt. Veröffentlichen und Zurückholen nehmen die
  Angaben mit (Web führt; eine Behältnis-Angabe, die nur nicht zur LK der Datei passt, wird verworfen und im
  Bericht genannt). Der PDF-Bogen markiert die Angabe in der Skizze (Kreuz im Raster, eingekreistes Behältnis,
  Kammer-Nr. auf der Linie); ohne Angabe bleibt er unverändert.
- **Sammel-PDF der benutzten Bewertungsbögen (`GET /ergebnisse/boegen.pdf`, `ergebnis_boegen_pdf` in
  `app_web_eingabe.py`, 18.11.2026)**: Knopf „Benutzte Bögen als PDF“ in der Ergebnistabelle (Link ohne
  JavaScript, trägt den Filter `lk`/`nr`/`q` mit). Beide Rollen, `@_termin_erforderlich`, nur GET.
  „Benutzt“ (`_bogen_benutzt`): teilnehmender Teilnehmer, der den Filter erfüllt (`_tabellen_teilnehmer`
  wie die Tabelle, unbekannte Art/LK zählt wie „Alle“) und mindestens einen Punktwert, Disqualifiziert,
  Abbruch oder eine Notiz hat (nur Leerraum zählt nicht). Gedruckt wird der gespeicherte Stand, nicht
  die ungespeicherten Eingaben der Tabelle. Die PDF entsteht mit `pdf_export.erstelle_alle_bewertungsboegen_pdf(
  conn, BytesIO, teilnehmer_ids=..., nur_benutzte_disziplinen=True)` (Reihenfolge nach Teilnehmerliste/
  Startnummer, ED 1 Blatt, Dreikampf 2 Seiten; seit 20.11.2026 ein teilweise bewerteter Dreikampf ohne
  Status nur mit den Blättern benutzter Disziplinen), im Speicher, ohne Temp-Datei. Antwort: `application/pdf`
  als Anhang `Bewertungsboegen_<Verein>_<Datum>.pdf` (`secure_filename`), `Cache-Control: no-store` (nach
  `send_file` ausdrücklich gesetzt, da dessen Standard sonst den globalen Header verdrängt). Ohne benutzte
  Bögen oder bei jedem Fehler beim Erzeugen (auch fehlendes reportlab; nur ins Protokoll, nichts Internes
  in die Antwort) Redirect auf `/ergebnisse?boegen=keine|fehler` mit festem Hinweistext. `pdf_export`
  wird erst beim Aufruf importiert (kein reportlab-Import beim Start). **Web-Image:** enthält dafür
  `pdf_export.py`, `lr_abrechnung.py` (nur Standardbibliothek), `fonts/` (DejaVu, Lizenz in
  `THIRD_PARTY_LICENSES.txt`) und `reportlab` (bringt Pillow mit); weiterhin kein Qt, pypdf, pyzipper
  (Test `TestImportImWebImage`: `pdf_export` läuft mit genau den im `Containerfile` kopierten Dateien).
  **Notiz auf dem PDF-Bogen (`pdf_export._notiz_block`)**: nur wenn die Disziplin eine Notiz hat, klein
  (7 pt) in der rechten Spalte der Positionszeile neben der Skizze; höchstens 4 Zeilen und nie mehr, als
  die Spalte bis zur Unterkante der Skizze frei hat (mindestens 1), längere Notizen enden auf „…“ mit
  Hinweis „(gekürzt, vollständig im Web)“. Text wird erst gekürzt, dann für reportlab-Markup maskiert.
  Ohne Notiz bleibt der Bogen unverändert, die feste 2-Seiten-Aufteilung des Dreikampfs bleibt erhalten.
- **Ergebniserfassung bei großen Prüfungen (Lasttest 16.10.2026, Umbau O8 19.10.2026)**: Die
  Tabelle besteht aus Zellen (`QTableWidgetItem`) mit Delegates (`_PunkteDelegate`,
  `_DqDelegate` mit der Auswahlliste für „Disqualifiziert“ samt Grund (Zelle `_DqItem`, PO5 15.12.2026),
  `_AbbruchDelegate` mit der Auswahlliste
  `_AbbruchAuswahl` für den Abbruchgrund, Zelle `_AbbruchItem`, R7 1.0.55); ein Eingabefeld
  entsteht nur beim Bearbeiten. Tab/Umschalt+Tab springen
  über `_ErgebnisTabelle.moveCursor` nur durch bedienbare Zellen; Tests und Demo nutzen die
  Zellwert-Schnittstelle von `ErgebnisTab` (`punkte`, `punkte_eintragen`, `status_setzen` …),
  nicht die Zellen selbst. Die Tabelle wird beim Ansichtswechsel nur neu aufgebaut, wenn sich der Datenstand
  geändert hat (`ErgebnisTab._datenstand`: `total_changes` plus `PRAGMA data_version`).
  Das Speichern (`alle_speichern`) schreibt bis 200 Teilnehmer mit einem Commit je Ergebnis. Darüber nutzt es
  eine Transaktion (`_SAMMELSPEICHERN_UEBER_TEILNEHMER`, ganz oder gar nicht).
- **Modulzuschnitt (11.11.2026, mit Marco abgestimmt):**
  - `db.py` ist eine **Fassade** über neun Schichtmodule (Fassade statt Paket `db/`: `from db import …` und
    die `Containerfile` bleiben einfach); Schichten verweisen nur nach unten, geprüft von `test_db_fassade.py`.
    In Tests ersetzt `db_testhilfen.patch_db` einen Namen in allen Schichtmodulen, weil `patch("db.NAME")`
    interne Aufrufe nicht erreicht.
  - **Rahmen (23.12.2026):** Das Hauptfenster zeigt die Ansichten über `AnsichtenRahmen` (`desktop_seitenleiste`).
    Jede Ansicht hat einen festen Schlüssel („teilnehmer“, „zeitplan“ …); Code, Demo, Hilfe-Anker, Selbsttest und
    Werkzeuge wechseln nur über `oeffnen(schlüssel)`, nie über Position oder Titel. Eine neue Ansicht braucht einen
    Eintrag in `ANSICHTEN`, eine Fabrik unter `spaete` in `HauptFenster._termin_setzen` samt Klassenattribut
    `… = _spaete_ansicht("schlüssel")` und einen Hilfeabschnitt `<h3 id="schlüssel">`. Der Inhalt liegt in einem Rollbereich, eine Ansicht verlangt also keine Fenstergröße.
    Die Klassen heißen teils noch `…Tab` (früher Reiter). Überblick, Teilnehmer und Ergebnisse entstehen beim
    Öffnen des Termins, die übrigen erst beim ersten Zeigen oder Zugriff (`_spaete_ansicht` in `app.py`); ihre
    Signale verbindet `_ansicht_verbinden`. Code, der nur auffrischen will, fragt vorher `rahmen.ist_gebaut`.
  - **Bausteine (23.12.2026):** Kopfzeile, Karten, Schilder, Fußleiste und Tabellenstil kommen aus
    `desktop_bausteine`, Farben und Größen nur aus `desktop_darstellung`; eine Ansicht setzt kein eigenes
    Stylesheet. Ein Baustein entsteht erst, wenn ihn zwei Ansichten brauchen.
  - Die Ansichten liegen je in eigener Datei (`desktop_teilnehmer`, `desktop_formular`, `desktop_rangliste` …);
    sehr große Klassen sind teils als **Mixin** auf Dateien verteilt (`_ErgebnisSpeichernMixin`,
    `_ErgebnisEingabeMixin`, `_ErgebnisDqMixin`, `_DemoSchritteMixin`), weil ihre Methoden viel gemeinsamen Zustand brauchen. Das senkt die Dateigröße,
    nicht die Kopplung; wo der Zustand klar trennbar war, gibt es echte Klassen (`RueckgaengigSpeicher`).
    Der Countdown der `DemoTour` bleibt bewusst in der Klasse (acht gemeinsame Zustände, viele Teststellen).
  - Die GUI-Tests teilen sich Fixtures über `gui_hilfen.py` (`from gui_hilfen import *`, `__all__` mit allen
    Namen, auch den automatischen Fixtures). Ein Sternimport verdeckt fehlende Namen vor ruff; Namen
    deshalb auch im Test explizit importieren, wenn sie dort direkt gebraucht werden.
- **Benutzerkonten statt gemeinsamem Zugangscode**: zwei Rollen (Administrator, "Nur
  Eintragen"), global über alle Termine (nicht mehr an einen einzelnen Termin gebunden).
- **Datei-Upload/Download statt direktem Dateizugriff des Containers**: funktioniert
  unabhängig davon, ob Container und Desktop-App auf demselben Gerät laufen.
- **Sicherheitsgrundsätze (Sicherheitsprüfung 03.10.2026, Details in `Fortschritt.md` und
  `berichte/Sicherheitspruefung-2026-10/`)**:
  - Termin-Dateien und Sicherungen gelten als fremde Eingaben: `init_db` entfernt fremde
    Trigger und Views, Sicherungs-ZIPs haben Obergrenzen und lehnen Pfadanteile und
    Windows-Gerätenamen ab.
  - Namen erscheinen in Qt nie als HTML: Meldungsfenster sind global auf reinen Text
    umgestellt (`meldungsfenster_als_klartext`), Rich-Text-Stellen nutzen `html.escape`. In
    PDFs geht jeder Nutzertext über `_p_wert` (`_datum_kurz` und `_euro_text` liefern schon
    maskiert, weil ihr Ergebnis immer in einen Paragraph geht).
  - Web:
    - Die Session ist an eine Konto-Kennung gebunden (`db._konto_kennung`).
    - Schutz-Header werden zentral in `after_request` gesetzt.
    - Abmelden geht nur per POST.
    - Platzhalter-Geheimnisse werden beim Start abgelehnt.
  - Container-Verwaltung im Programm (nur Windows, 25.12.2026):
    - Der Container hat immer genau die Version des Programms; geprüft im Image, vor jedem Start und am laufenden Dienst
      (`GET /api/version`, ohne Anmeldung, nur die Versionsnummer aus der Fußzeile).
    - Unter WSL sind veröffentlichte Ports nur am Rechner selbst erreichbar. Der Proxy hört auf `127.0.0.1:5444`
      (Programm) und `127.0.0.1:5446` (Handys). Erst „Freigeben…“ legt die Weiterleitung `0.0.0.0:5443` → 5446 und die
      Firewall-Regel an (nur private Netze, nur lokales Subnetz). Die zwei Eingänge zählen Anmeldeversuche getrennt.
    - Ändernde Schritte laufen rechnerweit einzeln (Sperrdatei im Temp-Ordner), auch bei zwei Programmfenstern.
    - Kein Autostart (`--restart no`), kein `prune`, die Podman-Maschine wird nie beendet.
    - Keine eigene Sicherung der Web-Datenbank (maßgeblich sind Termin-Datei und ZIP-Sicherung), nur die Kopie beim
      Aktualisieren.
  - Container (H-2/H-3, 05.10.2026):
    - Geheimnisse (DB-Passwort, Session-Schlüssel, Einrichtungs-Code) kommen als
      Compose-Secrets aus `secrets/*.txt`, nicht aus der Umgebung; eine leere oder nicht
      lesbare Datei bricht den Start ab. Das DB-Passwort geht getrennt vom DSN an psycopg2
      (`db.verbinde_postgres_server(dsn, password)`).
    - `python`- und `postgres`-Basis sind per Digest festgelegt, das Web-Image per
      Versions-Tag (zieht `bump_version.py` mit).
    - Der web-Dienst läuft mit nur lesbarem Dateisystem (`/tmp` als tmpfs), ohne
      Capabilities und mit `no-new-privileges`.
  - Desktop-Installer (H-4): `CloseApplications=yes`. Qt 6 fragt beim Beenden durch das
    Setup nur über `commitDataRequest`; dort speichert die App automatisch und kann bei
    ungespeicherten Resten ablehnen. `closeEvent` kommt erst nach der Zusage.
  - Laufendes Programm beim Update (05.10.2026): Das Programm meldet sich per benanntem
    Mutex an (`desktop_programm.laufkennung_setzen`, lokal und `Global\`), `installer.iss` prüft ihn mit
    `AppMutex`. So erkennt das Setup das Programm auch dann, wenn ein Virenscanner die EXE
    offen hält und der Restart Manager deshalb gar nicht schließt.
  - CI: Schreibrechte nur in den Veröffentlichungs-Jobs, Actions auf Commit-Hashes, feste
    Werkzeugversionen.

### API für den Desktop (`/api/`, `app_web_api.py`, Blueprint `api`)

Das Desktop-Programm veröffentlicht Termine und holt Web-Ergebnisse über eine JSON-Schnittstelle
des Web-Backends, angemeldet mit dem Web-Administrator-Konto. Sie liegt nur hinter HTTPS: vor
`web` steht der Caddy-Proxy aus `compose.yaml` (extern `https://<Rechner>:5443`, im Container
8443) mit einem langlebigen, selbst signierten Zertifikat aus `secrets/tls/` (erzeugt von
`tools/zertifikat_erzeugen.ps1`; der Desktop prüft dessen SHA-256-Fingerabdruck). Der Port 5000
des Web-Dienstes ist nicht mehr veröffentlicht; das Session-Cookie ist `Secure`.

Anmeldung: `POST /api/login` liefert ein signiertes Token (itsdangerous, Schlüssel `secret_key`,
eigenes Salz, 8 Stunden). Alle weiteren Routen außer `GET /api/version` verlangen `Authorization: Bearer <Token>` und
prüfen bei jeder Anfrage gegen die Datenbank, dass das Konto noch existiert (Konto-Kennung) und
Administrator ist. Cookie-Sitzungen zählen unter `/api/` nie; nur darauf beruht die CSRF-Ausnahme
in `_csrf_pruefen`. Ratenbegrenzung nur für den Login: 10 Fehlversuche je
Client-IP in 15 Minuten (nicht je Benutzername, damit niemand den Admin-Namen sperren kann), dann 429 mit `Retry-After` (Zähler im Prozessspeicher; die Client-IP
kommt über `X-Forwarded-For` des Proxys und waitress `--trusted-proxy`). Fehler sind immer
`{"fehler": "<deutscher Text>"}` mit passendem Status. Datumswerte sind ISO-Text.

| Route | Anfrage | Antwort (Erfolg) | Fehler |
|---|---|---|---|
| `POST /api/login` | JSON `{"benutzername", "passwort"}` | 200 `{"token": str, "gueltig_sekunden": int}` | 400 kein gültiges JSON, 401 falsch, 403 kein Admin, 429 gesperrt |
| `GET /api/termine` | - | 200 `{"termine": [{"schema_name", "verein", "ort", "datum", "anzahl_teilnehmer", "lesbar", "kennung", "veroeffentlicht", "upload_kennung"}]}` (`lesbar` false: Tabellen des Termins fehlen oder sind beschädigt; `kennung` steht für genau diesen Termin, auch nach einem Neuanfang des Servers; `veroeffentlicht`: Zeitpunkt nach ISO 8601; `upload_kennung`: was das Desktop-Programm beim Hochladen mitgeschickt hat, sonst null; beide seit 26.12.2026) | 401, 403 |
| `POST /api/termine` | multipart, Feld `sqlite_datei` (Endung `.sqlite`, höchstens 100 MB), freiwillig `upload_kennung` (64 Hexzeichen) | 201 `{"termin": {"schema_name", "verein", "ort", "datum", "anzahl_teilnehmer", "lesbar", "kennung", "veroeffentlicht", "upload_kennung"}, "dublette_hinweis": str oder null}` | 400 Datei fehlt, falsche Endung, keine gültige Termin-Datei oder ungültige `upload_kennung`, 401, 403, 413 zu groß, 500 |
| `GET /api/termine/<schema_name>/ergebnisse` | - | 200 `{"teilnehmer": [...], "pruefwert": str, "kennung": str}` (Schlüssel unten; `pruefwert` steht für genau diesen Stand; beide seit 25.12.2026) | 401, 403, 404 Schema ungültig oder unbekannt, 409 Termin nicht lesbar, 500 lässt sich nicht öffnen |
| `POST /api/termine/<schema_name>/loeschen` | JSON `{"pruefwert": str}` | 200 `{"geloescht": true}` | 400 kein Prüfwert, 401, 403, 404 gibt es nicht (mehr), 409 seitdem geändert oder nicht lesbar (nichts gelöscht), 503 gerade belegt (später erneut), 500 |

**Ersetzen eines Termins** (`desktop_web._ersetzen`): holen, neu hochladen, nachsehen (Starter und Werte wie in der Datei), dann den
alten löschen. Prüfen und Löschen laufen auf dem Server in einer Transaktion mit exklusiver Sperre
(`db_web.loesche_termin_wenn_unveraendert`). Bis das Löschen bestätigt ist, bleibt der alte Termin der zugeordnete; die
`upload_kennung` des neuen steht in `web/ersatz/<Hash>`, schon vor dem Hochladen. Bei 409 wird der neue mit seinem eigenen Prüfwert
wieder entfernt, bei offenem Ausgang bleiben beide, und das nächste Veröffentlichen räumt auf, wenn der neue noch genau dem
hochgeladenen Stand entspricht und in ihm nichts steht, was in der Datei fehlt. Vor dem Hochladen vergleicht `db.nur_im_web` das
Geholte noch einmal unmittelbar mit der Datei, ohne die Vergleichsbasis: Was im Web anders steht, nennt eine Rückfrage. Fehlt `pruefwert` (ältere
Web-Version), wird nicht ersetzt.

Stehen mehrere da, gilt derselbe Ablauf für alle zusammen (seit 26.12.2026), aber nur für Termine, die dieser Rechner nachweislich aus
dieser Datei veröffentlicht hat und die in Verein und Datum zur Datei passen (`desktop_web._ersetzbare`). Der Nachweis hat zwei Teile
(`_von_hier`): die Tabelle `web_eigen` in der Datei und die `upload_kennung` in den Einstellungen (`web/eigene_uploads`, vor jedem
Hochladen gemerkt, die letzten 500). Fehlen die Einstellungen, wird nichts davon gelöscht, und das Fenster sagt, warum. Alle anderen nennt
das Programm nur. Ein einzelner Termin ohne Nachweis lässt sich nach einer Warnung ersetzen, vorgewählt ist „Abbrechen“ (Marco
26.12.2026). Einen eigenen mit anderem Verein oder Datum löscht derselbe Ablauf nur nach einer eigenen Frage (`_fruehere_klaeren`, Vorgabe
„Stehen lassen“) und nur, wenn alle seine Teilnehmer in der Datei stehen (`db.teilnehmer_vergleichen`): Sie kann für eine neue
Prüfung weiterverwendet sein. Steht in
einem bekannten Termin (`_bekannte`: veröffentlicht oder schon einmal geholt), der stehen bleibt, etwas nicht Geholtes
(`db.neues_im_web`), fragt das Programm vorher (`_mitholen`: mitholen, ohne ihn weiter oder abbrechen), und die Erfolgsmeldung nennt
alle, die noch da sind. Beim Holen gilt dieselbe Frage für bekannte Termine mit anderem Verein oder Datum. Für einen
zurückgestellten Termin entsteht auch kein Beleg „geholt“ (`web_beleg.py`). Jeder alte wird einzeln geprüft gelöscht, der zugeordnete zuerst.
Nach dem ersten bestätigten Löschen ist der neue der zugeordnete und wird nicht mehr entfernt: Nur in ihm stehen noch die Ergebnisse
des gelöschten. Hat jemand inzwischen in einem alten eingetragen, bleibt dieser stehen, und das Programm fragt neu. Einen eigenen
Merker für diesen Fall braucht es nicht: Mehrere eigene Termine führen beim nächsten Veröffentlichen wieder in denselben Ablauf.
Ein Widerspruch zwischen den Terminen hält alles vor dem Hochladen an.

Veröffentlichen, Ersetzen und Holen arbeiten von Anfang bis Ende mit einer Verbindung (`desktop_web._Sitzung.verbindung`: Adresse,
Konto, Fingerabdruck, festgelegt beim Klick). Ist inzwischen eine andere eingestellt (zweites Programmfenster), schickt
`mit_web_anmeldung` nichts mehr und meldet, was bis dahin geschehen ist (`_Sitzung.geschehen`).

**Vergleichsbasis: nur hier Geändertes bleibt, bei beiden gilt das Web** (Marco 25.12.2026, `db_web_basis.py`). Beim Holen entscheidet `entscheide` je Wert
(Punkte je Disziplin, Disqualifikation, Abbruch, Notiz, Skizze) aus drei Ständen: Termin-Datei, Web und Basis, also dem Web-Stand,
den das Programm zuletzt gesehen hat (beim Veröffentlichen der hochgeladene, danach der geholte).

- Sie steht in der Termin-Datei, Tabelle `web_basis`: je Web-Termin (`kennung`) und Teilnehmer-ID im Web die zugehörige ID in der
  Datei, die Werte und das Paar der Angaben, für das feststeht, dass es derselbe Start ist. Werte und Basis eines Teilnehmers
  werden in einer Transaktion geschrieben. Eine ältere Kopie der Datei bringt deshalb auch ihre ältere Basis mit und holt alles
  Fehlende noch einmal; auf einem anderen Rechner gilt sie ohne Einstellungen.
- Bei den Werten steht unter `geholt` auch, welcher Wert aus diesem Web-Termin wirklich in die Datei kam und welche er dort ersetzt hat.
  Berichtigt ein Richter im neueren von zwei Web-Terminen, ist der frühere Wert im älteren damit überholt: keine Frage vor dem Stoppen,
  nichts im Bericht (`db_sync._nach_ueberholt`, Marco 27.12.2026: Die letzte Änderung zählt). Gleiche Werte allein genügen nicht, denn beim
  Veröffentlichen kommt der Wert der Datei ja ins Web. Kam für den Teilnehmer etwas aus einer Kopie zurück oder ist die Reihenfolge der
  Termine unbekannt, fragt das Programm.
- Nicht Übernommenes (nicht zugeordnet, Fehler, ohne Antwort) rückt die Basis nicht weiter und gilt beim nächsten Mal wieder als
  neu. Beim Zurückholen eines gelöschten Teilnehmers aus einer Kopie entfällt seine Basis, beim Zurücksetzen einzelner Ergebnisse
  (`ergebnis_werte_wiederherstellen`) die Basis der Werte, die danach leer sind.
- `web_upload` merkt vor jedem Hochladen den Stand und eine zufällige Kennung vor. Der Server legt sie zum Termin ab (Spalte
  `termin_registry.upload_kennung`, in derselben Anweisung wie der Termin) und nennt sie in der Terminliste. Bleibt die Antwort aus
  oder endet das Programm, erkennt es den Termin nur daran wieder (`basis_nach_upload`), nie an gleichen Teilnehmern. Nennt der
  Server keine (ältere Web-Version), wird nichts von selbst zugeordnet; das Programm fragt dann wie bei jedem fremden Termin.
- Es gibt drei Stufen. „Aus dieser Datei“ (Kennung in `web_upload`, danach `web_eigen`) gilt auch für eine Kopie der Datei auf einem
  zweiten Rechner oder aus einer Sicherung; solche Termine werden zugeordnet, und einen einzelnen ersetzt das Programm nur nach Rückfrage. „Von diesem Rechner
  hochgeladen“ (Kennung zusätzlich in `web/eigene_uploads`) ist die Voraussetzung, um einen von mehreren oder einen früheren zu
  löschen. „Von diesem Rechner
  beim Ersetzen angelegt“ (Kennung zusätzlich in den Einstellungen, `web/ersatz/<Hash>`) ist die Voraussetzung, um einen unfertigen
  Termin ohne Rückfrage wieder zu entfernen.
- Beim Löschen eines Teilnehmers gehen seine Zeilen in allen Tabellen mit. Kommt er durch „Rückgängig“ oder aus einer Kopie zurück,
  fehlt für ihn der Vergleich: Dann gilt, was im Web eingetragen ist, und die Rückfrage vor dem Holen nennt ihn.
- Ohne Basis löscht ein leerer Wert im Web nichts (Marco 26.12.2026): Niemand weiß, ob er dort entfernt wurde oder nie stand. Der
  Wert der Datei bleibt, der Bericht nennt ihn (`im_web_leer`, `nur_hier`), und die neue Basis hält das leere Web fest, nicht den
  behaltenen Wert. Das gilt je Teilangabe (`zusammengefuehrt`): ein Grund oder die Kammer zum selben Behältnis bleibt auch dann,
  wenn im Web der Rest eingetragen ist. Disqualifikation und Abbruch sind unabhängig und stehen danach nebeneinander. Wege ohne
  Kennung (`kennung=None`) haben nie eine Basis: Dort kommt eine Rücknahme im Web nur als Zeile im Bericht an.
- Übernommen wird je Start 1:1. Ist ein Hund (oder bei unsportlichem Verhalten ein Hundeführer) danach nur bei einem Teil seiner
  Starts disqualifiziert, nennt der Bericht es (`dq_teilweise`, `dq_uneinheitlich`, nur neue PO). Der Hinweis wird aus dem Stand der
  Datei berechnet, auch im nachgeholten Bericht, und hält das Ersetzen nicht auf.
- Kennt die Datei mehrere passende Web-Termine, werden sie zusammen geholt (`importiere_web_staende`); die Reihenfolge ist ohne
  Bedeutung, echte Widersprüche werden genannt und nicht übernommen. Beendet wird ein Widerspruch durch einen Wert am PC und ein Ja
  auf die Frage, ob er gilt (`Widerspruch`): Dann rückt die Basis beider Termine weiter. Ohne Frage ginge es nicht, denn der Wert hier
  kann auch nur aus dem zuerst geholten Termin stammen.
- Ohne Basis (ältere Veröffentlichung, älterer Server ohne `kennung`) gilt, was im Web eingetragen ist.
- `web_eigen` nennt die Termine, die aus dieser Datei veröffentlicht wurden. Die Basis allein sagt das nicht, sie entsteht auch beim
  Holen aus einem fremden Termin.
  Zu jedem steht dort auch, wo und unter welchem Namen er zuletzt im Web war. Fehlt er dort beim nächsten Mal und steht seine
  Kennung nicht in den Einstellungen unter `web/selbst_geloescht`, nennt ihn das Programm einmal (`_verschwundene_nennen`). Dort steht
  je Kennung auch, aus welcher Datei heraus gelöscht wurde: Eine andere Kopie auf demselben Rechner bekommt einen eigenen Hinweis.
- `web_bericht` hält je Teilnehmer, was das Holen geändert hat, geschrieben in derselben Transaktion wie die Werte. Sobald der
  Bericht zu sehen war, wird sie geleert; sonst zeigt ihn das Programm beim Öffnen und vor dem nächsten Holen oder Veröffentlichen
  (`offenen_bericht_zeigen`). Löschen eines Teilnehmers nimmt seine Zeilen mit, „Rückgängig“ bringt sie zurück.
  Danach steht der Inhalt in `web_bericht_letzter` (`bericht_gesehen`) und lässt sich unter „Ergebnisse eintragen“ noch einmal
  ansehen (`letzten_bericht_zeigen`), bis ein Bericht mit Neuem ihn ersetzt.
- `holen_vorschau` rechnet vor der Rückfrage auf demselben Weg wie die Übernahme, was neu ist, ohne zu schreiben. Übernommen wird
  genau der verglichene Stand; was ein Richter danach einträgt, kommt beim nächsten Holen.
- Diese Tabellen entstehen erst bei Bedarf und haben keine Fremdschlüssel: Ältere Programmversionen übergehen sie und lassen
  höchstens eine zu alte Basis zurück. Datensicherung und automatische Kopie enthalten sie, die hochgeladene Datei nicht:
  `db_sync.kopie_zum_hochladen` legt sie neu an, nur mit dem, was der Server übernimmt (`kopiere_termin_daten`). Gelingt das nicht,
  wird nichts vorgemerkt und nichts hochgeladen.
- Browser-Weg und `sync_termin.py` nutzen dieselbe Regel. Fragen können sie nicht: Im Web gelöschte Punkte bleiben und werden
  genannt.

`teilnehmer` enthält alle Teilnehmer des Termins nach Startnummer sortiert (auch ohne
Startnummer; `db_sync._zuordnung` ordnet sie über Name, Hund und Prüfung zu, wenn das eindeutig ist),
mit genau den Feldern, die `db_sync._teilnehmer_merkmale` und `importiere_ergebnisse_nach_startnummer`
aus der Quelle lesen. Der Desktop fährt diese Logik damit ohne zweite Datenbankverbindung.

| Schlüssel je Teilnehmer | Typ | Verwendung im Rückimport |
|---|---|---|
| `startnummer` | Zahl oder `null` | Zuordnung zum Teilnehmer der Termin-Datei |
| `nachname`, `vorname` | Text | Plausibilitätsprüfung (Nachname) und Meldungstexte |
| `rufname_hund` | Text | Plausibilitätsprüfung |
| `art` | `"ED"` oder `"DK"` | Plausibilitätsprüfung |
| `stufe` | 1, 2 oder 3 | Plausibilitätsprüfung |
| `disziplin` | `"Trümmerfeld"`, `"Flächensuche"`, `"Behältnisstrecke"` oder `null` | Plausibilitätsprüfung (nur bei ED) |
| `ergebnis` | Objekt oder `null` | Zeile der Tabelle `ergebnisse` (`get_ergebnis`), Schlüssel unten |

`ergebnis`: `teilnehmer_id` (Web-seitige ID, ordnet die Vergleichsbasis zu),
`suche_truemmerfeld`, `anzeige_truemmerfeld`, `suche_flaechensuche`, `anzeige_flaechensuche`,
`suche_behaeltnis`, `anzeige_behaeltnis` (je Zahl oder `null`; sie überträgt der Rückimport über
`DISZIPLIN_SPALTEN`), dazu `disqualifiziert`, `abbruch` (0/1), `abbruch_grund` (Text oder `null`),
`abbruch_grund_neu` (Abbruchgrund der neuen PO, den `abbruch_grund` wegen seines CHECK nicht annimmt; Text oder
`null`), `dq_grund` (Grund der Disqualifikation; Text oder `null`; fehlt bei älteren Servern, dann bleibt der Grund
der Datei), `stechen_sieger` (0/1) und die Bogen-Notizen `notiz_truemmerfeld`, `notiz_flaechensuche`,
`notiz_behaeltnis` (Text oder `null`, Online-Bewertungsbogen). Kontaktdaten der Teilnehmer gehören bewusst nicht zur Antwort.

## 4. Test-Suite-Struktur

Mindestens ein Testmodul je Kern-Modul (Zuordnung in der Tabelle oben - nicht 1:1: die
Desktop-Module teilen sich `test_gui_*.py`, `db_import.py` wird in `test_db.py` mitgeprüft,
`sync_termin.py` in `test_ende_zu_ende_web.py`, `templates/` haben keine eigenen), plus Besonderheiten:

- **PostgreSQL-Tests** (`Test*Postgres`-Klassen in `test_db.py` sowie `TestAppWebPostgres` in
  `test_app_web.py`: Login, Terminwahl, Ergebniserfassung und Rückimport per HTTP gegen einen
  echten Server, ohne Mocks) brauchen `SHS_TEST_POSTGRES_DSN` + `psycopg2` - laufen in der CI
  (Service-Container in `tests.yml`), werden sonst übersprungen (`skipTest`). Lokal geht es
  mit einem Wegwerf-Container (`podman run --rm -p 55432:5432 -e POSTGRES_USER=shs_test
  -e POSTGRES_PASSWORD=shs_test -e POSTGRES_DB=shs_test docker.io/library/postgres:16`);
  die Tests setzen die Datenbank selbst zurück und lassen sich beliebig oft wiederholen.
- **GUI-Tests** (`test_gui_*.py`) brauchen PySide6 + `pytest-qt`; `test_theme.py` braucht
  PySide6 (importiert `desktop_darstellung`). Sie laufen lokal mit Anaconda und in der CI.
- **Zwei CI-Jobs** in `tests.yml` (seit 19.10.2026): `test` unter Linux mit PostgreSQL und
  `test-windows` unter Windows ohne PostgreSQL (dort keine Service-Container; die
  PostgreSQL-Tests überspringen sich), beide offscreen mit der ganzen Suite.
- **PDF-Inhaltstests** (`test_pdf_export.py`) brauchen `pypdf` - ohne pypdf wird der Großteil
  übersprungen. Test-/Dev-Abhängigkeiten stehen in `requirements-dev.txt`.
- **`test_app_web.py`** mockt (bis auf `TestAppWebPostgres`) die PostgreSQL-Klebefunktionen und
  läuft stattdessen echt gegen eine temporäre SQLite-Datei - dadurch überall lauffähig, ohne
  PostgreSQL zu brauchen.
- **Patch-Ziele bei Modulaufteilungen**: Tests ersetzen Namen per `patch("db.X")`/
  `monkeypatch.setattr("<modul>.X")`. Das wirkt nur in dem Modul, in dem der Aufrufer den Namen
  nachschlägt. Seit der Aufteilung von `app.py` (19.10.2026, O3–O6) gilt deshalb:
  - Ein Test patcht das Modul, in dem der Code liegt, z. B. `"desktop_verwaltung.sicherung_inhalt"`.
    `app.py` importiert nur noch, was es selbst nutzt, ein veralteter `"app.X"`-Patch scheitert
    also laut (AttributeError) statt still ins Leere zu gehen.
  - Namen, die mehrere Module selbst importieren (`termine_ordner`, `_db_fehler_anzeigen`,
    `_ausfuehren`, `_datei_gespeichert_melden`, `_aktualisiere_veranstaltung_feld`,
    `_zeitplan_pdf_exportieren`), ersetzt der Helfer `ueberall_ersetzen(monkeypatch, name, wert)`
    in allen Modulen aus `DESKTOP_MODULE` (`test_gui_*.py`). Ein neues Desktop-Modul gehört in
    diese Liste und in die Modulliste von `tools/screenshots.py`.
  - Ein autouse-Fixture lenkt `termine_ordner` in allen Desktop-Modulen, `db` und `db_sicherung`
    auf einen Temp-Ordner; kein Test schreibt in den echten Termine-Ordner.
  - Klassenattribute (`"app.QMessageBox.question"`) wirken überall, gleich über welches Modul.
  - Neue Desktop-Module importieren nie `app` (unter `python app.py`/der EXE lebt das
    Hauptfenster in `__main__`, ein `import app` lädt eine zweite Kopie). Was sie aus dem
    Hauptfenster brauchen, bekommen sie als Argument; gemeinsame Helfer stehen in
    `desktop_gemeinsam.py`. `desktop_demo.py` ruft Tab-Methoden über die übergebene
    Fenster-Instanz auf; Demo-Tests patchen `desktop_demo.X` bzw. `db.X` (nur für Namen, die in `desktop_demo.py` bleiben, z. B. `init_db`, `datetime`, `DemoTour`; verschobene Namen stehen in `desktop_demo_panel.py` bzw. `desktop_demo_schritte.py`). Für Namen, die mehrere Desktop-Module importieren, gibt es `ueberall_ersetzen` in `gui_hilfen.py` (Liste `DESKTOP_MODULE` bei neuen Modulen ergänzen).
  - Die intern gepatchten `db`-Funktionen (Konten, PostgreSQL-Terminverwaltung, Sync) bleiben in
    `db.py`.
- Lokale Verifikation (ohne PySide6/psycopg2/pytest): Der unittest-Befehl in `CLAUDE.md` („Tests lokal
  ausführen“) nennt alle Testmodule und deckt alles außer GUI- und echten Postgres-Tests ab.

## 5. Woher kommt was (Verweise)

- Fachlicher Hintergrund/Migrationsplan: `Grobkonzept.md`
- Entscheidungs-/Fix-Historie: `Fortschritt.md` (laufender Monat) und `historie/` (ältere Monate);
  offene und zurückgestellte Punkte: `OFFEN.md` mit `entscheidungen/`; Prüfberichte: `berichte/`;
  ausführliche Modulbeschreibung: `Modulreferenz.md`
- Web-Deployment im Detail: `README_CONTAINER.md`
- Installer/Signierung im Detail: `README_INSTALLER.md`, `CODE_SIGNING_POLICY.md`

## 6. Arbeitsweise mit Subagents (mit dem Nutzer am 20.09.2026 abgestimmt)

Kurzfassung - die vollständige, für jede Sitzung geltende Fassung steht in `CLAUDE.md` im
Repo-Wurzelverzeichnis (wird von Claude-Sitzungen, die in diesem Ordner arbeiten, automatisch
gelesen):

1. **Explore-Subagent vor neuen, nicht-trivialen Aufgaben** - statt ein großes Modul
   (`desktop_container.py`, `pdf_export.py`, `desktop_web.py`, `desktop_zeitplan.py`) komplett zu lesen, zuerst einen schnellen Such-Subagent die relevante
   Stelle lokalisieren lassen.
2. **Bereichs-Subagents bei bereichsübergreifenden Änderungen** - betrifft eine Änderung
   mehrere der drei Bereiche Desktop (`app.py`+`desktop_*.py`), Web (`app_web.py`+`app_web_*.py`+`templates/`)
   und Daten (`db.py`+`db_import.py`/`db_sicherung.py`), parallele Subagents je Bereich statt sequenziell.
3. **Differenzierte QS-Rollen statt identischer Aufträge** - die monatliche QS-Prüfung
   (Scheduled Task) gibt den 3 Subagents jetzt unterschiedliche Schwerpunkte: Sicherheit /
   Korrektheit & Edge-Cases / Wartbarkeit & Stil - statt 3x denselben allgemeinen Auftrag.
4. **Unabhängiger Verifikations-Subagent nach der Umsetzung** - vor der Fertigmeldung prüft ein
   separater Subagent Diff und Tests gegen, zusätzlich zum eigenen Testlauf - vor allem bei
   sicherheitsrelevanten Änderungen.

Nimmt keiner dieser Subagents selbst Code-Änderungen an bereits abgeschlossenen, vom Nutzer
freigegebenen Ständen vor - der etablierte Prozess (jeder Befund wird einzeln besprochen, erst
nach explizitem Go umgesetzt) gilt unverändert.
