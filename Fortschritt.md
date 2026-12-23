# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 12.2026).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

## 23.12.2026: Rückfrage beim Prüfungswechsel nach der Bewertung, Entwurf der neuen Oberfläche (Marco)

- **Programm:** Wird bei einem schon bewerteten Team die Prüfung geändert, fragt das Teilnehmerfenster beim Speichern
  „Schon bewertet“ (Vorgabe „Nein“, keine Sperre). Bisher wurde z. B. nach Dreikampf → Trümmer LK 1 ohne Hinweis nur noch
  das Trümmerfeld gewertet; die Punkte bleiben wie bisher in der Datei. Der Text nennt die Folge nach dem gespeicherten
  Stand: was nicht mehr zählt, welche Punkte fehlen, ob Disqualifikation oder Abbruch bleibt. **Marco
  23.12.2026:** Wortlaut passt; „Ummeldung zu spät“ und „Schon bewertet“ bleiben zwei Fragen; steht der Termin im Web,
  kommt ein kurzer Hinweis dazu, dass Web-Ergebnisse des Teams nur bei gleicher Prüfung hier und im Web übernommen werden. Tests in `test_gui_ummeldung.py`, Handbuch und
  Hilfe ergänzt. Nicht committet, geht mit dem nächsten Build.
- **Entwurf:** Klickbarer Entwurf mit Seitenleiste und Überblick, sieben Testrunden mit simulierten Personas,
  Entscheidungen, Zweck des Zeitplans und Probe in PySide6: `berichte/Design-Entwurf-2026-12/ERGEBNIS.md`. Für eine
  Umsetzung gilt der Skill `shs-oberflaeche`, vorher `shs-grill`. Marco 23.12.2026: Grundschrift 11 pt im ganzen
  Programm, aber erst mit der neuen Oberfläche; die zweite Probe in PySide6 („Ergebnisse eintragen“) steht.
- **Web und Prüfungswechsel (Marco 23.12.2026, „passt alles“, umgesetzt):** Der Satz „Der Termin steht im Web: Ergebnisse
  dieses Teams werden von dort nur übernommen, wenn die Prüfung hier und im Web dieselbe ist.“ steht in der Rückfrage
  und bei jedem Prüfungswechsel schon in der Maske, auch ohne Ergebnisse in der Datei. Statt „bisherige Nummer
  behalten“ rät das Programm: erst holen, dann ändern, dann neu veröffentlichen, bis dahin tragen die Richter nichts ein (Zusatz aus der
  Verifikation: solche Eintragungen fehlten sonst ohne Meldung). Grenze: Erkannt wird nur eine
  Veröffentlichung von diesem Rechner aus.
- **Einbau der neuen Oberfläche:** von Marco am 23.12.2026 beauftragt („Einbauen“); Fragen vorab mit `shs-grill`.
  Runde 1 (23.12.2026): neue DQ-Regel (Grund Hundeführer gilt für alle Starts des Hundeführers) **und** Oberfläche zusammen;
  Oberfläche **alles auf einmal**, Auslieferung **erst komplett**, die alte Oberfläche wird **ganz ersetzt** (kein
  Schalter), dafür in der Hilfe „Früher hier, jetzt dort“.
  Runde 2 und 3 und der vollständige Plan: `berichte/Design-Entwurf-2026-12/PLAN-Einbau.md`.
- **Vormerkungen fürs Programm** (noch nicht umgesetzt) stehen dort in den Abschnitten Behältnisse, CSV und Disqualifikation.

## 17.12.2026: Website „Behältnisse“ für die neue PO (Marco)

Die 3D-Seite `docs/behaeltnisse/` (bisher nach der BLV-Bauanleitung zur PO 2022) wird für die PO ab 01.01.2027
neu erstellt und ersetzt die alte Seite vollständig. Grundlage: PO 5.7 (Behältnisse) und 12.3 (Behältnisstrecke).
Unterschiede zur alten PO: LK 1 runder 5-l-Eimer mit Deckel und Henkel, mit Beton verfüllt (bisher 5–10 l);
LK 2 rund (5 l, Beton) oder eckig (5–10 l, Boden mit Sand/Beton beschwert), Wahl des Vereins, gleich für alle;
LK 3 Behälter 10–30 l (bisher 20–30 l) mit 5 Kammern, Öffnungen 6–8 mm, „auch an der Oberseite“ (neu);
Strecke in einer Geraden, 1,50 m Mitte zu Mitte; Verleitungen LK 2: 2, LK 3: 4 und drei materialähnliche
Gegenstände in drei Behältnissen; keine Futterverleitungen mehr.

**Geklärt (Marco 17.12.2026):**
- Umfang: Einzelbehältnisse je LK, neue Ansicht der Strecke in 3D, Bauhilfe (Abdichtung, Beton, Lochgröße,
  Glasdeckel) bleibt, druckbarer Aufbauplan.
- LK 3: fünf Bauformen aus der PO (Holzkiste, Werkzeugkoffer, Aktenkoffer, Rucksack, Handtasche), in der Strecke
  in Varianten zu zehn unterschiedlichen Behältnissen kombiniert.
- Maße nur aus dem PO-Text und plausiblen Werten, Marco nimmt fachlich im Browser ab.
- LK 2: Umschalter rund/eckig für die ganze Strecke, keine Mischung („baugleich“, 5.7 „gleiche Voraussetzungen“).
- „Neu würfeln“: jede Verleitung und jeder materialähnliche Gegenstand in einem eigenen Behältnis, nie im
  Zielbehältnis; Eigengeruch an einem leeren oder Verleitungs-Behältnis, nie am Ziel.
- Belegung zusätzlich von Hand setzbar (Behältnis antippen), Anzahlen werden geprüft und als Hinweis gezeigt.
- Aufbauplan: A4 quer über „Drucken“ im Browser, 2D-Skizze, nichts gespeichert, kein Server.
- Online sofort nach Marcos Abnahme (reine Website, Hinweis „gilt ab 01.01.2027“ auf der Seite).
- Verleitungen (Spielzeug/Ausbildungsgegenstand) liegen auf dem Behältnis, im Plan ohne Kammer-Nr.
- „Neu würfeln“ würfelt für Suchgegenstand und materialähnliche Gegenstände auch die Riechkammer, von Hand änderbar.
- Bauhilfe (Gläser an der Innenwand, Abdichtung, Lochgröße) für alle Formen als Vorschlag, auf der Seite getrennt
  in „Vorgabe der PO (5.7)“ und „Bauvorschlag“; Betonrechnung nur beim runden Eimer, beim eckigen beschwerter Boden.
- LK 3: 5.7 verlangt keine Riechkammern aus Glas (Glas nur LK 1/2). Der Bauvorschlag nennt das Material als frei
  (z. B. Glas, Metalldose, fester Kunststoff), Hauptsache nach innen luftdicht; das Modell zeigt Gläser als Beispiel.

**Umsetzung in drei Etappen**, jede im Browser geprüft (Konsole, Mobil, Dunkel): (a) Formen als
Fabrikfunktionen, Einzelbehältnisse nach PO 2027; (b) Strecke mit eigener Kamera, Würfeln und Belegung von Hand
(Zeilen im Panel); (c) Aufbauplan als 2D-Ansicht und Druck A4 quer. Klassische Skripte, läuft weiter über
`file://` ohne Server.

**Umsetzung (17.12.2026, noch nicht gepusht, wartet auf Marcos Abnahme):** `docs/behaeltnisse/` neu aufgeteilt
in `index.html` (Seite, Stil, Druckstil A4 quer), `modelle.js` (Fabrikfunktionen: runder Eimer mit Beton-Innenleben
wie bisher, ein Kastenmodell mit Klappdeckel für eckigen Eimer und die fünf LK-3-Bauformen in je zwei Ausführungen,
Gläser liegend an der Wand oder im Deckel) und `app.js` (Ansichten „Behältnis“ und „Strecke“, Panel mit „Vorgabe der
PO“ und „Bauvorschlag“, Würfeln, Handbelegung mit Prüfung der Anzahlen, Aufbauplan). Fassungsvermögen wird angezeigt
und gegen 10–30 l (LK 3) bzw. 5–10 l (eckiger Eimer) geprüft. Im Browser geprüft: Desktop, Mobil, Dunkelmodus,
keine Konsolenfehler. `README.md` im Ordner, Titel und Beschreibung der Seite angepasst.

**Verifikation (17.12.2026):** PO-Texte, Würfel- und Prüfregeln (20.000 simulierte Würfe je LK ohne Verstoß) und
Fassungsvermögen bestätigt. Behoben: geteiltes Randmaterial und die geteilte Sprite-Geometrie wurden beim Neuaufbau
freigegeben, zwei veraltete Kommentare, Seite hinter dem offenen Aufbauplan per Tab erreichbar (jetzt `inert`).
**Geklärt (Marco 17.12.2026):** Jedes LK-3-Behältnis braucht eine Öffnung an der Oberseite (5.7); die Handtaschen
haben jetzt eine Kammer im Überschlag, fehlt sie, warnt die Zusammenfassung. `.claude/launch.json` (lokale
Website-Vorschau) wird nicht committet. Neues Vorschaubild `docs/bilder/behaeltnisse_strecke.png` für `og:image`;
dafür Direktlinks `#lk1`–`#lk3` und `#strecke-lk1`–`#strecke-lk3`.

## 16.12.2026: Prompt-Audit der Claude-Konfiguration (Marco)

Prüfung von `CLAUDE.md`, Agenten-Typen und Skills auf veraltete Angaben und auf Text für ältere Modelle
(Zielmodell Opus 5.5). Auf Marcos Wunsch übernommen:
- `qs-korrektheit`, `qs-wartbarkeit`, `desktop-pruefer`: lesen akzeptierte und abgelehnte Punkte jetzt in
  `OFFEN.md` Teil C (die „Noch offen“-Abschnitte in `Fortschritt.md` gibt es nicht mehr); Python-Hinweis an
  `CLAUDE.md` angeglichen (`python3` im PATH ist die Store-Variante).
