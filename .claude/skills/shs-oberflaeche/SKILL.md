---
name: shs-oberflaeche
description: Gestaltungs- und Qt-Regeln für die neue Desktop-Oberfläche des SHS-Prüfungsprogramms (Seitenleiste, Überblick, „Schiefer und Signal“) in PySide6. Verwenden, wenn eine Ansicht, ein Fenster oder ein Stylesheet der Desktopversion neu gebaut oder umgestaltet wird. Geht dem Skill frontend-design vor.
---

# Oberfläche in PySide6

Vorlage für Aussehen und Ablauf ist `berichte/Design-Entwurf-2026-12/` (`ERGEBNIS.md` mit den Entscheidungen,
`entwurf/index.html` zum Anklicken; der Ordner liegt nur lokal bei Marco, nicht im Repo). Für Prüfregeln, Meldungen und Rückgängig gilt das **heutige Programm**, nicht der
Entwurf. Vor einer Umsetzung `shs-grill`; Umfang und Reihenfolge entscheidet Marco.

Kennzeichnung: **[erprobt]** = lief in `ueberblick_probe.py` oder `ergebnisse_probe.py` (`qt-probe/` in diesem Ordner),
**[offen]** = nur im HTML-Entwurf, in Qt noch auszuprobieren.

## Fest entschieden

- Stil „Schiefer und Signal“, Atkinson Hyperlegible Next, Beagle. Gelb nur für „fehlt“ und „ungespeichert“.
- Seitenleiste statt Reiter, in der Reihenfolge Vorbereiten, Prüfungstag, Abschluss. Start ist der Überblick.
- Ein Hauptknopf (dunkel) je Ansicht. Punkte und Uhrzeiten nie still ändern.
- Eine Ebene Rückgängig je Ansicht. Disqualifiziert und Abbruch in zwei Spalten.
- Der Zeitplan ist eine Orientierung vorab: am Prüfungstag nicht zum Umplanen drängen.
- Checkliste hakt nichts selbst ab, sie weist nur auf Erstelltes hin.

## Farben und Schrift

- Farben nur aus `desktop_darstellung.py` (`_DESIGNS`, `_design_palette`, `_erzeuge_qss`), nie fest in einem Fenster.
- **[erprobt]** `ungespeichert_bg` ist im dunklen Design eine Flächenfarbe und als schmaler Rand zu schwach. Für den Rand
  einer Kachel braucht es dort einen eigenen Schlüssel (die Probe nimmt `warnung`).
- **[erprobt]** Bei hohem Kontrast ist `TRENNER` so dunkel wie `RAND`: Fortschrittsbalken dort hell mit Rahmen.
- **[erprobt]** Der Entwurf rechnet mit 11 pt Grundschrift, das Programm nimmt die Systemgröße (meist 9 pt). Marco
  23.12.2026: 11 pt im ganzen Programm, aber erst zusammen mit der neuen Oberfläche.
- **[erprobt]** Die Programmschrift hat kein „✓“. Zeichen als Symbol (SVG) zeichnen, nicht als Text.

## Vom HTML-Entwurf nach Qt

