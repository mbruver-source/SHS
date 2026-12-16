# L3: Ursache des langsameren Ansichtswechsels (16.12.2026)

Nachtrag zum Lasttest vom 16.12.2026 (`Bericht.md`, Funde L3 und L4). Gemessen wurde nur, Programmcode wurde nicht geändert.
Geändert wurde nur das Entwickler-Werkzeug `tools/lasttest_ergebniserfassung.py` (L4, Abschnitt 6).

## Kurzfassung

- **Es gibt nicht den einen Commit.** Unter Last gemessen dauert der Ansichtswechsel mit den O10-Daten (999 Meldungen)
  in `v1.0.62` +0,26 s länger als in `9496c24` (19.10.), 1,50 statt 1,20 s je Wechsel. Gefunden sind zwei Stufen:
  - **`e69305b` „Version 1.0.53“ (01.11.2026, Erscheinungsbild „Beagle“ mit Kopfbalken, Symbolen, Karten)**:
    +0,12 s. Das ist der größte Einzelschritt, knapp die Hälfte.
  - **`9ade18d` „Version 1.0.58“ (neue Reiter Abrechnung Leistungsrichter, Checkliste, Ausdrucke/Export,
    85 Widgets mehr)**: +0,06 s. Dieser Wert ist schwächer belegt (Abschnitt 2.1).
  - Der Rest von rund +0,08 s liegt zwischen `e69305b` und `12212e9` oder zwischen `9ade18d` und `v1.0.62` und ist
    nicht eingegrenzt.
    - Einseitige Paare maßen `7a2d700` schon mit +0,18 bis +0,25 s gegenüber `9496c24`. Das spricht für den früheren
      Abschnitt, ist aber nicht ausgeglichen gemessen.
- **Belegt sind zwei Anteile, der größere ist nur zum Teil erklärt:**
  - **`QApplication.setStyleSheet` (+0,15 s, der größere Teil):**
    - Der Aufruf beim Designwechsel ist teurer geworden: +0,06 s mit 1.0.53, +0,05 s mit 1.0.58.
    - `setStyle` und `setPalette` daneben sind vernachlässigbar.
    - Ausgeschlossen sind der längere Stylesheet-Text sowie die Symbole in Tabellenzellen, auf Knöpfen und in den
      Hinweiszeilen. Die Kosten hängen am Fenster, nicht am Text.
    - Belegt ist ein Teil: Der neue Kopfbalken aus 1.0.53 kostet allein rund 14 % von `setStyleSheet`, also etwa die
      Hälfte der Stufe von 1.0.53.
    - Wofür der Rest im Inneren von Qt draufgeht, ist nicht gefunden (Hypothesen in Abschnitt 4).
  - **Teilnehmer-Reiter (+0,03 bis +0,05 s, belegt):**
    - Seit 1.0.53 löst jedes Neuladen das Signal `teilnehmer_geaendert` aus.
    - Darauf liest `_kopf_aktualisieren` alle Teilnehmer (`list_teilnehmer`) ein zweites Mal, nur um sie für den
      Kopfbalken zu zählen.
    - Das ist im heutigen Arbeitsstand noch so: `app.py` `_kopf_aktualisieren`, seit B9a mit `kopf_zaehlung`.
- **Umsetzung (Marco 16.12.2026):** Die Vorschläge 1 und 2 sind in `app.py` umgesetzt (Abschnitt 8). Der
  Ansichtswechsel wird dadurch um 35–40 % schneller, bei 500 Meldungen von 0,83 auf 0,50 s, bei 1000 von 1,11 auf
  0,78 s (Median, unter Last).
- **Vorschläge** (Abschnitt 5, inzwischen umgesetzt):
  - Teilnehmer, Auswertung und Zeitplan beim Ansichtswechsel nicht sofort neu laden, sondern erst beim nächsten
    Anzeigen des Reiters.
    - Diese drei Teile sind gut 40 % des Wechsels. Auf die Werte des Lasttest-Berichts übertragen (O10-Daten
      0,67–0,86 s) bleiben etwa 0,4–0,5 s.
  - Dem Kopfbalken die Liste mitgeben, die der Teilnehmer-Reiter ohnehin gerade geladen hat, statt sie neu zu lesen.
    Das spart etwa 3 % des Wechsels, rund 0,02–0,03 s, und jedes Neuladen der Teilnehmerliste wird ebenso schneller.
- **Ziel 0,3 s:** Auch beide Vorschläge zusammen erreichen es nicht. `setStyleSheet` und das Umfärben der
  Ergebniserfassung machen allein schon etwa die Hälfte des heutigen Wechsels aus. Das spricht dafür, C25 mit Marco
  neu zu bewerten (Abschnitt 5).

## 1. Messmethode

