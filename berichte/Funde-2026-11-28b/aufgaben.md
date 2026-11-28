# Aufgabenliste: Funde der zweiten Durchsicht vom 28.11.2026

Zweite Nur-Lesen-Durchsicht (16:34 bis 18:32, Experimente auf Kopien: simulierte Uhr, Mutationstests, Fuzzing, statische
Scans). Entschieden von Marco am 28.11.2026 („wie vorgeschlagen“). Abarbeitung nach dem Skill `aufgaben-abarbeitung`;
Regeln aus `CLAUDE.md` gelten: lokal committen, kein Push, kein Tag, kein Versionsbump, kein Build. Keine
Sicherheitsfunde in dieser Liste (die fünf Härtungspunkte bleiben bewusst draußen und werden getrennt besprochen).

## Statustabelle

| Aufgabe | Größe | Status | Bemerkung |
|---|---|---|---|
| B1 Rückhol-Bericht in Web-Verwaltung und `sync_termin.py` | S | erledigt | wie im Desktop-Bericht |
| B2 Anmeldeformular: Verband/Ort im Kopfkasten | S | erledigt | kürzen mit „…“ |
| B3 `datum_anzeige` Jahr vierstellig | XS | erledigt | `{datum.year:04d}` |
| B4 Hunde ohne Rufnamen bei der Obergrenze auslassen (F9) | XS | erledigt | wie `hunde_in_mehreren_pruefungen` |
| B5 Web-Liste mit Nicht-Text-Namen (F6) | XS | erledigt | als `fehler` melden |
| B6 Gegenstände ohne Groß-/Kleinschreibung vergleichen (F1) | XS | erledigt | auch Leerraum normalisieren |
| B7 Flaky Zeitplan-Test | XS | erledigt | `qtbot.waitUntil` |
| B8 Testbefehl in `CLAUDE.md` ergänzen (F8) | XS | erledigt | danach `python test_agents_spiegel.py --schreiben` |
| B9 `bandit-2026-11-01.md` als UTF-8 | XS | erledigt | |
| B10 Datei-Eingabe in `admin_termine.html` beschriften | XS | erledigt | |
| B11 Testlücken schließen | XS | erledigt | siehe unten |

## Aufgaben

### B1 Rückhol-Bericht (F3)
`ImportBericht.status_geaendert`, `notizen_uebernommen`, `notizen_geloescht` stehen nur in `desktop_web.py:746-780`.
Ergänzen in `templates/admin_termine.html:33-60` (Bericht der Web-Verwaltung) und `sync_termin.py:108-135`.
Test: Flask-Testclient mit gefülltem `ImportBericht` (wie `test_termin_zurueckholen_zeigt_bericht_...`), für die
Kommandozeile die Ausgabe. Handbuch/README_CONTAINER nachsehen.

### B2 Anmeldeformular-Kopfkasten (F5)
`pdf_export.py:2344-2365` (`wert()`): Der Kasten rechts ist 133,9 pt breit, die Schrift schrumpft nur bis 7 pt; ab
etwa 38 Zeichen läuft der Text über den Kasten, ab etwa 51 über den Seitenrand. Wie bei der Meldestelle kürzen
(„…“, Text so weit kürzen, dass „…“ passt). Links (Veranstalter, 240,8 pt) genauso. Test: PDF mit 41 und 100 Zeichen,
Textbreite höchstens Kastenbreite. Screenshot `handbuch_anmeldeformular` nur nötig, falls sich das Bild ändert.

### B3 Jahr vierstellig (F2)
`db_stamm.py:809`: `{datum.year:04d}`. Test: `datum_anzeige("0019-01-01") == "01.01.0019"` und Rundlauf mit
`normalisiere_datum`. Optional (nachfragen): Plausibilitätsgrenze für das Jahr.

### B4 Hunde ohne Rufnamen (F9)
`db_stamm.py:689-691` `hundefuehrer_mit_zu_vielen_hunden`: Einträge ohne Rufnamen überspringen. Test: zwei benannte
Hunde plus ein Eintrag ohne Rufnamen (auch `None`) ergibt keinen Hinweis.

### B5 Netzdaten mit falschem Typ (F6)
`db_sync.py:457-461` (`importiere_ergebnisse_aus_liste`): `nachname`, `vorname`, `rufname_hund` müssen Text oder
`None` sein, sonst „Eintrag n der Web-Liste“ in `fehler`. Test: Zahl, Liste, Dict, bool, bytes.

### B6 Gegenstände Groß-/Kleinschreibung (F1)
`db_ergebnisse.py:573-607` `_dk_gegenstand_status`: Texte mit `casefold()` und zusammengezogenem Leerraum vergleichen.
Test: „Ball“, „ball“, „BALL “ ergibt bei LK 3 „fehlt“; drei wirklich verschiedene bleiben „ok“. Handbuch-Satz zur
Regel prüfen.

### B7 Flaky Test (F4)
`test_gui_zeitplan.py:889`: `qtbot.wait(50)` durch `qtbot.waitUntil(...)` ersetzen (Prüfung: sechs sichtbare Spalten
und `horizontalScrollBar().maximum() > 0`). Belegt: ungepatcht in den langen Läufen rot, gepatcht unter Last grün.

### B8 Testbefehl (F8)
`CLAUDE.md`, Abschnitt „Tests lokal ausführen“: `test_lr_abrechnung test_monat_verschieben test_pruefkasten`
ergänzen (laufen mit `unittest` grün; `test_pruefkasten` braucht etwa 70 s). Danach `AGENTS.md` mit
`python test_agents_spiegel.py --schreiben` nachziehen.

### B9 / B10 Kleinigkeiten
- B9: `berichte/Sicherheitspruefung-2026-11/bandit-2026-11-01.md` (cp1252, Byte 0xFC an Position 1943) als UTF-8 speichern.
- B10: `templates/admin_termine.html:82`: Datei-Eingabe je Termin mit `aria-label` (z. B. „Termin-Datei für <Termin>“).

### B11 Testlücken (Mutationstests)
- `db_ergebnisse.py:381` `LR_EINHEITEN_PRO_RICHTER`: Test mit 36 und 37 Einheiten (1 bzw. 2 Richter).
- `db_ergebnisse.py:531` `berechne_behaeltnis_bedarf`: „keine Teilnahme“ zählt nicht.
- `db_ergebnisse.py:670` `teilnehmer_gegenstand_hinweis`: Hinweis auch bei LK 3.
- `db_stamm.py:716` `hunde_in_mehreren_pruefungen`: Sortierung bei zwei Hunden desselben Hundeführers.
- `pdf_export.py:208/210` `_datum_lang` (unlesbares und leeres Datum), `:300-302` `_teil_text` (nur teilweise erfasste
  Disziplin bei Teilbewertung: Teilsumme statt „-“).
Jeder neue Test muss die Mutante töten (Gegenprobe per Hand).

## Hinweise für die Abarbeitung

- Belege und Rohnotizen: `C:\Users\mbruv\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\side-session-notes\local_32c64af7-4a60-4bb8-97d4-472e6367880b\runde2-bericht.md`.
- Die GUI-Suite ist unter Last und mit umgelenktem Temp-Ordner unzuverlässig (`test_ohne_nachfrage_*`,
  `test_sicherung_vor_loeschen_per_schalter`); Tests im ruhigen Lauf und mit normalem Temp-Ordner prüfen.
- Nicht in der Liste: fünf Härtungspunkte zu manipulierten Termin-Dateien, Namenslängen, einem Thread-Rennen und
  HTML in Statuszeilen (nur im Scratchpad).
