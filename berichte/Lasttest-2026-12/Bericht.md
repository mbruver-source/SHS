# Lasttest der Desktopversion mit 200, 500 und 1000 Meldungen (16.12.2026)

Gemessen wurde der Arbeitsstand von Commit `7f68648` (neue PO ab 01.01.2027). Vorbild ist der Lasttest vom
16.10.2026 (`historie/2026-10.md`, Abschnitt „Lasttest mit 200 / 500 / 1000 Teilnehmern (16.10.2026)“) mit der
Nachmessung O10 vom 19.10.2026. Ziele von Marco (18.10.2026): Ansichtswechsel unter 0,3 s, Reiterwechsel mit
Neuaufbau und Sortieren unter 0,5 s.

## Kurzfassung

- Diese Teile wachsen linear und bleiben bei 1000 Meldungen unter 0,1 s: Datenbank, Auswertung, Startnummern,
  Behältnis-Bedarf, Überschneidungsprüfung und Datensicherung.
- Die PDFs verhalten sich wie im Oktober. Das Sammel-PDF der Bögen braucht bei 1000 Meldungen 13,6 s.
- Das automatische Verteilen hinterlässt mit 1, 3 und 5 Richtern keine Überschneidung. Bei 1000 Meldungen dauert es
  1,3–1,5 s.
- Es gab keinen Absturz, keinen Dialog und kein Speicherwachstum.
- Die neue Abschlussmeldung nach einem Import wächst quadratisch: bei 1000 importierten Meldungen 2,2 s zusätzlich
  (L1).
- Jede neu gesetzte Disqualifikation durchsucht alle Meldungen, das sind 0,075 s je DQ bei 1000 (L2).
- Ziele: Bei 500 Meldungen werden Reiterwechsel mit Neuaufbau und Sortieren eingehalten. Bei 1000 Meldungen mit den
  neuen PO-Daten werden sie verfehlt (0,79 bzw. 0,62 s im schnellen Messfenster).
- Der Ansichtswechsel ist gegenüber Oktober um etwa die Hälfte langsamer und verfehlt das Ziel schon mit den
  O10-Daten. Der Rückgang entstand zwischen dem 19.10. und 1.0.62 (14.11.), nicht durch die PO-Umsetzung (L3).
- Die Messwerte hängen stark vom Zeitpunkt ab: Derselbe Stand misst im Abstand von zehn Minuten um bis zu Faktor
  1,5 verschieden. Vergleiche stehen deshalb immer neben einer Referenz aus demselben Zeitfenster.

## 1. Methode

- **Stand:** `git archive 7f68648` in den Scratchpad entpackt. So bleibt der Stand gleich, auch wenn parallele
  Sitzungen das Repo ändern.
  - Zum Vergleich wurden genauso `9496c24` (Stand der O10-Messung vom 19.10.2026), `v1.0.62`, `v1.0.63` und
    `v1.0.65` entpackt.
  - Diese Stände wurden mit ihrer eigenen Fassung von `tools/lasttest_ergebniserfassung.py` gemessen
    („O10-Werkzeug“, 999 Teilnehmer, O10-Daten).
- **Umgebung:** Laptop mit Intel i5-13420H (4 Leistungs- und 4 Effizienzkerne, 12 Threads), 16 GB RAM (3 GB frei),
  Windows 11, Anaconda-Python 3.14. Qt lief offscreen mit dem echten Hauptfenster (1600 × 900).
  - Nach jedem Schritt wurde `sendPostedEvents(DeferredDelete)` und `processEvents()` aufgerufen (siehe Memory-Notiz
    zu Qt-Messungen ohne Eventloop).
- **Schutz:** `QSettings(org, app)` wurde wie in `conftest.py` auf eine Ini-Datei im Scratchpad umgelenkt.
  Benutzerprofil (Termine-Ordner) und `tempfile` lagen ebenfalls im Scratchpad.
  - `QMessageBox`, `QFileDialog` und `exec()` waren abgefangen. In allen Läufen wurde kein Dialog ausgelöst, die
    Liste `dialoge` in jeder Ergebnisdatei ist leer.
  - Es wurde keine einzige Einstellung geschrieben; der umgelenkte Einstellungsordner entstand nie.
  - Ins Repo wurde außer diesem Bericht nichts geschrieben.
