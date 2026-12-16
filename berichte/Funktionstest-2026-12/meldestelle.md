# Funktionstest Dezember 2026: Meldestelle

Persona: Meldestelle, neu im Verein, wenig PC-Erfahrung, kennt die Prüfungsordnung kaum. Sie nimmt Anmeldungen an,
bereitet den Prüfungstag vor und verlässt sich auf die Hinweise des Programms.

Stand des Programms: Arbeitsstand auf `main` nach Commit `4da6acd` (neue PO, noch nicht ausgeliefert). Testtag
16.12.2026. Kein Code, keine Tests und keine Doku geändert; dieser Bericht ist das einzige Ergebnis im Repo.

## 1. Überblick

**Umgebung:** Alle Abläufe liefen ohne Bildschirm (`QT_QPA_PLATFORM=offscreen`) mit dem Anaconda-Python in einem
eigenen Temp-Ordner. `USERPROFILE`/`HOME` zeigten dorthin, die QSettings als INI-Datei ebenfalls. Vorher geprüft:
`db.termine_ordner()` lag im Temp-Ordner. Echte Termine und Einstellungen wurden nicht berührt. Alle Meldungsfenster
(`QMessageBox.question/information/warning/critical` und `exec`) wurden mit Titel, Text und Vorgabeknopf
mitgeschrieben, nicht unterdrückt. Alle Namen, Chip- und Tätowiernummern sind erfunden.

**Durchgeführt:**

- Zwei Termine über den echten Dialog „Neuer Termin“ angelegt: Fr 11.12.2026 (alte PO) und Fr 08.01.2027 (neue
  PO). Alle 12 Prüfungen angeboten, Startnummern-Bereiche automatisch festgelegt.
- Je Termin 50 Meldungen über alle Prüfungen (DK 1–3, Trümmer/Fläche/Behältnisse LK 1–3), auf allen Wegen:
  - Maske: „Teilnehmer hinzufügen…“ im echten Reiter mit `TeilnehmerDialog._pruefen_und_akzeptieren`.
  - CSV über „Teilnehmerliste einlesen“.
  - Ausgefüllte Anmeldeformulare: das Programm erzeugt das Formular, pypdf füllt es aus, eingelesen wird es über
    „Anmeldeformulare importieren“.
  - Doppelmeldungen auf allen drei Wegen.
- Sonderfälle:
  - gleicher Hund über Chip, über den Namen ohne Chip, Chip mit Präfix, Tätowiernummer in Varianten;
  - Platzhalter „0“, „folgt“, „000000000000000“;
  - zwei Hunde gleichen Namens bei einem Hundeführer;
  - Hund in 2 ED, in 3 ED, in ED+DK, in gleicher Disziplin in zwei LK;
  - drei Hunde je Hundeführer;
  - Formulare mit zwei ED, ED+DK, zwei Prüfungen in alter PO, DK LK 1 mit zwei Gegenständen;
  - Ummeldung mit simulierter Uhr;
  - Freitag mit Beginn 09:00, 11:59, 12:00 und 13:00.
- Startnummern vergeben, Zeitplan im Reiter „Zeitplan“ automatisch verteilt (3 Richter, zusätzlich 2 bis 6
  Richter auf der Datenschicht), Überschneidungen gegen die wahre Identität der Testhunde nachgerechnet.
- Erzeugt und nachgezählt: Behältnis-Bedarf, Behältnis-Etiketten, Ergebnisliste-Etiketten, Chipnummernliste,
  leere Ergebnisliste, Übersicht für die Prüfungsleitung und Zeitplan-PDF.
- Für jeden Hinweis nachgeschlagen, ob er in `docs/HANDBUCH.md` steht.

**Kurzfazit:** Die neuen Hinweise der PO funktionieren in den Normalfällen wie entschieden und sind verständlich
formuliert:

- Formular mit zwei ED ergibt zwei Teilnehmer.
- Formular mit ED+DK wird abgelehnt, mit klarem Rat.
- PO2-Hinweis in der Liste, Freitag-Hinweis, Ummeldungs-Rückfrage ab 5 Tagen.
- Bedarf LK 3 = 3 je Teilnehmer.

