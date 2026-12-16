# UX-Test 2026-12 – Protokoll Persona N-B (Tobias, 41), ohne Handbuch

Arbeitsstand nach Commit 7f68648 (der Knopf zeigt noch „Version 1.0.65“, weil nicht gebumpt). Methode, Grenzen und
Einordnung der Funde (bekannt/neu): [Bericht-Desktop-B.md](../Bericht-Desktop-B.md). Das Protokoll stammt von der
Persona selbst und ist unverändert; Bildschirmfotos („Bild NB_…“) liegen nur lokal.

Programm: SHS-Prüfungsprogramm Desktop, Version 1.0.65. Ohne Handbuch, nur Programm und Hilfe im Programm.

## 1. Aufgaben-Übersicht

| Nr | Aufgabe | Ergebnis | Fehlversuche | Hilfe im Programm nötig? | Kommentar |
|---|---|---|---|---|---|
| 0 | Installation (gedanklich) | ✓ | 0 | – | Website: Assets → Setup-exe, Warnungen wegklicken, Updates über Knopf „Version …“. Zur neuen PO steht auf der Website nichts. |
| 1 | Erster Start, neue PO, Demo | ~ | 1 | ja (Suche) | „Hilfe → PO Stand“ sagt nur, DASS es die neue PO kann, nicht WAS sich ändert; Hilfe-Suche „neue PO“ = 1 Treffer, „2027“ = 10 verstreute Treffer. Demo „Neue PO vorführen“ bis zum Ende (Enter löste sie zufällig aus). |
| 2 | Termin anlegen (mit Tippfehler) | ✓ | 1 | nein | Vergangenheits-Rückfrage mit Vorauswahl „Nein“ fing den Tippfehler ab. Danach Schleife mit Meldung „Verband und Meldestelle sind leer“ (Enter = Nein). |
| 3 | Anmeldeformular | ✓ | 1 | nein | Erst nach Nachtragen von Verband/Meldestelle (zweite Warnung hat überzeugt). |
| 4 | Telefonmeldungen | ~ | 1 | nein | Vogt: zwei Einträge mit allen Daten doppelt getippt. Wolf: DK+Fläche wurde ohne Stopp gespeichert, erst danach roter Hinweis; Fläche gelöscht (Löschfrage nennt die Prüfung nicht). |
| 5 | Mitgliederliste CSV | ~ | 0 | nein | Eingelesen; lange Meldung weggedrückt → 3 übersprungene Mitglieder übersehen. Enter auf „Startnummern vergeben?“ vergab Nummern zu früh. |
| 6 | PDF-Formulare | ✓ | 0 | nein | 4 PDFs auf einmal; erste Zeile „4 Teilnehmer importiert“ täuscht (Sommer abgelehnt, Roth = 2). Sommer von Hand nachgetragen. |
| 7 | Startnummern/Liste aufräumen | ~ | 1 | nein | Tausch, keine Teilnahme, Kira bereinigt: alles schnell. Lücke Nr. 41 durch zu frühes Nummerieren; die 3 übersprungenen CSV-Mitglieder nicht mehr auffindbar. |
| 8 | Nachmeldung Xander | ✓ | 0 | nein | Hinzufügen + „Fehlende Startnummern vergeben…“ → Nr. 104, nichts sonst geändert. |
| 9 | Zeitplan + PDF | ✓ | 0 | nein | Verteilen mit Mittagspause, klare Abschlussmeldung, plausibel geprüft, PDF erstellt. |
| 9b | Freitag-Termin | ~ | 1 | nein | Alles nochmal eingetippt (kein Kopieren). Freitags-Hinweis nur als kleine rote Zeile im Zeitplan-Reiter, nicht in der Meldung; Plan startet trotzdem 9:00. |
| 10 | Neustart, Ummeldung Roth | ~ | 2 | nein (Rat aus „Letzter Import“) | Alles noch da. Neues PDF eingelesen → 4 Meldungen für Flocke; nach Rat neue gelöscht, alte geändert. „Ummeldung zu spät“: Enter = Nein → zweimal im Kreis, dann Ja. Zeitplan danach mit Überschneidungen, neu verteilt. |
| 11 | Ergebnisse Teil A + B | ~ | 1 | nein | Eingabe wie Excel. 41 Punkte sauber abgefangen. Abbruch/Disqualifikation per Auswahlliste. Rücknahme der Disqualifikation wirkte nur auf eine Zeile, ohne Hinweis – Fläche-Zeile erst im zweiten Anlauf korrigiert. |
| 12 | Rangliste | ✓ | 0 | nein | Sieger und geteilter Platz klar, Erklärsätze unter der Tabelle verständlich. |
| 13 | Ausdrucke | ✓ | 0 | nein | Ergebnisliste, 24 Bewertungsbögen, Etiketten je ein Klick. |
| 14 | Sicherung + Neustart | ✓ | 1 | nein | Sicherung aller Termine als ZIP (1. Versuch im Ersatz-Datei-Fenster ohne Wirkung, Werkzeug). Nach Neustart alles da. |
| 15 | Freies Ausprobieren + Hilfe | ✓ | 0 | ja | PO-Wechsel per Datum am fertigen Termin ohne Rückfrage ausprobiert; Hilfe-Suche gelesen. |

## 2. Stolpersteine

**F1 – Übersprungene CSV-Zeilen gehen still verloren** (erheblich) – A5/A7, Reiter Teilnehmer/Formular-Import
- Gesehen: Meldung „Import abgeschlossen“, erste Zeile „17 Teilnehmer importiert.“, erst darunter „3 Zeile(n) übersprungen: Zeile 13 (Ina Ilg): DK LK 3 wird in diesem Termin nicht angeboten. …“ (dazu Jan Jung, Kai Krüger). Tobias hat Enter gedrückt. Nach dem nächsten Import (PDFs) zeigt „Letzter Import“ nur noch den PDF-Import – die drei Namen stehen nirgends mehr (weder Teilnehmerliste noch Übersicht).
- O-Ton: „17 importiert, passt.“ – Tobias hätte es gar nicht bemerkt; aufgefallen ist es nur dem Tester in der vollständigen Werkzeugausgabe. Am Prüfungstag stünden drei Mitglieder vor der Tür, die nicht auf der Liste sind.
- Vermutung: Das betrifft jeden, der Meldungen nur anliest.
- Vorschlag Tobias: Abgelehnte Meldungen als eigene rote Zeile/Liste im Reiter Teilnehmer behalten („3 Meldungen nicht übernommen – anzeigen“), bis man sie erledigt; erste Zeile der Meldung: „17 übernommen, 3 NICHT übernommen“.