- **Störung und Zeitfenster:** Während der Messung liefen zwei bis drei UX-Test-Sitzungen. Die System-CPU lag bei
  30–50 %. Je Messung wurden Prozess-CPU-Zeit und System-CPU-Last mitgeschrieben.
  - Die Oberflächenschritte sind reine Rechenzeit (CPU-Zeit gleich Wandzeit). Trotzdem schwankt ihre Dauer je nach
    Zeitpunkt um bis zu Faktor 1,5. Der Oktoberstand maß um 11:27 0,64 / 0,50 / 0,39 / 0,46 s (Termin öffnen /
    Neuaufbau / Sortieren / Ansichtswechsel), um 11:09 und 11:38 1,00 / 0,70 / 0,56 / 0,67 s.
  - Wahrscheinliche Ursache sind Takt und Energiezustand bei Last durch die anderen Sitzungen (Hypothese).
  - Läuft der Prozess erzwungen auf den Effizienzkernen, dauert alles rund doppelt so lange.
  - Die feste Bindung an die Leistungskerne hat in Reihe 3 gegenüber ungebundenen Läufen im selben Fenster keinen
    messbaren Vorteil gezeigt.
  - Maßgeblich ist deshalb der Vergleich mit einem Referenzlauf aus demselben Zeitfenster (Abschnitt 2.3).
  - Schritte mit einem Commit je Datensatz (Anlegen, CSV, Ergebnisse über die Datenbank, Web-Sync) warten zusätzlich
    auf die Platte. In Reihe 2 streuten sie bis Faktor 2,5. Dafür gelten die Werte der Nachmessung.
- **Reihen:**
  - Reihe 1 lief ohne Bindung und ist verworfen.
  - Reihe 2 (11:09–11:18) lief gebunden an die Leistungskerne für alle Größen, mit Referenz davor und danach.
    Langsames Fenster.
  - Reihe 3 (11:27–11:39) war die Nachmessung bei 1000 Meldungen: abwechselnd ungebunden und gebunden, mit und ohne
    Zwischenspeicher-Versuch (L1, L2), die Stände 1.0.62 und 1.0.63, die Kernschritte bei 1000 und vier
    Referenzläufe. Beginn im schnellen Fenster, Ende im langsamen.
- **Wiederholung:** Median aus 3 Läufen, jeder Lauf auf einer frischen Kopie des Termins. Oberfläche und Kern
  liefen in getrennten Prozessen je Größe.
- **Daten (erfunden, Termin 06.03.2027, neue PO geprüft mit `neue_po_gilt_fuer_veranstaltung`):**
  - N zählt die Meldungen, also die Zeilen der Teilnehmerliste, wie im Oktober. Die zweite Einzeldisziplin eines
    Hundes zählt mit. Alle 12 Angebote sind gemischt.
  - Chip mit 15 Ziffern, jeder 15. Hund mit Tätowiernummer, jeder 9. ohne Kennzeichnung.
  - 5 Leistungsrichter, Startnummernbereiche automatisch.

  | Merkmal | 200 | 500 | 1000 |
  |---|---|---|---|
  | Hunde / Hundeführer | 181 / 164 | 452 / 411 | 904 / 819 |
  | Hunde in zwei Einzeldisziplinen | 18 | 45 | 91 |
  | Hundeführer mit zwei Hunden | 15 | 37 | 76 |
  | Meldungen mit Verstoß (3 Hunde je HF, DK + ED) | 9 | 19 | 42 |
  | Ergebniswerte (rund 60 % der Meldungen) | 180 | 419 | 844 |
  | DQ gesetzt / übertragen | 7 / 7 | 19 / 19 | 35 / 35 |
  | Abbrüche mit Teilbewertung (DK, 2 von 3 Disziplinen) | 4 | 7 | 14 |
  | Gleichstand-Gruppen (gleiche Punkte / zusätzlich gleiche Suchpunkte) | 49 / 43 | 118 / 116 | 228 / 237 |
  | Warnhinweis unter der Teilnehmerliste (Zeichen) | 398 | 530 | 783 |

  - Kontrolle bei 1000: Alle 14 Abbrüche sind mit Teilbewertung gewertet (z. B. „ABBR“, 110 Punkte). Alle 70
    disqualifizierten Starts (35 gesetzt, 35 übertragen) stehen mit „DISQ“ in der Auswertung.
  - Bei 1000 Meldungen passen nur 999 Startnummern; eine Meldung blieb ohne Nummer (L5).
- **Skripte** (nur im Scratchpad, nicht im Repo): `daten.py` erzeugt die Daten, `mess_kern.py` misst die Schritte
  ohne Oberfläche, `mess_gui.py` die Schritte im Hauptfenster.
  - Profile: `prof_gui.py`, `prof_kern.py`, `prof_ansicht.py`.
  - Zusatzmessungen: `mess_importhinweis.py`, `mess_dq.py`, `memo.py` (Zwischenspeicher-Versuch).
  - Hilfsskripte: `kerne.py` (Kernbindung), `schutz.py` (Umlenkungen).
  - Rohwerte als JSON in `ergebnisse/`, Protokolle `reihe2.log` und `reihe3.log`.

