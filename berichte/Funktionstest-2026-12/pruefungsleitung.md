# Funktionstest Dezember 2026: Persona Prüfungsleitung

Stand: 16.12.2026, Programmstand `4da6acd` (Arbeitsbaum sauber zu Beginn des Laufs). Persona: Prüfungsleiterin,
langjährige Leistungsrichterin, kennt die PO genau, mittlere PC-Kenntnisse. Frage: Wertet das Programm fachlich
korrekt nach der bisherigen PO (gültig ab 01.07.2022) und nach der neuen PO (gültig ab 01.01.2027)?

Alle Namen, Hunde, Chipnummern und Vereine sind erfunden. Abschnittsnummern verweisen auf die PO-Texte, die nur
lokal in `_unveroeffentlicht/PO/` liegen. Sie werden hier nicht zitiert.

## Kurzfassung

- **Wertung nach beiden PO fachlich korrekt.** Plätze, Wertnoten, Gleichstand, Stechen, Abbruch-, DQ-Texte und
  DQ-Weitergabe stimmen für alle 2 × 50 Meldungen mit den von Hand hergeleiteten Sollwerten überein. Je Meldung
  wurden außerdem Auswertung, Ergebnisliste, Etikett und Bewertungsbogen per Skript gegeneinander geprüft. Die
  Umschaltung erfolgt genau zwischen dem 31.12.2026 und dem 01.01.2027, auch bei den Verleitungen auf den Bögen.
- **Ein neuer Befund, mittlere Schwere, außerhalb der Wertung:** Die Umlenkung der Einstellungen in `conftest.py`
  wirkt nicht. GUI-Tests schreiben in die echten Einstellungen des Windows-Benutzers (Registry) und löschen sie
  (B1).
- **Zwei Hinweise zur Bedienung, niedrig:** Bei Ungehorsam nach der alten PO nimmt das Programm eingetragene Punkte
  der laufenden Disziplin an und zählt sie mit (H1). Kurze Tätowiernummern mit abweichendem Rufnamen verbinden zwei
  Meldungen nicht (H2). Beides ist so entschieden und dokumentiert, siehe „Bekannt“.

## Was getestet wurde

**Aufbau.** Zwei Termine mit denselben 50 erfundenen Meldungen:

- Samstag 12.12.2026: alte PO.
- Samstag 09.01.2027: neue PO.
- Kopie des Termins vom 09.01.2027, umgestellt auf den 31.12.2026 und den 01.01.2027 (Stichtagsprobe). In der Kopie
  ist zusätzlich ein Stechen-Sieger gespeichert.

Die 50 Meldungen (45 Hunde, fünf davon mit zwei Starts) verteilen sich auf alle 12 Prüfungen (DK, Trümmer, Fläche, Behältnisse, je LK 1–3), 2 bis 6
Meldungen je Prüfung. Abgedeckt sind:

| Fall | Prüfung(en) |
|---|---|
| ED-Grenzen 96 / 95 / 90 / 89 / 80 / 79 / 70 / 69 | Trümmer LK 1, Fläche LK 1, Fläche LK 3 |
| DK-Grenzen 286 / 285 / 270 / 269 / 240 / 239 / 210 | DK LK 1–3 |
| DK nicht bestanden trotz Summe 269 (eine Disziplin 69) | DK LK 2 |
| Dreifach-Gleichstand auf Platz 1, zwei mit gleicher, einer mit schlechterer Suche; dahinter Gleichstand auf Platz 4 mit verschiedener Suche | Fläche LK 1 |
| Zweifach-Gleichstand mit gleicher Suche (alt: Stechen mit Sieger) | Trümmer LK 2 |
| Zweifach-Gleichstand, verschiedene Suche (alt: Stechen offen) | Trümmer LK 3 |
| Dreifach-Gleichstand mit gleicher Suche (alt: Stechen mit Sieger), dahinter Platz 4 | Behältnisse LK 3 |
| DK-Gleichstand 270, Suchsumme 170 gegen 165 (alt: Stechen-Sieger ist der mit der schlechteren Suche) | DK LK 2 |
| DK geteilter Platz 3 (280, gleiche Suchsumme 169) | DK LK 3 |
| Abbruch mit jedem Grund (Ungehorsam, Verletzung Hund, Krankheit, Verletzung HF, Fehlverhalten) und ohne Grund, jeweils mit Punkten | Behältnisse LK 1 |
| Abbruch im DK mit Teilbewertung (Verletzung Hund, Ungehorsam in der 3. Disziplin) | DK LK 2 |
| DQ mit jedem Grund (Sozialverträglichkeit, Fehlverhalten HF, ohne Grund) | Behältnisse LK 2, DK LK 3 |
| Ein Hund in zwei Einzeldisziplinen, beide bestanden (Chip) | Fläche + Behältnisse LK 2 |
| Zwei ED, DQ in der zweiten (Chip): Weitergabe an die erste | Fläche + Behältnisse LK 2 |
| Zwei ED ohne Chip (Hundeführer + Rufname): Abbruch mit Punkten in der ersten, DQ in der zweiten | Fläche + Behältnisse LK 2 |
| Zwei ED mit kurzer Tätowiernummer und abweichendem Rufnamen, DQ in der zweiten | Fläche + Behältnisse LK 2 |
| Mischung ED + DK (Chip), DQ im DK | DK LK 3 + Fläche LK 3 |

