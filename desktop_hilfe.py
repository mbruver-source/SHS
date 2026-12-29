"""
Hilfe mit Suchfeld, Inhaltsverzeichnis und dem Hilfetext (_HILFE_HTML): als Ansicht im Hauptfenster
(HilfeAnsicht) und als eigenes Fenster (HilfeDialog, F1).

Aus desktop_dialoge.py ausgelagert (11.11.2026); desktop_dialoge.py bleibt als Fassade. Bewusst
KEIN `import app` (siehe desktop_programm.py).
"""

from __future__ import annotations
import datetime
import re
from PySide6.QtCore import QEvent, QRegularExpression, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from desktop_bausteine import AnsichtsKopf, Karte, UmbruchLabel, enter_loest_knopf_aus
from desktop_dialoge_basis import _groesse_auf_bildschirm_begrenzen
from desktop_gemeinsam import _ausfuehren, symbol_setzen
from shs_core import po_stichtag_text


# Allgemeine Bedienungshilfe (ein Abschnitt je Ansicht) - Inhalt mit dem Nutzer vorab
# abgestimmt, bevor er hier fest eingebaut wurde. Als einfaches HTML statt reinem Text,
# damit sich die Abschnittsüberschriften in der Hilfe (siehe HilfeAnzeige) klar vom
# Fließtext abheben. Die id einer Überschrift ist der Schlüssel der Ansicht
# (desktop_seitenleiste.ANSICHTEN); darüber springt die Hilfe an den passenden Abschnitt.
_HILFE_HTML = """
<h2>Hilfe – SHS Prüfungsprogramm</h2>
<p><b>Schrift zu klein?</b> „Einstellungen“ → „Schriftgröße“ → „Groß“ oder „Sehr groß“.
<b>Schrift zu blass?</b> „Einstellungen“ → „Design“ → „Hoher Kontrast“ (schwarz auf weiß,
größere Kontraste). Die Wahl bleibt gespeichert. Alles noch größer (unter Windows):
Einstellungen → System → Anzeige → „Skalierung“, z. B. 125 % wählen.</p>

<h3>Erste Schritte</h3>
<p>Beim Programmstart zeigt die Terminübersicht alle vorhandenen Termine mit Datum, Verein,
Ort und Teilnehmerzahl. Über "Neuen Termin anlegen…" legst du Verein/Ort/Datum (und optional
weitere Angaben) fest – der Dateiname wird automatisch vorgeschlagen. Einen vorhandenen
Termin öffnest du per Doppelklick oder "Öffnen"; "Löschen…" verschiebt eine Termin-Datei
nach einer Rückfrage in den Papierkorb (gibt es keinen, fragt das Programm vor dem endgültigen
Löschen noch einmal). "Sicherung wiederherstellen…" holt Termine aus einer Sicherungsdatei zurück, zum Beispiel auf einem
neuen Rechner; einen Termin brauchst du dafür nicht (siehe "Datensicherung"). Im Hauptfenster kannst du links unten über "Anderer Termin"
jederzeit wechseln.</p>
<p>Links im Hauptfenster stehen alle Ansichten in der Reihenfolge eines Prüfungstermins: vorbereiten,
Prüfungstag, Abschluss. Mit der Tastatur: Tab bis ins Menü, Pfeil auf/ab verschiebt den Rahmen, Enter
oder Leertaste öffnet die Ansicht.</p>

<h3>Abkürzungen</h3>
<ul>
<li><b>PO</b> – Prüfungsordnung: die Regeln, nach denen geprüft und gewertet wird</li>
<li><b>LK</b> – Leistungsklasse: die Schwierigkeitsstufe 1, 2 oder 3</li>
<li><b>DK</b> – Dreikampf: Der Hund wird in allen drei Disziplinen geprüft</li>
<li><b>ED</b> – Einzeldisziplin: Der Hund wird nur in einer Disziplin geprüft</li>
<li><b>HF</b> – Hundeführer</li>
<li><b>OMA</b> – Online-Meldeannahme: die Internetseite, über die Teilnehmer sich auch melden können</li>
<li><b>CSV</b> – eine einfache Tabellendatei; Excel kann sie öffnen und speichern</li>
<li><b>PDF</b> – eine Datei zum Ansehen und Drucken, die überall gleich aussieht</li>
</ul>

<h3>Früher hier, jetzt dort</h3>
<p>Frühere Versionen hatten oben Reiter und Menüs. Alle Funktionen sind noch da, manche stehen woanders:</p>
<ul>
<li>"Verwaltung" → <b>Checkliste</b> und <b>Termindaten</b></li>
<li>"Formular-Import" → <b>Meldungen einlesen</b></li>
<li>"Übersicht" → <b>Richter &amp; Behältnisse</b></li>
<li>"Ergebniserfassung" → <b>Ergebnisse eintragen</b></li>
<li>"Alle Ergebnisse speichern" → dort der Knopf oben rechts ("3 Änderungen speichern")</li>
<li>"Auswertung" → <b>Rangliste</b></li>
<li>"Ausdrucke/Export" → <b>Ausdrucke</b></li>
<li>"Abrechnung Leistungsrichter" → <b>Richter abrechnen</b></li>
<li>"Datensicherung", Web-Version → <b>Richter am Handy</b></li>
<li>"Ins Web veröffentlichen…" → dort "Für die Richter veröffentlichen…"</li>
<li>"Ergebnisse aus Web holen…" → dort "Ergebnisse der Richter holen…"</li>
<li>"Bezahlt umschalten" → <b>Teilnehmer</b>, unten "Als bezahlt markieren" bzw. "Doch nicht bezahlt"</li>
<li>Knöpfe zu Startnummern, Import und Sicherung → <b>Teilnehmer</b>, oben "Weitere Aktionen"</li>
<li>"Anderen Termin öffnen…" → links unten <b>Anderer Termin</b></li>
<li>Menüs "Ansicht" und "Einstellungen", Knopf "Version" → links unten <b>Einstellungen</b></li>
<li>Menü "Hilfe", Knopf "Demoprüfung" → links unten <b>Hilfe</b></li>
</ul>

<h3>Demoprüfung</h3>
<p>Der Knopf "Demoprüfung" mit dem Doktorhut (in der Ansicht "Hilfe" und unten im Startbildschirm) spielt
einmal einen kompletten Prüfungstag mit erfundenen Daten vor: Termin anlegen, Teilnehmer,
Startnummern, Bezahlt, Zeitplan, Ergebnisse, Disqualifikation, Rangliste mit Stechen und
die Ergebnisliste als PDF. Das Programm klickt selbst, ein kleines Fenster erklärt jeden
Schritt; du drückst nur "Weiter" ("Weiter" füllt einen laufenden Schritt auch sofort fertig
aus). Der Demo-Termin liegt in einem temporären Ordner und wird am Ende gelöscht (eine dann
noch im PDF-Programm geöffnete Ergebnisliste beim nächsten Programmstart) – deine Termine
bleiben unberührt, "Datensicherung", "Richter am Handy" und "Anderer Termin" sind
währenddessen gesperrt. Ist das kleine Fenster verdeckt, holt es "Erklärfenster zeigen" links oben
zurück. Neben einem großen Eingabefenster wird es niedriger; dann lässt sich sein Text rollen. "Beenden" bricht
jederzeit ab.</p>
<p>Bis Ende 2026 spielt die Demo nach der bisherigen Prüfungsordnung; in der Einführung spielt
"Neue PO vorführen" stattdessen eine Prüfung im Januar 2027 nach der neuen Prüfungsordnung,
mit einem Hund in zwei Einzeldisziplinen, einem Abbruch mit Teilpunkten, einem geteilten Platz
und der Behältnisstrecke LK 3 (ab 2027 von selbst).</p>

<h3 id="ueberblick">Überblick</h3>
<p>Die Startansicht. Oben stehen vier Zahlen: Starts, Starts ohne Startnummer, offene Gebühren und
bewertete Starts; ein Klick darauf öffnet die passende Ansicht. "Das steht an" nennt, was als Nächstes zu tun
ist, das Wichtigste zuerst. Fehlende Chip-Nummern zählen je Hund. Hinweise zum Zeitplan erscheinen nur bis zum
Tag vor der Prüfung; danach erinnert der Überblick an die Abrechnung der Leistungsrichter und an die
Datensicherung, bis der letzte Stand gesichert ist. Rechts stehen die
nächsten offenen Punkte der Checkliste zum Abhaken, passend zum Abstand zur Prüfung;
"Alle zeigen" öffnet die ganze Liste.</p>

<h3 id="teilnehmer">Teilnehmer</h3>
<p>Liste aller gemeldeten Teilnehmer. "Teilnehmer hinzufügen…" öffnet die Erfassungsmaske:
Stammdaten, Verband/Mitgliedsnummer, Anschrift (Straße/Hausnummer/PLZ/Ort) und Kontaktdaten
(E-Mail/Telefon) sowie Wurftag des Hundes - alles optional, außer den mit * markierten
Pflichtfeldern. Seltener gebrauchte Angaben klappst du mit den unterstrichenen Zeilen auf. Dazu Art
(ED/DK), Leistungsklasse, bei ED die Disziplin und die Suchgegenstände. "Speichern und nächster" öffnet
gleich das nächste leere Fenster. Startnummern vergibst du gesammelt mit „Fehlende Startnummern vergeben…“ (Bereiche je Prüfung in den Termindaten) oder einzeln über „Bearbeiten…“. Jede Prüfung hat ihren eigenen
Nummernblock, deshalb springen die Nummern.</p>
<p><b>Gegenstände:</b> Hinter jedem Gegenstand legst du bei "gesucht in" fest, für welche
Disziplin er gilt – das steuert, wo er auf dem Bewertungsbogen erscheint. Bei ED gibt es in
jeder Leistungsklasse genau einen Gegenstand: nur Gegenstand 1 ist eingabebereit, "gesucht in"
folgt automatisch der ED-Disziplin. Bei DK sind mindestens 1 (LK1), 2 (LK2) bzw. 3 (LK3)
verschiedene Gegenstände nötig. Der eine Gegenstand bei DK LK 1 gilt für alle drei Disziplinen, auch ohne
Zuordnung. Alle auf "frei" zu lassen ist in Ordnung; ordnest du ab LK 2 Disziplinen zu, sollten alle drei belegt sein (derselbe Gegenstand darf in mehreren Feldern
stehen, jede Disziplin aber nur einmal vorkommen).</p>
<p><b>Spalte "Anmerkungen":</b> Die Warnung "Chip-Nr. fehlt" (orange, mit Warndreieck) solltest du vor dem
Prüfungstag beheben, ebenso "Chip-Nr. prüfen": Die Nummer hat dann nicht 15 Ziffern. Graue Hinweise wie "Gegenstand noch offen" sind nur Erinnerungen –
Gegenstände können bis zum Prüfungstag nachgetragen werden. Endet ein Text mit "…", steht er ganz da, wenn du die
Maus darüber hältst oder die Zeile anklickst (unten).</p>
<p>Zeile anklicken (mehrere mit Strg oder Umschalt), dann stehen unten die Knöpfe dazu; Selteneres liegt
unter "Mehr", was die ganze Liste betrifft, oben unter "Weitere Aktionen". "Als bezahlt markieren" setzt
den Zahlungsstatus aller markierten Teilnehmer, ohne den ganzen Dialog zu öffnen; hat die Person eines
einzelnen Starts noch weitere offene, fragt das Programm nach ihnen. "Keine Teilnahme" markiert einen nicht erschienenen Teilnehmer: Er bleibt
grau in der Liste, fällt aber aus Zeitplan, "Ergebnisse eintragen", Rangliste und allen
Ausdrucken außer der Übersicht für die Prüfungsleitung heraus (erfasste Ergebnisse bleiben
gespeichert; "Teilnahme wiederherstellen" macht es rückgängig). "Startnummer tauschen…"
tauscht die Nummern zweier Teilnehmer.
"Aus anderem Termin importieren…" übernimmt Stammdaten aus einem früheren Termin (ohne
Startnummer, Gegenstände, Bezahlt-Status und Ergebnis); schon gemeldete Hunde legt es ein zweites Mal an und
nennt sie danach. "Bewertungsbogen (PDF)…" erzeugt den
Bogen nur für den markierten Teilnehmer (beim Dreikampf wahlweise zwei Seiten oder drei
Blätter, eins je Disziplin). Die Filter "Prüfung" und "Gebühr", die Knöpfe "Ohne Startnummer" und
"Angaben prüfen" sowie das Suchfeld (Name, Hund oder Verein, ein Teilwort genügt; eine Zahl sucht genau
diese Startnummer) blenden Zeilen nur aus; "Alle zeigen" setzt sie zurück. Ein Rechtsklick auf eine
Zeile öffnet ein Menü mit denselben Aktionen wie die Knöpfe. "Rückgängig" (Strg+Z) nimmt den
letzten Schritt zurück: Löschen von Teilnehmern, Vergeben, Tauschen oder Zurücksetzen der Startnummern. Hast du danach
etwas anderes geändert, geht nur noch das Löschen zurück ("Löschen rückgängig"), sonst ist der Knopf gesperrt.
Machen neue Startnummern ein Löschen endgültig, fragt das Programm vorher.
"Ablageort öffnen" zeigt den Ordner des Bewertungsbogens.</p>
<p><b>Derselbe Hund:</b> Ist bei zwei Meldungen eine Chip-Nr. mit mindestens 8 Ziffern eingetragen (nur die
Ziffern zählen; eine Tätowiernummer wie "Täto …" oder "Tattoo …" gilt nie als Chip),
entscheidet sie (gleich = derselbe Hund, verschieden = verschiedene Hunde); sonst erkennt das Programm
den Hund an Hundeführer und Rufname. Das gilt für die Hinweise zu Mehrfachmeldungen, die Überschneidungen
im Zeitplan und die Disqualifikation aller Starts eines Hundes. Gehört ein neuer, geänderter oder wiederhergestellter
Start ab dem {STICHTAG} zu einem schon disqualifizierten Hund oder Hundeführer, erscheint ein Hinweis; disqualifiziert
wird er nicht von selbst.</p>
<p><b>Ein Hund, ein Hundeführer (Prüfungsordnung ab {STICHTAG}):</b> Ist dieselbe Chip- oder Tätowiernummer schon bei
einem anderen Hundeführer gemeldet, fragt das Programm beim Speichern nach. Über der Liste und nach dem Einlesen
steht ein Hinweis; gesperrt wird nichts.</p>
<p><b>Ummeldung (Prüfungsordnung ab {STICHTAG}):</b> Wird bei einem vorhandenen Teilnehmer die
Leistungsklasse weniger als 6 Tage vor der Prüfung geändert, fragt das Programm beim Speichern nach.</p>
<p><b>Prüfung ändern nach der Bewertung:</b> Sind schon Ergebnisse eingetragen, fragt das Programm beim
Speichern nach und nennt die Folge. Die Punkte bleiben gespeichert, gewertet wird nur, was zur neuen Prüfung
gehört; eine Disqualifikation oder ein Abbruch bleibt bestehen. Ergebnisse aus dem Web werden nur übernommen,
wenn die Prüfung hier und im Web dieselbe ist: erst holen, dann die Prüfung ändern, dann neu veröffentlichen. Bis
dahin dürfen die Richter nichts eintragen.</p>

<h3 id="meldungen">Meldungen einlesen</h3>
<p>Das leere Formular erzeugst du auch hier mit "Leeres Anmeldeformular (PDF)…".</p>
<p><b>Ausfüllbares Anmeldeformular (empfohlen):</b> Importieren lässt sich nur das
Anmeldeformular, das dieses Programm selbst erzeugt (hier oder unter "Ausdrucke" → "Anmeldeformular"
→ "Erstellen"), und zwar aus demselben Termin. Die Teilnehmer füllen es am Rechner aus, kreuzen
ihre Prüfung an und speichern es (nicht "Drucken → Als PDF", dabei gehen die Felder
verloren). "Anmeldeformulare (PDF) importieren…" liest die zurückgeschickten Dateien ein,
mehrere auf einmal; bereits vorhandene Meldungen werden übersprungen, abgelehnte Dateien mit
Grund aufgelistet (z. B. eine im Termin nicht angebotene Prüfung). Fehlt nur die Prüfung, öffnet
"Jetzt ergänzen…" das Teilnehmerfenster mit allen gelesenen Angaben, du wählst nur noch die Prüfung;
"Abbrechen" überspringt nur dieses Formular.</p>
<p><b>Wie viele Prüfungen je Formular:</b> Bei Prüfungen bis {BIS_ALT} genau eine. Ab der
Prüfungsordnung 2027 dürfen auch zwei verschiedene Einzeldisziplinen angekreuzt sein: Dann
entstehen zwei Teilnehmer, jeder mit seinem Gegenstand (in derselben LK der erste an die erste,
der zweite an die zweite Disziplin; LK 1 hat dafür zwei Gegenstandsfelder). Sind ein Dreikampf
und eine Einzeldisziplin angekreuzt (laut Prüfungsordnung nicht zulässig), legt der Import beide
Meldungen trotzdem an und warnt; die Gegenstände ordnet er dann nicht zu - bitte mit dem
Teilnehmer klären und eine überzählige Meldung löschen. Andere Kombinationen werden abgelehnt.</p>
<p><b>Teilnehmerliste (CSV-Datei):</b> "Leere CSV-Vorlage speichern…" liefert die passenden
Spalten; in Excel oder LibreOffice ausfüllen, als CSV speichern und mit "CSV-Datei einlesen…" einlesen (denselben
Knopf gibt es auch in der Ansicht "Teilnehmer"). Excel-Dateien (.xlsx, .xls, .xlsm) und .ods gehen nicht: Das
Programm erkennt sie, sagt Bescheid und importiert nichts. "Aufbau der Datei ansehen…" zeigt alle Spalten
mit Erklärung und was Pflicht ist; das Fenster kann offen bleiben. Komma/Semikolon und die Excel-
Kodierung werden erkannt.</p>
<p><b>Grenzen:</b> Listen dürfen höchstens 2 MB, Anmeldeformulare höchstens 5 MB groß sein. Textfelder
haben Höchstlängen (Namen 100, übrige Texte 200 Zeichen), die Schulterhöhe liegt zwischen 1 und 100 cm.
Eine Zeile mit einem zu langen Wert wird als Fehler gemeldet, der Rest wird importiert.</p>
<p>"OMA-Export importieren…" übernimmt den Meldungs-Export der Online-Meldeannahme direkt.</p>
<p><b>Andere Meldeformulare</b> (Word, Foto/Scan, handschriftlich) mit Hilfe eines KI-Assistenten
(unten aufklappen): "Prompt kopieren", Prompt und Formulare an den KI-Assistenten geben, die
erzeugte CSV-Datei mit "CSV-Datei einlesen…" einlesen. Jede Zeile wird ein neuer Teilnehmer (ohne Startnummer,
Gegenstände und Bezahlt-Status); fehlerhafte Zeilen werden mit Grund aufgelistet und
übersprungen. Achtung Datenschutz: Die Formulare gehen dabei an den gewählten KI-Anbieter.</p>
<p>Zum Ausprobieren gibt es eine Beispieldatei mit 20 erfundenen Teilnehmern auf der
Projektseite: https://shs-pruefungsprogramm.de/beispiel_teilnehmer.csv (danach unter
"Teilnehmer" die Startnummern vergeben).</p>

<h3 id="zeitplan">Zeitplan</h3>
<p>Plant den Tagesablauf je Richter. Der Plan entsteht vor dem Prüfungstag und ist eine Orientierung für die
Teilnehmer; am Prüfungstag musst du ihn nicht nachführen.</p>
<p>Oben die Startzeit eintragen und "Startzeit speichern" klicken. "Automatisch verteilen…" erstellt
einen ausbalancierten Vorschlag (ersetzt den bisherigen Plan aller Richter, mit Rückfrage), den du danach
frei ändern kannst. Start- und Endzeiten berechnen sich automatisch.</p>
<p><b>Nur ein Suchbereich je Disziplin:</b> Setze bei "Automatisch verteilen…" den Haken "Dieselbe Disziplin nicht
gleichzeitig bei zwei Richtern". Der Termin merkt sich das.</p>
<p><b>Der Tag dauert länger:</b> Manchmal lässt sich nur so vermeiden, dass jemand bei zwei Richtern gleichzeitig steht.
"Automatisch verteilen…" sagt danach, wie viel später der Tag endet.</p>
<p><b>Je Richter eine Spalte:</b> Einen weiteren Richter legst du oben unter "Mehr" → "Richter hinzufügen" an. Im
Kopf einer Spalte verschieben die Pfeile sie, unter "Mehr" stehen "Umbenennen…" und "Richter löschen".
"Prüfungsblock hinzufügen…" und "Pause…" stehen darunter oder, wenn der Platz nicht reicht, auch unter "Mehr". Eine Pause kommt nach die markierte Zeile, wahlweise
auch bei allen Richtern zu einer Uhrzeit. Heißen zwei Richter gleich, steht ein Hinweis über den Spalten.</p>
<p><b>Mittagspause für alle:</b> Bei "Automatisch verteilen…" und bei "Pause…" steht schon vor dem Einfügen, wann
jeder Richter Pause hat. Mit dem Haken "genau um diese Uhrzeit beginnen" haben alle etwa gleichzeitig Pause. Bei einer
neuen Mittagspause ist er schon gesetzt. Ohne ihn beginnt die Pause erst, wenn die laufende Prüfung fertig ist. Wer vorher fertig ist, bekommt keine und
braucht auch keine.</p>
<p><b>Pause genau um eine Uhrzeit:</b> Mit "genau um diese Uhrzeit beginnen" wird eine laufende Prüfung für die Pause
unterbrochen, aber nur zwischen zwei Teams. Danach steht im Plan "Fortsetzung nach der Pause". Eine Prüfung, die weniger als
15 Minuten vorher beginnen würde, kommt ganz nach der Pause, davor bleibt eine Lücke. Blieben nach der Pause weniger als
15 Minuten übrig, kommt die Pause nach der Prüfung. Feste Pausen aus älteren Programmversionen unterbrechen erst, wenn
du sie änderst oder neu verteilst. Mit
"Bearbeiten…" änderst du die Uhrzeit später. Steht bei der Pause "neu einordnen", beginnt sie zu spät und könnte früher
liegen: Öffne sie mit "Bearbeiten…" und bestätige mit OK, dann rückt sie näher an ihre Uhrzeit. Nimmst du dort den Haken
"genau beginnen um" weg, folgt die Pause direkt auf den Block davor.</p>
<p><b>Doppelt eingeplant:</b> Ein Block umfasst immer alle Teilnehmer einer Prüfung. Steht die Prüfung schon bei einem
Richter, fragt "Prüfungsblock hinzufügen…" nach; doppelte stehen oben, unter "Offene Starts" und am Block als Warnung.</p>
<p><b>Block oder Pause ändern:</b> Zeile anklicken, dann stehen unten "Hoch", "Runter", "Pause danach…",
"Bearbeiten…" und "Entfernen" (auch per Rechtsklick). Sie wirken auf den ganzen Block (fette Kopfzeile). Statt
"Hoch"/"Runter" kannst du Blöcke und Pausen auch mit der Maus ziehen.</p>
<p><b>Block einem anderen Richter geben:</b> In seine Spalte ziehen; eine Linie zeigt, wo der Block eingefügt wird, am
Rand rollt der Bereich mit, Esc bricht ab. Ohne Maus: unten "Zu …" mit dem Namen, bei mehr als zwei Richtern "Zu anderem
Richter". Der Block kommt dann an seine bisherige Uhrzeit, bei einer Überschneidung an die nächste freie Stelle, sonst ans
Ende. Pausen gehen genauso. Hat der andere Richter eine feste Pause, bleibt sie möglichst bei ihrer Uhrzeit; sonst steht
unten, wann sie jetzt beginnt und warum.</p>
<p><b>Rückgängig:</b> "Rückgängig" (Strg+Z) nimmt den letzten Schritt am Zeitplan zurück, z. B. "Automatisch
verteilen…" oder "Entfernen", aber nur den letzten. Haben sich seitdem Meldungen oder Startnummern geändert, geht es
nicht mehr.</p>
<p><b>Zeitplan nicht lesbar:</b> Sind die Werte in der Termin-Datei beschädigt, steht hier, welche. Alle anderen
Ansichten funktionieren weiter, geändert wird nichts. Es hilft ein neuer Plan mit "Automatisch verteilen…" oder eine
frühere Sicherung (unter "Datensicherung"). Sind nur Startzeit, Mindestabstand oder Standard-Prüfungsdauer nicht lesbar
oder unmöglich groß, rechnet das Programm mit 09:00 Uhr bzw. je 10 Minuten und sagt es über den Spalten.</p>
<p>Rechts zeigt "Offene Starts" je Art/Leistungsklasse/Disziplin, ob dafür schon ein Prüfungsblock angelegt wurde
(grün) oder noch fehlt ("noch offen") – das bleibt auch beim seitlichen Scrollen durch
viele Richter-Spalten sichtbar. Ist ab drei Richtern daneben zu wenig Platz, steht der Stand als Zeile unter den
Spalten, z. B. "2 Prüfungen offen"; ein Klick darauf zeigt die ganze Liste oder klappt sie zu. Dreikampf-Teams setzt der Vorschlag nie gleichzeitig an und
hält den "Mindestabstand Team" ein, ab der Prüfungsordnung 2027 ebenso bei einem Hund mit zwei
Einzeldisziplinen; steht ein Team doch doppelt (z. B. nach dem Verschieben),
sind die Zeilen rot mit einem Warndreieck markiert und in "Offene Starts" unter "Überschneidungen" aufgeführt.
"Zeitplan (PDF)…" oben speichert eine Seite je Richter, "Mehr" → "Ablageort öffnen" zeigt den Ordner dazu.</p>
<p><b>Prüfungsordnung ab {STICHTAG}:</b> Die Suchzeit beträgt in allen Disziplinen in LK 1 5, in
LK 2 6 und in LK 3 7 Minuten; die Dauer je Teilnehmer im Block (mit Anmeldung, Wechsel und
Bewertung) bleibt frei wählbar. Liegt der Termin auf einem Freitag und beginnt der Zeitplan vor
12:00 Uhr, steht über den Richter-Spalten ein Hinweis (Freitagsprüfungen frühestens ab 12:00 Uhr, nur
zusammen mit Samstag und mit halber Teilnehmerzahl).</p>
<p>Bei wenigen Richtern werden die Spalten breiter. "Groß anzeigen" oben rechts in einer Spalte
(bei wenig Platz nur "Groß") zeigt nur diesen Richter, breiter und höher. Das hilft bei großer Schrift und bei vielen
Richtern. Startzeit, Prüfungsdauer und Mindestabstand sind solange ausgeblendet; "Alle Richter zeigen" an derselben Stelle
führt zurück.</p>
<p><b>Wichtig zu "Entfernen":</b> Ein Prüfungsblock speichert nur Art/Leistungsklasse/
Disziplin und die Dauer je Teilnehmer – WER genau darin geprüft wird, wird bei jeder
Anzeige automatisch aus den aktuellen Teilnehmerdaten ermittelt, nicht einzeln gespeichert.
"Entfernen" löscht deshalb nach einer Rückfrage immer den GANZEN Block (alle darin
zusammengefassten Teilnehmer), nicht nur einen einzelnen Teilnehmer. Fällt z. B. ein Teilnehmer kurzfristig
aus (Krankmeldung), muss im Zeitplan nichts angefasst werden: unter "Teilnehmer"
mit "Keine Teilnahme" markieren (nicht löschen) – der Block bleibt bestehen und zeigt beim
nächsten Öffnen des Zeitplans automatisch einen Teilnehmer (und entsprechend weniger Zeit)
weniger.</p>

<h3 id="ergebnisse">Ergebnisse eintragen</h3>
<p><b>Am schnellsten:</b> Startnummer ins Suchfeld tippen, Enter – das erste leere Punktefeld geht auf. Punkte
tippen, Enter, nächstes Feld. Nach dem letzten Feld der Zeile bringt dich Enter zurück ins Suchfeld für den
nächsten Bogen. Strg+S speichert.</p>
<p>Eine Zeile je Teilnehmer, bei DK alle drei Disziplinen nebeneinander. Suchleistung (0–60)
und Anzeigeleistung (0–40) eintragen. Noch nicht gespeicherte Zeilen werden gelb markiert. Der Knopf oben
rechts nennt, wie viel noch zu speichern ist (z. B. "3 Änderungen speichern"), und sichert alles auf einmal; danach
steht dort "Alles gespeichert". "Rückgängig" (Strg+Z) nimmt die letzte Eingabe zurück, solange sie nicht
gespeichert ist. Tippst du einen zu hohen Wert, gehen Enter, Tab und ein Klick nicht weiter: Die Rücktaste
löscht ihn, Esc verwirft die Eingabe.</p>
<p>Suchfeld (Name, Hund oder Startnummer), Auswahl der Prüfung und "Nur offene" blenden nur aus,
ungespeicherte Eingaben gehen dabei nicht verloren; "Alle zeigen" setzt die Filter zurück. Um ein bereits
gespeichertes Ergebnis wieder zu entfernen, beide Felder (Suche und Anzeige) leeren und anschließend speichern –
ist nur eines der beiden Felder leer, gilt das als unvollständig und wird beim Speichern
zurückgewiesen.</p>
<p><b>Disqualifikation und Abbruch:</b> Bei "Disqualifiziert" "disqualifiziert (ohne Grund)" oder einen Grund wählen
("Mangelhafte Sozialverträglichkeit", "Unsportliches Verhalten des Hundeführers"). Die Punktefelder sind dann leer
und gesperrt; schon eingetragene Punkte bleiben gespeichert, zählen aber nicht und stehen nach einer Rücknahme
wieder da. Mit Grund steht in Rangliste und Urkunde der Eintrag laut Prüfungsordnung. Bei "Abbruch"
den Grund wählen (Ungehorsam, Verletzung Hund, Krankheit, Verletzung HF): die Punktefelder
bleiben offen für die Teilbewertung (bei Prüfungen bis {BIS_ALT} und Ungehorsam die
abgebrochene Disziplin leer lassen, sonst einen fehlenden Teil mit 0 eintragen).
Für Prüfungen ab dem {STICHTAG} (neue Prüfungsordnung) gilt: Bei jedem Abbruch bleiben die
bis dahin erreichten Punkte stehen, auch bei Ungehorsam; als Grund kommt "Fehlverhalten des
Hundes/Hundeführers (Teilbewertung)" hinzu (nicht zu verwechseln mit der Disqualifikation wegen
unsportlichen Verhaltens des Hundeführers). In der Rangliste stehen die Punkte dann als
"… (Teilbewertung)".
Eine Disqualifikation gilt dann für alle Starts desselben Hundes (gleiche Chip-Nr., sonst gleicher
Hundeführer und Rufname), wegen "Unsportliches Verhalten des Hundeführers" für alle Starts dieses Hundeführers,
auch mit einem zweiten Hund. Startet derselbe Hund mit einem anderen Hundeführer, bleibt dieser Start dabei frei.
Sind weitere Starts betroffen, fragt das Programm gleich bei der Auswahl und nennt sie: "Alle disqualifizieren",
bei einem zweiten Hund auch "Nur Starts von …", oder "Abbrechen". Eine Rücknahme gilt ebenfalls für alle Starts
("Alle zurücknehmen"); ein vorher eingetragener Abbruch gilt dann wieder.</p>
<p>Wechselst du die Ansicht, fragt das Programm bei ungespeicherten Ergebnissen "Jetzt speichern?"; beim Schließen
des Programms werden sie automatisch gespeichert. Eine Eingabe wie "45," bleibt rot umrandet stehen und wird nicht
gespeichert; beim Schließen und beim Terminwechsel fragt das Programm nach, "Nein" führt zurück in das Feld, Esc
verwirft sie dort. Wurde eine Meldung inzwischen
zurückgezogen oder gelöscht, nennt "Eingaben verworfen" den Start und die entfallenen Eingaben. Der Knopf "Bewertungsbogen Nr. … (PDF)…" unter der Tabelle (auch
per Rechtsklick) erzeugt den Bogen der aktuellen Zeile. Unter "Weitere Aktionen" stehen "Liste neu laden",
"Sortieren nach" und "Ordner mit Ausdrucken öffnen".</p>

<h3 id="web">Richter am Handy</h3>
<p>Mehrere Richter tragen ihre Punkte selbst am Handy oder Tablet im Browser ein. Ganz oben steht, was gerade gilt, mit einem
Knopf für den nächsten Schritt. Unter Windows läuft die Web-Version auf diesem Rechner; sie bleibt auf dem Rechner und im WLAN
des Vereins, nicht im Internet.</p>
<ul>
<li><b>Einmal vorbereiten</b> (zu Hause, mit Internet, auch ohne Termin aus dem Startfenster): "Einrichten…" installiert Fehlendes nach
deinem Ja und legt dein Administrator-Konto an, "Freigeben…" lässt die Handys heran, "Zugänge anlegen…" öffnet die Seite, auf der jeder
Richter ein Konto mit Benutzername und Passwort bekommt (Rolle "Nur Eintragen"). "Ausprobieren…" sagt, ob noch etwas fehlt. Zum Schluss
"Für die Richter veröffentlichen…": Auch das geht schon zu Hause, erst dann ist alles bereit.</li>
<li><b>Am Prüfungstag</b> (ohne Internet): "Starten", die Adresse weitergeben. Sie kann eine andere sein als zu Hause. 127.0.0.1 im
Browser dieses Rechners heißt nur "dieser Rechner" und geht an den Handys nicht. Die Richter melden sich mit ihrem Zugang an. Am Ende "Ergebnisse der Richter holen…", dann stoppen. Hast du nach dem Veröffentlichen Teilnehmer, Startnummern oder
Prüfungen geändert, veröffentliche noch einmal; das Programm erinnert gleich daran, hier und im Überblick. Haben alle Starts ein Ergebnis,
ist alles geholt und die Web-Version gestoppt, steht oben "Alles geholt"; "Starten" geht trotzdem jederzeit.</li>
</ul>
<p>Fehlen Startnummern, bietet "Für die Richter veröffentlichen…" an, gleich die nächsten freien zu nehmen. Brichst du danach ab, bleiben sie vergeben; zurück geht es unter "Teilnehmer" mit "Rückgängig". Ohne Nummer ordnet das Programm die Punkte über Name, Hund und Prüfung zu, wenn das eindeutig ist. Geholt wird in die
geöffnete Datei, vorher entsteht eine automatische Kopie. Haben beide denselben Wert geändert, gilt der Wert der Richter, und der
Bericht nennt beide. Die Frage vorher nennt solche Werte zuerst, und Enter bricht dann ab. Soll dein Wert gelten, trag ihn nach dem Holen noch einmal ein. Was du nur hier geändert hast, bleibt. Haben Richter Punkte gelöscht, fragt das Programm. Ist nichts Neues da,
sagt es das ohne Rückfrage. Der Bericht nennt den Termin, für den geholt wurde, und andere, aus denen noch etwas zu holen ist. Den letzten Bericht findest du wieder unter "Ergebnisse eintragen", "Weitere Aktionen", "Letzter Bericht
vom Holen…". Endet das Programm vor dem Bericht, zeigt es ihn beim nächsten Öffnen. Passen Verein oder Prüfungsdatum nicht oder lassen sie
sich nicht prüfen, warnt das Programm vorher. Die Verbindung ist immer verschlüsselt.</p>
<p>Der Überblick sagt am Prüfungstag und am Tag danach ganz oben, ob die Richter am Handy eintragen können. Können sie es
am Prüfungstag noch nicht, sagt das auch das Fenster beim Schließen und nennt, was fehlt. Können sie es, nicht zusätzlich unter
"Ergebnisse eintragen" tippen, sondern holen.</p>
<p>"Mehr" enthält Starten, Stoppen, den letzten Bericht vom Holen, Aktualisieren, Administrator-Passwort zurücksetzen, Zugriff der Handys sperren und Entfernen. Bevor etwas
samt Daten gelöscht wird, nennt das Programm die Eintragungen der Richter, die nicht oder anders in deiner geöffneten Datei stehen. Hast du
Punkte selbst berichtigt, bleibt beim Holen dein Wert; das Programm sagt dann, bei wie vielen Starts im Web etwas anderes steht. Soll der
Wert aus dem Web gelten, trag ihn unter "Ergebnisse eintragen" ein. Steht oben
"Zwei Stände", kann in beiden etwas eingetragen sein: Das Programm löscht nichts, du wählst, mit welchem es weitergeht. Der andere steht
danach unter "Einzelheiten". Steht oben "Unklar", ließ sich etwas nicht prüfen: Bitte an einem Handy nachsehen. Sagt Windows auf Dauer
nichts zur Freigabe und geht die Seite am Handy auf, kannst du das bei "Handys freigeben" mit "Bestätigen…" festhalten und dort auch
zurücknehmen. Am Tag nach der Prüfung fragt das Programm vor dem Stoppen, ob sie heute weitergeht. Es zählt auch
andere Termine von heute und gestern in der Web-Version. Läuft an diesen Tagen noch eine ältere Web-Version, rät es vom
Aktualisieren ab; unter "Mehr" geht es trotzdem. Bevor du das
Programm deinstallierst, entferne dort die Web-Version und sperre den Zugriff. Podman und WSL bleiben installiert; brauchst du sie nicht
mehr, entfernst du sie in Windows unter "Einstellungen", "Apps".</p>
<p>Mit "Ich habe einen eigenen Server" richtest du stattdessen einmal "Web-Verbindung…" ein, der Rest ist gleich. Beide Verbindungen bleiben
getrennt gespeichert; veröffentlicht und geholt wird immer dort, wo du gerade bist.</p>

<h3 id="rangliste">Rangliste</h3>
<p>Zeigt je Prüfung eine Tabelle mit Platz, Punkten und Wertnote. "Zwischenstand" oder "vollständig" sagt, ob noch
Ergebnisse fehlen; "Fehlt noch" nennt die offenen Starts, "Eintragen" führt dorthin. Das Suchfeld findet Name, Hund
oder Startnummer, daneben wählst du eine Prüfung; ein Klick auf eine Spaltenüberschrift
sortiert die Tabelle. "Bewertungsbogen (PDF)…" (auch per Rechtsklick) erzeugt den Bogen der markierten
Zeile. "Nicht bestanden" wird rot markiert und erhält keine
Platzzahl, zählt aber bei den Startern mit. "Weitere Aktionen" → "Auswertung neu berechnen" aktualisiert die
Anzeige. "Alle drucken (PDF)…" speichert die Rangliste als PDF; ist eine Prüfung gewählt, heißt der Knopf
z. B. "DK LK 1 drucken (PDF)…" und druckt nur diese (die Suche ändert daran nichts). Sind mehrere punktgleich auf Platz 1, steht dort "Stechen offen": nach dem
Stechen mit "Stechen-Sieger festlegen…" den Sieger wählen - er wird 1., die anderen 2.
Für Prüfungen ab dem {STICHTAG} (neue Prüfungsordnung) entfällt das Stechen: Bei gleicher
Punktzahl entscheidet auf jedem Platz die höhere Suchleistung (beim Dreikampf die Summe der drei
Suchleistungen), ein Hinweis unter der Tabelle erklärt die Reihenfolge. Sind auch die
Suchpunkte gleich, teilen sich die Teams den Platz (der Hinweis nennt jeden geteilten Platz,
ebenso die Rangliste als PDF). Der Knopf
"Stechen-Sieger festlegen…" fehlt dann.</p>

<h3 id="bedarf">Richter &amp; Behältnisse</h3>
<p>Starts je Art/Leistungsklasse und Disziplin, die Zahl der einzelnen Suchen und die
mindestens nötigen Richter (1 ED = 1 Suche, 1 DK = 3 Suchen, höchstens 36 Suchen je
Richter; mehr Richter dürfen es immer sein). Hat eine Art mit Leistungsklasse weniger als 8 Starts
(Prüfungsordnung), steht ein Hinweis darunter (kein Verbot, das Programm sperrt nichts). </p>
<p><b>Vorgeschlagene Anzahl Behältnisse:</b> eine Zahl je Klasse für alle Starts mit Behältnisstrecke
(ED Behältnisstrecke + DK). Leere Behältnisse einmal je Klasse, dazu für jeden Start eines mit
Gegenstand. LK 3 steht als Spanne da, weil die Zahl davon abhängt, wo die Verleitung liegt:
"in vorhandenen Behältnissen", "separat, gleiche Suchgegenstände" oder "separat, unterschiedliche
Suchgegenstände". Bis {BIS_ALT} ist das ein Behältnis, ab der neuen Prüfungsordnung (Prüfungsdatum ab {STICHTAG})
sind es drei. Die materialähnlichen Gegenstände richten sich nach dem Suchgegenstand. Bei unterschiedlichen
Suchgegenständen braucht jeder Start eigene. Ob sie in zusätzlichen Behältnissen bereitliegen, bitte mit dem
Richter klären. "So wird gerechnet" klappt die Aufschlüsselung auf; ganz unten steht klein die Zahl
für alle Klassen zusammen. Dasselbe steht
in der Richter-Bedarf-PDF, die du mit "Richter-Bedarf (PDF)…" gleich hier erzeugst.</p>

<h3 id="abrechnung">Richter abrechnen</h3>
<p>Rechnet die Vergütung der Leistungsrichter (Richter 1-5 aus den Termindaten, nur
mit eingetragenem Namen) ab: Fahrtkosten = Kilometer (Gesamtstrecke Hin und zurück) mal Satz je
Kilometer, dazu die Tagespauschale. Standard sind 0,35 € je km und 50,00 € Tagespauschale; beide
Werte lassen sich mit "Sätze ändern…" für den Termin ändern. In jeder Zeile stehen sie vorbelegt und lassen sich
dort für diesen Richter überschreiben. Kilometer dürfen mit Tausenderpunkt stehen (1.234 =
1234). Die Eingaben werden beim Verlassen des Felds gespeichert. "Übersicht als PDF…" erzeugt die
Gesamtübersicht, "Als CSV speichern…" eine Liste (eine Zeile je Richter, Art "Ausgabe") für ein
Vereinstool mit Ein- und Ausgaben, der Knopf "Quittung…" in der Zeile eine Quittung für genau diesen Richter zum
Unterschreiben. "Ablageort öffnen" zeigt den Ordner der PDFs.</p>

<h3 id="checkliste">Checkliste</h3>
<p>Die Checkliste zum Prüfungstermin: der Ablauf von "Wochen vorher" bis
"Zum Schluss" in einzelnen Schritten zum Abhaken. Beim ersten Öffnen beginnt sie bei der Kategorie, die zum
Prüfungsdatum passt, am Prüfungstag also bei "Am Prüfungstag". Ist davor noch etwas offen, steht oben z. B. "Weiter oben
sind noch 3 Punkte offen"; ein Klick führt dorthin. Die Kategorien lassen sich auf- und zuklappen; ist alles darin
erledigt, sind sie beim Öffnen zugeklappt. Die Haken werden sofort je Termin gespeichert. Hast du zu einem Punkt den Ausdruck, die
Abrechnung bzw. eine Quittung oder die Datensicherung erstellt, steht dort "heute erstellt, bitte abhaken" bzw. der Tag; abgehakt wird nur von Hand.
"Mehr" → "Alle Haken entfernen" setzt sie (nach Rückfrage) zurück. Über "Liste anpassen" legst du mit "Punkt
hinzufügen…" (in jeder Kategorie) und "Kategorie hinzufügen…" eigene Punkte und Kategorien an; "Löschen"
bzw. "Kategorie löschen" entfernt sie wieder. "Fertig" beendet das Anpassen. Eigene Kategorien und Punkte werden beim Anlegen eines neuen
Termins aus dem letzten Termin vorgeschlagen, die Haken nicht. Vorgegebene Punkte und Kategorien, die du nicht
brauchst, blendest du dort mit "Ausblenden" bzw. "Kategorie ausblenden" für diesen Termin aus (sie zählen dann nicht
mit); "Mehr" → "Ausgeblendetes zeigen" holt alles zurück. Auch das Ausblenden wird für einen neuen Termin vorgeschlagen.
"Drucken (PDF)…" speichert die Liste mit dem aktuellen Stand der Haken.</p>

<h3 id="termindaten">Termindaten</h3>
<p>"Veranstaltungsdaten bearbeiten…" ändert Verein/Ort/Datum sowie Vereins-Nr.,
Prüfungsnummer, Richter 1-5, Prüfungsleiter und Prüfungsgebühr ED/DK nachträglich –
diese Angaben stehen oft erst kurz vor dem Prüfungstag fest und erscheinen im Kopf der
Statistik-PDF bzw. in der Übersicht für Prüfungsleitung (siehe "Ausdrucke").
Verband, Meldestelle und die angebotenen Prüfungen bestimmen Kopf und Ankreuzfelder des
Anmeldeformulars. Bevor das Fenster geänderte Angaben verwirft, fragt es nach.</p>

<h3 id="ausdrucke">Ausdrucke</h3>
<p>Jede Zeile nennt einen Ausdruck und wozu er dient, "Erstellen" daneben erzeugt ihn; Einzelheiten zeigt der
Hinweis, wenn die Maus kurz auf der Zeile bleibt. Alle PDF-Ausgaben an einer Stelle: ausfüllbares Anmeldeformular (siehe
"Meldungen einlesen"), Ergebnisliste, leere Ergebnisliste zum Ausfüllen,
Etiketten, Statistik, Übersicht für Prüfungsleitung, Chipnummernliste (mit Kästchen „Geprüft“ zum Abhaken), Abrechnung der Leistungsrichter,
Checkliste, Richter-Bedarf, Zeitplan sowie
alle Bewertungsbögen gesammelt. Vor Ausdrucken mit Ergebnissen fragt das Programm, ob es noch nicht gespeicherte
Eingaben erst speichern soll. Fehlen für Ergebnisliste oder Etiketten noch Ergebnisse, auch halb ausgefüllte, nennt es
vorher die Starts, bei der Ergebnisliste auch ein offenes Stechen; du kannst trotzdem erstellen. In der
Ergebnisliste steht dann oben "Zwischenstand" mit der Zahl der fehlenden Ergebnisse.
"Teilnehmerliste (CSV)" speichert alle Teilnehmer
mit Stammdaten (öffnet sich in Excel, lässt sich auch wieder einlesen). PDFs landen standardmäßig im
Ordner "Ausdrucke" des Termins; nach dem Speichern zeigt ein Fenster, wo die Datei liegt.
"Ablageort öffnen" zeigt den Ordner im Dateimanager (Explorer bzw. Finder) – alle Exporte (auch im Zeitplan) teilen
sich denselben Speicherort. Mit dem Haken "Dateien ohne Nachfrage im Ablageort speichern" entfällt die Frage
nach dem Speicherort in allen Ansichten; eine vorhandene Datei wird nie überschrieben, sondern bekommt " (2)"
im Namen.</p>

<h3 id="sicherung">Datensicherung</h3>
<p>Sichert bzw. liest ALLE Termine aus dem gemeinsamen Termine-Ordner als eine Sicherungsdatei
– nicht nur den gerade geöffneten Termin. "Sicherung erstellen…" fragt zunächst,
ob die Datei mit einem Passwort geschützt werden soll (freiwillig; dann wird sie
verschlüsselt), danach den Speicherort. Sind unter "Ergebnisse eintragen" noch Eingaben nicht gespeichert, fragt
das Programm vorher, ob es sie speichern soll; sonst fehlen sie in der Sicherung. Auch Ergebnisse der Richter, die noch nicht
geholt sind, sind nicht darin; weiß das Programm davon, steht es in der Ansicht und im Fenster. "Unklar" heißt dort: Im Web steht etwas anderes als in deiner Datei, oder in ihr fehlt etwas davon, zum Beispiel ein gelöschter Teilnehmer. Die Frage beim Stoppen nennt es. "Sicherung wiederherstellen…" fragt bei Bedarf nach dem
Passwort und bei jedem bereits vorhandenen Termin, ob überschrieben, als Kopie
importiert oder übersprungen werden soll; dabei steht, was beim Überschreiben wegfiele
und welche Fassung vermutlich neuer ist oder dass es unklar ist. Vor dem Überschreiben hebt das Programm den vorhandenen
Termin immer als Kopie im Ordner "Auto-Sicherung" auf (Name mit "_vor-Ueberschreiben"); ohne Kopie wird nichts
überschrieben. Es bleiben die letzten fünf verschiedenen Stände. Wurde das Programm dabei beendet (z. B. Stromausfall) und fehlt
der Termin danach oder ist er nicht lesbar, weist das Startfenster auf die Kopie hin; "Kopie übernehmen" stellt sie wieder in die
Liste, ohne etwas zu überschreiben. Öffnen lässt sich eine Kopie in der Terminübersicht über
"Andere Termin-Datei öffnen…". Am Ende nennt ein Bericht jeden Termin und seine Kopie.
Eine Kopie trägt in der Terminübersicht und in der Seitenleiste den Zusatz "Kopie vom …" mit dem Zeitpunkt der Sicherung
(steht dort keine Zeit: "Kopie aus einer Sicherung").
Denselben Knopf gibt es im Startfenster, auch wenn noch kein Termin da ist.
Den geöffneten Termin kann man nicht überschreiben: dafür erst einen anderen Termin öffnen oder das Programm neu
starten, dann noch einmal wiederherstellen. In der Sicherung sind alle Termine mit Teilnehmern, Zeitplan, Ergebnissen und Abrechnung, nicht aber
deine Ausdrucke (PDF) und die Einstellungen des Programms. "Passwort anzeigen" macht ein eingetipptes Passwort sichtbar.
Wer ein Passwort vergibt: Ein vergessenes Passwort
lässt sich nicht wiederherstellen – gut aufbewahren.</p>
<p>Als Speicherort am besten einen USB-Stick oder ein anderes Laufwerk wählen und den Stick
getrennt vom Rechner aufbewahren – eine Sicherung auf demselben Rechner hilft nicht, wenn
dieser ausfällt.</p>
<p>Zusätzlich legt das Programm beim Öffnen und beim Beenden eines Termins selbst eine Kopie im Ordner
"Auto-Sicherung" neben dem Termine-Ordner ab (je Termin die letzten zehn). Sie ersetzt die Sicherung
nicht und enthält alle Teilnehmerdaten unverschlüsselt; der Ordner darf von Hand geleert werden.
Gelöschte Teilnehmer holt der Knopf "Aus Sicherung holen…" unter "Teilnehmer" aus diesen Kopien zurück
(auch nach dem Beenden); vor jedem Löschen entsteht eine Kopie, wenn der Schalter in den "Einstellungen" an ist.
Der Knopf zeigt bei eingeschaltetem Schalter diese Kopien vor dem Löschen, bei ausgeschaltetem die normalen, dazu immer die
Kopien vor dem Überschreiben.
"Ergebnisse wiederherstellen…" (hier unter "Datensicherung") zeigt alle Kopien des
geöffneten Termins und setzt per Haken einzelne Ergebniswerte (eine Disziplin, Disqualifiziert, Abbruch,
Stechen-Sieger) auf den Stand der Kopie zurück; die jetzigen Werte werden dabei überschrieben. Das geht nur bei eindeutig
demselben Start (Team, Prüfung und LK); andere Ergebnisse der Kopie stehen als "Nicht zuzuordnen" mit ihren Punkten darunter.
Passen Verein oder Datum einer Kopie nicht zum Termin, steht das in der Liste ("Verein/Datum weichen ab"),
die Kopie wird nie vorgewählt, und beim Übernehmen fragt das Programm nach (so auch bei "Aus Sicherung holen…").
Liegt ein Termin auf einem Wechseldatenträger (USB-Stick, SD-Karte) oder Netzlaufwerk, weist das Programm
beim Start und beim Terminwechsel darauf hin, ihn nicht abzuziehen. Externe USB-Festplatten meldet Windows
als feste Platte, dafür erscheint kein Hinweis.</p>

<h3>Versionsanzeige</h3>
<p>Unter "Einstellungen" steht die installierte Version. "Version, Lizenzen und Diagnose…" öffnet
das Fenster "Version", "Nach Updates suchen…" öffnet es und sucht gleich. "Nach
Updates suchen" prüft dort per Klick automatisch (über GitHub), ob eine neuere Version
veröffentlicht wurde, und zeigt bei Bedarf einen Download-Button an – dafür wird kurz
eine Internetverbindung gebraucht, ohne Internet erscheint stattdessen ein entsprechender
Hinweis. Eine automatische Prüfung im Hintergrund beim Programmstart ist bewusst nicht
eingebaut.</p>
<p>Nur für eine Fehlermeldung (Bereich "Für Fehlermeldungen"): "Diagnose kopieren" legt Version, System und das Ende des
Absturzprotokolls in die Zwischenablage (dein Benutzername wird dabei ersetzt; vor dem
Einfügen kurz prüfen, ob Teilnehmerdaten darin stehen). "Protokoll-Ordner öffnen" zeigt die
Datei. Bei einem unerwarteten Fehler erscheint ein Fenster mit denselben Möglichkeiten.</p>

<h3 id="hilfe">Diese Hilfe</h3>
<p>"Hilfe" links unten öffnet die Hilfe als Ansicht, F1 (am Mac Cmd+?) in einem eigenen Fenster neben der
Arbeit - beides beim Abschnitt der Ansicht, in der du gerade bist. "PO Stand" nennt die Prüfungsordnung, die
für den Termin gilt. Oben im Suchfeld ein Wort eingeben (Strg+F springt dorthin): Gesucht wird
nach ganzen Wörtern und Wortanfängen, "USB" findet also "USB-Stick". Erst wenn es so nichts
gibt, zählen auch Stellen mitten im Wort. Alle Treffer werden orange markiert, Enter oder
"Weiter" springt zum nächsten. Gibt es keinen, bleibt die Seite stehen, und unter dem Suchfeld steht ein Vorschlag.</p>

<h3>Tastenkürzel</h3>
<p><b>Überall:</b> F1 (am Mac Cmd+?) – Hilfe zur aktuellen Ansicht. In der Hilfe: Strg+F
(am Mac Cmd+F) – ins Suchfeld.</p>
<p><b>Hauptfenster:</b> Strg+N legt einen Teilnehmer an (springt zu "Teilnehmer"), Strg+F springt ins
Suchfeld der Ansicht (im Startbildschirm in die Terminsuche), Strg+1 bis Strg+9 öffnen die ersten neun
Ansichten von oben (Strg+1 Überblick bis Strg+9 Richter am Handy), Strg+Tab bzw. Strg+Umschalt+Tab die nächste
bzw. vorige.</p>
<p><b>Teilnehmer:</b> Strg-Klick bzw. Umschalt-Klick markiert mehrere Zeilen, Strg+A alle
sichtbaren. Entf löscht die markierten Teilnehmer (nach Rückfrage), Strg+Z macht das (oder das
Vergeben, Tauschen bzw. Zurücksetzen der Startnummern) rückgängig, immer nur den letzten davon. Hast du nach dem Löschen etwas anderes geändert, fragt es vorher; geht nichts
zurück, steht der Grund unten. Enter, F2 oder Doppelklick
auf eine Zeile öffnet "Bearbeiten…". Im Suchfeld führen Enter und Pfeil runter in die Liste, Esc leert es. Im Fenster des Teilnehmers speichert
Strg+S (am Mac Cmd+S) wie der Knopf "Speichern", in den Veranstaltungsdaten wie "OK".</p>
<p><b>Zeitplan:</b> Strg+Z nimmt den letzten Schritt zurück. Beim Ziehen eines Blocks bricht Esc ab.</p>
<p><b>Ergebnisse eintragen:</b> Enter im Suchfeld öffnet das erste leere Punktefeld des gefundenen Starts,
bei einem zu hohen Wert zuerst dieses; ist das Suchfeld leer, das erste offene Feld der gezeigten Liste. Esc leert
das Suchfeld. Zelle
markieren und die Zahl tippen – sie ersetzt den Wert; F2 oder Doppelklick ändert ihn. Enter übernimmt und geht ins
nächste Punktefeld, nach dem letzten zurück ins Suchfeld; Esc verwirft die Eingabe. Strg+Z nimmt die letzte noch
nicht gespeicherte Eingabe zurück.
Tab bzw. Umschalt+Tab springt zur nächsten bzw. vorigen Eingabe. Leertaste oder Enter klappt
bei "Disqualifiziert" und bei "Abbruch" die Auswahlliste auf. Entf bzw. die Rücktaste
leert die Zelle oder nimmt die Disqualifikation bzw. den Abbruch zurück. Strg+S (am Mac Cmd+S) speichert alle
Ergebnisse.</p>
<p>In Rückfragen wählt Enter die vorgegebene Antwort (bei allem, was Daten ändert, "Nein"),
Esc bricht ab.</p>

<h3 id="einstellungen">Einstellungen</h3>
<p>"Einstellungen" steht links unten im Hauptfenster und oben im Startbildschirm. Unter "Design" wählst du Schiefer (Standard: ruhiges Grau-Grün, gut lesbar auch bei
hellem Licht), Dunkel oder Hoher Kontrast. Die Wahl wirkt sofort und wird gespeichert; noch nicht
gespeicherte Ergebnisse bleiben dabei erhalten. Noch nicht gespeicherte Zeilen sind gelb
hinterlegt (im Design Dunkel ocker). Im Design Dunkel bleibt das Fenster des Systems zum Öffnen/Speichern von Dateien unter
Windows hell.</p>
<p>Unter "Schriftgröße" stellst du die Schrift im ganzen Programm auf "Groß" oder "Sehr groß". Mit
"Zeilen" → "Kompakt" passen mehr Zeilen in die Tabellen, bei gleicher Schrift; dasselbe schaltet unter
"Teilnehmer" → "Weitere Aktionen" der Eintrag "Kompakte Zeilen" um.</p>
<p>Oben in der dunklen Leiste links stehen Verein, Datum und Ort des geöffneten
Termins. Steht hinter einer kurzen grauen Erklärung ein Fragezeichen-Symbol, erscheint der
ausführliche Text, wenn du die Maus darüber hältst.</p>

<p>Dazu gibt es zwei Schalter. Beide werden gespeichert und gelten beim nächsten Start weiter:</p>
<ul>
<li><b>Vor dem Löschen von Teilnehmern eine Sicherung anlegen</b> (Standard: an): Vor jedem Löschen
entsteht eine Kopie des Termins im Ordner "Auto-Sicherung" (getrennt von den normalen Kopien, die letzten
fünf je Termin; normales Starten und Beenden verdrängt sie nicht). Daraus holt "Aus Sicherung holen…" unter
"Teilnehmer" gelöschte Teilnehmer zurück, auch nach dem Beenden des Programms.</li>
<li><b>Dateien ohne Nachfrage im Ablageort speichern</b> (Standard: an): Alle PDFs und Dateien
landen mit dem vorgeschlagenen Namen im Ablageort, ohne nach dem Speicherort zu fragen. Dieselbe
Einstellung steht auch als Haken unter "Ausdrucke".</li>
</ul>
<p>Unabhängig davon fragt das Programm beim Beenden und beim Terminwechsel nach, wenn gerade Teilnehmer gelöscht wurden und
"Löschen rückgängig" das noch zurücknehmen könnte.</p>

<h3>Ausführliches Handbuch</h3>
<p>Ein ausführliches Benutzerhandbuch mit Screenshots (auch als PDF zum Ausdrucken) steht auf
der Projektseite bei GitHub (github.com/mbruver-source/SHS, Datei docs/HANDBUCH.md). Dort
kannst du über "Issues" auch Fehler melden oder Wünsche äußern – am besten mit der
Diagnose aus dem Fenster "Version" (siehe oben).</p>
"""
# QS 16.12.2026: Datumsangaben zur neuen PO kommen aus dem Stichtag in shs_core, nicht fest aus dem Text.
_HILFE_HTML = _HILFE_HTML.replace("{STICHTAG}", po_stichtag_text()).replace("{BIS_ALT}", po_stichtag_text(-1))


