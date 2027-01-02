# UML-Schaubilder: SHS-Prüfungsprogramm

Stand: 19.10.2026 (nach der Aufteilung von `app.py` und dem Umbau der Ergebniserfassung,
offene Punkte O1–O11), an die neue Oberfläche mit Seitenleiste angepasst am 24.12.2026. Die Schaubilder sind Mermaid-Diagramme; GitHub zeigt sie direkt als
Grafik an. Sie ergänzen `Architektur.md` (Modultabelle, Entscheidungen) um die Abläufe.
Ändert sich ein Ablauf, das passende Diagramm hier mitpflegen.

Inhalt:
1. [Komponenten](#1-komponenten)
2. [Klassen der Desktop-App](#2-klassen-der-desktop-app)
3. [Gesamtablauf eines Prüfungstermins](#3-gesamtablauf-eines-prüfungstermins)
4. [Programmstart und Beenden](#4-programmstart-und-beenden)
5. [Termin öffnen (Prüfungen)](#5-termin-öffnen-prüfungen)
6. [Teilnehmer erfassen und importieren](#6-teilnehmer-erfassen-und-importieren)
7. [Zeitplan](#7-zeitplan)
8. [Ergebnisse erfassen und speichern (Desktop)](#8-ergebnisse-erfassen-und-speichern-desktop)
9. [Rangliste, Stechen und Ausdrucke](#9-rangliste-stechen-und-ausdrucke)
10. [Web-Erfassung am Prüfungstag](#10-web-erfassung-am-prüfungstag) (10a: Veröffentlichen und Zurückholen aus dem Desktop per HTTPS, 10b: Ergebnistabelle, Online-Bewertungsbogen und Sammel-PDF, Stand 19.11.2026)
11. [Datensicherung und Wiederherstellung](#11-datensicherung-und-wiederherstellung)
12. [Update-Prüfung und Sitzungsende](#12-update-prüfung-und-sitzungsende)
13. [Demoprüfung](#13-demoprüfung)

---

## 1. Komponenten

Zwei Oberflächen, eine gemeinsame Fach- und Datenschicht. Pfeile zeigen „benutzt“.

```mermaid
flowchart LR
    subgraph Desktop["Desktop-App (PySide6)"]
        app["app.py<br/>HauptFenster, main()"]
        start["desktop_start.py<br/>StartDialog"]
        reiter["Ansichten: desktop_ueberblick, _checkliste,<br/>_termindaten, _formular, _teilnehmer, _bedarf,<br/>_zeitplan, _ergebnis, _richter_handy, _rangliste,<br/>_auswertung (Ausdrucke), _abrechnung,<br/>_verwaltung (Datensicherung), _einstellungen"]
        bausteine["desktop_seitenleiste.py<br/>desktop_bausteine.py"]
        programm["desktop_programm.py<br/>Version/Update, Sitzungsende,<br/>Zweitstart"]
        dialoge["desktop_dialoge.py (Fassade)<br/>+ desktop_dialoge_basis/_teilnehmer/_termin/_planung, desktop_hilfe"]
        gemeinsam["desktop_gemeinsam.py"]
        darstellung["desktop_darstellung.py"]
        demo["desktop_demo.py<br/>+ demo_daten.py"]
        imp["db_import.py"]
        sich["db_sicherung.py"]
        selbst["selbsttest.py"]
    end

    subgraph Web["Web-Backend (Flask, Container)"]
        web["app_web.py<br/>+ app_web_*.py"]
        tpl["templates/*.html"]
    end

    subgraph Kern["Gemeinsame Schicht"]
        db["db.py<br/>Schema, Migrationen,<br/>Termine, Teilnehmer, Ergebnisse,<br/>Zeitplan, Sync"]
        core["shs_core.py<br/>Wertnoten, Rangliste"]
        pdf["pdf_export.py<br/>alle PDF-Ausdrucke"]
        fach["lr_abrechnung.py, checkliste.py<br/>Fachlogik ohne Qt und DB"]
    end

    sqlite[("SQLite-Datei<br/>je Termin")]
    pg[("PostgreSQL<br/>Schema je Termin")]
    sync["sync_termin.py (CLI)"]
    gh(["GitHub Releases"])

    app --> reiter & programm & dialoge & gemeinsam & darstellung & demo & imp
    app --> start & bausteine
    start --> dialoge & gemeinsam & bausteine & db
    reiter --> dialoge & gemeinsam & bausteine & sich & pdf
    app --> pdf & core & selbst
    demo --> pdf
    imp --> db
    sich --> db
    dialoge --> db
    gemeinsam --> db
    reiter --> db
    reiter & pdf & imp --> fach
    app --> db
    web --> db & tpl
    web -.Sammel-PDF der Bögen, erst beim Aufruf.-> pdf
    pdf --> db
    db --> core
    db --> sqlite
    db --> pg
    sync --> db
    programm -.Update-Prüfung.-> gh
```

---

## 2. Klassen der Desktop-App

Die wichtigsten Klassen und wie sie zusammenhängen. Die Ansichten sind
`QWidget`s im `AnsichtenRahmen` des `HauptFenster`s; Dialoge werden bei Bedarf modal geöffnet (`_ausfuehren`).

```mermaid
classDiagram
    direction LR

    class HauptFenster {
        +conn
        +pfad
        +teilnehmer_tab
        +ergebnis_tab
        +auswertung_tab
        +zeitplan_tab
        +rahmen
        -_veraltete_reiter
        -_darf_wechseln(von, nach)
        -_ansicht_gewechselt(von, nach)
        -_reiter_neu_laden(tab)
        -_kopf_aktualisieren(teilnehmer)
        -_rueckfrage_ungespeichert()
        -_an_bildschirm_anpassen()
        +closeEvent(event)
    }
    class AnsichtenRahmen {
        +ansichten_setzen(ansichten)
        +nach_aufbau_setzen(melden)
        +ansicht(schluessel)
        +ist_gebaut(schluessel)
        +oeffnen(schluessel, rueckfrage)
        +aktueller_schluessel()
        +sperren(schluessel, grund)
        +rueckfrage_setzen(frage)
        +gewechselt Signal
    }
    class Seitenleiste {
        +gewaehlt Signal
        +markieren(schluessel)
        +grund_setzen(schluessel, grund)
    }
    class StartDialog {
        +pfad
        +neu_angelegt
        -_angezeigt
        -_spalte_geklickt(spalte)
        -_aktualisieren()
        -_termin_oeffnen()
        -_neuer_termin()
        -_termin_loeschen()
    }
    class KopfBalken {
        +text_setzen(titel, unterzeile)
        +farben_aktualisieren()
        +knopf_hinzufuegen(knopf, symbol_name)
    }
    class TeilnehmerTab {
        +filter_name
        +rueckgaengig_btn
        -_rueckgaengig_merken(text, aktion)
        -_rueckgaengig_ausfuehren()
    }
    class RueckgaengigSpeicher {
        +knopf
        +merken(beschreibung, aktion)
        +entnehmen()
    }
    TeilnehmerTab *-- RueckgaengigSpeicher
    class FormularImportTab
    class ErgebnisTab {
        +tabelle
        +filter_name
        +bewertungsbogen_btn
        +aktualisieren()
        +aktualisieren_falls_geaendert()
        +alle_speichern(meldungen)
        +aus_anderer_ansicht_speichern(meldungen)
        +vor_dem_speichern_abgleichen(meldungen)
        +farben_auffrischen()
        +hat_ungespeicherte_aenderungen()
        +punkte(zeile, disziplin)
        +punkte_eintragen(...)
        +status_setzen(...)
        +zelle_gesperrt(...)
    }
    class _ErgebnisTabelle {
        +moveCursor()
        +keyPressEvent()
        +offenen_editor_beenden()
    }
    class _PunkteDelegate {
        +createEditor()
        +setEditorData()
        +setModelData()
        +paint()
    }
    class _DqDelegate {
        +paint()
        +createEditor()
        +setEditorData()
        +setModelData()
    }
    class _AbbruchDelegate {
        +paint()
        +createEditor()
        +setEditorData()
        +setModelData()
    }
    class _AbbruchAuswahl {
        +keyPressEvent()
        +wheelEvent()
    }
    class _PunkteItem
    class _GrundItem {
        +grund()
        +setGrund()
    }
    class _DqItem
    class _AbbruchItem
    _GrundItem <|-- _DqItem
    _GrundItem <|-- _AbbruchItem
    _AbbruchDelegate <|-- _DqDelegate
    _AbbruchDelegate ..> _AbbruchAuswahl : erzeugt
    class AuswertungTab
    class TeilnehmerUebersichtTab
    class ExportTab
    class ZeitplanTab
    class AbrechnungTab
    class UeberblickAnsicht
    class ChecklisteAnsicht {
        +zur_checkliste()
    }
    class TermindatenAnsicht {
        +veranstaltung_geaendert Signal
    }
    class EinstellungenAnsicht
    class HilfeAnsicht
    class lr_abrechnung {
        <<Modul>>
        +abrechnungszeilen()
        +betrag_in_worten()
    }
    class checkliste {
        <<Modul>>
        +struktur()
        +erledigte()
    }
    class DatensicherungTab
    class Wiederherstellung {
        +starten()
        -_konflikt_abfragen(dateiname)
    }
    class RichterHandyAnsicht {
        +web_veroeffentlichen_btn
        +web_holen_btn
        +web_verbindung_btn
        +ergebnisse_aus_web_uebernommen Signal
    }
    class desktop_web {
        <<Modul>>
        +termin_veroeffentlichen()
        +ergebnisse_aus_web_holen()
        +verbindung_einrichten()
        +mit_web_anmeldung()
        +im_hintergrund()
    }
    class WebVerbindungsDialog {
        +fingerabdruck_holen()
        +testen()
    }
    class WebBerichtDialog
    class FragenDialog
    class web_sync {
        <<Modul ohne Qt>>
        +hole_fingerabdruck()
        +WebClient
        +adresse_pruefen()
        +teilnehmer_aus_antwort()
    }
    class web_tresor {
        <<Modul, nur Windows>>
        +passwort_speichern()
        +passwort_lesen()
        +passwort_loeschen()
    }
    class desktop_container {
        <<Modul, nur Windows>>
        +Steuerung
        +ContainerBereich
        +AdminDialog
        +ueberblick_hinweise()
        +beenden_klaeren()
    }
    class container_weg {
        <<Modul ohne Qt>>
        +gesamtstand()
        +eintragen()
        +vorbereitung()
        +pruefungstag()
    }
    class container_verwaltung {
        <<Modul ohne Qt>>
        +Rahmen
        +Verwaltung
        +offene_ergebnisse()
    }
    class web_beleg {
        <<Modul ohne Qt>>
        +beleg_eintragen()
        +beleg_zuruecknehmen()
        +belege_behalten()
        +belege_zum_sichern()
        +belege_der_datei()
        +geloescht_merken()
        +geloeschter_zurueck()
        +bestaetigt_lesen()
        +bestaetigt_merken()
        +abweichungen_lesen()
        +aus_kopie_merken()
        +aus_kopie_lesen()
        +tabelle_heil()
        +starter_eintragen()
        +starter_lesen()
    }
    class container_voraussetzungen {
        <<Modul ohne Qt>>
        +fakten_lesen()
        +bewerten()
        +netz_freigeben()
    }
    class container_podman {
        <<Modul ohne Qt>>
        +Podman
        +programm_starten()
    }
    class VersionDialog
    class LizenzDialog
    class SitzungsendeFilter
    class DemoTour {
        +starten()
        +beenden()
    }
    class DemoPanel
    class DemoMarkierung
    class DemoSchritt

    class TeilnehmerDialog
    class TerminImportDialog
    class VeranstaltungsDialog
    class SicherungErstellenDialog
    class SicherungTeilnehmerDialog
    class ErgebnisseSicherungDialog
    class PruefungsblockDialog
    class PauseDialog
    class BewertungsbogenAuswahlDialog
    class StartnummerTauschenDialog
    class HilfeDialog

    HauptFenster *-- AnsichtenRahmen
    AnsichtenRahmen *-- Seitenleiste
    AnsichtenRahmen o-- UeberblickAnsicht
    AnsichtenRahmen o-- ChecklisteAnsicht
    AnsichtenRahmen o-- TermindatenAnsicht
    AnsichtenRahmen o-- FormularImportTab
    AnsichtenRahmen o-- TeilnehmerTab
    AnsichtenRahmen o-- TeilnehmerUebersichtTab
    AnsichtenRahmen o-- ZeitplanTab
    AnsichtenRahmen o-- ErgebnisTab
    AnsichtenRahmen o-- RichterHandyAnsicht
    AnsichtenRahmen o-- AuswertungTab
    AnsichtenRahmen o-- ExportTab
    AnsichtenRahmen o-- AbrechnungTab
    AnsichtenRahmen o-- DatensicherungTab
    AnsichtenRahmen o-- EinstellungenAnsicht
    AnsichtenRahmen o-- HilfeAnsicht
    StartDialog *-- KopfBalken
    HauptFenster ..> ChecklisteAnsicht : „Alle zeigen“ im Überblick → zur_checkliste
    HauptFenster ..> VersionDialog : öffnet
    VersionDialog ..> LizenzDialog : öffnet
    HauptFenster ..> DemoTour : startet
    HauptFenster ..> SitzungsendeFilter : über sitzungsende_einrichten

    ErgebnisTab *-- _ErgebnisTabelle
    _ErgebnisTabelle o-- _PunkteItem
    _ErgebnisTabelle o-- _DqItem
    _ErgebnisTabelle o-- _AbbruchItem
    _ErgebnisTabelle --> _PunkteDelegate : Punktespalten
    _ErgebnisTabelle --> _DqDelegate : DQ und Grund
    _ErgebnisTabelle --> _AbbruchDelegate : Abbruchgrund

    TeilnehmerTab ..> TeilnehmerDialog
    TeilnehmerTab ..> TerminImportDialog
    TeilnehmerTab ..> StartnummerTauschenDialog
    TeilnehmerTab ..> BewertungsbogenAuswahlDialog
    ZeitplanTab ..> PruefungsblockDialog
    ZeitplanTab ..> PauseDialog
    TermindatenAnsicht ..> VeranstaltungsDialog
    ChecklisteAnsicht ..> checkliste : Haken, eigene Punkte
    AbrechnungTab ..> lr_abrechnung : Rechnung
    StartDialog ..> VeranstaltungsDialog : neuer Termin
    DatensicherungTab ..> SicherungErstellenDialog
    DatensicherungTab ..> Wiederherstellung
    StartDialog ..> Wiederherstellung : auch ohne Termin
    DatensicherungTab ..> ErgebnisseSicherungDialog : Ergebnisse aus Kopie
    RichterHandyAnsicht ..> desktop_web : Web-Knöpfe
    TeilnehmerTab ..> desktop_web : im Web veröffentlicht?
    HauptFenster ..> RichterHandyAnsicht : Signal ergebnisse_aus_web_uebernommen → Ansichten neu laden
    desktop_web ..> WebVerbindungsDialog
    desktop_web ..> WebBerichtDialog
    desktop_web ..> BerichtigungenDialog
    desktop_web ..> web_sync : HTTPS mit Pinning
    desktop_web ..> web_tresor : Passwort
    RichterHandyAnsicht ..> desktop_container : Web-Version auf diesem Rechner
    HauptFenster ..> desktop_container : Frage beim Beenden
    desktop_container ..> container_verwaltung : im Hintergrund
    desktop_container ..> container_weg : Stand und nächster Schritt
    desktop_container ..> web_beleg : geholt?
    desktop_container ..> container_voraussetzungen
    StartDialog ..> desktop_container : vorbereiten ohne Termin
    container_verwaltung ..> container_podman
    container_voraussetzungen ..> container_podman
    TeilnehmerTab ..> SicherungTeilnehmerDialog : Aus Sicherung holen
    HauptFenster ..> HilfeDialog

    DemoTour *-- DemoPanel
    DemoTour *-- DemoMarkierung
    DemoTour o-- DemoSchritt : Willkommen + 17 Schritte
```

---

## 3. Gesamtablauf eines Prüfungstermins

Vom Anlegen bis zur Ergebnisliste. Gestrichelte Wege sind optional.

```mermaid
flowchart TD
    start([Prüfung geplant]) --> anlegen[Termin anlegen<br/>StartDialog → VeranstaltungsDialog<br/>eine .sqlite-Datei je Termin]
    anlegen --> verw[Veranstaltungsdaten pflegen<br/>Verein, Datum, Richter,<br/>angebotene Prüfungen,<br/>Startnummern-Bereiche]
    verw --> tn{Teilnehmer erfassen}
    tn -->|einzeln| dlg[TeilnehmerDialog]
    tn -->|Liste| csv[CSV- / OMA-Import]
    tn -->|Anmeldeformulare| form[Meldungen einlesen<br/>ausgefüllte PDF-Formulare]
    tn -->|anderer Termin| alt[Stammdaten aus<br/>anderem Termin]
    dlg & csv & form & alt --> nummern[Startnummern vergeben<br/>„Fehlende Startnummern vergeben…“]
    nummern --> bezahlt[Bezahlt / keine Teilnahme<br/>markieren]
    bezahlt --> zeit[Zeitplan<br/>automatisch verteilen,<br/>Blöcke und Pausen anpassen]
    zeit --> druck1[Ausdrucke vor der Prüfung<br/>Zeitplan, Bewertungsbögen,<br/>Etiketten auch für Behältnisse, Richter-Bedarf mit Anzahl Behältnisse]
    druck1 --> tag{Prüfungstag:<br/>wo werden Ergebnisse erfasst?}
    tag -->|Desktop| erf[Ergebnisse eintragen<br/>Punkte, DQ, Abbruch<br/>„n Änderungen speichern“ / Strg+S]
    tag -.->|mehrere Richter| webv[Termin im Web veröffentlichen<br/>Richter erfassen im Browser<br/>Ergebnisse zurückholen]
    webv -.-> erf
    erf --> ausw[Rangliste<br/>Wertnoten, Plätze]
    ausw --> stech{Gleichstand um Platz 1<br/>und Prüfung vor 01.01.2027?}
    stech -->|ja| stechen[„Stechen-Sieger festlegen…“]
    stech -->|nein| druck2
    stechen --> druck2[Ergebnisliste, Statistik,<br/>Übersicht Prüfungsleitung als PDF]
    druck2 --> abr[Leistungsrichter abrechnen<br/>Richter abrechnen: Kilometer eintragen,<br/>Übersicht, Quittungen, CSV]
    abr --> sich[Datensicherung<br/>ZIP, optional verschlüsselt]
    sich --> ende([Termin abgeschlossen])
```

---

## 4. Programmstart und Beenden

`app.main()` bis zur Ereignisschleife und das Beenden des Hauptfensters.

```mermaid
stateDiagram-v2
    [*] --> Argumente
    Argumente --> Selbsttest : --selbsttest
    Selbsttest --> [*] : Exit-Code 0/1 + Protokoll

    Argumente --> Einrichten : normaler Start
    note right of Einrichten
        Absturzprotokoll, Laufkennung (Mutex für das Setup),
        Fehlerfenster, deutsche Qt-Texte, Design und Schrift
    end note
    Einrichten --> Zweitstart
    Zweitstart --> [*] : läuft schon, Nutzer bricht ab
    Zweitstart --> DemoResteAufraeumen
    DemoResteAufraeumen --> Startdialog

    state Startdialog {
        [*] --> Terminliste
        Terminliste --> NeuerTermin : „Neuen Termin anlegen…“
        NeuerTermin --> Terminliste : abgebrochen
        Terminliste --> Gewaehlt : Termin gewählt
        NeuerTermin --> Gewaehlt : angelegt
        Terminliste --> DemoAusStart : „Demoprüfung“
        DemoAusStart --> Terminliste
    }
    Startdialog --> [*] : abgebrochen
    Gewaehlt --> TerminOeffnen
    TerminOeffnen --> Startdialog : nicht öffenbar / „Nein“ bei großer Datei
    TerminOeffnen --> Hauptfenster : Verbindung offen

    state Hauptfenster {
        [*] --> Arbeiten
        Arbeiten --> Arbeiten : Ansicht wechseln (Rückfrage bei ungespeicherten Ergebnissen)
        Arbeiten --> Terminwechsel : „Anderer Termin“
        Terminwechsel --> Arbeiten : abgebrochen
        Terminwechsel --> Arbeiten : neuer Termin geladen
        Arbeiten --> Schliessen : Fenster-X / Windows meldet ab
    }
    state Schliessen {
        [*] --> AutoSpeichern : ungespeicherte Ergebnisse
        [*] --> ContainerFrage : nichts offen
        [*] --> Nachfrage : Löschen noch rückgängig (nur Fenster-X, nicht Windows/Setup)
        AutoSpeichern --> ContainerFrage : alles gespeichert
        AutoSpeichern --> Nachfrage : Zeile nicht speicherbar
        [*] --> Nachfrage : Eingabe wie „45,“ nicht übernommen
        Nachfrage --> ContainerFrage : „Ja, verwerfen“
        ContainerFrage --> Ende : läuft keiner, „Weiterlaufen lassen“, „Stoppen“ oder „Trotzdem beenden“
    }
    note right of Schliessen
        ContainerFrage nur unter Windows, nur bei Fenster-X und nur, wenn der
        SHS-Container zuletzt lief; Nachsehen höchstens 15 Sekunden
    end note
    Nachfrage --> Hauptfenster : „Nein“ (Vorgabe)
    ContainerFrage --> Hauptfenster : „Abbrechen“ / „Erst Ergebnisse holen…“
    Ende --> [*]
```

---

## 5. Termin öffnen (Prüfungen)

`_termin_oeffnen_mit_meldung` → `db.termin_oeffnen`. Fremde Dateien werden zuerst nur
lesend geprüft, bevor das Programm hineinschreibt.

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant S as StartDialog
    participant A as app._termin_oeffnen_mit_meldung
    participant D as db.termin_oeffnen
    participant F as SQLite-Datei

    N->>S: Termin wählen
    S->>A: pfad
    A->>D: termin_oeffnen(pfad)
    D->>F: existiert? Größe?
    alt Datei fehlt
        D-->>A: TerminNichtOeffenbar
        A-->>N: Meldung, zurück zum Startdialog
    else größer als 50 MB
        D-->>A: TerminUngewoehnlichGross
        A->>N: „ungewöhnlich groß, trotzdem öffnen?“
        N-->>A: Ja
        A->>D: termin_oeffnen(pfad, groesse_bestaetigt=True)
        Note over D: ohne Schrittgrenze prüfen
    end
    D->>F: liegengebliebenes Journal zurückspielen
    D->>F: nur lesend öffnen
    Note over D,F: Schrittgrenze (lesen_begrenzen),<br/>Aufbau prüfen, quick_check
    alt beschädigt / fremd / zu aufwendig
        D-->>A: TerminNichtOeffenbar (Klartext)
        A-->>N: Meldung
    else in Ordnung
        D->>F: init_db (Migrationen)
        D->>F: Schreibprobe (PRAGMA user_version)
        D->>D: Wertebereiche prüfen
        D-->>A: Verbindung
        A-->>S: conn
    end
```

---

## 6. Teilnehmer erfassen und importieren

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant T as TeilnehmerTab
    participant FI as FormularImportTab
    participant DL as TeilnehmerDialog / TerminImportDialog
    participant I as db_import
    participant D as db

    alt einzeln
        N->>T: „Teilnehmer hinzufügen…“ / Doppelklick
        T->>DL: TeilnehmerDialog
        N->>DL: Daten eingeben
        DL-->>N: Rückfrage bei doppelter Meldung, später Ummeldung oder schon bewertetem Team
        DL->>D: add_teilnehmer / update_teilnehmer
        D-->>DL: Startnummer doppelt? → Fehler im Klartext
    else CSV oder OMA-Meldeliste
        N->>T: Import wählen, Datei
        T->>I: importiere_teilnehmer_aus_csv / _aus_oma
        I-->>T: Excel- oder .ods-Datei? → Meldung, nichts importiert
        I->>D: je Zeile anlegen (Dubletten, Angebot prüfen)
        I-->>T: Bericht (übernommen, verworfen mit Grund,<br/>Hinweise zu Ummeldung und Mehrfachmeldungen)
    else ausgefüllte Anmeldeformulare
        N->>FI: PDF-Dateien wählen
        FI->>I: importiere_anmeldeformular_pdf
        I->>D: anlegen
        I-->>FI: Bericht
    else aus anderem Termin
        N->>T: „Aus anderem Termin importieren…“
        T->>DL: TerminImportDialog
        DL->>D: termin_lesend_pruefen + quick_check
        N->>DL: Teilnehmer auswählen
        DL->>I: importiere_teilnehmer_stammdaten
        I-->>DL: Hinweis auf nicht angebotene Prüfungen
    end
    N->>T: „Fehlende Startnummern vergeben…“
    T->>D: fehlende_startnummern_vergeben (je Prüfung aus den Bereichen)
    T->>T: Liste neu laden
```

---

## 7. Zeitplan

```mermaid
flowchart TD
    a[ZeitplanTab öffnen] --> s{db.zeitplan_schaeden:<br/>Werte lesbar?}
    s -->|nein| t[Statt der Spalten: was nicht lesbar ist und was hilft<br/>PDF gesperrt, geändert wird nichts]
    t -->|„Automatisch verteilen…“,<br/>wenn die Richter lesbar sind| v
    t -->|sonst| u[Sicherung unter „Datensicherung“ wiederherstellen]
    s -->|ja, ggf. Hinweis: Startzeit 09:00 Uhr, Abstand 10 Minuten,<br/>Einträge ohne Richter| b[Richter-Spuren aus den<br/>Veranstaltungsdaten]
    b --> c{Aktion}
    c -->|„Automatisch verteilen…“| v[VerteilenDialog<br/>optional Mittagspause, auch „genau“ zur Uhrzeit<br/>optional jede Disziplin nur bei einem Richter zugleich]
    v --> d[db: Prüfungsblöcke auf Richter verteilen<br/>DK-Mindestabstand beachten, Starts eines Hundes<br/>bzw. Hundeführers nacheinander]
    d --> d2{Überschneidung übrig?}
    d2 -->|ja| d3[längerer Tag mit Wartezeit,<br/>die Meldung nennt die Verlängerung]
    d2 -->|nein| d4[ggf. Pause bei allen Richtern]
    d3 --> d4
    c -->|Block hinzufügen| e[PruefungsblockDialog]
    c -->|Pause einfügen| f[PauseDialog<br/>an Position oder bei allen Richtern,<br/>optional fest zur Uhrzeit fest_um:<br/>unterbricht den laufenden Block<br/>zwischen zwei Teams]
    c -->|Eintrag bearbeiten| m[db.zeitplan_eintrag<br/>Block: Dauer je Teilnehmer, Pause: PauseDialog]
    c -->|zu anderem Richter<br/>ziehen oder „Zu …“| x[db: umhängen, an der gezogenen Stelle<br/>bzw. zur bisherigen Uhrzeit einsortieren]
    c -->|„Rückgängig“ / Strg+Z,<br/>nur der letzte Schritt| r{db.zeitplan_stand_herstellen:<br/>Plan und Starts wie nach dem Schritt?}
    r -->|ja| q[Stand vor dem Schritt<br/>in einer Transaktion gespeichert]
    r -->|nein| w[verfallen, Grund in der Fußleiste]
    q --> g
    d4 & e & f & m & x --> g[db.berechne_zeitplan / berechne_zeitplan_bloecke]
    g --> h[db.zeitplan_ueberschneidungen]
    h --> i{Überschneidungen<br/>oder offene Starts?}
    i -->|ja| j[Hinweis in der Ansicht<br/>nach dem Verteilen zusätzlich eine Warnung]
    i -->|nein| k[Plan fertig<br/>nach dem Verteilen: Bestätigung]
    j --> c
    k --> l[Zeitplan als PDF<br/>pdf_export]
```

---

## 8. Ergebnisse erfassen und speichern (Desktop)

Seit O8 sind die Zellen `QTableWidgetItem`s; ein Eingabefeld entsteht nur beim Bearbeiten.
Gespeichert wird erst mit dem Knopf „n Änderungen speichern“ (oder Strg+S). Schnelleingabe ohne Maus:
Startnummer in die Suche, Enter, Punkte je Feld mit Enter; nach dem letzten Feld springt die Eingabe
zurück in die Suche (`_zum_treffer`, `_weiter_nach`, `_zur_suche`).

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant TB as _ErgebnisTabelle
    participant DG as _PunkteDelegate
    participant E as ErgebnisTab
    participant H as HauptFenster
    participant D as db

    N->>TB: Zelle anklicken, lostippen
    TB->>DG: createEditor (nimmt jeden Text an)
    DG->>DG: setEditorData (nur solange nicht getippt)
    N->>DG: Ziffern, dann Tab / Enter
    DG->>E: _wert_beim_tippen_pruefen → Hinweis mit Grund
    DG->>E: setModelData → punkte_setzen
    alt keine ganze Zahl („45,“)
        E->>E: unlesbares_eintragen: steht rot in der Zelle,<br/>darunter bleibt der alte Wert
    else ganze Zahl
        E->>TB: Zelltext setzen
        TB->>E: itemChanged → _zelle_geaendert
    end
    E->>E: Zeile gelb „nicht gespeichert“,<br/>zu hoch → roter Rahmen + Hinweis (zu_hoch_label)
    opt DQ (Auswahlliste mit Grund, ein Klick oder Leertaste klappt auf)
        N->>TB: Eintrag wählen (_DqDelegate.setModelData)
        TB->>E: _dq_auswaehlen
        E->>D: dq_vorschau (Stand aller Zeilen, schreibt nichts)
        alt ab 01.01.2027 und weitere Starts betroffen
            E->>N: Rückfrage mit allen Starts: „Alle disqualifizieren“,<br/>„Nur Starts von …“ bzw. „Alle zurücknehmen“, „Abbrechen“ (Vorgabe)
            N-->>E: Abbrechen → nichts ändert sich
            E->>TB: _dq_anwenden: alle betroffenen Zeilen ändern<br/>(zurückgezogene Starts in _dq_ohne_zeile merken)
        else Zeile hat schon Punkte
            E->>N: Rückfrage „Disqualifizieren?“ (Vorgabe Nein)
            N-->>E: Nein → Zelle bleibt unverändert
        end
        TB->>E: itemChanged → _zelle_geaendert → _status_umgeschaltet
        E->>E: Punktezellen leeren und sperren, Werte merken<br/>(_gesperrte_punkte: mitgespeichert, nicht gewertet,<br/>beim Zurücknehmen wieder da)
    end
    opt Abbruchgrund (Auswahlliste, ein Klick oder Leertaste klappt auf)
        N->>TB: Grund wählen (_AbbruchDelegate.setModelData)
        TB->>E: itemChanged → _zelle_geaendert → _status_umgeschaltet
        E->>E: Punktezellen bleiben offen (Teilbewertung),<br/>Abbruch ohne Grund sperrt nur vor 01.01.2027
    end
    N->>E: „n Änderungen speichern“ / Strg+S
    E->>TB: offenen_editor_beenden (übernehmen)
    E->>D: setze_status_mehrere (alle geänderten DQ und Abbrüche,<br/>weitergeben=False: der Stand der Zeilen gilt)
    loop je geänderte Zeile
        E->>E: Eingaben prüfen (beide Felder, Höchstwerte)
        E->>D: eintragen_ergebnis
    end
    Note over E,D: ab vielen Teilnehmern eine Transaktion,<br/>bei Fehler Rollback und alles bleibt gelb
    E-->>N: „n Teilnehmer gespeichert“ oder Liste der Fehler

    alt Ansicht wechseln mit ungespeicherten Ergebnissen
        H->>N: „Jetzt speichern?“ Speichern / Nein / Abbrechen
    else Fenster schließen
        H->>E: aus_anderer_ansicht_speichern (automatisch)
        E->>E: vor_dem_speichern_abgleichen (inzwischen geänderte Meldungen),<br/>dann alle_speichern
        E-->>H: Rest nicht speicherbar → Rückfrage
        opt Eingabe wie „45,“ nicht übernommen (abgelehnte_eingabe), auch beim Terminwechsel und Demostart
            H->>E: abgelehntes_feld_da (gleicht ab)
            H->>N: „Eingabe nicht übernommen“: trotzdem beenden? (mit Rest nur eine gemeinsame Frage)
            N-->>H: Nein → zurueck_zur_abgelehnten_eingabe<br/>(Filter aufheben, Feld öffnen)
        end
    else Speichern aus Überblick oder Rangliste, Terminwechsel, Demo
        H->>E: ebenso erst abgleichen, dann speichern
        E-->>N: „Eingaben verworfen“, wenn Punkte nicht mehr passen
    else Schließen nach der Zusage an Windows
        H->>E: nach_zusage_speichern: nur seitdem Eingegebenes, ohne Fenster,<br/>ausdrücklich Verworfenes bleibt weg
    end
```

---

## 9. Rangliste, Stechen und Ausdrucke

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant AT as AuswertungTab
    participant D as db
    participant C as shs_core
    participant X as ExportTab
    participant P as pdf_export
    participant G as desktop_gemeinsam
    participant U as desktop_ungespeichert

    N->>AT: Rangliste öffnen / Filter
    AT->>D: berechne_auswertung(conn)
    D->>C: berechne_wertnote_ed / berechne_wertnote_dk
    D->>C: berechne_rangliste (DQ/Abbruch ohne Platz, Stechen nur vor 01.01.2027,<br/>ab dann Gleichstand über die Suchpunkte)
    C-->>D: Teilnehmerergebnisse
    D-->>AT: Ergebnisse + Stechen-Gruppen
    opt Gleichstand um Platz 1, Prüfung vor 01.01.2027
        N->>AT: „Stechen-Sieger festlegen…“
        AT->>D: Stechen-Sieger speichern
        AT->>D: berechne_auswertung (neu)
    end
    N->>X: Ausdruck wählen (Ergebnisliste, Statistik, …)
    opt Ausdruck mit Ergebnissen, Eingaben noch nicht gespeichert oder keine ganze Zahl („45,“)
        X->>U: ergebnisse_klaeren (ebenso AuswertungTab und einzelner Bogen)
        U->>N: Rückfrage: Speichern, ohne diese Änderungen erstellen oder Abbrechen
        N-->>U: Antwort
        U-->>X: weiter oder abbrechen (dann entsteht kein PDF)
    end
    opt Ergebnisliste oder Ranglistendruck
        X->>AT: ergebnisliste_klaeren: Ungespeichertes, fehlende Ergebnisse und offenes Stechen in einer Rückfrage
        AT-->>X: weiter („Trotzdem erstellen“, PDF als „Zwischenstand“) oder abbrechen
    end
    X->>G: _pdf_exportieren (Ablageort Termine\Ausdrucke\Termin)
    G->>P: erstelle_…_pdf(conn, ziel)
    P->>D: Daten lesen
    P-->>G: PDF-Datei
    G-->>N: „gespeichert“ mit „PDF öffnen“ / „Ordner zeigen“
```

---

## 10. Web-Erfassung am Prüfungstag

Optional für größere Prüfungen: mehrere Richter erfassen gleichzeitig im Browser.
PostgreSQL hält je Termin ein eigenes Schema.

```mermaid
sequenceDiagram
    autonumber
    actor PL as Prüfungsleitung (Admin)
    actor R as Richter
    participant W as app_web (Flask)
    participant D as db
    participant PG as PostgreSQL

    PL->>W: Login, /admin/termine
    PL->>W: SQLite-Termin hochladen (veröffentlichen)
    W->>D: exportiere_termin_nach_postgres
    D->>PG: neues Schema mit Teilnehmern
    W-->>PL: Termin veröffentlicht

    R->>W: Login (CSRF, Session)
    R->>W: /termin-waehlen
    R->>W: /teilnehmer (Liste, Filter)
    R->>W: /teilnehmer/id öffnen
    W->>D: Ergebnis lesen (Stand beim Laden merken)
    R->>W: Punkte speichern (POST)
    W->>W: Eingaben prüfen (Bereiche, beide Felder)
    alt fehlerhaft
        W-->>R: Seite mit Fehlertext und den eingegebenen Werten
    else in Ordnung
        W->>D: eintragen_ergebnis nur für Disziplinen, die dieser Richter geändert hat
        Note over W,D: Schutz vor verlorenen Änderungen: unveränderte Disziplinen<br/>überschreiben keine Eingabe eines anderen Richters
        alt Knopf „Bewertungsbogen … öffnen“
            W-->>R: weiter zum Online-Bewertungsbogen der Disziplin (10b)
        else „Speichern“
            W-->>R: zurück zur Teilnehmerliste mit „Gespeichert: Name.“
        end
    end

    PL->>W: Termin zurückholen (eigene SQLite-Datei hochladen)
    W->>D: importiere_ergebnisse_aus_postgres
    D->>PG: Ergebnisse lesen
    D-->>W: Bericht + aktualisierte Datei
    W-->>PL: Download-Link (einmalig)
    PL->>PL: Datei im Desktop öffnen,<br/>Rangliste wie gewohnt
```

Ohne Browser geht dasselbe über `sync_termin.py` auf der Kommandozeile.

### 10a. Veröffentlichen und Zurückholen aus dem Desktop (HTTPS, `/api/`)

Zweiter Weg neben dem Browser: der Desktop spricht direkt mit dem Web-Server (Ansicht
„Richter am Handy“). Nur HTTPS; das selbstsignierte Serverzertifikat wird über
seinen SHA-256-Fingerabdruck geprüft (Pinning), bevor etwas gesendet wird.

```mermaid
sequenceDiagram
    autonumber
    actor PL as Prüfungsleitung
    participant DW as desktop_web
    participant WS as web_sync
    participant TR as web_tresor (Windows-Tresor)
    participant S as Web-Server (Proxy + /api/)
    participant DB as db (Termin-Datei)

    Note over PL,S: Einmalig: Web-Verbindung einrichten (Trust on first use)
    PL->>DW: Web-Verbindung…
    DW->>WS: hole_fingerabdruck (TLS-Handshake, nichts gesendet)
    WS->>S: TLS verbinden
    S-->>WS: Zertifikat
    WS-->>DW: SHA-256-Fingerabdruck
    DW-->>PL: Fingerabdruck in Zweierblöcken
    PL->>DW: bestätigt (Abgleich mit dem Betreiber)
    DW->>DW: Adresse, Benutzer, Fingerabdruck in QSettings

    Note over PL,S: Für die Richter veröffentlichen
    PL->>DW: Für die Richter veröffentlichen…
    DW->>DW: ungespeicherte Eingaben und fehlende Startnummern klären
    Note over DW: Terminliste laden: Steht der Termin schon im Web, fragen (Ersetzen siehe unten), sonst Bestätigung
    DW->>DB: Upload mit zufälliger Kennung vormerken, konsistente Kopie (sqlite backup, ohne Vergleichsbasis) in Temp-Datei
    DW->>TR: passwort_lesen
    TR-->>DW: Passwort oder nichts
    Note over DW: sonst das bis Programmende gemerkte Passwort (nur Arbeitsspeicher, gleiche Verbindung), sonst Abfrage
    DW->>WS: WebClient.anmelden (im Hintergrund-Thread)
    WS->>S: TLS verbinden, Fingerabdruck prüfen
    alt Fingerabdruck weicht ab
        WS-->>DW: ZertifikatFehler, nichts gesendet
        DW-->>PL: Warnung
    else stimmt
        WS->>S: POST /api/login
        S-->>WS: Token
        WS->>S: POST /api/termine (multipart sqlite_datei, upload_kennung)
        S-->>WS: 201 Termin (schema_name, upload_kennung) + dublette_hinweis
        WS->>S: GET /api/termine/schema/ergebnisse
        S-->>WS: Teilnehmer mit ihren IDs im Web, kennung
        WS-->>DW: Ergebnis
        DW->>DW: Zuordnung Datei ↔ schema_name merken
        DW->>DB: basis_nach_upload (Kennung stimmt: hochgeladener Stand als Vergleichsbasis)
        DW-->>PL: veröffentlicht (Container: ob die Handys herankommen)
    end

    Note over PL,S: Ergebnisse der Richter holen
    PL->>DW: Ergebnisse der Richter holen…
    DW->>WS: anmelden, GET /api/termine
    S-->>WS: Terminliste (Verein, Ort, Datum, kennung, upload_kennung)
    loop gemerkter Termin und alle, die die Datei schon kennt
        WS->>S: GET /api/termine/schema/ergebnisse
        S-->>WS: Teilnehmer mit Ergebnis (JSON)
    end
    WS-->>DW: teilnehmer_aus_antwort
    DW-->>PL: Bestätigung (Web-Termin mit Verein, Ort, Datum, was neu ist; ist nichts neu, ohne Rückfrage)
    DW->>DB: offene_fragen (nur Nachname oder Hund weicht ab, im Web gelöschte Punkte, Widerspruch)
    DW->>DW: FragenDialog, Haken je Frage
    DW->>DB: auto_sicherung_erstellen (Mindestabstand 0)
    DW->>DB: importiere_web_staende (Zuordnung, je Wert entscheiden, Werte und Basis zusammen speichern)
    DB-->>DW: ImportBericht
    DW-->>PL: Bericht, Ansichten werden neu geladen
```

**Ersetzen eines schon veröffentlichten Termins** (seit 25.12.2026), auch von mehreren, die nachweislich aus dieser Datei stammen
(seit 26.12.2026). Zugeordnet bleibt der alte, bis das erste Löschen bestätigt ist:

```mermaid
flowchart TD
    H[Ergebnisse aus allen alten holen, Prüfwerte merken] --> O{alles übernommen, kein Widerspruch,<br/>Prüfwerte da?}
    O -- nein --> S[Nicht ersetzen, Grund nennen]
    O -- ja --> N{Steht im Web etwas anders<br/>als in der Datei?}
    N -- ja, abgebrochen --> S
    N -- nein, oder meine Werte gelten --> U[Neuen Termin hochladen] --> P{Starter und Werte<br/>wie in der Datei?}
    P -- nein --> Z[Alle bleiben, der alte gilt]
    P -- ja --> L[Jeden alten einzeln löschen, nur wenn sein Prüfwert noch stimmt]
    L -- alle gelöscht --> F[Neuer Termin zugeordnet]
    L -- keiner gelöscht, geändert --> W[Neuen wieder entfernen, neu fragen] --> H
    L -- einige gelöscht, andere geändert --> T[Neuer Termin zugeordnet, geänderte bleiben, neu fragen] --> H
    L -- keine Antwort --> A[Neuer und übrige bleiben, nächstes Mal weiter]
```

### 10b. Ergebnistabelle, Online-Bewertungsbogen und Sammel-PDF im Web

Seit 18.11.2026 neben der Erfassung je Teilnehmer: eine Tabelle ähnlich der Desktop-Ansicht
„Ergebnisse eintragen“ (`/ergebnisse`), je Disziplin ein Bewertungsbogen mit Notiz
(`/bewertungsbogen/id/disziplin`, erreichbar aus der Tabelle, aus der Teilnehmerliste und von der
Seite je Teilnehmer, seit 19.11.2026) und ein Sammel-PDF aller benutzten Bögen. Alles ohne JavaScript
(Sicherheitsrichtlinie `script-src 'none'`), geprüft wird auf dem Server.

```mermaid
sequenceDiagram
    autonumber
    actor R as Richter oder Admin
    participant W as app_web (Flask)
    participant D as db
    participant P as pdf_export (reportlab)

    R->>W: GET /ergebnisse (Filter Art/LK, Startnummer, Name)
    W->>D: Teilnehmer und Ergebnisse lesen (Admin: zusätzlich aenderungen_lesen)
    W-->>R: Tabelle, je Zeile versteckter Stand beim Laden (Admin: „zuletzt Konto, vor n Min.“)

    R->>W: POST /ergebnisse (Alle speichern)
    W->>W: Phase 1: alle Zeilen prüfen
    alt eine Zeile fehlerhaft
        W-->>R: nichts gespeichert, Eingaben, Fehler und offene Konflikte je Zeile,<br/>oben „Zur Zeile: Start-Nr. …“ als Sprungmarken
    else alles gültig
        W->>D: Stand je Einheit mit dem geladenen (bzw. zuletzt gezeigten) Stand vergleichen
        alt andere Person war schneller
            W-->>R: Konfliktzeile gelb, nichts überschrieben, eigene Eingabe bleibt stehen,<br/>Haken „Meinen Wert übernehmen“ (leer), übrige Zeilen gespeichert
            R->>W: Haken setzen und Alle speichern: ersetzt genau den gezeigten Stand, ohne Haken bleibt er
        else
            opt ab 01.01.2027 und DQ-Änderung betrifft weitere Starts
                W->>D: dq_vorschau
                W-->>R: Seite „Disqualifikation bestätigen“ (auch „Rücknahme …“ oder „Änderungen bestätigen“),<br/>nennt offene Konflikte, nichts gespeichert
                R->>W: bestätigt (Prüfwert, erneute Konfliktprüfung) oder abgebrochen
            end
            Note over W,D: andere Folgen als bestätigt: Rollback, neu fragen
            W->>D: setze_status_mehrere, eintragen_ergebnis, aenderung_merken (Konto und Zeit, nur Web)
            Note over W,D: ab 200 Zeilen eine Transaktion (Merkzeilen eingeschlossen)
            W-->>R: Redirect, „Gespeichert: N Teilnehmer“ (mit Knopf Bogen: weiter zum Bogen)
        end
    end

    R->>W: Knopf Bogen: POST /ergebnisse (speichert die Tabelle, bei Fehler/Konflikt bleibt die Tabelle), dann GET /bewertungsbogen/id/disziplin
    W->>D: Teilnehmer, Gegenstand, Ergebnis, Notiz, Skizze lesen
    W-->>R: Bogen mit Punkten, Status, Verleitungs-Hinweis, Skizze (3x3-Raster bzw. Behältnis-/Kammer-Nr.), Notiz
    R->>W: POST Bogen (Speichern, nächster Start / Nur speichern / Speichern und zurück / Speichern, weiter mit Disziplin)
    W->>D: gleiche Prüf- und Schreibwege wie die Tabelle
    W->>D: setze_notiz (höchstens 500 Zeichen), setze_skizze (Bereich je LK), aenderung_merken
    alt Speichern, nächster Start
        W-->>R: Bogen der nächsten Startnummer derselben Disziplin (?vorher=id), nach dem letzten zurück zur Herkunft mit ?letzter=1
    else Nur speichern
        W-->>R: Bogen mit „Gespeichert: Start-Nr. …, Gesamtpunktzahl, Status“ und Wertnote
    else Speichern, weiter mit Disziplin (nur Dreikampf)
        W-->>R: Bogen derselben Startnummer in der gewählten Disziplin, Meldung „Gespeichert: Disziplin.“
    else Speichern und zurück
        W-->>R: zurück zur Tabelle, Teilnehmerliste bzw. Seite des Teilnehmers (je nach Herkunft)
    end

    R->>W: GET /ergebnisse/boegen.pdf (gleiche Filter)
    W->>D: benutzte Teilnehmer wählen (Punkte, Status, Skizze oder Notiz)
    alt keine benutzten Bögen oder Fehler
        W-->>R: Redirect zur Tabelle mit festem Hinweis
    else
        W->>P: erstelle_alle_bewertungsboegen_pdf (teilnehmer_ids, nur_benutzte_disziplinen, im Speicher)
        P-->>W: PDF (Einzeldisziplin 1 Blatt, Dreikampf 2 Seiten, teilweise ohne Status: je benutzte Disziplin 1 Blatt)
        W-->>R: Download Bewertungsboegen_Verein_Datum.pdf
    end
```

Die Notizen und Skizzen-Angaben (B21) gehen beim Veröffentlichen mit ins Web und kommen mit „Ergebnisse der Richter holen“ (10a)
in die Termin-Datei zurück; der Web-Stand führt.

---

## 11. Datensicherung und Wiederherstellung

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant DT as DatensicherungTab
    participant SD as StartDialog
    participant W as Wiederherstellung
    participant S as db_sicherung
    participant F as Termine-Ordner
    participant Z as Sicherungs-ZIP
    participant HF as HauptFenster
    participant A as Auto-Sicherung-Ordner

    rect rgba(127,127,127,0.08)
    N->>HF: Termin öffnen / Termin wechseln / Programm beenden
    HF->>S: auto_sicherung_erstellen(conn, pfad)<br/>(Beenden: ohne Mindestabstand,<br/>vor dem Löschen: vor_loeschen=True)
    alt Demo, Test oder PostgreSQL
        S-->>HF: nichts (kein SQLite-backup)
    else letzte Kopie der gleichen Art jünger als 10 Minuten
        S-->>HF: None
    else
        S->>A: backup() in neue Datei, bei Fehler wieder löschen
        S->>A: normale Kopien: letzte 10 behalten,<br/>Kopien vor dem Löschen (_vor-Loeschen): letzte 5, getrennt
    end
    N->>DT: „Ergebnisse wiederherstellen…“
    DT->>A: gewählte Kopie nur lesend öffnen (ErgebnisseSicherungDialog)
    DT->>S: ergebnis_werte_wiederherstellen(angekreuzte Werte)
    HF->>N: Hinweis, wenn der Termin auf USB-Stick/Netzlaufwerk liegt<br/>(Start und Terminwechsel, laufwerksart)
    end

    rect rgba(127,127,127,0.08)
    N->>DT: „Sicherung erstellen…“ (optional Passwort)
    DT->>S: sicherung_erstellen(ziel, …)
    loop je Termin-Datei
        S->>F: nur lesend öffnen, backup() in den Speicher
        alt lesbar
            S->>Z: stimmige Momentaufnahme
        else nicht lesbar
            S->>Z: Datei roh + zugehöriges -journal
        end
    end
    S-->>DT: Anzahl + roh gesicherte Dateien
    DT-->>N: Meldung „gespeichert“
    end

    rect rgba(127,127,127,0.08)
    alt Ansicht „Datensicherung“
        N->>DT: „Sicherung wiederherstellen…“
        DT->>W: starten()
    else Startfenster, auch ohne Termin
        N->>SD: „Sicherung wiederherstellen…“
        SD->>W: starten()
    end
    W->>N: ZIP wählen
    W->>S: sicherung_inhalt (Passwort sofort prüfen)
    W->>N: Konflikte: überschreiben / als Kopie / überspringen<br/>(merkt sich Größe und Änderungszeit der vorhandenen Datei)
    W->>S: sicherung_wiederherstellen(entscheidungen)
    Note over S: hält bis zum Ende die Sperre für andere Programmfenster
    S->>S: alles in Temp-Dateien entpacken (Grenzen, Namen prüfen)
    S->>F: jeden vorhandenen Termin als Kopie aufheben<br/>(„Auto-Sicherung“, _vor-Ueberschreiben, samt Journal/WAL)
    Note over S,N: Kopie misslungen: AufhebenFehlgeschlagenError, nichts ersetzt, Ende
    S->>W: vor_dem_ersetzen: noch alles wie bei der Frage?
    Note over W,N: Neu entstanden oder geändert: „Nichts wiederhergestellt“, Ende
    loop je Termin
        S->>F: alte Datei + altes Journal/WAL beiseitelegen
        S->>F: neue Datei (+ Journal aus dem ZIP) einsetzen
        alt Fehler
            S->>F: alte Dateien zurücklegen
        end
    end
    S-->>W: wiederhergestellte Termine<br/>(TeilweiseWiederhergestelltError nennt die schon ersetzten,<br/>NichtsErsetztError: der erste ist anderswo geöffnet)
    W->>SD: geschrieben(Namen): Liste neu lesen, Termin markieren (nur vom Startfenster aus)
    W-->>N: Bericht: jeder Termin beim Namen, dazu die Kopien
    Note over SD,F: Absturz mitten im Ersetzen: Das nächste Startfenster weist nur auf die Kopie hin<br/>(unterbrochene_ersetzungen), „Kopie übernehmen“ ruft kopie_als_termin
    end
```

---

## 12. Update-Prüfung und Sitzungsende

```mermaid
sequenceDiagram
    autonumber
    actor N as Nutzer
    participant V as VersionDialog
    participant T as Hintergrund-Thread
    participant GH as GitHub API
    participant H as HauptFenster
    participant OS as Windows / Setup

    N->>V: Einstellungen → „Nach Updates suchen…“ bzw.<br/>„Version, Lizenzen und Diagnose…“
    V->>T: _neueste_version_pruefen (Zeitgrenze)
    T->>GH: releases/latest
    GH-->>T: Version
    T-->>V: über _UpdateBote (Signal)
    V-->>N: aktuell / neue Version mit Link / Fehler im Klartext

    OS->>H: commitDataRequest (Abmelden, Setup)
    H->>H: _sitzungsende_pruefen
    alt ungespeicherte Ergebnisse
        H->>H: ErgebnisTab.aus_anderer_ansicht_speichern, erst abgleichen (ohne erlaubte Interaktion: keine Meldung, Gründe ins Absturzprotokoll)
    end
    alt Reste ungespeichert, keine Rückfrage erlaubt
        H-->>OS: manager.cancel() (Beenden abgelehnt)
    else Reste ungespeichert, Rückfrage erlaubt
        H->>H: _ja_nein „trotzdem beenden?“
        H-->>OS: Nein: manager.cancel(), Ja: Beenden erlaubt
    else nur eine Eingabe wie „45,“ nicht übernommen, Rückfrage erlaubt
        H->>H: _trotz_abgelehnter_eingabe „trotzdem beenden?“
        H-->>OS: Nein: manager.cancel() und zurück ins Feld, Ja: Beenden erlaubt
    else alles gespeichert (oder „45,“ ohne erlaubte Rückfrage: nur Protokoll)
        H-->>OS: Beenden erlaubt
    end
    Note over H,OS: Wird ein erlaubtes Beenden doch abgebrochen, nimmt SitzungsendeFilter die Freigabe zurück,<br/>unter Linux die nächste Eingabe (_EingabeNachFreigabe)
```

---

## 13. Demoprüfung

`DemoTour` spielt mit erfundenen Daten (`demo_daten.py`) einen Prüfungstag in einem eigenen
Temp-Ordner vor; der echte Termin bleibt unberührt.

```mermaid
stateDiagram-v2
    [*] --> Vorbereiten : „Demoprüfung“
    Vorbereiten : eigener Temp-Ordner,<br/>vorheriger Termin gemerkt
    Vorbereiten --> Schritt
    Schritt --> NeuePO : „Neue PO vorführen“<br/>(nur Einführung, vor 01.01.2027)
    NeuePO : Datum 02.01.2027, Daten der neuen PO,<br/>Schritte neu aufbauen, Verlauf leeren
    NeuePO --> Schritt : Einführung neu zeigen
    state Schritt {
        [*] --> Erklaeren : DemoPanel zeigt Text
        Erklaeren --> Vorfuehren : Aktionen nacheinander<br/>(DemoMarkierung rahmt das Element)
        Vorfuehren --> Warten : Schritt fertig
        Warten --> [*] : „Weiter“ oder automatisch nach Countdown
    }
    Schritt --> Schritt : nächster Schritt
    Schritt --> Zurueck : „Schritt zurück“ (ab Schritt 4)
    Zurueck : Stand vor dem vorigen Schritt<br/>wiederherstellen, Ansichten neu aufbauen<br/>(aus 10/11: zurück bis Schritt 8)
    Zurueck --> Schritt : vorigen Schritt neu abspielen
    note right of Schritt
        Willkommen, dann 17 Schritte:
        1 Termin anlegen, 2 gespeichert, 3–4 Teilnehmer,
        5 Startnummern, 6 Bezahlt, 7 Zeitplan,
        8 Ergebnisse, 9 Disqualifikation, 10 Speichern,
        11 Rangliste, 12 Stechen bzw. Gleichstand, 13 Ergebnisliste als PDF,
        14 Abrechnung, 15 Checkliste, 16 Richter am Tablet,
        17 Demo-Termin löschen
    end note
    Schritt --> Fehler : DemoFehler
    Fehler --> Aufraeumen
    Schritt --> Aufraeumen : „Beenden“ (nach Rückfrage „Ja“) / „Fertig“ / Erklärfenster schließen
    Aufraeumen : vorherigen Termin wiederherstellen,<br/>Temp-Ordner löschen
    Aufraeumen --> [*]
```
