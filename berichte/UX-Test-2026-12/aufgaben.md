# UX- und Lasttest 12/2026 – zusammengeführte Funde zur Planung

Stand 16.12.2026, Arbeitsstand 7f68648. Quellen: [Bericht-Desktop-A.md](Bericht-Desktop-A.md) (mit Handbuch),
[Bericht-Desktop-B.md](Bericht-Desktop-B.md) (ohne Handbuch), [Bericht-Web.md](Bericht-Web.md),
[../Lasttest-2026-12/Bericht.md](../Lasttest-2026-12/Bericht.md). Doppelte Funde sind zusammengefasst.
Jeder Punkt wird einzeln mit Marco geplant (umsetzen / zurückstellen / verwerfen), erst danach umgesetzt.

Spalte „Vorschlag“ ist die Empfehlung der Hauptsitzung, keine Entscheidung.

## A – Neue PO, erheblich oder mittel (Desktop)

| Nr. | Fund | Quellen | Vorschlag |
|---|---|---|---|
| A1 | Rücknahme einer DQ: der **teilnehmende** zweite Start desselben Hundes bleibt am Desktop ohne Hinweis disqualifiziert (nachgeprüft: Desktop nennt nur zurückgezogene Starts, das Web alle). | D-A1, D-B2 | Desktop-Hinweis wie im Web für alle weiter disqualifizierten Starts. |
| A2 | Ummeldung über ein neues Anmeldeformular: Import legt Doppelmeldungen an, danach „Startnummern fehlen – jetzt vergeben?“ (Vorgabe „Ja“) nummeriert genau diese. Folge: Zeitplan-Überschneidungen (D-B6). | D-B1, D-B6 | Nach einem Import mit Ummelde-Hinweis die Startnummern-Frage mit Vorgabe „Nein“ bzw. erst nach Klärung; Knopf „Als Ummeldung übernehmen“ als größere Option. |
| A3 | Freitag: „Automatisch verteilen…“ plant ab 9:00 und meldet „keine Überschneidungen“; beim Anlegen des Termins kein Hinweis. | D-A2, D-B3 | Verteilen beginnt an einem Freitag (neue PO) frühestens 12:00 bzw. meldet den Verstoß im Ergebnis; Satz in der PO-Zeile des Termin-Dialogs. |
| A4 | Zweite Einzeldisziplin desselben Hundes: alles neu tippen (inkl. Chip); kein „Termin kopieren“. | D-A4, D-B8 | Knopf „Weitere Disziplin für diesen Hund“ (Kopie der Meldung); „Termin kopieren“ getrennt (A8). |
| A5 | Verbotene Kombination Dreikampf + Einzeldisziplin dreimal verschieden: von Hand ohne Rückfrage, CSV übernimmt mit Warnung, PDF lehnt ganz ab. | D-B4 | Einheitlich: Hinweis/Rückfrage von Hand, PDF wie CSV übernehmen mit Warnung. |
| A6 | „Fehlverhalten HF“ (DQ) und „Fehlverhalten“ (Abbruch) verwechselbar; Web: Auswahl passt nicht zum PO-Wortlaut. | D-A5, W6, W15 | Beschriftungen schärfen: „Abbruch: Fehlverhalten (Teilbewertung)“, „DQ: unsportliches Verhalten HF“. |
| A7 | Behältnis-Bedarf LK 3 schwer zu finden (nur über „Richter-Bedarf“), 12 oder 21?, Handbuch spricht von „zehn“. | D-A6 | Handbuch-Satz und Spaltenkopf klären; eigener Menüeintrag prüfen. |
| A8 | Neuer Termin übernimmt Richter und Angebot nicht. | D-A8, D-B8 | Option „Angebot und Richter aus Termin … übernehmen“ beim Anlegen. |
| A9 | Ummelde-Rückfrage nennt weder Frist noch Zuständigkeit. | D-A9, D-B11 | Text: „… weniger als 6 Tage vor der Prüfung (PO 6.1). Ob das noch geht, entscheidet die Prüfungsleitung.“ |
| A10 | „Hilfe → PO Stand“ sagt nicht, was sich ab 2027 ändert. | D-B5 | Kurze Liste der Änderungen im PO-Stand-Fenster mit Verweis aufs Handbuch. |
| A11 | Zweiter Start eines Hundes und Hundeführer mit zwei Hunden in der Teilnehmerliste nicht markiert. | D-A17a | Symbol/Tooltip in der Liste. |

