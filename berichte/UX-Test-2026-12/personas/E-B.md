# UX-Test 2026-12 – Protokoll Persona E-B (Sabine, 45), ohne Handbuch

Arbeitsstand nach Commit 7f68648 (der Knopf zeigt noch „Version 1.0.65“, weil nicht gebumpt). Methode, Grenzen und
Einordnung der Funde (bekannt/neu): [Bericht-Desktop-B.md](../Bericht-Desktop-B.md). Das Protokoll stammt von der
Persona selbst und ist bis auf Pfade unverändert; Bildschirmfotos („Bild EB_…“) liegen nur lokal.

Programmversion laut Knopf: „Version 1.0.65“. Testdatum simuliert 16.12.2026, später 02.03.2027 und 06.03.2027.

## 1. Aufgaben-Übersicht

| Nr | Aufgabe | Ergebnis | Fehlversuche | Hilfe im Programm nötig? | Kommentar |
|---|---|---|---|---|---|
| 0 | Installation (Website) | ✓ | 0 | nein | Download über „Assets“, Setup-EXE, Warnungen „Trotzdem ausführen“, Update über Knopf „Version …“ – klar. Zur neuen PO steht auf der Website nichts. |
| 1 | Erster Start, neue PO, Demo | ~ | 1 | ja (Hilfe durchsucht) | „Hilfe > PO Stand“ sagt nur, WELCHE PO gilt, nicht WAS sich ändert; die Änderungen musste ich in der Hilfe zusammensuchen. Die Demo „Neue PO vorführen“ bis Schritt 17 angesehen, sie erklärt es gut. |
| 2 | Termin anlegen (mit Tippfehler 2026) | ✓ | 1 (gewollt) | nein | Der Tippfehler fiel mir beim Speichern über „Datum in der Vergangenheit“ auf (Nein ist vorausgewählt). Datum korrigiert, die PO-Zeile wechselte auf „neue Prüfungsordnung“. Startnummern-Bereiche automatisch festgelegt. |
| 3 | Anmeldeformular | ✓ | 1 | nein | Zuerst „Leeres Anmeldeformular“ im Formular-Import gedrückt. Die Warnung zu fehlendem Verband/Meldestelle nannte den Weg, also dort nachgetragen und dann unter „Ausdrucke/Export“ erzeugt. |
| 4 | Zwei Telefonmeldungen | ~ | 1 | nein | Für die zweite ED musste ich eine zweite Meldung anlegen und alles neu tippen. Wolf DK + Fläche wurde ohne Rückfrage gespeichert, nur ein Hinweistext unter der Tabelle. Die Fläche-Zeile mit Entf gelöscht. |
| 5 | Mitgliederliste CSV | ✓ | 0 | nein | Alle Schreibweisen richtig erkannt. 3 Zeilen abgelehnt (LK nicht angeboten), dazu der Hinweis auf Graf. Beides klar erklärt. |
| 6 | PDF-Formulare | ~ | 0 | nein | 3 von 4 eingelesen. Sommer (DK+ED) wurde komplett abgelehnt, deshalb alles von Hand abgetippt. |
| 7 | Startnummern und Aufräumen | ✓ | 0 | nein | Vergeben, Tausch per Strg-Klick, „Keine Teilnahme“ bei Pohl und Graf-Trümmer gelöscht ging alles zügig. Ulrich „folgt“ wird zu „Chip-Nr. fehlt“. |
| 8 | Nachmeldung Xander | ✓ | 0 | nein | Er bekam Nr. 104, die anderen Nummern blieben unverändert. |
| 9 | Zeitplan + PDF | ✓ | 0 | nein | Verteilt, eine Pause war nicht nötig (die Meldung erklärt, warum). Selbst nachgeprüft: keine Doppelbelegung. PDF erzeugt. |
| 9b | Freitagstermin | ~ | 0 | nein | Zweiten Termin komplett neu getippt (es gibt keine Kopie). Rote Zeile „Freitagsprüfung: Beginn … frühestens 12:00 Uhr“, trotzdem wurde ab 09:00 verteilt und „keine Überschneidungen“ gemeldet. |
| 10 | Neustart, Ummeldung Roth | ~ | 0 | nein | Daten waren alle noch da. Der Import des neuen Formulars legte Doppel an, die ich nach Anleitung gelöscht habe. Dann die alte Meldung auf LK 1 umgestellt: neue Startnummer automatisch, Warnung „Ummeldung zu spät“. Danach hatte der Zeitplan Überschneidungen und ich habe neu verteilt. |
| 11 | Ergebnisse Teil A + B | ~ | 1 | nein | Eingabe mit Tab/Enter/Strg+S wie in Excel. Die Disq. wurde übertragen und gemeldet. Bei der Rücknahme blieb die übertragene Disq. stehen, die habe ich von Hand zurückgenommen. Den Wert 41 vom Zettel hat das Programm abgelehnt. |
| 12 | Rangliste | ✓ | 0 | nein | Sieger je Prüfung sind klar. Der Gleichstand (Suchleistung) und der geteilte Platz 1 werden unter der Tabelle erklärt. |
| 13 | Ausdrucke | ✓ | 0 | nein | Ergebnisliste, 24 Bewertungsbögen (32 Seiten) und Etiketten erzeugt. Die Bögen lassen sich vorher nach LK auswählen. |
| 14 | Datensicherung + Neustart | ✓ | 0 | nein | ZIP mit beiden Terminen erstellt, ohne Passwort. Beim Schließen kam die Rückfrage „Beenden nach dem Löschen“. Nach dem Neustart war alles da. |
| 15 | Freies Ausprobieren | ~ | 1 | ja (Tastenkürzel) | Strg+A + „Bezahlt umschalten“ ist super. Strg+Z macht „bezahlt“ aber nicht rückgängig. Reiter Übersicht angesehen (Behältnis-Bedarf, Hinweis „mindestens 8 Teilnehmer“). |

