"""GUI-Tests: Reiter Verwaltung, Abrechnung Leistungsrichter und Checkliste.

Fixtures und Hilfen stehen in gui_hilfen.py (Aufteilung von test_app_gui.py, 11.11.2026)."""

from __future__ import annotations

import os
import sqlite3

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QWidget
from app import HauptFenster
from desktop_dialoge import TeilnehmerDialog
from db import (
    get_veranstaltung,
    set_veranstaltung,
)
from desktop_checkliste import ChecklisteAnsicht
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _lesefolge, _tab_folge


# --- Verwaltungs-/Kontaktdaten (Verband, Mitgliedsnummer, Wurftag, Anschrift, E-Mail,
# Telefon) ----------------------------------------------------------------------------


def test_verwaltungs_und_kontaktfelder_werden_im_dialog_erfasst(qtbot):
    dialog = TeilnehmerDialog(vergebene_nummern=set())
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.nachname.setText("Muster")
    dialog.vorname.setText("Max")
    dialog.rufname_hund.setText("Bello")
    dialog.verband.setText("VDH")
    dialog.mitgliedsnummer.setText("12345")
    dialog.wurftag.setText("2023-04-01")
    dialog.strasse.setText("Hauptstraße")
    dialog.hausnummer.setText("12a")
    dialog.plz.setText("61479")
    dialog.ort.setText("Höppern")
    dialog.email.setText("max.muster@example.com")
    dialog.telefon.setText("06171 123456")

    ergebnis = dialog.ergebnis()
    assert ergebnis.verband == "VDH"
    assert ergebnis.mitgliedsnummer == "12345"
    assert ergebnis.wurftag == "2023-04-01"
    assert ergebnis.strasse == "Hauptstraße"
    assert ergebnis.hausnummer == "12a"
    assert ergebnis.plz == "61479"
    assert ergebnis.ort == "Höppern"
    assert ergebnis.email == "max.muster@example.com"
    assert ergebnis.telefon == "06171 123456"


def test_verwaltungs_und_kontaktfelder_bleiben_ohne_eingabe_leer(qtbot):
    dialog = TeilnehmerDialog(vergebene_nummern=set())
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.nachname.setText("Muster")
    dialog.vorname.setText("Max")
    dialog.rufname_hund.setText("Bello")

    ergebnis = dialog.ergebnis()
    for feld in ("verband", "mitgliedsnummer", "wurftag", "strasse", "hausnummer", "plz", "ort", "email", "telefon"):
        assert getattr(ergebnis, feld) is None


def test_tooltips_mit_namen_aus_der_datei_sind_klartext(qtbot, conn):
    """Sicherheitskorrektur D-8/A-1: Tooltips mit Namen aus importierten Daten oder einer fremden Datei
    zeigen sie wörtlich (maskiert), nie als Markup."""
    from PySide6.QtWidgets import QPushButton

    from desktop_abrechnung import _SP_QUITTUNG, AbrechnungTab
    from desktop_rueckgaengig import RueckgaengigSpeicher

    markup = '<img src="C:/x/bild.png">'
    knopf = QPushButton()
    qtbot.addWidget(knopf)
    RueckgaengigSpeicher(knopf).merken(f"Löschen von „{markup}“", lambda: "")
    assert knopf.toolTip().startswith("<qt>") and "<img" not in knopf.toolTip()
    assert "&lt;img" in knopf.toolTip()

    _abrechnung_termin(conn)
    conn.execute("UPDATE veranstaltung SET wertungsrichter_1 = ?", (markup,))
    conn.commit()
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tooltip = tab.tabelle.cellWidget(0, _SP_QUITTUNG).toolTip()
    assert tooltip.startswith("<qt>") and "<img" not in tooltip and "&lt;img" in tooltip


def test_abrechnung_tab_zeigt_nur_eingetragene_richter_und_rechnet(qtbot, conn):
    import json
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    assert tab.tabelle.rowCount() == 2
    assert [tab.tabelle.item(r, 0).text() for r in range(2)] == ["Anna Alt", "Carla Claus"]
    assert tab.tabelle.item(0, 5).text() == "50,00 €"  # ohne Kilometer nur die Pauschale
    tab.tabelle.item(0, 1).setText("120")
    assert tab.tabelle.item(0, 4).text() == "42,00 €"
    assert tab.tabelle.item(0, 5).text() == "92,00 €"
    assert tab.gesamt_label.text() == "Gesamtsumme: 142,00 €"
    # gespeichert in der Termin-Datei, gehört zur Position 1
    assert json.loads(get_veranstaltung(conn)["lr_abrechnung"]) == {"1": {"km": "120"}}


def test_abrechnung_nennt_unlesbare_werte_an_zelle_und_summe(qtbot, conn):
    """Prüfung 25.12.2026: „1,200.50“ (nur außerhalb des Programms erzeugbar) zählte still als 0 km."""
    import json
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    conn.execute("UPDATE veranstaltung SET lr_tagespauschale = ?, lr_abrechnung = ?", ("fünfzig", json.dumps(
        {"1": {"km": "1,200.50"}, "3": {"km": "100", "km_satz": "<b>x"}})))
    conn.commit()
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    zelle = tab.tabelle.item
    assert [(zelle(r, 4).text(), zelle(r, 5).text()) for r in (0, 1)] == [("0,00 €", "50,00 €"), ("35,00 €", "85,00 €")]
    warnt = {(r, s) for r in (0, 1) for s in range(6) if not zelle(r, s).icon().isNull()}
    assert warnt == {(0, 1), (0, 5), (1, 2), (1, 5)}
    assert "„1,200.50“ ist keine gültige Zahl, gerechnet wird mit 0 km." in zelle(0, 1).toolTip()
    assert "&lt;b&gt;x" in zelle(1, 5).toolTip()  # Wert aus der Datei, nie als Markup
    assert tab.gesamt_label.text() == "Gesamtsumme: 135,00 € (3 Werte nicht lesbar, siehe oben)"
    assert not tab.unlesbar_hinweis.isHidden()
    assert tab.unlesbar_hinweis.text_label.text() == (
        "Tagespauschale für alle Richter (unter „Sätze ändern…“): „fünfzig“ ist keine gültige Zahl, gerechnet wird mit 50,00 €.\n"
        "Kilometer von Anna Alt: „1,200.50“ ist keine gültige Zahl, gerechnet wird mit 0 km.\n"
        "Satz je km von Carla Claus: „<b>x“ ist keine gültige Zahl, gerechnet wird mit 0,35 €.\nBitte neu eintragen.")
    zelle(0, 1).setText("1200,5")
    zelle(1, 2).setText("0,35")
    assert tab.gesamt_label.text().endswith("(1 Wert nicht lesbar, siehe oben)")
    conn.execute("UPDATE veranstaltung SET lr_tagespauschale = NULL")
    conn.commit()
    tab.aktualisieren()
    assert tab.unlesbar_hinweis.isHidden() and "lesbar" not in tab.gesamt_label.text()


def _saetze_aendern(monkeypatch, tab, **eingaben) -> str:
    """„Sätze ändern…“: Felder ausfüllen und OK. Liefert den Text des Felds km_satz_feld beim Öffnen."""
    vorher = []

    def ausfuellen(dialog):
        vorher.append(dialog.km_satz_feld.text())
        for feld, text in eingaben.items():
            getattr(dialog, feld).setText(text)
        dialog._pruefen_und_akzeptieren()
        return dialog.result()

    monkeypatch.setattr("desktop_abrechnung._ausfuehren", ausfuellen)
    tab.saetze_btn.click()
    return vorher[0]


def test_abrechnung_tab_saetze_aenderbar(qtbot, conn, monkeypatch):
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    assert tab.kopf.unterzeile_label.text() == "0,35 € je Kilometer · 50,00 € Tagespauschale"
    tab.tabelle.item(0, 1).setText("100")
    _saetze_aendern(monkeypatch, tab, km_satz_feld="0,40", pauschale_feld="60")
    assert tab.status_label.text() == "Vergütung je km gespeichert. Tagespauschale gespeichert."
    assert tab.kopf.unterzeile_label.text() == "0,40 € je Kilometer · 60,00 € Tagespauschale"
    assert get_veranstaltung(conn)["lr_km_satz"] == "0,4"
    assert get_veranstaltung(conn)["lr_tagespauschale"] == "60"
    assert tab.tabelle.item(0, 5).text() == "100,00 €"
    # je Richter überschreiben, leer = wieder Satz des Termins
    tab.tabelle.item(0, 3).setText("0")
    assert tab.tabelle.item(0, 5).text() == "40,00 €"
    tab.tabelle.item(0, 3).setText("")
    assert tab.tabelle.item(0, 5).text() == "100,00 €"
    _saetze_aendern(monkeypatch, tab, km_satz_feld="")
    assert tab.status_label.text() == "Vergütung je km: Standardwert wird verwendet."
    assert get_veranstaltung(conn)["lr_km_satz"] is None
    assert get_veranstaltung(conn)["lr_tagespauschale"] == "60"  # nicht angefasst
    assert tab.tabelle.item(0, 5).text() == "95,00 €"


def test_abrechnung_tab_ungueltige_eingabe_bleibt_ohne_wirkung(qtbot, conn, monkeypatch):
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.tabelle.item(0, 1).setText("100")
    tab.tabelle.item(0, 1).setText("viel")
    assert tab.tabelle.item(0, 1).text() == "100"
    assert "keine gültige Zahl" in tab.status_label.text()
    # Im Fenster bleibt eine ungültige Eingabe stehen, gespeichert wird nichts
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    _saetze_aendern(monkeypatch, tab, km_satz_feld="-3", pauschale_feld="60")
    assert warnungen == ["Vergütung je km: „-3“ ist keine gültige Zahl (0 bis 10)."]
    assert get_veranstaltung(conn)["lr_km_satz"] is None
    assert get_veranstaltung(conn)["lr_tagespauschale"] is None
    assert _saetze_aendern(monkeypatch, tab) == "0,35"  # beim nächsten Öffnen wieder der gültige Wert
    assert tab.status_label.text() == "Die Sätze sind unverändert."


