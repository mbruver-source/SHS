---
name: desktop-pruefung
description: Kritische Prüfung der Desktopversion des SHS-Prüfungsprogramms in 10 einzeln startbaren Teilen (Agenten-Typ desktop-pruefer, Opus 5.5, Effort hoch, mit Gegenprüfung). Aufruf /desktop-pruefung <Nr> für einen Teil, ohne Nummer für den Stand.
---

# Desktop-Prüfung in Teilen

Die Desktopversion wird nach Funktionsbereichen in 10 Teilen geprüft. Jeder Teil wird einzeln
gestartet, damit ein Lauf gründlich bleibt. Den Prüfer stellt der Agenten-Typ `desktop-pruefer`
(`.claude/agents/desktop-pruefer.md`).

Berichtsordner: `_unveroeffentlicht/desktop-pruefung/` (per `.gitignore` ausgeschlossen, siehe
CLAUDE.md "Sicherheitsfunde erst nach dem Release veröffentlichen"). Den Ordner gibt es nur,
solange ein Lauf unveröffentlichte Berichte enthält; der Lauf vom Oktober 2026 (alle 10 Teile,
veröffentlicht mit 1.0.48) liegt im Repo unter `berichte/Desktop-Pruefung-2026-10/` (`uebersicht.md`,
`teil-NN.md`, `aufgaben.md`). Ruft jemand `/desktop-pruefung` ohne Nummer auf und
`_unveroeffentlicht/desktop-pruefung/` fehlt, ist das kein Fehler: dann gilt
`berichte/Desktop-Pruefung-2026-10/uebersicht.md` als Stand.

## Aufruf

- `/desktop-pruefung <Nr>`: Teil Nr. 1 bis 10 prüfen (Ablauf unten).
- `/desktop-pruefung` ohne Nummer oder mit `uebersicht`: `uebersicht.md` im Berichtsordner
  lesen, den Stand aller Teile zeigen und den nächsten offenen Teil vorschlagen. Fehlt die
  Datei, ist noch kein Teil geprüft.

## Teilekatalog

Der Katalog nennt Module, Klassen und Funktionen, keine Zeilen; maßgeblich sind die Namen.
Abkürzungen: `dlg` = `desktop_dialoge.py` (Fassade; Code in `desktop_dialoge_*.py` und `desktop_hilfe.py`), `gem` = `desktop_gemeinsam.py`.

| Teil | Bereich | Code | Bezug und Tests |
|---|---|---|---|
| 1 | Teilnehmerliste | `desktop_import_meldungen.py` Hilfen (`_pruefung_bezeichnung`, `_fehlende_startnummern_vergeben_mit_meldung`, `_startnummern_nach_import_anbieten`, `_teilnehmerliste_importieren`), `desktop_teilnehmer.py` `TeilnehmerTab`; dlg `StartnummerTauschenDialog`, `TerminImportDialog` | db Teilnehmer- und Startnummernfunktionen, `db_import.importiere_teilnehmer_stammdaten`; `test_gui_*.py`, `test_db.py` (`TestDatenbank`, `TestTerminImportStammdaten`) |
| 2 | Teilnehmer-Dialog und Veranstaltung | dlg `TeilnehmerDialog`, `VeranstaltungsDialog`; `desktop_termindaten.py` `TermindatenAnsicht`, `desktop_checkliste.py` `ChecklisteAnsicht`; gem `_aktualisiere_veranstaltung_feld`, Feld- und Tabellenhelfer (ohne die Ergebnis-Spaltenkonstanten) | db Veranstaltung, Startnummernbereiche, Datumsfunktionen; `test_db.py` (`TestPruefungsangebote`, `TestDatumsfelder`) |
| 3 | Ergebnisse eintragen | `desktop_ergebnis_zellen.py` (`_punkte_validator`, Zellen, Delegates), `desktop_ergebnis.py` `ErgebnisTab` mit `desktop_ergebnis_aufbau.py`, `desktop_ergebnis_eingabe.py`, `desktop_ergebnis_dq.py`, `desktop_ergebnis_speichern.py`; gem `_responsive_schriftgroesse`, `_ergebnis_spaltenbreiten_verteilen`, `ResponsiveSchriftMixin`, Ergebnis-Spaltenkonstanten (`_ERGEBNIS_SPALTEN_JE_DISZIPLIN`, `_DQ_SPALTE`, `_ABBRUCH_SPALTE`, `_STATUS_SPALTE`) | db Ergebnisfunktionen, `shs_core.py`; `test_gui_*.py`, `test_shs_core.py` |
| 4 | Rangliste, Richter & Behältnisse und Zeitplan | `app.py` `_fremdobjekte_melden`; `desktop_zeitplan.py` `ZeitplanTab`; `desktop_rangliste.py` `_vorname_nachname`, `ergebnisliste_klaeren`, `_stechen_offen_bestaetigen`, `AuswertungTab`; `desktop_bedarf.py` `TeilnehmerUebersichtTab`, `desktop_behaeltnisse.py`; gem `_klartext_tooltip`; dlg `PruefungsblockDialog`, `PauseDialog`; gem `_zeitplan_pdf_exportieren` | db Auswertung und Zeitplan, `shs_core.py`; `test_db.py` (`TestZeitplan`), `test_bewertung_referenz.py` |
| 5 | Import | `desktop_formular.py` `_formular_import_prompt`, `FormularImportTab`; gem `_import_startordner`, `_import_ordner_merken`; `db_import.py` (Importfunktionen) | `test_db.py` (`TestCsvMeldungen`, `TestAnmeldeformularImport`) |
| 6 | Export und PDF | `desktop_auswertung.py` `ExportTab`; dlg `BewertungsbogenAuswahlDialog`; gem `_Ablageort`, `_export_dateiname`, `_ausdrucke_ordner`, `_pfad_anzeige`, `_ordner_zeigen`, `_speicherort_waehlen`, `_datei_gespeichert_melden`, `_export_fehler_anzeigen`, `_datei_exportieren`; `pdf_export.py` aus Sicht der Desktopaufrufe; `db_import.exportiere_teilnehmer_csv` | `test_pdf_export.py` |
| 7 | Datensicherung, Start und Termine | `desktop_verwaltung.py` `DatensicherungTab` (mit Wiederherstellung und Konfliktabfrage); `desktop_start.py` `StartDialog`, `_termin_datei_anlegen`; `app.py` `_startdialog_schleife`, `HauptFenster._termin_setzen`/`_termin_wechseln`; dlg `SicherungErstellenDialog`, `_wiederherstellungsziele_planen`; `db_sicherung.py` | `test_backup.py`, `test_altversionen.py`, `test_db.py` (`TestTerminuebersicht`) |
| 8 | Hauptfenster, Lebenszyklus, Version und Update | `app.py` Importblock, `HauptFenster` (Ansichten, Ansichtswechsel, `closeEvent`), `main()`; `desktop_seitenleiste.py` `AnsichtenRahmen`, `Seitenleiste`; `desktop_ueberblick.py`; `desktop_programm.py` (`SitzungsendeFilter`, `laufkennung_setzen`, `sitzungsende_einrichten`, `_version_tupel`, `_neueste_version_pruefen`, `VersionDialog`, `zweitstart_pruefen`); `selbsttest.py` | `test_gui_*.py` (Schließen, Sitzungsende, Mutex, Selbsttest) |
| 9 | Darstellung, Hilfe und Fehlerbehandlung | `desktop_darstellung.py`, `desktop_bausteine.py`; `desktop_einstellungen.py`; `desktop_hilfe.py` `HilfeAnsicht`, `HilfeDialog`; gem `_fehler_anzeigen`, `_db_fehler_anzeigen`, Übersetzung/Qt-Texte, `programmsymbol*`, `meldungsfenster_als_klartext`, Absturzprotokoll, `_kurzpfad`, `_ohne_benutzerpfad`, `diagnose_text`, `_fehlerbild`, Fehlerfenster | `test_theme.py`, `test_gui_*.py` (Fehlerfenster, Diagnose) |
| 10 | Demoprüfung | `desktop_demo.py`, `desktop_demo_panel.py`, `desktop_demo_schritte.py`, `demo_daten.py`; `app.py` `_demo_starten`, `_demo_sperren`; `desktop_start.py` `StartDialog._demo_waehlen` | `test_gui_*.py` (Demo), `test_db.py` (`TestDemoDaten`) |