**Entscheidungen Marco 16.12.2026 zu Block A** (alle umsetzen, Umsetzung erst nach Planung aller Blöcke):

- **A1:** Desktop nennt nach dem Speichern wie das Web alle Starts, die weiter disqualifiziert bleiben.
- **A2:** Hat der Import einen Ummelde-Hinweis gegeben, steht die Startnummern-Frage auf „Nein“, mit Satz „erst die Ummeldung klären“. Kein Knopf „Als Ummeldung übernehmen“.
- **A3:** Nur melden: „Automatisch verteilen…“ plant wie eingestellt, meldet an einem Freitag (neue PO) bei Beginn vor 12:00 aber den Verstoß im Ergebnis. Keine automatische Anhebung.
- **A4:** Knopf/Kontextmenü „Weitere Disziplin für diesen Hund“ (Meldung mit Personen- und Hundedaten vorbelegt), nur bei Prüfungen nach neuer PO.
- **A5:** Überall Hinweis statt Sperre: von Hand Rückfrage „laut PO nicht zulässig – trotzdem speichern?“, PDF-Formular wie CSV übernehmen mit Warnung.
- **A6:** Beschriftungen nach PO-Wortlaut, gleich in Desktop und Web: Abbruch „Fehlverhalten des Hundes/Hundeführers (Teilbewertung)“; DQ „Unsportliches Verhalten des Hundeführers“ und „Mangelhafte Sozialverträglichkeit“.
- **A7:** Nur Texte klären (Handbuch-Satz, Spaltenköpfe), kein eigener Menüeintrag.
- **A8:** Beim Anlegen eines Termins „Richter und Angebot übernehmen aus: [Termin]“ (ohne Teilnehmer und Ergebnisse).
- **A9:** Text „Ummeldung weniger als 6 Tage vor der Prüfung (PO 6.1). Ob sie noch angenommen wird, entscheidet die Prüfungsleitung. Trotzdem ändern?“
- **A10:** Kurze Liste der wichtigsten Änderungen im PO-Stand-Fenster mit Verweis aufs Handbuch.
- **A11:** Symbol mit Tooltip in der Teilnehmerliste (gleicher Hund startet mehrfach, Hundeführer führt zwei Hunde).

## B – Bedienung allgemein (Desktop)

| Nr. | Fund | Quellen | Vorschlag |
|---|---|---|---|
| B1 | Demo-Text und Handbuch Kap. 14 („fragt“, „Speichern wählen“) passen nicht zur Voreinstellung „ohne Nachfrage speichern“. | D-A3 | Texte angleichen. |
| B2 | Import-Meldungen ohne Namen; erste Zeile zählt Teilnehmer statt Formulare; Abgelehntes nur bis zum nächsten Import. | D-A7, D-B9 | Namen nennen, Zählzeile korrigieren; Rest bekannt (entschieden). |
| B3 | Löschrückfrage nennt nur den Namen und sagt „unwiderruflich“ (Hilfe sagt Papierkorb). | D-A14, D-B7 | Prüfung, Startnummer nennen; Wortlaut zum Papierkorb. |
| B4 | Disqualifizieren löscht vorhandene Punkte ohne Rückfrage; Übertrag der DQ leicht zu übersehen. | D-A15, D-A16 | Prüfen gegen PO (Punkte bei DQ) – erst besprechen. |
| B5 | Enter im Demo-Fenster startet „Neue PO vorführen“ statt „Weiter“. | D-B10 | Standardknopf „Weiter“. |
| B6 | Reiter Übersicht: „Anzahl benötigter Richter: 1“ und „mindestens 8 Teilnehmer“ verunsichern. | D-A10, D-B13 | Texte erklären. |
| B7 | Anmeldeformular: alter Name im Titel, unverständlicher Satz zu Gegenständen. | D-A11 | Texte prüfen. |
| B8 | Demo: Wahl der neuen PO kommt spät; PO-Zeile warnt bei vergangenem Datum nicht sichtbar. | D-A12, D-A13 | Wahl früher; PO-Zeile bei Vergangenheit rot. |
| B9 | „Teilnehmer“ zählt Meldungen; Ergebnisliste ohne Hundenamen; Zeitplan-Reihenfolge nicht nach Startnummer; Mittagspause-Rückkehr für einen Hund; Sicherung ohne Hinweis auf anderen Datenträger; Rückfrage „Beenden nach dem Löschen“ erschreckt; Kleinigkeiten. | D-A17–D-A22, D-B12, D-B14 | Einzeln kurz durchgehen. |
| B10 | Sicherung ohne Passwort legt Daten unverschlüsselt ab – Wunsch nach einem Satz. Als Textwunsch eingestuft (kein Sicherheitsfund). | D-A Protokolle | Satz ergänzen; Einstufung bestätigen. |
| B11 | Zwei Widersprüche zur Historie nachstellen: Pausen-Haken beim zweiten Verteilen leer (laut B5 vorbelegt); Vorgabe „Nein“ bei Verband/Meldestelle (laut K6 „Ja“). | D-A Bericht | Erst nachstellen, dann melden. |

