# UX-Test der Weboberfläche nach der neuen PO (16.12.2026)

Getestet wurde der Arbeitsstand nach Commit 7f68648 (neue Prüfungsordnung ab 01.01.2027, noch nicht ausgeliefert), und
zwar nur die Weboberfläche (`app_web.py`, `templates/`). Geprüft wurde nicht, ob das Programm richtig rechnet, sondern
**wie es sich bedienen lässt und wie verständlich es ist**. Schwerpunkt waren die Neuerungen der PO am Tablet und am Handy.
Vorbild ist der Web-Test vom November (`berichte/UX-Test-2026-11-Web/Bericht.md`).

Alle Funde sind **Beobachtungen und Vorschläge, keine Umsetzungen**. Jeder Punkt wird einzeln mit Marco besprochen.

## 1. Methode

- **Vier erfundene Personas wie im November**, jeweils ein eigener Subagent nacheinander, der vom Programm nur den
  Browser und die Hilfe auf den Seiten kannte (kein Quellcode, keine Projektnotizen, kein Handbuch). Einzelberichte in
  [personas/](personas/).

| Persona | Rolle | Gerät | Aufgaben (Kurzform) | Gesamtnote |
|---|---|---|---|---|
| P1 Heinz, 58 | Prüfungsleiter, Administrator | Laptop (Desktop-Breite) | Überblick, DQ und Übertragung prüfen, **Rücknahme**, Sieger LK 2 Trümmerfeld (**Gleichstand**), Bogen LK 2, **Konflikt in der Tabelle** | **2,3** |
| P2 Julia, 34 | Organisation zum ersten Mal, Administratorin | Laptop (ca. 800 × 600) | Konto anlegen, **Sammelspeichern mit Fehlerzeilen** (Dreikämpfer), **Dreikampf mit Abbruch/Teilbewertung**, Sammel-PDF | **2,3** |
| P3 Ruth, 52 | erfahrene Wertungsrichterin, Bogen | Tablet 768 × 1024 | **Verleitungstexte** LK 3/LK 1, **Abbruch „Fehlverhalten“** mit Teilbewertung, **Abbruch vor der Anzeige**, **Dreikampf mit Abbruch**, **Konflikt im Bogen** | **2,1** |
| P4 Dennis, 29 | Helfer, Laie | Handy 375 × 812 | Punkte, **DQ mit Grund und Übertragung auf den zweiten Start**, Tabelle mit Fehlerzeilen am Handy | **2,3** |

- **Termin:** 06.03.2027 (neue PO), „SHS Probedorf e. V.“, 40 erfundene Starter über alle LK und Disziplinen (ED und
  Dreikampf je LK), dazu zwei Hunde mit zwei Einzeldisziplinen (Nr. 5/37 Trümmerfeld + Behältnisstrecke LK 2,
  Nr. 22/38 Fläche + Trümmerfeld LK 3, jeweils gleicher Chip) und zwei Starter für einen geteilten Platz.
- **Abfolge (wie im November im Scratchpad erzeugt):** Termin-Datei angelegt und über den Desktop-Weg
  (`web_sync.WebClient`, HTTPS mit Fingerabdruck) veröffentlicht. Ein Skript-Richter trug vorab 22 Ergebnisse ein
  (u. a. Gleichstand LK 2 Trümmerfeld: Nr. 17 55/30, Nr. 39 und 40 je 52/33, Nr. 29 50/35, alle 85 Punkte). Danach
  arbeiteten die Personas nacheinander: Dennis, Ruth, Heinz, Julia. Für **zwei Richter gleichzeitig** speicherte ein
  zweiter Skript-Richter denselben Hund, während Ruth (Bogen Nr. 22) bzw. Heinz (Tabelle Nr. 12) ihre Eingabe offen,
  aber noch nicht gespeichert hatten. Am Ende wurden die Ergebnisse in die Desktop-Datei zurückgeholt und abgeglichen.
