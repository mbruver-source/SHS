# Fortschritt: SHS-Prüfungsprogramm-Ablösung

**Laufende Historie (ab 01.2027).** Ältere Monate stehen unverändert in `historie/` (Übersicht: `historie/README.md`). Zum Nachlesen eines früheren Beschlusses dort suchen (`git grep -i "Stichwort" -- historie`); den aktuellen Stand liefern `OFFEN.md`, `Architektur.md` und `entscheidungen/`.

## 01.01.2027: Dezember 2026 nach `historie/2026-12.md` verschoben

Der Monat Dezember 2026 steht unverändert in `historie/2026-12.md`; Verweise der Form „Fortschritt.md „Titel““ in `OFFEN.md` und `entscheidungen/` zeigen jetzt dorthin.

## 02.01.2027: Funde der monatlichen QS-Prüfung behoben

Die monatliche Prüfung lief gegen 1.0.67 und meldete keine hohen, 10 mittlere und 9 geringe Funde. Marco hat alle zur Umsetzung
freigegeben. Umgesetzt auf dem Zweig `qs-2027-01`, nur lokal committet, kein Build.

**Fehler**

- **Sicherheitskorrektur** (Details folgen nach dem Release).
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

Noch nicht ausgeliefert. Auf Marcos Frage nach weiteren Fehlfunktionen nachgestellt und auf sein Ja behoben.

- **Fehler:** Termine, deren Namen sich nur in Zeichen unterscheiden, die im Namen der automatischen Kopie ersetzt werden oder am
  Ende wegfallen („A“ und „A-“), teilten sich die Plätze im Ordner „Auto-Sicherung“. Nach zehn Kopien des einen war vom anderen
  keine mehr da. Der in B15 beschriebene Fall (Name endet selbst auf Datum und Uhrzeit) tritt dagegen nicht auf, B15 ist erledigt.
- **Lösung:** Solche Namen bekommen im Dateinamen der Kopie eine Prüfsumme („A~1a2b3c4d_…“), für alle drei Arten von Kopien. Bei
  gewöhnlichen Namen ändert sich nichts.
- **Selbst entschieden:** Kopien aus älteren Versionen bleiben auffindbar, außer daneben liegt der Termin, der wirklich so heißt;
  dann zählen sie zu ihm und fallen wie bisher nach und nach weg. Umbenannt werden sie nicht, weil nicht feststeht, wem sie gehören.
- **Checkbox „Halter weicht ab“:** kein Fehler im Programm. Der seit September als unklar markierte Test klickte neben das Kästchen;
  er ist berichtigt und zählt wieder.
