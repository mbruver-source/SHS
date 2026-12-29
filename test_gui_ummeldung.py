"""GUI-Tests: Rückfrage bei später Ummeldung in eine andere Leistungsklasse (neue PO 6.1,
Marco 15.12.2026: Rückfrage, keine Sperre, nur ab der neuen PO)."""

from __future__ import annotations

import datetime

import pytest
from PySide6.QtCore import QPoint
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

import desktop_darstellung
import desktop_dialoge_teilnehmer
import desktop_web
from db import DISZIPLIN_SPALTEN, eintragen_ergebnis, list_teilnehmer, setze_ergebnis_status
from desktop_dialoge import TeilnehmerDialog
from desktop_dialoge_teilnehmer import _folge_des_wechsels
from desktop_teilnehmer import TeilnehmerTab
from gui_hilfen import *  # noqa: F401,F403

PRUEFUNG = datetime.date(2027, 3, 13)
TITEL = "Ummeldung zu spät"


def _heute_setzen(monkeypatch, heute: datetime.date) -> None:
    monkeypatch.setattr(desktop_dialoge_teilnehmer, "_heute", lambda: heute)


def _bearbeiten_dialog(qtbot, conn, stichtag=PRUEFUNG.isoformat()):
    """Dialog für einen bestehenden ED-LK-1-Teilnehmer; `gespeichert` sammelt die Speicheraufrufe."""
    gespeichert = []
    dialog = TeilnehmerDialog(
        vorhandener=_vorhandener_ed_teilnehmer(conn, 5), vergebene_nummern=set(),
        stichtag=stichtag, speichern=gespeichert.append,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, gespeichert


@pytest.mark.parametrize("tage_vorher, gefragt", [(30, False), (6, False), (5, True), (0, True), (-2, True)])
def test_ummeldung_fragt_ab_fuenf_tagen_vor_der_pruefung(qtbot, conn, monkeypatch, tage_vorher, gefragt):
    """Genau 6 Tage vorher ist noch rechtzeitig; 5 Tage, der Prüfungstag und danach fragen."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=tage_vorher))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel_vorgabe")
    dialog._pruefen_und_akzeptieren()
    assert fragen == ([(TITEL, QMessageBox.No)] if gefragt else [])
    assert dialog.result() == QDialog.Accepted and len(gespeichert) == 1


def test_ummeldung_fragt_auch_bei_altem_datumsformat(qtbot, conn, monkeypatch):
    """Funktionstest 16.12.2026 (N1): Ein Prüfungsdatum in der Altform früher Versionen („13.3.27“) zählt wie
    „2027-03-13“, sonst entfiele die Rückfrage."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, _ = _bearbeiten_dialog(qtbot, conn, stichtag="13.3.27")
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel_vorgabe")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [(TITEL, QMessageBox.No)]


def test_ummeldung_wortlaut_und_nein_bleibt_im_dialog(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("3")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="text")
    dialog._pruefen_und_akzeptieren()
    # A9 (UX-Test 12/2026): Wortlaut nennt PO 6.1 und dass die Prüfungsleitung entscheidet.
    assert fragen == ["Ummeldung weniger als 6 Tage vor der Prüfung (PO 6.1). Ob sie noch angenommen wird, "
                      "entscheidet die Prüfungsleitung. Trotzdem ändern?"]
    assert dialog.result() != QDialog.Accepted and gespeichert == [] and dialog.isVisible()
    assert dialog.stufe.currentText() == "3"  # Eingabe bleibt stehen
    qtbot.waitUntil(dialog.stufe.hasFocus, timeout=WARTEZEIT_MS)


def test_ohne_wechsel_der_leistungsklasse_keine_rueckfrage(qtbot, conn, monkeypatch):
    """Andere Änderungen (auch eine andere Disziplin in derselben LK) fragen nicht."""
    _heute_setzen(monkeypatch, PRUEFUNG)
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn)
    dialog.vorname.setText("Anders")
    dialog.disziplin.setCurrentText("Flächensuche")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and len(gespeichert) == 1


