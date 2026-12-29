# Funktionsliste des heutigen Programms

Stand: Commit e2b7b3a (Zweig neue-oberflaeche; Programmcode wie main d158f4a), nur gelesen. „O…“ in der letzten Spalte verweist auf den Abschnitt „Ohne Platz“. Zahlen hinter dem Dateinamen sind Zeilen; mehrere Zeilen nennen Aufbau, Verbindung und Methode. „…“ in Meldungen steht für eingesetzte Werte oder gekürzten Text.


## Kopfbalken Hauptfenster

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F001 | Knopf „Anderen Termin öffnen…“ (öffnet das Startfenster; während der Demo gesperrt) | app.py:333, 334, 350, 916, 629 | wechseln_btn → _termin_wechseln | Anderer Termin |
| F002 | Knopf „Checkliste“ (springt zur Checkliste, klappt die erste Kategorie mit offenen Punkten auf) | app.py:345, 347, 351, 595; desktop_verwaltung.py:189 | checkliste_btn → _zur_checkliste, zur_checkliste | Checkliste (Menüpunkt und Karte im Überblick) |
| F003 | Knopf „Version x.y.z“ | app.py:316, 319, 352 | version_btn → _version_anzeigen | Einstellungen (Karte „Programm“) |
| F004 | Knopf „Demoprüfung“ | app.py:337, 342, 353, 611 | demo_btn → _demo_starten | Hilfe (Karte „Demoprüfung“) |
| F005 | Derselbe Knopf während der Demo: „Erklärfenster zeigen“ | app.py:629 | _demo_sperren, DemoTour.panel_zeigen | **Ohne Platz** (O26) |
| F006 | Knopf „Hilfe“ (öffnet beim Abschnitt des aktuellen Reiters) | app.py:311, 314, 354, 587 | hilfe_btn → _hilfe_zum_reiter | Hilfe; Sprung zum Abschnitt: O13 |
| F007 | Anzeige Verein, Datum, Ort, Starts, Hunde, Hundeführer („DEMO“ davor in der Demo) | app.py:859; desktop_gemeinsam.py:1127 | kopf (KopfBalken) → _kopf_aktualisieren, kopf_unterzeile | Überblick / Seitenleiste; Zahlen auch in Teilnehmer |
| F008 | Mehrfachklick auf den Beagle startet die Beagle-Explosion | app.py:355; desktop_beagle.py:251 | _beagle_zaehler (BeagleKlickZaehler) | **Ohne Platz** (O27) |

## Menü und Tastenkürzel Hauptfenster

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F009 | Menü „Ansicht“ → „Design“: „Schiefer (Standard)“, „Dunkel“, „Hoher Kontrast“ | app.py:387, 388, 389, 235, 239, 240, 233; desktop_darstellung.py:521, 565, 611 | _ansicht_menue_aufbauen → _design_aktion_ausgeloest | Einstellungen |
| F010 | Menü „Ansicht“ → „Schriftgröße“: „Normal“, „Groß“, „Sehr groß“ | app.py:394, 395, 235, 239; desktop_darstellung.py:717, 718, 719 | _schrift_aktion_ausgeloest | Einstellungen |
| F011 | Menü „Einstellungen“ → „Vor dem Löschen von Teilnehmern eine Sicherung anlegen“ (Haken) | app.py:400, 401, 405; desktop_gemeinsam.py:274 | _sicherung_vor_loeschen_action | Einstellungen |
| F012 | Menü „Einstellungen“ → „Dateien ohne Nachfrage im Ablageort speichern“ (Haken, mit dem Kästchen in „Ausdrucke/Export“ gekoppelt) | app.py:412, 419, 840, 833; desktop_gemeinsam.py:259 | _ohne_nachfrage_action → _ohne_nachfrage_aus_menue | Einstellungen |
| F013 | Menü „Hilfe“ → „PO Stand“ | app.py:422, 424; desktop_hilfe.py:400 | _po_stand_zeigen → po_stand_zeigen | Hilfe (Karte „Prüfungsordnung“) |
| F014 | Menü „Hilfe“ → „Hilfe anzeigen“, F1 | app.py:426 | _hilfe_zum_reiter | Hilfe; Taste F1: O13 |
| F015 | Menü „Hilfe“ → „Nach Updates suchen…“ | app.py:427 | _updates_suchen | Einstellungen (Karte „Programm“) |
| F016 | Menü „Hilfe“ → „Version und Lizenzen“ | app.py:428 | _version_anzeigen | Einstellungen (Karte „Programm“) |
| F017 | Strg+F: ins Suchfeld des Reiters (Teilnehmer, Ergebniserfassung, Auswertung) | app.py:435, 444 | _suche_fokussieren (Attribut filter_name) | Teilnehmer, Ergebnisse eintragen, Rangliste |
| F018 | Strg+N: neuer Teilnehmer aus jedem Reiter (in der Demo ohne Wirkung) | app.py:436, 450 | _neuer_teilnehmer_per_kuerzel | **Ohne Platz** (O12) |
| F019 | Strg+1 bis Strg+9: Reiter nach Position wechseln | app.py:438, 442, 457, 462 | _kuerzel_einrichten → _reiter_per_kuerzel | Seitenleiste, neue Reihenfolge (Plan 5) |
| F020 | Strg+Tab / Strg+Umschalt+Tab: nächster/voriger Reiter, auch aus einer Punktezelle heraus | app.py:321; desktop_ergebnis_zellen.py:644, 729 | _tabs (Qt-Standard) | **Ohne Platz** (O12) |
| F021 | Alt+A, Alt+E, Alt+H: Menüs öffnen | app.py:387, 400, 422 | Menütitel „&Ansicht“, „&Einstellungen“, „&Hilfe“ | entfällt mit dem Menü (siehe Fachfrage 7) |
| F022 | Reiter anklicken / Pfeiltasten in der Reiterleiste wechseln sofort | app.py:321, 322, 817 | _tabs → _tab_gewechselt | Seitenleiste; Pfeile nur noch Rahmen (Plan) |

## Fensterablauf und Automatik Hauptfenster

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F023 | Rückfrage „Ungespeicherte Ergebnisse“ beim Verlassen der Ergebniserfassung (Speichern / Nicht speichern / Abbrechen) | app.py:1047, 984 | _tab_gewechselt → _rueckfrage_ungespeichert | Ergebnisse eintragen (siehe Fachfrage 2) |
| F024 | Dieselbe Rückfrage vor Terminwechsel, Demo-Start im Termin, Web-Aktionen | app.py:1020; desktop_web.py:840; desktop_demo_schritte.py:415 | _ungespeicherte_ergebnisse_klaeren | Anderer Termin, Richter am Handy, Demo |
| F025 | Beenden: Ergebnisse automatisch speichern, sonst Rückfrage „Nicht alle Ergebnisse gespeichert“ | app.py:649, 692, 713 | closeEvent → _beenden_vorbereiten | Fenster (bleibt) |
| F026 | Beenden: Rückfrage „Beenden nach dem Löschen“ (nennt gelöschte Meldungen) | app.py:727; desktop_teilnehmer.py:963 | _beenden_vorbereiten, loeschung_noch_rueckgaengig | Fenster (bleibt) |
| F027 | Windows-Abmeldung/Herunterfahren: speichern, bei Bedarf anhalten | app.py:730; desktop_programm.py:514, 519 | _sitzungsende_pruefen | Fenster (bleibt) |
| F028 | Automatische Kopie des Termins beim Öffnen, Beenden und vor dem Löschen | app.py:890, 1482, 1558; desktop_teilnehmer.py:900 | auto_sicherung_anlegen | Fenster (bleibt) |
| F029 | Hinweis „Termin auf einem USB-Stick/Netzlaufwerk“ | app.py:877, 1556 | laufwerk_hinweis_zeigen | Fenster (bleibt) |
| F030 | Hinweis „Programm läuft bereits“ beim zweiten Start | desktop_programm.py:461, 479 | zweitstart_pruefen | Programmstart (bleibt) |
| F031 | Fenstergröße und -lage merken | app.py:1489, 1557 | _fenstergeometrie_merken | Fenster (bleibt) |
| F032 | Neu angelegter, unlesbarer Termin wird wieder entfernt | app.py:962, 982 | _neu_angelegten_termin_entfernen | Anderer Termin (bleibt) |
| F033 | Aufgeschobenes Nachladen veralteter Reiter nach Designwechsel oder Datenänderung | app.py:213, 216, 561, 537 | _ReiterAnzeigeWaechter, _veralteten_reiter_nachladen | alle Ansichten |
| F034 | Neuladen beim Reiterwechsel; Kopf nach Änderungen in Teilnehmer, Verwaltung, Web | app.py:826, 827, 828, 580, 907, 1047 | veranstaltung_geaendert, teilnehmer_geaendert, ergebnisse_aus_web_uebernommen | alle Ansichten |
| F035 | Tabellenbreite und Schrift passen sich Fenstergröße an | app.py:641, 646, 526; desktop_gemeinsam.py:675; desktop_ergebnis.py:745, 749; desktop_zeitplan.py:376, 380 | changeEvent, ResponsiveSchriftMixin | alle Ansichten |

## Startfenster

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F036 | Tabelle der Termine (Datum, Verein, Ort, Teilnehmer), Doppelklick oder Enter öffnet | app.py:1138, 1145, 1317, 1144 | StartDialog.tabelle → _termin_oeffnen | Startfenster (Karten) |
| F037 | Sortieren per Klick auf den Spaltenkopf | app.py:1156, 1263 | _spalte_geklickt | **Ohne Platz** (O21) |
| F038 | Suchfeld „Suche nach Verein, Ort oder Datum“ | app.py:1157, 1158, 1160 | suche_feld → _aktualisieren | **Ohne Platz** (O21) |
| F039 | Strg+F: ins Suchfeld | app.py:1161 | QShortcut Find | **Ohne Platz** (O21) |
| F040 | Knopf „Neuen Termin anlegen…“ | app.py:1167, 1171 | neu_btn → _neuer_termin | Startfenster |
| F041 | Knopf „Öffnen“ | app.py:1172, 1174, 1380 | oeffnen_btn → _termin_oeffnen | Startfenster (Klick auf Karte, Menü) |
| F042 | Knopf „Löschen…“ (Papierkorb; geöffneter Termin gesperrt) | app.py:1176, 1177, 1396 | loeschen_btn → _termin_loeschen | Startfenster (Menü je Termin) |
| F043 | Knopf „Andere Termin-Datei öffnen…“ | app.py:1179, 1180, 1451 | _andere_datei_oeffnen | Startfenster („Datei öffnen“) |
| F044 | Knopf „Demoprüfung“ | app.py:1200, 1205, 1212, 1447 | _demo_waehlen | Startfenster („Demo starten“) |
| F045 | Menü „Ansicht“ → „Design“ | app.py:1239, 1240, 1241 | _menue_aufbauen → _darstellung_wechseln | **Ohne Platz** (O21) |
| F046 | Menü „Ansicht“ → „Schriftgröße“ | app.py:1243, 1244 | _darstellung_wechseln | Startfenster („Schrift größer“ schaltet reihum) |
| F047 | Menü „Hilfe“ → „PO Stand“ | app.py:1246, 1248 | po_stand_zeigen(self, None) | **Ohne Platz** (O21) |
| F048 | Menü „Hilfe“ → „Hilfe anzeigen“, F1 | app.py:1249 | HilfeDialog | Startfenster („Hilfe“, dort nur Kurztext; F1: O13) |
| F049 | Menü „Hilfe“ → „Nach Updates suchen…“ | app.py:1250 | VersionDialog(updates_sofort_suchen) | **Ohne Platz** (O21) |
| F050 | Menü „Hilfe“ → „Version und Lizenzen“ | app.py:1252 | VersionDialog | **Ohne Platz** (O21) |
| F051 | Hinweis zum Speicherort neuer Termine | app.py:1193 | hinweis | nicht im Entwurf, nur Text |
| F052 | Schließen (X/Esc) ohne Termin beendet das Programm, im Hauptfenster bleibt der alte Termin | app.py:1458, 916 | _startdialog_schleife, _termin_wechseln | Startfenster (bleibt) |

## Reiter Teilnehmer

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F053 | Tabelle „Start-Nr., Nachname, Vorname, Hund, Art/LK, Verein, Bezahlt, Anmerkungen“ | desktop_teilnehmer.py:156, 1091 | tabelle → _zeile_fuellen | Teilnehmer |
| F054 | Doppelklick auf eine Zeile öffnet „Bearbeiten“ | desktop_teilnehmer.py:174 | itemDoubleClicked | Teilnehmer |
| F055 | Sortieren per Spaltenkopf, bleibt nach dem Neuladen | desktop_teilnehmer.py:191, 452 | _sortierung_gemerkt | Teilnehmer |
| F056 | Mehrfachauswahl (Strg-/Umschalt-Klick, Strg+A) für Löschen, Bezahlt, Keine Teilnahme | desktop_teilnehmer.py:172, 416, 487 | _ausgewaehlte_ids, _auswahl_geaendert | **Ohne Platz** (O8) |
| F057 | Auswahlfeld „Filter Art/LK“ | desktop_teilnehmer.py:196, 200, 1231 | filter_combo → _filter_anwenden | Teilnehmer („Alle Prüfungen“) |
| F058 | Feld „Filter Start-Nr.“ | desktop_teilnehmer.py:202, 203, 205 | filter_startnummer | Teilnehmer (gemeinsames Suchfeld) |
| F059 | Feld „Suche“ (Name oder Hund) | desktop_teilnehmer.py:208, 209, 212 | filter_name | Teilnehmer |
| F060 | Auswahlfeld „Filter Bezahlt“: Alle / Bezahlt / Nicht bezahlt | desktop_teilnehmer.py:217, 219 | filter_bezahlt | Teilnehmer („Nicht bezahlt“); Wert „Bezahlt“: O9 |
| F061 | Knopf „Teilnehmer hinzufügen…“ | desktop_teilnehmer.py:223, 225, 531 | hinzufuegen_btn → _teilnehmer_hinzufuegen | Teilnehmer |
| F062 | Knopf „Bearbeiten…“ | desktop_teilnehmer.py:227, 228, 562 | bearbeiten_btn → _teilnehmer_bearbeiten | Teilnehmer (Fußleiste) |
| F063 | Knopf „Weitere Disziplin für diesen Hund…“ (nur Prüfungen ab 01.01.2027) | desktop_teilnehmer.py:233, 237, 550 | weitere_disziplin_btn → _weitere_disziplin | Teilnehmer (Menü „Mehr“) |
| F064 | Knopf „Löschen“ (auch mehrere, mit automatischer Kopie) | desktop_teilnehmer.py:241, 242, 877 | loeschen_btn → _teilnehmer_loeschen | Teilnehmer (Menü „Mehr“) |
| F065 | Taste Entf löscht die Auswahl | desktop_teilnehmer.py:247, 249 | entf_kuerzel | **Ohne Platz** (O12) |
| F066 | Knopf „Bezahlt umschalten“ | desktop_teilnehmer.py:253, 254, 995 | bezahlt_btn → _bezahlt_umschalten | Teilnehmer („Als bezahlt markieren“) |
| F067 | Knopf „Keine Teilnahme“ / „Teilnahme wiederherstellen“ | desktop_teilnehmer.py:261, 262, 1013 | teilnahme_btn → _teilnahme_umschalten | Teilnehmer (Fußleiste) |
| F068 | Knopf „Startnummer tauschen…“ bei einer markierten Zeile (Partner wählen) | desktop_teilnehmer.py:268, 269, 588 | tauschen_btn → _startnummer_tauschen | Teilnehmer („Nummer tauschen“) |
| F069 | Derselbe Knopf bei zwei markierten Zeilen (tauscht direkt) | desktop_teilnehmer.py:268, 616 | _zwei_markierte_tauschen | **Ohne Platz** (O8) (Fenster „Zwei Startnummern tauschen“ ersetzt es) |
| F070 | Knopf „Fehlende Startnummern vergeben…“ | desktop_teilnehmer.py:274, 275, 741 | vergeben_btn → _fehlende_startnummern_vergeben | Teilnehmer |
| F071 | Knopf „Alle Startnummern zurücksetzen…“ | desktop_teilnehmer.py:280, 281, 748 | zuruecksetzen_btn → _alle_startnummern_zuruecksetzen | Teilnehmer („Weitere Aktionen“) |
| F072 | Vergeben und Zurücksetzen wirken bei gesetztem Filter Art/LK nur auf diese Prüfung | desktop_teilnehmer.py:695, 707 | _gefilterte_pruefung | **Ohne Platz** (O10) |
| F073 | Knopf „Aus anderem Termin importieren…“ | desktop_teilnehmer.py:287, 288, 804 | _import_btn → _aus_anderem_termin_importieren | Meldungen einlesen; Teilnehmer („Weitere Aktionen“) |
| F074 | Knopf „Teilnehmerliste einlesen (Excel/CSV)…“ | desktop_teilnehmer.py:292, 299, 800 | _liste_btn → _teilnehmerliste_importieren | Meldungen einlesen (Umbenennung CSV) |
| F075 | Knopf „Bewertungsbogen (PDF)…“ | desktop_teilnehmer.py:305, 306, 867 | bewertungsbogen_btn → _bewertungsbogen_exportieren | Teilnehmer (Menü „Mehr“) |
| F076 | Knopf „Rückgängig“ (Löschen, Zurücksetzen u. a., eine Ebene) | desktop_teilnehmer.py:314, 317, 973 | rueckgaengig_btn → _rueckgaengig_ausfuehren | Teilnehmer |
| F077 | Strg+Z: Rückgängig | desktop_teilnehmer.py:318, 320 | rueckgaengig_kuerzel | Teilnehmer |
| F078 | Knopf „Aus Sicherung holen…“ (bei PostgreSQL gesperrt) | desktop_teilnehmer.py:324, 328, 331, 928 | sicherung_holen_btn → _aus_sicherung_holen | Datensicherung („Gelöschte Teilnehmer“) |
| F079 | Knopf „Ablageort öffnen“ | desktop_teilnehmer.py:332, 334 | ablageort_btn | Teilnehmer („Ordner mit Ausdrucken öffnen“) |
| F080 | Rechtsklickmenü (Hinzufügen, Bearbeiten, Bewertungsbogen, Bezahlt, Keine Teilnahme, Tauschen, Löschen, Rückgängig, bei neuer PO Weitere Disziplin) | desktop_teilnehmer.py:337, 343; desktop_gemeinsam.py:453, 420, 422, 429, 431, 449, 452 | _kontextmenue_aus_knoepfen, _kontextmenue_zusatz | **Ohne Platz** (O7) |
| F081 | Hinweiszeile zu fehlenden Startnummern | desktop_teilnehmer.py:391, 718 | startnummern_hinweis | Teilnehmer |
| F082 | Hinweiszeile und Zeilensymbol, wenn die Regeln zu Hunden verletzt sind (z. B. ab 3. Hund) | desktop_teilnehmer.py:397, 400, 1150; desktop_import_meldungen.py:113 | hunde_label, _hunde_markierung_setzen | **Ohne Platz** (O11) |
| F083 | Hinweise in „Anmerkungen“ (unvollständig, Gegenstand noch offen u. a.) | desktop_teilnehmer.py:161, 1173 | _anmerkungen_item | Teilnehmer („Hinweis“, dort nur Chip-Nr. und mehrere Starts) |
| F084 | Statuszeile | desktop_teilnehmer.py:380 | status_label | Teilnehmer (Fußleiste) |