Startnummern, Bedarf und Etiketten stimmen. Die Schwachstellen liegen bei der Frage „derselbe Hund?“, wenn Daten
unsauber sind (Platzhalter aus Nullen, Tätowier-Schreibweisen, zwei Hunde gleichen Namens), und beim Hundeführer im
Zeitplan. Die Meldestelle merkt davon nichts, weil das Programm entweder schweigt oder etwas Falsches als sicher
meldet.

## 2. Befunde (Fehler), nach Schwere

Jeder Befund ist nachgestellt. Die Skripte `s1`–`s9` liegen außerhalb des Repos im Temp-Ordner des Tests
(`%TEMP%\shs_funktionstest_meldestelle`), eine Kopie samt Protokollen und Bildschirmfotos im Notizordner der
Sitzungsgruppe (Unterordner `meldestelle`). Abgleich mit `OFFEN.md`, `entscheidungen/`,
`Fortschritt.md`, `PO_01012027.md` und dem Handbuch jeweils am Ende.

### F1 (mittel, bei Disqualifikation hoch): Platzhalter-Chip aus lauter Nullen macht fremde Hunde zu einem Hund

- **Stelle:** `db_stamm.chip_schluessel` / `MIN_ZIFFERN_KENNZEICHNUNG` (zählt jede Folge ab 8 Ziffern als echte
  Kennzeichnung), wirkt über `gleicher_hund`/`hunde_gruppieren` auf den PO2-Hinweis, den Zeitplan und PO3
  (`db_ergebnisse.weitere_starts_des_hundes`, `setze_ergebnis_status`).
- **Nachstellung:**
  1. Im Termin 08.01.2027 per CSV einlesen: Ida Igel/Nala, DK LK 3, Chip „000000000000000“, und Jan Jung/Nero,
     DK LK 3, Chip „000000000000000“. Das sind zwei Personen und zwei Hunde, beide ohne bekannte Chipnummer.
  2. Reiter „Teilnehmer“ ansehen.
  3. Auf einer Kopie `setze_ergebnis_status(conn, <Nala>, disqualifiziert=True, abbruch=False, dq_grund=…)`
     aufrufen. Die Ergebniserfassung ruft beim Speichern einer DQ dieselbe Funktion auf, mit der Vorgabe
     `weitergeben=True` (`desktop_ergebnis_speichern.py`, danach `_weitere_starts_disqualifiziert`). Die Oberfläche
     selbst habe ich dafür nicht bedient.
- **Erwartet:** Ein Platzhalter verknüpft nichts. Das ist so entschieden (Marco 16.12.2026: „Platzhalter wie „0“
  oder „folgt“ verknüpfen nichts“), und das Handbuch sagt es ebenso.
- **Tatsächlich:**
  - Die Liste zeigt „Anders gemeldet: … Nala (Ida Igel, 2 Meldungen)“, in der alten PO „In mehreren gemeldet:
    Nala (Ida Igel, 2 Prüfungen)“. Jan Jung wird nicht genannt.
  - Die DQ von Nala disqualifiziert automatisch auch Nero von Jan Jung (Rückgabe `[('Jan', 'Jung', 'Nero')]`,
    `disqualifiziert = 1` in der Datei).
  - `chip_schluessel` liefert für „000000000000000“ und „999999999999999“ einen gültigen Schlüssel.
- **Für die Persona:** Nullen eintragen, wenn der Chip „noch kommt“, ist bei Online-Meldungen und Excel-Listen
  üblich. Sie sieht einen Hinweis zu Ida Igel, versteht ihn nicht und kann ihn nicht auflösen. Am Prüfungstag kann
  ein fremdes Team ohne Zutun disqualifiziert werden.
- **Abgleich:** Die Entscheidung vom 16.12.2026 nennt nur „0“ und „folgt“. Lauter gleiche Ziffern sind nirgends
  besprochen, also neu.

### F2 (mittel): Import verwirft den zweiten Hund gleichen Namens als „bereits gemeldet“, auch bei anderem Chip

- **Stelle:** `db_import._meldungs_schluessel` (Nachname, Vorname, Rufname, Art, LK, Disziplin, ohne Chip). Gilt für
  CSV, OMA und Anmeldeformular.
- **Nachstellung:**
  1. Klara Klein/Luna, Chip 276098100000010, über die Maske in Trümmer LK 1 anlegen.
  2. Per CSV Klara Klein/Luna, Chip 276098100000011, Trümmer LK 1 einlesen.
