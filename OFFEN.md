# Offene, zurückgestellte und akzeptierte Punkte

Stand: 02.01.2027 (QS-Prüfung und Build-Vorbereitung, siehe `Fortschritt.md`), davor 29.12.2026 (Auswertung der neuen Oberfläche: C51 bis C54), davor 16.12.2026 (UX- und Lasttest der neuen PO: B25, C49, C50, C25 neu bewertet), davor 15.12.2026 (Abschnitt PO zur neuen Prüfungsordnung nachgezogen), davor 11.11.2026 (Dokumentation umgestellt), davor 05.11.2026 (UX-Test 2026-11 eingearbeitet). Die Datei fasst zusammen, was in
`Fortschritt.md` und `historie/` über viele Abschnitte verteilt steht. Bevor ein Punkt als neuer Befund
gemeldet oder neu geplant wird, hier nachsehen. Jede Entscheidung (B*, C*) hat ein eigenes
Dokument in `entscheidungen/` (Nummer in der ersten Spalte ist der Link); Schönheitsfehler und Randfälle
ohne Datenrisiko stehen gebündelt in `entscheidungen/K01-bekannte-kleinigkeiten.md`.

Die Fundstellen nennen Datei und Abschnittstitel (früher Zeilennummern der damals noch
einzigen `Fortschritt.md`; die Zuordnung der alten Zeilen zu Abschnitten ist nachträglich
gemacht, im Zweifel nach dem Titel suchen). Ältere Monate liegen in `historie/`.

**Pflege:** Wird ein Punkt erledigt, entschieden, zurückgestellt oder als Restrisiko
akzeptiert, hier eintragen bzw. streichen (mit Datum); bei B*/C* zusätzlich ein Dokument nach
`entscheidungen/VORLAGE.md` anlegen. Die Build-Checkliste (`shs-build`) und der Agent
`verifikation` prüfen das.

## A. Offen: wartet auf Prüfung am Gerät oder Rückmeldung

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| A1 | Rückmeldungen zur Mac-/Linux-Vorschau von echten Geräten, dazu die Lizenzabfrage beim Öffnen der .dmg ansehen (seit 01.11.2026) | 07.10.2026 | historie/2026-10.md „07.10.2026: 1.0.45 ausgeliefert“; historie/2026-10.md „19.10.2026: 1.0.51 ausgeliefert“; historie/2026-11.md „01.11.2026: CI-Probelauf der …“ |
| A2 | Update-Prüfung am echten Mac: klappt HTTPS (CA-Zertifikate im Bundle)? Der Selbsttest zeigt die Anzahl | 15.10.2026 | historie/2026-10.md „Briefing (14.10.2026): Automatische …“ |
| A6 | PDF-Ausdrucke auf Papier ansehen, vor allem Etiketten auf Klebepapier (Bildschirmprüfung am 01.11.2026 erledigt) | 15.10.2026 | historie/2026-10.md „Briefing (14.10.2026): Automatische …“; historie/2026-11.md „01.11.2026: Durchgang aller offenen …“ |
| A7 | Hinweisfenster „Termin liegt auf USB-Stick/Netzlaufwerk“ und automatische Kopie am echten Stick/Netzlaufwerk ansehen | 10.11.2026 | historie/2026-11.md „10.11.2026: Automatische Kopie des Termins …“ |
| A8 | ~~Design-Richtung „Schiefer und Signal“ umsetzen~~ **Erledigt mit 1.0.63 (21.11.2026):** Desktop, Web (samt „Speichern, nächster Start“), Website und Screenshots umgestellt; Wünsche der Persona Heinz erledigt oder entschieden (C43); Restpunkt Zeitplan bei „Sehr groß“ siehe C44 |
| A9 | Web-Version am echten Gerät ansehen: feste Kopfzeile der Ergebnistabelle in Safari/iOS (ungeprüft) und die Texte der Zertifikatswarnung aus `README_CONTAINER.md` live im Browser (Restpunkte UX-Test Web) | 21.11.2026 | berichte/UX-Test-2026-11-Web/aufgaben-umsetzung.md „Vor dem Build noch offen“ | 21.11.2026 | `berichte/Design-Richtung-2026-11.md`; historie/2026-11.md „21.11.2026: Design-Richtung …“ |

## PO. Neue Prüfungsordnung ab 01.01.2027