## 2. Messwerte (Median aus 3 Läufen, Sekunden)

### 2.1 Ohne Oberfläche (Reihe 2; bei 1000 die plattenabhängigen Zeilen aus Reihe 3)

| Komponente | 200 | 500 | 1000 |
|---|---|---|---|
| Teilnehmer einzeln anlegen (gesamt; Commit je Teilnehmer) | 0,62 | 1,28 | 2,54 (CPU 1,67) |
| CSV-Import (ohne Abschlussmeldung) | 0,60 | 1,40 | 2,76 (CPU 1,73) |
| Abschlussmeldung nach CSV-Import aller N Meldungen (Hinweise zu Hunden) | 0,07–0,11 | 0,57–0,70 | 2,16–2,21 |
| Anmeldeformular-Import, 50 echte ausgefüllte PDFs (davon 5 mit zwei ED, 55 Meldungen) | 1,40 | 1,37 | 1,42 |
| Abschlussmeldung nach dem Formular-Import (55 neue in N) | 0,18 | 0,41 | 0,81 |
| Startnummern vergeben | 0,012 | 0,023 | 0,051 |
| Ergebnisse eintragen, nur Datenbank (Commit je Wert, mit 35 DQ-Übertragungen, Abbrüchen) | 0,59 | 1,64 | 4,53 (CPU 3,56) |
| Warnungen Mehrfachmeldungen (`hunde_hinweis` + `_hunde_verstoesse`) | 0,015 | 0,037 | 0,075 |
| Auswertung berechnen | 0,008 | 0,019 | 0,038 |
| Behältnis-Bedarf berechnen (`berechne_behaeltnis_bedarf`) | 0,005 | 0,012 | 0,024 |
| Ergebnisliste-PDF | 0,12 | 0,26 | 0,50 |
| Ergebnis-Etiketten-PDF | 0,36 | 0,88 | 1,66 |
| Statistik-PDF | 0,05 | 0,07 | 0,10 |
| Alle Bewertungsbögen als ein PDF (0,8 / 1,9 / 3,8 MB) | 3,11 | 6,94 | 13,59 |
| Behältnis-Etiketten-PDF | 0,03 | 0,07 | 0,12 |
| Automatisch verteilen, 1 / 3 / 5 Richter | 0,05 / 0,08 / 0,23 | 0,12 / 0,66 / 0,55 | 0,26 / 1,11 / 1,32 |
| Überschneidungsprüfung (je Richterzahl gleich) | 0,01 | 0,02 | 0,05 |
| Überschneidungen nach dem Verteilen (1 / 3 / 5 Richter) | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| Zeitplan-PDF (5 Richter) | 0,28 | 0,72 | 1,43 |
| Datensicherung anlegen (AES, Passwort) | 0,03 | 0,05 | 0,08 |
| Datensicherung wiederherstellen (mit Inhaltsprüfung) | 0,014 | 0,017 | 0,021 |
| Web-Sync Export, nur Kernlogik SQLite→SQLite ohne Netz | 1,04 | 2,37 | 4,86 (CPU 3,36) |
| Web-Sync Rückholen (Ergebnisse nach Startnummer) | 0,32 | 0,76 | 1,52 (CPU 1,05) |

- **Gestörte Werte:** Reihe 2 maß bei 1000 Meldungen für Anlegen 4,16 s, CSV 3,03 s, Ergebnisse 5,08 s, Web-Sync
  13,09 s und Rückholen 3,90 s. Das ist bei gleicher CPU-Zeit Plattenwartezeit; diese Werte sind verworfen.
- Die Termindatei ist 98 / 168 / 274 KB groß, die Sicherung 13 / 23 / 37 KB.
- Ein Zeitplan mit 1000 Starts zu 10 Minuten reicht bei 5 Richtern über drei Tage. Das ist erwartbar.
- Die Web-Synchronisierung ist ohne Server nur als Kernlogik messbar:
  - Export ist `db_sync.kopiere_termin_daten` in eine leere SQLite-Datei.
  - Rückholen ist `importiere_ergebnisse_nach_startnummer`, nachdem im Ziel die offenen Ergebnisse eingetragen
    wurden (80 / 200 / 400 aktualisiert).
  - Netz und PostgreSQL sind nicht enthalten.

### 2.2 Mit dem Hauptfenster

Reihe 2 (langsames Fenster, gebunden) für alle Größen. Daneben Reihe 3 für 1000, Lauf ungebunden um 11:28 im
schnellen Fenster.

