# QS-Prüfung neue PO (16.12.2026), Diff 1f9f55f..HEAD

Workflow qs-pruefung, drei Rollen mit Gegenprüfung. Korrektheit: keine Befunde. Bis zum Release
zurückgehalten (Befund 1 mit Sicherheitsbezug); veröffentlicht nach dem Release 1.0.66.

**Stand:** Alle fünf Befunde sind in Version 1.0.66 behoben (Entscheidungen Marco 16.12.2026, siehe
`Fortschritt.md`). Zeilennummern beziehen sich auf den Stand vor der Korrektur.

## 1. Neue Tooltips der Teilnehmerliste zeigen Namen aus Importen ohne _klartext_tooltip (Abweichung von S-1) (Sicherheit, niedrig)

Fundstelle: `desktop_teilnehmer.py`:1157

Ablauf: TeilnehmerTab._hunde_markierung_setzen (neu, Funktionstest V1/UX-Test A11) setzt in Zeile 1157 `zelle.setToolTip(text)` und in Zeile 1161 `zelle.setToolTip(grund)`. Die Texte kommen ungeschützt aus desktop_import_meldungen._mehrfach_starts (Zeile 106 f.: f"{vorname} {nachname} führt {n} Hunde: {rufnamen}.") und _hunde_verstoesse (Zeile 138 f.: Name aus hundefuehrer_mit_zu_vielen_hunden). Vorname, Nachname und Rufname stammen auch aus CSV- und Anmeldeformular-PDF-Importen, also aus Dateien Dritter. Qt deutet Tooltips im Automodus als Rich Text. Nachgeprüft: Ein Hundeführer mit dem Nachnamen `<h1 style="color:red">Gefälscht</h1>` und zwei Hunden ergibt einen Tooltip-Text, für den `Qt.mightBeRichText` True liefert. Er wird also als HTML dargestellt. Angriffsweg: Ein manipuliertes Anmeldeformular oder eine CSV mit HTML im Namen und zwei gemeldeten Hunden. Beim Überfahren der Nachname- bzw. Hund-Zelle erscheint dann formatierter oder gefälschter Inhalt, etwa ein großer, farbiger oder irreführender Text, der den eigentlichen Hinweis überdeckt. Auswirkung: nur Darstellung und Täuschung. Qt lädt im Tooltip nichts aus dem Netz, und es wird kein Code ausgeführt. Warum trotzdem gemeldet: Laut Sicherheitskorrektur S-1 (historie/2026-10.md) und dem Docstring von desktop_gemeinsam._klartext_tooltip muss jeder Tooltip mit Werten aus Dateien oder Importen über _klartext_tooltip laufen (D-8, A-1). Die neuen Stellen weichen davon ab. Die akzeptierte Entscheidung C45 betrifft nur Statuszeilen (QLabel), keine Tooltips. Erwartet: Tooltip-Text maskiert, wörtliche Anzeige.

**Vorschlag:** In desktop_teilnehmer.py Zeile 1157 und 1161 `zelle.setToolTip(_klartext_tooltip(text))` bzw. `_klartext_tooltip(grund)` verwenden (aus desktop_gemeinsam importieren). Dazu einen GUI-Test mit einem Namen wie `<b>X</b>`, der prüft, dass der Tooltip mit `<qt>` beginnt und `&lt;b&gt;` enthält.

**Gegenprüfung:** Am Code nachvollzogen. In desktop_teilnehmer.py, TeilnehmerTab._hunde_markierung_setzen, setzt Zeile 1157 `zelle.setToolTip(text)` und Zeile 1161 `zelle.setToolTip(grund)` den Text ohne _klartext_tooltip. Die Texte kommen aus desktop_import_meldungen._mehrfach_starts (Zeile 106 f.: Vorname, Nachname und Rufnamen) und aus _hunde_verstoesse (Name aus hundefuehrer_mit_zu_vielen_hunden). Diese Werte können aus CSV- und Formular-Importen stammen. Laut Docstring von desktop_gemeinsam._klartext_tooltip (S-1) gilt die Pflicht für jeden Tooltip mit Werten aus Dateien oder Importen. Andere Stellen halten sich daran: desktop_zeitplan.py:745, desktop_abrechnung.py:211 und desktop_rueckgaengig.py:34. C45 betrifft ausdrücklich nur Statuszeilen (QLabel), nicht Tooltips. In OFFEN.md und entscheidungen/ steht keine Ausnahme dafür. Die Auswirkung bleibt rein darstellerisch, also Schwere niedrig.