- **Umgebung:** echter Flask-Webserver aus dem Arbeitsstand auf `http://127.0.0.1:6790` (Browser) und ein zweiter
  HTTPS-Port im selben Prozess für die Desktop-Synchronisation. Eingebauter Browser der Desktop-App.
- **Grenzen:**
  - Die PostgreSQL-Schicht war wie in `test_ende_zu_ende_web.py` durch SQLite je Schema ersetzt; kein Container und
    kein Proxy, der Browser lief über http. Container, Zertifikatswarnung und README waren deshalb nicht Teil des Tests.
  - Die Anfragen liefen nacheinander (gemeinsame Sperre im Testserver). „Gleichzeitig“ heißt hier: Eine Seite war mit
    einem älteren Stand offen, als der andere speicherte. Ein echter Wettlauf zweier Anfragen wurde nicht getestet
    (bekanntes Restrisiko B19/C7).
  - Veröffentlichen, Konten, Rückholen und Abgleich liefen als Skript, nicht über den Desktop-Dialog. Heinz und Julia
    haben deshalb anders als im November keine Desktop-Aufgaben. Der Vergleich ihrer Noten beschränkt sich auf das Web.
  - Der Download-Dialog des Test-Browsers ist für die Personas nicht sichtbar, und im Download-Ordner kam keine Datei
    an. Direkt abgerufen lieferte der Server `Bewertungsboegen_SHS_Probedorf_e._V._2027-03-06.pdf` (43 Seiten).
  - „Laptop“ heißt hier: der Browserbereich der App mit etwa 800 px Breite. Breitere Bildschirme zeigen mehr Spalten
    der Tabelle (betrifft Julias Note 3 für die Lesbarkeit, W6 und Heinz’ waagerechtes Scrollen). Handy und Tablet
    waren nachgebildete Fenstergrößen, kein echtes Gerät (vgl. A9).
  - Die Einzelseite je Teilnehmer (`/teilnehmer/<id>`) hat keine Persona benutzt. Alle gingen über die Bogen-Links in
    der Liste.
  - Die Personas lasen Seiten zum Teil über die Werkzeuge (Barrierefreiheitsbaum, Suche) statt zu scrollen. Wo das eine
    Beobachtung beeinflusst haben kann, steht es beim Fund.
- **Abschottung:** Server, Daten und Steuerwerkzeug lagen nur im Scratchpad, mit eigenem Port 6790. Der Server ist
  beendet, der Port wieder frei. Im Repo entstanden nur dieser Bericht und die vier Persona-Berichte. Keine echten Namen.

## 2. Ergebnis auf einen Blick

- Alle vier Personas haben **alle Aufgaben geschafft**. Einzige Ausnahme: Heinz konnte „Wer gewinnt LK 2 Trümmerfeld?“
  im Web nur durch eigenes Rechnen beantworten, denn das Web zeigt keine Rangliste (bekannt, siehe W20).
- **Abgleich Web ↔ Desktop nach dem Zurückholen:** 0 Feldabweichungen bei 40 Startern (Punkte, Abbruch, beide
  Abbruchgrund-Spalten, Notizen). Die Auswertung aus Web-Daten und Desktop-Datei ist identisch.
  Der Rückhol-Bericht nannte 37 aktualisiert, 3 unverändert, 4 Statusänderungen, 3 Notizen. **Eine DQ war beim
  Zurückholen nicht mehr im Bestand**, weil Heinz sie an Nr. 5 und Nr. 37 zurückgenommen hatte. Wie DQ und DQ-Grund
  übernommen werden, prüfte dieser Test deshalb nicht. Das deckt der Funktionstest Richter-Web vom 16.12.2026 ab.
- **Gleichstand und geteilter Platz (Desktop-Auswertung nach dem Zurückholen):** LK 2 Trümmerfeld: 1. Nr. 17 (85,
  Suche 55), 2. Nr. 39 und Nr. 40 geteilt (85, Suche je 52), 4. Nr. 29 (85, Suche 50), 5. Nr. 5 (82). Das entspricht
  der neuen PO 15.3 und stimmt mit dem überein, was Heinz von Hand ausgerechnet hat.