**F2 – Rücknahme einer Disqualifikation wirkt nur auf einen Start, ohne Hinweis** (erheblich) – A11 Teil B, Ergebniserfassung
- Gesehen: Disqualifizieren übertrug sich beim Speichern („Auch disqualifiziert (gleicher Hund): Nr. 121 Frank Fuchs (Flächensuche).“). Beim Zurücknehmen in der Trümmer-Zeile und Speichern nur „1 Teilnehmer gespeichert.“ – Pauls Fläche-Zeile blieb „Sozialverträglichkeit … disqualifiziert“. Die Hilfe sagt: „Zurücknehmen lässt sich die Disqualifikation nur je Start.“ – in der Oberfläche steht das nirgends.
- O-Ton: „Ich hab's doch zurückgenommen – warum ist der in der Fläche immer noch raus?“
- Vorschlag: Beim Zurücknehmen fragen „Paul ist auch in Fläche LK 2 disqualifiziert – dort ebenfalls zurücknehmen?“ oder wenigstens in der Statuszeile darauf hinweisen.

**F3 – Enter bei „Startnummern fehlen – jetzt vergeben?“ (Vorauswahl Ja) nummeriert zu früh** (mittel) – A5/A6/A10
- Gesehen: Nach jedem Import „20 Teilnehmer haben noch keine Startnummer. Jetzt „Fehlende Startnummern vergeben“?“ mit Vorauswahl „Ja“. Enter vergab Nummern, bevor Kira (zwei Meldungen) bereinigt war → nach dem Löschen Lücke bei Nr. 41. In A10 bekam die doppelte Roth-Meldung sofort Nummern (41, 105).
- Enter hat hier also etwas Ungewolltes bewirkt (klein, aber sichtbar auf dem Aushang).
- Vorschlag: Nicht nach jedem Import fragen, oder Vorauswahl „Nein“ solange es noch Hinweise (doppelte Meldungen) gibt.

**F4 – Import-Meldungen: erste Zeile täuscht** (mittel) – A6, A10
- Gesehen: 4 PDFs eingelesen → „4 Teilnehmer importiert.“ – tatsächlich Sommer abgelehnt (Zeile 3), Roth ergab 2. In A10 „2 Teilnehmer importiert.“ – darunter „Derselbe Hund war schon gemeldet – mögliche Ummeldung oder doppelte Meldung …“.
- O-Ton: „Vier Dateien, vier Teilnehmer – passt doch.“
- Vorschlag: Erste Zeile nach Dateien zählen: „3 von 4 Formularen übernommen, 1 abgelehnt“; Warnsymbol/fett, wenn etwas nicht übernommen wurde.

**F5 – Enter-Vorauswahl „Nein“ führt in Schleifen** (mittel) – A2 (Verband/Meldestelle), A10 (Ummeldung zu spät)
- Gesehen: „Ummeldung zu spät“: „Ummeldung in eine andere Leistungsklasse laut Prüfungsordnung spätestens 6 Tage vor der Prüfung. Trotzdem ändern?“ Vorauswahl „Nein“ → zurück im Dialog, nichts gespeichert, kein Hinweis → OK → gleiche Frage. Ebenso „Verband und Meldestelle sind leer … Trotzdem jetzt speichern?“ beim Termin-Anlegen.
- Positiv: Bei „Datum in der Vergangenheit“ und beim Anmeldeformular hat genau diese Vorauswahl Tobias vor einem Fehler bewahrt (Tippfehler 2026, Formular ohne Meldestelle). Bei „Alle Startnummern zurücksetzen“ und „Teilnehmer löschen“ ebenso Schutz.
- Vorschlag: Knöpfe benennen statt Ja/Nein („Trotzdem ummelden“ / „Zurück zur Maske“), damit man ohne Lesen weiß, was Enter tut.

**F6 – Unerlaubte Kombination (DK + ED) wird ohne Stopp gespeichert** (mittel) – A4
- Gesehen: Wolf/Susi DK LK 1 + Fläche LK 1 → gespeichert, danach unten rot: „Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine Mischung. Anders gemeldet: Susi (Wanda Wolf, 2 Meldungen). …“ + Warndreieck (Bild NB_A04_Kombination).
- Vermutung: Bei mehr Teilnehmern rutscht der Hinweis unter dem Blick weg.
- Vorschlag: Beim OK im Teilnehmer-Dialog direkt fragen („Susi ist schon im Dreikampf gemeldet – trotzdem speichern?“).

**F7 – Freitags-Hinweis zu leise** (mittel) – A9b, Reiter Zeitplan
- Gesehen: Beim Anlegen nichts. Nach „Automatisch verteilen…“ ab 9:00 Meldung nur „Alle 7 Prüfungen mit 17 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“ Nur eine kleine rote Zeile über den Spalten: „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“ (Bild NB_A09b_Freitag). Plan beginnt trotzdem um 9:00.
- O-Ton: „Keine Überschneidungen – super. … Ach, da steht ja was in Rot.“ (erst auf dem Foto bemerkt)
- Vorschlag: In die Abschlussmeldung aufnehmen oder Startzeit beim Verteilen auf 12:00 vorschlagen.

**F8 – „Neue PO“ – was ändert sich? Keine Zusammenfassung** (mittel) – A1, Hilfe → PO Stand
- Gesehen: „PO Stand“ nennt nur die Gültigkeitszeiträume und „Maßgeblich ist das Prüfungsdatum des Termins.“ Hilfe-Suche „neue PO“ → „1 Treffer“ (Demo-Absatz). Die Änderungen (2 ED je Hund, Ummeldung 6 Tage, Freitag ab 12 Uhr, Suchzeiten, Abbruch mit Teilpunkten/Fehlverhalten, Disqualifikation für alle Starts, kein Stechen) stehen verstreut, nur über „2027“ zu finden.
- Nachgeprüft in A15 im Programm: Hilfe-Suche „2027“ → „10 Treffer“, die man einzeln mit „Weiter“ durchgehen muss. Tobias hätte nach „neue PO“ → „1 Treffer“ aufgehört; die Zusammenstellung der Änderungen oben hat der Tester durch Durchsuchen des Hilfetexts gewonnen.
- Vorschlag: Unter „PO Stand“ eine Liste „Was ist ab 01.01.2027 anders“ (5–8 Punkte), gleich mit Knopf „Neue PO vorführen“.

