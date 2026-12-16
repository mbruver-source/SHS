# W-P1 – Heinz: Prüfungsleiter, Administrator der Web-Version (UX-Test Web, 16.12.2026)

## 1. Kurzfazit
Alle sechs Aufgaben habe ich geschafft, die vierte aber nur mit Kopfrechnen. Am Prüfungstag komme ich in der
Meldestelle allein zurecht. Die Hinweise auf den Bögen sind gründlich, und die Meldungen nach dem Speichern sagen
genau, was passiert ist. Gut gefallen hat mir die Warnung, als ein Richter parallel gespeichert hatte. Gestört hat mich
erstens, dass es im Web keine Platzierung und keine Endpunkte je Klasse gibt; wer in LK 2 Trümmerfeld vorn liegt, musste
ich selbst ausrechnen. Zweitens fehlt auf der Teilnehmerliste eine Zusammenfassung (wie viele bewertet, wie viele
offen). Drittens muss ich nach der Rücknahme einer Disqualifikation den zweiten Start ohne Link von Hand suchen.

## 2. Aufgaben im Überblick
| Aufgabe | geschafft (ja / teilweise / nein) | Aktionen ungefähr | Note (1-5) | Kernsatz |
|---|---|---|---|---|
| 1 Anmelden und Überblick | ja | 10 | 3 | Termin klar erkennbar, aber die Zahlen (bewertet/offen) musste ich selbst zählen. |
| 2 Disqualifikation prüfen | ja | 6 | 2 | Grund steht direkt in der Liste; der Hinweistext erklärt, warum Nr. 37 mit betroffen ist. |
| 3 Rücknahme | ja | 10 | 2 | Sehr gute Meldung nach dem Speichern, aber kein Link zum zweiten Start. |
| 4 Wer gewinnt LK 2 Trümmerfeld? | teilweise | 6 | 4 | Das Web zeigt nur Suche/Anzeige, keine Summe, keinen Platz und keinen Gleichstand. |
| 5 Bogen LK 2 ansehen | ja | 3 | 1 | Verleitungstext steht direkt über den Punktfeldern, gut lesbar. |
| 6 Nr. 12 in der Tabelle (Konflikt) | ja | 6 | 2 | Fremde Änderung wird nicht überschrieben und klar gelb markiert; „Nichts gespeichert.“ im grünen Kasten irritiert. |

Durchschnitt: 2,3

## 3. Verlauf je Aufgabe

### Aufgabe 1: Anmelden und Überblick
- Erwartet: Nach der Anmeldung eine Startseite mit Termin und einer Übersicht „x von y bewertet“.
- Getan: Anmeldeseite „Bitte mit deinem Benutzernamen und Passwort anmelden (vom Administrator erhalten).“ Nach dem
  Anmelden kam ich direkt auf „Teilnehmer“ mit „SHS Probedorf e. V., Probedorf – 06.03.2027“; oben rechts steht
  „Abmelden (heinz)“. Die Liste zeigt 40 Starts mit Kennzeichen („bewertet“, „offen“, „Abbruch“,
  „disqualifiziert (Fehlverhalten HF)“). Gezählt habe ich selbst: 27 bewertet, 8 offen (Nr. 12, 16, 20, 28, 32, 35, 36,
  38), 3 Abbruch (23, 24, 34), 2 disqualifiziert (5, 37). Die Zahl 40 fand ich erst in der Ergebnistabelle
  („40 Teilnehmer in der Tabelle.“). Ein Klick auf „Termin wechseln“ führte zweimal kommentarlos zurück auf die
  Teilnehmerliste. Danach habe ich http://127.0.0.1:6790/ aufgerufen: Die Adresse leitet angemeldet direkt auf
  „Teilnehmer“ weiter, ohne Anmeldeseite.
- Gestutzt: Ich finde keine Zählung „bewertet/offen“ und keinen Filter „nur offene“. Bei „Termin wechseln“ kam keine
  Meldung. Vermutung: Es gibt nur einen veröffentlichten Termin, deshalb leitet die Seite gleich weiter.
- Gut: Datum und Verein stehen auf jeder Seite oben in der Kopfzeile. Die Startseite führt angemeldet gleich zur Arbeit.

