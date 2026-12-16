# W-P2 – Julia: Organisatorin, erstes Mal (Administratorin) (UX-Test Web, 16.12.2026)

## 1. Kurzfazit
Ich habe alle sechs Aufgaben geschafft und würde das am Prüfungstag allein hinbekommen. Benutzer anlegen und
Abbruch eintragen gingen schnell, die Rückmeldungen waren grün und eindeutig. Genervt hat die Ergebnistabelle:
Bei einem Tippfehler (433) hat der Browser selbst das Speichern blockiert, beim zweiten Fehler (fehlende Anzeige)
hieß es „Es wurde nichts gespeichert“ – ich musste die rot markierte Zeile in 40 Zeilen selbst suchen, und die
richtigen Zeilen waren beim ersten Versuch nicht gespeichert. Ob die Punkte beim Abbruch zählen, steht erst im
Bewertungsbogen, nicht in der Tabelle. Beim PDF zeigt die Seite selbst keine Rückmeldung.

## 2. Aufgaben im Überblick
| Aufgabe | geschafft (ja / teilweise / nein) | Aktionen ungefähr | Note (1-5) | Kernsatz |
|---|---|---|---|---|
| 1 Anmelden, umsehen | ja | 4 | 2 | Menü oben klar, Teilnehmerliste mit Status sofort verständlich |
| 2 Helfer anlegen | ja | 8 | 2 | Klare grüne Meldung; Mindestlänge des Passworts nirgends genannt |
| 3 Mehrere Dreikämpfer (Tabelle) | ja | ca. 35 | 3 | Alles-oder-nichts-Speichern, Fehlerzeile muss man suchen |
| 4 Abbruch / Teilbewertung | ja | ca. 12 | 2 | Eintragen leicht; „zählen die Punkte?“ erst im Bogen beantwortet |
| 5 Bögen als PDF | ja (vermutlich) | 2 | 3 | Seite gibt keine Rückmeldung, nur der Browser-Download |
| 6 Abmelden | ja | 1 | 2 | Zurück auf Anmeldeseite, ohne „abgemeldet“-Hinweis |
Durchschnitt: 2,3

## 3. Verlauf je Aufgabe
### Aufgabe 1: Anmelden und umsehen
- Erwartet: Anmeldeseite, danach eine Startseite mit Überblick.
- Getan: Seite „Anmelden“ („Bitte mit deinem Benutzernamen und Passwort anmelden (vom Administrator erhalten).“),
  Benutzername und Passwort eingetippt, Enter. Landete auf „Teilnehmer“ mit „SHS Probedorf e. V., Probedorf – 06.03.2027“.
  Menü oben: „Teilnehmer“, „Ergebnistabelle“, „Termin wechseln“, „Termine verwalten“, „Benutzer“, „Abmelden (julia)“.
- Gestutzt: Es gibt keinen eigenen Hinweis, dass ich Administratorin bin; ich habe es nur am Menüpunkt „Benutzer“ erkannt.
- Gut: Liste mit Start-Nr., Name, Hund, Art/LK und Status („bewertet“, „offen“, „teilweise (1 von 3)“, „Abbruch“).
  Datum und Verein stehen dauerhaft oben links.

### Aufgabe 2: Neuen Helfer anlegen
- Erwartet: Formular mit Rolle „Helfer/Eintragen“.
- Getan: „Benutzer“ → Seite „Benutzer verwalten“. Benutzername `helfer3`, Passwort (9 Zeichen) zweimal, Rolle
  „Nur Eintragen (Ergebnisse erfassen)“ war schon vorausgewählt, „Benutzer anlegen“.
  Meldung: „Benutzer „helfer3“ wurde angelegt.“ (grün), und helfer3 steht in der Liste darunter.
- Gestutzt: Die Karte sagt „mindestens so lang, wie das Programm verlangt“ – das Formular nennt aber keine
  Mindestlänge. Mein 9-Zeichen-Passwort wurde angenommen; wie lang es mindestens sein muss, weiß ich bis jetzt nicht.
- Gut: Rollenbeschreibung in Klammern ist verständlich; Standardrolle ist die sichere („Nur Eintragen“).