**Entscheidungen Marco 16.12.2026 zu Block B** (alle wie vorgeschlagen, Umsetzung erst nach Planung aller Blöcke):

- **B1:** Demo-Text und Handbuch Kap. 14 beschreiben die Voreinstellung „ohne Nachfrage speichern“ und wo man sie umstellt.
- **B2:** Import-Meldungen nennen Hundeführer und Hund; erste Zeile „… Formulare gelesen, … Meldungen angelegt“. Abgelehntes nur bis zum nächsten Import bleibt (früher entschieden).
- **B3:** Löschrückfrage mit Startnummer, Name, Hund, Prüfung und „Rückgängig ist bis zum Beenden möglich“ statt „unwiderruflich“.
- **B4:** Rückfrage, wenn beim Disqualifizieren eingetragene Punkte verworfen würden; Übertrag der DQ auf weitere Starts als Meldung statt nur in der Statuszeile.
- **B5/B8 (Demo):** Wahl alte/neue PO am Anfang, Countdown erst danach; Enter = „Weiter“; Frieda bekommt einen DQ-Grund; Übersicht und ein Bewertungsbogen werden kurz gezeigt.
- **B6:** Texte im Reiter Übersicht: „Mindestens nötige Richter: … (bis 36 Einheiten je Richter)“; „Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: …“.
- **B7:** Anmeldeformular-Titel „Anmeldung zur Prüfung (VDH PO-SHS)“; Gegenstands-Satz mit Beispiel.
- **B8 (Termin-Dialog):** PO-Zeile bei vergangenem Datum rot mit „– das Datum liegt in der Vergangenheit“.
- **B9a:** Kopf zeigt Starts, Hunde und Hundeführer getrennt.
- **B9b:** Ergebnisliste (PDF) mit Spalte „Hund“.
- **B9c:** Handbuch-Satz zur Reihenfolge im Block („außer wenn ein Hund zwei Starts hat“); bessere Verteilung um die Mittagspause zurückgestellt (Wunsch in OFFEN.md).
- **B9d:** Abschlussmeldung der Sicherung mit Hinweis auf USB-Stick/anderen Rechner, Hilfe-Suche findet PC/Computer/Rechner; Rückfrage beim Beenden nennt die gelöschten Meldungen und verweist auf „Rückgängig“.
- **B9e:** Alle Kleinigkeiten beheben (Enter im Startbildschirm, abgeschnittene Texte, Widerspruch in der Hilfe zum Formular-Import, README-Knopf, „des Hundeführers“, Kennzeichnung der Teilbewertung, „beim Richter nachfragen“, Fachwörter erklären). Bewusst so bleiben: Knopftext „aus Excel/CSV“ (N8) und Strg+Z nur für Löschungen.
- **B10:** Textwunsch, kein Sicherheitsfund: Satz im Sicherungsdialog, dass eine Sicherung ohne Passwort unverschlüsselt ist.
- **B11:** In der Umsetzungsrunde nachstellen; bestätigt sich ein Widerspruch, auf den entschiedenen Stand bringen (Haken vorbelegt, Vorgabe „Ja“), sonst nur festhalten.

## W – Weboberfläche