| Komponente | 200 | 500 | 1000 (R2) | 1000 (R3, schnell) | Ziel |
|---|---|---|---|---|---|
| Termin öffnen (Hauptfenster) | 0,37 | 0,71 | 1,18 | 1,03 | |
| Erster Wechsel Teilnehmer / Ergebniserfassung / Auswertung | 0,10 / 0,08 / 0,07 | 0,25 / 0,18 / 0,18 | 0,43 / 0,31 / 0,30 | | |
| Übrige Reiter (Formular-Import, Zeitplan, Übersicht, Abrechnung, Verwaltung, Export, Datensicherung) | ≤ 0,06 | ≤ 0,11 | ≤ 0,20 | | |
| Teilnehmerliste aufbauen (mit Warnungen zu Mehrfachmeldungen) | 0,09 | 0,19 | 0,40 | 0,32 | |
| Ergebnisse eintippen (alle offenen Werte: 102 / 281 / 559) | 0,05 | 0,12 | 0,24 | | |
| „Alle speichern“, alle offenen Werte | 0,37 | 0,13 | 0,29 | | |
| 50 Änderungen + „Alle speichern“, ohne DQ | 0,24 | 0,16 | 0,30 | | |
| 50 Änderungen + 5 neue DQ mit Übertragung + „Alle speichern“ | 0,34 | 0,35 | 0,63 | 0,55 | |
| 50 Änderungen, anderer Speicherweg erzwungen (200: Sammeltransaktion; 500/1000: Commit je Ergebnis) | 0,10 | 0,29 | 0,42 | | |
| Alle Werte geändert (262 / 662 / 1340) + „Alle speichern“, Standardweg | 0,80 | 0,20 | 0,38 | | |
| Alle Werte geändert, anderer Speicherweg erzwungen | 0,11 | 1,79 | 3,81 | | |
| Sortieren (Spaltenklick Name) | 0,18 | 0,38 | 0,75 | 0,62 | < 0,5 |
| Reiterwechsel ohne Änderung (hin und zurück) | 0,14 | 0,29 | 0,57 | | |
| Reiterwechsel mit Neuaufbau (Ergebniserfassung) | 0,20 | 0,46 | 0,88 | 0,79 | < 0,5 |
| Ansichtswechsel (Design), Messung 1: auf dem Reiter Ergebniserfassung | 0,64 | 0,86 | 1,56 | 1,09 | < 0,3 |
| Ansichtswechsel (Design), Messung 2: auf dem Reiter Teilnehmer, zurückgeschaltet | 0,50 | 0,73 | 1,06 | 0,89 | < 0,3 |
| Auswertung aktualisieren | 0,06 | 0,13 | 0,26 | | |
| Übersicht aktualisieren (u. a. Behältnis-Bedarf) | 0,04 | 0,08 | 0,13 | | |
| Automatisch verteilen, 5 Richter, Oberfläche ohne Rückfrage | 0,36 | 0,72 | 1,54 | 1,33 | |
| Zeitplan-Reiter aktualisieren (mit Überschneidungsprüfung) | 0,09 | 0,16 | 0,29 | | |
| Zusätzlicher Arbeitsspeicher (erster Lauf, alle zehn Reiter geöffnet, Zeitplan verteilt) | 43 MB | 56 MB | 84 MB | | |

- **Ansichtswechsel:** Messung 1 wechselt von „Schiefer“ zu „Dunkel“, Messung 2 zurück. Wechsel zu bzw. von
  „Dunkel“ setzen zusätzlich den Qt-Stil um.
  - Der allererste Wechsel eines Prozesses enthält eine einmalige Vorbereitung (drei Stylesheet-Aufrufe). Daher
    kommen die Ausreißer im Maximum, der Median ist davon kaum betroffen.
- **Speicherwege:** Bis 200 Meldungen speichert „Alle speichern“ mit einem Commit je Ergebnis (0,80 s bei
  262 Werten), darüber in einer Transaktion (0,38 s bei 1340 Werten).
  - Erzwungen andersherum: Mit einer Transaktion bräuchten 200 Meldungen 0,11 s, mit Commits je Ergebnis bräuchten
    1000 Meldungen 3,81 s.
  - Die Schwelle aus dem Oktober (C23) wirkt wie gedacht.
- **DQ-Übertragung:** Die Hinweiszeile nennt jeweils die übertragenen Starts, z. B. „Auch disqualifiziert (gleicher
  Hund): Nr. 476 …“, also 5 von 5.

### 2.3 Referenz unter gleichen Bedingungen (O10-Werkzeug, 999 Teilnehmer, O10-Daten)

