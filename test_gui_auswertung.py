"""GUI-Tests: Auswertung, Export, PDF-Ausdrucke und Bewertungsbögen.

Fixtures und Hilfen stehen in gui_hilfen.py (Aufteilung von test_app_gui.py, 11.11.2026)."""

from __future__ import annotations

import os
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLabel, QMessageBox, QScrollArea
import db as _db_modul
from app import HauptFenster
from desktop_ergebnis import ErgebnisTab
from desktop_teilnehmer import TeilnehmerTab
from db import (
    behaeltnis_lk3_texte,
    eintragen_ergebnis,
    set_veranstaltung,
    setze_ergebnis_status,
)
from desktop_dialoge import (
    BewertungsbogenAuswahlDialog,
)
import desktop_rangliste
from desktop_auswertung import ExportTab
from desktop_bausteine import UNTERZEILE_ROLLE, Karte, KartenZeile, MehrKnopf
from desktop_bedarf import TeilnehmerUebersichtTab
from desktop_rangliste import HUND, NAME, PLATZ, PUNKTE, WERTNOTE, AuswertungTab
from desktop_checkliste import ChecklisteAnsicht
from desktop_zeitplan import ZeitplanTab
from gui_hilfen import *  # noqa: F401,F403


# --- Zugriff auf die Karten der Rangliste (je Prüfung eine, Dezember 2026) ----------------------------


def _sichtbare_karten(tab):
    return [karte for karte in tab.karten.values() if not karte.isHidden()]


def _tabelle(tab):
    """Tabelle der ersten gezeigten Karte."""
    return _sichtbare_karten(tab)[0].tabelle


def _zelle(tabelle, zeile, spalte):
    """Text einer Zelle samt zweiter Zeile, wie er vor der Aufteilung in einer Zeile stand."""
    item = tabelle.item(zeile, spalte)
    unten = item.data(UNTERZEILE_ROLLE)
    return item.text() + ("" if not unten else f" {unten}" if spalte == WERTNOTE else f" ({unten})")


def _spalte(tab, spalte):
    """{Name: Zellentext} über alle gezeigten Karten."""
    tabellen = [karte.tabelle for karte in _sichtbare_karten(tab)]
    return {t.item(r, NAME).text(): _zelle(t, r, spalte) for t in tabellen for r in range(t.rowCount())}


def _saetze(tab):
    """Alle Sätze der gezeigten Karten, einer je Zeile."""
    return "\n".join(satz for karte in _sichtbare_karten(tab)
                     for satz in (karte.fehlt_label.text(), karte.saetze_label.text()) if satz)


# --- Zeilennummern-Spalte ausgeblendet (in allen drei Tabellen-Tabs einheitlich) ----
# Nutzerhinweis (20.09.): bei der Auswertung waren die Zeilennummern links noch sichtbar,
# obwohl sie bei Teilnehmer und Ergebniserfassung bereits ausgeblendet sind - jetzt überall
# konsistent versteckt (verticalHeader().setVisible(False)).


def test_auswertung_tabelle_zeigt_keine_zeilennummern(qtbot, conn):
    _teilnehmer_anlegen(conn)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    assert not _tabelle(tab).verticalHeader().isVisible()


def test_auswertung_zeigt_hund_zwischen_name_und_gesamtpunkte(qtbot, conn):
    """Nutzerwunsch: eigene Spalte "Hund" zwischen "Name" und "Gesamtpunkte", befüllt mit
    rufname_hund - Teilnehmerergebnis (shs_core) kennt dieses Feld selbst nicht, AuswertungTab
    schlägt es analog zur Startnummer separat über die Teilnehmer-Stammdaten nach."""
    tid = _teilnehmer_anlegen(conn, nachname="Holst", rufname_hund="Freda", disziplin="Flächensuche")
    eintragen_ergebnis(conn, tid, "Flächensuche", suche=58, anzeige=38)

    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)

    tabelle = _tabelle(tab)
    assert NAME < HUND < PUNKTE
    assert tabelle.horizontalHeaderItem(HUND).text() == "Hund"
    assert tabelle.item(0, NAME).text() == "Holst, Max"
    assert tabelle.item(0, HUND).text() == "Freda"
    assert tabelle.item(0, PUNKTE).text() == "96"


@pytest.mark.parametrize("filter_wert, erwartete_lk, erwarteter_name, beschriftung", [
    ("Alle Prüfungen", None, "Ergebnisliste.pdf", "Alle drucken (PDF)…"),
    ("Fläche LK 1", "Fläche LK 1", "Ergebnisliste_Fläche_LK_1.pdf", "Fläche LK 1 drucken (PDF)…"),
])
def test_auswertung_druck_button_uebernimmt_lk_filter(
    qtbot, conn, monkeypatch, tmp_path, filter_wert, erwartete_lk, erwarteter_name, beschriftung
):
    """Nutzerwunsch 23.09.: Druck-Button im Auswertungs-Tab gibt die Rangliste als PDF aus,
    mit dem gesetzten Art/LK-Filter (Start-Nr.-Filter bewusst nicht)."""
    tid = _teilnehmer_anlegen(conn, disziplin="Flächensuche", startnummer=7)
    eintragen_ergebnis(conn, tid, "Flächensuche", suche=58, anzeige=38)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.filter_combo.setCurrentText(filter_wert)
    tab.filter_name.setText("99")  # darf den Druck nicht beeinflussen
    assert tab.drucken_btn.text() == beschriftung
    assert "Die Suche ändert daran nichts" in tab.drucken_btn.toolTip()

    vorschlaege = []
    ziel_pfad = tmp_path / "rangliste.pdf"

    def dialog(_parent, _titel, vorschlag, _filter):
        vorschlaege.append(os.path.basename(vorschlag))
        return str(ziel_pfad), "PDF-Datei (*.pdf)"

    aufrufe = []
    monkeypatch.setattr("app.QFileDialog.getSaveFileName", dialog)
    monkeypatch.setattr(
        "app.pdf_export.erstelle_ergebnisliste_pdf",
        lambda c, pfad, leistungsklasse=None: aufrufe.append((pfad, leistungsklasse)),
    )

    qtbot.mouseClick(tab.drucken_btn, Qt.MouseButton.LeftButton)

    assert vorschlaege == [erwarteter_name]
    assert aufrufe == [(str(ziel_pfad), erwartete_lk)]
    assert str(ziel_pfad) in tab.status_label.text()


# --- Übersicht Teilnehmer und LK -----------------------------------------------------