def test_neuer_teilnehmer_keine_rueckfrage(qtbot, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG)
    dialog = _teilnehmer_dialog_ausgefuellt(qtbot, stichtag=PRUEFUNG.isoformat())
    dialog.stufe.setCurrentText("3")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and dialog.result() == QDialog.Accepted


@pytest.mark.parametrize("stichtag", ["2026-12-31", None, "kein Datum"])
def test_alte_po_oder_ohne_datum_keine_rueckfrage(qtbot, conn, monkeypatch, stichtag):
    _heute_setzen(monkeypatch, datetime.date(2026, 12, 30))
    dialog, gespeichert = _bearbeiten_dialog(qtbot, conn, stichtag=stichtag)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert TITEL not in fragen and len(gespeichert) == 1


#: Bereiche wie bei einem echten Termin; im Bereich von Trümmer LK 2 sind 21 und 22 schon vergeben.
BEREICHE = {"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (21, 40), "ED2-Flächensuche": (61, 80)}


def _ummelde_dialog(qtbot, conn, bereiche=BEREICHE, vergeben=frozenset({21, 22}), **kwargs):
    """Bearbeiten von Rex (Trümmer LK 1, Nr. 5); `gespeichert` sammelt die Speicheraufrufe."""
    gespeichert = []
    dialog = TeilnehmerDialog(
        vorhandener=_vorhandener_ed_teilnehmer(conn, 5), vergebene_nummern=set(vergeben), bereiche=bereiche,
        stichtag=PRUEFUNG.isoformat(), speichern=gespeichert.append, **kwargs,
    )
    qtbot.addWidget(dialog)
    dialog.show()
    return dialog, gespeichert


def test_ummeldung_vergibt_freie_nummer_im_neuen_bereich_ohne_bereichsfrage(qtbot, conn, monkeypatch):
    """Funktionstest 16.12.2026 (V3): Wechsel in eine andere Prüfung - die kleinste freie Nummer der neuen Prüfung
    statt der Rückfrage „Startnummer außerhalb des Bereichs“; zurück in der alten Prüfung wieder die alte Nummer."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, gespeichert = _ummelde_dialog(qtbot, conn)
    assert not dialog.startnummer_hinweis.isVisible()
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 23
    assert dialog.startnummer_hinweis.isVisible()
    assert dialog.startnummer_hinweis.text() == (
        "Neue Startnummer 23 aus dem Bereich 21–40 für „Trümmer LK 2“ (bisher 5). Nur falls die Richter schon im "
        "Browser Ergebnisse erfassen (Termin im Web veröffentlicht): erst die Ergebnisse aus dem Web holen, dann die "
        "Prüfung ändern und danach neu veröffentlichen. Bis dahin dürfen die Richter nichts eintragen.")
    assert not dialog.web_hinweis.isVisible()
    dialog.stufe.setCurrentText("1")
    assert dialog.startnummer.value() == 5 and not dialog.startnummer_hinweis.isVisible()
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [] and dialog.result() == QDialog.Accepted
    assert gespeichert[0].ergebnis().startnummer == 23


@pytest.mark.parametrize("hat_ergebnisse", [False, True])
def test_web_hinweis_bei_jedem_wechsel_eines_veroeffentlichten_termins(qtbot, conn, monkeypatch, hat_ergebnisse):
    """Marco 23.12.2026: Der Hinweis kommt auch ohne Ergebnisse in der Datei (im Web können welche liegen), ersetzt
    den „Nur falls“-Satz zur Nummer und verschwindet beim Zurückwechseln."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _ = _ummelde_dialog(qtbot, conn, im_web=True, hat_ergebnisse=hat_ergebnisse)
    assert not dialog.web_hinweis.isVisible()
    dialog.stufe.setCurrentText("2")
    assert dialog.web_hinweis.isVisible()
    assert dialog.web_hinweis.text() == (
        "Der Termin steht im Web: Ergebnisse dieses Teams werden von dort nur übernommen, wenn die Prüfung hier und "
        "im Web dieselbe ist. Deshalb erst die Ergebnisse aus dem Web holen, dann die Prüfung ändern und danach neu "
        "veröffentlichen. Bis dahin dürfen die Richter nichts eintragen.")
    if not hat_ergebnisse:
        assert dialog.startnummer_hinweis.text() == (
            "Neue Startnummer 23 aus dem Bereich 21–40 für „Trümmer LK 2“ (bisher 5).")
    dialog.stufe.setCurrentText("1")
    assert not dialog.web_hinweis.isVisible()


@pytest.mark.parametrize("feld, wert, zurueck", [("disziplin", "Flächensuche", "Trümmerfeld"), ("art", "DK", "ED"), ("stufe", "3", "1")])
@pytest.mark.parametrize("schrift", ["normal", "sehr_gross"])
def test_web_hinweis_bei_jedem_einzelnen_feld_und_ohne_verschieben(
        qtbot, conn, darstellung_speicher, schrift, feld, wert, zurueck):
    """Das bediente Feld bleibt im Fenster stehen, wenn der Hinweis erscheint. Mit der Darstellung des Programms statt
    der zufälligen des Tests davor. Gemessen wird nach der Ereignisschleife: Ein bloßes layout().activate() zeigt einen
    Zwischenstand, in dem die Scrollfläche noch die alte Höhe hat und alle Zeilen gestaucht sind."""
    darstellung_speicher["schrift"] = schrift
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog, _ = _ummelde_dialog(qtbot, conn, bereiche={}, im_web=True)
    bedient = getattr(dialog, feld)

    def lage():
        for _ in range(3):  # Anforderungen an das Layout laufen über mehrere Ebenen
            QApplication.processEvents()
        return [f.mapTo(dialog, QPoint(0, 0)).y() for f in (bedient, dialog.disziplin)]

    vorher = lage()
    bedient.setCurrentText(wert)
    assert lage() == vorher
    assert dialog.web_hinweis.isVisible()
    assert dialog.web_hinweis.y() > dialog.disziplin.y()
    getattr(dialog, feld).setCurrentText(zurueck)
    assert not dialog.web_hinweis.isVisible()


def test_neuer_teilnehmer_ohne_web_hinweis(qtbot):
    dialog = TeilnehmerDialog(stichtag=PRUEFUNG.isoformat(), im_web=True)
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.stufe.setCurrentText("2")
    assert not dialog.web_hinweis.isVisible()


def test_web_hinweis_auch_ohne_startnummer(qtbot, conn, monkeypatch):
    dialog, _ = _ummelde_dialog(qtbot, conn, im_web=True)
    dialog.startnummer_unbekannt.setChecked(True)
    dialog.stufe.setCurrentText("2")
    assert dialog.web_hinweis.isVisible() and not dialog.startnummer_hinweis.isVisible()


def test_ummeldung_mit_ergebnissen_behaelt_die_nummer(qtbot, conn, monkeypatch):
    """Marco 16.12.2026: Mit gespeicherten Ergebnissen keine neue Nummer von selbst, nur ein Hinweis."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _ = _ummelde_dialog(qtbot, conn, hat_ergebnisse=True)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 5
    assert dialog.startnummer_hinweis.isVisible()
    assert dialog.startnummer_hinweis.text() == (
        "Startnummer 5 bleibt, weil schon Ergebnisse gespeichert sind; sie liegt außerhalb des Bereichs 21–40 "
        "für „Trümmer LK 2“.")
    dialog.stufe.setCurrentText("1")
    assert not dialog.startnummer_hinweis.isVisible()


def test_spaete_ummeldung_fragt_nur_nach_der_frist(qtbot, conn, monkeypatch):
    """Die Ummeldungs-Rückfrage (neue PO, weniger als 6 Tage) bleibt; die Bereichsfrage kommt nicht mehr davor."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=2))
    dialog, gespeichert = _ummelde_dialog(qtbot, conn)
    dialog.stufe.setCurrentText("2")
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [TITEL] and gespeichert[0].ergebnis().startnummer == 23


def test_ummeldung_ueber_die_auswahl_pruefung(qtbot, conn, monkeypatch):
    """Über die Auswahl „Prüfung“ ändern sich Art, LK und Disziplin nacheinander - am Ende zählt die neue Prüfung."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn, angebotene={"ED1-Trümmerfeld", "ED2-Flächensuche"})
    dialog.pruefung_auswahl.setCurrentIndex(dialog.pruefung_auswahl.findData("ED2-Flächensuche"))
    assert dialog.startnummer.value() == 61


@pytest.mark.parametrize("bereiche, vergeben, frage", [
    # Bereich der neuen Prüfung voll: Nummer bleibt, die Bereichsfrage wie bisher
    ({"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (21, 22)}, {21, 22}, "Startnummer außerhalb des Bereichs"),
    # neue Prüfung ohne Bereich: Nummer bleibt, keine Frage
    ({"ED1-Trümmerfeld": (1, 20)}, set(), None),
    # alte Nummer passt auch in den neuen Bereich: bleibt
    ({"ED1-Trümmerfeld": (1, 20), "ED2-Trümmerfeld": (1, 40)}, set(), None),
])
def test_ummeldung_behaelt_nummer_ohne_freien_platz(qtbot, conn, monkeypatch, bereiche, vergeben, frage):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn, bereiche=bereiche, vergeben=vergeben)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 5 and not dialog.startnummer_hinweis.isVisible()
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, merke="titel")
    dialog._pruefen_und_akzeptieren()
    assert fragen == ([frage] if frage else [])


def test_ummeldung_laesst_von_hand_geaenderte_nummer_stehen(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, _gespeichert = _ummelde_dialog(qtbot, conn)
    dialog.startnummer.setValue(33)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer.value() == 33 and not dialog.startnummer_hinweis.isVisible()


def test_ummeldung_ohne_startnummer_bleibt_ohne(qtbot, conn, monkeypatch):
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    gespeichert = []
    dialog = TeilnehmerDialog(vorhandener=_vorhandener_ed_teilnehmer(conn, None), vergebene_nummern=set(),
                              bereiche=BEREICHE, stichtag=PRUEFUNG.isoformat(), speichern=gespeichert.append)
    qtbot.addWidget(dialog)
    dialog.stufe.setCurrentText("2")
    assert dialog.startnummer_unbekannt.isChecked()
    dialog._pruefen_und_akzeptieren()
    assert gespeichert[0].ergebnis().startnummer is None


def test_heute_ist_das_echte_tagesdatum():
    assert desktop_dialoge_teilnehmer._heute() == datetime.date.today()


T, F, B = "Trümmerfeld", "Flächensuche", "Behältnisstrecke"
ANFANG = "Für dieses Team sind schon Ergebnisse eingetragen. Sie bleiben gespeichert.\n\n"
ENDE = "\n\nPrüfung trotzdem ändern?"


def _bearbeiten_im_reiter(qtbot, conn, monkeypatch, aendern, antwort, bewertet=(), status=None, art="DK", disziplin=None,
                          pfad=None):
    """Der ganze Weg über den Reiter „Teilnehmer“: Team in LK 1 anlegen, bewerten, bearbeiten, speichern.
    Liefert (Texte der Fragen, Dialog, gespeicherter Teilnehmer)."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    teilnehmer_id = _teilnehmer_anlegen(conn, art=art, stufe=1, disziplin=disziplin)
    for d in bewertet:
        eintragen_ergebnis(conn, teilnehmer_id, d, 50, 35)
    if status:
        setze_ergebnis_status(conn, teilnehmer_id, **status)
    tab = TeilnehmerTab(conn, pfad=pfad)
    qtbot.addWidget(tab)
    tab.show()
    tab.tabelle.selectRow(0)
    fragen, dialoge = [], []

    def ausfuehren(dialog):
        dialoge.append(dialog)
        dialog.show()
        aendern(dialog)
        texte = rueckfragen_sammeln(monkeypatch, antwort, merke="text")
        dialog._pruefen_und_akzeptieren()
        fragen.extend(texte)
        return dialog.result()

    monkeypatch.setattr("desktop_teilnehmer._ausfuehren", ausfuehren)
    tab._teilnehmer_bearbeiten()
    return fragen, dialoge[0], list_teilnehmer(conn)[0]


def _pruefung(art, stufe, disziplin=None):
    def setzen(dialog):
        dialog.art.setCurrentText(art)
        dialog.stufe.setCurrentText(str(stufe))
        if disziplin:
            dialog.disziplin.setCurrentText(disziplin)
    return setzen


def _nicht_fertig(name, fehlt):
    return f"Für „{name}“ fehlen noch Punkte: {fehlt}. Bis dahin gilt das Team als nicht fertig bewertet."


@pytest.mark.parametrize("vorher, bewertet, status, nachher, folge", [
    (("DK", None), (T, F, B), None, ("ED", 1, T), f"Für „Trümmer LK 1“ zählt nicht mehr: {F}, {B}."),
    (("DK", None), (F,), None, ("ED", 1, T),
     f"Für „Trümmer LK 1“ zählt nicht mehr: {F}. " + _nicht_fertig("Trümmer LK 1", T)),
    (("ED", T), (T,), None, ("ED", 1, F),
     f"Für „Fläche LK 1“ zählt nicht mehr: {T}. " + _nicht_fertig("Fläche LK 1", F)),
    (("ED", T), (T,), None, ("ED", 2, T), "Sie zählen dann für „Trümmer LK 2“."),
    (("ED", T), (T,), None, ("DK", 1, None), _nicht_fertig("DK LK 1", f"{F}, {B}")),
    (("DK", None), (), {"disqualifiziert": True, "abbruch": False}, ("ED", 1, T), "Die Disqualifikation gilt auch für „Trümmer LK 1“."),
    (("DK", None), (T, F), {"disqualifiziert": True, "abbruch": False}, ("ED", 1, T),
     "Die Disqualifikation gilt auch für „Trümmer LK 1“."),
    # Punkte aus einer noch früheren Prüfung (Fläche) zählten schon vorher nicht.
    (("ED", T), (T, F), None, ("ED", 2, T), "Sie zählen dann für „Trümmer LK 2“."),
    (("ED", T), (T,), {"disqualifiziert": False, "abbruch": True}, ("ED", 1, F),
     "Der Abbruch gilt auch für „Fläche LK 1“."),
])
def test_wechsel_der_pruefung_eines_bewerteten_teams_fragt(
        qtbot, conn, monkeypatch, vorher, bewertet, status, nachher, folge):
    """Marco 23.12.2026: Rückfrage mit der wirklichen Folge; „Nein“ speichert nicht."""
    fragen, dialog, gespeichert = _bearbeiten_im_reiter(
        qtbot, conn, monkeypatch, _pruefung(*nachher), QMessageBox.No, bewertet, status, *vorher)
    assert fragen == [ANFANG + folge + ENDE]
    assert (gespeichert["art"], gespeichert["disziplin"]) == vorher and dialog.isVisible()
    qtbot.waitUntil(dialog.art.hasFocus, timeout=WARTEZEIT_MS)


def test_wechsel_eines_bewerteten_teams_mit_ja_und_vorgabe_nein(qtbot, conn, monkeypatch):
    _fragen, dialog, gespeichert = _bearbeiten_im_reiter(
        qtbot, conn, monkeypatch, _pruefung("ED", 1, T), QMessageBox.Yes, (T, F, B))
    assert (gespeichert["art"], gespeichert["disziplin"]) == ("ED", T)
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="titel_vorgabe")
    dialog._pruefen_und_akzeptieren()
    assert fragen == [("Schon bewertet", QMessageBox.No)]


