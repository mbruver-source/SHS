"""GUI-Tests: Seitenleiste und Ansichtswechsel (desktop_seitenleiste.py, Einbauplan Teil 3, Dezember 2026).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QFont, QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDialogButtonBox,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QWidget,
)

import app
import db
import desktop_darstellung
import desktop_einstellungen
from app import HauptFenster
from db import set_veranstaltung
from desktop_gemeinsam import _ERGEBNIS_SPALTEN_JE_DISZIPLIN, _STATUS_SPALTE, UmbruchReihe
from desktop_hilfe import _hilfe_anker
from desktop_seitenleiste import ANDERER_TERMIN, ANSICHTEN, ANSICHTEN_UNTEN, AnsichtenRahmen
from gui_hilfen import *  # noqa: F401,F403

ALLE = [a.schluessel for a in (*ANSICHTEN, *ANSICHTEN_UNTEN)]


@pytest.fixture
def rahmen(qtbot):
    """Der Rahmen allein, mit leeren Ansichten - er kennt weder Termin noch Fachlogik."""
    r = AnsichtenRahmen()
    qtbot.addWidget(r)
    r.ansichten_setzen({s: QWidget() for s in ALLE})
    r.resize(1000, 720)
    r.show()
    qtbot.waitExposed(r)
    r.wechsel = []
    r.gewechselt.connect(lambda von, nach: r.wechsel.append((von, nach)))
    return r


@pytest.fixture
def fenster(qtbot, conn, termin):
    set_veranstaltung(conn, verein="Hundesportverein Musterstadt", ort="Musterstadt", datum="2027-03-13",
                      wertungsrichter_1="Richterin A")
    _teilnehmer_anlegen(conn, nachname="Adler", startnummer=1)
    f = HauptFenster(conn, termin[1])
    qtbot.addWidget(f)
    f.resize(1280, 720)
    f.show()
    qtbot.waitExposed(f)
    return f


def _halt(rahmen) -> list[str]:
    """Schlüssel der Menüzeilen, die die Tabulatortaste anspringt."""
    return [s for s in (*ALLE, ANDERER_TERMIN.schluessel)
            if rahmen.seitenleiste.knopf(s).focusPolicy() & Qt.TabFocus]


def _taste(qtbot, rahmen, taste, umschalter=Qt.NoModifier) -> str:
    """Drückt `taste` auf dem Tab-Halt des Menüs und liefert den neuen Halt."""
    qtbot.keyClick(rahmen.seitenleiste.knopf(_halt(rahmen)[0]), taste, umschalter)
    (halt,) = _halt(rahmen)
    return halt


# --- Aufbau ----------------------------------------------------------------------------------


def test_reihenfolge_und_eindeutige_schluessel():
    assert [a.schluessel for a in ANSICHTEN] == [
        "ueberblick", "checkliste", "termindaten", "meldungen", "teilnehmer", "bedarf", "zeitplan", "ergebnisse",
        "web", "rangliste", "ausdrucke", "abrechnung", "sicherung"]
    assert [a.kuerzel for a in ANSICHTEN] == [f"Ctrl+{i}" for i in range(1, 10)] + [""] * 4
    assert len(set(ALLE)) == 15


def test_menuezeilen_haben_namen_und_kuerzel_im_hinweis(rahmen):
    for ansicht in (*ANSICHTEN, *ANSICHTEN_UNTEN, ANDERER_TERMIN):
        knopf = rahmen.seitenleiste.knopf(ansicht.schluessel)
        assert knopf.accessibleName() == ansicht.titel
        assert not knopf.icon().isNull(), ansicht.schluessel
        if ansicht.kuerzel:
            strg = ansicht.kuerzel.replace("Ctrl", "Strg")
            assert knopf.toolTip() == f"{ansicht.titel} ({strg})" and strg in knopf.accessibleDescription()


def test_jede_ansicht_hat_einen_hilfe_abschnitt():
    ohne = [s for s in ALLE if s != "hilfe" and _hilfe_anker(s) is None]
    assert ohne == []


# --- Schnittstelle ---------------------------------------------------------------------------


def test_oeffnen_meldet_wechsel_und_markiert(rahmen):
    assert rahmen.oeffnen("zeitplan") and rahmen.wechsel == [("ueberblick", "zeitplan")]
    assert rahmen.aktueller_schluessel() == "zeitplan"
    assert rahmen.aktuelle_ansicht() is rahmen.ansicht("zeitplan") and rahmen.ansicht("zeitplan").isVisible()
    assert [s for s in ALLE if rahmen.seitenleiste.knopf(s).isChecked()] == ["zeitplan"]
    assert rahmen.oeffnen("zeitplan") and len(rahmen.wechsel) == 1  # schon offen: kein zweites Signal
    assert not rahmen.oeffnen("gibt_es_nicht")
    assert rahmen.schluessel_von(rahmen.ansicht("web")) == "web" and rahmen.schluessel_von(QWidget()) is None


def test_sperren_mit_begruendung(rahmen, qtbot):
    rahmen.sperren("sicherung", "Während der Demoprüfung gesperrt.")
    knopf = rahmen.seitenleiste.knopf("sicherung")
    assert not knopf.isEnabled() and knopf.toolTip() == "Während der Demoprüfung gesperrt."
    assert knopf.accessibleDescription() == "Während der Demoprüfung gesperrt."
    qtbot.mouseClick(knopf, Qt.LeftButton)
    assert not rahmen.oeffnen("sicherung") and rahmen.wechsel == [] and rahmen.ist_gesperrt("sicherung")
    rahmen.freigeben("sicherung")
    assert knopf.isEnabled() and knopf.toolTip() == "Datensicherung" and rahmen.oeffnen("sicherung")


def test_abbrechen_der_rueckfrage_behaelt_ansicht_und_markierung(rahmen, qtbot):
    rahmen.oeffnen("ergebnisse")
    rahmen.wechsel.clear()
    gefragt, antwort = [], [False]
    rahmen.rueckfrage_setzen(lambda von, nach: gefragt.append((von, nach)) or antwort[0])
    qtbot.mouseClick(rahmen.seitenleiste.knopf("teilnehmer"), Qt.LeftButton)
    assert gefragt == [("ergebnisse", "teilnehmer")] and rahmen.wechsel == []
    assert rahmen.aktueller_schluessel() == "ergebnisse"
    assert [s for s in ALLE if rahmen.seitenleiste.knopf(s).isChecked()] == ["ergebnisse"]
    assert rahmen.oeffnen("web", rueckfrage=False) and len(gefragt) == 1
    antwort[0] = True
    assert rahmen.oeffnen("teilnehmer") and len(gefragt) == 2


def test_waehrend_der_rueckfrage_kein_zweiter_wechsel(rahmen):
    verschachtelt = []

    def frage(_von, _nach):
        verschachtelt.append(rahmen.oeffnen("web"))
        return True

    rahmen.rueckfrage_setzen(frage)
    assert rahmen.oeffnen("zeitplan") and verschachtelt == [False]
    assert rahmen.wechsel == [("ueberblick", "zeitplan")]


def test_anderer_termin_ist_eine_aktion(rahmen, qtbot):
    gewuenscht = []
    rahmen.anderer_termin_gewuenscht.connect(lambda: gewuenscht.append(True))
    qtbot.mouseClick(rahmen.seitenleiste.knopf("anderer_termin"), Qt.LeftButton)
    assert gewuenscht == [True] and rahmen.aktueller_schluessel() == "ueberblick"
    assert not rahmen.seitenleiste.knopf("anderer_termin").isChecked()


# --- Tastatur --------------------------------------------------------------------------------


def test_pfeile_verschieben_nur_den_rahmen(rahmen, qtbot):
    assert _halt(rahmen) == ["ueberblick"]
    assert _taste(qtbot, rahmen, Qt.Key_Up) == "ueberblick"  # am Rand bleibt er stehen
    rahmen.sperren("checkliste", "gesperrt")
    assert _taste(qtbot, rahmen, Qt.Key_Down) == "termindaten"  # gesperrte Zeile übersprungen
    assert _taste(qtbot, rahmen, Qt.Key_End) == "hilfe"
    assert _taste(qtbot, rahmen, Qt.Key_Home) == "ueberblick"
    assert _taste(qtbot, rahmen, Qt.Key_Right) == "ueberblick"
    assert rahmen.wechsel == [] and rahmen.aktueller_schluessel() == "ueberblick"


@pytest.mark.parametrize("taste", [Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space])
def test_enter_und_leertaste_wechseln(rahmen, qtbot, taste):
    assert _taste(qtbot, rahmen, Qt.Key_Down) == "checkliste"
    assert _taste(qtbot, rahmen, taste) == "checkliste"
    assert rahmen.wechsel == [("ueberblick", "checkliste")]


def test_menue_ist_ein_tab_halt_und_mausklick_zeigt_keinen_rahmen(rahmen, qtbot):
    qtbot.mouseClick(rahmen.seitenleiste.knopf("rangliste"), Qt.LeftButton)
    assert _halt(rahmen) == ["rangliste"]
    assert not rahmen.seitenleiste.knopf("rangliste").hasFocus()


def test_rahmen_verlaesst_das_menue_beim_wechsel_per_kuerzel(rahmen):
    """Steht jemand mit den Pfeiltasten auf „Checkliste“ und öffnet dann per Kürzel den Zeitplan, bliebe der
    Rahmen sonst auf einer Zeile stehen, die nicht mehr der Tab-Halt ist."""
    knopf = rahmen.seitenleiste.knopf("checkliste")
    knopf.setFocus(Qt.TabFocusReason)
    assert rahmen.focusWidget() is knopf
    assert rahmen.oeffnen("zeitplan")
    assert rahmen.focusWidget() is rahmen
    # Öffnet er die Zeile, auf der der Rahmen steht (Enter), bleibt der Rahmen dort.
    ziel = rahmen.seitenleiste.knopf("rangliste")
    ziel.setFocus(Qt.TabFocusReason)
    assert rahmen.oeffnen("rangliste") and rahmen.focusWidget() is ziel


@pytest.mark.parametrize("schluessel, attribute", [
    ("teilnehmer", ["tabelle"]), ("bedarf", ["tabelle"]), ("abrechnung", ["tabelle"])])
def test_tab_verlaesst_anzeigetabellen(fenster, qtbot, schluessel, attribute):
    """Tab und Umschalt+Tab führen aus der Tabelle heraus, die Pfeiltasten bewegen die Markierung darin, und
    Strg+Tab wechselt auch von dort die Ansicht."""
    for attribut in attribute:
        for taste in (Qt.Key_Tab, Qt.Key_Backtab):
            fenster.rahmen.oeffnen(schluessel)
            tabelle = getattr(fenster.rahmen.ansicht(schluessel), attribut)
            tabelle.setFocus()
            assert fenster.focusWidget() is tabelle
            qtbot.keyClick(tabelle, taste, Qt.ShiftModifier if taste == Qt.Key_Backtab else Qt.NoModifier)
            assert fenster.focusWidget() is not tabelle, (attribut, taste)
        tabelle.setRowCount(max(tabelle.rowCount(), 2))
        tabelle.setCurrentCell(0, 0)
        qtbot.keyClick(tabelle, Qt.Key_Down)
        assert tabelle.currentRow() == 1
        qtbot.keyClick(tabelle, Qt.Key_Tab, Qt.ControlModifier)
        assert fenster.rahmen.aktueller_schluessel() != schluessel


def test_tab_speichert_kilometer_und_oeffnet_die_naechste_zelle(fenster, qtbot):
    """Beim Eintippen in der Abrechnung führt Tab weiter von Zelle zu Zelle und speichert die Eingabe."""
    fenster.rahmen.oeffnen("abrechnung")
    tabelle = fenster.rahmen.ansicht("abrechnung").tabelle
    fahrtkosten = tabelle.item(0, 4).text()
    tabelle.setFocus()
    tabelle.setCurrentCell(0, 1)
    tabelle.editItem(tabelle.item(0, 1))
    feld = tabelle.viewport().findChild(QLineEdit)
    feld.setText("120")
    qtbot.keyClick(feld, Qt.Key_Tab)
    qtbot.waitUntil(lambda: tabelle.item(0, 4).text() != fahrtkosten, timeout=2000)
    assert tabelle.item(0, 1).text() == "120"
    assert tabelle.currentColumn() == 2


def test_tab_springt_in_der_ergebnistabelle_weiter_durch_die_zellen(fenster, qtbot):
    fenster.rahmen.oeffnen("ergebnisse")
    tabelle = fenster.ergebnis_tab.tabelle
    tabelle.setFocus()
    tabelle.setCurrentCell(0, 6)  # Flächensuche, Suche
    qtbot.keyClick(tabelle, Qt.Key_Tab)
    assert fenster.focusWidget() is tabelle and tabelle.currentColumn() == 7


def test_strg_ziffern_oeffnen_die_ersten_neun_ansichten(fenster):
    for ansicht in reversed([a for a in ANSICHTEN if a.kuerzel]):
        (kuerzel,) = [q for q in fenster.findChildren(QShortcut) if q.key() == QKeySequence(ansicht.kuerzel)]
        kuerzel.activated.emit()
        assert fenster.rahmen.aktueller_schluessel() == ansicht.schluessel


def test_strg_tab_laeuft_durch_die_ansichten(fenster, qtbot):
    fenster.rahmen.sperren("checkliste", "gesperrt")
    gesehen = []
    for _ in range(14):
        qtbot.keyClick(fenster.rahmen.aktuelle_ansicht(), Qt.Key_Tab, Qt.ControlModifier)
        gesehen.append(fenster.rahmen.aktueller_schluessel())
    assert gesehen == [*(s for s in ALLE if s not in ("ueberblick", "checkliste")), "ueberblick"]
    qtbot.keyClick(fenster.rahmen.aktuelle_ansicht(), Qt.Key_Backtab, Qt.ControlModifier | Qt.ShiftModifier)
    assert fenster.rahmen.aktueller_schluessel() == "hilfe"


@pytest.mark.parametrize("schritt", [1, -1])
def test_strg_tab_ueberspringt_ansicht_deren_aufbau_scheitert(qtbot, monkeypatch, schritt):
    """Sonst käme man mit Strg+Tab an ihr nicht vorbei. Gemeldet wird einmal, gefragt nur nach der Ansicht, die
    sich zeigen lässt."""
    def kaputt():
        raise ValueError("nicht lesbar")

    gemeldet, gefragt = [], []
    monkeypatch.setattr("sys.excepthook", lambda _typ, wert, _tb: gemeldet.append(wert))
    rahmen = AnsichtenRahmen()
    qtbot.addWidget(rahmen)
    start, eins, zwei, drei = [a.schluessel for a in ANSICHTEN[:4]]
    if schritt < 0:
        eins, drei = drei, eins
    rahmen.ansichten_setzen({start: QWidget(), eins: kaputt, zwei: kaputt, drei: QWidget()})
    rahmen.rueckfrage_setzen(lambda von, nach: gefragt.append((von, nach)) or True)

    rahmen.weiter(schritt)

    assert rahmen.aktueller_schluessel() == drei and gefragt == [(start, drei)]
    (fehler,) = gemeldet
    assert str(fehler) == "nicht lesbar" and len(fehler.__notes__) == 1 and zwei in fehler.__notes__[0]

    # Lässt sich keine andere zeigen, bleibt die bisherige.
    rahmen.ansichten_setzen({start: kaputt})
    rahmen.weiter(schritt)
    assert rahmen.aktueller_schluessel() == drei and len(gemeldet) == 2 and len(gefragt) == 1


# --- Im Hauptfenster -------------------------------------------------------------------------


def test_strg_f_springt_in_der_hilfe_ins_suchfeld(qtbot, conn, termin):
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("hilfe")
    # Signal statt Tastendruck und focusWidget statt hasFocus: Das Fenster ist im Testlauf nicht aktiv.
    (kuerzel,) = [k for k in fenster.findChildren(QShortcut) if k.key() == QKeySequence("Ctrl+F")]
    kuerzel.activated.emit()
    assert fenster.focusWidget() is fenster.hilfe_ansicht.suchfeld


def test_umbruchreihe_bricht_um_statt_abzuschneiden(qtbot):
    knoepfe = [QPushButton(f"Knopf Nummer {i}") for i in range(4)]
    reihe = UmbruchReihe(*knoepfe)
    qtbot.addWidget(reihe)
    reihe.resize(reihe.sizeHint().width(), 200)
    reihe.show()
    assert len({knopf.y() for knopf in knoepfe}) == 1
    schmal = knoepfe[0].sizeHint().width() * 2 + 20
    reihe.resize(schmal, 200)
    assert len({knopf.y() for knopf in knoepfe}) == 2
    assert all(knopf.width() >= knopf.sizeHint().width() and knopf.geometry().right() < schmal for knopf in knoepfe)
    assert reihe.minimumHeight() == reihe.heightForWidth(schmal) == knoepfe[-1].geometry().bottom() + 1
    # Ausgeblendete Knöpfe brauchen keinen Platz.
    knoepfe[1].hide()
    knoepfe[2].hide()
    qtbot.waitUntil(lambda: knoepfe[3].y() == 0, timeout=WARTEZEIT_MS)
    # Ändert sich etwas, während die Ansicht verdeckt ist, liegt danach nichts übereinander (25.12.2026).
    reihe.hide()
    knoepfe[0].setText("Ein viel längerer Text")
    knoepfe[1].show()
    reihe.show()
    sichtbar = [k for k in knoepfe if k.isVisible()]
    assert len(sichtbar) == 3 and not any(a.geometry().intersects(b.geometry()) for a in sichtbar for b in sichtbar if a is not b)
    assert knoepfe[0].width() >= knoepfe[0].sizeHint().width()


def test_koepfe_der_ergebnistabelle_ohne_hoechstpunkte_nur_bei_wenig_platz(fenster, qtbot):
    tab = fenster.ergebnis_tab
    fenster.rahmen.oeffnen("ergebnisse")
    spalten = [c for paar in _ERGEBNIS_SPALTEN_JE_DISZIPLIN.values() for c in paar]
    for breite, erwartet in ((2000, ["Suche /60", "Anzeige /40"] * 3), (600, ["Suche", "Anzeige"] * 3)):
        tab.setFixedWidth(breite)
        qtbot.wait(1)
        tab._spaltenbreiten_anpassen()
        assert [tab.tabelle.horizontalHeaderItem(c).text() for c in spalten] == erwartet
        # Die Höchstpunktzahl steht immer im Hinweistext des Kopfs.
        assert ["60" in tab.tabelle.horizontalHeaderItem(c).toolTip() for c in spalten] == [True, False] * 3


def test_hilfe_behaelt_die_suche_beim_wiederkommen(qtbot, conn, termin):
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.rahmen.oeffnen("hilfe")
    fenster.hilfe_ansicht.suchfeld.setText("Startnummer")
    treffer = len(fenster.hilfe_ansicht.anzeige.extraSelections())
    fenster.rahmen.oeffnen("teilnehmer")
    fenster.rahmen.oeffnen("hilfe")
    markiert = fenster.hilfe_ansicht.anzeige.extraSelections()
    assert treffer and len(markiert) == treffer and all(m.cursor.hasSelection() for m in markiert)


def test_demo_sperrt_sicherung_und_web_mit_begruendung(qtbot, conn, termin):
    fenster = HauptFenster(conn, termin[1], demo=True)
    qtbot.addWidget(fenster)
    for schluessel in ("sicherung", "web"):
        assert fenster.rahmen.ist_gesperrt(schluessel) and not fenster.rahmen.oeffnen(schluessel)
        assert "Demoprüfung" in fenster.rahmen.seitenleiste.knopf(schluessel).toolTip()
    fenster._demo_sperren(True)
    assert fenster.rahmen.ist_gesperrt("anderer_termin")
    assert not fenster.rahmen.seitenleiste.demo_knopf.isHidden()
    fenster._demo_sperren(False)
    assert not fenster.rahmen.ist_gesperrt("anderer_termin")


def test_ansichten_laden_erst_beim_oeffnen(fenster, conn, monkeypatch):
    """Geänderte Daten bauen nur die Ansicht neu auf, die gerade geöffnet wird."""
    geladen = []
    for schluessel in ("teilnehmer", "rangliste", "zeitplan"):
        ansicht = fenster.rahmen.ansicht(schluessel)
        echt = ansicht.aktualisieren
        monkeypatch.setattr(ansicht, "aktualisieren", lambda s=schluessel, f=echt: (geladen.append(s), f()))
    _teilnehmer_anlegen(conn, nachname="Berg", startnummer=2)
    fenster.rahmen.oeffnen("rangliste")
    assert set(geladen) == {"rangliste"}
    fenster.rahmen.oeffnen("teilnehmer")
    assert set(geladen) == {"rangliste", "teilnehmer"}


@pytest.mark.parametrize("maximiert_schliessen", [False, True])
def test_fenster_startet_immer_maximiert(qtbot, conn, termin, maximiert_schliessen):
    """Marco 23.12.2026: auch wenn es zuletzt verkleinert war. Die gemerkte Größe gilt beim Verkleinern, auch
    wenn das Fenster vor dem Schließen wieder maximiert wurde."""
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    # Passt auf jeden Testbildschirm (offscreen 800x800) - Qt kürzt die gemerkte Größe sonst beim Wiederherstellen.
    fenster.resize(760, 640)
    fenster.show()
    groesse = fenster.size()
    if maximiert_schliessen:
        fenster.showMaximized()
        qtbot.waitUntil(lambda: fenster.size() != groesse)
    app._fenstergeometrie_merken(fenster)
    fenster.hide()
    zweites = HauptFenster(conn, termin[1])
    qtbot.addWidget(zweites)
    app._fenster_maximiert_zeigen(zweites)
    assert zweites.isMaximized()
    zweites.showNormal()
    qtbot.waitUntil(lambda: zweites.size() == groesse)
    assert not zweites.isMaximized()


# --- Nichts abgeschnitten --------------------------------------------------------------------


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_nichts_abgeschnitten_bei_1280_x_720(qtbot, conn, termin, darstellung_speicher, stufe):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    set_veranstaltung(conn, verein="Hundesportverein Musterstadt 1920 e.V.", ort="Musterstadt", datum="2027-03-13",
                      wertungsrichter_1="Richterin A", wertungsrichter_2="Richter B")
    for nummer in range(1, 7):
        _teilnehmer_anlegen(conn, nachname=f"Musterperson{nummer}", startnummer=nummer, art="DK", stufe="1",
                            disziplin=None)
    richter = [db.add_zeitplan_richter(conn, "Richterin A"), db.add_zeitplan_richter(conn, "Richter B")]
    db.automatische_zeitplan_verteilung(conn, richter, standard_dauer_minuten=10)
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(1280, 720)
    fenster.show()
    qtbot.waitExposed(fenster)
    assert fenster.size().toTuple() == (1280, 720)  # der Inhalt darf das Fenster nicht aufweiten
    maengel = [f"[Seitenleiste] {m}" for m in _abgeschnitten(fenster.rahmen.seitenleiste)]
    for schluessel in fenster.rahmen.schluessel():
        assert fenster.rahmen.oeffnen(schluessel)
        qtbot.wait(60)  # aufgeschobene Maße (QTimer) abwarten
        assert fenster.size().toTuple() == (1280, 720), schluessel
        maengel += [f"[{schluessel}] {m}" for m in _abgeschnitten(fenster.rahmen.ansicht(schluessel).parentWidget())]
        assert fenster.rahmen.ansicht(schluessel).window().findChild(QScrollArea, "ansichtBereich") is not None
    assert maengel == [], "\n" + "\n".join(maengel)


# --- Wenig Platz -----------------------------------------------------------------------------


def _leistenbereich(rahmen) -> QScrollArea:
    return rahmen.findChild(QScrollArea, "leistenBereich")


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_leiste_rollt_statt_schrift_abzuschneiden(qtbot, conn, termin, darstellung_speicher, stufe):
    """1366x768 bei 125 % sind 1093x614, abzüglich Taskleiste und Titelzeile rund 540 px Höhe. Die Zeilen
    bleiben so hoch wie die Schrift samt Rahmen, das Fenster wird nicht höher, und jede Zeile ist erreichbar."""
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    set_veranstaltung(conn, verein="Hundesportverein Musterstadt 1920 e.V.", ort="Musterstadt", datum="2027-03-13")
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(1093, 540)
    fenster.show()
    qtbot.waitExposed(fenster)
    assert fenster.size().toTuple() == (1093, 540)
    leiste, bereich = fenster.rahmen.seitenleiste, _leistenbereich(fenster.rahmen)
    assert bereich.verticalScrollBar().maximum() > 0 and bereich.horizontalScrollBar().maximum() == 0
    assert bereich.viewport().width() == leiste.width()  # der Rollbalken verdeckt keinen Text
    for schluessel in (*ALLE, "anderer_termin"):
        knopf = leiste.knopf(schluessel)
        assert knopf.height() >= QFontMetrics(knopf.font()).height() + 4, schluessel  # 2 px Rahmen je Seite
    for schluessel in ("hilfe", "ueberblick"):
        assert fenster.rahmen.oeffnen(schluessel)
        knopf = leiste.knopf(schluessel)
        assert bereich.viewport().rect().contains(QRect(knopf.mapTo(bereich.viewport(), QPoint(0, 0)), knopf.size()))
    # Mit genug Höhe rollt nichts, und der Platz für den Rollbalken fällt weg.
    fenster.resize(1366, 768)
    qtbot.waitUntil(lambda: bereich.verticalScrollBar().maximum() == 0, timeout=WARTEZEIT_MS)
    assert bereich.width() == leiste.width()


@pytest.mark.parametrize("verein", ["Hundesportverein Musterstadt 1920 e.V.",
                                    "Verein für Hundesport und Spürhunde Musterstadt"])
def test_leiste_rollt_bei_1280_x_720_nie(qtbot, conn, termin, darstellung_speicher, verein):
    """Nach dem Öffnen, nach jedem Schriftwechsel und nach dem Verkleinern: Waren die Zeilen einmal höher, blieb
    die Leiste so hoch, und „Hilfe“ lag außerhalb."""
    set_veranstaltung(conn, verein=verein, ort="Musterstadt", datum="2027-03-13")

    def anwenden(stufe):
        darstellung_speicher["schrift"] = stufe
        desktop_darstellung._darstellung_anwenden(QApplication.instance())

    anwenden("sehr_gross")
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(1280, 720)
    fenster.show()
    qtbot.waitExposed(fenster)
    bereich, hilfe = _leistenbereich(fenster.rahmen), fenster.rahmen.seitenleiste.knopf("hilfe")

    def pruefen(wann):
        qtbot.wait(30)
        assert bereich.verticalScrollBar().maximum() == 0, wann
        assert hilfe.mapTo(bereich, hilfe.rect().bottomLeft()).y() < bereich.height(), wann

    pruefen("nach dem Öffnen")
    for stufe in ("normal", "gross", "sehr_gross"):
        anwenden(stufe)
        pruefen(stufe)
    fenster.resize(1600, 1000)
    pruefen("groß")
    zeile = hilfe.height()
    fenster.resize(1280, 720)
    pruefen("wieder klein")
    assert 24 <= hilfe.height() < zeile
    if len(verein) < 45:  # 720 px abzüglich Taskleiste
        fenster.resize(1280, 672)
        pruefen("sehr klein")


def test_langer_vereinsname_schiebt_hilfe_nicht_aus_dem_bild(qtbot, conn, termin, darstellung_speicher):
    """1366x768, „Sehr groß“: Ein fünfzeiliger Name nahm dem Menü den Platz. Zwei Zeilen, der Rest im Hinweis."""
    darstellung_speicher["schrift"] = "sehr_gross"
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    name = "Verein für Hundesport, Spürhunde und Rettungshunde <Musterstadt> und Umgebung von 1920 e.V. Ortsgruppe Nord"
    set_veranstaltung(conn, verein=name, ort="Musterstadt", datum="2027-03-13")
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(1366, 688)  # 768 abzüglich Taskleiste und Titelzeile
    fenster.show()
    qtbot.wait(30)
    leiste, bereich = fenster.rahmen.seitenleiste, _leistenbereich(fenster.rahmen)
    hilfe, label = leiste.knopf("hilfe"), leiste.verein_label
    assert bereich.verticalScrollBar().maximum() == 0
    assert hilfe.mapTo(bereich, hilfe.rect().bottomLeft()).y() < bereich.height()
    assert label.height() <= 2 * label.fontMetrics().height() + 2
    assert label.text() == name  # liest der Bildschirmleser
    assert "&lt;Musterstadt&gt; und Umgebung von 1920 e.V. Ortsgruppe Nord" in label.toolTip()
    bild = label.grab().toImage()
    farben = {bild.pixelColor(x, y).name() for x in range(bild.width()) for y in range(bild.height())}
    assert label.palette().windowText().color().name() in farben
    assert label.palette().windowText().color().lightness() > 150  # heller Text auf der dunklen Leiste

    leiste.termin_setzen("HSV Musterstadt", ["13.03.2027"])
    assert label.toolTip() == ""


@pytest.mark.parametrize("frei, erwartet", [
    (QRect(0, 0, 1920, 1040), (640, 440)),
    (QRect(0, 0, 1093, 566), (546, 251)),  # 1366x768 mit 125 %
    (QRect(0, 0, 911, 464), (455, 200)),  # mit 150 %
])
def test_mindestgroesse_passt_auf_den_halben_bildschirm(fenster, monkeypatch, qtbot, frei, erwartet):
    """Das Fenster ließ sich auf 320x62 verkleinern."""
    from PySide6.QtCore import QObject, Signal

    class _Bildschirm(QObject):
        availableGeometryChanged = Signal(QRect)
        platz = QRect(0, 0, 3000, 2000)

        def availableGeometry(self):
            return self.platz

    fenster.showNormal()
    bildschirm = _Bildschirm()
    monkeypatch.setattr(fenster, "screen", lambda: bildschirm)
    fenster.windowHandle().screenChanged.emit(QApplication.primaryScreen())  # anderer Bildschirm
    assert fenster.minimumSize().toTuple() == (640, 440)
    bildschirm.platz = frei
    bildschirm.availableGeometryChanged.emit(frei)  # Auflösung oder Skalierung geändert
    assert fenster.minimumSize().toTuple() == erwartet
    fenster.resize(100, 60)
    assert fenster.size().toTuple() == erwartet


def test_fenster_startet_nicht_groesser_als_der_bildschirm(fenster, monkeypatch):
    """Die Größe nach „Verkleinern“ ragte auf 1366x768 bei 125 % unten aus dem Bildschirm."""
    class _Bildschirm:
        def availableGeometry(self):
            return QRect(0, 0, 1093, 574)

    monkeypatch.setattr(fenster, "screen", _Bildschirm)
    monkeypatch.setattr(fenster, "showMaximized", lambda: None)
    fenster.resize(1100, 680)
    app._fenster_maximiert_zeigen(fenster)
    assert fenster.width() <= 1093 and fenster.height() <= 574 - 32  # 32 px Titelzeile


# --- Ergebnistabelle neben der Seitenleiste ----------------------------------------------------


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
@pytest.mark.parametrize("breite", [1280, 1366, 1440, 1536])
def test_status_der_ergebnistabelle_vollstaendig_lesbar(qtbot, conn, termin, darstellung_speicher, monkeypatch,
                                                        breite, stufe):
    """Neben der Seitenleiste schrumpfte „Status“ bis auf 40 px. Seit dem Umbau der Ansicht passt jeder kurze
    Status ganz hinein, ohne Querrollen und mit mindestens 11 pt; die ungespeicherte Zeile bleibt gelb."""
    rueckfragen_beantworten(monkeypatch, QMessageBox.No)  # beim Schließen am Testende
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    for nummer in range(1, 5):
        _teilnehmer_anlegen(conn, nachname=f"Musterperson{nummer}", startnummer=nummer, art="DK", disziplin=None)
    fenster = HauptFenster(conn, termin[1])
    qtbot.addWidget(fenster)
    fenster.resize(breite, 800)
    fenster.show()
    qtbot.waitExposed(fenster)
    fenster.rahmen.oeffnen("ergebnisse")
    tab = fenster.ergebnis_tab
    for disziplin in ("Trümmerfeld", "Flächensuche", "Behältnisstrecke"):
        tab.punkte_eintragen(1, disziplin, "50", "30")
    tab.status_setzen(2, dq="sozialvertraeglichkeit")
    tab.alle_speichern(meldungen=False)
    tab.punkte_eintragen(3, "Trümmerfeld", "50", "30")
    qtbot.wait(20)
    t = tab.tabelle
    texte = [t.item(z, _STATUS_SPALTE).text() for z in range(4)]
    assert texte == ["offen", "gespeichert", "disqualifiziert", "nicht gespeichert"]
    for zeile, text in enumerate(texte):
        noetig = t.sizeHintForIndex(t.model().index(zeile, _STATUS_SPALTE)).width()
        assert t.columnWidth(_STATUS_SPALTE) >= noetig, (text, t.columnWidth(_STATUS_SPALTE), noetig)
    assert t.item(3, _STATUS_SPALTE).background().color() == desktop_darstellung._farbe("ungespeichert_bg")
    assert t.horizontalScrollBar().maximum() == 0
    links = t.columnViewportPosition(_STATUS_SPALTE)
    assert 0 <= links and links + t.columnWidth(_STATUS_SPALTE) <= t.viewport().width() + 1
    assert t.font().pointSizeF() >= 11


def test_letzte_spalte_der_teilnehmer_nie_schmaler_als_ihr_kopf(fenster, qtbot):
    """„Anmerkungen“ füllt den Restplatz; fehlt er, rollt die Tabelle quer, statt die Kopfzeile abzuschneiden."""
    fenster.rahmen.oeffnen("teilnehmer")
    tabelle = fenster.teilnehmer_tab.tabelle
    kopf = tabelle.horizontalHeader()
    letzte = kopf.count() - 1
    for breite, rollt in ((1600, False), (800, True), (1600, False)):
        fenster.resize(breite, 720)
        qtbot.waitUntil(lambda: (tabelle.horizontalScrollBar().maximum() > 0) is rollt, timeout=2000)
        assert kopf.sectionSize(letzte) >= kopf.sectionSizeHint(letzte)
        if not rollt:
            assert kopf.length() == tabelle.viewport().width()  # keine Lücke rechts


# --- Startfenster ------------------------------------------------------------------------------


@pytest.mark.parametrize("stufe", ["normal", "gross", "sehr_gross"])
def test_schliessen_im_einstellungsfenster_vollstaendig_lesbar(qtbot, darstellung_speicher, stufe):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = desktop_einstellungen.EinstellungenDialog()
    qtbot.addWidget(dialog)
    knopf = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.Close)
    knopf.setText("Schließen")  # im Test ist die deutsche Qt-Übersetzung nicht geladen
    dialog.show()
    qtbot.waitExposed(dialog)
    schrift = QFont(knopf.font())
    if knopf.isDefault():  # das Stylesheet zeichnet den Standardknopf fett
        schrift.setWeight(QFont.DemiBold)
    # Rand 1 px und Innenabstand 14 px je Seite (Stylesheet)
    assert knopf.width() >= QFontMetrics(schrift).horizontalAdvance(knopf.text()) + 30
    assert dialog.rect().contains(QRect(knopf.mapTo(dialog, QPoint(0, 0)), knopf.size()))


def test_startfenster_abstand_zwischen_tabelle_und_knoepfen(qtbot, monkeypatch, tmp_path):
    start = _startdialog_mit_terminen(qtbot, tmp_path, monkeypatch)
    start.show()
    qtbot.waitExposed(start)
    start.tabelle.selectRow(0)

    def lage(widget):
        return QRect(widget.mapTo(start, QPoint(0, 0)), widget.size())

    QApplication.processEvents()
    assert lage(start.oeffnen_btn).top() - lage(start.tabelle).bottom() > 6
    assert lage(start.loeschen_btn).left() - lage(start.oeffnen_btn).right() > 6
