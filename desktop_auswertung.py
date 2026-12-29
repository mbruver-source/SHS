"""
Ansicht „Ausdrucke“ der Desktop-Oberfläche (PDF-Ausdrucke, CSV; aus app.py ausgelagert, offene
Punkte O4, 19.10.2026). Die „Rangliste“ steht in desktop_rangliste.py, „Richter & Behältnisse“ in
desktop_bedarf.py.

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

import pdf_export
from db import (
    alle_leistungsklassen,
    termine_ordner,
)
from db_import import exportiere_teilnehmer_csv
from desktop_dialoge import BehaeltnisEtikettenDialog, BewertungsbogenAuswahlDialog
from desktop_gemeinsam import (
    _Ablageort,
    _ausfuehren,
    _datei_exportieren,
    _ohne_nachfrage_lesen,
    _ohne_nachfrage_speichern,
    _ablageort_ordner_oeffnen,
    _anmeldeformular_pdf_speichern,
    _export_dateiname,
    _pdf_exportieren,
    _zeitplan_pdf_exportieren,
)
from desktop_rangliste import ergebnisliste_klaeren, trotz_fehlender_ergebnisse
from desktop_bausteine import AnsichtsKopf, FussLeiste, HinweisZeile, Karte, RollBereich, SpaltenReihe
from desktop_ungespeichert import ERSTELLEN, ergebnisse_klaeren, ergebnisse_speichern, ungespeichert_text
from desktop_gemeinsam import _klartext_tooltip


# Desktop-Prüfung 14.10.2026 (Teil 5 Nr. 1 / Teil 6, Marcos Entscheidung): Hinweis nach dem
# CSV-Export, weil Excel beim Speichern Ziffernfolgen verändert.
_EXCEL_CSV_HINWEIS = (
    "Excel kürzt beim Speichern lange Nummern (Chip-Nr.) und entfernt führende Nullen (PLZ, "
    "Telefon). Zum Bearbeiten die Datei in Excel über Daten → Aus Text/CSV laden und diese "
    "Spalten dabei als Text festlegen."
)


# Ansicht „Ausdrucke“: Karten nach dem Zeitpunkt, je Ausdruck Attribut des Knopfs, Name, Methode, Kurztext und Tooltip.
# Rückmeldung Marco 13.10.2026: statt eines langen, unübersichtlichen Erklärtextes steht an jedem
# Ausdruck eine kurze Zeile; Einzelheiten zeigt der Tooltip an Knopf, Name und
# Kurztext (ausführlich: Handbuch, Abschnitt "Ausdrucke/Export"). Reihenfolge = Reihenfolge der Zeilen.
# Nutzerwunsch 28.09.2026: ausfüllbares Anmeldeformular statt der Word-Vorlage; 21.09.: eigene
# Chipnummernliste zum Abgleich am Prüfungstag; Wunsch 10.11.2026: Etiketten für Behältnisse sowie
# Abrechnung und Checkliste auch hier (UI-Abgleich).
_AUSDRUCKE = (
    ('Vor der Prüfung', (
        ('anmeldeformular_btn', 'Anmeldeformular', '_anmeldeformular_exportieren',
         'zum Ausfüllen am Rechner, für die Teilnehmer',
         'Ausfüllbares Formular zum Verschicken; Kopf und Prüfungen kommen aus den „Termindaten“. Dort über „Veranstaltungsdaten bearbeiten…“ zuerst die angebotenen Prüfungen anhaken. Ausgefüllt zurückgeschickte Formulare unter „Meldungen einlesen“ einlesen.'),
        ('zeitplan_btn', 'Zeitplan', '_zeitplan_exportieren',
         'eine Seite je Richter',
         'Ablauf aus dem „Zeitplan“: Prüfungsblöcke mit Start- und Endzeit je Teilnehmer sowie die Pausen, farbig nach Art/Leistungsklasse.'),
        ('pruefungsleitung_btn', 'Übersicht für Prüfungsleitung', '_pruefungsleitung_exportieren',
         'Stammdaten, Gebühren mit Summen, Impfpass',
         'Darunter, was bezahlt und was noch offen ist; bezahlte Absagen zählen mit, nicht bezahlte nicht. „bezahlt?“ kommt aus dem Bezahlt-Status, „Impfpass gültig bis“ aus der Tollwutimpfung im Teilnehmer-Dialog – rot, wenn das Datum fehlt oder am Prüfungstag abgelaufen ist. Die Gebühren ED/DK stehen in den „Termindaten“.'),
        ('richterbedarf_btn', 'Richter-Bedarf', '_leistungsrichter_exportieren',
         'nötige Richter und Behältnisse',
         'Berechnet aus den Starts: Eine Einzeldisziplin (ED) ist eine Suche, ein Dreikampf (DK) sind drei, höchstens 36 einzelne Suchen je Richter. Darunter die vorgeschlagene Anzahl Behältnisse je Klasse.'),
        ('checkliste_btn', 'Checkliste', '_checkliste_exportieren',
         'mit dem aktuellen Stand der Haken',
         'Alle Kategorien und Punkte aus der „Checkliste“ (auch eigene), erledigte mit „[x]“, offene mit „[ ]“ – zum Mitnehmen auf Papier.'),
    )),
    ('Für den Prüfungstag', (
        ('bewertungsboegen_btn', 'Bewertungsbögen – alle Teilnehmer', '_bewertungsboegen_exportieren',
         'vorher wählst du die Prüfungen aus',
         'Alle Bögen in einer PDF-Datei; einen einzelnen Bogen druckst du in der Ansicht „Teilnehmer“. Bereits eingetragene Ergebnisse sind vorausgefüllt, offene Felder bleiben zum Ausfüllen vor Ort leer. Die Auswahl hilft beim doppelseitigen Druck, damit kein anderes Team auf der Rückseite landet.'),
        ('chipliste_btn', 'Chipnummernliste', '_chipliste_exportieren',
         'mit Name, Hund und Kästchen zum Abhaken vor Ort',
         'Start-Nr., Name, Hund, Chip-Nr. und ein leeres Kästchen „Geprüft“, sortiert nach Startnummer, z. B. für eine Chip-Scanner-Station.'),
        ('behaeltnis_etiketten_btn', 'Etiketten Behältnisse', '_behaeltnis_etiketten_exportieren',
         'zum Beschriften, ein Etikett je Hund',
         'Startnummer, Name, Hund, Prüfung und der Gegenstand der Behältnisstrecke. Die Größe der Klebefelder stellst du ein; wahlweise für einen Etikettenbogen (ohne Linien) oder normales Papier (mit Schnittlinien zum Ausschneiden).'),
        ('leere_ergebnisliste_btn', 'Ergebnisliste zum Ausfüllen (leer)', '_leere_ergebnisliste_exportieren',
         'um Ergebnisse erst auf Papier festzuhalten',
         'Start-Nr., Name und Verein sind vorausgefüllt, Platz, Punkte und Wertnote bleiben leer – zum späteren Übertragen unter „Ergebnisse eintragen“.'),
    )),
    ('Nach der Prüfung', (
        ('ergebnisliste_btn', 'Ergebnisliste', '_ergebnisliste_exportieren',
         'Rangliste mit Wertnoten je Leistungsklasse',
         'Platz, Start-Nr., Name, Hund, Gesamtpunkte und Wertnote. Teilnehmer, die nicht bestanden haben, stehen ohne Platz in der Liste. Fehlen noch Ergebnisse, steht oben „Zwischenstand“.'),
        ('etiketten_btn', 'Etiketten', '_etiketten_exportieren',
         'Ergebnisse zum Aufkleben in der Leistungsurkunde',
         'Zwei Zeilen je Teilnehmer, für Klebe-/Etikettenpapier. Teilnehmer ohne vollständiges Ergebnis bekommen ebenfalls ein Etikett mit leeren Punktfeldern. Das Feld „SH-R“ bleibt zum Abstempeln bzw. Unterschreiben frei.'),
        ('statistik_btn', 'Statistik', '_statistik_exportieren',
         'Prädikate je Prüfung, auch für Jugendliche',
         'Jugendliche: vollständig bewertete Teilnehmer unter 18 Jahren am Prüfungstag, nach dem Geburtsdatum im Teilnehmer-Dialog. Vereins-Nr., Prüfungsnummer, Richter und Prüfungsleiter im Kopf kommen aus den „Termindaten“.'),
        ('abrechnung_btn', 'Abrechnung Leistungsrichter', '_abrechnung_exportieren',
         'Kilometer, Fahrtkosten, Pauschale, Summe',
         'Dieselbe Übersicht wie unter „Richter abrechnen“; dort trägst du die Kilometer ein und erzeugst auch die Quittungen und die CSV-Datei.'),
        ('teilnehmerliste_btn', 'Teilnehmerliste (CSV)', '_teilnehmerliste_exportieren',
         'für Excel, lässt sich wieder einlesen',
         'Eine CSV-Datei mit Stammdaten, Startnummer, Bezahlt und „Keine Teilnahme“. Sie öffnet sich per Doppelklick in Excel und lässt sich unter „Meldungen einlesen“ wieder einlesen.'),
    )),
)


#: Ausdrucke, in denen Ergebnisse stehen: Vor ihnen fragt _erstellen nach noch nicht gespeicherten. Die Ergebnisliste
#: fragt selbst, zusammen mit den fehlenden Ergebnissen (ergebnisliste_klaeren).
_MIT_ERGEBNISSEN = {"etiketten_btn", "statistik_btn", "bewertungsboegen_btn"}


class ExportTab(QWidget):
    """Ansicht „Ausdrucke“: PDFs wie Ergebnislisten, Statistik und
    Bewertungsbögen (siehe pdf_export.py) sowie die Teilnehmerliste als CSV. Liest bei jedem Klick direkt den aktuellen Datenbankstand, hält also nichts vor."""

    eigener_titel = True

    def __init__(self, conn, termin_pfad: str | None = None, ablageort: _Ablageort | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        # Ablageort für Exporte: im Hauptfenster das gemeinsame Objekt aller Ansichten
        # (Standard "Ausdrucke/<Termin>", siehe HauptFenster); wählt der Nutzer beim
        # Speichern einen anderen Ordner, gilt dieser für die nächsten Exporte in allen
        # Ansichten. Der Rückfall auf den Ordner der Termin-Datei greift nur ohne Hauptfenster.
        self._ablageort = ablageort if ablageort is not None else _Ablageort(
            os.path.dirname(termin_pfad) if termin_pfad else str(termine_ordner())
        )

        self.fuss = FussLeiste("Alle Ausdrucke sind PDF-Dateien, nur die Teilnehmerliste ist eine CSV-Datei.")
        self.status_label = self.fuss.status_label  # reiner Text (S-1): enthält Pfade/Namen
        self.karten = SpaltenReihe(*self._karten_aufbauen(), zeichen=34)
        self._ergebnis_tab = None  # siehe ergebnisse_verbinden
        self.speichern_btn = QPushButton("Jetzt speichern")
        self.speichern_btn.clicked.connect(self._ergebnisse_speichern)
        self.hinweis_ungespeichert = HinweisZeile("fehlt", knopf=self.speichern_btn)

        # Marco 10.11.2026 (UI-Abgleich): jede Datei fragt sonst nach dem Speicherort.
        self.ohne_nachfrage_check = QCheckBox("Dateien ohne Nachfrage im Ablageort speichern")
        self.ohne_nachfrage_check.setToolTip(
            "Gilt für alle Ansichten mit PDF-Export. Der Dateiname kommt aus dem Vorschlag; eine "
            "vorhandene Datei wird nie überschrieben, sondern bekommt „ (2)“ im Namen.")
        self.ohne_nachfrage_check.setChecked(_ohne_nachfrage_lesen())
        self.ohne_nachfrage_check.toggled.connect(_ohne_nachfrage_speichern)

        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.clicked.connect(self._ablageort_oeffnen)
        self.kopf = AnsichtsKopf("Ausdrucke", neben=(self.ablageort_btn,))
        self.ohne_nachfrage_check.toggled.connect(self.aktualisieren)
        self.status_label.geaendert.connect(self.aktualisieren)  # beim Speichern evtl. ein anderer Ordner gewählt

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.kopf)
        layout.addWidget(self.hinweis_ungespeichert)
        layout.addWidget(self.ohne_nachfrage_check, 0, Qt.AlignLeft)
        layout.addWidget(RollBereich(self.karten), 1)
        layout.addWidget(self.fuss)
        self.aktualisieren()

    def _karten_aufbauen(self) -> list[Karte]:
        """Je Zeitpunkt eine Karte, je Ausdruck eine Zeile mit „Erstellen“ nach _AUSDRUCKE."""
        karten = []
        for titel, ausdrucke in _AUSDRUCKE:
            karte = Karte(titel)
            for attribut, name, methode, kurztext, tooltip in ausdrucke:
                knopf = QPushButton("Erstellen")
                knopf.setAccessibleName(f"{name} erstellen")
                knopf.setToolTip(tooltip)
                knopf.clicked.connect(lambda _an=False, a=attribut, m=methode: self._erstellen(a, m))
                setattr(self, attribut, knopf)
                karte.zeile(name, kurztext, knopf).setToolTip(tooltip)
            karte.inhalt.addStretch(1)
            karten.append(karte)
        return karten

    def _erstellen(self, attribut: str, methode: str) -> None:
        """Erst speichern lassen, dann drucken: So prüft die Methode selbst schon mit den neuen Ergebnissen."""
        if attribut in _MIT_ERGEBNISSEN:
            weiter = ergebnisse_klaeren(self, ERSTELLEN)
            self.aktualisieren()
            if not weiter:
                return
        getattr(self, methode)()

    def ergebnisse_verbinden(self, ergebnis_tab) -> None:
        """Verbindet mit „Ergebnisse eintragen“ desselben Termins, für den Hinweis auf dort noch Ungespeichertes."""
        self._ergebnis_tab = ergebnis_tab
        self.aktualisieren()

    def _ergebnisse_speichern(self) -> None:
        ergebnisse_speichern(self._ergebnis_tab)
        self.aktualisieren()

    def aktualisieren(self, *_signalwert) -> None:
        """Nennt den Ordner und Ungespeichertes; die Ausdrucke lesen bei jedem Klick frisch aus der Datenbank."""
        self.hinweis_ungespeichert.setzen(ungespeichert_text(self._ergebnis_tab, "in Ausdrucken mit Ergebnissen"))
        pfad = os.path.normpath(self._ablageort.pfad)
        ordner = " / ".join(teil if len(teil) <= 60 else teil[:59] + "…" for teil in Path(pfad).parts[-2:])
        self.kopf.unterzeile_setzen(
            f"Gespeichert wird im Ordner „{ordner}“" if self.ohne_nachfrage_check.isChecked()
            else f"Vorgeschlagen wird der Ordner „{ordner}“")
        self.kopf.unterzeile_label.setToolTip(_klartext_tooltip(pfad))

    def _export_dateiname(self, praefix: str) -> str:
        return _export_dateiname(self.conn, praefix)

    def _ablageort_oeffnen(self) -> None:
        _ablageort_ordner_oeffnen(self, self._ablageort)

    def _pdf_export_ausfuehren(self, titel: str, dateiname_praefix: str, export_fn, status_text) -> None:
        """PDF-Export dieser Ansicht mit dem Dateinamen-Präfix des Termins - der Ablauf selbst
        steht in desktop_gemeinsam._pdf_exportieren (gemeinsam für alle Ansichten)."""
        _pdf_exportieren(self, self._ablageort, self.status_label, titel,
                         self._export_dateiname(dateiname_praefix), export_fn, status_text)

    def _teilnehmerliste_exportieren(self) -> None:
        """Nutzerwunsch 02.10.2026 (UX-Test, N1): alle Teilnehmer als Excel-freundliche CSV -
        über den gemeinsamen Exportablauf (H3, 15.10.2026)."""
        vorschlag = os.path.splitext(self._export_dateiname("Teilnehmerliste"))[0] + ".csv"
        _datei_exportieren(
            self, self._ablageort, self.status_label, "Teilnehmerliste speichern", vorschlag,
            lambda pfad: exportiere_teilnehmer_csv(self.conn, pfad),
            lambda anzahl: f"Teilnehmerliste ({anzahl} Teilnehmer) gespeichert",
            dateifilter="CSV-Datei (*.csv)", datei_art="CSV", datei_oeffnen_text="In Excel öffnen",
            hinweis=_EXCEL_CSV_HINWEIS, meldung_titel="Teilnehmerliste gespeichert",
        )

    def _anmeldeformular_exportieren(self) -> None:
        _anmeldeformular_pdf_speichern(self, self.conn, self._ablageort, self.status_label)

    def _abrechnung_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Abrechnung speichern", "Abrechnung_Leistungsrichter",
            lambda pfad: pdf_export.erstelle_abrechnung_pdf(self.conn, pfad),
            "Abrechnung gespeichert",
        )

    def _checkliste_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Checkliste speichern", "Checkliste",
            lambda pfad: pdf_export.erstelle_checkliste_pdf(self.conn, pfad),
            "Checkliste gespeichert",
        )

    def _ergebnisliste_exportieren(self) -> None:
        weiter = ergebnisliste_klaeren(self, self.conn)
        self.aktualisieren()  # vielleicht gerade gespeichert
        if not weiter:
            return
        self._pdf_export_ausfuehren(
            "Ergebnisliste speichern", "Ergebnisliste",
            lambda pfad: pdf_export.erstelle_ergebnisliste_pdf(self.conn, pfad),
            "Ergebnisliste gespeichert",
        )

    def _etiketten_trotz_fehlender_ergebnisse(self) -> bool:
        """Vorher entstanden ohne Hinweis leere Etiketten. True = Etiketten erstellen."""
        return trotz_fehlender_ergebnisse(self, self.conn, lambda anzahl: "„Etiketten“ wäre damit unvollständig: " + (
            "Für diesen Start entsteht ein leeres Etikett." if anzahl == 1
            else "Für diese Starts entstehen leere Etiketten."))

    def _etiketten_exportieren(self) -> None:
        if not self._etiketten_trotz_fehlender_ergebnisse():
            return
        self._pdf_export_ausfuehren(
            "Etiketten speichern", "Etiketten",
            lambda pfad: pdf_export.erstelle_ergebnisliste_etiketten_pdf(self.conn, pfad),
            "Etiketten gespeichert",
        )

    def _behaeltnis_etiketten_exportieren(self) -> None:
        dialog = BehaeltnisEtikettenDialog(self)
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        self._pdf_export_ausfuehren(
            "Etiketten Behältnisse speichern", "Etiketten_Behaeltnisse",
            lambda pfad: pdf_export.erstelle_behaeltnis_etiketten_pdf(
                self.conn, pfad, breite_mm=dialog.breite.value(), hoehe_mm=dialog.hoehe.value(),
                rand_links_mm=dialog.rand_links.value(), rand_oben_mm=dialog.rand_oben.value(),
                schnittlinien=dialog.papier.isChecked()),
            lambda anzahl: f"{anzahl} Etiketten für Behältnisse gespeichert",
        )

    def _leere_ergebnisliste_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Ergebnisliste zum Ausfüllen speichern", "Ergebnisliste_leer",
            lambda pfad: pdf_export.erstelle_leere_ergebnisliste_pdf(self.conn, pfad),
            "Ergebnisliste zum Ausfüllen gespeichert",
        )

    def _statistik_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Statistik speichern", "Statistik",
            lambda pfad: pdf_export.erstelle_statistik_pdf(self.conn, pfad),
            "Statistik gespeichert",
        )

    def _pruefungsleitung_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Übersicht für Prüfungsleitung speichern", "Uebersicht_Pruefungsleitung",
            lambda pfad: pdf_export.erstelle_pruefungsleitung_uebersicht_pdf(self.conn, pfad),
            "Übersicht für Prüfungsleitung gespeichert",
        )

    def _chipliste_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Chipnummernliste speichern", "Chipnummernliste",
            lambda pfad: pdf_export.erstelle_chipnummernliste_pdf(self.conn, pfad),
            "Chipnummernliste gespeichert",
        )

    def _leistungsrichter_exportieren(self) -> None:
        self._pdf_export_ausfuehren(
            "Richter-Bedarf speichern", "Richter_Bedarf",
            lambda pfad: pdf_export.erstelle_leistungsrichter_bedarf_pdf(self.conn, pfad),
            "Richter-Bedarf gespeichert",
        )

    def _zeitplan_exportieren(self) -> None:
        _zeitplan_pdf_exportieren(self, self.conn, self._ablageort, self.status_label)

    def _bewertungsboegen_exportieren(self) -> None:
        # Nutzerwunsch (21.09.): Auswahl, welche LK/Disziplin gedruckt werden sollen (siehe
        # BewertungsbogenAuswahlDialog in desktop_dialoge_planung.py) - Standard bleibt "alle" (Dialog startet mit
        # allen Einträgen angehakt), Abbrechen bricht den kompletten Export ab.
        auswahl_dialog = BewertungsbogenAuswahlDialog(self, alle_leistungsklassen(self.conn))
        if _ausfuehren(auswahl_dialog) != QDialog.Accepted:
            return
        erlaubte_labels = auswahl_dialog.ausgewaehlte_labels()
        je_disziplin = auswahl_dialog.je_disziplin.isChecked()

        self._pdf_export_ausfuehren(
            "Bewertungsbögen speichern", "Bewertungsboegen",
            lambda pfad: pdf_export.erstelle_alle_bewertungsboegen_pdf(
                self.conn, pfad, erlaubte_labels=erlaubte_labels, je_disziplin=je_disziplin),
            lambda anzahl: f"{anzahl} Bewertungsbögen gespeichert",
        )