@pytest.fixture
def abrechnung(qtbot, termin):
    """Hauptfenster mit offener Ansicht „Richter abrechnen“; „100“ Kilometer für Anna Alt sind gespeichert."""
    conn, pfad = termin
    _abrechnung_termin(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.activateWindow()
    qtbot.waitUntil(fenster.isActiveWindow)
    fenster.rahmen.oeffnen("abrechnung")
    fenster.abrechnung_tab.tabelle.item(0, 1).setText("100")
    return fenster, fenster.abrechnung_tab


def _km_tippen(qtbot, tab, text, taste=None):
    tab.tabelle.setCurrentCell(0, 1)
    tab.tabelle.editItem(tab.tabelle.item(0, 1))
    feld = _km_feld(tab)
    feld.selectAll()
    qtbot.keyClicks(feld, text)
    if taste is not None:
        qtbot.keyClick(feld, taste)
        QApplication.processEvents()


def _km_feld(tab):
    return next((f for f in [tab.tabelle.indexWidget(tab.tabelle.model().index(0, 1))] if f is not None), None)


def _verlassen(qtbot, fenster, weg) -> bool:
    """True = verlassen."""
    if weg == "schliessen":
        fenster.close()
        return not fenster.isVisible()
    if weg == "terminwechsel":
        return fenster.abrechnung_klaeren("Trotzdem den Termin wechseln")
    qtbot.mouseClick(fenster.rahmen.seitenleiste.knopf("teilnehmer"), Qt.LeftButton)
    return fenster.rahmen.aktueller_schluessel() == "teilnehmer"


@pytest.mark.parametrize("taste", [None, Qt.Key_Return, Qt.Key_Tab])
@pytest.mark.parametrize("weg", ["ansicht", "terminwechsel", "schliessen"])
@pytest.mark.parametrize("text", ["12x", "-20"])
def test_abrechnung_ungueltige_eingabe_fragt_beim_verlassen(qtbot, abrechnung, monkeypatch, text, weg, taste):
    """Marco 24.12.2026: Die Meldung stand nur in der Fußzeile, die gerade verschwindet."""
    fenster, tab = abrechnung
    _km_tippen(qtbot, tab, text, taste)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes, merke="titel_text")
    assert not _verlassen(qtbot, fenster, weg)
    frage = {"ansicht": "Trotzdem die Ansicht wechseln", "terminwechsel": "Trotzdem den Termin wechseln",
             "schliessen": "Programm trotzdem beenden"}[weg]
    assert fragen == [("Eingabe nicht übernommen",
                       f"Kilometer von Anna Alt: „{text}“ ist keine gültige Zahl. Der alte Wert bleibt.\n\n"
                       f"{frage}? Bei „Nein“ geht es zurück zur Eingabe.")]
    assert fenster.rahmen.aktueller_schluessel() == "abrechnung"
    assert _km_feld(tab).text() == text and _km_feld(tab).hasFocus()
    assert _verlassen(qtbot, fenster, weg) and len(fragen) == 2  # „Ja“
    assert '"km": "100"' in get_veranstaltung(fenster.conn)["lr_abrechnung"]
    assert fenster._darf_wechseln("abrechnung", "teilnehmer") and len(fragen) == 2


@pytest.mark.parametrize("erledigt", ["esc", "gueltig"])
def test_abrechnung_erledigte_eingabe_fragt_nicht_mehr(qtbot, abrechnung, monkeypatch, erledigt):
    fenster, tab = abrechnung
    _km_tippen(qtbot, tab, "12x")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    assert not _verlassen(qtbot, fenster, "ansicht") and len(fragen) == 1
    if erledigt == "esc":
        qtbot.keyClick(_km_feld(tab), Qt.Key_Escape)
    else:
        _km_feld(tab).selectAll()
        qtbot.keyClicks(_km_feld(tab), "120")
    assert _verlassen(qtbot, fenster, "ansicht") and len(fragen) == 1
    gespeichert = "100" if erledigt == "esc" else "120"
    assert f'"km": "{gespeichert}"' in get_veranstaltung(fenster.conn)["lr_abrechnung"]


def test_abrechnung_ungueltige_eingabe_haelt_das_sitzungsende_ohne_rueckfrage_nicht_auf(
        qtbot, abrechnung, monkeypatch):
    fenster, tab = abrechnung
    _km_tippen(qtbot, tab, "12x")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    assert fenster._beenden_vorbereiten(rueckfrage_moeglich=False) and fragen == []
    qtbot.keyClick(_km_feld(tab), Qt.Key_Escape)


def test_ohne_gebaute_abrechnung_wird_sie_nicht_fuer_die_frage_gebaut(qtbot, termin):
    fenster = HauptFenster(*termin)
    qtbot.addWidget(fenster)
    assert fenster.abrechnung_klaeren("Trotzdem") and not fenster.rahmen.ist_gebaut("abrechnung")


def test_abrechnung_zelle_oeffnet_sich_beim_ersten_klick(qtbot, conn):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLineEdit

    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1100, 600)
    tab.show()
    qtbot.waitExposed(tab)
    for spalte, offen in ((4, False), (1, True)):
        mitte = tab.tabelle.visualItemRect(tab.tabelle.item(0, spalte)).center()
        qtbot.mouseClick(tab.tabelle.viewport(), Qt.LeftButton, pos=mitte)
        assert bool(tab.tabelle.viewport().findChildren(QLineEdit)) is offen


