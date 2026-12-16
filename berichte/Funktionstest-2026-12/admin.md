# Funktionstest Dezember 2026 – Persona Vereins-Admin

Stand des Codes: Commit `4da6acd` (Arbeitsstand sauber), Test am 16.12.2026. Persona: technisch versierter
Vereins-Admin, der Programm, Sicherungen und alte Termine betreut und Grenzfälle sucht. Getestet wurde über die
Daten- und PDF-Schicht mit eigenen Skripten (Anaconda-Python 3.14) sowie über ausgewählte vorhandene GUI-Tests mit
simulierter Uhr. Alle Daten sind erfunden.

## Überblick

- Zwei Termine mit je 50 erfundenen Meldungen über alle zwölf Prüfungen (ED Trümmer/Fläche/Behältnis und DK, je
  LK 1–3): 31.12.2026 (alte PO) und 01.01.2027 (neue PO), mit gleichen Meldungen und Punkten. So geht jeder
  Unterschied auf die PO zurück. Enthalten sind Gleichstände auf Platz 1 und auf tieferen Plätzen (ED und DK), ein
  entschiedenes und ein offenes Stechen, Abbrüche mit jedem Grund und ohne Grund, DQ mit beiden Gründen und ohne
  Grund, Hunde in zwei ED (Chip mit Leerzeichen, Tätowierung in anderer Schreibweise, ohne Chip über Hundeführer und
  Rufname), eine Mischung aus DK und ED, „keine Teilnahme“ und lange Notizen.
- **Ergebnis:** In beiden Fassungen stimmen die Plätze der 49 gewerteten Meldungen (Nr. 25 steht auf „keine
  Teilnahme“) mit einer von Hand aufgestellten Erwartungstabelle überein, ebenso 8 Teilbewertungen. Sicherung,
  CSV-Rundreise, alle PDFs und der Stichtag arbeiten ohne Fehler. Gefunden wurden:
  - ein belegter Befund der Schwere niedrig bis mittel (Mischbetrieb mit 1.0.65),
  - drei niedrige Befunde und ein Hinweis, der nicht öffentlich ist,
  - ein Prozesshinweis: Meine GUI-Testläufe haben wahrscheinlich in die echte Registry geschrieben.

## Befunde nach Schwere

### M1 (niedrig bis mittel, belegt): Bearbeitung mit 1.0.65 holt alte Gründe der neuen PO zurück

- **Stelle:** `ergebnisse.abbruch_grund_neu` und `ergebnisse.dq_grund`. Lesend über `shs_core.abbruch_code` und
  `shs_core.dq_code`, die nur prüfen, ob `abbruch` bzw. `disqualifiziert` gesetzt ist. 1.0.65 kennt beide Spalten
  nicht und setzt sie nie zurück.
- **Nachstellung:** Skript `s3_phase.py`, drei Läufe auf derselben Datei. Die Datei ist eine Kopie von
  `testdaten/altversionen/v1.0.65/termin.sqlite`. Für 1.0.65 wurde der Code mit `git archive v1.0.65` in den
  Temp-Ordner entpackt.
  1. Arbeitsstand: Datum auf 01.01.2027 gesetzt. Abbruch bei „Ben“ mit Grund „Fehlverhalten“, DQ bei „Frieda“ mit
     Grund „Sozialverträglichkeit“.
  2. 1.0.65 öffnet die Datei ohne Fehler und zeigt erwartungsgemäß „Abbruch“ ohne Punkte bzw. „Disqualifiziert“.
     Dann wird bei Ben der Abbruch zurückgenommen und **ohne Grund** neu gesetzt. Bei Frieda wird die DQ
     zurückgenommen und **ohne Grund** neu gesetzt (`setze_ergebnis_status` von 1.0.65).
  3. Arbeitsstand öffnet die Datei wieder.
- **Erwartet:** Ben „Abbruch“ ohne Grund (ab 2027 eine Teilbewertung ohne Grundtext), Frieda „Disqualifiziert“ ohne
  Grund. Das ist der Stand, den der Bearbeiter in 1.0.65 gesetzt hat.
