# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 12.2026).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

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
- Noch nicht ausgeliefert, kein Commit.

## 01.12.2026: November 2026 nach `historie/2026-11.md` verschoben

Der Monat November 2026 steht unverändert in `historie/2026-11.md`; Verweise der Form „Fortschritt.md „Titel““ in `OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.