**Ablauf wie am Prüfungstag**, Desktop offscreen über `HauptFenster` und die Reiter:

1. Termin und Teilnehmer über die Datenschicht angelegt (`init_db`, `set_veranstaltung`, `add_teilnehmer`), nicht
   über die Dialoge. Die Startnummern-Bereiche (10 je Prüfung) hat mein Skript mit `bereiche_automatisch_berechnen`
   berechnet und direkt per SQL in die Veranstaltung geschrieben. Die Startnummern vergibt die Funktion hinter
   „Fehlende Startnummern vergeben“.
2. Reiter Teilnehmer: Hinweis zu den Hunden gelesen.
3. Reiter Zeitplan: zwei Richter aus der Veranstaltung, „Automatisch verteilen“ (`verteilen_ohne_rueckfrage`),
   Überschneidungen und Zeitplan-PDF.
4. Reiter Ergebniserfassung: Punkte und Abbruchgründe je Zeile über `punkte_eintragen` und `status_setzen`, dann
   „Alle speichern“ (Sammelspeichern, da über der Grenze). Danach die DQ in einem zweiten Speichergang, so dass die
   Weitergabe über `_weitere_starts_disqualifiziert` läuft.
5. Alte PO: Stechen-Sieger über `setze_stechen_sieger`, die Funktion hinter „Stechen-Sieger festlegen…“. Der
   Dialog selbst wurde nicht bedient.
6. Reiter Auswertung: Tabelle und Hinweiszeilen gelesen.
7. PDFs direkt über `pdf_export.erstelle_*`, nicht über die Knöpfe. Text mit pypdf geprüft:
   - Ergebnisliste.
   - Ergebnisliste als Etiketten (Leistungsurkunde).
   - Bewertungsbögen: alle 50 einzeln je Termin, dazu das Sammel-PDF mit 65 Seiten.
   - Zeitplan.
   - Statistik und Übersicht Prüfungsleitung: erzeugt, aber nur die Statistik inhaltlich geprüft.
8. Abgleich je Meldung per Skript (`pruefung2.py`), gegen die von Hand geprüfte Rangliste:
   - Zeile der Auswertung: Startnummer und Punkte.
   - Ergebnisliste: Startnummer, Name, Punkte, bei DQ/Abbruch der Eintrag.
   - Etikett: „Gesamt“.
   - Bewertungsbogen: Gesamtpunktzahl bzw. Eintrag.

   Das Skript ordnet über den Namen zu und meldet deshalb bei den fünf Hunden mit zwei Starts Scheinabweichungen.
   Diese zehn Meldungen habe ich von Hand nachgesehen; sie stimmen. Sonst gab es keine Abweichung.
9. Bewertungsbögen aller neun ED-Prüfungen aus den Stichtagskopien (31.12.2026 und 01.01.2027), Verleitungszeilen
   mit PO 12.1–12.3 verglichen. Behältnis-Bedarf (`berechne_behaeltnis_bedarf`, Datenfunktion des Reiters
   „Übersicht“) für beide Termine.

