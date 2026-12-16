# UX-Test mit Personas – Desktop ohne Handbuch (Gruppe B), Arbeitsstand vom 16.12.2026

Dritter Desktop-UX-Test nach dem vom 03.11.2026 ([UX-Test-2026-11/Bericht.md](../UX-Test-2026-11/Bericht.md)) und
seinen Nachtests ([Nachtest.md](../UX-Test-2026-11/Nachtest.md), [Nachtest2.md](../UX-Test-2026-11/Nachtest2.md)).
Geprüft wurde der Arbeitsstand nach Commit 7f68648 mit der neuen Prüfungsordnung ab 01.01.2027
([PO_01012027.md](../../PO_01012027.md)). Der Versionsknopf zeigt noch „Version 1.0.65“, weil nicht gebumpt wurde.
Dieser Teilbericht deckt die drei Personas **ohne Handbuch** ab. Die Gruppe mit Handbuch, die Web-Personas und
der Lasttest laufen in eigenen Sitzungen und haben eigene Berichte in diesem Ordner bzw. in `berichte/Lasttest-2026-12/`.

Geprüft wurde wieder nicht, ob das Programm richtig rechnet, sondern **wie es sich bedienen lässt**. Alle Funde
sind **Beobachtungen und Vorschläge, keine Umsetzungen**. Jeder Punkt wird einzeln mit Marco besprochen.

## 1. Methode

| Persona | Kürzel | Beschreibung |
|---|---|---|
| Sabine, 45 | E-B | erfahren, Meldestelle, Excel-Profi, liest Meldungen kurz, aber ganz |
| Tobias, 41 | N-B | normal, Kassenwart, ungeduldig, bestätigt Meldungen mit Enter |
| Werner, 66 | L-B | Laie, selten am PC, gerät leicht in Panik, klickt im Zweifel „Nein“ |

- **Bedienung:** Die echte Desktop-App lief unsichtbar (Qt offscreen, 1920×1080, 96 dpi) aus dem Arbeitsstand,
  je Persona in einer eigenen Sandbox: eigener Benutzerordner, eigener TEMP-Ordner, Einstellungen als INI-Datei in
  der Sandbox statt in der Registry. Ein Steuerwerkzeug nur im Scratchpad (nicht im Repo) übersetzte Befehle in
  echte Klicks und Tasteneingaben. Es liefert die sichtbaren Beschriftungen, Felder, Tabellen und Meldungen als
  Text, auf Wunsch Bildschirmfotos, und schreibt alle erschienenen Fenster, Meldungen und Demo-Texte mit.
- **Unabhängige Personas:** Jede Persona war ein eigener Sub-Agent, nacheinander. Er bekam nur die
  Persona-Beschreibung, das Aufgabenblatt in der Sprache eines Vereinsmitglieds (ohne Menüpfade und ohne erwartete
  Meldungen), die Werkzeug-Anleitung und für Aufgabe 11 den Richterzettel. Handbuch, Quellcode, Projektnotizen und die
  Berichte vom November waren verboten; erlaubt waren für Aufgabe 0 die Website `docs/index.html` und im Programm die
  Hilfe. Die Testleitung hat den Szenario-Stoff vorbereitet (Termin-Daten, Mitgliederliste, vier
  Anmelde-PDFs, ein fünftes PDF für die Ummeldung) und die Funde danach gegen Mitschrift und Projektnotizen geprüft.
- **Tooltips:** Anders als in der ersten Fassung des Werkzeugs vom November zeigte die Textanzeige Tooltips nicht von
  selbst. Die Personas mussten sie wie mit der Maus einzeln abfragen (`tipp`). Damit ist der Test bei Tooltips fairer
  als im November, als das Werkzeug gar keine zeigte.
- **Szenario** (für alle gleich), angepasst an die neue PO; die Nummern weichen ab Aufgabe 10 vom November ab:
  - 0 Installation (gedanklich, nur Website); 1 Erststart, „Was ändert sich mit der neuen PO?“ und Demoprüfung mit
    **„Neue PO vorführen“** bis zum Ende;
  - 2 Termin **Samstag 06.03.2027**, drei Richter, Startnummern-Bereiche, mit absichtlichem Tippfehler „06.03.2026“;
    3 Anmeldeformular;
  - 4 zwei Telefonmeldungen: ein Hund in **zwei Einzeldisziplinen**, eine **verbotene Kombination** (Dreikampf plus
    Einzeldisziplin), Chip-Nr. „reiche ich nach“;
  - 5 Mitgliederliste (CSV, 20 Zeilen mit „Dreikampf“, „LK 2“, „Trümmer“, drei nicht angebotene Prüfungen, ein Hund in
    zwei ED, eine verbotene Kombination, **Platzhalter** „unbekannt“/„000“ in der Chip-Nr., **Hundeführerin mit zwei
    Hunden**);
  - 6 vier Anmelde-PDFs (zwei Kreuze ED, verbotene Kombination DK+ED, Chip und Täto angekreuzt, Chip-Nr. „folgt“);
  - 7 Startnummern, Tausch, Absage, Hinweise klären; 8 späte Nachmeldung;
  - 9 Zeitplan ab 9:00 mit **„Automatisch verteilen…“** und Mittagspause; 9b zusätzlicher **Freitagstermin 05.03.2027**
    mit Zeitplan ab 9:00;
  - 10 Neustart „am 02.03.2027“ und **Ummeldung** einer Hündin von LK 2 nach LK 1 samt neuem Anmelde-PDF
    (Import-Rat bei möglicher Ummeldung);
  - 11 Ergebnisse nach Richterzettel: **Disqualifikation mit Grund** samt Übertragung, nachmittags **Rücknahme**,
    **Abbruch „Fehlverhalten“** mit Teilbewertung, ein Gleichstand, den die Suche entscheidet, und ein **geteilter
    Platz**; 12 Rangliste; 13 PDFs; 14 Datensicherung, Schließen, Neustart; 15 freies Ausprobieren und Hilfe.