@pytest.mark.parametrize("weg", ["fenster", "element"])
def test_abrechnung_klick_in_angeschnittene_zeile_trifft_den_richtigen_richter(qtbot, conn, weg):
    """Das Feld öffnet erst beim Loslassen. Rollte dabei etwas, träfe der zweite Klick eines Doppelklicks den
    Nachbarn. „fenster“: Eingaben gehen wie echte durch das Fenster des Betriebssystems."""
    from PySide6.QtTest import QTest

    from desktop_abrechnung import _SP_KM, AbrechnungTab
    from desktop_bausteine import RollBereich

    set_veranstaltung(conn, verein="HSV", datum="2027-03-13",
                      **{f"wertungsrichter_{i}": f"Richter {i}" for i in range(1, 6)})
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1000, 380)
    with qtbot.waitActive(tab):
        tab.show()
        tab.activateWindow()
    bereich, tabelle = tab.findChild(RollBereich), tab.tabelle
    leiste, flaeche = bereich.verticalScrollBar(), tabelle.viewport()
    qtbot.waitUntil(lambda: leiste.maximum() > 0)
    geprueft = 0
    for zeile in range(5):
        for doppelt in (False, True):
            r = tabelle.visualRect(tabelle.model().index(zeile, _SP_KM))
            leiste.setValue(flaeche.mapTo(bereich.widget(), r.topLeft()).y() + r.height() // 3)
            stand = leiste.value()
            ort = flaeche.mapTo(tab, r.center())
            if not bereich.viewport().rect().contains(flaeche.mapTo(bereich.viewport(), r.topRight())):
                geprueft += 1

            def klick(art):
                if weg == "fenster":
                    getattr(QTest, art)(tab.windowHandle(), Qt.LeftButton, Qt.NoModifier, ort)
                else:
                    ziel = tab.childAt(ort)
                    getattr(qtbot, art)(ziel, Qt.LeftButton, pos=ziel.mapFrom(tab, ort))
                QApplication.processEvents()

            klick("mouseClick")
            assert leiste.value() == stand and tabelle.currentRow() == zeile
            if doppelt:
                klick("mouseDClick")
                klick("mouseRelease")
                assert leiste.value() == stand and tabelle.currentRow() == zeile
            feld = QApplication.focusWidget()
            feld.selectAll()
            qtbot.keyClicks(feld, f"{zeile + 1}{int(doppelt)}")
            qtbot.keyClick(feld, Qt.Key_Return)
            QApplication.processEvents()  # Qt übernimmt die Eingabe erst danach
            assert tabelle.item(zeile, _SP_KM).text() == f"{zeile + 1}{int(doppelt)}"
    assert geprueft >= 4
    # Mit der Tastatur geht es wieder mit.
    tabelle.setFocus()
    for taste in [Qt.Key_Up] * 5 + [Qt.Key_Down] * 4:
        qtbot.keyClick(tabelle, taste)
        r = tabelle.visualRect(tabelle.currentIndex())
        oben = flaeche.mapTo(bereich.viewport(), r.topLeft()).y()
        assert 0 <= oben and oben + r.height() <= bereich.viewport().height()


def test_abrechnung_getippte_zahl_bleibt_nach_einem_datenbankfehler(qtbot, conn, monkeypatch):
    """Das Feld steht mit der getippten Zahl wieder offen: Eingabe versucht es noch einmal, Esc verwirft sie."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLineEdit

    import desktop_abrechnung

    _abrechnung_termin(conn)
    tab = desktop_abrechnung.AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1100, 600)
    tab.show()
    qtbot.waitExposed(tab)
    tab.tabelle.item(0, 1).setText("10")
    fehler, speichern = [], desktop_abrechnung._aktualisiere_veranstaltung_feld

    def gesperrt(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(desktop_abrechnung, "_db_fehler_anzeigen", lambda _p, exc: fehler.append(str(exc)))
    monkeypatch.setattr(desktop_abrechnung, "_aktualisiere_veranstaltung_feld", gesperrt)

    def feld():
        offen = [f for f in tab.tabelle.viewport().findChildren(QLineEdit) if f.isVisible()]
        return offen[0] if len(offen) == 1 else None

    tab._zelle_angeklickt(0, 1)
    feld().setText("120")
    qtbot.keyClick(feld(), Qt.Key_Return)
    qtbot.waitUntil(lambda: len(fehler) == 1 and feld() is not None and feld().text() == "120")
    assert tab.tabelle.item(0, 1).text() == "10"

    qtbot.keyClick(feld(), Qt.Key_Return)  # noch immer gesperrt
    qtbot.waitUntil(lambda: len(fehler) == 2 and feld() is not None and feld().text() == "120")
    qtbot.keyClick(feld(), Qt.Key_Escape)
    qtbot.waitUntil(lambda: feld() is None)
    assert tab.tabelle.item(0, 1).text() == "10" and len(fehler) == 2

    tab._zelle_angeklickt(0, 1)
    feld().setText("130")
    qtbot.keyClick(feld(), Qt.Key_Return)
    qtbot.waitUntil(lambda: len(fehler) == 3 and feld() is not None and feld().text() == "130")
    monkeypatch.setattr(desktop_abrechnung, "_aktualisiere_veranstaltung_feld", speichern)
    qtbot.keyClick(feld(), Qt.Key_Return)
    qtbot.waitUntil(lambda: feld() is None)
    assert '"130"' in get_veranstaltung(conn)["lr_abrechnung"] and len(fehler) == 3


def test_abrechnung_passt_bei_sehr_grosser_schrift_und_hohen_betraegen(qtbot, conn, darstellung_speicher):
    """Neben der Seitenleiste bleiben bei 1280 Pixeln rund 970, hier mit 20 Pixeln Reserve: Nichts rollt quer.
    (Mit echter Windows-Anzeige bei 125 % sind die Spalten zusammen knapp 20 Pixel breiter als offscreen.)"""
    import desktop_darstellung
    from desktop_abrechnung import AbrechnungTab
    from lr_abrechnung import richter_eingaben_als_text

    darstellung_speicher["schrift"] = "sehr_gross"
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    set_veranstaltung(conn, verein="HSV", datum="2027-03-13",
                      wertungsrichter_1="Maria-Magdalena Freifrau von Hohenstein-Tannenberg",
                      lr_abrechnung=richter_eingaben_als_text(
                          {1: {"km": "99999,9", "km_satz": "10", "pauschale": "10000"}}))
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.resize(950, 672)
    tab.show()
    qtbot.wait(50)
    assert tab.tabelle.horizontalScrollBar().maximum() == 0


def test_abrechnung_ziffer_auf_einer_betragszelle_aendert_nichts(qtbot, conn):
    """Qts Tippsuche bleibt in ihrer Spalte, und in keiner Spalte stehen feste neben beschreibbaren Zellen: Sie
    kann hier kein Eingabefeld eines anderen Richters treffen (anders als in der Ergebnistabelle)."""
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.tabelle.item(1, 1).setText("45")
    vorher = get_veranstaltung(conn)["lr_abrechnung"]
    tab.show()
    for spalte in (0, 4, 5, 6):
        for ziffern in ("45", "50", "61"):
            tab.tabelle.setCurrentCell(0, spalte)
            for ziffer in ziffern:
                qtbot.keyClicks(tab.tabelle, ziffer)
                assert tab.tabelle.currentColumn() == spalte
                assert tab.tabelle.indexWidget(tab.tabelle.currentIndex()) is None or spalte == 6  # Knopf „Quittung…“
    assert get_veranstaltung(conn)["lr_abrechnung"] == vorher


def test_abrechnung_tab_ohne_richter_und_aktualisieren(qtbot, conn):
    from desktop_abrechnung import AbrechnungTab

    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    assert not tab.tabelle.isVisible() and tab.leer_label.isVisible()
    assert not tab.uebersicht_btn.isEnabled()
    # Richter werden im Reiter Verwaltung nachgetragen: aktualisieren() übernimmt sie
    _abrechnung_termin(conn)
    tab.aktualisieren()
    assert tab.tabelle.isVisible() and tab.tabelle.rowCount() == 2
    assert tab.uebersicht_btn.isEnabled()


def test_abrechnung_tab_saetze_sind_je_zeile_vorbelegt(qtbot, conn, monkeypatch):
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    assert [tab.tabelle.item(r, 2).text() for r in range(2)] == ["0,35", "0,35"]
    assert [tab.tabelle.item(r, 3).text() for r in range(2)] == ["50,00", "50,00"]
    # Termin-Satz ändern: Zeilen ohne eigenen Wert folgen
    _saetze_aendern(monkeypatch, tab, km_satz_feld="0,4")
    assert tab.tabelle.item(0, 2).text() == "0,40"
    # eigener Wert nur bei Abweichung gespeichert; derselbe Wert wie der Termin-Satz folgt ihm
    tab.tabelle.item(0, 2).setText("0,5")
    tab.tabelle.item(1, 2).setText("0,4")
    import json
    gespeichert = json.loads(get_veranstaltung(conn)["lr_abrechnung"])
    assert {n: {k: v for k, v in e.items() if v} for n, e in gespeichert.items()} == {"1": {"km_satz": "0,5"}}
    tab.tabelle.item(0, 3).setText("")  # leeren = zurück auf den Wert des Termins
    assert tab.tabelle.item(0, 3).text() == "50,00"


def test_abrechnung_saetze_mit_zwei_stellen_und_nie_gerundet(qtbot, conn, monkeypatch):
    """UX-Test 12/2026 (H8): „0,3“ stand neben „50,00 €“; 0,355 wurde still zu 0,36."""
    from desktop_abrechnung import AbrechnungTab, SaetzeDialog

    _abrechnung_termin(conn)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    _saetze_aendern(monkeypatch, tab, km_satz_feld="0,3", pauschale_feld="45,5")
    assert tab.kopf.unterzeile_label.text() == "0,30 € je Kilometer · 45,50 € Tagespauschale"
    assert (tab.tabelle.item(0, 2).text(), tab.tabelle.item(0, 3).text()) == ("0,30", "45,50")
    assert tab.tabelle.item(0, 2).toolTip().startswith("Satz des Termins: 0,30 €")
    dialog = SaetzeDialog(None, get_veranstaltung(conn))
    qtbot.addWidget(dialog)
    assert (dialog.km_satz_feld.text(), dialog.pauschale_feld.text()) == ("0,30", "45,50")
    # Genauere Sätze bleiben, für den Termin und je Richter
    _saetze_aendern(monkeypatch, tab, km_satz_feld="0,355")
    assert get_veranstaltung(conn)["lr_km_satz"] == "0,355"
    assert tab.kopf.unterzeile_label.text().startswith("0,355 € je Kilometer")
    tab.tabelle.item(0, 1).setText("100")
    assert (tab.tabelle.item(0, 2).text(), tab.tabelle.item(0, 4).text()) == ("0,355", "35,50 €")
    tab.tabelle.item(1, 2).setText("0,1234")
    assert tab.tabelle.item(1, 2).text() == "0,1234"
    tab.tabelle.item(1, 2).setText("0,355")  # wie der Termin: folgt ihm wieder
    assert "km_satz\": \"0" not in get_veranstaltung(conn)["lr_abrechnung"]


def test_abrechnung_tab_quittung_je_richter_getrennt(qtbot, conn, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    ziele = []
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName",
                        lambda _p, _t, vorschlag, _f: ziele.append(os.path.basename(vorschlag)) or (str(tmp_path / f"q{len(ziele)}.pdf"), ""))
    ueberall_ersetzen(monkeypatch, "_datei_gespeichert_melden", lambda *a, **k: None)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    assert not hasattr(tab, "quittungen_btn")  # keine gesamte Quittungsliste
    for reihe in range(2):
        knopf = tab.tabelle.cellWidget(reihe, 6)
        assert isinstance(knopf, QPushButton) and knopf.text() == "Quittung…"
        assert knopf.accessibleName() == f"Quittung für {tab.tabelle.item(reihe, 0).text()}"
        assert tab.tabelle.rowHeight(reihe) >= knopf.sizeHint().height()  # Beschriftung nicht abgeschnitten
        assert tab.tabelle.columnWidth(6) >= knopf.sizeHint().width() + 16
        knopf.click()
    assert ziele == ["Quittung_Anna Alt_2026-11-14.pdf", "Quittung_Carla Claus_2026-11-14.pdf"]
    try:
        from pypdf import PdfReader
    except ImportError:
        return
    for datei, name in (("q1.pdf", "Anna Alt"), ("q2.pdf", "Carla Claus")):
        leser = PdfReader(str(tmp_path / datei))
        assert len(leser.pages) == 1
        assert name in leser.pages[0].extract_text()


def test_abrechnung_tab_uebersicht_und_ablageort_oeffnen(qtbot, conn, tmp_path, monkeypatch):
    from desktop_abrechnung import AbrechnungTab
    from desktop_gemeinsam import _Ablageort

    _abrechnung_termin(conn)
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "a.pdf"), ""))
    ueberall_ersetzen(monkeypatch, "_datei_gespeichert_melden", lambda *a, **k: None)
    geoeffnet = []
    monkeypatch.setattr("desktop_gemeinsam._url_oeffnen", lambda _p, url, _a: geoeffnet.append(url.toLocalFile()) or True)
    tab = AbrechnungTab(conn, _Ablageort(str(tmp_path)))
    qtbot.addWidget(tab)
    tab.uebersicht_btn.click()
    assert (tmp_path / "a.pdf").stat().st_size > 0
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "a.csv"), ""))
    tab.csv_btn.click()
    inhalt = (tmp_path / "a.csv").read_text(encoding="utf-8-sig")
    assert "Anna Alt" in inhalt and "Carla Claus" in inhalt and inhalt.count("Ausgabe") == 2
    # Reihenfolge der Knöpfe: Sätze, CSV, ganz rechts die Übersicht; der Ablageort steht unter „Mehr“
    knoepfe = [tab.saetze_btn, tab.csv_btn, tab.uebersicht_btn]
    assert [k.text() for k in knoepfe] == ["Sätze ändern…", "Als CSV speichern…", "Übersicht als PDF…"]
    tab.resize(1100, 600)
    tab.show()
    qtbot.waitExposed(tab)
    assert knoepfe[0].geometry().x() < knoepfe[1].geometry().x() < knoepfe[2].geometry().x()
    tab.kopf.mehr.aktion("Ablageort öffnen").trigger()
    assert [os.path.normpath(p) for p in geoeffnet] == [os.path.normpath(str(tmp_path))]
    # fehlender Ordner: Meldung statt Öffnen
    warnungen = []
    monkeypatch.setattr("desktop_gemeinsam.QMessageBox.warning", lambda *a, **k: warnungen.append(a[1]))
    tab2 = AbrechnungTab(conn, _Ablageort(str(tmp_path / "gibt-es-nicht")))
    qtbot.addWidget(tab2)
    tab2.ablageort_btn.click()
    assert warnungen == ["Ordner nicht gefunden"] and len(geoeffnet) == 1


# --- Checkliste im Reiter Verwaltung (Marco 09.11.2026) ----------------------------------------


def test_verwaltung_checkliste_haken_werden_je_termin_gespeichert(qtbot, conn, monkeypatch):
    import checkliste

    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", zeitplan_start="08:00")
    tab = ChecklisteAnsicht(conn)
    qtbot.addWidget(tab)
    assert tab.checkliste_stand.text() == f"0 von {len(checkliste.ALLE_KENNUNGEN)} erledigt"
    assert set(tab.checkliste_felder) == set(checkliste.ALLE_KENNUNGEN)
    tab.checkliste_felder["zeitplan"].setChecked(True)
    tab.checkliste_felder["anmeldeformular"].setChecked(True)
    v = get_veranstaltung(conn)
    assert checkliste.erledigte(v) == {"zeitplan", "anmeldeformular"}
    assert v["zeitplan_start"] == "08:00"  # andere Veranstaltungsfelder bleiben erhalten
    assert tab.checkliste_stand.text().startswith("2 von")
    # neu aufgebaut (anderer Reiter, Terminwechsel): Haken kommen aus der Datenbank
    neu = ChecklisteAnsicht(conn)
    qtbot.addWidget(neu)
    assert neu.checkliste_felder["zeitplan"].isChecked() and not neu.checkliste_felder["listen"].isChecked()
    # Veranstaltungsdaten bearbeiten ändert die Haken nicht
    from desktop_gemeinsam import _aktualisiere_veranstaltung_feld
    _aktualisiere_veranstaltung_feld(conn, ort="Musterstadt")
    assert checkliste.erledigte(get_veranstaltung(conn)) == {"zeitplan", "anmeldeformular"}


def test_verwaltung_checkliste_zuruecksetzen_fragt_nach(qtbot, conn, monkeypatch):
    from PySide6.QtWidgets import QPushButton

    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    tab = ChecklisteAnsicht(conn)
    qtbot.addWidget(tab)
    tab.checkliste_felder["zeitplan"].setChecked(True)
    knopf = next(b for b in tab.findChildren(QPushButton) if b.text() == "Alle Haken entfernen")
    antworten = iter([False, True])
    monkeypatch.setattr("desktop_checkliste._ja_nein", lambda *a, **k: next(antworten))
    knopf.click()  # Nein: bleibt
    assert tab.checkliste_felder["zeitplan"].isChecked()
    knopf.click()  # Ja: weg, auch in der Datenbank
    assert not tab.checkliste_felder["zeitplan"].isChecked()
    assert get_veranstaltung(conn)["checkliste"] is None


def test_verwaltung_checkliste_kategorien_offen_bis_alles_erledigt(qtbot, conn):
    """Entwurf der neuen Oberfläche: offen, solange etwas fehlt; von Hand Geklapptes bleibt so."""
    import checkliste

    tab = _checkliste_tab(qtbot, conn)
    schluessel = [k[0] for k in checkliste.CHECKLISTE]
    assert list(tab.checkliste_koepfe) == schluessel
    assert not any(tab.checkliste_inhalte[k].isHidden() for k in schluessel)
    assert tab.checkliste_koepfe["vorher"].text() == " Wochen vorher – 0 von 2"
    tab.checkliste_koepfe["meldungen"].click()
    assert tab.checkliste_inhalte["meldungen"].isHidden()
    tab.checkliste_felder["anmeldeformular"].setChecked(True)
    tab.checkliste_felder["veranstaltung"].setChecked(True)
    assert tab.checkliste_koepfe["vorher"].text() == " Wochen vorher – 2 von 2"
    assert not tab.checkliste_inhalte["vorher"].isHidden()  # klappt nicht unter der Maus zu
    tab.aktualisieren()  # beim nächsten Anzeigen
    assert tab.checkliste_inhalte["vorher"].isHidden()
    assert tab.checkliste_inhalte["meldungen"].isHidden()
    tab.checkliste_koepfe["vorher"].click()
    tab.aktualisieren()
    assert not tab.checkliste_inhalte["vorher"].isHidden()


def test_verwaltung_checkliste_eigene_kategorie_und_punkte(qtbot, conn, monkeypatch):
    import checkliste

    tab = _checkliste_tab(qtbot, conn)
    antworten = iter([("Verein", True), ("Pokale besorgen", True), ("Urkunden drucken", True), ("Tee kochen", True)])
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: next(antworten))
    tab._checkliste_kategorie_hinzufuegen()
    assert list(tab.checkliste_koepfe)[-1] == "e1"
    assert tab.checkliste_koepfe["e1"].text() == " Verein – 0 von 0"
    tab._checkliste_punkt_hinzufuegen("e1")
    tab._checkliste_punkt_hinzufuegen("e1")
    tab._checkliste_punkt_hinzufuegen("tag")  # auch in einer festen Kategorie
    assert not tab.checkliste_inhalte["e1"].isHidden()  # beim Hinzufügen aufgeklappt
    assert tab.checkliste_koepfe["e1"].text() == " Verein – 0 von 2"
    assert tab.checkliste_koepfe["tag"].text() == " Am Prüfungstag – 0 von 3"
    assert tab.checkliste_stand.text() == "0 von 21 erledigt"
    tab.checkliste_felder["e3"].setChecked(True)  # Urkunden drucken
    neu = ChecklisteAnsicht(conn)  # neu geöffnet: alles aus der Datenbank
    qtbot.addWidget(neu)
    assert neu.checkliste_felder["e3"].isChecked() and not neu.checkliste_felder["e2"].isChecked()
    assert checkliste.erledigte(get_veranstaltung(conn)) == {"e3"}
    assert not neu.checkliste_inhalte["e1"].isHidden()  # noch etwas offen


def test_verwaltung_checkliste_und_kuerzel_ein_und_zeichen_bleibt_sichtbar(qtbot, conn, monkeypatch):
    """Durchsicht 28.11.2026: Ein „&“ im eigenen Text wurde in Qt zum Tastenkürzel (der Text erschien ohne
    „&“, dazu Alt+Buchstabe auf dem Haken)."""
    from PySide6.QtGui import QKeySequence

    tab = _checkliste_tab(qtbot, conn)
    antworten = iter([("Strom & Wasser", True), ("Zelt & Tische", True)])
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: next(antworten))
    tab._checkliste_kategorie_hinzufuegen()
    tab._checkliste_punkt_hinzufuegen("e1")
    kopf, haken = tab.checkliste_koepfe["e1"], tab.checkliste_felder["e2"]
    assert kopf.text() == " Strom && Wasser – 0 von 1"
    assert tab.checkliste_zeilen["e2"].text_label.text() == haken.accessibleName() == "Zelt & Tische"
    assert QKeySequence.mnemonic(kopf.text()).isEmpty() and haken.shortcut().isEmpty()


def test_verwaltung_checkliste_eigenes_loeschen(qtbot, conn, monkeypatch):
    import checkliste

    tab = _checkliste_tab(qtbot, conn)
    antworten = iter([("Verein", True), ("Pokale", True), ("Urkunden", True)])
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: next(antworten))
    tab._checkliste_kategorie_hinzufuegen()
    tab._checkliste_punkt_hinzufuegen("e1")
    tab._checkliste_punkt_hinzufuegen("e1")
    tab.checkliste_felder["e2"].setChecked(True)
    tab.checkliste_felder["zeitplan"].setChecked(True)
    fragen = iter([False, True, True])
    monkeypatch.setattr("desktop_checkliste._ja_nein", lambda *a, **k: next(fragen))
    tab._checkliste_punkt_loeschen("e2")  # Nein
    assert "e2" in tab.checkliste_felder
    tab._checkliste_punkt_loeschen("e2")  # Ja: Punkt und sein Haken sind weg, feste Haken bleiben
    assert "e2" not in tab.checkliste_felder and "e3" in tab.checkliste_felder
    assert checkliste.erledigte(get_veranstaltung(conn)) == {"zeitplan"}
    tab._checkliste_kategorie_loeschen("e1")  # samt Punkten
    assert "e1" not in tab.checkliste_koepfe and "e3" not in tab.checkliste_felder
    assert get_veranstaltung(conn)["checkliste_eigene"] is None


@pytest.mark.parametrize("art, hoechstens, satz", [
    ("kategorie", 60, "Der Name darf höchstens 60 Zeichen lang sein."),
    ("punkt", 120, "Der Text darf höchstens 120 Zeichen lang sein.")])
def test_verwaltung_checkliste_sagt_wenn_die_hoechstlaenge_erreicht_ist(qtbot, conn, monkeypatch, art, hoechstens, satz):
    """Längere Texte wurden beim Speichern ohne ein Wort abgeschnitten."""
    from PySide6.QtWidgets import QApplication, QDialog, QLabel, QLineEdit

    tab = _checkliste_tab(qtbot, conn)
    gesehen = []

    def bedienen(dialog):
        dialog.show()
        feld = dialog.findChild(QLineEdit)

        def hinweise():
            return [label.text() for label in dialog.findChildren(QLabel) if label.isVisible()][1:]

        qtbot.keyClicks(feld, "a" * (hoechstens - 1))
        gesehen.append((hinweise(), dialog.size()))
        qtbot.keyClicks(feld, "bc")
        gesehen.append((hinweise(), dialog.size()))
        feld.clear()
        gesehen.append((hinweise(), dialog.size()))
        QApplication.clipboard().setText("d" * (hoechstens + 20))
        feld.paste()
        gesehen.append((hinweise(), dialog.size()))
        assert feld.accessibleDescription() == satz
        return QDialog.Accepted

    monkeypatch.setattr(QDialog, "exec", bedienen)
    if art == "kategorie":
        tab._checkliste_kategorie_hinzufuegen()
    else:
        tab._checkliste_punkt_hinzufuegen("tag")
    assert [texte for texte, _groesse in gesehen] == [[], [satz], [], [satz]]
    assert len({groesse.toTuple() for _texte, groesse in gesehen}) == 1  # nichts springt
    assert f'"{"d" * hoechstens}"' in get_veranstaltung(conn)["checkliste_eigene"]


def test_verwaltung_checkliste_leere_eingabe_und_grenzen(qtbot, conn, monkeypatch):
    tab = _checkliste_tab(qtbot, conn)
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: ("   ", True))
    tab._checkliste_kategorie_hinzufuegen()
    assert get_veranstaltung(conn)["checkliste_eigene"] is None
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: ("Neu", False))
    tab._checkliste_kategorie_hinzufuegen()  # abgebrochen
    assert get_veranstaltung(conn)["checkliste_eigene"] is None


@pytest.mark.parametrize("tage, oben, frueher", [
    (30, None, None), (8, "tage8", "Weiter oben sind noch 4 Punkte offen"),
    (0, "tag", "Weiter oben sind noch 11 Punkte offen"), (-1, "danach", "Weiter oben sind noch 13 Punkte offen")])
def test_checkliste_beginnt_bei_der_kategorie_zum_datum(qtbot, termin, monkeypatch, tage, oben, frueher):
    """UX-Test 12/2026: Am Prüfungstag begann die Liste bei „Wochen vorher“. Nur beim ersten Öffnen wird gerollt."""
    import datetime

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    monkeypatch.setattr("desktop_checkliste._heute", lambda: datetime.date(2026, 11, 14) - datetime.timedelta(tage))
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1000, 480)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("checkliste")
    tab = fenster.checkliste_ansicht
    qtbot.waitUntil(lambda: not tab._einstieg_offen)
    balken = tab._checkliste_bildlauf.verticalScrollBar()
    assert len(tab.checkliste_koepfe) == 7 and all(k.isChecked() for k in tab.checkliste_koepfe.values())

    def lage(schluessel):
        karte = tab.checkliste_koepfe[schluessel].parentWidget()
        return karte.mapTo(tab._checkliste_bildlauf.viewport(), karte.rect().topLeft()).y()

    if oben is None:
        assert balken.value() == 0 and tab.frueher_btn.isHidden()
        return
    assert balken.value() > 0
    assert lage(oben) == 0 or (balken.value() == balken.maximum()
                               and 0 < lage(oben) < tab._checkliste_bildlauf.viewport().height())
    assert not tab.frueher_btn.isHidden() and tab.frueher_btn.text() == frueher
    # zurück aus einer anderen Ansicht: Rollstand bleibt
    balken.setValue(30)
    fenster.rahmen.oeffnen("ueberblick")
    fenster.rahmen.oeffnen("checkliste")
    qtbot.wait(30)
    assert balken.value() == 30
    # der Hinweis führt zum ersten offenen Punkt weiter oben und zählt mit
    balken.setValue(balken.maximum())
    tab.checkliste_felder["veranstaltung"].setChecked(True)
    tab.checkliste_felder["anmeldeformular"].setChecked(True)
    tab.checkliste_koepfe["meldungen"].setChecked(False)
    tab.frueher_btn.click()
    qtbot.wait(30)
    assert lage("meldungen") == 0 and tab.checkliste_koepfe["meldungen"].isChecked()
    for kennung in ("teilnehmer", "zahlungen", "zeitplan", "richter_kontakt", "zeitplan_aenderung", "startnummern",
                    "gegenstaende", "bewertungsboegen", "listen", "ergebnisse"):
        tab.checkliste_felder[kennung].setChecked(True)
    if tage >= 0:
        assert tab.frueher_btn.isHidden()
    else:
        assert tab.frueher_btn.text() == "Weiter oben ist noch 1 Punkt offen"


def test_checkliste_beginn_mit_ausgeblendeter_kategorie_und_ohne_datum():
    import checkliste

    kategorien = [k for k in checkliste.struktur({}) if k.schluessel != "tag"]
    eigene = checkliste.Kategorie("e1", "Vereinsheim", True, (checkliste.Punkt("e2", "Grill", True),))
    assert checkliste.einstieg([*kategorien, eigene], set(), 0)[0] == "danach"
    assert checkliste.einstieg([eigene], set(), 0) == (None, [])
    assert checkliste.einstieg(kategorien, set(), None) == (None, [])


def test_verweis_checkliste_oeffnet_dieselbe_kategorie_wie_der_ueberblick(qtbot, termin, monkeypatch):
    import datetime

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    monkeypatch.setattr("desktop_checkliste._heute", lambda: datetime.date(2026, 11, 14))
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1000, 480)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.ueberblick_ansicht.checkliste_btn.click()
    tab = fenster.checkliste_ansicht
    qtbot.wait(50)
    assert tab.checkliste_koepfe["tag"].hasFocus() or not tab.isActiveWindow()
    assert tab._checkliste_bildlauf.verticalScrollBar().value() > 0


def test_verweis_checkliste_springt_zur_checkliste(qtbot, termin, monkeypatch):
    """Früher der Knopf „Checkliste“ im Kopfbalken, seit 23.12.2026 der Verweis im Überblick."""
    import datetime

    monkeypatch.setattr("desktop_checkliste._heute", lambda: datetime.date(2026, 10, 1))
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    knopf = fenster.ueberblick_ansicht.checkliste_btn
    assert knopf.text() == "Alle zeigen"
    assert fenster.rahmen.aktueller_schluessel() == "ueberblick"
    fenster.checkliste_ansicht.checkliste_koepfe["vorher"].click()  # von Hand zugeklappt
    knopf.click()
    assert fenster.rahmen.aktuelle_ansicht() is fenster.checkliste_ansicht
    tab = fenster.checkliste_ansicht
    assert not tab.checkliste_inhalte["vorher"].isHidden()  # erste Kategorie mit offenen Punkten
    # alle Punkte der ersten Kategorie erledigt: der Sprung landet bei der nächsten
    tab.checkliste_felder["veranstaltung"].setChecked(True)
    tab.checkliste_felder["anmeldeformular"].setChecked(True)
    tab.checkliste_koepfe["vorher"].click()  # zuklappen
    tab.checkliste_koepfe["meldungen"].click()
    fenster.rahmen.oeffnen("ueberblick")
    knopf.click()
    assert tab.checkliste_inhalte["vorher"].isHidden()
    assert not tab.checkliste_inhalte["meldungen"].isHidden()


def test_checkliste_behaelt_nach_dem_neuaufbau_ihren_ausschnitt(qtbot, termin, monkeypatch):
    """Ordnet Qt die neuen Karten an, bevor sie sichtbar sind, ist der Inhalt leer und der Ausschnitt springt nach
    oben."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1280, 720)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("checkliste")
    tab = fenster.checkliste_ansicht
    for kopf in tab.checkliste_koepfe.values():
        kopf.setChecked(True)
    balken = tab._checkliste_bildlauf.verticalScrollBar()
    qtbot.waitUntil(lambda: balken.maximum() > 300)
    balken.setValue(250)
    tab._checkliste_kategorien = []  # als hätte sich die Liste geändert
    tab.aktualisieren()
    qtbot.wait(50)
    assert balken.value() == 250


def test_verwaltung_checkliste_vorgegebenes_ausblenden_und_wieder_einblenden(qtbot, conn, monkeypatch):
    import checkliste

    tab = _checkliste_tab(qtbot, conn)
    assert not tab.checkliste_einblenden_btn.isEnabled()
    tab.checkliste_felder["zeitplan"].setChecked(True)
    fragen = iter([False, True, True])
    monkeypatch.setattr("desktop_checkliste._ja_nein", lambda *a, **k: next(fragen))
    tab._checkliste_ausblenden("zeitplan", "Punkt")  # Nein: bleibt
    assert "zeitplan" in tab.checkliste_felder
    tab._checkliste_ausblenden("zeitplan", "Punkt")  # Ja: weg samt Haken
    assert "zeitplan" not in tab.checkliste_felder
    assert tab.checkliste_koepfe["tage8"].text() == " 8 Tage vorher – 0 von 2"
    assert tab.checkliste_stand.text() == "0 von 17 erledigt"
    assert tab.checkliste_einblenden_btn.isEnabled()
    assert tab.checkliste_einblenden_btn.text() == "Ausgeblendetes zeigen (1)"
    tab._checkliste_ausblenden("tag", "Kategorie")  # ganze Kategorie
    assert "tag" not in tab.checkliste_koepfe and "ergebnisse" not in tab.checkliste_felder
    assert checkliste.eigene_lesen(get_veranstaltung(conn))["ausgeblendet"] == ["zeitplan", "tag"]
    # neu geöffnet: bleibt ausgeblendet, der Haken ist verschwunden
    neu = ChecklisteAnsicht(conn)
    qtbot.addWidget(neu)
    assert "tag" not in neu.checkliste_koepfe and "zeitplan" not in neu.checkliste_felder
    neu._checkliste_alle_einblenden()
    assert "tag" in neu.checkliste_koepfe and "zeitplan" in neu.checkliste_felder
    assert not neu.checkliste_felder["zeitplan"].isChecked()
    assert not neu.checkliste_einblenden_btn.isEnabled()
    assert get_veranstaltung(conn)["checkliste_eigene"] is None


def test_verwaltung_checkliste_knoepfe_je_art(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    tab = _checkliste_tab(qtbot, conn)
    tab.anpassen_btn.click()
    texte = [b.text() for b in tab.findChildren(QPushButton)]
    assert texte.count("Kategorie ausblenden") == 7  # eine je fester Kategorie
    assert "Kategorie löschen" not in texte


def test_checkliste_anpassen_zeigt_die_knoepfe_erst_auf_wunsch(qtbot, conn):
    from PySide6.QtWidgets import QPushButton

    tab = _checkliste_tab(qtbot, conn)
    tab.show()

    def sichtbar(text):
        return any(b.isVisible() for b in tab.findChildren(QPushButton) if b.text() == text)

    zum_anpassen = ("Ausblenden", "Punkt hinzufügen…", "Kategorie ausblenden", "Kategorie hinzufügen…", "Fertig")
    assert not any(sichtbar(t) for t in zum_anpassen) and sichtbar("Liste anpassen")
    tab.anpassen_btn.click()
    assert all(sichtbar(t) for t in zum_anpassen) and not sichtbar("Liste anpassen")
    tab._checkliste_eigene_aendern(lambda e: __import__("checkliste").punkt_hinzufuegen(e, "tag", "Tee"))
    qtbot.waitUntil(lambda: sichtbar("Löschen"))  # nach dem Neuaufbau weiter im Anpassen
    tab.fertig_btn.click()
    assert not any(sichtbar(t) for t in (*zum_anpassen, "Löschen"))


def test_checkliste_fokus_bleibt_nach_dem_ausblenden(qtbot, conn, monkeypatch):
    ueberall_ersetzen(monkeypatch, "_ja_nein", lambda *a, **k: True)
    tab = _checkliste_tab(qtbot, conn)
    tab.show()
    qtbot.waitExposed(tab)
    tab.activateWindow()
    tab.anpassen_btn.click()
    knopf = next(b for b in tab.checkliste_zeilen["zeitplan"].findChildren(QPushButton))
    knopf.setFocus()
    qtbot.waitUntil(knopf.hasFocus)
    qtbot.keyClick(knopf, Qt.Key_Space)
    assert "zeitplan" not in tab.checkliste_zeilen
    qtbot.waitUntil(lambda: any(kopf.hasFocus() for kopf in tab.checkliste_koepfe.values()))


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_checkliste_ausblenden_mit_der_maus_laesst_den_ausschnitt_stehen(qtbot, termin, monkeypatch,
                                                                       darstellung_speicher, stufe):
    """Der Neuaufbau entfernt den gedrückten Knopf; Qt gab den Fokus weiter und rollte ans Seitenende."""
    from PySide6.QtTest import QTest

    import desktop_darstellung

    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    ueberall_ersetzen(monkeypatch, "_ja_nein", lambda *a, **k: True)
    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1200, 800)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    fenster.rahmen.oeffnen("checkliste")
    tab = fenster.checkliste_ansicht
    tab.anpassen_btn.click()
    qtbot.wait(20)
    bereich = tab._checkliste_bildlauf
    leiste = bereich.verticalScrollBar()
    for kennung in ("zeitplan", "startnummern"):
        zeile = tab.checkliste_zeilen[kennung]
        knopf = next(k for k in zeile.findChildren(QPushButton) if k.text() == "Ausblenden")
        leiste.setValue(knopf.mapTo(bereich.widget(), knopf.rect().center()).y() - bereich.viewport().height() // 2)
        stand = leiste.value()
        assert 0 < stand < leiste.maximum() - 100
        QTest.mouseClick(fenster.windowHandle(), Qt.LeftButton, Qt.NoModifier,
                         knopf.mapTo(fenster, knopf.rect().center()))
        assert kennung not in tab.checkliste_zeilen
        qtbot.waitUntil(lambda: any(kopf.hasFocus() for kopf in tab.checkliste_koepfe.values()))
        qtbot.wait(20)
        assert leiste.value() == stand


def test_checkliste_tab_folge_wie_auf_dem_bildschirm(qtbot, conn):
    import checkliste

    tab = _checkliste_tab(qtbot, conn)
    tab.resize(1000, 2400)
    tab.show()

    def pruefen():
        qtbot.wait(20)
        # Windows begrenzt die Fensterhöhe auf den Bildschirm, dann ist die Liste zum Datum gerollt: Lagen von oben messen.
        tab._checkliste_bildlauf.verticalScrollBar().setValue(0)
        folge = _tab_folge(tab)
        assert folge == _lesefolge(tab, folge), [w.accessibleName() or w.text() for w in folge]

    pruefen()
    tab.anpassen_btn.click()
    for kopf in tab.checkliste_koepfe.values():
        kopf.setChecked(True)
    pruefen()
    zeile = tab.checkliste_zeilen["zeitplan"]
    folge = _tab_folge(tab)
    assert folge[folge.index(zeile.haken) + 1].accessibleName() == "Ausblenden – Zeitplan erstellt"
    tab._checkliste_eigene_aendern(lambda e: checkliste.punkt_hinzufuegen(e, "tag", "Tee"))
    pruefen()


def test_checkliste_kategorie_zeigt_den_tastaturrahmen(qtbot, conn):
    tab = _checkliste_tab(qtbot, conn)
    tab.show()
    qtbot.waitExposed(tab)
    tab.activateWindow()
    kopf = next(iter(tab.checkliste_koepfe.values()))
    tab.anpassen_btn.setFocus()
    qtbot.waitUntil(tab.anpassen_btn.hasFocus)
    ohne = kopf.grab().toImage()
    kopf.setFocus(Qt.TabFocusReason)
    qtbot.waitUntil(kopf.hasFocus)
    assert kopf.grab().toImage() != ohne


def test_checkliste_weist_auf_erstelltes_hin_und_hakt_nichts_ab(qtbot, conn, monkeypatch):
    import datetime

    import checkliste
    import db

    ueberall_ersetzen(monkeypatch, "_heute", lambda: datetime.date(2026, 11, 14))
    tab = _checkliste_tab(qtbot, conn)
    zeile = tab.checkliste_zeilen["statistik"]
    assert zeile.schild.isHidden()
    db.speichere_ausdrucke(conn, checkliste.ausdrucke_als_text(
        {"statistik": datetime.date(2026, 11, 14), "sicherung": datetime.date(2026, 11, 2)}))
    tab.aktualisieren()
    assert zeile.schild.text() == "heute erstellt, bitte abhaken" and not zeile.schild.isHidden()
    assert "heute erstellt" in zeile.haken.accessibleDescription()
    assert tab.checkliste_zeilen["sicherung"].schild.text() == "am 02.11.2026 erstellt, bitte abhaken"
    assert not any(f.isChecked() for f in tab.checkliste_felder.values())
    assert get_veranstaltung(conn)["checkliste"] is None
    zeile.haken.setChecked(True)
    assert zeile.schild.isHidden()
    tab.aktualisieren()
    assert zeile.haken.isChecked() and zeile.schild.isHidden()


#: Punkt der Checkliste -> (Ansicht im Hauptfenster, Methode, die den Export auslöst)
_EXPORTE = {
    "anmeldeformular": ("export_tab", "_anmeldeformular_exportieren"),
    "richter_kontakt": ("export_tab", "_zeitplan_exportieren"),
    "bewertungsboegen": ("export_tab", "_bewertungsboegen_exportieren"),
    "ergebnisliste": ("export_tab", "_ergebnisliste_exportieren"),
    "etiketten": ("export_tab", "_etiketten_exportieren"),
    "statistik": ("export_tab", "_statistik_exportieren"),
    "abrechnung": ("export_tab", "_abrechnung_exportieren"),
}
#: Dieselben Ausdrucke aus anderen Ansichten
_EXPORTE_ANDERSWO = {
    "anmeldeformular": ("formular_import_tab", "_leeres_formular_speichern"),
    "richter_kontakt": ("zeitplan_tab", "_pdf_exportieren"),
    "ergebnisliste": ("auswertung_tab", "_rangliste_drucken"),
}


@pytest.fixture
def export_fenster(qtbot, termin, monkeypatch, tmp_path, gespeichert_meldungen):
    """Hauptfenster, in dem jeder Export ohne Rückfrage als leere Datei gespeichert wird."""
    import datetime

    import pdf_export
    from PySide6.QtWidgets import QDialog

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", angebotene_pruefungen="DK1", verband="HSVRM",
                      meldestelle="Meldestelle")
    for name in dir(pdf_export):
        if name.startswith("erstelle_"):
            monkeypatch.setattr(pdf_export, name, lambda *a, **k: 1)
    ueberall_ersetzen(monkeypatch, "_heute", lambda: datetime.date(2026, 11, 2))
    ueberall_ersetzen(monkeypatch, "_speicherort_waehlen", lambda _p, _a, _t, vorschlag, *_: str(tmp_path / vorschlag))
    ueberall_ersetzen(monkeypatch, "_ausfuehren", lambda _dialog: QDialog.Accepted)
    ueberall_ersetzen(monkeypatch, "_ja_nein", lambda *a, **k: True)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    qtbot.gehalten = fenster
    return fenster


@pytest.mark.parametrize("kennung, weg", [*_EXPORTE.items(), *_EXPORTE_ANDERSWO.items()])
def test_gespeicherter_ausdruck_wird_in_der_termin_datei_vermerkt(export_fenster, monkeypatch, kennung, weg):
    """Über die echten Exportwege: Benennt eine Ansicht ihren Dateinamen um, fällt das hier auf."""
    import datetime

    import checkliste
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    ansicht, methode = weg
    getattr(getattr(export_fenster, ansicht), methode)()
    stand = get_veranstaltung(export_fenster.conn)
    assert checkliste.ausdrucke_lesen(stand) == {kennung: datetime.date(2026, 11, 2)}
    assert checkliste.erledigte(stand) == set()


@pytest.mark.parametrize("weg", ["uebersicht", "csv", "quittung", "abgebrochen"])
def test_abrechnung_und_quittung_werden_vermerkt(export_fenster, monkeypatch, weg):
    """Marco 24.12.2026 (14): Hinweis „erstellt“ an „Leistungsrichter abgerechnet“, abgehakt wird von Hand."""
    import checkliste

    set_veranstaltung(export_fenster.conn, verein="HSV", datum="2026-11-14", wertungsrichter_1="Rita Richter")
    tab = export_fenster.abrechnung_tab
    tab.aktualisieren()
    if weg == "abgebrochen":
        ueberall_ersetzen(monkeypatch, "_speicherort_waehlen", lambda *a, **k: "")
    {"uebersicht": tab._uebersicht_exportieren, "csv": tab._csv_exportieren}.get(
        weg, lambda: tab._quittung_exportieren(1, "Rita Richter"))()
    ansicht = export_fenster.checkliste_ansicht
    ansicht.aktualisieren()
    schild = ansicht.checkliste_zeilen["abrechnung"].schild
    if weg == "abgebrochen":
        assert schild.isHidden()
    else:
        assert not schild.isHidden() and schild.text() == "heute erstellt, bitte abhaken"
    assert checkliste.erledigte(get_veranstaltung(export_fenster.conn)) == set()


def _export_ohne_vermerk(qtbot, conn, tmp_path, export_fn):
    """Export über den gemeinsamen Ablauf; `export_fn(pfad)` stört nach dem Schreiben die Verbindung."""
    from desktop_gemeinsam import _Ablageort, _export_dateiname, _pdf_exportieren
    from PySide6.QtWidgets import QLabel

    ansicht = QWidget()
    qtbot.addWidget(ansicht)
    ansicht.conn = conn
    status = QLabel()
    qtbot.addWidget(status)
    _pdf_exportieren(ansicht, _Ablageort(str(tmp_path)), status, "Speichern", _export_dateiname(conn, "Etiketten"),
                     export_fn, "Etiketten gespeichert")
    return status.text()


@pytest.mark.parametrize("stoerung", ["ganz_gesperrt", "geschlossen", "nur_schreiben_gesperrt"])
def test_export_gelingt_auch_ohne_vermerk(qtbot, termin, tmp_path, monkeypatch, gespeichert_meldungen, stoerung):
    """Die Datei ist geschrieben: Die Meldung kommt immer, und ohne auf eine fremde Sperre zu warten."""
    import time

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    ueberall_ersetzen(monkeypatch, "_speicherort_waehlen", lambda _p, _a, _t, vorschlag, *_: str(tmp_path / vorschlag))
    fremd = sqlite3.connect(pfad, isolation_level=None)
    gestoert_um = []

    def export(ziel):
        if stoerung == "geschlossen":
            conn.close()
        else:
            fremd.execute("BEGIN EXCLUSIVE" if stoerung == "ganz_gesperrt" else "BEGIN IMMEDIATE")
        gestoert_um.append(time.monotonic())
        return ziel

    try:
        text = _export_ohne_vermerk(qtbot, conn, tmp_path, export)
        assert time.monotonic() - gestoert_um[0] < 2
        assert text.startswith("Etiketten gespeichert") and len(gespeichert_meldungen) == 1
    finally:
        fremd.close()
    if stoerung != "geschlossen":
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000  # alles Übrige wartet weiter wie bisher


def test_andere_ausdrucke_zaehlen_nicht(export_fenster):
    import checkliste

    tab = export_fenster.export_tab
    for methode in ("_leere_ergebnisliste_exportieren", "_behaeltnis_etiketten_exportieren",
                    "_chipliste_exportieren", "_teilnehmerliste_exportieren", "_checkliste_exportieren"):
        getattr(tab, methode)()
    assert checkliste.ausdrucke_lesen(get_veranstaltung(export_fenster.conn)) == {}


def test_alle_punkte_mit_ausdruck_haben_einen_exportweg():
    import checkliste

    assert set(_EXPORTE) == set(checkliste.AUSDRUCK_DATEINAMEN)
    assert set(checkliste.MIT_ERSTELLT) <= set(checkliste.ALLE_KENNUNGEN)


def test_export_gelingt_auch_wenn_der_vermerk_scheitert(export_fenster, monkeypatch, gespeichert_meldungen):
    protokoll = []
    ueberall_ersetzen(monkeypatch, "fehler_protokollieren", protokoll.append)

    def _gesperrt(*_a):
        raise sqlite3.OperationalError("database is locked")

    ueberall_ersetzen(monkeypatch, "speichere_ausdrucke", _gesperrt)
    export_fenster.export_tab._statistik_exportieren()
    assert [m[1] for m in gespeichert_meldungen] == ["Statistik gespeichert"] and len(protokoll) == 1


@pytest.mark.parametrize("mitgesichert", [True, False])
def test_datensicherung_wird_nur_mit_dem_geoeffneten_termin_vermerkt(
        qtbot, conn, tmp_path, monkeypatch, gespeichert_meldungen, mitgesichert):
    import checkliste
    import desktop_verwaltung
    from PySide6.QtWidgets import QDialog

    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path / "Termine")
    monkeypatch.setattr(desktop_verwaltung.DatensicherungTab, "_mitsichern_abfragen",
                        lambda self: [str(tmp_path / "stick.sqlite")] if mitgesichert else [])
    ueberall_ersetzen(monkeypatch, "_ausfuehren", lambda _dialog: QDialog.Accepted)
    monkeypatch.setattr(desktop_verwaltung.SicherungErstellenDialog, "passwort", lambda self: None)
    monkeypatch.setattr(desktop_verwaltung, "sicherung_erstellen", lambda *a, **k: 1)
    monkeypatch.setattr(desktop_verwaltung.QFileDialog, "getSaveFileName",
                        lambda *a, **k: (str(tmp_path / "s.zip"), ""))
    tab = desktop_verwaltung.DatensicherungTab(aktueller_pfad=str(tmp_path / "stick.sqlite"), conn=conn)
    qtbot.addWidget(tab)
    tab._sicherung_erstellen()
    assert set(checkliste.ausdrucke_lesen(get_veranstaltung(conn))) == ({"sicherung"} if mitgesichert else set())


