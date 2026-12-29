"""GUI-Tests: „Sicherung wiederherstellen…“ im Startfenster (27.12.2026), auch ganz ohne Termin.

Der Ablauf selbst (desktop_verwaltung.Wiederherstellung) ist derselbe wie in der Ansicht „Datensicherung“, deren Tests
in test_gui_termin stehen. Fixtures und Hilfen stehen in gui_hilfen.py."""

from __future__ import annotations

import datetime
import os
import re
import sqlite3
import zipfile
from contextlib import closing

import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel, QMessageBox

import db_sicherung
import desktop_container
import desktop_darstellung
import desktop_sicherungsvermerk
import desktop_start
import desktop_verwaltung
from app import HauptFenster
from db import (NeuerTeilnehmer, add_teilnehmer, datum_anzeige, eintragen_ergebnis, init_db, liste_termine, set_veranstaltung,
                setze_bezahlt)
from db_sicherung import TeilweiseWiederhergestelltError, sicherung_erstellen
from desktop_start import StartDialog
from desktop_verwaltung import DatensicherungTab
from gui_hilfen import *  # noqa: F401,F403
from gui_hilfen import _abgeschnitten, _konflikt_box_ersetzen, _sicherung_mit_namenskonflikt, _vereine_im_ordner

HEUTE = datetime.date(2026, 11, 14)


@pytest.fixture
def ordner(_termine_ordner_schuetzen, monkeypatch):
    monkeypatch.setattr(desktop_start, "liste_termine", lambda: liste_termine(_termine_ordner_schuetzen))
    monkeypatch.setattr(desktop_start, "_heute", lambda: HEUTE)
    for art in ("information", "warning", "critical"):
        monkeypatch.setattr(QMessageBox, art, lambda *a, **_k: pytest.fail(f"unerwartet: {a[1:3]}"))
    return _termine_ordner_schuetzen


def _start(qtbot, **werte):
    dialog = StartDialog(**werte)
    qtbot.addWidget(dialog)
    dialog.show()
    qtbot.waitExposed(dialog)
    return dialog


def _sicherung(tmp_path, termine, passwort=None) -> str:
    quelle = tmp_path / "alter Rechner"
    quelle.mkdir()
    for name, datum in termine.items():
        with closing(init_db(str(quelle / f"{name}.sqlite"))) as conn:
            set_veranstaltung(conn, verein=name, datum=datum)
    zip_pfad = str(tmp_path / "sicherung.zip")
    sicherung_erstellen(zip_pfad, passwort=passwort, ordner=quelle)
    return zip_pfad


def _waehlen(monkeypatch, zip_pfad):
    monkeypatch.setattr("desktop_verwaltung.QFileDialog.getOpenFileName", lambda *_a, **_k: (str(zip_pfad), ""))


def _inhalt(ordner) -> dict:
    return {p.name: p.read_bytes() for p in ordner.iterdir() if p.is_file()}


def _markiert(dialog) -> str | None:
    termin = dialog._ausgewaehlter_termin()
    return termin and termin.verein


@pytest.mark.parametrize("termine, markiert", [
    ({"Alt": "2025-05-01"}, "Alt"),
    ({"Alt": "2025-05-01", "Heute": "2026-11-14", "Neu": "2027-03-06"}, "Heute"),
    ({"Alt": "2025-05-01", "Neu": "2027-03-06", "Ohne": ""}, "Neu"),
])
def test_neuer_rechner_holt_die_termine_ohne_hilfstermin(qtbot, tmp_path, monkeypatch, ordner, termine, markiert):
    _waehlen(monkeypatch, _sicherung(tmp_path, termine))
    dialog = _start(qtbot)
    assert dialog.sicherung_leer_btn.isVisible() and not dialog.sicherung_btn.isVisible()
    assert dialog.sicherung_label.text() == "Neuer Rechner? Hier holst du deine Termine aus einer Sicherung."
    gezeigt = []

    def melden(ablauf, titel, einleitung, absaetze):  # die Liste steht schon da, wenn die Meldung kommt
        gezeigt.append((ablauf.eltern, titel, einleitung, dialog.tabelle.rowCount(), _markiert(dialog)))
        assert [sorted(a.split("\n")) for a in absaetze] == [sorted(["Wiederhergestellt:", *(
            f"  • {name}, {datum_anzeige(datum) or 'ohne Datum'}" for name, datum in termine.items())])]

    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_bericht_zeigen", melden)
    dialog.sicherung_leer_btn.click()

    assert gezeigt == [(dialog, "Wiederherstellen abgeschlossen", f"{'1 Termin' if len(termine) == 1 else f'{len(termine)} Termine'} wiederhergestellt. "
                        f"{'Er steht' if len(termine) == 1 else 'Sie stehen'} jetzt in der Liste „Deine Termine“.", len(termine), markiert)]
    assert _vereine_im_ordner(ordner) == {f"{name}.sqlite": name for name in termine}
    assert dialog.pfad is None and dialog.isVisible()  # von selbst wird nichts geöffnet
    assert dialog.oeffnen_btn.isEnabled() and dialog.fuss.isVisible()
    assert dialog.sicherung_btn.isVisible() and not dialog.sicherung_leer_btn.isVisible() and not dialog.sicherung_label.isVisible()


