# Benutzerhandbuch SHS-Prüfungsprogramm

Dieses Handbuch führt Schritt für Schritt durch einen Prüfungstermin – vom Anlegen über den
Prüfungstag bis zur Datensicherung. Es richtet sich an die **Prüfungsleitung** (Desktop-Programm)
und in [Kapitel 11](#11-für-richter-ergebnisse-im-browser-eintragen) an **Richter**, die Ergebnisse
über die optionale Web-Version eintragen.

Stand: Version 1.0.66. Alle Screenshots zeigen erfundene Testdaten.

- **Zum ersten Mal dabei?** Dann fang mit
  [Kapitel 14: Die erste Prüfung Schritt für Schritt](#14-die-erste-prüfung-schritt-für-schritt)
  an. Unbekannte Wörter erklärt das [Glossar in Kapitel 15](#15-glossar-wörter-kurz-erklärt).
- Umstieg von der LibreOffice-Datei: [UMSTIEG.md](UMSTIEG.md)
- Einrichtung der Web-Version (Server/Container): [README_CONTAINER.md](../README_CONTAINER.md)
- Kurzhilfe im Programm: Button **„Hilfe“** oben rechts oder **F1** (am Mac Cmd+?) – beide öffnen sie gleich
  beim Abschnitt des aktuellen Reiters. Der erste Abschnitt **„PO Stand“** nennt die Prüfungsordnung, die für
  den geöffneten Termin gilt (nach seinem Prüfungsdatum: bis 31.12.2026 die bisherige Fassung vom
  01.07.2022, ab 01.01.2027 die VDH PO-SHS); in der Terminübersicht stehen beide mit ihrem Zeitraum.
  Dasselbe zeigt der erste Eintrag im Menü **„Hilfe“**, **„PO Stand“**, in einem kleinen Fenster.
  Darunter steht dort jeweils eine kurze Liste, was sich ab dem 01.01.2027 ändert (zwei
  Einzeldisziplinen je Hund, Disqualifikation für alle Starts, Teilbewertung bei jedem Abbruch, kein
  Stechen, Freitagsprüfungen, Ummeldefrist, neue Verleitungen), mit den Abschnitten der PO in Klammern;
  Einzelheiten findest du in diesem Handbuch mit der Suche nach „2027“.
  Arbeiten mehrere Vereins-PCs mit denselben Terminen, sollten vor der ersten Prüfung nach der neuen
  Prüfungsordnung alle die aktuelle Version haben: Ältere Versionen kennen die neuen Abbruch- und
  Disqualifikationsgründe nicht und können sie beim Bearbeiten nicht zurücksetzen.
  Oben im Hilfefenster lässt sich suchen: zuerst nach ganzen
  Wörtern und Wortanfängen, Treffer orange, Enter springt zum nächsten; „PC“, „Computer“ und „Rechner“
  findet sie gleichermaßen. Alle Tastenkürzel stehen
  in Kapitel 13 unter „Tastenkürzel“.
- Programm vorher ausprobieren: Button **„Demoprüfung“** spielt einen kompletten
  Prüfungstag vor, siehe [Demoprüfung](#demoprüfung); dazu eine Beispiel-CSV mit 20
  erfundenen Teilnehmern, siehe [Ausprobieren mit Beispieldaten](#ausprobieren-mit-beispieldaten)

## Inhalt

- [Neue Prüfungsordnung ab 01.01.2027](#neue-prüfungsordnung-ab-01012027) – Übersicht vorab

1. [Ablauf eines Prüfungstermins](#1-ablauf-eines-prüfungstermins)
2. [Installation und Updates](#2-installation-und-updates)
3. [Termine](#3-termine)
4. [Teilnehmer](#4-teilnehmer)
5. [Formular-Import](#5-formular-import)
6. [Zeitplan](#6-zeitplan)
7. [Ergebniserfassung](#7-ergebniserfassung)
8. [Auswertung und Übersicht](#8-auswertung-und-übersicht)
9. [Verwaltung und Export](#9-verwaltung-und-export)
10. [Datensicherung](#10-datensicherung)
11. [Für Richter: Ergebnisse im Browser eintragen](#11-für-richter-ergebnisse-im-browser-eintragen)
12. [Für die Prüfungsleitung: Termin im Web veröffentlichen](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)
13. [Häufige Fragen und Probleme](#13-häufige-fragen-und-probleme)
14. [Die erste Prüfung Schritt für Schritt](#14-die-erste-prüfung-schritt-für-schritt)
15. [Glossar: Wörter kurz erklärt](#15-glossar-wörter-kurz-erklärt)

---

## Neue Prüfungsordnung ab 01.01.2027

Für Prüfungen ab dem **01.01.2027** gilt die neue VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), für
Prüfungen bis zum **31.12.2026** die bisherige Fassung vom 01.07.2022. Das Programm kennt beide **ab Version
1.0.66** und richtet sich nach dem **Prüfungsdatum des Termins**. Umstellen musst du nichts. Welche Fassung
für einen Termin gilt, zeigen „Hilfe → PO Stand“ und beim Anlegen die Zeile unter dem Datum.

Dieser Abschnitt ist eine Übersicht zum Nachschlagen. Maßgeblich ist der Text der PO selbst (Abschnittsnummern
in Klammern); wie du im Programm vorgehst, steht in den verlinkten Kapiteln. Mit der Suche nach „2027“ findest
du alle Stellen im Handbuch.

### Vor der ersten Prüfung 2027

- **Alle PCs aktualisieren**, auf denen ihr dieselben Termine bearbeitet (mindestens Version 1.0.66).
  Ältere Versionen werten auch Termine ab 2027 nach der bisherigen PO und kennen die neuen Abbruch- und
  Disqualifikationsgründe nicht.
- **Den Web-Server aktualisieren**, falls Richter die Ergebnisse im Browser eintragen.
- **Anmeldeformulare neu erzeugen** für Prüfungen ab 2027 ([Kapitel 5](#5-formular-import)): Sie erlauben
  zwei Einzeldisziplinen je Hund.
- **Chipnummer bei jeder Meldung eintragen.** Daran erkennt das Programm, dass zwei Meldungen denselben
  Hund betreffen (Chip- oder Tätowiernummer ab 8 Ziffern, sonst Hundeführer und Rufname).

### Die Änderungen und was das Programm tut

- **Meldungen je Hund (6.1):** bis zu zwei verschiedene Einzeldisziplinen **oder** ein Dreikampf, keine
  Mischung. Die Teilnehmerliste zeigt unzulässige Meldungen mit dem Warndreieck, beim Speichern von Hand
  kommt eine Rückfrage (keine Sperre). Für die zweite Disziplin gibt es „Weitere Disziplin für diesen
  Hund…“; Formular- und CSV-Import nehmen zwei Einzeldisziplinen an. → [Kapitel 4](#4-teilnehmer),
  [Kapitel 5](#5-formular-import)
- **Ummeldung (6.1):** in eine andere Leistungsklasse bis spätestens 6 Tage vor der Prüfung. Später fragt
  das Programm nach; ob die Ummeldung angenommen wird, entscheidet die Prüfungsleitung.
  → [Kapitel 4](#4-teilnehmer)
- **Freitagsprüfungen (8.2):** nur zusammen mit Samstag, Beginn frühestens 12:00 Uhr, halbe Teilnehmerzahl.
  Der Zeitplan warnt, wenn ein Freitagstermin vor 12:00 Uhr beginnt; Samstag und Teilnehmerzahl prüft das
  Programm nicht. → [Kapitel 6](#6-zeitplan)
- **Zeitplan:** Startet ein Hund in zwei Einzeldisziplinen, legt „Automatisch verteilen…“ die beiden Starts
  nicht übereinander. → [Kapitel 6](#6-zeitplan)
- **Verleitungen (12):** neu je Disziplin und Leistungsklasse, keine Futterverleitungen mehr. Der
  Bewertungsbogen (Papier und Web) zeigt den Wortlaut der neuen PO; der Behältnis-Bedarf rechnet in LK 3
  mit separaten Behältnissen drei Verleitungs-Behältnisse je Teilnehmer dazu. → [Kapitel 8](#8-auswertung-und-übersicht),
  [Kapitel 9](#9-verwaltung-und-export)
- **Disqualifikation (13)** und **Abbruch (14):** siehe die beiden Abschnitte unten.
- **Platzierung (15.3):** kein Stechen mehr. Bei gleicher Endpunktzahl liegt vorn, wer die höhere
  Suchleistung hat (im Dreikampf die Summe der drei Suchleistungen); sind auch die gleich, teilen sich die
  Teams den Platz (1., 1., 3.). Das Programm rechnet das selbst und nennt es unter der Auswertung und in der
  Ergebnisliste. → [Kapitel 8](#8-auswertung-und-übersicht)

### Disqualifikation (PO 13)

Eine Disqualifikation schließt das Team sofort aus und **nimmt alle Punkte aller Starts des Hundes an diesem
Prüfungstag**. Das Programm überträgt sie beim Disqualifizieren auf die weiteren Starts desselben Hundes im
Termin und nennt sie in einem Fenster. Eine Rücknahme überträgt es nicht: Ein Hinweis nennt die Starts, die
weiter disqualifiziert bleiben; dort nimmst du die Disqualifikation bei Bedarf einzeln zurück. → [Kapitel 7](#7-ergebniserfassung)

| Auswahl im Programm | Wann (sinngemäß nach der PO) | Eintrag in den Leistungsnachweis |
|---|---|---|
| Mangelhafte Sozialverträglichkeit (13.1) | Der Hund beißt oder attackiert Personen oder andere Hunde oder versucht es, zu irgendeiner Zeit während der Veranstaltung. | „Disqualifikation wegen mangelhafter Sozialverträglichkeit“ |
| Unsportliches Verhalten des Hundeführers (13.2) | Fehlverhalten des Hundeführers, zum Beispiel schwerwiegende Einwirkung auf den Hund, stark unsportliches Verhalten, Verstöße gegen den Tierschutz oder die guten Sitten, Futter oder andere Motivationsmittel während der Vorführung, Abbruch der Prüfung ohne Genehmigung des Richters. | „Disqualifikation wegen unsportlichen Verhaltens des Hundeführers“ |
| disqualifiziert (ohne Grund) | Wenn der Grund (noch) nicht feststeht. | – |

Bis 31.12.2026 trägt das Programm beim Hundeführer den Wortlaut der bisherigen PO ein („Disqualifikation
wegen unsportlichen Verhaltens“).

### Abbruch (PO 14)

Ab 2027 endet **jeder Abbruch mit einer Teilbewertung**: Die bis zum Abbruch erreichten Punkte bleiben
bestehen und werden mit dem Zusatz in die Leistungsurkunde eingetragen (14.1). Das gilt jetzt auch bei
Ungehorsam. Liegt der Abbruch vor der Anzeige, trägst du dort 0 ein. → [Kapitel 7](#7-ergebniserfassung)

| Auswahl im Programm | Wann (sinngemäß nach der PO) | Eintrag in die Leistungsurkunde |
|---|---|---|
| Krankheit, Verletzung Hund (14.2) | Der Hundeführer meldet den Hund krank oder verletzt, oder der Richter bricht ab, weil der Hund verletzt ist, deutlich gestresst oder deutlich eingeschränkt. | „Abbruch wegen Krankheit des Hundes“ |
| Verletzung HF (14.2) | Der Hundeführer verletzt sich oder erkrankt. | „Abbruch wegen Krankheit des Hundeführers“ |
| Fehlverhalten des Hundes/Hundeführers (14.3) | Der Hund erbringt die technischen Anforderungen nicht, setzt im Suchbereich Kot ab, oder der Hundeführer lobt dauernd. | „Abbruch wegen Fehlverhalten des Hundes/Hundeführers“ |
| Ungehorsam (14.4) | Der Hund bricht während einer Disziplin aus und kommt nach dreimaligem Rufen nicht zurück. | „Abbruch wegen Ungehorsam“ |

Ein „Abbruch ohne Grund“ kommt nur noch in Einträgen aus älteren Programmversionen vor.

### Abzüge (Fehlerpunkte, PO 15.1)

Der Richter rechnet die Abzüge auf dem Bogen; **das Programm erfasst nur die Punktzahlen für Suche und
Anzeige** und rechnet keine Abzüge selbst. Zum Nachschlagen hier der Katalog der neuen PO (Stand
01.01.2027); maßgeblich bleibt der Text der PO.

**Suchleistung (höchstens 60 Punkte, 15.1.1)**

| Bereich | Fehler | Abzug |
|---|---|---|
| Gesamteindruck | Transport zum Suchbereich (je Einwirkung) | −1 |
| Gesamteindruck | Unruhiges Sitzen | bis −1 |
| Gesamteindruck | Steht auf | −1 |
| Gesamteindruck | Führerhilfe verbal | −2 |
| Gesamteindruck | Führerhilfe Leine | bis −3 |
| Gesamteindruck | Startfreigabe nicht erfolgt oder Handzeichen fehlt | −1 |
| Ansatz | Kein direkter Ansatz (sucht den gezeigten Ansatzpunkt nicht oder nur flüchtig ab) | −1 bis −3 |
| Suche | Hund löst sich | −15 |
| Suche | Verlassen des Suchbereichs (ganze Körperlänge) | −1 |
| Suche | Verlassen des Suchbereichs, mit Führerhilfe zurück | −2 |
| Suche | Verlassen des Mittelweges des Hundeführers; dreimal deutliches Verlassen führt zum Abbruch | −1 bis −5 |
| Suche | Führerhilfe zur Weitersuche (Hör- und/oder Sichtzeichen) | −1 bis −2 |
| Suche | Führerhilfe Leine | −1 bis −3 |
| Suche | Suchunterbrechung, Ablenkung | −1 |
| Suche | Suchunterbrechung, Kontaktschnüffeln | −1 |
| Suche | Gegenstand lokalisiert, aber nicht angezeigt | −5 |
| Suche | Fehlanzeige (je vom Hundeführer angenommene Anzeige); nach der dritten ist die Suche nicht bestanden und der Richter bricht ab | −10 |
| Suche | Anzeige des Hundes, Hundeführer nimmt sie nicht an | −5 |
| Suche | Dauerhaft oder wiederholt straffe Leine | bis −12 |
| Suche | Führerhilfe zum Auffinden (Hundeführer hat den Gegenstand lokalisiert) | bis −12 |
| Suche | Vokale Unruhe des Hundes | bis −3 |
| Suche | Absichtliches Verschieben von Trümmerteilen durch den Hundeführer | bis −6 |
| Suche | Absichtliches Verschieben oder Umwerfen von Trümmerteilen oder Behältnissen durch den Hund („Randalieren“) | bis −6 |
| Suche | Behälter: oberflächliches Arbeiten | −1 bis −3 |
| Suche | Behälter: ausgelassen | −3 |
| Suche | Behälter: erst auf dem Rückweg gefunden | −5 |
| Suche | Gelegentliches Loben des Hundes | −1 bis −3 |
| Verleitung | Hund prüft Verleitungen oder materialähnlichen Gegenstand sehr intensiv | bis −5 |
| Verleitung | Hund beißt in eine Verleitung oder nimmt sie auf | bis −12 |
| Verleitung | Materialähnlicher Gegenstand angezeigt und vom Hundeführer angenommen | −10 |

**Anzeige (höchstens 40 Punkte, 15.1.2)**

| Fehler | Abzug |
|---|---|
| Kein direktes Anzeigen an der Geruchsquelle bzw. Geruchsaustrittsquelle | bis −4 |
| Hund verschiebt das Versteck bei der Anzeige | bis −6 |
| Hund stößt den Gegenstand deutlich an | bis −4 |
| Kinnanzeige (Kinn auf dem Gegenstand) | −4 |
| Hund leckt am Gegenstand | bis −4 |
| Hund beißt oder kratzt am Gegenstand | −4 bis −8 |
| Gegenstand aufgenommen, direkt wieder abgelegt, dann Anzeige | −8 |
| Gegenstand aufgenommen, durch Führerhilfe noch Anzeige | −12 |
| Gegenstand apportiert: Anzeige nicht bestanden | −40 |
| Führerhilfe zur Anzeige (Hör- und/oder Sichtzeichen) | −1 bis −2 |
| Behälter: keine direkte Anzeige, Hund zeigt nicht sauber am Loch | bis −4 |
| Anzeige durch Einfluss des Hundeführers | −10 |
| Verzögerte Einnahme der Anzeige | bis −4 |
| Unruhige Anzeige | bis −6 |
| Kein durchgängiger Kontakt an der Geruchsquelle während der ganzen Anzeigedauer | bis −6 |
| Hund dreht nach der Anzeige den Kopf zum Hundeführer | bis −4 |
| Hund richtet sich für die Anzeige zum Hundeführer aus | bis −4 |
| Hund steht vor der Richtererwiderung auf | bis −5 |
| Hund geht vorzeitig aus der Anzeige zum Hundeführer | −10 |

**Im Programm:** Nach der dritten Fehlanzeige oder dem dritten deutlichen Verlassen des Mittelwegs trägst du
die bis dahin erreichten Punkte ein und wählst „Abbruch“ mit dem Grund „Fehlverhalten des Hundes/Hundeführers“
(14.3: technische Anforderungen nicht erbracht); das Programm zählt Fehlanzeigen nicht selbst. Bestanden ist eine
Einzeldisziplin wie bisher ab 70 von 100 Punkten; die Wertnoten rechnet das Programm.

---

## 1. Ablauf eines Prüfungstermins

| Wann | Was | Wo |
|---|---|---|
| Wochen vorher | Termin anlegen, Veranstaltungsdaten und angebotene Prüfungen eintragen, Anmeldeformular (PDF) erzeugen und mit der Ausschreibung verschicken | Startbildschirm, Reiter „Verwaltung“, „Ausdrucke/Export“ |
| Mit den Meldungen | Teilnehmer erfassen, Zahlungen abhaken | Reiter „Teilnehmer“, „Formular-Import“ |
| 8 Tage vorher | Zeitplan erstellen, Kontakt zu den Richtern aufnehmen und ihnen den Zeitplan übermitteln (PDF), bei späteren Änderungen erneut senden | Reiter „Zeitplan“ |
| Kurz vorher | Startnummern und Gegenstände prüfen, Bewertungsbögen und Listen drucken | Reiter „Teilnehmer“, „Ausdrucke/Export“ |
| Am Prüfungstag | Ergebnisse eintragen, regelmäßig speichern | Reiter „Ergebniserfassung“ (oder Web-Version) |
| Danach | Rangliste, Ergebnisliste, Etiketten, Statistik, Leistungsrichter abrechnen | Reiter „Auswertung“, „Ausdrucke/Export“, „Abrechnung Leistungsrichter“ |
| Zum Schluss | Datensicherung erstellen; abgeschlossene Termine später löschen | Reiter „Datensicherung“, Startbildschirm |

Die Schritte stehen auch als Checkliste zum Abhaken im Reiter „Verwaltung“ (Kapitel 9).
Eine ausführliche Anleitung mit jedem einzelnen Klick findest du in
[Kapitel 14](#14-die-erste-prüfung-schritt-für-schritt).

Das Programm arbeitet vollständig **offline**. Internet brauchst du nur für die Update-Suche,
für den optionalen Formular-Import per KI und für die optionale Web-Version.

## 2. Installation und Updates

**Kurz für Einsteiger (Windows):**

1. Die [Download-Seite](https://github.com/mbruver-source/SHS/releases/latest) öffnen (oder auf der
   [Website](https://mbruver-source.github.io/SHS/) auf **„Aktuelle Version herunterladen“** klicken)
   und nach unten bis zum Kasten **„Assets“** (= Dateien zum Herunterladen) scrollen.
2. Dort `SHS-Pruefungsprogramm-Setup-X.Y.Z.exe` anklicken. Die anderen Dateien (Mac, Linux,
   „Source code“) brauchst du nicht.

   ![GitHub: Kasten „Assets“, die Setup-Datei ist rot eingerahmt](bilder/handbuch_github_assets.png)
3. Warnt der Browser oder Windows, ist das bei diesem Programm normal und kommt nur beim ersten
   Mal (Einzelheiten unten). Kaputt machen kannst du dabei nichts.
4. Die geladene Datei starten und den Schritten folgen. Danach steht das Programm im Startmenü.

Alle Dateien gibt es auf der
[Download-Seite](https://github.com/mbruver-source/SHS/releases/latest). Das Programm läuft unter
**Windows**, als **Vorschau** auch unter **macOS** und **Linux**. Die Vorschau-Versionen werden
bei jedem Build automatisch geprüft, sind aber noch nicht auf echten Mac- und Linux-Rechnern
erprobt. Rückmeldungen dazu sind willkommen (siehe
[Fehler melden](#fehler-melden-oder-wunsch-äußern)).

- **Windows:** Die Datei `SHS-Pruefungsprogramm-Setup-X.Y.Z.exe` laden und starten.
  Administratorrechte sind nicht nötig. Das Setup zeigt zuerst die Lizenz des Programms (MIT,
  englischer Originaltext). Mit **„Ich akzeptiere die Vereinbarung“** geht es weiter; die
  Seite erscheint auch bei jedem Update. Weil die Datei noch nicht digital signiert ist, kann
  es zwei einmalige Warnungen geben:

    1. **Der Browser blockiert den Download.** Das Programm ist neu und wird selten
       heruntergeladen, deshalb halten Browser es vorsorglich für verdächtig.
        - **Chrome:** Mit **Strg + J** die Download-Liste öffnen. Bei der Datei auf
          **„Gefährliche Datei behalten“** bzw. **„Trotzdem behalten“** klicken und die
          Rückfrage bestätigen.
        - **Edge:** meldet im Download-Fenster „… wird häufig nicht heruntergeladen“. Auf
          **„Mehr anzeigen“** klicken, dann auf den **Pfeil neben „Löschen“** →
          **„Trotzdem beibehalten“**. (Ältere Edge-Versionen: mit der Maus auf die Datei
          zeigen, **„…“** → **„Beibehalten“**.)

            ![Edge: „Mehr anzeigen“, dann Pfeil neben „Löschen“ → „Trotzdem beibehalten“](bilder/handbuch_edge_download_2.png)

        - **Firefox:** blockiert die Datei normalerweise nicht. Falls doch: in der
          Download-Liste (Pfeil oben rechts) auf die Datei klicken → **„Download erlauben“**.

       Den Schutz des Browsers („Sicheres Browsen“) dafür bitte **nicht** ausschalten.

    2. **Windows warnt beim Start.** Erscheint „Der Computer wurde durch Windows geschützt“
       (ältere Windows-Versionen: „Windows hat den Start dieser App verhindert“), auf
       **„Weitere Informationen“** → **„Trotzdem ausführen“** klicken.

        ![Windows-Warnung: „Weitere Informationen“ zeigt „Trotzdem ausführen“](bilder/handbuch_smartscreen_2.png)

    Alle Schritte mit Bildern zum Ausdrucken:
    [Kurzanleitung Installation (PDF)](INSTALLATION_KURZ.pdf).

- **macOS (Vorschau, ab macOS 13):** Es gibt zwei Dateien. Welche passt, steht im Apple-Menü
  unter **„Über diesen Mac“**: Bei „Chip Apple M…“ die Datei
  `SHS-Pruefungsprogramm-X.Y.Z-macOS-AppleSilicon.dmg`, bei „Prozessor Intel …“ die Datei
  `…-macOS-Intel.dmg`.

    1. Die `.dmg`-Datei öffnen, die Lizenz (MIT) mit **„Akzeptieren“** bestätigen und
       **SHS-Pruefungsprogramm** auf den Ordner **„Programme“** ziehen.
    2. Das Programm ist nicht bei Apple registriert. Beim ersten Start meldet macOS deshalb
       „SHS-Pruefungsprogramm nicht geöffnet“. Das ist kein Fehler und kein Virus. Auf
       **„Fertig“** klicken.

        ![macOS-Meldung: „SHS-Pruefungsprogramm“ nicht geöffnet, Knopf „Fertig“](bilder/handbuch_macos_gatekeeper.jpg)

    3. **Systemeinstellungen** → **„Datenschutz & Sicherheit“** öffnen, ganz nach unten
       scrollen und bei SHS-Pruefungsprogramm auf **„Dennoch öffnen“** klicken, dann mit dem
       Passwort bestätigen. Ab jetzt startet das Programm normal. (Bis macOS 14 genügt
       stattdessen: Rechtsklick auf das Programm → **„Öffnen“** → **„Öffnen“**.)
    4. Fragt macOS beim nächsten Start noch einmal nach, auf **„Öffnen“** klicken.

    Alternative für Geübte: im Terminal eingeben

        xattr -dr com.apple.quarantine /Applications/SHS-Pruefungsprogramm.app

    Danach startet das Programm ohne Rückfrage.

- **Linux (Vorschau):** für alle gängigen Distributionen ab etwa 2022 (z. B. Ubuntu 22.04,
  Linux Mint 21, Debian 12), nur für 64-Bit-PCs (x86_64).

    - **AppImage** (läuft ohne Installation): `SHS-Pruefungsprogramm-X.Y.Z-x86_64.AppImage`
      laden, mit Rechtsklick → **„Eigenschaften“** als **ausführbar** markieren (oder im
      Terminal `chmod +x SHS-Pruefungsprogramm-*.AppImage`) und per Doppelklick starten.
      Startet es nicht, fehlt meist FUSE: das Paket `fuse3` installieren.
    - **.deb-Paket** (Ubuntu, Mint, Debian, mit Eintrag im Startmenü):
      `shs-pruefungsprogramm_X.Y.Z_amd64.deb` laden und per Doppelklick in der
      Softwareverwaltung installieren oder im Terminal:
      `sudo apt install ./shs-pruefungsprogramm_X.Y.Z_amd64.deb`. Entfernen mit
      `sudo apt remove shs-pruefungsprogramm`, die Termine bleiben dabei erhalten.

- **Version prüfen und aktualisieren:** Im Menü **„Hilfe → Nach Updates suchen…“** (auch schon im
  Startbildschirm) – oder bei geöffnetem Termin oben rechts auf **„Version …“** klicken (den Knopf
  gibt es nur im Hauptfenster), dann **„Nach Updates suchen“**. Gibt es eine neuere Version, erscheint
  **„Neue Version herunterladen (GitHub öffnen)“**. Die neue Version einfach über die alte
  installieren – deine Termine bleiben erhalten. Unter macOS die App im Ordner „Programme“
  ersetzen, beim AppImage die alte Datei durch die neue. Eine automatische Suche im
  Hintergrund gibt es bewusst nicht. Antwortet GitHub nicht innerhalb von 15 Sekunden, meldet
  das Fenster das.
- **Lizenzen:** Im selben Fenster steht die Lizenz des Programms (MIT). **„Lizenzen anzeigen“**
  öffnet den vollständigen Lizenztext und darunter eine Übersicht aller mitgelieferten
  Fremdkomponenten (Name, Version, Lizenz) samt deren Lizenztexten. In der Web-Version führt
  der Link **„Lizenzen“** in der Fußzeile zur selben Übersicht.
- **Programm schon geöffnet:** Startest du das Programm ein zweites Mal, fragt es, ob wirklich
  ein weiteres Fenster aufgehen soll. Arbeiten zwei Fenster am selben Termin, können sich
  Änderungen gegenseitig überschreiben.
- **Vor dem Update das Programm schließen.** Beim Schließen werden offene Ergebnisse wie
  gewohnt gespeichert. Ab Version 1.0.44 erkennt das Setup ein noch laufendes Programm und
  bittet, es zu schließen. Meldet das Setup „Fehler beim Ersetzen einer vorhandenen Datei …
  Zugriff verweigert“, läuft das Programm noch: Programm schließen, dann
  **„Nochmals versuchen“** klicken.
- **Aussehen:** Oben im Fenster zeigt der dunkle Kopfbalken den Beagle, den Verein und
  darunter Datum, Ort und die Zahlen des geöffneten Termins, z. B. „16 Starts · 14 Hunde · 13 Hundeführer“
  (ein Start ist eine Meldung; ein Hund mit zwei Starts zählt als ein Hund, Abgemeldete mit „Keine
  Teilnahme“ zählen nicht mit). Kurze Hinweise in den
  Reitern haben ein kleines **„?“**; bleibt die Maus darauf, erscheint die ausführliche
  Erklärung. Im Menü **„Ansicht“** gibt es zwei Einstellungen, die gespeichert werden:
  - **„Design“:** Schiefer (Standard: ruhiges Grau-Grün mit klar umrandeten Feldern, gut
    lesbar auch bei hellem Licht), Dunkel oder Hoher Kontrast. Hoher Kontrast eignet sich
    z. B. für einen Laptop draußen in der Sonne. Noch nicht gespeicherte Zeilen sind gelb
    hinterlegt (im Design Dunkel ocker). Wer früher „Beagle“, „Hell“ oder „Warm / Sand“ gewählt hatte,
    bekommt automatisch „Schiefer“; die frühere Wahl der Akzentfarbe gibt es nicht mehr.
  - **„Schriftgröße“:** Normal (Standard), Groß oder Sehr groß. Bei „Sehr groß“ das Fenster
    am besten maximieren, damit die Spalten Platz haben. Noch größer wird alles über Windows:
    Einstellungen → System → Anzeige → „Skalierung“, z. B. 125 %.

  Unter Windows bleibt beim Design Dunkel das Fenster zum Öffnen und Speichern von Dateien
  hell. Dieses Fenster stammt von Windows selbst.

  Im Menü **„Hilfe“** stehen **„Hilfe anzeigen“** (auch mit der Taste **F1**; die Hilfe öffnet
  beim gerade offenen Reiter und hat ein Suchfeld), **„Nach Updates suchen…“** und **„Version und
  Lizenzen“**.

## 3. Termine

Jeder Prüfungstermin ist eine eigene Datei. Standardmäßig liegen alle Termine im Ordner
`SHS-Pruefungsprogramm\Termine` in deinem Benutzerprofil (z. B.
`C:\Users\Name\SHS-Pruefungsprogramm\Termine`, unter macOS
`/Users/Name/SHS-Pruefungsprogramm/Termine`, unter Linux
`/home/Name/SHS-Pruefungsprogramm/Termine`).

### Startbildschirm

![Startbildschirm mit Terminübersicht](bilder/handbuch_start.png)

Beim Programmstart siehst du alle Termine mit Datum, Verein, Ort und Teilnehmerzahl, der neueste
steht oben. Die Teilnehmerzahl zählt die Meldungen (Starts) ohne Abgemeldete, wie die Starts im
Kopfbalken; Abgemeldete („Keine Teilnahme“) stehen dahinter, z. B. „16 (+1 abgemeldet)“.

| Button | Wirkung |
|---|---|
| **„Neuen Termin anlegen…“** | Öffnet die Eingabe der Veranstaltungsdaten (siehe unten). Verein, Vereins-Nr., Ort und Verband werden vom neuesten Termin übernommen. |
| **„Öffnen“** (oder Doppelklick bzw. Enter) | Öffnet den markierten Termin. Ist kein Termin markiert, löst Enter **„Neuen Termin anlegen…“** aus. |
| **„Löschen…“** | Verschiebt den markierten Termin nach Rückfrage mit allen Teilnehmer- und Ergebnisdaten in den **Papierkorb**. Geht das nicht (z. B. auf einem USB-Stick oder Netzlaufwerk), fragt das Programm, ob der Termin **endgültig** gelöscht werden soll. Der gerade geöffnete Termin lässt sich nicht löschen. Bereits erzeugte PDFs im Ordner `Ausdrucke` bleiben bewusst erhalten – bei Bedarf dort von Hand löschen. |
| **„Andere Termin-Datei öffnen…“** | Öffnet eine Termin-Datei (`*.sqlite`) von einem anderen Ort, z. B. einem USB-Stick. |
| **„Demoprüfung“** (oben rechts) | Spielt einen kompletten Prüfungstag mit erfundenen Daten vor, siehe [Demoprüfung](#demoprüfung). |

Im Hauptfenster wechselst du jederzeit über **„Anderen Termin öffnen…“** oben rechts.

Über der Liste filtert das Suchfeld (Verein, Ort oder Datum, **Strg+F**); ein Klick auf eine Spaltenüberschrift sortiert die Liste (erneuter Klick kehrt die Richtung um), ohne Klick steht der neueste Termin oben.

Die Menüs **„Ansicht“** (Design, Schriftgröße) und **„Hilfe“** (Hilfe, Updates, Version und Lizenzen) stehen schon im Startbildschirm oben, nicht erst nach dem Öffnen eines Termins.

### Demoprüfung

![Demoprüfung beim Eintragen der Ergebnisse](bilder/handbuch_demo.png)

Der Button **„Demoprüfung“** steht im Startbildschirm und im Hauptfenster oben rechts neben
**„Hilfe“**. Die Demo spielt einmal einen ganz normalen Prüfungstag vor:

1. Termin anlegen (das Fenster „Neuen Termin anlegen“ füllt sich von selbst),
2. einen Teilnehmer in der Erfassungsmaske eintragen, sieben weitere Meldungen kommen dazu,
3. Startnummern vergeben und abhaken, wer bezahlt hat,
4. den Zeitplan automatisch verteilen,
5. Ergebnisse eintragen, eine Disqualifikation mit Grund setzen und speichern (Frieda in der
   Behältnisstrecke LK 2, Grund „Unsportliches Verhalten des Hundeführers“),
6. die Auswertung ansehen und ein Stechen entscheiden (bei Prüfungen bis Ende 2026),
7. kurz den Reiter „Übersicht“ zeigen, dann die Ergebnisliste und einen Bewertungsbogen als PDF
   erzeugen (**„PDFs öffnen“** zeigt beide),
8. die Abrechnung der Leistungsrichter (Kilometer, Quittung, Übersicht),
9. die Checkliste zum Prüfungstermin im Reiter „Verwaltung“,
10. ein Hinweis, wie Richter am Tablet eintragen können,
11. den Demo-Termin wieder löschen.

**Demo nach der neuen Prüfungsordnung:** Die Demo spielt eine Prüfung mit dem heutigen Datum,
bis Ende 2026 also nach der bisherigen Prüfungsordnung. Bis dahin beginnt die Einführung mit der
Wahl der Prüfungsordnung: **„Weiter“** spielt die Prüfung nach der bisherigen PO, der Knopf
**„Neue PO vorführen“** eine Prüfung am 02.01.2027 nach der neuen Prüfungsordnung (ab dem
01.01.2027 geschieht das von selbst). Bis du gewählt hast, zählt kein Countdown, die Demo geht also
nicht von allein weiter; **Enter** wirkt auch hier wie „Weiter“. Sie meldet dann fünf weitere
Starts und zeigt die Fälle der neuen PO:

- einen Hund in zwei Einzeldisziplinen (gleiche Chip-Nummer), dessen Disqualifikation im
  Trümmerfeld beim Speichern auch für die Flächensuche gilt,
- einen Abbruch im Dreikampf wegen Fehlverhaltens mit Teilpunkten (auch auf dem
  Dreikampf-Bewertungsbogen),
- gleiche Punkte, bei denen die Suchleistung entscheidet, und einen geteilten Platz,
- eine Behältnisstrecke LK 3 mit den Verleitungen der neuen PO auf dem Bewertungsbogen und dem
  Behältnis-Bedarf im Reiter „Übersicht“.

Das Programm klickt und tippt dabei selbst. Ein kleines Fenster erklärt jeden Schritt: was
gerade passiert und warum. Ein farbiger Rahmen zeigt, wo gearbeitet wird. Du klickst auf
**„Weiter“** oder lässt die Demo laufen, mit **„Beenden“** brichst du jederzeit ab (nach einer Rückfrage, die Demo beginnt dann beim nächsten Mal von vorn).

Das Programm tippt in normalem Tempo, wie von Hand. Wer es eilig hat, drückt einfach
**„Weiter“**: Dann wird der laufende Schritt sofort fertig ausgefüllt.

Ist ein Schritt fertig, zählt der Knopf herunter („Weiter (20)“) und schaltet dann von allein
weiter. Die Zeit richtet sich nach der Länge des Erklärtexts: mindestens zehn Sekunden, bei
langen Texten bis zu 40. So läuft die Demo auch ohne Zutun durch. Wer lieber selbst klickt,
nimmt den Haken bei **„Automatisch weiter“** heraus. **Enter** wirkt wie „Weiter“.
Ab Schritt 4 nimmt **„Schritt zurück“** den letzten Schritt zurück und spielt ihn noch einmal
ab – alles, was er im Demo-Termin geändert hat (auch noch nicht gespeicherte Punkte), wird dabei
zurückgesetzt. In den Schritten 10 und 11 geht es zurück bis zu Schritt 8 („Ergebnisse
eintragen“), weil die Punkte erst in Schritt 10 gespeichert werden. In den Schritten 1 bis 3 gibt es noch keinen
früheren Schritt im Demo-Termin; dort zeigt **„Vorheriger Text“** die Erklärung des Schritts davor noch einmal, das automatische
Weiter wartet solange, und **„Aktueller Schritt“** führt zurück. „Weiter“ bleibt dabei an
derselben Stelle: Das Erklärfenster wächst mit längeren Texten nach oben. Wo du es
hinschiebst, bleibt es.

- Schaust du die Ausdrucke über **„PDFs öffnen“** an oder tippst bzw. klickst du selbst in
  einem Fenster der Demo, hält der Countdown für diesen Schritt an. Im Erklärfenster steht
  dann „Automatisch weiter angehalten“, weiter geht es mit **„Weiter“**.
- Ist eine Meldung oder Rückfrage des Programms offen, wartet der Countdown nur. Nach dem
  Schließen zählt er von allein weiter, mit mindestens drei Sekunden Vorlauf.
- Im letzten Schritt wartet die Demo, bis du auf **„Fertig“** klickst.

Alle Namen und Daten sind erfunden. Der Demo-Termin liegt in einem temporären Ordner, nicht
bei deinen Terminen, und wird am Ende samt Ergebnisliste und Bewertungsbogen gelöscht. Ist eine
der beiden Dateien dann noch in einem PDF-Programm geöffnet, räumt das Programm sie beim nächsten
Start weg. Deine echten Termine bleiben
unberührt. Der Reiter **„Datensicherung“** ist während der Demo gesperrt, weil er immer mit
deinen echten Terminen arbeitet. Ist das Erklärfenster verdeckt oder verschoben, holt der Knopf
**„Erklärfenster zeigen“** (sonst „Demoprüfung“) es wieder nach vorn. Startest du die Demo aus dem Hauptfenster, bist du danach
wieder in deinem vorherigen Termin. Gibt es dort noch nicht gespeicherte Ergebnisse, fragt die
Demo in Schritt 2 vor dem Umschalten auf den Demo-Termin wie beim Terminwechsel nach.

### Neuen Termin anlegen

![Dialog „Neuen Termin anlegen“: links die Eckdaten, rechts Prüfungen und Startnummern-Bereiche](bilder/handbuch_termin_anlegen.png)

Links stehen die Eckdaten, rechts die angebotenen Prüfungen und die Startnummern-Bereiche – so
ist alles ohne Bildlauf zu sehen (auf kleinen Bildschirmen bleibt ein Bildlauf).
Pflicht sind **Austragender Verein\*** und **Datum\*** (TT.MM.JJJJ; „14.11.26“ wird zu 14.11.2026
ergänzt). Alle weiteren Angaben –
Vereins-Nr., Ort, Prüfungsnummer, Prüfungsleiter, Richter 1–5, Prüfungsgebühr ED/DK – kannst
du auch später im Reiter „Verwaltung“ nachtragen. Sie erscheinen im Kopf der Statistik und in
der Übersicht für die Prüfungsleitung.

Unter dem Datum steht, welche Prüfungsordnung für den Termin gilt. Liegt ein neu eingetragenes oder
geändertes Datum in der Vergangenheit, steht die Zeile rot mit dem Zusatz „– das Datum liegt in der
Vergangenheit“ (dieselbe Regel wie die Rückfrage beim Speichern).

**„Richter und Angebot übernehmen aus:“** (nur beim Anlegen, wenn es schon Termine gibt): Wählst du
dort einen vorhandenen Termin, übernimmt der Dialog dessen Richter 1–5 und die angebotenen Prüfungen.
Teilnehmer und Ergebnisse werden nicht übernommen, und alles bleibt änderbar. „– nicht übernehmen –“
stellt den Stand beim Öffnen des Dialogs wieder her (auch, was du inzwischen von Hand eingetragen
hast). Lässt sich der gewählte Termin nicht lesen, erscheint eine Meldung.

**Verband**, **Meldestelle** (mehrzeilig, z. B. Name, Anschrift, E-Mail) und **Angebotene
Prüfungen** (12 Haken: DK, Trümmer, Behältnisse und Fläche, jeweils LK 1–3) brauchst du für das
ausfüllbare Anmeldeformular (siehe [Kapitel 5](#5-formular-import)). Bleiben Verband oder
Meldestelle beim Anlegen leer, weist das Programm darauf hin. Die Rückfrage steht auf
„Nein“, damit du sie gleich eintragen kannst; mit „Ja“ speicherst du trotzdem und trägst sie
später nach. Beim Erzeugen des Anmeldeformulars warnt das Programm noch einmal, solange sie fehlen. Der Dialog lässt sich scrollen und vergrößern.

Unter **Startnummern-Bereiche** trägst du je angebotener Prüfung einen Nummernbereich ein,
z. B. DK LK 1: 1 bis 20, Trümmer LK 1: 21 bis 40. Daraus vergibt „Fehlende Startnummern
vergeben…“ (siehe [Kapitel 4](#4-teilnehmer)) die Nummern. Bereiche dürfen sich nicht
überschneiden; eine Prüfung ohne Bereich bekommt keine automatische Nummer. Bei einem neuen
Termin werden die Bereiche des letzten Termins vorgeschlagen.

Schneller geht es mit **„Bereiche automatisch festlegen“**: Unter **„Standardgröße je
Prüfung“** stellst du ein, wie viele Nummern eine Prüfung bekommt (z. B. 20), und
übernimmst sie mit **„Für alle übernehmen“** in die Spalte **„Anzahl“**. Dort kannst du
einzelne Prüfungen noch anpassen; „keine“ heißt: kein Bereich. Der Knopf vergibt die
Bereiche dann lückenlos ab 1 in der Reihenfolge der Liste. Sind nur Trümmer LK 1 und
Fläche LK 1 angeboten, ergibt das mit je 20 also 1–20 und 21–40. Er **überschreibt** die
Bereiche aller angebotenen Prüfungen; danach
kannst du einzelne von Hand ändern. Die „Anzahl“ geht dabei mit, und leerst du „von“ und
„bis“, steht sie auf „keine“. Die Standardgröße wird gespeichert und beim nächsten
Termin vorgeschlagen.

Der **Speicherort\*** wird automatisch als `JJJJ-MM-TT_Verein.sqlite` vorgeschlagen (gibt es
die Datei schon, mit „(2)“ usw.). Behalte den Vorschlag möglichst bei: Nur Termine im
Standardordner erscheinen im Startbildschirm und werden von der Datensicherung erfasst. Wählst
du eine vorhandene Datei, fragt das Programm, ob es stattdessen diesen Termin öffnen soll.

## 4. Teilnehmer

![Reiter „Teilnehmer“ mit Anmerkungen, einem ausgegrauten Teilnehmer „keine Teilnahme“ und dem Hinweis „Ohne Startnummer“ unter den Knöpfen](bilder/handbuch_teilnehmer.png)

Die Liste zeigt Startnummer, Name, Hund, Art/LK, Verein, Bezahlt-Status und **Anmerkungen**.
Ein Klick auf eine Spaltenüberschrift sortiert. Die Filter **„Filter Art/LK“**,
**„Filter Start-Nr.“**, **„Filter Bezahlt“** und das Suchfeld **„Suche“** (Name, Vorname oder Hund, ein Teilwort genügt, mehrere Wörter müssen alle vorkommen) blenden Zeilen nur aus. Mit der **rechten Maustaste** auf einer Zeile öffnet sich ein Menü mit denselben Aktionen wie die Knöpfe (Bearbeiten, Bewertungsbogen, Bezahlt, Keine Teilnahme, Startnummer tauschen, Löschen, bei Prüfungen ab 01.01.2027 auch „Weitere Disziplin für diesen Hund…“). **„Bewertungsbogen (PDF)…“** steht unten neben **„Ablageort öffnen“**, das den Ordner der Bewertungsbögen zeigt. **„Rückgängig“** daneben (auch **Strg+Z** in diesem Reiter) nimmt das letzte **Löschen** von Teilnehmern (mit Ergebnis) oder **„Alle Startnummern zurücksetzen…“** zurück; eine Startnummer, die inzwischen anderweitig vergeben wurde, bleibt dabei leer. Es gilt immer nur die letzte Aktion. Nach einem **Löschen** fragt das Programm beim **Beenden** noch einmal nach (Vorgabe „Nein“), solange „Rückgängig“ das Löschen noch zurücknehmen kann. Die Frage nennt die gelöschten Meldungen mit Start-Nr., Name und Hund (bis zu zehn einzeln) und erinnert daran, dass du sie bis zum Beenden im Reiter „Teilnehmer“ mit „Rückgängig“ (Strg+Z) zurückholst; nach dem Beenden ist es endgültig. Ohne vorheriges Löschen erscheint diese Frage nicht. Vor jedem Löschen legt das Programm eine Kopie des Termins an; wer das nicht möchte, schaltet im Menü **Einstellungen** „Vor dem Löschen von Teilnehmern eine Sicherung anlegen“ aus (Standard: an; die Kopie liegt im Ordner „Auto-Sicherung“, getrennt von den normalen Kopien; es bleiben die letzten 5 je Termin und normales Starten verdrängt sie nicht). **„Aus Sicherung holen…“ zeigt bei eingeschaltetem Schalter nur diese Kopien vor dem Löschen, bei ausgeschaltetem nur die normalen automatischen Kopien**. **Gelöschte Teilnehmer zurückholen, auch nach dem Beenden:** Der Knopf **„Aus Sicherung holen…“** (unten, neben „Rückgängig“) zeigt die Kopien dieses Termins; nach Auswahl einer Kopie erscheinen die Teilnehmer, die dort stehen, im Termin aber fehlen. Wer angekreuzt wird (anfangs ist nichts angekreuzt), kommt mit Ergebnis zurück; ist seine Startnummer inzwischen vergeben, bleibt sie leer. Das geht nur, wenn eine Kopie vor dem Löschen entstanden ist: beim Öffnen und Beenden des Programms oder vor dem Löschen bei eingeschaltetem Schalter.

![Dialog „Gelöschte Teilnehmer aus Sicherung holen“: Kopie wählen, fehlende Teilnehmer ankreuzen](bilder/handbuch_aus_sicherung_holen.png)

| Button | Wirkung |
|---|---|
| **„Teilnehmer hinzufügen…“** | Öffnet die Erfassungsmaske. Die Startnummer bleibt zunächst offen (siehe unten). Beim Speichern fragt das Programm nach, wenn die Prüfung im Termin nicht angeboten wird, Geburtsdatum bzw. Wurftag in der Zukunft liegen oder der Hund am Prüfungstag jünger als 15 Monate wäre (Prüfungsordnung; nur mit Wurftag und Prüfungsdatum, beim Bearbeiten nur bei geändertem Wurftag). |
| **„Weitere Disziplin für diesen Hund…“** | Nur bei Prüfungen ab 01.01.2027 (neue PO) sichtbar, aktiv bei genau einer markierten Zeile (auch im Rechtsklickmenü). Öffnet die Erfassungsmaske „Weitere Disziplin für diesen Hund“ für eine zweite Einzeldisziplin desselben Hundes: Hundeführer, Anschrift, Verein, Hund mit Chip-Nr. und Halter sind übernommen, vorgeschlagen ist eine angebotene Einzeldisziplin, die der Hund noch nicht läuft, möglichst in derselben Leistungsklasse. Du wählst nur noch Disziplin/Leistungsklasse und Gegenstand; Startnummer, Gegenstände und „bezahlt“ beginnen leer. Bei einer Dreikampf-Zeile ist der Knopf gesperrt (Tooltip: „Nach einem Dreikampf ist keine weitere Disziplin zulässig (PO).“). |
| **„Bearbeiten…“** | Öffnet die Maske für den markierten Teilnehmer – ebenso ein Doppelklick auf die Zeile. |
| **„Löschen“** | Löscht die markierten Teilnehmer nach einer Rückfrage, inklusive Ergebnis – auch mehrere auf einmal. Die Rückfrage nennt jede Meldung mit Startnummer, Name, Hund und Prüfung (z. B. „Nr. 1: Muster, Anna mit Bello (Fläche LK 1)“, bis zu 15) und sagt: „Die zuletzt gelöschten Meldungen lassen sich bis zum Beenden mit ‚Rückgängig‘ (Strg+Z) zurückholen.“ Die Taste **Entf** in der Liste wirkt genauso. |
| **„Bezahlt umschalten“** | Setzt oder entfernt „bezahlt“ (mit Haken) sofort, ohne die Maske zu öffnen. Wirkt auf alle markierten Teilnehmer (mehrere mit Strg- oder Umschalt-Klick markieren): Sind schon alle bezahlt, wird „bezahlt“ bei allen entfernt, sonst bei allen gesetzt. |
| **„Keine Teilnahme“** | Markiert nicht erschienene Teilnehmer (siehe unten), auch mehrere auf einmal. Sind alle markierten bereits so vermerkt, heißt der Button **„Teilnahme wiederherstellen“**. |
| **„Startnummer tauschen…“** | Tauscht die Startnummern zweier Teilnehmer in einem Schritt: entweder beide Teilnehmer markieren (Strg-Klick) oder einen markieren und den Partner im Fenster wählen („OK“ geht erst nach der Wahl). Starten die beiden in verschiedenen Prüfungen, fragt das Programm vorher nach: Die Nummern liegen danach außerhalb ihrer Bereiche. Die Statuszeile bestätigt den Tausch („Nr. 1 und 21 getauscht.“). |
| **„Fehlende Startnummern vergeben…“** | Vergibt allen Teilnehmern **ohne** Startnummer die nächste freie Nummer im Bereich ihrer Prüfung, bei gesetztem „Filter Art/LK“ nur in dieser Prüfung (siehe unten). |
| **„Alle Startnummern zurücksetzen…“** | Entfernt nach einer Rückfrage die Startnummern **aller** Teilnehmer bzw. bei gesetztem „Filter Art/LK“ nur die dieser Prüfung, z. B. um sie nach geänderten Bereichen neu zu vergeben (siehe unten). Die Rückfrage nennt, wie viele davon schon Ergebnisse haben; die Ergebnisse bleiben erhalten. |
| **„Aus anderem Termin importieren…“** | Übernimmt Teilnehmer aus einem früheren Termin (siehe unten). |
| **„Teilnehmerliste einlesen (Excel/CSV)…“** | Liest eine Excel-Liste (als CSV gespeichert) ein, siehe [Kapitel 5](#5-formular-import). |
| **„Bewertungsbogen (PDF)…“** (unten neben „Ablageort öffnen“) | Erzeugt sofort den Bewertungsbogen nur für den markierten Teilnehmer. Beim Dreikampf fragt das Programm, ob der Bogen zwei Seiten oder drei Blätter (eins je Disziplin) haben soll. Steht zu einer Disziplin eine Notiz in der Datei (sie kommt über „Ergebnisse aus Web holen“ aus dem Online-Bewertungsbogen), druckt der Bogen sie klein neben der Skizze mit; längere Notizen sind gekürzt, ohne Notiz bleibt der Bogen wie gewohnt. |

**Ummeldung:** Nach der Prüfungsordnung ab 01.01.2027 ist eine Ummeldung in eine andere Leistungsklasse
spätestens 6 Tage vor der Prüfung anzuzeigen. Ändert man bei einem vorhandenen Teilnehmer die Leistungsklasse
später (auch am Prüfungstag), fragt das Programm beim Speichern „Ummeldung zu spät“ nach: „Ummeldung weniger als
6 Tage vor der Prüfung (PO 6.1). Ob sie noch angenommen wird, entscheidet die Prüfungsleitung. Trotzdem ändern?“
„Nein“ (Vorgabe) führt zurück in die Maske. Ein Wechsel von Art oder Disziplin bei gleicher Leistungsklasse und neu angelegte
Teilnehmer lösen diese Rückfrage nicht aus.

**Prüfung ändern, wenn schon Ergebnisse eingetragen sind:** Dann fragt das Programm beim Speichern „Schon bewertet“ nach.
Die eingetragenen Punkte bleiben gespeichert, gewertet wird aber nur, was zur neuen Prüfung gehört. Wird zum Beispiel aus
einem Dreikampf eine Trümmersuche, zählt nur noch das Trümmerfeld. Fehlen für die neue Prüfung noch Punkte, gilt das
Team bis dahin als nicht fertig bewertet; eine Disqualifikation oder ein Abbruch bleibt bestehen. Die Frage nennt die
Folge für das jeweilige Team. Hast du den Termin von diesem Rechner aus ins Web gestellt, steht dort auch, dass
Ergebnisse dieses Teams aus dem Web nur übernommen werden, wenn die Prüfung hier und im Web dieselbe ist. Diesen Hinweis
zeigt die Maske schon, sobald du die Prüfung änderst, auch wenn hier noch keine Ergebnisse stehen. „Nein“
(Vorgabe) führt zurück in die Maske.

### Startnummern vergeben

Am bequemsten vergibst du die Startnummern gesammelt, z. B. nach dem Einlesen der
Anmeldungen:

1. In den Veranstaltungsdaten (Reiter „Verwaltung“ → „Veranstaltungsdaten bearbeiten…“) je
   Prüfung einen **Startnummern-Bereich** eintragen (siehe [Kapitel 3](#3-termine)).
2. Im Reiter „Teilnehmer“ auf **„Fehlende Startnummern vergeben…“** klicken. Nach jedem
   Import fragt das Programm auch von selbst danach. Hat die Meldung nach dem Import eine mögliche
   Ummeldung genannt, steht diese Frage auf „Nein“ mit dem Hinweis, erst die Ummeldung zu klären und
   die Startnummern danach zu vergeben – sonst bekämen auch die doppelten Meldungen eine Nummer.

Vergeben wird nur an Teilnehmer **ohne** Nummer, sortiert nach Prüfung und darin nach Name.
Bereits vergebene Nummern bleiben unverändert, Teilnehmer mit „Keine Teilnahme“ werden
übersprungen. Wer keine Nummer bekommt (kein Bereich hinterlegt oder Bereich voll), steht in
der Meldung danach. Einzelne Nummern änderst du über „Bearbeiten…“ oder „Startnummer
tauschen…“. Startnummern gehen von 1 bis 999: Mehr als 999 Meldungen in einem Termin lassen sich
deshalb nicht vollständig nummerieren, und die Bereiche aller Prüfungen müssen zusammen in 1–999 passen
(„Bereiche automatisch festlegen“ meldet sonst, dass die Bereiche nicht passen).

Willst du **alle** Nummern neu vergeben, etwa nach geänderten Bereichen, klickst du zuerst
auf **„Alle Startnummern zurücksetzen…“** und dann auf „Fehlende Startnummern vergeben…“.
Das solltest du nur vor der Prüfung tun: Der Zeitplan richtet sich nach den Startnummern.
Ist der Termin schon im Web veröffentlicht, werden die dort erfassten Ergebnisse beim
Zurückholen über die Startnummer zugeordnet – dann nicht mehr umnummerieren, außer du holst die
Ergebnisse vorher und veröffentlichst danach neu.

Ist im **„Filter Art/LK“** eine Prüfung gewählt, wirken beide Knöpfe nur auf diese Prüfung,
z. B. nur auf „Trümmer LK 1“. Rückfrage und Meldung nennen die Prüfung dann
ausdrücklich. Die Filter „Start-Nr.“ und „Bezahlt“ haben darauf keinen Einfluss.

Unter den Knöpfen steht, in welchen Prüfungen noch Teilnehmer **ohne Startnummer** sind,
z. B. „Ohne Startnummer: DK LK 2 (1), Trümmer LK 1 (2)“. Der Hinweis zeigt immer alle
Prüfungen, auch bei gesetztem Filter, und verschwindet, sobald alle eine Nummer haben.
Teilnehmer mit „Keine Teilnahme“ zählen nicht mit.

Meldet jemand mehr als **zwei verschiedene Hunde**, erscheint darunter der Hinweis „Nach der
Prüfungsordnung darf ein Hundeführer höchstens 2 Hunde je Prüfung führen“ mit Namen und Zahl (Hundeführer
werden an Nachname und Vorname erkannt). Ist **ein Hund in mehr als einer Prüfung** gemeldet (der Dreikampf zählt
als eine Prüfung, jede ED-Disziplin als eigene), steht dort „Jeder Hund startet nur in einer Prüfung“ mit dem
Namen des Hundes. Für Prüfungen ab dem 01.01.2027 (neue Prüfungsordnung) darf ein Hund in **einem Dreikampf
oder bis zu zwei verschiedenen Einzeldisziplinen** starten, aber nicht gemischt; sonst steht dort „Je Hund sind ein
Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen erlaubt“. Das Programm sperrt nichts. Die Regel „nur eine Veranstaltung pro Tag“ kann es nicht prüfen, weil es nur diesen Termin kennt.
Der Hinweis steht fett in Warnfarbe, und die betroffenen Zeilen tragen ein Warndreieck: am Hund, wenn er zu oft
gemeldet ist, am Nachnamen, wenn jemand mehr als 2 Hunde führt (der Tooltip nennt den Grund). Erlaubte Mehrfachstarts
zeigt ein **Info-Symbol (i)** in der Akzentfarbe: am Hund, wenn derselbe Hund noch in einer anderen Prüfung startet
(Tooltip z. B. „Derselbe Hund startet auch in Fläche LK 1 (Start-Nr. 5).“), am Nachnamen, wenn jemand mehr als einen
Hund führt („Anna Muster führt 2 Hunde: Bello, Asta.“). Ob das erlaubt ist, sagt das Symbol nicht: Liegt ein Verstoß
vor, steht stattdessen das Warndreieck. Die Abschlussmeldung
nach dem Einlesen (CSV, OMA, Anmeldeformular) nennt solche neuen Fälle ebenfalls. Ist derselbe Hund in der gewählten
Prüfung schon gemeldet, fragt die Erfassungsmaske vor dem Speichern nach. Bei Prüfungen ab dem 01.01.2027 fragt sie
auch, wenn du für einen Hund Dreikampf und Einzeldisziplin mischst („Laut PO nicht zulässig“ … „Trotzdem
speichern?“, Vorgabe „Nein“); eine Meldung mit „keine Teilnahme“ zählt dabei nicht. Beim Einlesen werden solche
Meldungen mit Hinweis angelegt (siehe [Kapitel 5](#5-formular-import)). Legst du einen neuen Teilnehmer an, dessen
Hund schon in derselben Disziplin in einer anderen Leistungsklasse gemeldet ist, fragt sie „Ummeldung?“ und rät,
stattdessen die bestehende Meldung zu bearbeiten.

**Ummeldung und Startnummer:** Wechselt ein Teilnehmer beim Bearbeiten in eine andere Prüfung und passt seine
bisherige Startnummer nicht in deren Bereich, bekommt er die kleinste freie Nummer aus diesem Bereich (nur solange im
Feld noch die bisherige Nummer steht; eine von Hand eingetragene bleibt). Der Dialog zeigt die neue Nummer an („Neue
Startnummer … (bisher …)“). Erfassen die Richter schon im Browser (Termin im Web veröffentlicht),
halte die Reihenfolge ein: erst die Ergebnisse aus dem Web holen, dann die Prüfung ändern und danach neu
veröffentlichen. Denn Ergebnisse aus dem Web werden nur übernommen, wenn Startnummer und Prüfung hier und im Web gleich
sind; der Dialog sagt das ebenso. **Sag den Richtern vor dem Holen, dass sie nichts
mehr eintragen, bis der neue Termin im Web steht**, sonst fehlen diese Eintragungen ohne Meldung. Beim erneuten
Veröffentlichen entsteht auf dem Server ein zweiter Termin, in dem sie danach weiterarbeiten. Hat der Teilnehmer schon gespeicherte Ergebnisse, bleibt
seine Nummer stehen, und der Dialog sagt das. Kommt eine Ummeldung als neue Zeile einer Liste oder als neues
Anmeldeformular, nennt die Meldung nach dem Einlesen sie als mögliche Ummeldung oder doppelte Meldung – dann erst die
neu eingelesene Meldung löschen und danach die alte auf die neue Prüfung ändern. So bleibt „bezahlt“ erhalten; für die
Startnummer gilt das oben Gesagte (andernfalls fragt der Dialog beim Ändern „Schon gemeldet“).

**Platzhalter in der Chip-Nr.:** „0“, „folgt“, „unbekannt“ oder eine Nummer aus lauter gleichen Ziffern gelten als
fehlende Chip-Nr. (Hinweis „Chip-Nr. fehlt“).

**Wie das Programm denselben Hund erkennt:** Ist bei beiden Meldungen eine **Chipnummer** eingetragen
(es zählen nur die Ziffern, mindestens 8; Leerzeichen, Bindestriche oder ein vorangestelltes „Chip“ oder „Nr.“
spielen keine Rolle; eine Tätowiernummer gilt nie als Chip – erkannt an „Täto“, „Tato“, „Taeto“, „Tattoo“ oder „Tätowiernummer“ am
Anfang, auch als „Tätowier-Nr.“, „Tattoo-Nr.“, „Täto-Nr.“ oder „Tät.-Nr.“), entscheidet sie:
gleicher Chip = derselbe Hund, auch bei anderem Hundeführer oder anderer Schreibweise des Namens; verschiedene
Chips = verschiedene Hunde. Fehlt der Chip bei einer der beiden Meldungen oder steht dort nur ein Platzhalter wie
„folgt“, „0“ oder eine Nummer aus lauter gleichen Ziffern („000000000000000“), erkennt das Programm den Hund wie bisher an Hundeführer (Nachname, Vorname) und Rufname. Passt eine Meldung
ohne Chip zu mehreren Hunden mit verschiedenen Chips, ordnet das Programm sie keinem davon zu; mehrere solche
Meldungen ohne Chip mit gleichem Hundeführer und Rufname gelten untereinander als derselbe Hund. Bei „höchstens
2 Hunde je Hundeführer“ zählt eine solche nicht zuzuordnende Meldung als weiterer Hund – im Zweifel den Chip
nachtragen. Das gilt für diese
Hinweise, die Überschneidungen im Zeitplan und die Disqualifikation aller Starts eines Hundes. Ein Hund an einem
Prüfungstag **nur von einem Hundeführer** (neue PO, 6.1) wird nicht eigens geprüft: Ist derselbe Hund (gleicher
Chip) mit zwei Hundeführern gemeldet, fällt das nur auf, wenn die Meldungen zusammen nicht erlaubt sind oder sich im
Zeitplan überschneiden. Achte bei der Meldung selbst darauf. Die Disqualifikation gilt auch für eine Meldung
desselben Hundes, die auf „keine Teilnahme“ steht. Beim Einlesen (CSV, OMA, Anmeldeformular) wird ein zweiter Hund
gleichen Namens beim selben Hundeführer angenommen, wenn seine Chipnummer anders ist (die Meldung nach dem Einlesen
nennt ihn, damit ein Tippfehler im Chip auffällt); übersprungen wird nur, was nach diesen Regeln derselbe Hund in
derselben Prüfung ist.

### Nicht erschienene Teilnehmer („Keine Teilnahme“)

Erscheint ein Teilnehmer nicht, markierst du ihn und klickst auf **„Keine Teilnahme“**.
Er bleibt in der Teilnehmerliste, wird aber grau und kursiv dargestellt, und unter
„Anmerkungen“ steht „keine Teilnahme“. Seine Startnummer bleibt vergeben.

In allen weiteren Schritten kommt er nicht mehr vor: Zeitplan, Ergebniserfassung,
Auswertung (er zählt auch nicht bei „von X Startern“), Übersicht und Behältnis-Bedarf,
Bewertungsbögen, Ergebnislisten, Etiketten, Statistik, Chipnummernliste und
Leistungsrichter-Bedarf. Beim Veröffentlichen im Web wird er nicht übertragen. Markierst
du ihn erst, nachdem der Termin schon veröffentlicht ist, sehen die Richter ihn im Browser
weiter: Veröffentliche den Termin dann erneut.
Nur die **„Übersicht für Prüfungsleitung“** führt ihn weiter, mit dem Vermerk
„keine Teilnahme“, denn die Prüfungsgebühr kann trotzdem fällig sein.

Sind für den Teilnehmer schon Ergebnisse erfasst, fragt das Programm vorher nach. Die
Ergebnisse bleiben gespeichert und zählen wieder, sobald du
**„Teilnahme wiederherstellen“** klickst.

### Die Erfassungsmaske

Pflichtfelder sind mit \* markiert: **Nachname\***, **Vorname\***, **Rufname Hund\***
und die **Prüfung\***. Alle anderen Felder sind optional. Datumsfelder nehmen TT.MM.JJJJ an.

- **Prüfung:** Die Auswahl **„Prüfung\*“** enthält die im Termin angebotenen Prüfungen in der
  Schreibweise des Anmeldeformulars (z. B. „DK LK 1“, „Trümmer LK 1“) – dieselbe Schreibweise
  steht überall im Programm, in Listen, Filtern, Zeitplan, Auswertung und PDFs; ein neuer Teilnehmer
  beginnt mit der ersten. Für eine nicht angebotene Prüfung **„andere Prüfung …“** wählen: dann
  erscheinen **Art** (ED = Einzeldisziplin, DK = Dreikampf), **Leistungsklasse** (1–3) und bei ED
  die **Disziplin**. Darunter steht dann im Klartext, welche Prüfung gewählt ist und ob der Termin
  sie anbietet (grün) oder nicht (rot). Sind im Termin noch keine Prüfungen hinterlegt, gibt es
  die Auswahl nicht, und Art, Leistungsklasse und Disziplin stehen direkt da.
- **Startnummer:** Neue Teilnehmer starten mit dem Häkchen **„Startnummer steht noch nicht
  fest“**. Entfernst du es, schlägt das Programm die kleinste freie Nummer im Bereich der
  gewählten Prüfung vor. Eine bereits vergebene Nummer lehnt das Programm ab und nennt, wer sie
  hat. Liegt die Nummer außerhalb des Bereichs der Prüfung, fragt das Programm nach.
- **Halter:** Weicht der Hundeeigentümer vom Hundeführer ab, das Häkchen
  **„Halter weicht vom Hundeführer ab“** setzen – dann erscheinen die Halter-Felder.
- **Prüfungsgebühr bezahlt:** Häkchen in der Maske oder später „Bezahlt umschalten“.

### Suchgegenstände

Hinter jedem Gegenstand legst du bei **„gesucht in:“** fest, in welcher Disziplin er gesucht wird.
Das bestimmt, auf welchem Bewertungsbogen er erscheint.

**Einzeldisziplin (ED):** Es gibt nur eine Suchdisziplin und deshalb – in jeder Leistungsklasse –
genau **einen** Gegenstand. Nur **Gegenstand 1** ist eingabebereit, „gesucht in“ folgt
automatisch der gewählten Disziplin. Gegenstand 2 und 3 sind ausgeblendet; ein Hinweis unter
Gegenstand 1 sagt das. Steht in Gegenstand 1 etwas wie „Schlüsselbund, Socke“, fragt das
Programm beim Speichern nach.

![Erfassungsmaske bei ED: nur Gegenstand 1 sichtbar](bilder/handbuch_teilnehmer_dialog_ed.png)

**Dreikampf (DK):** Alle drei Felder sind frei wählbar. Mindestens nötig sind unterschiedliche
Gegenstände je Leistungsklasse:

| Leistungsklasse | Mindestens |
|---|---|
| DK LK 1 | 1 Gegenstand |
| DK LK 2 | 2 verschiedene Gegenstände |
| DK LK 3 | 3 verschiedene Gegenstände |

- Du kannst alle Gegenstände auf **„frei“** lassen – dann genügt die Mindestanzahl.
- Ordnest du Disziplinen zu, sollten alle drei Disziplinen belegt sein. Derselbe Gegenstand darf
  dafür in mehreren Feldern stehen (z. B. LK 1: dreimal „Schlüsselbund“, je mit einer anderen
  Disziplin).
- Jede Disziplin darf nur **einem** Feld zugeordnet sein, sonst erscheint
  „Gegenstand-Zuordnung doppelt vergeben“.

![Erfassungsmaske bei DK mit drei zugeordneten Gegenständen](bilder/handbuch_teilnehmer_dialog_dk.png)

### Spalte „Anmerkungen“

Die Spalte zeigt, ob für die Prüfung noch etwas fehlt. **Warnungen** (orange, fett, mit Warndreieck)
solltest du vor dem Prüfungstag beheben; **Hinweise** (klein) sind nur Erinnerungen.

| Meldung | Art | Bedeutung |
|---|---|---|
| Chip-Nr. fehlt | Warnung (orange) | Keine Chipnummer eingetragen – wird am Prüfungstag zur Identifizierung gebraucht. |
| Gegenstand noch offen | Hinweis (grau) | ED ohne Gegenstand. Kann bis zum Prüfungstag nachgetragen werden. |
| Gegenstände noch offen | Hinweis (grau) | DK mit weniger verschiedenen Gegenständen als die Mindestanzahl. Kann bis zum Prüfungstag nachgetragen werden. |
| Gegenstände den Suchdisziplinen nicht vollständig zugeordnet | Hinweis | DK: Die Zuordnung ist begonnen, deckt aber nicht alle drei Disziplinen ab. |
| Gegenstand der Suchdisziplin nicht zugeordnet | Hinweis | ED (ältere Daten oder Anmelde-PDFs, die mit einer älteren Programmversion eingelesen wurden): Gegenstand ohne Zuordnung. Einmal öffnen und speichern behebt das. |
| Bei ED ist nur ein Gegenstand vorgesehen | Hinweis | ED mit mehreren Gegenständen, z. B. aus älteren Daten. Beim nächsten Speichern fragt das Programm nach, bevor es die überzähligen entfernt. |
| keine Teilnahme | Vermerk | Teilnehmer ist als nicht erschienen markiert, die ganze Zeile ist grau (siehe oben). Weitere Meldungen stehen dahinter. |

### Teilnehmer aus einem früheren Termin übernehmen

**„Aus anderem Termin importieren…“** zeigt die übrigen Termine zur Auswahl und darunter deren
Teilnehmer mit Häkchen (**„Alle auswählen“** / **„Keine auswählen“**). Übernommen werden nur die
**Stammdaten** einschließlich Art, Leistungsklasse und Disziplin – nicht Startnummer,
Gegenstände, Bezahlt-Status und Ergebnis. Es gibt keine Dublettenprüfung: Wer schon im Termin
steht, wird bei erneutem Import ein zweites Mal angelegt. Teilnehmer in Prüfungen, die der neue
Termin nicht anbietet, werden trotzdem übernommen; die Meldung danach nennt sie, damit du die
Leistungsklasse mit „Bearbeiten…“ anpassen kannst.

Die Meldung nach einem Import beginnt mit dem Zählstand, z. B. „12 Zeilen gelesen, 11 Meldungen angelegt.“
(CSV und OMA), „4 Formulare gelesen, 5 Meldungen angelegt.“ (Anmeldeformulare; ein Formular mit zwei
Einzeldisziplinen ergibt zwei Meldungen) bzw. „3 Meldungen gewählt, 3 Meldungen angelegt.“ (aus einem anderen
Termin). Unter **„Angelegt:“** stehen die neuen Meldungen je Hund, z. B. „Bello (Anna Muster): Trümmer LK 2,
Fläche LK 2“. Ein abgelehntes Anmeldeformular nennt neben dem Dateinamen Hund und Hundeführer, z. B.
„anmeldung.pdf – Bello (Anna Muster): …“, damit du weißt, bei wem du nachfragen musst.

Meldungen nach einem Import oder der Startnummernvergabe zeigen je Liste höchstens 15 Namen; die
vollständige Liste steht unter **„Details“**. Wurden beim Import Meldungen abgelehnt oder
übersprungen, legt **„Meldung kopieren und schließen“** die ganze Meldung samt vollständiger Listen
in die Zwischenablage (z. B. zum Einfügen in eine E-Mail); die Meldung sagt dann auch, was zu tun ist –
unter jeder abgelehnten Meldung steht ein Rat passend zum Grund (z. B. bei zwei angekreuzten
Prüfungen: je Prüfung ein eigenes Formular oder von Hand anlegen).
Auch nach „OK“ bleibt das Ergebnis des letzten Imports im Reiter **„Formular-Import“** unter
**„Letzter Import“** stehen (mit Uhrzeit und Knopf **„Kopieren“**), bis zum nächsten Import oder
Terminwechsel. Nach einem Import fragt das Programm
nur dann nach der Startnummernvergabe, wenn neue Teilnehmer ohne Nummer dazugekommen sind. Hat die Meldung eine
mögliche Ummeldung genannt, steht die Frage auf „Nein“: erst die Ummeldung klären, dann die Startnummern vergeben
(siehe [Startnummern vergeben](#startnummern-vergeben)).

## 5. Formular-Import

![Reiter „Formular-Import“](bilder/handbuch_formular_import.png)

Der Reiter zeigt drei Wege, Teilnehmer einzulesen – jeweils mit kurzer Erklärung (nach einem
Import steht dazu das Ergebnis unter **„Letzter Import“**, siehe oben):
**1. Ausgefüllte Anmeldeformulare (PDF)**, **2. Teilnehmerliste aus Excel (CSV-Datei)** und
**3. Meldungen aus der OMA**. Darunter lässt sich der Weg **über ein KI-System** (Foto, Scan,
Word) aufklappen. Nach jedem Import fragt das Programm, ob es fehlende Startnummern gleich
vergeben soll (siehe [Kapitel 4](#4-teilnehmer)).

### Ausfüllbares Anmeldeformular (PDF) – empfohlen

Importieren lässt sich **nur das Anmeldeformular, das dieses Programm selbst erzeugt** (Reiter
„Ausdrucke/Export“ → „Anmeldeformular (PDF)…“), und zwar aus **demselben Termin**, in den du importierst.
Nur dieses PDF enthält die Formularfelder, die der Import ausliest. So sieht es aus – Titel
„Anmeldung zur Prüfung (VDH PO-SHS)“, Kopf mit den Termindaten, ohne Vereins- oder Verbandslogos,
ankreuzbar nur die angebotenen Prüfungen:

![Vom Programm erzeugtes Anmeldeformular (Ausschnitt)](bilder/handbuch_anmeldeformular.png)

Das leere Formular erzeugst du auch gleich hier im Reiter über **„Leeres Anmeldeformular (PDF)…“**, ohne in den Reiter „Ausdrucke/Export“ zu wechseln.

**Nicht** importieren lassen sich: das frühere Word-Anmeldeformular (auch nicht als PDF
gespeichert), Scans und Fotos, ausgedruckte und von Hand ausgefüllte Formulare sowie ein
Formular, das über „Drucken → Als PDF speichern“ weitergegeben wurde – dabei gehen die
Formularfelder verloren. Für diese Fälle gibt es den Weg [per KI](#per-ki-foto-scan-word) weiter
unten.

**Schritt für Schritt:**

1. **Termin vorbereiten:** Im Reiter „Verwaltung“ unter „Veranstaltungsdaten bearbeiten…“
   Verband, Meldestelle und die **angebotenen Prüfungen** eintragen.
2. **Formular erzeugen:** Im Reiter „Ausdrucke/Export“ mit **„Anmeldeformular (PDF)…“** das PDF
   speichern und mit der Ausschreibung an die Teilnehmer verschicken. Veranstalter, Verband,
   Meldestelle, Datum und Ort sind eingedruckt. Die Angaben zur Person stehen unter der
   Überschrift „Hundeführer“; unterschrieben wird unter anderem die Erklärung „Ich akzeptiere die
   derzeit gültige Prüfungsordnung Spürhundsport des VDH.“ Ab der Prüfungsordnung 2027 erklärt das
   Formular bei den Gegenständen, welches Feld wofür gilt: „Je Einzeldisziplin ein Gegenstand; zwei
   Einzeldisziplinen derselben LK: 1. Feld für die obere, 2. Feld für die untere.“ und „Dreikampf:
   LK 1 ein Gegenstand für alle drei Disziplinen (nur das 1. Feld), LK 2 zwei, LK 3 drei Gegenstände.“
3. **Ausfüllen lassen:** Die Teilnehmer füllen das PDF am Rechner aus (Adobe Acrobat Reader,
   Browser wie Edge/Chrome/Firefox o. Ä.), kreuzen **genau eine** Prüfung an (ab der Prüfungsordnung
   2027 auch **zwei verschiedene Einzeldisziplinen**, siehe unten), **speichern** es
   (nicht „Drucken → Als PDF“) und schicken die Datei zurück.
4. **Einlesen:** Hier im Reiter „Formular-Import“ mit **„Anmeldeformulare (PDF)
   importieren…“** die zurückgeschickten Dateien auswählen – mehrere auf einmal sind möglich.
   Danach erscheint eine Übersicht: importiert, bereits vorhanden, nicht importiert (mit Grund).

- **Bis 31.12.2026 je Formular genau eine Prüfung.** Sind mehrere oder keine angekreuzt, wird das
  Formular nicht übernommen und im Ergebnis mit Grund aufgeführt (für Prüfungen ab 2027 siehe den
  nächsten Punkt).
- **Ab der Prüfungsordnung 2027 (Prüfungsdatum ab 01.01.2027):** Ein Hund darf einen Dreikampf oder
  bis zu zwei verschiedene Einzeldisziplinen laufen. Das Formular sagt das neben „Bitte ankreuzen!“.
  Sind genau **zwei verschiedene Einzeldisziplinen** angekreuzt, legt der Import **zwei Teilnehmer**
  an. Erste Disziplin ist die, die im Formular weiter oben steht. Die Gegenstände: in derselben
  Leistungsklasse der erste ausgefüllte an die erste, der zweite an die zweite Disziplin; in
  verschiedenen Leistungsklassen bekommt jede Disziplin den ersten Gegenstand aus ihrem eigenen
  LK-Block. Dafür hat **LK 1 ab 2027 zwei Gegenstandsfelder** (beim Dreikampf LK 1 zählt nur der
  erste ausgefüllte Gegenstand, ein weiterer wird als „nicht übernommen“ genannt). Fehlt ein Gegenstand, steht im Ergebnis „kein Gegenstand für … angegeben – bitte
  nachtragen“. Ist eine der beiden Meldungen schon vorhanden, wird nur die andere angelegt; ist
  eine der beiden Prüfungen nicht angeboten, wird keine übernommen. Sind genau **ein Dreikampf und eine
  Einzeldisziplin** angekreuzt (laut Prüfungsordnung nicht zulässig), legt der Import trotzdem beide Meldungen
  an, wie der CSV-Import, und warnt: „… laut Prüfungsordnung nicht zulässig (…). Übernommen wie angekreuzt:
  bitte mit dem Teilnehmer klären und eine überzählige Meldung im Reiter „Teilnehmer“ löschen“. Die
  Gegenstände ordnet er dann keiner Meldung zu; ein eigener Hinweis nennt sie zum Nachtragen. Zwei
  Dreikämpfe, drei Kreuze oder dieselbe Disziplin zweimal werden weiter abgelehnt. Für Prüfungen bis
  31.12.2026 bleibt jedes Formular mit mehreren Kreuzen abgelehnt.
- **Nur Prüfungen dieses Termins.** Ist eine Prüfung angekreuzt, die der geöffnete Termin nicht
  anbietet (z. B. ein Formular vom Vorjahr oder der falsche Termin geöffnet), wird das Formular
  abgelehnt. Kläre das dann mit dem Teilnehmer – nur wenn die Prüfung tatsächlich angeboten
  werden soll, ergänzt du sie im Reiter „Verwaltung“ → „Veranstaltungsdaten bearbeiten…“.
- **Datumsangaben** (Wurfdatum, Tollwutimpfung) müssen als TT.MM.JJJJ, die Größe als ganze Zahl
  (z. B. „45“ oder „45 cm“) eingetragen sein. Sonst wird das ganze Formular mit Grund abgelehnt –
  dann den Teilnehmer um Korrektur bitten oder ihn im Reiter „Teilnehmer“ von Hand anlegen.
  Ebenso abgelehnt wird ein Formular, bei dem Vorname, Name oder Rufname des Hundes fehlt oder
  Hündin und Rüde beide angekreuzt sind.
- **Übernommen:** alle Angaben zu Teilnehmer, abweichendem Hundeeigentümer und Hund sowie die
  Gegenstände der angekreuzten Leistungsklasse (beim Dreikampf ohne Zuordnung zu einer Disziplin,
  bei einer Einzeldisziplin gleich dieser zugeordnet). Bei einer
  **Einzeldisziplin** gibt es nur einen Gegenstand: Übernommen wird der erste ausgefüllte,
  weitere nennt die Übersicht nach dem Import als „nicht übernommen“. Das Formular weist
  darauf auch selbst hin. Die Nummer landet in der Chip-Nr.; ist Täto-Nr. und nicht zugleich
  Chip-Nr. angekreuzt, steht dort „Täto …“. Sind beide angekreuzt, gilt die Nummer als Chip-Nr.;
  die Übersicht nach dem Import nennt das, damit du es prüfen kannst.
- **Nicht übernommen:** die Angabe „18. Lebensjahr vollendet“ und das Datum neben der
  Unterschrift. Startnummer und Bezahlt-Status trägst du wie gewohnt im Reiter „Teilnehmer“ nach.
- **Erneuter Import:** Eine Meldung mit gleichem Namen, Hund, Art, Leistungsklasse und Disziplin
  wird nicht noch einmal angelegt.

### Teilnehmerliste aus Excel übernehmen

Eine Liste mit einer Zeile je Teilnehmer – z. B. vom Schriftführer – liest du mit
**„Teilnehmerliste einlesen (Excel/CSV)…“** ein (Abschnitt 2 im Reiter „Formular-Import“; denselben
Knopf gibt es auch im Reiter „Teilnehmer“).

1. **„Leere Vorlage (CSV) speichern…“** klicken – die Datei enthält die passenden
   Spaltenüberschriften (nachname, vorname, rufname_hund, art, stufe, disziplin, …).
2. Die Vorlage in Excel öffnen, je Teilnehmer eine Zeile ausfüllen und wieder **als CSV**
   speichern („CSV UTF-8“ oder „CSV (Trennzeichen-getrennt)“ – beides wird erkannt).
3. Die Datei mit **„Teilnehmerliste einlesen (Excel/CSV)…“** auswählen.

Pflicht sind Nachname, Vorname, Rufname des Hundes, Art (ED oder DK), Leistungsklasse (1–3) und
bei ED die Disziplin (Trümmerfeld, Flächensuche oder Behältnisstrecke; auch die Wörter des Anmeldeformulars
„Trümmer“, „Fläche“ und „Behältnisse“ gehen). Für die Art gehen auch „Dreikampf“ und „Einzeldisziplin“, für die
Leistungsklasse auch „LK 2“ oder „Leistungsklasse 2“.

**Grenzen beim Einlesen:** Listen (CSV, OMA) dürfen höchstens 2 MB, ausgefüllte Anmeldeformulare
(PDF) höchstens 5 MB groß sein; größere Dateien werden mit einer Meldung abgelehnt. Textfelder haben
Höchstlängen (Namen 100, übrige Texte 200, E-Mail 254, Nummern 40 Zeichen; Schulterhöhe 1 bis
100 cm). Eine Zeile mit einem zu langen Wert wird mit dem Feldnamen als Fehler gemeldet, der Rest der
Datei wird importiert. Dasselbe gilt für Eingaben im Teilnehmer-Dialog und für Veranstaltungsdaten.

**Wichtig bei Excel:** Excel zeigt lange Nummern als „2,76E+14“ und entfernt führende Nullen –
beim Speichern sind die Ziffern dann verloren. Formatiere die Spalten `chip_nr`, `plz`,
`telefon` und `mitgliedsnummer` deshalb **vor dem Ausfüllen als „Text“** (Spalte markieren →
rechte Maustaste → Zellen formatieren → Text). Erkennt der Import solche Werte, übernimmt er die
Zeile trotzdem und nennt sie in der Meldung, damit du sie prüfen kannst. Fehlen in der Datei die
nötigen Spalten (z. B. andere Überschriften), bricht der Import mit einem Hinweis ab. Eine mit
**„Teilnehmerliste speichern (CSV, für Excel)…“** (Reiter „Ausdrucke/Export“) gespeicherte Liste lässt sich ebenso
wieder einlesen.

### Per KI (Foto, Scan, Word)

Ausgefüllte Meldeformulare (PDF, Word oder Foto/Scan) lassen sich mit einem KI-Assistenten
(z. B. Claude oder ChatGPT) in eine CSV-Datei umwandeln. Dazu im Reiter „Formular-Import“ unten
**„Andere Meldeformulare (Foto, Scan, Word) über ein KI-System einlesen“** aufklappen:

1. **„Prompt kopieren“** klicken.
2. Im KI-Assistenten den Prompt einfügen und die Meldeformulare anhängen.
3. Die erzeugte CSV-Datei speichern und mit **„Teilnehmerliste einlesen (Excel/CSV)…“** einlesen.

Für beide CSV-Wege gilt: Jede Zeile wird ein neuer Teilnehmer – außer er ist schon gemeldet (gleicher Name, Hund,
Art, Leistungsklasse und Disziplin; dann wird er übersprungen und genannt). Startnummer, Gegenstände und Bezahlt-Status
sind nicht enthalten, diese trägst du danach im Reiter „Teilnehmer“ nach (die Meldung nach dem Import
erinnert an die Gegenstände; bis dahin steht in der Spalte „Anmerkungen“ grau „Gegenstand noch offen“). Fehlerhafte Zeilen werden übersprungen und nach
dem Import mit Zeilennummer und Grund aufgelistet, z. B. fehlende Pflichtangaben, Art nicht
ED/DK, Leistungsklasse nicht 1–3, ED ohne gültige Disziplin oder ein ungültiges Datum. Wie beim
PDF-Import werden auch Zeilen mit einer Prüfung abgelehnt, die der Termin nicht anbietet. Sind im
Termin noch gar keine angebotenen Prüfungen hinterlegt, wird das nicht geprüft – darauf weist
die Meldung nach dem Import hin. Komma oder Semikolon als Trennzeichen sowie UTF-8- und
Windows-Kodierung (wie von Excel gespeichert) werden erkannt.

> **Datenschutz:** Beim Import per KI gehen die Meldeformulare an den gewählten KI-Anbieter.
> Kläre vorher, ob das für deinen Verein in Ordnung ist. Das Programm selbst sendet nichts.

### Ausprobieren mit Beispieldaten

Um das Programm vor dem ersten echten Termin gefahrlos zu testen, gibt es eine Beispieldatei
mit 20 frei erfundenen Teilnehmern (Einzeldisziplin in allen Leistungsklassen und Disziplinen
sowie Dreikampf):
[beispiel_teilnehmer.csv](https://mbruver-source.github.io/SHS/beispiel_teilnehmer.csv)
(im Browser ggf. mit Rechtsklick → „Ziel speichern unter…“ herunterladen).

1. Einen neuen Test-Termin anlegen (siehe [Kapitel 3](#3-termine)) und dabei alle
   „Angebotenen Prüfungen“ ankreuzen (oder keine) – sonst werden Teilnehmer in nicht
   angebotenen Prüfungen beim Einlesen abgelehnt.
2. Im Reiter „Formular-Import“ mit **„Teilnehmerliste einlesen (Excel/CSV)…“** die Beispieldatei einlesen – alle 20
   Teilnehmer werden übernommen.
3. Startnummern vergeben – die CSV enthält sie nicht: nach dem Import die Frage „Jetzt
   vergeben?“ mit Ja beantworten (dafür vorher Startnummern-Bereiche eintragen, siehe oben)
   oder einzeln über **„Bearbeiten…“**. Gegenstände bei Bedarf ebenfalls über „Bearbeiten…“.
4. Danach lassen sich Zeitplan, Ergebniserfassung, Auswertung und PDF-Ausgaben ausprobieren.

Den Test-Termin danach im Startbildschirm wieder löschen. Solange er geöffnet ist, lässt er
sich nicht löschen – vorher einen anderen Termin öffnen oder das Programm neu starten.

### Meldungen aus der OMA übernehmen

Den Meldungs-Export der OMA (Online-Meldeannahme, Datei „OMA-ExportGeneric_Spürhundesport…“)
liest du ohne KI direkt mit **„OMA-Export importieren…“** ein. Jede Zeile wird ein Teilnehmer.

- **Übernommen:** Vorname, Nachname, Geburtsdatum, E-Mail, Verein, Verband, Mitgliedsnummer
  des Hundeführers. Dazu Rufname, Zwingername, Rasse, Geschlecht, Wurftag, Chipnummer und
  LU-Nr. des Hundes sowie Leistungsklasse und Disziplin. Aus „LK2 Behältnissuche“ wird z. B.
  ED, LK2, Behältnisstrecke, aus „LK1 Dreikampf“ wird DK, LK1.
- Ist beim Hundeführer kein Verband angegeben, wird der Verband des Leistungshefts genommen.
- Wie beim PDF- und CSV-Import werden Meldungen für Prüfungen, die der Termin nicht anbietet,
  nicht übernommen und mit Grund aufgelistet.
- **Nicht übernommen:** Anrede, Land, Zuchtbuchnummer und die Meldungsangaben (Status,
  Mannschaft, Bezahlt, Startgeld, Kommentar). Startnummer, Gegenstände und Bezahlt-Status
  trägst du wie gewohnt im Reiter „Teilnehmer“ nach.
- **Erneuter Import:** Eine Meldung mit gleichem Namen, Hund, Art, Leistungsklasse und Disziplin
  wird nicht noch einmal angelegt. Du kannst also einen späteren Export mit Nachmeldungen
  einfach erneut einlesen.
- Da die LU-Nr. im Halter-Block gespeichert wird, ist im Teilnehmer-Dialog bei importierten
  Meldungen „Halter weicht ab“ angehakt. Das ist kein Fehler.

## 6. Zeitplan

![Reiter „Zeitplan“ mit zwei Richtern](bilder/handbuch_zeitplan.png)

Der Zeitplan hat eine Spalte je Richter. Bei wenigen Richtern werden die Spalten breiter und nutzen
den freien Platz; bei vielen Richtern lässt sich seitlich blättern. **„Groß anzeigen“** oben rechts
in einer Spalte zeigt nur diesen Richter über die ganze Breite, zum Ansehen und Einrichten (praktisch
bei großer Schrift oder vielen Richtern); **„Alle Richter zeigen“** führt zurück.

1. **„Zeitplan-Start (HH:MM)“** eintragen und **„Startzeit speichern“**.
2. Die beim Termin eingetragenen Richter 1–5 erscheinen beim ersten Öffnen automatisch als
   Spalten. Weitere Spalten mit **„Richter hinzufügen“** anlegen (das Programm fragt gleich nach
   dem Namen; leer gelassen heißt die Spalte „Richter N“), mit **„Umbenennen…“** umbenennen,
   mit ◀ ▶ verschieben.
3. Entweder **„Automatisch verteilen…“** für einen ausgewogenen Vorschlag – das **ersetzt** einen
   bereits vorhandenen Plan aller Richter (der Dialog sagt es dann). Im selben Dialog lässt sich
   eine **Mittagspause** (Uhrzeit, Dauer) gleich mit einplanen; beim erneuten Verteilen ist sie
   vorbelegt, auch wenn sie beim letzten Mal nirgends in den Plan kam, weil alle Richter vorher fertig
   waren (eine von Hand entfernte Mittagspause kommt dagegen nicht zurück). Danach bestätigt das Programm ausdrücklich, dass alle Prüfungen eingeplant sind
   und es keine Überschneidungen gibt („Alle 4 Prüfungen mit 7 Teilnehmern sind eingeplant, und es
   gibt keine Überschneidungen.“; der Dreikampf zählt dabei als eine Prüfung), oder nennt, was noch zu prüfen ist – oder von Hand je Richter
   **„Prüfungsblock hinzufügen…“** (Art, Leistungsklasse, Disziplin, Dauer je Teilnehmer) und
   **„Pause hinzufügen…“**. Der Vorschlag setzt Dreikampf-Teams nie gleichzeitig bei zwei
   Richtern an und hält zwischen ihren Disziplinen den **„Mindestabstand Team“** ein (Feld oben,
   Vorgabe 10 Min.). Dazu beginnen die Dreikampf-Blöcke einer Leistungsklasse mit verschiedenen
   Teams; nur wenn es nicht anders geht, fügt er eine Pause **„Wartezeit (DK)“** ein. Ab der
   Prüfungsordnung 2027 gilt das ebenso für einen Hund, der in zwei Einzeldisziplinen gemeldet ist:
   Seine beiden Starts liegen nicht gleichzeitig und halten den Mindestabstand ein, notfalls mit einer
   Pause **„Wartezeit“**.
4. Reihenfolge mit **„Hoch“** / **„Runter“** anpassen, Dauer mit **„Bearbeiten…“** ändern.
   Start- und Endzeiten rechnet das Programm selbst. Jeder Prüfungsblock hat in der Liste eine
   fette Kopfzeile (Teilnehmerzahl und Zeitraum), die Teams stehen eingerückt darunter –
   „Hoch“, „Runter“ und „Entfernen“ wirken immer auf den ganzen Block.
   **„Pause hinzufügen…“** fügt die Pause nach der markierten Zeile ein (ohne Markierung am
   Ende). Mit **„Bei allen Richtern einfügen, um …“** entsteht dieselbe Pause, z. B. die
   Mittagspause, bei allen Richtern auf einmal – je Richter vor dem ersten Block ab dieser
   Uhrzeit, ein gerade laufender Block wird nicht geteilt. Ist ein Richter vor dieser Uhrzeit
   schon fertig, bekommt er keine Pause; das Programm nennt dann für jeden Richter die
   tatsächliche Zeit bzw. „keine Pause“.
   **Feste Pause:** Mit dem Haken **„genau um diese Uhrzeit beginnen“** (im Pause-Dialog und bei
   „Automatisch verteilen…“) beginnt die Pause genau zur Uhrzeit, z. B. um 12:00. Ein Block, der
   erst kurz vorher (weniger als 15 Minuten) begonnen hätte, rückt dafür als Ganzes hinter die
   Pause – davor bleibt eine Lücke. Ein Block, der schon länger läuft, wird nicht geteilt; die
   Pause folgt dann direkt danach. In der Liste steht bei der Pause „(fest um 12:00 Uhr)“. Die
   feste Uhrzeit bleibt beim Bearbeiten und Verschieben erhalten – schiebt man die Pause weiter nach
   vorn, entsteht davor entsprechend eine größere Lücke. Soll sie wieder normal anschließen, die
   Pause entfernen und neu anlegen.
5. Blöcke und Pausen lassen sich auch **mit der Maus ziehen**: Der gezogene Eintrag übernimmt die Stelle, auf die du ihn fallen lässt. **„Zeitplan (PDF)…“** erzeugt eine Seite je Richter; Richter ohne Einträge fehlen darin. **„Ablageort öffnen“** daneben zeigt den Ordner der Datei.

Die Seitenleiste **„Offene Starts“** zeigt je Art/Leistungsklasse/Disziplin, ob schon ein Block
existiert (grün mit Haken) oder noch fehlt (rot mit Kreuz, „noch offen“).

**Überschneidungen:** Steht ein Team gleichzeitig oder mit weniger als dem Mindestabstand an zwei
Stellen – etwa nach dem Verschieben von Hand –, sind die betroffenen Zeilen rot mit Warndreieck markiert
(der Tooltip nennt die andere Stelle), und oben in der Seitenleiste steht
**„Überschneidungen“** (mit Warndreieck) mit allen betroffenen Teams. Vor dem Zeitplan-PDF fragt das Programm
dann nach. Beheben lässt sich das durch Verschieben der Blöcke, eine Pause oder erneutes
„Automatisch verteilen…“. Ab der Prüfungsordnung 2027 gilt das auch für einen Hund, der in zwei
Einzeldisziplinen gemeldet ist: Seine beiden Starts dürfen sich ebenfalls nicht überschneiden, und
„Automatisch verteilen…“ zieht sie auseinander. Auch ein **Hundeführer mit zwei Hunden** kann nicht
gleichzeitig bei zwei Richtern stehen (alte und neue PO): Solche Starts sind ebenfalls rot markiert
(„gleicher Hundeführer“), und „Automatisch verteilen…“ legt sie nacheinander, notfalls mit einer Wartezeit.
Einen Mindestabstand gibt es dafür nicht.

> **Suchzeiten:** Nach der Prüfungsordnung ab 01.01.2027 dauert die Suche in allen Disziplinen in LK 1
> 5 Minuten, in LK 2 6 Minuten und in LK 3 7 Minuten. Die **Dauer je Teilnehmer** im Prüfungsblock enthält
> zusätzlich Anmeldung, Wechsel und Bewertung; das Programm lässt sie bewusst frei (Vorgabe 10 Minuten).

> **Freitagsprüfungen:** Nach der Prüfungsordnung ab 01.01.2027 gibt es eine Prüfung am Freitag nur
> zusammen mit einer am Samstag; sie beginnt frühestens um 12:00 Uhr und hat nur die halbe
> Teilnehmerzahl. Liegt der Termin auf einem Freitag und beginnt der Zeitplan vor 12:00 Uhr, steht
> über den Richter-Spalten in Warnfarbe „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr.“
> **„Automatisch verteilen…“** plant trotzdem ab der eingestellten Startzeit, nennt den Verstoß aber in der Meldung
> danach („Freitagsprüfung: Der Plan beginnt um 09:00 Uhr, laut Prüfungsordnung (PO 8.2) frühestens um 12:00 Uhr.
> Bitte die Startzeit oben ändern und neu verteilen.“); die Startzeit hebt das Programm nicht selbst an.
> Spielt die Demoprüfung an einem Freitag ab 2027, beginnt ihr Zeitplan deshalb um 12:00 Uhr.
> Das Programm sperrt nichts; Samstag und Teilnehmerzahl prüft es nicht.

> **Läufige Hündinnen:** Nach der Prüfungsordnung werden läufige Hündinnen am Ende des Prüfungstags geführt.
> Das Programm kennt „läufig“ nicht und prüft es nicht. Innerhalb eines Blocks starten die Teams in der Reihenfolge
> der Startnummern, außer wenn ein Hund mehrere Starts hat (die drei Disziplinen eines Dreikampfs oder ab 2027 zwei
> Einzeldisziplinen) oder ein Hundeführer zwei Hunde führt: Damit sich diese Starts nicht überschneiden, lässt „Automatisch verteilen…“ einen
> Block dann mit einem späteren Team beginnen und hängt die ersten Nummern hinten an (z. B. 62, 63, 61). Läufigen
> Hündinnen daher die letzte Startnummer ihrer Prüfung geben (Startnummern lassen sich im Reiter „Teilnehmer“
> tauschen), im Zeitplan nachsehen, ob sie dort wirklich zuletzt steht, oder die Reihenfolge mit den Richtern absprechen. Ab dem 01.01.2027 muss die
> Läufigkeit außerdem spätestens vor Beginn der Veranstaltung dem Prüfungsleiter gemeldet werden (neue PO, 6.5).

> **Wichtig zu „Entfernen“:** Ein Prüfungsblock merkt sich nur Art, Leistungsklasse, Disziplin
> und Dauer. Wer darin geprüft wird, ergibt sich jedes Mal neu aus der Teilnehmerliste.
> „Entfernen“ löscht deshalb immer den **ganzen Block** (nach einer Rückfrage). Fällt ein Teilnehmer aus, ihn im
> Reiter „Teilnehmer“ mit **„Keine Teilnahme“** markieren (siehe Kapitel 4) – nicht löschen.
> Der Zeitplan passt sich von selbst an.

## 7. Ergebniserfassung

![Reiter „Ergebniserfassung“ mit einer ungespeicherten, gelben Zeile](bilder/handbuch_ergebniserfassung.png)

> **Ergebnisse im Web erfassen lassen?** Die Knöpfe dafür stehen im Reiter **„Datensicherung“**,
> Gruppe **„Web-Version“** (siehe [Kapitel 12](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen));
> darauf weist auch der Hinweis über der Tabelle hin.

Eine Zeile je Teilnehmer, bei DK alle drei Disziplinen nebeneinander. Die Filter **„Art/LK“**, **„Start-Nr.“** und **„Suche“** (Name oder Hund) blenden Zeilen nur aus; **„Bewertungsbogen (PDF)…“** (auch im Rechtsklickmenü) erzeugt den Bogen der aktuellen Zeile. Je Disziplin trägst du
**Suche (0-60)** und **Anzeige (0-40)** ein. Bei ED sind die anderen Disziplinen mit „–“
gesperrt.

- **Gelbe Zeilen** mit Warnzeichen und „nicht gespeichert“ enthalten Änderungen, die noch nicht gesichert sind.
- **„Alle Ergebnisse speichern“** sichert alle Änderungen auf einmal und meldet, wie viele
  Teilnehmer gespeichert wurden. Speichere am Prüfungstag regelmäßig.
- Nach dem Speichern zeigt die Spalte **Status** einen Haken: grün mit „gespeichert“ bei einem
  normalen Ergebnis, dunkel mit „disqualifiziert“ bzw. „Abbruch“ bei Disqualifikation oder Abbruch.
  Den Abbruchgrund zeigt die Spalte „Abbruch“ daneben; mit der Maus auf dem Status steht alles
  zusammen, z. B. „gespeichert: Abbruch: Verletzung Hund“.
- Ein Wert über dem Höchstwert (z. B. 65 bei der Suche) bekommt schon beim Tippen einen **roten
  Rahmen** mit dem Hinweis „Höchstens 60 Punkte“; nach dem Übernehmen steht unter den
  Knöpfen in Rot, bei wem was zu korrigieren ist („… bitte beim Richter nachfragen und korrigieren“).
  So wird die Zeile nicht gespeichert; die Meldung beim Speichern rät ebenfalls, beim Richter
  nachzufragen und den richtigen Wert einzutragen, denn meist steht der Wert schon so auf dem Zettel.
- Ein **Komma**, ein Buchstabe oder eine dritte Ziffer wird nicht angenommen (nur ganze Punkte).
  Die Eingabe in dieser Zelle wird dann **nicht übernommen**, der bisherige Wert bleibt, und
  der orange Hinweis nennt den Grund. Zum Korrigieren die Zelle leeren oder **Esc** drücken und
  die Zahl neu eingeben.
- Suche **und** Anzeige gehören zusammen. Ist nur eine der beiden Zellen ausgefüllt, wird die
  Zeile nicht gespeichert: „Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“
- **Ergebnis entfernen:** beide Zellen leeren und speichern.
- **„Disqualifiziert“** ist eine Auswahlliste (Klick oder Leertaste klappt sie auf): **nicht
  disqualifiziert**, **disqualifiziert (ohne Grund)** oder ein Grund laut PO (**Mangelhafte
  Sozialverträglichkeit**, **Unsportliches Verhalten des Hundeführers**). Ist die Spalte zu schmal für den
  ganzen Grund, zeigt die Zelle die Kurzform „Sozialverträglichkeit“ bzw. „Unsportliches Verhalten“ (bei sehr
  wenig Platz „Unsportlich“); der
  volle Grund steht im Tooltip. Bei schmalem Fenster gehen dabei die Spaltenköpfe der Punkte vor: Die Zellen
  „Disqualifiziert“ und „Abbruch“ zeigen dann die Kurzform; den vollen Wortlaut zeigen sie erst bei großem
  Fenster (etwa Full HD, maximiert). Jede Disqualifikation leert und sperrt die Punktezellen (sie erscheinen dann
  als abgesetzte Fläche ohne Rahmen); **Entf** nimmt sie zurück. Stehen in der Zeile schon Punkte, fragt
  das Programm vorher (Vorgabe „Nein“): „Die eingetragenen Punkte (…) werden bei einer Disqualifikation
  nicht gewertet. Nimmst du die Disqualifikation zurück, zählen sie wieder. Disqualifizieren?“
- **„Abbruch“** ist eine Auswahlliste mit dem Grund laut Prüfungsordnung: **Ungehorsam**,
  **Verletzung Hund**, **Krankheit** oder **Verletzung HF** (Hundeführer). Die Punktezellen bleiben
  dabei offen, denn es gilt eine **Teilbewertung**: Trag die Punkte der fertigen Disziplinen ein
  und bei Verletzung oder Krankheit auch die der abgebrochenen bis zum Abbruch (Suche und Anzeige
  gehören auch hier zusammen, fehlt ein Teil, trag 0 ein). Bei Ungehorsam
  entfallen bei Prüfungen bis Ende 2026 die Punkte der laufenden Disziplin, lass sie also leer. Ausgewertet wird die Summe der
  eingetragenen Punkte mit dem Eintrag laut PO (z. B. „Abbruch wegen Verletzung des Hundes“), nie
  bestanden und ohne Platz. **„kein Abbruch“** oder **Entf** nimmt den Abbruch zurück. Ein
  Abbruch aus einer älteren Programmversion ohne Grund heißt dort nur „Abbruch“ und sperrt die
  Punkte wie bisher, bis du einen Grund wählst (ab dem 01.01.2027 nicht mehr, siehe unten).
- **Neue Prüfungsordnung ab 01.01.2027** (nach dem Veranstaltungsdatum):
  - Beim **Abbruch** kommt der Grund **Fehlverhalten des Hundes/Hundeführers (Teilbewertung)** hinzu (nicht zu
    verwechseln mit der Disqualifikation wegen unsportlichen Verhaltens des Hundeführers; in Status- und
    Berichtstexten steht er ohne den Zusatz „(Teilbewertung)“; ist die Spalte schmal, zeigt die Zelle nur
    „Fehlverhalten“, der volle Grund steht im Tooltip). Die bis
    zum Abbruch erreichten Punkte bleiben bei **jedem** Abbruch stehen, auch bei Ungehorsam und bei
    einem Abbruch ohne Grund aus einer älteren Version (die Punkte sind dann nicht gesperrt): Trag also
    auch die Punkte der abgebrochenen Disziplin bis zum Abbruch ein. Die Einträge folgen der neuen
    PO („Abbruch wegen Krankheit des Hundes“ – auch bei Verletzung des Hundes –, „Abbruch wegen
    Krankheit des Hundeführers“ bei Verletzung HF, „Abbruch wegen Ungehorsam“, „Abbruch wegen
    Fehlverhalten des Hundes/Hundeführers“). „Abbruch wegen Krankheit des Hundeführers“ ist eine bewusste
    Abweichung: Die PO nennt auch bei Verletzung oder Krankheit des Hundeführers nur den Eintrag
    „Abbruch wegen Krankheit des Hundes“; das Programm schreibt hier „des Hundeführers“.
  - Eine **Disqualifikation** gilt für **alle Starts des Hundes** an diesem Tag: Disqualifizierst du
    einen Hund in einer Einzeldisziplin, wird seine zweite Meldung (gleiche Chip-Nr., sonst gleicher
    Hundeführer und Rufname) mit disqualifiziert (mit demselben Grund; ein schon disqualifizierter Start behält seinen
    eigenen; das gilt auch für eine Meldung mit „keine Teilnahme“), und das Programm nennt sie nach dem
    Speichern in einem Fenster **„Disqualifikation“** („Auch disqualifiziert (gleicher Hund): …“) und in der
    Statuszeile. Nimmst du eine Disqualifikation zurück, bleiben die übrigen Starts disqualifiziert; das Fenster
    nennt dann alle Starts desselben Hundes, die disqualifiziert bleiben, wie im Web: teilnehmende Starts
    („Weiter disqualifiziert (gleicher Hund): … Die Rücknahme gilt nur für diesen Start; bei Bedarf dort einzeln
    zurücknehmen.“) und zurückgezogene Meldungen („Weiter disqualifiziert (zurückgezogene Meldung desselben
    Hundes): …“), die nicht in der Tabelle stehen: Bei Bedarf „Keine Teilnahme“ aufheben und die Disqualifikation
    dort zurücknehmen. Gibt es beim Speichern zugleich Eingabefehler, stehen diese Sätze im selben Fenster wie die
    Fehler. Zurücknehmen geht je Start und bleibt
    so, auch wenn du danach am ersten Start noch etwas änderst; übertragen wird nur, wenn ein Start neu
    disqualifiziert wird. Verlegst du das Datum nachträglich über den 01.01.2027 hinweg, ändert das
    Programm bestehende Disqualifikationen nicht: Prüfe dann die Starts der betroffenen Hunde selbst.
- **Grund der Disqualifikation** (Auswahl unabhängig vom Datum): **mangelhafte Sozialverträglichkeit** oder
  **unsportliches Verhalten des Hundeführers**, sonst ohne Grund. Mit Grund steht der Eintrag laut
  PO in Auswertung, Ergebnisliste und Bewertungsbogen, und zwar im Wortlaut der PO, die am
  Prüfungsdatum gilt: bis 31.12.2026 „Disqualifikation wegen unsportlichen Verhaltens“, ab
  01.01.2027 „Disqualifikation wegen unsportlichen Verhaltens des Hundeführers“.
- **Notizen** zum Bewertungsbogen (meist aus dem Online-Bewertungsbogen, siehe Kapitel 11): Hat eine
  Disziplin eine Notiz, zeigt ihre Zelle **Suche** oben rechts ein kleines **Notiz-Symbol**. Fährst du
  mit der Maus über die Zelle, steht der Text da. Ein **Doppelklick genau auf das Symbol** öffnet die
  Notiz zum Ansehen und Bearbeiten (höchstens 500 Zeichen, ein Zähler zeigt den Stand); ein Doppelklick
  sonst in der Zelle ändert wie gewohnt die Punkte. Über den **Rechtsklick** auf eine Zelle der
  Disziplin gibt es immer **„Notiz zu <Disziplin> …“**, damit legst du auch eine neue Notiz an. **OK**
  speichert die Notiz sofort in der Termin-Datei; leer gelassen wird sie gelöscht. Noch nicht
  gespeicherte Punkte bleiben dabei unverändert und ungespeichert.
- Die Filter blenden nur aus, ungespeicherte Eingaben bleiben erhalten. **„Liste aktualisieren“**
  fragt vorher nach, wenn noch etwas ungespeichert ist.
- Ein Klick auf einen **Spaltenkopf** sortiert nach dieser Spalte (Pfeil im Kopf), ein zweiter
  Klick kehrt die Richtung um.
- **Eintippen:** Zelle anklicken und einfach die Zahl tippen – sie ersetzt den bisherigen Wert.
  Zum Ändern eines Werts geht auch ein Doppelklick oder **F2** (am Mac Enter). **Enter** übernimmt
  die Zahl und bleibt in der Zelle. **Entf** bzw. die **Rücktaste** leert die markierte Zelle.
- Mit der **Tab-Taste** springst du zur nächsten Eingabe: Suche → Anzeige → nächste Disziplin →
  „Disqualifiziert“ → „Abbruch“ → nächste Zeile (Umschalt+Tab zurück). Gesperrte Zellen und
  „–“ werden übersprungen. Die **Leertaste** (oder ein Klick) klappt bei „Disqualifiziert“ und bei
  „Abbruch“ (Feld mit Pfeil ▾) die Auswahlliste auf. Dort wählst du mit den
  Pfeiltasten und übernimmst mit **Enter** (oder per Klick), **Esc** bricht ab. Ist die Liste
  aufgeklappt, schließt der erste Druck auf **Tab** nur die Liste, der zweite springt weiter.
- Gelb bzw. der rote Rahmen bei zu hohen Punkten erscheinen, sobald du die Zelle verlässt oder
  Enter drückst. Eine gerade getippte Zahl geht beim Speichern, Reiterwechsel oder Schließen nie
  verloren.

Beim Wechsel des **Reiters** fragt das Programm bei ungespeicherten Ergebnissen „Jetzt
speichern?“. Bei „Nein“ bleiben sie ungespeichert in der Tabelle stehen, „Abbrechen“ bleibt in
der Ergebniserfassung. Beim Wechsel des **Termins** stehen „Speichern“, „Verwerfen“ (die
Änderungen gehen verloren) und „Abbrechen“ (im Termin bleiben) zur Wahl. Beim **Schließen** des Programms werden ungespeicherte Ergebnisse
automatisch gespeichert. Lässt sich die Termin-Datei nicht beschreiben (z. B. schreibgeschützter
USB-Stick), erscheint eine Meldung, und das Programm fragt nach, bevor ungespeicherte Ergebnisse
verloren gehen.

## 8. Auswertung und Übersicht

### Auswertung

![Reiter „Auswertung“](bilder/handbuch_auswertung.png)

Die Rangliste je Leistungsklasse mit Gesamtpunkten, Wertnote und Platzierung („1. von 2“) wird
automatisch berechnet. Ein Klick auf eine Spaltenüberschrift sortiert die Tabelle (erneuter Klick kehrt die Richtung um). **„Auswertung neu berechnen“** aktualisiert die Anzeige. Das Suchfeld **„Suche“** findet Teilnehmer nach Name oder Hund. **„Rangliste drucken (PDF)…“** erzeugt dieselbe Ergebnisliste wie „Ausdrucke/Export“, hier nur für die gewählte Art/Leistungsklasse; **„Bewertungsbogen (PDF)…“** (auch im Rechtsklickmenü) erzeugt den Bogen der markierten Zeile. Unten steht,
wer noch kein vollständiges Ergebnis hat.

Bei einem **Abbruch** stehen die bis dahin erreichten Punkte in „Gesamtpunkte“ mit dem Zusatz
„(Teilbewertung)“, z. B. „177 (Teilbewertung)“, damit sie nicht wie ein normales Ergebnis aussehen; in der
Ergebnisliste (PDF) steht „(Teilbewertung)“ klein unter der Zahl.

„von 2“ zählt nur Starter, deren Ergebnis schon **vollständig** eingetragen ist. Sind in einer
Leistungsklasse noch Teilnehmer offen, steht unten ein Hinweis wie „Hinweis DK LK 1: „von 2“
zählt nur Starter mit vollständigem Ergebnis – 3 noch offen.“ (auch als Tooltip auf der
Platzierung und im Ergebnisliste-PDF). Sind alle eingetragen, stimmt die Zahl mit den
Startern überein.

**„Rangliste drucken (PDF)…“** speichert die Rangliste direkt als PDF. Ist im Filter eine
Art/Leistungsklasse gewählt, enthält das PDF nur diese, sonst alle. Der Filter nach
Startnummer wird dabei nicht berücksichtigt.

| Wertnote | ED (max. 100) | DK (max. 300) |
|---|---|---|
| Vorzüglich (V) | ab 96 | ab 286 |
| Sehr Gut (SG) | ab 90 | ab 270 |
| Gut (G) | ab 80 | ab 240 |
| Befriedigend (B) | ab 70 | ab 210 |

- **Bestanden** ist nur, wer in **jeder** Disziplin mindestens 70 Punkte hat – sonst
  „nicht Bestanden (nB)“, unabhängig von der Gesamtpunktzahl. In der Platzierung steht dann
  „nB (von N Startern)“.
- Bei Prüfungen bis Ende 2026 erhalten Punktgleiche denselben Platz, der nächste Platz wird
  übersprungen (1., 2., 2., 4.; ab dem 01.01.2027 entscheidet vorher die Suchleistung, siehe unten).
  Nicht bestanden, Disqualifiziert und Abbruch erhalten keinen Platz, zählen aber bei den
  Startern mit und erscheinen rot.
- **Stechen:** Sind mehrere punktgleich auf **Platz 1**, entscheidet ein Stechen. Bis es
  eingetragen ist, steht bei ihnen „1. (Stechen offen)“ und unten der Hinweis „Stechen nötig
  in …“. Nach dem Stechen mit **„Stechen-Sieger festlegen…“** den Sieger wählen: Er wird 1.
  („nach Stechen“), alle anderen Punktgleichen werden 2. Mit „Stechen noch offen“ lässt sich
  die Wahl zurücknehmen. Ändern sich danach die Punkte und es gibt keinen Gleichstand mehr,
  zählt die Wahl nicht mehr. Solange ein Stechen offen ist, fragt das Programm vor der
  Ergebnisliste bzw. Rangliste nach.
- **Ab 01.01.2027 entscheidet die Suchleistung statt eines Stechens:** Für Prüfungen mit einem
  Veranstaltungsdatum ab dem 01.01.2027 gilt die neue Prüfungsordnung (VDH PO-SHS). Das Programm
  richtet sich dafür nach dem Veranstaltungsdatum: Bei gleicher Endpunktzahl liegt vorn, wer die
  höhere Suchleistung hat (im Dreikampf die Summe der drei Suchleistungen), und zwar auf jedem Platz.
  Erst wenn auch die Suchpunkte gleich sind, teilen sich die Teams den Platz (1., 1., 3.). Der Knopf
  „Stechen-Sieger festlegen…“ und der Hinweis „Stechen nötig“ entfallen. Unter der Tabelle nennt ein
  Hinweis, wo die Suchleistung entschieden hat, und für **jeden** geteilten Platz „Gleichstand auf
  Platz N in …“ (z. B. zweimal „1. von N“ oder zweimal „4. von N“). Sinngemäß dieselben Sätze (mit
  Startnummer statt Hund) stehen in der Ergebnisliste (PDF) unter der Tabelle der jeweiligen Prüfung.
  Auf dem **Dreikampf-Bewertungsbogen** stehen bei einem Abbruch (Teilbewertung) in „Pkt. Trümmer“,
  „Pkt. Fläche“ und „Pkt. Behältnis“ die bis dahin eingetragenen Punkte, auch wenn eine Disziplin nur
  teilweise bewertet ist („-“ ohne jeden Eintrag), sodass die Summe unter GESAMT nachvollziehbar ist. Ältere Prüfungen werden weiter mit
  Stechen ausgewertet.

### Übersicht

![Reiter „Übersicht“](bilder/handbuch_uebersicht.png)

Teilnehmerzahlen je Art/Leistungsklasse und Disziplin, die Zahl der Abteilungen und die
**mindestens nötigen Richter**, z. B. „Mindestens nötige Richter: 1 (bis 36 Einheiten je Richter)“
(1 ED = 1 Einheit, 1 DK = 3 Einheiten). Das ist eine Untergrenze: Mehr Richter dürfen es immer sein. Hat
eine Art mit Leistungsklasse (z. B. „DK LK 1“) weniger als 8 Starts, steht darunter
„Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: DK LK 1 (5).“, denn die Prüfungsordnung
nennt mindestens 8 Teilnehmer je Prüfung; das Programm sperrt nichts. Eine
Prüfung ohne Teilnehmer wird nicht genannt. **„Richter-Bedarf (PDF)…“** unten im Reiter erzeugt dieselbe Übersicht als
PDF (mit demselben Hinweis im selben Wortlaut, auch unter „Ausdrucke/Export“), **„Ablageort öffnen“** zeigt den Ordner.

Darunter zeigt die Tabelle **„Behältnisse Behältnisstrecke“**, wie viele Behältnisse je
Leistungsklasse bereitliegen müssen. Mitgezählt werden alle Teilnehmer, die die
Behältnisstrecke laufen: ED Behältnisstrecke und alle DK.

- **leer:** Positionen − 1, einmal je LK (Positionen: LK1 6, LK2 8, LK3 10)
- **mit Gegenstand:** eines je Teilnehmer
- **Material-Verleitung:** nur LK3. Die Zeile „mit separatem Behältnis“ rechnet ein eigenes
  Behältnis je Teilnehmer dazu. In der Zeile „ohne separates Behältnis“ liegt die Verleitung
  in einem der leeren Behältnisse. Ab dem Prüfungsdatum 01.01.2027 (neue Prüfungsordnung) liegen in
  LK3 drei materialähnliche Gegenstände in drei Behältnissen: Die Spalte heißt dann „materialähnliche
  Gegenstände“, die Zeile „mit separaten Behältnissen“ und rechnet zu den neun leeren **drei**
  Behältnisse je Teilnehmer dazu. Ohne separate Behältnisse liegt die Verleitung in einem der leeren
  Behältnisse, es kommt kein eigenes dazu.
- **gesamt bereitzustellen:** Summe der Zeile, also alle Behältnisse, die insgesamt bereitliegen müssen:
  die leeren einmal je LK, das Behältnis mit Gegenstand (und ggf. die Verleitungs-Behältnisse) für jeden
  Teilnehmer frisch. Auf der Strecke stehen gleichzeitig nur die Positionen (LK 3: zehn). Beispiel LK 3
  mit drei Teilnehmern: ohne separate Behältnisse 9 + 3 = 12, mit separaten Behältnissen nach neuer PO
  9 + 3 + 9 = 21.

Eine LK ohne Teilnehmer zeigt überall 0. Eine Gesamtsumme über alle LK gibt es bewusst nicht,
weil die Behältnisse je LK unterschiedlich sind.

## 9. Verwaltung und Export

### Verwaltung

**„Veranstaltungsdaten bearbeiten…“** ändert Verein, Ort, Datum, Vereins-Nr., Prüfungsnummer,
Prüfungsleiter, Richter 1–5, die Prüfungsgebühren sowie Verband, Meldestelle und angebotene
Prüfungen (für das Anmeldeformular) nachträglich. Unter dem Datum steht, welche Prüfungsordnung dafür gilt
(bis 31.12.2026 die bisherige, ab 01.01.2027 die neue). Liegt ein neu eingetragenes oder geändertes Datum in der
Vergangenheit, fragt der Dialog vor dem Speichern nach (für Nachträge bleibt das möglich), und die Zeile zur
Prüfungsordnung steht dann rot mit „– das Datum liegt in der Vergangenheit“; das gilt auch beim Anlegen
eines neuen Termins. Ein unverändertes Datum eines vergangenen Termins bleibt ohne Rückfrage und ohne rote Zeile.

![Reiter „Verwaltung“ mit der Checkliste](bilder/handbuch_verwaltung.png)

Darunter steht die **Checkliste zum Prüfungstermin**: der Ablauf aus Kapitel 1 (von „Wochen vorher“
bis „Zum Schluss“) in einzelnen Schritten zum Abhaken. Ein Haken wird sofort für den geöffneten
Termin gespeichert, oben steht, wie viele Schritte erledigt sind. Der Knopf **„Checkliste“** oben im
Fenster springt von jedem Reiter direkt hierher und klappt den ersten Abschnitt mit offenen Schritten
auf. Die Abschnitte lassen sich
auf- und zuklappen (beim Öffnen sind sie zugeklappt, hinter dem Namen steht, wie viele Schritte
erledigt sind). „Alle Haken entfernen“ setzt die Liste nach einer Rückfrage zurück. **„Checkliste (PDF)…“**
unter der Liste druckt sie mit dem aktuellen Stand der Haken („[x]“ erledigt, „[ ]“ offen).

Eigene Punkte und Abschnitte legst du mit **„Punkt hinzufügen…“** (in jedem Abschnitt) und
**„Kategorie hinzufügen…“** an. Eigene Einträge lassen sich über das ✕ hinter dem Punkt bzw.
über „Kategorie löschen“ wieder entfernen; die vorgegebenen Schritte bleiben immer erhalten. Beim
Anlegen eines neuen Termins schlägt das Programm deine eigenen Abschnitte und Punkte aus dem
letzten Termin vor, die Haken beginnen leer.

Vorgegebene Schritte und Abschnitte, die du nicht brauchst, blendest du für diesen Termin aus: mit dem
**✕** hinter dem Punkt bzw. mit **„Kategorie ausblenden“**. Ausgeblendetes wird nicht angezeigt und
nicht mitgezählt, sein Haken entfällt. **„Ausgeblendetes zeigen“** oben stellt alles wieder her. Auch
die Auswahl, was ausgeblendet ist, schlägt das Programm beim Anlegen eines neuen Termins vor.

### Abrechnung Leistungsrichter

![Reiter „Abrechnung Leistungsrichter“](bilder/handbuch_abrechnung.png)

Der Reiter rechnet die Vergütung der Leistungsrichter ab. Es erscheinen die Richter 1–5 aus den
Veranstaltungsdaten (Reiter „Verwaltung“), und zwar nur die mit eingetragenem Namen.

1. Oben stehen die Sätze des Termins: **Vergütung je km** (Standard 0,35 €) und **Tagespauschale
   je Richter** (Standard 50 €). Beide lassen sich ändern.
2. In der Tabelle trägst du je Richter die **Kilometer** ein, als Gesamtstrecke Hin und zurück
   (z. B. 120 oder 85,5; „1.234“ gilt als 1234). Satz und Pauschale stehen in jeder Zeile mit
   den Werten des Termins vorbelegt und lassen sich für einen einzelnen Richter überschreiben
   (z. B. 0 € bei Verzicht). Leer lassen oder den Wert des Termins eintragen bedeutet: es gilt
   wieder der Satz des Termins.
3. **Fahrtkosten** sind Kilometer mal Satz, **Summe** ist Fahrtkosten plus Tagespauschale, auf
   Cent gerundet. Darunter steht die Gesamtsumme.

Die Eingaben werden beim Verlassen des Felds gespeichert und gehören zur Position des Richters
(Richter 1–5): Benennst du einen Richter in den Veranstaltungsdaten um, bleiben die Beträge
stehen. Beim Anlegen eines neuen Termins schlägt das Programm die Sätze aus dem letzten Termin
vor, die Kilometer nicht.

- **„Übersicht als PDF…“** erzeugt die Gesamtübersicht mit allen Richtern.
- **„Quittung…“** (in der Zeile) erzeugt eine Quittung nur für diesen Richter: Betrag in Ziffern und
  Worten, Zweck, Empfänger, dazu Linien für Ort, Datum und Unterschrift von Hand.
- **„Export als CSV…“** speichert eine Liste (eine Zeile je Richter mit Datum, Empfänger,
  Verwendungszweck, Kilometer, Satz, Fahrtkosten, Tagespauschale, Betrag und Art „Ausgabe“) für
  ein Vereinstool mit Ein- und Ausgaben.
- **„Ablageort öffnen“** zeigt den Ordner der gespeicherten Dateien.

### Export

![Reiter „Ausdrucke/Export“](bilder/handbuch_export.png)

Neben jedem Button steht in einer Zeile, was er erzeugt; Einzelheiten zeigt der Tooltip,
wenn die Maus auf dem Button bleibt.
Jeder Button erzeugt ein PDF – nur die Teilnehmerliste ist eine CSV-Datei für Excel. Ab Werk
speichert das Programm ohne Nachfrage im Ablageort (Haken „Dateien ohne Nachfrage im Ablageort
speichern“, siehe unten); nimmst du den Haken heraus, fragt jeder Button nach dem Speicherort.
Ablageort bzw. Vorschlag ist der Ordner
`Ausdrucke\<Termin>` neben der Termin-Datei (z. B. `…\SHS-Pruefungsprogramm\Termine\Ausdrucke\2026-11-14_Verein`),
nach einem bewusst anderen Ordner dieser. Nach dem Speichern zeigt ein Fenster, wo die Datei
liegt, mit **„PDF öffnen“** und **„Ordner zeigen“** – praktisch, um sie z. B. an eine E-Mail
anzuhängen. **„Ablageort öffnen“** zeigt den Ordner jederzeit im Dateimanager (Explorer bzw. Finder). Mit dem Haken **„Dateien ohne Nachfrage im Ablageort speichern“** (auch im Menü **Einstellungen**, beide zeigen dieselbe Einstellung; ab Werk angehakt) entfällt die Frage nach dem Speicherort in allen Reitern: Die Datei landet mit dem vorgeschlagenen Namen im Ablageort, eine vorhandene Datei wird nie überschrieben, sondern bekommt „ (2)“ im Namen. Praktisch am Prüfungstag, wenn viele Ausdrucke hintereinander entstehen.

| Button | Inhalt |
|---|---|
| **Anmeldeformular (PDF)…** | Ausfüllbares Anmeldeformular mit den Termindaten und den angebotenen Prüfungen, siehe [Kapitel 5](#5-formular-import) |
| **Ergebnisliste (PDF)…** | Rangliste mit Wertnoten je Leistungsklasse; Spalten Platz, Start-Nr., Name, **Hund** (Rufname), Gesamtpunkte und Wertnote. Bei einem Abbruch steht unter den Gesamtpunkten klein „(Teilbewertung)“. |
| **Ergebnisliste zum Ausfüllen (PDF, leer)…** | Formular mit Start-Nr./Name/Hund/Verein, Platz/Punkte/Wertnote leer – z. B. für Papier am Prüfungstag |
| **Etiketten (PDF)…** | Ergebnis-Etiketten zum Aufkleben in der Leistungsurkunde (2 Zeilen je Teilnehmer); unvollständige Ergebnisse mit leeren Punktfeldern, Feld „SH-R“ (darunter klein „(Richter)“) zum Abstempeln |
| **Etiketten Behältnisse (PDF)…** | Etiketten zum Beschriften der Behältnisse, in die die Gegenstände eingesammelt werden: ein Etikett je Hund mit Behältnisstrecke (Dreikampf und Einzeldisziplin Behältnisstrecke) mit Start-Nr., Name, Hund, Prüfung und dem Gegenstand der Behältnisstrecke. Im Dialog stellst du die Größe der Klebefelder (Breite/Höhe in mm, ab 20 mm Höhe) und die Ränder ein und wählst zwischen **Etikettenbogen** (Raster, ohne Linien) und **normalem Papier** (mit Schnittlinien zum Ausschneiden). Unter dem Eingabefeld steht, wie viele Etiketten auf eine A4-Seite passen. Nach der Prüfungsordnung ab 01.01.2027 wird der Gegenstand für die Behältnisstrecke bei der Anmeldung in der Meldestelle abgegeben und in einem Glas oder Beutel mit Name des Hundeführers und Startnummer aufbewahrt – dafür sind diese Etiketten gedacht. Für Fläche und Trümmerfeld übergibt der Hundeführer den Gegenstand dem Richter bei der Anmeldung zur Disziplin. |
| **Statistik (PDF)…** | Prädikat-Übersicht je Art/LK inkl. Jugendliche (unter 18); im Kopf Vereins-Nr., Prüfungsnummer, Richter, Prüfungsleiter |
| **Übersicht für Prüfungsleitung (PDF)…** | Stammdaten, Gebühr, bezahlt?, Impfpass gültig bis (rot bei fehlendem oder abgelaufenem Datum) |
| **Chipnummernliste (PDF)…** | Start-Nr., Name, Hund, Chip-Nr. – z. B. für den Chip-Abgleich |
| **Abrechnung Leistungsrichter (PDF)…** | Dieselbe Übersicht wie im Reiter „Abrechnung Leistungsrichter“ (Kilometer, Fahrtkosten, Pauschale, Summe) |
| **Checkliste (PDF)…** | Die Checkliste aus dem Reiter „Verwaltung“ mit dem aktuellen Stand der Haken („[x]“ erledigt, „[ ]“ offen), eigene Kategorien und Punkte eingeschlossen |
| **Richter-Bedarf (PDF)…** | Berechnete Zahl benötigter Richter, darunter die Behältnisse je LK und bei Bedarf der Hinweis „Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: …“ (wie im Reiter „Übersicht“) |
| **Zeitplan (PDF)…** | Eine Seite je Richter |
| **Bewertungsbögen – alle Teilnehmer (PDF)…** | Sammel-PDF aller Bewertungsbögen; vorher Auswahl der Leistungsklassen/Disziplinen. Vorhandene Ergebnisse sind vorausgefüllt. Mit dem Häkchen **„Dreikampf: ein Blatt je Disziplin“** bekommt jeder Dreikampf-Teilnehmer drei Blätter (Trümmerfeld, Flächensuche, Behältnisstrecke) statt des 2-Seiten-Bogens, sortiert nach Disziplin: erst alle Trümmerfeld-Blätter, dann Fläche, dann Behältnis – jeder Richter bekommt seinen Stapel. Ohne Gesamtzeile, mit der Wertungsnoten-Tabelle unten auf jedem Blatt; Einzeldisziplinen bleiben unverändert und stehen vorweg. Die Startnummer steht auf jedem Blatt, beim 2-Seiten-Bogen auch auf Seite 2. Eine in der Datei gespeicherte Notiz zu einer Disziplin (aus dem Online-Bewertungsbogen) erscheint klein neben der Skizze, längere sind gekürzt; ohne Notiz bleibt der Bogen unverändert. Ab LK 2 steht unter jeder Disziplin der Hinweis zu den Verleitungen; ab dem Prüfungsdatum 01.01.2027 im Wortlaut der neuen Prüfungsordnung (ohne Futterverleitungen, in LK 3 mit drei materialähnlichen Gegenständen, mit der Anleitung zur Eigengeruchsverleitung, bei der Behältnisstrecke gekürzt, damit der Dreikampf-Bogen bei zwei Seiten bleibt; vollständig im Online-Bogen) und in kleinerer Schrift. |
| **Teilnehmerliste speichern (CSV, für Excel)…** | Alle Teilnehmer mit allen Stammdaten, Startnummer, Bezahlt und „Keine Teilnahme“ – öffnet sich per Doppelklick bzw. über **„In Excel öffnen“** in Excel und lässt sich auch wieder einlesen. Excel kürzt beim Speichern aber lange Nummern (Chip-Nr.) und entfernt führende Nullen; wer die Liste in Excel bearbeiten will, lädt sie über Daten → Aus Text/CSV und legt diese Spalten als Text fest. Telefonnummern wie „+43-1-5551234“ stehen mit vorangestelltem „'“ in der Datei, damit Excel sie nicht ausrechnet. |

Den Bewertungsbogen eines **einzelnen** Teilnehmers erzeugst du schneller im Reiter
„Teilnehmer“ mit **„Bewertungsbogen (PDF)…“**.

Ein ED-Bogen hat immer **eine** Seite, ein DK-Bogen immer **zwei** Seiten: Seite 1 mit
Trümmerfeld, Seite 2 mit Fläche, Behältnisstrecke und Gesamtergebnis. DK-Bögen kannst du
deshalb beidseitig drucken. ED-Bögen druckst du am besten einseitig, sonst steht auf der
Rückseite das nächste Team.
Zum Einzeichnen des Verstecks gibt es je Disziplin eine eigene Skizze: ein Quadrat beim
Trümmerfeld, ein Feld mit Mittelstreifen bei der Flächensuche und nummerierte Behälter bei der
Behältnisstrecke. Wurde die Position im Online-Bewertungsbogen angegeben (und mit „Ergebnisse aus
Web holen“ übernommen), ist sie schon eingetragen: Beim Trümmerfeld und bei der Fläche ist die Skizze
dann mit gestrichelten Linien in neun Felder geteilt und das angegebene Feld angekreuzt, bei der
Behältnisstrecke ist das Behältnis eingekreist und die Kammer-Nr. eingetragen. Ohne Angabe bleibt die
Skizze leer zum Einzeichnen.

## 10. Datensicherung

![Reiter „Datensicherung“](bilder/handbuch_datensicherung.png)

Gesichert werden immer **alle** Termine aus dem Termine-Ordner in einer einzigen
Sicherungsdatei (ZIP-Datei: eine gepackte Datei mit der Endung `.zip`, die alle Termine enthält; im
Dateifenster als „Sicherungsdatei – ZIP …“ angezeigt). Liegt der geöffnete Termin woanders (z. B. auf einem
USB-Stick), fragt das Programm, ob er mitgesichert werden soll. Die PDFs im
Ordner „Ausdrucke“ gehören nicht dazu – sie lassen sich jederzeit neu erzeugen.

**Automatische Kopie:** Zusätzlich legt das Programm beim Öffnen eines Termins und beim Beenden selbstständig eine Kopie des Termins im Ordner „Auto-Sicherung“ neben dem Termine-Ordner ab (je Termin die letzten zehn; beim Öffnen höchstens alle zehn Minuten, beim Beenden immer). Sie ersetzt die Sicherung nicht, hilft aber, wenn ein Termin auf einem USB-Stick oder Netzlaufwerk liegt und der Datenträger abgezogen wurde. Liegt der Termin auf einem USB-Stick, einer SD-Karte oder einem Netzlaufwerk, weist das Programm beim Start und bei jedem Wechsel auf einen solchen Termin darauf hin, den Datenträger nicht abzuziehen (externe USB-Festplatten meldet Windows als feste Platte, dafür gibt es keinen Hinweis). Die Kopien enthalten alle Teilnehmerdaten unverschlüsselt und werden beim Löschen eines Termins nicht mitgelöscht; der Ordner „Auto-Sicherung“ darf jederzeit von Hand geleert werden.

- **„Sicherung erstellen…“:** Ein Passwort ist freiwillig. Auf Wunsch **„Mit Passwort schützen“**
  (die Sicherungsdatei wird dann verschlüsselt), danach den Speicherort wählen, z. B. einen
  USB-Stick. Der vorgeschlagene Dateiname nennt den Umfang und den Tag der Sicherung, z. B.
  `SHS-Sicherung_2026-11-04_alle-Termine.zip`. Wer ein Passwort vergibt: **Ein vergessenes
  Passwort lässt sich nicht wiederherstellen.** Bewahre es getrennt von der Sicherung auf. Ohne
  Passwort ist die Sicherung unverschlüsselt – der Dialog rät deshalb, für USB-Sticks ein Passwort zu
  wählen. Die Meldung am Ende erinnert daran, die Datei auf einen USB-Stick oder einen anderen Rechner
  zu kopieren; dort holst du die Termine über „Sicherung wiederherstellen…“ zurück.
  Jeder Termin kommt mit seinem zuletzt gespeicherten Stand in die Sicherung, auch der gerade
  geöffnete. Lässt sich eine Datei nicht als Termin lesen (z. B. beschädigt), wird sie
  unverändert mitgesichert, und die Meldung nennt sie.
- **„Sicherung wiederherstellen…“:** Fragt bei Bedarf nach dem Passwort. Für jeden Termin,
  den es schon gibt, wählst du **„Überschreiben“**, **„Als Kopie importieren“** oder
  **„Überspringen“**. Den gerade geöffneten Termin kann man nicht überschreiben.
  Am Ende nennt eine Meldung, wie viele Termine wiederhergestellt sind. Sie erscheinen
  beim nächsten „Anderen Termin öffnen…“.
  Scheitert das Wiederherstellen, bevor der erste Termin übernommen ist, bleibt alles
  unverändert. Scheitert es erst danach, zum Beispiel weil unter Windows eine Termin-Datei
  gerade in einem anderen Programm geöffnet ist, meldet das Programm **„Wiederherstellen
  unvollständig“** und nennt die Termine, die schon aus der Sicherung übernommen sind.
  Alle anderen Termine sind unverändert.
- **„Ergebnisse aus automatischer Kopie wiederherstellen…“:** Arbeitet nicht mit der ZIP-Sicherung,
  sondern nur mit den automatischen Kopien des **geöffneten** Termins (Ordner „Auto-Sicherung“,
  normale Kopien und Kopien vor dem Löschen). Du wählst oben eine Kopie (vorgewählt ist die neueste
  mit Unterschieden; die Liste zeigt je Kopie, wie viele Teilnehmer sich unterscheiden). Darunter
  steht je Teilnehmer, welche Ergebniswerte sich von der Kopie unterscheiden, mit dem **jetzigen
  Stand** und dem **Stand in der Kopie**: eine Disziplin (Suche und Anzeige zusammen),
  Disqualifiziert, Abbruch (mit Grund) oder Stechen-Sieger. Per **Haken** wählst du, welche Werte auf
  den Stand der Kopie zurückgesetzt werden (der Haken am Teilnehmer wählt alle seine Werte).
  Nichts ist vorangekreuzt. Vor dem Überschreiben fragt das Programm nach; die jetzigen Werte lassen
  sich danach **nicht** zurückholen. Gelöschte Teilnehmer holst du im Reiter Teilnehmer mit „Aus
  Sicherung holen…“. Der Knopf ist bei PostgreSQL gesperrt (dort gibt es keine Kopien).
  Passen Verein oder Datum einer Kopie nicht zum geöffneten Termin, steht in der Liste
  „Verein/Datum weichen ab“, und über der Liste erscheint ein Hinweis. Eine solche Kopie wird nie
  vorgewählt, und beim Übernehmen fragt das Programm nach (das gilt auch für „Aus Sicherung
  holen…“). Enthält eine Kopie Werte, die das Programm nicht kennt, oder fremde Objekte, wird sie
  als „nicht lesbar“ angezeigt bzw. nichts übernommen.

  ![Dialog „Ergebnisse aus automatischer Kopie wiederherstellen“: je Teilnehmer die abweichenden Werte, jetzt und in der Kopie, mit Haken](bilder/handbuch_ergebnisse_aus_kopie.png)

**Umzug auf einen anderen Rechner:** Auf dem alten Rechner eine Sicherung erstellen, auf dem neuen
Rechner das Programm installieren und die Sicherung wiederherstellen.

## 11. Für Richter: Ergebnisse im Browser eintragen

Bei größeren Prüfungen kann die Prüfungsleitung eine Web-Version bereitstellen. Dann trägst du
die Ergebnisse auf Tablet, Handy oder Laptop im Browser ein. Adresse, Benutzername und Passwort
bekommst du von der Prüfungsleitung.

Beim ersten Aufruf auf jedem Gerät **warnt der Browser** („Ihre Verbindung ist nicht privat“ o. ä.),
weil der Server des Vereins ein selbst ausgestelltes Zertifikat nutzt. Über **„Erweitert“** bzw.
**„Details einblenden“** und **„Weiter zu …“** bestätigst du die Seite einmal; danach fragt der
Browser nicht mehr. Die genauen Schritte je Browser stehen in
[README_CONTAINER.md](../README_CONTAINER.md), Abschnitt „HTTPS und Zertifikat“.

<table>
<tr>
<td width="50%"><img src="bilder/handbuch_web_login.png" alt="Anmeldeseite der Web-Version"></td>
<td width="50%"><img src="bilder/handbuch_web_teilnehmerliste.png" alt="Teilnehmerliste mit Status je Teilnehmer"></td>
</tr>
</table>

1. **Anmelden** mit Benutzername und Passwort (Groß-/Kleinschreibung beim Benutzernamen egal).
2. **Termin wählen:** Gibt es mehrere veröffentlichte Termine, den richtigen antippen. Bei nur
   einem Termin entfällt dieser Schritt; tippst du dann auf „Termin wechseln“, steht oben „Es ist nur
   ein Termin veröffentlicht.“
3. **Teilnehmerliste:** Oben steht der Zählstand, z. B. **„12 von 40 bewertet, 25 offen“** („offen“
   umfasst auch „teilweise“; disqualifizierte und abgebrochene Starts zählen bei keinem von beiden).
   Rechts steht der Stand jedes Teilnehmers: **„offen“** (gelb, noch nichts
   eingetragen), **„teilweise“** (blau, schon etwas eingetragen, aber noch nicht alles; beim
   Dreikampf mit Zähler wie „teilweise (1 von 3)“ für die vollständigen Disziplinen),
   **„bewertet: 182 Punkte“** (grün, alle Disziplinen mit Suche und Anzeige, mit der Summe; Plätze gibt
   es im Web nicht), **„disqualifiziert“** oder **„Abbruch“** bzw. mit Punkten **„Abbruch: Teilbewertung
   60 Punkte“** (beide dunkel auf Grau). Das Suchfeld **„Suche nach Start-Nr., Name oder Hund“** findet bei
   einer reinen Zahl genau diese Start-Nr., sonst Name oder Hund; der Haken **„nur offene“** zeigt nur Starts,
   die noch nicht fertig bewertet sind. Teilnehmer antippen. Unter jedem Teilnehmer führen die Links hinter
   **„Bewertungsbogen:“** direkt zum Online-Bewertungsbogen der jeweiligen Disziplin (siehe unten).
4. **Ergebnis eintragen:** Je Disziplin **„Suchleistung (0–60)“** und
   **„Anzeigeleistung (0–40)“** eingeben und **„Speichern“** tippen. Danach geht es zurück zur
   Liste; oben steht z. B. **„Gespeichert: Start-Nr. 1, Muster, Anna.“** (oder „Keine Änderungen zu speichern“, wenn du nichts geändert hast). Beide Felder einer Disziplin leeren und speichern löscht das Ergebnis. Ein
   Wert über dem Höchstwert färbt das Feld rot, darunter steht, welche Zahlen möglich sind.
   Unter „Speichern“ öffnet **„Bewertungsbogen … öffnen“** den Online-Bewertungsbogen einer
   Disziplin; der Knopf speichert vorher deine Eingaben auf dieser Seite.
5. **Abmelden** über den Link oben rechts. Danach bestätigt die Anmeldeseite „Sie sind abgemeldet.“
   Nach 12 Stunden ohne Aktivität wirst du automatisch abgemeldet. (Die Web-Version selbst spricht
   alle mit „Sie“ an.)

<table>
<tr>
<td width="50%"><img src="bilder/handbuch_web_ergebnis_dk.png" alt="Ergebniseingabe für einen Dreikampf-Teilnehmer"></td>
<td width="50%"><img src="bilder/handbuch_web_ergebnis_fehler.png" alt="Fehlermeldung bei unvollständiger Eingabe"></td>
</tr>
</table>

**Fehlermeldungen** erscheinen rot über dem Formular, deine Eingaben bleiben stehen:

- „Bitte bei … nur Zahlen eintragen.“
- „Suchleistung …: nur Werte von 0 bis 60 möglich.“ / „Anzeigeleistung …: nur Werte von 0 bis 40
  möglich.“
- „…: Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“ Ist ein Abbruch gewählt,
  folgt „Keine Anzeige mehr? Dann 0 eintragen.“

**Gut zu wissen:**

- Beim Dreikampf können mehrere Richter **gleichzeitig** denselben Hund bearbeiten – gespeichert
  wird nur die Disziplin, die du tatsächlich geändert hast.
- **Disqualifikation und Abbruch** stehen unter den Punkten: **„Disqualifiziert“** anhaken oder
  beim **„Abbruch“** den Grund wählen (ein neuer Abbruch braucht einen Grund; mit Grund darfst du
  Punkte für eine Teilbewertung eintragen, ab dem 01.01.2027 auch bei einem Abbruch ohne Grund aus
  einer älteren Version). Bei „Disqualifiziert“ werden die Punkte nicht gewertet
  und beim Speichern nicht verändert. Hat jemand anderes Disqualifiziert/Abbruch geändert, seit du
  die Seite geöffnet hast, wird deine Änderung daran nicht gespeichert; hat er den Teilnehmer
  inzwischen disqualifiziert, werden auch deine Punkte nicht gespeichert. Die Seite nennt dann den
  aktuellen Stand und wann zuletzt geändert wurde („Zuletzt geändert: vor 2 Min.“; Administratoren sehen
  dazu das Konto), prüfe ihn und trage bei Bedarf neu ein. Solange „Disqualifiziert“ angehakt ist,
  sind die Punktefelder grau und nicht antippbar; nimmst du das Häkchen heraus, sind sie sofort frei,
  und Rücknahme und Punkte werden in einem Schritt gespeichert. Hast du trotzdem Punkte getippt, die
  nicht gespeichert werden können, bleibt die Seite mit einem Hinweis stehen.
- **Rücknahme einer Disqualifikation (ab 01.01.2027):** Weitere Starts desselben Hundes bleiben
  disqualifiziert; das Programm nennt sie nach dem Speichern mit Start-Nr. und Hund, die Start-Nr. als
  Link zu ihrem Bewertungsbogen. Sie lassen sich dort einzeln zurücknehmen; eine Meldung mit „keine Teilnahme“ (so gekennzeichnet) erst, nachdem sie in
  der Desktopversion zurückgeholt wurde.
- **Abbruch vor der Anzeige:** Wird eine Prüfung nach der Suche, aber vor der Anzeige abgebrochen,
  bei der Anzeigeleistung 0 eintragen – Suche und Anzeige gehören auch bei einer Teilbewertung zusammen.
  Das sagt auch der Erklärtext unter dem Abbruch und die Fehlermeldung („Keine Anzeige mehr? Dann 0 eintragen.“).
- **Abbruchgrund „Fehlverhalten des Hundes/Hundeführers (Teilbewertung)“** gibt es erst für Prüfungen ab dem 01.01.2027; in älteren Terminen
  lehnt das Programm ihn ab. Ein schon gespeicherter Grund bleibt nach einer Datumsverlegung stehen.
- In der **Tabelle** beginnen Fehler- und Konfliktzeilen mit Start-Nr. und Namen; hat ein anderer
  Richter den Start inzwischen disqualifiziert, nennt die Meldung den neuen Stand. Gab es nichts zu
  speichern, steht dort „Keine Änderungen zu speichern.“ bzw. bei Konflikten gelb „Nichts gespeichert.“
- Der **Dreikampf-Bogen im Web** zeigt nach einem Abbruch die Teilbewertung mit Summe und Punkten je
  Disziplin.
- **Grund der Disqualifikation:** Neben dem Häkchen wählst du bei Bedarf **Mangelhafte
  Sozialverträglichkeit** oder **Unsportliches Verhalten des Hundeführers**; ein Grund ohne Häkchen wird
  abgelehnt. Bei Prüfungen ab dem 01.01.2027 gibt es beim Abbruch zusätzlich **Fehlverhalten des
  Hundes/Hundeführers (Teilbewertung)**, und die Punkte bleiben bei jedem Abbruch stehen.
  Eine Disqualifikation gilt dann für **alle Starts des Hundes**: Die Seite nennt danach einmal
  „Auch disqualifiziert (gleicher Hund): …“.
- **Notizen** trägst du im Online-Bewertungsbogen ein (siehe unten).

### Ergebnisse als Tabelle eintragen

![Web-Ergebnistabelle mit Punkten, Disqualifikation, Abbruch und Status](bilder/handbuch_web_ergebnistabelle.png)

Bei vielen Teilnehmern ist die Tabelle schneller: Auf der Teilnehmerliste **„Ergebnisse als Tabelle
erfassen“** antippen (oder oben in der Leiste **„Ergebnistabelle“**). Sie sieht aus wie der Reiter
„Ergebniserfassung“ im Desktop-Programm: eine Zeile je Teilnehmer mit **Start-Nr., Name, Hund**,
**Art/LK**, je Disziplin **Suche (0-60)** und **Anzeige (0-40)** (im Kopf dreizeilig, z. B. „Trümmerfeld / Suche / (0-60)“), **Disqualifiziert**,
**Abbruch** und **Status**. Beim Einzelstarter gibt es nur Felder für seine Disziplin, die übrigen
zeigen „–“. Die Zeilen stehen nach **Start-Nr.** sortiert. Die Tabelle lässt sich in ihrem Rahmen
seitlich und nach unten wischen; die erste Spalte mit Nummer und Namen und die Kopfzeile mit den
Disziplinen bleiben dabei stehen. Am Handy zeigt die feste erste Spalte nur die Start-Nr. (Teilnehmer
ohne Start-Nr. behalten den Namen), damit sie die Spalte „Suche“ nicht verdeckt. Am Handy ist die Seite
je Teilnehmer (Teilnehmerliste, Namen antippen) trotzdem meist bequemer.

1. **Filtern (optional):** Art/LK wählen, eine Start-Nr. oder einen Namen bzw. Hund eingeben und
   **„Filtern“** tippen; die Seite springt danach direkt zur Tabelle mit den Treffern. Zum
   Zurücksetzen **„Alle anzeigen“**. Der Filter lädt die Seite neu – nicht gespeicherte Eingaben
   gehen dabei verloren, deshalb erst speichern, dann filtern.
2. **Eintragen:** Suche und Anzeige je Disziplin eingeben. Beide Felder einer Disziplin leeren
   löscht das Ergebnis. **Disqualifiziert** (Spaltenkopf „Disqualifiziert / Grund der DQ“) hakst du an
   und wählst darunter bei Bedarf den **Grund der DQ** (Mangelhafte Sozialverträglichkeit, Unsportliches
   Verhalten des Hundeführers); beim **Abbruch** wählst du den Grund aus der Liste (Ungehorsam,
   Verletzung Hund, Krankheit, Verletzung HF, bei Prüfungen ab 01.01.2027 auch Fehlverhalten des
   Hundes/Hundeführers (Teilbewertung)). Ein neuer Abbruch braucht einen Grund.
3. **„Alle speichern“** tippen (oben oder unten). Gespeichert werden die Zeilen, die in der Tabelle
   stehen; Zeilen, die du nicht angefasst hast, bleiben unverändert. Danach springt die Seite zur
   Meldung, z. B. **„Gespeichert: 3 Teilnehmer.“**

Der **Status** zeigt den gespeicherten Stand: „noch kein Ergebnis“, „gespeichert“,
„disqualifiziert“ oder „Abbruch: <Grund>“. **Als Administrator** steht darunter klein, wer zuletzt
etwas eingetragen hat und wann, z. B. „zuletzt richterin.a, vor 5 Min. (Trümmerfeld)“ (nach einem
Tag als Datum in deutscher Zeit, „am 19.11.“); zeigt man mit
der Maus darauf, erscheinen die Einzelheiten je Disziplin und für Disqualifiziert/Abbruch. Gemerkt
werden Eintragungen im Web (Tabelle, Seite je Teilnehmer, Bewertungsbogen); Richter sehen diese
Angabe nicht, und sie kommt beim Zurückholen nicht in die Termin-Datei.

**Was die Tabelle für dich entscheidet:**

- **Disqualifiziert** oder ein Abbruch ohne Grund (nur bei Prüfungen bis Ende 2026) sperren die Punkte der Zeile: Eingetragene Punkte
  werden nicht gewertet, bereits gespeicherte Punkte bleiben aber erhalten (Häkchen wieder
  entfernen, und sie gelten wieder). Ein **Abbruch mit Grund** lässt eine Teilbewertung zu; die
  Punkte darfst du eintragen.
- **Bei einem Fehler wird nichts gespeichert.** Steht in irgendeiner Zeile ein Fehler (z. B. nur
  die Suche ausgefüllt, ein Wert über dem Höchstwert, ein Abbruch ohne Grund), erscheint oben
  „Es wurde nichts gespeichert“, die betroffene Zeile ist rot markiert und nennt den Grund. Die
  Meldung oben nennt die Fehlerzeilen mit Start-Nr. (ohne Start-Nr. mit Namen) als Link, z. B. „Zur
  Zeile: Start-Nr. 5.“ – ein Tippen springt zur Zeile. Zu große Werte prüft in der Tabelle das
  Programm beim Speichern (nicht schon der Browser). Alle deine Eingaben bleiben stehen; korrigiere
  die Zeile und speichere erneut.
- **Zwei Richter, dasselbe Feld:** Hat jemand anderes eine Disziplin oder Disqualifiziert/Abbruch
  geändert, seit du die Seite geladen hast, wird dieser Wert **nicht überschrieben**. Die Zeile ist
  gelb markiert mit „inzwischen von jemand anderem geändert“, deiner Eingabe und dem aktuell
  gespeicherten Wert sowie „Zuletzt geändert: …“ (wann; Administratoren sehen auch das Konto); die
  Tabelle zeigt danach den aktuellen Stand. Prüfe den Wert und trage ihn bei Bedarf erneut ein. Alles
  andere wurde gespeichert.

### Alle benutzten Bewertungsbögen als PDF

Über der Tabelle steht der Knopf **„Benutzte Bögen als PDF“**. Er lädt **alle Bewertungsbögen mit
Eintragungen** als eine PDF herunter, zum Speichern oder Ausdrucken. Aufbau wie der Papierbogen im
Desktop-Programm, mit den eingetragenen **Punkten**, dem **Status** (disqualifiziert, Abbruch) und den
**Notizen** und der angegebenen **Position des Gegenstands** in der Skizze. Ein Bogen zählt als
benutzt, sobald für den Teilnehmer ein Punktwert, „Disqualifiziert“, ein Abbruch, eine Position oder
eine Notiz gespeichert ist; Teilnehmer ohne Eintragung fehlen. Die Reihenfolge ist
die der Startnummern. Ein Einzelstarter-Bogen hat eine Seite, ein Dreikampf-Bogen zwei. Ist ein
Dreikampf erst teilweise bewertet (und weder disqualifiziert noch abgebrochen), kommt nur je Disziplin
mit Eintragung (Punkte oder Notiz) ein Blatt, Disziplinen ohne Eintragung fehlen. Die PDF hat dadurch
nicht immer eine gerade Seitenzahl je Teilnehmer: zum Ausdrucken deshalb einseitig drucken. Nach dem Tippen
erstellt der Server die PDF; das kann bei vielen Teilnehmern einige Sekunden dauern, die Seite bleibt
dabei stehen, und der Browser legt die Datei meist im Download-Ordner ab.

- **Filter:** Ist ein Filter (Art/LK, Start-Nr., Name oder Hund) gesetzt, enthält die PDF nur die
  gefilterten Teilnehmer.
- **Erst speichern:** Die PDF zeigt den **gespeicherten** Stand. Nicht gespeicherte Eingaben der
  Tabelle sind nicht enthalten – erst **„Alle speichern“**, dann den Knopf tippen.
- Ist noch nichts eingetragen, erscheint über der Tabelle ein Hinweis statt einer PDF.
- Eine lange Notiz wird auf dem Papierbogen gekürzt (mit „…“ und dem Hinweis „vollständig im Web“);
  die ganze Notiz steht im Online-Bewertungsbogen.

### Online-Bewertungsbogen je Disziplin

![Online-Bewertungsbogen: Punkte, Disqualifikation, Abbruch, Position des Gegenstands, Notiz und Gesamtpunktzahl](bilder/handbuch_web_bewertungsbogen.png)

Wer lieber wie auf dem Papierbogen arbeitet, öffnet den **Online-Bewertungsbogen** auf einem von
drei Wegen: in der Teilnehmerliste über die Links hinter **„Bewertungsbogen:“**, auf der Seite je
Teilnehmer über **„Bewertungsbogen … öffnen“** oder in der Ergebnistabelle. In der Tabelle steht in
jeder Zeile hinter **Suche** und **Anzeige** einer Disziplin der Knopf **„Bogen“**. Beim Dreikampf
gibt es drei Knöpfe je Zeile, damit jeder Richter sein Blatt für seine Disziplin ausfüllt; beim
Einzelstarter gibt es nur den Knopf seiner Disziplin. **„Bogen“ speichert zuerst alle Eingaben der
Tabelle** und öffnet dann den Bogen im selben Tab. Hat eine Zeile einen Fehler, wird wie bei „Alle
speichern“ nichts gespeichert und die Tabelle bleibt mit der markierten Zeile stehen. Hat jemand
anderes inzwischen einen Wert geändert (gelb markiert), ist alles andere gespeichert, der Bogen öffnet
sich aber erst beim nächsten Tippen auf „Bogen“, damit du den Konflikt zuerst siehst.

Oben stehen **Start-Nr., Art/LK, Teilnehmer, Hund, Verein und Datum, Disziplin** und der **zu suchende
Gegenstand** dieser Disziplin (die Zeile fehlt, wenn im Termin kein Gegenstand eingetragen ist). Darunter:

1. **Suchleistung – Punktzahl (0-60)** und **Anzeige – Punktzahl (0-40)** eintragen. Die Punkte landen
   direkt in den Ergebnisspalten – dieselben Werte, die auch die Tabelle zeigt. Beide Felder leeren
   löscht das Ergebnis der Disziplin; die anderen Disziplinen des Hundes bleiben unverändert. Ein
   Wert über dem Höchstwert (z. B. 84 bei Suche) färbt das Feld rot, darunter steht „Bitte eine ganze
   Zahl von 0 bis 60 eintragen.“; gespeichert wird erst nach der Korrektur.
2. Bei Bedarf **Disqualifiziert** anhaken oder einen **Abbruch** mit Grund wählen. Es gelten dieselben
   Regeln wie in der Tabelle (Sperre der Punkte bei Disqualifiziert oder, bis Ende 2026, Abbruch ohne Grund,
   Teilbewertung bei Abbruch mit Grund, ein Abbruch braucht einen Grund). Beides gilt für die ganze
   Prüfung des Teilnehmers, nicht nur für diese Disziplin. Nimmst du das Häkchen „Disqualifiziert“ heraus,
   sind die Punktefelder sofort frei; Rücknahme und neue Punkte werden in einem Speichern übernommen
   (darauf weist der Hinweis unter dem Häkchen hin).
3. Unter **„Position Gegenstand“** gibst du an, wo der Gegenstand lag, wie in der Skizze des
   Papierbogens. Beim **Trümmerfeld** und bei der **Fläche** ist das Suchgebiet in neun Felder geteilt
   (3 × 3, Feld 1 oben links bis Feld 9 unten rechts); du tippst das passende Feld an. Bei der
   **Behältnisstrecke** wählst du die **Behältnis-Nr.** (LK 1: 1–6, LK 2: 1–8, LK 3: 1–10) und die
   **Kammer-Nr.** (LK 1: 1–3, LK 2: 1–4, LK 3: 1–5). **„keine Angabe“** löscht die Angabe wieder. Die
   Angabe erscheint auf dem PDF-Bewertungsbogen in der Skizze. In LK 1 steht unter der Überschrift
   „LK 1: keine Verleitungen“. Ab LK 2 steht dort
   der **Verleitungs-Hinweis** wie auf dem Papierbogen, z. B. „(Eigengeruchsverleitung,
   5 Spielzeugverleitungen)“. Ab dem Prüfungsdatum 01.01.2027 stehen dort die Aufzählungspunkte der
   neuen Prüfungsordnung im Wortlaut, durch „•“ getrennt: Verleitungen, materialähnliche Gegenstände
   (LK 3), die Anleitung zur Eigengeruchsverleitung (Trümmerfeld und Behältnisstrecke) und bei der
   Behältnisstrecke, dass die Verleitungsbehältnisse variabel positioniert werden. Der PDF-Bogen zeigt
   denselben Text, nur die Anleitung zur Eigengeruchsverleitung der Behältnisstrecke ist dort aus Platzgründen
   gekürzt.
4. Im Feld **„Notiz zum Bogen (Besonderheiten)“** kannst du bis zu 500 Zeichen festhalten.
5. **„Speichern, nächster Start“** (der dunkle Hauptknopf, auch mit der Eingabetaste) speichert und
   öffnet gleich den Bogen derselben Disziplin für die **nächste Startnummer**, ob schon bewertet oder
   nicht. Wer das ist, steht direkt unter dem Knopf („Danach: Start-Nr. 2, …“); ist dieser Start in der
   Disziplin schon erledigt, steht dahinter „– bereits bewertet“, „– disqualifiziert“ oder „– Abbruch“. Kam der Bogen aus
   einer gefilterten Tabelle, geht es nur innerhalb des Filters weiter. Oben steht dann z. B. „Gespeichert: Start-Nr. 1, Muster, Anna. Weiter mit dem nächsten
   Start.“ Nach der letzten Startnummer der Disziplin geht es zurück dorthin, wo du den Bogen
   geöffnet hast, mit dem Hinweis „Das war der letzte Start in dieser Disziplin.“
6. **„Speichern und zurück …“** führt dorthin zurück, wo du den Bogen geöffnet
   hast: zur Zeile in der Tabelle, zur Teilnehmerliste (mit z. B. „Gespeichert: Start-Nr. 1, Muster, Anna.“) oder zur Seite
   des Teilnehmers (mit „Bewertungsbogen gespeichert.“).
7. **„Nur speichern“** bleibt auf dem Bogen. Oben bestätigt z. B. „Gespeichert: Start-Nr. 1, Muster, Anna.
   Gesamtpunktzahl Flächensuche: 82, Status: gespeichert.“ Darunter erscheinen die **Gesamtpunktzahl** der Disziplin
   (Suche plus Anzeige, sobald beides gespeichert ist; bei einer Disqualifikation mit „(wird nicht gewertet)“),
   der **Status** und die **Wertnote**: beim Einzelstarter die der Disziplin, beim Dreikampf erst, wenn alle
   drei Disziplinen vollständig eingetragen sind. Bei Prüfungen ab dem 01.01.2027 steht dort auch, in welchen
   Starts derselbe Hund ebenfalls disqualifiziert ist („Gleicher Hund auch disqualifiziert in Start-Nr. …“).
8. **Nur beim Dreikampf:** **„Speichern, weiter mit …“** (je ein Knopf für die beiden anderen Disziplinen
   desselben Hundes, z. B. „Speichern, weiter mit Flächensuche“) speichert zuerst und öffnet dann den Bogen
   dieser Disziplin; oben steht dort die bisherige Disziplin, z. B. „Gespeichert: Trümmerfeld.“ bzw. „Keine
   Änderungen zu speichern (Trümmerfeld).“ Bei einem Fehler
   bleibt der Bogen wie bei den anderen Knöpfen mit der Meldung stehen.

Der Link **„Abbrechen / Zurück (ohne Speichern)“** unter den Knöpfen verlässt den Bogen ohne
Speichern auf demselben Weg wie „Speichern und zurück …“.

Bei einem Fehler (z. B. nur die Suche ausgefüllt, ein Wert über dem Höchstwert, eine zu lange Notiz)
wird nichts gespeichert, deine Eingaben bleiben stehen. Hat in der Zwischenzeit ein anderer Richter
dieselben Punkte, Disqualifiziert/Abbruch, die Position oder die Notiz geändert, wird dieser Wert nicht
überschrieben: Der Bogen zeigt den aktuellen Stand mit einem Hinweis.

**Notizen, Position und Desktop:** Notizen und Positionsangaben werden im Web gespeichert und mit
**„Ergebnisse aus Web holen…“** in die Termin-Datei übernommen; der Bericht nennt, wie viele es waren.
Beide stehen auf dem PDF-Bewertungsbogen. Die Notizen zeigt die Ergebniserfassung des
Desktop-Programms außerdem als kleines Notiz-Symbol an der Disziplin (siehe Kapitel 7).

## 12. Für die Prüfungsleitung: Termin im Web veröffentlichen

Die Web-Version ist optional und braucht einen eigenen Server. Die Einrichtung beschreibt
[README_CONTAINER.md](../README_CONTAINER.md). Termin, Teilnehmer, Zeitplan und Druck bleiben im
Desktop-Programm; im Web werden nur Ergebnisse eingetragen.

![Admin-Seite „Termine verwalten“ der Web-Version](bilder/handbuch_web_admin_termine.png)

### Direkt aus dem Desktop-Programm (Reiter „Datensicherung“, Gruppe „Web-Version“)

Das Desktop-Programm kann den Termin selbst auf den Web-Server laden und die Ergebnisse
zurückholen – ohne Umweg über den Browser und ohne Datei hin- und herzukopieren. Die drei Knöpfe
heißen **„Ins Web veröffentlichen…“**, **„Ergebnisse aus Web holen…“** und **„Web-Verbindung…“**.
Sie gelten nur für Termine als Datei und sind in der Demoprüfung gesperrt.

![Dialog „Web-Verbindung“ mit Adresse, Benutzername, Passwort und bestätigtem Fingerabdruck](bilder/handbuch_web_verbindung.png)

**Einmalig: Web-Verbindung einrichten**

1. **„Web-Verbindung…“** öffnen und die **Adresse** des Servers eintragen, z. B.
   `https://localhost:5443` (auf dem Rechner, auf dem der Server läuft) oder
   `https://<Rechnername>:5443`. Es sind nur Adressen mit `https://` erlaubt.
2. **Benutzername** und **Passwort** eines Administrator-Kontos der Web-Version eintragen.
3. **„Fingerabdruck vom Server holen…“**: Der Server hat ein eigenes Zertifikat. Das Programm
   zeigt dessen Fingerabdruck in Zweierblöcken (`AB:CD:…`). **Vergleiche ihn mit dem
   Fingerabdruck, den dir der Betreiber des Servers nennt**, und bestätige nur, wenn beide
   übereinstimmen. Ab dann prüft das Programm bei jeder Verbindung, ob es noch derselbe Server
   ist, bevor es etwas sendet. Weicht der Fingerabdruck später ab, bricht es mit einer deutlichen
   Warnung ab: Dann wurde das Zertifikat erneuert, oder jemand hört mit. Frage in dem Fall beim
   Betreiber nach, bevor du den neuen Fingerabdruck bestätigst. Bestätigst du einen neuen
   Fingerabdruck, entfernt das Programm das gespeicherte Passwort dieses Servers und fragt einmal
   neu danach.
4. Mit **„Verbindung testen“** prüfst du die Zugangsdaten, mit **„OK“** speicherst du.

**Passwort im Windows-Tresor:** Mit dem Haken **„Passwort merken“** (Standard) legt das Programm
das Passwort im Windows-Tresor (Anmeldeinformationsverwaltung) deines Benutzerkontos ab, nicht in
den Einstellungen. **„Gespeichertes Passwort vergessen“** entfernt es wieder. Wird ein
gespeichertes Passwort vom Server abgelehnt, vergisst das Programm es und fragt neu.

**Ohne „Passwort merken“** (oder auf Rechnern ohne Windows-Tresor, dann steht das unter dem Haken)
behält das Programm das Passwort nur im Arbeitsspeicher, bis du es beendest: Ein Passwort, das du
im Dialog „Web-Verbindung“ oder bei der ersten Abfrage eingibst, wird beim nächsten Veröffentlichen
oder Zurückholen nicht erneut abgefragt. Es wird nie auf die Festplatte geschrieben und verworfen,
wenn du den Termin wechselst, die Verbindungsdaten änderst, „Gespeichertes Passwort vergessen“
drückst oder der Server es ablehnt. Lässt du das Passwortfeld im Dialog leer, steht dort ein Hinweis:
Das Programm fragt dann beim ersten Veröffentlichen oder Zurückholen danach.

**Vor der Prüfung: „Ins Web veröffentlichen…“**

1. Alle Teilnehmer haben eine **Startnummer**; ungespeicherte Eingaben in der Ergebniserfassung
   werden vorher geklärt.
2. Das Programm zeigt, welcher Termin mit wie vielen Teilnehmern übertragen wird (als „keine
   Teilnahme“ markierte werden nicht übernommen). Nach deiner Bestätigung lädt es
   eine Kopie der Termin-Datei hoch; deine Datei bleibt unverändert.
3. Das Programm merkt sich, welcher Servertermin zu dieser Datei gehört. Meldet der Server einen
   möglichen **Doppeleintrag** (gleicher Termin schon veröffentlicht), steht der Hinweis im
   Meldungsfenster.

**Nach der Prüfung: „Ergebnisse aus Web holen…“**

1. Ist der Datei noch kein Servertermin zugeordnet, bietet das Programm die Terminliste des
   Servers zur Auswahl an (der passende Termin ist vorgewählt).
2. Nach der Bestätigung legt das Programm **zuerst automatisch eine Kopie** deiner Termin-Datei an
   (Ordner „Auto-Sicherung“) und arbeitet dann die Web-Ergebnisse über die **Startnummer** ein.
   Konnte die Kopie nicht angelegt werden, fragt es nach, ob du trotzdem fortfahren willst.
3. Ein Bericht nennt, bei wie vielen Teilnehmern sich in der Datei etwas geändert hat und wie viele
   **unverändert** blieben (z. B. „9 Teilnehmer geändert, 3 unverändert“ – die Frage davor nennt
   alle Teilnehmer aus dem Web), wie viele **Notizen** zum Bewertungsbogen übernommen wurden (sie
   stehen auf dem PDF-Bewertungsbogen und als Notiz-Symbol in der Ergebniserfassung) bzw. im Web
   gelöscht und deshalb auch in der Datei entfernt wurden, wie viele **Positionsangaben** (Skizze)
   übernommen wurden (eine Behältnis-Angabe, die nach einer Umstufung nicht mehr zur Leistungsklasse
   passt, wird verworfen und genannt), und nur dann,
   wenn es vorkam: welche Teilnehmer übersprungen, nicht gefunden oder **nicht übernommen** wurden
   (anderer Name, anderer Hund oder andere Prüfung unter derselben Startnummer) und welche Disziplinen im Web leer, in der
   Datei aber gefüllt waren (der Wert der Datei bleibt dann erhalten). In der Rückfrage steht der
   Servertermin mit Verein, Ort und Datum.

   ![Bericht nach „Ergebnisse aus Web holen“](bilder/handbuch_web_bericht.png)

4. **Disqualifikation und Abbruch (mit Abbruchgrund) werden übernommen.** Der Web-Stand ersetzt
   dabei die Werte der Datei, auch ein in der Datei gesetzter Status wird zurückgenommen, wenn er
   im Web nicht gesetzt ist. Der Bericht nennt die Teilnehmer, deren Status sich geändert hat.

### Bisheriger Weg: Veröffentlichen und Zurückholen im Browser

Dieser Weg funktioniert weiterhin und ist die Alternative, wenn das Desktop-Programm den Server
nicht erreicht.

Als Administrator erreichst du oben die Seiten **„Termine verwalten“** (Termine veröffentlichen,
zurückholen, löschen) und **„Benutzer“**. **„Termin wechseln“** wählt dagegen nur aus, mit welchem
veröffentlichten Termin du gerade arbeitest. Bist du schon angemeldet, führt die Startadresse direkt
zur Teilnehmerliste (bzw. zur Terminauswahl). Knöpfe, die etwas endgültig entfernen (**„Termin
löschen“**, **„Löschen“** bei den Benutzern), sind rot umrandet; Fehlermeldungen stehen in einem
roten Kasten mit Warnzeichen.

**Benutzer anlegen:** Unter „Benutzer“ je Richter ein Konto mit der Rolle
**„Nur Eintragen (Ergebnisse erfassen)“** anlegen (Passwort mindestens 8 Zeichen; das steht auch direkt am
Passwortfeld, ebenso bei der Ersteinrichtung). Danach bestätigt
die Seite oben „Benutzer „…“ wurde angelegt.“

**Vor der Prüfung – veröffentlichen:**

1. Alle Teilnehmer haben eine **Startnummer** (der Abgleich läuft darüber).
2. Unter „Termine verwalten“ bei **„Termin-Datei“** die `.sqlite`-Datei des Termins aus dem Termine-Ordner
   wählen und **„Veröffentlichen“** klicken. Der Browser merkt sich seinen eigenen letzten
   Ordner; den Termine-Ordner der Desktop-Version (`%USERPROFILE%\SHS-Pruefungsprogramm\Termine`)
   erreichst du, indem du diesen Pfad im Dateidialog in die Adressleiste einfügst. Er steht auch
   als Hinweis unter dem Feld.

**Nach der Prüfung – Ergebnisse zurückholen:**

1. **Zuerst** im Desktop-Programm alle Ergebnisse speichern und das Programm schließen (oder
   einen anderen Termin öffnen). Die zurückgeholte Datei entspricht dem Stand beim Hochladen plus
   den Web-Ergebnissen – was du danach noch im Desktop-Programm änderst, ginge beim Ersetzen
   verloren.
2. Beim Termin dieselbe `.sqlite`-Datei wählen und **„Ergebnisse zurückholen“** klicken.
3. Der Bericht zeigt, wie viele Teilnehmer sich geändert haben und wie viele unverändert blieben
   (z. B. „9 Teilnehmer geändert, 3 unverändert.“) und welche Startnummern
   übersprungen oder nicht gefunden wurden.
4. Die angebotene Datei **herunterladen** – der Link funktioniert nur einmal – und damit die
   ursprüngliche Termin-Datei im Termine-Ordner ersetzen. Achte auf den Dateinamen: Der Browser
   speichert sie meist im Download-Ordner, eventuell mit Zusatz wie „(1)“. Benenne sie dann so
   um wie die ursprüngliche Datei.

Regeln beim Zurückholen: Ergebnisse werden über die **Startnummer** zugeordnet; passen Name oder
Hund nicht zusammen, wird nichts übernommen. Web-Werte überschreiben die Werte in der Datei,
im Web leere Disziplinen behalten den Wert aus der Datei. **Disqualifikation und Abbruch (mit
Grund) werden übernommen**; hier gilt der Web-Stand und ersetzt den Status der Datei. Beim
Veröffentlichen wird ein bereits gesetzter Status ins Web mitgenommen.

## 13. Häufige Fragen und Probleme

**„Startnummer bereits vergeben“ beim Speichern eines Teilnehmers.**
Die Meldung nennt, wer die Nummer hat. Andere Nummer wählen, „Startnummer steht noch nicht fest“
ankreuzen oder in der Liste „Startnummer tauschen…“ verwenden.

**Ein Termin erscheint im Startbildschirm als „… (nicht lesbar)“, beim Öffnen kommt „Datei beschädigt“.**
Die Datei ist beschädigt oder keine Termin-Datei. Stelle den Termin aus deiner letzten
Datensicherung wieder her („Als Kopie importieren“, wenn du den Stand vergleichen willst).
Beim Import von Teilnehmern aus einem anderen Termin wird die gewählte Datei zusätzlich auf
Beschädigungen geprüft; eine beschädigte Datei meldet der Dialog statt ihrer Teilnehmer.

**Ein Termin erscheint als „… (ungewöhnlich groß)“ oder „… (nicht lesbar: zu aufwendig zu prüfen)“.**
Ein Termin ist normalerweise deutlich kleiner als 1 MB. Eine Datei über 50 MB lässt sich trotzdem
öffnen; vorher fragt das Programm „ungewöhnlich groß, trotzdem öffnen?“. Bei einer sehr großen
Datei kann das Öffnen dann eine Weile dauern. In der Import-Auswahl erscheint sie nicht. „Zu aufwendig zu prüfen“ heißt: Schon das Lesen der Grunddaten dauerte
ungewöhnlich lange. Eine solche Datei stammt vermutlich nicht aus diesem Programm und wird nicht
geöffnet.

**Ich habe das Passwort der Datensicherung vergessen.**
Das lässt sich nicht wiederherstellen. Erstelle eine neue Sicherung und notiere das Passwort
sicher.

**Warum ist bei ED nur ein Gegenstand eingebbar?**
Bei einer Einzeldisziplin wird nur in einer Disziplin gesucht – daher gibt es in jeder
Leistungsklasse genau einen Gegenstand (siehe [Kapitel 4](#suchgegenstände)). Steht im Feld etwas
wie „Schlüsselbund, Socke“ oder „Socke und Korken“, fragt das Programm beim Speichern nach.

**Ich sehe den Termin nach einer Wiederherstellung nicht.**
Wiederhergestellte Termine erscheinen erst beim nächsten „Anderen Termin öffnen…“.

**Ein Termin lässt sich nicht öffnen – was nun?**
Das Programm prüft eine Termin-Datei vor dem Öffnen und nennt den Grund. Ist sie
**schreibgeschützt** (z. B. auf einem schreibgeschützten USB-Stick), kopiere sie an einen
beschreibbaren Ort (z. B. in den Termine-Ordner) und öffne sie dort. Ist sie **keine Termin-Datei**
oder **beschädigt**, stelle den Termin aus deiner letzten Datensicherung wieder her. Nach einem
Absturz oder Stromausfall mitten im Speichern stellt das Programm beim Öffnen den zuletzt
gespeicherten Stand selbst wieder her.

**Kann ich auf mehreren Rechnern arbeiten?**
Ja, über die Datensicherung (siehe [Kapitel 10](#10-datensicherung)). Gleichzeitig am selben
Termin arbeiten geht mit dem Desktop-Programm nicht – dafür gibt es die Web-Version.

**Es erscheint „Unerwarteter Fehler“ oder das Programm hat sich ohne Meldung beendet.**
Bereits gespeicherte Daten bleiben erhalten. Das Programm schreibt solche Fehler in die Datei
`absturzprotokoll.txt` im Ordner `SHS-Pruefungsprogramm` in deinem Benutzerprofil (neben dem
Ordner `Termine`); wird sie zu groß, heißt die ältere Fassung `absturzprotokoll.alt.txt`. Für eine Fehlermeldung (siehe unten) musst du die Datei nicht suchen:
**„Fehlerbericht kopieren“** im Fehlerfenster bzw. **„Diagnose kopieren“** im Fenster
**„Version“** (Bereich „Für Fehlermeldungen“) legt Version, System und das Ende des Protokolls in die Zwischenablage – zum
Einfügen in die Meldung. Dein Benutzerordner wird dabei durch `~` ersetzt, dein Benutzername
durch `<Benutzer>` (ein sehr kurzer Name wie „max“ nur in Pfadangaben, damit Text wie `max(`
lesbar bleibt); kurz durchsehen, ob trotzdem echte Teilnehmerdaten darin stehen. **„Protokoll-Ordner öffnen“** zeigt die Datei.

**Funktioniert meine Installation vollständig?**
Das Programm kann sich selbst prüfen, ohne deine Termine anzufassen. Unter Windows dazu im
Startmenü „Ausführen“ (Windows-Taste + R) öffnen und eingeben:
`"%LOCALAPPDATA%\Programs\SHS-Pruefungsprogramm\SHS-Pruefungsprogramm.exe" --selbsttest`
(bzw. den Pfad, unter dem du es installiert hast). Nach etwa einer halben Minute steht das
Ergebnis in der Datei `shs_selbsttest.log` im Temp-Ordner (Windows-Taste + R, `%TEMP%`
eingeben). Unter macOS bzw. Linux im Terminal eingeben (das Ergebnis steht dann in
`shs_selbsttest.log` in deinem Benutzerordner):

- macOS: `/Applications/SHS-Pruefungsprogramm.app/Contents/MacOS/SHS-Pruefungsprogramm --selbsttest ~/shs_selbsttest.log`
- Linux (.deb): `shs-pruefungsprogramm --selbsttest ~/shs_selbsttest.log`
- Linux (AppImage, im Ordner der Datei): `./SHS-Pruefungsprogramm-*.AppImage --selbsttest ~/shs_selbsttest.log`

„ERGEBNIS: alles OK“ heißt: Termine, Auswertung, PDFs, Formular-Import,
Datensicherung, Oberfläche, Programmsymbol und Diagnose funktionieren. Bei einer Fehlermeldung die Datei bitte an die
Fehlermeldung anhängen (siehe unten).

### Tastenkürzel

| Wo | Taste | Wirkung |
|---|---|---|
| überall | **F1** (am Mac Cmd+?) oder Knopf **„Hilfe“** | Hilfe zum aktuellen Reiter |
| Hauptfenster | **Strg+N** | Teilnehmer hinzufügen (springt zum Reiter „Teilnehmer“) |
| Hauptfenster | **Strg+F** (am Mac Cmd+F) | ins Suchfeld des Reiters (Teilnehmer, Ergebniserfassung, Auswertung; im Startbildschirm die Terminsuche) |
| Hauptfenster | **Strg+1** bis **Strg+9** | zum 1. bis 9. Reiter wechseln |
| Startbildschirm | **Enter** | markierten Termin öffnen; ist keiner markiert, „Neuen Termin anlegen…“ |
| Demoprüfung | **Enter** | „Weiter“ |
| Teilnehmer | **Strg+Z** | letztes Löschen bzw. Startnummern-Zurücksetzen rückgängig machen |
| Hilfe | **Strg+F** (am Mac Cmd+F) | ins Suchfeld |
| Teilnehmer | **Entf** | markierte Teilnehmer löschen (nach Rückfrage) |
| Teilnehmer | **Strg-Klick**, **Umschalt-Klick**, **Strg+A** | mehrere bzw. alle sichtbaren Zeilen markieren |
| Teilnehmer | **Doppelklick** auf eine Zeile | „Bearbeiten…“ öffnen |
| Teilnehmer, Ergebniserfassung, Auswertung | **Rechtsklick** auf eine Zeile | Menü mit den Aktionen der Knöpfe |
| Ergebniserfassung | Zahl tippen, **F2** (am Mac Enter) oder **Doppelklick**, **Enter**, **Esc** | Wert ersetzen, ändern, übernehmen, verwerfen |
| Ergebniserfassung | **Tab** / **Umschalt+Tab** | nächste / vorige Eingabe |
| Ergebniserfassung | **Leertaste** | Liste „Disqualifiziert“ bzw. „Abbruch“ aufklappen |
| Ergebniserfassung | **Entf** / **Rücktaste** | Zelle leeren bzw. Disqualifikation oder Abbruch zurücknehmen |
| Ergebniserfassung | **Strg+S** (am Mac Cmd+S) | alle Ergebnisse speichern |
| Rückfragen | **Enter** / **Esc** | vorgegebene Antwort (bei Datenänderungen „Nein“) / abbrechen |

### Einstellungen (Menü „Einstellungen“)

![Menü „Einstellungen“ mit den zwei Schaltern](bilder/handbuch_einstellungen_menue.png)

Im Hauptfenster gibt es neben „Ansicht“ und „Hilfe“ das Menü **Einstellungen** mit zwei Schaltern. Beide werden pro Windows-Benutzer gespeichert und gelten beim nächsten Start weiter.

| Schalter | Standard | Wirkung |
|---|---|---|
| **Vor dem Löschen von Teilnehmern eine Sicherung anlegen** | an | Vor jedem Löschen entsteht eine Kopie des Termins im Ordner „Auto-Sicherung“ (getrennt von den normalen Kopien, die letzten 5 je Termin; normales Starten und Beenden verdrängt sie nicht). Mit **„Aus Sicherung holen…“** im Reiter Teilnehmer lassen sich gelöschte Teilnehmer daraus zurückholen, auch nach dem Beenden (Kapitel 4). |
| **Dateien ohne Nachfrage im Ablageort speichern** | an | PDFs und Dateien landen mit dem vorgeschlagenen Namen im Ablageort, ohne Frage nach dem Speicherort; eine vorhandene Datei wird nie überschrieben. Dieselbe Einstellung steht als Haken im Reiter „Ausdrucke/Export“ (Kapitel 9). |

Das Menü „Ansicht“ stellt Design und Schriftgröße ein. Unabhängig von den Schaltern fragt das Programm beim **Beenden** nach, wenn gerade Teilnehmer gelöscht wurden und „Rückgängig“ das noch zurücknehmen könnte.

### Bedienung ohne Maus und mit Bildschirmleser

Das Programm lässt sich vollständig mit der Tastatur bedienen: **Tab** und **Umschalt+Tab** wechseln zwischen den Feldern und Knöpfen, **Leertaste** und **Enter** lösen Knöpfe aus, die Pfeiltasten bewegen sich in Tabellen und Listen. Die Aktionen der Rechtsklick-Menüs in den Listen gibt es auch als Knöpfe, und das Ziehen im Zeitplan ersetzen „Hoch“ und „Runter“. Dazu gibt es drei Schriftgrößen und das Design „Hoher Kontrast“ im Menü „Ansicht“.

Felder, Filter, Tabellen und Knöpfe, die nur ein Symbol tragen, haben einen Namen, den ein Bildschirmleser vorliest (zum Beispiel „Filter nach Startnummer“ oder „Spalte nach links verschieben“). Ein automatischer Test prüft das bei jeder Änderung; ob die Ansage mit dem Bildschirmleser deines Rechners gut klingt, ist nicht geprüft. Rückmeldungen dazu bitte wie unten beschrieben melden.

### Fehler melden oder Wunsch äußern

Bitte über die [Issues auf GitHub](https://github.com/mbruver-source/SHS/issues/new/choose) mit
den Vorlagen **„Fehler melden“** bzw. **„Idee / Wunsch“**. Hilfreich sind die Diagnose
(Button „Version“ → **„Diagnose kopieren“**), die Schritte bis zum Fehler und ein Screenshot. **Bitte keine echten
Teilnehmerdaten** in Meldungen oder Screenshots.

## 14. Die erste Prüfung Schritt für Schritt

Dieses Kapitel begleitet dich einmal durch eine ganze Prüfung – vom ersten Start bis zur
Sicherung. Fett gedruckt ist immer genau das, was auf dem Bildschirm steht und was du
anklickst. Ein **„Reiter“** ist eine der Registerkarten oben im Programmfenster
(„Teilnehmer“, „Formular-Import“, „Zeitplan“ …) – ein Klick darauf zeigt die jeweilige Seite.

> **Tipp für den Anfang:** Schau dir zuerst die [Demoprüfung](#demoprüfung) an (Button
> **„Demoprüfung“**). Sie zeigt den ganzen Ablauf in wenigen Minuten. Danach probierst du
> alles einmal gefahrlos mit erfundenen Teilnehmern selbst aus, bevor es ernst wird (siehe
> [Ausprobieren mit Beispieldaten](#ausprobieren-mit-beispieldaten)). Den Probe-Termin
> löschst du danach einfach wieder.

### Schritt 1: Den Termin anlegen (einige Wochen vorher)

1. Programm starten. Du siehst den Startbildschirm mit der Liste deiner Termine (beim ersten
   Mal ist sie leer).
2. Auf **„Neuen Termin anlegen…“** klicken. (Hattet ihr schon einen Termin, übernimmt die Zeile
   **„Richter und Angebot übernehmen aus:“** die Richter und angebotenen Prüfungen von dort; alles
   andere trägst du wie unten neu ein.)
3. Eintragen:
   - **Austragender Verein** und **Datum** (z. B. 14.11.2026) – diese beiden sind Pflicht.
   - **Ort** – er steht später auf dem Anmeldeformular.
   - Die Namen der Richter bei **Richter 1**, **Richter 2** … – daraus entstehen später die
     Spalten im Zeitplan.
   - **Verband** und **Meldestelle** (an wen die Anmeldungen gehen, z. B. Name und E-Mail).
   - Bei **Angebotene Prüfungen** einen Haken bei jeder Prüfung setzen, die ihr anbietet.
   - Bei **Startnummern-Bereiche** je Prüfung einen Nummernbereich, z. B. DK LK 1:
     1 bis 20. Damit verteilt das Programm später die Startnummern von selbst.
4. Den vorgeschlagenen **Speicherort** nicht ändern und auf **„OK“** klicken. Der Termin
   öffnet sich.

Alles, was du jetzt noch nicht weißt, trägst du später im Reiter **„Verwaltung“** über
**„Veranstaltungsdaten bearbeiten…“** nach.

### Schritt 2: Das Anmeldeformular verschicken

1. Reiter **„Ausdrucke/Export“** anklicken.
2. Auf **„Anmeldeformular (PDF)…“** klicken. Ab Werk speichert das Programm die Datei ohne
   Nachfrage im Ablageort (Haken „Dateien ohne Nachfrage im Ablageort speichern“); hast du den
   Haken herausgenommen, fragt es nach dem Speicherort, dann **„Speichern“** wählen.
3. Es erscheint ein Fenster, wo die Datei liegt. Mit **„Ordner zeigen“** siehst du sie im
   Dateimanager (Explorer bzw. Finder) und kannst sie z. B. an eine E-Mail anhängen.
4. Die Teilnehmer füllen das Formular am Computer aus, speichern es und schicken es zurück.

### Schritt 3: Die Anmeldungen einlesen

Die zurückgeschickten Formulare speicherst du in einem Ordner, z. B. auf dem Desktop. Dann:

1. Reiter **„Formular-Import“** anklicken.
2. Auf **„Anmeldeformulare (PDF) importieren…“** klicken, die Dateien auswählen (mehrere auf
   einmal gehen mit gedrückter Strg-Taste) und **„Öffnen“** klicken.
3. Das Programm zeigt, was übernommen wurde und was nicht – mit Grund. Bei „nicht
   angeboten“ oder fehlenden Angaben am besten kurz beim Teilnehmer nachfragen.
4. Danach fragt das Programm, ob es die Startnummern gleich vergeben soll: **„Ja“**. (Das
   klappt, wenn du in Schritt 1 die Startnummern-Bereiche eingetragen hast.) Nennt die Meldung
   eine mögliche Ummeldung, steht die Frage auf „Nein“: dann erst die Ummeldung klären und die
   Startnummern danach über „Fehlende Startnummern vergeben…“ vergeben.

Kommt eine Anmeldung per Telefon, auf Papier oder als Foto, legst du den Teilnehmer von Hand
an: Reiter **„Teilnehmer“** → **„Teilnehmer hinzufügen…“** → Felder ausfüllen → **„OK“**.
Eine Liste aus Excel liest du über **„Teilnehmerliste einlesen (Excel/CSV)…“** ein (siehe
[Kapitel 5](#teilnehmerliste-aus-excel-übernehmen)). Auch danach fragt das Programm, ob es
die Startnummern gleich vergeben soll. Wer schon in der Liste steht, wird beim erneuten
Einlesen nicht doppelt angelegt.

### Schritt 4: Startnummern und Zahlungen im Blick behalten

Im Reiter **„Teilnehmer“** siehst du alle Gemeldeten.

- **Fehlt jemandem noch eine Startnummer,** auf **„Fehlende Startnummern vergeben…“** klicken.
- **Ist die Prüfungsgebühr eingegangen,** den Teilnehmer anklicken und
  **„Bezahlt umschalten“** wählen. Mehrere auf einmal markierst du mit gedrückter Strg-Taste.
- **Etwas ändern:** Doppelklick auf den Teilnehmer, ändern, **„OK“**.
- **Startnummern tauschen:** beide Teilnehmer mit gedrückter Strg-Taste markieren und
  **„Startnummer tauschen…“** klicken.
- In der Spalte **„Anmerkungen“** steht, was noch fehlt. Orange heißt: bitte vor dem
  Prüfungstag erledigen (z. B. die Chipnummer). Graue Hinweise sind nur Erinnerungen.

### Schritt 5: Den Zeitplan machen (etwa eine Woche vorher)

1. Reiter **„Zeitplan“** anklicken. Die Richter aus Schritt 1 stehen schon als Spalten da
   (sonst mit **„Richter hinzufügen“** anlegen).
2. Oben bei **„Zeitplan-Start (HH:MM)“** die Uhrzeit eintragen, z. B. 08:30, und
   **„Startzeit speichern“** klicken.
3. Auf **„Automatisch verteilen…“** klicken. Für die Mittagspause den Haken bei
   **„Mittagspause einplanen um“** setzen, Uhrzeit (z. B. 12:00) und Dauer eintragen, dann
   **„Verteilen“**. Das Programm verteilt alle Teilnehmer auf die Richter und meldet z. B. „Alle
   4 Prüfungen mit 7 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“
4. Ist eine Zeile **rot mit Warndreieck**, steht ein Team zur selben Zeit an zwei Stellen. Dann die
   Blöcke mit **„Hoch“** / **„Runter“** verschieben.
5. Eine weitere Pause später: auf **„Pause hinzufügen…“** klicken, die Dauer eintragen, den
   Haken bei **„Bei allen Richtern einfügen, um“** setzen, die Uhrzeit eintragen und **„OK“**
   klicken. Ist ein Richter schon vorher fertig, bekommt er keine Pause – das Programm sagt dir,
   bei wem. Ein erneutes „Automatisch verteilen…“ ersetzt den ganzen Plan; nur die Mittagspause
   aus dem Verteilen-Dialog ist dann wieder vorbelegt.
6. Mit **„Zeitplan (PDF)…“** speichern und den Richtern schicken.

### Schritt 6: Kurz vor der Prüfung

1. Im Reiter **„Teilnehmer“** prüfen, ob die Spalte „Anmerkungen“ noch Orangenes zeigt.
2. Im Reiter **„Ausdrucke/Export“** ausdrucken:
   - **„Bewertungsbögen – alle Teilnehmer (PDF)…“** für die Richter,
   - **„Übersicht für Prüfungsleitung (PDF)…“** (wer hat bezahlt, Impfungen),
   - bei Bedarf **„Chipnummernliste (PDF)…“**.
3. Einmal eine Sicherung machen (siehe Schritt 9) – sicher ist sicher.

### Schritt 7: Am Prüfungstag

- **Jemand ist nicht gekommen:** Reiter **„Teilnehmer“** → den Teilnehmer anklicken →
  **„Keine Teilnahme“**. Bitte **nicht löschen** – so bleibt alles nachvollziehbar.
- **Ergebnisse eintragen:** Reiter **„Ergebniserfassung“**. In der Zeile des Teilnehmers je
  Disziplin bei **„Suche“** (0 bis 60) und **„Anzeige“** (0 bis 40) die Punkte eintippen.
  Bei einer Disqualifikation in der Spalte **„Disqualifiziert“** den Eintrag bzw. Grund wählen.
- **Speichern:** Gelbe Zeilen sind noch nicht gespeichert. Klicke regelmäßig auf
  **„Alle Ergebnisse speichern“** (oder drücke **Strg+S**).

### Schritt 8: Nach der Prüfung

1. Reiter **„Auswertung“**: Hier steht die Rangliste mit Punkten, Wertnote und Platz.
2. Reiter **„Ausdrucke/Export“**: **„Ergebnisliste (PDF)…“**, **„Etiketten (PDF)…“** (zum Aufkleben in
   die Leistungshefte) und **„Statistik (PDF)…“** speichern und drucken.

### Schritt 9: Sichern

1. Reiter **„Datensicherung“** → **„Sicherung erstellen…“**.
2. Auf Wunsch **„Mit Passwort schützen“** ankreuzen und ein Passwort zweimal eingeben.
   Schreib es dir auf und bewahre es **nicht** zusammen mit dem USB-Stick auf – ein
   vergessenes Passwort kann niemand wiederherstellen. Ohne Passwort ist die Sicherung
   unverschlüsselt; für einen USB-Stick deshalb besser ein Passwort wählen.
3. Als Speicherort z. B. den USB-Stick wählen und **„Speichern“** klicken. Liegt die Sicherung
   zunächst auf diesem Rechner, kopiere sie danach auf einen USB-Stick oder einen anderen Rechner –
   darauf weist auch die Meldung am Ende hin.

Geschafft! Wenn unterwegs etwas nicht klappt, hilft [Kapitel 13](#13-häufige-fragen-und-probleme)
oder der Button **„Hilfe“** oben rechts im Programm (bzw. **F1**).

## 15. Glossar: Wörter kurz erklärt

| Wort | Bedeutung |
|---|---|
| **Abbruch (Abbr.)** | Die Prüfung wurde abgebrochen, mit Grund laut PO (Ungehorsam, Verletzung des Hundes, Krankheit, Verletzung des Hundeführers, ab 01.01.2027 auch Fehlverhalten des Hundes/Hundeführers). Es zählen die bis dahin eingetragenen Punkte (Teilbewertung), aber kein Platz; das Team zählt bei „von x“ mit. |
| **Ablageort / Ordner „Ausdrucke“** | Der Ordner, in dem das Programm deine PDFs speichert (ab Werk ohne Nachfrage) bzw. vorschlägt: `Termine\Ausdrucke\<Termin>`. |
| **Anmerkungen** | Spalte im Reiter „Teilnehmer“, die zeigt, was bei einem Teilnehmer noch fehlt. |
| **Behältnisstrecke, Flächensuche, Trümmerfeld** | Die drei Suchdisziplinen. |
| **Chip-Nr.** | Die Nummer des Mikrochips des Hundes, um ihn am Prüfungstag eindeutig zu erkennen. |
| **CSV-Datei** | Eine einfache Tabellendatei. Excel kann sie öffnen und speichern („Speichern unter“ → „CSV“). |
| **Disqualifiziert (Disq./DISQ)** | Das Team wurde von der Prüfung ausgeschlossen, wahlweise mit Grund (mangelhafte Sozialverträglichkeit, unsportliches Verhalten des Hundeführers). Kein Platz und keine Punkte, das Team zählt aber bei „von x“ mit. Ab 01.01.2027 gilt eine Disqualifikation für alle Starts des Hundes an diesem Tag. |
| **DK (Dreikampf)** | Der Hund wird in allen drei Disziplinen geprüft. |
| **ED (Einzeldisziplin)** | Der Hund wird nur in einer Disziplin geprüft. |
| **Gegenstand / „gesucht in“** | Der Gegenstand, den der Hund suchen soll, und die Disziplin, in der er versteckt wird. |
| **KI / Prompt** | KI ist ein Programm wie ChatGPT oder Claude. Der „Prompt“ ist der Text, den du dort hineinkopierst, damit die KI Formulare in eine Liste umwandelt. Nur nötig, wenn du diesen Weg nutzt. |
| **LK (Leistungsklasse)** | Die Schwierigkeitsstufe 1, 2 oder 3. |
| **Markieren** | Eine Zeile anklicken. Mehrere Zeilen: mit gedrückter Strg-Taste nacheinander anklicken. |
| **Meldestelle** | Wer die Anmeldungen entgegennimmt – steht auf dem Anmeldeformular. |
| **nB (nicht bestanden)** | Mindestens eine Disziplin hat weniger als 70 Punkte. |
| **OMA** | Online-Meldeannahme – die Internetseite, über die Teilnehmer sich auch melden können. Ihre Meldungsliste kann das Programm einlesen. |
| **PDF** | Eine Datei zum Ansehen und Drucken, die überall gleich aussieht. |
| **Prüfungsblock** | Im Zeitplan alle Teams einer Prüfung (z. B. „Trümmer LK 1“, beim Dreikampf je Disziplin wie „DK LK 1 – Flächensuche“) bei einem Richter. |
| **Reiter** | Die Registerkarten oben im Programmfenster („Teilnehmer“, „Zeitplan“ …). |
| **SH-R** | Spürhundesport-Richter. Das Feld „SH-R“ (darunter klein „(Richter)“) auf den Etiketten ist für seinen Stempel. |
| **Sicherungsdatei** | Eine ZIP-Datei (gepackte Datei mit der Endung `.zip`), in der alle Termine stecken – zum Aufbewahren, z. B. auf einem USB-Stick (dann am besten mit Passwort). |
| **Stechen** | Entscheidet bei Punktgleichheit auf Platz 1, wer gewinnt. Den Sieger trägst du im Reiter „Auswertung“ ein. Entfällt für Prüfungen ab 01.01.2027; dann entscheidet bei gleicher Endpunktzahl die höhere Suchleistung. |
| **Starter / „1. von 2“** | „von 2“ zählt die Teams einer Leistungsklasse, deren Ergebnis schon vollständig eingetragen ist. |
| **Startnummern-Bereich** | Welche Startnummern zu welcher Prüfung gehören, z. B. 1 bis 20 für DK LK 1. |
| **Termin / Termin-Datei** | Eine Prüfung mit allen Teilnehmern und Ergebnissen. Jede Prüfung ist eine eigene Datei. |
| **Tooltip** | Ein kleiner Hilfetext, der erscheint, wenn du die Maus kurz über etwas hältst. |
| **Verschlüsselt / Passwort** | Eine Sicherung mit Passwort kann nur öffnen, wer das Passwort kennt. |
| **Web-Version** | Eine zusätzliche, freiwillige Möglichkeit, dass Richter Ergebnisse im Browser eintragen. Für eine normale Prüfung nicht nötig. |
| **Wertnote** | Das Prädikat nach Punkten: Vorzüglich, Sehr Gut, Gut, Befriedigend. |