#: Beginn der bisherigen VDH-Prüfungsordnung Spürhundesport (gilt bis zum Tag vor PO_2027_STICHTAG).
PO_BISHER_GUELTIG_AB = datetime.date(2022, 7, 1)


#: UX-Test 2026-12, A10 (Marco 16.12.2026): „PO Stand“ beantwortete nicht „Was ändert sich?“. Die
#: wichtigsten Änderungen der VDH PO-SHS (Abschnittsnummern der PO in Klammern, Inhalt abgeglichen mit
#: PO_01012027.md), im Fenster „Hilfe → PO Stand“ und im gleichnamigen Abschnitt der Hilfe.
PO_2027_AENDERUNGEN_HTML = (
    f"<p><b>Was ist ab {po_stichtag_text()} anders?</b></p><ul>"
    "<li>Je Hund bis zu zwei verschiedene Einzeldisziplinen oder ein Dreikampf, keine Mischung (6.1).</li>"
    "<li>Ein Hund wird an einem Prüfungstag nur von einem Hundeführer vorgeführt (6.1).</li>"
    "<li>Eine Disqualifikation gilt für alle Starts des Hundes an diesem Prüfungstag, wegen unsportlichen "
    "Verhaltens für alle Starts des Hundeführers (13).</li>"
    "<li>Ein Abbruch endet immer mit einer Teilbewertung der bis dahin erbrachten Leistung (14).</li>"
    "<li>Kein Stechen mehr: Bei gleicher Endpunktzahl entscheiden die Suchpunkte (15.3).</li>"
    "<li>Freitagsprüfungen nur zusammen mit Samstag, Beginn frühestens 12:00 Uhr, halbe Teilnehmerzahl "
    "(8.2).</li>"
    "<li>Ummeldung in eine andere Leistungsklasse bis spätestens 6 Tage vor der Prüfung (6.1).</li>"
    "<li>Neue Verleitungen und materialähnliche Gegenstände je Disziplin und Leistungsklasse, keine "
    "Futterverleitungen mehr (12).</li></ul>"
    "<p>Einzelheiten stehen im Handbuch bei den jeweiligen Kapiteln (Suche nach „2027“).</p>"
)


