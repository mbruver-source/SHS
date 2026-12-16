# UX-Test mit Personas – Desktop mit Handbuch (Gruppe A), Arbeitsstand vom 16.12.2026

Geprüft wurde der Arbeitsstand von `main` am 16.12.2026 (nach „Termin-Dialog zeigt die PO zum Datum, Hinweis bei Chip
und Täto im Formular“, noch ohne neuen Build). Drei Personas haben die Desktopversion **mit Handbuch** benutzt, eine
nach der anderen, jede mit dem echten Programm in einer eigenen Umgebung. Im Mittelpunkt standen die Neuerungen der
Prüfungsordnung ab 01.01.2027. Die Protokolle der Personas stehen unter `personas/E-A.md`, `personas/N-A.md` und
`personas/L-A.md`. Die Schwestertests sind `Bericht-Desktop-B.md` (Desktop ohne Handbuch) und `Bericht-Web.md`.

## 1. Methode

**Personas** (wie im November, erfunden):

| Kürzel | Persona | Erfahrung | Handbuch |
|---|---|---|---|
| E-A | Heinz, 58, Prüfungsleiter seit Jahren | erfahren, kennt das Programm | gezielt nachgeschlagen |
| N-A | Julia, 34, erste Prüfung als Organisatorin | normal | gelesen, wenn unsicher |
| L-A | Gerda, 71, erste Nutzung | Laie | ausgedruckt, oft gelesen |

**Regeln für die Personas:** Sie entscheiden nur nach Bildschirmfotos, Beschriftungen, Meldungen und `docs/HANDBUCH.md`
(dazu `README.md` für die Installation). Quellcode und Projektnotizen durften sie nicht lesen. Jede Persona hat ein
Protokoll mit Ergebnis je Aufgabe (✓ ohne Mühe, ~ mit Mühe, ✗ nicht geschafft), Stolpersteinen, O-Tönen und Noten
geführt.

**Szenario** (16 Aufgaben wie im November, an die neue PO angepasst, in vier Blöcken):
- **Block 1 (16.12.2026):**
  - 0 Installation, nur gedanklich.
  - 1 Erster Start mit „Hilfe → PO Stand“ und der Demo mit „Neue PO vorführen“ bis zum Ende.
  - 2 Termin am Samstag 06.03.2027 mit drei Richtern. Auf dem Zettel stand absichtlich „06.03.2026“.
  - 3 Anmeldeformular.
- **Block 2 (16.12.2026), Meldungen:**
  - 4 Von Hand ein Hund in zwei Einzeldisziplinen und ein Hund mit Platzhalter-Chip.
  - 5 Mitgliederliste (CSV) mit einer verbotenen Mischung DK + ED.
  - 6 Drei ausgefüllte Anmeldeformulare: zwei ED angekreuzt, DK + ED angekreuzt, eine ED.
  - 7 Startnummern.
- **Block 3 (Uhr auf Dienstag 02.03.2027):**
  - 8 Ummeldung vier Tage vorher.
  - 9 Zeitplan mit „Automatisch verteilen…“ und Mittagspause.
  - 9b Probetermin am Freitag 05.03.2027 ab 9:00.
  - 10 Ergebnisse: Tippfehler 65, Abbruch „Fehlverhalten des Hundeführers“ mit Teilbewertung, Disqualifikation mit Grund samt Übertrag auf den zweiten Start, Gleichstand.
  - 10b Korrektur: Disqualifikation zurücknehmen und einem anderen Hund geben.
- **Block 4 (06.03.2027 abends):**
  - 11 Rangliste.
  - 12 PDFs: Bewertungsbogen mit den neuen Verleitungen, Ergebnisliste, Behältnis-Bedarf LK 3.
  - 13 Datensicherung.
  - 14 Neustart.
  - 15 Freies Ausprobieren.

**Steuerung und Umgebung:**
- Das Programm lief mit Qt „offscreen“ (1920×1080) und wurde über ein Steuerwerkzeug bedient: Befehle per Datei, Bildschirmfoto nach jedem Schritt, Textauszug der Fenster.
- Je Persona gab es einen eigenen Benutzer- und TEMP-Ordner. Die Einstellungen lagen in einer INI-Datei statt in der Registry.
- Für Block 3 und 4 wurde die Uhr simuliert (`tools/pruefung/sitecustomize.py` mit `SHS_FAKE_HEUTE`).
- Nach dem Test waren der echte Registry-Schlüssel und der echte Termine-Ordner unverändert (Vergleich vorher und nachher).
- Zwischen den Blöcken hat die Testleitung das Programm über das Werkzeug geschlossen und mit dem neuen Datum gestartet. In Aufgabe 14 hat Gerda selbst geschlossen.

