"""GUI-Tests: Ansichtswechsel lädt verborgene Reiter erst beim Anzeigen, Kopfbalken ohne zweites Einlesen
(Lasttest 16.12.2026, L3 Vorschläge 1 und 2, Marco 16.12.2026), dazu zwei kleine Punkte aus app.py
(A8: Vorlagen beim neuen Termin; stilles Mitspeichern beim Beenden ohne DQ-Fenster).

Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QDialog

import app
import desktop_teilnehmer
from app import HauptFenster, StartDialog, kopf_zaehlung
from db import list_teilnehmer, set_veranstaltung, setze_keine_teilnahme
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import WARTEZEIT_MS, _teilnehmer_anlegen


def _fenster(qtbot, termin, monkeypatch, reiter: str = "ergebnis_tab"):
    conn, pfad = termin
    set_veranstaltung(conn, verein="Musterverein", datum="2026-11-14", ort="Musterstadt")
    _teilnehmer_anlegen(conn, nachname="Erster", startnummer=1)
    fenster = HauptFenster(conn, pfad)
    qtbot.addWidget(fenster)
    fenster.show()
    fenster._tabs.setCurrentWidget(getattr(fenster, reiter))
    # Die Design-Auswahl nicht speichern (die Einstellungen der Tests sind ohnehin umgelenkt).
    monkeypatch.setattr("app._design_speichern", lambda _name: None)
    return conn, fenster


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

    fenster._design_wechseln("dunkel")

    assert zaehler == {"teilnehmer_tab": 0, "auswertung_tab": 0, "zeitplan_tab": 0}
    assert umgefaerbt == [True]  # die sichtbare Ergebniserfassung färbt sofort um
    assert fenster._veraltete_reiter == {fenster.teilnehmer_tab, fenster.auswertung_tab, fenster.zeitplan_tab}

    # Inzwischen kommt eine Meldung dazu: Wer auf den Reiter wechselt, sieht den aktuellen Stand.
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)
    fenster._tabs.setCurrentWidget(fenster.teilnehmer_tab)
    assert zaehler["teilnehmer_tab"] == 1
    assert fenster.teilnehmer_tab.tabelle.rowCount() == 2
    assert fenster.teilnehmer_tab not in fenster._veraltete_reiter
    # Nachgeholt wird nicht noch einmal (auch nicht über den Wächter nach der Ereignisschleife).
    qtbot.wait(20)
    assert zaehler["teilnehmer_tab"] == 1

    fenster._tabs.setCurrentWidget(fenster.auswertung_tab)
    fenster._tabs.setCurrentWidget(fenster.zeitplan_tab)
    qtbot.wait(20)
    assert zaehler == {"teilnehmer_tab": 1, "auswertung_tab": 1, "zeitplan_tab": 1}
    assert fenster._veraltete_reiter == set()


def test_ansichtswechsel_laedt_den_sichtbaren_reiter_sofort(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch, reiter="teilnehmer_tab")
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)

    fenster._design_wechseln("dunkel")

    assert zaehler == {"teilnehmer_tab": 1, "auswertung_tab": 0, "zeitplan_tab": 0}
    assert fenster._veraltete_reiter == {fenster.auswertung_tab, fenster.zeitplan_tab}


def test_anzeigen_ohne_reiterwechsel_signal_laedt_nach(qtbot, termin, monkeypatch):
    """Die Demo schaltet Reiter mit blockierten Signalen um (kein _tab_gewechselt): der veraltete Reiter
    lädt dann über den Wächter nach, sobald die Ereignisschleife läuft."""
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)
    fenster._design_wechseln("dunkel")
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)

    fenster._tabs.blockSignals(True)
    fenster._tabs.setCurrentWidget(fenster.teilnehmer_tab)
    fenster._tabs.blockSignals(False)

    qtbot.waitUntil(lambda: zaehler["teilnehmer_tab"] == 1, timeout=WARTEZEIT_MS)
    assert fenster.teilnehmer_tab.tabelle.rowCount() == 2
    assert fenster.teilnehmer_tab not in fenster._veraltete_reiter
    qtbot.wait(20)
    assert zaehler == {"teilnehmer_tab": 1, "auswertung_tab": 0, "zeitplan_tab": 0}


def test_terminwechsel_vergisst_veraltete_reiter(qtbot, termin, tmp_path, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    fenster._design_wechseln("dunkel")
    assert fenster._veraltete_reiter
    alter_reiter = fenster.teilnehmer_tab
    # Ein schon eingereihter Rückruf des Wächters für den alten Reiter läuft nach dem Terminwechsel ins Leere.
    fenster._tabs.blockSignals(True)
    fenster._tabs.setCurrentWidget(alter_reiter)
    fenster._tabs.blockSignals(False)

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
    """Ungespeicherte Ergebnisse: Der Zielreiter ist während der Rückfrage (eigene Ereignisschleife) schon
    sichtbar - der Wächter lädt ihn dann nicht vorab, sondern nur der Wechsel danach (bei „Abbrechen“ gar nicht)."""
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    fenster._design_wechseln("dunkel")
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)
    gespeichert = []
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: not gespeichert)
    monkeypatch.setattr(fenster.ergebnis_tab, "alle_speichern", lambda **_k: gespeichert.append(True))
    monkeypatch.setattr(fenster.ergebnis_tab, "aktualisieren_eingaben_erhalten", lambda: None)

    def rueckfrage(verwerfen=False):
        qtbot.wait(20)  # wie das echte Meldungsfenster: Ereignisse laufen weiter
        return antwort
    monkeypatch.setattr(fenster, "_rueckfrage_ungespeichert", rueckfrage)

    fenster._tabs.setCurrentWidget(fenster.auswertung_tab)
    qtbot.wait(20)

    assert zaehler["auswertung_tab"] == geladen
    assert (fenster.auswertung_tab in fenster._veraltete_reiter) == (antwort == "abbrechen")


def test_ergebnisse_aus_web_laden_die_auswertung_nicht_doppelt(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    fenster._design_wechseln("dunkel")
    fenster._ergebnisse_aus_web_uebernommen()
    zaehler = _aufrufe_zaehlen(monkeypatch, fenster)

    fenster._tabs.setCurrentWidget(fenster.auswertung_tab)
    qtbot.wait(20)

    assert fenster.auswertung_tab not in fenster._veraltete_reiter
    assert zaehler["auswertung_tab"] == 1  # nur der übliche Neuaufbau beim Anzeigen


def test_merker_bleibt_wenn_das_laden_scheitert(qtbot, termin, monkeypatch):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    fenster._design_wechseln("dunkel")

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
    conn, fenster = _fenster(qtbot, termin, monkeypatch, reiter="teilnehmer_tab")
    # Zwei Hunde desselben Hundeführers und eine Meldung mit „keine Teilnahme“ (zählt nicht mit).
    _teilnehmer_anlegen(conn, nachname="Erster", rufname_hund="Rex", startnummer=2)
    weg = _teilnehmer_anlegen(conn, nachname="Dritter", rufname_hund="Luna", startnummer=3)
    setze_keine_teilnahme(conn, weg, True)
    lesungen = _lesungen_zaehlen(monkeypatch)

    fenster._design_wechseln("dunkel")

    assert lesungen == ["reiter"]
    assert fenster.kopf.unterzeile_label.text().endswith(_kopf_soll(conn))
    assert _kopf_soll(conn) == "2 Starts · 2 Hunde · 1 Hundeführer"


def test_reiterwechsel_zu_teilnehmer_liest_nur_einmal(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch)
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)
    lesungen = _lesungen_zaehlen(monkeypatch)

    fenster._tabs.setCurrentWidget(fenster.teilnehmer_tab)

    assert lesungen == ["reiter"]  # vorher drei: Kopfbalken, Signal, Reiter
    assert fenster.kopf.unterzeile_label.text().endswith("2 Starts · 2 Hunde · 2 Hundeführer")


def test_kopfbalken_folgt_weiter_dem_neuladen_im_reiter(qtbot, termin, monkeypatch):
    """Lädt der Reiter selbst neu (Anlegen, Löschen, …), zählt der Kopfbalken wie bisher aus der Datenbank."""
    conn, fenster = _fenster(qtbot, termin, monkeypatch, reiter="teilnehmer_tab")
    _teilnehmer_anlegen(conn, nachname="Zweiter", rufname_hund="Rex", startnummer=2)

    fenster.teilnehmer_tab.aktualisieren()

    assert fenster.kopf.unterzeile_label.text().endswith("2 Starts · 2 Hunde · 2 Hundeführer")
    assert fenster._kopf_aus_reiter is False


def test_teilnehmende_aus_reiter_wie_datenbank(qtbot, termin, monkeypatch):
    conn, fenster = _fenster(qtbot, termin, monkeypatch, reiter="teilnehmer_tab")
    weg = _teilnehmer_anlegen(conn, nachname="Dritter", rufname_hund="Luna", startnummer=3)
    _teilnehmer_anlegen(conn, nachname="Ohne", rufname_hund="Nummer", startnummer=None)
    setze_keine_teilnahme(conn, weg, True)
    fenster.teilnehmer_tab.aktualisieren()

    aus_reiter = fenster._teilnehmende_aus_reiter()

    assert [t["id"] for t in aus_reiter] == [t["id"] for t in list_teilnehmer(conn, nur_teilnehmende=True)]


# --- Kleine Punkte (Marco 16.12.2026) ---------------------------------------------------------


def test_neuer_termin_bietet_vorhandene_termine_als_vorlage_an(qtbot, monkeypatch):
    erhalten = {}

    class _DialogAttrappe:
        def __init__(self, *_a, **kwargs):
            erhalten.update(kwargs)

    dialog = StartDialog()
    qtbot.addWidget(dialog)
    dialog._termine = []  # die Liste selbst (aus liste_termine) wird durchgereicht
    monkeypatch.setattr(app, "VeranstaltungsDialog", _DialogAttrappe)
    monkeypatch.setattr(app, "_ausfuehren", lambda _d: QDialog.Rejected)

    dialog._neuer_termin()

    assert erhalten["vorlagen"] is dialog._termine


@pytest.mark.parametrize("ungespeichert", [True, False])
def test_stilles_mitspeichern_beim_beenden_ohne_dq_fenster(qtbot, termin, monkeypatch, ungespeichert):
    _conn, fenster = _fenster(qtbot, termin, monkeypatch)
    aufrufe = []
    monkeypatch.setattr(fenster.ergebnis_tab, "hat_ungespeicherte_aenderungen", lambda: ungespeichert)
    monkeypatch.setattr(fenster.ergebnis_tab, "alle_speichern", lambda **kwargs: aufrufe.append(kwargs))
    fenster._beenden_freigegeben = True

    fenster.close()

    assert aufrufe == ([{"dq_meldung": False}] if ungespeichert else [])
