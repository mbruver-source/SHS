# UX-Test 2026-12 – Protokoll Persona L-B (Werner, 66), ohne Handbuch

Arbeitsstand nach Commit 7f68648 (der Knopf zeigt noch „Version 1.0.65“, weil nicht gebumpt). Methode, Grenzen und
Einordnung der Funde (bekannt/neu): [Bericht-Desktop-B.md](../Bericht-Desktop-B.md). Das Protokoll stammt von der
Persona selbst und ist bis auf Pfade unverändert.

Programmversion laut Knopf oben rechts: „Version 1.0.65“. Testtag simuliert: 16.12.2026, später 02.03.2027 und 06.03.2027.
Bildschirmfotos (Verweise „Bild LB_…“) liegen nur lokal, siehe [Bericht-Desktop-B.md](../Bericht-Desktop-B.md), Abschnitt 1.

## 1. Aufgaben-Übersicht

| Nr | Aufgabe | Ergebnis | Fehlversuche | Hilfe im Programm nötig? | Kommentar |
|---|---|---|---|---|---|
| 0 | Installation (gedanklich) | ✓ | 0 | – | Website erklärt „Assets“, die Browser- und Windows-Warnungen und verweist auf eine Kurzanleitung mit großer Schrift. Updates über „Version …“ oben rechts. Würde ich mit der ausgedruckten Kurzanleitung schaffen. |
| 1 | Erster Start, neue PO, Demo | ~ | 0 | ja | „Hilfe → PO Stand“ sagt nur, welche Ordnung gilt, nicht was sich ändert; das musste ich mir aus der langen Hilfe und der Demo „Neue PO vorführen“ zusammensuchen. Demo bis zum Ende angesehen, Lesezeit reichte. |
| 2 | Termin anlegen (mit Tippfehler) | ~ | 1 | nein | Den Tippfehler 2026 hat erst die Rückfrage „Datum in der Vergangenheit“ beim OK gezeigt. Danach kam noch eine Rückfrage wegen Verband/Meldestelle, die ich ausgefüllt habe. „Bereiche automatisch festlegen“ ging gut. |
| 3 | Anmeldeformular | ✓ | 0 | nein | Ausdrucke/Export → „Anmeldeformular (PDF)…“, wurde gleich ohne Rückfrage gespeichert. |
| 4 | Zwei Telefon-Meldungen | ~ | 0 | nein | Vogt als zwei Teilnehmer angelegt. Wolf habe ich mit DK und Fläche eingetragen: Beim OK kam **kein Meldungsfenster**, nur unten eine rote Hinweiszeile und Warndreiecke (im Nachtest belegt). Die habe ich erst nach dem CSV-Import bemerkt und danach die Fläche gelöscht. |
| 5 | Mitgliederliste (CSV) | ✓ | 0 | nein | Gelesen und eingespielt; 17 übernommen, 3 nicht angebotene LK 3/Behältnisse LK 2 abgelehnt, Kira (DK+Trümmer) gemeldet. Die Meldung ist sehr lang und hat ein gelbes Warndreieck (Bild LB_A05_import). |
| 6 | Formulare (PDF) | ✓ | 0 | nein | Mehrere PDFs auf einmal eingelesen. Sommer wurde abgelehnt (mit Grund), ich habe ihn von Hand als DK LK 1 angelegt. Hinweis zu Thiel „Chip-Nr. und Täto-Nr. beide angekreuzt“. |
| 7 | Startnummern, Tausch, Absage, Mängel | ✓ | 0 | nein | Nummern vergeben, Albers/Otto getauscht, Pohl auf „Keine Teilnahme“ gesetzt, Kira-Trümmer gelöscht. Hahn mit zwei Hunden ohne Warnung (richtig). Ulrich „folgt“ fällt in den Anmerkungen auf. |
| 8 | Nachmeldung Xander | ✓ | 0 | nein | Neu angelegt, „Fehlende Startnummern vergeben…“ → 104, die anderen Nummern blieben unverändert. |
| 9 | Zeitplan + PDF | ✓ | 0 | nein | Automatisch verteilt, mit Mittagspause. Weil alles vor 12 Uhr fertig ist, wurde keine Pause eingefügt; das erklärt die Meldung. Plan selbst nachgeprüft: keine Doppelbelegung. PDF erzeugt. |
| 9b | Freitagstermin | ~ | 0 | nein | Alles noch einmal eingetippt. Der Freitagshinweis stand nur als kleine rote Zeile über dem Zeitplan; die Meldung nach dem Verteilen sagte „keine Überschneidungen“ und nichts zum Freitag. |
| 10 | Neustart 02.03., Roth ummelden | ~ | 1 | nein | Alles war noch da. Die Ummeldung über „Bearbeiten“ ergab die Rückfrage „Ummeldung zu spät“ → zuerst Nein. Das neue PDF legte zwei zusätzliche Meldungen an; die musste ich laut Meldung wieder löschen und dann die alten ändern (Ja). Danach war der Zeitplan rot und ich habe neu verteilt. |
| 11 | Ergebnisse Teil A + B | ~ | 1 | nein | Eintippen ging mit Tab gut. Rotes Feld bei Roth „41“ (höchstens 40), von mir auf 40 gesetzt. Abbruch „Fehlverhalten“ und Disqualifikation „Sozialverträglichkeit“ über die Liste gewählt; die Übertragung auf Pauls Fläche stand in der Statuszeile. Bei der Rücknahme musste ich beide Starts einzeln zurücksetzen. |
| 12 | Rangliste | ✓ | 0 | nein | Sieger: DK LK 1 Albers (259), DK LK 2 Dietz (267), Trümmer LK 1 Maier (93), Trümmer LK 2 Brandt (93), Behältnisse LK 1 Engel (97), Fläche LK 1 Conrad **und** Hahn/Emil (je 90, geteilter Platz 1, danach Platz 3), Fläche LK 2 Fuchs (80). Gleichstand mit Entscheid: Trümmer LK 1 Hahn vor Vogt (je 80, Suche 50 zu 44). Beides steht verständlich unter der Tabelle (Bild LB_A12). |
| 13 | Ausdrucke | ✓ | 0 | nein | Ergebnisliste, 24 Bewertungsbögen und Etiketten ohne Probleme erzeugt. |
| 14 | Sicherung + Neustart | ~ | 0 | nein | Sicherung ohne Passwort, als ZIP im vorgeschlagenen Ordner. Beim Schließen kam „Beenden nach dem Löschen“ (erschreckend). Nach dem Neustart war alles da. |
| 15 | Freies Ausprobieren, Hilfe | ✓ | 0 | ja | Große Schrift (gut). Reiter Übersicht: erschreckender Hinweis „mindestens 8 Teilnehmer nötig“. In der Hilfe nach „Freitag“ gesucht (2 Treffer). |