**Abweichungen und Grenzen:**
- **Dateidialog:** Offscreen zeigt Qt seinen eigenen Dateidialog, nicht den von Windows. Aussagen über Startordner, Aussehen und Bedienung des Dialogs sind deshalb nicht übertragbar. Übertragbar ist, was das Programm selbst vorgibt: ohne Nachfrage speichern, Pfad in der Meldung, Dateifilter.
- **Fehler des Steuerwerkzeugs:** Mehrere Stolpersteine waren Fehler des Werkzeugs. Sie sind nachgestellt und hier nicht als Funde gezählt (Liste in Abschnitt 3, letzter Teil). Die Personas haben einige davon erlebt, bevor sie behoben waren. Ihre Noten enthalten diese Erfahrung zum Teil, vor allem bei Heinz in Block 1 und 2.
- **Bildschirmfotos** bleiben lokal, weil sie Benutzerpfade zeigen. Bei Heinz wurden die Bilder der Blöcke 1–2 durch einen Werkzeugfehler überschrieben; dort zählt der wörtliche Bildschirmtext im Protokoll.
- **Thal:** Das abgelehnte Formular (DK + ED) wurde von keiner Persona nachgetragen, weil die Aufgabe keine Antwort des Teilnehmers vorgab.
- **Kira:** Gerda hat Kiras überzählige Meldung auf „Keine Teilnahme“ gesetzt statt sie zu löschen. Die Löschrückfrage hat sie deshalb nicht gesehen.
- **USB-Stick:** In der Umgebung gab es keinen. Die Datensicherung landete auf demselben Rechner.
- **Installation** wurde nur anhand von README und Handbuch durchdacht, nicht ausgeführt.
- **Abgleich:** Jeder Fund ist gegen `OFFEN.md`, `entscheidungen/`, `Fortschritt.md` und `historie/` geprüft. **Beobachtung** ist, was die Personas gesehen haben (Bildschirmtext wörtlich aus den Protokollen). **Prüfung der Testleitung** ist ein Abgleich mit Code oder Handbuch (Datei und Zeile). **Vermutung** ist als solche markiert.

## 2. Ergebnis auf einen Blick

### Noten (1–6)

| Persona | Installation (gedanklich) | Erststart (PO-Info, Demo) | Termin-Ablauf | **Gesamt** | Allein am Prüfungstag? | Nov. |
|---|---|---|---|---|---|---|
| Heinz E-A | 2 | 1–2 | 2 | **2** | Ja | 2 |
| Julia N-A | 2 | 2–3 | 2–3 | **2–3** | Ja, mit Handbuch und Zettel | 2 |
| Gerda L-A | 3 | 2–3 | 3 | **3** | Mit Einschränkung (Korrekturen nur mit Hilfe) | 2–3 |

**Vergleich mit November** (Heinz 2/2/2/2, Julia 2/2/2/2, Gerda 4/2/2–/2–3):
- Heinz bleibt bei 2. Julia und Gerda liegen eine halbe Note schlechter.
- Das Dezember-Szenario war deutlich schwerer: Ein Hund hat zwei Starts, es gibt eine Disqualifikation mit Übertrag und Rücknahme, einen Abbruch mit Teilbewertung, einen Freitagstermin, eine Ummeldung und zweimal einen Uhrwechsel. Die Noten sind deshalb kein direkter Rückschritt.
- **Vermutung:** Der Abstand kommt vor allem aus den neuen Mehrfachstarts eines Hundes (D-A1, D-A4) und aus Begriffen der neuen PO (D-A5).
- Gerdas Installation ist von 4 auf 3 besser geworden.

O-Töne zum Gesamturteil:
- Heinz: „Am Prüfungstag ja. Die Vorbereitung hat ein paar Ecken, aber nichts, woran ich scheitere.“
- Julia: „Am Prüfungstag traue ich mich. Bei Abbruch oder Disqualifikation frage ich aber lieber den Richter.“
- Gerda: „Eintragen kann ich. Aber wenn einer sagt ‚das war der andere Hund‘, dann ruf ich den Heinz.“

### Aufgaben je Persona

Werkzeugbedingte Fehlversuche sind herausgerechnet.

| Aufgabe | Heinz | Julia | Gerda |
|---|---|---|---|
| 0 Installation (gedanklich) | ✓ | ✓ | ~ |
| 1 PO Stand, Demo neue PO | ✓ | ✓ | ✓ |
| 2 Termin anlegen (Datum 2026 auf dem Zettel) | ✓ | ~ | ✓ (durch die Rückfrage) |
| 3 Anmeldeformular | ~ | ~ | ~ |
| 4 Meldungen von Hand (zwei ED, Chip „folgt“) | ✓ | ✓ | ✓ |
| 5 Mitgliederliste, Mischung DK + ED | ✓ | ✓ | ✓ |
| 6 Anmeldeformulare einlesen | ✓ | ✓ | ~ |
| 7 Startnummern und Überblick | ✓ | ✓ | ✓ |
| 8 Ummeldung vier Tage vorher | ✓ | ✓ | ~ |
| 9 Zeitplan Samstag | ✓ | ✓ | ✓ |
| 9b Freitagstermin | ✓ | ✓ | ✓ |
| 10 Ergebnisse | ✓ | ✓ | ✓ |
| 10b Korrektur Disqualifikation | ✓ | ✓ | ~ |
| 11 Rangliste | ✓ | ✓ | ✓ |
| 12 PDFs (Bogen, Ergebnisliste, Behältnisse) | ~ | ~ | ~ |
| 13 Datensicherung | ✓ | ✓ | ~ |
| 14 Neustart | ✓ | ✓ | ✓ |
| 15 Freies Ausprobieren | ✓ | ✓ | ✓ |

Bei 9b haben alle drei die Aufgabe erledigt. Den Verstoß gegen die 12-Uhr-Regel haben sie aber nur über die rote Zeile
erkannt (D-A2). Kein ✗.

## 3. Funde (zusammengeführt, nach Schwere)

„Betroffen“ zählt die Personas, die den Punkt selbst erlebt haben. „Bekannt“ heißt: Die Entscheidung oder der Punkt
steht schon in den Projektnotizen; neu ist dann nur der genannte Teil. Überschneidungen mit `Bericht-Desktop-B.md`
sind genannt. **Sicherheitsbezug:** keiner. Julia und Gerda merken an, dass eine Sicherung ohne Passwort die
Teilnehmerdaten unverschlüsselt ablegt, und wünschen einen Satz dazu (D-A21). Die Testleitung stuft das als
Textwunsch ein, nicht als Lücke: Das Programm bietet das Passwort an und erklärt es. Einzelne geringe Punkte nur einer
Persona stehen nur in den Protokollen.

### Erheblich