## Fenster Teilnehmer hinzufügen / bearbeiten

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F085 | Feld „Nachname*“ | desktop_dialoge_teilnehmer.py:249, 454 | nachname | Teilnehmer (Fenster) |
| F086 | Feld „Vorname*“ | desktop_dialoge_teilnehmer.py:250, 455 | vorname | Teilnehmer (Fenster) |
| F087 | Feld Geburtsdatum (TT.MM.JJJJ) | desktop_dialoge_teilnehmer.py:257, 258, 456 | geburtsdatum | Teilnehmer (Fenster) |
| F088 | Feld „Verein“ | desktop_dialoge_teilnehmer.py:259, 457 | verein | Teilnehmer (Fenster) |
| F089 | Feld „Verband“ | desktop_dialoge_teilnehmer.py:260, 458 | verband | Teilnehmer (Fenster) |
| F090 | Feld „Mitgliedsnummer“ | desktop_dialoge_teilnehmer.py:261, 459 | mitgliedsnummer | Teilnehmer (Fenster) |
| F091 | Feld „Straße“ | desktop_dialoge_teilnehmer.py:276, 460 | strasse | Teilnehmer (Fenster) |
| F092 | Feld „Hausnummer“ | desktop_dialoge_teilnehmer.py:277, 461 | hausnummer | Teilnehmer (Fenster) |
| F093 | Feld „PLZ“ | desktop_dialoge_teilnehmer.py:278, 462 | plz | Teilnehmer (Fenster) |
| F094 | Feld „Ort“ | desktop_dialoge_teilnehmer.py:279, 463 | ort | Teilnehmer (Fenster) |
| F095 | Feld „E-Mail“ | desktop_dialoge_teilnehmer.py:280, 464 | email | Teilnehmer (Fenster) |
| F096 | Feld „Telefonnummer“ | desktop_dialoge_teilnehmer.py:281, 465 | telefon | Teilnehmer (Fenster) |
| F097 | Feld „Zwingername“ | desktop_dialoge_teilnehmer.py:262, 475 | zwingername | Teilnehmer (Fenster) |
| F098 | Feld „Rufname Hund*“ | desktop_dialoge_teilnehmer.py:263, 476 | rufname_hund | Teilnehmer (Fenster) |
| F099 | Feld „Rasse“ | desktop_dialoge_teilnehmer.py:271, 477 | rasse | Teilnehmer (Fenster) |
| F100 | Feld „Geschlecht“ | desktop_dialoge_teilnehmer.py:264, 478 | geschlecht | Teilnehmer (Fenster) |
| F101 | Feld Widerristhöhe (cm) | desktop_dialoge_teilnehmer.py:268, 479 | schulterhoehe | Teilnehmer (Fenster) |
| F102 | Feld „Chip-Nr.“ | desktop_dialoge_teilnehmer.py:270, 480 | chip_nr | Teilnehmer (Fenster) |
| F103 | Feld Wurftag (TT.MM.JJJJ) | desktop_dialoge_teilnehmer.py:272, 273, 481 | wurftag | Teilnehmer (Fenster) |
| F104 | Feld Tollwutimpfung gültig bis (TT.MM.JJJJ) | desktop_dialoge_teilnehmer.py:274, 275, 482 | tollwutimpfung_bis | Teilnehmer (Fenster) |
| F105 | Feld „Startnummer“ | desktop_dialoge_teilnehmer.py:282, 483 | startnummer | Teilnehmer (Fenster) |
| F106 | Feld Startnummer steht noch nicht fest (Haken) | desktop_dialoge_teilnehmer.py:289, 290 | startnummer_unbekannt | Teilnehmer (Fenster): leeres Feld „wird später vergeben“ |
| F107 | Feld Prüfung* (angebotene Prüfungen und „andere Prüfung …“) | desktop_dialoge_teilnehmer.py:304, 486, 795 | pruefung_auswahl | Teilnehmer (Fenster) |
| F108 | Feld „Art*“ | desktop_dialoge_teilnehmer.py:306, 308, 487 | art | Teilnehmer (Fenster): in „Prüfung“ enthalten |
| F109 | Feld „Leistungsklasse*“ | desktop_dialoge_teilnehmer.py:310, 488 | stufe | Teilnehmer (Fenster): in „Prüfung“ enthalten |
| F110 | Feld Disziplin (nur bei ED) | desktop_dialoge_teilnehmer.py:313, 315, 489 | disziplin | Teilnehmer (Fenster): in „Prüfung“ enthalten |
| F111 | Feld „Gegenstand 1 mit Disziplin“ | desktop_dialoge_teilnehmer.py:320, 323, 331, 491 | gegenstand_1, gegenstand_1_disziplin | Teilnehmer (Fenster) |
| F112 | Feld „Gegenstand 2 mit Disziplin“ | desktop_dialoge_teilnehmer.py:321, 324, 331, 498 | gegenstand_2, gegenstand_2_disziplin | Teilnehmer (Fenster) |
| F113 | Feld „Gegenstand 3 mit Disziplin“ | desktop_dialoge_teilnehmer.py:322, 325, 331, 499 | gegenstand_3, gegenstand_3_disziplin | Teilnehmer (Fenster) |
| F114 | Feld Prüfungsgebühr bezahlt (Haken) | desktop_dialoge_teilnehmer.py:342, 504 | bezahlt | Teilnehmer (Fenster) |
| F115 | Feld Halter weicht vom Hundeführer ab (Haken) | desktop_dialoge_teilnehmer.py:353, 354 | halter_weicht_ab | Teilnehmer (Fenster) |
| F116 | Feld „Halter: Vorname“ | desktop_dialoge_teilnehmer.py:355, 514 | halter_vorname | **Ohne Platz** (O14) |
| F117 | Feld „Halter: Name“ | desktop_dialoge_teilnehmer.py:356, 515 | halter_nachname | **Ohne Platz** (O14) |
| F118 | Feld „Halter: Straße“ | desktop_dialoge_teilnehmer.py:357, 516 | halter_strasse | **Ohne Platz** (O14) |
| F119 | Feld „Halter: Hausnummer“ | desktop_dialoge_teilnehmer.py:358, 517 | halter_hausnummer | **Ohne Platz** (O14) |
| F120 | Feld „Halter: PLZ“ | desktop_dialoge_teilnehmer.py:359, 518 | halter_plz | **Ohne Platz** (O14) |
| F121 | Feld „Halter: Ort“ | desktop_dialoge_teilnehmer.py:360, 519 | halter_ort | **Ohne Platz** (O14) |
| F122 | Feld „Halter: Mitgliedsverein“ | desktop_dialoge_teilnehmer.py:361, 520 | halter_mitgliedsverein | **Ohne Platz** (O14) |
| F123 | Feld „Halter: Mitgl.-Nr.“ | desktop_dialoge_teilnehmer.py:362, 521 | halter_mitgliedsnummer | **Ohne Platz** (O14) |
| F124 | Feld „Halter: LU-Nr.“ | desktop_dialoge_teilnehmer.py:363, 522 | halter_lu_nr | **Ohne Platz** (O14) |
| F125 | Laufende Hinweise zu Startnummer, Web, Prüfung und Gegenstand | desktop_dialoge_teilnehmer.py:292, 295, 335, 338, 226, 227, 234, 235, 236, 484, 502, 490, 492 | startnummer_hinweis, web_hinweis, pruefung_hinweis, gegenstand_hinweis | Teilnehmer (Fenster) |
| F126 | Startnummer-Vorschlag folgt der gewählten Prüfung | desktop_dialoge_teilnehmer.py:234, 235, 683 | _vorschlag_nachfuehren, _nummer_fuer_neue_pruefung | Teilnehmer (Fenster) |
| F127 | Schon vergebene Gegenstand-Disziplinen werden gesperrt | desktop_dialoge_teilnehmer.py:331 | _vergebene_disziplinen_sperren | Teilnehmer (Fenster) |
| F128 | Knöpfe „OK“ (mit allen Prüfungen) und „Abbrechen“ | desktop_dialoge_teilnehmer.py:414, 415, 416 | _pruefen_und_akzeptieren | Teilnehmer („Speichern“, neu auch „Speichern und nächster“) |
| F129 | Fenster „Startnummer tauschen“: Partner wählen („– bitte Partner wählen –“), „OK“, „Abbrechen“ | desktop_dialoge_teilnehmer.py:1235, 1242, 1250, 1253, 1254, 1255, 1258 | StartnummerTauschenDialog.partner_combo | Teilnehmer („Zwei Startnummern tauschen“) |

## Fenster Teilnehmer übernehmen und zurückholen

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F130 | Aus anderem Termin: Auswahl „Termin“ | desktop_dialoge_termin.py:155, 162 | TerminImportDialog.termin_combo | Meldungen einlesen („Termin auswählen“, nur angedeutet) |
| F131 | Aus anderem Termin: Teilnehmerliste mit Haken, „Alle auswählen“, „Keine auswählen“, „OK“, „Abbrechen“ | desktop_dialoge_termin.py:164, 166, 167, 168, 169, 175, 176, 177 | teilnehmer_liste, _alle_umschalten | Meldungen einlesen (nur angedeutet) |
| F132 | Aus Sicherung: Auswahl der automatischen Kopie | desktop_dialoge_termin.py:292, 318 | SicherungTeilnehmerDialog.kopie_combo | Datensicherung (nur angedeutet) |
| F133 | Aus Sicherung: Teilnehmerliste mit Haken, „Alle auswählen“, „Keine auswählen“, „OK“, „Abbrechen“ | desktop_dialoge_termin.py:319, 324, 325, 326, 327, 332, 333, 334, 351 | teilnehmer_liste, _alle_umschalten | Datensicherung (nur angedeutet) |
| F134 | Ergebnisse aus Kopie: Auswahl der automatischen Kopie | desktop_dialoge_termin.py:477, 498, 531 | ErgebnisseSicherungDialog.kopie_combo | Datensicherung (nur angedeutet) |
| F135 | Ergebnisse aus Kopie: Baum mit Unterschieden und Haken, „Alle auswählen“, „Keine auswählen“, „OK“, „Abbrechen“ | desktop_dialoge_termin.py:500, 511, 512, 513, 514, 519, 520, 521 | baum, _alle_umschalten | Datensicherung (nur angedeutet) |

## Reiter Formular-Import

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F136 | Knopf „Anmeldeformulare (PDF) importieren…“ (mehrere Dateien) | desktop_formular.py:141, 143, 324 | _anmeldeformulare_importieren | Meldungen einlesen („PDF-Dateien auswählen“) |
| F137 | Knopf „Leeres Anmeldeformular (PDF)…“ | desktop_formular.py:146, 149, 277 | leeres_formular_btn → _leeres_formular_speichern | Meldungen einlesen („Leeres Formular erstellen“) |
| F138 | Knopf „Teilnehmerliste einlesen (Excel/CSV)…“ | desktop_formular.py:154, 155 | _csv_importieren | Meldungen einlesen („CSV-Datei auswählen“) |
| F139 | Knopf „Leere Vorlage (CSV) speichern…“ | desktop_formular.py:156, 157, 279 | _vorlage_speichern | Meldungen einlesen („Leere CSV-Vorlage speichern“) |
| F140 | Knopf „OMA-Export importieren…“ | desktop_formular.py:159, 160, 297 | _oma_importieren | Meldungen einlesen („Weitere Wege“) |
| F141 | Klappknopf „Andere Meldeformulare (Foto, Scan, Word) über ein KI-System einlesen“ | desktop_formular.py:226, 236 | _ki_umschalter → _ki_bereich_umschalten | Meldungen einlesen („Anleitung zeigen“) |
| F142 | Feld mit dem Prompt (nur lesen) und Knopf „Prompt kopieren“ | desktop_formular.py:198, 201, 202, 203, 206 | prompt_feld → _prompt_kopieren | Meldungen einlesen („Text kopieren“; Prompt selbst dort nicht sichtbar) |
| F143 | Kasten „Letzter Import (hh:mm Uhr)“ mit Text und Knopf „Kopieren“ | desktop_formular.py:241, 242, 245, 247, 248; desktop_import_meldungen.py:350 | letzter_import → letzten_import_zeigen, _letzten_import_kopieren | Meldungen einlesen |
| F144 | Statuszeile mit Speicherort | desktop_formular.py:150, 129 | formular_status_label | Meldungen einlesen |
| F145 | Letzten Import-Ordner merken, Start in „Downloads“ | desktop_gemeinsam.py:243, 250 | _import_startordner | Meldungen einlesen |

