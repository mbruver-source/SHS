# B20: Notizen zum Online-Bewertungsbogen nur im Web und in der Termin-Datei

- **Status:** erledigt (05.12.2026, Marco; ausgeliefert mit 1.0.65)
- **Bereich:** Web | Daten | Desktop
- **Datum:** 18.11.2026 (Marco)

> **Erledigt 05.12.2026 (Marco):** Die Ergebniserfassung des Desktop-Programms zeigt eine vorhandene Notiz
> als kleines Symbol in der „Suche“-Zelle der Disziplin, der Tooltip zeigt den Text. Ein Doppelklick genau auf
> das Symbol öffnet ein Fenster zum Ansehen und Bearbeiten (höchstens 500 Zeichen, `db_ergebnisse.setze_notiz`);
> ein Doppelklick sonst in der Zelle bearbeitet weiter die Punkte. Das Kontextmenü bietet immer „Notiz zu
> <Disziplin> …“ (auch zum Anlegen). `ERGEBNIS_WERTE` kennt jetzt Notiz und Skizze je Disziplin
> (`notiz:<Disziplin>`, `skizze:<Disziplin>`), sie lassen sich also einzeln aus der automatischen Kopie
> zurückholen. Fundstelle: `historie/2026-12.md` „05.12.2026: B20 und B21 umgesetzt …“.

## Entscheidung

Die Notiz je Teilnehmer und Disziplin (max. 500 Zeichen, Spalten `notiz_truemmerfeld`,
`notiz_flaechensuche`, `notiz_behaeltnis`) wird im Web erfasst, beim Veröffentlichen mitgenommen und
beim „Ergebnisse aus Web holen“ in die Termin-Datei übernommen (Web-Stand führt; seit 26.12.2026 nur noch, wenn er sich im Web geändert hat; fehlt der Schlüssel in
der Server-Antwort, bleibt die Notiz der Datei). **Nachtrag 18.11.2026 (Marco):** Auf dem PDF-Bewertungsbogen
erscheint die Notiz jetzt, wenn eine vorhanden ist (klein in der rechten Spalte der Positionszeile, höchstens
4 Zeilen, gekürzt mit „…“ und Hinweis „vollständig im Web“; `pdf_export._notiz_block`). Das gilt für den
Desktop-Bogen wie für das Sammel-PDF „Benutzte Bögen als PDF“ im Web. In der Desktop-Oberfläche
(Ergebnisreiter) wird sie noch nicht angezeigt. „Ergebnisse aus automatischer Kopie wiederherstellen“ holt Notizen nicht
einzeln zurück (`ERGEBNIS_WERTE` kennt sie nicht); beim Wiederherstellen eines gelöschten Teilnehmers
bleiben sie erhalten.

**Ergänzt 20.11.2026 (Marco, UX-Test Web E1):** Zwei Personas vermissten die Notizen nach dem Zurückholen.
Entschieden: Der Rückhol-Bericht nennt die Zahl der übernommenen Notizen mit dem Hinweis „sichtbar im
PDF-Bewertungsbogen“ (`ImportBericht.notizen_uebernommen`). Eine Anzeige in der Desktop-Oberfläche bleibt
zurückgestellt. Im Web gelöschte Notizen nennt der Bericht seit der QS in U13 getrennt
(`ImportBericht.notizen_geloescht`, „im Web gelöscht und in der Datei entfernt“).

## Grund

Das Notizfeld ersetzt online die Freitext-Angaben des Papierbogens. Die Anzeige in der Desktop-Oberfläche ist
eigener Aufwand (Oberfläche, Tests) und war nicht verlangt; auf dem PDF-Bogen reichte der Platz neben der Skizze.

## Wann neu bewerten

Wenn die Notizen in der Desktop-Oberfläche sichtbar sein sollen. Stellen: `desktop_ergebnis.py`
(ErgebnisTab, neben den Punkten je Disziplin), `db_ergebnisse.ERGEBNIS_WERTE`. Die PDF-Anzeige ist erledigt.

## Fundstellen

- `historie/2026-11.md`, Abschnitt „18.11.2026: Online-Bewertungsbogen im Web mit Notizfeld (Marco)“
- `db_ergebnisse.setze_notiz`, `db_sync._ergebnisse_einarbeiten`