# --- Datensicherung (UX-Test 2026-12) -------------------------------------------------


def test_sicherung_nennt_die_letzte_und_frischt_nach_der_aktion_auf(qtbot, termin, monkeypatch):
    """Derselbe Vermerk wie in der Checkliste; ohne geöffneten Termin keine Angabe."""
    import datetime

    import checkliste
    import db
    from desktop_verwaltung import DatensicherungTab

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    ueberall_ersetzen(monkeypatch, "_heute", lambda: datetime.date(2026, 11, 14))
    tab = DatensicherungTab(None, pfad, conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()
    assert tab.letzte_label.text() == "Für diesen Termin ist noch keine Sicherung vermerkt."
    db.speichere_ausdrucke(conn, checkliste.ausdrucke_als_text({"sicherung": datetime.date(2026, 11, 2)}))
    tab.aktualisieren()
    assert tab.letzte_label.text() == "Dieser Termin wurde zuletzt am 02.11.2026 gesichert."
    db.speichere_ausdrucke(conn, checkliste.ausdrucke_als_text({"sicherung": datetime.date(2026, 11, 14)}))
    tab.status_label.setText("2 Termin(e) gesichert.")  # so endet jede Aktion
    assert tab.letzte_label.text() == "Dieser Termin wurde zuletzt heute gesichert."
    ohne = DatensicherungTab()
    qtbot.addWidget(ohne)
    ohne.aktualisieren()
    assert ohne.letzte_label.isHidden()

    def gesperrt(_conn):
        raise sqlite3.OperationalError("database is locked")

    protokoll = []
    monkeypatch.setattr("desktop_verwaltung.get_veranstaltung", gesperrt)
    monkeypatch.setattr("desktop_verwaltung.fehler_protokollieren", protokoll.append)
    tab.status_label.setText("Sicherung erstellt: s.zip")
    assert tab.letzte_label.isHidden() and len(protokoll) == 1


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
@pytest.mark.parametrize("breite", [650, 1600])
def test_sicherung_nichts_abgeschnitten_und_knoepfe_nicht_ueber_die_ganze_breite(
        qtbot, termin, darstellung_speicher, stufe, breite):
    import desktop_darstellung
    from desktop_verwaltung import DatensicherungTab
    from gui_hilfen import _abgeschnitten

    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    tab = DatensicherungTab(None, termin[1], termin[0])
    qtbot.addWidget(tab)
    tab.aktualisieren()
    tab.resize(breite, 650)
    tab.show()
    qtbot.wait(30)
    assert _abgeschnitten(tab) == []
    assert all(k.width() <= k.sizeHint().width() + 2 for k in tab.findChildren(QPushButton) if k.isVisible())


def test_sicherung_meldung_raet_zu_anderem_datentraeger(qtbot, tmp_path, monkeypatch, gespeichert_meldungen):
    """UX-Test 2026-12, B9d: Die Abschlussmeldung sagt, dass die Datei auf einen USB-Stick oder
    anderen Rechner gehört und wie sie dort zurückkommt; nicht lesbare Dateien folgen danach."""
    import gui_hilfen
    from PySide6.QtWidgets import QDialog

    from desktop_verwaltung import DatensicherungTab

    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path)

    class _Dialog:
        def __init__(self, _parent, _hinweis=""):
            pass

        def exec(self):
            return QDialog.Accepted

        def passwort(self):
            return None

    roh: list[str] = []
    monkeypatch.setattr("desktop_verwaltung.SicherungErstellenDialog", _Dialog)
    filter_ = []
    monkeypatch.setattr("app.QFileDialog.getSaveFileName",
                        lambda *a: filter_.append(a[3]) or (str(tmp_path / "s.zip"), ""))
    monkeypatch.setattr("desktop_verwaltung.sicherung_erstellen",
                        lambda pfad, roh_gesichert, **_k: roh_gesichert.extend(roh) or 2)
    tab = DatensicherungTab()
    qtbot.addWidget(tab)
    tab._sicherung_erstellen()
    satz = ("Liegt sie noch auf diesem Rechner, kopiere sie auf einen USB-Stick oder einen anderen Rechner; dort holst du die Termine "
            "über „Sicherung wiederherstellen…“ zurück.")
    assert gespeichert_meldungen[-1][1] == "Sicherung erstellt (2 Termin(e))"
    assert gui_hilfen.meldungen_hinweise[-1] == satz
    # B9e: „ZIP“ ist im Dateidialog kurz erklärt, das Muster bleibt *.zip.
    assert filter_ == ["Sicherungsdatei – ZIP, eine gepackte Datei mit allen Terminen (*.zip)"]

    roh.append("kaputt.sqlite")
    tab._sicherung_erstellen()
    assert gui_hilfen.meldungen_hinweise[-1].startswith(satz + "\n\nDiese Dateien ließen sich nicht")
    assert gui_hilfen.meldungen_hinweise[-1].endswith("• kaputt.sqlite")


