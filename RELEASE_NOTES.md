## Was ist neu in 1.0.64

**Vorbereitung auf die neue Prüfungsordnung (ab 01.01.2027)**
- **Auswertung:** Haben ab dem 01.01.2027 mehrere Teilnehmer gleich viele Punkte auf Platz 1, steht
  unter der Tabelle ein Hinweis, dass sie sich den Platz teilen.
- **Mindestzahl:** Hat eine Prüfung (Art und Leistungsklasse) weniger als 8 Teilnehmer, erscheint ein
  Hinweis im Reiter „Übersicht“ und im Richter-Bedarf-PDF. Gesperrt wird nichts.
- **Mindestalter:** Wäre ein Hund am Prüfungstag jünger als 15 Monate, fragt das Programm beim Speichern
  nach. Die vorgewählte Antwort ist „Nein“.
- **Hunde je Hundeführer:** Ein Hinweis erscheint, wenn ein Hundeführer mehr als zwei Hunde gemeldet hat
  oder wenn derselbe Hund in mehr als einer Prüfung steht. Auch das sperrt nichts.
- **Läufige Hündinnen:** Das Handbuch erklärt, wie man sie im Zeitplan ans Ende setzt.

**Verbesserungen und Korrekturen**
- Ein „&“ in Checklistenpunkten und Richternamen wird jetzt richtig angezeigt und nicht mehr verschluckt.
- **Formular-Import:** Nach einem Schreibfehler erscheint nur noch eine Fehlermeldung statt zwei.
- **Demo:** Das Erklärfenster springt nach dem 01.01.2027 nicht mehr mehrfach in Schritt 13.
- **Datumsanzeige:** Jahre unter 1000 erscheinen vierstellig, sodass der Wert wieder einlesbar ist
  (CSV-Export und Teilnehmer-Dialog).
- **Gegenstände:** Bei Dreikampf Leistungsklasse 3 gelten „Ball“ und „ball“ als derselbe Gegenstand.
- **Anmeldeformular-PDF:** Sehr lange Angaben zu Verband und Ort laufen nicht mehr aus dem Kopfkasten,
  sie werden mit „…“ gekürzt.
- **Zurückholen aus dem Web:** Der Bericht auf der Web-Seite und in der Kommandozeile nennt jetzt auch
  geänderte Disqualifikationen und Abbrüche sowie übernommene und gelöschte Notizen, wie im Programm.
- **Web-Verbindung:** Die Upload-Grenze im Programm (100 MB) passt zum Server. Eine ungültige
  Wartezeit-Angabe des Servers führt zu einer verständlichen Meldung. Unvollständige Antworten mit
  fehlerhaften Einträgen brechen das Zurückholen nicht mehr ab.
- **Handbuch:** ergänzt um den macOS-Erststart, die neuen Hinweise, den Anmeldeschutz und die
  automatische Kopie.
- **Sicherheit:** Weitere Absicherungen beim Öffnen und Wiederherstellen von Termin-Dateien und bei der
  Web-Verwaltung.