- **Erwartet:** Zwei verschiedene Hunde (verschiedene Chips), also zwei Meldungen. Die Maske nimmt den zweiten Hund
  auch an.
- **Tatsächlich:** Die Abschlussmeldung sagt „Zeile 10 (Klara Klein) mit Luna ist bereits gemeldet“. Der zweite
  Hund fehlt, kein Hinweis auf den abweichenden Chip.
- **Für die Persona:** Die Meldung klingt wie „alles in Ordnung, war doppelt“. Der Hund fehlt dann am
  Prüfungstag.
- **Abgleich:** Die Dublettenregel nach Namen ist entschieden (historie/2026-09.md, „Dubletten, Entscheidung
  Marco“), aber vor der Chip-Regel vom 16.12.2026 („verschiedene Chips = verschiedene Hunde“). Die beiden Regeln
  widersprechen sich jetzt. Deshalb als Befund zur Abstimmung gemeldet, nicht als Verstoß.

### F3 (mittel): Zeitplan plant einen Hundeführer mit zwei Hunden gleichzeitig an zwei Stellen

- **Stelle:** `db_zeitplan.automatische_zeitplan_verteilung` / `_ueberschneidungen_in_zeilen` / `_gleiches_team`.
  Geprüft wird nur der Hund bzw. die Meldung, nie die Person.
- **Nachstellung:**
  1. Termin 09.01.2027 (bzw. 12.12.2026) anlegen.
  2. Anna Achter mit Arko (Trümmer LK 1, Chip …001) und Bonny (Fläche LK 1, Chip …002) melden, dazu je zwei
     weitere Teams in beiden Prüfungen. Zwei Richter.
  3. „Automatisch verteilen“ ausführen: für 2027 über den Reiter „Zeitplan“ (`ZeitplanTab._automatisch_verteilen`,
     Dialog bestätigt), für 2026 auf der Datenschicht.
- **Erwartet:** Eine Person steht nicht zur selben Zeit bei zwei Richtern, mindestens aber eine Warnung.
- **Tatsächlich:**
  - Richter 1 um 09:00 Anna Achter/Bonny, Richter 2 um 09:00 Anna Achter/Arko.
  - `zeitplan_ueberschneidungen` ist leer, keine Zeile rot markiert, kein Listen-Hinweis (2 Hunde sind erlaubt).
  - Der Reiter meldet wörtlich „Alle 2 Prüfungen mit 6 Teilnehmern sind eingeplant, und es gibt keine
    Überschneidungen.“
  - Im großen Testtermin dasselbe bei Otto Ost: 4 und 5 Richter in beiden Terminen, z. B. Cäsar Behältnisse LK 3
    09:20 und Bruno DK LK 3 09:20.
- **Für die Persona:** Sie verlässt sich auf „keine Überschneidungen“ und verschickt den Plan.
- **Abgleich:** Dazu nichts gefunden. U2 (historie/2026-10.md) spricht nur vom „Team“; PO_01012027.md prüft
  bewusst nicht, dass ein Hund nur einen Hundeführer hat (andere Richtung). Fachlich zu klären, ob gewünscht.

### F4 (gering bis mittel): Übliche Tätowier-Schreibweisen trennen denselben Hund

- **Stelle:** `db_stamm.TAETO_PRAEFIXE` / `chip_schluessel`.
- **Nachstellung:** `chip_schluessel` bzw. `gleicher_hund` mit demselben Hundeführer und Rufnamen, verglichen mit
  „Täto ABC 12345678“:

| Eingabe | Schlüssel | gleicher Hund? |
|---|---|---|
| „Tattoo ABC12345678“, „TÄTO abc-12345678“, „Taeto …“, „Tätowiernummer: …“ | `tätoabc12345678` | ja |
| „Tätowiernr. ABC 12345678“, „Tätowier-Nr. ABC 12345678“ | `tätowiernrabc12345678` | **nein** |
| „Tattoo-Nr. ABC12345678“ | `tätonrabc12345678` | **nein** |
| „Tät.-Nr. ABC 12345678“, „Tät. ABC 12345678“ | `12345678` (als Chip gewertet) | **nein** |