- **Teilbewertungen:** Nr. 34 (Fehlverhalten) 57 Punkte, „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“;
  Nr. 23 (Ungehorsam, Anzeige 0) 28; Nr. 24 (DK, Verletzung Hund) 179, „Abbruch wegen Krankheit des Hundes“; Nr. 20
  (DK, Krankheit) 154. Alle sind nicht bestanden und ohne Platz, wie vorgesehen.
- **Konflikte:** In beiden Fällen (Bogen und Tabelle) erkannte das Programm die fremde Änderung, überschrieb nichts und
  zeigte beide Stände. Beide Personas lobten das ausdrücklich.
- **PO3, Übertragung der DQ:** Die Meldung „Gespeichert. Auch disqualifiziert (gleicher Hund): Start-Nr. 37 …“ war für
  Dennis „vorbildlich“. Auch die Rücknahme-Meldung verstand Heinz sofort.

### Übersichtlichkeit der Web-Oberfläche (Schulnoten der Personas)

| Gesichtspunkt | Heinz (Laptop) | Julia (Laptop) | Ruth (Tablet) | Dennis (Handy) |
|---|---|---|---|---|
| Orientierung | 2 | 2 | 2 | 2 |
| Beschriftungen und Begriffe | 2 | 2 | 2 | 2 |
| Lesbarkeit/Bedienbarkeit am Gerät | 2 | 3 | 2 | 1 (Bogen), **4** (Tabelle) |
| Rückmeldungen (gespeichert? Fehler?) | 2 | 2 | 2 | 2 |
| Vertrauen (sind meine Eingaben sicher?) | 2 | 2 | 2 | 2 |

### Vergleich mit November 2026

| Persona | Gesamt 11/2026 | Gesamt 12/2026 | Rückmeldungen 11 → 12 | Gerät 11 → 12 | Bemerkung |
|---|---|---|---|---|---|
| Heinz | 2,3 (Teil 1: 2,0; Teil 2: 2,5, beide mit Desktop-Aufgaben) | 2,3 | 3 → 2 | 2 → 2 | ohne Desktop-Aufgaben; Abzug für die fehlende Rangliste |
| Julia | 2,3 | 2,3 | 3 → 2 | 2 → 3 | Abzug wegen der breiten Tabelle im kleinen Fenster |
| Ruth | 2,3 | **2,1** | 3 → 2 | 2 / 3–4 → 2 | Bogen sofort gefunden (A1 behoben) |
| Dennis | 2,6 | **2,3** | 3 → 2 | 1–2 / 4 → 1 / 4 | DQ jetzt auf dem Bogen (D1 behoben); Tabelle am Handy weiter 4 |

**Kernaussage:** Die Rückmeldungen haben sich bei allen von 3 auf 2 verbessert: Erfolgsmeldungen, Konflikte,
Übertragung der DQ und Status in der Liste. Die neuen PO-Fälle (DQ-Grund, Übertragung, Fehlverhalten, Teilbewertung)
sind verständlich umgesetzt. Weiter schwach ist die **Ergebnistabelle**: am Handy kaum bedienbar, Fehler meldet dort
oft nur der Browser, und die Fehlerzeile muss man selbst suchen. Neu aufgefallen sind fehlende Wege: Start-Nr.-Suche,
Disziplinwechsel im Dreikampf, Zählstand. Dazu fehlt ein Hinweis, dass „keine Anzeige“ als 0 einzutragen ist.

## 3. Funde

Schwere: **stört** (kostet Zeit oder Vertrauen), **Kleinigkeit**. Kein Blocker. Jeder Fund ist gegen `OFFEN.md`,
`entscheidungen/`, `Fortschritt.md` und `historie/` geprüft. „bekannt“ heißt: dort schon beschrieben bzw. entschieden.
„im Code bestätigt“ heißt: Der Testleiter hat die Ursache beim Zusammenstellen im Quellcode nachgesehen; die Personas
kannten ihn nicht. Beobachtung = Bildschirm; Vermutung = ausdrücklich so gekennzeichnet.

