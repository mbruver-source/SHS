"""
Ansicht „Richter abrechnen“ der Desktop-Oberfläche (Marco, 09.11.2026): je
Leistungsrichter des Termins Kilometer (Gesamtstrecke Hin und zurück) und Tagespauschale,
Fahrtkosten und Summe, dazu PDF-Übersicht und Quittungen. Kilometersatz und Tagespauschale
des Termins ändert das Fenster `SaetzeDialog`. Die Rechenregeln und die Speicherform stehen in
lr_abrechnung.py, die PDFs in pdf_export.py.

Bewusst KEIN `import app` (siehe desktop_programm.py): gemeinsame Helfer liegen in
desktop_gemeinsam.py.
"""

from __future__ import annotations

import os

from decimal import Decimal

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemDelegate,
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import pdf_export
from db import get_veranstaltung
from db_import import exportiere_abrechnung_csv
from desktop_bausteine import (
    AnsichtsKopf,
    FussLeiste,
    HinweisZeile,
    Karte,
    MehrKnopf,
    RollBereich,
    TabellenDelegate,
    UmbruchLabel,
    enter_loest_knopf_aus,
    tabelle_einrichten,
    zeilenhoehe,
)
from desktop_darstellung import _farbe, zeilen_melder
from desktop_dialoge_basis import _speichern_vor_dem_schliessen
from desktop_gemeinsam import tab_verlaesst_tabelle, zugaengliche_namen_setzen
from desktop_gemeinsam import (
    _aktualisiere_veranstaltung_feld,
    _Ablageort,
    _ablageort_ordner_oeffnen,
    _ausfuehren,
    _datei_exportieren,
    _db_fehler_anzeigen,
    _dateiname_teil,
    _export_dateiname,
    _klartext_tooltip,
    _pdf_exportieren,
    kurzer_hinweis,
    symbol,
)
from desktop_richterabgleich import NurImZeitplanHinweis
from lr_abrechnung import (
    KM_SATZ_STANDARD,
    TAGESPAUSCHALE_STANDARD,
    abrechnungszeilen,
    eingabe_text,
    euro_text,
    gesamtsumme,
    km_lesen,
    km_satz_des_termins,
    km_satz_lesen,
    pauschale_des_termins,
    pauschale_lesen,
    richter_eingaben_als_text,
    richter_eingaben_lesen,
    satz_eingabe,
    satz_text,
)

# Spalten der Tabelle
_SP_NAME, _SP_KM, _SP_SATZ, _SP_PAUSCHALE, _SP_FAHRT, _SP_SUMME, _SP_QUITTUNG = range(7)
_EINGABE_FELDER = {_SP_KM: "km", _SP_SATZ: "km_satz", _SP_PAUSCHALE: "pauschale"}
_EINGABE_NAMEN = {"km": "Kilometer", "km_satz": "Satz je km", "pauschale": "Tagespauschale"}
_LESER = {"km": km_lesen, "km_satz": km_satz_lesen, "pauschale": pauschale_lesen}
#: Speicherform je Feld.
_SPEICHERTEXT = {"km": lambda wert: eingabe_text(wert, 1), "km_satz": satz_eingabe, "pauschale": satz_eingabe}
#: Standardwerte, wie sie im Fenster und in den Hinweisen stehen.
_STANDARD_SATZ, _STANDARD_PAUSCHALE = (satz_text(Decimal(w.replace(",", ".")))
                                       for w in (KM_SATZ_STANDARD, TAGESPAUSCHALE_STANDARD))
_ZAHLEN_RAND = 6


def _unlesbar_text(text: str, ersatz: str) -> str:
    return f"„{text[:20]}“ ist keine gültige Zahl, gerechnet wird mit {ersatz}."


def _warnen(zelle: QTableWidgetItem, text: str) -> None:
    zelle.setIcon(symbol("alert-triangle", "warnung"))
    zelle.setToolTip(_klartext_tooltip(text))
    zelle.setData(Qt.AccessibleDescriptionRole, text)