**D-A1 – Rücknahme einer Disqualifikation: der zweite Start desselben Hundes bleibt still disqualifiziert** · betroffen 3/3 · Aufgabe 10b · Schwere laut Personas mittel (L-A, N-A), gering (E-A); Einstufung der Testleitung erheblich, weil ein falscher Stand unbemerkt in die Ergebnisliste gelangen kann (Gerda hat ihn zuerst gespeichert)
- **Beobachtung:**
  - Beim Disqualifizieren meldet die Statuszeile „14 Teilnehmer gespeichert. Auch disqualifiziert (gleicher Hund): Nr. 103 Sven Sommer (Flächensuche).“
  - Nach der Rücknahme bei Nr. 62 steht nur „2 Teilnehmer gespeichert.“. Nr. 103 bleibt disqualifiziert.
  - Gerda hat das erst im zweiten Anlauf gemerkt: „Wieso ist der Paul da noch rausgeflogen? Ich hab das doch weggemacht!“
  - Julia hat es nur gemerkt, weil sie das Handbuch gelesen hatte: „Beim Setzen sagt er mir Bescheid, beim Zurücknehmen nicht.“
- **Bekannt:**
  - Die Rücknahme gilt bewusst je Start (Fortschritt.md 15.12.2026; [C47](../../entscheidungen/C47-po3-ruecknahme-und-neue-dq-im-selben-speichern.md)).
  - Der Desktop nennt nach einer Rücknahme nur **zurückgezogene** Meldungen desselben Hundes (Fortschritt.md 16.12.2026, „Zweite Runde nach der Verifikation“).
- **Neu:** Für einen **teilnehmenden** zweiten Start fehlt der Hinweis. Wie D-B2.
- **Vorschlag:** In die Statuszeile „Weiter disqualifiziert: Nr. 103 … – dort ebenfalls zurücknehmen?“ oder eine Rückfrage beim Speichern.

### Mittel

**D-A2 – Freitag: Verteilen ab 9:00 endet mit Erfolgsmeldung; beim Anlegen kein Hinweis** · betroffen 3/3 · Aufgabe 9b
- **Beobachtung:**
  - Der Termin-Dialog sagt zum Freitag nichts.
  - Nach „Automatisch verteilen…“ ab 09:00 kommt „… sind eingeplant, und es gibt keine Überschneidungen.“.
  - Den Verstoß nennt nur die rote Zeile über dem Plan: „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“
  - Die weiteren Bedingungen (nur zusammen mit Samstag, halbe Teilnehmerzahl) stehen nur im Handbuch.
  - Heinz: „Erst sagt er ‚alles gut‘, dann steht da rot, dass es gegen die PO verstößt.“
- **Bekannt:** Hinweis statt Sperre, nur im Zeitplan (OFFEN.md, Restpunkte der neuen PO, Marco 15./16.12.2026). Wie D-B3.
- **Neu:** Die Erfolgsmeldung widerspricht dem Hinweis. Beim Anlegen eines Freitagstermins gibt es keinen Satz zur Regel.
- **Vorschlag:**
  - Den Freitagssatz in die Abschlussmeldung des Verteilens und als Startzeit 12:00 vorschlagen.
  - Im Termin-Dialog unter der PO-Zeile bei einem Freitag „Freitag: Beginn frühestens 12:00 Uhr, nur zusammen mit Samstag“.

**D-A3 – Ablageort: Demo-Text und Handbuch Kapitel 14 sagen „fragt“ / „Speichern wählen“, ab Werk wird ohne Nachfrage gespeichert** · betroffen 3/3 · Aufgaben 3 und 12
- **Beobachtung:**
  - Das Anmeldeformular landete ohne Frage im Ordner „Ausdrucke“ des Termins, nicht in „Downloads“.
  - Heinz: „Ich wollte das in Downloads haben, gefragt hat er mich nicht.“
  - Julia: „Ich dachte erst, es hat nicht geklappt.“
  - Gerda fand die Dateien nur über „Ordner zeigen“ wieder; die Meldung zeigt einen sehr langen Pfad.
- **Prüfung der Testleitung:**
  - Die Demo sagt „Normalerweise fragt das Programm, wo die Datei hin soll … mit dem Haken … entfällt die Frage“ (`desktop_demo_schritte.py` Z. 248).
  - Das Handbuch, Kapitel 14 Schritt 2, sagt „Auf „Anmeldeformular (PDF)…“ klicken und „Speichern“ wählen“ (`docs/HANDBUCH.md` Z. 1673).
  - Beides passt nicht zur Voreinstellung.
- **Bekannt:** Die Voreinstellung „Dateien ohne Nachfrage im Ablageort speichern“ = an ist Marcos Entscheidung (historie/2026-11.md, 12.11.2026).
- **Neu:** Demo-Text und Kapitel 14 widersprechen ihr.
- **Vorschlag:** Demo-Satz und Kapitel 14 an die Voreinstellung anpassen (z. B. „Das Programm legt die Datei im Ordner „Ausdrucke“ des Termins ab; „Ordner zeigen“ öffnet ihn.“).

**D-A4 – Zweite Einzeldisziplin desselben Hundes: alles neu eintippen** · betroffen 3/3 · Aufgabe 4
- **Beobachtung:**
  - Für Ronjas Flächensuche mussten alle drei Hund, Halter, Chip (15 Stellen), Rasse, Wurftag und Tollwut erneut eingeben.
  - Gerda ließ beim zweiten Mal Rasse, Wurftag und Tollwut weg, ohne Hinweis des Programms.
  - Heinz: „Jetzt tippe ich die 15-stellige Chipnummer zweimal ab – da vertippt man sich doch!“