- **Folgen im Test** (Emil Ernst: Max „Täto …“, Maxi „Tattoo …“, Maxl „Tätowiernr. …“, drei ED in LK 3):
  - Der Hund steht nicht im PO2-Hinweis, obwohl er dreimal gemeldet ist.
  - PO3 überträgt eine DQ nur auf Maxi.
  - Im Termin 08.01.2027 setzte die automatische Verteilung mit 2 Richtern Max und Maxl gleichzeitig um 14:20 an
    und meldete keine Überschneidung. Im alten Termin geschah dasselbe mit 4 Richtern um 10:40; dort prüft der
    Zeitplan ohnehin nur dieselbe Meldung, siehe H1.
- **Erwartet:** Nach der Entscheidung vom 16.12.2026 (Fortschritt.md, „Tätowiernummer, weitere Schreibweisen“)
  gelten „von Hand getippte Anfänge“ als Tätowiernummer. Genannt werden dort beispielhaft „Tato“, „Taeto“,
  „Tattoo“, „Tatto“ und „Tätowiernummer/-ung“; das Handbuch nennt nur die fünf Präfixe. Weil bei zwei erfassten
  Kennzeichnungen diese allein entscheiden, trennt eine Variante mit „Nr.“ den Hund sicher.
- **Abgleich:** Die „Nr.“-Varianten sind nicht besprochen. „Ein vertippter Chip trennt (so gewollt)“ betrifft
  Ziffern, nicht die Schreibweise des Präfixes. Ob das ein Fehler ist oder nur eine Lücke im Handbuch, hängt davon
  ab, ob „von Hand getippte Anfänge“ allgemein gemeint war oder nur die Liste.

### F5 (gering): Doppelte Meldung über die Maske ohne Rückfrage; Hinweistext passt nicht

- **Nachstellung:** Paul Peters/Rocky, Behältnisse LK 3, Chip …050, zweimal über „Teilnehmer hinzufügen…“
  anlegen. CSV und Formular überspringen dieselbe Meldung korrekt.
- **Tatsächlich:**
  - Beide werden angelegt, ohne Meldung, mit zwei Startnummern (162/166 bzw. 162/165).
  - Danach steht in der Liste: alte PO „Jeder Hund startet nur in einer Prüfung. In mehreren gemeldet: Rocky (Paul
    Peters, 2 Prüfungen)“; neue PO „… Anders gemeldet: Rocky (Paul Peters, 2 Meldungen)“.
- **Erwartet:** Beim Speichern eine Rückfrage „schon gemeldet“, wie beim Import. Zumindest sollte der Hinweis
  „doppelt gemeldet“ sagen. „2 Prüfungen“ ist sachlich falsch, es ist dieselbe Prüfung.
- **Abgleich:** Nicht gefunden.

### F6 (gering): Platzhalter in der Chip-Nr. unterdrücken die Warnung „Chip-Nr. fehlt“

- **Stelle:** `db_ergebnisse.teilnehmer_fehlende_pflichtangaben` (prüft nur auf leer).
- **Nachstellung:** Hanna Hahn/Lotte (DK LK 1) und Lars Lang/Bello mit Chip „folgt“, Fritz Fink/Hasso mit „0“.
- **Tatsächlich:**
  - `teilnehmer_fehlende_pflichtangaben` liefert für Lotte („folgt“, Gegenstand eingetragen) eine leere Liste. Die
    Spalte „Anmerkungen“ bleibt leer (Bildschirmfoto `teilnehmer_neu.png`, Notizordner).
  - Für Hasso („0“, Gegenstand fehlt) steht nur „Gegenstand fehlt“, keine Chip-Warnung.
  - Die Chipnummernliste für den Richter (PO 6.3) druckt „folgt“, „0“ und „000000000000000“ (aus dem PDF gelesen).
- **Erwartet:** Dieselbe Warnung wie bei leerem Feld. Für die Erkennung des Hundes zählt der Platzhalter ja schon
  als „kein Chip“.

## 3. Verständlichkeit und Bedienung (keine Fehler im engeren Sinn)

- **V1 Hinweis zu Hunden und Hundeführern leicht zu übersehen:**
  - Er steht als einzelne Textzeile in normaler Farbe unter den Knopfreihen am unteren Rand.
  - Keine Warnfarbe, kein Symbol, keine Markierung der betroffenen Zeilen in der Tabelle.
  - Mit sieben Hunden wird er ein langer Fließtext (Bild `out/teilnehmer_neu.png`). Die Persona müsste selbst
    suchen, welche Zeilen gemeint sind.