- **Simulierte Uhr:** Nur für die Ummeldefrist (Aufgaben 10–15) wurde das Datum auf 02.03. bzw. 06.03.2027 gesetzt,
  und zwar nur an der Stelle, an der der Teilnehmer-Dialog „heute“ für diese Frist abfragt. Alles andere lief mit dem
  echten Datum 16.12.2026, damit die Demo „Neue PO vorführen“ angeboten wird.
- **Grenzen:**
  - Das Datei-Fenster ist ein englischer Qt-Ersatz statt des Windows-Dialogs; die Mehrfachauswahl darin hat das
    Werkzeug erledigt (ob Werner Strg-Klick allein geschafft hätte, ist offen).
  - „PDF öffnen“/„Ordner zeigen“ öffnen nichts Sichtbares; PDFs wurden als Text geprüft.
  - Ein aufgeklapptes Menü und kleine Auswahllisten in Tabellen sind im Werkzeug eigene Fenster; zwei Personas hielten
    das zunächst für „öffnet nicht“, haben es aber nachgeprüft (kein Fund).
  - Der Richterzettel hatte unbeabsichtigt einen unmöglichen Wert (Anzeige **41**). Alle drei Personas haben ihn am
    roten Rahmen erkannt und nach angenommener Rückfrage 40 eingetragen; das ersetzt den Schreibfehler „65“ vom
    November.
  - Die Windows-Skalierung (125 %/150 %) wurde nicht getestet.
- **Abschottung geprüft:** Registry-Schlüssel `HKCU\Software\SHS-Pruefungsprogramm` und der echte Ordner
  `%USERPROFILE%\SHS-Pruefungsprogramm\Termine` vor und nach dem Test verglichen: unverändert. Die Einstellungen
  landeten als `Desktop.ini` in den Sandboxen. Im Repo entstanden nur dieser Bericht und die drei Protokolle.
- **Ablage:** dieser Bericht, die Protokolle der Personas in [personas/](personas/) (`E-B.md`, `N-B.md`, `L-B.md`).
  Bildschirmfotos und Mitschriften liegen nur lokal, weil sie den lokalen Benutzerpfad zeigen.

## 2. Ergebnis auf einen Blick

| | Installation | Erststart | Termin-Ablauf | **Gesamt** | Allein am Prüfungstag? | Gesamt Nov. (1. Test) | Gesamt zuletzt (Nachtest) |
|---|---|---|---|---|---|---|---|
| Sabine (E-B) | 2 | 2– | 2–3 | **2–3** | Eher ja | 2 | 1–2 (Nachtest 2) |
| Tobias (N-B) | 2 | 2–3 | 2–3 | **2–3** | Eher ja | 2 | 2, eher 1–2 (Nachtest 1) |
| Werner (L-B) | 2 | 2–3 | 3+ | **2–3** | Eher ja | 2– | 2+ (Nachtest 2) |

**Kurzfazit**

- **Keine Aufgabe gescheitert** (kein ✗), aber deutlich mehr „mit Mühe“ als im November. Fast alles davon betrifft
  die **Sonderfälle der neuen PO**: Ummeldung, Rücknahme einer Disqualifikation, Freitag, verbotene Kombination.
- Die Noten liegen eine halbe bis ganze Stufe unter den Nachtests. Das Szenario war schwerer als im November, denn es
  enthält sechs neue PO-Fälle. Die Grundabläufe (Termin, Importe, Startnummern, Zeitplan, Ergebnisse, Ausdrucke,
  Sicherung) liefen bei allen dreien wieder flüssig und ohne Datenverlust.
- Werner hat sich bei der **Installation** verbessert (2 statt 3 bzw. 3+): Die Website erklärt die Warnungen und
  bietet eine Kurzanleitung zum Ausdrucken.
- Die **Demo „Neue PO vorführen“** ist für alle drei die beste Erklärung der neuen PO. Die Lesezeit reichte auch
  Werner, damit ist X6 vom November erledigt.