### A. Ergebnistabelle und Sammelspeichern

| Nr | Seite | Fund (Beobachtung, Bildschirmtext) | Quelle | Schwere | Vorschlag |
|---|---|---|---|---|---|
| W1 | Ergebnistabelle | **Zu große Werte fängt nur der Browser ab.** Bei Suche 84 bzw. Anzeige 433 erscheint nur die Sprechblase des Browsers: „Wert muss kleiner als oder gleich 60 sein.“ bzw. „… 40 sein.“ Am Handy lag sie halb hinter „Alle speichern“, das Feld war nicht im Blick. Keine Meldung des Programms, kein Hinweis auf die Start-Nr. Das Feld wird beim Tippen rot (Julia). *Vermutung:* Wer die Blase übersieht, hält den Knopf für kaputt oder glaubt, es sei gespeichert. | Dennis F2, Julia F3 | stört | Teilweise bekannt: B4 (11/2026) wurde im Bogen mit einem CSS-Hinweis am Feld gelöst (U7). In der Tabelle verdeckt am Handy die feste Spalte das Feld samt Hinweis. Gesehen bei Dennis (Handy, nachgebildet, nicht nachgestellt) und Julia (Laptop). Vorschlag: Feldhinweis mit Start-Nr. sichtbar machen, oder die Browserprüfung (`max`) in der Tabelle durch die Prüfung des Programms ersetzen, damit die rote Leiste mit Fehlerzeile erscheint. |
| W2 | Ergebnistabelle | **Fehlerzeile muss man suchen.** „Es wurde nichts gespeichert: 1 Zeile mit Fehlern (rot markiert). Alle Eingaben stehen noch in der Tabelle.“ Die Meldung nennt keine Start-Nr., und die Seite steht danach wieder oben bei Zeile 1 von 40. Die Zeile selbst ist gut beschriftet („Start-Nr. 32 …: Flächensuche: Bitte Suche UND Anzeige eintragen …“). | Julia F2 | stört | Start-Nr. der Fehlerzeilen in die obere Meldung, am besten als Sprungmarke (`#zeile-…`, geht ohne Skript). |
| W3 | Ergebnistabelle | **Alles oder nichts:** Bei einer Fehlerzeile wurden auch die fehlerfreien Zeilen (Nr. 28, 16) nicht gespeichert. Die Meldung sagt das ehrlich. | Julia F1 | Kleinigkeit | So gebaut (im Code bestätigt: erst alle Zeilen prüfen, dann schreiben). Nur zur Entscheidung: so lassen (mit W2 genügt es) oder fehlerfreie Zeilen speichern. |
| W4 | Ergebnistabelle, Handy | **Spalte „Suche“ liegt halb unter der festen Namensspalte.** Vom Spaltenkopf ist nur „e (0-60)“ lesbar, die Felder sind halb verdeckt. Es gibt einen Scrollkasten im Scrollkasten, und Namen brechen über drei Zeilen um. Note 4 wie im November. Die Seite rät selbst: „Am Handy geht es bequemer über die Teilnehmerliste …“. | Dennis F3, F10 | stört | Bekannt als C1 (11/2026). Entschieden: feste Spalten, Hinweis „bequemer: Einzelseite“, keine Kartenansicht (U5). Neu ist, dass die feste Namensspalte bei 375 px die Suche-Spalte überdeckt (eine Persona in nachgebildeter Handygröße, nicht nachgestellt; echtes Gerät siehe A9). Vorschlag: Namensspalte am Handy schmaler (nur Start-Nr.) oder Tabelle am Handy ganz durch die Liste ersetzen. |
| W5 | Ergebnistabelle | **„Nichts gespeichert.“ im grünen Erfolgskasten**, darunter rot der Konflikt. | Heinz F4 | Kleinigkeit | Bekannt ist nur der Wortlaut (Funktionstest 16.12.2026). Vorschlag: neutrale oder gelbe Farbe, wenn nichts gespeichert wurde. |
| W6 | Ergebnistabelle | In der Spalte „Disqualifiziert“ hielt Julia die Auswahl „ohne Grund“ für den Abbruchgrund, weil die Spalte „Abbruch“ außerhalb des Bildes lag. | Julia F6 | Kleinigkeit | Spaltenkopf „Grund der DQ“ direkt über der Auswahl, oder Auswahl erst bei „ja“ zeigen (ohne Skript nur über `:has()`). |