**F9 – Zwei Einzeldisziplinen von Hand: alles doppelt tippen** (gering) – A4
- Gesehen: Maske hat ein Feld „Prüfung*“; für Lucky zweimal den ganzen Datensatz eingegeben. Bei Termin 2 (Freitag) ebenso Richter, Prüfungsleiter, Meldestelle, Prüfungen nochmal.
- Vorschlag: Knopf „Weitere Disziplin für diesen Hund“ bzw. „Termin als Vorlage kopieren“.

**F10 – Löschfrage nennt die Prüfung nicht** (gering) – A4, A7, A10
- Gesehen: „Teilnehmer „Wolf, Wanda“ inklusive erfasstem Ergebnis wirklich unwiderruflich löschen?“ – bei Hunden mit zwei Meldungen weiß man nicht, welche Zeile gemeint ist.
- Vorschlag: „… Wolf, Wanda – Fläche LK 1 (Susi) …“.

**F11 – Datum über die PO-Grenze ändern ohne Rückfrage** (gering bis mittel) – A15, Veranstaltungsdaten
- Gesehen: Fertiger Termin mit Ergebnissen, Datum 06.03.2027 → 06.03.2026: nur die Zeile „Es gilt die bisherige Prüfungsordnung (bis 31.12.2026).“ und die Vergangenheitsfrage. Danach Rangliste „Stechen offen“ und „Jeder Hund startet nur in einer Prüfung“. Zurück: ebenfalls ohne Frage. Eine eigene PO-Rückfrage hat Tobias nie gesehen.
- Nachgeprüft: Nach dem Hin- und Zurückstellen sind Zeitplan (keine Überschneidungen), Ergebniserfassung (Abbruch Otto, Paul 50/40 und 47/33) und Auswertung unverändert.
- Einschränkung: Getestet nur Richtung Vergangenheit (Programmuhr 06.03.2027). Ob bei einem zukünftigen Datum vor 2027 eine eigene PO-Rückfrage käme, ließ sich mit dieser Uhr nicht prüfen – offen, nicht „gibt es nicht“.
- Vorschlag: Rückfrage „Damit gilt die bisherige PO: kein Hund in zwei Prüfungen, Stechen statt geteiltem Platz … – wirklich?“

**F12 – Überschneidungen nach Ummeldung nur in der Seitenleiste** (gering) – A10, Zeitplan
- Gesehen: Nach der Ummeldung rot in „Offene Starts“: „Überschneidungen (4 Team(s)) … Nr. 105 Roth: 10:30 Bernd Berg, 10:40 Bernd Berg …“ (Bild NB_A10_Ueberschneidung). Keine Meldung beim Speichern der Ummeldung.
- Vermutung: „Überschneidung“ bei zwei Starts hintereinander beim selben Richter ist für Tobias unverständlich (Mindestabstand).
- Gesehen: Der in A9 erzeugte Zeitplan-Aushang (PDF) ist nach Ummeldung und Neuverteilung veraltet; das Programm erinnert nicht daran, Tobias hat ihn nicht neu erzeugt.
- Vorschlag: Nach Ummeldung kurz melden „Zeitplan prüfen – neu verteilen?“.

**F13 – Enter löst nicht den markierten Standardknopf aus** (mittel) – A1 Demo, A9b Startfenster
- Gesehen (zweimal, reproduziert in A15): Demo-Willkommensfenster, „Weiter (60)“ ist als Standard markiert, Enter löst aber „Neue PO vorführen“ aus (Text wechselt auf „Die Demo spielt eine Prüfung am 02.01.2027 nach der neuen Prüfungsordnung …“, Knopf verschwindet). Wer die bisherige Demo sehen will und Enter drückt, bekommt unbemerkt die andere Variante (hier für die Aufgabe zufällig richtig).
- Gesehen: Startfenster nach „Anderen Termin öffnen…“: „Neuen Termin anlegen…“ markiert, Enter öffnete den ausgewählten vorhandenen Termin.
- Gesehen: Im Freitag-Dialog fügte Enter eine Leerzeile in „Meldestelle“ ein statt OK (Vermutung: Fokus noch im mehrzeiligen Feld; evtl. Werkzeug-Effekt).
- Vermutung: Der Tastaturfokus liegt auf dem ersten Knopf bzw. der Tabelle.
- Vorschlag: Fokus auf den Standardknopf legen oder die Markierung an den Fokus anpassen.

(F14 gestrichen: Nachprüfung in A15 zeigte, dass ein einfacher Klick auf die Abbruch-Zelle die Liste sehr wohl öffnet; die Fehlversuche in A11 waren Werkzeug-/Anzeigefehler – `aktiv` zeigt das kleine Listenfenster nicht, einmal falsche Tabellennummer.)

**F15 – Beenden-Rückfrage „Du hast Teilnehmer gelöscht“** (gering) – A14
- Gesehen: „Beenden nach dem Löschen: Du hast Teilnehmer gelöscht. Nach dem Beenden lässt sich das nicht mehr rückgängig machen. Programm trotzdem beenden?“ – Löschungen (Roth-Doppelmeldungen) lagen weit zurück und waren gewollt; verunsichert eher.
- Gesehen: Beim ersten Schließen vor A10 kam diese Frage NICHT, obwohl vorher auch gelöscht wurde (Wolf-Fläche, Kira-Trümmer) – Vermutung: zählt nur Löschungen seit dem letzten Programmstart.
- Lücke: Die Frage wurde nie beantwortet (das Neustart-Skript beendete das Programm bei offener Meldung); vorausgewählter Knopf und damit die Wirkung von Enter sind unbekannt. Daten waren danach vollständig.

