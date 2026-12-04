# Aufgabenliste: Funde der Durchsicht vom 28.11.2026

Angelegt am 28.11.2026 nach der zweistündigen Nur-Lesen-Durchsicht (nichts im Projekt geändert, Experimente
auf Kopien). Abarbeitung nach dem Skill `aufgaben-abarbeitung`. Regeln aus `CLAUDE.md` gehen vor: lokal
committen, kein Push, kein Tag, kein Versionsbump, kein Build. Keine Sicherheitsfunde in dieser Liste.

Alle Funde sind verifiziert (Reproduktion oder Messung), Ausnahmen stehen unter „Hypothesen“.

## Statustabelle

| Aufgabe | Größe | Status | Commit | Limit vorher → nachher | Bemerkung |
|---|---|---|---|---|---|
| A1 Demo-Layout-Test kippt am 01.01.2027 | S | erledigt | siehe Commit „Erklärfenster der Demo springt nach der neuen PO nicht mehr dreimal“ | – (nicht messbar) | zeitkritisch, vor dem Jahreswechsel |
| A2 Fortschritt.md nach `historie/2026-11.md` | M | erledigt (04.12.2026, geplant 30.11.) | Commits „Werkzeug für die Monatsverschiebung von Fortschritt.md“ und „Fortschritt.md: November 2026 nach historie/2026-11.md verschoben“ | – | 94 Abschnitte verschoben, 50 Verweise per Werkzeug und 3 von Hand (OFFEN.md C40, K01 „(B19)“, B16 Zeilenumbruch) umgestellt |
| A3 Formular-Import: fehlendes `aktualisieren()` | S | erledigt | Commit „Formular-Import: nach einem Schreibfehler kein zweiter Fehler mehr“ | – | |
| A4 „&“ in Checklistentexten und Richternamen | S | erledigt | Commit „Ein „&“ in Checklistenpunkten und Richternamen bleibt sichtbar“ | – | |
| A5 Doku-Korrekturen (README_CONTAINER, Handbuch) | S | erledigt | Commit „Doku und web_sync: Anmeldeschutz, automatische Kopie, Upload-Grenze 100 MB“ | – | |
| A6 Kleinigkeiten `web_sync` | S | erledigt | Commit „Doku und web_sync: Anmeldeschutz, automatische Kopie, Upload-Grenze 100 MB“ | – | |
| A7 Testlücken schließen | M | erledigt | Commit „Tests für Randfälle der Abrechnung, des Zeitplans und des Speicherns“ | – | `commit=True` der Web-Funktionen bleibt offen (nur mit PostgreSQL prüfbar) |
| A9 Hinweis zur neuen PO in der Auswertung (R2) | S | erledigt | Commit „Hinweis zum geteilten Platz 1 in der Auswertung ab der neuen PO“ | – | |
| A10 R18 Hinweis unter 8 Teilnehmern | S | erledigt | Commit „Hinweis, wenn eine Prüfung weniger als 8 Teilnehmer hat (R18)“ | – | Zählung je Art + LK (Annahme, siehe Entscheidungen) |
| A11 R10 Rückfrage Mindestalter 15 Monate | S | erledigt | Commit „Rückfrage, wenn ein Hund am Prüfungstag jünger als 15 Monate wäre (R10)“ | – | nur Rückfrage |
| A12 R14 Hinweis ab dem 3. Hund je Hundeführer | S | erledigt | Commit „Hinweis, wenn ein Hundeführer mehr als zwei Hunde gemeldet hat (R14)“ | – | Name als Kennung |
| A13 R16 läufige Hündinnen: Handbuch-Hinweis | S | erledigt | Commit „Handbuch: Hinweis zu läufigen Hündinnen im Zeitplan (R16)“ | – | kein Datenfeld |
| A14 Prüfkasten und Merkblatt (zweite Runde) | M | erledigt (Rest: Statuszeile) | Commit „Prüfkasten für selbstständige Durchsichten“ | – | Prüfkasten und Test fertig; Merkblatt in `tools/pruefung/README.md`; Absatz in `CLAUDE.md` mit Marcos Ja übernommen (28.11.2026); Statuszeile für das Limit über `get_usage` repariert |
| A8 Abschluss: QS, Doku-Abgleich, Bericht | M | erledigt | Commits „QS Sicherheit …“, „QS Korrektheit …“, „QS Wartbarkeit …“ | – | Verifikation und drei QS-Rollen gelaufen; zurückgestellte Hinweise in `Fortschritt.md` |

