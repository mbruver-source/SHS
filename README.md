# SHS-Prüfungsprogramm

**Prüfungen im Spürhundsport (SHS) planen, auswerten und drucken – ohne Tabellenkalkulation.**

Das SHS-Prüfungsprogramm ist ein kostenloses Programm für Windows (macOS und Linux als
Vorschau) für die Prüfungsleitung eines Vereins. Es deckt den ganzen Ablauf eines
Prüfungstermins ab: von der Meldung der Teilnehmer über Zeitplan und Bewertungsbögen bis zu
Rangliste, Etiketten und Statistik.

Es ersetzt die bisherige LibreOffice-Datei „SHS Prüfungsprogramm“ samt Serienbrief-Vorlagen.
Wertnoten und Rangliste werden nach der VDH-Prüfungsordnung berechnet: für Prüfungen bis 31.12.2026 nach der
Fassung vom 01.07.2022 (wie in der LibreOffice-Datei), ab 01.01.2027 nach der neuen VDH PO-SHS. Das Programm
richtet sich dabei nach dem Prüfungsdatum des Termins.
**Du nutzt bisher die LibreOffice-Datei?** → [Umstiegsanleitung](docs/UMSTIEG.md)

🌐 **Website mit Handbuch:** [shs-pruefungsprogramm.de](https://shs-pruefungsprogramm.de/)

🎬 **Als Video:** [Das Programm in drei Minuten](https://www.youtube.com/watch?v=9qvzPjJj7kY) (YouTube) ·
[alle 18 Videos](https://shs-pruefungsprogramm.de/videos.html) zu einzelnen Aufgaben, zur neuen Prüfungsordnung und zum Bau von Behältnissen

![Ansicht „Ergebnisse eintragen“: Punkte je Disziplin eintragen, ungespeicherte Zeilen sind gelb markiert](docs/bilder/ergebniserfassung.png)

## Download

➡️ **[Aktuelle Version herunterladen](https://github.com/mbruver-source/SHS/releases/latest)**

**Windows:** Dort nach unten bis zum Kasten „Assets“ (= Dateien zum Herunterladen) scrollen, die Datei `SHS-Pruefungsprogramm-Setup-X.Y.Z.exe` laden und starten. Die übrigen Dateien (Mac, Linux, „Source code“) werden unter Windows nicht gebraucht.
Der Installer bringt alles mit, was das Programm braucht – Python oder andere Software
musst du nicht installieren. Administratorrechte sind nicht nötig.

> **Browser blockiert den Download:** Chrome, Edge (selten auch Firefox) halten die neue,
> unsignierte Datei vorsorglich für verdächtig. In der Download-Liste (Chrome: **Strg + J**)
> bei der Datei **„Behalten“** bzw. **„Trotzdem behalten“** wählen. Genaue Schritte je
> Browser: [Handbuch, Kapitel 2](docs/HANDBUCH.md#2-installation-und-updates).
>
> **Hinweis „Der Computer wurde durch Windows geschützt“:** Der Installer ist noch nicht
> digital signiert, deshalb warnt Windows beim ersten Start. Auf **„Weitere Informationen“**
> und dann **„Trotzdem ausführen“** klicken. Das ist nur einmal nötig.

**macOS und Linux (Vorschau):** Auf derselben Seite liegen außerdem
`SHS-Pruefungsprogramm-X.Y.Z-macOS-AppleSilicon.dmg` bzw. `…-macOS-Intel.dmg` sowie für Linux
`SHS-Pruefungsprogramm-X.Y.Z-x86_64.AppImage` und `shs-pruefungsprogramm_X.Y.Z_amd64.deb`.
Sie werden bei jedem Build automatisch geprüft, sind aber noch nicht auf echten Geräten
erprobt; Rückmeldungen sind willkommen. Die Mac-Version ist nicht bei Apple registriert,
den ersten Start musst du deshalb einmal erlauben – Schritt für Schritt im
[Handbuch, Kapitel 2](docs/HANDBUCH.md#2-installation-und-updates).

**Updates:** Im Programm unter **„Einstellungen“** auf **„Nach Updates suchen…“** klicken (geht
schon im Startbildschirm; bei geöffnetem Termin stehen die Einstellungen unten in der Seitenleiste).
Die neue Version einfach
über die alte installieren – deine Termine bleiben erhalten.

**Ausprobieren:** Der Button **„Demoprüfung“** spielt einmal einen kompletten Prüfungstag
mit erfundenen Daten vor und erklärt jeden Schritt – deine Termine bleiben dabei unberührt
(siehe [„Demoprüfung“](docs/HANDBUCH.md#demoprüfung)). Mit der
[Beispiel-CSV mit 20 erfundenen Teilnehmern](docs/beispiel_teilnehmer.csv) lässt sich das
Programm danach gefahrlos selbst testen – Anleitung im Handbuch unter
[„Ausprobieren mit Beispieldaten“](docs/HANDBUCH.md#ausprobieren-mit-beispieldaten).

## Was das Programm kann

Links im Fenster steht eine Seitenleiste mit allen Ansichten in der Reihenfolge eines Prüfungstermins:
vorbereiten, Prüfungstag, Abschluss.

| Bereich | Was du damit machst |
|---|---|
| **Überblick** | Startansicht mit den wichtigsten Zahlen des Termins, dem, was als Nächstes ansteht, und den nächsten Punkten der Checkliste. |
| **Termine** | Jeder Prüfungstermin ist eine eigene Datei. Anlegen, öffnen, zwischen Terminen wechseln, abgeschlossene Termine vollständig löschen. |
| **Teilnehmer** | Hundeführer, Hund, Art (ED/DK), Leistungsklasse, Disziplin und bis zu drei Suchgegenstände erfassen. Startnummern kommen aus festen Bereichen je Prüfung (auf Wunsch automatisch aus einer Größe je Prüfung festgelegt) und lassen sich gesammelt vergeben oder zurücksetzen, auch nur für eine Prüfung; Zahlungsstatus und „keine Teilnahme“ setzt ein Klick, auch für mehrere markierte Teilnehmer. Nicht erschienene Teilnehmer fallen damit aus Zeitplan, Wertung und Ausdrucken heraus. Stammdaten lassen sich aus einem früheren Termin übernehmen. |
| **Anmeldeformular** | Ausfüllbares Anmeldeformular (PDF) je Termin mit eingedruckten Termindaten und nur den angebotenen Prüfungen. Zurückgeschickte Formulare liest das Programm direkt ein – ohne Abtippen. |
| **Meldungen einlesen** | Andere Meldeformulare (Word, Foto, Scan) per KI-Assistent in eine CSV umwandeln und importieren; der passende Prompt ist dabei. Außerdem Import einer Teilnehmerliste als CSV-Datei (mit leerer Vorlage und Erklärung aller Spalten) und des OMA-Meldungs-Exports. |
| **Zeitplan** | Tagesablauf je Leistungsrichter mit Prüfungsblöcken und Pausen. Automatischer Verteilungsvorschlag oder Planung von Hand, Zeiten werden mitgerechnet. Dreikampf-Teams stehen nie gleichzeitig bei zwei Richtern; Überschneidungen werden rot markiert. Eine Pause lässt sich bei allen Richtern auf einmal einfügen, mit fester Uhrzeit auch mitten in einem Prüfungsblock zwischen zwei Teams. Auf Wunsch läuft jede Disziplin nur bei einem Richter gleichzeitig. |
| **Ergebnisse eintragen** | Such- und Anzeigeleistung je Disziplin eintragen, auch Disqualifikation und Abbruch: Startnummer, Enter, Punkte, Enter. Ungespeicherte Zeilen sind markiert. |
| **Rangliste** | Wertnote und Platz je Prüfung, automatisch berechnet, inklusive „nicht bestanden“ (unter 70 Punkten in einer Disziplin). |
| **Richter & Behältnisse** | Starts je Prüfung und die Zahl der mindestens nötigen Leistungsrichter, dazu die vorgeschlagene Anzahl Behältnisse je Klasse. |
| **Richter abrechnen** | Fahrtkosten (Kilometer × Satz, Standard 0,35 €) und Tagespauschale (Standard 50,00 €) je Leistungsrichter, Sätze je Termin und je Richter änderbar. Übersicht als PDF, Quittung je Richter zum Unterschreiben, CSV für ein Vereinstool. |
| **Checkliste** | Der Ablauf eines Prüfungstermins zum Abhaken, in aufklappbaren Abschnitten, mit eigenen Abschnitten und Punkten. |
| **Ausdrucke** | Bewertungsbögen (alle 12 Varianten ED/DK × LK 1–3), Ergebnisliste mit Hund (auch leer zum Ausfüllen), Etiketten, Statistik, Übersicht für die Prüfungsleitung, Richter-Bedarf, Zeitplan. Teilnehmerliste als CSV. |
| **Datensicherung** | Alle Termine in einer Sicherungsdatei (ZIP) sichern und wiederherstellen, auf Wunsch mit Passwort verschlüsselt (AES-256). |
| **Richter am Handy** | Optional, unter Windows auf dem eigenen Rechner (einmal vorbereiten, am Prüfungstag nur starten) oder mit eigenem Web-Server: Termin per Knopfdruck veröffentlichen und die Ergebnisse nach der Prüfung zurückholen („Für die Richter veröffentlichen…“, „Ergebnisse der Richter holen…“). Nur verschlüsselt (HTTPS) mit Prüfung des Server-Fingerabdrucks, Passwort im Windows-Tresor. Disqualifikation und Abbruch (mit Grund) werden mit übertragen. Hat nur einer geändert, Web oder PC, gilt dessen Wert; haben beide geändert, gilt das Web, und der Bericht nennt beide Werte. |
| **Demoprüfung** | Führt einen ganzen Prüfungstag mit erfundenen Daten vor – vom Termin bis zur Ergebnisliste. Das Programm klickt selbst, ein Fenster erklärt jeden Schritt. Der Demo-Termin wird danach gelöscht. |

![Ansicht „Überblick“ zwei Wochen vor der Prüfung: vier Zahlen, „Das steht an“ mit Knöpfen und die nächsten Punkte der Checkliste, links die Seitenleiste](docs/bilder/handbuch_ueberblick.png)

*Der Überblick zeigt nach dem Öffnen eines Termins, was als Nächstes ansteht.*

<table>
<tr>
<td width="60%"><img src="docs/bilder/zeitplan.png" alt="Zeitplan mit zwei Leistungsrichtern und der Liste offener Starts"></td>
<td width="40%"><img src="docs/bilder/bewertungsbogen.png" alt="Automatisch erzeugter Bewertungsbogen (ED, Leistungsklasse 3, Trümmerfeld)"></td>
</tr>
<tr>
<td align="center"><em>Zeitplan je Leistungsrichter</em></td>
<td align="center"><em>Bewertungsbogen, direkt als PDF</em></td>
</tr>
</table>

📖 **[Benutzerhandbuch](docs/HANDBUCH.md)** – Schritt für Schritt durch einen Prüfungstermin,
mit Screenshots (auch als [PDF zum Ausdrucken](docs/HANDBUCH.pdf)). Eine Kurzhilfe zu jeder
Ansicht steht im Programm unter **„Hilfe“**.

## Optional: Ergebniserfassung im Browser für mehrere Richter

Für größere Prüfungen gibt es zusätzlich eine Web-Version: Mehrere Richter tragen am
Prüfungstag gleichzeitig Ergebnisse über den Browser ein (Tablet, Handy, Laptop), jeder mit
eigenem Benutzerkonto. Termin, Teilnehmer, Zeitplan und Druck bleiben in der Desktop-App,
die Ergebnisse werden anschließend zurückgeholt - wahlweise im Browser (Admin-Seite) oder
direkt aus der Desktop-App (Ansicht „Richter am Handy“).

Die Web-Version läuft als Container. Unter Windows richtet das Programm sie auf deinem Rechner ein (Ansicht „Richter am
Handy“); für Linux oder einen eigenen Server braucht es etwas technische Einrichtung.
Für die meisten Vereine reicht die Desktop-App allein. Details: [README_CONTAINER.md](README_CONTAINER.md)

## Deine Daten

- Alles bleibt **auf deinem Rechner**, im Ordner `SHS-Pruefungsprogramm\Termine` in deinem
  Benutzerprofil. Das Programm schickt keine Teilnehmerdaten ins Internet. Nur „Nach
  Updates suchen“ fragt auf deinen Klick hin bei GitHub nach der neuesten Versionsnummer.
- Ein Termin lässt sich nach Abschluss vollständig löschen. Das ist gut für den Datenschutz,
  weil Teilnehmerdaten nicht länger als nötig aufbewahrt werden.
- Sichere deine Termine regelmäßig über die Ansicht **„Datensicherung“**, zum Beispiel auf
  einen USB-Stick. Ein vergessenes Sicherungs-Passwort lässt sich nicht wiederherstellen.

## Fragen, Fehler, Wünsche

Fehler gefunden oder eine Idee? Bitte unter
[Issues](https://github.com/mbruver-source/SHS/issues/new/choose) mit der Vorlage
**„Fehler melden“** bzw. **„Idee / Wunsch“** melden. Die Formulare fragen die wichtigen Angaben
(Programmversion, Schritte, Screenshot) direkt ab. Im Desktop-Programm liefert **„Diagnose
kopieren“** („Einstellungen“ → „Version, Lizenzen und Diagnose…“)
die technischen Angaben zum Einfügen. **Bitte keine echten
Teilnehmerdaten** in Meldungen oder Screenshots.

Sicherheitslücken bitte **nicht** als Issue melden, sondern wie in der
[Sicherheitsrichtlinie](.github/SECURITY.md) beschrieben.

## Für Entwickler

Python 3.14+, PySide6 (Desktop), Flask + PostgreSQL (Web), reportlab (PDF).

- Architektur und Module: [Architektur.md](Architektur.md)
- Installer bauen und Release erstellen: [README_INSTALLER.md](README_INSTALLER.md)
- Web-Version / Container: [README_CONTAINER.md](README_CONTAINER.md)
- Entscheidungs- und Änderungshistorie: [Fortschritt.md](Fortschritt.md)
- Mitwirken und Verhaltensregeln: [CONTRIBUTING.md](.github/CONTRIBUTING.md),
  [CODE_OF_CONDUCT.md](.github/CODE_OF_CONDUCT.md)

```
pip install -r requirements.txt -r requirements-dev.txt
python app.py        # Desktop-App starten
pytest               # Tests
```

## Lizenz

MIT – siehe [LICENSE](LICENSE).

Die ausgelieferten Programme enthalten Komponenten Dritter (u. a. Python, Qt/PySide6 unter der
LGPL-3.0, reportlab, Flask). Deren Lizenzen stehen in `THIRD_PARTY_LICENSES.txt`, die beim Build
mit `tools/drittlizenzen.py` erzeugt wird und neben dem installierten Programm liegt (Windows im
Programmordner, macOS im .dmg, Linux (.deb) unter `/usr/share/doc/shs-pruefungsprogramm/`,
Container unter `/app/`; im AppImage steckt sie nur im gebündelten Programmordner).

Welche Bausteine das sind, zeigt [STUECKLISTE.md](STUECKLISTE.md). Die genauen Stücklisten (SBOM, CycloneDX) je Paket und
Container-Image hängen als `SHS-Stueckliste-….cdx.json` am [jeweiligen Release](https://github.com/mbruver-source/SHS/releases/latest).

Die Windows-Installer sollen künftig kostenlos über die SignPath Foundation signiert werden;
siehe [CODE_SIGNING_POLICY.md](CODE_SIGNING_POLICY.md) für Rollen und Freigabeprozess.
