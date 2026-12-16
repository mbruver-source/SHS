"""
Reiter „Zeitplan“ der Desktop-Oberfläche (aus app.py ausgelagert, offene Punkte O5,
19.10.2026): Richter-Spuren mit frei sortierbaren Prüfungsblöcken und Pausen, automatische
Verteilung, Überschneidungsprüfung und PDF-Ausgabe. Die Planungslogik selbst steht in db.py
(Abschnitt Zeitplan).

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import datetime
import html
import sqlite3

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from db import (
    _zeitplan_startzeit,
    lies_pruefungsdatum,
    add_zeitplan_pause,
    feste_pausenzeit,
    add_zeitplan_pause_bei_allen,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    aktualisiere_zeitplan_eintrag,
    automatische_zeitplan_verteilung,
    berechne_zeitplan,
    berechne_zeitplan_bloecke,
    dk_mindestabstand,
    get_veranstaltung,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    loesche_zeitplan_eintrag,
    loesche_zeitplan_richter,
    termine_ordner,
    umbenennen_zeitplan_richter,
    verschiebe_zeitplan_eintrag,
    verschiebe_zeitplan_richter,
    zeitplan_eintrag,
    zeitplan_gruppen_status,
    zeitplan_richter_aus_veranstaltung_anlegen,
    zeitplan_ueberschneidungen,
    zeitplan_bezeichnung,
)
from desktop_darstellung import _farbe
from shs_core import FREITAG_FRUEHESTER_BEGINN, freitag_beginn_zu_frueh
from desktop_dialoge import PauseDialog, PruefungsblockDialog, VerteilenDialog
from desktop_gemeinsam import zugaengliche_namen_setzen
from desktop_gemeinsam import (
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _aktualisiere_veranstaltung_feld,
    text_ohne_kuerzel,
    _ausfuehren,
    _db_fehler_anzeigen,
    _ja_nein,
    _klartext_tooltip,
    _zeitplan_pdf_exportieren,
    kurzer_hinweis,
    symbol,
    symbol_html,
    symbol_setzen,
)

#: Bezeichnung der Pause aus „Automatisch verteilen…“ - daran erkennt ein erneutes Verteilen
#: die bisherige Mittagspause wieder (UX-Test 2026-11, T1). Eine von Hand ebenso benannte
#: Pause gilt dabei bewusst auch als Mittagspause (Abschluss-QS B11).
MITTAGSPAUSE = "Mittagspause"


def _pause_bei_allen_hinweis(eingefuegt: list[tuple[str, str | None]], wunsch: str) -> tuple[int, str]:
    """Gemeinsame Meldung für „Pause bei allen Richtern“ und die Mittagspause aus
    „Automatisch verteilen…“ (Abschluss-QS B11, K2): (Zahl der Richter mit Pause, Hinweis).
    Der Hinweis ist leer, wenn die Pause überall zur Wunschzeit beginnt."""
    anzahl = sum(1 for _name, zeit in eingefuegt if zeit)
    if eingefuegt and anzahl == 0:
        # Verifikation A4, Befund 4: der häufigste Fall bei kleinen Prüfungen.
        return 0, f"Keine Pause eingefügt – bei keinem Richter steht ab {wunsch} Uhr noch eine Prüfung im Plan."
    if any(zeit != wunsch for _name, zeit in eingefuegt):
        # UX-Nachtest 03.10.2026, N3: "um 12:00 eingefügt" stimmte nicht, wenn ein Block noch
        # läuft - tatsächliche Zeiten nennen. UX-Test 03.11.2026, X1: Wer vorher fertig ist,
        # bekommt keine Pause - das steht ebenfalls da.
        zeilen = [
            f"{name or 'Richter'}: {zeit} Uhr" if zeit else
            f"{name or 'Richter'}: keine Pause – keine Prüfung mehr ab {wunsch} Uhr"
            for name, zeit in eingefuegt
        ]
        return anzahl, ("Die Pause beginnt nicht überall um " + wunsch + ":\n\n" + "\n".join(zeilen)
                        + "\n\nEin laufender Prüfungsblock wird nicht geteilt.")
    return anzahl, ""


def _anzahl_pruefungen(gruppen: list[dict]) -> int:
    """Zahl der Prüfungen in Zeitplan-Gruppen - der Dreikampf zählt als eine, obwohl er je
    Disziplin eine Gruppe hat (Nachtest 2, N10)."""
    return len({(g["art"], g["stufe"], g["disziplin"] if g["art"] == "ED" else None) for g in gruppen})


#: Verifikation 16.12.2026: Seit F3 zählen auch Hundeführer mit zwei Hunden als Überschneidung.
_BZW_HUNDEFUEHRER = " bzw. Hundeführer"


def _mit_hundefuehrer(konflikte: list[dict]) -> bool:
    return any(k.get("hundefuehrer") for k in konflikte)


#: Höchstbreite einer Richter-Spalte im Zeitplan (Pixel): breit genug, dass Blockköpfe wie
#: „DK LK 1 – Behältnisstrecke (2 Teilnehmer, 09:00–09:20)“ in einer Zeile stehen.
_RICHTER_SPALTE_MAX = 460


class _BlockListe(QListWidget):
    """Liste einer Richter-Spalte, in der sich Prüfungsblöcke und Pausen mit der Maus an eine
    andere Stelle ziehen lassen (Marco 10.11.2026, UI-Abgleich: bisher nur „Hoch“/„Runter“).
    Qt verschiebt dabei nichts selbst - die Liste meldet nur (gezogener Eintrag, Ziel-Eintrag),
    der Reiter ordnet in der Datenbank um und baut die Spalte neu auf."""

    eintrag_verschoben = Signal(int, int)  # gezogener Eintrag, Eintrag an der Zielstelle

    def __init__(self) -> None:
        super().__init__()
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.InternalMove)

    def dropEvent(self, event) -> None:  # type: ignore[override]
        quelle = self.currentItem()
        ziel = self.itemAt(event.position().toPoint()) if event.source() is self else None
        event.ignore()  # die Reihenfolge ändert allein die Datenbank
        if quelle is None or ziel is None:
            return
        quell_id, ziel_id = quelle.data(Qt.UserRole), ziel.data(Qt.UserRole)
        if quell_id is not None and ziel_id is not None and quell_id != ziel_id:
            self.eintrag_verschoben.emit(int(quell_id), int(ziel_id))


class ZeitplanTab(QWidget):
    """Zeitplan-Planung: beliebig viele Richter-Spuren, jede mit einer frei
    sortierbaren Abfolge aus Prüfungsblöcken und Pausen (siehe db.py, Abschnitt
    "Zeitplan"). "Automatisch verteilen…" erzeugt über db.automatische_zeitplan_verteilung
    einen ausgewogenen Erstvorschlag über alle Richter, der danach beliebig von Hand
    angepasst werden kann: Reihenfolge ändern, Dauer je Block überschreiben, Pausen an
    beliebiger Stelle einfügen, Blöcke zwischen Richtern verschieben (löschen bei dem
    einen, neu anlegen beim anderen). Start-/Endzeiten werden nicht gespeichert, sondern
    bei jedem Aufbau dieses Tabs aus der Zeitplan-Startzeit und den aktuell erfassten
    Teilnehmern neu berechnet (siehe db.berechne_zeitplan) - ein nachträglich geänderter
    Teilnehmerstand wirkt sich dadurch automatisch aus, ohne dass der Zeitplan von Hand
    nachgezogen werden müsste. Die Spalten zeigen dabei jeden einzelnen Teilnehmer mit
    seiner berechneten Zeit (nicht nur den zusammengefassten Prüfungsblock) - Verschieben/
    Bearbeiten/Entfernen wirkt trotzdem auf den gesamten zugrundeliegenden Block, da die
    Zuteilung einzelner Teilnehmer zu einem Block automatisch aus den aktuellen
    Anmeldedaten folgt und nicht einzeln von Hand festgelegt wird."""

    def __init__(self, conn, ablageort: _Ablageort | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._letzte_mittagspause: tuple[str, int] | None = None  # T1, siehe _mittagspause_vorschlag
        self._letzte_mittagspause_fest = False  # „genau“ beim letzten Verteilen
        self._letzte_mittagspause_fehlt = False  # B11: letzte Pause nirgends eingefügt
        # Wird ein `ablageort` übergeben (siehe HauptFenster), ist es dasselbe Objekt wie
        # im Tab "Ausdrucke/Export" - ein dort gewählter Ordner gilt dann auch hier als Standard-
        # Speicherort für "Zeitplan (PDF)…", und umgekehrt.
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))
        # ID des zuletzt verschobenen/bearbeiteten Eintrags - nach jedem Neuaufbau der
        # Spalten (aktualisieren()) wird die dazugehörige Zeile wieder markiert, damit
        # "Hoch"/"Runter" mehrfach hintereinander geklickt werden kann, ohne den Eintrag
        # jedes Mal erneut in der Liste auswählen zu müssen.
        self._markierter_eintrag_id: int | None = None
        self._richter_uebernahme_erfolgt = False  # siehe aktualisieren() (U8)
        # Großansicht (Marco 21.11.2026): ID des Richters, dessen Spalte allein und über die ganze
        # Breite gezeigt wird (siehe _gross_anzeigen); None zeigt alle Spalten.
        self._fokus_richter_id: int | None = None

        veranstaltung = get_veranstaltung(conn) or {}

        kopf_zeile, knopf_zeile = self._kopf_aufbauen(veranstaltung)
        hinweis, inhalt_zeile = self._inhalt_aufbauen()
        zugaengliche_namen_setzen(self, {
            "zeitplan_start": "Zeitplan-Start (Uhrzeit HH:MM)",
            "standard_dauer": "Standard-Prüfungsdauer in Minuten",
            "mindestabstand": "Mindestabstand zwischen zwei Starts desselben Teams in Minuten",
        })

        self.status_label = QLabel("")
        self.status_label.setTextFormat(Qt.PlainText)  # S-1: enthält Pfade/Namen
        self.status_label.setWordWrap(True)

        # Neue PO 8.2 (Marco 15.12.2026): Freitagsprüfung nicht vor 12:00 - nur Hinweis, keine
        # Sperre; sichtbar nur ab der neuen PO, siehe _freitag_hinweis_aktualisieren.
        self.freitag_hinweis = QLabel(
            "Freitagsprüfung: Beginn laut Prüfungsordnung frühestens "
            f"{FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr."
        )
        self.freitag_hinweis.setTextFormat(Qt.PlainText)
        self.freitag_hinweis.setWordWrap(True)
        self.freitag_hinweis.setHidden(True)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Zeitplan"))
        layout.addLayout(kopf_zeile)
        layout.addLayout(knopf_zeile)
        layout.addWidget(hinweis)
        layout.addWidget(self.freitag_hinweis)
        layout.addLayout(inhalt_zeile, stretch=1)
        layout.addWidget(self.status_label)

        self.aktualisieren()

    def _kopf_aufbauen(self, veranstaltung: dict) -> tuple[QHBoxLayout, QHBoxLayout]:
        """Kopfzeile (Startzeit, Dauer, Mindestabstand) und Knopfzeile."""
        self.zeitplan_start = QLineEdit(veranstaltung.get("zeitplan_start") or "09:00")
        self.zeitplan_start.setPlaceholderText("HH:MM")
        self.zeitplan_start.setMaximumWidth(70)
        start_speichern_btn = QPushButton("Startzeit speichern")
        start_speichern_btn.clicked.connect(self._start_speichern)
        # Desktop-Prüfung 14.10.2026 (Teil 4 Nr. 3): Enter speichert, und eine gültige Eingabe
        # wird beim Verlassen des Feldes übernommen - sonst setzte der nächste Neuaufbau sie
        # still zurück bzw. das PDF begann zur alten Zeit.
        self.zeitplan_start.returnPressed.connect(self._start_speichern)
        self.zeitplan_start.editingFinished.connect(lambda: self._start_uebernehmen(still=True))
        self._konflikt_hinweise: dict[tuple, str] = {}

        self.standard_dauer = QSpinBox()
        self.standard_dauer.setRange(1, 240)
        self.standard_dauer.setValue(10)
        self.standard_dauer.setSuffix(" Min.")

        # UX-Test 02.10.2026, U2: Mindestabstand zwischen zwei Starts desselben Teams
        # (DK-Disziplinen, ab der neuen PO auch zwei Einzeldisziplinen eines Hundes, Marco
        # 15.12.2026); gilt für "Automatisch verteilen…" und die Überschneidungs-Markierung,
        # je Termin gespeichert.
        self.mindestabstand = QSpinBox()
        self.mindestabstand.setRange(0, 240)
        self.mindestabstand.setSuffix(" Min.")
        self.mindestabstand.setToolTip(
            "Mindestabstand zwischen zwei Starts desselben Teams (z. B. Dreikampf: Pause für "
            "den Hund und Wegezeit zwischen den Disziplinen; ab der Prüfungsordnung 2027 auch "
            "zwischen zwei Einzeldisziplinen eines Hundes)."
        )
        self.mindestabstand.setValue(dk_mindestabstand(veranstaltung))
        # Erst nach Abschluss der Eingabe speichern, nicht bei jedem Tastendruck
        # (Desktop-Prüfung 14.10.2026, Teil 4 Nr. 7).
        self.mindestabstand.setKeyboardTracking(False)
        self.mindestabstand.valueChanged.connect(self._mindestabstand_speichern)

        richter_hinzufuegen_btn = QPushButton("Richter hinzufügen")
        richter_hinzufuegen_btn.clicked.connect(self._richter_hinzufuegen)

        self.verteilen_btn = verteilen_btn = QPushButton("Automatisch verteilen…")  # Attribut für die Demoprüfung
        verteilen_btn.clicked.connect(self._automatisch_verteilen)

        export_btn = QPushButton("Zeitplan (PDF)…")
        export_btn.clicked.connect(self._pdf_exportieren)
        # Marco 10.11.2026 (UI-Abgleich): wie bei den übrigen Reitern mit PDF-Export.
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.setToolTip("Zeigt den Ordner, in dem der Zeitplan gespeichert wird")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))

        # Marco 05.11.2026 (nach 1.0.56): Einstellungen und Knöpfe in zwei Zeilen - in einer Zeile
        # war die Kopfzeile bei Schrift „Sehr groß“ breiter als ein 1536-px-Bildschirm (1636 px),
        # das Fenster wurde breiter als der Bildschirm und rechts abgeschnitten.
        kopf_zeile = QHBoxLayout()
        kopf_zeile.addWidget(QLabel("Zeitplan-Start (HH:MM):"))
        kopf_zeile.addWidget(self.zeitplan_start)
        kopf_zeile.addWidget(start_speichern_btn)
        kopf_zeile.addSpacing(16)
        kopf_zeile.addWidget(QLabel("Standard-Prüfungsdauer:"))
        kopf_zeile.addWidget(self.standard_dauer)
        kopf_zeile.addSpacing(16)
        kopf_zeile.addWidget(QLabel("Mindestabstand Team:"))
        kopf_zeile.addWidget(self.mindestabstand)
        kopf_zeile.addStretch()
        knopf_zeile = QHBoxLayout()
        knopf_zeile.addWidget(richter_hinzufuegen_btn)
        knopf_zeile.addWidget(verteilen_btn)
        knopf_zeile.addStretch()
        knopf_zeile.addWidget(export_btn)
        knopf_zeile.addWidget(self.ablageort_btn)
        return kopf_zeile, knopf_zeile

    def _inhalt_aufbauen(self) -> tuple[QWidget, QHBoxLayout]:
        """Hinweis, Richter-Spalten (scrollbar) und die feste Seitenleiste „Offene Starts“."""
        # Kurz mit Hilfe-Symbol, der volle Text im Tooltip (Marco 01.11.2026).
        hinweis = kurzer_hinweis(
            "Je Richter eine Spalte – Blöcke und Pausen frei anordnen. „Automatisch "
            "verteilen…“ ersetzt den Plan aller Richter durch einen Vorschlag.",
            "Je Richter eine eigene Spalte mit frei sortierbarer Abfolge aus "
            "Prüfungsblöcken und Pausen. \"Automatisch verteilen…\" erstellt einen "
            "ausgewogenen Erstvorschlag über ALLE angelegten Richter (ersetzt "
            "dabei deren bisherigen Zeitplan) - die \"Standard-Prüfungsdauer\" ist dabei "
            "nur ein Vorschlagswert und lässt sich je Block einzeln überschreiben. "
            "Pausendauer und -platzierung sind ebenso frei wählbar wie die Reihenfolge "
            "insgesamt, unabhängig je Richter.",
        )

        self._spalten_layout = QHBoxLayout()
        spalten_container = QWidget()
        spalten_container.setLayout(self._spalten_layout)
        self._scroll = QScrollArea()
        self._scroll.setWidget(spalten_container)
        self._scroll.setWidgetResizable(True)

        # Feste Seitenleiste "Offene Starts" (Nutzerwunsch 21.09.: "ich tue mir etwas
        # schwer, ob ich von den benötigten Starts auch schon alles erwischt habe,
        # nachdem ich scrollen muss" - zeigt je Art/Leistungsklasse/Disziplin mit
        # Teilnehmern, ob dafür bereits ein Prüfungsblock angelegt wurde. Bewusst
        # AUSSERHALB von self._scroll platziert, damit sie beim horizontalen Scrollen durch
        # viele Richter-Spalten sichtbar bleibt statt mit-zu-scrollen.
        self._offene_starts_box = QGroupBox("Offene Starts")
        # UX-Test 03.11.2026, X15: breiter (vorher 230-280 px, lange Zeilen brachen dreifach um).
        # Nachtest 2 (N14): Breite nach der längsten möglichen Zeile, siehe
        # _seitenleiste_breite_anpassen - rechts neben den Richtern ist meist Platz frei.
        self._offene_starts_label = QLabel("")
        self._offene_starts_label.setWordWrap(True)
        self._offene_starts_label.setTextFormat(Qt.RichText)
        self._offene_starts_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        offene_starts_scroll = QScrollArea()
        offene_starts_scroll.setWidget(self._offene_starts_label)
        offene_starts_scroll.setWidgetResizable(True)
        offene_starts_layout = QVBoxLayout(self._offene_starts_box)
        offene_starts_layout.addWidget(offene_starts_scroll)

        inhalt_zeile = QHBoxLayout()
        inhalt_zeile.addWidget(self._scroll, stretch=1)
        inhalt_zeile.addWidget(self._offene_starts_box)
        return hinweis, inhalt_zeile

    # --- Aufbau --------------------------------------------------------------

    #: Längste eingeplante Zeile der Seitenleiste „Offene Starts“ (Nachtest 2, N14); offene
    #: Zeilen (fett, „– noch offen“) dürfen umbrechen.
    _LAENGSTE_OFFENE_ZEILE = "DK LK 3 – Behältnisstrecke (99 Teilnehmer)"
    #: Zuschlag zur Textbreite: Häkchen-Symbol, Ränder der Gruppe, Bildlaufleiste.
    SEITENLEISTE_ZUSCHLAG = 90
    #: Höchstens dieser Anteil der Bildschirmbreite für Mindest- bzw. Höchstbreite.
    SEITENLEISTE_MIN_ANTEIL = 0.2
    SEITENLEISTE_MAX_ANTEIL = 0.25

    def _seitenleiste_breite_anpassen(self) -> None:
        """Seitenleiste so breit, dass eingeplante Zeilen wie „DK LK 3 – Behältnisstrecke
        (99 Teilnehmer)“ in eine Zeile passen - in der aktuellen Schrift (aufgerufen von
        aktualisieren() und nach einem Wechsel von Schrift oder Stylesheet, siehe changeEvent).
        Häkchen-Symbol, Ränder der Gruppe und Bildlaufleiste kommen dazu. Auf kleinen
        Bildschirmen bleibt sie bei höchstens einem Fünftel (Minimum) bzw. einem Viertel (Maximum)
        der Breite, mindestens aber bei den bisherigen 280-360 px - sonst bräuchten drei
        Richter-Spalten bei Schrift „Sehr groß“ auf 1366 px einen Bildlauf (Verifikation B19)."""
        self._offene_starts_label.ensurePolished()
        text = self._offene_starts_label.fontMetrics().horizontalAdvance(self._LAENGSTE_OFFENE_ZEILE)
        breite = text + self.SEITENLEISTE_ZUSCHLAG
        bildschirm = self.screen() or QApplication.primaryScreen()
        frei = bildschirm.availableGeometry().width() if bildschirm is not None else 10 * breite
        self._offene_starts_box.setMinimumWidth(max(280, min(breite, int(frei * self.SEITENLEISTE_MIN_ANTEIL))))
        self._offene_starts_box.setMaximumWidth(max(360, min(breite + 60, int(frei * self.SEITENLEISTE_MAX_ANTEIL))))

    def changeEvent(self, event) -> None:  # type: ignore[override]
        # Nach dem Wechsel der Schriftgröße (neues Stylesheet) erst messen, wenn die Schrift
        # angekommen ist - aktualisieren() lief da noch mit der alten (Verifikation B19).
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            QTimer.singleShot(0, self, self._seitenleiste_breite_anpassen)
        super().changeEvent(event)

    def showEvent(self, event) -> None:  # type: ignore[override]
        """UX-Test 02.10.2026, U8: beim ERSTEN Anzeigen des Reiters (nicht schon beim
        Öffnen des Termins - das soll die Datei nicht verändern) die Richter aus den
        Veranstaltungsdaten als Spalten anlegen, solange der Zeitplan noch leer ist. Nur
        einmal je geöffnetem Termin, damit bewusst gelöschte Richter nicht wieder auftauchen."""
        super().showEvent(event)
        if not self._richter_uebernahme_erfolgt:
            self._richter_uebernahme_erfolgt = True
            try:
                angelegt = zeitplan_richter_aus_veranstaltung_anlegen(self.conn)
            except sqlite3.Error as exc:
                _db_fehler_anzeigen(
                    self, exc, "Die Richter aus den Veranstaltungsdaten konnten nicht in den "
                    "Zeitplan übernommen werden.",
                )
                return
            if angelegt:
                self.aktualisieren()

    def aktualisieren(self) -> None:
        """Baut die Richter-Spalten komplett neu aus dem aktuellen Datenbankstand auf -
        kein Zwischenspeicher, damit z.B. ein nachträglich geänderter Teilnehmerstand
        sofort in den neu berechneten Start-/Endzeiten sichtbar wird."""
        self._seitenleiste_breite_anpassen()
        veranstaltung = get_veranstaltung(self.conn) or {}
        if not self.zeitplan_start.hasFocus():
            self.zeitplan_start.setText(veranstaltung.get("zeitplan_start") or "09:00")
        self._freitag_hinweis_aktualisieren(veranstaltung)

        while self._spalten_layout.count():
            item = self._spalten_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        richter_liste = list_zeitplan_richter(self.conn)
        namen_je_richter = {r["id"]: r["name"] for r in richter_liste}
        konflikte = zeitplan_ueberschneidungen(self.conn) if richter_liste else []
        # (Block, Team) -> Erklärung für die rote Markierung der betroffenen Zeilen.
        self._konflikt_hinweise: dict[tuple, str] = {}
        abstand = dk_mindestabstand(veranstaltung)
        for k in konflikte:
            for eigene, andere in ((k["erste"], k["zweite"]), (k["zweite"], k["erste"])):
                art = "gleichzeitig" if k["gleichzeitig"] else f"weniger als {abstand} Min. Abstand"
                richter_text = f"{namen_je_richter.get(andere['richter_id'], '?')} ({andere['disziplin']})"
                # Ab der neuen PO können die beiden Zeilen verschiedene Teilnehmer-Einträge desselben
                # Hundes sein (zwei Einzeldisziplinen): jede Zeile unter ihrem eigenen Eintrag ablegen.
                if k.get("hundefuehrer"):
                    # Funktionstest 12/2026, F3: derselbe Hundeführer mit einem anderen Hund.
                    hund = (andere["teilnehmer"].get("rufname_hund") or "").strip() or "einem anderen Hund"
                    text = (f"Überschneidung (Hundeführer gleichzeitig): steht um "
                            f"{andere['start'].strftime('%H:%M')} mit {hund} bei {richter_text}.")
                else:
                    text = (f"Überschneidung ({art}): steht um {andere['start'].strftime('%H:%M')} auch bei "
                            f"{richter_text}.")
                self._konflikt_hinweise[(eigene["eintrag_id"], eigene["teilnehmer"]["id"])] = text
        if not richter_liste:
            hinweis = QLabel("Noch keine Richter angelegt - über „Richter hinzufügen“ starten.")
            hinweis.setWordWrap(True)
            self._spalten_layout.addWidget(hinweis)
        else:
            zeilen_je_richter_id = {plan["richter_id"]: plan["zeilen"] for plan in berechne_zeitplan(self.conn)}
            # Großansicht (Marco 21.11.2026): nur die gewählte Spalte, über die ganze Breite. Gibt es
            # den Richter nicht mehr (gelöscht), zurück zu allen Spalten.
            if self._fokus_richter_id not in {r["id"] for r in richter_liste}:
                self._fokus_richter_id = None
            if self._fokus_richter_id is not None:
                richter_liste = [r for r in richter_liste if r["id"] == self._fokus_richter_id]
            # Persona Heinz (21.11.2026): Mit der breiteren Schrift der Oberfläche brachen die
            # Blockköpfe in 300 px breiten Spalten öfter um, obwohl daneben Platz frei war. Die
            # Spalten wachsen deshalb in den freien Platz (Streckfaktor 1, höchstens
            # _RICHTER_SPALTE_MAX); bei vielen Richtern bleibt es bei der Mindestbreite mit
            # seitlichem Rollen wie bisher.
            for richter in richter_liste:
                self._spalten_layout.addWidget(
                    self._richter_spalte(richter, zeilen_je_richter_id.get(richter["id"], [])), 1
                )
        self._spalten_layout.addStretch()
        self._offene_starts_aktualisieren(konflikte, namen_je_richter)

    def _freitag_hinweis_aktualisieren(self, veranstaltung: dict) -> None:
        """Neue PO 8.2: Hinweis zeigen, wenn die Prüfung an einem Freitag (ab der neuen PO) vor
        12:00 Uhr beginnt - gemessen an der gespeicherten Zeitplan-Startzeit."""
        zu_frueh = freitag_beginn_zu_frueh(
            lies_pruefungsdatum(veranstaltung.get("datum")), _zeitplan_startzeit(veranstaltung).time()
        )
        self.freitag_hinweis.setStyleSheet(f"color: {_farbe('warnung').name()};")
        self.freitag_hinweis.setHidden(not zu_frueh)

    def _freitag_verstoss_satz(self) -> str:
        """UX-Test 2026-12, A3: Satz für die Meldung nach „Automatisch verteilen…“, wenn der Plan
        an einem Freitag (neue PO) vor 12:00 Uhr beginnt, sonst leer."""
        veranstaltung = get_veranstaltung(self.conn) or {}
        beginn = _zeitplan_startzeit(veranstaltung).time()
        if not freitag_beginn_zu_frueh(lies_pruefungsdatum(veranstaltung.get("datum")), beginn):
            return ""
        return (f"Freitagsprüfung: Der Plan beginnt um {beginn.strftime('%H:%M')} Uhr, laut "
                f"Prüfungsordnung (PO 8.2) frühestens um {FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr. "
                "Bitte die Startzeit oben ändern und neu verteilen.")

    def _mindestabstand_speichern(self, wert: int) -> None:
        try:
            _aktualisiere_veranstaltung_feld(self.conn, dk_mindestabstand=str(wert))
        except sqlite3.Error as exc:
            # Feld auf den gespeicherten Wert zurücksetzen, damit Anzeige und Datei
            # übereinstimmen (Desktop-Prüfung 14.10.2026, Teil 4 Nr. 4).
            self.mindestabstand.blockSignals(True)
            self.mindestabstand.setValue(dk_mindestabstand(get_veranstaltung(self.conn)))
            self.mindestabstand.blockSignals(False)
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def _offene_starts_aktualisieren(self, konflikte: list | None = None, namen_je_richter: dict | None = None) -> None:
        """Baut den Text der Seitenleiste "Offene Starts" aus zeitplan_gruppen_status()
        neu auf: eine Zeile je Art/Leistungsklasse/Disziplin mit mindestens einem
        Teilnehmer, grün mit Haken wenn bereits ein Prüfungsblock dafür angelegt wurde,
        sonst rot/fett hervorgehoben mit "noch offen"."""
        status_liste = zeitplan_gruppen_status(self.conn)
        if not status_liste:
            self._offene_starts_label.setText("Noch keine Teilnehmer erfasst.")
            return
        zeilen = []
        ok = _farbe("ok").name()
        fehler = _farbe("fehler").name()
        # Symbole als Bild statt „✓“/„✗“ (Marco 01.11.2026); fehlt das Bild, ein Textzeichen.
        haken = symbol_html("check", ok) or "✓ "
        kreuz = symbol_html("x", fehler) or "✗ "
        # UX-Test 02.10.2026, U2: Überschneidungen oben und auffällig - vorher war die
        # Seitenleiste auch bei doppelt eingeplanten Teams komplett grün.
        if konflikte:
            namen_je_richter = namen_je_richter or {}
            # Je Team zusammengefasst (statt je Paar): alle betroffenen Starts mit Richter.
            je_team: dict[int, tuple[dict, set]] = {}
            for k in konflikte:
                team, starts = je_team.setdefault(k["teilnehmer"]["id"], (k["teilnehmer"], set()))
                for zeile in (k["erste"], k["zweite"]):
                    name = namen_je_richter.get(zeile["richter_id"], "?")
                    if k.get("hundefuehrer") and zeile["teilnehmer"]["id"] != team["id"]:
                        # Funktionstest 12/2026, F3: der andere Hund desselben Hundeführers.
                        andere_nr = zeile["teilnehmer"]["startnummer"]
                        name += f" (Nr. {andere_nr if andere_nr is not None else '–'}, gleicher Hundeführer)"
                    starts.add((zeile["start"], name))
            zeilen.append(
                f'<span style="color:{fehler}; font-weight:bold;">{symbol_html("alert-triangle", fehler)}'
                f'Überschneidungen ({len(je_team)} Team(s){_BZW_HUNDEFUEHRER if _mit_hundefuehrer(konflikte) else ""})'
                '</span>'
            )
            for team, starts in je_team.values():
                nr = team["startnummer"] if team["startnummer"] is not None else "–"
                liste = ", ".join(f"{start.strftime('%H:%M')} {name}" for start, name in sorted(starts))
                # Sicherheitsprüfung 03.10.2026, S-1: Namen/Bezeichnungen maskieren (Rich Text).
                zeilen.append(
                    f'<span style="color:{fehler};">Nr. {nr} {html.escape(str(team["nachname"]))}: '
                    f'{html.escape(liste)}</span>'
                )
            zeilen.append("")
        for eintrag in status_liste:
            bezeichnung = zeitplan_bezeichnung(eintrag["art"], eintrag["stufe"], eintrag["disziplin"])
            if eintrag["eingeplant"]:
                zeilen.append(
                    f'<span style="color:{ok};">{haken}{html.escape(bezeichnung)} ({eintrag["anzahl"]} Teilnehmer)</span>'
                )
            else:
                zeilen.append(
                    f'<span style="color:{fehler}; font-weight:bold;">'
                    f'{kreuz}{html.escape(bezeichnung)} ({eintrag["anzahl"]} Teilnehmer) – noch offen</span>'
                )
        self._offene_starts_label.setText("<br>".join(zeilen))

    def _richter_spalte(self, richter: dict, zeilen: list) -> QGroupBox:
        richter_id = richter["id"]
        box = QGroupBox(text_ohne_kuerzel(richter["name"]))
        box.setMinimumWidth(300)
        if self._fokus_richter_id != richter_id:
            box.setMaximumWidth(_RICHTER_SPALTE_MAX)  # in der Großansicht ohne Höchstbreite

        kopf_zeile = self._richter_kopf(richter_id)
        liste = self._block_liste(richter_id, zeilen)
        # Für Bildschirmleser; Umsortieren geht auch ohne Maus über „Hoch“ und „Runter“.
        liste.setAccessibleName(f"Blöcke und Pausen von {richter['name']}")

        hoch_btn = QPushButton("Hoch")
        hoch_btn.clicked.connect(lambda: self._eintrag_verschieben(liste, -1))
        runter_btn = QPushButton("Runter")
        runter_btn.clicked.connect(lambda: self._eintrag_verschieben(liste, 1))
        bearbeiten_btn = QPushButton("Bearbeiten…")
        bearbeiten_btn.clicked.connect(lambda: self._eintrag_bearbeiten(liste))
        entfernen_btn = QPushButton("Entfernen")
        entfernen_btn.clicked.connect(lambda: self._eintrag_entfernen(liste))

        # UX-Test 02.10.2026, U9: Knöpfe in zwei statt fünf Zeilen - mehr Höhe für die Liste.
        eintrag_buttons_1 = QHBoxLayout()
        eintrag_buttons_1.addWidget(hoch_btn)
        eintrag_buttons_1.addWidget(runter_btn)
        eintrag_buttons_1.addWidget(bearbeiten_btn)
        eintrag_buttons_1.addWidget(entfernen_btn)
        eintrag_buttons_2 = QHBoxLayout()

        block_btn = QPushButton("Prüfungsblock hinzufügen…")
        block_btn.clicked.connect(lambda: self._pruefungsblock_hinzufuegen(richter_id))
        pause_btn = QPushButton("Pause hinzufügen…")
        pause_btn.clicked.connect(lambda: self._pause_hinzufuegen(richter_id, liste))
        loeschen_btn = QPushButton("Richter löschen")
        loeschen_btn.clicked.connect(lambda: self._richter_loeschen(richter_id, richter["name"]))

        layout = QVBoxLayout(box)
        layout.addLayout(kopf_zeile)
        layout.addWidget(liste, stretch=1)
        eintrag_buttons_2.addWidget(block_btn)
        eintrag_buttons_2.addWidget(pause_btn)
        layout.addLayout(eintrag_buttons_1)
        layout.addLayout(eintrag_buttons_2)
        layout.addWidget(loeschen_btn)
        return box

    def _richter_kopf(self, richter_id: int) -> QHBoxLayout:
        """Kopfzeile einer Richter-Spalte: verschieben und umbenennen."""
        links_btn = QPushButton()
        symbol_setzen(links_btn, "chevron-left")
        links_btn.setToolTip("Spalte nach links verschieben")
        links_btn.setAccessibleName("Spalte nach links verschieben")  # Knopf nur mit Symbol
        links_btn.clicked.connect(lambda: self._richter_verschieben(richter_id, -1))
        rechts_btn = QPushButton()
        symbol_setzen(rechts_btn, "chevron-right")
        rechts_btn.setToolTip("Spalte nach rechts verschieben")
        rechts_btn.setAccessibleName("Spalte nach rechts verschieben")  # Knopf nur mit Symbol
        rechts_btn.clicked.connect(lambda: self._richter_verschieben(richter_id, 1))
        umbenennen_btn = QPushButton("Umbenennen…")
        umbenennen_btn.clicked.connect(lambda: self._richter_umbenennen(richter_id))
        # Großansicht (Marco 21.11.2026): die Spalte allein über die ganze Breite zeigen, um sie
        # besser zu sehen und einzurichten - vor allem bei großer Schrift oder vielen Richtern.
        gross = self._fokus_richter_id == richter_id
        gross_btn = QPushButton("Alle Richter zeigen" if gross else "Groß anzeigen")
        gross_btn.setObjectName("grossAnzeigenButton")
        gross_btn.setProperty("richterId", richter_id)
        gross_btn.setToolTip("Zurück zur Ansicht mit allen Richter-Spalten." if gross
                             else "Nur diese Spalte über die ganze Breite zeigen.")
        gross_btn.clicked.connect(lambda: self._gross_anzeigen(None if gross else richter_id))
        # In der Großansicht ergibt das Verschieben der Spalte keinen Sinn. Nur ausblenden, nie
        # setVisible(True): die Knöpfe haben hier noch kein Elternfenster und erschienen sonst kurz
        # als eigenes Fenster (Verifikation 21.11.2026).
        if gross:
            links_btn.hide()
            rechts_btn.hide()

        kopf_zeile = QHBoxLayout()
        kopf_zeile.addWidget(links_btn)
        kopf_zeile.addWidget(rechts_btn)
        kopf_zeile.addWidget(umbenennen_btn)
        kopf_zeile.addStretch()
        kopf_zeile.addWidget(gross_btn)
        return kopf_zeile

    def _gross_anzeigen(self, richter_id: int | None) -> None:
        """Zeigt nur die Spalte `richter_id` über die ganze Breite (None: wieder alle Spalten).
        Der Tastaturfokus landet danach auf dem Umschaltknopf der betroffenen Spalte."""
        vorher = self._fokus_richter_id
        self._fokus_richter_id = richter_id
        # Den Fokus vorher vom alten Knopf nehmen: wird ein fokussierter Knopf gelöscht, reicht Qt
        # den Fokus an das nächste Feld weiter (z. B. „Zeitplan-Start“).
        self._scroll.setFocus()
        self.aktualisieren()
        ziel = richter_id if richter_id is not None else vorher
        # Rückwärts: die alten Knöpfe sind erst zum Löschen vorgemerkt (deleteLater) und stehen
        # noch vor den eben erzeugten in der Liste.
        for knopf in reversed(self._scroll.widget().findChildren(QPushButton, "grossAnzeigenButton")):
            if knopf.property("richterId") == ziel:
                # Erst nach dem Anzeigen der neu aufgebauten Spalten - ein noch unsichtbarer Knopf
                # nimmt den Fokus nicht an.
                QTimer.singleShot(0, knopf, knopf.setFocus)
                break

    def _alle_richter_zeigen(self) -> None:
        """Verlässt die Großansicht still (vor Aktionen, die alle Richter betreffen oder einen
        neuen anlegen - sonst bliebe das Ergebnis unsichtbar)."""
        self._fokus_richter_id = None

    def _block_liste(self, richter_id: int, zeilen: list) -> "_BlockListe":
        """Liste der Blöcke und Pausen einer Richter-Spalte (Kopfzeile je Block, Teilnehmer darunter)."""
        liste = _BlockListe()
        liste.setToolTip("Blöcke und Pausen lassen sich mit der Maus an eine andere Stelle ziehen.")
        liste.eintrag_verschoben.connect(lambda quelle, ziel, r=richter_id: self._eintrag_ziehen(r, quelle, ziel))
        # Symbole (Blockkopf, Warndreieck) so klein wie die Schrift, nicht in Stil-Größe.
        liste.setIconSize(QSize(14, 14))
        # Lange Blockköpfe umbrechen statt rechts abgeschnitten zu werden (schmale Spalten bei
        # vielen Richtern, Build-Vorbereitung 1.0.53, Marco 01.11.2026).
        liste.setWordWrap(True)
        liste.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        liste.setResizeMode(QListWidget.Adjust)
        markierte_zeile = None
        # UX-Test 02.10.2026, U9: je Prüfungsblock eine fette Kopfzeile, die Teilnehmer
        # eingerückt darunter - so ist sichtbar, dass "Hoch"/"Runter"/"Entfernen" den ganzen
        # Block bewegen.
        zeilen_je_block: dict[int, list] = {}
        for zeile in zeilen:
            if zeile["typ"] == "pruefung":
                zeilen_je_block.setdefault(zeile["eintrag_id"], []).append(zeile)
        letzter_block = None
        for zeile in zeilen:
            if zeile["typ"] == "pruefung" and zeile["eintrag_id"] != letzter_block:
                block = zeilen_je_block[zeile["eintrag_id"]]
                anzahl = sum(1 for z in block if z["teilnehmer"] is not None)
                umfang = (
                    f"{anzahl} Teilnehmer, {block[0]['start'].strftime('%H:%M')}–{block[-1]['ende'].strftime('%H:%M')}"
                    if anzahl else "keine Teilnehmer gemeldet"
                )
                hinweise = [
                    self._konflikt_hinweise.get((z["eintrag_id"], z["teilnehmer"]["id"]))
                    for z in block if z["teilnehmer"] is not None
                ]
                hinweise = [h for h in hinweise if h]
                # Symbol statt „▸ “/„⚠ “ vor dem Text (Marco 01.11.2026).
                kopf = QListWidgetItem(f"{zeitplan_bezeichnung(zeile['art'], zeile['stufe'], zeile['disziplin'])}  ({umfang})")
                kopf.setIcon(symbol("alert-triangle", "fehler") if hinweise else symbol("chevron-right", "TEXT_GEDAEMPFT"))
                kopf.setData(Qt.UserRole, zeile["eintrag_id"])
                schrift = kopf.font()
                schrift.setBold(True)
                kopf.setFont(schrift)
                if hinweise:
                    # Verifikation U9: Überschneidung auch an der Kopfzeile sichtbar machen.
                    kopf.setForeground(_farbe("fehler"))
                    kopf.setToolTip(f"{len(hinweise)} Team(s) dieses Blocks mit Überschneidung.")
                liste.addItem(kopf)
                if markierte_zeile is None and zeile["eintrag_id"] == self._markierter_eintrag_id:
                    markierte_zeile = liste.count() - 1
            letzter_block = zeile["eintrag_id"] if zeile["typ"] == "pruefung" else None
            if zeile["typ"] == "pruefung" and zeile["teilnehmer"] is None:
                continue  # leerer Block: nur die Kopfzeile
            item = self._zeile_listenelement(zeile)
            liste.addItem(item)
            if markierte_zeile is None and self._markierter_eintrag_id is not None and zeile["eintrag_id"] == self._markierter_eintrag_id:
                markierte_zeile = liste.count() - 1
        if markierte_zeile is not None:
            liste.setCurrentRow(markierte_zeile)
        return liste

    def _zeile_listenelement(self, zeile: dict) -> QListWidgetItem:
        """Eine Listenzeile je einzelnem Teilnehmer (bzw. je Pause) - "Hoch"/"Runter"/
        "Bearbeiten…"/"Entfernen" wirken trotzdem auf den zugrundeliegenden Prüfungsblock
        als Ganzes (siehe zeile["eintrag_id"]), da einzelne Teilnehmer nicht manuell
        umverteilt werden, sondern sich automatisch aus Art/Leistungsklasse/Disziplin des
        Blocks ergeben."""
        zeit = f"{zeile['start'].strftime('%H:%M')}–{zeile['ende'].strftime('%H:%M')}"
        if zeile["typ"] == "pause":
            text = f"{zeit}  Pause: {zeile['bezeichnung']}"
            if feste_pausenzeit(zeile):
                text += f" (fest um {feste_pausenzeit(zeile)} Uhr)"  # R-B20
        else:
            # Block-Angaben stehen in der Kopfzeile darüber (siehe _richter_spalte, U9).
            t = zeile["teilnehmer"]
            startnr = t["startnummer"] if t["startnummer"] is not None else "–"
            text = f"      {zeit}  Nr. {startnr}  {t['nachname']}, {t['vorname']} ({t['rufname_hund']})"
        hinweis = None
        if zeile["typ"] == "pruefung" and zeile.get("teilnehmer") is not None:
            hinweis = self._konflikt_hinweise.get((zeile["eintrag_id"], zeile["teilnehmer"]["id"]))
        item = QListWidgetItem(text)
        item.setData(Qt.UserRole, zeile["eintrag_id"])
        if hinweis:
            item.setIcon(symbol("alert-triangle", "fehler"))
            # UX-Test 02.10.2026, U2: betroffene Zeilen rot, Tooltip erklärt die Überschneidung.
            item.setForeground(_farbe("fehler"))
            item.setToolTip(_klartext_tooltip(hinweis))  # S-1: enthält Richternamen
        return item

    # --- Aktionen: Richter -----------------------------------------------------

    def _start_speichern(self) -> None:
        self._start_uebernehmen(still=False)

    def _start_uebernehmen(self, still: bool) -> bool:
        """Speichert die Startzeit aus dem Feld, falls sie von der gespeicherten abweicht, in
        einheitlicher Schreibweise HH:MM (Teil 4 Nr. 6: „9:5“ wurde sonst so gespeichert).
        Liefert False bei ungültiger Eingabe; `still`: dann ohne Meldung (beim Verlassen des
        Feldes)."""
        text = self.zeitplan_start.text().strip()
        try:
            zeit = datetime.datetime.strptime(text, "%H:%M").strftime("%H:%M")
        except ValueError:
            if not still:
                QMessageBox.warning(
                    self, "Ungültige Uhrzeit",
                    "Bitte die Zeitplan-Startzeit im Format HH:MM angeben (z.B. 09:00).",
                )
                self.zeitplan_start.setFocus()
            return False
        try:
            gespeichert = (get_veranstaltung(self.conn) or {}).get("zeitplan_start") or "09:00"
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        if zeit == gespeichert and text == zeit:
            if not still:
                self.status_label.setText("Zeitplan-Startzeit gespeichert.")
            return True
        try:
            _aktualisiere_veranstaltung_feld(self.conn, zeitplan_start=zeit)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        self.zeitplan_start.setText(zeit)
        self.status_label.setText("Zeitplan-Startzeit gespeichert.")
        if still:
            # Verifikation A14: Das Feld verliert den Fokus meist durch einen Mausklick - ein
            # sofortiger Neuaufbau löschte den gerade gedrückten Knopf einer Richter-Spalte.
            self._nach_mausklick_aktualisieren()
        else:
            self.aktualisieren()
        return True

    def _nach_mausklick_aktualisieren(self) -> None:
        # Abschluss-QS 15.10.2026 (K-1): auch warten, solange der Klick einen modalen Dialog
        # geöffnet hat (z. B. „Pause hinzufügen…“) - dessen Aufrufer greift danach noch auf
        # seine Spalte zu.
        if QApplication.mouseButtons() != Qt.NoButton or QApplication.activeModalWidget() is not None:
            # Mit dem Reiter als Kontext: wird er inzwischen (Terminwechsel) gelöscht, verfällt
            # der Timer.
            QTimer.singleShot(50, self, self._nach_mausklick_aktualisieren)
            return
        try:
            self.aktualisieren()
        except sqlite3.ProgrammingError:
            pass  # Verbindung schon geschlossen (Terminwechsel) - der neue Reiter baut selbst auf

    def _richter_hinzufuegen(self) -> None:
        # Nachtest 2 (N7, Marco 04.11.2026): gleich nach dem Namen fragen - leer bleibt es
        # „Richter N“, umbenennen geht weiterhin.
        name, ok = QInputDialog.getText(
            self, "Richter hinzufügen", "Name des Richters (leer lassen für „Richter N“):",
        )
        if not ok:
            return
        try:
            add_zeitplan_richter(self.conn, name.strip() or None)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._alle_richter_zeigen()  # sonst bliebe der neue Richter in der Großansicht unsichtbar
        self.aktualisieren()

    def _richter_umbenennen(self, richter_id: int) -> None:
        aktueller_name = next((r["name"] for r in list_zeitplan_richter(self.conn) if r["id"] == richter_id), "")
        name, ok = QInputDialog.getText(self, "Richter umbenennen", "Name:", text=aktueller_name)
        if not ok or not name.strip():
            return
        try:
            umbenennen_zeitplan_richter(self.conn, richter_id, name.strip())
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def _richter_verschieben(self, richter_id: int, richtung: int) -> None:
        try:
            verschiebe_zeitplan_richter(self.conn, richter_id, richtung)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def _richter_loeschen(self, richter_id: int, name: str) -> None:
        if not _ja_nein(
            self, "Richter löschen",
            f"„{name}“ samt allen dort eingeplanten Prüfungsblöcken/Pausen löschen?",
        ):
            return
        try:
            loesche_zeitplan_richter(self.conn, richter_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def verteilen_ohne_rueckfrage(self) -> bool:
        """Kern von „Automatisch verteilen…“ ohne Rückfragen - auch von der Demoprüfung
        genutzt (Desktop-Prüfung 14.10.2026, Teil 10 Nr. 10). True = Vorschlag erstellt."""
        richter = list_zeitplan_richter(self.conn)
        if not richter:
            return False
        try:
            automatische_zeitplan_verteilung(
                self.conn, [r["id"] for r in richter], standard_dauer_minuten=self.standard_dauer.value(),
            )
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return False
        self.status_label.setText("Automatischer Zeitplan-Vorschlag erstellt.")
        self._alle_richter_zeigen()  # der Vorschlag betrifft alle Richter
        self.aktualisieren()
        return True

    def _automatisch_verteilen(self) -> None:
        if not self._start_uebernehmen(still=False):  # Teil 4 Nr. 3: zur eingetippten Startzeit
            return
        richter = list_zeitplan_richter(self.conn)
        if not richter:
            QMessageBox.information(
                self, "Keine Richter",
                "Bitte zuerst mindestens einen Richter anlegen.",
            )
            return
        if not zeitplan_gruppen_status(self.conn):
            # Abschluss-QS B11, K3: sonst hieße es „Alle 0 Prüfung(en) … eingeplant“.
            QMessageBox.information(self, "Keine Teilnehmer", "Noch keine Teilnehmer – nichts zu verteilen.")
            return
        # UX-Test 02.10.2026, U9: nur warnen, wenn es schon einen Plan gibt, der verloren ginge.
        # UX-Test 2026-11, T1: im Dialog mit der optionalen Mittagspause statt einer Rückfrage.
        ersetzt_plan = any(list_zeitplan_eintraege(self.conn, r["id"]) for r in richter)
        dialog = VerteilenDialog(self, ersetzt_plan=ersetzt_plan, pause=self._mittagspause_vorschlag(),
                                 pause_fest=self._mittagspause_fest())
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        if not self.verteilen_ohne_rueckfrage():
            return
        pause = self._letzte_mittagspause = dialog.pause()
        self._letzte_mittagspause_fest = dialog.pause_fest()
        self._letzte_mittagspause_fehlt = False
        pause_text = ""
        if pause is not None:
            try:
                eingefuegt = add_zeitplan_pause_bei_allen(self.conn, pause[0], pause[1], MITTAGSPAUSE,
                                                          fest=dialog.pause_fest())
            except sqlite3.Error as exc:
                _db_fehler_anzeigen(self, exc)
                self.aktualisieren()
                return
            anzahl, hinweis = _pause_bei_allen_hinweis(eingefuegt, pause[0])
            # UX-Test 2026-12, B11: Wurde die gewünschte Pause nirgends eingefügt (Plan vorher zu
            # Ende), steht sie nicht im Plan - beim nächsten Verteilen trotzdem vorbelegen.
            self._letzte_mittagspause_fehlt = anzahl == 0
            pause_text = "\n\n" + (hinweis or f"Mittagspause ({pause[1]} Min.) um {pause[0]} Uhr bei "
                                             f"{anzahl} Richter(n) eingeplant.")
            # Nach dem Einfügen der Pause neu aufbauen (verteilen_ohne_rueckfrage baute den Plan
            # ohne sie auf); den Statustext setzt danach _verteilung_bestaetigen.
            self.aktualisieren()
        self._verteilung_bestaetigen(pause_text)

    def _mittagspause_vorschlag(self) -> tuple[str, int] | None:
        """T1: beim Neu-Verteilen die bisherige Mittagspause vorbelegen, damit sie erhalten
        bleibt - die zuletzt hier gewählte Wunschzeit (die tatsächliche Startzeit kann nach
        einem laufenden Block später liegen), sonst Beginn und Dauer aus dem jetzigen Plan."""
        im_plan = self._mittagspause_im_plan()
        if im_plan is None:
            # UX-Test 2026-12, B11 (Entscheidung B5, 04.11.2026: „die zuletzt gewählte
            # Wunschzeit“): Kam die gewählte Pause beim letzten Verteilen nirgends in den Plan,
            # weil alle Richter vorher fertig waren, bleibt sie trotzdem vorbelegt. Eine eingefügte
            # und danach von Hand gelöschte Pause kommt dagegen nicht zurück.
            return self._letzte_mittagspause if self._letzte_mittagspause_fehlt else None
        # Dauer aus dem Plan (von Hand geändert?), Uhrzeit aus dem letzten Wunsch.
        uhrzeit = self._letzte_mittagspause[0] if self._letzte_mittagspause is not None else im_plan[0]
        return uhrzeit, im_plan[1]

    def _mittagspause_fest(self) -> bool:
        """R-B20: Hat die Mittagspause im jetzigen Plan eine feste Uhrzeit? Dann ist „genau“
        beim Neu-Verteilen wieder angehakt."""
        if self._letzte_mittagspause_fehlt and self._mittagspause_im_plan() is None:
            return self._letzte_mittagspause_fest  # B11: wie _mittagspause_vorschlag
        return any(
            block["typ"] == "pause" and (block.get("bezeichnung") or "") == MITTAGSPAUSE and feste_pausenzeit(block)
            for spur in berechne_zeitplan_bloecke(self.conn) for block in spur["bloecke"]
        )

    def _mittagspause_im_plan(self) -> tuple[str, int] | None:
        for spur in berechne_zeitplan_bloecke(self.conn):
            for block in spur["bloecke"]:
                if block["typ"] == "pause" and (block.get("bezeichnung") or "") == MITTAGSPAUSE:
                    # R-B20: bei fester Uhrzeit diese, nicht die (evtl. spätere) tatsächliche.
                    return feste_pausenzeit(block) or block["start"].strftime("%H:%M"), block["dauer_minuten"]
        return None

    def _verteilung_bestaetigen(self, pause_text: str = "") -> None:
        """UX-Test 2026-11, T1 (Nachtest N1): ausdrücklich bestätigen, dass alles eingeplant ist
        und es keine Überschneidungen gibt - grüne Haken hießen nur „eingeplant“."""
        status = zeitplan_gruppen_status(self.conn)
        offen = [g for g in status if not g["eingeplant"]]
        konflikte = zeitplan_ueberschneidungen(self.conn)
        teams = len({k["teilnehmer"]["id"] for k in konflikte})
        freitag = self._freitag_verstoss_satz()
        zeilen = []
        if not offen and not konflikte:
            # Nachtest 2 (N10): gezählt wie im Termin - der Dreikampf ist eine Prüfung (nicht drei
            # Disziplinen), jeder Teilnehmer zählt einmal („10 Prüfung(en) mit 28 Start(s)“ bei
            # 6 Prüfungen und 16 Teilnehmern).
            pruefungen = _anzahl_pruefungen(status)
            teilnehmer = len({t["id"] for g in status for t in g["teilnehmer"]})
            mit = f"mit {teilnehmer} {'Teilnehmer' if teilnehmer == 1 else 'Teilnehmern'}"
            wer = (f"Die Prüfung {mit} ist" if pruefungen == 1
                   else f"Alle {pruefungen} Prüfungen {mit} sind")
            if not freitag:
                QMessageBox.information(
                    self, "Zeitplan erstellt",
                    f"{wer} eingeplant, und es gibt keine Überschneidungen." + pause_text,
                )
                self.status_label.setText("Zeitplan erstellt: alles eingeplant, keine Überschneidungen.")
                return
            zeilen.append(f"{wer} eingeplant, und es gibt keine Überschneidungen.")
        if freitag:
            # UX-Test 2026-12, A3 (Marco 16.12.2026): an einem Freitag (neue PO) wird wie
            # eingestellt verteilt, die Meldung nennt aber den Verstoß gegen PO 8.2 - keine
            # automatische Anhebung der Startzeit.
            zeilen.append(freitag)
        if offen:
            anzahl = _anzahl_pruefungen(offen)
            zeilen.append(f"{anzahl} {'Prüfung' if anzahl == 1 else 'Prüfungen'} noch nicht (ganz) "
                          "eingeplant (siehe „Offene Starts“).")
        if konflikte:
            zeilen.append(f"Überschneidungen bei {teams} Team(s)"
                          f"{_BZW_HUNDEFUEHRER if _mit_hundefuehrer(konflikte) else ''} – rot markiert, bitte von "
                          "Hand verschieben.")
        QMessageBox.warning(self, "Zeitplan erstellt – bitte prüfen", "\n".join(zeilen) + pause_text)
        if offen or konflikte:
            self.status_label.setText("Zeitplan erstellt – bitte die Hinweise rechts prüfen.")
        else:  # A3: nur der Freitag - der Hinweis steht über den Richter-Spalten
            self.status_label.setText("Zeitplan erstellt – Freitagsprüfung beginnt vor "
                                      f"{FREITAG_FRUEHESTER_BEGINN.strftime('%H:%M')} Uhr (Hinweis oben).")

    # --- Aktionen: Einträge ------------------------------------------------

    def _pruefungsblock_hinzufuegen(self, richter_id: int) -> None:
        dialog = PruefungsblockDialog(self, standard_dauer_minuten=self.standard_dauer.value())
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        try:
            add_zeitplan_pruefungsblock(self.conn, richter_id, **dialog.werte())
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def _pause_hinzufuegen(self, richter_id: int, liste: QListWidget | None = None) -> None:
        # Markierte Zeile vor dem Dialog lesen - die Spalte kann währenddessen neu aufgebaut
        # werden (Abschluss-QS 15.10.2026, K-1).
        markiert_item = liste.currentItem() if liste is not None else None
        nach_id = markiert_item.data(Qt.UserRole) if markiert_item is not None else None
        dialog = PauseDialog(self, neu=True)
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        try:
            if dialog.fuer_alle.isChecked():
                # Teil 4 Nr. 6: „9:20“ wie „09:20“ (die Prüfung im Dialog lässt beides zu).
                wunsch = datetime.datetime.strptime(dialog.uhrzeit.text().strip(), "%H:%M").strftime("%H:%M")
                eingefuegt = add_zeitplan_pause_bei_allen(self.conn, wunsch, **dialog.werte(),
                                                          fest=dialog.genau.isChecked())
                anzahl, hinweis = _pause_bei_allen_hinweis(eingefuegt, wunsch)
                if hinweis:
                    QMessageBox.information(
                        self, "Pause eingefügt" if anzahl else "Keine Pause eingefügt", hinweis,
                    )
                self.status_label.setText(f"Pause bei {anzahl} Richter(n) eingefügt.")
                self._alle_richter_zeigen()  # betrifft alle Richter
            else:
                # UX-Test 02.10.2026, U9: nach der markierten Zeile statt immer am Ende.
                nach = nach_id
                self._markierter_eintrag_id = add_zeitplan_pause(
                    self.conn, richter_id, nach_eintrag_id=nach, **dialog.werte()
                )
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self.aktualisieren()

    def _eintrag_ziehen(self, richter_id: int, eintrag_id: int, ziel_id: int) -> None:
        """Der gezogene Eintrag übernimmt die Stelle des Ziel-Eintrags (die dazwischen rücken
        nach) - über dieselbe Nachbar-Vertauschung wie „Hoch“/„Runter“."""
        try:
            reihenfolge = [e["id"] for e in list_zeitplan_eintraege(self.conn, richter_id)]
            if eintrag_id not in reihenfolge or ziel_id not in reihenfolge:
                return
            schritte = reihenfolge.index(ziel_id) - reihenfolge.index(eintrag_id)
            for _ in range(abs(schritte)):
                verschiebe_zeitplan_eintrag(self.conn, eintrag_id, 1 if schritte > 0 else -1)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._markierter_eintrag_id = eintrag_id
        self.aktualisieren()

    def _eintrag_verschieben(self, liste: QListWidget, richtung: int) -> None:
        item = liste.currentItem()
        if item is None:
            return
        eintrag_id = item.data(Qt.UserRole)
        try:
            verschiebe_zeitplan_eintrag(self.conn, eintrag_id, richtung)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        # Nach dem Neuaufbau bleibt derselbe Block markiert, damit "Hoch"/"Runter" auch
        # mehrfach hintereinander geklickt werden kann, ohne ihn jedes Mal neu auszuwählen.
        self._markierter_eintrag_id = eintrag_id
        self.aktualisieren()

    def _eintrag_bearbeiten(self, liste: QListWidget) -> None:
        item = liste.currentItem()
        if item is None:
            QMessageBox.information(self, "Kein Eintrag ausgewählt", "Bitte zuerst einen Eintrag in der Liste auswählen.")
            return
        eintrag_id = item.data(Qt.UserRole)
        try:
            eintrag = zeitplan_eintrag(self.conn, eintrag_id)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        if eintrag is None:
            return

        try:
            if eintrag["typ"] == "pause":
                dialog = PauseDialog(self, dauer_minuten=eintrag["dauer_minuten"], bezeichnung=eintrag["bezeichnung"] or "")
                if _ausfuehren(dialog) != QDialog.Accepted:
                    return
                werte = dialog.werte()
                aktualisiere_zeitplan_eintrag(self.conn, eintrag_id, dauer_minuten=werte["dauer_minuten"], bezeichnung=werte["bezeichnung"] or "Pause")
            else:
                neue_dauer, ok = QInputDialog.getInt(
                    self, "Prüfungsblock bearbeiten", "Dauer je Teilnehmer (Minuten):",
                    value=eintrag["dauer_minuten"], minValue=1, maxValue=240,
                )
                if not ok:
                    return
                aktualisiere_zeitplan_eintrag(self.conn, eintrag_id, dauer_minuten=neue_dauer)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._markierter_eintrag_id = eintrag_id
        self.aktualisieren()

    def _eintrag_entfernen(self, liste: QListWidget) -> None:
        item = liste.currentItem()
        if item is None:
            QMessageBox.information(self, "Kein Eintrag ausgewählt", "Bitte zuerst einen Eintrag in der Liste auswählen.")
            return
        # Rückfrage wie bei „Richter löschen“ - ein ganzer Prüfungsblock verschwand sonst mit
        # einem Klick (Abdeckungstests 01.11.2026, Marcos Entscheidung).
        bezeichnung = item.text().splitlines()[0] if item.text() else "Eintrag"
        if not _ja_nein(self, "Eintrag entfernen", f"„{bezeichnung}“ aus dem Zeitplan entfernen?"):
            return
        try:
            loesche_zeitplan_eintrag(self.conn, item.data(Qt.UserRole))
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._markierter_eintrag_id = None
        self.aktualisieren()

    # --- Export --------------------------------------------------------------

    def _pdf_exportieren(self) -> None:
        if not self._start_uebernehmen(still=False):  # Teil 4 Nr. 3: zur eingetippten Startzeit
            return
        _zeitplan_pdf_exportieren(self, self.conn, self._ablageort, self.status_label)