- **V2 Import-Meldungen schweigen zu PO2 und „höchstens 2 Hunde“:**
  - Nach dem Formular-Import mit Rex als dritter ED nennt die Abschlussmeldung nur „9 Teilnehmer importiert“.
  - Der neue Verstoß zeigt sich erst in der Fußzeile des Reiters.
  - Beim Anlegen über die Maske gibt es ebenfalls keine Rückfrage. Der Dialog kennt die übrigen Meldungen nicht.
- **V3 Ummeldung** (simulierte Uhr über `desktop_dialoge_teilnehmer._heute`, Termin 08.01.2027):
  - Rückfrage bei 5 Tagen und am Prüfungstag, nicht bei 6 und 7 Tagen. Alter Termin: nie. Das ist wie entschieden.
  - Aber: Vorher kommt bei jedem LK-Wechsel „Startnummer außerhalb des Bereichs … Trotzdem speichern?“
    (Vorgabe Nein). Wer hier „Nein“ sagt, bricht die Ummeldung ab.
  - Eine neue Nummer im neuen Bereich wird nicht angeboten. Die Person behält z. B. Nr. 63 (Trümmer LK 1) in
    Trümmer LK 2 (Bereich 81–100).
  - Kommt die Ummeldung als neue CSV-Zeile oder als neues Anmeldeformular (beides nachgestellt), legt das
    Programm eine zweite Meldung an (Polly ED1 und ED2 Trümmerfeld), ohne Rückfrage. Die Import-Meldung sagt nur
    „1 Teilnehmer importiert.“; erst der Listen-Hinweis „Polly (Nina Noll, 2 Meldungen)“ erscheint.
  - Wechsel ED↔DK in gleicher LK fragt nicht nach. Das ist so entschieden und steht im Handbuch.
- **V4 Termin anlegen:**
  - Der Dialog sagt nicht, welche PO für das Datum gilt. Geprüft: Kein Text und kein Tooltip im Dialog enthält
    „Prüfungsordnung“ oder „PO“, auch nicht nach Eingabe von 08.01.2027. Das steht erst unter „Hilfe → PO Stand“.
  - Ein vergangenes Datum wird ohne Hinweis angenommen.
  - Den Freitag erfährt sie erst im Reiter „Zeitplan“. Dort ist der Hinweis bei Standard-Start 09:00 sofort
    sichtbar, gut.
  - Er fehlt aber in der Meldung „Zeitplan erstellt … keine Überschneidungen“ und beim Zeitplan-PDF. Laut
    Entscheidung nur Hinweis im Reiter Zeitplan, also **bekannt**. Halbe Teilnehmerzahl am Freitag nur im
    Handbuch (entschieden). 50 Starter am Freitag lösen nichts aus.
- **V5 CSV ist streng:**
  - Abgelehnt werden „Dreikampf“, „ed“, „LK 2“, „trümmerfeld“ und auch die Kurzformen des eigenen
    Anmeldeformulars „Trümmer“, „Fläche“, „Behältnisse“.
  - Die Meldungen sind klar („bitte Trümmerfeld, Flächensuche oder Behältnisstrecke eintragen“) und haben einen
    Rat. Für Laien trotzdem eine Hürde, weil die Formularwörter nicht gehen.
- **V6 Formular mit „Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt:** Die Nummer wird still ohne „Täto“ übernommen
  (Yoda: in der Datei `276098100000066`). Kein Hinweis, dass beides angekreuzt war.
- **V8 Dreikampf LK 2 mit zwei Gegenständen über die Maske:** Wer, wie die PO sagt, zwei Gegenstände einträgt und
  sie Trümmerfeld und Fläche zuordnet, bekommt in der Liste „Gegenstände den Suchdisziplinen nicht vollständig
  zugeordnet“ (Kira, Bello DK 2). Gemeint ist: einer der beiden muss für die Behältnisstrecke ein zweites Mal
  eingetragen werden. So ist es seit September 2026 entschieden (historie/2026-09.md, QS-Review 19./20.09.), also
  **bekannt**. Für die Persona ist der Text ohne Handbuch nicht zu verstehen.
