# C46: Neue Grund-Spalten in fremden Termin-Dateien werden nicht geprüft

- **Status:** akzeptiertes Restrisiko / abgelehnt
- **Bereich:** Daten
- **Datum:** 15.12.2026 (Marco, Verifikation der neuen PO)

## Entscheidung

Die Spalten `abbruch_grund_neu` und `dq_grund` (neue PO ab 01.01.2027) haben keinen CHECK, und die Prüfung
fremder Termin-Dateien und Kopien (`termin_werte_verletzt`, `pruefe_werte_der_kopie`) kontrolliert sie nicht.

## Grund

Ein unbekannter Wert dort ist folgenlos: Alle Leser gehen über `shs_core.abbruch_code` und `shs_core.dq_code`,
die nur bekannte Codes liefern und alles andere wie „kein Grund“ behandeln. Geschrieben wird nur über
`setze_ergebnis_status`, das die Codes prüft. Ein CHECK hätte bestehende Dateien umbauen müssen (siehe
`abbruch_grund` seit 1.0.55), genau das sollte die neue Spalte vermeiden.

**Ergänzt 16.12.2026 (Marco: verwerfen):** Fehlt in einer fremden Termin-Datei die Zeile in `ergebnisse` für
einen Start desselben Hundes, meldet PO3 (`setze_ergebnis_status`, Desktop und Web) ihn als „mit disqualifiziert“,
schreibt aber nichts (das `UPDATE` trifft keine Zeile). In Terminen des Programms kommt das nicht vor: Jeder
Teilnehmer bekommt seine Ergebniszeile beim Anlegen und verliert sie nur mit dem Teilnehmer. Nachgestellt in einer
Prüfsitzung am 16.12.2026, kein Code geändert.

## Wann neu bewerten

Wenn ein Leser den Rohwert der Spalten direkt anzeigt oder weitergibt, statt über `abbruch_code`/`dq_code`, oder
wenn Ergebniszeilen künftig getrennt vom Teilnehmer gelöscht werden können.

## Fundstellen

- `historie/2026-12.md`, Abschnitt „15.12.2026: Text der neuen Prüfungsordnung liegt vor (Marco)“
- `db_verbindung.py` (`SCHEMA`, `_ERGEBNISSE_NEUE_SPALTEN`), `shs_core.py` (`abbruch_code`, `dq_code`)
