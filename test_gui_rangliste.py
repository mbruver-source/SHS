"""GUI-Tests: Ansicht „Rangliste“ (desktop_rangliste.py) mit einer Karte je Prüfung, Dezember 2026.

Die fachlichen Tests zu Stechen, Gleichstand, Wertnoten und Druck stehen in test_gui_auswertung.py.
Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QItemSelectionModel, QPoint, Qt
from PySide6.QtWidgets import QApplication, QTableWidget

import db as _db_modul
import desktop_gemeinsam
from app import HauptFenster
from db import eintragen_ergebnis, set_veranstaltung, setze_ergebnis_status
from desktop_bausteine import UNTERZEILE_ROLLE
from desktop_einstellungen import darstellung_neu_anwenden
from desktop_rangliste import HUND, NAME, NR, PLATZ, PUNKTE, SPALTEN, SUCHE, WERTNOTE, AuswertungTab, spaltenbreiten
from gui_hilfen import *  # noqa: F401,F403


def _start(conn, name, nummer, punkte=None, disziplin="Flächensuche", stufe=1, **weitere):
    """Legt einen Start an; `punkte` = (Suche, Anzeige)."""
    tid = _teilnehmer_anlegen(conn, nachname=name, startnummer=nummer, disziplin=disziplin, stufe=stufe, **weitere)
    if punkte:
        eintragen_ergebnis(conn, tid, disziplin, *punkte)
    return tid


def _tab(qtbot, conn) -> AuswertungTab:
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1000, 640)
    tab.show()
    qtbot.wait(20)  # die Karten entstehen beim Anzeigen, ihr Platz im Rollbereich danach
    return tab


def _sichtbar(tab) -> list[str]:
    return [pruefung for pruefung, karte in tab.karten.items() if not karte.isHidden()]


def _namen(karte) -> list[str]:
    return [karte.tabelle.item(r, NAME).text().split(",")[0] for r in range(karte.tabelle.rowCount())]


@pytest.fixture
def drei_pruefungen(conn):
    """Fläche LK 1 vollständig, Fläche LK 2 mit einem offenen Start, Trümmer LK 1 ganz offen."""
    _start(conn, "Albers", 1, (50, 30), rufname_hund="Aika")
    _start(conn, "Brandt", 2, (55, 38), rufname_hund="Bruno")
    _start(conn, "Claasen", 3, (48, 30), stufe=2)
    _start(conn, "Dorn", 13, stufe=2)
    _start(conn, "Ehlers", 5, disziplin="Trümmerfeld")
    return conn


def test_je_pruefung_eine_karte_mit_stand(qtbot, drei_pruefungen):
    tab = _tab(qtbot, drei_pruefungen)
    assert list(tab.karten) == ["Trümmer LK 1", "Fläche LK 1", "Fläche LK 2"]
    leer, voll, halb = tab.karten.values()

    assert _namen(voll) == ["Brandt", "Albers"]
    assert (voll.lang_label.text(), voll.stand.text(), voll.anzahl_label.text()) == (
        "Flächensuche, Leistungsklasse 1", "vollständig", "2 von 2 bewertet")
    assert voll.fehlt_label.isHidden() and voll.saetze_label.isHidden()

    assert (halb.stand.text(), halb.anzahl_label.text()) == ("Zwischenstand", "1 von 2 bewertet")
    assert halb.fehlt_label.text() == "Fehlt noch: Max Dorn (Nr. 13)"

    # Ohne Ergebnis nur der Kopf und wer fehlt, keine leere Tabelle und kein „Zwischenstand“.
    assert leer.tabelle.isHidden() and leer.stand.isHidden()
    assert leer.fehlt_label.text() == "Fehlt noch: Max Ehlers (Nr. 5)"


@pytest.mark.parametrize("suche, erwartet", [
    ("brandt", {"Fläche LK 1": ["Brandt"]}),
    ("aika", {"Fläche LK 1": ["Albers"]}),
    ("1", {"Fläche LK 1": ["Albers"]}),  # genau diese Startnummer, nicht auch die 13
    ("13", {"Fläche LK 2": []}),  # noch ohne Ergebnis: die Karte bleibt stehen
    ("xyz", {}),
])
def test_suche_filtert_nach_name_hund_und_startnummer(qtbot, drei_pruefungen, suche, erwartet):
    tab = _tab(qtbot, drei_pruefungen)
    assert not tab.alle_zeigen_btn.isVisible()
    tab.filter_name.setText(suche)
    assert {p: _namen(tab.karten[p]) for p in _sichtbar(tab)} == erwartet
    assert tab.gezeigt_label.text() == ("1 Start gezeigt" if erwartet else "0 Starts gezeigt")
    assert tab.leer_label.isVisible() == (not erwartet)
    # Stand und Fehlende beschreiben die ganze Prüfung, nicht das Suchergebnis.
    assert tab.karten["Fläche LK 1"].anzahl_label.text() == "2 von 2 bewertet"

    qtbot.mouseClick(tab.alle_zeigen_btn, Qt.LeftButton)
    assert len(_sichtbar(tab)) == 3 and not tab.alle_zeigen_btn.isVisible()


def test_suche_und_pruefung_zusammen(qtbot, drei_pruefungen):
    tab = _tab(qtbot, drei_pruefungen)
    tab.filter_combo.setCurrentText("Fläche LK 2")
    assert _sichtbar(tab) == ["Fläche LK 2"]
    tab.filter_name.setText("Brandt")
    assert _sichtbar(tab) == []
    assert tab.leer_label.text() == "Kein Treffer. Suche oder Prüfung ändern."


def test_druckknopf_sagt_was_gedruckt_wird(qtbot, drei_pruefungen):
    """Die Suche wirkt nicht auf den Druck; Beschriftung und Hinweis lassen daran keinen Zweifel."""
    tab = _tab(qtbot, drei_pruefungen)
    breite = tab.drucken_btn.width()
    assert tab.drucken_btn.text() == "Alle drucken (PDF)…"
    tab.filter_name.setText("Brandt")
    assert tab.drucken_btn.text() == "Alle drucken (PDF)…"
    assert "für alle Prüfungen. Die Suche ändert daran nichts." in tab.drucken_btn.toolTip()
    tab.filter_combo.setCurrentText("Fläche LK 2")
    assert tab.drucken_btn.text() == "Fläche LK 2 drucken (PDF)…"
    assert "nur für Fläche LK 2. Die Suche ändert daran nichts." in tab.drucken_btn.toolTip()
    assert tab.drucken_btn.width() == breite


def test_sortieren_wirkt_auf_alle_karten_und_ueberlebt_das_neuladen(qtbot, conn):
    for nummer, (name, punkte, stufe) in enumerate(
            [("Zorn", 58, 1), ("Adler", 50, 1), ("Yildiz", 57, 2), ("Berg", 49, 2)], start=1):
        _start(conn, name, nummer, (punkte, 30), stufe=stufe)
    tab = _tab(qtbot, conn)
    eins, zwei = tab.karten.values()
    assert (_namen(eins), _namen(zwei)) == (["Zorn", "Adler"], ["Yildiz", "Berg"])
    qtbot.mouseClick(eins.tabelle.horizontalHeader().viewport(), Qt.LeftButton,
                     pos=_kopfmitte(eins.tabelle, NAME))
    assert (_namen(eins), _namen(zwei)) == (["Adler", "Zorn"], ["Berg", "Yildiz"])
    tab.aktualisieren()
    assert (_namen(eins), _namen(zwei)) == (["Adler", "Zorn"], ["Berg", "Yildiz"])


def _kopfmitte(tabelle, spalte):
    kopf = tabelle.horizontalHeader()
    return QPoint(kopf.sectionViewportPosition(spalte) + kopf.sectionSize(spalte) // 2, kopf.height() // 2)


def test_nur_eine_auswahl_ueber_alle_karten(qtbot, drei_pruefungen):
    tab = _tab(qtbot, drei_pruefungen)
    eins, zwei = tab.karten["Fläche LK 1"].tabelle, tab.karten["Fläche LK 2"].tabelle
    eins.setCurrentCell(0, NAME)
    assert tab.bewertungsbogen_btn.isEnabled() and tab.bewertungsbogen_btn.isVisible()
    assert tab.fuss.text_label.text() == "Nr. 2 · Max Brandt mit Bruno · Fläche LK 1"
    zwei.setCurrentCell(0, NAME)
    assert not eins.selectionModel().hasSelection() and eins.currentRow() == -1
    assert tab._teilnehmer_id_der_aktuellen_zeile() == zwei.item(0, NR).data(Qt.UserRole)
    assert "Max Claasen" in tab.fuss.text_label.text()
    # Zurück auf dieselbe Zeile wie vorher: sie muss sich wieder wählen lassen.
    eins.setCurrentCell(0, NAME)
    assert not zwei.selectionModel().hasSelection() and "Max Brandt" in tab.fuss.text_label.text()


def test_auswahl_bleibt_beim_neuladen_am_selben_start(qtbot, drei_pruefungen):
    tab = _tab(qtbot, drei_pruefungen)
    tabelle = tab.karten["Fläche LK 1"].tabelle
    tabelle.setCurrentCell(1, NAME)
    tid = tab._teilnehmer_id_der_aktuellen_zeile()
    eintragen_ergebnis(drei_pruefungen, tid, "Flächensuche", 60, 40)  # jetzt Platz 1
    tab.aktualisieren()
    assert tab.karten["Fläche LK 1"].tabelle is tabelle  # die Karte bleibt, samt Tastaturfokus
    assert tabelle.currentRow() == 0 and tab._teilnehmer_id_der_aktuellen_zeile() == tid
    # Weggefiltert ist nichts mehr gewählt, sonst ginge der Bewertungsbogen an jemanden, den man nicht sieht.
    tab.filter_combo.setCurrentText("Fläche LK 2")
    assert not tab.bewertungsbogen_btn.isEnabled() and tab._teilnehmer_id_der_aktuellen_zeile() is None


def test_tastatur_in_den_karten(qtbot, conn):
    """Tab führt von Karte zu Karte statt von Zelle zu Zelle, die Pfeiltasten bewegen die Auswahl und der
    Ausschnitt rollt mit."""
    for nummer in range(1, 41):
        _start(conn, f"Start{nummer:02d}", nummer, (59 - nummer, 40), stufe=1 if nummer < 39 else 2)
    tab = _tab(qtbot, conn)
    qtbot.waitExposed(tab)
    eins, zwei = (karte.tabelle for karte in tab.karten.values())
    qtbot.waitUntil(lambda: tab.karten_bereich.verticalScrollBar().maximum() > 0)  # erst dann kann er rollen
    eins.setFocus()
    qtbot.keyClick(eins, Qt.Key_Tab)
    assert tab.focusWidget() is zwei
    qtbot.keyClick(zwei, Qt.Key_Backtab, Qt.ShiftModifier)
    assert tab.focusWidget() is eins
    eins.setCurrentCell(0, NAME)
    tab.karten_bereich.verticalScrollBar().setValue(0)
    for _ in range(30):
        qtbot.keyClick(eins, Qt.Key_Down)
    assert eins.currentRow() == 30
    zeile = eins.visualItemRect(eins.item(30, NAME))
    oben = eins.viewport().mapTo(tab.karten_bereich.viewport(), zeile.topLeft()).y()
    assert 0 <= oben and oben + zeile.height() <= tab.karten_bereich.viewport().height()


def test_klick_in_angeschnittene_zeile_rollt_nicht(qtbot, conn):
    """Sonst wählte der zweite Klick eines Doppelklicks den Nachbarn; die Tastatur rollt danach wieder."""
    for nummer in range(1, 31):
        _start(conn, f"Start{nummer:02d}", nummer, (59 - nummer, 40))
    tab = _tab(qtbot, conn)
    tabelle = tab.karten["Fläche LK 1"].tabelle
    leiste, flaeche = tab.karten_bereich.verticalScrollBar(), tabelle.viewport()
    qtbot.waitUntil(lambda: leiste.maximum() > 0)
    r = tabelle.visualItemRect(tabelle.item(10, NAME))
    leiste.setValue(flaeche.mapTo(tab.karten_bereich.widget(), r.topLeft()).y() + 5)
    stand = leiste.value()
    ort = flaeche.mapTo(tab, r.center())
    for art in ("mouseClick", "mouseDClick", "mouseRelease"):
        getattr(qtbot, art)(flaeche, Qt.LeftButton, pos=flaeche.mapFrom(tab, ort))
        QApplication.processEvents()
        assert tabelle.currentRow() == 10 and leiste.value() == stand
    qtbot.keyClick(tabelle, Qt.Key_Up)
    assert tabelle.currentRow() == 9 and leiste.value() < stand


def test_zweite_zeile_nennt_den_grund(qtbot, conn):
    dk = _teilnehmer_anlegen(conn, nachname="Knapp", startnummer=1, art="DK", stufe=1, disziplin=None)
    for disziplin, punkte in (("Trümmerfeld", (55, 35)), ("Flächensuche", (40, 25)), ("Behältnisstrecke", (30, 30))):
        eintragen_ergebnis(conn, dk, disziplin, *punkte)
    _start(conn, "Einzel", 2, (40, 20))
    dq = _start(conn, "Weg", 3, stufe=2)
    setze_ergebnis_status(conn, dq, True, False, dq_grund="fehlverhalten_hf")
    ab = _start(conn, "Krank", 4, (30, 10), stufe=2)
    setze_ergebnis_status(conn, ab, False, True, abbruch_grund="krankheit")
    tab = _tab(qtbot, conn)

    def zeile(pruefung, name):
        t = tab.karten[pruefung].tabelle
        row = _namen(tab.karten[pruefung]).index(name)
        return {s: (t.item(row, s).text(), t.item(row, s).data(UNTERZEILE_ROLLE) or "") for s in range(len(SPALTEN))}

    knapp = zeile("DK LK 1", "Knapp")
    assert knapp[WERTNOTE] == ("nicht Bestanden (nB)", "unter 70: Flächensuche, Behältnisstrecke")
    assert (knapp[PLATZ][0], knapp[PUNKTE][0], knapp[SUCHE][0]) == ("–", "215", "125")
    assert zeile("Fläche LK 1", "Einzel")[WERTNOTE][1] == "unter 70 Punkten"
    weg = zeile("Fläche LK 2", "Weg")
    assert weg[WERTNOTE] == ("Disqualifikation", "wegen unsportlichen Verhaltens")
    assert (weg[PUNKTE], weg[SUCHE]) == (("–", ""), ("–", ""))
    krank = zeile("Fläche LK 2", "Krank")
    assert krank[WERTNOTE] == ("Abbruch", "wegen Krankheit") and krank[PUNKTE] == ("40", "Teilbewertung")


def test_leerer_termin(qtbot, conn):
    tab = _tab(qtbot, conn)
    assert tab.karten == {} and tab.leer_label.text() == "Noch keine Starts in diesem Termin."
    assert not tab.hinweis_offen.isVisible()


def test_spaltenbreiten_geben_nur_dehnbaren_platz_ab():
    noetig, mindestens = [80, 40, 200, 100, 70, 90, 220], [60, 30, 50, 50, 60, 90, 80]
    weit = spaltenbreiten(noetig, mindestens, 1000)
    eng = spaltenbreiten(noetig, mindestens, 700)
    assert sum(weit) == 1000 and all(w >= n for w, n in zip(weit, noetig))
    assert sum(eng) <= 700
    for spalte in (PLATZ, NR, PUNKTE, SUCHE):
        assert weit[spalte] == eng[spalte] == noetig[spalte]
    for spalte in (NAME, HUND, WERTNOTE):
        assert mindestens[spalte] <= eng[spalte] < noetig[spalte]
    # Reicht es, die zweite Zeile der Wertnote (Grund) zu kürzen, bleibt der Name ganz.
    grund_gekuerzt = spaltenbreiten(noetig, mindestens, 700, wertnote=110)
    assert grund_gekuerzt == [80, 40, 200, 100, 70, 90, 120]
    # Noch weniger geht nicht: unter das Mindestmaß wird nichts gestaucht.
    assert spaltenbreiten(noetig, mindestens, 100)[NAME] == mindestens[NAME]


def test_karten_entstehen_erst_beim_anzeigen(qtbot, conn):
    """Spart Zeit beim Öffnen des Termins und beim Designwechsel; Knöpfe und Hinweise stimmen trotzdem."""
    _start(conn, "Albers", 1, (50, 30))
    _start(conn, "Brandt", 2)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    assert not tab.findChildren(QTableWidget)
    assert "1 Start" in tab.hinweis_offen.text()
    tab.aktualisieren()
    assert not tab.findChildren(QTableWidget)
    tab.show()
    assert len(tab.findChildren(QTableWidget)) == 1
    assert _namen(tab.karten["Fläche LK 1"]) == ["Albers"]


def test_neu_laden_fuellt_die_karten_nur_bei_neuem_stand(qtbot, conn, monkeypatch):
    albers = _start(conn, "Albers", 1, (50, 30))
    tab = _tab(qtbot, conn)
    gefuellt = []
    original = tab._karte_fuellen
    monkeypatch.setattr(tab, "_karte_fuellen", lambda *a: (gefuellt.append(1), original(*a)))
    tab.aktualisieren()
    assert not gefuellt
    eintragen_ergebnis(conn, albers, "Flächensuche", 40, 30)
    tab.aktualisieren()
    assert gefuellt and tab.karten["Fläche LK 1"].tabelle.item(0, PUNKTE).text() == "70"


def test_designwechsel_verwirft_die_karten_der_verborgenen_ansicht(qtbot, conn):
    """Qt gestaltet dann ein Dutzend Tabellen weniger neu; gewählte Zeile und Sortierung bleiben."""
    _start(conn, "Albers", 1, (50, 30))
    brandt = _start(conn, "Brandt", 2, (55, 35))
    tab = _tab(qtbot, conn)
    tab._spalte_geklickt(NAME)
    tab.karten["Fläche LK 1"].tabelle.setCurrentCell(1, NR)
    tab.vor_darstellungswechsel()
    assert len(tab.findChildren(QTableWidget)) == 1  # sichtbar: bleibt
    tab.hide()
    tab.vor_darstellungswechsel()
    assert not tab.findChildren(QTableWidget)
    tab.aktualisieren()
    tab.show()
    assert _namen(tab.karten["Fläche LK 1"]) == ["Albers", "Brandt"]
    assert tab._teilnehmer_id_der_aktuellen_zeile() == brandt and tab.bewertungsbogen_btn.isEnabled()


# --- Im Hauptfenster ----------------------------------------------------------------------------------


def _fenster(qtbot, conn, pfad, breite=1366, hoehe=768) -> HauptFenster:
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.resize(breite, hoehe)
    fenster.show()
    qtbot.waitExposed(fenster)
    return fenster


def test_hinweise_und_hauptknopf(qtbot, termin):
    """Hervorgehoben ist der Druck erst, wenn alle Ergebnisse da sind."""
    conn, pfad = termin
    _start(conn, "Albers", 1, (50, 30))
    offen = _start(conn, "Brandt", 2)
    fenster = _fenster(qtbot, conn, pfad)
    tab = fenster.auswertung_tab
    assert fenster.rahmen.oeffnen("rangliste")
    assert tab.hinweis_offen.text() == ("Noch ohne vollständiges Ergebnis: 1 Start. "
                                        "Wer fehlt, steht bei der jeweiligen Prüfung.")
    assert tab.drucken_btn.objectName() == ""
    qtbot.mouseClick(tab.eintragen_btn, Qt.LeftButton)
    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse"
    ergebnis = fenster.ergebnis_tab
    assert [not ergebnis.tabelle.isRowHidden(ergebnis.zeile_von(t["id"])) for t in _db_modul.list_teilnehmer(conn)] == [
        False, True]
    eintragen_ergebnis(conn, offen, "Flächensuche", 55, 35)
    assert fenster.rahmen.oeffnen("rangliste")
    assert not tab.hinweis_offen.isVisible() and tab.drucken_btn.objectName() == "primaerButton"


def test_ungespeichertes_wird_genannt_und_laesst_sich_speichern(qtbot, termin):
    conn, pfad = termin
    tid = _start(conn, "Albers", 1)
    fenster = _fenster(qtbot, conn, pfad)
    ergebnis, tab = fenster.ergebnis_tab, fenster.auswertung_tab
    assert fenster.rahmen.oeffnen("ergebnisse")
    ergebnis.punkte_eintragen(ergebnis.zeile_von(tid), "Flächensuche", 50, 35)
    tab.aktualisieren()  # der Wechsel dorthin fragt sonst zuerst nach dem Speichern
    assert ergebnis.anzahl_ungespeichert() == 1
    assert tab.hinweis_ungespeichert.text() == "1 Ergebnis ist noch nicht gespeichert und fehlt hier."
    tab.speichern_btn.click()
    assert not ergebnis.hat_ungespeicherte_aenderungen()
    assert tab.hinweis_ungespeichert.isHidden()
    assert _namen(tab.karten["Fläche LK 1"]) == ["Albers"]


def _termin_mit_60_starts(conn, datum: str) -> None:
    set_veranstaltung(conn, verein="Hundesportverein Musterstadt", ort="Musterstadt", datum=datum)
    gruende = ("fehlverhalten_hf", None)
    for i in range(60):
        art, disziplin = ("DK", None) if i % 5 == 0 else ("ED", _db_modul.ALLE_DISZIPLINEN[i % 3])
        tid = _teilnehmer_anlegen(
            conn, nachname="Musterfrau-Beispielmann" if i % 9 == 0 else f"Muster{i:02d}", vorname="Maximiliane",
            rufname_hund="Donnerblitz" if i % 7 == 0 else "Bello", startnummer=i + 1, art=art, stufe=i % 3 + 1,
            disziplin=disziplin)
        if i % 11 == 10:
            continue
        for d in ([disziplin] if disziplin else _db_modul.ALLE_DISZIPLINEN):
            eintragen_ergebnis(conn, tid, d, 30 + i % 4 * 10, 25 + i % 3 * 5)
        if i % 13 == 12:
            setze_ergebnis_status(conn, tid, True, False, dq_grund=gruende[i % 2])
        elif i % 17 == 16:
            setze_ergebnis_status(conn, tid, False, True, abbruch_grund="krankheit")


def _zellen_abgeschnitten(tab) -> list[str]:
    """Platz, Nummer und Punkte müssen immer ganz zu lesen sein, Name, Hund und Wertnote dürfen kürzen,
    dann steht der ganze Text im Hinweis (TabellenDelegate)."""
    maengel = []
    for pruefung in _sichtbar(tab):
        t = tab.karten[pruefung].tabelle
        if t.isHidden():
            continue
        if t.horizontalScrollBar().maximum() or t.verticalScrollBar().maximum():
            maengel.append(f"{pruefung}: rollt {t.horizontalScrollBar().maximum()}/{t.verticalScrollBar().maximum()}")
        for spalte in (PLATZ, NR, PUNKTE, SUCHE):
            if t.columnWidth(spalte) < t.sizeHintForColumn(spalte):
                maengel.append(f"{pruefung} {SPALTEN[spalte]}: {t.columnWidth(spalte)} < {t.sizeHintForColumn(spalte)}")
    return maengel


@pytest.mark.parametrize("datum", ["2026-11-14", "2027-03-13"])
def test_rangliste_passt_in_allen_groessen(qtbot, termin, darstellung_speicher, datum):
    conn, pfad = termin
    _termin_mit_60_starts(conn, datum)
    fenster = _fenster(qtbot, conn, pfad)
    fenster.rahmen.oeffnen("rangliste")
    tab = fenster.auswertung_tab
    maengel = []
    for stufe in ("normal", "gross", "sehr_gross"):
        darstellung_speicher["schrift"] = stufe
        darstellung_neu_anwenden(fenster)
        qtbot.wait(20)  # danach passt sich das Fenster einmal an den (kleinen) Testbildschirm an
        for groesse in ((1280, 720), (1366, 768), (1920, 1040)):
            fenster.resize(*groesse)
            qtbot.wait(80)  # die Kartenhöhen stehen unter Windows erst nach rund 40 ms fest
            if QApplication.platformName() == "windows" and (fenster.width(), fenster.height()) != groesse:
                continue  # Windows begrenzt ein Fenster auf den vorhandenen Bildschirm
            assert (fenster.width(), fenster.height()) == groesse
            breiten = {tuple(k.tabelle.columnWidth(s) for s in range(len(SPALTEN)))
                       for k in tab.karten.values() if not k.tabelle.isHidden()}
            assert len(breiten) == 1, "Spalten stehen nicht untereinander"
            seite = fenster.rahmen._seiten["rangliste"].bereich.verticalScrollBar().maximum()
            assert seite == 0, f"{stufe} {groesse}: Fußleiste nur mit Rollen zu sehen ({seite} px)"
            maengel += [f"{stufe} {groesse}: {m}" for m in _abgeschnitten(tab) + _zellen_abgeschnitten(tab)]
    assert maengel == []


@pytest.mark.parametrize("weg", ["Sieger", "Gegner"])
def test_stechen_mit_inzwischen_geloeschtem_start(qtbot, conn, monkeypatch, weg):
    """Während die Auswahl offen ist, verschwindet ein Start (zweites Programmfenster): Es wird nichts gespeichert,
    und die Meldung sagt es. Vorher verlor der Rest der Gruppe still seinen Stechen-Sieger."""
    ids = {name: _start(conn, name, nummer, (50, 30)) for nummer, name in enumerate(("Sieger", "Gegner", "Dritter"), 1)}
    _db_modul.setze_stechen_sieger(conn, ids["Dritter"], list(ids.values()))
    tab = _tab(qtbot, conn)

    def waehlen(_p, _t, _l, eintraege, _i, _e):
        _db_modul.delete_teilnehmer(conn, ids[weg])
        return next(e for e in eintraege if "Sieger" in e), True

    monkeypatch.setattr("desktop_rangliste.QInputDialog.getItem", waehlen)
    tab._stechen_sieger_festlegen()
    assert tab.status_label.text() == (
        "Stechen-Sieger nicht gespeichert: Ein Start wurde inzwischen gelöscht, die Liste ist aktualisiert.")
    sieger = conn.execute("SELECT teilnehmer_id FROM ergebnisse WHERE stechen_sieger = 1").fetchall()
    assert [z["teilnehmer_id"] for z in sieger] == [ids["Dritter"]]
    assert weg not in _namen(tab.karten["Fläche LK 1"])

    # Der nächste Versuch gelingt: Die alte Meldung bleibt nicht stehen.
    for eintrag, meldung in (("Dritter", "Stechen-Sieger gespeichert."), ("noch offen", "Das Stechen ist wieder offen.")):
        monkeypatch.setattr("desktop_rangliste.QInputDialog.getItem",
                            lambda _p, _t, _l, eintraege, _i, _e, e=eintrag: (next(x for x in eintraege if e in x), True))
        tab._stechen_sieger_festlegen()
        assert tab.status_label.text() == meldung


def test_bewertungsbogen_fuer_inzwischen_geloeschten_start(qtbot, conn):
    start = _start(conn, "Weg", 1, (50, 30))
    tab = _tab(qtbot, conn)
    _db_modul.delete_teilnehmer(conn, start)
    desktop_gemeinsam._bewertungsbogen_fuer_teilnehmer(tab, conn, tab._ablageort, tab.status_label, start)
    assert tab.status_label.text() == "Kein Bewertungsbogen: Der Teilnehmer wurde inzwischen gelöscht."


def test_zeilenhoehe_folgt_der_zeile_beim_sortieren(qtbot, conn):
    _start(conn, "Gut", 1, (58, 38))
    _start(conn, "Schlecht", 2, (30, 20))  # mit zweiter Zeile „unter 70 Punkten“
    tab = _tab(qtbot, conn)
    karte = tab.karten["Fläche LK 1"]
    for _ in range(3):
        t = karte.tabelle
        hoehen = {n: t.rowHeight(r) for r, n in enumerate(_namen(karte))}
        assert hoehen["Schlecht"] > hoehen["Gut"]
        assert t.verticalScrollBar().maximum() == 0
        tab._spalte_geklickt(PUNKTE)
    assert t.selectionModel().selection().isEmpty()
    t.selectionModel().select(t.model().index(0, 0), QItemSelectionModel.SelectCurrent | QItemSelectionModel.Rows)
    assert tab.bewertungsbogen_btn.isEnabled()