**Zahlen:**
- 2 × 50 Meldungen, 0 ohne Ergebnis.
- Zeitplan: 0 Überschneidungen, alle Prüfungsblöcke eingeplant.
- Speichern: kein Fehler, kein Meldungsfenster. Die Statuszeile nennt nach der neuen PO die mit disqualifizierten
  Starts: „4 Teilnehmer gespeichert. Auch disqualifiziert (gleicher Hund): Nr. 111 … (Flächensuche), Nr. 101 …
  (Flächensuche), Nr. 103 … (Flächensuche).“ Nach der alten PO steht dort nur „4 Teilnehmer gespeichert.“
- Alle PDFs wurden ohne Fehler erzeugt.

**Isolation:** Benutzerprofil, Termine-Ordner, Bilder-Ordner und Einstellungen zeigten in einen eigenen
Temp-Ordner (`%TEMP%\shs_funktionstest_pruefungsleitung`). Das Skript bricht ab, wenn einer der Pfade dort nicht
liegt. Dabei fiel B1 auf.

## Ergebnisse gegen die PO

Sollwerte sind von Hand aus der jeweiligen PO hergeleitet und nicht mit `shs_core` gerechnet.

### Neue PO (09.01.2027)

| Prüfung | Soll (Plätze) | Ist |
|---|---|---|
| Fläche LK 1 | 90/S55, 90/S55 → 1, 1; 90/S50 → 3; 80/S50 → 4; 80/S45 → 5 (15.3) | gleich |
| Trümmer LK 2 | 98/S58 zweimal → 1, 1 (gespeicherter Stechen-Sieger wirkungslos) | gleich |
| Trümmer LK 3 | 92/S60 → 1; 92/S55 → 2 | gleich |
| Behältnisse LK 3 | 95 dreimal, gleiche Suche → 1, 1, 1; 88 → 4 | gleich |
| DK LK 2 | 270/S170 → 1; 270/S165 → 2; 210 → 3 (B); 100+100+69 → nB | gleich |
| DK LK 3 | 286 V → 1; 285 SG → 2; 280, 280 (S169) → 3, 3; 270 → 5 | gleich |
| ED-Grenzen | 96 V, 95 SG, 90 SG, 89 G, 80 G, 79 B, 70 B, 69 nB (15.4.3) | gleich |
| DK-Grenzen | 286 V, 285 SG, 270 SG, 269 G, 240 G, 239 B, 210 B (15.4.4) | gleich |
| Abbruch (14.1–14.4) | Teilbewertung mit Punkten, Einträge: Ungehorsam, Krankheit des Hundes (Verletzung Hund und Krankheit), Fehlverhalten, ohne Grund mit Punkten (75) | gleich; Verletzung HF ergibt „…Krankheit des Hundeführers“, so entschieden (siehe Bekannt) |
| DK-Abbruch | Verletzung Hund 90 + 80 + 20 = 190; Ungehorsam 90 + 80 + 40 = 210 | gleich |
| DQ-Texte (13.1, 13.2) | Sozialverträglichkeit, unsportliches Verhalten des Hundeführers, „Disqualifiziert“ ohne Grund | gleich |
| DQ-Weitergabe (13) | Kira (Chip, Fläche 90 → DQ), Mika (ohne Chip, Abbruch mit Punkten → DQ), Rex (DK-DQ → Fläche LK 3 96 → DQ, danach rückt 70 B auf Platz 1) | gleich; die Statuszeile der Ergebniserfassung nennt die drei mit disqualifizierten Starts |
| Verleitungen auf dem Bogen (12.1–12.3, PO6) | LK 1 keine; LK 2/3 Wortlaut je Disziplin; Behältnisstrecke im PDF gekürzt wie entschieden | gleich; am 31.12.2026 noch die bisherigen Vorlagen (mit Futterverleitungen in LK 3) |
| Behältnis-Bedarf LK 3 mit separaten Behältnissen | 9 leere + 10 mit Gegenstand + 3 × 10 materialähnliche = 49 | 49 (alte PO: 1 × 10, 29) |
| PO2-Hinweis (6.1) | nur Rex (Mischung ED + DK) | gleich |
| Hinweise in Auswertung und Ergebnisliste | jeder geteilte Platz und jede Entscheidung über die Suche genannt | gleich, in Auswertung und PDF übereinstimmend |
| Stechen-Knopf | ausgeblendet | ausgeblendet |

### Alte PO (12.12.2026)