- **Abgleich:** In den Projektnotizen nichts gefunden; neu. Wie D-B8. Ein Tippfehler im Chip verhindert die Erkennung als derselbe Hund und damit auch den Übertrag der Disqualifikation (Vermutung, nicht nachgestellt).
- **Vorschlag:** Knopf „Weitere Prüfung für diesen Hund…“ im Teilnehmer-Dialog oder im Kontextmenü, der alles außer Prüfung, Startnummer und Gegenstand übernimmt.

**D-A5 – „Fehlverhalten HF“ (Disqualifikation) und „Fehlverhalten“ (Abbruch) sind verwechselbar** · betroffen 2/3 (N-A, L-A; Demo und Aufgabe 10)
- **Beobachtung:**
  - In der Ergebniserfassung steht in der Liste „disqualifiziert“ „Fehlverhalten HF“, in der Liste „Abbruch“ „Fehlverhalten“.
  - Brunos Zettel sagte „Abbruch wegen Fehlverhalten des Hundeführers“. Julia: „Dauerlob ist doch auch unsportlich? Gut, dass auf dem Zettel ‚Abbruch‘ stand, sonst hätte ich geraten.“
  - Gerda findet im Handbuch, Kapitel 7, „unsportliches Verhalten des Hundeführers“ und keine „Fehlverhalten HF“.
- **Prüfung der Testleitung:** Die Kurztexte kommen aus `shs_core.py` Z. 106 und 121. Die Einträge dahinter heißen „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“ und „Disqualifikation wegen unsportlichen Verhaltens des Hundeführers“.
- **Bekannt:** Die Langtexte folgen der PO (Fortschritt.md 15.12.2026, DQ-Eintrag nach Prüfungsdatum).
- **Neu:** Die Kurzbezeichnungen in der Auswahl weichen davon ab und werden nirgends gegenübergestellt.
- **Vorschlag:** Kurztext „unsportlich (HF)“ für die Disqualifikation. Tooltip mit dem Langtext. Ein Satz in Demo, Hilfe und Handbuch: „Abbruch = Prüfung endet, Teilpunkte bleiben; Disqualifikation = alle Starts des Hundes“.

**D-A6 – Behältnis-Bedarf LK 3: schwer zu finden, und welche Zahl gilt?** · betroffen 3/3 · Aufgabe 12
- **Beobachtung:**
  - Als PDF gibt es die Tabelle nur über „Richter-Bedarf (PDF)…“. Gerda: „Richter? Ich wollte doch Behältnisse.“
  - Für LK 3 stehen 12 (ohne separate Behältnisse) und 21 (mit separaten Behältnissen) da. Julia: „Zehn, zwölf oder einundzwanzig – was stelle ich jetzt hin?“
- **Prüfung der Testleitung:**
  - Das Handbuch sagt „Ohne separate Behältnisse bleibt es bei den zehn Behältnissen der Strecke“ (`docs/HANDBUCH.md` Z. 996). Gemeint sind die zehn Positionen.
  - Die Spalte „gesamt“ zählt für drei Teilnehmer 9 leere plus 3 mit Gegenstand, also 12.
  - Die Rechnung ist richtig, der Satz liest sich wie ein Widerspruch.
- **Bekannt:** die Tabelle selbst (historie/2026-09.md 25.09.2026, PO6 Fortschritt.md 15.12.2026).
- **Neu:** Auffindbarkeit und Wortlaut.
- **Vorschlag:**
  - Knopf „Richter- und Behältnis-Bedarf (PDF)…“.
  - Im Handbuch „zehn Positionen; mit den Gegenständen der Teilnehmer 9 + n Behältnisse“.
  - Unter der Tabelle ein Satz, welche Zeile gilt.

**D-A7 – Import-Meldungen ohne Namen** · betroffen 3/3 · Aufgaben 5 und 6
- **Beobachtung:**
  - Nach dem Einlesen der Formulare steht „3 Teilnehmer importiert. 1 Datei(en) nicht importiert: Anmeldung_Thal.pdf: mehrere Prüfungen …“.
  - Wer übernommen wurde und dass Paul zwei Meldungen bekam, steht nicht da. Julia: „Drei? Ich habe doch nur zwei Formulare durchbekommen. Wer ist denn jetzt drin?“
  - Bei der Ablehnung steht nur der Dateiname, nicht Name und Hund (Gerda: wen soll sie anrufen?).
  - Nach dem CSV-Import sagt „Öfter gemeldet als erlaubt: Kira (Max Moll): DK LK 2, Trümmer LK 2“ nicht, was zu tun ist. Heinz hat gelöscht, Gerda „Keine Teilnahme“ gesetzt.
- **Abgleich:** nicht gefunden; neu.
- **Vorschlag:**
  - Je übernommene Meldung eine Zeile („Paul (Sven Sommer): Trümmer LK 2, Fläche LK 2“).
  - Bei Ablehnung Name und Hund aus dem Formular nennen.
  - Bei „öfter gemeldet“ den Rat „überzählige Meldung löschen“.

**D-A8 – Neuer Termin übernimmt Richter und Angebot nicht; Übernahme aus anderem Termin ohne Verschieben** · betroffen 3/3 · Aufgabe 9b
- **Beobachtung:**
  - Für den Freitagstermin waren Verein, Ort, Verband und Bereiche vorbelegt. Prüfungsleiter, drei Richter, Meldestelle und das Angebot mussten neu getippt werden. Julia: „Wieso merkt er sich den Verein, aber nicht die Richter?“
  - Nach „Aus anderem Termin importieren…“ stehen die drei Teams in beiden Terminen, ohne Hinweis.
  - Die Liste zeigt alle 17 Zeilen vorab angehakt, auch Kira mit „– im Quelltermin nicht erschienen“, obwohl sie abgemeldet war. Der Startbildschirm nennt dieselbe Zeile „+1 abgemeldet“. Gerda: „Ich wollte doch nur drei!“
  - Ein Klick auf den Text einer Zeile setzt keinen Haken, nur das Kästchen oder die Leertaste.