- `desktop-pruefer`: Modulaufteilung korrigiert (Reiter in `desktop_teilnehmer.py`, `desktop_formular.py`,
  `desktop_ergebnis.py` usw.); `desktop-pruefung`: `TeilnehmerTab` mit Modul, Hinweis auf Zeilenangaben entfernt.
- `CLAUDE.md`: Explore- und Bereichs-Subagents nur noch, wenn die Suche bzw. die Teile groß und unabhängig sind
  (die Explore-Schritte in `aufgaben-abarbeitung` und bei geplanten Aufgaben bleiben); Verweis der akzeptierten
  QS-Funde auf `OFFEN.md` C1/C2. `AGENTS.md` neu erzeugt.
- Benutzerweiter Skill `senior-python-entwickler` (beide Kopien): Musterkatalog gekürzt, Nachdruck im Plan-Modus
  entfernt. Die Quelle in claude.ai muss Marco nachziehen, sonst überschreibt der Abgleich die Kopie.

Noch zu entscheiden (nicht geändert): Testlisten in `verifikation` und `shs-build` (11 statt 19 Module), Befehl
mit `python3` in `CLAUDE.md` gegen „immer Anaconda“, Ersetzungsskripte in `aufgaben-abarbeitung` gegen das
Edit-Werkzeug, `qs-sicherheit` liest noch die „Noch offen“-Abschnitte, Cowork-Skills `shs-projekt-workflow` und
`shs-grill` gegen `CLAUDE.md`, `verifikation` meldet erlaubte Doku-Commits, Befunde der Verifikation ohne Go in
`aufgaben-abarbeitung`, Codex-Plugin startet proaktiv schreibende Läufe.

## 16.12.2026: Kurzvorstellung für die neue PO (Marco)

Die Kurzvorstellung vom 23.11.2026 (PDF, 6 Folien, ohne Skript erzeugt) neu als
`tools/vorstellung_pdf.py` (ReportLab, gleiches Aussehen, Schrift und Bilder aus `docs/`). Neu: Stand
1.0.66, Hinweis zur PO ab 01.01.2027 auf der Titelseite, eigene Folie „Neue Prüfungsordnung ab
01.01.2027“ mit Schild „Im Programm ab Version 1.0.66“ (Texte aus den Release-Notes), Link zum
Handbuchabschnitt. Datei: `SHS-Pruefungsprogramm-Vorstellung_PO-2027.pdf` (außerhalb des Repos in
`Documents\SHS-Vorstellung`). Skript noch nicht committet.

## 16.12.2026: Version 1.0.66 (Build auf Marcos Anforderung)

- Gebündelt seit 1.0.65: neue Prüfungsordnung ab 01.01.2027 mit Umschaltung über das Prüfungsdatum (PO1 bis
  PO6: Gleichstand über die Suchleistung, zwei Einzeldisziplinen je Hund, Disqualifikation für alle Starts des
  Tages, Teilbewertung bei jedem Abbruch, Gründe für DQ und Abbruch, Verleitungen auf dem Bogen, Behältnis-Bedarf
  LK 3), Erkennung desselben Hundes über Chip oder Tätowierung, Ummeldefrist, Freitagsprüfungen, „PO Stand“ im
  Menü Hilfe, Demoprüfung nach der neuen PO, Befunde aus Funktions-, UX- und Lasttest, QS-Prüfung und
  Mutationstests, eine allgemein beschriebene Sicherheitskorrektur.
- Verifikation über alles seit 1.0.65 und Entscheidungen dazu: siehe „Verifikation vor dem Build 1.0.66“ oben.
  Beim Nachziehen der Screenshots gefundene Spaltenbreiten in der Ergebniserfassung behoben (dort beschrieben).
- `RELEASE_NOTES.md` für 1.0.66, alle Screenshots (Desktop und Web) neu, Beispielbild des Bewertungsbogens neu,
  `HANDBUCH.pdf` und `INSTALLATION_KURZ.pdf` neu.
- Tests: Unittest-Liste 1439 OK (251 übersprungen), gesamte Suite grün (2165 bestanden, 254 übersprungen).
- Commits erst mit dem Release pushen (Website nennt „ab Version 1.0.66“, Sicherheitskorrektur).
- Release 1.0.66 veröffentlicht (Marco 16.12.2026): Installer und Container grün, alle Dateien im Release
  (Setup, macOS AppleSilicon/Intel, AppImage, .deb); EXE-Selbsttest der installierten Version grün (20
  bestanden, Version geprüft). CI-Tests auf dem Tag grün (Linux mit PostgreSQL, Windows).
- QS-Bericht der neuen PO (alle Befunde behoben) nach dem Release aus `_unveroeffentlicht/` nach
  `berichte/QS-Pruefung-2026-12/` verschoben (Marco 16.12.2026).
- Build-Commit 66d8e1b, Altdaten 62991a1. Quellcode-Spiegel nachgezogen: 557 Dateien (Workflows auch in die
  Wurzel), Byte-Abgleich ohne Abweichung; nur im Spiegel liegen die lokalen Zugangsdaten (`.env`, `secrets/`).

## 16.12.2026: UX- und Lasttest der neuen PO (Marco)

Marco wollte vor dem Build einen ausführlichen UX- und Lasttest (Arbeitsstand 7f68648). Umfang mit ihm
abgestimmt: sechs Desktop-Personas (mit/ohne Handbuch) und vier Web-Personas wie im November, Szenario mit
der neuen PO (Termin 06.03.2027), Lasttest nur Desktop mit 200/500/1000 Meldungen; vier Sessions parallel,
ohne Änderungen am Programm. Berichte: `berichte/UX-Test-2026-12/` (Bericht-Desktop-A, Bericht-Desktop-B,
Bericht-Web, Persona-Protokolle) und `berichte/Lasttest-2026-12/Bericht.md`. Keine Funde mit
Sicherheitsbezug.

- **Noten:** Web gleich oder besser als im November (2,1–2,3). Desktop mit Handbuch 2 / 2–3 / 3, ohne
  Handbuch 2–3 bei allen; der Abstand kommt fast nur von den neuen PO-Sonderfällen, keine Aufgabe ist
  gescheitert. Desktop- und Web-Ergebnisse stimmen beim Abgleich überein.
- **Lasttest:** Bis 500 Meldungen alle Ziele eingehalten; bei 1000 liegen Neuaufbau, Sortieren und
  Ansichtswechsel darüber (Rückgang zwischen 19.10. und 1.0.62, nicht durch die neue PO).
- **Zusammengeführte Funde zur Planung:** `berichte/UX-Test-2026-12/aufgaben.md` (A1–A11 neue PO,
  B1–B11 Bedienung, W Web, L1–L6 Lasttest). Nachgeprüft: A1 (Desktop nennt nach einer DQ-Rücknahme nur
  zurückgezogene weitere Starts, das Web alle). Status: werden einzeln mit Marco geplant und erst
  danach umgesetzt.
- **Block A geplant (Marco 16.12.2026):** alle elf Punkte umsetzen, Einzelheiten in `aufgaben.md`
  unter „Entscheidungen … zu Block A“. Abweichend vom Vorschlag: A2 nur Vorgabe „Nein“ (kein Knopf
  „Als Ummeldung übernehmen“), A3 Freitag nur melden (keine Anhebung auf 12:00), A7 nur Texte.
  Blöcke B, W und L sind noch offen.
- **Block B geplant (Marco 16.12.2026):** alle Punkte wie vorgeschlagen umsetzen, Einzelheiten in
  `aufgaben.md` unter „Entscheidungen … zu Block B“. Zurückgestellt: bessere Verteilung um die
  Mittagspause (B9c, Wunsch für OFFEN.md). B10 ist ein Textwunsch, kein Sicherheitsfund. B11 wird bei
  der Umsetzung nachgestellt. Blöcke W und L sind noch offen.
- **Block W geplant (Marco 16.12.2026):** alle Punkte wie vorgeschlagen umsetzen, Einzelheiten in
  `aufgaben.md` unter „Entscheidungen … zu Block W“. W3 (alles oder nichts) bleibt. Anrede im Web
  einheitlich „Sie“, auch auf der Anmeldeseite.
- **Block L geplant (Marco 16.12.2026):** alle Punkte wie vorgeschlagen (L1/L2 beschleunigen, L3 Ursache
  per Bisektion suchen und mit Vorschlag zurück, L4 Werkzeug reparieren, L5 Handbuch-Satz, L6 ein Commit je
  Export). Damit sind alle Blöcke (A, B, W, L) geplant; die Umsetzung wartet auf Marcos Go.
- **Umsetzung (Marco: „in Sessions“):** sechs Sessions nach Dateibereichen (Daten/PDF/Sync,
  Teilnehmer/Termin/Import, Ergebniserfassung/Demo, Übersicht/Zeitplan/Sicherung/Hilfe, Web, Lasttest).
  Alle Punkte umgesetzt, je mit Test und Gegenprobe und eigener Verifikation; Messwerte: L1 Import-Abschluss
  bei 1000 Meldungen 5,2 s → 0,19 s, L2 je DQ 120–137 ms → 14–16 ms, L6 Export 8–11 s → 0,3 s (SQLite).
  B11a bestätigt und behoben (Pausen-Vorbelegung auch ohne eingefügte Pause); B11b ist kein Widerspruch
  (T7 vom 04.11.2026 gilt). L3: kein einzelner Commit, belegt sind 1.0.53 (+0,12 s) und 1.0.58 (+0,06 s),
  Bericht `berichte/Lasttest-2026-12/L3-Ursache.md`. Nachfragen aus der Umsetzung hat Marco entschieden
  (Liste in `aufgaben.md`, „Nachfragen aus der Umsetzung“); die Nachträge laufen in denselben Sessions.