# --- UX-Test 12/2026, B12, B13 und B18 --------------------------------------------------------------


@pytest.mark.parametrize("art, satz", [
    ("kategorie", "Bitte einen Namen eingeben."), ("punkt", "Bitte einen Text eingeben.")])
def test_checkliste_leere_eingabe_bleibt_offen(qtbot, conn, monkeypatch, art, satz):
    """„OK“ ohne Text schloss das Fenster ohne ein Wort."""
    from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLineEdit

    tab = _checkliste_tab(qtbot, conn)
    gesehen = []

    def bedienen(dialog):
        dialog.show()
        feld, ok = dialog.findChild(QLineEdit), dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
        groesse = dialog.size()
        for text in ("", "   "):
            feld.setText(text)
            assert not dialog.hinweis.isVisible()
            ok.setFocus()
            ok.click()
            assert dialog.isVisible() and dialog.hinweis.isVisible() and dialog.hinweis.text() == satz
            assert feld.accessibleDescription() == satz and dialog.focusWidget() is feld
        assert dialog.size() == groesse
        feld.setText("Zelt")
        assert not dialog.hinweis.isVisible() and feld.accessibleDescription() == ""
        ok.click()
        gesehen.append(dialog.result())
        return dialog.result()

    monkeypatch.setattr(QDialog, "exec", bedienen)
    if art == "kategorie":
        tab._checkliste_kategorie_hinzufuegen()
    else:
        tab._checkliste_punkt_hinzufuegen("tag")
    assert gesehen == [QDialog.Accepted] and '"Zelt"' in get_veranstaltung(conn)["checkliste_eigene"]