### B. Bogen und Einzelseite (neue PO)

| Nr | Seite | Fund | Quelle | Schwere | Vorschlag |
|---|---|---|---|---|---|
| W7 | Bogen | **„Keine Anzeige“ ohne Hinweis auf 0.** Abbruch vor der Anzeige, Anzeigefeld leer: „Es wurde nichts gespeichert: Behältnisstrecke: Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“ Ruth trug dann 0 ein und riet dabei. Die Abbruch-Auswahl blieb erhalten. | Ruth F1 | stört | Bekannt und entschieden: „Ein fehlender Teil wird mit 0 eingetragen, Handbuch und Hilfetext sagen das“ (historie/2026-11.md, Teilbewertung R7, Punkt 6). Neu: Im Web steht dieser Hinweis nicht (im Code bestätigt: nur `desktop_hilfe.py` und Handbuch). Vorschlag: Fehlermeldung bei gewähltem Abbruch um „Keine Anzeige mehr? Dann 0 eintragen.“ ergänzen und den Satz in den Abbruch-Erklärtext des Bogens aufnehmen. |
| W8 | Bogen, Dreikampf | **Kein Weg zur nächsten Disziplin desselben Hundes.** „Speichern, nächster Start“ führt zum nächsten Starter derselben Disziplin („Danach: Start-Nr. 25 …“, schon bewertet). Ruth ging dreimal über die Liste. | Ruth F4, Dennis (Aufgabe 2) | stört | „Nächster Start“ in derselben Disziplin ist so entschieden (historie/2026-11.md, 21.11.2026). Neu: Auf DK-Bögen fehlen Links zu den beiden anderen Disziplinen. Vorschlag: diese Links ergänzen, eventuell bewertete Starts bei „Danach:“ kennzeichnen. |
| W9 | Bogen LK 1 | **Kein Verleitungstext bei LK 1.** Ruth: „heißt das ‚keine‘ oder fehlt der Text?“ | Ruth F2 | Kleinigkeit | Entschieden ist „LK 1 weiter ohne Hinweis (keine Verleitungen)“ (PO_01012027.md, PO6). Neu ist nur der Wunsch, das auch hinzuschreiben: „LK 1: keine Verleitungen“. |
| W10 | Bogen LK 2/3 | **Verleitungstexte:** Inhalt passt zur neuen PO (keine Futterverleitungen; Ruth, Heinz). Sprachlich stolpert Ruth über „des Hundeführer, bis Richtererwiderung“ (Trümmer LK 3) neben „des Hundeführer bis zur Richtererwiderung“ (LK 2) und über „5 Spielzeug“ (Trümmer) gegenüber „5 Spielzeuge“ (Fläche). | Ruth F5 | – (bekannt) | **Kein Fund:** Gegen die PO-Fassung in `_unveroeffentlicht/PO/` geprüft: Genau so steht es dort. Entschieden ist der Wortlaut der PO (PO6, 15.12.2026). |
| W11 | Bogen nach DQ-Rücknahme | Nach dem Entfernen des Häkchens „Disqualifiziert“ bleiben Suche/Anzeige grau, und „Die Punkte werden zurzeit nicht gewertet und beim Speichern nicht verändert.“ steht weiter da, bis gespeichert ist. Für neue Punkte braucht man zweimal Speichern. | Heinz F5 | Kleinigkeit | Teilweise bekannt: Auf der Einzelseite wurde das am 16.12.2026 mit CSS `:has()` gelöst (Rücknahme und Punkte in einem Schritt). Der Bogen setzt die Felder serverseitig `readonly` (im Code bestätigt). Vorschlag: im Bogen dieselbe Lösung wie auf der Einzelseite. |
| W12 | Bogen DQ | Nr. 5 (disqualifiziert) zeigt „Gesamtpunktzahl Trümmerfeld: 82“ neben „Status: disqualifiziert“. *Vermutung (Dennis):* „sieht aus, als zählten die 82 doch“. | Dennis F5 | Kleinigkeit | „82 (wird nicht gewertet)“ o. ä. |
| W13 | Bogen Nr. 37 | Der übertragene Start zeigt nur „Status: disqualifiziert (Fehlverhalten HF)“, ohne Herkunft. | Dennis F6, Heinz F6 | Kleinigkeit | „übernommen von Start-Nr. 5 (gleicher Hund)“. Ob das ohne neues Feld geht (die Herkunft wird nicht gespeichert), wäre zu klären. |
| W14 | Bogen nach Rücknahme | Die Rücknahme-Meldung „… (Start-Nr. 37, Nika). Bei Bedarf dort einzeln zurücknehmen.“ ist reiner Text. | Heinz F3 | Kleinigkeit | Wortlaut bestätigt (Fortschritt.md, 16.12.2026). Neu: Start-Nr. 37 als Link zum Bogen. |
| W15 | Bogen, DQ-Auswahl | Die Grund-Auswahl „ohne Grund / Sozialverträglichkeit / Fehlverhalten HF“ passt nicht wörtlich zum Zuruf „unsportliches Verhalten des Hundeführers“ (Dennis riet richtig). Beim Abbruch heißt der Punkt nur „Fehlverhalten“ (Ruth). „HF“ wird nur im Abbruch-Text erklärt. | Dennis F7, Ruth F6 | Kleinigkeit | Listentext etwa „Fehlverhalten HF (unsportlich)“ bzw. beim Abbruch „Fehlverhalten Hund/HF“. Die Listentexte stehen in `shs_core.DQ_GRUENDE`/`ABBRUCH_GRUENDE_2027` und gelten auch im Desktop. |
| W16 | Bogen, Konflikt | Die Konfliktmeldung im Bogen nennt nicht, wer geändert hat: „Flächensuche wurde inzwischen von jemand anderem geändert (aktuell Suche/Anzeige: 52/34) - Ihre Eingabe 55/37 wurde nicht gespeichert.“ Die Tabelle zeigt „zuletzt …“. | Ruth F3 | Kleinigkeit | Bekannt ist die Konfliktprüfung je Einheit (C7). Vorschlag: Benutzername und Zeit wie in der Tabelle nennen. |
| W17 | Bogen am Tablet | Nach dem Speichern steht oben „Gespeichert.“, Gesamtpunktzahl und Wertnote aber ganz unten. Bei der Behältnisstrecke schiebt der lange Verleitungstext die Felder nach unten. | Ruth F10 | Kleinigkeit | Gesamtpunkte und Status in die grüne Meldung. |