def test_uebersicht_zeigt_teilnehmerzahlen_und_leistungsrichter_bedarf(qtbot, conn):
    # 13 ED-Teilnehmer LK1/Trümmerfeld + 2 DK-Teilnehmer LK1 + 2 DK-Teilnehmer LK2
    # -> 17 Teilnehmer gesamt, Abteilungen = 13*1 + 4*3 = 25, Richter = ceil(25/36) = 1.
    startnummer = 1
    for _ in range(13):
        _teilnehmer_anlegen(
            conn, art="ED", stufe=1, disziplin="Trümmerfeld", startnummer=startnummer
        )
        startnummer += 1
    for _ in range(2):
        _teilnehmer_anlegen(conn, art="DK", stufe=1, disziplin=None, startnummer=startnummer)
        startnummer += 1
    for _ in range(2):
        _teilnehmer_anlegen(conn, art="DK", stufe=2, disziplin=None, startnummer=startnummer)
        startnummer += 1

    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)

    # UX-Test 2026-12, B6: Untergrenze mit Rechengrundlage, Hinweis ausdrücklich kein Verbot.
    assert [kachel.accessibleName() for kachel in (tab.richter_kachel, tab.starts_kachel, tab.suchen_kachel)] == [
        "1 Richter mindestens nötig", "17 Starts", "25 einzelne Suchen (höchstens 36 je Richter)"]
    # R18: ED LK 1 hat 13 (genug), DK LK 1 und DK LK 2 je 2 Teilnehmer (zu wenig).
    assert not tab.mindestzahl_hinweis.isHidden()
    assert tab.mindestzahl_hinweis.text() == (
        "Hinweis (kein Verbot): Prüfungen mit weniger als 8 Starts: DK LK 1 (2), DK LK 2 (2).")

    # ED LK 1 (Zeile 0): 13 Teilnehmer, alle Trümmerfeld, 13 Abteilungen.
    assert tab.tabelle.item(0, 0).text() == "ED LK 1"
    assert tab.tabelle.item(0, 1).text() == "13"
    assert tab.tabelle.item(0, 2).text() == "13"
    assert tab.tabelle.item(0, 5).text() == "13"

    # DK LK 1 (Zeile 3): 2 Teilnehmer, 6 Abteilungen, keine Disziplin-Aufschlüsselung.
    assert tab.tabelle.item(3, 0).text() == "DK LK 1"
    assert tab.tabelle.item(3, 1).text() == "2"
    assert tab.tabelle.item(3, 2).text() == "–"
    assert tab.tabelle.item(3, 5).text() == "6"

    # DK LK 2 (Zeile 4): 2 Teilnehmer, 6 Abteilungen.
    assert tab.tabelle.item(4, 1).text() == "2"
    assert tab.tabelle.item(4, 5).text() == "6"

    # Behältnisse: nur DK laufen hier die Behältnisstrecke (ED ist Trümmerfeld).
    # LK1: 5 leer + 2 = 7, LK2: 7 leer + 2 = 9, LK3 unbelegt = 0.
    assert _behaeltnis_namen(tab) == ["LK 1: 7 Behältnisse", "LK 2: 9 Behältnisse", "LK 3: 0 Behältnisse"]
    assert tab.behaeltnisse.lk3_bereich.isHidden()
    assert "Alle Klassen zusammen: 16 Behältnisse" in tab.behaeltnisse.gesamt_label.text()


def _behaeltnis_namen(tab):
    return [zahl.accessibleName() for zahl in tab.behaeltnisse.zahlen.values()]


def test_uebersicht_behaeltnisse_beim_wechsel_der_po(qtbot, conn):
    """PO6: Wechselt das Prüfungsdatum über den Stichtag, stimmen Zahlen und Texte nach einem einzigen
    aktualisieren(); alte Fälle bleiben nicht stehen."""
    set_veranstaltung(conn, verein="Testverein", datum="2026-12-31")
    for startnummer in (1, 2):
        _teilnehmer_anlegen(conn, art="DK", stufe=3, disziplin=None, startnummer=startnummer)
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    behaeltnisse = tab.behaeltnisse
    for datum, spanne, gesamt, verleitungen in (
        ("2026-12-31", "11 bis 13", "11, 12 oder 13", ["0", "1", "2"]),
        ("2027-01-01", "11 bis 17", "11, 14 oder 17", ["0", "3", "6"]),
        ("2026-12-31", "11 bis 13", "11, 12 oder 13", ["0", "1", "2"]),
    ):
        set_veranstaltung(conn, verein="Testverein", datum=datum)
        tab.aktualisieren()
        neu = datum.startswith("2027")
        assert _behaeltnis_namen(tab)[2] == f"LK 3: {spanne} Behältnisse"
        assert f"Alle Klassen zusammen: {gesamt} Behältnisse" in behaeltnisse.gesamt_label.text()
        assert not behaeltnisse.lk3_bereich.isHidden()
        assert ("materialähnliche" in behaeltnisse.lk3_titel.text()) is neu
        assert ("Material-/baugleicher Gegenstand" in behaeltnisse.lk3_titel.text()) is not neu
        assert behaeltnisse.lk3_hinweis.text() == behaeltnis_lk3_texte(neu)["hinweis"]
        zeilen = behaeltnisse.rechnung_texte()
        assert [zeile[0].split(",")[0] for zeile in zeilen] == ["LK 1", "LK 2", "LK 3", "LK 3", "LK 3"]
        assert [zeile[4] for zeile in zeilen[2:]] == verleitungen


@pytest.mark.parametrize("datum", [None, "kein Datum"])
def test_uebersicht_behaeltnisse_ohne_lesbares_datum_alte_po(qtbot, conn, datum):
    """PO6: ohne Veranstaltung oder mit unlesbarem Datum gelten Zahlen und Texte der alten PO."""
    if datum is not None:
        set_veranstaltung(conn, verein="Testverein", datum="2027-01-01")
        conn.execute("UPDATE veranstaltung SET datum = ?", (datum,))
        conn.commit()
    _teilnehmer_anlegen(conn, art="DK", stufe=3, disziplin=None, startnummer=1)
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    assert _behaeltnis_namen(tab)[2] == "LK 3: 10 bis 11 Behältnisse"
    assert "materialähnliche" not in tab.behaeltnisse.lk3_titel.text()


def test_behaeltnisse_aufschluesselung_laesst_sich_aufklappen(qtbot, conn):
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    behaeltnisse = tab.behaeltnisse
    assert behaeltnisse.rechnung_bereich.isHidden()
    behaeltnisse.rechnung_btn.click()
    assert not behaeltnisse.rechnung_bereich.isHidden()
    behaeltnisse.rechnung_btn.click()
    assert behaeltnisse.rechnung_bereich.isHidden()


def test_behaeltnisse_zuklappen_ordnet_die_karten_sofort(qtbot, conn):
    """Ohne Zwischenbild, in dem die Karten noch so hoch sind wie aufgeklappt."""
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, art="DK", stufe=nr, disziplin=None, startnummer=nr)
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1100, 640)
    tab.show()
    qtbot.wait(100)
    karten = tab.findChildren(Karte)
    vorher = [k.geometry() for k in karten]
    tab.behaeltnisse.rechnung_btn.setChecked(True)
    qtbot.wait(100)
    assert [k.geometry() for k in karten] != vorher
    tab.behaeltnisse.rechnung_btn.setChecked(False)
    assert [k.geometry() for k in karten] == vorher


def test_behaeltnisse_grosse_zahl_waechst_mit_der_fensterschrift(qtbot, conn):
    """Eine Schriftgröße aus einem Stylesheet darf die großen Zahlen nicht verkleinern."""
    _teilnehmer_anlegen(conn, art="DK", stufe=3, disziplin=None, startnummer=1)
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    hoehen = []
    normaler_text = QLabel("Text", tab)
    for pt in (9, 14):
        tab.setStyleSheet(f"QLabel {{ font-size: {pt}pt; }}")
        tab.show()
        hoehen.append((tab.behaeltnisse.zahlen[3].sizeHint().height(), normaler_text.sizeHint().height()))
    assert all(zahl > 1.5 * text for zahl, text in hoehen)
    assert tab.behaeltnisse.gesamt_label.text().startswith("<small>")  # bewusst klein (Marco 23.12.2026)
    assert hoehen[1][0] > hoehen[0][0]


def test_richter_und_behaeltnisse_rollt_nur_innen_und_kacheln_bleiben_flach(qtbot, conn):
    """Die Ansicht verlangt nicht mehr Höhe als das Fenster hat (sonst zwei Rollbalken nebeneinander), und in
    einem hohen Fenster wächst der freie Platz unten, nicht die Kacheln."""
    for nr in range(1, 4):
        _teilnehmer_anlegen(conn, art="DK", stufe=nr, disziplin=None, startnummer=nr)
    tab = TeilnehmerUebersichtTab(conn)
    qtbot.addWidget(tab)
    assert tab.layout().totalHeightForWidth(900) < 500
    tab.resize(1100, 1400)
    tab.show()
    qtbot.waitUntil(lambda: tab.richter_kachel.width() > 200)
    assert tab.richter_kachel.height() <= tab.richter_kachel.heightForWidth(tab.richter_kachel.width()) + 2