- Dagegen beantwortet **„Hilfe → PO Stand“** die naheliegende Frage „Was ändert sich?“ nicht (D-B5).

**Aufgabe × Persona** (✓ geschafft · ~ mit Mühe · ✗ allein nicht geschafft)

| Nr | Aufgabe | E-B | N-B | L-B |
|---|---|---|---|---|
| 0 | Installation (gedanklich) | ✓ | ✓ | ✓ |
| 1 | Erststart, „Was ändert sich?“, Demo neue PO | ~ | ~ | ~ |
| 2 | Termin anlegen (mit Tippfehler) | ✓ | ✓ | ~ |
| 3 | Anmeldeformular | ✓ | ✓ | ✓ |
| 4 | Telefonmeldungen (2 ED, verbotene Kombination) | ~ | ~ | ~ |
| 5 | Mitgliederliste (CSV) | ✓ | ~ | ✓ |
| 6 | Anmelde-PDFs | ~ | ✓ | ✓ |
| 7 | Startnummern, Tausch, Absage, Hinweise | ✓ | ~ | ✓ |
| 8 | Späte Nachmeldung | ✓ | ✓ | ✓ |
| 9 | Zeitplan mit „Automatisch verteilen…“ | ✓ | ✓ | ✓ |
| 9b | Freitagstermin | ~ | ~ | ~ |
| 10 | Neustart, Ummeldung kurz vor der Prüfung | ~ | ~ | ~ |
| 11 | Ergebnisse (DQ, Rücknahme, Abbruch) | ~ | ~ | ~ |
| 12 | Rangliste, Gleichstand, geteilter Platz | ✓ | ✓ | ✓ |
| 13 | PDFs | ✓ | ✓ | ✓ |
| 14 | Datensicherung, Neustart | ✓ | ✓ | ~ |
| 15 | Freies Ausprobieren, Hilfe | ~ | ✓ | ✓ |

## 3. Funde (zusammengeführt, nach Schwere)

„Betroffen“ zählt die Personas, die den Punkt selbst erlebt haben. Jeder Fund ist gegen `OFFEN.md`, `entscheidungen/`,
`Fortschritt.md`, `historie/`, die Novemberberichte und die Notizen der Schwester-Sitzungen geprüft. „Bekannt“ heißt:
Die Entscheidung oder der Punkt steht dort schon; neu ist dann nur der genannte Teil. **Beobachtung** ist, was die
Personas gesehen haben (Bildschirmtext wörtlich aus der Mitschrift), **Vermutung** ist als solche gekennzeichnet.
Funde mit Sicherheitsbezug gab es keine.

### Erheblich

**D-B1 – Ummeldung über ein neues Anmeldeformular: Doppelmeldungen, sofort danach Startnummern dafür** · betroffen 3/3 · Aufgabe 10 · Schwere erheblich (E-B, L-B), mittel (N-B)
- **Beobachtung:** Nach dem Einlesen von `Meldung_Roth_neu.pdf` kommt „2 Teilnehmer importiert. Derselbe Hund war schon
  gemeldet – mögliche Ummeldung oder doppelte Meldung. Bei einer Ummeldung im Reiter „Teilnehmer“ erst die neu
  eingelesene Meldung löschen, dann die alte auf die neue Prüfung ändern: Flocke (Rita Roth): neu Trümmer LK 1, schon
  gemeldet in Trümmer LK 2 …“. Direkt danach fragt das Programm „2 Teilnehmer haben noch keine Startnummer. Jetzt
  „Fehlende Startnummern vergeben“?“ mit **„Ja“ vorausgewählt**. Es meint genau die zwei Meldungen, die man laut der
  Meldung davor löschen soll. Tobias hat mit Enter Nummern vergeben (41, 105), Werner sah danach „Flocke (Rita Roth,
  4 Meldungen)“. Die Löschrückfrage nennt nur „„Roth, Rita““ ohne Prüfung und Nummer (siehe D-B8). Beim Ändern der
  alten Meldung kommt zusätzlich „Ummeldung zu spät“ (D-B11), danach hat der Zeitplan Überschneidungen (D-B6).
- **Gut:** Beim Ändern der LK schlägt der Dialog sofort eine passende Nummer vor („Neue Startnummer 41 aus dem Bereich
  41–60 für „Trümmer LK 1“ (bisher 63).“), und die Frist-Rückfrage ist fachlich richtig.
- **Bekannt:** Der Wortlaut des Import-Rats ist bewusst so (Fortschritt.md 16.12.2026, „Import-Rat bei möglicher
  Ummeldung jetzt in der richtigen Reihenfolge“), ebenso die Vorgabe „Ja“ bei „Startnummern fehlen“ (Marco, Oktober
  2026, historie/2026-10.md „Marcos Entscheidung zu den Vorgaben“: „ändert nichts Vorhandenes“).