## 2. Kommentar "nur hier ändern" stimmt nicht: Stichtag steht als Text in vielen Meldungen (Wartbarkeit, niedrig)

Fundstelle: `shs_core.py`:303

Der Kommentar an PO_2027_STICHTAG sagt, bei einer Verschiebung der PO müsse nur diese Konstante geändert werden. Das Datum "01.01.2027" steht aber auch fest in sichtbaren Texten und Kommentaren: app_web.py:1584, desktop_auswertung.py:526, pdf_export.py:1102, pdf_export.py:2275/2277, desktop_demo_schritte.py:187/235/331 und in den Einzeltexten in desktop_hilfe.py (Zeilen 98, 110, 152, 181, 183, 206, 220). Nur desktop_hilfe.py (PO-Stand-Abschnitt) und desktop_dialoge_termin.py (`_po_stichtag_text`) leiten das Datum aus der Konstante ab. Das ist uneinheitlich, und bei einer Verschiebung der PO bleiben falsche Texte stehen, obwohl der Kommentar das Gegenteil verspricht. Das ist keine Zeitabhängigkeit der Tests, die Konstante wird auch im Test-Alltag nicht verändert.

**Vorschlag:** Einen Helfer in shs_core.py anlegen, z. B. `PO_2027_STICHTAG_TEXT = PO_2027_STICHTAG.strftime('%d.%m.%Y')`. Ihn in den genannten Meldungen per f-String verwenden. `_po_stichtag_text` in desktop_dialoge_termin.py und die lokalen strftime-Aufrufe in desktop_hilfe.py darauf zurückführen. Alternativ den Kommentar an der Konstante ehrlich anpassen ("auch die Texte in ... prüfen").

**Gegenprüfung:** Bestätigt, mit Einschränkung. Der Kommentar in shs_core.py:303 lautet "Alle Umschaltungen hängen an neue_po_gilt(); verschiebt sich die PO, nur hier ändern." Für die Umschaltlogik stimmt das. Das Datum steht aber zusätzlich fest in sichtbaren Texten: app_web.py:1584, desktop_auswertung.py:526, pdf_export.py:1102, desktop_demo_schritte.py:187/235/331 und desktop_hilfe.py:98/152/183/206/220. Hinzu kommen Kommentare in pdf_export.py:262/2275/2277. Bei einer Verschiebung blieben diese Texte falsch. Der Kommentar verspricht also zu viel. Das ist ein Wartbarkeitspunkt ohne Laufzeitfehler (niedrig). Abhilfe wäre, den Kommentar zu präzisieren oder die Texte aus der Konstante abzuleiten.

## 3. Doppelte Hilfsfunktion `_heute()` in zwei Desktop-Modulen (Wartbarkeit, optional)

Fundstelle: `desktop_dialoge_teilnehmer.py`:83

`_heute()` (nur `datetime.date.today()`, damit Tests die Uhr ersetzen können) steht identisch in desktop_dialoge_teilnehmer.py:83 und desktop_dialoge_termin.py:112. Zusätzlich heißt das Attribut `DemoTour._heute` (desktop_demo.py:190) ein Datum und nicht eine Funktion. Die Tests müssen jeweils das passende Modul patchen.

**Vorschlag:** Eine gemeinsame Funktion in desktop_gemeinsam.py bereitstellen (dort liegen schon die gemeinsamen GUI-Hilfen) und von beiden Dialogen importieren. Das Demo-Attribut z. B. in `_datum` umbenennen, damit es sich nicht mit der Funktion verwechseln lässt.

**Gegenprüfung:** Bestätigt als optionaler Stilpunkt. `_heute()` steht in desktop_dialoge_teilnehmer.py:83 und desktop_dialoge_termin.py:112, beide Male nur `return datetime.date.today()`; die Docstrings unterscheiden sich leicht. In desktop_demo.py:190 ist `self._heute` ein Datum. Das ist eine harmlose Doppelung ohne Fehlerfolge. Dass Tests das jeweilige Modul patchen, ist bei Patch-Punkten je Modul üblich.