### Aufgabe 2: Disqualifikation prüfen
- Erwartet: Grund und Hinweis auf den zweiten Start.
- Getan: In der Teilnehmerliste stehen bei Nr. 5 und Nr. 37 (beide „Eibe, Elke (Nika)“)
  „disqualifiziert (Fehlverhalten HF)“. Auf dem Bogen von Nr. 5 sind Suche 49 und Anzeige 33 ausgegraut. Darunter steht
  „Die Punkte werden zurzeit nicht gewertet und beim Speichern nicht verändert.“; der Grund „Fehlverhalten HF“ ist
  ausgewählt. Der Hinweisblock sagt: „Eine Disqualifikation gilt für alle Starts desselben Hundes bei dieser
  Veranstaltung.“ Der Bogen von Nr. 37 hat leere, ausgegraute Punktfelder und denselben Grund.
- Gestutzt: Auf Nr. 37 steht nicht ausdrücklich, dass die Disqualifikation von Nr. 5 übernommen wurde. Ich habe es nur aus
  dem allgemeinen Hinweistext geschlossen.
- Gut: Der Grund steht schon in der Liste, ein Klick in den Bogen ist dafür nicht nötig.

### Aufgabe 3: Rücknahme
- Erwartet: Häkchen weg, speichern, Hinweis zu Nr. 37.
- Getan: Bogen Nr. 5, Häkchen „Disqualifiziert“ entfernt, dann „Nur speichern“. Meldung:
  „Gespeichert. Nach der Rücknahme bleiben weitere Starts desselben Hundes disqualifiziert: Behältnisse LK 2 (Start-Nr. 37,
  Nika). Bei Bedarf dort einzeln zurücknehmen.“ Danach zeigte der Bogen 49/33, Grund „ohne Grund“, „Status: gespeichert“,
  „Wertnote Trümmerfeld: Gut (G, 82 Punkte)“. Über „Teilnehmer“ habe ich dann Nr. 37 gesucht, das Häkchen entfernt und
  „Nur speichern“ gedrückt. Meldung: „Gespeichert.“, danach „Status: noch kein Ergebnis“. In der Ergebnistabelle steht bei
  beiden „zuletzt heinz, gerade eben (Status)“.
- Gestutzt: Nach dem Entfernen des Häkchens blieben die Punktfelder bis zum Speichern grau, und der Satz „Die Punkte
  werden zurzeit nicht gewertet …“ stand weiter da. Kurz war ich unsicher, ob die 49/33 erhalten bleiben. In der Meldung
  ist „Start-Nr. 37“ kein Link; ich musste zurück zur Liste und den Start suchen.
- Gut: Die Meldung nennt den zweiten Start mit Nummer und Disziplin und sagt, was zu tun ist. Die Punkte von Nr. 5 blieben
  erhalten, der Grund wurde automatisch auf „ohne Grund“ zurückgesetzt. Das Programm hat mir klar geholfen.

### Aufgabe 4: Wer gewinnt LK 2 Trümmerfeld?
- Erwartet: Eine Rangliste je Klasse mit Endpunkten und Platz.
- Getan: In der Ergebnistabelle Filter „Art/LK“ auf „Trümmer LK 2“ gestellt und „Filtern“ gedrückt. Die Tabelle zeigt nur
  Suche/Anzeige je Start: Nr. 5 49/33, Nr. 17 55/30, Nr. 29 50/35, Nr. 39 52/33, Nr. 40 52/33. Es gibt keine Spalte
  „Gesamt“ und keinen Platz. Selbst gerechnet: 17, 29, 39 und 40 haben je 85 Punkte, Nr. 5 hat 82. Nach der neuen PO
  entscheiden die Suchpunkte: 1. Nr. 17 (Suche 55), 2. Nr. 39 und Nr. 40 gemeinsam (je 52, echter Gleichstand),
  4. Nr. 29 (50), 5. Nr. 5. Die Endpunkte je Start stehen nur auf dem einzelnen Bogen („Gesamtpunktzahl Trümmerfeld: 85“).
- Gestutzt: Das Web zeigt weder Platzierung noch Gleichstand. Gerade beim vierfachen Punktgleichstand ist Kopfrechnen
  fehleranfällig. Vermutung: Die Platzierung gibt es nur im Desktop-Programm. Ob die Trümmerfeld-Ergebnisse der
  Dreikämpfer (DK LK 2) hier mitzählen, sagt die Seite nicht; ich habe geraten, dass nicht.
- Gut: Der Filter nach Art/LK funktioniert, die Zahlen sind groß und gut lesbar.