| Messung | 19.10.2026 (O10) | `9496c24`, schnelles Fenster (11:27/11:28) | `7f68648`, schnelles Fenster | `9496c24`, langsames Fenster (Mittel 11:09/11:17/11:38) | `7f68648`, langsames Fenster |
|---|---|---|---|---|---|
| Termin öffnen | 0,64 | 0,64–0,66 | 0,76–0,78 | 0,91–1,02 | 1,08–1,17 |
| Reiterwechsel mit Neuaufbau | 0,46 | 0,47–0,50 | 0,51 | 0,66–0,73 | 0,72–0,76 |
| Sortieren | 0,38 | 0,39 | 0,40–0,42 | 0,55–0,56 | 0,56–0,65 |
| 50 Ergebnisse + Alle speichern | 0,10 | 0,10–0,11 | 0,10–0,11 | 0,13–0,15 | 0,14–0,16 |
| Ansichtswechsel | 0,42 | 0,45–0,46 | 0,67–0,86 | 0,60–0,72 | 0,85–0,97 |
| Zusätzlicher Arbeitsspeicher | 54 MB | 51–52 MB | 59–60 MB | 52 MB | 59–60 MB |

- Im schnellen Fenster misst der Oktoberstand wie am 19.10.2026. Dort hält der Arbeitsstand mit den O10-Daten die
  Ziele für Neuaufbau (0,51 s, knapp) und Sortieren (0,41 s) ein.
- Termin öffnen ist um rund 15 % langsamer geworden, der Ansichtswechsel um 45–85 %.
- **Eingrenzung des Ansichtswechsels** (gleiches langsames Fenster, je zwei Läufe): 1.0.62 braucht 0,80–0,82 s,
  1.0.63 0,82–0,89 s, der Oktoberstand 0,60–0,66 s.
  - Der Rückgang entstand also zwischen dem 19.10. und 1.0.62 (14.11.). Das Erscheinungsbild „Schiefer und Signal“
    in 1.0.63 hat ihn nicht verursacht.
  - Hinweis: Das alte Werkzeug wechselt „Hell“ ↔ „Dunkel“, das ab 1.0.63 „Schiefer“ ↔ „Dunkel“. In beiden Fällen
    wird zwischen einem hellen und dem dunklen Design mit Stilwechsel umgeschaltet.

## 3. Vergleich mit dem Oktober

| Komponente (1000) | 16.10.2026 (1.0.48) | 19.10.2026 (O10) | heute (7f68648) | Bemerkung |
|---|---|---|---|---|
| Einzeln anlegen | 1,9 | – | 2,5 (CPU 1,7) | Commit je Teilnehmer, Plattenwartezeit |
| CSV-Import | 2,2 | – | 2,8 + 2,2 Abschlussmeldung | Abschlussmeldung neu, siehe L1 |
| Startnummern vergeben | 0,04 | – | 0,05 | |
| Ergebnisse eintragen, nur DB | 0,08 (1465 Werte) | – | 4,5 (844 Werte + 35 DQ) | nicht vergleichbar: heute mit Commit je Wert und DQ-Übertragung (rund 2,6 s, L2) |
| „Alle speichern“ | 3,6 → 0,59 | 0,10 (50 Werte) | 0,30 (50) / 0,38 (1340) | |
| Sortieren | 2,8 | 0,38 | 0,62–0,75 (O10-Daten 0,40) | mit PO-Daten über dem Ziel |
| Auswertung berechnen | 0,03 | – | 0,04 | |
| Ergebnisliste-PDF | 0,40 | – | 0,50 | |
| Etiketten-PDF | 1,4 | – | 1,7 | |
| Statistik-PDF | 0,08 | – | 0,10 | |
| Alle Bewertungsbögen als ein PDF | 12,5 (3,7 MB) | – | 13,6 (3,8 MB) | unverändert; Sammel-PDF bleibt nach Marcos Entscheidung 16.10. |
| Termin öffnen | 1,8 | 0,64 | 1,03–1,18 (O10-Daten 0,77) | +15 % gegenüber Referenz |
| Reiterwechsel Ergebniserfassung (Neuaufbau) | 4,8 | 0,46 | 0,79–0,88 (O10-Daten 0,51) | mit PO-Daten über dem Ziel |
| Übrige Reiter | < 0,2 | – | ≤ 0,2 (Teilnehmer 0,43) | |
| Ansichtswechsel | ~2,6 | 0,42 | 0,89–1,56 (O10-Daten 0,67–0,86) | C25 akzeptiert mit 0,42; siehe L3 |
| Arbeitsspeicher | 266 MB | 54 MB | 60 MB (O10-Daten) / 84 MB (PO-Daten, alle Reiter) | |

Kein Oktoberwert gibt es für die Schritte Anmeldeformular-Import, Behältnis-Bedarf und Behältnis-Etiketten,
Zeitplan-PDF, Verteilen, Überschneidungsprüfung, Datensicherung, Web-Sync und Warnungen zu Mehrfachmeldungen.

