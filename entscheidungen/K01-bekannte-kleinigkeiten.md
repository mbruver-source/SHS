# K1: Bekannte Kleinigkeiten

- **Status:** akzeptiert (Schönheitsfehler und Randfälle ohne Datenrisiko)
- **Zusammengelegt am 11.11.2026** aus den bisherigen Einzeldokumenten C12, C13, C16, C17, C18, C19, C20, C22, C23, C24, C25, C32, C33, C39, C40 (Nummern bleiben in `OFFEN.md` erhalten)

## Wann neu bewerten

Nur wenn ein Nutzer den Punkt meldet oder bei einer Überarbeitung des betroffenen Bereichs.

## C12: Screenshots `handbuch_anmeldeformular`, `bewertungsbogen` mit alter PDF-Schrift

Seit 15.10.2026.

Screenshots `handbuch_anmeldeformular`, `bewertungsbogen` mit alter PDF-Schrift

Fundstellen:

- `historie/2026-10.md`, Abschnitt „Version 1.0.48 (15.10.2026, Build auf Marcos Wunsch „test durch. neues build“)“

## C13: Richter-Bedarf-PDF ragt ca. 2 mm in den Rand

Seit 25.09.2026. **Behoben 23.12.2026** (ausgeliefert mit 1.0.67): Alle Tabellen der PDF sind höchstens 174 mm breit
(Satzbreite), geprüft in `test_leistungsrichter_bedarf_bleibt_in_den_seitenraendern`.

Fundstellen:

- `historie/2026-09.md`, Abschnitt „25.09.2026: Behältnis-Bedarf im Reiter „Übersicht“ (shs-grill, noch ohne Build)“

## C16: Demo-Countdown „(3)“ steht nach einer Meldung kurz weiter

Seit 05.10.2026.

Demo-Countdown „(3)“ steht nach einer Meldung kurz weiter

Fundstellen:

- `historie/2026-10.md`, Abschnitt „Version 1.0.43 (05.10.2026, Build auf Marcos Wunsch „neuer Build“)“

## C17: Zeitplan lädt beim Designwechsel neu

Seit 23.09.2026.

Zeitplan lädt beim Designwechsel neu (nicht übernommene Startzeit, Scrollposition gehen verloren)

Fundstellen:

- `historie/2026-09.md`, Abschnitt „23.09.2026: Hintergrund-Designs für die Desktop-App (Arbeitsstand, noch kein Build)“

## C18: Ordner `Ausdrucke\<Termin>` bleibt beim Löschen eines Termins

Seit 03.10.2026.

Ordner `Ausdrucke\<Termin>` bleibt beim Löschen eines Termins

Fundstellen:

- `historie/2026-10.md`, Abschnitt „Rubrik ux_test_2026_10 – Aufgabenliste (angelegt 02.10.2026)“

## C19: Startnummern-Kleinpunkte V4, V5, B, Anzeige der Standardgröße

Seit 09.10.2026.

Startnummern-Kleinpunkte V4, V5, B, Anzeige der Standardgröße

Fundstellen:

- `historie/2026-10.md`, Abschnitt „09.10.2026: Startnummern zurücksetzen und Bereiche automatisch festlegen (Arbeitsstand; bis zum nächsten Build uncommittet)“
- `historie/2026-10.md`, Abschnitt „Version 1.0.46 (09.10.2026, Build auf Marcos Wunsch „neuer Build“)“

## C20: Dialoggrößen als feste Zahlen

Seit 21.09.2026.

Dialoggrößen als feste Zahlen

Fundstellen:

- `historie/2026-09.md`, Abschnitt „Codeprüfung (21.09.): 3 Bereichs-Subagents (Desktop/Web/Daten), 12 Punkte im Desktop-Bereich umgesetzt“

## C22: Handbuch Kap. 13 nennt den Abmelden-Knopf „Link oben rechts“

Seit 03.10.2026.

Handbuch Kap. 13 nennt den Abmelden-Knopf „Link oben rechts“

Fundstellen:

- `historie/2026-10.md`, Abschnitt „Version 1.0.41 (03.10.2026, Build auf Marcos Wunsch „neues Build“)“

## C23: „Alle speichern“ ab 201 Teilnehmern ganz oder gar nicht, ohne eigenen …

Seit 16.10.2026.

„Alle speichern“ ab 201 Teilnehmern ganz oder gar nicht, ohne eigenen Handbuchsatz

Fundstellen:

- `historie/2026-10.md`, Abschnitt „Lasttest mit 200 / 500 / 1000 Teilnehmern (16.10.2026)“

## C24: Ergebniserfassung

Seit 18.10.2026.

Ergebniserfassung: Gelb erst nach dem Übernehmen (der rote Rahmen kommt seit UX-Test 2026-11 T4, 04.11.2026, schon beim Tippen); Demo markiert das Zellenrechteck

Fundstellen:

- `historie/2026-10.md`, Abschnitt „19.10.2026: O8 Ergebniserfassung, Schritt 2: Zellen und Delegates statt Eingabefelder (automatische Abarbeitung)“

## C25: Ansichtswechsel bei 1000 Teilnehmern 0,42 s

Seit 19.10.2026.

Ansichtswechsel bei 1000 Teilnehmern 0,42 s (Ziel war < 0,3 s)