### Aufgabe 5: Bogen LK 2 ansehen
- Erwartet: Den Text der Verleitungen zur neuen PO.
- Getan: Über die Teilnehmerliste den Bogen „Trümmerfeld“ von Nr. 17 geöffnet. Unter „Bewertung Trümmerfeld“ steht als
  erster Satz „5 verschiedene Verleitungen (Spielzeug und/oder Ausbildungsgegenstände)“. Danach folgt die
  Eigengeruchsverleitung: Der SHS-R bestimmt das Versteck, der Hundeführer fasst es etwa 3 Sekunden mit beiden Händen an.
  Ich habe nichts geändert und den Bogen über die Kopfzeile verlassen.
- Gestutzt: nichts. Bewusst habe ich nicht den Knopf „Bogen“ in der Tabelle benutzt. Laut Hinweis
  „‚Bogen‘ speichert zuerst alle Eingaben der Tabelle“, und ich wollte nichts speichern.
- Gut: Der Text steht direkt über den Punktfeldern und ist gut lesbar.

### Aufgabe 6: Nr. 12 in der Tabelle (Dreikampf LK 3)
- Erwartet: Speichern, „Gespeichert“.
- Getan: In der Ergebnistabelle nach Start-Nr. 12 gefiltert, im Trümmerfeld 48 und 32 eingetragen, gewartet. Inzwischen
  hatte ein Richter am Tablet gespeichert. Dann „Alle speichern“ gedrückt. Ganz oben steht im grünen Kasten
  „Nichts gespeichert.“, darunter im roten Kasten: „Bei 1 Teilnehmer wurde inzwischen von jemand anderem etwas geändert;
  diese Werte wurden NICHT überschrieben (gelb markiert, die Tabelle zeigt den aktuellen Stand).“ Die Zeile von Nr. 12 ist
  gelb und zeigt 50/34, darunter: „Start-Nr. 12, Lerche, Lutz: Trümmerfeld wurde inzwischen von jemand anderem geändert
  (aktuell Suche/Anzeige: 50/34) - Ihre Eingabe 48/32 wurde nicht gespeichert.“ Der Status zeigt „zuletzt richter_d,
  gerade eben (Trümmerfeld)“. Nach Rücksprache bestätigt der Richter, dass seine Werte 50/34 gelten. Ich habe deshalb
  nichts weiter gespeichert und mich dann über „Abmelden (heinz)“ abgemeldet; es erschien wieder die Anmeldeseite.
- Gestutzt: „Nichts gespeichert.“ steht in einem grünen Kasten, also in der Farbe, die sonst „Gespeichert.“ hat. Auf den
  ersten Blick sah das nach Erfolg aus. Nach dem Abmelden kam keine Bestätigung wie „Sie wurden abgemeldet“.
- Gut: Die fremde Eingabe wurde nicht überschrieben. Ich sehe meine verworfene Eingabe und den aktuellen Stand
  nebeneinander und weiß, wer zuletzt gespeichert hat. Hätte ich 48/32 gebraucht, wüsste ich, was ich nochmals
  eintragen muss.

## 4. Übersichtlichkeit der Web-Oberfläche (Laptop, Desktop-Breite)
- Orientierung: 2 – Die Kopfzeile mit „Teilnehmer“, „Ergebnistabelle“ und „Termin wechseln“ ist klar. Es fehlt eine
  Übersicht mit Zahlen zum Stand des Tages.
- Beschriftungen und Begriffe: 2 – Fachbegriffe stimmen. Abkürzungen wie „Verletzung HF“ werden erklärt. „DK“ wird nicht
  erklärt, ist mir aber bekannt.
- Lesbarkeit/Bedienbarkeit am Gerät: 2 – Große Punktfelder. Die Tabelle muss auch am Laptop waagerecht gescrollt werden,
  um „Disqualifiziert“, „Abbruch“ und „Status“ zu sehen; die Namensspalte bleibt dabei stehen, das ist gut.
- Rückmeldungen: 2 – Nach jedem Speichern kommt eine klare Meldung, die Konfliktmeldung ist vorbildlich. Abzug für das
  grüne „Nichts gespeichert.“ und den fehlenden Hinweis beim Abmelden.
- Vertrauen: 2 – „Angezeigt ist der gespeicherte Stand.“ und „zuletzt …, gerade eben“ geben Sicherheit. Die fehlende
  Rangliste zwingt mich, für die Siegerehrung anderswo nachzusehen.