## 4. Engpässe mit Profiler-Beleg (1000 Meldungen)

Die Profile entstanden mit cProfile. Kleine Python-Aufrufe erscheinen darin um ein Mehrfaches teurer als ohne
Profiler. Ob ein Anteil wirklich zählt, zeigt erst die Wandzeit, hier der Zwischenspeicher-Versuch.

- **Zwischenspeicher-Versuch (`memo.py`, nur in der Messkopie):** Er speichert die Hundemerkmale (`chip_schluessel`,
  `hund_schluessel`, `_hund_merkmale`) je Feldinhalt zwischen. Ergebnisse, Hinweistexte und Markierungen blieben
  gleich.
  - Abschlussmeldung nach dem CSV-Import: 2,16 → 0,58 s bei 1000 und 0,70 → 0,18 s bei 500. Sie bleibt aber
    quadratisch.
  - 5 DQ mit Übertragung: 0,38 → 0,29 s.
  - Verteilen an der Oberfläche: 1,33 → 1,29 s bzw. 1,54 → 1,41 s (gebunden), also 3–9 %.
  - Teilnehmerliste, Termin öffnen, Sortieren, Neuaufbau und Ansichtswechsel: keine Änderung über die Streuung
    hinaus.
  - Die Hunde-Erkennung ist also nur in L1 und L2 ein echter Engpass. In der Teilnehmerliste kostet sie ohne
    Profiler 0,075 s (Zeile „Warnungen Mehrfachmeldungen“) von 0,32–0,40 s.
- **Abschlussmeldung nach dem Import (L1):**
  - `_hunde_hinweise_nach_import` ruft `gleicher_hund` paarweise neue × alte auf (51 984-mal bei 55 neuen in 1000)
    und `hund_schluessel` in der inneren Schleife neue × alle.
  - CSV-Import aller Meldungen in einen leeren Termin: 0,07 / 0,57 / 2,21 s für 200 / 500 / 1000. Je Verdopplung
    wird es etwa viermal so lang.
- **DQ-Übertragung (L2):**
  - `weitere_starts_des_hundes` ruft je neu gesetzter DQ zweimal `list_teilnehmer` und zweimal `hunde_gruppieren`
    über alle Meldungen auf (`gruppe_von`).
  - Ohne Profiler: 0,075 s je DQ bei 1000, 0,04 s bei 500, 0,01 s bei 200. Mit oder ohne weiteren Start des Hundes
    ist es gleich teuer, mit `weitergeben=False` sind es 0,002 s.
- **Ansichtswechsel (L3):** Im Vergleich Oktoberstand gegen Arbeitsstand mit O10-Daten unterscheiden sich vor allem
  zwei Teile, gemessen im langsamen Fenster:
  - Das Neuladen des Teilnehmer-Reiters steigt im Profil von rund 0,19 auf 0,39–0,41 s. Profilzeit, ohne Profiler
    kleiner.
  - `QApplication.setStyleSheet` steigt von 0,11–0,14 auf 0,18–0,22 s. Das ist C-Zeit, also ohne Aufblähung durch
    den Profiler.
  - Unverändert bleiben das Umfärben der Ergebniserfassung (0,26 s) und die Auswertung (0,12–0,15 s).
  - Welche Änderung zwischen 19.10. und 14.11. das ausgelöst hat, ist nicht weiter eingegrenzt.
- **Ergebniserfassung, Tabelle neu aufbauen (Sortieren und Neuaufbau):**
  - `_zeile_fuellen` je Zeile mit `_zeilenstatus_setzen`, `_punktezellen_fuellen` und `_info_item`, dazu
    `resizeColumnsToContents` (0,07–0,14 s, C-Zeit).
  - Mit den PO-Daten (mehr Zeilen mit Ergebnis, Status, DQ und Abbruch) ist der Aufbau rund 50 % teurer als mit den
    O10-Daten (0,79 gegen 0,51 s im selben Fenster). Gegenüber dem Oktoberstand mit denselben O10-Daten hat er sich
    nicht verändert.
- **Web-Sync Export (L6):** 1929 Commits bei 1000 Meldungen, denn `add_teilnehmer`, `eintragen_ergebnis` und
  `setze_ergebnis_status` committen jeweils selbst. Im Profil 3,1 von 4,7 s, ohne Störung 4,9 s Wand- bei 3,4 s
  CPU-Zeit.

## 5. Funde

Vor der Aufnahme geprüft:
- `OFFEN.md`, `entscheidungen/` (besonders C23, C25, C48, B22) und `Fortschritt.md` mit `git grep` nach Lasttest,
  Laufzeit, langsam, Messung, 999 und HOECHSTE_STARTNUMMER.