### Warum nicht einfach das Werkzeug abwechselnd laufen lassen

- Während der Messung liefen fünf weitere Sitzungen. Ganze Läufe des Werkzeugs schwankten um den Faktor 2.
  - Beispiel: `7a2d700` maß einmal 0,83 s und einmal 1,57 s für den Ansichtswechsel, im Abstand von einer Minute.
- Damit ließ sich ein Unterschied von 0,1–0,2 s zwischen zwei Ständen nicht trennen. Die erste Bisektionsrunde mit
  dem reparierten Werkzeug (`9496c24`, `v1.0.62`, `7a2d700`, je 2 Läufe zu 3 Wiederholungen) blieb ohne Ergebnis.

### Gepaarte Messung mit Ausgleich der Reihenfolge

- **Stände:** Jeder Stand liegt als `git worktree add --detach` im Scratchpad, nie im Hauptordner. Gemessen wurde mit
  den O10-Daten (999 Teilnehmer, alle 12 Angebote, die Hälfte mit Ergebnis, jeder 97. disqualifiziert), offscreen,
  Fenster 1600 × 900, Reiter Ergebniserfassung.
  - Gewechselt wurde zwischen dem hellen Design des Stands („hell“, ab 1.0.63 „schiefer“) und „dunkel“.
  - Der offscreen-Bildschirm misst 800 × 800. Die Fenster sind breiter als ihre Mindestbreite (2258 px bis 1.0.56,
    1676 px ab `12212e9`). `_an_bildschirm_anpassen` ändert deshalb nichts und kostet unter 0,1 ms.
- **Paare:** Zwei Prozesse halten je einen Stand mit offenem Fenster und wechseln abwechselnd einmal die Ansicht,
  20 bis 24 Paare je Lauf.
  - Beide Prozesse laufen auf demselben logischen Leistungskern, aber nie gleichzeitig.
  - Je Wechsel werden die Teile über Hüllfunktionen gemessen: `_darstellung_anwenden` mit `setStyle`, `setPalette`
    und `setStyleSheet`, die drei Reiter `aktualisieren` und `ergebnis_tab.farben_auffrischen`.
- **Reihenfolge:** Eine Nullprobe (`9496c24` gegen sich selbst) zeigte, dass der zweite Prozess systematisch
  +0,04–0,06 s langsamer misst.
  - Deshalb wurde jedes Paar in beiden Reihenfolgen gemessen. Die Differenz ist (d(x,y) − d(y,x)) / 2, damit hebt
    sich die Verzerrung heraus.
- **Unabhängig vom Takt:**
  - Anteil von `setStyleSheet` am Wechsel im cProfile. Das ist C-Zeit, also ohne Aufblähung durch den Profiler.
  - Zählung der Widgets, der Stylesheet-Länge und der Qt-Ereignisse, die während eines Wechsels zugestellt werden.
- Die Skripte liegen nur im Scratchpad, nicht im Repo: `ansicht.py`, `paar.py`, `beide.py`, `zaehlen.py`.
  - `ansicht.py` hat die Modi `--server`, `--profil`, `--qss-test`, `--icon-test`, `--ereignisse` und
    `--tabellen-test`.

## 2. Messwerte

### 2.1 Gepaart, Reihenfolge ausgeglichen (Median, Sekunden je Wechsel)

| Paar | Gesamt x → y | Differenz gesamt | davon `_darstellung_anwenden` | davon Teilnehmer neu laden | davon Auswertung | davon Ergebniserfassung umfärben |
|---|---|---|---|---|---|---|
| `9496c24` → `v1.0.62` | 1,20 → 1,50 | **+0,26** | +0,15 (0,22 → 0,38) | +0,055 | +0,022 | +0,016 |
| `0f98bb7` → `e69305b` (1.0.53) | 1,11 → 1,22 | **+0,12** | +0,06 (0,20 → 0,26) | +0,034 | +0,005 | +0,009 |
| `12212e9` → `9ade18d` (1.0.58) | 1,19 → 1,23 | **+0,06** | +0,05 (0,27 → 0,32) | < 0,004 | < 0,004 | −0,013 |

- Die absoluten Werte (1,1–1,5 s) liegen höher als im Lasttest-Bericht. Grund sind die Kernbindung und die Last
  durch die anderen Sitzungen. Aussagekräftig sind nur die Differenzen.