- **V7 Gut verständlich:**
  - Ablehnung „mehrere Prüfungen angekreuzt (DK LK 2, Trümmer LK 2) – je Hund sind ein Dreikampf oder bis zu zwei
    verschiedene Einzeldisziplinen möglich“ mit Rat.
  - Hinweis „beim Dreikampf LK 1 nur ein Gegenstand – übernommen „Socke“, nicht übernommen „Ball““.
  - Erneutes Einlesen überspringt alles mit Zusatz „(Trümmer LK 1)“.
  - Nach jedem Import die Rückfrage „Jetzt „Fehlende Startnummern vergeben“?“ mit Vorgabe Ja.
  - Rückfrage „Ummeldung zu spät“ mit Vorgabe Nein.
  - Text des Freitag-Hinweises.

## 4. Was stimmte (nachgezählt)

- **Startnummern:** nach „Fehlende Startnummern vergeben“ in beiden Terminen alle 50 vergeben, keine doppelt, alle
  im Bereich ihrer Prüfung.
- **PO2-Hinweis (neu):**
  - Rex (3 ED), Kira (ED+DK), Paula (Fläche LK 1 und LK 2) und Otto Ost (3 Hunde) richtig gemeldet.
  - Bella/Bela mit gleichem Chip in anderer Schreibweise und zwei ED (erlaubt) richtig ohne Hinweis.
  - „Chip 276 098 …“ = „276098…“ wird erkannt.
  - Hasso/Hasso mit „0“ bei zwei Hundeführern werden nicht verknüpft.
- **Alte PO:** jede Mehrfachmeldung als „In mehreren gemeldet“; Formulare mit zwei Kreuzen abgelehnt („je Formular
  ist nur eine Prüfung möglich“).
- **Formular neue PO** (Werte aus der Datei zurückgelesen):
  - Zwei ED in LK 1 ergeben zwei Teilnehmer: Sammy Trümmer LK 1 mit Socke (Trümmerfeld), Fläche LK 1 mit Ball
    (Flächensuche).
  - Behältnisse LK 2 + Trümmer LK 3 (Vito): Leder für Behältnisse LK 2, Filz für Trümmer LK 3, je aus dem eigenen
    LK-Block. „Kork“ wird als nicht übernommen gemeldet.
  - DK LK 1 (Udo): nur Socke gespeichert, Ball als nicht übernommen gemeldet.
  - Mit Täto-Kreuz wird „Täto ZZ 98765432“ gespeichert.
- **Freitag-Hinweis:** sichtbar bei 09:00 und 11:59, nicht bei 12:00 und 13:00; im Termin 11.12.2026 nie.
- **Zeitplan:**
  - Alle 12 Prüfungen mit 50 Teilnehmern eingeplant (78 Starts, Ende 13:20 bzw. 13:30 bei 3 Richtern à 10 Min.).
  - Für erkannte Hunde keine Überschneidungen, auch nicht bei Rex (3 ED) und Bella (2 ED).
- **Teilnehmerliste** (Übersicht für die Prüfungsleitung, PDF, Text ausgelesen): Alle Meldungen stehen darin, auch
  die doppelte Rocky-Meldung (zweimal) und beide Bello. Die zweite Luna fehlt (F2). Nala und Nero stehen mit
  „000000000000000“ in der Spalte Chip-Nr. Die Folgefehler F1, F2 und F5 sind dort also nicht zu erkennen.
- **Behältnis-Bedarf:**
  - Neu LK 1/2/3: 9/7/10 Meldungen, LK 3 mit separaten Behältnissen 30 Verleitungs-Behältnisse (3 je
    Teilnehmer, PO6), gesamt 49.
  - Alt 10/7/11, LK 3 mit separatem Behältnis 11, gesamt 31. Stimmt mit eigener Zählung je Meldung überein.
  - Gezählt wird je Meldung: Die doppelte Rocky-Meldung (F5) erhöht den Bedarf mit.
- **Etiketten Behältnisse:** 26 (neu) bzw. 28 (alt), gleich der Zahl der Meldungen mit Behältnisstrecke.
- **Weitere PDFs:** Ergebnisliste-Etiketten, Chipliste, leere Ergebnisliste, Übersicht und Zeitplan entstanden
  ohne Fehler.

## 5. Bekannt bzw. entschieden (nicht neu gemeldet)

