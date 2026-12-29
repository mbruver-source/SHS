## Was ist neu in 1.0.67

### Neue Oberfläche

Das Programm sieht neu aus und ist einfacher zu bedienen. Links steht jetzt eine **Seitenleiste** in der Reihenfolge eines
Prüfungstermins: Vorbereiten, Prüfungstag, Abschluss. Der neue **Überblick** zeigt, was als Nächstes ansteht. Alle bisherigen
Funktionen sind noch da; wo etwas hingekommen ist, steht in der Hilfe unter „Früher hier, jetzt dort“.

- **Ergebnisse eintragen:** Startnummer tippen, Enter, Punkte tippen. Gelb heißt „noch nicht gespeichert“, halbe Eingaben bleiben
  rot stehen, und die letzte Eingabe lässt sich vor dem Speichern zurücknehmen.
- **Zeitplan:** Blöcke lassen sich mit der Maus verschieben, auch zu einem anderen Richter. Eine feste Mittagspause teilt eine laufende
  Prüfung zwischen zwei Teams. „Automatisch verteilen“ vermeidet Überschneidungen besser.
- **Startfenster:** „Sicherung wiederherstellen…“ geht direkt, auch auf einem neuen Rechner ohne Termin.
- Das Programmfenster öffnet sich maximiert.

### Disqualifikation ab 01.01.2027: bitte aktualisieren

Bei Prüfungen ab 2027 gilt eine Disqualifikation wegen **unsportlichen Verhaltens des Hundeführers** für alle Starts dieser Person,
auch mit einem zweiten Hund. Das Programm nennt die betroffenen Starts und fragt nach. Version 1.0.66 überträgt sie nur auf die
Starts desselben Hundes. Aktualisiert deshalb alle PCs und den Web-Server vor der ersten Prüfung 2027.

### Richter tragen am Handy ein

Unter Windows richtet das Programm die Web-Version jetzt selbst ein: Ansicht **„Richter am Handy“**, einmal zu Hause mit Internet
vorbereiten, am Prüfungstag nur noch „Starten“. Fehlende Hilfsprogramme (WSL, Podman) installiert es nach Rückfrage. Es lädt
immer die Web-Version, die zum installierten Programm passt.

- Die Seiten am Handy sind neu gestaltet. Richter können wählen, welche Disziplin sie richten, und sehen dann nur ihre Starts.
- Beim Holen der Ergebnisse gilt der Wert, der geändert wurde, am PC oder im Web. Haben beide denselben Wert geändert, gilt das Web,
  und der Bericht nennt beide Werte.

### Ausdrucke

- Chipnummernliste mit Kästchen „Geprüft“, Ergebnisliste mit Verein und Richtern im Kopf.
- Im Anmeldeformular lässt sich der Name in das Unterschriftsfeld tippen.
- Der Bewertungsbogen nennt den Gegenstand der Behältnisstrecke immer, auch lange Namen vollständig.

### Behobene Fehler aus früheren Versionen

- Änderungen an Termindaten, Checkliste, Startzeit im Zeitplan und Abrechnung gingen beim Schließen verloren, wenn danach nichts anderes
  gespeichert wurde.
- Wer in der Ergebnistabelle eine Ziffer auf einem Feld mit „–“ tippte, konnte Punkte eines anderen Starts überschreiben.
- Das Holen aus dem Web überschrieb Änderungen am PC ohne Hinweis.
- Punkte für Starter ohne Startnummer kamen beim Holen nicht an. Das Programm warnt jetzt vor dem Veröffentlichen und ordnet beim
  Holen über Name, Hund und Prüfung zu, wenn das eindeutig ist.
- Speicherten zwei Personen im Web denselben Start, gingen Punkte der einen ohne Hinweis verloren.
- „Termin löschen“ und „Benutzer löschen“ im Web fragten nicht nach.
- „Ergebnisse wiederherstellen…“ konnte Punkte in einen inzwischen umgemeldeten Start schreiben.
- Nach einem Klick auf ein schon gewähltes Punktefeld ging die erste getippte Ziffer verloren.
- **Sicherheit:** weitere Absicherungen der Web-Version und beim Einlesen von Dateien.

### Vor dem Aktualisieren

- Aktualisiert nicht während einer laufenden Prüfung.
- Nutzt ihr die Web-Version: vorher alle Ergebnisse holen, danach offene Seiten auf den Handys neu laden.
