# Benutzerhandbuch SHS-Prüfungsprogramm

Dieses Handbuch führt Schritt für Schritt durch einen Prüfungstermin – vom Anlegen über den
Prüfungstag bis zur Datensicherung. Es richtet sich an die **Prüfungsleitung** (Desktop-Programm)
und in [Kapitel 11](#11-für-richter-ergebnisse-im-browser-eintragen) an **Richter**, die Ergebnisse
über die optionale Web-Version eintragen.

Stand: Version 1.0.68. Alle Screenshots zeigen erfundene Testdaten.

- **Zum ersten Mal dabei?** Dann fang mit
  [Kapitel 14: Die erste Prüfung Schritt für Schritt](#14-die-erste-prüfung-schritt-für-schritt)
  an. Unbekannte Wörter erklärt das [Glossar in Kapitel 15](#15-glossar-wörter-kurz-erklärt).
- Umstieg von der LibreOffice-Datei: [UMSTIEG.md](UMSTIEG.md)
- Einrichtung der Web-Version (Server/Container): [README_CONTAINER.md](../README_CONTAINER.md)
- Kurzhilfe im Programm: **F1** (am Mac Cmd+?) öffnet sie in einem eigenen Fenster, gleich beim Abschnitt der
  geöffneten Ansicht. Ganz lesen kannst du sie unten in der Seitenleiste unter **„Hilfe“**, im Startbildschirm über den
  Knopf **„Hilfe“** oben rechts. Der erste Abschnitt **„PO Stand“** nennt die Prüfungsordnung, die für
  den geöffneten Termin gilt (nach seinem Prüfungsdatum: bis 31.12.2026 die bisherige Fassung vom
  01.07.2022, ab 01.01.2027 die VDH PO-SHS); im Startbildschirm stehen beide mit ihrem Zeitraum.
  Dasselbe zeigt der Knopf **„PO Stand“** neben dem Suchfeld der Hilfe in einem kleinen Fenster.
  Darunter steht dort jeweils eine kurze Liste, was sich ab dem 01.01.2027 ändert (zwei
  Einzeldisziplinen je Hund, Disqualifikation für alle Starts, Teilbewertung bei jedem Abbruch, kein
  Stechen, Freitagsprüfungen, Ummeldefrist, neue Verleitungen), mit den Abschnitten der PO in Klammern;
  Einzelheiten findest du in diesem Handbuch mit der Suche nach „2027“.
  Arbeiten mehrere Vereins-PCs mit denselben Terminen, sollten vor der ersten Prüfung nach der neuen
  Prüfungsordnung alle die aktuelle Version haben: Ältere Versionen kennen die neuen Abbruch- und
  Disqualifikationsgründe nicht und können sie beim Bearbeiten nicht zurücksetzen.
  Oben in der Hilfe lässt sich suchen: zuerst nach ganzen
  Wörtern und Wortanfängen, Treffer orange, Enter springt zum nächsten; „PC“, „Computer“ und „Rechner“
  findet sie gleichermaßen. Ohne Treffer bleibt die Seite stehen, und unter dem Suchfeld steht ein Vorschlag. Kürzel wie
  PO, LK oder OMA erklärt der Abschnitt „Abkürzungen“. Alle Tastenkürzel stehen
  in Kapitel 13 unter „Tastenkürzel“.
- Du kennst das Programm noch mit den Reitern oben? Wo du was jetzt findest, steht unter
  [Früher hier, jetzt dort](#früher-hier-jetzt-dort).
- Programm vorher ausprobieren: Button **„Demoprüfung“** spielt einen kompletten
  Prüfungstag vor, siehe [Demoprüfung](#demoprüfung); dazu eine Beispiel-CSV mit 20
  erfundenen Teilnehmern, siehe [Ausprobieren mit Beispieldaten](#ausprobieren-mit-beispieldaten)

## Inhalt

- [Neue Prüfungsordnung ab 01.01.2027](#neue-prüfungsordnung-ab-01012027) – Übersicht vorab

1. [Ablauf eines Prüfungstermins](#1-ablauf-eines-prüfungstermins)
2. [Installation und Updates](#2-installation-und-updates)
3. [Termine](#3-termine)
4. [Teilnehmer](#4-teilnehmer)
5. [Meldungen einlesen](#5-meldungen-einlesen)
6. [Zeitplan](#6-zeitplan)
7. [Ergebnisse eintragen](#7-ergebnisse-eintragen)
8. [Rangliste, Richter und Behältnisse](#8-rangliste-richter-und-behältnisse)
9. [Termindaten, Checkliste, Abrechnung und Ausdrucke](#9-termindaten-checkliste-abrechnung-und-ausdrucke)
10. [Datensicherung](#10-datensicherung)
11. [Für Richter: Ergebnisse im Browser eintragen](#11-für-richter-ergebnisse-im-browser-eintragen)
12. [Für die Prüfungsleitung: Termin im Web veröffentlichen](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)
13. [Häufige Fragen und Probleme](#13-häufige-fragen-und-probleme)
14. [Die erste Prüfung Schritt für Schritt](#14-die-erste-prüfung-schritt-für-schritt)
15. [Glossar: Wörter kurz erklärt](#15-glossar-wörter-kurz-erklärt)

---

## Neue Prüfungsordnung ab 01.01.2027

Für Prüfungen ab dem **01.01.2027** gilt die neue VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), für
Prüfungen bis zum **31.12.2026** die bisherige Fassung vom 01.07.2022. Das Programm kennt beide, vollständig **ab Version
1.0.67**, und richtet sich nach dem **Prüfungsdatum des Termins**. Umstellen musst du nichts. Welche Fassung
für einen Termin gilt, zeigen die Zeile „Prüfungsordnung“ in den „Termindaten“, der Knopf „PO Stand“ in der Hilfe
und beim Anlegen die Zeile unter dem Datum.

Dieser Abschnitt ist eine Übersicht zum Nachschlagen. Maßgeblich ist der Text der PO selbst (Abschnittsnummern
in Klammern); wie du im Programm vorgehst, steht in den verlinkten Kapiteln. Mit der Suche nach „2027“ findest
du alle Stellen im Handbuch.

### Vor der ersten Prüfung 2027

- **Alle PCs aktualisieren**, auf denen ihr dieselben Termine bearbeitet (mindestens Version 1.0.67).
  Versionen vor 1.0.66 werten auch Termine ab 2027 nach der bisherigen PO. Version 1.0.66 überträgt eine Disqualifikation
  wegen unsportlichen Verhaltens noch nicht auf einen zweiten Hund derselben Person.
- **Den Web-Server aktualisieren**, falls Richter die Ergebnisse im Browser eintragen.
- **Anmeldeformulare neu erzeugen** für Prüfungen ab 2027 ([Kapitel 5](#5-meldungen-einlesen)): Sie erlauben
  zwei Einzeldisziplinen je Hund.
- **Chipnummer bei jeder Meldung eintragen.** Daran erkennt das Programm, dass zwei Meldungen denselben
  Hund betreffen (Chip- oder Tätowiernummer ab 8 Ziffern, sonst Hundeführer und Rufname).

### Die Änderungen und was das Programm tut

- **Meldungen je Hund (6.1):** bis zu zwei verschiedene Einzeldisziplinen **oder** ein Dreikampf, keine
  Mischung. Die Teilnehmerliste zeigt unzulässige Meldungen mit dem Warndreieck, beim Speichern von Hand
  kommt eine Rückfrage (keine Sperre). Für die zweite Disziplin gibt es „Weitere Disziplin für diesen
  Hund…“; Formular- und CSV-Import nehmen zwei Einzeldisziplinen an. → [Kapitel 4](#4-teilnehmer),
  [Kapitel 5](#5-meldungen-einlesen)
- **Ein Hund, ein Hundeführer (6.1):** Ein Hund wird an einem Prüfungstag nur von einem Hundeführer vorgeführt. Ist
  dieselbe Chip- oder Tätowiernummer bei mehreren gemeldet, fragt das Programm beim Speichern nach und weist über der
  Teilnehmerliste und nach dem Einlesen darauf hin (keine Sperre). → [Kapitel 4](#4-teilnehmer)
- **Ummeldung (6.1):** in eine andere Leistungsklasse bis spätestens 6 Tage vor der Prüfung. Später fragt
  das Programm nach; ob die Ummeldung angenommen wird, entscheidet die Prüfungsleitung.
  → [Kapitel 4](#4-teilnehmer)
- **Freitagsprüfungen (8.2):** nur zusammen mit Samstag, Beginn frühestens 12:00 Uhr, halbe Teilnehmerzahl.
  Der Zeitplan warnt, wenn ein Freitagstermin vor 12:00 Uhr beginnt; Samstag und Teilnehmerzahl prüft das
  Programm nicht. → [Kapitel 6](#6-zeitplan)
- **Zeitplan:** Startet ein Hund in zwei Einzeldisziplinen, legt „Automatisch verteilen…“ die beiden Starts
  nicht übereinander. → [Kapitel 6](#6-zeitplan)
- **Verleitungen (12):** neu je Disziplin und Leistungsklasse, keine Futterverleitungen mehr. Der
  Bewertungsbogen (Papier und Web) zeigt den Wortlaut der neuen PO; die vorgeschlagene Anzahl
  Behältnisse rechnet in LK 3 mit drei Verleitungen statt einer. → [Kapitel 8](#8-rangliste-richter-und-behältnisse),
  [Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)
- **Disqualifikation (13)** und **Abbruch (14):** siehe die beiden Abschnitte unten.
- **Platzierung (15.3):** kein Stechen mehr. Bei gleicher Endpunktzahl liegt vorn, wer die höhere
  Suchleistung hat (im Dreikampf die Summe der drei Suchleistungen); sind auch die gleich, teilen sich die
  Teams den Platz (1., 1., 3.). Das Programm rechnet das selbst und nennt es in der Rangliste bei der jeweiligen
  Prüfung und in der Ergebnisliste. → [Kapitel 8](#8-rangliste-richter-und-behältnisse)

### Disqualifikation (PO 13)

Eine Disqualifikation schließt das Team sofort aus und **nimmt alle Punkte aller Starts des Hundes an diesem
Prüfungstag**, wegen **unsportlichen Verhaltens** die aller Starts des **Hundeführers**, auch mit einem zweiten
Hund. Sind weitere Starts betroffen, fragt das Programm vorher und nennt sie. Eine Rücknahme gilt ebenso für alle
Starts. → [Kapitel 7](#7-ergebnisse-eintragen)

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
Ungehorsam. Liegt der Abbruch vor der Anzeige, trägst du dort 0 ein. → [Kapitel 7](#7-ergebnisse-eintragen)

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
| Wochen vorher | Termin anlegen, Veranstaltungsdaten und angebotene Prüfungen eintragen, Anmeldeformular (PDF) erzeugen und mit der Ausschreibung verschicken | Startbildschirm, „Termindaten“, „Ausdrucke“ |
| Mit den Meldungen | Teilnehmer erfassen, Zahlungen abhaken | „Meldungen einlesen“, „Teilnehmer“ |
| 8 Tage vorher | Zeitplan erstellen, Kontakt zu den Richtern aufnehmen und ihnen den Zeitplan übermitteln (PDF), bei späteren Änderungen erneut senden | „Richter & Behältnisse“, „Zeitplan“ |
| Kurz vorher | Startnummern und Gegenstände prüfen, Bewertungsbögen und Listen drucken | „Teilnehmer“, „Ausdrucke“ |
| Am Prüfungstag | Ergebnisse eintragen, regelmäßig speichern | „Ergebnisse eintragen“ (oder „Richter am Handy“ für die Web-Version) |
| Danach | Rangliste, Ergebnisliste, Etiketten, Statistik, Leistungsrichter abrechnen | „Rangliste“, „Ausdrucke“, „Richter abrechnen“ |
| Zum Schluss | Datensicherung erstellen; abgeschlossene Termine später löschen | „Datensicherung“, Startbildschirm |

Die Namen in Anführungszeichen sind die Ansichten in der Seitenleiste links ([Kapitel 3](#das-hauptfenster)). Die
Schritte stehen auch als Checkliste zum Abhaken in der Ansicht „Checkliste“ (Kapitel 9), und der „Überblick“ zeigt
dir, was als Nächstes ansteht.
Eine ausführliche Anleitung mit jedem einzelnen Klick findest du in
[Kapitel 14](#14-die-erste-prüfung-schritt-für-schritt).

Das Programm arbeitet vollständig **offline**. Internet brauchst du nur für die Update-Suche,
für das optionale Einlesen anderer Meldeformulare per KI und für die optionale Web-Version.

## 2. Installation und Updates

**Kurz für Einsteiger (Windows):**

1. Die [Download-Seite](https://github.com/mbruver-source/SHS/releases/latest) öffnen (oder auf der
   [Website](https://shs-pruefungsprogramm.de/) auf **„Aktuelle Version herunterladen“** klicken)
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

- **Version prüfen und aktualisieren:** Unter **„Einstellungen“** (unten in der Seitenleiste, im Startbildschirm
  oben rechts) steht in der Karte „Programm“ die installierte Version. **„Nach Updates suchen…“** daneben fragt nach
  einer neueren. Gibt es eine, erscheint
  **„Neue Version herunterladen (GitHub öffnen)“**. Die neue Version einfach über die alte
  installieren – deine Termine bleiben erhalten. Unter macOS die App im Ordner „Programme“
  ersetzen, beim AppImage die alte Datei durch die neue. Eine automatische Suche im
  Hintergrund gibt es bewusst nicht. Antwortet GitHub nicht innerhalb von 15 Sekunden, meldet
  das Fenster das.
- **Lizenzen:** **„Einstellungen“** → **„Version, Lizenzen und Diagnose…“** zeigt die Lizenz des Programms (MIT).
  **„Lizenzen anzeigen“** öffnet den vollständigen Lizenztext und darunter eine Übersicht aller mitgelieferten
  Fremdkomponenten (Name, Version, Lizenz) samt deren Lizenztexten. In der Web-Version führt
  der Link **„Lizenzen“** in der Fußzeile zur selben Übersicht.
- **Stücklisten (für Technik-Interessierte):** Bei jeder neuen Version liegen auf der
  [Download-Seite](https://github.com/mbruver-source/SHS/releases/latest) unter „Assets“ auch Dateien mit dem Namen
  `SHS-Stueckliste-….cdx.json`. Darin steht wie auf einer Zutatenliste, welche fremden Bausteine in welcher Version im
  Programm stecken: für Windows, Mac (zwei Dateien, je nach Prozessor), Linux und die drei Teile der Web-Version. Damit kann zum Beispiel eine
  IT-Abteilung prüfen, ob eine bekannt gewordene Sicherheitslücke das Programm betreffen könnte. Zum Installieren brauchst
  du diese Dateien nicht. Das Format heißt CycloneDX (SBOM). Eine kurze, lesbare Fassung ist die
  [Übersicht der Bausteine](https://github.com/mbruver-source/SHS/blob/main/STUECKLISTE.md).
- **Programm schon geöffnet:** Startest du das Programm ein zweites Mal, fragt es, ob wirklich
  ein weiteres Fenster aufgehen soll. Arbeiten zwei Fenster am selben Termin, können sich
  Änderungen gegenseitig überschreiben.
- **Vor dem Update das Programm schließen.** Beim Schließen werden offene Ergebnisse wie
  gewohnt gespeichert. Ab Version 1.0.44 erkennt das Setup ein noch laufendes Programm und
  bittet, es zu schließen. Meldet das Setup „Fehler beim Ersetzen einer vorhandenen Datei …
  Zugriff verweigert“, läuft das Programm noch: Programm schließen, dann
  **„Nochmals versuchen“** klicken.
- **Aussehen:** Das Hauptfenster öffnet sich immer maximiert, also so groß wie der Bildschirm. Kurze Hinweise in den
  Ansichten haben teils ein kleines **„?“**; bleibt die Maus darauf, erscheint die ausführliche
  Erklärung. Unter **„Einstellungen“** (unten in der Seitenleiste, im Startbildschirm oben rechts) stellst du zwei
  Dinge ein. Sie wirken sofort, gelten für alle Termine und bleiben gespeichert:
  - **„Design“:** Schiefer (Standard: ruhiges Grau-Grün mit klar umrandeten Feldern, gut
    lesbar auch bei hellem Licht), Dunkel oder Hoher Kontrast. Hoher Kontrast eignet sich
    z. B. für einen Laptop draußen in der Sonne. Noch nicht gespeicherte Zeilen sind gelb
    hinterlegt (im Design Dunkel ocker). Wer früher „Beagle“, „Hell“ oder „Warm / Sand“ gewählt hatte,
    bekommt automatisch „Schiefer“; die frühere Wahl der Akzentfarbe gibt es nicht mehr.
  - **„Schriftgröße“:** Normal (Standard), Groß oder Sehr groß. Schon „Normal“ ist größer als in früheren
    Versionen. Bei „Sehr groß“ braucht das Fenster den ganzen Bildschirm; auf kleinen Bildschirmen rollen breite
    Tabellen dann seitlich. Noch größer wird alles über Windows:
    Einstellungen → System → Anzeige → „Skalierung“, z. B. 125 %.
  - **„Zeilen“:** Normal (Standard) oder Kompakt. „Kompakt“ macht die Zeilen in den Tabellen niedriger, bei gleicher
    Schrift: Auf einem Bildschirm mit 1366 × 768 Punkten stehen dann rund 14 statt 8 Teilnehmer in der Liste
    (Name und Vorname dafür nebeneinander statt untereinander; ist kein Platz für beide, endet der Name mit „…“ und
    steht ganz da, wenn du die Maus darüber hältst). Dieselbe Einstellung findest du unter „Teilnehmer“ → „Weitere
    Aktionen“ → „Kompakte Zeilen“. Am meisten bringt es unter „Teilnehmer“; unter
    „Ergebnisse eintragen“ und in der Rangliste rücken die Zeilen nur etwas zusammen. Die Wahl wirkt sofort,
    noch nicht gespeicherte Ergebnisse bleiben erhalten.

  Unter Windows bleibt beim Design Dunkel das Fenster zum Öffnen und Speichern von Dateien
  hell. Dieses Fenster stammt von Windows selbst.

  In den Einstellungen stehen außerdem zwei Schalter zu Sicherheit und Dateien („Vor dem Löschen von Teilnehmern eine
  Sicherung anlegen“, siehe [Kapitel 4](#4-teilnehmer), und „Dateien ohne Nachfrage im Ablageort speichern“, siehe
  [Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)).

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
Überblick; Abgemeldete („Keine Teilnahme“) stehen dahinter, z. B. „16 (+1 abgemeldet)“.

| Button | Wirkung |
|---|---|
| **„Neuen Termin anlegen…“** | Öffnet die Eingabe der Veranstaltungsdaten (siehe unten). Verein, Vereins-Nr., Ort und Verband werden vom neuesten Termin übernommen. |
| **„Öffnen“** (oder Doppelklick bzw. Enter) | Öffnet den markierten Termin. Beim Start ist der Termin von heute schon markiert (in der Liste mit „heute“ gekennzeichnet), sonst der oberste; Enter öffnet ihn also sofort. Ist kein Termin markiert, öffnet Enter in der Liste und nach einer Suche ohne Treffer nichts; der dunkle Knopf ist dann **„Neuen Termin anlegen…“**. **Esc** im Suchfeld leert zuerst die Suche, erst ein weiteres Esc schließt das Fenster. Steht der Tastaturrahmen auf einem Knopf, löst Enter diesen Knopf aus. |
| **„Löschen…“** | Verschiebt den markierten Termin nach Rückfrage mit allen Teilnehmer- und Ergebnisdaten in den **Papierkorb**. Geht das nicht (z. B. auf einem USB-Stick oder Netzlaufwerk), fragt das Programm, ob der Termin **endgültig** gelöscht werden soll. Der gerade geöffnete Termin lässt sich nicht löschen. Hat ein unterbrochenes Wiederherstellen versteckte Reste dieses Termins hinterlassen, gehen sie mit. Die Kopien im Ordner „Auto-Sicherung“ bleiben. Bereits erzeugte PDFs im Ordner `Ausdrucke` bleiben bewusst erhalten – bei Bedarf dort von Hand löschen. |
| **„Andere Termin-Datei öffnen…“** | Öffnet eine Termin-Datei (`*.sqlite`) von einem anderen Ort, z. B. einem USB-Stick. |
| **„Sicherung wiederherstellen…“** (neben der Suche, ohne Termine in der leeren Liste) | Holt Termine aus einer Sicherungsdatei zurück, zum Beispiel auf einem neuen Rechner. Der Ablauf ist derselbe wie in der Ansicht „Datensicherung“, siehe [Kapitel 10](#10-datensicherung). Danach stehen die Termine in der Liste. Markiert ist der von heute, sonst der neueste zurückgeholte; geöffnet wird nichts von selbst. |
| **„Demoprüfung“** (unten bei „Zum ersten Mal hier?“) | Spielt einen kompletten Prüfungstag mit erfundenen Daten vor, siehe [Demoprüfung](#demoprüfung). |
| **„Einstellungen“** (oben rechts) | Design, Schriftgröße, Zeilenhöhe, Speichern ohne Nachfrage, Updates, Version und Lizenzen – schon vor dem Öffnen eines Termins. |
| **„Hilfe“** (oben rechts) | Öffnet die Kurzhilfe, auch mit **F1**. |

Im Hauptfenster wechselst du jederzeit über **„Anderer Termin“** unten in der Seitenleiste.

Über der Liste filtert das Suchfeld (Verein, Ort oder Datum, **Strg+F**); ein Klick auf eine Spaltenüberschrift sortiert die Liste (erneuter Klick kehrt die Richtung um), ohne Klick steht der neueste Termin oben.

Haben mehrere Termine denselben Verein und dasselbe Datum, steht ein Zusatz dabei, damit du sie unterscheiden kannst. Kopien aus einer Sicherung heißen „Kopie vom …“ (siehe [Kapitel 10](#10-datensicherung)). Bei Kopien aus älteren Programmversionen fehlt dieser Vermerk; dort steht, was das Programm sonst weiß:

- **„Kopie 2“**: Die Nummer stammt aus dem Dateinamen.
- **„unverändert seit der Sicherung vom 01.03.2027“**: Seit dieser Sicherung wurde an der Datei nichts geändert.
- **„zuletzt benutzt 02.03.2027, 14:20“**: Von da stammt die letzte Änderung an der Datei. Bei einer zurückgeholten Kopie kann das auch der Zeitpunkt des Zurückholens sein.

Reicht das nicht zum Unterscheiden, steht der Dateiname dabei.

### Demoprüfung

![Demoprüfung beim Eintragen der Ergebnisse](bilder/handbuch_demo.png)

Der Button **„Demoprüfung“** steht im Startbildschirm unten bei „Zum ersten Mal hier?“ und bei geöffnetem Termin
in der Ansicht **„Hilfe“**. Die Demo spielt einmal einen ganz normalen Prüfungstag vor:

1. Termin anlegen (das Fenster „Neuen Termin anlegen“ füllt sich von selbst),
2. einen Teilnehmer in der Erfassungsmaske eintragen, sieben weitere Meldungen kommen dazu,
3. Startnummern vergeben und abhaken, wer bezahlt hat,
4. den Zeitplan automatisch verteilen,
5. Ergebnisse eintragen, eine Disqualifikation mit Grund setzen und speichern (Frieda in der
   Behältnisstrecke LK 2, Grund „Unsportliches Verhalten des Hundeführers“),
6. die Rangliste ansehen und ein Stechen entscheiden (bei Prüfungen bis Ende 2026),
7. kurz die Ansicht „Richter & Behältnisse“ zeigen, dann die Ergebnisliste und einen Bewertungsbogen als PDF
   erzeugen (**„PDFs öffnen“** zeigt beide),
8. die Abrechnung der Leistungsrichter (Kilometer, Quittung, Übersicht),
9. die Checkliste zum Prüfungstermin,
10. ein Hinweis, wie Richter am Tablet eintragen können,
11. den Demo-Termin wieder löschen.

**Demo nach der neuen Prüfungsordnung:** Die Demo spielt eine Prüfung mit dem heutigen Datum,
bis Ende 2026 also nach der bisherigen Prüfungsordnung. Bis dahin beginnt die Einführung mit der
Wahl der Prüfungsordnung: **„Weiter“** spielt die Prüfung nach der bisherigen PO, der Knopf
**„Neue PO vorführen“** eine Prüfung am 02.01.2027 nach der neuen Prüfungsordnung (ab dem
01.01.2027 geschieht das von selbst). Bis du gewählt hast, zählt kein Countdown, die Demo geht also
nicht von allein weiter; **Enter** wirkt auch hier wie „Weiter“. Sie meldet dann sechs weitere
Starts und zeigt die Fälle der neuen PO:

- einen Hund in zwei Einzeldisziplinen (gleiche Chip-Nummer), dessen Disqualifikation im
  Trümmerfeld auch für die Flächensuche gilt,
- einen Hundeführer mit zwei Hunden: Seine Disqualifikation wegen unsportlichen Verhaltens gilt für beide (das
  Fenster der Rückfrage wird gezeigt und schließt sich beim nächsten Schritt von selbst),
- einen Abbruch im Dreikampf wegen Fehlverhaltens mit Teilpunkten (auch auf dem
  Dreikampf-Bewertungsbogen),
- gleiche Punkte, bei denen die Suchleistung entscheidet, und einen geteilten Platz,
- eine Behältnisstrecke LK 3 mit den Verleitungen der neuen PO auf dem Bewertungsbogen und der
  vorgeschlagenen Anzahl Behältnisse in der Ansicht „Richter & Behältnisse“.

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
hinschiebst, bleibt es. Zeigt die Demo ein Eingabefenster, steht es daneben oder darüber. Reicht der Platz nicht, wird das
Erklärfenster solange niedriger, und sein Text lässt sich rollen.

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
unberührt. **„Datensicherung“**, **„Richter am Handy“** und **„Anderer Termin“** sind während der Demo gesperrt, weil
sie mit deinen echten Terminen arbeiten. Ist das Erklärfenster verdeckt oder verschoben, holt der Knopf
**„Erklärfenster zeigen“** oben in der Seitenleiste es wieder nach vorn. Startest du die Demo aus dem Hauptfenster, bist du danach
wieder in deinem vorherigen Termin. Gibt es dort noch nicht gespeicherte Ergebnisse oder gerade gelöschte Teilnehmer, fragt die
Demo in Schritt 2 vor dem Umschalten auf den Demo-Termin wie beim Terminwechsel nach.

### Neuen Termin anlegen

![Dialog „Neuen Termin anlegen“: links die Eckdaten, rechts Prüfungen und Startnummern-Bereiche](bilder/handbuch_termin_anlegen.png)

Links stehen die Eckdaten, rechts die angebotenen Prüfungen und die Startnummern-Bereiche – so
ist alles ohne Bildlauf zu sehen (auf kleinen Bildschirmen bleibt ein Bildlauf).
Pflicht sind **Austragender Verein\*** und **Datum\*** (TT.MM.JJJJ; „14.11.26“ wird zu 14.11.2026
ergänzt). Alle weiteren Angaben –
Vereins-Nr., Ort, Prüfungsnummer, Prüfungsleiter, Richter 1–5, Prüfungsgebühr ED/DK – kannst
du auch später unter „Termindaten“ nachtragen. Sie erscheinen im Kopf der Statistik und in
der Übersicht für die Prüfungsleitung. Steht bei einer Prüfungsgebühr kein eindeutiger Betrag (z. B. „abc“ oder „1,200.50“), weist eine
Zeile unter dem Feld darauf hin; gespeichert und gedruckt wird sie trotzdem so, wie du sie eingibst. Hat ein Feld
seine Höchstlänge erreicht, steht das darunter: Ein längerer eingefügter Text wird dort gekürzt (ebenso im
Teilnehmerfenster).

Unter dem Datum steht, welche Prüfungsordnung für den Termin gilt. Liegt ein neu eingetragenes oder
geändertes Datum in der Vergangenheit, steht die Zeile rot mit dem Zusatz „– das Datum liegt in der
Vergangenheit“ (dieselbe Regel wie die Rückfrage beim Speichern).

Gibt es schon einen Termin mit diesem Verein und Datum, fragt das Programm beim Anlegen nach: **„Vorhandenen
öffnen“**, **„Trotzdem anlegen“** oder **„Abbrechen“**. Schließt du das Fenster mit eigenen Eingaben, ohne zu
speichern, fragt es ebenfalls nach.

**„Richter, Angebot, Gebühren aus:“** (nur beim Anlegen, wenn es schon Termine gibt): Wählst du
dort einen vorhandenen Termin, übernimmt der Dialog dessen Richter 1–5, die angebotenen Prüfungen und die
Prüfungsgebühren. Unter den Gebühren steht, aus welchem Termin sie stammen; sind dort keine eingetragen, bleibt es
bei den bisherigen Beträgen. Teilnehmer und Ergebnisse werden nicht übernommen, und alles bleibt änderbar.
„– nicht übernehmen –“ holt zurück, was vor der Übernahme dastand, auch von Hand Eingetragenes. Was du nach der
Übernahme geändert hast, bleibt stehen. Lässt sich der gewählte Termin nicht lesen, erscheint eine Meldung.

**Verband**, **Meldestelle** (mehrzeilig, z. B. Name, Anschrift, E-Mail) und **Angebotene
Prüfungen** (12 Haken: DK, Trümmer, Behältnisse und Fläche, jeweils LK 1–3) brauchst du für das
ausfüllbare Anmeldeformular (siehe [Kapitel 5](#5-meldungen-einlesen)). Bleiben Verband oder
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
Fläche LK 1 angeboten, ergibt das mit je 20 also 1–20 und 21–40. Vorher siehst du, was
herauskommt, und welche schon vergebenen Nummern nicht dazu passen; erst **„Übernehmen“**
**überschreibt** die Bereiche aller angebotenen Prüfungen. Jede Prüfung hat ihren eigenen
Nummernblock, deshalb springen die Nummern (nach Nr. 7 kann Nr. 21 kommen). Danach
kannst du einzelne Bereiche von Hand ändern. Die „Anzahl“ geht dabei mit, und leerst du „von“ und
„bis“, steht sie auf „keine“. Die Standardgröße wird gespeichert und beim nächsten
Termin vorgeschlagen.

Der **Speicherort\*** wird automatisch als `JJJJ-MM-TT_Verein.sqlite` vorgeschlagen (gibt es
die Datei schon, mit „(2)“ usw.). Behalte den Vorschlag möglichst bei: Nur Termine im
Standardordner erscheinen im Startbildschirm und werden von der Datensicherung erfasst. Wählst
du eine vorhandene Datei, fragt das Programm, ob es stattdessen diesen Termin öffnen soll.

### Das Hauptfenster

Nach dem Öffnen eines Termins steht links die dunkle **Seitenleiste**, rechts die gewählte **Ansicht**. Oben in der
Seitenleiste siehst du Verein, Datum und Ort des Termins und welche Prüfungsordnung gilt („PO 2022“ oder „PO 2027“).
Darunter stehen die 13 Ansichten in der Reihenfolge, in der du sie brauchst:

| Gruppe | Ansicht | Wofür | Taste |
|---|---|---|---|
| – | **Überblick** | Was steht an? | Strg+1 |
| – | **Checkliste** | Ablauf zum Abhaken ([Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)) | Strg+2 |
| Vorbereiten | **Termindaten** | Verein, Datum, Richter, angebotene Prüfungen ([Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)) | Strg+3 |
| Vorbereiten | **Meldungen einlesen** | Anmeldeformulare und Listen ([Kapitel 5](#5-meldungen-einlesen)) | Strg+4 |
| Vorbereiten | **Teilnehmer** | Meldungen, Startnummern, Gebühren ([Kapitel 4](#4-teilnehmer)) | Strg+5 |
| Vorbereiten | **Richter & Behältnisse** | Wie viele Richter und Behältnisse brauchst du? ([Kapitel 8](#8-rangliste-richter-und-behältnisse)) | Strg+6 |
| Vorbereiten | **Zeitplan** | Ablauf je Richter ([Kapitel 6](#6-zeitplan)) | Strg+7 |
| Prüfungstag | **Ergebnisse eintragen** | Punkte vom Bogen übernehmen ([Kapitel 7](#7-ergebnisse-eintragen)) | Strg+8 |
| Prüfungstag | **Richter am Handy** | Web-Version: hochladen und Ergebnisse holen ([Kapitel 12](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)) | Strg+9 |
| Prüfungstag | **Rangliste** | Plätze und Wertnoten ([Kapitel 8](#8-rangliste-richter-und-behältnisse)) | – |
| Abschluss | **Ausdrucke** | alle PDFs und die Teilnehmerliste ([Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)) | – |
| Abschluss | **Richter abrechnen** | Fahrtkosten, Pauschale, Quittungen ([Kapitel 9](#9-termindaten-checkliste-abrechnung-und-ausdrucke)) | – |
| Abschluss | **Datensicherung** | sichern und zurückholen ([Kapitel 10](#10-datensicherung)) | – |

Ganz unten stehen **„Anderer Termin“** (öffnet den Startbildschirm), **„Einstellungen“** und **„Hilfe“**. Ohne Maus: Mit
**Tab** kommst du in die Seitenleiste, die **Pfeiltasten** verschieben den Rahmen, **Enter** oder die **Leertaste**
öffnet die Ansicht.

### Überblick

![Ansicht „Überblick“ zwei Wochen vor der Prüfung: vier Zahlen, „Das steht an“ mit Knöpfen und die nächsten Punkte der Checkliste, links die Seitenleiste](bilder/handbuch_ueberblick.png)

Jeder Termin öffnet sich mit dem **Überblick**. Oben steht, wie viele Tage es bis zur Prüfung noch sind. Darunter:

- **Vier Zahlen zum Anklicken:** Starts, Starts ohne Startnummer, offene Gebühren und wie viele Starts schon
  bewertet sind. Ein Klick führt zu den passenden Zeilen; Meldungen mit „Keine Teilnahme“ sind dabei ausgeblendet
  (**„Alle zeigen“** holt sie zurück). Bleibt die Maus auf den Starts, siehst du auch Hunde und
  Hundeführer, z. B. „16 Starts · 14 Hunde · 13 Hundeführer“ (ein Start ist eine Meldung; ein Hund mit zwei Starts
  zählt als ein Hund, „Keine Teilnahme“ zählt nicht mit). Dieselbe Angabe steht in der Ansicht „Teilnehmer“ neben dem
  Titel.
- **„Das steht an“:** was noch fehlt, jeweils mit einem Knopf, der dich hinbringt – zum Beispiel Startnummern vergeben,
  offene Gebühren anzeigen, fehlende Chip-Nummern ergänzen (gezählt je Hund, auch wenn er mehrfach startet), den
  Zeitplan erstellen oder am Prüfungstag eine Sicherung erstellen. Hinweise zum Zeitplan erscheinen nur bis zum Tag vor
  der Prüfung. Benutzt du die Web-Version auf diesem Rechner, steht am Prüfungstag und am Tag danach als Erstes, ob die Richter am Handy
  eintragen können und ob Ergebnisse zum Holen bereitliegen ([Kapitel 12](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)).
  Ist nichts offen, steht dort „Alles erledigt.“
- **Nach dem Prüfungstag** erinnert „Das steht an“ an die Abrechnung der Leistungsrichter (bis Übersicht oder Quittung
  erstellt oder der Punkt in der Checkliste abgehakt ist) und an die Datensicherung. Diese Erinnerung bleibt, bis der
  letzte Stand gesichert ist: Änderst du danach noch etwas am Termin, erscheint sie wieder. Haken in der Checkliste
  zählen nicht als Änderung. Als gesichert gelten alle Termine, die in der Sicherung enthalten sind, nicht nur der
  geöffnete. Für die übrigen merkt sich das nur dieser Rechner; ihre Dateien werden dafür nicht verändert.
- **„Checkliste“:** die nächsten offenen Punkte, passend zum Abstand zur Prüfung: ab 8 Tagen vorher „8 Tage vorher“,
  ab 3 Tagen „Kurz vorher“, dann „Am Prüfungstag“ und „Danach“. Sind frühere Punkte noch offen, steht ihre Zahl
  darunter. Du kannst sie gleich hier abhaken; „Alle zeigen“ öffnet die ganze
  Checkliste.

### Früher hier, jetzt dort

Frühere Versionen hatten oben Reiter und Menüs. Alle Funktionen sind noch da, manche stehen woanders:

| Früher | Jetzt |
|---|---|
| Reiter „Verwaltung“: Checkliste | **Checkliste** |
| Reiter „Verwaltung“: Veranstaltungsdaten | **Termindaten** |
| Reiter „Formular-Import“ | **Meldungen einlesen** |
| Reiter „Übersicht“ | **Richter & Behältnisse** |
| Reiter „Ergebniserfassung“ | **Ergebnisse eintragen** |
| Knopf „Alle Ergebnisse speichern“ | oben rechts in „Ergebnisse eintragen“: „1 Änderung speichern“, „2 Änderungen speichern“ … |
| Reiter „Auswertung“ | **Rangliste** |
| Reiter „Ausdrucke/Export“ | **Ausdrucke** |
| Reiter „Abrechnung Leistungsrichter“ | **Richter abrechnen** |
| Reiter „Datensicherung“: Web-Version | **Richter am Handy** |
| Knopf „Bezahlt umschalten“ | „Als bezahlt markieren“ bzw. „Doch nicht bezahlt“ unter der Teilnehmerliste |
| Knöpfe zu Startnummern, Import und Sicherung im Reiter „Teilnehmer“ | dort oben unter „Weitere Aktionen“ |
| „Anderen Termin öffnen…“ | **Anderer Termin** unten in der Seitenleiste |
| Menüs „Ansicht“ und „Einstellungen“, Knopf „Version …“ | **Einstellungen** unten in der Seitenleiste |
| Menü „Hilfe“, Knopf „Demoprüfung“ | **Hilfe** unten in der Seitenleiste |

## 4. Teilnehmer

![Ansicht „Teilnehmer“ mit Anmerkungen, einem ausgegrauten Teilnehmer „keine Teilnahme“ und dem Hinweis „Ohne Startnummer“ über der Liste](bilder/handbuch_teilnehmer.png)

Die Liste zeigt Startnummer, Name (darunter der Vorname), Hund, Prüfung, Verein, Gebühr und **Anmerkungen**.
Ein Klick auf eine Spaltenüberschrift sortiert. Über der Liste blendest du Zeilen aus:

- **Suchfeld** „Name, Hund oder Startnummer“ (**Strg+F**): Ein Teilwort genügt, mehrere Wörter müssen alle vorkommen; auch
  der Verein wird durchsucht. Eine Zahl findet genau diese Startnummer.
- **„Prüfung:“** und **„Gebühr:“** (Alle, Bezahlt, Nicht bezahlt).
- Schnellfilter **„Ohne Startnummer“** und **„Angaben prüfen“** (Zeilen mit Warndreieck), jeweils mit Anzahl. Bei Bedarf
  kommen **„Chip-Nr. fehlt“** und **„Nur Teilnehmende“** (ohne „Keine Teilnahme“) dazu. **„Alle“** hebt sie auf.

Daneben steht, wie viele Zeilen zu sehen sind („5 von 16 gezeigt“); **„Alle zeigen“** setzt Suche und Filter zurück.
Ist mit einem Filter für offene Aufgaben die letzte erledigt, z. B. „Ohne Startnummer“ nach dem Vergeben, hebt das
Programm ihn auf und sagt es („16 von 16 gezeigt, Filter „Ohne Startnummer“ aufgehoben“). Bleibt die Liste leer, steht
dort der Grund.

**Wo die Knöpfe sind:** Klickst du eine Zeile an, erscheinen unter der Liste die Knöpfe zu diesem Teilnehmer, weitere
unter **„Mehr“**. „Startnummer tauschen…“ und „Löschen“ stehen als eigene Knöpfe daneben, wenn das Fenster breit genug
ist, sonst ebenfalls unter „Mehr“. Was die ganze Liste betrifft, steht oben unter **„Weitere Aktionen“**. Mit der **rechten Maustaste** auf
einer Zeile öffnet sich ein Menü mit denselben Aktionen wie die Knöpfe zur Zeile.

**„Rückgängig“** oben (auch **Strg+Z** in dieser Ansicht) nimmt den letzten Schritt zurück, wenn es ein **Löschen** von Teilnehmern (mit Ergebnis), **„Fehlende Startnummern vergeben…“**, **„Startnummer tauschen…“** oder **„Alle Startnummern zurücksetzen…“** war; der Hinweis am Knopf nennt ihn. Hast du nach dem Vergeben, Tauschen oder Zurücksetzen etwas anderes geändert, z. B. jemanden als bezahlt markiert, bearbeitet oder eingelesen, ist „Rückgängig“ gesperrt; der Hinweis am Knopf nennt den Grund, und **Strg+Z** zeigt ihn unten in der Fußleiste. Ein **Löschen** lässt sich auch dann noch zurücknehmen, bis du wieder löschst oder Startnummern vergibst, tauschst oder zurücksetzt. Der Knopf heißt so lange **„Löschen rückgängig“**; er holt nur die Gelöschten zurück, was du danach geändert hast, bleibt. Strg+Z fragt in diesem Fall vorher nach und nennt die Gelöschten. Ist ihre Startnummer inzwischen vergeben, kommen sie ohne Nummer zurück. Würde ein Tauschen, Vergeben oder Zurücksetzen ein solches Löschen endgültig machen, weil keine Sicherung den letzten Stand enthält, sagt es die Rückfrage vorher (Vorgabe „Nein“); wird das Vergeben nach dem Einlesen angeboten, steht es in dieser Meldung (Vorgabe „Später“). Das Vergeben lässt sich auch nicht mehr zurücknehmen, sobald zu einem dieser Starts ein Ergebnis eingetragen ist. Nummern, die du nach dem Einlesen in „Meldungen einlesen“ vergibst, nimmt „Rückgängig“ nicht zurück. Nach einem **Löschen** fragt das Programm beim **Beenden** und beim **Terminwechsel** noch einmal nach (Vorgabe „Nein“), solange „Rückgängig“ das Löschen noch zurücknehmen kann. Die Frage nennt die zuletzt gelöschten Meldungen mit Start-Nr., Name und Hund (bis zu zehn einzeln) und erinnert daran, dass du sie bis dahin unter „Teilnehmer“ mit „Löschen rückgängig“ (Strg+Z) zurückholst. Ohne vorheriges Löschen erscheint diese Frage nicht.

Vor jedem Löschen legt das Programm eine Kopie des Termins an; wer das nicht möchte, schaltet unter **„Einstellungen“** „Vor dem Löschen von Teilnehmern eine Sicherung anlegen“ aus (Standard: an; die Kopie liegt im Ordner „Auto-Sicherung“, getrennt von den normalen Kopien; es bleiben die letzten 5 je Termin und normales Starten verdrängt sie nicht). **„Aus Sicherung holen…“ zeigt bei eingeschaltetem Schalter diese Kopien vor dem Löschen, bei ausgeschaltetem die normalen automatischen Kopien**, dazu immer die Kopien **vor dem Überschreiben** durch „Sicherung wiederherstellen…“.

**Gelöschte Teilnehmer zurückholen, auch nach dem Beenden:** **„Weitere Aktionen“** → **„Aus Sicherung holen…“** zeigt die Kopien dieses Termins; nach Auswahl einer Kopie erscheinen die Teilnehmer, die dort stehen, im Termin aber fehlen. Wer angekreuzt wird (anfangs ist nichts angekreuzt; „OK“ geht erst mit mindestens einem Haken), kommt mit Ergebnis zurück; ist seine Startnummer inzwischen vergeben, bleibt sie leer. Hätte „Löschen rückgängig“ noch einen neueren Stand als die Kopie, z. B. mit den letzten Punkten, fragt das Programm vorher (Vorgabe „Nein“). Das geht nur, wenn eine Kopie vor dem Löschen entstanden ist: beim Öffnen und Beenden des Programms oder vor dem Löschen bei eingeschaltetem Schalter.

Bei einer Kopie **vor dem Überschreiben** nennt die Liste auch Starts, an deren Stelle im Termin jetzt ein anderer steht, z. B. weil die Sicherung von einem anderen Rechner kam. Die Zeile sagt, wer dort steht. Hast du ihn angehakt, kommt der Start zusätzlich dazu; der andere bleibt, wie er ist. Ist dasselbe Team im Termin nur umgemeldet, stünde es danach doppelt darin.

![Dialog „Gelöschte Teilnehmer aus Sicherung holen“: Kopie wählen, fehlende Teilnehmer ankreuzen](bilder/handbuch_aus_sicherung_holen.png)

| Button | Wirkung |
|---|---|
| **„Teilnehmer hinzufügen…“** (oben rechts, auch **Strg+N**) | Öffnet die Erfassungsmaske. Die Startnummer bleibt zunächst offen (siehe unten). Beim Speichern fragt das Programm nach, wenn die Prüfung im Termin nicht angeboten wird, Geburtsdatum bzw. Wurftag in der Zukunft liegen oder der Hund am Prüfungstag jünger als 15 Monate wäre (Prüfungsordnung; nur mit Wurftag und Prüfungsdatum, beim Bearbeiten nur bei geändertem Wurftag). |
| **„Weitere Disziplin für diesen Hund…“** (unter „Mehr“) | Nur bei Prüfungen ab 01.01.2027 (neue PO) sichtbar, aktiv bei genau einer markierten Zeile (auch im Rechtsklickmenü). Öffnet die Erfassungsmaske „Weitere Disziplin für diesen Hund“ für eine zweite Einzeldisziplin desselben Hundes: Hundeführer, Anschrift, Verein, Hund mit Chip-Nr. und Halter sind übernommen, vorgeschlagen ist eine angebotene Einzeldisziplin, die der Hund noch nicht läuft, möglichst in derselben Leistungsklasse. Du wählst nur noch Disziplin/Leistungsklasse und Gegenstand; Startnummer, Gegenstände und „bezahlt“ beginnen leer. Bei einer Dreikampf-Zeile ist der Knopf gesperrt (Tooltip: „Nach einem Dreikampf ist keine weitere Disziplin zulässig (PO).“). |
| **„Bearbeiten…“** | Öffnet die Maske für den markierten Teilnehmer – ebenso ein Doppelklick auf die Zeile, **Enter** oder **F2**. Wurde der Teilnehmer währenddessen gelöscht (z. B. in einem zweiten Programmfenster), sagt das Programm das beim Speichern, und das Fenster bleibt mit den Eingaben offen. |
| **„Löschen“** (ganz rechts oder unter „Mehr“) | Löscht die markierten Teilnehmer nach einer Rückfrage, inklusive Ergebnis – auch mehrere auf einmal. Die Rückfrage nennt jede Meldung mit Startnummer, Name, Hund und Prüfung (z. B. „Nr. 1: Muster, Anna mit Bello (Fläche LK 1)“, bis zu 15) und sagt, dass „Rückgängig“ (Strg+Z) nur das letzte Löschen zurückholt. Hast du davor schon etwas gelöscht, nennt sie es: Das lässt sich danach nicht mehr mit „Rückgängig“ zurückholen, sondern nur noch über „Aus Sicherung holen…“, wenn es dort in einer Kopie steht. Hat die Kopie nur einen älteren Stand, sagt die Rückfrage das. Die Taste **Entf** in der Liste wirkt genauso. |
| **„Als bezahlt markieren“** | Setzt „bezahlt“ sofort, ohne die Maske zu öffnen. Wirkt auf alle markierten Teilnehmer (mehrere mit Strg- oder Umschalt-Klick markieren). Hat die Person eines einzelnen markierten Starts noch weitere offene Starts, fragt das Programm, ob alle bezahlt sind oder nur dieser. Sind schon alle markierten bezahlt, heißt der Button **„Doch nicht bezahlt“** und nimmt es bei allen zurück. |
| **„Keine Teilnahme“** | Markiert nicht erschienene Teilnehmer (siehe unten), auch mehrere auf einmal. Sind alle markierten bereits so vermerkt, heißt der Button **„Teilnahme wiederherstellen“**. |
| **„Startnummer tauschen…“** (neben „Mehr“ oder darunter) | Tauscht die Startnummern zweier Teilnehmer in einem Schritt: entweder beide Teilnehmer markieren (Strg-Klick) oder einen markieren und den Partner im Fenster wählen („OK“ geht erst nach der Wahl). Starten die beiden in verschiedenen Prüfungen, fragt das Programm vorher nach: Die Nummern liegen danach außerhalb ihrer Bereiche. Die Statuszeile bestätigt den Tausch („Nr. 1 und 21 getauscht.“); „Rückgängig“ daneben tauscht zurück. |
| **„Fehlende Startnummern vergeben…“** (am Hinweis „Ohne Startnummer“ und unter „Weitere Aktionen“) | Vergibt allen Teilnehmern **ohne** Startnummer die nächste freie Nummer im Bereich ihrer Prüfung, bei gesetztem Filter „Prüfung:“ nur in dieser Prüfung (siehe unten). |
| **„Alle Startnummern zurücksetzen…“** (unter „Weitere Aktionen“) | Entfernt nach einer Rückfrage die Startnummern **aller** Teilnehmer bzw. bei gesetztem Filter „Prüfung:“ nur die dieser Prüfung, z. B. um sie nach geänderten Bereichen neu zu vergeben (siehe unten). Die Rückfrage nennt, wie viele davon schon Ergebnisse haben; die Ergebnisse bleiben erhalten. |
| **„Kompakte Zeilen“** (unter „Weitere Aktionen“, mit Haken) | Zeigt mehr Teilnehmer auf einmal, bei gleicher Schrift. Dieselbe Einstellung wie „Einstellungen“ → „Zeilen“. |
| **„Aus anderem Termin importieren…“** (unter „Weitere Aktionen“) | Übernimmt Teilnehmer aus einem früheren Termin (siehe unten). |
| **„CSV-Datei einlesen…“** (unter „Weitere Aktionen“) | Liest eine Teilnehmerliste als CSV-Datei ein (Excel-Dateien vorher als CSV speichern), siehe [Kapitel 5](#5-meldungen-einlesen). |
| **„Bewertungsbogen (PDF)…“** (unter „Mehr“) | Erzeugt sofort den Bewertungsbogen nur für den markierten Teilnehmer; den Ordner dazu zeigt „Weitere Aktionen“ → „Ablageort öffnen“. Beim Dreikampf fragt das Programm, ob der Bogen zwei Seiten oder drei Blätter (eins je Disziplin) haben soll. Steht zu einer Disziplin eine Notiz in der Datei (sie kommt über „Ergebnisse der Richter holen“ aus dem Online-Bewertungsbogen), druckt der Bogen sie klein neben der Skizze mit; längere Notizen sind gekürzt, ohne Notiz bleibt der Bogen wie gewohnt. |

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

1. In den Veranstaltungsdaten („Termindaten“ → „Veranstaltungsdaten bearbeiten…“) je
   Prüfung einen **Startnummern-Bereich** eintragen (siehe [Kapitel 3](#3-termine)).
2. In der Ansicht „Teilnehmer“ auf **„Fehlende Startnummern vergeben…“** klicken. Nach dem
   Einlesen bietet die Meldung am Ende **„Startnummern vergeben…“** auch von selbst an. Nennt sie doppelt
   gemeldete Hunde, z. B. eine mögliche Ummeldung, ist „Später“ vorgewählt: Kläre das zuerst, sonst bekommen auch
   die doppelten Meldungen eine Nummer.
   Fehlen die Bereiche noch, führt **„Startnummern-Bereiche festlegen…“** in der Meldung gleich dorthin. Nach dem
   Speichern geht es von selbst weiter: Das Programm zeigt die neuen Nummern und fragt, ob es sie vergeben soll.
   Reicht ein Bereich nicht für alle, steht dort auch, wie viele Starts keine Nummer bekommen.

Hast du vorher schon Nummern von Hand vergeben, die nicht in den Bereich ihrer Prüfung passen, sagt das Programm das vor
dem Vergeben mit einem Beispiel. Diese Nummern bleiben, wie sie sind.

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

Ist im Filter **„Prüfung:“** eine Prüfung gewählt, wirken beide Knöpfe nur auf diese Prüfung,
z. B. nur auf „Trümmer LK 1“. Rückfrage und Meldung nennen die Prüfung dann
ausdrücklich. Suchfeld, Schnellfilter und „Gebühr:“ haben darauf keinen Einfluss.

Über der Liste steht, in welchen Prüfungen noch Teilnehmer **ohne Startnummer** sind,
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
Meldungen mit Hinweis angelegt (siehe [Kapitel 5](#5-meldungen-einlesen)). Legst du einen neuen Teilnehmer an, dessen
Hund schon in derselben Disziplin in einer anderen Leistungsklasse gemeldet ist, fragt sie „Ummeldung?“ und rät,
stattdessen die bestehende Meldung zu bearbeiten.

**Ummeldung und Startnummer:** Wechselt ein Teilnehmer beim Bearbeiten in eine andere Prüfung und passt seine
bisherige Startnummer nicht in deren Bereich, bekommt er die kleinste freie Nummer aus diesem Bereich (nur solange im
Feld noch die bisherige Nummer steht; eine von Hand eingetragene bleibt). Der Dialog zeigt die neue Nummer an („Neue
Startnummer … (bisher …)“). Erfassen die Richter schon im Browser (Termin im Web veröffentlicht),
halte die Reihenfolge ein: erst die Ergebnisse aus dem Web holen, dann die Prüfung ändern und danach neu
veröffentlichen. Denn Ergebnisse aus dem Web werden nur übernommen, wenn die Prüfung hier und im Web gleich ist; der
Dialog sagt das ebenso. Beim erneuten Veröffentlichen fragt das Programm, ob es den bisherigen Termin im Web **ersetzen** soll
(siehe [Kapitel 12](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)). Stehen für den Teilnehmer dort schon Punkte
unter der alten Prüfung, geht das nicht: Dann bleibt der bisherige Termin stehen, und du kannst zusätzlich veröffentlichen
(in der Auswahl ist der neue der Eintrag mit der späteren Hochladezeit).
**Sag den Richtern Bescheid, dass sie so lange nichts eintragen**, und danach, in welchem Termin sie weitermachen. Hat der Teilnehmer schon gespeicherte Ergebnisse, bleibt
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
Hinweise, die Überschneidungen im Zeitplan und die Disqualifikation aller Starts eines Hundes. Die Disqualifikation gilt auch für eine Meldung
desselben Hundes, die auf „keine Teilnahme“ steht.

**Ein Hund, ein Hundeführer (ab 01.01.2027, PO 6.1):** Ein Hund darf an einem Prüfungstag nur von einem Hundeführer
vorgeführt werden. Steht dieselbe Chip- oder Tätowiernummer schon bei einem anderen Hundeführer, fragt die
Erfassungsmaske vor dem Speichern nach und nennt beide Meldungen („Trotzdem speichern?“, Vorgabe „Nein“). Beim
Einlesen werden solche Meldungen angelegt und in der Meldung am Ende genannt. Über der Teilnehmerliste steht ein
Hinweis, die Zeilen tragen ein Warndreieck am Hund. Gesperrt wird nichts. Platzhalter statt einer Nummer,
Meldungen ohne Nachnamen und solche mit „keine Teilnahme“ zählen nicht.

**Start eines schon Disqualifizierten (ab 01.01.2027):** Legst du einen Start erst an, nachdem der Hund oder (wegen
unsportlichen Verhaltens) der Hundeführer disqualifiziert wurde, erscheint der Hinweis **„Schon disqualifiziert“** mit
Startnummer und Grund. Das gilt auch, wenn der Start erst durch eine Änderung an Name oder Hund dazugehört, wenn du
eine Teilnahme wiederherstellst oder einen Teilnehmer aus der Sicherung holst; beim Einlesen steht es in der Meldung
am Ende. Der neue Start wird **nicht von selbst disqualifiziert**; trag das bei Bedarf unter „Ergebnisse eintragen“ ein.

Beim Einlesen (CSV, OMA, Anmeldeformular) wird ein zweiter Hund
gleichen Namens beim selben Hundeführer angenommen, wenn seine Chipnummer anders ist (die Meldung nach dem Einlesen
nennt ihn, damit ein Tippfehler im Chip auffällt); übersprungen wird nur, was nach diesen Regeln derselbe Hund in
derselben Prüfung ist.

### Nicht erschienene Teilnehmer („Keine Teilnahme“)

Erscheint ein Teilnehmer nicht, markierst du ihn und klickst auf **„Keine Teilnahme“**.
Er bleibt in der Teilnehmerliste, wird aber grau und kursiv dargestellt, und unter
„Anmerkungen“ steht „keine Teilnahme“. Seine Startnummer bleibt vergeben.

In allen weiteren Schritten kommt er nicht mehr vor: Zeitplan, „Ergebnisse eintragen“,
Rangliste (er zählt auch nicht bei „von X Startern“), Zahl der Richter und Behältnisse,
Bewertungsbögen, Ergebnislisten, Etiketten, Statistik, Chipnummernliste und
Leistungsrichter-Bedarf. Beim Veröffentlichen im Web wird er nicht übertragen. Markierst
du ihn erst, nachdem der Termin schon veröffentlicht ist, sehen die Richter ihn im Browser
weiter: Veröffentliche den Termin dann erneut.
Nur die **„Übersicht für Prüfungsleitung“** führt ihn weiter, mit dem Vermerk
„keine Teilnahme“: Hat er schon bezahlt, zählt die Gebühr dort in den Summen mit.

Sind für den Teilnehmer schon Ergebnisse erfasst, fragt das Programm vorher nach. Die
Ergebnisse bleiben gespeichert und zählen wieder, sobald du
**„Teilnahme wiederherstellen“** klickst.

### Die Erfassungsmaske

Pflichtfelder sind mit \* markiert: **Nachname\***, **Vorname\***, **Rufname Hund\***
und die **Prüfung\***. Alle anderen Felder sind optional. Datumsfelder nehmen TT.MM.JJJJ an.
Seltener gebrauchte Felder sind zugeklappt: **„Anschrift, Geburtsdatum, Mitgliedsnummer“** und **„Rasse, Zwingername,
Geschlecht, Wurftag, Größe“** öffnest du mit einem Klick. Steht schon etwas darin, zeigt die Zeile, wie viele Felder
ausgefüllt sind.

**„Speichern“** schließt die Maske. Beim Hinzufügen gibt es außerdem **„Speichern und nächster“**: Das Programm speichert
und öffnet gleich eine leere Maske für den nächsten Teilnehmer. Schließt du die Maske mit ungespeicherten Eingaben,
fragt es „Eingaben verwerfen?“.

- **Prüfung:** Die Auswahl **„Prüfung\*“** enthält die im Termin angebotenen Prüfungen in der
  Schreibweise des Anmeldeformulars (z. B. „DK LK 1“, „Trümmer LK 1“) – dieselbe Schreibweise
  steht überall im Programm, in Listen, Filtern, Zeitplan, Rangliste und PDFs; ein neuer Teilnehmer
  beginnt mit der ersten. Für eine nicht angebotene Prüfung **„andere Prüfung …“** wählen: dann
  erscheinen **Art** (ED = Einzeldisziplin, DK = Dreikampf), **Leistungsklasse** (1–3) und bei ED
  die **Disziplin**. Darunter steht dann im Klartext, welche Prüfung gewählt ist und ob der Termin
  sie anbietet (grün) oder nicht (rot). Sind im Termin noch keine Prüfungen hinterlegt, gibt es
  die Auswahl nicht, und Art, Leistungsklasse und Disziplin stehen direkt da.
- **Chip-Nr.:** Sie hat 15 Ziffern; Leerzeichen und Striche dazwischen stören nicht. Stehen dort nur Ziffern, aber mehr
  oder weniger als 15, erscheint darunter z. B. „14 statt 15 Ziffern, bitte prüfen“. Speichern geht trotzdem. Eine
  Tätowiernummer mit Buchstaben (z. B. „Täto 123“) löst den Hinweis nicht aus.
- **Tollwutimpfung gültig bis:** Ist die Impfung am Prüfungstag abgelaufen, steht das unter dem Feld (dieselbe Prüfung wie
  das Rot in der „Übersicht für Prüfungsleitung“). Speichern geht trotzdem.
- **Startnummer:** Neue Teilnehmer starten mit dem Häkchen **„Startnummer steht noch nicht
  fest“**. Entfernst du es, schlägt das Programm die kleinste freie Nummer im Bereich der
  gewählten Prüfung vor. Eine bereits vergebene Nummer lehnt das Programm ab und nennt, wer sie
  hat. Liegt die Nummer außerhalb des Bereichs der Prüfung, fragt das Programm nach.
- **Halter:** Weicht der Hundeeigentümer vom Hundeführer ab, das Häkchen
  **„Halter weicht vom Hundeführer ab“** setzen – dann erscheinen die Halter-Felder.
- **Prüfungsgebühr bezahlt:** Häkchen in der Maske oder später „Als bezahlt markieren“ unter der Liste.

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

- **DK LK 1:** Ist genau ein Gegenstand eingetragen, gilt er für alle drei Disziplinen und steht auch ohne Zuordnung
  auf dem Bewertungsbogen (auch online) und auf dem Etikett für das Behältnis. Der Bogen nennt ihn oben in einer Zeile.
- Auf dem Bewertungsbogen steht der zugeordnete Gegenstand bei jeder Disziplin schon gedruckt, bei der Behältnisstrecke
  neben der Kammer-Nr. (auch bei einer Einzeldisziplin). Ohne Zuordnung bleibt die Zeile leer zum Ausfüllen.
  Neben der Kammer-Nr. ist wenig Platz: Ein langer Text steht dort kleiner und endet ab etwa 40 Zeichen mit „…“.
  Ganz steht er dann oben auf dem Bogen.
- Du kannst alle Gegenstände auf **„frei“** lassen – dann genügt die Mindestanzahl.
- Ordnest du ab LK 2 Disziplinen zu, sollten alle drei Disziplinen belegt sein. Derselbe Gegenstand darf
  dafür in mehreren Feldern stehen.
- Jede Disziplin darf nur **einem** Feld zugeordnet sein, sonst erscheint
  „Gegenstand-Zuordnung doppelt vergeben“.

![Erfassungsmaske bei DK mit drei zugeordneten Gegenständen](bilder/handbuch_teilnehmer_dialog_dk.png)

### Spalte „Anmerkungen“

Die Spalte zeigt, ob für die Prüfung noch etwas fehlt. **Warnungen** (orange, fett, mit Warndreieck)
solltest du vor dem Prüfungstag beheben; **Hinweise** (klein) sind nur Erinnerungen. Passt ein Text nicht in die
Spalte, endet er mit „…“. Ganz steht er da, wenn du die Maus darüber hältst oder die Zeile anklickst (dann unten in der
Leiste).

| Meldung | Art | Bedeutung |
|---|---|---|
| Chip-Nr. fehlt | Warnung (orange) | Keine Chipnummer eingetragen – wird am Prüfungstag zur Identifizierung gebraucht. |
| Chip-Nr. prüfen | Warnung (orange) | Die Nummer besteht nur aus Ziffern, hat aber nicht 15 – vermutlich ein Tippfehler. Nach dem Einlesen nennt auch die Importmeldung diese Hunde. |
| Gegenstand noch offen | Hinweis (grau) | ED ohne Gegenstand. Kann bis zum Prüfungstag nachgetragen werden. |
| Gegenstände noch offen | Hinweis (grau) | DK mit weniger verschiedenen Gegenständen als die Mindestanzahl. Kann bis zum Prüfungstag nachgetragen werden. |
| Gegenstände den Suchdisziplinen nicht vollständig zugeordnet | Hinweis | DK mit mehreren verschiedenen Gegenständen: Die Zuordnung ist begonnen, deckt aber nicht alle drei Disziplinen ab. |
| Gegenstand der Suchdisziplin nicht zugeordnet | Hinweis | ED (ältere Daten oder Anmelde-PDFs, die mit einer älteren Programmversion eingelesen wurden): Gegenstand ohne Zuordnung. Einmal öffnen und speichern behebt das. |
| Bei ED ist nur ein Gegenstand vorgesehen | Hinweis | ED mit mehreren Gegenständen, z. B. aus älteren Daten. Beim nächsten Speichern fragt das Programm nach, bevor es die überzähligen entfernt. |
| keine Teilnahme | Vermerk | Teilnehmer ist als nicht erschienen markiert, die ganze Zeile ist grau (siehe oben). Weitere Meldungen stehen dahinter. |

### Teilnehmer aus einem früheren Termin übernehmen

**„Weitere Aktionen“** → **„Aus anderem Termin importieren…“** zeigt die übrigen Termine zur Auswahl und darunter deren
Teilnehmer mit Häkchen (**„Alle auswählen“** / **„Keine auswählen“**); „OK“ geht erst mit mindestens einem Haken. Übernommen werden nur die
**Stammdaten** einschließlich Art, Leistungsklasse und Disziplin – nicht Startnummer,
Gegenstände, Bezahlt-Status und Ergebnis. Wer schon im Termin
steht, wird bei erneutem Import ein zweites Mal angelegt; die Meldung danach nennt diese Hunde („Derselbe Hund war schon
gemeldet“), damit du die doppelte Meldung löschen kannst. Teilnehmer in Prüfungen, die der neue
Termin nicht anbietet, werden trotzdem übernommen; die Meldung danach nennt sie, damit du die
Leistungsklasse mit „Bearbeiten…“ anpassen kannst.

Die Meldung nach einem Import beginnt mit dem Zählstand, z. B. „12 Zeilen gelesen, 11 Meldungen angelegt.“
(CSV und OMA), „4 Formulare gelesen, 5 Meldungen angelegt.“ (Anmeldeformulare; ein Formular mit zwei
Einzeldisziplinen ergibt zwei Meldungen) bzw. „3 Meldungen gewählt, 3 Meldungen angelegt.“ (aus einem anderen
Termin). Unter **„Angelegt:“** stehen die neuen Meldungen je Hund, z. B. „Bello (Anna Muster): Trümmer LK 2,
Fläche LK 2“. Ein abgelehntes Anmeldeformular nennt neben dem Dateinamen Hund und Hundeführer, z. B.
„anmeldung.pdf – Bello (Anna Muster): …“, damit du weißt, bei wem du nachfragen musst.

Meldungen nach einem Import oder der Startnummernvergabe zeigen alle Namen; ein langer Text lässt sich im
Fenster rollen. Wurden beim Import Meldungen abgelehnt oder
übersprungen, legt **„Meldung kopieren und schließen“** die ganze Meldung samt vollständiger Listen
in die Zwischenablage (z. B. zum Einfügen in eine E-Mail); die Meldung sagt dann auch, was zu tun ist –
unter jeder abgelehnten Meldung steht ein Rat passend zum Grund (z. B. bei zwei angekreuzten
Prüfungen: je Prüfung ein eigenes Formular oder von Hand anlegen).
Auch nach „OK“ bleibt das Ergebnis des letzten Imports in der Ansicht **„Meldungen einlesen“** unter
**„Letzter Import“** stehen (mit Uhrzeit und Knopf **„Kopieren“**), bis zum nächsten Import oder
Terminwechsel. Sind neue Starts ohne Nummer dazugekommen, bietet dieselbe Meldung am Ende
**„Startnummern vergeben…“** und „Später“ an (siehe [Startnummern vergeben](#startnummern-vergeben)).

## 5. Meldungen einlesen

![Ansicht „Meldungen einlesen“](bilder/handbuch_formular_import.png)

Die Ansicht zeigt drei Wege, Teilnehmer einzulesen – jeweils mit kurzer Erklärung (nach einem
Import steht dazu das Ergebnis unter **„Letzter Import“**, siehe oben):
**„Ausgefüllte Anmeldeformulare (PDF)“**, **„Teilnehmerliste (CSV-Datei)“** und
**„Meldungen aus der OMA (Online-Meldeannahme)“**. Darunter lässt sich der Weg **über ein KI-System** (Foto, Scan,
Word) aufklappen. Nach jedem Import fragt das Programm, ob es fehlende Startnummern gleich
vergeben soll (siehe [Kapitel 4](#4-teilnehmer)).

### Ausfüllbares Anmeldeformular (PDF) – empfohlen

Importieren lässt sich **nur das Anmeldeformular, das dieses Programm selbst erzeugt**
(„Ausdrucke“ → „Anmeldeformular“ → „Erstellen“), und zwar aus **demselben Termin**, in den du importierst.
Nur dieses PDF enthält die Formularfelder, die der Import ausliest. So sieht es aus – Titel
„Anmeldung zur Prüfung (VDH PO-SHS)“, Kopf mit den Termindaten, ohne Vereins- oder Verbandslogos,
ankreuzbar nur die angebotenen Prüfungen:

![Vom Programm erzeugtes Anmeldeformular (Ausschnitt)](bilder/handbuch_anmeldeformular.png)

Das leere Formular erzeugst du auch gleich hier über **„Leeres Anmeldeformular (PDF)…“**, ohne zu „Ausdrucke“ zu wechseln.

**Nicht** importieren lassen sich: das frühere Word-Anmeldeformular (auch nicht als PDF
gespeichert), Excel- und CSV-Listen (die Meldung nennt den richtigen Knopf dafür), Scans und Fotos,
ausgedruckte und von Hand ausgefüllte Formulare sowie ein Formular, das über „Drucken → Als PDF speichern“ weitergegeben wurde – dabei gehen die
Formularfelder verloren. Für diese Fälle gibt es den Weg [per KI](#per-ki-foto-scan-word) weiter
unten.

**Schritt für Schritt:**

1. **Termin vorbereiten:** In den „Termindaten“ über „Veranstaltungsdaten bearbeiten…“
   Verband, Meldestelle und die **angebotenen Prüfungen** eintragen.
2. **Formular erzeugen:** Hier mit **„Leeres Anmeldeformular (PDF)…“** das PDF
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
   (nicht „Drucken → Als PDF“) und schicken die Datei zurück. Bei der **Unterschrift** genügt der
   eingetippte Name; ausdrucken muss dafür niemand. Bei Minderjährigen trägt sich ein Erziehungsberechtigter ein.
4. **Einlesen:** Hier unter „Meldungen einlesen“ mit **„Anmeldeformulare (PDF)
   importieren…“** die zurückgeschickten Dateien auswählen – mehrere auf einmal sind möglich.
   Danach erscheint eine Übersicht: importiert, bereits vorhanden, nicht importiert (mit Grund).

- **Bis 31.12.2026 je Formular genau eine Prüfung.** Sind mehrere angekreuzt, wird das
  Formular nicht übernommen und im Ergebnis mit Grund aufgeführt (für Prüfungen ab 2027 siehe unten).
- **Fehlt nur die Prüfung,** nennt die Übersicht das Formular mit Hund und Hundeführer. **„Jetzt ergänzen…“** öffnet dann
  das Teilnehmerfenster **„Angaben ergänzen“** mit allem, was im Formular steht (auch Gegenstände, Halter und Kontakt); du
  wählst nur noch die Prüfung und speicherst. Mehrere kommen nacheinander („1 von 3“), „Abbrechen“ überspringt nur das
  gezeigte. Mit **„Später“** wird nichts angelegt; liest du dieselbe Datei noch einmal ein, bietet das Programm das
  Ergänzen wieder an. Ist der Hund mit diesem Hundeführer schon gemeldet, wird das Formular übersprungen; die
  Übersicht nennt den Grund. Ist eine zweite Einzeldisziplin gemeint, legst du sie von Hand an. Fehlt noch mehr oder stimmt eine Angabe nicht, wird es mit Grund abgelehnt.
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
  bitte mit dem Teilnehmer klären und eine überzählige Meldung unter „Teilnehmer“ löschen“. Die
  Gegenstände ordnet er dann keiner Meldung zu; ein eigener Hinweis nennt sie zum Nachtragen. Zwei
  Dreikämpfe, drei Kreuze oder dieselbe Disziplin zweimal werden weiter abgelehnt. Für Prüfungen bis
  31.12.2026 bleibt jedes Formular mit mehreren Kreuzen abgelehnt.
- **Nur Prüfungen dieses Termins.** Ist eine Prüfung angekreuzt, die der geöffnete Termin nicht
  anbietet (z. B. ein Formular vom Vorjahr oder der falsche Termin geöffnet), wird das Formular
  abgelehnt. Kläre das dann mit dem Teilnehmer – nur wenn die Prüfung tatsächlich angeboten
  werden soll, ergänzt du sie unter „Termindaten“ → „Veranstaltungsdaten bearbeiten…“.
- **Datumsangaben** (Wurfdatum, Tollwutimpfung) müssen als TT.MM.JJJJ, die Größe als ganze Zahl
  (z. B. „45“ oder „45 cm“) eingetragen sein. Sonst wird das ganze Formular mit Grund abgelehnt –
  dann den Teilnehmer um Korrektur bitten oder ihn unter „Teilnehmer“ von Hand anlegen.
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
- **Nicht übernommen:** die Angabe „18. Lebensjahr vollendet“ sowie Name und Datum bei der
  Unterschrift. Startnummer und Bezahlt-Status trägst du wie gewohnt unter „Teilnehmer“ nach.
- **Erneuter Import:** Eine Meldung mit gleichem Namen, Hund, Art, Leistungsklasse und Disziplin
  wird nicht noch einmal angelegt.

### Teilnehmerliste aus einer CSV-Datei übernehmen

Eine Liste mit einer Zeile je Teilnehmer – z. B. vom Schriftführer – liest du mit
**„CSV-Datei einlesen…“** ein (Karte „Teilnehmerliste (CSV-Datei)“ unter „Meldungen einlesen“; denselben
Befehl gibt es unter „Teilnehmer“ → „Weitere Aktionen“). CSV ist eine einfache Tabelle als Textdatei; Excel und
LibreOffice können sie öffnen und speichern.

**Excel-Dateien gehen hier nicht.** Wählst du eine Datei im Format .xlsx, .xls, .xlsm oder .ods, erkennt das Programm
sie am Inhalt (auch wenn sie in „.csv“ umbenannt wurde), meldet zum Beispiel „Das ist eine Excel-Datei. Bitte
als CSV speichern …“ (bei .ods „OpenDocument-Tabelle“) und importiert nichts.

1. **„Leere CSV-Vorlage speichern…“** klicken – die Datei enthält die passenden
   Spaltenüberschriften (nachname, vorname, rufname_hund, art, stufe, disziplin, …).
2. Die Vorlage in Excel öffnen, je Teilnehmer eine Zeile ausfüllen und wieder **als CSV**
   speichern („CSV UTF-8“ oder „CSV (Trennzeichen-getrennt)“ – beides wird erkannt).
3. Die Datei mit **„CSV-Datei einlesen…“** auswählen.

**„Aufbau der Datei ansehen…“** öffnet ein Fenster mit allen Spalten: Spaltenname, Feld im Programm, was
darin steht und was Pflicht ist, dazu ein kurzes Beispiel. Es sperrt das Programm nicht und kann neben der Tabelle offen
bleiben. **„Spaltennamen kopieren“** legt die Kopfzeile in die Zwischenablage, **„Leere CSV-Vorlage speichern…“**
gibt es dort ebenfalls.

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
nötigen Spalten (z. B. andere Überschriften), bricht der Import mit einem Hinweis ab. Eine unter
„Ausdrucke“ mit **„Teilnehmerliste (CSV)“** gespeicherte Liste lässt sich ebenso wieder einlesen.

### Per KI (Foto, Scan, Word)

Ausgefüllte Meldeformulare (PDF, Word oder Foto/Scan) lassen sich mit einem KI-Assistenten
(z. B. Claude oder ChatGPT) in eine CSV-Datei umwandeln. Dazu unter „Meldungen einlesen“ unten
**„Andere Meldeformulare (Foto, Scan, Word) über ein KI-System einlesen“** aufklappen:

1. **„Prompt kopieren“** klicken.
2. Im KI-Assistenten den Prompt einfügen und die Meldeformulare anhängen.
3. Die erzeugte CSV-Datei speichern und mit **„CSV-Datei einlesen…“** einlesen.

Für beide CSV-Wege gilt: Jede Zeile wird ein neuer Teilnehmer – außer er ist schon gemeldet (gleicher Name, Hund,
Art, Leistungsklasse und Disziplin; dann wird er übersprungen und genannt). Startnummer, Gegenstände und Bezahlt-Status
sind nicht enthalten, diese trägst du danach unter „Teilnehmer“ nach (die Meldung nach dem Import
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
[beispiel_teilnehmer.csv](https://shs-pruefungsprogramm.de/beispiel_teilnehmer.csv)
(im Browser ggf. mit Rechtsklick → „Ziel speichern unter…“ herunterladen).

1. Einen neuen Test-Termin anlegen (siehe [Kapitel 3](#3-termine)) und dabei alle
   „Angebotenen Prüfungen“ ankreuzen (oder keine) – sonst werden Teilnehmer in nicht
   angebotenen Prüfungen beim Einlesen abgelehnt.
2. Unter „Meldungen einlesen“ mit **„CSV-Datei einlesen…“** die Beispieldatei einlesen – alle 20
   Teilnehmer werden übernommen.
3. Startnummern vergeben – die CSV enthält sie nicht: in der Meldung nach dem Import
   **„Startnummern vergeben…“** anklicken (fehlen die Startnummern-Bereiche, führt das Programm dorthin)
   oder einzeln über **„Bearbeiten…“**. Gegenstände bei Bedarf ebenfalls über „Bearbeiten…“.
4. Danach lassen sich Zeitplan, „Ergebnisse eintragen“, Rangliste und Ausdrucke ausprobieren.

Den Test-Termin danach im Startbildschirm wieder löschen. Solange er geöffnet ist, lässt er
sich nicht löschen – vorher einen anderen Termin öffnen oder das Programm neu starten.

### Meldungen aus der OMA übernehmen

Den Meldungs-Export der OMA (Online-Meldeannahme, Datei „OMA-ExportGeneric_Spürhundesport…“)
liest du ohne KI direkt mit **„OMA-Export importieren…“** ein. Jede Zeile wird ein Teilnehmer.
Lies die Datei ein, die die OMA erzeugt hat, ohne sie vorher in Excel zu speichern; Excel-Dateien (.xlsx) lehnt das
Programm auch hier mit einer Meldung ab. Ist die Datei kein OMA-Export, leer oder zu groß, meldet es „Import nicht
möglich“ mit dem Grund.

- **Übernommen:** Vorname, Nachname, Geburtsdatum, E-Mail, Verein, Verband, Mitgliedsnummer
  des Hundeführers. Dazu Rufname, Zwingername, Rasse, Geschlecht, Wurftag, Chipnummer und
  LU-Nr. des Hundes sowie Leistungsklasse und Disziplin. Aus „LK2 Behältnissuche“ wird z. B.
  ED, LK2, Behältnisstrecke, aus „LK1 Dreikampf“ wird DK, LK1.
- Ist beim Hundeführer kein Verband angegeben, wird der Verband des Leistungshefts genommen.
- Wie beim PDF- und CSV-Import werden Meldungen für Prüfungen, die der Termin nicht anbietet,
  nicht übernommen und mit Grund aufgelistet.
- **Nicht übernommen:** Anrede, Land, Zuchtbuchnummer und die Meldungsangaben (Status,
  Mannschaft, Bezahlt, Startgeld, Kommentar). Startnummer, Gegenstände und Bezahlt-Status
  trägst du wie gewohnt unter „Teilnehmer“ nach.
- **Erneuter Import:** Eine Meldung mit gleichem Namen, Hund, Art, Leistungsklasse und Disziplin
  wird nicht noch einmal angelegt. Du kannst also einen späteren Export mit Nachmeldungen
  einfach erneut einlesen.
- Da die LU-Nr. im Halter-Block gespeichert wird, ist im Teilnehmer-Dialog bei importierten
  Meldungen „Halter weicht ab“ angehakt. Das ist kein Fehler.

## 6. Zeitplan

![Ansicht „Zeitplan“ mit zwei Richtern](bilder/handbuch_zeitplan.png)

Der Zeitplan entsteht **vor dem Prüfungstag** und ist eine Orientierung: Die Teilnehmer sehen, wann sie ungefähr dran
sind. Verschiebt sich am Prüfungstag etwas, musst du ihn nicht nachführen; für die Ergebnisse spielt er keine Rolle.

Der Zeitplan hat eine Spalte je Richter. Bei wenigen Richtern werden die Spalten breiter und nutzen
den freien Platz; bei vielen Richtern lässt sich seitlich blättern. Im Kopf jeder Spalte steht, bis wann der Richter
verplant ist. **„Groß anzeigen“** dort zeigt nur diesen Richter, breiter und höher. Das hilft bei großer Schrift und bei
vielen Richtern. Startzeit, Prüfungsdauer und Mindestabstand sind solange ausgeblendet; **„Alle Richter zeigen“** oben
rechts in der Spalte führt zurück.

1. **„Zeitplan-Start (HH:MM)“** eintragen und **„Startzeit speichern“** (Enter genügt auch). „8.30“ geht wie „8:30“. Ist
   die Eingabe keine Uhrzeit, steht nach dem Verlassen des Feldes wieder die geltende Zeit darin, und unten eine Meldung.
   Die **„Standard-Prüfungsdauer“** daneben gilt für neue Blöcke und für „Automatisch verteilen…“; sie wird wie der
   Mindestabstand mit dem Termin gespeichert.
2. Die beim Termin eingetragenen Richter 1–5 erscheinen beim ersten Öffnen automatisch als
   Spalten. Weitere Spalten legst du oben unter **„Mehr“** → **„Richter hinzufügen“** an (das Programm fragt gleich nach
   dem Namen; leer gelassen heißt die Spalte „Richter N“). Mit den Pfeilen im Kopf einer Spalte verschiebst du sie;
   **„Umbenennen…“** und **„Richter löschen“** stehen dort unter **„Mehr“**.
3. Entweder **„Automatisch verteilen…“** für einen ausgewogenen Vorschlag – das **ersetzt** einen
   bereits vorhandenen Plan aller Richter (der Dialog sagt es dann). Im selben Dialog lässt sich
   eine **Mittagspause** (Uhrzeit, Dauer) gleich mit einplanen. Das Fenster zeigt vorher, wann jeder Richter Pause
   hat und warum, z. B. „Bernd Berger: 13:00 Uhr, weil „Trümmer LK 3“ bis dahin läuft“. Beim erneuten Verteilen ist sie
   vorbelegt, auch wenn sie beim letzten Mal nirgends in den Plan kam, weil alle Richter vorher fertig
   waren (eine von Hand entfernte Mittagspause kommt dagegen nicht zurück). Danach bestätigt das Programm ausdrücklich, dass alle Prüfungen eingeplant sind
   und es keine Überschneidungen gibt („Alle 4 Prüfungen mit 7 Teilnehmern sind eingeplant, und es
   gibt keine Überschneidungen.“; der Dreikampf zählt dabei als eine Prüfung), oder nennt, was noch zu prüfen ist – oder von Hand je Richter
   im Kopf seiner Spalte: **„Prüfungsblock hinzufügen…“** (Art, Leistungsklasse, Disziplin, Dauer je
   Teilnehmer; vorgewählt ist eine Prüfung, die noch fehlt) und **„Pause…“**. Reicht der Platz nicht (viele
   Richter, kleiner Bildschirm), stehen beide dort unter **„Mehr“**, die Pause als „Pause hinzufügen…“. Steht die gewählte Prüfung schon
   im Plan, nennt das Fenster den Richter, und das Programm fragt nach: Jedes Team hätte sonst zwei Startzeiten. Doppelt
   eingeplante Prüfungen stehen oben, unter „Offene Starts“ und an den Blöcken als Warnung.
   Der Vorschlag setzt Dreikampf-Teams nie gleichzeitig bei zwei
   Richtern an und hält zwischen ihren Disziplinen den **„Mindestabstand Team“** ein (Feld oben,
   Vorgabe 10 Min.). Dazu beginnen die Dreikampf-Blöcke einer Leistungsklasse mit verschiedenen
   Teams; nur wenn es nicht anders geht, fügt er eine Pause **„Wartezeit (DK)“** ein. Ab der
   Prüfungsordnung 2027 gilt das ebenso für einen Hund, der in zwei Einzeldisziplinen gemeldet ist:
   Seine beiden Starts liegen nicht gleichzeitig und halten den Mindestabstand ein, notfalls mit einer
   Pause **„Wartezeit“**. Wer als Richter früh frei ist, bekommt möglichst gleich einen passenden Block, damit der
   Tag früh endet. Gleiche Meldungen ergeben immer den gleichen Vorschlag.
   Manchmal lässt sich nur mit einem längeren Tag vermeiden, dass ein Team oder Hundeführer bei zwei Richtern gleichzeitig
   steht oder zu wenig Abstand hat. Die Meldung danach sagt es, z. B. „Der Tag endet 25 Minuten
   später, damit niemand gleichzeitig bei zwei Richtern steht.“
   Mit dem Haken **„Dieselbe Disziplin nicht gleichzeitig bei zwei Richtern“** läuft jede Disziplin immer nur bei einem
   Richter, z. B. wenn es nur ein Trümmerfeld gibt. Beim Dreikampf zählt jede Disziplin für sich. Auch dafür kann der Tag
   deutlich länger dauern. Ohne den Haken achtet das Programm nur darauf, wenn zwei Vorschläge sonst gleich gut sind; der
   Tag wird dadurch nie länger und endet nie später als mit dem Haken. Das Programm merkt sich die Wahl mit dem Termin. Was du danach von Hand verschiebst, prüft es
   darauf nicht.
4. Einen Block oder eine Pause anklicken: Unter dem Plan erscheinen die Knöpfe dazu (dieselben auch mit der rechten
   Maustaste). Reihenfolge mit **„Hoch“** / **„Runter“** anpassen, den Block mit **„Zu Bernd Berger“** (bei mehr als
   zwei Richtern **„Zu anderem Richter“** und dann der Name) einem anderen Richter geben, Dauer mit **„Bearbeiten…“** ändern, mit
   **„Pause danach…“** eine Pause anhängen, mit **„Entfernen“** herausnehmen.
   Start- und Endzeiten rechnet das Programm selbst. Jeder Prüfungsblock hat in der Liste eine
   fette Kopfzeile (Teilnehmerzahl und Zeitraum), die Teams stehen eingerückt darunter –
   „Hoch“, „Runter“ und „Entfernen“ wirken immer auf den ganzen Block.
   **„Pause…“** (im Kopf der Spalte oder dort unter „Mehr“) fügt die Pause nach dem gewählten Block ein (ohne Auswahl am
   Ende). Mit **„Bei allen Richtern einfügen, um …“** entsteht dieselbe Pause, z. B. die
   Mittagspause, bei allen Richtern auf einmal – je Richter vor dem ersten Block ab dieser
   Uhrzeit, ein gerade laufender Block wird ohne „genau“ (siehe unten) nicht unterbrochen. Ist ein Richter vor dieser Uhrzeit
   schon fertig, bekommt er keine Pause. Das Fenster zeigt schon vor dem Einfügen für jeden Richter die
   tatsächliche Zeit mit dem Grund bzw. „keine Pause“. Endet der ganze Plan vor der Pause, braucht ihr keine; das Programm
   sagt es und nennt den Weg, falls der Plan später länger wird. Steht um diese Zeit schon eine Pause im Plan, fragt das Programm, ob dort eine
   zweite dazu soll; bei „Nein“ bekommen nur die übrigen Richter eine.
   **Feste Pause:** Mit dem Haken **„genau um diese Uhrzeit beginnen“** (im Pause-Dialog und bei
   „Automatisch verteilen…“) haben alle Richter etwa gleichzeitig Pause, z. B. um 12:00. Bei einer neuen Mittagspause
   ist er schon gesetzt, im Pause-Dialog, sobald sie „Mittagspause“ heißt und für alle Richter gilt. Ein Block, der dann läuft, wird
   unterbrochen, aber nur zwischen zwei Teams: Das laufende Team wird fertig, dann beginnt die Pause, danach geht der Block
   weiter. In der Liste und im PDF steht dort „Fortsetzung nach der Pause“. Es bleibt ein Block, „Hoch“, „Runter“ und
   „Entfernen“ gelten für beide Teile, und die Pause bleibt dabei möglichst bei ihrer Uhrzeit. Ein Block, der
   erst kurz vorher (weniger als 15 Minuten) begonnen hätte, rückt als Ganzes hinter die
   Pause – davor bleibt eine Lücke. Blieben nach der Pause weniger als 15 Minuten übrig, wird nicht unterbrochen, die
   Pause folgt dann nach dem Block. Schiebst du die Pause selbst mit „Hoch“ vor oder mit „Runter“ hinter den Block, bleibt
   sie dort und unterbricht keinen Block mehr. Änderst du später die Startzeit oder kommen Teams dazu, bleibt die Pause bei
   ihrem Block und kann dadurch später beginnen; die Zeile nennt dann beide Uhrzeiten. Beginnt sie mehr als 5 Minuten zu
   spät und könnte früher liegen, steht dort auch „mit „Bearbeiten…“ neu einordnen“. Öffne sie mit „Bearbeiten…“ und
   bestätige mit OK: Dann kommt sie wieder an die Stelle ihrer Uhrzeit, auch wenn du sie vorher selbst verschoben hattest
   oder nur Dauer oder Bezeichnung änderst. Feste Pausen aus älteren Programmversionen unterbrechen nichts; ändere sie mit „Bearbeiten…“ oder verteile neu,
   dann gilt die neue Regel. Eine ältere Programmversion zeigt die Pause nach dem ganzen Block. Eine Pause ohne feste Uhrzeit bekommt sie über **„Bearbeiten…“** → „genau beginnen um“.
   In der Liste steht bei der Pause „fest um 12:00 Uhr“, und wenn sie später
   beginnt, weil davor noch etwas läuft, „geplant 12:00, beginnt 12:30“. Die
   feste Uhrzeit bleibt beim Verschieben erhalten – schiebt man die Pause weiter nach
   vorn, entsteht davor entsprechend eine größere Lücke. Mit **„Bearbeiten…“** lässt sie sich ändern, immer nur für
   die Pause dieses Richters: Die Pause wandert dann an die Stelle, an die sie beim Anlegen käme. Steht ab der neuen
   Uhrzeit keine Prüfung mehr im Plan, bleibt die alte Uhrzeit, und das Programm sagt es. Ohne den Haken „genau
   beginnen um“ schließt die Pause wieder direkt an den Block davor an.
5. Blöcke und Pausen lassen sich auch **mit der Maus ziehen**. Innerhalb derselben Spalte übernimmt der gezogene Eintrag
   die Stelle, auf die du ihn fallen lässt. In der Spalte eines anderen Richters zeigt eine Linie, wo er eingefügt wird,
   auch in einer leeren Spalte; am linken oder rechten Rand rollt der Bereich mit. Esc oder Loslassen daneben ändert nichts.
6. **Anderer Richter ohne Maus:** Mit „Zu …“ kommt der Block an die Uhrzeit, die er bisher hatte. Gäbe das eine neue
   Überschneidung, nimmt das Programm die nächste freie Stelle, sonst das Ende. Eine feste Pause behält ihre Uhrzeit, auch
   die des anderen Richters: Ein Block, der erst kurz davor beginnen würde, kommt nach der Pause, ein länger laufender wird unterbrochen.
   Beginnt die Pause dadurch später, steht unter dem Plan, wann und warum. Die
   anderen Blöcke behalten ihre Reihenfolge, ihre Zeiten rücken nach. Unter dem Plan steht danach, wann der Block jetzt
   beginnt; gesperrt wird nichts, Überschneidungen werden wie sonst rot.
7. **„Zeitplan (PDF)…“** oben erzeugt eine Seite je Richter; Richter ohne Einträge fehlen darin. **„Mehr“** → **„Ablageort öffnen“** zeigt den Ordner der Datei.

**„Rückgängig“** oben (auch **Strg+Z** in dieser Ansicht) nimmt den letzten Schritt am Zeitplan zurück: automatisches
Verteilen (samt Mittagspause), Entfernen, Verschieben, Ändern und Einfügen von Blöcken und Pausen, alles zu den Richtern
sowie Startzeit, Mindestabstand und Standard-Prüfungsdauer. Reihenfolge, Richter, Pausen und Zeiten sind danach genau
wie vorher und gespeichert. Es gilt immer nur der letzte Schritt; mehrere Klicks nacheinander auf die Pfeile eines Feldes zählen
zusammen als einer. Er lässt sich nicht mehr zurücknehmen, wenn sich seitdem Meldungen
oder Startnummern geändert haben, wenn der Plan an anderer Stelle geändert wurde und nachdem der Termin geschlossen
wurde. Angaben in anderen Ansichten ändert „Rückgängig“ hier nie.

**Zwei Richter mit gleichem Namen** (Groß-/Kleinschreibung und Leerzeichen zählen nicht) sind erlaubt; ein Hinweis über
den Spalten und in den Veranstaltungsdaten macht darauf aufmerksam.

Rechts neben den Spalten zeigt **„Offene Starts“** je Art/Leistungsklasse/Disziplin, ob schon ein Block
existiert (grün mit Haken) oder noch fehlt (mit Kreuz, „noch offen“). Passen ab drei Richtern die ersten drei Spalten
nicht daneben, steht dort stattdessen **unter den Spalten eine Zeile**, z. B. „Alles eingeplant“ oder „2 Prüfungen offen“;
auch Überschneidungen nennt sie. Ein Klick darauf (oder Enter bzw. Leertaste) zeigt die ganze Liste, ein zweiter klappt sie
wieder zu. „Groß anzeigen“ heißt bei wenig Platz nur **„Groß“**.

**Überschneidungen:** Steht ein Team gleichzeitig oder mit weniger als dem Mindestabstand an zwei
Stellen – etwa nach dem Verschieben von Hand –, sind die betroffenen Zeilen rot mit Warndreieck markiert
(der Tooltip nennt die andere Stelle), über den Spalten steht ein Hinweis, und unter „Offene Starts“ steht
**„Überschneidungen“** mit allen betroffenen Teams. Vor dem Zeitplan-PDF fragt das Programm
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
> Hündinnen daher die letzte Startnummer ihrer Prüfung geben (Startnummern lassen sich unter „Teilnehmer“
> tauschen), im Zeitplan nachsehen, ob sie dort wirklich zuletzt steht, oder die Reihenfolge mit den Richtern absprechen. Ab dem 01.01.2027 muss die
> Läufigkeit außerdem spätestens vor Beginn der Veranstaltung dem Prüfungsleiter gemeldet werden (neue PO, 6.5).

> **Zeitplan nicht lesbar:** Sind Werte des Zeitplans in der Termin-Datei beschädigt, steht in der Ansicht, welche es
> sind. Geändert wird dabei nichts, und alle anderen Ansichten funktionieren weiter; nur das Zeitplan-PDF entsteht
> nicht. Es hilft ein neuer Plan mit **„Automatisch verteilen…“** (ersetzt den beschädigten) oder eine frühere Sicherung
> unter „Datensicherung“, die aber den ganzen Termin auf ihren Stand zurücksetzt. Sind nur Startzeit, Mindestabstand,
> Standard-Prüfungsdauer oder die feste Uhrzeit einer Pause nicht lesbar (oder der Mindestabstand unmöglich groß), rechnet das Programm mit
> einem Standard (09:00 Uhr, je 10 Minuten, Pause direkt nach dem Block davor) und nennt ihn über den Spalten, bei der
> Startzeit auch nach dem Verteilen und beim PDF. Einträge, die zu keinem vorhandenen Richter gehören, zählt ein
> Hinweis über den Spalten; sie bleiben in der Datei, bis „Automatisch verteilen…“ den Plan ersetzt.

> **Wichtig zu „Entfernen“:** Ein Prüfungsblock merkt sich nur Art, Leistungsklasse, Disziplin
> und Dauer. Wer darin geprüft wird, ergibt sich jedes Mal neu aus der Teilnehmerliste.
> „Entfernen“ löscht deshalb immer den **ganzen Block** (nach einer Rückfrage). Fällt ein Teilnehmer aus, ihn
> unter „Teilnehmer“ mit **„Keine Teilnahme“** markieren (siehe Kapitel 4) – nicht löschen.
> Der Zeitplan passt sich von selbst an.

## 7. Ergebnisse eintragen

![Ansicht „Ergebnisse eintragen“ mit einer ungespeicherten, gelben Zeile](bilder/handbuch_ergebniserfassung.png)

> **Ergebnisse im Web erfassen lassen?** Dafür gibt es die Ansicht **„Richter am Handy“**
> (siehe [Kapitel 12](#12-für-die-prüfungsleitung-termin-im-web-veröffentlichen)).

**So geht es am schnellsten, ohne Maus:**

1. **Startnummer** ins Suchfeld tippen (**Strg+F** führt dorthin) und **Enter** drücken. Das erste leere Punktefeld geht auf;
   steht in der Zeile ein zu hoher Wert (roter Rahmen), zuerst dieses Feld. Ist das Suchfeld leer, öffnet **Enter** das
   erste offene Feld der gezeigten Liste; fehlt dort nichts mehr, steht das unter der Tabelle. **Esc** leert das Suchfeld.
2. **Punkte** tippen, **Enter**, nächstes Feld. Nach dem letzten Feld der Zeile bringt dich Enter zurück ins Suchfeld für
   den nächsten Bogen.
3. **Strg+S** speichert.

Eine Zeile je Teilnehmer, unter dem Namen stehen Hund und Prüfung, bei DK alle drei Disziplinen nebeneinander. Je Disziplin trägst du
**Suche (0 bis 60)** und **Anzeige (0 bis 40)** ein. Bei ED sind die anderen Disziplinen mit „–“
gesperrt. Oben steht, wie viele Starts fertig bewertet sind.

Suchfeld (Name, Hund oder Startnummer; eine Zahl findet genau diese Startnummer) und Auswahl der Prüfung blenden Zeilen nur aus, ebenso **„Nur offene“**: Dann siehst du
nur Starts, bei denen noch Punkte fehlen oder etwas nicht gespeichert ist; die Suche findet trotzdem alle. **„Alle zeigen“**
setzt die Filter zurück. **„Bewertungsbogen … (PDF)…“** unter der Tabelle (auch im Rechtsklickmenü) erzeugt den Bogen der aktuellen Zeile.

- **Gelbe Zeilen** mit Warnzeichen und „nicht gespeichert“ enthalten Änderungen, die noch nicht gesichert sind.
- Der Knopf oben rechts nennt, wie viel noch zu speichern ist (**„1 Änderung speichern“**, **„2 Änderungen
  speichern“** …). Er sichert alle Änderungen auf einmal und meldet, wie viele
  Teilnehmer gespeichert wurden; danach steht dort „Alles gespeichert“. Speichere am Prüfungstag regelmäßig.
- **„Rückgängig“** (**Strg+Z**) nimmt die letzte Eingabe zurück, solange sie noch nicht gespeichert ist. Es geht
  ein Schritt; danach steht unter der Tabelle „Es gibt nichts mehr zurückzunehmen.“
- Nach dem Speichern zeigt die Spalte **Status** einen Haken: grün mit „gespeichert“ bei einem
  normalen Ergebnis, dunkel mit „disqualifiziert“ bzw. „Abbruch“ bei Disqualifikation oder Abbruch.
  Fehlen bei einem gespeicherten Start noch Punkte, steht dort „1 Feld fehlt“ oder „2 Felder fehlen“.
  Den Abbruchgrund zeigt die Spalte „Abbruch“ daneben; mit der Maus auf dem Status steht alles
  zusammen, z. B. „gespeichert: Abbruch: Verletzung Hund“.
- Ein Wert über dem Höchstwert (z. B. 65 bei der Suche) bekommt schon beim Tippen einen **roten
  Rahmen** mit dem Hinweis „Höchstens 60 Punkte“. Enter, Tab, Strg+F und ein Klick in ein anderes Feld gehen dann
  nicht weiter; die **Rücktaste** löscht den Wert, **Esc** verwirft die Eingabe. Steht der Wert schon rot in der Zelle
  und du öffnest sie nur, kommst du ohne Änderung weiter. Speicherst du oder wechselst du die Ansicht, steht unter der Tabelle
  in Rot, bei wem was zu korrigieren ist („… bitte beim Richter nachfragen und korrigieren“).
  So wird die Zeile nicht gespeichert; die Meldung beim Speichern rät ebenfalls, beim Richter
  nachzufragen und den richtigen Wert einzutragen, denn meist steht der Wert schon so auf dem Zettel.
- Es zählen nur ganze Punkte. Eine Eingabe mit **Komma**, Buchstabe oder anderem Zeichen (z. B. „45,“) bleibt wie
  ein zu hoher Wert **rot umrandet** stehen und wird **nicht gespeichert**; schon gespeicherte Punkte bleiben dabei
  erhalten. Auch hier gehen Enter, Tab und ein Klick nicht weiter. Zum Korrigieren die Zelle mit der **Rücktaste**
  leeren oder **Esc** drücken (die Eingabe ist damit verworfen) und die Zahl neu eingeben. Steht so eine Eingabe
  beim **Schließen** des Programms, beim **Terminwechsel**, vor einer Sicherung oder vor einem Ausdruck noch da,
  fragt das Programm nach und nennt sie; beim Schließen und beim Terminwechsel führt „Nein“ (Vorgabe) zurück in
  das Feld.
- Suche **und** Anzeige gehören zusammen. Ist nur eine der beiden Zellen ausgefüllt, wird die
  Zeile nicht gespeichert: „Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“
- **Ergebnis entfernen:** beide Zellen leeren und speichern.
- **„Disqualifiziert“** ist eine Auswahlliste (Klick, Leertaste oder Enter klappt sie auf): **nicht
  disqualifiziert**, **disqualifiziert (ohne Grund)** oder ein Grund laut PO (**Mangelhafte
  Sozialverträglichkeit**, **Unsportliches Verhalten des Hundeführers**). Ist die Spalte zu schmal für den
  ganzen Grund, zeigt die Zelle die Kurzform „Sozialverträglichkeit“ bzw. „Unsportliches Verhalten“ (bei sehr
  wenig Platz „Unsportlich“); der
  volle Grund steht im Tooltip. Bei schmalem Fenster gehen dabei die Spaltenköpfe der Punkte vor: Die Zellen
  „Disqualifiziert“ und „Abbruch“ zeigen dann die Kurzform (beim Abbruch z. B. „Hund verletzt“ oder „HF verletzt“); den vollen Wortlaut zeigen sie erst bei großem
  Fenster (etwa Full HD, maximiert). Bei jeder Disqualifikation sind die Punktezellen leer und gesperrt (sie erscheinen dann
  als abgesetzte Fläche ohne Rahmen); **Entf** nimmt sie zurück, dann stehen auch die Punkte wieder da. Stehen in der Zeile schon Punkte, fragt
  das Programm vorher (Vorgabe „Nein“): „Die eingetragenen Punkte (…) werden bei einer Disqualifikation
  nicht gewertet. Nimmst du die Disqualifikation zurück, zählen sie wieder. Disqualifizieren?“ (ab 01.01.2027 steht
  das bei weiteren betroffenen Starts im selben Fenster wie die Frage nach ihnen, siehe unten). Punkte, die du
  vorher eingetippt und noch nicht gespeichert hast, werden mit der Disqualifikation gespeichert, auch bei
  mitdisqualifizierten Starts; sind sie unvollständig, nennt sie die Meldung beim Speichern. Unzulässige Eingaben
  wie „45,“ oder 65 entfallen dabei, und das Fenster **„Eingaben verworfen“** nennt sie.
- **„Abbruch“** ist eine Auswahlliste mit dem Grund laut Prüfungsordnung: **Ungehorsam**,
  **Verletzung Hund**, **Krankheit** oder **Verletzung HF** (Hundeführer). Die Punktezellen bleiben
  dabei offen, denn es gilt eine **Teilbewertung**: Trag die Punkte der fertigen Disziplinen ein
  und bei Verletzung oder Krankheit auch die der abgebrochenen bis zum Abbruch (Suche und Anzeige
  gehören auch hier zusammen, fehlt ein Teil, trag 0 ein). Bei Ungehorsam
  entfallen bei Prüfungen bis Ende 2026 die Punkte der laufenden Disziplin, lass sie also leer. Ausgewertet wird die Summe der
  eingetragenen Punkte mit dem Eintrag laut PO (z. B. „Abbruch wegen Verletzung des Hundes“), nie
  bestanden und ohne Platz. **„kein Abbruch“** oder **Entf** nimmt den Abbruch zurück. Ein
  Abbruch aus einer älteren Programmversion ohne Grund heißt dort nur „Abbruch“ und sperrt die
  Punkte wie bisher, bis du einen Grund wählst (ab dem 01.01.2027 nicht mehr, siehe unten). Punkte, die du
  vorher eingetippt hast, werden dabei wie bei einer Disqualifikation mitgespeichert, aber nicht gewertet.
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
  - Eine **Disqualifikation** gilt für mehrere Starts, je nach Grund:
    - **Mangelhafte Sozialverträglichkeit** und **ohne Grund:** alle Starts des **Hundes** (gleiche Chip-Nr., sonst
      gleicher Hundeführer und Rufname).
    - **Unsportliches Verhalten des Hundeführers:** alle Starts dieses **Hundeführers** (gleicher Nach- und Vorname,
      Groß- und Kleinschreibung egal), auch mit einem zweiten Hund. Startet derselbe Hund mit einem anderen
      Hundeführer, bleibt dieser Start frei.

    Sind weitere Starts betroffen, fragt das Programm **gleich bei der Auswahl** und nennt sie mit Startnummer,
    Hund und Prüfung, auch Meldungen mit „keine Teilnahme“ und Starts, die schon Punkte haben: **„Alle
    disqualifizieren“**, bei einem zweiten Hund zusätzlich **„Nur Starts von …“** (nur dieser Hund), oder
    **„Abbrechen“** (Vorgabe, nichts ändert sich). Ohne weitere Starts entfällt die Frage. Gespeichert wird wie
    sonst erst mit dem Knopf oben rechts oder **Strg+S**. Ein Start mit eigenem anderem Grund behält ihn.

    ![Rückfrage bei „Unsportliches Verhalten“: Liste der drei betroffenen Starts, Knöpfe „Alle disqualifizieren“, „Nur Starts von Max“ und „Abbrechen“](bilder/handbuch_dq_rueckfrage.png)

  - **Zurücknehmen** (auch mit **Entf**) gilt immer für alle Starts des Hundes, bei unsportlichem Verhalten für alle
    Starts des Hundeführers; das Programm fragt vorher (**„Alle zurücknehmen“** oder „Abbrechen“). Ein vorher
    eingetragener Abbruch gilt danach wieder. Hat der zweite Hund einen eigenen anderen Grund, bleibt er
    disqualifiziert. Nimmst du diesen eigenen Grund zurück, während der Hundeführer wegen unsportlichen Verhaltens
    disqualifiziert ist, bleibt der Start disqualifiziert und nur der Grund wechselt.
  - **Grund ändern:** Von „unsportliches Verhalten“ auf einen Grund, der nur den Hund betrifft, wird der zweite Hund
    wieder frei. Von „ohne Grund“ auf „unsportliches Verhalten“ bekommen alle mitdisqualifizierten Starts dieses
    Hundeführers den neuen Grund.
  - Verlegst du das Datum nachträglich über den 01.01.2027 hinweg, ändert das Programm bestehende
    Disqualifikationen nicht: Prüfe dann die Starts der betroffenen Hunde und Hundeführer selbst.
- **Grund der Disqualifikation** (Auswahl unabhängig vom Datum): **mangelhafte Sozialverträglichkeit** oder
  **unsportliches Verhalten des Hundeführers**, sonst ohne Grund. Mit Grund steht der Eintrag laut
  PO in Rangliste, Ergebnisliste und Bewertungsbogen, und zwar im Wortlaut der PO, die am
  Prüfungsdatum gilt: bis 31.12.2026 „Disqualifikation wegen unsportlichen Verhaltens“, ab
  01.01.2027 „Disqualifikation wegen unsportlichen Verhaltens des Hundeführers“.
- **Notizen** zum Bewertungsbogen (meist aus dem Online-Bewertungsbogen, siehe Kapitel 11): Hat eine
  Disziplin eine Notiz, zeigt ihre Zelle **Suche** oben rechts ein kleines **Notiz-Symbol**. Fährst du
  mit der Maus über die Zelle, steht der Text da. Ein **Doppelklick genau auf das Symbol** öffnet die
  Notiz zum Ansehen und Bearbeiten (höchstens 500 Zeichen, ein Zähler zeigt den Stand); ein Doppelklick
  sonst in der Zelle ändert wie gewohnt die Punkte. Über den **Rechtsklick** auf eine Zelle der
  Disziplin gibt es immer **„Notiz zu &lt;Disziplin&gt; …“**, damit legst du auch eine neue Notiz an. **OK**
  speichert die Notiz sofort in der Termin-Datei; leer gelassen wird sie gelöscht. Noch nicht
  gespeicherte Punkte bleiben dabei unverändert und ungespeichert.
- Suche und Filter blenden nur aus, ungespeicherte Eingaben bleiben erhalten. **„Weitere Aktionen“** →
  **„Liste neu laden“** fragt vorher nach, wenn noch etwas ungespeichert ist.
- Ein Klick auf einen **Spaltenkopf** sortiert nach dieser Spalte (Pfeil im Kopf), ein zweiter
  Klick kehrt die Richtung um. Im Kopf „Name, Hund, Prüfung“ klickst du auf das Wort, nach dem sortiert werden soll.
  Dasselbe gibt es unter **„Weitere Aktionen“** → **„Sortieren nach“**.
- **Eintippen:** Zelle anklicken und einfach die Zahl tippen – sie ersetzt den bisherigen Wert.
  Zum Ändern eines Werts geht auch ein Doppelklick oder **F2**. **Enter** übernimmt
  die Zahl und geht ins nächste Punktefeld desselben Starts, nach dem letzten zurück ins Suchfeld. **Entf** bzw. die **Rücktaste** leert die markierte Zelle.
- Mit der **Tab-Taste** springst du zur nächsten Eingabe: Suche → Anzeige → nächste Disziplin →
  „Disqualifiziert“ → „Abbruch“ → nächste Zeile (Umschalt+Tab zurück). Gesperrte Zellen und
  „–“ werden übersprungen. **Leertaste** oder **Enter** (oder ein Klick) klappt bei „Disqualifiziert“ und bei
  „Abbruch“ (Feld mit Pfeil ▾) die Auswahlliste auf. Dort wählst du mit den
  Pfeiltasten und übernimmst mit **Enter** (oder per Klick), **Esc** bricht ab, **Entf** nimmt den Eintrag zurück. Ist die Liste
  aufgeklappt, schließt der erste Druck auf **Tab** nur die Liste, der zweite springt weiter.
- Gelb wird die Zeile, sobald du die Zelle verlässt oder Enter drückst. Eine gerade getippte Zahl geht beim Speichern, beim Wechsel der Ansicht oder beim Schließen nie
  verloren.

Beim Wechsel der **Ansicht** fragt das Programm bei ungespeicherten Ergebnissen „Jetzt
speichern?“. Bei „Nein“ bleiben sie ungespeichert in der Tabelle stehen, „Abbrechen“ bleibt bei
„Ergebnisse eintragen“. Beim Wechsel des **Termins** stehen „Speichern“, „Verwerfen“ (die
Änderungen gehen verloren) und „Abbrechen“ (im Termin bleiben) zur Wahl. Beim **Schließen** des Programms werden ungespeicherte Ergebnisse
automatisch gespeichert. Lässt sich die Termin-Datei nicht beschreiben (z. B. schreibgeschützter
USB-Stick), erscheint eine Meldung, und das Programm fragt nach, bevor ungespeicherte Ergebnisse
verloren gehen.

Wurde eine Meldung zurückgezogen oder gelöscht, während dazu noch Eingaben ungespeichert waren, entfallen sie. Beim
Speichern, Schließen oder der Rückkehr zu „Ergebnisse eintragen“ nennt das Fenster **„Eingaben verworfen“** den Start
und was entfallen ist, z. B. „Nr. 1 – Muster, Anna: Flächensuche 50/30 (Meldung inzwischen zurückgezogen)“.

## 8. Rangliste, Richter und Behältnisse

### Rangliste

![Ansicht „Rangliste“](bilder/handbuch_auswertung.png)

Je Prüfung gibt es eine eigene Tabelle mit Platz („1. von 2“), Startnummer, Name, Hund, Punkten, davon Suche und
Wertnote. Sie wird automatisch berechnet, sobald Ergebnisse gespeichert sind. Neben dem Namen der Prüfung steht
**„Zwischenstand“** oder **„vollständig“** und wie viele Starts bewertet sind; **„Fehlt noch“** nennt, wer noch kein
vollständiges Ergebnis hat.

- **Suchen und filtern:** Das Suchfeld (**Strg+F**) findet Teilnehmer nach Name, Hund oder Startnummer, daneben wählst du
  eine Prüfung. **„Alle zeigen“** setzt beides zurück. Ein Klick auf eine Spaltenüberschrift sortiert (erneuter Klick
  kehrt die Richtung um).
- **Noch nicht gespeichert:** Stehen unter „Ergebnisse eintragen“ ungespeicherte Änderungen, sagt das ein Hinweis oben; der
  Knopf **„Jetzt speichern“** daneben holt es nach. Fehlen noch Ergebnisse, führt **„Eintragen“** zu den offenen Starts.
- **Drucken:** **„Alle drucken (PDF)…“** speichert dieselbe Ergebnisliste wie „Ausdrucke“. Hast du eine Prüfung
  gewählt, heißt der Knopf z. B. **„DK LK 1 drucken (PDF)…“** und das PDF enthält nur diese. Die Suche ändert daran nichts.
- **Bewertungsbogen:** Zeile anklicken, dann unten **„Bewertungsbogen (PDF)…“** (auch im Rechtsklickmenü).
- **„Weitere Aktionen“** enthält **„Auswertung neu berechnen“**, **„Letzter Bericht vom Holen…“** (siehe „Ergebnisse der
  Richter holen…“) und **„Ablageort öffnen“**.

Bei einem **Abbruch** steht unter den bis dahin erreichten Punkten klein „Teilbewertung“,
damit sie nicht wie ein normales Ergebnis aussehen; in der
Ergebnisliste (PDF) steht dort „(Teilbewertung)“.

„von 2“ zählt nur Starter, deren Ergebnis schon **vollständig** eingetragen ist. Sind in einer
Prüfung noch Teilnehmer offen, steht unter der Tabelle ein Hinweis wie „Hinweis DK LK 1: „von 2“
zählt nur Starter mit vollständigem Ergebnis – 3 noch offen.“ (auch als Tooltip auf der
Platzierung und im Ergebnisliste-PDF). Sind alle eingetragen, stimmt die Zahl mit den
Startern überein.

| Wertnote | ED (max. 100) | DK (max. 300) |
|---|---|---|
| Vorzüglich (V) | ab 96 | ab 286 |
| Sehr Gut (SG) | ab 90 | ab 270 |
| Gut (G) | ab 80 | ab 240 |
| Befriedigend (B) | ab 70 | ab 210 |

- **Bestanden** ist nur, wer in **jeder** Disziplin mindestens 70 Punkte hat – sonst
  „nicht Bestanden (nB)“, unabhängig von der Gesamtpunktzahl. Einen Platz gibt es dann nicht („–“); unter der
  Wertnote steht, welche Disziplin unter 70 Punkten liegt.
- Bei Prüfungen bis Ende 2026 erhalten Punktgleiche denselben Platz, der nächste Platz wird
  übersprungen (1., 2., 2., 4.; ab dem 01.01.2027 entscheidet vorher die Suchleistung, siehe unten).
  Nicht bestanden, Disqualifiziert und Abbruch erhalten keinen Platz, zählen aber bei den
  Startern mit; ihre Wertnote ist rot.
- **Stechen:** Sind mehrere punktgleich auf **Platz 1**, entscheidet ein Stechen. Bis es
  eingetragen ist, steht bei ihnen unter dem Platz „Stechen offen“ und unter der Tabelle der Hinweis „Stechen nötig
  in …“. Nach dem Stechen oben mit **„Stechen-Sieger festlegen…“** den Sieger wählen: Er wird 1.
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

### Richter & Behältnisse

![Ansicht „Richter & Behältnisse“](bilder/handbuch_uebersicht.png)

Oben stehen drei Zahlen: **„Richter mindestens nötig“**, die Zahl der Starts und die Zahl der **einzelnen Suchen**
(eine Einzeldisziplin ist eine Suche, ein Dreikampf drei; höchstens 36 je Richter). Die
Zahl der Richter ist eine Untergrenze: Mehr dürfen es immer sein. Die Tabelle **„Starts je Prüfung“** zeigt dazu die Starts
je Prüfung und Disziplin. Hat
eine Art mit Leistungsklasse (z. B. „DK LK 1“) weniger als 8 Starts, steht dort
„Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: DK LK 1 (5).“, denn die Prüfungsordnung
nennt mindestens 8 Teilnehmer je Prüfung; das Programm sperrt nichts. Eine
Prüfung ohne Teilnehmer wird nicht genannt. **„Richter-Bedarf (PDF)…“** oben erzeugt dieselbe Übersicht als
PDF (mit demselben Hinweis im selben Wortlaut, auch unter „Ausdrucke“), **„Ablageort öffnen“** zeigt den Ordner.

Dazu kommt die **„Vorgeschlagene Anzahl Behältnisse“** mit einer großen Zahl je Leistungsklasse. Gezählt
werden alle Starts mit Behältnisstrecke: ED Behältnisstrecke und alle DK. Jede Klasse braucht eigene
Behältnisse, weil sie sich in Art und Größe unterscheiden.

- **LK 1 und LK 2:** leere Behältnisse einmal je Klasse (LK 1 fünf, LK 2 sieben), dazu für jeden Start ein
  frisches mit Gegenstand.
- **LK 3:** neun leere und für jeden Start eines mit Gegenstand. Dazu kommt es darauf an, wo die
  Verleitung liegt. Deshalb steht hier eine Spanne „x bis y“, darunter die drei Fälle mit ihrer Zahl:

| LK 3, Verleitung … | Prüfungen bis 31.12.2026 (eine Verleitung) | ab 01.01.2027 (drei Verleitungen) |
|---|---|---|
| in vorhandenen Behältnissen | 9 + Starts | 9 + Starts |
| separat, gleiche Suchgegenstände | 9 + Starts + 1 | 9 + Starts + 3 |
| separat, unterschiedliche Suchgegenstände | 9 + Starts + Starts | 9 + Starts + 3 × Starts |
| **Beispiel mit 2 Starts** | 11, 12 oder 13 | 11, 14 oder 17 |

Die materialähnlichen Gegenstände richten sich nach dem Suchgegenstand. Bei unterschiedlichen Suchgegenständen braucht
jeder Start eigene. Ob sie in zusätzlichen Behältnissen bereitliegen, bitte mit dem Richter klären.

**„So wird gerechnet“** klappt die Aufschlüsselung auf (leer, mit Gegenstand, Verleitung, zusammen). Auf der Strecke
stehen gleichzeitig nur 6 (LK 1), 8 (LK 2) oder 10 (LK 3) Behältnisse; der Rest liegt zum Wechseln bereit. Eine
Klasse ohne Starts zeigt 0. Ganz unten steht klein die Zahl für alle Klassen zusammen.

## 9. Termindaten, Checkliste, Abrechnung und Ausdrucke

### Termindaten

![Ansicht „Termindaten“: links Verein, Datum, Prüfungsordnung und Meldestelle, rechts Richter, Gebühren, angebotene Prüfungen und Startnummern-Bereiche](bilder/handbuch_termindaten.png)

Die Ansicht **„Termindaten“** zeigt auf einen Blick, was zum Termin eingetragen ist; was fehlt, ist mit „noch nicht
eingetragen“ gekennzeichnet. **„Veranstaltungsdaten bearbeiten…“** ändert Verein, Ort, Datum, Vereins-Nr., Prüfungsnummer,
Prüfungsleiter, Richter 1–5, die Prüfungsgebühren sowie Verband, Meldestelle und angebotene
Prüfungen (für das Anmeldeformular) nachträglich. Unter dem Datum steht, welche Prüfungsordnung dafür gilt
(bis 31.12.2026 die bisherige, ab 01.01.2027 die neue). Liegt ein neu eingetragenes oder geändertes Datum in der
Vergangenheit, fragt der Dialog vor dem Speichern nach (für Nachträge bleibt das möglich), und die Zeile zur
Prüfungsordnung steht dann rot mit „– das Datum liegt in der Vergangenheit“; das gilt auch beim Anlegen
eines neuen Termins. Ein unverändertes Datum eines vergangenen Termins bleibt ohne Rückfrage und ohne rote Zeile.
Schließt du das Fenster mit „Abbrechen“, Esc oder dem Schließkreuz, obwohl du etwas geändert hast, fragt das Programm
„Eingaben verwerfen?“; mit „Nein“ bleibt das Fenster offen.

Nimmst du den Haken bei einer angebotenen Prüfung weg, für die schon Starts gemeldet sind, fragt das Programm beim
Speichern nach und nennt die Zahl der Starts. Die Starts bleiben gemeldet und behalten ihre Startnummern, die Prüfung
fehlt aber im Anmeldeformular, neue Meldungen dafür werden beim Einlesen abgelehnt, und ihr Startnummern-Bereich
wird entfernt. (Ist danach gar keine Prüfung mehr angehakt, bleiben die Bereiche, und Anmeldeformulare lassen sich
nicht einlesen.)

Steht ein Richter nur im Zeitplan oder nur in den Termindaten, nennt ihn hier eine Hinweiszeile. Mit **„Übernehmen“**
trägst du ihn in der anderen Liste nach; von allein geschieht das nicht. Der Hinweis erscheint erst, wenn der
Zeitplan Richter hat.

### Checkliste

![Ansicht „Checkliste“](bilder/handbuch_verwaltung.png)

Die Ansicht **„Checkliste“** (oben in der Seitenleiste, **Strg+2**) führt durch den Prüfungstermin: der Ablauf aus
Kapitel 1 (von „Wochen vorher“
bis „Zum Schluss“) in einzelnen Schritten zum Abhaken. Ein Haken wird sofort für den geöffneten
Termin gespeichert, oben steht, wie viele Schritte erledigt sind. Beim ersten Öffnen beginnt die Liste beim Abschnitt,
der zum Prüfungsdatum passt (ab 8 Tagen vorher „8 Tage vorher“, ab 3 Tagen „Kurz vorher“, dann „Am Prüfungstag“ und
„Danach“). Ist davor noch etwas offen, steht oben z. B. **„Weiter oben sind noch 3 Punkte offen“**; ein Klick führt
dorthin. Die Abschnitte lassen sich
auf- und zuklappen (fertig abgehakte sind beim Öffnen zugeklappt, hinter dem Namen steht, wie viele Schritte
erledigt sind). **„Drucken (PDF)…“**
druckt sie mit dem aktuellen Stand der Haken („[x]“ erledigt, „[ ]“ offen). **„Mehr“** → **„Alle Haken entfernen“** setzt
die Liste nach einer Rückfrage zurück. Hast du zu einem Schritt den Ausdruck, die Abrechnung bzw. eine Quittung oder
die Datensicherung erstellt, steht dort „heute erstellt, bitte abhaken“ bzw. der Tag; abgehakt wird nur von Hand.

**Anpassen:** Mit **„Liste anpassen“** erscheinen die Knöpfe zum Ändern, **„Fertig“** blendet sie wieder aus.

- Eigene Punkte und Abschnitte legst du mit **„Punkt hinzufügen…“** (in jedem Abschnitt) und
  **„Kategorie hinzufügen…“** an. Eigene Einträge entfernst du mit **„Löschen“** hinter dem Punkt bzw.
  mit **„Kategorie löschen“**; die vorgegebenen Schritte bleiben immer erhalten. Beim
  Anlegen eines neuen Termins schlägt das Programm deine eigenen Abschnitte und Punkte aus dem
  letzten Termin vor, die Haken beginnen leer.
- Vorgegebene Schritte und Abschnitte, die du nicht brauchst, blendest du für diesen Termin aus: mit
  **„Ausblenden“** hinter dem Punkt bzw. mit **„Kategorie ausblenden“**. Ausgeblendetes wird nicht angezeigt und
  nicht mitgezählt, sein Haken entfällt. **„Mehr“** → **„Ausgeblendetes zeigen“** stellt alles wieder her.

Auch die Auswahl, was ausgeblendet ist, schlägt das Programm beim Anlegen eines neuen Termins vor.

### Richter abrechnen

![Ansicht „Richter abrechnen“](bilder/handbuch_abrechnung.png)

Diese Ansicht rechnet die Vergütung der Leistungsrichter ab. Es erscheinen die Richter 1–5 aus den
Veranstaltungsdaten (Ansicht „Termindaten“), und zwar nur die mit eingetragenem Namen. Richter, die nur im Zeitplan
stehen, nennt eine Hinweiszeile; **„Übernehmen“** trägt sie in die Termindaten ein. Freie Plätze ohne alte Eingaben
kommen zuerst. Ist nur noch ein Platz frei, an dem Kilometer, Satz oder Pauschale eines früheren Richters stehen, fragt
das Programm: **„Alte Eingaben leeren und übernehmen“** oder **„Abbrechen“** (Vorgabe). Nach „Abbrechen“ bleibt der
Platz, wie er ist. Ein Name mit mehr als 100 Zeichen wird nicht übernommen; kürze ihn im Zeitplan.

1. Oben stehen die Sätze des Termins: **Vergütung je km** (Standard 0,35 €) und **Tagespauschale
   je Richter** (Standard 50,00 €). Mit **„Sätze ändern…“** änderst du beide. Sätze stehen überall mit zwei
   Nachkommastellen („0,30“); trägst du je Kilometer einen genaueren Satz ein (0,355), bleibt er so und wird so gedruckt.
2. In der Tabelle trägst du je Richter die **Kilometer** ein, als Gesamtstrecke Hin und zurück
   (z. B. 120 oder 85,5; „1.234“ gilt als 1234). Satz und Pauschale stehen in jeder Zeile mit
   den Werten des Termins vorbelegt und lassen sich für einen einzelnen Richter überschreiben
   (z. B. 0 € bei Verzicht). Leer lassen oder den Wert des Termins eintragen bedeutet: es gilt
   wieder der Satz des Termins.
3. **Fahrtkosten** sind Kilometer mal Satz, **Summe** ist Fahrtkosten plus Tagespauschale, auf
   Cent gerundet. Darunter steht die Gesamtsumme.

Ist eine Eingabe keine gültige Zahl (z. B. „12x“ oder „-20“), bleibt der alte Wert. Wechselst du dann die Ansicht oder den
Termin oder schließt das Programm, fragt es nach; „Nein“ (Vorgabe) führt zurück in das Feld, **Esc** verwirft dort die Eingabe.

Die Eingaben werden beim Verlassen des Felds gespeichert und gehören zur Position des Richters
(Richter 1–5): Benennst du einen Richter in den Veranstaltungsdaten um, bleiben die Beträge
stehen. Beim Anlegen eines neuen Termins schlägt das Programm die Sätze aus dem letzten Termin
vor, die Kilometer nicht.

- **„Übersicht als PDF…“** erzeugt die Gesamtübersicht mit allen Richtern.
- **„Quittung…“** (in der Zeile) erzeugt eine Quittung nur für diesen Richter: Betrag in Ziffern und
  Worten, Zweck, Empfänger, dazu Linien für Ort, Datum und Unterschrift von Hand.
- **„Als CSV speichern…“** speichert eine Liste (eine Zeile je Richter mit Datum, Empfänger,
  Verwendungszweck, Kilometer, Satz, Fahrtkosten, Tagespauschale, Betrag und Art „Ausgabe“) für
  ein Vereinstool mit Ein- und Ausgaben.
- **„Ablageort öffnen“** zeigt den Ordner der gespeicherten Dateien.

### Ausdrucke

![Ansicht „Ausdrucke“](bilder/handbuch_export.png)

Die Ansicht **„Ausdrucke“** ordnet alles nach dem Zeitpunkt: **„Vor der Prüfung“**, **„Für den Prüfungstag“** und
**„Nach der Prüfung“**. In jeder Zeile steht, was entsteht, rechts der Knopf **„Erstellen“**; Einzelheiten zeigt der
Tooltip, wenn die Maus auf der Zeile bleibt.
Alles wird ein PDF – nur die Teilnehmerliste ist eine CSV-Datei. Ab Werk
speichert das Programm ohne Nachfrage im Ablageort (Haken „Dateien ohne Nachfrage im Ablageort
speichern“, siehe unten); nimmst du den Haken heraus, fragt es jedes Mal nach dem Speicherort.
Ablageort bzw. Vorschlag ist der Ordner
`Ausdrucke\<Termin>` neben der Termin-Datei (z. B. `…\SHS-Pruefungsprogramm\Termine\Ausdrucke\2026-11-14_Verein`),
nach einem bewusst anderen Ordner dieser. Nach dem Speichern zeigt ein Fenster, wo die Datei
liegt, mit **„PDF öffnen“** und **„Ordner zeigen“** – praktisch, um sie z. B. an eine E-Mail
anzuhängen. **„Ablageort öffnen“** zeigt den Ordner jederzeit im Dateimanager (Explorer bzw. Finder). Mit dem Haken **„Dateien ohne Nachfrage im Ablageort speichern“** (auch unter **„Einstellungen“**, beide zeigen dieselbe Einstellung; ab Werk angehakt) entfällt die Frage nach dem Speicherort in allen Ansichten: Die Datei landet mit dem vorgeschlagenen Namen im Ablageort, eine vorhandene Datei wird nie überschrieben, sondern bekommt „ (2)“ im Namen. Praktisch am Prüfungstag, wenn viele Ausdrucke hintereinander entstehen.

| Zeile | Inhalt |
|---|---|
| **Anmeldeformular** | Ausfüllbares Anmeldeformular mit den Termindaten und den angebotenen Prüfungen, siehe [Kapitel 5](#5-meldungen-einlesen) |
| **Ergebnisliste** | Rangliste mit Wertnoten je Leistungsklasse; im Kopf Verein, Datum und die Richter aus den Termindaten; Spalten Platz, Start-Nr., Name, **Hund** (Rufname), Gesamtpunkte und Wertnote. Bei einem Abbruch steht unter den Gesamtpunkten klein „(Teilbewertung)“. Fehlen noch Ergebnisse (auch halb ausgefüllte, z. B. ein Dreikampf mit nur einer Disziplin), nennt das Programm vorher die Starts und fragt; ein noch offenes Stechen um Platz 1 steht in derselben Frage. Sind Eingaben noch nicht gespeichert, sagt sie, was nach dem Speichern noch fehlt. Erstellst du die Liste trotzdem, steht oben z. B. „Zwischenstand – es fehlen noch 3 Ergebnisse“. Das gilt auch beim Drucken der Rangliste. |
| **Ergebnisliste zum Ausfüllen (leer)** | Formular mit Start-Nr./Name/Hund/Verein, Platz/Punkte/Wertnote leer – z. B. für Papier am Prüfungstag |
| **Etiketten** | Ergebnis-Etiketten zum Aufkleben in der Leistungsurkunde (2 Zeilen je Teilnehmer); unvollständige Ergebnisse mit leeren Punktfeldern – fehlen Ergebnisse, nennt das Programm vorher die Starts und fragt („Ergebnisse eintragen“, „Trotzdem erstellen“, „Abbrechen“), Feld „SH-R“ (darunter klein „(Richter)“) zum Abstempeln |
| **Etiketten Behältnisse** | Etiketten zum Beschriften der Behältnisse, in die die Gegenstände eingesammelt werden: ein Etikett je Hund mit Behältnisstrecke (Dreikampf und Einzeldisziplin Behältnisstrecke) mit Start-Nr., Name, Hund, Prüfung und dem Gegenstand der Behältnisstrecke. Im Dialog stellst du die Größe der Klebefelder (Breite/Höhe in mm, ab 20 mm Höhe) und die Ränder ein und wählst zwischen **Etikettenbogen** (Raster, ohne Linien) und **normalem Papier** (mit Schnittlinien zum Ausschneiden). Unter dem Eingabefeld steht, wie viele Etiketten auf eine A4-Seite passen. Nach der Prüfungsordnung ab 01.01.2027 wird der Gegenstand für die Behältnisstrecke bei der Anmeldung in der Meldestelle abgegeben und in einem Glas oder Beutel mit Name des Hundeführers und Startnummer aufbewahrt – dafür sind diese Etiketten gedacht. Für Fläche und Trümmerfeld übergibt der Hundeführer den Gegenstand dem Richter bei der Anmeldung zur Disziplin. |
| **Statistik** | Prädikat-Übersicht je Art/LK inkl. Jugendliche (unter 18); im Kopf Vereins-Nr., Prüfungsnummer, Richter, Prüfungsleiter. Sind Starts noch nicht vollständig bewertet, steht ihre Zahl darunter; mitgezählt sind sie nicht. |
| **Übersicht für Prüfungsleitung** | Start-Nr., Stammdaten, Gebühr, bezahlt?, Impfpass gültig bis (rot bei fehlendem oder abgelaufenem Datum). Darunter die Summen der Gebühren: bezahlt, offen und gesamt, jeweils mit Zahl der Starts. Bei „Keine Teilnahme“ zählt eine bezahlte Gebühr mit (eine Zeile darunter sagt, wie viel das ist), eine nicht bezahlte weder als offen noch in „Gesamt“. Steht in den Termindaten kein Betrag, sagt das eine Zeile darunter. |
| **Chipnummernliste** | Start-Nr., Name, Hund, Chip-Nr. und rechts ein leeres Kästchen **„Geprüft“** zum Abhaken, sortiert nach Startnummer – für den Chip-Abgleich vor Ort |
| **Abrechnung Leistungsrichter** | Dieselbe Übersicht wie unter „Richter abrechnen“ (Kilometer, Fahrtkosten, Pauschale, Summe) |
| **Checkliste** | Die Ansicht „Checkliste“ mit dem aktuellen Stand der Haken („[x]“ erledigt, „[ ]“ offen), eigene Kategorien und Punkte eingeschlossen |
| **Richter-Bedarf** | Berechnete Zahl benötigter Richter, bei Bedarf der Hinweis „Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: …“, darunter die vorgeschlagene Anzahl Behältnisse mit Aufschlüsselung (wie unter „Richter & Behältnisse“) |
| **Zeitplan** | Eine Seite je Richter |
| **Bewertungsbögen – alle Teilnehmer** | Sammel-PDF aller Bewertungsbögen; vorher Auswahl der Leistungsklassen/Disziplinen. Vorhandene Ergebnisse sind vorausgefüllt. Mit dem Häkchen **„Dreikampf: ein Blatt je Disziplin“** bekommt jeder Dreikampf-Teilnehmer drei Blätter (Trümmerfeld, Flächensuche, Behältnisstrecke) statt des 2-Seiten-Bogens, sortiert nach Disziplin: erst alle Trümmerfeld-Blätter, dann Fläche, dann Behältnis – jeder Richter bekommt seinen Stapel. Ohne Gesamtzeile, mit der Wertungsnoten-Tabelle unten auf jedem Blatt; Einzeldisziplinen bleiben unverändert und stehen vorweg. Die Startnummer steht auf jedem Blatt, beim 2-Seiten-Bogen auch auf Seite 2. Eine in der Datei gespeicherte Notiz zu einer Disziplin (aus dem Online-Bewertungsbogen) erscheint klein neben der Skizze, längere sind gekürzt; ohne Notiz bleibt der Bogen unverändert. Ab LK 2 steht unter jeder Disziplin der Hinweis zu den Verleitungen; ab dem Prüfungsdatum 01.01.2027 im Wortlaut der neuen Prüfungsordnung (ohne Futterverleitungen, in LK 3 mit drei materialähnlichen Gegenständen, mit der Anleitung zur Eigengeruchsverleitung, bei der Behältnisstrecke gekürzt, damit der Dreikampf-Bogen bei zwei Seiten bleibt; vollständig im Online-Bogen) und in kleinerer Schrift. |
| **Teilnehmerliste (CSV)** | Alle Teilnehmer mit allen Stammdaten, Startnummer, Bezahlt und „Keine Teilnahme“ – öffnet sich per Doppelklick bzw. über **„In Excel öffnen“** in Excel und lässt sich auch wieder einlesen. Excel kürzt beim Speichern aber lange Nummern (Chip-Nr.) und entfernt führende Nullen; wer die Liste in Excel bearbeiten will, lädt sie über Daten → Aus Text/CSV und legt diese Spalten als Text fest. Telefonnummern wie „+43-1-5551234“ stehen mit vorangestelltem „'“ in der Datei, damit Excel sie nicht ausrechnet. |

Unten auf jeder Seite einer Liste steht „Stand TT.MM.JJJJ HH:MM, Seite x von y“ (auch bei Statistik, Zeitplan,
Abrechnung, Checkliste und Richter-Bedarf). Bewertungsbögen, Etiketten, Quittungen und das Anmeldeformular haben diese
Zeile nicht.

Gedruckt wird immer der gespeicherte Stand. Sind unter „Ergebnisse eintragen“ noch Eingaben offen, steht oben ein Hinweis
mit **„Jetzt speichern“**, und vor Ergebnisliste, Etiketten, Statistik und Bewertungsbögen (auch vor dem Drucken der
Rangliste) fragt das Programm, ob es sie erst speichern soll. Vor der Ergebnisliste sagt dieselbe Frage auch, wie
viele Ergebnisse nach dem Speichern noch fehlen (gar nicht oder nur halb ausgefüllt, oder gerade geleert), mit bis zu drei
Beispielen, und ob dann ein Stechen um Platz 1 offen ist.

Den Bewertungsbogen eines **einzelnen** Teilnehmers erzeugst du schneller unter
„Teilnehmer“, „Ergebnisse eintragen“ oder „Rangliste“ mit **„Bewertungsbogen (PDF)…“**.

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

![Ansicht „Datensicherung“](bilder/handbuch_datensicherung.png)

Es gibt zwei Karten: **„Sichern“** mit dem Vermerk, wann der Termin zuletzt gesichert wurde und ob er danach geändert
wurde, und **„Zurückholen“** für eine ganze Sicherung und für frühere Ergebnisse.

Gesichert werden immer **alle** Termine aus dem Termine-Ordner in einer einzigen
Sicherungsdatei (ZIP-Datei: eine gepackte Datei mit der Endung `.zip`, die alle Termine enthält; im
Dateifenster als „Sicherungsdatei – ZIP …“ angezeigt). Liegt der geöffnete Termin woanders (z. B. auf einem
USB-Stick), fragt das Programm, ob er mitgesichert werden soll. Darin sind alle Termine mit Teilnehmern, Zeitplan,
Ergebnissen und Abrechnung. Nicht darin sind die PDFs im Ordner „Ausdrucke“ – sie lassen sich jederzeit neu
erzeugen – und die Einstellungen des Programms.

**Automatische Kopie:** Zusätzlich legt das Programm beim Öffnen eines Termins und beim Beenden selbstständig eine Kopie des Termins im Ordner „Auto-Sicherung“ neben dem Termine-Ordner ab (je Termin die letzten zehn; beim Öffnen höchstens alle zehn Minuten, beim Beenden immer). Sie ersetzt die Sicherung nicht, hilft aber, wenn ein Termin auf einem USB-Stick oder Netzlaufwerk liegt und der Datenträger abgezogen wurde. Liegt der Termin auf einem USB-Stick, einer SD-Karte oder einem Netzlaufwerk, weist das Programm beim Start und bei jedem Wechsel auf einen solchen Termin darauf hin, den Datenträger nicht abzuziehen (externe USB-Festplatten meldet Windows als feste Platte, dafür gibt es keinen Hinweis). Die Kopien enthalten alle Teilnehmerdaten unverschlüsselt und werden beim Löschen eines Termins nicht mitgelöscht; der Ordner „Auto-Sicherung“ darf jederzeit von Hand geleert werden. Beginnt oder endet der Name des Termins mit einem Bindestrich, Punkt oder Leerzeichen oder enthält er Zeichen, die in Dateinamen nicht erlaubt sind, steht im Namen der Kopie dahinter eine Kennung (zum Beispiel „A~1a2b3c4d_…“), damit sich ähnlich benannte Termine nicht vermischen. Dort liegt auch, was „Sicherung wiederherstellen…“ überschreibt (siehe unten).

- **„Sicherung erstellen…“:** Ein Passwort ist freiwillig. Auf Wunsch **„Mit Passwort schützen“**
  (die Sicherungsdatei wird dann verschlüsselt), danach den Speicherort wählen, z. B. einen
  USB-Stick. Der vorgeschlagene Dateiname nennt den Umfang und den Tag der Sicherung, z. B.
  `SHS-Sicherung_2026-11-04_alle-Termine.zip`. Wer ein Passwort vergibt: **Ein vergessenes
  Passwort lässt sich nicht wiederherstellen.** Bewahre es getrennt von der Sicherung auf. Ohne
  Passwort ist die Sicherung unverschlüsselt – der Dialog rät deshalb, für USB-Sticks ein Passwort zu
  wählen. Die Meldung am Ende erinnert daran, die Datei auf einen USB-Stick oder einen anderen Rechner
  zu kopieren; dort holst du die Termine über „Sicherung wiederherstellen…“ zurück, auch gleich im Startbildschirm. Das Passwort ist beim Eintippen
  verdeckt; der Haken **„Passwort anzeigen“** macht es sichtbar (auch beim Wiederherstellen). Das Programm speichert es nie.
  Jeder Termin kommt mit seinem zuletzt gespeicherten Stand in die Sicherung, auch der gerade
  geöffnete. Sind unter „Ergebnisse eintragen“ noch Eingaben nicht gespeichert, fragt das Programm vorher:
  **„Speichern“** (Vorgabe) sichert sie mit, **„Ohne diese Änderungen sichern“** lässt sie weg; die Meldung am Ende
  sagt dann, wie viele Ergebnisse in der Sicherung fehlen. Weiß das Programm, dass in der Web-Version auf diesem Rechner noch **Ergebnisse der
  Richter nicht geholt** sind, steht in der Ansicht und im Fenster, bei welchem Termin: Sie sind nicht in der Sicherung. Hol sie am besten vorher
  unter „Richter am Handy“ mit „Ergebnisse der Richter holen…“; sichern kannst du trotzdem. Steht dort **„Unklar, ob alle Ergebnisse der
  Richter in der Sicherung sind“**, lautet im Web etwas anders als in deiner Datei (siehe „Stoppen und Schließen“). Lässt sich eine Datei nicht als Termin lesen
  (z. B. beschädigt), wird sie unverändert mitgesichert, und die Meldung nennt sie.
- **„Sicherung wiederherstellen…“** (hier und im Startbildschirm, dort auch ganz ohne Termin): Fragt bei Bedarf nach dem Passwort. Für jeden Termin,
  den es schon gibt, wählst du **„Überschreiben“**, **„Als Kopie importieren“** oder
  **„Überspringen“** (Vorgabe). Die Frage nennt für beide Fassungen Verein, Datum, Teilnehmer, Bewertete, Startnummern,
  bezahlte Gebühren und Stand. Ein Satz sagt, was beim Überschreiben wegfiele, z. B. „Beim Überschreiben fallen weg:
  4 Startnummern und 4 bezahlte Gebühren.“ Gemeint ist, was nur im vorhandenen Termin steht oder dort anders lautet.
  Umgekehrt kommt dazu, was nur in der Sicherung steht, auch hier Gelöschtes oder eine zurückgenommene Disqualifikation;
  darauf weist die Frage dann hin.
  Dazu vergleicht das Programm, welche Fassung neuer ist. Sicher sagt sie nur zweierlei: dass beide denselben Stand haben oder dass der vorhandene Termin
  nach dieser Sicherung noch geändert wurde. Sonst kennt das Programm nur Uhrzeiten, vielleicht von
  zwei Rechnern. Dann steht dort „vermutlich neuer“, „vermutlich älter“ oder „Unklar“ mit dem Grund. Vergleiche in
  dem Fall die Angaben beider Fassungen; mit „Als Kopie importieren“ bleiben beide erhalten.
  Eine Kopie erkennst du am Zusatz mit dem Zeitpunkt der Sicherung, z. B. **„Kopie vom 09.01.2027, 14:20“**: in der
  Terminübersicht (beim Start und unter „Anderer Termin“) und, wenn sie geöffnet ist, oben in der Seitenleiste. Steht
  in der Sicherung keine Zeit, heißt er „Kopie aus einer Sicherung“. Name und Ausdrucke bleiben unverändert.
  **Vor dem Überschreiben hebt das Programm den vorhandenen Termin immer als Kopie auf**, im Ordner „Auto-Sicherung“ neben
  dem Termine-Ordner. Der Name endet auf `_vor-Ueberschreiben`, z. B.
  `Herbstpruefung_2027-01-09_142000_vor-Ueberschreiben.sqlite`. Gelingt die Kopie nicht (z. B. Platte voll, Termin gerade
  gesperrt), überschreibt das Programm nichts und sagt, warum. Je Termin bleiben die letzten fünf verschiedenen Stände:
  Holst du dieselbe Sicherung mehrmals zurück, verdrängt das deinen eigenen Stand nicht. Unterscheiden sich zwei Stände nur in
  Vermerken (Tag der letzten Datensicherung, was im Web veröffentlicht oder schon geholt ist), bleibt der jüngere. Eine Kopie, mit
  der du weitergearbeitet hast, löscht das Programm nie. So öffnest du eine Kopie: in der Terminübersicht **„Andere
  Termin-Datei öffnen…“** wählen. Soll sie wieder gelten, kopiere die Datei in den Termine-Ordner, dann steht sie in der Liste.
  Einzelne Ergebnisse daraus holst du über „Ergebnisse wiederherstellen…“ zurück, fehlende Teilnehmer unter „Teilnehmer“ →
  „Weitere Aktionen“ → „Aus Sicherung holen…“.
  Den gerade **geöffneten** Termin kann man nicht überschreiben. Dafür erst unter **„Anderer Termin“** einen anderen Termin
  öffnen oder das Programm neu starten, dann noch einmal wiederherstellen.
  Ändert sich ein Termin, während du die Fragen beantwortest (z. B. in einem zweiten Programmfenster), meldet das Programm
  **„Nichts wiederhergestellt“** und nennt ihn. Es ersetzt dann nichts; wähle „Sicherung wiederherstellen…“ noch einmal.
  Am Ende nennt ein Bericht jeden Termin mit Verein und Datum: wiederhergestellt, überschrieben, als Kopie oder
  übersprungen mit dem Grund, dazu zu jedem überschriebenen seine Kopie und deren Ordner. Die Termine findest du
  in der Terminübersicht (beim Start und unter **„Anderer Termin“**).
  Scheitert das Wiederherstellen, bevor der erste Termin übernommen ist, bleibt alles
  unverändert. Ist ein Termin noch in einem zweiten Programmfenster geöffnet, sagt die Meldung das; schließe es und
  versuche es noch einmal. Wird das Programm mitten im Ersetzen beendet (z. B. Stromausfall), kann der Termin danach in der
  Liste fehlen oder nicht lesbar sein. Liegt seine Kopie bereit, sagt das Startfenster: „Das Wiederherstellen von … wurde unterbrochen.
  Der bisherige Stand liegt als Kopie bereit.“ Mit **„Kopie übernehmen“** steht er wieder in der Liste. Dabei wird nichts
  überschrieben: Ist unter dem Namen noch eine nicht lesbare Datei da, bekommt er einen Zusatz wie „(2)“. **„Ausblenden“** nimmt nur den
  Hinweis weg, die Kopie bleibt im Ordner „Auto-Sicherung“. Scheitert es erst danach, zum Beispiel weil unter Windows eine Termin-Datei
  gerade in einem anderen Programm geöffnet ist, meldet das Programm **„Wiederherstellen
  unvollständig“** und nennt die Termine, die schon aus der Sicherung übernommen sind.
  Alle anderen Termine sind unverändert.
- **„Ergebnisse wiederherstellen…“:** Arbeitet nicht mit der ZIP-Sicherung,
  sondern nur mit den automatischen Kopien des **geöffneten** Termins (Ordner „Auto-Sicherung“,
  normale Kopien, Kopien vor dem Löschen und vor dem Überschreiben). Du wählst oben eine Kopie (vorgewählt ist die neueste
  mit Unterschieden; die Liste zeigt je Kopie, wie viele Teilnehmer sich unterscheiden). Darunter
  steht je Teilnehmer, welche Ergebniswerte sich von der Kopie unterscheiden, mit dem **jetzigen
  Stand** und dem **Stand in der Kopie**: eine Disziplin (Suche und Anzeige zusammen),
  Disqualifiziert, Abbruch (mit Grund) oder Stechen-Sieger. Per **Haken** wählst du, welche Werte auf
  den Stand der Kopie zurückgesetzt werden (der Haken am Teilnehmer wählt alle seine Werte).
  Verglichen wird nur, was eindeutig derselbe Start ist: gleiches Team (Name und Hund, bei erfasster Chip-Nr. auch diese),
  gleiche Prüfung und LK. Punkte kommen so nie in einen anderen Start. Ergebnisse der Kopie ohne einen solchen Start, z. B. nach einer
  Ummeldung, stehen darunter als **„Nicht zuzuordnen“** mit ihren Punkten, ohne Haken. Fehlt der Teilnehmer ganz, hole ihn mit „Aus Sicherung holen…“; sonst öffne
  die Kopie über „Andere Termin-Datei öffnen…“ und übertrage die Punkte von Hand.
  Nichts ist vorangekreuzt, „OK“ geht erst mit mindestens einem Haken. Vor dem Überschreiben fragt das Programm nach; die jetzigen Werte lassen
  sich danach **nicht** zurückholen. Gelöschte Teilnehmer holst du unter „Teilnehmer“ → „Weitere Aktionen“ → „Aus
  Sicherung holen…“ zurück. Der Knopf ist bei PostgreSQL gesperrt (dort gibt es keine Kopien).
  Passen Verein oder Datum einer Kopie nicht zum geöffneten Termin, steht in der Liste
  „Verein/Datum weichen ab“, und über der Liste erscheint ein Hinweis. Eine solche Kopie wird nie
  vorgewählt, und beim Übernehmen fragt das Programm nach (das gilt auch für „Aus Sicherung
  holen…“). Enthält eine Kopie Werte, die das Programm nicht kennt, oder fremde Objekte, wird sie
  als „nicht lesbar“ angezeigt bzw. nichts übernommen.

  ![Dialog „Ergebnisse aus automatischer Kopie wiederherstellen“: je Teilnehmer die abweichenden Werte, jetzt und in der Kopie, mit Haken](bilder/handbuch_ergebnisse_aus_kopie.png)

**Umzug auf einen anderen Rechner:** Auf dem alten Rechner eine Sicherung erstellen, auf dem neuen
Rechner das Programm installieren und starten. Bei „Neuer Rechner? Hier holst du deine Termine aus einer
Sicherung.“ auf **„Sicherung wiederherstellen…“** klicken und die Datei wählen. Einen Termin musst du dafür nicht anlegen.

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

Die Seiten sehen aus wie das Desktop-Programm: Auf Laptop und PC steht links die **Seitenleiste** mit
**„Teilnehmer“**, **„Ergebnistabelle“**, **„Termin wechseln“** und **„Abmelden“**, am Handy und Tablet öffnet der Knopf
**„Menü“** oben rechts dieselbe Auswahl. Lange Erklärungen sind eingeklappt; ein Tippen auf die unterstrichene Zeile
mit dem Pfeil öffnet sie. Warnungen und Fehler sind immer zu sehen.

1. **Anmelden** mit Benutzername und Passwort (Groß-/Kleinschreibung beim Benutzernamen egal).
2. **Termin wählen:** Gibt es mehrere veröffentlichte Termine, den richtigen antippen. Unter
   jedem steht, wann er hochgeladen wurde („hochgeladen heute um 9:40 Uhr“); wurde derselbe Termin neu
   veröffentlicht, gilt der mit der späteren Zeit (bei gleichem Prüfungsdatum steht er oben). Bei nur
   einem Termin entfällt dieser Schritt; tippst du dann auf „Termin wechseln“, steht oben „Es ist nur
   ein Termin veröffentlicht.“ Lässt sich ein Termin nicht öffnen, steht er mit einer Meldung in der Auswahl; versuche es
   dort noch einmal oder sag der Prüfungsleitung Bescheid.
3. **Teilnehmerliste:** Oben steht der Zählstand mit Fortschrittsbalken, z. B. **„12 von 40 bewertet, 25 offen,
   2 Abbruch, 1 disqualifiziert“** („offen“ umfasst auch „teilweise“). Jeder Teilnehmer zeigt seinen Stand:
   **„offen“** (grau, noch nichts
   eingetragen), **„teilweise“** (gelb, schon etwas eingetragen, aber noch nicht alles; beim
   Dreikampf mit Zähler wie „teilweise (1 von 3)“ für die vollständigen Disziplinen),
   **„bewertet: 182 Punkte“** (grün, alle Disziplinen mit Suche und Anzeige, mit der Summe; Plätze gibt
   es im Web nicht), **„disqualifiziert“** oder **„Abbruch“** bzw. mit Punkten **„Abbruch: Teilbewertung
   60 Punkte“** (beide dunkel auf Grau). Das Suchfeld **„Nr., Name, Hund“** findet bei
   einer reinen Zahl genau diese Start-Nr., sonst Name oder Hund; **„Nur offene“** zeigt nur Starts,
   die noch nicht fertig bewertet sind, **„Alle“** wieder alle. Teilnehmer antippen. Die Knöpfe **„Trümmer“**,
   **„Fläche“** und **„Behältnisse“** führen direkt zum Online-Bewertungsbogen der jeweiligen Disziplin (siehe unten).
   Am unteren Rand öffnet **„Nächster offener Start: Nr. …“** den nächsten Teilnehmer, der noch nicht fertig bewertet
   ist, in der Reihenfolge der Start-Nr.; nach dem Speichern geht es ab dem gerade gespeicherten Start weiter.

   **Nur deine Disziplin:** Richtest du nicht alles, tippe unter **„Was richtest du?“** deine Disziplin an, auch zwei
   zugleich; noch einmal tippen nimmt sie wieder heraus. Wählst du alle, ist das wie keine Wahl. Die Liste zeigt dann nur Starts, zu denen sie gehört (auch
   Dreikämpfe), und **„offen“** heißt: In deiner Disziplin fehlt noch das Ergebnis. Ein Dreikampf mit fertigem Trümmerfeld ist
   dann für dich fertig („Trümmerfeld gespeichert“), auch wenn der Rest noch fehlt. Danach richten sich auch der Zählstand
   („Trümmerfeld: 4 von 12 offen“), „Nur offene“ und „Nächster offener Start“; statt „Alle“ steht „Auswahl“ am Knopf
   daneben. Solange die Liste eingeschränkt ist, steht oben „Du siehst nur 12 von 40 Starts.“; **„Alle zeigen“** hebt die Wahl auf. Findet die Suche jemanden nur wegen deiner
   Wahl nicht, steht das ebenfalls dort. Die Wahl gilt bis zum Abmelden oder bis du den Termin wechselst. Die
   Ergebnistabelle zeigt immer alle. Gibt es bei der Prüfung nur eine Disziplin, entfällt die Frage.
4. **Ergebnis eintragen:** Je Disziplin **„Suchleistung (0–60)“** und
   **„Anzeigeleistung (0–40)“** eingeben und **„Speichern“** tippen (der Knopf bleibt am unteren Rand im Bild). Danach geht es zurück zur
   Liste; oben steht z. B. **„Gespeichert: Start-Nr. 1, Muster, Anna.“** (oder „Keine Änderungen zu speichern“, wenn du nichts geändert hast). Beide Felder einer Disziplin leeren und speichern löscht das Ergebnis. Ein
   Wert über dem Höchstwert färbt das Feld rot, darüber steht, welche Zahlen möglich sind.
   Weiter unten öffnet **„Bewertungsbogen … öffnen“** den Online-Bewertungsbogen einer
   Disziplin; der Knopf speichert vorher deine Eingaben auf dieser Seite.
5. **Abmelden** in der Seitenleiste bzw. im Menü. Danach bestätigt die Anmeldeseite „Du bist abgemeldet.“
   Nach 12 Stunden ohne Aktivität wirst du automatisch abgemeldet. Speicherst du erst danach, geht nichts verloren: Die
   Anmeldeseite sagt „Deine Anmeldung ist abgelaufen. Es wurde nichts gespeichert.“ und zählt deine nicht gespeicherten
   Eingaben auf. Nach dem Anmelden führt **„Zurück zu den Eingaben“** zum selben Formular; dort stehen sie wieder und
   du speicherst sie wie gewohnt. Stammen die Eingaben nicht von dir (gemeinsam genutztes Gerät), tippe auf **„Ohne diese
   Eingaben weiter“**.

<table>
<tr>
<td width="50%"><img src="bilder/handbuch_web_ergebnis_dk.png" alt="Ergebniseingabe für einen Dreikampf-Teilnehmer"></td>
<td width="50%"><img src="bilder/handbuch_web_ergebnis_fehler.png" alt="Fehlermeldung bei unvollständiger Eingabe"></td>
</tr>
</table>

**Fehlermeldungen** erscheinen rot über dem Formular und beginnen mit „Es wurde nichts gespeichert“, deine Eingaben
bleiben stehen. Das betroffene Feld ist rot umrandet, der Link in der Meldung führt dorthin:

- „Bitte bei … nur Zahlen eintragen.“
- „Suchleistung …: nur Werte von 0 bis 60 möglich.“ / „Anzeigeleistung …: nur Werte von 0 bis 40
  möglich.“
- „…: Bitte Suche UND Anzeige eintragen oder beide Felder leer lassen.“ Ist ein Abbruch gewählt,
  folgt „Keine Anzeige mehr? Dann 0 eintragen.“

**Gut zu wissen:**

- Beim Dreikampf können mehrere Richter **gleichzeitig** denselben Hund bearbeiten – gespeichert
  wird nur die Disziplin, die du tatsächlich geändert hast.
- **Zwei Richter, dieselbe Disziplin:** Hat jemand anderes die Punkte geändert, seit du die Seite geöffnet hast,
  werden sie **nicht überschrieben**. Die Seite nennt den aktuellen Wert und deine Eingabe, und deine Eingabe steht
  noch im Formular. Speicherst du noch einmal, ersetzt sie den aktuellen Wert. Der Hinweis bleibt auch nach einem
  Eingabefehler oder einer neuen Anmeldung stehen. Soll der aktuelle Wert bleiben, gehst
  du ohne Speichern über **„Zur Teilnehmerliste“** zurück. Alles andere wurde schon gespeichert.
- **Disqualifikation und Abbruch** stehen unter den Punkten: **„Disqualifiziert“** anhaken oder
  beim **„Abbruch“** den Grund wählen (ein neuer Abbruch braucht einen Grund; mit Grund darfst du
  Punkte für eine Teilbewertung eintragen, ab dem 01.01.2027 auch bei einem Abbruch ohne Grund aus
  einer älteren Version). Bei „Disqualifiziert“ werden die Punkte nicht gewertet;
  Punkte, die du im selben Schritt eingetragen hast, werden mitgespeichert und zählen nach einer Rücknahme. Hat jemand anderes Disqualifiziert/Abbruch geändert, seit du
  die Seite geöffnet hast, wird deine Änderung daran nicht gespeichert; hat er den Teilnehmer
  inzwischen disqualifiziert, werden auch deine Punkte nicht gespeichert. Die Seite nennt dann den
  aktuellen Stand und wann zuletzt geändert wurde („Zuletzt geändert: vor 2 Min.“; Administratoren sehen
  dazu das Konto). Auch hier bleiben deine Eingaben stehen, bis du noch einmal speicherst; nur eine Disqualifikation
  durch jemand anderen bleibt angehakt, damit du sie nicht aus Versehen zurücknimmst. Fällt dadurch deine eigene Wahl
  weg (z. B. ein Abbruch), nennt die Seite sie. Solange „Disqualifiziert“ angehakt ist,
  sind die Punktefelder grau und nicht antippbar; nimmst du das Häkchen heraus, sind sie sofort frei,
  und Rücknahme und Punkte werden in einem Schritt gespeichert. Sind Punkte
  unvollständig oder zu hoch, wird nichts gespeichert; die Seite nennt den Fehler und die Felder sind offen.
- **Weitere Starts bei einer Disqualifikation (ab 01.01.2027):** Es gelten dieselben Regeln wie am Desktop
  ([Kapitel 7](#7-ergebnisse-eintragen)). Betrifft eine Disqualifikation, ein neuer Grund oder eine Rücknahme weitere
  Starts, kommt vor dem Speichern die Seite **„Disqualifikation bestätigen“** mit allen betroffenen Starts (bei einer
  Rücknahme heißt sie **„Rücknahme bestätigen“**, bei beidem zusammen **„Änderungen bestätigen“**). Bis dahin
  ist nichts gespeichert. **„Alle disqualifizieren“** bzw. **„Alle zurücknehmen“** speichert alles in einem Schritt,
  bei einem zweiten Hund gibt es zusätzlich **„Nur Starts von …“**. Welche Starts nur bei „Alle disqualifizieren“
  dazukommen, steht in einer eigenen Liste. Betrifft das in der Tabelle mehrere Hundeführer,
  wählst du es oben für jeden einzeln und tippst auf **„Auswahl übernehmen“** (nimmst du zugleich eine Disqualifikation
  zurück, heißt der Knopf **„Alles so speichern“**). **„Abbrechen“** führt zurück, deine Eingaben
  stehen noch da. In der Tabelle gibt es eine gemeinsame Seite für alle Zeilen. Steht im Formular noch eine Eingabe, die
  jemand anderes inzwischen anders gespeichert hat, nennt die Seite sie unter **„Offene Konflikte“** und sagt, ob sie
  ersetzt wird. Hat sich inzwischen etwas geändert,
  zeigt das Programm die Seite noch einmal mit der neuen Liste.

  ![Web-Seite „Disqualifikation bestätigen“ auf dem Handy: zwei betroffene Starts, Knöpfe „Abbrechen“ und „Alle disqualifizieren“](bilder/handbuch_web_dq_bestaetigen.png)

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
  Nach dem Speichern nennt die Seite einmal die mitgeänderten Starts („Auch disqualifiziert: …“ bzw.
  „Disqualifikation auch zurückgenommen: …“).
- **Notizen** trägst du im Online-Bewertungsbogen ein (siehe unten).

### Ergebnisse als Tabelle eintragen

![Web-Ergebnistabelle mit Punkten, Disqualifikation, Abbruch und Status](bilder/handbuch_web_ergebnistabelle.png)

Bei vielen Teilnehmern ist die Tabelle schneller: in der Seitenleiste bzw. im Menü **„Ergebnistabelle“** wählen.
Sie ähnelt der Ansicht
„Ergebnisse eintragen“ im Desktop-Programm: eine Zeile je Teilnehmer mit **Start-Nr., Name, Hund**,
**Art/LK**, je Disziplin **Suche (0-60)** und **Anzeige (0-40)**, **Disqualifiziert**,
**Abbruch** und **Status**. Beim Einzelstarter gibt es nur Felder für seine Disziplin, die übrigen
zeigen „–“. Die Zeilen stehen nach **Start-Nr.** sortiert. Die Tabelle lässt sich in ihrem Rahmen
seitlich und nach unten wischen; die erste Spalte mit Nummer und Namen und die Kopfzeile mit den
Disziplinen bleiben dabei stehen. Am Handy zeigt die feste erste Spalte die Start-Nr. und darunter
den gekürzten Namen, damit sie die Spalten „Suche“ und „Anzeige“ nicht verdeckt. Am Handy ist die Seite
je Teilnehmer (Teilnehmerliste, Namen antippen) trotzdem meist bequemer.

1. **Filtern (optional):** Art/LK wählen, eine Start-Nr. oder einen Namen bzw. Hund eingeben und
   **„Filtern“** tippen; die Seite springt danach direkt zur Tabelle mit den Treffern. Zum
   Zurücksetzen **„Alle anzeigen“**. Der Filter lädt die Seite neu – nicht gespeicherte Eingaben
   gehen dabei verloren, deshalb erst speichern, dann filtern.
2. **Eintragen:** Suche und Anzeige je Disziplin eingeben. Beide Felder einer Disziplin leeren
   löscht das Ergebnis. **Disqualifiziert** (Spaltenkopf „Disqualifiziert / Grund der DQ“) hakst du an
   und wählst daneben bei Bedarf den **Grund der DQ** (Mangelhafte Sozialverträglichkeit, Unsportliches
   Verhalten des Hundeführers); beim **Abbruch** wählst du den Grund aus der Liste (Ungehorsam,
   Verletzung Hund, Krankheit, Verletzung HF, bei Prüfungen ab 01.01.2027 auch Fehlverhalten des
   Hundes/Hundeführers (Teilbewertung)). Ein neuer Abbruch braucht einen Grund.
3. **„Alle speichern“** tippen (oben oder unten). Gespeichert werden die Zeilen, die in der Tabelle
   stehen; Zeilen, die du nicht angefasst hast, bleiben unverändert. Danach steht die Tabelle
   wieder bei der letzten geänderten Zeile, die Meldung, z. B. **„Gespeichert: 3 Teilnehmer.“**, steht direkt über der Tabelle.

Der **Status** zeigt den gespeicherten Stand mit denselben Worten wie am PC: „offen“, „4 Felder fehlen“ (gespeichert,
aber noch nicht vollständig), „gespeichert“, „disqualifiziert“ oder „Abbruch: &lt;Grund&gt;“. **Als Administrator** steht darunter klein, wer zuletzt
etwas eingetragen hat und wann, z. B. „zuletzt richterin.a, vor 5 Min. (Trümmerfeld)“ (nach einem
Tag als Datum in deutscher Zeit, „am 19.11.“); zeigt man mit
der Maus darauf, erscheinen die Einzelheiten je Disziplin und für Disqualifiziert/Abbruch. Gemerkt
werden Eintragungen im Web (Tabelle, Seite je Teilnehmer, Bewertungsbogen); Richter sehen diese
Angabe nicht, und sie kommt beim Zurückholen nicht in die Termin-Datei.

**Was die Tabelle für dich entscheidet:**

- **Disqualifiziert** oder ein Abbruch ohne Grund (nur bei Prüfungen bis Ende 2026) sperren die Punkte der Zeile: Eingetragene Punkte
  werden gespeichert, auch im selben Schritt, aber nicht gewertet (Häkchen wieder
  entfernen, und sie gelten wieder). Ein **Abbruch mit Grund** lässt eine Teilbewertung zu; die
  Punkte darfst du eintragen.
- **Bei einem Fehler wird nichts gespeichert.** Steht in irgendeiner Zeile ein Fehler (z. B. nur
  die Suche ausgefüllt, ein Wert über dem Höchstwert, ein Abbruch ohne Grund), erscheint oben
  „Es wurde nichts gespeichert“, die betroffene Zeile ist rot markiert und nennt den Grund. Die
  Meldung oben nennt die Fehlerzeilen mit Start-Nr. (ohne Start-Nr. mit Namen) als Link, z. B. „Zur
  Zeile: Start-Nr. 5.“ – ein Tippen springt zum betroffenen, rot umrandeten Feld. Zu große Werte prüft in der Tabelle das
  Programm beim Speichern (nicht schon der Browser). Alle deine Eingaben bleiben stehen; korrigiere
  die Zeile und speichere erneut.
- **Zwei Richter, dasselbe Feld:** Hat jemand anderes eine Disziplin oder Disqualifiziert/Abbruch
  geändert, seit du die Seite geladen hast, wird dieser Wert **nicht überschrieben**. Die Zeile ist
  gelb markiert mit „inzwischen von jemand anderem geändert“, deiner Eingabe und dem aktuell
  gespeicherten Wert sowie „Zuletzt geändert: …“ (wann; Administratoren sehen auch das Konto); die
  Meldung oben nennt die Zeilen als Link. Wie auf der Seite je Teilnehmer steht deine Eingabe noch im Feld: Es ist
  gestrichelt umrandet, und unter dem Status, der weiter den gespeicherten Stand zeigt, steht „Eingabe nicht gespeichert“.
  Alles andere wurde schon gespeichert.
- **Haken „Meinen Wert übernehmen“:** Er steht links in der gelben Zeile und ist zuerst leer. Soll deine Eingabe den
  aktuellen Wert ersetzen, setze ihn und tippe auf „Alle speichern“. Er gilt für alle offenen Felder der Zeile: Punkte,
  Disqualifikation und Abbruch. Ohne Haken bleibt der aktuelle Wert, auch wenn du andere Zeilen speicherst; deine Eingabe
  bleibt dann stehen, und die Meldung sagt, dass der Haken fehlt. Hat sich der Wert inzwischen noch einmal geändert,
  wird er nicht ersetzt, und du setzt den Haken neu. Soll der aktuelle Wert bleiben, trage ihn ein oder öffne die Tabelle
  neu. Solange eine Zeile offen ist, öffnet „Bogen“ den Bewertungsbogen nicht.
- **Offene Zeilen wiederfinden:** Unten neben „Alle speichern“ steht z. B. „2 Zeilen mit offenem Konflikt“; ein Tippen
  springt zur ersten. Die Zeilen bleiben auch nach einem Eingabefehler, nach „Abbrechen“ auf der Bestätigungsseite und nach
  einer neuen Anmeldung gelb und nennen jedes Mal den Wert, der jetzt gespeichert ist.

### Alle benutzten Bewertungsbögen als PDF

Über der Tabelle öffnet **„Bögen als PDF“** die Erklärung mit dem Knopf **„Benutzte Bögen als PDF“**. Er lädt **alle Bewertungsbögen mit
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
drei Wegen: in der Teilnehmerliste über die Knöpfe mit dem Namen der Disziplin, auf der Seite je
Teilnehmer über **„Bewertungsbogen … öffnen“** oder in der Ergebnistabelle. In der Tabelle steht in
jeder Zeile hinter **Suche** und **Anzeige** einer Disziplin der Knopf **„Bogen“**. Beim Dreikampf
gibt es drei Knöpfe je Zeile, damit jeder Richter sein Blatt für seine Disziplin ausfüllt; beim
Einzelstarter gibt es nur den Knopf seiner Disziplin. **„Bogen“ speichert zuerst alle Eingaben der
Tabelle** und öffnet dann den Bogen im selben Tab. Hat eine Zeile einen Fehler, wird wie bei „Alle
speichern“ nichts gespeichert und die Tabelle bleibt mit der markierten Zeile stehen. Hat jemand
anderes inzwischen einen Wert geändert (gelb markiert), ist alles andere gespeichert, der Bogen öffnet
sich aber nicht, solange eine Zeile offen ist: Setze in ihr den Haken „Meinen Wert übernehmen“ oder trage
den aktuellen Wert ein und tippe dann noch einmal auf „Bogen“.

Oben stehen **Start-Nr., Teilnehmer, Hund, Art/LK, Disziplin** und der **Gegenstand** dieser Disziplin (er fehlt, wenn
im Termin keiner eingetragen ist). Alle Angaben des Papierbogens, auch Zwingername, Verein und Datum, öffnet **„Alle
Angaben des Bogens“** (am Handy ganz unten, am PC rechts). Darunter:

1. **Suchleistung – Punktzahl (0-60)** und **Anzeige – Punktzahl (0-40)** eintragen. Die Punkte landen
   direkt in den Ergebnisspalten – dieselben Werte, die auch die Tabelle zeigt. Beide Felder leeren
   löscht das Ergebnis der Disziplin; die anderen Disziplinen des Hundes bleiben unverändert. Ein
   Wert über dem Höchstwert (z. B. 84 bei Suche) färbt das Feld rot, darüber steht „Bitte eine ganze
   Zahl von 0 bis 60 eintragen.“; gespeichert wird erst nach der Korrektur.
2. Bei Bedarf **Disqualifiziert** anhaken oder einen **Abbruch** mit Grund wählen. Es gelten dieselben
   Regeln wie in der Tabelle (Sperre der Punkte bei Disqualifiziert oder, bis Ende 2026, Abbruch ohne Grund,
   Teilbewertung bei Abbruch mit Grund, ein Abbruch braucht einen Grund). Beides gilt für die ganze
   Prüfung des Teilnehmers, nicht nur für diese Disziplin. Nimmst du das Häkchen „Disqualifiziert“ heraus,
   sind die Punktefelder sofort frei; Rücknahme und neue Punkte werden in einem Speichern übernommen
   (darauf weist der Hinweis unter den Punktefeldern hin).
3. Unter **„Position Gegenstand“** gibst du an, wo der Gegenstand lag, wie in der Skizze des
   Papierbogens. Beim **Trümmerfeld** und bei der **Fläche** ist das Suchgebiet in neun Felder geteilt
   (3 × 3, Feld 1 oben links bis Feld 9 unten rechts); du tippst das passende Feld an. Bei der
   **Behältnisstrecke** wählst du die **Behältnis-Nr.** (LK 1: 1–6, LK 2: 1–8, LK 3: 1–10) und die
   **Kammer-Nr.** (LK 1: 1–3, LK 2: 1–4, LK 3: 1–5). **„keine Angabe“** löscht die Angabe wieder. Die
   Angabe erscheint auf dem PDF-Bewertungsbogen in der Skizze. In LK 1 steht unter den Punkten
   „LK 1: keine Verleitungen“. Ab LK 2 steht dort unter **„Verleitungen LK 2“** bzw. **„Verleitungen LK 3“**
   der **Verleitungs-Hinweis** wie auf dem Papierbogen, z. B. „(Eigengeruchsverleitung,
   5 Spielzeugverleitungen)“. Ab dem Prüfungsdatum 01.01.2027 stehen dort die Aufzählungspunkte der
   neuen Prüfungsordnung im Wortlaut, je Punkt eine Zeile: Verleitungen, materialähnliche Gegenstände
   (LK 3), die Anleitung zur Eigengeruchsverleitung (Trümmerfeld und Behältnisstrecke) und bei der
   Behältnisstrecke, dass die Verleitungsbehältnisse variabel positioniert werden. Der PDF-Bogen zeigt
   denselben Text, nur die Anleitung zur Eigengeruchsverleitung der Behältnisstrecke ist dort aus Platzgründen
   gekürzt.
4. Im Feld **„Notiz zum Bogen (Besonderheiten)“** kannst du bis zu 500 Zeichen festhalten.
5. **„Speichern, nächster Start“** (der dunkle Hauptknopf, am unteren Rand immer im Bild, solange keine Bildschirmtastatur offen ist; auch mit der Eingabetaste) speichert und
   öffnet gleich den Bogen derselben Disziplin für die **nächste Startnummer**, ob schon bewertet oder
   nicht. Wer das ist, steht direkt unter dem Knopf („Danach: Start-Nr. 2, …“); ist dieser Start in der
   Disziplin schon erledigt, steht dahinter z. B. „– Trümmerfeld schon eingetragen“ (am Handy kurz „– schon
   eingetragen“), „– disqualifiziert“ oder „– Abbruch“. Kam der Bogen aus
   einer gefilterten Tabelle, geht es nur innerhalb des Filters weiter. Oben steht dann z. B. „Gespeichert: Start-Nr. 1, Muster, Anna. Weiter mit dem nächsten
   Start.“ Nach der letzten Startnummer der Disziplin geht es zurück dorthin, wo du den Bogen
   geöffnet hast, mit dem Hinweis „Das war der letzte Start in dieser Disziplin.“ Fehlen davor noch Punkte, steht
   das dabei, z. B. „Davor sind noch 2 Starts offen (Start-Nr. 7, 8).“
6. **„Speichern und zurück …“** führt dorthin zurück, wo du den Bogen geöffnet
   hast: zur Zeile in der Tabelle, zur Teilnehmerliste (mit z. B. „Gespeichert: Start-Nr. 1, Muster, Anna.“) oder zur Seite
   des Teilnehmers (mit „Bewertungsbogen gespeichert.“ und dem Knopf **„Nächster offener Start“**).
7. **„Nur speichern“** bleibt auf dem Bogen. Oben bestätigt z. B. „Gespeichert: Start-Nr. 1, Muster, Anna.
   Gesamtpunktzahl Flächensuche: 82, Status: gespeichert.“ Unter „Gespeicherter Stand“ erscheinen die **Gesamtpunktzahl** der Disziplin
   (Suche plus Anzeige, sobald beides gespeichert ist; bei einer Disqualifikation mit „(wird nicht gewertet)“),
   der **Status** dieser Disziplin (z. B. „Trümmerfeld gespeichert“, „Trümmerfeld: 1 Feld fehlt“ oder „Trümmerfeld noch
   offen“, beim Dreikampf dazu „1 von 3 Disziplinen“) und die **Wertnote**: beim Einzelstarter die der Disziplin, beim Dreikampf erst, wenn alle
   drei Disziplinen vollständig eingetragen sind. Bei Prüfungen ab dem 01.01.2027 steht dort auch, für
   welche weiteren Starts die Disqualifikation gilt („Diese Disqualifikation gilt auch für Start-Nr. …“).
8. **Nur beim Dreikampf:** **„Speichern, weiter mit …“** (je ein Knopf für die beiden anderen Disziplinen
   desselben Hundes, z. B. „Speichern, weiter mit Flächensuche“) speichert zuerst und öffnet dann den Bogen
   dieser Disziplin. Der Knopf für die nächste noch offene Disziplin steht neben „Speichern, nächster Start“ am
   unteren Rand. Oben steht im neuen Bogen die bisherige Disziplin, z. B. „Gespeichert: Trümmerfeld.“ bzw. „Keine
   Änderungen zu speichern (Trümmerfeld).“ Bei einem Fehler
   bleibt der Bogen wie bei den anderen Knöpfen mit der Meldung stehen.

Der Link **„Abbrechen / Zurück (ohne Speichern)“** unter den Knöpfen verlässt den Bogen ohne
Speichern auf demselben Weg wie „Speichern und zurück …“.

Bei einem Fehler (z. B. nur die Suche ausgefüllt, ein Wert über dem Höchstwert, eine zu lange Notiz)
wird nichts gespeichert, deine Eingaben bleiben stehen. Hat in der Zwischenzeit ein anderer Richter
dieselben Punkte, Disqualifiziert/Abbruch, die Position oder die Notiz geändert, wird dieser Wert nicht
überschrieben. Der Bogen bleibt offen, auch bei „Speichern, nächster Start“, und nennt den aktuellen Wert. Deine Eingaben
stehen noch in den gestrichelt umrandeten Feldern; erst wenn du noch einmal speicherst, ersetzen sie den aktuellen Stand. Der Hinweis bleibt auch nach einem Eingabefehler
oder einer neuen Anmeldung stehen.
Die Notiz des anderen steht vollständig in einem Kasten über dem Notizfeld und lässt sich von dort kopieren, wenn beide
Texte bleiben sollen.

**Ausdrucken:** Druckst du den Bogen über den Browser, kommt er ohne Menü und Knöpfe auf höchstens zwei Seiten. Das ist
nur eine Arbeitshilfe. Den amtlichen Bogen öffnet **„Amtlicher Bewertungsbogen als PDF“** unter dem gespeicherten Stand,
sobald für den Start etwas gespeichert ist.

**Notizen, Position und Desktop:** Notizen und Positionsangaben werden im Web gespeichert und mit
**„Ergebnisse der Richter holen…“** in die Termin-Datei übernommen; der Bericht nennt, wie viele es waren.
Beide stehen auf dem PDF-Bewertungsbogen. Die Notizen zeigt „Ergebnisse eintragen“ im
Desktop-Programm außerdem als kleines Notiz-Symbol an der Disziplin (siehe Kapitel 7).

## 12. Für die Prüfungsleitung: Termin im Web veröffentlichen

Die Web-Version ist optional. Unter Windows kann sie auf deinem eigenen Rechner laufen, das Programm richtet alles ein
(siehe „Web-Version auf diesem Rechner“). Einen eigenen Server oder Linux beschreibt
[README_CONTAINER.md](../README_CONTAINER.md). Termin, Teilnehmer, Zeitplan und Druck bleiben im
Desktop-Programm; im Web werden nur Ergebnisse eingetragen.

![Admin-Seite „Termine verwalten“ der Web-Version](bilder/handbuch_web_admin_termine.png)

### Web-Version auf diesem Rechner (nur Windows)

Du brauchst keinen Server, nur diesen Rechner und ein WLAN, in dem auch die Handys der Richter sind. Die Web-Version bleibt auf
diesem Rechner und im WLAN, sie steht nicht im Internet. Es gibt zwei Teile: **einmal zu Hause vorbereiten** und **am
Prüfungstag starten**. In der Ansicht **„Richter am Handy“** steht ganz oben immer, was gerade gilt, und genau ein dunkler Knopf für
den nächsten Schritt. Hast du einen eigenen Server, wähle darunter **„Ich habe einen eigenen Server“**.

#### Am Prüfungstag (kurz gefasst)

1. Rechner und Handys ins selbe WLAN. Internet ist nicht nötig, der Hotspot eines Handys genügt.
2. Im Startfenster ist der Termin von heute schon markiert und mit „heute“ gekennzeichnet. Wähle dort **„Termin öffnen und starten…“**, oder
   öffne den Termin und wähle im **Überblick** **„Starten…“**. Beides startet die Web-Version. Nach einem Neustart des Rechners dauert es
   etwa eine Minute länger.
3. Ist das WLAN hier neu, steht vielleicht **„WLAN auf ‚Privat‘ stellen“** oben: Der Knopf öffnet die Windows-Einstellungen, dort
   die Eigenschaften der Verbindung öffnen und **„Privates Netzwerk“** wählen. Tu das nur im Vereinsnetz oder im eigenen Hotspot.
4. **„Für die Richter veröffentlichen…“**, falls noch nicht geschehen. Hast du seitdem Teilnehmer, Startnummern oder Prüfungen geändert,
   erinnert das Programm daran, es noch einmal zu tun.
5. Steht oben grün **„Die Richter können eintragen“**, gib die **Adresse** darunter weiter. In einem anderen WLAN ist sie eine andere als
   zu Hause, und die Handys warnen einmal neu vor dem Zertifikat. Benutzernamen und Passwörter bleiben gleich.
   Öffnet das Programm die Seite im Browser dieses Rechners, steht dort **127.0.0.1**: So heißt der Rechner für sich selbst. An den Handys
   geht nur die Adresse aus dem Programm. Tippe sie ganz ab, mit dem Doppelpunkt und der Zahl am Ende.
6. Der Rechner muss an bleiben und darf nicht in den Energiesparmodus gehen.
7. Zwischendurch und am Ende **„Ergebnisse der Richter holen…“**. Haben alle Starts ein Ergebnis und ist alles geholt, steht oben **„Alles
   geholt“** mit dem Knopf **„Stoppen…“**. Vorher geht es auch über **„Web-Version stoppen…“** (unter „Mehr“). Nach dem Stoppen steht dort
   weiter **„Alles geholt“** und „fertig“, und auch das Startfenster fordert nicht mehr zum Starten auf. Fehlt noch ein Ergebnis oder ist etwas
   nicht geholt, bleibt „Starten“ der nächste Schritt.

Der **Überblick** sagt am Prüfungstag und am Tag danach ganz oben, ob die Richter am Handy eintragen können, ob der Termin noch nicht
veröffentlicht oder die Web-Version aus ist und ob Ergebnisse zum Holen bereitliegen. Tragen die Richter am Handy ein, tippe dieselben Punkte
nicht zusätzlich unter „Ergebnisse eintragen“ ein. Der Überblick selbst startet dafür nichts, er liest nur, wenn die Web-Version ohnehin läuft.

Kommt nach dem Veröffentlichen noch eine **Nachmeldung** dazu, steht oben **„Es fehlt noch: Termin noch einmal veröffentlichen“**. Bis dahin fehlt
der neue Start auf den Handys. Was schon veröffentlicht ist, können die Richter weiter eintragen, und „Ergebnisse der Richter holen…“ geht wie sonst.
Das steht in **„Richter am Handy“** und im Überblick gleich nach der Änderung, ohne „Neu prüfen“, und verschwindet, wenn du sie zurücknimmst.
Gibt es **mehrere Termine am selben Tag**, nennt das Programm den Termin, der noch nicht veröffentlicht ist.

Klappt etwas nicht, geht es immer mit den Papierbögen weiter: Punkte unter „Ergebnisse eintragen“ eintippen.

![Ansicht „Richter am Handy“ am Prüfungstag: Die Web-Version läuft auf diesem Rechner, der Termin ist veröffentlicht](bilder/handbuch_richter_handy.png)

#### Einmal vorbereiten (zu Hause, mit Internet)

Mach das **ein paar Tage vor der Prüfung**. Einen Termin brauchst du erst für den letzten Schritt: Im Startfenster führt **„Vorbereiten…“** bei
„Richter tragen am Handy ein?“ dorthin. Danach steht in diesem Kasten immer, wie weit du bist: was noch fehlt, dass alles vorbereitet ist
oder dass die Web-Version läuft. Beim ersten Mal lädt das Programm zusammen etwa 1,3 GB, und manchmal ist ein Neustart nötig.

1. **„Einrichten…“**: Das Programm prüft den Rechner und geht Schritt für Schritt vor. Fehlt ein Hilfsprogramm (WSL oder Podman), sagt es
   vorher, was installiert wird, woher es kommt, welche Lizenz gilt und ob Administratorrechte nötig sind. Installiert wird nur, wenn
   du zustimmst. Nach einem Neustart (**„Neu starten“**, nicht „Herunterfahren“) geht es dort weiter, wo du aufgehört hast; der
   Überblick und das Startfenster erinnern daran. Am Ende legst du dein **Administrator-Konto** an. Damit meldet sich auch das
   Programm an, die Verbindung trägt es selbst ein.
2. **„Handys freigeben“**: Das Programm legt nach deinem Ja eine Firewall-Regel und eine Weiterleitung für den Port 5443 an, nur für private
   Netze. Windows fragt dabei im Namen von „Windows-Befehlsprozessor“ nach Administratorrechten; das ist dieser Schritt.
3. **„Zugänge für die Richter anlegen“** öffnet die Seite im Browser. Er warnt beim ersten Mal vor dem Zertifikat, das ist hier normal:
   „Erweitert“, dann „Weiter“. Melde dich mit dem Administrator-Konto an, wähle im Menü „Benutzer“ und lege für jeden Richter einen
   Zugang mit der Rolle **„Nur Eintragen“** an. Schreib Benutzernamen und Passwort je Richter auf einen Zettel. Die **Adresse** schreibst du
   erst am Prüfungstag dazu, sie kann am anderen Ort eine andere sein.
4. **„Alles ausprobieren“** startet die Web-Version, prüft jeden Punkt und sagt, was noch fehlt. Öffne zum
   Schluss die angezeigte Adresse mit einem Handy im selben WLAN und melde dich als Richter an. Ob eine zusätzliche Firewall die Handys
   aufhält, zeigt nur dieser Test. Ohne diesen Schritt sagt das Programm nicht „Bereit“, sondern „Fast bereit“. Ein fehlendes oder
   öffentliches WLAN zu Hause hält die Vorbereitung nicht auf, das Programm nennt es nur als Hinweis. Es zählt erst am Prüfungstag.
5. **„Termin veröffentlichen“**: Öffne den Termin und wähle **„Für die Richter veröffentlichen…“**. Das geht schon zu Hause, sobald die
   Startnummern vergeben sind; fehlt eine, sagt es das Programm hier, und beim Veröffentlichen kannst du gleich die nächsten freien nehmen. Erst danach heißt es **„Bereit für den Prüfungstag“**, und dort genügt
   „Starten“. Änderst du später Teilnehmer, Startnummern oder Prüfungen, veröffentliche noch einmal; das Programm erinnert daran.

**Sagt Windows nichts zur Freigabe**, steht oben „Unklar, ob die Handys herankommen“. Bleibt das auch nach **„Neu prüfen“** so, teste es selbst:
Geht die Seite an einem Handy auf, wähle bei „Handys freigeben“ **„Bestätigen…“**. Danach steht dort und oben „von dir bestätigt“ mit dem
Datum, und mit **„Zurücknehmen“** gilt es nicht mehr. Die Bestätigung gilt nur auf diesem Rechner. Sie verfällt, wenn du den Zugriff der Handys
sperrst oder die Web-Version entfernst, und auch, sobald das Programm selbst sieht, dass die Freigabe fehlt, verändert oder anders
vergeben ist, und gilt dann auch nicht wieder, wenn Windows später erneut nichts sagt. Das WLAN prüft es trotzdem jedes Mal.
Sagt Windows nicht, ob es für den Anschluss schon eine andere Weiterleitung gibt, legt **„Freigeben…“** nichts an, damit nichts überschrieben
wird: später **„Neu prüfen“**. Und lässt sich nach **„Zugriff der Handys sperren…“** nicht nachweisen, dass alles entfernt ist, sagt das
Programm genau das. Der Knopf bleibt dann benutzbar.

Danach klappt der Teil zu einer Zeile mit Haken zusammen, und du kannst die Web-Version stoppen. Der Überblick zeigt in den Wochen vor
der Prüfung, ob alles bereit ist.

**Beim Öffnen des Programms** sieht es im Hintergrund nach, ob Programm und Web-Version noch zusammenpassen und nichts fehlt. Ist alles in
Ordnung, sagt es nichts. Sonst steht im Startfenster und im Überblick ein Hinweis mit einem Knopf. Von selbst startet, lädt oder ändert
es nichts.

**„Die Richter können eintragen“** steht oben nur, wenn das Programm alles geprüft hat: Die Web-Version läuft, der Termin steht darin, es
gibt Zugänge, und die Handys kommen heran. Lässt sich etwas davon gerade nicht prüfen, steht dort **„Unklar“** und was zu tun ist.
Solange die Ansicht offen ist, sieht das Programm alle zwei Minuten von selbst nach der Web-Version; Änderungen am Termin zeigt es nach wenigen Sekunden. Klappt das einmal nicht, bleibt der letzte Stand stehen,
und es versucht es nach etwa zehn Sekunden noch einmal; erst dann heißt es „Unklar“. **„Neu prüfen“** zeigt immer sofort das Ergebnis.

#### Stoppen und Schließen

- **„Web-Version stoppen…“** (unter „Mehr“): Termine, Ergebnisse und Zugänge bleiben erhalten. Sind Ergebnisse noch nicht geholt, fragt das
  Programm vorher und bietet **„Erst Ergebnisse holen…“** an. Es fragt auch, wenn heute Prüfung ist und noch Ergebnisse fehlen.
  Am Tag nach dem Prüfungsdatum fragt es immer, denn eine **zweitägige Prüfung** kann noch weitergehen. Liegt in der Web-Version noch ein
  **anderer Termin** von heute oder gestern, fragt es ebenfalls und nennt ihn, auch wenn im geöffneten Termin nichts mehr fehlt. Stoppen
  darfst du trotzdem jederzeit.
  Siehst du dir nach dem Holen erst die Ergebnisse an, wird nichts gestoppt oder entfernt. Das Programm sagt es, und ganz oben in
  „Richter am Handy“ steht der Knopf, mit dem es weitergeht.
  Geholt wird immer in die **geöffnete** Datei. Gehören die Ergebnisse zu einem anderen Termin, nennt das Fenster ihn und bietet
  **„Termin vom … öffnen…“** an. Auch der Bericht nach dem Holen sagt, für welchen Termin geholt wurde und in welchem anderen noch etwas
  liegt, mit demselben Knopf. Hast du dieselbe Datei mehrmals veröffentlicht, gehören alle diese Web-Termine zu ihr, auch wenn du das
  Datum geändert hast: Das Holen geht dann gleich hier. Hast du gerade vollständig geholt, erscheint kein Knopf zum Holen mehr.
- Als geholt gilt ein Ergebnis nur, wenn die Termin-Datei selbst es belegt. Hast du danach eine **ältere Kopie** der Datei eingespielt, sie
  gelöscht oder ist sie gerade nicht erreichbar (zum Beispiel ein USB-Stick), fragt das Programm vor dem Stoppen und Löschen und nennt die
  Datei. Hole die Ergebnisse dann einfach noch einmal.
- Hast du Punkte **selbst berichtigt** und danach noch einmal geholt, bleibt dein Wert. Der Termin gilt dann als geholt, und dabei steht zum
  Beispiel **„Bei 1 Start steht im Web etwas anderes als in deiner Datei“**. Vor dem Stoppen nennt das Programm beide Werte, beim Schließen
  ebenso, und der Bericht vom Holen auch. Noch einmal holen ändert daran nichts. Soll der Wert aus dem Web gelten, trag ihn unter „Ergebnisse
  eintragen“ von Hand ein.
- Hast du nach dem Holen einen alten Wert **aus einer Kopie zurückgeholt** oder eine ältere Sicherung zurückgespielt, steht überall
  **„Unklar, ob alles geholt ist“**, auch im Startfenster und im Überblick. Vor dem Stoppen, Löschen und Schließen nennt das Programm beide
  Werte. Soll der aus dem Web gelten, trag ihn unter „Ergebnisse eintragen“ ein und hole noch einmal. Soll deiner bleiben, bestätige das
  beim Stoppen oder Schließen (ist die Web-Version aus, wähle zuerst „Starten“). Danach steht dort **„Nichts mehr zu holen“** oder „alles andere ist geholt“, bis sich im Web oder an diesen
  Starts in deiner Datei etwas ändert.
- Stoppst du trotzdem oder wählst „Entfernen, Daten behalten“, merkt sich das Programm die gezeigten Werte und fragt vor dem Stoppen und
  Schließen nicht noch einmal danach. Es fragt wieder, wenn sich einer davon ändert oder ein neuer Unterschied dazukommt, wenn beide beim
  Holen inzwischen gleich waren und später wieder verschieden sind, und wenn du Ergebnisse aus einer Kopie zurückholst.
- **Bevor etwas endgültig gelöscht oder ersetzt wird**, vergleicht das Programm die Eintragungen der Richter noch einmal mit deiner geöffneten
  Datei. Was dort fehlt oder anders steht, nennt es mit beiden Werten, auch wenn es schon geholt war und du es danach von Hand geändert hast.
- Hat ein **Richter** den Wert in einem später veröffentlichten Web-Termin derselben Datei berichtigt und hast du ihn von dort geholt, zählt
  diese letzte Änderung: Zum früheren Wert im älteren Web-Termin fragt das Programm dann nicht.
- Löschst du in der Datei einen **Teilnehmer mit Ergebnis**, steht dort sofort „Unklar, ob alles geholt ist“. „Rückgängig“ hebt das wieder
  auf, wenn der Teilnehmer mit derselben Startnummer und demselben Ergebnis zurückkommt und du dazwischen nicht
  geholt hast; sonst sagt die Frage beim Stoppen, dass alles gleich ist. Soll er gelöscht bleiben, nennt die Frage beim Stoppen
  oder Schließen seinen Namen und den Wert aus dem Web mit „in deiner Datei nicht gefunden“, und du bestätigst es dort. Dasselbe gilt, wenn du
  ihn nach dem Holen umbenennst, ihm eine andere Startnummer gibst oder sein Ergebnis leerst. Steht nach dem Holen
  noch **„Unklar“**, hat das Holen alles übernommen, was es konnte, und es bleibt nur ein solcher Unterschied
  übrig. Der Bericht nennt Teilnehmer, die es nicht zuordnen konnte, mit ihren Punkten. **„Noch nicht geholt“** bleibt stehen, wenn das Holen
  abgebrochen wurde oder nicht vollständig war, oder wenn ein Richter inzwischen etwas eingetragen hat: Hole dann noch einmal.
- Hast du einen Teilnehmer nach dem Holen für eine andere Disziplin gemeldet, stehen seine Punkte noch in der Datei, zählen dort aber nicht.
  Das nennt die Frage beim Stoppen, sobald du danach noch einmal geholt hast.
- Lief die Web-Version nach dem letzten Holen ohne das Programm weiter, steht nach der Prüfung **„Unklar, ob alles geholt ist“**: Hole dann bitte
  noch einmal. Hast du sie im Programm gestoppt, weiß es, ob alles geholt ist. Ist sie gestoppt, steht oben zuerst **„Die Web-Version ist
  aus“**, am Prüfungstag nach dem letzten geholten Ergebnis **„Alles geholt“**. „Starten“ geht jederzeit, auch unter „Mehr“.
- Hast du trotzdem gestoppt, nennt der **Überblick** die Prüfung mit **„Holen…“**. Das Programm startet die Web-Version dafür nach
  Rückfrage wieder. Gehört sie zu einem anderen Termin, steht dessen Name da: Öffne zum Holen dessen Datei.
  Hat der Termin **kein Datum**, führt auch das Fenster „Vorbereiten…“ mit **„Termin öffnen und Ergebnisse holen…“** dorthin.
- Schließt du das Programm, während die Web-Version läuft, wählst du **„Weiterlaufen lassen“** oder **„Stoppen“**; das Programm gibt einen
  Rat dazu und schlägt „Stoppen“ nur vor, wenn alles geholt ist und weder heute noch gestern Prüfung war. Fehlt bei einem Termin das
  Prüfungsdatum, rät es im Zweifel zum Weiterlaufen. Haben am Prüfungstag alle Starts ein Ergebnis, ist alles geholt und steht im Web nichts anderes
  als in deiner Datei (außer du hast deinen eigenen Wert schon bestätigt), schlägt es ebenfalls „Stoppen“ vor. Können die Richter am Prüfungstag noch gar nicht eintragen, sagt das Fenster zuerst, was fehlt, zum Beispiel „Termin
  veröffentlichen“, und schlägt **„Zurück“** vor. Verloren geht in keinem Fall etwas.
- **Am zweiten Tag** nennt das Programm neben nicht geholten Ergebnissen auch, was die Handys gerade aufhält, zum Beispiel ein öffentliches
  WLAN. Das steht oben in „Richter am Handy“ und im Überblick.
- Ist heute Prüfung in einem **anderen Termin** als dem geöffneten, steht oben auch das, zusammen mit dem, was die Richter gerade aufhält.
  Läuft alles, führt der Knopf **„Termin öffnen…“** gleich dorthin.

#### Unter „Mehr“

- **„Letzter Bericht vom Holen…“** zeigt noch einmal, was zuletzt übernommen wurde (derselbe Bericht wie unter „Ergebnisse eintragen“).
- **„Web-Version aktualisieren…“** nach einem Programm-Update: Beide müssen dieselbe Version haben, sonst startet eine gestoppte Web-Version
  nicht. Das Aktualisieren braucht Internet (etwa 300 MB). **Mach es gleich zu Hause**; ist am Prüfungsort kein Internet, genügt der
  Hotspot eines Handys. Läuft am Prüfungstag oder am Tag danach noch eine ältere Web-Version, rät das Programm davon ab.
  Das gilt auch, wenn darin ein **anderer Termin** von heute oder gestern steht. Lässt sich das nicht feststellen, sagt es das. Unter „Mehr“
  bleibt das Aktualisieren immer möglich.
  Es arbeitet mit einer Kopie der Datenbank und löscht die alte Version erst, wenn die neue läuft.
  Klappt vorher etwas nicht, bleibt alles wie vorher. Gibt es die passende Version im Internet noch nicht, kannst du es später
  **„Erneut versuchen“**; eine andere nimmt das Programm nie.
- **„Administrator-Passwort zurücksetzen…“**, wenn es niemand mehr weiß: Du wählst das Konto und gibst ein neues Passwort ein. Das Konto
  wird überall abgemeldet, auch auf den Handys. Alles andere bleibt unverändert. Dafür muss die Web-Version laufen. Hat jemand das
  Passwort vorher oft falsch eingegeben, nimmt sie bis zu 15 Minuten lang keine Anmeldung an; dann hilft nur warten.
- **„Zugriff der Handys sperren…“** nimmt Firewall-Regel und Weiterleitung zurück.
- **„Web-Version entfernen…“**: **„Entfernen, Daten behalten“** lässt Termine, Ergebnisse und Konten für das nächste Einrichten auf dem Rechner,
  **„Samt Daten löschen“** löscht alles. Steht eine Eintragung der Richter nicht oder anders in deiner geöffneten Datei, nennt eine zweite
  Rückfrage Startnummer, Name und das Abweichende mit beiden Werten („im Web 54/28, hier 40/20“), bevor sie verloren geht. Ist die Web-Version gestoppt, startet das Programm zum Vergleichen
  kurz nur ihre Datenbank; die Richter kommen dabei nicht heran, und danach ist sie wieder aus. Lässt sie sich ausnahmsweise nicht wieder
  stoppen, steht das in der Rückfrage; dann abbrechen und unter „Mehr“ **„Web-Version stoppen…“** wählen. Lässt sich etwas nicht vergleichen
  oder antwortet die Datenbank unvollständig, fragt das Programm ebenfalls. Podman und WSL bleiben installiert; brauchst du sie nicht mehr, entfernst du sie in Windows
  unter „Einstellungen“ → „Apps“. **Bevor du das Programm deinstallierst**, entferne hier die Web-Version und sperre den Zugriff der Handys;
  beides bleibt sonst auf dem Rechner.

#### Seltene Meldungen

- **„Podman antwortet nicht“** oder **„Unklar. Die Richter können vielleicht weiter eintragen“**: Das Hilfsprogramm Podman antwortet nicht. Sieh an einem Handy nach, ob die Seite
  noch geht. Geht sie, mach einfach weiter und starte den Rechner jetzt nicht neu.
- **„Die Web-Version antwortet nicht“**: Sie läuft, meldet sich aber nicht. Warte kurz und wähle **„Neu prüfen“**. Hilft das nicht, stoppe sie
  unter „Mehr“ und starte sie wieder. Es geht nichts verloren.
- **„Der Anschluss ist belegt“**: Ein anderes Programm benutzt den Port. Das Programm nennt es, wenn es sich feststellen lässt.
- **„Zwei Stände“**: Die frühere Web-Version lief nach einem Aktualisieren noch einmal, zum Beispiel von Hand gestartet, oder jemand hat in
  Podman aufgeräumt. In beiden Ständen kann etwas eingetragen sein. Das Programm löscht nichts und wählt keinen von selbst. **„Stand wählen…“** zeigt zu
  beiden, wann sie zuletzt liefen und welche Termine darin stehen. Danach gilt der gewählte wie gewohnt. Der andere bleibt gestoppt liegen
  und steht unter **„Einzelheiten“**; dort kannst du ihn ansehen und mit **„Einen Stand löschen…“** entfernen. Brauchst du Ergebnisse aus beiden, hole jeden Stand in eine eigene Kopie der Termin-Datei:
  In derselben Datei ersetzen die Werte des zweiten die des ersten, wo beide verschieden sind.
- Sind **zwei Programmfenster** offen, kann immer nur eines an der Web-Version etwas ändern. Das andere bittet dich zu warten.

Die Termine und Ergebnisse sicherst du mit deiner Termin-Datei: Nach **„Ergebnisse der Richter holen…“** steht alles darin.

Hast du früher schon eine SHS-Web-Version nach der Anleitung eingerichtet (Container), erscheint sie weiter unten. Du kannst sie starten,
stoppen und samt ihren Daten löschen; das Programm nennt die Prüfungen darin und vor dem Löschen, was nicht oder anders in deiner geöffneten Datei steht. Andere Container auf deinem Rechner fasst es nicht an.

### Mit eigenem Server (Ansicht „Richter am Handy“)

Das Desktop-Programm kann den Termin selbst auf den Web-Server laden und die Ergebnisse
zurückholen – ohne Umweg über den Browser und ohne Datei hin- und herzukopieren. Die Ansicht **„Richter am Handy“**
führt mit **„Ich habe einen eigenen Server“** in drei Schritten durch: **„1. Verbinden“** (Knopf **„Web-Verbindung…“**), **„2. Termin veröffentlichen“** (**„Für die Richter veröffentlichen…“**) und **„3. Ergebnisse holen“** (**„Ergebnisse der Richter holen…“**). Dort steht
auch die Adresse für die Richter. Das Programm merkt sich beide Verbindungen getrennt, die zu deinem Server und die zu diesem Rechner. Es
veröffentlicht und holt immer dort, wo du gerade bist. Veröffentlichen und Holen laufen mit der Web-Version auf diesem Rechner genauso ab, nur das
Verbinden entfällt.
Das gilt nur für Termine als Datei und ist in der Demoprüfung gesperrt. Tippst du die Punkte vom Papierbogen ab,
brauchst du die Ansicht nicht.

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
den Einstellungen. **„Gemerktes Passwort löschen…“** entfernt es wieder, nach einer Rückfrage.
Das Konto in der Web-Version und sein Passwort ändern sich dadurch nicht. Wird ein
gespeichertes Passwort vom Server abgelehnt, vergisst das Programm es und fragt neu.

**Zwei Fenster des Programms:** Stellst du in einem zweiten Fenster eine andere Web-Verbindung ein, während im ersten gerade
veröffentlicht oder geholt wird, hört das erste auf und sagt, was bis dahin geschehen ist. So landet nie etwas auf der falschen Seite.

**Ohne „Passwort merken“** (oder auf Rechnern ohne Windows-Tresor, dann steht das unter dem Haken)
behält das Programm das Passwort nur im Arbeitsspeicher, bis du es beendest: Ein Passwort, das du
im Dialog „Web-Verbindung“ oder bei der ersten Abfrage eingibst, wird beim nächsten Veröffentlichen
oder Zurückholen nicht erneut abgefragt. Es wird nie auf die Festplatte geschrieben und verworfen,
wenn du den Termin wechselst, die Verbindungsdaten änderst, „Gemerktes Passwort löschen…“
wählst oder der Server es ablehnt. Lässt du das Passwortfeld im Dialog leer, steht dort ein Hinweis:
Das Programm fragt dann beim ersten Veröffentlichen oder Zurückholen danach.

**Vor der Prüfung: „Für die Richter veröffentlichen…“**

1. Stehen unter „Ergebnisse eintragen“ noch
   ungespeicherte Änderungen, fragt das Programm: „Speichern“ veröffentlicht sie mit, **„Ohne diese Änderungen
   veröffentlichen“** lädt nur den gespeicherten Stand hoch, die Änderungen bleiben in der Tabelle stehen.
2. Fehlt noch bei jemandem die **Startnummer**, nennt das Programm die Namen und zeigt, welche freien Nummern es vergeben würde.
   **„Nächste freie Nummern nehmen“** erledigt das in einem Schritt, danach geht es weiter. Brichst du
   danach ab, bleiben die Nummern vergeben; unter „Teilnehmer“ nimmst du sie mit „Rückgängig“ zurück. Fehlt ein Startnummern-Bereich, legt es
   ihn dabei fest. Passt das nicht, weil zum Beispiel ein Bereich voll ist, steht dort **„Startnummern vergeben…“**. Mit
   **„Trotzdem veröffentlichen“** ordnet das Programm die Ergebnisse später nach Name, Hund und Prüfung zu. Teilnehmer mit „keine
   Teilnahme“ zählen nicht.
   Steht bei Teilnehmern aus älteren Dateien eine zu lange Angabe (z. B. beim Telefon), hält das Veröffentlichen an und nennt die
   betroffenen Teilnehmer und Felder (höchstens 15 auf einmal). Kürze sie unter **„Bearbeiten…“** und veröffentliche dann noch einmal.
   Dasselbe gilt für zu lange Notizen (ändern unter **„Ergebnisse eintragen“**) und für unsichtbare, unzulässige Zeichen in einer Angabe, auch in den **„Termindaten“**.
3. Das Programm zeigt, welcher Termin mit wie vielen Teilnehmern übertragen wird (als „keine
   Teilnahme“ markierte werden nicht übernommen). Nach deiner Bestätigung lädt es
   diesen Stand in einer eigenen Datei hoch, ohne den Zeitplan; an deinen Daten ändert sich dabei nichts. Läuft die Web-Version
   auf diesem Rechner, bleibt der Termin auf dem Rechner und im WLAN des Vereins, er kommt nicht ins Internet.
4. Danach sagt das Programm, ob die Richter eintragen können. Es merkt sich, welcher Termin im Web zu dieser Datei gehört.

**Den Termin noch einmal veröffentlichen (z. B. nach einer Nachmeldung):** Steht der Termin schon im Web, fragt das Programm
vorher. Das Fenster sagt, ob die Web-Version auf diesem Rechner oder dein eigener Server gemeint ist:

- **„Erst Ergebnisse holen, dann ersetzen“** (empfohlen): Das Programm holt zuerst die Ergebnisse der Richter in deine Datei,
  lädt dann den neuen Stand hoch und sieht nach, ob er vollständig im Web steht. Erst danach löscht es den alten Termin, und nur,
  wenn dort seit dem Holen niemand etwas eingetragen hat. Hat doch jemand eingetragen, bleibt der alte Termin, der neue wird wieder
  entfernt, und das Programm fragt dich neu. Steht im Web etwas anderes als in deiner Datei, zum Beispiel weil du am PC Punkte
  berichtigt hast, zeigt das Programm diese Werte vor dem Ersetzen: **„Meine Werte gelten, ersetzen“** macht weiter.
  Steht eine Disqualifikation oder ein Abbruch nur in deiner Datei, nennt es das hier mit.
  Sag den Richtern vorher kurz Bescheid, damit niemand mitten im Eintragen ist.
  Stehen schon **mehrere** Termine im Web, die du auf diesem Rechner aus dieser Datei veröffentlicht hast, holt das Programm
  aus allen und ersetzt sie durch einen einzigen. Hat in einem davon inzwischen jemand eingetragen, bleibt dieser stehen, und
  das Programm fragt neu. Termine, die vielleicht von einem anderen Rechner stammen, löscht es dabei nie. Ob ein Termin von
  diesem Rechner kommt, steht in den Einstellungen des Programms. Hast du die Datei auf einen anderen Rechner kopiert oder das
  Programm neu eingerichtet, fehlt dieser Nachweis, und auch eigene Termine bleiben stehen. Holen kannst du daraus trotzdem.
  Werden sie nicht mehr gebraucht, lösch sie in der Web-Version unter „Termine verwalten“. Das Programm nennt sie nur und sagt
  bei Terminen, die es kennt, ob dort noch etwas nicht geholt ist. Steht dort noch etwas, fragt es vor dem Ersetzen, ob es auch
  daraus holen soll (siehe „Noch nicht geholt?“).
  Steht nur **ein** Termin dieser Prüfung im Web und kann das Programm nicht belegen, dass du ihn hier aus dieser Datei veröffentlicht
  hast, warnt es: Er kann von einem anderen Rechner stammen. Es nennt, wann er veröffentlicht wurde, und **„Abbrechen“** ist
  vorgewählt. Ersetze ihn nur, wenn du sicher bist, dass er zu dieser Datei gehört.
  Hast du seit dem Veröffentlichen auf diesem Rechner **Verein oder Datum geändert**, fragt das Programm nach dem früheren
  Termin extra: **„Früheren Termin löschen?“** Es zeigt die Angaben im Web und die deiner Datei und nennt alle Werte, die dort anders
  lauten. **„Stehen lassen“** ist
  vorgewählt, auch Esc löscht nichts. **„Im Web löschen“** passt, wenn du zum Beispiel nur den Vereinsnamen berichtigt hast.
  Gelöscht wird er erst, wenn der neue Stand im Web steht, und nur, wenn alles daraus geholt ist und niemand mehr etwas
  eingetragen hat. Benutzt du die Datei für eine neue Prüfung weiter, lass ihn stehen. Steht dort jemand, den es mit diesem
  Namen und Hund in deiner Datei nicht gibt, löscht das Programm ihn nicht und nennt den Grund.
- **„Zusätzlich veröffentlichen“**: Der alte Termin bleibt. Die Richter sehen dann zwei Termine; sag ihnen, welcher gilt.
  Beim Holen nimmt das Programm alle Termine zusammen, die es selbst aus dieser Datei veröffentlicht hat, solange Verein und
  Datum gleich geblieben sind. Haben Richter in beiden etwas Verschiedenes zum selben Start eingetragen, übernimmt es nichts
  davon und nennt beide Werte (siehe „Welcher Wert gilt?“). Beim nächsten Veröffentlichen kannst du sie wieder durch einen
  einzigen ersetzen.
- **„Abbrechen“**: Es ändert sich nichts.

Reißt die Verbindung dabei ab oder endet das Programm, geht nichts verloren: Der alte Termin wird nur gelöscht, wenn alles
aus ihm in deiner Datei steht. Klick dann noch einmal auf „Für die Richter veröffentlichen…“, das Programm sieht nach,
was im Web steht. Einen unfertigen neuen Termin räumt es dabei selbst weg, aber nur, wenn dieser Rechner ihn angelegt hat und dort
niemand etwas eingetragen hat. Alles andere löscht es nie, ohne dich zu fragen. Nicht ersetzen kann es einen Termin, aus dem nicht alles übernommen werden konnte, Termine, in denen
Verschiedenes steht, und Termine auf einer Web-Version, die älter ist als das Programm. Es sagt dann, warum.

**Nach der Prüfung: „Ergebnisse der Richter holen…“**

1. Ist der Datei noch kein Servertermin zugeordnet, bietet das Programm die Terminliste des
   Servers zur Auswahl an (der passende Termin ist vorgewählt). Termine, die es selbst aus dieser Datei veröffentlicht hat,
   erkennt es wieder und holt sie zusammen. Bei einer älteren Web-Version geht das nach einer unterbrochenen Verbindung nicht,
   dann fragt es. Steht ein weiterer mit demselben Verein und Datum im Web, fragt es, welcher
   gemeint ist. Termine, die auf dem Server nicht lesbar sind, nennt
   es darüber; sie lassen sich nicht wählen.
   Passen Verein oder Prüfungsdatum des Servertermins nicht zur geöffneten Datei, warnt das Programm vorher und zeigt beide
   Angaben. Meist ist dann nur die falsche Datei geöffnet: **„Abbrechen“** und zuerst die passende öffnen. Hast du nur den
   Vereinsnamen berichtigt, wähle **„Trotzdem holen“**. Für genau diese Angaben fragt das Programm dann nicht noch einmal.
   Bekommt es Verein und Datum vom Server nicht, sagt es das ebenfalls vorher. Am besten brichst du dann ab und versuchst es
   gleich noch einmal.
2. Das Programm vergleicht zuerst und fragt nur, wenn etwas neu ist. Die Rückfrage nennt den Termin im Web und für wie viele
   Teilnehmer dort etwas Neues steht. Haben beide denselben Wert geändert, sagt sie: **Haben beide geändert, gilt der Wert der
   Richter.** Ändert sich dabei ein Wert in deiner Datei, steht er schon in der Rückfrage, zum Beispiel „46/36 → 48/36“ (bis zu acht
   Werte, der Bericht nennt alle). **„Holen“** und **„Abbrechen“** stehen immer an derselben Stelle.
   Ist nichts neu, sagt es das ohne Rückfrage. Nach der Bestätigung legt das Programm **zuerst automatisch eine Kopie** deiner
   Termin-Datei an (Ordner „Auto-Sicherung“) und arbeitet dann die Web-Ergebnisse über die **Startnummer** ein.
   Konnte die Kopie nicht angelegt werden, fragt es nach, ob du trotzdem fortfahren willst.
   Fehlt die Startnummer im Web oder in der Datei, zählen Nachname, Vorname, Hund und Prüfung, aber nur, wenn es auf beiden
   Seiten genau einen passenden Start gibt. Stehen auf beiden Seiten verschiedene Nummern, wird nichts übernommen.

   **Schreibfehler berichtigt?** Stimmen Startnummer, Vorname und Prüfung, weicht aber der Nachname oder der Hund ab, fragt das
   Programm in einem Fenster nach, ob es derselbe Start ist, z. B. „Im Web Hund „Balou“, hier „Balu““. Darunter stehen die Werte aus
   dem Web und was bisher in der Datei steht. Setz den Haken nur, wenn es derselbe Start ist. Ohne Haken wird für ihn nichts
   übernommen, und er steht als „nicht übernommen“ im Bericht. **„Abbrechen“** bricht das ganze Holen ab.
   Dein Haken gilt auch beim nächsten Holen, bis sich eine der Angaben ändert. Er steht in der Termin-Datei: Spielst du die
   automatische Kopie wieder ein, fragt das Programm neu.
   Das Programm fragt nicht, wenn die Startnummern vertauscht sein könnten, und auch nicht, wenn die Werte aus dem Web schon
   in der Datei stehen.

   **Im Web gelöscht?** Hat ein Richter Punkte im Web gelöscht, zum Beispiel weil sie beim falschen Hund standen, und du hattest
   sie schon geholt, fragt das Programm im selben Fenster: „Nr. 5 …: im Web gelöscht, hier 40/20. Auch hier löschen?“ Ohne Haken
   bleiben sie stehen, und das Programm fragt erst wieder, wenn sich im Web etwas ändert. Der Bericht nennt sie dann bei jedem Holen
   unter **„Im Web gelöscht, hier behalten“**. Hast du die Punkte inzwischen selbst geändert, bleiben sie ohne Frage. Die Rückfrage vor dem
   Holen und der Bericht sagen es dir: „im Web gelöscht, hier steht inzwischen 41/21, bleibt“.

   **Weiß das Programm nicht, was vorher im Web stand?** Zum Beispiel, weil ein anderer Rechner veröffentlicht hat. Dann gilt, was im Web eingetragen
   ist, und die Rückfrage vor dem Holen sagt es. Was im Web leer ist, löscht nichts: Punkte, Disqualifikation, Abbruch, Notizen und
   Positionen, die nur in deiner Datei stehen, bleiben. Der Bericht nennt sie. Hat ein Richter eine solche Angabe im Web entfernt,
   lösch sie selbst unter „Ergebnisse eintragen“. Eine Position löschst du nur im Web: Veröffentliche neu, lösch sie dort und hol
   noch einmal. Das gilt auch für Teile: Fehlt im Web nur der Grund eines Abbruchs oder einer Disqualifikation oder nur die Kammer
   zum selben Behältnis, bleibt deine Angabe. Steht hier eine Disqualifikation und im Web ein Abbruch oder umgekehrt, steht danach
   beides in der Datei; gewertet wird das als Disqualifikation.

   **Noch nicht geholt?** Hast du nach dem Veröffentlichen den Verein oder das Datum geändert, gehört der frühere Termin im Web
   vielleicht zu einer anderen Prüfung, zum Beispiel wenn die Datei als Vorlage dient. Stehen dort Eintragungen, die noch nicht in
   deiner Datei sind, zeigt das Programm sie und fragt: **„Auch daraus holen“**, wenn du z. B. nur den Vereinsnamen berichtigt hast,
   **„Ohne ihn weitermachen“**, wenn es eine andere Prüfung ist. Steht keiner der Teilnehmer dort in deiner Datei, holt es daraus
   nichts.

   **Welcher Wert gilt?** Steht in zwei Web-Terminen zum selben Start Verschiedenes, übernimmt das Programm nichts davon, und der
   Bericht nennt beide Werte mit dem Zeitpunkt der Veröffentlichung. Trag den richtigen Wert unter „Ergebnisse eintragen“ ein und
   hol die Ergebnisse noch einmal. Das Programm fragt dann, ob dein Wert gilt. Mit dem Haken ist die Sache erledigt. Ohne Haken
   bleibt alles offen, und das Programm löscht keinen der Termine. Die Position des Gegenstands lässt sich nur im Web ändern:
   Trag sie dort in den genannten Terminen gleich ein.

   **Nicht mehr im Web?** Steht ein Termin, den du aus dieser Datei veröffentlicht hast, nicht mehr im Web und hat ihn nicht dieses
   Programm gelöscht, sagt es dir das einmal beim Holen oder Veröffentlichen. Vielleicht hat ihn ein anderer Rechner mit einer Kopie
   der Datei ersetzt. Sieh dir dann auch die anderen Termine dieses Tages an. Hast du ihn auf diesem Rechner aus einer anderen Kopie
   der Datei ersetzt oder die Datei seither umbenannt oder verschoben, steht das dabei. Gibt es zwei Kopien, arbeite nur mit einer
   der beiden weiter. Bei der Web-Version auf diesem Rechner
   kann er auch in ihrem anderen Stand stehen, wenn es zwei gibt.

   **Haben beide geändert, gilt der Wert der Richter.** Das Programm merkt sich in der Termin-Datei, was es zuletzt im Web gesehen hat, und
   vergleicht jeden Wert einzeln (Punkte je Disziplin, Disqualifikation, Abbruch, Notiz, Position):

   | Seit dem letzten Holen oder Veröffentlichen geändert | Es gilt |
   |---|---|
   | nur im Web | der Wert aus dem Web |
   | nur in deiner Datei | dein Wert; der Bericht nennt ihn |
   | auf beiden Seiten verschieden | der Wert der Richter; der Bericht nennt ganz oben beide |
   | im Web gelöscht (Punkte) | das Programm fragt dich |

   Geht beim Holen ein Wert verloren, den du am PC geändert oder geleert hast, steht er in der Frage ganz oben, mit beiden Werten. Enter
   bricht dann ab; zum Übernehmen drückst du „Holen“. Dasselbe gilt, wenn das Programm nicht weiß, ob du ihn geändert hast. Soll dein Wert
   gelten, trag ihn nach dem Holen noch einmal ein. Dann bleibt er.

   Du kannst also nach dem Veröffentlichen am PC etwas berichtigen oder eine Disqualifikation eintragen, ohne dass das nächste
   Holen es zurücknimmt. Ausnahme: Hat eine ältere Programmversion oder ein Browser den Termin veröffentlicht, fehlt beim ersten
   Holen der Vergleich. Dann gilt, was im Web eingetragen ist (siehe „Weiß das Programm nicht, was vorher im Web stand?“). Fehlt der Vergleich nur bei einzelnen
   Teilnehmern, nennt sie deren Namen. Hast du eine ältere Kopie der
   Termin-Datei eingespielt, holt das Programm alles noch einmal, was in ihr fehlt. Dasselbe gilt für einzelne Ergebnisse, die du
   aus einer automatischen Kopie zurückgesetzt hast und die dort leer waren. Kam dabei ein Wert zurück, zählt er als deine Änderung.
3. Oben im Bericht steht, für wie viele Teilnehmer Ergebnisse übernommen wurden, und wie viele Starts fertig, zum Teil eingetragen
   und offen sind. Welche Felder noch fehlen, steht mit Namen in der Liste, danach die ganz offenen Starts (bei vielen die ersten acht). Gibt es etwas
   zu prüfen, steht darunter mit Warnzeichen zum Beispiel **„Bitte ansehen: 3 Stellen“**. Diese Stellen stehen in der Liste zuerst.
   Die Einzelheiten erscheinen nur, soweit sie vorkommen, in dieser Reihenfolge:
   - **im Web und hier geändert**, mit beiden Werten; es gilt der Wert der Richter;
   - **in mehreren Web-Terminen verschieden**, mit beiden Werten; übernommen ist keiner (siehe „Welcher Wert gilt?“);
   - **nicht übernommen**: Teilnehmer mit Name, Prüfung und den Werten aus dem Web, dazu der Grund. Trag sie von Hand nach.
   - Einträge für Starts, die in deiner Datei auf „keine Teilnahme“ stehen (übernommen, bitte prüfen);
   - **Disqualifikation nur bei einem Teil der Starts** (Prüfungen ab 01.01.2027): Ein Hund, wegen unsportlichen Verhaltens ein
     Hundeführer, ist nicht bei allen seinen Starts disqualifiziert, zum Beispiel weil ein Richter den Status mit „Nur Starts von …“
     gesetzt oder ein anderer ihn am PC geändert hat. Der Bericht nennt die Startnummern und den Grund. Er ändert nichts und
     erscheint bei jedem Holen, solange es so in der Datei steht. War das so gewollt, ist nichts zu tun;
   - Positionsangaben (Skizze), die nach einer Umstufung nicht mehr zur Leistungsklasse passen und verworfen wurden;
   - Disqualifikation, Abbruch, Notizen und Positionen, die **nur in deiner Datei** stehen, wenn das Programm nicht weiß, was
     vorher im Web stand; sie bleiben;
   - **ersetzte Werte** mit vorher und jetzt, z. B. „40/20 → 47/36“, danach die neu eingetragenen;
   - im Web gelöschte Punkte, die hier stehen bleiben, und Werte, die nur hier geändert sind;
   - Disziplinen, die im Web leer, in der Datei aber gefüllt sind (der Wert der Datei bleibt).

   Wird das Programm beendet, bevor du den Bericht gesehen hast, zeigt es ihn beim nächsten Öffnen der Termin-Datei, spätestens
   beim nächsten Holen oder Veröffentlichen.

   **Bericht noch einmal ansehen:** „Ergebnisse eintragen“ → **„Weitere Aktionen“** → **„Letzter Bericht vom Holen…“** (bei der
   Web-Version auf diesem Rechner auch in „Richter am Handy“ unter „Mehr“) zeigt den letzten Bericht, in dem etwas übernommen wurde, mit Datum und Uhrzeit. **„Bericht kopieren“** legt ihn in
   die Zwischenablage, zum Beispiel für eine E-Mail. Löschst du einen Teilnehmer, verschwindet auch, was über ihn darin steht.
   Der letzte Bericht steht samt den ersetzten Werten in der Termin-Datei und in ihren Sicherungen. Denk daran, wenn du die Datei weitergibst.

   Der Bericht nennt die Namen aus deiner Datei. Heißt der Start im Web anders, steht das dahinter: „(im Web: …)“. Wird eine Notiz
   ersetzt oder steht im Web eine andere als in deiner Datei, stehen beide vollständig da, bei langen Notizen dahinter die Stelle,
   die anders ist. Eine neue Notiz kürzt der Bericht.

   Übernommene **Notizen** stehen auf dem PDF-Bewertungsbogen und als Notiz-Symbol unter „Ergebnisse eintragen“; im Web gelöschte
   werden auch in der Datei entfernt, wenn das Programm weiß, was vorher im Web stand. **„Ergebnisse ansehen“** führt zu
   „Ergebnisse eintragen“.

   ![Bericht nach „Ergebnisse der Richter holen“](bilder/handbuch_web_bericht.png)

4. **Disqualifikation und Abbruch (mit Abbruchgrund) werden übernommen.** Nimmt ein Richter
   den Status im Web zurück, verschwindet er auch in der Datei, wenn das Programm weiß, was vorher im Web stand. Hast du ihn erst nach dem Veröffentlichen am PC
   gesetzt, bleibt er. Der Bericht nennt beides.

### Bisheriger Weg: Veröffentlichen und Zurückholen im Browser

Dieser Weg funktioniert weiterhin und ist die Alternative, wenn das Desktop-Programm den Server
nicht erreicht.

Als Administrator erreichst du über die Seitenleiste bzw. das Menü die Seiten **„Termine verwalten“** (Termine veröffentlichen,
zurückholen, löschen) und **„Benutzer“**. **„Termin wechseln“** wählt dagegen nur aus, mit welchem
veröffentlichten Termin du gerade arbeitest. Bist du schon angemeldet, führt die Startadresse direkt
zur Teilnehmerliste (bzw. zur Terminauswahl). Knöpfe, die etwas endgültig entfernen (**„Termin
löschen“**, **„Löschen“** bei den Benutzern), sind rot umrandet; Fehlermeldungen stehen in einem
roten Kasten mit Warnzeichen.

**Löschen** fragt immer erst nach. Beim Termin nennt die Seite Verein, Datum, die Zahl der Starts und wie viele davon
bewertet oder angefangen sind: **Ergebnisse, die noch nicht zurückgeholt sind, gehen endgültig verloren.** Erst **„Endgültig löschen“**
löscht, **„Abbrechen“** führt zurück; danach steht oben „Der Termin „…“ wurde gelöscht.“ Hat sich
inzwischen etwas geändert, zum Beispiel weil Ergebnisse dazugekommen sind, wird nichts gelöscht und die Seite fragt mit
den neuen Zahlen noch einmal. Der letzte Administrator lässt
sich nicht löschen, die Seite sagt dann warum. Steht bei einem Termin **„Nicht lesbar“**, sind seine Daten auf dem Server
beschädigt oder unvollständig: Er lässt sich nicht öffnen, nur löschen und danach aus der Termin-Datei neu veröffentlichen.

**Benutzer anlegen:** Unter „Benutzer“ je Richter ein Konto mit der Rolle
**„Nur Eintragen (Ergebnisse erfassen)“** anlegen (Passwort mindestens 8 Zeichen; das steht auch direkt am
Passwortfeld, ebenso bei der Ersteinrichtung). Danach bestätigt
die Seite oben „Benutzer „…“ wurde angelegt.“

**Vor der Prüfung – veröffentlichen:**

1. Alle Teilnehmer haben am besten eine **Startnummer** (der Abgleich läuft darüber). Ohne Nummer zählen Name, Hund und
   Prüfung, wenn sie eindeutig sind.
2. Unter „Termine verwalten“ bei **„Termin-Datei“** die `.sqlite`-Datei des Termins aus dem Termine-Ordner
   wählen und **„Veröffentlichen“** klicken. Der Browser merkt sich seinen eigenen letzten
   Ordner; den Termine-Ordner der Desktop-Version (`%USERPROFILE%\SHS-Pruefungsprogramm\Termine`)
   erreichst du, indem du diesen Pfad im Dateidialog in die Adressleiste einfügst. Er steht auch
   unter dem Feld bei **„Wo liegt die Datei?“**.

**Nach der Prüfung – Ergebnisse zurückholen:**

1. **Zuerst** im Desktop-Programm alle Ergebnisse speichern und das Programm schließen (oder
   einen anderen Termin öffnen). Die zurückgeholte Datei entspricht dem Stand beim Hochladen plus
   den Web-Ergebnissen – was du danach noch im Desktop-Programm änderst, ginge beim Ersetzen
   verloren.
2. Beim Termin dieselbe `.sqlite`-Datei wählen und **„Ergebnisse zurückholen“** klicken.
3. Der Bericht zeigt, wie viele Teilnehmer sich geändert haben und wie viele unverändert blieben
   (z. B. „9 Teilnehmer geändert, 3 unverändert.“), welche Werte ersetzt wurden und wer mit welchen Werten nicht
   übernommen werden konnte. Hat sich nichts geändert, steht dort gelb **„Keine Ergebnisse
   übernommen“**. Weichen Verein oder Datum der Datei vom Termin im Web ab, sagt der Bericht das auch: Dann war es
   wahrscheinlich die falsche Datei.
4. Die angebotene Datei **herunterladen** – der Link funktioniert nur einmal – und damit die
   ursprüngliche Termin-Datei im Termine-Ordner ersetzen. Achte auf den Dateinamen: Der Browser
   speichert sie meist im Download-Ordner, eventuell mit Zusatz wie „(1)“. Benenne sie dann so
   um wie die ursprüngliche Datei.

Regeln beim Zurückholen: Ergebnisse werden über die **Startnummer** zugeordnet; passen Name, Hund oder
Prüfung nicht zusammen, wird nichts übernommen. Fehlt die Nummer auf einer Seite, zählen Name, Hund und Prüfung, wenn sie
eindeutig sind. Hast du in der Datei nur einen Schreibfehler im Nachnamen oder beim Hund berichtigt, hol die Ergebnisse im
Programm („Ergebnisse der Richter holen…“): Dort fragt es nach, ob es derselbe Start ist. Haben beide denselben Wert
geändert, gilt der Wert der Richter, wie beim Holen im Programm, wenn die Datei schon einmal mit diesem Termin abgeglichen wurde, zum Beispiel weil das Programm ihn
veröffentlicht hat. Beim ersten Holen überschreiben Web-Werte die Werte in der Datei, auch **Disqualifikation und Abbruch (mit
Grund)**; im Web leere Disziplinen behalten den Wert aus der Datei. Im Web gelöschte Punkte löscht der Browser-Weg nie, der Bericht
nennt sie, und das Programm fragt beim nächsten Holen danach. Beim
Veröffentlichen wird ein bereits gesetzter Status ins Web mitgenommen.

## 13. Häufige Fragen und Probleme

**„Startnummer bereits vergeben“ beim Speichern eines Teilnehmers.**
Die Meldung nennt, wer die Nummer hat. Andere Nummer wählen, „Startnummer steht noch nicht fest“
ankreuzen oder unter der Liste „Startnummer tauschen…“ verwenden (eigener Knopf oder unter „Mehr“).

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
Wiederhergestellte Termine stehen in der Terminübersicht, die du beim Programmstart siehst. Ist ein Termin geöffnet: unten in der Seitenleiste **„Anderer Termin“** anklicken.

**Ein Termin lässt sich nicht öffnen – was nun?**
Das Programm prüft eine Termin-Datei vor dem Öffnen und nennt den Grund. Ist sie
**schreibgeschützt** (z. B. auf einem schreibgeschützten USB-Stick), kopiere sie an einen
beschreibbaren Ort (z. B. in den Termine-Ordner) und öffne sie dort. Ist sie **keine Termin-Datei**
oder **beschädigt** (auch: „unlesbare Zeichen“), stelle den Termin aus deiner letzten Datensicherung wieder her:
im Startbildschirm **„Sicherung wiederherstellen…“** und dann **„Überschreiben“** wählen. Nach einem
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
**„Version“** („Einstellungen“ → „Version, Lizenzen und Diagnose…“, Bereich „Für Fehlermeldungen“) legt Version, System und das Ende des Protokolls in die Zwischenablage – zum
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

„ERGEBNIS: alles OK“ heißt: Termine, Rangliste, PDFs, Einlesen von Meldungen,
Datensicherung, Oberfläche, Programmsymbol und Diagnose funktionieren. Bei einer Fehlermeldung die Datei bitte an die
Fehlermeldung anhängen (siehe unten).

### Tastenkürzel

| Wo | Taste | Wirkung |
|---|---|---|
| überall | **F1** (am Mac Cmd+?) | Hilfe zur geöffneten Ansicht |
| Hauptfenster | **Strg+N** | Teilnehmer hinzufügen (springt zur Ansicht „Teilnehmer“) |
| Hauptfenster | **Strg+F** (am Mac Cmd+F) | ins Suchfeld der Ansicht (Teilnehmer, Ergebnisse eintragen, Rangliste, Hilfe; im Startbildschirm die Terminsuche) |
| Hauptfenster | **Strg+1** bis **Strg+9** | zu einer der ersten neun Ansichten der Seitenleiste wechseln ([Kapitel 3](#das-hauptfenster)) |
| Hauptfenster | **Strg+Tab** / **Strg+Umschalt+Tab** | nächste / vorige Ansicht |
| Seitenleiste | **Pfeiltasten**, dann **Enter** oder **Leertaste** | Ansicht aussuchen und öffnen |
| Startbildschirm | **Enter** | markierten Termin öffnen; ist keiner markiert und das Suchfeld leer, „Neuen Termin anlegen…“ (in der Liste nichts) |
| Startbildschirm, Suchfeld | **Esc** | Suche leeren; ist sie leer, das Fenster schließen |
| Demoprüfung | **Enter** | „Weiter“ |
| Teilnehmer | **Strg+Z** | letzten Schritt rückgängig machen: Löschen, Vergeben, Tauschen oder Zurücksetzen der Startnummern |
| Zeitplan | **Strg+Z** | letzten Schritt am Zeitplan rückgängig machen |
| Zeitplan | **Esc** beim Ziehen eines Blocks | Ziehen abbrechen, nichts ändert sich |
| Hilfe | **Strg+F** (am Mac Cmd+F) | ins Suchfeld |
| Teilnehmer | **Entf** | markierte Teilnehmer löschen (nach Rückfrage) |
| Teilnehmer | **Strg-Klick**, **Umschalt-Klick**, **Strg+A** | mehrere bzw. alle sichtbaren Zeilen markieren |
| Teilnehmer | **Enter**, **F2** oder **Doppelklick** auf eine Zeile | „Bearbeiten…“ öffnen |
| Teilnehmer, im Suchfeld | **Enter** oder **Pfeil runter** / **Esc** | in die Liste springen / Suche leeren |
| Fenster „Teilnehmer erfassen“ und „Teilnehmer bearbeiten“ | **Strg+S** (am Mac Cmd+S) | speichern, wie der Knopf „Speichern“ |
| Fenster „Veranstaltungsdaten bearbeiten“ und „Neuen Termin anlegen“ | **Strg+S** (am Mac Cmd+S) | speichern, wie der Knopf „OK“ |
| Teilnehmer, Ergebnisse eintragen, Rangliste, Zeitplan | **Rechtsklick** auf eine Zeile | Menü mit den Aktionen der Knöpfe |
| Ergebnisse eintragen | Startnummer ins Suchfeld, **Enter** | erstes leeres Punktefeld dieses Starts öffnen, bei einem zu hohen Wert zuerst dieses |
| Ergebnisse eintragen, im leeren Suchfeld | **Enter** | erstes offenes Punktefeld der gezeigten Liste öffnen |
| Ergebnisse eintragen, im Suchfeld | **Esc** | Suche leeren |
| Ergebnisse eintragen | Zahl tippen, **Enter** | Wert übernehmen und ins nächste Punktefeld, nach dem letzten zurück ins Suchfeld |
| Ergebnisse eintragen | **F2** oder **Doppelklick**, **Esc** | Wert ändern, Eingabe verwerfen |
| Ergebnisse eintragen | **Tab** / **Umschalt+Tab** | nächste / vorige Eingabe |
| Ergebnisse eintragen | **Leertaste** oder **Enter** | Liste „Disqualifiziert“ bzw. „Abbruch“ aufklappen |
| Ergebnisse eintragen | **Entf** / **Rücktaste** | Zelle leeren bzw. Disqualifikation oder Abbruch zurücknehmen |
| Ergebnisse eintragen | **Strg+Z** | letzte Eingabe zurücknehmen, solange sie nicht gespeichert ist |
| Ergebnisse eintragen | **Strg+S** (am Mac Cmd+S) | alle Ergebnisse speichern |
| Rückfragen | **Enter** / **Esc** | vorgegebene Antwort (bei Datenänderungen „Nein“) / abbrechen |

### Einstellungen

**„Einstellungen“** steht unten in der Seitenleiste und oben im Startbildschirm. Dort stellst du **„Schriftgröße“**, **„Zeilen“** (Normal oder Kompakt) und **„Design“** ein, suchst nach Updates und findest Version, Lizenzen und Diagnose. Dazu gibt es unter **„Sicherheit und Dateien“** zwei Schalter. Alles wird pro Windows-Benutzer gespeichert und gilt beim nächsten Start weiter.

![Ansicht „Einstellungen“: Schriftgröße, Zeilen, Design, „Sicherheit und Dateien“ mit zwei Schaltern und „Programm“](bilder/handbuch_einstellungen.png)

| Schalter | Standard | Wirkung |
|---|---|---|
| **Vor dem Löschen von Teilnehmern eine Sicherung anlegen** | an | Vor jedem Löschen entsteht eine Kopie des Termins im Ordner „Auto-Sicherung“ (getrennt von den normalen Kopien, die letzten 5 je Termin; normales Starten und Beenden verdrängt sie nicht). Mit **„Aus Sicherung holen…“** unter „Teilnehmer“ → „Weitere Aktionen“ lassen sich gelöschte Teilnehmer daraus zurückholen, auch nach dem Beenden (Kapitel 4). |
| **Dateien ohne Nachfrage im Ablageort speichern** | an | PDFs und Dateien landen mit dem vorgeschlagenen Namen im Ablageort, ohne Frage nach dem Speicherort; eine vorhandene Datei wird nie überschrieben. Dieselbe Einstellung steht als Haken in der Ansicht „Ausdrucke“ (Kapitel 9). |

Unabhängig von den Schaltern fragt das Programm beim **Beenden** und beim **Terminwechsel** nach, wenn gerade Teilnehmer gelöscht wurden und „Löschen rückgängig“ das noch zurücknehmen könnte.

### Bedienung ohne Maus und mit Bildschirmleser

Das Programm lässt sich vollständig mit der Tastatur bedienen: **Tab** und **Umschalt+Tab** wechseln zwischen den Feldern und Knöpfen, **Leertaste** und **Enter** lösen Knöpfe aus, die Pfeiltasten bewegen sich in Tabellen und Listen. Die Aktionen der Rechtsklick-Menüs in den Listen gibt es auch als Knöpfe, und das Ziehen im Zeitplan ersetzen „Hoch“ und „Runter“. Dazu gibt es drei Schriftgrößen und das Design „Hoher Kontrast“ unter „Einstellungen“.

Felder, Filter, Tabellen und Knöpfe, die nur ein Symbol tragen, haben einen Namen, den ein Bildschirmleser vorliest (zum Beispiel „Filter nach Prüfung“ oder „Spalte nach links verschieben“). Ein automatischer Test prüft das bei jeder Änderung; ob die Ansage mit dem Bildschirmleser deines Rechners gut klingt, ist nicht geprüft. Rückmeldungen dazu bitte wie unten beschrieben melden.

### Fehler melden oder Wunsch äußern

Bitte über die [Issues auf GitHub](https://github.com/mbruver-source/SHS/issues/new/choose) mit
den Vorlagen **„Fehler melden“** bzw. **„Idee / Wunsch“**. Hilfreich sind die Diagnose
(„Einstellungen“ → „Version, Lizenzen und Diagnose…“ → **„Diagnose kopieren“**), die Schritte bis zum Fehler und ein Screenshot. **Bitte keine echten
Teilnehmerdaten** in Meldungen oder Screenshots.

## 14. Die erste Prüfung Schritt für Schritt

Dieses Kapitel begleitet dich einmal durch eine ganze Prüfung – vom ersten Start bis zur
Sicherung. Fett gedruckt ist immer genau das, was auf dem Bildschirm steht und was du
anklickst. Die **Seitenleiste** ist der dunkle Streifen links im Programmfenster
(„Teilnehmer“, „Meldungen einlesen“, „Zeitplan“ …) – ein Klick darauf zeigt die jeweilige Ansicht. Womit du
weitermachen kannst, zeigt jederzeit der **„Überblick“** ganz oben.

> **Tipp für den Anfang:** Schau dir zuerst die [Demoprüfung](#demoprüfung) an (Button
> **„Demoprüfung“**). Sie zeigt den ganzen Ablauf in wenigen Minuten. Danach probierst du
> alles einmal gefahrlos mit erfundenen Teilnehmern selbst aus, bevor es ernst wird (siehe
> [Ausprobieren mit Beispieldaten](#ausprobieren-mit-beispieldaten)). Den Probe-Termin
> löschst du danach einfach wieder.

### Schritt 1: Den Termin anlegen (einige Wochen vorher)

1. Programm starten. Du siehst den Startbildschirm mit der Liste deiner Termine (beim ersten
   Mal ist sie leer).
2. Auf **„Neuen Termin anlegen…“** klicken. (Hattet ihr schon einen Termin, übernimmt die Zeile
   **„Richter, Angebot, Gebühren aus:“** die Richter, angebotenen Prüfungen und Gebühren von dort; alles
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

Alles, was du jetzt noch nicht weißt, trägst du später unter **„Termindaten“** über
**„Veranstaltungsdaten bearbeiten…“** nach.

### Schritt 2: Das Anmeldeformular verschicken

1. In der Seitenleiste **„Ausdrucke“** anklicken.
2. In der Zeile **„Anmeldeformular“** auf **„Erstellen“** klicken. Ab Werk speichert das Programm die Datei ohne
   Nachfrage im Ablageort (Haken „Dateien ohne Nachfrage im Ablageort speichern“); hast du den
   Haken herausgenommen, fragt es nach dem Speicherort, dann **„Speichern“** wählen.
3. Es erscheint ein Fenster, wo die Datei liegt. Mit **„Ordner zeigen“** siehst du sie im
   Dateimanager (Explorer bzw. Finder) und kannst sie z. B. an eine E-Mail anhängen.
4. Die Teilnehmer füllen das Formular am Computer aus, speichern es und schicken es zurück.

### Schritt 3: Die Anmeldungen einlesen

Die zurückgeschickten Formulare speicherst du in einem Ordner, z. B. auf dem Desktop. Dann:

1. In der Seitenleiste **„Meldungen einlesen“** anklicken.
2. Auf **„Anmeldeformulare (PDF) importieren…“** klicken, die Dateien auswählen (mehrere auf
   einmal gehen mit gedrückter Strg-Taste) und **„Öffnen“** klicken.
3. Das Programm zeigt, was übernommen wurde und was nicht – mit Grund. Fehlt in einem Formular nur
   die Prüfung, wählst du sie mit **„Jetzt ergänzen…“** aus. Bei „nicht
   angeboten“ oder fehlenden Angaben am besten kurz beim Teilnehmer nachfragen.
4. Am Ende derselben Meldung klickst du auf **„Startnummern vergeben…“**. Hast du in Schritt 1 keine
   Startnummern-Bereiche eingetragen, führt das Programm dich dorthin und macht danach weiter. Nennt die Meldung
   doppelt gemeldete Hunde, wähle „Später“: erst das klären und die Startnummern danach unter „Teilnehmer“ über
   „Fehlende Startnummern vergeben…“ vergeben.

Kommt eine Anmeldung per Telefon, auf Papier oder als Foto, legst du den Teilnehmer von Hand
an: **„Teilnehmer“** → **„Teilnehmer hinzufügen…“** → Felder ausfüllen → **„Speichern“** (oder
**„Speichern und nächster“**, wenn gleich noch jemand folgt).
Eine Liste aus Excel speicherst du als CSV und liest sie über **„CSV-Datei einlesen…“** ein (siehe
[Kapitel 5](#teilnehmerliste-aus-einer-csv-datei-übernehmen)). Auch danach fragt das Programm, ob es
die Startnummern gleich vergeben soll. Wer schon in der Liste steht, wird beim erneuten
Einlesen nicht doppelt angelegt.

### Schritt 4: Startnummern und Zahlungen im Blick behalten

Unter **„Teilnehmer“** siehst du alle Gemeldeten.

- **Fehlt jemandem noch eine Startnummer,** steht das über der Liste: dort auf **„Fehlende Startnummern
  vergeben…“** klicken.
- **Ist die Prüfungsgebühr eingegangen,** den Teilnehmer anklicken und unten
  **„Als bezahlt markieren“** wählen. Mehrere auf einmal markierst du mit gedrückter Strg-Taste.
- **Etwas ändern:** Doppelklick auf den Teilnehmer, ändern, **„Speichern“**.
- **Startnummern tauschen:** beide Teilnehmer mit gedrückter Strg-Taste markieren und unten
  **„Startnummer tauschen…“** klicken (auf kleinen Bildschirmen unter **„Mehr“**).
- In der Spalte **„Anmerkungen“** steht, was noch fehlt. Orange heißt: bitte vor dem
  Prüfungstag erledigen (z. B. die Chipnummer). Graue Hinweise sind nur Erinnerungen.

### Schritt 5: Den Zeitplan machen (etwa eine Woche vorher)

1. In der Seitenleiste **„Zeitplan“** anklicken. Die Richter aus Schritt 1 stehen schon als Spalten da
   (sonst oben unter **„Mehr“** mit **„Richter hinzufügen“** anlegen).
2. Oben bei **„Zeitplan-Start (HH:MM)“** die Uhrzeit eintragen, z. B. 08:30, und
   **„Startzeit speichern“** klicken.
3. Auf **„Automatisch verteilen…“** klicken. Für die Mittagspause den Haken bei
   **„Mittagspause einplanen um“** setzen, Uhrzeit (z. B. 12:00) und Dauer eintragen. Der Haken
   **„genau um diese Uhrzeit beginnen“** ist schon gesetzt: So haben alle etwa gleichzeitig Pause. Dann
   **„Verteilen“**. Das Programm verteilt alle Teilnehmer auf die Richter und meldet z. B. „Alle
   4 Prüfungen mit 7 Teilnehmern sind eingeplant, und es gibt keine Überschneidungen.“
4. Ist eine Zeile **rot mit Warndreieck**, steht ein Team zur selben Zeit an zwei Stellen. Dann einen
   Block anklicken und unten mit **„Hoch“** / **„Runter“** verschieben.
5. Eine weitere Pause später: im Kopf einer Richter-Spalte **„Pause…“** wählen (fehlt der Knopf: **„Mehr“** → „Pause hinzufügen…“), die Dauer eintragen, den
   Haken bei **„Bei allen Richtern einfügen, um“** setzen, die Uhrzeit eintragen und **„OK“**
   klicken. Das Fenster zeigt vorher, wann jeder Richter Pause hat. Läuft dann noch eine Prüfung, beginnt die Pause
   danach, mit „genau um diese Uhrzeit beginnen“ schon zwischen zwei Teams; wer schon vorher fertig ist, bekommt keine und braucht auch keine. Ein erneutes „Automatisch verteilen…“ ersetzt den ganzen Plan; nur die Mittagspause
   aus dem Verteilen-Dialog ist dann wieder vorbelegt.
6. Mit **„Zeitplan (PDF)…“** speichern und den Richtern schicken. Der Plan ist eine Orientierung; am Prüfungstag musst
   du ihn nicht nachführen.

### Schritt 6: Kurz vor der Prüfung

1. Unter **„Teilnehmer“** prüfen, ob die Spalte „Anmerkungen“ noch Orangenes zeigt.
2. Unter **„Ausdrucke“** jeweils mit **„Erstellen“** ausdrucken:
   - **„Bewertungsbögen – alle Teilnehmer“** für die Richter,
   - **„Übersicht für Prüfungsleitung“** (wer hat bezahlt, Impfungen),
   - bei Bedarf **„Chipnummernliste“** (Chip ablesen, vergleichen, Kästchen „Geprüft“ abhaken).
3. Einmal eine Sicherung machen (siehe Schritt 9) – sicher ist sicher.

### Schritt 7: Am Prüfungstag

- **Jemand ist nicht gekommen:** **„Teilnehmer“** → den Teilnehmer anklicken →
  **„Keine Teilnahme“**. Bitte **nicht löschen** – so bleibt alles nachvollziehbar.
- **Ergebnisse eintragen:** In der Seitenleiste **„Ergebnisse eintragen“** anklicken. Startnummer ins Suchfeld tippen,
  **Enter**, dann je Disziplin die Punkte für **„Suche“** (0 bis 60) und **„Anzeige“** (0 bis 40), jeweils mit Enter
  weiter.
  Bei einer Disqualifikation in der Spalte **„Disqualifiziert“** den Eintrag bzw. Grund wählen.
- **Speichern:** Gelbe Zeilen sind noch nicht gespeichert. Klicke regelmäßig oben rechts auf den Knopf, der die
  Änderungen zählt (z. B. **„3 Änderungen speichern“**), oder drücke **Strg+S**.

### Schritt 8: Nach der Prüfung

1. **„Rangliste“**: Hier stehen Platz, Punkte und Wertnote je Prüfung.
2. **„Ausdrucke“**, Abschnitt **„Nach der Prüfung“**: **„Ergebnisliste“**, **„Etiketten“** (zum Aufkleben in
   die Leistungsurkunde) und **„Statistik“** erstellen und drucken.

### Schritt 9: Sichern

1. **„Datensicherung“** → **„Sicherung erstellen…“**.
2. Auf Wunsch **„Mit Passwort schützen“** ankreuzen und ein Passwort zweimal eingeben.
   Schreib es dir auf und bewahre es **nicht** zusammen mit dem USB-Stick auf – ein
   vergessenes Passwort kann niemand wiederherstellen. Ohne Passwort ist die Sicherung
   unverschlüsselt; für einen USB-Stick deshalb besser ein Passwort wählen.
3. Als Speicherort z. B. den USB-Stick wählen und **„Speichern“** klicken. Liegt die Sicherung
   zunächst auf diesem Rechner, kopiere sie danach auf einen USB-Stick oder einen anderen Rechner –
   darauf weist auch die Meldung am Ende hin.

Geschafft! Wenn unterwegs etwas nicht klappt, hilft [Kapitel 13](#13-häufige-fragen-und-probleme)
oder **„Hilfe“** unten in der Seitenleiste (bzw. **F1**).

## 15. Glossar: Wörter kurz erklärt

| Wort | Bedeutung |
|---|---|
| **Abbruch (Abbr.)** | Die Prüfung wurde abgebrochen, mit Grund laut PO (Ungehorsam, Verletzung des Hundes, Krankheit, Verletzung des Hundeführers, ab 01.01.2027 auch Fehlverhalten des Hundes/Hundeführers). Es zählen die bis dahin eingetragenen Punkte (Teilbewertung), aber kein Platz; das Team zählt bei „von x“ mit. |
| **Ablageort / Ordner „Ausdrucke“** | Der Ordner, in dem das Programm deine PDFs speichert (ab Werk ohne Nachfrage) bzw. vorschlägt: `Termine\Ausdrucke\<Termin>`. |
| **Anmerkungen** | Spalte in der Ansicht „Teilnehmer“, die zeigt, was bei einem Teilnehmer noch fehlt. |
| **Ansicht** | Eine Seite des Programms, die du links in der Seitenleiste auswählst („Teilnehmer“, „Zeitplan“ …). |
| **Behältnisstrecke, Flächensuche, Trümmerfeld** | Die drei Suchdisziplinen. |
| **Chip-Nr.** | Die Nummer des Mikrochips des Hundes, um ihn am Prüfungstag eindeutig zu erkennen. |
| **CSV-Datei** | Eine einfache Tabellendatei. Excel kann sie öffnen und speichern („Speichern unter“ → „CSV“). |
| **Disqualifiziert (Disq./DISQ)** | Das Team wurde von der Prüfung ausgeschlossen, wahlweise mit Grund (mangelhafte Sozialverträglichkeit, unsportliches Verhalten des Hundeführers). Kein Platz und keine Punkte, das Team zählt aber bei „von x“ mit. Ab 01.01.2027 gilt eine Disqualifikation für alle Starts des Hundes an diesem Tag, wegen unsportlichen Verhaltens für alle Starts des Hundeführers. |
| **DK (Dreikampf)** | Der Hund wird in allen drei Disziplinen geprüft. |
| **ED (Einzeldisziplin)** | Der Hund wird nur in einer Disziplin geprüft. |
| **Gegenstand / „gesucht in“** | Der Gegenstand, den der Hund suchen soll, und die Disziplin, in der er versteckt wird. |
| **HF** | Hundeführer. |
| **KI / Prompt** | KI ist ein Programm wie ChatGPT oder Claude. Der „Prompt“ ist der Text, den du dort hineinkopierst, damit die KI Formulare in eine Liste umwandelt. Nur nötig, wenn du diesen Weg nutzt. |
| **LK (Leistungsklasse)** | Die Schwierigkeitsstufe 1, 2 oder 3. |
| **Markieren** | Eine Zeile anklicken. Mehrere Zeilen: mit gedrückter Strg-Taste nacheinander anklicken. |
| **Meldestelle** | Wer die Anmeldungen entgegennimmt – steht auf dem Anmeldeformular. |
| **nB (nicht bestanden)** | Mindestens eine Disziplin hat weniger als 70 Punkte. |
| **OMA** | Online-Meldeannahme – die Internetseite, über die Teilnehmer sich auch melden können. Ihre Meldungsliste kann das Programm einlesen. |
| **PDF** | Eine Datei zum Ansehen und Drucken, die überall gleich aussieht. |
| **PO** | Prüfungsordnung: die Regeln, nach denen geprüft und gewertet wird. |
| **Prüfungsblock** | Im Zeitplan alle Teams einer Prüfung (z. B. „Trümmer LK 1“, beim Dreikampf je Disziplin wie „DK LK 1 – Flächensuche“) bei einem Richter. |
| **Seitenleiste** | Der dunkle Streifen links im Programmfenster. Er führt zu allen Ansichten. |
| **SH-R** | Spürhundesport-Richter. Das Feld „SH-R“ (darunter klein „(Richter)“) auf den Etiketten ist für seinen Stempel. |
| **Sicherungsdatei** | Eine ZIP-Datei (gepackte Datei mit der Endung `.zip`), in der alle Termine stecken – zum Aufbewahren, z. B. auf einem USB-Stick (dann am besten mit Passwort). |
| **Stechen** | Entscheidet bei Punktgleichheit auf Platz 1, wer gewinnt. Den Sieger trägst du in der „Rangliste“ ein. Entfällt für Prüfungen ab 01.01.2027; dann entscheidet bei gleicher Endpunktzahl die höhere Suchleistung. |
| **Starter / „1. von 2“** | „von 2“ zählt die Teams einer Leistungsklasse, deren Ergebnis schon vollständig eingetragen ist. |
| **Startnummern-Bereich** | Welche Startnummern zu welcher Prüfung gehören, z. B. 1 bis 20 für DK LK 1. |
| **Termin / Termin-Datei** | Eine Prüfung mit allen Teilnehmern und Ergebnissen. Jede Prüfung ist eine eigene Datei. |
| **Tooltip** | Ein kleiner Hilfetext, der erscheint, wenn du die Maus kurz über etwas hältst. |
| **Verschlüsselt / Passwort** | Eine Sicherung mit Passwort kann nur öffnen, wer das Passwort kennt. |
| **Web-Version** | Eine zusätzliche, freiwillige Möglichkeit, dass Richter Ergebnisse im Browser eintragen. Für eine normale Prüfung nicht nötig. |
| **Wertnote** | Das Prädikat nach Punkten: Vorzüglich, Sehr Gut, Gut, Befriedigend. |
