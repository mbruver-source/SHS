"""GUI-Tests: Ansichtswechsel lädt verborgene Reiter erst beim Anzeigen, Kopfbalken ohne zweites Einlesen
(Lasttest 16.12.2026, L3 Vorschläge 1 und 2, Marco 16.12.2026), dazu zwei kleine Punkte aus app.py
(A8: Vorlagen beim neuen Termin; stilles Mitspeichern beim Beenden ohne DQ-Fenster).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QApplication, QDialog, QWidget

import app
import desktop_start
import desktop_teilnehmer
from app import HauptFenster, StartDialog, kopf_zaehlung
from db import eintragen_ergebnis, list_teilnehmer, set_veranstaltung, setze_keine_teilnahme
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import WARTEZEIT_MS, _teilnehmer_anlegen


def _fenster(qtbot, termin, monkeypatch, ansicht: str = "ergebnisse"):
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt")
    _teilnehmer_anlegen(conn, nachname="Erster", startnummer=1)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster.rahmen.oeffnen(ansicht)
    # Die Design-Auswahl nicht speichern (die Einstellungen der Tests sind ohnehin umgelenkt).
    monkeypatch.setattr("desktop_einstellungen._design_speichern", lambda _name: None)
    return conn, fenster


def _design_wechseln(fenster, gebaut: tuple[str, ...] = ()) -> None:
    """`gebaut`: Ansichten, die es beim Wechsel schon geben soll (sonst entstehen sie erst bei Bedarf)."""
    for schluessel in gebaut:
        fenster.rahmen.ansicht(schluessel)
    fenster.einstellungen_ansicht.design_knoepfe["dunkel"].click()


def _ohne_signal_oeffnen(fenster, schluessel: str) -> None:
    """Wie die Demo: Ansicht zeigen, ohne dass das Fenster den Wechsel mitbekommt."""
    fenster.rahmen.blockSignals(True)
    fenster.rahmen.oeffnen(schluessel)
    fenster.rahmen.blockSignals(False)


def _aufrufe_zaehlen(monkeypatch, fenster) -> dict[str, int]:
    """Zählt die Aufrufe von aktualisieren() der drei Reiter, die beim Ansichtswechsel neu laden."""
    zaehler = {"teilnehmer_tab": 0, "auswertung_tab": 0, "zeitplan_tab": 0}
    for name in zaehler:
        tab = getattr(fenster, name)
        echt = tab.aktualisieren

        def huelle(_echt=echt, _name=name):
            zaehler[_name] += 1
            _echt()
        monkeypatch.setattr(tab, "aktualisieren", huelle)
    return zaehler


def test_ansichtswechsel_laedt_verborgene_reiter_erst_beim_anzeigen(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)
    umgefaerbt = []
    echt_umfaerben = fenster.ergebnis_tab.farben_auffrischen
    monkeypatch.setattr(fenster.ergebnis_tab, "farben_auffrischen",
                        lambda: (umgefaerbt.append(True), echt_umfaerben()))

    _design_wechseln(fenster)

    assert zaehler == {"teilnehmer_tab": 0, "auswertung_tab": 0, "zeitplan_tab": 0}
    assert umgefaerbt == [True]  # die sichtbare Ergebniserfassung färbt sofort um
    assert fenster._veraltete_reiter == {fenster.teilnehmer_tab, fenster.auswertung_tab, fenster.zeitplan_tab}

    # Inzwischen kommt eine Meldung dazu: Wer auf den Reiter wechselt, sieht den aktuellen Stand.
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)
    fenster.rahmen.oeffnen("teilnehmer")
    assert zaehler["teilnehmer_tab"] == 1
    assert fenster.teilnehmer_tab.tabelle.rowCount() == 2
    assert fenster.teilnehmer_tab not in fenster._veraltete_reiter
    # Nachgeholt wird nicht noch einmal (auch nicht über den Wächter nach der Ereignisschleife).
    qtbot.wait(20)
    assert zaehler["teilnehmer_tab"] == 1

    fenster.rahmen.oeffnen("rangliste")
    fenster.rahmen.oeffnen("zeitplan")
    qtbot.wait(20)
    assert zaehler == {"teilnehmer_tab": 1, "auswertung_tab": 1, "zeitplan_tab": 1}
    assert fenster._veraltete_reiter == set()


def test_ansichtswechsel_laedt_den_sichtbaren_reiter_sofort(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch, ansicht="teilnehmer")
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)

    _design_wechseln(fenster)

    assert zaehler == {"teilnehmer_tab": 1, "auswertung_tab": 0, "zeitplan_tab": 0}
    assert fenster._veraltete_reiter == {fenster.auswertung_tab, fenster.zeitplan_tab}


@pytest.mark.parametrize("schluessel, name", [
    ("teilnehmer", "teilnehmer_tab"), ("rangliste", "auswertung_tab"), ("zeitplan", "zeitplan_tab")])
def test_anzeigen_ohne_reiterwechsel_signal_laedt_nach(qtbot, termin, monkeypatch, schluessel, name):
    """Die Demo zeigt Ansichten mit blockierten Signalen (kein _ansicht_gewechselt): die veraltete Ansicht
    lädt dann über den Wächter nach, sobald die Ereignisschleife läuft."""
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)
    _design_wechseln(fenster)
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)
    tab = getattr(fenster, name)
    assert tab in fenster._veraltete_reiter

    _ohne_signal_oeffnen(fenster, schluessel)

    qtbot.waitUntil(lambda: zaehler[name] == 1, timeout=WARTEZEIT_MS)
    assert tab not in fenster._veraltete_reiter
    if schluessel == "teilnehmer":
        assert tab.tabelle.rowCount() == 2
    qtbot.wait(20)
    assert zaehler == {n: int(n == name) for n in zaehler}


def test_terminwechsel_vergisst_veraltete_reiter(qtbot, termin, tmp_path, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _design_wechseln(fenster)
    assert fenster._veraltete_reiter
    # Ein schon eingereihter Rückruf des Wächters für die alte Ansicht läuft nach dem Terminwechsel ins Leere.
    _ohne_signal_oeffnen(fenster, "teilnehmer")

    from db import init_db
    pfad2 = str(tmp_path / "zweiter.sqlite")
    conn2 = init_db(pfad2)
    try:
        fenster._termin_setzen(conn2, pfad2)
        assert fenster._veraltete_reiter == set()
        qtbot.wait(20)  # Ereignisschleife: der alte Rückruf darf nichts tun und nicht scheitern
        assert fenster._veraltete_reiter == set()
    finally:
        fenster._termin_setzen(*termin)
        conn2.close()


@pytest.mark.parametrize("antwort, geladen", [("speichern", 1), ("verwerfen", 1), ("abbrechen", 0)])
def test_rueckfrage_beim_reiterwechsel_laedt_nicht_doppelt(qtbot, termin, monkeypatch, antwort, geladen):
    """Ungespeicherte Ergebnisse: Gefragt wird vor dem Wechsel (eigene Ereignisschleife) - die neue Ansicht lädt
    genau einmal danach, bei „Abbrechen“ gar nicht, und ist dann auch nie zu sehen."""
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _design_wechseln(fenster, gebaut=("rangliste",))
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)
    gespeichert = []
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: not gespeichert)
    monkeypatch.setattr(fenster.ergebnis_tab, "alle_speichern", lambda **_k: gespeichert.append(True))
    monkeypatch.setattr(fenster.ergebnis_tab, "aktualisieren_eingaben_erhalten", lambda: None)

    def rueckfrage(verwerfen=False):
        qtbot.wait(20)  # wie das echte Meldungsfenster: Ereignisse laufen weiter
        assert fenster.rahmen.aktueller_schluessel() == "ergebnisse" and not fenster.auswertung_tab.isVisible()
        return antwort
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", rueckfrage)

    fenster.rahmen.oeffnen("rangliste")
    qtbot.wait(20)

    assert zaehler["auswertung_tab"] == geladen
    assert (fenster.auswertung_tab in fenster._veraltete_reiter) == (antwort == "abbrechen")
    assert fenster.rahmen.aktueller_schluessel() == ("ergebnisse" if antwort == "abbrechen" else "rangliste")


def test_ergebnisse_aus_web_laden_die_auswertung_nicht_doppelt(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _design_wechseln(fenster, gebaut=("rangliste",))
    fenster._ergebnisse_aus_web_uebernommen()
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)

    fenster.rahmen.oeffnen("rangliste")
    qtbot.wait(20)

    assert fenster.auswertung_tab not in fenster._veraltete_reiter
    assert zaehler["auswertung_tab"] == 1  # nur der übliche Neuaufbau beim Anzeigen


def test_merker_bleibt_wenn_das_laden_scheitert(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _design_wechseln(fenster, gebaut=("rangliste",))

    def scheitert():
        raise RuntimeError("Probe")
    monkeypatch.setattr(fenster.auswertung_tab, "aktualisieren", scheitert)

    with pytest.raises(RuntimeError):
        fenster._reiter_neu_laden(fenster.auswertung_tab)
    assert fenster.auswertung_tab in fenster._veraltete_reiter


def _lesungen_zaehlen(monkeypatch) -> list[str]:
    """Zählt list_teilnehmer-Aufrufe aus app.py (Kopfbalken) und aus dem Reiter Teilnehmer."""
    lesungen: list[str] = []
    for modul, name in ((app, "app"), (desktop_teilnehmer, "reiter")):
        echt = modul.list_teilnehmer

        def huelle(*a, _echt=echt, _name=name, **k):
            lesungen.append(_name)
            return _echt(*a, **k)
        monkeypatch.setattr(modul, "list_teilnehmer", huelle)
    return lesungen


def _kopf_soll(conn) -> str:
    return kopf_zaehlung(list_teilnehmer(conn, nur_teilnehmende=True))


def test_kopfbalken_nach_ansichtswechsel_ohne_zweites_einlesen(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch, ansicht="teilnehmer")
    # Zwei Hunde desselben Hundeführers und eine Meldung mit „keine Teilnahme“ (zählt nicht mit).
    _teilnehmer_anlegen(conn, nachname="Erster", rufname_hund="Rex", startnummer=2)
    weg = _teilnehmer_anlegen(conn, nachname="Dritter", rufname_hund="Luna", startnummer=3)
    setze_keine_teilnahme(conn, weg, True)
    lesungen = _lesungen_zaehlen(monkeypatch)

    _design_wechseln(fenster)

    assert lesungen == ["reiter"]
    assert fenster.rahmen.zusatz("teilnehmer") == _kopf_soll(conn)
    assert _kopf_soll(conn) == "2 Starts · 2 Hunde · 1 Hundeführer"


def test_reiterwechsel_zu_teilnehmer_liest_nur_einmal(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)
    lesungen = _lesungen_zaehlen(monkeypatch)

    fenster.rahmen.oeffnen("teilnehmer")

    assert lesungen == ["reiter"]  # vorher drei: Kopfbalken, Signal, Reiter
    assert fenster.rahmen.zusatz("teilnehmer") == "2 Starts · 2 Hunde · 2 Hundeführer"


def test_kopfbalken_folgt_weiter_dem_neuladen_im_reiter(qtbot, termin, monkeypatch):
    """Lädt der Reiter selbst neu (Anlegen, Löschen, …), zählt der Kopfbalken wie bisher aus der Datenbank."""
    conn, fenster = _fenster(qtbot, termin, monkeypatch, ansicht="teilnehmer")
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)

    fenster.teilnehmer_tab.aktualisieren()

    assert fenster.rahmen.zusatz("teilnehmer") == "2 Starts · 2 Hunde · 2 Hundeführer"
    assert fenster._kopf_aus_reiter is False


def test_teilnehmende_aus_reiter_wie_datenbank(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch, ansicht="teilnehmer")
    weg = _teilnehmer_anlegen(conn, nachname="Dritter", rufname_hund="Luna", startnummer=3)
    _teilnehmer_anlegen(conn, nachname="Ohne", rufname_hund="Nummer", startnummer=None)
    setze_keine_teilnahme(conn, weg, True)
    fenster.teilnehmer_tab.aktualisieren()

    aus_reiter = fenster._teilnehmende_aus_reiter()

    assert [t["id"] for t in aus_reiter] == [t["id"] for t in list_teilnehmer(conn, nur_teilnehmende=True)]


# --- Ansichten erst bei Bedarf bauen (Tempo der neuen Oberfläche, 24.12.2026) ------------------

SOFORT = {"ueberblick", "teilnehmer", "ergebnisse", "einstellungen", "hilfe"}


def _gebaut(fenster) -> set[str]:
    return {s for s in fenster.rahmen.schluessel() if fenster.rahmen.ist_gebaut(s)}


def test_nur_die_noetigen_ansichten_entstehen_sofort(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    assert _gebaut(fenster) == SOFORT

    # Auffrischen im Hintergrund baut nichts.
    _design_wechseln(fenster)
    fenster._ergebnisse_aus_web_uebernommen()
    fenster._ohne_nachfrage_angleichen(True)
    assert _gebaut(fenster) == SOFORT
    assert fenster._veraltete_reiter == {fenster.teilnehmer_tab}

    # Auch Arbeiten in den sofort gebauten Ansichten nicht.
    _teilnehmer_anlegen(_conn, nachname="Zweiter", startnummer=2)
    fenster.teilnehmer_tab.aktualisieren()
    fenster.ergebnis_tab.aktualisieren()
    fenster.ergebnis_tab.alle_speichern()
    fenster.rahmen.oeffnen("ueberblick")
    fenster.rahmen.oeffnen("ergebnisse")
    fenster._titel_aktualisieren()
    fenster._kopf_aktualisieren()
    assert _gebaut(fenster) == SOFORT

    fenster.rahmen.oeffnen("zeitplan")
    assert _gebaut(fenster) == SOFORT | {"zeitplan"}
    assert fenster.zeitplan_tab is fenster.rahmen.aktuelle_ansicht() and fenster.zeitplan_tab.isVisible()
    fenster._beenden_freigegeben = True
    fenster.close()
    assert _gebaut(fenster) == SOFORT | {"zeitplan"}


def test_spaeter_aufbau_zeigt_kein_eigenes_fenster(qtbot, termin, monkeypatch):
    """Ein Element, das ohne Elternteil sichtbar geschaltet wird, blitzt als eigenes Fenster auf und nimmt dem
    Hauptfenster den Fokus - beim Klick im Menü fällt das auf, vor dem ersten Zeigen des Fensters nicht."""
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt",
                      wertungsrichter_1="Richterin A")
    eintragen_ergebnis(conn, list_teilnehmer(conn)[0]["id"], "Flächensuche", 60, 30)
    _teilnehmer_anlegen(conn, nachname="Zweiter", startnummer=2)
    gezeigt = []

    class Waechter(QObject):
        def eventFilter(self, obj, event):  # noqa: N802
            if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow():
                gezeigt.append(f"{schluessel}: {type(obj).__name__} {obj.objectName()}")
            return False

    waechter = Waechter()
    QApplication.instance().installEventFilter(waechter)
    try:
        for schluessel in fenster.rahmen.schluessel():
            fenster.rahmen.oeffnen(schluessel, rueckfrage=False)
    finally:
        QApplication.instance().removeEventFilter(waechter)
    assert _gebaut(fenster) == set(fenster.rahmen.schluessel())
    assert gezeigt == []


def test_teilnehmertabelle_misst_ihre_mindesthoehe_beim_laden_neu(qtbot, termin, monkeypatch):
    """Während Qt das Design wechselt, misst sie unter Windows zum Teil mit der falschen Schrift."""
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    richtig = fenster.teilnehmer_tab.tabelle.minimumHeight()
    fenster.teilnehmer_tab.tabelle.setMinimumHeight(1)
    fenster.rahmen.oeffnen("teilnehmer")
    assert fenster.teilnehmer_tab.tabelle.minimumHeight() == richtig > 100


def test_sichtbare_rangliste_hat_nach_dem_schriftwechsel_passende_spalten(qtbot, termin, monkeypatch):
    """Schriftwechsel im Startfenster, während dahinter die Rangliste offen ist: Die Spalten sind danach so breit
    wie frisch gemessen, nicht wie mit der vorigen Schrift."""
    from desktop_einstellungen import EinstellungenDialog
    monkeypatch.setattr(HauptFenster, "_an_bildschirm_anpassen", lambda self: None)
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    erster = list_teilnehmer(conn)[0]["id"]
    eintragen_ergebnis(conn, erster, "Flächensuche", 60, 30)
    fenster.rahmen.oeffnen("rangliste")
    rangliste = fenster.auswertung_tab
    (karte,) = rangliste.karten.values()
    einstellungen = EinstellungenDialog(fenster)
    qtbot.addWidget(einstellungen)
    einstellungen.show()

    for stufe in ("sehr_gross", "normal", "gross", "normal", "sehr_gross", "gross"):
        einstellungen.inhalt.schrift_knoepfe[stufe].click()
        qtbot.wait(20)
        gemerkt = karte.noetige_breiten()
        karte.masse_verwerfen()
        assert gemerkt == karte.noetige_breiten(), stufe


def test_spaet_gebaute_ansichten_sind_verbunden(qtbot, termin, monkeypatch):
    """Auch bei blockierten Signalen (so wechselt die Demo): Die Rangliste kennt ungespeicherte Eingaben, die
    Termindaten ändern den Titel, „Richter am Handy“ lädt die Ergebnisse neu."""
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    monkeypatch.setattr(fenster.ergebnis_tab, "anzahl_ungespeichert", lambda: 2)
    _ohne_signal_oeffnen(fenster, "rangliste")
    fenster.auswertung_tab.aktualisieren()
    assert fenster.auswertung_tab.hinweis_ungespeichert.isVisible()
    assert not fenster.auswertung_tab.eintragen_btn.isHidden()

    set_veranstaltung(fenster.conn, verein="Neuer Name", datum="2026-11-14")
    fenster.termindaten_ansicht.veranstaltung_geaendert.emit()
    assert "Neuer Name" in fenster.windowTitle()

    geladen = []
    monkeypatch.setattr(fenster.ergebnis_tab, "aktualisieren", lambda: geladen.append(True))
    fenster.web_ansicht.ergebnisse_aus_web_uebernommen.emit()
    assert geladen == [True]


def test_spaet_gebaute_ansicht_gehoert_nach_dem_terminwechsel_zum_neuen_termin(qtbot, termin, tmp_path, monkeypatch):
    from db import init_db
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    fenster.rahmen.oeffnen("zeitplan")
    pfad2 = str(tmp_path / "zweiter.sqlite")
    conn2 = init_db(pfad2)
    try:
        fenster._termin_setzen(conn2, pfad2)
        assert _gebaut(fenster) == SOFORT
        assert fenster.zeitplan_tab.conn is conn2 and fenster.abrechnung_tab.conn is conn2
    finally:
        fenster._termin_setzen(*termin)
        conn2.close()
    assert fenster.abrechnung_tab.conn is conn


def test_scheitert_der_spaete_aufbau_bleibt_die_ansicht(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    echt = app.ZeitplanTab

    def kaputt(*_a, **_k):
        raise KeyError("Probe")
    monkeypatch.setattr(app, "ZeitplanTab", kaputt)
    with pytest.raises(KeyError):
        fenster.rahmen.oeffnen("zeitplan")
    assert fenster.rahmen.aktueller_schluessel() == "ergebnisse" and fenster.ergebnis_tab.isVisible()
    assert fenster.rahmen.seitenleiste.knopf("ergebnisse").isChecked()

    monkeypatch.setattr(app, "ZeitplanTab", echt)
    assert fenster.rahmen.oeffnen("zeitplan") and fenster.zeitplan_tab.isVisible()


# --- Kleine Punkte (Marco 16.12.2026) ---------------------------------------------------------


def test_neuer_termin_bietet_vorhandene_termine_als_vorlage_an(qtbot, monkeypatch):
    erhalten = {}

    class _DialogAttrappe:
        def __init__(self, *_a, **kwargs):
            erhalten.update(kwargs)

    dialog = StartDialog()
    qtbot.addWidget(dialog)
    dialog._termine = []  # die Liste selbst (aus liste_termine) wird durchgereicht
    monkeypatch.setattr(desktop_start, "VeranstaltungsDialog", _DialogAttrappe)
    monkeypatch.setattr(desktop_start, "_ausfuehren", lambda _d: QDialog.Rejected)

    dialog._neuer_termin()

    assert erhalten["vorlagen"] is dialog._termine


@pytest.mark.parametrize("ungespeichert", [True, False])
def test_stilles_mitspeichern_beim_beenden_ohne_dq_fenster(qtbot, termin, monkeypatch, ungespeichert):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    aufrufe = []
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: ungespeichert)
    monkeypatch.setattr(fenster.ergebnis_tab, "alle_speichern", lambda **kwargs: aufrufe.append(kwargs))
    monkeypatch.setattr("app._FREIGABE_BLEIBT", True)  # wie unter Windows
    fenster._beenden_freigegeben = True

    fenster.close()

    assert aufrufe == ([{"meldungen": False}] if ungespeichert else [])