- **Genauigkeit:**
  - Die Verzerrung durch die Reihenfolge war nicht fest: +0,034, +0,037 und −0,033 s. Es ist also eher Drift
    zwischen den Läufen.
  - Die ausgeglichene Nullprobe (`e69305b` gegen sich selbst, im ruhigeren Fenster am Ende) ergab −0,008 s. Unter der
    Last der ersten Läufe ist eher mit ±0,04 s je Wert zu rechnen. Jeder Wert beruht auf einem Lauf je Reihenfolge.
  - Der Wert +0,06 s für `9ade18d` ist deshalb schwach belegt, der Wert +0,12 s für `e69305b` gut belegt.
    `e69305b` stützen zusätzlich die Profile (2.3) und die Ereigniszählung (3.1).

### 2.2 Zeitlich gestaffelt: Widgets und Stylesheet (deterministisch)

Der Index zählt die Commits mit Desktop- oder Datencode von `9496c24` bis `v1.0.62`.

| Index | Commit | Widgets | Länge `app.styleSheet()` nach dem Messlauf | Widgets mit eigenem Stylesheet |
|---|---|---|---|---|
| 0 | `9496c24` | 285 | 4 380 | 6 |
| 16 | `0f98bb7` | 285 | 4 380 | 6 |
| 17 | `e69305b` (1.0.53) | 297 | 7 847 | 6 |
| 21 | `fa073a0` | 298 | 7 847 | 6 |
| 32 | `56c14c0` | 299 | 7 847 | 6 |
| 42 | `7a2d700` | 309 | 7 847 | 6 |
| 54 | `6b5a004` (1.0.56) | 309 | 7 847 | 6 |
| 56 | `12212e9` | 309 | 7 847 | 6 |
| 57 | `9ade18d` (1.0.58) | 394 | 7 847 | 13 |
| 58 | `59311f4` (1.0.59) | 420 | 7 869 | 13 |
| 62 | `022cc3c` (1.0.60) | 450 | 7 869 | 13 |
| 72, 83 | `3286435` (1.0.61), `45a64c4` | 453 | 8 311 | 13 |

- Die Stylesheets des hellen Designs sind in `9496c24` 4 558 und in `v1.0.62` 8 646 Zeichen lang, die des dunklen
  5 302 bzw. 9 390 Zeichen.

### 2.3 cProfile: Anteil von `setStyleSheet` am Wechsel (4 Wechsel, C-Zeit)

| Stand | `setStyleSheet` | Anteil am Wechsel | Verhältnis zu `resizeColumnsToContents` |
|---|---|---|---|
| `9496c24` | 1,14 s | 16 % | 1,33 |
| `0f98bb7` | 1,36 s | 12 % | 1,12 |
| `e69305b` (1.0.53) | 2,10 s | 22 % | 2,68 |
| `12212e9` | 1,54 s | 21 % | 2,31 |
| `9ade18d` (1.0.58) | 0,96 s | 20 % | 2,28 |
| `v1.0.62` | 1,36 s | 21 % | 2,32 |

- Die Gesamtzeiten der Profile schwanken mit der Last (4,7–11,4 s für dieselben 4 Wechsel). Jedes Profil ist nur
  eine Stichprobe, und `resizeColumnsToContents` ist über die Commits kein fester Maßstab.
- Die Tabelle stützt die Zunahme von `setStyleSheet` ab 1.0.53. Für eine Aufteilung auf die Commits taugt sie nicht,
  dafür gelten die gepaarten Werte in 2.1.
- Belegt ist hier auch: Die kumulierte Zeit von `_darstellung_anwenden` ist fast gleich der Eigenzeit von
  `setStyleSheet` (1,364 / 1,355 s und 2,134 / 2,102 s). `setStyle`, `setPalette` und `setColorScheme` fallen also
  nicht ins Gewicht.

## 3. Belege zur Ursache

### 3.1 `setStyleSheet`: nicht der Text, nicht die Symbole

- **Austauschversuch (2 × 2):** Im selben Fenster wurden abwechselnd das Stylesheet von `9496c24` und das von
  `v1.0.62` gesetzt (nur `setStyleSheet`, je 24 Messungen).
  - Fenster `9496c24`: alt 0,278 / neu 0,264 s, im zweiten Lauf 0,224 / 0,224 s.
  - Fenster `v1.0.62`: alt 0,324 / neu 0,316 s, im zweiten Lauf 0,474 / 0,496 s.
  - Der fast doppelt so lange Text (4,6 → 8,6 KB, mit Bild-URLs für die Pfeile) kostet also nichts Messbares. Die
    Kosten hängen am Fenster.
- **Symbole in Tabellenzellen:** Seit 1.0.53 tragen 1 504 Zellen ein Symbol (bezahlt, vollständig, Status).
  Abwechselnd mit und ohne diese Symbole gemessen: `e69305b` 0,337 / 0,308 s, `v1.0.62` 0,553 / 0,580 s. Das ist
  kein Unterschied, der über die Streuung hinausgeht.