- **Tatsächlich:** Ben „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“ (80 Punkte Teilbewertung), Frieda
  „Disqualifikation wegen mangelhafter Sozialverträglichkeit“. Die Gründe aus Schritt 1 sind zurück, obwohl sie in
  Schritt 2 gelöscht und ohne Grund neu gesetzt wurden. Wird in 1.0.65 nur zurückgenommen, bleibt der Grund
  ebenfalls in der Datei stehen. Er kommt zurück, sobald eine Version bis 1.0.65 die Markierung wieder setzt. Der
  Arbeitsstand selbst überschreibt beide Spalten bei jedem `setze_ergebnis_status` und ist davon nicht betroffen.
  Dieser Teil ist aus dem Code abgeleitet, nicht eigens nachgestellt.
- **Abgrenzung:** `Fortschritt.md` (15.12.2026, Verifikation Punkt 4) hält fest, dass ein älterer Server einen Grund
  der neuen PO in der Datei stehen lässt. Dort geht es um das Stehenlassen beim Abgleich. Dass der Grund nach
  einer Rücknahme in der alten Version wiederkehrt, steht weder dort noch in C46 (C46 behandelt unbekannte Werte).
  Eintreten kann das nur, wenn ein Termin ab 2027 mit 1.0.65 oder älter bearbeitet wird, etwa auf einem zweiten
  Vereins-PC oder in einem nicht aktualisierten Web-Container.

### N1 (niedrig, belegt auf Datenebene): Datum aus Versionen bis 1.0.28 kann still nach alter PO werten

- **Stelle:** `db_stamm.lies_datum` (nur `JJJJ-MM-TT` und `T.M.JJJJ`), `db_ergebnisse._veranstaltungsdatum`
  (unlesbar → `None` → alte PO).
- **Nachstellung:** `s2_datum.py`. 17 Werte wurden per SQL in Kopien geschrieben („manipulierte Datei“). Das
  Programm selbst normalisiert das Datum erst seit 1.0.29. In `v1.0.0` bis `v1.0.28` wurde `dialog.datum.text().strip()`
  unverändert gespeichert, nur mit dem Platzhalter „JJJJ-MM-TT“.
- **Ergebnis:** `2027-1-1`, `01.01.27`, `2027/01/01` und `2027-01-01T00:00` werden nach **alter** PO gewertet
  (Stechen in der Ergebnisliste, Abbruch ohne Grund ohne Punkte). `1.1.2027`, ` 2027-01-01 ` und `01.01.2027` werden
  richtig nach neuer PO gewertet. Beim Öffnen erscheint kein Hinweis. Eine Code-Suche in `app.py` und `desktop_*.py`
  fand keinen. Sichtbar ist es nur über „Hilfe → PO Stand“ („Termine ohne lesbares Datum werden nach dieser
  Fassung gewertet“) und in der Anzeige des Rohwerts im Veranstaltungsdialog.
- **Erwartet (Admin-Sicht):** Ein sichtbarer Hinweis beim Öffnen, sobald das Datum nicht lesbar ist und die
  Wertung deshalb auf der alten PO beruht. Dass ohne lesbares Datum die alte PO gilt, ist gewollt (Docstring von
  `neue_po_gilt`, PO_01012027.md). Es fehlt nur der Hinweis. Fälle in der Praxis sind wenig wahrscheinlich: Es
  braucht einen 2027-Termin, der mit einer Version bis 1.0.28 angelegt wurde.

### N2 (niedrig, belegt): DQ-Weitergabe überspringt eine Meldung mit „keine Teilnahme“

- **Nachstellung:** `s6_hund.py` Fall e. Ein Hund ist in Trümmer LK 1 und Fläche LK 1 gemeldet, mit gleichem Chip.
  Die Fläche-Meldung steht auf „keine Teilnahme“. Dann wird die Trümmer-Meldung disqualifiziert (Termin 2027) und
  danach „keine Teilnahme“ zurückgenommen.
- **Tatsächlich:** Die DQ wird nicht weitergegeben (`weitere_starts_des_hundes` nimmt nur teilnehmende Meldungen).
  Nach der Rücknahme startet der Hund in der Fläche ohne DQ und ohne Hinweis.