- Zwei Hunde gleichen Namens ohne Chip bei einem Hundeführer (Lars Lang/Bello, DK 1 und DK 2, beide „folgt“) gelten
  als derselbe Hund. Daraus folgt der Hinweis „Bello (2 Meldungen)“ (Fortschritt.md 16.12.2026, Handbuch:
  „im Zweifel den Chip nachtragen“).
- Ummeldung nur beim Wechsel der LK, nicht bei Art/Disziplin; neu angelegte Teilnehmer ohne Rückfrage.
- Freitag nur als Hinweis im Reiter Zeitplan, Samstag und halbe Teilnehmerzahl nur im Handbuch.
- Kurze Tätowiernummern (unter 8 Ziffern) erkennen keinen Hund (Fortschritt.md 16.12.2026).

## 6. Hypothesen (nicht belegt)

- **H1:** In der alten PO prüft der Zeitplan nur dieselbe Meldung. Kira (DK LK 2 + Trümmer LK 2) stand im
  Termin 11.12.2026 bei 3 Richtern um 12:20 gleichzeitig bei zwei Richtern, ohne Warnung. In der alten PO ist die
  Doppelmeldung selbst schon unzulässig und wird in der Liste gemeldet. Eine eigene Warnung fehlt wohl bewusst; eine
  Entscheidung dazu habe ich nicht gefunden.
- **H2:** Bei F1 zeigt die Ergebniserfassung nach dem Speichern vermutlich „Auch disqualifiziert: …“ (Text aus
  `Fortschritt.md`). Die Meldestelle bzw. der Richter würde die falsche Übertragung dann sehen, aber nicht
  unbedingt verstehen. Über die Oberfläche nicht nachgestellt.
- **H3:** Verschiedene Tätowiernummern mit denselben 8 Ziffern und „Tät.-Nr.“-Schreibweise würden mit einer
  Chipnummer aus genau diesen 8 Ziffern verschmelzen (beide Schlüssel `12345678`). Nur am Schlüssel gesehen, kein
  realistischer Fall gebaut.

## 7. Würde die Persona im Handbuch die Antwort finden?

- **PO2, höchstens 2 Hunde, Erkennung über den Chip:** ja, ausführlich im Kapitel Teilnehmer („Wie das Programm
  denselben Hund erkennt“). Für eine Laiin aber sehr dicht. Platzhalter aus Nullen und „Tätowiernr.“ kommen nicht
  vor; die Liste der erkannten Präfixe würde sie nicht auf ihre Schreibweise beziehen.
- **Ummeldung:** ja, eigener Absatz. Dass vorher die Startnummer-Rückfrage kommt und keine neue Nummer vergeben
  wird, steht nicht da.
- **Freitag:** ja, im Kapitel Zeitplan.
- **„Bereits gemeldet“ beim Import:** Das Handbuch sagt „Wer schon in der Liste steht, wird beim erneuten
  Einlesen nicht doppelt angelegt.“ Dass ein zweiter Hund gleichen Namens dabei verloren geht (F2), findet sie
  nicht.
- **Hundeführer gleichzeitig bei zwei Richtern (F3):** nichts.

## 8. Nicht getestet

- Echte Bedienung mit Maus und Tastatur und Darstellung am echten Bildschirm. Die Dialoge liefen offscreen über
  ihre Prüfmethoden.
- OMA-Import, „Aus anderem Termin importieren“, Web-Version, Ergebniserfassung und Auswertung (nur PO3 auf der
  Datenschicht, siehe F1).
- Bewertungsbögen und das Aussehen der PDFs (nur Seitenzahl und Fehlerfreiheit geprüft, Inhalte nur für Bedarf und
  Etiketten nachgezählt).
- Ein voller Startnummern-Bereich (höchstens 6 Meldungen je Prüfung bei Bereichen à 20), Zahlungen/Quittungen,
  Mittagspause im Verteilen-Dialog (ohne Pause bestätigt), Schriftgrößen.
- Der Plan wurde nur mit 10 Minuten Standarddauer und 10 Minuten Mindestabstand verteilt.
- Wartezeiten: In keinem Lauf fügte „Automatisch verteilen“ eine Wartezeit ein. Ob sie richtig gesetzt werden,
  ist mit diesen Daten also nicht geprüft.
- Teilnehmerliste: nur die Übersicht für die Prüfungsleitung gelesen, nicht der CSV-Export und nicht die Tabelle
  am Bildschirm über alle Spalten.