- **Symbole auf Knöpfen:** Es sind nur 6 Knöpfe mit Symbol. Mit und ohne Symbol: 0,145 / 0,145 s und
  0,196 / 0,196 s.
- **Polieren je Widget nachgestellt:** Für jedes Widget einzeln `unpolish`, `polish` und `StyleChange` aufzurufen,
  kostet zusammen nur 0,02–0,04 s, in beiden Ständen. Das ist eine Nachstellung, nicht der Weg, den Qt selbst geht.
- **Ereignisse (deterministisch):** Ein Wechsel hell → dunkel → hell nur per `setStyleSheet` stellt zu:
  - in `0f98bb7` 14 116 Ereignisse, in `e69305b` 16 651 (+18 %),
  - davon `PaletteChange` 7 556 → 8 928, `StyleChange` 3 826 → 4 520, `FontChange` 1 468 → 1 860 (fast alle an
    `QLabel`).
- **Entfernungsversuch in 1.0.53:** Gepaart in beiden Reihenfolgen, `e69305b` normal gegen `e69305b` mit einem nach
  dem Aufbau entfernten Teil, je 2 × 20 Paare.
  - Nullprobe `e69305b` gegen sich selbst: Differenz gesamt −0,008 s, `_darstellung_anwenden` +0,004 s. Nach dem
    Ausgleich ist die Messung also auf rund ±0,01 s genau, im ruhigeren Zeitfenster am Ende.
  - Ohne Kopfbalken: `_darstellung_anwenden` −0,022 s (0,160 → 0,136 s, das sind −14 %), gesamt −0,012 s.
  - Ohne die drei Hinweiszeilen (`QLabel#kurzHinweis`): −0,004 s, also nichts.
  - Der Kopfbalken erklärt damit etwa die Hälfte der Stufe von 1.0.53 bei `setStyleSheet`. Das ist relativ
    gerechnet: +30 % in 1.0.53, −14 % ohne Kopfbalken.

### 3.2 Teilnehmer-Reiter: doppeltes Einlesen für den Kopfbalken (belegt)

- Im Profil von `e69305b` ruft `TeilnehmerTab.aktualisieren` über das Signal `teilnehmer_geaendert`
  `HauptFenster._kopf_aktualisieren` auf (`app.py`, Stand 1.0.53 Zeile 3152, in 1.0.62 Zeile 722).
  - Dort steht `len(list_teilnehmer(self.conn, nur_teilnehmende=True))`.
  - `list_teilnehmer` läuft deshalb 6-mal statt 5-mal je Wechsel (24 statt 20 Aufrufe bei 4 Wechseln).
  - `_kopf_aktualisieren` kostet im Profil 0,052 s je Wechsel, ohne Profiler entsprechend weniger. Das passt zur
    gemessenen Differenz von +0,03 s.
- Beim Ansichtswechsel ändern sich die Teilnehmer gar nicht, und der Teilnehmer-Reiter hat die Liste gerade erst
  gelesen.
- Im heutigen Arbeitsstand ist das noch so (`app.py`, `_kopf_aktualisieren` mit
  `kopf_zaehlung(list_teilnehmer(...))`).

## 4. Hypothesen (nicht belegt)

- **Mechanismus:** Was `setStyleSheet` im Fenster ab 1.0.53 über den Kopfbalken hinaus teurer macht, liegt im
  C-Teil von Qt und ist mit Python-Profilen nicht zu sehen.
  - Die Nachstellung je Widget ist billig, deshalb wird vermutet: Die Zeit entsteht in der Weitergabe von Palette,
    Schrift und Größen über die ganze Anwendung.
  - Dafür sprechen gut 13 `PaletteChange` je Widget, die auf eine Weitergabe über die Schachtelungstiefe deuten,
    sowie die zusätzlichen `FontChange` an Labels (+392). Neue Widgets in tiefen Ebenen, etwa die Labels im
    Kopfbalken und die Karten (`QGroupBox`), kosten danach überproportional.
- **Was nicht passt:** In 1.0.53 kamen nur 12 Widgets dazu (+0,06 s), in 1.0.58 dagegen 85 (+0,05 s). Die Kosten
  wachsen also nicht einfach mit der Zahl der Widgets. Welche Art Widget teuer ist, ist nur für den Kopfbalken belegt.
- **Tabellen:** Ein Versuch, die Kosten über das Leeren einzelner Tabellen zuzuordnen (`--tabellen-test`), war unter
  der Last nicht auswertbar. Die Werte stiegen teils nach dem Leeren.