## 2. Stolpersteine

**F1 – Ummeldung per Formular-Import: umständlich, und danach eine Falle bei den Startnummern** (Schwere: erheblich; Reiter Formular-Import/Teilnehmer; A10)
- Beobachtung: Nach dem Einlesen von `Meldung_Roth_neu.pdf` kam „2 Teilnehmer importiert. Derselbe Hund war schon gemeldet – mögliche Ummeldung oder doppelte Meldung. Bei einer Ummeldung im Reiter „Teilnehmer“ erst die neu eingelesene Meldung löschen, dann die alte auf die neue Prüfung ändern: Flocke (Rita Roth): neu Trümmer LK 1, schon gemeldet in Trümmer LK 2 …“. Gleich danach fragte das Programm: „2 Teilnehmer haben noch keine Startnummer. Jetzt „Fehlende Startnummern vergeben“?“, und **Ja** war vorausgewählt. Das betrifft genau die zwei Meldungen, die ich laut der Meldung davor löschen soll. Die Löschrückfrage zeigte dann nur „„Roth, Rita“ „Roth, Rita““, ohne Prüfung und ohne Startnummer. Man sieht also nicht, ob man die neuen oder die alten Zeilen löscht.
- Vermutung: Wer schnell Enter drückt, vergibt Nummern an die Doppel. Danach unterscheiden sich neue und alte Zeilen kaum noch, und man löscht womöglich die falschen (mit Zeitplan-Platz).
- O-Ton Sabine: „Erst legt er mir Doppelte an, dann soll ich sie selber wegräumen, und vorher will er ihnen noch Nummern geben? Warum gibt es keinen Knopf ‚Als Ummeldung übernehmen‘?“
- Vorschlag: Beim Import einen Knopf „Ummeldung übernehmen“ anbieten, der die alte Meldung umstellt. Mindestens sollte nach erkannten Ummeldungen keine Startnummern-Rückfrage kommen, und die Löschrückfrage sollte Prüfung und Startnummer nennen.