## Entscheidungen (Marco, 28.11.2026)

- R1: Layout anpassen (A1). R2: ja (A9). R5: ja (A6, Grenze 100 MB).
- R3: alle vier PO-Punkte gewünscht. R16 ausdrücklich nur als Handbuch-Hinweis ohne Datenfeld (A13).
- R10: nur Rückfrage beim Speichern, kein Warnsymbol (A11). R14: Nachname + Vorname, Hinweis ab dem 3. Hund, kein
  Sperren (A12).
- R18: Antwort „8 Teilnehmer“ ohne Wahl der Zähleinheit. **Annahme:** Zählung je Art + LK (ED LK1 alle
  Disziplinen zusammen, DK LK1); bei Abweichung Marco fragen, die Zähleinheit ist in einer Funktion gekapselt.
- Limit: `shs-limit.json` ist veraltet (5.11.2026, `rate_limits` null), die Statuszeile liefert im Desktop-Programm
  keinen Wert. Die Abarbeitung kann das Restlimit daher nicht messen; sie bricht nach jeder Aufgabe mit Zwischen-
  stand ab, wenn die Sitzung ein Limit meldet, und setzt bei „läuft“ fort.

Größen: S ≈ 15 %, M ≈ 20 % des 5-h-Fensters (Startwerte des Skills).

## Rückfragen an Marco (vor dem Start klären)

- **R1 (A1): entschieden am 28.11.2026 (Marco): Layout anpassen** (b), nicht die Grenze lockern. Das
  Erklärfenster soll in Schritt 13 auch nach der neuen PO höchstens zweimal verschoben werden. Die Grenze
  `<= 2` im Test bleibt. Ursprüngliche Frage: Nach der neuen PO ist Schritt 12 der Demo kürzer, und das Erklärfenster wird in Schritt 13
  dreimal statt zweimal verschoben. Soll (a) die Grenze im Test für Prüfungen ab 01.01.2027 auf 3 gelockert,
  oder (b) das Layout des Erklärfensters so geändert werden, dass es bei 2 bleibt? Empfehlung: erst am echten
  Bildschirm ansehen, ob es sichtbar springt; sonst (a). In beiden Fällen den Test auf `heute` in
  {31.12.2026, 02.01.2027} parametrisieren wie den Schwestertest.
- **R2 (optional):** Zeile in der Auswertung „Es gilt die Prüfungsordnung ab 01.01.2027: Punktgleiche teilen
  Platz 1“ (S)? Heute steht dort zweimal „1. von N“ ohne Erklärung. Nicht Teil dieser Liste, wenn „nein“.
- **R3 (PO-Katalog):** Ja/Nein je Punkt R18 (mind. 8 Teilnehmer), R10 (Mindestalter 15 Monate), R14 (höchstens
  2 Hunde je Hundeführer), R16 (läufige Hündinnen, Größe L, Empfehlung nein). Details: Abschnitt „Entscheidungs-
  vorlagen“ unten. Nicht Teil dieser Liste, solange offen.
- **R4 (optional):** Hinweis auf neue Versionen beim Programmstart? Dagegen: Aussage „keine Telemetrie“,
  Entscheidung vom 19.09.2026 (Prüfung nur per Klick). Empfehlung: unverändert lassen.
- **R5 (A6):** Upload-Grenze im Client (200 MB) an den Server (100 MB) angleichen? Empfehlung ja.
- **R6 (nicht im Repo):** `git gc` im Projektordner (217 MB → etwa 58 MB, an einer Kopie gemessen)? Das ist
  Marcos eigene Aktion, die Liste enthält sie nicht.

