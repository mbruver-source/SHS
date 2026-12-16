## Was ist neu in 1.0.66

### Neue Prüfungsordnung ab 01.01.2027: bitte vorher aktualisieren

Ab dem 01.01.2027 gilt die neue VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS). Das Programm kennt sie
**ab dieser Version (1.0.66)**; ältere Versionen werten auch Termine ab 2027 nach der bisherigen PO. Diese
Version kennt beide Fassungen und wählt selbst nach dem **Prüfungsdatum des Termins**: Termine bis 31.12.2026 werden
wie bisher gewertet, Termine ab 01.01.2027 nach der neuen PO. Umstellen musst du nichts. Welche Fassung
für einen Termin gilt, zeigt **„Hilfe → PO Stand“**, beim Anlegen auch die Zeile unter dem Datum.

**Vor der ersten Prüfung 2027 bitte aktualisieren:**
- **Alle PCs, auf denen ihr dieselben Termine bearbeitet.** Ältere Versionen werten Termine ab 2027 noch
  nach der bisherigen PO und kennen die neuen Abbruch- und Disqualifikationsgründe nicht.
- **Den Web-Server**, falls Richter die Ergebnisse im Browser eintragen (neues Container-Image), damit
  Bogen und Ergebnistabelle die neuen Gründe und Verleitungen zeigen.
- **Anmeldeformulare** für Prüfungen ab 2027 mit dieser Version neu erzeugen: Sie erlauben zwei
  Einzeldisziplinen je Hund.

**Was sich ab 2027 im Programm ändert:**
- **Zwei Einzeldisziplinen oder ein Dreikampf je Hund** (keine Mischung). Für die zweite Disziplin gibt
  es in der Teilnehmerliste „Weitere Disziplin für diesen Hund…“; Formular- und CSV-Import nehmen zwei
  Einzeldisziplinen an, die Teilnehmerliste weist auf unzulässige Meldungen hin, und „Automatisch
  verteilen…“ legt die Starts eines Hundes nicht übereinander.
- **Derselbe Hund** wird an Chip- oder Tätowiernummer erkannt, sonst an Hundeführer und Rufname. Trag
  die Chipnummer deshalb möglichst bei jeder Meldung ein.
- **Disqualifikation gilt für alle Starts des Hundes an diesem Tag.** Das Programm überträgt sie und
  sagt dir, welche Starts betroffen sind. Als Gründe stehen die der PO zur Auswahl.
- **Jeder Abbruch endet mit einer Teilbewertung** der bis dahin erbrachten Punkte, mit dem Eintrag für
  die Leistungsurkunde. Neu ist der Grund „Fehlverhalten des Hundes/Hundeführers“.
- **Kein Stechen mehr:** Bei gleicher Endpunktzahl entscheiden die Suchpunkte, sonst teilen sich die
  Teams den Platz. Auswertung und Ergebnisliste nennen das.
- **Freitagsprüfungen:** Der Zeitplan weist darauf hin, wenn eine Prüfung an einem Freitag vor 12:00
  Uhr beginnt.
- **Ummeldung** in eine andere Leistungsklasse weniger als 6 Tage vor der Prüfung: Das Programm fragt
  nach.
- **Bewertungsbogen** (Papier und Web) mit den neuen Verleitungen je Disziplin und Leistungsklasse; der
  Behältnis-Bedarf rechnet in LK 3 mit den materialähnlichen Gegenständen.
- Die **Demoprüfung** lässt sich wahlweise nach der neuen PO vorführen.

### Weitere Verbesserungen
- Der Kopf des Hauptfensters zählt Starts, Hunde und Hundeführer getrennt.
- Die Ergebnisliste hat eine Spalte „Hund“.
- Ein neuer Termin kann Richter und Angebot aus einem früheren Termin übernehmen.
- Web: Suche nach Startnummer, Zählstand „bewertet/offen“, Fehlermeldungen springen zur betroffenen
  Zeile, am Handy bleibt die Tabelle lesbar.
- Bei großen Prüfungen sind Import, Ansichtswechsel und Web-Export spürbar schneller.
- **Sicherheit:** weitere Absicherung bei der Anzeige importierter Namen.
