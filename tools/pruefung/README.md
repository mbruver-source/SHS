# Prüfkasten für selbstständige Durchsichten

Werkzeuge der Durchsicht vom 28.11.2026 (Aufgabe A14). Sie liegen nur im Repo, nicht im Installer. Alle arbeiten
**lesend oder auf einer Kopie**; kein Werkzeug ändert Dateien des Projekts. Aufruf aus dem Projektordner mit dem
Anaconda-Python (`C:\Users\mbruv\anaconda3\python.exe`).

## Merkblatt

Durchsichten ohne Auftrag zum Ändern: nicht durch Lesen suchen, sondern mit Experimenten auf Kopien (simulierte
Uhr, Mutationstests, Fuzzing, statische Scans, Messungen). Jeden Verdacht vor der Meldung gegen `OFFEN.md`,
`entscheidungen/`, `_unveroeffentlicht/` und die breiten Tests prüfen; Mutationsergebnisse mit schmaler Testauswahl
nie ungeprüft melden. Hypothesen getrennt von Belegtem.

## Werkzeuge

| Datei | Zweck |
|---|---|
| `sitecustomize.py` | Uhr-Simulation: mit `PYTHONPATH=tools/pruefung` und `SHS_FAKE_HEUTE=2027-01-02T12:00:00` melden `datetime.date.today()` und `datetime.datetime.now()` einen festen Tag. Ohne die Umgebungsvariable wirkungslos. Damit die Suite an Stichtagen und Wechseln (Jahres-, Monats-, Schaltjahr) laufen lassen; Tests, die gefälschte Uhr und echte Dateizeiten vergleichen (`test_backup` Mindestabstand), schlagen dann als Artefakt fehl. |
| `mutiere.py` | Mutationstest einer reinen Logik-Datei auf einer Kopie des Arbeitsstands (`git ls-files`). `--zeilen` begrenzt den Bereich, `--nur` prüft die Überlebenden eines früheren Laufs mit breiteren Tests nach. Verweigert Module mit Dateizugriff (Sperrliste) und Arbeitsordner im Projekt. |
| `attribut_scan.py` | `self.<Name>`-Zugriffe ohne Definition in `app.py` und `desktop_*.py` (braucht PySide6). |
| `link_check.py`, `anker_check.py` | Relative Links und Inhaltsverzeichnis-Anker in Markdown und HTML. |
| `cve_abgleich.py` | Stücklisten (`SHS-Stueckliste-*.cdx.json`) mit den Datenbanken OSV und NVD abgleichen: Dateien angeben oder `--release` (lädt die des neuesten Releases mit `gh`). Der Bericht liegt nur in `_unveroeffentlicht/`; er nennt Treffer je Baustein, nicht, ob das Programm betroffen ist. Dauert wegen der Abfragegrenze der NVD rund zwei Minuten. |
| `offen_check.py` | `OFFEN.md` gegen `entscheidungen/`. |

## Beispiele

```powershell
# Uhr am Stichtag der neuen Prüfungsordnung
$env:SHS_FAKE_HEUTE = "2027-01-02T12:00:00"; $env:PYTHONPATH = "tools/pruefung"
C:\Users\mbruv\anaconda3\python.exe -m pytest -q test_gui_demo.py
Remove-Item Env:SHS_FAKE_HEUTE, Env:PYTHONPATH

# Mutationstest, dann Überlebende mit breiteren Tests nachprüfen (Datei mit Zeilen "Zeile N: Art")
C:\Users\mbruv\anaconda3\python.exe tools/pruefung/mutiere.py lr_abrechnung.py test_lr_abrechnung.py
C:\Users\mbruv\anaconda3\python.exe tools/pruefung/mutiere.py lr_abrechnung.py test_lr_abrechnung.py test_gui_verwaltung.py --nur ueberlebt.txt
```

## Regeln aus der Durchsicht

- Überlebende Mutanten sind oft gleichwertige Mutanten oder Folge einer zu schmalen Testauswahl. Nur melden, wenn
  ein Eingabewert mit falschem Ergebnis benannt werden kann.
- Nie Module mutieren, die Dateien löschen oder schreiben (`db_termine`, `db_verbindung`, `db_import`,
  `db_sicherung`, `desktop_gemeinsam`); `mutiere.py` verweigert sie (Sperrliste im Skript).
- Mehrere Läufe parallel sind möglich; jeder bekommt einen eigenen Arbeitsordner.
- Fuzzing mit `hypothesis` (steht in `requirements-dev.txt`) für Datums-, Zahlen-, CSV-, JSON- und Web-Eingaben:
  Erwartung „keine andere Ausnahme als `ValueError`“, gespeicherte Werte bleiben in ihren Bereichen.
