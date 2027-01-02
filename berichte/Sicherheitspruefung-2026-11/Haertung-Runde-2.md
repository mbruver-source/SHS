# Härtungspunkte der zweiten Durchsicht (28.11.2026), behoben mit Version 1.0.64

Die zweite Durchsicht (nur lesend, Experimente auf Kopien) fand fünf Punkte mit Härtungsbezug. Normale Bedienung löst
keinen davon aus; vier betrafen nur manipulierte Dateien oder einen ungewöhnlichen Zufall. Marco hat die Umsetzung am
28.11.2026 freigegeben. H1 bis H4 sind seit Version 1.0.64 behoben, H5 bleibt als akzeptiertes Restrisiko
(`entscheidungen/C45-statuszeilen-ohne-plaintext.md`). Tests: `test_funde_durchsicht2.py`.

Der Bericht nennt bewusst keine Skripte oder Nachstellungen.

| Nr. | Bereich | Beobachtung | Behebung | Status |
|---|---|---|---|---|
| H1 | Öffnen von Termin-Dateien (`db_verbindung.py`) | Die Prüfung beim Öffnen kontrollierte keine Textlängen und keine Typen einzelner Veranstaltungsfelder; eine manipulierte Datei konnte einzelne Ausdrucke scheitern lassen. | Obergrenzen für Textlängen (300 Zeichen je Teilnehmerfeld, 600 je Veranstaltungsfeld, weit über den Eingabegrenzen, damit Altdaten offen bleiben) und Typprüfung der Textfelder beim Öffnen. | behoben (1.0.64) |
| H2 | Startnummern (`db_stamm.py`) | Die Datenebene prüfte Startnummern und Startnummern-Bereiche nicht; nur die Oberfläche begrenzte auf 1 bis 999. Fremddateien konnten unsinnige Bereiche oder Nummern einschleusen. | Prüfung in `set_veranstaltung` (lesbar, 1 bis `HOECHSTE_STARTNUMMER`, keine Überschneidung) und in `add_teilnehmer` (ganze Zahl im erlaubten Bereich, kein Wahrheitswert). | behoben (1.0.64) |
| H3 | Wiederherstellen aus der Sicherung (`db_sicherung.py`) | Sehr lange Dateinamen (nahe 255 Zeichen) wurden akzeptiert; beim Wiederherstellen kommen Vorsatz und Endung der temporären Datei dazu. | Namen über 200 Zeichen gelten als unsicher und werden abgelehnt. | behoben (1.0.64) |
| H4 | Web-Verwaltung (`app_web.py`) | Das Aufräumen abgelaufener Downloads iterierte ohne Sperre über ein von mehreren Threads verändertes Verzeichnis; gleichzeitige Anfragen konnten einen Fehler auslösen. | Iteration über eine Kopie, Entfernen mit `pop(…, None)` und Überspringen bereits entfernter Einträge. | behoben (1.0.64) |
| H5 | Desktop-Statuszeilen | Namen mit echten HTML-Tags würden in Statuszeilen formatiert angezeigt. | Keine; kosmetisch, ein `QLabel` lädt nichts nach. | akzeptiert (C45), überholt, siehe Nachtrag |

## Nicht ausgelöst

H3 (Namenslänge im Wiederherstellen) und H4 (Thread-Rennen) wurden in der Durchsicht nicht ausgelöst, sondern aus dem
Code abgeleitet; die Behebung ist eine Vorsichtsmaßnahme.

## Nachtrag 02.01.2027 zu H5

Die Aussage „ein `QLabel` lädt nichts nach“ war falsch. C45 ist überholt, die Statuszeilen zeigen reinen Text
(`entscheidungen/C45-statuszeilen-ohne-plaintext.md`).
