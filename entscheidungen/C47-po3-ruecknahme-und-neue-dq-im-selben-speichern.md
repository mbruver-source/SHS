# C47: Rücknahme und neue Disqualifikation desselben Hundes in einem Speichern

- **Status:** überholt (23.12.2026, Marco)
- **Bereich:** Desktop
- **Datum:** 15.12.2026 (Marco, Gegenprüfung der neuen PO)

## Überholt seit 23.12.2026

Setzen, Grundwechsel und Rücknahme gelten jetzt sofort bei der Auswahl für alle betroffenen Starts, nach einer
Rückfrage. Gespeichert wird der Endstand aller Zeilen in einem Aufruf (`db_disqualifikation.setze_status_mehrere`),
unabhängig von der Zeilenreihenfolge. Der Text darunter beschreibt den früheren Stand.

## Entscheidung

Ist bei einer Prüfung ab 01.01.2027 Start B eines Hundes disqualifiziert und Start A nicht, und nimmt jemand in
EINEM „Alle speichern“ die DQ von B zurück und disqualifiziert A neu, hängt das Ergebnis von der Reihenfolge der
Zeilen ab: Steht B vor A, ist B danach wieder disqualifiziert (PO3) und wird im Hinweis „Auch disqualifiziert“
genannt. Steht A vor B, bleibt die Rücknahme. Das bleibt so.

## Grund

Der Fall ist selten und fachlich widersprüchlich (nach der PO gilt eine DQ für alle Starts des Hundes). Der
Hinweis in der Statuszeile zeigt das Ergebnis, die Rücknahme ist danach je Start möglich und hält.

## Wann neu bewerten

Wenn eine Rückmeldung aus einer Prüfung zeigt, dass der Fall vorkommt.

## Fundstellen

- `historie/2026-12.md`, Abschnitt „15.12.2026: Text der neuen Prüfungsordnung liegt vor (Marco)“
- `db_disqualifikation.py` (`dq_vorschau`, `setze_status_mehrere`), `desktop_ergebnis_dq.py`
