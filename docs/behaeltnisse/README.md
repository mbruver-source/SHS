# SHS-Behältnisse in 3D (Prüfungsordnung ab 01.01.2027)

Interaktive 3D-Ansicht der Behältnisse nach der VDH-Prüfungsordnung Spürhundsport ab 01.01.2027
(Abschnitte 5.7 „Behältnisse“ und 12.3 „Behältnisstrecke“). Sie ersetzt die frühere Seite nach der
BLV-Bauanleitung zur bisherigen PO.

**Ansicht „Behältnis“** (je Leistungsklasse ein Behältnis, Glas antippen zum Entnehmen):

- LK 1: runder 5-Liter-Mehrkammereimer mit Deckel und Henkel, Beton, 3 Riechkammern, 8-mm-Öffnungen
- LK 2: runder Eimer (wie LK 1, 4 Kammern) oder eckiger Eimer mit beschwertem Boden (Sand/Beton), 4 Kammern
- LK 3: zehn Behälter aus fünf Bauformen der PO (Holzkiste, Werkzeugkoffer, Aktenkoffer, Rucksack,
  Handtasche), 10 bis 30 Liter, 5 Kammern, Öffnungen 6 bis 8 mm, eine davon an der Oberseite

Das Panel trennt die **Vorgabe der PO** vom **Bauvorschlag** (Glasbefestigung, Abdichtung, Betonhöhe bzw.
Beschwerung mit Gewicht, Lochgröße). Maße und Bauweise sind Vorschläge, keine Vorgabe der PO. Glas verlangt
die PO nur für LK 1 und LK 2; in LK 3 ist das Material der Riechkammern frei (nach innen luftdicht), das Modell
zeigt Gläser als Beispiel.

**Ansicht „Strecke“**: 6/8/10 Behältnisse in einer Geraden, 1,50 m von Mitte zu Mitte. „Neu würfeln“
verteilt Suchgegenstand (mit Kammer), Verleitungen (auf dem Behältnis, alle verschieden), in LK 3 die drei
materialähnlichen Gegenstände (je eigenes Behältnis, mit Kammer) und die Eigengeruchsverleitung (nie am
Behältnis mit Suchgegenstand oder materialähnlichem Gegenstand). Jede Belegung lässt sich im Panel oder durch
Antippen eines Behältnisses von Hand ändern; die Anzahlen werden geprüft. **„Aufbauplan“** zeigt die Strecke
als 2D-Skizze mit Tabelle und druckt sie auf A4 quer.

Es wird nichts gespeichert; jeder Aufruf startet im Ausgangszustand. Direktlinks: `#lk2` öffnet das Behältnis
LK 2, `#strecke-lk3` die Strecke LK 3.

Das Vorschaubild für geteilte Links (`../bilder/behaeltnisse_strecke.png`, 1200 × 630) entsteht mit Edge headless
aus `#strecke-lk3` (`--window-size=1200,630 --virtual-time-budget=6000 --screenshot=…`).

## Dateien und Start

- `index.html`: Seite und Stil
- `modelle.js`: 3D-Modelle der Behältnisse und das Innenleben (Gläser, Beton, Beschwerung)
- `app.js`: Ansichten, Panel, Würfeln, Prüfung der Belegung und Aufbauplan

`index.html` im Browser öffnen. Läuft ohne Server und ohne Internet (klassische Skripte, three.js liegt in
`vendor/`). Es werden keine externen Schriften oder CDNs geladen (wie auf der übrigen Website); die Seite
nutzt die Systemschrift.

Auf der GitHub Page ist die Seite unter `behaeltnisse/` erreichbar (Menüpunkt "Behältnisse").

## Abhängigkeiten

- three.js r128 (`vendor/three.min.js`, `vendor/OrbitControls.js`), MIT-Lizenz, siehe `vendor/LICENSE-three.txt`