- **Neu:** Das Zusammenspiel. Nach einer erkannten Ummeldung vergibt die Vorgabe „Ja“ Nummern an Meldungen, die gleich
  wieder gelöscht werden sollen, und der Weg braucht vier Schritte (einlesen, löschen, ändern, neu verteilen).
- **Vorschläge der Personas:** Beim Import einen Knopf „Als Ummeldung übernehmen“ (ändert die alte Meldung, legt keine
  neue an); mindestens nach erkannten Ummeldungen keine Startnummern-Rückfrage oder Vorgabe „Nein“.

**D-B2 – Rücknahme einer Disqualifikation: der mit disqualifizierte zweite Start bleibt ohne Hinweis disqualifiziert** · betroffen 3/3 · Aufgabe 11 Teil B · Schwere erheblich (E-B, N-B), gering (L-B)
- **Beobachtung:** Beim Disqualifizieren meldet die Statuszeile „23 Teilnehmer gespeichert. Auch disqualifiziert
  (gleicher Hund): Nr. 121 Frank Fuchs (Flächensuche).“ Nach der Rücknahme in der Trümmer-Zeile steht nur „1 Teilnehmer
  gespeichert.“ (Werner sah gar keinen neuen Text), Nr. 121 bleibt „Sozialverträglichkeit … disqualifiziert“. Alle
  drei haben es nur durch Hinsehen bemerkt und den zweiten Start von Hand zurückgenommen. Dass man je Start zurücknimmt,
  steht nur in der Hilfe („Zurücknehmen lässt sich die Disqualifikation nur je Start.“).
- **Bekannt:** Die Rücknahme gilt bewusst je Start (Fortschritt.md 15.12.2026, Verifikation Punkt 2: „eine Rücknahme je
  Start hält“; [C47](../../entscheidungen/C47-po3-ruecknahme-und-neue-dq-im-selben-speichern.md)). Der Desktop nennt
  nach einer Rücknahme nur **zurückgezogene** Meldungen, die disqualifiziert bleiben („Weiter disqualifiziert
  (zurückgezogene Meldung desselben Hundes) …“); das Web nennt alle („Nach der Rücknahme bleiben weitere Starts desselben
  Hundes disqualifiziert …“).
- **Neu:** Am Desktop fehlt dieser Hinweis für die **teilnehmenden** Starts. Am Prüfungstag kann so eine
  zurückgenommene Disqualifikation in der zweiten Disziplin unbemerkt stehen bleiben.
- **Vorschlag:** Hinweis wie im Web in der Statuszeile („Weiter disqualifiziert: Nr. 121 … – dort ebenfalls
  zurücknehmen?“) oder eine Rückfrage beim Speichern.

### Mittel

**D-B3 – Freitag: „Automatisch verteilen…“ plant ab 9:00 und meldet „keine Überschneidungen“** · betroffen 3/3 · Aufgabe 9b
- **Beobachtung:** Beim Anlegen des Termins am 05.03.2027 sagt der Dialog nichts zum Freitag (nur „Es gilt die neue
  Prüfungsordnung (ab 01.01.2027).“). Nach dem Verteilen kommt „Alle 7 Prüfungen mit 17 Teilnehmern sind eingeplant,
  und es gibt keine Überschneidungen.“, der Plan beginnt um 09:00. Nur über den Spalten steht klein in Rot
  „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“ (ohne Tooltip). Tobias bemerkte sie erst auf dem
  Bildschirmfoto, Werner „fast übersehen“. Die übrigen Freitags-Bedingungen (nur zusammen mit Samstag, halbe
  Teilnehmerzahl) stehen nur in der Hilfe.
- **Bekannt:** Hinweis statt Sperre, nur im Reiter Zeitplan (Marco 16.12.2026, `PO_01012027.md` „Neu in der PO …“;
  Samstag und halbe Teilnehmerzahl nur im Handbuch).
- **Neu:** Die Erfolgsmeldung des Verteilens widerspricht dem Hinweis, und es gibt keinen Hinweis beim Anlegen.
- **Vorschläge:** Am Freitag als Zeitplan-Start 12:00 vorschlagen oder vor dem Verteilen fragen; den Satz in die
  Abschlussmeldung aufnehmen; im Termin-Dialog neben der PO-Zeile „Freitag: Beginn frühestens 12:00 Uhr“.

**D-B4 – Verbotene Kombination (Dreikampf plus Einzeldisziplin) dreimal verschieden behandelt** · betroffen 3/3 · Aufgaben 4–6
- **Beobachtung:**
  - Von Hand (Wolf/Susi DK LK 1 + Fläche LK 1) wird ohne Meldungsfenster gespeichert. Unter der Tabelle steht danach
    „Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine Mischung. Anders
    gemeldet: Susi (Wanda Wolf, 2 Meldungen) …“, dazu Warndreiecke. Werner hat das erst nach dem nächsten Import
    bemerkt: „Das Programm hat einfach gespeichert. Ich dachte, dann ist das erlaubt.“
  - Der CSV-Import übernimmt beide Meldungen (Graf/Kira) und nennt sie im Meldungsfenster („Öfter gemeldet als erlaubt
    …“).
  - Der PDF-Import lehnt das ganze Formular ab („Meldung_Sommer.pdf: mehrere Prüfungen angekreuzt (DK LK 1, Trümmer LK 1)
    - je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen möglich“). Alle drei mussten Sommer
    komplett mit Adresse von Hand abtippen.