Eigene ToDo-Liste: `PO_01012027.md` (seit 01.11.2026). Dort stehen die Punkte (PO1: Stechen
entfällt ab 01.01.2027, ausgeliefert mit 1.0.55) mit Status und offenen Fachfragen sowie der
Regelkatalog „aktuelle PO (01.07.2022) ↔ Programm“ (R1–R24; R7 Abbruchgründe ausgeliefert mit
1.0.55). Seit 15.12.2026 liegt der Text der neuen PO vor (beschlossen 14.12.2026). Abgleich in
`PO_01012027.md`: neue Punkte PO1 (Gleichstand über die Suchpunkte), PO2 (bis zu zwei Einzeldisziplinen
je Hund), PO3 (DQ für alle Starts des Tages), PO4 (Abbruch immer mit Teilbewertung, neue Gründe) und PO5
(DQ-Gründe); alle Rückfragen geklärt und alle fünf am 15.12.2026 umgesetzt, ausgeliefert mit 1.0.66
(nächster Build). PO6 (Verleitungen auf dem Bogen nach neuer PO, Behältnis-Bedarf LK 3) ebenfalls am 15.12.2026
umgesetzt, alle Fragen geklärt (Marco 15.12.2026; im PDF-Bogen ist die Eigengeruch-Anleitung der Behältnisstrecke
aus Platzgründen gekürzt, der Online-Bogen zeigt den vollständigen Wortlaut, siehe `PO_01012027.md`). Marco 28.11.2026 entschieden: R10
als Rückfrage, R14 und R18 als Hinweis, R16 nur als Handbuch-Hinweis (alle ausgeliefert mit 1.0.64);
für Prüfungen ab 01.01.2027 entfallen R19 und R24 (neue PO); Marco 15.12.2026: R8, R15 und R23 bleiben bewusst
nicht abgebildet, R20 (Suchzeiten) und R22 (Abgabe des Gegenstands) als Handbuch-Hinweis – damit ist im Katalog
nichts mehr offen. Restpunkte der neuen PO (Marco 15./16.12.2026, ausgeliefert mit 1.0.66): Hinweis bei
Freitagsprüfung vor 12:00 Uhr, Rückfrage bei Ummeldung in eine andere LK weniger als 6 Tage vorher, derselbe Hund
vorrangig über die Chipnummer (ab 8 Ziffern), Anmeldeformular und Import mit zwei Einzeldisziplinen je Hund (LK 1
mit zwei Gegenstandsfeldern), Teilpunkte auf dem Dreikampf-Bogen, Hinweis auf jeden geteilten Platz. R14 (höchstens 2 Hunde je Hundeführer, jeder Hund nur in einer
Prüfung) ist am 28.11.2026 so geklärt und umgesetzt und gilt so nur für Prüfungen bis 31.12.2026; ab 01.01.2027
erlaubt PO2 je Hund einen Dreikampf oder bis zu zwei verschiedene Einzeldisziplinen.

## B. Bewusst zurückgestellt (Marcos Entscheidung)