def test_checkliste_rueckfragen_nennen_punkt_und_kategorie(qtbot, conn, monkeypatch):
    tab = _checkliste_tab(qtbot, conn)
    antworten = iter([("Verein <b>", True), ("Zelt & Tische", True)])
    monkeypatch.setattr("desktop_checkliste._text_abfragen", lambda *a, **k: next(antworten))
    tab._checkliste_kategorie_hinzufuegen()
    tab._checkliste_punkt_hinzufuegen("e1")
    fragen = []
    ueberall_ersetzen(monkeypatch, "_ja_nein", lambda _p, titel, text, **k: fragen.append((titel, text)) or False)
    tab._checkliste_punkt_loeschen("e2")
    tab._checkliste_kategorie_loeschen("e1")
    tab._checkliste_ausblenden("zeitplan", "Punkt")
    tab._checkliste_ausblenden("kurz", "Kategorie")
    for (titel, text), art, name in zip(
            fragen, ("Punkt löschen", "Kategorie löschen", "Punkt ausblenden", "Kategorie ausblenden"),
            ("Zelt & Tische", "Verein <b>", "Zeitplan erstellt", "Kurz vorher"), strict=True):
        assert titel == art and f"„{name}“" in text


def test_abrechnung_hinweis_widerspricht_der_tabelle_nicht(qtbot, conn):
    """„bleiben leer …, steht dann vorbelegt“ - die Felder sind nie leer."""
    from desktop_abrechnung import AbrechnungTab
    from PySide6.QtWidgets import QLabel

    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    texte = " ".join(label.text() for label in tab.findChildren(QLabel))
    assert "bleiben leer" not in texte and "vorbelegt" not in texte
    assert "nur ändern, wenn" in texte