@pytest.mark.parametrize("knopf, erwartet, markiert", [
    ("Überschreiben", {"Pruefung.sqlite": "Aus Sicherung", "Neu.sqlite": "Neu"}, None),
    ("Als Kopie importieren",
     {"Pruefung.sqlite": "Bestand", "Pruefung (2).sqlite": "Aus Sicherung", "Neu.sqlite": "Neu"}, None),
    ("Überspringen", {"Pruefung.sqlite": "Bestand", "Neu.sqlite": "Neu"}, "Neu"),
    (None, {"Pruefung.sqlite": "Bestand", "Neu.sqlite": "Neu"}, "Neu"),
])
def test_startfenster_und_ansicht_tun_dasselbe(qtbot, tmp_path, monkeypatch, ordner, knopf, erwartet, markiert):
    """Gleiche Frage, gleiche Dateien, gleiche Vermerke, egal wo man anfängt."""
    zip_pfad = _sicherung_mit_namenskonflikt(tmp_path, ordner)
    vorher = _inhalt(ordner)
    _waehlen(monkeypatch, zip_pfad)
    gefragt = _konflikt_box_ersetzen(monkeypatch, knopf)

    def ergebnis():
        kopie = desktop_sicherungsvermerk.kopie_text(str(ordner / "Pruefung (2).sqlite"))
        return _inhalt(ordner), kopie

    tab = DatensicherungTab()
    qtbot.addWidget(tab)
    tab._sicherung_wiederherstellen()
    wie_bisher = ergebnis()
    for datei in ordner.iterdir():
        if datei.is_file():
            datei.unlink()
    for name, daten in vorher.items():
        (ordner / name).write_bytes(daten)

    dialog = _start(qtbot)
    dialog.suche_feld.setText("Bestand")  # blendete die zurückgeholten Termine sonst aus
    dialog.sicherung_btn.click()

    assert ergebnis() == wie_bisher and _vereine_im_ordner(ordner) == erwartet
    assert wie_bisher[1].startswith("Kopie vom ") == (knopf == "Als Kopie importieren")
    assert [f[0] for f in gefragt] == ["Termin bereits vorhanden"] * 2
    assert (gefragt[0][2], gefragt[0][3]) == (gefragt[1][2], gefragt[1][3])
    assert "Überschreiben" in gefragt[1][2] and "gerade geöffnet" not in gefragt[1][1]
    assert dialog.suche_feld.text() == "" and dialog.tabelle.rowCount() == len(erwartet)
    assert _markiert(dialog) in ([markiert] if markiert else ["Aus Sicherung", "Neu"])
    texte = [re.sub(r"_\d{4}-\d\d-\d\d_\d{6}_vor", "_ZEIT_vor", text) for _titel, text in gefragt.berichte]
    assert texte[1] == texte[0].replace("Neue Termine erscheinen in der Terminübersicht unter „Anderer Termin“.",
                                        "Sie stehen jetzt in der Liste „Deine Termine“." if texte[1].startswith("2 Termine") else
                                        "Er steht jetzt in der Liste „Deine Termine“.")
    if wie_bisher[1]:
        assert wie_bisher[1] in dialog._zusaetze.values()


def test_nur_uebersprungen_aendert_nichts(qtbot, tmp_path, monkeypatch, ordner):
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06"}))
    with closing(init_db(str(ordner / "A.sqlite"))) as conn:
        set_veranstaltung(conn, verein="Bestand", datum="2027-03-06")
    dialog = _start(qtbot)
    vorher = _inhalt(ordner)
    _konflikt_box_ersetzen(monkeypatch, "Überspringen")
    dialog.sicherung_btn.click()
    assert _inhalt(ordner) == vorher and _markiert(dialog) == "Bestand"
    assert dialog.fuss.status_label.text() == ("Nichts wiederhergestellt, alles ist unverändert. "
                                                  "Übersprungen: Bestand, 06.03.2027.")


def test_unter_anderer_termin_bleibt_der_geoeffnete_geschuetzt(qtbot, tmp_path, monkeypatch, ordner):
    zip_pfad = _sicherung_mit_namenskonflikt(tmp_path, ordner)
    _waehlen(monkeypatch, zip_pfad)
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Überspringen")
    dialog = _start(qtbot, aktueller_pfad=str(ordner / "Pruefung.sqlite"))
    dialog.sicherung_btn.click()
    assert "Überschreiben" not in gefragt[0][2] and "gerade geöffnet" in gefragt[0][1]
    assert "Übersprungen:\n  • Bestand, 14.11.2026 – gerade geöffnet, unverändert" in gefragt.berichte[0][1]
    assert _vereine_im_ordner(ordner)["Pruefung.sqlite"] == "Bestand"


@pytest.mark.parametrize("eingaben, geholt, warnungen", [
    (["falsch", "", "geheim"], True, []),
    ([None], False, []),
    (["falsch", None], False, []),
    (["a", "b", "c"], False, ["Passwort falsch"]),
])
def test_sicherung_mit_passwort(qtbot, tmp_path, monkeypatch, ordner, eingaben, geholt, warnungen):
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06"}, passwort="geheim"))
    monkeypatch.setattr("desktop_verwaltung.PasswortAbfrage.fragen", lambda *_a: eingaben.pop(0))
    gewarnt, fertig = [], wiederherstellungsberichte(monkeypatch)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: gewarnt.append(a[1]))
    dialog = _start(qtbot)
    dialog.sicherung_leer_btn.click()
    assert eingaben == [] and gewarnt == warnungen and bool(fertig) == geholt
    assert [p.name for p in ordner.iterdir() if p.is_file()] == (["A.sqlite"] if geholt else [])
    assert dialog.sicherung_leer_btn.isVisible() != geholt and dialog.isVisible()