### Aufgabe 3: Mehrere Dreikämpfer in der Ergebnistabelle
- Erwartet: Tabelle, alles eintippen, einmal speichern, Fehlerzeilen werden gemeldet, Rest gespeichert.
- Getan: „Ergebnistabelle“. Oben ein langer Hinweistext, Filter, „Benutzte Bögen als PDF“, „Alle speichern“. Die Tabelle
  ist breiter als das Fenster (waagerechter Rollbalken), die Spalten Behältnisstrecke, Disqualifiziert, Abbruch, Status
  liegen rechts außerhalb. Mit Tab springt die Tabelle beim Tippen aber mit nach rechts – das ging gut.
  Nr. 28, 32 (52/leer), 35 (47/433), 16 eingetragen. Das Feld mit 433 wurde schon beim Tippen rot hinterlegt.
  1. „Alle speichern“: Es passierte nichts außer einer Browser-Sprechblase am Feld:
     „Wert muss kleiner als oder gleich 40 sein.“ Keine Meldung des Programms.
  2. 433 → 33 korrigiert, „Alle speichern“: rote Leiste oben
     „Es wurde nichts gespeichert: 1 Zeile mit Fehlern (rot markiert). Alle Eingaben stehen noch in der Tabelle.“
     Welche Zeile, stand nicht dabei. Ich musste in der Tabelle scrollen; bei Nr. 32 war die Zeile rot mit
     „Start-Nr. 32, Hasel, Holger: Flächensuche: Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“
  3. 35 eingetragen, „Alle speichern“: grün „Gespeichert: 4 Teilnehmer.“
  Kontrolle in „Teilnehmer“: Nr. 28 „bewertet“, Nr. 32 „teilweise (2 von 3)“, Nr. 35 „bewertet“, Nr. 16 „teilweise (1 von 3)“.
- Gestutzt: Die richtigen Zeilen (28, 16) wurden beim ersten bzw. zweiten Speichern **nicht** gespeichert – „nichts
  gespeichert“ steht zwar ehrlich da, aber ich hätte erwartet, dass die fehlerfreien Zeilen schon drin sind.
  Die Fehlerzeile muss man in 40 Zeilen suchen; die Tabelle springt nicht dorthin.
  Die erste Blockade kam vom Browser, nicht vom Programm – sah aus wie „Knopf geht nicht“, wenn man die kleine
  Sprechblase übersieht (die stand ganz unten rechts am Rand).
- Gut: Rote Markierung schon beim Tippen, verständlicher Text in der Fehlerzeile, „Alle Eingaben stehen noch in der
  Tabelle“ nimmt die Angst vor Datenverlust. Spaltenköpfe mit Bereich „Suche (0-60)“, „Anzeige (0-40)“ helfen.

### Aufgabe 4: Dreikampf mit Abbruch
- Erwartet: Abbruch-Feld mit Grund, danach Teilbewertung sichtbar.
- Getan: In der Tabelle Nr. 20: Trümmerfeld 48/31, Flächensuche 45/30, Behältnisstrecke leer. Nach rechts gescrollt:
  Spalte „Abbruch“ mit Auswahl „kein Abbruch“ → „Krankheit“. „Alle speichern“ → „Gespeichert: 1 Teilnehmer.“
  Status-Spalte danach: „Abbruch: Krankheit“, „zuletzt julia, gerade eben (Flächensuche)“. In „Teilnehmer“ nur „Abbruch“.
  Ob die Punkte zählen, habe ich erst im Bewertungsbogen (Link „Behältnisstrecke“ bei Nr. 20) gefunden:
  „Teilbewertung Dreikampf: 154 Punkte (Trümmerfeld 79, Flächensuche 75, Behältnisstrecke –)“ und der Hinweis
  „die bis zum Abbruch erreichten Punkte bleiben stehen (Teilbewertung)“. Bogen mit „Abbrechen / Zurück (ohne Speichern)“ verlassen.
- Gestutzt: In der Spalte „Disqualifiziert“ stehen zwei Dinge („ja“-Haken und „ohne Grund“-Auswahl) – beim ersten Blick
  hielt ich die Auswahl „ohne Grund“ für den Abbruchgrund, weil die Spalte „Abbruch“ noch außerhalb des Bildes lag.
  Der Hinweis unter dem Knopf („mit Grund ist eine Teilbewertung möglich“) sagt nicht, ob die Punkte am Ende zählen;
  Tabelle und Teilnehmerliste zeigen keine Punktsumme.
- Gut: Abbruchgründe als Liste, Status sofort aktualisiert; Bogen erklärt Teilbewertung und Gesamt klar.

### Aufgabe 5: Bögen als PDF
- Erwartet: Knopf, danach Hinweis „PDF erstellt“ oder Datei im Download.
- Getan: In „Ergebnistabelle“ auf „Benutzte Bögen als PDF“. Die Seite blieb unverändert stehen (wie im Hinweistext
  angekündigt: „die Seite bleibt dabei stehen, der Browser legt die Datei meist im Download-Ordner ab“).
- Gestutzt: Auf der Seite selbst keine Rückmeldung (kein „wird erstellt…“, kein „fertig“). Erkennen kann ich es nur
  an der Download-Anzeige des Browsers.
- Gut: Der Hinweistext daneben erklärt vorher, was passiert und dass ungespeicherte Eingaben fehlen.

### Aufgabe 6: Abmelden
- Getan: „Abmelden (julia)“ → Anmeldeseite.
- Gestutzt: Keine Meldung „Du wurdest abgemeldet“. Kleinigkeit.