## Ablauf für einen Teil

Lege eine kurze Aufgabenliste an und arbeite sie ab.

1. **Prüfen:** Agent `desktop-pruefer` starten. Der Auftrag enthält: "Prüfmodus", Nummer und
   Bereich des Teils, die Code- und Testangaben aus dem Katalog in vollem Wortlaut und die
   Bitte um eine nummerierte Befundliste nach den Regeln des Agenten. Nur einen Agenten
   gleichzeitig laufen lassen.
2. **Gegenprüfen:** Hat der Prüfer Befunde gemeldet, einen zweiten `desktop-pruefer` im
   Gegenprüf-Modus starten. Er bekommt die vollständige Befundliste und prüft jeden Befund.
   Ohne Befunde entfällt der Schritt.
3. **Bericht:** `_unveroeffentlicht/desktop-pruefung/teil-NN.md` schreiben (NN zweistellig):
   - Kopf mit Teil, Bereich, Datum und Commit (`git rev-parse --short HEAD`);
   - bestätigte Befunde nach Schweregrad, mit allen Angaben des Prüfers und dem Urteil der
     Gegenprüfung (bei geändertem Schweregrad den neuen verwenden);
   - verworfene Befunde nur kurz, mit Begründung.

   Danach `uebersicht.md` im selben Ordner aktualisieren oder anlegen. Sie enthält eine Tabelle
   mit allen 10 Teilen: Status (offen/geprüft), Datum, Commit, Anzahl bestätigter Befunde je
   Schweregrad und Bearbeitungsstand mit Marco.
4. **Melden:** Marco die bestätigten Befunde knapp zusammenfassen (wichtigste zuerst) und
   den Bericht nennen. Jeder Befund wird einzeln mit ihm besprochen. Code wird erst nach
   seinem ausdrücklichen Go geändert, auch nicht "nebenbei".
5. **Fortschritt.md:** Nur allgemein vermerken, z. B. "Desktop-Prüfung Teil 3
   (Ergebnisse eintragen) durchgeführt, 5 bestätigte Befunde, Bericht unveröffentlicht".
   Bei Sicherheitsfunden keine betroffene Stelle, keinen Angriffsweg und keine Nachstellung
   nennen. Diese Dokumentationsänderung darf committet werden. Der Berichtsordner wird nicht
   committet.

## Hinweise

- Bricht ein Agent wegen eines Limits ab, fortsetzen (SendMessage an denselben Agenten)
  statt neu starten.
- Liegt zwischen zwei Teilen ein neuer Release, gilt der Katalog weiter. Wird ein Bereich
  umgebaut oder eine Klasse verschoben, den Katalog hier nachziehen.
- Teile, die schon geprüft sind, nur nach Rückfrage bei Marco erneut prüfen und den alten
  Bericht dann nicht überschreiben, sondern mit Datum ergänzen.