## 2. Stolpersteine

**F1 – Verbotene Kombination bei der Eingabe von Hand: nur eine unauffällige Zeile, kein Meldungsfenster** – Schwere: mittel – Wo: Teilnehmer → „Teilnehmer hinzufügen…“, Aufgabe 4
- Beobachtung (A4): Wanda Wolf mit Susi eingetragen, zuerst „DK LK 1“, danach ein zweiter Teilnehmer „Fläche LK 1“ mit derselben Chip-Nr. 276098100000301. Beim OK kam kein Meldungsfenster und keine Rückfrage. Die Spalte Anmerkungen blieb leer (Zellentipp: nichts), auch „Bearbeiten“ + OK brachte kein Fenster. Bemerkt habe ich es erst nach dem CSV-Import (A5), an der roten Zeile unten und den Warndreiecken am Hundenamen (Bild LB_A05): „Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine Mischung. Anders gemeldet: Kira (Gina Graf, 2 Meldungen), Susi (Wanda Wolf, 2 Meldungen).“
- Beobachtung (Nachtest am Ende im Freitagstermin, erfundener „Theo Test“ mit „Testo“, DK LK 1 + Fläche LK 1, gleiche Chip-Nr.): Direkt nach dem zweiten OK erschien die Zeile „Hinweis: … Anders gemeldet: … Testo (Theo Test, 2 Meldungen). Die betroffenen Zeilen sind mit einem Warndreieck markiert (Hund bzw. Nachname).“ Ein Meldungsfenster kam auch hier nicht. Der Hinweis erscheint also sofort, aber nur als Zeile unter der Tabelle.
- Vergleich: CSV- und PDF-Import melden die Mischung dagegen in einem Fenster bzw. lehnen das Formular ab (Sommer).
- O-Ton Werner: „Das Programm hat einfach gespeichert. Ich dachte, dann ist das erlaubt. Die rote Zeile ganz unten habe ich nicht gesehen, ich habe ja auf das Fenster geschaut.“
- Vorschlag: Beim OK fragen: „Susi ist schon im Dreikampf gemeldet. Dreikampf und Einzeldisziplin zusammen sind nicht erlaubt – trotzdem speichern?“