- **Erwartet:** Laut PO 13 gilt die DQ für alle Starts des Hundes. Ob eine zurückgeholte Meldung davon erfasst sein
  soll, ist eine fachliche Frage. Das Verhalten ist im Docstring („teilnehmenden Meldungen“) so beschrieben, die
  Folge beim späteren Zurücknehmen aber nicht. Verwandt mit M1 aus dem Richter-Bericht (`richter-web.md`: zweiter
  Start bleibt nach Rücknahme still DQ). Das ist dort die umgekehrte Richtung.

### N3 (niedrig, belegt für die Daten, nicht am Bildschirm gesehen): Eigene Demo verstößt freitags ab 2027 gegen PO 8.2

- **Stelle:** `demo_daten.veranstaltung()` setzt kein `zeitplan_start`. `db_zeitplan._zeitplan_startzeit` nimmt dann
  09:00. Ab 2027 spielt die Demo am heutigen Datum nach neuer PO.
- **Belegt (`s7_nachpruefung.py uhr` mit `SHS_FAKE_HEUTE`):**

  | simulierte Uhr | Demo-Datum | neue PO | Meldungen | Freitag-Hinweis bei Standardbeginn |
  |---|---|---|---|---|
  | 31.12.2026 23:59 | Do 31.12.2026 | nein | 8 | nein |
  | 01.01.2027 00:01 | **Fr** 01.01.2027 | ja | 13 | **ja** |
  | 02.01.2027 12:00 | Sa 02.01.2027 | ja | 13 | nein |
  | 08.01.2027 08:00 | **Fr** 08.01.2027 | ja | 13 | **ja** |

- **Abgrenzung:** `Fortschritt.md` (16.12.2026, Demoprüfung) legt das Datum für „Neue PO vorführen“ vor 2027 bewusst
  auf Samstag, den 02.01.2027, „damit kein Freitag-Hinweis erscheint“. Für eine Demo an einem Freitag ab 2027 ist das
  nicht bedacht.
- **Folge (abgeleitet):** Der Reiter Zeitplan der eigenen Demo zeigt dann „Freitagsprüfung: Beginn laut
  Prüfungsordnung frühestens 12:00 Uhr.“. Die Demo-Tests laufen mit der Uhr auf dem 01.01.2027 grün, prüfen diesen
  Hinweis also nicht. Am Bildschirm nicht nachgesehen.

### N4 (Hinweis, nur manipulierte Datei)

Ein Hinweis zu einem Wert, der sich nur mit einer manipulierten Termin-Datei einschleusen lässt. Details stehen bis
zum Release außerhalb des Repos (Regel „Sicherheitsfunde erst nach dem Release veröffentlichen“). Über die Oberfläche
ist der Fall nicht erreichbar, und es gibt weder Absturz noch Datenverlust.

### Prozesshinweis: Registry-Rückstände durch GUI-Tests

**Diese Sitzung hat vermutlich in Marcos echte Einstellungen geschrieben.** Ich habe 3 × 70 vorhandene GUI-Tests
gestartet (`test_gui_demo.py`, `test_gui_ummeldung.py`, Auswahl aus `test_gui_darstellung.py`), bevor ich die
Übergabe der Prüfungsleitungs-Sitzung gelesen hatte. Die Umlenkung in `conftest.py` wirkt unter Windows nicht.
Nachgeprüft, nur lesend: Nach `QSettings.setDefaultFormat(IniFormat)` liefert `QSettings("x", "y").fileName()`
weiterhin `\HKEY_CURRENT_USER\Software\x\y`. GUI-Tests, die Einstellungen setzen oder zurücksetzen, treffen also
`HKCU\Software\SHS-Pruefungsprogramm\Desktop`.

Jetzt stehen dort nur zwei Werte: `export\ohne_nachfrage=false` und `teilnehmer\sicherung_vor_loeschen=false`. Den
Stand vor meinem Lauf kenne ich nicht. Ob Werte überschrieben oder gelöscht wurden, lässt sich nicht mehr
feststellen. Die parallelen Sitzungen kommen als Ursache ebenso in Frage. Weitere GUI-Tests habe ich danach nicht
gestartet, die Registry habe ich nicht verändert. Marco sollte die Einstellungen im Menü prüfen.