- **Rest:** Die rund +0,08 s liegen zwischen `e69305b` und `12212e9` oder zwischen `9ade18d` und `v1.0.62` und sind
  nicht eingegrenzt.
  - Einseitig gemessene Paare deuten auf den früheren Abschnitt: `7a2d700` +0,18 bis +0,25 s, `56c14c0` +0,08 s,
    `fa073a0` +0,05 s gegenüber `9496c24`. Ohne Ausgleich liegt dabei eine Verzerrung von +0,04 s darin.
  - Ein Kandidat dafür ist der Neuaufbau der Ergebniserfassung, der in B1 bis B13 mehrfach geändert wurde. Das ist
    nicht gemessen.

## 5. Vorschläge (Wirkung geschätzt aus den gemessenen Teilen; 1 und 2 umgesetzt, siehe Abschnitt 8)

Die gepaarten Läufe liefen unter Last (1,2–1,5 s je Wechsel statt 0,67–0,86 s im Lasttest-Bericht). Die Wirkung ist
deshalb als Anteil angegeben und auf die Werte des Berichts übertragen. Anteile je Wechsel in `v1.0.62`, gepaart:

| Teil | Zeit unter Last | Anteil |
|---|---|---|
| `_darstellung_anwenden` (praktisch nur `setStyleSheet`) | 0,38 s | 25 % |
| Teilnehmer neu laden | 0,37 s | 25 % |
| Ergebniserfassung umfärben | 0,35 s | 23 % |
| Auswertung neu laden | 0,22 s | 15 % |
| Zeitplan neu laden | 0,04 s | 2–3 % |
| Ereignisse danach und Rest | ≈ 0,1 s | ≈ 7 % |

Stand vor der Umsetzung, nur gelesen: `_farben_auffrischen` lud weiterhin Teilnehmer, Auswertung und
Zeitplan sofort neu (`app.py`). `TeilnehmerTab.aktualisieren` sendet weiterhin `teilnehmer_geaendert`
(`desktop_teilnehmer.py`). `_kopf_aktualisieren` liest weiterhin `list_teilnehmer` und zählt seit B9a (laufende
Änderung einer anderen Sitzung, nicht committet) mit `kopf_zaehlung` Starts, Hunde und Hundeführer.

1. **Verborgene Reiter erst beim Anzeigen neu laden.**
   - Teilnehmer, Auswertung und Zeitplan werden in `_farben_auffrischen` sofort neu geladen, auch wenn sie nicht
     sichtbar sind. Stattdessen könnten sie als „veraltet“ markiert und beim nächsten Reiterwechsel geladen werden.
     So etwas gibt es für die Ergebniserfassung schon (Neuaufbau beim Reiterwechsel).
   - Wirkung bei einem Wechsel auf der Ergebniserfassung: rund 40 % weniger. Auf die O10-Werte des Berichts
     übertragen (0,67–0,86 s) bleiben etwa 0,4–0,5 s.
   - Der spätere Reiterwechsel trägt die Kosten dann einmal, wie heute schon beim Neuaufbau. Für den gerade
     sichtbaren Reiter bleibt es beim Neuladen oder Umfärben.
2. **Kopfbalken ohne zweites Einlesen.**
   - Heute zählt `kopf_zaehlung` Starts, Hunde und Hundeführer, deshalb reicht eine einfache `COUNT`-Abfrage nicht
     mehr.
   - Stattdessen könnte der Teilnehmer-Reiter die gerade geladene Liste mitgeben, zum Beispiel als Argument des
     Signals oder als Attribut. `_kopf_aktualisieren` liest dann nur noch, wenn keine Liste vorliegt.
   - Wirkung: etwa 3 % des Wechsels (gemessen +0,03 s unter Last), übertragen rund 0,02–0,03 s. Ebenso schneller
     wird jedes Neuladen der Teilnehmerliste, also auch Anlegen, Löschen oder Ändern einer Meldung.
   - Ob `kopf_zaehlung` mit der Hunde-Erkennung selbst spürbar kostet (vgl. L1), ist nicht gemessen.
3. **Grenze offen benennen.**
   - `setStyleSheet` und das Umfärben der Ergebniserfassung, zusammen etwa die Hälfte des Wechsels, bleiben auch mit
     1 und 2. Das Ziel 0,3 s ist bei 1000 Meldungen auf diesem Rechner damit nicht erreichbar.
   - Weniger `setStyleSheet`-Kosten brächte allenfalls ein schlankerer Kopfbalken. Er kostet etwa 14 % von
     `setStyleSheet` und damit 3–4 % des Wechsels. Das ist gering, und das Erscheinungsbild ist von Marco gewollt.
   - Der Ansichtswechsel ist eine seltene Aktion mit Wartecursor. Vorschlag: C25 mit Marco auf einen neuen Wert
     festlegen, gemessen nach Vorschlag 1 mit einer Referenz im selben Zeitfenster.

## 6. L4: Werkzeug `tools/lasttest_ergebniserfassung.py` repariert