**F2 – Ummeldung: Umweg über Import, Löschen und Ändern** – Schwere: erheblich – Wo: Teilnehmer/Formular-Import, Aufgabe 10
- Beobachtung: Beim Bearbeiten erscheint „Ummeldung in eine andere Leistungsklasse laut Prüfungsordnung spätestens 6 Tage vor der Prüfung. Trotzdem ändern?“ (Standard Nein). Ich habe Nein geklickt und dann das neue PDF eingelesen. Das gab „2 Teilnehmer importiert. Derselbe Hund war schon gemeldet – mögliche Ummeldung oder doppelte Meldung. Bei einer Ummeldung im Reiter „Teilnehmer“ erst die neu eingelesene Meldung löschen, dann die alte auf die neue Prüfung ändern“. Danach stand Flocke 4-mal in der Liste („Flocke (Rita Roth, 4 Meldungen)“). Ich habe zwei gelöscht und die zwei alten geändert, beide Male mit der Ummeldefrage. Danach zeigte der Zeitplan „Überschneidungen (3 Team(s)) Nr. 21 Dietz: 10:30 Anna Abel, 10:40 Clara Cramer …“, also Teams, die ich gar nicht angefasst hatte.
- O-Ton: „Warum liest das Programm das Formular erst ein, wenn ich es dann wieder löschen soll? Und darf ich das jetzt oder nicht – die Frage klingt wie verboten.“
- Bilder: LB_A10_ummeldung, LB_A10_zeitplan (rote Zeilen mit Warndreieck bei DK LK 2).
- Vorschlag: Beim Import direkt anbieten „Als Ummeldung übernehmen?“. In der Ummeldefrage sagen, wer das entscheidet (z. B. „Entscheidung der Prüfungsleitung“). Nach der Änderung einen Hinweis geben, dass der Zeitplan neu verteilt werden sollte.

**F3 – Löschfrage nennt nicht die Prüfung** – Schwere: mittel – Wo: Teilnehmer → Löschen, Aufgaben 4, 7, 10
- Beobachtung: „Teilnehmer „Wolf, Wanda“ inklusive erfasstem Ergebnis wirklich unwiderruflich löschen?“. Frau Wolf hatte zwei Zeilen; in der Frage steht nicht, dass nur „Fläche LK 1“ gelöscht wird. Bei Roth (4 Zeilen) war es genauso.
- O-Ton: „Unwiderruflich! Ist Frau Wolf jetzt ganz weg?“ Ich habe erst nach langem Zögern Ja geklickt.
- Vorschlag: „… Wolf, Wanda – Susi, Fläche LK 1 (Nr. …) löschen? Die Dreikampf-Meldung bleibt.“