## Aufgaben

### A1 Demo-Layout-Test kippt am 01.01.2027 (hoch, zeitkritisch)
- **Befund:** `test_gui_demo.py::test_demo_erklaerfenster_bleibt_im_bildschirm_und_springt_nicht_doppelt` liest die
  echte Uhr. Mit simulierter Uhr besteht er am 31.12.2026 und scheitert ab 01.01.2027 bei Schritt „13. Ergebnisliste
  als PDF“ (`len(verschiebungen) <= 2`, tatsächlich 3). Ursache: Schritt 12 ist nach der neuen PO 125 statt 155 px
  hoch (Text in `desktop_demo_schritte.py`, Zweig ohne Stechen). Eine reine Datumsvorgabe genügt nicht
  (Gegenprobe in der Kopie: 31.12. besteht, 02.01. scheitert).
- **Lösung (R1 entschieden: Layout anpassen):** Ursache in `desktop_demo_panel.py` suchen. Dritte Verschiebung
  im Schritt 13 nach `ausweichen` (`move`) plus zwei `setGeometry` aus `_groesse_anpassen`/`_im_bildschirm_halten`
  (aus der Messung: Ortswechsel `(24,593)`, dann `setGeometry` bei y=474 und y=399, Fenster wächst von 125 auf
  290 px). Ziel: `anzeigen()` verankert Größe und Lage in einem Schritt, auch wenn der vorherige Schritt kürzer
  war. Prüfen mit der Messung je Schritt (Skript `SCHRITT …` aus der Durchsicht, simulierte Uhr), auch bei großer
  Schrift und 1366 px (C40 in `OFFEN.md`, nicht verschlechtern). Danach der Test wie `test_demopruefung_kompletter_durchlauf_aus_hauptfenster` parametrisieren
  (`monkeypatch.setattr(desktop_demo, "datetime", types.SimpleNamespace(date=_Datum))`).
- **Prüfen:** beide Seiten des Stichtags grün; Gegenprobe. Ohne Programmänderung kein Handbuch nötig.

### A2 Fortschritt.md nach `historie/2026-11.md` (fällig 30.11.)
- **Befund:** `CLAUDE.md` verlangt es am Monatsende. `Fortschritt.md` hat 2783 Zeilen, neueste Einträge stehen oben.
- **Lösung:** Inhalt unverändert nach `historie/2026-11.md`; neue `Fortschritt.md` mit Dezember-Kopf (Kopfzeile und
  Hinweis auf `historie/` übernehmen); Tabelle in `historie/README.md` ergänzen. Danach die Verweise
  `Fortschritt.md „Titel“` in `OFFEN.md` (29) und in 20 Dokumenten unter `entscheidungen/` auf
  `historie/2026-11.md „Titel“` umstellen, aber nur dort, wo der Titel ein November-Abschnitt ist (allgemeine
  Erwähnungen von „Fortschritt.md“ bleiben). Per Skript mit Trefferzählung, Zeilenenden erhalten.
- **Prüfen:** Skript, das jeden Verweis „Datei „Titel““ gegen die Überschriften der Zieldatei prüft (Muster:
  `scratchpad/offen_check.py` der Durchsicht); `test_agents_spiegel` unberührt.
- **Hinweis:** Dokumentationsänderung, darf direkt committet werden. Push nur mit der Regel „nur Dokumentation“
  (`git diff --stat origin/main..HEAD` prüfen).

### A3 Formular-Import: `self.aktualisieren()` existiert nicht
- **Befund:** `desktop_formular.py:315` und `:342` (nach `sqlite3.Error` im OMA- bzw. Anmeldeformular-Import).
  `FormularImportTab` hat keine solche Methode, Folge ist ein zweiter Fehlerdialog nach der eigentlichen Meldung.
  Der Teilnehmerreiter bleibt ungeaktualisiert. Andere Stellen dieser Art gibt es laut Skript nicht.
- **Lösung:** Aktualisierung wie bei den anderen Importwegen anstoßen (nachsehen, wie `_teilnehmerliste_importieren`
  und `_anmeldeformulare_importieren` nach Erfolg aktualisieren; gleiche Stelle nutzen).