@pytest.mark.parametrize("art", ["abgebrochen", "kein zip", "abgeschnitten", "fremd", "weg", "beschaedigt"])
def test_unbrauchbare_datei_laesst_alles_unveraendert(qtbot, tmp_path, monkeypatch, ordner, art):
    with closing(init_db(str(ordner / "B.sqlite"))) as conn:
        set_veranstaltung(conn, verein="Bestand", datum="2027-03-06")
    zip_pfad = tmp_path / "x.zip"
    if art == "kein zip":
        zip_pfad.write_bytes(b"kein ZIP")
    elif art == "fremd":
        with zipfile.ZipFile(zip_pfad, "w") as z:
            z.writestr("Urlaub.txt", "Hallo")
    elif art != "weg":
        daten = bytearray(open(_sicherung(tmp_path, {"A": "2027-03-06", "B": "2027-03-06"}), "rb").read())
        with zipfile.ZipFile(tmp_path / "sicherung.zip") as z:
            eintrag = z.getinfo("B.sqlite")
        if art == "beschaedigt":  # erst der zweite Eintrag: Das fällt nach den Rückfragen beim Entpacken auf
            mitte = eintrag.header_offset + 30 + len("B.sqlite") + eintrag.compress_size // 2
            daten[mitte:mitte + 20] = bytes(b ^ 0xFF for b in daten[mitte:mitte + 20])
        zip_pfad.write_bytes(daten[:len(daten) // 2] if art == "abgeschnitten" else daten)
    _waehlen(monkeypatch, "" if art == "abgebrochen" else zip_pfad)
    _konflikt_box_ersetzen(monkeypatch, "Überschreiben")
    meldungen = []
    for name in ("warning", "critical"):
        monkeypatch.setattr(QMessageBox, name, lambda *a, **_k: meldungen.append(a[1]))
    dialog = _start(qtbot)
    vorher = _inhalt(ordner)
    dialog.sicherung_btn.click()
    assert _inhalt(ordner) == vorher  # auch keine Reste
    assert meldungen == {"abgebrochen": [], "beschaedigt": ["Wiederherstellen fehlgeschlagen"]}.get(art, ["Sicherung nicht lesbar"])


def test_teilfehler_zeigt_was_schon_da_ist(qtbot, tmp_path, monkeypatch, ordner):
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06", "B": "2027-04-06"}))
    echt = desktop_verwaltung.sicherung_wiederherstellen

    def teilweise(pfad, entscheidungen, **werte):
        echt(pfad, {"A.sqlite": "A.sqlite"}, **werte)
        raise TeilweiseWiederhergestelltError(["A.sqlite"], PermissionError("gesperrt"))

    monkeypatch.setattr(desktop_verwaltung, "sicherung_wiederherstellen", teilweise)
    dialog = _start(qtbot)
    gezeigt = []
    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_bericht_zeigen",
                        lambda _s, titel, _e, absaetze, warnung: gezeigt.append((titel, absaetze, _markiert(dialog))))
    dialog.sicherung_leer_btn.click()
    assert gezeigt == [("Wiederherstellen unvollständig",
                        ["Wiederhergestellt:\n  • A, 06.03.2027", "Nicht wiederhergestellt:\n  • B.sqlite"], "A")]


def test_inzwischen_entstandene_datei_wird_nicht_ersetzt(qtbot, tmp_path, monkeypatch, ordner):
    """Während der Rückfrage zu einem anderen Termin legt z. B. ein zweites Fenster einen gleichnamigen an."""
    _waehlen(monkeypatch, _sicherung_mit_namenskonflikt(tmp_path, ordner))

    def fragen(_self, _name, ist_offener_termin=False):
        with closing(init_db(str(ordner / "Neu.sqlite"))) as conn:
            set_veranstaltung(conn, verein="Dazwischen", datum="2027-03-06")
        return "ueberschreiben"

    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_konflikt_abfragen", fragen)
    gewarnt = []
    dialog = _start(qtbot)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: gewarnt.append((*a[1:3], dialog.tabelle.rowCount())))
    dialog.sicherung_btn.click()
    assert _vereine_im_ordner(ordner) == {"Pruefung.sqlite": "Bestand", "Neu.sqlite": "Dazwischen"}
    titel, text, zeilen = gewarnt[0]
    assert titel == "Nichts wiederhergestellt" and "auch im Termine-Ordner:\n  • Neu.sqlite\n\nEs wurde" in text
    assert zeilen == 2  # die Liste zeigt den Termin, den die Meldung nennt


@pytest.mark.parametrize("wann", ["zweite Frage", "beim Entpacken", "geloescht"])
def test_waehrend_der_fragen_geaenderter_termin_wird_nicht_ersetzt(qtbot, tmp_path, monkeypatch, ordner, wann):
    """Für A ist „Überschreiben“ gewählt; bevor geschrieben wird, ändert ein zweites Fenster A."""
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06", "B": "2027-04-06", "C": "2027-05-06"}))
    for name in "AB":
        with closing(init_db(str(ordner / f"{name}.sqlite"))) as conn:
            set_veranstaltung(conn, verein=f"Bestand {name}", datum="2027-03-06")

    def aendern():
        if wann == "geloescht":
            (ordner / "A.sqlite").unlink()
        else:
            with closing(init_db(str(ordner / "A.sqlite"))) as conn:
                set_veranstaltung(conn, verein="Geändert", datum="2027-03-06")

    def fragen(_self, name, ist_offener_termin=False):
        if name == "B.sqlite" and wann != "beim Entpacken":
            aendern()
        return "ueberschreiben"

    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_konflikt_abfragen", fragen)
    echt = db_sicherung._lesen_begrenzt

    def lesen(zf, name):
        daten = echt(zf, name)
        if name == "C.sqlite" and wann == "beim Entpacken":
            aendern()
        return daten

    monkeypatch.setattr(db_sicherung, "_lesen_begrenzt", lesen)
    gewarnt, fertig = [], wiederherstellungsberichte(monkeypatch)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: gewarnt.append(a[1:3]))
    _start(qtbot).sicherung_btn.click()
    if wann == "geloescht":  # da geht nichts verloren
        assert _vereine_im_ordner(ordner) == {"A.sqlite": "A", "B.sqlite": "B", "C.sqlite": "C"} and len(fertig) == 1
        return
    assert _vereine_im_ordner(ordner) == {"A.sqlite": "Geändert", "B.sqlite": "Bestand B"} and fertig == []
    assert gewarnt == [("Nichts wiederhergestellt", "Diese Termine haben sich während der Rückfragen geändert:\n  • A.sqlite\n\n"
                        "Es wurde nichts ersetzt. Bitte noch einmal „Sicherung wiederherstellen…“ wählen.")]
    assert [p.name for p in ordner.iterdir() if p.suffix == ".tmp"] == []


