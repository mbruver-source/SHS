"""GUI-Tests: Zeitplan mit änderbarer fester Pause, gleichen Richternamen und beschädigten Werten (Marco 24.12.2026,
Fragen 5, 8 und 44).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import os
import sqlite3

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialogButtonBox, QLabel, QMessageBox
from app import HauptFenster
from db import (
    add_zeitplan_pause_bei_allen,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    loesche_zeitplan_richter,
    set_veranstaltung,
    zeitplan_eintrag,
)
from desktop_dialoge import PauseDialog, VeranstaltungsDialog
from desktop_zeitplan import ZeitplanTab
from gui_hilfen import *  # noqa: F401,F403


@pytest.fixture
def feste_pause(qtbot, termin):
    """Anna: 09:00-09:30 Fläche, 09:30 feste Mittagspause, 10:00-10:30 Trümmer."""
    conn, _pfad = termin
    set_veranstaltung(conn, verein="V", datum="2027-11-13", zeitplan_start="09:00")
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"F{nr}", startnummer=nr)
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr + 10, disziplin="Trümmerfeld")
    anna = add_zeitplan_richter(conn, "Anna")
    add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Flächensuche", 10)
    add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Trümmerfeld", 10)
    add_zeitplan_pause_bei_allen(conn, "09:30", 30, "Mittagspause", fest=True)
    pause = next(e["id"] for e in list_zeitplan_eintraege(conn, anna) if e["typ"] == "pause")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    qtbot.waitExposed(tab)
    liste = tab._listen[0]
    liste.setCurrentRow(next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == pause))
    return tab, conn, anna, pause


def _dialog_bedienen(qtbot, monkeypatch, uhrzeit: str, dauer: int = 30) -> list:
    """Tippt im echten Fenster eine Uhrzeit und bestätigt mit der Tastatur; merkt die gezeigten Fenster."""
    gezeigt = []

    def _exec(dialog):
        gezeigt.append(dialog)
        qtbot.addWidget(dialog)
        dialog.show()
        dialog.uhrzeit.setFocus()
        dialog.uhrzeit.selectAll()
        qtbot.keyClicks(dialog.uhrzeit, uhrzeit)
        dialog.dauer_minuten.setValue(dauer)
        qtbot.keyClick(dialog.uhrzeit, Qt.Key_Return)
        return dialog.result()

    monkeypatch.setattr(PauseDialog, "exec", _exec)
    return gezeigt


def test_uhrzeit_einer_festen_pause_aendern(qtbot, feste_pause, monkeypatch):
    tab, conn, anna, pause = feste_pause
    tab._letzte_mittagspause = ("09:30", 30)
    meldungen = meldungen_sammeln(monkeypatch, "information")
    gezeigt = _dialog_bedienen(qtbot, monkeypatch, "9:05", dauer=20)
    tab.bearbeiten_btn.click()
    assert gezeigt[0].fuer_alle is None and meldungen == []
    eintraege = list_zeitplan_eintraege(conn, anna)
    assert (eintraege[0]["id"], eintraege[0]["fest_um"], eintraege[0]["dauer_minuten"]) == (pause, "09:05", 20)
    assert tab._gewaehlte_liste().gewaehlter_eintrag() == pause
    assert tab._mittagspause_vorschlag() == ("09:05", 20)  # beim Neu-Verteilen nicht wieder die alte Zeit
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_eintrag(conn, pause)["fest_um"] == "09:30"
    assert tab.fuss.meldung() == "Rückgängig gemacht: Ändern von „Mittagspause“ bei Anna."


def test_uhrzeit_einer_festen_pause_wie_beim_anlegen_geprueft(qtbot, feste_pause, monkeypatch):
    tab, conn, anna, pause = feste_pause
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    _dialog_bedienen(qtbot, monkeypatch, "25:00")
    tab.bearbeiten_btn.click()
    assert warnungen == ["Bitte die Uhrzeit als HH:MM eingeben, z. B. 12:00."]
    assert zeitplan_eintrag(conn, pause)["fest_um"] == "09:30"

    # Ein länger laufender Block wird nicht geteilt; das sagt eine Meldung.
    meldungen = meldungen_sammeln(monkeypatch, "information")
    _dialog_bedienen(qtbot, monkeypatch, "09:20")
    tab.bearbeiten_btn.click()
    assert meldungen == ["Die Pause beginnt erst um 09:30 Uhr statt um 09:20 Uhr, weil „Fläche LK 1“ bis dahin läuft."]
    meldungen.clear()
    _dialog_bedienen(qtbot, monkeypatch, "15:00", dauer=25)
    tab.bearbeiten_btn.click()
    assert meldungen == ["Ohne diese Pause ist Anna um 10:00 Uhr schon fertig. Die Pause bleibt bei 09:20 Uhr."]
    eintrag = zeitplan_eintrag(conn, pause)
    assert (eintrag["fest_um"], eintrag["dauer_minuten"]) == ("09:20", 25)
    meldungen.clear()
    _dialog_bedienen(qtbot, monkeypatch, "08:00")
    tab.bearbeiten_btn.click()
    assert meldungen == ["Die Pause beginnt erst um 09:00 Uhr statt um 08:00 Uhr, weil der Zeitplan erst dann beginnt."]


@pytest.mark.parametrize("breite", [1366, 1536, 1920])
@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_zwei_richterspalten_sind_ganz_zu_sehen(qtbot, termin, darstellung_speicher, stufe, breite):
    """Funktionstest 24.12.2026: Bei 1366 x 768 war die zweite Spalte neben „Offene Starts“ angeschnitten."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication, QScrollArea

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="V", datum="2027-11-13", zeitplan_start="09:00")
    _teilnehmer_anlegen(conn, nachname="B", startnummer=1, disziplin="Behältnisstrecke")
    for name in ("Anna", "Bernd", "Carla"):
        add_zeitplan_pruefungsblock(conn, add_zeitplan_richter(conn, name), "ED", 1, "Behältnisstrecke", 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.resize(breite, 728)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    qtbot.wait(50)
    bereich = tab._scroll.viewport()
    zweite = tab._spalten[1][0]
    assert zweite.mapTo(bereich, QPoint(zweite.width(), 0)).x() <= bereich.width()
    for kasten, knopf, *_ in tab._spalten:
        assert kasten.width() >= kasten.minimumSizeHint().width() and knopf.accessibleName() == "Groß anzeigen"
    seite = tab._offene_starts_box.findChild(QScrollArea)
    assert seite.horizontalScrollBar().maximum() == 0  # die Zeilen brechen um, kein Wort ist abgeschnitten


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_zwei_richterspalten_passen_sofort_nach_jeder_groessenaenderung(qtbot, termin, darstellung_speicher, stufe):
    """Windows begrenzt ein zu breites Fenster erst nach dem Öffnen: „Offene Starts“ war dann schon schmal, die Spalten
    rückten aber erst einen Durchlauf der Ereignisschleife später nach. Deshalb hier ohne Warten gemessen."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="V", datum="2027-11-13", zeitplan_start="09:00")
    for name in ("Anna", "Bernd"):
        add_zeitplan_richter(conn, name)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.resize(1366, 728)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    qtbot.wait(50)
    if fenster.width() < 1366:
        pytest.skip("Bildschirm schmaler als 1366 Pixel")
    bereich = tab._scroll.viewport()
    zweite = tab._spalten[1][0]
    zu_schmal = []
    # Breiter als der Bildschirm begrenzt Windows; verglichen wird mit dem Platz, den die Ansicht wirklich hat.
    for breite in (*range(1366, 1921, 20), *range(1906, 1365, -20), 1920, 1366, 1540):
        fenster.resize(breite, 728)
        if (ende := zweite.mapTo(bereich, QPoint(zweite.width(), 0)).x()) > bereich.width():
            zu_schmal.append((breite, fenster.width(), ende, bereich.width()))
    assert not zu_schmal


def _drei_richter_fenster(qtbot, termin, stufe, anzahl, breite=1366, geplant=3):
    """Hauptfenster mit offenem Zeitplan: drei Einzelprüfungen, davon `geplant` eingeplant."""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="V", datum="2027-11-13", zeitplan_start="09:00")
    disziplinen = ("Trümmerfeld", "Flächensuche", "Behältnisstrecke")
    for nr, disziplin in enumerate(disziplinen, start=1):
        _teilnehmer_anlegen(conn, nachname=f"B{nr}", startnummer=nr, disziplin=disziplin)
    for i, name in enumerate(("Anna", "Bernd", "Carla", "Dora", "Emil")[:anzahl]):
        richter = add_zeitplan_richter(conn, name)
        if i < geplant:
            add_zeitplan_pruefungsblock(conn, richter, "ED", 1, disziplinen[i], 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.resize(breite, 728)
    fenster.rahmen.oeffnen("zeitplan")
    qtbot.wait(50)
    if fenster.width() < 1366:
        pytest.skip("Bildschirm schmaler als 1366 Pixel")
    return fenster, fenster.zeitplan_tab


def _ganze_spalten(tab) -> int:
    from PySide6.QtCore import QPoint

    bereich = tab._scroll.viewport()
    return sum(s[0].mapTo(bereich, QPoint(s[0].width(), 0)).x() <= bereich.width() for s in tab._spalten)


@pytest.mark.parametrize("anzahl", [2, 3, 4, 5])
@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_drei_richterspalten_mit_offenen_starts_darunter(qtbot, termin, darstellung_speicher, stufe, anzahl):
    """Marco 24.12.2026: Passen drei Spalten nicht neben „Offene Starts“, rückt das als Zeile darunter. Gemessen ohne
    Warten, damit an der Umschaltgrenze nichts flackert; hin und zurück muss dieselbe Anordnung kommen."""
    fenster, tab = _drei_richter_fenster(qtbot, termin, stufe, anzahl)
    aussen = tab.parentWidget().parentWidget()  # Rollbereich um die Ansicht
    anordnung = {}
    for breite in (*range(1366, 1921, 20), 1920, *range(1906, 1365, -20), 1536, 1920, 1366):
        fenster.resize(breite, 728)
        als_zeile = not tab.offene_zeile.isHidden()
        assert anordnung.setdefault(tab.width(), als_zeile) == als_zeile, breite
        assert _ganze_spalten(tab) >= (2 if anzahl == 2 or (stufe == "sehr_gross" and tab.width() < 1090) else 3), breite
        assert tab._offene_starts_box.isHidden() == als_zeile
        assert aussen.verticalScrollBar().maximum() == 0
        if als_zeile:
            assert {s[1].text() for s in tab._spalten} == {"Groß"}
            assert tab._scroll.height() >= 200  # die Zeile erdrückt die Spalten nicht
        for kasten, knopf, *_ in tab._spalten:
            assert kasten.width() >= kasten.minimumSizeHint().width()
            assert knopf.accessibleName() == "Groß anzeigen" and knopf.toolTip()
    if anzahl == 2:
        assert not any(anordnung.values())
    elif stufe != "sehr_gross":
        assert anordnung[tab.width()]


def test_anordnung_springt_nicht_zurueck(qtbot, termin, darstellung_speicher):
    """An jeder Breite um die Umschaltgrenze bleibt die Anordnung ohne weitere Größenänderung stehen."""
    fenster, tab = _drei_richter_fenster(qtbot, termin, "normal", 3)
    fenster.resize(1920, 728)
    qtbot.wait(100)
    groesste = fenster.width()  # Windows begrenzt das Fenster auf den Bildschirm, aber erst nach dem Aufruf
    wechsel = []
    for breite in range(1366, groesste + 1):
        fenster.resize(breite, 728)
        if (jetzt := tab.offene_zeile.isHidden()) != (wechsel[-1][1] if wechsel else None):
            wechsel.append((breite, jetzt))
    # Genau ein Wechsel; auf einem schmalen Bildschirm reicht die Breite dafür nicht.
    assert [seite for _b, seite in wechsel] == ([False, True] if groesste >= 1900 else [False])
    grenze = wechsel[-1][0]
    for breite in (max(1366, grenze - 1), grenze, grenze + 1):
        fenster.resize(breite, 728)
        sofort = tab.offene_zeile.isHidden(), tab._offene_starts_box.width(), [s[0].width() for s in tab._spalten]
        qtbot.wait(60)
        assert sofort == (
            tab.offene_zeile.isHidden(), tab._offene_starts_box.width(), [s[0].width() for s in tab._spalten])
        assert _ganze_spalten(tab) == 3


@pytest.mark.parametrize("taste", [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space])
def test_offene_starts_per_tastatur_auf_und_zu(qtbot, termin, darstellung_speicher, taste):
    fenster, tab = _drei_richter_fenster(qtbot, termin, "normal", 3)
    zeile, liste = tab.offene_zeile, tab._offene_starts_box
    assert zeile.focusPolicy() & Qt.TabFocus and zeile.accessibleDescription() == "zugeklappt"
    zeile.setFocus()
    qtbot.keyClick(zeile, taste)
    assert liste.isVisible() and zeile.accessibleDescription() == "aufgeklappt"
    assert tab._scroll.height() > liste.height() >= 80 and _ganze_spalten(tab) == 3
    tab.aktualisieren()
    qtbot.wait(20)
    assert liste.isVisible() and zeile.isChecked()  # bleibt beim Aktualisieren offen
    tab._gross_anzeigen(tab._listen[0].richter_id)
    assert zeile.isHidden() and liste.isVisible()  # Großansicht: wie bisher daneben
    tab._gross_anzeigen(None)
    qtbot.wait(20)
    assert liste.isVisible() and not zeile.isHidden()
    zeile.setFocus()
    qtbot.keyClick(zeile, taste)
    assert liste.isHidden() and zeile.accessibleDescription() == "zugeklappt"


@pytest.mark.parametrize("geplant, text", [
    (3, "Alles eingeplant"), (2, "1 Prüfung offen"), (1, "2 Prüfungen offen")])
def test_zeile_nennt_die_offenen_pruefungen(qtbot, termin, darstellung_speicher, geplant, text):
    _fenster, tab = _drei_richter_fenster(qtbot, termin, "normal", 3, geplant=geplant)
    assert tab.offene_zeile.isVisible() and tab.offene_zeile.text_label.text() == text
    assert tab.offene_zeile.accessibleName() == f"Offene Starts: {text}"


def test_zeile_nennt_teilweise_offenen_dreikampf_und_ueberschneidungen(qtbot, termin, darstellung_speicher):
    _fenster, tab = _drei_richter_fenster(qtbot, termin, "normal", 3, geplant=1)
    conn, _pfad = termin
    _teilnehmer_anlegen(conn, nachname="D", startnummer=9, art="DK", disziplin=None)
    tab.aktualisieren()
    assert tab.offene_zeile.text_label.text() == "3 Prüfungen offen"  # der Dreikampf zählt als eine
    for spalte, disziplin in ((1, "Trümmerfeld"), (2, "Flächensuche")):
        add_zeitplan_pruefungsblock(conn, tab._listen[spalte].richter_id, "DK", 1, disziplin, 10)
    tab.aktualisieren()
    assert tab.offene_zeile.text_label.text() == (
        "2 Prüfungen offen, 1 teilweise offen · Überschneidungen (1 Team(s))")


def test_anordnung_folgt_richtern_und_schrift(qtbot, termin, darstellung_speicher, monkeypatch):
    """Dritter Richter dazu oder weg, andere Schriftgröße: Die Anordnung stimmt ohne Ändern der Fenstergröße."""
    from desktop_einstellungen import darstellung_neu_anwenden

    fenster, tab = _drei_richter_fenster(qtbot, termin, "normal", 2)
    monkeypatch.setattr(fenster, "_an_bildschirm_anpassen", lambda: None)  # offscreen ist der Schirm nur 800 breit
    assert tab.offene_zeile.isHidden()
    breite = tab._offene_starts_box.width()
    dritter = add_zeitplan_richter(termin[0], "Carla")
    tab.aktualisieren()
    assert not tab.offene_zeile.isHidden() and tab._offene_starts_box.isHidden() and _ganze_spalten(tab) == 3
    darstellung_speicher["schrift"] = "sehr_gross"
    darstellung_neu_anwenden(fenster)
    qtbot.wait(50)
    assert tab.offene_zeile.isHidden() and _ganze_spalten(tab) == 2  # die Zeile brächte keine dritte ganze Spalte
    darstellung_speicher["schrift"] = "normal"
    darstellung_neu_anwenden(fenster)
    qtbot.wait(50)
    assert not tab.offene_zeile.isHidden() and _ganze_spalten(tab) == 3
    loesche_zeitplan_richter(termin[0], dritter)
    tab.aktualisieren()
    qtbot.wait(20)
    assert tab.offene_zeile.isHidden() and tab._offene_starts_box.isVisible() and _ganze_spalten(tab) == 2
    assert tab._offene_starts_box.width() == breite


def test_grund_ist_die_andere_pause(qtbot, feste_pause, monkeypatch):
    """Zwei feste Pausen zur selben Zeit: Schuld am späteren Beginn ist die andere Pause, kein Prüfungsblock."""
    tab, conn, anna, pause = feste_pause
    add_zeitplan_pause_bei_allen(conn, "10:10", 20, "Kaffee", fest=True)
    tab.aktualisieren()
    kaffee = next(e["id"] for e in list_zeitplan_eintraege(conn, anna) if e["bezeichnung"] == "Kaffee")
    liste = tab._listen[0]
    liste.setCurrentRow(next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == kaffee))
    meldungen = meldungen_sammeln(monkeypatch, "information")
    _dialog_bedienen(qtbot, monkeypatch, "09:40")
    tab.bearbeiten_btn.click()
    assert meldungen == ["Die Pause beginnt erst um 10:00 Uhr statt um 09:40 Uhr, weil die Pause „Mittagspause“ bis dahin "
                         "läuft."]


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_fenster_der_festen_pause_schneidet_nichts_ab(qtbot, darstellung_speicher, stufe):
    from PySide6.QtWidgets import QApplication, QLabel

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    dialog = PauseDialog(None, dauer_minuten=30, bezeichnung="Mittag", fest_um="12:00")
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.uhrzeit.text() == "12:00" and dialog.uhrzeit.accessibleName()
    assert dialog.uhrzeit.width() >= dialog.uhrzeit.fontMetrics().horizontalAdvance("00:00") + 24
    texte = dialog.findChildren(QLabel, "kurzHinweis")
    assert len(texte) == 1
    qtbot.waitUntil(lambda: all(t.height() >= t.heightForWidth(t.width()) for t in texte), timeout=2000)


# --- Gleiche Richternamen -------------------------------------------------------------------------

def test_gleiche_richternamen_im_zeitplan(qtbot, conn, monkeypatch):
    tab = _zeitplan_tab(qtbot, conn)
    namen = iter(("Anna Muster", "Bernd", "anna  muster"))
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *_a, **_k: (next(namen), True))
    tab._richter_hinzufuegen()
    tab._richter_hinzufuegen()
    assert tab.ruhig_hinweis.isHidden()
    tab._richter_hinzufuegen()
    assert not tab.ruhig_hinweis.isHidden() and tab.ruhig_hinweis.property("art") == "ruhig"
    assert tab.ruhig_hinweis.text() == ("Mehrere Richter haben denselben Namen: „Anna Muster“. Im PDF sind sie "
                                        "nicht zu unterscheiden.")
    assert len(list_zeitplan_richter(conn)) == 3  # keine Sperre
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *_a, **_k: ("Carla", True))
    tab._richter_umbenennen(list_zeitplan_richter(conn)[2]["id"])
    assert tab.ruhig_hinweis.isHidden()


def test_gleiche_richternamen_in_den_veranstaltungsdaten(qtbot):
    dialog = VeranstaltungsDialog(None, vorbelegung={
        "verein": "V", "datum": "2027-11-13", "wertungsrichter_1": "Anna", "wertungsrichter_2": "Bernd"})
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.gleiche_richter.isHidden()
    dialog.wertungsrichter_4.setText("  ANNA ")
    assert dialog.gleiche_richter.isVisible()
    assert dialog.gleiche_richter.text() == "Mehrere Richter haben denselben Namen: „Anna“."
    knopf = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Save) or \
        dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
    assert knopf.isEnabled()
    dialog.wertungsrichter_4.setText("Anne")
    assert dialog.gleiche_richter.isHidden()


# --- Beschädigte Werte -----------------------------------------------------------------------------

_SCHAEDEN = {
    "Dauer": "UPDATE zeitplan_eintrag SET dauer_minuten = 9000000000000 WHERE typ = 'pause'",
    "Team": "UPDATE zeitplan_eintrag SET startversatz = 'abc' WHERE typ = 'pruefung'",
    "Richtername": "UPDATE zeitplan_richter SET name = X'FF'",
    "Zeichen": "UPDATE zeitplan_eintrag SET bezeichnung = CAST(X'FF41' AS TEXT) WHERE typ = 'pause'",
}


def _beschaedigen(conn, pfad, *sql):
    """Setzt die Werte und liefert eine Funktion, die alle Zeitplan-Werte der Datei roh liest."""
    set_veranstaltung(conn, verein="V", datum="2027-11-13", zeitplan_start="09:00", wertungsrichter_1="Carla")
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"F{nr}", startnummer=nr)
    anna = add_zeitplan_richter(conn, "Anna")
    add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Flächensuche", 10)
    add_zeitplan_pause_bei_allen(conn, "09:00", 30, "Mittagspause", fest=True)
    for anweisung in sql:
        conn.execute(anweisung)
    conn.commit()

    def roh():
        zweite = sqlite3.connect(pfad)
        zweite.text_factory = bytes
        try:
            return [zweite.execute(f"SELECT * FROM {t} ORDER BY id").fetchall()
                    for t in ("zeitplan_richter", "zeitplan_eintrag")] + [
                zweite.execute("SELECT zeitplan_start, dk_mindestabstand FROM veranstaltung").fetchall()]
        finally:
            zweite.close()
    return roh


@pytest.mark.parametrize("schaden", _SCHAEDEN)
def test_beschaedigter_zeitplan_haelt_nichts_anderes_auf(qtbot, termin, monkeypatch, schaden):
    """Der Termin geht auf, jede Ansicht ist mit Strg+Tab erreichbar, und im Zeitplan steht, was nicht lesbar ist
    und was hilft; geschrieben wird nichts."""
    conn, pfad = termin
    roh = _beschaedigen(conn, pfad, _SCHAEDEN[schaden])
    vorher = roh()
    fehler = meldungen_sammeln(monkeypatch, "critical")
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    qtbot.waitExposed(fenster)
    start = fenster.rahmen.aktueller_schluessel()
    besucht = [start]
    while True:
        fenster.rahmen.weiter(1)
        if fenster.rahmen.aktueller_schluessel() in besucht:
            break
        besucht.append(fenster.rahmen.aktueller_schluessel())
    assert "zeitplan" in besucht and len(besucht) > 8 and fenster.rahmen.aktueller_schluessel() == start

    assert fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    texte = " ".join(x.text() for x in tab._scroll.widget().findChildren(QLabel) if x.isVisible())
    assert "Der Zeitplan dieses Termins ist beschädigt und lässt sich nicht anzeigen." in texte
    assert tab._schaeden[0] in texte and "Datensicherung" in texte
    assert not tab.export_btn.isEnabled() and not tab.richter_hinzufuegen_btn.isEnabled()
    assert tab.verteilen_btn.isEnabled() == (schaden in ("Dauer", "Team"))
    assert ("Automatisch verteilen" in texte) == tab.verteilen_btn.isEnabled()
    assert tab.zeitplan_start.isEnabled() == tab.mindestabstand.isEnabled() == tab.verteilen_btn.isEnabled()
    tab.zeitplan_start.editingFinished.emit()
    tab._rueckgaengig_ausfuehren()
    tab.aktualisieren()
    assert roh() == vorher and fehler == []


def test_beschaedigten_zeitplan_neu_verteilen_und_zurueck(qtbot, termin, monkeypatch):
    """Erst die ausdrückliche Verteilung ersetzt den beschädigten Plan, und auch sie lässt sich zurücknehmen."""
    conn, pfad = termin
    roh = _beschaedigen(conn, pfad, _SCHAEDEN["Team"])
    vorher = roh()
    tab = _zeitplan_tab(qtbot, conn)
    gezeigt = verteilen_dialog_bestaetigen(monkeypatch)
    meldungen_sammeln(monkeypatch, "information")
    tab.verteilen_btn.click()
    assert "ERSETZT" in gezeigt[0].warnung.text()
    assert tab._schaeden == [] and tab.export_btn.isEnabled() and len(tab._listen) == 1
    tab._rueckgaengig_ausfuehren()
    assert roh() == vorher and tab._schaeden


def test_unlesbare_zeiten_bekommen_einen_standard_und_einen_hinweis(qtbot, termin, monkeypatch):
    conn, pfad = termin
    roh = _beschaedigen(conn, pfad, "UPDATE veranstaltung SET zeitplan_start = X'FF', dk_mindestabstand = 'viel'",
                        "UPDATE zeitplan_eintrag SET fest_um = 'mittags' WHERE typ = 'pause'")
    vorher = roh()
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    qtbot.waitExposed(tab)
    assert len(tab._listen) == 1 and not tab.ruhig_hinweis.isHidden()
    text = tab.ruhig_hinweis.text()
    assert "Die Startzeit ist nicht lesbar, gerechnet wird ab 09:00 Uhr." in text
    assert "Der Mindestabstand ist nicht lesbar, es gelten 10 Minuten." in text
    assert "die feste Uhrzeit der Pause ist nicht lesbar" in text
    assert tab.zeitplan_start.text() == "09:00"
    tab.zeitplan_start.editingFinished.emit()
    assert roh() == vorher
    tab.zeitplan_start.setText("10:00")
    tab._start_speichern()
    assert "Startzeit" not in tab.ruhig_hinweis.text()


def test_unlesbare_startzeit_gilt_ueberall_als_neun_uhr(qtbot, termin, monkeypatch):
    """Verteilen und PDF fragen nicht erst nach einer Uhrzeit, sagen aber, womit gerechnet wird; die Datei behält
    ihren Wert, bis jemand „Startzeit speichern“ drückt oder selbst eine Zeit eintippt."""
    conn, pfad = termin
    _beschaedigen(conn, pfad, "UPDATE veranstaltung SET zeitplan_start = 'neun'")
    satz = "Die Startzeit ist nicht lesbar, gerechnet wird ab 09:00 Uhr."
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    meldungen = meldungen_sammeln(monkeypatch, "information")
    tab = _zeitplan_tab(qtbot, conn)
    verteilen_dialog_bestaetigen(monkeypatch)
    tab.verteilen_btn.click()
    assert warnungen == [] and len(meldungen) == 1 and meldungen[0].endswith("\n\n" + satz)
    exporte = []
    monkeypatch.setattr("desktop_gemeinsam._pdf_exportieren", lambda *a, **k: exporte.append(k["hinweis"]))
    tab.export_btn.click()
    assert exporte == [satz] and warnungen == []

    def gespeichert():
        return conn.execute("SELECT zeitplan_start FROM veranstaltung").fetchall()[0]["zeitplan_start"]
    assert gespeichert() == "neun"
    tab._start_speichern()
    assert gespeichert() == "09:00" and tab.ruhig_hinweis.isHidden()
    tab.export_btn.click()
    assert exporte == [satz, None]


@pytest.mark.parametrize("abstand", ["99999999999", "3000000000", "-5"])
def test_unmoeglicher_mindestabstand(qtbot, termin, abstand):
    """Vollständig eingeplant rechnet schon der Überblick mit dem Mindestabstand."""
    conn, pfad = termin
    roh = _beschaedigen(conn, pfad, f"UPDATE veranstaltung SET dk_mindestabstand = '{abstand}'")
    vorher = roh()
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    assert fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    assert tab.mindestabstand.value() == 10
    assert tab.ruhig_hinweis.text() == "Der Mindestabstand ist nicht lesbar, es gelten 10 Minuten."
    assert roh() == vorher


def test_eintraege_ohne_richter_verteilen_und_zurueck(qtbot, termin, monkeypatch):
    """Beschädigter Rest eines nicht vorhandenen Richters: Der Plan bleibt sichtbar, der Rest wird genannt."""
    conn, pfad = termin
    conn.execute("PRAGMA foreign_keys = OFF")
    roh = _beschaedigen(conn, pfad, "UPDATE zeitplan_eintrag SET richter_id = 77, startversatz = 'abc' "
                                    "WHERE typ = 'pause'")
    conn.execute("PRAGMA foreign_keys = ON")
    vorher = roh()
    tab = _zeitplan_tab(qtbot, conn)
    assert tab._schaeden == [] and len(tab._listen) == 1
    assert tab.ruhig_hinweis.text() == "1 Eintrag gehört zu keinem Richter und wird nicht angezeigt."
    assert roh() == vorher
    gezeigt = verteilen_dialog_bestaetigen(monkeypatch)
    meldungen_sammeln(monkeypatch, "information")
    tab.verteilen_btn.click()
    assert "ERSETZT" in gezeigt[0].warnung.text()
    assert tab.ruhig_hinweis.isHidden() and len(roh()[1]) == 1
    tab._rueckgaengig_ausfuehren()
    assert roh() == vorher and tab.fuss.meldung() == "Rückgängig gemacht: Automatisch verteilen."


def test_zu_grosse_reihenfolge_gilt_als_schaden(qtbot, termin, monkeypatch):
    """„Pause danach“ und „Pause bei allen Richtern“ liefen sonst über die Grenze der Datenbank."""
    conn, pfad = termin
    _beschaedigen(conn, pfad, "UPDATE zeitplan_eintrag SET reihenfolge = 9223372036854775807 WHERE typ = 'pause'")
    tab = _zeitplan_tab(qtbot, conn)
    assert tab._schaeden == ["Bei „Anna“, Eintrag 2: die Reihenfolge ist nicht lesbar."]
    verteilen_dialog_bestaetigen(monkeypatch)
    meldungen_sammeln(monkeypatch, "information")
    tab.verteilen_btn.click()
    assert tab._schaeden == []
    add_zeitplan_pause_bei_allen(conn, "09:00", 10, "Kaffee", fest=True)


def test_mindestabstand_bei_ganz_gesperrter_datei(qtbot, termin, monkeypatch):
    """Lässt sich die Datei auch nicht lesen, kommt eine Meldung, das Feld zeigt den alten Wert, und danach
    speichert es wieder."""
    conn, pfad = termin
    _beschaedigen(conn, pfad, "UPDATE veranstaltung SET dk_mindestabstand = '15'")
    tab = _zeitplan_tab(qtbot, conn)
    fehler = []
    monkeypatch.setattr("desktop_zeitplan._db_fehler_anzeigen", lambda *a: fehler.append(a[1]))
    conn.execute("PRAGMA busy_timeout = 50")
    zweite = sqlite3.connect(pfad, isolation_level=None)
    try:
        zweite.execute("BEGIN EXCLUSIVE")
        tab.mindestabstand.setValue(33)
        assert len(fehler) == 1 and tab.mindestabstand.value() == 15 and not tab.mindestabstand.signalsBlocked()
    finally:
        zweite.execute("ROLLBACK")
        zweite.close()
    tab.mindestabstand.setValue(33)
    assert conn.execute("SELECT dk_mindestabstand FROM veranstaltung").fetchall()[0]["dk_mindestabstand"] == "33"


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_alle_hinweise_zugleich_lassen_platz(qtbot, termin, darstellung_speicher, stufe):
    """Freitag, Überschneidung und gleiche Namen auf einmal, bei normaler Schrift auch noch unlesbare Zeiten und eine
    doppelt eingeplante Prüfung: Das Fenster bleibt bei 1280 x 720, und die Fußleiste ist ganz zu sehen. (Bei „Sehr
    groß“ reicht der Platz dafür nicht, dann rollt die Ansicht.)"""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    unlesbar = {"zeitplan_start": "neun", "dk_mindestabstand": "viel"} if stufe == "normal" else {}
    set_veranstaltung(conn, verein="V", datum="2027-11-12", **unlesbar)
    art = "ED" if stufe == "normal" else "DK"
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"F{nr}", startnummer=nr, art=art,
                            **({"disziplin": None} if art == "DK" else {}))
    for name, disziplin in (("Anna Muster", "Flächensuche"),
                            ("anna muster", "Flächensuche" if stufe == "normal" else "Trümmerfeld")):
        richter = add_zeitplan_richter(conn, name)
        add_zeitplan_pruefungsblock(conn, richter, art, 1, disziplin, 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1280, 720)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    hinweise = (tab.freitag_hinweis, tab.konflikt_hinweis, tab.ruhig_hinweis)
    assert all(h.isVisible() for h in hinweise)
    qtbot.wait(50)
    if os.environ.get("ZIEL"):
        fenster.grab().save(f"{os.environ['ZIEL']}/hinweise_{stufe}.png")
    assert (fenster.width(), fenster.height()) == (1280, 720)
    unten = tab.fuss.mapTo(fenster, tab.fuss.rect().bottomLeft()).y()
    assert unten < fenster.height()
    for h in hinweise:
        assert h.text_label.height() >= h.text_label.heightForWidth(h.text_label.width())


def test_pdf_aus_beschaedigtem_zeitplan_meldet_es(qtbot, termin, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QWidget

    from desktop_gemeinsam import _Ablageort, _zeitplan_pdf_exportieren

    conn, pfad = termin
    _beschaedigen(conn, pfad, _SCHAEDEN["Team"])
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    eltern = QWidget()
    qtbot.addWidget(eltern)
    _zeitplan_pdf_exportieren(eltern, conn, _Ablageort(str(tmp_path)), QLabel())
    assert len(warnungen) == 1 and "beschädigt, deshalb entsteht kein PDF" in warnungen[0]