- **Tests:** je ein GUI-Test mit `importiere_teilnehmer_aus_oma` bzw. `importiere_anmeldeformular_pdf`, die
  `sqlite3.OperationalError` werfen; erwartet: genau eine Meldung, kein `AttributeError`. Gegenprobe.
- Der Fund steht auch in der lokalen Notiz `_unveroeffentlicht/offene-sicherheitspunkte.md` (Zeile „Korrektheit“);
  nach der Behebung dort austragen.

### A4 „&“ wird zum Tastenkürzel
- **Befund:** `desktop_verwaltung.py:226` (`QCheckBox(punkt.text)`): „Strom & Wasser“ erscheint als „Strom  Wasser“,
  Qt belegt Alt+Leertaste (gemessen). Dieselbe Qt-Eigenschaft gilt für `QGroupBox(richter["name"])` in
  `desktop_zeitplan.py:493` (Anzeige dort nicht eindeutig geprüft, trotzdem absichern).
- **Lösung:** Text mit `replace("&", "&&")` setzen (Muster: `desktop_gemeinsam.py:424`). Weitere Stellen mit
  nutzereingegebenem Text in Beschriftungen von Knöpfen, Haken, Gruppen und Menüs suchen (Explore).
- **Tests:** Text mit „&“ bleibt sichtbar (`text()` und Messung ohne Kürzel, z. B. `shortcut().isEmpty()`).

### A5 Doku-Korrekturen
- `README_CONTAINER.md:181`: „Je Benutzername und je Client-IP sind 10 Fehlversuche …“ → nur je Client-IP
  (Quelle: `app_web.py:2252`, `Architektur.md` Abschnitt API).
- `docs/HANDBUCH.md:948`: „höchstens alle zehn Minuten“ gilt nur fürs Öffnen; beim Beenden wird immer gesichert
  (`app.py:738–749`). Satz entsprechend teilen.
- Dokumentationsänderungen, direkt committen. `docs/HANDBUCH.pdf` wird erst beim Build neu erzeugt.

### A6 Kleinigkeiten `web_sync.py` (nach R5)
- Upload-Grenze `MAX_UPLOAD_BYTES` (200 MB) an die Server-Grenze (100 MB, `app_web._API_MAX_UPLOAD_BYTES`)
  angleichen; Meldung „zu groß“ bleibt.
- `_status_melden`: `warte.isdigit()` → `warte.isascii() and warte.isdigit()` (Unicode-Ziffern wie „²“ lösten
  `ValueError` statt `WebFehler` aus).
- Tests in `test_web_sync.py`; Gegenprobe.

### A7 Testlücken schließen (nur Tests, Code laut Lesen korrekt)
Aus den Mutationstests der Durchsicht (Mutante überlebt = kein Test prüft die Stelle):
- `lr_abrechnung`: Beträge in Worten für 20, 21 und 80–89 (Quittung); Eingaben für Richter 5 (Grenze
  `ANZAHL_RICHTER`); `km_satz_lesen("1.234")`; Kürzung auf 20 Zeichen. (Die Wörter für 0–999.999 wurden mit
  einem unabhängigen Vergleich geprüft: korrekt.)
- `web_sync`: Antwortgrößen-Limit (Antwort über 32 MB wird verworfen), leeres Token `{"token": ""}`, Statuscodes
  300/399/400/499/500, Adresse nur mit Benutzername, Termin-Antwort ohne `schema_name`.
- `db_zeitplan`: feste Pause vor dem ersten Block (`fest`, Position 0); Block endet genau zur Pausenzeit; Block
  begann genau 15 Minuten vorher (Schwelle); Überschneidung bei Start == Ende + Mindestabstand und Start == Ende;
  `zeitplan_ueberschneidungen` mit leerem Prüfungsblock (`teilnehmer` None).
