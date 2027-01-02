# SHS-Prüfungsprogramm – Build & Release (Windows-Installer)

Diese Anleitung beschreibt, wie aus dem Python-Quellcode eine fertige
Windows-Installationsdatei (`SHS-Pruefungsprogramm-Setup-X.Y.Z.exe`) entsteht,
und wie sichergestellt wird, dass eine neue Version eine ältere automatisch
**aktualisiert** (statt danebenzuinstallieren oder eine manuelle
Deinstallation zu verlangen).

Die eigentliche Programmentwicklung läuft plattformunabhängig, der
Installer-Build (dieser Abschnitt) muss aber auf einem **Windows-Rechner**
erfolgen, weil PyInstaller eine Windows-.exe nur unter Windows erzeugen kann
und Inno Setup ein reines Windows-Werkzeug ist.

Die Vorschau-Versionen für macOS und Linux entstehen nur über GitHub Actions,
siehe [unten](#macos--und-linux-vorschau).

## Voraussetzungen (einmalig, auf dem Windows-Build-Rechner)

1. Python 3.14+ installiert.
2. Inno Setup installiert (kostenlos, <https://jrsoftware.org/isinfo.php>) –
   stellt den Befehl `ISCC.exe` (Inno Setup Compiler) bereit.
3. Im Projektordner:

   ```
   pip install -r requirements.txt
   pip install pyinstaller
   ```

## Ablauf für ein neues Release

Am einfachsten `build_installer.bat` ausführen – das Skript erledigt alle
Schritte unten automatisch, inklusive der Versionsnummer. Die folgende
Beschreibung ist für den Fall gedacht, dass die Schritte einmal von Hand
nachvollzogen werden müssen.

**Versionsnummer:** wird NICHT mehr von Hand eingetragen. `version.txt` ist
die alleinige Quelle der aktuellen Version (z. B. `1.0.5`). Bei jedem Build
erhöht `bump_version.py` automatisch die 3. Stelle (Patch) um 1 – erreicht
sie 99, beginnt sie wieder bei 0 und die 2. Stelle (Minor) wird um 1 erhöht
(und so weiter, sinngemäß auch für die 1. Stelle). `bump_version.py`
schreibt die neue Nummer in `version.txt`, `version_info.txt` und
`version.py`; `build_installer.bat` liest sie danach aus und gibt sie
unverändert an Inno Setup weiter, sodass überall (Datei „Eigenschaften“ der
.exe, Installer-Dateiname, Windows-Systemsteuerung) dieselbe Nummer steht.
Manuell ausgeführt wird sie mit:

```
python bump_version.py
```

(gibt die neue Versionsnummer aus und schreibt die drei Dateien).

Zusätzlich zieht `bump_version.py` die Zeile „Stand: Version X.Y.Z.“ in
`docs/HANDBUCH.md` nach. Das PDF-Handbuch erzeugt es nicht selbst (dafür wird
Edge oder Chrome gebraucht) – danach deshalb einmal ausführen (der zweite Aufruf erzeugt
die Kurzanleitung `docs/INSTALLATION_KURZ.pdf`):

```
python tools/handbuch_pdf.py
python tools/handbuch_pdf.py --kurzanleitung
```

1. **Versionsnummer erhöhen** (siehe oben – bei `build_installer.bat`
   automatisch Schritt 2/4), danach das PDF-Handbuch neu erzeugen:

   ```
   python bump_version.py
   python tools/handbuch_pdf.py
   python tools/handbuch_pdf.py --kurzanleitung
   python tools/website_seiten.py
   ```

2. **Die .exe bauen** (PyInstaller, `--onefile`, siehe `build.spec`):

   ```
   pyinstaller build.spec
   ```

   Ergebnis: `dist\SHS-Pruefungsprogramm.exe` – eine einzelne Datei, die
   Python, PySide6, reportlab und den gesamten Quellcode enthält. Kurz
   testen, ob sie startet, bevor der Installer gebaut wird. **Wichtig:**
   Schritt 1 muss vorher gelaufen sein, damit die neue Versionsnummer schon
   in `version_info.txt` steht, wenn PyInstaller sie einbettet.

3. **Den Installer bauen** (Inno Setup), mit der in Schritt 1 erzeugten
   Versionsnummer (hier als Beispiel `1.1.0`):

   ```
   ISCC installer.iss /DMyAppVersion=1.1.0
   ```

   Ergebnis: `Output\SHS-Pruefungsprogramm-Setup-1.1.0.exe` – das ist die
   Datei, die an den Verein/die Nutzer weitergegeben wird.

## Warum ein Update automatisch funktioniert

- `installer.iss` verwendet eine **feste `AppId` (GUID)**, die sich mit
  jeder Version NIE ändert. Windows/Inno Setup erkennt eine vorhandene
  Installation ausschließlich über diese Id – nicht über den Namen oder die
  Versionsnummer. Läuft der neue Installer, findet er dieselbe Id wieder,
  behandelt die Installation also als Update derselben Anwendung und
  überschreibt sie an Ort und Stelle.
- Der Installationsordner (`DefaultDirName`) leitet sich ebenfalls von dieser
  festen Id ab, landet also bei jeder Version am selben Ort.
- Die App wird als **eine einzige .exe** (`--onefile`) gebaut – es gibt keine
  losen DLL- oder Zusatzdateien im Installationsordner, um die man sich beim
  Update kümmern müsste (einzige Ausnahme: die Lizenzdateien `LICENSE.txt` und
  `THIRD_PARTY_LICENSES.txt`, die der Installer ebenfalls einfach ersetzt).
- Der Installer zeigt vor der Installation die MIT-Lizenz (englisches Original aus
  `LICENSE`, `LicenseFile=LICENSE`) und geht erst weiter, wenn sie mit "Ich akzeptiere
  die Vereinbarung" angenommen wurde – auch bei einem Update (Marco 01.11.2026).
  Ein Update ist schlicht "alte .exe durch neue ersetzen".
- Ist die Anwendung beim Update gerade geöffnet, fordert der Installer
  (`CloseApplications=yes`) automatisch zum Schließen auf und startet sie
  nach der Installation auf Wunsch wieder (`RestartApplications=yes`) – der
  Nutzer muss sie nicht selbst beenden. Die App speichert dabei offene Ergebnisse
  automatisch. Bleibt etwas ungespeichert und verwirft der Nutzer es nicht
  ausdrücklich, bleibt die App offen und der Installer meldet das (H-4,
  05.10.2026).
- Das klappt nicht immer: Hält z. B. ein Virenscanner die `.exe` ebenfalls offen, verzichtet
  Inno Setup auf das automatische Schließen. Deshalb meldet sich das Programm zusätzlich mit
  einem Mutex an (`AppMutex` in `installer.iss`, `laufkennung_setzen()` in `desktop_programm.py`). Das
  Setup erkennt es damit gleich zu Beginn und bittet, es zu schließen. Das wirkt ab einer
  laufenden Version 1.0.44. Auch die Deinstallation erkennt so ein laufendes Programm.

**Wichtig:** Die `AppId` in `installer.iss` (`#define AppId ...`) darf bei
zukünftigen Releases **niemals verändert werden**. Nur die `AppVersion`
(Schritt 3 oben) ändert sich von Release zu Release.

## Nutzerdaten (Termine) sind von Updates/Deinstallation nicht betroffen

Die vom Verein angelegten Prüfungstermine (SQLite-Dateien) werden bewusst
**nicht** im Installationsordner gespeichert, sondern im Benutzerprofil unter:

```
%USERPROFILE%\SHS-Pruefungsprogramm\Termine
```

(siehe `db.py`, Funktion `termine_ordner()`). Der Installer installiert,
aktualisiert und deinstalliert ausschließlich den Programmordner – dieser
Termine-Ordner bleibt bei jeder dieser Aktionen unangetastet. Ein Update
"sieht" also weiterhin alle bisherigen Prüfungstermine, ohne dass dafür im
Installer irgendetwas Besonderes nötig wäre.

## Browser blockiert den Download

Noch vor SmartScreen kann schon der Browser die Setup-Datei als „ungewöhnlich“ oder
„gefährlich“ blockieren. Er prüft nicht den Inhalt, sondern den Ruf der Datei, und eine neue,
unsignierte Version wurde noch kaum heruntergeladen. Die Freigabe geht über die
Download-Liste des Browsers (Chrome: Strg + J → „Gefährliche Datei behalten“ bzw.
„Trotzdem behalten“; Edge: „Mehr anzeigen“ → Pfeil neben „Löschen“ → „Trotzdem
beibehalten“, ältere Versionen „…“ → „Beibehalten“). Die Schritte für die Nutzer stehen im Handbuch, Kapitel 2. Nach einer
Signierung (siehe unten) dürfte die Sperre seltener werden, ganz verschwinden muss sie nicht.

## Windows-SmartScreen-Warnung beim ersten Start

Da die Setup-Datei nicht signiert ist (siehe unten, warum das hier bewusst so
bleibt), zeigt Windows beim allerersten Start auf einem Rechner die
SmartScreen-Meldung "Der Computer wurde durch Windows geschützt" (ältere Windows-Versionen:
"Windows hat den Start dieser App verhindert") mit "Herausgeber: Unbekannter Herausgeber". Das ist normal für neu gebaute, unsignierte
.exe-Dateien und kein Hinweis auf ein Problem mit dem Programm.

**So geht es weiter:** Auf der Warnmeldung auf "Weitere Informationen"
klicken, dann erscheint der Button "Trotzdem ausführen". Das ist nur beim
ersten Start auf einem Rechner nötig – bei jedem weiteren Start (auch nach
einem Update) erscheint die Meldung auf demselben Rechner nicht erneut.

**Warum unsigniert bleibt:** Eine Signatur, die diese Meldung zuverlässig
verhindert, würde eine laufende Kosten- bzw. Aufwandsverpflichtung bedeuten
(z. B. Azure Artifact Signing ab ca. 10 $/Monat, ein klassisches
Code-Signing-Zertifikat ab ca. 150 $/Jahr). Seitdem das Repository öffentlich
und unter der [MIT-Lizenz](LICENSE) verfügbar ist und der Build bereits über
GitHub Actions läuft (siehe unten), sind die Voraussetzungen für die
kostenlose Signierung über die SignPath Foundation erfüllt; die dafür nötige
[Code Signing Policy](CODE_SIGNING_POLICY.md) ist bereits vorbereitet. Die
eigentliche Bewerbung bei SignPath sowie die Aktivierung von MFA auf dem
GitHub-Konto stehen aber noch aus – bis dahin bleibt die Setup-Datei
unsigniert und der einmalige Klick auf "Trotzdem ausführen" ist weiterhin
nötig.

**Beim Weitergeben der Setup-Datei an neue Nutzer:** kurz auf diesen
Klick hinweisen, damit niemand die Installation deswegen abbricht.

## Installer automatisch über GitHub Actions bauen (Alternative zu lokal)

Seit der Umstellung auf ein GitHub-Repo gibt es neben dem lokalen Build über
`build_installer.bat` auch einen automatisierten Weg: der Workflow
`.github/workflows/build-installer.yml` baut denselben Installer auf einem
GitHub-Windows-Runner – nützlich, wenn gerade kein Windows-Rechner zur Hand
ist, oder um den Build-Schritt nicht mehr manuell erledigen zu müssen.

**Wichtiger Unterschied zum lokalen Build:** Der Workflow ruft
`bump_version.py` NICHT selbst auf, sondern baut mit der Nummer, die schon in
`version.txt` eingecheckt ist. Ablauf für ein Release darüber:

1. Lokal einmal `python bump_version.py` ausführen (oder die Zahl von Hand in
   `version.txt` setzen).
2. `python tools/handbuch_pdf.py` und `python tools/website_seiten.py` ausführen, dann die geänderten
   `version.txt`/`version_info.txt`/`version.py` sowie `docs/HANDBUCH.md`/
   `docs/HANDBUCH.pdf` und die Seiten `docs/*.html` committen und pushen.
3. Einen Versions-Tag setzen und pushen:

   ```
   git tag v1.2.0
   git push origin v1.2.0
   ```

   `main` muss vorher oder zugleich gepusht sein: Veröffentlicht wird nur, wenn der Testlauf
   (`tests.yml`) für genau diesen Commit grün ist. Der Tag startet keinen eigenen Testlauf,
   der Job `tests-gruen` wartet auf den vorhandenen (je nach Rechner bis über 2 Stunden). Ist er
   rot, erscheint nichts; nach einem Aussetzer dort und danach hier „Re-run failed jobs“ wählen.

   Der Tag löst den Workflow automatisch aus, baut die Setup-Datei, prüft die gebaute und die
   still installierte .exe mit `--selbsttest` (bricht bei einem Fehler ab) und veröffentlicht
   sie – zusammen mit den Mac- und Linux-Dateien, siehe
   [macOS- und Linux-Vorschau](#macos--und-linux-vorschau) – als GitHub Release (Reiter „Releases" im Repo). Als Beschreibung dient
   `RELEASE_NOTES.md` („Was ist neu“ in Alltagssprache – vor jedem Build neu
   schreiben und mit committen), darunter automatisch erzeugte Release-Notes.

Zum reinen Testen, ohne gleich ein Release zu erzeugen, lässt sich derselbe
Workflow auch manuell anstoßen: Im Repo unter „Actions" → „Installer bauen" →
„Run workflow". Das Ergebnis liegt dann als herunterladbares Artefakt am
Workflow-Lauf, ohne dass ein Release entsteht.

Die Kurz-Checkliste unten gilt für beide Wege – bei einem Actions-Build sind
Schritt 2 und 3 (PyInstaller/Inno Setup) bereits durch den Workflow erledigt,
Testinstallation und Versionsdisziplin bleiben aber genauso wichtig.

**Derselbe Versions-Tag löst zusätzlich einen zweiten Workflow aus:**
`.github/workflows/build-container.yml` baut bei jedem `vX.Y.Z`-Tag auch das
Container-Image der Web-Version und veröffentlicht es nach `ghcr.io` – mit
genau derselben Versionsnummer aus `version.txt`. Ein einziger Tag-Push
versorgt damit sowohl den Windows-Installer als auch das Container-Image mit
derselben Version. Details siehe `README_CONTAINER.md`.

**Wichtig – Reihenfolge unbedingt einhalten:** Beide Workflows bauen NICHT mit
dem Tag-Namen selbst, sondern mit der Nummer, die zum Zeitpunkt des Tags
bereits in `version.txt` **eingecheckt** ist. Wird zuerst getaggt und erst
danach (oder gar nicht) die per `bump_version.py` erhöhte `version.txt`
committet/gepusht, baut der Workflow anstandslos mit der ALTEN Nummer weiter –
der fertige Installer/das Image heißt dann irreführend anders als der Tag
(genau das ist schon einmal passiert: Tag `v1.0.8` gesetzt, aber `version.txt`
enthielt zu dem Zeitpunkt noch `1.0.7` – der Installer hieß entsprechend
`SHS-Pruefungsprogramm-Setup-1.0.7.exe`). Beide Workflows prüfen das seitdem
selbst (Schritt „Prüfen, dass der Tag zu `version.txt` passt") und brechen mit
einer klaren Fehlermeldung ab, statt ein falsch benanntes Release stillschweigend
zu veröffentlichen – die richtige Reihenfolge bleibt trotzdem wichtig, um diesen
Abbruch gar nicht erst zu provozieren:

```
python bump_version.py
python tools/handbuch_pdf.py
python tools/handbuch_pdf.py --kurzanleitung
python tools/website_seiten.py
git add version.txt version_info.txt version.py compose.yaml docs/HANDBUCH.md docs/HANDBUCH.pdf docs/INSTALLATION_KURZ.pdf docs/*.html
git commit -m "Version X.Y.Z"
git push
git tag vX.Y.Z && git push origin vX.Y.Z
```

## macOS- und Linux-Vorschau

Seit Marcos Entscheidung vom 07.10.2026 baut derselbe Workflow `build-installer.yml`
zusätzlich zur Windows-Version (alle nicht signiert, als „Vorschau“ gekennzeichnet):

| Job | Runner | Ergebnis | Selbsttest |
|---|---|---|---|
| `build-macos` (Apple Silicon) | `macos-15` | `SHS-Pruefungsprogramm-X.Y.Z-macOS-AppleSilicon.dmg` | gebaute App und App aus dem eingebundenen .dmg |
| `build-macos` (Intel) | `macos-15-intel` | `SHS-Pruefungsprogramm-X.Y.Z-macOS-Intel.dmg` | wie oben |
| `build-linux` | `ubuntu-22.04` | `SHS-Pruefungsprogramm-X.Y.Z-x86_64.AppImage`, `shs-pruefungsprogramm_X.Y.Z_amd64.deb` | gebauter Ordner, AppImage, installiertes .deb |

- `build.spec` erkennt das System: unter macOS entsteht `dist/SHS-Pruefungsprogramm.app`,
  unter Linux der Ordner `dist/SHS-Pruefungsprogramm/`. AppImage und .deb baut daraus
  `tools/linux_pakete.sh`; appimagetool und die AppImage-Runtime werden mit fester Version
  und Prüfsumme geladen (S-3).
- Linux wird bewusst auf Ubuntu 22.04 gebaut: Das Programm läuft dann auf allen Systemen ab
  glibc 2.35. Wird der Runner eingestellt, auf den nächsten wechseln und die
  Mindestversion im Handbuch anpassen.
- Lizenzen (Marco 01.11.2026): Die .dmg baut `dmgbuild` (feste Version im Workflow) mit den
  Einstellungen aus `tools/dmg_einstellungen.py`. Beim Öffnen fragt macOS die MIT-Lizenz ab;
  im Abbild liegen `LICENSE.txt` und `THIRD_PARTY_LICENSES.txt`. Der Workflow prüft per
  `hdiutil udifderez`, dass die Lizenz-Ressource drin ist. dmgbuild nutzt intern
  `hdiutil udifrez`, das Apple als veraltet führt; fällt es weg, schlägt dieser Schritt fehl.
  Das .deb legt `LICENSE` als `/usr/share/doc/shs-pruefungsprogramm/copyright` ab, das AppImage
  beide Dateien unter `usr/share/doc/shs-pruefungsprogramm/`.
- **Ein Fehler in einem Mac- oder Linux-Job hält das Release nicht auf.** Der `release`-Job
  veröffentlicht dann die Windows-Version und die übrigen Dateien; der fehlgeschlagene Job
  ist im Lauf rot. Nach jedem Tag-Build deshalb im Reiter „Actions“ nachsehen, ob alle Jobs
  grün sind, und fehlende Dateien bei Bedarf mit dem nächsten Build nachliefern.
- macOS-Version ohne Apple-Signatur: Nutzer müssen den ersten Start einmal erlauben
  (Handbuch, Kapitel 2). Für eine Signatur mit Beglaubigung („Notarisierung“) wäre eine
  Apple-Developer-Mitgliedschaft nötig.
- Das Programmsymbol liegt in `symbol/` (`.png`, `.ico`, `.icns`) und wird mit
  `python tools/programmsymbol.py <foto.jpg>` aus dem Beagle-Foto erzeugt; dasselbe Werkzeug
  schreibt auch das Website-Symbol `docs/favicon.png`.

## Kurz-Checkliste pro Release

- [ ] `bump_version.py` gelaufen (automatisch über `build_installer.bat`,
      oder von Hand) – neue Nummer steht in `version.txt`/`version_info.txt`
- [ ] `tools/handbuch_pdf.py` gelaufen – `docs/HANDBUCH.md` und
      `docs/HANDBUCH.pdf` zeigen die neue Nummer; mit `--kurzanleitung` auch
      `docs/INSTALLATION_KURZ.pdf` neu erzeugt
- [ ] Bei einem Release über GitHub Actions: die geänderte `version.txt`
      (und `version_info.txt`/`version.py`/`docs/HANDBUCH.md`/`.pdf`) **committet UND gepusht**, bevor
      der Tag gesetzt wird – siehe Warnkasten oben
- [ ] `pyinstaller build.spec` erfolgreich, `dist\SHS-Pruefungsprogramm.exe`
      kurz angetestet; `build\THIRD_PARTY_LICENSES.txt` wurde dabei erzeugt
      (`tools/drittlizenzen.py`, bricht bei fehlenden Lizenzangaben ab)
- [ ] `ISCC installer.iss /DMyAppVersion=X.Y.Z` erfolgreich
- [ ] Setup-Datei auf einem Testrechner mit vorheriger Version installiert
      und geprüft, dass (a) die neue Version läuft und (b) vorhandene
      Termine-Dateien weiterhin sichtbar sind
- [ ] `AppId` in `installer.iss` **nicht** verändert
- [ ] Nach dem Release: Dort hängen sieben Stücklisten `SHS-Stueckliste-X.Y.Z-….cdx.json` (Windows, macOS 2x,
      Linux, Container 3x). Fehlt eine, den Job im Lauf ansehen; das Release selbst hält das nicht auf
- [ ] Nach dem Tag-Lauf unter „Actions“ prüfen, dass auch `build-macos` (2x) und
      `build-linux` grün sind und das Release .exe, beide .dmg, AppImage und .deb enthält