## 3. Was gut lief
- Termin-Dialog: „Bereiche automatisch festlegen“ ein Klick, PO-Zeile unter dem Datum erscheint sofort.
- Vergangenheits-Rückfrage (Vorauswahl Nein) hat den Tippfehler 06.03.2026 zuverlässig abgefangen.
- Anmeldeformular: Warnung zu fehlender Meldestelle mit Begründung („wissen so nicht, wohin sie die Meldung schicken sollen“); Formular enthält nur angebotene Prüfungen und den Satz zu zwei ED.
- CSV-Import verstand „Dreikampf“, „LK 2“ usw.; Datei-Fenster startet in Downloads.
- PDF-Import mehrerer Dateien auf einmal; Hinweis Chip/Täto; „folgt“ wird als „Chip-Nr. fehlt“ angezeigt.
- Rote Hinweise mit Warndreieck in der Teilnehmerliste (Kombinationen, fehlende Chip-Nr., Gegenstände offen).
- Startnummer tauschen, Keine Teilnahme, Nachmeldung mit passender Nummer ohne Umnummerieren – alles sehr schnell.
- Beim Ändern der LK im Dialog sofort: „Neue Startnummer 41 aus dem Bereich 41–60 für „Trümmer LK 1“ (bisher 63).“
- Zeitplan: klare Abschlussmeldung „… keine Überschneidungen“, auch zur Pause.
- Ergebniserfassung wie Excel (Tab/Enter, Strg+S), ungültige 41 wird markiert und beim Speichern klar benannt, Rest trotzdem gespeichert.
- Disqualifikation überträgt sich auf den zweiten Start und die Statuszeile sagt es.
- Auswertung erklärt Gleichstand und geteilten Platz in ganzen Sätzen, auch auf der Ergebnisliste.
- Ausdrucke je ein Klick; Sicherung aller Termine als eine ZIP; nach Neustarts alles da.

## 4. Neue PO aus Sicht von Tobias
- **Hilfe → PO Stand:** Schnell gefunden (ganz oben im Menü), beantwortet aber nur „ja, kann es“ – nicht „was ändert sich für uns“. Für den Vorstand hätte Tobias nichts in der Hand gehabt.
- **PO-Zeile und Rückfrage im Termin-Dialog:** Die Zeile „Es gilt die neue/bisherige Prüfungsordnung …“ ist gut, wurde beim Tippfehler aber überlesen – gerettet hat die Vergangenheitsfrage. Eine eigene PO-Rückfrage ist nie erschienen, auch nicht beim Umstellen eines fertigen Termins über die PO-Grenze (getestet nur Richtung Vergangenheit; ob es bei einem zukünftigen Datum vor 2027 eine gibt, blieb offen).
- **Zwei Einzeldisziplinen:** Funktioniert (Lucky, Paul, Flocke), Zeitplan legt sie nie gleichzeitig. Von Hand lästig, weil alles doppelt getippt wird; beim PDF-Import elegant (ein Formular → zwei Teilnehmer).
- **Verbotene Kombination:** Wird erkannt und rot markiert, beim CSV/PDF-Import auch abgelehnt. Beim Eintippen aber kein Stopp – erst nachträglicher Hinweis.
- **Ummeldung:** Startnummer-Hinweis im Dialog top. Die Frage „Ummeldung zu spät“ ist richtig, aber mit Enter = Nein dreht man sich im Kreis.
- **Freitag:** Zu leise – nur kleine rote Zeile, Meldung sagt „alles gut“, Plan beginnt um 9:00.
- **Disqualifikation mit Grund und Übertragung:** Gut – Grund wählbar, zweiter Start automatisch mit disqualifiziert, Statuszeile nennt ihn.
- **Rücknahme:** Schwachstelle – nur eine Zeile, kein Hinweis auf den anderen Start (steht nur in der Hilfe).
- **Abbruch „Fehlverhalten“:** Klar, Teilpunkte bleiben stehen (75), Rangliste „Abbruch (von 5 Startern)“, Etikett „ABBR“.
- **Gleichstand/geteilter Platz:** Sehr gut erklärt, sowohl im Programm als auch auf der Ergebnisliste.
- **Demo „Neue PO vorführen“:** Gute, kurze Erklärtexte zu allen Neuerungen; auch beim schnellen „Weiter“-Drücken verständlich. Hätte Tobias für die Vorstandsfrage am meisten geholfen.

## 5. Noten
- **Installation: 2** – Anleitung auf der Website kurz und mit den Warnungen; „Assets“ ist ein Fremdwort, wird aber erklärt.
- **Erststart: 2–3** – Startfenster und Demo gut, aber die Vorstandsfrage „was ändert sich?“ beantwortet das Programm nicht an einer Stelle.
- **Termin-Ablauf: 2–3** – Fast alles klappt schnell; Abzug für still verlorene CSV-Zeilen, irreführende Import-Kopfzeilen und Ja/Nein-Schleifen.
- **Gesamt: 2–3** – Für einen ungeduldigen Nutzer sehr gut bedienbar; die gefährlichen Stellen sind die, wo Wichtiges nicht in der ersten Zeile steht.
- **Prüfungstag allein schaffen? Eher ja** – Ergebnisse, Rangliste und Ausdrucke liefen glatt; nur die Rücknahme der Disqualifikation hätte Tobias ohne Zufall falsch gelassen.