## Bestätigt korrekt (mit Nachstellung)

- **Alt gegen neu, gleiche Daten:** genau die erwarteten Unterschiede (`s1_termine.py`):
  - Stechen nur alt, Suchpunkte-Entscheid nur neu. Beispiel Trümmer LK 1: 95/95/95 mit Suche 58/60/58 ergibt alt
    1. (nach Stechen), 2., 2. und neu 1., 2., 2.
  - Geteilte Plätze bei gleicher Suche, auch auf Platz 2 und im DK.
  - Abbruch ohne Grund: alt 0, neu Teilbewertung.
  - Texte der neuen PO für Abbruch und DQ.
  - DQ-Weitergabe nur neu: Chip mit Leerzeichen am Ende, DK→ED. Bei „Flocke“ lief die Weitergabe über Hundeführer
    und Rufname, weil „Täto ABC-123“ weniger als 8 Ziffern hat.
  - Tätowierung eigens geprüft (`s7_nachpruefung.py taeto`): „Täto 1234 5678“ und „tattoo 12345678“ mit
    verschiedenem Rufnamen gelten als derselbe Hund und geben die DQ weiter. Die Chipnummer „12345678“ mit
    denselben Ziffern gilt als anderer Hund und bekommt nichts.
  - Mehrfachmelde-Hinweis: alt fünf Hunde, neu nur die DK/ED-Mischung.
- **Datum verlegen:** alt→neu und neu→alt ergibt dieselbe Wertung wie ein frisch angelegter Termin. Ausnahme sind
  die DQ-Weitergaben, die bleiben bzw. ausbleiben, wie in `Fortschritt.md` (15.12.2026, Punkt 3) entschieden. Hin
  und zurück ergibt den Ausgangszustand. Ein gespeicherter Stechen-Sieger wird nach neuer PO ignoriert und gilt nach
  der Rückverlegung wieder. Ein „Fehlverhalten“-Abbruch in einem Termin nach alter PO behält seinen Text und ist am
  Desktop und im Web wählbar (gewollt, Code-Kommentare).
- **Stichtag:** Uhr 31.12.2026 23:59, 01.01.2027 00:01 und 02.01.2027:
  - `test_gui_demo.py`, `test_gui_ummeldung.py` und aus `test_gui_darstellung.py` die Tests mit „demo“ oder
    „po_stand“ im Namen, darunter `test_menue_po_stand_zeigt_po_nach_termin_datum` und
    `test_hilfe_po_stand_oben_nach_termin_datum`. Je 70 Tests grün.
  - Dass die Uhr wirkte, zeigt die Tabelle bei N3: Demo-Datum, PO und Zahl der Meldungen wechseln am Stichtag.
  - Freitag: 01.01. und 08.01.2027 um 11:59 ergeben einen Hinweis, um 12:00 keinen. Der 25.12.2026 (alte PO) ergibt
    keinen.
  - Ummeldung: 6 Tage vorher rechtzeitig, 5 Tage vorher zu spät, Prüfung 31.12.2026 nie.
- **Termin ohne Veranstaltung, mit leerem oder unlesbarem Datum:** öffnet, wird nach alter PO gewertet, alle
  Ausgaben laufen, `liste_termine` zeigt alle Dateien als lesbar.
- **1.0.65 liest Dateien des Arbeitsstands:** Beide mit dem Arbeitsstand angelegten Termine (50 Meldungen) öffnen
  in 1.0.65 über `termin_oeffnen` ohne Fehler, zusätzliche Spalten werden toleriert (`s8_v1065_neu.py`). Es entstehen
  49 gewertete Meldungen, die Ergebnisliste mit 3 Seiten und die Bögen mit 58 Seiten. Beim 2027-Termin steht kein
  „Stechen“ in der Liste, weil 1.0.65 PO1 schon kannte.

  Die übrige Wertung folgt der Logik von 1.0.65, wie in `Fortschritt.md` beschrieben:
  - „Fehlverhalten“ wird zu „Abbruch“ ohne Punkte.
  - Ein Abbruch ohne Grund ergibt 0 Punkte statt einer Teilbewertung.
  - Der DQ-Grund wird nicht angezeigt.

  Außerdem migriert der Arbeitsstand eine Datei von 1.0.65 ohne Verlust.