def test_nach_dem_oeffnen_eines_anderen_termins_geht_ueberschreiben(qtbot, tmp_path, monkeypatch, ordner):
    """Der Weg, den die Rückfrage zum geöffneten Termin nennt, im selben Programmlauf."""
    _waehlen(monkeypatch, _sicherung_mit_namenskonflikt(tmp_path, ordner))
    with closing(init_db(str(ordner / "B.sqlite"))) as conn:
        set_veranstaltung(conn, verein="B", datum="2026-11-14")
    pfad = str(ordner / "Pruefung.sqlite")
    fenster = HauptFenster(init_db(pfad), pfad)
    qtbot.addWidget(fenster)
    fenster.rahmen.ansicht("sicherung")
    fenster.termin_oeffnen(str(ordner / "B.sqlite"))
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Überschreiben")
    fenster.rahmen.ansicht("sicherung")._sicherung_wiederherstellen()
    assert "gerade geöffnet" not in gefragt[0][1] and [b[0] for b in gefragt.berichte] == ["Wiederherstellen abgeschlossen"]
    assert _vereine_im_ordner(ordner) == {"Pruefung.sqlite": "Aus Sicherung", "Neu.sqlite": "Neu", "B.sqlite": "B"}


def _starts(pfad, *, nummern=(), bezahlt=(), namen=("Albers", "Brandt", "Claasen")) -> None:
    with closing(init_db(str(pfad))) as conn:
        set_veranstaltung(conn, verein="HSV Musterstadt", datum="2027-03-06")
        for nr, name in enumerate(namen, 1):
            tid = add_teilnehmer(conn, NeuerTeilnehmer(nachname=name, vorname="A", rufname_hund="Aika", art="DK", stufe=1,
                                                       startnummer=nr if nr in nummern else None))
            if nr in bezahlt:
                setze_bezahlt(conn, tid, True)


@pytest.mark.parametrize("passwort", [None, "geheim"])
def test_ueberschreiben_nennt_was_wegfaellt_und_hebt_den_stand_auf(qtbot, tmp_path, monkeypatch, ordner, passwort):
    """UX-Test 12/2026, N-2: Beide Stände sahen gleich aus („3 Teilnehmer, 0 bewertet“), danach fehlten Startnummern und
    bezahlte Gebühren ohne Rückweg."""
    alt = tmp_path / "alt"
    alt.mkdir()
    _starts(alt / "P.sqlite")
    _starts(alt / "Q.sqlite", nummern=(1,))
    zip_pfad = str(tmp_path / "s.zip")
    sicherung_erstellen(zip_pfad, passwort=passwort, ordner=alt)
    _starts(ordner / "P.sqlite", nummern=(1, 2), bezahlt=(3,))
    _starts(ordner / "Q.sqlite", nummern=(1,))
    _waehlen(monkeypatch, zip_pfad)
    monkeypatch.setattr("desktop_verwaltung.PasswortAbfrage.fragen", lambda *_a: passwort)
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Überschreiben")
    dialog = _start(qtbot)
    dialog.sicherung_btn.click()

    anders, gleich = gefragt[0][1], gefragt[1][1]
    assert "\n3 Teilnehmer, 0 bewertet\n2 Startnummern, 1 Gebühr bezahlt\n" in anders
    assert "\n3 Teilnehmer, 0 bewertet\n0 Startnummern, 0 Gebühren bezahlt\n" in anders
    assert "Beim Überschreiben fallen weg: 2 Startnummern und 1 bezahlte Gebühr." in anders and "gleichen" not in anders
    assert "gibt es schon. Beim Überschreiben fällt nichts weg.\n" in gleich and "Beide haben denselben Stand." in gleich
    assert all(f[3] == "Überspringen" and "hebt das Programm ihn als Kopie auf" in f[1] for f in gefragt)

    bericht = gefragt.berichte[0][1]
    # Beide heißen gleich: Dann steht der Dateiname dabei.
    assert "• HSV Musterstadt, 06.03.2027 (P.sqlite) – überschrieben\n  • HSV Musterstadt, 06.03.2027 (Q.sqlite) – übers" in bericht
    auto = ordner.parent / "Auto-Sicherung"
    datei = auto / re.search(r"\(P\.sqlite\): (P_\S+)", bericht)[1]
    with closing(sqlite3.connect(datei)) as conn:
        assert conn.execute("SELECT COUNT(startnummer), SUM(bezahlt) FROM teilnehmer").fetchone() == (2, 1)
    with closing(sqlite3.connect(ordner / "P.sqlite")) as conn:
        assert conn.execute("SELECT COUNT(startnummer), SUM(bezahlt) FROM teilnehmer").fetchone() == (0, 0)

    # Der genannte Weg zurück: in der Terminübersicht diese Datei öffnen.
    monkeypatch.setattr("desktop_start.QFileDialog.getOpenFileName", lambda *_a, **_k: (str(datei), ""))
    dialog._andere_datei_oeffnen()
    assert dialog.pfad == str(datei)


@pytest.mark.parametrize("fehler", [OSError(28, "No space left on device"), sqlite3.OperationalError("database is locked")])
def test_ohne_kopie_wird_nichts_ueberschrieben(qtbot, tmp_path, monkeypatch, ordner, fehler):
    _waehlen(monkeypatch, _sicherung_mit_namenskonflikt(tmp_path, ordner))
    gefragt = _konflikt_box_ersetzen(monkeypatch, "Überschreiben")

    def scheitert(*_a):
        raise fehler

    monkeypatch.setattr(db_sicherung, "_vor_ueberschreiben_aufheben", scheitert)
    gewarnt = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: gewarnt.append(a[1:3]))
    dialog = _start(qtbot)
    vorher = _inhalt(ordner)
    dialog.sicherung_btn.click()
    assert _inhalt(ordner) == vorher and gefragt.berichte == []  # auch der neue Termin fehlt noch, keine Reste
    [(titel, text)] = gewarnt
    assert titel == "Nichts wiederhergestellt" and "\n  • Bestand, 14.11.2026\n" in text and "Es wurde nichts ersetzt" in text