def test_stechen_gleiche_person_mit_zwei_hunden_und_vorgabe_offen(qtbot, conn, monkeypatch):
    """Desktop-Prüfung 14.10.2026, Teil 4 Nr. 2: Einträge unterscheidbar, gespeichert wird der
    gewählte Hund, und ohne Sieger ist „Stechen noch offen“ vorgewählt."""
    ali = _teilnehmer_anlegen(conn, rufname_hund="Ali", disziplin="Trümmerfeld", startnummer=1)
    bello = _teilnehmer_anlegen(conn, rufname_hund="Bello", disziplin="Trümmerfeld", startnummer=2)
    eintragen_ergebnis(conn, ali, "Trümmerfeld", 58, 37)
    eintragen_ergebnis(conn, bello, "Trümmerfeld", 55, 40)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()
    angezeigt = {}

    def waehlen(_p, _t, _l, eintraege, index, _e):
        angezeigt.update(eintraege=eintraege, index=index)
        return next(e for e in eintraege if "mit Ali" in e), True

    monkeypatch.setattr("desktop_rangliste.QInputDialog.getItem", waehlen)
    tab._stechen_sieger_festlegen()
    assert len(set(angezeigt["eintraege"])) == len(angezeigt["eintraege"]) == 3
    assert angezeigt["eintraege"][angezeigt["index"]].endswith("Stechen noch offen")
    gewonnen = {r[0] for r in conn.execute(
        "SELECT t.rufname_hund FROM teilnehmer t JOIN ergebnisse e ON e.teilnehmer_id = t.id WHERE e.stechen_sieger = 1")}
    assert gewonnen == {"Ali"}


def test_eindeutige_texte_fuer_die_stechen_auswahl():
    """Abschluss-QS 15.10.2026: auch drei gleichlautende Einträge werden eindeutig."""

    assert desktop_rangliste._eindeutige_texte(["A", "B", "A", "A"]) == ["A [1]", "B", "A [2]", "A [3]"]
    assert desktop_rangliste._eindeutige_texte(["A", "B"]) == ["A", "B"]


def test_auswertung_stechen_hinweis_sieger_und_rueckfrage(qtbot, conn, monkeypatch):
    """S1 (Marco 03.10.2026): Gleichstand um Platz 1 -> Hinweis + "Stechen offen", Sieger
    über "Stechen-Sieger festlegen…", Rückfrage vor der Rangliste solange offen."""
    a = _teilnehmer_anlegen(conn, nachname="Anna", vorname="A", disziplin="Trümmerfeld", startnummer=1)
    b = _teilnehmer_anlegen(conn, nachname="Ben", vorname="B", disziplin="Trümmerfeld", startnummer=2)
    eintragen_ergebnis(conn, a, "Trümmerfeld", 58, 37)
    eintragen_ergebnis(conn, b, "Trümmerfeld", 55, 40)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()

    assert set(_spalte(tab, PLATZ).values()) == {"1. von 2 (Stechen offen)"}
    assert ("Stechen nötig in Trümmer LK 1: A Anna mit Bello (Nr. 1), B Ben mit Bello (Nr. 2) (95 Punkte)"
            in _saetze(tab))
    assert tab.stechen_btn.isEnabled()

    # Rückfrage vor dem Druck; "Nein" bricht ab, bevor ein Dateifenster kommt.
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    monkeypatch.setattr("desktop_gemeinsam._speicherort_waehlen", lambda *x, **k: pytest.fail("kein Dateifenster erwartet"))
    tab._rangliste_drucken()
    assert "Stechen" in fragen[0]

    # Sieger festlegen: Ben.
    def waehlen(_p, _t, _l, eintraege, _i, _e):
        return next(e for e in eintraege if "B Ben" in e), True

    monkeypatch.setattr("desktop_rangliste.QInputDialog.getItem", waehlen)
    tab._stechen_sieger_festlegen()
    assert _spalte(tab, PLATZ) == {"Ben, B": "1. von 2 (nach Stechen)", "Anna, A": "2. von 2"}
    assert "Stechen nötig" not in _saetze(tab)


def test_auswertung_ab_neuer_po_ohne_stechen(qtbot, conn, monkeypatch):
    """PO1 (PO_01012027.md): Veranstaltung ab 01.01.2027 -> geteilter Platz 1 (nur bei gleichen
    Punkten UND gleichen Suchpunkten), kein Hinweis, kein Knopf, keine Rückfrage vor der Rangliste."""
    set_veranstaltung(conn, verein="SGV Köppern e.V.", datum="2027-01-02")
    a = _teilnehmer_anlegen(conn, nachname="Anna", vorname="A", disziplin="Trümmerfeld", startnummer=1)
    b = _teilnehmer_anlegen(conn, nachname="Ben", vorname="B", disziplin="Trümmerfeld", startnummer=2)
    eintragen_ergebnis(conn, a, "Trümmerfeld", 58, 37)
    eintragen_ergebnis(conn, b, "Trümmerfeld", 58, 37)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.aktualisieren()

    assert _spalte(tab, PLATZ) == {"Anna, A": "1. von 2", "Ben, B": "1. von 2"}
    assert "Stechen" not in _saetze(tab)
    assert not tab.stechen_btn.isVisible()
    # R2 (Durchsicht 28.11.2026): ein Satz erklärt, warum beide „1. von 2“ tragen.
    assert ("Gleichstand auf Platz 1 in Trümmer LK 1: A Anna mit Bello (Nr. 1), B Ben mit Bello (Nr. 2) "
            "(95 Punkte, Suche 58) – nach der Prüfungsordnung ab 01.01.2027 teilen sie sich den Platz."
            ) in _saetze(tab)
    assert "entschied die Suchleistung" not in _saetze(tab)

    # Keine Rückfrage zum Stechen: es geht direkt zur Dateiauswahl (hier abgebrochen).
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No)
    gewaehlt = []
    monkeypatch.setattr("desktop_gemeinsam._speicherort_waehlen", lambda *x, **k: gewaehlt.append(1))
    tab._rangliste_drucken()
    assert fragen == [] and gewaehlt == [1]

    # Vor dem Stichtag ist der Knopf wieder da.
    set_veranstaltung(conn, verein="SGV Köppern e.V.", datum="2026-12-31")
    tab.aktualisieren()
    assert tab.stechen_btn.isVisible() and tab.stechen_btn.isEnabled()
    assert "teilen sie sich den Platz" not in _saetze(tab)


def test_auswertung_ab_neuer_po_entscheidet_suchleistung(qtbot, conn):
    """PO1 (neue PO 15.3): Bei gleicher Punktzahl entscheiden die Suchpunkte - ein Satz erklärt die
    Reihenfolge; vor dem Stichtag gibt es ihn nicht (dort Stechen)."""
    set_veranstaltung(conn, verein="SGV", datum="2027-01-02")
    a = _teilnehmer_anlegen(conn, nachname="Anna", vorname="A", disziplin="Trümmerfeld", startnummer=1)
    b = _teilnehmer_anlegen(conn, nachname="Ben", vorname="B", disziplin="Trümmerfeld", startnummer=2)
    c = _teilnehmer_anlegen(conn, nachname="Carl", vorname="C", disziplin="Trümmerfeld", startnummer=3)
    eintragen_ergebnis(conn, a, "Trümmerfeld", 55, 40)
    eintragen_ergebnis(conn, b, "Trümmerfeld", 58, 37)
    eintragen_ergebnis(conn, c, "Trümmerfeld", 55, 40)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.aktualisieren()

    assert _spalte(tab, PLATZ) == {"Ben, B": "1. von 3", "Anna, A": "2. von 3", "Carl, C": "2. von 3"}
    assert ("Bei gleicher Punktzahl entschied die Suchleistung in Trümmer LK 1: B Ben (Suche 58) vor "
            "A Anna und C Carl (Suche 55).") in _saetze(tab)
    assert "Gleichstand auf Platz 1" not in _saetze(tab)
    # Marco 16.12.2026: wie in der Ergebnisliste-PDF wird jeder geteilte Platz genannt, nicht nur Platz 1.
    assert ("Gleichstand auf Platz 2 in Trümmer LK 1: A Anna mit Bello (Nr. 1), C Carl mit Bello (Nr. 3) "
            "(95 Punkte, Suche 55) – nach der Prüfungsordnung ab 01.01.2027 teilen sie sich den Platz."
            ) in _saetze(tab)

    set_veranstaltung(conn, verein="SGV", datum="2026-12-31")
    tab.aktualisieren()
    assert "Suchleistung" not in _saetze(tab)
    assert "Gleichstand auf Platz" not in _saetze(tab)