| Prüfung | Soll | Ist |
|---|---|---|
| Fläche LK 1 | drei mit 90 → 1 (Stechen offen), 80, 80 → 4, 4 | gleich, Hinweis „Stechen nötig“ |
| Trümmer LK 2 / Behältnisse LK 3 | Sieger 1 (nach Stechen), übrige 2; dahinter 4 | gleich |
| DK LK 2 | Sieger 270/S165 → 1 (nach Stechen), 270/S170 → 2 | gleich (die Suche zählt nach alter PO nicht) |
| Trümmer LK 3 | 92, 92 → 1, 1 (Stechen offen) | gleich |
| Abbruch-Texte (II.3.4, II.3.5) | Ungehorsams des Hundes; Verletzung des Hundes; Krankheit; Verletzung des Hundeführers | gleich |
| Abbruch ohne Grund | gesperrt, „–“ (Altdaten-Regel) | gleich |
| DQ-Text Fehlverhalten HF | „…unsportlichen Verhaltens“ ohne Zusatz | gleich |
| DQ-Weitergabe | keine (R5: ein Team, eine Prüfung) | keine; der Hinweis nennt Rex, Kira, Bolt, Mika |
| Ungehorsam mit eingetragenen Punkten der laufenden Disziplin | Punkte der laufenden Disziplin aberkannt (II.3.4) | gezählt, siehe H1 |

### Stichtag

Derselbe Datenbestand liefert am 31.12.2026 Stechen-Vermerke, die alten Texte und „Abbruch“ ohne Grund mit 0
Punkten. Am 01.01.2027 entscheidet die Suche, es gelten die neuen Texte, und derselbe Abbruch zählt 75 Punkte.
Alle 22 Unterschiede liegen genau zwischen den beiden Tagen. Ein Stechen-Sieger, der in einem Termin der neuen PO
gespeichert ist, wirkt nicht und greift wieder, wenn das Datum auf 2026 gelegt wird. Weitergegebene DQ bleiben bei
der Verlegung bestehen, wie entschieden.

### Ausdrucke

- **Ergebnisliste:** Plätze, Startnummern, Punkte und Texte wie in der Auswertung. Nach neuer PO stehen die Sätze
  „Gleichstand auf Platz N …“ und „Bei gleicher Punktzahl entschied die Suchleistung …“ unter der jeweiligen
  Prüfung.
- **Leistungsurkunden-Etiketten:**
  - DQ: alle Disziplinen „-“, Gesamt „DISQ“.
  - Abbruch: Teilpunkte je Disziplin, Gesamt „ABBR“, ohne Summe und ohne Eintragstext (bekannt, siehe unten).
  - nB: „Gesamt: 269 nB“.
- **Bewertungsbögen:**
  - Abbruch: „N Punkte – <Eintrag> (ABBR)“; im DK GESAMT mit Summe und Eintrag.
  - DQ: die vor der DQ eingetragenen Disziplinpunkte bleiben stehen, GESAMT zeigt den DQ-Eintrag (bekannt, siehe
    unten).
  - Neue PO: Verleitungen je LK in der Fassung der Entscheidung PO6.
- **Statistik:** DISQ- und ABBR-Zeilen passen zu den Ranglisten beider Termine.

## Befunde nach Schwere

### B1 (mittel, außerhalb der Wertung): Die Umlenkung der Einstellungen in den Tests wirkt nicht

- **Stelle:** `conftest.py`, Zeilen mit `QSettings.setDefaultFormat(QSettings.IniFormat)` und
  `QSettings.setPath(...)`. Das Programm öffnet seine Einstellungen überall mit `QSettings(_SETTINGS_ORG,
  _SETTINGS_APP)`, z. B. `desktop_darstellung.py`.
- **Belegt (Messung):** Der Konstruktor `QSettings(Organisation, Anwendung)` nutzt trotz `setDefaultFormat` das
  native Format, also die Registry. Mit der echten `conftest.py` aus dem Repo-Ordner, ohne zu schreiben:
  ```
  python -B -c "import conftest, desktop_darstellung as d; from PySide6.QtCore import QSettings; s=QSettings(d._SETTINGS_ORG, d._SETTINGS_APP); print(s.fileName(), s.format())"
  ```
  Ergebnis: `\HKEY_CURRENT_USER\Software\SHS-Pruefungsprogramm\Desktop Format.NativeFormat`.