**Neu bewertet am 16.12.2026 (Marco, Lasttest L3):** Der Ansichtswechsel war seit Oktober langsamer geworden
(belegt: 1.0.53 neues Erscheinungsbild mit Kopfbalken +0,12 s, 1.0.58 neue Reiter +0,06 s, Rest nicht
eingegrenzt; Bericht `berichte/Lasttest-2026-12/L3-Ursache.md`). Umgesetzt: verborgene Reiter laden erst beim
Anzeigen, der Kopfbalken liest die Teilnehmer nicht ein zweites Mal. Gemessen unter Last (Median, abwechselnd
vorher/nachher): 500 Meldungen 0,83 → 0,50 s, 1000 Meldungen 1,11 → 0,78 s. Das Ziel 0,3 s bei 1000 Meldungen
wird aufgegeben; diese Werte sind akzeptiert (Stylesheet und Umfärben der Ergebniserfassung machen allein etwa
die Hälfte des Wechsels aus). Bis 500 Meldungen werden Neuaufbau und Sortieren eingehalten.

Fundstellen:

- `historie/2026-10.md`, Abschnitt „19.10.2026: Rückfragen 3–8 der offenen Punkte entschieden und umgesetzt“
- `historie/2026-12.md`, Abschnitt „16.12.2026: UX- und Lasttest der neuen PO (Marco)“

## C32: Website- und Projekt-Kleinigkeiten

Seit 30.09.–08.10.2026.

Website- und Projekt-Kleinigkeiten (Website F2/F4, Review-Historie im Docstring, Chrome-Tipp, Maintainer-Adresse im .deb, Selbsttest legt evtl. leeren Termine-Ordner an)

Fundstellen:

- `historie/2026-09.md`, Abschnitt „30.09.2026: 3D-Behältnisse auf der GitHub Page (Website, kein Build nötig)“
- `historie/2026-10.md`, Abschnitt „07.10.2026: QS-Prüfung `db_sicherung.py` (Arbeitsstand; Code bis zum nächsten Build uncommittet)“
- `historie/2026-10.md`, Abschnitt „Version 1.0.45 (07.10.2026, Build auf Marcos Wunsch „jetzt ein neues build“)“
- `historie/2026-10.md`, Abschnitt „08.10.2026: Hinweis „Browser blockiert den Download““
- `historie/2026-10.md`, Abschnitt „03.10.2026: Ergänzende Testarten T1–T3 vorgemerkt (nur Dokumentation, kein Code geändert)“

## C33: Alte `haken.png` im TEMP-Ordner wird nicht aufgeräumt

Seit 14.10.2026.

Alte `haken.png` im TEMP-Ordner wird nicht aufgeräumt

Fundstellen:

- berichte/Desktop-Pruefung-2026-10/aufgaben.md:7

## C39: UX-Test 2026-11, R-B26

Seit 05.11.2026.

UX-Test 2026-11, R-B26 (feste Pause): Pläne über Mitternacht, Mindestabstands-Wartezeit bleibt vor einer festen Pause stehen, ~~feste Uhrzeit beim Bearbeiten nicht änderbar~~ (behoben 25.12.2026)

Fundstellen:

- berichte/UX-Test-2026-11/aufgaben-note1.md (R-B26)

## C40: UX-Test 2026-11

Seit 05.11.2026.

UX-Test 2026-11: Demo-Erklärfenster verdeckt auf 1366 px unten rechts einen Teil des breiteren Termin-Dialogs (auf 1920 px nicht); Termin-Dialog bei Schrift „Groß“ ohne angehakte Prüfungen 10 px Bildlauf

Fundstellen:

- historie/2026-11.md (B19)

## C44: Zeitplan bei „Sehr groß“ mit drei oder mehr Richtern

Seit 21.11.2026 (Marco, Build-Vorbereitung 1.0.63).

Bei Schrift „Sehr groß“ auf 1366 px Breite bleiben die Richter-Spalten ab drei Richtern bei der
Mindestbreite von 300 px; die Knöpfe darin werden gequetscht. Abhilfe ohne Datenrisiko: „Groß
anzeigen“ zeigt eine Spalte über die ganze Breite.

Geändert 24.12.2026 (Marco): Mit der neuen Oberfläche rückt „Offene Starts“ bei Platzmangel als Zeile unter die Spalten. Bei „Normal“
und „Groß“ sind auf 1366 px drei Spalten ganz zu sehen, bei „Sehr groß“ zwei, dann wird seitlich gerollt.

Fundstellen:

- historie/2026-11.md „21.11.2026: Wünsche 3 und 5, Großansicht im Zeitplan …“

## C51: Sicherungsvermerk bei außerhalb ersetzter Termin-Datei

Seit 25.12.2026 (Marco).

Ersetzt jemand eine Termin-Datei im Windows-Explorer durch eine andere mit demselben Namen, kann das Programm dafür ein falsches
„zuletzt gesichert“ anzeigen. Eine Bindung an Verein und Prüfungsdatum würde den Vermerk schon verlieren, wenn nur das Datum
geändert wird; das käme häufiger vor.

## C52: Halbe Eingaben beim Herunterfahren und beschädigte Dateien

Seit 24.12.2026 (Marco).

Fährt Windows herunter und lässt keine Rückfrage zu, geht eine halbe Eingabe wie „45,“ verloren (gültige Punkte werden gespeichert).
Bei beschädigten Termin-Dateien bleiben sehr seltene Fehler im Zeitplan. Beim Schließen durch den Nutzer und beim Verlassen des Felds
bleibt eine halbe Eingabe dagegen rot stehen und wird gemeldet.

## C53: Verteilen und große Web-Termine langsamer als in 1.0.66

Seit 29.12.2026 (Marco: „So lassen“).

„Automatisch verteilen…“ braucht mit 5 Richtern bei 200 Teilnehmern 0,2 s (vorher 0,05 s), bei 1000 Teilnehmern 1,3 s (vorher 0,3 s),
weil es Überschneidungen besser vermeidet. Viele Web-Seiten brauchen bei 1000 Starts und 8 Richtern 0,1 bis 0,3 s mehr, bei 60 Starts
kaum; dafür geht keine Eingabe mehr unbemerkt verloren.