- **Prüfung der Testleitung:**
  - Die Liste reagiert nicht auf Klicks auf den Text (kein eigener Klick-Handler, `desktop_dialoge_termin.py` Z. 250); das ist das Standardverhalten von Qt.
  - Der Vermerk steht in Z. 225.
- **Bekannt:** Vorauswahl und ein einziger Vermerk sind Marcos Entscheidung (historie/2026-10.md, Import-Dialog „nur Vermerk“; Kommentar 18.10.2026).
- **Neu:**
  - Kein „Termin kopieren“ bzw. keine Vorbelegung von Richtern und Angebot.
  - Kein Hinweis „steht auch im Termin …“ bzw. keine Option „verschieben“.
  - Die Wörter „nicht erschienen“ und „abgemeldet“ stehen für denselben Zustand.
  - Ganze Zeile nicht klickbar.
  - „Termin kopieren“ fehlt auch in D-B8.
- **Vorschlag:**
  - Beim Anlegen „Wie Termin … vorbelegen“ (Richter, Prüfungsleiter, Meldestelle, Angebot).
  - Ein Wort für den Zustand („abgemeldet / nicht erschienen“).
  - Wunsch der Personas gegen die bekannte Entscheidung: „keine Teilnahme“-Zeilen nicht vorab anhaken.
  - Zeile per Klick umschaltbar.

**D-A9 – Ummelde-Rückfrage nennt weder Tage noch Zuständigkeit** · betroffen 3/3 · Aufgabe 8
- **Beobachtung:**
  - „Ummeldung zu spät … Trotzdem ändern?“. Heinz: „Richtig, vier Tage vorher ist eigentlich zu spät. Gut, dass er mich erinnert.“
  - Julia: „Darf ich das überhaupt mit Ja beantworten?“
  - Gerda las es als Verbot, klickte erst „Nein“, dann „Ja“: „Wenn die PO das nicht erlaubt, darf ich das nicht.“
- **Bekannt:** die Rückfrage selbst (OFFEN.md, Restpunkte der neuen PO). Wie D-B11.
- **Neu:** der Wortlaut.
- **Vorschlag:** „Nur noch 4 Tage bis zur Prüfung (PO: Ummeldung bis 6 Tage vorher). Mit Zustimmung der Prüfungsleitung trotzdem ändern?“

**D-A10 – Reiter „Übersicht“: „Anzahl benötigter Richter: 1“ und „mindestens 8 Teilnehmer“ verunsichern** · betroffen 3/3 · Aufgaben 1 und 12
- **Beobachtung:**
  - Bei drei Richtern steht „Anzahl benötigter Richter: 1“. Die Rechnung mit 36 Einheiten steht nur im PDF und in der Hilfe.
  - Der Hinweis „mindestens 8 Teilnehmer … Darunter: …“ las Heinz als „meine Prüfung findet nicht statt?“.
  - Die Zahlen sind Starts, nicht Hunde.
- **Bekannt:** Hinweis R18 (historie/2026-11.md, A10) und die Richter-Formel.
- **Neu:** Wortlaut auf dem Bildschirm.
- **Vorschlag:** „Mindestens nötige Richter: 1 (bis 36 Einheiten je Richter)“; „Prüfungen mit weniger als 8 Starts: …“. Starts und Hunde getrennt zählen.

**D-A11 – Anmeldeformular: alter Name im Titel und unverständlicher Satz zu Gegenständen** · betroffen 3/3 · Aufgabe 3
- **Beobachtung:**
  - Titel „SHS-Wettkampf“ und „Spürhundesport Regelwerk“.
  - Der Satz zu den Gegenständen („bei zwei derselben LK in der Reihenfolge oben“, „DK: alle Felder, in LK 1 nur das erste“) war allen unklar. Heinz: „Dreikampf LK 1 ‚nur das erste‘ – das versteht kein Teilnehmer.“
- **Prüfung der Testleitung:** Die Texte stehen in `pdf_export.py` (um Z. 2265, 2431, 2605).
- **Vermutung:** Der Titel stammt aus der Word-Vorlage des Vereins (historie/2026-09.md, „Anmeldeformular_SHS-Wettkampf.docx“).
- **Abgleich:** Keine Entscheidung zum Titel gefunden.
- **Vorschlag:** Titel „Anmeldung zur Prüfung (VDH PO-SHS)“. Den Gegenstands-Satz mit einem Beispiel schreiben.

### Gering

**D-A12 – Demo: Wahl der neuen PO kommt spät, einiges bleibt unerklärt** · betroffen 3/3 · Aufgabe 1
- „Neue PO vorführen“ wird erst im letzten Absatz der Einführung erklärt, während der Countdown läuft. Gerda: „Gut, dass ich bis unten gelesen hab, sonst wär das einfach losgelaufen.“
- Frieda (Behältnisse LK 2) ist in der Auswertung ohne Erklärung disqualifiziert (3/3). Prüfung der Testleitung: `demo_daten.py` Z. 80 setzt `"status": "dq"` ohne Grund; die Zelle zeigt dann „ja“.
- Behältnis-Bedarf und neue Verleitungen werden in Schritt 13 nur erwähnt, nicht gezeigt (E-A, N-A).
- Der Ordnername der Demo trägt das heutige Datum, die Termindatei das Prüfungsdatum 02.01.2027 (N-A).
- „HF“, „Strg+N“ und „Entf“ sind für Gerda unerklärt.
- **Vorschlag:**
  - Wahl alte/neue PO an den Anfang, Countdown erst danach.
  - Frieda einen Grund geben.
  - Übersicht und einen Bewertungsbogen kurz zeigen.

