"""GUI-Tests zum UX-Test 25.12.2026, Teilnehmer: „Rückgängig“ nimmt nur den letzten Schritt zurück, Startnummern-
Bereiche und schon vergebene Nummern, eine Meldung nach dem Einlesen, „Kompakte Zeilen“, Starts statt Teilnehmer.

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import sqlite3

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QHelpEvent
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QLineEdit,
    QMessageBox,
    QStyleOptionViewItem,
    QTableWidget,
    QToolTip,
)

import desktop_darstellung
import desktop_import_meldungen
import desktop_startnummern
from db import (
    NeuerTeilnehmer,
    eintragen_ergebnis,
    fehlende_startnummern_vergeben,
    init_db,
    list_teilnehmer,
    set_veranstaltung,
    setze_keine_teilnahme,
    teilnehmer_sichern,
    teilnehmer_wiederherstellen,
)
from db_import import AnmeldungOhnePruefung, CsvImportErgebnis
from desktop_dialoge import StartnummerTauschenDialog, TeilnehmerDialog, VeranstaltungsDialog
from desktop_einstellungen import EinstellungenAnsicht
from desktop_formular import FormularImportTab
from desktop_teilnehmer import TeilnehmerTab
from gui_hilfen import *  # noqa: F401,F403

#: Vor der Attrappe aus gui_hilfen.py gemerkt, die nach Importen nichts anbietet.
ECHTES_ANGEBOT = desktop_import_meldungen._startnummern_nach_import_anbieten


def _nummern(conn) -> dict:
    return {t["nachname"]: t["startnummer"] for t in list_teilnehmer(conn)}


def _zeile(tab, nachname: str) -> int:
    return next(r for r in range(tab.tabelle.rowCount()) if tab.tabelle.item(r, 1).text() == nachname)


def _markieren(tab, *namen) -> None:
    _zeilen_markieren(tab, *(_zeile(tab, n) for n in namen))


@pytest.fixture
def liste(qtbot, conn, monkeypatch):
    """Ahorn 1, Birke 2, Ceder 3, Distel 4, Erle ohne Nummer; jede Ja/Nein-Frage wird bejaht."""
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="ED1-Flächensuche=1-20")
    for nr, name in enumerate(("Ahorn", "Birke", "Ceder", "Distel", "Erle"), 1):
        _teilnehmer_anlegen(conn, nachname=name, vorname="Kim", rufname_hund=f"Hund {name}",
                            startnummer=nr if nr < 5 else None)
    rueckfragen_beantworten(monkeypatch, QMessageBox.Yes)
    meldungen_stumm(monkeypatch, "information", "warning")
    tab = TeilnehmerTab(conn)
    qtbot.addWidget(tab)
    tab.show()
    return tab


# --- G1: „Rückgängig“ nimmt immer den letzten Schritt zurück -------------------------------------


def _loeschen(tab):
    _markieren(tab, "Distel")
    tab.loeschen_btn.click()


def _vergeben(tab):
    tab._fehlende_startnummern_vergeben()


def _zuruecksetzen(tab):
    tab._alle_startnummern_zuruecksetzen()


FRUEHER = {"loeschen": _loeschen, "vergeben": _vergeben, "zuruecksetzen": _zuruecksetzen}


def _dialog_partner(monkeypatch, nachname):
    def _exec(dialog):
        stelle = next(i for i in range(dialog.partner_combo.count()) if nachname in dialog.partner_combo.itemText(i))
        dialog.partner_combo.setCurrentIndex(stelle)
        return QDialog.Accepted
    monkeypatch.setattr(StartnummerTauschenDialog, "exec", _exec)


@pytest.mark.parametrize("frueher", ["keiner", "loeschen", "vergeben"])
@pytest.mark.parametrize("weg", ["zwei_markierte", "dialog"])
def test_tausch_laesst_sich_zuruecknehmen(liste, conn, monkeypatch, weg, frueher):
    """Gerda, 25.12.2026: Nach dem Tausch nahm „Rückgängig“ die Vergabe davor zurück, der Tausch blieb."""
    if frueher != "keiner":
        FRUEHER[frueher](liste)
    vorher = _nummern(conn)
    if weg == "zwei_markierte":
        _markieren(liste, "Ahorn", "Birke")
    else:
        _dialog_partner(monkeypatch, "Birke")
        _markieren(liste, "Ahorn")
    liste.tauschen_btn.click()
    assert _nummern(conn) == {**vorher, "Ahorn": 2, "Birke": 1}
    assert liste.status_label.text() == "Nr. 1 und 2 getauscht."
    assert liste.fuss.rueckgaengig_knopf.isVisible()
    assert "Tauschen von Nr. 1 und 2" in liste.rueckgaengig_btn.toolTip()
    liste.fuss.rueckgaengig_knopf.click()
    assert _nummern(conn) == vorher
    assert liste.status_label.text() == "Rückgängig: Tauschen von Nr. 1 und 2. Beide haben wieder ihre alte Nummer."
    assert not liste.rueckgaengig_btn.isEnabled()  # eine Stufe, nichts Älteres


def test_uebertragene_nummer_laesst_sich_zuruecknehmen(liste, conn):
    _markieren(liste, "Ceder", "Erle")
    liste.tauschen_btn.click()
    assert (_nummern(conn)["Ceder"], _nummern(conn)["Erle"]) == (None, 3)
    assert liste.status_label.text() == "Nr. 3 von Ceder, Kim an Erle, Kim übertragen."
    liste.rueckgaengig_btn.click()
    assert (_nummern(conn)["Ceder"], _nummern(conn)["Erle"]) == (3, None)
    assert liste.status_label.text() == "Rückgängig: Übertragen von Nr. 3. Beide sind wieder wie vorher."


@pytest.mark.parametrize("weg", ["geaendert", "geloescht"])
def test_tausch_zurueck_aendert_nichts_wenn_es_nicht_mehr_passt(liste, conn, weg):
    """Kam die Änderung von woanders und die Liste ist noch alt, ändert der Klick nichts."""
    _markieren(liste, "Ahorn", "Birke")
    liste.tauschen_btn.click()
    if weg == "geaendert":
        conn.execute("UPDATE teilnehmer SET startnummer = 15 WHERE nachname = 'Ahorn'")
    else:
        conn.execute("DELETE FROM teilnehmer WHERE nachname = 'Ahorn'")
    conn.commit()
    stand = _nummern(conn)
    liste._rueckgaengig_ausfuehren()
    assert _nummern(conn) == stand
    assert "Nichts geändert" in liste.status_label.text()


def _bearbeiten(tab, conn, monkeypatch):
    def _exec(dialog):
        dialog.telefon.setText("0123 456")
        dialog._pruefen_und_akzeptieren()
        return dialog.result()
    monkeypatch.setattr(TeilnehmerDialog, "exec", _exec)
    _markieren(tab, "Ceder")
    tab.bearbeiten_btn.click()
    assert next(t for t in list_teilnehmer(conn) if t["nachname"] == "Ceder")["telefon"] == "0123 456"


def _anlegen(tab, conn, monkeypatch):
    neu = NeuerTeilnehmer(nachname="Neu", vorname="Kim", rufname_hund="Rex", art="ED", stufe=1,
                          disziplin="Flächensuche")

    def _exec(dialog):
        dialog._speichern(dialog)
        return QDialog.Accepted
    monkeypatch.setattr(TeilnehmerDialog, "ergebnis", lambda _d: neu)
    monkeypatch.setattr(TeilnehmerDialog, "exec", _exec)
    tab.hinzufuegen_btn.click()
    assert "Neu" in _nummern(conn)


def _bezahlt(tab, _conn, _monkeypatch):
    _markieren(tab, "Ceder")
    tab.bezahlt_btn.click()


def _keine_teilnahme(tab, _conn, _monkeypatch):
    _markieren(tab, "Ceder")
    tab.teilnahme_btn.click()


def _einlesen(tab, conn, monkeypatch):
    def _import(_parent, c):
        _teilnehmer_anlegen(c, nachname="Neu", startnummer=None)
    ueberall_ersetzen(monkeypatch, "_teilnehmerliste_importieren", _import)
    tab._liste_btn.click()


def _anderswo_eingelesen(tab, conn, _monkeypatch):
    """„Meldungen einlesen“ und „Jetzt ergänzen…“: Diese Ansicht lädt erst beim Zurückkommen neu."""
    _teilnehmer_anlegen(conn, nachname="Neu", startnummer=None)
    tab.aktualisieren()


def _aus_sicherung(tab, conn, _monkeypatch):
    """Ein früher Gelöschter kommt aus der automatischen Kopie zurück."""
    teilnehmer_id = _teilnehmer_anlegen(conn, nachname="Weide", startnummer=None)
    kopie = teilnehmer_sichern(conn, teilnehmer_id)
    conn.execute("DELETE FROM teilnehmer WHERE id = ?", (teilnehmer_id,))
    conn.commit()
    teilnehmer_wiederherstellen(conn, kopie)
    tab.aktualisieren()


def _veranstaltungsdaten(tab, conn, _monkeypatch):
    conn.execute("UPDATE veranstaltung SET startnummer_bereiche = 'ED1-Flächensuche=50-60'")
    conn.commit()
    tab.aktualisieren()


SPAETER = [_bearbeiten, _anlegen, _bezahlt, _keine_teilnahme, _einlesen, _anderswo_eingelesen, _aus_sicherung,
           _veranstaltungsdaten]


@pytest.mark.parametrize("spaeter", SPAETER, ids=lambda f: f.__name__.strip("_"))
@pytest.mark.parametrize("frueher", ["vergeben", "zuruecksetzen", "tauschen"])
def test_nach_jeder_aenderung_keine_aeltere_ruecknahme(liste, conn, monkeypatch, frueher, spaeter):
    if frueher == "tauschen":
        _markieren(liste, "Ahorn", "Birke")
        liste.tauschen_btn.click()
    else:
        FRUEHER[frueher](liste)
    assert liste.rueckgaengig_btn.isEnabled()
    spaeter(liste, conn, monkeypatch)
    stand = [dict(t) for t in list_teilnehmer(conn)]
    assert not liste.rueckgaengig_btn.isEnabled() and not liste.fuss.rueckgaengig_knopf.isVisible()
    assert "danach" in liste.rueckgaengig_btn.toolTip()
    liste.fuss.rueckgaengig.emit()
    assert [dict(t) for t in list_teilnehmer(conn)] == stand


@pytest.mark.parametrize("spaeter", list(FRUEHER))
@pytest.mark.parametrize("frueher", [*FRUEHER, "tauschen"])
def test_neuer_schritt_ersetzt_den_aelteren(liste, conn, monkeypatch, frueher, spaeter):
    """Beides zurücknehmbar: Zurück geht nur der letzte, danach nichts mehr."""
    if frueher == spaeter:
        pytest.skip("derselbe Schritt")
    rollmeldung_beantworten(monkeypatch, "ja")  # die Frage vor dem Vergeben, wenn ein Löschen endgültig würde
    if frueher == "tauschen":
        _markieren(liste, "Ahorn", "Birke")
        liste.tauschen_btn.click()
    else:
        FRUEHER[frueher](liste)
    dazwischen = sorted((t["id"], t["startnummer"]) for t in list_teilnehmer(conn))
    FRUEHER[spaeter](liste)
    assert sorted((t["id"], t["startnummer"]) for t in list_teilnehmer(conn)) != dazwischen
    liste.rueckgaengig_btn.click()
    assert sorted((t["id"], t["startnummer"]) for t in list_teilnehmer(conn)) == dazwischen
    assert not liste.rueckgaengig_btn.isEnabled()


@pytest.mark.parametrize("feld, wert", [
    ("zeitplan_start", "08:30"), ("ausdrucke", "{}"), ("checkliste", "[]"), ("lr_abrechnung", "[]")])
def test_rueckgaengig_bleibt_ohne_aenderung(liste, conn, feld, wert):
    """Neu laden, ein vermerkter Ausdruck, die Abrechnung oder eine Änderung im Zeitplan sind kein Schritt dieser
    Ansicht."""
    _markieren(liste, "Ahorn", "Birke")
    liste.tauschen_btn.click()
    liste.aktualisieren()
    conn.execute(f"UPDATE veranstaltung SET {feld} = ?", (wert,))
    conn.commit()
    liste.aktualisieren()
    assert liste.rueckgaengig_btn.isEnabled()
    liste.rueckgaengig_btn.click()
    assert _nummern(conn)["Ahorn"] == 1


# --- Ein Löschen bleibt zurücknehmbar, bis ein neuer Schritt es ersetzt (Prüfung 25.12.2026) ------


def _stand_von(conn, nachname) -> dict | None:
    t = next((t for t in list_teilnehmer(conn) if t["nachname"] == nachname), None)
    return teilnehmer_sichern(conn, t["id"]) if t else None


@pytest.mark.parametrize("spaeter", SPAETER, ids=lambda f: f.__name__.strip("_"))
def test_geloeschter_kommt_auch_nach_einer_anderen_aenderung_ganz_zurueck(liste, conn, monkeypatch, spaeter):
    """Ohne Sicherung wäre er sonst nach „Bezahlt“ bei jemand anderem endgültig weg."""
    distel = _stand_von(conn, "Distel")["teilnehmer"]["id"]
    eintragen_ergebnis(conn, distel, "Flächensuche", 50, 30)
    vorher = _stand_von(conn, "Distel")
    _loeschen(liste)
    assert liste.rueckgaengig_btn.text() == "Löschen rückgängig"
    assert "danach" not in liste.rueckgaengig_btn.toolTip()
    spaeter(liste, conn, monkeypatch)
    uebrige = [dict(t) for t in list_teilnehmer(conn)]
    assert liste.loeschung_noch_rueckgaengig()  # so fragt das Programm auch beim Beenden
    assert [t["nachname"] for t in liste.geloeschte_meldungen()] == ["Distel"]
    assert liste.rueckgaengig_btn.isEnabled() and liste.rueckgaengig_btn.text() == "Löschen rückgängig"
    hinweis = liste.rueckgaengig_btn.toolTip()
    assert "Löschen von „Distel“" in hinweis and "Was du danach geändert hast, bleibt." in hinweis
    assert liste.rueckgaengig_btn.width() >= liste.rueckgaengig_btn.sizeHint().width()  # die Aufschrift passt hinein
    liste.rueckgaengig_btn.click()
    assert _stand_von(conn, "Distel") == vorher
    assert [dict(t) for t in list_teilnehmer(conn) if t["nachname"] != "Distel"] == uebrige
    assert not liste.rueckgaengig_btn.isEnabled() and liste.rueckgaengig_btn.text() == "Rückgängig"


@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_strg_z_fragt_vor_dem_zurueckholen_wenn_danach_etwas_anderes_kam(liste, conn, monkeypatch, antwort):
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes, antwort, merke="args")
    _loeschen(liste)
    _bezahlt(liste, conn, monkeypatch)
    liste._rueckgaengig_per_taste()
    assert len(fragen) == 2 and (fragen[1][1], fragen[1][4]) == ("Löschen rückgängig", QMessageBox.No)
    assert fragen[1][2] == ("Diesen gelöschten Teilnehmer zurückholen?\n\nNr. 4: Distel, Kim mit Hund Distel "
                            "(Fläche LK 1)\n\nWas du danach geändert hast, bleibt.")
    assert ("Distel" in _nummern(conn)) == (antwort == QMessageBox.Yes)
    assert liste.loeschung_noch_rueckgaengig() == (antwort == QMessageBox.No)
    assert next(t for t in list_teilnehmer(conn) if t["nachname"] == "Ceder")["bezahlt"]


def test_strg_z_gleich_nach_dem_loeschen_fragt_nicht(liste, conn, monkeypatch):
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    _loeschen(liste)
    liste._rueckgaengig_per_taste()
    assert len(fragen) == 1 and _nummern(conn)["Distel"] == 4


def test_strg_z_fragt_auch_nach_einer_aenderung_in_einem_zweiten_fenster(liste, conn, monkeypatch):
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes)
    _loeschen(liste)
    conn.execute("UPDATE teilnehmer SET bezahlt = 1 WHERE nachname = 'Ceder'")
    conn.commit()  # die Liste hier ist noch alt
    liste._rueckgaengig_per_taste()
    assert len(fragen) == 2 and _nummern(conn)["Distel"] == 4


@pytest.mark.parametrize("fall", ["nummer", "chip", "bereich"])
def test_zurueckholen_wenn_nummer_chip_oder_bereich_inzwischen_anders_vergeben_sind(liste, conn, fall):
    conn.execute("UPDATE teilnehmer SET chip_nr = '276098100000004' WHERE nachname = 'Distel'")
    conn.commit()
    liste.aktualisieren()
    vorher = _stand_von(conn, "Distel")
    _loeschen(liste)
    if fall == "nummer":
        conn.execute("UPDATE teilnehmer SET startnummer = 4 WHERE nachname = 'Erle'")
    elif fall == "chip":
        conn.execute("UPDATE teilnehmer SET chip_nr = '276098100000004' WHERE nachname = 'Erle'")
    else:
        conn.execute("UPDATE veranstaltung SET startnummer_bereiche = 'ED1-Flächensuche=50-60'")
    conn.commit()
    liste.aktualisieren()
    liste.rueckgaengig_btn.click()
    nummer = None if fall == "nummer" else 4
    assert _stand_von(conn, "Distel") == {**vorher, "teilnehmer": {**vorher["teilnehmer"], "startnummer": nummer}}
    ohne = "Ohne Startnummer, weil die Nummer inzwischen vergeben ist: Distel."
    assert (ohne in liste.status_label.text()) == (fall == "nummer")
    assert _nummern(conn)["Erle"] == (4 if fall == "nummer" else None)


@pytest.mark.parametrize("weg", ["zwei_markierte", "dialog"])
@pytest.mark.parametrize("sicherung", ["", "aelter", "aktuell"])
@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_tausch_fragt_bevor_ein_loeschen_endgueltig_wird(liste, conn, monkeypatch, weg, sicherung, antwort):
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: sicherung)
    _loeschen(liste)
    _bezahlt(liste, conn, monkeypatch)
    fragen = rueckfragen_sammeln(monkeypatch, antwort, merke="args")
    if weg == "zwei_markierte":
        _markieren(liste, "Ahorn", "Birke")
    else:
        _dialog_partner(monkeypatch, "Birke")
        _markieren(liste, "Ahorn")
    liste.tauschen_btn.click()
    assert len(fragen) == (weg == "zwei_markierte" or sicherung != "aktuell")
    if fragen:
        assert fragen[0][4] == QMessageBox.No
        assert ("Davor hast du schon gelöscht: Nr. 4: Distel, Kim" in fragen[0][2]) == (sicherung != "aktuell")
        assert ("sie bleibt dann gelöscht." in fragen[0][2]) == (sicherung == "")
        assert ("nur einen älteren Stand" in fragen[0][2]) == (sicherung == "aelter")
    getauscht = not fragen or antwort == QMessageBox.Yes
    assert _nummern(conn)["Ahorn"] == (2 if getauscht else 1)
    assert liste.loeschung_noch_rueckgaengig() == (not getauscht)
    assert liste.rueckgaengig_btn.text() == ("Rückgängig" if getauscht else "Löschen rückgängig")


def _nennt_verlust(text: str, sicherung: str) -> bool:
    """Steht der Gelöschte genau einmal im Text, mit dem Hinweis zum Stand der Sicherung?"""
    schluss = "nur einen älteren Stand" if sicherung == "aelter" else "sie bleibt dann gelöscht."
    return text.count("Davor hast du schon gelöscht: Nr. 4: Distel, Kim") == 1 and schluss in text


@pytest.mark.parametrize("sicherung", ["", "aelter", "aktuell"])
@pytest.mark.parametrize("ja", [True, False])
def test_vergeben_fragt_bevor_ein_loeschen_endgueltig_wird(liste, conn, monkeypatch, sicherung, ja):
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: sicherung)
    _loeschen(liste)
    _bezahlt(liste, conn, monkeypatch)
    gezeigt = rollmeldung_beantworten(monkeypatch, "ja" if ja else "nein")
    _vergeben(liste)
    assert len(gezeigt) == (sicherung != "aktuell")
    if gezeigt:
        assert _nennt_verlust(gezeigt[0][1], sicherung) and gezeigt[0][3] == "nein"
        assert gezeigt[0][1].endswith("Jetzt vergeben?")
    vergeben = ja or not gezeigt
    assert (_nummern(conn)["Erle"] is not None) == vergeben
    assert liste.loeschung_noch_rueckgaengig() == (not vergeben)


@pytest.mark.parametrize("sicherung", ["", "aelter", "aktuell"])
@pytest.mark.parametrize("antwort", [QMessageBox.Yes, QMessageBox.No])
def test_zuruecksetzen_nennt_ein_loeschen_das_endgueltig_wird(liste, conn, monkeypatch, sicherung, antwort):
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: sicherung)
    _loeschen(liste)
    fragen = rueckfragen_sammeln(monkeypatch, antwort, merke="args")
    _zuruecksetzen(liste)
    assert len(fragen) == 1 and fragen[0][4] == QMessageBox.No
    assert _nennt_verlust(fragen[0][2], sicherung) == (sicherung != "aktuell")
    assert liste.loeschung_noch_rueckgaengig() == (antwort == QMessageBox.No)


def test_nach_dem_festlegen_der_bereiche_nennt_die_eine_frage_das_loeschen(liste, conn, monkeypatch):
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: "")
    _loeschen(liste)
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="")
    monkeypatch.setattr(desktop_import_meldungen, "_bereiche_fehlen_melden", lambda *_a: set_veranstaltung(
        conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="ED1-Flächensuche=1-20"))
    gezeigt = rollmeldung_beantworten(monkeypatch, "nein")
    _vergeben(liste)
    assert len(gezeigt) == 1 and _nennt_verlust(gezeigt[0][1], "") and gezeigt[0][3] == "nein"
    assert liste.loeschung_noch_rueckgaengig()


def test_gibt_es_nichts_zu_vergeben_bleibt_das_loeschen_ohne_frage(liste, conn, monkeypatch):
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: "")
    _vergeben(liste)
    _loeschen(liste)
    gezeigt = rollmeldung_beantworten(monkeypatch, "ja")
    _vergeben(liste)
    assert not gezeigt and liste.loeschung_noch_rueckgaengig()


@pytest.mark.parametrize("weg", ["csv", "ergaenzen", "anderer_termin"])
@pytest.mark.parametrize("wahl", ["vergeben", "ok"])
def test_vergeben_nach_dem_einlesen_nennt_das_loeschen_nur_in_der_meldung(
        liste, conn, tmp_path, monkeypatch, weg, wahl):
    _echt_anbieten(monkeypatch)
    monkeypatch.setattr(liste, "_in_sicherung", lambda _s: "")
    _loeschen(liste)
    if weg == "anderer_termin":
        quelle = init_db(str(tmp_path / "quelle.sqlite"))
        ids = [_teilnehmer_anlegen(quelle, nachname="Weide", rufname_hund="Fee", startnummer=None)]
        monkeypatch.setattr("desktop_teilnehmer.TerminImportDialog", _import_dialog_attrappe(quelle, ids))
        gezeigt = rollmeldung_beantworten(monkeypatch, wahl)
        liste._aus_anderem_termin_importieren()
    else:
        neu = _teilnehmer_anlegen(conn, nachname="Weide", rufname_hund="Fee", startnummer=None)
        ergebnis = CsvImportErgebnis(importiert=0 if weg == "ergaenzen" else 1, fehler=[], gelesen=1)
        ergaenzen = None
        if weg == "ergaenzen":
            monkeypatch.setattr(desktop_import_meldungen, "_ohne_pruefung_zeilen", lambda a: [str(x) for x in a])
            ergebnis.ohne_pruefung = ["a"]
            ergaenzen = lambda _offene: ([], [neu])  # noqa: E731
        gezeigt = rollmeldung_beantworten(monkeypatch, *(["ergaenzen", wahl] if ergaenzen else [wahl]))
        liste._nach_vergabe(desktop_import_meldungen._import_ergebnis_melden(
            liste, ergebnis, ergaenzen=ergaenzen, vorher_ohne=set()))
    assert len(gezeigt) == (2 if weg == "ergaenzen" else 1)  # keine zweite Frage nach „Startnummern vergeben…“
    assert _nennt_verlust(gezeigt[-1][1], "") and "nach dem Vergeben nicht mehr" in gezeigt[-1][1]
    assert gezeigt[-1][3] == "ok"
    assert (_nummern(conn)["Weide"] is not None) == (wahl == "vergeben")
    assert liste.loeschung_noch_rueckgaengig() == (wahl == "ok")


def test_scheitert_das_zurueckholen_geht_es_noch_einmal(liste, conn, monkeypatch):
    """Eine kurz gesperrte Datei ließ das Gelöschte sonst verschwinden."""
    import desktop_teilnehmer

    _markieren(liste, "Ceder", "Distel")
    liste.loeschen_btn.click()
    echt, aufrufe = desktop_teilnehmer.teilnehmer_wiederherstellen, []

    def _gesperrt(c, sicherung, **_k):
        aufrufe.append(1)
        if len(aufrufe) == 2:
            raise sqlite3.OperationalError("database is locked")
        return echt(c, sicherung)

    monkeypatch.setattr(desktop_teilnehmer, "teilnehmer_wiederherstellen", _gesperrt)
    monkeypatch.setattr(desktop_teilnehmer, "_db_fehler_anzeigen", lambda *_a: None)
    liste.rueckgaengig_btn.click()
    offen = [t["nachname"] for t in liste.geloeschte_meldungen()]
    assert len(offen) == 1 and offen[0] not in _nummern(conn)
    liste.rueckgaengig_btn.click()
    assert {"Ceder": 3, "Distel": 4}.items() <= _nummern(conn).items()


def test_datei_kurz_gesperrt_nach_dem_loeschen_verliert_nichts(liste, conn, monkeypatch):
    """Scheitert gleich nach dem Löschen das Lesen, bleibt die Rücknahme trotzdem gemerkt."""
    def _gesperrt():
        raise sqlite3.OperationalError("database is locked")

    with monkeypatch.context() as m:
        m.setattr(liste, "_stand", _gesperrt)
        liste._loeschen_merken([_stand_von(conn, "Distel")])
    conn.execute("DELETE FROM teilnehmer WHERE nachname = 'Distel'")
    conn.commit()
    liste.aktualisieren()
    assert liste.loeschung_noch_rueckgaengig()
    liste.rueckgaengig_btn.click()
    assert _nummern(conn)["Distel"] == 4


def _lesen_gesperrt():
    raise sqlite3.OperationalError("database is locked")


@pytest.mark.parametrize("taste", [False, True])
def test_rueckgaengig_bei_gesperrter_datei_meldet_es_und_geht_danach(liste, conn, monkeypatch, taste):
    import desktop_teilnehmer

    _loeschen(liste)
    gemeldet = []
    ausloesen = liste._rueckgaengig_per_taste if taste else liste._rueckgaengig_per_klick
    with monkeypatch.context() as m:
        m.setattr(liste, "_stand", _lesen_gesperrt)
        m.setattr(desktop_teilnehmer, "_db_fehler_anzeigen", lambda *a: gemeldet.append(a[2]))
        ausloesen()
    assert gemeldet == ["Das ließ sich nicht rückgängig machen."] and "Distel" not in _nummern(conn)
    ausloesen()
    assert _nummern(conn)["Distel"] == 4


def test_datei_kurz_gesperrt_nach_dem_tauschen_nennt_den_wahren_grund(liste, monkeypatch):
    with monkeypatch.context() as m:
        m.setattr(liste, "_stand", _lesen_gesperrt)
        liste._rueckgaengig_merken("Tauschen der Startnummern", lambda: "")
    liste.aktualisieren()
    assert not liste.rueckgaengig_btn.isEnabled()
    assert "kurz gesperrt" in liste.rueckgaengig_btn.toolTip() and "geändert" not in liste._rueckgaengig.grund()


def test_strg_z_fragt_auch_wenn_nach_einem_lesefehler_einer_schon_zurueck_ist(liste, conn, monkeypatch):
    stand = {n: _stand_von(conn, n) for n in ("Ceder", "Distel")}
    _markieren(liste, "Ceder", "Distel")
    liste.loeschen_btn.click()
    with monkeypatch.context() as m:
        m.setattr(liste, "_stand", _lesen_gesperrt)
        liste._loeschen_merken(list(stand.values()))
    teilnehmer_wiederherstellen(conn, stand["Ceder"])
    liste.aktualisieren()
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.No, merke="args")
    liste._rueckgaengig_per_taste()
    assert len(fragen) == 1 and "Distel" in fragen[0][2] and "Distel" not in _nummern(conn)


def test_kopie_ohne_neuere_leere_spalte_hat_den_gleichen_stand():
    from desktop_teilnehmer import _gleicher_stand

    hier = {"teilnehmer": {"id": 1, "neu": None}, "ergebnis": {"punkte": 50, "neu": 0}}
    kopie = {"teilnehmer": {"id": 1}, "ergebnis": {"punkte": 50}}
    assert _gleicher_stand(kopie, hier) and _gleicher_stand(hier, hier)
    assert not _gleicher_stand(kopie, {**hier, "ergebnis": {"punkte": 50, "neu": 2}})
    assert not _gleicher_stand(kopie, {**hier, "ergebnis": {"punkte": 51, "neu": 0}})
    assert not _gleicher_stand({**kopie, "ergebnis": None}, hier) and not _gleicher_stand(None, hier)


@pytest.mark.parametrize("frueher", ["vergeben", "zuruecksetzen", "tauschen"])
def test_klick_nimmt_nach_einer_aenderung_im_zweiten_fenster_nichts_zurueck(liste, conn, frueher):
    if frueher == "tauschen":
        _markieren(liste, "Ahorn", "Birke")
        liste.tauschen_btn.click()
    else:
        FRUEHER[frueher](liste)
    conn.execute("UPDATE teilnehmer SET bezahlt = 1 WHERE nachname = 'Ceder'")
    conn.commit()  # die Liste hier ist noch alt, der Knopf noch frei
    stand = _nummern(conn)
    liste.rueckgaengig_btn.click()
    assert _nummern(conn) == stand and "danach etwas anderes geändert" in liste.status_label.text()


@pytest.mark.parametrize("fall", ["aelter_nein", "aelter_ja", "gleich"])
def test_aus_sicherung_holen_fragt_bei_aelterem_stand(liste, conn, tmp_path, monkeypatch, fall):
    """„Löschen rückgängig“ hätte noch die Punkte, die Kopie nicht: Vorher waren sie ohne Hinweis weg."""
    quelle = init_db(str(tmp_path / "kopie.sqlite"))
    distel = _stand_von(conn, "Distel")
    teilnehmer_wiederherstellen(quelle, distel)
    if fall != "gleich":
        eintragen_ergebnis(conn, distel["teilnehmer"]["id"], "Flächensuche", 50, 30)
    zuletzt = _stand_von(conn, "Distel")
    _loeschen(liste)
    attrappe = _import_dialog_attrappe(quelle, [distel["teilnehmer"]["id"]])
    monkeypatch.setattr("desktop_teilnehmer.SicherungTeilnehmerDialog", lambda *_a, **_k: attrappe(None, None))
    fragen = rueckfragen_sammeln(monkeypatch, QMessageBox.Yes if fall == "aelter_ja" else QMessageBox.No, merke="args")
    liste._aus_sicherung_holen()
    assert len(fragen) == (fall != "gleich")
    if fragen:
        assert fragen[0][4] == QMessageBox.No and "Nr. 4: Distel, Kim" in fragen[0][2]
    if fall == "aelter_nein":
        assert "Distel" not in _nummern(conn) and liste.loeschung_noch_rueckgaengig()
        liste.rueckgaengig_btn.click()
        assert _stand_von(conn, "Distel") == zuletzt
    else:
        assert _stand_von(conn, "Distel") == distel and not liste.loeschung_noch_rueckgaengig()


def _ungesehener_bericht(conn) -> int:
    from db_web_basis import bericht_merken
    distel = next(t["id"] for t in list_teilnehmer(conn) if t["nachname"] == "Distel")
    bericht_merken(conn, distel, {"aktualisiert": ["1"], "ersetzt": ["Nr. 4 Distel – Flächensuche: 40/20 → 47/36"]})
    conn.commit()
    return distel


def test_rueckgaengig_vor_dem_ersten_blick_auf_den_bericht(liste, conn):
    """Das Holen brach vor dem Bericht ab: Löschen und „Rückgängig“ nehmen ihn weg und bringen ihn zurück."""
    from db import offener_bericht
    _ungesehener_bericht(conn)
    vorher = str(offener_bericht(conn).abschnitte())
    assert "40/20" in vorher
    _loeschen(liste)
    assert "Distel" not in _nummern(conn) and offener_bericht(conn) is None
    liste.rueckgaengig_btn.click()
    assert _nummern(conn)["Distel"] == 4 and str(offener_bericht(conn).abschnitte()) == vorher


def test_aus_sicherung_holen_bringt_keinen_alten_bericht_mit(liste, conn, tmp_path, monkeypatch):
    from db import berichte_vergessen, offener_bericht
    distel = _ungesehener_bericht(conn)
    quelle = init_db(str(tmp_path / "kopie.sqlite"))
    conn.backup(quelle)
    berichte_vergessen(conn)  # war inzwischen zu sehen
    _loeschen(liste)
    attrappe = _import_dialog_attrappe(quelle, [distel])
    monkeypatch.setattr("desktop_teilnehmer.SicherungTeilnehmerDialog", lambda *_a, **_k: attrappe(None, None))
    liste._aus_sicherung_holen()
    assert _nummern(conn)["Distel"] == 4 and offener_bericht(conn) is None


@pytest.mark.parametrize("fokus", ["tabelle", "filter_name"])
def test_strg_z_nennt_den_grund_wenn_nichts_zurueckgeht(qtbot, liste, conn, monkeypatch, fokus):
    """Vorher geschah nichts; der Grund stand nur im Hinweis am grauen Knopf."""
    liste.activateWindow()
    qtbot.waitUntil(liste.isActiveWindow)
    _markieren(liste, "Ahorn", "Birke")
    liste.tauschen_btn.click()
    _bezahlt(liste, conn, monkeypatch)
    stand = _nummern(conn)
    getattr(liste, fokus).setFocus()
    qtbot.keyClick(getattr(liste, fokus), Qt.Key_Z, Qt.ControlModifier)
    assert liste.status_label.text() == ("Das Tauschen von Nr. 1 und 2 lässt sich nicht mehr zurücknehmen, weil danach "
                                         "etwas anderes geändert wurde.")
    assert liste.status_label.isVisible() and not liste.fuss.rueckgaengig_knopf.isVisible()
    assert _nummern(conn) == stand


def test_strg_z_ohne_schritt_sagt_dass_nichts_zurueckgeht(liste):
    liste._rueckgaengig_per_taste()
    assert liste.status_label.text() == "Nichts zum Rückgängigmachen."


# --- S2, H9, G8: Bereiche und schon vergebene Nummern --------------------------------------------


def _veranstaltungsdialog(qtbot, **kwargs):
    dialog = VeranstaltungsDialog(
        vorbelegung={"verein": "HSV", "datum": "2026-11-14", "pruefungen": "DK1,ED1-Trümmerfeld"}, bearbeiten=True, **kwargs)
    qtbot.addWidget(dialog)
    return dialog


def _bereich(dialog, kuerzel):
    _beschriftung, von, bis = dialog.bereich_felder[kuerzel]
    return von.text(), bis.text()


@pytest.mark.parametrize("antwort", ["uebernehmen", "abbrechen"])
def test_automatische_bereiche_zeigen_erst_was_herauskommt(qtbot, monkeypatch, antwort):
    dialog = _veranstaltungsdialog(qtbot, nummern=[("ED1-Trümmerfeld", 4)])
    dialog.show()
    gezeigt = rollmeldung_beantworten(monkeypatch, antwort)
    dialog.automatisch_btn.click()
    ((titel, text, knoepfe, vorgabe),) = gezeigt
    assert (titel, knoepfe, vorgabe) == (
        "Bereiche automatisch festlegen", ["abbrechen", "uebernehmen"], "uebernehmen")
    von, bis = _bereich(dialog, "ED1-Trümmerfeld")
    if antwort == "abbrechen":
        assert (von, bis) == ("", "")
        return
    assert f"Trümmer LK 1: {von} bis {bis}" in text
    assert "Jede Prüfung hat ihren eigenen Nummernblock, deshalb springen die Nummern." in text
    assert text.index("Trümmer LK 1 hat") < text.index("So werden die Startnummern aufgeteilt")  # ohne Rollen zu sehen
    assert f"passt nicht zu ihrer Prüfung und bleibt trotzdem so: Nr. 4 (Trümmer LK 1 hat {von} bis {bis})." in text


def test_vorschau_ohne_unpassende_nummern_nennt_keine(qtbot, monkeypatch):
    dialog = _veranstaltungsdialog(qtbot, nummern=[("DK1", 1)])
    gezeigt = rollmeldung_beantworten(monkeypatch, "uebernehmen")
    dialog.automatisch_btn.click()
    assert "schon vergebene" not in gezeigt[0][1]


@pytest.mark.parametrize("ja", [True, False])
def test_vergeben_warnt_vorher_vor_unpassenden_alten_nummern(liste, conn, monkeypatch, ja):
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="ED1-Flächensuche=61-80")
    gezeigt = rollmeldung_beantworten(monkeypatch, "ja" if ja else "nein")
    liste._fehlende_startnummern_vergeben()
    ((_titel, text, _knoepfe, vorgabe),) = gezeigt
    assert vorgabe == "ja"
    assert "Fläche LK 1: 61\n" in text
    assert ("4 schon vergebene Nummern passen nicht zu ihrer Prüfung und bleiben trotzdem so, z. B. Nr. 1 "
            "(Fläche LK 1 hat 61 bis 80)") in text
    assert _nummern(conn) == {"Ahorn": 1, "Birke": 2, "Ceder": 3, "Distel": 4, "Erle": 61 if ja else None}


def test_vergeben_fragt_nicht_wenn_alles_passt(liste, conn, monkeypatch):
    monkeypatch.setattr("desktop_dialoge_basis.RollMeldung.exec", lambda _m: pytest.fail("unnötige Rückfrage"))
    liste._fehlende_startnummern_vergeben()
    assert _nummern(conn)["Erle"] == 5


def test_vorschau_nennt_genau_die_vergebenen_nummern(liste, conn):
    """Die Vorschau rechnet selbst; sie darf nie etwas anderes versprechen als die Vergabe."""
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14",
                      startnummer_bereiche="ED1-Flächensuche=3-7,ED1-Trümmerfeld=10-11")
    for nr in range(4):
        _teilnehmer_anlegen(conn, nachname=f"F{nr}", startnummer=None)
        _teilnehmer_anlegen(conn, nachname=f"T{nr}", startnummer=None, disziplin="Trümmerfeld")
    vorher = _nummern(conn)
    versprochen = desktop_startnummern.neue_nummern(conn)
    fehlende_startnummern_vergeben(conn)
    neu: dict = {}
    for t in list_teilnehmer(conn):
        if vorher[t["nachname"]] is None and t["startnummer"] is not None:
            neu.setdefault(f"ED1-{t['disziplin']}", []).append(t["startnummer"])
    assert versprochen == {k: sorted(v) for k, v in neu.items()} == {
        "ED1-Flächensuche": [5, 6, 7], "ED1-Trümmerfeld": [10, 11]}


# --- G3: „Startnummern-Bereiche festlegen…“ zeigt Überschrift und Knopf --------------------------


@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_bereiche_zeigen_ueberschrift_und_automatik_knopf(qtbot, darstellung_speicher, stufe):
    darstellung_speicher["schrift"] = stufe
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    dialog = _veranstaltungsdialog(qtbot)
    dialog.bereiche_zeigen()
    dialog.resize(900, 640)
    dialog.show()
    qtbot.wait(50)
    sicht = dialog._inhalt_scroll.viewport()
    oben = dialog.gruppe_bereiche.mapTo(sicht, QPoint(0, 0)).y()
    knopf = QRect(dialog.automatisch_btn.mapTo(sicht, QPoint(0, 0)), dialog.automatisch_btn.size())
    assert 0 <= oben <= 10 and sicht.rect().contains(knopf)  # auch die ersten Felder sind zu sehen
    assert dialog.focusWidget() is dialog.automatisch_btn


# --- G6: eine Meldung nach dem Einlesen ----------------------------------------------------------


def test_einlesen_fragt_in_derselben_meldung_nach_startnummern(liste, conn, monkeypatch):
    monkeypatch.setattr(desktop_import_meldungen, "_startnummern_nach_import_anbieten", ECHTES_ANGEBOT)
    gezeigt = rollmeldung_beantworten(monkeypatch, "vergeben")
    vergabe = desktop_import_meldungen._import_ergebnis_melden(
        liste, CsvImportErgebnis(importiert=1, fehler=[], gelesen=1), vorher_ohne=set())
    ((titel, text, knoepfe, vorgabe),) = gezeigt
    assert (titel, knoepfe[-2:], vorgabe) == ("Import abgeschlossen", ["ok", "vergeben"], "vergeben")
    assert "1 Start hat noch keine Startnummer. Jetzt vergeben?" in text
    assert vergabe is not None and _nummern(conn)["Erle"] == 5


def test_nach_dem_ergaenzen_nur_eine_frage_nach_startnummern(liste, conn, monkeypatch):
    monkeypatch.setattr(desktop_import_meldungen, "_startnummern_nach_import_anbieten", ECHTES_ANGEBOT)
    monkeypatch.setattr(desktop_import_meldungen, "_ohne_pruefung_zeilen", lambda anmeldungen: [str(a) for a in anmeldungen])
    ergebnis = CsvImportErgebnis(importiert=0, fehler=[], gelesen=3)
    ergebnis.ohne_pruefung = ["a", "b", "c"]
    gezeigt = rollmeldung_beantworten(monkeypatch, "ergaenzen", "vergeben")
    desktop_import_meldungen._import_ergebnis_melden(
        liste, ergebnis, ergaenzen=lambda offene: (offene[2:], [1, 2]), vorher_ohne=set())
    assert [t for _titel, t, _k, _v in gezeigt if "keine Startnummer" in t] == [gezeigt[1][1]]
    assert len(gezeigt) == 2 and "2 von 3 Anmeldungen ergänzt." in gezeigt[1][1]
    assert _nummern(conn)["Erle"] == 5


@pytest.mark.parametrize("antwort", ["ok", "kopieren"])
def test_ohne_angebot_nennt_die_meldung_die_fehlenden_nummern(liste, monkeypatch, antwort):
    """Formulare ohne Prüfung: Wer nicht ergänzt, bekommt die Frage nach den Nummern nicht zu sehen."""
    monkeypatch.setattr(desktop_import_meldungen, "_startnummern_nach_import_anbieten", ECHTES_ANGEBOT)
    monkeypatch.setattr(desktop_import_meldungen, "_ohne_pruefung_zeilen", lambda anmeldungen: [str(a) for a in anmeldungen])
    ergebnis = CsvImportErgebnis(importiert=1, fehler=[], gelesen=2)
    ergebnis.ohne_pruefung = ["a"]
    gezeigt = rollmeldung_beantworten(monkeypatch, antwort)
    desktop_import_meldungen._import_ergebnis_melden(liste, ergebnis, ergaenzen=lambda _o: ([], []), vorher_ohne=set())
    ((_titel, text, _knoepfe, _vorgabe),) = gezeigt
    assert text.endswith("Startnummern:\n1 Start hat noch keine Startnummer. Du vergibst sie unter „Teilnehmer“ mit "
                         "„Fehlende Startnummern vergeben…“.")


def test_frage_nach_startnummern_nennt_den_spaeteren_weg(liste, conn):
    assert ECHTES_ANGEBOT(liste, conn, set()) == (
        "1 Start hat noch keine Startnummer. Jetzt vergeben? Schon vergebene Nummern bleiben, wie sie sind. Später "
        "vergibst du die fehlenden unter „Teilnehmer“ mit „Fehlende Startnummern vergeben…“.")


def _echt_anbieten(monkeypatch):
    ueberall_ersetzen(monkeypatch, "_startnummern_nach_import_anbieten", ECHTES_ANGEBOT)


def test_nach_dem_ergaenzen_ist_bei_doppelmeldung_spaeter_vorgewaehlt(liste, conn, monkeypatch):
    _echt_anbieten(monkeypatch)
    monkeypatch.setattr(desktop_import_meldungen, "_ohne_pruefung_zeilen", lambda anmeldungen: [str(a) for a in anmeldungen])
    ergebnis = CsvImportErgebnis(importiert=0, fehler=[], gelesen=1)
    ergebnis.ohne_pruefung = ["a"]

    def ergaenzen(_offene):
        return [], [_teilnehmer_anlegen(conn, nachname="Ahorn", vorname="Kim", rufname_hund="Hund Ahorn", startnummer=None)]

    gezeigt = rollmeldung_beantworten(monkeypatch, "ergaenzen", "ok")
    desktop_import_meldungen._import_ergebnis_melden(liste, ergebnis, ergaenzen=ergaenzen, vorher_ohne=set())
    assert len(gezeigt) == 2 and gezeigt[1][3] == "ok" and "Kläre zuerst" in gezeigt[1][1]
    # Ist die Doppelmeldung schon eingelesen, sagt es auch die Meldung ohne Angebot.
    ergebnis = CsvImportErgebnis(importiert=1, fehler=[], gelesen=2)
    ergebnis.ohne_pruefung = ["a"]
    gezeigt = rollmeldung_beantworten(monkeypatch, "ok")
    desktop_import_meldungen._import_ergebnis_melden(liste, ergebnis, ergaenzen=ergaenzen, vorher_ohne=set())
    assert "Startnummer. Kläre zuerst" in gezeigt[0][1]


@pytest.mark.parametrize("doppelt", [True, False])
def test_import_aus_anderem_termin_vergeben_und_zuruecknehmen(liste, conn, tmp_path, monkeypatch, doppelt):
    """Vorgabe „Später“ bei schon Gemeldeten; die Vergabe danach nimmt „Rückgängig“ zurück."""
    _echt_anbieten(monkeypatch)
    quelle = init_db(str(tmp_path / "quelle.sqlite"))
    name = "Ahorn" if doppelt else "Weide"
    ids = [_teilnehmer_anlegen(quelle, nachname=name, vorname="Kim", rufname_hund=f"Hund {name}", startnummer=None)]
    monkeypatch.setattr("desktop_teilnehmer.TerminImportDialog", _import_dialog_attrappe(quelle, ids))
    gezeigt = rollmeldung_beantworten(monkeypatch, "vergeben")
    vorher = sorted((t["id"], t["startnummer"]) for t in list_teilnehmer(conn))
    liste._aus_anderem_termin_importieren()
    assert gezeigt[0][3] == ("ok" if doppelt else "vergeben")
    assert all(t["startnummer"] for t in list_teilnehmer(conn))
    assert "Vergeben von 2 Startnummern" in liste.rueckgaengig_btn.toolTip()
    liste.rueckgaengig_btn.click()
    danach = sorted((t["id"], t["startnummer"]) for t in list_teilnehmer(conn))
    assert danach[:-1] == vorher and danach[-1][1] is None


@pytest.mark.parametrize("weg", ["csv", "formular", "oma"])
def test_einlesen_ohne_neue_starts_ohne_nummer_fragt_nicht(qtbot, liste, conn, tmp_path, monkeypatch, weg):
    """„Erle“ hatte schon vor dem Einlesen keine Nummer: Dafür bietet die Meldung nichts an."""
    import desktop_formular

    _echt_anbieten(monkeypatch)

    def _import(c, *_a):
        _teilnehmer_anlegen(c, nachname="Weide", rufname_hund="Fee", startnummer=9)
        return CsvImportErgebnis(importiert=1, fehler=["Zeile 3: kaputt"], gelesen=2)

    monkeypatch.setattr("app.QFileDialog.getOpenFileName", lambda *a, **k: (str(tmp_path / "x.csv"), ""))
    monkeypatch.setattr("app.QFileDialog.getOpenFileNames", lambda *a, **k: ([str(tmp_path / "x.pdf")], ""))
    monkeypatch.setattr(desktop_import_meldungen, "importiere_teilnehmer_aus_csv", _import)
    monkeypatch.setattr(desktop_formular, "importiere_anmeldeformular_pdf", _import)
    monkeypatch.setattr(desktop_formular, "importiere_teilnehmer_aus_oma", _import)
    gezeigt = rollmeldung_beantworten(monkeypatch, "ok")
    if weg == "csv":
        liste._teilnehmerliste_importieren()
    else:
        ansicht = FormularImportTab(conn)
        qtbot.addWidget(ansicht)
        ansicht._anmeldeformulare_importieren() if weg == "formular" else ansicht._oma_importieren()
    ((_titel, text, knoepfe, _vorgabe),) = gezeigt
    assert "keine Startnummer" not in text and "vergeben" not in knoepfe


# --- Reicht ein Bereich nicht, steht das vor dem Vergeben -----------------------------------------


def test_vorschau_nennt_starts_die_leer_ausgehen(conn):
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="ED1-Flächensuche=1-2,DK1=5-9")
    for nr in range(4):
        _teilnehmer_anlegen(conn, nachname=f"F{nr}", startnummer=None)
    _teilnehmer_anlegen(conn, nachname="T", startnummer=None, disziplin="Trümmerfeld")
    text = desktop_startnummern.vergabe_vorschau(conn)
    assert ("Fläche LK 1: 1, 2\n\n3 Starts bekommen keine Nummer:\n") in text
    assert "Fläche LK 1: 2, der Bereich reicht nicht" in text and "Trümmer LK 1: 1, kein Bereich" in text
    leer = fehlende_startnummern_vergeben(conn)
    assert (len(leer.bereich_voll), len(leer.ohne_bereich)) == (2, 1)
    set_veranstaltung(conn, verein="HSV", datum="2026-11-14", startnummer_bereiche="ED1-Flächensuche=1-4,ED1-Trümmerfeld=6-6")
    assert "keine Nummer" not in desktop_startnummern.vergabe_vorschau(conn)


# --- Wird es eng, gibt erst der Verein nach, dann der Name ----------------------------------------


def test_erst_wird_der_verein_schmaler_dann_der_name(qtbot):
    from desktop_teilnehmer import _SpaltenGebenNach

    tabelle = QTableWidget(1, 3)
    qtbot.addWidget(tabelle)
    tabelle.horizontalHeader().setStretchLastSection(True)
    tabelle.verticalHeader().hide()
    tabelle.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    tabelle.setFrameShape(QTableWidget.NoFrame)
    tabelle.show()
    tabelle.setColumnWidth(0, 200)  # Name
    tabelle.setColumnWidth(1, 200)  # Verein
    nachgeben = _SpaltenGebenNach(tabelle, 1, 0)
    breiten = []
    for breite in (620, 540, 400):
        tabelle.resize(breite, 100)
        tabelle.setColumnWidth(0, 200)
        tabelle.setColumnWidth(1, 200)
        nachgeben.neu_messen(200, {0: 100, 1: 100})
        breiten.append((tabelle.columnWidth(0), tabelle.columnWidth(1)))
    assert breiten[0] == (200, 200) and breiten[2] == (100, 100)
    assert breiten[1][0] == 200 and 100 < breiten[1][1] < 200


def test_in_der_liste_gibt_der_verein_zuerst_nach(liste):
    spalten = liste._nachgiebige_spalten._spalten
    assert [liste.tabelle.horizontalHeaderItem(s).text() for s in spalten] == ["Verein", "Name"]


# --- Nach einer Prüfmeldung steht der Cursor im beanstandeten Feld --------------------------------


def _leer(feld):
    return lambda d: getattr(d, feld).clear()


def _nummer(nummer):
    def setzen(dialog):
        dialog.startnummer_unbekannt.setChecked(False)
        dialog.startnummer.setText(str(nummer)) if hasattr(dialog.startnummer, "setText") else (
            dialog.startnummer.setValue(nummer))
    return setzen


def _doppelt_zugeordnet(dialog):
    dialog.art.setCurrentText("DK")
    for text, disziplin in ((dialog.gegenstand_1, dialog.gegenstand_1_disziplin),
                            (dialog.gegenstand_2, dialog.gegenstand_2_disziplin)):
        text.setText("Socke")
        disziplin.setCurrentText("Trümmerfeld")


def _dreikampf(dialog):
    dialog.art.setCurrentText("DK")


PRUEFUNGEN = {
    "nachname": ({}, _leer("nachname"), "nachname"),
    "vorname": ({}, _leer("vorname"), "vorname"),
    "hund": ({}, _leer("rufname_hund"), "rufname_hund"),
    "pruefung": ({"anmeldung": AnmeldungOhnePruefung(
        "a.pdf", NeuerTeilnehmer(nachname="Muster", vorname="Max", rufname_hund="Bello", art="ED", stufe=1,
                                 disziplin="Flächensuche"), {}, "Bello"),
        "angebotene": {"ED1-Flächensuche"}}, lambda d: None, "pruefung_auswahl"),
    "wurftag": ({}, lambda d: d.wurftag.setText("irgendwann"), "wurftag"),
    "nummer_vergeben": ({"vergebene_nummern": {5}}, _nummer(5), "startnummer"),
    "nummer_ausserhalb": ({"bereiche": {"DK1": (1, 4), "ED1-Trümmerfeld": (1, 4), "ED1-Flächensuche": (1, 4)}},
                          _nummer(9), "startnummer"),
    "nicht_angeboten": ({"angebotene": {"ED3-Flächensuche"}}, _dreikampf, "stufe|pruefung_auswahl"),
    "doppelt_zugeordnet": ({}, _doppelt_zugeordnet, "gegenstand_2_disziplin"),
    "zwei_bei_einzeldisziplin": ({}, lambda d: (d.art.setCurrentText("ED"), d.gegenstand_1.setText("Schlüssel, Socke")),
                                 "gegenstand_1"),
}


@pytest.mark.parametrize("fall", PRUEFUNGEN)
def test_nach_einer_pruefmeldung_kommt_getipptes_im_feld_an(qtbot, fall):
    kwargs, vorbereiten, erwartet = PRUEFUNGEN[fall]
    dialog = TeilnehmerDialog(**{"vergebene_nummern": set(), **kwargs})
    qtbot.addWidget(dialog)
    dialog.show()
    dialog.activateWindow()
    qtbot.waitUntil(dialog.isActiveWindow)
    for feld, text in (("nachname", "Muster"), ("vorname", "Max"), ("rufname_hund", "Bello")):
        getattr(dialog, feld).setText(text)
    vorbereiten(dialog)
    dialog.verein.setFocus()
    gezeigt = []

    def schliessen():
        box = QApplication.activeModalWidget()
        if not isinstance(box, QMessageBox):
            return
        gezeigt.append(box.windowTitle())
        (box.defaultButton() or box.buttons()[0]).click()

    uhr = QTimer(interval=20)
    uhr.timeout.connect(schliessen)
    uhr.start()
    dialog._pruefen_und_akzeptieren()
    uhr.stop()
    assert len(gezeigt) == 1
    dialog.activateWindow()  # das macht sonst Windows, „offscreen“ lässt danach kein Fenster aktiv
    qtbot.waitUntil(dialog.isActiveWindow)
    ziel = QApplication.focusWidget()
    moeglich = [getattr(dialog, n) for n in erwartet.split("|")]
    assert any(ziel is f or f.isAncestorOf(ziel) for f in moeglich) and ziel.isVisible(), (gezeigt, ziel)
    if isinstance(ziel, QLineEdit):
        ziel.selectAll()
        qtbot.keyClicks(ziel, "7")
        assert ziel.text() == "7"


# --- S8: „Kompakte Zeilen“ in der Teilnehmerliste ------------------------------------------------


def _kompakt_eintrag(tab):
    menue = tab.kopf.mehr.menu()
    menue.aboutToShow.emit()
    return next(a for a in menue.actions() if a.text() == "Kompakte Zeilen")


def test_kompakte_zeilen_unter_weitere_aktionen(qtbot, liste, darstellung_speicher):
    einstellungen = EinstellungenAnsicht()
    qtbot.addWidget(einstellungen)
    normal = liste.tabelle.rowHeight(0)
    eintrag = _kompakt_eintrag(liste)
    assert eintrag.isCheckable() and not eintrag.isChecked()
    eintrag.trigger()
    assert darstellung_speicher["zeilen"] == "kompakt" and liste.tabelle.rowHeight(0) < normal
    assert einstellungen.zeilen_knoepfe["kompakt"].isChecked() and _kompakt_eintrag(liste).isChecked()
    einstellungen.zeilen_knoepfe["normal"].click()
    assert liste.tabelle.rowHeight(0) == normal and not _kompakt_eintrag(liste).isChecked()
    _kompakt_eintrag(liste).trigger()
    _kompakt_eintrag(liste).trigger()
    assert darstellung_speicher["zeilen"] == "normal" and liste.tabelle.rowHeight(0) == normal


# --- G9: Anmerkungen ganz zu lesen ---------------------------------------------------------------


def _hinweis(tabelle, zeile, spalte) -> str:
    """Was beim Darüberfahren erscheint."""
    index = tabelle.model().index(zeile, spalte)
    option = QStyleOptionViewItem()
    tabelle.initViewItemOption(option)
    punkt = tabelle.visualRect(index).center()
    QToolTip.hideText()
    tabelle.itemDelegate().helpEvent(
        QHelpEvent(QEvent.ToolTip, punkt, tabelle.viewport().mapToGlobal(punkt)), tabelle, option, index)
    return QToolTip.text()


def test_gekuerzte_anmerkung_steht_ganz_im_hinweis_und_in_der_fussleiste(qtbot, liste, conn):
    tid = _teilnehmer_anlegen(conn, nachname="Fichte", startnummer=9, chip_nr=None, gegenstand_1=None)
    setze_keine_teilnahme(conn, tid, True)
    _teilnehmer_anlegen(conn, nachname="Ginster", startnummer=10, chip_nr=None, gegenstand_1=None)
    liste.aktualisieren()
    for name in ("Fichte", "Ginster"):
        zeile = _zeile(liste, name)
        text = liste.tabelle.item(zeile, 7).text()
        assert text
        liste.tabelle.horizontalHeader().setStretchLastSection(False)
        liste.tabelle.setColumnWidth(7, 60)
        assert text in _hinweis(liste.tabelle, zeile, 7).replace("<br>", "\n")
        _markieren(liste, name)
        assert liste.fuss.text_label.text().endswith(f" · {text}")


def test_gekuerzter_text_wird_nie_als_html_gedeutet(liste):
    item = liste.tabelle.item(0, 7)
    item.setText("<b>x</b> " * 20)
    item.setToolTip("a < b")
    hinweis = _hinweis(liste.tabelle, 0, 7)
    assert "&lt;b&gt;x" in hinweis and "a &lt; b" in hinweis and "<b>" not in hinweis