def test_abrechnung_uebernimmt_richter_aus_dem_zeitplan(qtbot, conn):
    """Frage 75 (24.12.2026): Wer nur im Zeitplan steht, fehlt in der Abrechnung; Hinweis mit „Übernehmen“."""
    from db import add_zeitplan_richter
    from desktop_abrechnung import AbrechnungTab

    _abrechnung_termin(conn)
    for name in ("Anna Alt", "Dora Dorn"):
        add_zeitplan_richter(conn, name)
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    assert tab.nur_im_zeitplan.text() == "Nur im Zeitplan, nicht in den Termindaten und der Abrechnung: Dora Dorn."
    tab.nur_im_zeitplan.uebernehmen_btn.click()
    assert [tab.tabelle.item(z, 0).text() for z in range(tab.tabelle.rowCount())] == [
        "Anna Alt", "Dora Dorn", "Carla Claus"]
    assert tab.nur_im_zeitplan.isHidden()
    assert get_veranstaltung(conn)["wertungsrichter_2"] == "Dora Dorn"

    # Kein Richter in den Termindaten: Hinweis neben „Keine Leistungsrichter eingetragen“, danach die Tabelle.
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    tab.aktualisieren()
    assert tab.karte.isHidden() and tab.nur_im_zeitplan.text().endswith("Anna Alt, Dora Dorn.")
    tab.nur_im_zeitplan.uebernehmen_btn.click()
    assert tab.tabelle.rowCount() == 2 and not tab.karte.isHidden() and tab.nur_im_zeitplan.isHidden()