- **Einstellungen:** `QSettings(org, app)` wird wie in `conftest.py` auf eine Ini-Datei in einem Temp-Ordner
  umgelenkt, vor dem Import der Programm-Module (`_einstellungen_umlenken`).
  - Nach dem Import prüft das Werkzeug, dass `desktop_darstellung` die umgelenkte Klasse benutzt, sonst bricht es ab.
  - Der Temp-Ordner mit Termindatei und Einstellungen wird in `finally` gelöscht, also auch nach einem Abbruch.
- **Startnummern:** Vergeben werden nur 1 bis `HOECHSTE_STARTNUMMER` (999). Weitere Teilnehmer bleiben ohne Nummer.
  Die Vorgabe von 1000 Teilnehmern läuft durch.
- **Ältere Stände:** Mit `--repo` wird das helle Design des Stands gewählt („schiefer“ ab 1.0.63, davor „hell“).
- **Docstring:** Er empfiehlt, immer einen Referenzstand im selben Zeitfenster abwechselnd mitzumessen.
- **Nachweis Registry:**
  - `reg export HKCU\Software\SHS-Pruefungsprogramm` wurde vor allen Läufen, nach dem ersten Lauf mit 1000
    Teilnehmern (3 Läufe) und am Ende nach allen Messungen (auch gegen alte Stände) exportiert. Alle drei Exporte
    sind byte-gleich, und unter `HKCU\Software` kam kein Schlüssel hinzu.
  - Positivkontrolle: Nach der Umlenkung schrieb `QSettings("SHS-Pruefungsprogramm", "Desktop").setValue("l4_probe",
    …)` in `%TEMP%\shs_l4_kontrolle_*\einstellungen\SHS-Pruefungsprogramm\Desktop.ini`. In der Registry fand
    `reg query … /v l4_probe` nichts, der Export blieb byte-gleich.
- **Läufe:**
  - Vorgabe (1000 Teilnehmer, 3 Läufe): Exit 0.
  - 1000 Teilnehmer, 1 Lauf, nach der Änderung mit `finally`: Exit 0.
  - `--repo` auf `9496c24` mit 999 Teilnehmern: Exit 0.
  - Danach blieb kein neuer `shs_lasttest_*`-Ordner zurück. Der eine vorhandene (10:48) stammt vom ursprünglichen
    Abbruch.
- **Verifikation:** Der Agent `verifikation` fand nichts, was geändert werden muss. Er prüfte den Stand vor den
  beiden Ergänzungen. Danach liefen nur die eigenen Tests (Läufe oben).
  - Seine Kann-Punkte `try/finally` und die Prüfung nach dem Import sind umgesetzt.
  - Offen bleibt sein dritter Kann-Punkt: Stände vor 1.0.31 ohne `_DESIGNS` würden still „schiefer“ nehmen. Das ist
    praktisch ohne Bedeutung.

## 7. Hinweise zum Ablauf

- Alle Worktrees lagen unter dem Scratchpad (`…\scratchpad\wt\<commit>`) und sind am Ende mit `git worktree remove`
  entfernt.
- Durch einen relativen Pfad in einer Schleife entstanden kurzzeitig zwei Worktrees im Hauptordner unter `wt/`
  (`7b46b4e`, `cba451d`). Sie wurden nach wenigen Minuten mit `git worktree remove` entfernt, der Ordner `wt/` ist
  gelöscht. Im Hauptordner wurde nichts ausgecheckt, gestasht oder zurückgesetzt.
- Bis zur Ursachensuche blieb der Programmcode unverändert. Die Umsetzung steht in Abschnitt 8. Es gibt keinen Commit.
- Nachtrag Hauptsitzung: Eintrag in `Fortschritt.md` („16.12.2026: UX- und Lasttest der neuen PO“), C25 in
  `OFFEN.md` und `entscheidungen/K01-bekannte-kleinigkeiten.md` sind nachgezogen.

## 8. Umsetzung der Vorschläge 1 und 2 (Marco 16.12.2026)

Geändert sind nur `app.py` und Tests. Die Reiter-Dateien (`desktop_teilnehmer.py`, `desktop_auswertung.py`,
`desktop_zeitplan.py`, `desktop_ergebnis*.py`) sind unverändert, sie waren dafür auch nicht nötig.

### 8.1 Was sich geändert hat