def _po_stand_html(neue_po: bool | None, datum_unlesbar: bool = False) -> str:
    """Abschnitt „PO Stand“ ganz oben in der Hilfe (Marco 15.12.2026), seit A10 mit den Änderungen."""
    return f"<h3>PO Stand</h3>\n<p>{_po_stand_text(neue_po, datum_unlesbar)}</p>\n{PO_2027_AENDERUNGEN_HTML}\n\n"


def po_stand_zeigen(parent, neue_po: bool | None, datum_unlesbar: bool = False) -> int:
    """Knopf „PO Stand“ (Marco 16.12.2026): Der Abschnitt in der Hilfe war nicht zu sehen, weil
    die Hilfe beim Abschnitt der aktuellen Ansicht öffnet. Zeigt dieselbe Angabe in einem kleinen Fenster, darunter die
    wichtigsten Änderungen ab 2027 (A10)."""
    meldung = QMessageBox(QMessageBox.Warning if datum_unlesbar else QMessageBox.Information, "PO Stand",
                          _po_stand_text(neue_po, datum_unlesbar) + PO_2027_AENDERUNGEN_HTML,
                          QMessageBox.Ok, parent)
    meldung.setTextFormat(Qt.RichText)
    return _ausfuehren(meldung)


#: Funktionstest 16.12.2026 (N1): Termine alter Versionen können ein Datum enthalten, das nicht lesbar ist.
PO_STAND_DATUM_UNLESBAR = ("<b>Das Prüfungsdatum dieses Termins ist nicht lesbar.</b> Bitte unter "
                           "„Termindaten“ → „Veranstaltungsdaten bearbeiten…“ das Datum neu eintragen.")