- Standardwert `commit=True` bei `setze_ergebnis_status` (`db_ergebnisse.py:266`) und den Web-Funktionen
  `_aenderung_merken`/`_status_einheit_schreiben` (`app_web.py:1340`, `:1348`): Status ohne ausdrückliches
  `commit=` ist dauerhaft (zweite Verbindung öffnen und lesen). Genutzt vom Rückhol-Import (`db_sync.py`).
- Zum Vorgehen: Tests mit Eingaben, die in der Durchsicht als „Mutante überlebt“ benannt sind; jeder neue Test
  muss die Mutante töten (Gegenprobe per Hand: Zeile ändern, Test scheitert, zurücknehmen).

### A9 Hinweis zur neuen PO in der Auswertung (R2)
- Gilt `stechen_gilt_fuer_veranstaltung` nicht (Veranstaltung ab 01.01.2027) und gibt es in einer Leistungsklasse
  mindestens zwei Bestandene auf Platz 1, steht unter der Tabelle (`desktop_auswertung._hinweise_setzen`) ein Satz
  wie „Gleichstand auf Platz 1 in <LK>: nach der Prüfungsordnung ab 01.01.2027 teilen sich die Punktgleichen den
  Platz.“ Kein Hinweis vor dem Stichtag oder ohne Gleichstand. Ergebnisliste-PDF: prüfen, ob ein Satz dort sinnvoll
  ist (nur wenn es ohne Layoutumbau geht, sonst zurückstellen).
- Tests: GUI-Test beide Seiten des Stichtags (Muster `test_auswertung_ab_neuer_po_ohne_stechen`); Handbuch
  (Abschnitt Auswertung, Zeile „Ab 01.01.2027 kein Stechen mehr“) und `desktop_hilfe.py:168` ergänzen.

### A10 R18: weniger als 8 Teilnehmer in einer Prüfung
- Je Art + Leistungsklasse (ED LK1–3 als Summe aller Disziplinen, DK LK1–3) mit mindestens einem, aber weniger als
  8 Teilnehmern: Hinweiszeile im Reiter Übersicht (`TeilnehmerUebersichtTab`) und im Richter-Bedarf-PDF
  (`pdf_export.erstelle_leistungsrichter_bedarf_pdf`). Nur Hinweis, nichts wird gesperrt. Konstante
  `MINDESTTEILNEHMER_JE_PRUEFUNG = 8` in `db_ergebnisse.py` neben `LR_EINHEITEN_PRO_RICHTER`, Berechnung als reine
  Funktion `pruefungen_unter_mindestzahl(uebersicht)` auf `berechne_teilnehmer_lk_uebersicht`.
- Tests: Funktion (7, 8, 0), GUI-Hinweis, PDF-Text. Handbuch (Kapitel Übersicht) und `PO_01012027.md` (R18 auf
  „umgesetzt als Hinweis“) nachziehen.

### A11 R10: Mindestalter 15 Monate
- `desktop_dialoge_teilnehmer`: neben `_zukunftsdaten_pruefen` eine Rückfrage, wenn Wurftag und Prüfungsdatum
  bekannt sind und der Hund am Prüfungstag jünger als 15 Monate wäre („Hund wäre am Prüfungstag erst n Monate alt;
  die Prüfungsordnung verlangt mindestens 15. Trotzdem speichern?“). Reine Funktion `hund_alter_in_monaten` in
  `db_stamm.py` (ohne Datum: keine Rückfrage). Standard der Rückfrage „Nein“ wie bei den übrigen.
- Tests: Funktion (Grenzen 14/15 Monate, Monatsende), Dialogtest mit Ja/Nein. Handbuch (Teilnehmer erfassen),
  `PO_01012027.md` R10 nachziehen.

### A12 R14: höchstens 2 Hunde je Hundeführer
- Hinweis in der Teilnehmerliste/Statuszeile, wenn derselbe Hundeführer (Nachname + Vorname, normalisiert wie
  `db_import._meldungs_schluessel`) mehr als 2 teilnehmende Hunde hat. Nur Hinweis. „Eine Veranstaltung pro Tag“
  ist nicht prüfbar; im Handbuch erwähnen. Reine Funktion in `db_stamm.py` oder `db_ergebnisse.py`.