- `_unveroeffentlicht/` (Startnummer, 999).

Zu L1, L2, L5 und L6 gibt es dort keinen Eintrag. L3 berührt C25, L4 betrifft nur das Werkzeug.

### L1: Abschlussmeldung nach einem Import wächst quadratisch (belegt)

- **Befund:** `_hunde_hinweise_nach_import` (Funktionstest 16.12.2026, V2/V3) vergleicht jede neue Meldung paarweise
  mit allen alten bzw. allen Meldungen.
- **Wirkung:**
  - Ein CSV-Import von 1000 Meldungen braucht danach 2,2 s zusätzlich (Import selbst 2,8 s), bei 500 sind es
    0,6–0,7 s, bei 200 0,1 s.
  - 50 Formulare in einen Termin mit 1000 Meldungen: 0,8 s.
  - Für übliche Termine (unter 200 Meldungen) unkritisch.
- **Vorschlag:**
  - Die alten Meldungen einmal nach Chip-Schlüssel und Hund-Schlüssel indizieren (Wörterbuch auf Listen) und nur
    die Treffer mit `gleicher_hund` prüfen. Das ist linear, die Meldungstexte bleiben gleich.
  - Zusätzlich die Merkmale je Meldung einmal berechnen. Belegt: allein das senkt 2,2 s auf 0,6 s.

### L2: Jede neu gesetzte Disqualifikation durchsucht alle Meldungen (belegt)

- **Befund:** `setze_ergebnis_status` mit Weitergabe (PO3) ruft `weitere_starts_des_hundes` auf. Das liest je DQ
  alle Teilnehmer zweimal und gruppiert alle Hunde, auch wenn der Hund nur einen Start hat.
- **Wirkung:**
  - 0,075 s je neuer DQ bei 1000 Meldungen.
  - „Alle speichern“ mit 5 neuen DQ: 0,55–0,63 statt 0,30 s.
  - Im Web betrifft es nur die eine gespeicherte Zeile, dort ist es unkritisch.
  - Bei realistischen Terminen (wenige DQ, unter 200 Meldungen) ist es kaum spürbar.
- **Vorschlag:**
  - Kandidaten vorab per SQL einschränken, also gleiche Kennzeichnung oder gleicher Nachname, Vorname und
    Rufname, und nur diese mit `gleicher_hund` prüfen.
  - Oder in `alle_speichern` die Gruppen einmal je Speichervorgang bilden.
  - Ein reiner Zwischenspeicher der Merkmale bringt nur 25 % (belegt).

### L3: Ziele bei 1000 Meldungen verfehlt; Ansichtswechsel deutlich über C25 (belegt)

- **Neuaufbau und Sortieren:** Mit den PO-Daten liegen Neuaufbau bei 0,79–0,88 s und Sortieren bei 0,62–0,75 s
  (Ziel 0,5 s).
  - Mit den O10-Daten und bei 500 Meldungen werden die Ziele eingehalten (0,51 / 0,41 bzw. 0,46 / 0,38 s).
  - Der Mehraufwand kommt aus den Daten (Status, DQ, mehr Zeilen mit Ergebnis), nicht aus einer Codeänderung
    (Referenz unverändert).
- **Ansichtswechsel:** 0,67–0,86 s schon mit den O10-Daten, 0,89–1,56 s mit den PO-Daten.
  - C25 hat 0,42 s akzeptiert. Unter gleichen Bedingungen ist er gegenüber dem 19.10. um 45–85 % langsamer.
  - Entstanden ist das zwischen dem 19.10. und 1.0.62. Die PO-Umsetzung und 1.0.63 sind es nicht.
  - Im Profil auffällig: Neuladen des Teilnehmer-Reiters und `setStyleSheet`.
- **Vorschlag:**
  - C25 mit Marco neu bewerten.
  - Möglichkeiten: Den Teilnehmer-Reiter beim Ansichtswechsel nur umfärben statt neu laden, wie die
    Ergebniserfassung. Den Verursacher zwischen 9496c24 und 1.0.62 per Bisektion mit dem O10-Werkzeug eingrenzen.
  - Für Neuaufbau und Sortieren klären, ob das Ziel auch für 1000 Meldungen mit vielen Status gelten soll. Bis 500
    wird es eingehalten.

### L4: Werkzeug `tools/lasttest_ergebniserfassung.py` bricht mit seiner Vorgabe ab (belegt)