@pytest.mark.parametrize("leeren", [True, False])
def test_abrechnung_rechnet_alte_kilometer_nie_dem_neuen_richter_zu(qtbot, conn, monkeypatch, leeren):
    """Verifikation 24.12.2026: Der einzige freie Platz trägt noch die Kilometer eines entfernten Richters."""
    from db import add_zeitplan_richter
    from desktop_abrechnung import AbrechnungTab
    from lr_abrechnung import abrechnungszeilen

    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", wertungsrichter_1="Anna Alt", wertungsrichter_3="Cora Clau",
                      wertungsrichter_4="Dora Dorn", wertungsrichter_5="Emil Eck", lr_abrechnung='{"2": {"km": "250"}}')
    add_zeitplan_richter(conn, "Fritz Frei")
    gefragt = _konflikt_box_ersetzen(
        monkeypatch, "Alte Eingaben leeren und übernehmen" if leeren else "Abbrechen")
    tab = AbrechnungTab(conn)
    qtbot.addWidget(tab)
    tab.nur_im_zeitplan.uebernehmen_btn.click()
    assert len(gefragt) == 1 and "250 km" in gefragt[0][1]
    zeilen = {z.name: z.km for z in abrechnungszeilen(get_veranstaltung(conn))}
    assert zeilen.get("Fritz Frei") == (0 if leeren else None) and len(zeilen) == (5 if leeren else 4)
    assert ("250" in (get_veranstaltung(conn)["lr_abrechnung"] or "")) is not leeren
