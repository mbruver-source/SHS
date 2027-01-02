# C49: Mischbetrieb mit Version 1.0.65 kann alte Abbruch- und DQ-Gründe zurückbringen

- **Status:** akzeptiertes Restrisiko / abgelehnt
- **Bereich:** Daten (Termin-Datei, Spalten `abbruch_grund_neu` und `dq_grund`), Desktop
- **Datum:** 16.12.2026 (Marco, Funktionstest der neuen PO)

## Entscheidung

Wird ein Termin nach der neuen PO (ab 01.01.2027) zwischendurch mit Version 1.0.65 oder älter bearbeitet, zum
Beispiel auf einem zweiten Vereins-PC, kennt diese Version die neuen Spalten nicht und setzt sie nie zurück.
Nimmt man dort einen Abbruch oder eine Disqualifikation zurück und setzt sie ohne Grund neu, zeigt die neue
Version wieder den alten Grund aus der neuen Spalte; bei „Fehlverhalten“ zählt dann wieder die Teilbewertung.
Das bleibt so. Das Handbuch rät, alle Vereins-PCs vor der ersten Prüfung nach der neuen PO zu aktualisieren.

Nachtrag 23.12.2026: Der zurückgekehrte Grund bestimmt auch, welche Starts eine spätere Änderung trifft. Steht dort
wieder „unsportliches Verhalten“, zählt bei Rücknahme und Grundwechsel die Person statt des Hundes. Die Rückfrage
nennt die betroffenen Starts vorher; an der Entscheidung ändert das nichts.

## Grund

Ältere Versionen werten Termine ab 2027 ohnehin nicht nach der neuen PO; ein gemischter Betrieb über den
Stichtag ist nicht vorgesehen. Eine Erkennung („die Datei wurde mit einer älteren Version geändert“) bräuchte
eine zusätzliche Markierung je Ergebniszeile und hilft bei Dateien, die schon geändert sind, nicht mehr.

## Wann neu bewerten

Wenn Vereine nachweislich gemischt mit alten und neuen Versionen arbeiten oder eine Rückmeldung einen
falschen Grund nach so einem Wechsel zeigt.

## Fundstellen

- `berichte/Funktionstest-2026-12/admin.md`, Befund M1
- `historie/2026-12.md`, Abschnitt „16.12.2026: Funktionstest der neuen PO, Befunde umgesetzt (Marco)“