@pytest.mark.parametrize("bewertet, aendern", [
    ((), _pruefung("ED", 1, T)),
    ((T, F, B), lambda dialog: dialog.verein.setText("Anderer Verein")),
])
def test_ohne_ergebnisse_oder_ohne_wechsel_keine_frage(qtbot, conn, monkeypatch, bewertet, aendern):
    fragen, dialog, _ = _bearbeiten_im_reiter(qtbot, conn, monkeypatch, aendern, QMessageBox.No, bewertet)
    assert fragen == [] and dialog.result() == QDialog.Accepted


def test_auswahl_pruefung_bestimmt_text_und_bekommt_nach_nein_den_fokus(qtbot, conn, monkeypatch):
    """Mit angebotenen Prüfungen ist „Art“ ausgeblendet - der Fokus geht auf die Auswahl „Prüfung“."""
    _heute_setzen(monkeypatch, PRUEFUNG - datetime.timedelta(days=30))
    dialog, gespeichert = _ummelde_dialog(qtbot, conn, bereiche={}, vergeben=(), hat_ergebnisse=True,
                                          angebotene={"ED1-Trümmerfeld", "ED2-Flächensuche"})
    dialog.pruefung_auswahl.setCurrentIndex(dialog.pruefung_auswahl.findData("ED2-Flächensuche"))
    dialog.verein.setFocus()
    texte = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="text")
    dialog._pruefen_und_akzeptieren()
    assert gespeichert == []
    assert texte == [ANFANG + _nicht_fertig("Fläche LK 2", F) + ENDE]
    qtbot.waitUntil(dialog.pruefung_auswahl.hasFocus, timeout=WARTEZEIT_MS)


