"""GUI-Tests: „Rückgängig“ im Zeitplan (Marco 24.12.2026, Frage 2).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import os
import random
import sqlite3
from contextlib import closing

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox
from db import (
    ALLE_DISZIPLINEN,
    add_zeitplan_pause,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    berechne_zeitplan,
    get_veranstaltung,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    set_veranstaltung,
    zeitplan_stand,
)
from desktop_zeitplan import ZeitplanTab
from gui_hilfen import *  # noqa: F401,F403


def _datei(pfad: str) -> dict:
    """Der ganze Inhalt der Termin-Datei über eine zweite Verbindung."""
    with closing(sqlite3.connect(pfad)) as zweite:
        tabellen = [z[0] for z in zweite.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")]
        return {t: sorted(zweite.execute(f'SELECT * FROM "{t}"').fetchall(), key=repr) for t in tabellen}


def _teilnehmer_feld(conn, teilnehmer_id: int, **felder) -> None:
    for name, wert in felder.items():
        conn.execute(f"UPDATE teilnehmer SET {name} = ? WHERE id = ?", (wert, teilnehmer_id))
    conn.commit()


@pytest.fixture
def plan(qtbot, termin, monkeypatch):
    """Zwei Richter mit Plan, die Ansicht dazu und der Pfad der Datei."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="V", datum="2026-11-14", zeitplan_start="09:00")
    for nr in range(1, 5):
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=nr)
    _teilnehmer_anlegen(conn, nachname="D5", startnummer=5, art="DK", disziplin=None)
    _teilnehmer_anlegen(conn, nachname="E6", startnummer=6, disziplin="Trümmerfeld")
    anna, bernd = add_zeitplan_richter(conn, "Anna"), add_zeitplan_richter(conn, "Bernd")
    add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Flächensuche", 10)
    add_zeitplan_pause(conn, anna, 20, "Kaffee")
    add_zeitplan_pruefungsblock(conn, anna, "ED", 1, "Trümmerfeld", 12)
    add_zeitplan_pruefungsblock(conn, bernd, "DK", 1, "Flächensuche", 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    qtbot.waitExposed(tab)
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)
    for art in ("information", "warning"):
        meldungen_sammeln(monkeypatch, art)
    return tab, conn, pfad


def _liste(tab, name):
    return next(lw for lw in tab._listen if lw.richter == name)


def _waehlen(tab, name, eintrag_id):
    liste = _liste(tab, name)
    zeile = next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id)
    liste.setCurrentRow(zeile)
    return liste


def test_automatisch_verteilen_samt_mittagspause_ist_ein_schritt(qtbot, plan, monkeypatch):
    tab, conn, pfad = plan
    vorher, zeiten = _datei(pfad), berechne_zeitplan(conn)
    assert not tab.rueckgaengig_btn.isEnabled()
    verteilen_dialog_bestaetigen(monkeypatch, pause=("09:20", 30))
    tab._automatisch_verteilen()
    assert _datei(pfad) != vorher
    assert tab.fuss.meldung().startswith("Zeitplan erstellt")
    assert tab.fuss.rueckgaengig_knopf.isVisible()

    tab.fuss.rueckgaengig_knopf.click()
    assert _datei(pfad) == vorher and berechne_zeitplan(conn) == zeiten
    assert tab.fuss.meldung() == "Rückgängig gemacht: Automatisch verteilen."
    assert tab.fuss.rueckgaengig_knopf.isHidden() and not tab.rueckgaengig_btn.isEnabled()
    assert tab._mittagspause_vorschlag() is None  # auch die gemerkte Wunschzeit ist wieder die alte
    # genau eine Ebene
    tab._rueckgaengig_ausfuehren()
    assert _datei(pfad) == vorher