- **Sicherung:** mit und ohne Passwort. Beide Termine und die gemischt bearbeitete 1.0.65-Datei kommen nach dem
  Wiederherstellen unverändert zurück, die neuen Gründe eingeschlossen (6 bzw. 9 Zeilen, Ergebniszeilen
  bytegleich). Ein falsches Passwort ergibt `PasswortFalschError`.
- **CSV:** 50 Zeilen exportiert und importiert, ohne Fehler. Ein zweiter Import überspringt alle 50 als Dubletten.
  Startnummer, „keine Teilnahme“ und Gegenstände kommen bewusst nicht mit (Kommentar über `CSV_EXPORT_SPALTEN`,
  Hinweis beim Import). Leerzeichen am Ende der Chipnummer werden entfernt.
- **PDFs beider Termine:** 24 Ausgaben je Termin, alle fehlerfrei. Dazu gehören Ergebnisliste, Etiketten-Ergebnisliste,
  leere Liste, alle Bögen (58 S.), alle Bögen je Disziplin (67 S.), Behältnis-Etiketten, Richter- und Behältnis-Bedarf,
  Statistik, Übersicht der Prüfungsleitung, Chipliste, Zeitplan, Anmeldeformular, Quittungen, Checkliste und
  Abrechnung, außerdem neun Einzelbögen. Textprüfung mit pypdf:
  - **Alter Termin:** „Stechen“ und Texte der alten PO enthalten. Keine Gleichstand-/Suchpunkte-Sätze, keine
    Verleitungen 2027, kein „materialähnlich“.
  - **Neuer Termin:** umgekehrt.
- **Bedarfsliste und Etiketten (`s7_nachpruefung.py bedarf`):** Die Zeile „LK 3 mit separatem Behältnis“ hat alt
  7 Material-Verleitungen (1 je Person, gesamt 23). Neu heißt sie „LK 3 mit separaten Behältnissen“ und hat 21
  (3 je Person, gesamt 37), mit dem Spaltenkopf „materialähnliche Gegenstände“. Die übrigen Zeilen sind gleich, wie
  in `Fortschritt.md` (15.12.2026, PO6) beschlossen. Es gibt 23 Behältnis-Etiketten, so viele wie Meldungen mit
  Behältnisstrecke (ED und DK).
- **DK-Bogen an der 2-Seiten-Grenze:** LK 1/2/3 × beide Termine × {ohne, Abbruch Fehlverhalten, Abbruch Verletzung
  HF, Abbruch ohne Grund, DQ Fehlverhalten HF, DQ Sozialverträglichkeit}. Jeweils mit 500 Zeichen Notiz je
  Disziplin („WWWWWWWWW “ als breiteste Zeichen) und Skizzen-Angaben mit Höchstwerten. Alle 36 Bögen haben genau
  2 Seiten.
- **Gleicher Hund (Kleinfälle `s6_hund.py`):**
  - Eine Meldung ohne Chip, die zu zwei verschiedenen Chips passt, gibt nichts weiter und bekommt nichts.
  - Drei ED oder dieselbe Disziplin in zwei LK werden gemeldet.
  - „Chip 276-098-…“ und „276 098 …“ gelten als derselbe Hund.

## Hypothesen (nicht belegt)

- **Kurze Tätowiernummern:** Eine Nummer wie „Täto ABC-123“ hat weniger als 8 Ziffern. Sie zählt also gewollt nicht
  als Kennzeichnung (`MIN_ZIFFERN_KENNZEICHNUNG`, Marco 16.12.2026), und der Hund wird nur über Hundeführer und
  Rufname erkannt. Im Test hat das gereicht. Bei einem Hund mit kurzer Tätowierung und abweichend geschriebenem
  Rufnamen gäbe es keine DQ-Weitergabe. Nicht weiter verfolgt, da so entschieden.

## Messwerte (Medianwerte, laut: drei andere Sitzungen liefen parallel)