**D-A13 – Datum in der Vergangenheit: die PO-Zeile warnt nicht sichtbar** · betroffen 3/3 · Aufgabe 2
- **Beobachtung:**
  - Heinz und Julia haben den Tippfehler am Satz „Es gilt die bisherige Prüfungsordnung (bis 31.12.2026).“ erkannt.
  - Gerda nicht; sie wurde von der Rückfrage beim Speichern gerettet.
  - Julia: „Wenn ich nicht auf die PO geachtet hätte, hätte ich einen Termin vom letzten Frühjahr angelegt.“
- **Bekannt:** So umgesetzt (Fortschritt.md 16.12.2026, Meldestelle V4: Rückfrage vor dem Speichern, Vorgabe „Nein“). Hat funktioniert.
- **Wunsch:** „liegt in der Vergangenheit“ schon direkt unter dem Feld.

**D-A14 – Löschrückfrage nennt nur den Namen und sagt „unwiderruflich“** · betroffen 2/3 (E-A, N-A; Gerda hat nicht gelöscht) · Aufgabe 5
- „Teilnehmer „Moll, Max“ inklusive erfasstem Ergebnis wirklich unwiderruflich löschen?“ bei zwei Zeilen Moll. Julia: „Welchen Moll denn? Und unwiderruflich – hilfe!“
- Die anschließende Frage beim Beenden nennt nicht, wer gelöscht wurde.
- **Bekannt:** Die Hilfe sagt seit 03.11.2026 „Papierkorb“ statt „unwiderruflich“ (historie/2026-11.md, A9 X14).
- **Neu:** Die Rückfrage im Programm sagt es weiter. Dass sie nur den Namen nennt, steht auch in D-B1.
- **Vorschlag:** „Meldung Moll, Max – Kira, Trümmer LK 2 löschen? (Rückgängig ist möglich.)“

**D-A15 – Disqualifizieren löscht vorhandene Punkte ohne Rückfrage** · betroffen 3/3 · Aufgabe 10b
- Fips' 47/33 waren nach der Disqualifikation ohne Frage weg. Wer die Disqualifikation versehentlich setzt, muss die Punkte vom Richterzettel neu eintippen.
- **Abgleich:** Im Web werden verworfene Punkte gemeldet (Fortschritt.md 16.12.2026); für den Desktop nichts gefunden; neu.
- **Vorschlag:** kurze Rückfrage, wenn Punkte da sind, oder wie im Web eine Meldung.

**D-A16 – Übertrag der Disqualifikation leicht zu übersehen** · betroffen 1/3 (E-A) · Aufgabe 10
- Der Satz „Auch disqualifiziert (gleicher Hund): Nr. 103 …“ steht nur in der Statuszeile. Gleichzeitig kam die Fehlermeldung zu Lottes 65 Punkten und lenkte ab.
- **Abgleich:** nicht gefunden; neu.
- **Vorschlag:** auch in eine Meldung.

**D-A17 – „Teilnehmer“ zählt Meldungen** · betroffen 3/3
- Der Kopf zeigt „16 Teilnehmer“ bei 14 Hunden und 13 Personen. Julia: „Teilnehmer oder Starts? Für die Gebühren muss ich das wissen.“
- **Abgleich:** nicht gefunden; neu.
- **Vorschlag:** „16 Meldungen (14 Hunde)“.

**D-A17a – Zweiter Start eines Hundes und Hundeführer mit zwei Hunden sind in der Teilnehmerliste nicht markiert** · betroffen 3/3 · Aufgaben 1 und 7
- Ida in der Demo, Ronja und Paul im Termin stehen zweimal ohne Vermerk; Hanna Haller mit Bello und Luna ebenso. Heinz: „Woran sehe ich denn, dass es erkannt hat?“
- Der Zeitplan hat beides richtig behandelt (3/3): die zwei Starts von Ronja und Paul nie gleichzeitig, Bello und Luna nacheinander.
- **Abgleich:** nicht gefunden; neu.
- **Vorschlag:** grauer Hinweis in „Anmerkungen“ („2. Start dieses Hundes: Nr. 101“, „Hundeführerin mit zwei Hunden“).

**D-A18 – Ergebnisliste ohne Hundenamen** · betroffen 3/3 · Aufgabe 12
- Kopfzeile Platz, Start-Nr., Name, Gesamtpunkte, Wertnote. Haller und Probst stehen je zweimal ohne Unterscheidung.
- Abgleich: keine Entscheidung gefunden; neu.
- **Vorschlag:** Spalte „Hund“.

**D-A19 – Zeitplan: Reihenfolge im Block nicht nach Startnummer** · betroffen 2/3 (N-A, L-A) · Aufgabe 9
- **Beobachtung:** Im Block Trümmer LK 2 stehen 62, 63, 61.
- **Prüfung der Testleitung:** Das Handbuch sagt „Innerhalb eines Blocks starten die Teams in der Reihenfolge der Startnummern“ (`docs/HANDBUCH.md` Z. 805).
- **Vermutung:** Das Verteilen hält Ronjas zwei Starts (61 und 101) auseinander und zieht deshalb 61 nach hinten.
- **Vorschlag:** Handbuch-Satz ergänzen oder im Plan kurz begründen.