- **Befund:** Mit der Vorgabe von 1000 Teilnehmern bricht das Werkzeug ab: „Startnummer 1000 ist ungültig – erlaubt
  sind die Zahlen 1 bis 999“.
  - `add_teilnehmer` prüft seit dem 28.11.2026 auf höchstens 999, und das Werkzeug vergibt `startnummer=i + 1`.
  - Das Werkzeug lenkt `QSettings` nicht um. Geschrieben hat es in den Messläufen nichts (der umgelenkte Ordner blieb
    leer), gelesen wird aber aus der echten Registry.
  - Ohne Referenz aus demselben Zeitfenster sind seine Werte auf diesem Rechner nicht vergleichbar (Abschnitt 1).
- **Vorschlag:**
  - Vorgabe 999 oder Startnummern nur bis 999 vergeben.
  - `QSettings` wie in `conftest.py` umlenken.
  - Optional die CPU-Zeit je Schritt ausgeben und im Docstring empfehlen, immer einen Referenzstand im Wechsel
    mitzumessen.

### L5: Mehr als 999 Meldungen lassen sich nicht vollständig nummerieren (belegt, Grenzfall)

- **Befund:** Bei 1000 Meldungen bleibt eine ohne Startnummer. `bereiche_automatisch_berechnen` verweigert Bereiche
  über 999, und der Web-Sync überspringt die Meldung beim Rückholen („ohne Startnummer“: 1).
  - Das ist eine bewusste Programmgrenze (Startnummern 1–999 seit 1.0.46) und für reale Termine kaum relevant.
- **Vorschlag:** Entweder so lassen und im Handbuch als Grenze nennen, oder Marco fragen, ob Termine über 999
  Meldungen vorkommen können.

### L6: Web-Sync-Export committet je Datensatz (belegt lokal; Wirkung im Server Hypothese)

- **Befund:** `kopiere_termin_daten` legt jeden Teilnehmer, jedes Ergebnis und jeden Status mit eigenem Commit an.
  Bei 1000 Meldungen sind das 1929 Commits.
  - Lokal SQLite→SQLite dauert das 4,9 s (CPU 3,4 s), unter Plattenlast bis 13 s.
- **Hypothese:** Beim Veröffentlichen auf den Server (PostgreSQL) fallen ebenso viele Transaktionen an. Gemessen
  wurde das nicht, weil lokal kein Server lief.
- **Vorschlag:** Den Export in einer Transaktion ausführen (`commit=False` wie bei `eintragen_ergebnis`). Bei einem
  Fehler wäre dann nichts halb kopiert. Erst nach einer Messung mit PostgreSQL entscheiden.

## 6. Unauffällig (kein Fund)

- Startnummern, Auswertung, Behältnis-Bedarf, Überschneidungsprüfung, Datensicherung anlegen und wiederherstellen
  liegen bei 1000 Meldungen unter 0,1 s.
- „Alle speichern“ ist ab 201 Meldungen schnell (0,3–0,4 s). Unter 200 dauert es mit allen Werten 0,8 s. Die
  Schwelle aus C23 wirkt.
- Automatisch verteilen mit 1, 3 und 5 Richtern hinterließ bei allen Größen keine Überschneidung (passt zu C48).
  Bei 1000 dauert es 1,3–1,5 s an der Oberfläche.
- Das Sammel-PDF der Bewertungsbögen braucht 13,6 s bei 1000 wie im Oktober. Das ist bekannt und laut Marcos
  Entscheidung vom 16.10.2026 unverändert.
- Der Formular-Import braucht rund 28 ms je echtem PDF, unabhängig von der Terminsgröße.
- Abbrüche mit Teilbewertung, Disqualifikationen mit Übertragung und Gleichstände werden bei allen Größen richtig
  gewertet.
- Kein Speicherwachstum über die Läufe, kein Dialog, kein Absturz.

## 7. Belegt und Hypothese

- **Belegt durch Messung (Wandzeit), Profil und Gegenprobe mit Zwischenspeicher:**
  - L1, L2 und L4 sowie der lokale Teil von L6.
  - Die Zahlen und die zeitliche Eingrenzung (vor 1.0.62) in L3.
  - Dass die Hunde-Erkennung außerhalb von L1 und L2 kein nennenswerter Engpass ist.
- **Hypothesen:**
  - Die Wirkung von L6 auf dem Server.
  - Die genaue Ursache des Ansichtswechsel-Rückgangs zwischen 19.10. und 1.0.62. Hinweise darauf sind das Neuladen
    der Teilnehmerliste und das Stylesheet.
  - Dass die Schwankung der Messwerte von Takt und Energiezustand unter Last kommt.

## 8. Offen für die Hauptsitzung

- `Fortschritt.md` ist nicht geändert. Ein Eintrag zu diesem Lasttest fehlt noch.
- Die Funde L1 bis L6 sind Marco einzeln vorzulegen, bevor etwas umgesetzt wird.