- **Nachstellung in klein** (Anaconda-Python, PySide6):
  ```
  from PySide6.QtCore import QSettings
  QSettings.setDefaultFormat(QSettings.IniFormat)
  QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, r"C:\tmpx")
  print(QSettings("x", "y").fileName(), QSettings("x", "y").format())
  ```
  - Erwartet: `C:/tmpx/x/y.ini IniFormat`.
  - Tatsächlich: `\HKEY_CURRENT_USER\Software\x\y Format.NativeFormat`.
  - Mit `QSettings(QSettings.IniFormat, QSettings.UserScope, "x", "y")` landet es wie gewünscht in `C:/tmpx/x/y.ini`.
- **Belegt (Zustand am Rechner, nur gelesen):** Unter `HKCU\Software\SHS-Pruefungsprogramm\Desktop` stehen genau
  die beiden Werte, die `conftest.py` vor jedem GUI-Test setzt: `export/ohne_nachfrage = false` und
  `teilnehmer/sicherung_vor_loeschen = false`. Sonst steht dort nichts, auch keine Schriftgröße und kein Design.
- **Schluss (nicht einzeln belegt):** Diese Werte stammen von GUI-Testläufen. Welcher Lauf sie geschrieben hat,
  lässt sich nicht sagen; am 16.12.2026 liefen auch in anderen Sessions GUI-Tests (siehe `admin.md` in diesem
  Ordner, Abschnitt „Registry-Rückstände durch GUI-Tests“). Mein eigener Lauf hat nichts in die Registry
  geschrieben: Das Skript ersetzt `QSettings` vor dem Import und prüft den Pfad.
- Eingeführt wurde die Umlenkung mit Commit `d98a041` (`git log -S setDefaultFormat -- conftest.py`).
- **Folge:**
  - Jeder lokale GUI-Testlauf löscht mit `einstellungen.clear()` die echten Einstellungen des installierten
    Programms für diesen Windows-Benutzer: Design, Schriftgröße, Sortierungen.
  - Er schaltet „Sicherung vor dem Löschen“ und „ohne Nachfrage speichern“ aus. Die Schalter sind ab Werk an. Auf
    diesem Rechner ist die Sicherung vor dem Löschen damit derzeit aus.
  - Parallel laufende GUI-Tests teilen sich außerdem denselben Registry-Schlüssel.
- **Abgleich:** Weder in `OFFEN.md` noch in `entscheidungen/`, `Fortschritt.md`, `historie/` oder
  `_unveroeffentlicht/` erwähnt. Neu ist nur der Hinweis in `admin.md` dieses Funktionstests, der auf meine
  Übergabenotiz zurückgeht.
- **Nicht geändert.** Ein möglicher Weg wäre, in `conftest.py` den Ini-Weg zu erzwingen, z. B. über eine
  Unterklasse wie in meinem Skript. Dazu müsste jemand die Einstellungen in der Registry prüfen bzw.
  wiederherstellen.

## Hinweise (niedrig) und Bekanntes

- **H1 Ungehorsam nach alter PO, Punkte der laufenden Disziplin.**
  - Entschieden ist (R7, Marco 01.11.2026; Handbuch Kapitel Ergebniserfassung): Die abgebrochene Disziplin bleibt
    leer, und die Prüfungsleitung lässt sie leer.
  - Das Programm prüft das nicht. Trägt man die Punkte vom Bogen trotzdem ein, zählen sie in Auswertung, Liste,
    Bogen und Etikett mit.
  - Nachstellung: ED Behältnisse LK 1, Ungehorsam, 40 + 20 eingetragen → „60 Punkte – Abbruch wegen Ungehorsams
    des Hundes“. DK mit 40 Punkten in der dritten Disziplin → 210 statt 170.
  - Nach II.3.4 wären die Punkte der laufenden Disziplin aberkannt. Für eine Prüfungsleitung, die Bögen abschreibt,
    wäre ein Hinweis beim Speichern hilfreich.
  - Betrifft nur Prüfungen bis 31.12.2026, also nur noch zwei Wochen. Daher niedrig; nur zur Entscheidung, ob
    etwas geschehen soll.