**D-A20 – Mittagspause: ein Richter kommt für einen einzigen Hund zurück** · betroffen 1/3 (E-A) · Aufgabe 9
- Bernd Berger prüft nach 12:45 nur noch Kira, Clara Christ ist ab 11:40 frei. Heinz: „Das hätte ich zu Clara gelegt.“
- Nur Heinz hat eine Mittagspause bekommen; bei Julia und Gerda endete der Plan um 10:40, das Programm sagte, dass keine nötig ist.
- **Abgleich:** Die Lage der Pause selbst ist umgesetzt (historie/2026-11.md, X1 und B5); die Verteilung um die Pause herum ist neu.
- **Vorschlag:** beim Verteilen Reste vor der Pause auf freie Richter legen.

**D-A21 – Datensicherung: kein Hinweis auf einen anderen Datenträger** · betroffen 1/3 (L-A), Wunsch von N-A · Aufgabe 13
- Die Abschlussmeldung „Sicherung erstellt (2 Termin(e))“ sagt nicht, dass die Datei auf einen USB-Stick oder anderen Rechner gehört. Gerda hielt sich danach für gesichert.
- Die Hilfe-Suche nach „anderen PC“ fand nichts, „Rechner“ schon.
- Kapitel 14 nennt den USB-Stick (Z. 1760).
- Julia wünscht einen Satz zum Passwort bei USB-Sticks (siehe Kopf von Abschnitt 3).
- **Bekannt:** Die Sicherung umfasst immer alle Termine (historie/2026-10.md, Dateiname der Sicherung).
- **Vorschlag:** In der Abschlussmeldung „Kopiere die Datei auf einen USB-Stick; auf dem anderen Rechner „Sicherung wiederherstellen…“.“ Suchbegriffe PC, Computer und Rechner gleich behandeln.

