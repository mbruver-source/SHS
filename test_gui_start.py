"""GUI-Tests: Startfenster, Einstellungen, Hilfe-, Versions- und Lizenzfenster in der neuen Oberfläche
(Dezember 2026). Ältere Tests dieser Fenster stehen in test_gui_termin und test_gui_darstellung.

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import dataclasses
import datetime
import gc
import os
import re
import weakref
from collections import Counter

import pytest
from PySide6.QtCore import QEvent, QRect, Qt
from PySide6.QtGui import QFontMetrics, QKeyEvent, QPalette, QTextCursor
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QPushButton

import desktop_container
import desktop_darstellung
import desktop_einstellungen
import desktop_hilfe
import desktop_programm
import desktop_start
from db import GRUND_ZU_GROSS, TerminInfo
from desktop_bausteine import UNTERZEILE_ROLLE
from desktop_gemeinsam import _klartext_tooltip
from desktop_start import StartDialog
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _abgeschnitten
from test_gui_barrierefreiheit import _befunde, _per_tab_erreichbar, _tab_ziele

HEUTE = datetime.date(2026, 11, 14)


def _termin(name, datum, ort="Musterstadt", **werte):
    return TerminInfo(**{**dict(pfad=f"/x/{name}.sqlite", dateiname=f"{name}.sqlite", verein=name, vereins_nr=None,
                                ort=ort, datum=datum, anzahl_teilnehmer=5, lesbar=True), **werte})


TERMINE = [
    _termin("Verein der Freunde des Spürhundsports Oberhausen-Mustertal und Umgebung e.V.", "2026-11-28",
            "Oberhausen-Mustertal am See"),
    _termin("SV Heute", "2026-11-14"),
    _termin("SV Alt", "2025-05-01", "Bonn"),
    _termin("gross", "", "", verein="", lesbar=False, grund=GRUND_ZU_GROSS),
    _termin("kaputt", "", "", verein="", lesbar=False),
]


@pytest.fixture
def start(qtbot, monkeypatch, tmp_path):
    """Startfenster mit erfundenen Terminen; `start(liste)` öffnet eines."""
    ueberall_ersetzen(monkeypatch, "termine_ordner", lambda: tmp_path)
    monkeypatch.setattr(desktop_start, "_heute", lambda: HEUTE)

    def oeffnen(termine=TERMINE):
        monkeypatch.setattr(desktop_start, "liste_termine", lambda: list(termine))
        dialog = StartDialog()
        qtbot.addWidget(dialog)
        dialog.show()
        qtbot.waitExposed(dialog)
        return dialog

    return oeffnen


def _kleiner_bildschirm(monkeypatch):
    class Bildschirm:
        def availableGeometry(self):  # noqa: N802
            return QRect(0, 0, 1280, 672)  # 1280x720 ohne Taskleiste

    monkeypatch.setattr(QDialog, "screen", lambda self: Bildschirm())


FENSTER = {
    "start": lambda start: start(),
    "start leer": lambda start: start([]),
    "einstellungen": lambda _s: desktop_einstellungen.EinstellungenDialog(),
    "hilfe": lambda _s: desktop_hilfe.HilfeDialog(),
    "version": lambda _s: desktop_programm.VersionDialog(),
    "lizenz": lambda _s: desktop_programm.LizenzDialog(),
}


@pytest.mark.parametrize("name", FENSTER)
@pytest.mark.parametrize("design, stufe", [("schiefer", "normal"), ("dunkel", "gross"), ("kontrast", "sehr_gross")])
def test_fenster_passen_auf_kleine_bildschirme(qtbot, start, darstellung_speicher, monkeypatch, name, design, stufe):
    darstellung_speicher.update(design=design, schrift=stufe)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    _kleiner_bildschirm(monkeypatch)
    dialog = FENSTER[name](start)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    if name == "start":
        dialog.tabelle.selectRow(0)
    if name == "version":  # mit Ergebnis der Update-Suche ist der Inhalt am höchsten
        dialog._ergebnis_anzeigen("9.9.9", None)
        dialog._ergebnis_zeile.show()
    QApplication.processEvents()
    assert _abgeschnitten(dialog) == []
    # Titelleiste und Taskleiste brauchen auf 1280x720 rund 80 Punkte.
    assert dialog.width() <= 1264 and dialog.height() <= 640, dialog.size()


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("breit, hoch", [(1920, 1040), (1366, 728), (1280, 672), (1280, 600), (1024, 560)])
def test_startfenster_auf_1024_mal_560(qtbot, start, darstellung_speicher, monkeypatch, breit, hoch, stufe):
    """Gegenprüfung 27.12.2026: Mit sehr großer Schrift war es dort 17 Punkte zu hoch. Auf größeren Bildschirmen ändert sich nichts."""
    darstellung_speicher.update(design="schiefer", schrift=stufe)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())

    class Bildschirm:
        def availableGeometry(self):  # noqa: N802
            return QRect(0, 0, breit, hoch)

    monkeypatch.setattr(QDialog, "screen", lambda self: Bildschirm())
    monkeypatch.setattr(desktop_container, "verfuegbar", lambda: True)
    monkeypatch.setattr(desktop_container, "start_kasten", lambda: desktop_container.UeberblickHinweis(
        "Die Web-Version für die Richter jetzt nicht aktualisieren", "Sie gehört zu einer anderen Version als das Programm. Solange sie läuft, "
        "tragen die Richter vielleicht gerade ein. Noch nicht geholt: HSV Musterstadt, Musterstadt, 09.01.2027", "Ansehen…", "ansehen"))
    fenster = start()
    QApplication.processEvents()
    assert fenster.height() <= hoch - 40, fenster.size()
    for teil in (fenster.kopf, fenster.neu_btn, fenster.oeffnen_btn, fenster.tabelle):
        assert teil.visibleRegion().boundingRect() == teil.rect(), teil
    assert fenster.tabelle.viewport().height() >= fenster.tabelle.rowHeight(0)
    if hoch > 560:
        assert fenster.karten_bereich.mindestens == desktop_start._KARTEN_MINDESTENS
        monkeypatch.setattr(desktop_start, "_KARTEN_ALLERMINDESTENS", desktop_start._KARTEN_MINDESTENS)  # wie vorher
        vorher = start()
        QApplication.processEvents()
        assert (vorher.size(), vorher.karten_bereich.size()) == (fenster.size(), fenster.karten_bereich.size())


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("pfad", ["C:\\Users\\Anna\\SHS-Pruefungsprogramm\\Termine", "C:\\Users\\Anna\\" + "Ein langer Ordnername\\" * 9 + "Termine"],
                         ids=["normaler_pfad", "langer_pfad"])
@pytest.mark.parametrize("offen", [1, 8])
def test_startfenster_ist_nie_hoeher_als_der_bildschirm(qtbot, start, darstellung_speicher, monkeypatch, offen, pfad, stufe):
    """UX-Test 27.12.2026: Mit der langen Meldung zur Web-Version ragte es auf 1366 × 768 oben und unten heraus. Auch wenn der Text erst im
    offenen Fenster länger wird: Kopf, Terminliste und „Öffnen“ bleiben zu sehen, die Karten darunter rollen."""
    darstellung_speicher.update(design="schiefer", schrift=stufe)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())

    class Bildschirm:
        def availableGeometry(self):  # noqa: N802
            return QRect(0, 0, 1366, 728)

    monkeypatch.setattr(QDialog, "screen", lambda self: Bildschirm())
    monkeypatch.setattr(desktop_start, "termine_ordner", lambda: pfad)
    monkeypatch.setattr(desktop_container, "verfuegbar", lambda: True)
    monkeypatch.setattr(desktop_container, "start_kasten", lambda: None)
    dialog = start()
    monkeypatch.setattr(desktop_container, "start_kasten", lambda: desktop_container.UeberblickHinweis(
        "Die Web-Version für die Richter jetzt nicht aktualisieren", "Sie gehört zu einer anderen Version als das Programm. Solange sie läuft, "
        "tragen die Richter vielleicht gerade ein. Bitte erst nach der Prüfung und nach dem Holen aktualisieren. Noch nicht geholt: "
        + "; ".join(["HSV Musterstadt, Musterstadt, 09.01.2027"] * offen), "Ansehen…", "ansehen"))
    dialog.move(100, 90)
    dialog._web_karte_fuellen()
    QApplication.processEvents()
    for fenster in (dialog, start()):
        QApplication.processEvents()
        assert fenster.height() <= 728 - 40, fenster.size()
        if fenster is dialog:  # das zweite stellt Qt in die Mitte des Bildschirms, den es selbst kennt
            assert fenster.y() >= 0 and fenster.frameGeometry().bottom() < 728, fenster.geometry()
        for teil in (fenster.kopf, fenster.neu_btn, fenster.oeffnen_btn, fenster.tabelle, fenster.hinweis_label):
            unten = teil.mapTo(fenster, teil.rect().bottomLeft()).y()
            assert teil.visibleRegion().boundingRect() == teil.rect() and unten < fenster.height(), teil
        assert fenster.tabelle.viewport().height() >= fenster.tabelle.rowHeight(0)
        rollt = fenster.karten_bereich.verticalScrollBar().maximum()
        if rollt:  # nur, wenn es nicht anders geht
            assert fenster.height() == 728 - 40 and fenster.tabelle.height() == fenster.tabelle.minimumHeight(), (fenster is dialog, fenster.size(), rollt)
        assert rollt if (offen, stufe) == (8, "sehr_gross") else not rollt or offen == 8, (fenster is dialog, fenster.size(), rollt)
        fenster.web_btn.setFocus()
        fenster.karten_bereich.ensureWidgetVisible(fenster.web_btn)
        QApplication.processEvents()
        assert fenster.web_btn.visibleRegion().boundingRect() == fenster.web_btn.rect()  # erreichbar
        ort, _, zweiter_satz = fenster.hinweis_label.text().partition("\n")
        assert fenster.hinweis_label.toolTip() == _klartext_tooltip(pfad) and "Schrift zu klein" in zweiter_satz
        assert QFontMetrics(fenster.hinweis_label.font()).horizontalAdvance(ort) <= fenster.hinweis_label.width()
        assert (pfad in ort) == ("langer" not in pfad) or "…" in ort
        assert ort.startswith(f"Neue Termine werden standardmäßig unter {pfad[:3]}") and "<" not in ort and "&" not in ort


def test_startfenster_mit_langem_knopf_passt(qtbot, start, darstellung_speicher, monkeypatch):
    """„Termin öffnen und veröffentlichen…“ drückt weder den Text daneben schmal noch das Fenster über den Bildschirm."""
    darstellung_speicher.update(design="kontrast", schrift="sehr_gross")
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    _kleiner_bildschirm(monkeypatch)
    monkeypatch.setattr(desktop_container, "verfuegbar", lambda: True)
    monkeypatch.setattr(desktop_container, "start_kasten", lambda: desktop_container.UeberblickHinweis(
        "Es fehlt noch: Termin veröffentlichen", "Das geht schon zu Hause. Das Programm öffnet dafür den Termin vom 14.11.2026",
        "Termin öffnen und veröffentlichen…", "veroeffentlichen"))
    dialog = start()
    QApplication.processEvents()
    assert dialog.web_btn.isVisible() and _abgeschnitten(dialog) == [] and dialog.height() <= 640, dialog.size()
    assert dialog.web_text.width() > dialog.web_karte.width() * 0.8


# --- Startfenster ------------------------------------------------------------------------------


def test_startfenster_fussleiste_nennt_den_markierten_termin(qtbot, start):
    dialog = start()
    dialog.tabelle.clearSelection()
    qtbot.waitUntil(lambda: not dialog.oeffnen_btn.isVisible())  # die Fußleiste wartet ein mögliches Neuladen ab
    assert "anklicken" in dialog.fuss.text_label.text()
    dialog.tabelle.selectRow(1)
    assert dialog.fuss.text_label.text() == "SV Heute · 14.11.2026 · heute"
    assert dialog.oeffnen_btn.isVisible() and dialog.loeschen_btn.isVisible()
    dialog.tabelle.selectRow(2)
    assert dialog.fuss.text_label.text() == "SV Alt · 01.05.2025"  # vergangen: keine Angabe in Tagen


@pytest.mark.parametrize("datum, text", [
    ("2026-11-14", "heute"), ("2026-11-15", "morgen"), ("2026-11-16", "in 2 Tagen"), ("2026-11-13", ""),
    ("", ""), (None, ""), ("31.02.2026", ""),
])
def test_tage_bis_zum_termin(monkeypatch, datum, text):
    monkeypatch.setattr(desktop_start, "_heute", lambda: HEUTE)
    assert desktop_start._tage_text(datum) == text


def test_startfenster_nur_ein_dunkler_knopf_und_enter_loest_ihn_aus(start):
    dialog = start()
    dialog.tabelle.clearSelection()
    for zeile, dunkel in ((None, dialog.neu_btn), (0, dialog.oeffnen_btn)):
        if zeile is not None:
            dialog.tabelle.selectRow(zeile)
        assert [k for k in dialog.findChildren(type(dunkel)) if k.objectName() == "primaerButton"] == [dunkel]
        assert dunkel.isDefault()


def test_startfenster_auswahl_bleibt_beim_termin(start):
    """Beim Sortieren und Suchen bleibt der Termin markiert, nicht die Zeile."""
    dialog = start()
    dialog.tabelle.selectRow(1)
    dialog._spalte_geklickt(0)
    assert dialog._ausgewaehlter_termin().verein == "SV Heute"
    dialog.suche_feld.setText("musterstadt")
    assert dialog._ausgewaehlter_termin().verein == "SV Heute"
    dialog.suche_feld.setText("bonn")  # der markierte ist ausgeblendet: oberster Treffer, sichtbar markiert
    assert dialog._ausgewaehlter_termin().verein == "SV Alt" and dialog.tabelle.selectedItems()


def test_startfenster_suche_und_sortierung_markieren_nichts_von_selbst(start):
    """B9e: Ohne Markierung bleibt „Neuen Termin anlegen…“ der Knopf für Enter, auch nach Suchen und Sortieren."""
    dialog = start()
    dialog.tabelle.clearSelection()
    dialog._spalte_geklickt(1)
    assert not dialog.tabelle.selectedItems()
    assert dialog.neu_btn.isDefault() and not dialog.oeffnen_btn.isEnabled()
    dialog.suche_feld.setText("2026")
    assert dialog.tabelle.rowCount() == 2 and not dialog.tabelle.selectedItems()
    assert dialog.neu_btn.isDefault() and not dialog.oeffnen_btn.isEnabled()


@pytest.mark.parametrize("termine, zeile", [(TERMINE, 1), ([TERMINE[0], *TERMINE[2:]], 0)])
def test_startfenster_enter_gleich_nach_dem_oeffnen(qtbot, start, termine, zeile):
    """Der Termin von heute (UX-Test 27.12.2026, T5), sonst der oberste ist sichtbar markiert (Marco 24.12.2026, Frage 32), Enter öffnet ihn."""
    dialog = start(termine)
    assert dialog.focusWidget() is dialog.tabelle
    assert {i.row() for i in dialog.tabelle.selectedItems()} == {zeile} and dialog.oeffnen_btn.isDefault()
    qtbot.keyClick(dialog.tabelle, Qt.Key_Return)
    assert dialog.pfad == termine[zeile].pfad


def test_startfenster_suchen_gleich_nach_dem_oeffnen(qtbot, start):
    """Frage 38: Blendet die Suche den beim Start markierten Termin aus, ist der oberste Treffer sichtbar markiert,
    und Enter im Suchfeld öffnet ihn."""
    dialog = start()
    dialog.suche_feld.setFocus()
    qtbot.keyClicks(dialog.suche_feld, "bonn")
    assert dialog.tabelle.selectedItems() and dialog.oeffnen_btn.isDefault()
    qtbot.keyClick(dialog.suche_feld, Qt.Key_Return)
    assert dialog.pfad == TERMINE[2].pfad


@pytest.mark.parametrize("taste", [Qt.Key_Return, Qt.Key_Enter])
def test_startfenster_enter_ohne_markierung_oeffnet_nichts(qtbot, start, monkeypatch, taste):
    """Auch nicht die Zeile, auf der nur der Tastaturrahmen steht, und keinen neuen Termin."""
    geoeffnet = []
    monkeypatch.setattr(StartDialog, "_neuer_termin", lambda *_a: geoeffnet.append("neu"))
    dialog = start()
    dialog.tabelle.clearSelection()
    assert dialog.tabelle.currentRow() == 1  # der Termin von heute
    qtbot.keyClick(dialog.tabelle, taste)
    dialog._spalte_geklickt(1)
    qtbot.keyClick(dialog.tabelle, taste)
    assert dialog.pfad is None and dialog.isVisible() and geoeffnet == []


@pytest.mark.parametrize("taste", [Qt.Key_Return, Qt.Key_Enter])
def test_startfenster_enter_im_suchfeld_ohne_treffer(qtbot, start, monkeypatch, taste):
    """Frage 49 (24.12.2026): nichts tun. Auch nicht, wenn danach mehrere passen und keiner markiert ist."""
    neu = []
    monkeypatch.setattr(StartDialog, "_neuer_termin", lambda *_a: neu.append("neu"))
    dialog = start()
    dialog.suche_feld.setFocus()
    qtbot.keyClicks(dialog.suche_feld, "SVx")
    assert not dialog._angezeigt
    qtbot.keyClick(dialog.suche_feld, taste)
    qtbot.keyClick(dialog.suche_feld, Qt.Key_Backspace)
    assert len(dialog._angezeigt) == 2 and dialog._ausgewaehlter_termin() is None
    qtbot.keyClick(dialog.suche_feld, taste)
    assert neu == [] and dialog.pfad is None and dialog.isVisible()


def test_startfenster_esc_leert_zuerst_die_suche(qtbot, start):
    """Frage 66 (24.12.2026): Beim Programmstart beendete Esc sonst gleich das Programm."""
    dialog = start()
    dialog.suche_feld.setFocus()
    qtbot.keyClicks(dialog.suche_feld, "bonn")
    qtbot.keyClick(dialog.suche_feld, Qt.Key_Escape)
    assert dialog.isVisible() and dialog.suche_feld.text() == "" and len(dialog._angezeigt) == len(TERMINE)
    qtbot.keyClick(dialog.suche_feld, Qt.Key_Escape)
    assert not dialog.isVisible() and dialog.result() == QDialog.Rejected


def test_startfenster_markiert_beim_start_nur_einen_lesbaren_termin(start):
    dialog = start(TERMINE[3:])
    assert not dialog.tabelle.selectedItems() and not dialog.loeschen_btn.isEnabled()


def test_startfenster_leer_und_ohne_treffer(start):
    dialog = start([])
    assert "Noch keine Termine" in dialog.leer_label.text() and dialog.leer_label.isVisible()
    assert not dialog.tabelle.isVisible() and not dialog.fuss.isVisible()
    voll = start()
    assert voll.tabelle.isVisible() and not voll.leer_label.isVisible()
    voll.suche_feld.setText("gibt es nicht")
    assert voll.leer_label.text() == "Kein Termin passt zur Suche." and not voll.tabelle.isVisible()
    voll.suche_feld.clear()
    assert voll.tabelle.isVisible() and voll.tabelle.rowCount() == len(TERMINE)


def test_startfenster_folgt_der_schriftgroesse(start, darstellung_speicher):
    """Die Spalten werden neu verteilt (nichts rollt quer), die Auswahl bleibt."""
    dialog = start()
    dialog.tabelle.selectRow(1)
    vorher = dialog.tabelle.columnWidth(0)
    darstellung_speicher["schrift"] = "sehr_gross"
    desktop_einstellungen.darstellung_neu_anwenden(dialog)
    QApplication.processEvents()
    assert dialog.tabelle.columnWidth(0) > vorher
    assert dialog.tabelle.horizontalScrollBar().maximum() == 0
    assert dialog._ausgewaehlter_termin().verein == "SV Heute"
    assert _abgeschnitten(dialog) == []


def _schrift_wechseln(speicher, dialog, stufe):
    speicher["schrift"] = stufe
    desktop_einstellungen.darstellung_neu_anwenden(dialog)
    QApplication.processEvents()


def test_offenes_startfenster_waechst_mit_der_schrift(start, darstellung_speicher, monkeypatch):
    """Nach dem Wechsel ist es so groß wie frisch geöffnet, zurück auf „Normal“ wieder klein."""
    _kleiner_bildschirm(monkeypatch)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = start()
    klein = dialog.size()
    dialog.move(500, 60)
    _schrift_wechseln(darstellung_speicher, dialog, "sehr_gross")
    frisch = start()
    QApplication.processEvents()
    assert dialog.size() == frisch.size() and dialog.width() > klein.width()
    assert dialog.tabelle.viewport().height() == frisch.tabelle.viewport().height()
    assert dialog.frameGeometry().right() < 1280 and dialog.frameGeometry().bottom() < 672
    assert _abgeschnitten(dialog) == []
    _schrift_wechseln(darstellung_speicher, dialog, "normal")
    assert dialog.size() == klein


def test_groesser_gezogenes_startfenster_wird_nicht_kleiner(start, darstellung_speicher, monkeypatch):
    _kleiner_bildschirm(monkeypatch)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = start()
    dialog.move(0, 0)
    dialog.resize(1200, 600)
    for stufe in ("sehr_gross", "normal", "gross"):
        _schrift_wechseln(darstellung_speicher, dialog, stufe)
        assert dialog.width() >= 1200 and dialog.height() >= 600, stufe
        assert dialog.width() <= 1280 and dialog.height() <= 672, stufe
    darstellung_speicher["design"] = "dunkel"  # nur eine andere Farbe: die Größe bleibt, wie sie ist
    dialog.resize(900, 610)
    vorher = dialog.size()
    desktop_einstellungen.darstellung_neu_anwenden(dialog)
    QApplication.processEvents()
    assert dialog.size() == vorher


@pytest.mark.parametrize("name", FENSTER)
def test_fenster_mit_tastatur_und_namen(qtbot, start, name):
    dialog = FENSTER[name](start)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    if name == "start":
        dialog.tabelle.selectRow(0)
    assert _befunde(dialog) == []
    assert _per_tab_erreichbar(dialog, _tab_ziele(dialog)) == []


@pytest.mark.parametrize("name", FENSTER)
def test_enter_loest_den_fokussierten_knopf_aus(qtbot, start, name):
    """Handbuch, „Bedienung ohne Maus“: Leertaste und Enter lösen Knöpfe aus. Dunkel bleibt dabei allein der
    Hauptknopf; sonst wären zwei dunkel, und das Symbol des fokussierten verschwände auf der Fläche."""
    dialog = FENSTER[name](start)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    if name == "start":
        dialog.tabelle.selectRow(0)
    dialog.activateWindow()
    knoepfe = [k for k in dialog.findChildren(QPushButton) if k.isVisible() and k.isEnabled()]
    standard = [k for k in knoepfe if k.isDefault()]
    ausgeloest = []
    for knopf in knoepfe:
        knopf.clicked.disconnect()
        knopf.clicked.connect(lambda *_, k=knopf: ausgeloest.append(k))
    for knopf in knoepfe:
        for taste in (Qt.Key_Return, Qt.Key_Enter):
            ausgeloest.clear()
            knopf.setFocus(Qt.TabFocusReason)
            assert [k for k in knoepfe if k.isDefault()] == standard, knopf.text()
            qtbot.keyClick(knopf, taste)
            assert ausgeloest == [knopf], knopf.text()
    assert dialog.isVisible()


def test_startfenster_loeschen_per_enter_fragt_mit_vorgabe_nein(qtbot, start, monkeypatch):
    dialog = start()
    dialog.tabelle.selectRow(1)
    fragen = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **_k: fragen.append(a) or QMessageBox.No)
    monkeypatch.setattr(desktop_start.QFile, "moveToTrash", lambda *_a: pytest.fail("ohne Zustimmung gelöscht"))
    dialog.loeschen_btn.setFocus()
    qtbot.keyClick(dialog.loeschen_btn, Qt.Key_Return)
    assert len(fragen) == 1 and fragen[0][4] == QMessageBox.No
    assert dialog.pfad is None and dialog.isVisible()


def test_festgehaltenes_enter_loest_nur_einmal_aus(start):
    dialog = start()
    gezaehlt = []
    dialog.demo_btn.clicked.disconnect()
    dialog.demo_btn.clicked.connect(lambda *_: gezaehlt.append(1))
    dialog.demo_btn.setFocus()
    for wiederholt in (False, True, True):
        QApplication.sendEvent(dialog.demo_btn, QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier, "\r", wiederholt))
    assert gezaehlt == []  # erst beim Loslassen, sonst bestätigte die gehaltene Taste gleich das nächste Fenster
    QApplication.sendEvent(dialog.demo_btn, QKeyEvent(QEvent.KeyRelease, Qt.Key_Return, Qt.NoModifier, "\r"))
    assert len(gezaehlt) == 1 and dialog.isVisible()


@pytest.mark.parametrize("name", FENSTER)
def test_geschlossene_fenster_werden_frei(qtbot, start, monkeypatch, name):
    """Kein Signal darf das Fenster über ein Lambda mit `self` am Leben halten."""
    monkeypatch.setattr(qtbot, "addWidget", lambda *_a, **_k: None)
    dialog = FENSTER[name](start)
    dialog.close()
    ref = weakref.ref(dialog)
    gc.collect()
    gc.disable()
    try:
        del dialog
        assert ref() is None
    finally:
        gc.enable()


# --- Einstellungen, Version und Lizenzen -------------------------------------------------------


def test_einstellungsfenster_beginnt_bei_der_gewaehlten_schriftgroesse(qtbot, darstellung_speicher):
    darstellung_speicher["schrift"] = "gross"
    dialog = desktop_einstellungen.EinstellungenDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    assert dialog.focusWidget() is dialog.inhalt.schrift_knoepfe["gross"]
    assert darstellung_speicher["schrift"] == "gross"


def test_schalter_erklaeren_sich_und_bleiben_angehakt_kraeftig(qtbot, monkeypatch):
    gespeichert = []
    monkeypatch.setattr(desktop_einstellungen, "_sicherung_vor_loeschen_lesen", lambda: False)
    monkeypatch.setattr(desktop_einstellungen, "_sicherung_vor_loeschen_speichern", gespeichert.append)
    ansicht = desktop_einstellungen.EinstellungenAnsicht()
    qtbot.addWidget(ansicht)
    ansicht.resize(900, 700)
    ansicht.show()
    qtbot.waitExposed(ansicht)
    haken = ansicht.sicherung_vor_loeschen_check
    zeile = haken.parentWidget()
    qtbot.mouseClick(zeile.text_label, Qt.LeftButton)  # ein Klick auf den Text schaltet mit
    assert haken.isChecked() and gespeichert == [True]
    assert zeile.text_label.objectName() != "leise"  # „an“ heißt nicht „erledigt“
    assert "Auto-Sicherung" in haken.accessibleDescription()


def _verweisfarben(anzeige):
    """Farben aller Verweise im Hilfetext."""
    farben = set()
    block = anzeige.document().begin()
    while block.isValid():
        for abschnitt in block:
            format_ = abschnitt.fragment().charFormat()
            if format_.anchorHref():
                farben.add(format_.foreground().color().name())
        block = block.next()
    return farben


@pytest.mark.parametrize("sichtbar", [True, False])
def test_hilfe_verweise_folgen_dem_design(qtbot, start, darstellung_speicher, sichtbar):
    """Auch in einer Hilfe, die beim Wechsel nicht zu sehen ist: im Hauptfenster stellt man das Design über
    „Anderer Termin“ → „Einstellungen“ um. Suche, Fundstelle, Stand und Rollposition bleiben."""
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    ansicht = desktop_hilfe.HilfeAnsicht()
    qtbot.addWidget(ansicht)
    ansicht.resize(900, 600)
    ansicht.show()
    qtbot.waitExposed(ansicht)
    ansicht.stand_setzen(True)
    ansicht.suchfeld.setText("Startnummer")
    ansicht.weitersuchen()
    ansicht.weitersuchen()
    QApplication.processEvents()
    anzeige = ansicht.anzeige

    def lage():
        return (anzeige.verticalScrollBar().value(), anzeige.textCursor().selectionStart(),
                anzeige.textCursor().selectedText(), len(anzeige.extraSelections()), ansicht.treffer_label.text(),
                anzeige.toPlainText())

    vorher = lage()
    assert vorher[0] > 0 and vorher[2].lower() == "startnummer"
    ansicht.setVisible(sichtbar)
    dialog = start()
    for design in ("dunkel", "kontrast", "schiefer"):
        darstellung_speicher["design"] = design
        desktop_einstellungen.darstellung_neu_anwenden(dialog)
        QApplication.processEvents()
        assert _verweisfarben(anzeige) == {desktop_darstellung._farbe("LINK").name()}, design
        assert lage() == vorher, design


def test_lizenztext_folgt_der_schriftgroesse(qtbot, darstellung_speicher):
    groessen = []
    for stufe in ("normal", "sehr_gross"):
        darstellung_speicher["schrift"] = stufe
        desktop_darstellung._darstellung_anwenden(QApplication.instance())
        dialog = desktop_programm.LizenzDialog()
        qtbot.addWidget(dialog)
        dialog.show()
        groessen.append(dialog.text_feld.fontMetrics().height())
    assert groessen[1] > groessen[0]


# --- Datum in der Terminsuche (UX-Test 12/2026, B11) ------------------------------------------------


@pytest.mark.parametrize("suche, treffer", [
    ("6.3.", {"A"}), ("06.03", {"A"}), ("06.03.", {"A"}), ("06.0", {"A"}), ("6.3", {"A"}), ("6.3.2027", {"A"}),
    ("06.03.2027", {"A"}), ("6.3.27", {"A"}), ("6.3.2026", set()), ("März", {"A", "B"}), ("märz 2027", {"A", "B"}),
    ("6. März 2027", {"A"}), ("maerz", {"A", "B"}), ("6. 3. 2027", {"A"}), ("16.3.", {"B"}), ("1.1.", {"C"}), ("11.1.", {"D"}),
    ("2027-03-06", {"A"}), ("03.2027", {"A", "B"}), ("99.99.", set()), ("bonn", {"C"}),
])
def test_terminsuche_versteht_das_datum(start, suche, treffer):
    """„6.3.“ und „März“ fanden den Termin vom 06.03.2027 nicht."""
    vorlage = TERMINE[0]
    dialog = start([dataclasses.replace(vorlage, pfad=f"{n}.sqlite", dateiname=f"{n}.sqlite", verein=n, ort=ort,
                                        datum=datum)
                    for n, ort, datum in (("A", "Musterstadt", "2027-03-06"), ("B", "Musterstadt", "2027-03-16"),
                                          ("C", "Bonn", "2027-01-01"), ("D", "Musterstadt", "2027-01-11"),
                                          ("E", "Musterstadt", None), ("F", "Musterstadt", "31.02.2027"))])
    dialog.suche_feld.setText(suche)
    assert {t.verein for t in dialog._angezeigt} == treffer


# --- Suche in der Hilfe (UX-Test 12/2026, B7) -------------------------------------------------------


@pytest.mark.parametrize("schrift", ["normal", "sehr_gross"])
def test_hilfesuche_zeigt_den_treffer_im_oberen_drittel(qtbot, start, darstellung_speicher, schrift):
    """Der Treffer stand immer in der untersten sichtbaren Zeile, blassgrau statt orange."""
    darstellung_speicher["schrift"] = schrift
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = desktop_hilfe.HilfeDialog()
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    dialog.suchfeld.setFocus()
    anzeige = dialog.anzeige
    for suche, spruenge in (("Startnummer tauschen", 0), ("Mittagspause", 0), ("Startnummer", 8)):
        dialog.suchfeld.setText(suche)
        for _ in range(spruenge):
            dialog.weitersuchen()
        QApplication.processEvents()
        cursor = QTextCursor(anzeige.textCursor())
        cursor.setPosition(cursor.selectionStart())
        lage, hoehe = anzeige.cursorRect(cursor), anzeige.viewport().height()
        assert lage.height() < lage.top() and lage.bottom() <= hoehe / 3, (suche, lage, hoehe)
        # Der gezeigte Treffer ist kräftig gefärbt, auch solange der Fokus im Suchfeld ist.
        bild = anzeige.viewport().grab(lage.adjusted(0, 0, 60, 0)).toImage()
        farben = Counter(bild.pixelColor(x, y).name() for x in range(bild.width()) for y in range(bild.height()))
        assert farben.most_common(1)[0][0] == desktop_hilfe.TREFFER_GRUND, suche


@pytest.mark.parametrize("design", ["schiefer", "dunkel", "kontrast"])
def test_hilfesuche_treffer_in_allen_designs_kraeftig(qtbot, start, darstellung_speicher, design):
    darstellung_speicher["design"] = design
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = desktop_hilfe.HilfeDialog()
    qtbot.addWidget(dialog)
    for gruppe in (QPalette.Active, QPalette.Inactive):
        assert dialog.anzeige.palette().color(gruppe, QPalette.Highlight).name() == desktop_hilfe.TREFFER_GRUND
    dialog.suchfeld.setText("Startnummer")
    dialog.show()
    qtbot.waitExposed(dialog)
    desktop_einstellungen.darstellung_neu_anwenden(dialog)
    for gruppe in (QPalette.Active, QPalette.Inactive):
        assert dialog.anzeige.palette().color(gruppe, QPalette.Highlight).name() == desktop_hilfe.TREFFER_GRUND


def _spalte_verein(dialog):
    zellen = [dialog.tabelle.item(z, 1) for z in range(dialog.tabelle.rowCount())]
    return ["\n".join(x for x in (zelle.text(), zelle.data(UNTERZEILE_ROLLE)) if x) for zelle in zellen]


def test_gleiche_termine_sind_in_der_liste_zu_unterscheiden(qtbot, tmp_path, monkeypatch, _termine_ordner_schuetzen):
    """UX-Test 12/2026, B19: Eine als Kopie importierte Sicherung stand als völlig gleiche Zeile daneben."""
    from contextlib import closing

    from db import init_db, liste_termine, set_veranstaltung
    from db_sicherung import sicherung_erstellen, sicherung_wiederherstellen

    ordner = _termine_ordner_schuetzen
    monkeypatch.setattr(desktop_start, "liste_termine", lambda: liste_termine(ordner))
    for name, verein, datum in (("P.sqlite", "HSV Musterstadt", "2027-03-06"),
                                ("Andere.sqlite", "HSV Musterstadt", "2027-04-10")):
        with closing(init_db(str(ordner / name))) as conn:
            set_veranstaltung(conn, verein=verein, datum=datum)
    zip_pfad = str(tmp_path / "s.zip")
    sicherung_erstellen(zip_pfad)
    dialog = StartDialog()
    qtbot.addWidget(dialog)
    assert _spalte_verein(dialog) == ["HSV Musterstadt"] * 2  # einzelne Termine bleiben, wie sie sind

    sicherung_wiederherstellen(zip_pfad, {"P.sqlite": "P (2).sqlite"})
    dialog._aktualisieren()
    texte = _spalte_verein(dialog)
    assert texte[0] == "HSV Musterstadt" and len(set(texte)) == 3
    zusaetze = {t.dateiname: dialog._zusaetze.get(t.pfad) for t in dialog._termine}
    heute = f"{datetime.date.today():%d.%m.%Y}"
    assert zusaetze["P (2).sqlite"] == f"Kopie 2, unverändert seit der Sicherung vom {heute}"
    assert zusaetze["P.sqlite"].startswith(f"zuletzt benutzt {heute}") and zusaetze["Andere.sqlite"] is None
    zeilen = [dialog.tabelle.rowHeight(z) for z in range(3)]
    assert zeilen[1] == zeilen[2] > zeilen[0]

    # Auch zwei Kopien aus derselben Sicherung und Dateien ohne Zähler bleiben eindeutig.
    sicherung_wiederherstellen(zip_pfad, {"P.sqlite": "X.sqlite"})
    sicherung_wiederherstellen(zip_pfad, {"P.sqlite": "Y.sqlite"})
    dialog.suche_feld.setText("musterstadt 6.3.")
    assert len(set(_spalte_verein(dialog))) == 4
    dialog.suche_feld.setText("kopie")
    assert len(_spalte_verein(dialog)) == 1


def test_kopie_neben_dem_beim_sichern_geoeffneten_termin(qtbot, tmp_path, monkeypatch, _termine_ordner_schuetzen):
    """Weg aus dem UX-Test (B19): in der Ansicht „Datensicherung“ gesichert und als Kopie zurückgeholt. Dann trägt
    auch der Termin selbst den Vermerk; beide Zusätze stimmen und unterscheiden sich."""
    from db import init_db, liste_termine, set_veranstaltung
    from desktop_verwaltung import DatensicherungTab, Wiederherstellung

    ordner = _termine_ordner_schuetzen
    monkeypatch.setattr(desktop_start, "liste_termine", lambda: liste_termine(ordner))
    conn = init_db(str(ordner / "P.sqlite"))
    set_veranstaltung(conn, verein="HSV Musterstadt", datum="2027-03-06")
    zip_pfad = str(tmp_path / "s.zip")
    monkeypatch.setattr("desktop_verwaltung.QFileDialog.getSaveFileName", lambda *a, **k: (zip_pfad, ""))
    monkeypatch.setattr("desktop_verwaltung.QFileDialog.getOpenFileName", lambda *a, **k: (zip_pfad, ""))
    monkeypatch.setattr("desktop_verwaltung.SicherungErstellenDialog.exec", lambda self: QDialog.Accepted)
    monkeypatch.setattr("desktop_verwaltung._datei_gespeichert_melden", lambda *a, **k: None)
    wiederherstellungsberichte(monkeypatch)
    tab = DatensicherungTab(aktueller_pfad=str(ordner / "P.sqlite"), conn=conn)
    qtbot.addWidget(tab)
    tab._sicherung_erstellen()
    monkeypatch.setattr(Wiederherstellung, "_konflikt_abfragen", lambda _self, name, ist_offener_termin=False: "kopie")
    tab._sicherung_wiederherstellen()
    conn.close()
    dialog = StartDialog()
    qtbot.addWidget(dialog)
    heute = f"{datetime.date.today():%d.%m.%Y}"
    kopie, original = sorted(dialog._zusaetze.values())
    assert original == f"unverändert seit der Sicherung vom {heute}"
    assert re.fullmatch(rf"Kopie vom {re.escape(heute)}, \d\d:\d\d", kopie)


def test_kopie_vom_steht_in_uebersicht_und_seitenleiste(qtbot, tmp_path, monkeypatch, _termine_ordner_schuetzen):
    """UX-Test 12/2026: Die Kopie des geöffneten Termins hieß überall wie das Original. Der Zusatz steht nicht in der
    Datei und gilt nicht für eine andere Datei gleichen Namens."""
    import shutil

    import desktop_sicherungsvermerk as vermerk
    from app import HauptFenster
    from db import get_veranstaltung, init_db, liste_termine, set_veranstaltung

    ordner = _termine_ordner_schuetzen
    monkeypatch.setattr(desktop_start, "liste_termine", lambda: liste_termine(ordner))
    for name in ("P.sqlite", "P (2).sqlite"):
        conn = init_db(str(ordner / name))
        set_veranstaltung(conn, verein="HSV Musterstadt", datum="2027-03-06", ort="Musterstadt")
        conn.close()
    kopie = str(ordner / "P (2).sqlite")
    vermerk.kopie_merken(kopie, datetime.datetime(2027, 1, 9, 14, 20))
    text = "Kopie vom 09.01.2027, 14:20"
    dialog = StartDialog(aktueller_pfad=str(ordner / "P.sqlite"))
    qtbot.addWidget(dialog)
    assert {os.path.basename(p): z for p, z in dialog._zusaetze.items()}["P (2).sqlite"] == text

    for pfad, erwartet in ((kopie, True), (str(ordner / "P.sqlite"), False)):
        conn = init_db(pfad)
        fenster = HauptFenster(conn, pfad)
        qtbot.addWidget(fenster)
        leiste = fenster.rahmen.seitenleiste
        assert leiste.verein_label.text() == "HSV Musterstadt" == get_veranstaltung(conn)["verein"]
        assert (text in leiste.termin_label.text()) == erwartet and "Kopie" not in fenster.windowTitle()

    dritte = str(ordner / "P (3).sqlite")
    shutil.copyfile(kopie, dritte)
    vermerk.kopie_merken(dritte, datetime.datetime(2027, 1, 9, 14, 20))
    dialog._aktualisieren()
    assert {f"{text}, P (2).sqlite", f"{text}, P (3).sqlite"} < set(dialog._zusaetze.values())  # gleicher Zeitpunkt

    shutil.copyfile(ordner / "P.sqlite", ordner / "neu")
    andere = str(ordner / "Q.sqlite")
    os.replace(ordner / "neu", andere)
    assert vermerk.kopie_text(andere) == "" == vermerk.kopie_text(None)
    vermerk.kopie_merken(andere, datetime.datetime(2027, 1, 9, 14, 20))
    shutil.copyfile(andere, ordner / "neu")
    os.replace(ordner / "neu", andere)  # jetzt eine andere Datei unter demselben Namen
    assert vermerk.kopie_text(andere) == ""
    with monkeypatch.context() as m:  # Laufwerk ohne Dateinummern: im Zweifel kein Zusatz
        m.setattr(vermerk, "_dateinummer", lambda _pfad: "")
        vermerk.kopie_merken(andere, datetime.datetime(2027, 1, 9, 14, 20))
        assert vermerk.kopie_text(andere) == ""
    vermerk.kopie_merken(kopie, None)
    assert vermerk.kopie_text(kopie) == "Kopie aus einer Sicherung"
    vermerk.vergessen(kopie)
    assert vermerk.kopie_text(kopie) == ""
