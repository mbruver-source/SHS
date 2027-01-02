# B21: Online-Bewertungsbogen ohne Skizzen und ohne Verleitungs-Hinweis

- **Status:** erledigt (05.12.2026, Marco; ausgeliefert mit 1.0.65)
- **Bereich:** Web | Daten | PDF
- **Datum:** 18.11.2026 (Marco)

> **Erledigt 05.12.2026 (Marco):** Ohne JavaScript, nur mit Formularfeldern: Trümmerfeld und Fläche als
> 3×3-Raster aus Radio-Knöpfen (Feld 1 oben links bis 9 unten rechts, mit „keine Angabe“), Behältnisstrecke
> mit zwei Auswahlfeldern Behältnis-Nr. (1–6/8/10 je LK, wie die Skizze) und Kammer-Nr. (1–3/4/5 je LK:
> Eimer mit 3 bzw. 4 Geruchskammern, Kiste mit 5 Gläsern; von Marco bestätigt). Dazu der Verleitungs-Hinweis
> wie auf dem Papierbogen (`db_verbindung.VERLEITUNGEN`). Neue Spalten `position_truemmerfeld`,
> `position_flaechensuche`, `position_behaeltnis`, `kammer_behaeltnis` (Migration für SQLite und PostgreSQL),
> Prüfung je LK in `db_ergebnisse.pruefe_skizze`, Lost-Update-Schutz wie bei der Notiz, Übernahme beim
> Veröffentlichen und Zurückholen (Web-Stand führt; seit 26.12.2026 nur noch, wenn er sich im Web geändert hat; fehlender Schlüssel lässt den Wert der Datei,
> `ImportBericht.skizzen_uebernommen`), Anzeige in der PDF-Skizze (Kreuz im Raster, eingekreistes Behältnis,
> Kammer-Nr. auf der Linie). Fundstelle: `historie/2026-12.md` „05.12.2026: B20 und B21 umgesetzt …“.

## Entscheidung

Der Online-Bewertungsbogen (`/bewertungsbogen/<id>/<disziplin>`) hat nicht die Skizzen des Papierbogens
(Position des Gegenstands, Kammer-Nr. beim Behältnis) und nicht den Verleitungs-Hinweis. Stattdessen gibt
es ein Notizfeld (siehe B20).

## Grund

Zeichnen und Ankreuzen auf einer Skizze brauchen JavaScript, das die Sicherheitsrichtlinie der Web-Version
bewusst verbietet (`script-src 'none'`). Die Angaben gibt es außerdem nicht als Datenbankfelder.

## Wann neu bewerten

Wenn die Position des Gegenstands strukturiert erfasst werden soll (eigene Felder, z. B. Auswahl der
Behältnis-Nr.) oder die Sicherheitsrichtlinie sich ändert.

## Fundstellen

- `historie/2026-11.md`, Abschnitt „18.11.2026: Online-Bewertungsbogen im Web mit Notizfeld (Marco)“
- `pdf_export._bewertungsabschnitt` (Papierbogen), `templates/bewertungsbogen.html`
