## Was ist neu in 1.0.65

**Notizen in der Ergebniserfassung**
- Hat ein Richter im Online-Bewertungsbogen eine Notiz geschrieben, zeigt die Ergebniserfassung sie
  als kleines Symbol oben rechts in der Zelle der Disziplin. Fährt man mit der Maus darüber, erscheint
  der Text.
- Ein Doppelklick auf das Symbol oder ein Rechtsklick mit „Notiz zu …“ öffnet die Notiz zum Lesen
  und Bearbeiten (höchstens 500 Zeichen). Ein Doppelklick neben das Symbol bearbeitet wie bisher
  die Punkte.

**Skizze und Verleitungs-Hinweis im Online-Bewertungsbogen**
- Im Online-Bogen lässt sich die Lage des Fundes wie auf dem Papierbogen angeben: beim Trümmerfeld und
  bei der Flächensuche ein Feld im 3×3-Raster, bei der Behältnisstrecke Behältnis-Nr. und Kammer-Nr.
  passend zur Leistungsklasse.
- Der Bogen zeigt den Verleitungs-Hinweis wie der Papierbogen.
- Beim Zurückholen aus dem Web kommen die Angaben ins Programm, und der Bericht nennt ihre Zahl. Der
  gedruckte Bewertungsbogen trägt sie ein: Kreuz im Raster, eingekreistes Behältnis, Kammer-Nr. auf
  der Linie.

**Verbesserungen und Korrekturen**
- **Web-Verbindung:** Eine Web-Adresse mit Leerzeichen oder Steuerzeichen im Servernamen wird mit einer
  verständlichen Meldung abgelehnt.
- **Etiketten-Ergebnisliste:** Ohne Teilnehmer entsteht eine leere Seite statt einer PDF ohne Seiten.
- **CSV-Import:** Fehlermeldungen nennen auch bei Leerzeilen in der Datei die richtige Zeilennummer.
- **Technik:** Das Programm läuft jetzt mit Python 3.14 (Installer, macOS- und Linux-Pakete,
  Container-Image). An der Bedienung ändert sich dadurch nichts.