## 6. Werkzeugprobleme
- `tippe #8 06.03.2027` beim ersten Mal ohne „ok“ und ohne Wirkung (A2).
- `datei`/Enter im englischen Ersatz-Datei-Fenster: erstes Enter beim Speichern der Sicherung schloss das Fenster ohne Speichern (A14).
- A11: Die Auswahlliste für Abbruch/Disqualifikation ist ein eigenes kleines Fenster, das `aktiv` nicht zeigt; dadurch sah es so aus, als öffne ein Klick nichts. Mit `dump` nachgeprüft: Klick öffnet die Liste. Einmal falsche Tabellennummer (#16 statt #15).
- Tester-Regelabweichung offengelegt: Den Hilfetext habe ich einmal mit `text #5` in die Datei `nb_hilfe.txt` im Scratchpad gespeichert und mit grep durchsucht (entgegen „keine Dateien außer dem Protokoll“). Nicht gelöscht.
- Rechtsklick-Kontextmenü in der Teilnehmerliste nicht in `dump` sichtbar (A15).
- Nach Neustart/`schliessen` meldete `status` „Verbindung verweigert“ (erwartbar).
- Enter in Dialogen traf teils nicht den markierten Standardknopf (Fokus); unklar, ob Werkzeug oder Programm.
- Bilder: NB_A01_POStand, NB_A02_Vergangenheit, NB_A04_Kombination, NB_A09, NB_A09b_Freitag, NB_A10_Ummeldung, NB_A10_Ueberschneidung, NB_A11_TeilA (nur lokal).

## Anhang: Notizen während der Arbeit

### A0 Installation (gedanklich)
- Website: „Aktuelle Version herunterladen“ oben, Abschnitt „Installation“ mit 4 Schritten (Assets, Setup-X.Y.Z.exe, Browser-Warnung, SmartScreen „Weitere Informationen → Trotzdem ausführen“). Updates: Knopf „Version …“ oben rechts → „Nach Updates suchen“.
- Tobias: „Assets runterscrollen, exe anklicken, Warnung wegklicken – mach ich eh immer.“ Würde klappen.
- Auffällig: Auf der Website steht nichts zur neuen PO ab 2027 (Vorstand fragt genau das).

### A1 Erster Start
- Startdialog übersichtlich. Menü Hilfe hat ganz oben „PO Stand“ – gefunden ohne Suchen.
- „PO Stand“-Meldung: „Prüfungen bis 31.12.2026: VDH-Prüfungsordnung Spürhundesport, gültig ab 01.07.2022 bis 31.12.2026. Prüfungen ab 01.01.2027: VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), gültig ab 01.01.2027. Maßgeblich ist das Prüfungsdatum des Termins.“ (Bild NB_A01_POStand) → beantwortet „kann es die neue PO?“ (ja), aber NICHT „was ändert sich?“.
- Hilfe-Suche „neue PO“ → „1 Treffer“ (nur Demo-Absatz). Die Änderungen stehen verstreut in der Hilfe (Ummeldung <6 Tage, 2 ED, Suchzeiten, Freitag, Abbruch Fehlverhalten, Disqualifikation alle Starts, kein Stechen, LK3 Behältnisse) – unter Suchwort „2027“ zu finden, nicht unter „neue PO“ gebündelt.
- Demo: Im Willkommensfenster ist „Weiter (60)“ als Standard markiert; Tobias drückt Enter → es wurde aber „Neue PO vorführen“ ausgelöst (Text wechselte zu „Die Demo spielt eine Prüfung am 02.01.2027 nach der neuen Prüfungsordnung …“). Zufällig richtig für die Aufgabe; Beobachtung: Enter löst den Knopf mit Fokus aus, nicht den als Standard markierten (Vermutung: Fokus lag auf „Neue PO vorführen“).
- Demo mit häufigem frühem „Weiter“ durchgeklickt, bis „Fertig“. Erklärtexte zur neuen PO gut: zwei ED (Ida), Disqualifikation gilt für alle Starts, Abbruch Fehlverhalten mit Teilpunkten, kein Stechen/höhere Suchleistung/geteilter Platz. Kein Fehler.

### A2 Termin anlegen
- Dialog „Neuen Termin anlegen“ klar. Haken für die 7 Prüfungen, „Bereiche automatisch festlegen“ → DK1 1–20, DK2 21–40, T1 41–60, T2 61–80, B1 81–100, F1 101–120, F2 121–140.
- Tippfehler 06.03.2026: unter dem Datum erschien sofort „Es gilt die bisherige Prüfungsordnung (bis 31.12.2026).“ – Tobias hat es NICHT gelesen. Beim OK: Meldung „Datum in der Vergangenheit“: „Das Datum 06.03.2026 liegt in der Vergangenheit. Trotzdem speichern?“ – Vorauswahl „Nein“ → Enter hat vor dem Fehler bewahrt. (Bild NB_A02_Vergangenheit)
- Nach Korrektur: „Es gilt die neue Prüfungsordnung (ab 01.01.2027).“ Eine eigene PO-Rückfrage kam nicht (nur die Vergangenheitsfrage).
- Dann Meldung „Angaben für das Anmeldeformular“: „Verband und Meldestelle sind leer und fehlen dann auf dem Anmeldeformular … Trotzdem jetzt speichern?“ Vorauswahl „Nein“. Tobias drückt Enter → zurück im Dialog, drückt wieder Enter (OK) → dieselbe Meldung wieder (Schleife). Erst beim zweiten Mal gelesen, dann „Ja“. Verband/Meldestelle weiß Tobias eh nicht.
- Werkzeug: erstes `tippe #8 06.03.2027` ohne „ok“ und ohne Wirkung, zweiter Versuch klappte.

### A3 Anmeldeformular
- Reiter „Ausdrucke/Export“ → „Anmeldeformular (PDF)…“ sofort gefunden.
- Meldung „Angaben fehlen auf dem Formular“: „Verband und Meldestelle sind leer … Die Teilnehmer wissen so nicht, wohin sie die Meldung schicken sollen. … Trotzdem jetzt erstellen?“ Vorauswahl „Nein“ → Enter brach ab. Das war hier gut: zweite Warnung mit Begründung hat Tobias überzeugt, im Reiter Verwaltung Verband/Meldestelle nachzutragen.
- Danach PDF erstellt (Ablage ohne Nachfrage voreingestellt). Formular enthält nur die 7 angebotenen Prüfungen und den Satz „Je Hund bis zu zwei Einzeldisziplinen oder einen Dreikampf ankreuzen.“ – neue PO sichtbar.

### A4 Telefonmeldungen
- Maske hat nur EIN Feld „Prüfung*“. Für Vogt/Lucky (Trümmer LK 1 + Behältnisse LK 1) zwei getrennte Einträge angelegt, alle Daten doppelt abgetippt. Kein Hinweis/Knopf „zweite Disziplin für diesen Hund“ gesehen. Hinweis im Dialog bei ED: „Bei einer Einzeldisziplin gibt es nur einen Gegenstand.“
- Ohne Chip: keine Rückfrage beim Speichern, in der Liste orange „Chip-Nr. fehlt“. Passt („reiche ich nach“).
- Vermutung: Ohne Chip erkennt das Programm Lucky über Name+Rufname als denselben Hund (laut Hilfe) – sichtbar war dazu nichts, kein Fehler.
- Wolf/Susi DK LK 1 + Fläche LK 1: Beim Speichern KEINE Meldung, Eintrag wurde angelegt. Danach unten in Rot: „Hinweis: Je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt, keine Mischung. Anders gemeldet: Susi (Wanda Wolf, 2 Meldungen). Die betroffenen Zeilen sind mit einem Warndreieck markiert (Hund bzw. Nachname).“ + Warndreieck beim Hund (Bild NB_A04_Kombination). Gut sichtbar, aber Tobias hätte es beim schnellen Weiterklicken auch übersehen können (kein Stopp im Dialog).
- Fläche-Zeile gelöscht: Meldung „Teilnehmer „Wolf, Wanda“ inklusive erfasstem Ergebnis wirklich unwiderruflich löschen?“ – nennt nicht WELCHE Prüfung (beide Zeilen heißen Wolf, Wanda). Vorauswahl „Nein“ → Enter tat nichts, Tobias musste es nochmal machen und „Ja“ klicken. Danach Hinweis weg.