- **Bekannt:** PO2 als Hinweis ohne Sperre (Marco 15.12.2026, `PO_01012027.md` PO2: „sonst Hinweis“); der Rat beim
  PDF-Import („… und ihn von Hand anlegen“) ist so gewollt.
- **Neu:** Die fehlende Rückfrage im Teilnehmer-Dialog und die Uneinheitlichkeit aus Sicht der Nutzer.
- **Vorschläge:** Beim OK im Dialog kurz fragen („Susi ist schon im Dreikampf gemeldet – trotzdem speichern?“); beim
  PDF auswählen lassen, welche Prüfung übernommen wird („Nur DK übernehmen“).

**D-B5 – „Hilfe → PO Stand“ beantwortet nicht „Was ändert sich?“** · betroffen 3/3 · Aufgabe 1
- **Beobachtung:** Das Fenster zeigt „Prüfungen bis 31.12.2026: VDH-Prüfungsordnung Spürhundesport … Prüfungen ab
  01.01.2027: VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS) … Maßgeblich ist das Prüfungsdatum des Termins.“ Die
  Änderungen stehen in der Hilfe verteilt; die Hilfe-Suche findet für „neue PO“ einen Treffer, für „2027“ zehn, für
  „Ummeld“ und „zwei Einzel“ keinen (E-B, N-B). Erst die Demo erklärt die neue PO zusammenhängend.
- **Einordnung:** neu („PO Stand“ kam am 15./16.12.2026 dazu).
- **Vorschlag (alle drei):** unter „PO Stand“ eine kurze Liste „Was ist ab 01.01.2027 anders“ (zwei Einzeldisziplinen
  je Hund, keine Mischung, kein Stechen/Gleichstand über die Suche, Abbruch mit Teilbewertung und „Fehlverhalten“,
  Disqualifikation für alle Starts, Ummeldung bis 6 Tage vorher, Freitag ab 12 Uhr, Verleitungen) mit einem Knopf
  „Neue PO vorführen“.

**D-B6 – Nach der Ummeldung hat der Zeitplan Überschneidungen, auch bei unbeteiligten Teams** · betroffen 3/3 · Aufgabe 10
- **Beobachtung:** Nach dem Umstellen der Roth-Meldungen auf LK 1 stand in der Seitenleiste „Überschneidungen (4
  Team(s)) Nr. 21 Dietz: 10:30 Anna Abel, 10:40 Clara Cramer; Nr. 105 Roth: 10:30 Bernd Berg, 10:40 Bernd Berg …“ (E-B,
  ähnlich N-B; L-B: „(3 Team(s))“, rot markierte DK-LK-2-Zeilen). Ein Hinweis beim Speichern der Ummeldung oder im
  Reiter Teilnehmer kam nicht. Alle drei haben neu verteilt; der vorher erzeugte Aushang war danach veraltet, und das
  Programm erinnert nicht daran (N-B).
- **Vermutung (nicht geprüft):** Die umgemeldeten Starts werden in die Blöcke der neuen Prüfung eingereiht und
  verschieben dort die nachfolgenden Starts, sodass Dreikampf-Teams bei zwei Richtern zu dicht hintereinander stehen.
  Dass auch Dietz (DK LK 2, nicht umgemeldet) betroffen war, sahen E-B und L-B unabhängig voneinander.
- **Einordnung:** neu (kein Eintrag zu Zeitplan und Ummeldung gefunden).
- **Vorschlag:** Nach einer Änderung, die den Plan berührt: „Der Zeitplan hat jetzt Überschneidungen – neu verteilen?“.

**D-B7 – Löschrückfrage nennt weder Prüfung noch Startnummer** · betroffen 3/3 · Aufgaben 4, 7, 10
- **Beobachtung:** „Teilnehmer „Wolf, Wanda“ inklusive erfasstem Ergebnis wirklich unwiderruflich löschen?“ Seit
  ein Hund bis zu zwei Meldungen haben kann, hat dieselbe Person oft zwei (Roth zeitweise vier) Zeilen. Werner:
  „Unwiderruflich! Ist Frau Wolf jetzt ganz weg?“
- **Einordnung:** neu.
- **Vorschlag:** „… Wolf, Wanda – Susi, Fläche LK 1 (Nr. 104) löschen? Die Meldung im Dreikampf bleibt.“