- **Vorschlag 1: verborgene Reiter laden erst beim Anzeigen.**
  - `_farben_auffrischen` lädt von Teilnehmer, Auswertung und Zeitplan nur den gerade sichtbaren Reiter sofort.
    Die anderen kommen in `_veraltete_reiter`.
  - Beim Anzeigen lädt `_tab_gewechselt` den Reiter ohnehin, das tat es schon vorher. Den Merker löscht es dabei.
  - Für ein Anzeigen ohne `currentChanged` gibt es `_ReiterAnzeigeWaechter`. Das betrifft die Demo, die Reiter mit
    blockierten Signalen umschaltet.
    - Der Wächter ist ein Ereignisfilter auf `Show` und lädt erst in der Ereignisschleife nach.
    - Er hält das Fenster nur über eine schwache Referenz, damit geschlossene Fenster frei werden.
    - Während der Rückfrage zu ungespeicherten Ergebnissen lädt er nicht. Danach lädt der Reiterwechsel selbst,
      bei „Abbrechen“ bleibt der Reiter verborgen und veraltet.
  - Ein Terminwechsel leert den Merker.
  - Der Merker fällt erst nach erfolgreichem Laden weg.
  - Nach „Ergebnisse aus Web holen“ gilt die frisch geladene Auswertung nicht mehr als veraltet.
- **Vorschlag 2: Kopfbalken ohne zweites Einlesen.**
  - Lädt das Fenster den Reiter Teilnehmer selbst (Ansichtswechsel, Reiterwechsel), unterdrückt es das
    Einlesen über `teilnehmer_geaendert`.
  - Danach füllt es den Kopfbalken aus der gerade geladenen Liste des Reiters (`_teilnehmer_je_zeile` ohne
    „keine Teilnahme“). Das ergibt dasselbe wie `list_teilnehmer(nur_teilnehmende=True)`: gleiche Reihenfolge, gleicher
    Filter, Zählung mit `kopf_zaehlung`.
  - Ein Reiterwechsel zu Teilnehmer liest jetzt einmal statt dreimal: vorher Kopfbalken, Signal und Reiter.
  - Lädt der Reiter selbst neu (Anlegen, Löschen …), zählt der Kopfbalken wie bisher aus der Datenbank.
  - Hinweis: `_teilnehmer_je_zeile` ist ein internes Attribut des Reiters. Fehlt es, wird aus der Datenbank gelesen.
- **Kleine Punkte:**
  - A8: `StartDialog._neuer_termin` übergibt `vorlagen=self._termine`.
  - Das stille Mitspeichern nach freigegebenem Sitzungsende speichert mit `alle_speichern(dq_meldung=False)`.

### 8.2 Tests

- **Neu: `test_gui_reiter_nachladen.py` mit 16 Tests (13 Testfunktionen, teils parametrisiert).**
  - Verborgene Reiter laden nicht sofort. Beim Anzeigen zeigen sie den aktuellen Stand, einschließlich einer
    inzwischen angelegten Meldung, und laden genau einmal.
  - Der sichtbare Reiter lädt sofort.
  - Beim Umschalten mit blockierten Signalen lädt der Wächter nach.
  - Ein Terminwechsel leert den Merker, auch mit einem schon eingereihten Rückruf.
  - Mit Rückfrage (speichern, verwerfen, abbrechen) wird nicht doppelt geladen.
  - Nach dem Web-Import wird nicht doppelt geladen.
  - Scheitert das Laden, bleibt der Merker stehen.
  - Kopfbalken: ein Einlesen beim Ansichtswechsel und beim Reiterwechsel, gleiche Zahlen wie `kopf_zaehlung` mit
    „keine Teilnahme“ und zwei Hunden eines Hundeführers.
  - A8 und `dq_meldung=False`.
- **Angepasste Attrappen:** In `test_gui_termin.py` nehmen zwei Ersatzfunktionen für `alle_speichern` die neuen
  Schlüsselwörter an. Eine davon prüft `dq_meldung=False`. In `gui_hilfen._vorbelegung_aufzeichnen` ist `vorlagen`
  dazugekommen.
- **Gegenproben:**
  - Am Stand vor der Änderung scheitern 10 der ersten 11 neuen Tests. Der übrige prüft, dass ohne ungespeicherte
    Eingaben nichts gespeichert wird.
  - Mutationsprobe: Mit dem Rückruf ohne Rückfrage-Sperre scheitern alle 3 Rückfrage-Fälle.
- **Läufe:**
  - Alle GUI-Tests (`test_gui_*.py`, `test_theme.py`) vor den letzten Ergänzungen: 931 bestanden, die Fehlschläge
    sind unten eingeordnet.
  - Nach den Ergänzungen: `test_gui_reiter_nachladen.py`, `test_gui_termin.py`, `test_gui_demo.py` und der
    Beagle-Speichertest mit 249 bestanden.