def _po_stand_text(neue_po: bool | None, datum_unlesbar: bool = False) -> str:
    """Die Prüfungsordnung, die für den geöffneten Termin gilt (maßgeblich ist sein Prüfungsdatum). Ohne
    Termin (None) stehen beide Fassungen mit ihrem Gültigkeitszeitraum da. Ist das Datum eingetragen, aber
    nicht lesbar, steht davor ein Hinweis (der Termin wird dann nach der bisherigen Fassung gewertet)."""
    if datum_unlesbar and neue_po is not None:
        return PO_STAND_DATUM_UNLESBAR + "<br>" + _po_stand_text(neue_po)
    ab_neu = po_stichtag_text()
    bis_alt = po_stichtag_text(-1)
    neu = f"VDH-Prüfungsordnung Spürhundsport (VDH PO-SHS), gültig ab {ab_neu}"
    alt = (f"VDH-Prüfungsordnung Spürhundesport, gültig ab {PO_BISHER_GUELTIG_AB.strftime('%d.%m.%Y')} "
           f"bis {bis_alt}")
    if neue_po is None:
        text = (f"Prüfungen bis {bis_alt}: {alt}.<br>Prüfungen ab {ab_neu}: {neu}.<br>"
                "Maßgeblich ist das Prüfungsdatum des Termins.")
    elif neue_po:
        text = f"Für diesen Termin gilt die {neu}."
    else:
        text = (f"Für diesen Termin gilt die {alt}. Termine ohne lesbares Datum werden nach dieser "
                "Fassung gewertet.")
    return text