class _EingabeDelegate(TabellenDelegate):
    """Zeichnet die beschreibbaren Zellen als Eingabefeld, damit man sieht, wo etwas hingehört."""

    #: Setzt die Ansicht: ein Feld (Zeile, Spalte) ist gerade aufgegangen.
    beim_oeffnen = None

    def createEditor(self, parent, option, index):  # noqa: N802
        if self.beim_oeffnen is not None:
            self.beim_oeffnen(index.row(), index.column())
        return super().createEditor(parent, option, index)

    def grund_malen(self, maler: QPainter, option, index) -> None:
        super().grund_malen(maler, option, index)
        if index.column() not in _EINGABE_FELDER:
            return
        maler.save()
        maler.setRenderHint(QPainter.Antialiasing)
        maler.setPen(QPen(_farbe("RAND"), 1))
        maler.setBrush(_farbe("FLAECHE"))
        maler.drawRoundedRect(QRectF(option.rect).adjusted(3.5, 4.5, -3.5, -5.5), 6, 6)
        maler.restore()

    def _teile(self, option, index):
        opt, schrift, unten, platz = super()._teile(option, index)
        if index.column() != _SP_NAME:  # Zahlen stehen rechtsbündig: Abstand zum Rand des Eingabefelds
            platz.setRight(platz.right() - _ZAHLEN_RAND)
        return opt, schrift, unten, platz


class SaetzeDialog(QDialog):
    """Fenster „Sätze ändern“: Kilometersatz und Tagespauschale des Termins. Ein leeres Feld heißt Standardwert.
    `speichern(dialog)` läuft vor dem Schließen (siehe _speichern_vor_dem_schliessen)."""

    def __init__(self, parent=None, veranstaltung: dict | None = None, speichern=None):
        super().__init__(parent)
        self.setWindowTitle("Sätze ändern")
        self._speichern = speichern
        self.km_satz_feld = QLineEdit(satz_text(km_satz_des_termins(veranstaltung)))
        self.km_satz_feld.setPlaceholderText(_STANDARD_SATZ)
        self.pauschale_feld = QLineEdit(satz_text(pauschale_des_termins(veranstaltung)))
        self.pauschale_feld.setPlaceholderText(_STANDARD_PAUSCHALE)
        zugaengliche_namen_setzen(self, {
            "km_satz_feld": "Vergütung je Kilometer in Euro",
            "pauschale_feld": "Tagespauschale je Richter in Euro",
        })
        formular = QFormLayout()
        formular.addRow("Vergütung je km (€):", self.km_satz_feld)
        formular.addRow("Tagespauschale je Richter (€):", self.pauschale_feld)
        hinweis = UmbruchLabel("Gilt für alle Richter dieses Termins, bei denen in der Tabelle nichts anderes steht. "
                               f"Leer = Standard ({_STANDARD_SATZ} € und {_STANDARD_PAUSCHALE} €).", name="leise")
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.accepted.connect(self._pruefen_und_akzeptieren)
        self.buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(formular)
        layout.addWidget(hinweis)
        layout.addStretch()
        layout.addWidget(self.buttons)
        enter_loest_knopf_aus(self)

    def _pruefen_und_akzeptieren(self) -> None:
        for feld, leser, name, hoechstens in (
            (self.km_satz_feld, km_satz_lesen, "Vergütung je km", "10"),
            (self.pauschale_feld, pauschale_lesen, "Tagespauschale", "10.000"),
        ):
            text = feld.text().strip()
            if text and leser(text) is None:
                QMessageBox.warning(self, "Ungültige Zahl",
                                    f"{name}: „{text}“ ist keine gültige Zahl (0 bis {hoechstens}).")
                feld.setFocus()
                feld.selectAll()
                return
        if _speichern_vor_dem_schliessen(self, self._speichern):
            self.accept()

    def werte(self) -> dict[str, str | None]:
        """Speicherform der Sätze. Der Standardwert wird nicht gespeichert (None): so bleibt ein Termin ohne eigene
        Sätze ohne sie."""
        werte = {}
        for spalte, feld, leser, standard in (
            ("lr_km_satz", self.km_satz_feld, km_satz_lesen, Decimal(KM_SATZ_STANDARD.replace(",", "."))),
            ("lr_tagespauschale", self.pauschale_feld, pauschale_lesen, Decimal(TAGESPAUSCHALE_STANDARD)),
        ):
            wert = leser(feld.text().strip())
            werte[spalte] = None if wert is None or wert == standard else satz_eingabe(wert)
        return werte


