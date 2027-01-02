"""
Ansicht „Ergebnisse eintragen“ (Tabelle mit Delegates, Speichern, Abbruchgründe), seit 11.11.2026
aus app.py ausgelagert. Bewusst KEIN `import app` (siehe desktop_programm.py).
"""
from __future__ import annotations

import contextlib
import sqlite3

from PySide6.QtCore import (
    QEvent,
    QRect,
    Qt,
)
from PySide6.QtGui import (
    QBrush,
    QFont,
    QFontMetrics,
    QIcon,
    QKeySequence,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from db import (
    ALLE_DISZIPLINEN,
    DISZIPLIN_SPALTEN,
    NOTIZ_SPALTEN,
    alle_leistungsklassen,
    setze_notiz,
    ergebnisse_je_teilnehmer,
    leistungsklasse_label,
    list_teilnehmer,
    neue_po_gilt_fuer_veranstaltung,
    sortierschluessel_text,
    pruefung_sortierschluessel,
    termine_ordner,
)
from shs_core import (
    ANZEIGE_MAX,
    DQ_GRUENDE,
    SUCHE_MAX,
    abbruch_statustext,
    dq_wert,
)
from desktop_bausteine import zeile_halten
from desktop_darstellung import _farbe, zeilen_melder
from desktop_ergebnis_aufbau import (
    KOPFNAMEN,
    KOPFTEXTE,
    ErgebnisKopf,
    FeldHinweis,
    MeldeLabel,
    ergebnis_stil,
    spaltenmasse,
)
from desktop_ergebnis_dq import UNVERAENDERT, _ErgebnisDqMixin, dq_aus_eingabe, start_kurz
from desktop_ergebnis_eingabe import ErgebnisSuche, _ErgebnisEingabeMixin, _KlickWaechter
from desktop_ergebnis_speichern import _ErgebnisSpeichernMixin
from desktop_ergebnis_zellen import (
    HUND_SPALTE,
    NAME_SPALTE,
    NR_SPALTE,
    PRUEFUNG_SPALTE,
    _ABBRUCH_OHNE_GRUND,
    _NOTIZ_ROLLE,
    _NotizDialog,
    _PUNKTESPALTEN,
    _SORTIERSPALTEN_AUS_STAMMDATEN,
    _UNGESPEICHERT_ROLLE,
    _UNLESBAR_ROLLE,
    _ZU_HOCH_ROLLE,
    _abbruch_bezeichnung,
    _abbruch_grund_aus_db,
    _ablehnungsgrund,
    _AbbruchDelegate,
    _AbbruchItem,
    _dq_bezeichnung,
    _dq_grund_aus_db,
    _DqDelegate,
    _DqItem,
    _ErgebnisTabelle,
    _info_item,
    _InfoDelegate,
    _PunkteDelegate,
    _PunkteFeld,
    _PunkteItem,
    halbfett,
    kleine_schrift,
    unlesbar,
    zeilenhoehe,
)
from desktop_gemeinsam import zugaengliche_namen_setzen
from desktop_gemeinsam import (
    _ABBRUCH_SPALTE,
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _bewertungsbogen_fuer_teilnehmer,
    _klartext_tooltip,
    _kontextmenue_aus_knoepfen,
    _name_passt,
    _ja_nein,
    _DQ_SPALTE,
    _ERGEBNIS_SPALTEN_JE_DISZIPLIN,
    _STATUS_SPALTE,
    symbol,
)
from desktop_rueckgaengig import RueckgaengigSpeicher

#: Eintrag des Prüfungsfilters, der nichts ausblendet.
_ALLE_PRUEFUNGEN = "Alle Prüfungen"
#: Anfang des Grunds in „Eingaben verworfen“, wenn es zum Start keine Zeile mehr gibt.
_MELDUNG_WEG = "Meldung inzwischen"
#: Anleitung in der Fußzeile. UX-Test Web 19.11.2026 (A5): Wer die Richter im Web erfassen lassen will, suchte die
#: Web-Knöpfe hier, deshalb nennt sie die Ansicht dafür. Die kurze Fassung gilt, wenn die lange nicht in zwei
#: Zeilen passt.
_ANLEITUNG = ("Startnummer suchen, Enter, Punkte eintippen. Nach dem letzten Feld geht Enter zurück zur Suche. "
              "Strg+S speichert. Eingabe durch die Richter: Ansicht „Richter am Handy“.")
_ANLEITUNG_KURZ = "Nummer, Enter, Punkte, Enter. Strg+S speichert. Im Web: Ansicht „Richter am Handy“."


class ErgebnisTab(_ErgebnisEingabeMixin, _ErgebnisSpeichernMixin, _ErgebnisDqMixin, QWidget):
    """Eine Zeile je Teilnehmer. Bei DK werden alle drei Disziplinen nebeneinander in
    derselben Zeile erfasst statt in drei getrennten Zeilen. Änderungen werden nicht
    mehr sofort pro Zeile gespeichert, sondern gesammelt über einen einzigen Knopf
    („3 Änderungen speichern“) - noch nicht gespeicherte Zeilen werden dabei
    gelb hervorgehoben und im Status deutlich gekennzeichnet."""

    eigener_titel = True  # die Knöpfe stehen neben der Überschrift (desktop_seitenleiste._Seite)

    def __init__(self, conn, parent=None, ablageort: _Ablageort | None = None):
        super().__init__(parent)
        self.conn = conn
        self._ablageort = ablageort if ablageort is not None else _Ablageort(str(termine_ordner()))
        # Pro Tabellenzeile: Teilnehmer-Stammdaten, die Punktezellen je Disziplin
        # und die zuletzt aus der DB geladenen (= gespeicherten) Werte je Disziplin -
        # der Vergleich der beiden liefert den "ungespeichert"-Status. Ein leeres Feld
        # bedeutet "noch nicht eingetragen" (None) - kein Platzhalterwert wie zuvor "-1",
        # damit die Felder ohne Vorbelegung wirklich leer erscheinen.
        self._teilnehmer_je_zeile: list[dict] = []
        # Seit O8 (19.10.2026) Zellen statt Eingabefelder, siehe _PunkteItem.
        self._boxen_je_zeile: list[dict[str, tuple[_PunkteItem, _PunkteItem]]] = []
        self._geladen_je_zeile: list[dict[str, tuple[int | None, int | None]]] = []
        # Nutzerwunsch (21.09.): analog zu den Punktezellen oben, aber für "Disqualifiziert"
        # und "Abbruch" (je eine Auswahlliste mit Grund, R7/PO5) je Zeile; geladen als
        # (DQ-Grund, Abbruchgrund) - je None, "ohne_grund" oder ein Code.
        self._status_boxen_je_zeile: list[tuple[_DqItem, _AbbruchItem]] = []
        self._status_geladen_je_zeile: list[tuple[str | None, str | None]] = []
        # B4 (Marco 16.12.2026, „Getippte Punkte merken“): Punktetexte je Zeile, die beim Sperren (DQ, Abbruch
        # ohne Grund) in den Zellen standen - die Rücknahme vor dem Speichern setzt sie wieder ein. Beim
        # Speichern werden sie mitgeschrieben, nur nicht gewertet (Marco 23.12.2026).
        self._gesperrte_punkte: dict[int, dict[str, tuple[str, str]]] = {}
        # PO1-PO5: gilt für den geöffneten Termin die neue PO? Bei jedem Laden neu bestimmt.
        self._neue_po = False
        # Noch nicht gespeicherte DQ-Änderungen an Starts mit „keine Teilnahme“ (ID -> DQ-Wert); sie haben keine
        # Zeile, eine Disqualifikation trifft sie aber mit (desktop_ergebnis_dq).
        self._dq_ohne_zeile: dict[int, str | None] = {}
        self._wer_ohne_zeile: dict[int, str] = {}  # „Nr. 1 – Aal, Max“ dazu, auch wenn die Meldung gelöscht wird
        # Eingaben, die keine ganze Zahl sind („45,“), je (Teilnehmer-ID, Spalte); siehe punkte_setzen.
        self._unlesbar: dict[tuple[int, int], str] = {}
        # Texte zu solchen, deren Feld es nicht mehr gibt, bis sie in der Statuszeile standen.
        self._unlesbar_entfallen: dict[tuple[int, int], str] = {}
        # Nur in nach_zusage_speichern: Eingaben wie in eingaben_stand, die nicht gespeichert werden.
        self._nicht_speichern: tuple = ({}, {}, {})
        # Starts (IDs) mit solchen Punkten beim letzten _eingaben_je_id und ihr damals geladener Stand: Steht beim
        # Neuaufbau etwas anderes in der Datei, gilt die Datei (_verdeckte_punkte_uebernehmen).
        self._verdeckte_geladen: dict[int, dict[str, tuple[int | None, int | None]]] = {}
        # Aus einem offenen Feld übernommene DQ-Auswahl (ID -> DQ-Wert), die wegen eines Lesefehlers noch nicht
        # eingetragen ist; gilt als ungespeichert, alle_speichern versucht sie erneut.
        self._dq_offen: dict[int, str | None] = {}
        self._zu_hoch_beim_speichern = False
        # Zählt jeden Neuaufbau der Zeilen (offene Punkte O7): Tests prüfen damit „nicht neu
        # aufgebaut“, ohne sich auf einzelne Eingabe-Widgets zu verlassen.
        self.aufbau_kennung = 0
        # Interne Änderungen an Zellen (Aufbau, Färben, Sperren) lösen keine Reaktion aus;
        # _aus_editor markiert eine Übernahme aus dem Eingabefeld (siehe _zelle_geaendert).
        self._intern_tiefe = 0
        self._aus_editor = False
        # Je Zeile (ungespeichert, fertig bewertet) und die Summen daraus, bei jeder Änderung mitgeführt statt
        # neu gezählt; dazu der letzte Stand je Zeile für Rückgängig (_zeilenstand).
        self._zustand_je_zeile: list[tuple[bool, bool]] = []
        self._anzahl_ungespeichert = self._anzahl_fertig = self._anzahl_gezeigt = 0
        self._stand_je_zeile: list[tuple | None] = []
        self._baut_auf = False
        self._rueckgaengig_zeigen = False  # „Rückgängig“ auch neben der Meldung in der Fußzeile
        # Breite des längsten Eintrags der Namensspalte je Punkt Schriftgröße (siehe spaltenmasse).
        self._name_bedarf = 0.0

        self._tabelle_aufbauen()
        self._filter_aufbauen()
        self._knoepfe_aufbauen()
        self._hinweise_aufbauen()
        zugaengliche_namen_setzen(self, {
            "tabelle": "Ergebnisse eintragen",
            "filter_combo": "Filter nach Prüfung",
            "filter_name": "Suche nach Name, Hund oder Startnummer",
        })
        self._layout_aufbauen()
        self.setStyleSheet(ergebnis_stil())
        self.aktualisieren()

    def _tabelle_aufbauen(self) -> None:
        self.tabelle = _ErgebnisTabelle(0, len(KOPFTEXTE))
        kopf = ErgebnisKopf(self.tabelle)
        self.tabelle.setHorizontalHeader(kopf)
        for spalte, text in KOPFTEXTE.items():
            eintrag = QTableWidgetItem(text)
            hoechstens = f" (höchstens {self._maximum_der_spalte(spalte)})" if spalte in _PUNKTESPALTEN else ""
            eintrag.setToolTip(f"Nach {KOPFNAMEN[spalte]} sortieren{hoechstens}" if spalte != NAME_SPALTE else
                               "Nach Name, Hund oder Prüfung sortieren: auf das Wort klicken")
            eintrag.setData(Qt.AccessibleTextRole, KOPFNAMEN[spalte])
            self.tabelle.setHorizontalHeaderItem(spalte, eintrag)
        # Hund und Prüfung stehen in der zweiten Zeile der Namenszelle (_InfoDelegate); die Spalten bleiben für
        # Sortieren und Vorlesen im Modell.
        self.tabelle.setColumnHidden(HUND_SPALTE, True)
        self.tabelle.setColumnHidden(PRUEFUNG_SPALTE, True)
        self.tabelle.setShowGrid(False)  # die Delegates ziehen nur waagrechte Linien
        self.tabelle.setFrameShape(QFrame.NoFrame)
        self.tabelle.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tabelle.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.tabelle.verticalHeader().setMinimumSectionSize(20)
        self.leer_label = QLabel("Kein Treffer. Suche oder Filter ändern.", self.tabelle.viewport())
        self.leer_label.setObjectName("ergebnisLeer")
        self.leer_label.hide()
        # Die von Qt automatisch links angezeigte Zeilennummerierung (1, 2, 3, ...) ist
        # keine echte, überschriebene Spalte und trägt keine zusätzliche Information (die
        # Start-Nr. steht bereits in der ersten echten Spalte) - deshalb ausgeblendet,
        # ebenso in der Ansicht "Teilnehmer" (siehe TeilnehmerTab).
        self.tabelle.verticalHeader().setVisible(False)
        # Infospalten (Start-Nr., Name, Hund, Prüfung) sind nur Anzeige (Flags ohne
        # ItemIsEditable). Bearbeiten (O8, Marco 18.10.2026): in einer markierten Zelle
        # lostippen, Doppelklick, zweiter Klick, F2 oder Enter; Enter im Feld übernimmt und geht
        # ins nächste Feld der Zeile (_PunkteDelegate), die Leertaste klappt die Auswahlliste
        # „Abbruch“ (R7) bzw. „Disqualifiziert“ auf (seit PO5 eine Auswahlliste statt eines Häkchens). Tab
        # springt durch die bedienbaren Zellen (siehe _ErgebnisTabelle.moveCursor).
        # Der zweite Klick kommt aus _ErgebnisTabelle.mouseReleaseEvent, nicht über SelectedClicked.
        self.tabelle.setEditTriggers(
            QAbstractItemView.AnyKeyPressed | QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed
        )
        self.tabelle.setTabKeyNavigation(True)
        self.tabelle.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.tabelle.setItemDelegate(_InfoDelegate(self.tabelle))
        punkte_delegate = _PunkteDelegate(self)
        for spalte in sorted(_PUNKTESPALTEN):
            self.tabelle.setItemDelegateForColumn(spalte, punkte_delegate)
        # PO5 (Marco 15.12.2026): Disqualifiziert mit Grund - Auswahlliste wie beim Abbruch.
        self._grund_delegates = {
            _DQ_SPALTE: _DqDelegate(self.tabelle, neue_po=lambda: self._neue_po, auswaehlen=self._dq_auswaehlen),
            _ABBRUCH_SPALTE: _AbbruchDelegate(self.tabelle, neue_po=lambda: self._neue_po)}
        for spalte, delegate in self._grund_delegates.items():
            self.tabelle.setItemDelegateForColumn(spalte, delegate)
        self.tabelle.dq_auswaehlen = self._dq_auswaehlen
        self.tabelle.punkte_setzen = self.punkte_setzen
        # UX-Test 03.11.2026, X5: Die Abbruch-Auswahl öffnet schon beim ERSTEN Klick (vorher
        # markierte der erste Klick nur, 5 von 6 Personas suchten danach). Seit PO5 auch die
        # Auswahl „Disqualifiziert“.
        self.tabelle.clicked.connect(self._abbruch_mit_einem_klick)
        self.tabelle.itemChanged.connect(self._zelle_geaendert)
        # Sortierpfeil wie in der Ansicht Teilnehmer (Teil 3 Nr. 7) - die Richtung setzt
        # _spalte_geklickt selbst, weil die Sortierung hier eigene Logik hat.
        kopf.setSortIndicatorShown(True)
        kopf.setSortIndicator(-1, Qt.AscendingOrder)
        # Nutzerwunsch (21.09., Rückmeldung zur Ergebniserfassung): "klappt gut, ggf. hier
        # auch Sortierungsfunktion" - Klick auf eine Spaltenüberschrift sortiert danach,
        # erneuter Klick auf dieselbe Spalte kehrt die Richtung um (wie in der
        # Teilnehmerliste, siehe TeilnehmerTab). Bewusst NICHT setSortingEnabled(True) wie
        # dort: die Zeilenlisten (_teilnehmer_je_zeile, _geladen_je_zeile …) hängen an der
        # Zeilennummer. Eigene Sortierlogik (siehe _spalte_geklickt/
        # _sortieren_und_neu_aufbauen), die vor dem Neuaufbau zuerst die aktuellen
        # (ggf. noch nicht gespeicherten) Werte je Teilnehmer-ID sichert.
        kopf.sectionClicked.connect(self._kopf_geklickt)
        self._sortierspalte: int | None = None
        self._sortieraufsteigend = True
        # Eingaben der letzten Spaltenberechnung; gleiche Eingaben rechnen nicht neu (_spaltenbreiten_anpassen).
        self._masse_schluessel: tuple | None = None

    def _filter_aufbauen(self) -> None:
        self.filter_combo = QComboBox()
        # Passt die Breite der Box an den längsten enthaltenen Eintrag an (z.B. lange
        # Art/LK-Bezeichnungen wie "Behältnisse LK 3"), statt Text abzuschneiden.
        self.filter_combo.setSizeAdjustPolicy(QComboBox.AdjustToContents)
        self.filter_combo.currentTextChanged.connect(self._filter_anwenden)

        # Ein Feld für Name, Hund und Startnummer (Entwurf 12/2026); nur Ziffern = genau diese Startnummer. Enter
        # öffnet das erste Punktefeld des Treffers.
        self.filter_name = ErgebnisSuche(lambda: self.rueck_btn.isEnabled())
        self.filter_name.setPlaceholderText("Name, Hund oder Startnummer")
        self.filter_name.setClearButtonEnabled(True)
        self.filter_name.textChanged.connect(self._filter_anwenden)
        self.filter_name.returnPressed.connect(self._zum_treffer)

        self.chip_alle, self.chip_offen = QPushButton("Alle"), QPushButton("Nur offene")
        self.chip_offen.setToolTip("Nur Starts, bei denen noch Punkte fehlen oder etwas nicht gespeichert ist. "
                                   "Die Suche findet trotzdem alle.")
        gruppe = QButtonGroup(self)
        for chip in (self.chip_alle, self.chip_offen):
            chip.setObjectName("ergebnisChip")
            chip.setCheckable(True)
            gruppe.addButton(chip)
        self.chip_alle.setChecked(True)
        self.chip_offen.toggled.connect(self._filter_anwenden)

        self.zaehler_label = QLabel("")
        self.zaehler_label.setObjectName("leise")
        self.alle_zeigen_btn = QPushButton("Alle zeigen")
        self.alle_zeigen_btn.setObjectName("ergebnisVerweis")
        self.alle_zeigen_btn.clicked.connect(self._alle_zeigen)
        self.alle_zeigen_btn.hide()

    def _knoepfe_aufbauen(self) -> None:
        self.speichern_btn = speichern_btn = QPushButton("Alles gespeichert")  # Attribut für die Demoprüfung
        speichern_btn.setObjectName("primaerButton")  # Haupt-Aktion dieser Ansicht, siehe _QSS_TEMPLATE
        # Lambda: clicked(bool) würde sonst als meldungen=False ankommen.
        speichern_btn.clicked.connect(lambda: self._von_hand_speichern())
        # UX-Test 02.10.2026, K11: Strg+S speichert wie der Button. Über ein Lambda verbunden,
        # damit Tests alle_speichern() per monkeypatch ersetzen können. Kürzel des Fensters: Es wirkt nur, solange
        # die Ansicht zu sehen ist, aber auch mit dem Fokus in der Seitenleiste. Dort liegt er nach der Wahl der
        # Ansicht und nach einer Rückfrage; Strg+S tat dann nichts (UX-Test 24.12.2026).
        speichern_btn.setToolTip("Tastenkürzel: Strg+S")
        speichern_kuerzel = QShortcut(QKeySequence.Save, self)
        speichern_kuerzel.setContext(Qt.WindowShortcut)
        speichern_kuerzel.activated.connect(lambda: self._von_hand_speichern())

        self.rueck_btn = QPushButton("Rückgängig")
        self.rueck_btn.clicked.connect(self.rueckgaengig)
        self._rueckgaengig = RueckgaengigSpeicher(self.rueck_btn)
        rueck_kuerzel = QShortcut(QKeySequence.Undo, self)
        rueck_kuerzel.setContext(Qt.WindowShortcut)
        rueck_kuerzel.activated.connect(self.rueckgaengig)

        # „Liste neu laden“ und „Ordner öffnen“ stehen im Menü „Weitere Aktionen“; ihre Knöpfe sind nicht zu
        # sehen und tragen wie beim Rechtsklickmenü nur Beschriftung und Funktion.
        self.aktualisieren_btn = aktualisieren_btn = QPushButton("Liste neu laden", self)
        aktualisieren_btn.hide()
        aktualisieren_btn.clicked.connect(self._aktualisieren_mit_rueckfrage)
        # Marco 10.11.2026 (UI-Abgleich): Bewertungsbogen der Zeile, in der man gerade steht,
        # wie in der Ansicht Teilnehmer.
        self.bewertungsbogen_btn = QPushButton("Bewertungsbogen (PDF)…")
        self.bewertungsbogen_btn.setToolTip("Bewertungsbogen für den Teilnehmer der aktuellen Zeile")
        self.bewertungsbogen_btn.setEnabled(False)
        self.bewertungsbogen_btn.clicked.connect(self._bewertungsbogen_exportieren)
        self.ablageort_btn = QPushButton("Ordner mit Ausdrucken öffnen", self)
        self.ablageort_btn.hide()
        self.ablageort_btn.clicked.connect(lambda: _ablageort_ordner_oeffnen(self, self._ablageort))
        self.aktionen_btn = QPushButton("Weitere Aktionen")
        self.aktionen_btn.setMenu(self._aktionen_menue())
        self.tabelle.currentCellChanged.connect(lambda *_: self._bewertungsbogen_knopf_aktualisieren())
        _kontextmenue_aus_knoepfen(
            self.tabelle, [self.bewertungsbogen_btn, None, speichern_btn, aktualisieren_btn],
            allgemein=(speichern_btn, aktualisieren_btn), zusatz=self.notiz_menue_eintraege)

    def _aktionen_menue(self) -> QMenu:
        menue = QMenu(self)
        menue.addAction(self.aktualisieren_btn.text(), self.aktualisieren_btn.click)
        # O6: Sortieren nach jeder Spalte, auch mit der Tastatur.
        sortieren = menue.addMenu("Sortieren nach")
        self._sortieraktionen = {}
        for spalte, name in KOPFNAMEN.items():
            aktion = sortieren.addAction(name, lambda s=spalte: self._spalte_geklickt(s))
            aktion.setCheckable(True)
            self._sortieraktionen[spalte] = aktion
        sortieren.aboutToShow.connect(self._sortiermenue_auffrischen)
        menue.addSeparator()
        # UX-Test 27.12.2026: Der Bericht nach „Ergebnisse der Richter holen“ war nach dem Schließen weg.
        self.web_bericht_aktion = menue.addAction("Letzter Bericht vom Holen…", self._letzten_web_bericht_zeigen)
        self.web_bericht_aktion.setEnabled(False)
        menue.aboutToShow.connect(self._web_bericht_aktion_auffrischen)
        menue.addAction(self.ablageort_btn.text(), self.ablageort_btn.click)
        return menue

    def _web_bericht_aktion_auffrischen(self) -> None:
        import desktop_web  # erst hier: Beim Laden der Module bräuchten sich beide gegenseitig
        self.web_bericht_aktion.setEnabled(desktop_web.gibt_letzten_bericht(self.conn))

    def _letzten_web_bericht_zeigen(self) -> None:
        import desktop_web
        desktop_web.letzten_bericht_zeigen(self, self.conn)

    def _sortiermenue_auffrischen(self) -> None:
        for spalte, aktion in self._sortieraktionen.items():
            aktion.setChecked(spalte == self._sortierspalte)

    def _hinweise_aufbauen(self) -> None:
        self.feld_hinweis = FeldHinweis(self.tabelle)
        self.tabelle.feld_geschlossen.connect(self.feld_hinweis.hide)
        zeilen_melder.geaendert.connect(self._zeilen_gewechselt)
        self.klick_waechter = _KlickWaechter(self)
        self.tabelle.feld_geschlossen.connect(lambda: self.klick_waechter.wachen(False))
        self.status_label = MeldeLabel()
        self.status_label.geaendert.connect(self._fuss_auffrischen)
        # Eigenes Label für den Komma-Hinweis (N6): orange und fett über ein Stylesheet statt
        # Rich Text im status_label, das seit S-1 nur Klartext zeigt (Desktop-Prüfung
        # 14.10.2026, Teil 3 Nr. 2 - vorher stand das rohe <span…> in der Statuszeile).
        self.hinweis_label = QLabel("")
        self.hinweis_label.setTextFormat(Qt.PlainText)
        self.hinweis_label.setWordWrap(True)
        self.hinweis_label.hide()
        self._eingabe_hinweis: str | None = None
        self._zu_hoch_hinweis: str | None = None  # Hinweis vom Tippen (T4), siehe _hinweise_zeigen
        # Ergebnis eines Speicherns aus einer anderen Ansicht, bei dem etwas offen blieb; steht nach der Rückkehr da.
        self._speichern_rest_meldung: str | None = None
        # UX-Test 03.11.2026, X7: eigenes Label für Werte über dem Maximum (je Teilnehmer-ID).
        self.zu_hoch_label = QLabel("")
        self.zu_hoch_label.setTextFormat(Qt.PlainText)
        self.zu_hoch_label.setWordWrap(True)
        self.zu_hoch_label.hide()
        self._zu_hoch_je_teilnehmer: dict[int, str] = {}

    def _layout_aufbauen(self) -> None:
        titel = QLabel("Ergebnisse eintragen")
        titel.setObjectName("ansichtTitel")
        zaehlung = QHBoxLayout()
        zaehlung.setSpacing(4)
        zaehlung.addWidget(self.zaehler_label)
        zaehlung.addWidget(self.alle_zeigen_btn)
        zaehlung.addStretch()
        titelblock = QVBoxLayout()
        titelblock.setSpacing(0)
        titelblock.addWidget(titel)
        titelblock.addLayout(zaehlung)
        kopf_zeile = QHBoxLayout()
        kopf_zeile.addLayout(titelblock, 1)
        for knopf in (self.aktionen_btn, self.rueck_btn, self.speichern_btn):
            kopf_zeile.addWidget(knopf, 0, Qt.AlignVCenter)

        filter_zeile = QHBoxLayout()
        filter_zeile.setContentsMargins(10, 0, 10, 0)
        filter_zeile.addWidget(self.filter_name)
        filter_zeile.addWidget(self.filter_combo)
        filter_zeile.addStretch()
        filter_zeile.addWidget(self.chip_alle)
        filter_zeile.addWidget(self.chip_offen)
        karte = QFrame()
        karte.setObjectName("karte")
        inhalt = QVBoxLayout(karte)
        inhalt.setContentsMargins(1, 7, 1, 1)
        inhalt.setSpacing(6)
        inhalt.addLayout(filter_zeile)
        inhalt.addWidget(self.tabelle, 1)

        # Fußzeile: Anleitung, Meldung oder Hinweis zur Eingabe an derselben Stelle (_fuss_auffrischen), mit
        # Platz für zwei Zeilen, damit die Tabelle dabei nicht springt.
        self.erklaerung_label = QLabel(_ANLEITUNG)
        self.erklaerung_label.setObjectName("leise")
        self.erklaerung_label.setWordWrap(True)
        self.meldung = QFrame()
        self.meldung.setObjectName("ergebnisMeldung")
        self.melde_rueck_btn = QPushButton("Rückgängig")
        self.melde_rueck_btn.clicked.connect(self.rueckgaengig)
        meldezeile = QHBoxLayout(self.meldung)
        meldezeile.setContentsMargins(12, 2, 8, 2)
        meldezeile.addWidget(self.status_label, 1)
        meldezeile.addWidget(self.melde_rueck_btn)
        self.meldung.hide()
        self.fuss = QWidget()
        fuss_inhalt = QVBoxLayout(self.fuss)
        fuss_inhalt.setContentsMargins(0, 0, 0, 0)
        for teil in (self.erklaerung_label, self.meldung, self.hinweis_label):
            fuss_inhalt.addWidget(teil)
        fuss_zeile = QHBoxLayout()
        fuss_zeile.setSpacing(12)
        fuss_zeile.addWidget(self.fuss, 1)
        fuss_zeile.addWidget(self.bewertungsbogen_btn, 0, Qt.AlignVCenter)

        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        layout.addLayout(kopf_zeile)
        layout.addWidget(karte, 1)
        layout.addWidget(self.zu_hoch_label)
        layout.addLayout(fuss_zeile)

        reihenfolge = (self.filter_name, self.filter_combo, self.chip_alle, self.chip_offen, self.tabelle,
                       self.melde_rueck_btn, self.bewertungsbogen_btn, self.aktionen_btn, self.rueck_btn,
                       self.speichern_btn, self.alle_zeigen_btn)
        for vorher, nachher in zip(reihenfolge, reihenfolge[1:]):
            QWidget.setTabOrder(vorher, nachher)

    def _fuss_auffrischen(self) -> None:
        """Zeigt in der Fußzeile den Hinweis zur Eingabe, sonst die letzte Meldung, sonst die Anleitung."""
        hinweis = not self.hinweis_label.isHidden()
        meldung = not hinweis and bool(self.status_label.text())
        self.melde_rueck_btn.setVisible(self._rueckgaengig_zeigen and self.rueck_btn.isEnabled())
        self.meldung.setVisible(meldung)
        self.erklaerung_label.setVisible(not hinweis and not meldung)

    def _von_hand_speichern(self) -> None:
        """Knopf und Strg+S: Steht noch eine gewählte Disqualifikation in der offenen Auswahlliste, fragt sie wie
        bei der Auswahl (Wechsel der Ansicht, Beenden und Demo rufen alle_speichern und fragen nie)."""
        self.tabelle.offenen_editor_beenden(fragen=True)
        self._dq_offen_nachholen(fragen=True)
        self.alle_speichern()
        self._unlesbar_entfallen.clear()
        self._eingabe_hinweis_ausblenden()  # sonst verdeckt er, ob gespeichert wurde

    def hat_ungespeicherte_aenderungen(self) -> bool:
        """True, wenn mindestens eine Zeile von den zuletzt geladenen/gespeicherten
        Werten abweicht - z.B. um beim Wechsel der Ansicht vor Datenverlust zu warnen. Ein offenes
        Eingabefeld wird vorher übernommen. Zählt auch eine DQ-Änderung an einem zurückgezogenen Start, aber nicht,
        was sich nicht speichern lässt, weil es keine ganze Zahl ist (abgelehnte_eingabe)."""
        self.tabelle.offenen_editor_beenden()
        if self._dq_ohne_zeile or self._dq_offen:
            return True
        for row in range(len(self._teilnehmer_je_zeile)):
            if self._zeile_ist_ungespeichert(row):
                return True
        return False

    # --- Zellwert-Schnittstelle (offene Punkte O7, 19.10.2026) ------------------------
    # Für Tests, Demoprüfung und Screenshots: Werte und Zustände je Zeile und Disziplin,
    # ohne die Darstellung der Zellen zu kennen. `feld` ist "suche" oder "anzeige"; Punkte
    # sind Texte wie in der Eingabe ("" = noch nicht eingetragen). Eine Disziplin, die in der
    # Zeile nicht erfasst wird (ED: nur die eigene), ergibt KeyError.

    _FELDER = ("suche", "anzeige")

    def zeilenanzahl(self) -> int:
        return len(self._teilnehmer_je_zeile)

    def teilnehmer_der_zeile(self, zeile: int) -> dict:
        """Stammdaten des Teilnehmers in `zeile` (Reihenfolge wie angezeigt)."""
        return self._teilnehmer_je_zeile[zeile]

    def zeile_von(self, teilnehmer_id: int) -> int | None:
        """Tabellenzeile eines Teilnehmers oder None, wenn er nicht in der Liste steht (z. B.
        „keine Teilnahme“). Per Filter ausgeblendete Zeilen werden gefunden."""
        return next((row for row, t in enumerate(self._teilnehmer_je_zeile) if t["id"] == teilnehmer_id), None)

    def zeile_zeigen(self, zeile: int, spalte: int = 0) -> None:
        """Scrollt die Zeile (oder eine Zelle darin) in den sichtbaren Bereich (Demoprüfung)."""
        self.tabelle.scrollTo(self.tabelle.model().index(zeile, spalte))

    def erfassbare_disziplinen(self, zeile: int) -> list[str]:
        """Disziplinen, für die die Zeile Punktezellen hat (ED: nur die eigene, DK: alle)."""
        return list(self._boxen_je_zeile[zeile])

    def spalte_bearbeitbar(self, zeile: int, spalte: int) -> bool:
        """Sieht in der Tabelle selbst nach, ob die Zelle eine Punktezelle ist (Flag
        ItemIsEditable; eine DQ/Abbruch-Sperre ändert daran nichts). Für ED-fremde
        Disziplinen („–“) muss das False sein - auch nachdem eine Zeile von DK auf ED
        umgestellt oder umsortiert wurde."""
        item = self.tabelle.item(zeile, spalte)
        return item is not None and bool(item.flags() & Qt.ItemIsEditable)

    def zellrechteck(self, zeile: int, spalte: int) -> QRect:
        """Rechteck der Zelle in Koordinaten von tabelle.viewport() (Demoprüfung)."""
        return self.tabelle.visualRect(self.tabelle.model().index(zeile, spalte))

    def _punktefeld(self, zeile: int, disziplin: str, feld: str) -> _PunkteItem:
        return self._boxen_je_zeile[zeile][disziplin][self._FELDER.index(feld)]

    def punkte(self, zeile: int, disziplin: str) -> tuple[str, str]:
        """(Suche, Anzeige) der Zellen (ein offenes Eingabefeld wird vorher übernommen); bei einer Eingabe, die keine
        ganze Zahl ist, der Wert darunter."""
        self.tabelle.offenen_editor_beenden()
        suche_feld, anzeige_feld = self._boxen_je_zeile[zeile][disziplin]
        return suche_feld.text(), anzeige_feld.text()

    def punkte_eintragen(self, zeile: int, disziplin: str, suche: str | int | None = None,
                         anzeige: str | int | None = None) -> None:
        """Trägt Punkte ein wie eine Eingabe des Anwenders (None = Feld unverändert lassen).
        Der Wert gilt sofort als übernommen; Gültigkeitsprüfung beim Tippen siehe
        zelle_bearbeiten."""
        self.tabelle.offenen_editor_beenden()
        for feld, wert in (("suche", suche), ("anzeige", anzeige)):
            if wert is not None:
                self.punkte_setzen(zeile, self._punktefeld(zeile, disziplin, feld).column(), str(wert))

    def status(self, zeile: int) -> tuple[bool, bool]:
        """(Disqualifiziert, Abbruch) wie angezeigt."""
        dq_box, abbruch_box = self._status_boxen_je_zeile[zeile]
        return dq_box.isChecked(), abbruch_box.isChecked()

    def abbruch_grund(self, zeile: int) -> str | None:
        """R7: angezeigter Abbruchgrund (Code aus shs_core.ALLE_ABBRUCH_CODES, "ohne_grund" oder None)."""
        return self._status_boxen_je_zeile[zeile][1].grund()

    def dq_grund(self, zeile: int) -> str | None:
        """PO5: angezeigter Grund der Disqualifikation (Code aus DQ_GRUENDE, "ohne_grund" oder None)."""
        return self._status_boxen_je_zeile[zeile][0].grund()

    def status_setzen(self, zeile: int, dq: bool | str | None = None, abbruch: bool | str | None = None) -> None:
        """Setzt Disqualifiziert/Abbruch wie eine Auswahl des Anwenders (None = unverändert).
        Ein Code (Abbruch: shs_core.ALLE_ABBRUCH_CODES, R7; Disqualifiziert: DQ_GRUENDE, PO5)
        wählt einen Grund, True/False wie ein Häkchen (True = ohne Grund). Eine Disqualifikation gilt ohne
        Rückfrage auch für die weiteren betroffenen Starts (db_disqualifikation)."""
        self.tabelle.offenen_editor_beenden()
        dq_box, abbruch_box = self._status_boxen_je_zeile[zeile]
        if dq is not None:
            self._dq_setzen(self._teilnehmer_je_zeile[zeile]["id"], dq_aus_eingabe(dq, dq_box.grund()))
        if isinstance(abbruch, str):
            abbruch_box.setGrund(abbruch)
        elif abbruch is not None:
            abbruch_box.setChecked(abbruch)

    def _status_der_zeile(self, row: int) -> tuple[str | None, str | None]:
        """(DQ-Grund, Abbruchgrund) wie angezeigt - Vergleichsform zu
        _status_geladen_je_zeile (R7, PO5); je None, "ohne_grund" oder ein Code."""
        dq_box, abbruch_box = self._status_boxen_je_zeile[row]
        return dq_box.grund(), abbruch_box.grund()

    def _punkte_gesperrt(self, status: tuple[str | bool | None, str | None]) -> bool:
        """Punkte gesperrt bei Disqualifiziert und (nur nach der bisherigen PO) Abbruch ohne Grund;
        mit Grund gilt eine Teilbewertung, die Punkte bleiben eingebbar (R7, Marco 01.11.2026).
        Ab der neuen PO zählt auch ein Abbruch ohne Grund als Teilbewertung (Marco 15.12.2026)."""
        return bool(status[0]) or (status[1] == _ABBRUCH_OHNE_GRUND and not self._neue_po)

    def zelle_gesperrt(self, zeile: int, disziplin: str) -> bool:
        """True, solange BEIDE Punktezellen der Disziplin wegen Disqualifiziert/Abbruch
        gesperrt sind (leer sind sie dann ebenfalls, siehe punkte())."""
        return not any(f.isEnabled() for f in self._boxen_je_zeile[zeile][disziplin])

    def zeile_ungespeichert(self, zeile: int) -> bool:
        """True, wenn die Zeile vom zuletzt gespeicherten Stand abweicht (gelb markiert)."""
        self.tabelle.offenen_editor_beenden()
        return self._zeile_ist_ungespeichert(zeile)

    def offen_bei(self, teilnehmer_id: int) -> bool:
        """Steht bei diesem Start etwas, das nicht gespeichert ist, auch wenn es keine ganze Zahl ist („45,“)?"""
        zeile = self.zeile_von(teilnehmer_id)
        return (teilnehmer_id in self._dq_offen or teilnehmer_id in self._dq_ohne_zeile
                or zeile is not None and (self.zeile_ungespeichert(zeile) or bool(self._unlesbare_der_zeile(zeile)))
                or any(tid == teilnehmer_id for tid, _spalte in self._unlesbar_entfallen))

    def zellzustand(self, zeile: int, disziplin: str, feld: str) -> dict:
        """Darstellungszustand einer Punktezelle: `zu_hoch` (roter Rahmen), `tooltip` und
        `hintergrund` (Farbe der Markierung „ungespeichert“ als „#rrggbb“, kleingeschrieben;
        None, solange die Zeile nicht ungespeichert ist)."""
        self.tabelle.offenen_editor_beenden()
        item = self._punktefeld(zeile, disziplin, feld)
        return {
            "zu_hoch": bool(item.data(_ZU_HOCH_ROLLE)),
            "tooltip": item.toolTip(),
            "hintergrund": item.background().color().name().lower() if item.data(_UNGESPEICHERT_ROLLE) else None,
        }

    def zelle_bearbeiten(self, zeile: int, disziplin: str, feld: str) -> QLineEdit:
        """Macht die Punktezelle zur aktuellen Zelle, öffnet ihr Eingabefeld und gibt es mit
        Fokus zurück - für Tastatur-Tests (Validator, Komma-Hinweis, Tab/Enter). Nur für
        Tasten und Fokus gedacht, Werte über punkte()/punkte_eintragen()."""
        item = self._punktefeld(zeile, disziplin, feld)
        self.tabelle.scrollToItem(item)
        self.tabelle.setCurrentItem(item)
        self.tabelle.editItem(item)
        editor = self.tabelle.indexWidget(self.tabelle.model().index(item.row(), item.column()))
        if editor is None:
            raise ValueError(f"Zelle {disziplin}/{feld} in Zeile {zeile} lässt sich nicht bearbeiten (gesperrt?)")
        editor.setFocus()
        return editor

    def aktualisieren(self) -> None:
        """Baut die Tabelle komplett neu aus der Datenbank auf (verwirft dabei nicht
        gespeicherte Änderungen!) und aktualisiert den Filter. Wird beim ersten Öffnen
        sowie über „Liste neu laden“ aufgerufen. Die zuletzt per Spaltenklick
        gewählte Sortierung bleibt dabei erhalten (siehe _zeilen_aufbauen)."""
        self._neu_laden()

    def aktualisieren_falls_geaendert(self) -> None:
        """Wie aktualisieren(), aber nur, wenn sich die Datenbank seit dem letzten Aufbau
        geändert hat (für den Wechsel der Ansicht). Lasttest 16.10.2026: Der Neuaufbau kostete bei
        1000 Teilnehmern rund 5 s (damals ein Eingabefeld je Zelle; seit O8 deutlich weniger,
        siehe Fortschritt.md)."""
        stand = self._datenstand()
        if stand is not None and stand == self._geladener_datenstand:
            # Wie nach einem Neuaufbau: alte Status- und Komma-Hinweise ausblenden.
            self._eingabe_hinweis_ausblenden()
            self._status_nach_rueckkehr()
            return
        self.aktualisieren()

    def _datenstand(self) -> tuple[int, int] | None:
        """Kennung des Datenstands: total_changes zählt die geänderten Zeilen über diese
        Verbindung (auch aus anderen Ansichten, zurückgerollte eingeschlossen), PRAGMA
        data_version die Commits anderer Verbindungen (z. B. einer zweiten
        Programminstanz). None, wenn die Datei gerade nicht lesbar ist (gesperrt, Stick
        abgezogen) - dann wird wie bisher neu aufgebaut, Fehler meldet der Neuaufbau."""
        try:
            return self.conn.total_changes, self.conn.execute("PRAGMA data_version").fetchone()[0]
        except sqlite3.Error:
            return None

    def _neu_laden(self, werte_override: dict | None = None, status_override: dict | None = None,
                   dq_ohne_zeile: dict | None = None) -> list[str]:
        """Gemeinsamer Kern von aktualisieren() (ohne Overrides) und
        aktualisieren_eingaben_erhalten() (mit den noch ungespeicherten Eingaben). Liefert die verworfenen
        Eingaben wie _zeilen_aufbauen."""
        # Erst alles lesen, dann ändern: Nach einem Lesefehler passten sonst Zeilen und Eingaben nicht mehr zusammen.
        # Der Datenstand gilt von vor dem Lesen, damit eine Änderung währenddessen beim nächsten Wechsel der
        # Ansicht noch einen Neuaufbau auslöst.
        datenstand = self._datenstand()
        # PO4: Abbruchgründe und ihre Einträge hängen vom Datum der Veranstaltung ab.
        neue_po = neue_po_gilt_fuer_veranstaltung(self.conn)
        teilnehmer = list_teilnehmer(self.conn, nur_teilnehmende=True)
        ergebnis_rows = ergebnisse_je_teilnehmer(self.conn)
        pruefungen = alle_leistungsklassen(self.conn)

        self._geladener_datenstand = datenstand
        if werte_override is None:  # Eingaben verworfen
            self._dq_offen.clear()
            self._speichern_rest_meldung = None
        self._neue_po = neue_po
        zelle = self._gewaehlte_zelle()
        bisherige = {t["id"]: t for t in self._teilnehmer_je_zeile}
        unlesbare = self._unlesbare_texte()
        self._teilnehmer_je_zeile = teilnehmer
        in_tabelle = {t["id"] for t in teilnehmer}
        self._wer_ohne_zeile.update({tid: start_kurz(t) for tid, t in bisherige.items() if tid not in in_tabelle})
        if self._sortierspalte in _SORTIERSPALTEN_AUS_STAMMDATEN:
            # Sortierung nach Stammdaten: vor dem Aufbau sortieren, dann nur EIN Aufbau
            # (Desktop-Prüfung 14.10.2026, Teil 3 Nr. 6).
            self._teilnehmer_je_zeile.sort(
                key=lambda t: self._sortierschluessel_teilnehmer(t, self._sortierspalte),
                reverse=not self._sortieraufsteigend,
            )
        status_eingaben = self._dq_nach_neuladen(status_override, dq_ohne_zeile, ergebnis_rows)
        verworfen = self._zeilen_aufbauen(ergebnis_rows, werte_override, status_eingaben)
        # Codeprüfung 22.09., G9: list_teilnehmer() liefert immer die DB-Reihenfolge -
        # ohne erneutes Anwenden ging die per Spaltenklick gewählte Sortierung hier
        # verloren, während _sortierspalte/_sortieraufsteigend stehen blieben, sodass der
        # nächste Klick auf dieselbe Spalte die Richtung "umkehrte", obwohl die Tabelle gar
        # nicht (mehr) danach sortiert war. Erst nach dem Aufbau sortieren, weil einige
        # Sortierschlüssel (Punkte, DQ/Abbruch, Status) aus den Zeilen-Widgets gelesen
        # werden; die Werte stammen hier frisch aus der DB (bzw. aus den Overrides), es geht
        # also nichts verloren.
        if self._sortierspalte is not None and self._sortierspalte not in _SORTIERSPALTEN_AUS_STAMMDATEN:
            verworfen += self._sortieren_und_neu_aufbauen(ergebnis_rows)
        self._unlesbare_ohne_feld_entfernen(unlesbare)
        # Auch gemerkte Disqualifikationen zurückgezogener Starts, deren Meldung inzwischen gelöscht ist.
        dq_entfallen = {tid: wert for tid, wert in (dq_ohne_zeile or {}).items() if tid not in ergebnis_rows}
        dq_entfallen.update(self._dq_offen_ohne_zeile(ergebnis_rows))
        verworfen += self._entfallene_eingaben(bisherige, ergebnis_rows, werte_override or {}, status_override or {},
                                               dq_entfallen)
        self._zelle_wieder_waehlen(zelle)

        # Filter-Auswahl beim Neuladen nach Möglichkeit beibehalten, statt immer auf
        # "Alle Prüfungen" zurückzuspringen.
        bisherige_auswahl = self.filter_combo.currentText()
        self.filter_combo.blockSignals(True)
        self.filter_combo.clear()
        self.filter_combo.addItem(_ALLE_PRUEFUNGEN)
        self.filter_combo.addItems(pruefungen)
        index = self.filter_combo.findText(bisherige_auswahl)
        self.filter_combo.setCurrentIndex(index if index >= 0 else 0)
        self.filter_combo.blockSignals(False)

        self._rueckgaengig_leeren()
        self._status_nach_rueckkehr()
        self._filter_anwenden()
        return verworfen

    def _zeilen_aufbauen(
        self,
        ergebnis_rows: dict[int, dict],
        werte_override: dict[int, dict[str, tuple[int | None, int | None]]] | None = None,
        status_override: dict[int, tuple[str | None, str | None]] | None = None,
    ) -> list[str]:
        """Baut die Tabellenzeilen aus `self._teilnehmer_je_zeile` (in dessen aktueller
        Reihenfolge) komplett neu auf - gemeinsam genutzt von _neu_laden() (also
        aktualisieren() ohne Overrides und aktualisieren_eingaben_erhalten()) und
        _sortieren_und_neu_aufbauen(). Overrides sind nur die echten, noch nicht
        gespeicherten Abweichungen je Teilnehmer-ID (siehe _eingaben_je_id); alles andere
        kommt aus `ergebnis_rows`, frisch aus der DB. `werte_override`/`status_override` überschreiben
        dabei nur die ANGEZEIGTEN Werte - `_geladen_je_zeile`/`_status_geladen_je_zeile` bleiben trotzdem auf dem
        zuletzt aus der DB gelesenen (= gespeicherten) Stand, damit der
        "ungespeichert"-Vergleich (siehe _zeile_ist_ungespeichert) korrekt bleibt.

        Rückgabe: Teilnehmer, deren ungespeicherte Punkte verworfen wurden, weil inzwischen
        Disqualifiziert/Abbruch gespeichert oder die Disziplin geändert ist - je Eintrag mit
        Grund (für _verworfene_melden)."""
        verworfen: list[str] = []
        werte_override = werte_override or {}
        status_override = status_override or {}
        # Ein noch offenes Eingabefeld gehört zur alten Zeilenbelegung; übernommen ist es
        # (wo nötig) schon über _eingaben_je_id.
        self.tabelle.offenen_editor_beenden(uebernehmen=False)
        with self._intern():
            verworfen = self._zeilen_fuellen(ergebnis_rows, werte_override, status_override)
        # Spaltenbreiten (und Schriftgröße) an den tatsächlichen Inhalt UND die verfügbare
        # Fensterbreite anpassen - siehe _spaltenbreiten_anpassen().
        self._spaltenbreiten_anpassen()
        return verworfen

    @contextlib.contextmanager
    def _intern(self):
        """Zellen ändern, ohne dass _zelle_geaendert darauf reagiert."""
        self._intern_tiefe += 1
        try:
            yield
        finally:
            self._intern_tiefe -= 1

    def _zelle_geaendert(self, item: QTableWidgetItem) -> None:
        """Eine Eingabe des Anwenders (Eingabefeld übernommen, Häkchen geklickt) bzw. von
        punkte_eintragen/status_setzen."""
        if self._intern_tiefe:
            return
        row, col = item.row(), item.column()
        if not 0 <= row < len(self._boxen_je_zeile):
            return
        vorher = self._stand_je_zeile[row]
        if col in (_DQ_SPALTE, _ABBRUCH_SPALTE):
            self._status_umgeschaltet(row)
            self._spaltenbreiten_anpassen()  # ein neuer Grund kann mehr Platz brauchen
        elif col in _PUNKTESPALTEN:
            # Die Übernahme aus dem Eingabefeld ist keine neue Eingabe - ein Komma-Hinweis
            # von gerade eben bleibt stehen (er geht, wenn die nächste Zelle bearbeitet wird).
            self._aktualisiere_zeilenstatus(row, hinweis_ausblenden=not self._aus_editor)
        else:
            return
        self._eingabe_merken(row, col, vorher)

    @staticmethod
    def _maximum_der_spalte(spalte: int) -> int:
        return SUCHE_MAX if any(spalte == paar[0] for paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.values()) else ANZEIGE_MAX

    def _zeilen_fuellen(self, ergebnis_rows, werte_override, status_override) -> list[str]:
        """Kern von _zeilen_aufbauen (läuft unter _intern)."""
        verworfen: list[str] = []
        self._boxen_je_zeile = []
        self._geladen_je_zeile = []
        self._status_boxen_je_zeile = []
        self._status_geladen_je_zeile = []
        self._gesperrte_punkte = {}
        self.aufbau_kennung += 1
        # X7: neu aufbauen - jede Zeile meldet sich beim Füllen selbst wieder an.
        self._zu_hoch_je_teilnehmer.clear()
        self._zu_hoch_label_zeigen()
        self._zustand_je_zeile = [(False, False)] * len(self._teilnehmer_je_zeile)
        self._anzahl_ungespeichert = self._anzahl_fertig = 0
        self._stand_je_zeile = [None] * len(self._teilnehmer_je_zeile)

        self.tabelle.setRowCount(len(self._teilnehmer_je_zeile))
        self._baut_auf = True  # Zähler und Knopf erst am Ende auffrischen
        try:
            for row, t in enumerate(self._teilnehmer_je_zeile):
                eintrag = self._zeile_fuellen(row, t, ergebnis_rows, werte_override, status_override)
                if eintrag is not None:
                    verworfen.append(eintrag)
        finally:
            self._baut_auf = False
        self._name_bedarf = self._namensbreite_je_punkt()
        self._leiste_auffrischen()
        return verworfen

    def _namensbreite_je_punkt(self) -> float:
        """Breite des längsten Eintrags der Namensspalte je Punkt Schriftgröße; gemessen werden nur die
        Einträge mit den meisten Zeichen."""
        schrift = self.tabelle.font()
        breiteste = 0
        for metrik, texte in (
            (QFontMetrics(halbfett(schrift)), {f"{t['nachname']}, {t['vorname']}" for t in self._teilnehmer_je_zeile}),
            (QFontMetrics(kleine_schrift(schrift)),
             {f"{t['rufname_hund']} · {leistungsklasse_label(t)}" for t in self._teilnehmer_je_zeile}),
        ):
            for text in sorted(texte, key=len, reverse=True)[:8]:
                breiteste = max(breiteste, metrik.horizontalAdvance(text))
        return breiteste / schrift.pointSizeF()

    def _zeile_fuellen(self, row: int, t: dict, ergebnis_rows, werte_override, status_override) -> str | None:
        """Füllt eine Zeile; liefert den Eintrag für die Meldung „verworfene Eingaben“ oder None."""
        # .get() statt [] - dieselbe Absicherung wie in db.berechne_auswertung() (dort
        # als "Fix 10" dokumentiert): sollte die Teilnehmer/Ergebnisse-1:1-Invariante
        # doch einmal verletzt sein, führt das nur zu leeren Punktefeldern statt zu
        # einem Absturz des gesamten Tabs.
        aktuell = ergebnis_rows.get(t["id"], {})
        zutreffende_disziplinen = ALLE_DISZIPLINEN if t["art"] == "DK" else [t["disziplin"]]
        punkte_override = werte_override.get(t["id"], {})
        nummer = f"Nr. {t['startnummer']} – " if t["startnummer"] is not None else ""
        # Gründe für verworfene Eingaben dieser Person; am Zeilenende zu einem einzigen
        # Eintrag zusammengeführt (offener Punkt 18.10.2026: sonst stünde sie mehrfach da).
        gruende: list[str] = []
        for disziplin in punkte_override:
            if disziplin not in zutreffende_disziplinen:
                # Teil 3 Nr. 5: Disziplin inzwischen geändert - die Eingabe zur alten
                # Disziplin hat keinen Platz mehr und wird gemeldet statt still verworfen.
                gruende.append(f"{disziplin}: Disziplin inzwischen geändert")

        name, hund, pruefung = f"{t['nachname']}, {t['vorname']}", t["rufname_hund"], leistungsklasse_label(t)
        self.tabelle.setItem(row, NR_SPALTE, _info_item(str(t["startnummer"] or "")))
        name_item = _info_item(name)
        name_item.setToolTip(_klartext_tooltip(f"{name}\n{hund} · {pruefung}"))  # die Spalte kann kürzen
        name_item.setData(Qt.AccessibleTextRole, f"{name}, {hund}, {pruefung}")
        self.tabelle.setItem(row, NAME_SPALTE, name_item)
        self.tabelle.setItem(row, HUND_SPALTE, _info_item(hund))
        self.tabelle.setItem(row, PRUEFUNG_SPALTE, _info_item(pruefung))

        boxen, geladen = self._punktezellen_fuellen(row, aktuell, zutreffende_disziplinen, punkte_override)
        self._boxen_je_zeile.append(boxen)
        self._geladen_je_zeile.append(geladen)

        angezeigt_dq, angezeigt_abbruch = self._statuszellen_fuellen(row, t, aktuell, status_override)

        # Punkteeingabe sperren/leeren, wenn Disqualifiziert/Abbruch bereits gesetzt
        # ist (auch direkt nach dem Aufbau, nicht erst bei der nächsten Umschaltung).
        gesperrt = self._punkte_gesperrt((angezeigt_dq, angezeigt_abbruch))
        if punkte_override and gesperrt and t["id"] in self._verdeckte_geladen:
            gruende += self._verdeckte_punkte_uebernehmen(row, t["id"], punkte_override)
        elif punkte_override and gesperrt:
            # Ungespeicherte Punkte, aber inzwischen DQ/Abbruch in der DB - die Eingabe
            # wird verworfen; der Aufrufer meldet das (Marco, 02.10.2026).
            gruende.append("inzwischen „Disqualifiziert“ oder „Abbruch“ gespeichert")
        eintrag = f"{nummer}{t['nachname']}, {t['vorname']} ({'; '.join(gruende)})" if gruende else None
        self._punkteeingabe_sperren(row, gesperrt)
        self._aktualisiere_zeilenstatus(row)
        return eintrag

    def _verdeckte_punkte_uebernehmen(self, row: int, tid: int, punkte_override: dict) -> list[str]:
        """Merkt beim Neuaufbau (Sortieren, Neuladen) die Eingaben eines gesperrten Starts, die in den Zellen
        noch stehen, wie beim Sperren. Sie sind danach nicht zu sehen: Hat sich der gespeicherte Stand seit dem
        Laden geändert, gilt deshalb er, und die Eingabe wird verworfen. Liefert je Fall den Grund für die Meldung."""
        geladen, vorher = self._geladen_je_zeile[row], self._verdeckte_geladen[tid]
        geaendert = [d for d in self._boxen_je_zeile[row]
                     if d in punkte_override and geladen[d] not in (vorher.get(d, geladen[d]), punkte_override[d])]
        self._gesperrte_punkte[row] = {d: (suche.text(), anzeige.text())
                                       for d, (suche, anzeige) in self._boxen_je_zeile[row].items()
                                       if d not in geaendert}
        return [f"{d}: inzwischen andere Punkte gespeichert" for d in geaendert]

    def _punktezellen_fuellen(
        self, row: int, aktuell: dict, zutreffende_disziplinen, punkte_override: dict
    ) -> tuple[dict[str, tuple[_PunkteItem, _PunkteItem]], dict[str, tuple[int | None, int | None]]]:
        """Punktezellen (Suche/Anzeige je Disziplin) einer Zeile; liefert die Zellen und die
        aus der Datenbank geladenen Werte je Disziplin."""
        boxen: dict[str, tuple[_PunkteItem, _PunkteItem]] = {}
        geladen: dict[str, tuple[int | None, int | None]] = {}
        for disziplin in ALLE_DISZIPLINEN:
            spalte_suche, spalte_anzeige = _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin]
            if disziplin not in zutreffende_disziplinen:
                # Disziplin gilt für diesen Teilnehmer nicht (ED) - nicht bearbeitbares „–“.
                # Rückmeldung 23.09.: nach einer Umstellung DK -> ED (oder wenn beim
                # Sortieren eine ED-Zeile auf die Position einer DK-Zeile rutscht) darf
                # keine Punktezelle des früheren Aufbaus stehen bleiben - setItem ersetzt
                # die Zelle vollständig (siehe spalte_bearbeitbar).
                for spalte in (spalte_suche, spalte_anzeige):
                    leer = _info_item("–")
                    leer.setForeground(_farbe("gedaempft"))
                    self.tabelle.setItem(row, spalte, leer)
                continue

            db_spalte_suche, db_spalte_anzeige = DISZIPLIN_SPALTEN[disziplin]
            suche_wert = aktuell.get(db_spalte_suche)
            anzeige_wert = aktuell.get(db_spalte_anzeige)
            angezeigt_suche, angezeigt_anzeige = punkte_override.get(
                disziplin, (suche_wert, anzeige_wert)
            )

            # Leeres Feld = "noch nicht eingetragen" - ohne jede Vorbelegung (weder
            # "0" noch ein Platzhalterzeichen), damit ein versehentlich stehen
            # gelassenes Feld nicht als echte 0-Punkte-Bewertung gespeichert wird.
            suche_feld = _PunkteItem("" if angezeigt_suche is None else str(angezeigt_suche))
            suche_feld.setData(_NOTIZ_ROLLE, aktuell.get(NOTIZ_SPALTEN[disziplin]) or None)  # B20
            self.tabelle.setItem(row, spalte_suche, suche_feld)
            anzeige_feld = _PunkteItem("" if angezeigt_anzeige is None else str(angezeigt_anzeige))
            self.tabelle.setItem(row, spalte_anzeige, anzeige_feld)

            boxen[disziplin] = (suche_feld, anzeige_feld)
            geladen[disziplin] = (suche_wert, anzeige_wert)
        return boxen, geladen

    def _statuszellen_fuellen(self, row: int, t: dict, aktuell: dict,
                              status_override: dict) -> tuple[str | None, str | None]:
        """Zellen Disqualifiziert, Abbruch und Status einer Zeile; liefert die angezeigten Werte
        (DQ-Grund, Abbruchgrund)."""
        # Disqualifiziert/Abbruch (Nutzerwunsch 21.09.): zwei unabhängige Status, beide mit
        # Grund (Abbruch seit R7, Disqualifiziert seit PO5) - _DqItem/_AbbruchItem.
        db_disqualifiziert = _dq_grund_aus_db(aktuell)
        db_abbruch = _abbruch_grund_aus_db(aktuell)  # R7: Grund statt Häkchen
        eingabe_dq, eingabe_abbruch = status_override.get(t["id"], (UNVERAENDERT, UNVERAENDERT))
        angezeigt_dq = db_disqualifiziert if eingabe_dq is UNVERAENDERT else eingabe_dq
        angezeigt_abbruch = db_abbruch if eingabe_abbruch is UNVERAENDERT else eingabe_abbruch

        dq_box = _DqItem(angezeigt_dq, neue_po=self._neue_po)
        self.tabelle.setItem(row, _DQ_SPALTE, dq_box)
        abbruch_box = _AbbruchItem(angezeigt_abbruch, neue_po=self._neue_po)
        self.tabelle.setItem(row, _ABBRUCH_SPALTE, abbruch_box)

        self._status_boxen_je_zeile.append((dq_box, abbruch_box))
        self._status_geladen_je_zeile.append((db_disqualifiziert, db_abbruch))

        self.tabelle.setItem(row, _STATUS_SPALTE, _info_item(""))
        return angezeigt_dq, angezeigt_abbruch

    def resizeEvent(self, event) -> None:  # type: ignore[override]
        super().resizeEvent(event)
        self._spaltenbreiten_anpassen()
        self._anleitung_anpassen()

    def changeEvent(self, event) -> None:  # type: ignore[override]
        super().changeEvent(event)
        if event.type() == QEvent.FontChange and self.isVisible():  # andere Schriftstufe; sonst beim Anzeigen
            self._spaltenbreiten_anpassen()
            self._anleitung_anpassen()

    def showEvent(self, event) -> None:  # type: ignore[override]
        """Nutzerwunsch (22.09.): Ergebniserfassung soll bei maximiertem Fenster ohne
        horizontales Scrollen auf den Bildschirm passen. Ein resizeEvent allein reicht nicht,
        weil dieser Tab beim Maximieren des Fensters inaktiv (nicht die aktuell sichtbare
        Ansicht) sein kann und dann kein zuverlässiges resizeEvent bekommt -
        showEvent fängt den späteren Wechsel zurück auf diesen Tab ab."""
        super().showEvent(event)
        self._spaltenbreiten_anpassen()
        self._anleitung_anpassen()
        if not event.spontaneous():  # Wechsel der Ansicht, nicht das Wiederherstellen des Fensters
            self.filter_name.selectAll()

    def _spaltenbreiten_anpassen(self) -> None:
        """Passt Schriftgröße, Spaltenbreiten und Zeilenhöhe an die verfügbare Breite an (Nutzerwunsch 22.09.:
        ohne Querrollen auf den Bildschirm); wer bei wenig Platz nachgibt, steht in spaltenmasse. Läuft auch nach
        jeder Auswahl eines Grunds, deshalb bei unveränderten Eingaben ohne Wirkung."""
        # Der senkrechte Rollbalken zählt immer mit: Er erscheint erst nach dem Ausmessen, und die Breiten
        # sollen beim Filtern nicht springen.
        platz = self.tabelle.width() - self.tabelle.verticalScrollBar().sizeHint().width()
        schrift = QFont(self.font())
        gruende = {spalte: self._grundformen(spalte) for spalte in self._grund_delegates}
        schluessel = (platz, schrift.key(), self._name_bedarf, gruende, self._sortierspalte)
        if schluessel == self._masse_schluessel:
            return
        self._masse_schluessel = schluessel
        masse = spaltenmasse(platz, schrift, self._name_bedarf, gruende, self._sortierspalte)
        schrift.setPointSizeF(masse.pt)
        if self.tabelle.font() != schrift:
            self.tabelle.setFont(schrift)
        self._zeilenhoehe_anpassen()
        kopf = self.tabelle.horizontalHeader()
        # Fehlt der Platz, rollt die Tabelle quer; mit Strecken drückte Qt „Status“ auf den zu kleinen Rest.
        kopf.setStretchLastSection(masse.passt)
        for spalte, breite in masse.breiten.items():
            self.tabelle.setColumnWidth(spalte, breite)
            if self.tabelle.horizontalHeaderItem(spalte).text() != masse.koepfe[spalte]:
                self.tabelle.horizontalHeaderItem(spalte).setText(masse.koepfe[spalte])
        kopf.setFixedHeight(kopf.sizeHint().height())  # nach den Texten: Sie entscheiden über die Zahl der Zeilen

    def _zeilenhoehe_anpassen(self) -> None:
        kopf, hoehe = self.tabelle.verticalHeader(), zeilenhoehe(self.tabelle.font())
        if kopf.defaultSectionSize() != hoehe:
            kopf.setDefaultSectionSize(hoehe)

    def _zeilen_gewechselt(self) -> None:
        """Einstellung „Zeilen“ geändert: nur die Höhe, ein offenes Feld samt Eingabe und Hinweis bleibt stehen."""
        zeile_halten(self.tabelle, self._zeilenhoehe_anpassen)
        if not self.feld_hinweis.isHidden():
            self._feldhinweis_zeigen(self._hinweis_zeile, self.feld_hinweis.text())

    def _grundformen(self, spalte: int) -> list[list[str]]:
        """Eingetragene Gründe der Spalte, je Grund alle Formen, längste zuerst (siehe _AbbruchDelegate)."""
        i = (_DQ_SPALTE, _ABBRUCH_SPALTE).index(spalte)
        codes = {self._status_boxen_je_zeile[row][i].grund() for row in range(len(self._status_boxen_je_zeile))}
        bezeichnung = _dq_bezeichnung if spalte == _DQ_SPALTE else _abbruch_bezeichnung
        texte = {code: bezeichnung(code) for code in sorted(codes - {None})}
        return [[text, *self._grund_delegates[spalte].kurzformen(code, text)] for code, text in texte.items()]

    def _anleitung_anpassen(self) -> None:
        """Hält in der Fußzeile zwei Zeilen frei und nimmt die kurze Anleitung, wenn die lange nicht hineinpasst."""
        masse = QFontMetrics(self.erklaerung_label.font())
        breite = self.width() - self.bewertungsbogen_btn.sizeHint().width() - 40
        zeilen = masse.boundingRect(QRect(0, 0, max(breite, 1), 1000), int(Qt.TextWordWrap), _ANLEITUNG).height()
        self.erklaerung_label.setText(_ANLEITUNG if zeilen <= 2 * masse.lineSpacing() + 2 else _ANLEITUNG_KURZ)
        self.fuss.setMinimumHeight(2 * masse.lineSpacing() + 6)

    def _spalte_geklickt(self, spalte: int) -> None:
        """Reagiert auf einen Klick auf eine Spaltenüberschrift: sortiert danach, erneuter
        Klick auf dieselbe Spalte kehrt die Richtung um (siehe Klassen-/Konstruktor-
        Docstring zur Begründung der eigenen Sortierlogik statt Qt-Bordmittel)."""
        if self._sortierspalte == spalte:
            self._sortieraufsteigend = not self._sortieraufsteigend
        else:
            self._sortierspalte = spalte
            self._sortieraufsteigend = True
        self.tabelle.horizontalHeader().setSortIndicator(
            spalte, Qt.AscendingOrder if self._sortieraufsteigend else Qt.DescendingOrder
        )
        zelle = self._gewaehlte_zelle()
        verworfen = self._sortieren_und_neu_aufbauen()
        self._zelle_wieder_waehlen(zelle)
        self._filter_anwenden()
        self._verworfene_melden(verworfen)

    def _kopf_geklickt(self, spalte: int) -> None:
        """Klick auf den Kopf: In der Namensspalte zählt das angeklickte Wort (Name, Hund oder Prüfung)."""
        self._spalte_geklickt(self.tabelle.horizontalHeader().gemeinte_spalte(spalte))

    @staticmethod
    def _sortierschluessel_teilnehmer(t: dict, spalte: int):
        """Schlüssel der Stammdaten-Spalten (Start-Nr., Name, Hund, Prüfung); Namen nach
        deutscher Gewohnheit (db.sortierschluessel_text, Teil 3 Nr. 4)."""
        if spalte == 0:
            return t["startnummer"] if t["startnummer"] is not None else -1
        if spalte == 1:
            return sortierschluessel_text(f"{t['nachname']}, {t['vorname']}")
        if spalte == 2:
            return sortierschluessel_text(t["rufname_hund"])
        return pruefung_sortierschluessel(leistungsklasse_label(t))

    def _sortierschluessel_fuer_zeile(self, row: int, spalte: int):
        """Sortierschlüssel für Zeile `row` bezogen auf die VOR dem Sortieren gültige
        Zeilenreihenfolge (self._teilnehmer_je_zeile/_boxen_je_zeile/
        _status_boxen_je_zeile sind zu diesem Zeitpunkt noch nicht umsortiert)."""
        if spalte in _SORTIERSPALTEN_AUS_STAMMDATEN:
            return self._sortierschluessel_teilnehmer(self._teilnehmer_je_zeile[row], spalte)
        if spalte == _DQ_SPALTE:
            return self._status_boxen_je_zeile[row][0].isChecked()
        if spalte == _ABBRUCH_SPALTE:
            return self._status_boxen_je_zeile[row][1].text()
        if spalte == _STATUS_SPALTE:
            item = self.tabelle.item(row, spalte)
            return item.text() if item is not None else ""
        for disziplin, (spalte_suche, spalte_anzeige) in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items():
            if spalte not in (spalte_suche, spalte_anzeige):
                continue
            boxen = self._boxen_je_zeile[row].get(disziplin)
            if boxen is None:
                return -1
            feld = boxen[0] if spalte == spalte_suche else boxen[1]
            wert = self._feldwert(feld)
            return wert if wert is not None else -1
        return ""

    def _sortieren_und_neu_aufbauen(self, ergebnis_rows: dict[int, dict] | None = None) -> list[str]:
        """Sortiert self._teilnehmer_je_zeile nach der zuletzt gewählten Spalte/Richtung
        und baut die Tabelle neu auf - sichert VORHER die aktuellen (ggf. noch nicht
        gespeicherten) Eingaben je Teilnehmer-ID, damit beim Neuaufbau keine ungespeicherte
        Eingabe verloren geht (siehe Klassen-/Konstruktor-Docstring). Ohne `ergebnis_rows`
        liest sie die Ergebnisse neu."""
        if ergebnis_rows is None:
            ergebnis_rows = ergebnisse_je_teilnehmer(self.conn)
        werte_je_id, status_je_id = self._eingaben_je_id()

        reihenfolge = sorted(
            range(len(self._teilnehmer_je_zeile)),
            key=lambda row: self._sortierschluessel_fuer_zeile(row, self._sortierspalte),
            reverse=not self._sortieraufsteigend,
        )
        vorher = self._gespeicherter_stand()
        self._teilnehmer_je_zeile = [self._teilnehmer_je_zeile[i] for i in reihenfolge]

        verworfen = self._zeilen_aufbauen(ergebnis_rows, werte_je_id, status_je_id)
        if self._gespeicherter_stand() != vorher:
            self._rueckgaengig_leeren()  # inzwischen anderswo gespeichert: Zurücknehmen brächte alte Werte zurück
        return verworfen

    def _gewaehlte_zelle(self) -> tuple[int, int] | None:
        """Teilnehmer-ID und Spalte der gewählten Zelle; vor jedem Umordnen der Zeilen zu lesen."""
        zeile = self.tabelle.currentRow()
        if not 0 <= zeile < len(self._teilnehmer_je_zeile):
            return None
        return self._teilnehmer_je_zeile[zeile]["id"], self.tabelle.currentColumn()

    def _zelle_wieder_waehlen(self, zelle: tuple[int, int] | None) -> None:
        """Nach dem Umordnen bleibt die gewählte Zelle beim selben Start, nicht in derselben Zeile; gibt es ihn
        nicht mehr, ist keine gewählt. Der sichtbare Ausschnitt bleibt stehen."""
        rollbalken = self.tabelle.verticalScrollBar()
        stelle = rollbalken.value()
        zeile = self.zeile_von(zelle[0]) if zelle is not None else None
        # Erst aufheben: Eine inzwischen gesperrte Zelle nimmt Qt nicht an, sonst bliebe ein fremder Start gewählt.
        self.tabelle.setCurrentCell(-1, -1)
        if zeile is not None:
            self.tabelle.setCurrentCell(zeile, zelle[1])
            if self.tabelle.currentRow() != zeile:
                self.tabelle.setCurrentCell(zeile, NAME_SPALTE)
        rollbalken.setValue(stelle)

    def _eingaben_je_id(self) -> tuple[dict, dict]:
        """Nur die tatsächlich noch NICHT gespeicherten Eingaben (Punkte je Disziplin,
        DQ-Häkchen/Abbruchgrund) je Teilnehmer-ID - als Overrides für _zeilen_aufbauen().
        Bewusst nicht einfach alle angezeigten Werte: _zeilen_aufbauen() liest die
        gespeicherten Werte frisch aus der DB, ein unveränderter, aber veralteter
        Anzeigewert würde sonst als "ungespeichert" gelten und beim nächsten Speichern
        einen inzwischen anders gespeicherten Wert (z. B. aus dem Web zurückgeholte
        Ergebnisse) überschreiben oder löschen (Befund Nachprüfung 02.10.2026). Aus demselben Grund steht
        im Status UNVERAENDERT, wo nur der andere der beiden (Disqualifiziert, Abbruch) geändert ist."""
        self.tabelle.offenen_editor_beenden()
        werte_je_id: dict = {}
        status_je_id: dict = {}
        self._verdeckte_geladen = {}
        for row, t in enumerate(self._teilnehmer_je_zeile):
            status = self._status_der_zeile(row)
            if status != self._status_geladen_je_zeile[row]:
                status_je_id[t["id"]] = tuple(UNVERAENDERT if neu == alt else neu for neu, alt in
                                              zip(status, self._status_geladen_je_zeile[row]))
            if self._punkte_gesperrt(status):
                # Punktefelder sind gesperrt/geleert - nur gemerkte, noch offene Punkte übernehmen
                offen = self._offene_verdeckte_punkte(row)
                if offen:
                    werte_je_id[t["id"]] = offen
                    self._verdeckte_geladen[t["id"]] = dict(self._geladen_je_zeile[row])
                continue
            geladen = self._geladen_je_zeile[row]
            for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[row].items():
                angezeigt = (self._feldwert(suche_feld), self._feldwert(anzeige_feld))
                if angezeigt != geladen[disziplin]:
                    werte_je_id.setdefault(t["id"], {})[disziplin] = angezeigt
        return werte_je_id, status_je_id

    def aktualisieren_eingaben_erhalten(self, meldungen: bool = True) -> None:
        """Lädt die Teilnehmerliste neu aus der Datenbank, behält dabei aber noch nicht
        gespeicherte Eingaben bei (Befund aus der Verifikation "keine Teilnahme",
        02.10.2026): Wurde beim Wechsel das Speichern abgelehnt, lud die Ansicht vorher
        gar nicht neu - ein inzwischen als "keine Teilnahme" markierter (oder neu
        angelegter) Teilnehmer blieb bis „Liste neu laden“ fälschlich drin bzw.
        fehlte. Eingaben zu Teilnehmern, die nicht mehr in der Liste stehen, entfallen - außer (ab der neuen
        PO) eine geänderte Disqualifikation, die auch zurückgezogene Starts trifft. Verworfenes nennt ein
        Fenster, mit meldungen=False nur das Protokoll."""
        werte, status = self._eingaben_je_id()
        verworfen = self._neu_laden(werte, status, self._dq_ohne_zeile)
        if meldungen:
            self._verworfene_melden(verworfen)
        else:
            self._verworfene_protokollieren(len(set(verworfen)))

    def _entfallene_eingaben(self, bisherige: dict[int, dict], ergebnis_rows: dict[int, dict], werte: dict,
                             status: dict, dq_entfallen: dict[int, str | None]) -> list[str]:
        """Nach dem Neuaufbau: je Start, der keine Zeile mehr hat (Meldung zurückgezogen oder gelöscht), ein Eintrag
        mit allen Eingaben, die damit entfallen (Marco 24.12.2026, vorher ohne Meldung). `bisherige`: Teilnehmer
        der Zeilen vor dem Neuaufbau, `werte` und `status` wie in _eingaben_je_id, `dq_entfallen`: DQ-Werte ohne
        Zeile, die nicht mehr gelten. Was schon genauso gespeichert ist oder in _dq_ohne_zeile weiter gilt, wird
        nicht genannt."""
        in_tabelle = {t["id"] for t in self._teilnehmer_je_zeile}
        eintraege = []
        for tid in dict.fromkeys((*bisherige, *dq_entfallen)):
            if tid in in_tabelle:
                continue
            gespeichert = ergebnis_rows.get(tid, {})
            teile = []
            for disziplin, (suche, anzeige) in werte.get(tid, {}).items():
                if gespeichert and (suche, anzeige) == tuple(gespeichert.get(s) for s in DISZIPLIN_SPALTEN[disziplin]):
                    continue
                punkte = "/".join("–" if wert is None else str(wert) for wert in (suche, anzeige))
                teile.append(f"{disziplin} {'geleert' if punkte == '–/–' else punkte}")
            dq, abbruch = status.get(tid, (UNVERAENDERT, UNVERAENDERT))
            if tid in dq_entfallen or (dq is not UNVERAENDERT and tid not in self._dq_ohne_zeile
                                       and dq != dq_wert(gespeichert)):
                teile.append("Disqualifikation" if dq_entfallen.get(tid, dq) else "Rücknahme der Disqualifikation")
            if abbruch is not UNVERAENDERT and abbruch != _abbruch_grund_aus_db(gespeichert):
                grund = abbruch_statustext(abbruch)
                teile.append("Rücknahme des Abbruchs" if not abbruch else f"Abbruch „{grund}“" if grund else "Abbruch")
            if not teile:
                continue
            wer = self._wer_ohne_zeile.get(tid, "Zurückgezogener Start")
            weg = "zurückgezogen" if tid in ergebnis_rows else "gelöscht"
            eintraege.append(f"{wer}: {'; '.join(teile)} ({_MELDUNG_WEG} {weg})")
        return eintraege

    def _verworfene_melden(self, verworfen: list[str], was: str | None = None) -> None:
        """Hinweis, wenn beim Neuaufbau ungespeicherte Eingaben verworfen wurden, weil für
        den Teilnehmer inzwischen Disqualifiziert/Abbruch gespeichert, die Disziplin geändert,
        bei einem disqualifizierten Start etwas anderes gespeichert oder die Meldung zurückgezogen
        bzw. gelöscht ist (Grund steht je Eintrag dabei). Die Liste kommt als Rückgabewert aus _zeilen_aufbauen (kein
        Zwischenzustand im Objekt). Beim Speichern ebenso für unzulässige Eingaben gesperrter Starts („45,“, 65)."""
        if not verworfen:
            return
        namen = "\n".join(dict.fromkeys(verworfen))
        was = was or ("Eingaben" if _MELDUNG_WEG in namen else "Punkte")
        QMessageBox.information(
            self,
            "Eingaben verworfen",
            f"Folgende noch nicht gespeicherte {was} wurden verworfen:\n\n" + namen,
        )

    def _aktualisieren_mit_rueckfrage(self) -> None:
        """Reagiert auf „Liste neu laden“: warnt vorher, falls dabei
        ungespeicherte Änderungen verloren gingen."""
        if self.hat_ungespeicherte_aenderungen() or self._unlesbare_texte():
            if not _ja_nein(
                self,
                "Ungespeicherte Änderungen",
                "Es gibt noch nicht gespeicherte Ergebnisse. Beim Aktualisieren gehen diese "
                "verloren.\n\nTrotzdem aktualisieren?",
            ):
                return
        self._unlesbar.clear()
        self.aktualisieren()

    def _filter_anwenden(self) -> None:
        """Blendet Zeilen anhand des aktuellen Filters nur aus/ein (setRowHidden),
        statt die Tabelle neu aufzubauen - so bleiben noch nicht gespeicherte
        Eingaben in ausgeblendeten Zeilen erhalten."""
        filter_wert = self.filter_combo.currentText()
        suche = self.filter_name.text().strip()
        nur_offene = self.chip_offen.isChecked() and not suche  # die Suche findet immer alle
        self._anzahl_gezeigt = 0
        for row, t in enumerate(self._teilnehmer_je_zeile):
            passt = (
                filter_wert in (_ALLE_PRUEFUNGEN, "") or leistungsklasse_label(t) == filter_wert
            ) and not (nur_offene and self._zustand_je_zeile[row][1])
            if passt and suche.isdigit():  # genau diese Startnummer, bei „1“ nicht auch 10 bis 19
                passt = str(t["startnummer"] or "") == suche
            elif passt:
                passt = _name_passt(suche, t["nachname"], t["vorname"], t["rufname_hund"])
            self.tabelle.setRowHidden(row, not passt)
            self._anzahl_gezeigt += passt
        aktuelle = self.tabelle.currentRow()
        if aktuelle >= 0 and self.tabelle.isRowHidden(aktuelle):
            # Sonst landete die nächste getippte Zahl ungesehen in der ausgeblendeten Zeile.
            in_tabelle = self.tabelle.hat_fokus()
            self.tabelle.setCurrentCell(-1, -1)
            if in_tabelle:
                self._zur_suche()
        self._leer_label_zeigen()
        self._leiste_auffrischen()
        self._bewertungsbogen_knopf_aktualisieren()

    def _alle_zeigen(self) -> None:
        """Hebt Suche, Prüfungsfilter und „Nur offene“ auf."""
        self.filter_name.clear()
        self.filter_combo.setCurrentIndex(0)
        self.chip_alle.setChecked(True)
        self.filter_name.setFocus()

    def nur_offene_zeigen(self) -> None:
        """Zeigt genau die Starts, bei denen noch etwas fehlt (Sprung aus der Rangliste)."""
        self._alle_zeigen()
        self.chip_offen.setChecked(True)

    def anzahl_ungespeichert(self) -> int:
        """Ungespeicherte Änderungen wie hat_ungespeicherte_aenderungen: ohne Zeilen, in denen nur etwas steht, das
        keine ganze Zahl ist (das nennt abgelehnte_eingabe)."""
        betroffen = {tid for tid, _spalte in self._unlesbar} - set(self._dq_offen)
        zeilen = [zeile for tid in betroffen if (zeile := self.zeile_von(tid)) is not None]
        return self._anzahl_offen() - sum(
            1 for zeile in zeilen if self._zustand_je_zeile[zeile][0] and not self._zeile_ist_ungespeichert(zeile))

    def _anzahl_offen(self) -> int:
        """Gelbe Zeilen; auch Disqualifikationen zurückgezogener Starts und noch nicht eingetragene
        Auswahlen zählen, letztere nur, wenn die Zeile nicht schon zählt."""
        offen = sum(1 for tid in self._dq_offen
                    if (zeile := self.zeile_von(tid)) is None or not self._zustand_je_zeile[zeile][0])
        return self._anzahl_ungespeichert + len(self._dq_ohne_zeile) + offen

    def _leer_label_zeigen(self) -> None:
        leer = bool(self._teilnehmer_je_zeile) and not self._anzahl_gezeigt
        if leer:
            self.leer_label.adjustSize()
            self.leer_label.move(16, 16)
        self.leer_label.setVisible(leer)

    def _leiste_auffrischen(self) -> None:
        """Zähler unter der Überschrift, Knopf „n Änderungen speichern“ und „Nur offene“; ohne Durchlauf durch
        die Zeilen, weil es nach jeder Eingabe läuft."""
        if self._baut_auf:
            return
        alle, fertig, gezeigt = len(self._teilnehmer_je_zeile), self._anzahl_fertig, self._anzahl_gezeigt
        gefiltert = gezeigt < alle
        self.zaehler_label.setText(f"{fertig} von {alle} fertig bewertet" + (f" · {gezeigt} gezeigt" if gefiltert else ""))
        self.alle_zeigen_btn.setVisible(gefiltert)
        self.chip_alle.setText(f"Alle {alle}")
        self.chip_offen.setText(f"Nur offene {alle - fertig}")
        anzahl = self._anzahl_offen()
        self.speichern_btn.setText("Alles gespeichert" if not anzahl else
                                   f"{anzahl} Änderung{'en' if anzahl > 1 else ''} speichern")
        if self.speichern_btn.property("erledigt") != (not anzahl):
            self.speichern_btn.setProperty("erledigt", not anzahl)
            self.speichern_btn.style().unpolish(self.speichern_btn)
            self.speichern_btn.style().polish(self.speichern_btn)

    def _teilnehmer_der_aktuellen_zeile(self) -> dict | None:
        row = self.tabelle.currentRow()
        if row < 0 or row >= len(self._teilnehmer_je_zeile) or self.tabelle.isRowHidden(row):
            return None
        return self._teilnehmer_je_zeile[row]

    def _bewertungsbogen_knopf_aktualisieren(self) -> None:
        t = self._teilnehmer_der_aktuellen_zeile()
        self.bewertungsbogen_btn.setEnabled(t is not None)
        nummer = f" Nr. {t['startnummer']}" if t is not None and t["startnummer"] is not None else ""
        self.bewertungsbogen_btn.setText(f"Bewertungsbogen{nummer} (PDF)…")

    def _bewertungsbogen_exportieren(self) -> None:
        t = self._teilnehmer_der_aktuellen_zeile()
        if t is not None:
            _bewertungsbogen_fuer_teilnehmer(self, self.conn, self._ablageort, self.status_label, t["id"])

    # --- Notizen je Disziplin (B20, Marco 05.12.2026) ---------------------------------------

    def _notiz_disziplin(self, zeile: int, spalte: int) -> str | None:
        """Disziplin der Zelle, wenn sie für den Teilnehmer gilt (keine „–“-Zelle), sonst None."""
        if not 0 <= zeile < len(self._boxen_je_zeile):
            return None
        for disziplin, paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.items():
            if spalte in paar:
                return disziplin if disziplin in self._boxen_je_zeile[zeile] else None
        return None

    def notiz(self, zeile: int, disziplin: str) -> str | None:
        """Angezeigte Notiz der Disziplin (None = keine)."""
        return self._boxen_je_zeile[zeile][disziplin][0].data(_NOTIZ_ROLLE) or None

    def notiz_menue_eintraege(self, index) -> list:
        """Zusatz fürs Rechtsklick-Menü: „Notiz zu <Disziplin> …“ auf jeder Zelle einer Disziplin,
        die für den Teilnehmer gilt - auch ohne Notiz, zum Anlegen."""
        disziplin = self._notiz_disziplin(index.row(), index.column())
        if disziplin is None:
            return []
        zeile, spalte = index.row(), index.column()
        return [(f"Notiz zu {disziplin} …", lambda: self.notiz_bearbeiten(zeile, spalte))]

    def notiz_bearbeiten(self, zeile: int, spalte: int) -> bool:
        """Öffnet die Notiz der Disziplin zum Ansehen/Bearbeiten und speichert sie bei OK sofort.
        Nur die Notizspalte wird geschrieben; ungespeicherte Punkte bleiben unverändert in der
        Tabelle stehen (kein Neuaufbau). True, wenn gespeichert wurde."""
        disziplin = self._notiz_disziplin(zeile, spalte)
        if disziplin is None:
            return False
        t = self._teilnehmer_je_zeile[zeile]
        bisher = self.notiz(zeile, disziplin) or ""
        dialog = _NotizDialog(self, f"Notiz zu {disziplin} – {t['nachname']}, {t['vorname']}", bisher)
        if not dialog.exec():
            return False
        if dialog.text().strip() == bisher.strip():
            return False
        if getattr(self.conn, "in_transaction", False):
            # Eine fremde, noch offene Transaktion würde sonst unbemerkt mitcommittet.
            QMessageBox.warning(self, "Notiz nicht gespeichert",
                                "Die Datenbank ist gerade mit einer anderen Änderung beschäftigt. "
                                "Bitte die Notiz gleich noch einmal speichern.")
            return False
        stand_vorher = self._datenstand()
        try:
            setze_notiz(self.conn, t["id"], disziplin, dialog.text())
        except (ValueError, sqlite3.Error) as fehler:
            QMessageBox.warning(self, "Notiz nicht gespeichert", str(fehler))
            return False
        if stand_vorher is not None and stand_vorher == self._geladener_datenstand:
            # Eigene Änderung: beim nächsten Wechsel der Ansicht nicht neu aufbauen (das verwürfe
            # ungespeicherte Punkte), wie nach alle_speichern.
            self._geladener_datenstand = self._datenstand()
        with self._intern():
            self._boxen_je_zeile[zeile][disziplin][0].setData(_NOTIZ_ROLLE, dialog.text().strip() or None)
        self._aktualisiere_zeilenstatus(zeile, hinweis_ausblenden=False)
        self.status_label.setText(f"Notiz zu {disziplin} gespeichert.")
        return True

    @staticmethod
    def _feldwert(feld: QTableWidgetItem) -> int | None:
        """Liest eine Punktezelle als Zahl - leer (oder ein durch die Validierung noch
        unvollständiger Zwischenzustand) ergibt None, entspricht also "noch nicht
        eingetragen", ohne dass dafür ein Platzhalterwert im Feld stehen müsste."""
        return ErgebnisTab._textwert(feld.text())

    @staticmethod
    def _textwert(text: str) -> int | None:
        text = text.strip()
        if not text:
            return None
        try:
            return int(text)
        except ValueError:
            return None

    def _zeile_ist_ungespeichert(self, row: int) -> bool:
        status = self._status_der_zeile(row)
        status_geaendert = status != self._status_geladen_je_zeile[row]
        if self._punkte_gesperrt(status):
            # Punkte-Felder sind gesperrt und geleert (siehe _punkteeingabe_sperren) - ihr
            # (leerer) Inhalt sagt nichts über einen noch zu speichernden Punkte-Stand aus,
            # sonst würde eine bereits gespeicherte Disqualifiziert-/Abbruch-Zeile mit
            # weiterhin in der DB stehenden Punkten dauerhaft als "nicht gespeichert"
            # markiert bleiben. Vorher getippte, noch offene Punkte zählen dagegen.
            return status_geaendert or bool(self._offene_verdeckte_punkte(row))
        boxen = self._boxen_je_zeile[row]
        geladen = self._geladen_je_zeile[row]
        punkte_geaendert = any(
            (self._feldwert(suche_feld), self._feldwert(anzeige_feld)) != geladen[disziplin]
            for disziplin, (suche_feld, anzeige_feld) in boxen.items()
        )
        return punkte_geaendert or status_geaendert

    def _offene_verdeckte_punkte(self, row: int) -> dict[str, tuple[int | None, int | None]]:
        """Vor dem Sperren (Disqualifikation, nach alter PO Abbruch ohne Grund) getippte, noch nicht gespeicherte
        Punkte (Suche, Anzeige) je Disziplin; leer bei allen übrigen Zeilen."""
        if not self._punkte_gesperrt(self._status_der_zeile(row)):
            return {}
        gemerkt = {disziplin: (self._textwert(suche), self._textwert(anzeige))
                   for disziplin, (suche, anzeige) in self._gesperrte_punkte.get(row, {}).items()}
        return {disziplin: werte for disziplin, werte in gemerkt.items()
                if werte != self._geladen_je_zeile[row][disziplin]}

    def _status_umgeschaltet(self, row: int) -> None:
        """Reagiert auf eine Änderung von Disqualifiziert (Auswahlliste, PO5) bzw. Abbruch
        (Auswahlliste, R7): sperrt/leert bei Bedarf die Punktezellen dieser Zeile und
        aktualisiert den Gespeichert-Status. Nur beim Übergang gesperrt -> entsperrt werden
        die Felder zuvor wieder mit dem zuletzt aus der DB geladenen Stand befüllt statt leer
        zu bleiben - die Punkte wurden beim Sperren NICHT gelöscht (siehe alle_speichern).
        Bleibt die Zeile offen (z. B. ein Abbruchgrund gewählt oder gewechselt), bleiben
        ungespeicherte Eingaben unangetastet (Verifikation R7, Befund 1).
        B4 (Marco 16.12.2026): Getippte, noch nicht gespeicherte Punkte merkt sich die Zeile beim Sperren und
        setzt sie bei der Rücknahme wieder ein. Seit 23.12.2026 (Marco) werden sie mitgespeichert, nur nicht
        gewertet."""
        sperren = self._punkte_gesperrt(self._status_der_zeile(row))
        war_gesperrt = not any(f.isEnabled() for paar in self._boxen_je_zeile[row].values() for f in paar)
        with self._intern():
            if sperren and not war_gesperrt:
                self._gesperrte_punkte[row] = {
                    disziplin: (suche_feld.text(), anzeige_feld.text())
                    for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[row].items()
                }
            if not sperren and war_gesperrt:
                geladen = self._geladen_je_zeile[row]
                gemerkt = self._gesperrte_punkte.pop(row, {})
                for disziplin, (suche_feld, anzeige_feld) in self._boxen_je_zeile[row].items():
                    if disziplin in gemerkt:
                        suche_text, anzeige_text = gemerkt[disziplin]
                    else:
                        suche_wert, anzeige_wert = geladen[disziplin]
                        suche_text = "" if suche_wert is None else str(suche_wert)
                        anzeige_text = "" if anzeige_wert is None else str(anzeige_wert)
                    suche_feld.setText(suche_text)
                    anzeige_feld.setText(anzeige_text)
            self._punkteeingabe_sperren(row, sperren)
            self._aktualisiere_zeilenstatus(row)

    def _dq_rueckfrage(self, row: int) -> bool:
        """B4 (UX-Test 12/2026, Marco 16.12.2026): Wer in der Auswahlliste „Disqualifiziert“ wählt, während
        in der Zeile Punkte stehen, wird vorher gefragt (Vorgabe „Nein“) - die Disqualifikation leert die
        Punktezellen, versehentlich gesetzt musste man sie sonst vom Richterzettel neu eintippen. Nur bei
        der Auswahl von Hand (_dq_auswaehlen); status_setzen fragt nicht. Sind weitere Starts betroffen, steht
        der Satz stattdessen in deren Rückfrage (_dq_umfang_fragen). True = disqualifizieren."""
        punkte = self._punktetext(row)
        if not punkte:
            return True
        # Wortlaut Marco 16.12.2026: gespeicherte Punkte bleiben erhalten und zählen nach einer Rücknahme wieder.
        ja = _ja_nein(self, "Disqualifizieren",
                      f"Die eingetragenen Punkte ({punkte}) werden bei einer Disqualifikation nicht "
                      "gewertet. Nimmst du die Disqualifikation zurück, zählen sie wieder. Disqualifizieren?")
        self.tabelle.setFocus()  # wie nach _dq_fenster
        return ja

    def _punkteeingabe_sperren(self, row: int, sperren: bool) -> None:
        """Sperrt (und leert) die Punktezellen einer Zeile, solange Disqualifiziert
        oder (nur nach der bisherigen PO) ein Abbruch ohne Grund gesetzt ist (mit Grund und ab der
        neuen PO immer gilt die Teilbewertung, R7/PO4) -
        eine Punkteeingabe wäre dann ohnehin irrelevant, da
        berechne_auswertung() für einen solchen Teilnehmer keine aus Punkten berechnete
        Wertnote mehr bildet (siehe db.py). Rührt beim Entsperren den Feldinhalt bewusst
        NICHT an (siehe _status_umgeschaltet für die interaktive Wiederherstellung) - beim
        Neuaufbau der Tabelle (_zeilen_aufbauen) ist der Feldinhalt zu diesem Zeitpunkt
        bereits korrekt (ggf. inkl. einer noch nicht gespeicherten Eingabe aus
        werte_override) und darf nicht überschrieben werden."""
        with self._intern():
            for suche_feld, anzeige_feld in self._boxen_je_zeile[row].values():
                if sperren:
                    suche_feld.setText("")
                    anzeige_feld.setText("")
                suche_feld.setEnabled(not sperren)
                anzeige_feld.setEnabled(not sperren)

    def _zeichen_weggefallen(self, feld: _PunkteFeld) -> None:
        """Hinweis, wenn ein unpassendes erstes Zeichen wegfällt (Verifikation B14) - sonst wirkt es verschluckt."""
        self._feldhinweis_zeigen(feld.zeile, f"Nur ganze Punkte von 0 bis {feld.maximum}.")
        # UX-Nachtest 03.10.2026, N6 (ersetzt den 8-Sekunden-Timer aus U5b): der Hinweis wurde
        # leicht übersehen - er steht orange und fett über der Statuszeile, seit dem UX-Test
        # 03.11.2026 (X8) bis die nächste Zelle bearbeitet wird. Seit der Desktop-Prüfung
        # (14.10.2026, Teil 3 Nr. 2) in einem eigenen Label als Klartext mit Stylesheet, damit
        # Statusmeldungen davon unberührt bleiben und kein Rich Text nötig ist.
        self._eingabe_hinweis = (f"Nur ganze Punkte von 0 bis {feld.maximum} eingeben - das Zeichen wurde nicht "
                                 "übernommen.")
        self._hinweise_zeigen()

    def _status_nach_rueckkehr(self) -> None:
        """Leert die Statuszeile; Eingaben, deren Feld es nicht mehr gibt, und ein unvollständiges Speichern aus
        einer anderen Ansicht nennt sie noch."""
        entfallen = self._unlesbar_meldung(self._unlesbar_entfallen)
        self.status_label.setText(self._speichern_rest_meldung or entfallen or "")
        if self.isVisible():
            self._speichern_rest_meldung = None
            self._unlesbar_entfallen.clear()

    def _feldhinweis_zeigen(self, zeile: int, text: str) -> None:
        """Kurzer Hinweis neben dem Feld der Zeile, über Disqualifiziert, Abbruch und Status; der volle Text steht in
        der Fußzeile."""
        self._hinweis_zeile = zeile
        bereich = self.zellrechteck(zeile, _DQ_SPALTE).united(self.zellrechteck(zeile, _STATUS_SPALTE))
        bereich = bereich.intersected(self.tabelle.viewport().rect())
        if bereich.width() > 80:  # sonst quer aus dem Bild gerollt
            self.feld_hinweis.zeigen(bereich, text)

    def _feldhinweis_zusatz(self, zusatz: str) -> None:
        """Ergänzt den gezeigten Hinweis, wenn jemand den unzulässigen Wert verlassen will."""
        if not self.feld_hinweis.isHidden() and zusatz not in self.feld_hinweis.text():
            self.feld_hinweis.zeigen(self.feld_hinweis.geometry().adjusted(-2, -2, 4, 2),
                                     f"{self.feld_hinweis.text()} {zusatz}")

    def _wert_beim_tippen_pruefen(self, feld: _PunkteFeld, text: str) -> None:
        """T4: roter Rahmen am offenen Eingabefeld und Klartext, solange der getippte Text keine ganze Zahl ist oder
        über dem Maximum liegt. Die Eingabe bleibt möglich (gespeichert wird sie nicht)."""
        unzulaessig, maximum = feld.unzulaessig(), feld.maximum
        self.klick_waechter.wachen(unzulaessig)
        feld.rahmen_setzen(rot=unzulaessig)
        if not unzulaessig:
            self.feld_hinweis.hide()
            self._zu_hoch_beim_tippen_ausblenden()
            return
        if unlesbar(text):
            self._feldhinweis_zeigen(feld.zeile, f"Nur ganze Punkte von 0 bis {maximum}.")
            self._zu_hoch_hinweis = (f"Nur ganze Punkte von 0 bis {maximum} eingeben ({_ablehnungsgrund(text)}) - "
                                     f"„{text}“ lässt sich nicht speichern. Feld leeren oder Esc und neu eingeben.")
        else:
            self._feldhinweis_zeigen(feld.zeile, f"Höchstens {maximum} Punkte.")
            self._zu_hoch_hinweis = (f"Höchstens {maximum} Punkte - {text} ist zu hoch und lässt sich so nicht "
                                     "speichern.")
        self._hinweise_zeigen()

    def _zu_hoch_beim_tippen_ausblenden(self) -> None:
        """Nimmt nur den Hinweis aus _wert_beim_tippen_pruefen weg; der auf ein weggefallenes erstes Zeichen (X8)
        bleibt stehen."""
        if self._zu_hoch_hinweis is not None:
            self._zu_hoch_hinweis = None
            self._hinweise_zeigen()

    def _hinweise_zeigen(self) -> None:
        """Zeigt den Hinweis vom Tippen (rot) und den auf ein weggefallenes Zeichen (orange) im hinweis_label,
        beide untereinander, wenn beides zutrifft."""
        texte = [t for t in (self._zu_hoch_hinweis, self._eingabe_hinweis) if t is not None]
        if not texte:
            self.hinweis_label.clear()
            self.hinweis_label.hide()
            self._fuss_auffrischen()
            return
        farbe = _farbe("fehler" if self._zu_hoch_hinweis is not None else "warnung")
        self.hinweis_label.setStyleSheet(f"color: {farbe.name()}; font-weight: bold;")
        self.hinweis_label.setText("\n".join(texte))
        self.hinweis_label.show()
        self._fuss_auffrischen()

    def _eingabe_hinweis_ausblenden(self) -> None:
        """Nimmt beide Hinweise aus _hinweise_zeigen wieder weg."""
        if self._eingabe_hinweis is not None or self._zu_hoch_hinweis is not None:
            self._eingabe_hinweis = None
            self._zu_hoch_hinweis = None
            self._hinweise_zeigen()

    def _aktualisiere_zeilenstatus(self, row: int, hinweis_ausblenden: bool = True) -> None:
        """Färbt die Zeile gelb und setzt den Status-Text, solange sich mindestens ein
        Wert vom zuletzt gespeicherten Stand unterscheidet. Punktezellen mit einem Wert
        über dem Maximum bekommen zusätzlich einen roten Rahmen (_ZU_HOCH_ROLLE, gezeichnet
        von _PunkteDelegate) und einen Tooltip."""
        if hinweis_ausblenden:
            self._eingabe_hinweis_ausblenden()  # neue Eingabe von außen: Komma-Hinweis (U5b) weg
        with self._intern():
            self._zeilenstatus_setzen(row)
        self._zu_hoch_merken(row)
        self._stand_je_zeile[row] = self._zeilenstand(row)
        self._leiste_auffrischen()

    def _zustand_merken(self, row: int, ungespeichert: bool, fertig: bool) -> None:
        """Führt die Zähler der ungespeicherten und der fertig bewerteten Zeilen mit."""
        vorher_ungespeichert, vorher_fertig = self._zustand_je_zeile[row]
        self._anzahl_ungespeichert += ungespeichert - vorher_ungespeichert
        self._anzahl_fertig += fertig - vorher_fertig
        self._zustand_je_zeile[row] = (ungespeichert, fertig)

    def _fehlende_felder(self, row: int) -> int:
        """Leere Punktefelder der Zeile; 0 bei Disqualifiziert oder Abbruch, dort muss nichts mehr hinein."""
        if any(self._status_der_zeile(row)):
            return 0
        return sum(self._feldwert(feld) is None for paar in self._boxen_je_zeile[row].values() for feld in paar)

    def _abbruch_mit_einem_klick(self, index) -> None:
        if index.column() not in (_ABBRUCH_SPALTE, _DQ_SPALTE):
            return
        flags = index.flags()
        if flags & Qt.ItemIsEnabled and flags & Qt.ItemIsEditable:
            self.tabelle.setCurrentIndex(index)  # das offene Feld gehört immer zur gewählten Zelle
            self.tabelle.edit(index)

    def _zu_hoch_merken(self, row: int) -> None:
        """UX-Test 03.11.2026, X7: Zum roten Rahmen eines unzulässigen Werts gehört ein
        sichtbarer Klartext (vorher nur Tooltip und erst beim Speichern eine Meldung). Gemerkt
        je Teilnehmer-ID (übersteht Sortieren), angezeigt im eigenen zu_hoch_label - getrennt
        vom Komma-Hinweis, damit sich beide nicht gegenseitig überschreiben."""
        if not (0 <= row < len(self._teilnehmer_je_zeile) and row < len(self._boxen_je_zeile)):
            return
        t = self._teilnehmer_je_zeile[row]
        zu_hoch = []
        for disziplin in self._boxen_je_zeile[row]:
            for teil, spalte, maximum in zip(
                ("Suche", "Anzeige"), _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin], (SUCHE_MAX, ANZEIGE_MAX)
            ):
                item = self.tabelle.item(row, spalte)
                if item is not None and item.data(_UNLESBAR_ROLLE):
                    zu_hoch.append(f"{disziplin} {teil} „{item.data(_UNLESBAR_ROLLE)}“ ist keine ganze Zahl")
                elif item is not None and item.data(_ZU_HOCH_ROLLE):
                    zu_hoch.append(f"{disziplin} {teil} höchstens {maximum} Punkte "
                                   f"(eingegeben: {self._feldwert(item)})")
        if zu_hoch:
            nummer = t["startnummer"]
            wer = f"Nr. {nummer} {t['nachname']}" if nummer is not None else t["nachname"]
            self._zu_hoch_je_teilnehmer[t["id"]] = f"{wer}: " + ", ".join(zu_hoch)
        elif self._zu_hoch_je_teilnehmer.pop(t["id"], None) is None:
            return
        self._zu_hoch_label_zeigen()

    def _zu_hoch_label_zeigen(self) -> None:
        eintraege = list(self._zu_hoch_je_teilnehmer.values())
        if not eintraege:
            self.zu_hoch_label.clear()
            self.zu_hoch_label.hide()
            return
        # B9e (UX-Test 12/2026): Ein unmöglicher Wert steht meist schon so auf dem Richterzettel, „45,“ dagegen nicht.
        zu_hoch = any(" höchstens " in eintrag for eintrag in eintraege)
        rat = "beim Richter nachfragen und korrigieren" if zu_hoch else "berichtigen oder löschen"
        if len(eintraege) > 3:
            eintraege = eintraege[:3] + [f"… und {len(eintraege) - 3} weitere"]
        self.zu_hoch_label.setStyleSheet(f"color: {_farbe('fehler').name()}; font-weight: bold;")
        self.zu_hoch_label.setText(f"Rot umrandet, so nicht speicherbar - bitte {rat}: " + "; ".join(eintraege))
        self.zu_hoch_label.show()

    def _zeilenstatus_setzen(self, row: int) -> None:
        unlesbare = self._unlesbare_der_zeile(row)
        ungespeichert, fehlende = self._zeile_ist_ungespeichert(row) or bool(unlesbare), self._fehlende_felder(row)
        self._zustand_merken(row, ungespeichert, not ungespeichert and not fehlende)
        pinsel = QBrush(_farbe("ungespeichert_bg" if ungespeichert else "zeile_bg"))
        maximum_je_spalte = {}
        for disziplin in self._boxen_je_zeile[row]:
            spalte_suche, spalte_anzeige = _ERGEBNIS_SPALTEN_JE_DISZIPLIN[disziplin]
            maximum_je_spalte[spalte_suche] = SUCHE_MAX
            maximum_je_spalte[spalte_anzeige] = ANZEIGE_MAX

        for col in range(self.tabelle.columnCount()):
            item = self.tabelle.item(row, col)
            if item is None:
                continue
            # Nur bei Änderung setzen - jede Änderung löst ein Neuzeichnen aus.
            if item.background() != pinsel:
                item.setBackground(pinsel)
            maximum = maximum_je_spalte.get(col)
            if maximum is not None:
                wert, text = self._feldwert(item), unlesbare.get(col)
                if item.data(_UNLESBAR_ROLLE) != text:
                    item.setData(_UNLESBAR_ROLLE, text)
                    item.setData(Qt.AccessibleTextRole, text)
                zu_hoch = text is None and wert is not None and wert > maximum
                rot = zu_hoch or text is not None
                if bool(item.data(_ZU_HOCH_ROLLE)) != rot:
                    item.setData(_ZU_HOCH_ROLLE, rot)
                if bool(item.data(_UNGESPEICHERT_ROLLE)) != ungespeichert:
                    item.setData(_UNGESPEICHERT_ROLLE, ungespeichert)
                teile = [f"Höchstens {maximum} Punkte."] if zu_hoch else []
                if text is not None:
                    teile.append(f"„{text}“ ist keine ganze Zahl.")
                notiz = item.data(_NOTIZ_ROLLE)
                if notiz:  # B20: Notiz der Disziplin (nur an der Suche-Zelle)
                    teile.append(f"Notiz: {notiz}")
                tooltip = "\n".join(teile)
                if notiz or text is not None:
                    tooltip = _klartext_tooltip(tooltip)
                if item.toolTip() != tooltip:
                    item.setToolTip(tooltip)

        status_item = self.tabelle.item(row, _STATUS_SPALTE)
        if status_item is not None:
            # Symbol statt „●“/„✓“ vor dem Text (Marco 01.11.2026). Seit „Schiefer und
            # Signal“ (Marco 21.11.2026) trägt die Absperrband-Fläche der Zeile den Zustand
            # „ungespeichert“; Schrift und Warnsymbol darauf in Tinte, weil Signal-Orange auf
            # Gelb zu schwach ist. Disqualifiziert und Abbruch mit dem Haken in Tinte statt in
            # Grün - grün heißt nur „normal gespeichert“ (Einzelheiten unten).
            tooltip = ""
            if ungespeichert:
                status_item.setText("nicht gespeichert")
                status_item.setIcon(symbol("alert-triangle", "TEXT"))
                status_item.setForeground(_farbe("TEXT"))
            elif self._zeile_ist_leer(row):
                # UX-Test 02.10.2026, K1: vorher stand auch bei noch leeren Zeilen
                # "gespeichert" - das wirkte, als seien schon Ergebnisse eingetragen.
                status_item.setText("offen")
                status_item.setIcon(QIcon())
            elif fehlende:
                # Entwurf 12/2026: Eine halb eingetragene Zeile ist gespeichert, aber nicht fertig.
                status_item.setText("1 Feld fehlt" if fehlende == 1 else f"{fehlende} Felder fehlen")
                status_item.setIcon(QIcon())
                tooltip = "gespeichert, aber noch nicht vollständig"
            else:
                text = self._gespeicherter_status_text(row)
                if text == "gespeichert":
                    status_item.setText(text)
                    status_item.setIcon(symbol("check", "ok"))
                    status_item.setForeground(_farbe("ok"))
                else:
                    # Rückmeldung der Persona Heinz (21.11.2026): ein × las sich wie „nicht
                    # gespeichert“, und der Grund wurde abgeschnitten. Jetzt der Haken (= gespeichert)
                    # in Tinte statt Grün (kein normales Ergebnis) und nur das kurze Wort, das auch in
                    # der schmalen Spalte ganz passt; der Grund steht in der Abbruch-Spalte daneben,
                    # alles zusammen im Tooltip („gespeichert: Abbruch: …“).
                    kurz = "disqualifiziert" if text.startswith("disqualifiziert") else "Abbruch"
                    status_item.setText(kurz)
                    status_item.setIcon(symbol("check", "TEXT"))
                    status_item.setForeground(_farbe("TEXT"))
                if text != "gespeichert":
                    tooltip = _klartext_tooltip(f"gespeichert: {text}")  # die Spalte kann schmal sein
            if status_item.toolTip() != tooltip:
                status_item.setToolTip(tooltip)

    def _gespeicherter_status_text(self, row: int) -> str:
        """UX-Test 2026-11, T3: Disqualifiziert und Abbruch stehen ausdrücklich im Status -
        vorher stand dort nur „gespeichert“, und die Zeile wirkte wie ein normales Ergebnis."""
        disqualifiziert, grund = self._status_geladen_je_zeile[row]
        if disqualifiziert in DQ_GRUENDE:  # PO5: mit Grund
            return f"disqualifiziert: {_dq_bezeichnung(disqualifiziert)}"
        if disqualifiziert:
            return "disqualifiziert"
        if grund == _ABBRUCH_OHNE_GRUND:
            return "Abbruch"
        if grund:
            return f"Abbruch: {abbruch_statustext(grund) or grund}"
        return "gespeichert"

    def _zeile_ist_leer(self, row: int) -> bool:
        """Weder Punkte noch Disqualifiziert/Abbruch - gespeichert oder eingegeben."""
        dq_box, abbruch_box = self._status_boxen_je_zeile[row]
        if dq_box.isChecked() or abbruch_box.isChecked() or any(self._status_geladen_je_zeile[row]):
            return False
        return all(
            self._feldwert(suche) is None and self._feldwert(anzeige) is None
            and self._geladen_je_zeile[row][disziplin] == (None, None)
            for disziplin, (suche, anzeige) in self._boxen_je_zeile[row].items()
        )

    def farben_auffrischen(self) -> None:
        """Färbt alle Zeilen nach einem Wechsel des Designs neu - bewusst
        OHNE aktualisieren(), das die Tabelle aus der DB neu aufbauen und damit
        ungespeicherte Eingaben verwerfen würde."""
        self.setStyleSheet(ergebnis_stil())
        for row in range(self.tabelle.rowCount()):
            for col in range(self.tabelle.columnCount()):
                item = self.tabelle.item(row, col)
                # "–"-Platzhalter für Disziplinen, die für diesen Teilnehmer nicht gelten.
                if item is not None and item.text() == "–" and not (item.flags() & Qt.ItemIsEditable):
                    with self._intern():
                        item.setForeground(_farbe("gedaempft"))
            self._aktualisiere_zeilenstatus(row)