**D-B8 – Zweite Einzeldisziplin von Hand: alles doppelt tippen; kein „Termin kopieren“** · betroffen 3/3 · Aufgaben 4, 6, 9b
- **Beobachtung:** Der Teilnehmer-Dialog hat ein Feld „Prüfung*“. Für Vogt (Trümmer + Behältnisse) mussten Name,
  Verein, Hund, Rasse, Geschlecht und Chip zweimal eingegeben werden, für Sommer nach dem abgelehnten PDF alles. Das
  Kontextmenü bietet kein „Weitere Prüfung für diesen Hund“. Für den Freitagstermin mussten Richter, Prüfungsleiter,
  Meldestelle und Angebot neu getippt werden.
- **Einordnung:** neu (für die zweite Meldung; „Termin als Vorlage“ ebenfalls nicht in den Notizen).
- **Vorschläge:** „Weitere Prüfung für diesen Hund…“ (Dialog vorbefüllt); „Termin als Vorlage kopieren“.

**D-B9 – Import-Meldungen: die erste Zeile täuscht, Abgelehntes nur bis zum nächsten Import nachlesbar** · betroffen 2/3 (N-B, L-B)
- **Beobachtung:** Vier PDFs ergeben „4 Teilnehmer importiert.“, obwohl Sommer abgelehnt wurde und Roth zwei
  Teilnehmer ergab. Beim CSV-Import „17 Teilnehmer importiert.“, die drei abgelehnten Mitglieder stehen erst weiter
  unten. Tobias drückte Enter. Nach dem nächsten Import zeigt „Letzter Import“ nur noch die PDFs; die drei Namen stehen
  nirgends mehr. Werner: Die Meldung ist 710 Pixel hoch und hat ein gelbes Warndreieck („habe ich was kaputt gemacht?“).
- **Bekannt:** „Letzter Import“ bleibt bewusst bis zum nächsten Import (UX-Test 2026-11, T2 in
  [note1-todos.md](../UX-Test-2026-11/note1-todos.md)). Enter = „OK“ statt „Meldung kopieren“ war Nachtest-Fund N-B2 F1.
- **Neu:** Die Zählung in der ersten Zeile (Teilnehmer statt Formulare).
- **Vorschlag:** Erste Zeile „3 von 4 Formularen übernommen, 1 abgelehnt“ bzw. „17 übernommen, 3 NICHT übernommen“.

**D-B10 – Enter im Demo-Fenster startet „Neue PO vorführen“ statt „Weiter“** · betroffen 1/3 (N-B, zweimal nachgestellt)
- **Beobachtung:** Im Willkommensfenster der Demo ist „Weiter (60)“ als Standardknopf markiert. Enter löst aber „Neue
  PO vorführen“ aus. Wer die bisherige Demo sehen will, bekommt so unbemerkt die andere. Im Startfenster öffnete Enter
  den ausgewählten Termin statt „Neuen Termin anlegen…“.
- **Gegenprobe der Testleitung:** Direkt nach dem Öffnen der Demo, ohne Eingriff des Werkzeugs, liegt der Tastaturfokus
  auf „Neue PO vorführen“. Das Verhalten ist also sehr wahrscheinlich echt; am echten Gerät bestätigen.
- **Vorgeschichte:** Rest von **X6** (November: „Enter = Weiter“ vorgeschlagen, N-B: Enter wirkungslos). Wie im
  November nach X6 umgesetzt wurde, ist hier nicht geprüft.
- **Vorschlag:** Fokus beim Öffnen auf „Weiter“ legen.

### Gering

**D-B11 – „Ummeldung zu spät“: Ja/Nein ohne Hinweis, wer das entscheidet** · betroffen 3/3
- „Ummeldung in eine andere Leistungsklasse laut Prüfungsordnung spätestens 6 Tage vor der Prüfung. Trotzdem ändern?“,
  Vorgabe „Nein“. Tobias drehte sich mit Enter zweimal im Kreis (zurück im Dialog, nichts gespeichert, OK, dieselbe
  Frage). Werner: „Darf ich das jetzt oder nicht – die Frage klingt wie verboten.“ Sabine fand sie gut.
- **Bekannt:** Vorgabe „Nein“ ist entschieden (Notiz „PO 8.2 Freitag / PO 6.1 Ummeldung“, 15.12.2026).
- **Vorschlag:** Knöpfe benennen („Trotzdem ummelden“ / „Zurück“) und den Satz „Die Entscheidung trifft die
  Prüfungsleitung.“ ergänzen.

**D-B12 – Rückfrage „Beenden nach dem Löschen“ erschreckt** · betroffen 2/3 (N-B, L-B)
- „Du hast Teilnehmer gelöscht. Nach dem Beenden lässt sich das nicht mehr rückgängig machen. Programm trotzdem
  beenden?“ Die Löschungen lagen lange zurück und waren gewollt. Die Frage nennt nicht, wer gelöscht wurde. Auf „Nein“
  bleibt das Programm offen, ohne zu sagen, wo man rückgängig macht (Werner).
- **Bekannt:** Die Rückfrage gibt es seit November (historie/2026-11.md). **Neu:** nur der Wortlaut.
- **Vorschlag:** Die gelöschten Meldungen nennen und auf „Rückgängig“ im Reiter Teilnehmer verweisen.

