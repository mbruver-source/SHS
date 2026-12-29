"""GUI-Tests: Reiter Zeitplan und Verteilung.

Fixtures und Hilfen stehen in gui_hilfen.py (Aufteilung von test_app_gui.py, 11.11.2026)."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QMessageBox, QPushButton
from app import HauptFenster
from db import (
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    get_veranstaltung,
    set_veranstaltung,
)
from desktop_zeitplan import ZeitplanTab
from db import ALLE_DISZIPLINEN
from desktop_gemeinsam import symbol
from gui_hilfen import *  # noqa: F401,F403


def test_pause_bei_allen_meldet_abweichende_uhrzeit(qtbot, termin, monkeypatch):
    """UX-Nachtest 03.10.2026, N3: weicht die Uhrzeit ab, sagt es eine Meldung. Seit dem
    UX-Test 03.11.2026 (X1) bekommt ein Richter, der vorher fertig ist, keine Pause - die
    Meldung nennt das."""
    conn, _pfad = termin
    _teilnehmer_anlegen(conn, art="ED", stufe=1, disziplin="Trümmerfeld")
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="09:00")
    richter = add_zeitplan_richter(conn, "Anna")
    add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Trümmerfeld", 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)

    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(30, "Mittag", uhrzeit="12:00"))
    meldungen = meldungen_sammeln(monkeypatch, "information")
    tab._pause_hinzufuegen(richter)
    # UX-Test 12/2026, G5: nicht nur „Keine Pause eingefügt“, sondern dass das in Ordnung ist und was später zu tun ist.
    assert meldungen == [
        "Keine Pause eingefügt, und das ist in Ordnung: Der Plan ist schon um 09:10 Uhr zu Ende, ihr braucht um 12:00 Uhr "
        "keine Pause.\n\nWird der Plan später länger, füge sie im Kopf einer Spalte mit „Pause…“ ein (bei wenig Platz "
        "unter „Mehr“) und setze dort den Haken „Bei allen Richtern einfügen, um“."]
    assert tab.status_label.text() == "Keine Pause eingefügt."

    # Ein zweiter Richter, dessen Plan um 12:00 noch läuft: gemischte Meldung.
    zweiter = add_zeitplan_richter(conn, "Bernd")
    add_zeitplan_pruefungsblock(conn, zweiter, "ED", 1, "Trümmerfeld", 200)  # 09:00-12:20
    meldungen.clear()
    tab._pause_hinzufuegen(zweiter)
    assert "Anna: keine Pause, schon um 09:10 Uhr fertig" in meldungen[0]
    assert "Bernd: 12:20 Uhr, weil „Trümmer LK 1“ bis dahin läuft" in meldungen[0]


def test_pause_nach_startzeit_eingabe_geht_nicht_verloren(qtbot, conn, monkeypatch):
    """Abschluss-QS 15.10.2026 (K-1): Startzeit tippen und direkt „Pause hinzufügen…“ - der
    verzögerte Neuaufbau wartet auf den Dialog, und die Pause landet hinter der markierten
    Zeile."""
    from PySide6.QtWidgets import QApplication

    from db import add_zeitplan_richter, list_zeitplan_eintraege

    richter_id = add_zeitplan_richter(conn, "R1")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    aufgebaut = []
    original = tab.aktualisieren
    monkeypatch.setattr(tab, "aktualisieren", lambda: (aufgebaut.append(True), original())[1])
    # Fokuswechsel durch den Klick: modaler Dialog offen -> noch kein Neuaufbau.
    modal = [object()]
    monkeypatch.setattr(QApplication, "activeModalWidget", lambda: modal[0])
    tab.zeitplan_start.setText("10:00")
    tab.zeitplan_start.editingFinished.emit()
    qtbot.wait(150)
    assert aufgebaut == []
    modal[0] = None
    qtbot.waitUntil(lambda: aufgebaut == [True], timeout=WARTEZEIT_MS)

    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(15, "Pause"))
    tab._pause_hinzufuegen(richter_id, None)
    assert [e["typ"] for e in list_zeitplan_eintraege(conn, richter_id)] == ["pause"]


def test_zeitplan_eintrag_bearbeiten_ohne_blockplan(qtbot, conn, monkeypatch):
    """OFFEN.md B4 (19.10.2026): Bearbeiten liest den Eintrag direkt, statt den ganzen
    Blockplan zu berechnen; der Pausen-Dialog bekommt Dauer und Bezeichnung. Nur eine Pause ohne feste
    Uhrzeit braucht ihn, für ihren jetzigen Beginn (UX-Test 12/2026)."""
    from PySide6.QtWidgets import QListWidgetItem

    from db import add_zeitplan_pause, add_zeitplan_pruefungsblock, add_zeitplan_richter, zeitplan_eintrag
    from desktop_zeitplan import _BlockListe

    richter_id = add_zeitplan_richter(conn, "R1")
    block_id = add_zeitplan_pruefungsblock(conn, richter_id, "ED", 1, "Trümmerfeld", 7)
    pause_id = add_zeitplan_pause(conn, richter_id, 20, "Mittag")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)

    def _kein_blockplan(*_a, **_k):
        raise AssertionError("Blockplan beim Bearbeiten berechnet")

    monkeypatch.setattr(tab, "aktualisieren", lambda: None)
    vorbelegung = {}
    attrappe = _pause_dialog_attrappe(25, "Mittagspause")

    def _pause_dialog(*a, **k):
        vorbelegung.update(k)
        return attrappe(*a, **k)

    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog)
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getInt", lambda *a, **k: (9, True))

    def _liste_mit(eintrag_id):
        liste = _BlockListe()
        qtbot.addWidget(liste)
        item = QListWidgetItem("x")
        item.setData(Qt.UserRole, eintrag_id)
        liste.addItem(item)
        liste.setCurrentItem(item)
        return liste

    tab._eintrag_bearbeiten(_liste_mit(pause_id))
    assert vorbelegung == {"dauer_minuten": 20, "bezeichnung": "Mittag", "beginn": "09:00"}
    pause = zeitplan_eintrag(conn, pause_id)
    assert (pause["dauer_minuten"], pause["bezeichnung"]) == (25, "Mittagspause")

    monkeypatch.setattr("desktop_zeitplan.berechne_zeitplan_bloecke", _kein_blockplan)

    tab._eintrag_bearbeiten(_liste_mit(block_id))
    assert zeitplan_eintrag(conn, block_id)["dauer_minuten"] == 9


def test_feste_pause_ueber_dialog_und_beim_verteilen(qtbot, termin, monkeypatch):
    """R-B20 (Marco 05.11.2026): „genau“ im Pause-Dialog und im Verteilen-Dialog legt die
    Pause mit fester Uhrzeit an; die Liste nennt sie, und beim Neu-Verteilen ist „genau“
    wieder angehakt."""
    from db import list_zeitplan_eintraege, list_zeitplan_richter
    from desktop_dialoge import VerteilenDialog

    conn, pfad = termin
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    richter_id = add_zeitplan_richter(conn)
    add_zeitplan_pruefungsblock(conn, richter_id, art="ED", stufe=1, disziplin="Flächensuche", dauer_minuten=10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    meldungen_sammeln(monkeypatch, "information")

    # Pause-Dialog: Block 09:00-09:30; „genau“ um 09:25 - der Block lief schon 25 Minuten,
    # die Pause folgt danach, aber mit fester Uhrzeit gespeichert.
    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(10, "Kaffee", uhrzeit="09:25", genau=True))
    tab._pause_hinzufuegen(richter_id)
    pause = list_zeitplan_eintraege(conn, richter_id)[-1]
    assert (pause["bezeichnung"], pause["fest_um"]) == ("Kaffee", "09:25")
    from PySide6.QtWidgets import QListWidget

    texte = [liste.item(i).text() for liste in tab.findChildren(QListWidget) for i in range(liste.count())]
    assert any("(geplant 09:25, beginnt 09:30)" in t for t in texte)

    # Verteilen mit „genau“: die Mittagspause bekommt die feste Uhrzeit ...
    gezeigt = []

    def _exec(dialog):
        gezeigt.append(dialog)
        dialog.mit_pause.setChecked(True)
        dialog.uhrzeit.setText("09:05")
        dialog.pause_genau.setChecked(True)
        return QDialog.Accepted

    monkeypatch.setattr(VerteilenDialog, "exec", _exec)
    tab._automatisch_verteilen()
    pausen = [e for r in list_zeitplan_richter(conn) for e in list_zeitplan_eintraege(conn, r["id"])
              if e["typ"] == "pause"]
    assert [(p["bezeichnung"], p["fest_um"]) for p in pausen] == [("Mittagspause", "09:05")]
    # ... und beim nächsten Verteilen ist „genau“ vorbelegt.
    monkeypatch.setattr(VerteilenDialog, "exec", lambda dialog: gezeigt.append(dialog) or QDialog.Rejected)
    tab._automatisch_verteilen()
    assert gezeigt[-1].pause_genau.isChecked() and gezeigt[-1].pause_fest()


def test_pause_dialog_beim_bearbeiten_ohne_felder_fuer_alle(qtbot):
    """OFFEN.md B4: Beim Bearbeiten legt der Dialog „Bei allen Richtern“/Uhrzeit nicht an."""
    from PySide6.QtWidgets import QCheckBox

    from desktop_dialoge import PauseDialog

    bearbeiten = PauseDialog(None, dauer_minuten=20, bezeichnung="Mittag")
    qtbot.addWidget(bearbeiten)
    assert bearbeiten.fuer_alle is None and bearbeiten.uhrzeit is None
    assert bearbeiten.findChildren(QCheckBox) == []
    bearbeiten._pruefen_und_akzeptieren()
    assert bearbeiten.result() == QDialog.Accepted
    assert bearbeiten.werte() == {"dauer_minuten": 20, "bezeichnung": "Mittag"}

    neu = PauseDialog(None, neu=True)
    qtbot.addWidget(neu)
    assert neu.fuer_alle is not None and len(neu.findChildren(QCheckBox)) == 2
    # R-B20: „genau“ nur zusammen mit „bei allen Richtern“
    assert not neu.genau.isEnabled()
    neu.fuer_alle.setChecked(True)
    assert neu.genau.isEnabled()


def test_zeitplan_startzeit_enter_verlassen_und_vereinheitlicht(qtbot, conn, monkeypatch):
    """Teil 4 Nr. 3 und 6: Enter bzw. Verlassen des Feldes speichert, „9:5“ wird „09:05“;
    eine ungültige Eingabe verhindert PDF und Verteilen."""
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.zeitplan_start.setText("9:5")
    qtbot.keyClick(tab.zeitplan_start, Qt.Key_Return)
    assert get_veranstaltung(conn)["zeitplan_start"] == "09:05" and tab.zeitplan_start.text() == "09:05"

    tab.zeitplan_start.setText("10:30")
    tab.zeitplan_start.editingFinished.emit()
    assert get_veranstaltung(conn)["zeitplan_start"] == "10:30"

    # Verifikation A14: bei gedrückter Maustaste (Fokuswechsel durch Klick) erst nach dem
    # Loslassen neu aufbauen, sonst wäre der geklickte Knopf schon gelöscht.
    aufgebaut = []
    monkeypatch.setattr(tab, "aktualisieren", lambda: aufgebaut.append(True))
    gedrueckt = [Qt.LeftButton, Qt.NoButton]
    monkeypatch.setattr("app.QApplication.mouseButtons", lambda: gedrueckt.pop(0) if len(gedrueckt) > 1 else gedrueckt[0])
    tab.zeitplan_start.setText("11:00")
    tab.zeitplan_start.editingFinished.emit()
    assert aufgebaut == [] and get_veranstaltung(conn)["zeitplan_start"] == "11:00"
    qtbot.waitUntil(lambda: aufgebaut == [True], timeout=WARTEZEIT_MS)
    monkeypatch.undo()

    tab.zeitplan_start.setText("25:99")
    tab.zeitplan_start.editingFinished.emit()  # still: nichts gespeichert, wieder die geltende Zeit
    assert get_veranstaltung(conn)["zeitplan_start"] == tab.zeitplan_start.text() == "11:00"
    warnungen = meldungen_sammeln(monkeypatch, "warning", merke="titel")
    ueberall_ersetzen(monkeypatch, "_zeitplan_pdf_exportieren", lambda *a: pytest.fail("kein PDF erwartet"))
    tab._pdf_exportieren()  # der Klick, mit dem das Feld verlassen wurde
    tab.zeitplan_start.setText("25:99")
    tab._automatisch_verteilen()
    assert warnungen == ["Ungültige Uhrzeit", "Ungültige Uhrzeit"]


def test_zeitplan_schreibfehler_beim_anzeigen_und_startzeit(qtbot, conn, monkeypatch):
    """Desktop-Prüfung 14.10.2026, Teil 4 Nr. 4: Richter-Übernahme beim ersten Anzeigen und
    „Startzeit speichern“ melden Schreibfehler statt des allgemeinen Fehlerfensters."""
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", wertungsrichter_1="Anna")
    meldungen = []
    ueberall_ersetzen(monkeypatch, "_db_fehler_anzeigen", lambda parent, exc, *a: meldungen.append(str(exc)))
    monkeypatch.setattr("desktop_zeitplan.zeitplan_richter_aus_veranstaltung_anlegen", _schreibfehler)
    ueberall_ersetzen(monkeypatch, "_aktualisiere_veranstaltung_feld", _schreibfehler)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.zeitplan_start.setText("10:00")
    tab._start_speichern()

    assert meldungen == ["attempt to write a readonly database"] * 2
    assert tab.status_label.text() != "Zeitplan-Startzeit gespeichert."


@pytest.mark.parametrize("datum, start, erwartet", [
    ("2027-01-08", "09:00", True),    # Freitag, neue PO
    ("2027-01-08", "11:59", True),
    ("2027-01-08", "12:00", False),
    ("2027-01-09", "09:00", False),   # Samstag
    ("2026-12-25", "09:00", False),   # Freitag, alte PO
    ("", "09:00", False),             # ohne Datum
    ("8.1.27", "09:00", True),        # Altform früher Versionen (Funktionstest 16.12.2026, N1)
])
def test_zeitplan_freitag_hinweis_vor_zwoelf_uhr(qtbot, conn, datum, start, erwartet):
    """Neue PO 8.2 (Marco 15.12.2026): Freitagsprüfung nicht vor 12:00 - Hinweis, keine Sperre."""
    set_veranstaltung(conn, verein="V", datum=datum, zeitplan_start=start)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    assert tab.freitag_hinweis.isHidden() is not erwartet
    assert tab.freitag_hinweis.text() == "Freitagsprüfung: Beginn laut Prüfungsordnung frühestens 12:00 Uhr."


def test_zeitplan_freitag_hinweis_folgt_der_startzeit(qtbot, conn):
    set_veranstaltung(conn, verein="V", datum="2027-01-08", zeitplan_start="09:00")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    assert tab.freitag_hinweis.isVisible()
    tab.zeitplan_start.setText("12:30")
    tab._start_speichern()
    assert tab.freitag_hinweis.isHidden()
    tab.zeitplan_start.setText("10:00")
    tab._start_speichern()
    assert tab.freitag_hinweis.isVisible()


def test_zeitplan_kopf_in_zwei_zeilen(qtbot, conn):
    """Marco 05.11.2026 (nach 1.0.56): Die Kopfzeile des Zeitplans war bei Schrift „Sehr groß“
    breiter als ein 1536-px-Bildschirm. Die Knöpfe stehen in einer eigenen Zeile, seit der neuen Oberfläche
    neben dem Titel über den Einstellungen."""
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1290, 640)  # Platz neben der Seitenleiste bei 1536 px; schmaler bricht die Zeile um
    tab.show()
    qtbot.waitExposed(tab)

    def mitte(widget):
        return widget.mapTo(tab, widget.rect().center()).y()

    assert mitte(tab.verteilen_btn) + tab.verteilen_btn.height() // 2 < mitte(tab.zeitplan_start)
    # Einstellungen in einer Zeile (die Felder sind unterschiedlich hoch, daher die Mitte)
    assert abs(mitte(tab.zeitplan_start) - mitte(tab.mindestabstand)) <= 3


def test_zeitplan_uebernimmt_richter_einmalig(qtbot, termin):
    """UX-Test 02.10.2026, U8: Beim Öffnen des Termins erscheinen die Richter aus den
    Veranstaltungsdaten als Spalten; bewusst gelöschte Richter tauchen nicht wieder auf."""
    from db import list_zeitplan_richter, loesche_zeitplan_richter

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14",
                      wertungsrichter_1="Anna Richter", wertungsrichter_2="Bernd Berger")

    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    # Bloßes Öffnen des Termins verändert die Datei nicht.
    assert list_zeitplan_richter(conn) == []

    fenster.rahmen.oeffnen("zeitplan")
    assert [r["name"] for r in list_zeitplan_richter(conn)] == ["Anna Richter", "Bernd Berger"]

    for richter in list_zeitplan_richter(conn):
        loesche_zeitplan_richter(conn, richter["id"])
    fenster.rahmen.oeffnen("teilnehmer")
    fenster.rahmen.oeffnen("zeitplan")
    assert list_zeitplan_richter(conn) == []


def test_zeitplan_markiert_ueberschneidungen(qtbot, termin):
    """UX-Test 02.10.2026, U2b: betroffene Zeilen rot mit Warndreieck und Tooltip, Seitenleiste
    zeigt einen Warnbereich je Team; der Mindestabstand ist einstellbar und gespeichert."""
    from PySide6.QtWidgets import QListWidget

    conn, pfad = termin
    _dk_parallel_termin(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    tab.aktualisieren()

    # Nur die aktuellen Spalten (ältere warten nach dem Neuaufbau noch auf deleteLater).
    spalten = [tab._spalten_layout.itemAt(i).widget() for i in range(tab._spalten_layout.count())]
    listen = [lw for spalte in spalten if spalte is not None for lw in spalte.findChildren(QListWidget)]
    zeilen = [lw.item(i) for lw in listen for i in range(lw.count())]
    warnsymbol = symbol("alert-triangle", "fehler").cacheKey()
    markiert = [z for z in zeilen if z.icon().cacheKey() == warnsymbol]
    teilnehmer = [z for z in markiert if not z.font().bold()]
    assert len(teilnehmer) == 6
    assert "gleichzeitig" in teilnehmer[0].toolTip()
    # Verifikation U9: auch die Blockköpfe der betroffenen Blöcke sind markiert.
    assert sum(1 for z in markiert if z.font().bold()) == 3
    seitenleiste = tab._offene_starts_label.text()
    assert "Überschneidungen (2 Team(s))" in seitenleiste
    assert "Nr. 1 Muster" in seitenleiste

    tab.mindestabstand.setValue(25)
    assert get_veranstaltung(conn)["dk_mindestabstand"] == "25"


@pytest.mark.parametrize("datum, erwartet_markiert", [("2026-12-31", 0), ("2027-01-01", 2)])
def test_zeitplan_markiert_beide_einzelstarts_desselben_hundes_ab_neuer_po(qtbot, conn, datum, erwartet_markiert):
    """QS-Befund 15.12.2026: Ab der neuen PO überschneiden sich auch zwei Einzeldisziplin-Starts
    desselben Hundes. Die beiden Zeilen gehören zu verschiedenen Teilnehmer-Einträgen; beide
    werden rot markiert und nennen im Tooltip den jeweils anderen Start."""
    from PySide6.QtWidgets import QListWidget

    set_veranstaltung(conn, verein="V", datum=datum, zeitplan_start="09:00")
    _teilnehmer_anlegen(conn, disziplin="Trümmerfeld", startnummer=1)
    _teilnehmer_anlegen(conn, disziplin="Flächensuche", startnummer=2)
    erster = add_zeitplan_richter(conn, "Anna")
    zweiter = add_zeitplan_richter(conn, "Bernd")
    add_zeitplan_pruefungsblock(conn, erster, "ED", 1, "Trümmerfeld", 10)
    add_zeitplan_pruefungsblock(conn, zweiter, "ED", 1, "Flächensuche", 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()

    spalten = [tab._spalten_layout.itemAt(i).widget() for i in range(tab._spalten_layout.count())]
    listen = [lw for spalte in spalten if spalte is not None for lw in spalte.findChildren(QListWidget)]
    zeilen = [lw.item(i) for lw in listen for i in range(lw.count())]
    warnsymbol = symbol("alert-triangle", "fehler").cacheKey()
    markiert = [z for z in zeilen if z.icon().cacheKey() == warnsymbol and not z.font().bold()]
    assert len(markiert) == erwartet_markiert
    tooltips = sorted(z.toolTip() for z in markiert)
    if erwartet_markiert:
        assert "auch bei Anna (Trümmerfeld)" in tooltips[0] + tooltips[1]
        assert "auch bei Bernd (Flächensuche)" in tooltips[0] + tooltips[1]


@pytest.mark.parametrize("datum", ["2026-12-12", "2027-01-09"])
def test_zeitplan_markiert_hundefuehrer_mit_zwei_hunden(qtbot, conn, datum):
    """Funktionstest 12/2026, F3: derselbe Hundeführer mit zwei Hunden gleichzeitig bei zwei Richtern - nach alter
    und neuer PO beide Zeilen rot, der Tooltip nennt den anderen Hund, die Seitenleiste den gleichen Hundeführer."""
    from PySide6.QtWidgets import QListWidget

    set_veranstaltung(conn, verein="V", datum=datum, zeitplan_start="09:00")
    _teilnehmer_anlegen(conn, nachname="Achter", vorname="Anna", rufname_hund="Arko", chip_nr="999000000000001",
                        disziplin="Trümmerfeld", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Achter", vorname="Anna", rufname_hund="Bonny", chip_nr="999000000000002",
                        disziplin="Flächensuche", startnummer=2)
    add_zeitplan_pruefungsblock(conn, add_zeitplan_richter(conn, "Anna"), "ED", 1, "Trümmerfeld", 10)
    add_zeitplan_pruefungsblock(conn, add_zeitplan_richter(conn, "Bernd"), "ED", 1, "Flächensuche", 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()

    spalten = [tab._spalten_layout.itemAt(i).widget() for i in range(tab._spalten_layout.count())]
    listen = [lw for spalte in spalten if spalte is not None for lw in spalte.findChildren(QListWidget)]
    zeilen = [lw.item(i) for lw in listen for i in range(lw.count())]
    warnsymbol = symbol("alert-triangle", "fehler").cacheKey()
    markiert = [z for z in zeilen if z.icon().cacheKey() == warnsymbol and not z.font().bold()]
    assert len(markiert) == 2
    tooltips = " ".join(z.toolTip() for z in markiert)
    assert "Hundeführer gleichzeitig" in tooltips
    assert "mit Bonny bei Bernd (Flächensuche)" in tooltips
    assert "mit Arko bei Anna (Trümmerfeld)" in tooltips
    seitenleiste = tab._offene_starts_label.text()
    assert "Überschneidungen (1 Team(s) bzw. Hundeführer)" in seitenleiste
    assert "Nr. 2, gleicher Hundeführer" in seitenleiste


def test_zeitplan_pdf_fragt_bei_ueberschneidungen(qtbot, termin, monkeypatch):
    """UX-Test 02.10.2026, U2b: vor dem Zeitplan-PDF eine Rückfrage, wenn Teams doppelt
    eingeplant sind; bei "Nein" wird nichts gespeichert."""
    conn, pfad = termin
    _dk_parallel_termin(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)

    fragen = []
    monkeypatch.setattr("desktop_gemeinsam.QMessageBox.question", lambda *a, **k: fragen.append(a[2]) or QMessageBox.No)
    dialoge = []
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", lambda *a, **k: dialoge.append(a) or ("", ""))

    fenster.zeitplan_tab._pdf_exportieren()

    assert len(fragen) == 1 and "Überschneidung" in fragen[0]
    assert dialoge == []


def test_zeitplan_blockkoepfe_und_warnung_nur_mit_plan(qtbot, termin, monkeypatch):
    """UX-Test 02.10.2026, U9: Blockköpfe mit Teilnehmerzahl über den eingerückten Teams;
    "Automatisch verteilen" fragt nur nach, wenn schon ein Plan existiert."""
    from PySide6.QtWidgets import QListWidget

    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="A", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="B", startnummer=2)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab

    # UX-Test 2026-11, T1: Die Warnung steht jetzt im Dialog „Automatisch verteilen“.
    dialoge = verteilen_dialog_bestaetigen(monkeypatch)
    meldungen_sammeln(monkeypatch, "information")
    tab._automatisch_verteilen()
    assert "ERSETZT" not in dialoge[-1].warnung.text()  # leerer Plan: keine Warnung
    tab._automatisch_verteilen()
    assert "ERSETZT" in dialoge[-1].warnung.text()  # jetzt gibt es einen Plan, der ersetzt würde

    spalten = [tab._spalten_layout.itemAt(i).widget() for i in range(tab._spalten_layout.count())]
    liste = next(lw for sp in spalten if sp is not None for lw in sp.findChildren(QListWidget))
    texte = [liste.item(i).text() for i in range(liste.count())]
    assert texte[0].startswith("Fläche LK 1  (2 Teilnehmer")
    assert liste.item(0).icon().cacheKey() == symbol("chevron-right", "TEXT_GEDAEMPFT").cacheKey()
    assert liste.item(0).font().bold()
    assert texte[1].lstrip().startswith("09:00") and "Nr. 1" in texte[1]


def test_verteilen_bestaetigung_zaehlt_pruefungen_und_teilnehmer(qtbot, termin, monkeypatch):
    """Nachtest 2, N10: Der Dreikampf zählt als eine Prüfung, jeder Teilnehmer einmal - vorher
    „4 Prüfung(en) mit 7 Start(s)“ bei 2 Prüfungen und 3 Teilnehmern."""
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Ed", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Dk1", startnummer=2, art="DK", disziplin=None)
    _teilnehmer_anlegen(conn, nachname="Dk2", startnummer=3, art="DK", disziplin=None)
    add_zeitplan_richter(conn)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    verteilen_dialog_bestaetigen(monkeypatch)
    meldungen = meldungen_sammeln(monkeypatch, "information")
    fenster.zeitplan_tab._automatisch_verteilen()
    assert meldungen[-1].startswith("Alle 2 Prüfungen mit 3 Teilnehmern sind eingeplant"), meldungen


def test_verteilen_bestaetigt_und_plant_mittagspause_ein(qtbot, termin, monkeypatch):
    """UX-Test 2026-11, T1: Nach dem Verteilen steht ausdrücklich „keine Überschneidungen“;
    die Mittagspause aus dem Dialog landet bei allen Richtern und ist beim Neu-Verteilen
    vorbelegt; „Abbrechen“ ändert nichts."""
    from db import berechne_zeitplan_bloecke, list_zeitplan_eintraege, list_zeitplan_richter
    from desktop_zeitplan import MITTAGSPAUSE

    conn, pfad = termin
    for nr in range(1, 13):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab

    dialoge = verteilen_dialog_bestaetigen(monkeypatch, pause=("10:00", 30), genau=False)
    meldungen = meldungen_sammeln(monkeypatch, "information")
    tab._automatisch_verteilen()
    assert meldungen[-1].startswith("Die Prüfung mit 12 Teilnehmern ist eingeplant, und es gibt keine Überschneidungen.")
    # Um 10:00 läuft noch der Block - die Meldung nennt die tatsächliche Zeit (Abschluss-QS B11, K2).
    assert "Die Pause beginnt nicht überall um 10:00:\n\nRichter 1: 11:00 Uhr" in meldungen[-1]
    assert len(dialoge) == 1
    pausen = [b for spur in berechne_zeitplan_bloecke(conn) for b in spur["bloecke"] if b["typ"] == "pause"]
    assert [(p["bezeichnung"], p["dauer_minuten"]) for p in pausen] == [(MITTAGSPAUSE, 30)]

    # Neu verteilen: die Mittagspause ist vorbelegt (bleibt erhalten).
    vorbelegt = []
    monkeypatch.setattr("desktop_dialoge.VerteilenDialog.exec", lambda d: vorbelegt.append(
        (d.mit_pause.isChecked(), d.uhrzeit.text(), d.dauer_minuten.value())) or QDialog.Accepted)
    tab._automatisch_verteilen()
    assert vorbelegt == [(True, "10:00", 30)]  # Wunschzeit, nicht die tatsächliche Startzeit

    # Nach einem Neustart (neuer Reiter): Beginn und Dauer aus dem Plan.
    from desktop_zeitplan import ZeitplanTab

    frisch = ZeitplanTab(conn)
    qtbot.addWidget(frisch)
    pausen_start = next(b["start"].strftime("%H:%M") for spur in berechne_zeitplan_bloecke(conn)
                        for b in spur["bloecke"] if b["typ"] == "pause")
    assert frisch._mittagspause_vorschlag() == (pausen_start, 30) and pausen_start >= "10:00"
    pausen = [b for spur in berechne_zeitplan_bloecke(conn) for b in spur["bloecke"] if b["typ"] == "pause"]
    assert len(pausen) == 1

    # Abbrechen: Plan bleibt.
    vorher = [(e["id"]) for r in list_zeitplan_richter(conn) for e in list_zeitplan_eintraege(conn, r["id"])]
    verteilen_dialog_bestaetigen(monkeypatch, abbrechen=True)
    tab._automatisch_verteilen()
    assert [(e["id"]) for r in list_zeitplan_richter(conn) for e in list_zeitplan_eintraege(conn, r["id"])] == vorher


def test_verteilen_meldet_offene_starts(qtbot, termin, monkeypatch):
    """UX-Test 2026-11, T1: Bleibt etwas uneingeplant, sagt die Bestätigung das (Warnung)."""
    import desktop_zeitplan

    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="A", startnummer=1)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    verteilen_dialog_bestaetigen(monkeypatch)
    monkeypatch.setattr(desktop_zeitplan, "zeitplan_gruppen_status",
                        lambda c: [{"eingeplant": False, "art": "ED", "stufe": 1, "disziplin": "Flächensuche", "anzahl": 1,
                                    "bloecke": []}])
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab._automatisch_verteilen()
    assert warnungen == ["1 Prüfung noch nicht (ganz) eingeplant (siehe „Offene Starts“)."]

    # Überschneidungen werden genannt; eine Mittagspause nach Planende wird nicht eingefügt.
    monkeypatch.setattr(desktop_zeitplan, "zeitplan_gruppen_status",
                        lambda c: [{"eingeplant": True, "art": "ED", "stufe": 1, "disziplin": "Flächensuche", "anzahl": 1,
                                    "bloecke": []}])
    monkeypatch.setattr(tab, "aktualisieren", lambda: None)  # Seitenleiste braucht volle Konflikt-Daten
    monkeypatch.setattr(desktop_zeitplan, "zeitplan_ueberschneidungen",
                        lambda c: [{"teilnehmer": {"id": 1}}, {"teilnehmer": {"id": 1}}])
    verteilen_dialog_bestaetigen(monkeypatch, pause=("18:00", 30))
    tab._automatisch_verteilen()
    assert warnungen[-1].startswith("Überschneidungen bei 1 Team(s) – rot markiert")
    assert "Keine Pause eingefügt, und das ist in Ordnung: Der Plan ist schon um 09:10 Uhr zu Ende" in warnungen[-1]

    # Ist ein Hundeführer mit zwei Hunden dabei, nennt die Meldung ihn mit (Verifikation 16.12.2026).
    monkeypatch.setattr(desktop_zeitplan, "zeitplan_ueberschneidungen",
                        lambda c: [{"teilnehmer": {"id": 1}, "hundefuehrer": True},
                                   {"teilnehmer": {"id": 2}, "hundefuehrer": True}])
    verteilen_dialog_bestaetigen(monkeypatch)
    tab._automatisch_verteilen()
    assert warnungen[-1].startswith("Überschneidungen bei 2 Team(s) bzw. Hundeführer – rot markiert")


def test_verteilen_nennt_tatsaechliche_pausenzeit_und_braucht_teilnehmer(qtbot, termin, monkeypatch):
    """Abschluss-QS B11, K2: Läuft um die Wunschzeit noch ein Block, nennt die Bestätigung die
    tatsächliche Startzeit der Mittagspause. K3: Ohne Teilnehmer gibt es nichts zu verteilen."""
    from db import berechne_zeitplan_bloecke

    conn, pfad = termin
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    dialoge = verteilen_dialog_bestaetigen(monkeypatch, pause=("09:10", 30), genau=False)
    meldungen = meldungen_sammeln(monkeypatch, "information")
    tab._automatisch_verteilen()
    assert meldungen == ["Noch keine Teilnehmer – nichts zu verteilen."] and dialoge == []

    for nr in range(1, 7):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    tab._automatisch_verteilen()
    beginn = next(b["start"].strftime("%H:%M") for spur in berechne_zeitplan_bloecke(conn)
                  for b in spur["bloecke"] if b["typ"] == "pause")
    assert beginn > "09:10"
    assert "Die Pause beginnt nicht überall um 09:10" in meldungen[-1]
    assert f"{beginn} Uhr" in meldungen[-1]

    # Beginnt die Pause überall zur Wunschzeit, steht die kurze Erfolgsmeldung da.
    verteilen_dialog_bestaetigen(monkeypatch, pause=("09:00", 30))
    tab._automatisch_verteilen()
    assert meldungen[-1].endswith("\n\nMittagspause (30 Min.) um 09:00 Uhr bei 1 Richter(n) eingeplant.")


@pytest.mark.parametrize("datum, start, verstoss", [
    ("2027-01-08", "09:00", True),    # Freitag, neue PO, vor 12:00
    ("2027-01-08", "12:00", False),   # Freitag ab 12:00
    ("2027-01-09", "09:00", False),   # Samstag
    ("2026-12-25", "09:00", False),   # Freitag, alte PO
])
def test_verteilen_meldet_freitag_vor_zwoelf_uhr(qtbot, termin, monkeypatch, datum, start, verstoss):
    """UX-Test 2026-12, A3 (Marco 16.12.2026): An einem Freitag nach der neuen PO plant
    „Automatisch verteilen…“ wie eingestellt (keine Anhebung), meldet bei Beginn vor 12:00 aber
    den Verstoß gegen PO 8.2 statt der reinen Erfolgsmeldung."""
    from db import berechne_zeitplan_bloecke

    conn, pfad = termin
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    set_veranstaltung(conn, verein="V", datum=datum, zeitplan_start=start)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    verteilen_dialog_bestaetigen(monkeypatch)
    infos = meldungen_sammeln(monkeypatch, "information")
    warnungen = meldungen_sammeln(monkeypatch, "warning")
    tab._automatisch_verteilen()
    erster = min(b["start"] for spur in berechne_zeitplan_bloecke(conn) for b in spur["bloecke"])
    assert erster.strftime("%H:%M") == start  # keine automatische Anhebung
    if verstoss:
        assert infos == [] and len(warnungen) == 1
        assert warnungen[0] == (
            "Die Prüfung mit 3 Teilnehmern ist eingeplant, und es gibt keine Überschneidungen.\n"
            "Freitagsprüfung: Der Plan beginnt um 09:00 Uhr, laut Prüfungsordnung (PO 8.2) frühestens "
            "um 12:00 Uhr. Bitte die Startzeit oben ändern und neu verteilen.")
        assert tab.status_label.text() == "Zeitplan erstellt – Freitagsprüfung beginnt vor 12:00 Uhr (Hinweis oben)."
    else:
        assert warnungen == [] and len(infos) == 1 and "Freitag" not in infos[0]


def test_verteilen_belegt_nicht_eingefuegte_mittagspause_vor(qtbot, termin, monkeypatch):
    """UX-Test 2026-12, B11 (Entscheidung B5 vom 04.11.2026): Endet der Plan vor der gewählten
    Mittagspause, wird sie nirgends eingefügt - beim nächsten „Automatisch verteilen…“ sind
    Haken, Uhrzeit, Dauer und „genau“ trotzdem wie zuletzt gewählt vorbelegt. Ohne Pause im
    letzten Lauf bleibt der Haken leer."""
    conn, pfad = termin
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    meldungen_sammeln(monkeypatch, "information")
    meldungen_sammeln(monkeypatch, "warning")

    def _exec_mit_genau(dialog):
        dialog.mit_pause.setChecked(True)
        dialog.uhrzeit.setText("12:00")
        dialog.dauer_minuten.setValue(45)
        dialog.pause_genau.setChecked(True)
        return QDialog.Accepted

    monkeypatch.setattr("desktop_dialoge.VerteilenDialog.exec", _exec_mit_genau)
    tab._automatisch_verteilen()  # Plan ist um 12:00 längst zu Ende: keine Pause eingefügt
    assert tab._mittagspause_im_plan() is None

    vorbelegt = []
    monkeypatch.setattr("desktop_dialoge.VerteilenDialog.exec", lambda d: vorbelegt.append(
        (d.mit_pause.isChecked(), d.uhrzeit.text(), d.dauer_minuten.value(), d.pause_genau.isChecked()))
        or QDialog.Accepted)
    tab._automatisch_verteilen()
    assert vorbelegt == [(True, "12:00", 45, True)]

    # Dieser zweite Lauf übernahm die vorbelegte Pause - sie bleibt beim dritten vorbelegt.
    tab._automatisch_verteilen()
    assert vorbelegt[-1] == (True, "12:00", 45, True)

    # Ohne Pause verteilt: danach ist der Haken leer.
    verteilen_dialog_bestaetigen(monkeypatch)
    tab._automatisch_verteilen()
    monkeypatch.setattr("desktop_dialoge.VerteilenDialog.exec", lambda d: vorbelegt.append(
        (d.mit_pause.isChecked(), d.uhrzeit.text(), d.dauer_minuten.value(), d.pause_genau.isChecked()))
        or QDialog.Accepted)
    tab._automatisch_verteilen()
    assert vorbelegt[-1] == (False, "12:00", 45, True)  # eine neue Mittagspause beginnt genau (25.12.2026)


def test_pause_bei_allen_hinweis_und_titel(qtbot, termin, monkeypatch):
    """Abschluss-QS B11: der gemeinsame Hinweis für beide Pausen-Wege; der Titel der Meldung
    bei „Pause bei allen Richtern“ bleibt „Pause eingefügt“ bzw. „Keine Pause eingefügt“."""
    import desktop_zeitplan
    from desktop_zeitplan import _pause_bei_allen_hinweis

    assert _pause_bei_allen_hinweis([], "12:00") == (0, "")
    def richter(name, beginn, planende="14:00"):
        return {"richter_name": name, "beginn": beginn, "planende": planende, "unterbricht": None, "davor": {
            "typ": "pruefung", "art": "ED", "stufe": 3, "disziplin": "Trümmerfeld", "bezeichnung": None}}

    assert _pause_bei_allen_hinweis([richter("A", "12:00"), richter("B", "12:00")], "12:00") == (2, "")
    anzahl, text = _pause_bei_allen_hinweis(
        [richter("A", "12:30"), richter("", None, "11:00"), richter("C", None, None), richter("D", "11:50")], "12:00")
    assert (anzahl, text.splitlines()[2:]) == (2, [
        "A: 12:30 Uhr, weil „Trümmer LK 3“ bis dahin läuft", "Richter: keine Pause, schon um 11:00 Uhr fertig",
        "C: keine Pause, noch nichts im Plan", "D: 11:50 Uhr, direkt nach dem Block davor"])
    assert _pause_bei_allen_hinweis([richter("A", None, "11:00")], "12:00")[1].startswith("Keine Pause eingefügt, und das")
    assert _pause_bei_allen_hinweis([richter("A", None, None)], "12:00") == (
        0, "Keine Pause eingefügt: Im Plan steht noch keine Prüfung.")

    conn, pfad = termin
    richter_id = add_zeitplan_richter(conn)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.zeitplan_tab
    titel = meldungen_sammeln(monkeypatch, "information", merke="titel")

    class _Dialog:
        def __init__(self, *a, **k):
            self.fuer_alle = type("C", (), {"isChecked": lambda s: True})()
            self.uhrzeit = type("T", (), {"text": lambda s: "12:00"})()
            self.genau = type("C", (), {"isChecked": lambda s: False})()

        def werte(self):
            return {"dauer_minuten": 30}

    monkeypatch.setattr(desktop_zeitplan, "PauseDialog", _Dialog)
    monkeypatch.setattr(desktop_zeitplan, "_ausfuehren", lambda d: QDialog.Accepted)
    for antwort, erwartet in ((None, "Keine Pause eingefügt"), ("12:30", "Pause eingefügt")):
        monkeypatch.setattr(desktop_zeitplan, "pausen_vorschau", lambda *a, _b=antwort, **k: [richter("A", _b)])
        tab._pause_hinzufuegen(richter_id)
        assert titel[-1] == erwartet


def test_zeitplan_richter_anlegen_umbenennen_verschieben_ueber_knoepfe(qtbot, conn, monkeypatch):
    """Abdeckung 01.11.2026 (B10): Richter anlegen, umbenennen (auch Abbrechen und leerer
    Name) und nach links/rechts verschieben über die Knöpfe; Datenbank und Spalten folgen."""
    tab = _zeitplan_tab(qtbot, conn)
    assert _zeitplan_titel(tab) == []

    # Nachtest 2 (N7): „Richter hinzufügen“ fragt den Namen ab - leer ergibt „Richter N“,
    # Abbrechen legt keinen an.
    namen = [("", True), ("  ", True), ("Herr Braun", False)]
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: namen.pop(0))
    _knopf(tab, "Richter hinzufügen").click()
    _knopf(tab, "Richter hinzufügen").click()
    _knopf(tab, "Richter hinzufügen").click()
    assert _richter_namen(conn) == ["Richter 1", "Richter 2"]
    assert _zeitplan_titel(tab) == ["Richter 1", "Richter 2"]

    vorbelegt = []
    antworten = [("  Frau Weber  ", True), ("Anders", False), ("   ", True)]

    def _text(*_a, text="", **_k):
        vorbelegt.append(text)
        return antworten.pop(0)

    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", _text)
    _knopf(_zeitplan_spalte(tab, "Richter 1"), "Umbenennen…").click()
    assert _richter_namen(conn) == ["Frau Weber", "Richter 2"]
    assert _zeitplan_titel(tab) == ["Frau Weber", "Richter 2"]
    _knopf(_zeitplan_spalte(tab, "Frau Weber"), "Umbenennen…").click()  # Abbrechen
    _knopf(_zeitplan_spalte(tab, "Frau Weber"), "Umbenennen…").click()  # nur Leerzeichen
    assert _richter_namen(conn) == ["Frau Weber", "Richter 2"]
    assert vorbelegt == ["Richter 1", "Frau Weber", "Frau Weber"] and antworten == []

    _symbolknopf(_zeitplan_spalte(tab, "Frau Weber"), "Spalte nach rechts verschieben").click()
    assert _richter_namen(conn) == ["Richter 2", "Frau Weber"]
    assert _zeitplan_titel(tab) == ["Richter 2", "Frau Weber"]
    _symbolknopf(_zeitplan_spalte(tab, "Frau Weber"), "Spalte nach rechts verschieben").click()  # schon ganz rechts
    assert _zeitplan_titel(tab) == ["Richter 2", "Frau Weber"]
    _symbolknopf(_zeitplan_spalte(tab, "Frau Weber"), "Spalte nach links verschieben").click()
    assert _richter_namen(conn) == ["Frau Weber", "Richter 2"]
    assert _zeitplan_titel(tab) == ["Frau Weber", "Richter 2"]


def test_richter_hinzufuegen_uebernimmt_den_eingegebenen_namen(qtbot, conn, monkeypatch):
    """Nachtest 2, N7 (Verifikation B15): ein eingegebener Name landet ohne Leerzeichen am
    Rand in der Datenbank und als Spaltentitel."""
    tab = _zeitplan_tab(qtbot, conn)
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: (" Frau Lang ", True))
    _knopf(tab, "Richter hinzufügen").click()
    assert _richter_namen(conn) == ["Frau Lang"]
    assert _zeitplan_titel(tab) == ["Frau Lang"]


def test_zeitplan_richter_loeschen_nur_nach_rueckfrage(qtbot, conn, monkeypatch):
    """Abdeckung 01.11.2026 (B10): „Richter löschen“ fragt mit Vorgabe „Nein“; bei „Nein“
    bleibt alles, bei „Ja“ verschwinden Richter, Spalte und seine Einträge."""
    from db import list_zeitplan_eintraege

    r1 = add_zeitplan_richter(conn, "R1")
    r2 = add_zeitplan_richter(conn, "R2")
    add_zeitplan_pruefungsblock(conn, r1, "ED", 1, "Flächensuche", 10)
    add_zeitplan_pruefungsblock(conn, r2, "ED", 2, "Flächensuche", 10)
    tab = _zeitplan_tab(qtbot, conn)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, QMessageBox.Yes, merke="text_vorgabe")

    _knopf(_zeitplan_spalte(tab, "R1"), "Richter löschen").click()
    assert _richter_namen(conn) == ["R1", "R2"] and _zeitplan_titel(tab) == ["R1", "R2"]
    assert len(list_zeitplan_eintraege(conn, r1)) == 1

    _knopf(_zeitplan_spalte(tab, "R1"), "Richter löschen").click()
    assert _richter_namen(conn) == ["R2"] and _zeitplan_titel(tab) == ["R2"]
    assert conn.execute("SELECT COUNT(*) FROM zeitplan_eintrag WHERE richter_id = ?", (r1,)).fetchone()[0] == 0
    assert len(list_zeitplan_eintraege(conn, r2)) == 1
    assert len(fragen) == 2
    assert all("„R1“" in text and vorgabe == QMessageBox.No for text, vorgabe in fragen)


def test_zeitplan_pruefungsblock_hinzufuegen_mit_echtem_dialog(qtbot, conn, monkeypatch):
    """Abdeckung 01.11.2026 (B10): „Prüfungsblock hinzufügen…“ baut den echten Dialog mit
    der Standard-Prüfungsdauer auf, legt den Block mit den gewählten Werten an und zeigt
    ihn samt Teilnehmer; Abbrechen legt nichts an."""
    from db import list_zeitplan_eintraege
    from desktop_dialoge import PruefungsblockDialog

    r1 = add_zeitplan_richter(conn, "R1")
    _teilnehmer_anlegen(conn, stufe=2, nachname="Blockmann")
    tab = _zeitplan_tab(qtbot, conn)
    tab.standard_dauer.setValue(7)
    vorgaben = []

    def _ausfuellen(dialog):
        vorgaben.append(dialog.dauer_minuten.value())
        dialog.art.setCurrentText("ED")
        dialog.stufe.setCurrentText("2")
        dialog.disziplin.setCurrentText("Flächensuche")
        dialog.dauer_minuten.setValue(12)
        return QDialog.Accepted

    monkeypatch.setattr(PruefungsblockDialog, "exec", _ausfuellen)
    _knopf(_zeitplan_spalte(tab, "R1"), "Prüfungsblock hinzufügen…").click()

    assert vorgaben == [7]
    eintraege = list_zeitplan_eintraege(conn, r1)
    assert [(e["typ"], e["art"], e["stufe"], e["disziplin"], e["dauer_minuten"]) for e in eintraege] == [
        ("pruefung", "ED", 2, "Flächensuche", 12)
    ]
    liste = _zeitplan_liste(_zeitplan_spalte(tab, "R1"))
    texte = [liste.item(i).text() for i in range(liste.count())]
    assert len(texte) == 2
    assert texte[0].startswith("Fläche LK 2  (1 Teilnehmer")
    assert "Blockmann" in texte[1]

    monkeypatch.setattr(PruefungsblockDialog, "exec", lambda _dialog: QDialog.Rejected)
    _knopf(_zeitplan_spalte(tab, "R1"), "Prüfungsblock hinzufügen…").click()
    assert len(list_zeitplan_eintraege(conn, r1)) == 1


def test_zeitplan_eintrag_verschieben_bearbeiten_entfernen_ueber_knoepfe(qtbot, conn, monkeypatch):
    """Abdeckung 01.11.2026 (B10): Hoch/Runter (auch am Rand), Bearbeiten von Pause und
    Prüfungsblock (jeweils auch Abbrechen) und Entfernen über die Knöpfe der Fußleiste; ohne
    markierte Zeile kommt ein Hinweis bzw. passiert nichts. „Entfernen“ fragt nach (Vorgabe
    „Nein“, Marcos Entscheidung 01.11.2026)."""
    from db import add_zeitplan_pause, list_zeitplan_eintraege, zeitplan_eintrag
    from desktop_dialoge import PauseDialog

    r1 = add_zeitplan_richter(conn, "R1")
    block = add_zeitplan_pruefungsblock(conn, r1, "ED", 1, "Flächensuche", 10)
    pause = add_zeitplan_pause(conn, r1, 20, "Mittag")
    _teilnehmer_anlegen(conn)
    tab = _zeitplan_tab(qtbot, conn)

    def _reihenfolge():
        return [e["id"] for e in list_zeitplan_eintraege(conn, r1)]

    def _spalte():
        return _zeitplan_spalte(tab, "R1")

    def _markieren(eintrag_id):
        liste = _zeitplan_liste(_spalte())
        zeile = next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id)
        liste.setCurrentRow(zeile)

    def _markiert():
        item = _zeitplan_liste(_spalte()).currentItem()
        return item.data(Qt.UserRole) if item is not None else None

    # Ohne markierte Zeile.
    hinweise = meldungen_sammeln(monkeypatch, "information", merke="titel")
    assert _markiert() is None
    for text in ("Hoch", "Runter", "Bearbeiten…", "Entfernen"):
        _knopf(tab, text).click()
    assert hinweise == ["Kein Eintrag ausgewählt"] * 2
    assert _reihenfolge() == [block, pause]

    # Hoch/Runter: die Pause bleibt nach dem Neuaufbau markiert.
    _markieren(pause)
    _knopf(tab, "Hoch").click()
    assert _reihenfolge() == [pause, block] and _markiert() == pause
    assert not _knopf(tab, "Hoch").isEnabled()  # schon ganz oben
    tab._eintrag_verschieben(_zeitplan_liste(_spalte()), -1)
    assert _reihenfolge() == [pause, block] and _markiert() == pause
    _knopf(tab, "Runter").click()
    assert _reihenfolge() == [block, pause] and _markiert() == pause

    # Pause bearbeiten (echter Dialog): leere Bezeichnung wird „Pause“; Abbrechen ändert nichts.
    vorbelegung = []

    def _pause_ausfuellen(dialog):
        vorbelegung.append((dialog.dauer_minuten.value(), dialog.bezeichnung.text()))
        dialog.dauer_minuten.setValue(30)
        dialog.bezeichnung.setText("")
        return QDialog.Accepted

    monkeypatch.setattr(PauseDialog, "exec", _pause_ausfuellen)
    _knopf(tab, "Bearbeiten…").click()
    assert vorbelegung == [(20, "Mittag")]
    eintrag = zeitplan_eintrag(conn, pause)
    assert (eintrag["dauer_minuten"], eintrag["bezeichnung"]) == (30, "Pause")
    assert _markiert() == pause
    monkeypatch.setattr(PauseDialog, "exec", lambda _dialog: QDialog.Rejected)
    _knopf(tab, "Bearbeiten…").click()
    assert zeitplan_eintrag(conn, pause)["dauer_minuten"] == 30

    # Prüfungsblock bearbeiten: neue Dauer je Teilnehmer; Abbrechen ändert nichts.
    abfragen = []
    antworten = [(25, True), (99, False)]

    def _zahl(*_a, value=None, **_k):
        abfragen.append(value)
        return antworten.pop(0)

    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getInt", _zahl)
    _markieren(block)
    _knopf(tab, "Bearbeiten…").click()
    assert zeitplan_eintrag(conn, block)["dauer_minuten"] == 25 and _markiert() == block
    _knopf(tab, "Bearbeiten…").click()
    assert zeitplan_eintrag(conn, block)["dauer_minuten"] == 25
    assert abfragen == [10, 25]

    # Entfernen fragt nach; „Nein“ (die Vorgabe) lässt alles stehen.
    fragen = []

    def _antwort(antwort):
        def frage(*args, **_k):
            fragen.append((args[1], args[2], args[4]))
            return antwort
        monkeypatch.setattr("app.QMessageBox.question", frage)

    _markieren(pause)
    _antwort(QMessageBox.No)
    _knopf(tab, "Entfernen").click()
    assert _reihenfolge() == [block, pause]
    titel, text, vorgabe = fragen[0]
    assert titel == "Eintrag entfernen" and "Pause: Pause" in text and vorgabe == QMessageBox.No
    # „Ja“: die Pause verschwindet aus Datenbank und Liste, danach ist nichts markiert.
    _markieren(pause)
    _antwort(QMessageBox.Yes)
    _knopf(tab, "Entfernen").click()
    assert _reihenfolge() == [block]
    liste = _zeitplan_liste(_spalte())
    assert all("Pause" not in liste.item(i).text() for i in range(liste.count()))
    assert _markiert() is None
    assert hinweise == ["Kein Eintrag ausgewählt"] * 2


@pytest.mark.parametrize("db_funktion, aktion", _zeitplan_aktionen(), ids=[f for f, _ in _zeitplan_aktionen()])
def test_zeitplan_aktion_meldet_datenbankfehler(qtbot, conn, monkeypatch, db_funktion, aktion):
    """Abdeckung 01.11.2026 (B10): Scheitert eine Zeitplan-Aktion an der Datenbank (z. B.
    gesperrte Datei), erscheint „Datenbankfehler“, der Reiter baut nicht neu auf und der
    gespeicherte Stand bleibt unverändert."""
    import sqlite3

    from db import list_zeitplan_eintraege
    from desktop_dialoge import PruefungsblockDialog

    r1 = add_zeitplan_richter(conn, "R1")
    block = add_zeitplan_pruefungsblock(conn, r1, "ED", 1, "Flächensuche", 10)
    tab = _zeitplan_tab(qtbot, conn)
    liste = _zeitplan_liste(_zeitplan_spalte(tab, "R1"))
    liste.setCurrentRow(0)
    assert liste.currentItem().data(Qt.UserRole) == block

    def _gesperrt(*_a, **_k):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(f"desktop_zeitplan.{db_funktion}", _gesperrt)
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: ("Neu", True))
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getInt", lambda *a, **k: (5, True))
    monkeypatch.setattr(PruefungsblockDialog, "exec", lambda _dialog: QDialog.Accepted)
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)
    aufgebaut = []
    monkeypatch.setattr(tab, "aktualisieren", lambda: aufgebaut.append(True))
    fehler = meldungen_sammeln(monkeypatch, "critical", merke="titel")

    aktion(tab, r1, liste)

    assert fehler == ["Datenbankfehler"] and aufgebaut == []
    monkeypatch.undo()
    assert _richter_namen(conn) == ["R1"]
    eintraege = list_zeitplan_eintraege(conn, r1)
    assert [(e["id"], e["dauer_minuten"]) for e in eintraege] == [(block, 10)]


def test_pruefungsblock_dialog_werte_ok_und_abbrechen(qtbot):
    """Abdeckung 01.11.2026 (B10): PruefungsblockDialog übernimmt die Standarddauer, liefert
    die gewählten Werte (Leistungsklasse als Zahl) und begrenzt die Dauer auf 1-240 Min.
    Eine eigene Prüfung hat er nicht - „OK“ nimmt immer an, „Abbrechen“ lehnt ab."""
    from desktop_dialoge import PruefungsblockDialog

    dialog = PruefungsblockDialog(None, standard_dauer_minuten=7)
    qtbot.addWidget(dialog)
    assert dialog.windowTitle() == "Prüfungsblock hinzufügen"
    assert [dialog.art.itemText(i) for i in range(dialog.art.count())] == ["ED", "DK"]
    assert [dialog.disziplin.itemText(i) for i in range(dialog.disziplin.count())] == list(ALLE_DISZIPLINEN)
    assert dialog.werte() == {"art": "ED", "stufe": 1, "disziplin": ALLE_DISZIPLINEN[0], "dauer_minuten": 7}

    dialog.art.setCurrentText("DK")
    dialog.stufe.setCurrentText("3")
    dialog.disziplin.setCurrentText(ALLE_DISZIPLINEN[-1])
    dialog.dauer_minuten.setValue(0)
    assert dialog.dauer_minuten.value() == 1
    dialog.dauer_minuten.setValue(500)
    assert dialog.dauer_minuten.value() == 240
    _dialog_knopf(dialog, QDialogButtonBox.Ok).click()
    assert dialog.result() == QDialog.Accepted
    assert dialog.werte() == {"art": "DK", "stufe": 3, "disziplin": ALLE_DISZIPLINEN[-1], "dauer_minuten": 240}

    abbrechen = PruefungsblockDialog(None)
    qtbot.addWidget(abbrechen)
    assert abbrechen.werte()["dauer_minuten"] == 10
    _dialog_knopf(abbrechen, QDialogButtonBox.Cancel).click()
    assert abbrechen.result() == QDialog.Rejected


def test_zeitplan_bloecke_lassen_sich_ziehen(qtbot, conn):
    """Marco 10.11.2026: Ziehen mit der Maus ordnet Blöcke um (wie „Hoch“/„Runter“)."""
    from db import add_zeitplan_pruefungsblock, add_zeitplan_richter, list_zeitplan_eintraege

    _teilnehmer_anlegen(conn, nachname="A", disziplin="Trümmerfeld", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="B", disziplin="Flächensuche", startnummer=2)
    _teilnehmer_anlegen(conn, nachname="C", disziplin="Behältnisstrecke", startnummer=3)
    richter = add_zeitplan_richter(conn, "Erika")
    ids = [add_zeitplan_pruefungsblock(conn, richter, "ED", 1, d, 10)
           for d in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke")]
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab._eintrag_ziehen(richter, ids[0], ids[2])  # erster Block an die Stelle des letzten
    assert [e["id"] for e in list_zeitplan_eintraege(conn, richter)] == [ids[1], ids[2], ids[0]]
    tab._eintrag_ziehen(richter, ids[0], ids[1])  # zurück nach vorn
    assert [e["id"] for e in list_zeitplan_eintraege(conn, richter)] == [ids[0], ids[1], ids[2]]
    tab._eintrag_ziehen(richter, ids[1], ids[1])  # auf sich selbst: nichts
    assert [e["id"] for e in list_zeitplan_eintraege(conn, richter)] == ids


def test_richtername_mit_und_zeichen_wird_kein_tastenkuerzel(qtbot, conn):
    """Durchsicht 28.11.2026: Der Titel der Richterspalte ist ein QGroupBox; ein „&“ im Namen würde dort zum
    Tastenkürzel und verschwände aus der Anzeige."""
    from PySide6.QtGui import QKeySequence
    from PySide6.QtWidgets import QGroupBox

    add_zeitplan_richter(conn, "Meier & Söhne")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    boxen = [b for b in tab._scroll.widget().findChildren(QGroupBox) if b.title().startswith("Meier")]
    assert [b.title() for b in boxen] == ["Meier && Söhne"]
    assert QKeySequence.mnemonic(boxen[0].title()).isEmpty()


def test_richterspalten_nutzen_den_freien_platz(qtbot, conn):
    """Persona Heinz (21.11.2026): Mit der breiteren Schrift brachen die Blockköpfe in 300 px
    breiten Spalten um, obwohl daneben Platz frei war. Bei zwei Richtern wachsen die Spalten jetzt
    (höchstens _RICHTER_SPALTE_MAX), bei vielen Richtern bleibt die Mindestbreite."""
    from PySide6.QtWidgets import QGroupBox

    from desktop_zeitplan import _RICHTER_SPALTE_MAX

    add_zeitplan_richter(conn, "Anna")
    add_zeitplan_richter(conn, "Bernd")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1400, 700)
    tab.show()
    qtbot.waitExposed(tab)
    spalten = [b for b in tab._scroll.widget().findChildren(QGroupBox) if b.title() in ("Anna", "Bernd")]
    assert len(spalten) == 2
    for spalte in spalten:
        assert 300 < spalte.width() <= _RICHTER_SPALTE_MAX

    # Viele Richter: Mindestbreite (300 px, mehr nur, wenn die Knöpfe sonst abgeschnitten wären), seitlich blättern.
    for name in ("Carla", "Dora", "Emil", "Fritz"):
        add_zeitplan_richter(conn, name)
    tab.aktualisieren()
    # Warten, bis das Layout fertig ist (feste 50 ms waren unter Last zu kurz, Durchsicht 28.11.2026, B7).
    qtbot.waitUntil(
        lambda: len([b for b in tab._scroll.widget().findChildren(QGroupBox) if b.isVisible()]) == 6
        and tab._scroll.horizontalScrollBar().maximum() > 0, timeout=5000)
    spalten = [b for b in tab._scroll.widget().findChildren(QGroupBox) if b.isVisible()]
    assert len(spalten) == 6
    assert all(spalte.width() == spalte.minimumWidth() >= 300 for spalte in spalten)
    assert all(spalte.width() == 300 or spalte.minimumSizeHint().width() > 300 for spalte in spalten)
    assert all(k.width() >= k.sizeHint().width() for spalte in spalten for k in spalte.findChildren(QPushButton))
    assert tab._scroll.horizontalScrollBar().maximum() > 0


def test_richterspalte_gross_anzeigen_und_zurueck(qtbot, conn, monkeypatch):
    """Marco 21.11.2026: „Groß anzeigen“ zeigt nur die gewählte Richter-Spalte über die ganze
    Breite (zum Ansehen und Einrichten, gerade bei großer Schrift oder vielen Richtern);
    „Alle Richter zeigen“ führt zurück. Wird der Richter gelöscht, sind wieder alle Spalten da."""
    from PySide6.QtWidgets import QApplication, QGroupBox, QPushButton

    from db import loesche_zeitplan_richter
    from desktop_zeitplan import _RICHTER_SPALTE_MAX

    anna = add_zeitplan_richter(conn, "Anna")
    add_zeitplan_richter(conn, "Bernd")
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1400, 700)
    tab.show()
    qtbot.waitExposed(tab)

    def spalten():
        return [b for b in tab._scroll.widget().findChildren(QGroupBox) if b.isVisible()]

    def gross_knoepfe():
        return [k for k in tab._scroll.widget().findChildren(QPushButton, "grossAnzeigenButton") if k.isVisible()]

    assert [k.text() for k in gross_knoepfe()] == ["Groß anzeigen", "Groß anzeigen"]
    gross_knoepfe()[0].click()
    qtbot.wait(50)
    assert [s.title() for s in spalten()] == ["Anna"]
    assert spalten()[0].width() > _RICHTER_SPALTE_MAX  # ganze Breite
    assert [k.text() for k in gross_knoepfe()] == ["Alle Richter zeigen"]
    # Spalten-Pfeile sind in der Großansicht ausgeblendet; der Fokus bleibt auf dem Umschaltknopf.
    pfeile = [k for k in spalten()[0].findChildren(QPushButton)
              if k.accessibleName().startswith("Spalte nach") and k.isVisible()]
    assert pfeile == []
    assert QApplication.focusWidget() is gross_knoepfe()[0]

    gross_knoepfe()[0].click()
    qtbot.wait(50)
    assert sorted(s.title() for s in spalten()) == ["Anna", "Bernd"]
    assert QApplication.focusWidget() is gross_knoepfe()[0]  # wieder auf Annas Knopf

    # Kein Knopf erscheint beim Neuaufbau als eigenes Fenster (Verifikation 21.11.2026).
    tab.aktualisieren()
    qtbot.wait(50)
    assert [w for w in QApplication.topLevelWidgets() if isinstance(w, QPushButton) and w.isVisible()] == []

    # „Richter hinzufügen“ in der Großansicht zeigt wieder alle Spalten (sonst bliebe der neue unsichtbar).
    tab._gross_anzeigen(anna)
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: ("Clara", True))
    tab._richter_hinzufuegen()
    qtbot.wait(50)
    assert sorted(s.title() for s in spalten()) == ["Anna", "Bernd", "Clara"]

    tab._gross_anzeigen(anna)
    loesche_zeitplan_richter(conn, anna)
    tab.aktualisieren()
    qtbot.wait(50)
    assert sorted(s.title() for s in spalten()) == ["Bernd", "Clara"]
    assert tab._fokus_richter_id is None


# --- Neue Oberfläche (Umbau Dezember 2026) ------------------------------------------------------


@pytest.fixture
def zwei_spalten(qtbot, conn):
    """Zwei Richter mit je zwei Einträgen: Anna Block + Pause, Bernd zwei Blöcke. Liefert (tab, ids)."""
    from db import add_zeitplan_pause

    _teilnehmer_anlegen(conn, nachname="Muster", disziplin="Flächensuche", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Otto", disziplin="Trümmerfeld", startnummer=2)
    _teilnehmer_anlegen(conn, nachname="Quast", disziplin="Behältnisstrecke", startnummer=3)
    anna, bernd = add_zeitplan_richter(conn, "Anna"), add_zeitplan_richter(conn, "Bernd")
    ids = {
        "flaeche": add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Flächensuche", 10),
        "pause": add_zeitplan_pause(conn, anna, 20, "Mittag"),
        "truemmer": add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Trümmerfeld", 10),
        "behaeltnis": add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 10),
    }
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1200, 700)
    tab.show()
    qtbot.waitExposed(tab)
    return tab, ids


def _waehlen(tab, eintrag_id, zeile=0):
    """Wählt die `zeile`-te Listenzeile des Eintrags und liefert seine Liste."""
    for liste in tab._listen:
        treffer = [i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id]
        if treffer:
            liste.setCurrentRow(treffer[zeile])
            return liste
    raise AssertionError(eintrag_id)


def test_eine_auswahl_ueber_alle_spalten(zwei_spalten):
    """Die Knöpfe stehen einmal in der Fußleiste und gelten für den einen gewählten Block; was an seiner Stelle
    nicht geht, ist gesperrt statt ausgeblendet."""
    tab, ids = zwei_spalten
    assert not tab.fuss.aktionen.isVisible()
    assert tab.fuss.text_label.text().startswith("Block anklicken")

    links = _waehlen(tab, ids["flaeche"], zeile=1)  # Zeile eines Teams: gemeint ist der ganze Block
    assert tab.fuss.aktionen.isVisible()
    assert tab.fuss.text_label.text() == "Anna: Fläche LK 1 · 09:00–09:10 · 1 Teilnehmer"
    assert not tab.hoch_btn.isEnabled() and tab.runter_btn.isEnabled()

    rechts = _waehlen(tab, ids["behaeltnis"])
    assert links.selectedItems() == [] and links.gewaehlter_eintrag() is None
    assert tab._gewaehlte_liste() is rechts
    assert tab.fuss.text_label.text() == "Bernd: Behältnisse LK 1 · 09:10–09:20 · 1 Teilnehmer"
    assert tab.hoch_btn.isEnabled() and not tab.runter_btn.isEnabled()

    tab.hoch_btn.click()  # wirkt nur bei Bernd; unten stehen die neuen Zeiten
    assert tab._listen[1].eintrag_ids() == [ids["behaeltnis"], ids["truemmer"]]
    assert tab._listen[0].eintrag_ids() == [ids["flaeche"], ids["pause"]]
    assert tab.fuss.text_label.text() == "Bernd: Behältnisse LK 1 · 09:00–09:10 · 1 Teilnehmer"


def test_tastatur_bleibt_beim_block_wenn_der_knopf_gesperrt_wird(qtbot, zwei_spalten):
    """„Hoch“ mit der Leertaste bis ganz nach oben: Der Fokus darf nicht auf „Runter“ springen, die nächste
    Leertaste nähme den Schritt sonst zurück."""
    from PySide6.QtWidgets import QApplication

    tab, ids = zwei_spalten
    tab.activateWindow()
    _waehlen(tab, ids["behaeltnis"])
    tab.hoch_btn.setFocus()
    qtbot.keyClick(tab.hoch_btn, Qt.Key_Space)
    assert tab._listen[1].eintrag_ids()[0] == ids["behaeltnis"] and not tab.hoch_btn.isEnabled()
    assert QApplication.focusWidget() is tab.bearbeiten_btn

    # In der Liste: nach einem Neuaufbau steht die Tastatur wieder in derselben Spalte.
    tab._listen[1].setFocus()
    tab.aktualisieren()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[1], timeout=2000)


def test_rechtsklick_zeigt_die_knoepfe_des_blocks(qtbot, zwei_spalten, monkeypatch):
    """Rechtsklick wählt den Block und bietet dieselben Aktionen wie die Fußleiste; die Menütaste gilt für den
    gewählten Block. Auf der leeren Fläche erscheint nichts."""
    from PySide6.QtCore import QPoint
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QApplication

    tab, ids = zwei_spalten
    gezeigt = []
    monkeypatch.setattr(tab, "_block_menue_zeigen", gezeigt.append)
    tab.aktualisieren()  # Spalten mit dem ersetzten Menü verbinden
    liste = tab._listen[1]

    def rechtsklick(punkt, grund=QContextMenuEvent.Mouse):
        QApplication.sendEvent(liste.viewport(), QContextMenuEvent(grund, punkt, liste.viewport().mapToGlobal(punkt)))

    rechtsklick(QPoint(20, liste.viewport().height() - 3))
    rechtsklick(QPoint(20, 20), QContextMenuEvent.Keyboard)
    assert gezeigt == []  # leere Fläche bzw. noch nichts gewählt
    zeile = next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == ids["behaeltnis"])
    rechtsklick(liste.visualItemRect(liste.item(zeile)).center())
    assert len(gezeigt) == 1 and liste.gewaehlter_eintrag() == ids["behaeltnis"]
    rechtsklick(QPoint(20, 20), QContextMenuEvent.Keyboard)
    assert len(gezeigt) == 2 and liste.gewaehlter_eintrag() == ids["behaeltnis"]

    menue = tab._block_menue()
    assert [(a.text(), a.isEnabled()) for a in menue.actions()] == [
        ("Hoch", True), ("Runter", False), ("Zu Anna", True), ("Pause danach…", True), ("Bearbeiten…", True), ("Entfernen", True)]
    menue.actions()[0].trigger()
    assert tab._listen[1].eintrag_ids()[0] == ids["behaeltnis"]


def test_offenes_spaltenmenue_haelt_den_neuaufbau_auf(qtbot, zwei_spalten, monkeypatch):
    """Startzeit tippen und direkt „Mehr“ einer Spalte öffnen: Der aufgeschobene Neuaufbau löschte sonst den
    Knopf samt offenem Menü. Danach wirkt der Menüpunkt, und das Umbenennen baut die Spalte neu auf."""
    from PySide6.QtWidgets import QApplication

    from desktop_bausteine import MehrKnopf

    tab, _ids = zwei_spalten
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: ("Frau Lang", True))
    mehr = tab._listen[0].parentWidget().findChild(MehrKnopf)
    assert mehr.accessibleName() == "Mehr zu Anna"
    menue = mehr.menu()
    menue.popup(mehr.mapToGlobal(mehr.rect().bottomLeft()))
    vorher = tab._listen[0]
    tab.zeitplan_start.setText("10:00")
    tab._start_uebernehmen(still=True)
    qtbot.wait(120)
    assert QApplication.activePopupWidget() is menue and tab._listen[0] is vorher
    punkt = menue.actionGeometry(next(a for a in menue.actions() if a.text() == "Umbenennen…")).center()
    qtbot.mouseClick(menue, Qt.LeftButton, pos=punkt)
    assert _zeitplan_titel(tab)[0] == "Frau Lang"
    qtbot.waitUntil(lambda: "10:00–10:10" in tab._listen[0].item(0).text(), timeout=2000)


def test_kopf_und_anleitung_folgen_dem_stand(qtbot, conn, monkeypatch):
    """Ohne Plan ist „Automatisch verteilen…“ der Hauptknopf, danach das PDF; die Plätze bleiben gleich. Die
    Unterzeile nennt den Zeitraum und nur dann „alles eingeplant“, wenn es stimmt."""
    _teilnehmer_anlegen(conn, nachname="Muster", disziplin="Flächensuche", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Otto", disziplin="Trümmerfeld", startnummer=2)
    tab = _zeitplan_tab(qtbot, conn)
    haupt = "primaerButton"

    def stand():
        return tab.verteilen_btn.objectName() == haupt, tab.export_btn.objectName() == haupt

    assert stand() == (True, False)
    assert "Richter anlegen" in tab.fuss.text_label.text()
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: ("Anna", True))
    _knopf(tab, "Ersten Richter anlegen…").click()
    assert _zeitplan_titel(tab) == ["Anna"] and stand() == (True, False)
    assert "Automatisch verteilen…" in tab.fuss.text_label.text()

    richter = tab._listen[0].richter_id
    add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Flächensuche", 10)
    tab.aktualisieren()
    assert stand() == (False, True)
    assert tab.kopf.unterzeile_label.text() == "09:00 bis 09:10 Uhr · 1 Richter"  # Trümmer fehlt noch
    add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Trümmerfeld", 10)
    tab.aktualisieren()
    assert tab.kopf.unterzeile_label.text() == (
        "09:00 bis 09:20 Uhr · 1 Richter · alles eingeplant, keine Überschneidungen")


def test_ueberschneidung_steht_im_klartext_an_der_zeile(qtbot, termin):
    """Die Erklärung stand nur im Hinweis unter dem Mauszeiger. Rot bleibt den Überschneidungen vorbehalten:
    „noch offen“ steht im Ton für Fehlendes."""
    from desktop_darstellung import _farbe
    from desktop_zeitplan import _ZEILE_ROLLE

    conn, _pfad = termin
    _dk_parallel_termin(conn)
    _teilnehmer_anlegen(conn, nachname="Offen", disziplin="Flächensuche", startnummer=9)
    tab = _zeitplan_tab(qtbot, conn)
    assert not tab.konflikt_hinweis.isHidden() and "zur gleichen Zeit" in tab.konflikt_hinweis.text()
    zeile = tab._listen[0].item(1).data(_ZEILE_ROLLE)
    assert zeile.art == "team"
    # Drei Blöcke gleichzeitig: beide anderen stehen da, nicht nur einer.
    assert all(f"gleichzeitig um 09:00 bei {wer} (" in zeile.hinweis for wer in ("Bernd", "Clara"))
    assert tab._listen[0].item(0).data(_ZEILE_ROLLE).hinweis == "Überschneidung"  # Warndreieck am Blockkopf
    assert "keine Überschneidungen" not in tab.kopf.unterzeile_label.text()
    offen = next(z for z in tab._offene_starts_label.text().split("<br>") if "noch offen" in z)
    assert _farbe("BAND_TEXT").name() in offen and _farbe("fehler").name() not in offen


def test_entfernen_nennt_den_ganzen_block(zwei_spalten, monkeypatch):
    """Mit der Zeile eines Teams gewählt klang die Rückfrage, als ginge nur dieses Team."""
    tab, ids = zwei_spalten
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    _waehlen(tab, ids["flaeche"], zeile=1)
    tab.entfernen_btn.click()
    assert len(fragen) == 1 and "Fläche LK 1  (1 Teilnehmer" in str(fragen[0]) and "Muster" not in str(fragen[0])


def test_meldung_uebersteht_den_neuaufbau_und_weicht_der_naechsten_aenderung(zwei_spalten):
    """Der Neuaufbau nach „Startzeit speichern“ wählt den Block mit neuen Zeiten wieder - das darf die eben
    gezeigte Meldung nicht verschlucken. Nach „Runter“ steht unten der Block mit seinen neuen Zeiten."""
    tab, ids = zwei_spalten
    _waehlen(tab, ids["flaeche"])
    tab.zeitplan_start.setText("10:00")
    tab._start_speichern()
    assert tab.status_label.text() == "Zeitplan-Startzeit gespeichert."
    tab.runter_btn.click()
    assert tab.status_label.text() == ""
    assert tab.fuss.text_label.text() == "Anna: Fläche LK 1 · 10:20–10:30 · 1 Teilnehmer"


def test_alte_meldung_verdeckt_keine_neue_aenderung(zwei_spalten, monkeypatch):
    """„Zeitplan-Startzeit gespeichert.“ blieb nach einer neuen Pause stehen und verdeckte den gewählten Eintrag;
    auch derselbe Block, noch einmal gewählt, löst die Meldung ab."""
    tab, ids = zwei_spalten
    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(15, "Kaffee"))
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: ("Frau Lang", True))
    liste = _waehlen(tab, ids["truemmer"])
    tab.status_label.setText("Alte Meldung")
    liste.clearSelection()
    _waehlen(tab, ids["pause"])
    _waehlen(tab, ids["truemmer"])
    assert tab.status_label.text() == ""
    tab.status_label.setText("Alte Meldung")
    tab.pause_danach_btn.click()
    assert tab.status_label.text() == "" and "Kaffee" in tab.fuss.text_label.text()
    for aktion in (lambda: tab._richter_umbenennen(tab._listen[0].richter_id),
                   lambda: tab._richter_verschieben(tab._listen[0].richter_id, 1),
                   lambda: tab.mindestabstand.setValue(tab.mindestabstand.value() + 5)):
        tab.status_label.setText("Alte Meldung")
        aktion()
        assert tab.status_label.text() == ""


def test_nach_entfernen_bleibt_die_tastatur_in_der_spalte(qtbot, zwei_spalten, monkeypatch):
    from PySide6.QtWidgets import QApplication

    tab, ids = zwei_spalten
    rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    tab.activateWindow()
    _waehlen(tab, ids["truemmer"])
    tab.entfernen_btn.setFocus()
    qtbot.keyClick(tab.entfernen_btn, Qt.Key_Space)
    assert tab._listen[1].eintrag_ids() == [ids["behaeltnis"]]
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[1], timeout=2000)


def _im_bild(tab, widget, rechteck=None) -> bool:
    """Liegt `rechteck` (Vorgabe: das ganze Widget) senkrecht und waagerecht im Ausschnitt der Richter-Spalten?"""
    r = widget.rect() if rechteck is None else rechteck
    ausschnitt = tab._scroll.viewport()
    return ausschnitt.rect().contains(r.translated(widget.mapTo(ausschnitt, r.topLeft()) - r.topLeft()))


def _zeile_im_bild(tab, liste) -> bool:
    r = liste.visualItemRect(liste.currentItem())
    # Mit vielen Überschneidungen ist eine Zeile bei „Sehr groß“ höher als die Liste: Dann zählt ihr Anfang.
    r.setHeight(min(r.height(), liste.viewport().height()))
    return liste.viewport().rect().contains(r) and _im_bild(tab, liste.viewport(), r)


@pytest.fixture(params=["normal", "gross", "sehr_gross"])
def fuenf_spalten(qtbot, termin, darstellung_speicher, request):
    """Hauptfenster 1280x672 (Laptop mit 1280x720 abzüglich Taskleiste) mit fünf Richtern zu je drei langen Blöcken:
    Die Spalten rollen seitlich, jede Liste in sich."""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung

    darstellung_speicher["schrift"] = request.param
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    for i, disziplin in enumerate(ALLE_DISZIPLINEN):
        for j in range(6):
            _teilnehmer_anlegen(conn, nachname=f"Muster{i}{j}", disziplin=disziplin, startnummer=10 * i + j + 1)
    for name in ("Anna", "Bernd", "Clara", "Dora", "Emil"):
        richter = add_zeitplan_richter(conn, name)
        for disziplin in ALLE_DISZIPLINEN:
            add_zeitplan_pruefungsblock(conn, richter, "ED", 1, disziplin, 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1280, 672)
    with qtbot.waitActive(fenster):
        fenster.show()
        fenster.activateWindow()
    fenster.rahmen.oeffnen("zeitplan")
    qtbot.wait(50)
    tab = fenster.zeitplan_tab
    assert tab._scroll.horizontalScrollBar().maximum() > 0 and tab._listen[0].verticalScrollBar().maximum() > 0
    yield tab  # nicht return: qtbot hält das Fenster nur schwach fest


def test_tastatur_in_den_spalten_bleibt_im_bild(qtbot, fuenf_spalten):
    """Tab und Umschalt+Tab von außen, danach die Pfeiltasten in der letzten Spalte."""
    from PySide6.QtWidgets import QApplication

    tab = fuenf_spalten
    leiste = tab._scroll.horizontalScrollBar()
    inhalt = tab._scroll.widget()
    for taste, umschalt, stand in ((Qt.Key_Tab, Qt.NoModifier, leiste.maximum()),
                                   (Qt.Key_Backtab, Qt.ShiftModifier, 0)):
        tab.standard_dauer.setFocus()
        leiste.setValue(stand)
        for _ in range(60):
            qtbot.keyClick(QApplication.focusWidget(), taste, umschalt)
            if inhalt.isAncestorOf(QApplication.focusWidget()):
                break
        element = QApplication.focusWidget()
        assert inhalt.isAncestorOf(element)
        if element in tab._listen:
            assert _zeile_im_bild(tab, element)
        else:
            assert _im_bild(tab, element), element.accessibleName()

    liste = tab._listen[-1]
    leiste.setValue(0)
    liste.setFocus()
    for taste in [Qt.Key_Down] * liste.count() + [Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_Up]:
        qtbot.keyClick(liste, taste)
        assert _zeile_im_bild(tab, liste), (taste, liste.currentRow())


def test_gesperrter_knopf_laesst_die_spalten_stehen(qtbot, fuenf_spalten):
    """Sperrt oder entfernt ein Klick den Knopf unter dem Zeiger, gibt Qt den Fokus weiter und rollte dabei die
    Spalten, auch seitlich."""
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    tab = fuenf_spalten
    fenster = tab.window()
    leiste = tab._scroll.horizontalScrollBar()
    leiste.setValue(0)
    knopf = tab._listen[0].parentWidget().findChild(QPushButton, "grossAnzeigenButton")
    for anderer in tab._scroll.widget().findChildren(QPushButton):
        if anderer is not knopf:
            anderer.setFocusPolicy(Qt.NoFocus)
    for liste in tab._listen[:-1]:
        liste.setFocusPolicy(Qt.NoFocus)  # nur die letzte Spalte kann den Fokus noch nehmen
    knopf.clicked.disconnect()
    knopf.clicked.connect(knopf.hide)
    QTest.mouseClick(fenster.windowHandle(), Qt.LeftButton, Qt.NoModifier,
                     knopf.mapTo(fenster, knopf.rect().center()))
    qtbot.wait(20)
    assert knopf.isHidden() and leiste.value() == 0
    assert QApplication.focusWidget() is tab._listen[-1]


def test_verschobenes_bleibt_im_bild(qtbot, fuenf_spalten):
    """Nach „Runter“, „Hoch“, dem Verschieben der Spalte und der Großansicht ist zu sehen, worum es geht."""
    from PySide6.QtWidgets import QApplication

    tab = fuenf_spalten
    for spalte in (0, -1):
        _waehlen(tab, tab._listen[spalte].eintrag_ids()[0])
        for knopf in (tab.runter_btn, tab.runter_btn, tab.hoch_btn, tab.hoch_btn):
            gewaehlt = tab._listen[spalte].gewaehlter_eintrag()
            knopf.setFocus()
            qtbot.keyClick(knopf, Qt.Key_Space)
            qtbot.wait(20)
            liste = tab._listen[spalte]
            assert liste.gewaehlter_eintrag() == gewaehlt
            assert _zeile_im_bild(tab, liste), (spalte, knopf.text(), liste.currentRow())

    for _ in range(4):
        liste = next(lw for lw in tab._listen if lw.richter == "Anna")
        rechts = next(k for k in liste.parentWidget().findChildren(QPushButton)
                      if k.accessibleName() == "Spalte nach rechts verschieben")
        rechts.setFocus()
        qtbot.keyClick(rechts, Qt.Key_Space)
        qtbot.wait(20)
        liste = next(lw for lw in tab._listen if lw.richter == "Anna")
        assert QApplication.focusWidget() is liste and _im_bild(tab, liste)
    assert tab._listen[-1] is liste

    liste.parentWidget().findChild(QPushButton, "grossAnzeigenButton").setFocus()
    for _ in range(2):  # hin und zurück
        qtbot.keyClick(QApplication.focusWidget(), Qt.Key_Space)
        qtbot.wait(20)
        assert QApplication.focusWidget().objectName() == "grossAnzeigenButton"
        assert _im_bild(tab, QApplication.focusWidget())


def test_zwei_schnelle_klicks_treffen_denselben_knopf(qtbot, fuenf_spalten):
    """„Runter“ steht in der Fußleiste fest; die Pfeile der Spalten rollten mit, deshalb rollt dort nichts."""
    from PySide6.QtWidgets import QApplication

    tab = fuenf_spalten
    leiste = tab._scroll.horizontalScrollBar()
    ids = tab._listen[1].eintrag_ids()
    _waehlen(tab, ids[0])
    qtbot.wait(20)
    ort = tab.runter_btn.mapTo(tab, tab.runter_btn.rect().center())
    for reihenfolge in ([ids[1], ids[0], ids[2]], [ids[1], ids[2], ids[0]]):
        assert tab.childAt(ort) is tab.runter_btn
        qtbot.mouseClick(tab.runter_btn, Qt.LeftButton)
        qtbot.wait(20)
        assert tab._listen[1].eintrag_ids() == reihenfolge

    liste = tab._listen[1]
    rechts = next(k for k in liste.parentWidget().findChildren(QPushButton)
                  if k.accessibleName() == "Spalte nach rechts verschieben")
    leiste.setValue(rechts.mapTo(tab._scroll.widget(), rechts.rect().topLeft()).x() + 5)  # angeschnitten
    stand = leiste.value()
    qtbot.mouseClick(rechts, Qt.LeftButton)
    qtbot.wait(20)
    assert tab._listen[2].richter == "Bernd" and QApplication.focusWidget() is tab._listen[2]
    assert leiste.value() == stand


def test_ziehen_und_auffrischen_rollen_die_spalten_nicht(qtbot, fuenf_spalten):
    from PySide6.QtWidgets import QApplication

    tab = fuenf_spalten
    leiste = tab._scroll.horizontalScrollBar()
    liste = tab._listen[1]
    liste.setFocus()
    liste.setCurrentRow(0)
    leiste.setValue(150)  # die Spalte ist angeschnitten
    ids = liste.eintrag_ids()
    liste.eintrag_verschoben.emit(ids[0], ids[2])
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[1])
    assert tab._listen[1].eintrag_ids()[-1] == ids[0] and leiste.value() == 150
    tab.aktualisieren()
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[1])
    assert leiste.value() == 150


def test_rechtsklickmenue_oeffnet_sich_und_wirkt(qtbot, zwei_spalten):
    """Der ganze Weg ohne Ersatz: Rechtsklick, Menü offen, „Runter“ anklicken."""
    from PySide6.QtGui import QContextMenuEvent
    from PySide6.QtWidgets import QApplication

    tab, ids = zwei_spalten
    liste = tab._listen[1]
    punkt = liste.visualItemRect(liste.item(0)).center()
    QApplication.sendEvent(liste.viewport(), QContextMenuEvent(
        QContextMenuEvent.Mouse, punkt, liste.viewport().mapToGlobal(punkt)))
    menue = QApplication.activePopupWidget()
    assert menue is not None
    runter = next(a for a in menue.actions() if a.text() == "Runter")
    qtbot.mouseClick(menue, Qt.LeftButton, pos=menue.actionGeometry(runter).center())
    assert tab._listen[1].eintrag_ids() == [ids["behaeltnis"], ids["truemmer"]]


def test_fussleiste_bleibt_im_fenster(qtbot, termin, darstellung_speicher):
    """„Sehr groß“ bei 1280 x 720: Die Knöpfe zum Block bleiben ohne Rollen im Bild, nur der Inhalt gibt Höhe ab
    (die lange Liste „Offene Starts“ schob die Fußleiste sonst aus dem Fenster)."""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern("sehr_gross")
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    for i, stufe in enumerate(("1", "2", "3")):
        _teilnehmer_anlegen(conn, nachname="Muster", art="DK", stufe=stufe, disziplin=None, startnummer=10 + i)
        for j, disziplin in enumerate(ALLE_DISZIPLINEN):
            _teilnehmer_anlegen(conn, nachname="Otto", stufe=stufe, disziplin=disziplin, startnummer=20 + 3 * i + j)
    add_zeitplan_pruefungsblock(conn, add_zeitplan_richter(conn, "Anna"), "ED", 1, "Flächensuche", 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(1280, 720)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    tab._listen[0].setCurrentRow(0)
    qtbot.wait(100)
    assert fenster.size().height() == 720
    rollen = tab.parentWidget().parentWidget()  # Rollbereich um die Ansicht
    assert rollen.verticalScrollBar().maximum() == 0
    assert tab.fuss.aktionen.isVisible()
    assert tab.fuss.mapTo(fenster, tab.fuss.rect().bottomLeft()).y() <= 720


def test_pause_danach_landet_hinter_dem_gewaehlten_block(zwei_spalten, monkeypatch):
    tab, ids = zwei_spalten
    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(15, "Kaffee"))
    _waehlen(tab, ids["truemmer"])
    tab.pause_danach_btn.click()
    reihenfolge = tab._listen[1].eintrag_ids()
    assert len(reihenfolge) == 3 and reihenfolge[0] == ids["truemmer"] and reihenfolge[2] == ids["behaeltnis"]


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_blockzeilen_bleiben_in_der_spalte_und_ungekuerzt(qtbot, conn, darstellung_speicher, stufe):
    """Fünf Richter bei 1366 px: Der Bereich rollt, statt die Spalten zu quetschen. Jeder Text steht ungekürzt
    innerhalb seiner Zeile, lange Namen brechen um."""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung
    from desktop_zeitplan import _ZEILE_ROLLE

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    for i, disziplin in enumerate(ALLE_DISZIPLINEN):
        _teilnehmer_anlegen(conn, nachname="Obermüller-Tannenberg", vorname="Maximiliane", disziplin=disziplin,
                            startnummer=101 + i, rufname_hund="Zorro vom Eichenhain")
    for i in range(5):
        richter = add_zeitplan_richter(conn, f"Richter {i}")
        add_zeitplan_pruefungsblock(conn, richter, "ED", 1, ALLE_DISZIPLINEN[i % 3], 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1366 - 236 - 28, 700)
    tab.show()
    qtbot.waitExposed(tab)
    qtbot.waitUntil(lambda: tab._scroll.horizontalScrollBar().maximum() > 0, timeout=3000)
    for liste in tab._listen:
        assert liste.parentWidget().width() >= 300
        for i in range(liste.count()):
            index = liste.model().index(i, 0)
            zeile = index.data(_ZEILE_ROLLE)
            platz = liste.visualRect(index)
            stuecke, hoehe = liste.itemDelegate()._texte(zeile, liste.font(), platz.width())
            assert hoehe <= platz.height()
            assert all(x >= 0 and x + breite <= platz.width() for x, _y, breite, *_rest in stuecke)
            text = " ".join(s[3] for s in stuecke)
            assert "…" not in text
            assert "".join(zeile.titel.split()) in "".join(text.split())


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_fenster_des_zeitplans_schneiden_nichts_ab(qtbot, darstellung_speicher, stufe):
    """Das Uhrzeitfeld ist in jeder Schrift breit genug (vorher feste 70 px), und der Erklärtext steht ganz da."""
    from PySide6.QtWidgets import QApplication

    import desktop_darstellung as darstellung
    from desktop_dialoge import PauseDialog, VerteilenDialog

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    for dialog in (PauseDialog(None, neu=True), VerteilenDialog(None, pause=("12:00", 45))):
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        feld = dialog.uhrzeit
        assert feld.width() >= feld.fontMetrics().horizontalAdvance("00:00") + 24
        texte = dialog.findChildren(QLabel, "kurzHinweis")
        assert texte and all(t.text().count(".") <= 2 for t in texte)  # S9: höchstens zwei kurze Sätze
        pause = next(t for t in texte if "Pause" in t.text())
        assert "15 Minuten" not in pause.text() and "15 Minuten" in pause.toolTip()
        qtbot.waitUntil(lambda: all(t.height() >= t.heightForWidth(t.width()) for t in texte), timeout=2000)