**F4 – Freitag: Hinweis leicht zu übersehen und unvollständig** – Schwere: mittel – Wo: Zeitplan, Aufgabe 9b
- Beobachtung: Beim Anlegen des Termins am 05.03.2027 kam kein Hinweis. Nach „Automatisch verteilen“ meldete das Programm nur „Alle 7 Prüfungen mit 17 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“ Der Plan beginnt trotzdem um 09:00. Nur eine kleine rote Zeile über den Spalten sagt: „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“ (kein Tooltip). Laut Hilfe gilt außerdem „nur zusammen mit Samstag und mit halber Teilnehmerzahl“; davon stand im Zeitplan nichts (Bild LB_A09b).
- O-Ton: „Die Meldung sagt ‚keine Überschneidungen‘, also ist alles gut? Die rote Zeile hätte ich fast übersehen.“
- Vorschlag: Beim Anlegen eines Freitagstermins die drei Bedingungen nennen. Beim Verteilen 12:00 als Beginn vorschlagen oder in der Erfolgsmeldung darauf hinweisen.

**F5 – „Beenden nach dem Löschen“ erschreckt** – Schwere: mittel – Wo: Programm schließen, Aufgabe 14
- Beobachtung: „Du hast Teilnehmer gelöscht. Nach dem Beenden lässt sich das nicht mehr rückgängig machen. Programm trotzdem beenden?“ mit den Knöpfen „Ja“ und „Nein“, Standard „Nein“ (Bild LB_A14_beenden). In A14 lagen die Löschungen lange zurück (Roth-Doppelmeldungen) und waren gewollt. Dort hat das Neustart-Werkzeug das Programm beendet, bevor ich antworten konnte; die Daten waren danach vollständig. Im Nachtest (zwei Testeinträge gelöscht, dann geschlossen) erschien dieselbe Frage. Auf „Nein“ blieb das Programm einfach offen, ohne Erklärung, wie man etwas rückgängig macht. Beim zweiten Schließen mit „Ja“ wurde es normal beendet. Wer gelöscht wurde, nennt die Frage nicht.
- O-Ton: „Rückgängig? Ich wollte doch löschen. Was ist denn jetzt falsch? Erst mal Nein … und dann? Ich klicke halt doch Ja.“
- Vorschlag: Nennen, wer gelöscht wurde, und die Frage so stellen, dass „Ja“ eindeutig harmlos klingt.

**F6 – „PO Stand“ beantwortet nicht, was sich ändert** – Schwere: mittel – Wo: Menü Hilfe → PO Stand, Aufgabe 1
- Beobachtung: Text: „Prüfungen bis 31.12.2026: VDH-Prüfungsordnung Spürhundesport … Prüfungen ab 01.01.2027: VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS) … Maßgeblich ist das Prüfungsdatum des Termins.“ Die Änderungen stehen in der Hilfe (25.697 Zeichen) verstreut über die Reiter-Abschnitte. Erst die Demo erklärte sie zusammenhängend.
- O-Ton: „Ja schön, aber was ist denn jetzt anders? Das muss ich dem Vorstand sagen können.“
- Vorschlag: Unter „PO Stand“ eine kurze Liste „Was ist neu ab 2027“ (zwei Einzeldisziplinen, kein Stechen, Disqualifikation gilt für alle Starts, Freitag, Ummeldung, Suchzeiten).

**F7 – Hinweis „mindestens 8 Teilnehmer“ taucht erst spät auf** – Schwere: mittel – Wo: Reiter Übersicht, Aufgabe 15
- Beobachtung: „Hinweis: Nach der Prüfungsordnung sind für eine Prüfung mindestens 8 Teilnehmer nötig. Darunter: ED LK 2 (3), DK LK 1 (5), DK LK 2 (3).“ Ich habe ihn erst nach der Prüfung gesehen, an keiner anderen Stelle war er aufgetaucht.
- O-Ton: „Um Gottes willen, war die Prüfung jetzt ungültig?“
- Vorschlag: Den Hinweis auch im Teilnehmer-Reiter oder beim Zeitplan zeigen und erklären, was er bedeutet (Hinweis oder Verbot?).