**F2 – Rücknahme einer Disqualifikation nimmt die übertragene Disqualifikation nicht mit** (Schwere: erheblich; Ergebniserfassung; A11 Teil B)
- Beobachtung: Beim Speichern meldete das Programm: „23 Teilnehmer gespeichert. Auch disqualifiziert (gleicher Hund): Nr. 121 Frank Fuchs (Flächensuche).“ Nachdem ich bei Nr. 62 „nicht disqualifiziert“ gewählt, 50/40 eingetragen und gespeichert hatte, stand bei Nr. 121 weiterhin „Sozialverträglichkeit | disqualifiziert“. Es gab keinen Hinweis.
- Vermutung: Wer nur die Zeile auf dem Richterzettel korrigiert, merkt nicht, dass die zweite Disziplin noch gesperrt ist. Paul hätte in der Fläche kein Ergebnis bekommen.
- O-Ton: „Das Programm hat die Disqualifikation selbst rübergeschoben, dann soll es die auch selbst wieder zurücknehmen, oder wenigstens fragen.“
- Vorschlag: Beim Zurücknehmen fragen: „Die Disqualifikation wurde auch auf Nr. 121 (Flächensuche) übertragen. Dort auch zurücknehmen?“

**F3 – Freitagsprüfung: Warnung und automatische Verteilung widersprechen sich** (Schwere: mittel; Reiter Zeitplan; A9b)
- Beobachtung: Im Reiter Zeitplan stand rot „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“ „Automatisch verteilen…“ plante trotzdem ab 09:00 und meldete „Alle 7 Prüfungen mit 17 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“ Das Feld „Zeitplan-Start“ blieb auf 09:00. Beim Anlegen des Termins (05.03.2027) sagte der Dialog nichts zum Freitag, und der Tooltip auf der roten Zeile war leer. Bild: `EB_A09b.png`.
- O-Ton: „Wenn ihr wisst, dass es erst ab 12 geht, warum plant ihr mir dann ab 9 und sagt ‚alles gut‘?“
- Vorschlag: Bei einem Freitag als Startzeit 12:00 vorschlagen oder vor dem Verteilen fragen, und in der Erfolgsmeldung warnen. Schon im Termin-Dialog neben der PO-Zeile „Freitag: Beginn frühestens 12:00 Uhr“ anzeigen.

**F4 – Verbotene Kombination wird uneinheitlich behandelt** (Schwere: mittel; Teilnehmer-Maske / CSV / PDF; A4–A6)
- Beobachtung: Von Hand (Wolf DK LK 1 + Fläche LK 1) wurde ohne Rückfrage gespeichert, unter der Tabelle stand nur: „Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine Mischung. Anders gemeldet: Susi (Wanda Wolf, 2 Meldungen) …“. Beim CSV-Import (Graf) wurden beide Meldungen übernommen und in der Meldung genannt. Beim PDF-Import (Sommer) wurde die ganze Datei abgelehnt: „Meldung_Sommer.pdf: mehrere Prüfungen angekreuzt (DK LK 1, Trümmer LK 1) …“. Ich musste Sommer komplett mit Adresse und Verband von Hand abtippen.
- O-Ton: „Dreimal derselbe Fehler, dreimal eine andere Reaktion. Bei der PDF hätte ich gern ‚Nur DK übernehmen‘ gehabt statt alles abzutippen.“
- Vorschlag: Einheitlich übernehmen und markieren, beim PDF auswählen lassen, welche Prüfung übernommen wird. In der Maske beim OK kurz fragen.