@pytest.mark.parametrize("weg, satz", [
    (None, "Was beim Überschreiben wegfällt, lässt sich nicht feststellen."),
    ([], "Beim Überschreiben fällt nichts weg."),
    (["Haken der Checkliste"], "Beim Überschreiben fällt nichts weg außer Haken der Checkliste."),
    (["1 Startnummer"], "Beim Überschreiben fällt weg: 1 Startnummer."),
    (["der Zeitplan"], "Beim Überschreiben fällt weg: der Zeitplan."),
    (["2 Teilnehmer", "1 Ergebnis", "Termindaten"], "Beim Überschreiben fallen weg: 2 Teilnehmer, 1 Ergebnis und Termindaten."),
])
def test_satz_was_wegfaellt(monkeypatch, weg, satz):
    hier, dort = db_sicherung.Fassung(summe="a"), db_sicherung.Fassung(summe="b")
    umgekehrt = ["Haken der Checkliste"]
    monkeypatch.setattr(desktop_verwaltung, "was_wegfaellt", lambda a, _b: weg if a is hier else umgekehrt)
    assert desktop_verwaltung._wegfall_text(hier, dort) == satz
    if weg is not None:  # z. B. eine hier zurückgenommene Disqualifikation
        umgekehrt.append("1 Ergebnis")
        assert desktop_verwaltung._wegfall_text(hier, dort) == (
            f"{satz} Was nur in der Sicherung steht, kommt dazu, auch hier Gelöschtes und Zurückgenommenes.")


def test_wal_aenderung_waehrend_der_fragen_faellt_auf(tmp_path):
    datei = tmp_path / "A.sqlite"
    datei.write_bytes(b"x")
    vorher = db_sicherung.dateistand(datei)
    assert vorher == db_sicherung.dateistand(datei)
    for endung in ("-wal", "-journal"):
        (tmp_path / f"A.sqlite{endung}").write_bytes(b"neu")
        assert db_sicherung.dateistand(datei) != vorher
        os.remove(f"{datei}{endung}")


def test_aufgehobener_stand_steht_unter_fruehere_ergebnisse(qtbot, tmp_path, monkeypatch, ordner):
    from db_sicherung import auto_sicherungen_zu_termin
    from desktop_dialoge import ErgebnisseSicherungDialog

    _starts(ordner / "P.sqlite", nummern=(1,))
    zip_pfad = str(tmp_path / "s.zip")
    sicherung_erstellen(zip_pfad, ordner=ordner)
    with closing(init_db(str(ordner / "P.sqlite"))) as conn:
        eintragen_ergebnis(conn, 1, "Flächensuche", 50, 30)
    db_sicherung.sicherung_wiederherstellen(zip_pfad, {"P.sqlite": "P.sqlite"}, ordner=ordner)
    pfad = str(ordner / "P.sqlite")
    auto = ordner.parent / "Auto-Sicherung"
    assert auto_sicherungen_zu_termin(pfad, auto) == []  # „Aus Sicherung holen…“ bleibt bei seinen eigenen
    kopien = auto_sicherungen_zu_termin(pfad, auto, auch_ersetzte=True)
    with closing(init_db(pfad)) as conn:
        dialog = ErgebnisseSicherungDialog(None, conn, kopien[:1])
        qtbot.addWidget(dialog)
        text = dialog.kopie_combo.itemText(0)
        dialog.schliesse_quelle()
    assert "(vor dem Überschreiben) – 1 Teilnehmer mit Unterschieden" in text


@pytest.fixture
def zwei_rechner(ordner):
    """In der Kopie Fläche LK 1 mit Punkten; im Termin hat dieselbe Kennnummer ein Start in LK 2. Liefert (Termin, Kopien)."""
    auto = ordner.parent / "Auto-Sicherung"
    auto.mkdir(exist_ok=True)
    kopie = auto / "P_2026-12-28_120000_vor-Ueberschreiben.sqlite"
    pfad = ordner / "P.sqlite"
    for datei, stufe in ((kopie, 1), (pfad, 2)):
        with closing(init_db(str(datei))) as conn:
            set_veranstaltung(conn, verein="V", datum="2027-03-06")
            nr = add_teilnehmer(conn, NeuerTeilnehmer("Muster", "Max", "Rex", "ED", stufe, "Flächensuche", startnummer=1))
            if stufe == 1:
                eintragen_ergebnis(conn, nr, "Flächensuche", 50, 30)
    with closing(init_db(str(pfad))) as conn:
        yield conn, str(pfad), db_sicherung.auto_sicherungen_zu_termin(str(pfad), auto, auch_ersetzte=True)


def test_nicht_zuzuordnende_ergebnisse_werden_genannt(qtbot, zwei_rechner):
    """Auftrag 14, S1 und S2: kein Haken, aber Name, Prüfung, Punkte und der Weg; nie „stimmen überein“."""
    from desktop_dialoge import ErgebnisseSicherungDialog

    conn, _pfad, kopien = zwei_rechner
    dialog = ErgebnisseSicherungDialog(None, conn, kopien)
    qtbot.addWidget(dialog)
    try:
        assert dialog.kopie_combo.itemText(0).endswith("(vor dem Überschreiben) – 1 nicht zuzuordnen")
        kopf = dialog.baum.topLevelItem(0)
        assert dialog.baum.topLevelItemCount() == 1 and kopf.text(0) == "Nicht zuzuordnen: Muster, Max – Rex (Fläche LK 1)"
        assert (kopf.child(0).text(0), kopf.child(0).text(2)) == ("Flächensuche", "Suche 50 / Anzeige 30")
        assert not dialog.rest_label.isHidden() and kopien[0][0].name in dialog.rest_label.text()
        dialog._alle_umschalten(Qt.Checked)
        assert dialog.ausgewaehlte_werte() == [] and kopf.child(0).data(0, Qt.CheckStateRole) is None
        assert not dialog.buttons.button(QDialogButtonBox.Ok).isEnabled()
    finally:
        dialog.schliesse_quelle()


def test_ergebnisse_nur_im_termin_heissen_nicht_ueberein(qtbot, zwei_rechner):
    from desktop_dialoge import ErgebnisseSicherungDialog

    conn, _pfad, kopien = zwei_rechner
    eintragen_ergebnis(conn, 1, "Flächensuche", 10, 5)
    with closing(sqlite3.connect(kopien[0][0])) as kopie:
        kopie.execute("UPDATE ergebnisse SET suche_flaechensuche = NULL, anzeige_flaechensuche = NULL")
        kopie.commit()
    dialog = ErgebnisseSicherungDialog(None, conn, kopien)
    qtbot.addWidget(dialog)
    try:
        assert dialog.kopie_combo.itemText(0).endswith(" – 1 nur im Termin")
        assert dialog.baum.topLevelItem(0).text(0).startswith("Im Termin steht ein Ergebnis zu Starts, die es in dieser Kopie nicht gibt.")
    finally:
        dialog.schliesse_quelle()