def test_auswertung_geteilte_plaetze_nach_lk_und_platz_sortiert_und_gefiltert(qtbot, conn):
    """Marco 16.12.2026: die Sätze zu geteilten Plätzen stehen nach Leistungsklasse und Platz sortiert;
    der LK-Filter blendet die der anderen Klassen aus."""
    set_veranstaltung(conn, verein="SGV", datum="2027-01-02")
    nr = 0
    for disziplin, stufe, ergebnisse in (("Flächensuche", 2, ((58, 37), (58, 37))),
                                         ("Trümmerfeld", 1, ((60, 40), (60, 40), (55, 35), (55, 35)))):
        for suche, anzeige in ergebnisse:
            nr += 1
            tid = _teilnehmer_anlegen(conn, nachname=f"Team{nr}", vorname="T", disziplin=disziplin, stufe=stufe,
                                      startnummer=nr)
            eintragen_ergebnis(conn, tid, disziplin, suche, anzeige)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    tab.aktualisieren()

    saetze = [z for z in _saetze(tab).splitlines() if z.startswith("Gleichstand auf Platz")]
    assert [s.split(":")[0] for s in saetze] == ["Gleichstand auf Platz 1 in Trümmer LK 1",
                                                 "Gleichstand auf Platz 3 in Trümmer LK 1",
                                                 "Gleichstand auf Platz 1 in Fläche LK 2"]
    tab.filter_combo.setCurrentText("Fläche LK 2")
    saetze = [z for z in _saetze(tab).splitlines() if z.startswith("Gleichstand auf Platz")]
    assert [s.split(":")[0] for s in saetze] == ["Gleichstand auf Platz 1 in Fläche LK 2"]


def test_auswertung_zeigt_grund_der_disqualifikation(qtbot, conn):
    """PO5: Eine Disqualifikation mit Grund zeigt in der Spalte Wertnote den Eintrag laut der PO, die am
    Prüfungsdatum gilt (QS-Befund 15.12.2026: bis 31.12.2026 der Wortlaut der bisherigen PO)."""
    a = _teilnehmer_anlegen(conn, nachname="Anna", vorname="A", disziplin="Trümmerfeld", startnummer=1)
    b = _teilnehmer_anlegen(conn, nachname="Ben", vorname="B", disziplin="Trümmerfeld", startnummer=2)
    setze_ergebnis_status(conn, a, True, False, dq_grund="fehlverhalten_hf")
    setze_ergebnis_status(conn, b, True, False)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)

    def wertnoten():
        tab.aktualisieren()
        return _spalte(tab, WERTNOTE)

    for datum, erwartet in (
        (None, "Disqualifikation wegen unsportlichen Verhaltens"),
        ("2026-12-31", "Disqualifikation wegen unsportlichen Verhaltens"),
        ("2027-01-01", "Disqualifikation wegen unsportlichen Verhaltens des Hundeführers"),
    ):
        if datum:
            set_veranstaltung(conn, verein="SGV", datum=datum)
        assert wertnoten() == {"Anna, A": erwartet, "Ben, B": "Disqualifiziert"}, datum


def test_bewertungsbogen_dialog_je_disziplin_haekchen(qtbot):
    from desktop_dialoge import BewertungsbogenAuswahlDialog
    dialog = BewertungsbogenAuswahlDialog(None, ["DK LK 1"])
    qtbot.addWidget(dialog)
    assert not dialog.je_disziplin.isChecked()  # Standard: bisheriger 2-Seiten-Bogen
    dialog.je_disziplin.setChecked(True)
    assert dialog.je_disziplin.isChecked()


def test_export_tab_anmeldeformular_ohne_angebotene_pruefungen_zeigt_hinweis(qtbot, conn, monkeypatch):
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14")
    hinweise = []
    monkeypatch.setattr("app.QMessageBox.information", lambda parent, titel, text: hinweise.append(text))
    monkeypatch.setattr(
        "desktop_gemeinsam.QFileDialog.getSaveFileName",
        lambda *a, **k: pytest.fail("Speichern-Dialog darf ohne angebotene Prüfungen nicht erscheinen"),
    )
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab.show()

    qtbot.mouseClick(tab.anmeldeformular_btn, Qt.MouseButton.LeftButton)
    assert len(hinweise) == 1
    assert "angebotenen Prüfungen" in hinweise[0]


def test_export_tab_anmeldeformular_erzeugt_pdf(qtbot, conn, tmp_path, monkeypatch):
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", angebotene_pruefungen="DK1",
                      verband="HSVRM", meldestelle="Erika Muster")
    ziel = tmp_path / "Anmeldeformular.pdf"
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel), ""))
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab.show()

    qtbot.mouseClick(tab.anmeldeformular_btn, Qt.MouseButton.LeftButton)
    assert ziel.exists()
    assert tab.status_label.text().startswith("Anmeldeformular gespeichert")


#: Karte der Ansicht „Ausdrucke“ -> (Name, Attribut des Knopfs, Methode)
_AUSDRUCKE_SOLL = {
    "Vor der Prüfung": [
        ("Anmeldeformular", "anmeldeformular_btn", "_anmeldeformular_exportieren"),
        ("Zeitplan", "zeitplan_btn", "_zeitplan_exportieren"),
        ("Übersicht für Prüfungsleitung", "pruefungsleitung_btn", "_pruefungsleitung_exportieren"),
        ("Richter-Bedarf", "richterbedarf_btn", "_leistungsrichter_exportieren"),
        ("Checkliste", "checkliste_btn", "_checkliste_exportieren"),
    ],
    "Für den Prüfungstag": [
        ("Bewertungsbögen – alle Teilnehmer", "bewertungsboegen_btn", "_bewertungsboegen_exportieren"),
        ("Chipnummernliste", "chipliste_btn", "_chipliste_exportieren"),
        ("Etiketten Behältnisse", "behaeltnis_etiketten_btn", "_behaeltnis_etiketten_exportieren"),
        ("Ergebnisliste zum Ausfüllen (leer)", "leere_ergebnisliste_btn", "_leere_ergebnisliste_exportieren"),
    ],
    "Nach der Prüfung": [
        ("Ergebnisliste", "ergebnisliste_btn", "_ergebnisliste_exportieren"),
        ("Etiketten", "etiketten_btn", "_etiketten_exportieren"),
        ("Statistik", "statistik_btn", "_statistik_exportieren"),
        ("Abrechnung Leistungsrichter", "abrechnung_btn", "_abrechnung_exportieren"),
        ("Teilnehmerliste (CSV)", "teilnehmerliste_btn", "_teilnehmerliste_exportieren"),
    ],
}