### A5 Mitgliederliste CSV
- Knopf „Teilnehmerliste einlesen (Excel/CSV)…“ direkt im Reiter Teilnehmer, Datei-Fenster schlägt Downloads vor. Problemlos.
- Meldung „Import abgeschlossen“ (sehr lang, ~20 Zeilen): erste Zeile „17 Teilnehmer importiert.“ – Tobias liest nur das, Enter. Übersehen: „3 Zeile(n) übersprungen: Zeile 13 (Ina Ilg): DK LK 3 wird in diesem Termin nicht angeboten … Zeile 14 (Jan Jung): Fläche LK 3 … Zeile 15 (Kai Krüger): Behältnisse LK 2 …“ und „Öfter gemeldet als erlaubt …: Kira (Gina Graf): DK LK 1, Trümmer LK 1“. Die Schreibweisen der CSV („Dreikampf“, „ED“ + „Trümmer“, „LK 1“ in getrennten Spalten – vom Tester in der Datei nachgesehen) wurden verstanden; abgelehnt wurden nur die 3 nicht angebotenen Prüfungen.
- Direkt danach Meldung „Startnummern fehlen“: „20 Teilnehmer haben noch keine Startnummer. Jetzt „Fehlende Startnummern vergeben“?“ Vorauswahl „Ja“ → Enter vergab sofort 20 Nummern – noch BEVOR die PDF-Meldungen da sind und bevor Kira (Graf) bereinigt ist. Kira bekam dadurch zwei Nummern (2 und 41). Folge siehe A7.
- Beobachtung: Gegenstände fehlen bei allen CSV-Teilnehmern („Gegenstände noch offen“) – stand auch in der Meldung.

### A6 PDF-Formulare
- Reiter „Formular-Import“ → „Anmeldeformulare (PDF) importieren…“, alle 4 auf einmal gewählt.
- Meldung „Import abgeschlossen“, erste Zeile „4 Teilnehmer importiert.“ – Tobias denkt: 4 Dateien, 4 Teilnehmer, alles gut. Tatsächlich: Roth ergab 2 Teilnehmer (Trümmer LK 2 + Fläche LK 2), Sommer wurde abgelehnt: „Meldung_Sommer.pdf: mehrere Prüfungen angekreuzt (DK LK 1, Trümmer LK 1) - je Hund sind ein Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen möglich“. Plus „Hinweis: Meldung_Thiel.pdf: „Chip-Nr.“ und „Täto-Nr.“ beide angekreuzt – als Chip-Nr. übernommen, bitte prüfen“. Erste Zeile ist irreführend (Zahl Teilnehmer ≠ Zahl Dateien), die Ablehnung steht erst in Zeile 3.
- Wieder „Startnummern fehlen … Jetzt vergeben?“ (Vorauswahl Ja) → Enter → 4 Nummern vergeben.
- Sommer/Bruno DK LK 1 von Hand nachgetragen (Socke, Chip). Ulrich „folgt“ → Liste zeigt „Chip-Nr. fehlt“.

### A7 Startnummern/Liste aufräumen
- „Fehlende Startnummern vergeben…“ → „1 Startnummer(n) vergeben.“ (Sommer = 5). Alle haben Nummern.
- Tausch: Albers markiert → „Startnummer tauschen…“ → Auswahl leer, OK grau (Enter tut nichts – gut). Liste enthält ALLE Teilnehmer aller Prüfungen (auch Trümmer-Nummern 41 ff.) – Vermutung: man könnte eine DK-Nummer mit einer Trümmer-Nummer tauschen und die Bereiche durcheinanderbringen. Otto gewählt → 1↔3 getauscht, problemlos.
- Pohl: „Keine Teilnahme“ → Anmerkung „keine Teilnahme“, bleibt in der Liste. Ein Klick, prima.
- Bemängelt: roter Hinweis „Anders gemeldet: Kira (Gina Graf, 2 Meldungen)“ + Warndreiecke. Trümmer-Zeile von Kira gelöscht (wieder „Graf, Gina“ ohne Prüfung in der Rückfrage). FOLGE des frühen Enter in A5: Trümmer LK 1 beginnt jetzt bei 42, Nummer 41 ist Lücke.
- Hahn mit Frida (Trümmer LK 1) und Emil (Fläche LK 1): kein Hinweis → Tobias nimmt an, das ist in Ordnung (zwei Hunde). Beide „Chip-Nr. fehlt“.
- Ulrich „folgt“: Liste zeigt „Chip-Nr. fehlt“ – fällt auf. Gut.
- Übersicht-Reiter: „Hinweis: Nach der Prüfungsordnung sind für eine Prüfung mindestens 8 Teilnehmer nötig. Darunter: ED LK 2 (5), DK LK 1 (5), DK LK 2 (3).“ – interessant, aber was soll Tobias damit tun?
- ERHEBLICH: Die 3 beim CSV-Import übersprungenen Mitglieder (Ina Ilg, Jan Jung, Kai Krüger – nicht angebotene Prüfungen) sind nirgends mehr sichtbar: „Letzter Import“ im Reiter Formular-Import zeigt nur noch den PDF-Import. Tobias hat die lange Meldung weggedrückt → drei Leute fehlen still.

### A8 Nachmeldung Xander
- Teilnehmer hinzufügen (Fläche LK 1, Ball, Chip) + „Fehlende Startnummern vergeben…“ → 104, andere unverändert. Problemlos, ✓.

### A9 Zeitplan
- „Automatisch verteilen…“: Haken „Mittagspause einplanen um 12:00 für 45 Min.“ gesetzt, Enter. Meldung „Zeitplan erstellt“: „Alle 7 Prüfungen mit 24 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen. Keine Pause eingefügt – bei keinem Richter steht ab 12:00 Uhr noch eine Prüfung im Plan.“ → klar verständlich, alles bis 11:20 fertig.
- Selbst geprüft: Lucky (Behältnisse 10:10 bei Abel, Trümmer 10:50 bei Berg), Paul/Fuchs (T2 9:40, F2 11:00), Flocke (T2 9:50, F2 11:10), DK-Teams nie gleichzeitig, Pohl (keine Teilnahme) nicht eingeplant. Plausibel.
- „Zeitplan (PDF)…“ → gespeichert, eine Seite je Richter. Bild NB_A09.