| Nr. | Punkt | Entscheidung | Fundstelle |
|---|---|---|---|
| [B3](entscheidungen/B03-excel-verdacht-kann-bei-nummern-wie-1e5-faelschl.md) | Excel-Verdacht kann bei Nummern wie „1E5“ fälschlich anschlagen (Altexporte und Telefon-Grenze erledigt 19.10.2026, V4) | 14.10., weiter 18.10.2026 | historie/2026-10.md „Briefing (14.10.2026): Automatische …“; historie/2026-10.md „18.10.2026: Offene Punkte gesichtet, …“; historie/2026-10.md „19.10.2026: V4 CSV-Altexporte und …“ |
| [B7](entscheidungen/B07-sicherheitspruefung-s-5.md) | Sicherheitsprüfung S-5 (gering): Web-App nutzt das DB-Eigentümerkonto; Nutzen gering bei hohem Umbau | 03.10.2026 | historie/2026-10.md „03.10.2026: Sicherheits-Codeprüfung …“ |
| [B8](entscheidungen/B08-signpath-foundation.md) | SignPath Foundation (Code-Signatur): erst wieder, wenn das Programm weiter verbreitet ist | 05.10.2026 | historie/2026-10.md „05.10.2026: Offene Altpunkte geklärt …“ |
| [B9](entscheidungen/B09-englische-sprachumschaltung.md) | Englische Sprachumschaltung: nur geschätzt (Desktop 5–6, alles 9–11 Fenster), Weg beschrieben | 15.10.2026 | historie/2026-10.md „Idee: Englische Sprachumschaltung …“ |
| [B10](entscheidungen/B10-weitere-testarten.md) | Weitere Testarten (erledigt: Windows in der CI 19.10.2026, V2; Abdeckung und bandit 01.11.2026); offen Desktop: Generalprobe, Barrierefreiheit mit echtem Bildschirmleser (Namen und Tab-Erreichbarkeit seit 11.11.2026 automatisch geprüft); offen Web (B16): gleichzeitige Eingaben, ZAP/XSS | 03.10.2026 | historie/2026-10.md „03.10.2026: Ergänzende Testarten T1–T3 …“; historie/2026-11.md „01.11.2026: Durchgang aller offenen …“ |
| [B11](entscheidungen/B11-altdaten-tests-erweitern.md) | Altdaten-Tests erweitern (Web-Sync, CSV-Export, Anmeldeformular mit Altdaten) | 03.10.2026 | historie/2026-10.md „03.10.2026: Ergänzende Testarten T1–T3 …“ |
| [B12](entscheidungen/B12-app-py-nicht-weiter-aufteilen-ueberholt-am-11-11.md) | ~~`app.py` nicht weiter aufteilen~~ **Überholt am 11.11.2026 (Marco):** Teilnehmer-, Formular-Import- und Ergebnis-Reiter liegen jetzt in `desktop_teilnehmer.py`, `desktop_formular.py`, `desktop_ergebnis.py`; `app.py` hat nur noch Hauptfenster, StartDialog und `main`. Weitere Zerlegung der großen Klassen (`ErgebnisTab`, `TeilnehmerTab`, `DemoTour`) und von `db.py` ist der nächste Schritt (Entscheidung steht aus) | 18.10.2026 | historie/2026-11.md (11.11.2026, Code-Struktur) |
| [B16](entscheidungen/B16-web-komponenten-insgesamt-zurueckgestellt.md) | ~~Web-Komponenten insgesamt zurückgestellt (Web wird selten genutzt, Marco 11.11.2026), darunter die optimistische Sperre je Ergebniszeile gegen stilles Überschreiben bei gleichzeitigem Speichern (siehe C7). Vor dem nächsten Einsatz der Web-Version wieder aufnehmen~~ **Überholt 18./19.11.2026 (Marco, Web-Ausbau):** Web wieder aufgenommen, Konfliktprüfung je Einheit (C7); offen bleiben die Web-Testarten aus B10 | 11.11.2026 | historie/2026-11.md (11.11.2026, Code-Struktur); historie/2026-11.md „18.11.2026: Desktop-Web-Sync per HTTPS …“ und „UX-Test Web U1“ bis „U13“ |
| [B13](entscheidungen/B13-python-version-anheben.md) | ~~Python-Version anheben (heute 3.11 in CI, Installer, Paketen, Container; Wiedervorlage Juni 2027)~~ **Erledigt 05.12.2026 (Marco: vorgezogen):** CI, Installer, Mac-/Linux-Pakete und Container auf Python 3.14 umgestellt, ausgeliefert mit 1.0.65 | 19.10.2026 | historie/2026-10.md „19.10.2026: Python-Version bleibt …“; historie/2026-12.md „05.12.2026: Umstellung auf Python 3.14 …“ |
| [B14](entscheidungen/B14-marke-langsam-in-conftest-py-ist-an-keinem-test.md) | ~~Marke `langsam` in `conftest.py` ist an keinem Test angebracht~~ **Erledigt 11.11.2026:** an zwei Tests angebracht (nur diese brauchen über 10 s) | 10.11.2026 | historie/2026-11.md „10.11.2026: Automatische Kopie des Termins …“ |
| [B15](entscheidungen/B15-auto-sicherung.md) | ~~Auto-Sicherung: Das Dateimuster `{name}_JJJJ-MM-TT_HHMMSS.sqlite` kann bei einem Terminnamen, der selbst so endet, Kopien eines anderen Termins mitzählen und löschen (sehr unwahrscheinlich)~~ **Erledigt 02.01.2027:** tritt so nicht auf; der verwandte Fall ähnlicher Namen („A“ und „A-“) ist behoben | 10.11.2026 | historie/2026-11.md „10.11.2026: Automatische Kopie des Termins …“ |
| [B17](entscheidungen/B17-stechen-im-web.md) | ~~Stechen im Web (Auswahl des Siegers bei Gleichstand um Platz 1)~~ **Verworfen 05.12.2026 (Marco):** wird nicht umgesetzt; das Stechen bleibt im Reiter „Auswertung“ des Desktops und entfällt ab 01.01.2027 mit der neuen Prüfungsordnung | 18.11.2026 | historie/2026-11.md „18.11.2026: Web-Ergebnistabelle und …“ |
| [B18](entscheidungen/B18-disqualifikation-abbruch-auf-der-einzelseite.md) | ~~Disqualifikation und Abbruch lassen sich nur in der Web-Ergebnistabelle erfassen, nicht auf der Einzelseite `/teilnehmer/<id>`~~ **Überholt 19.11.2026 (Marco, UX-Test Web D1):** auch auf der Einzelseite | 18.11.2026 | historie/2026-11.md „18.11.2026: Web-Ergebnistabelle und …“ |
| [B19](entscheidungen/B19-konfliktpruefung-der-web-tabelle-ohne-zeilensperre.md) | Konfliktprüfung der Web-Ergebnistabelle liest den Stand vor dem Schreiben ohne Zeilensperre (kleines Zeitfenster, wie auf der Einzelseite); seit 23.12.2026 mit Sperre beim Sammelspeichern und auf der DQ-Bestätigungsseite | 18.11.2026 | historie/2026-11.md „18.11.2026: Web-Ergebnistabelle und …“ |
| [B20](entscheidungen/B20-notizen-zum-online-bewertungsbogen-nur-im-web-und-in-der-datei.md) | ~~Notizen zum Online-Bewertungsbogen werden gespeichert und zurückgeholt und erscheinen (seit 18.11.2026) auf dem PDF-Bogen, aber noch nicht in der Desktop-Oberfläche (seit 20.11.2026 nennt der Rückhol-Bericht ihre Zahl); „Ergebnisse aus Kopie“ holt sie nicht einzeln zurück~~ **Erledigt 05.12.2026, ausgeliefert mit 1.0.65:** Notiz-Symbol mit Tooltip in der Ergebniserfassung, Bearbeiten per Doppelklick auf das Symbol oder Kontextmenü; Notiz und Skizze je Disziplin auch einzeln aus der automatischen Kopie wiederherstellbar | 18.11.2026 | historie/2026-11.md „18.11.2026: Online-Bewertungsbogen im Web …“ |
| [B21](entscheidungen/B21-skizzen-und-verleitungshinweis-fehlen-im-online-bogen.md) | ~~Online-Bewertungsbogen ohne Skizzen (Position Gegenstand, Kammer-Nr.) und ohne Verleitungs-Hinweis des Papierbogens~~ **Erledigt 05.12.2026, ausgeliefert mit 1.0.65:** 3×3-Raster (Trümmerfeld, Fläche) bzw. Behältnis- und Kammer-Nr. als Formularfelder, Verleitungs-Hinweis, neue Spalten, Übernahme beim Zurückholen, Anzeige in der PDF-Skizze | 18.11.2026 | historie/2026-11.md „18.11.2026: Online-Bewertungsbogen im Web …“ |
| [B22](entscheidungen/B22-sammel-pdf-der-boegen-ohne-obergrenze-und-ohne-hintergrundlauf.md) | Sammel-PDF „Benutzte Bögen als PDF“: läuft synchron im Server-Thread ohne Obergrenze (ca. 0,11 s je Dreikampf-Teilnehmer, 100 Teilnehmer ca. 11 s) | 18.11.2026 | historie/2026-11.md „18.11.2026: Online-Bewertungsbogen im Web …“ |
| [B23](entscheidungen/B23-web-regeln-nicht-in-eigenes-modul-ausgelagert.md) | Regel-Funktionen der Web-Version (Status, Konflikte, Listen-Status, Zeitangaben) bleiben in `app_web.py`, kein eigenes Modul `web_regeln.py`. **Überholt 02.01.2027:** `app_web.py` ist aufgeteilt, die Regeln stehen in `app_web_regeln.py` | 20.11.2026 | historie/2026-11.md „20.11.2026: Rückfragen aus dem UX-Test Web geklärt (Marco)“ |
| [B24](entscheidungen/B24-web-css-restpunkte-der-wartbarkeitspruefung.md) | Web-CSS-Restpunkte der Wartbarkeitsprüfung (UX-Test Web): `textarea`/`select` nicht in der gemeinsamen Eingabefeld-Regel, Inline-Styles in `admin_benutzer.html`/`admin_termine.html`, CSS-Tests teils über Teilzeichenketten | 21.11.2026 | historie/2026-11.md „Version 1.0.63“ |
| [B25](entscheidungen/B25-verteilung-um-die-mittagspause.md) | Verteilen legt Reste nach der Mittagspause nicht auf Richter, die vorher frei sind (UX-Test 12/2026, D-A20) | 16.12.2026 | historie/2026-12.md „16.12.2026: UX- und Lasttest der neuen PO (Marco)“ |