**F8 – Rücknahme der Disqualifikation nur je Start, ohne Hinweis** – Schwere: gering – Wo: Ergebniserfassung, Aufgabe 11 Teil B
- Beobachtung: Beim Speichern der Disqualifikation stand in der Statuszeile „23 Teilnehmer gespeichert. Auch disqualifiziert (gleicher Hund): Nr. 121 Frank Fuchs (Flächensuche).“ Nach der Rücknahme in Trümmer LK 2 und dem Speichern stand bei der Fläche weiterhin „Sozialverträglichkeit … disqualifiziert“, und es kam kein Hinweis. Außerdem erschien nach diesem Speichern kein neuer Bestätigungstext (anders als beim ersten Speichern mit „23 Teilnehmer gespeichert …“); nur die Spalte Status zeigte „gespeichert“. Bild LB_A11 (Stand nach Teil A).
- O-Ton: „Beim Disqualifizieren macht er beide, beim Zurücknehmen nur einen? Gut, dass ich hingeschaut habe.“
- Vorschlag: Bei der Rücknahme fragen: „Auch die Flächensuche (Nr. 121) wieder freigeben?“

**F9 – Lange gelbe Import-Meldungen** – Schwere: gering – Wo: Formular-Import, Aufgaben 5 und 6
- Beobachtung: Die Meldung „Import abgeschlossen“ ist 500x710 Pixel groß, hat ein gelbes Warndreieck, dreimal fast gleiches „→ Rat: …“ und Fachwörter („DK LK 3“, „Veranstaltungsdaten“) (Bild LB_A05_import). Danach folgt sofort die Rückfrage „21 Teilnehmer haben noch keine Startnummer … Jetzt vergeben?“, und ich wusste nicht, ob noch Meldungen kommen.
- O-Ton: „So viel Text, und dazu das gelbe Warnzeichen – habe ich was kaputt gemacht?“
- Vorschlag: Zuerst eine kurze Zusammenfassung zeigen (17 übernommen, 3 nicht, 1 doppelt), Einzelheiten nur auf Klick.

**F10 – Werte über dem Maximum** – Schwere: gering – Wo: Ergebniserfassung, Aufgabe 11
- Beobachtung: Der Richterzettel hat bei Roth Trümmer Anzeige 41. Das Programm zeigte dazu: „Höchstens 40 Punkte - 41 ist zu hoch und lässt sich so nicht speichern.“ und „Rot umrandet, so nicht speicherbar - bitte korrigieren: Nr. 44 Roth …“. Das ist gut gelöst. Ich habe 40 eingetragen; das war **meine Entscheidung ohne Rückfrage bei der Richterin**, das Programm schlägt nichts vor.
- O-Ton: „Gut, dass es rot wird. Aber was steht denn jetzt richtig da, 40 oder 41? Ich nehme 40.“
- Vorschlag: In der Meldung zusätzlich raten: „Bitte bei der Richterin nachfragen.“

**F11 – Kleinigkeiten (gering)**
- Sicherungsdatei heißt „SHS-Sicherung_2026-12-16_alle-Termine.zip“, obwohl das Programm im Test den 02.03.2027 als Datum hatte. Vermutung: Für den Dateinamen nimmt das Programm ein anderes Datum als sonst, oder es liegt an der simulierten Uhr des Tests.
- Die Demo-Datei heißt „2026-12-16_DEMO-…“, obwohl die Demo-Prüfung am 02.01.2027 ist.
- Ein zweites Zeitplan-PDF heißt „Zeitplan_2027-03-06 (2).pdf“; ich weiß nicht, welches ich drucken soll.
- Die Startnummer-Zeile beim Umstellen der LK lautet „… Ist der Termin schon im Web veröffentlicht, die bisherige Nummer behalten.“ Werner weiß nicht, was „im Web“ heißt.
- Das Wort „ZIP“ in der Sicherung und „SH-R“ auf den Etiketten verstehe ich nicht.
- Der Hinweis „Es gilt die bisherige Prüfungsordnung (bis 31.12.2026).“ unter dem Datumsfeld ist unauffällig; dass ich 2026 statt 2027 getippt hatte, habe ich daran nicht gemerkt.
- Für einen zweiten Termin mit gleichen Daten musste ich alles neu tippen; ein „Termin kopieren“ habe ich nicht gefunden.
- O-Ton dazu: „Lauter Kleinigkeiten, aber jedes Mal stutze ich.“ Vorschlag: Dateinamen mit dem Prüfungsdatum, ältere PDF überschreiben oder fragen, Fachwörter („ZIP“, „Web“, „SH-R“) per Tooltip erklären, „Termin als Vorlage kopieren“.