| Nr. | Fund | Quellen | Vorschlag |
|---|---|---|---|
| W7 | Abbruch vor der Anzeige: kein Hinweis, dass 0 einzutragen ist (Desktop/Handbuch sagen es). | W7 | Hinweis wie Desktop. |
| W1/W2 | Zu große Werte nur per Browser-Sprechblase; Fehlermeldung ohne Start-Nr. | W1, W2 | Serverseitige Meldung mit Start-Nr. |
| W4 | Handy: feste Namensspalte verdeckt „Suche“. | W4 | CSS korrigieren. |
| W18/W19 | Suche findet keine Start-Nr.; kein Zählstand „x von 40 bewertet“. | W18, W19 | Beides ergänzen. |
| W8 | Dreikampf-Bogen ohne Weg zur nächsten Disziplin desselben Hundes. | W8 | Link ergänzen. |
| W-Rest | W5, W9, W11–W14, W16, W17, W21–W25 Kleinigkeiten; W3, W10, W20, W26 bekannt/kein Fund. | – | Kurz einzeln durchgehen. |

**Entscheidungen Marco 16.12.2026 zu Block W** (Umsetzung erst nach Planung aller Blöcke):

- **W7:** Fehlermeldung bei gewähltem Abbruch um „Keine Anzeige mehr? Dann 0 eintragen.“ ergänzen, Satz auch im Abbruch-Erklärtext des Bogens.
- **W1/W2:** Browserprüfung (`max`) in der Ergebnistabelle weglassen, das Programm prüft und markiert die Zeile; die obere Meldung nennt die Start-Nr. der Fehlerzeilen als Sprungmarke.
- **W3:** So lassen (alles oder nichts), mit W2 genügt es.
- **W4:** Am Handy zeigt die feste Spalte der Ergebnistabelle nur die Start-Nr., damit „Suche“ nicht verdeckt wird.
- **W6/W15:** über A6 (Beschriftungen nach PO-Wortlaut) und Spaltenkopf „Grund der DQ“.
- **W8:** Auf Dreikampf-Bögen Links zu den beiden anderen Disziplinen desselben Hundes; bei „Danach:“ bewertete Starts kennzeichnen.
- **W13:** Herkunft einer übertragenen DQ beim Anzeigen ermitteln („gleicher Hund auch disqualifiziert in Start-Nr. …“), kein neues Feld.
- **W18/W19:** Eine reine Zahl sucht die Start-Nr.; Kopfzeile „x von y bewertet, z offen“; Filter „nur offene“.
- **W20:** Status-Spalte der Liste zeigt die Summe bzw. „Abbruch: Teilbewertung n Punkte“, keine Plätze.
- **Kleinigkeiten, alle umsetzen:** W5 „Nichts gespeichert“ gelb statt grün; W9 „LK 1: keine Verleitungen“; W11 DQ-Rücknahme im Bogen in einem Schritt wie auf der Einzelseite; W12 „82 (wird nicht gewertet)“; W14 Start-Nr. in der Rücknahme-Meldung als Link; W16 Konfliktmeldung mit Benutzer und Zeit; W17 Gesamtpunkte und Status in die grüne Meldung; W21 „Gespeichert: Start-Nr. …“; W22 DQ-Abzeichen am Handy unter den Namen; W23 Bestätigung nach dem Abmelden; W24 „mindestens 8 Zeichen“ am Passwortfeld; W25 Hinweis „Es ist nur ein Termin veröffentlicht.“
- **Anrede im Web (W23):** überall „Sie“ (auch Anmeldeseite und Abmelde-Bestätigung: „Sie sind abgemeldet.“).
- **W10, W26:** bekannt bzw. kein Fund.

## L – Lasttest Desktop

| Nr. | Fund | Vorschlag |
|---|---|---|
| L1 | Import-Abschlussmeldung wächst quadratisch (+2,2 s bei 1000). | Vorhandene Meldungen einmal nach Chip/Hund indizieren. |
| L2 | Jede neue DQ durchsucht alle Meldungen (0,075 s je DQ bei 1000). | Indexierte Suche; gering. |
| L3 | Bei 1000 Meldungen: Neuaufbau 0,8 s, Sortieren 0,7 s (Ziel 0,5 s); Ansichtswechsel über C25 (Rückgang zwischen 19.10. und 1.0.62). | Ursache des Rückgangs suchen; sonst C25 aktualisieren. |
| L4 | `tools/lasttest_ergebniserfassung.py` bricht mit 1000 ab und schreibt in die echte Registry. | Werkzeug reparieren. |
| L5 | Mehr als 999 Meldungen nicht vollständig nummerierbar (bewusst), im Handbuch nicht genannt. | Handbuch-Satz. |
| L6 | Web-Sync-Export committet je Datensatz (4,9 s lokal bei 1000). | Ein Commit je Export; Server-Wirkung nicht gemessen. |