## C. Akzeptierte Restrisiken und abgelehnte Punkte: nicht erneut melden

**Web-Version**

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| [C1](entscheidungen/C01-kein-upload-groessenlimit-beim-web-login.md) | Kein Upload-Größenlimit beim Web-Login | 20.09.2026 | historie/2026-09.md „Erledigt“; CLAUDE.md |
| [C2](entscheidungen/C02-kein-brute-force-schutz-beim-web-login.md) | Kein Brute-Force-Schutz beim Web-Login | 20.09.2026 | historie/2026-09.md „Erledigt“; CLAUDE.md |
| [C3](entscheidungen/C03-keine-absolute-hoechstdauer-der-web-session.md) | Keine absolute Höchstdauer der Web-Session (gleitende 12 h reichen) | 22.09.2026 | historie/2026-09.md „Codeprüfung (22.09.), gesamter …“ |
| [C4](entscheidungen/C04-http-ohne-https-nur-im-lokalen-vereinsnetz.md) | HTTP ohne HTTPS, nur im lokalen Vereinsnetz. **Teilweise überholt 18.11.2026:** Der Container liefert die Web-Version jetzt über einen HTTPS-Proxy (Caddy, selbstsigniertes Zertifikat), und die Schnittstelle des Desktops verlangt HTTPS mit Fingerabdruck-Prüfung | 03.10.2026 | historie/2026-10.md „03.10.2026: Sicherheits-Codeprüfung …“ |
| [C5](entscheidungen/C05-disqualifiziert-abbruch-nur-am-desktop-nicht-im.md) | ~~Disqualifiziert/Abbruch nur am Desktop, nicht im Web und nicht beim Zurückholen~~ **Überholt 18.11.2026 (Marco):** Die Web-Ergebnistabelle erfasst Disqualifikation und Abbruch, „Ergebnisse aus Web holen“ übernimmt sie (seit 19.11.2026 auch die Einzelseite); Rest siehe B17 | 21.09.2026 | historie/2026-09.md „Codeprüfung (21.09.), Fortsetzung: 10 …“ |
| [C6](entscheidungen/C06-keine-eigene-postgresql-sicherung.md) | Keine eigene PostgreSQL-Sicherung; maßgeblich sind Termin-Datei und ZIP-Sicherung | 05.10.2026 | historie/2026-10.md „05.10.2026: Offene Altpunkte geklärt …“ |
| [C7](entscheidungen/C07-gleichzeitiges-speichern.md) | Gleichzeitiges Speichern: zuletzt gespeichert gewinnt still, Konflikte je Disziplin statt je Feld. **Ergänzt 18.11.2026:** Die Web-Ergebnistabelle erkennt Konflikte je Einheit (Punkte einer Disziplin, Disqualifiziert, Abbruch) und überschreibt nichts; das kleine Zeitfenster zwischen Lesen und Schreiben bleibt (keine Zeilensperre, siehe B19). **Ergänzt 24.12.2026 (Marco):** Auch die Einzelseite im Web meldet fremde Änderungen je Disziplin und beim Status als Konflikt, statt sie zu überschreiben; akzeptiert bleiben zwei Programme an derselben Datei. **Ergänzt 25.12.2026 (Marco):** Auch auf Bogen und Tabelle bleibt die eigene Eingabe nach einem Konflikt stehen; in der Tabelle ersetzt sie den anderen Stand nur mit dem Haken „Meinen Wert übernehmen“ | 18.10.2026 | historie/2026-10.md „18.10.2026: Offene Punkte gesichtet, …“ |
| [C36](entscheidungen/C36-lizenzen-prueft-die-sitzung-nicht-gegen-die-date.md) | `/lizenzen` prüft die Sitzung nicht gegen die Datenbank: bei veralteter Sitzung erscheint dort noch die Navigation (die Links dahinter prüfen wieder) | 01.11.2026 | historie/2026-11.md „01.11.2026: Lizenzen im Versionsfenster …“; historie/2026-11.md „01.11.2026: Durchgang aller offenen …“ |