def test_export_tab_jeder_ausdruck_mit_name_kurztext_und_tooltip(qtbot, conn, monkeypatch):
    """Alle 14 Ausdrucke stehen mit ihrem Namen in der richtigen Karte, und jeder Knopf löst genau den Export
    seiner Zeile aus. Rückmeldung 13.10.2026: Kurztext daneben, Einzelheiten im Tooltip an Knopf und Text."""
    aufrufe = []
    for ausdrucke in _AUSDRUCKE_SOLL.values():
        for _name, _attribut, methode in ausdrucke:
            monkeypatch.setattr(ExportTab, methode, lambda _tab, *_a, m=methode: aufrufe.append(m))
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    karten = {k.titel_label.text(): k for k in tab.karten.findChildren(Karte)}
    assert list(karten) == list(_AUSDRUCKE_SOLL)
    for titel, ausdrucke in _AUSDRUCKE_SOLL.items():
        zeilen = karten[titel].findChildren(KartenZeile)
        assert [z.titel_label.text() for z in zeilen] == [name for name, _a, _m in ausdrucke]
        for zeile, (name, attribut, methode) in zip(zeilen, ausdrucke):
            knopf = getattr(tab, attribut)
            assert zeile.isAncestorOf(knopf) and knopf.accessibleName() == f"{name} erstellen"
            assert zeile.erklaerung_label.text() and knopf.toolTip() and zeile.toolTip() == knopf.toolTip()
            knopf.click()
            assert aufrufe[-1] == methode
    assert len(aufrufe) == 14


def test_export_tab_nennt_den_ordner(qtbot, conn, tmp_path):
    """Die Unterzeile folgt dem gemeinsamen Ablageort und dem Kästchen „ohne Nachfrage“."""
    from desktop_gemeinsam import _Ablageort

    ablageort = _Ablageort(str(tmp_path / "Ausdrucke" / "Prüfung A"))
    tab = ExportTab(conn, None, ablageort)
    qtbot.addWidget(tab)
    tab.ohne_nachfrage_check.setChecked(True)
    assert tab.kopf.unterzeile_label.text() == "Gespeichert wird im Ordner „Ausdrucke / Prüfung A“"
    tab.ohne_nachfrage_check.setChecked(False)
    assert tab.kopf.unterzeile_label.text() == "Vorgeschlagen wird der Ordner „Ausdrucke / Prüfung A“"
    assert "Prüfung A" in tab.kopf.unterzeile_label.toolTip()
    ablageort.pfad = str(tmp_path / "Woanders" / "Prüfung B")
    tab.status_label.setText("Statistik gespeichert.")  # nach einem Export in einen anderen Ordner
    assert "„Woanders / Prüfung B“" in tab.kopf.unterzeile_label.text()


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_export_tab_nichts_abgeschnitten(qtbot, conn, darstellung_speicher, stufe):
    """Breit stehen die Karten nebeneinander, schmal untereinander."""
    import desktop_darstellung

    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab.resize(1700, 800)
    tab.show()
    qtbot.wait(30)
    assert tab.karten.nebeneinander() and _abgeschnitten(tab) == []
    tab.resize(700, 600)
    qtbot.wait(30)
    assert not tab.karten.nebeneinander() and _abgeschnitten(tab) == []
    assert tab.findChild(QScrollArea).horizontalScrollBar().maximum() == 0


def test_pdf_exportfehler_unterscheidet_datei_und_programmfehler(qtbot, monkeypatch):
    """Teil 9 Nr. 5: nur ein Dateifehler wird auf Zielpfad/geöffnete Datei geschoben."""
    import desktop_gemeinsam

    meldungen, protokolliert = [], []
    monkeypatch.setattr(desktop_gemeinsam.QMessageBox, "critical", lambda *a, **k: meldungen.append(a[2]))
    monkeypatch.setattr(desktop_gemeinsam, "fehler_protokollieren", protokolliert.append)

    desktop_gemeinsam._export_fehler_anzeigen(None, PermissionError(13, "Permission denied", "x.pdf"))
    assert "konnte nicht gespeichert werden" in meldungen[-1] and "anderen Programm" in meldungen[-1]
    assert protokolliert == []

    desktop_gemeinsam._export_fehler_anzeigen(None, KeyError("Albers"))
    assert "Programmfehler (KeyError: 'Albers')" in meldungen[-1]
    assert "anderen Programm" not in meldungen[-1] and len(protokolliert) == 1


def test_export_tab_anmeldeformular_warnt_ohne_meldestelle(qtbot, conn, tmp_path, monkeypatch):
    """UX-Test 2026-11, T7: Beim Erzeugen des Formulars ohne Meldestelle noch einmal warnen
    (Vorgabe Nein); „Nein“ erzeugt nichts."""
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", angebotene_pruefungen="DK1", verband="HSVRM")
    ziel = tmp_path / "Anmeldeformular.pdf"
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel), ""))
    fragen, vorgaben = [], []
    antwort = [QMessageBox.No]
    monkeypatch.setattr("app.QMessageBox.question",
                        lambda *a, **k: fragen.append(a[2]) or vorgaben.append(a[4]) or antwort[0])
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab._anmeldeformular_exportieren()
    assert fragen and fragen[0].startswith("Meldestelle ist leer") and "wohin" in fragen[0]
    assert vorgaben[0] == QMessageBox.No
    assert not ziel.exists()
    antwort[0] = QMessageBox.Yes
    tab._anmeldeformular_exportieren()
    assert ziel.exists()

    # Verifikation B2: nur der Verband fehlt bzw. beides fehlt.
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", angebotene_pruefungen="DK1", meldestelle="E. Muster")
    tab._anmeldeformular_exportieren()
    assert fragen[-1].startswith("Verband ist leer und fehlt") and "wohin" not in fragen[-1]
    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", angebotene_pruefungen="DK1")
    tab._anmeldeformular_exportieren()
    assert fragen[-1].startswith("Verband und Meldestelle sind leer und fehlen")


# --- Bewertungsbogen-Direkt-Export aus der Teilnehmerliste (21.09.) ----------------
# Nutzerwunsch: "In Teilnehmerliste Absprung zu Bewertungsbögen erzeugen einfügen?" -
# Entscheidung (Rückfrage beantwortet): Direkt-Button pro Teilnehmer statt nur eines
# Links zum Export-Tab.


def test_bewertungsbogen_btn_aktiviert_sich_erst_bei_auswahl(qtbot, conn):
    _teilnehmer_anlegen(conn)
    tab = TeilnehmerTab(conn)
    qtbot.addWidget(tab)
    tab.show()

    assert not tab.bewertungsbogen_btn.isEnabled()
    tab.tabelle.selectRow(0)
    assert tab.bewertungsbogen_btn.isEnabled()


def test_bewertungsbogen_direktexport_erzeugt_pdf_fuer_ausgewaehlten_teilnehmer(qtbot, conn, tmp_path, monkeypatch):
    _teilnehmer_anlegen(conn, nachname="Eins", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Zwei", startnummer=2)
    tab = TeilnehmerTab(conn)
    qtbot.addWidget(tab)
    tab.show()

    zeile_zwei = next(row for row, t in enumerate(tab._teilnehmer_je_zeile) if t["nachname"] == "Zwei")
    tab.tabelle.selectRow(zeile_zwei)

    ziel_pfad = tmp_path / "bogen.pdf"
    monkeypatch.setattr("app.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel_pfad), "PDF-Datei (*.pdf)"))

    qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)

    assert ziel_pfad.exists()
    # Die Meldung steht bis zur nächsten Auswahl in der Fußleiste.
    assert "gespeichert" in tab.status_label.text()
    assert str(ziel_pfad) in tab.status_label.text()

    # Teil 1 Nr. 5: Sonderzeichen im Nachnamen ergeben einen flachen, gültigen Dateinamen.
    conn.execute("UPDATE teilnehmer SET nachname = 'Meier/Schulz: Zwei' WHERE nachname = 'Zwei'")
    conn.commit()
    tab.aktualisieren()
    from db import get_teilnehmer

    zeile = next(row for row in range(tab.tabelle.rowCount())
                 if get_teilnehmer(conn, tab.tabelle.item(row, 0).data(Qt.UserRole))["nachname"].startswith("Meier"))
    tab.tabelle.selectRow(zeile)
    vorschlaege = []
    monkeypatch.setattr("desktop_gemeinsam._speicherort_waehlen", lambda _p, _a, _t, vorschlag, *_f: vorschlaege.append(vorschlag))
    qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)
    assert vorschlaege == ["Bewertungsbogen_2_Meier-Schulz-Zwei.pdf"]