@pytest.mark.parametrize("schalter", [True, False])
def test_aus_sicherung_holen_kennt_den_stand_vor_dem_ueberschreiben(qtbot, zwei_rechner, monkeypatch, schalter):
    """Auftrag 14, S5: Der eigene Start kommt mit Ergebnis zusätzlich zurück, der andere bleibt unverändert."""
    import desktop_teilnehmer

    conn, pfad, kopien = zwei_rechner
    monkeypatch.setattr(desktop_teilnehmer, "_sicherung_vor_loeschen_lesen", lambda: schalter)
    monkeypatch.setattr(desktop_teilnehmer, "auto_sicherungen_zu_termin", lambda _p, auch_ersetzte=False: kopien if auch_ersetzte else [])
    gesehen = []

    def ausfuehren(dialog):
        gesehen.append((dialog.kopie_combo.itemText(0), dialog.teilnehmer_liste.item(0).text(),
                        " ".join(w.text() for w in dialog.findChildren(QLabel))))
        dialog.teilnehmer_liste.item(0).setCheckState(Qt.Checked)
        return QDialog.Accepted

    monkeypatch.setattr(desktop_teilnehmer, "_ausfuehren", ausfuehren)
    tab = desktop_teilnehmer.TeilnehmerTab(conn, pfad=pfad)
    qtbot.addWidget(tab)
    tab._aus_sicherung_holen()
    kopie, zeile, texte = gesehen[0]
    assert kopie.endswith("(vor dem Überschreiben) – 1 Teilnehmer fehlt")
    assert zeile.startswith("Muster, Max – Rex (Fläche LK 1)") and "steht an seiner Stelle: Muster, Max – Rex (Fläche LK 2)" in zeile
    assert "die Kopien vor dem Überschreiben durch „Sicherung wiederherstellen…“" in texte
    assert [tuple(z) for z in conn.execute("SELECT t.id, t.stufe, t.startnummer, e.suche_flaechensuche FROM teilnehmer t "
                                           "JOIN ergebnisse e ON e.teilnehmer_id = t.id ORDER BY t.id").fetchall()] == [
        (1, 2, 1, None), (2, 1, None, 50)]
    assert "1 Teilnehmer wiederhergestellt. Ohne Startnummer" in tab.status_label.text()
    assert tab._in_sicherung([{"teilnehmer": {"id": 1, "nachname": "Muster"}, "ergebnis": None}]) == ""  # zählt dort nicht mit


def test_bericht_nennt_zu_jeder_kopie_den_termin(qtbot, tmp_path, monkeypatch, ordner):
    """Auftrag 14, S6: Aus „A“ und „A (2)“ entstehen Kopien mit ähnlichem Namen."""
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06", "A (2)": "2027-04-06"}))
    for name in ("A", "A (2)"):
        with closing(init_db(str(ordner / f"{name}.sqlite"))) as conn:
            set_veranstaltung(conn, verein="Bestand", datum="2027-03-06")
    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_konflikt_abfragen", lambda *_a, **_k: "ueberschreiben")
    berichte = []
    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_bericht_zeigen",
                        lambda _s, _titel, _e, absaetze, warnung=False: berichte.append("\n".join(absaetze)))
    dialog = _start(qtbot)
    monkeypatch.setattr(desktop_container.steuerung(), "belege_zeit", 1e12)  # gerade erst nachgesehen
    dialog.sicherung_btn.click()
    assert desktop_container.steuerung().belege_zeit == float("-inf")  # ob noch alles geholt ist, wird sofort neu gelesen
    assert re.search(r"• A, 06\.03\.2027: A_\d{4}-\d\d-\d\d_\d{6}_vor-Ueberschreiben\.sqlite", berichte[0])
    assert re.search(r"• A \(2\), 06\.04\.2027: A \(2\)_\d{4}-\d\d-\d\d_\d{6}_vor-Ueberschreiben\.sqlite", berichte[0])


def test_anderswo_geoeffneter_termin(qtbot, tmp_path, monkeypatch, ordner):
    """Auftrag 14, S7: Unter Windows lässt sich eine geöffnete Datei nicht ersetzen."""
    _waehlen(monkeypatch, _sicherung(tmp_path, {"A": "2027-03-06"}))
    with closing(init_db(str(ordner / "A.sqlite"))) as conn:
        set_veranstaltung(conn, verein="Bestand", datum="2027-03-06")
    monkeypatch.setattr(desktop_verwaltung.Wiederherstellung, "_konflikt_abfragen", lambda *_a, **_k: "ueberschreiben")
    if os.name != "nt":
        def gesperrt(_quelle, ziel):
            raise PermissionError(13, "gesperrt", str(ziel))
        monkeypatch.setattr(db_sicherung.os, "replace", gesperrt)
    gewarnt = []
    dialog = _start(qtbot)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **_k: gewarnt.append(a[1:3]))
    with closing(sqlite3.connect(ordner / "A.sqlite")) as zweites_fenster:
        zweites_fenster.execute("SELECT COUNT(*) FROM teilnehmer").fetchone()
        dialog.sicherung_btn.click()
    (titel, text), = gewarnt
    assert titel == "Nichts wiederhergestellt" and "• Bestand, 06.03.2027" in text
    assert "zweiten Programmfenster" in text and text.endswith("Es wurde nichts ersetzt.")
    assert _vereine_im_ordner(ordner) == {"A.sqlite": "Bestand"}


def _unterbrochen(ordner, name, verein, datum="2027-03-06"):
    """Der Termin fehlt wie nach einem Absturz mitten im Ersetzen, seine Kopie vor dem Überschreiben ist da."""
    pfad = ordner / f"{name}.sqlite"
    with closing(init_db(str(pfad))) as conn:
        set_veranstaltung(conn, verein=verein, datum=datum)
    kopie = db_sicherung._vor_ueberschreiben_aufheben(pfad, ordner.parent / "Auto-Sicherung")
    os.rename(pfad, ordner / f".{name}.sqlite.x.alt")
    (ordner / f".{name}.sqlite.y.tmp").write_bytes(b"halb")
    return kopie