- **Nicht durch diese Änderung:**
  - `test_gui_ergebnis.py::test_ergebnis_dq_spalte_zeigt_den_grund_ganz` scheitert im Arbeitsstand. Mit dem neuen
    `app.py` auf dem Stand der Reiter-Dateien vor der laufenden Ergebniserfassungs-Sitzung besteht er. Die Ursache
    liegt also in deren laufender Änderung. (Nachtrag: dort behoben, die Abbruch-Zelle lässt bei wenig Platz
    „(Teilbewertung)“ weg; die gesamte Test-Suite ist grün.)
  - Der Verifikations-Agent fand außerdem `test_hilfe_nennt_gruende_wie_die_auswahllisten` (allein grün, liest nur
    `desktop_hilfe`/`shs_core`) und `test_db_fassade` (fehlende Namen aus `db_ergebnisse`). Beide gehören zu
    anderen Sitzungen.
- **Verifikation:** Der Agent `verifikation` fand einen Muss-Punkt. Der Wächter hielt das Fenster in einem
  Referenzzyklus am Leben, das ist mit der schwachen Referenz behoben. Von den Kann-Punkten sind umgesetzt: doppeltes
  Laden bei Rückfrage und Web-Import, der Merker nach einem Fehler, die Testlücke beim Terminwechsel.
- **Bewusst offen:**
  - Die Demo (`desktop_demo.py`, Umschalten mit blockierten Signalen und danach `aktualisieren()`) lädt den Reiter
    in diesem Fall zweimal: einmal selbst, einmal über den Wächter. Das Ergebnis stimmt. Abhilfe läge in
    `desktop_demo.py` (dort `_reiter_neu_laden` des Fensters nutzen oder nicht selbst laden), das gehört nicht zu
    dieser Sitzung.
  - Bei verborgenem Reiter Teilnehmer frischt ein Ansichtswechsel die Zahlen im Kopfbalken nicht mehr nebenbei auf.
    Sie ändern sich dabei nicht, die Farben kommen aus dem Stylesheet und `kopf.farben_aktualisieren`.

### 8.3 Messung vorher/nachher

- **Werkzeug:** das reparierte Werkzeug mit `--repo` und 3 Läufen je Aufruf.
- **Stände:**
  - „Vorher“ ist eine Kopie des Arbeitsstands kurz vor der Änderung.
  - „Nachher“ ist dieselbe Kopie mit dem neuen `app.py`. Gemessen wurde der Stand vor den letzten
    Kann-Ergänzungen, die die Laufzeit nicht berühren.
  - Damit unterscheiden sich die Stände nur in `app.py`, die Änderungen der anderen Sitzungen sind herausgerechnet.
- **Ablauf:** Je Größe abwechselnd vorher und nachher, 3 Runden (16:04–16:08). Angegeben ist der Median der 3
  Runden, in Klammern die Werte der Runden. Die Rechner-Last durch die anderen Sitzungen war hoch.

| Messung | 500 vorher | 500 nachher | 1000 vorher | 1000 nachher |
|---|---|---|---|---|
| Ansichtswechsel (auf der Ergebniserfassung) | **0,83** (0,81 / 1,06 / 0,83) | **0,50** (0,50 / 0,64 / 0,42) | **1,11** (1,11 / 1,48 / 0,85) | **0,78** (0,78 / 0,88 / 0,56) |
| Reiterwechsel mit Neuaufbau | 0,53 (0,46 / 0,54 / 0,53) | 0,46 (0,46 / 0,55 / 0,44) | 0,88 (0,88 / 1,23 / 0,68) | 1,17 (1,18 / 1,17 / 0,75) |
| Sortieren | 0,44 (0,39 / 0,49 / 0,44) | 0,38 (0,38 / 0,54 / 0,35) | 0,76 (0,76 / 0,88 / 0,55) | 0,97 (1,03 / 0,97 / 0,67) |

- **Ansichtswechsel:** In jeder Runde schneller.
  - Das Verhältnis nachher zu vorher je Runde beträgt 0,62 / 0,60 / 0,51 bei 500 und 0,70 / 0,59 / 0,66 bei 1000.
  - Das sind −35 bis −40 %, wie in Abschnitt 5 geschätzt.
  - Das Ziel 0,3 s wird damit nicht erreicht.
- **Neuaufbau und Sortieren:** Diese Wege berührt die Änderung nicht. Bei 500 liegt nachher leicht darunter, bei 1000
  leicht darüber. Gemessen wurde nachher immer direkt nach vorher. Das ist Streuung bzw. Reihenfolge unter Last,
  keine Wirkung der Änderung.
- **Nicht im Werkzeug gemessen:** Der spätere erste Wechsel auf einen veralteten Reiter kostet so viel wie bisher
  jeder Wechsel dorthin, denn `_tab_gewechselt` lud den Reiter schon vorher bei jedem Anzeigen. Zusätzliche Kosten
  entstehen dort also nicht, beim Reiter Teilnehmer sind es sogar zwei Einlesungen weniger.