## Reiter Zeitplan

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F146 | Feld für die Startzeit des Zeitplans (Enter oder Verlassen übernimmt) | desktop_zeitplan.py:232, 233, 240, 241, 753 | zeitplan_start → _start_uebernehmen | Zeitplan („Zeiten ändern“) |
| F147 | Knopf „Startzeit speichern“ | desktop_zeitplan.py:235, 236, 750 | _start_speichern | Zeitplan („Zeiten ändern“) |
| F148 | Feld für die Standarddauer je Prüfung | desktop_zeitplan.py:244 | standard_dauer | Zeitplan („Zeiten ändern“) |
| F149 | Feld für den Mindestabstand (speichert sofort) | desktop_zeitplan.py:253, 265, 483 | mindestabstand → _mindestabstand_speichern | Zeitplan („Zeiten ändern“) |
| F150 | Knopf „Richter hinzufügen“ | desktop_zeitplan.py:267, 268, 807 | _richter_hinzufuegen | Zeitplan („Weitere Aktionen“) |
| F151 | Knopf „Automatisch verteilen…“ | desktop_zeitplan.py:270, 271, 874 | verteilen_btn → _automatisch_verteilen | Zeitplan |
| F152 | Knopf „Zeitplan (PDF)…“ | desktop_zeitplan.py:273, 274, 1130 | _pdf_exportieren | Zeitplan („Drucken (PDF)“) |
| F153 | Knopf „Ablageort öffnen“ | desktop_zeitplan.py:276, 278 | ablageort_btn | **Ohne Platz** (O23) |
| F154 | Hinweis „Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr …“ | desktop_zeitplan.py:211, 463, 472 | freitag_hinweis | **Ohne Platz** (O16) |
| F155 | Übernahme der Richter aus den Veranstaltungsdaten beim ersten Anzeigen | desktop_zeitplan.py:383 | showEvent | Zeitplan |
| F156 | Leiste „Offene Starts“ (eingeplant, offen, Überschneidungen) | desktop_zeitplan.py:330, 334, 496 | _offene_starts_label | Zeitplan („Noch nicht eingeplant“; schon Eingeplantes dort nicht aufgezählt) |
| F157 | Hinweis „Noch keine Richter angelegt - über „Richter hinzufügen“ starten.“ | desktop_zeitplan.py:440 | hinweis | Zeitplan |
| F158 | Überschneidungen rot markiert | desktop_zeitplan.py:661, 720 | _block_liste, _zeile_listenelement | Zeitplan |
| F159 | Je Richter: Pfeil nach links | desktop_zeitplan.py:601, 605, 835 | _richter_verschieben(-1) | **Ohne Platz** (O15) |
| F160 | Je Richter: Pfeil nach rechts | desktop_zeitplan.py:606, 610, 835 | _richter_verschieben(1) | **Ohne Platz** (O15) |
| F161 | Je Richter: „Umbenennen…“ | desktop_zeitplan.py:611, 612, 823 | _richter_umbenennen | Zeitplan (Menü am Richter) |
| F162 | Je Richter: „Groß anzeigen“ / „Alle Richter zeigen“ | desktop_zeitplan.py:616, 621, 637, 653, 656 | _gross_anzeigen | Zeitplan (Menü am Richter, nur angedeutet) |
| F163 | Je Richter: „Hoch“ | desktop_zeitplan.py:565, 566, 1060 | _eintrag_verschieben(-1) | Zeitplan („Früher“) |
| F164 | Je Richter: „Runter“ | desktop_zeitplan.py:567, 568, 1060 | _eintrag_verschieben(1) | Zeitplan („Später“) |
| F165 | Je Richter: „Bearbeiten…“ (Dauer bzw. Pause) | desktop_zeitplan.py:569, 570, 1075, 1097 | _eintrag_bearbeiten | Zeitplan („Dauer ändern“/„Pause ändern“) |
| F166 | Je Richter: „Entfernen“ | desktop_zeitplan.py:571, 572, 1110 | _eintrag_entfernen | Zeitplan („Aus dem Zeitplan nehmen“) |
| F167 | Je Richter: „Prüfungsblock hinzufügen…“ | desktop_zeitplan.py:582, 583, 1001 | _pruefungsblock_hinzufuegen | Zeitplan (Menü am Richter) |
| F168 | Je Richter: „Pause hinzufügen…“ | desktop_zeitplan.py:584, 585, 1012 | _pause_hinzufuegen | Zeitplan |
| F169 | Je Richter: „Richter löschen“ | desktop_zeitplan.py:586, 587, 843 | _richter_loeschen | Zeitplan („Richter entfernen“) |
| F170 | Block in der Spalte eines Richters mit der Maus verschieben | desktop_zeitplan.py:145, 147, 665, 1044, 555 | _BlockListe.dropEvent → _eintrag_ziehen | Zeitplan (neu auch zu anderem Richter) |
| F171 | Statuszeile | desktop_zeitplan.py:205 | status_label | Zeitplan (Fußleiste) |

## Fenster zum Zeitplan

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F172 | Prüfungsblock: „Art*“ | desktop_dialoge_planung.py:48, 64 | PruefungsblockDialog.art | Zeitplan („Prüfungsblock hinzufügen“) |
| F173 | Prüfungsblock: „Leistungsklasse*“ | desktop_dialoge_planung.py:51, 65 | stufe | Zeitplan („Prüfungsblock hinzufügen“) |
| F174 | Prüfungsblock: „Disziplin*“ | desktop_dialoge_planung.py:54, 66 | disziplin | Zeitplan („Prüfungsblock hinzufügen“) |
| F175 | Prüfungsblock: „Dauer je Teilnehmer*“ | desktop_dialoge_planung.py:57, 67 | dauer_minuten | Zeitplan (erst danach über „Dauer ändern“) |
| F176 | Prüfungsblock: Hinweistext, „OK“, „Abbrechen“ | desktop_dialoge_planung.py:69, 77, 78, 79 | buttons | Zeitplan („Prüfungsblock hinzufügen“) |
| F177 | Pause: „Dauer*“ | desktop_dialoge_planung.py:103, 113 | PauseDialog.dauer_minuten | Zeitplan („Pause hinzufügen“) |
| F178 | Pause: „Bezeichnung“ | desktop_dialoge_planung.py:108, 109, 114 | bezeichnung | Zeitplan („Pause hinzufügen“) |
| F179 | Pause: Bei allen Richtern einfügen, um (mit Uhrzeit) | desktop_dialoge_planung.py:123, 124, 125, 128, 134 | fuer_alle, uhrzeit | Zeitplan („Pause hinzufügen“) |
| F180 | Pause: genau um diese Uhrzeit beginnen (sonst direkt nach dem Block davor) | desktop_dialoge_planung.py:136, 138, 139 | genau | Zeitplan („Pause hinzufügen“) |
| F181 | Pause: Hinweistext, „OK“, „Abbrechen“ | desktop_dialoge_planung.py:140, 148, 150, 151, 152 | _pruefen_und_akzeptieren | Zeitplan („Pause hinzufügen“) |
| F182 | Automatisch verteilen: Mittagspause einplanen um (mit Uhrzeit) | desktop_dialoge_planung.py:195, 196, 197, 203, 204, 218 | VerteilenDialog.mit_pause, uhrzeit | Zeitplan („Automatisch verteilen“) |
| F183 | Automatisch verteilen: „Dauer der Mittagspause“ | desktop_dialoge_planung.py:199 | dauer_minuten | Zeitplan („Automatisch verteilen“) |
| F184 | Automatisch verteilen: genau um diese Uhrzeit beginnen (sonst direkt nach dem Block davor) | desktop_dialoge_planung.py:215 | pause_genau | Zeitplan („Automatisch verteilen“) |
| F185 | Automatisch verteilen: Hinweistexte, „OK“, „Abbrechen“ | desktop_dialoge_planung.py:187, 219, 226, 228, 229 | _pruefen_und_akzeptieren | Zeitplan („Automatisch verteilen“) |

## Reiter Ergebniserfassung

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F186 | Auswahlfeld „Filter Art/LK“ | desktop_ergebnis.py:240, 244, 1054 | filter_combo → _filter_anwenden | Ergebnisse eintragen |
| F187 | Feld „Filter Start-Nr.“ | desktop_ergebnis.py:246, 247, 249 | filter_startnummer | Ergebnisse eintragen (gemeinsames Suchfeld) |
| F188 | Feld „Suche“ (Name oder Hund) | desktop_ergebnis.py:252, 253, 256 | filter_name | Ergebnisse eintragen |
| F189 | Punktezellen Suche/Anzeige je Disziplin: Lostippen, Klick, Doppelklick, F2; Enter übernimmt und bleibt in der Zelle | desktop_ergebnis.py:220; desktop_ergebnis_zellen.py:553, 554, 563, 594, 595 | _PunkteDelegate, _zelle_geaendert | Ergebnisse eintragen (Enter: Fachfrage 3) |
| F190 | Esc verwirft die Eingabe in der Zelle | desktop_ergebnis_zellen.py:563 | _PunkteFeld.keyPressEvent | Ergebnisse eintragen (laut ERGEBNIS.md bewusst offen) |
| F191 | Tab/Umschalt+Tab springen nur durch bedienbare Zellen | desktop_ergebnis_zellen.py:643, 728 | _ErgebnisTabelle.keyPressEvent | Ergebnisse eintragen |
| F192 | Entf/Rücktaste leert eine Punktezelle bzw. nimmt Disqualifikation/Abbruch zurück | desktop_ergebnis_zellen.py:728, 732 | _GrundItem.setGrund(None) | Ergebnisse eintragen |
| F193 | Auswahl „Disqualifiziert“ mit Grund (ein Klick oder Leertaste klappt auf) | desktop_ergebnis.py:219, 1333; desktop_ergebnis_zellen.py:347, 358, 461, 463 | _AbbruchDelegate, _abbruch_mit_einem_klick | Ergebnisse eintragen |
| F194 | Auswahl „Abbruch“ mit Grund | desktop_ergebnis.py:219, 1333; desktop_ergebnis_zellen.py:347, 461 | _AbbruchDelegate | Ergebnisse eintragen |
| F195 | Punktezellen bei Disqualifikation gesperrt | desktop_ergebnis.py:1379 | _zeilenstatus_setzen | Ergebnisse eintragen |
| F196 | Hinweis bei Komma oder unerlaubtem Zeichen | desktop_ergebnis_zellen.py:610; desktop_ergebnis.py:292, 1245 | hinweis_label, _eingabe_abgelehnt | Ergebnisse eintragen |
| F197 | Hinweis bei zu hohem Wert, schon beim Tippen | desktop_ergebnis_zellen.py:613; desktop_ergebnis.py:301, 1282 | zu_hoch_label, _wert_beim_tippen_pruefen | Ergebnisse eintragen |
| F198 | Knopf „Alle Ergebnisse speichern“ | desktop_ergebnis.py:259, 262; desktop_ergebnis_speichern.py:89 | speichern_btn → alle_speichern | Ergebnisse eintragen („n Änderungen speichern“) |
| F199 | Strg+S speichert | desktop_ergebnis.py:267, 269 | speichern_kuerzel | Ergebnisse eintragen |
| F200 | Knopf „Liste aktualisieren“ (mit Rückfrage, verwirft Eingaben) | desktop_ergebnis.py:271, 272, 1041 | aktualisieren_btn → _aktualisieren_mit_rueckfrage | Ergebnisse eintragen („Liste neu laden (deine Eingaben bleiben)“) |
| F201 | Knopf „Bewertungsbogen (PDF)…“ | desktop_ergebnis.py:275, 278, 281 | bewertungsbogen_btn → _bewertungsbogen_exportieren | Ergebnisse eintragen (Fußleiste) |
| F202 | Knopf „Ablageort öffnen“ | desktop_ergebnis.py:279, 280 | ablageort_btn | Ergebnisse eintragen („Ordner mit Ausdrucken öffnen“) |
| F203 | Sortieren per Klick auf jeden Spaltenkopf | desktop_ergebnis.py:233, 926 | _spalte_geklickt | Ergebnisse eintragen (Nr., Name); übrige Spalten: O6 |
| F204 | Rechtsklickmenü (Bewertungsbogen, Speichern, Aktualisieren) | desktop_ergebnis.py:282; desktop_gemeinsam.py:453 | _kontextmenue_aus_knoepfen | **Ohne Platz** (O7) |
| F205 | Rechtsklick „Notiz zu <Disziplin> …“ | desktop_ergebnis.py:1098, 1107 | notiz_menue_eintraege → notiz_bearbeiten | **Ohne Platz** (O5) |
| F206 | Doppelklick auf das Notiz-Symbol in der Zelle | desktop_ergebnis_zellen.py:702 | _PunkteDelegate.editorEvent | **Ohne Platz** (O5) |
| F207 | Notiz-Fenster: Textfeld mit Zeichenzähler, „OK“, „Abbrechen“ | desktop_ergebnis_zellen.py:139, 141, 142, 143, 146, 147 | _NotizDialog.feld | **Ohne Platz** (O5) |
| F208 | Gelbe Zeile und Status „nicht gespeichert“, „noch kein Ergebnis“, „gespeichert“, „disqualifiziert“, „Abbruch“ | desktop_ergebnis.py:1379, 321 | _zeilenstatus_setzen | Ergebnisse eintragen |
| F209 | Übertrag der Disqualifikation auf weitere Starts desselben Hundes (ab 01.01.2027) | desktop_ergebnis_speichern.py:234, 397 | _weitere_starts_disqualifiziert | Ergebnisse eintragen (wird durch die neue DQ-Regel ersetzt) |
| F210 | Status- und Hinweiszeilen | desktop_ergebnis.py:287 | status_label | Ergebnisse eintragen |

## Reiter Auswertung

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F211 | Tabelle „Start-Nr., Leistungsklasse, Name, Hund, Gesamtpunkte, Wertnote, Platzierung“ | desktop_auswertung.py:154, 408 | tabelle → _rendern | Rangliste (je Prüfung eine Karte) |
| F212 | Sortieren per Klick auf den Spaltenkopf | desktop_auswertung.py:168, 257 | _spalte_geklickt | **Ohne Platz** (O3) |
| F213 | Auswahlfeld „Filter Art/LK“ | desktop_auswertung.py:171, 175 | filter_combo | Rangliste |
| F214 | Feld „Filter Start-Nr.“ | desktop_auswertung.py:177, 178, 180 | filter_startnummer | Rangliste (gemeinsames Suchfeld) |
| F215 | Feld „Suche“ (Name oder Hund) | desktop_auswertung.py:184, 185, 188 | filter_name | Rangliste |
| F216 | Knopf „Auswertung neu berechnen“ | desktop_auswertung.py:198, 199, 345 | aktualisieren_btn → aktualisieren | **Ohne Platz** (O4) |
| F217 | Knopf „Rangliste drucken (PDF)…“ (übernimmt den Filter Art/LK) | desktop_auswertung.py:204, 205, 335 | drucken_btn → _rangliste_drucken | Rangliste |
| F218 | Knopf „Stechen-Sieger festlegen…“ (nur Prüfungen bis 31.12.2026) | desktop_auswertung.py:210, 212, 290, 315 | stechen_btn → _stechen_sieger_festlegen | **Ohne Platz** (O1) |
| F219 | Knopf „Bewertungsbogen (PDF)…“ | desktop_auswertung.py:216, 219, 222, 274 | bewertungsbogen_btn → _bewertungsbogen_exportieren | **Ohne Platz** (O2) |
| F220 | Knopf „Ablageort öffnen“ | desktop_auswertung.py:220, 221 | ablageort_btn | **Ohne Platz** (O23) |
| F221 | Rechtsklickmenü (Bewertungsbogen, Stechen, Neu berechnen) | desktop_auswertung.py:223; desktop_gemeinsam.py:453 | _kontextmenue_aus_knoepfen | **Ohne Platz** (O7) |
| F222 | Anzeige der ausstehenden Starts und Hinweise zu geteilten Plätzen | desktop_auswertung.py:192, 496, 481 | ausstehend_label, _hinweise_setzen | Rangliste |
| F223 | Statuszeile | desktop_auswertung.py:227 | status_label | Rangliste |

## Reiter Übersicht

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F224 | Tabelle je Art/LK: Teilnehmer, Trümmerfeld, Flächensuche, Behältnisstrecke, Abteilungen | desktop_auswertung.py:574, 582, 584, 643 | tabelle | Richter & Behältnisse (Starts, Suchen); je Disziplin: O25 |
| F225 | Anzeige der mindestens nötigen Richter | desktop_auswertung.py:586 | richter_label | Richter & Behältnisse |
| F226 | Tabelle Behältnis-Bedarf mit Hinweis | desktop_auswertung.py:589, 599, 686 | behaeltnis_tabelle, behaeltnis_hinweis | Richter & Behältnisse („Vorgeschlagene Anzahl“) |
| F227 | Hinweis zur Mindestzahl je Prüfung | desktop_auswertung.py:608 | mindestzahl_label | Richter & Behältnisse |
| F228 | Knopf „Richter-Bedarf (PDF)…“ | desktop_auswertung.py:619, 621, 636 | richterbedarf_btn → _richterbedarf_exportieren | Richter & Behältnisse („Drucken (PDF)“) |
| F229 | Knopf „Ablageort öffnen“ | desktop_auswertung.py:622, 623, 624 | ablageort_btn | **Ohne Platz** (O23) |