## 4. Gleichstand-Hinweistext in Desktop und PDF doppelt formuliert (Wartbarkeit, optional)

Fundstelle: `desktop_auswertung.py`:523

Der Satz "Gleichstand auf Platz N ...: Namen (X Punkte, Suche Y) – nach der Prüfungsordnung ab 01.01.2027 teilen sie sich den Platz." steht fast wortgleich in desktop_auswertung.py:523-526 und pdf_export.py:1098-1102. Die Gruppierung nach Platz gibt es ebenfalls zweimal (`_geteilte_plaetze` bzw. `_gleichstand_hinweise`). Ändert sich der Wortlaut, muss man beide Stellen finden. Der Fortschritt-Eintrag nennt den Grund (Marco 16.12.2026: "wie in der Ergebnisliste-PDF"), also soll der Text gleich sein.

**Vorschlag:** Die Gruppierung der geteilten Plätze und den Satz einmal in shs_core.py (nahe `suchpunkte_entschieden`) bereitstellen, z. B. eine Funktion `gleichstand_satz(platz, teams, name)`. Desktop und PDF rufen sie auf, jeweils mit eigener Namensfunktion.

**Gegenprüfung:** Bestätigt als optionaler Punkt. Der Satz steht fast wortgleich in desktop_auswertung.py:523-526 und pdf_export.py:1098-1102. Der Desktop-Text enthält zusätzlich "in {lk}". Die Gruppierung nach Platz ist doppelt umgesetzt (`_geteilte_plaetze` bzw. die plaetze-Schleife in pdf_export). Der Kommentar "wie in der Ergebnisliste-PDF (Marco 16.12.2026)" verlangt gleichen Inhalt, eine Änderung muss aber an zwei Stellen nachgezogen werden. Das Stichtagsdatum im Satz ist bereits in #2 erfasst.

## 5. NEUE_PO_DATUM ist vom Stichtag der PO entkoppelt (Wartbarkeit, optional)

Fundstelle: `demo_daten.py`:115

`NEUE_PO_DATUM = datetime.date(2027, 1, 2)` ist ein zweites, fest eingetragenes PO-Datum neben `PO_2027_STICHTAG`. Der Kommentar erklärt nur den Wochentag (Samstag, wegen Freitagshinweis). Verschiebt sich der Stichtag, fällt die Demo "nach der neuen PO" stillschweigend in die alte PO. Das fällt erst in einem Test oder beim Vorführen auf. Außerdem hängt `DemoTour._neue_po_waehlbar = self._mit_stechen` (desktop_demo.py:195) zwei Begriffe zusammen, die nur zufällig am selben Datum hängen.

**Vorschlag:** Einen Test oder eine Zusicherung ergänzen: `neue_po_gilt(NEUE_PO_DATUM)` und `NEUE_PO_DATUM.weekday() != 4`. Alternativ das Datum aus `PO_2027_STICHTAG` ableiten (nächster Samstag ab Stichtag). `_neue_po_waehlbar` über `not neue_po_gilt(heute)` ausdrücken statt über `_mit_stechen`.

**Gegenprüfung:** Nur teilweise bestätigt. Die erste Hälfte stimmt: demo_daten.py:115 `NEUE_PO_DATUM = datetime.date(2027, 1, 2)` ist fest eingetragen und nicht aus PO_2027_STICHTAG abgeleitet. Bei einem späteren Stichtag liefe die Demo "nach der neuen PO" stillschweigend nach der alten PO. Das ist eng verwandt mit #2 (Stichtag mehrfach fest eingetragen), betrifft aber Daten statt Text, daher keine reine Doppelung. Die zweite Hälfte ist widerlegt: `_neue_po_waehlbar = self._mit_stechen` hängt nicht nur zufällig zusammen. shs_core.stechen_gilt ist als `not neue_po_gilt(datum)` definiert (shs_core.py:306-310). "Stechen gilt" bedeutet also genau "vor dem Stichtag", und nur dann ist die Vorführung der neuen PO wählbar. Höchstens die Lesbarkeit könnte man mit `not neue_po_gilt(heute)` verbessern.