### C. Orientierung und Überblick

| Nr | Seite | Fund | Quelle | Schwere | Vorschlag |
|---|---|---|---|---|---|
| W18 | Teilnehmerliste | **Die Suche findet keine Start-Nr.:** „18“ ergibt „Kein Teilnehmer passt zu „18“.“ (Beschriftung: „Suche nach Name oder Hund“). Der Prüfungsleiter ruft aber Nummern. Dennis und Ruth scrollten durch 40 Starter. | Dennis F1, Ruth (Orientierung) | stört | So gebaut („Suche nach Name oder Hund“, historie/2026-11.md). Der Wunsch nach Start-Nr. ist neu. Vorschlag: Eine reine Zahl sucht die Start-Nr. (die Tabelle kann das schon mit ihrem Filter). |
| W19 | Teilnehmerliste | **Kein Zählstand und kein Filter „offen“.** Heinz zählte selbst „27 von 40 bewertet, 8 offen“. | Heinz F2 | stört | Kopfzeile „x von y bewertet, z offen“ und Filter nach Status. |
| W20 | Ergebnistabelle/Liste | **Keine Endpunkte, keine Plätze im Web.** Heinz rechnete den Gleichstand von Hand aus (richtig). Auch die Teilbewertung steht nur auf dem Bogen, nicht in Tabelle („Abbruch: Krankheit“) oder Liste („Abbruch“). | Heinz F1, Julia F4 | stört (bekannt) | **Bekannt:** Das Web dient nur der Ergebniseingabe (Modul-Docstring), die Rangliste gibt es nur im Desktop (historie/2026-10.md), Stechen im Web verworfen (B17). Neu ist der kleine Wunsch, die Summe bzw. „Teilbewertung n Punkte“ in der Status-Spalte zu zeigen. |
| W21 | Liste/Bögen | Die Bestätigung „Gespeichert: Rotdorn, Falk.“ nennt keine Start-Nr. | Dennis F8 | Kleinigkeit | „Gespeichert: Start-Nr. 18, Rotdorn, Falk.“ |
| W22 | Teilnehmerliste, Handy | Das Abzeichen „disqualifiziert (Fehlverhalten HF)“ drückt den Namen auf vier Zeilen. | Dennis F9 | Kleinigkeit | Abzeichen am Handy unter den Namen setzen oder kürzen. |
| W23 | Abmelden | Nach „Abmelden (…)“ kommt nur die leere Anmeldeseite, ohne Bestätigung. Die Anrede wechselt zwischen „du“ (Anmeldung) und „Sie“ („Ihre Eingabe“). | Dennis F11, Heinz F8, Julia F8, Ruth F9 | Kleinigkeit | „Du bist abgemeldet.“ auf der Anmeldeseite, Anrede vereinheitlichen. |
| W24 | Benutzer verwalten | Die Mindestlänge des Passworts steht nicht am Feld. Julias Passwort hatte 9 Zeichen. | Julia F5 | Kleinigkeit | Die Mindestlänge gibt es (8 Zeichen, `minlength` und Serverprüfung), nur ohne Beschriftung. Vorschlag: „mindestens 8 Zeichen“ unter das Feld. |
| W25 | Kopfzeile | „Termin wechseln“ führt bei nur einem Termin ohne Meldung zurück zur Teilnehmerliste. | Heinz F7 | Kleinigkeit | Hinweis „Es ist nur ein Termin veröffentlicht.“ |
| W26 | Sammel-PDF | Nach „Benutzte Bögen als PDF“ gibt die Seite keine Rückmeldung. | Julia F7 | – (bekannt) | Bekannt als B5 (11/2026). Entschieden: nur ein Hinweistext neben dem Knopf (U10); er steht dort („… die Seite bleibt dabei stehen, der Browser legt die Datei meist im Download-Ordner ab.“). Den Download zeigt der Test-Browser nicht an. Der Server liefert den richtigen Dateinamen (geprüft). |