## Reiter Abrechnung Leistungsrichter

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F230 | Feld „Vergütung je km (€):“ | desktop_abrechnung.py:94, 96, 185, 248 | km_satz_feld → _satz_geaendert | Richter abrechnen („Sätze ändern“) |
| F231 | Feld „Tagespauschale je Richter (€):“ | desktop_abrechnung.py:97, 99, 186, 248 | pauschale_feld → _satz_geaendert | Richter abrechnen („Sätze ändern“) |
| F232 | Zelle „Kilometer (Hin und zurück)“ je Richter | desktop_abrechnung.py:111, 122, 268 | tabelle → _zelle_geaendert | Richter abrechnen |
| F233 | Zelle „Satz je km (€)“ je Richter | desktop_abrechnung.py:111, 122, 268 | tabelle → _zelle_geaendert | **Ohne Platz** (O22) |
| F234 | Zelle „Tagespauschale (€)“ je Richter | desktop_abrechnung.py:111, 122, 268 | tabelle → _zelle_geaendert | Richter abrechnen |
| F235 | Knopf „Quittung…“ je Richter | desktop_abrechnung.py:210, 212, 312 | _quittung_exportieren | Richter abrechnen („Quittung (PDF)“) |
| F236 | Knopf „Übersicht als PDF…“ | desktop_abrechnung.py:132, 133, 296 | uebersicht_btn → _uebersicht_exportieren | Richter abrechnen |
| F237 | Knopf „Export als CSV…“ | desktop_abrechnung.py:134, 139, 303 | csv_btn → _csv_exportieren | Richter abrechnen |
| F238 | Knopf „Ablageort öffnen“ | desktop_abrechnung.py:140, 141, 320 | ablageort_btn → _ablageort_oeffnen | **Ohne Platz** (O23) |
| F239 | Gesamtsumme, Hinweis ohne Richter, Status bei ungültiger Zahl (alter Wert bleibt) | desktop_abrechnung.py:124, 128, 159 | gesamt_label, leer_label, status_label | Richter abrechnen |

## Reiter Verwaltung

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F240 | Knopf „Veranstaltungsdaten bearbeiten…“ | desktop_verwaltung.py:87, 89, 358 | _veranstaltung_bearbeiten | Termindaten („Bearbeiten“) |
| F241 | Anzeige des Stands der Checkliste | desktop_verwaltung.py:119, 273 | checkliste_stand | Überblick, Checkliste |
| F242 | Knopf „Kategorie hinzufügen…“ | desktop_verwaltung.py:120, 121, 315 | _checkliste_kategorie_hinzufuegen | Checkliste („Liste anpassen“) |
| F243 | Knopf „Alle Haken entfernen“ | desktop_verwaltung.py:122, 123, 350 | _checkliste_zuruecksetzen | Checkliste („Liste anpassen“, Menü) |
| F244 | Knopf „Ausgeblendetes zeigen (n)“ | desktop_verwaltung.py:124, 126, 342 | checkliste_einblenden_btn → _checkliste_alle_einblenden | Checkliste („Liste anpassen“, Menü) |
| F245 | Knopf „Checkliste (PDF)…“ | desktop_verwaltung.py:146, 148, 162 | checkliste_pdf_btn → _checkliste_exportieren | Checkliste („Drucken (PDF)“) |
| F246 | Knopf „Ablageort öffnen“ | desktop_verwaltung.py:149, 150 | ablageort_btn | **Ohne Platz** (O23) |
| F247 | Kategorie auf- und zuklappen | desktop_verwaltung.py:217, 258, 265 | _checkliste_klappen | Checkliste |
| F248 | Haken je Punkt (speichert sofort) | desktop_verwaltung.py:227, 228, 281 | _checkliste_geaendert | Checkliste |
| F249 | „✕“ an einem vorgegebenen Punkt: ausblenden | desktop_verwaltung.py:231, 238, 330 | _checkliste_ausblenden(„Punkt“) | Checkliste („Entfernen“) |
| F250 | „✕“ an einem eigenen Punkt: löschen | desktop_verwaltung.py:231, 235, 326 | _checkliste_punkt_loeschen | **Ohne Platz** (O17) |
| F251 | Knopf „Punkt hinzufügen…“ | desktop_verwaltung.py:242, 243, 320 | _checkliste_punkt_hinzufuegen | Checkliste („Liste anpassen“) |
| F252 | Knopf „Kategorie löschen“ (eigene) | desktop_verwaltung.py:246, 247, 345 | _checkliste_kategorie_loeschen | **Ohne Platz** (O17) |
| F253 | Knopf „Kategorie ausblenden“ (vorgegebene) | desktop_verwaltung.py:249, 250, 330 | _checkliste_ausblenden(„Kategorie“) | Checkliste („Liste anpassen“) |
| F254 | Statuszeile | desktop_verwaltung.py:105 | status_label | Checkliste, Termindaten |

## Fenster Termin anlegen / Veranstaltungsdaten

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F255 | Feld „Austragender Verein*“ | desktop_dialoge_termin.py:804, 817, 951 | verein | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F256 | Feld „Vereins-Nr.“ | desktop_dialoge_termin.py:834, 952 | vereins_nr | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F257 | Feld „Ort“ | desktop_dialoge_termin.py:818, 953 | ort | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F258 | Feld Datum* (TT.MM.JJJJ), Jahr wird ergänzt | desktop_dialoge_termin.py:819, 820, 823, 954 | datum | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F259 | Feld „Prüfungsnummer“ | desktop_dialoge_termin.py:835, 956 | pruefungsnummer | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F260 | Feld „Prüfungsleiter“ | desktop_dialoge_termin.py:841, 957 | pruefungsleiter | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F261 | Feld „Richter und Angebot übernehmen aus:“ | desktop_dialoge_termin.py:960, 999, 1008 | vorlage_combo → _vorlage_gewaehlt | Startfenster („Neuen Termin anlegen“) |
| F262 | Feld „Richter 1“ | desktop_dialoge_termin.py:836, 961 | wertungsrichter_1 | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F263 | Feld „Richter 2“ | desktop_dialoge_termin.py:837, 962 | wertungsrichter_2 | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F264 | Feld „Richter 3“ | desktop_dialoge_termin.py:838, 963 | wertungsrichter_3 | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F265 | Feld „Richter 4“ | desktop_dialoge_termin.py:839, 964 | wertungsrichter_4 | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F266 | Feld „Richter 5“ | desktop_dialoge_termin.py:840, 965 | wertungsrichter_5 | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F267 | Feld Prüfungsgebühr ED (€) | desktop_dialoge_termin.py:815, 842, 966 | pruefungsgebuehr_ed | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F268 | Feld Prüfungsgebühr DK (€) | desktop_dialoge_termin.py:815, 843, 967 | pruefungsgebuehr_dk | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F269 | Feld „Verband“ | desktop_dialoge_termin.py:844, 968 | verband | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F270 | Feld Meldestelle (mehrzeilig) | desktop_dialoge_termin.py:845, 846, 969 | meldestelle | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F271 | Feld Angebotene Prüfungen (für das Anmeldeformular): ein Haken je Prüfung | desktop_dialoge_termin.py:855, 858 | pruefung_checkboxen | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |
| F272 | Feld „Startnummern-Bereiche: Standardgröße“ | desktop_dialoge_termin.py:869, 875 | standard_groesse | **Ohne Platz** (O18) |
| F273 | Feld Startnummern-Bereiche: Knopf „Für alle übernehmen“ | desktop_dialoge_termin.py:878, 879 | standard_uebernehmen_btn → _standardgroesse_uebernehmen | **Ohne Platz** (O18) |
| F274 | Feld Startnummern-Bereiche: Knopf „Bereiche automatisch festlegen“ | desktop_dialoge_termin.py:880, 881, 1164 | automatisch_btn → _bereiche_automatisch_festlegen | Termindaten |
| F275 | Feld „Startnummern-Bereiche: Anzahl je Prüfung“ | desktop_dialoge_termin.py:904, 905 | anzahl_feld | **Ohne Platz** (O18) |
| F276 | Feld „Startnummern-Bereiche: von/bis je Prüfung“ | desktop_dialoge_termin.py:909, 928 | nummer_feld → _anzahl_aus_bereich | **Ohne Platz** (O18) |
| F277 | Feld „Bereiche nur für angehakte Prüfungen sichtbar“ | desktop_dialoge_termin.py:932, 942 | _bereichszeilen_anpassen | Termindaten |
| F278 | Feld Speicherort* (Vorschlag aus Verein und Datum) | desktop_dialoge_termin.py:976, 978, 979, 980, 989 | pfad_feld → _pfad_vorschlagen | **Ohne Platz** (O19) |
| F279 | Feld Knopf „Durchsuchen…“ | desktop_dialoge_termin.py:983, 984, 1271 | durchsuchen_btn → _durchsuchen | **Ohne Platz** (O19) |
| F280 | Feld „Anzeige der geltenden Prüfungsordnung zum Datum“ | desktop_dialoge_termin.py:830, 832, 955 | po_hinweis → _po_hinweis_aktualisieren | Termindaten (Zeile „Prüfungsordnung“) |
| F281 | Feld Knöpfe „OK“ (mit allen Prüfungen), „Abbrechen“ | desktop_dialoge_termin.py:1056, 1057, 1058 | _pruefen_und_akzeptieren | Termindaten („Bearbeiten“), Startfenster („Neuen Termin anlegen“) |

## Reiter Ausdrucke/Export

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F282 | Knopf „Anmeldeformular (PDF)…“ | desktop_auswertung.py:804, 805, 843 | _anmeldeformular_exportieren | Ausdrucke |
| F283 | Knopf „Ergebnisliste (PDF)…“ | desktop_auswertung.py:804, 805, 860 | _ergebnisliste_exportieren | Ausdrucke |
| F284 | Knopf „Ergebnisliste zum Ausfüllen (PDF, leer)…“ | desktop_auswertung.py:804, 805, 889 | _leere_ergebnisliste_exportieren | Ausdrucke |
| F285 | Knopf „Etiketten (PDF)…“ | desktop_auswertung.py:804, 805, 869 | _etiketten_exportieren | Ausdrucke |
| F286 | Knopf „Etiketten Behältnisse (PDF)…“ | desktop_auswertung.py:804, 805, 876 | _behaeltnis_etiketten_exportieren | Ausdrucke |
| F287 | Knopf „Statistik (PDF)…“ | desktop_auswertung.py:804, 805, 896 | _statistik_exportieren | Ausdrucke |
| F288 | Knopf „Übersicht für Prüfungsleitung (PDF)…“ | desktop_auswertung.py:804, 805, 903 | _pruefungsleitung_exportieren | Ausdrucke |
| F289 | Knopf „Chipnummernliste (PDF)…“ | desktop_auswertung.py:804, 805, 910 | _chipliste_exportieren | Ausdrucke |
| F290 | Knopf „Richter-Bedarf (PDF)…“ | desktop_auswertung.py:804, 805, 917 | _leistungsrichter_exportieren | Ausdrucke |
| F291 | Knopf „Abrechnung Leistungsrichter (PDF)…“ | desktop_auswertung.py:804, 805, 846 | _abrechnung_exportieren | Ausdrucke |
| F292 | Knopf „Checkliste (PDF)…“ | desktop_auswertung.py:804, 805, 853 | _checkliste_exportieren | Ausdrucke |
| F293 | Knopf „Zeitplan (PDF)…“ | desktop_auswertung.py:804, 805, 924 | _zeitplan_exportieren | Ausdrucke |
| F294 | Knopf „Bewertungsbögen – alle Teilnehmer (PDF)…“ | desktop_auswertung.py:804, 805, 927 | _bewertungsboegen_exportieren | Ausdrucke |
| F295 | Knopf „Teilnehmerliste speichern (CSV, für Excel)…“ | desktop_auswertung.py:804, 805, 831 | _teilnehmerliste_exportieren | Ausdrucke |
| F296 | Kästchen „Dateien ohne Nachfrage im Ablageort speichern“ | desktop_auswertung.py:777, 782 | ohne_nachfrage_check | Einstellungen (Kästchen in Ausdrucke entfällt im Entwurf) |
| F297 | Knopf „Ablageort öffnen“ | desktop_auswertung.py:784, 785, 822 | _ablageort_oeffnen | Ausdrucke („Ordner öffnen“) |
| F298 | Kurztexte und Statuszeile | desktop_auswertung.py:771, 808 | status_label | Ausdrucke |

## Fenster zu den Ausdrucken

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F299 | Bewertungsbögen: Liste der Prüfungen mit Haken | desktop_dialoge_planung.py:275, 304 | BewertungsbogenAuswahlDialog.liste | Ausdrucke („vorher Prüfungen auswählen“, Fenster nicht gezeichnet) |
| F300 | Bewertungsbögen: „Alle auswählen“, „Keine auswählen“ | desktop_dialoge_planung.py:282, 283, 284, 285 | _alle_umschalten | Ausdrucke (Fenster nicht gezeichnet) |
| F301 | Bewertungsbögen: „Dreikampf: ein Blatt je Disziplin (Trümmerfeld, Fläche, Behältnis)“, „OK“, „Abbrechen“ | desktop_dialoge_planung.py:293, 299, 300, 301 | je_disziplin | Ausdrucke (Fenster nicht gezeichnet) |
| F302 | Etiketten Behältnisse: „Etikettenbogen (Klebeetiketten, ohne Linien)“ / „Normales Papier (mit Schnittlinien zum Ausschneiden)“ | desktop_dialoge_planung.py:342, 343, 363 | BehaeltnisEtikettenDialog.bogen, papier | Ausdrucke (Fenster nicht gezeichnet) |
| F303 | Etiketten Behältnisse: „Breite eines Etiketts“, „Höhe eines Etiketts“, „Rand links“, „Rand oben“ | desktop_dialoge_planung.py:347, 354, 355, 356, 357, 365, 367, 370, 371, 372, 373 | breite, hoehe, rand_links, rand_oben | Ausdrucke (Fenster nicht gezeichnet) |
| F304 | Etiketten Behältnisse: laufender Hinweis, „OK“, „Abbrechen“ | desktop_dialoge_planung.py:358, 375, 376, 377 | hinweis, buttons | Ausdrucke (Fenster nicht gezeichnet) |
| F305 | Einzelner Bewertungsbogen beim Dreikampf: „Zwei Seiten“, „Drei Blätter (je Disziplin)“, „Abbrechen“ | desktop_gemeinsam.py:382, 386, 387, 388 | _bewertungsbogen_fuer_teilnehmer | Teilnehmer, Ergebnisse eintragen (Frage nicht gezeichnet) |
| F306 | Meldung nach dem Speichern: „PDF öffnen“ / „Datei öffnen“, „Ordner zeigen“, „OK“ | desktop_gemeinsam.py:228, 229, 230 | _datei_gespeichert_melden | alle Ansichten mit Ausdruck |
| F307 | Speichern ohne Nachfrage: freie Nummer „ (2)“ statt Überschreiben | desktop_gemeinsam.py:286, 297 | _freier_dateipfad, _speicherort_waehlen | alle Ansichten mit Ausdruck |

## Reiter Datensicherung

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F308 | Knopf „Sicherung erstellen…“ | desktop_verwaltung.py:420, 421, 564 | _sicherung_erstellen | Datensicherung |
| F309 | Fenster dazu: „Mit Passwort schützen“, „Passwort:“, „Passwort wiederholen:“, „OK“, „Abbrechen“ | desktop_dialoge_termin.py:657, 659, 663, 667, 668, 671, 672, 674, 685, 686, 687 | SicherungErstellenDialog.passwort_checkbox, passwort_feld, passwort_wiederholen_feld | Datensicherung (dort nur ein Passwortfeld, Wiederholung: O28) |
| F310 | Frage bei geöffnetem Termin außerhalb des Ordners: „Mitsichern“, „Ohne ihn fortfahren“, „Abbrechen“ | desktop_verwaltung.py:553, 554, 555, 537 | _mitsichern_abfragen | Datensicherung |
| F311 | Knopf „Sicherung wiederherstellen…“ (Passwort bis zu dreimal) | desktop_verwaltung.py:423, 424, 613, 663 | _sicherung_wiederherstellen | Datensicherung („Ganze Sicherung“) |
| F312 | Frage je vorhandenem Termin: „Überschreiben“, „Als Kopie importieren“, „Überspringen“ | desktop_verwaltung.py:742, 743, 744, 725 | _konflikt_abfragen | Datensicherung |
| F313 | Knopf „Ergebnisse aus automatischer Kopie wiederherstellen…“ | desktop_verwaltung.py:428, 432, 490 | ergebnisse_aus_kopie_btn → _ergebnisse_aus_kopie_holen | Datensicherung („Frühere Ergebnisse“) |
| F314 | Reiter in der Demo gesperrt, Tooltip „Während der Demoprüfung gesperrt …“ | app.py:818 | _termin_setzen(demo=True) | Datensicherung und Richter am Handy (Fachfrage 5) |
| F315 | Statuszeile | desktop_verwaltung.py:438 | status_label | Datensicherung |

