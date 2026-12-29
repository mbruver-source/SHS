"""GUI-Tests: Funde des UX-Tests 12/2026 im Zeitplan (doppelt eingeplante Prüfung, zweite Pause, Uhrzeit einer Pause,
neuer Block im Bild, Startzeit, Strg+Z).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox
from app import HauptFenster
from db import (
    add_zeitplan_pause,
    add_zeitplan_pause_bei_allen,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    get_veranstaltung,
    list_zeitplan_eintraege,
    set_veranstaltung,
    zeitplan_stand,
)
from desktop_dialoge import PauseDialog, PruefungsblockDialog
from desktop_zeitplan import ZeitplanTab
from gui_hilfen import *  # noqa: F401,F403


@pytest.fixture
def plan(qtbot, conn):
    """Anna: Fläche 09:00-09:20, Trümmer 09:20-09:40. Bernd: nichts. Behältnisse offen."""
    for i in range(2):
        _teilnehmer_anlegen(conn, nachname=f"F{i}", disziplin="Flächensuche", startnummer=1 + i)
        _teilnehmer_anlegen(conn, nachname=f"T{i}", disziplin="Trümmerfeld", startnummer=11 + i)
        _teilnehmer_anlegen(conn, nachname=f"B{i}", disziplin="Behältnisstrecke", startnummer=21 + i)
    anna, bernd = add_zeitplan_richter(conn, "Anna"), add_zeitplan_richter(conn, "Bernd")
    for disziplin in ("Flächensuche", "Trümmerfeld"):
        add_zeitplan_pruefungsblock(conn, anna, "ED", 1, disziplin, 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1300, 700)
    tab.show()
    qtbot.waitExposed(tab)
    return tab, conn, anna, bernd


def _antworten(monkeypatch, antwort):
    fragen = []
    monkeypatch.setattr(QMessageBox, "question",
                        lambda _p, titel, text, _k, vorgabe: (fragen.append((titel, text, vorgabe)), antwort)[1])
    return fragen


def _dialog(monkeypatch, klasse, ausfuellen=lambda _d: None):
    gezeigt = []
    monkeypatch.setattr(klasse, "exec", lambda d: (gezeigt.append(d), ausfuellen(d), d._pruefen_und_akzeptieren()
                                                   if hasattr(d, "_pruefen_und_akzeptieren") else d.accept(),
                                                   d.result())[-1])
    return gezeigt


def test_offene_pruefung_ist_vorgewaehlt_und_eine_doppelte_wird_erfragt(qtbot, plan, monkeypatch):
    tab, conn, anna, bernd = plan
    fragen = _antworten(monkeypatch, QMessageBox.No)
    werte = []
    _dialog(monkeypatch, PruefungsblockDialog, lambda d: werte.append((d.werte()["disziplin"], d.stand.text())))
    tab._pruefungsblock_hinzufuegen(bernd)
    assert werte == [("Behältnisstrecke", "Diese Prüfung ist noch nicht eingeplant.")] and fragen == []
    assert [e["disziplin"] for e in list_zeitplan_eintraege(conn, bernd)] == ["Behältnisstrecke"]
    assert "alles eingeplant, keine Überschneidungen" in tab.kopf.unterzeile_label.text()

    # Alles eingeplant, trotzdem noch einmal: Rückfrage, Vorgabe „Nein“, nichts geändert.
    vorher = zeitplan_stand(conn)
    _dialog(monkeypatch, PruefungsblockDialog, lambda d: (d.disziplin.setCurrentText("Trümmerfeld"),
                                                          werte.append(d.stand.text())))
    tab._pruefungsblock_hinzufuegen(bernd)
    assert werte[-1] == "Diese Prüfung steht schon bei Anna."
    assert fragen[0][0] == "Schon eingeplant" and "steht schon bei Anna" in fragen[0][1]
    assert fragen[0][2] == QMessageBox.No and zeitplan_stand(conn) == vorher

    _antworten(monkeypatch, QMessageBox.Yes)
    tab._pruefungsblock_hinzufuegen(bernd)
    assert len(list_zeitplan_eintraege(conn, bernd)) == 2


def test_doppelt_eingeplante_pruefung_steht_ueberall_als_warnung(qtbot, plan, monkeypatch):
    tab, conn, anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 10)
    add_zeitplan_pause(conn, bernd, 30, "Kaffee")
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Trümmerfeld", 10)  # 09:50: zeitlich keine Überschneidung
    tab.aktualisieren()
    assert tab.kopf.unterzeile_label.text().endswith("doppelt eingeplant: Trümmer LK 1")
    assert tab.konflikt_hinweis.text_label.text() == (
        "Doppelt eingeplant: Trümmer LK 1 (Anna, Bernd). Jedes Team hätte dort mehr als eine Startzeit.")
    assert "Doppelt eingeplant: Trümmer LK 1 (Anna, Bernd)" in tab._offene_starts_label.text()
    koepfe = [lw.item(i).text() for lw in tab._listen for i in range(lw.count()) if "Teilnehmer" in lw.item(i).text()]
    assert [("doppelt eingeplant" in k) for k in koepfe] == [False, True, False, True]
    fragen = _antworten(monkeypatch, QMessageBox.No)
    tab._pdf_exportieren()
    assert fragen[0][0] == "Prüfungen doppelt eingeplant" and fragen[0][2] == QMessageBox.No


def test_neuer_block_ist_gewaehlt_zu_sehen_und_hat_die_tastatur(qtbot, plan, monkeypatch):
    tab, conn, anna, _bernd = plan
    for i in range(25):
        _teilnehmer_anlegen(conn, nachname=f"V{i}", disziplin="Trümmerfeld", startnummer=100 + i)
    tab.aktualisieren()
    _antworten(monkeypatch, QMessageBox.Yes)
    _dialog(monkeypatch, PruefungsblockDialog)
    tab._pruefungsblock_hinzufuegen(anna)
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[0])
    qtbot.wait(30)
    liste = tab._listen[0]
    assert liste.gewaehlter_eintrag() == list_zeitplan_eintraege(conn, anna)[-1]["id"]
    assert liste.viewport().rect().contains(liste.visualItemRect(liste.currentItem()).center())
    assert tab.fuss.meldung() == "„Behältnisse LK 1“ steht jetzt bei Anna."
    assert tab.fuss.rueckgaengig_knopf.isVisible()


def test_strg_z_wirkt_auch_aus_der_seitenleiste(qtbot, termin, monkeypatch):
    """Nach „Prüfungsblock hinzufügen“ stand die Tastatur in der Seitenleiste, und Strg+Z tat nichts."""
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=1)
    anna = add_zeitplan_richter(conn, "Anna")
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.activateWindow()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    qtbot.waitUntil(tab.isVisible)
    vorher = zeitplan_stand(conn)
    _dialog(monkeypatch, PruefungsblockDialog)
    for aus_der_seitenleiste in (False, True):
        tab._pruefungsblock_hinzufuegen(anna)
        assert zeitplan_stand(conn) != vorher
        qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[0])
        if aus_der_seitenleiste:
            naechstes = tab.window().findChildren(type(tab.verteilen_btn))
            ziel = next(k for k in naechstes if not tab.isAncestorOf(k) and k.isVisible() and k.isEnabled()
                        and k.focusPolicy() != Qt.NoFocus)
            ziel.setFocus()
        qtbot.keyClick(QApplication.focusWidget(), Qt.Key_Z, Qt.ControlModifier)
        assert zeitplan_stand(conn) == vorher

    # In einem Textfeld gehört Strg+Z zuerst der eigenen Eingabe, und eine andere Ansicht lässt den Plan in Ruhe.
    tab._pruefungsblock_hinzufuegen(anna)
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[0])
    geplant = zeitplan_stand(conn)
    tab.zeitplan_start.setFocus()
    qtbot.keyClicks(tab.zeitplan_start, "7")
    qtbot.keyClick(tab.zeitplan_start, Qt.Key_Z, Qt.ControlModifier)
    assert tab.zeitplan_start.text() == "09:00" and zeitplan_stand(conn) == geplant
    for andere in ("teilnehmer", "ergebnisse"):
        assert fenster.rahmen.oeffnen(andere)
        qtbot.keyClick(QApplication.focusWidget() or fenster, Qt.Key_Z, Qt.ControlModifier)
        assert zeitplan_stand(conn) == geplant


@pytest.mark.parametrize("breite", [1280, 1366])
@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_langer_stand_laesst_die_anordnung_nicht_springen(qtbot, termin, darstellung_speicher, stufe, breite):
    """Die Zeile „Offene Starts“ verlangte so viel Breite wie ihr Text; damit passte sie wieder neben die Spalten, wo
    sie weniger brauchte: ohne Ende hin und her."""
    import desktop_darstellung as darstellung

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Muster", startnummer=1)
    for name in ("Anna", "Bernd", "Clara"):
        add_zeitplan_pruefungsblock(conn, add_zeitplan_richter(conn, name), "ED", 1, "Flächensuche", 10)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(breite, 672)
    fenster.show()
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    zeile = tab.offene_zeile
    zeile.setzen("Ein sehr langer Stand " * 12, "alert-triangle", "fehler")
    zahl = []
    resize = tab.resizeEvent
    tab.resizeEvent = lambda e: (zahl.append(e.size().width()), resize(e) if len(zahl) < 40 else None)
    tab._seitenleiste_breite_anpassen()
    qtbot.wait(100)
    assert len(zahl) < 10
    assert zeile.minimumSizeHint().width() == 200
    if not zeile.isHidden():
        assert zeile.width() <= tab.width()


@pytest.mark.parametrize("antwort", [QMessageBox.No, QMessageBox.Yes])
def test_pause_bei_allen_ein_zweites_mal(qtbot, plan, monkeypatch, antwort):
    tab, conn, anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 30)
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Flächensuche", 30)  # 10:00
    pause = add_zeitplan_pause_bei_allen(conn, "09:20", 15, "Mittagspause", fest=True)
    assert pause == [("Anna", "09:20"), ("Bernd", "09:30")]  # bei Bernd zwischen zwei Teams
    from db import loesche_zeitplan_eintrag

    loesche_zeitplan_eintrag(conn, next(e["id"] for e in list_zeitplan_eintraege(conn, bernd) if e["typ"] == "pause"))
    tab.aktualisieren()
    fragen = _antworten(monkeypatch, antwort)
    monkeypatch.setattr(QMessageBox, "information", lambda *_a: None)
    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(15, "Mittagspause", uhrzeit="09:20",
                                                                              genau=True))
    tab._pause_hinzufuegen(anna)
    assert len(fragen) == 1 and fragen[0][2] == QMessageBox.No
    assert "Anna: „Mittagspause“ 09:20–09:35" in fragen[0][1] and "Bernd" not in fragen[0][1]
    zahl = [sum(e["typ"] == "pause" for e in list_zeitplan_eintraege(conn, r)) for r in (anna, bernd)]
    assert zahl == ([1, 1] if antwort == QMessageBox.No else [2, 1])


def test_pause_ohne_feste_uhrzeit_bekommt_eine(qtbot, plan, monkeypatch):
    tab, conn, anna, _bernd = plan
    pause = add_zeitplan_pause(conn, anna, 15, "Kaffee")
    tab.aktualisieren()

    def bearbeiten(ausfuellen):
        gezeigt = _dialog(monkeypatch, PauseDialog, ausfuellen)
        liste = tab._listen[0]
        liste.setCurrentRow(next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == pause))
        tab._eintrag_bearbeiten(liste)
        return gezeigt[0]

    def eintrag():
        return next(e for e in list_zeitplan_eintraege(conn, anna) if e["id"] == pause)

    dialog = bearbeiten(lambda d: d.dauer_minuten.setValue(20))
    assert dialog.uhrzeit.text() == "09:40" and not dialog.uhrzeit.isEnabled()
    assert (eintrag()["dauer_minuten"], eintrag()["fest_um"]) == (20, None)
    bearbeiten(lambda d: (d.genau.setChecked(True), d.uhrzeit.setText("9.20")))
    assert (eintrag()["fest_um"], eintrag()["reihenfolge"]) == ("09:20", 1)
    dialog = bearbeiten(lambda d: None)
    assert dialog.genau.isChecked() and dialog.uhrzeit.isEnabled() and dialog.uhrzeit.text() == "09:20"

    # Lösen: Die Pause bleibt an ihrer Stelle und folgt direkt auf den Block davor; ein Schritt zurück.
    bearbeiten(lambda d: d.uhrzeit.setText("09:25"))
    vorher = zeitplan_stand(conn)
    bearbeiten(lambda d: (d.genau.setChecked(False), d.dauer_minuten.setValue(10)))
    assert (eintrag()["fest_um"], eintrag()["reihenfolge"], eintrag()["dauer_minuten"]) == (None, 1, 10)
    assert "fest um" not in next(t for t in (tab._listen[0].item(i).text() for i in range(tab._listen[0].count()))
                                 if "Kaffee" in t)
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_stand(conn) == vorher


def test_verteilen_beruecksichtigt_die_mittagspause(plan, monkeypatch):
    """Die Pause kommt erst nach dem Verteilen in den Plan, zählt beim Vergleich der Pläne aber schon mit."""
    import desktop_zeitplan

    tab, _conn, anna, bernd = plan
    aufrufe = []
    monkeypatch.setattr(desktop_zeitplan, "automatische_zeitplan_verteilung",
                        lambda _conn, richter, **k: (aufrufe.append((richter, k["pause"])),
                                                     {"minuten": 0, "gruende": []})[1])
    meldungen_sammeln(monkeypatch, "warning")  # der Plan bleibt hier leer
    verteilen_dialog_bestaetigen(monkeypatch, pause=("09:30", 20))
    tab._automatisch_verteilen()
    verteilen_dialog_bestaetigen(monkeypatch, pause=None)
    tab._automatisch_verteilen()
    assert aufrufe == [([anna, bernd], ("09:30", 20, True)), ([anna, bernd], None)]


def test_standard_pruefungsdauer_bleibt_beim_termin(qtbot, plan, monkeypatch):
    """Nach dem erneuten Öffnen stand die Standard-Prüfungsdauer wieder auf 10."""
    tab, conn, _anna, _bernd = plan
    set_veranstaltung(conn, verein="Testverein", datum="2026-11-14")
    tab.activateWindow()
    vorher = zeitplan_stand(conn)
    assert tab.standard_dauer.value() == 10
    tab.standard_dauer.setFocus()
    for _ in range(4):
        qtbot.keyClick(tab.standard_dauer, Qt.Key_Up)
    qtbot.wait(20)
    neu = ZeitplanTab(conn)
    qtbot.addWidget(neu)
    assert neu.standard_dauer.value() == 14 and zeitplan_stand(conn)["eintraege"] == vorher["eintraege"]
    qtbot.keyClick(tab.standard_dauer, Qt.Key_Z, Qt.ControlModifier)
    assert tab.standard_dauer.value() == 10 and zeitplan_stand(conn) == vorher
    assert tab.fuss.meldung() == "Rückgängig gemacht: Ändern der Standard-Prüfungsdauer."

    # Lässt sich nicht speichern: Das Feld zeigt wieder den gespeicherten Wert.
    fehler = []
    monkeypatch.setattr("desktop_zeitplan.speichere_standard_dauer", _schreibfehler)
    monkeypatch.setattr("desktop_zeitplan._db_fehler_anzeigen", lambda _p, exc: fehler.append(exc))
    tab.standard_dauer.setValue(30)
    assert tab.standard_dauer.value() == 10 and len(fehler) == 1


def test_pause_bei_allen_nennt_je_richter_den_grund(plan, monkeypatch):
    """Der Satz „Ein laufender Prüfungsblock wird nicht geteilt“ stand auch da, wenn etwas anderes im Weg war."""
    tab, conn, anna, bernd = plan
    clara = add_zeitplan_richter(conn, "Clara")
    dora = add_zeitplan_richter(conn, "Dora")
    add_zeitplan_pause(conn, bernd, 40, "Besprechung")
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 10)
    add_zeitplan_pruefungsblock(conn, clara, "ED", 1, "Behältnisstrecke", 5)
    add_zeitplan_pruefungsblock(conn, clara, "ED", 1, "Flächensuche", 10)
    tab.aktualisieren()
    _antworten(monkeypatch, QMessageBox.Yes)  # trotz der Besprechung auch bei Bernd
    texte = []
    monkeypatch.setattr(QMessageBox, "information", lambda _p, _titel, text: texte.append(text))
    monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(15, "Mittag", uhrzeit="09:10"))
    tab._pause_hinzufuegen(anna)
    assert texte == ["Die Pause beginnt nicht überall um 09:10:\n\n"
                     "Anna: 09:20 Uhr, weil „Fläche LK 1“ bis dahin läuft\n"
                     "Bernd: 09:40 Uhr, weil die Pause „Besprechung“ bis dahin läuft\n"
                     "Clara: 09:10 Uhr\n"
                     "Dora: keine Pause, noch nichts im Plan"]
    assert dora


def test_pause_bei_allen_sagt_vorher_wann_sie_bei_wem_beginnt(qtbot, plan, monkeypatch):
    """S3: Dass die Pause nicht bei allen um 12 beginnt, stand erst nach dem Einfügen da."""
    tab, conn, anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 30)
    vorher = zeitplan_stand(conn)

    def bedienen(dialog):
        qtbot.addWidget(dialog)
        dialog.show()
        assert dialog.vorschau.isHidden()
        dialog.fuer_alle.setChecked(True)
        qtbot.waitUntil(lambda: dialog.vorschau.text() == (
            "Der Plan ist schon um 10:00 Uhr zu Ende, ihr braucht um 12:00 Uhr keine Pause."))
        dialog.uhrzeit.setText("9.4")  # noch beim Tippen
        dialog.uhrzeit.setText("9.45")
        qtbot.waitUntil(lambda: dialog.vorschau.text() == (
            "So kommt die Pause in den Plan:\nAnna: keine Pause, schon um 09:40 Uhr fertig\n"
            "Bernd: 10:00 Uhr, weil „Behältnisse LK 1“ bis dahin läuft"))
        assert dialog.vorschau.height() >= dialog.vorschau.heightForWidth(dialog.vorschau.width())
        assert zeitplan_stand(conn) == vorher
        dialog.reject()
        return dialog.result()

    monkeypatch.setattr(PauseDialog, "exec", bedienen)
    tab._pause_hinzufuegen(anna)
    assert zeitplan_stand(conn) == vorher


def test_verteilen_sagt_vorher_wann_die_mittagspause_bei_wem_beginnt(qtbot, plan, monkeypatch):
    """Die Zeilen im Fenster stimmen mit dem Plan nach „Verteilen“ überein."""
    from db import berechne_zeitplan_bloecke
    from desktop_dialoge import VerteilenDialog

    tab, conn, _anna, _bernd = plan
    texte = []

    def bedienen(dialog):
        qtbot.addWidget(dialog)
        dialog.show()
        dialog.mit_pause.setChecked(True)
        dialog.uhrzeit.setText("09:10")
        dialog.pause_genau.setChecked(False)
        qtbot.waitUntil(lambda: "09:20 Uhr, weil" in dialog.vorschau.text())
        texte.append(dialog.vorschau.text())
        return QDialog.Accepted

    monkeypatch.setattr(VerteilenDialog, "exec", bedienen)
    monkeypatch.setattr(QMessageBox, "information", lambda *_a: None)
    tab._automatisch_verteilen()
    zeiten = {s["richter_name"]: b["start"].strftime("%H:%M") for s in berechne_zeitplan_bloecke(conn)
              for b in s["bloecke"] if b["typ"] == "pause"}
    assert zeiten
    for name, zeit in zeiten.items():
        assert f"{name}: {zeit} Uhr" in texte[0]


@pytest.mark.parametrize("dauer, zusatz", [
    (10, ""),  # 20 Minuten: Behältnisse begännen erst um 09:20 und rücken hinter die Pause
    (2, " Die „Mittagspause“ dort beginnt erst um 09:24 statt 09:20 Uhr, weil „Behältnisse LK 1“ bis dahin läuft.")])
def test_umzug_meldet_eine_feste_pause_die_dadurch_spaeter_beginnt(plan, dauer, zusatz):
    """S3: Nach „Zu Karin Kruse“ stand ihre „fest um 12:00“ gesetzte Pause ohne ein Wort auf 12:40."""
    from db import aktualisiere_zeitplan_eintrag

    tab, conn, anna, bernd = plan
    # Bernd: 09:00-09:20 Behältnisse, 09:20 feste Pause, danach Fläche LK 2
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 10)
    _teilnehmer_anlegen(conn, nachname="Z", disziplin="Flächensuche", stufe=2, startnummer=31, gegenstand_2="Leder")
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 2, "Flächensuche", 10)
    add_zeitplan_pause_bei_allen(conn, "09:20", 15, "Mittagspause", fest=True)
    umziehend = list_zeitplan_eintraege(conn, anna)[0]["id"]
    aktualisiere_zeitplan_eintrag(conn, umziehend, dauer_minuten=dauer)
    tab.aktualisieren()
    assert tab._eintrag_umziehen(umziehend, bernd, nach_uhrzeit=True)
    assert tab.fuss.meldung() == "„Fläche LK 1“ steht jetzt um 09:00 Uhr bei Bernd." + zusatz


@pytest.mark.parametrize("breite", [1280, 1366, 1600, 1920])
@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_grossansicht_gewinnt_auch_hoehe(qtbot, termin, darstellung_speicher, stufe, breite):
    """G4: „Groß“ machte die Spalte nur breiter, bei „Sehr groß“ blieben etwa fünf Zeilen sichtbar."""
    import desktop_darstellung as darstellung
    from PySide6.QtWidgets import QPushButton

    darstellung._schriftstufe_speichern(stufe)
    darstellung._darstellung_anwenden(QApplication.instance())
    conn, pfad = termin
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="09:00")
    for i in range(8):
        _teilnehmer_anlegen(conn, nachname=f"F{i}", disziplin="Flächensuche", startnummer=1 + i)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.resize(breite, 728)
    fenster.rahmen.oeffnen("zeitplan")
    tab = fenster.zeitplan_tab
    for anzahl, name in enumerate(("Anna", "Bernd", "Carla", "Dora", "Emil"), start=1):
        richter = add_zeitplan_richter(conn, name)
        add_zeitplan_pruefungsblock(conn, richter, "ED", 1, "Flächensuche", 10)
        tab.aktualisieren()
        hoehen = []  # erst messen, wenn die Ansicht steht: Ab dem zweiten Richter kommt oben eine Warnung dazu
        while len(hoehen) < 5 or len(set(hoehen[-5:])) > 1:
            assert len(hoehen) < 50, hoehen
            qtbot.wait(20)
            hoehen.append(tab._listen[-1].height())
        vorher = hoehen[-1]
        tab._gross_anzeigen(richter)
        lagen = set()
        for _ in range(3):  # bleibt stehen, nichts schaltet hin und her
            qtbot.wait(20)
            zurueck = next(k for k in tab._listen[0].parentWidget().findChildren(QPushButton, "grossAnzeigenButton"))
            lagen.add((tab._listen[0].height(), zurueck.mapTo(tab, zurueck.rect().center()).toTuple()))
        assert len(lagen) == 1 and tab._listen[0].height() >= vorher + 50, (anzahl, vorher, lagen)
        assert zurueck.text() == "Alle Richter zeigen" and tab.rect().contains(tab.mapFromGlobal(
            zurueck.mapToGlobal(zurueck.rect().bottomRight())))
        assert not tab.zeitplan_start.isVisible()
        # Ein zweiter Klick an derselben Stelle trifft nach dem Zurück keinen Knopf.
        stelle = zurueck.mapTo(tab, zurueck.rect().center())
        zurueck.click()
        qtbot.wait(20)
        assert not isinstance(tab.childAt(stelle), QPushButton)
        assert tab.zeitplan_start.isVisible() and tab._listen[-1].height() == vorher
        assert len(tab._listen) == anzahl


def test_umzug_meldet_jede_feste_pause_die_dadurch_spaeter_beginnt(plan):
    tab, conn, anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 10)  # 09:00-09:20
    pausen = [add_zeitplan_pause(conn, bernd, 15, name) for name in ("Mittagspause", "Kaffee")]
    for pause, fest in zip(pausen, ("09:20", "09:35"), strict=True):
        conn.execute("UPDATE zeitplan_eintrag SET fest_um = ? WHERE id = ?", (fest, pause))
    conn.commit()
    tab.aktualisieren()
    # mit der Maus vor die erste Pause gezogen: 20 Minuten dazu
    assert tab._eintrag_umziehen(list_zeitplan_eintraege(conn, anna)[0]["id"], bernd, pausen[0])
    assert tab.fuss.meldung() == (
        "„Fläche LK 1“ steht jetzt um 09:20 Uhr bei Bernd. Die „Mittagspause“ dort beginnt erst um 09:40 statt 09:20 "
        "Uhr, weil „Fläche LK 1“ bis dahin läuft. Die „Kaffee“ dort beginnt erst um 09:55 statt 09:35 "
        "Uhr, weil die Pause „Mittagspause“ bis dahin läuft.")


def test_grossansicht_uebernimmt_vorher_die_startzeit_und_laesst_warnungen_stehen(qtbot, plan):
    tab, conn, anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Flächensuche", 10)  # doppelt: Warnung oben
    tab.aktualisieren()
    assert tab.konflikt_hinweis.isVisible()
    tab.activateWindow()
    tab.zeitplan_start.setFocus()
    tab.zeitplan_start.selectAll()
    qtbot.keyClicks(tab.zeitplan_start, "10:15")
    tab._gross_anzeigen(anna)
    qtbot.wait(80)
    assert get_veranstaltung(conn)["zeitplan_start"] == "10:15" and not tab.zeitplan_start.isVisible()
    assert tab.konflikt_hinweis.isVisible()
    tab._zum_startfeld()
    qtbot.waitUntil(tab.zeitplan_start.hasFocus)
    assert len(tab._listen) == 2


def test_strg_z_wirkt_nur_im_fenster_des_zeitplans(qtbot, plan, monkeypatch):
    """In einem anderen Fenster des Programms (Hilfe, Dialog) nimmt Strg+Z nichts am Plan zurück."""
    from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget

    tab, conn, anna, _bernd = plan
    _dialog(monkeypatch, PauseDialog)
    tab._pause_hinzufuegen(anna)
    geplant = zeitplan_stand(conn)
    for anderes in (QWidget(), QDialog(tab)):
        qtbot.addWidget(anderes)
        knopf = QPushButton("Knopf", anderes)
        QVBoxLayout(anderes).addWidget(knopf)
        anderes.show()
        anderes.activateWindow()
        qtbot.waitUntil(anderes.isActiveWindow)
        knopf.setFocus()
        qtbot.keyClick(knopf, Qt.Key_Z, Qt.ControlModifier)
        assert zeitplan_stand(conn) == geplant
        anderes.close()
    tab.activateWindow()
    qtbot.waitUntil(tab.isActiveWindow)
    qtbot.keyClick(tab._listen[0], Qt.Key_Z, Qt.ControlModifier)
    assert zeitplan_stand(conn) != geplant


def test_folge_am_mindestabstand_ist_ein_schritt(qtbot, plan):
    """Fünf Klicks auf den Pfeil: Strg+Z nahm nur den letzten zurück."""
    tab, conn, _anna, _bernd = plan
    tab.activateWindow()
    vorher = zeitplan_stand(conn)
    feld = tab.mindestabstand

    def pfeile(taste, anzahl):
        feld.setFocus()
        for _ in range(anzahl):
            qtbot.keyClick(feld, taste)
        qtbot.wait(20)

    pfeile(Qt.Key_Up, 5)
    assert feld.value() == 15 and get_veranstaltung(conn)["dk_mindestabstand"] == "15"
    qtbot.keyClick(feld, Qt.Key_Z, Qt.ControlModifier)
    assert feld.value() == 10 and zeitplan_stand(conn) == vorher and not tab.rueckgaengig_btn.isEnabled()

    # Hin und zurück, bevor je ein Abstand gespeichert war: nichts zurückzunehmen.
    pfeile(Qt.Key_Up, 2)
    pfeile(Qt.Key_Down, 2)
    assert feld.value() == 10 and not tab.rueckgaengig_btn.isEnabled()

    # Nach dem Verlassen des Feldes beginnt ein neuer Schritt, ebenso nach einer anderen Änderung.
    pfeile(Qt.Key_Up, 2)
    tab._listen[0].setFocus()
    mitte = zeitplan_stand(conn)
    pfeile(Qt.Key_Up, 3)
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_stand(conn) == mitte and feld.value() == 12
    pfeile(Qt.Key_Up, 1)
    tab.zeitplan_start.setText("08:00")
    tab._start_speichern()
    mitte = zeitplan_stand(conn)
    pfeile(Qt.Key_Up, 2)
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_stand(conn) == mitte

    # Hin und zurück: nichts zurückzunehmen.
    tab._listen[0].setFocus()
    pfeile(Qt.Key_Up, 2)
    pfeile(Qt.Key_Down, 2)
    assert zeitplan_stand(conn) == mitte and not tab.rueckgaengig_btn.isEnabled()


@pytest.fixture
def unterbrochen(plan):
    """Bernd: Behältnisse 09:00-10:30 mit sechs Teams, fest um 09:30 unterbrochen (20 Minuten), danach Fläche LK 2."""
    tab, conn, anna, bernd = plan
    for i in range(4):
        _teilnehmer_anlegen(conn, nachname=f"C{i}", disziplin="Behältnisstrecke", startnummer=40 + i)
    _teilnehmer_anlegen(conn, nachname="Z", disziplin="Flächensuche", stufe=2, startnummer=60, gegenstand_2="Leder")
    block = add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 15)
    danach = add_zeitplan_pruefungsblock(conn, bernd, "ED", 2, "Flächensuche", 15)
    add_zeitplan_pause_bei_allen(conn, "09:30", 20, "Mittagspause", fest=True, ohne_richter=[anna])
    pause = next(e["id"] for e in list_zeitplan_eintraege(conn, bernd) if e["typ"] == "pause")
    tab.aktualisieren()
    return tab, conn, bernd, block, pause, danach


def _waehlen(liste, eintrag_id):
    liste.setCurrentRow(next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id))


def test_unterbrochener_block_steht_in_zwei_teilen(unterbrochen):
    """Marco 25.12.2026: Die feste Pause steht zwischen zwei Teams, danach „Fortsetzung nach der Pause“."""
    tab, _conn, _bernd, block, pause, danach = unterbrochen
    liste = tab._listen[1]
    texte = [liste.item(i).text().strip() for i in range(liste.count())]
    assert texte[0] == "Behältnisse LK 1  (6 Teilnehmer, 09:00–10:50)"
    assert texte[3] == "09:30–09:50  Pause: Mittagspause (fest um 09:30 Uhr)"
    assert texte[4] == "Behältnisse LK 1  (Fortsetzung nach der Pause, 4 Teilnehmer, 09:50–10:50)"
    assert liste.eintrag_ids() == [block, pause, danach] and liste.pausen_im_block() == {pause: block}
    _waehlen(liste, block)
    assert "unterbrochen 09:30–09:50" in tab.fuss.text_label.text()
    assert not tab.hoch_btn.isEnabled() and tab.runter_btn.isEnabled()
    _waehlen(liste, pause)
    assert "unterbricht „Behältnisse LK 1“" in tab.fuss.text_label.text()
    assert tab.hoch_btn.isEnabled() and tab.runter_btn.isEnabled()


def test_unterbrochenen_block_ziehen(unterbrochen):
    tab, conn, bernd, block, pause, danach = unterbrochen
    from PySide6.QtCore import QPoint

    vorher = zeitplan_stand(conn)
    tab._eintrag_ziehen(bernd, block, pause)
    tab._eintrag_ziehen(bernd, pause, block)
    assert zeitplan_stand(conn) == vorher
    # Ein Block eines anderen Richters landet vor oder nach dem ganzen Block, nie vor der Pause darin.
    liste = tab._listen[1]
    stellen = {liste.einfuegestelle(QPoint(40, y))[0] for y in range(0, liste.viewport().height(), 6)}
    assert stellen == {block, danach, None}
    tab._eintrag_ziehen(bernd, danach, block)
    assert [e["id"] for e in list_zeitplan_eintraege(conn, bernd)] == [danach, block, pause]
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_stand(conn) == vorher
    tab._eintrag_ziehen(bernd, pause, danach)
    assert [e["id"] for e in list_zeitplan_eintraege(conn, bernd)] == [block, danach, pause]


def test_vorschau_nennt_die_unterbrechung(qtbot, plan, monkeypatch):
    tab, conn, _anna, bernd = plan
    add_zeitplan_pruefungsblock(conn, bernd, "ED", 1, "Behältnisstrecke", 30)
    texte = []

    def bedienen(dialog):
        qtbot.addWidget(dialog)
        dialog.show()
        dialog.fuer_alle.setChecked(True)
        dialog.genau.setChecked(True)
        for uhrzeit, wort in (("09:20", "09:30 Uhr"), ("09:30", "09:30 Uhr, zwischen")):
            dialog.uhrzeit.setText(uhrzeit)
            qtbot.waitUntil(lambda wort=wort: f"Bernd: {wort}" in dialog.vorschau.text())
            texte.append(dialog.vorschau.text())
        return QDialog.Rejected

    monkeypatch.setattr(PauseDialog, "exec", bedienen)
    tab._pause_hinzufuegen(bernd)
    assert all("Bernd: 09:30 Uhr, zwischen zwei Teams von „Behältnisse LK 1“" in t for t in texte)


def test_vorschau_beim_verteilen_nennt_die_unterbrechung(qtbot, plan, monkeypatch):
    """Die Zeiten der Vorschau stimmen mit dem Plan danach überein."""
    from db import berechne_zeitplan_bloecke
    from desktop_dialoge import VerteilenDialog

    tab, conn, _anna, _bernd = plan
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="09:00")
    for i in range(6):
        _teilnehmer_anlegen(conn, nachname=f"G{i}", disziplin="Behältnisstrecke", stufe=2, startnummer=70 + i,
                            gegenstand_2="Leder")
    vorschau = []

    def bedienen(dialog):
        qtbot.addWidget(dialog)
        dialog.show()
        dialog.mit_pause.setChecked(True)
        dialog.uhrzeit.setText("09:25")
        dialog.pause_genau.setChecked(True)
        qtbot.waitUntil(lambda: "zwischen zwei Teams von „Behältnisse LK 2“" in dialog.vorschau.text())
        vorschau.append(dialog.vorschau.text())
        return QDialog.Accepted

    monkeypatch.setattr(VerteilenDialog, "exec", bedienen)
    meldungen_sammeln(monkeypatch, "information")
    tab._automatisch_verteilen()
    pausen = [(s["richter_name"], b["start"].strftime("%H:%M"), b["unterbricht"]) for s in berechne_zeitplan_bloecke(conn)
              for b in s["bloecke"] if b["typ"] == "pause"]
    assert any(unterbricht for *_wer, unterbricht in pausen)
    for name, beginn, unterbricht in pausen:
        zeile = next(z for z in vorschau[0].splitlines() if z.startswith(f"{name}: {beginn} Uhr"))
        assert ("zwischen zwei Teams" in zeile) == bool(unterbricht)


def test_fruehere_feste_pause_unterbricht_erst_nach_dem_aendern(unterbrochen, monkeypatch):
    """Eine feste Pause aus Version 1.0.66 bleibt beim Öffnen, wo sie war."""
    tab, conn, bernd, _block, pause, _danach = unterbrochen
    conn.execute("UPDATE zeitplan_eintrag SET teilt_block = NULL")
    conn.commit()
    tab.aktualisieren()
    liste = tab._listen[1]
    assert liste.pausen_im_block() == {} and "beginnt erst 10:30" in "".join(liste.item(i).text() for i in range(liste.count()))
    _waehlen(liste, pause)
    _dialog(monkeypatch, PauseDialog)
    tab._eintrag_bearbeiten(liste)
    assert pause in tab._listen[1].pausen_im_block()


def test_bearbeiten_stellt_die_feste_pause_wieder_an_ihre_uhrzeit(unterbrochen, monkeypatch):
    """Verifikation 25.12.2026: Nach einer neuen Startzeit bleibt die Pause bei ihrem Block und beginnt zu spät."""
    tab, conn, bernd, block, pause, danach = unterbrochen
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="07:45")
    tab.aktualisieren()
    assert [e["id"] for e in list_zeitplan_eintraege(conn, bernd)] == [block, pause, danach]
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="08:00")
    conn.execute("UPDATE zeitplan_eintrag SET reihenfolge = CASE id WHEN ? THEN 0 WHEN ? THEN 1 ELSE 2 END "
                 "WHERE richter_id = ?", (danach, block, bernd))
    conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = 100 WHERE id = ?", (danach,))
    conn.commit()
    tab.aktualisieren()
    liste = tab._listen[1]
    assert "geplant 09:30" in "".join(liste.item(i).text() for i in range(liste.count()))
    _waehlen(liste, pause)
    _dialog(monkeypatch, PauseDialog)
    meldungen = meldungen_sammeln(monkeypatch, "information")
    tab._eintrag_bearbeiten(liste)
    assert [e["id"] for e in list_zeitplan_eintraege(conn, bernd)] == [danach, pause, block]
    assert len(meldungen) == 1 and "beginnt erst um 09:40 Uhr statt um 09:30 Uhr" in meldungen[0]


@pytest.mark.parametrize("fest, nennt_den_weg", [("09:25", False), ("09:24", True)])
def test_zeile_nennt_bearbeiten_ab_mehr_als_fuenf_minuten(plan, fest, nennt_den_weg):
    """Marco 25.12.2026: Der Plan ändert sich nicht von selbst, die Zeile nennt den Weg."""
    tab, conn, anna, _bernd = plan
    truemmer = list_zeitplan_eintraege(conn, anna)[1]["id"]
    conn.execute("UPDATE zeitplan_eintrag SET dauer_minuten = 5 WHERE id = ?", (truemmer,))  # 09:20-09:30
    pause = add_zeitplan_pause(conn, anna, dauer_minuten=10, bezeichnung="Mittagspause")
    conn.execute("UPDATE zeitplan_eintrag SET fest_um = ? WHERE id = ?", (fest, pause))
    conn.commit()
    tab.aktualisieren()
    texte = [tab._listen[0].item(i).text() for i in range(tab._listen[0].count())]
    assert any(f"geplant {fest}, beginnt" in t for t in texte)
    assert any("neu einordnen" in t for t in texte) == nennt_den_weg, texte


def test_zeile_nennt_bearbeiten_nur_wenn_es_hilft(unterbrochen, monkeypatch):
    tab, conn, _bernd, _block, pause, _danach = unterbrochen

    def zeile():
        tab.aktualisieren()
        liste = tab._listen[1]
        _waehlen(liste, pause)
        return next(liste.item(i).text() for i in range(liste.count()) if "Pause: " in liste.item(i).text())

    # Das laufende Team wird erst fertig: Neu einordnen änderte nichts.
    conn.execute("UPDATE zeitplan_eintrag SET fest_um = '09:20' WHERE id = ?", (pause,))
    conn.commit()
    assert zeile().endswith("(geplant 09:20, beginnt 09:30)")
    # Hinter dem ganzen Block, z. B. aus Version 1.0.66.
    conn.execute("UPDATE zeitplan_eintrag SET teilt_block = NULL WHERE id = ?", (pause,))
    conn.commit()
    hinweis = "geplant 09:20, beginnt erst 10:30 – mit „Bearbeiten…“ neu einordnen"
    assert zeile().endswith(f"({hinweis})")
    assert hinweis in tab.fuss.text_label.text()
    _dialog(monkeypatch, PauseDialog)
    meldungen_sammeln(monkeypatch, "information")
    tab._eintrag_bearbeiten(tab._listen[1])
    assert zeile().endswith("(geplant 09:20, beginnt 09:30)")


def test_neue_mittagspause_beginnt_genau(qtbot):
    """Marco 25.12.2026: „genau“ ist nur bei einer neuen Mittagspause vorbelegt, die eigene Wahl geht vor."""
    dialog = PauseDialog(None, neu=True)
    qtbot.addWidget(dialog)
    dialog.fuer_alle.setChecked(True)
    assert not dialog.genau.isChecked()  # ohne Namen, also eine kurze Pause
    dialog.bezeichnung.setText("mittagspause ")
    assert dialog.genau.isChecked()
    dialog.bezeichnung.setText("Kaffee")
    assert not dialog.genau.isChecked()
    dialog.bezeichnung.setText("Mittagspause")
    dialog.genau.click()
    dialog.bezeichnung.setText("Mittagspause ")
    assert not dialog.genau.isChecked()
    andere = PauseDialog(None, neu=True)
    qtbot.addWidget(andere)
    andere.bezeichnung.setText("Mittagspause")
    assert not andere.genau.isChecked()  # „Pause danach…“ nur bei diesem Richter
    andere.fuer_alle.setChecked(True)
    assert andere.genau.isChecked()
    bestehend = PauseDialog(None, bezeichnung="Mittagspause", beginn="12:10")
    qtbot.addWidget(bestehend)
    assert not bestehend.genau.isChecked()


def test_verteilen_neue_mittagspause_genau_bestehende_unveraendert(qtbot, plan, monkeypatch):
    from desktop_dialoge import VerteilenDialog

    tab, _conn, _anna, _bernd = plan
    meldungen_sammeln(monkeypatch, "information")
    gezeigt = []

    def bedienen(dialog, genau):
        qtbot.addWidget(dialog)
        gezeigt.append((dialog.mit_pause.isChecked(), dialog.pause_genau.isChecked()))
        dialog.mit_pause.setChecked(True)
        dialog.uhrzeit.setText("09:10")
        dialog.pause_genau.setChecked(genau)
        return QDialog.Accepted

    for genau in (False, True, True):
        monkeypatch.setattr(VerteilenDialog, "exec", lambda d, genau=genau: bedienen(d, genau))
        tab._automatisch_verteilen()
    assert gezeigt == [(False, True), (True, False), (True, True)]


def test_vorschau_rechnet_erst_nach_der_letzten_eingabe(qtbot):
    from desktop_dialoge import VerteilenDialog

    gerechnet = []
    dialog = VerteilenDialog(None, pause=("12:00", 45),
                             vorschau=lambda *werte: (gerechnet.append(werte), "Text")[1])
    qtbot.addWidget(dialog)
    dialog.show()
    # Das Fenster steht sofort da; bei einem großen Termin dauert die Rechnung einen Moment.
    assert gerechnet == []
    assert dialog.vorschau.text() == "Die Pausenzeiten werden berechnet …"
    qtbot.waitUntil(lambda: dialog.vorschau.text() == "Text")
    assert gerechnet == [("12:00", 45, False, False)]
    gerechnet.clear()
    assert dialog.vorschau._warten.interval() == 300
    for zeichen in ("11:0", "11:00", "11:3", "11:30"):
        dialog.uhrzeit.setText(zeichen)
    dialog.dauer_minuten.setValue(30)
    dialog.disziplin_einzeln.setChecked(True)
    assert gerechnet == []
    qtbot.waitUntil(lambda: gerechnet != [])
    qtbot.wait(400)
    assert gerechnet == [("11:30", 30, False, True)]
    dialog.dauer_minuten.setValue(60)
    dialog.accept()  # nach dem Schließen rechnet nichts mehr nach
    qtbot.wait(400)
    assert len(gerechnet) == 1


def test_haken_nur_ein_suchbereich_und_laengerer_tag(qtbot, plan, monkeypatch):
    """Marco 25.12.2026: Vorgabe aus, mit dem Termin gemerkt; danach steht da, wie viel später der Tag endet."""
    from db import zeitplan_disziplin_einzeln
    from desktop_dialoge import VerteilenDialog

    tab, conn, _anna, _bernd = plan
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="09:00")
    for i in range(6):
        _teilnehmer_anlegen(conn, nachname=f"G{i}", disziplin="Trümmerfeld", stufe=2, startnummer=70 + i,
                            gegenstand_2="Leder")
        _teilnehmer_anlegen(conn, nachname=f"H{i}", disziplin="Trümmerfeld", stufe=3, startnummer=80 + i,
                            gegenstand_2="Leder", gegenstand_3="Holz")
    gezeigt, meldungen = [], meldungen_sammeln(monkeypatch, "information")

    def bedienen(dialog, haken=None):
        qtbot.addWidget(dialog)
        gezeigt.append(dialog.disziplin_einzeln.isChecked())
        if haken is not None:
            dialog.disziplin_einzeln.setChecked(haken)
        return QDialog.Accepted

    monkeypatch.setattr(VerteilenDialog, "exec", bedienen)
    tab._automatisch_verteilen()
    assert "später" not in meldungen[-1]
    vorher = zeitplan_stand(conn)
    monkeypatch.setattr(VerteilenDialog, "exec", lambda d: bedienen(d, True))
    tab._automatisch_verteilen()
    assert "später, damit keine Disziplin bei zwei Richtern gleichzeitig läuft." in meldungen[-1]
    assert zeitplan_disziplin_einzeln(get_veranstaltung(conn))
    monkeypatch.setattr(VerteilenDialog, "exec", bedienen)
    tab._automatisch_verteilen()
    assert gezeigt == [False, False, True]
    monkeypatch.setattr(VerteilenDialog, "exec", lambda d: bedienen(d, False))
    tab._automatisch_verteilen()
    assert not zeitplan_disziplin_einzeln(get_veranstaltung(conn))
    assert {**zeitplan_stand(conn), "eintraege": 0} == {**vorher, "eintraege": 0}
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_disziplin_einzeln(get_veranstaltung(conn))


def test_satz_zum_laengeren_tag():
    from desktop_zeitplan import _laenger_satz

    for minuten, gruende, text in (
            (0, [], ""),
            (25, ["gleichzeitig"], "Der Tag endet 25 Minuten später, damit niemand gleichzeitig bei zwei Richtern steht."),
            (61, ["abstand", "disziplin"], "Der Tag endet 1 Stunde und 1 Minute später, damit zwischen zwei Starts mindestens "
             "15 Minuten liegen und keine Disziplin bei zwei Richtern gleichzeitig läuft."),
            (120, ["gleichzeitig", "abstand", "disziplin"], "Der Tag endet 2 Stunden später, damit niemand gleichzeitig bei "
             "zwei Richtern steht, zwischen zwei Starts mindestens 15 Minuten liegen und keine Disziplin bei zwei Richtern "
             "gleichzeitig läuft.")):
        assert _laenger_satz({"minuten": minuten, "gruende": gruende}, 15) == text


def test_eine_endzeit_auch_mit_pause_am_ende(plan):
    tab, conn, anna, _bernd = plan
    add_zeitplan_pause(conn, anna, 15, "Aufräumen")
    tab.aktualisieren()
    from PySide6.QtWidgets import QLabel

    assert tab.kopf.unterzeile_label.text().startswith("09:00 bis 09:55 Uhr")
    assert "bis 09:55" in [k.text() for k in tab._listen[0].parentWidget().findChildren(QLabel)]


def test_startzeit_mit_punkt_und_unsinn(qtbot, plan, monkeypatch):
    tab, conn, _anna, _bernd = plan
    tab.activateWindow()
    warnungen = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _p, titel, text: warnungen.append((titel, text)))

    def tippen(text):
        tab.zeitplan_start.setFocus()
        tab.zeitplan_start.selectAll()
        qtbot.keyClicks(tab.zeitplan_start, text)

    tippen("8.30")
    tab.mindestabstand.setFocus()
    assert tab.zeitplan_start.text() == "08:30" and get_veranstaltung(conn)["zeitplan_start"] == "08:30"
    tippen("1015x")
    tab.mindestabstand.setFocus()
    assert tab.zeitplan_start.text() == "08:30" and warnungen == []
    assert tab.fuss.meldung() == "„1015x“ ist keine Uhrzeit. Der Zeitplan beginnt weiter um 08:30 Uhr."
    tab.start_speichern_btn.click()  # der Klick, mit dem das Feld verlassen wurde
    assert len(warnungen) == 1 and "1015x" in warnungen[0][1]
    tab.start_speichern_btn.click()
    assert len(warnungen) == 1 and get_veranstaltung(conn)["zeitplan_start"] == "08:30"

    tippen("99")
    qtbot.keyClick(tab.zeitplan_start, Qt.Key_Return)
    assert len(warnungen) == 2 and tab.zeitplan_start.text() == "99"  # noch im Feld: zum Verbessern stehen lassen