### D. Nicht als Fund aufgenommen

- **Checkbox „Disqualifiziert“ mit dem Namen „1“** (Ruth F8): Die Beschriftung umschließt das Kästchen im Bogen
  (`<label>…<input>… Disqualifiziert</label>`), der zugängliche Name ist damit „Disqualifiziert“. *Vermutung:*
  Das Werkzeug zeigte den Wert `value="1"`. Ein Test mit einem echten Bildschirmleser steht ohnehin aus (B10).
- **Positionsraster „oben/unten“ gegen den Richterblick** (Ruth F7): einzelner Wunsch nach einer Erklärung. Bei der
  Besprechung erwähnen, kein eigener Fund.
- **Zweites Speichern nach einem Konflikt überschreibt ohne Rückfrage** (Ruth F3): So gewollt, denn der Konflikt wird
  einmal gemeldet und die Richterin entscheidet bewusst neu.
- **Startseite `/` zeigt angemeldet das Anmeldeformular** (A2, 11/2026): behoben. Heinz kam angemeldet direkt zur Arbeit.
- **Bogen schwer zu finden** (A1, 11/2026): behoben. Ruth und Dennis fanden die Bögen über die Links in der Liste sofort.
- **Mit Sicherheitsbezug:** keine Funde. `_unveroeffentlicht/UX-Test-2026-12/` wurde nicht gebraucht.

