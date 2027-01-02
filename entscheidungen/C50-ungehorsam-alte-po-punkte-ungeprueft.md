# C50: Ungehorsam nach alter PO, eingetragene Punkte der laufenden Disziplin zählen mit

- **Status:** akzeptiertes Restrisiko
- **Bereich:** Ergebniserfassung (Desktop und Web), Prüfungen bis 31.12.2026
- **Datum:** 16.12.2026 (Marco, Funktionstest der neuen PO)

## Entscheidung

Bei einem Abbruch wegen Ungehorsams nach der bisherigen PO bleibt die abgebrochene Disziplin leer (R7, Marco
01.11.2026; so steht es im Handbuch). Das Programm prüft das nicht: Trägt die Prüfungsleitung die Punkte der
laufenden Disziplin trotzdem vom Bogen ein, zählen sie in Auswertung, Ergebnisliste, Bogen und Etikett mit. Das
bleibt so, ohne Rückfrage beim Speichern.

## Grund

Es betrifft nur Prüfungen bis zum 31.12.2026, also nur noch die letzten zwei Wochen. Das Handbuch sagt schon,
dass die Disziplin leer bleibt. Beim Dreikampf weiß das Programm nicht sicher, welche Disziplin bei Abbruch lief.
Eine Rückfrage wäre deshalb unscharf.

## Wann neu bewerten

Wenn eine Rückmeldung zeigt, dass Punkte einer abgebrochenen Disziplin in eine Wertung nach alter PO eingegangen
sind und das Ergebnis schon veröffentlicht wurde.

## Fundstellen

- `berichte/Funktionstest-2026-12/pruefungsleitung.md`, Befund H1
- `historie/2026-12.md`, Abschnitt „16.12.2026: Funktionstest der neuen PO, Befunde umgesetzt (Marco)“