def _hilfe_mit_po_stand(neue_po: bool | None) -> str:
    """_HILFE_HTML mit dem Abschnitt „PO Stand“ vor der ersten Zwischenüberschrift."""
    erster = _HILFE_HTML.index("<h3>")
    return _HILFE_HTML[:erster] + _po_stand_html(neue_po) + _HILFE_HTML[erster:]


#: Zwischenüberschrift der Hilfe: Schlüssel der Ansicht (leer bei allgemeinen Abschnitten) und Titel.
_UEBERSCHRIFT = re.compile(r'<h3(?: id="([a-z_]+)")?>(.*?)</h3>')


def _hilfe_mit_inhaltsverzeichnis(html: str) -> str:
    """UX-Test 03.11.2026, X14: Die Hilfe war eine lange Textwand. Vor den ersten Abschnitt
    kommt ein Inhaltsverzeichnis mit Sprungmarken auf jede Zwischenüberschrift (h3)."""
    titel = [text for _schluessel, text in _UEBERSCHRIFT.findall(html)]
    if not titel:
        return html
    nummern = iter(range(len(titel)))
    html = _UEBERSCHRIFT.sub(
        lambda m: f'<h3><a name="abschnitt{next(nummern)}"></a>{m.group(2)}</h3>', html)
    verzeichnis = "<p><b>Inhalt:</b> " + " · ".join(
        f'<a href="#abschnitt{nummer}">{text}</a>' for nummer, text in enumerate(titel)
    ) + "</p>"
    erster = html.index("<h3>")
    return html[:erster] + verzeichnis + html[erster:]