**D-A22 – Kleinigkeiten** (je eine Persona, wenn nicht anders angegeben)
- Startbildschirm: Standard-Knopf bleibt „Neuen Termin anlegen…“, auch wenn ein Termin markiert ist; Enter öffnet ihn nicht (E-A).
- Knopf „Teilnehmerliste aus Excel/CSV übernehmen…“, der Dateifilter zeigt nur *.csv/*.txt (E-A). Der Knopftext ist bewusst so (historie/2026-10.md, N8).
- Hilfe zum Formular-Import: „kreuzen genau eine Prüfung an“ im selben Absatz wie die 2027-Regel mit zwei ED (E-A).
- PO des Termins steht nicht im Kopf des Hauptfensters, nur unter Hilfe → PO Stand (E-A, L-A).
- Abbruch mit Teilbewertung: „177“ in „Gesamtpunkte“ ohne Kennzeichnung (E-A).
- „Bereiche automatisch festlegen“ ist als Standard-Knopf abgeschnitten („ereiche automatisch festlege“) (E-A).
- README: „oben rechts auf „Version …““ – im Startbildschirm gibt es den Knopf nicht (E-A).
- Handbuch Kap. 2: „X.Y.Z“ im Dateinamen nicht erklärt (N-A); Warnung „Gefährliche Datei behalten“, „Assets“ und englische Lizenz schrecken ab (L-A).
- Teilnehmerliste: die Zeile mit „keine Teilnahme“ steht ganz oben; orange „Chip-Nr. fehlt“ und „Gegenstände noch offen“ bleiben nach der Prüfung stehen; graue Hinweise sind blass (L-A).
- Bewertungsbogen: „Richtererwiderung“ und „SHS-R“ unklar; „des Hundeführer“ (L-A, E-A). Vermutung: Wortlaut der PO (`db_verbindung.py`, Verleitungen 2027).
- „Sehr groß“ kaum größer als „Groß“, in der Ergebniserfassung „Sozialverträglichk…“ abgeschnitten (L-A). Nicht dasselbe wie C44 (Zeitplan).
- Schließen ohne Bestätigung „alles gespeichert“ (L-A).
- **Pausen beim zweiten Verteilen leer (E-A-16, nicht nachgestellt):** Heinz fand die Pausen-Haken im zweiten Aufruf von „Automatisch verteilen…“ wieder leer („Hab ich doch eben eingestellt.“). Laut historie/2026-11.md (B5) ist die Pause beim Neu-Verteilen vorbelegt. Beobachtung und Notiz widersprechen sich; bitte nachstellen.
- **Rückfrage Verband/Meldestelle mit Vorgabe „Nein“ (E-A):** Heinz: „Berechtigt, aber wenn ich Enter drücke, bin ich wieder im Formular.“ Laut historie/2026-10.md (K6, 03.10.2026) war „Ja“ vorausgewählt. Das Programm ruft heute `_ja_nein` ohne `vorgabe_ja` auf (`desktop_dialoge_termin.py` Z. 1271), also mit Vorgabe „Nein“. Vermutung: geändert mit der allgemeinen Regel „Vorgabe Nein“ (Docstring von `_ja_nein`, A19c); eine Entscheidung zu dieser Rückfrage wurde nicht gefunden.
- „Hoher Kontrast“ begeisterte Gerda erst in Aufgabe 15 („Warum ist das nicht gleich so?“). Der Tipp im Startbildschirm besteht (`app.py` Z. 1037–1041, historie/2026-10.md, U14); Gerda hat ihn nicht bemerkt.

**Bekannt und hier nicht erneut gezählt:**
- Standard-Prüfungsdauer 10 Minuten (Vorschlagswert, historie/2026-09.md).
- Checkliste ohne automatische Haken (Funktion vom 09.11.2026).
- Startnummern-Frage nach dem Import mit Vorgabe „Ja“ (Marco, Oktober 2026; siehe D-B1).

### Fehler des Steuerwerkzeugs (keine Programmfunde)

Alle nachgestellt bzw. im Werkzeug behoben:
- **DK-Haken per Klick nicht gesetzt (E-A-05):** Der Klick traf rechts neben den kurzen Text. Am Kästchen gesetzt, funktioniert er.
- **Frage „16 ohne Startnummer“ blieb offen (E-A-12):** Das Werkzeug ließ Klicks hinter einem offenen Meldungsfenster zu. Jetzt gesperrt wie im echten Programm.
- **„X am Hauptfenster führt zum Startbildschirm“ (E-A, N-A S14-1):** Zwei Programmläufe teilten sich kurz den Befehlskanal. Nachgestellt: X beendet das Programm direkt.
- **Demo-Erklärfenster fehlte auf Bildern; Startbildschirm über dem Termin-Dialog (L-A, Bild 0063):** Fensterreihenfolge beim Zusammensetzen der Bildschirmfotos.
- **Doppelklick öffnete nichts; Tippen in Tabellenzellen ging verloren:** Das Werkzeug schickte keinen Einzelklick vorweg und aktivierte das Fenster nicht.
- **„Speichern“ im Dateidialog brauchte manchmal zwei Klicks:** Vermutlich das inaktive Fenster.
- **Bildnummern begannen nach einem Neustart wieder bei 0001:** Ältere Bilder von E-A und N-A wurden überschrieben.

## 4. Was gut lief

- **Hilfe → PO Stand:** Von allen sofort gefunden, klar. Heinz: „Klar und knapp, so soll das sein.“
- **PO-Zeile im Termin-Dialog** und die Rückfrage zum vergangenen Datum. Zusammen haben sie den Tippfehler 2026 bei allen dreien abgefangen.
- **Mischung DK + ED wird erkannt:** in der CSV mit „Öfter gemeldet als erlaubt“, im Formular mit klarer Ablehnung und Rat. Zwei angekreuzte ED ergeben richtig zwei Meldungen.
- **Ergebniserfassung:**
  - 65 Punkte sofort rot.
  - Abbruch mit Teilpunkten auf dem Bogen.
  - Übertrag der Disqualifikation auf den zweiten Start.
  - Statusspalte zeigt den gespeicherten Stand.
- **Gleichstand nach Suchpunkten mit Begründung unter der Tabelle.** Heinz: „Früher hätten Haller und Dahl stechen müssen, jetzt entscheidet ein Punkt Suche. Steht sogar dabei, warum.“
- **Startnummern-Bereiche** mit einem Klick, „Fehlende Startnummern vergeben…“.
- **„Automatisch verteilen…“** fragt die Mittagspause gleich mit ab und sagt, wenn keine nötig ist.
- **Neustart:** alles noch da (3/3). Julia: „Puh. Alles da.“
- **Hoher Kontrast** für Gerda: „So! Das kann ich lesen.“

## 5. Neue PO im Urteil der Personas

| Regel | Urteil |
|---|---|
| PO nach Prüfungsdatum (PO Stand, PO-Zeile) | verstanden (3/3) |
| Zwei Einzeldisziplinen je Hund (PO2) | verstanden, Erfassung mühsam (D-A4) |
| Mischung DK + ED verboten | verstanden, gut gemeldet |
| Chip als Erkennung desselben Hundes | verstanden; „folgt“ als Platzhalter wird korrekt nicht verknüpft |
| Disqualifikation gilt für alle Starts (PO3) | Setzen verstanden, Rücknahme fehleranfällig (D-A1) |
| Abbruch mit Teilbewertung (PO4) | verstanden, Begriffe verwechselbar (D-A5) |
| Gründe der Disqualifikation (PO5) | siehe D-A5 |
| Suchpunkte entscheiden, sonst geteilter Platz (PO1) | verstanden (3/3), sehr gelobt |
| Verleitungen auf dem Bogen, Behältnis-Bedarf LK 3 (PO6) | Bogen verständlich; Bedarf schwer zu finden und zu lesen (D-A6) |
| Freitag ab 12:00 | nur über die rote Zeile erkannt (D-A2) |
| Ummeldung bis 6 Tage vorher | erkannt, Rückfrage unklar formuliert (D-A9) |

## 6. Vergleich mit dem November

- **Behoben oder besser:**
  - Mittagspause als Teil des Verteilens; im November brauchten 6/6 Mühe. Diesmal hat nur Heinz eine Pause bekommen (bei den anderen endete der Plan vor 12:00); er fand sie leicht.
  - Gerdas Installation (4 → 3).
  - Gleichstand ohne Stechen mit Begründung.
- **Weiter offen:**
  - „unwiderruflich“ in der Löschrückfrage (D-A14): im November in der Hilfe geändert, nicht in der Rückfrage.
  - Ablageort (D-A3): Die Voreinstellung hat Marco im November entschieden; Demo-Text und Kapitel 14 passen noch nicht dazu.
- **Neu durch die neue PO:** D-A1, D-A2, D-A4, D-A5, D-A6, D-A9, D-A17a.

## 7. Steuerwerkzeug (für künftige Tests)

Das Werkzeug lag im Scratchpad und ist nicht Teil des Repos. Lehren aus diesem Lauf:
- **Klicks:**
  - Klicks hinter modalen Fenstern sperren.
  - Vor Klick, Tippen und Taste das Fenster aktivieren.
  - Doppelklick mit vorherigem Einzelklick.
  - Ankreuzfelder am Kästchen anklicken.
- **Bildschirmfotos:**
  - Fenster nach Tiefe der Elternkette sortieren.
  - Bildnummern nach einem Neustart fortsetzen.
- **Neustart:** Nie neu starten, solange der alte Lauf noch Befehle liest; vor dem Start `beendet.txt` abwarten.
- **Stabile Kennungen:** Fenster- und Knopfnummern über den C++-Zeiger (`shiboken6.getCppPointer`) vergeben.
- **Uhr:** über `tools/pruefung/sitecustomize.py` mit `SHS_FAKE_HEUTE`. Das Programm nutzt `datetime.date.today()`, kein `QDate.currentDate`.
