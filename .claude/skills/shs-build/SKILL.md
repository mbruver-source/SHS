---
name: shs-build
description: Checkliste für einen neuen Build des SHS-Prüfungsprogramms. Nur verwenden, wenn Marco ausdrücklich einen Build anfordert ("jetzt neuen Build erzeugen" o. ä.), nie von sich aus.
---

# Build des SHS-Prüfungsprogramms

Die Regeln dazu stehen in `CLAUDE.md` (Abschnitt Build-/Versionsdisziplin). Diese Checkliste
setzt sie Schritt für Schritt um. Python lokal: `C:\Users\mbruv\anaconda3\python.exe`
(im Folgenden `PY`).

Lege für die Schritte eine Aufgabenliste an und hake sie einzeln ab.

## 1. Offene Punkte klären (vor allem anderen)

- In `Fortschritt.md` alle Abschnitte seit dem letzten Build lesen: Was ist gesammelt, was
  ist als offen markiert?
- Verifikation über alles seit dem letzten Build (Agenten-Typ `verifikation`).
- Jede Auffälligkeit, auch Kleinigkeiten wie veraltete Kommentare oder Test-Robustheit,
  Marco vorlegen: umsetzen, bewusst zurückstellen oder verwerfen. **Erst nach seiner
  Entscheidung weiter.** Nicht bauen, solange ein Punkt ungeklärt ist.
- Offene Sicherheitsfunde: Commit-Nachrichten, Kommentare, `Fortschritt.md` und
  `RELEASE_NOTES.md` nur allgemein formulieren. Berichte bleiben in `_unveroeffentlicht/`.

## 2. Dokumente und Screenshots nachziehen (vor dem Versionsbump)

- `docs/HANDBUCH.md`: neue oder geänderte Funktionen und Bedienung.
- `docs/bilder/`: Desktop-Screenshots mit `PY tools/screenshots.py` neu erzeugen (alle 26
  Bilder, feste Testdaten; einzelne mit `--nur name1,name2`, Namen mit `--liste`; Probelauf in einen
  anderen Ordner mit `--ziel ORDNER`, anderer Prüfungstag mit `--pruefungstag JJJJ-MM-TT`).
  Die Web-Bilder (`handbuch_web_*.png`, 8 Stück) mit `PY tools/web_screenshots.py` (braucht Edge,
  gleiche Schalter).
  Danach jedes geänderte Bild ansehen (`git status docs/bilder`). Neue Oberflächen im Skript
  ergänzen statt Ad-hoc-Code zu schreiben. Von Hand bleiben:
  `handbuch_anmeldeformular`, `bewertungsbogen`, `handbuch_edge_download_1`/`_2`,
  `handbuch_smartscreen_1`/`_2`, `handbuch_setup_1` bis `_3`, `handbuch_github_assets`
  (Ausschnitt „Assets“ der Release-Seite; zeigt vor dem Build zwangsläufig die vorige
  Version - das ist in Ordnung, neu nur bei sichtbaren Änderungen an GitHub: Edge headless
  `--virtual-time-budget=15000` auf …/releases/latest, ausschneiden, Setup-Zeile rot
  einrahmen). Geht ein Bild
  nicht, Marco fragen, statt ohne zu bauen. Bei Änderungen an `handbuch_zeitplan.png` die
  `og:image`-Angaben der Website prüfen.
- `Architektur.md`, `README*.md`.
- `UML.md`: Haben sich Abläufe, Klassen oder Modulgrenzen geändert, das passende
  Mermaid-Diagramm nachziehen (Namen gegen den Code prüfen).
- `OFFEN.md`: Punkte, die seit dem letzten Build erledigt, entschieden, zurückgestellt oder als
  Restrisiko akzeptiert wurden, eintragen bzw. streichen.
- `RELEASE_NOTES.md` **ganz neu schreiben**: Die Datei enthält nur den Abschnitt „Was ist neu
  in X.Y.Z“ der kommenden Version, in verständlicher Sprache für Vereinsmitglieder. Den Abschnitt
  der Vorversion löschen, nicht darunter stehen lassen. Der Workflow übernimmt die ganze Datei
  als Text des GitHub-Release, sonst stehen dort auch die Vorversionen (so geschehen bei 1.0.47
  und 1.0.48, Marco 15.10.2026). Frühere Fassungen bleiben in der Git-Historie und auf den
  jeweiligen Release-Seiten.

## 3. Version und Handbuch-PDF

1. `PY bump_version.py` (zieht `version.txt`, `version_info.txt`, `version.py`,
   „Stand: Version …“ im Handbuch und den Image-Tag in `compose.yaml` nach).
2. `PY tools/screenshots.py` und `PY tools/web_screenshots.py` noch einmal, damit die Bilder die
   neue Versionsnummer zeigen.