### A9b Freitag
- „Anderen Termin öffnen…“ → Startfenster. Tobias drückt Enter (Vorauswahl „Neuen Termin anlegen…“ ist markiert) → stattdessen wurde der markierte Samstagstermin GEÖFFNET (Zeile war ausgewählt). Kein Schaden, aber verwirrend. Zweiter Versuch per Klick.
- Neuer Termin: Verein, Ort und Verband vorausgefüllt (praktisch), Richter/Prüfungsleiter/Meldestelle/Prüfungen NICHT – alles nochmal getippt. Keine „Termin kopieren“-Möglichkeit gesehen.
- Beim Datum 05.03.2027 nur „Es gilt die neue Prüfungsordnung (ab 01.01.2027).“ – kein Wort zu Freitag beim Anlegen.
- Enter am Ende fügte im mehrzeiligen Feld „Meldestelle“ eine Leerzeile ein statt OK auszulösen (Vermutung: Fokus stand noch im Meldestelle-Feld; evtl. Werkzeug-Effekt, da vorher ein Knopf geklickt wurde). Dann OK geklickt.
- CSV eingelesen, Startnummern per Enter (Ja), „Automatisch verteilen…“ ab 09:00. Meldung nur: „Alle 7 Prüfungen mit 17 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“ – KEIN Freitag-Hinweis in der Meldung. Im Reiter steht oberhalb der Richterspalten in kleiner roter Schrift: „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“ (Bild NB_A09b_Freitag). Der Plan beginnt trotzdem um 9:00. Tobias hat die rote Zeile erst auf dem Bildschirmfoto bemerkt.

### A10 Neustart 02.03.2027, Ummeldung Roth
- Nach Neustart: Startfenster zeigt beide Termine („06.03.2027 … 24 (+1 abgemeldet)“, „05.03.2027 … 17“). Samstag geöffnet – alles da.
- Tobias liest zuerst das neue Formular ein: Meldung „Import abgeschlossen“, erste Zeile „2 Teilnehmer importiert.“ – Rest (übersehen): „Derselbe Hund war schon gemeldet – mögliche Ummeldung oder doppelte Meldung. Bei einer Ummeldung im Reiter „Teilnehmer“ erst die neu eingelesene Meldung löschen, dann die alte auf die neue Prüfung ändern: Flocke (Rita Roth): neu Trümmer LK 1, schon gemeldet in Trümmer LK 2 …“. Enter, dann wieder „Startnummern fehlen“ → Enter (Ja) → Flocke hatte 4 Meldungen (41, 63, 105, 123).
- Roter Hinweis „Anders gemeldet: Flocke (Rita Roth, 4 Meldungen)“ → jetzt schaut Tobias genauer hin, findet den Rat im Reiter Formular-Import („Letzter Import“), löscht die zwei neuen Zeilen, ändert die alten.
- Beim Ändern Trümmer LK 2 → LK 1 im Dialog sofort: „Neue Startnummer 41 aus dem Bereich 41–60 für „Trümmer LK 1“ (bisher 63). …“ – sehr gut.
- Beim OK: „Ummeldung zu spät“: „Ummeldung in eine andere Leistungsklasse laut Prüfungsordnung spätestens 6 Tage vor der Prüfung. Trotzdem ändern?“ Vorauswahl „Nein“ → Enter → zurück im Dialog, nichts gespeichert; Enter auf OK → gleiche Frage nochmal. Erst dann gelesen, „Ja“. (Bild NB_A10_Ummeldung). Bei Fläche dasselbe.
- Ergebnis: Flocke Trümmer LK 1 Nr. 41, Fläche LK 1 Nr. 105.
- Zeitplan: Flocke wurde automatisch in die LK-1-Blöcke verschoben, dadurch rot „Überschneidungen (4 Team(s)) Nr. 21 Dietz: 10:30 Anna Abel, 10:40 Clara Cramer / Nr. 105 Roth: 10:30 Bernd Berg, 10:40 Bernd Berg / …“ (Bild NB_A10_Ueberschneidung). Nicht in einer Meldung, nur in der Seitenleiste. Mit „Automatisch verteilen…“ neu erstellt → „Alle 7 Prüfungen mit 24 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“ Der Dialog warnt jetzt in Text, dass der bisherige Plan ERSETZT wird.
- Vermutung: Ein Hund mit zwei ED beim selben Richter direkt hintereinander (Roth 10:30/10:40 bei Berg) gilt als Überschneidung wegen Mindestabstand – für Tobias unverständlich, weil gleicher Richter.

### A11 Ergebnisse Teil A
- Tabelle wie Excel: Zelle anklicken, tippen, Tab weiter, Enter. Schnell. Pohl (keine Teilnahme) erscheint nicht – gut. Nicht zutreffende Disziplinen sind „–“.
- Roth Trümmer Anzeige 41 (Fehler auf dem Richterzettel): Statuszeile sofort „Höchstens 40 Punkte - 41 ist zu hoch und lässt sich so nicht speichern.“ und „Rot umrandet, so nicht speicherbar - bitte korrigieren: Nr. 41 Roth: Trümmerfeld Anzeige höchstens 40 Punkte (eingegeben: 41)“. Tobias tippt weiter. Beim Strg+S: „Nicht alle Ergebnisse gespeichert“: „Folgende Zeilen konnten nicht gespeichert werden (übrige wurden gespeichert): Roth, Rita – Trümmerfeld: Anzeige höchstens 40 Punkte (eingegeben: 41)“ – gut, nichts geht verloren. Tobias setzt 40 (müsste eigentlich die Richterin fragen).
- (KORRIGIERT, siehe F14/Werkzeug: Klick öffnet die Liste doch) Abbruch Otto „Fehlverhalten“: Klick auf die Zelle „Abbruch“ öffnete scheinbar keine Liste (2 Versuche: Klick, Doppelklick); erst Leertaste (aus dem Demo-Text gemerkt) öffnete die Liste „kein Abbruch / Ungehorsam / Verletzung Hund / Krankheit / Verletzung HF / Fehlverhalten“. Vermutung: evtl. Werkzeug-Effekt; Status danach „Abbruch“, Trümmer-Punkte bleiben stehen.
- Disqualifikation Fuchs/Paul: Leertaste → „nicht disqualifiziert / disqualifiziert (ohne Grund) / Sozialverträglichkeit / Fehlverhalten HF“ → Sozialverträglichkeit. Beim Speichern Statuszeile: „22 Teilnehmer gespeichert. Auch disqualifiziert (gleicher Hund): Nr. 121 Frank Fuchs (Flächensuche).“ – Fläche LK 2 automatisch mit disqualifiziert. Steht aber nur in der Statuszeile, keine Meldung. Bild NB_A11_TeilA.
- Teil B (Rücknahme Disqualifikation Paul): In der Trümmer-Zeile „nicht disqualifiziert“ gewählt, 50/40 eingetragen, Strg+S → Statuszeile nur „1 Teilnehmer gespeichert.“ Die Fläche-LK-2-Zeile von Paul blieb „Sozialverträglichkeit … disqualifiziert“ – die Übertragung wirkt nur beim Disqualifizieren, nicht beim Zurücknehmen, und es gibt KEINEN Hinweis darauf. Tobias hat es nur gesehen, weil die Zeile direkt darunter rot war. Von Hand zurückgesetzt, 47/33 eingetragen, gespeichert.