**F5 – Zweite Einzeldisziplin desselben Hundes: alles doppelt tippen** (Schwere: mittel; Teilnehmer erfassen; A4, A6)
- Beobachtung: Die Maske hat nur ein Feld „Prüfung*“, und der Hinweis lautet „Bei einer Einzeldisziplin gibt es nur einen Gegenstand.“ Für Vogt mit Trümmer + Behältnisse musste ich zwei Mal Name, Verein, Hund, Rasse und Geschlecht tippen. Im Kontextmenü gibt es kein „Weitere Prüfung für diesen Hund“ oder „Kopieren“.
- O-Ton: „In Excel kopiere ich die Zeile und ändere eine Zelle.“
- Vorschlag: Knopf/Kontextmenü „Weitere Prüfung für diesen Hund…“, der die Maske vorbefüllt.

**F6 – PO-Stand beantwortet nicht „Was ändert sich?“** (Schwere: mittel; Hilfe; A1)
- Beobachtung: „Hilfe > PO Stand“ zeigt nur: „Prüfungen bis 31.12.2026: VDH-Prüfungsordnung Spürhundesport … Prüfungen ab 01.01.2027: VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS) … Maßgeblich ist das Prüfungsdatum des Termins.“ In der Hilfe stehen die Änderungen verstreut (Abbruch, Disqualifikation, Stechen, LK 3). Eine Suche nach „Ummeld“, „Freitag“ und „zwei Einzel“ fand in der Hilfe nichts. Gut erklärt ist es erst in der Demo.
- Vorschlag: Unter „PO Stand“ eine kurze Liste „Was ist neu ab 01.01.2027“ (2 ED je Hund, keine Mischung, kein Stechen, Abbruch Fehlverhalten, Disq. für alle Starts, Ummeldung 6 Tage, Freitag ab 12 Uhr, LK 3 Behältnisse) mit Verweis auf die Demo.

**F7 – Startnummern-Rückfrage nach jedem Import, mit Ja als Vorauswahl** (Schwere: gering bis mittel; A5, A6, A10)
- Beobachtung: Nach jedem Import kam „… haben noch keine Startnummer. Jetzt „Fehlende Startnummern vergeben“?“ mit Ja als Vorauswahl. Das ist zu früh, solange noch Meldungen kommen, und bei Ummeldungen gefährlich (siehe F1). Einmal ging meine nächste Eingabe ins Leere, weil die Rückfrage verdeckt offen war.
- Vorschlag: Nein vorauswählen oder „Nicht mehr fragen“ anbieten.

**F8 – Zeitplan nach Ummeldung still kaputt** (Schwere: gering bis mittel; A10)
- Beobachtung: Nach dem Umstellen von Roth auf LK 1 stand Roth automatisch in den LK-1-Blöcken. Die Seitenleiste zeigte „Überschneidungen (4 Team(s)) Nr. 21 Dietz: 10:30 Anna Abel, 10:40 Clara Cramer; Nr. 105 Roth: 10:30 Bernd Berg, 10:40 Bernd Berg …“. Im Reiter Teilnehmer gab es dazu keinen Hinweis. Der Dialog „Automatisch verteilen“ hatte sich die Pausen-Haken nicht gemerkt.
- Vorschlag: Nach einer Änderung, die den Plan betrifft, kurz melden: „Zeitplan hat jetzt Überschneidungen – neu verteilen?“.

**F9 – Escape im Startbildschirm beendet das Programm** (Schwere: gering; A1)
- Beobachtung: Nach dem Aufklappen des Hilfe-Menüs habe ich Esc gedrückt. Die Folge war „[ENDE] Programm beendet (0)“, ohne Rückfrage.
- Vermutung: Esc ging an den Startbildschirm statt ans Menü. Es könnte am Werkzeug liegen („menuezeige“).