## 4. Lob (alle Personas)

- Die **Konfliktprüfung** im Bogen und in der Tabelle überschreibt keine fremden Werte, zeigt beide Stände und behält
  die eigene Eingabe. Heinz und Ruth fanden sie „vorbildlich“ bzw. „beeindruckend“.
- Die **Übertragung der DQ**: „Gespeichert. Auch disqualifiziert (gleicher Hund): Start-Nr. 37, Eibe, Elke
  (Behältnisse LK 2).“ Ebenso die Rücknahme-Meldung mit Nummer und Disziplin des zweiten Starts.
- **Teilbewertung** auf dem Bogen klar erklärt, beim Dreikampf aufgeschlüsselt („Teilbewertung Dreikampf: 179 Punkte
  (Trümmerfeld 83, Flächensuche 76, Behältnisstrecke 20)“). Den neuen Grund „Fehlverhalten“ fand Ruth sofort.
- **Verleitungstexte LK 2/3** passen zur neuen PO, ohne Futterverleitungen.
- **Status in der Liste** („teilweise (2 von 3)“, „Abbruch“, „disqualifiziert (Grund)“) und in der Tabelle („zuletzt
  julia, gerade eben“) schaffen Vertrauen. Nach Ab- und Anmelden war bei allen alles da.
- **Bogen am Handy und Tablet**: große Zahlenfelder, Bereich (0-60/0-40) direkt am Feld, klare Speicherknöpfe.
- „Benutzer „helfer3“ wurde angelegt.“ (B1 aus 11/2026 behoben), „Gespeichert: 4 Teilnehmer.“

## 5. Vorschlag zur Besprechung

Nach Gewicht, je Punkt einzeln mit Marco (umsetzen / zurückstellen / verwerfen):

1. **W7** (Hinweis „0 eintragen“ im Web) und **W1/W2** (Fehler in der Tabelle sichtbar machen und anspringen): kleiner
   Aufwand, und genau diese Fälle treten am Prüfungstag nach neuer PO auf.
2. **W18, W19, W8** (Start-Nr.-Suche, Zählstand, Disziplinwechsel im Dreikampf): Wege am Prüfungstag.
3. **W4** (Tabelle am Handy) wie im November: grundsätzlich entscheiden, ob die Tabelle am Handy überhaupt angeboten wird.
4. **W11–W17, W21–W25** als Kleinigkeiten bündeln.
5. **W3, W20** nur bestätigen oder verwerfen (bekannt bzw. so gebaut); **W10, W26** sind bekannt bzw. kein Fund.

## 6. Ablage

Dieser Bericht und die vier Persona-Protokolle in [personas/](personas/) (`W-P1-Heinz.md`, `W-P2-Julia.md`,
`W-P3-Ruth.md`, `W-P4-Dennis.md`). Außerhalb des Repos, nur im Scratchpad der Sitzung (nicht committet, wird beim
Aufräumen gelöscht): Testserver `server.py`, Steuerwerkzeug `steuer.py`, Aufgabenkarten, Abgleich `lauf/abgleich.txt`
und das Sammel-PDF. Kein Eintrag in `Fortschritt.md` (der Bericht wird erst mit Marco besprochen).
