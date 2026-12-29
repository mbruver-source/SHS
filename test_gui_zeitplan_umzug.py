"""GUI-Tests: Block oder Pause einem anderen Richter geben, mit der Maus und ohne (Marco 24.12.2026).

Das Ziehen selbst (QDrag) führt das Betriebssystem aus; die Tests beginnen mit echten Mausereignissen und schicken
der Zielspalte danach dieselben Ereignisse wie Qt. Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent
from PySide6.QtWidgets import QApplication, QListWidget, QMessageBox
from db import (
    add_zeitplan_pause,
    add_zeitplan_pause_bei_allen,
    add_zeitplan_pruefungsblock,
    add_zeitplan_richter,
    list_zeitplan_eintraege,
    list_zeitplan_richter,
    loesche_zeitplan_eintrag,
    loesche_zeitplan_richter,
    zeitplan_stand,
)
from desktop_zeitplan import ZeitplanTab
from gui_hilfen import *  # noqa: F401,F403


@pytest.fixture
def plan(qtbot, conn):
    """Funktion (Zahl der Richter) -> Ansicht. Anna: Fläche 09:00-09:20, Pause 09:20-09:40. Bernd: Trümmer
    09:00-09:20, Behältnisse 09:20-09:40. Weitere Richter ohne Plan."""
    def bauen(anzahl: int, breite: int = 1500):
        for i in range(2):
            _teilnehmer_anlegen(conn, nachname=f"F{i}", disziplin="Flächensuche", startnummer=1 + i)
            _teilnehmer_anlegen(conn, nachname=f"T{i}", disziplin="Trümmerfeld", startnummer=11 + i)
            _teilnehmer_anlegen(conn, nachname=f"B{i}", disziplin="Behältnisstrecke", startnummer=21 + i)
        r = [add_zeitplan_richter(conn, name) for name in ("Anna", "Bernd", "Clara", "Doris", "Emil")[:anzahl]]
        ids = {"flaeche": add_zeitplan_pruefungsblock(conn, r[0], "ED", 1, "Flächensuche", 10),
               "pause": add_zeitplan_pause(conn, r[0], 20, "Kaffee")}
        if anzahl > 1:
            ids["truemmer"] = add_zeitplan_pruefungsblock(conn, r[1], "ED", 1, "Trümmerfeld", 10)
            ids["behaeltnis"] = add_zeitplan_pruefungsblock(conn, r[1], "ED", 1, "Behältnisstrecke", 10)
        tab = ZeitplanTab(conn)
        qtbot.addWidget(tab)
        tab.resize(breite, 700)
        tab.show()
        qtbot.waitExposed(tab)
        qtbot.wait(20)
        return tab, r, ids
    return bauen


def _waehlen(tab, eintrag_id):
    for liste in tab._listen:
        for i in range(liste.count()):
            if liste.item(i).data(Qt.UserRole) == eintrag_id:
                liste.setCurrentRow(i)
                return liste
    raise AssertionError(eintrag_id)


def _spalten(tab) -> list[list[int]]:
    return [liste.eintrag_ids() for liste in tab._listen]


def _an(liste, eintrag_id, oben: bool) -> QPoint:
    """Punkt in der oberen bzw. unteren Hälfte des Blocks."""
    zeilen = [liste.visualItemRect(liste.item(i)) for i in range(liste.count())
              if liste.item(i).data(Qt.UserRole) == eintrag_id]
    return QPoint(60, zeilen[0].top() + 4 if oben else zeilen[-1].bottom() - 8)


def _ziehen(qtbot, monkeypatch, quelle, eintrag_id, unterwegs) -> None:
    """Drückt und bewegt die Maus auf dem Block; statt des Betriebssystems macht `unterwegs()` den Rest."""
    gelaufen = []
    monkeypatch.setattr(QListWidget, "startDrag", lambda liste, _aktionen: (gelaufen.append(liste), unterwegs()))
    start = _an(quelle, eintrag_id, True)
    feld = quelle.viewport()
    qtbot.mousePress(feld, Qt.LeftButton, pos=start)
    for schritt in (8, 20, 30):
        qtbot.mouseMove(feld, start + QPoint(schritt, 0))
        QApplication.sendEvent(feld, _maus_bewegt(feld, start + QPoint(schritt, 0)))
    qtbot.mouseRelease(feld, Qt.LeftButton, pos=start + QPoint(30, 0))
    assert gelaufen[:1] == [quelle]


def _maus_bewegt(feld, punkt):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QMouseEvent

    return QMouseEvent(QEvent.MouseMove, QPointF(punkt), QPointF(feld.mapToGlobal(punkt)), Qt.NoButton, Qt.LeftButton,
                       Qt.NoModifier)


_DATEN = []  # QMimeData muss die Ereignisse überleben


def _ereignis(art, liste, punkt):
    _DATEN.append(QMimeData())
    if art is QDropEvent:
        event = QDropEvent(QPointF(punkt), Qt.MoveAction, _DATEN[-1], Qt.LeftButton, Qt.NoModifier)
    else:
        event = art(punkt, Qt.MoveAction, _DATEN[-1], Qt.LeftButton, Qt.NoModifier)
    QApplication.sendEvent(liste.viewport(), event)
    return event


def _hinein_und_loslassen(liste, punkt):
    assert _ereignis(QDragEnterEvent, liste, punkt).isAccepted()
    assert _ereignis(QDragMoveEvent, liste, punkt).isAccepted()
    assert liste._marke is not None
    _ereignis(QDropEvent, liste, punkt)
    assert liste._marke is None


@pytest.mark.parametrize("anzahl", [2, 3, 5])
def test_ziehen_in_eine_andere_spalte(qtbot, monkeypatch, plan, conn, anzahl):
    """Genau dort eingefügt, wo losgelassen wurde: obere Hälfte eines Blocks davor, untere dahinter."""
    tab, _r, ids = plan(anzahl)
    anna, bernd = tab._listen[:2]
    _ziehen(qtbot, monkeypatch, anna, ids["flaeche"],
            lambda: _hinein_und_loslassen(bernd, _an(bernd, ids["truemmer"], False)))
    qtbot.waitUntil(lambda: _spalten(tab)[:2] == [[ids["pause"]], [ids["truemmer"], ids["flaeche"], ids["behaeltnis"]]])
    assert tab._gewaehlte_liste() is tab._listen[1] and tab._listen[1].gewaehlter_eintrag() == ids["flaeche"]
    assert tab.fuss.meldung() == "„Fläche LK 1“ steht jetzt um 09:20 Uhr bei Bernd."
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[1])

    anna, bernd = tab._listen[:2]
    _ziehen(qtbot, monkeypatch, anna, ids["pause"],
            lambda: _hinein_und_loslassen(bernd, _an(bernd, ids["truemmer"], True)))
    qtbot.waitUntil(lambda: _spalten(tab)[1] == [ids["pause"], ids["truemmer"], ids["flaeche"], ids["behaeltnis"]])
    # Zurück in die jetzt leere Spalte.
    anna, bernd = tab._listen[:2]
    assert anna.count() == 0
    _ziehen(qtbot, monkeypatch, bernd, ids["behaeltnis"], lambda: _hinein_und_loslassen(anna, QPoint(40, 200)))
    qtbot.waitUntil(lambda: _spalten(tab)[0] == [ids["behaeltnis"]])
    assert [e["reihenfolge"] for e in list_zeitplan_eintraege(conn, tab._listen[1].richter_id)] == [0, 1, 2]


def test_ziehen_abgebrochen_oder_daneben(qtbot, monkeypatch, plan, conn):
    """Esc, Loslassen daneben und eine fremde Ansicht ändern nichts; die Marke verschwindet."""
    tab, _r, ids = plan(2)
    vorher = zeitplan_stand(conn)
    anna, bernd = tab._listen
    punkt = _an(bernd, ids["truemmer"], False)

    def abbrechen():
        _ereignis(QDragEnterEvent, bernd, punkt)
        assert bernd._marke is not None and tab._zug_takt.isActive()
        QApplication.sendEvent(bernd.viewport(), QDragLeaveEvent())
        assert bernd._marke is None
        _ereignis(QDragEnterEvent, bernd, punkt)

    _ziehen(qtbot, monkeypatch, anna, ids["flaeche"], abbrechen)
    assert bernd._marke is None and not tab._zug_takt.isActive()
    andere = ZeitplanTab(conn)
    qtbot.addWidget(andere)
    andere.resize(1500, 700)
    andere.show()

    def in_fremder_ansicht():
        assert not _ereignis(QDragEnterEvent, andere._listen[1], punkt).isAccepted()
        _ereignis(QDropEvent, andere._listen[1], punkt)
    _ziehen(qtbot, monkeypatch, anna, ids["flaeche"], in_fremder_ansicht)
    qtbot.wait(30)
    assert not _ereignis(QDragEnterEvent, bernd, punkt).isAccepted()  # ohne laufendes Ziehen
    assert zeitplan_stand(conn) == vorher and _spalten(tab)[0] == [ids["flaeche"], ids["pause"]]


def test_ziehen_am_rand_rollt_waagerecht(qtbot, monkeypatch, plan):
    """Die Zielspalte rollt herein; losgelassen wird in der Spalte unter dem Zeiger, auch wenn sich Qt noch die alte
    merkt."""
    tab, _r, ids = plan(5, breite=1000)
    leiste = tab._scroll.horizontalScrollBar()
    assert leiste.maximum() > 0 and leiste.value() == 0
    anna = tab._listen[0]
    feld = tab._scroll.viewport()
    rand = feld.mapToGlobal(QPoint(feld.width() - 60, 200))

    def unterwegs():
        tab._zug_rollen(feld.mapToGlobal(QPoint(feld.width() // 2, 200)))
        assert leiste.value() == 0  # nur am Rand
        for _ in range(300):
            tab._zug_rollen(feld.mapToGlobal(QPoint(feld.width() - 10, 200)))
        assert leiste.value() == leiste.maximum()
        # Unmittelbar: sendEvent stellt nur zu, wenn Qt selbst ein Ziehen aus dieser Liste kennt.
        _DATEN.append(QMimeData())
        anna.dropEvent(QDropEvent(QPointF(anna.viewport().mapFromGlobal(rand)), Qt.MoveAction, _DATEN[-1],
                                  Qt.LeftButton, Qt.NoModifier))

    _ziehen(qtbot, monkeypatch, anna, ids["flaeche"], unterwegs)
    qtbot.waitUntil(lambda: _spalten(tab)[4] == [ids["flaeche"]])
    assert leiste.value() == leiste.maximum()  # bleibt stehen, wo der Block jetzt zu sehen ist


def test_knopf_und_menue_je_nach_zahl_der_richter(qtbot, plan, conn):
    tab, r, ids = plan(1)
    _waehlen(tab, ids["flaeche"])
    texte = lambda: [a.text() for a in tab._block_menue().actions()]  # noqa: E731
    assert tab.zu_richter_btn.isHidden() and tab.zu_anderem_btn.isHidden()
    assert texte() == ["Hoch", "Runter", "Pause danach…", "Bearbeiten…", "Entfernen"]

    lang = "Friederike & Leonore von Musterhausen-Beispiel"
    zweite = add_zeitplan_richter(conn, lang)
    tab.aktualisieren()
    assert tab.zu_richter_btn.isVisible() and tab.zu_anderem_btn.isHidden()
    assert tab.zu_richter_btn.text().startswith("Zu Friederike &&") and tab.zu_richter_btn.text().endswith("…")
    assert "Friederike &amp; Leonore von Musterhausen-Beispiel" in tab.zu_richter_btn.toolTip()
    breite = tab.zu_richter_btn.sizeHint().width()
    qtbot.mouseClick(tab.zu_richter_btn, Qt.LeftButton)
    assert _spalten(tab) == [[ids["pause"]], [ids["flaeche"]]]
    assert tab.zu_richter_btn.text() == "Zu Anna" and tab.zu_richter_btn.sizeHint().width() == breite

    add_zeitplan_richter(conn, " anna ")  # gleicher Name: die Spalte steht dabei
    tab.aktualisieren()
    assert tab.zu_richter_btn.isHidden() and tab.zu_anderem_btn.isVisible()
    assert texte()[2] == "Zu anderem Richter"
    menue = tab._block_menue()
    unter = menue.actions()[2].menu()
    assert [a.text().strip() for a in unter.actions()] == ["Anna (Spalte 1)", "anna (Spalte 3)"]
    unter.actions()[1].trigger()
    assert _spalten(tab) == [[ids["pause"]], [], [ids["flaeche"]]]
    knopf_menue = tab.zu_anderem_btn.menu()
    knopf_menue.aboutToShow.emit()
    assert len(knopf_menue.actions()) == 2
    assert zweite in {rid for rid, _name in tab._andere_richter()} and r[0] in {rid for rid, _n in tab._andere_richter()}


def test_ohne_maus_an_die_bisherige_uhrzeit_und_sichtbar(qtbot, plan):
    """Leertaste auf „Zu anderem Richter“, Name im Menü: Der Block kommt an seine bisherige Uhrzeit, seine Spalte
    rollt ins Bild, die Tastatur steht dort."""
    tab, r, ids = plan(5, breite=1000)
    tab.activateWindow()
    _waehlen(tab, ids["pause"])  # 09:20
    tab.zu_anderem_btn.setFocus()
    qtbot.keyClick(tab.zu_anderem_btn, Qt.Key_Tab)  # letzte Eingabe: Tastatur
    tab.zu_anderem_btn.menu().aboutToShow.emit()
    tab.zu_anderem_btn.menu().actions()[0].trigger()
    assert _spalten(tab)[1] == [ids["truemmer"], ids["pause"], ids["behaeltnis"]]
    assert tab.fuss.meldung() == "„Kaffee“ steht jetzt um 09:20 Uhr bei Bernd."
    tab._gewaehlten_umziehen(r[4])
    qtbot.waitUntil(lambda: QApplication.focusWidget() is tab._listen[4])
    qtbot.wait(30)
    assert tab._listen[4].gewaehlter_eintrag() == ids["pause"]
    feld = tab._scroll.viewport()
    mitte = tab._listen[4].mapTo(feld, tab._listen[4].rect().center())
    assert feld.rect().contains(mitte)


def test_umzug_aus_der_grossansicht(qtbot, plan):
    """Dort gibt es nur eine Spalte; danach sind wieder alle zu sehen, sonst wäre der Block weg."""
    tab, r, ids = plan(3)
    tab._gross_anzeigen(r[0])
    _waehlen(tab, ids["flaeche"])
    assert tab.zu_anderem_btn.isVisible() and len(tab._andere_richter()) == 2
    tab._gewaehlten_umziehen(r[2])
    assert len(tab._listen) == 3 and _spalten(tab)[2] == [ids["flaeche"]]
    assert tab._gewaehlte_liste() is tab._listen[2]


def test_umzug_zuruecknehmen(qtbot, plan, conn):
    """Genau ein Schritt; die Meldung nennt Block und Zielrichter."""
    tab, r, ids = plan(3)
    vorher = zeitplan_stand(conn)
    _waehlen(tab, ids["flaeche"])
    tab._gewaehlten_umziehen(r[1])
    assert zeitplan_stand(conn) != vorher and tab.fuss.rueckgaengig_knopf.isVisible()
    qtbot.mouseClick(tab.fuss.rueckgaengig_knopf, Qt.LeftButton)
    assert zeitplan_stand(conn) == vorher
    assert tab.fuss.meldung() == "Rückgängig gemacht: Verschieben von „Fläche LK 1“ zu Bernd."
    assert tab._gewaehlte_liste() is tab._listen[0] and not tab.rueckgaengig_btn.isEnabled()


@pytest.mark.parametrize("was", ["eintrag", "richter", "zielstelle"])
def test_umzug_inzwischen_anderswo_geaendert(qtbot, plan, conn, monkeypatch, was):
    """Zweites Programmfenster: verständliche Meldung, nichts verändert, die Ansicht zeigt den neuen Stand."""
    tab, r, ids = plan(3)
    meldungen = []
    monkeypatch.setattr(QMessageBox, "information", lambda _p, titel, text: meldungen.append((titel, text)))
    {"eintrag": lambda: loesche_zeitplan_eintrag(conn, ids["flaeche"]),
     "richter": lambda: loesche_zeitplan_richter(conn, r[1]),
     "zielstelle": lambda: loesche_zeitplan_eintrag(conn, ids["behaeltnis"])}[was]()
    vorher = zeitplan_stand(conn)
    assert not tab._eintrag_umziehen(ids["flaeche"], r[1], ids["behaeltnis"])
    assert zeitplan_stand(conn) == vorher
    assert meldungen[0][0] == "Nichts verschoben" and "inzwischen an anderer Stelle geändert" in meldungen[0][1]
    assert [lw.richter_id for lw in tab._listen] == [x["id"] for x in list_zeitplan_richter(conn)]


def test_ueberschneidung_nach_dem_ziehen_wird_gemeldet_nicht_gesperrt(qtbot, monkeypatch, conn):
    for i in range(2):
        _teilnehmer_anlegen(conn, nachname=f"D{i}", art="DK", disziplin=None, startnummer=1 + i)
    anna, bernd = add_zeitplan_richter(conn, "Anna"), add_zeitplan_richter(conn, "Bernd")
    add_zeitplan_pruefungsblock(conn, anna, "DK", 1, "Trümmerfeld", 10)
    pause = add_zeitplan_pause(conn, anna, 60, "Mittag")
    flaeche = add_zeitplan_pruefungsblock(conn, anna, "DK", 1, "Flächensuche", 10)
    tab = ZeitplanTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1200, 700)
    tab.show()
    assert tab.konflikt_hinweis.isHidden()
    _ziehen(qtbot, monkeypatch, tab._listen[0], flaeche, lambda: _hinein_und_loslassen(tab._listen[1], QPoint(40, 100)))
    qtbot.waitUntil(lambda: _spalten(tab)[1] == [flaeche])
    assert not tab.konflikt_hinweis.isHidden() and "Überschneidung" in tab.konflikt_hinweis.text_label.text()
    assert _spalten(tab)[0][1] == pause and list_zeitplan_eintraege(conn, bernd)[0]["id"] == flaeche


def test_feste_pause_nennt_geplante_und_tatsaechliche_uhrzeit(qtbot, plan, conn):
    """UX-Test 12/2026: „09:20–09:35 · fest um 09:15 Uhr“ las sich wie ein Widerspruch."""
    tab, r, ids = plan(2)
    add_zeitplan_pause_bei_allen(conn, "09:20", 15, "Mittag", fest=True)
    tab.aktualisieren()
    texte = lambda s: [tab._listen[s].item(i).text() for i in range(tab._listen[s].count())]  # noqa: E731
    assert "09:20–09:35  Pause: Mittag (fest um 09:20 Uhr)" in texte(1)
    pause = next(e["id"] for e in list_zeitplan_eintraege(conn, r[1]) if e["typ"] == "pause")
    _waehlen(tab, pause)
    tab._eintrag_verschieben(tab._listen[1], 1)
    zeiten = "geplant 09:20, beginnt erst 09:40 – mit „Bearbeiten…“ neu einordnen"
    assert f"09:40–09:55  Pause: Mittag ({zeiten})" in texte(1)
    assert zeiten in tab.fuss.text_label.text()