**F10 – Kleinigkeiten**
- In der Übersicht steht „Teilnehmer gesamt: 24“, und die Kopfzeile zählt Starts, nicht Personen oder Hunde (Vogt wird doppelt gezählt). Daneben steht „Anzahl benötigter Richter: 2“, obwohl 3 eingetragen sind, und „Hinweis: … mindestens 8 Teilnehmer nötig. Darunter: ED LK 2 (3), DK LK 1 (5), DK LK 2 (3)“. Dieser Hinweis kommt erst ganz am Ende und nicht schon beim Anlegen oder beim Meldeschluss.
- Zwei Knöpfe mit fast gleichem Namen: „Leeres Anmeldeformular (PDF)…“ (Formular-Import) und „Anmeldeformular (PDF)…“ (Ausdrucke/Export).
- Strg+Z macht nur Löschungen rückgängig, nicht „Bezahlt umschalten“ (Knopf „Rückgängig“ ausgegraut).
- In den Spalten Abbruch und Disqualifiziert öffnet ein einfacher Klick nichts, erst Doppelklick oder Leertaste.
- Der Hinweis beim Thiel-Import („Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt – als Chip-Nr. übernommen, bitte prüfen) erscheint später nicht in den Anmerkungen und geht verloren.
- Die Ergebnisliste (PDF) hat keine Spalte Hund.
- Der Name der Sicherungsdatei lautet „SHS-Sicherung_2026-12-16_…“, obwohl das Programm mit Datum 02.03.2027 lief. Vermutung: Das liegt an der simulierten Uhr.
- Kein „Termin kopieren / als Vorlage“ für den Freitagstermin.

## 3. Was gut lief
- Die Website erklärt die Installation in klaren Schritten und mit beruhigenden Worten zu den Warnungen.
- Die Prüfung „Datum in der Vergangenheit“ mit Nein als Vorauswahl hat den Tippfehler sicher abgefangen, und die PO-Zeile wechselt sofort.
- Der CSV-Import versteht „Dreikampf/DK/ED/Einzeldisziplin, 1/LK 1, Trümmer/Trümmerfeld, Fläche/Flächensuche“. Die Importmeldungen sind vorbildlich: Grund, Rat, Kopierknopf und nachlesbar.
- Startnummern: Bereiche je Prüfung, Vergabe mit einem Klick, Tausch per Strg-Klick mit klarer Rückfrage, Nachmeldung ohne Verschiebung.
- Beim Ändern der LK schlägt das Programm sofort eine neue Startnummer aus dem passenden Bereich vor und füllt dafür sogar die Lücke (41).
- Die Warnung „Ummeldung zu spät … 6 Tage“ ist fachlich richtig und lässt sich trotzdem übergehen.
- Die Ergebniserfassung geht wie in Excel (Tab, Enter, Strg+S, Leertaste für Listen). Werte über dem Maximum werden rot abgelehnt und verständlich erklärt.
- Die Disqualifikation wird automatisch auf den zweiten Start übertragen und in der Statuszeile genannt.
- Die Auswertung erklärt Gleichstand und geteilten Platz unter der Tabelle und in der PDF-Liste.
- Strg+A + „Bezahlt umschalten“, Entf zum Löschen und „Keine Teilnahme“ ersparen viele Klicks.
- Datensicherung aller Termine in eine ZIP, und beim Beenden nach Löschungen kommt eine Rückfrage.