**D-B13 – Hinweis „mindestens 8 Teilnehmer“ und Richterzahl erst im Reiter Übersicht** · betroffen 2/3 (E-B, L-B)
- „Hinweis: Nach der Prüfungsordnung sind für eine Prüfung mindestens 8 Teilnehmer nötig. Darunter: ED LK 2 (3), DK LK 1
  (5), DK LK 2 (3).“ Werner fand ihn erst nach der Prüfung: „Um Gottes willen, war die Prüfung jetzt ungültig?“ Sabine
  wunderte sich über „Anzahl benötigter Richter: 2“ bei drei eingetragenen.
- **Bekannt:** R18 als Hinweis im Reiter „Übersicht“ und im Richter-Bedarf-PDF (Marco 28.11.2026). **Neu:** der
  Wunsch, ihn früher und mit „Hinweis, kein Verbot“ zu zeigen.

**D-B14 – Kleinigkeiten**
- Der Hinweis beim PDF-Import „Meldung_Thiel.pdf: „Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt – als Chip-Nr. übernommen,
  bitte prüfen“ erscheint später nicht in den Anmerkungen (E-B).
- Strg+Z bzw. „Rückgängig“ gilt nur für Löschungen, nicht für „Bezahlt umschalten“ (E-B).
- Die Ergebnisliste (PDF) hat keine Spalte Hund; bei einem Hundeführer mit zwei Hunden ist das mehrdeutig (E-B).
- Ein zweites Zeitplan-PDF heißt „Zeitplan_2027-03-06 (2).pdf“ – welches drucken? (L-B).
- Fachwörter ohne Erklärung: „ZIP“, „im Web veröffentlicht“ (im Startnummern-Hinweis bei der Ummeldung), „SH-R“ auf
  den Etiketten (L-B).
- Ein fertiger Termin lässt sich über die PO-Grenze zurückdatieren (06.03.2027 → 06.03.2026); außer der PO-Zeile und
  der Vergangenheitsfrage kommt keine Rückfrage, danach steht „Stechen offen“ (N-B). Die Daten blieben beim Hin- und
  Zurückstellen unverändert.
- Bei einem zu hohen Punktwert (41) rät die Meldung nicht, beim Richter nachzufragen (L-B); die rote Markierung selbst
  wurde gelobt.
- Die Unterscheidung „Leeres Anmeldeformular (PDF)…“ (Formular-Import) und „Anmeldeformular (PDF)…“ (Ausdrucke)
  verwirrte kurz (E-B).

### Werkzeug- und Testartefakte (keine Programmfunde)
- Der Dateiname der Sicherung „SHS-Sicherung_2026-12-16_…“ trotz „02.03.2027“ kommt von der simulierten Uhr, die nur die
  Ummeldefrist umstellt.
- „Esc im Startbildschirm beendet das Programm“ (E-B, F9): Das Werkzeug öffnet bei `menuezeige` kein echtes Menü,
  deshalb ging Escape an den Startdialog. **Vermutung:** Escape im Startfenster ohne offenes Menü beendet das Programm
  auch am echten Gerät ohne Rückfrage; nicht geprüft und harmlos (es ist noch nichts offen).
- Kleine Auswahllisten und Kontextmenüs sah die Textanzeige `aktiv` nicht (nur `dump`); `status` zeigte die Statuszeile
  nicht, der Verlauf schon. Einzelne `tippe` direkt nach einem neuen Fenster gingen ins Leere.

## 4. Was gut lief

- **Tippfehler beim Datum:** „Das Datum 06.03.2026 liegt in der Vergangenheit. Trotzdem speichern?“ mit Vorgabe „Nein“
  hat ihn bei allen drei abgefangen; die PO-Zeile wechselt sofort mit, und der Dateiname wird mitkorrigiert. (Die
  PO-Zeile allein hätte keiner bemerkt.)
- **CSV versteht die Wörter des Schriftführers:** „Dreikampf“, „Einzeldisziplin“, „LK 2“, „Trümmer“, „Fläche“,
  „Behältnisse“ – alle 17 gültigen Zeilen übernommen, Gründe und Rat je abgelehnter Zeile.
- **Zwei Einzeldisziplinen aus einem Formular** ergeben zwei Teilnehmer; der Zeitplan legt sie nie gleichzeitig.
- **Platzhalter in der Chip-Nr.** („folgt“, „unbekannt“, „000“) werden zu „Chip-Nr. fehlt“ mit Tooltip („Eingetragen ist
  nur der Platzhalter „folgt““). Die Hundeführerin mit zwei Hunden wurde zu Recht nicht beanstandet.
- **Startnummern:** Bereiche mit einem Klick, Tausch per Strg-Klick, „Keine Teilnahme“, Nachmeldung bekam 104 ohne
  Verschieben anderer Nummern; bei der Ummeldung eine passende Nummer aus dem neuen Bereich.