- **H2 Kurze Tätowiernummer und abweichender Rufname.**
  - Meldungen mit „T-1234“, Rufname einmal „Nala“, einmal „Nala vom Moor“: Keine DQ-Weitergabe und kein Hinweis
    (PO 13 verlangt die Aberkennung aller Starts).
  - Das ist die Entscheidung vom 16.12.2026: Erst ab 8 Ziffern zählt die Kennzeichnung, sonst Hundeführer +
    Rufname. Ein vertippter Name trennt.
  - Zur Einordnung: Die PO 13 gilt dann nur, wenn die Prüfungsleitung selbst aufpasst.
- **Bekannt, so entschieden (nicht erneut gemeldet):**
  - Eintrag „Abbruch wegen Krankheit des Hundeführers“ bei Verletzung HF. Die PO 14.2 nennt nur den Hund;
    Marco 15.12.2026.
  - Etikett „Gesamt: ABBR“ ohne Summe und Eintrag (`Fortschritt.md` 15.12.2026; historie 2026-11, R7).
  - DQ-Bogen zeigt die vorher eingetragenen Disziplinpunkte (historie 2026-09, M3).
  - Keine DQ-Weitergabe nach alter PO (R5).
  - Abbruch ist nie bestanden und hat keinen Platz (R7).
  - „von N“ zählt DQ und Abbruch mit.
  - Anzeige-Bänder V 40–39 / SG 38–36 auf dem PDF-Bogen (C8).
  - R8 (dritte Fehlanzeige) von Hand.
  - Code „Fehlverhalten“ in einem Termin von 2026 bekommt den neuen Text, für nachträglich verlegte Termine. Im
    Test wurde er über `status_setzen` gesetzt, nicht über die Auswahlliste.

## Hypothesen (nicht belegt)

- Die Ränge werden je Prüfung gebildet (z. B. Trümmer LK 2 getrennt von Fläche LK 2). Die PO 15.3 bezieht den
  Sieg auf die Leistungsklasse des Teams. Ich lese das für Einzeldisziplinen als je Disziplin und LK, wie im
  Programm. Eine andere Lesart (alle ED einer LK zusammen) halte ich für unwahrscheinlich, habe sie aber nicht
  geklärt.
- Die neue PO 13 bezieht die Aberkennung auf den ganzen Prüfungstag. Bei zweitägigen Veranstaltungen mit zwei
  Terminen würde die Weitergabe nicht über den Termin hinaus greifen. Das ist bekannt (ein Termin, ein Datum) und
  nicht getestet.

## Nicht getestet

- Teilnehmer-, Veranstaltungs- und „Stechen-Sieger festlegen…“-Dialog über echte Klicks. Angelegt bzw. gesetzt
  wurde über die Datenschicht bzw. die Funktionen hinter den Knöpfen.
- Auswahllisten der Ergebniserfassung über Klicks; welche Gründe die Liste je Datum anbietet.
- Web-Oberfläche, Online-Bogen, Abgleich Desktop/Web.
- Formular-Import, Anmeldeformular, Freitag- und Ummeldungs-Hinweis (andere Personas).
- Seitenaufteilung und Optik der PDFs. Geprüft wurde nur der Text.
- Die Export-Knöpfe (Reiter „Ausdrucke/Export“, „Rangliste drucken (PDF)…“, „Bewertungsbogen (PDF)…“) samt
  Dateidialog und Ablageort. Die PDFs kamen direkt aus `pdf_export`.
- Inhalt der „Übersicht Prüfungsleitung“ (nur erzeugt) und die Anzeige im Reiter „Übersicht“. Geprüft wurde dort
  nur die Datenfunktion des Behältnis-Bedarfs.
- Echte PostgreSQL-Datenbank.

## Nachstellung

Die Skripte und Ergebnisse liegen außerhalb des Repos:

- Arbeitsordner: `%TEMP%\shs_funktionstest_pruefungsleitung\` (`lauf.py`, `pruefung2.py`, `zeit.py`,
  `ergebnis.json`, `pruefung2.json`, PDFs).
- Sicherungskopie von Skripten und JSON im Notizordner der Session-Gruppe (Unterordner
  `funktionstest-pruefungsleitung`).

Aufruf: erst `C:\Users\mbruv\anaconda3\python.exe -X utf8 lauf.py`, dann `pruefung2.py`, zusammen etwa
2 Minuten. `lauf.py` lenkt Benutzerprofil und Einstellungen um und prüft das vor dem Start.
