# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 01.2027).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

## 01.01.2027: Dezember 2026 nach `historie/2026-12.md` verschoben

Der Monat Dezember 2026 steht unverändert in `historie/2026-12.md`; Verweise der Form „Fortschritt.md „Titel““ in `OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.

## 02.01.2027: Funde der monatlichen QS-Prüfung behoben

Die monatliche Prüfung lief gegen 1.0.67 und meldete keine hohen, 10 mittlere und 9 geringe Funde. Marco hat alle zur Umsetzung
freigegeben. Umgesetzt auf dem Zweig `qs-2027-01`, ausgeliefert mit 1.0.68.

**Fehler**

- **Sicherheitskorrektur (S-1, veröffentlicht nach dem Release 1.0.68):** Die Ergebnistabelle deutete Notizen im Hinweis an der
  Zelle als HTML (1.0.65 bis 1.0.67). Jetzt erscheinen sie wörtlich, ebenso der Hinweis am Web-Knopf der Checkliste. Bericht:
  `berichte/Sicherheitspruefung-2027-01.md`. C45 (Statuszeilen) ist überholt.
  Zwei Tests dazu stehen mit Marcos Ja im Repo (nur harmlose Formatierung, keine Nachstellung).
- **Veröffentlichen mit überlangen Altwerten:** hält weiter an, nennt jetzt aber die betroffenen Teilnehmer und Felder auf einmal, höchstens 15
  (Marco). Gekürzt wird nichts.
- **„Rückgängig“ nach dem Löschen** holt auch Teilnehmer mit überlangem Altwert zurück.
- **`sync_termin.py`** lehnt einen Pfad ohne Termin-Datei ab, statt einen leeren Termin zu veröffentlichen.
- **Spalten ergänzen nach einem Update der Web-Version** geht auch, wenn mehrere gleichzeitig zugreifen.
- **Unzulässige Zeichen im Web** ergeben eine verständliche Meldung (400) statt „Fehler im Programm“.
- **`test_pruefkasten`** schlug nur am 02.01.2027 fehl (festes Testdatum), behoben.

**Release nur mit grünen Tests (Marco):** v1.0.67 ging mit rotem Testlauf hinaus. Installer und Container werden jetzt nur
veröffentlicht, wenn für genau diesen Commit ein grüner Lauf von `tests.yml` vorliegt (`tools/tests_gruen_abwarten.py` wartet darauf).
Der Tag startet keinen eigenen Testlauf mehr, geprüft wird je Commit einmal. Neu ist ein Linter (`ruff.toml`), auch er sperrt.

**Aufräumen**

- Fachregeln zu Abbruch, Disqualifikation und Teilpunkten stehen einmal in `shs_core.py` und `db_ergebnisse.py`; PC, Web und PDF
  nutzen sie. Der Statustext heißt überall „disqualifiziert: …“ bzw. „Abbruch: …“, Punkte liest das Web so streng wie der PC.
- `app_web.py` (4623 Zeilen) ist auf sieben Module aufgeteilt, B23 damit überholt.
- Die Seite je Teilnehmer nutzt dieselben Feldnamen und denselben Speicherweg wie Tabelle und Bogen. Seiten, die über ein Update
  hinweg offen waren, werden weiter angenommen (`_einzelseite_altes_formular`). Direkt vor jedem Schreiben von
  Punkten wird der Stand neu gelesen, wie bisher schon auf dieser Seite, jetzt auch im Bogen. `tools/lasttest_web.py`
  und `tools/web_screenshots.py` kennen die neuen Feldnamen.
- `container_weg._gesamtstand`, `bewertungsbogen` und `selbsttest` sind in benannte Schritte gegliedert, ohne Änderung am Verhalten
  (Gesamtstand: alte und neue Fassung mit rund 580.000 zufälligen Lagen verglichen, keine Abweichung).
- Toter Code, veraltete Kommentare und doppelte Tests entfernt, Testlücken geschlossen (`sync_termin`, Tresor in der CI),
  `CLAUDE.md` und `Architektur.md` berichtigt, private Angaben aus der Historie entfernt.

**Selbst entschieden (Marco kann alles ändern)**

- Funktionen, die nur noch Tests nutzten, sind samt diesen Tests gelöscht; behalten sind `moegliche_berichtigungen`, `offene_titel`,
  `zellzustand` und `rechnung_texte`, weil die Tests damit das Programm prüfen.
- Der Linter prüft nur ungenutzte und undefinierte Namen und Syntaxfehler, keine Stilfragen.
- Der Linter sperrt ein Release genauso wie ein roter Test.
- Punkte liest das Web so streng wie der PC: „+5“, „4_5“ und fremde Ziffern werden abgelehnt.
- Seiten je Teilnehmer, die vor einem Update geöffnet wurden (Feldnamen bis 1.0.67), werden weiter angenommen. Fehlt einer
  Anfrage der geladene Status, bleibt der gespeicherte unberührt.
- Der Bewertungsbogen liest Punkte vor dem Schreiben neu (Ergänzung zu B19): dieselbe Funktion wie für die Seite je Teilnehmer.
- Der einheitliche Statustext gilt auch im Bericht nach dem Übernehmen der Web-Ergebnisse.
- Die Modulnamen `app_web_*`; der Startpunkt `app_web:app` bleibt, am Container ändert sich nichts.

## 02.01.2027: Kopien ähnlich benannter Termine getrennt (Marco)

Ausgeliefert mit 1.0.68. Auf Marcos Frage nach weiteren Fehlfunktionen nachgestellt und auf sein Ja behoben.

- **Fehler:** Termine, deren Namen sich nur in Zeichen unterscheiden, die im Namen der automatischen Kopie ersetzt werden oder am
  Ende wegfallen („A“ und „A-“), teilten sich die Plätze im Ordner „Auto-Sicherung“. Nach zehn Kopien des einen war vom anderen
  keine mehr da. Der in B15 beschriebene Fall (Name endet selbst auf Datum und Uhrzeit) tritt dagegen nicht auf, B15 ist erledigt.
- **Lösung:** Solche Namen bekommen im Dateinamen der Kopie eine Prüfsumme („A~1a2b3c4d_…“), für alle drei Arten von Kopien. Bei
  gewöhnlichen Namen ändert sich nichts.
- **Selbst entschieden:** Kopien aus älteren Versionen bleiben auffindbar, außer daneben liegt der Termin, der wirklich so heißt;
  dann zählen sie zu ihm und fallen wie bisher nach und nach weg. Umbenannt werden sie nicht, weil nicht feststeht, wem sie gehören.
- **Checkbox „Halter weicht ab“:** kein Fehler im Programm. Der seit September als unklar markierte Test klickte neben das Kästchen;
  er ist berichtigt und zählt wieder.

## 02.01.2027: Funde aus dem Funktionstest behoben (Marco)

Ausgeliefert mit 1.0.68. Der Funktionstest auf Marcos Wunsch (ganze Suite mit PostgreSQL, Prüfungstage nach alter und neuer PO, Web mit
mehreren Richtern, Zufallstests) fand keinen Fehler bei Bewertung, Rangliste, Zeitplan und Abrechnung, aber sechs kleine. Marco: alle beheben.

- **Startfenster:** Anzeige des Speicherorts berichtigt (Fehler nur im Arbeitsstand, nicht in 1.0.67).
- **Dreikampf-Bogen:** Ein langer Grund bei Abbruch oder Disqualifikation ergab eine dritte Seite. Die Spalte GESAMT ist dann breiter, und
  reicht der Platz trotzdem nicht (sehr lange Angaben, Notizen), wird die Seite etwas verkleinert. Ohne Status sieht der Bogen aus wie bisher.
- **Lange Namen in Listen:** Ein langer Namensteil nach einem Bindestrich („Mini-Schokoladenkeks“) ragte in die Nachbarspalte. Er wird
  jetzt getrennt wie ein Wort ohne Bindestrich. Kürzere Doppelnamen brechen weiter am Bindestrich um (Marco 01.11.2026).
- **Bindestrich im Ausdruck:** Aus „Max & Anna-Lena“ konnte „AnnaLena“ werden. Ursache war reportlab, wenn eine Tabelle den Umbruch
  mehrmals berechnet; `pdf_export.Paragraph` beginnt jetzt jedes Mal beim ganzen Text. Auch mit reportlab 5.2.0 getestet.
- **Beschädigte Sicherung:** Manche Schäden kamen als technischer Fehler an, jetzt mit einer verständlichen Meldung. Fehlende oder gesperrte
  Dateien melden sich weiter als solche.
- **Veröffentlichen:** Auch zu lange Notizen und unzulässige unsichtbare Zeichen werden vorher mit Teilnehmer und Feld genannt,
  ebenso solche Mängel in den Termindaten.

**Selbst entschieden:** Eine zu volle Bogenseite wird verkleinert statt Angaben zu kürzen. Unsichtbare Zeichen entfernt das Programm nicht selbst, sondern
nennt das Feld, wie bei zu langen Angaben (Marco: nichts still ändern).

## 02.01.2027: Mitgelieferte Bausteine aktualisiert (Marco)

Ausgeliefert mit 1.0.68. Planmäßiges Nachziehen vor dem nächsten Build:

- **PostgreSQL** 16.15 → 16.16 und **Python im Web-Image** 3.14.10 → 3.14.11, beide mit dem aktuellen Basis-Image (`compose.yaml`,
  `container_verwaltung.py`, `Containerfile`). Die Hauptversion von PostgreSQL bleibt 16, bestehende Daten laufen ohne Umwandlung weiter.
- **pypdf** 7.4.2 oder neuer (bisher 6.x). Fünf Tests in `test_pdf_export.py` hingen davon ab, wie pypdf Tabellenzellen trennt; sie
  vergleichen jetzt Wörter und laufen mit beiden Versionen. Am Einlesen der Formulare war nichts zu ändern. Der Selbsttest des
  gebauten Programms hätte ein fehlendes pypdf nicht bemerkt; jetzt prüft er die erwartete Meldung.
- **Caddy** bleibt: 2.11.9 ist die neueste Version, und das neuere Image enthält genau dasselbe.
- **Geprüft:** mit echten Containern eine Web-Version mit 16.15, Konto, Termin und 30 Teilnehmern über die Container-Verwaltung auf 16.16
  aktualisiert; Termin und Ergebnisse danach gleich, Datenbank-Indizes in Ordnung.

## 02.01.2027: Build vorbereitet (Marco)

- **Geprüft:** ganze Testsuite auf dem letzten Commit mit Code (282d89d) samt Oberfläche, PostgreSQL 16.16 und pypdf 7. Containerprobe
  mit HTTPS-Proxy: Ersteinrichtung mit anschließender Anmeldung, Terminauswahl und Benutzerverwaltung; ein Termin wurde dabei nicht
  veröffentlicht (das prüfen die Tests). 34 automatisch erzeugte Screenshots neu aufgenommen und verglichen: keiner hat sich geändert.
- **Ein Test berichtigt:** Er wollte ein Zeichen in PostgreSQL speichern, das diese Datenbank gar nicht annimmt. Auf GitHub wäre er
  gescheitert und hätte das Release gesperrt. Am Programm lag es nicht.
- **Offene Punkte, Marco „Wie empfohlen“:** Die Python-Anbindung an das Netzwerkmodul von Qt und dessen Zusatzdateien werden nicht mehr mit
  eingepackt (`build.spec`), weil das Programm sie nicht nutzt. Die Qt-Bibliothek selbst kann dabei bleiben, andere Qt-Teile brauchen sie. Der Selbsttest des Linux-Builds ist ohne das Modul in Ordnung, den des
  Windows-Builds macht erst GitHub (mit dem Anaconda-Python startet das gebaute Programm auch ohne diese Änderung nicht). Die Grenzen der
  Stücklisten stehen als C55 in `OFFEN.md`, der Prüf-Agent führt `test_ci_freigabe` mit aus. Zurückgestellt bleiben die Bilder mit
  alter Schrift (C12) und Tests zu Teilbewertungen, die die Spalte nicht prüfen.
- **Release-Notizen** für die nächste Version entworfen (`RELEASE_NOTES.md`), Marco gibt sie noch frei. Versionsnummer, Handbuch-PDF und Screenshots mit der
  neuen Nummer folgen erst beim Build.

## 02.01.2027: Software-Stücklisten (SBOM) je Release (Marco)

Ausgeliefert mit 1.0.68. Marco wollte eine Liste aller Bausteine mit Versionen, dazu einen Verweis auf der Webseite und im Handbuch.

- **Am Release** hängen künftig sieben Dateien `SHS-Stueckliste-X.Y.Z-….cdx.json` (CycloneDX): Windows, macOS Apple Silicon und Intel,
  Linux sowie Web-Image, PostgreSQL und Caddy. Die Desktop-Listen beruhen auf dem, was PyInstaller wirklich einpackt
  (`tools/stueckliste.py`); ein fertiges Werkzeug erkennt in der EXE nur die EXE selbst. Die Container liest Syft 1.58.0 (feste Version
  mit Prüfsumme) samt Systempaketen. Bibliotheken, die in Python oder in Paketen wie Pillow und psycopg2 stecken, trägt das Werkzeug
  nach, denn Syft nennt sie nicht. Verrät eine Datei ihre Version nicht, steht der Baustein ohne Version in der Liste. Was Qt selbst
  einbaut, nennt PySide6 nirgends; darauf weist die Liste mit einem eigenen Eintrag hin.
- **Im Repo:** `STUECKLISTE.md`, erzeugt und per Test mit `requirements*.txt`, `Containerfile`, `compose.yaml` und den Workflows verglichen.
- **CVE-Prüfung:** `tools/pruefung/cve_abgleich.py` wertet die Stücklisten aus; der Bericht bleibt in `_unveroeffentlicht/`.
- **Lokal erprobt:** Linux-Build im Container und alle drei Images; Windows nur eingeschränkt, weil PyInstaller mit dem Anaconda-Python
  die Qt-Plugins nicht einpackt. **Erst auf GitHub prüfbar:** der echte Windows-Build, macOS, Linux auf Ubuntu 22.04 und das Anhängen ans Release.

**Selbst entschieden:** Eine fehlende Stückliste hält das Release nicht auf (wie bei Mac und Linux), eine unvollständige wird gar nicht erst geschrieben. Bei jedem Push entstehen die
Container-Listen zur Probe, damit ein Fehler vor dem Release auffällt. Die Container-Listen gelten für PCs (amd64). Das Schreibrecht für das
Release hat ein eigener Job, der keinen Code des Projekts ausführt.

## Version 1.0.68 (02.01.2027, Build auf Marcos Anforderung)

Gebündelt sind alle Abschnitte oben seit 1.0.67: Funde der QS-Prüfung und des Funktionstests, getrennte Kopien ähnlich benannter Termine,
aktualisierte Bausteine (PostgreSQL 16.16, Python 3.14.11, pypdf 7), Software-Stücklisten und die Sperre, dass ein Release nur mit grünen
Tests erscheint. Die Release-Notizen hat Marco mit der Anforderung des Builds freigegeben.

- Handbuch- und Kurzanleitungs-PDF neu erzeugt, Bilder mit der neuen Versionsnummer neu aufgenommen (3 haben sich geändert).
- Ganze Testsuite mit Oberfläche und PostgreSQL: 6.444 bestanden, 15 übersprungen, ein Zeittest unter voller Rechnerlast rot (0,44 s statt
  höchstens 0,25 s), einzeln achtmal grün. Die Grenze liegt jetzt bei 1 s (Marco), danach alle Tests der Datei wiederholt.
- Erster Build mit der Sperre und den Stücklisten. Nach dem Release nachsehen: sieben Stücklisten am Release, ihr Inhalt für Windows,
  danach `handbuch_github_assets.png` erneuern.
- Testdaten der Version 1.0.68 für die Upgrade-Tests angelegt, Quellcode-Spiegel nachgezogen und Datei für Datei verglichen.
- **Nach dem Push:** Der Job `stuecklisten` scheiterte auf GitHub an der Liste für PostgreSQL. Syft lässt unter Linux Programme weg, die zu
  einem Debian-Paket gehören; die lokale Probe lief mit Syft für Windows, das sie nennt. Ein Schalter im Workflow behebt das (nachgestellt
  mit Syft für Linux: gleiche Liste wie in der Probe). Er wirkt erst ab dem nächsten Release.
- **Release 1.0.68 (02.01.2027) vollständig:** Der Mac-Build für Apple-Chips fand bei GitHub zuerst keinen freien Rechner und lief im
  zweiten Anlauf durch. Die drei Container-Listen sind mit Marcos Ja von Hand erzeugt (gleicher Ablauf wie im Workflow, mit dem neuen
  Schalter, Web-Liste aus dem veröffentlichten Image) und ans Release gehängt. Marco hat das Web-Image `shs-web` öffentlich gestellt; der
  Abruf ohne Anmeldung ist geprüft.

## 02.01.2027: Website besser auffindbar (Marco)

Noch nicht online. Handbuch und Umstieg wurden erst per JavaScript nachgeladen, Suchmaschinen sahen zunächst fast leere Seiten.

- `tools/website_seiten.py` schreibt den Text aus `HANDBUCH.md` und `UMSTIEG.md` fest in die Seiten. Die Markdown-Dateien bleiben die einzige
  Quelle. Nach jeder Änderung daran ausführen, sonst ist `test_website_seiten` rot. `marked.min.js` ist entfallen.
- Neue Seite `pruefungsordnung-2027.html`: das Handbuch-Kapitel zur neuen PO mit drei Videos, in Sitemap und Startseite verlinkt.
- Marco: Es heißt „Spürhundsport“, andere Schreibweisen kommen nicht auf die Website.