- Tests: Funktion (2 ok, 3 Hinweis, Schreibweisen), GUI-Hinweis. Handbuch und `PO_01012027.md` R14 nachziehen.

### A13 R16: läufige Hündinnen
- Kein Datenfeld. Hinweis im Handbuch (Zeitplan und Teilnehmer): Läufige Hündinnen sind laut PO am Ende des
  Prüfungstags zu führen; das Programm prüft es nicht, im Zeitplan von Hand ans Ende setzen. `PO_01012027.md`
  R16 als „bewusst nur Hinweis (Marco 28.11.2026)“ eintragen, Entscheidungsdokument nur bei Bedarf.

### A14 Prüfkasten und Merkblatt für selbstständige Durchsichten (vor A8 einordnen)
- **Prüfkasten** unter `tools/pruefung/` (nur Werkzeuge, nicht im Installer): Uhr-Simulation (`sitecustomize` mit
  `SHS_FAKE_HEUTE`), Mutationslauf je reiner Logik-Datei (Kopie des Projekts per `git archive`, Zeilenbereich,
  Fail-fast, Nachprüfung der Überlebenden mit breiten Tests), Attribut-Scan (`self.<Name>` ohne Definition),
  Python-3.11-Check, Link- und Anker-Check, `OFFEN.md`-Konsistenz. Vorlagen: die Skripte der Durchsicht im Scratchpad
  (`mutiere.py`, `nachpruefen.py`, `attr.py`, `py311check.py`, `linkcheck.py`, `mdanker.py`, `offen_check.py`,
  `fake/sitecustomize.py`). Arbeiten nur auf Kopien, nie im Projektordner; Mutationen nie an Modulen mit
  Dateilöschung (`db_termine`, `db_verbindung`, `db_import`, `db_sicherung`).
- **Merkblatt** als Absatz in `CLAUDE.md` (danach `python test_agents_spiegel.py --schreiben`): „Durchsichten ohne
  Auftrag zum Ändern: nicht durch Lesen suchen, sondern mit Experimenten auf Kopien (simulierte Uhr, Mutations-
  tests, Fuzzing, statische Scans, Messungen). Jeden Verdacht vor der Meldung gegen `OFFEN.md`, `entscheidungen/`,
  `_unveroeffentlicht/` und die breiten Tests prüfen; Mutationsergebnisse mit schmaler Testauswahl nie ungeprüft
  melden. Hypothesen getrennt von Belegtem.“
- **Prompt für die zweite Runde** (nach A8): „Arbeite selbstständig am SHS-Programm, nur lesend und planend, 2 Stunden,
  ohne Leerlauf. Lies zuerst `CLAUDE.md`, `OFFEN.md` und `berichte/Funde-2026-11-28/aufgaben.md`. Nutze den
  Prüfkasten `tools/pruefung/` und suche mit Experimenten auf Kopien: simulierte Uhr an Stichtagen, Monats-, Jahres-
  und Schaltjahreswechseln; Mutationstests je reiner Logik-Datei; Fuzzing der Ein- und Ausgabewege; statische Scans;
  Messungen statt Annahmen. Melde nur Reproduziertes mit Datei:Zeile und Aufwand, Hypothesen getrennt. Prüfe jeden
  Fund vorher gegen `OFFEN.md`, `entscheidungen/` und `git grep` in `historie/`. Ändere nichts im Projekt (am Ende
  `git status` belegen). Schreibe Erkenntnisse sofort in eine Notizdatei, den Bericht erst nach Ablauf der Zeit.“
- Statuszeile für das Limit: am 28.11.2026 repariert, indem Skill und CLAUDE.md `get_usage` nutzen (siehe `Fortschritt.md`).

### A8 Abschluss
- `qs-sicherheit`, `qs-korrektheit`, `qs-wartbarkeit` nacheinander über alle Commits dieser Liste, `verifikation`,
  Doku-Abgleich (`Fortschritt.md` Dezember-Eintrag, `OFFEN.md`: Punkte aus dieser Liste, falls zurückgestellt),
  Abschlussbericht. Lokaler Testbefehl aus `CLAUDE.md` plus GUI-Tests mit `QT_QPA_PLATFORM=offscreen`.