## 4. Neue PO aus Sicht der Persona
- **Hilfe → PO-Stand:** Ich sehe korrekt, welche PO gilt, erfahre aber nicht, was neu ist. Für den Vorstand musste ich die Hilfe durchsuchen und die Demo ansehen.
- **PO-Zeile im Termin-Dialog:** Nützlich, man sieht sofort „bisherige“ oder „neue“ PO. Den Datumstippfehler hätte ich allein an der kleinen Zeile aber übersehen; aufgefallen ist er erst durch die Rückfrage „Datum in der Vergangenheit“, und die ist gut.
- **Zwei Einzeldisziplinen:** Das Programm erlaubt und erkennt es (Anmeldeformular, Zeitplan ohne Überschneidung). Die Erfassung von Hand ist aber doppelte Tipparbeit (F5).
- **Verbotene Kombination:** Wird erkannt und erklärt, aber jeweils anders behandelt (Maske: nur Hinweis, CSV: übernommen, PDF: abgelehnt) (F4).
- **Ummeldung:** Startnummer und 6-Tage-Warnung sind top, der Weg über den Formular-Import ist dagegen umständlich und fehleranfällig (F1).
- **Freitag:** Die rote Zeile ist da, aber die Verteilung ignoriert sie und meldet trotzdem „alles in Ordnung“ (F3).
- **Disqualifikation mit Grund und Übertragung:** Sehr gut, mit Grund aus der Liste und automatischer Übertragung samt Meldung.
- **Rücknahme:** Die übertragene Disqualifikation bleibt stehen, ohne Hinweis (F2), das ist gefährlich.
- **Abbruch „Fehlverhalten“:** Gut. Die Teilpunkte bleiben stehen, Status „Abbruch“, in der Auswertung „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“ ohne Platz.
- **Gleichstand/geteilter Platz:** Sehr verständlich. „Bei gleicher Punktzahl entschied die Suchleistung …“ und „… teilen sie sich den Platz“, danach folgt richtig Platz 3.
- **Demo „Neue PO vorführen“:** Die beste Erklärung der neuen PO im ganzen Programm. 17 Schritte, angenehmes Tempo, zeigt 2 ED, Disqualifikation, Abbruch und geteilten Platz. Zu Ummeldung, Freitag und verbotener Kombination sagt sie nichts.

## 5. Noten
- **Installation: 2** – Die Website führt klar durch, für mich kein Problem. Die Warnungen beim ersten Start sind gut abgefedert.
- **Erststart: 2–** – Sofort orientiert, die Demo ist klasse. Abzug, weil „PO Stand“ die Frage des Vorstands nicht beantwortet.
- **Termin-Ablauf: 2–3** – Anlegen, Import, Startnummern, Zeitplan und Ergebnisse gehen flott und wie in Excel. Abzug für Ummeldung, Rücknahme der Disqualifikation, Freitag und die doppelte Erfassung.
- **Gesamt: 2–3** – Ein durchdachtes Programm, das viel abnimmt. Die neuen PO-Sonderfälle haben aber noch Kanten, an denen Fehler unbemerkt durchrutschen können.
- **Prüfungstag allein schaffen? Eher ja** – Ergebniserfassung, Auswertung und Ausdrucke schaffe ich sicher. Bei Disqualifikations-Korrekturen und kurzfristigen Ummeldungen muss man genau hinsehen.

## 6. Werkzeugprobleme (keine Programmfehler)
- `menue Hilfe>PO Stand` scheiterte einmal mit „libshiboken: Internal C++ object (PySide6.QtGui.QAction) already deleted“. Der zweite Versuch ging.
- Nach `menuezeige` + `taste escape` war das Programm beendet (siehe F9). Unklar, ob das am Werkzeug oder am Programm liegt.
- `tippe` direkt nach dem Öffnen eines Dialogs im selben Aufruf: WERKZEUGFEHLER (Nummern noch nicht gültig). Mit neuem `aktiv` ging es.
- `zellentipp` auf ein Ergebnis-Auswahlfeld: „'QLabel' object has no attribute 'model'“.
- `taste f1` im Startbildschirm und `taste ctrl+n` direkt nach einem Reiterwechsel zeigten keine Wirkung. Mit Fokus in der Tabelle öffnete Strg+N die Maske, vermutlich ein Fokusproblem des Werkzeugs.
- `tipp` lieferte auf der roten Freitagszeile und auf dem Prüfungsfeld leere Tooltips, vermutlich gibt es dort keine.
- Durch zwei verdeckt offene Startnummern-Rückfragen liefen zwei Befehlsketten ins Leere, ich habe sie neu ausgeführt.