def test_bewertungsbogen_direktexport_dreikampf_fragt_nach_der_form(qtbot, conn, tmp_path, monkeypatch):
    """Wunsch 10.11.2026: Beim Dreikampf fragt der Knopf, ob zwei Seiten oder drei Blätter
    (je Disziplin) erzeugt werden; Abbrechen erzeugt nichts, ED fragt nicht."""
    from PySide6.QtWidgets import QMessageBox
    from pypdf import PdfReader

    _teilnehmer_anlegen(conn, nachname="Drei", art="DK", disziplin=None, startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Ed", startnummer=2)
    tab = TeilnehmerTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    ziel_pfad = tmp_path / "bogen.pdf"
    monkeypatch.setattr("app.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel_pfad), "PDF-Datei (*.pdf)"))
    zeile_dk = next(r for r, t in enumerate(tab._teilnehmer_je_zeile) if t["nachname"] == "Drei")
    zeile_ed = next(r for r, t in enumerate(tab._teilnehmer_je_zeile) if t["nachname"] == "Ed")

    gewaehlt = []

    def waehle(text):
        def exec_(box):
            gewaehlt.append(box)
            box._antwort = next(b for b in box.buttons() if b.text() == text)
        return exec_

    for text, seiten in (("Drei Blätter (je Disziplin)", 3), ("Zwei Seiten", 2)):
        monkeypatch.setattr(QMessageBox, "exec", waehle(text))
        monkeypatch.setattr(QMessageBox, "clickedButton", lambda box: box._antwort)
        ziel_pfad.unlink(missing_ok=True)
        tab.tabelle.selectRow(zeile_dk)
        qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)
        assert len(PdfReader(str(ziel_pfad)).pages) == seiten

    ziel_pfad.unlink()
    monkeypatch.setattr(QMessageBox, "exec", waehle("Abbrechen"))
    qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)
    assert not ziel_pfad.exists()

    anzahl = len(gewaehlt)
    tab.tabelle.selectRow(zeile_ed)
    qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)
    assert len(gewaehlt) == anzahl and ziel_pfad.exists()  # ED: keine Rückfrage


# --- Auswahl, welche LK/Disziplin in die Bewertungsbögen-Sammel-PDF sollen (21.09.) -
# Nutzerwunsch: "Das PDF enthält jetzt alle LK + Disziplinen. Auf einmal ein
# Doppelseitiger Druck führt dann dazu, dass ich bei den ED auf der Rückseite ein
# anderes Team habe. [...] ggf. auch nur Auswählbar, welche LK/Disziplin ich gedruckt
# haben will?" Standard = alle angehakt (heutiges Verhalten bleibt Default).


def test_bewertungsbogen_auswahl_dialog_standardmaessig_alle_angehakt(qtbot):
    dialog = BewertungsbogenAuswahlDialog(None, ["DK LK 1", "Trümmer LK 2"])
    qtbot.addWidget(dialog)
    dialog.show()

    assert dialog.ausgewaehlte_labels() == {"DK LK 1", "Trümmer LK 2"}

    dialog.liste.item(0).setCheckState(Qt.Unchecked)
    assert dialog.ausgewaehlte_labels() == {"Trümmer LK 2"}

    # Desktop-Prüfung 14.10.2026, Teil 6 Nr. 6: OK nur mit mindestens einem Haken.
    ok = dialog.buttons.button(QDialogButtonBox.Ok)
    dialog._alle_umschalten(Qt.Unchecked)
    assert not ok.isEnabled()
    dialog.liste.item(1).setCheckState(Qt.Checked)
    assert ok.isEnabled()


def test_pdf_exportieren_meldet_fehler_ohne_statusmeldung(qtbot, tmp_path, monkeypatch, gespeichert_meldungen):
    """Teil 6 Nr. 11/12: der gemeinsame Ablauf meldet einen Fehler und setzt keinen Status."""
    import desktop_gemeinsam
    from PySide6.QtWidgets import QLabel

    monkeypatch.setattr(desktop_gemeinsam, "_speicherort_waehlen", lambda *a: str(tmp_path / "x.pdf"))
    fehler = []
    monkeypatch.setattr(desktop_gemeinsam, "_export_fehler_anzeigen", lambda _p, exc, *_a: fehler.append(exc))
    status = QLabel("alt")

    def kaputt(_pfad):
        raise PermissionError(13, "Permission denied")

    ablageort = desktop_gemeinsam._Ablageort(str(tmp_path))
    desktop_gemeinsam._pdf_exportieren(None, ablageort, status, "Titel", "x.pdf", kaputt, "gespeichert")
    assert len(fehler) == 1 and status.text() == "alt" and not gespeichert_meldungen
    desktop_gemeinsam._pdf_exportieren(None, ablageort, status, "Titel", "x.pdf", lambda _p: 3,
                                       lambda n: f"{n} Bögen")
    assert status.text().startswith("3 Bögen:") and gespeichert_meldungen[-1][1] == "3 Bögen"


def test_bewertungsbogen_auswahl_dialog_ohne_teilnehmer_deaktiviert_ok(qtbot):
    dialog = BewertungsbogenAuswahlDialog(None, [])
    qtbot.addWidget(dialog)
    assert not dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()


def test_auswertung_zeigt_teilbewertung(qtbot, conn):
    """Vor-Build-Verifikation 1.0.55, Befund 6: Der Reiter „Auswertung“ zeigt bei einem
    Abbruch mit Grund die Teilpunkte und den Eintrag laut PO statt „–“."""
    tid = _teilnehmer_anlegen(conn, disziplin="Flächensuche")
    eintragen_ergebnis(conn, tid, "Flächensuche", 30, 10)
    setze_ergebnis_status(conn, tid, False, True, abbruch_grund="krankheit")
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()
    tabelle = _tabelle(tab)
    # UX-Test 2026-12, B9e: die Teilpunkte sind gekennzeichnet.
    assert _zelle(tabelle, 0, PUNKTE) == "40 (Teilbewertung)"
    assert _zelle(tabelle, 0, WERTNOTE) == "Abbruch wegen Krankheit"
    assert _zelle(tabelle, 0, PLATZ) == "–"  # keine Platzierung; „Abbruch“ steht daneben
    assert tabelle.item(0, PLATZ).toolTip().startswith("Abbruch (von 1 Starter")


def test_lange_namensliste_in_auswertung_verbreitert_fenster_nicht(qtbot, termin):
    """UX-Test 02.10.2026, U12: Die Liste der noch Fehlenden bricht um, statt das Hauptfenster über die
    Bildschirmbreite zu ziehen."""
    conn, pfad = termin
    for i in range(40):
        _teilnehmer_anlegen(conn, nachname=f"Langername{i:02d}", vorname="Vorname", startnummer=i + 1)

    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    tab = fenster.auswertung_tab
    tab.aktualisieren()

    fehlt = _sichtbare_karten(tab)[0].fehlt_label
    assert "Langername39" in fehlt.text() and fehlt.wordWrap()
    assert tab.status_label.minimumSizeHint().width() < 600  # zwei Zeilen, der Rest steht im Hinweis
    assert fehlt.minimumSizeHint().width() < 600
    assert tab.minimumSizeHint().width() < 1000