def _dateien(ordner):
    return {p.name: p.read_bytes() for p in ordner.iterdir()}


def _termine_anlegen(ordner, anzahl):
    for nr in range(anzahl):
        with closing(init_db(str(ordner / f"T{nr}.sqlite"))) as conn:
            set_veranstaltung(conn, verein=f"Verein {nr}", datum=f"2027-04-0{nr + 1}")


@pytest.mark.parametrize("weitere", [0, 1, 3])
def test_unterbrochenes_ersetzen_nur_als_hinweis(qtbot, ordner, darstellung_speicher, weitere):
    """T1: Der Hinweis bleibt auch, wenn das Startfenster eine Zeile markiert. Geschrieben wird erst nach dem Klick."""
    _termine_anlegen(ordner, weitere)
    _unterbrochen(ordner, "A", "Bestand")
    vorher = _dateien(ordner)
    dialog = _start(qtbot)
    assert _dateien(ordner) == vorher and len(dialog._angezeigt) == weitere
    hinweis = dialog.unterbrochen_hinweis
    assert hinweis.isVisible() and hinweis.text() == (
        "Das Wiederherstellen von „Bestand“ (06.03.2027) wurde unterbrochen. Der bisherige Stand liegt als Kopie bereit.")
    if weitere > 1:
        dialog.tabelle.selectRow(1)
        assert hinweis.isVisible()
    dialog.uebernehmen_btn.click()
    assert _vereine_im_ordner(ordner)["A.sqlite"] == "Bestand" and len(dialog._angezeigt) == weitere + 1
    assert dialog._ausgewaehlter_termin().verein == "Bestand"
    assert not hinweis.isVisible() and "steht wieder in der Liste" in dialog.fuss.status_label.text()
    assert {n: i for n, i in _dateien(ordner).items() if n in vorher} == vorher


def test_mehrere_unterbrochene_termine(qtbot, ordner, darstellung_speicher):
    _termine_anlegen(ordner, 2)
    for name in "ABC":
        _unterbrochen(ordner, name, f"Club {name}")
    dialog = _start(qtbot)
    assert "von „Club A“ (06.03.2027), „Club B“ (06.03.2027) und „Club C“ (06.03.2027) wurde" in dialog.unterbrochen_hinweis.text()
    assert dialog.uebernehmen_btn.text() == "Kopien übernehmen"
    dialog.uebernehmen_btn.click()
    assert {t.verein for t in dialog._angezeigt} == {"Verein 0", "Verein 1", "Club A", "Club B", "Club C"}


def test_nicht_lesbarer_termin_bleibt_unangetastet(qtbot, ordner, darstellung_speicher):
    _unterbrochen(ordner, "A", "Bestand")
    (ordner / "A.sqlite").write_bytes(b"kaputt")
    dialog = _start(qtbot)
    assert dialog.unterbrochen_hinweis.isVisible()
    dialog.uebernehmen_btn.click()
    assert (ordner / "A.sqlite").read_bytes() == b"kaputt"
    assert {t.dateiname: t.verein for t in dialog._angezeigt} == {"A.sqlite": None, "A (2).sqlite": "Bestand"}
    assert "„A (2).sqlite“" in dialog.fuss.status_label.text()
    assert not dialog.unterbrochen_hinweis.isVisible() and not _start(qtbot).unterbrochen_hinweis.isVisible()


def test_ausgeblendet_bleibt_ausgeblendet_bis_zum_naechsten_abbruch(qtbot, ordner, darstellung_speicher):
    kopie = _unterbrochen(ordner, "A", "Bestand")
    vorher = _dateien(ordner)
    dialog = _start(qtbot)
    dialog.ausblenden_btn.click()
    assert not dialog.unterbrochen_hinweis.isVisible() and _dateien(ordner) == vorher and kopie.exists()
    assert not _start(qtbot).unterbrochen_hinweis.isVisible()
    (ordner / ".A.sqlite.x.alt").unlink()
    _unterbrochen(ordner, "A", "Neuer Stand")
    assert "Neuer Stand" in _start(qtbot).unterbrochen_hinweis.text()


def test_uebernehmen_wenn_der_termin_inzwischen_da_ist(qtbot, ordner, darstellung_speicher):
    _unterbrochen(ordner, "A", "Bestand")
    dialog = _start(qtbot)
    with closing(init_db(str(ordner / "A.sqlite"))) as conn:
        set_veranstaltung(conn, verein="Zweites Fenster", datum="2027-03-06")
    dialog.uebernehmen_btn.click()
    assert _vereine_im_ordner(ordner)["A.sqlite"] == "Zweites Fenster" and not (ordner / "A (2).sqlite").exists()
    assert not dialog.unterbrochen_hinweis.isVisible() and dialog.fuss.status_label.text() == ""


@pytest.mark.parametrize("dazu", ["neuere_kopie", "anderer_termin"])
def test_uebernommen_wird_nur_was_der_hinweis_genannt_hat(qtbot, ordner, darstellung_speicher, dazu):
    """Nach dem Öffnen des Startfensters bricht in einem zweiten Programmfenster noch ein Wiederherstellen ab."""
    _unterbrochen(ordner, "A", "Gezeigt")
    dialog = _start(qtbot)
    if dazu == "neuere_kopie":
        (ordner / ".A.sqlite.x.alt").unlink()
        _unterbrochen(ordner, "A", "Neuer Stand")
    else:
        _unterbrochen(ordner, "B", "Neuer Stand")
    dialog.uebernehmen_btn.click()
    assert _vereine_im_ordner(ordner) == ({} if dazu == "neuere_kopie" else {"A.sqlite": "Gezeigt"})
    assert dialog.unterbrochen_hinweis.isVisible() and "„Neuer Stand“" in dialog.unterbrochen_hinweis.text()
    dialog.uebernehmen_btn.click()  # jetzt steht es da
    assert "Neuer Stand" in _vereine_im_ordner(ordner).values() and not dialog.unterbrochen_hinweis.isVisible()