## 4. Übersichtlichkeit der Web-Oberfläche (Laptop, Browserfenster ca. 800 x 600)
- Orientierung: 2 – Menü oben immer da, Termin und Verein oben links. Startseite ist direkt die Teilnehmerliste.
- Beschriftungen und Begriffe: 2 – Fachbegriffe passen; „Disqualifiziert“-Spalte mit Grund-Auswahl verwechselbar mit Abbruch.
- Lesbarkeit/Bedienbarkeit am Gerät: 3 – Tabelle breiter als das Fenster, Kopftexte lang; viel Scrollen in beide Richtungen.
- Rückmeldungen: 2 – Grün/rot klar und wörtlich verständlich; aber Fehlerzeile nicht angesprungen, PDF ohne Seitenrückmeldung.
- Vertrauen: 2 – „Alle Eingaben stehen noch in der Tabelle“ und Status „zuletzt julia, gerade eben“ geben Sicherheit.

## 5. Funde
F1 Alles-oder-nichts beim Tabellenspeichern – Aufgabe 3 / Ergebnistabelle – stört –
„Es wurde nichts gespeichert: 1 Zeile mit Fehlern (rot markiert). Alle Eingaben stehen noch in der Tabelle.“ –
Beobachtung: fehlerfreie Zeilen (28, 16) wurden nicht gespeichert. Vermutung: bewusst so gebaut, damit nichts halb
gespeichert ist. Wunsch: Meldung nennt die Start-Nr. der Fehlerzeile(n) als Link/Sprung, oder fehlerfreie Zeilen werden gespeichert.

F2 Fehlerzeile muss gesucht werden – Aufgabe 3 / Ergebnistabelle – stört – Meldung nennt keine Start-Nr.; die Tabelle
zeigt nach dem Neuladen Zeile #1. Wunsch: „Fehler bei Start-Nr. 32“ in der Leiste und automatisch zur Zeile springen.

F3 Browser blockiert Speichern ohne Programmmeldung – Aufgabe 3 / Ergebnistabelle – stört – einzige Rückmeldung war
die Browser-Sprechblase „Wert muss kleiner als oder gleich 40 sein.“ am rechten Rand. Beobachtung: kein Hinweis
oben, kein Sprung. Vermutung: eingebaute Browserprüfung der Zahlenfelder (max). Wunsch: gleiche Behandlung wie bei
F1/F2 (rote Leiste mit Start-Nr.), damit es nicht wie „Knopf geht nicht“ wirkt.

F4 Teilbewertung nur im Bogen erklärt – Aufgabe 4 / Ergebnistabelle, Teilnehmer – Kleinigkeit – Tabelle: „Abbruch:
Krankheit“, Liste: „Abbruch“; erst im Bogen „Teilbewertung Dreikampf: 154 Punkte …“. Wunsch: Punktsumme/„Teilbewertung“ in der Status-Spalte.

F5 Mindestlänge Passwort nicht genannt – Aufgabe 2 / Benutzer verwalten – Kleinigkeit – Felder „Passwort“ /
„Passwort wiederholen“ ohne Hinweis. Wunsch: „mindestens n Zeichen“ unter dem Feld.

F6 Spalte „Disqualifiziert“ mit Auswahl „ohne Grund“ leicht mit Abbruch zu verwechseln – Aufgabe 4 – Kleinigkeit –
Beobachtung: Abbruch-Spalte lag außerhalb des Bildes; die Auswahl „ohne Grund“ stand zuerst sichtbar. Wunsch: Auswahl
erst aktiv, wenn „ja“ angehakt, oder Beschriftung „Grund der Disqualifikation“ direkt am Feld.

F7 PDF ohne Rückmeldung auf der Seite – Aufgabe 5 – Kleinigkeit – Seite bleibt unverändert. Wunsch: kurzer Hinweis
„PDF wird erstellt …“ / „PDF heruntergeladen“.

F8 Keine Abmeldebestätigung – Aufgabe 6 – Kleinigkeit – Anmeldeseite ohne Hinweis.

## 6. Lob
- Klare, wörtlich verständliche Meldungen („Benutzer „helfer3“ wurde angelegt.“, „Gespeichert: 4 Teilnehmer.“).
- Fehlerzeile mit ausführlichem, freundlichem Text („Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“).
- Rote Markierung schon beim Eintippen eines zu großen Werts.
- Tab-Taste führt sauber durch die Zeile, die Tabelle scrollt seitlich mit.
- Status-Spalte „zuletzt julia, gerade eben (Flächensuche)“ schafft Vertrauen.
- Bewertungsbogen erklärt Abbruch, Teilbewertung und Disqualifikation verständlich.

## Anmerkung zum Test-Werkzeug
Der Download-Speicherdialog des Browsers ist für mich nicht sichtbar; dass ein Download startete, meldete nur das
Werkzeug. Einige Felder habe ich über die Suchfunktion des Werkzeugs angesprungen statt durch Scrollen (die
Fehlerzeile Nr. 32 habe ich zunächst durch Scrollen gesucht, dann angesprungen). Die Abbruch-Auswahl habe ich per
Formularwerkzeug gesetzt.