**Entscheidungen Marco 16.12.2026 zu Block L** (alle wie vorgeschlagen):

- **L1/L2:** Beide beschleunigen: vorhandene Meldungen einmal nach Chip/Hund nachschlagen (Import-Abschlussmeldung und DQ-Übertrag), Ergebnis unverändert, mit Tests.
- **L3:** Ursache des Rückgangs zwischen 19.10. (9496c24) und 1.0.62 per Bisektion mit dem Messwerkzeug eingrenzen und mit Vorschlag zurück; über die Ziele bei 1000 Meldungen erst danach entscheiden.
- **L4:** Messwerkzeug reparieren (Einstellungen nicht in die echte Registry, 1000 Meldungen möglich).
- **L5:** Handbuch-Satz zur Grenze von 999 Startnummern.
- **L6:** Web-Sync-Export mit einem Commit je Export.

**Nachfragen aus der Umsetzung, Entscheidungen Marco 16.12.2026:**

- **A6:** In Status- und Berichtstexten ohne Zusatz „(Teilbewertung)“ (keine doppelten Klammern); Kurzformen „Sozialverträglichkeit“ und „Unsportliches Verhalten“ in knappen Zellen sind in Ordnung.
- **B4:** Rückfrage ehrlich: „Die eingetragenen Punkte (…) werden bei einer Disqualifikation nicht gewertet. Nimmst du die Disqualifikation zurück, zählen sie wieder. Disqualifizieren?“
- **B11b:** Vorgabe „Nein“ bei Verband/Meldestelle bleibt (T7, 04.11.2026); kein Widerspruch.
- **B7:** Neuer Erklärungssatz „Ich akzeptiere die derzeit gültige Prüfungsordnung Spürhundsport des VDH.“ bestätigt; Überschrift „Wettkampfteilnehmer“ → „Hundeführer“. „SHS-R“ wird nicht zusätzlich erklärt (PO-Wortlaut).
- **A5 (PDF):** nur genau Dreikampf + eine Einzeldisziplin mit Warnung übernehmen, übrige Kombinationen bleiben abgelehnt.
- **B3:** „Die zuletzt gelöschten Meldungen lassen sich bis zum Beenden mit ‚Rückgängig‘ (Strg+Z) zurückholen.“
- **A4:** Bei Dreikampf-Zeilen Knopf gesperrt mit Tooltip; „Bewertungsbogen (PDF)…“ bleibt unten neben „Ablageort öffnen“.
- **B8:** PO-Zeile nur rot bei neuem oder geändertem vergangenem Datum.
- **W16:** Benutzername in der Konfliktmeldung nur für Admins (wie B6). **W13:** Herkunftshinweis nur nach neuer PO. **W19/W20, W8, W1:** so wie umgesetzt.
- **L3:** Vorschläge 1 (verborgene Reiter erst beim Anzeigen neu laden) und 2 (Kopfbalken ohne zweites Einlesen) umsetzen, danach messen und C25 mit den neuen Werten als akzeptiert festhalten. Bericht: `berichte/Lasttest-2026-12/L3-Ursache.md`.
- **Aus der Verifikation (16.12.2026):** B4 – getippte, noch ungespeicherte Punkte merkt sich die Zeile bei der DQ und setzt sie bei der Rücknahme wieder ein (damit der Rückfragetext immer stimmt). A2 – Startnummern-Frage steht bei allen Hunde-Hinweisen des Imports (Ummeldung, Dreikampf + Einzeldisziplin, zu oft gemeldet) auf „Nein“; Import aus anderem Termin bleibt ohne Prüfung. Handbuch-Sätze zur Reihenfolge im Block (auch Dreikampf und Hundeführer mit zwei Hunden) und zu läufigen Hündinnen bleiben. Richter-Bedarf-PDF: „Mindestens nötige Richter: N (bis 36 Einheiten je Richter)“ wie der Reiter. A7 und „des Hundeführers“ (B9e) werden nachgeholt.
- **Restpunkte:** Beim stillen Mitspeichern beim Beenden kein DQ-Fenster; Richter-Bedarf-PDF mit demselben Satz „Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts …“; leerer Vordruck der Ergebnisliste mit Spalte „Hund“.