def test_uebernehmen_scheitert_mit_meldung(qtbot, ordner, darstellung_speicher, monkeypatch):
    kopie = _unterbrochen(ordner, "A", "Bestand")
    dialog, gemeldet = _start(qtbot), []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a, **_k: gemeldet.append(a[2]))
    monkeypatch.setattr(db_sicherung, "_stand_kopieren", lambda *_a: (_ for _ in ()).throw(OSError(28, "voll")))
    dialog.uebernehmen_btn.click()
    assert "A.sqlite" in gemeldet[0] and kopie.name in gemeldet[0]
    assert dialog.unterbrochen_hinweis.isVisible() and not (ordner / "A.sqlite").exists()


@pytest.mark.parametrize("papierkorb", [True, False])
def test_geloeschter_termin_kommt_nicht_wieder(qtbot, ordner, darstellung_speicher, monkeypatch, papierkorb):
    """T2: Die versteckten Reste genau dieses Termins gehen mit, es kommt kein Hinweis; fremde bleiben."""
    _unterbrochen(ordner, "A", "Alter Stand")
    _termine_anlegen(ordner, 1)
    with closing(init_db(str(ordner / "A.sqlite"))) as conn:
        set_veranstaltung(conn, verein="Neu", datum="2027-05-01")
    (ordner / ".A-lt.sqlite.x.alt").write_bytes(b"fremd")
    im_korb = []

    def verschieben(pfad):
        if papierkorb:
            im_korb.append(os.path.basename(pfad))
            os.remove(pfad)
        return papierkorb

    monkeypatch.setattr(desktop_start.QFile, "moveToTrash", verschieben)
    monkeypatch.setattr(desktop_start, "_ja_nein", lambda *_a, **_k: True)
    dialog = _start(qtbot)
    dialog.tabelle.selectRow(next(z for z, t in enumerate(dialog._angezeigt) if t.verein == "Neu"))
    dialog.loeschen_btn.click()
    assert sorted(_dateien(ordner)) == [".A-lt.sqlite.x.alt", "T0.sqlite"]
    assert sorted(im_korb) == ([".A.sqlite.x.alt", ".A.sqlite.y.tmp", "A.sqlite"] if papierkorb else [])
    assert not dialog.unterbrochen_hinweis.isVisible()
    neu = _start(qtbot)
    assert not neu.unterbrochen_hinweis.isVisible() and [t.verein for t in neu._angezeigt] == ["Verein 0"]


@pytest.mark.parametrize("groesse", [(1366, 728), (1280, 680)])
@pytest.mark.parametrize("stufe", ["normal", "sehr_gross"])
def test_hinweis_auf_unterbrochenes_passt(qtbot, monkeypatch, ordner, darstellung_speicher, stufe, groesse):
    class Bildschirm:
        def availableGeometry(self):  # noqa: N802
            return QRect(0, 0, *groesse)

    darstellung_speicher.update(design="schiefer", schrift=stufe)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    monkeypatch.setattr(QDialog, "screen", lambda _self: Bildschirm())
    _termine_anlegen(ordner, 3)
    _unterbrochen(ordner, "A", "Verein der Freunde des Spürhundsports")
    dialog = _start(qtbot)
    QApplication.processEvents()
    if ziel := os.environ.get("SHS_BILD15"):
        dialog.grab().save(f"{ziel}/bild15_{stufe}_{groesse[0]}.png")
    assert dialog.height() <= groesse[1] and _abgeschnitten(dialog) == []
    assert dialog.unterbrochen_hinweis.isVisible() and dialog.tabelle.viewport().height() >= 40


@pytest.mark.parametrize("leer", [True, False])
@pytest.mark.parametrize("design, stufe", [("schiefer", "normal"), ("dunkel", "gross"), ("kontrast", "sehr_gross")])
def test_knopf_passt_auf_900_mal_560(qtbot, monkeypatch, ordner, darstellung_speicher, design, stufe, leer):
    class Bildschirm:
        def availableGeometry(self):  # noqa: N802
            return QRect(0, 0, 900, 560)

    darstellung_speicher.update(design=design, schrift=stufe)
    desktop_darstellung._darstellung_anwenden(QApplication.instance())
    monkeypatch.setattr(QDialog, "screen", lambda _self: Bildschirm())
    monkeypatch.setattr(desktop_container, "verfuegbar", lambda: True)
    monkeypatch.setattr(desktop_container, "start_kasten", lambda: desktop_container.UeberblickHinweis(
        "Die Web-Version ist neuer als das Programm", "Web-Version 9.9.9, Programm 1.0.66. Bitte das Programm aktualisieren",
        "Ansehen…", ""))
    if not leer:
        for nr in range(4):
            with closing(init_db(str(ordner / f"{nr}.sqlite"))) as conn:
                set_veranstaltung(conn, verein=f"Verein der Freunde des Spürhundsports {nr}", datum=f"2027-0{nr + 1}-06")
    dialog = _start(qtbot)
    dialog.resize(900, 560)
    QApplication.processEvents()
    if leer or stufe == "normal":  # mit Terminen braucht das Fenster bei großer Schrift schon ohne den Knopf mehr Höhe
        assert dialog.size().toTuple() == (900, 560), dialog.minimumSizeHint()
    assert _abgeschnitten(dialog) == []
    knopf = dialog.sicherung_leer_btn if leer else dialog.sicherung_btn
    assert knopf.isVisible() and not (dialog.sicherung_btn if leer else dialog.sicherung_leer_btn).isVisible()
    assert dialog.suche_feld.isVisible() != leer
    if leer:  # Satz und Knopf in einer Zeile
        assert abs(knopf.geometry().center().y() - dialog.sicherung_label.geometry().center().y()) <= 2
    else:  # der Knopf kostet keine Höhe
        assert knopf.height() <= dialog.suche_feld.height()
    assert not knopf.isDefault()  # der Hauptknopf bleibt allein dunkel
