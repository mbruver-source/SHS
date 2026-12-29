"""GUI-Tests: gemeinsame Bausteine der Ansichten (desktop_bausteine.py, Einbauplan Teil 4, Dezember 2026).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QPoint, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QHelpEvent, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

import desktop_darstellung
from desktop_bausteine import (
    SCHILD_ZUSTAENDE,
    AktionsLeiste,
    AnsichtsKopf,
    FilterChips,
    Fortschrittsbalken,
    FussLeiste,
    HakenZeile,
    HinweisZeile,
    Kachel,
    Karte,
    MehrKnopf,
    RollBereich,
    Schild,
    SpaltenReihe,
    WechselKnopf,
    als_hauptknopf,
    link_knopf,
    tabelle_einrichten,
    zeilenhoehe,
    zelle_ausstatten,
)
from desktop_gemeinsam import symbole_auffrischen
from desktop_rueckgaengig import RueckgaengigSpeicher
from desktop_seitenleiste import ANSICHTEN, AnsichtenRahmen
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import WARTEZEIT_MS, _abgeschnitten, _tab_folge


def _zeigen(qtbot, *widgets, breite=900, hoehe=600) -> QWidget:
    fenster = QWidget()
    spalte = QVBoxLayout(fenster)
    for w in widgets:
        spalte.addWidget(w)
    qtbot.addWidget(fenster)
    qtbot.gehalten = fenster  # qtbot hält Widgets nur schwach
    fenster.resize(breite, hoehe)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.activateWindow()
    qtbot.wait(20)
    return fenster


def _farben(widget) -> set[str]:
    bild = widget.grab().toImage()
    return {bild.pixelColor(x, y).name().upper() for x in range(bild.width()) for y in range(bild.height())}


def _f(name: str) -> str:
    return desktop_darstellung._farbe(name).name().upper()


# --- Knöpfe ----------------------------------------------------------------------------------


@pytest.mark.parametrize("bau", [lambda: QPushButton("Drucken"), lambda: als_hauptknopf(QPushButton("Drucken")),
                                 lambda: link_knopf("Alle zeigen"), lambda: MehrKnopf([("a", print)])])
def test_tastaturrahmen_sichtbar_ohne_sprung(qtbot, bau):
    knopf, anderer = bau(), QPushButton("x")
    zeile = QWidget()
    reihe = QHBoxLayout(zeile)
    reihe.addWidget(knopf)
    reihe.addWidget(anderer)
    reihe.addStretch()
    _zeigen(qtbot, zeile)
    anderer.setFocus()
    qtbot.waitUntil(anderer.hasFocus)
    ohne, groesse, wunsch = knopf.grab().toImage(), knopf.size(), knopf.sizeHint()
    knopf.setFocus(Qt.TabFocusReason)
    qtbot.waitUntil(knopf.hasFocus)
    assert knopf.grab().toImage() != ohne
    assert (knopf.size(), knopf.sizeHint()) == (groesse, wunsch)


def test_hauptknopf_wechselt_am_sichtbaren_knopf(qtbot):
    knopf = QPushButton("Drucken")
    _zeigen(qtbot, knopf)
    als_hauptknopf(knopf)
    assert _f("AKZENT") in _farben(knopf)
    als_hauptknopf(knopf, False)
    assert knopf.objectName() == "" and knopf.grab().toImage().pixelColor(12, 12).name().upper() == _f("FLAECHE")


def test_wechselknopf_behaelt_die_breite(qtbot):
    knopf = WechselKnopf("Als bezahlt markieren", "Doch nicht bezahlt")
    _zeigen(qtbot, knopf)
    breite = knopf.sizeHint().width()
    knopf.setText("Doch nicht bezahlt")
    assert knopf.sizeHint().width() == breite
    assert abs(WechselKnopf("Doch nicht bezahlt", "Als bezahlt markieren").sizeHint().width() - breite) <= 25


def test_mehr_menue_spiegelt_die_knoepfe(qtbot):
    geklickt = []
    tauschen = QPushButton("Nummern tauschen && prüfen")
    tauschen.clicked.connect(lambda: geklickt.append("tauschen"))
    mehr = MehrKnopf([tauschen, None, ("A & B", lambda: geklickt.append("ab"))])
    _zeigen(qtbot, mehr)
    assert not tauschen.isVisible() and mehr.knoepfe() == [tauschen]
    mehr.aktion("Nummern tauschen & prüfen").trigger()
    mehr.aktion("A & B").trigger()
    assert geklickt == ["tauschen", "ab"]
    tauschen.setEnabled(False)
    tauschen.setToolTip("Zuerst eine Zeile wählen")
    aktion = mehr.aktion("Nummern tauschen & prüfen")
    assert not aktion.isEnabled() and aktion.toolTip() == "Zuerst eine Zeile wählen"
    assert [a.isSeparator() for a in mehr.menu().actions()] == [False, True, False]
    with pytest.raises(KeyError):
        mehr.aktion("gibt es nicht")


# --- Kopf ------------------------------------------------------------------------------------


def _kopf() -> AnsichtsKopf:
    return AnsichtsKopf("Teilnehmer", "16 Starts · 14 Hunde", neben=(QPushButton("Rückgängig"),),
                        mehr=MehrKnopf([("a", print)]), haupt=QPushButton("Teilnehmer hinzufügen"))


def test_kopf_genau_ein_hauptknopf_ganz_rechts(qtbot):
    kopf = _kopf()
    _zeigen(qtbot, kopf)
    haupt = [k for k in kopf.findChildren(QPushButton) if k.objectName() == "primaerButton"]
    assert haupt == [kopf.haupt]
    assert kopf.haupt.x() > kopf.mehr.x() > 0
    assert kopf.haupt.mapTo(kopf, QPoint(kopf.haupt.width(), 0)).x() == kopf.width()


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_kopf_setzt_die_knoepfe_unter_den_titel_statt_abzuschneiden(qtbot, darstellung_speicher, stufe):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    kopf = _kopf()
    fenster = _zeigen(qtbot, kopf, breite=1100)
    assert kopf.knopfreihe.y() < kopf.titel_label.height()
    for breite in (420, 330, 1100):
        fenster.resize(breite, 600)
        qtbot.wait(30)
        assert fenster.width() == breite and _abgeschnitten(fenster) == []
        assert (kopf.knopfreihe.y() >= kopf.titel_label.height()) is (breite < 1100)


def test_zusatz_einer_ansicht_mit_eigenem_kopf(qtbot):
    """`zusatz_setzen` machte aus dem unbenutzten Label des Rahmens sonst ein eigenes Fenster."""
    class Ansicht(QWidget):
        eigener_titel = True

        def __init__(self):
            super().__init__()
            self.kopf = AnsichtsKopf("Teilnehmer")
            QVBoxLayout(self).addWidget(self.kopf)

    rahmen = AnsichtenRahmen()
    qtbot.addWidget(rahmen)
    ansicht = Ansicht()
    rahmen.ansichten_setzen({a.schluessel: ansicht if a.schluessel == "teilnehmer" else QWidget() for a in ANSICHTEN})
    rahmen.show()
    rahmen.oeffnen("teilnehmer")
    vorher = {w for w in QApplication.topLevelWidgets() if w.isVisible()}
    rahmen.zusatz_setzen("teilnehmer", "3 Starts")
    rahmen.zusatz_setzen("zeitplan", "2 Richter")
    assert ansicht.kopf.unterzeile_label.text() == "3 Starts" and ansicht.kopf.unterzeile_label.isVisible()
    assert rahmen.zusatz("teilnehmer") == "3 Starts" and rahmen.zusatz("zeitplan") == "2 Richter"
    assert {w for w in QApplication.topLevelWidgets() if w.isVisible()} == vorher


# --- Karten, Kacheln, Schilder ---------------------------------------------------------------


def test_karte_und_zeilen_nicht_abgeschnitten(qtbot, darstellung_speicher):
    darstellung_speicher["schrift"] = "sehr_gross"
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    karte = Karte("Zurückholen", link_knopf("Alle zeigen"))
    zeile = karte.zeile("Ganze Sicherung", "zum Beispiel auf einem neuen Rechner, wenn der alte nicht mehr geht",
                        Schild("empfohlen", "fertig"), QPushButton("Auswählen"), darunter=Fortschrittsbalken(3, 13))
    karte.inhalt.addWidget(QCheckBox("Vor dem Löschen sichern"))
    fenster = _zeigen(qtbot, karte, breite=520)
    assert _abgeschnitten(fenster) == []
    zeile.setzen("Neu", "")
    assert not zeile.erklaerung_label.isVisible()
    zeile.setzen("Neu", "wieder da")
    assert zeile.erklaerung_label.isVisible()


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_hakenzeile_groesse_tastatur_und_vorlesename(qtbot, darstellung_speicher, design):
    darstellung_speicher.update(design=design, schrift="sehr_gross")
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    lang = "Teilnehmer erfasst (auch über „Meldungen einlesen“: Formulare, CSV oder OMA)"
    zeile = HakenZeile(lang, "Mit den Meldungen", link_knopf("Ausblenden"))
    zeile.hinweis_setzen("heute erstellt, bitte abhaken")
    karte = Karte("Checkliste")
    karte.inhalt.addWidget(zeile)
    fenster = _zeigen(qtbot, karte, breite=420)
    assert _abgeschnitten(fenster) == []
    assert zeile.haken.accessibleName() == lang
    assert zeile.haken.accessibleDescription() == "heute erstellt, bitte abhaken · Mit den Meldungen"
    zeile.haken.clearFocus()
    ohne = zeile.haken.grab().toImage()
    zeile.haken.setFocus(Qt.TabFocusReason)
    qtbot.waitUntil(zeile.haken.hasFocus)
    assert zeile.haken.grab().toImage() != ohne  # Rahmen auch ohne eigenen Text am Kästchen
    qtbot.keyClick(zeile.haken, Qt.Key_Space)
    assert zeile.haken.isChecked() and not zeile.schild.isVisible()
    assert zeile.haken.accessibleDescription() == "Mit den Meldungen"


def test_hakenzeile_klick_auf_den_text(qtbot):
    zeile = HakenZeile("Zeitplan erstellt")
    _zeigen(qtbot, zeile)
    mitte = zeile.text_label.geometry().center()
    qtbot.mouseClick(zeile, Qt.RightButton, pos=mitte)
    assert not zeile.haken.isChecked()
    qtbot.mouseClick(zeile, Qt.LeftButton, pos=mitte)
    assert zeile.haken.isChecked()
    zeile.haken.setEnabled(False)
    qtbot.mouseClick(zeile, Qt.LeftButton, pos=mitte)
    assert zeile.haken.isChecked()


def test_umbruchlabel_wird_auch_wieder_niedriger(qtbot):
    karte = Karte("Das steht an")
    zeile = karte.zeile("Titel", "Karla Krüger, Clara Claasen, Daniel Dietrich und 7 weitere Starts")
    karte.inhalt.addStretch()
    fenster = _zeigen(qtbot, karte, breite=300)
    zwei_zeilen = zeile.erklaerung_label.height()
    fenster.resize(900, 600)
    qtbot.waitUntil(lambda: zeile.erklaerung_label.height() < zwei_zeilen, timeout=WARTEZEIT_MS)
    assert _abgeschnitten(fenster) == []


def test_texte_sind_nie_html(qtbot):
    karte = Karte("<b>Verein</b>")
    zeile = karte.zeile("<i>x</i>", "<u>y</u>")
    kachel, kopf = Kachel("<b>1</b>", "<b>x</b>"), AnsichtsKopf("<b>t</b>", "<b>u</b>")
    fuss = FussLeiste("<b>a</b>")
    labels = [w for teil in (karte, zeile, kachel, kopf, fuss, Schild("<b>")) for w in (teil, *teil.findChildren(QLabel))
              if isinstance(w, QLabel) and w.text()]
    assert len(labels) >= 9 and all(w.textFormat() == Qt.PlainText for w in labels)


def test_kachel_zustaende_tastatur_und_vorlesename(qtbot):
    kachel = Kachel("3", "ohne Startnummer", "offen")
    _zeigen(qtbot, kachel, breite=260)
    assert kachel.accessibleName() == "3 ohne Startnummer" and _f("SIGNAL_RAND") in _farben(kachel)
    kachel.setzen("", "alle haben eine Startnummer", "fertig")
    assert kachel.accessibleName() == "alle haben eine Startnummer"
    assert kachel.haken_label.isVisible() and not kachel.wert_label.isVisible()
    assert _f("SIGNAL_RAND") not in _farben(kachel)
    geklickt = []
    kachel.clicked.connect(lambda: geklickt.append(1))
    kachel.setFocus()
    qtbot.keyClick(kachel, Qt.Key_Space)
    qtbot.mouseClick(kachel, Qt.LeftButton, pos=kachel.text_label.geometry().center())
    assert geklickt == [1, 1]
    assert Kachel("5", "Starts", klickbar=False).focusPolicy() == Qt.NoFocus


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_kacheln_einer_reihe_gleich_hoch_und_mit_umbruch(qtbot, darstellung_speicher, stufe):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    kacheln = [Kachel("13", "Starts"), Kachel("", "alle haben eine Startnummer", "fertig"),
               Kachel("3 von 13", "bewertet", "offen")]
    reihe = QWidget()
    zeile = QHBoxLayout(reihe)
    for kachel in kacheln:
        zeile.addWidget(kachel, 1)
    fenster = _zeigen(qtbot, reihe, breite=520, hoehe=200)
    assert len({k.height() for k in kacheln}) == 1 and _abgeschnitten(fenster) == []


def test_fortschrittsbalken(qtbot):
    balken = Fortschrittsbalken(3, 13, "bewertet")
    assert balken.accessibleName() == "3 von 13 bewertet" and (balken.value(), balken.maximum()) == (3, 13)
    balken.setzen(0, 0)  # 0 bis 0 wäre in Qt ein laufender Balken
    assert balken.maximum() == 1 and balken.value() == 0


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_schild_zeigt_jeden_zustand_in_jedem_design(qtbot, darstellung_speicher, design):
    schild = Schild("offen")
    _zeigen(qtbot, schild)
    darstellung_speicher["design"] = design  # Wechsel am sichtbaren Schild
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    for zustand, (flaeche, schrift, _zeichen) in SCHILD_ZUSTAENDE.items():
        schild.setzen("Chip-Nr. fehlt", zustand)
        qtbot.wait(5)
        farben = _farben(schild)
        assert _f(schrift) in farben and (not flaeche or _f(flaeche) in farben), zustand
        assert schild.size() == schild.sizeHint() and schild.text() == "Chip-Nr. fehlt"
    with pytest.raises(KeyError):
        schild.setzen("x", "gibt es nicht")


def test_hinweiszeile_nur_mit_text(qtbot):
    hinweis = HinweisZeile("fehlt", QPushButton("Startnummern vergeben"))
    fenster = _zeigen(qtbot, hinweis, breite=360)
    assert not hinweis.isVisible()
    hinweis.setzen("3 Teilnehmer haben noch keine Startnummer und stehen deshalb nicht im Zeitplan.")
    qtbot.wait(20)
    assert hinweis.isVisible() and _f("BAND_HELL") in _farben(hinweis) and _abgeschnitten(fenster) == []
    hinweis.setzen("")
    assert not hinweis.isVisible()


def test_filterchips_wahl_signal_und_pfeiltasten(qtbot):
    chips, signale = FilterChips(), []
    chips.gewaehlt.connect(signale.append)
    fenster = _zeigen(qtbot, chips, breite=700)
    chips.setzen([("alle", "Alle 16"), ("nr", "Ohne Startnummer 3"), ("geld", "Nicht bezahlt 2")])
    assert chips.wahl() == "alle" and signale == []
    qtbot.waitUntil(lambda: chips.chip("geld").x() > chips.chip("nr").x() > 0, timeout=WARTEZEIT_MS)
    qtbot.mouseClick(chips.chip("geld"), Qt.LeftButton)
    assert signale == ["geld"]
    chips.chip("geld").setFocus()
    qtbot.waitUntil(chips.chip("geld").hasFocus)
    qtbot.keyClick(chips.chip("geld"), Qt.Key_Left)
    assert signale == ["geld", "nr"] and chips.wahl() == "nr"
    chips.setzen([("alle", "Alle 16"), ("nr", "Ohne Startnummer 2"), ("geld", "Nicht bezahlt 2")])
    assert chips.wahl() == "nr" and chips.chip("nr").text() == "Ohne Startnummer 2"
    chips.setzen([("alle", "Alle 16"), ("geld", "Nicht bezahlt 2")])  # der gewählte Filter fällt weg
    assert chips.wahl() == "alle" and not chips.chip("nr").isVisible() and signale == ["geld", "nr"]
    chips.waehlen("geld")
    assert chips.wahl() == "geld" and signale == ["geld", "nr"]
    fenster.resize(230, 300)
    qtbot.wait(20)
    assert _abgeschnitten(fenster) == []


# --- Fußleiste -------------------------------------------------------------------------------


def _fuss() -> FussLeiste:
    return FussLeiste("Zeile anklicken, um jemanden zu bearbeiten.", AktionsLeiste(
        QPushButton("Bearbeiten"), WechselKnopf("Als bezahlt markieren", "Doch nicht bezahlt"),
        QPushButton("Keine Teilnahme"), MehrKnopf([("a", print)])))


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("breite", [1660, 1010, 560])
def test_fussleiste_immer_gleich_hoch(qtbot, darstellung_speicher, stufe, breite):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    fuss = _fuss()
    fenster = _zeigen(qtbot, fuss, breite=breite)
    hoehe = fuss.height()
    assert not fuss.aktionen.isVisible()
    for schritt in (lambda: fuss.auswahl_setzen("Nr. 7 · Mia Muster mit Bello"),
                    lambda: fuss.melden("Nr. 7: als bezahlt markiert.", rueckgaengig=True),
                    lambda: fuss.melden("Gespeichert: " + "sehr langer Text " * 40),
                    lambda: fuss.auswahl_setzen("")):
        schritt()
        qtbot.wait(20)
        assert fuss.height() == hoehe and _abgeschnitten(fenster) == []


def test_fussleiste_meldung_auswahl_und_rueckgaengig(qtbot):
    fuss, zurueck = _fuss(), []
    fuss.rueckgaengig.connect(lambda: zurueck.append(1))
    _zeigen(qtbot, fuss)
    assert fuss.text_label.text().startswith("Zeile anklicken") and not fuss.status_label.isVisible()
    fuss.auswahl_setzen("Nr. 7")
    assert fuss.text_label.text() == "Nr. 7" and fuss.aktionen.isVisible()
    fuss.melden("Bezahlt.", rueckgaengig=True)
    assert fuss.status_label.isVisible() and fuss.rueckgaengig_knopf.isVisible()
    qtbot.mouseClick(fuss.rueckgaengig_knopf, Qt.LeftButton)
    assert zurueck == [1]
    fuss.auswahl_setzen("")  # Neuladen der Tabelle: Auswahl weg und wieder da, die Meldung bleibt
    fuss.auswahl_setzen("Nr. 7")
    assert fuss.meldung() == "Bezahlt."
    fuss.auswahl_setzen("Nr. 8")
    assert fuss.meldung() == "" and fuss.text_label.isVisible() and fuss.text_label.text() == "Nr. 8"


def test_fussleiste_dieselbe_zeile_spaeter_neu_gewaehlt_nimmt_die_meldung_weg(qtbot):
    fuss = _fuss()
    _zeigen(qtbot, fuss)
    fuss.auswahl_setzen("Nr. 7")
    fuss.auswahl_setzen("")  # Tabelle lädt neu, die Meldung kommt, dann steht die Auswahl wieder
    fuss.melden("Bezahlt.")
    fuss.auswahl_setzen("Nr. 7")
    qtbot.wait(20)
    assert fuss.meldung() == "Bezahlt."
    fuss.auswahl_setzen("")  # wirklich abgewählt: Meldung bleibt, bis wieder jemand gewählt wird
    qtbot.wait(20)
    assert fuss.meldung() == "Bezahlt."
    fuss.auswahl_setzen("Nr. 7")
    assert fuss.meldung() == "" and fuss.text_label.text() == "Nr. 7"


def test_fussleiste_schluessel_trennt_gleichlautende_zeilen(qtbot):
    fuss = _fuss()
    _zeigen(qtbot, fuss)
    fuss.auswahl_setzen("Ohne Nr. · Mia Muster", 1)
    fuss.melden("Bezahlt.")
    fuss.auswahl_setzen("Nr. 3 · Mia Muster", 1)  # dieselbe Zeile, nur neu beschriftet
    assert fuss.meldung() == "Bezahlt."
    fuss.auswahl_setzen("Nr. 3 · Mia Muster", 2)
    assert fuss.meldung() == ""


def _fokus_in_der_leiste(qtbot):
    tabelle = QTableWidget(2, 1)
    eins, zwei = QPushButton("Bearbeiten"), QPushButton("Bezahlt")
    fuss = FussLeiste("Zeile anklicken.", AktionsLeiste(eins, zwei))
    _zeigen(qtbot, QLineEdit(), tabelle, fuss)
    fuss.auswahl_setzen("Nr. 7")
    zwei.setFocus()
    qtbot.waitUntil(zwei.hasFocus)
    return tabelle, fuss, eins, zwei


@pytest.mark.parametrize("danach, ziel", [
    ("wieder da", "zwei"), ("gesperrt", "eins"), ("alles gesperrt", "tabelle"), ("weg", "tabelle")])
def test_fussleiste_haelt_die_tastatur_beim_neuladen(qtbot, danach, ziel):
    tabelle, fuss, eins, zwei = _fokus_in_der_leiste(qtbot)
    for knopf in (eins, zwei):  # so meldet eine Ansicht „nichts gewählt“
        knopf.setEnabled(False)
    fuss.auswahl_setzen("")
    if danach != "weg":
        eins.setEnabled(danach != "alles gesperrt")
        zwei.setEnabled(danach == "wieder da")
        fuss.auswahl_setzen("Nr. 7")
    erwartet = {"eins": eins, "zwei": zwei, "tabelle": tabelle}[ziel]
    qtbot.waitUntil(erwartet.hasFocus)
    qtbot.wait(20)
    assert erwartet.hasFocus() and fuss.aktionen.isVisible() == (danach != "weg")


def test_fussleiste_merkt_sich_den_knopf_auch_waehrend_sie_wartet(qtbot):
    """Auswahl kurz leer und gleich danach die Tastatur auf den Knopf: Unter Windows fiel genau das zusammen."""
    tabelle, fuss, _eins, zwei = _fokus_in_der_leiste(qtbot)
    tabelle.setFocus()
    fuss.auswahl_setzen("")
    fuss.auswahl_setzen("Nr. 7")
    zwei.setFocus()
    qtbot.wait(20)
    assert zwei.hasFocus()
    for knopf in fuss._knoepfe:
        knopf.setEnabled(False)
    fuss.auswahl_setzen("")
    qtbot.waitUntil(tabelle.hasFocus)


def test_fussleiste_nimmt_die_tastatur_nicht_zurueck_wenn_die_ansicht_sie_setzt(qtbot):
    tabelle, fuss, eins, zwei = _fokus_in_der_leiste(qtbot)
    zwei.setEnabled(False)
    fuss.auswahl_setzen("")
    tabelle.setFocus()
    fuss.auswahl_setzen("Nr. 8")
    zwei.setEnabled(True)
    qtbot.wait(20)
    assert tabelle.hasFocus()
    zwei.setFocus()  # selbst weggegangen und danach neu geladen: bleibt, wo man ist
    eins.setFocus()
    zwei.setEnabled(False)
    qtbot.wait(20)
    assert eins.hasFocus()


def test_status_label_der_fussleiste_ersetzt_das_fruehere_label(qtbot):
    fuss = FussLeiste("Anleitung")
    _zeigen(qtbot, fuss, breite=420)
    pfad = r"C:\Users\Name\SHS-Pruefungsprogramm\Termine\Ausdrucke" + r"\Sehr-langer-Ordnername" * 6 + r"\Liste.pdf"
    fuss.status_label.setText(f"Gespeichert: {pfad}")
    assert fuss.status_label.isVisible() and not fuss.rueckgaengig_knopf.isVisible()
    assert fuss.status_label.text().endswith("Liste.pdf")  # ganz für Code, Vorlesen und Hinweis
    assert fuss.status_label.gekuerzt() and "Liste.pdf" in fuss.status_label.toolTip()
    fuss.status_label.setText("Kurz <b>")
    assert not fuss.status_label.gekuerzt() and fuss.status_label.toolTip() == ""
    fuss.status_label.setText("")
    assert fuss.text_label.isVisible()


def test_rueckgaengig_speicher_arbeitet_mit_kopf_und_fussleiste(qtbot):
    knopf, fuss, texte = QPushButton("Rückgängig"), FussLeiste(), []
    speicher = RueckgaengigSpeicher(knopf)

    def zurueck():
        eintrag = speicher.entnehmen()
        if eintrag:
            texte.append(eintrag[1]())

    knopf.clicked.connect(zurueck)
    fuss.rueckgaengig.connect(zurueck)
    _zeigen(qtbot, AnsichtsKopf("Teilnehmer", neben=(knopf,)), fuss)
    speicher.merken("Nr. 7 bezahlt", lambda: "Zurückgenommen.")
    fuss.melden("Nr. 7: als bezahlt markiert.", rueckgaengig=True)
    qtbot.mouseClick(fuss.rueckgaengig_knopf, Qt.LeftButton)
    assert texte == ["Zurückgenommen."] and not knopf.isEnabled()


# --- Tabelle ---------------------------------------------------------------------------------


@pytest.fixture
def tabelle(qtbot):
    t = QTableWidget(3, 3)
    t.setHorizontalHeaderLabels(["Nr.", "Name", "Hinweis"])
    tabelle_einrichten(t, zweizeilig=True)
    for z, (nr, name, hund, schild) in enumerate((("1", "Albers, Anna", "Aika · Dreikampf LK 1", ""),
                                                  ("2", "Brandt, Ben", "Bruno · Dreikampf LK 1", "Chip-Nr. fehlt"),
                                                  ("21", "Claasen, Clara", "Cleo · Trümmerfeld LK 2", ""))):
        t.setItem(z, 0, QTableWidgetItem(nr))
        t.setItem(z, 1, zelle_ausstatten(QTableWidgetItem(name), unterzeile=hund))
        t.setItem(z, 2, zelle_ausstatten(QTableWidgetItem(schild), schild="fehlt" if schild else ""))
    t.resizeColumnsToContents()
    karte = Karte()
    karte.inhalt.addWidget(t)
    _zeigen(qtbot, karte, QPushButton("danach"))
    return t


def _zellfarben(t, zeile, spalte) -> set[str]:
    r = t.visualRect(t.model().index(zeile, spalte))
    bild = t.viewport().grab(r).toImage()
    return {bild.pixelColor(x, y).name().upper() for x in range(bild.width()) for y in range(bild.height())}


def test_tabelle_zweizeilig_schild_und_auswahl(tabelle):
    t = tabelle
    assert t.rowHeight(0) == zeilenhoehe(t.font(), True)
    assert t.item(1, 1).text() == "Brandt, Ben"  # Sortieren, Suchen und Tests sehen nur den Namen
    assert t.item(1, 1).data(Qt.AccessibleTextRole) == "Brandt, Ben, Bruno · Dreikampf LK 1"
    assert {_f("TEXT"), _f("TEXT_GEDAEMPFT"), _f("KARTE")} <= _zellfarben(t, 1, 1)
    assert {_f("BAND_HELL"), _f("BAND_TEXT")} <= _zellfarben(t, 1, 2)
    t.selectRow(1)
    assert {_f("AUSWAHL"), _f("AKZENT")} <= _zellfarben(t, 1, 0) and _f("AKZENT") not in _zellfarben(t, 1, 2)
    assert _f("AUSWAHL") not in _zellfarben(t, 0, 0)


def test_tabelle_eigene_flaeche_bleibt_in_der_auswahl(tabelle):
    tabelle.item(2, 1).setBackground(QBrush(desktop_darstellung._farbe("ungespeichert_bg")))
    tabelle.selectRow(2)
    farben = _zellfarben(tabelle, 2, 1)
    assert _f("ungespeichert_bg") in farben and _f("AUSWAHL") not in farben


def test_tabelle_kaestchen_bleibt_bedienbar(tabelle, qtbot):
    item = QTableWidgetItem("bezahlt")
    item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable)
    item.setCheckState(Qt.Unchecked)
    tabelle.setItem(0, 0, item)
    tabelle.setColumnWidth(0, 120)
    r = tabelle.visualItemRect(item)
    for x in range(r.left() + 4, r.left() + 24, 4):  # die Stelle des Kästchens hängt am Stil
        qtbot.mouseClick(tabelle.viewport(), Qt.LeftButton, pos=QPoint(x, r.center().y()))
        if item.checkState() == Qt.Checked:
            break
    assert item.checkState() == Qt.Checked


def test_tabelle_gekuerztes_steht_im_hinweis(tabelle, monkeypatch):
    gezeigt = []
    monkeypatch.setattr(QToolTip, "showText", lambda _pos, text, *_a: gezeigt.append(text))

    def zeigen():
        index = tabelle.model().index(2, 1)
        punkt = tabelle.visualRect(index).center()
        QApplication.sendEvent(tabelle.viewport(), QHelpEvent(QEvent.ToolTip, punkt, tabelle.viewport().mapToGlobal(punkt)))

    zeigen()
    assert not any("Cleo" in t for t in gezeigt)
    tabelle.setColumnWidth(1, 60)
    zeigen()
    assert any("Claasen, Clara" in t and "Cleo" in t for t in gezeigt)


def test_tabelle_folgt_design_und_schriftstufe(tabelle, darstellung_speicher, qtbot):
    vorher = tabelle.rowHeight(0)
    darstellung_speicher.update(design="dunkel", schrift="sehr_gross")
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    symbole_auffrischen(tabelle.window())
    qtbot.wait(20)
    assert tabelle.rowHeight(0) == zeilenhoehe(tabelle.font(), True) > vorher
    assert _f("KARTE") == "#20262A" and _f("KARTE") in _zellfarben(tabelle, 0, 1)


def test_tabelle_zeigt_den_tastaturrahmen(tabelle, qtbot):
    fenster = tabelle.window()
    fenster.findChild(QPushButton).setFocus()
    ohne = tabelle.grab().toImage()
    tabelle.setFocus(Qt.TabFocusReason)
    qtbot.waitUntil(tabelle.hasFocus)
    assert tabelle.grab().toImage().pixelColor(tabelle.width() // 2, 0) != ohne.pixelColor(tabelle.width() // 2, 0)


# --- Alles zusammen --------------------------------------------------------------------------


@pytest.mark.parametrize("groesse", [(1093, 540), (1280, 720)])
def test_fussleiste_bleibt_im_rahmen_sichtbar(qtbot, darstellung_speicher, groesse):
    """Kopf, Hinweis, Tabelle und Fußleiste passen auch bei „Sehr groß“ ohne Rollen in die Ansicht."""
    darstellung_speicher["schrift"] = "sehr_gross"
    desktop_darstellung._darstellung_anwenden(QApplication.instance())

    class Ansicht(QWidget):
        eigener_titel = True

        def __init__(self):
            super().__init__()
            self.kopf, self.hinweis, self.fuss = _kopf(), HinweisZeile(), _fuss()
            karte, t = Karte(), QTableWidget(60, 4)
            tabelle_einrichten(t, True)
            karte.inhalt.addWidget(t)
            spalte = QVBoxLayout(self)
            for w in (self.kopf, self.hinweis, karte, self.fuss):
                spalte.addWidget(w)
            self.hinweis.setzen("3 Teilnehmer haben noch keine Startnummer.")

    rahmen = AnsichtenRahmen()
    qtbot.addWidget(rahmen)
    ansicht = Ansicht()
    rahmen.ansichten_setzen({"teilnehmer": ansicht})
    rahmen.resize(*groesse)
    rahmen.show()
    qtbot.waitExposed(rahmen)
    qtbot.wait(40)
    seite = ansicht.parentWidget().parentWidget()
    assert rahmen.size().toTuple() == groesse
    assert (seite.verticalScrollBar().maximum(), seite.horizontalScrollBar().maximum()) == (0, 0)
    assert _abgeschnitten(ansicht) == []


def test_spaltenreihe_bricht_bei_wenig_breite_um(qtbot):
    links, rechts = QLabel("links"), QLabel("rechts")
    reihe = SpaltenReihe(links, rechts, zeichen=30)
    fenster = _zeigen(qtbot, reihe)
    assert reihe.nebeneinander() and links.x() < rechts.x()
    fenster.resize(max(fenster.minimumSizeHint().width(), 200), 600)
    qtbot.waitUntil(lambda: not reihe.nebeneinander() and links.y() < rechts.y())
    fenster.resize(900, 600)
    qtbot.waitUntil(reihe.nebeneinander)


def test_rollbereich_laesst_kopf_und_fussleiste_im_fenster(qtbot):
    """Viel Inhalt: gerollt wird nur dazwischen, die Ansicht selbst verlangt nicht mehr Höhe als das Fenster."""
    lang = QLabel("\n".join(["Zeile"] * 80))
    bereich, fuss = RollBereich(lang), FussLeiste("Anleitung")
    ansicht = QWidget()
    layout = QVBoxLayout(ansicht)
    layout.addWidget(AnsichtsKopf("Titel", "Unterzeile"))
    layout.addWidget(bereich, 1)
    layout.addWidget(fuss)
    qtbot.addWidget(ansicht)
    ansicht.resize(700, 500)
    ansicht.show()
    assert layout.totalHeightForWidth(700) < 500
    qtbot.waitUntil(lambda: bereich.verticalScrollBar().maximum() > 0)
    assert fuss.geometry().bottom() < ansicht.height()


def test_rollbereich_ohne_knoepfe_laesst_sich_mit_der_tastatur_rollen(qtbot):
    """Nur wenn es etwas zu rollen gibt und sonst nichts darin die Tastatur annimmt, ist er ein Tab-Halt."""
    text, knopf = QLabel("\n".join(["Zeile"] * 80)), QPushButton("Aufklappen")
    knopf.hide()
    bereich = RollBereich(text, knopf)
    fenster = _zeigen(qtbot, QPushButton("davor"), bereich, hoehe=300)
    leiste, rahmen = bereich.verticalScrollBar(), bereich.findChild(QFrame, "rollRahmen")
    qtbot.waitUntil(lambda: bereich.focusPolicy() == Qt.TabFocus)
    assert bereich in _tab_folge(fenster) and not rahmen.isVisible()

    fenster.activateWindow()
    bereich.setFocus()
    qtbot.waitUntil(rahmen.isVisible)
    assert rahmen.geometry() == bereich.viewport().geometry() and rahmen.geometry().right() < leiste.parent().x()
    for taste, stand in ((Qt.Key_End, leiste.maximum()), (Qt.Key_Home, 0), (Qt.Key_PageDown, leiste.pageStep()),
                         (Qt.Key_PageUp, 0), (Qt.Key_Down, leiste.singleStep()), (Qt.Key_Up, 0)):
        qtbot.keyClick(bereich, taste)
        assert leiste.value() == stand, taste
    bereich.clearFocus()
    assert not rahmen.isVisible()

    knopf.show()  # ein Knopf darin genügt, dorthin rollt Qt selbst
    qtbot.waitUntil(lambda: bereich.focusPolicy() == Qt.NoFocus)
    knopf.hide()
    qtbot.waitUntil(lambda: bereich.focusPolicy() == Qt.TabFocus)
    text.setText("kurz")  # nichts mehr zu rollen
    qtbot.waitUntil(lambda: bereich.focusPolicy() == Qt.NoFocus)


def _im_ausschnitt(bereich, widget, rechteck=None) -> bool:
    r = widget.rect() if rechteck is None else rechteck
    oben = widget.mapTo(bereich.viewport(), r.topLeft()).y()
    return 0 <= oben and oben + r.height() <= bereich.viewport().height()


def test_rollbereich_zeigt_das_mit_der_tastatur_betretene_element(qtbot):
    """Auch beim Betreten von außen; ein Mausklick und die Rückkehr ins Fenster rollen nichts."""
    davor, danach = QPushButton("davor"), QPushButton("danach")
    knoepfe = [QPushButton(f"Knopf {i}") for i in range(3)]
    zeilen = []
    for knopf in knoepfe:
        zeilen += [knopf, QLabel("\n".join(["Zeile"] * 30))]
    bereich = RollBereich(*zeilen[:-1])
    fenster = _zeigen(qtbot, davor, bereich, danach, hoehe=300)
    leiste = bereich.verticalScrollBar()
    qtbot.waitUntil(lambda: leiste.maximum() > 0)

    leiste.setValue(leiste.maximum())
    davor.setFocus()
    qtbot.keyClick(davor, Qt.Key_Tab)
    assert fenster.focusWidget() is knoepfe[0] and _im_ausschnitt(bereich, knoepfe[0])
    leiste.setValue(0)
    danach.setFocus()
    qtbot.keyClick(danach, Qt.Key_Backtab, Qt.ShiftModifier)
    assert fenster.focusWidget() is knoepfe[2] and _im_ausschnitt(bereich, knoepfe[2])

    leiste.setValue(0)
    anderes = _zeigen(qtbot, QPushButton("anderes Fenster"))
    qtbot.waitUntil(anderes.isActiveWindow)
    with qtbot.waitActive(fenster):
        fenster.activateWindow()
    qtbot.wait(20)
    assert fenster.focusWidget() is knoepfe[2] and leiste.value() == 0

    davor.setFocus()
    leiste.setValue(knoepfe[1].y() + 10)  # oben angeschnitten
    stand = leiste.value()
    qtbot.mousePress(knoepfe[1], Qt.LeftButton)
    assert fenster.focusWidget() is knoepfe[1] and leiste.value() == stand
    qtbot.mouseRelease(knoepfe[1], Qt.LeftButton)


@pytest.mark.parametrize("eingabe", ["klick", "rad", "finger", "umschalttaste"])
def test_rollbereich_rollt_nach_der_maus_erst_mit_der_naechsten_taste(qtbot, eingabe):
    """Setzt das Programm nach einem Klick den Fokus, bleibt der Ausschnitt stehen, auch später."""
    from PySide6.QtTest import QTest

    davor = QPushButton("davor")
    knoepfe = [QPushButton(f"Knopf {i}") for i in range(3)]
    bereich = RollBereich(knoepfe[0], QLabel("\n".join(["Zeile"] * 40)), *knoepfe[1:])
    fenster = _zeigen(qtbot, davor, bereich, hoehe=300)
    leiste = bereich.verticalScrollBar()
    qtbot.waitUntil(lambda: leiste.maximum() > 0)
    davor.setFocus()
    qtbot.keyClick(davor, Qt.Key_Tab)
    knoepfe[2].setFocus()  # nach einer Taste rollt auch das Programm
    assert _im_ausschnitt(bereich, knoepfe[2])

    leiste.setValue(0)
    ort = davor.mapTo(fenster, davor.rect().center())
    if eingabe == "rad":
        qtbot.keyClick(knoepfe[2], Qt.Key_Shift)
        QApplication.sendEvent(knoepfe[2], QWheelEvent(
            ort, fenster.mapToGlobal(ort), QPoint(), QPoint(0, 120), Qt.NoButton, Qt.NoModifier,
            Qt.NoScrollPhase, False))
        leiste.setValue(0)
    elif eingabe == "finger":
        geraet = QTest.createTouchDevice()
        QTest.touchEvent(fenster.windowHandle(), geraet).press(0, ort, fenster.windowHandle()).commit()
        QTest.touchEvent(fenster.windowHandle(), geraet).release(0, ort, fenster.windowHandle()).commit()
    else:
        QTest.mouseClick(fenster.windowHandle(), Qt.LeftButton, Qt.NoModifier, ort)
        if eingabe == "umschalttaste":
            QTest.keyClick(fenster.windowHandle(), Qt.Key_Shift)
    knoepfe[1].setFocus()
    qtbot.wait(20)
    assert leiste.value() == 0
    knoepfe[1].setEnabled(False)  # Qt gibt den Fokus an das nächste Element weiter und rollte dorthin
    assert fenster.focusWidget() is knoepfe[2] and leiste.value() == 0
    QTest.keyClick(fenster.windowHandle(), Qt.Key_Backtab, Qt.ShiftModifier)
    QTest.keyClick(fenster.windowHandle(), Qt.Key_Tab)
    assert fenster.focusWidget() is knoepfe[2] and _im_ausschnitt(bereich, knoepfe[2])


def _maus(ziel: QWidget) -> None:
    """Klick wie vom Betriebssystem: an das Fenster, nicht unmittelbar an das Element."""
    from PySide6.QtTest import QTest

    fenster = ziel.window()
    QTest.mouseClick(fenster.windowHandle(), Qt.LeftButton, Qt.NoModifier, ziel.mapTo(fenster, ziel.rect().center()))


@pytest.mark.parametrize("ziel", ["text", "feld_im_neuen_fenster"])
def test_auch_ein_klick_neben_das_element_mit_dem_fokus_haelt_den_ausschnitt(qtbot, ziel):
    """Ein Klick auf einen Text ändert den Fokus nicht; in einem Fenster ohne Fokus erreicht der erste Klick bei
    zusammengesetzten Feldern nur das Eingabefeld darin. Beide zählen als Maus."""
    text, unten = QLabel("Erklärung"), QPushButton("unten")
    feld = QSpinBox()
    feld.setFocusPolicy(Qt.ClickFocus)
    unten.setFocusPolicy(Qt.TabFocus if ziel == "text" else Qt.ClickFocus)
    bereich = RollBereich(text, feld, QLabel("\n".join(["Zeile"] * 40)), unten)
    fenster = _zeigen(qtbot, bereich, hoehe=300)
    leiste = bereich.verticalScrollBar()
    qtbot.waitUntil(lambda: leiste.maximum() > 0)
    if ziel == "text":
        feld.setFocus()
        qtbot.keyClick(feld, Qt.Key_1)
        _maus(text)
    else:
        bereich.setFocusPolicy(Qt.NoFocus)
        assert fenster.focusWidget() is None
        _maus(feld.lineEdit())
        assert fenster.focusWidget() is feld
    unten.setFocus()
    qtbot.wait(20)
    assert fenster.focusWidget() is unten and leiste.value() == 0


@pytest.mark.parametrize("weg", ["sperren", "verstecken", "entfernen"])
@pytest.mark.parametrize("flaeche", ["rollbereich", "seite", "dialog", "einstellungen", "rangliste"])
def test_knopf_der_beim_klick_verschwindet_laesst_den_ausschnitt_stehen(qtbot, flaeche, weg):
    """Qt gibt den Fokus dann an das nächste Element weiter und rollte dorthin, senkrecht und waagerecht."""
    from desktop_dialoge_basis import _scrollflaeche
    from desktop_einstellungen import EinstellungenDialog
    from desktop_rangliste import _Kartenbereich

    knopf, naechster = QPushButton("Weg damit"), QPushButton("nächster")
    inhalt = QWidget()
    zeilen = QVBoxLayout(inhalt)
    zeilen.addWidget(knopf, 0, Qt.AlignLeft)
    zeilen.addWidget(QLabel("\n".join(["Zeile " * 60] * 60)))
    zeilen.addWidget(naechster, 0, Qt.AlignRight)
    if flaeche == "rollbereich":
        aussen = bereich = RollBereich(inhalt)
    elif flaeche == "seite":
        aussen = AnsichtenRahmen()
        aussen.ansichten_setzen({"ueberblick": inhalt})
        bereich = inhalt.parentWidget().parentWidget()
    elif flaeche == "dialog":
        aussen = bereich = _scrollflaeche(inhalt)
    elif flaeche == "einstellungen":
        aussen = EinstellungenDialog()
        bereich = aussen.inhalt.parentWidget().parentWidget()
        aussen.inhalt = bereich.takeWidget()
        bereich.setWidget(inhalt)
    else:
        aussen = bereich = _Kartenbereich(lambda: None)
        bereich.setWidget(inhalt)

    def weg_damit():
        if weg == "sperren":
            knopf.setEnabled(False)
        elif weg == "verstecken":
            knopf.hide()
        else:
            knopf.setParent(None)

    knopf.clicked.connect(weg_damit)
    fenster = _zeigen(qtbot, aussen, hoehe=400)
    senkrecht, waagerecht = bereich.verticalScrollBar(), bereich.horizontalScrollBar()
    qtbot.waitUntil(lambda: senkrecht.maximum() > 0 and waagerecht.maximum() > 0)
    senkrecht.setValue(4)
    _maus(knopf)
    qtbot.wait(20)
    assert fenster.focusWidget() is naechster
    assert (senkrecht.value(), waagerecht.value()) == (4, 0)


@pytest.mark.parametrize("taste", ["vor", "zurueck", "maus"])
def test_ineinander_steckende_rollflaechen_zeigen_dasselbe_element(qtbot, taste):
    """Eine Ansicht mit eigenem Rollbereich in der Seite, die auf kleinen Bildschirmen ebenfalls rollt: Beide zeigen
    das Element, in einer Liste die gewählte Zeile; nach einem Klick rollt keine."""
    from PySide6.QtWidgets import QListWidget

    oben, unten = QPushButton("oben"), QListWidget()
    unten.addItems([f"Zeile {i}" for i in range(60)])
    unten.setFixedHeight(120)
    unten.setCurrentRow(30)
    rollbereich = RollBereich(oben, QLabel("\n".join(["Zeile"] * 40)), unten)
    rollbereich.setFixedHeight(300)
    ansicht = QWidget()
    zeilen = QVBoxLayout(ansicht)
    for w in (QLabel("\n".join(["davor"] * 20)), rollbereich, QLabel("\n".join(["danach"] * 20))):
        zeilen.addWidget(w)
    rahmen = AnsichtenRahmen()
    rahmen.ansichten_setzen({"ueberblick": ansicht})
    fenster = _zeigen(qtbot, rahmen, hoehe=260)
    seite = ansicht.parentWidget().parentWidget()
    leisten = [b.verticalScrollBar() for b in (seite, rollbereich, unten)]
    qtbot.waitUntil(lambda: all(leiste.maximum() > 0 for leiste in leisten))
    menue = rahmen.seitenleiste.knopf("ueberblick")
    menue.setFocus()

    if taste == "maus":
        for leiste in leisten:
            leiste.setValue(0)
        _maus(rahmen.seitenleiste.knopf("ueberblick"))
        for element in (unten, oben):
            element.setFocus()
            assert [leiste.value() for leiste in leisten] == [0, 0, 0]
        rollbereich.element_zeigen(unten)  # ausdrücklich, wie nach „Hoch“ im Zeitplan: nur die eigene Fläche
        assert leisten[0].value() == 0 and leisten[1].value() > 0
        return
    for leiste in leisten:
        leiste.setValue(leiste.maximum() if taste == "vor" else 0)
    if taste == "vor":
        qtbot.keyClick(menue, Qt.Key_Tab)
        assert fenster.focusWidget() is oben
        assert _im_ausschnitt(rollbereich, oben) and _im_ausschnitt(seite, oben)
        qtbot.keyClick(oben, Qt.Key_Tab)
    else:
        qtbot.keyClick(menue, Qt.Key_Backtab, Qt.ShiftModifier)
    assert fenster.focusWidget() is unten
    zeile = unten.visualRect(unten.currentIndex())
    assert unten.viewport().rect().contains(zeile)
    for bereich in (rollbereich, seite):
        assert _im_ausschnitt(bereich, unten.viewport(), zeile)


def test_rollbereich_folgt_der_gewaehlten_tabellenzeile(qtbot):
    davor = QPushButton("davor")
    tabelle = QTableWidget(40, 2)
    for zeile in range(40):
        for spalte in range(2):
            tabelle.setItem(zeile, spalte, QTableWidgetItem(f"{zeile}/{spalte}"))
    tabelle_einrichten(tabelle)
    tabelle.setSizeAdjustPolicy(QTableWidget.AdjustToContents)
    tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    tabelle.setFixedHeight(sum(tabelle.rowHeight(z) for z in range(40)) + 60)
    bereich = RollBereich(QLabel("Text\n" * 5), tabelle)
    fenster = _zeigen(qtbot, davor, bereich, hoehe=350)
    leiste = bereich.verticalScrollBar()

    def zeile_zu_sehen() -> bool:
        r = tabelle.visualRect(tabelle.currentIndex())
        return _im_ausschnitt(bereich, tabelle.viewport(), r)

    tabelle.setCurrentCell(20, 0)
    davor.setFocus()
    leiste.setValue(0)
    qtbot.keyClick(davor, Qt.Key_Tab)
    assert fenster.focusWidget() is tabelle and tabelle.currentRow() == 20 and zeile_zu_sehen()
    for taste in [Qt.Key_Down] * 12 + [Qt.Key_PageUp, Qt.Key_PageDown] + [Qt.Key_Up] * 12:
        qtbot.keyClick(tabelle, taste)
        assert zeile_zu_sehen(), (taste, tabelle.currentRow())
    for taste, zeile in ((Qt.Key_End, 39), (Qt.Key_Home, 0)):
        qtbot.keyClick(tabelle, taste, Qt.ControlModifier)
        assert tabelle.currentRow() == zeile and zeile_zu_sehen()

    r = tabelle.visualRect(tabelle.model().index(10, 0))
    leiste.setValue(tabelle.viewport().mapTo(bereich.widget(), r.topLeft()).y() + 5)  # Zeile 10 oben angeschnitten
    stand = leiste.value()
    qtbot.mouseClick(tabelle.viewport(), Qt.LeftButton, pos=r.center())
    assert tabelle.currentRow() == 10 and leiste.value() == stand


@pytest.mark.parametrize("klasse", ["QAbstractItemView", "QMenu", "QMessageBox", "QTipLabel"])
def test_auch_tabellen_und_menues_in_der_programmschrift(darstellung_speicher, klasse):
    """Windows gibt diesen Klassen eine eigene Schrift (Segoe UI 9 pt); offscreen wird das hier nachgestellt."""
    qapp = QApplication.instance()
    fremd = QFont(qapp.font())
    fremd.setPointSizeF(7)
    qapp.setFont(fremd, klasse)
    for stufe in ("normal", "sehr_gross"):
        darstellung_speicher["schrift"] = stufe
        desktop_darstellung._darstellung_anwenden(qapp)
        assert QApplication.font(klasse).pointSizeF() == qapp.font().pointSizeF()
        assert QApplication.font(klasse).family() == qapp.font().family()


def test_karten_nebeneinander_oder_untereinander(qtbot):
    """Alle Karten sind so hoch wie die höchste; auf schmaler oder niedriger Fläche rollt nur der Bereich."""
    karten = [Karte("Eins"), Karte("Zwei")]
    for nr, karte in enumerate(karten, start=1):
        for i in range(nr * 3):
            karte.zeile(f"Zeile {i}", "eine Erklärung, die bei wenig Platz umbricht", QPushButton("Öffnen"))
        karte.inhalt.addStretch(1)
    reihe = SpaltenReihe(*karten, zeichen=34)
    bereich = RollBereich(reihe)
    fenster = _zeigen(qtbot, bereich, breite=1100)
    assert reihe.nebeneinander()
    assert karten[0].height() == karten[1].height() and abs(karten[0].width() - karten[1].width()) <= 1
    fenster.resize(420, 300)
    qtbot.wait(20)
    assert not reihe.nebeneinander() and karten[0].width() == karten[1].width()
    assert bereich.verticalScrollBar().maximum() > 0 and bereich.horizontalScrollBar().maximum() == 0
    assert _abgeschnitten(bereich) == []
    fenster.resize(1100, 600)
    qtbot.wait(20)
    assert reihe.nebeneinander()


def test_meldung_wird_vorgelesen_wenn_ein_bildschirmleser_laeuft(qtbot, monkeypatch):
    import desktop_bausteine

    angesagt = []

    class Leser:
        isActive = staticmethod(lambda: True)
        updateAccessibility = staticmethod(lambda ereignis: angesagt.append(ereignis.message()))

    monkeypatch.setattr(desktop_bausteine, "QAccessible", Leser)
    fuss = FussLeiste("Anleitung")
    _zeigen(qtbot, fuss)
    fuss.melden("Nr. 7: als bezahlt markiert.")
    fuss.meldung_weg()
    assert angesagt == ["Nr. 7: als bezahlt markiert."]


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_gesperrter_menuepunkt_ist_grau(qtbot, design):
    """UX-Test 25.12.2026: Ein gesperrter Eintrag sah aus wie ein wählbarer."""
    import desktop_darstellung as dd

    farben = dd._DESIGNS[design]
    regel = next(z for z in dd._QSS_TEMPLATE.split("}") if "QMenu::item:disabled" in z)
    stil = ("QWidget { color: %s; background: %s; }" % (farben["TEXT"], farben["FLAECHE"])
            + "QMenu::item:disabled" + regel.split("QMenu::item:disabled")[1].replace("@@TEXT_DISABLED@@", farben["TEXT_DISABLED"]) + "}")
    gesperrt, frei = QPushButton("Aktualisieren"), QPushButton("Aktualisieren")
    gesperrt.setEnabled(False)
    mehr = MehrKnopf([gesperrt, frei])
    _zeigen(qtbot, mehr)
    menue = mehr.menu()
    menue.setStyleSheet(stil)  # nur am Menü, nicht an der ganzen Anwendung
    mehr._fuellen()
    menue.resize(menue.sizeHint())
    bild = menue.grab().toImage()
    grund = QColor(farben["FLAECHE"]).lightness()

    def abstand(aktion):
        g = menue.actionGeometry(aktion)
        return max(abs(bild.pixelColor(x, y).lightness() - grund)
                   for x in range(g.left() + 20, g.right() - 4) for y in range(g.top() + 3, g.bottom() - 3))

    assert abstand(menue.actions()[0]) < abstand(menue.actions()[1]) * 0.8