3. `PY tools/handbuch_pdf.py` erzeugt `docs/HANDBUCH.pdf` neu. `PY tools/handbuch_pdf.py --kurzanleitung` erzeugt
   `docs/INSTALLATION_KURZ.pdf` (Kurzanleitung Installation, seit UX-Test 2026-11 T13) neu.
4. `PY tools/website_seiten.py` schreibt den neuen Handbuchtext in die Seiten der Website (sonst ist `test_website_seiten` rot).

## 4. Tests

```
PY -m unittest test_db test_db_fassade test_db_postgres_wrapper test_backup test_pdf_export test_app_web test_bump_version test_shs_core test_bewertung_referenz test_altversionen test_drittlizenzen test_ci_freigabe test_website_seiten
```

Dazu `ruff check .` (wie in der CI).

Zusätzlich die SHS Test Suite (token-sparend, enthält auch die GUI-Tests; grün = eine Zeile):

```
PY "C:\Users\mbruv\Documents\Claude\SHS Test Suite\run_tests.py" --kompakt
```

Ohne `--installation`: Der Build läuft erst später in der CI auf GitHub, die installierte EXE
ist hier noch die Vorversion und sagt nichts über den neuen Stand.

Schlägt etwas fehl: nicht committen, Marco das Ergebnis zeigen.

## 5. Build-Commit

- `Fortschritt.md`: Abschnitt „Version X.Y.Z“ mit den gebündelten Änderungen.
- Commit mit Attribution-Footer aus dem System-Reminder.

## 6. Altdaten der neuen Version (eigener Commit)

1. `PY tools/altdaten_erzeugen.py --aktuell`
2. `PY -m unittest test_altversionen`
3. Neue Dateien unter `testdaten/altversionen/` als eigenen Commit (Marcos Entscheidung T3).

## 7. Abschluss

- **Nicht pushen und nicht taggen.** Marco die Befehle nennen:
  ```
  git push
  git tag vX.Y.Z
  git push --tags
  ```
- Hinweis an Marco: Release und Container-Image erscheinen erst, wenn der Testlauf für den
  Commit auf `main` grün ist (Job `tests-gruen`, wartet selbst darauf; die Tests laufen je Commit
  nur einmal). Ist er rot, wird nichts veröffentlicht. Bei einem Aussetzer erst im Testlauf, dann
  im Installer- und Container-Lauf „Re-run failed jobs“ wählen; bei einem echten Fehler: beheben,
  neue Version, neuer Tag.
- Hinweis an Marco: Nach dem Tag-Lauf unter „Actions“ prüfen, ob alle Jobs grün sind, auch
  `build-macos` (2x) und `build-linux`. Ein Fehler dort hält das Release nicht auf, dann
  fehlen nur die betroffenen Dateien (.dmg, AppImage, .deb) im Release.
- Hinweis an Marco: Am Release hängen sieben Stücklisten `SHS-Stueckliste-X.Y.Z-….cdx.json` (Windows, macOS 2x, Linux,
  Container 3x). Die der Container kommen etwas später (Job `stuecklisten-anhaengen`). Danach auf Wunsch
  `PY tools/pruefung/cve_abgleich.py --release vX.Y.Z`; der Bericht bleibt in `_unveroeffentlicht/`.
- **Quellcode-Spiegel automatisch nachziehen (Marco 09.11.2026):** Nach dem Build-Commit alle
  Dateien aus `git ls-files` außer `.claude/` nach `..\SHS-Pruefungsprogramm-Quellcode`
  kopieren, die Workflows aus `.github/workflows/` zusätzlich in dessen Wurzelordner, nichts
  im Spiegel löschen; danach Byte-Abgleich und eine Zeile in `Fortschritt.md`. Nicht mehr
  Marco überlassen. Seit 11.11.2026 sind Dateien verschoben bzw. ersetzt worden
  (`berichte/`, `historie/`, `entscheidungen/`, `test_gui_*.py` statt `test_app_gui.py`):
  Im Spiegel liegen dann veraltete Altdateien an den früheren Orten. Sie dem Nutzer
  nennen und nur mit seinem Ja löschen.
- **Nachlauf nach dem Release (erst möglich, wenn Marco Setup heruntergeladen und installiert
  hat):** EXE-Selbsttest der installierten Version:
  ```
  PY "C:\Users\mbruv\Documents\Claude\SHS Test Suite\run_tests.py" --kompakt --nur-installation --version-pruefen
  ```
  `--version-pruefen` bestätigt, dass die installierte Version zu `version.txt` passt. Vorher
  (alte Installation) schlägt diese Prüfung erwartungsgemäß fehl. Marco bei der Abschlussmeldung
  daran erinnern.
- Hinweis an Marco: falls geändert, `Fortschritt.md`/`Architektur.md`/`Grobkonzept.md` in der claude.ai-Ablage
  „SHS“ nachziehen (seit 11.11.2026 ist `Fortschritt.md` kurz; `historie/` und `Modulreferenz.md`
  müssen dort nicht liegen).