## 5. Funde
- F1 Keine Platzierung/Endpunkte im Web – Aufgabe 4 / Ergebnistabelle – stört – Beobachtung: Die Tabelle hat nur die
  Spalten „Suche (0-60)“, „Anzeige (0-40)“, „Bogen“; Summe und Platz fehlen. „Gesamtpunktzahl Trümmerfeld: 85“ steht nur
  auf dem einzelnen Bogen. Vermutung: Die Platzierung gibt es nur im Desktop-Programm. Wunsch: Je Art/LK eine
  Gesamtspalte und eine Platzierung, Gleichstand gekennzeichnet (z. B. „2. (geteilt)“).
- F2 Kein Zählstand auf der Teilnehmerliste – Aufgabe 1 / Teilnehmer – stört – Beobachtung: Nur Einzel-Kennzeichen
  („bewertet“, „offen“); keine Zeile wie „27 von 40 bewertet, 8 offen“ und kein Filter „nur offene“. Wunsch:
  Zusammenfassung oben und Filter nach Status.
- F3 Rücknahme-Hinweis ohne Link – Aufgabe 3 / Bogen Nr. 5 – Kleinigkeit – Beobachtung: „… Behältnisse LK 2
  (Start-Nr. 37, Nika). Bei Bedarf dort einzeln zurücknehmen.“ ist reiner Text. Wunsch: Start-Nr. 37 als Link zum Bogen.
- F4 „Nichts gespeichert.“ im grünen Erfolgskasten – Aufgabe 6 / Ergebnistabelle – Kleinigkeit – Beobachtung: Grüner
  Kasten „Nichts gespeichert.“ über rotem Konfliktkasten. Vermutung: Der grüne Kasten ist der Standard-Meldungskasten.
  Wunsch: Neutrale oder gelbe Farbe, wenn nichts gespeichert wurde.
- F5 Punktfelder bleiben nach Entfernen der Disqualifikation grau – Aufgabe 3 / Bogen Nr. 5 – Kleinigkeit – Beobachtung:
  Nach dem Entfernen des Häkchens bleiben Suche/Anzeige ausgegraut, und „Die Punkte werden zurzeit nicht gewertet und
  beim Speichern nicht verändert.“ steht weiter da, bis gespeichert ist. Wunsch: Die Felder sofort wieder aktiv zeigen
  oder einen Hinweis „wird nach dem Speichern wieder gewertet“ einblenden.
- F6 Übernommene Disqualifikation nicht als solche gekennzeichnet – Aufgabe 2 / Bogen Nr. 37 – Kleinigkeit –
  Beobachtung: Nr. 37 zeigt nur „disqualifiziert (Fehlverhalten HF)“, ohne Hinweis auf die Ursache in Nr. 5. Wunsch: z. B.
  „übernommen von Start-Nr. 5 (Trümmerfeld)“.
- F7 „Termin wechseln“ ohne Rückmeldung – Aufgabe 1 / Kopfzeile – Kleinigkeit – Beobachtung: Zwei Klicks, jedes Mal wieder
  die Teilnehmerliste ohne Meldung. Vermutung: Es gibt nur einen Termin. Wunsch: Kurzer Hinweis „Nur ein Termin
  veröffentlicht“.
- F8 Keine Bestätigung beim Abmelden – Aufgabe 6 / Abmelden – Kleinigkeit – Beobachtung: Nach „Abmelden (heinz)“ erscheint
  nur die Anmeldeseite ohne Text. Wunsch: „Du bist abgemeldet.“, wichtig am gemeinsam genutzten Laptop.

## 6. Lob
- Die Konfliktmeldung bei gleichzeitiger Eingabe ist klar und nennt fremden Stand, eigene Eingabe und Bearbeiter. Fremde
  Werte werden nicht überschrieben.
- Die Rücknahme-Meldung nennt den betroffenen zweiten Start mit Nummer und Disziplin.
- Die Hinweise auf den Bögen erklären Disqualifikation, Abbruch und die Abkürzungen verständlich.
- „zuletzt …, vor x Min.“ in der Tabelle zeigt mir als Prüfungsleiter auf einen Blick, wer was eingetragen hat.
- Hinweise wie „Vor dem Filtern ‚Alle speichern‘ tippen“ und „‚Bogen‘ speichert zuerst …“ warnen ehrlich vor
  Datenverlust bzw. ungewolltem Speichern.