def test_pdf_speichern_meldet_ort_und_nutzt_ausdrucke_ordner(qtbot, termin, monkeypatch, gespeichert_meldungen):
    """UX-Test 02.10.2026, U7: Standard-Ablageort ist "Ausdrucke/<Termin>" neben der
    Termin-Datei (wird beim Speichern angelegt); nach dem Speichern erscheint eine Meldung
    und die Statuszeile zeigt den Pfad in Windows-Schreibweise."""
    conn, pfad = termin
    set_veranstaltung(conn, verein="SGV Köppern e.V.", datum="2026-09-19")
    eintragen_ergebnis(conn, _teilnehmer_anlegen(conn), "Flächensuche", suche=58, anzeige=38)

    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    export_tab = fenster.export_tab
    erwartet = os.path.join(os.path.dirname(os.path.abspath(pfad)), "Ausdrucke",
                            os.path.splitext(os.path.basename(pfad))[0])
    assert export_tab._ablageort.pfad == erwartet

    vorschlaege = []

    def dialog(_parent, _titel, vorschlag, _filter):
        vorschlaege.append(vorschlag)
        return vorschlag.replace("\\", "/"), "PDF-Datei (*.pdf)"

    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", dialog)
    monkeypatch.setattr("app.pdf_export.erstelle_ergebnisliste_pdf", lambda c, p, *a, **k: None)

    export_tab._ergebnisliste_exportieren()

    assert os.path.isdir(erwartet)
    assert os.path.dirname(vorschlaege[0]) == erwartet
    assert len(gespeichert_meldungen) == 1
    assert gespeichert_meldungen[0][1] == "Ergebnisliste gespeichert"
    # Pfad in der Schreibweise des Systems (Windows "\\", Linux "/") - CI läuft unter Linux.
    assert export_tab.status_label.text().split(": ", 1)[1] == os.path.normpath(
        os.path.join(erwartet, "Ergebnisliste_2026-09-19.pdf")
    )


def test_ablageort_erst_nach_erfolgreichem_speichern_gemerkt(qtbot, conn, tmp_path, monkeypatch, gespeichert_meldungen):
    """Ein Ordner, in dem das Speichern scheiterte, wurde trotzdem Ablageort."""
    import desktop_gemeinsam
    from desktop_gemeinsam import _Ablageort, _ohne_nachfrage_speichern
    from PySide6.QtWidgets import QLabel, QWidget

    vorher, neu = str(tmp_path / "vorher"), tmp_path / "neu"
    neu.mkdir()
    ablageort, status, eltern = _Ablageort(vorher), QLabel(), QWidget()
    qtbot.addWidget(status)
    qtbot.addWidget(eltern)
    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", lambda *a: (str(neu / "x.pdf"), ""))
    fehler = meldungen_sammeln(monkeypatch, "critical")
    _ohne_nachfrage_speichern(False)
    try:
        def scheitert(_pfad):
            raise PermissionError("gesperrt")

        desktop_gemeinsam._pdf_exportieren(eltern, ablageort, status, "T", "x.pdf", scheitert, "Gespeichert")
        assert len(fehler) == 1 and ablageort.pfad == vorher
        desktop_gemeinsam._pdf_exportieren(eltern, ablageort, status, "T", "x.pdf", lambda _pfad: None, "Gespeichert")
        assert len(fehler) == 1 and ablageort.pfad == str(neu)
    finally:
        _ohne_nachfrage_speichern(True)


def test_auswertung_namensliste_vorname_nachname(qtbot, termin):
    """UX-Test 02.10.2026, K2: "Vorname Nachname; …" statt "Nachname, Vorname, …"."""
    conn, pfad = termin
    _teilnehmer_anlegen(conn, nachname="Graf", vorname="Greta", startnummer=1)
    _teilnehmer_anlegen(conn, nachname="Iske", vorname="Ina", startnummer=2)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.auswertung_tab.aktualisieren()
    assert "Greta Graf (Nr. 1); Ina Iske (Nr. 2)" in _saetze(fenster.auswertung_tab)


def test_auswertung_erklaert_von_x_bei_offenen(qtbot, conn):
    """UX-Test 02.10.2026, K9: Hinweiszeile + Tooltip, solange jemand in der LK offen ist."""
    fertig = _teilnehmer_anlegen(conn, nachname="Fertig", startnummer=1)
    eintragen_ergebnis(conn, fertig, "Flächensuche", 60, 40)
    _teilnehmer_anlegen(conn, nachname="Offen1", startnummer=2)
    _teilnehmer_anlegen(conn, nachname="Offen2", startnummer=3)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.aktualisieren()

    lk = _sichtbare_karten(tab)[0].pruefung
    platz = _tabelle(tab).item(0, PLATZ)
    assert platz.text() == "1. von 1"
    assert "nur Starter mit vollständigem Ergebnis" in platz.toolTip()
    assert "2 noch offen" in platz.toolTip()
    assert f"Hinweis {lk}: „von 1“ zählt nur Starter mit vollständigem Ergebnis – 2 noch offen." in _saetze(tab)


def test_bewertungsbogen_auch_in_ergebniserfassung_und_auswertung(qtbot, conn, tmp_path, monkeypatch):
    from pypdf import PdfReader

    tid = _teilnehmer_anlegen(conn, nachname="Albers", startnummer=1)
    _db_modul.eintragen_ergebnis(conn, tid, "Flächensuche", 50, 30)
    ziel = tmp_path / "bogen.pdf"
    monkeypatch.setattr("app.QFileDialog.getSaveFileName", lambda *a, **k: (str(ziel), "PDF-Datei (*.pdf)"))
    ergebnis_tab, auswertung_tab = ErgebnisTab(conn), AuswertungTab(conn)
    for tab in (ergebnis_tab, auswertung_tab):
        qtbot.addWidget(tab)
        tab.show()
        assert not tab.bewertungsbogen_btn.isEnabled()  # noch keine Zeile gewählt
        (_tabelle(tab) if tab is auswertung_tab else tab.tabelle).setCurrentCell(0, 0)
        assert tab.bewertungsbogen_btn.isEnabled()
        ziel.unlink(missing_ok=True)
        qtbot.mouseClick(tab.bewertungsbogen_btn, Qt.MouseButton.LeftButton)
        assert len(PdfReader(str(ziel)).pages) >= 1


def test_ablageort_knopf_in_teilnehmer_zeitplan_auswertung_und_formular_import(qtbot, conn, monkeypatch):
    geoeffnet = []
    monkeypatch.setattr("desktop_gemeinsam._url_oeffnen", lambda _p, url, _a: geoeffnet.append(url.toLocalFile()) or True)
    from desktop_gemeinsam import _Ablageort

    ablageort = _Ablageort(str(__import__('pathlib').Path(conn.execute("PRAGMA database_list").fetchone()[2]).parent))
    for tab in (TeilnehmerTab(conn, ablageort=ablageort), ZeitplanTab(conn, ablageort),
                AuswertungTab(conn, ablageort), ExportTab(conn, None, ablageort)):
        qtbot.addWidget(tab)
        tab.show()
        knopf = tab.ablageort_btn
        # Im Umbau steht er unter dem sichtbaren Knopf „Mehr“ der Ansicht.
        eltern = knopf.parentWidget()
        assert knopf.isVisible() or isinstance(eltern, MehrKnopf) and knopf in eltern.knoepfe() and eltern.isVisible()
        knopf.click()
    assert len(geoeffnet) == 4