**Bewertung, Stechen, PDFs**

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| [C8](entscheidungen/C08-noten-u-m-der-neuen-vorlagen-nicht-uebernommen.md) | Noten U/M der neuen Vorlagen nicht übernommen; Anzeige-Band V bleibt „40–39 / 38–36“ | 24.09.2026 | historie/2026-09.md „24.09.2026: Bewertungsbögen an neue …“ |
| [C9](entscheidungen/C09-anmeldeformular-p1p3.md) | Anmeldeformular P1–P3 (Laufzeit bei sehr langen Wörtern, `/AS` ohne Typprüfung, schwacher Test) | 28.09.2026 | historie/2026-09.md „28.09.2026: Ausfüllbares …“ |
| [C10](entscheidungen/C10-stechen-bei-nachtraeglich-gewachsener-gruppe.md) | Stechen bei nachträglich gewachsener Gruppe: fachlich ausgeschlossen | 14.10.2026 | historie/2026-10.md „Briefing (14.10.2026): Automatische …“ |
| [C11](entscheidungen/C11-nach-korrektur-wieder-derselbe-gleichstand.md) | Nach Korrektur wieder derselbe Gleichstand: der frühere Stechen-Sieger gilt | 03.10.2026 | historie/2026-10.md „03.10.2026: Ergänzende Testarten T1–T3 …“ |
| [C12](entscheidungen/K01-bekannte-kleinigkeiten.md) | Screenshots `handbuch_anmeldeformular`, `bewertungsbogen` mit alter PDF-Schrift | 15.10.2026 | historie/2026-10.md „Version 1.0.48 (15.10.2026, Build auf …“ |
| [C13](entscheidungen/K01-bekannte-kleinigkeiten.md) | ~~Richter-Bedarf-PDF ragt ca. 2 mm in den Rand~~ **Behoben 23.12.2026:** alle Tabellen höchstens 174 mm breit, ausgeliefert mit 1.0.67 | 25.09.2026 | historie/2026-09.md „25.09.2026: Behältnis-Bedarf im Reiter …“ |

**Desktop-Bedienung**

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| [C14](entscheidungen/C14-grenzliste-der-desktop-pruefung.md) | Grenzliste der Desktop-Prüfung: Duplikatsperre im Fehlerfenster, „Nein/Verwerfen“ verwirft beim Terminwechsel, Demo umgeht modale Rückfragen, Hilfe-URLs nur als Text | 14.10.2026 | berichte/Desktop-Pruefung-2026-10/aufgaben.md:377 |
| [C15](entscheidungen/C15-schreibprobe-beim-oeffnen-aendert-den-zeitstempe.md) | Schreibprobe beim Öffnen ändert den Zeitstempel der Datei | 14.10.2026 | historie/2026-10.md „Briefing (14.10.2026): Automatische …“ |
| [C16](entscheidungen/K01-bekannte-kleinigkeiten.md) | Demo-Countdown „(3)“ steht nach einer Meldung kurz weiter | 05.10.2026 | historie/2026-10.md „Version 1.0.43 (05.10.2026, Build auf …“ |
| [C17](entscheidungen/K01-bekannte-kleinigkeiten.md) | Zeitplan lädt beim Designwechsel neu (nicht übernommene Startzeit, Scrollposition gehen verloren) | 23.09.2026 | historie/2026-09.md „23.09.2026: Hintergrund-Designs für die …“ |
| [C18](entscheidungen/K01-bekannte-kleinigkeiten.md) | Ordner `Ausdrucke\<Termin>` bleibt beim Löschen eines Termins | 03.10.2026 | historie/2026-10.md „Rubrik ux_test_2026_10 – Aufgabenliste …“ |
| [C19](entscheidungen/K01-bekannte-kleinigkeiten.md) | Startnummern-Kleinpunkte V4, V5, B, Anzeige der Standardgröße | 09.10.2026 | historie/2026-10.md „09.10.2026: Startnummern zurücksetzen …“; historie/2026-10.md „Version 1.0.46 (09.10.2026, Build auf …“ |
| [C20](entscheidungen/K01-bekannte-kleinigkeiten.md) | Dialoggrößen als feste Zahlen | 21.09.2026 | historie/2026-09.md „Codeprüfung (21.09.): 3 …“ |
| [C21](entscheidungen/C21-qt-sprachdatei.md) | Qt-Sprachdatei: eingebauter Ersatz übersetzt die Standardknöpfe | 03.10.2026 | historie/2026-10.md „Version 1.0.40 (03.10.2026, Build auf …“ |
| [C22](entscheidungen/K01-bekannte-kleinigkeiten.md) | Handbuch Kap. 13 nennt den Abmelden-Knopf „Link oben rechts“ | 03.10.2026 | historie/2026-10.md „Version 1.0.41 (03.10.2026, Build auf …“ |
| [C23](entscheidungen/K01-bekannte-kleinigkeiten.md) | „Alle speichern“ ab 201 Teilnehmern ganz oder gar nicht, ohne eigenen Handbuchsatz | 16.10.2026 | historie/2026-10.md „Lasttest mit 200 / 500 / 1000 …“ |
| [C24](entscheidungen/K01-bekannte-kleinigkeiten.md) | Ergebniserfassung: Gelb erst nach dem Übernehmen (der rote Rahmen kommt seit UX-Test 2026-11 T4, 04.11.2026, schon beim Tippen); Demo markiert das Zellenrechteck | 18.10.2026 | historie/2026-10.md „19.10.2026: O8 Ergebniserfassung, …“ |
| [C25](entscheidungen/K01-bekannte-kleinigkeiten.md) | Ansichtswechsel bei 1000 Teilnehmern 0,42 s (Ziel war < 0,3 s); neu bewertet 16.12.2026: nach L3 0,78 s bei 1000, 0,50 s bei 500 Meldungen (unter Last), akzeptiert | 19.10.2026, 16.12.2026 | historie/2026-10.md „19.10.2026: Rückfragen 3–8 der offenen …“; historie/2026-12.md „16.12.2026: UX- und Lasttest der neuen PO (Marco)“ |
| [C35](entscheidungen/C35-closeevent-nach-abgebrochenem-abmelden-ohne-inte.md) | `closeEvent` nach abgebrochenem Abmelden ohne Interaktion (X11) speichert neue Eingaben weiter mit Meldungen | 19.10.2026 | historie/2026-10.md „19.10.2026: V8 Abschluss der …“; (V8), berichte/Verbesserungen-2026-10/aufgaben.md |

**Datensicherung**

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| [C27](entscheidungen/C27-wiederherstellen-mit-journal-in-zwei-schritten.md) | Wiederherstellen mit Journal in zwei Schritten: Absturz genau dazwischen lässt den alten Stand als versteckte `.alt`-Datei liegen | 19.10.2026 | historie/2026-10.md „19.10.2026: Rückfragen 3–8 der offenen …“ |
| [C28](entscheidungen/C28-grenzfall-bei-praeparierten-sicherungen.md) | Grenzfall bei präparierten Sicherungen (allgemein); Strg+C während des Ersetzens ohne Teil-Meldung | 07.10.2026 | historie/2026-10.md „07.10.2026: QS-Prüfung …“ |
| [C29](entscheidungen/C29-import-dialog-spielt-kein-journal-zurueck.md) | Import-Dialog spielt kein Journal zurück | 15.10.2026 | historie/2026-10.md „Restpunkte der Desktop-Prüfung: H1–H3 …“ |
| [C30](entscheidungen/C30-drei-daten-kleinfunde-vom-21-09.md) | Drei Daten-Kleinfunde vom 21.09. (ZIP-Eintragsname, `_LASTROWID_TABELLEN`, Commit-Muster) | 21.09.2026 | historie/2026-09.md „Codeprüfung (21.09.), Fortsetzung: 10 …“ |
| [C34](entscheidungen/C34-fremde-wal-datei-ohne-wal-wird-mit-immutable-1-o.md) | Fremde WAL-Datei ohne `-wal` wird mit `immutable=1` ohne Sperre gelesen: Checkpoint eines fremden Werkzeugs genau währenddessen kann Mischstand/„beschädigt“ ergeben | 19.10.2026 | historie/2026-10.md „19.10.2026: V7 `-wal`/`-shm` beim …“; (V7) |

**Sonstiges**

| Nr. | Punkt | Seit | Fundstelle |
|---|---|---|---|
| [C31](entscheidungen/C31-kontaktadresse-im-klartext-in-security-md-code-o.md) | Kontaktadresse im Klartext in SECURITY.md, CODE_OF_CONDUCT.md, CODE_SIGNING_POLICY.md | 23.09.2026 | historie/2026-09.md „23.09.2026: GitHub Page …“ |
| [C32](entscheidungen/K01-bekannte-kleinigkeiten.md) | Website- und Projekt-Kleinigkeiten (Website F2/F4, Review-Historie im Docstring, Chrome-Tipp, Maintainer-Adresse im .deb, Selbsttest legt evtl. leeren Termine-Ordner an) | 30.09.–08.10.2026 | historie/2026-09.md „30.09.2026: 3D-Behältnisse auf der …“; historie/2026-10.md „07.10.2026: QS-Prüfung …“; historie/2026-10.md „Version 1.0.45 (07.10.2026, Build auf …“; historie/2026-10.md „08.10.2026: Hinweis „Browser blockiert …“; historie/2026-10.md „03.10.2026: Ergänzende Testarten T1–T3 …“ |
| [C33](entscheidungen/K01-bekannte-kleinigkeiten.md) | Alte `haken.png` im TEMP-Ordner wird nicht aufgeräumt | 14.10.2026 | berichte/Desktop-Pruefung-2026-10/aufgaben.md:7 |
| [C37](entscheidungen/C37-dmgbuild-nutzt-intern-das-von-apple-als-veraltet.md) | dmgbuild nutzt intern das von Apple als veraltet geführte `hdiutil udifrez`; fällt es weg, schlägt der dmg-Schritt fehl und wird dann ersetzt | 01.11.2026 | historie/2026-11.md „01.11.2026: Lizenzen im Versionsfenster …“; historie/2026-11.md „01.11.2026: Durchgang aller offenen …“ |
| [C38](entscheidungen/C38-ux-test-2026-11-r-b15.md) | UX-Test 2026-11, R-B15: Startnummern-Zurücksetzen nennt das Web nur „falls veröffentlicht“ (die Termin-Datei kennt den Veröffentlicht-Status nicht); Entf löscht am Mac nicht (dort ist „delete“ die Rücktaste) | 05.11.2026 | berichte/UX-Test-2026-11/aufgaben-note1.md (R-B15) |
| [C39](entscheidungen/K01-bekannte-kleinigkeiten.md) | UX-Test 2026-11, R-B26 (feste Pause): Pläne über Mitternacht, Mindestabstands-Wartezeit bleibt vor einer festen Pause stehen, ~~feste Uhrzeit beim Bearbeiten nicht änderbar~~ (**behoben 25.12.2026**, ausgeliefert mit 1.0.67) | 05.11.2026 | berichte/UX-Test-2026-11/aufgaben-note1.md (R-B26) |
| [C40](entscheidungen/K01-bekannte-kleinigkeiten.md) | UX-Test 2026-11: Demo-Erklärfenster verdeckt auf 1366 px unten rechts einen Teil des breiteren Termin-Dialogs (auf 1920 px nicht); Termin-Dialog bei Schrift „Groß“ ohne angehakte Prüfungen 10 px Bildlauf | 05.11.2026 | historie/2026-11.md (B19) |
| [C41](entscheidungen/C41-web-ohne-skripte-kein-passwort-anzeigen-keine-rueckfrage.md) | Web ohne Skripte (`script-src 'none'`): kein Schalter „Passwort anzeigen“ (UX-Test Web F3) und keine Rückfrage beim Verlassen der Tabelle mit ungespeicherten Eingaben (C3); Ersatz: „Passwort wiederholen“, „Bogen“ speichert vorher, Hinweistext | 20.11.2026 | historie/2026-11.md „20.11.2026: Rückfragen aus dem UX-Test Web geklärt (Marco)“ |
| [C42](entscheidungen/C42-kontoname-bleibt-nach-kontoloeschung-in-zuletzt.md) | Nach dem Löschen eines Web-Kontos bleibt sein Name in der Admin-Zeile „zuletzt …“ (`web_aenderungen`), bis der Termin auf dem Server gelöscht wird | 20.11.2026 | historie/2026-11.md „20.11.2026: Rückfragen aus dem UX-Test Web geklärt (Marco)“ |
| [C43](entscheidungen/C43-null-mit-strich-in-der-schrift-bleibt.md) | Die Schrift der Oberfläche (Atkinson Hyperlegible Next) zeigt die Null überall durchgestrichen, auch in Datum, Uhrzeit und Version; bleibt so (Marco gefällt es, die Schrift hat keine Null ohne Strich) | 21.11.2026 | historie/2026-11.md „21.11.2026: Wünsche 3 und 5, Großansicht im Zeitplan …“; berichte/Design-Bewertung-2026-11-Heinz.md |
| [C44](entscheidungen/K01-bekannte-kleinigkeiten.md) | Zeitplan bei Schrift „Sehr groß“ und drei oder mehr Richtern auf 1366 px: es sind zwei Spalten ganz zu sehen, der Rest durch seitliches Rollen; Abhilfe ist „Groß“ je Spalte. **Geändert 24.12.2026 (Marco):** Bei „Normal“ und „Groß“ passen drei Spalten, gequetschte Knöpfe gibt es nicht mehr | 21.11.2026 | historie/2026-11.md „21.11.2026: Wünsche 3 und 5, Großansicht im Zeitplan …“ |
| [C45](entscheidungen/C45-statuszeilen-ohne-plaintext.md) | ~~Statuszeilen (`QLabel`) deuten echte HTML-Tags in Namen als HTML; kosmetisch, bleibt so~~ **Überholt 02.01.2027:** Die Statuszeilen zeigen reinen Text | 28.11.2026 | historie/2026-11.md „28.11.2026: Zweite Durchsicht, Funde aufgenommen und abgearbeitet (Marco, lokal committet, kein Build)“ |
| [C46](entscheidungen/C46-neue-po-spalten-in-fremden-terminen-ungeprueft.md) | `abbruch_grund_neu` und `dq_grund` (neue PO) werden in fremden Termin-Dateien und Kopien nicht geprüft; folgenlos, weil alle Leser nur bekannte Codes übernehmen | 15.12.2026 | historie/2026-12.md „15.12.2026: Text der neuen Prüfungsordnung liegt vor (Marco)“ |
| [C47](entscheidungen/C47-po3-ruecknahme-und-neue-dq-im-selben-speichern.md) | ~~Desktop: Rücknahme einer DQ und neue DQ desselben Hundes in einem „Alle speichern“ hängen von der Zeilenreihenfolge ab~~ **Überholt 23.12.2026 (Marco):** Rücknahme und Setzen gelten gleich bei der Auswahl für alle Starts, das Ergebnis hängt nicht mehr von der Reihenfolge ab | 15.12.2026 | historie/2026-12.md „15.12.2026: Text der neuen Prüfungsordnung liegt vor (Marco)“ |
| [C48](entscheidungen/C48-verteilung-einzelne-ueberfluessige-wartezeit.md) | Zeitplan: „Automatisch verteilen…“ lässt ab der neuen PO selten eine überflüssige Wartezeit stehen (2 von 400 Zufallsfällen); Einzeldisziplin-Blöcke ohne Verschiebegrenze (seit 16.12.2026 auch nach alter PO, wenn ein Hundeführer mit zwei Hunden zweimal gleichzeitig steht) | 15.12.2026 | historie/2026-12.md „15.12.2026: Gesamtprüfung der PO-Umsetzung, Befunde umgesetzt (Marco)“ |
| [C49](entscheidungen/C49-mischbetrieb-mit-1-0-65-alte-gruende-kehren-zurueck.md) | Mischbetrieb: Ein Termin ab 2027, mit 1.0.65 oder älter bearbeitet, kann alte Abbruch-/DQ-Gründe aus den neuen Spalten zurückbringen | 16.12.2026 | historie/2026-12.md „16.12.2026: Funktionstest der neuen PO, Befunde umgesetzt (Marco)“ |
| [C50](entscheidungen/C50-ungehorsam-alte-po-punkte-ungeprueft.md) | Ungehorsam nach alter PO: eingetragene Punkte der abgebrochenen Disziplin zählen mit, das Programm prüft es nicht (nur Prüfungen bis 31.12.2026) | 16.12.2026 | historie/2026-12.md „16.12.2026: Funktionstest der neuen PO, Befunde umgesetzt (Marco)“ |
| [C51](entscheidungen/K01-bekannte-kleinigkeiten.md) | Datensicherung: Wird eine Termin-Datei außerhalb des Programms durch eine andere gleichen Namens ersetzt, kann der Vermerk der letzten Sicherung ein falsches Datum zeigen | 25.12.2026 | historie/2026-12.md „24.12.2026: Neue Oberfläche, alle Ansichten …“ |
| [C52](entscheidungen/K01-bekannte-kleinigkeiten.md) | Halbe Eingaben („45,“), wenn Windows beim Herunterfahren keine Rückfrage zulässt, und sehr seltene Zeitplan-Fehler bei beschädigten Dateien | 24.12.2026 | historie/2026-12.md „24.12.2026: Neue Oberfläche, alle Ansichten …“ |
| [C53](entscheidungen/K01-bekannte-kleinigkeiten.md) | Tempo: „Automatisch verteilen…“ braucht länger als in 1.0.66 (200 Teilnehmer 0,2 s, 1000 Teilnehmer 1,3 s, je 5 Richter), viele Web-Seiten bei 1000 Starts und 8 Richtern 0,1 bis 0,3 s mehr; dafür weniger Überschneidungen und keine still überschriebenen Eingaben | 29.12.2026 | historie/2026-12.md „29.12.2026: Auswertung, Disziplinwahl am Handy, langer Gegenstand (Marco)“ |
| [C54](entscheidungen/C54-web-drei-seltene-randfaelle-beim-holen-und-loeschen.md) | Web-Version: drei seltene Randfälle beim Holen, Stoppen und Löschen | 29.12.2026 | historie/2026-12.md „29.12.2026: Auswertung, Disziplinwahl am Handy, langer Gegenstand (Marco)“ |
| [C55](entscheidungen/C55-stuecklisten-grenzen.md) | Stücklisten: Innenleben von Qt nicht einzeln, Container nur amd64, eine fehlende Liste hält das Release nicht auf | 02.01.2027 | Fortschritt.md „02.01.2027: Software-Stücklisten (SBOM) je Release (Marco)“ |