## Nicht in der Liste

- **`docs/HANDBUCH.pdf` mit Ersatzschrift** (62 statt 59 Seiten, von der Cloud erzeugt, liegt auf der Website):
  wird beim nächsten Build auf Windows neu erzeugt (Skill `shs-build`). Wer es früher will:
  `tools/handbuch_pdf.py` auf dem Windows-Rechner, nur das PDF committen.
- **`git gc`** (R6), Marcos eigene Aktion. Die neun `tmp_obj_*`-Reste in `.git/objects` bleiben danach liegen.
- **Hypothesen, nicht belegt:** (1) Hinter Podman unter Windows sehen Caddy und waitress eventuell für alle Geräte
  dieselbe Quell-IP; dann teilen sich alle Geräte den Zähler von 10 Fehlversuchen der API-Anmeldung (nur
  `/api/login`). Prüfbar im Container-Log nach `podman machine start`. (2) Ob das Erklärfenster in Schritt 13 am
  echten Bildschirm sichtbar öfter springt (gemessen nur am Offscreen-Bildschirm mit 800 px Höhe).
- **Sporadisch unter Last:** `test_sicherung_vor_loeschen_per_schalter` schlug in zwei parallelen Läufen einmal
  fehl, einzeln und im ruhigen Vollauf nie. Kein Uhrbezug; nur beobachten.

## Entscheidungsvorlagen PO-Katalog (nur nach R3 umsetzen)

| Punkt | Verhalten | Codestellen | Größe | Offene Fachfrage |
|---|---|---|---|---|
| R18 mind. 8 Teilnehmer je Prüfung | Hinweiszeile im Reiter Übersicht und im Richter-Bedarf-PDF, wenn eine Prüfung weniger hat | `db_ergebnisse.berechne_teilnehmer_lk_uebersicht`, `desktop_auswertung.TeilnehmerUebersichtTab`, `pdf_export.erstelle_leistungsrichter_bedarf_pdf` | S | zählt „Prüfung“ je Art+LK oder je ED-Disziplin? |
| R10 Mindestalter 15 Monate | Rückfrage im Teilnehmerdialog, wenn Wurftag und Prüfungsdatum bekannt sind | `desktop_dialoge_teilnehmer._zukunftsdaten_pruefen` (Muster), `db_ergebnisse.teilnehmer_fehlende_pflichtangaben` (braucht Prüfungsdatum) | S–M | Warnsymbol zusätzlich? |
| R14 höchstens 2 Hunde je Hundeführer | Hinweis in der Teilnehmerliste ab dem dritten Hund | `db_import._meldungs_schluessel` (Normalisierung), Teilnehmerliste | S–M | Name als Kennung ausreichend? „eine Veranstaltung pro Tag“ nicht prüfbar |
| R16 läufige Hündinnen am Ende | neues Feld, Zeitplan-Verteilung | Schema-Migration `db_verbindung`, `db_stamm`, CSV/OMA/Formular, `db_sync.kopiere_termin_daten`, `db_zeitplan` | L | Empfehlung: nicht umsetzen, Hinweis im Handbuch |

## Hinweise für den Abschlussbericht

- Die Experimente der Durchsicht liegen im Scratchpad der Sitzung (Skripte `mutiere.py`, `py311check.py`, `attr.py`,
  `sitecustomize`-Uhr unter `fake/`) und sind nicht im Repo. Wer die simulierte Uhr braucht:
  `SHS_FAKE_HEUTE=2027-01-02T12:00:00` plus `PYTHONPATH=<fake-Ordner>`; Ergebnis am 28.11.2026: nur A1 scheitert
  (zwei weitere Fehlschläge dort sind Artefakte der gefälschten Uhr bzw. Last).
- Vor dem nächsten Build: Screenshots nur nötig, falls A1 das Layout des Erklärfensters ändert.
