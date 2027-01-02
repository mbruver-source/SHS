# C54: Web-Version: drei seltene Randfälle beim Holen, Stoppen und Löschen

- **Status:** akzeptiertes Restrisiko
- **Bereich:** Web, Desktop
- **Datum:** 29.12.2026 (Marco, Auswertung der neuen Oberfläche)

## Entscheidung

Diese drei Fälle bleiben, wie sie sind:

1. War die Termin-Datei beim Zurückholen gesperrt und gehen danach die Programmeinstellungen verloren, kann ein Web-Termin
   fälschlich als geholt gelten.
2. Ändert ein Richter im älteren von zwei Web-Terminen derselben Datei einen überholten Wert und stellt ihn zurück, kommt
   beim Stoppen kein Hinweis. Am PC geht nichts verloren.
3. Speichert ein Richter genau in dem Sekundenbruchteil, in dem der Web-Termin gelöscht wird, ist diese Eingabe weg.

## Grund

In der Praxis kaum zu erwarten. Vor dem endgültigen Löschen vergleicht das Programm immer noch einmal mit der geöffneten
Termin-Datei. Weitere Absicherungen hätten das Release verschoben.

## Wann neu bewerten

Wenn eine Rückmeldung zeigt, dass Eingaben fehlen, oder wenn mehrere Vereine gleichzeitig auf einem Server arbeiten.

## Fundstellen

- `historie/2026-12.md`, Abschnitt „29.12.2026: Auswertung, Disziplinwahl am Handy, langer Gegenstand (Marco)“
- `db_sync.py`, `web_beleg.py`, `desktop_container.py`