## Web-Version (Gruppe im Reiter Datensicherung) und Fenster dazu

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F316 | Knopf „Ins Web veröffentlichen…“ | desktop_verwaltung.py:443, 444, 450, 451; desktop_web.py:846 | web_veroeffentlichen_btn → termin_veroeffentlichen | Richter am Handy |
| F317 | Knopf „Ergebnisse aus Web holen…“ | desktop_verwaltung.py:452, 453; desktop_web.py:936 | web_holen_btn → ergebnisse_aus_web_holen | Richter am Handy |
| F318 | Knopf „Web-Verbindung…“ | desktop_verwaltung.py:454, 456; desktop_web.py:656 | web_verbindung_btn → verbindung_einrichten | Richter am Handy („Verbindung einrichten“/„prüfen“) |
| F319 | Web-Verbindung: „Adresse:“ | desktop_web.py:285, 292, 293, 326, 359, 362 | WebVerbindungsDialog.adresse_feld | **Ohne Platz** (O24) |
| F320 | Web-Verbindung: „Benutzername:“ | desktop_web.py:294, 327, 363 | benutzer_feld | **Ohne Platz** (O24) |
| F321 | Web-Verbindung: Passwort: (leer lassen behält das gespeicherte) | desktop_web.py:295, 303, 306, 328, 329, 386, 388, 390, 552 | passwort_feld | **Ohne Platz** (O24) |
| F322 | Web-Verbindung: „Haken zum Merken des Passworts“ | desktop_web.py:299, 330, 332, 211, 214 | merken_check | **Ohne Platz** (O24) |
| F323 | Web-Verbindung: Anzeige „Fingerabdruck des Serverzertifikats (SHA-256):“ | desktop_web.py:308, 333 | fingerabdruck_label | **Ohne Platz** (O24) |
| F324 | Web-Verbindung: Knopf „Fingerabdruck vom Server holen…“ | desktop_web.py:313, 314, 465 | fingerabdruck_btn → _fingerabdruck_holen | **Ohne Platz** (O24) |
| F325 | Web-Verbindung: Knopf „Verbindung testen“ | desktop_web.py:315, 316 | test_btn → _testen | **Ohne Platz** (O24) |
| F326 | Web-Verbindung: Knopf „Gemerktes Passwort löschen…“ (bis 12/2026 „Gespeichertes Passwort vergessen“) | desktop_web.py:317, 318 | vergessen_btn → _vergessen | **Ohne Platz** (O24) |
| F327 | Web-Verbindung: Status, „OK“, „Abbrechen“ | desktop_web.py:319, 335, 336, 337 | _uebernehmen | **Ohne Platz** (O24) |
| F328 | Passwort-Abfrage: Feld, Merken-Haken, „OK“, „Abbrechen“ | desktop_web.py:227, 230, 232, 235, 236, 237, 247 | _PasswortDialog | Richter am Handy (nicht gezeichnet) |
| F329 | Wartefenster mit Knopf „Abbrechen“ | desktop_web.py:137, 143, 144, 158 | im_hintergrund | Richter am Handy (nicht gezeichnet) |
| F330 | Auswahl des Termins auf dem Server | desktop_web.py:903, 916 | _termin_waehlen | Richter am Handy (nicht gezeichnet) |
| F331 | Bericht nach dem Holen mit „Schließen“ | desktop_web.py:804, 807, 810, 811 | WebBerichtDialog | Richter am Handy (nicht gezeichnet) |
| F332 | Web-Passwort im Arbeitsspeicher gilt nur bis zum Terminwechsel | desktop_web.py:645; app.py:804 | passwort_vergessen | Richter am Handy |

## Fenster Hilfe, Version, Lizenzen

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F333 | Suchfeld „In der Hilfe suchen, z. B. „Startnummer“ oder „Pause““ mit Trefferzahl | desktop_hilfe.py:502, 503, 505, 506, 513 | HilfeDialog.suchfeld → _treffer_markieren | Hilfe |
| F334 | Knopf „Weiter“ bzw. Enter: nächster Treffer | desktop_hilfe.py:510, 512 | weitersuchen | **Ohne Platz** (O13) |
| F335 | Strg+F: ins Suchfeld | desktop_hilfe.py:518 | QShortcut Find | Hilfe |
| F336 | Hilfetext mit Inhaltsverzeichnis zum Anklicken und Abschnitt „PO Stand“ | desktop_hilfe.py:497, 438, 444 | anzeige | Hilfe (Karten und „Häufige Fragen“) |
| F337 | Öffnen beim passenden Abschnitt | desktop_hilfe.py:460, 535 | _hilfe_anker | **Ohne Platz** (O13) |
| F338 | Knopf „Schließen“ | desktop_hilfe.py:520, 522 | accept | entfällt (Ansicht statt Fenster) |
| F339 | Version: Knopf „Nach Updates suchen“ | desktop_programm.py:280, 281, 282, 273, 284, 330, 375 | _updates_btn → _updates_pruefen | Einstellungen („Programm“) |
| F340 | Version: Knopf „Neue Version herunterladen (GitHub öffnen)“ | desktop_programm.py:292, 293, 410 | _download_btn → _releases_seite_oeffnen | **Ohne Platz** (O20) |
| F341 | Version: Knopf „Download-Seite im Browser öffnen“ | desktop_programm.py:296, 297 | _releases_seite_oeffnen | **Ohne Platz** (O20) |
| F342 | Version: Knopf „Lizenzen anzeigen“ | desktop_programm.py:222, 223 | LizenzDialog | Einstellungen („Programm“) |
| F343 | Version: Knopf „Diagnose kopieren“ | desktop_programm.py:306, 313, 314, 318, 324 | _diagnose_kopieren | **Ohne Platz** (O20) |
| F344 | Version: Knopf „Protokoll-Ordner öffnen“ | desktop_programm.py:315, 316 | _ordner_zeigen | **Ohne Platz** (O20) |
| F345 | Version: Angaben und Knopf „Schließen“ | desktop_programm.py:210, 216, 221, 229, 242, 243 | VersionDialog | Einstellungen („Programm“) |
| F346 | Lizenzen: Textfeld und Knopf „Schließen“ | desktop_programm.py:153, 173, 178, 179 | LizenzDialog.text_feld | Einstellungen („Programm“) |

## Demoprüfung

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F347 | Knopf „Weiter“ / „Weiter (n)“ / „Fertig“, auch Enter | desktop_demo_panel.py:192, 200, 204 | weiter_btn → _weiter_gedrueckt, _enter_gedrueckt | Demo |
| F348 | Knopf „Beenden“ mit Rückfrage | desktop_demo_panel.py:189, 191; desktop_demo.py:216, 215, 290 | beenden_btn → _beenden_nach_rueckfrage | Demo („Demo beenden“) |
| F349 | Fenster schließen beendet ohne Rückfrage | desktop_demo_panel.py:538 | closeEvent | Demo |
| F350 | Kästchen „Automatisch weiter“ (Countdown; hält bei eigener Eingabe an) | desktop_demo_panel.py:169, 188, 155; desktop_demo.py:162, 164, 165, 167, 217, 568 | auto_box → _auto_weiter_umgeschaltet | **Ohne Platz** (O26) |
| F351 | Knopf „Vorheriger Text“ | desktop_demo_panel.py:179, 183; desktop_demo.py:220, 221 | zurueck_btn → _rueckblick_zeigen | **Ohne Platz** (O26) |
| F352 | Derselbe Knopf ab Schritt 4: „Schritt zurück“ | desktop_demo_panel.py:305; desktop_demo.py:222 | zurueck_modus → schritt_zurueck | **Ohne Platz** (O26) |
| F353 | Zusatzknopf „Neue PO vorführen“ (Einführung, bis 31.12.2026) | desktop_demo_panel.py:164, 166; desktop_demo_schritte.py:355 | extra_btn → _neue_po_vorfuehren | **Ohne Platz** (O26) |
| F354 | Zusatzknopf „PDFs öffnen“ | desktop_demo_panel.py:164, 166; desktop_demo_schritte.py:740 | extra_btn → _pdf_oeffnen | **Ohne Platz** (O26) |
| F355 | 17 nummerierte Schritte und Einführung mit Markierung des Bedienelements, Fenster weicht aus | desktop_demo_schritte.py:61; desktop_demo_panel.py:60, 62, 84, 465; desktop_demo.py:214, 588 | _schritte_aufbauen, DemoMarkierung | Demo (Entwurf: 6 Schritte) |
| F356 | Sperren: Terminwechsel, Reiter Datensicherung, Strg+N, Web-Aktionen, OK/Abbrechen der Demo-Fenster | app.py:629, 818, 450; desktop_web.py:835; desktop_demo.py:644 | _demo_sperren, _vorbedingungen, _dialog_zeigen | Demo (Fachfrage 5) |
| F357 | Ende: alter Termin und alter Reiter kommen zurück | desktop_demo.py:209, 326, 709 | beenden, _alt_tab | Demo |

## Gemeinsame Fenster

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F358 | Fehlerfenster: „Fehlerbericht kopieren“, „Protokoll-Ordner öffnen“, „OK“ | desktop_gemeinsam.py:1620, 1628, 1631, 1632 | fehlerfenster_zeigen | bleibt |
| F359 | Import- und Vergabemeldung mit Listen: „Meldung kopieren und schließen“ | desktop_import_meldungen.py:332, 303 | _meldung_mit_listen | Meldungen einlesen, Teilnehmer |
| F360 | Abfrage Startnummern vergeben nach dem Import | desktop_import_meldungen.py:468, 495 | _startnummern_nach_import_anbieten | Meldungen einlesen |

## Automatische Meldungen, Rückfragen und Dateiauswahlen