class AbrechnungTab(QWidget):
    """Abrechnung der Leistungsrichter: Eingaben werden beim Verlassen eines Felds in den
    Veranstaltungsdaten des Termins gespeichert."""

    eigener_titel = True  # siehe AnsichtsKopf

    def __init__(self, conn, ablageort: _Ablageort | None = None, parent=None):
        super().__init__(parent)
        self.conn = conn
        self._ablageort = ablageort or _Ablageort("")
        self._aufbau = False  # True, solange die Tabelle befüllt wird (kein Speichern)
        # Nicht übernommene Eingaben, (Richternummer, Spalte) -> (Text, Meldung), bis das Feld wieder aufgeht oder
        # die Rückfrage beim Verlassen bejaht ist (Marco 24.12.2026: Die Fußzeile verschwand mit der Ansicht).
        self._nicht_uebernommen: dict[tuple[int, int], tuple[str, str]] = {}

        self._kopf_aufbauen()
        self._tabelle_aufbauen()
        zugaengliche_namen_setzen(self, {"tabelle": "Abrechnung Leistungsrichter"})
        self._layout_aufbauen()
        self.aktualisieren()

    def _kopf_aufbauen(self) -> None:
        self.uebersicht_btn = QPushButton("Übersicht als PDF…")
        self.uebersicht_btn.clicked.connect(self._uebersicht_exportieren)
        self.csv_btn = QPushButton("Als CSV speichern…")
        self.csv_btn.setToolTip(
            "Eine Zeile je Richter (Datum, Empfänger, Verwendungszweck, Kilometer, Satz, "
            "Fahrtkosten, Tagespauschale, Betrag, Art „Ausgabe“) für ein Vereinstool mit Ein- "
            "und Ausgaben.")
        self.csv_btn.clicked.connect(self._csv_exportieren)
        self.saetze_btn = QPushButton("Sätze ändern…")
        self.saetze_btn.setToolTip("Vergütung je Kilometer und Tagespauschale für diesen Termin")
        self.saetze_btn.clicked.connect(self._saetze_aendern)
        self.ablageort_btn = QPushButton("Ablageort öffnen")
        self.ablageort_btn.clicked.connect(self._ablageort_oeffnen)
        self.kopf = AnsichtsKopf("Richter abrechnen", neben=(self.saetze_btn, self.csv_btn),
                                 mehr=MehrKnopf([self.ablageort_btn]), haupt=self.uebersicht_btn)

    def _tabelle_aufbauen(self) -> None:
        self.tabelle = QTableWidget(0, 7)
        # Zweizeilig, damit die Spalten auch bei großer Schrift nebeneinander passen.
        self.tabelle.setHorizontalHeaderLabels(
            ["Leistungs-\nrichter", "Kilometer (Hin\nund zurück)", "Satz je km\n(€)", "Tages-\npauschale (€)",
             "Fahrtkosten", "Summe", "Quittung"])
        tabelle_einrichten(self.tabelle)
        self._delegate = _EingabeDelegate(self.tabelle)
        self._delegate.beim_oeffnen = lambda reihe, spalte: self._nicht_uebernommen.pop(
            (self._nummer(reihe), spalte), None)
        self.tabelle.setItemDelegate(self._delegate)
        tab_verlaesst_tabelle(self.tabelle)
        self.tabelle.setSelectionBehavior(QAbstractItemView.SelectItems)  # Felder, keine Zeilen
        for spalte in range(_SP_KM, _SP_QUITTUNG):  # über den Zahlen
            self.tabelle.horizontalHeaderItem(spalte).setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.tabelle.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)  # siehe _masse_anpassen
        # So hoch wie ihre höchstens fünf Zeilen; gerollt wird nur quer.
        self.tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.tabelle.setSizeAdjustPolicy(QAbstractItemView.AdjustToContents)
        self.tabelle.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.tabelle.horizontalScrollBar().rangeChanged.connect(lambda *_: self.tabelle.updateGeometry())
        self.tabelle.viewport().installEventFilter(self)
        zeilen_melder.geaendert.connect(self._masse_anpassen)  # sonst schnitte „Kompakt“ die Knöpfe an
        self.tabelle.itemChanged.connect(self._zelle_geaendert)
        self.tabelle.cellClicked.connect(self._zelle_angeklickt)

        self.leer_label = HinweisZeile("fehlt")
        self.unlesbar_hinweis = HinweisZeile("fehlt")
        self.gesamt_label = QLabel("")
        self.gesamt_label.setObjectName("kartenTitel")

    def _layout_aufbauen(self) -> None:
        hinweis = kurzer_hinweis(
            "Kilometer als Gesamtstrecke eintragen. Satz je km und Tagespauschale nur ändern, wenn sie bei einem "
            "Richter abweichen.",
            "Fahrtkosten = Kilometer × Satz je km, Summe = Fahrtkosten + Tagespauschale (auf Cent "
            f"gerundet). Standardwerte: {_STANDARD_SATZ} € je km und {_STANDARD_PAUSCHALE} € "
            "Tagespauschale; beide lassen sich für den Termin und je Richter ändern. Es erscheinen "
            "nur Richter mit eingetragenem Namen. Die Eingaben gehören zur Position (Richter 1–5): "
            "wird ein Richter umbenannt, bleiben die Beträge stehen.",
        )
        self.karte = Karte()
        self.karte.inhalt.setContentsMargins(6, 6, 6, 12)
        self.gesamt_label.setContentsMargins(0, 0, 12, 0)
        self.karte.inhalt.addWidget(self.tabelle)
        self.karte.inhalt.addWidget(self.gesamt_label, 0, Qt.AlignRight)
        self.fuss = FussLeiste("Feld anklicken und eintippen. Gespeichert wird beim Verlassen des Felds.")
        self.status_label = self.fuss.status_label

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)
        layout.addWidget(self.kopf)
        layout.addWidget(hinweis)
        self.nur_im_zeitplan = NurImZeitplanHinweis(self.conn)
        self.nur_im_zeitplan.uebernommen.connect(self._richter_uebernommen)
        layout.addWidget(RollBereich(self.leer_label, self.unlesbar_hinweis, self.nur_im_zeitplan, self.karte), 1)
        layout.addWidget(self.fuss)

    # --- Anzeige -------------------------------------------------------------

    def aktualisieren(self) -> None:
        """Liest alles frisch aus der Datenbank (die Richternamen kommen aus den
        Termindaten)."""
        veranstaltung = get_veranstaltung(self.conn) or {}
        self._aufbau = True
        try:
            eingaben = richter_eingaben_lesen(veranstaltung)
            zeilen = abrechnungszeilen(veranstaltung)
            termin_satz = satz_text(km_satz_des_termins(veranstaltung))
            termin_pauschale = satz_text(pauschale_des_termins(veranstaltung))
            self.kopf.unterzeile_setzen(f"{termin_satz} € je Kilometer · {termin_pauschale} € Tagespauschale")
            # Nur außerhalb des Programms erzeugbar; gerechnet wird wie bisher mit 0 km bzw. dem Satz des Termins, aber
            # nicht mehr still (Prüfung 25.12.2026).
            unlesbar = [
                f"{name} für alle Richter (unter „Sätze ändern…“): {_unlesbar_text(text, f'{ersatz} €')}"
                for name, spalte, leser, ersatz in (
                    ("Satz je km", "lr_km_satz", km_satz_lesen, termin_satz),
                    ("Tagespauschale", "lr_tagespauschale", pauschale_lesen, termin_pauschale))
                if (text := str(veranstaltung.get(spalte) or "").strip()) and leser(text) is None]
            self.tabelle.setRowCount(len(zeilen))
            for reihe, z in enumerate(zeilen):
                eintrag, bisher = eingaben.get(z.nummer, {}), len(unlesbar)
                name = QTableWidgetItem(z.name)
                name.setFlags(Qt.ItemIsEnabled)
                name.setData(Qt.UserRole, z.nummer)
                self.tabelle.setItem(reihe, _SP_NAME, name)
                for spalte, feld in _EINGABE_FELDER.items():
                    # Satz und Pauschale sind mit den Werten des Termins vorbelegt
                    vorgabe = {"km": "", "km_satz": termin_satz, "pauschale": termin_pauschale}[feld]
                    text, wert = eintrag.get(feld), _LESER[feld](eintrag.get(feld))
                    if feld != "km" and wert is not None:
                        text = satz_text(wert)
                    zelle = QTableWidgetItem(text or vorgabe)
                    zelle.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                    zelle.setToolTip({
                        "km": "Gesamtstrecke Hin und zurück in Kilometern",
                        "km_satz": f"Satz des Termins: {termin_satz} € (Eingabe überschreibt ihn für diesen Richter)",
                        "pauschale": f"Pauschale des Termins: {termin_pauschale} € (Eingabe überschreibt sie für diesen Richter)",
                    }[feld])
                    if text and wert is None:
                        ersatz = "0 km" if feld == "km" else f"{vorgabe} €"
                        unlesbar.append(f"{_EINGABE_NAMEN[feld]} von {z.name}: {_unlesbar_text(text, ersatz)}")
                        _warnen(zelle, unlesbar[-1])
                    self.tabelle.setItem(reihe, spalte, zelle)
                self._betraege_setzen(reihe, z)
                if len(unlesbar) > bisher:
                    _warnen(self.tabelle.item(reihe, _SP_SUMME), "\n".join(unlesbar[bisher:]))
                unter_dem_knopf = QTableWidgetItem()
                unter_dem_knopf.setFlags(Qt.ItemIsEnabled)
                self.tabelle.setItem(reihe, _SP_QUITTUNG, unter_dem_knopf)
                knopf = QPushButton("Quittung…")
                knopf.setAccessibleName(f"Quittung für {z.name}")
                knopf.setToolTip(_klartext_tooltip(f"Quittung für {z.name} als PDF speichern"))  # A-1: Name aus der Datei
                knopf.clicked.connect(lambda _=False, nummer=z.nummer, name=z.name: self._quittung_exportieren(nummer, name))
                self.tabelle.setCellWidget(reihe, _SP_QUITTUNG, knopf)
            self._masse_anpassen()
            self.karte.setVisible(bool(zeilen))
            self.leer_label.setzen("" if zeilen else (
                "Keine Leistungsrichter eingetragen. Die Namen stehen in den „Termindaten“ unter "
                "„Veranstaltungsdaten bearbeiten…“ (Richter 1–5)."))
            self.uebersicht_btn.setEnabled(bool(zeilen))
            self.csv_btn.setEnabled(bool(zeilen))
            self.unlesbar_hinweis.setzen("\n".join([*unlesbar, "Bitte neu eintragen."]) if zeilen and unlesbar else "")
            self._gesamt_setzen(zeilen, len(unlesbar))
            self.nur_im_zeitplan.aktualisieren()
        finally:
            self._aufbau = False

    def _richter_uebernommen(self, meldung: str) -> None:
        self.aktualisieren()
        self.tabelle.setFocus()
        self.fuss.melden(meldung)

    def _masse_anpassen(self) -> None:
        """Spalten nach Inhalt und Kopf, der übrige Platz gleichmäßig verteilt; Zeilen so hoch wie der Knopf samt
        Rand. Reicht der Platz nicht, gibt zuerst ein langer Name nach (er steht dann im Tooltip), danach rollt die
        Tabelle quer."""
        kopf = self.tabelle.horizontalHeader()
        knoepfe = [k for r in range(self.tabelle.rowCount()) if (k := self.tabelle.cellWidget(r, _SP_QUITTUNG))]
        breiten = [max(kopf.sectionSizeHint(s), self.tabelle.sizeHintForColumn(s) + _ZAHLEN_RAND)
                   for s in range(kopf.count())]
        breiten[_SP_QUITTUNG] = max([breiten[_SP_QUITTUNG], *(k.sizeHint().width() + 16 for k in knoepfe)])
        uebrig = self.tabelle.viewport().width() - sum(breiten)
        if uebrig < 0:
            breiten[_SP_NAME] = max(kopf.sectionSizeHint(_SP_NAME), breiten[_SP_NAME] + uebrig)
        zugabe = max(0, uebrig) // (len(breiten) - 1)
        for spalte, breite in enumerate(breiten):
            kopf.resizeSection(spalte, breite if spalte == _SP_QUITTUNG else breite + zugabe)
        hoehe = max([zeilenhoehe(self.tabelle.font(), False), *(k.sizeHint().height() + 12 for k in knoepfe)])
        for reihe in range(self.tabelle.rowCount()):
            self.tabelle.setRowHeight(reihe, hoehe)
        self.tabelle.updateGeometry()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if event.type() == QEvent.Resize and obj is self.tabelle.viewport():
            self._masse_anpassen()
        return super().eventFilter(obj, event)

    def changeEvent(self, event) -> None:  # type: ignore[override]
        # Nach einem Wechsel der Schriftgröße erst messen, wenn die neue Schrift angekommen ist.
        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            QTimer.singleShot(0, self, self._masse_anpassen)
        super().changeEvent(event)

    def _betraege_setzen(self, reihe: int, z) -> None:
        for spalte, wert in ((_SP_FAHRT, z.fahrtkosten), (_SP_SUMME, z.summe)):
            zelle = QTableWidgetItem(euro_text(wert))
            zelle.setFlags(Qt.ItemIsEnabled)
            zelle.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            self.tabelle.setItem(reihe, spalte, zelle)

    def _gesamt_setzen(self, zeilen, unlesbar: int) -> None:
        zusatz = f" ({unlesbar} {'Wert' if unlesbar == 1 else 'Werte'} nicht lesbar, siehe oben)" if unlesbar else ""
        self.gesamt_label.setText(
            f"Gesamtsumme: {euro_text(gesamtsumme(zeilen))}{zusatz}" if zeilen else "")

    # --- Eingaben speichern --------------------------------------------------

    def _speichern(self, **felder) -> bool:
        try:
            _aktualisiere_veranstaltung_feld(self.conn, **felder)
        except Exception as exc:  # noqa: BLE001 - Datenbankfehler als Meldung statt Absturz
            _db_fehler_anzeigen(self, exc)
            return False
        return True

    def _saetze_aendern(self) -> None:
        """Kilometersatz und Tagespauschale des Termins im Fenster ändern."""
        vorher = get_veranstaltung(self.conn) or {}
        dialog = SaetzeDialog(self, vorher, lambda d: _aktualisiere_veranstaltung_feld(self.conn, **d.werte()))
        if _ausfuehren(dialog) != QDialog.Accepted:
            return
        neu = dialog.werte()
        self.aktualisieren()
        self.fuss.melden(" ".join(
            f"{name} gespeichert." if neu[spalte] else f"{name}: Standardwert wird verwendet."
            for spalte, name in (("lr_km_satz", "Vergütung je km"), ("lr_tagespauschale", "Tagespauschale"))
            if neu[spalte] != (vorher.get(spalte) or None)) or "Die Sätze sind unverändert.")

    def _zelle_angeklickt(self, reihe: int, spalte: int) -> None:
        """Ein Klick genügt: Die Zelle sieht aus wie ein Eingabefeld, also öffnet sie sich auch so."""
        if spalte in _EINGABE_FELDER:
            self.tabelle.editItem(self.tabelle.item(reihe, spalte))

    def _zelle_geaendert(self, zelle: QTableWidgetItem) -> None:
        if self._aufbau or zelle.column() not in _EINGABE_FELDER:
            return
        feld = _EINGABE_FELDER[zelle.column()]
        nummer = self._nummer(zelle.row())
        name = self.tabelle.item(zelle.row(), _SP_NAME).text()
        text = zelle.text().strip()
        self._nicht_uebernommen.pop((nummer, zelle.column()), None)
        wert = _LESER[feld](text) if text else None
        veranstaltung = get_veranstaltung(self.conn) or {}
        eingaben = richter_eingaben_lesen(veranstaltung)
        if text and wert is None:
            meldung = f"{_EINGABE_NAMEN[feld]} von {name}: „{text}“ ist keine gültige Zahl. Der alte Wert bleibt."
            self._nicht_uebernommen[nummer, zelle.column()] = text, meldung
            self.aktualisieren()
            self.fuss.melden(meldung)
            return
        # Der Wert des Termins wird nicht je Richter gespeichert: die Zeile folgt dann einer
        # späteren Änderung des Termin-Satzes.
        if feld == "km_satz" and wert == km_satz_des_termins(veranstaltung):
            wert = None
        elif feld == "pauschale" and wert == pauschale_des_termins(veranstaltung):
            wert = None
        eingaben.setdefault(nummer, {})[feld] = _SPEICHERTEXT[feld](wert)
        reihe, spalte = zelle.row(), zelle.column()
        gespeichert = self._speichern(lr_abrechnung=richter_eingaben_als_text(eingaben))
        if gespeichert:
            self.fuss.meldung_weg()
        self.aktualisieren()
        if not gespeichert:  # erst wenn Qt das alte Eingabefeld geschlossen hat
            self._nicht_uebernommen[nummer, spalte] = (
                text, f"{_EINGABE_NAMEN[feld]} von {name}: „{text}“ ließ sich nicht speichern.")
            QTimer.singleShot(0, self, lambda: self._eingabe_wieder_oeffnen(reihe, spalte, text))

    def _eingabe_wieder_oeffnen(self, reihe: int, spalte: int, text: str) -> None:
        """Nach einem Datenbankfehler steht die getippte Zahl wieder im offenen Feld: Eingabe versucht es noch
        einmal, Esc lässt den gespeicherten Wert stehen."""
        zelle = self.tabelle.item(reihe, spalte)
        if zelle is None or not self.isVisible():
            return
        self.tabelle.setCurrentItem(zelle)
        self.tabelle.editItem(zelle)
        feld = self.tabelle.indexWidget(self.tabelle.indexFromItem(zelle))
        if isinstance(feld, QLineEdit):
            feld.setText(text)
            feld.selectAll()

    def _nummer(self, reihe: int) -> int:
        return self.tabelle.item(reihe, _SP_NAME).data(Qt.UserRole)

    def nicht_uebernommene_eingabe(self) -> str | None:
        """Meldungen zu Eingaben wie „12x“, die nicht gespeichert sind, sonst None; für Ansichtswechsel,
        Terminwechsel und Schließen. Ein noch offenes Feld wird vorher übernommen."""
        index = self.tabelle.currentIndex()
        feld = self.tabelle.indexWidget(index)
        if isinstance(feld, QLineEdit):
            self._delegate.commitData.emit(feld)
            if self.tabelle.indexWidget(index) is feld:
                self._delegate.closeEditor.emit(feld, QAbstractItemDelegate.NoHint)
        return "\n".join(meldung for _text, meldung in self._nicht_uebernommen.values()) or None

    def eingabe_verwerfen(self) -> None:
        """Nach „Ja“ in der Rückfrage: nicht noch einmal danach fragen."""
        self._nicht_uebernommen.clear()

    def zurueck_zur_eingabe(self) -> None:
        """Öffnet das Feld der ersten nicht übernommenen Eingabe mit ihrem Text; Esc verwirft sie."""
        (nummer, spalte), (text, meldung) = next(iter(self._nicht_uebernommen.items()))
        reihe = next((r for r in range(self.tabelle.rowCount()) if self._nummer(r) == nummer), None)
        if reihe is None:  # der Richter steht nicht mehr in den Termindaten
            self._nicht_uebernommen.pop((nummer, spalte))
            return
        self._eingabe_wieder_oeffnen(reihe, spalte, text)
        self.fuss.melden(meldung)

    # --- Export --------------------------------------------------------------

    def _uebersicht_exportieren(self) -> None:
        _pdf_exportieren(
            self, self._ablageort, self.status_label, "Abrechnung speichern",
            _export_dateiname(self.conn, "Abrechnung_Leistungsrichter"),
            lambda pfad: pdf_export.erstelle_abrechnung_pdf(self.conn, pfad),
            "Abrechnung gespeichert")

    def _csv_exportieren(self) -> None:
        vorschlag = os.path.splitext(_export_dateiname(self.conn, "Abrechnung_Leistungsrichter"))[0] + ".csv"
        _datei_exportieren(
            self, self._ablageort, self.status_label, "Abrechnung als CSV speichern", vorschlag,
            lambda pfad: exportiere_abrechnung_csv(self.conn, pfad),
            lambda anzahl: f"Abrechnung ({anzahl} Richter) als CSV gespeichert",
            dateifilter="CSV-Datei (*.csv)", datei_art="CSV", datei_oeffnen_text="In Excel öffnen",
            meldung_titel="Abrechnung gespeichert")

    def _quittung_exportieren(self, nummer: int, name: str) -> None:
        """Quittung eines einzelnen Richters als eigenes PDF."""
        _pdf_exportieren(
            self, self._ablageort, self.status_label, "Quittung speichern",
            _export_dateiname(self.conn, f"Quittung_{_dateiname_teil(name)}"),
            lambda pfad: pdf_export.erstelle_quittungen_pdf(self.conn, pfad, nummer),
            f"Quittung für {name} gespeichert")

    def _ablageort_oeffnen(self) -> None:
        _ablageort_ordner_oeffnen(self, self._ablageort)