## 3. Was gut lief

- Die Rückfrage „Das Datum 06.03.2026 liegt in der Vergangenheit. Trotzdem speichern?“ mit Standard „Nein“ hat den Tippfehler abgefangen, und der Dateiname wurde danach mitkorrigiert.
- „Bereiche automatisch festlegen“ und „Fehlende Startnummern vergeben…“ sind ein Knopfdruck; die Nachmeldung bekam 104, und keine andere Nummer hat sich geändert.
- Das Datei-Fenster schlägt gleich „Downloads“ vor, und mehrere PDFs lassen sich auf einmal einlesen.
- Abgelehnte Meldungen werden mit Grund und Rat erklärt, und die Meldung bleibt unter „Letzter Import“ nachlesbar.
- Anmerkungen wie „Chip-Nr. fehlt“ mit Tooltip („Eingetragen ist nur der Platzhalter „folgt““) sind klar.
- Der Startnummer-Tausch läuft über eine Auswahlliste mit Namen und Nummer, ganz einfach.
- „Keine Teilnahme“ lässt die Person in der Liste, und sie wird nicht eingeplant.
- Ergebnisse eintippen mit Tab/Enter geht flüssig; nicht gespeicherte Zeilen sind gelb markiert, zu hohe Werte rot.
- Die Rangliste erklärt Gleichstand und geteilten Platz in einem Satz; dasselbe steht auch in der Ergebnisliste (PDF).
- Die Demo hat genug Lesezeit (Countdown „Weiter (57)“), erklärt ED/DK und zeigt einen Rahmen um die Stelle, an der gearbeitet wird.
- Die große Schrift über „Ansicht → Schriftgröße → Groß“ ist sofort gut lesbar (Bild LB_A15_gross).
- Nach jedem Neustart war alles vollständig da.

## 4. Neue PO aus Sicht der Persona

- **Hilfe → PO-Stand:** Leicht zu finden, sagt aber nur, welche Ordnung gilt, nicht was sich ändert (siehe F6).
- **PO-Zeile und Rückfrage im Termin-Dialog:** Die Zeile „Es gilt die neue/bisherige Prüfungsordnung …“ wechselt sofort mit, ist aber unauffällig. Die einzige Rückfrage zum Datum war „Das Datum 06.03.2026 liegt in der Vergangenheit. Trotzdem speichern?“; sie erwähnt die Prüfungsordnung nicht, hat mich aber gerettet. Eine Rückfrage, die die PO nennt, habe ich nicht gesehen.
- **Zwei Einzeldisziplinen:** Ging beim Eintippen ohne Probleme (zwei Einträge). Beim PDF-Import entstanden zwei Teilnehmer aus einem Formular, und der Zeitplan legte sie nie gleichzeitig. Gut.
- **Verbotene Kombination:** Beim CSV- und PDF-Import im Fenster klar erkannt und begründet. Bei der Eingabe von Hand nur als rote Zeile unter der Tabelle mit Warndreieck, ohne Fenster; die habe ich übersehen (F1).
- **Ummeldung:** Die Frist-Rückfrage ist richtig, aber für mich unklar, ob ich „Ja“ sagen darf. Der Weg über das neue Formular ist umständlich (F2).
- **Freitag:** Der Hinweis existiert, steht aber versteckt und unvollständig da (F4).
- **Disqualifikation mit Grund und Übertragung:** Die Auswahl „Sozialverträglichkeit“ ist einfach, die Übertragung auf die zweite Disziplin desselben Hundes klappt; erwähnt wird sie nur in der Statuszeile.
- **Rücknahme:** Funktioniert, muss aber je Start einzeln gemacht werden, ohne Hinweis darauf (F8).
- **Abbruch „Fehlverhalten“:** In der Liste leicht zu finden. Die Teilpunkte (75) bleiben stehen, und die Auswertung schreibt „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“. Verständlich.
- **Gleichstand/geteilter Platz:** Sehr gut erklärt („teilen sich den Platz“, danach Platz 3). Auch dass bei gleicher Punktzahl die Suchleistung entscheidet, steht in einem Satz.
- **Demo „Neue PO vorführen“:** Für mich die beste Erklärung der neuen PO. Lesezeit ausreichend, 17 Schritte, am Ende wird aufgeräumt.