def test_entfernen_kommt_mit_strg_z_an_dieselbe_stelle_zurueck(qtbot, plan):
    tab, conn, pfad = plan
    vorher = _datei(pfad)
    anna = list_zeitplan_richter(conn)[0]["id"]
    pause = list_zeitplan_eintraege(conn, anna)[1]["id"]
    liste = _waehlen(tab, "Anna", pause)
    tab._eintrag_entfernen(liste)
    assert tab.fuss.meldung() == "„Kaffee“ bei Anna entfernt." and tab.fuss.rueckgaengig_knopf.isVisible()
    tab.aktualisieren()  # Ansicht gewechselt und zurück
    assert tab.fuss.rueckgaengig_knopf.isVisible()

    tab.activateWindow()
    _liste(tab, "Anna").setFocus()
    qtbot.keyClick(_liste(tab, "Anna"), Qt.Key_Z, Qt.ControlModifier)
    assert _datei(pfad) == vorher
    assert tab.fuss.meldung() == "Rückgängig gemacht: Entfernen von „Kaffee“ bei Anna."
    assert tab._gewaehlte_liste().gewaehlter_eintrag() == pause


def test_verfaellt_wenn_der_plan_anderswo_geaendert_wurde(plan):
    tab, conn, pfad = plan
    anna = list_zeitplan_richter(conn)[0]["id"]
    tab._eintrag_verschieben(_waehlen(tab, "Anna", list_zeitplan_eintraege(conn, anna)[1]["id"]), -1)
    assert tab.rueckgaengig_btn.isEnabled()
    with closing(sqlite3.connect(pfad)) as zweite:
        zweite.execute("UPDATE zeitplan_eintrag SET dauer_minuten = 33 WHERE typ = 'pause'")
        zweite.commit()
    stand = _datei(pfad)
    tab._rueckgaengig_ausfuehren()  # die Ansicht wusste davon noch nichts
    assert _datei(pfad) == stand
    assert tab.fuss.meldung() == ("Rückgängig geht nicht mehr: Der Zeitplan wurde inzwischen an anderer Stelle "
                                  "geändert.")
    assert not tab.rueckgaengig_btn.isEnabled()


@pytest.mark.parametrize("aenderung", [
    lambda conn: _teilnehmer_feld(conn, 1, keine_teilnahme=1),
    lambda conn: conn.execute("DELETE FROM teilnehmer WHERE id = 1"),
    lambda conn: _teilnehmer_feld(conn, 1, disziplin="Trümmerfeld"),
    lambda conn: _teilnehmer_feld(conn, 1, startnummer=77),
], ids=["zurückgezogen", "gelöscht", "umgemeldet", "Startnummer"])
def test_verfaellt_bei_geaenderten_meldungen(plan, aenderung):
    """Aus den Starts ergeben sich Belegung und Zeiten: Der alte Plan wäre nicht mehr derselbe."""
    tab, conn, pfad = plan
    anna = list_zeitplan_richter(conn)[0]["id"]
    tab._eintrag_entfernen(_waehlen(tab, "Anna", list_zeitplan_eintraege(conn, anna)[1]["id"]))
    aenderung(conn)
    conn.commit()
    stand = _datei(pfad)
    tab.aktualisieren()
    grund = "Rückgängig geht nicht mehr: Meldungen oder Startnummern haben sich inzwischen geändert."
    assert not tab.rueckgaengig_btn.isEnabled() and tab.rueckgaengig_btn.toolTip() == grund
    assert "entfernt" in tab.fuss.meldung() and tab.fuss.rueckgaengig_knopf.isHidden()
    tab._rueckgaengig_ausfuehren()  # Strg+Z sagt, warum nichts passiert
    assert tab.fuss.meldung() == grund and _datei(pfad) == stand


def test_andere_aenderungen_bleiben_beim_zuruecknehmen_erhalten(plan):
    tab, conn, pfad = plan
    anna = list_zeitplan_richter(conn)[0]["id"]
    vorher = zeitplan_stand(conn)
    tab._eintrag_entfernen(_waehlen(tab, "Anna", list_zeitplan_eintraege(conn, anna)[0]["id"]))
    _teilnehmer_feld(conn, 2, nachname="Neu", bezahlt=1)
    conn.execute("UPDATE veranstaltung SET verein = 'Anderer', wertungsrichter_1 = 'Carla' WHERE id = 1")
    conn.commit()
    tab.aktualisieren()
    tab._rueckgaengig_ausfuehren()
    assert zeitplan_stand(conn) == vorher
    assert get_veranstaltung(conn)["verein"] == "Anderer"
    assert get_veranstaltung(conn)["wertungsrichter_1"] == "Carla"
    with closing(sqlite3.connect(pfad)) as zweite:
        assert zweite.execute("SELECT nachname, bezahlt FROM teilnehmer WHERE id = 2").fetchone() == ("Neu", 1)