@pytest.mark.parametrize("neue_po, grund, zaehlte_vorher", [
    (False, None, False), (False, "krankheit", True), (True, None, True)])
def test_folge_bei_abbruch_nennt_nur_was_vorher_zaehlte(neue_po, grund, zaehlte_vorher):
    zeile = {"abbruch": 1, "abbruch_grund": grund} | {s: 30 for s in DISZIPLIN_SPALTEN[T]}
    folge = _folge_des_wechsels(zeile, [T], [F], "Fläche LK 1", neue_po)
    assert ("zählt nicht mehr" in folge) is zaehlte_vorher


@pytest.mark.parametrize("veroeffentlicht", [True, False])
def test_rueckfrage_nennt_folge_fuer_web_ergebnisse(qtbot, conn, monkeypatch, tmp_path, veroeffentlicht):
    """Marco 23.12.2026: Der Zusatz erscheint nur für eine von hier aus veröffentlichte Termin-Datei."""
    adresse, pfad = "https://shs.example.org", str(tmp_path / "termin.sqlite")
    desktop_web.einstellungen_speichern(desktop_web.WebEinstellungen(adresse, "admin", "ab"))
    desktop_web.zuordnung_speichern(adresse, pfad if veroeffentlicht else str(tmp_path / "anderer.sqlite"), "termin_1")
    fragen, _dialog, _ = _bearbeiten_im_reiter(
        qtbot, conn, monkeypatch, _pruefung("ED", 1, T), QMessageBox.No, (T, F, B), pfad=pfad)
    web = ("Der Termin steht im Web: Ergebnisse dieses Teams werden von dort nur übernommen, wenn die Prüfung hier "
           "und im Web dieselbe ist.\n\n" if veroeffentlicht else "")
    assert fragen == [ANFANG + f"Für „Trümmer LK 1“ zählt nicht mehr: {F}, {B}.\n\n{web}Prüfung trotzdem ändern?"]