| Vorgang (50 Meldungen) | alt | neu |
|---|---|---|
| Termin anlegen samt Ergebnissen (Skript) | 0,52 s | 0,52 s |
| `berechne_auswertung` (Median 5) | 2 ms | 1 ms |
| Automatisch verteilen, 3 Richter (Median 3) | 15 ms | 35 ms |
| Ergebnisliste-PDF (Median 3) | 43 ms | 38 ms |
| Alle Bewertungsbögen, 58 S. (Median 3) | 465 ms | 509 ms |
| Alle Bögen je Disziplin, 67 S. | 507 ms | 536 ms |
| Sicherung 2 Termine ohne/mit Passwort | 0,01 s / 0,03 s | |
| CSV-Import 50 Zeilen | 0,14 s | 0,12 s |
| GUI-Tests Demo/Ummeldung/PO Stand (70 Tests) | 20–23 s je Uhrzeit | |

Keine Überschneidungen im automatisch verteilten Zeitplan. In der Daten- und PDF-Schicht ist mit 50 Meldungen
nichts spürbar langsam. Die Oberfläche wurde nicht gemessen.

## Isolation

- Alle Skripte und Dateien liegen in `%TEMP%\shs_funktionstest_admin`. `USERPROFILE` und `HOME` zeigten dorthin.
  Jedes Skript bricht ab, wenn `Path.home()` außerhalb liegt. Sicherung und Wiederherstellen liefen mit
  ausdrücklichem `ordner=`.
- Der echte Ordner `~\SHS-Pruefungsprogramm` hatte vorher und nachher 82 Einträge mit gleichen Größen und Zeiten.
- `git status` zeigt nur den Berichtsordner. Die Altversion wurde nur als Kopie geöffnet, der Code von 1.0.65 nur
  per `git archive` in den Temp-Ordner entpackt.
- **Registry nicht isoliert:** Die vorhandenen GUI-Tests liefen gegen die echte Registry, siehe Prozesshinweis
  oben. Die Isolation war damit nur für Dateien vollständig.

## Nicht getestet

- Lokale Test-EXE (`dist\`): nicht gestartet, weil sie die Einstellungen in die Registry schreibt.
- Desktop-Oberfläche von Hand und Bildschirmansicht der Hinweise: nur über Daten- und PDF-Schicht sowie die
  genannten vorhandenen GUI-Tests. Dazu gehören Auswertungsreiter, Zeitplan-Hinweis, Abbruch-Auswahl bei
  verlegtem Datum und „PO Stand“-Fenster.
- Web, PostgreSQL und Abgleich Desktop↔Web: siehe Bericht `richter-web.md`.
- Optische Prüfung der PDFs (Layout, Überlappungen): nur Seitenzahl und Textinhalt geprüft.
- Automatische Kopien (`Auto-Sicherung`), Import aus einem anderen Termin, OMA- und Formular-Import.
- Mutationstests: keine durchgeführt.
- Ältere Versionen: Als alte Version lief nur 1.0.65, als Code und als Testdatei. Dateien aus 1.0.0 bis 1.0.64 habe
  ich nicht mit neuen Gründen gemischt bearbeitet. Das Problem mit dem Datumsformat (N1) ist für Versionen bis
  1.0.28 nur aus dem Code abgeleitet.

## Skripte (nicht im Repo)

`%TEMP%\shs_funktionstest_admin\skripte\`:

- `gen.py`: 50 Meldungen, Momentaufnahme, Vergleich
- `s1_termine.py`: alt/neu, Datum verlegen
- `s2_datum.py`: Datumswerte, Freitag, Ummeldung
- `s3_phase.py`: Wechsel Arbeitsstand ↔ 1.0.65
- `s4_sicherung_csv_pdf.py`: Sicherung, CSV, PDFs, Messwerte, DK-Grenzfall
- `s5_csv.py`: CSV-Abgleich
- `s6_hund.py`: Kleinfälle „gleicher Hund“
- `s7_nachpruefung.py`: Erwartungstabelle, Tätowierung, Bedarf und Etiketten, Uhr und Demo-Datum
- `s8_v1065_neu.py`: Termine des Arbeitsstands mit 1.0.65 öffnen

Aufruf jeweils mit
`USERPROFILE`/`HOME` auf `%TEMP%\shs_funktionstest_admin\home` und `PYTHONPATH` auf Repo und Skriptordner.
