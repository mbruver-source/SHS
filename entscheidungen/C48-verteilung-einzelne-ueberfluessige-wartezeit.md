# C48: Automatische Verteilung lässt selten eine überflüssige Wartezeit stehen

- **Status:** akzeptiertes Restrisiko / abgelehnt
- **Bereich:** Desktop (Zeitplan), Daten (`db_zeitplan`)
- **Datum:** 15.12.2026 (Marco, Verifikation der Verteilung nach neuer PO)

## Entscheidung

Ab der neuen PO zieht „Automatisch verteilen…“ auch die beiden Einzeldisziplin-Starts eines Hundes auseinander.
Steht nach der bisherigen Verteilung noch ein Hund doppelt, wird einschließlich der Einzeldisziplin-Blöcke neu
entzerrt. Dabei kann selten eine Pause „Wartezeit“ bzw. „Wartezeit (DK)“ stehen bleiben, ohne die der Plan
ebenfalls ohne Überschneidung wäre (im Zufallstest 2 von 400 Fällen, beide mit 30 Minuten Mindestabstand). Das
bleibt so.

Ebenso bleibt, dass ein Einzeldisziplin-Block beim Entzerren ohne Grenze an andere Stellen der Spur rücken darf
(beim Dreikampf hält eine Grenze ihn vor offenen Blöcken derselben Leistungsklasse). Ein eigener Test dafür fehlt;
im Zufallstest änderte das nie die Zahl der Überschneidungen.

## Grund

Der Plan enthält keine Überschneidung, er ist nur etwas länger als nötig, und der Vorschlag bleibt danach frei
von Hand änderbar (Wartezeit löschen). Eine bessere Lösung bräuchte eine aufwendigere Suche.

## Wann neu bewerten

Wenn eine Rückmeldung aus einer Prüfung zeigt, dass überflüssige Wartezeiten stören.

## Fundstellen

- `historie/2026-12.md`, Abschnitt „15.12.2026: Gesamtprüfung der PO-Umsetzung, Befunde umgesetzt (Marco)“
- `db_zeitplan.py` (`automatische_zeitplan_verteilung`, `_DkEntzerrer`)