## 5. Noten

- **Installation: 2** – Die Website nimmt die Angst vor den Warnungen und hat eine Kurzanleitung zum Ausdrucken; „Assets“ und „X.Y.Z“ sind trotzdem fremd.
- **Erststart: 2–3** – Das Startfenster ist übersichtlich und die Demo sehr gut, aber die Frage „Was ändert sich?“ beantwortet das Programm nicht an einer Stelle.
- **Termin-Ablauf: 3+** – Anlegen, Startnummern, Zeitplan und Ausdrucke gelingen fast von selbst. Den leicht übersehbaren Hinweis zur verbotenen Kombination, den umständlichen Ummelde-Weg und die erschreckenden Lösch- und Beenden-Fragen muss man aushalten.
- **Gesamt: 2–3** – Ich habe alles geschafft und nichts kaputt gemacht. An drei, vier Stellen hätte ich allein aber lange gegrübelt.
- **Würdest du den Prüfungstag allein schaffen? Eher ja** – Ergebnisse eintragen, Rangliste und Ausdrucke gehen gut. Bei Sonderfällen (Ummeldung, Rücknahme, Freitag) würde ich lieber jemanden anrufen.

## 6. Werkzeugprobleme (keine Programmfehler)

- Nach dem Schließen einer Meldung trug `tippe #N` den Text manchmal nicht ein (Datumsfeld nach „Datum in der Vergangenheit“, einmal mit „FEHLER: #8 unbekannt“; das Feld Verband zweimal leer). Mit `klick #N` und danach `tippe Text` ging es.
- „FEHLER: Nicht erreichbar: Das Fenster "Startnummern fehlen" liegt davor“: Ich hatte die zweite Meldung nach dem Import nicht erwartet.
- „FEHLER: kein sichtbarer Knopf Weiter“ am Demo-Ende (dort heißt der Knopf „Fertig“).
- `neustart.sh` hat das Programm beendet, obwohl noch die Rückfrage „Beenden nach dem Löschen“ offen war. Das Verhalten der Rückfrage habe ich deshalb im Nachtest beobachtet (siehe F5).
- Die Mehrfachauswahl im Datei-Fenster hat das Werkzeug erledigt. Ob Werner Strg-Klick selbst geschafft hätte, bleibt offen.
- Einmal ging mir der Verlauf durch das Kürzen meiner eigenen Ausgabe verloren (bei A4, nach der zweiten Wolf-Meldung). Deshalb habe ich F1 am Ende im Freitagstermin mit einem erfundenen Testeintrag nachgestellt; der Testeintrag ist wieder gelöscht.
- `status` zeigte durchgehend eine leere „Statuszeile:“, obwohl im Verlauf Statustexte erschienen. Für Aussagen über Bestätigungen habe ich deshalb nur den Verlauf genutzt.