def test_felder_zeigen_den_alten_wert_und_speichern_ihn_nicht_wieder(qtbot, plan):
    tab, conn, pfad = plan
    vorher = _datei(pfad)
    tab.activateWindow()
    feld = tab.zeitplan_start
    feld.setFocus()
    feld.selectAll()
    qtbot.keyClicks(feld, "10:15")
    qtbot.keyClick(feld, Qt.Key_Z, Qt.ControlModifier)  # gehört noch der eigenen Eingabe
    assert _datei(pfad) == vorher and feld.text() != "10:15"
    feld.selectAll()
    qtbot.keyClicks(feld, "10:15")
    qtbot.keyClick(feld, Qt.Key_Return)
    assert get_veranstaltung(conn)["zeitplan_start"] == "10:15"
    qtbot.keyClick(feld, Qt.Key_Z, Qt.ControlModifier)
    assert feld.text() == "09:00" and _datei(pfad) == vorher
    assert tab.fuss.meldung() == "Rückgängig gemacht: Ändern der Startzeit."
    feld.editingFinished.emit()
    assert _datei(pfad) == vorher

    abstand = tab.mindestabstand
    abstand.setFocus()
    abstand.selectAll()
    qtbot.keyClicks(abstand, "25")
    qtbot.keyClick(abstand, Qt.Key_Return)
    assert get_veranstaltung(conn)["dk_mindestabstand"] == "25"
    qtbot.keyClick(abstand, Qt.Key_Z, Qt.ControlModifier)
    assert abstand.value() == 10 and _datei(pfad) == vorher
    assert tab.fuss.meldung() == "Rückgängig gemacht: Ändern des Mindestabstands."


def test_meldung_ohne_aenderung_bietet_kein_rueckgaengig_an(plan):
    """„9:00“ statt „09:00“ ändert nichts: Der Knopf an der Meldung nähme sonst einen älteren Schritt zurück."""
    tab, conn, _pfad = plan
    anna = list_zeitplan_richter(conn)[0]["id"]
    tab._eintrag_verschieben(_waehlen(tab, "Anna", list_zeitplan_eintraege(conn, anna)[1]["id"]), -1)
    tab.zeitplan_start.setText("9:00")
    tab._start_speichern()
    assert tab.fuss.meldung() == "Zeitplan-Startzeit gespeichert." and tab.fuss.rueckgaengig_knopf.isHidden()
    assert tab.rueckgaengig_btn.isEnabled()  # oben gilt weiter das Verschieben
    tab.zeitplan_start.setText("9:30")
    tab._start_speichern()
    assert tab.fuss.rueckgaengig_knopf.isVisible()


def test_scheitert_das_zuruecknehmen_bleibt_alles_wie_es_ist(plan, monkeypatch):
    tab, conn, pfad = plan
    vorher = _datei(pfad)
    anna = list_zeitplan_richter(conn)[0]["id"]
    tab._eintrag_entfernen(_waehlen(tab, "Anna", list_zeitplan_eintraege(conn, anna)[1]["id"]))
    entfernt = _datei(pfad)
    fehler = meldungen_sammeln(monkeypatch, "critical")
    conn.execute("CREATE TEMP TRIGGER sperre BEFORE UPDATE ON veranstaltung BEGIN SELECT RAISE(ABORT, 'voll'); END")
    tab._rueckgaengig_ausfuehren()
    assert len(fehler) == 1 and "nicht rückgängig machen" in fehler[0]
    assert _datei(pfad) == entfernt
    conn.execute("DROP TRIGGER sperre")
    assert tab.rueckgaengig_btn.isEnabled()  # ein zweiter Versuch geht
    tab._rueckgaengig_ausfuehren()
    assert _datei(pfad) == vorher


def test_scheitert_die_mittagspause_laesst_sich_das_verteilen_trotzdem_zuruecknehmen(plan, monkeypatch):
    tab, _conn, pfad = plan
    vorher = _datei(pfad)
    verteilen_dialog_bestaetigen(monkeypatch, pause=("09:20", 30))

    def _voll(*_a, **_k):
        raise sqlite3.OperationalError("voll")

    monkeypatch.setattr("desktop_zeitplan.add_zeitplan_pause_bei_allen", _voll)
    assert meldungen_sammeln(monkeypatch, "critical") == []
    tab._automatisch_verteilen()
    assert _datei(pfad) != vorher
    tab._rueckgaengig_ausfuehren()
    assert _datei(pfad) == vorher