def _hilfe_anker(abschnitt: str, html: str = _HILFE_HTML) -> str | None:
    """Sprungmarke („abschnittN“, siehe _hilfe_mit_inhaltsverzeichnis) des Abschnitts zum Schlüssel
    einer Ansicht („zeitplan“), sonst der allgemeinen Zwischenüberschrift „Tastenkürzel“ usw. in
    `html` - oder None."""
    ueberschriften = _UEBERSCHRIFT.findall(html)
    for nummer, (schluessel, titel) in enumerate(ueberschriften):
        if abschnitt in (schluessel, titel):
            return f"abschnitt{nummer}"
    return None


#: UX-Test 2026-12, B9d: Wörter, die die Hilfe-Suche gleich behandelt („anderen PC“ fand nichts, die
#: Hilfe sagt „Rechner“).
_GLEICHE_SUCHWOERTER = ("PC", "Computer", "Rechner")

#: Grund des gezeigten Treffers (Schrift weiß), dunkler als das Orange der übrigen; hebt sich in allen Designs ab.
TREFFER_GRUND = "#c2410c"


def _such_muster(suchtext: str) -> str:
    """Suchtext als Muster für QRegularExpression: wörtlich, nur PC, Computer und Rechner stehen jeweils
    für alle drei."""
    gruppe = "(?:" + "|".join(_GLEICHE_SUCHWOERTER) + ")"
    teile = re.split(r"\b(" + "|".join(_GLEICHE_SUCHWOERTER) + r")\b", suchtext, flags=re.IGNORECASE)
    return "".join(gruppe if i % 2 else QRegularExpression.escape(teil) for i, teil in enumerate(teile))