- **Ergebniserfassung wie Excel** (Tab, Enter, Strg+S, Leertaste/Klick für die Auswahllisten). Zu hohe Werte werden rot
  und beim Speichern mit Namen und Nummer benannt (X7 vom November erledigt), der Rest wird trotzdem gespeichert.
- **Disqualifikation mit Grund** aus der Liste und automatische Übertragung auf den zweiten Start mit Nennung in der
  Statuszeile.
- **Abbruch „Fehlverhalten“**: Teilpunkte bleiben, Auswertung „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“,
  Etikett „ABBR“.
- **Gleichstand und geteilter Platz** werden unter der Tabelle und auf der Ergebnisliste in ganzen Sätzen erklärt („Bei
  gleicher Punktzahl entschied die Suchleistung …“, „… teilen sich den Platz“, danach Platz 3) – alle drei verstanden es.
- **Demo „Neue PO vorführen“:** 17 Schritte mit ausreichender Lesezeit, zeigt zwei Einzeldisziplinen, Abbruch,
  Disqualifikation und geteilten Platz; räumt am Ende auf.
- **Ausdrucke, Sicherung, Neustarts** ohne Datenverlust; Schriftgröße „Groß“ half Werner sofort.

## 5. Neue PO im Urteil der Personas

| Thema | Urteil |
|---|---|
| Hilfe → PO Stand | Leicht zu finden, beantwortet aber nur „welche PO“, nicht „was ändert sich“ (D-B5). |
| PO-Zeile im Termin-Dialog | Nützlich, aber unauffällig; gerettet hat die Vergangenheitsfrage. Eine eigene PO-Rückfrage hat keiner gesehen. |
| Zwei Einzeldisziplinen | Erkannt und im Zeitplan richtig getrennt; von Hand doppelte Tipparbeit (D-B8). |
| Verbotene Kombination | Erkannt und erklärt, aber dreimal verschieden behandelt; von Hand ohne Rückfrage (D-B4). |
| Ummeldung | Startnummer-Vorschlag und Frist richtig; der Weg über den Import ist die größte Baustelle (D-B1, D-B6, D-B11). |
| Freitag | Hinweis vorhanden, aber leise, und die Verteilung meldet „alles gut“ (D-B3). |
| Disqualifikation mit Grund und Übertragung | Einhellig gelobt. |
| Rücknahme | Funktioniert je Start, aber ohne Hinweis auf den zweiten Start (D-B2). |
| Abbruch „Fehlverhalten“ | Klar, Teilbewertung verständlich. |
| Gleichstand, geteilter Platz | Sehr gut erklärt. |
| Demo „Neue PO vorführen“ | Die beste Erklärung der neuen PO im Programm. |

## 6. Vergleich mit dem November

- **Nicht wieder gemeldet** (Gruppe B; „nicht gemeldet“ heißt nicht in jedem Fall „gezielt geprüft“): X1 (Mittagspause
  am Planende; Tobias sah stattdessen „Keine Pause eingefügt – …“ mit Begründung), X2 (Werner fand die Schriftgröße
  selbst), X3, X4, X5, X6 (Demo-Tempo reichte allen), X7 (zu hoher Wert jetzt mit Namen und Nummer), X9 (Tauschen).
- **Reste:** X10/T2 → D-B9 (Abgelehntes nur bis zum nächsten Import); X6 → D-B10 (Enter im Demo-Fenster); X16
  (Installation) für Werner deutlich besser (2 statt 3).
- **Regressionen** gegenüber den Novemberfunden X1–X16: keine beobachtet.
- **Notenrückgang** von 1–2/2 auf 2–3: Er kommt von den neuen PO-Fällen im Szenario (Aufgaben 4, 9b, 10, 11), nicht von
  den Abläufen, die schon im November geprüft wurden. Dort gab es bei allen dreien ✓.

## 7. Steuerwerkzeug (für künftige Tests)

Neu gebaut im Scratchpad (`ux_server.py`, `ux.py`, `neustart.sh`), nicht im Repo. Lehren zusätzlich zu denen vom
November:
- Befehle über einen Thread mit Queued-Signal an den Qt-Hauptthread geben; jede Aktion mit `singleShot(0)` ausführen,
  damit modale Fenster den Befehlskanal nicht blockieren.
- QTest-Klicks umgehen die Modalität. Das Werkzeug muss selbst prüfen, ob ein modales Fenster davor liegt, sonst
  klickt es „durch“ Meldungen hindurch.
- `QFileDialog`-Statikfunktionen durch einen eigenen Dialog ersetzen, der die Auswahl direkt zurückgibt (`selectFile`
  + `accept` hat im Offscreen-Betrieb nicht gegriffen).
- Fenster über den C++-Zeiger wiedererkennen (`shiboken6.getCppPointer`), nicht über `id()` der Python-Hülle.
- Tooltips nur auf ausdrücklichen Befehl zeigen, sonst sind die Ergebnisse zu gut.
- Jede Persona als eigener Sub-Agent mit Aufgabenblatt in Alltagssprache; Bildschirmtexte im Bericht nur aus der
  Mitschrift.