def test_export_tab_hat_abrechnung_und_checkliste(qtbot, conn, tmp_path, monkeypatch):
    from pypdf import PdfReader

    set_veranstaltung(conn, verein="SGV", datum="2026-11-14", wertungsrichter_1="Erika Beispiel")
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    ziele = []

    def waehle(*_a, **_k):
        ziel = tmp_path / f"datei{len(ziele)}.pdf"
        ziele.append(ziel)
        return str(ziel), "PDF-Datei (*.pdf)"

    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", waehle)
    for knopf, inhalt in ((tab.abrechnung_btn, "Erika Beispiel"), (tab.checkliste_btn, "Punkten erledigt")):
        knopf.click()
        seite = PdfReader(str(ziele[-1])).pages[0].extract_text()
        assert inhalt in seite


def test_auswertung_und_startdialog_sortierung_per_spaltenklick(qtbot, conn):
    for nr, (name, punkte) in enumerate([("Albers", 40), ("Brandt", 55), ("Claasen", 48)], start=1):
        tid = _teilnehmer_anlegen(conn, nachname=name, startnummer=nr)
        _db_modul.eintragen_ergebnis(conn, tid, "Flächensuche", punkte, 30)
    tab = AuswertungTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    namen = lambda: list(_spalte(tab, NAME))  # noqa: E731
    standard = namen()
    tab._spalte_geklickt(PUNKTE)  # aufsteigend
    assert [n.split(",")[0] for n in namen()] == ["Albers", "Claasen", "Brandt"]
    tab._spalte_geklickt(PUNKTE)  # absteigend
    assert [n.split(",")[0] for n in namen()] == ["Brandt", "Claasen", "Albers"]
    assert sorted(namen()) == sorted(standard)
    # ID bleibt an der Zeile (Bewertungsbogen der angeklickten Zeile)
    _tabelle(tab).setCurrentCell(0, 0)
    ids = {tab._teilnehmer_id_der_aktuellen_zeile()}
    assert None not in ids


def test_druckknoepfe_in_uebersicht_und_verwaltung(qtbot, conn, tmp_path, monkeypatch):
    """Marco 10.11.2026: Richter-Bedarf („Richter & Behältnisse“) und Checkliste lassen sich direkt
    in der eigenen Ansicht als PDF speichern; „Ablageort öffnen“ ist dort ebenfalls da."""
    from pypdf import PdfReader

    from desktop_gemeinsam import _Ablageort

    set_veranstaltung(conn, verein="SGV", datum="2026-11-14")
    _teilnehmer_anlegen(conn, nachname="Albers", startnummer=1)
    ablageort = _Ablageort(str(tmp_path))
    geoeffnet = []
    monkeypatch.setattr("desktop_gemeinsam._url_oeffnen", lambda _p, url, _a: geoeffnet.append(url.toLocalFile()) or True)
    ziele = []

    def waehle(*_a, **_k):
        ziel = tmp_path / f"datei{len(ziele)}.pdf"
        ziele.append(ziel)
        return str(ziel), "PDF-Datei (*.pdf)"

    monkeypatch.setattr("desktop_gemeinsam.QFileDialog.getSaveFileName", waehle)
    uebersicht = TeilnehmerUebersichtTab(conn, ablageort=ablageort)
    checkliste = ChecklisteAnsicht(conn, ablageort=ablageort)
    for tab in (uebersicht, checkliste):
        qtbot.addWidget(tab)
        tab.show()
        tab.kopf.mehr.aktion("Ablageort öffnen").trigger()
    assert len(geoeffnet) == 2
    uebersicht.richterbedarf_btn.click()
    assert "Richter" in PdfReader(str(ziele[-1])).pages[0].extract_text()
    checkliste.checkliste_pdf_btn.click()
    assert "Checkliste zum Prüfungstermin" in PdfReader(str(ziele[-1])).pages[0].extract_text()


# --- UX-Test 24.12.2026: Etiketten bei fehlenden Ergebnissen --------------------------------------------------


def _etiketten_fenster(qtbot, termin, monkeypatch, antwort):
    """Hauptfenster in „Ausdrucke“ mit drei offenen und einem fertigen Start; `antwort`: Kennung des Knopfs oder None
    für Esc. Liefert (Fenster, gezeigte Meldungen, gestartete Ausdrucke)."""
    from desktop_dialoge_basis import RollMeldung

    conn, pfad = termin
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14")
    fertig = _teilnehmer_anlegen(conn, nachname="Ahorn", vorname="Mia", startnummer=1)
    eintragen_ergebnis(conn, fertig, "Flächensuche", suche=58, anzeige=38)
    _teilnehmer_anlegen(conn, nachname="Birke", vorname="Tom", startnummer=None, disziplin="Trümmerfeld")
    halb = _teilnehmer_anlegen(conn, nachname="Ceder", vorname="Ute", startnummer=12)
    eintragen_ergebnis(conn, halb, "Flächensuche", suche=58, anzeige=None)
    _teilnehmer_anlegen(conn, nachname="Distel", vorname="Leo", startnummer=3)
    weg = _teilnehmer_anlegen(conn, nachname="Eibe", vorname="Ina", startnummer=4)
    _db_modul.setze_keine_teilnahme(conn, weg, True)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen("ausdrucke")
    gezeigt, gedruckt = [], []

    def _exec(meldung):
        gezeigt.append(meldung)
        meldung.reject() if antwort is None else meldung.knopf(antwort).click()
        return 0

    monkeypatch.setattr(RollMeldung, "exec", _exec)
    monkeypatch.setattr(ExportTab, "_pdf_export_ausfuehren", lambda _tab, titel, *_a: gedruckt.append(titel))
    return fenster, gezeigt, gedruckt


@pytest.mark.parametrize("antwort, druckt, ansicht", [
    ("trotzdem", True, "ausdrucke"), ("eintragen", False, "ergebnisse"), (None, False, "ausdrucke")])
def test_etiketten_fragen_bei_fehlenden_ergebnissen(qtbot, termin, monkeypatch, antwort, druckt, ansicht):
    """Ohne Hinweis entstanden leere Etiketten; jetzt nennt eine Frage vorher die betroffenen Starts."""
    fenster, gezeigt, gedruckt = _etiketten_fenster(qtbot, termin, monkeypatch, antwort)
    fenster.export_tab._etiketten_exportieren()
    (meldung,) = gezeigt
    assert meldung.windowTitle() == "3 Ergebnisse fehlen noch"
    assert meldung.text() == ("Leo Distel (3, Fläche LK 1)\nUte Ceder (12, Fläche LK 1)\nTom Birke (ohne Nr., Trümmer LK 1)"
                              "\n\n„Etiketten“ wäre damit unvollständig: Für diese Starts entstehen leere Etiketten.")
    assert meldung.beschriftungen() == ["Abbrechen", "Trotzdem erstellen", "Ergebnisse eintragen"]
    assert meldung.vorgabe == "eintragen"
    assert gedruckt == (["Etiketten speichern"] if druckt else [])
    assert fenster.rahmen.aktueller_schluessel() == ansicht
    if antwort == "eintragen":
        assert fenster.ergebnis_tab.chip_offen.isChecked()


def test_etiketten_ohne_frage_wenn_alles_eingetragen_ist(qtbot, conn, monkeypatch):
    gedruckt = []
    monkeypatch.setattr(ExportTab, "_pdf_export_ausfuehren", lambda _tab, titel, *_a: gedruckt.append(titel))
    tid = _teilnehmer_anlegen(conn, nachname="Ahorn", startnummer=1)
    eintragen_ergebnis(conn, tid, "Flächensuche", suche=58, anzeige=38)
    dq = _teilnehmer_anlegen(conn, nachname="Birke", startnummer=2)
    setze_ergebnis_status(conn, dq, disqualifiziert=True, abbruch=False)
    tab = ExportTab(conn)
    qtbot.addWidget(tab)
    tab._etiketten_exportieren()
    assert gedruckt == ["Etiketten speichern"]