def test_knopf_mit_der_tastatur_setzt_sie_danach_in_den_plan(qtbot, plan):
    """Der gesperrte Knopf gäbe die Tastatur sonst an „Automatisch verteilen…“ weiter."""
    from PySide6.QtWidgets import QApplication

    tab, conn, _pfad = plan
    anna = list_zeitplan_richter(conn)[0]["id"]
    pause = list_zeitplan_eintraege(conn, anna)[1]["id"]
    tab._eintrag_entfernen(_waehlen(tab, "Anna", pause))
    tab.activateWindow()
    tab.rueckgaengig_btn.setFocus()
    qtbot.keyClick(tab.rueckgaengig_btn, Qt.Key_Space)
    qtbot.waitUntil(lambda: QApplication.focusWidget() is _liste(tab, "Anna"), timeout=WARTEZEIT_MS)
    assert tab.fuss.meldung().startswith("Rückgängig gemacht")
    assert tab._gewaehlte_liste().gewaehlter_eintrag() == pause


def test_grossansicht_zeigt_was_zurueckkommt(plan):
    tab, conn, _pfad = plan
    _anna, bernd = list_zeitplan_richter(conn)
    tab._richter_loeschen(bernd["id"], "Bernd")
    tab._gross_anzeigen(_anna["id"])
    tab._rueckgaengig_ausfuehren()
    assert [lw.richter for lw in tab._listen] == ["Anna", "Bernd"]


# --- Zufallsfolgen ------------------------------------------------------------------------------

def _zufallsaktion(tab, conn, rng, monkeypatch) -> str:
    """Eine zufällige Aktion der Ansicht mit zufälligen Antworten der Fenster."""
    richter = list_zeitplan_richter(conn)
    aktion = rng.choice(["verteilen", "hoch", "ziehen", "umziehen", "umziehen", "entfernen", "pause", "pause_alle",
                         "block", "bearbeiten", "start", "abstand", "dauer", "neu", "name", "spalte", "loeschen"])
    if not richter:
        aktion = "neu"
    r = rng.choice(richter) if richter else None
    eintraege = [e["id"] for e in list_zeitplan_eintraege(conn, r["id"])] if r else []
    if aktion in ("hoch", "ziehen", "umziehen", "entfernen", "bearbeiten") and not eintraege:
        aktion = "pause"
    zeit = f"{rng.randint(9, 11):02d}:{rng.choice((0, 5, 20, 45)):02d}"
    rueckfragen_beantworten(monkeypatch, rng.choice((QMessageBox.Yes, QMessageBox.Yes, QMessageBox.No)))
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getText", lambda *a, **k: (rng.choice("ABCDE"), True))
    monkeypatch.setattr("desktop_zeitplan.QInputDialog.getInt", lambda *a, **k: (rng.randint(1, 30), True))
    if aktion == "verteilen":
        verteilen_dialog_bestaetigen(monkeypatch, pause=rng.choice((None, (zeit, 30))))
        tab._automatisch_verteilen()
    elif aktion == "hoch":
        tab._eintrag_verschieben(_waehlen_id(tab, r["id"], rng.choice(eintraege)), rng.choice((-1, 1)))
    elif aktion == "ziehen":
        tab._eintrag_ziehen(r["id"], rng.choice(eintraege), rng.choice(eintraege))
    elif aktion == "umziehen":
        ziel = rng.choice(richter)["id"]  # der eigene Richter gilt als „inzwischen geändert“
        dort = [e["id"] for e in list_zeitplan_eintraege(conn, ziel)]
        monkeypatch.setattr("desktop_zeitplan.QMessageBox.information", lambda *a: None)
        tab._eintrag_umziehen(rng.choice(eintraege), ziel, rng.choice([None, *dort]), nach_uhrzeit=rng.random() < 0.5)
    elif aktion == "entfernen":
        tab._eintrag_entfernen(_waehlen_id(tab, r["id"], rng.choice(eintraege)))
    elif aktion in ("pause", "pause_alle"):
        monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(
            rng.randint(5, 60), rng.choice(("Mittagspause", "Kaffee", None)),
            uhrzeit=zeit if aktion == "pause_alle" else None, genau=rng.random() < 0.6))
        tab._pause_hinzufuegen(r["id"], next(lw for lw in tab._listen if lw.richter_id == r["id"]))
    elif aktion == "bearbeiten":
        monkeypatch.setattr("desktop_zeitplan.PauseDialog", _pause_dialog_attrappe(
            rng.randint(5, 60), "Anders", uhrzeit=zeit, genau=rng.random() < 0.7))  # festlegen, ändern oder lösen
        tab._eintrag_bearbeiten(_waehlen_id(tab, r["id"], rng.choice(eintraege)))
    elif aktion == "block":
        class _Dialog:
            def __init__(self, *_a, **_k):
                pass

            def werte(self):
                return {"art": "ED", "stufe": 1, "disziplin": rng.choice(ALLE_DISZIPLINEN), "dauer_minuten": 9}

        monkeypatch.setattr("desktop_zeitplan.PruefungsblockDialog", _Dialog)
        monkeypatch.setattr("desktop_zeitplan._ausfuehren", lambda _d: QDialog.Accepted)
        tab._pruefungsblock_hinzufuegen(r["id"])
    elif aktion == "start":
        tab.zeitplan_start.setText(zeit)
        tab._start_speichern()
    elif aktion == "abstand":
        bisher = tab.mindestabstand.value()  # mehrere Pfeilklicke und Verlassen des Feldes: ein Schritt
        for wert in rng.sample([w for w in range(61) if w != bisher], rng.randint(1, 3)):
            tab.mindestabstand.setValue(wert)
        tab.mindestabstand.editingFinished.emit()
    elif aktion == "dauer":
        tab.standard_dauer.setValue(rng.choice([w for w in range(5, 31) if w != tab.standard_dauer.value()]))
        tab.standard_dauer.editingFinished.emit()
    elif aktion == "neu":
        tab._richter_hinzufuegen()
    elif aktion == "name":
        tab._richter_umbenennen(r["id"])
    elif aktion == "spalte":
        tab._richter_verschieben(r["id"], rng.choice((-1, 1)))
    else:
        tab._richter_loeschen(r["id"], r["name"])
    return aktion