- **Nachträge umgesetzt:** A6 Statustexte ohne „(Teilbewertung)“ (`shs_core.abbruch_statustext`, Desktop,
  Web, Sync-Bericht); bei wenig Platz zeigt die Abbruch-Zelle den Grund ohne Zusatz (Tooltip vollständig),
  damit die Ergebnistabelle bei 1280 px und „Sehr groß“ nicht querscrollt. B3, B4, B7, B8, B9b (auch
  Vordruck), B6 (auch Richter-Bedarf-PDF), B9e „(Teilbewertung)“ in Auswertung und Ergebnisliste, A4
  bei Dreikampf gesperrt, W13 nur neue PO. L3: verborgene Reiter laden erst beim Anzeigen, Kopfbalken ohne
  zweites Einlesen (neue Testdatei `test_gui_reiter_nachladen.py`); Ansichtswechsel unter Last 500
  Meldungen 0,83 → 0,50 s, 1000 Meldungen 1,11 → 0,78 s; C25 damit neu bewertet und akzeptiert. A8 und das
  stille Mitspeichern beim Beenden (ohne DQ-Fenster) in `app.py` angeschlossen. Mittagspause-Wunsch als B25
  zurückgestellt. Neue Namen in `db.py` eingetragen. Gesamte Test-Suite grün (2147).
- **Arbeitsregel (Marco 16.12.2026):** Fachfragen gebündelt vorab klären (`CLAUDE.md`, Abschnitt
  „Fachfragen gebündelt klären, bevor umgesetzt wird“).
- **Doku nachgezogen:** Handbuch, README, UML, Modulreferenz, Architektur, `PO_01012027.md` (R18).
- **Verifikation (16.12.2026):** Übergänge zwischen den Sessions, wiederhergestellte Dateien, PO-Umschaltung,
  Anrede und Namen in Ordnung. Nacharbeit: A7 (Texte zum Behältnis-Bedarf) und „des Hundeführers“ fehlten;
  B4 verlor ungespeicherte Punkte bei DQ und Rücknahme; Demo-Schritt 13 sprang am echten Bildschirm dreimal
  (offscreen grün). Marcos Entscheidungen: Punkte merken; A2 auf alle Hunde-Hinweise des Imports; zwei
  Handbuch-Sätze (Reihenfolge im Block, läufige Hündinnen) bleiben; Richter-Bedarf-PDF wie der Reiter.
- **Nacharbeiten umgesetzt:** B4 merkt getippte Punkte bis zum Speichern; Demo-Schritt 13 mit einzeiligem
  Hinweis und gestrafftem Text (am echten Bildschirm grün); A2 bei Ummeldung, „öfter gemeldet als erlaubt“
  und Dreikampf + Einzeldisziplin (`db_import.DK_UND_ED_RAT`); A7 Spaltenkopf „gesamt bereitzustellen“,
  neuer Hinweis unter der Behältnis-Tabelle und Handbuch-Beispiel 12/21, Spalten des Richter-Bedarf-PDF neu
  aufgeteilt; Richter-Zeile im PDF wie im Reiter; „des Hundeführers“ in den Verleitungstexten; Reiter
  Übersicht nutzt `mindestzahl_hinweis`. Gesamte Test-Suite grün (2153).
  Noch offen: Screenshots (mit dem Build).
- **Übergangstexte (Marco 16.12.2026):** `RELEASE_NOTES.md` („Was ist neu in 1.0.66“, Abschnitt „Neue
  Prüfungsordnung ab 01.01.2027: bitte vorher aktualisieren“) und auf der Website (`docs/index.html`,
  `docs/assets/site.css`) ein Kasten ganz oben und ein Abschnitt `#po-2027` mit Stichtag und „im Programm ab
  Version 1.0.66“. Nur Arbeitsstand, geht mit dem Release online. **Beim Build prüfen:** Wird die Version
  nicht 1.0.66, die Nummer in beiden Dateien anpassen; das Beispielbild des Bewertungsbogens auf der
  Website (alte PO mit Futterverleitungen) neu aufnehmen.
- **Handbuch-Übersicht zur neuen PO (Marco 16.12.2026):** neuer Abschnitt „Neue Prüfungsordnung ab
  01.01.2027“ vor Kapitel 1 (im Inhaltsverzeichnis vor der Nummerierung, damit die Kapitelnummern bleiben):
  Stichtag und Version, „Vor der ersten Prüfung 2027“, die Änderungen je PO-Abschnitt mit Verweis auf die
  Kapitel, je eine Tabelle der Disqualifikationsgründe (13.1, 13.2) und Abbruchgründe (14.2–14.4) mit
  Auswahl im Programm, Anlass sinngemäß und Eintrag, dazu die ergebnisrelevanten Abzüge aus 15.1 (Fehlanzeige,
  materialähnlicher Gegenstand, Hund löst sich, Mittelweg, Apportieren) mit dem Hinweis, dass das Programm
  nur Punktzahlen erfasst. Der Knopf „Einzelheiten im Handbuch“ der Website springt dorthin. Nur Arbeitsstand.
  Durchsicht Marco 16.12.2026: Spalte „Wann“ passt; der **vollständige Abzugskatalog** (15.1.1 Suchleistung,
  15.1.2 Anzeige) kommt als zwei Tabellen dazu; bei „Verletzung HF“ bleibt der Eintrag „Abbruch wegen Krankheit
  des Hundeführers“ (PO 14.2 nennt nur „des Hundes“).

### 16.12.2026: Prüfungen nach der Umsetzung der neuen PO (Marco)

Auftrag: Gesamtlauf der Suite mit simulierter Uhr 2027, Workflow `qs-pruefung` über den ganzen Diff der neuen
PO (`1f9f55f..c421d81`), Mutationstests der PO-Kernfunktionen.

- **Suite mit Uhr am 02.01.2027:** 2152 bestanden, 1 Fehler (`test_backup`, Mindestabstand der automatischen
  Sicherung): bekannte Wirkung der simulierten Uhr laut `tools/pruefung/README.md`, kein Programmfehler.
- **Mutationstests:** `shs_core` 119 von 132 erkannt (nach Nachprüfung mit den breiten Tests), `db_ergebnisse`
  60 von 60, `db_stamm` (Erkennung desselben Hundes) 72 von 74. Die übrigen ändern das Ergebnis nicht
  (Vorgaben von Datenklassen, Startwerte, Stechen-Zweige, die nach der neuen PO nicht erreicht werden). Zwei
  kleine Testlücken ohne falsches Ergebnis sind mit Tests geschlossen (Gegenprobe: beide Mutanten werden jetzt
  erkannt): Ersatzname bei gleichem Chip ohne Rufnamen (`test_db`), Gleichstandgruppen bei unsortierter
  Eingabe (`test_shs_core`).
- **QS-Prüfung:** 5 Befunde, alle von der Gegenprüfung bestätigt. Entscheidung Marco: alle umsetzen.
  1. Sicherheitskorrektur zur Anzeige von Namen in der Teilnehmerliste (Fortsetzung von S-1, Details nach dem
     Release), mit GUI-Test und Gegenprobe.
  2. Datumsangaben zur neuen PO in sichtbaren Texten (Hilfe, Demo, Web, Auswertung, Ergebnisliste) kommen
     aus `shs_core.po_stichtag_text()`; verschiebt sich die PO, ändert sich nur `PO_2027_STICHTAG`.
  3. `_heute()` der beiden Dialoge kommt aus `shs_core.heute` (Tests ersetzen es weiter im jeweiligen Modul).
  4. Satz zum geteilten Platz für Auswertung und Ergebnisliste aus `shs_core.gleichstand_satz`.
  5. `demo_daten.NEUE_PO_DATUM` ist der erste Samstag ab dem Stichtag statt fest 02.01.2027.
- **Verifikation:** ohne Abweichung; Texte nachweislich zeichengleich; Suite grün (2156). Kleinigkeiten
  nachgezogen (Leerzeilen, Testparameter, `Modulreferenz.md`). Auf Marcos Go zusätzlich angeglichen: Die Rückfrage
  zu einem vergangenen Termindatum und die Prüfung „Datum in der Zukunft“ im Teilnehmerdialog (ohne
  Prüfungsdatum) nehmen `_heute()` statt des echten Datums, wie die rote PO-Zeile und die Ummeldefrist. Neue Tests
  mit festgelegtem Tag; Gegenprobe gegen den alten Stand schlägt fehl.

### 16.12.2026: Verifikation vor dem Build 1.0.66 (Marco)

Verifikation über `v1.0.65..HEAD`: kein Fehler im Programmverhalten (Versuche auf Kopien vor/ab Stichtag und mit
unlesbarem Datum, 1439 Tests grün). Entscheidungen Marco, alles umgesetzt:
- Website-Handbuch: Das Inhaltsverzeichnis entfernte nur eine direkt folgende nummerierte Liste; mit dem neuen
  Eintrag zur PO blieben Listen stehen. `docs/assets/anleitung.js` entfernt jetzt alles bis zum nächsten Kapitel.
- Handbuch (DQ-Weitergabe mit Chip), Hilfe (Fenster und Statuszeile), README (Satz zu beiden PO-Fassungen),
  vier veraltete Kommentare zu „Abbruch ohne Grund“ (nur nach der bisherigen PO), `OFFEN.md`-Stand, alter
  Funktionsname in einem Eintrag vom 16.12.
- Fachlich: Nach der dritten Fehlanzeige bzw. dem dritten deutlichen Verlassen des Mittelwegs gilt der Abbruchgrund
  „Fehlverhalten des Hundes/Hundeführers“ (14.3); im Abzugskatalog steht der Wortlaut der PO („Verlassen des
  Mittelweges des Hundeführers“).
- Sicherheitskorrektur: allgemeine Zeile in den Release-Notes; die Commits gehen erst mit dem Release online.
- Offener Punkt aus 1.0.65 (Start auf Windows, macOS und Linux mit Python 3.14): laut Marco erledigt.