class HilfeAnzeige(QWidget):
    """Bedienungshilfe mit Suchfeld - ein Abschnitt je Ansicht (siehe _HILFE_HTML oben), im Fenster
    (HilfeDialog) und als Ansicht (HilfeAnsicht). Das Suchfeld oben markiert alle Treffer und
    springt mit Enter bzw. „Weiter“ zum nächsten (UX-Test 2026-11, T8). Gesucht wird zuerst nach
    ganzen Wörtern und Wortanfängen („USB“ fand sonst „ausbalancierten“, N6). „PO Stand“ zeigt die
    Prüfungsordnung des offenen Termins (stand_setzen; ohne Termin beide Fassungen)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.anzeige = QTextBrowser()
        self.anzeige.setObjectName("leseText")  # Rahmen nur bei Tastaturfokus, die Karte grenzt schon ab
        self.anzeige.setOpenExternalLinks(False)
        # Der gezeigte Treffer ist die Auswahl des Textcursors und liegt über der orangen Markierung - in der
        # blassen Auswahlfarbe des Designs war er nicht zu sehen (UX-Test 12/2026, B7).
        palette = self.anzeige.palette()
        palette.setColor(QPalette.Highlight, QColor(TREFFER_GRUND))
        palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
        self.anzeige.setPalette(palette)

        self._muster: QRegularExpression | None = None  # Suchmuster der aktuellen Treffer
        self.suchfeld = QLineEdit()
        self.suchfeld.setPlaceholderText("In der Hilfe suchen, z. B. „Startnummer“ oder „Pause“")
        self.suchfeld.setClearButtonEnabled(True)
        self.suchfeld.textChanged.connect(self._treffer_markieren)
        self.suchfeld.returnPressed.connect(self.weitersuchen)
        # Namen für Bildschirmleser (Barrierefreiheit): Feld und Anzeige haben keinen eigenen Text.
        self.suchfeld.setAccessibleName("In der Hilfe suchen")
        self.anzeige.setAccessibleName("Hilfetext")
        weiter_btn = QPushButton("Weiter")
        weiter_btn.clicked.connect(self.weitersuchen)
        self.treffer_label = QLabel("")
        such_zeile = QHBoxLayout()
        such_zeile.addWidget(self.suchfeld, 1)
        such_zeile.addWidget(weiter_btn)
        such_zeile.addWidget(self.treffer_label)
        self.po_stand_btn = QPushButton("PO Stand")
        self.po_stand_btn.setToolTip("Zeigt, welche Prüfungsordnung gilt, und was sich ab 2027 ändert")
        self.po_stand_btn.clicked.connect(self._po_stand_zeigen)
        such_zeile.addWidget(self.po_stand_btn)

        such_zeile.setSpacing(8)
        self.kein_treffer = UmbruchLabel()  # reiner Text (S-1): nennt das eingetippte Wort
        self.kein_treffer.hide()
        self._lesestelle = (0, 0)  # Rollstand und Textcursor vor der Suche, siehe _lesestelle_merken
        self._treffer_rollstand: int | None = None
        karte = Karte()
        karte.inhalt.setContentsMargins(12, 8, 6, 8)
        karte.inhalt.addWidget(self.anzeige)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addLayout(such_zeile)
        layout.addWidget(self.kein_treffer)
        layout.addWidget(karte, 1)
        self.stand_setzen(None)

    def stand_setzen(self, neue_po: bool | None, datum_unlesbar: bool = False) -> None:
        """„PO Stand“ (Marco 15.12.2026): neue_po aus dem Datum des offenen Termins, None ohne Termin."""
        self._neue_po = neue_po
        self._datum_unlesbar = datum_unlesbar
        self._html = _hilfe_mit_po_stand(neue_po)
        self.anzeige.setHtml(_hilfe_mit_inhaltsverzeichnis(self._html))
        if self.suchfeld.text():
            self._treffer_markieren(self.suchfeld.text())  # setHtml verwirft die Markierungen

    def changeEvent(self, event) -> None:  # noqa: N802
        # Kommt auch in verborgenen Ansichten und Fenstern an, anders als `darstellung_geaendert`.
        if event.type() == QEvent.PaletteChange and hasattr(self, "_html"):
            self._verweise_faerben()
        super().changeEvent(event)

    def _verweise_faerben(self) -> None:
        """Gibt den Verweisen nach einem Designwechsel die neue Farbe; setHtml hatte die alte fest in den Text
        geschrieben. Nur das Format ändert sich: Rollposition, Suchtreffer und Markierung bleiben."""
        farbe = QApplication.palette().link().color()
        dokument = self.anzeige.document()
        stellen = []
        block = dokument.begin()
        while block.isValid():
            for abschnitt in block:
                stueck = abschnitt.fragment()
                if stueck.charFormat().anchorHref() and stueck.charFormat().foreground().color() != farbe:
                    stellen.append((stueck.position(), stueck.length()))
            block = block.next()
        neu = QTextCharFormat()
        neu.setForeground(farbe)
        for position, laenge in stellen:
            cursor = QTextCursor(dokument)
            cursor.setPosition(position)
            cursor.setPosition(position + laenge, QTextCursor.KeepAnchor)
            cursor.mergeCharFormat(neu)

    def zum_abschnitt(self, abschnitt: str) -> None:
        """Springt an den Abschnitt einer Ansicht (Schlüssel) oder eine Zwischenüberschrift."""
        anker = _hilfe_anker(abschnitt, self._html)
        if anker is not None:
            # Erst nach dem Layout springen - vorher kennt der Browser seine Höhe nicht.
            QTimer.singleShot(0, self, lambda: self.anzeige.scrollToAnchor(anker))

    def _po_stand_zeigen(self) -> None:
        po_stand_zeigen(self, self._neue_po, self._datum_unlesbar)

    def _fundstellen(self, muster: QRegularExpression) -> list[QTextCursor]:
        """Alle Treffer von `muster` im Hilfetext, in Textreihenfolge."""
        fundstellen = []
        cursor = self.anzeige.document().find(muster)
        while not cursor.isNull():
            fundstellen.append(cursor)
            cursor = self.anzeige.document().find(muster, cursor)
        return fundstellen

    def _lesestelle_merken(self) -> None:
        """Merkt die Stelle, die gerade gelesen wird - aber nicht die, zu der nur die Suche gerollt hat."""
        stand = self.anzeige.verticalScrollBar().value()
        if stand != self._treffer_rollstand:
            self._lesestelle = (stand, self.anzeige.textCursor().selectionStart())
        self._treffer_rollstand = None

    def _nichts_gefunden(self, suchtext: str) -> None:
        """Zurück zur gelesenen Stelle, ohne Markierung (UX-Test 12/2026, G7): Beim Tippen hatten schon die ersten
        Buchstaben woanders hingeführt. Darüber steht, was man tun kann."""
        stand, stelle = self._lesestelle
        cursor = self.anzeige.textCursor()
        cursor.setPosition(min(stelle, max(0, self.anzeige.document().characterCount() - 1)))
        self.anzeige.setTextCursor(cursor)
        self.anzeige.verticalScrollBar().setValue(stand)
        self._treffer_rollstand = self.anzeige.verticalScrollBar().value()
        woerter = sorted(re.findall(r"\w{3,}", suchtext), key=len, reverse=True)
        optionen = QRegularExpression.CaseInsensitiveOption | QRegularExpression.UseUnicodePropertiesOption
        einzeln = next((w for w in woerter if w != suchtext and not self.anzeige.document().find(
            QRegularExpression(rf"(?<!\w){_such_muster(w)}", optionen)).isNull()), None)
        gesucht = suchtext if len(suchtext) <= 40 else suchtext[:39] + "…"
        self.kein_treffer.setText(f"Nichts gefunden zu „{gesucht}“. " + (
            f"Suche nur nach einem Wort, z. B. „{einzeln}“." if einzeln
            else "Versuche ein kürzeres oder anderes Wort, oder schau oben in der Hilfe unter „Inhalt“."))

    def _treffer_markieren(self, text: str) -> None:
        self._lesestelle_merken()
        self._muster = None
        fundstellen = []
        wortteile = False
        suchtext = text.strip()
        if suchtext:
            optionen = (QRegularExpression.CaseInsensitiveOption
                        | QRegularExpression.UseUnicodePropertiesOption)
            escaped = _such_muster(suchtext)
            # N6: zuerst ganze Wörter und Wortanfänge, erst ohne Treffer auch Wortteile. Beginnt
            # der Suchtext nicht mit einem Buchstaben oder einer Ziffer (z. B. „(“), gibt es
            # keinen Wortanfang - dann gleich überall suchen.
            wortanfang = suchtext[0].isalnum()
            muster_liste = [QRegularExpression(escaped, optionen)]
            if wortanfang:
                muster_liste.insert(0, QRegularExpression(rf"(?<!\w){escaped}", optionen))
            for muster in muster_liste:
                fundstellen = self._fundstellen(muster)
                if fundstellen:
                    self._muster = muster
                    break
                wortteile = wortanfang
        format_ = QTextCharFormat()
        format_.setBackground(QColor("#ff9f1c"))  # N6: kräftiges Orange statt blassem Gelb
        format_.setForeground(QColor("#000000"))
        format_.setFontWeight(QFont.Bold)
        markierungen = []
        for cursor in fundstellen:
            auswahl = QTextBrowser.ExtraSelection()
            auswahl.cursor = cursor
            auswahl.format = format_
            markierungen.append(auswahl)
        self.anzeige.setExtraSelections(markierungen)
        self.kein_treffer.setHidden(not suchtext or bool(markierungen))
        if not suchtext:
            self.treffer_label.setText("")
        elif markierungen:
            self.treffer_label.setText(
                f"{len(markierungen)} Treffer" + (" (in Wörtern)" if wortteile else "")
            )
            # Beim Tippen ab Anfang den ersten Treffer zeigen.
            self.anzeige.moveCursor(QTextCursor.Start)
            self.anzeige.find(self._muster)
            self._treffer_hochrollen()
        else:
            self.treffer_label.setText("")
            self._nichts_gefunden(suchtext)

    def _treffer_hochrollen(self) -> None:
        """Rollt den gezeigten Treffer ins obere Drittel: etwas Text davor, der Folgetext darunter. Qt rollt nur
        so weit, dass er gerade in der untersten Zeile steht."""
        self.anzeige.document().size()  # Layout fertigstellen, sonst endet der Rollbalken zu früh
        anfang = QTextCursor(self.anzeige.textCursor())
        anfang.setPosition(anfang.selectionStart())
        balken = self.anzeige.verticalScrollBar()
        balken.setValue(balken.value() + self.anzeige.cursorRect(anfang).top() - self.anzeige.viewport().height() // 5)
        self._treffer_rollstand = balken.value()

    def weitersuchen(self) -> None:
        if self._muster is None:
            return  # ohne Treffer nicht an den Anfang springen (Verifikation B6)
        if not self.anzeige.find(self._muster):
            # Am Ende von vorn weitersuchen.
            self.anzeige.moveCursor(QTextCursor.Start)
            self.anzeige.find(self._muster)
        self._treffer_hochrollen()
        self._treffer_rollstand = None  # selbst dorthin geblättert: Das ist jetzt die gelesene Stelle


class HilfeDialog(QDialog):
    """Die Hilfe in einem eigenen Fenster: F1 (neben der Arbeit, beim Abschnitt der aktuellen
    Ansicht, `abschnitt`) und „Hilfe“ im Startdialog."""

    def __init__(self, parent=None, abschnitt: str | None = None, neue_po: bool | None = None,
                 datum_unlesbar: bool = False):
        super().__init__(parent)
        self.setWindowTitle("Hilfe")
        self.inhalt = HilfeAnzeige()
        self.inhalt.stand_setzen(neue_po, datum_unlesbar)
        self.anzeige = self.inhalt.anzeige
        self.suchfeld = self.inhalt.suchfeld
        self.treffer_label = self.inhalt.treffer_label
        self.weitersuchen = self.inhalt.weitersuchen
        QShortcut(QKeySequence.Find, self, activated=self.suchfeld.setFocus)

        schliessen_btn = QPushButton("Schließen")
        schliessen_btn.clicked.connect(self.accept)
        schliessen_zeile = QHBoxLayout()
        schliessen_zeile.addStretch()
        schliessen_zeile.addWidget(schliessen_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(10)
        layout.addWidget(self.inhalt, 1)
        layout.addLayout(schliessen_zeile)
        enter_loest_knopf_aus(self)  # ohne Hauptknopf: Enter im Suchfeld sucht weiter, statt zu schließen
        _groesse_auf_bildschirm_begrenzen(self, 800, 620)
        if abschnitt:
            self.inhalt.zum_abschnitt(abschnitt)


class HilfeAnsicht(HilfeAnzeige):
    """Ansicht „Hilfe“ im Hauptfenster: oben die Demoprüfung, darunter die Hilfe. Bleibt beim
    Terminwechsel bestehen; das Hauptfenster setzt Prüfungsordnung und Abschnitt beim Öffnen."""

    eigener_titel = True  # siehe AnsichtsKopf

    def __init__(self, parent=None):
        super().__init__(parent)
        self.filter_name = self.suchfeld  # Ziel von Strg+F (HauptFenster._suche_fokussieren)
        # Marcos Wunsch 04.10.2026: geführte Demoprüfung mit erfundenen Daten (desktop_demo).
        self.demo_btn = QPushButton("Demoprüfung")
        self.demo_btn.setToolTip(
            "Spielt einmal einen kompletten Prüfungstag mit erfundenen Daten vor – "
            "deine Termine bleiben unverändert."
        )
        symbol_setzen(self.demo_btn, "school")
        self.kopf = AnsichtsKopf("Hilfe", "Demoprüfung: einen Prüfungstag mit erfundenen Daten vorführen lassen",
                                 neben=(self.demo_btn,))
        self.layout().insertWidget(0, self.kopf)