| Nr. | Funktion (sichtbarer Wortlaut) | Fundstelle | Attribut/Methode | Neue Ansicht laut Plan |
|---|---|---|---|---|
| F361 | Rückfrage „Ungewöhnlich große Termin-Datei“: „ … “: … Trotzdem öffnen? | app.py:170 | _termin_oeffnen_mit_meldung | Fenster/Startfenster (bleibt) |
| F362 | Warnung „Termin lässt sich nicht öffnen“: „ … “: | app.py:183 | _termin_oeffnen_mit_meldung | Fenster/Startfenster (bleibt) |
| F363 | Warnung „Termin-Datei bereinigt“: Die Teilnehmer und Ergebnisse selbst sind unverändert. Stammt die Datei nicht von dir, prüfe die Ergebnisse bitte kurz. … D | app.py:192 | _fremdobjekte_melden | Fenster/Startfenster (bleibt) |
| F364 | Warnung „Demoprüfung nicht möglich“: Die Demoprüfung konnte nicht gestartet werden. | app.py:626 | HauptFenster._demo_starten | Fenster/Startfenster (bleibt) |
| F365 | Rückfrage Ja/Nein „Nicht alle Ergebnisse gespeichert“: Nicht alle Ergebnisse konnten automatisch gespeichert werden (siehe vorherige Meldung). Programm trotzdem beenden | app.py:713 | HauptFenster._beenden_vorbereiten | Fenster/Startfenster (bleibt) |
| F366 | Rückfrage Ja/Nein „Beenden nach dem Löschen“ | app.py:727 | HauptFenster._beenden_vorbereiten | Fenster/Startfenster (bleibt) |
| F367 | Hinweis „Termin auf einem USB-Stick / Netzlaufwerk“: Der Termin liegt auf einem … : … Solange das Programm geöffnet ist, den Datenträger nicht abziehen und die Verbindung nicht tr | app.py:883 | HauptFenster.laufwerk_hinweis_zeigen | Fenster/Startfenster (bleibt) |
| F368 | Warnung „Demoprüfung nicht möglich“: Die Demoprüfung konnte nicht gestartet werden. | app.py:930 | HauptFenster._termin_wechseln | Fenster/Startfenster (bleibt) |
| F369 | Warnung „Termin lässt sich nicht öffnen“: „ … “ ließ sich nicht anzeigen - die Datei enthält Angaben, die das Programm nicht verarbeiten kann. Der bisherige Te | app.py:951 | HauptFenster._termin_wechseln | Fenster/Startfenster (bleibt) |
| F370 | Hinweis „Neuer Termin entfernt“: Neuer Termin bleibt | app.py:982 | HauptFenster._neu_angelegten_termin_entfernen | Fenster/Startfenster (bleibt) |
| F371 | Rückfrage „Ungespeicherte Ergebnisse“ | app.py:1012 | HauptFenster._rueckfrage_ungespeichert | Fenster/Startfenster (bleibt) |
| F372 | Rückfrage Ja/Nein „Nicht alle Ergebnisse gespeichert“: Nicht alle Ergebnisse konnten gespeichert werden (siehe vorherige Meldung). … und diese ungespeicherten Änderun | app.py:1037 | HauptFenster._ungespeicherte_ergebnisse_klaeren | Fenster/Startfenster (bleibt) |
| F373 | Warnung „Datei nicht lesbar“: „ … “ ist … und lässt sich nicht als Termin-Datei lesen. | app.py:1388 | StartDialog._termin_oeffnen | Fenster/Startfenster (bleibt) |
| F374 | Warnung „Datei beschädigt“: „ … “ lässt sich nicht als Termin-Datei lesen. | app.py:1391 | StartDialog._termin_oeffnen | Fenster/Startfenster (bleibt) |
| F375 | Warnung „Termin gerade geöffnet“: Dieser Termin ist gerade im Hauptfenster geöffnet und kann deshalb nicht gelöscht werden. Bitte zuerst einen anderen Termin ö | app.py:1401 | StartDialog._termin_loeschen | Fenster/Startfenster (bleibt) |
| F376 | Rückfrage Ja/Nein „Termin löschen“: Termin … inklusive aller Teilnehmer- und Ergebnisdaten in den Papierkorb verschieben? Datei: | app.py:1411 | StartDialog._termin_loeschen | Fenster/Startfenster (bleibt) |
| F377 | Rückfrage Ja/Nein „Kein Papierkorb“: Der Termin … lässt sich nicht in den Papierkorb verschieben (z. B. auf einem USB-Stick oder Netzlaufwerk ohne Papierkorb, oder die | app.py:1420 | StartDialog._termin_loeschen | Fenster/Startfenster (bleibt) |
| F378 | Fehler „Löschen fehlgeschlagen“: Der Termin konnte nicht gelöscht werden. | app.py:1430 | StartDialog._termin_loeschen | Fenster/Startfenster (bleibt) |
| F379 | Dateiauswahl „Termin öffnen“: SHS-Termin (*.sqlite) | app.py:1452 | StartDialog._andere_datei_oeffnen | Fenster/Startfenster (bleibt) |
| F380 | Warnung „Demoprüfung nicht möglich“: Die Demoprüfung konnte nicht gestartet werden. | app.py:1472 | _startdialog_schleife | Fenster/Startfenster (bleibt) |
| F381 | Rückfrage Ja/Nein „Stechen offen“: sind mehrere punktgleich auf Platz 1 – das Stechen ist noch nicht eingetragen (Reiter „Auswertung“ → „Stechen-Sieger festlegen…“).… | desktop_auswertung.py:107 | _stechen_offen_bestaetigen | **Ohne Platz** (O1) |
| F382 | Hinweis „Kein Stechen“: Es gibt keinen Gleichstand um Platz 1. | desktop_auswertung.py:294 | AuswertungTab._stechen_sieger_festlegen | **Ohne Platz** (O1) |
| F383 | Auswahlfenster „Stechen-Sieger festlegen“: Wer hat das Stechen gewonnen? Er wird 1., die anderen Punktgleichen werden 2. | desktop_auswertung.py:315 | AuswertungTab._stechen_sieger_festlegen | **Ohne Platz** (O1) |
| F384 | Rückfrage Ja/Nein „Demoprüfung beenden“: Die Demoprüfung wirklich beenden? Der Demo-Termin wird gelöscht, beim nächsten Start beginnt die Demo wieder bei Schritt 1. | desktop_demo.py:290 | DemoTour._beenden_nach_rueckfrage | Demo |
| F385 | Warnung „Ungültige Uhrzeit“: Bitte die Uhrzeit als HH:MM eingeben, z. B. 12:00. | desktop_dialoge_planung.py:164 | PauseDialog._pruefen_und_akzeptieren | Zeitplan |
| F386 | Warnung „Ungültige Uhrzeit“: Bitte die Uhrzeit als HH:MM eingeben, z. B. 12:00. | desktop_dialoge_planung.py:244 | VerteilenDialog._pruefen_und_akzeptieren | Zeitplan |
| F387 | Warnung „Fehlende Angaben“ | desktop_dialoge_teilnehmer.py:858 | TeilnehmerDialog._pflichtfelder_pruefen | Teilnehmer (Fenster) |
| F388 | Warnung „Ungültiges Datum“: : | desktop_dialoge_teilnehmer.py:872 | TeilnehmerDialog._datumsfelder_pruefen | Teilnehmer (Fenster) |
| F389 | Rückfrage Ja/Nein „Datum in der Zukunft“: … liegt … . Trotzdem speichern? | desktop_dialoge_teilnehmer.py:886 | TeilnehmerDialog._zukunftsdaten_pruefen | Teilnehmer (Fenster) |
| F390 | Rückfrage Ja/Nein „Hund zu jung“: Der Hund wäre am Prüfungstag erst … Monate alt (Wurftag … ). Nach der Prüfungsordnung müssen Hunde mindestens … Monate alt sein. T | desktop_dialoge_teilnehmer.py:904 | TeilnehmerDialog._hundealter_pruefen | Teilnehmer (Fenster) |
| F391 | Rückfrage Ja/Nein „Ummeldung zu spät“: Ummeldung weniger als … Tage vor der Prüfung (PO 6.1). Ob sie noch angenommen wird, entscheidet die Prüfungsleitung. Trotzdem än | desktop_dialoge_teilnehmer.py:923 | TeilnehmerDialog._ummeldung_pruefen | Teilnehmer (Fenster) |
| F392 | Rückfrage Ja/Nein „Schon bewertet“: Für dieses Team sind schon Ergebnisse eingetragen. Sie bleiben gespeichert. … … Prüfung trotzdem ändern? | desktop_dialoge_teilnehmer.py:946 | TeilnehmerDialog._wechsel_mit_ergebnissen_pruefen | Teilnehmer (Fenster) |
| F393 | Warnung „Startnummer bereits vergeben“: Die Startnummer … ist bereits einem anderen Teilnehmer zugeteilt … . Bitte eine andere Startnummer wählen, das Häkch | desktop_dialoge_teilnehmer.py:962 | TeilnehmerDialog._startnummer_frei_pruefen | Teilnehmer (Fenster) |
| F394 | Rückfrage Ja/Nein „Prüfung nicht angeboten“: „ … “ wird in diesem Termin nicht angeboten (Veranstaltungsdaten). Trotzdem speichern? | desktop_dialoge_teilnehmer.py:975 | TeilnehmerDialog._pruefung_angeboten_pruefen | Teilnehmer (Fenster) |
| F395 | Rückfrage Ja/Nein „Startnummer außerhalb des Bereichs“: Die Startnummer … liegt außerhalb des Bereichs … – … für „ … “. Trotzdem speichern? | desktop_dialoge_teilnehmer.py:993 | TeilnehmerDialog._startnummernbereich_pruefen | Teilnehmer (Fenster) |
| F396 | Rückfrage Ja/Nein „Nur ein Gegenstand bei ED“: Bei einer Einzeldisziplin (ED) gibt es nur einen Gegenstand. Diese Einträge werden nicht gespeichert: … Trotzdem speic | desktop_dialoge_teilnehmer.py:1014 | TeilnehmerDialog._ed_gegenstaende_pruefen | Teilnehmer (Fenster) |
| F397 | Rückfrage Ja/Nein „Mehrere Gegenstände bei ED?“: „ … “ sieht nach mehreren Gegenständen aus. Bei einer Einzeldisziplin (ED) gibt es nur einen Gegenstand – einen weiteren | desktop_dialoge_teilnehmer.py:1028 | TeilnehmerDialog._ed_gegenstaende_pruefen | Teilnehmer (Fenster) |
| F398 | Warnung „Gegenstand-Zuordnung doppelt vergeben“: Zwei der drei Gegenstände sind derselben Disziplin zugeordnet: … . Jede Disziplin darf nur einem der drei Ge | desktop_dialoge_teilnehmer.py:1066 | TeilnehmerDialog._gegenstand_zuordnung_pruefen | Teilnehmer (Fenster) |
| F399 | Rückfrage Ja/Nein „Schon gemeldet“ / „Ummeldung?“ / „Laut PO nicht zulässig“ | desktop_dialoge_teilnehmer.py:1118 | TeilnehmerDialog._doppelte_meldung_pruefen | Teilnehmer (Fenster) |
| F400 | Rückfrage Ja/Nein „Kopie eines anderen Termins?“: Trotzdem übernehmen? | desktop_dialoge_termin.py:406 | SicherungTeilnehmerDialog.accept | Datensicherung |
| F401 | Rückfrage Ja/Nein „Kopie eines anderen Termins?“: Trotzdem übernehmen? | desktop_dialoge_termin.py:582 | ErgebnisseSicherungDialog.accept | Datensicherung |
| F402 | Warnung „Passwort fehlt“: Bitte ein Passwort eingeben oder das Häkchen entfernen. | desktop_dialoge_termin.py:698 | SicherungErstellenDialog._pruefen_und_akzeptieren | Datensicherung |
| F403 | Warnung „Passwörter unterschiedlich“: Die beiden Passwort-Eingaben stimmen nicht überein. | desktop_dialoge_termin.py:701 | SicherungErstellenDialog._pruefen_und_akzeptieren | Datensicherung |
| F404 | Warnung „Termin nicht lesbar“: Richter und Angebot ließen sich aus diesem Termin nicht übernehmen. | desktop_dialoge_termin.py:1023 | VeranstaltungsDialog._vorlage_gewaehlt | Termindaten, Startfenster |
| F405 | Warnung „Startnummern-Bereiche“ | desktop_dialoge_termin.py:1164 | VeranstaltungsDialog._bereiche_automatisch_festlegen | Termindaten, Startfenster |
| F406 | Rückfrage Ja/Nein „Datum in der Vergangenheit“: Das Datum … liegt in der Vergangenheit. Trotzdem speichern? | desktop_dialoge_termin.py:1239 | VeranstaltungsDialog._vergangenes_datum_pruefen | Termindaten, Startfenster |
| F407 | Speichern unter „Speicherort wählen“: SHS-Termin (*.sqlite) | desktop_dialoge_termin.py:1271 | VeranstaltungsDialog._durchsuchen | Termindaten, Startfenster |
| F408 | Warnung „Speicherort“: Bitte zum Ordner auch einen Dateinamen angeben. | desktop_dialoge_termin.py:1285 | VeranstaltungsDialog._speicherort_pruefen | Termindaten, Startfenster |
| F409 | Warnung „Speicherort“: Bitte einen vollständigen Speicherort angeben, z. B. über „Durchsuchen…“. | desktop_dialoge_termin.py:1287 | VeranstaltungsDialog._speicherort_pruefen | Termindaten, Startfenster |
| F410 | Warnung „Speicherort“: Den Ordner gibt es nicht: | desktop_dialoge_termin.py:1290 | VeranstaltungsDialog._speicherort_pruefen | Termindaten, Startfenster |
| F411 | Rückfrage Ja/Nein „Datei existiert bereits“: Die Datei „ … “ existiert bereits. Stattdessen als bestehenden Termin öffnen? („Nein“: zurück, um einen anderen Speicherort | desktop_dialoge_termin.py:1292 | VeranstaltungsDialog._speicherort_pruefen | Termindaten, Startfenster |
| F412 | Warnung „Angaben unvollständig“: Bitte Verein und Datum angeben. | desktop_dialoge_termin.py:1308 | VeranstaltungsDialog._pruefen_und_akzeptieren | Termindaten, Startfenster |
| F413 | Warnung „Ungültiges Datum“: Datum: | desktop_dialoge_termin.py:1314 | VeranstaltungsDialog._pruefen_und_akzeptieren | Termindaten, Startfenster |
| F414 | Warnung „Angaben unvollständig“: Bitte einen Speicherort angeben. | desktop_dialoge_termin.py:1318 | VeranstaltungsDialog._pruefen_und_akzeptieren | Termindaten, Startfenster |
| F415 | Warnung „Startnummern-Bereiche“ | desktop_dialoge_termin.py:1329 | VeranstaltungsDialog._pruefen_und_akzeptieren | Termindaten, Startfenster |
| F416 | Rückfrage Ja/Nein „Angaben für das Anmeldeformular“: für die Teilnehmer. Du kannst das auch später im Reiter „Verwaltung“ über „Veranstaltungsdaten bearbeiten…“ nachtr | desktop_dialoge_termin.py:1343 | VeranstaltungsDialog._pruefen_und_akzeptieren | Termindaten, Startfenster |
| F417 | Hinweis „Eingaben verworfen“: Folgende noch nicht gespeicherte Punkte wurden verworfen: | desktop_ergebnis.py:1035 | ErgebnisTab._verworfene_melden | Ergebnisse eintragen |
| F418 | Rückfrage Ja/Nein „Ungespeicherte Änderungen“: Es gibt noch nicht gespeicherte Ergebnisse. Beim Aktualisieren gehen diese verloren. Trotzdem aktualisieren? | desktop_ergebnis.py:1045 | ErgebnisTab._aktualisieren_mit_rueckfrage | Ergebnisse eintragen |
| F419 | Warnung „Notiz nicht gespeichert“: Die Datenbank ist gerade mit einer anderen Änderung beschäftigt. Bitte die Notiz gleich noch einmal speichern. | desktop_ergebnis.py:1123 | ErgebnisTab.notiz_bearbeiten | Ergebnisse eintragen |
| F420 | Warnung „Notiz nicht gespeichert“ | desktop_ergebnis.py:1131 | ErgebnisTab.notiz_bearbeiten | Ergebnisse eintragen |
| F421 | Rückfrage Ja/Nein „Disqualifizieren“: Die eingetragenen Punkte ( … ) werden bei einer Disqualifikation nicht gewertet. Nimmst du die Disqualifikation zurück, zählen sie | desktop_ergebnis.py:1222 | ErgebnisTab._dq_rueckfrage | Ergebnisse eintragen |
| F422 | Warnung „Nicht alle Ergebnisse gespeichert“ | desktop_ergebnis_speichern.py:389 | _ErgebnisSpeichernMixin._speichern_melden | Ergebnisse eintragen |
| F423 | Hinweis „Disqualifikation“ | desktop_ergebnis_speichern.py:397 | _ErgebnisSpeichernMixin._speichern_melden | Ergebnisse eintragen |
| F424 | Speichern unter „Vorlage speichern“: CSV-Datei (*.csv) | desktop_formular.py:282 | FormularImportTab._vorlage_speichern | Meldungen einlesen |
| F425 | Warnung „Speichern fehlgeschlagen“: Die Vorlage konnte nicht gespeichert werden. | desktop_formular.py:288 | FormularImportTab._vorlage_speichern | Meldungen einlesen |
| F426 | Dateiauswahl „OMA-Export importieren“: OMA-Export (*.csv *.txt);;Alle Dateien (*) | desktop_formular.py:300 | FormularImportTab._oma_importieren | Meldungen einlesen |
| F427 | Warnung „Import fehlgeschlagen“: Die Datei konnte nicht gelesen werden. | desktop_formular.py:312 | FormularImportTab._oma_importieren | Meldungen einlesen |
| F428 | Dateiauswahl (mehrere) „Anmeldeformulare importieren (mehrere mit Strg-Klick markier…“: Anmeldeformular (*.pdf) | desktop_formular.py:330 | FormularImportTab._anmeldeformulare_importieren | Meldungen einlesen |
| F429 | Warnung „Öffnen nicht möglich“: Es ließ sich kein Programm zum Öffnen starten. Bitte von Hand öffnen: | desktop_gemeinsam.py:193 | _url_oeffnen | alle Ansichten |
| F430 | Meldung mit Knöpfen „(Titel vom Aufrufer, z. B. PDF gespeichert)“ | desktop_gemeinsam.py:221 | _datei_gespeichert_melden | alle Ansichten |
| F431 | Speichern unter „(Titel des jeweiligen Ausdrucks)“ | desktop_gemeinsam.py:317 | _speicherort_waehlen | alle Ansichten |
| F432 | Fehler „PDF-Datei / CSV-Datei konnte nicht erstellt werden“ | desktop_gemeinsam.py:335 | _export_fehler_anzeigen | alle Ansichten |
| F433 | Meldung mit Knöpfen „Bewertungsbogen Dreikampf“ | desktop_gemeinsam.py:382 | _bewertungsbogen_fuer_teilnehmer | alle Ansichten |
| F434 | Warnung „Ordner nicht gefunden“: Der Ablageort „ … “ existiert nicht (mehr). | desktop_gemeinsam.py:496 | _ablageort_ordner_oeffnen | alle Ansichten |
| F435 | Hinweis „Keine Prüfungen ausgewählt“: Bitte zuerst in den Veranstaltungsdaten (Reiter „Verwaltung“, Button „Veranstaltungsdaten bearbeiten…“) die angebotenen P | desktop_gemeinsam.py:514 | _anmeldeformular_pdf_speichern | alle Ansichten |
| F436 | Rückfrage Ja/Nein „Angaben fehlen auf dem Formular“: Nachtragen kannst du das im Reiter „Verwaltung“ über „Veranstaltungsdaten bearbeiten…“. Trotzdem jetzt erstellen? | desktop_gemeinsam.py:523 | _anmeldeformular_pdf_speichern | alle Ansichten |
| F437 | Rückfrage Ja/Nein „Überschneidungen im Zeitplan“: Im Zeitplan gibt es … Überschneidung(en): Teams bzw. Hundeführer stehen gleichzeitig bzw. ohne Mindestabstand an zwei | desktop_gemeinsam.py:547 | _zeitplan_pdf_exportieren | alle Ansichten |
| F438 | Fehler „Eingabe konnte nicht gespeichert werden“: Die Daten verletzen eine Fachregel und wurden nicht gespeichert: | desktop_gemeinsam.py:708 | _fehler_anzeigen | alle Ansichten |
| F439 | Fehler „Datenbankfehler“ | desktop_gemeinsam.py:795 | _db_fehler_anzeigen | alle Ansichten |
| F440 | Meldung mit Knöpfen „Unerwarteter Fehler“ | desktop_gemeinsam.py:1602 | fehlerfenster_zeigen | alle Ansichten |
| F441 | Meldung mit Knöpfen „PO Stand“ | desktop_hilfe.py:404 | po_stand_zeigen | Hilfe |
| F442 | Hinweis „Keine Startnummern-Bereiche“: Bitte zuerst in den Veranstaltungsdaten (Reiter „Verwaltung“ → „Veranstaltungsdaten bearbeiten…“) je Prüfung einen Start | desktop_import_meldungen.py:267 | _fehlende_startnummern_vergeben_mit_meldung | Meldungen einlesen, Teilnehmer |
| F443 | Meldung mit Listen „Startnummern vergeben“: Startnummer(n) … vergeben. … Keine Nummer, weil für die Prüfung kein Bereich eingetragen ist: … Keine Nummer, weil der Berei | desktop_import_meldungen.py:284 | _fehlende_startnummern_vergeben_mit_meldung | Meldungen einlesen, Teilnehmer |
| F444 | Hinweis „(Titel vom Aufrufer, siehe Meldungen mit Listen)“ | desktop_import_meldungen.py:322 | _meldung_mit_listen | Meldungen einlesen, Teilnehmer |
| F445 | Meldung mit Knöpfen „(Titel vom Aufrufer, siehe Meldungen mit Listen)“ | desktop_import_meldungen.py:324 | _meldung_mit_listen | Meldungen einlesen, Teilnehmer |
| F446 | Meldung mit Listen „Import abgeschlossen“ | desktop_import_meldungen.py:442 | _import_ergebnis_melden | Meldungen einlesen, Teilnehmer |
| F447 | Hinweis „Startnummern fehlen“: Teilnehmer … noch keine Startnummer. Für die gesammelte Vergabe („Fehlende Startnummern vergeben…“ im Reiter „Teilnehmer“) zu | desktop_import_meldungen.py:484 | _startnummern_nach_import_anbieten | Meldungen einlesen, Teilnehmer |
| F448 | Rückfrage Ja/Nein „Startnummern fehlen“: Teilnehmer … noch keine Startnummer. … Jetzt „Fehlende Startnummern vergeben“? (Bereits vergebene Nummern bleiben unverände | desktop_import_meldungen.py:495 | _startnummern_nach_import_anbieten | Meldungen einlesen, Teilnehmer |
| F449 | Dateiauswahl „Teilnehmerliste einlesen“: CSV- oder Textdatei (*.csv *.txt) | desktop_import_meldungen.py:525 | _teilnehmerliste_importieren | Meldungen einlesen, Teilnehmer |
| F450 | Warnung „Import fehlgeschlagen“: Die Datei konnte nicht gelesen werden. | desktop_import_meldungen.py:535 | _teilnehmerliste_importieren | Meldungen einlesen, Teilnehmer |
| F451 | Warnung „Import nicht möglich“ | desktop_import_meldungen.py:542 | _teilnehmerliste_importieren | Meldungen einlesen, Teilnehmer |
| F452 | Rückfrage Ja/Nein „Programm läuft bereits“: Das SHS-Prüfungsprogramm ist schon geöffnet. Arbeiten zwei Fenster am selben Termin, können sich Änderungen gegenseitig übers | desktop_programm.py:479 | zweitstart_pruefen | Programmstart |
| F453 | Hinweis „Nichts zu tauschen“ | desktop_teilnehmer.py:609 | TeilnehmerTab._startnummer_tauschen | Teilnehmer |
| F454 | Hinweis „Nichts zu tauschen“ | desktop_teilnehmer.py:624 | TeilnehmerTab._zwei_markierte_tauschen | Teilnehmer |
| F455 | Rückfrage Ja/Nein „Startnummern tauschen“ | desktop_teilnehmer.py:675 | TeilnehmerTab._tauschen_nach_rueckfrage | Teilnehmer |
| F456 | Warnung „Unbekannte Prüfung“: Zum Filter „ … “ gehört keine bekannte Prüfung. Bitte den Filter Art/LK auf „Alle“ oder eine andere Prüfung stellen. | desktop_teilnehmer.py:710 | TeilnehmerTab._gefilterte_pruefung_oder_meldung | Teilnehmer |
| F457 | Hinweis „Startnummern zurücksetzen“: Es ist noch keine Startnummer … vergeben. | desktop_teilnehmer.py:761 | TeilnehmerTab._alle_startnummern_zuruecksetzen | Teilnehmer |
| F458 | Rückfrage Ja/Nein „Startnummern zurücksetzen“: Die Startnummern … ( … ) werden entfernt. Neu vergeben kannst du sie danach mit „Fehlende Startnummern vergeben…“. … D | desktop_teilnehmer.py:776 | TeilnehmerTab._alle_startnummern_zuruecksetzen | Teilnehmer |
| F459 | Warnung „Import nicht möglich“: Die gewählte Quell-Termin-Datei konnte nicht geöffnet werden. | desktop_teilnehmer.py:814 | TeilnehmerTab._aus_anderem_termin_importieren | Teilnehmer |
| F460 | Meldung mit Listen „Import abgeschlossen“ | desktop_teilnehmer.py:857 | TeilnehmerTab._aus_anderem_termin_importieren | Teilnehmer |
| F461 | Rückfrage Ja/Nein „Teilnehmer löschen“ | desktop_teilnehmer.py:896 | TeilnehmerTab._teilnehmer_loeschen | Teilnehmer |
| F462 | Rückfrage Ja/Nein „Keine Teilnahme“: bereits Ergebnisse erfasst. Sie bleiben gespeichert, werden aber nicht mehr gewertet, solange … als „keine Teilnahme“ markiert is | desktop_teilnehmer.py:1032 | TeilnehmerTab._teilnahme_umschalten | Teilnehmer |
| F463 | Eingabefenster „Kategorie hinzufügen“: Name der neuen Kategorie: | desktop_verwaltung.py:316 | VerwaltungTab._checkliste_kategorie_hinzufuegen | Checkliste |
| F464 | Eingabefenster „Punkt hinzufügen“: Text des neuen Punkts: | desktop_verwaltung.py:321 | VerwaltungTab._checkliste_punkt_hinzufuegen | Checkliste |
| F465 | Rückfrage Ja/Nein „Punkt löschen“: Diesen eigenen Punkt der Checkliste löschen? | desktop_verwaltung.py:327 | VerwaltungTab._checkliste_punkt_loeschen | Checkliste |
| F466 | Rückfrage Ja/Nein „Punkt ausblenden / Kategorie ausblenden“: Diese … … für diesen Termin ausblenden? Über „Ausgeblendetes zeigen“ lässt sich alles wieder einblenden. … Eigene Punkte darin ble… | desktop_verwaltung.py:333 | VerwaltungTab._checkliste_ausblenden | Checkliste |
| F467 | Rückfrage Ja/Nein „Kategorie löschen“: Diese eigene Kategorie mit allen ihren Punkten löschen? | desktop_verwaltung.py:346 | VerwaltungTab._checkliste_kategorie_loeschen | Checkliste |
| F468 | Rückfrage Ja/Nein „Haken entfernen“: Alle Haken der Checkliste dieses Termins entfernen? | desktop_verwaltung.py:353 | VerwaltungTab._checkliste_zuruecksetzen | Checkliste |
| F469 | Rückfrage Ja/Nein „Ergebnisse überschreiben“: Wert(e) von … Teilnehmer(n) auf den Stand der Kopie zurücksetzen? Die jetzigen Werte werden überschrieben und lassen si | desktop_verwaltung.py:503 | DatensicherungTab._ergebnisse_aus_kopie_holen | Datensicherung |
| F470 | Meldung mit Knöpfen „Geöffneter Termin außerhalb des Termine-Ordners“ | desktop_verwaltung.py:544 | DatensicherungTab._mitsichern_abfragen | Datensicherung |
| F471 | Speichern unter „Sicherung speichern“ | desktop_verwaltung.py:574 | DatensicherungTab._sicherung_erstellen | Datensicherung |
| F472 | Warnung „Sicherung nicht möglich“ | desktop_verwaltung.py:585 | DatensicherungTab._sicherung_erstellen | Datensicherung |
| F473 | Fehler „Sicherung fehlgeschlagen“: Die Sicherung konnte nicht erstellt werden. | desktop_verwaltung.py:588 | DatensicherungTab._sicherung_erstellen | Datensicherung |
| F474 | Dateiauswahl „Sicherung auswählen“: ~ | desktop_verwaltung.py:614 | Wiederherstellung.starten | Datensicherung |
| F475 | Eingabefenster „Passwort erforderlich“ / „Passwort falsch“ | desktop_verwaltung.py:663 | Wiederherstellung._sicherung_inhalt_lesen | Datensicherung |
| F476 | Warnung „Sicherung nicht lesbar“ | desktop_verwaltung.py:670 | Wiederherstellung._sicherung_inhalt_lesen | Datensicherung |
| F477 | Warnung „Sicherung nicht lesbar“: Die Sicherung konnte nicht gelesen werden. | desktop_verwaltung.py:673 | Wiederherstellung._sicherung_inhalt_lesen | Datensicherung |
| F478 | Warnung „Passwort falsch“: Das Passwort war auch beim dritten Versuch falsch. Abgebrochen. | desktop_verwaltung.py:677 | Wiederherstellung._sicherung_inhalt_lesen | Datensicherung |
| F479 | Fehler „Wiederherstellen unvollständig“: Die Sicherung wurde nur teilweise wiederhergestellt: … Diese Termine sind bereits aus der Sicherung übernommen: | desktop_verwaltung.py:690 | Wiederherstellung._wiederherstellung_ausfuehren | Datensicherung |
| F480 | Fehler „Wiederherstellen fehlgeschlagen“: Die Sicherung konnte nicht wiederhergestellt werden. | desktop_verwaltung.py:710 | Wiederherstellung._wiederherstellung_ausfuehren | Datensicherung |
| F481 | Hinweis „Wiederherstellen abgeschlossen“ | desktop_verwaltung.py:723 | Wiederherstellung._wiederherstellung_ausfuehren | Datensicherung |
| F482 | Meldung mit Knöpfen „Termin bereits vorhanden“ | desktop_verwaltung.py:731 | Wiederherstellung._konflikt_abfragen | Datensicherung |
| F483 | Fehler „Zertifikat stimmt nicht“ | desktop_web.py:180 | _fehler_melden | Richter am Handy |
| F484 | Warnung „Web-Verbindung (oder Titel vom Aufrufer)“ | desktop_web.py:182 | _fehler_melden | Richter am Handy |
| F485 | Warnung „Web-Verbindung (oder Titel vom Aufrufer)“: ). Bitte über den Knopf „Version“ → „Diagnose kopieren“ melden. | desktop_web.py:185 | _fehler_melden | Richter am Handy |
| F486 | Warnung „Passwort fehlt“: Bitte das Passwort eingeben. | desktop_web.py:258 | _PasswortDialog._pruefen | Richter am Handy |
| F487 | Warnung „Adresse“ | desktop_web.py:405 | WebVerbindungsDialog._adresse_normal | Richter am Handy |
| F488 | Rückfrage Ja/Nein „Fingerabdruck bestätigen“ | desktop_web.py:465 | WebVerbindungsDialog._fingerabdruck_holen | Richter am Handy |
| F489 | Warnung „Passwort nicht entfernt“: Das gespeicherte Passwort dieses Servers ließ sich nicht aus dem Windows-Tresor entfernen. Der neue Fingerabdruck wurde desh | desktop_web.py:487 | WebVerbindungsDialog._tresor_passwort_verwerfen | Richter am Handy |
| F490 | Warnung „Fingerabdruck fehlt“: Bitte zuerst den Fingerabdruck holen und bestätigen. | desktop_web.py:511 | WebVerbindungsDialog._testen | Richter am Handy |
| F491 | Warnung „Zugangsdaten fehlen“: Bitte Benutzername und Passwort eingeben. | desktop_web.py:516 | WebVerbindungsDialog._testen | Richter am Handy |
| F492 | Warnung „Benutzername fehlt“: Bitte den Benutzernamen eingeben. | desktop_web.py:574 | WebVerbindungsDialog._uebernehmen | Richter am Handy |
| F493 | Warnung „Fingerabdruck fehlt“: Bitte zuerst „Fingerabdruck vom Server holen…“ und bestätigen - ohne ihn kann das Programm nicht prüfen, ob es mit dem richtigen | desktop_web.py:577 | WebVerbindungsDialog._uebernehmen | Richter am Handy |
| F494 | Hinweis „Passwort nicht gespeichert“: Das Passwort ließ sich nicht im Windows-Tresor speichern. Das Programm behält es bis zum Beenden und fragt danach wieder. | desktop_web.py:595 | WebVerbindungsDialog._uebernehmen | Richter am Handy |
| F495 | Hinweis „Web-Verbindung einrichten“: Für die Web-Version fehlen noch Adresse, Benutzername und der bestätigte Fingerabdruck des Servers. Sie werden jetzt abgef | desktop_web.py:667 | einstellungen_sicherstellen | Richter am Handy |
| F496 | Warnung „Anmeldung fehlgeschlagen“: Die Anmeldung ist mehrfach fehlgeschlagen. Bitte „Web-Verbindung…“ prüfen. | desktop_web.py:739 | mit_web_anmeldung | Richter am Handy |
| F497 | Hinweis „Demoprüfung“: In der Demoprüfung ist die Web-Verbindung gesperrt. | desktop_web.py:835 | _vorbedingungen | Richter am Handy |
| F498 | Hinweis „Web-Verbindung“: Das geht nur mit einem Termin als Datei (SQLite). | desktop_web.py:838 | _vorbedingungen | Richter am Handy |
| F499 | Rückfrage Ja/Nein „Ins Web veröffentlichen“ | desktop_web.py:863 | termin_veroeffentlichen | Richter am Handy |
| F500 | Warnung „Ins Web veröffentlicht - bitte beachten“: Hinweis des Servers: | desktop_web.py:898 | termin_veroeffentlichen | Richter am Handy |
| F501 | Hinweis „Ins Web veröffentlicht“ | desktop_web.py:900 | termin_veroeffentlichen | Richter am Handy |
| F502 | Hinweis „Ergebnisse aus Web holen“: Auf dem Server ist kein Termin veröffentlicht. | desktop_web.py:906 | _termin_waehlen | Richter am Handy |
| F503 | Auswahlfenster „Termin auf dem Server wählen“: Dieser Termin-Datei ist noch kein Termin auf dem Server zugeordnet. Welcher ist es? | desktop_web.py:916 | _termin_waehlen | Richter am Handy |
| F504 | Hinweis „Ergebnisse aus Web holen“: Den gemerkten Termin gibt es auf dem Server nicht mehr. Die Zuordnung wurde gelöscht - bitte „Ergebnisse aus Web holen…“ er | desktop_web.py:979 | ergebnisse_aus_web_holen | Richter am Handy |
| F505 | Rückfrage Ja/Nein „Ergebnisse aus Web holen“ | desktop_web.py:991 | ergebnisse_aus_web_holen | Richter am Handy |
| F506 | Rückfrage Ja/Nein „Sicherung nicht möglich“: Die automatische Kopie vor dem Überschreiben ließ sich nicht anlegen (Datenträger voll oder nicht beschreibbar?). Ohne Kopi | desktop_web.py:994 | ergebnisse_aus_web_holen | Richter am Handy |
| F507 | Warnung „Ergebnisse aus Web holen“ | desktop_web.py:1004 | ergebnisse_aus_web_holen | Richter am Handy |
| F508 | Warnung „Ungültige Uhrzeit“: Bitte die Zeitplan-Startzeit im Format HH:MM angeben (z.B. 09:00). | desktop_zeitplan.py:763 | ZeitplanTab._start_uebernehmen | Zeitplan |
| F509 | Eingabefenster „Richter hinzufügen“: Name des Richters (leer lassen für „Richter N“): | desktop_zeitplan.py:810 | ZeitplanTab._richter_hinzufuegen | Zeitplan |
| F510 | Eingabefenster „Richter umbenennen“: Name: | desktop_zeitplan.py:825 | ZeitplanTab._richter_umbenennen | Zeitplan |
| F511 | Rückfrage Ja/Nein „Richter löschen“: „ … “ samt allen dort eingeplanten Prüfungsblöcken/Pausen löschen? | desktop_zeitplan.py:844 | ZeitplanTab._richter_loeschen | Zeitplan |
| F512 | Hinweis „Keine Richter“: Bitte zuerst mindestens einen Richter anlegen. | desktop_zeitplan.py:879 | ZeitplanTab._automatisch_verteilen | Zeitplan |
| F513 | Hinweis „Keine Teilnehmer“: Noch keine Teilnehmer – nichts zu verteilen. | desktop_zeitplan.py:886 | ZeitplanTab._automatisch_verteilen | Zeitplan |
| F514 | Hinweis „Zeitplan erstellt“: eingeplant, und es gibt keine Überschneidungen. | desktop_zeitplan.py:972 | ZeitplanTab._verteilung_bestaetigen | Zeitplan |
| F515 | Warnung „Zeitplan erstellt – bitte prüfen“ | desktop_zeitplan.py:992 | ZeitplanTab._verteilung_bestaetigen | Zeitplan |
| F516 | Hinweis „Pause eingefügt“: Keine Pause eingefügt | desktop_zeitplan.py:1028 | ZeitplanTab._pause_hinzufuegen | Zeitplan |
| F517 | Hinweis „Kein Eintrag ausgewählt“: Bitte zuerst einen Eintrag in der Liste auswählen. | desktop_zeitplan.py:1078 | ZeitplanTab._eintrag_bearbeiten | Zeitplan |
| F518 | Zahlenfenster „Prüfungsblock bearbeiten“: Dauer je Teilnehmer (Minuten): … dauer_minuten | desktop_zeitplan.py:1097 | ZeitplanTab._eintrag_bearbeiten | Zeitplan |
| F519 | Hinweis „Kein Eintrag ausgewählt“: Bitte zuerst einen Eintrag in der Liste auswählen. | desktop_zeitplan.py:1113 | ZeitplanTab._eintrag_entfernen | Zeitplan |
| F520 | Rückfrage Ja/Nein „Eintrag entfernen“: „ … “ aus dem Zeitplan entfernen? | desktop_zeitplan.py:1118 | ZeitplanTab._eintrag_entfernen | Zeitplan |
| F521 | Fenster mit den Fragen beim Holen („Ist das derselbe Start?“, „Im Web gelöscht“, beides: „Bitte entscheiden“): je Start ein Haken, wenn im Web nur Nachname oder Hund abweicht oder dort Punkte gelöscht wurden (neu, UX-Test Container 25.12.2026) | desktop_web.py | _fragen_klaeren | Richter am Handy |

## Ohne Platz

Weder Plan noch Entwurf (`ansichten.js`, `ablauf.js`) sehen einen Ort vor. Der Plan sagt zugleich, dass Prüfregeln, Meldungen und Rückgängig bleiben.

| Nr. | Was fehlt | Betroffen |
|---|---|---|
| O1 | „Stechen-Sieger festlegen…“ samt Frage „Stechen offen“ beim Drucken: gebraucht für Prüfungen bis 31.12.2026 und alte Termine. Plan und Entwurf nennen es nicht. | F218, F381, F382, F383 |
| O2 | Rangliste: „Bewertungsbogen (PDF)…“ für die markierte Zeile. | F219 |
| O3 | Rangliste: Sortieren per Spaltenkopf (der Entwurf zeigt feste Karten je Prüfung). | F212 |
| O4 | „Auswertung neu berechnen“: vermutlich entbehrlich, der Entwurf rechnet von selbst. | F216 |
| O5 | Notiz je Disziplin anlegen, ändern, leeren (Rechtsklick „Notiz zu … …“, Doppelklick auf das Symbol). Der Entwurf hat nur „Notizen der Richter anzeigen“, laut ERGEBNIS.md angedeutet. | F205, F206, F207 |
| O6 | Ergebnisse: Sortieren nach Hund, Prüfung, Punktespalten, Disqualifiziert, Abbruch, Status (Entwurf: nur Nr. und Name). | F203 |
| O7 | Rechtsklickmenüs in Teilnehmer, Ergebnisse und Rangliste (der Entwurf hat Fußleiste und Menüs „Mehr“). | F080, F204, F221 |
| O8 | Teilnehmer: Mehrfachauswahl für „Bezahlt umschalten“, „Keine Teilnahme“, „Löschen“ und den direkten Tausch zweier markierter Zeilen (Entwurf: eine Zeile; mehrere Starts derselben Person nur bei „bezahlt“). | F056, F069 |
| O9 | Teilnehmer: Filterwert „Bezahlt“ (nur „Nicht bezahlt“ vorhanden). | F060 |
| O10 | Startnummern vergeben und zurücksetzen nur für die gefilterte Prüfung. | F072 |
| O11 | Teilnehmer: Hinweis und Zeilensymbol bei verletzten Regeln zu Hunden (z. B. ab dem 3. Hund). Der Entwurf zählt nur Hunde und Hundeführer. | F082 |
| O12 | Tasten: Strg+N (neuer Teilnehmer von überall), Entf (Teilnehmer löschen), Strg+Tab (Ansicht wechseln). | F018, F020, F065 |
| O13 | Hilfe: F1, Öffnen beim Abschnitt der aktuellen Ansicht, nächster Treffer mit „Weiter“/Enter. | F006, F014, F048, F334, F337 |
| O14 | Teilnehmerfenster: neun einzelne Halterfelder (Entwurf: ein Sammelfeld „Name und Anschrift des Halters“). Mitgliedsverein, Mitgl.-Nr. und LU-Nr. fehlen dort, der CSV-Import kennt sie weiter. | F116, F117, F118, F119, F120, F121, F122, F123, F124 |
| O15 | Zeitplan: Richter-Spalte nach links/rechts schieben. | F159, F160 |
| O16 | Zeitplan: Hinweis zur Freitagsprüfung (Beginn frühestens 12:00 Uhr). | F154 |
| O17 | Checkliste: eigenen Punkt und eigene Kategorie endgültig löschen (Entwurf: „Entfernen“ und „Kategorie ausblenden“). | F250, F252 |
| O18 | Termindaten, Startnummern-Bereiche: Standardgröße, „Für alle übernehmen“, Anzahl und von/bis je Prüfung von Hand (Entwurf: nur „automatisch festlegen“). | F272, F273, F275, F276 |
| O19 | Neuer Termin: Speicherort ändern und „Durchsuchen…“ (Entwurf zeigt den Ort nur beim Bearbeiten, ohne Auswahl). | F278, F279 |
| O20 | Version: „Diagnose kopieren“, „Protokoll-Ordner öffnen“, „Neue Version herunterladen (GitHub öffnen)“, „Download-Seite im Browser öffnen“. | F340, F341, F343, F344 |
| O21 | Startfenster: Suche, Sortierung, Strg+F, Design, PO Stand, Update-Suche, Version und Lizenzen. | F037, F038, F039, F045, F047, F049, F050 |
| O22 | Abrechnung: „Satz je km (€)“ je Richter (Entwurf: nur ein Satz für den Termin). | F233 |
| O23 | „Ablageort öffnen“ in Zeitplan, Auswertung, Übersicht, Abrechnung und Verwaltung (Entwurf: nur Ausdrucke, Teilnehmer, Ergebnisse). | F153, F220, F229, F238, F246 |
| O24 | Web-Verbindung: Adresse, Benutzername, Passwort merken/vergessen, Fingerabdruck holen, testen. Der Entwurf hat nur „Verbindung einrichten“/„prüfen“, kein Fenster; das heutige kann bleiben. | F319, F320, F321, F322, F323, F324, F325, F326, F327 |
| O25 | Übersicht: Zahl der Starts je Disziplin (Trümmerfeld, Flächensuche, Behältnisstrecke). | F224 |
| O26 | Demo-Fenster: „Automatisch weiter“, „Vorheriger Text“/„Schritt zurück“, „Neue PO vorführen“, „PDFs öffnen“, „Erklärfenster zeigen“. Plan Teil 9 nennt die Demo nur allgemein. | F005, F350, F351, F352, F353, F354 |
| O27 | Beagle-Explosion nach schnellen Klicks auf das Bild im Kopfbalken. | F008 |
| O28 | Sicherung: Feld „Passwort wiederholen:“ (Entwurf: ein Passwortfeld). | F309 |

## Kopplungen

### Reiterleiste, Index und Titel im Programm

- `app.py` (Aufbau, Wechsel, Kürzel, Sperre, Nachladen, Hilfe-Anker): 68, 202, 206, 215, 216, 220, 224, 321, 322, 323, 325, 326, 361, 442, 445, 451, 452, 454, 457, 460, 462, 463, 464, 535, 536, 537, 540, 542, 545, 551, 558, 561, 562, 564, 568, 569, 587, 599, 600, 602, 654, 809, 811, 812, 813, 817, 819, 820, 821, 825, 830, 832, 838, 913, 1047, 1050, 1061, 1062, 1063, 1068, 1069, 1072, 1085, 1086
- `desktop_darstellung.py` (Stylesheet der Reiterleiste): 62, 69, 78, 83
- `desktop_demo.py` (alten Reiter merken und zurückholen, Reiter zeigen): 149, 209, 326, 623, 630, 635, 636, 637, 638, 642
- `desktop_demo_schritte.py` (Schritt 2 markiert die Reiterleiste, übrige Schritte wechseln den Reiter): 426, 427, 434, 481, 518, 531, 564, 588, 629, 651, 673, 679, 715, 722, 748, 758
- `desktop_ergebnis.py` (Kommentar): 753
- `desktop_ergebnis_zellen.py` (Strg+Tab an die Reiterleiste durchreichen): 644
- `gui_hilfen.py` (gemeinsame Test-Hilfen): 338, 343, 344, 473
- `selbsttest.py` (EXE-Selbsttest läuft alle Reiter durch): 241, 242, 244
- `tools/lasttest_ergebniserfassung.py` (Werkzeug, wechselt Reiter): 166, 167, 168, 169, 171
- `tools/screenshots.py` (Werkzeug, wechselt Reiter): 241

Besonders zu beachten:

- `app.py:587` bildet aus dem Reitertitel den Hilfe-Anker `Reiter "<Titel>"`; die zehn passenden Überschriften stehen in `desktop_hilfe.py:63, 106, 139, 175, 201, 218, 231, 242, 260, 274`. `test_gui_darstellung.py:386` prüft das.
- `app.py:1047` setzt den Reiter bei „Abbrechen“ nachträglich zurück (`_vorheriger_tab_index`). Die Demo umgeht das mit blockierten Signalen (`desktop_demo.py:635`).
- `app.py:444` sucht für Strg+F das Attribut `filter_name` der aktuellen Seite.
- Zugriffe über Attribute des Hauptfensters statt über Reiter: `desktop_import_meldungen.py:359` (`formular_import_tab`), `desktop_teilnehmer.py:900` (`auto_sicherung_anlegen`), `desktop_web.py:840` (`_ungespeicherte_ergebnisse_klaeren`), `desktop_demo_schritte.py:414` bis `:758` (`teilnehmer_tab`, `ergebnis_tab`, `auswertung_tab`, `export_tab`, `teilnehmer_uebersicht_tab`, `abrechnung_tab`, `verwaltung_tab`).
- Aufgeteilte Reiter: `verwaltung_tab` wird Checkliste und Termindaten, `datensicherung_tab` wird Datensicherung und Richter am Handy. Signale `veranstaltung_geaendert`, `ergebnisse_aus_web_uebernommen` und die Demo-Sperre (`app.py:818`) hängen am ganzen Reiter.

### Reiterindex und Reiter in den Tests

- `test_gui_barrierefreiheit.py` (5): 25, 118, 123, 180, 185
- `test_gui_darstellung.py` (15): 46, 292, 386, 387, 402, 797, 803, 809, 811, 928, 932, 934, 935, 1947, 2337
- `test_gui_demo.py` (10): 95, 187, 188, 211, 212, 220, 287, 289, 881, 883
- `test_gui_ergebnis.py` (22): 48, 55, 57, 78, 88, 91, 155, 161, 162, 180, 186, 188, 215, 217, 228, 231, 1019, 1052, 1089, 1273, 1274, 1278
- `test_gui_reiter_nachladen.py` (27): 27, 59, 63, 66, 71, 72, 75, 85, 89, 96, 97, 98, 102, 107, 110, 113, 114, 115, 122, 124, 147, 151, 160, 163, 176, 177, 217
- `test_gui_termin.py` (10): 114, 115, 1680, 1704, 2594, 2632, 2633, 2634, 2642, 2644
- `test_gui_verwaltung.py` (3): 390, 392, 401
- `test_gui_zeitplan.py` (3): 314, 319, 320
- `test_theme.py` (1): 16

### Reitertitel in sichtbaren Texten (Wort „Reiter“)

Ohne reine Kommentarzeilen; Docstrings können dabei sein.

- `app.py` (36): 3, 4, 202, 203, 205, 206, 267, 283, 313, 326, 346, 417, 433, 434, 533, 535, 536, 546, 562, 565, 572, 574, 581, 582, 588, 597, 755, 758, 760, 822, 841, 848, 862, 865, 908, 988
- `db_ergebnisse.py` (7): 628, 632, 718, 719, 765, 769, 796
- `db_import.py` (7): 102, 134, 136, 181, 194, 882, 917
- `db_stamm.py` (3): 475, 654, 664
- `db_termine.py` (1): 330
- `db_verbindung.py` (1): 61
- `desktop_abrechnung.py` (2): 2, 176
- `desktop_auswertung.py` (15): 3, 4, 110, 712, 713, 728, 731, 740, 743, 745, 748, 752, 757, 779, 827
- `desktop_darstellung.py` (3): 61, 67, 88
- `desktop_demo.py` (5): 13, 19, 22, 624, 628
- `desktop_demo_panel.py` (1): 45
- `desktop_demo_schritte.py` (14): 103, 104, 110, 111, 124, 154, 205, 244, 265, 277, 283, 293, 295, 311
- `desktop_dialoge_termin.py` (3): 463, 535, 1346
- `desktop_ergebnis.py` (5): 2, 260, 324, 508, 1021
- `desktop_ergebnis_speichern.py` (2): 5, 94
- `desktop_ergebnis_zellen.py` (3): 4, 730, 766
- `desktop_formular.py` (5): 2, 58, 115, 148, 172
- `desktop_gemeinsam.py` (8): 81, 370, 436, 489, 505, 516, 528, 550
- `desktop_hilfe.py` (33): 56, 63, 106, 109, 124, 136, 139, 170, 175, 201, 218, 231, 242, 244, 256, 260, 262, 271, 274, 288, 291, 315, 322, 324, 325, 326, 329, 355, 358, 402, 412, 484, 485
- `desktop_import_meldungen.py` (12): 250, 269, 347, 351, 353, 401, 472, 487, 488, 493, 523, 524
- `desktop_rueckgaengig.py` (2): 2, 5
- `desktop_teilnehmer.py` (4): 2, 224, 297, 870
- `desktop_verwaltung.py` (6): 2, 76, 77, 88, 98, 101
- `desktop_web.py` (1): 792
- `desktop_zeitplan.py` (4): 2, 136, 384, 805
- `templates/termin_waehlen.html` (1): 24
- `docs/HANDBUCH.md`: 87 Zeilen

## Fachfragen und unsichere Zuordnungen

1. Der Entwurf hat 13 Ansichten in der Seitenleiste, Strg+1 bis Strg+9 reichen bis „Richter am Handy“. Bekommen Rangliste, Ausdrucke, Richter abrechnen und Datensicherung ein anderes Kürzel oder keines?
2. Bleibt die Rückfrage „Ungespeicherte Ergebnisse“ beim Verlassen der Ergebnisse? Der Plan sagt „Meldungen bleiben“, der Entwurf wechselt ohne Frage und zeigt einen Hinweis.
3. Enter in einer Punktezelle: heute bleibt die Markierung in der Zelle, im Entwurf springt sie ins nächste Feld und danach in die Suche. Welches Verhalten gilt?
4. Welche der Punkte O1 bis O28 bleiben, und wo? Entbehrlich wirken nur O4 und die Alt-Tasten der Menüs.
5. Demo: heute ist der ganze Reiter „Datensicherung“ samt Web-Gruppe gesperrt. Gilt das künftig für „Datensicherung“ und „Richter am Handy“, auch für „Gelöschte Teilnehmer“ (heute im nicht gesperrten Reiter Teilnehmer)?
6. Der Plan nennt „CSV-Import“ wie einen eigenen Reiter. Heute ist es eine Gruppe im Reiter „Formular-Import“. Gemeint ist vermutlich diese Gruppe.
7. Fallen Menüzeile und Alt-Tasten ganz weg? Der Plan ordnet nur das Menü „Ansicht“ ausdrücklich zu, „Einstellungen“ und „Hilfe“ stehen im Entwurf als Ansichten.
8. Das Kästchen „Dateien ohne Nachfrage im Ablageort speichern“ steht heute an zwei Stellen, im Entwurf nur in den Einstellungen. Soll es in „Ausdrucke“ entfallen?
9. Texte mit „Reiter …“ stehen auch in `db_import.py` und `templates/termin_waehlen.html`. Beide gehören zum Umbau der Texte.

## Abgleich der Trefferzahlen

Gezählt per Syntaxbaum in `app.py` und `desktop_*.py`; „in der Liste“ heißt, dass die Zeile dort als Fundstelle steht. Nicht in der Liste: ein `QLineEdit` zum Messen der Spaltenbreite (`desktop_ergebnis.py:816`), das nie sichtbar ist. Dazu sind alle 160 Aufrufe von Meldungen, Rückfragen, Eingabe- und Dateifenstern als eigene Zeilen aufgeführt.

| Aufruf | Treffer | in der Liste |
|---|---|---|
| `QAction(` | 1 | 1 |
| `QCheckBox(` | 15 | 15 |
| `QComboBox(` | 20 | 20 |
| `QDialogButtonBox(` | 15 | 15 |
| `QDoubleSpinBox(` | 1 | 1 |
| `QLineEdit(` | 56 | 55 |
| `QListWidget(` | 3 | 3 |
| `QPlainTextEdit(` | 6 | 6 |
| `QPushButton(` | 111 | 111 |
| `QRadioButton(` | 2 | 2 |
| `QShortcut(` | 9 | 9 |
| `QSpinBox(` | 9 | 9 |
| `QTabWidget(` | 1 | 1 |
| `QTableWidget(` | 6 | 6 |
| `QTextBrowser(` | 1 | 1 |
| `QToolButton(` | 2 | 2 |
| `QTreeWidget(` | 1 | 1 |
| `addAction(` | 14 | 14 |
| `addButton(` | 16 | 16 |
| `addMenu(` | 9 | 9 |
| `setDragDropMode(` | 1 | 1 |
| `setPlaceholderText(` | 25 | 25 |

Reine Textsuche: `QPushButton(` 111, `QToolButton(` 2, `QAction(` 1, `addAction(` 14, `QShortcut(` 9, `customContextMenuRequested` 1, `doubleClicked` 0, `DoubleClicked` 3.