Beim Nachziehen der Screenshots aufgefallen: In der Ergebniserfassung bei 1400 px (Laptop, nicht maximiert) waren
die Köpfe der Punktespalten unlesbar („ımmerfe che (0-6“), weil „Disqualifiziert“ seit B9e den längsten Grund fasst.
Entscheidungen Marco, umgesetzt:
- Wird es eng, schrumpfen zuerst „Disqualifiziert“ und „Abbruch“ auf ihre Kurzform, erst danach die Punktespalten.
  Neue Kurzformen: Abbruch „Fehlverhalten“, DQ bei sehr wenig Platz „Unsportlich“ (Liste und Tooltip mit vollem
  Wortlaut). Köpfe der Punktespalten dreizeilig („Trümmerfeld / Suche / (0-60)“); die Kopfbreite wird halbfett
  gemessen wie im Stylesheet, Platz für den Sortierpfeil nur in der sortierten Spalte.
- Folge: Den vollen DQ-Grund zeigt die Zelle bei normaler Schrift erst ab etwa 1750 px (maximiert auf Full HD),
  bisher ab 1600 px; der Test prüft das jetzt bei 1920 px.
- Ergebnis im Handbuchbild (1400 px): alle Köpfe lesbar, an den Rändern fehlen höchstens ein bis zwei Pixel. Mit
  längeren Namen in der Spalte „Name“ wird es entsprechend knapper.
- Tests: neuer Test für lesbare Köpfe bei 1360 px (schlägt gegen den alten Stand fehl), Kurzform-Tests für
  „Fehlverhalten“ und „Unsportlich“; das Screenshot-Skript legt für den Termin-Dialog ein festes „heute“ fest
  (sonst wäre die PO-Zeile im Bild rot).
- Verifikation der Änderung: kein Fehler. Kleinigkeiten auf Marcos Go erledigt: Testkommentar, neuer Test für den
  Platz des Sortierpfeils, Modulreferenz (`DQ_KURZTEXTE_ENG`, `ABBRUCH_KURZTEXTE`, `kurzformen`), zwei
  Handbuchstellen; das Mindestmaß der DQ-Spalte zählt jetzt alle DQ-Gründe (ohne Kurzform mit vollem Text).
- Beispielbild `docs/bilder/bewertungsbogen.png` (Website, README) neu: Bogen nach der neuen PO, erfundene Daten,
  Termin 16.01.2027.

## 16.12.2026: Demoprüfung nach der neuen PO (Marco)

Marco möchte vor dem Build alles selbst testen und hat zuerst eine aktualisierte Demo gewünscht. Entscheidungen
(Rückfrage): Auswahl beim Start; in die Demo kommen ein Hund in zwei ED, ein Abbruch mit Teilpunkten, ein
Gleichstand über die Suchpunkte samt geteiltem Platz und die Behältnisstrecke LK 3.

- **Auswahl:** Vor dem 01.01.2027 zeigt die Einführung der Demo den Knopf „Neue PO vorführen“
  (`DemoTour._neue_po_vorfuehren`, kein modales Fenster). Er stellt das Demo-Datum auf `demo_daten.NEUE_PO_DATUM`
  (Samstag 02.01.2027, damit kein Freitag-Hinweis erscheint) und baut die Schritte neu auf. Ab 2027 spielt die
  Demo ohnehin nach der neuen PO. Der Dateiname des temporären Demo-Termins behält das heutige Datum.
- **Daten (`demo_daten.py`):** Die bisherige Demo bleibt unverändert. Nach der neuen PO kommen hinzu:
  Ilka Iversen mit Ida (gleiche Chip-Nr.) im Trümmerfeld und in der Flächensuche, im Trümmerfeld wegen
  Sozialverträglichkeit disqualifiziert (PO3 überträgt beim Speichern); Jonas Jansen mit gleichen Punkten und
  gleicher Suchleistung wie Daniel Dietrich (geteilter Platz 1); Karla Kramer in der Behältnisstrecke LK 3
  (neue Prüfung `ED3-Behältnisstrecke`, Startnummern 81-100); Lena Lorenz bricht im Dreikampf wegen
  Fehlverhaltens nach der Flächensuche ab (Teilbewertung 126 Punkte). Zwei Meldungen eines Hundeführers haben
  einen eigenen Schlüssel (`schluessel`). Eine Teilbewertung mit nur der Suchleistung einer Disziplin war nicht
  möglich (die Ergebniserfassung verlangt Suche und Anzeige), deshalb sind beide Werte der Flächensuche gesetzt.
- **Erklärtexte:** Einführung und Schritte 4, 7, 9, 11 und 13 nennen nach der neuen PO die zusätzlichen Fälle.
- **Tests:** `TestDemoDaten` prüft beide Datensätze (Wertnoten, Plätze, PO3, Teilbewertung, Samstag);
  `test_gui_demo.py` spielt die Demo komplett und prüft das Erklärfenster für „heute 2026“, „heute 2027“ und
  „2026 mit Neue PO vorführen“. Alle 49 Demo-Tests grün.
- **Doku:** Handbuch (Kapitel Demoprüfung), Hilfe, `Modulreferenz.md`, `UML.md` (Zustandsdiagramm),
  `PO_01012027.md`. Der Screenshot `handbuch_demo.png` zeigt einen späteren Schritt und bleibt; er wird beim
  Build ohnehin neu aufgenommen.
- **Verifikation:** Fand, dass nach „Neue PO vorführen“ die alte Einführung im Verlauf des Erklärfensters blieb
  (dadurch verrutschten „Vorheriger Text“ und „Schritt zurück“) und der Fokus auf „Automatisch weiter“ sprang.
  Behoben (Verlauf leeren, Fokus auf „Weiter“), neuer Test mit Gegenprobe; dazu Kleinigkeiten in Kommentaren und
  Doku. Bewusst so: Das Erklärfenster ist in jeder Demo etwa 38 px breiter, damit der längere Knopf passt.

## 16.12.2026: Funktionstest der neuen PO, Befunde umgesetzt (Marco)

Marco wollte einen Funktionstest: vier Personas (Prüfungsleiterin/Fachexpertin, Meldestelle/Vereinsneuling,
Leistungsrichter am Tablet, Vereins-Admin) mit je zwei Terminen zu 50 erfundenen Startern über alle LK und
Disziplinen, alte und neue PO, in vier Sessions. Berichte: `berichte/Funktionstest-2026-12/` (ein Hinweis mit
Sicherheitsbezug nur lokal in `_unveroeffentlicht/`). Ergebnis: Die Wertung nach alter
und neuer PO ist korrekt (auch am Stichtag), Desktop und Web stimmen überein, alle PDFs entstehen, Sicherung,
CSV und Version 1.0.65 kommen mit den neuen Terminen zurecht. Marco hat alle Vorschläge freigegeben
(„Ja, wie vorgeschlagen“); die Umsetzung lief in vier Sessions je Dateibereich.

- **Testumgebung (Admin, Prüfungsleitung B1):** `conftest.py` lenkte nur `QSettings()` ohne Namen um; das
  Programm nutzt `QSettings(org, app)`, das unter Windows die Registry nimmt. Lokale GUI-Testläufe haben so die
  echten Einstellungen des installierten Programms geleert und die beiden Schalter im Menü „Einstellungen“ auf
  „aus“ gesetzt (bestand schon vor dieser Arbeit). Jetzt ersetzt `conftest.py` `QSettings` vor dem Import der
  Programm-Module durch eine Unterklasse, die `QSettings(org, app)` in eine Ini-Datei im Testordner lenkt;
  jeder GUI-Test bricht ab, bevor er etwas leert, falls die Umlenkung nicht greift. Neuer Test
  `test_einstellungen_der_tests_landen_nicht_in_der_registry` für `app`, `desktop_darstellung`,
  `desktop_gemeinsam`, `desktop_web`; Gegenprobe ohne Umlenkung schlägt an, Registry danach unverändert.
- **Mischbetrieb mit 1.0.65 (Admin M1):** als akzeptiertes Restrisiko [C49](entscheidungen/C49-mischbetrieb-mit-1-0-65-alte-gruende-kehren-zurueck.md),
  dazu ein Satz im Handbuch: vor der ersten Prüfung nach neuer PO alle Vereins-PCs auf den aktuellen Stand bringen.
- **Daten (Session fb-daten, `db_stamm.py`, `db_ergebnisse.py`, `db_import.py`):**
  - Platzhalter-Chip: eine Nummer aus lauter gleichen Ziffern gilt wie leer (`chip_schluessel`); neu
    `chip_ist_platzhalter` (auch „0“, „folgt“, „unbekannt“, unter 8 Ziffern).
  - Tätowiernummer: `_TAETO_MUSTER` erkennt auch „Tätowier-Nr.“, „Tattoo-Nr.“, „Täto-Nr.“, „Tät.-Nr.“.
  - Import (CSV, OMA, Formular) überspringt nur noch denselben Hund nach der Chip-Regel; ein zweiter Hund
    gleichen Namens mit anderem Chip wird angelegt. Die CSV nimmt „Trümmer“, „Fläche“, „Behältnisse“ an.
  - PO3: die Disqualifikation geht auch auf Starts mit „keine Teilnahme“ über
    (`weitere_starts_des_hundes(..., nur_teilnehmende=False)`), ohne die Zuordnung zu ändern.
  - Altes Datumsformat (Versionen bis 1.0.28, z. B. „1.1.27“, „2027-1-1“): `lies_pruefungsdatum` für
    PO-Umschaltung, Stechen und Stichtag; `pruefungsdatum_unlesbar` für den Hinweis.
- **Zeitplan und Demo (fb-zeitplan, `db_zeitplan.py`, `desktop_zeitplan.py`, `demo_daten.py`):**
  Ein Hundeführer mit zwei Hunden, der gleichzeitig zweimal eingeplant ist, ist eine Überschneidung (alte
  und neue PO, ohne Mindestabstand, Kennzeichen `hundefuehrer`); „Automatisch verteilen…“ legt seine Starts
  nacheinander. Die Demo beginnt an einem Freitag ab 2027 um 12:00 Uhr. Neue Testdatei
  `test_zeitplan_hundefuehrer.py` (14 Tests, in die Testliste von `CLAUDE.md` aufgenommen). Zwei Tests in
  `test_db.py`, die das alte Verhalten festschrieben, angepasst; die Rückfrage vor dem Zeitplan-PDF sagt
  „Teams bzw. Hundeführer“.
- **Meldestelle (fb-meldestelle, Desktop-Teilnehmer):** Hinweis auf Mehrfachmeldungen fett in Warnfarbe,
  betroffene Zeilen mit Warndreieck und Tooltip, die Meldung nach dem Einlesen nennt neue Fälle und
  mögliche Ummeldungen; Rückfrage bei doppelter Meldung in der Maske; bei einer Ummeldung in eine andere
  Prüfung die kleinste freie Startnummer aus deren Bereich; „Chip-Nr. fehlt“ auch bei Platzhaltern. Der
  Hinweistext sagt „n Meldungen“ statt „n Prüfungen“ (auch dieselbe Prüfung zweimal zählt).
- **Weboberfläche (fb-web, `app_web.py`, Templates):** „Fehlverhalten“ wird in Terminen nach alter PO
  abgelehnt (ein gespeicherter Grund bleibt); nach einer DQ-Rücknahme nennt die Seite die weiter
  disqualifizierten Starts; Konfliktmeldung nennt einen neuen Status; Fehlerzeilen mit Start-Nr. und Name;
  „Keine Änderungen zu speichern.“ bzw. „Nichts gespeichert.“; Punktefelder grau, solange „Disqualifiziert“
  angehakt ist (CSS `:has()`, Rücknahme und Punkte in einem Schritt, verworfene Punkte werden gemeldet);
  DK-Bogen im Web zeigt die Teilbewertung. Neue Testklasse `TestFunktionstestRichterWeb`.
- **Hauptsitzung:** Fassade `db.py` um die neuen Namen ergänzt; „Hilfe → PO Stand“ nennt ein nicht lesbares
  Prüfungsdatum; die PDFs lesen das Datum wie die Auswertung (`pdf_export._neue_po` mit
  `lies_pruefungsdatum`, sonst hätten PDFs bei „1.1.27“ nach alter PO gewertet; Test
  `TestNeuePoNachAltemDatum`), ebenso Freitag-Hinweis und Ummeldung-Rückfrage. Handbuch und `Architektur.md`
  nachgezogen.
- **Gesamte Test-Suite:** grün (2018). Die Verifikation fand keinen Blocker, aber die Punkte unten; Marco hat
  alle Vorschläge dazu freigegeben („Ja, wie vorgeschlagen“).
- **Zweite Runde nach der Verifikation (Marco):**
  - Zurückgezogener Start bleibt still disqualifiziert: Nach einer DQ-Rücknahme nennt der Desktop eine
    zurückgezogene Meldung desselben Hundes, die disqualifiziert bleibt („Weiter disqualifiziert (zurückgezogene
    Meldung desselben Hundes): …“, heute `_zurueckgezogen_noch_dq` in `desktop_ergebnis_speichern.py`); das Web nennt sie im Hinweis nach
    der Rücknahme mit „keine Teilnahme“. Tests im Desktop und Web, Gegenprobe schlägt an.
  - Altform des Datums auch bei „Datum in der Zukunft“ im Teilnehmer-Dialog und bei der roten Impfmarkierung im
    PDF; GUI-Tests für Freitag-Hinweis und Ummeldung-Rückfrage mit Altform-Datum.
  - Kurze Chipnummern: `chip_ist_platzhalter` zählt nur Wörter ohne Ziffern und lauter gleiche Ziffern; kurze
    Nummern mit verschiedenen Ziffern („998877“) sind kein Platzhalter. Die Regel steht nur noch in der
    Datenschicht, der Desktop nimmt die Funktion über `db.py`.
  - Import-Text bei möglicher Ummeldung: „die alte Meldung auf die neue Prüfung ändern und die neu eingelesene
    löschen“ (statt die alte löschen), damit „bezahlt“ und die Startnummer bleiben.
  - Ummeldung mit gespeicherten Ergebnissen: keine neue Startnummer von selbst, sondern ein Hinweis
    (`TeilnehmerDialog(hat_ergebnisse=…)`); der Hinweis zur neuen Nummer rät bei einem im Web veröffentlichten
    Termin, die bisherige zu behalten (die Termin-Datei weiß das nicht).
  - CSV nimmt auch „Dreikampf“, „Einzeldisziplin“, „ed“ und „LK 2“/„Leistungsklasse 2“ an.
  - Die Importmeldung nennt einen neuen Hund mit Namen und Hundeführer eines schon gemeldeten, aber anderer
    Chip-Nr. („bitte die Chip-Nr. prüfen“).
  - Zeitplan: „Überschneidungen (n Team(s) bzw. Hundeführer)“, sobald ein Hundeführer-Konflikt dabei ist. Hund
    ohne Chip und Rufname zählt als anderer Hund, derselbe Hund nach alter PO bleibt unmarkiert (die
    Teilnehmerliste warnt) - beides so gelassen (Marco).
  - Rückfrage zur doppelten Meldung kommt erst nach den Eingabeprüfungen (sonst fragte sie nach „Ja“ und einem
    späteren Fehler erneut).
  - Fehlende Tests: Formular mit zwei Einzeldisziplinen und einem Hund gleichen Namens mit anderem Chip;
    kein B1-Hinweis nach gescheitertem Sammelspeichern im Web.
  - Web: Wortlaut „Nach der Rücknahme bleiben weitere Starts desselben Hundes disqualifiziert …“ bestätigt; die
    überflüssige Meldung bei „050“ statt „50“ bleibt (kosmetisch).
  - Doku: `Modulreferenz.md`, `UML.md` (Abschnitte 6 und 7; dabei eine schon committete Zeile in Abschnitt 8
    korrigiert, an der das Rendern mit mermaid-cli abbrach), C48 in `OFFEN.md`, Handbuch (Startnummer bei
    Ummeldung genauer, Rückfrage „Ummeldung?“, zurückgezogene Starts, CSV-Wörter).
  - Der Bericht `richter-web.md` enthält einen behobenen Fund mit Sicherheitsbezug (Details folgen nach dem
    Release). Er liegt bis dahin in `_unveroeffentlicht/Funktionstest-2026-12/` und kommt danach zu den übrigen
    Berichten.
- **Gesamte Test-Suite:** grün (2027). Die zweite Verifikation fand keinen Fehler im Verhalten; Marco hat die
  Vorschläge freigegeben („Ja, wie vorgeschlagen“):
  - Tests ergänzt, jeweils mit Gegenprobe: kein Hinweis „Weiter disqualifiziert“ nach einem Rollback im
    Sammelspeichern, keiner nach alter PO, Altform-Datum bei „Datum in der Zukunft“, Reihenfolge der Rückfragen im
    Teilnehmer-Dialog, Zeitplan-Meldung „… bzw. Hundeführer“.
  - Import-Rat bei möglicher Ummeldung jetzt in der richtigen Reihenfolge: „erst die neu eingelesene Meldung
    löschen, dann die alte auf die neue Prüfung ändern“ (sonst fragte der Dialog „Schon gemeldet“); das Handbuch
    sagt nicht mehr, die Startnummer bleibe dabei immer erhalten.
  - CSV: Eine reine Zahl in der Leistungsklasse liest wieder `int()` wie vorher („02“, „+2“).
  - Kleinigkeiten: Kommentar im Zeitplan wieder bei seiner Konstante, Leerzeichen, Namensbildung der
    PO3-Hinweise an einer Stelle (`_start_name`).
  - `UML.md` (Ergebniserfassung) und `Modulreferenz.md` nachgezogen.
  - So gelassen (Marco): sehr kurze Einträge wie „1“ oder „ab1“ gelten als Platzhalter; „ED3“ oder „DK 2“ in der
    Spalte Art werden zu ED bzw. DK, die Leistungsklasse kommt aus ihrer eigenen Spalte.
  - Zwei Formulierungen zum Bericht mit Sicherheitsbezug in diesem Abschnitt neutral gefasst.
- **Weitere Punkte der Berichte, mit Marco besprochen (16.12.2026):**
  - Meldestelle V4, umgesetzt: Der Termin-Dialog zeigt unter dem Datum, welche PO dafür gilt
    (`VeranstaltungsDialog.po_hinweis`). Ein neu eingetragenes oder geändertes Datum in der Vergangenheit fragt vor
    dem Speichern nach (Vorgabe „Nein“, keine Sperre, `_vergangenes_datum_pruefen`). Drei ältere Tests mit festen
    Daten aus 2026 nehmen dafür jetzt Daten in der Zukunft.
  - Meldestelle V6, umgesetzt: Sind im Formular „Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt, bleibt die Nummer eine
    Chip-Nr.; das Import-Ergebnis nennt es („bitte prüfen“, `db_import._kennzeichnung_hinweis`).
  - Prüfungsleitung H1, so gelassen: Bei „Ungehorsam“ nach alter PO zählen eingetragene Punkte der laufenden
    Disziplin mit (laut R7 bleibt sie leer; das Programm prüft es nicht). Betrifft nur Prüfungen bis 31.12.2026;
    akzeptiertes Restrisiko C50.
  - Tests mit Gegenprobe für V4 und V6.
  - Verifikation danach (Marco: „Ja, wie vorgeschlagen“): Ab 01.01.2027 wären acht Demo-Tests und damit die CI
    rot geworden, weil die Demo feste Daten einträgt und der Dialog dann nach dem vergangenen Datum fragt. Die
    Demo schaltet die Rückfrage jetzt ab (`vergangenheit_pruefen = False`, wie `pfad_pruefen`); das gilt auch
    für eine echte Demo über Mitternacht. Mit simulierter Uhr (03.01. und 09.01.2027) laufen Demo- und
    Termin-Tests grün. Weiter: Ein in Altform gespeichertes, unverändertes Datum fragt nicht mehr nach; die
    PO-Zeile erscheint nur bei einem Datum, das auch gespeichert würde; die Rückfrage kommt nach den Prüfungen von
    Speicherort und Startnummern-Bereichen; Docstring berichtigt. Neue Tests mit Gegenprobe: „Ja“ speichert,
    Altform-Datum, Reihenfolge, Demo-Schalter, Formular mit zwei Einzeldisziplinen und Chip/Täto.
  - Bekannt bzw. so entschieden: Meldestelle V8 (zweiter Gegenstand im DK LK 2, Entscheidung 09/2026), H1 (alte PO,
    derselbe Hund im Zeitplan, siehe oben), Prüfungsleitung H2 (kurze Tätowiernummer und abweichender Rufname
    trennen, Entscheidung 16.12.2026); Meldestelle H2 und H3 sind mit dieser Arbeit erledigt; Richter-Web B6 steht
    als Tipp im Handbuch; Admin N4 liegt nur lokal in `_unveroeffentlicht/`.
  - Die früheren lokalen GUI-Testläufe haben Marcos Programmeinstellungen zurückgesetzt (Design, Schriftgröße,
    Fenster, die zwei Schalter im Menü „Einstellungen“); Marco stellt sie selbst neu ein.

## 16.12.2026: „PO Stand“ im Menü Hilfe (Marco)

Rückmeldung beim Test der EXE: Der PO-Stand fehlte in der Hilfe. Ursache: Der Abschnitt „PO Stand“ steht oben
im Hilfe-Fenster, Knopf und F1 öffnen die Hilfe aber beim Abschnitt des Reiters, deshalb war er nicht zu
sehen. Entscheidung (Rückfrage): neuer erster Eintrag „PO Stand“ im Menü „Hilfe“ von Hauptfenster und
Startbildschirm; der Abschnitt im Hilfe-Fenster bleibt. Das kleine Fenster (`desktop_hilfe.po_stand_zeigen`)
nennt die PO des offenen Termins nach seinem Datum (beim Klick gelesen), im Startbildschirm beide Fassungen.
Test `test_menue_po_stand_zeigt_po_nach_termin_datum` (2026 und 2027, Startbildschirm), Gegenprobe ohne
Termin-Datum schlägt an; der Menü-Test prüft die Reihenfolge. Handbuch, `Architektur.md`, `Modulreferenz.md`.

## 16.12.2026: Lokale Test-EXE des Arbeitsstands (Marco)

Marco wollte vor dem Build eine lokale Testversion. Gebaut wurde nur die EXE (`pyinstaller --clean build.spec`
mit PyInstaller 6.22.3 wie in der CI, dafür im Anaconda-Python installiert), ohne Versionsbump, ohne Installer
und ohne Release: `dist\SHS-Pruefungsprogramm.exe` (Ordner ignoriert). Sie meldet sich deshalb noch als 1.0.65.
Selbsttest der EXE (`--selbsttest`): alles OK. Der offizielle Build bleibt bei der CI.

## 15.12.2026: Restpunkte der neuen PO besprochen (Marco)

- **Entscheidungen (Marco):**
  - R8 Fehlanzeige, R15 Aufstieg, R23 Prüfungsleitung: so lassen (nicht abgebildet).
  - R20 Suchzeiten 5/6/7 Min. und R22 Abgabe des Gegenstands (Etiketten): Handbuch-Hinweis.
  - Freitagsprüfungen (8.2): ab 2027 Hinweis, wenn das Prüfungsdatum ein Freitag ist und der Zeitplan vor
    12:00 Uhr beginnt (keine Sperre); Handbuch-Satz zu Samstag und halber Teilnehmerzahl.
  - Ummeldung (6.1): ab 2027 Rückfrage, wenn die LK weniger als 6 Tage vor dem Prüfungsdatum geändert wird.
  - Gleicher Hund: Chipnummer zuerst (bei beiden erfasst: gleich = derselbe Hund, verschieden =
    verschiedene Hunde), sonst Hundeführer + Rufname.
  - Urkunden-Etikett „Gesamt: ABBR“ und DQ-Gründe (kein eigener Tierschutz-Grund): so lassen.
  - Dreikampf-Bogen: bei Teilbewertung die eingetragenen Teilpunkte in „Pkt. …“ zeigen.
  - Ergebnisliste-PDF: kurzer Satz, wenn Plätze geteilt oder über die Suchpunkte entschieden wurden.
  - Anmeldeformular: ab 2027 zwei angekreuzte Einzeldisziplinen ergeben zwei Teilnehmer (erster Gegenstand
    an die erste, zweiter an die zweite Disziplin, fehlt einer, Hinweis); Formular bekommt ab 2027 den Satz
    „je Hund bis zu zwei Einzeldisziplinen oder ein Dreikampf“.
  - Technische Hypothesen (Web-Hinweis nach gescheitertem Sammelspeichern, Mit-DQ ohne Ergebniszeile): erst
    prüfen.
- **Umsetzung:** parallel in vier Sessions (Hund per Chip; PDF und Formular-Import; Desktop-Hinweise; Prüfung der
  technischen Hypothesen). Handbuch, Hilfe, Fassade und Doku zieht die Hauptsitzung nach.
- **Rückfragen der Sessions (Marco 16.12.2026):**
  - Chip: zählt nur mit mindestens 8 Ziffern (Platzhalter wie „0“ oder „folgt“ verknüpfen nichts); gleicher Chip bei
    anderem Hundeführer = derselbe Hund; ein vertippter Chip trennt (so gewollt); ist eine Meldung ohne Chip
    mehreren Hunden zuzuordnen, überträgt PO3 nichts automatisch (wie PO2); „höchstens 2 Hunde je Hundeführer“ und
    die Suche in `db_ergebnisse` nutzen dieselbe Erkennung.
  - Formular: LK 1 bekommt ab 2027 ein zweites Gegenstandsfeld; bei verschiedenen LK gilt der Gegenstand aus dem
    eigenen LK-Block; die Auswertung am Bildschirm nennt wie die Ergebnisliste jeden geteilten Platz.
  - Ummeldung: Rückfrage nur beim Wechsel der Leistungsklasse.
  - Verdachtsfall (a) belegt (Web zeigt „Auch disqualifiziert“ nach einem an einem Datenbankfehler gescheiterten
    Sammelspeichern über 200 Zeilen): wird behoben. Verdachtsfall (b) belegt, aber nur in fremden Termin-Dateien
    erreichbar (fehlende Ergebniszeile): verworfen, in C46 ergänzt.
- **Umgesetzt (16.12.2026), alles nur für Prüfungen ab 01.01.2027 außer der Chip-Erkennung:**
  - Chip: `db_stamm.chip_schluessel`, `gleicher_hund`, `hunde_gruppieren`, `MIN_ZIFFERN_KENNZEICHNUNG` (8); PO2,
    PO3 (`weitere_starts_des_hundes`), Zeitplan (`db_zeitplan._gleiches_team`, paarweise), Hundeführer-Zählung und
    Kopie-Prüfung (`db_ergebnisse._gleicher_teilnehmer_in_kopie`). `_team_schluessel` entfernt.
  - PDF: Dreikampf-Bogen zeigt bei Teilbewertung die Teilpunkte je Disziplin; Ergebnisliste nennt geteilte Plätze
    und Entscheidungen über die Suchleistung (`_gleichstand_hinweise`); Anmeldeformular mit Satz „Je Hund bis zu zwei
    Einzeldisziplinen oder einen Dreikampf ankreuzen.“, zweitem Gegenstandsfeld in LK 1 und neuem Gegenstandshinweis.
  - Formular-Import: zwei verschiedene Einzeldisziplinen ergeben zwei Teilnehmer (`_zwei_einzeldisziplinen_zu_teilnehmern`,
    `_formular_gegenstaende`); Auswertung am Bildschirm nennt jeden geteilten Platz (`_geteilte_plaetze`).
  - Hinweise: `shs_core.freitag_beginn_zu_frueh` (Zeitplan, „Freitagsprüfung: Beginn laut Prüfungsordnung
    frühestens 12:00 Uhr.“), `shs_core.ummeldung_zu_spaet` (Rückfrage „Ummeldung zu spät“ im Teilnehmer-Dialog).
  - Web: „Auch disqualifiziert“ im Sammelspeichern erst nach dem Commit (`_tabelle_schreiben`, `merken`).
  - Handbuch (Teilnehmer, Formular-Import, Zeitplan, Auswertung, Etiketten), Hilfe, `PO_01012027.md`,
    `Modulreferenz.md`, Fassade `db.py` nachgezogen. Tests je Session mit Mutationsgegenproben (Chip 17, PDF/Import 26,
    Hinweise 9, Web 1).
- **Gesamtlauf und Verifikation (16.12.2026):** Test-Suite grün (1928 bestanden). Die Verifikation fand Doku-Lücken
  (`OFFEN.md`, Ort des Freitag-Hinweises, Dreikampf LK 1, Teilpunkte, Wortlaut PDF/Bildschirm, `Modulreferenz.md`),
  behoben. Entscheidungen Marco: chiplose Meldungen mit gleichem Namen bleiben untereinander derselbe Hund (Test,
  Hundeführer-Zählung einheitlich); Chipnummer: nur Ziffern zählen; Import zweier Einzeldisziplinen ganz oder gar
  nicht; Hundename im PO2-Hinweis nie leer; Test für Kopien ohne `chip_nr`; `shs_core.geteilter_platz_1` entfernt;
  KI-Anleitung des Formular-Imports nennt zwei Zeilen bei zwei Einzeldisziplinen.
- **Tätowiernummer, weitere Schreibweisen (Marco 16.12.2026):** Neben „Täto“ gelten auch von Hand getippte
  Anfänge wie „Tato“, „Taeto“, „Tattoo“, „Tatto“ und „Tätowiernummer/-ung“ als Tätowiernummer
  (`db_stamm.TAETO_PRAEFIXE`, `chip_schluessel`); sie sind damit nie gleich einer Chipnummer mit denselben
  Ziffern, untereinander aber gleich. Test erweitert, Gegenprobe mit der alten Erkennung schlägt an. Zwei kleine
  Fragen der Gegenprüfung (Zahl im Chipfeld wie „Chip-Nr. 2: …“, KI-Anleitung ohne Einschränkung auf 2027) sind
  auf Marcos Entscheidung (16.12.2026) bewusst unverändert: selten, und der Hinweis „In mehreren gemeldet“ macht
  zwei Zeilen bei Terminen bis 2026 sichtbar.

## 15.12.2026: „PO Stand“ in der Hilfe (Marco)

- Wunsch: oben in der Hilfe ein Punkt „PO Stand“ mit der gültigen PO. Geklärt (Marco): erster Abschnitt im
  Hilfe-Fenster (F1), nach dem Datum des geöffneten Termins, nur Desktop.
- Umsetzung: `desktop_hilfe._po_stand_html`/`_hilfe_mit_po_stand` setzen den Abschnitt vor „Erste Schritte“
  (erster Eintrag im Inhaltsverzeichnis); `HilfeDialog(..., neue_po=...)`, das Hauptfenster gibt
  `neue_po_gilt_fuer_veranstaltung(conn)` mit. Bis 31.12.2026: bisherige Fassung, gültig ab 01.07.2022
  (`PO_BISHER_GUELTIG_AB`); ab 01.01.2027: VDH PO-SHS; ohne Termin (Terminübersicht) beide mit Zeitraum.
  `_hilfe_anker` rechnet mit dem tatsächlich angezeigten HTML, damit der Sprung zum Reiter-Abschnitt stimmt.
  Test `test_hilfe_po_stand_oben_nach_termin_datum` (drei Fälle), Handbuch Abschnitt Kurzhilfe ergänzt.
- Anschließend Gesamtprüfung der neuen PO gegen Programm und Dokumente (drei Prüfer: fachlich, technisch,
  Dokumente), Ergebnis im folgenden Abschnitt.

## 15.12.2026: Gesamtprüfung der PO-Umsetzung, Befunde umgesetzt (Marco)

- **Prüfung:** drei Prüfer (fachlich mit Versuchen gegen die PO, technisch mit simulierter Uhr, Fuzzing,
  Altdateien und Mutationen, Dokumente). Kernregeln PO1–PO6 und die Umschaltung zum 01.01.2027 stimmen.
- **Entscheidung (Marco):** alle Befunde wie vorgeschlagen umsetzen, parallel in fünf Sitzungen.
- **Umgesetzt:**
  - Zeitplan: ab der neuen PO zählen zwei Einzeldisziplin-Starts desselben Hundes als Überschneidung
    (`db_zeitplan._team_schluessel` nach `hund_schluessel`); beide Zeilen werden rot markiert
    (`desktop_zeitplan`, vorher hätte nur eine Zeile den Hinweis bekommen).
  - DQ-Eintrag nach Prüfungsdatum (`shs_core.dq_eintrag`, `DQ_EINTRAG_ALT`): bis 31.12.2026
    „Disqualifikation wegen unsportlichen Verhaltens“ (bisherige PO II.3.3), ab 2027 „…des Hundeführers“;
    in Auswertung, Bewertungsbogen, Tooltip und Auswahlliste der Ergebniserfassung. Sozialverträglichkeit
    beginnt in beiden Fassungen gleich.
  - PO3 Desktop: scheitert „Alle speichern“, setzt der Rollback die von PO3 im Lauf mit disqualifizierten
    Zellen samt Punkten zurück (`_po3_ueberschrieben`).
  - PO3 Web: ein im selben Speichervorgang eingegebener Abbruch beim zweiten Start bleibt unabhängig von
    der Zeilenreihenfolge erhalten (`app_web._status_nach_weitergabe`); wählt diese Zeile selbst eine DQ mit
    Grund, gilt ihre Eingabe.
  - Testlücken geschlossen (gezielte Tests mit Mutationsgegenprobe in `test_db`, `test_shs_core`,
    `test_pdf_export`, `test_web_sync`, `test_app_web`, `test_gui_ergebnis`, `test_altversionen`,
    `test_gui_darstellung`, `test_gui_zeitplan`, `test_gui_auswertung`); `_team_schluessel` in der Fassade.
  - Dokumente berichtigt: `PO_01012027.md` (falsch eingeordnete Punkte, 6.1 als nicht geprüft), Handbuch
    (Läufigkeit melden, Gleichstand-Beispiel und Ungehorsam mit Datum, Abweichung „Krankheit des
    Hundeführers“, Abbruch ohne Grund ab 2027, Hinweis 6.1, DQ-Text nach Datum, Überschneidung je Hund),
    Hilfe, `UMSTIEG.md` (geht erst mit dem Release online), `Modulreferenz.md`, `Architektur.md`, `UML.md`,
    `OFFEN.md`, C8 (neue Anzeige-Bänder der PO notiert, Programm unverändert).
  - Abweichung: Im Handbuch bleibt „ein neuer Abbruch braucht einen Grund“ (das Web verlangt ihn weiter).
- **Verifikation:** fand eine fehlende Eintragung in der Fassade `db.py` (`_team_schluessel`, behoben),
  eine Testlücke bei der DQ-Auswahlliste (Test ergänzt) und Doku-Lücken (nachgezogen).
- **Automatisch verteilen (Marco: „soll auseinanderziehen“):** Ab der neuen PO setzt die Entzerrung
  (`_DkEntzerrer`, `neue_po`) auch Einzeldisziplin-Blöcke; Überschneidungen zählen je Hund, notfalls
  kommt eine Pause „Wartezeit“ (`WARTEZEIT_BEZEICHNUNG_ED`). Ohne Hund mit zwei Einzeldisziplinen bleibt
  der Vorschlag gleich (Test), bis 2026 unverändert. Tests mit Gegenprobe; Handbuch, Hilfe nachgezogen.
  Nach der Verifikation: Erst wird wie bisher verteilt; nur wenn danach ein Hund noch doppelt steht,
  wird mit den Einzeldisziplin-Blöcken neu entzerrt (`_ueberschneidungen_im_plan`). Vorher wurde ein schon
  passender Vorschlag in 4 von 400 Zufallsfällen unnötig länger, jetzt in keinem. Zufallstest (400 Fälle):
  0 Überschneidungen, 0 fehlende Starts, ohne Doppel-Hunde identisch; Laufzeit bei 100 Teilnehmern 0,1 s.
  Neuer Test mit einem Hund und einem Richter belegt die Pause „Wartezeit“ (Gegenprobe mit falscher
  Bezeichnung schlägt fehl). Tooltip „Mindestabstand Team“ ergänzt. Rest (Marco: so lassen): selten eine
  überflüssige Wartezeit, keine Verschiebegrenze für Einzeldisziplin-Blöcke, siehe C48. Gesamte
  Test-Suite grün (1873 bestanden).
- **Mindestabstand (Marco: ja):** Der „Mindestabstand Team“ gilt auch zwischen den beiden
  Einzeldisziplinen eines Hundes (so umgesetzt in Markierung und Verteilung).
- **„Anzeige None“ (Marco: Strich):** Ist bei einer Disziplin nur ein Wert eingetragen, zeigt
  `ergebnis_wert_text` (Vergleich mit der automatischen Kopie) den fehlenden als „–“; Test ergänzt.
- **Hypothesen, nicht belegt (nur notiert):** Zuordnung „gleicher Hund“ über HF+Rufname ungenau; Etikett
  der Leistungsurkunde nur „ABBR“; „Pkt. Fläche“ bei Teilbewertung leer; geteilte Plätze 1./1./3. ohne
  Erklärung; Formular-Import weist zwei Einzeldisziplinen ab; kein DQ-Grund für Tierschutzverstöße;
  Web-Hinweis nach gescheitertem Sammelspeichern; Mit-DQ ohne Ergebniszeile bei fremden Dateien.
- Kein Commit, kein Build.

## 15.12.2026: Testname ersetzt (Marco)

- Anlass: Die Gegenprüfung zu PO6 nannte einen Personennamen in den Testdaten, der seit dem ersten Commit
  in `test_db.py` (1×) und `test_pdf_export.py` (5×) stand. Marco: ersetzen (Regel „Keine echten Namen“).
  Jetzt erfunden „Musterfrau, Erika“ mit Hund „Bella“; `git grep` findet den alten Namen nirgends mehr.
  Betroffene Tests grün.
- Der Vereins- und Ortsname der Testdaten (austragender Verein) bleibt auf Marcos Entscheidung unverändert.
- Ältere Commits enthalten den Namen weiterhin (öffentliche Git-Historie); umgeschrieben wird sie nicht.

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
- **Rückfragen geklärt (Marco, 15.12.2026):** PO1: im Dreikampf zählt die Summe der drei
  Suchleistungen. PO2: je Hund zwei Meldungen in Einzeldisziplinen oder ein Dreikampf, keine Mischung.
  PO3: ja, eine DQ trifft alle Starts des Hundes. PO4: umsetzen. PO5: ja, Auswahlfeld für den DQ-Grund.
  Alle fünf werden umgesetzt, wirksam ab Prüfungsdatum 01.01.2027.
- **Datenmodell (Marco, 15.12.2026):** Neue Spalten `abbruch_grund_neu` (Abbruchgründe der neuen PO; der
  CHECK der Spalte `abbruch_grund` in Dateien ab 1.0.55 lässt keine neuen Werte zu, deshalb kein Umbau) und
  `dq_grund`. Abbruchgründe ab 2027: die bisherigen vier plus „Fehlverhalten“, Einträge laut neuer PO; bei
  „Verletzung HF“ abweichend „Abbruch wegen Krankheit des Hundeführers“. Ab 2027 gilt auch ein Abbruch ohne
  Grund (Altdaten) als Teilbewertung. Der PO3-Hinweis steht nur in der Statuszeile, kein Meldungsfenster.
- **Umsetzung (noch nicht ausgeliefert, kein Commit):**
  - Kern/Daten (`shs_core.py`, `db_ergebnisse.py`, `db_stamm.py`, `db_verbindung.py`, `db.py`): Rangliste mit
    Suchpunkten (`suchpunkte`, `suchpunkte_entschieden`), `neue_po_gilt`, Grundkataloge
    (`ABBRUCH_GRUENDE_2027`, `DQ_GRUENDE`), `setze_ergebnis_status(..., dq_grund=)` überträgt eine DQ nach
    neuer PO auf alle Starts des Hundes (`weitere_starts_des_hundes`, Schlüssel Nachname/Vorname/Rufname),
    Mehrfachmelde-Hinweis nach neuer PO.
  - Desktop: „Disqualifiziert“ ist jetzt eine Auswahlliste mit Grund (`_DqItem`/`_DqDelegate` statt
    Häkchen), Abbruchliste je Datum, PO3-Hinweis in der Statuszeile, Auswertungs-Hinweis zur Suchleistung,
    Hilfe und Demo-Schritte.
  - Web: DQ-Grund-Auswahl in Einzelseite, Tabelle und Bogen, Abbruchgründe je Datum, PO3-Hinweis, neue
    Spalten in der Ergebnis-API.
  - PDF (Bewertungsbogen, Ergebnisliste) und Abgleich Desktop/Web (`db_sync.py`; ein älterer Server ohne
    `dq_grund` lässt den Grund der Datei stehen).
  - Handbuch, `Architektur.md`, `UML.md`, `Modulreferenz.md`, `PO_01012027.md`.
  - Verträglichkeit: Ältere Versionen (bis 1.0.65) zeigen einen Abbruch mit „Fehlverhalten“ als Abbruch
    ohne Grund und kennen den DQ-Grund nicht.
- **Verifikation (15.12.2026):** Suite grün (1810), drei Fehler bei PO3 gefunden. Umgesetzt mit Marcos Go
  (Punkte 1–4):
  1. Abgleich und Veröffentlichen übertragen den Status 1:1 (`setze_ergebnis_status(..., weitergeben=False)`),
     eine im Web je Start zurückgenommene DQ kommt nicht zurück.
  2. Übertragen wird nur, wenn ein Start neu disqualifiziert wird; eine Rücknahme je Start hält. Am Desktop
     geht eine ungespeicherte Rücknahme beim „Alle speichern“ nicht mehr verloren. Von Hand gesetzte
     DQ-Gründe bleiben je Start.
  3. Datumsverlegung über den Stichtag ändert bestehende DQs nicht; Hinweis im Handbuch.
  4. Ein älterer Server ohne `abbruch_grund_neu` lässt einen Grund der neuen PO in der Datei stehen.
  Gegenprüfung: behoben, keine neuen Fehler.
- **Punkte 5 bis 9 (Marco 15.12.2026, „wie vorgeschlagen“):**
  5. Schon disqualifizierte weitere Starts bleiben bei PO3 unberührt und behalten ihren Grund.
  6. Web-Tabelle: Ändert dasselbe Formular einen Start, der eben mit disqualifiziert wurde, steht statt
     „von jemand anderem geändert“ jetzt „eben mit disqualifiziert (gleicher Hund)“ (`_EBEN_MIT_DQ_TEXT`).
  7. `OFFEN.md`, `PO_01012027.md`, `UML.md` (`_GrundItem`, PO3 im Ablauf, Suchpunkte), `Modulreferenz.md`
     nachgezogen; ungenutzter Import entfernt; Test für Kopien bis 1.0.65 ohne die neuen Spalten.
  8. Neue Spalten in fremden Termin-Dateien ungeprüft: bleibt so, [C46](entscheidungen/C46-neue-po-spalten-in-fremden-terminen-ungeprueft.md).
  9. Rücknahme und neue DQ desselben Hundes in einem „Alle speichern“: bleibt so, [C47](entscheidungen/C47-po3-ruecknahme-und-neue-dq-im-selben-speichern.md).
  Gegenprüfung: Punkt 6 hätte einen echten fremden Punktekonflikt verschluckt, wenn der mit
  disqualifizierte Start in der Tabelle VOR dem auslösenden steht; korrigiert (ersetzt werden nur Zeilen,
  die beim Bearbeiten schon mit disqualifiziert waren), mit Test. Neue Screenshots: Ergebniserfassung
  Desktop (`handbuch_ergebniserfassung`, `ergebniserfassung`), Web-Tabelle und Online-Bogen. Suite grün
  (1816); ein Lauf davor scheiterte einmalig an `test_gui_darstellung::test_haken_bild_wird_je_lauf_neu_geschrieben`
  (nicht reproduzierbar, Datei unverändert).
- **Häkchen-Bild bei kurz gesperrter Datei (Marco 15.12.2026: Ursache untersuchen, dann absichern):** Nicht
  nachstellbar (über 14.000 Einzelläufe, auch vier parallel, und zehn volle Läufe der Testdatei fehlerfrei; Suite
  läuft die Dateien nacheinander; Defender-Protokoll ohne Eintrag). Vermutete Ursache: ein anderer Prozess
  (Virenscanner, Suchindex) hält die frisch geschriebene Datei kurz offen, `os.replace` scheitert, das Programm
  fällt still auf die Box ohne Häkchen zurück. Abhilfe: `desktop_darstellung._ersetzen_mit_wiederholung` versucht
  das Ersetzen bei `PermissionError` bis zu dreimal mit 50 ms Pause (gilt für Häkchen, Pfeile und Symbole aus
  `_bild_speichern`); neuer Test `test_haken_bild_kurz_gesperrte_datei_wird_trotzdem_ersetzt`.
- **PO6, Verleitungen auf dem Bewertungsbogen und Behältnis-Bedarf (Marco 15.12.2026):**
  - **Entscheidung:** Ab Prüfungsdatum 01.01.2027 stehen auf dem Bogen (PDF und Online-Bogen) die
    Aufzählungspunkte der neuen PO (12.1 bis 12.3) zu Verleitungen und materialähnlichen Gegenständen im
    Wortlaut, bei Platzmangel kleiner. Bedarfsliste: Ohne separate Behältnisse bleibt es in LK 3 bei 10
    Behältnissen; mit separaten Behältnissen kommen je Person 3 Verleitungs-Behältnisse hinzu statt 1 (leere
    bleiben 9). Alte PO unverändert.
  - **Umsetzung (noch nicht ausgeliefert, kein Commit):** `db_verbindung.VERLEITUNGEN_2027` und
    `verleitungen(neue_po)` (über `db.py` exportiert), genutzt von `pdf_export._bewertungsabschnitt` (neue
    Hinweise in 7 Punkt, `_HINWEIS_PO6`) und `app_web.bewertungsbogen`. `berechne_behaeltnis_bedarf` zählt ab der
    neuen PO 3 Material-Verleitungen je Teilnehmer (Zeile „LK 3 mit separaten Behältnissen“),
    `behaeltnis_bedarf_hinweis` und `behaeltnis_bedarf_spalten` liefern Hinweis und Spaltenköpfe für Reiter
    „Übersicht“ und Richter-Bedarf-PDF. Hilfe, Handbuch und `PO_01012027.md` ergänzt. Tests für beide Seiten des
    Stichtags (`test_db`, `test_pdf_export` inkl. der festen Seitenzahlen, `test_app_web`, `test_gui_auswertung`).
    Beim Prüfen fiel auf: Schon der längere Abbruch-Eintrag der neuen PO (PO4) braucht auf DK-Seite 2 eine Zeile
    mehr; neuer Grenzfalltest über alle Abbruch- und DQ-Gründe der neuen PO.
  - Screenshot `handbuch_web_bewertungsbogen` nicht neu: Die Demo spielt am 14.11.2026 (alte PO), der Bogen ist
    dort unverändert.
  - **Rückfragen geklärt (Marco 15.12.2026):** (1) leere Behältnisse in LK 3 mit separaten Behältnissen bleiben 9
    (Positionen − 1), dazu 3 Verleitungs-Behältnisse je Person; (2) Bogen mit dem vollständigen Wortlaut, auch der
    Anleitung zur Eigengeruchsverleitung und „die Verleitungseimer/-behältnisse werden variabel positioniert“, LK 1
    ohne Zeile; (3) Zeilenname „LK 3 mit separaten Behältnissen“ und `BEHAELTNIS_KAMMERN[3] = 5` bleiben;
    (4) Schrift ab der neuen PO einheitlich 7 Punkt.
  - **Nacharbeit nach Verifikation (Marco: alle Kleinigkeiten mitmachen):** vollständiger Wortlaut in
    `VERLEITUNGEN_2027` (Trennzeichen „ • “), Spaltenkopf ab der neuen PO „materialähnliche Gegenstände“, Kommentar
    in `pdf_export.py` und Anordnung in `db_verbindung.py` bereinigt, Test für den vollständigen Wortlaut und für
    fehlendes/unlesbares Datum (alte PO). Die Zeilenenden von `test_gui_ergebnis.py` waren im Arbeitsstand gemischt
    und sind jetzt einheitlich LF (Inhalt unverändert); Git normalisiert per autocrlf beim Auschecken, sonst wurde
    nichts umgestellt.
  - **Platz auf DK-Seite 2:** Mit dem vollständigen Wortlaut lief Seite 2 im Grenzfall (längste Notizen, Abbruch-
    oder DQ-Grund) bei LK 2/3 um etwa 13 pt über. Vorgeschlagen: (a) Schreibfläche 27 mm, (b) 5 Punkt, (c) PDF-Text
    kürzen. **Entscheidung (Marco 15.12.2026): (c).** Umsetzung: `VERLEITUNGEN_2027_PDF` (Auswahl über
    `verleitungen(neue_po, pdf=True)`) kürzt nur die Eigengeruch-Anleitung der Behältnisstrecke (LK 2 „… an den
    Seitenwänden eines Behältnisses anzubringen (ca. 3 Sek.)“, LK 3 „Eigengeruchsverleitung (ca. 5 Sek.)“), der
    Online-Bogen bleibt vollständig; 7 Punkt und 30 mm bleiben. Reserve auf Seite 2 im Grenzfall jetzt etwa 3 pt
    (alte PO etwa 6 pt); eine volle Zeile ist mit vollständigen übrigen Inhalten nicht erreichbar, weil der Hinweis
    auch ohne Eigengeruch-Angabe zwei Zeilen braucht. Test für die PDF-Fassung, Seitentests wieder grün.
  - **Gegenprüfung (Marco 15.12.2026):** Punkte 1–7 umgesetzt: Spaltenkopf der Behältnis-Tabelle vor der
    Breitenanpassung gesetzt (mit Test, auch beim Wechsel der PO), Kommentar/Docstring in `pdf_export.py`,
    `Architektur.md` (PDF-Fassung), Einsortierung in `Modulreferenz.md`, dieser Satz zu den Zeilenenden, Hilfe
    (Spaltenkopf und Zeilenname ab 2027), GUI-Test ohne/mit unlesbarem Datum. Punkt 8 (nur etwa 3 pt Reserve auf
    DK-Seite 2 im Grenzfall) bleibt so (Marco), ohne Entscheidungsdokument.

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
  Laut Marco erledigt (16.12.2026).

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
