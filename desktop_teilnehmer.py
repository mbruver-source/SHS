"""
Ansicht Teilnehmer der Desktop-Oberfläche samt den Hilfen für Meldungen nach Importen
(seit 11.11.2026 aus app.py ausgelagert). Bewusst KEIN `import app` (siehe
desktop_programm.py): gemeinsame Helfer liegen in desktop_gemeinsam.py.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing, suppress

from PySide6.QtCore import (
    QEvent,
    QItemSelectionModel,
    QObject,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QFont,
    QFontMetrics,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from db import (
    add_teilnehmer,
    angebotene_pruefungen,
    bestehende_dq_je_start,
    chip_fehlt,
    chip_ist_platzhalter,
    chip_ziffern_falsch,
    delete_teilnehmer,
    dq_hinweis_neue_starts,
    ergebnisse_je_teilnehmer,
    get_ergebnis,
    get_teilnehmer,
    get_veranstaltung,
    hat_erfasste_ergebnisse,
    hunde_anzahl,
    hunde_gruppieren,
    hunde_hinweis,
    leistungsklasse_label,
    list_teilnehmer,
    neue_po_gilt_fuer_veranstaltung,
    nummern_ausserhalb_nach_tausch,
    pruefung_nach_bezeichnung,
    sortiere_pruefungen,
    setze_bezahlt,
    setze_keine_teilnahme,
    tausche_startnummern,
    teilnehmer_fehlende_pflichtangaben,
    teilnehmer_gegenstand_hinweis,
    termine_ordner,
    update_teilnehmer,
    vergebene_startnummern,
    fehlende_startnummern_je_pruefung,
    pruefungs_kuerzel,
    startnummer_bereiche,
    startnummern_entfernen,
    startnummern_wiederherstellen,
    startnummern_zuruecksetzen,
    teilnehmer_sichern,
    teilnehmer_wiederherstellen,
    termin_lesend_pruefen,
    TeilnehmerGeloescht,
)
from db_import import (
    importiere_teilnehmer_stammdaten,
    nicht_angebotene,
)
from desktop_bausteine import (
    AktionsLeiste,
    AnsichtsKopf,
    FilterChips,
    FussLeiste,
    HinweisZeile,
    Karte,
    MehrKnopf,
    SCHILD_ROLLE,
    UNTERZEILE_ROLLE,
    UmbruchLabel,
    WechselKnopf,
    link_knopf,
    tabelle_einrichten,
    zelle_ausstatten,
)
from desktop_darstellung import _farbe, zeilen_kompakt, zeilen_melder, zeilen_waehlen
from desktop_gemeinsam import (
    LetzteSpalteFuellt,
    UmbruchReihe,
    mit_beschriftung,
    tab_verlaesst_tabelle,
    zugaengliche_namen_setzen,
)
from desktop_gemeinsam import (
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _bewertungsbogen_fuer_teilnehmer,
    _kontextmenue_aus_knoepfen,
    _name_passt,
    _db_fehler_anzeigen,
    _ja_nein,
    _sicherung_vor_loeschen_lesen,
    _fehler_anzeigen,
    _NumerischSortierbaresItem,
    _PruefungSortierbaresItem,
    _ausfuehren,
    _klartext_tooltip,
    symbol,
)
from desktop_rueckgaengig import NICHTS_ZURUECK, RueckgaengigSpeicher, Suchfeld
from desktop_import_meldungen import (
    _anzahl,
    _fehlende_startnummern_vergeben_mit_meldung,
    _nennt_doppelmeldung,
    _neue_meldungen_text,
    _hunde_verstoesse,
    _hunde_hinweise_nach_import,
    _hundefuehrer_abschnitt,
    _hundefuehrer_verstoesse,
    _chip_hinweise,
    _dq_abschnitt,
    _import_db_fehler_melden,
    _mehrfach_starts,
    _letzten_import_zeigen,
    _meldung_mit_listen,
    _meldungstext_voll,
    _NICHTS_ZU_TAUSCHEN,
    _ohne_startnummer_ids,
    _person_schluessel,
    _pruefung_bezeichnung,
    _startnummern_nach_import_anbieten,
    _teilnehmerliste_importieren,
    _teilnehmerzahl,
)
from db_sicherung import (
    AUTO_SICHERUNG_BEHALTEN,
    AUTO_SICHERUNG_LOESCHEN_BEHALTEN,
    auto_sicherungen_zu_termin,
    ist_ersetzt_kopie,
    ist_loeschen_kopie,
)
import desktop_container
from desktop_web import im_web_veroeffentlicht
from desktop_dialoge import (
    SicherungTeilnehmerDialog,
    StartnummerTauschenDialog,
    TeilnehmerDialog,
    erfassen_argumente,
    TerminImportDialog,
)




_BEZAHLT, _DOCH_NICHT_BEZAHLT = "Als bezahlt markieren", "Doch nicht bezahlt"
_KEINE_TEILNAHME, _TEILNAHME_WIEDER = "Keine Teilnahme", "Teilnahme wiederherstellen"
#: Meldungen, wenn eine Zeile in der Datei nicht mehr da ist (z. B. in einem zweiten Programmfenster gelöscht).
_EINER_GELOESCHT = "Der Teilnehmer wurde inzwischen gelöscht, die Liste ist aktualisiert."
_ALLE_GELOESCHT = "Die Teilnehmer wurden inzwischen gelöscht, die Liste ist aktualisiert."
_NICHT_GETAUSCHT = "Nicht getauscht: Einer der beiden Teilnehmer wurde inzwischen gelöscht."
#: So viele Zeilen der Liste bleiben mindestens sichtbar; reicht das Fenster nicht, rollt die Ansicht. Bei Schrift
#: „Sehr groß“ auf 1366x768 bleiben gut drei: Mit einem höheren Wert rollte sie dort, und der Rollbalken nahm der
#: Fußleiste die Breite, sodass ihre Knöpfe darunter rutschten und abgeschnitten waren.
_MINDESTENS_ZEILEN = 2
#: Was „Rückgängig“ hier zurücknimmt, für den Hinweis am grauen Knopf
_RUECKGAENGIG_GILT_FUER = ("Zurücknehmen lassen sich hier das Löschen von Teilnehmern sowie das Vergeben, Tauschen und "
                           "Zurücksetzen der Startnummern. Änderst du danach etwas anderes, geht nur noch das Löschen "
                           "zurück.")
#: So heißt der Knopf, solange er ein Löschen zurücknimmt, und die Rückfrage bei Strg+Z
_LOESCHEN_RUECKGAENGIG = "Löschen rückgängig"
#: Zusatz am Knopf, wenn nach einem Löschen etwas anderes geändert wurde
_SPAETERES_BLEIBT = "Was du danach geändert hast, bleibt."
#: Statt des Stands nach dem Schritt, wenn er sich nicht lesen ließ: gleicht keinem, gilt also als geändert
_STAND_UNBEKANNT = ()
#: Felder des Termins, die andere Ansichten nebenbei schreiben (Ausdruck vermerkt, Punkt abgehakt, Zeitplan …). Sie
#: ändern an der Teilnehmerliste nichts, „Rückgängig“ bleibt.
_TERMIN_NEBENBEI = {"ausdrucke", "checkliste", "checkliste_eigene", "lr_abrechnung", "lr_km_satz",
                    "lr_tagespauschale", "zeitplan_start", "zeitplan_standard_dauer", "dk_mindestabstand",
                    "zeitplan_disziplin_einzeln"}
#: Filter für offene Aufgaben: Name und was dasteht, wenn keine mehr offen ist
_CHIP_ERLEDIGT = {
    "ohne_nummer": ("Ohne Startnummer", "Alle Starts haben eine Startnummer."),
    "pruefen": ("Angaben prüfen", "Bei keiner Meldung ist etwas zu prüfen."),
    "chip_fehlt": ("Chip-Nr. fehlt", "Alle Chip-Nummern sind eingetragen."),
}
_NICHT_BEZAHLT, _GEBUEHREN_ERLEDIGT = "Nicht bezahlt", "Alle Gebühren sind bezahlt."


def _gleicher_stand(kopie: dict | None, hier: dict) -> bool:
    """Vergleicht zwei Sicherungen aus teilnehmer_sichern. Kopien älterer Programmversionen fehlen später eingeführte
    Spalten; ist das Feld hier leer oder 0, ist das kein Unterschied."""
    if kopie is None:
        return False
    for teil in ("teilnehmer", "ergebnis"):
        dort, da = kopie[teil], hier[teil]
        if dort is None or da is None:
            if dort is not da:
                return False
        elif any(dort[k] != da.get(k) if k in dort else da[k] for k in dort.keys() | da.keys()):
            return False
    return True


def _startnummern_zahl(n: int) -> str:
    return _anzahl(n, "Startnummer", "Startnummern")


def _nummern_zurueck_text(vorher: dict[int, int], jetzt: dict[int, int | None], zahl: int) -> str:
    """Meldung zu „Rückgängig“ nach „Alle Startnummern zurücksetzen…“: `vorher` die Nummern vor dem Zurücksetzen,
    `jetzt` die Nummern danach (nur noch vorhandene Teilnehmer), `zahl` die eben wiederhergestellten."""
    gleich = sum(jetzt.get(i) == nummer for i, nummer in vorher.items()) - zahl
    rest = sum(i in jetzt for i in vorher) - zahl - gleich
    if not zahl and not rest:
        if not gleich:
            return "Keine Startnummer wiederhergestellt: Die Teilnehmer gibt es nicht mehr."
        return ("Es gab nichts zu ändern: Die Startnummer war schon wieder dieselbe wie vorher." if gleich == 1 else
                f"Es gab nichts zu ändern: Alle {gleich} Startnummern waren schon wieder dieselben wie vorher.")
    text = f"{zahl} Startnummer(n) wiederhergestellt." if zahl else "Keine Startnummer wiederhergestellt."
    if gleich:
        text += f" {gleich} {'war' if gleich == 1 else 'waren'} schon wieder wie vorher."
    if rest:
        text += (f" {rest} {'Start behält' if rest == 1 else 'Starts behalten'} den jetzigen Stand, weil inzwischen neue "
                 "Nummern vergeben sind.")
    return text


class _SpaltenGebenNach(QObject):
    """Lässt Spalten schmaler werden, bis die letzte ganz ins Bild passt, die zuerst genannten zuerst - bei 1280 px
    schob ein langer Vereinsname sonst „Chip-Nr. fehlt“ aus dem Bild. Von Hand gezogene Breiten bleiben."""

    def __init__(self, tabelle: QTableWidget, *spalten: int):
        super().__init__(tabelle)
        self._tabelle, self._spalten = tabelle, spalten
        self._voll: dict[int, int] = {}
        self._gesetzt: dict[int, int] = {}
        self._mindestens: dict[int, int] = {}
        self._letzte = 0
        tabelle.viewport().installEventFilter(self)

    def neu_messen(self, letzte: int, mindestens: dict[int, int]) -> None:
        """Nach dem Anpassen an den Inhalt: Die jetzigen Breiten sind der volle Bedarf, `letzte` der der letzten Spalte,
        `mindestens` die kleinste Breite je Spalte."""
        self._voll = {s: self._tabelle.columnWidth(s) for s in self._spalten}
        self._gesetzt = dict(self._voll)
        self._mindestens = {s: min(self._voll[s], mindestens[s]) for s in self._spalten}
        self._letzte = letzte
        self.anpassen()

    def anpassen(self) -> None:
        kopf = self._tabelle.horizontalHeader()
        letzte = kopf.count() - 1
        eigene = [s for s in self._spalten if s in self._gesetzt and kopf.sectionSize(s) == self._gesetzt[s]]
        uebrige = kopf.length() - kopf.sectionSize(letzte) - sum(self._gesetzt[s] for s in eigene)
        platz = self._tabelle.viewport().width() - uebrige - max(self._letzte, kopf.sectionSizeHint(letzte))
        zu_viel = sum(self._voll[s] for s in eigene) - platz
        for spalte in eigene:
            weniger = max(0, min(zu_viel, self._voll[spalte] - self._mindestens[spalte]))
            zu_viel -= weniger
            self._gesetzt[spalte] = self._voll[spalte] - weniger
            kopf.resizeSection(spalte, self._gesetzt[spalte])

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Resize:
            self.anpassen()
        return super().eventFilter(obj, event)


class _ZeileOeffnen(QObject):
    """Enter und F2 in der Liste wirken wie ein Doppelklick (UX-Test 24.12.2026). Erst beim Loslassen und nur, wenn
    die Taste in der Liste gedrückt wurde: Ein festgehaltenes Enter bestätigte sonst gleich das Fenster, und das
    Loslassen nach dem Schließen eines Fensters öffnete es wieder (wie enter_loest_knopf_aus)."""

    TASTEN = (Qt.Key_Return, Qt.Key_Enter, Qt.Key_F2)

    def __init__(self, tabelle: QTableWidget, oeffnen):
        super().__init__(tabelle)
        self._oeffnen = oeffnen
        self._gedrueckt = None
        tabelle.installEventFilter(self)

    def eventFilter(self, tabelle, event) -> bool:  # noqa: N802
        art = event.type()
        if art == QEvent.FocusOut:
            self._gedrueckt = None
        elif art in (QEvent.KeyPress, QEvent.KeyRelease) and event.key() in self.TASTEN and not (
                event.modifiers() & ~Qt.KeypadModifier):
            if not event.isAutoRepeat():
                gedrueckt, self._gedrueckt = self._gedrueckt, event.key() if art == QEvent.KeyPress else None
                if art == QEvent.KeyRelease and gedrueckt == event.key():
                    self._oeffnen()
            return True
        return super().eventFilter(tabelle, event)


class _Suchfeld(Suchfeld):
    """Suchfeld, dessen Platzhalter bei jeder Schriftgröße ganz zu lesen ist. Enter und Pfeil runter führen in die
    Liste (`in_die_liste`), Esc leert es."""

    in_die_liste = Signal()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not event.modifiers() & ~Qt.KeypadModifier:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Down):
                self.in_die_liste.emit()
                event.accept()
                return
            if event.key() == Qt.Key_Escape and self.text():
                self.clear()
                event.accept()
                return
        super().keyPressEvent(event)

    def sizeHint(self):  # noqa: N802
        groesse = super().sizeHint()
        # + Innenabstand und Platz für den Löschknopf
        groesse.setWidth(self.fontMetrics().horizontalAdvance(self.placeholderText()) + 2 * groesse.height())
        return groesse


class TeilnehmerTab(QWidget):
    """Aufbau (Marco 23.12.2026, neue Oberfläche): Kopf mit Hauptknopf und „Weitere Aktionen“, Hinweise, die Liste
    mit Suche und Filtern in einer Karte, unten die Fußleiste mit den Aktionen zu den markierten Zeilen."""

    eigener_titel = True  # siehe AnsichtenRahmen

    # Bei jedem Neuladen der Liste (Teilnehmer angelegt, gelöscht, „keine Teilnahme“ …) -
    # das Hauptfenster aktualisiert damit die Teilnehmerzahl im Kopfbalken.
    teilnehmer_geaendert = Signal()

    def __init__(self, conn, parent=None, pfad: str | None = None, ablageort: _Ablageort | None = None):
        super().__init__(parent)
        self.conn = conn
        # Nur für TerminImportDialog: der eigene Dateipfad wird aus der Terminauswahl dort
        # ausgeschlossen, damit man nicht "aus sich selbst" importieren kann.
        self._pfad = pfad
        # Gemeinsamer Ablageort mit den übrigen Ansichten (siehe _Ablageort) - der Direkt-Export-Button "Bewertungsbogen (PDF)…" unten nutzt denselben
        # zuletzt gewählten Ordner wie die übrigen PDF-Exporte.
        self._ablageort = ablageort if ablageort is not None else _Ablageort(
            os.path.dirname(pfad) if pfad else str(termine_ordner())
        )
        # Teilnehmer in DB-Reihenfolge (die Tabelle ist sortierbar - die ID einer Zeile steht
        # in deren UserRole); der Filter nutzt _teilnehmer_je_id.
        self._teilnehmer_je_zeile: list[dict] = []
        self._teilnehmer_je_id: dict[int, dict] = {}
        self._zu_pruefen: set[int] = set()  # Filter „Angaben prüfen“: Zeilen mit Warndreieck
        self._laedt = False  # während aktualisieren(): die Auswahl nicht zwischendurch melden
        self._gezeigt = 0  # so viele Zeilen lässt der Filter gerade stehen
        self._geloeschte: list[dict] = []  # Sicherungen (teilnehmer_sichern) des Löschens, das „Rückgängig“ zurückholt
        self._vergabe: tuple[dict[int, int], dict] | None = None  # Nummern und Ergebnisse, siehe _nach_vergabe
        self._stand_nach_schritt: tuple | None = None  # siehe _rueckgaengig_abgleichen

        self._tabelle_aufbauen()
        self._filter_aufbauen()
        self._knoepfe_aufbauen()
        self._rueckgaengig_aufbauen()
        tab_verlaesst_tabelle(self.tabelle)
        zugaengliche_namen_setzen(self, {
            "tabelle": "Teilnehmerliste",
            "filter_combo": "Filter nach Prüfung",
            "filter_name": "Suche nach Name, Hund, Verein oder Startnummer",
            "filter_bezahlt": "Filter nach Prüfungsgebühr",
        })
        self._layout_aufbauen()
        self.aktualisieren()

    def _tabelle_aufbauen(self) -> None:
        self.tabelle = QTableWidget(0, 8)
        self.tabelle.setHorizontalHeaderLabels(
            ["Nr.", "Name", "Vorname", "Hund", "Prüfung", "Verein", "Gebühr", "Anmerkungen"]
        )
        self.tabelle.horizontalHeaderItem(0).setToolTip("Startnummer")
        # Der Vorname steht als zweite Zeile unter dem Nachnamen; die Spalte bleibt für die feste Zuordnung.
        self.tabelle.setColumnHidden(2, True)
        # Nachtest 2 (N11): was „Gegenstand noch offen“ heißt, stand nur am einzelnen Eintrag.
        self.tabelle.horizontalHeaderItem(7).setToolTip(
            "Orange mit Warndreieck: vor dem Prüfungstag beheben (z. B. „Chip-Nr. fehlt“).\n"
            "Grau: nur eine Erinnerung – „Gegenstand noch offen“ heißt, die zu suchenden "
            "Gegenstände sind noch nicht eingetragen. Sie können bis zum Prüfungstag über "
            "„Bearbeiten…“ nachgetragen werden."
        )
        self.tabelle.setEditTriggers(QTableWidget.NoEditTriggers)
        tabelle_einrichten(self.tabelle, zweizeilig=True, kompakt_einzeilig=True)
        # UX-Test 02.10.2026, K7: Mehrfachmarkierung (Strg/Umschalt) für „Als bezahlt
        # markieren“ und „Keine Teilnahme“; die übrigen Knöpfe brauchen genau eine Zeile.
        self.tabelle.setSelectionMode(QTableWidget.ExtendedSelection)
        self.tabelle.itemSelectionChanged.connect(self._auswahl_geaendert)
        # UX-Test 02.10.2026, U1: Doppelklick auf eine Zeile öffnet "Bearbeiten…".
        self.tabelle.itemDoubleClicked.connect(lambda _item: self._teilnehmer_bearbeiten())
        self._zeile_oeffnen = _ZeileOeffnen(self.tabelle, self._teilnehmer_bearbeiten)
        # Letzte Spalte füllt den restlichen Platz, wenn das Fenster größer ist als
        # die Summe der (an den Inhalt angepassten) Spaltenbreiten.
        self._letzte_spalte = LetzteSpalteFuellt(self.tabelle)
        # Danach angelegt: Der zuletzt angelegte Filter läuft zuerst, die letzte Spalte füllt den Rest.
        self._nachgiebige_spalten = _SpaltenGebenNach(self.tabelle, 5, 1)  # Verein, dann Name
        # Nutzerwunsch (20.09., Anmerkung zum Programm): "Filtermöglichkeit gut - kann hier
        # ggf. noch Sortierungsoption ergänzt werden?" - Klick auf eine Spaltenüberschrift
        # sortiert danach (Qt-Bordmittel), erneuter Klick kehrt die Richtung um. Die
        # Sortierung bleibt über aktualisieren() hinweg erhalten (siehe _sortierung_gemerkt/
        # aktualisieren) - ohne das würde jede Änderung (Speichern, Bezahlt umschalten, ...)
        # kommentarlos auf die Standard-Sortierung zurückspringen. Start-Nr. (Spalte 0,
        # aufsteigend) als Vorgabe entspricht der bisherigen, unveränderten Reihenfolge.
        self.tabelle.setSortingEnabled(True)
        self.tabelle.horizontalHeader().sortIndicatorChanged.connect(self._sortierung_gemerkt)
        self._sortierspalte = 0
        self._sortierreihenfolge = Qt.AscendingOrder

    def _filter_aufbauen(self) -> None:
        self.filter_combo = QComboBox()
        # Passt die Breite der Box an den längsten enthaltenen Eintrag an (z.B. lange
        # Art/LK-Bezeichnungen wie "Behältnisse LK 3"), statt Text abzuschneiden.
        self.filter_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.filter_combo.currentTextChanged.connect(self._filter_anwenden)

        # Marco 10.11.2026 (UI-Abgleich): Suche nach Name oder Hund (Teilwort genügt). Seit dem Umbau 23.12.2026
        # ein Feld für alles: Eine Zahl sucht genau diese Startnummer, Text auch im Verein.
        self.filter_name = _Suchfeld(self._strg_z_gilt_der_liste)
        self.filter_name.setPlaceholderText("Name, Hund oder Startnummer")
        self.filter_name.setClearButtonEnabled(True)
        self.filter_name.textChanged.connect(self._filter_anwenden)
        self.filter_name.in_die_liste.connect(self._in_die_liste)
        self.filter_startnummer = self.filter_name

        # Nutzerwunsch (20.09.): zusätzlicher Filter nach Bezahlt-Status, z.B. um am
        # Anmeldetisch schnell zu sehen, wer noch nicht bezahlt hat. Feste drei Einträge
        # (anders als filter_combo oben) - keine Neubefüllung bei jedem aktualisieren() nötig.
        self.filter_bezahlt = QComboBox()
        self.filter_bezahlt.addItems(["Alle", "Bezahlt", _NICHT_BEZAHLT])
        self.filter_bezahlt.currentTextChanged.connect(self._filter_anwenden)

        # Was noch fehlt, mit einem Klick (Entwurf 12/2026); wirkt zusätzlich zu den Feldern davor.
        self.chips = FilterChips()
        self.chips.gewaehlt.connect(lambda _schluessel: self._filter_anwenden())
        self.treffer_label = QLabel("")
        self.treffer_label.setObjectName("leise")
        self.treffer_label.setTextFormat(Qt.PlainText)
        self.alle_zeigen_btn = link_knopf("Alle zeigen")
        self.alle_zeigen_btn.setToolTip("Setzt Suche und Filter zurück")
        self.alle_zeigen_btn.clicked.connect(self._filter_zuruecksetzen)

    def _filter_zuruecksetzen(self) -> None:
        for feld in (self.filter_combo, self.filter_bezahlt, self.filter_name):
            feld.blockSignals(True)
        try:
            self.filter_combo.setCurrentIndex(0)
            self.filter_bezahlt.setCurrentIndex(0)
            self.filter_name.clear()
        finally:
            for feld in (self.filter_combo, self.filter_bezahlt, self.filter_name):
                feld.blockSignals(False)
        self.chips.waehlen("alle")
        self._filter_anwenden()
        self.filter_name.setFocus()  # der Knopf ist jetzt gesperrt und verlöre den Fokus

    def filter_setzen(self, auswahl: str) -> None:
        """Sprung aus dem Überblick (siehe UeberblickAnsicht.ziel_gewuenscht): zeigt nur die betroffenen Zeilen.
        Ein vorher gesetzter Filter entfällt, sonst fehlten hier Zeilen, die der Überblick mitgezählt hat."""
        self._filter_zuruecksetzen()
        chip = {"nr": "ohne_nummer", "chip": "chip_fehlt"}.get(auswahl)
        if chip is None and any(t.get("keine_teilnahme") for t in self._teilnehmer_je_zeile):
            chip = "teilnehmende"  # der Überblick zählt „keine Teilnahme“ nicht mit
        if chip is not None:
            self._chips_aktualisieren(chip)
            self.chips.waehlen(chip)
        if auswahl == "geld":
            self.filter_bezahlt.setCurrentText(_NICHT_BEZAHLT)
        self._filter_anwenden()

    def _in_die_liste(self) -> None:
        """Enter oder Pfeil runter in der Suche: auf die markierte Zeile, sonst auf den ersten Treffer."""
        sichtbar = [r for r in range(self.tabelle.rowCount()) if not self.tabelle.isRowHidden(r)]
        if not sichtbar:
            return
        if not self._ausgewaehlte_ids():
            self.tabelle.selectionModel().setCurrentIndex(
                self.tabelle.model().index(sichtbar[0], 0),
                QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
        self.tabelle.setFocus()

    def _knoepfe_aufbauen(self) -> None:
        # Als Attribut (wie vergeben_btn unten), damit die Demoprüfung den Knopf markieren kann.
        self.hinzufuegen_btn = hinzufuegen_btn = QPushButton("Teilnehmer hinzufügen…")
        hinzufuegen_btn.clicked.connect(lambda: self._teilnehmer_hinzufuegen())  # ohne „checked“ als Vorlage

        self.bearbeiten_btn = QPushButton("Bearbeiten…")
        self.bearbeiten_btn.clicked.connect(self._teilnehmer_bearbeiten)
        self.bearbeiten_btn.setEnabled(False)

        # UX-Test 12/2026 (A4, Marco 16.12.2026): zweite Einzeldisziplin desselben Hundes ohne alles neu zu tippen -
        # nur bei Prüfungen nach der neuen PO (Eintrag im Menü ab aktualisieren(), das Datum kann sich ändern).
        self.weitere_disziplin_btn = QPushButton("Weitere Disziplin für diesen Hund…")
        self.weitere_disziplin_btn.setToolTip(
            "Neue Meldung für den markierten Hund: Hundeführer, Hund und Chip-Nr. sind übernommen, "
            "Disziplin/LK und Gegenstand wählst du neu.")
        self.weitere_disziplin_btn.clicked.connect(self._weitere_disziplin)
        self.weitere_disziplin_btn.setEnabled(False)

        self.loeschen_btn = QPushButton("Löschen")
        self.loeschen_btn.clicked.connect(self._teilnehmer_loeschen)
        self.loeschen_btn.setEnabled(False)
        # Nachtest 2 (N15, Marco 04.11.2026): Entf in der Liste wirkt wie „Löschen“ (aus Excel
        # gewohnt) - mit derselben Rückfrage, Vorgabe „Nein“.
        self.loeschen_btn.setToolTip("Tastenkürzel: Entf")
        entf_kuerzel = QShortcut(QKeySequence.Delete, self.tabelle)
        entf_kuerzel.setContext(Qt.WidgetShortcut)
        entf_kuerzel.activated.connect(self._teilnehmer_loeschen)

        # Schnelles Umschalten der Bezahlt-Markierung (z.B. am Anmeldetisch), ohne dafür
        # jedes Mal den kompletten Bearbeiten-Dialog öffnen zu müssen.
        self.bezahlt_btn = WechselKnopf(_BEZAHLT, _DOCH_NICHT_BEZAHLT)
        self.bezahlt_btn.clicked.connect(self._bezahlt_umschalten)
        self.bezahlt_btn.setEnabled(False)

        # Nutzerwunsch (02.10.2026): nicht erschienene Teilnehmer als "keine Teilnahme"
        # markieren - bleiben hier ausgegraut sichtbar, fallen aber aus allen
        # nachgelagerten Prozessen/Wertungen heraus (siehe db.list_teilnehmer). Der Text
        # wechselt je nach Auswahl auf "Teilnahme wiederherstellen" (_auswahl_geaendert).
        self.teilnahme_btn = WechselKnopf(_KEINE_TEILNAHME, _TEILNAHME_WIEDER)
        self.teilnahme_btn.clicked.connect(self._teilnahme_umschalten)
        self.teilnahme_btn.setEnabled(False)

        # Nutzerwunsch (20.09.): Startnummern zweier Teilnehmer direkt tauschen können,
        # statt eine gewünschte, bereits vergebene Nummer erst manuell an anderer Stelle
        # "freimachen" zu müssen.
        self.tauschen_btn = QPushButton("Startnummer tauschen…")
        self.tauschen_btn.clicked.connect(self._startnummer_tauschen)
        self.tauschen_btn.setEnabled(False)

        # UX-Test 02.10.2026, U1: Startnummern für alle ohne Nummer auf einmal vergeben -
        # seit 09.10.2026 bei gesetztem Filter „Prüfung“ nur für diese Prüfung.
        self.vergeben_btn = vergeben_btn = QPushButton("Fehlende Startnummern vergeben…")
        vergeben_btn.clicked.connect(self._fehlende_startnummern_vergeben)

        # Marco 09.10.2026: alle Startnummern auf einmal entfernen (bei gesetztem Filter
        # Art/LK nur die dieser Prüfung), z. B. um sie nach geänderten Bereichen mit
        # "Fehlende Startnummern vergeben…" neu zu vergeben.
        self.zuruecksetzen_btn = QPushButton("Alle Startnummern zurücksetzen…")
        self.zuruecksetzen_btn.clicked.connect(self._alle_startnummern_zuruecksetzen)

        # Nutzerwunsch (20.09., Anmerkung zum Programm): "Teilnehmer müssen wieder einzeln
        # eingegeben werden [...] ist Option möglich, von anderem Termin importieren?" -
        # übernimmt gezielt Stammdaten (nicht Startnummer/Gegenstände/Bezahlt-Status/
        # Ergebnis) aus einem anderen, bereits vorhandenen Termin.
        self._import_btn = import_btn = QPushButton("Aus anderem Termin importieren…")
        import_btn.clicked.connect(self._aus_anderem_termin_importieren)

        # UX-Test 02.10.2026, U10: die Teilnehmerliste (CSV) auch direkt hier einlesen können
        # (Laien suchten sie in der Ansicht "Teilnehmer" bzw. unter "Aus anderem Termin").
        self._liste_btn = liste_btn = QPushButton("CSV-Datei einlesen…")
        # N8 (nach 1.0.40): eindeutig "einlesen" - der Export-Knopf in der Ansicht
        # "Ausdrucke" heißt "Teilnehmerliste als CSV speichern…".
        liste_btn.setToolTip(
            "Eine CSV-Datei mit einer Zeile je Teilnehmer einlesen. Excel-Dateien vorher als CSV "
            "speichern. Den Aufbau zeigt „Meldungen einlesen“."
        )
        liste_btn.clicked.connect(self._teilnehmerliste_importieren)

        # Nutzerwunsch (21.09.): "In Teilnehmerliste Absprung zu Bewertungsbögen erzeugen
        # einfügen?" - Entscheidung (Rückfrage beantwortet): Direkt-Button pro Teilnehmer
        # statt nur eines Links zum Export-Tab, erzeugt sofort den Bewertungsbogen für den
        # ausgewählten Teilnehmer (siehe _bewertungsbogen_exportieren unten).
        self.bewertungsbogen_btn = QPushButton("Bewertungsbogen (PDF)…")
        self.bewertungsbogen_btn.clicked.connect(self._bewertungsbogen_exportieren)
        self.bewertungsbogen_btn.setEnabled(False)

    def _rueckgaengig_aufbauen(self) -> None:
        # Marco 10.11.2026 (UI-Abgleich): Löschen und Startnummern zurücksetzen ließen sich nicht
        # zurücknehmen - eine Ebene „Rückgängig“ (Strg+Z in dieser Ansicht).
        self.rueckgaengig_btn = WechselKnopf("Rückgängig", _LOESCHEN_RUECKGAENGIG)
        self._rueckgaengig = RueckgaengigSpeicher(self.rueckgaengig_btn, _RUECKGAENGIG_GILT_FUER)
        self._loeschung_rueckgaengig_offen = False
        self.rueckgaengig_btn.clicked.connect(self._rueckgaengig_per_klick)
        # Kürzel des Fensters wie Strg+S in „Ergebnisse eintragen“: Es wirkt nur, solange die Ansicht zu sehen ist, aber
        # auch mit dem Fokus in der Seitenleiste, wo er nach einem Knopf oder Fenster liegen kann (UX-Test 24.12.2026).
        rueckgaengig_kuerzel = QShortcut(QKeySequence.Undo, self)
        rueckgaengig_kuerzel.setContext(Qt.WindowShortcut)
        rueckgaengig_kuerzel.setAutoRepeat(False)  # festgehalten beantwortete es sonst gleich die nächste Meldung
        rueckgaengig_kuerzel.activated.connect(self._rueckgaengig_per_taste)
        # Marco 12.11.2026: die Kopien aus „Auto-Sicherung“ ließen sich nirgends nutzen; ein
        # gelöschter Teilnehmer kam nach dem Beenden nicht zurück.
        self.sicherung_holen_btn = QPushButton("Aus Sicherung holen…")
        self.sicherung_holen_btn.setToolTip(
            "Holt gelöschte Teilnehmer aus einer automatischen Kopie des Termins zurück "
            "(Ordner „Auto-Sicherung“).")
        self.sicherung_holen_btn.clicked.connect(self._aus_sicherung_holen)
        if not hasattr(self.conn, "backup"):  # PostgreSQL: dort sichert der Datenbankserver
            self.sicherung_holen_btn.setEnabled(False)
            self.sicherung_holen_btn.setToolTip("Bei PostgreSQL gibt es keine automatischen Kopien des Termins.")
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.setToolTip("Zeigt den Ordner, in dem der Bewertungsbogen gespeichert wird")
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))
        # Rechtsklick auf eine Zeile (Marco 10.11.2026): dieselben Aktionen wie die Knöpfe.
        # A4: „Weitere Disziplin für diesen Hund…“ steht nur nach der neuen PO im Menü (Zusatz über den Knöpfen).
        _kontextmenue_aus_knoepfen(self.tabelle, [
            self.hinzufuegen_btn, None, self.bearbeiten_btn, self.bewertungsbogen_btn, None,
            self.bezahlt_btn, self.teilnahme_btn, self.tauschen_btn, None, self.loeschen_btn,
            self.rueckgaengig_btn,
        ], allgemein=(self.hinzufuegen_btn, self.rueckgaengig_btn), zusatz=self._kontextmenue_zusatz)

    def _kontextmenue_zusatz(self, _index) -> list:
        if not (getattr(self, "_neue_po", False) and self.weitere_disziplin_btn.isEnabled()):
            return []
        return [(self.weitere_disziplin_btn.text(), self._weitere_disziplin)]

    def _layout_aufbauen(self) -> None:
        # Dieselbe Einstellung wie „Darstellung“ → „Zeilen“ (UX-Test 25.12.2026): Dort sucht sie beim Lesen der
        # Liste niemand.
        self.kompakt_btn = QPushButton("Kompakte Zeilen")
        self.kompakt_btn.setCheckable(True)
        self.kompakt_btn.setChecked(zeilen_kompakt())
        self.kompakt_btn.setToolTip("Zeigt mehr Zeilen auf einmal; die Schrift bleibt gleich groß.")
        self.kompakt_btn.clicked.connect(self._kompakt_umgeschaltet)
        # „Fehlende Startnummern vergeben…“ steht am Hinweis dazu; im Menü noch einmal, denn der Hinweis
        # verschwindet, sobald alle eine Nummer haben.
        self.kopf = AnsichtsKopf(
            "Teilnehmer", neben=(self.rueckgaengig_btn,), haupt=self.hinzufuegen_btn,
            mehr=MehrKnopf([
                (self.vergeben_btn.text(), self._fehlende_startnummern_vergeben), self.zuruecksetzen_btn, None,
                self._liste_btn, self._import_btn, self.sicherung_holen_btn, None,
                self.ablageort_btn, None, self.kompakt_btn,
            ], "Weitere Aktionen"))
        self.zeile_mehr = MehrKnopf([
            self.tauschen_btn, self.bewertungsbogen_btn, self.weitere_disziplin_btn, None, self.loeschen_btn])
        self.fuss = FussLeiste(
            "Zeile anklicken, um jemanden zu bearbeiten oder als bezahlt zu markieren. Mehrere mit Strg oder "
            "Umschalt.",
            # „Löschen“ ganz rechts, weit weg von „Bearbeiten…“.
            AktionsLeiste(self.bearbeiten_btn, self.bezahlt_btn, self.teilnahme_btn, self.tauschen_btn,
                          self.zeile_mehr, self.loeschen_btn,
                          bei_platz=(self.loeschen_btn, self.tauschen_btn), mehr=self.zeile_mehr))
        self.fuss.rueckgaengig.connect(self._rueckgaengig_per_klick)
        self.status_label = self.fuss.status_label

        treffer = QWidget()
        treffer_zeile = QHBoxLayout(treffer)
        treffer_zeile.setContentsMargins(0, 0, 0, 0)
        treffer_zeile.addWidget(self.treffer_label)
        treffer_zeile.addWidget(self.alle_zeigen_btn)
        karte = Karte()
        karte.inhalt.addWidget(UmbruchReihe(
            self.filter_name, mit_beschriftung("Prüfung:", self.filter_combo),
            mit_beschriftung("Gebühr:", self.filter_bezahlt), self.chips, treffer, abstand=10))
        karte.inhalt.addWidget(self.tabelle, 1)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.addWidget(self.kopf)
        # Marco 09.10.2026: immer aktueller Hinweis, in welchen Prüfungen noch Teilnehmer
        # ohne Startnummer sind (unabhängig vom Filter, ohne "keine Teilnahme").
        self.startnummern_hinweis = HinweisZeile("fehlt", knopf=self.vergeben_btn)
        layout.addWidget(self.startnummern_hinweis)
        # R14 (Durchsicht 28.11.2026): Hinweis ab dem dritten Hund eines Hundeführers; seit dem
        # Funktionstest 16.12.2026 (V1) in Warnfarbe mit Warndreieck, die Zeilen sind markiert.
        self.hunde_label = UmbruchLabel()  # reiner Text, enthält Namen
        self.hunde_symbol = QLabel()
        self.hunde_zeile = QWidget()
        hunde_layout = QHBoxLayout(self.hunde_zeile)
        hunde_layout.setContentsMargins(0, 0, 0, 0)
        hunde_layout.addWidget(self.hunde_symbol, 0, Qt.AlignTop)
        hunde_layout.addWidget(self.hunde_label, 1)
        self.hunde_zeile.setVisible(False)
        layout.addWidget(self.hunde_zeile)
        layout.addWidget(karte, 1)
        layout.addWidget(self.fuss)
        self._mindesthoehe_setzen()
        zeilen_melder.geaendert.connect(self._zeilen_gewechselt)

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() in (QEvent.FontChange, QEvent.StyleChange) and hasattr(self, "fuss"):
            self._mindesthoehe_setzen()

    def _mindesthoehe_setzen(self) -> None:
        kopf = self.tabelle.horizontalHeader().sizeHint().height()
        self.tabelle.setMinimumHeight(
            kopf + _MINDESTENS_ZEILEN * self.tabelle.itemDelegate().zeilenhoehe(self.tabelle.font()) + 4)

    def _kompakt_umgeschaltet(self, kompakt: bool) -> None:
        zeilen_waehlen("kompakt" if kompakt else "normal")

    def _zeilen_gewechselt(self) -> None:
        """Einstellung „Zeilen“ geändert: Bei „Kompakt“ steht der Vorname neben statt unter dem Nachnamen."""
        self.kompakt_btn.setChecked(zeilen_kompakt())
        self._mindesthoehe_setzen()
        self._spalten_an_inhalt()

    def _ausgewaehlte_ids(self) -> list[int]:
        """IDs aller markierten und sichtbaren Teilnehmer in Tabellenreihenfolge. Durch den
        Filter ausgeblendete Zeilen zählen nicht mit, auch wenn sie noch markiert sind
        (z. B. nach Strg+A) - sonst würden unsichtbare Teilnehmer mit umgeschaltet."""
        ids = []
        for index in sorted(self.tabelle.selectionModel().selectedRows(), key=lambda i: i.row()):
            if self.tabelle.isRowHidden(index.row()):
                continue
            item = self.tabelle.item(index.row(), 0)
            if item is not None:
                ids.append(item.data(Qt.UserRole))
        return ids

    def _ausgewaehlte_id(self) -> int | None:
        """ID des markierten Teilnehmers - None bei keiner oder mehreren markierten Zeilen."""
        ids = self._ausgewaehlte_ids()
        return ids[0] if len(ids) == 1 else None

    def _auswahl_wiederherstellen(self, ids: set[int]) -> None:
        """Markiert nach dem Neuaufbau der Tabelle wieder dieselben Teilnehmer (K7) - vorher
        blieb die Markierung auf der Zeilennummer stehen und sprang nach dem Speichern auf
        einen anderen Teilnehmer, sobald sich die Sortierung verschob."""
        modell = self.tabelle.selectionModel()
        modell.clearSelection()
        erste = True
        for row in range(self.tabelle.rowCount()):
            item = self.tabelle.item(row, 0)
            if item is None or item.data(Qt.UserRole) not in ids:
                continue
            index = self.tabelle.model().index(row, 0)
            if erste:
                modell.setCurrentIndex(index, QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)
                erste = False
            else:
                modell.select(index, QItemSelectionModel.Select | QItemSelectionModel.Rows)

    def _sortierung_gemerkt(self, spalte: int, reihenfolge) -> None:
        """Merkt sich die zuletzt per Spaltenklick gewählte Sortierung, damit
        aktualisieren() sie nach einer Änderung (Speichern, Bezahlt umschalten, ...)
        erneut anwenden kann, statt stillschweigend auf Start-Nr. zurückzuspringen."""
        self._sortierspalte = spalte
        self._sortierreihenfolge = reihenfolge

    def _filter_anwenden(self) -> None:
        """Blendet Zeilen anhand des aktuellen Filters nur aus/ein (setRowHidden) -
        entspricht dem gleichnamigen Filter unter „Ergebnisse eintragen“ (siehe ErgebnisTab).
        Arbeitet über die tatsächliche (ggf. per Spaltenklick sortierte) Zeilenreihenfolge
        der Tabelle statt über die Listenreihenfolge aus der Datenbank - die beiden
        stimmen nach einer Sortierung nicht mehr zwingend überein (siehe _teilnehmer_je_id
        in aktualisieren())."""
        filter_wert = self.filter_combo.currentText()
        bezahlt = self.filter_bezahlt.currentText()
        suche = self.filter_name.text().strip()
        chip = self.chips.wahl()
        gezeigte: list[dict] = []
        for row in range(self.tabelle.rowCount()):
            item = self.tabelle.item(row, 0)
            t = self._teilnehmer_je_id.get(item.data(Qt.UserRole)) if item is not None else None
            if t is None:
                continue
            passt = self._passt(t, suche, chip, bezahlt)
            if passt:
                gezeigte.append(t)
            self.tabelle.setRowHidden(row, not passt)
        gezeigt, gesamt = len(gezeigte), self.tabelle.rowCount()
        self._gezeigt = gezeigt
        if not gesamt:
            treffer = "Noch keine Teilnehmer. Anlegen über „Teilnehmer hinzufügen…“ oder „Meldungen einlesen“."
        elif not gezeigt:
            treffer = self._leer_text(suche, chip, bezahlt)
        else:
            treffer = f"{gezeigt} von {gesamt} gezeigt"
            # Der Überblick zählt fehlende Chip-Nummern je Hund, die Liste zeigt jeden Start.
            if chip == "chip_fehlt" and (hunde := hunde_anzahl(gezeigte, self._hunde_gruppen)) != gezeigt:
                treffer += f" ({hunde} {'Hund' if hunde == 1 else 'Hunde'})"
        self.treffer_label.setText(treffer)
        self.alle_zeigen_btn.setEnabled(
            bool(suche) or filter_wert not in ("Alle", "") or bezahlt != "Alle" or chip not in ("alle", ""))
        self._auswahl_geaendert()  # K7: ausgeblendete Markierungen zählen nicht

    def _passt(self, t: dict, suche: str, chip: str, bezahlt: str) -> bool:
        """Zeigt der Filter diesen Teilnehmer? Der Filter „Prüfung“ gilt immer."""
        pruefung = self.filter_combo.currentText()
        return (
            (pruefung in ("Alle", "") or leistungsklasse_label(t) == pruefung)
            and (str(t["startnummer"] or "") == suche if suche.isdigit()
                 else _name_passt(suche, t["nachname"], t["vorname"], t["rufname_hund"], t["verein"]))
            and (bezahlt == "Alle" or (bezahlt == "Bezahlt") == bool(t["bezahlt"]))
            and (chip != "ohne_nummer" or self._nummer_fehlt(t))
            and (chip != "pruefen" or t["id"] in self._zu_pruefen)
            and (chip != "chip_fehlt" or self._chip_fehlt(t))
            and (chip != "teilnehmende" or not t.get("keine_teilnahme"))
        )

    def _trifft(self, suche: str, chip: str, bezahlt: str) -> bool:
        return any(self._passt(t, suche, chip, bezahlt) for t in self._teilnehmer_je_zeile)

    def _leer_text(self, suche: str, chip: str, bezahlt: str) -> str:
        """Warum die Liste leer ist (UX-Test 24.12.2026: Nach der letzten erledigten Aufgabe stand nur „Kein
        Treffer“ da)."""
        alle = self._teilnehmer_je_zeile
        name, erledigt = _CHIP_ERLEDIGT.get(chip, ("", ""))
        if name and not any(self._passt_chip(t, chip) for t in alle):
            return erledigt
        if bezahlt == _NICHT_BEZAHLT:
            if all(t["bezahlt"] for t in alle):
                return _GEBUEHREN_ERLEDIGT
            name = name or _NICHT_BEZAHLT
        if suche and name and self._trifft(suche, "alle", "Alle"):
            return f"Kein Treffer mehr mit „{name}“. Suche oder Filter ändern."
        return "Kein Treffer. Suche oder Filter ändern."

    def _passt_chip(self, t: dict, chip: str) -> bool:
        return {"ohne_nummer": self._nummer_fehlt, "chip_fehlt": self._chip_fehlt}.get(
            chip, lambda s: s["id"] in self._zu_pruefen)(t)

    def _erledigten_filter_aufheben(self) -> None:
        """Nach dem letzten Treffer eines Aufgaben-Filters (z. B. „Ohne Startnummer“ nach dem Vergeben) wieder die
        Liste zeigen statt einer leeren; Suche und Prüfung bleiben. Nicht beim Suchen, solange der Filter anderswo
        noch trifft (Anmeldetisch mit „Nicht bezahlt“), und nicht bei „Chip-Nr. fehlt“ (Marco 24.12.2026)."""
        suche, chip, bezahlt = self.filter_name.text().strip(), self.chips.wahl(), self.filter_bezahlt.currentText()
        if suche and self._trifft("", chip, bezahlt):
            return
        chip_neu = "alle" if chip in ("ohne_nummer", "pruefen") else chip
        for neu in ((chip_neu, bezahlt), (chip, "Alle"), (chip_neu, "Alle")):
            if neu != (chip, bezahlt) and self._trifft(suche, *neu):
                break
        else:
            return
        weg = ([_CHIP_ERLEDIGT[chip][0]] if neu[0] != chip else []) + ([bezahlt] if neu[1] != bezahlt else [])
        self.chips.waehlen(neu[0])
        self.filter_bezahlt.blockSignals(True)
        try:
            self.filter_bezahlt.setCurrentText(neu[1])
        finally:
            self.filter_bezahlt.blockSignals(False)
        self._filter_anwenden()
        self.treffer_label.setText(f"{self.treffer_label.text()}, Filter "
                                   + " und ".join(f"„{name}“" for name in weg) + " aufgehoben")

    @staticmethod
    def _nummer_fehlt(t: dict) -> bool:
        return t["startnummer"] is None and not t.get("keine_teilnahme")

    @staticmethod
    def _chip_fehlt(t: dict) -> bool:
        return chip_fehlt(t) and not t.get("keine_teilnahme")

    def _chips_aktualisieren(self, gewuenscht: str = "") -> None:
        """Die letzten beiden nur, wenn es solche Zeilen gibt. „Chip-Nr. fehlt“ bleibt nach der letzten ergänzten
        Nummer stehen, solange es gewählt ist, sonst stünde plötzlich die ganze Liste da."""
        alle = self._teilnehmer_je_zeile
        eintraege = [
            ("alle", f"Alle {len(alle)}"),
            ("ohne_nummer", f"Ohne Startnummer {sum(map(self._nummer_fehlt, alle))}"),
            ("pruefen", f"Angaben prüfen {len(self._zu_pruefen)}"),
        ]
        ohne_chip = sum(map(self._chip_fehlt, alle))
        if ohne_chip or "chip_fehlt" in (gewuenscht, self.chips.wahl()):
            eintraege.append(("chip_fehlt", f"Chip-Nr. fehlt {ohne_chip}"))
        teilnehmende = sum(1 for t in alle if not t.get("keine_teilnahme"))
        if teilnehmende < len(alle):
            eintraege.append(("teilnehmende", f"Nur Teilnehmende {teilnehmende}"))
        self.chips.setzen(eintraege)
        for schluessel, tooltip in (
            ("pruefen",
             "Zeilen mit Warndreieck: Chip-Nr. fehlt oder hat nicht 15 Ziffern, oder zu viele Meldungen für einen Hund bzw. Hundeführer"),
            ("chip_fehlt", "Keine Chip-Nr. eingetragen oder nur ein Platzhalter wie „folgt“"),
            ("teilnehmende", "Blendet Meldungen mit „keine Teilnahme“ aus"),
        ):
            if schluessel in dict(eintraege):
                self.chips.chip(schluessel).setToolTip(tooltip)

    @staticmethod
    def _wer(teilnehmer: list[dict]) -> str:
        """„Nr. 7 · Mia Muster mit Bello · Fläche LK 1“ bzw. „3 Teilnehmer: …“ für die Fußleiste; mehrere Starts
        einer Person nennen sie nur einmal."""
        if not teilnehmer:
            return ""
        if len(teilnehmer) > 1:
            je_person: dict[tuple, list[str]] = {}
            for t in teilnehmer:
                je_person.setdefault(_person_schluessel(t), []).append(f"{t['vorname']} {t['nachname']}")
            if len(je_person) == 1:
                return f"{len(teilnehmer)} Starts von {next(iter(je_person.values()))[0]}"
            art = "Teilnehmer" if len(je_person) == len(teilnehmer) else "Starts"
            namen = [n[0] + (f" ({len(n)})" if len(n) > 1 else "") for n in je_person.values()]
            # Nur ein paar Namen: Die Leiste hat zwei Zeilen, und die Meldung dahinter soll zu lesen sein.
            weitere = f" und {len(namen) - 3} weitere" if len(namen) > 3 else ""
            return f"{len(teilnehmer)} {art}: {', '.join(namen[:3])}{weitere}"
        t = teilnehmer[0]
        nummer = f"Nr. {t['startnummer']}" if t["startnummer"] is not None else "Ohne Nr."
        hund = f" mit {t['rufname_hund']}" if t.get("rufname_hund") else ""
        return f"{nummer} · {t['vorname']} {t['nachname']}{hund} · {leistungsklasse_label(t)}"

    def _auswahl_geaendert(self) -> None:
        if self._laedt:  # aktualisieren() leert und setzt die Auswahl; gemeldet wird erst das Ergebnis
            return
        ausgewaehlte = [self._teilnehmer_je_id.get(i) for i in self._ausgewaehlte_ids()]
        ausgewaehlte = [t for t in ausgewaehlte if t is not None]
        hat_auswahl = bool(ausgewaehlte)
        genau_einer = len(ausgewaehlte) == 1
        self.bearbeiten_btn.setEnabled(genau_einer)
        # A4 (Marco 16.12.2026): nach einem Dreikampf ist keine weitere Disziplin zulässig - gesperrt mit Grund.
        dreikampf = genau_einer and ausgewaehlte[0].get("art") == "DK"
        self.weitere_disziplin_btn.setEnabled(genau_einer and not dreikampf)
        # UX-Nachtest 03.10.2026: Löschen wirkt auf alle markierten (N1); bei genau zwei
        # markierten tauscht "Startnummer tauschen…" diese beiden direkt (N2).
        self.loeschen_btn.setEnabled(hat_auswahl)
        self.bezahlt_btn.setEnabled(hat_auswahl)
        self.tauschen_btn.setEnabled(
            (genau_einer and len(self._teilnehmer_je_zeile) > 1) or len(ausgewaehlte) == 2
        )
        nur_einer = "Nur bei genau einem markierten Teilnehmer möglich." if len(ausgewaehlte) > 1 else ""
        self.bearbeiten_btn.setToolTip(nur_einer)
        self.bewertungsbogen_btn.setToolTip(nur_einer)
        self.weitere_disziplin_btn.setToolTip(nur_einer or (
            "Nach einem Dreikampf ist keine weitere Disziplin zulässig (PO)." if dreikampf else
            "Neue Meldung für den markierten Hund: Hundeführer, Hund und Chip-Nr. sind übernommen, "
            "Disziplin/LK und Gegenstand wählst du neu."))
        self.tauschen_btn.setToolTip(
            "Einen Teilnehmer markieren und den Partner wählen – oder genau zwei markieren."
            if len(ausgewaehlte) > 2 else ""
        )
        # Bei Mehrfachmarkierung: "wiederherstellen" nur, wenn ALLE markierten bereits
        # "keine Teilnahme" sind - sonst werden alle markierten als nicht erschienen markiert.
        keine_teilnahme = hat_auswahl and all(t.get("keine_teilnahme") for t in ausgewaehlte)
        self.teilnahme_btn.setEnabled(hat_auswahl)
        self.teilnahme_btn.setText(_TEILNAHME_WIEDER if keine_teilnahme else _KEINE_TEILNAHME)
        alle_bezahlt = hat_auswahl and all(t["bezahlt"] for t in ausgewaehlte)
        self.bezahlt_btn.setText(_DOCH_NICHT_BEZAHLT if alle_bezahlt else _BEZAHLT)
        # Für nicht erschienene Teilnehmer gibt es keinen Bewertungsbogen mehr.
        self.bewertungsbogen_btn.setEnabled(genau_einer and not keine_teilnahme)
        # Bei „Sehr groß“ passt die Anmerkung oft nicht in ihre Spalte (UX-Test 25.12.2026), hier steht sie ganz.
        anmerkung = self._anmerkung_gewaehlt() if genau_einer else ""
        self.fuss.auswahl_setzen(self._wer(ausgewaehlte) + (f" · {anmerkung}" if anmerkung else ""),
                                 sorted(t["id"] for t in ausgewaehlte))

    def _anmerkung_gewaehlt(self) -> str:
        zeilen = [i.row() for i in self.tabelle.selectionModel().selectedRows()
                  if not self.tabelle.isRowHidden(i.row())]
        item = self.tabelle.item(zeilen[0], 7) if zeilen else None
        return item.text() if item is not None else ""

    def _namen_je_startnummer(self, ausser_teilnehmer_id: int | None = None) -> dict[int, str]:
        """Für die Warnmeldung bei doppelt vergebener Startnummer im TeilnehmerDialog -
        wer hat die Nummer bereits (Name statt nur 'ist schon vergeben')."""
        return {
            t["startnummer"]: f"{t['nachname']}, {t['vorname']}"
            for t in list_teilnehmer(self.conn)
            if t["startnummer"] is not None and t["id"] != ausser_teilnehmer_id
        }

    def _dq_stand_merken(self) -> dict[int, list[int]]:
        """Schon bestehende Treffer zu Disqualifikationen vor einer Änderung (für _dq_hinweis_zeigen)."""
        try:
            return bestehende_dq_je_start(self.conn, [t["id"] for t in list_teilnehmer(self.conn)])
        except sqlite3.Error:
            return {}

    def _dq_hinweis_zeigen(self, ids: list[int], bekannt: dict[int, list[int]] | None = None) -> None:
        """Marco 23.12.2026: Gehört ein neuer, geänderter oder wiederhergestellter Start zu einem schon
        disqualifizierten Hund oder Hundeführer, nur ein Hinweis (keine Sperre, keine Übertragung; ab der neuen
        PO). Gespeichert ist da schon alles - ein Lesefehler lässt nur den Hinweis weg."""
        try:
            hinweis = dq_hinweis_neue_starts(self.conn, ids, bekannt)
        except sqlite3.Error:
            return
        if hinweis is not None:
            QMessageBox.warning(self, "Schon disqualifiziert", hinweis)

    def _teilnehmer_hinzufuegen(self, vorlage: dict | None = None) -> None:
        """Legt Teilnehmer an. Nach „Speichern und nächster“ geht ein frisches Fenster auf - neu gebaut, weil
        vergebene Nummern und vorhandene Meldungen sich mit jedem Speichern ändern."""
        zuletzt = ""
        while True:
            gespeichert, weiter = self._teilnehmer_erfassen(vorlage, zuletzt)
            if not weiter:
                return
            zuletzt = f"Gespeichert: {gespeichert}"

    def _teilnehmer_erfassen(self, vorlage: dict | None, zuletzt: str) -> tuple[str, bool]:
        """Ein Durchgang des Fensters: (wer gespeichert wurde, ob noch jemand folgt)."""
        neue_ids: list[int] = []
        dialog = TeilnehmerDialog(
            self,
            **erfassen_argumente(self.conn),
            # Gespeichert wird im Dialog vor dem Schließen - scheitert es, bleiben die
            # Eingaben stehen (Desktop-Prüfung 14.10.2026, Teil 2 Nr. 1).
            speichern=lambda d: neue_ids.append(add_teilnehmer(self.conn, d.ergebnis())),
            vorlage=vorlage,
            mit_naechstem=vorlage is None,
            zuletzt=zuletzt,
        )
        if _ausfuehren(dialog) != QDialog.Accepted:
            return "", False
        self.aktualisieren()
        neue = [t for t in map(self._teilnehmer_je_id.get, neue_ids) if t is not None]
        if neue:
            self._auswahl_wiederherstellen(set(neue_ids))
            self.fuss.melden(f"{self._wer(neue)}: gespeichert.{self._ausgeblendet_hinweis(neue_ids)}")
        self._dq_hinweis_zeigen(neue_ids)
        return self._wer(neue), dialog.naechster

    def _ausgeblendet_hinweis(self, ids: list[int]) -> str:
        """Satz für die Meldung, wenn Suche oder Filter die gerade gespeicherte Zeile verbergen."""
        sichtbar = {self.tabelle.item(row, 0).data(Qt.UserRole) for row in range(self.tabelle.rowCount())
                    if not self.tabelle.isRowHidden(row)}
        verborgen = len(set(ids) - sichtbar)
        if not verborgen:
            return ""
        return f" Suche oder Filter blenden {'die Zeile' if len(ids) == 1 else 'Zeilen davon'} gerade aus."

    def _weitere_disziplin(self) -> None:
        """A4 (Marco 16.12.2026): neue Meldung mit den Personen- und Hundedaten der markierten (Chip inklusive);
        Disziplin/LK und Gegenstand werden neu gewählt."""
        teilnehmer_id = self._ausgewaehlte_id()
        if teilnehmer_id is None or not self.weitere_disziplin_btn.isEnabled():  # z. B. Dreikampf markiert
            return
        vorlage = get_teilnehmer(self.conn, teilnehmer_id)
        if vorlage is None:
            self._geloescht_melden()
            return
        self._teilnehmer_hinzufuegen(vorlage)

    def _geloescht_melden(self, text: str = _EINER_GELOESCHT) -> None:
        """Die Zeile gab es in der Datei nicht mehr (z. B. in einem zweiten Programmfenster gelöscht)."""
        self.aktualisieren()
        self.fuss.melden(text)

    def _je_teilnehmer_setzen(self, teilnehmer: list[dict], setzen) -> list[dict]:
        """Ruft `setzen(id)` je Teilnehmer auf und liefert die, die es noch gab."""
        gesetzt = []
        for t in teilnehmer:
            try:
                setzen(t["id"])
            except TeilnehmerGeloescht:
                continue
            gesetzt.append(t)
        return gesetzt

    def _gesetzt_melden(self, gesetzt: list[dict], text: str, markiert: int) -> None:
        """Meldung nach _je_teilnehmer_setzen; `markiert`: so viele Zeilen waren gewählt."""
        if not gesetzt:
            self._geloescht_melden(_ALLE_GELOESCHT if markiert > 1 else _EINER_GELOESCHT)
            return
        weg = markiert - len(gesetzt)
        self.fuss.melden(f"{self._wer(gesetzt)}: {text}" + (f" {weg} inzwischen gelöscht." if weg else "")
                         + self._ausgeblendet_hinweis([t["id"] for t in gesetzt]))

    def _teilnehmer_bearbeiten(self) -> None:
        teilnehmer_id = self._ausgewaehlte_id()
        if teilnehmer_id is None:
            return
        aktuelle_daten = get_teilnehmer(self.conn, teilnehmer_id)
        if aktuelle_daten is None:
            self._geloescht_melden()
            return
        dialog = TeilnehmerDialog(
            self,
            vorhandener=aktuelle_daten,
            vergebene_nummern=vergebene_startnummern(self.conn, ausser_teilnehmer_id=teilnehmer_id),
            namen_je_startnummer=self._namen_je_startnummer(ausser_teilnehmer_id=teilnehmer_id),
            bereiche=startnummer_bereiche(get_veranstaltung(self.conn)),
            angebotene={p.kuerzel for p in angebotene_pruefungen(get_veranstaltung(self.conn))},
            stichtag=(get_veranstaltung(self.conn) or {}).get("datum"),
            andere_meldungen=[t for t in list_teilnehmer(self.conn) if t["id"] != teilnehmer_id],
            neue_po=neue_po_gilt_fuer_veranstaltung(self.conn),
            hat_ergebnisse=hat_erfasste_ergebnisse(self.conn, teilnehmer_id),
            ergebnis=get_ergebnis(self.conn, teilnehmer_id),
            im_web=im_web_veroeffentlicht(self._pfad),
            speichern=lambda d: update_teilnehmer(self.conn, teilnehmer_id, d.ergebnis()),
        )
        dq_vorher = self._dq_stand_merken()
        if _ausfuehren(dialog) == QDialog.Accepted:
            self.aktualisieren()
            if (neu := self._teilnehmer_je_id.get(teilnehmer_id)) is not None:
                self.fuss.melden(f"{self._wer([neu])}: gespeichert.{self._ausgeblendet_hinweis([teilnehmer_id])}")
            # Nur, wenn Name oder Hund dadurch neu zu einer Disqualifikation passt - auch andersherum: Der geänderte
            # Start ist disqualifiziert, und ein anderer gehört jetzt dazu.
            self._dq_hinweis_zeigen([t["id"] for t in list_teilnehmer(self.conn)], dq_vorher)
        elif get_teilnehmer(self.conn, teilnehmer_id) is None:
            self._geloescht_melden()

    def _startnummer_tauschen(self) -> None:
        ids = self._ausgewaehlte_ids()
        if len(ids) == 2:
            self._zwei_markierte_tauschen(*ids)
            return
        teilnehmer_id = self._ausgewaehlte_id()
        if teilnehmer_id is None:
            return
        aktuell = get_teilnehmer(self.conn, teilnehmer_id)
        if aktuell is None:
            self._geloescht_melden()
            return
        andere = [t for t in list_teilnehmer(self.conn) if t["id"] != teilnehmer_id]
        if not andere:
            return
        dialog = StartnummerTauschenDialog(self, aktuell, andere)
        if _ausfuehren(dialog) == QDialog.Accepted:
            partner_id = dialog.ausgewaehlte_partner_id()
            partner = next((t for t in andere if t["id"] == partner_id), None)
            if partner is not None and aktuell["startnummer"] is None and partner["startnummer"] is None:
                # UX-Test 02.10.2026, U1: vorher schloss der Dialog ohne Wirkung und Hinweis.
                QMessageBox.information(self, "Nichts zu tauschen", _NICHTS_ZU_TAUSCHEN)
                return
            if partner is not None:
                # Der Dialog ist schon die Bestätigung - gefragt wird nur bei verschiedenen
                # Prüfungen (Nachtest 2, N4).
                self._tauschen_nach_rueckfrage(aktuell, partner, immer_fragen=False)

    def _zwei_markierte_tauschen(self, id_a: int, id_b: int) -> None:
        """UX-Nachtest 03.10.2026, N2: beide Personas markierten zum Tauschen zuerst beide
        Teilnehmer - das tauscht jetzt direkt (nach Rückfrage)."""
        a, b = get_teilnehmer(self.conn, id_a), get_teilnehmer(self.conn, id_b)
        if a is None or b is None:
            self._geloescht_melden(_NICHT_GETAUSCHT)
            return
        if a["startnummer"] is None and b["startnummer"] is None:
            QMessageBox.information(self, "Nichts zu tauschen", _NICHTS_ZU_TAUSCHEN)
            return
        self._tauschen_nach_rueckfrage(a, b, immer_fragen=True)

    def _tausch_warnung(self, a: dict, b: dict) -> str | None:
        """Nachtest 2 (N4, Marco 04.11.2026): Warnung, wenn die beiden in verschiedenen
        Prüfungen starten. Nennt die Bereiche, ob eine Nummer danach außerhalb ihres Bereichs
        liegt, und gespeicherte Ergebnisse; None bei gleicher Prüfung."""
        kuerzel = [pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]) for t in (a, b)]
        if kuerzel[0] == kuerzel[1]:
            return None
        bereiche = startnummer_bereiche(get_veranstaltung(self.conn))

        def pruefung(k):
            bereich = bereiche.get(k)
            spanne = f"Bereich {bereich[0]}–{bereich[1]}" if bereich else "kein Bereich festgelegt"
            return f"{_pruefung_bezeichnung(k)}, {spanne}"

        # Außerhalb nur, wo es stimmt (Verifikation B15, siehe db.nummern_ausserhalb_nach_tausch).
        ausserhalb = nummern_ausserhalb_nach_tausch(bereiche, a, b)
        einleitung = "Achtung: Die beiden starten in verschiedenen Prüfungen"
        if ausserhalb == 2:
            einleitung += " – nach dem Tausch liegen beide Nummern außerhalb ihrer Startnummern-Bereiche"
        elif ausserhalb == 1:
            einleitung += " – nach dem Tausch liegt eine Nummer außerhalb ihres Startnummern-Bereichs"
        zeilen = [
            f"{einleitung}:",
            *(f"• {t['nachname']}, {t['vorname']}: {pruefung(k)}" for t, k in zip((a, b), kuerzel)),
        ]
        mit_ergebnis = [f"„{t['nachname']}, {t['vorname']}“" for t in (a, b)
                        if hat_erfasste_ergebnisse(self.conn, t["id"])]
        if mit_ergebnis:
            zeilen.append(
                f"Für {' und '.join(mit_ergebnis)} {'sind' if len(mit_ergebnis) == 1 else 'sind jeweils'} "
                "schon Ergebnisse gespeichert. Sie bleiben beim Teilnehmer, stehen danach aber "
                "unter der neuen Startnummer."
            )
        return "\n".join(zeilen)

    def _tauschen_nach_rueckfrage(self, a: dict, b: dict, *, immer_fragen: bool) -> None:
        """Tauscht nach Rückfrage (Vorgabe „Nein“) und meldet das Ergebnis in der Statuszeile
        (N4). Ohne immer_fragen wird nur bei verschiedenen Prüfungen gefragt, oder wenn ein Gelöschter danach nicht mehr
        mit aktuellem Stand zurückzuholen wäre (Prüfung 25.12.2026)."""
        def beschreibung(t):
            nummer = f"Nr. {t['startnummer']}" if t["startnummer"] is not None else "ohne Nummer"
            return f"„{t['nachname']}, {t['vorname']}“ ({nummer})"

        warnung = "\n\n".join(w for w in (self._tausch_warnung(a, b), self.loeschen_verlust_text()) if w)
        if immer_fragen or warnung:
            frage = f"Startnummern von {beschreibung(a)} und {beschreibung(b)} tauschen?"
            if warnung:
                frage += f"\n\n{warnung}\n\nTrotzdem tauschen?"
            if not _ja_nein(self, "Startnummern tauschen", frage):
                return
        try:
            tausche_startnummern(self.conn, a["id"], b["id"])
        except TeilnehmerGeloescht:
            self._geloescht_melden(_NICHT_GETAUSCHT)
            return
        except sqlite3.IntegrityError as exc:
            _fehler_anzeigen(self, exc)
            return
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        nr_a, nr_b = a["startnummer"], b["startnummer"]
        if nr_a is not None and nr_b is not None:
            meldung = f"Nr. {nr_a} und {nr_b} getauscht."
            beschreibung, zurueck = f"Tauschen von Nr. {nr_a} und {nr_b}", "Beide haben wieder ihre alte Nummer."
        else:
            alt, neu = (a, b) if nr_a is not None else (b, a)
            meldung = (f"Nr. {alt['startnummer']} von {alt['nachname']}, {alt['vorname']} an "
                       f"{neu['nachname']}, {neu['vorname']} übertragen.")
            beschreibung, zurueck = f"Übertragen von Nr. {alt['startnummer']}", "Beide sind wieder wie vorher."
        self._rueckgaengig_merken(beschreibung, lambda: self._tausch_zurueck(
            {a["id"]: nr_b, b["id"]: nr_a}, zurueck))
        self.aktualisieren()
        self.fuss.melden(meldung, rueckgaengig=True)

    def _tausch_zurueck(self, nummern: dict[int, int | None], meldung: str) -> str:
        """Tauscht zurück, wenn beide noch die Nummer haben, die ihnen der Tausch gab (`nummern`)."""
        jetzt = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn) if t["id"] in nummern}
        if jetzt != nummern:
            return "Nichts geändert: Die Startnummern der beiden sind inzwischen andere."
        try:
            tausche_startnummern(self.conn, *nummern)
        except TeilnehmerGeloescht:
            return "Nichts geändert: Einer der beiden wurde inzwischen gelöscht."
        return meldung

    def _gefilterte_pruefung(self) -> tuple[str | None, str | None]:
        """(Kürzel, Bezeichnung) der im Filter „Prüfung“ gewählten Prüfung oder (None, None)
        bei "Alle" - schränkt Zurücksetzen und Vergabe ein (Marco 09.10.2026). Die
        Zuordnung läuft über die feste Prüfungsliste; passt keine Prüfung, kommt
        (None, Filtertext) zurück und die Aufrufer brechen ab, statt still auf "Alle"
        auszuweichen (Verifikation A)."""
        filter_wert = self.filter_combo.currentText()
        if filter_wert in ("Alle", ""):
            return None, None
        pruefung = pruefung_nach_bezeichnung(filter_wert)
        return (pruefung.kuerzel if pruefung is not None else None), filter_wert

    def _gefilterte_pruefung_oder_meldung(self) -> tuple[str | None, str | None] | None:
        pruefung, bezeichnung = self._gefilterte_pruefung()
        if bezeichnung and pruefung is None:
            QMessageBox.warning(
                self, "Unbekannte Prüfung",
                f"Zum Filter „{bezeichnung}“ gehört keine bekannte Prüfung. Bitte den Filter "
                "„Prüfung“ auf „Alle“ oder eine andere Prüfung stellen.",
            )
            return None
        return pruefung, bezeichnung

    def _startnummern_hinweis_aktualisieren(self) -> None:
        fehlend = [
            f"{_pruefung_bezeichnung(kuerzel)} ({anzahl})"
            for kuerzel, anzahl in fehlende_startnummern_je_pruefung(self.conn)
        ]
        self.startnummern_hinweis.setzen(f"Ohne Startnummer: {', '.join(fehlend)}" if fehlend else "")
        # PO2 (neue PO 6.1): ab dem 01.01.2027 ein Dreikampf oder bis zu zwei Einzeldisziplinen je Hund
        # (list_teilnehmer liefert art und disziplin mit).
        hinweis = hunde_hinweis([t for t in self._teilnehmer_je_zeile if not t.get("keine_teilnahme")],
                                neue_po=self._neue_po)
        if hinweis is not None:
            # V1: die betroffenen Zeilen sind in der Liste markiert - das sagt der Hinweis dazu.
            hinweis += " Die betroffenen Zeilen sind mit einem Warndreieck markiert (Hund bzw. Name)."
        self.hunde_label.setText(hinweis or "")
        # Farbe bei jedem Aktualisieren neu, damit sie nach einem Wechsel des Erscheinungsbilds stimmt.
        self.hunde_label.setStyleSheet(f"color: {_farbe('warnung').name()}; font-weight: bold;")
        groesse = self.hunde_label.fontMetrics().height()
        self.hunde_symbol.setPixmap(symbol("alert-triangle", "warnung").pixmap(groesse, groesse))
        self.hunde_zeile.setVisible(hinweis is not None)

    def _fehlende_startnummern_vergeben(self) -> None:
        filter_pruefung = self._gefilterte_pruefung_oder_meldung()
        if filter_pruefung is None:
            return
        ohne_bereiche = not self._hat_bereiche()
        vergabe = _fehlende_startnummern_vergeben_mit_meldung(self, self.conn, *filter_pruefung)
        self._nach_vergabe(vergabe)
        if vergabe is None and ohne_bereiche and self._hat_bereiche():  # gerade festgelegt, Rückfrage mit „Nein“
            self.fuss.melden("Startnummern-Bereiche gespeichert, noch keine Nummern vergeben.")

    def _hat_bereiche(self) -> bool:
        return bool(startnummer_bereiche(get_veranstaltung(self.conn)))

    def _nach_vergabe(self, vergabe) -> None:
        """Lädt neu und bietet nach einer Vergabe (db.StartnummernVergabe oder None) „Rückgängig“ an."""
        nummern = {t["id"]: nummer for t, nummer in vergabe.vergeben} if vergabe is not None else {}
        if not nummern:
            self.aktualisieren()
            return
        zahl = _startnummern_zahl(len(nummern))
        ergebnisse = self._ergebnisse_zu(nummern)
        self._rueckgaengig_merken(f"Vergeben von {zahl}", lambda: self._vergabe_zurueck(nummern, ergebnisse))
        self._vergabe = nummern, ergebnisse
        self.aktualisieren()
        self.fuss.melden(f"{zahl} vergeben.", rueckgaengig=True)

    def _ergebnisse_zu(self, ids) -> dict:
        ergebnisse = ergebnisse_je_teilnehmer(self.conn)
        return {i: ergebnisse[i] for i in ids if i in ergebnisse}

    def _vergabe_hindernis(self, nummern: dict[int, int], ergebnisse: dict) -> str:
        """Warum sich das Vergeben nicht mehr zurücknehmen lässt; "" = es geht. Mit Ergebnissen verlöre ein schon
        gewerteter Start seine Nummer."""
        jetzt = {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}
        if any(jetzt.get(i) != nummer for i, nummer in nummern.items()):
            return "Die vergebenen Startnummern wurden seither geändert."
        if self._ergebnisse_zu(nummern) != ergebnisse:
            return "Zu den vergebenen Startnummern sind seither Ergebnisse eingetragen."
        return ""

    def _vergabe_zurueck(self, nummern: dict[int, int], ergebnisse: dict) -> str:
        grund = self._vergabe_hindernis(nummern, ergebnisse)
        zahl = 0 if grund else startnummern_entfernen(self.conn, nummern)
        if not zahl:
            return f"Keine Startnummer entfernt. {grund}".strip()
        return f"{_startnummern_zahl(zahl)} entfernt."

    def _rueckgaengig_abgleichen(self) -> None:
        """Nimmt „Rückgängig“ nach Vergeben, Tauschen und Zurücksetzen weg, sobald danach etwas anderes geändert wurde
        (UX-Test 25.12.2026). Verglichen wird der Stand (_stand), nicht die Aktion: So zählt eine Änderung auch aus
        einer anderen Ansicht, dem Web oder einem zweiten Programmfenster. Ergebnisse zählen nur nach dem Vergeben
        (_vergabe_hindernis).
        Ein Löschen bleibt dagegen zurücknehmbar, bis ein neuer Schritt es ersetzt (Prüfung 25.12.2026): Wer in keiner
        Sicherung steht, wäre sonst nach „Bezahlt“ bei jemand anderem endgültig weg."""
        if not self._rueckgaengig.gemerkt():
            return
        if self._loeschung_rueckgaengig_offen:
            self._loeschen_abgleichen()
        elif self._vergabe is not None and (grund := self._vergabe_hindernis(*self._vergabe)):
            self._rueckgaengig_verwerfen(f"Das Vergeben lässt sich nicht mehr zurücknehmen. {grund}")
        elif self._stand_nach_schritt == _STAND_UNBEKANNT:
            self._rueckgaengig_verwerfen(f"Das {self._rueckgaengig.gemerkt()} lässt sich nicht zurücknehmen, weil die "
                                         "Datei gleich danach kurz gesperrt war.")
        elif self._danach_geaendert():
            self._rueckgaengig_verwerfen(f"Das {self._rueckgaengig.gemerkt()} lässt sich nicht mehr zurücknehmen, weil "
                                         "danach etwas anderes geändert wurde.")

    def _loeschen_abgleichen(self) -> None:
        """Nach einem Löschen: Wer schon wieder da ist („Aus Sicherung holen…“), fällt weg. Wurde danach etwas anderes
        geändert, sagt der Hinweis am Knopf, dass es bleibt."""
        da = {t["id"] for t in list_teilnehmer(self.conn)}
        offen = [s for s in self._geloeschte if s["teilnehmer"]["id"] not in da]
        if self._geloeschte and not offen:
            self._rueckgaengig_verwerfen("Die gelöschten Teilnehmer sind schon wieder da.")
            return
        if len(offen) != len(self._geloeschte):
            self._loeschen_merken(offen, self._stand_nach_schritt)
        self._rueckgaengig.hinweis_setzen(_SPAETERES_BLEIBT if self._danach_geaendert() else "")

    def _danach_geaendert(self) -> bool:
        return self._stand_nach_schritt != self._stand()

    def _stand(self) -> tuple[list[dict], dict]:
        """Was in dieser Ansicht als Änderung zählt: die Teilnehmer und die Veranstaltungsdaten, nicht die Ergebnisse
        (die haben ihr eigenes „Rückgängig“)."""
        termin = get_veranstaltung(self.conn) or {}
        return list_teilnehmer(self.conn), {k: v for k, v in termin.items() if k not in _TERMIN_NEBENBEI}

    def _rueckgaengig_verwerfen(self, grund: str) -> None:
        self._rueckgaengig.verwerfen(grund)
        self._vergabe, self._loeschung_rueckgaengig_offen, self._geloeschte = None, False, []
        self._stand_nach_schritt = None
        if not self.fuss.rueckgaengig_knopf.isHidden():
            self.fuss.meldung_weg()

    def _alle_startnummern_zuruecksetzen(self) -> None:
        filter_pruefung = self._gefilterte_pruefung_oder_meldung()
        if filter_pruefung is None:
            return
        pruefung, bezeichnung = filter_pruefung
        betroffen = [
            t for t in self._teilnehmer_je_id.values()
            if t["startnummer"] is not None
            and (pruefung is None or pruefungs_kuerzel(t["art"], t["stufe"], t["disziplin"]) == pruefung)
        ]
        anzahl = len(betroffen)
        wo = f" in „{bezeichnung}“" if bezeichnung else ""
        if not anzahl:
            QMessageBox.information(
                self, "Startnummern zurücksetzen", f"Es ist noch keine Startnummer{wo} vergeben."
            )
            return
        wer = f"der Teilnehmer in „{bezeichnung}“" if bezeichnung else "ALLER Teilnehmer"
        # Nachtest 2 (N13, Marco 04.11.2026): vorhandene Ergebnisse ausdrücklich nennen. Ob der
        # Termin im Web veröffentlicht ist, weiß die Termin-Datei nicht (die Veröffentlichung
        # lädt eine Kopie hoch) - der Web-Satz gilt deshalb nur „falls“.
        mit_ergebnis = sum(1 for t in betroffen if hat_erfasste_ergebnisse(self.conn, t["id"]))
        ergebnis_satz = (
            f"{mit_ergebnis} von ihnen {'hat' if mit_ergebnis == 1 else 'haben'} schon "
            "gespeicherte Ergebnisse. Die Ergebnisse bleiben beim Teilnehmer, stehen danach "
            "aber ohne Startnummer da.\n\n"
            if mit_ergebnis else ""
        )
        verlust = f"{verlust}\n\n" if (verlust := self.loeschen_verlust_text()) else ""
        if not _ja_nein(
            self, "Startnummern zurücksetzen",
            f"Die Startnummern {wer} ({anzahl}) werden entfernt. Neu vergeben "
            "kannst du sie danach mit „Fehlende Startnummern vergeben…“.\n\n"
            f"{ergebnis_satz}{verlust}"
            "Die Reihenfolge im Zeitplan richtet sich nach den Startnummern. Nur falls der "
            "Termin schon im Web veröffentlicht ist: Dort erfasste Ergebnisse werden beim "
            "Zurückholen über die Startnummer zugeordnet - dann nicht mehr umnummerieren, außer "
            "du holst die Ergebnisse vorher und veröffentlichst danach neu.\n\n"
            "Fortfahren?",
        ):
            return
        vorher = {t["id"]: t["startnummer"] for t in betroffen}
        try:
            entfernt = startnummern_zuruecksetzen(self.conn, pruefung)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
            return
        self._rueckgaengig_merken(
            f"Zurücksetzen von {entfernt} Startnummer(n)",
            lambda: self._nummern_zurueckholen(vorher))
        self.aktualisieren()
        self.fuss.melden(f"{entfernt} Startnummer(n){wo} zurückgesetzt.", rueckgaengig=True)

    def _nummern_zurueckholen(self, vorher: dict[int, int]) -> str:
        zahl = startnummern_wiederherstellen(self.conn, vorher)
        return _nummern_zurueck_text(vorher, {t["id"]: t["startnummer"] for t in list_teilnehmer(self.conn)}, zahl)

    def _teilnehmerliste_importieren(self) -> None:
        self._nach_vergabe(_teilnehmerliste_importieren(self, self.conn))

    def _aus_anderem_termin_importieren(self) -> None:
        dialog = TerminImportDialog(self, self._pfad)
        try:
            if _ausfuehren(dialog) == QDialog.Accepted:
                quelle = dialog.quelle_conn()
                ausgewaehlt = dialog.ausgewaehlte_ids()
                if quelle is None:
                    # Rückfallebene: Der Dialog sperrt OK bereits, wenn die Quelle nicht
                    # gelesen werden konnte - statt kommentarlos abzubrechen, trotzdem
                    # informieren.
                    QMessageBox.warning(
                        self, "Import nicht möglich",
                        "Die gewählte Quell-Termin-Datei konnte nicht geöffnet werden."
                    )
                elif ausgewaehlt:
                    vorher = _teilnehmerzahl(self.conn)
                    vorher_ohne = _ohne_startnummer_ids(self.conn)
                    nicht_uebernommen: list[str] = []
                    try:
                        # Vor dem Import lesen: so gilt ein Lesefehler hier noch als Abbruch.
                        uebernommen = [t for t in (get_teilnehmer(quelle, i) for i in ausgewaehlt) if t is not None]
                        anzahl = importiere_teilnehmer_stammdaten(
                            quelle, self.conn, ausgewaehlt, fehler=nicht_uebernommen)
                    except sqlite3.Error as exc:
                        # Lese- oder Schreibfehler mitten im Import: bereits übernommene
                        # Teilnehmer bleiben (Commit je Teilnehmer) und sind nach dem
                        # Aktualisieren sichtbar.
                        self.aktualisieren()
                        _import_db_fehler_melden(
                            self, exc, self.conn, vorher,
                            einleitung="Der Import aus dem anderen Termin wurde abgebrochen.",
                        )
                        return
                    self.aktualisieren()
                    # Teil 1 Nr. 6 (Marcos Entscheidung): übernehmen, aber auf hier nicht
                    # angebotene Prüfungen hinweisen.
                    try:
                        fremde = nicht_angebotene(self.conn, uebernommen)
                    except sqlite3.Error:
                        fremde = []  # nur der Hinweis entfällt, der Import ist gespeichert
                    # B2 (UX-Test 12/2026): Zählzeile und Namen wie bei den übrigen Importen.
                    einleitung = (f"{_anzahl(len(ausgewaehlt), 'Meldung', 'Meldungen')} gewählt, "
                                  f"{_anzahl(anzahl, 'Meldung', 'Meldungen')} angelegt.")
                    # UX-Test 24.12.2026: schon Gemeldete werden weiter angelegt, aber genannt wie bei den anderen Importen.
                    hunde_abschnitte = _hunde_hinweise_nach_import(self.conn, anzahl)
                    abschnitte = [
                        ("Angelegt:", _neue_meldungen_text(self.conn, anzahl)),
                        (f"{len(fremde)} Teilnehmer in hier nicht angebotenen Prüfungen – bitte die "
                         "Leistungsklasse anpassen („Bearbeiten…“) oder die Prüfung in den "
                         "Veranstaltungsdaten anbieten:",
                         [f"{t['nachname']}, {t['vorname']} – {leistungsklasse_label(t)}" for t in fremde]),
                        *hunde_abschnitte,
                        _hundefuehrer_abschnitt(self.conn, anzahl),
                        _dq_abschnitt(self.conn, anzahl),
                    ]
                    if nicht_uebernommen:
                        abschnitte.append((f"{len(nicht_uebernommen)} Teilnehmer nicht übernommen:", nicht_uebernommen))
                    abschnitte.append(("Hinweis:", _chip_hinweise(self.conn, anzahl)))
                    _letzten_import_zeigen(self, _meldungstext_voll(einleitung, abschnitte))
                    doppelt = _nennt_doppelmeldung(hunde_abschnitte)
                    frage = _startnummern_nach_import_anbieten(self, self.conn, vorher_ohne, doppelt) if anzahl else ""
                    gewaehlt = _meldung_mit_listen(self, "Import abgeschlossen", einleitung, abschnitte,
                                                   warnung=any(eintraege for _titel, eintraege in hunde_abschnitte),
                                                   startnummern=frage,
                                                   erst_klaeren=doppelt or bool(self.loeschen_verlust_text()))
                    if gewaehlt == "vergeben":
                        self._nach_vergabe(_fehlende_startnummern_vergeben_mit_meldung(
                            self, self.conn, verlust_geklaert=True))
        finally:
            # Die zweite, nur für den Import geöffnete Verbindung muss in jedem Fall
            # geschlossen werden - unabhängig davon, ob der Dialog akzeptiert oder
            # abgebrochen wurde.
            dialog.schliesse_quelle()

    def _bewertungsbogen_exportieren(self) -> None:
        """Erzeugt den Bewertungsbogen für genau den ausgewählten Teilnehmer (Nutzerwunsch
        21.09., siehe bewertungsbogen_btn oben) - nutzt dieselbe Kernfunktion
        (pdf_export.erstelle_bewertungsbogen_pdf) wie der bisherige Weg über die Ansicht
        „Ausdrucke“ (dort weiterhin als Sammel-Export für alle Teilnehmer vorhanden)."""
        teilnehmer_id = self._ausgewaehlte_id()
        if teilnehmer_id is None:
            return
        _bewertungsbogen_fuer_teilnehmer(self, self.conn, self._ablageort, self.status_label, teilnehmer_id)

    def _teilnehmer_loeschen(self) -> None:
        # K7-Verifikation: Namen aus den IDs statt aus currentRow() - bei Mehrfachmarkierung
        # (Strg-Klick) kann die aktuelle Zeile eine andere sein als die markierte.
        # UX-Nachtest 03.10.2026, N1: alle markierten auf einmal, mit EINER Rückfrage.
        teilnehmer = [t for t in (self._teilnehmer_je_id.get(i) for i in self._ausgewaehlte_ids()) if t is not None]
        if not teilnehmer:
            return
        # UX-Test 12/2026 (B3, Marco 16.12.2026): Startnummer, Name, Hund und Prüfung nennen; „unwiderruflich“
        # stimmte nicht (Rückgängig, Sicherung vor dem Löschen).
        namen = [self._loesch_zeile(t) for t in teilnehmer]
        liste = "\n".join(namen[:15]) + (f"\n… und {len(namen) - 15} weitere" if len(namen) > 15 else "")
        if len(namen) == 1:
            frage = "Diesen Teilnehmer inklusive erfasstem Ergebnis löschen?"
        else:
            frage = f"Diese {len(namen)} Teilnehmer inklusive erfasster Ergebnisse löschen?"
        # UX-Test 24.12.2026: „die zuletzt gelöschten Meldungen“ ließ erwarten, dass auch frühere Löschungen
        # zurückkommen; es ist immer nur der letzte Schritt.
        frage += (f"\n\n{liste}\n\n„Rückgängig“ (Strg+Z) holt nur das letzte Löschen zurück, und nur bis du "
                  "Startnummern vergibst, tauschst oder zurücksetzt, das Programm beendest oder den Termin wechselst.")
        frage += self._offene_ergebnisse_text(teilnehmer) + self._frueher_geloescht_text()
        # Desktop-Prüfung 14.10.2026 (Teil 1 Nr. 3): Vorgabe „Nein“ - sonst löschte
        # Strg+A, „Löschen“, Enter alle sichtbaren Teilnehmer.
        if _ja_nein(self, "Teilnehmer löschen", frage):
            if _sicherung_vor_loeschen_lesen():
                # Schalter im Menü „Einstellungen“ (Marco 12.11.2026): Kopie des Termins vor dem
                # Löschen; das Hauptfenster legt sie nur im echten Programmlauf an.
                sichern = getattr(self.window(), "auto_sicherung_anlegen", None)
                if sichern is not None:
                    sichern(vor_loeschen=True)
            geloescht: list = []  # gesichert, bevor gelöscht wird - auch bei einem Abbruch mittendrin
            schon_weg = 0
            try:
                for t in teilnehmer:
                    sicherung = teilnehmer_sichern(self.conn, t["id"])
                    delete_teilnehmer(self.conn, t["id"])
                    if sicherung:
                        geloescht.append(sicherung)
                    else:
                        schon_weg += 1
            except sqlite3.Error as exc:
                _db_fehler_anzeigen(self, exc, "Nicht alle Teilnehmer konnten gelöscht werden.")
            if geloescht:
                self._loeschen_merken(geloescht)
                desktop_container.belege_geaendert()
            self.aktualisieren()
            if geloescht:
                self.fuss.melden(f"{self._wer([s['teilnehmer'] for s in geloescht])}: gelöscht."
                                 + (f" {schon_weg} schon vorher gelöscht." if schon_weg else ""), rueckgaengig=True)
            elif schon_weg:
                self.fuss.melden(_ALLE_GELOESCHT if schon_weg > 1 else _EINER_GELOESCHT)

    def _loeschen_merken(self, sicherungen: list[dict], stand: tuple | None = None) -> None:
        """`stand`: der Stand gleich nach dem Löschen, wenn es nicht eben erst war."""
        self._rueckgaengig_merken(
            f"Löschen von {len(sicherungen)} Teilnehmer(n)" if len(sicherungen) > 1
            else f"Löschen von „{sicherungen[0]['teilnehmer']['nachname']}“",
            lambda: self._teilnehmer_zurueckholen(sicherungen, eigener_stand=True), loeschung=True, geloeschte=sicherungen, stand=stand)

    def _offene_ergebnisse_text(self, teilnehmer: list[dict]) -> str:
        """Satz für die Löschfrage zu Eingaben, die unter „Ergebnisse eintragen“ noch nicht gespeichert sind: Sobald
        dort gespeichert oder neu geladen wird, sind sie weg, und „Rückgängig“ kennt sie nicht (Prüfung 25.12.2026)."""
        ergebnisse = getattr(self.window(), "ergebnis_tab", None)
        offen = [t for t in teilnehmer if ergebnisse is not None and ergebnisse.offen_bei(t["id"])]
        if not offen:
            return ""
        namen = ", ".join(t["nachname"] for t in offen[:5]) + (f" und {len(offen) - 5} weitere" if len(offen) > 5 else "")
        return (f"\n\nNoch nicht gespeicherte Eingaben unter „Ergebnisse eintragen“ ({namen}) können dabei verloren "
                "gehen. „Rückgängig“ holt nur Gespeichertes sicher zurück.")

    def loeschen_verlust_text(self, danach: str = "danach") -> str:
        """Für die Rückfrage vor Tauschen, Vergeben und Zurücksetzen: wen „Löschen rückgängig“ danach nicht mehr
        zurückholt. "" = nichts offen, oder eine Sicherung hat alle mit aktuellem Stand (Prüfung 25.12.2026)."""
        if not self.loeschung_noch_rueckgaengig() or self._in_sicherung(self._geloeschte) == "aktuell":
            return ""
        return self._frueher_geloescht_text(danach).strip()

    def _frueher_geloescht_text(self, danach: str = "danach") -> str:
        """Satz für die Frage vor dem Löschen und vor neuen Startnummern, wenn davor schon etwas gelöscht wurde, das
        „Rückgängig“ danach nicht mehr zurückholt. „Aus Sicherung holen…“ nennt er nur, wenn dort alle zu
        finden sind, und sagt dazu, wenn die Kopie einen älteren Stand hat."""
        frueher = self.geloeschte_meldungen()
        if not frueher:
            return ""
        wer = self._loesch_zeile(frueher[0]) if len(frueher) == 1 else f"{len(frueher)} Teilnehmer"
        mehrere = len(frueher) > 1
        text = (f"\n\nDavor hast du schon gelöscht: {wer}. „Rückgängig“ holt "
                f"{'sie' if mehrere else 'diese Meldung'} {danach} nicht mehr zurück")
        in_sicherung = self._in_sicherung(self._geloeschte)
        if in_sicherung == "aktuell":
            return text + ", nur noch „Aus Sicherung holen…“ (unter „Weitere Aktionen“)."
        if in_sicherung == "aelter":
            return (text + ". „Aus Sicherung holen…“ (unter „Weitere Aktionen“) kennt nur einen älteren Stand, "
                    "spätere Änderungen fehlen dort.")
        return text + f", {'sie bleiben' if mehrere else 'sie bleibt'} dann gelöscht."

    def _kopien(self) -> list:
        """Automatische Kopien, die „Aus Sicherung holen…“ anbietet, neueste zuerst. Schalter „Vor dem Löschen eine
        Sicherung anlegen“ an: nur die Kopien vor dem Löschen; aus: nur die normalen (Marco 12.11.2026). Dazu immer die vor dem
        Überschreiben durch „Sicherung wiederherstellen…“ (28.12.2026)."""
        loeschkopien = _sicherung_vor_loeschen_lesen()
        return [k for k in (auto_sicherungen_zu_termin(self._pfad, auch_ersetzte=True) if self._pfad else [])
                if ist_ersetzt_kopie(k[0]) or ist_loeschen_kopie(k[0]) == loeschkopien]

    def _in_sicherung(self, geloeschte: list[dict]) -> str:
        """Stehen alle (Sicherungen aus teilnehmer_sichern) in Kopien, die auch nach der nächsten noch da sind? (Die
        älteste fällt dann weg.) „aktuell“ = jeder mit genau dem Stand beim Löschen, samt Ergebnis, „aelter“ = alle,
        aber nicht jeder aktuell, "" = nicht alle."""
        behalten = AUTO_SICHERUNG_LOESCHEN_BEHALTEN if _sicherung_vor_loeschen_lesen() else AUTO_SICHERUNG_BEHALTEN
        nicht_aktuell = {s["teilnehmer"]["id"]: s for s in geloeschte}
        aelter: set[int] = set()
        # Die vor dem Überschreiben zählen nicht mit: Sie werden für sich aufgeräumt.
        for pfad, _zeit in [k for k in self._kopien() if not ist_ersetzt_kopie(k[0])][:behalten - 1]:
            try:
                with closing(termin_lesend_pruefen(pfad, ohne_fremdobjekte=True)) as kopie:
                    stand = {i: teilnehmer_sichern(kopie, i) for i in nicht_aktuell}
            except (sqlite3.Error, OSError, ValueError):
                continue  # diese Kopie zählt nicht
            for i, dort in stand.items():
                if _gleicher_stand(dort, nicht_aktuell[i]):
                    del nicht_aktuell[i]
                elif dort is not None and dort["teilnehmer"]["nachname"] == nicht_aktuell[i]["teilnehmer"]["nachname"]:
                    aelter.add(i)
            if not nicht_aktuell:
                return "aktuell"
        return "aelter" if nicht_aktuell.keys() <= aelter else ""

    @staticmethod
    def _loesch_zeile(t: dict) -> str:
        """B3: „Nr. 5: Muster, Max mit Bello (Fläche LK 1)“ für die Löschrückfrage."""
        nummer = f"Nr. {t['startnummer']}" if t.get("startnummer") is not None else "ohne Nr."
        hund = (t.get("rufname_hund") or "").strip()
        return (f"{nummer}: {t['nachname']}, {t['vorname']}" + (f" mit {hund}" if hund else "")
                + f" ({leistungsklasse_label(t)})")

    def _aus_sicherung_holen(self) -> None:
        """Holt gelöschte Teilnehmer aus einer automatischen Kopie zurück (Marco 12.11.2026):
        gleiche ID, mit Ergebnis; ist die Startnummer inzwischen vergeben, ohne Nummer."""
        dialog = SicherungTeilnehmerDialog(self, self.conn, self._kopien(),
                                           loeschkopien=_sicherung_vor_loeschen_lesen())
        try:
            if _ausfuehren(dialog) != QDialog.Accepted:
                return
            quelle = dialog.quelle_conn()
            ids = dialog.ausgewaehlte_ids()
            if quelle is None or not ids:
                return
            # Ohne den gemerkten Bericht aus dem Web: Er beschreibt ein Holen von damals und war seither zu sehen.
            sicherungen = [{k: w for k, w in s.items() if k != "web_berichte"}
                           for s in (teilnehmer_sichern(quelle, i) for i in ids) if s]
            if not self._aelteren_stand_holen(sicherungen):
                return
            vorhanden = {t["id"] for t in list_teilnehmer(self.conn)}
            try:
                meldung = self._teilnehmer_zurueckholen(sicherungen, neue_id=True)
            except sqlite3.Error as exc:
                _db_fehler_anzeigen(self, exc, "Die Teilnehmer ließen sich nicht zurückholen.")
                return
        finally:
            dialog.schliesse_quelle()
        self.aktualisieren()
        self.status_label.setText(f"Aus Sicherung geholt: {meldung}")
        # Nicht bei „Rückgängig“: das stellt nur den Stand vor dem Löschen wieder her.
        self._dq_hinweis_zeigen([t["id"] for t in list_teilnehmer(self.conn) if t["id"] not in vorhanden])

    def _aelteren_stand_holen(self, sicherungen: list[dict]) -> bool:
        """Fragt, wenn die gewählte Kopie einen anderen Stand hat als „Löschen rückgängig“: Danach wäre der Stand beim
        Löschen, z. B. mit den letzten Punkten, verloren (Prüfung 25.12.2026). False = nichts holen."""
        if not self.loeschung_noch_rueckgaengig():
            return True
        beim_loeschen = {s["teilnehmer"]["id"]: s for s in self._geloeschte}
        aelter = [beim_loeschen[i]["teilnehmer"] for s in sicherungen
                  if (i := s["teilnehmer"]["id"]) in beim_loeschen and not _gleicher_stand(s, beim_loeschen[i])]
        if not aelter:
            return True
        zeilen = [self._loesch_zeile(t) for t in aelter[:15]]
        if len(aelter) > 15:
            zeilen.append(f"… und {len(aelter) - 15} weitere")
        return _ja_nein(
            self, "Aus Sicherung holen",
            "In der gewählten Kopie fehlen spätere Änderungen, z. B. Punkte, bei:\n\n" + "\n".join(zeilen)
            + f"\n\nMit „{_LOESCHEN_RUECKGAENGIG}“ (Strg+Z) kommt der letzte Stand zurück, nach dem Holen aus der "
              "Sicherung geht das nicht mehr.\n\nTrotzdem den älteren Stand holen?")

    def _rueckgaengig_merken(self, beschreibung: str, aktion, loeschung: bool = False,
                             geloeschte: list[dict] | None = None, stand: tuple | None = None) -> None:
        """Merkt die letzte rückgängig zu machende Aktion (eine Ebene, Marco 10.11.2026); bei einem Löschen
        `geloeschte` = ihre Sicherungen aus teilnehmer_sichern (für die Rückfrage beim Beenden, B9d). Gleich nach dem
        Speichern aufrufen: Jede Abweichung von diesem Stand gilt als spätere Änderung (_rueckgaengig_abgleichen)."""
        self._rueckgaengig.merken(beschreibung, aktion, _LOESCHEN_RUECKGAENGIG if loeschung else "")
        self._loeschung_rueckgaengig_offen = loeschung
        self._geloeschte = list(geloeschte or [])
        self._vergabe = None
        self._stand_nach_schritt = _STAND_UNBEKANNT if stand is None else stand
        if stand is None:
            with suppress(sqlite3.Error):  # Datei gerade gesperrt: Ein Löschen bleibt trotzdem zurücknehmbar
                self._stand_nach_schritt = self._stand()

    def loeschung_noch_rueckgaengig(self) -> bool:
        """True, solange die gemerkte Aktion ein Löschen ist (das Hauptfenster fragt dann beim
        Beenden nach, Marco 12.11.2026: danach lässt es sich nicht mehr zurücknehmen)."""
        return self._loeschung_rueckgaengig_offen and self.rueckgaengig_btn.isEnabled()

    def geloeschte_meldungen(self) -> list[dict]:
        """UX-Test 12/2026 (B9d): die Teilnehmer der noch rückgängig zu machenden Löschung (Start-Nr., Name, Hund
        nennt app.beenden_nach_loeschen_text) - leer, wenn keine Löschung mehr offen ist."""
        return [s["teilnehmer"] for s in self._geloeschte] if self.loeschung_noch_rueckgaengig() else []

    def _strg_z_gilt_der_liste(self) -> bool:
        """Für das Suchfeld: Ist nichts zurückzunehmen und auch kein Suchtext, nennt Strg+Z wenigstens den Grund."""
        return self.rueckgaengig_btn.isEnabled() or (
            bool(self._rueckgaengig.grund()) and not self.filter_name.isUndoAvailable())

    def _rueckgaengig_gesperrt(self) -> bool:
        """Gleicht ab, denn die letzte Änderung kann aus einem zweiten Programmfenster sein; geht nichts zurück, steht
        der Grund in der Fußleiste."""
        try:
            self._rueckgaengig_abgleichen()
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc, "Das ließ sich nicht rückgängig machen.")
            return True
        if self.rueckgaengig_btn.isEnabled():
            return False
        self.fuss.melden(self._rueckgaengig.grund() or f"{NICHTS_ZURUECK}.")
        return True

    def _rueckgaengig_per_klick(self) -> None:
        if not self._rueckgaengig_gesperrt():
            self._rueckgaengig_ausfuehren()

    def _rueckgaengig_per_taste(self) -> None:
        """Strg+Z: Beim gesperrten Knopf steht der Grund in der Fußleiste. Ein Löschen, nach dem etwas anderes geändert
        wurde, holt es erst nach einer Rückfrage zurück; auf dem Knopf steht, was er tut, die Taste sagt es nicht."""
        if self._rueckgaengig_gesperrt():
            return
        geloeschte = self.geloeschte_meldungen()
        if geloeschte and self._danach_geaendert():
            zeilen = [self._loesch_zeile(t) for t in geloeschte[:15]]
            if len(geloeschte) > 15:
                zeilen.append(f"… und {len(geloeschte) - 15} weitere")
            frage = "Diesen gelöschten Teilnehmer zurückholen?" if len(geloeschte) == 1 else (
                f"Diese {len(geloeschte)} gelöschten Teilnehmer zurückholen?")
            if not _ja_nein(self, _LOESCHEN_RUECKGAENGIG, f"{frage}\n\n" + "\n".join(zeilen)
                            + f"\n\n{_SPAETERES_BLEIBT}"):
                return
        self._rueckgaengig_ausfuehren()

    def _rueckgaengig_ausfuehren(self) -> None:
        geloeschte, stand = self._geloeschte if self._loeschung_rueckgaengig_offen else [], self._stand_nach_schritt
        eintrag = self._rueckgaengig.entnehmen()
        self._loeschung_rueckgaengig_offen = False
        self._vergabe = None
        if eintrag is None:
            return
        if not self.filter_name.hasFocus():
            self.tabelle.setFocus()  # der Knopf ist jetzt gesperrt und verlöre den Fokus an die Seitenleiste
        beschreibung, aktion = eintrag
        try:
            meldung = aktion()
        except sqlite3.Error as exc:
            if geloeschte:  # nicht verlieren: Ein zweiter Versuch holt den Rest, z. B. wenn die Datei kurz gesperrt war
                self._loeschen_merken(geloeschte, stand)
            _db_fehler_anzeigen(self, exc, "Das ließ sich nicht rückgängig machen.")
            if geloeschte:
                with suppress(sqlite3.Error):
                    self.aktualisieren()
            return
        self.aktualisieren()
        self.status_label.setText(f"Rückgängig: {beschreibung}. {meldung}".strip())

    def _teilnehmer_zurueckholen(self, sicherungen: list, neue_id: bool = False, eigener_stand: bool = False) -> str:
        """`neue_id`: Steht unter der Kennnummer inzwischen ein anderer Start, kommt dieser zusätzlich dazu.
        `eigener_stand`: siehe teilnehmer_wiederherstellen."""
        try:
            ids = [teilnehmer_wiederherstellen(self.conn, s, neue_id=neue_id, eigener_stand=eigener_stand)
                   for s in sicherungen]
        finally:
            desktop_container.belege_geaendert()
        zahl = sum(i is not None for i in ids)
        ohne_nr = [s["teilnehmer"]["nachname"] for s, i in zip(sicherungen, ids)
                   if s["teilnehmer"].get("startnummer") is not None
                   and (get_teilnehmer(self.conn, i if i is not None else s["teilnehmer"]["id"]) or {}).get("startnummer") is None]
        hinweis = f" Ohne Startnummer, weil die Nummer inzwischen vergeben ist: {', '.join(ohne_nr)}." if ohne_nr else ""
        return f"{zahl} Teilnehmer wiederhergestellt.{hinweis}"

    def _bezahlt_umschalten(self) -> None:
        ids = set(self._ausgewaehlte_ids())
        aktuelle = [t for t in list_teilnehmer(self.conn) if t["id"] in ids]
        if not aktuelle:
            self._gesetzt_melden([], "", len(ids))
            return
        # K7: Bei Mehrfachmarkierung einheitlich - sind schon alle bezahlt, werden alle auf
        # "nicht bezahlt" gesetzt, sonst alle auf "bezahlt" (statt jede einzeln umzudrehen).
        neu_bezahlt = not all(t["bezahlt"] for t in aktuelle)
        markiert = len(ids)
        if neu_bezahlt and len(aktuelle) == 1:
            aktuelle = self._starts_zum_bezahlen(aktuelle[0])
            if not aktuelle:
                return
            markiert = len(aktuelle)
        gesetzt = None
        try:
            gesetzt = self._je_teilnehmer_setzen(aktuelle, lambda i: setze_bezahlt(self.conn, i, neu_bezahlt))
        except sqlite3.IntegrityError as exc:
            _fehler_anzeigen(self, exc)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
        self.aktualisieren()
        # Ohne „Rückgängig“: Der Knopf schaltet selbst zurück.
        if gesetzt is None:
            self.fuss.melden("")
        else:
            self._gesetzt_melden(gesetzt, f"als {'bezahlt' if neu_bezahlt else 'nicht bezahlt'} markiert.", markiert)

    def _starts_zum_bezahlen(self, gewaehlt: dict) -> list[dict]:
        """Hat die Person noch weitere offene Starts, fragt das Programm, ob sie mit bezahlt sind (wie im Entwurf
        12/2026). Liefert die Starts, die bezahlt werden; leer bei „Abbrechen“. „Keine Teilnahme“ zählt nicht mit."""
        if gewaehlt.get("keine_teilnahme"):
            return [gewaehlt]
        person = _person_schluessel(gewaehlt)
        starts = [t for t in list_teilnehmer(self.conn, nur_teilnehmende=True) if _person_schluessel(t) == person]
        offen = sorted((t for t in starts if not t["bezahlt"]),
                       key=lambda t: (t["startnummer"] is None, t["startnummer"] or 0))
        if len(offen) < 2:
            return [gewaehlt]
        n, alle = len(offen), len(starts)
        zeilen = "\n".join(
            " · ".join(filter(None, (f"Nr. {t['startnummer']}" if t["startnummer"] is not None else "ohne Nr.",
                                     (t.get("rufname_hund") or "").strip(), leistungsklasse_label(t))))
            for t in offen)
        stand = f"{n} von {alle} sind noch offen" if n < alle else "Alle Gebühren sind offen"
        box = QMessageBox(self)
        box.setTextFormat(Qt.PlainText)  # Namen aus Importen (S-1)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Beide Starts bezahlt?" if n == 2 else f"Alle {n} Starts bezahlt?")
        box.setText(f"{gewaehlt['vorname']} {gewaehlt['nachname']} hat {alle} Starts. {stand}:\n\n{zeilen}")
        alle_btn = box.addButton("Beide bezahlt" if n == 2 else f"Alle {n} bezahlt", QMessageBox.AcceptRole)
        nur_btn = box.addButton(f"Nur {leistungsklasse_label(gewaehlt)}", QMessageBox.ActionRole)
        box.setEscapeButton(box.addButton("Abbrechen", QMessageBox.RejectRole))
        box.setDefaultButton(alle_btn)
        _ausfuehren(box)
        return {alle_btn: offen, nur_btn: [gewaehlt]}.get(box.clickedButton(), [])

    def _teilnahme_umschalten(self) -> None:
        ids = self._ausgewaehlte_ids()
        aktuelle = [t for t in (get_teilnehmer(self.conn, i) for i in ids) if t is not None]
        if not aktuelle:
            self._gesetzt_melden([], "", len(ids))
            return
        # K7: wie _auswahl_geaendert - nur wenn alle markierten schon "keine Teilnahme"
        # sind, wird die Teilnahme wiederhergestellt, sonst werden alle markiert.
        neu_keine_teilnahme = not all(t.get("keine_teilnahme") for t in aktuelle)
        mit_ergebnissen = [
            f"{t['nachname']}, {t['vorname']}" for t in aktuelle
            if neu_keine_teilnahme and not t.get("keine_teilnahme") and hat_erfasste_ergebnisse(self.conn, t["id"])
        ]
        if mit_ergebnissen:
            if len(mit_ergebnissen) == 1:
                wer = f"Für „{mit_ergebnissen[0]}“ sind"
                subjekt = "der Teilnehmer"
            else:
                wer = "Für " + ", ".join(f"„{n}“" for n in mit_ergebnissen) + " sind"
                subjekt = "die Teilnehmer"
            if not _ja_nein(
                self,
                "Keine Teilnahme",
                f"{wer} bereits Ergebnisse erfasst. Sie bleiben gespeichert, "
                f"werden aber nicht mehr gewertet, solange {subjekt} als "
                "„keine Teilnahme“ markiert ist.\n\nTrotzdem markieren?",
            ):
                return
        gesetzt = None
        try:
            gesetzt = self._je_teilnehmer_setzen(
                aktuelle, lambda i: setze_keine_teilnahme(self.conn, i, neu_keine_teilnahme))
        except sqlite3.IntegrityError as exc:
            _fehler_anzeigen(self, exc)
        except sqlite3.Error as exc:
            _db_fehler_anzeigen(self, exc)
        self.aktualisieren()
        if gesetzt is None:
            self.fuss.melden("")
        else:
            self._gesetzt_melden(gesetzt, "als „keine Teilnahme“ markiert." if neu_keine_teilnahme
                                 else "Teilnahme wiederhergestellt.", len(ids))
        if not neu_keine_teilnahme:
            self._dq_hinweis_zeigen([t["id"] for t in aktuelle])

    def aktualisieren(self) -> None:
        self.teilnehmer_geaendert.emit()
        self._mindesthoehe_setzen()  # changeEvent misst beim Darstellungswechsel unter Windows zum Teil zu früh
        self._laedt = True
        try:
            self._tabelle_neu_fuellen()
        finally:
            self._laedt = False
        self._rueckgaengig_abgleichen()
        self._chips_aktualisieren()
        vorher_gezeigt = self._gezeigt
        self._filter_anwenden()  # meldet auch die (wiederhergestellte) Auswahl
        if vorher_gezeigt and not self._gezeigt:
            self._erledigten_filter_aufheben()
        self._startnummern_hinweis_aktualisieren()

    def _tabelle_neu_fuellen(self) -> None:
        gemerkte_auswahl = set(self._ausgewaehlte_ids())
        self.tabelle.clearSelection()
        teilnehmer = list_teilnehmer(self.conn)
        self._teilnehmer_je_zeile = teilnehmer
        # Für _filter_anwenden(): Zuordnung Teilnehmer-ID -> Datensatz, damit der Filter
        # über die tatsächliche (ggf. sortierte) Zeilenreihenfolge der Tabelle arbeiten
        # kann statt über die Listenreihenfolge aus der Datenbank (siehe _sortierung_gemerkt).
        self._teilnehmer_je_id = {t["id"]: t for t in teilnehmer}
        # Funktionstest 16.12.2026 (V1): Meldungen, die der Hinweis zu Hunden/Hundeführern meint.
        self._neue_po = neue_po_gilt_fuer_veranstaltung(self.conn)
        # A4: nur nach der neuen PO im Menü (es entsteht bei jedem Öffnen neu).
        eintraege = [e for e in self.zeile_mehr.eintraege if e is not self.weitere_disziplin_btn]
        if self._neue_po:
            eintraege.insert(eintraege.index(None), self.weitere_disziplin_btn)
        self.zeile_mehr.eintraege = eintraege
        self._zu_pruefen = set()
        teilnehmend = [t for t in teilnehmer if not t.get("keine_teilnahme")]
        gruppen = hunde_gruppieren(teilnehmend)  # einmal für beide Markierungen (Lasttest: 1000 Meldungen)
        self._hunde_gruppen = gruppen
        self._hunde_markierung = _hunde_verstoesse(teilnehmend, self._neue_po, gruppen)
        hund_gruende = self._hunde_markierung[0]
        for teilnehmer_id, grund in _hundefuehrer_verstoesse(teilnehmend, self._neue_po).items():
            hund_gruende[teilnehmer_id] = "\n".join(filter(None, (hund_gruende.get(teilnehmer_id), grund)))
        # A11: derselbe Hund startet mehrfach / Hundeführer führt zwei Hunde (Info-Symbol mit Tooltip).
        self._mehrfach_markierung = _mehrfach_starts(teilnehmend, gruppen)
        self._info_symbol = symbol("info-circle", "AKZENT")  # je Aufbau neu: Farbe des aktuellen Designs
        # Während der Neubefüllung die automatische Sortierung abschalten - sonst sortiert
        # Qt nach jedem einzelnen setItem() neu und die spaltenweise befüllten Zellen einer
        # Zeile landen versehentlich in unterschiedlichen (durcheinandergewürfelten) Zeilen.
        self.tabelle.setSortingEnabled(False)
        self.tabelle.setRowCount(len(teilnehmer))
        for row, t in enumerate(teilnehmer):
            self._zeile_fuellen(row, t)
        # Zuletzt per Spaltenklick gewählte Sortierung erneut anwenden (statt nach jeder
        # Änderung - Speichern, Bezahlt umschalten, ... - stillschweigend auf die
        # Standard-Sortierung nach Start-Nr. zurückzuspringen), bevor die interaktive
        # Sortierung wieder aktiviert wird.
        self.tabelle.sortItems(self._sortierspalte, self._sortierreihenfolge)
        self.tabelle.setSortingEnabled(True)
        # Spaltenbreiten an den tatsächlichen Inhalt anpassen, damit z.B. lange
        # Vereinsnamen oder LK-Bezeichnungen nicht abgeschnitten werden - danach
        # bleiben die Spalten weiterhin von Hand nachziehbar.
        self._spalten_an_inhalt()
        self._auswahl_wiederherstellen(gemerkte_auswahl)
        self._filter_combo_neu_befuellen(teilnehmer)

    def _spalten_an_inhalt(self) -> None:
        letzte = self._breiten_an_inhalt()
        # Der Name wird bei „Kompakt“ nie schmaler als bei „Normal“, dafür rollt „Kompakt“ nie eher quer.
        self._nachgiebige_spalten.neu_messen(letzte, {
            5: 14 * self.tabelle.fontMetrics().averageCharWidth(), 1: self._name_wie_normal()})
        self._letzte_spalte.anpassen()

    def _name_wie_normal(self) -> int:
        """Breite der Spalte „Name“ bei der Zeilenhöhe „Normal“ (Vorname unter dem Nachnamen)."""
        delegate = self.tabelle.itemDelegate()
        if not delegate.in_einer_zeile():
            return self.tabelle.columnWidth(1)
        fett = QFont(self.tabelle.font())
        fett.setWeight(QFont.DemiBold)
        messen = (QFontMetrics(fett).horizontalAdvance, self.tabelle.fontMetrics().horizontalAdvance)
        breiteste: dict[tuple, tuple[int, int]] = {}  # wie in _breiten_an_inhalt: Art der Zelle → (Breite, Zeile)
        for zeile in range(self.tabelle.rowCount()):
            item = self.tabelle.item(zeile, 1)
            for nr, text in enumerate((item.text(), item.data(UNTERZEILE_ROLLE) or "")):
                art = (nr, item.icon().isNull(), item.font().bold())
                breiteste[art] = max(breiteste.get(art, (0, 0)), (messen[nr](text), zeile))
        breite = max((delegate.breite_uebereinander(self.tabelle.model().index(zeile, 1)) + 1
                      for _breite, zeile in breiteste.values()), default=0)
        return max(breite, self.tabelle.horizontalHeader().sectionSizeHint(1))

    def _breiten_an_inhalt(self) -> int:
        """Wie `resizeColumnsToContents`, aber bei 1000 Teilnehmern spürbar schneller: Den TabellenDelegate (Python)
        fragt es nur nach den breitesten Texten je Spalte statt nach jeder Zelle. Liefert den Bedarf der letzten."""
        kopf = self.tabelle.horizontalHeader()
        metrik = self.tabelle.fontMetrics()
        schrift = QFont(self.tabelle.font())
        schrift.setWeight(QFont.DemiBold)  # so zeichnet der Delegate die erste von zwei Zeilen
        metrik_fett = QFontMetrics(schrift)
        in_einer_zeile = self.tabelle.itemDelegate().in_einer_zeile()
        breite = 0
        for spalte in range(self.tabelle.columnCount()):
            if self.tabelle.isColumnHidden(spalte):
                continue
            laengster: dict[tuple, tuple[int, int]] = {}  # Art der Zelle → (Textbreite, Zeile)
            for zeile in range(self.tabelle.rowCount()):
                item = self.tabelle.item(zeile, spalte)
                art = (item.icon().isNull(), item.data(SCHILD_ROLLE), item.font().bold())
                unten = item.data(UNTERZEILE_ROLLE) or ""
                laengen = [(metrik_fett if unten and nr == 0 else metrik).horizontalAdvance(text) if text else 0
                           for nr, text in enumerate((item.text(), unten))]
                if in_einer_zeile:
                    laengen = [sum(laengen)]
                for nr, laenge in enumerate(laengen):
                    if laenge >= laengster.get((nr, art), (0, 0))[0]:
                        laengster[nr, art] = (laenge, zeile)
            breite = max((self.tabelle.sizeHintForIndex(self.tabelle.model().index(zeile, spalte)).width() + 1
                          for _laenge, zeile in laengster.values()), default=0)
            kopf.resizeSection(spalte, max(breite, kopf.sectionSizeHint(spalte)))
        return breite

    def _zeile_fuellen(self, row: int, t: dict) -> None:
        """Füllt eine Tabellenzeile mit den Daten eines Teilnehmers (Zellen, Bezahlt-Markierung,
        Anmerkungen, Ausgrauen bei „keine Teilnahme“)."""
        werte = [
            str(t["startnummer"] or ""),
            t["nachname"],
            t["vorname"],
            t["rufname_hund"],
            leistungsklasse_label(t),
            t["verein"] or "",
            "bezahlt" if t["bezahlt"] else "" if t.get("keine_teilnahme") else "offen",
        ]
        for col, wert in enumerate(werte):
            if col == 0:
                # Start-Nr.-Spalte: Sortierung soll numerisch erfolgen (2 vor 10), nicht
                # alphabetisch wie bei reinem Text ("10" vor "2") - siehe
                # _NumerischSortierbaresItem. Fehlende Startnummer (None) sortiert mit
                # -1 vor allen echten (>=1) Startnummern, analog zum bisherigen
                # NULL-zuerst-Verhalten von list_teilnehmer()s "ORDER BY startnummer".
                item = _NumerischSortierbaresItem(
                    wert, t["startnummer"] if t["startnummer"] is not None else -1
                )
                # Stabile Zuordnung Tabellenzeile -> Teilnehmer-ID (siehe _ausgewaehlte_id/
                # _filter_anwenden) - unverzichtbar, sobald per Spaltenklick sortiert wird
                # und die Zeilenreihenfolge nicht mehr der Listenreihenfolge entspricht.
                item.setData(Qt.UserRole, t["id"])
            elif col == 4:
                item = _PruefungSortierbaresItem(wert)  # N5: Reihenfolge des Formulars
            else:
                item = QTableWidgetItem(wert)
                if col == 1:
                    zelle_ausstatten(item, unterzeile=t["vorname"] or "")
            self.tabelle.setItem(row, col, item)
        # Gebühr: der Normalfall leise (Haken, grün), „offen“ als Schild - so fällt beim Durchsehen auf, was fehlt.
        bezahlt_item = self.tabelle.item(row, 6)
        if t["bezahlt"]:
            bezahlt_item.setIcon(symbol("check", "ok"))
            bezahlt_item.setForeground(_farbe("ok"))
        elif not t.get("keine_teilnahme"):
            zelle_ausstatten(bezahlt_item, schild="normal")
        self._hunde_markierung_setzen(row, t)
        vollstaendig_item = self._anmerkungen_item(t)
        self.tabelle.setItem(row, 7, vollstaendig_item)
        if not t.get("keine_teilnahme") and (
                not vollstaendig_item.icon().isNull() or any(t["id"] in g for g in self._hunde_markierung)):
            self._zu_pruefen.add(t["id"])
        if t.get("keine_teilnahme"):
            # Nutzerwunsch (02.10.2026): nicht erschienene Teilnehmer ausgegraut und mit
            # Vermerk - überschreibt bewusst die Bezahlt-/Warnfarben dieser Zeile.
            vollstaendig_item.setText(
                "keine Teilnahme" + (f"; {vollstaendig_item.text()}" if vollstaendig_item.text() else "")
            )
            for col in range(self.tabelle.columnCount()):
                zelle = self.tabelle.item(row, col)
                if zelle is not None:
                    zelle.setForeground(_farbe("gedaempft"))
                    schrift = zelle.font()
                    schrift.setItalic(True)
                    zelle.setFont(schrift)

    def _hunde_markierung_setzen(self, row: int, t: dict) -> None:
        """Funktionstest 16.12.2026 (V1): Warndreieck, Warnfarbe und Grund als Tooltip an der Zelle „Hund“ (zu oft
        gemeldeter Hund) bzw. „Nachname“ (Hundeführer mit zu vielen Hunden)."""
        hund, fuehrer = getattr(self, "_hunde_markierung", ({}, {}))
        mehr_hund, mehr_fuehrer = getattr(self, "_mehrfach_markierung", ({}, {}))
        for spalte, gruende, info in ((3, hund, mehr_hund), (1, fuehrer, mehr_fuehrer)):
            grund = gruende.get(t["id"])
            zelle = self.tabelle.item(row, spalte)
            if grund is None:
                # UX-Test 12/2026 (A11): ohne Verstoß nur ein Info-Symbol mit Tooltip (zweiter Start des Hundes,
                # Hundeführer mit zwei Hunden) - das Warndreieck hat Vorrang.
                if info is not None and (text := info.get(t["id"])):
                    zelle.setIcon(self._info_symbol)
                    zelle.setToolTip(_klartext_tooltip(text))  # S-1: Namen aus Importen
                continue
            zelle.setIcon(symbol("alert-triangle", "warnung"))
            zelle.setForeground(_farbe("warnung"))
            zelle.setToolTip(_klartext_tooltip(grund))  # S-1: Namen aus Importen
            schrift = zelle.font()
            schrift.setBold(True)
            zelle.setFont(schrift)

    @staticmethod
    def _anmerkungen_item(t: dict) -> QTableWidgetItem:
        """Zelle der Spalte „Anmerkungen“ (Hinweise auf fehlende Angaben)."""
        # Nutzerwunsch (20.09.): Warnhinweis, wenn Chip-Nr. oder die zur Leistungsklasse
        # passende Gegenstand-Zuordnung fehlt ("Kontrollbutton") - bewusst nur bei
        # fehlenden Angaben ein Hinweis, sonst bleibt die Zelle leer (die Ausnahme soll
        # auffallen, nicht der Normalfall). Rückmeldung (22.09.): der Fehler
        # "Gegenstände unvollständig" soll nur noch erscheinen, wenn ein
        # Gegenstand-Text tatsächlich fehlt - steht er auf "gesucht in: frei", ist das
        # kein Fehler mehr, sondern nur eine mildere Info (kleinere, nicht fette
        # Schrift statt orange/fett, damit sie sich klar vom echten Warnhinweis
        # unterscheidet und trotz Spaltenbreite lesbar bleibt). Ein echter Fehler hat
        # Vorrang vor der Info (siehe teilnehmer_gegenstand_hinweis()).
        # UX-Test 02.10.2026, U14 (Marco: nur die Chip-Nr. auffällig): Gegenstände
        # werden oft erst kurz vor dem Prüfungstag festgelegt - ein oranges Warnzeichen in fast
        # jeder Zeile wirkte auf Laien, als sei alles falsch. Sie erscheinen jetzt dezent
        # grau als "noch offen"; nur eine fehlende Chip-Nr. bleibt eine Warnung. Bei
        # "keine Teilnahme" entfallen die Gegenstands-Hinweise ganz (K7).
        fehlend = teilnehmer_fehlende_pflichtangaben(t)
        # Funktionstest 16.12.2026 (F6): ein Platzhalter („0“, „folgt“, „unbekannt“, lauter Nullen) erkennt keinen
        # Hund und ist für den Richter keine Chip-Nr. - dieselbe Warnung wie bei leerem Feld.
        # Kurze Nummern mit verschiedenen Ziffern („998877“) sind kein Platzhalter (chip_ist_platzhalter).
        platzhalter = chip_ist_platzhalter(t.get("chip_nr"))
        if platzhalter and not any(f.startswith("Chip") for f in fehlend):
            fehlend = ["Chip-Nr. fehlt", *fehlend]
        stark = [f for f in fehlend if f.startswith("Chip")]
        falsche_ziffern = 0 if stark else chip_ziffern_falsch(t.get("chip_nr"))
        if falsche_ziffern:
            stark = ["Chip-Nr. prüfen"]
        gegenstand_offen = [f for f in fehlend if not f.startswith("Chip")] and not t.get("keine_teilnahme")
        offen_text = "Gegenstände noch offen" if t["art"] == "DK" else "Gegenstand noch offen"
        offen_tooltip = (
            f"{offen_text} – kann bis zum Prüfungstag nachgetragen werden (Bearbeiten…)."
        )
        if stark:
            text = "; ".join(stark) + (f"; {offen_text}" if gegenstand_offen else "")
            vollstaendig_item = QTableWidgetItem(text)
            vollstaendig_item.setIcon(symbol("alert-triangle", "warnung"))
            vollstaendig_item.setForeground(_farbe("warnung"))
            vollstaendig_item.setToolTip(_klartext_tooltip(
                (f"Chip-Nr. {t['chip_nr'].strip()}: {falsche_ziffern} statt 15 Ziffern, bitte prüfen." if falsche_ziffern
                 else "Fehlt noch: Chip-Nr. (wird am Prüfungstag zur Identifizierung gebraucht).")
                + (f"\nEingetragen ist nur der Platzhalter „{(t.get('chip_nr') or '').strip()}“."
                   if platzhalter else "")
                + (f"\n{offen_tooltip}" if gegenstand_offen else "")
            ))
            schrift = vollstaendig_item.font()
            schrift.setBold(True)
            vollstaendig_item.setFont(schrift)
        elif gegenstand_offen:
            vollstaendig_item = QTableWidgetItem(offen_text)
            vollstaendig_item.setForeground(_farbe("gedaempft"))
            vollstaendig_item.setToolTip(offen_tooltip)
        else:
            hinweis = teilnehmer_gegenstand_hinweis(t)
            vollstaendig_item = QTableWidgetItem(hinweis or "")
            if hinweis:
                vollstaendig_item.setToolTip(hinweis)
                schrift = vollstaendig_item.font()
                schrift.setPointSize(max(schrift.pointSize() - 1, 1))
                vollstaendig_item.setFont(schrift)
        return vollstaendig_item

    def _filter_combo_neu_befuellen(self, teilnehmer: list[dict]) -> None:
        # Filter-Auswahl beim Neuladen nach Möglichkeit beibehalten, statt immer auf
        # "Alle" zurückzuspringen (entspricht ErgebnisTab.aktualisieren).
        bisherige_auswahl = self.filter_combo.currentText()
        self.filter_combo.blockSignals(True)
        self.filter_combo.clear()
        self.filter_combo.addItem("Alle")
        # Bewusst aus der eigenen (ungefilterten) Liste statt alle_leistungsklassen(), das
        # nur teilnehmende Teilnehmer berücksichtigt - hier sollen auch Leistungsklassen
        # filterbar bleiben, in denen nur noch "keine Teilnahme"-Teilnehmer stehen.
        self.filter_combo.addItems(sortiere_pruefungen({leistungsklasse_label(t) for t in teilnehmer}))
        index = self.filter_combo.findText(bisherige_auswahl)
        self.filter_combo.setCurrentIndex(index if index >= 0 else 0)
        self.filter_combo.blockSignals(False)
