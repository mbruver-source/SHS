## Was ist neu in 1.0.68

Diese Version behebt Fehler und bringt die mitgelieferten Bausteine auf den neuesten Stand. An der Bedienung ändert sich nichts.

### Ausdrucke

- **Dreikampf-Bogen:** Ein langer Grund bei Abbruch oder Disqualifikation ergibt keine dritte Seite mehr.
- **Listen:** Lange Namen mit Bindestrich ragen nicht mehr in die Nachbarspalte, und der Bindestrich geht beim Umbruch nicht mehr verloren.

### Termine und Sicherung

- Die automatischen Kopien von Terminen mit fast gleichem Namen (zum Beispiel „A“ und „A-“) verdrängen sich nicht mehr gegenseitig.
- „Rückgängig“ nach dem Löschen holt jetzt auch Teilnehmer mit sehr langen Angaben aus älteren Versionen zurück.
- Ist eine Sicherungsdatei beschädigt, erscheint eine verständliche Meldung.

### Web-Version

- **Veröffentlichen:** Sind Angaben zu lang oder enthalten sie unzulässige Zeichen, nennt das Programm vorher die betroffenen Teilnehmer und
  Felder auf einmal (bei sehr vielen die ersten 15). Gekürzt wird nichts.
- Unzulässige Zeichen in einer Eingabe führen zu einer verständlichen Meldung statt zu „Fehler im Programm“.
- Nach einem Update können mehrere Richter gleichzeitig denselben Termin öffnen, ohne dass es zu einem Fehler kommt.
- Punkte nimmt das Web jetzt genauso streng an wie das Programm am PC: nur Ziffern, zum Beispiel nicht „+5“.
- PostgreSQL 16.16 und Python 3.14.11. Vorhandene Termine laufen ohne Umwandlung weiter.

### Sicherheit

- Eine weitere Absicherung und aktualisierte Bausteine.
- Neu sind **Stücklisten** unter „Assets“ (`SHS-Stueckliste-….cdx.json`). Darin steht, welche fremden Bausteine in welcher Version enthalten
  sind. Zum Installieren braucht ihr sie nicht.

### Vor dem Aktualisieren

- Aktualisiert nicht während einer laufenden Prüfung.
- Nutzt ihr die Web-Version: vorher alle Ergebnisse holen, danach offene Seiten auf den Handys neu laden.
- Für Prüfungen ab 01.01.2027 braucht ihr auf allen PCs und dem Web-Server mindestens Version 1.0.67.