def _waehlen_id(tab, richter_id, eintrag_id):
    liste = next(lw for lw in tab._listen if lw.richter_id == richter_id)
    zeile = next(i for i in range(liste.count()) if liste.item(i).data(Qt.UserRole) == eintrag_id)
    liste.setCurrentRow(zeile)
    return liste


@pytest.mark.parametrize("saat", range(int(os.environ.get("SHS_ZUFALL_AB", 0)), int(os.environ.get("SHS_ZUFALL_BIS", 4))))
def test_zufallsfolgen_kommen_vollstaendig_zurueck(plan, monkeypatch, saat):
    """Nach jeder Aktion: Rückgängig stellt die ganze Datei (über eine zweite Verbindung gelesen) und alle
    berechneten Zeiten her; wo nichts geändert wurde, bleibt der letzte Schritt gemerkt."""
    tab, conn, pfad = plan
    rng = random.Random(saat)
    letzter: dict | None = None  # Stand vor dem zuletzt gemerkten Schritt
    geprueft = 0
    for nr in range(40):
        vorher, zeiten = _datei(pfad), berechne_zeitplan(conn)
        aktion = _zufallsaktion(tab, conn, rng, monkeypatch)
        geaendert = _datei(pfad) != vorher
        if geaendert:
            letzter = vorher
        assert tab.rueckgaengig_btn.isEnabled() == (letzter is not None), (saat, nr, aktion)
        if letzter is not None and rng.random() < 0.6:
            tab._rueckgaengig_ausfuehren()
            assert _datei(pfad) == letzter, (saat, nr, aktion)
            if geaendert:
                assert berechne_zeitplan(conn) == zeiten, (saat, nr, aktion)
            assert tab.zeitplan_start.text() == get_veranstaltung(conn)["zeitplan_start"]
            assert not tab.rueckgaengig_btn.isEnabled()
            letzter = None
            geprueft += 1
    assert geprueft > 10