| Entwurf | Qt |
|---|---|
| Schatten (`box-shadow`) | geht im Stylesheet nicht; Rahmen in `TRENNER` genügt [erprobt] |
| `:focus-visible` | gibt es nicht; `setFocusPolicy(Qt.TabFocus)` für Menüknöpfe, dann zeigt nur die Tastatur den Rahmen [erprobt] |
| Fokusrahmen | `outline: none` und für **jede** Art von Element ein eigener `:focus`-Rahmen; auf dem dunklen Hauptknopf Gelb, sonst ist er unsichtbar. Rollbereiche auf `Qt.NoFocus`, sonst ein Tab-Halt ohne Rahmen [erprobt] |
| Menü mit der Tastatur | `QButtonGroup` (exklusiv) ist ein einziger Tab-Halt; Pfeiltasten wechseln **sofort** die Ansicht. Rückfragen zu Ungespeichertem darauf abstimmen [erprobt] |
| Umbrechender Text neben einem Knopf | `QLabel` mit Wortumbruch schneidet sonst Zeilen ab: Höhe in `resizeEvent` aus `heightForWidth` setzen (Klasse `Umbruch`) [erprobt] |
| Kachel mit zwei Zeilen als Knopf | `QPushButton` mit eigenem Layout, `sizeHint` aus dem Layout, Labels mit `WA_TransparentForMouseEvents`, `setAccessibleName` [erprobt] |
| Hintergrund eines `QWidget` | braucht `WA_StyledBackground` [erprobt] |
| „&“ im Knopftext | als „&&“ schreiben [erprobt] |
| Flexible Zeilenhöhe im Menü | Höhe in `resizeEvent` aus der Fensterhöhe rechnen, mindestens 24 px, das Menü rollt nie [erprobt] |
| Tabellen mit zweizeiligen Namen, Schildern, Hinweis am Feld | eigene Delegates auf den vorhandenen aus `desktop_ergebnis_zellen.py`; Hinweis als Label im Viewport über Disqualifiziert/Abbruch/Status derselben Zeile [erprobt] |
| Zweizeiliger Tabellenkopf | `QHeaderView` ableiten und `paintEvent` selbst malen, Klick zum Sortieren bleibt [erprobt] |
| Spaltenbreiten | aus den Texten messen, nie fest. Der senkrechte Rollbalken erscheint erst nach dem Ausmessen: bei `rangeChanged` neu messen [erprobt] |
| Große Schrift in breiten Tabellen | bei 1366 px gibt nur die Tabellenschrift nach, nie unter 11 pt; „Sehr groß“ ist in der Tabelle deshalb kaum größer als „Normal“ [erprobt] |
| Symbole auf Gelb | immer in dunkler Tinte zeichnen, auch im dunklen Design [erprobt] |
| Fußleiste mit Meldung und Rückgängig | `QStackedWidget` mit fester Höhe, damit nichts verrutscht; im dunklen Design hellerer Grund [erprobt] |
| Knöpfe zur Auswahl in der Fußleiste | [offen] |
| Eingeklapptes Menü | [offen]; ohne Wörter war es im Test schwer zu verstehen |

## Punkteeingabe

Die heutigen Regeln und ihre Tests (`test_gui_ergebnis.py`) bleiben. Die Probe leitet `ErgebnisTab` ab: Laden,
Sperren, Prüfen und Speichern bleiben, neu sind nur Aussehen und Eingabefluss. Neu aus dem Entwurf, beim Einbau je mit
Test [erprobt, `--ablauf`]:
Startnummer suchen, Enter, Punkte, nach dem letzten Feld geht Enter zurück in die Suche; ein zu hoher Wert bleibt
stehen, bis er gelöscht ist; der Hinweis verdeckt kein Nachbarfeld. Enter geht nie in die nächste Zeile. Beim Setzen eines
DQ-/Abbruchgrunds trägt `item.text()` im Änderungssignal noch den alten Text; den neuen aus dem Code bilden.

## Prüfen

1. Größen: 1366x768, 1366x690, „Groß“ und „Sehr groß“, alle drei Designs, `QT_SCALE_FACTOR` 1.25 und 1.5.
2. Offscreen zeigt den Fusion-Stil. Zusätzlich mit dem echten Windows-Stil fotografieren (`WA_DontShowOnScreen`, siehe
   Schalter `--echt` der Probe).
3. Abgeschnittenes automatisch suchen (Methode `pruefen` der Probe) **und** die Bilder ansehen.
4. Mit 40 bis 60 Starts, langen Vereinsnamen und mindestens drei Richtern.
5. Mit Tab durch die ganze Ansicht (Schalter `--taste` der Probe) und die Rahmen ansehen; geht nur offscreen, ein mit
   `WA_DontShowOnScreen` verstecktes Fenster ist nie aktiv.
6. Tests: `test_gui_darstellung.py`, `test_theme.py` und die `test_gui_*.py` der Ansicht, danach die ganze Suite.
   `deleteLater` wirkt ohne laufende Ereignisschleife nicht; GUI-Tests mit Zeitlimit starten. GUI-Testdateien nicht
   gleichzeitig starten (Zwischenablage und Fensterfokus).
7. Einstellungen des Rechners in Tests und Skripten nie überschreiben (`_gespeichertes_design_lesen` ersetzen).
8. Abschluss mit `feature-done`. Kein Commit und kein Build ohne Marcos Anforderung.