### A12 Rangliste
- Reiter Auswertung: Sieger DK LK 1 Albers (259 G), DK LK 2 Dietz (267 G), Trümmer LK 1 Maier (93 SG), Trümmer LK 2 Brandt (93 SG), Behältnisse LK 1 Engel (97 V), Fläche LK 1 Conrad UND Hahn/Emil (je 90, geteilter 1. Platz), Fläche LK 2 Fuchs (80 G, 1. von 1).
- Erklärung unter der Tabelle wörtlich: „Gleichstand auf Platz 1 in Fläche LK 1: Carla Conrad mit Nala (Nr. 101), Heike Hahn mit Emil (Nr. 102) (90 Punkte, Suche 50) – nach der Prüfungsordnung ab 01.01.2027 teilen sie sich den Platz. Bei gleicher Punktzahl entschied die Suchleistung in Trümmer LK 1: Heike Hahn (Suche 50) vor Volker Vogt (Suche 44).“ → Tobias versteht es sofort. Danach Roth „3. von 5“ (Platz 2 übersprungen) – logisch.
- Otto: „75 | Abbruch wegen Fehlverhalten des Hundes/Hundeführers | Abbruch (von 5 Startern)“ – Teilpunkte sichtbar. Quast „nB“ trotz 180 Punkten (Disziplin unter 70) – stimmt.

### A13 Ausdrucke
- Reiter „Ausdrucke/Export“: Ergebnisliste, „Bewertungsbögen – alle Teilnehmer (PDF)…“ (Auswahldialog, alle angehakt, Enter → „24 Bewertungsbögen gespeichert“) und „Etiketten (PDF)…“ – je ein Klick, Ablage ohne Nachfrage. Ergebnisliste enthält die Gleichstands-Sätze. Etikett Otto: „Trümmer: 75 Fläche: - Behältnis: - Gesamt: ABBR“. Keine Probleme.

### A14 Datensicherung + Neustart 06.03.2027
- Reiter „Datensicherung“ → „Sicherung erstellen…“ → ohne Passwort, Enter → Datei-Fenster mit Vorschlag „SHS-Sicherung_2026-12-16_alle-Termine.zip“. Erstes Enter im (englischen Ersatz-)Datei-Fenster schloss es ohne zu speichern, ohne Meldung (vermutlich Werkzeug). Zweiter Versuch: „Sicherung erstellt (2 Termin(e))“.
- Beobachtung: Dateiname trägt das Datum 2026-12-16, obwohl das Programm auf 02.03.2027 gestellt war (Vermutung: Simulationsartefakt).
- Beim Schließen kam: „Beenden nach dem Löschen“: „Du hast Teilnehmer gelöscht. Nach dem Beenden lässt sich das nicht mehr rückgängig machen. Programm trotzdem beenden?“ (Neustart-Skript beendete danach). Für Tobias unnötig beunruhigend – die Löschungen waren Stunden vorher und gewollt.
- Nach Neustart: beide Termine da, Auswertung vollständig (inkl. Gleichstand, Abbruch, Paul 90/80). ✓

### A15 Freies Ausprobieren + Hilfe
- PO-Wechsel am fertigen Termin: Veranstaltungsdaten → Datum auf 06.03.2026 → PO-Zeile wechselt auf „Es gilt die bisherige Prüfungsordnung (bis 31.12.2026).“ OK → nur „Datum in der Vergangenheit … Trotzdem speichern?“ → Ja → gespeichert, OHNE PO-Rückfrage, obwohl Ergebnisse da sind. Folge sofort: Auswertung „1. von 5 (Stechen offen)“ + „Stechen nötig in Fläche LK 1 …“, Teilnehmer-Hinweis „Jeder Hund startet nur in einer Prüfung. In mehreren gemeldet: Paul …, Flocke …, Lucky …“. Zurück auf 06.03.2027: ebenfalls keine Rückfrage, alles wieder wie vorher (geteilter Platz). Nichts kaputt, aber stiller Regelwechsel.
- „Alle Startnummern zurücksetzen…“: Rückfrage mit Hinweis auf 24 gespeicherte Ergebnisse, Vorauswahl „Nein“ → Enter schützt.
- Rechtsklick auf Teilnehmerzeile: Kontextmenü im Werkzeug nicht erfasst (Werkzeug).
- Nachprüfungen: Klick auf Abbruch-Zelle öffnet die Liste (F14 gestrichen). Demo erneut gestartet: Enter löst wieder „Neue PO vorführen“ aus (F13 bestätigt), Demo beendet („Demoprüfung beenden“ – Vorauswahl Nein, Ja geklickt). Hilfe im Programm: Suche „2027“ → „10 Treffer“.
- Hilfe gelesen (Suche): Zur Rücknahme steht dort „Zurücknehmen lässt sich die Disqualifikation nur je Start.“ – also gewollt, aber nur in der Hilfe, nicht in der Oberfläche. Zu zwei ED von Hand: nichts gefunden, nur zum PDF-Import („Dann entstehen zwei Teilnehmer, jeder mit seinem Gegenstand“).
